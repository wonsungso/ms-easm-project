from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation
from pptx.enum.dml import MSO_FILL_TYPE

from easm_agent.cli import main
from easm_agent.deck_model import Assessment, Item, read_assessment
from easm_agent.models import Collection, CostRecord, Finding, Issue
from easm_agent.report import load_result
from easm_agent.report_backdata import ReportMetric, metrics_by_key
from easm_agent.report_biz_pptx import _measured_text, _walk, workbook_metrics
from easm_agent.report_integrated import METRIC_ONLY, system_rows
from easm_agent.report_interviews import result_cell_updates
from easm_agent.report_pptx import (
    context_from_workbook,
    presentation_template_path,
    write_presentation,
)
from easm_agent.report_story import DEFAULT_CUSTOMER, PENDING_LABEL, DeckData
from scripts.import_report_template import import_template

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module", autouse=True)
def previous_business_template():
    from easm_agent import report_pptx

    path = ROOT / "tests" / "fixtures" / "business-assessment-report-template.pptx"
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(report_pptx, "presentation_template_path", lambda: path)
        monkeypatch.setitem(globals(), "presentation_template_path", lambda: path)
        yield


@pytest.fixture(scope="module")
def workbook(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("biz-report")
    with patch("easm_agent.cli.DefaultAzureCredential", side_effect=AssertionError("Azure 호출 금지")):
        assert main([
            "collect", "--fixture", str(ROOT / "tests" / "fixtures" / "three_subscriptions.json"),
            "--output-dir", str(directory),
        ]) == 0
    return next(directory.rglob("AI Agent Governance Readiness*.xlsx"))


def all_text(deck: Presentation) -> str:
    return "\n".join(
        target.text if target.has_text_frame else "\n".join(
            cell.text for row in target.table.rows for cell in row.cells
        ) if target.has_table else ""
        for slide in deck.slides for target in _walk(slide.shapes)
    )


def test_previous_27_slide_business_template_has_no_private_metadata() -> None:
    path = presentation_template_path()
    deck = Presentation(path)
    assert len(deck.slides) == 27
    assert any("비즈니스 연결" in target.text for target in deck.slides[23].shapes if target.has_text_frame)
    with ZipFile(path) as archive:
        root = etree.fromstring(archive.read("docProps/core.xml"))
        assert not root.xpath("//*[local-name()='creator' or local-name()='lastModifiedBy']/text()")
        assert not any(name.startswith("docMetadata/") for name in archive.namelist())


def test_generated_deck_keeps_template_headings_and_updates_only_data_references(workbook: Path) -> None:
    source = Presentation(presentation_template_path())
    deck = Presentation(next(workbook.parent.glob("AI Agent Governance Readiness*.pptx")))

    def heading(presentation: Presentation, page: int, shape_id: int) -> str:
        return next(shape.text for shape in _walk(presentation.slides[page - 1].shapes) if shape.shape_id == shape_id)

    for page, shape_id in (
        (1, 8), (2, 2), (2, 3), (2, 15), (3, 4), (3, 6), (7, 4), (13, 4),
        (15, 44577), (18, 28947), (19, 35778), (20, 36582), (22, 8), (27, 40874),
    ):
        assert heading(deck, page, shape_id) == heading(source, page, shape_id), (page, shape_id)
    assert heading(deck, 1, 4) == "고객사 AI Agent Governance Readiness 진단"
    assert heading(deck, 17, 28605) == "11. System Evidence 41개 항목별 판정 결과"
    assert heading(deck, 18, 29002).strip() == "I. 월별 신규 생성 Agent 추이1)"
    assert heading(deck, 20, 36524).strip() == "II. 고위험 민감 데이터 노출 유형"
    assert heading(deck, 21, 36858).strip() == "I. 월별 Agent 소비 비용1)"


def test_generated_deck_covers_all_41_codes_and_preserves_original_design_parts(workbook: Path) -> None:
    path = next(workbook.parent.glob("AI Agent Governance Readiness*.pptx"))
    deck = Presentation(path)
    assessment = read_assessment(workbook)
    assert len(deck.slides) == 27
    table = next(target.table for target in deck.slides[16].shapes if target.has_table)
    assert len(table.rows) == 22 and len(table.columns) == 6
    cells = [cell.text for row in table.rows for cell in row.cells]
    codes = [re.match(r"[A-Z]{2}-SY-\d+", text)[0] for text in cells if re.match(r"[A-Z]{2}-SY-\d+", text)]
    assert len(codes) == len(set(codes)) == 41
    assert set(codes) == {item.code for item in assessment.system_items}
    for area in ("DM", "DP"):
        assert sum(item.area == area for item in assessment.system_items) == 4
    scores = next(target.table for target in deck.slides[15].shapes if target.has_table)
    assert scores.cell(1, 1).text.endswith("/4")
    assert scores.cell(4, 1).text.endswith("/4")
    for row in table.rows:
        for offset in (0, 3):
            match = re.match(r"[A-Z]{2}-SY-\d+", row.cells[offset].text)
            if match:
                item = next(item for item in assessment.system_items if item.code == match[0])
                assert row.cells[offset + 2].text == (
                    f"L{item.score}" if item.score is not None else
                    METRIC_ONLY if item.status == METRIC_ONLY else "확인 중"
                )
    with ZipFile(presentation_template_path()) as source, ZipFile(path) as output:
        for name in source.namelist():
            if name.startswith(("ppt/theme/", "ppt/slideMasters/", "ppt/slideLayouts/", "ppt/media/")):
                assert source.read(name) == output.read(name), name
    text = all_text(deck)
    assert "System 실측 (20개 항목)" not in text
    api_text = "\n".join(
        target.text for page in (1, 5, *range(13, 21)) for target in _walk(deck.slides[page].shapes)
        if target.has_text_frame
    )
    assert not any(sample in api_text for sample in ("1,850명", "Shadow Agent 117", "고아 Agent 95", "월 31개"))
    assert "경영진 의사결정 보고서" in text
    cross = "\n".join(target.text for target in _walk(deck.slides[22].shapes) if target.has_text_frame)
    assert "고아 23%" not in cross and "비용 식별 45%" not in cross
    plan = "\n".join(
        target.text if target.has_text_frame else "\n".join(
            cell.text for row in target.table.rows for cell in row.cells
        ) if target.has_table else ""
        for page in (23, 25) for target in _walk(deck.slides[page].shapes)
    )
    assert not any(sample in plan for sample in ("실제 412개", "Shadow117개", "Shadow Agent 117개",
                                               "민감 데이터 노출 25건", "고아23%", "승인37%"))


def test_provided_manual_and_business_reference_prose_is_preserved(workbook: Path) -> None:
    deck = Presentation(next(workbook.parent.glob("AI Agent Governance Readiness*.pptx")))
    source = Presentation(presentation_template_path())
    for page in (10, 11):
        text = "\n".join(target.text for target in _walk(deck.slides[page].shapes) if target.has_text_frame)
        book = load_workbook(workbook)
        offset = 0 if page == 10 else 6
        for row in range(5+offset, 11+offset):
            quote = book["6_인터뷰 기록"].cell(row, 3).value
            if quote:
                assert quote.replace("\v", "\n") in text.replace("\v", "\n")
    executive = "\n".join(target.text for target in _walk(deck.slides[1].shapes) if target.has_text_frame)
    assert "L2.4" not in executive and "307개" not in executive and "퇴사자 소유 Agent 33개" not in executive
    text = all_text(deck)
    assert "실제 고객 목표·성과·출시 일정은 별도 확인" in text
    assert "1,850명" not in text and "20% 절감" not in text and "Agent 1,000개" not in text
    for page in (2,):
        title = next(target.text for target in source.slides[page].shapes if target.shape_id == 4)
        assert title in text


def test_default_output_is_executive_and_every_slide_has_workbook_sources(workbook: Path) -> None:
    deck = Presentation(next(workbook.parent.glob("*.pptx")))
    assessment = read_assessment(workbook)
    text = all_text(deck)
    assert f"점검 41개 중 {len([item for item in assessment.system_items if item.score is not None])}개 판정" in text
    assert "고객 공개 전 데이터 보호·책임 검증" in text
    assert "시험 합격률 아님" in text
    assert "미확인 대상은 미사용으로 분류하지 않음" in text
    assert "9개월 내 L3" not in text and "현재 운영·최적화 프로세스 모두 부재" not in text
    for slide in deck.slides:
        assert slide.has_notes_slide
        notes = slide.notes_slide.notes_text_frame.text
        assert "7_보고서 산출!J5:M11" in notes
        assert "3_SE 판정!A5:K45" in notes
        assert "2_SE 원천데이터!A5:I86" in notes
    notes = deck.slides[10].notes_slide.notes_text_frame.text
    assert "제공 인터뷰 원문" in notes
    assert "독립적인 현재 운영 검증 아님" in notes


def test_executive_charts_do_not_rank_missing_values_or_unverified_targets(workbook: Path) -> None:
    deck = Presentation(next(workbook.parent.glob("*.pptx")))

    def target(page: int, identifier: int):
        return next(s for s in _walk(deck.slides[page-1].shapes) if s.shape_id == identifier)

    assert len({target(27, identifier).top for identifier in (60, 44161, 44166, 44171)}) == 1
    assert "월별 청구 금액·통화 비교 보류" in target(21, 37293).text
    assert 39438 not in {s.shape_id for s in deck.slides[20].shapes}
    assert not {42132, 42471, 42819, 43176} & {s.shape_id for s in deck.slides[24].shapes}
    data = DeckData(read_assessment(workbook), workbook_metrics(workbook))
    assert target(19, 35188).text == (data.fraction("DS-SY-09") or PENDING_LABEL)


def test_measured_identity_ratios_have_visible_proportional_bars(workbook: Path) -> None:
    from easm_agent.report_biz_pptx import populate_executive_deck

    deck = Presentation(presentation_template_path())
    metrics = {}
    for code, numerator in (("OE-SY-24", 0), ("DS-SY-08", 1), ("DP-SY-20", 3), ("OE-SY-27", 4), ("DS-SY-09", 2)):
        for suffix, value, unit in (("", numerator / 4, "ratio"), (".numerator", numerator, "건"), (".denominator", 4, "건")):
            key = "se." + code + suffix
            metrics[key] = ReportMetric(
                key=key, label=code, value=value, unit=unit, status="observed", reason=None,
                limitation="합성 테스트 관측값",
            )
    data = DeckData(read_assessment(workbook), metrics)
    populate_executive_deck(list(deck.slides), data, workbook)
    slide = deck.slides[18]
    for code in ("OE-SY-24", "DS-SY-08", "DP-SY-20", "OE-SY-27", "DS-SY-09"):
        ratio = data.ratio(code)
        assert ratio is not None
        track = next(s for s in slide.shapes if s.name == f"easm-identity-{code}-track")
        marker = next(s for s in slide.shapes if s.name == f"easm-identity-{code}-l3")
        assert marker.left + marker.width // 2 == track.left + round(track.width * data.l3_min(code))
        if ratio > 0:
            bar = next(s for s in slide.shapes if s.name == f"easm-identity-{code}-value")
            assert bar.width == round(track.width * ratio) and bar.height == track.height
        else:
            assert not any(s.name == f"easm-identity-{code}-value" for s in slide.shapes)


def test_creation_bars_use_observed_counts_including_real_zero_months(
    workbook: Path, tmp_path: Path,
) -> None:
    from datetime import datetime

    from pptx.util import Inches

    filled, output = tmp_path / "dated.xlsx", tmp_path / "dated.pptx"
    book = load_workbook(workbook)
    details = book["2b_세부 내역"]
    for row, date in enumerate((datetime(2026, 6, 1), datetime(2026, 6, 2), datetime(2026, 11, 1)), 37):
        details.cell(row, 1, "synthetic")
        details.cell(row, 9, date)
    details["B24"] = 3
    book.save(filled)
    book.close()
    write_presentation(filled, output)
    slide = Presentation(output).slides[17]
    shapes = {s.shape_id: s for s in slide.shapes}
    assert shapes[29226].height == Inches(1.7)
    assert shapes[30426].height == Inches(.85)
    assert shapes[29226].top + shapes[29226].height == shapes[30426].top + shapes[30426].height
    assert shapes[29416].fill.type == MSO_FILL_TYPE.BACKGROUND
    assert shapes[29542].text == "0" and shapes[29337].text == "2" and shapes[30612].text == "1"


def test_unknown_creation_dates_show_a_reason_instead_of_zero_bars(workbook: Path, tmp_path: Path) -> None:
    filled, output = tmp_path / "undated.xlsx", tmp_path / "undated.pptx"
    book = load_workbook(workbook)
    for row in book["2b_세부 내역"].iter_rows(min_row=37):
        row[8].value = None
        row[9].value = None
    book.save(filled)
    book.close()
    write_presentation(filled, output)
    slide = Presentation(output).slides[17]
    shapes = {s.shape_id: s for s in slide.shapes}
    assert "생성 시각 미확인" in shapes[29337].text
    assert all(shapes[id].fill.type == MSO_FILL_TYPE.BACKGROUND
               for id in (29226, 29416, 29631, 29871, 30136, 30426))
    usage = {s.shape_id: s for s in Presentation(output).slides[20].shapes}
    assert usage[39603].fill.fore_color.rgb == usage[40122].fill.fore_color.rgb
    assert 39945 not in usage


def test_missing_cost_notice_is_visible_on_white_background(workbook: Path) -> None:
    deck = Presentation(next(workbook.parent.glob("*.pptx")))
    notice = next(s for s in deck.slides[20].shapes if s.shape_id == 37293)
    assert "월별 청구" in notice.text
    for paragraph in notice.text_frame.paragraphs:
        for run in paragraph.runs:
            rgb = run.font.color.rgb
            assert rgb is not None
            channels = [value / 255 for value in rgb]
            luminance = sum(weight * (value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4)
                            for weight, value in zip((.2126, .7152, .0722), channels, strict=True))
            assert 1.05 / (luminance + .05) >= 4.5


def test_comparable_cost_amounts_have_bars_but_missing_months_are_not_zero(workbook: Path) -> None:
    from easm_agent.report_biz_pptx import populate_executive_deck

    metrics = {
        f"cost.month.{month}.total": ReportMetric(
            key=f"cost.month.{month}.total", label="합성 월별 비용", value=value,
            unit="USD", status="observed", reason=None, limitation="합성 테스트 관측값",
        )
        for month, value in (("202606", 20), ("202611", 10))
    }
    deck = Presentation(presentation_template_path())
    populate_executive_deck(list(deck.slides), DeckData(read_assessment(workbook), metrics), workbook)
    shapes = {s.shape_id: s for s in deck.slides[20].shapes}
    assert shapes[37198].height == 2 * shapes[38673].height
    assert shapes[37198].fill.type == MSO_FILL_TYPE.SOLID
    assert shapes[37443].fill.type == MSO_FILL_TYPE.BACKGROUND
    assert shapes[37548].text == PENDING_LABEL


def test_xlsx_only_cost_chart_uses_declared_currency_and_preserves_unknown_months(
    workbook: Path, tmp_path: Path,
) -> None:
    source, output = tmp_path / "costs.xlsx", tmp_path / "costs.pptx"
    book = load_workbook(workbook)
    book["2a_월별 추이"]["G3"] = "월별 Azure AI 리소스 비용 (USD)"
    book["2a_월별 추이"]["H5"] = 10
    book["2a_월별 추이"]["H6"] = 0
    book["2a_월별 추이"]["H7"] = None
    book.save(source)
    book.close()
    write_presentation(source, output)
    slide = Presentation(output).slides[20]
    shapes = {s.shape_id: s for s in slide.shapes}
    assert shapes[37198].fill.type == MSO_FILL_TYPE.SOLID
    assert shapes[37443].fill.type == MSO_FILL_TYPE.BACKGROUND
    assert shapes[37548].text == "0" and shapes[37828].text == PENDING_LABEL
    assert "USD" in shapes[37107].text


def test_cost_kpi_uses_compact_ratio_instead_of_wrapping_currency_amounts(workbook: Path) -> None:
    from easm_agent.report_biz_pptx import populate_executive_deck

    metrics = {
        "se.OT-SY-36" + suffix: ReportMetric(
            key="se.OT-SY-36" + suffix, label="합성 비용 배분", value=value,
            unit=unit, status="observed", reason=None, limitation="합성 테스트 관측값",
        )
        for suffix, value, unit in (("", 0, "ratio"), (".numerator", 0, "USD"), (".denominator", 1, "USD"))
    }
    deck = Presentation(presentation_template_path())
    populate_executive_deck(list(deck.slides), DeckData(read_assessment(workbook), metrics), workbook)
    shapes = {s.shape_id: s for s in deck.slides[26].shapes}
    assert shapes[44171].text == "0%"
    assert shapes[44173].text == "금액 기준"
    assert shapes[44172].text == "80% 이상" and shapes[44174].text == "L3 기준"


@pytest.mark.parametrize(("customer", "expected"), [(DEFAULT_CUSTOMER, "고객사"), ("테스트 고객", "테스트 고객")])
def test_customer_placeholders_are_replaced_throughout_visible_template(
    workbook: Path, customer: str, expected: str,
) -> None:
    from easm_agent.report_biz_pptx import populate_minimal_deck

    source = Presentation(presentation_template_path())
    deck = Presentation(presentation_template_path())
    data = DeckData(read_assessment(workbook), workbook_metrics(workbook), customer=customer)
    populate_minimal_deck(list(deck.slides), data, workbook)
    assert "OOO" not in all_text(deck)
    for page, identifier in ((2, 5), (2, 13), (3, 4)):
        original = next(s for s in _walk(source.slides[page].shapes) if s.shape_id == identifier)
        actual = next(s for s in _walk(deck.slides[page].shapes) if s.shape_id == identifier)
        assert actual.text == original.text.replace("OOO", expected)
        assert (actual.left, actual.top, actual.width, actual.height) == (
            original.left, original.top, original.width, original.height,
        )


def test_xlsx_only_conversion_retains_observed_api_values_without_raw_json(workbook: Path, tmp_path: Path) -> None:
    output = tmp_path / "xlsx-only.pptx"
    metrics = workbook_metrics(workbook)
    assert any(key.startswith("se.") and metric.status == "observed" for key, metric in metrics.items())
    write_presentation(workbook, output)
    text = all_text(Presentation(output))
    assert "41개" in text and len(Presentation(output).slides) == 27
    assert "제공 Excel 입력·수집 결과 기준" in text


def test_xlsx_only_deck_uses_manual_grade_without_changing_api_measurement(workbook: Path, tmp_path: Path) -> None:
    source, output = tmp_path / "manual.xlsx", tmp_path / "manual.pptx"
    before = workbook_metrics(workbook)
    book = load_workbook(workbook)
    book["2c_수집 매트릭스"]["E8"] = "△"
    book["3_SE 판정"]["J5"] = 4
    book.save(source)
    assert workbook_metrics(source) == before
    write_presentation(source, output)
    deck = Presentation(output)
    table = next(target.table for target in deck.slides[16].shapes if target.has_table)
    assert table.cell(1, 1).text == "수동 L4"
    assert table.cell(1, 2).text == "L4"
    assert read_assessment(source).areas["DM"].system == 4
    assert "운영자 직접 확인" in all_text(deck)


def test_pending_cost_displays_billing_reason_without_inventing_a_value(workbook: Path) -> None:
    assessment = read_assessment(workbook)
    item = next(item for item in assessment.system_items if item.code == "OT-SY-36")
    item.score = None
    data = DeckData(assessment, {"se.OT-SY-36": ReportMetric(
        key="se.OT-SY-36", label="OT-SY-36", reason="not_found", limitation="비용 행 미제공",
    )})
    assert _measured_text(data, "OT-SY-36") == "N/A - 비용·청구 기록 미확보"
    assert data.ratio("OT-SY-36") is None
    data.metrics["se.OT-SY-36"].reason = "permission_denied"
    assert "권한" in _measured_text(data, "OT-SY-36")
    assert "청구 기록 미확보" not in _measured_text(data, "OT-SY-36")


def test_pending_cost_with_positive_records_describes_partial_billing_scope(workbook: Path) -> None:
    assessment = read_assessment(workbook)
    next(item for item in assessment.system_items if item.code == "OT-SY-36").score = None
    collection = Collection(
        collected_at="2026-11-29T04:57:50Z",
        subscriptions=["observed", "missing-a", "missing-b"],
        costs=[CostRecord(subscription_id="observed", resource_id="/resource", amount=1, currency="USD")],
        issues=[Issue(subscription_id=sub, collector="cost", target=sub,
                                reason="not_found", detail="비용 행 없음")
                for sub in ("missing-a", "missing-b")],
    )
    data = DeckData(assessment, {"se.OT-SY-36": ReportMetric(
        key="se.OT-SY-36", label="OT-SY-36", reason="not_found", limitation="일부 구독 비용 행 없음",
    )}, collection)
    assert _measured_text(data, "OT-SY-36") == "N/A - PARTIAL - 일부 구독 청구 미확보"
    assert data.pending_note("OT-SY-36") == "PARTIAL - 일부 구독 청구 미확보"
    assert data.score("OT-SY-36") is None and data.ratio("OT-SY-36") is None
    assert collection.costs[0].amount == 1


def test_xlsx_only_pending_cost_keeps_partial_billing_and_saved_reason(
    workbook: Path, tmp_path: Path,
) -> None:
    source = tmp_path / "partial-billing.xlsx"
    book = load_workbook(workbook)
    sheet = book["3_SE 판정"]
    row = system_rows(book)["OT-SY-36"]
    for column in (10, 21, 22):
        sheet.cell(row, column).value = None
    sheet.cell(row, 24).value = "not_found"
    raw = book["8a_수집 Raw 데이터"]
    raw.append(["subscription_id", "resource_id", "amount", "currency", "usage_date"])
    raw.append(["observed", "/resource", 1, "USD", "20261128"])
    book["8b_수집이슈 Raw 데이터"].append(
        ["missing", "cost", "missing", "not_found", "비용 행 없음"],
    )
    book.save(source)
    book.close()
    data = DeckData(read_assessment(source), workbook_metrics(source))
    assert data.metrics["se.OT-SY-36"].reason == "not_found"
    assert _measured_text(data, "OT-SY-36") == "N/A - PARTIAL - 일부 구독 청구 미확보"
    assert data.score("OT-SY-36") is None and data.ratio("OT-SY-36") is None


def test_summary_and_roadmap_use_saved_scores_and_current_control_meanings(
    workbook: Path,
) -> None:
    from easm_agent.report_biz_pptx import populate_minimal_deck

    assessment = read_assessment(workbook)
    metrics = workbook_metrics(workbook)
    for code, reason in (("BI-SY-13", "permission_denied"), ("OT-SY-36", "not_found")):
        next(item for item in assessment.system_items if item.code == code).score = None
        metrics["se." + code] = ReportMetric(key="se." + code, label=code, reason=reason, limitation="조회 미완료")
    # Deliberately unlike the old template's "systems absent" narrative.
    assessment.areas["OE"].system = 4
    assessment.areas["OT"].system = 5
    data = DeckData(assessment, metrics, customer="테스트 고객")
    deck = Presentation(presentation_template_path())
    populate_minimal_deck(list(deck.slides), data, workbook)
    summary = "\n".join(s.text for s in _walk(deck.slides[5].shapes) if s.has_text_frame)
    assert "OOO" not in summary and "테스트 고객" in summary
    assert "모두 부재" not in summary
    assert "API" in summary and "운영 효과" in summary
    matrix = next(s.table for s in deck.slides[16].shapes if s.has_table)
    for row in matrix.rows:
        for offset in (0, 3):
            if row.cells[offset].text.startswith(("BI-SY-13", "OT-SY-36")):
                assert row.cells[offset+2].text == "확인 중"
    footer = next(s.text for s in deck.slides[16].shapes if s.shape_id == 28896)
    assert "BI-SY-13" in footer and "권한" in footer and "OT-SY-36" in footer and "청구" in footer
    plan = next(s.table for s in deck.slides[24].shapes if s.has_table)
    rows = [row for row in plan.rows if row.cells[2].text in data.items]
    assert rows
    for row in rows:
        item = data.items[row.cells[2].text]
        assert item.title in row.cells[1].text
        action = row.cells[4].text
        if item.score is None:
            assert action == "증적 확인 후 판정"
        else:
            assert "구성·기록 보완" in action
            assert f"{data.l3_min(item.code):.0%}" in action
    plan_text = "\n".join(cell.text for row in plan.rows for cell in row.cells)
    assert not any(code in plan_text for code in (
        "DP-SY-10", "DP-SY-12", "OE-SY-13", "OE-SY-15", "OT-SY-17", "OT-SY-19", "OT-SY-20",
    ))


def test_roadmap_phase_rows_are_unmerged_without_changing_table_geometry(workbook: Path) -> None:
    from pptx.util import Inches

    from easm_agent.report_biz_pptx import populate_minimal_deck

    assessment = read_assessment(workbook)
    for item in assessment.system_items:
        item.score = None if item.code == "OT-SY-36" else 2 if item.code in ("DS-SY-05", "BI-SY-13") else 5
    deck = Presentation(presentation_template_path())
    target = next(s for s in deck.slides[24].shapes if s.has_table)
    original_geometry = (target.left, target.top, target.width)
    original_widths = [column.width for column in target.table.columns]
    expected_height = (Inches(6.42) - target.top) // len(target.table.rows)
    assert target.table.cell(1, 0).is_merge_origin and target.table.cell(1, 0).span_height == 3
    populate_minimal_deck(list(deck.slides), DeckData(assessment, workbook_metrics(workbook)), workbook)
    assert (target.left, target.top, target.width) == original_geometry
    assert [column.width for column in target.table.columns] == original_widths
    assert all(row.height == expected_height for row in target.table.rows)
    for row in target.table.rows:
        cell = row.cells[0]
        assert not cell.is_merge_origin and not cell.is_spanned
        assert cell.span_height == cell.span_width == 1
    assert target.table.cell(1, 0).text == "Phase 1"
    for index, code in ((2, "BI-SY-13"), (3, "DS-SY-05")):
        assert target.table.cell(index, 2).text == code
        assert target.table.cell(index, 0).text == "Phase 2"
    payload = BytesIO()
    deck.save(payload)
    with ZipFile(payload) as archive:
        slide = etree.fromstring(archive.read("ppt/slides/slide25.xml"))
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    paragraphs = slide.xpath("//a:tbl/a:tr/a:tc[1]/a:txBody/a:p", namespaces=ns)
    assert paragraphs
    for paragraph in paragraphs:
        tags = [etree.QName(child).localname for child in paragraph]
        assert "pPr" not in tags or tags[0] == "pPr"
        assert "endParaRPr" not in tags or tags[-1] == "endParaRPr"
        assert tags == sorted(tags, key={"pPr": 0, "r": 1, "br": 1, "fld": 1, "endParaRPr": 2}.__getitem__)


def test_entered_interview_values_and_actual_quotes_are_reflected_without_excel_cache(
    workbook: Path, tmp_path: Path,
) -> None:
    filled = tmp_path / "filled.xlsx"
    filled.write_bytes(result_cell_updates(workbook, {
        "F5": 5, "G5": "Y", "H5": "N", "I5": "N", "M5": "사용자 입력 근거",
    }, sheet_name="4_프로세스 점수"))
    filled.write_bytes(result_cell_updates(filled, {
        "B5": "입력된 직무", "C5": "실제 입력 인용", "E5": "입력된 시사점", "F5": "입력된 조치",
    }, sheet_name="6_인터뷰 기록"))
    output = tmp_path / "filled.pptx"
    write_presentation(filled, output)
    text = all_text(Presentation(output))
    assert all(value in text for value in ("입력된 직무", "실제 입력 인용", "입력된 시사점", "입력된 조치"))
    assert read_assessment(filled).interview_items[0].score == 3
    assert sum(item.score is not None for item in read_assessment(filled).interview_items) == 54
    assert load_workbook(filled)["4_프로세스 점수"]["F5"].value == 5


def test_tables_and_crosscheck_numbers_stay_in_their_display_regions(workbook: Path) -> None:
    deck = Presentation(next(workbook.parent.glob("AI Agent Governance Readiness*.pptx")))
    for page in (15, 16, 17, 18, 19, 20, 24):
        for target in deck.slides[page].shapes:
            if target.has_table:
                assert target.top + sum(row.height for row in target.table.rows) <= 6.7 * 914400
    table = next(target for target in deck.slides[25].shapes if target.has_table)
    assert table.top + sum(row.height for row in table.table.rows) < 3.5 * 914400
    slide = deck.slides[22]
    for identifier in (18, 26, 33, 40, 47, 54):
        target = next(target for target in slide.shapes if target.shape_id == identifier)
        assert 1.5 * 914400 <= target.left <= 6.3 * 914400
    for identifiers in ((16, 17, 18, 19), (24, 25, 26, 27), (31, 32, 33, 34),
                        (38, 39, 40, 41), (45, 46, 47, 48), (52, 53, 54, 55)):
        if not any(target.shape_id == identifiers[0] for target in slide.shapes):
            assert not any(target.shape_id == identifiers[1] for target in slide.shapes)
            continue
        first, second, first_label, second_label = [
            next(target for target in slide.shapes if target.shape_id == identifier)
            for identifier in identifiers
        ]
        for point, label in ((first, first_label), (second, second_label)):
            gap = min(
                abs(point.left - label.left - label.width),
                abs(label.left - point.left - point.width),
            )
            assert gap < .08 * 914400
            assert label.left + label.width < point.left or label.left > point.left + point.width
        if abs(first.left + first.width//2 - second.left - second.width//2) < first.width//2:
            assert second.width < first.width and second.height < first.height
    for page, footer_id in ((17, 31758), (20, 40679)):
        slide = deck.slides[page]
        footer = next(target for target in slide.shapes if target.shape_id == footer_id)
        table = next(target for target in slide.shapes if target.has_table)
        assert table.top + sum(row.height for row in table.table.rows) + .08 * 914400 < footer.top
    assert {42586, 42937, 43297} <= {target.shape_id for target in deck.slides[24].shapes}
    headline = next(target.text for target in deck.slides[15].shapes if target.shape_id == 24652)
    assert "일치" not in headline
    assert any("20개 문항" in target.text for target in _walk(deck.slides[7].shapes) if target.has_text_frame)


def test_equal_phase_scores_keep_both_markers_visible_and_labels_outside(
    workbook: Path, tmp_path: Path,
) -> None:
    from easm_agent.report_values import REPORT, build_report_values

    def measured(book):
        values = build_report_values(book)
        for row in (5, 6):
            values.cells[REPORT, f"J{row}"] = 3.3
            values.cells[REPORT, f"K{row}"] = 3.3
        values.cells[REPORT, "J6"] = 3.2
        values.cells[REPORT, "K6"] = 5.0
        return values

    output = tmp_path / "equal-phase-scores.pptx"
    with patch("easm_agent.report_values.build_report_values", side_effect=measured):
        write_presentation(workbook, output)
    slide = Presentation(output).slides[22]
    for identifiers in ((16, 17, 18, 19), (24, 25, 26, 27)):
        first, second, first_label, second_label = [
            next(target for target in slide.shapes if target.shape_id == identifier)
            for identifier in identifiers
        ]
        if identifiers[0] == 16:
            assert first.left + first.width//2 == second.left + second.width//2
            assert second.width < first.width and second.height < first.height
            assert first_label.left + first_label.width < first.left
            assert second_label.left > first.left + first.width
        else:
            assert first_label.left > first.left + first.width
            assert second_label.left + second_label.width < second.left
        for label in (first_label, second_label):
            assert label.text_frame.word_wrap is False
            assert label.text_frame.margin_left == label.text_frame.margin_right == 0


def test_orphan_table_reuses_measured_overprivileged_role_breakdown_not_pending(workbook: Path) -> None:
    book = load_workbook(next(workbook.parent.glob("AI Agent Governance Readiness*.xlsx")))
    detail = book["2b_세부 내역"]
    labels = [detail.cell(row, 1).value for row in range(12, 16)]
    counts = [detail.cell(row, 2).value for row in range(12, 16)]
    deck = Presentation(next(workbook.parent.glob("AI Agent Governance Readiness*.pptx")))
    table = next(target for target in deck.slides[18].shapes if target.shape_id == 46).table
    rows = list(table.rows)
    if all(isinstance(count, (int, float)) for count in counts[:3]):
        for offset, label in zip(range(1, 5), labels, strict=True):
            assert rows[offset].cells[2].text == str(label)
        assert rows[4].cells[3].text == f"{sum(counts[:3]):g}"
    # "소유자 퇴사" needs separate HR data this system never collects - stays pending regardless.
    assert rows[2].cells[1].text == PENDING_LABEL


def test_import_and_package_deck_round_trip_use_new_template(workbook: Path, tmp_path: Path) -> None:
    imported = tmp_path / "template.pptx"
    import_template(presentation_template_path(), imported)
    with ZipFile(imported) as output, ZipFile(presentation_template_path()) as source:
        for name in source.namelist():
            if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                assert output.read(name) == source.read(name)
    data = load_result(workbook.parent)
    context = context_from_workbook(
        workbook, metrics=metrics_by_key(
            Collection.model_validate(data["collection"]),
            [Finding.model_validate(row) for row in data["findings"]], data["mode"],
        ),
    )
    expected_time = Collection.model_validate(data["collection"]).collected_at
    assert context_from_workbook(workbook, collection=Collection.model_validate(data["collection"])).collected_at == expected_time
    assert context_from_workbook(workbook).collected_at == expected_time
    output = tmp_path / "roundtrip.pptx"
    write_presentation(workbook, output, context)
    assert len(Presentation(output).slides) == 27


@pytest.mark.parametrize(("numerator", "denominator", "score", "expected"), [
    (.4, .4006, 4, "99.85%"), (.0000001, 1, 2, "<0.01%"), (.99999, 1, 4, ">99.99%·<100%"),
])
def test_cost_display_explains_equal_rounded_amounts_without_rounding_to_full_compliance(
    numerator: float, denominator: float, score: int, expected: str,
) -> None:
    code = "OT-SY-36"
    values = [
        ("se." + code, numerator / denominator, "ratio"),
        (f"se.{code}.numerator", numerator, "USD"),
        (f"se.{code}.denominator", denominator, "USD"),
    ]
    cost_item = Item(
        code=code, area="OT", kind="SY", row=5, text=code, levels=[""] * 5,
        evidence="", score=score, status="API 측정", detail="", memo="",
    )
    data = DeckData(Assessment([cost_item], {}, None, "판정 보류", "", []), {
        key: ReportMetric(key=key, label=code, value=value, unit=unit,
                          status="observed", reason=None, limitation="통화 표시 정밀도 테스트")
        for key, value, unit in values
    })
    assert expected in _measured_text(data, code)


def test_unscored_cost_does_not_display_preserved_api_ratio_as_a_final_measurement() -> None:
    code = "OT-SY-36"
    data = DeckData(Assessment([], {}, None, "판정 보류", "", []), {
        key: ReportMetric(key=key, label=code, value=value, unit=unit,
                          status="observed", reason=None, limitation="원천 보존·최종 미판정")
        for key, value, unit in (
            ("se." + code, .9, "ratio"),
            (f"se.{code}.numerator", 9, "USD"), (f"se.{code}.denominator", 10, "USD"),
        )
    })
    text = _measured_text(data, code)
    assert text == "N/A - 조회 범위 확인"
    assert "90%" not in text and "9/10" not in text
