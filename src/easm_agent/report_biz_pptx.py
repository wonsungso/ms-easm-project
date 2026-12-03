"""Populate the business-linked 27-slide deck from observed and manually entered evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean

from openpyxl import Workbook, load_workbook
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.shapes.base import BaseShape
from pptx.shapes.graphfrm import GraphicFrame
from pptx.shapes.group import GroupShape
from pptx.slide import Slide
from pptx.util import Inches, Pt

from easm_agent import report_narrative as story
from easm_agent.deck_model import AREAS, _score
from easm_agent.report_backdata import ReportMetric
from easm_agent.report_integrated import (
    GRADES,
    KST,
    METRIC_ONLY,
    PROCESS,
    RAW,
    is_integrated,
    raw_row_for_grade,
    system_rows,
)
from easm_agent.report_story import PENDING_LABEL, DeckData, pct
from easm_agent.report_system_layout import canonical_workbook
from easm_agent.report_terms import DEFAULT_GROUPS

BIZ_SLIDE_COUNT = 27
PENDING = PENDING_LABEL
FOOTNOTE = "자동 판정은 API 구성·기록, 수동 판정은 운영자 직접 확인입니다. 정책 승인·실효성·전사 성숙도를 증명하지 않습니다."

# Title and section slots in the approved template, not metric labels or narrative callouts.
BUSINESS_HEADING_IDS = (
    (4, 8), (2, 3, 10, 15), (4, 6, 13, 14, 15, 17, 19, 22, 57), (4, 6, 14, 59, 60, 62, 44800, 44802),
    (24077, 2, 4, 5), (2, 23799, 23844, 23882, 16, 23913, 23948, 23987),
    (4, 8, 9, 11, 13, 14), (24077, 2, 5, 16), (24077, 2, 59, 24210), (24077, 2, 6, 19),
    (24077,), (24077,), (4, 8, 9, 11, 13, 14), (24077, 24128, 24184, 24277),
    (24077, 44575, 44577, 44580, 44584), (24695, 24784, 26830, 28309), (28605, 28612, 28624, 44304),
    (28947, 29002, 30807, 31522), (31921, 32088, 35421, 35778), (36149, 36156, 36524, 36582),
    (36783, 36858, 39120, 40395), (4, 8, 9, 11, 13, 14), (24077, 2, 24195),
    (40874, 6, 45, 52, 59, 45250), (40874, 41073, 41588, 41802, 4, 7, 10),
    (40874, 43757, 43787, 43841, 43882, 43927, 44002),
    (40874, 6, 57, 58, 8, 51, 53, 55, 44175, 44177, 44180),
)


@dataclass(frozen=True)
class ManualEvidence:
    documents: tuple[tuple[str, str, object, object, object, object, object], ...]
    interviews: tuple[tuple[str, ...], ...]
    overview: dict[str, object]
    raw_scores: tuple[int, ...]
    caps: tuple[int, ...]


def read_manual_evidence(path: Path) -> ManualEvidence:
    book = load_workbook(path)
    if not is_integrated(book):
        book.close()
        return ManualEvidence((), (), {}, (), ())
    documents = tuple(
        (str(book["5_문서 실사"].cell(row, 1).value or ""),
         str(book["5_문서 실사"].cell(row, 3).value or ""),
         *(book["5_문서 실사"].cell(row, column).value for column in (4, 5, 6, 7, 10)))
        for row in range(5, 67)
    )
    interviews = tuple(
        tuple(str(book["6_인터뷰 기록"].cell(row, column).value or "") for column in range(1, 7))
        for row in range(5, 17)
    )
    overview = {str(book["1_진단 개요"].cell(row, 1).value): book["1_진단 개요"].cell(row, 2).value
                for row in range(5, 44) if book["1_진단 개요"].cell(row, 1).value}
    scores, caps = [], []
    for row in range(5, 59):
        response = _score(book[PROCESS].cell(row, 6).value)
        if response is None:
            continue
        scores.append(response)
        caps.append(2 if book[PROCESS].cell(row, 7).value != "Y" else
                    3 if book[PROCESS].cell(row, 8).value != "Y" else
                    4 if book[PROCESS].cell(row, 9).value != "Y" else 5)
    book.close()
    return ManualEvidence(documents, interviews, overview, tuple(scores), tuple(caps))


def workbook_metrics(path: Path) -> dict[str, ReportMetric]:
    """Keep XLSX-only deck generation useful without inventing API or business evidence."""
    book = canonical_workbook(path)
    metrics: dict[str, ReportMetric] = {}
    if is_integrated(book):
        groups: dict[str, list[str]] = {key: [] for key in DEFAULT_GROUPS}
        group_labels = {key: label for key, label, *_ in book[GRADES].values if key in groups}
        for code, row in system_rows(book).items():
            group = book[GRADES].cell(row, 3).value
            if group in groups:
                groups[group].append(code)
            grade = _score(book[GRADES].cell(row, 21).value)
            ratio = book[GRADES].cell(row, 22).value if grade is not None else None
            if grade is None:
                metrics["se." + code] = ReportMetric.model_validate({
                    "key": "se." + code, "label": code,
                    "reason": book[GRADES].cell(row, 24).value,
                    "limitation": str(book[GRADES].cell(row, 13).value or "저장 API 원천 미확인"),
                })
            first = raw_row_for_grade(row)
            unit = book[RAW].cell(first, 7).value
            if book[RAW]["M4"].value == "easm_measurement_unit":
                unit = book[RAW].cell(first, 14).value or book[RAW].cell(first, 13).value
            for key, value, metric_unit in (
                ("se." + code, ratio, "ratio"),
                (f"se.{code}.numerator", book[RAW].cell(first, 6).value if grade is not None else None,
                 unit if unit not in ("count", "amount", None) else "건"),
                (f"se.{code}.denominator", book[RAW].cell(first + 1, 6).value if grade is not None else None,
                 unit if unit not in ("count", "amount", None) else "건"),
                (f"se.{code}.l3_min", book[GRADES].cell(row, 14).value, "ratio"),
            ):
                if type(value) not in (int, float):
                    continue
                metrics[key] = ReportMetric(
                    key=key, label=code, value=value, unit=str(metric_unit), status="observed",
                    reason=None, limitation="저장 Excel의 API 관측값. 실시간 재수집 아님",
                )
        for key, codes in groups.items():
            if codes:
                metrics[f"group.{key}.codes"] = ReportMetric(
                    key=f"group.{key}.codes", label=str(group_labels.get(key) or DEFAULT_GROUPS[key][0]),
                    value=",".join(codes), unit="",
                    status="observed", reason=None, limitation="저장 Excel의 유형 분류",
                )
        if "8a_수집 Raw 데이터" in book.sheetnames and "8b_수집이슈 Raw 데이터" in book.sheetnames:
            rows = list(book["8a_수집 Raw 데이터"].values)
            has_cost = any(
                tuple(row[:5]) == ("subscription_id", "resource_id", "amount", "currency", "usage_date")
                and index + 1 < len(rows) and isinstance(rows[index + 1][2], (int, float))
                for index, row in enumerate(rows)
            )
            issues = [row[3] for row in book["8b_수집이슈 Raw 데이터"].values if row[1] == "cost"]
            if has_cost and issues:
                metrics["cost.billing_scope"] = ReportMetric(
                    key="cost.billing_scope", label="청구 관측 범위", status="observed", reason=None,
                    value="partial_missing" if all(reason == "not_found" for reason in issues) else "partial_unavailable",
                    limitation="저장 Excel의 비용 행과 구독별 비용 수집 이슈. 전체 금액 분모는 미확인",
                )
    if is_integrated(book) and "2a_월별 추이" in book.sheetnames:
        trend = book["2a_월별 추이"]
        currency = re.search(r"\(([A-Z]{3})\)", str(trend["G3"].value or ""))
        if currency:
            for row in range(5, 11):
                month, amount = trend.cell(row, 7).value, trend.cell(row, 8).value
                if amount is None:
                    continue
                if not isinstance(month, datetime) or type(amount) not in (int, float):
                    raise ValueError("월별 비용에는 날짜와 숫자 금액이 필요합니다.")
                key = "cost.month." + month.strftime("%Y%m") + ".total"
                metrics[key] = ReportMetric(
                    key=key, label="저장 월별 Azure AI 리소스 비용", value=amount, unit=currency[1],
                    status="observed", reason=None,
                    limitation=f"2a_월별 추이!H{row} 및 G3 선언 통화. 과거 Agent 귀속·전사 비용 아님",
                )
    book.close()
    return metrics


def workbook_collected_at(path: Path) -> datetime | None:
    book = load_workbook(path, read_only=True)
    value = None
    localized = False
    if is_integrated(book):
        source = book[RAW]
        value = source["L2"].value if source["L1"].value == "easm_collected_at_utc" else None
        if value is None:
            value = source["I5"].value
            localized = source["I4"].value == "추출 일시 (KST)"
    book.close()
    if value is None:
        return None
    if isinstance(value, datetime):
        collected = value.replace(tzinfo=KST) if localized and value.tzinfo is None else value
    elif isinstance(value, str):
        collected = datetime.fromisoformat(value)
    else:
        raise ValueError("Excel의 API 수집 시각은 날짜·시간 또는 시간대가 있는 ISO 문자열이어야 합니다.")
    if collected.tzinfo is None:
        raise ValueError("Excel의 API 수집 시각에 시간대가 없습니다.")
    return collected


def _number(value: float | int | None, *, level: bool = False) -> str:
    if value is None:
        return PENDING
    return ("L" if level else "") + f"{value:.1f}"


def _measured_text(data: DeckData, code: str) -> str:
    item = data.items.get(code)
    if item and item.status in ("운영자 직접 확인", "수동 점수 미입력"):
        return item.metric or PENDING
    if code == "OT-SY-36" and data.score(code) is None:
        return "N/A - " + data.pending_reason(code)
    value = data.fraction(code) or PENDING
    ratio = data.ratio(code)
    if ratio is None:
        return value
    precision = "<0.01%" if 0 < ratio < .00005 else (
        ">99.99%·<100%" if .99995 <= ratio < 1 else f"{ratio:.2%}"
    )
    return value + " (" + precision + ")"


def _replace(slide: Slide, values: dict[int, str]) -> None:
    from easm_agent.report_pptx import replace_text

    for identifier, text in values.items():
        target = next((target for target in _walk(slide.shapes) if target.shape_id == identifier), None)
        if target is None or not target.has_text_frame:
            raise ValueError(f"{identifier}: 텍스트 도형 계약이 없습니다.")
        replace_text(target, text)


def _walk(shapes: Iterable[BaseShape]) -> Iterator[BaseShape]:
    for target in shapes:
        yield target
        if isinstance(target, GroupShape):
            yield from _walk(target.shapes)


def preserve_business_headings(
    template: Iterable[Slide], output: Iterable[Slide], customer: str, control_count: int,
) -> None:
    """Restore the template's heading paragraphs without changing layout or body text."""
    for page, (source, target, ids) in enumerate(zip(template, output, BUSINESS_HEADING_IDS, strict=True), 1):
        source_shapes = {shape.shape_id: shape for shape in _walk(source.shapes) if shape.has_text_frame}
        target_shapes = {shape.shape_id: shape for shape in _walk(target.shapes) if shape.has_text_frame}
        for identifier in ids:
            if identifier not in source_shapes or identifier not in target_shapes:
                raise ValueError(f"{page}번 슬라이드의 고정 제목이 없습니다: {identifier}")
            original = deepcopy(source_shapes[identifier]._element.find(qn("p:txBody")))
            if original is None:
                raise ValueError(f"{page}번 슬라이드에 제목 본문이 없습니다: {identifier}")
            rules = [(r"OOO", customer), (r"20\s*개(?=\s*항목)", f"{control_count}개")]
            if (page, identifier) in ((18, 29002), (18, 30807), (20, 36524), (21, 36858), (21, 39120)):
                rules.append((r"\s*\([A-Z]{2}-SY-\d+\)", ""))
            if page == 13:
                rules.extend([(r"7개 Agent 플랫폼 \(MS 3 · 비 MS 4\) ", ""), (r"12~14\.", "12~15.")])
            if (page, identifier) == (15, 44580):
                rules.append((r"\s*\('보통 · 낮음'.*?\)", ""))
            for paragraph in original.findall(qn("a:p")):
                for pattern, replacement in rules:
                    runs = [node for node in paragraph.iter(qn("a:t")) if node.text]
                    combined = "".join(node.text for node in runs)
                    for match in reversed(list(re.finditer(pattern, combined))):
                        # The template can split a single heading variable across formatted runs.
                        offset = 0
                        for node in runs:
                            text = node.text or ""
                            stop = offset + len(text)
                            if offset < match.end() and stop > match.start():
                                start = max(0, match.start() - offset)
                                end = min(len(text), match.end() - offset)
                                node.text = text[:start] + (replacement if offset <= match.start() else "") + text[end:]
                            offset = stop
                            if stop >= match.end():
                                break
            body = target_shapes[identifier]._element.find(qn("p:txBody"))
            if body is None:
                raise ValueError(f"{page}번 결과 슬라이드에 제목 본문이 없습니다: {identifier}")
            body.getparent().replace(body, original)


def _remove(slide: Slide, identifiers: tuple[int, ...]) -> None:
    for target in list(_walk(slide.shapes)):
        if target.shape_id in identifiers:
            target._element.getparent().remove(target._element)


def _table(slide: Slide, identifier: int, rows: list[list[str]]) -> None:
    from easm_agent.report_pptx import replace_text

    target = _table_shape(slide, identifier)
    table = target.table
    if len(rows) > len(table.rows) or any(len(row) != len(table.columns) for row in rows):
        raise ValueError(f"{identifier}: 새 보고서 표의 행·열 계약이 다릅니다.")
    for row_index, row in enumerate(table.rows):
        for column, cell in enumerate(row.cells):
            replace_text(cell, rows[row_index][column] if row_index < len(rows) else "")


def _table_shape(slide: Slide, identifier: int) -> GraphicFrame:
    target = next((target for target in slide.shapes if target.shape_id == identifier), None)
    if not isinstance(target, GraphicFrame) or not target.has_table:
        raise ValueError(f"{identifier}: 표 도형이 아닙니다.")
    return target


def _bar(slide: Slide, identifier: int, value: float | None, *, top: bool = False, maximum: float = 5) -> None:
    from easm_agent.report_pptx import shape

    target = shape(slide, identifier)
    if value is None or value == 0:
        target._element.getparent().remove(target._element)
        return
    if not 0 <= value <= maximum:
        raise ValueError("슬라이드 그래프 값이 범위를 벗어났습니다.")
    if top:
        bottom = target.top + target.height
        target.height = Inches(value / maximum * 1.86)
        target.top = bottom - target.height
    else:
        target.width = Inches(2.57 * value / maximum)


def _manual_note(slide: Slide, identifier: int = 24610) -> None:
    _replace(slide, {identifier: "수동 입력 자료만 반영합니다. 미입력 응답·문서·인용은 확인 중이며 API 수집값으로 대신 작성하지 않습니다."})


def _executive(slide: Slide, data: DeckData) -> None:
    done = sum(item.score is not None for item in data.assessment.interview_items)
    _replace(slide, {
        4: f"1. System Evidence {len(data.items)}개 중 {len(data.scored)}개 최종 판정을 확인했습니다.",
        5: f"(L3 이상 {data.passed}개 · 판정 보류 {len(data.pending)}개 · 조회 범위 내 구성·기록 기준)",
        6: f"2. 수동 인터뷰 54개 중 {done}개 응답이 입력되었습니다.",
        7: "(미입력 영역은 프로세스 부재·과대 응답으로 판정하지 않습니다.)",
        8: "3. 시스템 설정과 실제 운영·업무 성과는 구분해 검증해야 합니다.",
        9: "(사업 목표·고객 VOC·출시 일정·성과 원천은 별도 확인 대상입니다.)",
        10: "II. API 관측과 추가 확인 사항",
        11: "1. 생성·환경 구성 : " + data.fact("DM-SY-01"),
        12: "2. 책임·권한 구성 : " + data.fact("OE-SY-24"),
        13: "(계정 비활성은 소유자 퇴사 증명이 아니며 권한 적정성은 업무 대사가 필요합니다.)",
        14: "3. 비용·보안 구성 : " + data.fact("OT-SY-36"),
        16: "1. 미확인 모집단·필드·권한을 보완하고 원천별 범위를 확인합니다.",
        17: "2. 우선순위·역할·성공 기준은 고객과 합의한 뒤 개선안을 검토합니다.",
        18: "(API 구성 충족률이 조직 전체 성숙도나 사업 효과를 보장하지 않습니다.)",
        19: "(본 보고서 '19. Next 과제' 참고)",
    })


def _overall(slide: Slide, data: DeckData, manual: ManualEvidence) -> None:
    areas = list(data.assessment.areas.values())
    interviews = [area.interview for area in areas if area.interview is not None]
    systems = [area.system for area in areas if area.system is not None]
    corrections = [area for area in areas if area.status == "인터뷰-실측 괴리"]
    _replace(slide, {
        23790: story.headline_overview(data),
        5: _number(data.assessment.overall, level=True) + ("*" if data.assessment.overall_status != "6개 영역 집계" else ""),
        6: "실측 기준 잠정 (인터뷰·실측 확인 필요)" if data.assessment.overall_status != "6개 영역 집계" else "종합 수준 (목표 L3.0)",
        8: _number(mean(interviews) if interviews else None, level=True),
        11: _number(mean(systems) if systems else None, level=True),
        12: f"System 실측 ({len(data.items)}개 항목)",
        14: f"{len(corrections)}개 단계" if interviews else PENDING,
        15: "괴리 보정 단계 (입력 자료 기준)",
        18: _number(mean(manual.raw_scores) if manual.raw_scores else None, level=True),
        21: _number(mean(interviews) if interviews else None, level=True),
        25: _number(data.assessment.overall, level=True),
        23930: data.fact("OT-SY-36") + "\n조회 범위·통화 확인 필요",
        23967: "프로세스·배포 전 평가 원천을 별도로 확인하고 API 구성값과 구분합니다.",
        24008: data.fact("OE-SY-24") + "\n" + data.fact("OE-SY-25"),
        24030: "미입력 영역은 확인 중. System Evidence는 API 구성·기록의 범위 한정 평가입니다.",
    })
    rows = [["Lifecycle 단계", "프로세스 진단", "System 실측", "괴리", "최종 수준"]]
    for prefix, _, korean, english, _ in AREAS:
        area = data.assessment.areas[prefix]
        gap = area.interview - area.system if area.interview is not None and area.system is not None else None
        rows.append([f"{english} ({korean})", _number(area.interview), _number(area.system),
                     _number(gap), _number(area.final)])
    rows.append(["종합", _number(mean(interviews) if interviews else None),
                 _number(mean(systems) if systems else None), "-", _number(data.assessment.overall)])
    _table(slide, 3, rows)
    for identifier in (17, 20, 23, 32, 34):
        _remove(slide, (identifier,))


def _fit_table(slide: Slide, identifier: int, bottom: float, size: float = 9) -> None:
    table_shape = _table_shape(slide, identifier)
    table = table_shape.table
    available = Inches(bottom) - table_shape.top
    if available <= 0:
        raise ValueError("표의 표시 영역이 유효하지 않습니다.")
    for row in table.rows:
        row.height = available // len(table.rows)
        for cell in row.cells:
            cell.margin_top = cell.margin_bottom = Inches(.005)
            cell.margin_left = cell.margin_right = Inches(.025)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.space_before = paragraph.space_after = Pt(0)
                paragraph.line_spacing = 1.0
                for run in paragraph.runs:
                    run.font.size = Pt(min(run.font.size.pt if run.font.size else size, size))


def _manual_pages(slides: list[Slide], data: DeckData, manual: ManualEvidence) -> None:
    from easm_agent.report_pptx import replace_text, shape

    done = sum(item.score is not None for item in data.assessment.interview_items)
    _replace(slides[7], {24053: f"인터뷰 54개 문항 중 {done}개 응답이 입력되었습니다. 문서·시스템·개선 이력의 확인 여부를 반영합니다."})
    rows = [["Lifecycle 단계", "채점 문항", "주 인터뷰 대상", "제출 / 요청 문서"]]
    for _prefix, _, korean, english, _ in AREAS:
        documents = [row for row in manual.documents if row[0] == english]
        submitted = sum(row[2] == "Y" for row in documents)
        known = any(row[2] in ("Y", "N") for row in documents)
        rows.append([f"{english} ({korean})", "9 (3·2·2·2)", "수동 확인",
                     f"{submitted} / {len(documents)}" if known else PENDING])
    rows.append(["합계", "54", "수동 입력", PENDING if not any(row[2] in ("Y", "N") for row in manual.documents)
                 else f"{sum(row[2] == 'Y' for row in manual.documents)} / {len(manual.documents)}"])
    _table(slides[7], 3, rows)
    _replace(slides[7], {22: str(manual.caps.count(2)) + "개 문항" if manual.caps else PENDING,
                         26: str(manual.caps.count(3)) + "개 문항" if manual.caps else PENDING,
                         30: str(manual.caps.count(4)) + "개 문항" if manual.caps else PENDING,
                         34: str(manual.caps.count(5)) + "개 문항" if manual.caps else PENDING})
    _replace(slides[7], {8: PENDING, 9: "인터뷰 인원·그룹 별도 확인",
                         11: PENDING, 12: "세션·시간 별도 확인",
                         14: str(sum(document[2] == "Y" for document in manual.documents))
                         if any(document[2] in ("Y", "N") for document in manual.documents) else PENDING,
                         15: "실제 문서 제출 입력 기준"})
    _manual_note(slides[7])

    identifiers = ((11, 12, 13, 14, 15), (17, 18, 19, 20, 22), (24, 25, 26, 27, 28),
                   (30, 31, 32, 33, 34), (36, 37, 38, 39, 40), (42, 43, 44, 45, 46))
    for (prefix, *_), targets in zip(AREAS, identifiers, strict=True):
        area = data.assessment.areas[prefix]
        for identifier, value in zip(targets, [area.perspectives[kind] for kind in ("PR", "PE", "DA", "TE")] + [area.interview], strict=True):
            target = shape(slides[8], identifier)
            replace_text(target, _number(value))
            target.fill.solid()
            target.fill.fore_color.rgb = RGBColor.from_string(
                "F2F2F2" if value is None else "DDEBF7" if value >= 3 else "FCE4D6"
            )
            target.line.color.rgb = RGBColor.from_string("BFBFBF" if value is None else "7F7F7F")
            for paragraph in target.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.color.rgb = RGBColor.from_string("666666" if value is None else "000000")
    for kind, column_id, right_id in zip(("PR", "PE", "DA", "TE"), (48, 49, 50, 51), (24192, 24196, 24200, 24204), strict=True):
        values = [area.perspectives[kind] for area in data.assessment.areas.values() if area.perspectives[kind] is not None]
        value = mean(values) if values else None
        _replace(slides[8], {column_id: _number(value), right_id: _number(value)})
    _replace(slides[8], {
        24053: "단계·관점 점수는 입력된 문항과 증적 상한으로 계산합니다. 미입력 영역을 0점이나 취약으로 단정하지 않습니다.",
        52: _number(mean([area.interview for area in data.assessment.areas.values() if area.interview is not None])
                    if any(area.interview is not None for area in data.assessment.areas.values()) else None),
        24208: "입력 문항 기준 관점 평균" if done else "관점별 응답 입력 필요",
        24209: "증적 확인·적용 범위와 함께 검토합니다.",
        24212: "단계별 입력 범위", 24217: "운영 절차 증적 확인",
        24213: f"수동 점수 입력 {done}/54개",
        24216: "문항별 증적 상한을 적용합니다. 미입력은 평균에서 제외합니다.",
        24218: "실제 담당자·절차 유무는 수동 증적이 있어야 판단합니다.",
    })
    for identifier in (62, 63, 24194, 24195, 24198, 24199, 24202, 24203):
        target = next((target for target in slides[8].shapes if target.shape_id == identifier), None)
        if target is not None:
            target.width = target.height = 0
    _manual_note(slides[8])

    date = manual.overview.get("진단 기준일")
    requested = len(manual.documents)
    submitted = sum(row[2] == "Y" for row in manual.documents)
    doc_known = any(row[2] in ("Y", "N") for row in manual.documents)

    def valid(document: tuple) -> bool:
        changed = document[3]
        return (document[2] == document[4] == document[5] == "Y"
                and isinstance(date, datetime) and isinstance(changed, datetime)
                and 0 <= (date - changed).days <= 365)

    rows = [["Lifecycle 단계", "요청", "제출", "유효", "문서 증적 확인 문항"]]
    for _prefix, _, korean, english, _ in AREAS:
        documents = [document for document in manual.documents if document[0] == english]
        known = any(document[2] in ("Y", "N") for document in documents)
        rows.append([f"{english} ({korean})", str(len(documents)) if documents else PENDING,
                     str(sum(document[2] == "Y" for document in documents)) if known else PENDING,
                     str(sum(valid(document) for document in documents)) if known else PENDING, PENDING])
    rows.append(["합계", str(requested) if requested else PENDING, str(submitted) if doc_known else PENDING,
                 str(sum(valid(document) for document in manual.documents)) if doc_known else PENDING,
                 "수동 확인"])
    _table(slides[9], 3, rows)
    entered_documents = [document for document in manual.documents if document[2] in ("Y", "N")]
    _table(slides[9], 5, [["확인 문서", "실사 결과", "판정 영향"]] + [
        [document[1], "제출" if document[2] == "Y" else "미제출",
         "유효" if valid(document) else "요건·증적 확인 필요"] for document in entered_documents[:5]
    ] + [[PENDING, PENDING, PENDING]] * max(0, 5 - len(entered_documents[:5])))
    raw_mean = mean(manual.raw_scores) if manual.raw_scores else None
    capped = [min(value, cap) for value, cap in zip(manual.raw_scores, manual.caps, strict=True)]
    lower = sum(value > cap for value, cap in zip(manual.raw_scores, manual.caps, strict=True))
    _replace(slides[9], {
        24053: f"요청 문서 {requested}건, 제출 {submitted}건. 입력된 실사 결과만 반영합니다." if doc_known else "문서 실사 결과는 입력 후 표시합니다. 원본 예시의 제출·유효·개정 여부를 실제 결과로 사용하지 않습니다.",
        9: _number(raw_mean, level=True), 12: _number(mean(capped) if capped else None, level=True),
        17: f"{lower}개 문항 증적 상한 적용" if capped else PENDING,
        23: f"제출 문서 {submitted}건" if doc_known else "제출 여부 확인 중",
        24: "작성·개정일, 승인·적용 범위로 검토", 25: "입력 증적 기준으로 판단",
    })
    for identifier in (8, 11):
        _bar(slides[9], identifier, None)
    _manual_note(slides[9])

    for page, offset in ((10, 0), (11, 6)):
        _replace(slides[page], {24053: "단계별 실제 인터뷰 기록을 표시합니다. 인용·시사점·조치 방향이 없으면 확인 중으로 남깁니다."})
        for index, (score_id, role1, quote1, role2, quote2, insight, action) in enumerate((
            (7, 9, 10, 12, 13, 15, 16), (19, 22, 23, 25, 26, 28, 29), (32, 34, 35, 37, 38, 40, 41),
        )):
            records = manual.interviews[offset + index * 2:offset + index * 2 + 2]
            phase = AREAS[(0 if page == 10 else 3) + index][0]
            area = data.assessment.areas[phase]
            first = records[0] if records else ("",) * 6
            second = records[1] if len(records) > 1 else ("",) * 6
            _replace(slides[page], {
                score_id: _number(area.interview, level=True),
                role1: first[1] or PENDING, quote1: first[2] or PENDING,
                role2: second[1] or PENDING, quote2: second[2] or PENDING,
                insight: first[4] or second[4] or PENDING, action: first[5] or second[5] or PENDING,
            })


def _scope_pages(slides: list[Slide], data: DeckData) -> None:
    _replace(slides[4], {
        7: "생명주기 6단계 × 4관점\n수동 평가 54문항", 8: f"System Evidence {len(data.items)}개 증적 점검\n5개 분석 유형",
        10: "인터뷰·문서 실사 수동 입력 자료 기준", 11: "Azure·Graph 읽기 전용 조회와 별도 승인 관리자 증적",
        14: "L1=0%, L2<80%, L3<90%, L4<100%, L5=100%\n조회 실패·필수 값 미확인은 확인 중",
        17: "항목·단계·유형별 API 충족률, 분자·분모·증적",
        24610: "임시 라이선스 발급·권한 변경을 실행한 것으로 표시하지 않습니다. API 평가는 전사 성숙도·실효성과 구분합니다.",
    })
    _replace(slides[12], {
        8: f"- System Evidence {len(data.items)}개 구성·기록 수집·분석 -",
        9: "9. System 데이터 수집 범위 및 방법\n10. Lifecycle 단계별 System 실측 수준\n"
           f"11. System Evidence {len(data.items)}개 항목별 판정 결과\n12~15. 상세 분석",
    })
    groups = data.groups()
    _replace(slides[13], {
        24053: story.method_texts(data)[24053],
        24128: f"I. {len(data.items)}개 항목 5개 분석 유형",
        4: " - 실제 관측 API 범위", 6: " - " + (data.collected_label() or PENDING),
        8: " - 읽기 전용·별도 승인 증적", 10: " - 마스킹 원천 JSON·분자·분모",
        12: " - 발급·보유 여부 별도 확인",
        24344: "L1 Initial\n확인된 충족률 0%",
        24379: "L2 Managed\n0% 초과~80% 미만",
        24415: "L3 Defined\n80% 이상~90% 미만",
        24452: "L4 Governed\n90% 이상~100% 미만",
        24490: "L5 Optimized\nAPI 충족률 100%",
        24529: "API·별도 승인 읽기 증적 기준. 미지원 플랫폼을 수집한 것으로 표시하지 않습니다.",
        24569: "수동 응답과 API 실측을 구분하며, 미입력·미확인 항목은 0점으로 환산하지 않습니다.",
        24610: FOOTNOTE,
    })
    _table(slides[13], 21, [["분석 유형", "확인 내용", "항목 수"]] + [
        [key + " " + label, "API 구성·기록", str(len(codes))] for key, label, codes in groups
    ])
    collection = data.collection
    counts = (
        [sum(agent.platform == platform for agent in collection.copilot_agents)
         if collection.facts.get("copilot_inventory_complete") is True else None
         for platform in ("copilot_studio", "agent_builder")]
        + [len([agent for agent in collection.agents if agent.platform == "foundry"])
           if collection.facts.get("agent_inventory_complete") is True else None]
        if collection else [None] * 3
    )
    rows = [["플랫폼", "관측 Agent·후보", "수집 방식", "항목 분해"]]
    for index, name in enumerate(("Copilot Studio", "Agent Builder", "Foundry")):
        rows.append([name, str(counts[index]) if counts[index] is not None else PENDING,
                     "승인 위임 읽기" if index < 2 else "진단 SP 읽기", PENDING])
    external_total = 0
    external_complete = not collection or not collection.facts.get("agent365_requested")
    for name, provider in (("ChatGPT Enterprise", None), ("Amazon Bedrock", "AmazonBedrock"),
                           ("Snowflake Cortex", "SnowflakeAI"), ("Claude Enterprise", None)):
        if provider and collection and collection.facts.get("agent365_registry_complete") is True:
            packages = [package for package in collection.agent365_packages if package.platform == provider]
            external_total += len(packages)
            external_complete = True
            rows.append([name, str(len(packages)), "Agent 365 API", "항목별 원천 조건"])
        else:
            rows.append([name, PENDING, "미지원·별도 원천 필요", PENDING])
    rows.append(["통합 관측 합계", str(sum(counts) + external_total)
                 if all(value is not None for value in counts) and external_complete else PENDING,
                 "전사 전체 수가 아님", f"SE {len(data.items)}개"])
    _table(slides[14], 12, rows)
    _table(slides[14], 16, [["코드·항목", "관측 범위", "측정 상태·한계", "정보 확인"]] + [
        [item.code + " " + story.topic(data, item.code), item.metric or PENDING,
         "운영자 직접 확인" if item.status == "운영자 직접 확인" else "API 분모별 확인",
         "확인" if item.score is not None else PENDING]
        for item in list(data.items.values())[:7]
    ])
    _replace(slides[14], {
        24053: f"플랫폼별 관측 목록과 {len(data.items)}개 증적 항목을 구분합니다. 환경·프로젝트·리소스·금액 분모를 전사 Agent 커버리지로 합산하지 않습니다.",
        44580: f"III. 항목별 측정 범위 예시 (전체 {len(data.items)}개는 다음 판정 표)",
        44596: f"판정 확인 {len(data.scored)}개\n자동·수동 최종 판정",
        44604: f"판정 보류 {len(data.pending)}개\n" + (
            data.pending_reason("OT-SY-36") if len(data.pending) == 1 and data.pending[0].code == "OT-SY-36"
            else "권한·필드·분모 확인 필요"
        ),
        44613: "전사 커버리지 확인 중\n플랫폼별 적용 범위 별도",
        44624: "미관측·실패·빈 분모는 확인 중입니다.\n수동 판정은 API 원천과 구분하여 표시합니다.\n구성 존재로 정책 실효성·승인·자동 집행을 추론하지 않습니다.",
        24610: FOOTNOTE,
    })


def _stage_system_text(data: DeckData, prefix: str, score: float | None) -> str:
    area = data.assessment.areas[prefix]
    total = sum(item.area == prefix for item in data.items.values())
    return f"{_number(score)} · {area.system_scored}/{total}"


def _system_pages(slides: list[Slide], data: DeckData) -> None:
    from easm_agent.report_pptx import replace_text, shape

    slide = slides[15]
    _replace(slide, {24652: f"System Evidence {len(data.items)}개 중 {len(data.scored)}개 최종 판정을 확인했습니다. 자동·수동 원천을 구분하며 전사 성숙도·정책 실효성을 단정하지 않습니다.",
                     6: f"최종 판정 {len(data.scored)}/{len(data.items)}개",
                     7: "미확인 항목은 평균에서 제외", 8: "구성·기록 범위만 평가", 28602: FOOTNOTE})
    for area, bar_id, label_id, info_id in zip(
        data.assessment.areas.values(), (25460, 25640, 25829, 26027, 26234, 26450),
        (25519, 25702, 25894, 26095, 26305, 2),
        (44223, 44234, 44246, 44259, 44273, 44288), strict=True,
    ):
        _bar(slide, bar_id, area.system, top=True)
        target = shape(slide, label_id)
        replace_text(target, _number(area.system))
        if area.system is not None:
            target.top = shape(slide, bar_id).top - Inches(0.25)
        _replace(slide, {info_id: f"{area.system_scored}/{area.system_total}개 확인"})
    _remove(slide, (44223, 44234, 44246, 44259, 44273, 44288))
    for (key, label, codes), label_id, score_id in zip(
        data.groups(), (27070, 27319, 27577, 27844, 28120), (27152, 27404, 27665, 4, 28214), strict=True,
    ):
        _replace(slide, {label_id: key + " " + label, score_id: _number(data.average(codes), level=True)})
    rows = [["Lifecycle 단계", "점수 · 판정 수", "최저 판정 항목", "관측값·범위"]]
    for prefix, _, korean, english, _ in AREAS:
        items = [item for item in data.scored if item.area == prefix]
        lowest = min(items, key=lambda item: (item.score, item.code)) if items else None
        rows.append([f"{english} ({korean})", _stage_system_text(data, prefix, data.assessment.areas[prefix].system),
                     story.topic(data, lowest.code) if lowest else PENDING,
                     ((lowest.metric or PENDING) + " (" + data.level(lowest.code) + ")") if lowest else PENDING])
    _table(slide, 3, rows)

    slide = slides[16]
    records = list(data.items.values())
    split = (len(records) + 1) // 2
    table = _table_shape(slide, 3).table
    while len(table.rows) < split + 1:
        table._tbl.append(deepcopy(table.rows[len(table.rows) - 1]._tr))
    rows = [["코드·항목", "실측", "판정", "코드·항목", "실측", "판정"]]
    for index in range(split):
        values = []
        for item in (records[index], records[index + split] if index + split < len(records) else None):
            if item is None:
                values.extend(["", "", ""])
                continue
            grade = f"L{item.score}" if item.score is not None else (
                METRIC_ONLY if item.status == METRIC_ONLY else PENDING
            )
            values.extend([item.code + " " + story.topic(data, item.code), item.metric or PENDING, grade])
        rows.append(values)
    _table(slide, 3, rows)
    buckets = story.distribution(data)
    reference_count = sum(item.status == METRIC_ONLY for item in data.items.values())
    pending_count = len(data.pending) - reference_count
    for label, value in zip((28662, 28701, 28749, 28786, 28849), buckets, strict=True):
        _replace(slide, {label: f"{value}개"})
    for identifier in (28651, 28687, 28732, 44321, 44358, 44421, 44493):
        target = next((target for target in slide.shapes if target.shape_id == identifier), None)
        if target is not None:
            target.width = target.height = 0
    _replace(slide, {
        28603: story.headline_matrix(data), 28605: f"11. System Evidence {len(data.items)}개 항목별 판정 결과",
        28872: f"자동·수동 최종 평가\n확인 {len(data.scored)}개 · 보류 {pending_count}개"
               + (f" · 참고 {reference_count}개" if reference_count else "")
               + "\n정책 실효성·조직 전체 성숙도와 구분",
        44339: "확인", 44378: f"{len(data.scored)}개",
        44399: "미판정" if reference_count else "보류", 44444: f"{len(data.pending)}개",
        44468: "전사 범위", 44519: PENDING, 44546: "API 분모별 원천·범위 확인", 28896: FOOTNOTE,
    })
    reasons = [f"{code}: {data.pending_reason(code)}"
               for code in ("BI-SY-13", "OT-SY-36") if data.score(code) is None]
    if reasons:
        replace_text(shape(slide, 28896), "※ " + " · ".join(reasons), size=8.5)


def _cross_and_business(slides: list[Slide], data: DeckData) -> None:
    slide = slides[22]
    for area, system_id, interview_id, final_id in zip(
        data.assessment.areas.values(), (18, 26, 33, 40, 47, 54),
        (19, 27, 34, 41, 48, 55), (20, 28, 35, 42, 49, 56), strict=True,
    ):
        _replace(slide, {system_id: _number(area.system), interview_id: _number(area.interview),
                         final_id: _number(area.final)})
    # Original example bars are not valid for arbitrary manual scores.
    for target in slide.shapes:
        if (not target.has_text_frame or not target.text.strip()) and not target.has_table and Inches(2.1) <= target.top <= Inches(4.1):
            target.width = target.height = 0
    _remove(slide, (5, 6, 7, 8, 9, 10, 11, 12, 57, 59))
    _replace(slide, {58: "프로세스 진단", 60: "System 실측"})
    from easm_agent.report_pptx import shape

    shape(slide, 58).left, shape(slide, 58).width = Inches(2), Inches(1.7)
    shape(slide, 60).left, shape(slide, 60).width = Inches(4), Inches(1.7)
    for system_id, interview_id in zip((18, 26, 33, 40, 47, 54), (19, 27, 34, 41, 48, 55), strict=True):
        shape(slide, system_id).left, shape(slide, system_id).width = Inches(4), Inches(1.7)
        shape(slide, interview_id).left, shape(slide, interview_id).width = Inches(2), Inches(1.7)
    corrections = sum(area.status == "인터뷰-실측 괴리" for area in data.assessment.areas.values())
    manual = sum(item.score is not None for item in data.assessment.interview_items)
    _replace(slide, {
        24053: "수동 프로세스 점수와 API 구성·기록 점수를 구분하여 대조합니다. 미입력 영역은 비교·보정을 확정하지 않습니다.",
        62: f"괴리 보정 {corrections}개 단계" if manual else "수동 응답 입력 후 대조",
        63: "실제 입력 자료와 API 분모 차이를 검토합니다.", 24193: "원천 범위 일치 여부",
        24194: "서로 다른 모집단·기간의 수치를 직접 비교하지 않습니다.",
        24199: f"수동 응답 확인 {manual}/54개", 24200: "API 증적과 수동 자료를 함께 검토",
        24610: "확인되지 않은 수동 응답·증적은 0점이나 과대 응답으로 판정하지 않습니다.",
    })
    rows = [["단계", "수동 입력", "API 관측", "대조 상태"]]
    for prefix, _, korean, _, _ in AREAS[:5]:
        area = data.assessment.areas[prefix]
        related = [item for item in data.items.values() if item.area == prefix]
        rows.append([korean, _number(area.interview), _number(area.system),
                     "입력 범위 검토" if area.interview is not None and related else PENDING])
    _table(slide, 24203, rows)

    _replace(slides[2], {
        5: "고객의 AX 목표·사업 일정·생산성 목표는 별도 승인 자료가 있어야 기재할 수 있습니다. 본 보고서는 관측된 API 구성과 입력된 수동 증적을 구분합니다.",
        13: "II. 고객 사업 목표와 확산 조건 (별도 확인 필요)",
        16: "정량 생산성 목표 " + PENDING, 18: "신규 서비스·출시 일정 " + PENDING,
        21: "제작 참여자·전사 Agent 목표 " + PENDING, 7: "사업 목표·성과·출시 일정은 API가 수집한 지표가 아닙니다.",
    })
    _replace(slides[3], {
        5: "현안과 고객의 목소리는 실제 인터뷰·사업 자료를 입력한 뒤 확정합니다. API 구성만으로 비용 급증·출시 보류·성과 미달을 단정하지 않습니다.",
        8: PENDING, 9: "제작 참여 직원 수 확인 필요", 10: "관측 범위 한정",
        11: "전체 플랫폼 수 별도 확인", 12: PENDING, 13: "생산성 개선율 확인 필요",
        17: "고객 보안·출시 관련 인터뷰 " + PENDING,
        21: "비용 증가 원인·부서 귀속 관련 인터뷰 " + PENDING,
        24: "투자 성과·의사결정 관련 인터뷰 " + PENDING,
        58: "요청·승인 처리 기간 관련 인터뷰 " + PENDING,
        44805: f"프로세스 54개 수동 문항과 System Evidence {len(data.items)}개를 구분하여 원인을 확인합니다.",
        7: "실제 VOC·사업 성과 원천이 없으면 원본 가상 인용을 사용하지 않습니다.",
    })
    _replace(slides[23], {
        3: "관측된 API 구성·기록에서 개선 검토 대상을 찾되, 사업 영향·원인·기대 효과는 별도 고객 자료와 검증이 필요합니다.",
        46: "고객 보안 VOC " + PENDING, 47: data.fact("BI-SY-14") + "\n" + data.fact("OT-SY-37"),
        51: "출시 재개·사고 감소 효과\n고객 검증 필요",
        53: "고객 비용 VOC " + PENDING, 54: data.fact("OT-SY-36") + "\n" + data.fact("OT-SY-38"),
        58: "비용 절감·예측 효과\n별도 성과 검증",
        60: "고객 투자 성과 VOC " + PENDING, 61: data.fact("BI-SY-17"),
        45249: "투자 대비 효과\n고객 원천 확인 필요",
        45251: "고객 확산 VOC " + PENDING, 45252: data.fact("DM-SY-01") + "\n" + data.fact("BI-SY-12"),
        45256: "전사 확산 목표\n고객 원천 확인 필요",
        45258: "원인과 사업 성과는 API 구성 충족률만으로 확정하지 않습니다.",
        7: "개선 방안은 검토안입니다. 고객 목표·이행·운영 결과를 별도로 검증해야 합니다.",
    })
    _replace(slides[26], {
        3: "Framework 설계·Platform 구축·운영 정착은 고객과 범위·기간·성공 기준을 합의할 검토안입니다. API 구성 충족률이 사업 성과를 보장하지 않습니다.",
        9: f"현재 판정 {len(data.scored)}/{len(data.items)}개",
        60: pct(data.ratio("OT-SY-36")) if data.ratio("OT-SY-36") is not None else PENDING,
        44161: pct(data.rate("registry.match")) if data.rate("registry.match") is not None else PENDING,
        44162: "고객 협의",
        44166: pct(data.rate("approval.match")) if data.rate("approval.match") is not None else PENDING,
        44167: "고객 협의",
        44171: str(data.value("security.exposure.open")) if data.value("security.exposure.open") is not None else PENDING,
        44172: "고객 협의",
        61: f"{data.l3_min('OT-SY-36'):.0%} 이상" if data.ratio("OT-SY-36") is not None else PENDING,
        44176: "생산성 목표와 실제 절감 시간은\n별도 고객 성과 자료로 확인",
        44178: "신규 서비스와 출시 시점은\n고객 사업 계획으로 확인",
        44181: "비용·성과 원천을 연결한 뒤\n투자 의사결정 자료로 검토",
        7: "표시 목표는 검토안이며 실현 성과가 아닙니다. 확인된 판정과 별도 사업 증적을 구분합니다.",
        58: "III. 비즈니스 효과 (고객 검증 필요)",
        2: "(관측 범위)", 4: "(범위 협의)", 5: "(범위 협의)", 12: "(별도 검증)",
    })
    for identifier in (46102, 46146, 46284, 46332, 46482, 46534, 46696):
        _bar(slides[26], identifier, None)
    _remove(slides[26], (46191, 46381, 46587, 46752))


def populate_business_deck(slides: list[Slide], data: DeckData, workbook: Path) -> None:
    from easm_agent.report_pptx import (
        build_creation,
        build_identity,
        build_operations,
    )

    if len(slides) != BIZ_SLIDE_COUNT or not data.items:
        raise ValueError("Biz 보고서에는 승인된 27장 템플릿과 SY 항목을 포함한 Excel이 필요합니다.")
    manual = read_manual_evidence(workbook)
    _replace(slides[0], {4: f"{data.customer} AI Agent Governance Readiness 진단",
                         10: data.collected_label() or PENDING,
                         11: data.disclosure or "저장 실측·수동 입력 기준. 미확인 사업 지표는 별도 확인"})
    _executive(slides[1], data)
    _overall(slides[5], data, manual)
    _manual_pages(slides, data, manual)
    _scope_pages(slides, data)
    _system_pages(slides, data)
    build_creation(slides[17], data)
    build_identity(slides[18], data)
    build_operations(slides[20], data)
    from easm_agent.report_pptx import shape

    shape(slides[17], 29092).width = Inches(1.65)
    shape(slides[17], 29124).left = Inches(2.6)
    shape(slides[17], 29157).left = Inches(2.78)
    shape(slides[17], 29157).width = Inches(3)
    _replace(slides[18], {44574: "ID·Agent 모집단별 관측"})
    _table(slides[17], 58, [["API 항목", "충족 / 측정 분모", "L3 하한", "판정"]] + [
        [code, _measured_text(data, code), f"{data.l3_min(code):.0%}", data.level(code)]
        for code in ("DM-SY-01", "DS-SY-05", "BI-SY-12")
    ])
    _table(slides[20], 64, [["API 항목", "충족 / 측정 분모", "L3 하한", "판정"]] + [
        [code, _measured_text(data, code),
         f"{data.l3_min(code):.0%}", data.level(code)]
        for code in ("OE-SY-26", "OE-SY-30", "OT-SY-36", "OT-SY-38")
    ])
    # The security page has a new box contract; use the same narrative/metric helpers.
    for code, identifiers in zip(story.security_cards(data), (
        (36167, 36182, 36191, 36224, 36201, 36212),
        (36237, 36266, 36282, 36336, 36299, 36317),
        (36356, 36399, 36422, 36497, 36446, 36471),
    ), strict=True):
        card = story.card_texts(data, code)
        _replace(slides[19], dict(zip(identifiers[:4], (card["title"], card["value"], card["detail"], card["target"]), strict=True)))
        for identifier in identifiers[4:]:
            _bar(slides[19], identifier, None)
    rows = story.exposure_rows(data) or story.defender_rows(data) or story.fallback_security_rows(data)
    _table(slides[19], 36, rows)
    _replace(slides[19], {
        36147: story.headline_security(data), 36524: "II. 보안 점검 원천·관측 범위",
        36582: "III. 외부 도구 연결 보호", 3: story.security_box(data)[0],
        4: "구성·기록 범위 한정", 36678: story.security_box(data)[1], 36712: FOOTNOTE,
    })
    _cross_and_business(slides, data)
    _replace(slides[24], {
        40776: "관측값을 바탕으로 개선 우선순위를 검토하며, 이행 범위·기간·성공 기준은 고객과 협의합니다.",
        4: "Phase 1 · 우선 확인", 5: "권한·원천·미확인 값 보완",
        7: "Phase 2 · 구성 개선 검토", 8: "담당·범위·증적 합의",
        10: "Phase 3 · 운영 효과 검증", 11: "고객 지표로 효과 확인",
        42244: _number(data.assessment.overall, level=True),
        42357: "현재 최종 점수 평균 (참고)\n후속 목표·기간은 고객 협의",
        41802: "III. 목표 수준 (고객 협의)",
        43666: "개선 범위·기간·목표는 검토안이며 이행 성과를 보장하지 않습니다.",
    })
    _table(slides[24], 3, story.plan_rows(data))
    for identifier in (42132, 42471, 42819, 43176):
        target = next((target for target in slides[24].shapes if target.shape_id == identifier), None)
        if target is not None:
            target.width = target.height = 0
    _remove(slides[24], (42586, 42702, 42937, 43056, 43297, 43419))
    shape(slides[24], 42244).top = Inches(4)
    shape(slides[24], 42357).left = Inches(7.85)
    shape(slides[24], 42357).top = Inches(4.5)
    shape(slides[24], 42357).width = Inches(2.5)
    shape(slides[24], 42357).height = Inches(1)
    _replace(slides[25], {
        40776: "관측된 구성·기록과 미확인 원천을 바탕으로 우선 검토 대상을 제안합니다. 범위·기간·역할은 고객과 별도 합의합니다.",
        8: "증적·운영 영향·우선순위 검토", 9: "우선 대상은 고객 협의 후 확정",
        43904: "역할·책임, 승인·운영 절차와\n측정 기준·증적을 설계합니다.",
        43951: "관측 가능한 API 구성과 증적을 연결하고\n실제 운영 효과를 별도로 검증합니다.",
        44179: "Iteration 범위·기간은 제안이며 자동 배포·역할 변경을 수행한 것이 아닙니다.",
    })
    candidates = sorted(data.scored, key=lambda item: (item.score, item.code))[:5]
    _table(slides[25], 7, [["대상 영역", "관측 근거", "API 수준", "검토 단계"]] + [
        [story.topic(data, item.code), (item.metric or PENDING) + " / " + (data.fraction(item.code) or PENDING), f"L{item.score}", "고객 협의"]
        for item in candidates
    ] + [[PENDING, PENDING, PENDING, "고객 협의"]] * max(0, 5-len(candidates)))
    for page, identifier, bottom, size in (
        (5, 3, 4.93, 9), (7, 3, 4.08, 9), (9, 3, 4.28, 9), (9, 5, 6.56, 8.5),
        (13, 21, 4.09, 9), (14, 12, 4.1, 8.5), (14, 16, 6.65, 8.5),
        (15, 3, 6.65, 8.5), (16, 3, 6.6, 8), (17, 58, 6.2, 9),
        (18, 46, 6.52, 8.5), (19, 36, 6.44, 8.5), (20, 64, 6.2, 8.5),
        (22, 24203, 6.65, 8.5), (24, 3, 6.42, 8.5), (25, 7, 3.38, 8.5),
    ):
        _fit_table(slides[page], identifier, bottom, size)
    for page, slide in enumerate(slides):
        for target in slide.shapes:
            if target.has_text_frame:
                for node in target._element.iter(qn("a:t")):
                    if node.text:
                        node.text = node.text.replace("20개", f"{len(data.items)}개").replace("OOO", data.name)
        # Side-by-side totals remain 22 numbered content pages; section dividers are unnumbered.
        if page in (1, 6, 12, 21):
            continue
        title = next((target for target in slide.shapes if target.has_text_frame and target.top < Inches(.4)
                      and target.text.strip()), None)
        if title is None and page != 0:
            raise ValueError(f"{page+1}번 슬라이드의 제목 계약이 없습니다.")


def populate_minimal_deck(slides: list[Slide], data: DeckData, workbook: Path) -> None:
    """Keep supplied prose and manual evidence; replace measured and dependent values only."""
    from easm_agent.report_pptx import replace_text, shape
    from easm_agent.report_values import PROCESS, REPORT, build_report_values

    book = canonical_workbook(workbook)
    try:
        values = build_report_values(book)
        manual = read_manual_evidence(workbook)
        for slide in slides:
            for target in _walk(slide.shapes):
                if target.has_text_frame:
                    text = re.sub(r"20\s*개(?=\s*(?:항목|SY|System))", f"{len(data.items)}개", target.text)
                    text = text.replace("System Evidence 20개", f"System Evidence {len(data.items)}개")
                    text = text.replace("OOO", data.name)
                    if text != target.text:
                        replace_text(target, text.replace("\v", "\n"))
        _replace(slides[0], {
            10: data.collected_label() or PENDING,
            11: "System Evidence만 저장 API 관측으로 갱신. 인터뷰·문서·인용은 제공 Excel 입력 유지.\n"
                "설명·제언·업무 목표는 원문 참고 자료이며 API 검증 결과가 아님. 미관측 값은 확인 중.",
        })
        if data.registry_codes:
            _replace(slides[0], {
                11: f"System Evidence {len(data.items)}개 항목\n"
                    "등록부·플랫폼 API 구성·기록 평가\n"
                    "인터뷰·문서: 제공 Excel 입력 유지\n"
                    "실제 실행 성공·보안 효과와 구분",
            })
        shape(slides[0], 11).height = Inches(1.3)
        _scope_pages(slides, data)
        _system_pages(slides, data)
        for binding in values.bindings:
            _replace(slides[binding.page], {binding.shape: values.display(binding)})
        for index, bar_id in enumerate((25460, 25640, 25829, 26027, 26234, 26450)):
            area = values.areas[AREAS[index][0]]
            if area.system is not None:
                label = shape(slides[15], (25519, 25702, 25894, 26095, 26305, 2)[index])
                bar = shape(slides[15], bar_id)
                label.top = bar.top + bar.height - label.height - Inches(.04)
        shape(slides[16], 44468).width = Inches(1.05)
        shape(slides[16], 44519).left = Inches(9.05)
        shape(slides[16], 44519).width = Inches(1.2)
        _replace(slides[16], {44546: "API 분모별 원천 확인"})
        for page in (15, 5):
            table = _table_shape(slides[page], 3).table
            for index in range(6):
                row = index + 5
                if page == 5:
                    for column, source in ((1, "J"), (2, "K"), (3, "L"), (4, "M")):
                        value = values.cells[REPORT, f"{source}{row}"]
                        replace_text(table.cell(index+1, column), _number(value))
                else:
                    prefix = AREAS[index][0]
                    replace_text(table.cell(index+1, 1), _stage_system_text(data, prefix, values.areas[prefix].system))
            if page == 5:
                for column, source in ((1, "J"), (2, "K"), (4, "M")):
                    replace_text(table.cell(7, column), _number(values.cells[REPORT, f"{source}11"]))
        final = _number(values.overall, level=True)
        process = _number(values.cells[REPORT, "J11"], level=True)
        system = _number(values.cells[REPORT, "K11"], level=True)
        _replace(slides[1], {
            4: f"1.  AI Agent Governance 종합 수준은 {final} (제공 입력·API 관측 기준)",
            5: f"(프로세스 진단 {process} · System 실측 {system} / 판정 {len(data.scored)}/{len(data.items)}개)",
            6: "2.  수요 · 설계 단계는 제공 인터뷰와 System Evidence를 교차 확인",
            7: f"(인터뷰 대비 실측 1.5점 이상 괴리 보정 : {values.cells[REPORT, 'D20']}개 단계)",
            8: "3.  운영 · 최적화 단계 수준은 제공 입력과 API 관측을 구분",
            9: "(원문 인터뷰 진술은 보존하며, API 구성 존재로 운영 효과를 단정하지 않음)",
            11: "1.  생성 통제 : 승인 모집단·Shadow Agent 실측은 확인 중",
            12: "2.  책임 · 권한 통제 : " + data.fact("OE-SY-24"),
            13: "(계정 비활성을 소유자 퇴사로 단정하지 않음)",
            14: "3.  데이터 · 비용 통제 : " + _measured_text(data, "OT-SY-36"),
        })
        _replace(slides[5], {
            23790: f"{data.name} 종합 수준 {final} - 프로세스 {process}, API 구성·기록 {system}을 구분합니다.\n"
                   f"운영 API {_number(values.areas['OE'].system, level=True)} · "
                   f"최적화 API {_number(values.areas['OT'].system, level=True)}. "
                   "미확인 값은 보류하며 운영 효과·절차 부재를 단정하지 않습니다.",
            12: f"System 실측 ({len(data.items)}개 항목)",
            15: "괴리 보정 단계",
            23930: _measured_text(data, "OT-SY-36"),
            23967: "배포 전 평가 모집단\n확인 중",
            24008: data.fact("OE-SY-24"),
        })
        heatmap = ((11, 12, 13, 14, 15), (17, 18, 19, 20, 22), (24, 25, 26, 27, 28),
                   (30, 31, 32, 33, 34), (36, 37, 38, 39, 40), (42, 43, 44, 45, 46))
        for index, identifiers in enumerate(heatmap, 63):
            for identifier, column in zip(identifiers, "FGHIK", strict=True):
                _replace(slides[8], {identifier: _number(values.cells[PROCESS, f"{column}{index}"])})
        for page, offset in ((10, 0), (11, 6)):
            for index, identifiers in enumerate(((7, 9, 10, 12, 13, 15, 16),
                                                 (19, 22, 23, 25, 26, 28, 29),
                                                 (32, 34, 35, 37, 38, 40, 41))):
                first, second = manual.interviews[offset+index*2:offset+index*2+2]
                phase = (0 if page == 10 else 3) + index
                texts = (_number(values.areas[AREAS[phase][0]].interview, level=True),
                         first[1], first[2], second[1], second[2], first[4] or second[4], first[5] or second[5])
                for identifier, text in zip(identifiers, texts, strict=True):
                    target = shape(slides[page], identifier)
                    if target.text.replace("\v", "\n") != (text or PENDING).replace("\v", "\n"):
                        replace_text(target, (text or PENDING).replace("\v", "\n"))
        for page, identifiers in (
            (17, (29337, 29542, 29772, 30027, 30307, 30612, 31081, 31371)),
            (18, (32796, 33369, 33978, 34623, 35188, 44574)),
            (19, (36182, 36266, 36399, 4)),
            (20, (37293, 37548, 37828, 38133, 38463, 38818)),
        ):
            _replace(slides[page], dict.fromkeys(identifiers, PENDING))
        for page, identifiers in (
            (17, (29226, 29299, 29416, 29499, 29631, 29724, 29871, 29974, 30136, 30249,
                  30426, 30549, 31011, 31224, 31297)),
            (19, (36201, 36212, 36299, 36317, 36446, 36471)),
            (20, (37198, 37245, 37443, 37495, 37713, 37770, 38008, 38070, 38328, 38395, 38673, 38745)),
        ):
            _remove(slides[page], identifiers)
        _table(slides[17], 58, [["항목", "실측 결과", "L3 목표 기준", "판정"]] + [
            [code, data.fraction(code) or PENDING, f"{data.l3_min(code):.0%}", data.level(code)]
            for code in ("DM-SY-01", "DS-SY-05", "BI-SY-12")
        ])
        for page, identifier in ((18, 46), (19, 36)):
            table = _table_shape(slides[page], identifier).table
            for row in list(table.rows)[1:]:
                for cell in list(row.cells)[1:]:
                    replace_text(cell, PENDING)
        # "과다 권한 유형" (columns 3-4) reuses the already-measured 2b_세부 내역 role breakdown;
        # "고아 · 미지정 구분" (columns 1-2) stays pending - "소유자 퇴사" needs separate HR data this
        # system does not collect, and partially filling only 2 of its 3 rows would be misleading.
        if "2b_세부 내역" in book.sheetnames:
            detail = book["2b_세부 내역"]
            rows = list(_table_shape(slides[18], 46).table.rows)
            counts: list[float] = []
            for offset, row in zip(range(12, 15), rows[1:4], strict=True):
                label, count = detail[f"A{offset}"].value, detail[f"B{offset}"].value
                if label is not None:
                    replace_text(row.cells[2], str(label))
                if isinstance(count, (int, float)):
                    replace_text(row.cells[3], f"{count:g}")
                    counts.append(count)
            # B16 is itself a formula (not yet recalculated at this point) - sum the real values
            # already read above instead of trusting its cached/formula cell value.
            if len(counts) == 3:
                replace_text(rows[4].cells[3], f"{sum(counts):g}")
        _table(slides[20], 64, [["항목", "실측 결과", "L3 목표 기준", "판정"]] + [
            [code, _measured_text(data, code), f"{data.l3_min(code):.0%}", data.level(code)]
            for code in ("OE-SY-26", "OT-SY-36", "OT-SY-38")
        ])
        # The original horizontal cross-validation axis stops at L4.
        chart = slides[22]
        for level, identifier in enumerate((6, 8, 10, 12), 1):
            label = f"L{level}"
            _replace(chart, {identifier: label})
            shape(chart, identifier).left = Inches(1.98 + (level-1)*.98) - shape(chart, identifier).width//2
            grid = next(s for s in chart.shapes if s.shape_id == identifier-1)
            grid.left = Inches(1.98 + (level-1)*.98)
        fifth = deepcopy(shape(chart, 12)._element)
        fifth.find(qn("p:nvSpPr")).find(qn("p:cNvPr")).set("id", "50001")
        chart.shapes._spTree.append(fifth)
        fifth_shape = shape(chart, 50001)
        replace_text(fifth_shape, "L5")
        fifth_shape.left = Inches(5.9) - fifth_shape.width//2
        for index, triple in enumerate(((15, 16, 17), (23, 24, 25), (30, 31, 32),
                                         (37, 38, 39), (44, 45, 46), (51, 52, 53))):
            line, point_a, point_b = [next(s for s in chart.shapes if s.shape_id == identifier) for identifier in triple]
            row = index + 5
            scores = [values.cells[REPORT, f"{column}{row}"] for column in ("K", "J")]
            complete_scores = all(isinstance(value, (int, float)) for value in scores)
            if not complete_scores:
                _remove(chart, triple)
            else:
                for point, value in zip((point_a, point_b), scores, strict=True):
                    point.left = Inches(1.98 + (value-1)*.98) - point.width//2
                if abs(point_a.left + point_a.width//2 - point_b.left - point_b.width//2) < point_a.width//2:
                    center_x, center_y = point_b.left + point_b.width//2, point_b.top + point_b.height//2
                    point_b.width = point_b.height = round(min(point_a.width, point_a.height) * .6)
                    point_b.left, point_b.top = center_x - point_b.width//2, center_y - point_b.height//2
                line.left = min(point_a.left+point_a.width//2, point_b.left+point_b.width//2)
                line.width = abs((point_a.left+point_a.width//2)-(point_b.left+point_b.width//2))
            for kind, (identifier, column) in enumerate(zip(
                ((18, 26, 33, 40, 47, 54)[index], (19, 27, 34, 41, 48, 55)[index]),
                ("K", "J"), strict=True,
            )):
                target = shape(chart, identifier)
                value = values.cells[REPORT, f"{column}{row}"]
                if complete_scores:
                    target.width = Inches(.36)
                    target.text_frame.word_wrap = False
                    target.text_frame.margin_left = target.text_frame.margin_right = 0
                    lower_first = point_a.left + point_a.width//2 <= point_b.left + point_b.width//2
                    label_on_left = lower_first if not kind else not lower_first
                    target.left = (
                        min(point_a.left, point_b.left) - Inches(.03) - target.width if label_on_left else
                        max(point_a.left + point_a.width, point_b.left + point_b.width) + Inches(.03)
                    )
                    target.top = point_a.top + point_a.height//2 - target.height//2
        cross = _table_shape(chart, 24203).table
        for index in range(1, len(cross.rows)):
            replace_text(cross.cell(index, 2), "API 단계 수준 상단 참조")
            replace_text(cross.cell(index, 3), "별도 대사")
        cross_shape = _table_shape(chart, 24203)
        for row in cross.rows:
            row.height = (Inches(6.6)-cross_shape.top)//len(cross.rows)
        for page in (17, 18, 19, 20):
            for target in _walk(slides[page].shapes):
                if target.has_text_frame:
                    text = target.text
                    if .55 < target.top/Inches(1) < 7 and re.search(r"\d|[⅓]", text):
                        replace_text(target, PENDING if len(text) < 25 else "해당 상세 지표는 실측 확인 중")
                    if page == 18 and not text.strip() and Inches(2) < target.top < Inches(4.1) and target.height < Inches(.3):
                        target._element.getparent().remove(target._element)
        months = sorted(key.split(".")[2] for key in data.metrics if key.startswith("cost.month.") and key.endswith(".total"))
        currencies = sorted({data.metrics[f"cost.month.{month}.total"].unit for month in months
                             if data.metrics[f"cost.month.{month}.total"].value is not None})
        _replace(slides[20], {37107: "(단위 : " + ("/".join(currencies) or PENDING) + ")"})
        for index, month in enumerate(months[-6:], 6-min(6, len(months))):
            metric = data.metrics[f"cost.month.{month}.total"]
            _replace(slides[20], {
                (37293, 37548, 37828, 38133, 38463, 38818)[index]:
                    f"{metric.value:.2f} {metric.unit}" if metric.value is not None else PENDING,
                (37342, 37602, 37887, 38197, 38532, 38892)[index]: month[:4] + "." + month[4:],
            })
        for page in (5, 23, 24, 26):
            for target in _walk(slides[page].shapes):
                if target.has_text_frame:
                    text = target.text.replace("L2.4", final)
                    if page in (23, 24):
                        text = re.sub(r"실측\s*L[\d.]+[~～]\s*[\d.]+", f"실측 {system}", text)
                        text = re.sub(r"(T3[/·]T4)\s*L[\d.]+", r"\1 API 유형별 수준 참조", text)
                    if text != target.text:
                        replace_text(target, text.replace("\v", "\n"))
        _replace(slides[22], {
            24053: "제공 인터뷰와 API 구성·기록을 교차 확인하며 미관측 값은 보정하지 않습니다.",
            62: f"괴리 보정 : {values.cells[REPORT, 'D20']}개 단계",
            24193: "단계별 관측 범위 확인",
            24194: "인터뷰의 '절차 없음' 진술은 보존.\n고아·비용 식별 상세 실측은 확인 중",
            24199: "제공 진술과 API 관측의\n모집단·평가 의미를 별도 대사",
            24610: "제공 입력과 실측 괴리가 설정 기준 이상이고 필수 신뢰도를 충족할 때만 보정. 미관측은 0점으로 환산하지 않음.",
        })
        _replace(slides[26], dict.fromkeys((60, 44161, 44166, 44171), PENDING))
        _remove(slides[26], (46102, 46284, 46482, 46696))
        _replace(slides[23], {
            47: data.fact("BI-SY-14") + "\n" + data.fact("OT-SY-37"),
            54: _measured_text(data, "OT-SY-36") + "\n" + data.fact("OT-SY-38"),
            61: data.fact("BI-SY-17") + "\n" + data.fact("OE-SY-24"),
            45252: data.fact("DM-SY-01") + "\n" + data.fact("BI-SY-12"),
        })
        # The supplied roadmap predates the current criteria and cannot be relabelled:
        # its orphan, exposure and registry recommendations have different meanings.
        priorities = sorted(
            (item for item in data.items.values() if item.score is None or item.score < 3),
            key=lambda item: (item.score is not None, item.score or 0, item.code),
        )[:8]
        plan = [
            ["Phase 1" if item.score is None else "Phase 2",
             item.title,
             item.code, "고객 협의",
             "증적 확인 후 판정" if item.score is None else
             f"구성·기록 보완\nL3 충족률 {data.l3_min(item.code):.0%} 이상"]
            for item in priorities
        ]
        for row in _table_shape(slides[24], 3).table.rows:
            if row.cells[0].is_merge_origin:
                row.cells[0].split()
        _table(slides[24], 3, [["단계", "개선 과제", "대상 항목", "주관", "검토 조치·기준"]] + (
            plan or [["Phase 3", "현 구성·기록 증적 정기 재점검", "전체 항목", "고객 협의", "API 범위 유지 확인"]]
        ))
        _replace(slides[24], {
            40776: "현행 평가 기준의 항목명·후속 조치를 바탕으로 구성·기록 보완과 미확인 원천 조회를 검토합니다. 운영 효과·기간·목표는 고객과 별도 합의합니다.",
            4: "Phase 1 · 증적 확인", 5: "미확인 원천·조회 범위 확인",
            7: "Phase 2 · 구성·기록 보완", 8: "현행 항목별 후속 조치 검토",
            10: "Phase 3 · 정기 재점검", 11: "운영 효과는 별도 검증",
        })
        _fit_table(slides[24], 3, 6.42, 7.5)
        candidates = sorted(data.scored, key=lambda item: (item.score, item.code))[:5]
        _table(slides[25], 7, [["대상 영역", "관측 근거", "API 수준", "검토 단계"]] + [
            [story.topic(data, item.code), data.fact(item.code), f"L{item.score}", "고객 협의"]
            for item in candidates
        ] + [[PENDING, PENDING, PENDING, "고객 협의"]] * max(0, 5-len(candidates)))
        _fit_table(slides[25], 7, 3.38, 8.5)
        _fit_table(slides[16], 3, 6.39 if len(data.items) > 26 else 6.45, 7.5 if len(data.items) > 26 else 8.5)
    finally:
        book.close()


def _restore_chart_shapes(source: Slide, target: Slide, identifiers: tuple[int, ...]) -> None:
    originals = {s.shape_id: s for s in _walk(source.shapes)}
    existing = {s.shape_id: s for s in _walk(target.shapes)}
    for identifier in identifiers:
        if identifier not in originals:
            raise ValueError(f"원본 그래프 도형이 없습니다: {identifier}")
        node = deepcopy(originals[identifier]._element)
        if identifier in existing:
            old = existing[identifier]._element
            old.getparent().replace(old, node)
        else:
            target.shapes._spTree.insert_element_before(node, "p:extLst")


def _progress_graph(
    slide: Slide, prototype: Slide, name: str, ratio: float | None, minimum: float,
    left: int, top: int, width: int, height: int,
) -> None:
    from easm_agent.report_pptx import add_bar, shape

    if ratio is None:
        return
    if not 0 <= ratio <= 1 or not 0 <= minimum <= 1:
        raise ValueError("PPT 충족률·L3 기준은 0~1 범위여야 합니다.")
    track = add_bar(slide, shape(prototype, 32523)._element)
    track.name = name + "-track"
    track.left, track.top, track.width, track.height = left, top, width, height
    if ratio > 0:
        bar = add_bar(slide, shape(prototype, 32613)._element)
        bar.name = name + "-value"
        bar.left, bar.top, bar.width, bar.height = left, top, round(width * ratio), height
    marker = add_bar(slide, shape(prototype, 32704)._element)
    marker.name = name + "-l3"
    marker.left = left + round(width * minimum) - marker.width // 2
    marker.top, marker.height = top - Inches(.05), height + Inches(.1)


def _stacked_graph(slide: Slide, first_id: int, second_id: int, ratio: float | None, width: int) -> None:
    from easm_agent.report_pptx import replace_text, shape

    if ratio is None:
        _remove(slide, (first_id, second_id))
        return
    if not 0 <= ratio <= 1:
        raise ValueError("PPT 구성 비율은 0~1 범위여야 합니다.")
    first, second = shape(slide, first_id), shape(slide, second_id)
    left = first.left
    first.width = round(width * ratio)
    second.left, second.width = left + first.width, width - first.width
    for target in (first, second):
        replace_text(target, "")
    if ratio == 0:
        _remove(slide, (first_id,))
    if ratio == 1:
        _remove(slide, (second_id,))


def _render_evidence_charts(
    slides: list[Slide], data: DeckData, book: Workbook,
    dated: list[datetime], record_count: int, used_count: int,
) -> None:
    from easm_agent.report_pptx import (
        Column,
        add_bar,
        column_layout,
        draw_columns,
        hide,
        presentation_template_path,
        replace_text,
        shape,
        text_color,
    )

    source = list(Presentation(presentation_template_path()).slides)
    prototype = source[18]
    _remove(slides[18], (
        32523, 32613, 32704, 33078, 33174, 33271, 33669, 33771, 33874,
        34296, 34404, 34513, 34959, 35073,
    ))
    for code, top, value_id in zip(
        ("OE-SY-24", "DS-SY-08", "DP-SY-20", "OE-SY-27", "DS-SY-09"),
        (2.176, 2.690, 3.204, 3.718, 4.232),
        (32796, 33369, 33978, 34623, 35188), strict=True,
    ):
        ratio = data.ratio(code)
        _progress_graph(
            slides[18], prototype, "easm-identity-" + code, ratio, data.l3_min(code),
            Inches(2.561), Inches(top), Inches(2.57), Inches(.241),
        )
        text_color(shape(slides[18], value_id), "000000" if ratio is not None else "666666")
    replace_text(shape(slides[18], 36146),
                 "막대: API 충족률 · 파란 선: 항목별 L3 기준. 고아·과다 권한 규모는 미확인입니다.\n"
                 "소유자 기록 누락은 퇴사·방치를 뜻하지 않습니다.", size=8.5)

    pairs = ((29226, 29299), (29416, 29499), (29631, 29724),
             (29871, 29974), (30136, 30249), (30426, 30549))
    layout, prototypes = column_layout(source[17], {
        "totals": (29337, 29542, 29772, 30027, 30307, 30612),
        "months": (29376, 29586, 29821, 30081, 30366, 30676),
        "components": (29262, 29457, 29677, 29922, 30192, 30487),
    }, pairs)
    _restore_chart_shapes(source[17], slides[17], tuple(prototypes))
    columns = []
    for row in range(5, 11):
        month = book["2a_월별 추이"].cell(row, 1).value
        count = sum(moment.year == month.year and moment.month == month.month for moment in dated) \
            if isinstance(month, datetime) and dated else None
        columns.append(Column(
            month.strftime("%Y.%m") if isinstance(month, datetime) else PENDING,
            count, count, str(count) if count is not None else PENDING, "",
        ))
    draw_columns(slides[17], columns, layout, prototypes, 1.7,
                 max((c.total for c in columns if c.total is not None), default=0) or 1, inside=False)
    _remove(slides[17], (29124, 29157))
    if not dated:
        hide(slides[17], list(layout["totals"]) + list(layout["months"]))
        missing = shape(slides[17], 29337)
        missing.left, missing.top, missing.width, missing.height = Inches(.6), Inches(2.7), Inches(5), Inches(.6)
        replace_text(missing, "생성 시각 미확인\n관측 목록 확보 후 생성월 분포를 표시합니다.", size=12)
        text_color(missing, "666666")

    for code, first, second in (
        ("DS-SY-05", 36201, 36212), ("BI-SY-13", 36299, 36317), ("OT-SY-37", 36446, 36471),
    ):
        _restore_chart_shapes(source[19], slides[19], (first, second))
        width = shape(slides[19], first).width + shape(slides[19], second).width
        ratio = data.ratio(code)
        _stacked_graph(slides[19], first, second, ratio, width)
        if ratio is not None:
            for identifier, fraction, label in ((first, ratio, "충족"), (second, 1-ratio, "미충족")):
                if fraction > 0:
                    replace_text(shape(slides[19], identifier), label if fraction >= .2 else "", size=9)

    _restore_chart_shapes(source[20], slides[20], (39277, 39603))
    width = shape(source[20], 39277).width + shape(source[20], 39438).width + shape(source[20], 39603).width
    _stacked_graph(slides[20], 39277, 39603, used_count / record_count if record_count else None, width)
    _remove(slides[20], (39945,))
    if record_count:
        _restore_chart_shapes(source[20], slides[20], (39772, 40122))
        for identifier, color in ((39772, "0070C0"), (40122, "A6A6A6")):
            marker = shape(slides[20], identifier)
            marker.fill.solid()
            marker.fill.fore_color.rgb = RGBColor.from_string(color)
        for identifier, count, color in ((39277, used_count, "FFFFFF"), (39603, record_count-used_count, "000000")):
            if count:
                target = shape(slides[20], identifier)
                target.name = "easm-usage-known" if identifier == 39277 else "easm-usage-unknown"
                if identifier == 39603:
                    target.fill.solid()
                    target.fill.fore_color.rgb = RGBColor.from_string("A6A6A6")
                target.text_frame.margin_left = target.text_frame.margin_right = 0
                target.text_frame.word_wrap = False
                replace_text(target, str(count) if target.width >= Pt(10 * len(str(count))) else "", size=10)
                text_color(target, color)
    else:
        _remove(slides[20], (39772, 40122))

    cost_pairs = ((37198, 37245), (37443, 37495), (37713, 37770),
                  (38008, 38070), (38328, 38395), (38673, 38745))
    cost_layout, cost_prototypes = column_layout(source[20], {
        "totals": (37293, 37548, 37828, 38133, 38463, 38818),
        "months": (37342, 37602, 37887, 38197, 38532, 38892),
        "components": (37392, 37657, 37947, 38262, 38602, 38967),
    }, cost_pairs)
    _restore_chart_shapes(source[20], slides[20], (*cost_prototypes, 37152))
    costs, units = [], set()
    for row in range(5, 11):
        month = book["2a_월별 추이"].cell(row, 7).value
        key = "cost.month." + month.strftime("%Y%m") + ".total" if isinstance(month, datetime) else ""
        value = data.value(key)
        amount = value if type(value) in (int, float) else None
        if amount is not None:
            if amount < 0:
                raise ValueError("음수 월별 비용은 막대 대신 원천 값 확인이 필요합니다.")
            units.add(data.metrics[key].unit)
        costs.append(Column(month.strftime("%Y.%m") if isinstance(month, datetime) else PENDING,
                            amount, amount, f"{amount:g}" if amount is not None else PENDING, ""))
    comparable = (
        len(units) == 1 and re.fullmatch(r"[A-Z]{3}", next(iter(units))) is not None
        and any(c.total is not None for c in costs)
    )
    draw_columns(slides[20], costs if comparable else [
        Column(c.label, None, None, "", "") for c in costs
    ], cost_layout, cost_prototypes, 1.45,
        max((c.total for c in costs if c.total is not None), default=0) or 1, inside=False)
    if not comparable:
        hide(slides[20], list(cost_layout["totals"]) + list(cost_layout["months"]))
        _remove(slides[20], (37152, 37107))
        missing = shape(slides[20], 37293)
        missing.left, missing.top, missing.width, missing.height = Inches(.6), Inches(2.5), Inches(5.2), Inches(.8)
        replace_text(missing, "월별 청구 금액·통화 비교 보류\n구독별 청구를 대사한 뒤 추이를 표시합니다.", size=12)
        text_color(missing, "666666")
    else:
        _restore_chart_shapes(source[20], slides[20], (36978, 37107))
        label = shape(slides[20], 36978)
        label.left, label.width = Inches(.6), Inches(4.1)
        replace_text(label, "현재 확보된 Azure AI 리소스 비용", size=9)
        replace_text(shape(slides[20], 37107), "단위: " + next(iter(units)), size=9)

    _remove(slides[16], (28651, 28687, 28732, 44321, 44358, 44421, 44493))
    _restore_chart_shapes(source[16], slides[16], (44321,))
    counts = list(zip(
        story.distribution(data), (28662, 28701, 28749, 28786, 28849), strict=True,
    )) + [(len(data.scored), 44378), (len(data.pending), 44444)]
    for index, (count, value_id) in enumerate(counts):
        value = shape(slides[16], value_id)
        value.left, value.width = Inches(9.68), Inches(.7)
        value.text_frame.margin_left = value.text_frame.margin_right = 0
        value.text_frame.word_wrap = False
        replace_text(value, value.text, size=10)
        if count:
            bar = add_bar(slides[16], shape(source[16], 28687)._element)
            bar.name = f"easm-grade-count-{index}"
            bar.width = round(Inches(1.14) * count / len(data.items))
            bar.top = value.top + (value.height - bar.height) // 2
            bar.fill.fore_color.rgb = RGBColor.from_string(
                ("C00000", "A6A6A6", "0070C0", "0070C0", "A6A6A6", "0070C0", "A6A6A6")[index],
            )
    for left, code, goal_id, label_id in (
        (.43, "DS-SY-05", 61, 63), (1.87, "OE-SY-24", 44162, 44164),
        (3.32, "BI-SY-13", 44167, 44169), (4.76, "OT-SY-36", 44172, 44174),
    ):
        ratio = data.ratio(code)
        _progress_graph(
            slides[26], prototype, "easm-kpi-" + code, ratio, data.l3_min(code),
            Inches(left+.1), Inches(4.52), Inches(1.16), Inches(.18),
        )
        if ratio is not None:
            shape(slides[26], goal_id).top = Inches(4.85)
            shape(slides[26], label_id).top = Inches(5.3)
            if code == "OT-SY-36":
                replace_text(shape(slides[26], 44171), pct(ratio), size=16)
                replace_text(shape(slides[26], 44173), "금액 기준", size=10)
                replace_text(shape(slides[26], goal_id), f"{data.l3_min(code):.0%} 이상", size=12)
                replace_text(shape(slides[26], label_id), "L3 기준", size=10)


def populate_executive_deck(slides: list[Slide], data: DeckData, workbook: Path) -> None:
    """Write the default report for decision makers, without a second presentation."""
    from easm_agent.report_pptx import replace_text, shape
    from easm_agent.report_values import REPORT, build_report_values

    populate_minimal_deck(slides, data, workbook)
    manual = read_manual_evidence(workbook)
    _manual_pages(slides, data, manual)
    book = canonical_workbook(workbook)
    try:
        values = build_report_values(book)
        details = book["2b_세부 내역"]
        records = [row for row in details.iter_rows(min_row=37, values_only=True) if row[0]]
        total = details["B24"].value
        total_text = f"{total:g}개" if type(total) in (int, float) else PENDING
        platforms = len({row[0] for row in records}) if records else None
        used = sum(isinstance(row[9], datetime) for row in records)
        dated = [row[8] for row in records if isinstance(row[8], datetime)]
        overall = _number(values.overall, level=True)
        process = _number(values.cells[REPORT, "J11"], level=True)
        system = _number(values.cells[REPORT, "K11"], level=True)

        def observed(code: str) -> str:
            return data.fraction(code) or PENDING

        _replace(slides[0], {11: "경영진 의사결정 보고서\n"
                                "제공 Excel 입력·수집 결과 기준\n"
                                "설정·기록과 실제 운영 효과 구분"})
        _replace(slides[1], {
            4: f"1. 종합 수준 {overall} - 확대 조건을 먼저 확인",
            5: f"(절차 {process} · 시스템 설정·기록 {system}. 서로 다른 근거)",
            6: f"2. 점검 {len(data.items)}개 중 {len(data.scored)}개 판정",
            7: f"(L3 이상 {data.passed}개 · L3 미만 {len(data.scored)-data.passed}개 · 보류 {len(data.pending)}개)",
            8: "3. 설정 점수가 높아도 업무 성과·안전성을 보장하지 않음",
            9: "(관측 범위와 실제 운영 결과를 구분해 확대·보류 결정)",
            11: "1. 데이터 보호 규칙 : " + observed("DS-SY-05") + " 관리 환경",
            12: "2. 소유자 기록 : " + observed("OE-SY-24") + " 등록 패키지",
            13: "(소유자 기록은 실제 책임 승인·재직 여부와 별도)",
            14: "3. 비용 판단 : " + _measured_text(data, "OT-SY-36"),
            16: "1. CISO·CIO : 고객 공개 전 데이터 보호·책임 검증",
            17: "2. CFO·현업 : 청구와 업무 성과를 연결한 뒤 확대 검토",
            18: "(저위험 내부 시범의 범위·기한·중단 기준부터 합의)",
            19: "(후속 조치는 제안이며 승인·이행 완료가 아님)",
        })
        _replace(slides[2], {
            5: "에이전트 수보다 중요한 것은 확대할 업무와 책임, 고객 데이터 보호, 투자 효과를 함께 판단할 수 있는 운영 기준입니다.",
            7: "AX 2027은 템플릿의 예시입니다. 실제 고객 목표·성과·출시 일정은 별도 확인 대상입니다.",
            16: "반복 업무 시간과 품질을 전후 비교", 18: "서비스별 성과와 고객 영향 측정",
            20: "저위험 업무부터 검증",
            21: "새 활동은 대상·책임자·데이터·비용 기준을 정한 뒤 단계적으로 확대",
            24: "민감 데이터 접근을 제한하고 작동 여부 확인",
            26: "청구 자료를 책임 부서·업무와 연결",
            55: "성과가 확인된 활동만 확대", 58: "정책·책임·절차와 관리 도구를 연결",
            59: "확산의 기준은 개수가 아니라 설명 가능한 성과와 위험입니다.",
            9: "어떤 업무에 적용할 것인가", 29: "업무 활용",
            12: "어떤 조건에서 확대할 것인가", 31: "경영 의사결정",
            38: "전환", 40: "활용에서 운영 책임으로",
        })
        _replace(slides[3], {
            5: "관측 목록은 관리의 출발점입니다. 목록에 있다는 사실만으로 전사 사용 규모, 운영 성과, 고객 공개 준비까지 확인된 것은 아닙니다.",
            7: "전사 고유 수·활성 사용자 수가 아닙니다. 아래 질문은 경영진 검토용이며 실제 발언이 아닙니다.",
            8: total_text, 9: "관측 에이전트·등록 기록",
            10: f"{platforms}개 범주" if platforms is not None else PENDING,
            11: "조회로 확인한 플랫폼 범주",
            12: f"{len(data.scored)}/{len(data.items)}개", 13: "판정 가능한 점검 항목",
            17: "민감 데이터 제한이 운영 환경에서도 작동합니까?",
            21: "청구 금액을 어느 부서와 업무가 부담합니까?",
            24: "어떤 업무가 성과를 냈고 무엇을 확대합니까?",
            26: "CIO", 58: "저위험 업무를 빠르게 승인하고 책임을 남길 수 있습니까?",
            44805: "목록·보호·비용·성과의 증거를 같은 업무 단위로 연결합니다.",
        })
        _replace(slides[4], {
            24053: "제공 인터뷰·문서는 절차의 근거, 시스템 조회는 설정·기록입니다. 서로 다른 질문에 답하므로 한 수치로 합쳐 안전성을 판단하지 않습니다.",
            24610: "제공 입력은 실제 고객 운영의 독립 검증 결과가 아닙니다.",
        })
        _replace(slides[5], {
            23790: f"{data.name} 종합 {overall} - 절차 {process}, 시스템 설정·기록 {system}. "
                   "도구의 존재와 책임 있는 운영을 따로 검증해야 합니다.",
            23930: _measured_text(data, "OT-SY-36"),
            23967: "평가 완료 기록 " + observed("BI-SY-13") + "\n합격·출시 승인과 별도",
            24008: "소유자 기록 " + observed("OE-SY-24") + "\n실제 업무 책임은 별도 확인",
        })
        _replace(slides[7], {24610: "제공 입력 기준. 문서·시스템 근거가 없으면 해당 문항의 점수를 제한합니다."})
        _replace(slides[8], {
            24053: "절차·조직·기록·도구를 나눠 보면 운영 이후의 보완 우선순위를 판단할 수 있습니다. 점수는 제공 입력과 증적 상한 기준입니다.",
            24209: "누가 결정·변경했는지 남겨야 대응과 검토가 가능합니다.",
            24218: "소유자 변경, 접근 검토, 비용 배분의 근거를 남길 담당 부서를 지정합니다.",
        })
        for page in (10, 11):
            _replace(slides[page], {
                24053: "제공된 인터뷰의 관찰·시사점·조치를 표시합니다. 진술을 전사 실측이나 현재 운영 결과로 사용하지 않습니다.",
                24610: "제공 인터뷰 입력. 인용 원문과 출처는 발표자 노트에서도 확인할 수 있습니다.",
            })
        if "Low-code" in shape(slides[10], 28).text:
            _replace(slides[10], {
                28: "제공 진술은 현업 도구의 검토 범위 차이를 시사합니다.\n보호 규칙은 실측과 별도 대조합니다.",
            })
        _replace(slides[13], {
            24053: f"{len(data.items)}개 점검 항목의 높은 점수는 확인한 조건의 충족을 뜻합니다. 위험이 사라졌다는 뜻은 아닙니다.",
            24610: "보안 점검 설정 확인과 실제 민감 정보 노출 확인은 서로 다른 결과입니다.",
        })
        _replace(slides[14], {
            24053: f"{total_text} 관측 기록은 확인된 범위의 관리 출발점입니다. 미관측 플랫폼을 포함한 전사 자산 수나 가동률은 아닙니다.",
            24610: "항목마다 대상·단위가 다릅니다. 비율을 전사 적용률로 합산하지 않습니다.",
        })
        _replace(slides[17], {
            28921: "현재 관측 대상의 생성월만 확인합니다. 전사 신규 생성 추이와 승인 목록의 일치율은 별도 확인 대상입니다.",
            29092: "관측 생성월", 29157: "승인 여부 미확인",
            30741: f"생성 날짜 확인 {len(dated)}개 / 관측 {total_text}",
            30942: "기본 정보가 있는 등록 패키지", 31081: observed("DM-SY-01"),
            31152: "승인 목록과의 일치", 31371: "미확인",
            31446: "등록과 승인 기록을 연결합니다.\n미일치가 곧 무단 생성은 아닙니다.",
            31678: "신규 등록 시\n승인 번호·책임자 기록",
            31758: "생성·등록·게시 기록만 확인했습니다. 실제 승인·고객 공개·실행 성공은 별도 확인합니다.",
        })
        _remove(slides[17], (29262, 29457, 29677, 29922, 30192, 30487))
        for value_id, label_id, row in zip(
            (29337, 29542, 29772, 30027, 30307, 30612),
            (29376, 29586, 29821, 30081, 30366, 30676),
            range(5, 11), strict=True,
        ):
            month = book["2a_월별 추이"].cell(row, 1).value
            count = sum(moment.year == month.year and moment.month == month.month for moment in dated) \
                if isinstance(month, datetime) and dated else None
            _replace(slides[17], {
                value_id: str(count) if count is not None else PENDING,
                label_id: month.strftime("%Y.%m") if isinstance(month, datetime) else PENDING,
            })
            shape(slides[17], value_id).top = Inches(3.3)
        for code, label_id, value_id, denominator_id, label in (
            ("OE-SY-24", 32434, 32796, 32889, "소유자 기록"),
            ("DS-SY-08", 32983, 33369, 33468, "접근 범위"),
            ("DP-SY-20", 33568, 33978, 34083, "원본·신원 연결"),
            ("OE-SY-27", 34189, 34623, 34734, "인증 방식"),
            ("DS-SY-09", 34846, 35188, 35304, "도구 승인·동의"),
        ):
            _replace(slides[18], {label_id: label, value_id: observed(code), denominator_id: ""})
        _replace(slides[18], {
            31839: "소유자 기록 " + observed("OE-SY-24") + " 등록 패키지. 확대할 대상부터 책임자를 지정하고 접근 범위를 검토해야 합니다.",
            32259: "충족 / 대상", 32346: "", 44574: "",
            35658: "책임자가 불명확하면 공유 제한·운영 인계가 늦어질 수 있습니다.\n소유자 기록이 없는 대상부터 확인합니다.",
            36022: "업무 책임·대체 담당자를 지정하고 공유 변경을 정기 검토합니다.",
            36146: "고아·과다 권한 규모는 미확인입니다. 소유자 기록 누락이 퇴사·방치를 뜻하지 않습니다.",
        })
        _replace(slides[19], {
            36147: "데이터 보호 규칙 " + observed("DS-SY-05") + " 환경, 보안 점검 설정 "
                   + observed("OT-SY-37") + " 구독. 대상과 의미가 다릅니다.",
            36167: "데이터 보호 규칙", 36182: observed("DS-SY-05"),
            36191: "관리 환경에 적용된 규칙", 36224: "실제 유출 발생과 별도",
            36237: "완료 평가 기록", 36266: observed("BI-SY-13"),
            36282: "평가 대상의 완료 기록", 36336: "시험 합격률 아님",
            36356: "보안 점검 설정", 36399: observed("OT-SY-37"),
            36422: "승인 구독의 설정 확인", 36497: "조치 완료·노출 없음 아님",
            3: "규모 미확인", 4: "없다고 볼 수 없음",
            36678: "공식 목록과 현업 사용 목록을 대조할 범위를 먼저 정합니다.",
            36712: "노출 유형별 건수는 미확인입니다. 표는 검토할 설정·기록이며 실제 노출 건수가 아닙니다.",
        })
        _replace(slides[20], {
            36747: "비용 배분 판단 : " + _measured_text(data, "OT-SY-36")
                   + ". 비용 책임을 정하기 전에 구독별 청구부터 대조합니다.",
            36978: "확보된 비용만 표시", 37063: "전체 범위 별도 확인",
            39858: f"관측 {len(records)}개 중 {used}개 사용 날짜 확인" if records else "사용 날짜 미확인",
            40033: "등록 패키지 날짜는 정확한 실행 시각·횟수와 별도",
            40212: f"나머지 {len(records)-used}개 미확인" if records else "관측 목록 미확인",
            40303: "미확인 대상은 미사용으로 분류하지 않음",
            40583: "구독 청구를 대사한 뒤 업무별 비용 책임자를 지정합니다.",
            40679: "청구 미확보는 비용 0이 아닙니다. 에이전트별 수익률·전사 비용 추세는 별도 근거가 필요합니다.",
        })
        _remove(slides[20], (
            36937, 37020, 36978, 37063, 37392, 37657, 37947, 38262, 38602, 38967,
            39277, 39438, 39603, 39357, 39520, 39687,
        ))
        for value_id, label_id, row in zip(
            (37293, 37548, 37828, 38133, 38463, 38818),
            (37342, 37602, 37887, 38197, 38532, 38892),
            range(5, 11), strict=True,
        ):
            shape(slides[20], value_id).top = Inches(3.3)
            month = book["2a_월별 추이"].cell(row, 7).value
            _replace(slides[20], {label_id: month.strftime("%Y.%m") if isinstance(month, datetime) else PENDING})
        _replace(slides[22], {
            24053: "절차와 설정 점수의 차이는 도구의 존재와 책임 있는 운영을 따로 검증해야 함을 보여줍니다. 같은 모집단·의미라고 전제하지 않습니다.",
            24194: "정책·절차의 존재와\n현장에서의 효과를 분리",
            24199: "계획·적용·기록을\n같은 대상에서 확인",
            24200: "확인한 대상만 확대",
        })
        _replace(slides[23], {
            3: "점검 결과를 출발점으로 삼되 사고나 투자 성과를 단정하지 않습니다. 조치의 완료 기준을 다음 투자 결정에 사용합니다.",
            7: "현안은 경영진 검토 질문이며 실제 고객 발언이 아닙니다. 효과·책임 분담은 제안입니다.",
            8: "경영 질문", 9: "확인된 사실", 43: "권고 조치", 44: "확대 판단 기준",
            46: "고객 정보 접근을 통제하는가?",
            47: "보호 규칙 " + observed("DS-SY-05") + " 환경\n접근 조건 " + observed("DS-SY-08"),
            48: "CISO : 민감 데이터 접근 기준 합의", 49: "대상 환경에 적용하고 차단 시험",
            50: "예외는 책임자·기한 기록", 51: "작동 증거 확인 뒤 고객 공개 검토",
            53: "추가 투자비의 근거는?", 54: _measured_text(data, "OT-SY-36"),
            55: "CFO : 구독별 청구 대사", 56: "시범 업무 비용 책임자 지정",
            57: "월별 비용·성과 비교", 58: "청구 범위 확인 뒤 예산 검토",
            60: "어떤 업무를 확대할까?", 61: "소유자 기록 " + observed("OE-SY-24") + " 등록 패키지",
            62: "CEO·현업 : 우선 업무 선정", 63: "책임·성공 기준 기록",
            45248: "검증 후 확대·개선·중단 결정", 45249: "성과가 확인된 업무부터 확대",
            45251: "저위험 요청을 신속히 처리할 수 있나?",
            45252: "등록 기본정보 " + observed("DM-SY-01") + "\n승인 일치는 미확인",
            45253: "CIO : 저위험 업무 신속 승인", 45254: "요청·승인·등록 대상 대조",
            45255: "지연·예외 건 보고", 45256: "처리 시간과 승인 기록 확인",
            45258: "저위험 내부 시범의 범위·중단 기준을 합의하고, 고객 공개·추가 투자는 검증 후 결정합니다.",
        })
        _replace(slides[24], {
            42357: "현재 진단 수준", 42586: "1. 증거 확보",
            42937: "2. 책임·보호 보완", 43297: "3. 검증 후 확대 판단",
            43666: "순서·주관·목표는 제안이며 이행 성과나 일정은 별도 합의합니다.",
        })
        _remove(slides[24], (42132, 42471, 42819, 43176, 42702, 43056, 43419))
        for identifier, top in ((42244, 3.9), (42357, 4.3), (42586, 4.8), (42937, 5.25), (43297, 5.7)):
            target = shape(slides[24], identifier)
            target.left, target.top, target.width = Inches(7.9), Inches(top), Inches(2.4)
            replace_text(target, target.text, size=16 if identifier == 42244 else 12)
        _replace(slides[25], {
            40776: "새 플랫폼 구매를 먼저 결정할 필요는 없습니다. 한정된 시범 범위에서 책임·보호·비용을 검증하고 필요한 투자를 판단합니다.",
            43904: "저위험 업무와 고객 공개 대상 구분\n소유자·대체 담당자·예외 기한 지정\n공개 전 검증 항목과 승인권자 합의",
            43951: "요청·승인·등록 기록 연결\n데이터 차단 시험과 평가 결과 보관\n구독 청구·업무 성과 대조",
            44057: "1단계 · 범위 제한\n보호·책임·비용 기준선 확보",
            44086: "2단계 · 검증\n출시·접근·예외 기록 검토",
            44116: "3단계 · 결정\n업무별 확대·개선·중단",
            44147: "증거를 확인한 뒤, 미충족 업무는 범위를 유지하거나 보완합니다.",
            44179: "순서·주관은 제안입니다. 예산·일정·대상 업무는 경영진 결정 후 확정합니다.",
            8: "고객 데이터 영향\n책임자 지정 가능 여부\n비용·성과 증명 가능 여부",
            9: "보호·책임·청구를 함께 확인",
        })
        _replace(slides[26], {
            3: "전사 확대보다 제한된 업무의 운영 조건을 먼저 합의합니다. 다음 보고에서 보호·책임·비용 증거로 확대 여부를 판단합니다.",
            7: "AX 2027은 예시입니다. L3는 구성·기록 목표이며 운영 효과·투자수익은 별도 검증합니다.",
            9: "종합 " + overall + f" · {len(data.scored)}개 판정",
            52: "대상·역할·중단 기준", 54: "보안·책임·청구 대사", 56: "성과·비용·위험 비교",
            59: "데이터 보호 규칙", 60: observed("DS-SY-05"),
            61: f"{data.l3_min('DS-SY-05'):.0%} 이상", 62: "현재", 63: "구성 목표",
            44160: "소유자 기록", 44161: observed("OE-SY-24"),
            44162: f"{data.l3_min('OE-SY-24'):.0%} 이상", 44164: "구성 목표",
            44165: "완료 평가 기록", 44166: observed("BI-SY-13"),
            44167: f"{data.l3_min('BI-SY-13'):.0%} 이상", 44169: "기록 목표",
            44170: "비용 배분", 44171: observed("OT-SY-36"),
            44172: "청구 대사", 44174: "검증 조건",
            44176: "시범 범위와 성공 기준을 합의하고\n전후 성과를 비교",
            44178: "차단 증거·책임자 확인 뒤\n고객 공개 확대 검토",
            44181: "비용·성과 근거로\n확대·보완·중단안 제출",
            44182: "누구의 책임으로, 어떤 증거를 보고 확대를 결정할 것인지 합의합니다.",
            44183: "대상과 책임 파악", 44184: "민감 데이터 보호",
            44185: "비용과 성과 측정", 44186: "검증된 업무 확대",
            2: "진단 기준", 4: "제안", 5: "제안", 12: "검증 후",
        })
        _remove(slides[26], (46146, 46332, 46534, 46191, 46381, 46587, 46752))
        _remove(slides[26], (46059, 46237, 46431, 46641))
        for left, current, goal, source_id, goal_id, source_label in (
            (.43, 60, 61, 62, 63, "관리 환경"),
            (1.87, 44161, 44162, 44163, 44164, "등록 패키지"),
            (3.32, 44166, 44167, 44168, 44169, "평가 대상"),
            (4.76, 44171, 44172, 44173, 44174, "청구 범위"),
        ):
            for identifier, top, height, size in (
                (current, 3.75, .35, 16), (source_id, 4.12, .25, 10),
                (goal, 4.55, .45, 12), (goal_id, 5.08, .3, 10),
            ):
                target = shape(slides[26], identifier)
                target.left, target.top = Inches(left+.1), Inches(top)
                target.width, target.height = Inches(1.16), Inches(height)
                replace_text(target, source_label if identifier == source_id else target.text, size=size)
        for identifier in (24344, 24379, 24415, 24452, 24490):
            target = shape(slides[13], identifier)
            replace_text(target, target.text, size=12)
        _replace(slides[13], {
            24452: "L4 Governed\n90%~<100%",
            24490: "L5 Optimized\n충족률 100%",
        })
        for page, identifier, bottom, size in (
            (7, 3, 4.08, 9), (9, 3, 4.28, 9), (9, 5, 6.56, 8.5),
        ):
            _fit_table(slides[page], identifier, bottom, size)
        for identifier in (32796, 33369, 33978, 34623, 35188):
            shape(slides[18], identifier).width = Inches(1.6)
        _render_evidence_charts(slides, data, book, dated, len(records), used)
    finally:
        book.close()


def business_notes(data: DeckData, page: int, manual: ManualEvidence) -> str:
    items = list(data.items.values())
    grade_rows = [item.row for item in items]
    spans = []
    for row in grade_rows:
        if spans and row == spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], row)
        else:
            spans.append((row, row))
    grade_refs = ", ".join(f"3_SE 판정!A{start}:K{end}" for start, end in spans)
    lines = [
        f"[발표 메모] Biz 연결 보고서 {page+1}/27",
        f"출처: 7_보고서 산출!J5:M11 (단계·종합), {grade_refs} (최종 등급), "
        f"2_SE 원천데이터!A5:I{4 + 2 * len(items)} (분자·분모·단위).",
        "추가 출처: 2a_월별 추이!A4:I14, 2b_세부 내역!B24 (관측 수), "
        "2b_세부 내역!I:J (생성·사용 날짜), "
        "2c_수집 매트릭스, 8b_수집이슈 Raw 데이터.",
        "절차 입력: 4_프로세스 점수!F5:M58, 5_문서 실사!A5:J66, 6_인터뷰 기록!A5:F16.",
        "저장 Excel·동일 실행 수집값만 사용합니다. 미입력 사업 목표·VOC·성과는 확인 중입니다.",
        FOOTNOTE, "", f"System Evidence {len(data.items)}개 근거",
    ]
    for code in data.items:
        fraction = data.fraction(code)
        lines.append(code + " " + data.level(code) + (" / " + fraction if fraction else ""))
    if page in (10, 11):
        offset = 0 if page == 10 else 6
        lines.extend(["", "제공 인터뷰 원문 (독립적인 현재 운영 검증 아님)"])
        for record in manual.interviews[offset:offset+6]:
            if record[2]:
                lines.append(f"- {record[1]} : {record[2]}")
            if record[4] or record[5]:
                lines.append(f"  제공 시사점: {record[4]}\n  제공 조치: {record[5]}")
    refs = sorted({ref for metric in data.metrics.values() for ref in metric.evidence_refs})
    if refs:
        lines.extend(["", "증적 참조", ", ".join(refs)])
    return "\n".join(lines)
