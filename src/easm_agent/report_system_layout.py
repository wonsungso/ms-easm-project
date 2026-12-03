"""Join System Evidence blocks in the delivered Excel layout."""

from __future__ import annotations

import posixpath
import re
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from openpyxl import Workbook, load_workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.formula.tokenizer import Tokenizer
from openpyxl.formula.translate import Translator

from easm_agent.assessment_codes import LEGACY_TO_CURRENT
from easm_agent.report_layout import MAIN, REL

GRADES = "3_SE 판정"
MATRIX = "2c_수집 매트릭스"
REPORT = "7_보고서 산출"
SCOPE = "7a_보고서 산출(범위·신뢰도)"
RAW = "2_SE 원천데이터"
SystemLayout = Literal["compact", "lifecycle"]
ADDRESS = re.compile(r"(\$?[A-Z]{1,3}\$?)(\d+)")
CODE = re.compile(r"[A-Z]{2}-SY-\d+")
EXPLICIT = re.compile(
    rf"(?P<sheet>{'|'.join(map(re.escape, (GRADES, MATRIX, REPORT, SCOPE, RAW)))})!"
    r"(?P<address>\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)"
)


def _permutations(extra: int) -> dict[str, dict[int, int]]:
    def positions(start: int, *blocks: range) -> dict[int, int]:
        return {old: new for new, old in enumerate((row for block in blocks for row in block), start)}

    return {
        GRADES: positions(31, range(62, 62 + extra), range(31, 62)),
        MATRIX: positions(34, range(65, 65 + extra), range(34, 65)),
        REPORT: positions(123, range(183, 183 + extra), range(123, 160),
                          range(183 + extra, 183 + 2 * extra), range(160, 183)),
        SCOPE: positions(83, range(94, 94 + extra), range(83, 94)),
    }


def _address(value: str, rows: dict[int, int]) -> str:
    match = ADDRESS.fullmatch(value)
    if match is None:
        return value
    prefix, row = match.groups()
    return prefix + str(rows.get(int(row), int(row)))


def delivered_cell(sheet: str, address: str, count: int, layout: SystemLayout | None) -> str:
    if layout is None:
        return address
    compact = _address(address, _permutations(count - 26).get(sheet, {}))
    return _address(compact, _lifecycle_rows().get(sheet, {})) if layout == "lifecycle" else compact


def _lifecycle_rows() -> dict[str, dict[int, int]]:
    order = [int(code[-2:]) - 1 for _, code in sorted(LEGACY_TO_CURRENT.items(), key=lambda pair: pair[0][-2:])]
    layout = {sheet: {start + i: start + position for i, position in enumerate(order)}
              for sheet, start in ((GRADES, 5), (MATRIX, 8), (REPORT, 97), (SCOPE, 57))}
    layout[REPORT].update({149 + i: 149 + position for i, position in enumerate(order)})
    layout[RAW] = {5 + 2 * i + offset: 5 + 2 * position + offset
                   for i, position in enumerate(order) for offset in (0, 1)}
    return layout


def _join_aggregates(value: str) -> str:
    tokens = Tokenizer("=" + value).items
    functions: list[int] = []
    end = {}
    for i, token in enumerate(tokens):
        if token.type == "FUNC":
            if token.subtype == "OPEN":
                functions.append(i)
            else:
                end[functions.pop()] = i
    joined: list[str] = []
    i = 0
    while i < len(tokens):
        close = end.get(i)
        if (close is not None and tokens[i].value in ("COUNTIF(", "COUNTIFS(", "COUNTA(", "SUMIFS(")
                and close + 2 in end and tokens[close + 1].value == "+"):
            right = end[close + 2]
            first, second = tokens[i:close + 1], tokens[close + 2:right + 1]
            if len(first) == len(second):
                pair: list[str] = []
                changes = 0
                for a, b in zip(first, second, strict=True):
                    if a.value == b.value:
                        pair.append(a.value)
                        continue
                    x = re.fullmatch(r"(.*?)(\$?[A-Z]{1,3}\$?)(\d+):(\$?[A-Z]{1,3}\$?)(\d+)", a.value)
                    y = re.fullmatch(r"(.*?)(\$?[A-Z]{1,3}\$?)(\d+):(\$?[A-Z]{1,3}\$?)(\d+)", b.value)
                    if (not x or not y or (x[1], x[2], x[4]) != (y[1], y[2], y[4])
                            or (int(x[3]), int(x[5]), int(y[3]), int(y[5])) not in (
                                (5, 30, 31, 45), (8, 33, 34, 48), (57, 82, 83, 97),
                            )):
                        break
                    changes += 1
                    pair.append(f"{x[1]}{x[2]}{x[3]}:{x[4]}{y[5]}")
                else:
                    if changes:
                        joined.extend(pair)
                        i = right + 1
                        continue
        joined.append(tokens[i].value)
        i += 1
    return "".join(joined)


def _ranges(value: str, rows: dict[int, int]) -> list[str]:
    left, sep, right = value.partition(":")
    start, end = ADDRESS.fullmatch(left), ADDRESS.fullmatch(right)
    if not sep or start is None or end is None:
        return [_address(value, rows)]
    first, last = sorted((int(start[2]), int(end[2])))
    if not any(first <= row <= last for row in rows):
        return [value]
    moved = sorted(rows.get(row, row) for row in range(first, last + 1))
    runs: list[tuple[int, int]] = []
    for row in moved:
        if runs and row == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], row)
        else:
            runs.append((row, row))
    return [f"{start[1]}{a}:{end[1]}{b}" for a, b in runs]


def _sqref(value: str, rows: dict[int, int]) -> str:
    columns: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for area in value.split():
        for span in _ranges(area, rows):
            left, separator, right = span.partition(":")
            start, end = ADDRESS.fullmatch(left), ADDRESS.fullmatch(right if separator else left)
            if start is None or end is None:
                raise ValueError(f"지원되지 않는 셀 서식 범위: {span}")
            columns.setdefault((start[1], end[1]), []).append((int(start[2]), int(end[2])))
    refs = []
    for (left, right), spans in columns.items():
        merged: list[tuple[int, int]] = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1] + 1:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        refs.extend(f"{left}{start}" if left == right and start == end else f"{left}{start}:{right}{end}"
                    for start, end in merged)
    return " ".join(refs)


def _formula(value: str, owner: str, layout: dict[str, dict[int, int]]) -> str:
    if owner not in layout and not any(sheet in value for sheet in layout):
        return value
    tokens = Tokenizer("=" + value).items
    for token in tokens:
        if (token.type, token.subtype) != ("OPERAND", "RANGE"):
            continue
        prefix, separator, address = token.value.rpartition("!")
        rows = layout.get(prefix.strip("'") if separator else owner)
        if rows is None:
            continue
        ranges = _ranges(address, rows)
        qualified = [(prefix + "!" if separator else "") + span for span in ranges]
        token.value = qualified[0] if len(qualified) == 1 else "(" + ",".join(qualified) + ")"
    return "".join(token.value for token in tokens)


def _xml(root: etree._Element) -> bytes:
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)


def _cell_text(cell: etree._Element | None, strings: list[etree._Element]) -> str | None:
    if cell is None:
        return None
    value = cell.findtext(MAIN + "v")
    if cell.get("t") == "s" and value is not None:
        return "".join(strings[int(value)].itertext())
    return "".join(cell.itertext()) if cell.get("t") == "inlineStr" else value


def _cache_matrix_lookup(root: etree._Element, strings: list[etree._Element]) -> None:
    cells = {cell.get("r"): cell for cell in root.iter(MAIN + "c")}
    first = next((row for row in range(8, 49) if _cell_text(cells.get(f"S{row}"), strings) == "미확인"), None)
    if first is None:
        label = "해당 없음"
    else:
        label = " ".join(_cell_text(cells.get(f"{col}{first}"), strings) or "" for col in "AB")
    for address, value in (("D63", 0 if first is None else first - 7), ("D64", label)):
        cell = cells[address]
        cached = cell.find(MAIN + "v")
        if cached is None:
            cached = etree.SubElement(cell, MAIN + "v")
        if isinstance(value, str):
            cell.set("t", "str")
        else:
            cell.attrib.pop("t", None)
        cached.text = str(value)


def reorder_system_parts(parts: dict[str, bytes], *, compact: bool) -> SystemLayout | None:
    book = etree.fromstring(parts["xl/workbook.xml"])
    rels = etree.fromstring(parts["xl/_rels/workbook.xml.rels"])
    targets = {node.get("Id"): node.get("Target") for node in rels}
    sheet_parts = {}
    for node in book.find(MAIN + "sheets"):
        target = targets[node.get(REL + "id")]
        sheet_parts[node.get("name")] = target.lstrip("/") if target.startswith("/") else "xl/" + target
    if GRADES not in sheet_parts:
        return None
    grades = etree.fromstring(parts[sheet_parts[GRADES]])
    strings = (
        etree.fromstring(parts["xl/sharedStrings.xml"]).findall(MAIN + "si")
        if "xl/sharedStrings.xml" in parts else []
    )
    code_rows: dict[int, str] = {}
    for cell in grades.iter(MAIN + "c"):
        match = re.fullmatch(r"A(\d+)", cell.get("r"))
        if match is None:
            continue
        text = _cell_text(cell, strings)
        if text and CODE.fullmatch(text):
            code_rows[int(match[1])] = text
    extra = len(code_rows) - 26
    if extra <= 0 or (31 in code_rows) == compact:
        return None
    expected = set(range(5, 31)) | set(range(62, 62 + extra) if compact else range(31, 31 + extra))
    if set(code_rows) != expected:
        raise ValueError("System Evidence 표의 항목 위치가 지원되는 레이아웃과 다릅니다.")
    forward = _permutations(extra)
    layout = forward if compact else {
        name: {new: old for old, new in rows.items()} for name, rows in forward.items()
    }
    if compact:
        for owner, header in ((GRADES, 61), (MATRIX, 64)):
            part = sheet_parts[owner]
            root = etree.fromstring(parts[part])
            row = root.find(f"{MAIN}sheetData/{MAIN}row[@r='{header}']")
            if row is not None:
                row.getparent().remove(row)
            parts[part] = _xml(root)
    lifecycle = extra == 15 and (compact or code_rows.get(6) == "DM-SY-02")
    if not compact and lifecycle:
        _remap_parts(parts, book, rels, sheet_parts, strings, _inverse(_lifecycle_rows()))
    _remap_parts(parts, book, rels, sheet_parts, strings, layout)
    if compact and lifecycle:
        _remap_parts(parts, book, rels, sheet_parts, strings, _lifecycle_rows(), lifecycle=True)
    return "lifecycle" if lifecycle else "compact"


def _inverse(layout: dict[str, dict[int, int]]) -> dict[str, dict[int, int]]:
    return {name: {new: old for old, new in rows.items()} for name, rows in layout.items()}


def _remap_parts(parts, book, rels, sheet_parts, strings, layout, *, lifecycle: bool = False) -> None:
    for owner, part in sheet_parts.items():
        root = etree.fromstring(parts[part])
        rows = layout.get(owner, {})
        shared = {}
        for cell in root.iter(MAIN + "c"):
            form = cell.find(MAIN + "f")
            if form is not None and form.get("t") == "shared" and form.text:
                shared[form.get("si")] = (form.text, cell.get("r"))
        for cell in root.iter(MAIN + "c"):
            address = cell.get("r")
            form = cell.find(MAIN + "f")
            if form is not None:
                if form.get("t") == "shared":
                    source, origin = shared[form.get("si")]
                    form.text = Translator("=" + source, origin=origin).translate_formula(address)[1:]
                    form.attrib.clear()
                if form.text:
                    value = form.text
                    if lifecycle:
                        if owner == MATRIX and address == "D63":
                            value = 'IFERROR(MATCH("미확인",S8:S48,0),0)'
                        elif owner == MATRIX and address == "D64":
                            value = 'IF(D63=0,"해당 없음",INDEX(Z8:Z48,D63))'
                        else:
                            value = _join_aggregates(value)
                    form.text = _formula(value, owner, layout)
            if cell.get("t") == "s":
                value = cell.find(MAIN + "v")
                string = strings[int(value.text)]
                if EXPLICIT.search("".join(string.itertext())):
                    cell.set("t", "inlineStr")
                    cell.remove(value)
                    etree.SubElement(cell, MAIN + "is").extend(deepcopy(child) for child in string)
            for text in cell.iter(MAIN + "t"):
                if text.text:
                    text.text = EXPLICIT.sub(
                        lambda match: ", ".join(
                            f"{match['sheet']}!{span}"
                            for span in _ranges(match["address"], layout.get(match["sheet"], {}))
                        ), text.text,
                    )
            if rows:
                cell.set("r", _address(address, rows))
        for node in root.iter():
            tag = etree.QName(node).localname
            if tag in ("formula", "formula1", "formula2") and node.text:
                node.text = _formula(node.text, owner, layout)
            if rows and node.get("sqref") and tag in ("conditionalFormatting", "dataValidation", "selection"):
                node.set("sqref", _sqref(node.get("sqref"), rows))
            if rows and tag in ("mergeCell", "autoFilter", "hyperlink") and node.get("ref"):
                spans = _ranges(node.get("ref"), rows)
                if len(spans) != 1:
                    raise ValueError(f"{owner}: {tag} 범위를 연속 행으로 이동할 수 없습니다.")
                node.set("ref", spans[0])
            if tag == "hyperlink" and node.get("location"):
                location = node.get("location")
                node.set("location", ("#" if location.startswith("#") else "")
                         + _formula(location.removeprefix("#"), owner, layout))
        if rows:
            data = root.find(MAIN + "sheetData")
            for row in data:
                old = int(row.get("r"))
                row.set("r", str(rows.get(old, old)))
            data[:] = sorted(data, key=lambda row: int(row.get("r")))
            rel_part = posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")
            if rel_part in parts:
                for link in etree.fromstring(parts[rel_part]):
                    target = link.get("Target")
                    linked = target.lstrip("/") if target.startswith("/") else posixpath.normpath(
                        posixpath.join(posixpath.dirname(part), target),
                    )
                    if link.get("Type").endswith("/comments"):
                        comments = etree.fromstring(parts[linked])
                        for item in comments.iter(MAIN + "comment"):
                            item.set("ref", _address(item.get("ref"), rows))
                        parts[linked] = _xml(comments)
                    elif link.get("Type").endswith("/vmlDrawing"):
                        drawing = etree.fromstring(parts[linked])
                        for row in drawing.iter("{urn:schemas-microsoft-com:office:excel}Row"):
                            old = int(row.text) + 1
                            row.text = str(rows.get(old, old) - 1)
                        parts[linked] = _xml(drawing)
        if lifecycle and owner == MATRIX:
            _cache_matrix_lookup(root, strings)
        parts[part] = _xml(root)
    for name in book.findall(f"{MAIN}definedNames/{MAIN}definedName"):
        if name.text:
            name.text = _formula(name.text, "", layout)
    parts["xl/workbook.xml"] = _xml(book)
    calc_chain = next((node for node in rels if node.get("Type").endswith("/calcChain")), None)
    if calc_chain is not None:
        target = calc_chain.get("Target")
        target = target.lstrip("/") if target.startswith("/") else "xl/" + target
        chain = etree.fromstring(parts[target])
        by_id = {node.get("sheetId"): layout.get(node.get("name"), {}) for node in book.find(MAIN + "sheets")}
        sheet_id = None
        for cell in chain:
            sheet_id = cell.get("i", sheet_id)
            cell.set("r", _address(cell.get("r"), by_id.get(sheet_id, {})))
        parts[target] = _xml(chain)
def canonical_workbook(source: Path | bytes, **options: bool) -> Workbook:
    return open_system_workbook(source, **options)[0]


def open_system_workbook(source: Path | bytes, **options: bool) -> tuple[Workbook, SystemLayout | None]:
    content = source.read_bytes() if isinstance(source, Path) else source
    with ZipFile(BytesIO(content)) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    compact = reorder_system_parts(parts, compact=False)
    if compact:
        buffer = BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            for name, data in parts.items():
                archive.writestr(name, data)
        content = buffer.getvalue()
    workbook = load_workbook(BytesIO(content), **options)
    sheet = workbook[GRADES] if GRADES in workbook.sheetnames else (
        workbook["4. 질문별 평가 기준"] if "4. 질문별 평가 기준" in workbook.sheetnames else None
    )
    if sheet is not None and any("DS-SY-02" in row for row in sheet.values):
        pattern = re.compile(r"[A-Z]{2}-SY-\d{2}")

        def upgrade(value: str) -> str:
            return pattern.sub(lambda match: LEGACY_TO_CURRENT.get(match[0], match[0]), value)

        for sheet in workbook:
            for row in sheet:
                for cell in row:
                    if isinstance(cell.value, str):
                        cell.value = upgrade(cell.value)
                    elif isinstance(cell.value, CellRichText):
                        cell.value = CellRichText([
                            TextBlock(part.font, upgrade(part.text)) if isinstance(part, TextBlock) else upgrade(part)
                            for part in cell.value
                        ])
    return workbook, compact
