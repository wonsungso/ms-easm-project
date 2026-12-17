from __future__ import annotations

import re
import sysconfig
import xml.etree.ElementTree as ET
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from openpyxl import load_workbook
from openpyxl.utils import range_boundaries
from openpyxl.workbook.workbook import Workbook

from easm_agent.agent365_grading import (
    AUTOMATIC_REGISTRY_CHECKS,
    EXTERNAL_REGISTRY_CHECKS,
    REGISTRY_CHECKS,
)

TEMPLATE_NAME = "assessment-result-template.xlsx"
CRITERIA_SHEET = "4. 질문별 평가 기준"
RESULT_SHEET = "6. 수집 결과"
CRITERIA_ROW_HEIGHT = 80
RESULT_ROW_HEIGHT = 150
SYSTEM_EVIDENCE_COLOR = "FFEAF3FB"
_RESOURCE_COLLECTION_METHODS = {
    "DM-SY-01": "Power Platform Admin Center → Environments → 권한",
    "DS-SY-05": "Power Platform Admin Center → Policies → Data policies",
    "DS-SY-06": "Entra → Agents → Agent identities / Blueprints",
    "DS-SY-07": "Azure → Model deployments / Copilot 인벤토리 / Agent 365 → 모델 메타데이터",
    "DS-SY-08": "Azure → Networking / Copilot 인증·공유",
    "DS-SY-09": "Foundry → Tools / Copilot 커넥터 구성",
    "DS-SY-10": "Foundry → Tools / Agent 365 → Agent endpoint",
    "BI-SY-12": "Power Platform Admin Center → Environments",
    "BI-SY-13": "Foundry → Evaluation / Copilot 평가 GET·검토 화면",
    "BI-SY-14": "Defender → Recommendations / Copilot 위험 구성",
    "BI-SY-15": "Azure → Microsoft Foundry → Content filters",
    "BI-SY-16": "Foundry → Agent versions / Copilot 게시 기록",
    "BI-SY-17": "Foundry → Agent metadata / Azure → Tags / Copilot 인벤토리",
    "BI-SY-18": "Azure → Policy → Compliance",
    "DP-SY-20": "Entra → Agent identities·Blueprints / Copilot 인벤토리 / Agent 365 → 원본 연결",
    "OE-SY-24": "Entra → Agents → Owners / Sponsors",
    "OE-SY-25": "Entra → Agents → Permissions",
    "OE-SY-26": "Azure → Monitor → Diagnostic settings",
    "OE-SY-27": "Azure → Identity / IAM / Copilot 인벤토리",
    "OE-SY-28": "Azure → Monitor → Alerts",
    "OE-SY-29": "Azure → Monitor → Action groups",
    "OE-SY-30": "Azure → 위치·보존 / Copilot 관리 환경 지역 / Agent 365 → 원본 리전",
    "OT-SY-35": "Azure → Monitor → Metrics",
    "OT-SY-36": "Azure → Cost Management → Cost analysis",
    "OT-SY-37": "Azure → Defender for Cloud → Defender plans",
    "OT-SY-38": "Azure → Cost Management → Budgets",
    "DM-SY-02": "승인된 생성·승인 워크플로 내보내기",
    "DP-SY-21": "승인된 조직 등록부·관측 Agent ID 내보내기",
    "BI-SY-19": "승인된 배포·완료 평가 내보내기",
    "OE-SY-31": "승인된 조건부 접근 정책 대상 내보내기",
    "OE-SY-32": "승인된 사용자 지정 감사 보존 정책 내보내기",
    "OT-SY-39": "승인된 Agent별 90일 전체 관측 이력",
    "OT-SY-40": "승인된 민감 데이터 노출·조치 내보내기",
    "OT-SY-41": "승인된 월별 청구·비용 귀속 이력",
    "DP-SY-22": "Copilot 인벤토리 - 게시 시각",
    "DS-SY-11": "Copilot 인벤토리 - 인증 방식",
    "OE-SY-33": "Copilot 인벤토리 - 소유자 기록",
    "DP-SY-23": "Agent 365 카탈로그 - 반환된 게시 요청",
    "OE-SY-34": "승인된 인사·Agent 소유자 대사 내보내기",
    "DM-SY-03": "승인된 도입 업무 목적·성공 기준 기록",
    "DM-SY-04": "승인된 도입 위험 평가 기록",
}
COLLECTION_METHODS = {
    code: "Agent 365 → Registry → Agent 상세·API 스냅샷"
    if code in REGISTRY_CHECKS or code in AUTOMATIC_REGISTRY_CHECKS else method
    for code, method in _RESOURCE_COLLECTION_METHODS.items()
}


def collection_method(code: str, definition: dict[str, Any] | None) -> str:
    return (
        "Agent 365 → Registry → Agent 상세·API 스냅샷"
        if definition and definition.get("registry_check")
        else _RESOURCE_COLLECTION_METHODS.get(code, "저장된 원천 증적 참조")
    )


_COLLECTION_MENUS = {
    "DS-SY-05": "Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) / 보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy)",
    "DS-SY-07": "Foundry → 모델(Models) → 배포(Deployments) / Copilot Studio → 설정(Settings) / Agent 365 Graph → Bedrock 모델",
    "DS-SY-08": "Azure Portal → AI 계정 → 네트워킹(Networking) / Copilot Studio → 설정(Settings) / Agent 365 Graph → 연결 상세",
    "DS-SY-09": "Foundry·Copilot Studio → 에이전트(Agents) → 대상 → 도구(Tools)",
    "DS-SY-10": "Foundry → 에이전트(Agents) → 대상 → 도구(Tools) / Agent 365 Graph → Snowflake endpoint",
    "BI-SY-13": "Foundry → 평가(Evaluations) / Copilot Studio → 기존 평가 기록",
    "BI-SY-15": "Foundry → 가드레일(Guardrails) / 모델(Models) → 배포(Deployments)",
    "BI-SY-16": "Foundry → 에이전트(Agents) 버전 / Copilot Studio → 게시 기록 / Agent 365 Graph → 연결 버전",
    "DP-SY-20": "Entra → 에이전트(Agents) → 에이전트 ID(Agent identities)·청사진(Agent blueprints) / Agent 365 Graph → 원본 연결",
    "OE-SY-27": "Azure Portal → AI 계정 → ID(Identity) / IAM / Copilot Studio → 설정(Settings) → 인증",
    "OE-SY-28": "Azure Portal → 모니터(Monitor) → 경고(Alerts) → 경고 규칙(Alert rules)",
    "OE-SY-29": "Azure Portal → 모니터(Monitor) → 경고(Alerts) → 대상 규칙 → 작업(Actions) / 작업 그룹(Action groups)",
    "OE-SY-30": "Azure Portal → AI 계정·Log Analytics / Power Platform → 관리(Manage) → 환경(Environments) / Agent 365 Graph → Bedrock 리전",
    "OE-SY-31": "Entra → 조건부 액세스(Conditional Access) → 정책(Policies) → 대상 정책 → 할당(Assignments)",
    "OT-SY-36": "Azure Portal → Cost Management → 비용 분석(Cost analysis)",
    "OT-SY-37": "Azure Portal → Defender for Cloud → 환경 설정(Environment settings) → Defender 플랜(Defender plans)",
    "OT-SY-38": "Azure Portal → Cost Management → 예산(Budgets)",
}


def collection_menu(code: str, definition: dict[str, Any] | None, *, current: bool) -> str:
    if not current or not definition or definition.get("classification") == "metric_only":
        return collection_method(code, definition)
    if definition.get("governance_review"):
        return "승인된 운영 기록 내보내기 → 원천 증적 대조"
    if definition.get("evaluation_version_match"):
        return "Foundry → 에이전트(Agents) ID·버전 / 평가(Evaluations) → 완료 실행"
    if definition.get("registry_check") == "changes":
        return "Agent 365 Graph → 동일 테넌트의 등록부 API 스냅샷 2개 비교"
    if definition.get("registry_check") in EXTERNAL_REGISTRY_CHECKS:
        return "Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph"
    if definition.get("registry_check") == "catalog_tool_governance":
        return "Microsoft 365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Agent 365 Graph"
    if definition.get("registry_check") in ("distribution", "audience", "nonblocked_audience"):
        return "Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph"
    if definition.get("registry_check") in ("session_activity", "exception_free_sessions"):
        return "Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 활성(Activity) / Agent 365 Graph"
    if definition.get("registry_check") in (
        "inventory", "provenance", "lifecycle", "block", "owner", "telemetry_coverage", "active_user_adoption",
    ):
        return "Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph"
    if definition.get("registry_check"):
        return "Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph"
    return _COLLECTION_MENUS.get(code) or collection_method(code, definition)


_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_DOC_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def assessment_template_path() -> Path:
    source = Path(__file__).resolve().parents[2] / "docs" / TEMPLATE_NAME
    installed = Path(sysconfig.get_path("data")) / "share" / "easm-agent" / TEMPLATE_NAME
    path = source if source.is_file() else installed
    if not path.is_file():
        raise FileNotFoundError(f"평가 결과 템플릿을 찾을 수 없습니다: {path}")
    return path


def load_report_template(criteria: dict[str, Any] | None = None) -> tuple[Workbook, bytes]:
    content = assessment_template_path().read_bytes()
    from easm_agent.report_integrated import configure_system_rows, is_integrated
    from easm_agent.report_system_layout import canonical_workbook

    book = canonical_workbook(content, keep_links=False, rich_text=True)

    if is_integrated(book):
        if len(book.worksheets) != 14:
            raise ValueError("통합 평가 템플릿에는 원본 14개 시트만 필요합니다.")
        if criteria is not None:
            configure_system_rows(book, criteria)
    elif len(book.worksheets) != 5 or CRITERIA_SHEET not in book.sheetnames:
        raise ValueError("통합 14개 시트 또는 과거 5개 시트 평가 템플릿이 필요합니다.")
    return book, content


def _criteria_reference_view(root) -> bool:
    """Keep criteria A:L in result workbooks; answers and scores live on the result sheet."""
    before = etree.tostring(root)
    for cell in list(root.iter(f"{_MAIN}c")):
        if re.fullmatch(r"[MN]\d+", cell.get("r", "")):
            cell.getparent().remove(cell)
    for row in root.iter(f"{_MAIN}row"):
        if row.get("spans"):
            first, last = map(int, row.get("spans").split(":"))
            row.set("spans", f"{min(first, 12)}:{min(last, 12)}")
    for column in list(root.iter(f"{_MAIN}col")):
        if int(column.get("min")) > 12:
            column.getparent().remove(column)
        elif int(column.get("max")) > 12:
            column.set("max", "12")
    for node in list(root.iter()):
        attribute = "sqref" if "sqref" in node.attrib else "ref" if "ref" in node.attrib else None
        if attribute is None:
            continue
        ranges = []
        for reference in node.get(attribute).split():
            first, _, last, _ = range_boundaries(reference)
            if first is None or last is None:
                ranges.append(reference)
                continue
            if first > 12:
                continue
            if last > 12:
                reference = re.sub(r"(?<=:)(\$?)[A-Z]+(?=\$?\d+$)", r"\1L", reference)
            ranges.append(reference)
        if ranges:
            node.set(attribute, " ".join(ranges))
        else:
            node.getparent().remove(node)
    for tag in ("mergeCells", "dataValidations"):
        parent = root.find(f"{_MAIN}{tag}")
        if parent is not None:
            if len(parent):
                parent.set("count", str(len(parent)))
            else:
                root.remove(parent)
    note = root.find(f".//{_MAIN}c[@r='B3']")
    if note is not None:
        for child in list(note):
            note.remove(child)
        note.set("t", "inlineStr")
        inline = etree.SubElement(note, f"{_MAIN}is")
        etree.SubElement(inline, f"{_MAIN}t").text = (
            "평가 기준표 - 인터뷰 54개 + System Evidence 26개. "
            "답변·평가 점수·메모는 6. 수집 결과 시트에서 관리합니다."
        )
    return etree.tostring(root) != before


def format_assessment_workbook(path: Path) -> None:
    """Apply report layout and keep result-sheet scores as the scoring formulas' input."""
    content = path.read_bytes()
    book = load_workbook(BytesIO(content), read_only=True)
    if "3_SE 판정" in book.sheetnames:
        book.close()
        return
    rows_by_sheet = {
        name: {
            row[1].row: str(row[1].value)
            for row in book[name].iter_rows(min_row=5, max_col=2)
            if re.fullmatch(r"[A-Z]{2}-(?:PR|PE|DA|TE|SY)-\d+", str(row[1].value))
        }
        for name in (CRITERIA_SHEET, RESULT_SHEET) if name in book.sheetnames
    }
    book.close()
    changed = {}
    with ZipFile(BytesIO(content)) as archive:
        styles = etree.fromstring(archive.read("xl/styles.xml"))
        fills = styles.find(f"{_MAIN}fills")
        borders = styles.find(f"{_MAIN}borders")
        xfs = styles.find(f"{_MAIN}cellXfs")
        blue = next((
            index for index, fill in enumerate(fills)
            if fill.find(f"{_MAIN}patternFill[@patternType='solid']/{_MAIN}fgColor") is not None
            and fill.find(f"{_MAIN}patternFill/{_MAIN}fgColor").get("rgb", "").upper() == SYSTEM_EVIDENCE_COLOR
        ), None)
        added_fill = blue is None
        if added_fill:
            blue = len(fills)
            fill = etree.SubElement(fills, f"{_MAIN}fill")
            pattern = etree.SubElement(fill, f"{_MAIN}patternFill", patternType="solid")
            etree.SubElement(pattern, f"{_MAIN}fgColor", rgb=SYSTEM_EVIDENCE_COLOR)
            fills.set("count", str(len(fills)))
        original_count = len(xfs)
        original_borders = len(borders)
        mapped = {}

        def assessment_style(style_id: int, fill_id: int | None, centered: bool, top_border: int | None) -> int:
            key = (style_id, fill_id, centered, top_border)
            if key not in mapped:
                original = xfs[style_id]
                border = borders[int(original.get("borderId", "0"))]
                top = borders[top_border].find(f"{_MAIN}top") if top_border is not None else None
                old_top = border.find(f"{_MAIN}top")
                same_border = top_border is None or (
                    top is not None and old_top is not None
                    and etree.tostring(deepcopy(top)) == etree.tostring(deepcopy(old_top))
                )
                alignment = original.find(f"{_MAIN}alignment")
                same_fill = fill_id is None or int(original.get("fillId", "0")) == fill_id
                same_alignment = not centered or (
                    alignment is not None and alignment.get("horizontal") == "center"
                    and alignment.get("vertical") == "center"
                )
                if same_fill and same_alignment and same_border:
                    mapped[key] = style_id
                    return style_id
                style = deepcopy(original)
                if fill_id is not None:
                    style.set("fillId", str(fill_id))
                if centered:
                    alignment = style.find(f"{_MAIN}alignment")
                    if alignment is None:
                        alignment = etree.Element(f"{_MAIN}alignment")
                        protection = style.find(f"{_MAIN}protection")
                        if protection is None:
                            style.append(alignment)
                        else:
                            protection.addprevious(alignment)
                    alignment.set("horizontal", "center")
                    alignment.set("vertical", "center")
                if not same_border:
                    replacement = deepcopy(border)
                    current_top = replacement.find(f"{_MAIN}top")
                    if current_top is None or top is None:
                        raise ValueError("진단 영역 경계선의 기준 테두리가 없습니다.")
                    replacement.replace(current_top, deepcopy(top))
                    rendered = etree.tostring(replacement)
                    border_id = next((
                        i for i, existing in enumerate(borders) if etree.tostring(existing) == rendered
                    ), None)
                    if border_id is None:
                        border_id = len(borders)
                        borders.append(replacement)
                    style.set("borderId", str(border_id))
                candidate = etree.tostring(style)
                existing = next((i for i, xf in enumerate(xfs) if etree.tostring(xf) == candidate), None)
                if existing is None:
                    existing = len(xfs)
                    xfs.append(style)
                mapped[key] = existing
            return mapped[key]

        workbook = etree.fromstring(archive.read("xl/workbook.xml"))
        rels = etree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {node.get("Id"): node.get("Target") for node in rels}
        result_report = RESULT_SHEET in rows_by_sheet
        for sheet in workbook.iter(f"{_MAIN}sheet"):
            name = sheet.get("name")
            if name not in rows_by_sheet and not (result_report and name == "5. 점수 산정 방식"):
                continue
            target = targets[sheet.get(f"{_DOC_REL}id")]
            part = target.lstrip("/") if target.startswith("/") else "xl/" + target
            root = etree.fromstring(archive.read(part))
            dirty = False
            if name == "5. 점수 산정 방식":
                note = root.find(f".//{_MAIN}c[@r='B61']")
                title = "실제 평가 집계 - 시트 6 입력 점수 연동 (인터뷰 54개 + System Evidence 26개)"
                if note is not None and "".join(note.itertext()) != title:
                    for child in list(note):
                        note.remove(child)
                    note.set("t", "inlineStr")
                    etree.SubElement(etree.SubElement(note, f"{_MAIN}is"), f"{_MAIN}t").text = title
                    dirty = True
                for cell in root.iter(f"{_MAIN}c"):
                    formula = cell.find(f"{_MAIN}f")
                    if formula is None or not formula.text:
                        continue
                    updated = re.sub(
                        re.escape(f"'{CRITERIA_SHEET}'!") + r"(?=\$?[MN]\$?\d)",
                        f"'{RESULT_SHEET}'!", formula.text,
                    )
                    if updated != formula.text:
                        formula.text = updated
                        cached = cell.find(f"{_MAIN}v")
                        if cached is not None:
                            cell.remove(cached)
                        dirty = True
                if dirty:
                    changed[part] = etree.tostring(root, encoding="utf-8", xml_declaration=True, standalone=True)
                    calc = workbook.find(f"{_MAIN}calcPr")
                    if calc is None:
                        calc = etree.Element(f"{_MAIN}calcPr")
                        extension = workbook.find(f"{_MAIN}extLst")
                        if extension is None:
                            workbook.append(calc)
                        else:
                            extension.addprevious(calc)
                    calc.set("fullCalcOnLoad", "1")
                    calc.set("forceFullCalc", "1")
                    changed["xl/workbook.xml"] = etree.tostring(
                        workbook, encoding="utf-8", xml_declaration=True, standalone=True,
                    )
                continue
            if name == CRITERIA_SHEET and result_report:
                dirty = _criteria_reference_view(root)
            height = CRITERIA_ROW_HEIGHT if name == CRITERIA_SHEET else RESULT_ROW_HEIGHT
            previous_domain = None
            for row in root.iter(f"{_MAIN}row"):
                number = int(row.get("r"))
                question = number in rows_by_sheet[name]
                if not question and not (name == CRITERIA_SHEET and number == 4):
                    continue
                if question and (float(row.get("ht", "0")) != height or row.get("customHeight") != "1"):
                    row.set("ht", str(height))
                    row.set("customHeight", "1")
                    dirty = True
                code = rows_by_sheet[name].get(number, "")
                boundary = question and previous_domain is not None and code[:2] != previous_domain
                if question:
                    previous_domain = code[:2]
                anchor = row.find(f"{_MAIN}c[@r='B{number}']")
                top_border = (
                    int(xfs[int(anchor.get("s", "0"))].get("borderId", "0"))
                    if name == RESULT_SHEET and boundary else None
                )
                system = "-SY-" in code
                fill_id = blue if system else 0 if question and name == RESULT_SHEET else None
                for cell in row.findall(f"{_MAIN}c"):
                    address = cell.get("r", "")
                    if not re.fullmatch(r"[B-N]\d+", address):
                        continue
                    centered = name == CRITERIA_SHEET and address.startswith("M")
                    border_id = top_border if address[0] in "GHIJKLMN" else None
                    if fill_id is None and not centered and border_id is None:
                        continue
                    old = int(cell.get("s", "0"))
                    new = assessment_style(old, fill_id, centered, border_id)
                    if old != new:
                        cell.set("s", str(new))
                        dirty = True
            if dirty:
                changed[part] = etree.tostring(root, encoding="utf-8", xml_declaration=True, standalone=True)
        if len(xfs) != original_count or added_fill or len(borders) != original_borders:
            xfs.set("count", str(len(xfs)))
            borders.set("count", str(len(borders)))
            changed["xl/styles.xml"] = etree.tostring(styles, encoding="utf-8", xml_declaration=True, standalone=True)
        if not changed:
            return
        output = BytesIO()
        with ZipFile(output, "w") as result:
            for info in archive.infolist():
                result.writestr(info, changed.get(info.filename, archive.read(info.filename)))
    path.write_bytes(output.getvalue())


def preserve_template_parts(path: Path, template: bytes) -> None:
    """Keep source metadata and formula caches that openpyxl does not round-trip."""
    with ZipFile(BytesIO(template)) as source, ZipFile(path) as generated:
        parts = {name: generated.read(name) for name in generated.namelist()}
        changed = {
            "[Content_Types].xml", "xl/workbook.xml",
            "xl/_rels/workbook.xml.rels", "xl/styles.xml",
        }
        for name in source.namelist():
            if name not in changed:
                parts[name] = source.read(name)
        workbook = source.read("xl/workbook.xml").decode("utf-8")
        new_workbook = ET.fromstring(generated.read("xl/workbook.xml"))
        sheets = new_workbook.find(f"{_MAIN}sheets")
        if sheets is None or len(sheets) < 6:
            raise ValueError("수집 결과 시트가 생성되지 않았습니다.")
        additions = "".join(
            "<sheet name=" + quoteattr(sheet.attrib["name"])
            + " sheetId=" + quoteattr(sheet.attrib["sheetId"])
            + " r:id=" + quoteattr(sheet.attrib[_DOC_REL + "id"]) + "/>"
            for sheet in list(sheets)[5:]
        )
        workbook, replaced = re.subn(r"</sheets>", additions + "</sheets>", workbook, count=1)
        if replaced != 1:
            raise ValueError("원본 템플릿의 시트 목록을 확장할 수 없습니다.")
        workbook = re.sub(r'\bactiveTab="\d+"', 'activeTab="5"', workbook, count=1)
        parts["xl/workbook.xml"] = workbook.encode("utf-8")
        for index in range(1, 6):
            name = f"xl/worksheets/sheet{index}.xml"
            parts[name] = re.sub(rb'\btabSelected="1"', b'tabSelected="0"', parts[name])
        relationships = ET.fromstring(generated.read("xl/_rels/workbook.xml.rels"))
        original_rels = ET.fromstring(source.read("xl/_rels/workbook.xml.rels"))
        for index, relation in enumerate(original_rels):
            kind = relation.attrib["Type"].rsplit("/", 1)[-1]
            if kind in ("sharedStrings", "calcChain"):
                relation = deepcopy(relation)
                relation.set("Id", f"templatePreserved{index}")
                relationships.append(relation)
            elif kind not in ("worksheet", "styles", "theme"):
                raise ValueError(f"지원되지 않는 템플릿 통합 문서 관계: {kind}")
        parts["xl/_rels/workbook.xml.rels"] = ET.tostring(relationships, encoding="utf-8")
        types = ET.fromstring(generated.read("[Content_Types].xml"))
        keys = {(item.tag, item.get("PartName"), item.get("Extension")) for item in types}
        for item in ET.fromstring(source.read("[Content_Types].xml")):
            key = (item.tag, item.get("PartName"), item.get("Extension"))
            if key not in keys:
                types.append(deepcopy(item))
                keys.add(key)
        parts["[Content_Types].xml"] = ET.tostring(types, encoding="utf-8")
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    path.write_bytes(output.getvalue())
