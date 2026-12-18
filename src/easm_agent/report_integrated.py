"""Populate the integrated assessment without replacing its formatting or manual inputs."""

from __future__ import annotations

import json
import math
import re
from copy import copy
from datetime import UTC, timedelta, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.formula.translate import Translator
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from easm_agent.azure import redact
from easm_agent.models import (
    Collection,
    Finding,
    foundry_project_default_identity_ids,
    load_criteria,
    timestamp,
)
from easm_agent.report_evidence import (
    _months,
    catalog_publish_status,
    external_evidence_status,
    supplemental_metrics,
)

GUIDE = "0_안내"
RAW = "2_SE 원천데이터"
GRADES = "3_SE 판정"
PROCESS = "4_프로세스 점수"
MATRIX = "2c_수집 매트릭스"
SE_CODE = re.compile(r"(?:DM|DS|BI|DP|OE|OT)-SY-\d{2}")
FIRST_EXTRA_GRADE = 62
LAST_LEGACY_GRADE = 30
METRIC_ONLY = "참고 지표"
INTEGRATED_SHEETS = (
    GUIDE, "1_진단 개요", "1a_플랫폼 기준", RAW, "2a_월별 추이", "2b_세부 내역",
    MATRIX, GRADES, "3a_단계 신뢰도", PROCESS, "5_문서 실사", "6_인터뷰 기록",
    "7_보고서 산출", "7a_보고서 산출(범위·신뢰도)",
)
# Sheet tab colors group sheets by role and darken progressively like a gradient: green family
# for intro/SY sheets, blue family for interview/report sheets.
OVERVIEW_SHEET_COLOR = "A9D18E"
SY_SHEET_COLOR = "548235"
INTERVIEW_SHEET_COLOR = "9DC3E6"
REPORT_SHEET_COLOR = "1F4E78"
OVERVIEW_TAB_SHEETS = (GUIDE, "1_진단 개요", "1a_플랫폼 기준")
SY_TAB_SHEETS = (RAW, "2a_월별 추이", "2b_세부 내역", MATRIX, GRADES, "3a_단계 신뢰도")
INTERVIEW_TAB_SHEETS = (PROCESS, "5_문서 실사", "6_인터뷰 기록")
REPORT_TAB_SHEETS = ("7_보고서 산출", "7a_보고서 산출(범위·신뢰도)")
YELLOW = PatternFill("solid", fgColor="FFFFF2CC")
INPUT_FONT_COLOR = "FF0070C0"
KST = timezone(timedelta(hours=9))
EXTRACTED_FORMAT = 'yyyy-mm-dd hh:mm:ss "KST"'
RAW_GUIDE = (
    "'입력값' 열은 측정값·참조 수식 모두 노란 바탕·파란 글자로 통일합니다. 수식은 직접 수정하지 않습니다. "
    "수집 항목 · 도구는 System Evidence 수집 기준과 동일합니다."
)
THIN = Side(style="thin")
MEDIUM = Side(style="medium")
SHEET_GUIDES = {
    GUIDE: "사용 순서 · 색상 범례 · 판정 원칙 · 수집 범위 · 데이터 신뢰도 기준 안내. "
           "System Evidence 26개와 제공된 인터뷰 · 문서 입력을 구분합니다.",
    "1a_플랫폼 기준": "플랫폼별 Agent 수 · ID 귀속 수 · 수집 방식을 표시합니다. "
                    "노란 셀은 입력값, 흰 셀은 참조 수식이며 미확인 값은 공란으로 남깁니다.",
    RAW: RAW_GUIDE,
    "2a_월별 추이": "현재 관측 대상의 생성월·플랫폼별 생성·등록·배포 상태와 Azure 비용을 표시합니다. "
                  "과거 게시 이력·생성 승인 이력·이기종 비용을 추정하지 않습니다.",
    "2b_세부 내역": "MS·이기종 전체 관측 대상의 소유자·생성·등록·배포 구성과 ID·모델·버전·지역을 통합 표시합니다.",
    MATRIX: "항목별 수집 범위 · 측정 대상 · 확인 상태와 판정을 표시합니다. "
            "API 정보 확인율은 전사 Agent 커버리지와 구분합니다. "
            "○ 자동수집 · △ 운영자 직접 확인 · X 수집 불가 · 미대상 수집 범위 밖(사유는 비고·근거 참조). "
            "△가 있는 항목은 3_SE 판정 J열에 1~5를 입력하면 항목 전체의 최종 점수로 반영합니다.",
    GRADES: "System Evidence 26개 기준의 충족률과 L1~L5 판정을 표시합니다. "
            "△ 항목은 J열 수동 점수(1~5)가 K열 최종 판정에 반영됩니다. 수동 미입력·X·미대상은 N/A. "
            "자동 판정·원천 충족률은 그대로 보존하며 흰 셀 수식은 수정하지 않습니다.",
    "3a_단계 신뢰도": "단계별 자동·수동 점수 확인율 · 데이터 신뢰도 · 보정 적용 여부를 표시합니다. "
                     "프로세스 진단 ~ 최종 수준은 7_보고서 산출 값을 참조합니다.",
    "7_보고서 산출": "모든 값은 원천 시트의 참조 수식입니다. 보고서 표시값은 소수 첫째 자리로 반올림하며 "
                    "보정은 1_진단 개요 산정 기준값과 3a_단계 신뢰도를 따릅니다.",
    "7a_보고서 산출(범위·신뢰도)": "보고서에 옮겨 쓰는 수집 범위 · 데이터 신뢰도 요약입니다. "
                                 "점수 · 지표 수치는 7_보고서 산출 값을 참조합니다.",
}

GUIDE_TEXT = {
    "C5": "API 구성·기록과 제공된 인터뷰·문서 입력을 구분하는 통합 보고서입니다. "
          "26개 API 항목의 충족률·판정, 플랫폼별 수집 범위, 프로세스 점수와 보정 결과를 확인합니다.",
    "C6": "인터뷰·문서 실사·수동 점수에는 확인한 값만 입력합니다. "
          "제공된 수동 입력은 자동 수집 결과와 구분해 보존합니다.",
    "C9": "7개 플랫폼의 관측 Agent·등록 패키지 수와 원본 ID·Entra Agent ID 보유 현황을 확인합니다. "
          "DP-SY-20의 연결 조건·모집단은 별도이며 인벤토리 합계로 대체하지 않습니다.",
    "C10": "2_SE 원천데이터에서 API 분자·분모·추출 시각·미확인 사유를 확인합니다. "
           "2a는 생성월·구성 상태·Azure 비용, 2b는 관측 대상별 설정 내역입니다.",
    "C11": "26개 항목 × 7개 플랫폼 수집 방식(○ · △ · X · 미대상), 측정 대상(분모)·미확인 사유를 확인합니다. "
           "△ 항목의 수동 점수는 3_SE 판정 J열에 입력합니다.",
    "C12": "26개 API 항목의 구성·기록 충족률과 L1~L5 판정 근거를 확인합니다. "
           "△ 항목은 J열의 1~5 수동 점수를 반영하며, 미입력·X·미대상은 N/A입니다.",
    "C22": "○ 자동수집 · △ 운영자 직접 확인(수동 점수 반영) · X 수집 불가 · 미대상 수집 범위 밖",
    "C28": "미확인·조회 실패·빈 분모는 N/A로 남기고 평균에서 제외합니다. "
           "J열에는 N/A가 아닌 1~5 정수만 입력하며 △가 없는 항목에는 적용되지 않습니다.",
    "C34": "플랫폼별 ○·△·X·미대상 항목 수는 1a에서 확인합니다. "
           "항목 수의 비율을 Agent 단위 자동 수집률로 해석하지 않습니다.",
    "C37": "△는 운영자 직접 확인입니다. J열 수동 점수가 있는 항목은 최종 점수에 반영하며, "
           "자동 API 분자·분모·판정은 별도 보존합니다.",
    "C42": "[자동 생성 + 수식] 플랫폼별 관측 수·원본 ID·Entra Agent ID·구성 상태와 수집 방식별 항목 수",
    "C43": "[API 값 + 수식] 현행 26개 항목의 분자·분모·단위·원천·추출 시각. 값·참조 수식을 수기 조정하지 않음",
    "C44": "[관측 + 수식] 현재 대상의 생성월·구성 상태와 Azure 비용. 과거 승인·게시·이기종 비용은 추정하지 않음",
    "C45": "[관측 + 수식] 전체 인벤토리 소유자·구성 상태·Agent 상세와 별도 Entra 앱 역할 검토 후보",
    "C46": "[자동 생성 + 수동 확인] ○·△·X·미대상, 플랫폼별 모집단·필수 값 확인 여부·미확인 사유",
    "C47": "[API 값 + 수식] API 자동 판정·△ 항목의 수동 점수·최종 판정, 단계·유형별 점수와 판정 분포",
    "C53": "[수식] 수집 범위·API 정보 확인 상태 요약. 항목별 분모·단위·미확인 사유와 함께 해석",
    "C54": "수집 당시 criteria_snapshot의 현행 26개 기준과 SHA256은 결과 JSON 및 8_수집결과 근거에서 확인합니다.",
    "C55": "기존 14개 기본 시트와 8·8a·8b·8c 증적 시트를 연결합니다. "
           "8에서 대상별 설정·판정을 필터하고 이름을 눌러 8a의 설정 필드로 이동합니다.",
}


def workbook_guidance(definitions: dict[str, Any]) -> dict[tuple[str, str], str]:
    registry = [code for code, config in definitions.items() if config.get("registry_check")]
    power = [code for code in ("DM-SY-01", "DS-SY-05", "BI-SY-12") if code not in registry]
    identity = [code for code in ("DS-SY-06", "DP-SY-20", "OE-SY-24", "OE-SY-25") if code not in registry]
    return {
        **{(GUIDE, address): value for address, value in GUIDE_TEXT.items()},
        ("1a_플랫폼 기준", "B7"): "Microsoft Foundry",
        ("1a_플랫폼 기준", "D19"): "F14는 관측 인벤토리 합계입니다. 항목별 등록부·환경·리소스 분모를 대신하지 않습니다.",
        ("1a_플랫폼 기준", "D21"): "신뢰도 하한·보정 기준은 1_진단 개요에서 확인합니다. API 미확인에 L2 상한을 부여하지 않습니다.",
        ("1_진단 개요", "D23"): "Copilot 인벤토리·게시·모델·인증 구성",
        ("1_진단 개요", "D24"): " · ".join(power) + " / Copilot 환경 지역",
        ("1_진단 개요", "D25"): " · ".join(identity) + " / 조건부 접근 보조 증적",
        ("1_진단 개요", "D26"): "Foundry 모델·도구·평가·인증·운영 구성",
        ("1_진단 개요", "D27"): ("BI-SY-14 · " if "BI-SY-14" not in registry else "") + "OT-SY-37",
        ("1_진단 개요", "D29"): (
            f"공통 등록부 {len(registry)}개 항목 · 이기종 메타데이터" if registry else "선택 등록부·이기종 메타데이터"
        ),
        ("1_진단 개요", "A42"): "API 미확인 처리",
        ("1_진단 개요", "B42"): "미적용",
        ("1_진단 개요", "C42"): "참고",
        ("1_진단 개요", "D42"): "별도 L2 기본 등급·잠정 상한 미적용. 미확인은 N/A이며 △ 수동 점수는 별도 반영합니다.",
        (MATRIX, "E40"): "Agent 단위 플랫폼별 측정량 원천 미확인. 방법별 항목 수는 1a 참조",
        (MATRIX, "E41"): "○ 항목 수와 Agent 단위 자동 수집량은 별도",
        (MATRIX, "E42"): "Agent 단위 측정량 분해 없이 자동 수집률을 추정하지 않음",
        (MATRIX, "B47"): "최종 판정 보류 항목 수",
        (MATRIX, "E47"): "등급 대상의 증적 미확인 또는 △ 수동 점수 미입력. 참고 지표 제외",
        (MATRIX, "B44"): "필수 API 정보 확인 항목 수",
        (MATRIX, "B46"): "필수 API 정보 미확인 항목 수",
        (MATRIX, "B48"): "API 정보 미확인 첫 항목 순서",
        (MATRIX, "B49"): "API 정보 미확인 첫 항목",
        ("7a_보고서 산출(범위·신뢰도)", "A23"): "항목별 필수 API 정보 미확인 목록 - 최대 10개",
        ("7a_보고서 산출(범위·신뢰도)", "A36"): "항목별 API 정보 확인 상태 - 단계별 신뢰도와 구분",
        ("7a_보고서 산출(범위·신뢰도)", "A40"): "○ 미확인",
        ("7a_보고서 산출(범위·신뢰도)", "C40"): "필수 API 값 미확인",
        ("7a_보고서 산출(범위·신뢰도)", "D40"): "API 자동 판정 보류 - △ 수동 판정은 별도",
        ("7a_보고서 산출(범위·신뢰도)", "E40"): "L2 상한 미적용",
        ("7a_보고서 산출(범위·신뢰도)", "A41"): "API 정보 미확인 항목",
        **{
            ("2b_세부 내역", f"A{row}"): definitions[code]["title"]
            for row, code in (
                (28, "OE-SY-24" if "OE-SY-24" in registry else "BI-SY-17"),
                (29, "OE-SY-27"), (30, "DS-SY-08"), (31, "BI-SY-14"),
            )
        },
    }


def _unit_label(unit: str, currency: str | None) -> str:
    if currency:
        return {
            "USD": "미국 달러 (USD)", "KRW": "원 (KRW)", "EUR": "유로 (EUR)", "JPY": "엔 (JPY)",
        }.get(currency, currency)
    return {
        "count": "개", "amount": "금액", "ratio": "비율", "months": "개월", "series": "월별 계열",
    }.get(unit, unit)


def _unit_format(unit: str, value: int | float | str | None = None) -> str:
    if unit == "ratio":
        return "0.00%"
    if unit in ("count", "months") and (not isinstance(value, (int, float)) or float(value).is_integer()):
        return "#,##0"
    return "General"


def _raw_unit(raw: Worksheet, row: int, unit: str, currency: str | None = None) -> None:
    raw[f"G{row}"] = _unit_label(unit, currency)
    raw[f"M{row}"], raw[f"N{row}"] = unit, currency
    raw[f"F{row}"].number_format = _unit_format(unit, raw[f"F{row}"].value)


def _measurement_unit(code: str, config: dict[str, Any]) -> str:
    return config.get("unit", "amount" if code == "OT-SY-36" else "count")


def _extend_status_styles(sheet: Worksheet, ranges: list[tuple[int, int]], extra_start: int) -> None:
    first, last = ranges[0]
    for key in list(sheet.conditional_formatting):
        if all(cell_range.min_row >= extra_start for cell_range in key.sqref.ranges):
            del sheet.conditional_formatting[str(key.sqref)]
    for key in list(sheet.conditional_formatting):
        body = next((
            span for span in key.sqref.ranges if span.min_row == first and span.max_row in (last, last + 1)
        ), None)
        if body is None:
            continue
        left, right = map(get_column_letter, (body.min_col, body.max_col))
        for start, end in ranges[1:]:
            address = f"{left}{start}:{right}{end}"
            for rule in sheet.conditional_formatting[key]:
                extended = copy(rule)
                extended.formula = [
                    Translator("=" + formula, origin=f"{left}{first}").translate_formula(f"{left}{start}")[1:]
                    for formula in rule.formula
                ]
                sheet.conditional_formatting.add(address, extended)


def apply_template_layout(book: Workbook, template: bytes) -> None:
    """Restore template dimensions, retaining generated hidden evidence columns."""
    from easm_agent.report_layout import load_report_layout
    from easm_agent.report_system_layout import canonical_workbook

    original = canonical_workbook(template)
    layout = load_report_layout()
    for sheet in book:
        for row in sheet:
            for cell in row:
                if not isinstance(cell, MergedCell) and (
                    (sheet.title in INTEGRATED_SHEETS and cell.row == 2) or (cell.font.i and not cell.font.b)
                ):
                    font = copy(cell.font)
                    font.name, font.sz = "Microsoft GothicNeo", 9
                    cell.font = font
        if sheet.title not in layout:
            raise ValueError(f"보고서 시트의 레이아웃 정의가 없습니다: {sheet.title}")
        reference_layout = layout[sheet.title]
        hidden_columns = {
            column for letter, dimension in sheet.column_dimensions.items() if dimension.hidden
            for column in range(
                dimension.min or column_index_from_string(letter),
                (dimension.max or column_index_from_string(letter)) + 1,
            )
        }
        sheet.sheet_format.defaultRowHeight = reference_layout["default_row_height"]
        sheet.column_dimensions.clear()
        for column in range(1, sheet.max_column + 1):
            letter = get_column_letter(column)
            reference = reference_layout["columns"].get(letter, {"width": 13, "hidden": False})
            dimension = sheet.column_dimensions[letter]
            dimension.width = reference["width"]
            dimension.hidden = column in hidden_columns or reference["hidden"]
            dimension.min = dimension.max = column
        last_row = max(sheet.max_row, max(map(int, reference_layout["row_heights"]), default=1))
        for row in range(1, last_row + 1):
            sheet.row_dimensions[row].height = reference_layout["row_heights"].get(
                str(row), reference_layout["default_row_height"],
            )
        if sheet.title not in original.sheetnames:
            continue
        source = original[sheet.title]
        for row in sheet.iter_rows(max_row=min(sheet.max_row, source.max_row), max_col=source.max_column):
            for cell in row:
                if not isinstance(cell, MergedCell):
                    alignment = copy(cell.alignment)
                    alignment.wrap_text = source[cell.coordinate].alignment.wrap_text
                    cell.alignment = alignment
    original.close()
    normalize_system_row_heights(book)


def normalize_system_row_heights(book: Workbook) -> None:
    rows = list(system_rows(book).values())
    if len(rows) <= 26:
        return
    book[RAW].column_dimensions["H"].width = 80
    sections = {
        RAW: ([raw_row_for_grade(row) + offset for row in rows for offset in (0, 1)], 100),
        MATRIX: ([row + 3 for row in rows], 33),
        GRADES: (rows, 47.25),
        "7_보고서 산출": ([*range(97, 123), *range(134, 160), *range(183, 183 + 2 * (len(rows) - 26))], 33),
        "7a_보고서 산출(범위·신뢰도)": ([*range(57, 83), *range(94, 94 + len(rows) - 26)], 33),
    }
    for name, (numbers, height) in sections.items():
        sheet = book[name]
        for row in numbers:
            sheet.row_dimensions[row].height = height
            for cell in sheet[row]:
                if isinstance(cell.value, str) and cell.data_type != "f" and len(cell.value) >= 28:
                    alignment = copy(cell.alignment)
                    alignment.wrap_text = True
                    cell.alignment = alignment
    trend = book["2a_월별 추이"]
    height = max(trend.row_dimensions[row].height or trend.sheet_format.defaultRowHeight for row in range(5, 11))
    for row in range(5, 11):
        trend.row_dimensions[row].height = height


def format_integrated_workbook(book: Workbook, definitions: dict[str, Any] | None = None) -> None:
    """Keep template structure and normalize colors within each input column."""
    from easm_agent.report_platform_menus import platform_menu_rows
    from easm_agent.report_template import COLLECTION_METHODS, collection_menu

    code_rows = system_rows(book)
    if definitions is None:
        installed = load_criteria()["items"]
        definitions = {code: installed[code] for code in code_rows}
    ranges = se_ranges(book)
    matrix_ranges = [(first + 3, last + 3) for first, last in ranges]
    matrix_rows = [row + 3 for row in code_rows.values()]
    last_raw_row = raw_row_for_grade(max(code_rows.values())) + 1
    def guidance_text(value: str) -> str:
        if len(code_rows) <= 26:
            return value
        return value.replace("26개 API 항목", f"{len(code_rows)}개 항목").replace(
            "26개 API 결과", f"{len(code_rows)}개 항목 결과",
        ).replace("26개", f"{len(code_rows)}개")

    for (name, address), value in workbook_guidance(definitions).items():
        value = guidance_text(value)
        book[name][address] = value
    for name in INTEGRATED_SHEETS:
        sheet = book[name]
        for row in sheet:
            for cell in row:
                if isinstance(cell, MergedCell):
                    continue
                if cell.fill.fgColor.type == "rgb" and cell.fill.fgColor.rgb == "FFFFC000":
                    cell.fill = copy(YELLOW)
                cell.comment = None
        if name in SHEET_GUIDES:
            sheet["A2"] = guidance_text(SHEET_GUIDES[name])
        if name in OVERVIEW_TAB_SHEETS:
            sheet.sheet_properties.tabColor = OVERVIEW_SHEET_COLOR
        elif name in SY_TAB_SHEETS:
            sheet.sheet_properties.tabColor = SY_SHEET_COLOR
        elif name in INTERVIEW_TAB_SHEETS:
            sheet.sheet_properties.tabColor = INTERVIEW_SHEET_COLOR
        elif name in REPORT_TAB_SHEETS:
            sheet.sheet_properties.tabColor = REPORT_SHEET_COLOR
        # Opening the file should land on 0_안내 with no other sheet highlighted/grouped.
        sheet.sheet_view.tabSelected = name == GUIDE
    book.active = book.index(book[GUIDE])
    if len(code_rows) > 26:
        book[GUIDE]["C12"] = book[GUIDE]["C12"].value + " 등급 대상만 단계·유형의 점수와 신뢰도 분모에 포함합니다."
    for name, title in (
        (RAW, "측정값·참고 지표 원천"),
        (MATRIX, "수집 상태 및 플랫폼별 분해 한계"),
        (GRADES, "구성·기록 판정 및 참고 지표"),
    ):
        book[name]["A1"] = f"{name} - System Evidence {len(code_rows)}개 {title}"
    book[GUIDE]["C33"] = (
        "단계 = 등급 대상의 점수 확인 비율, 전체 = 6개 단계 평균 "
        "(항목별 측정 범위 단순 평균은 2c 참고)"
    )
    for name, region in (
        ("1_진단 개요", "B5:B19"),
        ("1_진단 개요", "B23:D30"),
        ("1a_플랫폼 기준", "F5:G11"),
    ):
        for row in book[name][region]:
            for cell in row:
                font = copy(cell.font)
                font.color = INPUT_FONT_COLOR
                cell.font, cell.fill = font, copy(YELLOW)
    book[GUIDE]["C16"] = (
        "입력·참조 값 열 - 노란 채우기(FFF2CC) · 파란 글자(0070C0). "
        "같은 표의 같은 열은 빈 셀·참조 수식을 포함해 색상을 통일합니다."
    )
    book[GUIDE]["C17"] = (
        "계산 열 - 흰 바탕 · 검정 글자. 입력·참조 값 열에도 수식이 포함될 수 있으므로 "
        "수식 입력줄에서 확인하고 수식은 직접 수정하지 않습니다."
    )
    matrix = book[MATRIX]
    for row in matrix.iter_rows():
        for cell in row:
            if isinstance(cell, MergedCell) or cell.row == 1 or cell.font.name == "Microsoft GothicNeo" and cell.font.sz == 10.0:
                continue
            font = copy(cell.font)
            font.name, font.sz = "Microsoft GothicNeo", 10.0
            cell.font = font
    matrix.data_validations.dataValidation.clear()
    scope_validation = DataValidation(
        type="list", formula1='"○,△,X,미대상"', allow_blank=False, showDropDown=False,
        showInputMessage=True, promptTitle="수집 방식",
        prompt="○ 자동수집 · △ 운영자 직접 확인 · X 수집 불가 · 미대상 수집 범위 밖",
        showErrorMessage=True, errorStyle="stop", errorTitle="수집 방식 확인",
        error="○, △, X, 미대상 중 하나를 선택하세요.",
    )
    matrix.add_data_validation(scope_validation)
    for first, last in matrix_ranges:
        scope_validation.add(f"E{first}:K{last}")
    for key in list(matrix.conditional_formatting):
        rules = matrix.conditional_formatting[key]
        if str(key.sqref) == "E8:K33":
            kept = [
                rule for rule in rules if not any(
                    'SEARCH("E",' in formula or '"미대상"' in formula for formula in rule.formula
                )
            ]
            del matrix.conditional_formatting[str(key.sqref)]
            for rule in kept:
                rule.formula = [formula.replace('"A"', '"○"') for formula in rule.formula]
                matrix.conditional_formatting.add("E8:K33", rule)
    matrix.conditional_formatting.add("E8:K33", CellIsRule(
        operator="equal", formula=['"미대상"'],
        fill=PatternFill("solid", fgColor="FFF2F2F2"), font=Font(color="FF808080"),
    ))
    _extend_status_styles(matrix, matrix_ranges, FIRST_EXTRA_GRADE + 3)
    for number in matrix_rows:
        row = matrix[number][4:11]
        for cell in row:
            if cell.value == "해당 없음":
                cell.value = "미대상"
            elif cell.value == "A":
                cell.value = "○"
            elif cell.value not in ("○", "△", "X", "미대상"):
                cell.value = "X"
    matrix.column_dimensions["B"].width = 35
    matrix.column_dimensions["D"].width = 35
    for column in "QR":
        dimension = matrix.column_dimensions[column]
        dimension.width = 15
        dimension.min = dimension.max = column_index_from_string(column)
        for cell in matrix[column]:
            if cell.comment:
                cell.comment = None
    matrix.column_dimensions["AA"].hidden = True
    for matrix_row in matrix_rows:
        cell = matrix[f"D{matrix_row}"]
        alignment = copy(cell.alignment)
        alignment.horizontal = "left"
        cell.alignment = alignment
    raw = book[RAW]
    raw["I4"], raw["J4"] = "추출 일시 (KST)", "추출자"
    raw["L1"], raw["M4"], raw["N4"] = "easm_collected_at_utc", "easm_measurement_unit", "easm_currency"
    for address in ("L1", "L2", "M4", "N4"):
        raw[address].font = copy(raw["F5"].font)
    raw.column_dimensions.group("L", "N", hidden=True)
    for column, width in {
        "A": 11, "B": 6, "C": 9, "D": 32, "E": 46, "F": 13,
        "G": 15, "H": 48, "I": 21, "J": 15, "K": 65,
    }.items():
        dimension = raw.column_dimensions[column]
        dimension.width = width
        dimension.min = dimension.max = column_index_from_string(column)
    raw.row_dimensions[2].height = 30
    raw.row_dimensions[4].height = 18
    for column in "ABCDEFGHIJK":
        cell = raw[f"{column}4"]
        cell.border = Border(left=THIN, right=THIN if column == "K" else None, top=THIN, bottom=MEDIUM)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in range(5, last_raw_row + 1):
        raw.row_dimensions[row].height = 18
        value = raw[f"F{row}"]
        value.fill = copy(YELLOW)
        font = copy(value.font)
        font.color = INPUT_FONT_COLOR
        value.font = font
        code = raw[f"A{row}"].value
        config = definitions.get(code)
        offset = (row - 5) % 2
        if config:
            label = config.get("numerator") if offset == 0 else config.get("denominator")
            if label:
                prefix = f"{('분자', '분모')[offset]}: " if len(definitions) > 26 else ""
                raw[f"E{row}"] = prefix + label
        for column in ("M", "N"):
            raw[f"{column}{row}"].font = copy(value.font)
        if offset == 0 and (code in COLLECTION_METHODS or config):
            current = len(definitions) > 26
            menus = platform_menu_rows(code, config) if current and config else ()
            raw[f"H{row}"] = "\n".join(f"{platform}: {menu}" for platform, menu in menus) if menus else (
                collection_menu(code, config, current=current)
            )
        if raw[f"K{row}"].value == "not_found - 아직 수집하지 않음":
            raw[f"K{row}"] = "수집 전"
        raw[f"I{row}"].number_format = EXTRACTED_FORMAT
        bottom = MEDIUM if offset == 1 and len(definitions) <= 26 else THIN
        for column in "ABCDEFGHIJK":
            cell = raw[f"{column}{row}"]
            cell.border = Border(
                left=THIN, right=THIN if column == "K" else None, top=THIN, bottom=bottom,
            )
        for column, horizontal in (
            ("A", "center"), ("B", "center"), ("C", "center"), ("D", "left"), ("E", "left"),
            ("F", "center"), ("G", "center"), ("H", "left"), ("I", "left"), ("J", "left"), ("K", "left"),
        ):
            cell = raw[f"{column}{row}"]
            cell.alignment = Alignment(horizontal=horizontal, vertical="center", wrap_text=True)
    if raw.max_row > last_raw_row:
        raw.delete_rows(last_raw_row + 1, raw.max_row - last_raw_row)
    raw.data_validations.dataValidation.clear()
    raw.freeze_panes = "F5"
    raw.print_area = f"A1:K{last_raw_row}"
    raw.print_title_rows = "1:4"
    grades = book[GRADES]
    grades["J4"], grades["K4"], grades["L4"] = "수동 점수 (1~5)", "최종 판정", "수집결과 근거"
    if len(ranges) > 1:
        _copy_row_style(grades, 4, FIRST_EXTRA_GRADE - 1, values=True)
    _extend_status_styles(grades, ranges, FIRST_EXTRA_GRADE)
    grades.data_validations.dataValidation.clear()
    manual_validation = DataValidation(
        type="whole", operator="between", formula1="1", formula2="5", allow_blank=True,
        showInputMessage=True, promptTitle="△ 수동 점수",
        prompt="매트릭스에 △가 있는 항목만 반영됩니다. 1~5 정수를 입력하세요.",
        showErrorMessage=True, errorStyle="stop", errorTitle="수동 점수 확인",
        error="수동 점수는 1~5 정수여야 합니다.",
    )
    grades.add_data_validation(manual_validation)
    for row in code_rows.values():
        cell = grades[f"J{row}"]
        if grade_is_metric_only(book, row):
            final = grades[f"K{row}"]
            cell.font, cell.fill = copy(final.font), copy(final.fill)
            continue
        manual_validation.add(f"J{row}")
        font = copy(cell.font)
        font.color = INPUT_FONT_COLOR
        cell.font, cell.fill = font, copy(YELLOW)
    platform = book["1a_플랫폼 기준"]
    platform["J4"], platform["L4"], platform["M4"], platform["N4"] = (
        "자동수집 (○)", "운영자 직접 확인 (△)", "수집 불가 (X)", "미대상",
    )
    platform.column_dimensions["K"].hidden = True
    platform.column_dimensions["N"].hidden = False
    for row in range(4, 15):
        platform[f"K{row}"] = None
    for row in range(5, 12):
        for column, letter in (("J", "○"), ("L", "△"), ("M", "X"), ("N", "미대상")):
            platform[f"{column}{row}"] = "=" + "+".join(
                f"COUNTIF(INDEX('{MATRIX}'!$E${first}:$K${last},0,"
                f"MATCH($A{row},'{MATRIX}'!$E$6:$K$6,0)),\"{letter}\")"
                for first, last in matrix_ranges
            )
        platform[f"I{row}"] = f"=J{row}+L{row}"
    for row in (12, 13):
        for column in "IJLMN":
            platform[f"{column}{row}"] = f'=SUMIF($C$5:$C$11,$C{row},{column}$5:{column}$11)'
    for column in "IJLMN":
        platform[f"{column}14"] = f"=SUM({column}5:{column}11)"
    platform["H13"] = '=IF(AND(F14>0,ISNUMBER(F13)),F13/F14,"미확인")'
    scope_sheet = book["7a_보고서 산출(범위·신뢰도)"]
    for row in scope_sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                cell.value = re.sub(
                    r"(\$[A-Z]+\$8:\$[A-Z]+\$)27\b", r"\g<1>33", cell.value,
                )
    codes = list(code_rows)
    ordered = sorted(codes, key=lambda item: item[-2:])
    lifecycle_boundaries = {
        code for code, next_code in zip(ordered, [*ordered[1:], ""], strict=True)
        if code[:2] != next_code[:2]
    } if len(codes) == 41 else set()
    for index, code in enumerate(codes):
        grade_row = code_rows[code]
        row = 57 + index if index < 26 else 94 + index - 26
        if index >= 26:
            _copy_row_style(scope_sheet, 82, row, values=True)
            for column, source in zip("DE", "OT", strict=True):
                source_ref = f"'{MATRIX}'!{source}{grade_row + 3}"
                scope_sheet[f"{column}{row}"] = (
                    f'=IF(ISNUMBER({source_ref}),{source_ref},"미확인")' if column == "D" else f"={source_ref}"
                )
        scope_sheet[f"B{row}"], scope_sheet[f"C{row}"] = code, book[RAW][f"D{raw_row_for_grade(grade_row)}"].value
        boundary = code in lifecycle_boundaries if lifecycle_boundaries else (
            index == len(codes) - 1 or index == 25 or code[:2] != codes[index + 1][:2]
        )
        bottom = MEDIUM if boundary else THIN
        if lifecycle_boundaries:
            for cell in matrix[grade_row + 3][:11]:
                border = copy(cell.border)
                border.bottom = bottom
                cell.border = border
        for column in range(1, 6):
            scope_sheet.cell(row, column).border = Border(left=THIN, right=THIN, top=THIN, bottom=bottom)
        scope_sheet.row_dimensions[row].height = 28
    for column in range(1, 6):
        scope_sheet.cell(56, column).border = Border(left=THIN, right=THIN, top=MEDIUM, bottom=MEDIUM)
    report = book["7_보고서 산출"]
    report.freeze_panes = "A3"
    report.print_title_rows = "1:2"
    report.sheet_format.defaultRowHeight = 24
    for row in report:
        report.row_dimensions[row[0].row].height = 24
        for cell in row:
            if isinstance(cell, MergedCell):
                continue
            alignment = copy(cell.alignment)
            alignment.vertical, alignment.wrap_text = "center", False
            alignment.shrink_to_fit = cell.row == 4 or cell.row >= 15 and 3 <= cell.column <= 7
            cell.alignment = alignment
            if cell.row >= 15:
                cell.number_format = "General"
    for row in range(5, 12):
        for column in "CDEFHIJKLM":
            report[f"{column}{row}"].number_format = "0.0"
        report[f"G{row}"].number_format = "General"
    report["F11"], report["L11"] = "-", "-"
    report["G11"] = '=COUNTIF(G5:G10,"보정")&"개 단계 보정 · "&COUNTIF(G5:G10,"보류")&"개 단계 보류"'
    overall_note = "전체 실측은 26개 항목 평균." if len(code_rows) == 26 else "전체 실측은 확인된 등급 평균."
    report["A12"] = (
        '="보정: 괴리 ≥ "&TEXT(\'1_진단 개요\'!$B$34,"0.0")&" 및 신뢰도 "&\'1_진단 개요\'!$B$43&'
        '" 이상이면 실측 + "&TEXT(\'1_진단 개요\'!$B$35,"0.0")&'
        '", 그 외 프로세스 점수. 인터뷰 미입력 시 실측 기준 잠정. ' + overall_note + '"'
    )
    report["E15"] = "단위·표시 기준"
    for row in range(16, 182):
        if report[f"A{row}"].value is not None:
            report[f"E{row}"] = "원천 기준"
    report["C96"] = "System 실측 (확인된 등급 평균)"
    for row in range(123, 128):
        report[f"B{row}"] = "등급 대상 판정 분포"
    for row in range(128, 134):
        report[f"C{row}"] = "월별 원천의 생성·등록·배포 확인"
    report.column_dimensions["F"].width = 45
    report.column_dimensions["G"].width = 90
    scope_sheet["C56"] = "수집 항목"
    scope_sheet["E56"] = "확인 상태"
    scope_ranges = [(57, 82)] + ([(94, 93 + len(codes) - 26)] if len(codes) > 26 else [])
    ranges_d = ",".join(f"D{first}:D{last}" for first, last in scope_ranges)
    scope_sheet["A84"] = f"상세 장표 공통 - 전체 {len(codes)}개 항목 측정 범위 요약"
    for column, value in {
        "A": "p.12~p.15",
        "B": "=" + "+".join(f"COUNTA(B{first}:B{last})" for first, last in scope_ranges),
        "C": f'=IF(COUNT({ranges_d})>0,MIN({ranges_d}),"필수 값 미확인")',
        "D": f'=IF(COUNT({ranges_d})>0,MAX({ranges_d}),"필수 값 미확인")',
        "E": f"='{MATRIX}'!D46",
        "F": '=IF(E86=0,B86&"개 정보 확인 - 적용 범위·단위는 원천 참조",E86&"개 항목 정보 미확인 - 원천 사유 참조")',
    }.items():
        scope_sheet[f"{column}86"] = value
    for row in range(87, 90):
        for column in range(1, 7):
            cell = scope_sheet.cell(row, column)
            cell.value, cell.border, cell.fill = None, Border(), PatternFill()
    for row in (85, 86):
        for column in range(1, 7):
            scope_sheet.cell(row, column).border = Border(left=THIN, right=THIN, top=THIN, bottom=MEDIUM)
    # G8:G11 (Agent ID 보유 for non-MS platforms P4-P7) are intentionally always blank - there is
    # no collector for those platforms at all, mirroring F14's "MS Agent·후보 합계" scope (=F12).
    # G14 previously required all 7 platforms' G column non-blank, which it can never satisfy.
    platform["G14"] = "=G12"
    # B20 ("Agent ID 보유 연계") was converted to an informational readout (never literally "OK"),
    # but the template's conditional formatting still flags any non-"OK" text in B19:B20 as an
    # error - that made B20 permanently red regardless of the real data. Only B19 is a true check.
    cf = platform.conditional_formatting
    if "B19:B20" in (str(range_.sqref) for range_ in cf):
        rules = cf["B19:B20"]
        del cf["B19:B20"]
        for rule in rules:
            cf.add("B19", rule)

    # B20 ("Agent ID 보유 연계") was converted to an informational readout (never literally "OK"),
    # but the template's conditional formatting still flags any non-"OK" text in B19:B20 as an
    # error - that made B20 permanently red regardless of the real data. Only B19 is a true check.
    for rule_range in list(platform.conditional_formatting._cf_rules):
        if str(rule_range.sqref) == "B19:B20":
            rules = platform.conditional_formatting._cf_rules.pop(rule_range)
            platform.conditional_formatting._cf_rules[type(rule_range)("B19")] = rules

    # GRADES had only left/top thin borders (no right/bottom) - close the grid and add a
    # medium separator at the header and at each Demand/Design/Build/Deploy/Operate/Optimize
    # stage boundary, matching the RAW sheet's code-group border convention.
    grades = book[GRADES]
    stage_of = {row: code.split("-", 1)[0] for code, row in code_rows.items()}
    grade_boundaries = {code_rows[code] for code in lifecycle_boundaries}
    header_rows = {first - 1 for first, _ in ranges}
    for row in (*header_rows, *code_rows.values()):
        boundary = row in grade_boundaries if grade_boundaries else stage_of.get(row) != stage_of.get(row + 1)
        bottom = MEDIUM if row in header_rows or boundary else THIN
        for column in range(1, grades.max_column + 1):
            cell = grades.cell(row, column)
            if isinstance(cell, MergedCell):
                continue
            cell.border = Border(left=THIN, right=THIN, top=THIN, bottom=bottom)
    # A genuinely-collected zero total (denominator = 0, not "unknown") was showing "미확인" for
    # every share/rate in that table instead of 0 - fix the known zero-total share formulas.
    details = book["2b_세부 내역"]
    for numerator_col, denominator_cell, rows_ in (
        ("B", "$B$8", range(5, 8)), ("B", "$B$16", range(12, 16)), ("B", "$B$23", range(20, 23)),
    ):
        for row in rows_:
            details[f"C{row}"] = (
                f'=IF(AND(ISNUMBER({numerator_col}{row}),ISNUMBER({denominator_cell})),'
                f'IF({denominator_cell}>0,{numerator_col}{row}/{denominator_cell},0),"미확인")'
            )
    for row in range(28, 32):
        details[f"E{row}"] = (
            f'=IF(AND(ISNUMBER(D{row}),ISNUMBER($B${row})),IF($B${row}>0,D{row}/$B${row},0),"미확인")'
        )
    details["A1"] = "2b_세부 내역 - 전체 Agent 소유자·권한·플랫폼 상태·구성 점검"
    details["A18"] = "표3. Copilot 인벤토리 게시·채널 구성 - 사용 이력 아님"
    details["A20"], details["A21"], details["A22"] = (
        "게시 기록·채널 모두 확인", "게시 기록 있음·채널 없음", "미게시 초안",
    )
    details["A24"] = "수집 Copilot Agent 수"
    details["C24"] = None
    details["D24"] = "분류 합계 차이"
    details["E24"] = '=IF(COUNT(B23:B24)=2,B23-B24,"필수 값 미확인")'
    details["F24"] = "0이면 전체 인벤토리와 일치"
    details["A26"] = "표4. Copilot 구성 점검 - 실제 노출·조치 기록 아님"
    for column, label in zip("ABCDEF", (
        "수집 항목", "측정 대상 (건)", "조건 충족 (건)", "조건 미충족 (건)", "충족 비율", "측정 근거·한계",
    ), strict=True):
        details[f"{column}27"] = label
    for row in range(28, 33):
        details[f"D{row}"] = f'=IF(COUNT(B{row}:C{row})=2,B{row}-C{row},"필수 값 미확인")'
        details[f"E{row}"] = (
            f'=IF(COUNT(B{row}:C{row})=2,IF(B{row}>0,C{row}/B{row},0),"필수 값 미확인")'
        )
    details["A32"] = "점검 합계 (Agent 중복)"
    details["F32"] = "같은 Agent가 여러 구성 점검에 포함됩니다."
    for column, width in {"A": 40, "B": 16, "C": 16, "D": 18, "E": 17, "F": 62}.items():
        details.column_dimensions[column].width = width
    for row in range(28, 33):
        details.row_dimensions[row].height = 32
        details[f"F{row}"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    # "승인 요청 매칭"/"Agent별 식별 비용" require a separate approval-workflow or cost-attribution
    # dataset this system never collects (criteria.yaml explicitly forbids substituting Agent 365
    # publish-approval or current inventory for them) - replace the generic "미확인" fallback with
    # the real reason so it reads as "not collected", not an unexplained gap.
    trend = book["2a_월별 추이"]
    for row in range(5, 12):
        trend[f"D{row}"] = trend[f"D{row}"].value.replace('"미확인"', '"승인 워크플로 미수집"')
        trend[f"E{row}"] = trend[f"E{row}"].value.replace('"미확인"', '"승인 워크플로 미수집"')
        trend[f"J{row}"] = trend[f"J{row}"].value.replace('"미확인"', '"비용 귀속 자료 미수집"')
        trend[f"K{row}"] = trend[f"K{row}"].value.replace('"미확인"', '"비용 귀속 자료 미수집"')
    trend["K13"] = trend["K13"].value.replace('"미확인"', '"비용 귀속 자료 미수집"')


def is_integrated(book: Workbook) -> bool:
    return all(name in book.sheetnames for name in INTEGRATED_SHEETS)


PLATFORM_CODES = ("P1", "P2", "P3", "P4", "P5", "P6", "P7")
PLATFORM_NAMES = dict(zip(PLATFORM_CODES, (
    "Copilot Studio", "Agent Builder", "Foundry", "ChatGPT Enterprise", "Bedrock", "Snowflake", "Claude Enterprise",
), strict=True))
# Power Platform environment-level items: measured per environment, shared by Copilot Studio (P1) and Agent Builder (P2).
POWER_PLATFORM_CODES = ("DM-SY-01", "DS-SY-05", "BI-SY-12")
# Entra Agent ID-level items: decomposable by real identity-to-agent correlation (Copilot entra_agent_id, Foundry blueprint tags).
IDENTITY_CODES = ("DS-SY-06", "OE-SY-24", "OE-SY-25")


def matrix_exception_note(
    markers: dict[str, str], finding: Finding | None, identity_map: dict[str, str],
) -> tuple[str, str]:
    labels = {
        "permission_denied": "조회 권한 부족", "license_missing": "라이선스 필요",
        "feature_unavailable": "기능 미제공", "not_found": "필수 정보 미확인", "error": "조회 오류",
    }
    origins = {"copilot_studio": "P1", "agent_builder": "P2", "foundry": "P3",
               "AmazonBedrock": "P5", "SnowflakeAI": "P6"}
    reasons: dict[str, set[str]] = {}
    if finding and finding.measurement:
        for target in finding.measurement.targets:
            if target.status != "unknown":
                continue
            origin = target.observed.get("platform")
            platform = (origins.get(origin) if isinstance(origin, str) else None) or identity_map.get(
                target.subject.casefold()
            )
            reason_code = target.observed.get("field_reason")
            reason = labels.get(reason_code) if isinstance(reason_code, str) else None
            if platform and reason:
                reasons.setdefault(platform, set()).add(reason)
    failed: list[str] = []
    causes: dict[str, list[str]] = {}
    for platform, marker in markers.items():
        if marker != "X":
            continue
        name = PLATFORM_NAMES[platform]
        failed.append(name)
        known = reasons.get(platform, set())
        reason = "·".join(sorted(known)) or (
            labels.get(finding.reason, "필수 정보 미확인")
            if finding and not {"○", "△"}.intersection(markers.values()) else "필수 정보 미확인"
        )
        causes.setdefault(reason, []).append(name)
    if not failed:
        return "-", "-"
    return " · ".join(failed), " / ".join(
        reason if len(causes) == 1 else f"{'·'.join(names)}: {reason}" for reason, names in causes.items()
    )


def set_matrix_exception(
    sheet: Worksheet, row: int, markers: dict[str, str], finding: Finding | None, identity_map: dict[str, str],
) -> None:
    for column, value in zip("QR", matrix_exception_note(markers, finding, identity_map), strict=True):
        sheet[f"{column}{row}"] = value


def identity_platform_map(data: Collection) -> dict[str, str]:
    """Map each known Entra Agent Identity to its owning platform via real, already-collected linkage.

    Copilot Studio/Agent Builder agents carry entra_agent_id directly. Foundry agents are
    correlated through the same Blueprint-tag matching used to grade DP-SY-20 - no new heuristic.
    """
    from easm_agent.api_grading import agent_blueprint_ids

    mapping: dict[str, str] = {}
    for agent in data.copilot_agents:
        if agent.entra_agent_id and agent.platform in ("copilot_studio", "agent_builder"):
            mapping[agent.entra_agent_id.lower()] = "P1" if agent.platform == "copilot_studio" else "P2"
    foundry_agents = [agent for agent in data.agents if agent.platform == "foundry"]
    for identity in data.entra_agent_identities:
        key = identity.identity_id.lower()
        if key in mapping or not identity.blueprint_id:
            continue
        if any(identity.blueprint_id.lower() in agent_blueprint_ids(agent, data.entra_blueprints)
               for agent in foundry_agents):
            mapping[key] = "P3"
    return mapping


def platform_scope(
    code: str, ready: bool, config: dict[str, Any] | None = None,
    finding: Finding | None = None, data: Collection | None = None,
) -> dict[str, str]:
    """Separate failed reads (X) from explicitly excluded or absent populations (미대상)."""
    if finding and finding.scope == "out_of_scope":
        return dict.fromkeys(PLATFORM_CODES, "미대상")
    if config and config.get("governance_review"):
        result = dict.fromkeys(PLATFORM_CODES, "미대상")
        platforms = dict(zip(("P1", "P2", "P3", "P5", "P6"),
                             ("CopilotStudio", "AgentBuilder", "Foundry", "AmazonBedrock", "SnowflakeAI"), strict=True))
        targets = finding.measurement.targets if finding and finding.measurement else []
        for column, platform in platforms.items():
            if code == "DP-SY-22" and column not in ("P5", "P6"):
                continue
            observed = [target for target in targets if target.observed.get("platform") == platform]
            if observed or not ready:
                result[column] = "○" if observed and ready else "X"
        return result
    if config and config.get("registry_check"):
        from easm_agent.agent365_grading import EXTERNAL_REGISTRY_CHECKS

        result = dict.fromkeys(PLATFORM_CODES, "미대상")
        platforms = {"P1": "copilot_studio", "P2": "agent_builder", "P3": "foundry",
                     "P5": "AmazonBedrock", "P6": "SnowflakeAI"}
        complete = bool(data and data.facts.get("agent365_registry_complete") is True)
        if config["registry_check"] == "catalog_tool_governance":
            targets = finding.measurement.targets if finding and finding.measurement else []
            included = [target for target in targets if target.status != "excluded"]
            marker = (
                "○" if complete and included and all(
                    target.status in ("compliant", "non_compliant") for target in included
                ) else "X" if not complete or included else "미대상"
            )
            for platform in ("P1", "P2", "P3"):
                result[platform] = marker
            return result
        for platform, origin in platforms.items():
            if config["registry_check"] in EXTERNAL_REGISTRY_CHECKS and platform not in ("P5", "P6"):
                continue
            targets = [target for target in finding.measurement.targets
                       if target.observed.get("platform") == origin] if finding and finding.measurement else []
            included = [target for target in targets if target.status != "excluded"]
            if included:
                result[platform] = "○" if complete and all(
                    target.status in ("compliant", "non_compliant") for target in included
                ) else "X"
            elif not complete:
                result[platform] = "X"
        return result
    if code in POWER_PLATFORM_CODES:
        covered = {"P1", "P2"}
    elif code in IDENTITY_CODES or (config and config.get("copilot_inventory_check")):
        covered = {"P1", "P2", "P3"}
    else:
        covered = {"P3"}
    result = {platform: ("○" if ready else "X") if platform in covered else "미대상"
              for platform in PLATFORM_CODES}
    if code in POWER_PLATFORM_CODES and ready and data:
        sources = {"powerplatform.environments"}
        sources.update({
            "DM-SY-01": ("powerplatform.environment_roles", "powerplatform.dataverse_roles"),
            "DS-SY-05": ("powerplatform.dlp_policies",),
            "BI-SY-12": (),
        }[code])
        if any(read.source in sources and read.portal_pages for read in data.admin_evidence):
            result["P1"] = result["P2"] = "△"
    if code in IDENTITY_CODES and data:
        builders = [agent for agent in data.copilot_agents if agent.platform == "agent_builder"]
        if builders and all(
            agent.field_status.get("entra_agent_id")
            and agent.field_status["entra_agent_id"].reason == "feature_unavailable"
            for agent in builders
        ):
            result["P2"] = "미대상"
    if config and config.get("copilot_inventory_check") and finding and finding.measurement:
        for platform, origin in (("P1", "copilot_studio"), ("P2", "agent_builder")):
            targets = [
                target for target in finding.measurement.targets
                if target.observed.get("platform") == origin
            ]
            if targets and all(target.status == "excluded" for target in targets):
                result[platform] = "미대상"
                continue
            complete = data.facts.get("copilot_inventory_complete") if data else None
            if config["copilot_inventory_check"] == "blueprint" and data:
                complete = (
                    complete is True and data.facts.get("entra_agents_complete") is True
                    and data.facts.get("entra_blueprints_complete") is True
                )
            if config["copilot_inventory_check"] == "region" and data:
                complete = complete is True and any(
                    read.source == "powerplatform.environments" and read.completed for read in data.admin_evidence
                )
            if targets:
                source_kind = "△" if any(
                    target.observed.get("review_source") == "official_admin_portal_read" for target in targets
                ) else "○"
                result[platform] = source_kind if (
                    (complete is True or complete is None and ready)
                    and all(target.status != "unknown" for target in targets)
                ) else "X"
            elif complete is True and data and not any(
                agent.platform == origin for agent in data.copilot_agents
            ):
                result[platform] = "미대상"
    if data and finding and finding.measurement:
        from easm_agent.agent365_grading import CONNECTED_PLATFORMS

        for provider, platform in CONNECTED_PLATFORMS.items():
            records = [row for row in data.agent365_packages if row.platform == provider]
            if not records:
                continue
            targets_ = [row for row in finding.measurement.targets
                        if row.observed.get("platform") == provider]
            if not targets_ and not (config and config.get("connected_inventory_check")):
                continue
            result[platform] = (
                "미대상" if targets_ and all(row.status == "excluded" for row in targets_) else
                "○" if data.facts.get("agent365_registry_complete") is True and targets_
                and all(row.status in ("compliant", "non_compliant") for row in targets_) else "X"
            )
    return result


def platform_breakdown(
    code: str, finding: Finding | None, identity_map: dict[str, str],
    config: dict[str, Any] | None = None,
) -> dict[str, tuple[int, int] | None]:
    """Decompose one item's real measurement by platform using only already-collected linkage.

    Returns None per platform that is structurally out of this item's measurement scope
    (never a guess); counts are always a real subset of the saved numerator/denominator.
    """
    result: dict[str, tuple[int, int] | None] = dict.fromkeys(PLATFORM_CODES)
    measured = finding.measurement if finding else None
    if not measured or measured.unit != "count":
        return result
    if config and config.get("registry_check"):
        for platform, origin in (("P1", "copilot_studio"), ("P2", "agent_builder"), ("P3", "foundry"),
                                 ("P5", "AmazonBedrock"), ("P6", "SnowflakeAI")):
            targets = [target for target in measured.targets
                       if target.status != "excluded" and target.observed.get("platform") == origin]
            if targets and all(target.status in ("compliant", "non_compliant") for target in targets):
                result[platform] = (sum(target.status == "compliant" for target in targets), len(targets))
        return result
    if not measured.complete:
        return result
    if code in POWER_PLATFORM_CODES:
        if measured.numerator is not None and measured.denominator:
            result["P1"] = result["P2"] = (int(measured.numerator), int(measured.denominator))
        return result
    if config and (config.get("copilot_inventory_check") or config.get("connected_inventory_check")):
        tallies = {platform: [0, 0] for platform in ("P1", "P2", "P3", "P5", "P6")}
        for target in measured.targets:
            if target.status == "excluded":
                continue
            platform = {
                "copilot_studio": "P1", "agent_builder": "P2",
                "unclassified_copilot": None,
                "AmazonBedrock": "P5", "SnowflakeAI": "P6",
            }.get(target.observed.get("platform"), "P3")
            if platform is None:
                continue
            tallies[platform][1] += 1
            tallies[platform][0] += target.status == "compliant"
        for platform, (numerator, denominator) in tallies.items():
            result[platform] = (numerator, denominator)
        return result
    if code in IDENTITY_CODES:
        tallies = {platform: [0, 0] for platform in ("P1", "P2", "P3")}
        for target in measured.targets:
            platform = identity_map.get(target.subject.lower())
            if target.status == "excluded" or platform is None:
                continue
            tallies[platform][1] += 1
            if target.status == "compliant":
                tallies[platform][0] += 1
        for platform, (numerator, denominator) in tallies.items():
            result[platform] = (numerator, denominator)
        return result
    # Remaining items measure Azure AI resources/Foundry Agents - inherently P3-only in this system.
    if measured.numerator is not None and measured.denominator:
        result["P3"] = (int(measured.numerator), int(measured.denominator))
    return result


# 1_진단 개요 "라이선스 보유 현황" rows (B23:B30), one per product.
LICENSE_ROWS = {
    23: "m365", 24: "power_platform", 25: "entra", 26: "foundry",
    27: "defender", 28: "purview", 29: "agent365", 30: "cost_management",
}


def license_checks(data: Collection, findings: list[Finding]) -> dict[int, str | None]:
    """Cross-check the manually entered license Y/N rows against real collection evidence.

    Returns "Y"/"N" only where the evidence is unambiguous (a completed read, or a finding whose
    reason is explicitly license_missing); returns None when there is no reliable signal, so the
    manually entered value is left untouched rather than guessed.
    """
    by_code = {finding.se_code: finding for finding in findings}

    def by_facts(*keys: str) -> str | None:
        if not keys or any(data.facts.get(key) is not True for key in keys):
            return None
        return "Y"

    def by_codes(codes: tuple[str, ...]) -> str | None:
        relevant = [by_code[code] for code in codes if code in by_code
                    and not criteria_for(data)["items"].get(code, {}).get("registry_check")]
        if any(finding.reason == "license_missing" for finding in relevant):
            return "N"
        if any(finding.measurement and finding.measurement.complete for finding in relevant):
            return "Y"
        return None

    signals = {
        "m365": by_facts("copilot_inventory_complete"),
        "power_platform": by_codes(("DM-SY-01", "DS-SY-05", "BI-SY-12")),
        "entra": by_facts("entra_agents_complete", "entra_blueprints_complete"),
        "foundry": by_facts("agent_inventory_complete"),
        "defender": by_codes(("BI-SY-14", "OT-SY-37")),
        "purview": "Y" if any(
            read.source == "microsoft365.purview_audit_license" and read.completed and read.object_count
            for read in data.admin_evidence
        ) else None,
        "agent365": by_facts("agent365_registry_complete"),
        "cost_management": by_codes(("OT-SY-36", "OT-SY-38")),
    }
    return {row: signals[product] for row, product in LICENSE_ROWS.items()}


def criteria_for(data: Collection) -> dict[str, Any]:
    snapshot = data.assessment_provenance.criteria_snapshot if data.assessment_provenance else {}
    return snapshot if isinstance(snapshot.get("items"), dict) and snapshot["items"] else load_criteria()


def system_rows(book: Workbook) -> dict[str, int]:
    rows = {}
    for cell in book[GRADES]["A"][4:]:
        if isinstance(cell.value, str) and SE_CODE.fullmatch(cell.value):
            if cell.value in rows:
                raise ValueError(f"{GRADES}!{cell.coordinate}: SY 코드가 중복되었습니다.")
            rows[cell.value] = cell.row
    return rows


def raw_row_for_grade(row: int) -> int:
    index = row - 5 if row < FIRST_EXTRA_GRADE else row - FIRST_EXTRA_GRADE + 26
    return 5 + index * 2


def grade_is_metric_only(book: Workbook, row: int) -> bool:
    return book[GRADES][f"Z{row}"].value == "metric_only"


def se_ranges(book: Workbook) -> list[tuple[int, int]]:
    rows = list(system_rows(book).values())
    return [(5, min(LAST_LEGACY_GRADE, rows[-1]))] + (
        [(FIRST_EXTRA_GRADE, rows[-1])] if rows[-1] >= FIRST_EXTRA_GRADE else []
    )


def _copy_row_style(sheet, source: int, target: int, *, values: bool = False) -> None:
    for old in sheet[source]:
        cell = sheet.cell(target, old.column)
        cell._style = copy(old._style)
        if values:
            cell.value = old.value
    sheet.row_dimensions[target].height = sheet.row_dimensions[source].height


def configure_system_report_rows(book: Workbook) -> None:
    report, grades = book["7_보고서 산출"], book[GRADES]
    rows = system_rows(book)
    for index, (code, grade_row) in enumerate(rows.items()):
        report_row = 97 + index if index < 26 else 183 + index - 26
        detail_row = 134 + index if index < 26 else 183 + len(rows) - 26 + index - 26
        if index >= 26:
            _copy_row_style(report, 122, report_row)
            _copy_row_style(report, 159, detail_row)
        raw_row = raw_row_for_grade(grade_row)
        title = code + " " + str(grades[f"D{grade_row}"].value)
        descriptive = grade_is_metric_only(book, grade_row)
        for column, value in (
            ("A", "p.11"), ("B", "26개 항목 판정" if len(rows) == 26 else f"{len(rows)}개 항목 결과"), ("C", title),
            ("D", f"='{GRADES}'!K{grade_row}"), ("E", METRIC_ONLY if descriptive else "등급·충족률"),
            ("F", f"{GRADES}!K{grade_row} · H{grade_row}"),
            ("G", f"='{GRADES}'!H{grade_row}" if descriptive else
                  f'=IF(ISNUMBER(D{report_row}),"L"&TEXT(D{report_row},"0")&" · "&'
                  f'\'{GRADES}\'!H{grade_row},"N/A - 원천 판정 사유 참조")'),
        ):
            report[f"{column}{report_row}"] = value
        for column in "AB":
            report[f"{column}{report_row}"].border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
        reference = f"'{RAW}'!F{raw_row}"
        for column, value in (
            ("A", "p.11~p.15"), ("B", "항목별 원천 측정"), ("C", title),
            ("D", f'=IF({reference}="","필수 값 미확인",{reference})' if descriptive else
                  f'=IF(ISNUMBER({reference}),{reference},"필수 값 미확인")'),
            ("E", f"='{RAW}'!G{raw_row}"), ("F", f"{RAW}!F{raw_row}:F{raw_row+1}"),
            ("G", f"='{GRADES}'!H{grade_row}" if descriptive else
                  f'=IF(COUNT(\'{RAW}\'!F{raw_row}:F{raw_row+1})=2,'
                  f'TEXT({reference},"0.########")&" / "&'
                  f'TEXT(\'{RAW}\'!F{raw_row+1},"0.########")&" "&E{detail_row},"필수 값 미확인")'),
        ):
            report[f"{column}{detail_row}"] = value
        report[f"D{detail_row}"].number_format = book[RAW][f"F{raw_row}"].number_format


def prepare_assessment_template(book: Workbook, criteria: dict[str, Any]) -> None:
    """Prepare a blank distributed workbook without collecting or assigning evidence."""
    from easm_agent.report_values import configure_calculation_formulas

    book.properties.creator = "EASM"
    book.properties.lastModifiedBy = "EASM"
    configure_system_rows(book, criteria)
    format_integrated_workbook(book, criteria["items"])
    configure_system_report_rows(book)
    configure_calculation_formulas(book)
    normalize_system_row_heights(book)


SYSTEM_ITEM_PURPOSES = {
    "DM-SY-01": "관리 목록에서 각 Agent를 구별하고 어디서 언제 등록됐는지 확인합니다.",
    "DM-SY-02": "외부 연결 시각이 아니라 Bedrock·Snowflake 원본의 생성 시각을 확인합니다.",
    "DM-SY-03": "등록된 Agent를 업무 용도별로 찾을 수 있도록 분류가 입력됐는지 봅니다.",
    "DM-SY-04": "등록된 Agent의 거버넌스 유형 메타데이터(governanceMetadata)가 기록됐는지 봅니다.",
    "DS-SY-05": "환경별로 어떤 커넥터를 함께 사용할 수 있는지 정한 데이터 정책이 적용됐는지 봅니다.",
    "DS-SY-06": "Agent가 어디에서 만들어져 어떤 경로로 중앙 등록부에 들어왔는지 확인합니다.",
    "DS-SY-07": "Agent의 응답에 쓰는 모델이나 요청 처리 방식이 기록돼 있는지 확인합니다.",
    "DS-SY-08": "서비스에 접근할 수 있는 네트워크나 Agent를 사용할 수 있는 사람의 범위가 제한됐는지 봅니다.",
    "DS-SY-09": "Agent가 도구를 실행하거나 커넥터를 사용할 때 승인·동의가 필요한지 확인합니다.",
    "DS-SY-10": "외부 연결 주소가 HTTPS인지, 주소 자체에 인증정보가 들어 있지 않은지 확인합니다.",
    "DS-SY-11": "외부 Agent를 실행하는 방식(Bedrock) 또는 엔진 식별자(Snowflake)를 확인합니다.",
    "BI-SY-12": "등록만 된 Agent와 게시·배포 상태가 기록된 Agent를 구별합니다.",
    "BI-SY-13": "테스트 평가를 완료한 기록이 있는지 봅니다. 결과 합격 여부는 판단하지 않습니다.",
    "BI-SY-14": "관리자가 Agent 사용을 차단했는지 여부를 등록부에서 구별할 수 있는지 봅니다.",
    "BI-SY-15": "모델 배포에 활성 콘텐츠 필터가 연결됐는지 봅니다. 실제 차단 테스트는 아닙니다.",
    "BI-SY-16": "Agent의 버전이나 게시 시각을 확인해 어떤 버전이 사용되는지 추적할 수 있는지 봅니다.",
    "BI-SY-17": "Agent가 무슨 일을 하는지 설명하거나 어떻게 동작할지 지시한 기록이 있는지 봅니다.",
    "BI-SY-18": "조직 전체 또는 일부에 배포되는지, 일부라면 대상도 함께 지정됐는지 봅니다.",
    "BI-SY-19": "Agent 365 도구·커넥터 카탈로그가 관리자 차단 또는 전체 공개 제한으로 통제되는지 봅니다.",
    "DP-SY-20": "중앙에서 보는 Agent를 배포 신원, 청사진 또는 외부 원본과 연결할 수 있는지 봅니다.",
    "DP-SY-21": "같은 연결에서 동일한 외부 Agent가 중복 등록됐는지 확인합니다.",
    "DP-SY-22": "외부 원본의 생성·수정·수집 시각 순서가 유효한지 봅니다.",
    "DP-SY-23": "Agent 365 등록 패키지에 Entra Agent ID가 연결·기록됐는지 확인합니다.",
    "OE-SY-24": "운영 책임자를 찾을 수 있도록 Agent에 소유자가 기록됐는지 확인합니다.",
    "OE-SY-25": "사용 허용, 배포, 공유 대상을 구분하고 사용자와 그룹을 나눠 볼 수 있는지 봅니다.",
    "OE-SY-26": "같은 테넌트의 서로 다른 두 시점에서 등록 데이터를 비교할 수 있는지 봅니다.",
    "OE-SY-27": "서비스가 누구를 어떤 방식으로 인증하고 권한을 부여하는지 설정값을 봅니다.",
    "OE-SY-28": "AI 계정마다 문제를 감지할 활성 경보가 연결돼 있는지 확인합니다.",
    "OE-SY-29": "경보가 발생하면 작업 그룹을 통해 알림을 받을 대상이 지정됐는지 봅니다.",
    "OE-SY-30": "데이터가 처리되는 지역과, 해당하는 경우 로그를 보존하는 기간을 확인합니다.",
    "OE-SY-31": "사용 설정된 조건부 액세스 정책이 Agent ID를 명시적으로 대상으로 삼는지 봅니다.",
    "OE-SY-32": "최근 30일 활성 사용자 수가 반환됐는지 봅니다. 사용자 수가 0이어도 반환된 값입니다.",
    "OE-SY-33": "Agent 사용 허용 범위가 일부 사용자·그룹 또는 없음으로 제한됐는지 봅니다.",
    "OE-SY-34": "외부 Agent의 Bedrock 런타임 또는 Snowflake DB·스키마로 추적할 수 있는지 봅니다.",
    "OT-SY-35": "등록부의 생성·수정 시각이 올바른 순서인지 봅니다. 외부 원본 시각은 별도입니다.",
    "OT-SY-36": "AI 비용 중 공유 추정이 아니라 하나의 Agent에 연결할 수 있는 금액을 확인합니다.",
    "OT-SY-37": "구독에 AI 위협 방지와 보안 태세 관리 및 민감 데이터 검색이 설정됐는지 봅니다.",
    "OT-SY-38": "구독에 예산과 실제 지출·예측 지출 알림이 모두 설정됐는지 확인합니다.",
    "OT-SY-39": "최근 30일 세션 수를 반환한 Agent의 비율을 봅니다. 세션 합계는 아닙니다.",
    "OT-SY-40": "최근 30일 예외 건수를 반환한 Agent의 비율을 봅니다. 장애율은 아닙니다.",
    "OT-SY-41": "최근 30일 활성 사용자가 1명 이상 관측된 등록 Agent의 비율을 봅니다.",
}


def configure_system_rows(book: Workbook, criteria: dict[str, Any]) -> None:
    """Keep summary anchors stable; append a second grade/matrix item block as needed."""
    from easm_agent.agent365_grading import SYSTEM_REGISTRY_CHECKS
    from easm_agent.report_template import collection_method

    definitions = criteria["items"]
    grades, matrix, raw = (book[name] for name in (GRADES, MATRIX, RAW))
    raw["D4"], raw["E4"] = "수집 항목", "측정값 설명 (분자·분모)"
    extended = len(definitions) > 26
    if extended:
        raw["K4"] = "비고 (항목 설명)"
    matrix["B7"], matrix["D7"] = "수집 항목", "측정 대상"
    matrix["Q7"], matrix["R7"] = "수집 불가(X) 플랫폼", "수집 불가(X) 원인"
    grades["D4"] = "수집 항목"
    legacy = {code: row for code, row in system_rows(book).items() if row <= LAST_LEGACY_GRADE}
    if len(legacy) != 26 or not legacy.keys() <= definitions.keys():
        raise ValueError("통합 템플릿의 기존 SY 26개 코드가 평가 기준과 다릅니다.")
    from easm_agent.assessment_codes import CURRENT_TO_LEGACY

    extra = sorted((code for code in definitions if code not in legacy),
                   key=lambda code: CURRENT_TO_LEGACY.get(code, code)[-2:])
    if not extra:
        for sheet, last in ((grades, 60), (matrix, 50), (raw, 56),
                            (book["7_보고서 산출"], 182), (book["7a_보고서 산출(범위·신뢰도)"], 93)):
            if sheet.max_row > last:
                sheet.delete_rows(last + 1, sheet.max_row - last)
    else:
        _copy_row_style(matrix, 7, FIRST_EXTRA_GRADE + 2, values=True)
    types = {
        code: group for group, record in criteria.get("report_groups", {}).items()
        for code in record["codes"]
    }
    for row in range(45, 50):
        record = criteria.get("report_groups", {}).get(grades[f"A{row}"].value)
        if record:
            grades[f"B{row}"] = record["label"]
    stages = {"DM": "Demand", "DS": "Design", "BI": "Build", "DP": "Deploy",
              "OE": "Operate", "OT": "Optimize"}
    for code, row in (*legacy.items(), *zip(extra, range(FIRST_EXTRA_GRADE, FIRST_EXTRA_GRADE + len(extra)), strict=True)):
        definition = definitions[code]
        classification = definition.get("classification", "graded")
        matrix_row = row + 3
        raw_row = raw_row_for_grade(row)
        stage = stages[code[:2]]
        if code not in legacy:
            for sheet, source, target in ((grades, 30, row), (matrix, 33, matrix_row),
                                          (raw, 55, raw_row), (raw, 56, raw_row + 1)):
                _copy_row_style(sheet, source, target)
        title = definition["title"]
        grades[f"A{row}"], grades[f"B{row}"], grades[f"D{row}"], grades[f"Z{row}"] = (
            code, stage, title, classification,
        )
        if code in types:
            grades[f"C{row}"] = raw[f"B{raw_row}"] = raw[f"B{raw_row+1}"] = types[code]
        grades[f"E{row}"] = definition.get("product") or grades[f"E{row}"].value or collection_method(code, definition)
        matrix[f"A{matrix_row}"], matrix[f"B{matrix_row}"], matrix[f"C{matrix_row}"] = (
            f"='{GRADES}'!A{row}", title, stage,
        )
        matrix[f"D{matrix_row}"] = definition.get("denominator", METRIC_ONLY)
        matrix[f"Q{matrix_row}"], matrix[f"R{matrix_row}"] = "-", "-"
        for inner in (raw_row, raw_row + 1):
            raw[f"A{inner}"], raw[f"C{inner}"] = code, stage
            if raw[f"K{inner}"].value is None:
                raw[f"K{inner}"] = "수집 전"
        raw[f"D{raw_row}"], raw[f"D{raw_row+1}"] = title, None
        if classification == "metric_only":
            metric = criteria.get("report_items", {}).get(code, definition)
            unit = metric.get("unit", "ratio")
            raw[f"E{raw_row}"] = metric.get("metric", METRIC_ONLY)
            raw[f"E{raw_row+1}"] = "세부 기록 및 증적은 수집결과 근거 참조"
            _raw_unit(raw, raw_row, unit)
            for col in "GMN":
                raw[f"{col}{raw_row+1}"] = None
            raw[f"F{raw_row+1}"].number_format = "General"
            grades[f"G{row}"].number_format = _unit_format(unit)
            grades[f"H{row}"] = grades[f"H{row}"].value or "수집 전"
            grades[f"M{row}"] = definition["limit"]
        else:
            unit = _measurement_unit(code, definition)
            for offset, label in enumerate(("numerator", "denominator")):
                if label in definition:
                    raw[f"E{raw_row+offset}"] = definition[label]
                _raw_unit(raw, raw_row + offset, unit)
            matrix[f"D{matrix_row}"] = definition.get("denominator", matrix[f"D{matrix_row}"].value)
            grades[f"F{row}"] = definition["levels"]["L3"]
            for idx, level in enumerate(("L1", "L2", "L3", "L4", "L5"), 16):
                grades.cell(row, idx).value = definition["levels"][level]
            conditions = {rule["level"]: rule["when"]["coverage"] for rule in definition["rules"]}
            grades[f"N{row}"], grades[f"O{row}"] = conditions["L3"]["gte"], conditions["L4"]["gte"]
            grades[f"M{row}"] = grades[f"M{row}"].value or "수집 전"
            if extended:
                refreshed = (definition.get("governance_review") or definition.get("evaluation_version_match")
                             or (code in SYSTEM_REGISTRY_CHECKS
                                 and definition.get("registry_check") == SYSTEM_REGISTRY_CHECKS[code]))
                raw[f"K{raw_row}"] = definition["limit"] if refreshed else SYSTEM_ITEM_PURPOSES.get(code, title)
                raw[f"K{raw_row+1}"] = None
                raw[f"K{raw_row}"].comment = raw[f"K{raw_row+1}"].comment = None
        matrix[f"S{matrix_row}"] = matrix[f"S{matrix_row}"].value or "미확인"
        matrix[f"T{matrix_row}"] = matrix[f"T{matrix_row}"].value or "수집 전"
    grades.column_dimensions["Z"].hidden = True
    book["1a_플랫폼 기준"]["B18"] = len(definitions)


def copy_manual_inputs(book: Workbook, source: Path) -> None:
    from easm_agent.report_system_layout import canonical_workbook

    manual = canonical_workbook(source, rich_text=True)
    if not is_integrated(manual):
        manual.close()
        raise ValueError("수동 입력 원본에는 통합 14개 시트가 필요합니다.")
    expected = {book[PROCESS].cell(row, 3).value: row for row in range(5, 59)}
    incoming = {manual[PROCESS].cell(row, 3).value: row for row in range(5, 59)}
    if len(incoming) != 54 or incoming.keys() != expected.keys():
        manual.close()
        raise ValueError("수동 입력 원본의 인터뷰 54개 코드가 템플릿과 다릅니다.")
    for code, row in expected.items():
        for column in (4, 5, 6, 7, 8, 9, 13):
            book[PROCESS].cell(row, column).value = manual[PROCESS].cell(incoming[code], column).value
    for name, first, last, columns in (
        ("5_문서 실사", 5, 66, (1, 2, 3, 4, 5, 6, 7, 10)),
        ("6_인터뷰 기록", 5, 16, (1, 2, 3, 4, 5, 6)),
    ):
        for row in range(first, last + 1):
            for column in columns:
                book[name].cell(row, column).value = manual[name].cell(row, column).value
    for address in ("B5", "B6", "B7", "B8", "B10", "B15", "B16", "B17", "B18", "B19",
                    "B34", "B35", "B36", "B37", "B38", "B39", "B40", "B41", "B43"):
        book["1_진단 개요"][address] = manual["1_진단 개요"][address].value
    grade_codes = system_rows(manual)
    target_codes = system_rows(book)
    legacy = {code for code, row in target_codes.items() if row <= LAST_LEGACY_GRADE}
    if not legacy <= grade_codes.keys() or not grade_codes.keys() <= set(load_criteria()["items"]) | target_codes.keys():
        manual.close()
        raise ValueError("수동 입력 원본의 SY 코드가 평가 기준과 다릅니다.")
    from easm_agent.agent365_grading import AUTOMATIC_REGISTRY_CHECKS
    from easm_agent.report_values import system_grade

    source_matrix_rows = {}
    for cell in manual[MATRIX]["A"][7:]:
        value = cell.value
        if not isinstance(value, str):
            continue
        linked = re.fullmatch(rf"='{re.escape(GRADES)}'!\$?A\$?(\d+)", value)
        code = manual[GRADES].cell(int(linked[1]), 1).value if linked else value
        if code not in grade_codes:
            continue
        if code in source_matrix_rows:
            manual.close()
            raise ValueError(f"{MATRIX}!{cell.coordinate}: 수집 방식의 SY 코드가 중복되었습니다.")
        source_matrix_rows[code] = cell.row
    for code, row in target_codes.items():
        if code not in grade_codes or grade_is_metric_only(book, row):
            continue
        incoming_row = grade_codes[code]
        if grade_is_metric_only(manual, incoming_row):
            continue
        if code in AUTOMATIC_REGISTRY_CHECKS and manual[GRADES].cell(incoming_row, 4).value != book[GRADES].cell(row, 4).value:
            continue
        if code not in source_matrix_rows:
            manual.close()
            raise ValueError(f"{MATRIX}: {code} 수집 방식 행이 없습니다.")
        source_row = source_matrix_rows[code]
        system_grade(manual, incoming_row, matrix_row=source_row)
        book[GRADES][f"J{row}"] = manual[GRADES].cell(incoming_row, 10).value
        matrix_row = row + 3
        marker = manual[MATRIX][f"AA{source_row}"].value
        legacy = str(manual[MATRIX][f"Z{source_row}"].value or "")
        if marker is None and re.fullmatch(r"[E-K](?:,[E-K])*", legacy):
            marker = legacy
        automatic = set(str(marker or "").split(","))
        score_entered = manual[GRADES][f"J{incoming_row}"].value not in (None, "")
        for column in "EFGHIJK":
            value = manual[MATRIX][f"{column}{source_row}"].value
            if value in ("E", "△") and (column not in automatic or score_entered):
                book[MATRIX][f"{column}{matrix_row}"] = "△"
    from easm_agent.report_layout import PLATFORM_ORDER, PLATFORM_SHEET

    reordered = manual[PLATFORM_SHEET]["G4"].value == "생성·등록·배포 확인"
    for name in INTEGRATED_SHEETS:
        for row in manual[name]:
            for source_cell in row:
                if source_cell.has_style and source_cell.row <= book[name].max_row:
                    column = source_cell.column
                    if name == PLATFORM_SHEET and reordered and column <= len(PLATFORM_ORDER):
                        column = PLATFORM_ORDER[column - 1]
                    target = book[name].cell(source_cell.row, column)
                    font = copy(target.font)
                    font.name, font.sz = source_cell.font.name, source_cell.font.sz
                    target.font = font
    manual.close()


def _unified_agent_details(book: Workbook, data: Collection) -> None:
    from easm_agent.report_agent_inventory import agent_report_records

    sheet = book["2b_세부 내역"]
    records = agent_report_records(data)
    if not records:
        sheet.print_area = "A1:F32"
        return
    sheet["A35"] = "표5. 전체 관측 Agent 상세 - MS·이기종 통합, 미확인은 사유 유지"
    sheet["A35"]._style = copy(sheet["A26"]._style)
    sheet.merge_cells("A35:M35")
    headers = (
        "플랫폼", "Agent", "ID 종류", "Agent ID (SHA256)", "모델",
        "버전", "버전 종류", "생성·등록·배포 상태", "생성 시각 (KST)", "최근 사용 (KST)",
        "지역", "소유자 기록", "비고",
    )
    for column, title in enumerate(headers, 1):
        sheet.cell(36, column, title)._style = copy(sheet["A27"]._style)
    for row, record in enumerate(records, 37):
        values = (
            record.platform, record.name, record.identifier_kind, record.identifier_sha256 or "미확인",
            record.model or "미확인", record.version or "미확인", record.version_kind,
            record.lifecycle_status,
            record.created_at.astimezone(KST).replace(tzinfo=None) if record.created_at else "미확인",
            record.last_used_at.astimezone(KST).replace(tzinfo=None) if record.last_used_at else "미확인",
            record.region or "미확인",
            "있음" if record.owner_present is True else "없음" if record.owner_present is False else "미확인",
            record.lifecycle_basis + ". 최근 사용: " + record.last_used_basis,
        )
        for column, value in enumerate(values, 1):
            cell = sheet.cell(row, column)
            cell._style = copy(sheet["B28"]._style)
            cell.value = redact(value)
            if isinstance(cell.value, str):
                cell.data_type = "s"
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)
            if column in (9, 10) and not isinstance(value, str):
                cell.number_format = (
                    "yyyy-mm-dd" if column == 10 and record.last_used_source == "agent365" else EXTRACTED_FORMAT
                )
        sheet.cell(row, 2).comment = Comment("증적: " + "; ".join(record.evidence_refs), "EASM")
        sheet.cell(row, 8).comment = Comment(record.lifecycle_basis, "EASM")
        sheet.cell(row, 10).comment = Comment(
            record.last_used_basis + "\n증적: " + "; ".join(record.evidence_refs), "EASM",
        )
        sheet.cell(row, 14, int(record.lifecycle_confirmed) if record.lifecycle_confirmed is not None else None)
    sheet["N36"] = "easm_lifecycle_confirmed"
    sheet.column_dimensions["N"].hidden = True
    sheet.print_area = f"A1:M{max(36, 36 + len(records))}"


def populate_integrated(book: Workbook, data: Collection, findings: list[Finding]) -> dict[str, int]:
    """Write observed values only; nulls stay blank with explicit reasons."""
    criteria = criteria_for(data)
    definitions = criteria["items"]
    rows = system_rows(book)
    if set(rows) != set(definitions):
        raise ValueError("통합 템플릿의 SY 코드가 평가 기준과 다릅니다.")
    if len({finding.se_code for finding in findings}) != len(findings):
        raise ValueError("수집 결과의 SY 코드가 중복되었습니다.")
    if any(finding.se_code not in rows for finding in findings):
        raise ValueError("평가 결과 템플릿에 없는 SY 코드가 수집 결과에 포함되었습니다.")
    from easm_agent.agent365_grading import CONNECTED_PLATFORMS
    from easm_agent.report_agent_inventory import agent_report_records, monthly_inventory_cost
    from easm_agent.report_excel import readable
    format_integrated_workbook(book, definitions)
    by_code = {finding.se_code: finding for finding in findings}
    report_metrics = {metric.key: metric for metric in supplemental_metrics(data, criteria)}
    datasets = {(dataset.code, dataset.kind == "governance_review"): dataset for dataset in data.report_evidence}
    observed_records = agent_report_records(data)
    if definitions["DM-SY-01"].get("registry_check"):
        book[GUIDE]["A2"] = (
            book[GUIDE]["A2"].value + " MS·이기종 공통 항목은 Agent 365 등록부 기준이며 "
            "등록부와 관측 인벤토리의 대상 범위를 구분합니다."
        )
        book[MATRIX]["A2"] = (
            book[MATRIX]["A2"].value + " 공통 항목은 MS·이기종 모두 Agent 365 등록부 기준. "
            "상단 관측 Agent 수와 항목별 등록 패키지 분모를 구분합니다."
        )
    instant = data.collected_at.astimezone(UTC).isoformat()
    extracted = data.collected_at.astimezone(KST).replace(tzinfo=None)
    book[RAW]["L2"] = instant

    def put(name: str, address: str, value: Any) -> None:
        cell = book[name][address]
        cell.value = redact(value)
        if cell.fill.fgColor.type == "rgb" and cell.fill.fgColor.rgb[-6:] in ("FFF2CC", "FFC000"):
            cell.fill = copy(YELLOW)

    put("1_진단 개요", "B9", extracted)
    if definitions["DM-SY-01"].get("registry_check"):
        book["1_진단 개요"]["B9"].comment = Comment(
            "기본 수집 시각입니다. Agent 365 새 조회 시각은 각 공통 항목의 RAW 추출 일시와 증적을 참조합니다. "
            "이전 Azure·Copilot 증적을 새로 수집한 것으로 표시하지 않습니다.", "EASM")
    book["1_진단 개요"]["B9"].number_format = EXTRACTED_FORMAT
    put("1_진단 개요", "B11", "EASM 자동수집 · 인터뷰")
    put("1_진단 개요", "B12", len(data.evidence_sources))
    put("1_진단 개요", "A14", "생성·등록·배포 확인 Agent 수")
    put("1_진단 개요", "B14", '=IF(COUNT(\'1a_플랫폼 기준\'!P5:P11)=0,"미확인",'
        'SUM(\'1a_플랫폼 기준\'!P5:P11))')
    put("1_진단 개요", "C14", "실행·채널 게시 별도")
    # Cross-check manually entered license possession (Y/N) against real collection evidence:
    # override only when clear evidence exists (a completed read vs a license_missing reason);
    # otherwise leave the existing manual entry untouched.
    license_overrides = license_checks(data, findings)
    for row, verdict in license_overrides.items():
        if verdict is not None:
            put("1_진단 개요", f"B{row}", verdict)
    put("1_진단 개요", "A28", "Microsoft Purview (Audit 라이선스)")
    put("1_진단 개요", "D28", "Graph 구독 SKU - 감사 활성화·DSPM for AI 정책 미평가")
    purview = next((read for read in data.admin_evidence if read.source == "microsoft365.purview_audit_license"), None)
    if purview is not None:
        reason = purview.reason or ("not_found" if purview.object_count == 0 else None)
        detail = f"자동 확인 불가 ({reason}). " if reason else ""
        book["1_진단 개요"]["B28"].comment = Comment(
            f"{detail}{purview.detail}\n조회: {purview.observed_at.isoformat()}", "EASM",
        )
    # The "연계 · 검증" cross-check compared two genuinely different populations (G14 = all MS
    # platforms' Agent ID holders vs DP-SY-20 = Azure Blueprint-linked Foundry agents only), so it
    # could never resolve to "OK" by design - replaced with an informational, non-judgmental readout.
    dp_sy_15_row = rows.get("DP-SY-20")
    if dp_sy_15_row is not None:
        dp_sy_15_raw_row = raw_row_for_grade(dp_sy_15_row)
        platform_sheet = book["1a_플랫폼 기준"]
        platform_sheet["B20"] = (
            f'="G14 "&$G$14&"건 · DP-SY-20 "&\'{RAW}\'!$F${dp_sy_15_raw_row}&"건 (참고용, 범위 다름)"'
        )
        platform_sheet["D20"] = (
            f"G14(플랫폼별 원본 Agent 식별자 확인 수 합계)와 {RAW} DP-SY-20 "
            f"'{definitions['DP-SY-20']['title']}'({RAW}!F{dp_sy_15_raw_row})는 보유·연결 확인의 조건과 모집단이 "
            "다른 별도 지표입니다. Agent Builder의 신원 필드 미적용은 실패로 보지 않습니다."
        )
    identity_map = identity_platform_map(data)
    low_confidence_rows: list[int] = []
    for code, row in rows.items():
        finding = by_code.get(code)
        config = definitions[code]
        measured = finding.measurement if finding else None
        first = raw_row_for_grade(row)
        matrix_row = row + 3
        dataset = datasets.get((code, config.get("governance_review") is True))
        provider_status = {
            column: observed for provider, column in CONNECTED_PLATFORMS.items()
            if (observed := (
                catalog_publish_status(data, provider) if code == "DP-SY-23" and not config.get("registry_check")
                else external_evidence_status(dataset, provider) if dataset is not None else None
            )) is not None
        }
        provider_note = " · ".join(f"{key}: {value[1]}" for key, value in provider_status.items())
        if grade_is_metric_only(book, row):
            definition = criteria.get("report_items", {}).get(code, config)
            metric = report_metrics.get(definition.get("metric"))
            value = metric.value if metric else None
            reason = (metric.reason if metric else None) or (finding.reason if finding else None) or "not_found"
            note = "정보 확인 · 등급 산정 제외" if value is not None else readable(reason)
            if value is None and provider_note:
                note += " - " + provider_note
            unit = metric.unit if metric else definition.get("unit", "ratio")
            display = (
                f"{value:.2%}" if unit == "ratio" and type(value) in (float, int)
                else str(value) + (f" {_unit_label(unit, None)}" if unit in ("months", "count") else "")
            ) if value is not None else readable(reason)
            if code == "DP-SY-23" and value is None and provider_status and all(
                marker == "미대상" for marker, _ in provider_status.values()
            ):
                note += " - 연결 플랫폼의 게시 요청은 미대상"
            put(RAW, f"F{first}", value if value is not None else readable(reason))
            if isinstance(value, str):
                book[RAW][f"F{first}"].data_type = "s"
            _raw_unit(book[RAW], first, unit)
            put(RAW, f"K{first}", note)
            metric_key = definition.get("metric", "")
            total = report_metrics.get(metric_key + ".total")
            second = first + 1
            if code in ("DS-SY-11", "DP-SY-22", "DP-SY-23", "OE-SY-33"):
                put(RAW, f"E{second}", "원천 조회 대상 수")
                put(RAW, f"F{second}", total.value if total and total.value is not None else readable(reason))
                put(RAW, f"K{second}", note)
                _raw_unit(book[RAW], second, "count")
            else:
                put(RAW, f"F{second}", "미대상")
                put(RAW, f"K{second}", "단일 참고 지표 - 두 번째 입력값을 사용하지 않음")
            if dataset and dataset.period_end:
                put(RAW, f"I{first}", dataset.period_end.astimezone(KST).replace(tzinfo=None))
                book[RAW][f"I{first}"].comment = Comment("원천 관측 기간 종료 시각", "EASM")
            limit = metric.limitation if metric else config["limit"]
            refs = metric.evidence_refs if metric else finding.evidence_refs if finding else []
            book[RAW][f"D{first}"].comment = Comment(redact(limit + "\n증적: " + "; ".join(refs))[:30000], "EASM")
            for col, result in (("G", value), ("H", display), ("M", limit), ("W", "N"),
                                ("X", reason if value is None else None)):
                put(GRADES, f"{col}{row}", result)
            if isinstance(value, str):
                book[GRADES][f"G{row}"].data_type = "s"
            book[GRADES][f"G{row}"].number_format = _unit_format(unit, value)
            scope = (
                {platform: ("○" if value is not None else "X") if platform in ("P1", "P2") else "미대상"
                 for platform in PLATFORM_CODES}
                if code in ("DP-SY-22", "DS-SY-11", "OE-SY-33") else dict.fromkeys(PLATFORM_CODES, "미대상")
            )
            if code == "OT-SY-41" and value is not None and dataset and dataset.source_ref == "azure-costmanagement-2023-03-01":
                scope["P3"] = "○"
            scope.update({key: value[0] for key, value in provider_status.items()})
            for col, platform in zip("EFGHIJK", PLATFORM_CODES, strict=True):
                put(MATRIX, f"{col}{matrix_row}", scope[platform])
            for col, result in (("S", "높음" if value is not None else "미확인"),
                                ("T", note), ("Z", f'=A{matrix_row}&" "&B{matrix_row}')):
                put(MATRIX, f"{col}{matrix_row}", result)
            set_matrix_exception(book[MATRIX], matrix_row, scope, finding, identity_map)
            if value is None:
                low_confidence_rows.append(matrix_row)
            continue
        ready = bool(
            finding and measured and measured.complete and finding.reason is None
            and finding.metric_value is not None and measured.numerator is not None
            and measured.denominator is not None and measured.denominator > 0
        )
        if ready and not math.isclose(measured.numerator / measured.denominator, finding.metric_value):
            raise ValueError(f"{code}: 충족률과 분자·분모가 일치하지 않습니다.")
        note = (
            "Agent 365 등록부 API 기준" if config and config.get("registry_check") else
            "승인 관리자 읽기 증적 기준" if code in ("DM-SY-01", "DS-SY-05", "BI-SY-12") else
            "동일 통화 비용 기준" if measured and measured.unit == "amount" else "API 조회 범위 기준"
        ) if ready else readable(finding.reason if finding and finding.reason else "not_found")
        if not ready and row >= FIRST_EXTRA_GRADE and measured and measured.reason:
            note += " - " + measured.reason
        unit = measured.unit if measured else _measurement_unit(code, config)
        currency = measured.currency if measured else None
        observations = [data.collected_at]
        if config and (config.get("connected_inventory_check") or config.get("registry_check")):
            observed = timestamp(data.facts.get("agent365_collected_at"))
            if observed is not None:
                observations.append(observed)
        if (code in POWER_PLATFORM_CODES and not (config and config.get("registry_check"))) \
                or config and config.get("copilot_inventory_check") == "region":
            sources = {"powerplatform.environments"}
            if code == "DM-SY-01":
                sources.update(("powerplatform.environment_roles", "powerplatform.dataverse_roles"))
            elif code == "DS-SY-05":
                sources.add("powerplatform.dlp_policies")
            observations.extend(read.observed_at for read in data.admin_evidence if read.source in sources)
        if config and config.get("copilot_inventory_check"):
            observations.extend(
                observed_instant for status in data.facts.get("copilot_inventory_status", [])
                if (observed_instant := timestamp(status.get("observed_at"))) is not None
            )
            if config["copilot_inventory_check"] == "evaluation":
                observations.extend(
                    review.observed_at for review in data.copilot_reviews
                    if finding and set(review.evidence_refs) & set(finding.evidence_refs)
                )
        row_extracted = max(observations).astimezone(KST).replace(tzinfo=None)
        for offset, value in enumerate((
            measured.numerator if ready else None, measured.denominator if ready else None,
        )):
            number = first + offset
            status_label = readable(finding.reason if finding and finding.reason else "not_found")
            put(RAW, f"F{number}", status_label if value is None and len(rows) > 26 else value)
            put(RAW, f"I{number}", row_extracted)
            put(RAW, f"J{number}", "EASM 자동화 모듈")
            if len(rows) > 26:
                book[RAW][f"K{number}"].comment = Comment(redact(note)[:30000], "EASM") if note else None
            else:
                put(RAW, f"K{number}", note)
            _raw_unit(book[RAW], number, unit, currency)
            if config:
                if offset:
                    put(RAW, f"H{number}", None)
                if offset == 0:
                    book[RAW].row_dimensions[number].height = 34
                    summaries = [
                        {"platform": target.observed.get("platform", "Azure"),
                         "status": target.status, "values": target.observed, "reason": target.reason}
                        for target in measured.targets
                    ] if measured else []
                    comment = config["limit"] + "\n통합 대상별 관측:\n" + json.dumps(
                        redact(summaries), ensure_ascii=False, default=str,
                    )
                    book[RAW][f"D{number}"].comment = Comment(
                        comment if len(comment) <= 30000 else config["limit"] + "\n전체 대상별 값은 2b·수집결과 근거·원본 JSON 참조",
                        "EASM",
                    )
        # A saved grade is authoritative, even when its historical measurement is absent.
        score = int(finding.level[1:]) if finding and finding.level != "N/A" else None
        put(GRADES, f"U{row}", score)
        put(GRADES, f"V{row}", finding.metric_value if ready else None)
        put(GRADES, f"W{row}", "Y" if finding and finding.level != "N/A" else "N")
        put(GRADES, f"X{row}", finding.reason if finding else "not_found")
        put(GRADES, f"M{row}", (
            config["levels"][finding.level] if ready and config else
            f"저장된 {finding.level} 판정 - 측정값 확인 필요" if finding and finding.level != "N/A" else note
        ))
        put(GRADES, f"Y{row}", finding.next_step if finding else "수집 대상·권한 확인 후 재수집")
        put(MATRIX, f"M{matrix_row}", measured.denominator if ready else None)
        put(MATRIX, f"N{matrix_row}", measured.numerator if ready else None)
        put(MATRIX, f"O{matrix_row}", 1 if ready else None)
        put(MATRIX, f"S{matrix_row}", "높음" if ready else "미확인")
        status = "별도 원천 정보 확인" if config.get("requires") == "report_evidence" else "API 정보 확인"
        put(MATRIX, f"T{matrix_row}", status if ready else "판정 보류")
        put(MATRIX, f"W{matrix_row}", "API 판정" if score is not None else "판정 보류")
        put(MATRIX, f"P{matrix_row}", (
            sum(target.status == "unknown" for target in measured.targets) if measured else None
        ))
        scope_map = (
            dict.fromkeys(PLATFORM_CODES, "미대상")
            if row >= FIRST_EXTRA_GRADE and not (config.get("registry_check") or config.get("governance_review")) else
            platform_scope(code, ready, config, finding, data)
        )
        if code == "OE-SY-31" and measured:
            for platform in ("P1", "P2", "P3"):
                targets = [target for target in measured.targets if identity_map.get(target.subject.casefold()) == platform
                           and target.status != "excluded"]
                if targets:
                    scope_map[platform] = "○" if all(
                        target.status in ("compliant", "non_compliant") for target in targets
                    ) else "X"
        if row >= FIRST_EXTRA_GRADE:
            scope_map.update({key: value[0] for key, value in provider_status.items()})
        automatic_reviews = []
        displayed_markers = {}
        for column, platform in zip("EFGHIJK", PLATFORM_CODES, strict=True):
            existing = book[MATRIX][f"{column}{matrix_row}"].value
            value = "△" if existing in ("E", "△") else scope_map[platform]
            put(MATRIX, f"{column}{matrix_row}", value)
            displayed_markers[platform] = value
            if existing not in ("E", "△") and value == "△":
                automatic_reviews.append(column)
        put(MATRIX, f"AA{matrix_row}", ",".join(automatic_reviews) or None)
        put(MATRIX, f"Z{matrix_row}", f'=A{matrix_row}&" "&B{matrix_row}')
        put(MATRIX, f"L{matrix_row}",
            f'=COUNTIF(E{matrix_row}:K{matrix_row},"○")+COUNTIF(E{matrix_row}:K{matrix_row},"△")')
        set_matrix_exception(book[MATRIX], matrix_row, displayed_markers, finding, identity_map)
        if not ready:
            low_confidence_rows.append(matrix_row)
    # p.9 III "항목별 측정 범위 · 신뢰도" table surfaces up to the first 10 non-"높음" rows, in order.
    for rank, matrix_row in enumerate(low_confidence_rows[:10], 1):
        put(MATRIX, f"X{matrix_row}", rank)

    copilot_complete = data.facts.get("copilot_inventory_complete") is True
    inventory_complete = data.facts.get("agent_inventory_complete") is True
    for row, records, complete in (
        (5, [agent for agent in data.copilot_agents if agent.platform == "copilot_studio"], copilot_complete),
        (6, [agent for agent in data.copilot_agents if agent.platform == "agent_builder"], copilot_complete),
        (7, [agent for agent in data.agents if agent.platform == "foundry"], inventory_complete),
    ):
        put("1a_플랫폼 기준", f"F{row}", len(records) if complete else None)
        linked: int | float | None = None
        if row < 7 and complete:
            linked = sum(bool(agent.entra_agent_id) for agent in records)
        elif row == 7:
            finding = by_code.get("DP-SY-20")
            if finding and finding.measurement and finding.measurement.complete:
                from easm_agent.api_grading import agent_has_entra_identity

                linked = sum(agent_has_entra_identity(agent, data.entra_blueprints) for agent in records)
        put("1a_플랫폼 기준", f"G{row}", linked)


    external_packages = [p for p in data.agent365_packages if p.platform in CONNECTED_PLATFORMS]
    if external_packages:
        for provider, row, label in (
            ("AmazonBedrock", 9, "Amazon Bedrock Classic·AgentCore"),
            ("SnowflakeAI", 10, "Snowflake Cortex Agents"),
        ):
            packages = [p for p in external_packages if p.platform == provider]
            put("1a_플랫폼 기준", f"B{row}", label)
            put("1a_플랫폼 기준", f"D{row}", "Agent 365 API")
            put("1a_플랫폼 기준", f"E{row}", "동기화된 등록 패키지 목록·상세 (고유 Agent 대사와 구분)")
            put("1a_플랫폼 기준", f"F{row}", len(packages)
                if data.facts.get("agent365_registry_complete") is True else None)
            put("1a_플랫폼 기준", f"G{row}", len(packages)
                if packages and data.facts.get("agent365_registry_complete") is True
                and all(p.connected_metadata.source_agent_id_sha256 for p in packages) else None)
        for column in "FG":
            put("1a_플랫폼 기준", f"{column}13",
                f'=IF(COUNT({column}9:{column}10)=2,SUM({column}9:{column}10),"필수 값 미확인")')
        put("1a_플랫폼 기준", "F14", "=SUM(F12,F13)")
        put("1a_플랫폼 기준", "G14",
            '=IF(COUNT(G12:G13)=2,SUM(G12:G13),"미확인")')
        put("1a_플랫폼 기준", "A14", "관측 Agent·등록 기록 합계")
        put("1a_플랫폼 기준", "F4", "Agent·등록 패키지 수")
        put("1_진단 개요", "A13", "관측 Agent·등록 패키지·후보 수")
        put("1_진단 개요", "C13", "등록 패키지는 고유 Agent·활성 Agent 수가 아님")

    platform_sheet = book["1a_플랫폼 기준"]
    entra_counts = {row: platform_sheet[f"G{row}"].value for row in (5, 6, 7)}
    platform_sheet["G4"] = "Agent ID 보유"
    platform_sheet.column_dimensions["G"].width = 23
    put(MATRIX, "D5", "Agent ID 보유")
    for column, title in (("O", "Entra Agent ID 보유"), ("P", "생성·등록·배포 확인"), ("Q", "미게시·미확인")):
        platform_sheet[f"{column}4"] = title
        platform_sheet[f"{column}4"]._style = copy(platform_sheet["F4"]._style)
        platform_sheet.column_dimensions[column].width = 22
        for row in range(5, 15):
            platform_sheet[f"{column}{row}"]._style = copy(platform_sheet[f"F{row}"]._style)
            platform_sheet[f"{column}{row}"] = None
    for row, origin in ((5, "copilot_studio"), (6, "agent_builder")):
        records = [agent for agent in data.copilot_agents if agent.platform == origin]
        statuses = [record for record in observed_records if record.platform == origin]
        if copilot_complete:
            put("1a_플랫폼 기준", f"G{row}", sum(bool(agent.agent_id) for agent in records))
            put("1a_플랫폼 기준", f"O{row}", (
                entra_counts[row] if origin != "agent_builder" or entra_counts[row] else "미제공"
            ))
            put("1a_플랫폼 기준", f"P{row}", sum(record.lifecycle_confirmed is True for record in statuses))
            put("1a_플랫폼 기준", f"Q{row}", sum(record.lifecycle_confirmed is not True for record in statuses))
    put("1a_플랫폼 기준", "E7", "Foundry Agent·Entra 읽기")
    if inventory_complete:
        put("1a_플랫폼 기준", "G7", sum(bool(agent.agent_id) for agent in data.agents))
        put("1a_플랫폼 기준", "O7", entra_counts[7])
        statuses = [record for record in observed_records if record.platform in {agent.platform for agent in data.agents}]
        put("1a_플랫폼 기준", "P7", sum(record.lifecycle_confirmed is True for record in statuses))
        put("1a_플랫폼 기준", "Q7", sum(record.lifecycle_confirmed is not True for record in statuses))
    for provider, row in (("AmazonBedrock", 9), ("SnowflakeAI", 10)):
        packages = [package for package in external_packages if package.platform == provider]
        statuses = [record for record in observed_records if record.platform == provider]
        if packages and data.facts.get("agent365_registry_complete") is True:
            put("1a_플랫폼 기준", f"O{row}", sum(bool(package.agent_identity_id) for package in packages)
                if all(package.agent_identity_id for package in packages) else "미제공")
            put("1a_플랫폼 기준", f"P{row}", sum(record.lifecycle_confirmed is True for record in statuses))
            put("1a_플랫폼 기준", f"Q{row}", sum(record.lifecycle_confirmed is not True for record in statuses))
    for column in "PQ":
        for row, start, end in ((12, 5, 7), (13, 9, 10), (14, 5, 11)):
            put("1a_플랫폼 기준", f"{column}{row}", f"=SUM({column}{start}:{column}{end})")
    for row, start, end in ((12, 5, 7), (13, 9, 10), (14, 5, 11)):
        cells = f"O{start}:O{end}"
        if row == 14:
            put("1a_플랫폼 기준", "O14", '=IF(COUNT(O12:O13)=2,SUM(O12:O13),"미확인")')
        elif row == 12:
            put("1a_플랫폼 기준", "O12", '=IF(AND(ISNUMBER(O5),ISNUMBER(O7)),SUM(O5:O7),"미제공·미확인")')
        else:
            put("1a_플랫폼 기준", f"O{row}", f'=IF(COUNT({cells})=ROWS({cells}),SUM({cells}),"미제공·미확인")')
    platform_sheet["G4"].comment = Comment(
        "플랫폼 원본 ID 기준: Copilot Bot ID, Foundry Agent ID, "
        "AWS·Snowflake SourceAgentId. 서로 다른 ID 체계의 확인 기록 합계이며 전사 고유 ID 수가 아닙니다. "
        "외부 ID는 Agent 365에서 확인하고 SHA256으로 보존합니다.", "EASM")
    platform_sheet["O4"].comment = Comment("Entra Agent ID만 별도 집계. 플랫폼 원본 ID로 대체하지 않습니다.", "EASM")
    platform_sheet["P4"].comment = Comment(
        "Foundry는 생성·등록, Copilot은 게시 시각, 이기종은 Agent 365 원본 ID 연결 기준입니다. "
        "서로 다른 플랫폼 구성 관측이며 공통 실행 성공·운영 실효성을 뜻하지 않습니다.", "EASM")
    platform_sheet["Q4"].comment = Comment("현재 관측 대상 중 미게시 또는 플랫폼 상태 미확인 수. 미수집 플랫폼은 모집단에서 제외합니다.", "EASM")
    platform_sheet.print_area = "A1:Q21"
    _unified_agent_details(book, data)
    put("7_보고서 산출", "C108", "BI-SY-16 Agent 버전 식별")


    records = observed_records
    current_cost = monthly_inventory_cost(data)
    metrics = report_metrics
    history = next((entry for entry in data.report_evidence if entry.kind == "cost_history"), None)
    months = _months(history.period_end if history and history.period_end else data.collected_at, 6)
    registry_ready = data.facts.get("agent365_registry_complete") is True
    for row, month in enumerate(months, 5):
        put("2a_월별 추이", f"A{row}", month.replace(tzinfo=None))
        put("2a_월별 추이", f"G{row}", month.replace(tzinfo=None))
        detail_end = 36 + len(records)
        dates = f"'2b_세부 내역'!$I$37:$I${detail_end}"
        states = f"'2b_세부 내역'!$N$37:$N${detail_end}"
        if records:
            put("2a_월별 추이", f"B{row}",
                f'=COUNTIFS({dates},">="&A{row},{dates},"<"&EDATE(A{row},1))')
            put("2a_월별 추이", f"C{row}",
                f'=COUNTIFS({dates},">="&A{row},{dates},"<"&EDATE(A{row},1),{states},1)')
        else:
            put("2a_월별 추이", f"B{row}", None)
            put("2a_월별 추이", f"C{row}", None)
        cost = metrics.get("cost.month." + month.strftime("%Y%m") + ".total")
        put("2a_월별 추이", f"H{row}", cost.value if cost else None)
        matched = 0 if cost and cost.value == 0 else current_cost.get(month.strftime("%Y%m"))
        put("2a_월별 추이", f"I{row}", matched)
    currency = metrics.get("cost.currency")
    put("2a_월별 추이", "A3", "표1. 통합 관측 대상 생성월·플랫폼별 구성 상태")
    for cell, label in (
        ("B4", "생성 시각 확인 대상"), ("C4", "생성·등록·배포 확인"), ("D4", "미게시·상태 미확인"),
        ("E4", "상태 확인 비율"), ("I4", "현재 Agent 매칭 금액"), ("J4", "단일 매칭 불가·미확인"), ("K4", "현재 매칭 비율"),
    ):
        put("2a_월별 추이", cell, label)
    put("2a_월별 추이", "A13", "생성 시각 미확인 대상")
    put("2a_월별 추이", "B13",
        f'=COUNTIF(\'2b_세부 내역\'!I37:I{36 + len(records)},"미확인")' if records else None)
    put("2a_월별 추이", "G3", "표2. Azure AI 리소스 비용 (" + (
        str(currency.value) if currency and currency.value is not None else "통화 미확인"
    ) + ") - 현재 인벤토리 매칭, 과거 귀속·이기종 비용 아님")
    trend = book["2a_월별 추이"]
    trend["A3"].comment = Comment(
        "현재 생성월 분포와 플랫폼별 구성 상태를 대조합니다. Foundry 생성·등록, Copilot 게시, Agent 365 원본 ID 연결 기준입니다. "
        "과거 게시·생성 승인·실행 성공 이력이 아닙니다. 생성일 미확인 대상은 별도 집계합니다.", "EASM")
    trend["I4"].comment = Comment(
        "동일 일자·리소스·통화·금액의 실제 비용 행과 OT-SY-36의 현재 인벤토리 단일 Agent 매칭을 대조한 금액입니다. 과거 소유·배포 시점의 비용 귀속 증명은 아닙니다. AWS·Snowflake 비용은 Agent 365에서 미제공입니다.", "EASM")
    for row in range(5, 12):
        trend[f"D{row}"] = f'=IF(COUNT(B{row}:C{row})=2,B{row}-C{row},"필수 값 미확인")'
        trend[f"E{row}"] = f'=IF(COUNT(B{row}:C{row})=2,IF(B{row}>0,C{row}/B{row},0),"필수 값 미확인")'
        trend[f"J{row}"] = f'=IF(COUNT(H{row}:I{row})=2,H{row}-I{row},"비용 매칭 근거 미확인")'
        trend[f"K{row}"] = f'=IF(COUNT(H{row}:I{row})=2,IF(H{row}>0,I{row}/H{row},0),"비용 매칭 근거 미확인")'
    trend["C11"] = '=IF(COUNT(C5:C10)=6,SUM(C5:C10),"필수 값 미확인")'
    trend["I11"] = '=IF(COUNT(I5:I10)=6,SUM(I5:I10),"비용 매칭 근거 미확인")'
    trend["K13"] = '=IF(COUNT(H10:I10)=2,IF(H10>0,(H10-I10)/H10,0),"비용 매칭 근거 미확인")'
    buckets = [sum(record.lifecycle_confirmed is value for record in records) for value in (True, False, None)]
    publication_known = (not data.agents or inventory_complete) and (not data.copilot_agents or copilot_complete) and (
        not external_packages or registry_ready)
    details = book["2b_세부 내역"]
    details["A3"] = "표1. 전체 관측 대상 소유자 기록"
    for row, value, label in (
        (5, True, "소유자 기록 있음"), (6, False, "소유자 기록 없음"), (7, None, "소유자 기록 미확인"),
    ):
        put("2b_세부 내역", f"A{row}", label)
        put("2b_세부 내역", f"B{row}", sum(record.owner_present is value for record in records) if publication_known else None)
    project_default_ids = foundry_project_default_identity_ids(data)
    individual_identities = [
        identity for identity in data.entra_agent_identities
        if identity.identity_id.casefold() not in project_default_ids
    ]
    excluded_project_count = len(data.entra_agent_identities) - len(individual_identities)
    details["A17"] = (
        f"표2는 개별 Entra Agent ID 앱 역할 조회 범위 {len(individual_identities)}개"
        + (f" (Foundry 프로젝트 기본 Identity {excluded_project_count}개 제외)" if excluded_project_count else "")
        + " - 이기종 권한으로 추정하지 않음"
    )
    details.merge_cells("A17:F17")
    details["A18"] = "표3. 생성·등록·배포 상태 - 실행·사용 이력 아님"
    for row, label in enumerate(("생성·등록·배포 확인", "미게시 확인", "플랫폼 상태 미확인"), 20):
        put("2b_세부 내역", f"A{row}", label)
    for row, value in enumerate(buckets, 20):
        put("2b_세부 내역", f"B{row}", value if publication_known else None)
    put("2b_세부 내역", "A24", "전체 관측 대상 수")
    put("2b_세부 내역", "B24", len(records) if publication_known else None)
    put("2b_세부 내역", "F24", (
        "0이면 통합 관측 대상과 일치" if publication_known else "전체 플랫폼 인벤토리 조회 미완료"
    ))
    common_registry = bool(definitions["OE-SY-24"].get("registry_check"))
    if common_registry:
        details["A3"] = "표1. 관측 Agent 인벤토리 소유자 - 공통 등록부 평가와 범위 구분"
    for row, code in (
        (28, "OE-SY-24" if common_registry else "BI-SY-17"),
        (29, "OE-SY-27"), (30, "DS-SY-08"), (31, "BI-SY-14"),
    ):
        finding = by_code.get(code)
        config = definitions[code]
        label = config["title"]
        limitation = config["limit"]
        measured = finding.measurement if finding else None
        targets = [
            target for target in measured.targets if target.status != "excluded"
        ] if measured else []
        complete = measured is not None and measured.complete and all(
            target.status in ("compliant", "non_compliant") for target in targets
        )
        put("2b_세부 내역", f"A{row}", label)
        put("2b_세부 내역", f"B{row}", len(targets) if measured else None)
        put("2b_세부 내역", f"C{row}", sum(target.status == "compliant" for target in targets) if complete else None)
        put("2b_세부 내역", f"F{row}", code + " 통합 API 대상 (단위·조건은 항목별) - " + (
            limitation if complete else "필수 대상별 판정 증적 미확인. " + limitation
        ))
    details["A26"] = "표4. 전체 플랫폼 구성 점검 - 실제 노출·조치 기록 아님"

    report = book["7_보고서 산출"]
    configure_system_report_rows(book)
    for report_row, detail_row, label in (
        (166, 8, "소유자·스폰서 연결 누락"), (167, 16, "쓰기 권한 패턴 검토 후보"),
        (168, 23, "전체 관측 대상 생성·등록·배포 상태"), (169, 32, "전체 플랫폼 구성 점검 (중복 대상 포함)"),
    ):
        for column, value in (
            ("C", label), ("D", f"='2b_세부 내역'!B{detail_row}"),
            ("E", "건"), ("F", f"2b_세부 내역!B{detail_row}"),
            ("G", f'=IF(ISNUMBER(D{report_row}),TEXT(D{report_row},"0")&"건","필수 값 미확인")'),
        ):
            put("7_보고서 산출", f"{column}{report_row}", value)
    put(RAW, "O1", "easm_issue_count")
    put(RAW, "O2", len(data.issues))
    put(RAW, "P1", "easm_grading_profile")
    put(RAW, "P2", criteria_for(data)["grading_profile"])
    put(RAW, "Q1", "easm_api_evidence_reference_count")
    put(RAW, "Q2", len({ref for source in data.evidence_sources for ref in source.evidence_refs}))
    book[RAW].column_dimensions.group("L", "Q", hidden=True)
    for report_row, source in ((171, "O2"), (172, "P2")):
        put("7_보고서 산출", f"D{report_row}", f"='{RAW}'!{source}")
        put("7_보고서 산출", f"E{report_row}", "원천 값")
        put("7_보고서 산출", f"F{report_row}", f"{RAW}!{source}")
        put("7_보고서 산출", f"G{report_row}", f"=D{report_row}")
    count_formula = f"'{MATRIX}'!D39"
    for report_row, label, source, unit in (
        (79, "수집 항목 수", count_formula, "개"),
        (80, "수집 유형 수", f"COUNTA('{GRADES}'!A45:A49)", "개"),
        (81, "API 조회 원천 수", "'1_진단 개요'!B12", "개"),
        (82, "API 증적 참조 수", f"'{RAW}'!Q2", "개"),
        (83, "라이선스 Y 표기 제품 수", "COUNTIF('1_진단 개요'!B23:B30,\"Y\")", "개"),
        (84, "기본 수집 시각 (KST)", "'1_진단 개요'!B9", "KST"),
        (170, "관측 Agent·후보", "'1a_플랫폼 기준'!F14", "개"),
        (173, "SY 항목 수", count_formula, "개"),
        (174, "기본 수집 시각 (UTC)", f"'{RAW}'!L2", "UTC ISO 8601"),
    ):
        put("7_보고서 산출", f"C{report_row}", label)
        put("7_보고서 산출", f"D{report_row}", "=" + source)
        put("7_보고서 산출", f"E{report_row}", unit)
        put("7_보고서 산출", f"F{report_row}", source)
        put("7_보고서 산출", f"G{report_row}", f"=D{report_row}")
    put("7_보고서 산출", "F80", f"{GRADES}!A45:A49")
    report["D84"].number_format = EXTRACTED_FORMAT
    report["G84"] = '=IF(ISNUMBER(D84),TEXT(D84,"yyyy-mm-dd hh:mm:ss")&" KST","수집 시각 미확인")'
    put("7_보고서 산출", "F18", f"{GRADES}!D41")
    put("7_보고서 산출", "F19", "7_보고서 산출!I11")
    for report_row, grade_row in (*zip(range(85, 91), range(35, 41), strict=True),
                                  *zip(range(91, 96), range(45, 50), strict=True), (96, 41)):
        put("7_보고서 산출", f"F{report_row}", f"{GRADES}!D{grade_row}")
    for report_row, grade_row in zip(range(123, 128), range(54, 59), strict=True):
        put("7_보고서 산출", f"F{report_row}", f"{GRADES}!C{grade_row}")
    for report_row, trend_row in zip(range(128, 134), range(5, 11), strict=True):
        put("7_보고서 산출", f"C{report_row}",
            f'=TEXT(\'2a_월별 추이\'!A{trend_row},"yyyy-mm")&" 생성·등록·배포 확인"')
        put("7_보고서 산출", f"D{report_row}", (
            f'=IF(ISNUMBER(\'2a_월별 추이\'!C{trend_row}),\'2a_월별 추이\'!C{trend_row},"플랫폼 상태 미확인")'
        ))
        put("7_보고서 산출", f"E{report_row}", "플랫폼별 구성 확인 수")
        put("7_보고서 산출", f"F{report_row}", f"2a_월별 추이!C{trend_row}")
        put("7_보고서 산출", f"G{report_row}", f"=D{report_row}")
    for report_row, trend_row in zip(range(160, 166), range(5, 11), strict=True):
        put("7_보고서 산출", f"C{report_row}", f'=TEXT(\'2a_월별 추이\'!G{trend_row},"yyyy-mm")&" Azure AI 리소스 비용"')
        put("7_보고서 산출", f"D{report_row}", (
            f'=IF(ISNUMBER(\'2a_월별 추이\'!H{trend_row}),\'2a_월별 추이\'!H{trend_row},"비용 이력 미수집")'
        ))
        put("7_보고서 산출", f"E{report_row}", str(currency.value) if currency and currency.value else "통화 미확인")
        put("7_보고서 산출", f"F{report_row}", f"2a_월별 추이!H{trend_row}")
        put("7_보고서 산출", f"G{report_row}", f"=D{report_row}")
    for report_row, score_row in zip(range(175, 181), range(5, 11), strict=True):
        put("7_보고서 산출", f"E{report_row}", "점수 차이")
        put("7_보고서 산출", f"F{report_row}", f"7_보고서 산출!L{score_row} · G{score_row}")
        report[f"D{report_row}"].number_format = "0.0"
    put("7_보고서 산출", "E181", "수준 (1~5)")

    identities = individual_identities
    roles_complete = data.facts.get("entra_agents_complete") is True and not any(
        role.startswith("unresolved:") for identity in identities for role in identity.app_roles
    )
    if roles_complete:
        names = [str(book["2b_세부 내역"][f"A{row}"].value) for row in range(12, 15)]
        counts = dict.fromkeys([*names, "기타"], 0)
        for identity in identities:
            if identity.overprivileged_roles:
                bucket = next((name for name in names if name in identity.overprivileged_roles), "기타")
                counts[bucket] += 1
        for row, value in enumerate(counts.values(), 12):
            put("2b_세부 내역", f"B{row}", value)
    else:
        for row in range(12, 16):
            put("2b_세부 내역", f"B{row}", None)
        details["A17"] = "표2 Entra 앱 역할 조회 미완료·권한 이름 미확인 - 0건·이기종 권한으로 추정하지 않음"

    book[GRADES].column_dimensions.group("U", "Y", hidden=True)
    book.active = book.index(book[GUIDE])
    return rows


def refresh_integrated_summary(path: Path, data: Collection) -> None:
    from easm_agent.report_interviews import result_cell_updates

    count = len(criteria_for(data)["items"])
    guide = SHEET_GUIDES[GUIDE].replace("26개", f"{count}개")
    path.write_bytes(result_cell_updates(path, {"A2": guide}, sheet_name=GUIDE))


def save_integrated_package(path: Path, template: bytes, *, reorder_platform: bool = True) -> None:
    """Preserve template-only Office parts and cache saved API grades for headless readers."""
    from io import BytesIO
    from zipfile import ZIP_DEFLATED, ZipFile

    from lxml import etree

    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(BytesIO(template)) as original, ZipFile(path) as generated:
        parts = {entry.filename: generated.read(entry.filename) for entry in generated.infolist()}
        for name in original.namelist():
            if name.startswith("docMetadata/"):
                parts[name] = original.read(name)
        # Preserve sensitivity labels, if a private local template has them.
        for name, attribute in (("_rels/.rels", "Target"), ("[Content_Types].xml", "PartName")):
            root = etree.fromstring(parts[name])
            for node in etree.fromstring(original.read(name)):
                if node.get(attribute, "").lstrip("/").startswith("docMetadata/"):
                    cloned = copy(node)
                    if name.endswith(".rels"):
                        cloned.set("Id", "easmMetadata" + str(len(root)))
                    root.append(cloned)
            parts[name] = etree.tostring(root, encoding="UTF-8", xml_declaration=True)
    workbook = load_workbook(path)
    index = workbook.sheetnames.index(GRADES) + 1
    part = f"xl/worksheets/sheet{index}.xml"
    root = etree.fromstring(parts[part])
    from easm_agent.report_values import PENDING, build_report_values

    values = build_report_values(workbook)
    roots = {part: root}
    for (sheet, address), value in values.cells.items():
        sheet_part = f"xl/worksheets/sheet{workbook.sheetnames.index(sheet) + 1}.xml"
        if sheet_part not in roots:
            roots[sheet_part] = etree.fromstring(parts[sheet_part])
        sheet_root = roots[sheet_part]
        cell = sheet_root.find(f".//{main}c[@r='{address}']")
        if cell is None or cell.find(main + "f") is None:
            continue
        cached = cell.find(main + "v")
        if cached is None:
            cached = etree.SubElement(cell, main + "v")
        if isinstance(value, (int, float)):
            cell.attrib.pop("t", None)
            cached.text = str(value)
        else:
            cell.set("t", "str")
            cached.text = str(value) if value is not None else (
                "" if sheet == PROCESS and address.startswith("L") else PENDING
            )
    for name, sheet_root in roots.items():
        parts[name] = etree.tostring(sheet_root, encoding="UTF-8", xml_declaration=True)
    for name in parts:
        if name.startswith("xl/comments/") and name.endswith(".xml"):
            comments = etree.fromstring(parts[name])
            for text in comments.iter(main + "text"):
                for child in list(text):
                    if child.tag == main + "t":
                        run = etree.Element(main + "r")
                        text.replace(child, run)
                        run.append(child)
                for run in text.findall(main + "r"):
                    properties = run.find(main + "rPr")
                    if properties is None:
                        properties = etree.Element(main + "rPr")
                        run.insert(0, properties)
                    for tag, value in (("rFont", "Microsoft GothicNeo"), ("sz", "9")):
                        setting = properties.find(main + tag)
                        if setting is None:
                            setting = etree.SubElement(properties, main + tag)
                        setting.set("val", value)
            parts[name] = etree.tostring(comments, encoding="UTF-8", xml_declaration=True)
    styles = etree.fromstring(parts["xl/styles.xml"])
    font_name = workbook[RAW]["F5"].font.name
    for font in styles.findall(f"{main}fonts/{main}font"):
        name = font.find(main + "name")
        if name is not None and name.get("val") == "Arial":
            name.set("val", font_name)
    parts["xl/styles.xml"] = etree.tostring(styles, encoding="UTF-8", xml_declaration=True)
    workbook.close()
    from easm_agent.report_layout import reorder_platform_parts
    from easm_agent.report_system_layout import reorder_system_parts

    if reorder_platform:
        reorder_platform_parts(parts)
    reorder_system_parts(parts, compact=True)
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for name, payload in parts.items():
            archive.writestr(name, payload)
