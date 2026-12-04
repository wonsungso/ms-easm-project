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
from openpyxl.utils import column_index_from_string, get_column_letter

from easm_agent.assessment_codes import LEGACY_TO_CURRENT
from easm_agent.report_layout import MAIN, REL

GRADES = "3_SE 판정"
MATRIX = "2c_수집 매트릭스"
REPORT = "7_보고서 산출"
SCOPE = "7a_보고서 산출(범위·신뢰도)"
RAW = "2_SE 원천데이터"
SystemLayout = Literal["compact", "lifecycle", "single", "adjacent"]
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
    lifecycle = _address(compact, _lifecycle_rows().get(sheet, {})) if layout != "compact" else compact
    if sheet == RAW and layout in ("single", "adjacent"):
        return _raw_address(lifecycle, compact=True, adjacent=layout == "adjacent")
    return lifecycle


def _raw_address(address: str, *, compact: bool, adjacent: bool) -> str:
    match = re.fullmatch(r"(\$?)([A-Z]{1,3})(\$?)(\d+)", address)
    if not match:
        return address
    absolute_col, letter, absolute_row, number = match.groups()
    col, row = column_index_from_string(letter), int(number)
    if adjacent and compact:
        if 5 <= row <= 86:
            if row % 2 == 0:
                col = 7 if col == 6 else col + 19
            elif col >= 7:
                col += 1
            row = (row + 5) // 2
        elif col >= 7:
            col += 1
    elif adjacent:
        if 5 <= row <= 45:
            row = row * 2 - 5
            if col == 7 or col >= 20:
                row += 1
                col = 6 if col == 7 else col - 19
            elif col >= 8:
                col -= 1
        elif col >= 8:
            col -= 1
    elif compact:
        if 5 <= row <= 86:
            if row % 2 == 0:
                # Preserve companion fields for old readers; only denominator value and definition are visible.
                col = {5: 13, 6: 12}.get(col, col + 19)
            elif col >= 12:
                col += 2
            row = (row + 5) // 2
        elif col >= 12:
            col += 2
    else:
        if 5 <= row <= 45:
            row = row * 2 - 5
            if col in (12, 13) or col >= 20:
                row += 1
                col = {12: 6, 13: 5}.get(col, col - 19)
            elif col >= 14:
                col -= 2
        elif col >= 14:
            col -= 2
    return f"{absolute_col}{get_column_letter(col)}{absolute_row}{row}"


def _raw_reference(value: str, owner: str, *, compact: bool, adjacent: bool) -> str:
    if RAW not in value and owner != RAW:
        return value
    tokens = Tokenizer("=" + value).items
    for token in tokens:
        if (token.type, token.subtype) != ("OPERAND", "RANGE"):
            continue
        prefix, separator, address = token.value.rpartition("!")
        if (prefix.strip("'") if separator else owner) != RAW:
            continue
        left, colon, right = address.partition(":")
        mapped = _raw_address(left, compact=compact, adjacent=adjacent)
        print_area = "$A$1:$L$45" if adjacent else "$A$1:$M$45"
        if not colon:
            token.value = prefix + separator + mapped
        elif address == ("$A$1:$K$86" if compact else print_area):
            token.value = prefix + separator + (print_area if compact else "$A$1:$K$86")
        elif address == "$1:$4":
            continue
        elif compact and (pair := re.fullmatch(r"F(\d+):F(\d+)", address)) and (
            5 <= int(pair[1]) <= 85 and int(pair[1]) % 2 == 1 and int(pair[2]) == int(pair[1]) + 1
        ):
            other = _raw_address(right, compact=compact, adjacent=adjacent)
            token.value = f"{prefix}{separator}{mapped},{prefix}{separator}{other}"
        else:
            raise ValueError(f"{RAW}: 지원하지 않는 원천 범위 참조 {address}")
    return "".join(token.value for token in tokens)


def _raw_text(value: str, *, compact: bool, adjacent: bool) -> str:
    return re.sub(
        rf"(?P<sheet>'?{re.escape(RAW)}'?)!(?P<address>\$?[A-Z]{{1,3}}\$?\d+(?::\$?[A-Z]{{1,3}}\$?\d+)?)",
        lambda match: ", ".join(
            f"{match['sheet']}!{_raw_address(address, compact=compact, adjacent=adjacent)}"
            for address in match["address"].split(":")
        ),
        value,
    )


def _raw_columns(root, *, compact: bool, adjacent: bool) -> None:
    cols = root.find(MAIN + "cols")
    added, shift = ((7,), 1) if adjacent else ((12, 13), 2)
    if compact:
        for col in cols:
            if int(col.get("min")) >= added[0]:
                for attr in ("min", "max"):
                    col.set(attr, str(int(col.get(attr)) + shift))
        for number, width in zip(added, (13, 46)[:shift], strict=True):
            cols.append(etree.Element(MAIN + "col", min=str(number), max=str(number),
                                      width=str(width), customWidth="1"))
        cols.append(etree.Element(MAIN + "col", min="20", max="36", hidden="1", width="13", customWidth="1"))
    else:
        for col in list(cols):
            number = int(col.get("min"))
            if number in added or number >= 20:
                cols.remove(col)
            elif number > added[-1]:
                for attr in ("min", "max"):
                    col.set(attr, str(int(col.get(attr)) - shift))
    cols[:] = sorted(cols, key=lambda col: int(col.get("min")))


def _set_inline(cell, value: str) -> None:
    cell[:] = []
    cell.set("t", "inlineStr")
    etree.SubElement(etree.SubElement(cell, MAIN + "is"), MAIN + "t").text = value


def _compact_raw(parts, book, sheet_parts, strings, *, compact: bool, adjacent: bool) -> None:
    grades = etree.fromstring(parts[sheet_parts[GRADES]])
    metric_rows = {
        int(ADDRESS.fullmatch(cell.get("r"))[2]) + 3
        for cell in grades.iter(MAIN + "c")
        if re.fullmatch(r"Z\d+", cell.get("r")) and _cell_text(cell, strings) == "metric_only"
    }
    for owner, part in sheet_parts.items():
        root = etree.fromstring(parts[part])
        for cell in root.iter(MAIN + "c"):
            form = cell.find(MAIN + "f")
            if form is not None and form.text:
                form.text = _raw_reference(form.text, owner, compact=compact, adjacent=adjacent)
            if cell.get("t") == "s":
                value = cell.find(MAIN + "v")
                string = strings[int(value.text)]
                if RAW in "".join(string.itertext()):
                    cell.set("t", "inlineStr")
                    cell.remove(value)
                    etree.SubElement(cell, MAIN + "is").extend(deepcopy(child) for child in string)
            for text in cell.iter(MAIN + "t"):
                if text.text and RAW in text.text:
                    text.text = _raw_text(text.text, compact=compact, adjacent=adjacent)
        if owner == RAW:
            data = root.find(MAIN + "sheetData")
            new_rows = {}
            for row in data:
                for cell in list(row):
                    address = cell.get("r")
                    if not compact and address in (("G4",) if adjacent else ("L4", "M4")):
                        continue
                    if adjacent and not compact and re.fullmatch(r"E\d+", address) and address not in (
                        "E1", "E2", "E3", "E4",
                    ):
                        text = _cell_text(cell, strings)
                        if text and "\n분모:" in text:
                            first = text.rsplit("\n분모:", 1)[0]
                            if int(address[1:]) + 3 in metric_rows:
                                first = first.removeprefix("분자: ")
                            _set_inline(cell, first)
                    destination = _raw_address(address, compact=compact, adjacent=adjacent)
                    index = int(ADDRESS.fullmatch(destination)[2])
                    if index not in new_rows:
                        new_rows[index] = etree.Element(MAIN + "row", {**row.attrib, "r": str(index)})
                    cell.set("r", destination)
                    new_rows[index].append(cell)
            headers = (("F4", "분자 값"), ("E4", "분자 정의"), ("L4", "분모 값"), ("M4", "분모 정의")) if compact else (
                ("F4", "입력값"), ("E4", "측정값 설명 (분자·분모)"),
            )
            if compact and adjacent:
                headers = (("E4", "분자/분모 정의"), ("F4", "분자 값"), ("G4", "분모 값"))
                for index in range(5, 46):
                    row = new_rows[index]
                    numerator = row.find(f"{MAIN}c[@r='E{index}']")
                    denominator = row.find(f"{MAIN}c[@r='X{index}']")
                    if numerator is not None:
                        first = _cell_text(numerator, strings) or "-"
                        second = _cell_text(denominator, strings) or "-"
                        if not first.startswith("분자:"):
                            first = f"분자: {first}"
                        _set_inline(numerator, first + "\n" + (
                            second if second.startswith("분모:") else f"분모: {second}"
                        ))
            if adjacent:
                for merge in root.iter(MAIN + "mergeCell"):
                    if merge.get("ref") == ("A1:K1" if compact else "A1:L1"):
                        merge.set("ref", "A1:L1" if compact else "A1:K1")
            for address, label in headers:
                header = new_rows[4]
                cell = header.find(f"{MAIN}c[@r='{address}']")
                if cell is None:
                    style = header.find(f"{MAIN}c[@r='{'F4' if address in ('G4', 'L4') else 'E4'}']").get("s")
                    cell = etree.SubElement(header, MAIN + "c", r=address, s=style)
                _set_inline(cell, label)
            for row in new_rows.values():
                row[:] = sorted(row, key=lambda cell: column_index_from_string(ADDRESS.fullmatch(cell.get("r"))[1]))
            data[:] = [new_rows[index] for index in sorted(new_rows)]
            dimension = root.find(MAIN + "dimension")
            if dimension is not None:
                dimension.set("ref", "A1:AJ45" if compact else "A1:Q86")
            _raw_columns(root, compact=compact, adjacent=adjacent)
            _raw_comment_addresses(parts, part, compact=compact, adjacent=adjacent)
        if owner == MATRIX:
            for index in sorted(set(range(8, 49)) - metric_rows):
                row = root.find(f"{MAIN}sheetData/{MAIN}row[@r='{index}']")
                for column, raw_column in (("M", "G" if adjacent else "L"), ("N", "F")):
                    cell = row.find(f"{MAIN}c[@r='{column}{index}']")
                    if cell is None:
                        continue
                    if compact:
                        reference = f"'{RAW}'!{raw_column}{index - 3}"
                        formula = etree.Element(MAIN + "f")
                        formula.text = f'IF(ISNUMBER({reference}),{reference},"")'
                        cell.insert(0, formula)
                    else:
                        formula = cell.find(MAIN + "f")
                        if formula is not None:
                            cell.remove(formula)
        parts[part] = _xml(root)
    for name in book.findall(f"{MAIN}definedNames/{MAIN}definedName"):
        if name.text:
            name.text = _raw_reference(name.text, "", compact=compact, adjacent=adjacent)
    parts["xl/workbook.xml"] = _xml(book)


def _raw_comment_addresses(parts: dict[str, bytes], part: str, *, compact: bool, adjacent: bool) -> None:
    rel_part = posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")
    if rel_part not in parts:
        return
    ns = "{urn:schemas-microsoft-com:office:excel}"
    for link in etree.fromstring(parts[rel_part]):
        target = link.get("Target")
        linked = target.lstrip("/") if target.startswith("/") else posixpath.normpath(
            posixpath.join(posixpath.dirname(part), target),
        )
        if link.get("Type").endswith("/comments"):
            root = etree.fromstring(parts[linked])
            for comment in root.iter(MAIN + "comment"):
                comment.set("ref", _raw_address(comment.get("ref"), compact=compact, adjacent=adjacent))
        elif link.get("Type").endswith("/vmlDrawing"):
            root = etree.fromstring(parts[linked])
            for node in root.iter(ns + "ClientData"):
                row, col = node.find(ns + "Row"), node.find(ns + "Column")
                if row is not None and col is not None:
                    address = f"{get_column_letter(int(col.text) + 1)}{int(row.text) + 1}"
                    mapped = ADDRESS.fullmatch(_raw_address(address, compact=compact, adjacent=adjacent))
                    row.text, col.text = str(int(mapped[2]) - 1), str(column_index_from_string(mapped[1]) - 1)
        else:
            continue
        parts[linked] = _xml(root)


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
    raw_sheet = etree.fromstring(parts[sheet_parts[RAW]]) if lifecycle and not compact else None
    adjacent = lifecycle and (compact or _cell_text(raw_sheet.find(f".//{MAIN}c[@r='G4']"), strings) == "분모 값")
    single = adjacent or (
        raw_sheet is not None and _cell_text(raw_sheet.find(f".//{MAIN}c[@r='L4']"), strings) == "분모 값"
    )
    if not compact and single:
        _compact_raw(parts, book, sheet_parts, strings, compact=False, adjacent=adjacent)
    if not compact and lifecycle:
        _remap_parts(parts, book, rels, sheet_parts, strings, _inverse(_lifecycle_rows()))
    _remap_parts(parts, book, rels, sheet_parts, strings, layout)
    if compact and lifecycle:
        _remap_parts(parts, book, rels, sheet_parts, strings, _lifecycle_rows(), lifecycle=True)
        _compact_raw(parts, book, sheet_parts, strings, compact=True, adjacent=True)
    return "adjacent" if adjacent else "single" if single else "lifecycle" if lifecycle else "compact"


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
