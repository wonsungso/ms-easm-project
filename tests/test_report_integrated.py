from __future__ import annotations

import json
import re
from copy import copy
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries

from easm_agent.azure import AccessError
from easm_agent.cli import main
from easm_agent.deck_model import read_assessment
from easm_agent.models import (
    Agent365Package,
    AgentEvidence,
    AssessmentMeasurement,
    Collection,
    CopilotAgentEvidence,
    FieldStatus,
    Finding,
    Settings,
    TargetAssessment,
    load_criteria,
)
from easm_agent.provenance import assessment_provenance
from easm_agent.report import load_result
from easm_agent.report_excel import refresh_interview_summary, write_workbook
from easm_agent.report_integrated import (
    EXTRACTED_FORMAT,
    GRADES,
    GUIDE,
    INTEGRATED_SHEETS,
    MATRIX,
    METRIC_ONLY,
    PROCESS,
    RAW,
    RAW_GUIDE,
    copy_manual_inputs,
    prepare_assessment_template,
    raw_row_for_grade,
    system_rows,
)
from easm_agent.report_interviews import result_cell_updates, write_interview_responses
from easm_agent.report_layout import PLATFORM_COLUMNS, PLATFORM_SHEET, load_report_layout
from easm_agent.report_template import assessment_template_path
from easm_agent.report_values import build_report_values

NOW = datetime(2026, 11, 23, tzinfo=UTC)
ROOT = Path(__file__).parents[1]


def test_output_uses_reference_dimensions_and_preserves_hidden_metadata(tmp_path: Path):
    path = tmp_path / "layout.xlsx"
    write_workbook(collection(), [], path)
    book = load_workbook(path)
    layout = load_report_layout()
    inverse = {new: old for old, new in PLATFORM_COLUMNS.items()}
    for sheet in book:
        if sheet.title in ("8_수집결과 근거", "8a_수집 Raw 데이터"):
            assert sheet.freeze_panes == "C4"
            assert sheet.column_dimensions["B"].width == 30
            assert sheet.row_dimensions[3].height == 30
            continue
        reference = layout[sheet.title]
        assert sheet.sheet_format.defaultRowHeight == reference["default_row_height"]
        for column in range(1, sheet.max_column + 1):
            old = inverse.get(column, column) if sheet.title == PLATFORM_SHEET else column
            expected = reference["columns"].get(get_column_letter(old), {"width": 13})["width"]
            assert sheet.column_dimensions[get_column_letter(column)].width == expected
        last_row = max(sheet.max_row, max(map(int, reference["row_heights"]), default=1))
        for row in range(1, last_row + 1):
            expected = reference["row_heights"].get(str(row), reference["default_row_height"])
            actual = sheet.row_dimensions[row].height
            assert actual == expected, (sheet.title, row)
        if sheet.title in INTEGRATED_SHEETS:
            assert sheet["A2"].font.name == "Microsoft GothicNeo" and sheet["A2"].font.sz == 9
    assert book[RAW].column_dimensions["Q"].hidden
    assert book[GRADES].column_dimensions["U"].hidden
    assert not book["8b_수집이슈 Raw 데이터"].merged_cells.ranges


def collection() -> Collection:
    data = Collection(collected_at=NOW)
    saved_criteria = load_criteria(Settings(criteria_file=ROOT / "tests" / "fixtures" / "resource-criteria.yaml"))
    data.assessment_provenance = assessment_provenance(saved_criteria, {}, "evaluation")
    return data


def test_default_template_preserves_manual_structure_without_publishing_live_results() -> None:
    book = load_workbook(assessment_template_path())
    assert tuple(book.sheetnames) == INTEGRATED_SHEETS
    criteria = load_criteria()["items"]
    expected = list(criteria)
    grades = system_rows(book)
    assert list(grades) == expected
    assert [book[RAW].cell(row, 1).value for row in range(5, 46)] == expected
    assert all(book[RAW].cell(row, column).value is None for row in range(5, 46) for column in (6, 7))
    assert all(book[GRADES].cell(row, 21).value is None for row in grades.values())
    assert len([
        row for row in book[PROCESS] if re.fullmatch(r"[A-Z]{2}-(?:PR|PE|DA|TE)-\d+", str(row[2].value))
    ]) == 54
    for name, first, last, columns in (
        (PROCESS, 5, 58, "EFGHIM"),
        ("5_문서 실사", 5, 66, "DEFGJ"),
        ("6_인터뷰 기록", 5, 16, "ABCDEF"),
    ):
        assert all(book[name][f"{column}{row}"].value is None
                   for row in range(first, last + 1) for column in columns)
    overview = book["1_진단 개요"]
    assert all(overview[address].value is None for address in ("B5", "B7", "B10", "B17"))
    assert all(overview[f"{column}{row}"].value is None for row in range(23, 31) for column in "BC")
    assert all(
        book[name]["A1"].font.name == "Microsoft GothicNeo"
        and book[name]["A1"].font.sz == 14 for name in INTEGRATED_SHEETS
    )
    text = "\n".join(str(cell.value) for sheet in book for row in sheet for cell in row)
    assert not re.search(r"[A-Z]:[\\/]|/subscriptions/|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", text)
    cached = load_workbook(assessment_template_path(), data_only=True)
    assert all(cached[PROCESS][f"K{row}"].value in (None, "") for row in range(5, 59))
    assert cached[GRADES]["C56"].value == cached[GRADES]["C74"].value == 41
    assert cached[GRADES]["G56"].value == cached[GRADES]["G65"].value == 41
    assert cached[GRADES]["H56"].value == cached[GRADES]["H65"].value == 0
    assert not [(sheet.title, cell.coordinate) for sheet in cached for row in sheet for cell in row
                if cell.data_type == "e"]


def test_current_workbook_preserves_reference_metrics_and_graded_totals(tmp_path: Path) -> None:
    criteria = load_criteria()
    for code in ("OE-SY-32", "OT-SY-39", "OT-SY-41", "DP-SY-22", "DS-SY-11", "OE-SY-33", "DP-SY-23", "OE-SY-34"):
        criteria["items"][code] = {
            **criteria["report_items"][code], "scope": "partial", "classification": "metric_only",
        }
    data = Collection(
        collected_at=NOW,
        facts={"copilot_inventory_complete": True},
        copilot_agents=[CopilotAgentEvidence(
            agent_id="fixture-agent", environment_id="fixture-environment", platform="copilot_studio", owner_present=False,
        )],
    )
    data.assessment_provenance = assessment_provenance(criteria, {}, "evaluation")
    findings = [
        Finding(se_code="DM-SY-03", scope="partial", level="L3", metric_value=0.8,
                rationale="검토 완료", measurement=AssessmentMeasurement(numerator=4, denominator=5, complete=True)),
        Finding(se_code="OE-SY-33", scope="partial", level="N/A", classification="metric_only",
                rationale="참고 지표"),
    ]
    path = tmp_path / "report-41.xlsx"
    write_workbook(data, findings, path)
    from easm_agent.report_system_layout import open_system_workbook

    book = load_workbook(path)
    cached = load_workbook(path, data_only=True)
    grades = system_rows(book)
    assert list(grades) == list(criteria["items"])
    assert list(grades.values()) == list(range(5, 46))
    assert [cached[MATRIX].cell(row + 3, 1).value for row in grades.values()] == list(grades)
    scope = cached["7a_보고서 산출(범위·신뢰도)"]
    assert cached[MATRIX]["B7"].value == cached[GRADES]["D4"].value == cached[RAW]["D4"].value == "수집 항목"
    assert cached[MATRIX]["D7"].value == "측정 대상"
    assert cached["8_수집결과 근거"]["D3"].value == "수집 항목"
    assert cached[RAW].max_row == 45
    assert all(
        book[RAW].cell(row, column).border.bottom.style == "thin"
        for row in range(5, 46) for column in range(1, 13)
    )
    assert [cached[RAW][f"{column}4"].value for column in "EFGH"] == ["분자/분모 정의", "분자 값", "분모 값", "단위"]
    for index, (code, row) in enumerate(grades.items()):
        raw_row = row
        assert cached[RAW].cell(raw_row, 1).value == code
        name = cached[RAW].cell(raw_row, 4).value
        assert name == cached[MATRIX].cell(row + 3, 2).value == cached[GRADES].cell(row, 4).value
        assert (scope.cell(57 + index, 2).value, scope.cell(57 + index, 3).value) == (code, name)
        if cached[GRADES].cell(row, 26).value != "metric_only":
            numerator, denominator = cached[RAW].cell(raw_row, 5).value.splitlines()
            assert numerator.startswith("분자: ")
            assert denominator == f"분모: {cached[MATRIX].cell(row + 3, 4).value}"
            assert cached[RAW].cell(raw_row, 12).value not in (None, name, "수집 전")
    access = cached[RAW].cell(grades["DS-SY-08"], 9).value.splitlines()
    assert len(access) == 5
    assert access[0].startswith("Copilot Studio:") and "Authentication" in access[0]
    assert access[1].startswith("Agent Builder:") and "인벤토리 API" in access[1]
    assert "Networking" in access[2]
    assert all("Agent 365 Graph → 허용 대상·차단 여부" in line for line in access[3:])
    assert "Agent 365" not in cached[RAW].cell(grades["OT-SY-36"], 9).value
    for name, first, last in ((RAW, 5, 45), (MATRIX, 8, 48), (GRADES, 5, 45), ("2a_월별 추이", 5, 10)):
        assert len({book[name].row_dimensions[row].height for row in range(first, last + 1)}) == 1
    for row, style in ((5, "thin"), (8, "medium"), (9, "thin"), (15, "medium")):
        assert book[GRADES].cell(row, 2).border.bottom.style == style
        assert book[MATRIX].cell(row + 3, 2).border.bottom.style == style
    assert not any(cached[MATRIX].cell(row, 1).value == "코드" for row in range(8, 80))
    grade, metric = grades["DM-SY-03"], grades["OE-SY-33"]
    assert [cached[RAW][cell].value for cell in (f"F{grade}", f"G{grade}", f"F{metric}", f"G{metric}")] == [4, 5, 0, 1]
    assert cached[MATRIX][f"M{grade + 3}"].value == 5
    assert cached[MATRIX][f"N{grade + 3}"].value == 4
    assert f"'{RAW}'!G{grade}" in book[MATRIX][f"M{grade + 3}"].value
    assert f"'{RAW}'!F{grade}" in book[MATRIX][f"N{grade + 3}"].value
    assert cached[GRADES][f"K{grade}"].value == 3
    assert cached[GRADES][f"K{metric}"].value == METRIC_ONLY
    assert cached[GRADES][f"H{metric}"].value == "0.00%"
    assert cached[MATRIX]["D54"].value == 41 and cached[MATRIX]["D62"].value == 32
    assert cached[GRADES]["I50"].value == "1/4" and cached[GRADES]["I53"].value == "0/4"
    assert [cached[GRADES][f"{col}61"].value for col in "CDGHI"] == [5, 3, 6, 1, "1/6"]
    for row in (56, 65):
        assert [cached[GRADES][f"{col}{row}"].value for col in "CDGH"] == [33, 3, 41, 8]
    assert "$K$5:$K$45" in book[GRADES]["D50"].value
    assert "$C$5:$C$45" in book[GRADES]["C60"].value
    assert book["7_보고서 산출"]["C137"].value.startswith("OT-SY-41 ")
    assert cached["7a_보고서 산출(범위·신뢰도)"]["B97"].value == "OT-SY-41"
    canonical, layout = open_system_workbook(path)
    assert layout == "adjacent"
    table = build_report_values(canonical).export(layout=layout)["system_table"]
    assert len(table) == 41
    assert (table[20]["row"], table[20]["column"]) == (21, 0)
    assert (table[21]["row"], table[21]["column"]) == (1, 3)
    assert table[-1]["excel_refs"][0] == f"{GRADES}!A{grades['OT-SY-41']}"
    assert table[-1]["measurement_refs"][-1] == f"{RAW}!G45"


def test_manual_inputs_match_codes_across_legacy_and_current_templates(tmp_path: Path) -> None:
    criteria = load_criteria()
    criteria["items"]["OE-SY-33"] = {
        **criteria["report_items"]["OE-SY-33"], "scope": "partial", "classification": "metric_only",
    }
    from easm_agent.report_system_layout import canonical_workbook

    source = canonical_workbook(assessment_template_path())
    target = canonical_workbook(assessment_template_path())
    prepare_assessment_template(source, criteria)
    prepare_assessment_template(target, criteria)
    rows = system_rows(source)
    manual = rows["DM-SY-03"]
    metric = rows["OE-SY-33"]
    source[GRADES]["A5"], source[GRADES]["A6"] = source[GRADES]["A6"].value, source[GRADES]["A5"].value
    source[MATRIX]["A8"], source[MATRIX]["A9"] = "DM-SY-01", "DS-SY-05"
    for row, matrix_row, score in ((6, 8, 2), (manual, manual + 3, 5), (metric, metric + 3, 4)):
        source[GRADES][f"J{row}"] = score
        source[MATRIX][f"E{matrix_row}"] = "△"
    path = tmp_path / "manual-41.xlsx"
    source.save(path)
    copy_manual_inputs(target, path)
    assert target[GRADES]["J5"].value == 2 and target[MATRIX]["E8"].value == "△"
    assert target[GRADES][f"J{manual}"].value == 5
    assert target[GRADES][f"J{metric}"].value is None
    assert target[MATRIX][f"E{metric+3}"].value != "△"
    legacy = collection().assessment_provenance.criteria_snapshot
    prepare_assessment_template(source, legacy)
    source[MATRIX]["A8"], source[MATRIX]["A9"] = "DM-SY-01", "DS-SY-05"
    source.save(path)
    current = canonical_workbook(assessment_template_path())
    prepare_assessment_template(current, criteria)
    copy_manual_inputs(current, path)
    assert current[GRADES]["J5"].value == 2 and current[MATRIX]["E8"].value == "△"
    assert current[GRADES][f"J{manual}"].value is None
    prepare_assessment_template(target, legacy)
    copy_manual_inputs(target, path)
    assert len(system_rows(target)) == 26
    assert target[RAW].max_row == 56 and target[MATRIX].max_row == 50


def test_same_column_colors_are_uniform_without_changing_values_or_status_styles(tmp_path: Path) -> None:
    path = tmp_path / "report.xlsx"
    write_workbook(collection(), [], path)
    book = load_workbook(path)
    for name, ranges in {
        "1_진단 개요": ("B5:B19", "B23:D30"),
        "1a_플랫폼 기준": ("F5:G11",),
    }.items():
        for region in ranges:
            for column in zip(*book[name][region], strict=True):
                for cell in column:
                    assert cell.font.color == column[0].font.color
                    assert cell.fill == copy(column[0].fill)
    assert book["1_진단 개요"]["B13"].data_type == "f"
    assert book["1_진단 개요"]["B14"].data_type == "f"
    assert book["1a_플랫폼 기준"]["F8"].value is None
    assert book["1_진단 개요"]["B4"].fill.fgColor.rgb == "FFD9D9D9"
    assert book["1a_플랫폼 기준"]["F14"].fill.fgColor.rgb == "FFDDEBF7"
    assert book[MATRIX].conditional_formatting
    for sheet in book.worksheets[14:]:
        for table in sheet.tables.values():
            rows = list(sheet[table.ref])[1:]
            for column in zip(*rows, strict=True):
                if any(cell.hyperlink for cell in column):
                    continue
                for cell in column:
                    assert cell.font.color == column[0].font.color
                    assert cell.fill == copy(column[0].fill)
                    assert cell.fill.patternType is None or cell.fill.fgColor.rgb[-6:] == "FFFFFF"


def test_resource_views_link_agent_settings_to_exact_raw_records(tmp_path: Path) -> None:
    data = collection()
    data.agent365_packages = [
        Agent365Package(
            package_id=identifier, display_name="같은 이름", platform="AmazonBedrock",
            owner_count=0, is_blocked=False,
            connected_metadata={"model_identifier": model, "region": region},
            detail_evidence_refs=["evidence:" + identifier],
            field_status={"last_used_at": FieldStatus(reason="feature_unavailable", detail="사용 기록 미제공")},
        )
        for identifier, model, region in (("tokyo", "nova", "ap-northeast-1"), ("seoul", "other", "ap-northeast-2"))
    ]
    findings = [Finding(
        se_code="DS-SY-07", scope="partial", level="N/A", reason="not_found",
        rationale="일부 대상 미확인", measurement=AssessmentMeasurement(
            complete=False, reason="미확인 대상 포함", targets=[
                TargetAssessment(
                    subject=identifier, status=status,
                    observed={"platform": "AmazonBedrock", "source": "agent365_catalog",
                              "source_model_identifier": model, "enabled": False, "owner_count": 0,
                              "api_key": "do-not-export-this-key"},
                    evidence_refs=["evidence:" + identifier],
                ) for identifier, model, status in (
                    ("tokyo", "nova", "compliant"), ("seoul", None, "unknown"),
                )
            ],
        ),
    )]
    original = [finding.model_dump(mode="json") for finding in findings]
    path = tmp_path / "resources.xlsx"
    write_workbook(data, findings, path)
    book = load_workbook(path)
    details, raw = book["8_수집결과 근거"], book["8a_수집 Raw 데이터"]
    assert details["A3"].value == raw["A3"].value == "플랫폼"
    targets = {details.cell(row, 12).value: row for row in (4, 5)}
    for identifier, row in targets.items():
        assert details.cell(row, 2).value == "같은 이름"
        assert details.cell(row, 4).value == data.assessment_provenance.criteria_snapshot["items"]["DS-SY-07"]["title"]
        assert details.cell(row, 8).value == "N/A"
        assert "종합 판정 보류" in details.cell(row, 7).value
        assert "활성화 여부: false" in details.cell(row, 6).value
        assert "소유자 수: 0" in details.cell(row, 6).value
        assert "수집 원천:" not in details.cell(row, 6).value
        location = details.cell(row, 11).hyperlink.location
        assert details.cell(row, 2).hyperlink.location == location
        first_column, raw_row, last_column, raw_last = range_boundaries(location.split("!")[1])
        assert first_column == 1 and last_column == 11 and raw_last > raw_row
        assert raw.cell(raw_row, 11).value == identifier
        assert raw.cell(raw_row, 2).value == "같은 이름"
        assert raw.cell(raw_row, 5).value == "package_id"
        assert all(raw.cell(index, 11).value == identifier for index in range(raw_row, raw_last + 1))
        assert raw.cell(raw_last + 1, 11).value != identifier
        original_location = raw.cell(raw_row, 10).hyperlink.location
        source_row = int(original_location.split("!A")[1])
        assert raw.cell(source_row, 1).value == identifier
    header = next(table for table in raw.tables.values() if table.ref.startswith("A3:"))
    last = int(re.search(r"\d+$", header.ref)[0])
    fields = {(raw.cell(row, 11).value, raw.cell(row, 5).value): row for row in range(4, last + 1)}
    assert raw.cell(fields[("tokyo", "connected_metadata.model_identifier")], 6).value == "nova"
    assert raw.cell(fields[("seoul", "connected_metadata.region")], 6).value == "ap-northeast-2"
    missing = fields[("tokyo", "last_used_at")]
    assert raw.cell(missing, 6).value is None and raw.cell(missing, 7).value == "미확인"
    assert "feature_unavailable" in raw.cell(missing, 8).value
    assert raw.cell(fields[("tokyo", "owner_count")], 6).value == 0
    assert raw.cell(fields[("tokyo", "is_blocked")], 6).value is False
    assert [finding.model_dump(mode="json") for finding in findings] == original
    assert not any("do-not-export-this-key" in str(cell.value) for row in details for cell in row)
    grade_link = book[GRADES].cell(8, 12).hyperlink
    assert grade_link.location == f"'{details.title}'!A4"


def test_resource_view_does_not_guess_ambiguous_names_or_evaluate_cell_text(tmp_path: Path) -> None:
    from easm_agent.report_resource_views import target_identity

    data = collection()
    data.agents = [AgentEvidence(
        collected_at=NOW, agent_id="shared-id", agent_name=name, platform="foundry",
        subscription_id=subscription, resource_id=f"/subscriptions/{subscription}/projects/shared",
        detection_confidence="manual",
    ) for subscription, name in (("one", "first"), ("two", "second"))]
    data.agents[0].tags["api_key"] = "do-not-export-nested-tag"
    assert target_identity(data, TargetAssessment(subject="shared-id")).name == "shared-id"
    target = TargetAssessment(
        subject="shared-id", observed={"subscription_id": "two", "platform": "foundry"},
    )
    assert target_identity(data, target).name == "second"
    data.agent365_packages = [Agent365Package(
        package_id="package", display_name="=1+2", platform="SnowflakeAI",
        connected_metadata={"model_identifier": "=2+3"},
    )]
    path = tmp_path / "safe.xlsx"
    write_workbook(data, [Finding(
        se_code="DS-SY-07", scope="partial", level="N/A", rationale="대상 확인",
        measurement=AssessmentMeasurement(complete=False, targets=[TargetAssessment(
            subject="package#endpoint-1", observed={"source": "agent365_catalog", "platform": "SnowflakeAI"},
        )]),
    )], path)
    book = load_workbook(path)
    assert book["8_수집결과 근거"]["B4"].value == "=1+2"
    assert book["8_수집결과 근거"]["B4"].data_type == "s"
    assert any(cell.value == "=2+3" and cell.data_type == "s"
               for row in book["8a_수집 Raw 데이터"] for cell in row)
    assert not any("do-not-export-nested-tag" in str(cell.value)
                   for row in book["8a_수집 Raw 데이터"] for cell in row)


def test_observed_zero_and_unavailable_have_distinct_inputs_scores_and_audit(tmp_path: Path) -> None:
    data = collection()
    findings = [
        Finding(se_code="DM-SY-01", scope="partial", level="L1", metric_value=0,
                rationale="확인된 부재", measurement=AssessmentMeasurement(
                    numerator=0, denominator=2, complete=True,
                )),
        Finding(se_code="DS-SY-05", scope="partial", level="N/A", reason="permission_denied",
                rationale="관리자 증적 접근 권한 부족",
                measurement=AssessmentMeasurement(complete=False, reason="권한 부족")),
    ]
    path = tmp_path / "report.xlsx"
    write_workbook(data, findings, path)
    with ZipFile(path) as archive:
        comments = [ElementTree.fromstring(archive.read(name)) for name in archive.namelist()
                    if name.startswith("xl/comments/") and name.endswith(".xml")]
    assert comments
    namespace = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    for comment in comments:
        runs = comment.findall(".//s:rPr", namespace)
        assert runs
        assert all(run.find("s:rFont", namespace).get("val") == "Microsoft GothicNeo" for run in runs)
        assert all(run.find("s:sz", namespace).get("val") == "9" for run in runs)
    book = load_workbook(path)
    assert book.active.title == GUIDE
    assert all(view.activeTab == book.index(book[GUIDE]) for view in book.views)
    assert [
        sheet.title for sheet in book
        if any(view.tabSelected for view in sheet.views.sheetView)
    ] == [GUIDE]
    from easm_agent.report_system_layout import canonical_workbook

    source = canonical_workbook(assessment_template_path())
    assert book[RAW]["F5"].value == 0 and book[RAW]["F6"].value == 2
    assert book[RAW]["F7"].value is None and book[RAW]["F8"].value is None
    assert book[RAW]["F7"].comment is None
    assert book[RAW]["F5"].fill.fgColor.rgb == "FFFFF2CC"
    assert book[RAW]["F7"].fill.fgColor.rgb == "FFFFF2CC"
    for row in range(5, 57):
        output_font, source_font = book[RAW].cell(row, 6).font, source[RAW].cell(row, 6).font
        assert output_font.name == source_font.name and output_font.sz == source_font.sz
        assert output_font.color.rgb == "FF0070C0"
    cached = load_workbook(path, data_only=True)
    assert cached[GRADES]["K5"].value == 1
    assert cached[GRADES]["K6"].value == "N/A"
    assert cached[PROCESS]["L5"].value is None
    assessment = read_assessment(path)
    assert len(assessment.system_items) == 26 and len(assessment.interview_items) == 54
    assert assessment.system_items[0].score == 1 and assessment.system_items[1].score is None
    for row in range(5, 59):
        for column in (6, 7, 8, 9, 13):
            assert book[PROCESS].cell(row, column).value == source[PROCESS].cell(row, column).value
    assert any("수집 Raw 데이터" in name for name in book.sheetnames)
    assert "권한 부족" in book[GRADES]["M6"].value
    assert book[RAW]["A2"].value == RAW_GUIDE
    assert book[RAW]["G5"].value == "개"
    assert book[RAW]["F5"].number_format == "#,##0"
    assert book[RAW]["I5"].value == datetime(2026, 11, 23, 9)
    assert book[RAW]["I5"].number_format == EXTRACTED_FORMAT
    assert book[RAW]["J5"].value == "EASM 자동화 모듈"
    assert book[RAW]["L2"].value == NOW.isoformat()
    assert len(book[RAW].data_validations.dataValidation) == 0
    assert "조회 권한 부족" in book[RAW]["K7"].value
    assert len(book[RAW]["K5"].value) < 30 and book[RAW]["K5"].comment is None
    assert all(book[RAW].row_dimensions[row].height <= 34 for row in range(5, 57))
    assert book[PROCESS].data_validations.dataValidation
    assert book[RAW]["E5"].value == "역할 할당이 1건 이상 확인된 환경 수"
    assert book[RAW]["E6"].value == "관리자에게 보이는 Power Platform 환경 수"
    assert book[RAW]["E7"].value == "데이터 정책(DLP)이 적용된 환경 수"
    for column in ("I", "J", "K"):
        assert book[RAW][f"{column}5"].alignment.horizontal == "left"
    assert book[RAW]["F5"].alignment.horizontal == "center"
    assert book[RAW]["A5"].border.bottom.style == "thin"
    assert book[RAW]["A6"].border.bottom.style == "medium"
    assert book[RAW]["K6"].border.bottom.style == "medium"
    assert book[RAW]["A4"].border.bottom.style == "medium"


def test_localized_currency_keeps_numeric_measurements_and_machine_units(tmp_path: Path) -> None:
    from easm_agent.report_biz_pptx import workbook_metrics

    path = tmp_path / "currency.xlsx"
    numerator, denominator = .397353333801215, .39795025919
    data = collection()
    write_workbook(data, [Finding(
        se_code="OT-SY-36", scope="partial", level="L4", rationale="수집한 통화별 비용",
        metric_value=numerator/denominator, evidence_refs=["evidence:cost"],
        measurement=AssessmentMeasurement(
            numerator=numerator, denominator=denominator, unit="amount", currency="USD", complete=True,
        ),
    )], path)
    book = load_workbook(path)
    assert book[RAW]["F51"].value == pytest.approx(numerator, rel=0, abs=1e-16)
    assert book[RAW]["F52"].value == pytest.approx(denominator, rel=0, abs=1e-16)
    assert book[RAW]["G51"].value == "미국 달러 (USD)"
    assert book[RAW]["E51"].value == "단일 Agent에 귀속 확인된 비용 금액"
    assert book[RAW]["E52"].value == "동일 통화의 양수 AI 비용 금액"
    assert book[RAW]["M51"].value == "amount" and book[RAW]["N51"].value == "USD"
    assert book[RAW]["L1"].value == "easm_collected_at_utc"
    assert book[RAW]["K51"].comment is None
    assert workbook_metrics(path)["se.OT-SY-36.numerator"].unit == "USD"
    assert workbook_metrics(path)["se.OT-SY-36.numerator"].value == pytest.approx(numerator, rel=0, abs=1e-16)


def test_collection_time_round_trips_kst_and_legacy_utc(tmp_path: Path) -> None:
    from easm_agent.report_biz_pptx import workbook_collected_at

    path = tmp_path / "time.xlsx"
    data = collection()
    data.collected_at = NOW.replace(microsecond=71665)
    write_workbook(data, [], path)
    assert workbook_collected_at(path) == data.collected_at
    book = load_workbook(path)
    book[RAW]["L2"] = None
    book[RAW]["I5"] = datetime(2026, 11, 23, 9)
    book.save(path)
    assert workbook_collected_at(path) == NOW
    book[RAW]["I5"] = data.collected_at.isoformat()
    book.save(path)
    assert workbook_collected_at(path) == data.collected_at
    book[RAW]["I4"] = "추출 일시"
    book[RAW]["I5"] = datetime(2026, 11, 23, 9)
    book.save(path)
    with pytest.raises(ValueError, match="시간대"):
        workbook_collected_at(path)


def test_custom_saved_criteria_and_historical_grades_are_not_regraded(tmp_path: Path) -> None:
    data = collection()
    criteria = load_criteria()
    criteria["items"]["DS-SY-05"]["levels"]["L3"] = "수집 당시 사용자 지정 기준"
    data.assessment_provenance = assessment_provenance(criteria, {}, "saved_snapshot_reassessment")
    path = tmp_path / "historical.xlsx"
    write_workbook(data, [Finding(
        se_code="DS-SY-05", scope="partial", level="L3", rationale="수집 당시 기준",
    )], path)
    book = load_workbook(path)
    row = system_rows(book)["DS-SY-05"]
    assert book[GRADES][f"R{row}"].value == "수집 당시 사용자 지정 기준"
    assert isinstance(book[RAW][f"F{raw_row_for_grade(row)}"].value, str)
    assert book[GRADES][f"U{row}"].value == 3
    assert next(item for item in read_assessment(path).system_items if item.code == "DS-SY-05").score is None


def test_manual_inputs_apply_evidence_caps_and_survive_deck_refresh(tmp_path: Path) -> None:
    data = collection()
    path = tmp_path / "manual.xlsx"
    write_workbook(data, [], path)
    path.write_bytes(result_cell_updates(path, {
        "F5": 5, "G5": "Y", "H5": "N", "I5": "N", "M5": "고객 확인 입력",
    }, sheet_name=PROCESS))
    before = path.read_bytes()
    assessment = read_assessment(path)
    assert assessment.interview_items[0].score == 3
    refresh_interview_summary(path, data, [])
    updated = load_workbook(path)
    assert updated[PROCESS]["F5"].value == 5
    assert updated[PROCESS]["M5"].value == "고객 확인 입력"
    with ZipFile(path) as after:
        from io import BytesIO
        with ZipFile(BytesIO(before)) as original:
            assert after.read("xl/worksheets/sheet10.xml") == original.read("xl/worksheets/sheet10.xml")


def test_platform_breakdown_reuses_real_identity_and_blueprint_linkage() -> None:
    from easm_agent.models import (
        AgentEvidence,
        CopilotAgentEvidence,
        EntraAgentIdentity,
        EntraBlueprint,
    )
    from easm_agent.report_integrated import identity_platform_map, platform_breakdown

    data = collection()
    data.copilot_agents = [CopilotAgentEvidence(
        agent_id="c1", environment_id="env1", platform="copilot_studio", entra_agent_id="ID-P1",
    )]
    data.agents = [AgentEvidence(
        collected_at=NOW, platform="foundry", agent_id="a1", agent_name="AgentX",
        subscription_id="SUB1",
        resource_id="/subscriptions/sub1/resourceGroups/rg/providers/Microsoft.CognitiveServices"
                     "/accounts/acct1/projects/proj1/agents/AgentX",
        detection_confidence="tag",
    )]
    data.entra_blueprints = [EntraBlueprint(
        blueprint_id="bp1", tags=["agentName:agentx", "projectName:proj1", "accountName:acct1", "subscriptionId:sub1"],
    )]
    data.entra_agent_identities = [
        EntraAgentIdentity(identity_id="ID-P1"),
        EntraAgentIdentity(identity_id="ID-P3", blueprint_id="bp1"),
        EntraAgentIdentity(identity_id="ID-UNMAPPED"),
    ]
    identity_map = identity_platform_map(data)
    assert identity_map == {"id-p1": "P1", "id-p3": "P3"}

    finding = Finding(se_code="DS-SY-06", scope="in_scope", level="L4", metric_value=2 / 3, rationale="테스트",
        measurement=AssessmentMeasurement(numerator=2, denominator=3, complete=True, targets=[
            TargetAssessment(subject="ID-P1", status="compliant"),
            TargetAssessment(subject="ID-P3", status="compliant"),
            TargetAssessment(subject="ID-UNMAPPED", status="non_compliant"),
        ]),
    )
    breakdown = platform_breakdown("DS-SY-06", finding, identity_map)
    assert breakdown["P1"] == (1, 1) and breakdown["P2"] == (0, 0) and breakdown["P3"] == (1, 1)
    assert breakdown["P4"] is None and breakdown["P7"] is None

    power = Finding(se_code="DM-SY-01", scope="partial", level="L5", metric_value=1.0, rationale="테스트",
        measurement=AssessmentMeasurement(numerator=2, denominator=2, complete=True))
    assert platform_breakdown("DM-SY-01", power, {}) == {
        "P1": (2, 2), "P2": (2, 2), "P3": None, "P4": None, "P5": None, "P6": None, "P7": None,
    }
    azure_only = Finding(se_code="BI-SY-13", scope="partial", level="L5", metric_value=1.0, rationale="테스트",
        measurement=AssessmentMeasurement(numerator=1, denominator=1, complete=True))
    breakdown = platform_breakdown("BI-SY-13", azure_only, {})
    assert breakdown["P3"] == (1, 1) and breakdown["P1"] is None and breakdown["P2"] is None


def test_matrix_scope_for_combined_copilot_and_azure_checks() -> None:
    from easm_agent.report_integrated import platform_breakdown, platform_scope

    config = load_criteria(Settings(criteria_file=ROOT / "tests" / "fixtures" / "resource-criteria.yaml"))["items"]["BI-SY-17"]
    finding = Finding(
        se_code="BI-SY-17", scope="partial", level="L2", metric_value=0.5, rationale="test",
        measurement=AssessmentMeasurement(
            complete=True, numerator=2, denominator=4, targets=[
                TargetAssessment(subject="azure", status="compliant", contribution=1),
                TargetAssessment(subject="studio", status="compliant", contribution=1,
                                 observed={"platform": "copilot_studio"}),
                TargetAssessment(subject="builder", status="non_compliant", contribution=0,
                                 observed={"platform": "agent_builder"}),
                TargetAssessment(subject="unknown", status="non_compliant", contribution=0,
                                 observed={"platform": "unclassified_copilot"}),
            ],
        ),
    )
    breakdown = platform_breakdown("BI-SY-17", finding, {}, config)
    assert breakdown["P1"] == (1, 1)
    assert breakdown["P2"] == (0, 1)
    assert breakdown["P3"] == (1, 1)
    assert platform_scope("BI-SY-17", True, config) == {
        "P1": "○", "P2": "○", "P3": "○", "P4": "미대상",
        "P5": "미대상", "P6": "미대상", "P7": "미대상",
    }
    assert platform_scope("BI-SY-17", False, config)["P2"] == "X"
    assert platform_scope("BI-SY-17", True)["P2"] == "미대상"


def test_matrix_method_uses_evidence_origin_not_file_transport() -> None:
    from easm_agent.models import AdminReadResult
    from easm_agent.report_integrated import platform_scope

    data = collection()
    data.facts["copilot_inventory_complete"] = True
    finding = Finding(
        se_code="BI-SY-13", scope="partial", level="L1", metric_value=0, rationale="test",
        measurement=AssessmentMeasurement(complete=True, numerator=0, denominator=1, targets=[
            TargetAssessment(subject="studio", status="non_compliant", observed={"platform": "copilot_studio"}),
        ]),
    )
    config = load_criteria()["items"]["BI-SY-13"]
    assert platform_scope("BI-SY-13", True, config, finding, data)["P1"] == "○"
    finding.measurement.targets[0].observed["review_source"] = "official_admin_portal_read"
    assert platform_scope("BI-SY-13", True, config, finding, data)["P1"] == "△"
    url = "https://admin.powerplatform.microsoft.com/security/dataprotection/dlp"
    data.admin_evidence = [AdminReadResult(
        source="powerplatform.dlp_policies", command=url, module_version="portal", scope="test",
        completed=True, observed_at=NOW, object_count=0, detail="empty list",
        portal_pages=[{"url": url, "observed_at": NOW, "http_status": 200, "state": "empty", "object_count": 0}],
    )]
    assert platform_scope("DS-SY-05", True, data=data)["P1"] == "△"
    assert platform_scope("DM-SY-01", True, data=data)["P1"] == "○"


def test_generated_export_status_is_not_preserved_after_collection_failure(tmp_path: Path) -> None:
    data = collection()
    success = Finding(
        se_code="BI-SY-13", scope="partial", level="L5", metric_value=1, rationale="test",
        measurement=AssessmentMeasurement(
            complete=True, numerator=1, denominator=1,
            targets=[TargetAssessment(subject="studio", status="compliant", contribution=1,
                                      observed={"platform": "copilot_studio",
                                                "review_source": "official_admin_portal_read"})],
        ),
    )
    first, second = tmp_path / "success.xlsx", tmp_path / "failed.xlsx"
    write_workbook(data, [success], first)
    source = load_workbook(first)
    row = system_rows(source)["BI-SY-13"] + 3
    assert source[MATRIX][f"E{row}"].value == "△"
    assert source[MATRIX][f"AA{row}"].value == "E"
    assert source[MATRIX][f"Z{row}"].value == f'=A{row}&" "&B{row}'
    source.close()
    source = load_workbook(first)
    source[MATRIX][f"Z{row}"] = source[MATRIX][f"AA{row}"].value
    source[MATRIX][f"AA{row}"] = None
    source.save(first)
    source.close()
    failed = Finding(se_code="BI-SY-13", scope="partial", level="N/A", reason="permission_denied",
                     rationale="failed", measurement=AssessmentMeasurement(complete=False))
    write_workbook(data, [failed], second, interview_workbook=first)
    result = load_workbook(second)
    assert result[MATRIX][f"E{row}"].value == "X"
    assert result[MATRIX][f"F{row}"].value == "X"
    assert result[MATRIX][f"Z{row}"].value == f'=A{row}&" "&B{row}'
    result.close()


def test_copilot_details_use_publication_and_actual_target_decisions(tmp_path: Path) -> None:
    from easm_agent.models import CopilotAgentEvidence

    data = collection()
    data.facts["copilot_inventory_complete"] = True
    data.copilot_agents = [
        CopilotAgentEvidence(agent_id="studio", environment_id="env", platform="copilot_studio",
                             last_published_at=NOW, channels=[]),
        CopilotAgentEvidence(agent_id="builder", environment_id="env", platform="agent_builder",
                             last_published_at=NOW, channels=["Microsoft 365 Copilot"]),
    ]
    findings = [Finding(
        se_code=code, scope="partial", level="L5", metric_value=1, rationale="test",
        measurement=AssessmentMeasurement(complete=True, numerator=2, denominator=2, targets=[
            TargetAssessment(subject=agent.agent_id, status="compliant", contribution=1,
                             observed={"platform": agent.platform}) for agent in data.copilot_agents
        ]),
    ) for code in ("BI-SY-17", "OE-SY-27", "DS-SY-08", "BI-SY-14")]
    path = tmp_path / "details.xlsx"
    write_workbook(data, findings, path)
    book = load_workbook(path)
    detail = book["2b_세부 내역"]
    assert [detail[f"B{row}"].value for row in (20, 21, 22, 24)] == [2, 0, 0, 2]
    assert "사용 이력 아님" in detail["A18"].value
    assert "실제 노출·조치 기록 아님" in detail["A26"].value
    assert all(detail[f"B{row}"].value == detail[f"C{row}"].value == 2 for row in range(28, 32))
    assert "C28/B28" in detail["E28"].value
    assert "Agent 중복" in detail["A32"].value
    report = book["7_보고서 산출"]
    assert report["C168"].value == "전체 관측 대상 생성·등록·배포 상태"
    assert report["F169"].value == "2b_세부 내역!B32"
    for row in range(97, 123):
        assert report[f"A{row}"].value == "p.11" and report[f"B{row}"].value == "26개 항목 판정"
    scope = book["7a_보고서 산출(범위·신뢰도)"]
    assert "$Z$8:$Z$33" in scope["B25"].value
    assert scope["A74"].border.left.style == scope["A73"].border.left.style == "thin"
    assert scope["A82"].border.bottom.style == "medium"
    book.close()
    data.copilot_agents[0].channels = None
    write_workbook(data, findings, path)
    book = load_workbook(path)
    assert book["2b_세부 내역"]["B20"].value == 2
    assert "일치" in book["2b_세부 내역"]["F24"].value
    book.close()


def test_foundry_creation_is_reported_without_claiming_publication_or_runtime(tmp_path: Path):
    data = collection()
    data.facts["agent_inventory_complete"] = True
    data.agents = [
        AgentEvidence(collected_at=NOW, platform="foundry", agent_id="created-agent",
                      agent_name="Foundry", detection_confidence="tag", created_at=NOW),
        AgentEvidence(collected_at=NOW, platform="langchain", agent_id="host",
                      agent_name="Host", detection_confidence="tag"),
    ]
    data.exclude_host_candidates()
    path = tmp_path / "states.xlsx"
    write_workbook(data, [], path)
    book = load_workbook(path)
    detail = book["2b_세부 내역"]
    assert detail["H37"].value == "생성·등록 확인" and detail["N37"].value == 1
    assert detail["H38"].value is None and detail["N38"].value is None
    assert detail.column_dimensions["N"].hidden
    assert "채널 게시·실행 성공은 별도" in detail["M37"].value
    assert book["1a_플랫폼 기준"]["G7"].value == 1 and book["1a_플랫폼 기준"]["H7"].value == 0
    assert detail["B20"].value == 1 and detail["B22"].value == 0
    assert "$N$37:$N$37" in book["2a_월별 추이"]["C10"].value


def test_region_breakdown_does_not_assign_azure_population_to_copilot() -> None:
    from easm_agent.report_integrated import platform_breakdown

    finding = Finding(
        se_code="OE-SY-30", scope="partial", level="L5", metric_value=1, rationale="test",
        measurement=AssessmentMeasurement(complete=True, numerator=2, denominator=2, targets=[
            TargetAssessment(subject="azure", status="compliant"),
            TargetAssessment(subject="studio", status="compliant", observed={"platform": "copilot_studio"}),
        ]),
    )
    result = platform_breakdown("OE-SY-30", finding, {}, load_criteria()["items"]["OE-SY-30"])
    assert result["P1"] == (1, 1) and result["P2"] == (0, 0) and result["P3"] == (1, 1)


def test_report_columns_keep_numeric_units_formulas_and_section_headers(tmp_path: Path) -> None:
    path = tmp_path / "report-columns.xlsx"
    write_workbook(collection(), [], path)
    book = load_workbook(path)
    sheet = book["7_보고서 산출"]
    assert sheet.freeze_panes == "A3" and sheet.print_title_rows == "$1:$2"
    assert sheet["G4"].value == "보정 여부" and sheet["G15"].value == "보고서 표기"
    assert sheet["D169"].number_format == "General"
    assert sheet["E169"].value == "건"
    assert sheet["G174"].data_type == "f" and sheet["G174"].number_format == "General"
    assert "L2" in sheet["D174"].value
    assert "F5:F6" in sheet["F134"].value and "F5" in sheet["D134"].value
    assert "K5" in sheet["D97"].value and "H5" in sheet["F97"].value
    assert "26개" in sheet["A12"].value and "20개" not in sheet["A12"].value
    assert "H5" in sheet["F160"].value and "H10" in sheet["F165"].value
    assert sheet["D170"].data_type == "f" and "F14" in sheet["D170"].value
    assert not [(cell.coordinate, cell.value) for row in sheet for cell in row
                if isinstance(cell.value, str) and cell.value.startswith("=") and cell.data_type != "f"]
    book.close()


def test_refreshed_copilot_evidence_date_does_not_relabel_saved_azure_time(tmp_path: Path) -> None:
    data = collection()
    data.facts["copilot_inventory_status"] = [{"observed_at": NOW.replace(hour=12).isoformat()}]
    path = tmp_path / "dates.xlsx"
    write_workbook(data, [Finding(
        se_code="BI-SY-17", scope="partial", level="L5", metric_value=1, rationale="test",
        measurement=AssessmentMeasurement(complete=True, numerator=1, denominator=1),
    )], path)
    book = load_workbook(path)
    rows = system_rows(book)
    copilot_row = raw_row_for_grade(rows["BI-SY-17"])
    azure_row = raw_row_for_grade(rows["OT-SY-37"])
    assert book[RAW][f"I{copilot_row}"].value == datetime(2026, 11, 23, 21)
    assert book[RAW][f"I{azure_row}"].value == datetime(2026, 11, 23, 9)
    book.close()


def test_builder_unsupported_identity_fields_are_not_marked_automatically_collected() -> None:
    from easm_agent.models import CopilotAgentEvidence, FieldStatus
    from easm_agent.report_integrated import platform_scope

    data = collection()
    data.copilot_agents = [CopilotAgentEvidence(
        agent_id="builder", environment_id="env", platform="agent_builder",
        field_status={"entra_agent_id": FieldStatus(reason="feature_unavailable", detail="not applicable")},
    )]
    assert platform_scope("DS-SY-06", True, data=data)["P2"] == "미대상"


def test_matrix_exception_note_uses_platform_reasons_without_reporting_success() -> None:
    from easm_agent.report_integrated import matrix_exception_note

    finding = Finding(
        se_code="DM-SY-01", scope="partial", level="N/A", rationale="test", reason="permission_denied",
        measurement=AssessmentMeasurement(complete=False, targets=[
            TargetAssessment(subject="test", status="unknown", observed={
                "platform": "SnowflakeAI", "field_reason": "feature_unavailable",
            }),
        ]),
    )
    assert matrix_exception_note({"P3": "○", "P5": "미대상", "P6": "△"}, finding, {}) == ("-", "-")
    assert matrix_exception_note({"P3": "○", "P5": "미대상", "P6": "X"}, finding, {}) == (
        "Snowflake", "기능 미제공",
    )
    assert matrix_exception_note({"P3": "X", "P5": "△", "P6": "X"}, finding, {}) == (
        "Foundry · Snowflake", "Foundry: 필수 정보 미확인 / Snowflake: 기능 미제공",
    )


def test_matrix_sheet_shows_real_platform_breakdown_and_reconciles_unmapped_identities(tmp_path: Path) -> None:
    from easm_agent.models import (
        AgentEvidence,
        CopilotAgentEvidence,
        EntraAgentIdentity,
        EntraBlueprint,
    )
    from easm_agent.report_integrated import MATRIX

    data = collection()
    data.copilot_agents = [CopilotAgentEvidence(
        agent_id="c1", environment_id="env1", platform="copilot_studio", entra_agent_id="ID-P1",
    )]
    data.agents = [AgentEvidence(
        collected_at=NOW, platform="foundry", agent_id="a1", agent_name="AgentX", subscription_id="SUB1",
        resource_id="/subscriptions/sub1/resourceGroups/rg/providers/Microsoft.CognitiveServices"
                     "/accounts/acct1/projects/proj1/agents/AgentX",
        detection_confidence="tag",
    )]
    data.entra_blueprints = [EntraBlueprint(
        blueprint_id="bp1", tags=["agentName:agentx", "projectName:proj1", "accountName:acct1", "subscriptionId:sub1"],
    )]
    data.entra_agent_identities = [
        EntraAgentIdentity(identity_id="ID-P1"),
        EntraAgentIdentity(identity_id="ID-P3", blueprint_id="bp1"),
        EntraAgentIdentity(identity_id="ID-UNMAPPED"),
    ]
    path = tmp_path / "platform.xlsx"
    write_workbook(data, [Finding(se_code="DS-SY-06", scope="in_scope", level="L4", metric_value=2 / 3,
        rationale="테스트", measurement=AssessmentMeasurement(numerator=2, denominator=3, complete=True, targets=[
            TargetAssessment(subject="ID-P1", status="compliant"),
            TargetAssessment(subject="ID-P3", status="compliant"),
            TargetAssessment(subject="ID-UNMAPPED", status="non_compliant"),
        ]),
    )], path)
    book = load_workbook(path)
    matrix = book[MATRIX]
    assert matrix["E10"].value == "○" and matrix["F10"].value == "○" and matrix["G10"].value == "○"
    assert matrix["H10"].value == "미대상"
    assert (matrix["Q10"].value, matrix["R10"].value) == ("-", "-")
    assert matrix.column_dimensions["Q"].width == matrix.column_dimensions["R"].width == 15
    assert book[RAW].column_dimensions["K"].width == 65
    assert not any(cell.comment for column in "QR" for cell in matrix[column])
    platform = book["1a_플랫폼 기준"]
    assert platform["M5"].value == (
        "=COUNTIF(INDEX('2c_수집 매트릭스'!$E$8:$K$33,0,"
        "MATCH($A5,'2c_수집 매트릭스'!$E$6:$K$6,0)),\"○\")"
    )
    assert platform["L5"].value == "=M5+O5"
    assert platform["P5"].value == (
        "=COUNTIF(INDEX('2c_수집 매트릭스'!$E$8:$K$33,0,"
        "MATCH($A5,'2c_수집 매트릭스'!$E$6:$K$6,0)),\"X\")"
    )
    assert platform["N4"].value is None and platform.column_dimensions["N"].hidden
    assert platform["Q4"].value == "미대상" and not platform.column_dimensions["Q"].hidden
    assert platform["Q5"].value == (
        "=COUNTIF(INDEX('2c_수집 매트릭스'!$E$8:$K$33,0,"
        "MATCH($A5,'2c_수집 매트릭스'!$E$6:$K$6,0)),\"미대상\")"
    )
    assert matrix["L10"].value == '=COUNTIF(E10:K10,"○")+COUNTIF(E10:K10,"△")'


def test_manual_operator_review_markings_survive_regeneration(tmp_path: Path) -> None:
    data = collection()
    path = tmp_path / "input.xlsx"
    write_workbook(data, [], path)
    book = load_workbook(path)
    book[MATRIX]["H8"] = "△"
    book[MATRIX]["I8"] = "△"
    book.save(path)
    regenerated = tmp_path / "output.xlsx"
    write_workbook(data, [], regenerated, interview_workbook=path)
    matrix = load_workbook(regenerated)[MATRIX]
    assert matrix["H8"].value == "△"
    assert matrix["I8"].value == "△"
    assert matrix["J8"].value == "미대상"


@pytest.mark.parametrize(
    ("marker", "manual_score", "expected"),
    [("△", 4, 4), ("△", None, None), ("○", 4, 2), ("A", 4, 2), ("X", 4, None), ("미대상", 4, None)],
)
def test_manual_system_score_requires_operator_marker(marker, manual_score, expected) -> None:
    from easm_agent.report_values import build_report_values

    book = load_workbook(assessment_template_path())
    for column in "EFGHIJK":
        book[MATRIX][f"{column}8"] = "X"
    book[MATRIX]["E8"] = marker
    book[GRADES]["U5"], book[GRADES]["V5"] = 2, 0.5
    book[GRADES]["J5"] = manual_score
    values = build_report_values(book)
    assert values.cells[GRADES, "I5"] == 2
    assert values.cells[GRADES, "K5"] == (expected if expected is not None else "N/A")
    assert values.areas["DM"].system == expected
    assert values.cells[GRADES, "G5"] == 0.5
    if marker == "△":
        assert values.cells[GRADES, "H5"] == (
            "운영자 직접 확인 · L4" if expected == 4 else "수동 점수 미입력"
        )


@pytest.mark.parametrize("value", [0, 6, 2.5, True, "L4"])
def test_manual_system_score_rejects_invalid_active_input(value) -> None:
    from easm_agent.report_values import build_report_values

    book = load_workbook(assessment_template_path())
    book[MATRIX]["E8"], book[GRADES]["J5"] = "△", value
    with pytest.raises(ValueError, match="J5.*1~5 정수"):
        build_report_values(book)


def test_unknown_collection_marker_cannot_silently_discard_a_score(tmp_path: Path) -> None:
    from easm_agent.report_values import build_report_values

    book = load_workbook(assessment_template_path())
    book[MATRIX]["E8"], book[GRADES]["U5"] = "Z", 4
    source = tmp_path / "invalid.xlsx"
    book.save(source)
    with pytest.raises(ValueError, match="E8.*○, △, X"):
        build_report_values(book)
    with pytest.raises(ValueError, match="E8.*○, △, X"):
        write_workbook(collection(), [], tmp_path / "output.xlsx", interview_workbook=source)


def test_manual_system_grade_survives_regeneration_and_preserves_api_evidence(tmp_path: Path) -> None:
    data = collection()
    finding = Finding(
        se_code="DM-SY-01", scope="partial", level="L2", metric_value=0.5, rationale="API 구성",
        measurement=AssessmentMeasurement(numerator=1, denominator=2, complete=True),
    )
    source, target = tmp_path / "manual.xlsx", tmp_path / "regenerated.xlsx"
    write_workbook(data, [finding], source)
    book = load_workbook(source)
    book[MATRIX]["H8"], book[GRADES]["J5"] = "△", 4
    book.save(source)
    assert read_assessment(source).system_items[0].score == 4
    write_workbook(data, [finding], target, interview_workbook=source)
    output = load_workbook(target)
    cached = load_workbook(target, data_only=True)
    assert output[MATRIX]["H8"].value == "△"
    assert output[GRADES]["J5"].value == 4
    assert output[GRADES]["U5"].value == 2
    assert output[RAW]["F5"].value == 1 and output[RAW]["F6"].value == 2
    assert cached[GRADES]["I5"].value == 2 and cached[GRADES]["K5"].value == 4
    assert cached[GRADES]["D35"].value == cached["7_보고서 산출"]["K5"].value == 4
    assert cached[MATRIX]["W8"].value == "수동 판정"
    assert cached[MATRIX]["L8"].value == sum(
        output[MATRIX].cell(8, column).value in ("○", "△") for column in range(5, 12)
    )
    item = read_assessment(target).system_items[0]
    assert item.score == 4 and item.status == "운영자 직접 확인" and item.metric == "수동 L4"
    validation = next(rule for rule in output[MATRIX].data_validations.dataValidation if "E8" in str(rule.sqref))
    assert validation.formula1 == '"○,△,X,미대상"' and validation.showErrorMessage


def test_current_guidance_removes_obsolete_markers_caps_and_item_references(tmp_path: Path) -> None:
    data = collection()
    path = tmp_path / "guidance.xlsx"
    write_workbook(data, [], path)
    book = load_workbook(path)
    guide = book[GUIDE]
    assert "○ · △ · X · 미대상" in guide["C11"].value
    assert "DP-SY-12" not in guide["C9"].value
    assert "DM-SY-03" not in guide["C44"].value
    assert "고아 구성" not in guide["C45"].value
    assert "1~5 정수" in guide["C28"].value and "수기 조정" not in guide["C28"].value
    assert "최종 점수에 반영" in guide["C37"].value
    assert "잠정 상한" not in guide["C47"].value
    assert "A · E" not in book[MATRIX]["E40"].value
    assert "미적용" in book["1_진단 개요"]["B42"].value
    assert "$B$42" not in book["7a_보고서 산출(범위·신뢰도)"]["D40"].value
    cached = load_workbook(path, data_only=True)
    assert cached[MATRIX]["D39"].value == cached[MATRIX]["D46"].value == cached[MATRIX]["D47"].value == 26
    assert cached["7a_보고서 산출(범위·신뢰도)"]["B40"].value == 26
    assert "미확인" in book[MATRIX]["D46"].value


def test_owner_inventory_is_not_overwritten_by_graph_orphan_population(tmp_path: Path) -> None:
    from easm_agent.models import EntraAgentIdentity

    data = collection()
    data.facts.update(agent_inventory_complete=True, entra_agents_complete=True)
    data.agents = [AgentEvidence(
        collected_at=NOW, agent_id=identifier, agent_name=identifier, platform="foundry",
        owner=owner, detection_confidence="manual",
    ) for identifier, owner in (("owned", "responsible"), ("unowned", ""))]
    data.entra_agent_identities = [EntraAgentIdentity(
        identity_id=f"identity-{index}", owner_count=0, sponsor_count=1,
        app_roles=["Mail.ReadWrite.All"] if index == 0 else [],
        overprivileged_roles=["Mail.ReadWrite.All"] if index == 0 else [],
    ) for index in range(3)]
    path = tmp_path / "owners.xlsx"
    write_workbook(data, [], path)
    details = load_workbook(path)["2b_세부 내역"]
    assert [details[f"B{row}"].value for row in (5, 6, 7)] == [1, 1, 0]
    assert details["B12"].value == 1
    assert "조회 범위 3개" in details["A17"].value
    data.facts["entra_agents_complete"] = False
    write_workbook(data, [], path)
    details = load_workbook(path)["2b_세부 내역"]
    assert all(details[f"B{row}"].value is None for row in range(12, 16))
    assert "미완료" in details["A17"].value


def test_registry_summary_labels_and_source_notes_follow_saved_criteria(tmp_path: Path) -> None:
    data = Collection(collected_at=NOW)
    criteria = load_criteria()
    data.assessment_provenance = assessment_provenance(criteria, {}, "evaluation")
    path = tmp_path / "registry.xlsx"
    write_workbook(data, [Finding(
        se_code="DM-SY-01", scope="partial", level="L5", metric_value=1, rationale="확인",
        measurement=AssessmentMeasurement(numerator=1, denominator=1, complete=True),
    )], path)
    book = load_workbook(path)
    assert "관리 목록" in book[RAW]["L5"].value
    assert book[RAW]["L5"].comment.text == "Agent 365 등록부 API 기준"
    assert "공통 등록부" in book["1_진단 개요"]["D29"].value
    assert "DM-SY-01" not in book["1_진단 개요"]["D24"].value
    assert "BI-SY-14" not in book["1_진단 개요"]["D27"].value
    assert book["2b_세부 내역"]["A31"].value == criteria["items"]["BI-SY-14"]["title"]
    assert criteria["items"]["BI-SY-14"]["limit"] in book["2b_세부 내역"]["F31"].value


def test_legacy_automatic_marker_is_normalized_with_formulas_and_counts(tmp_path: Path) -> None:
    from easm_agent.report_integrated import format_integrated_workbook
    from easm_agent.report_values import build_report_values, configure_calculation_formulas

    book = load_workbook(assessment_template_path())
    book[MATRIX]["E8"] = "A"
    book[GRADES]["U5"] = 3
    format_integrated_workbook(book)
    configure_calculation_formulas(book)
    assert book[MATRIX]["E8"].value == "○"
    assert '"○"' in book[GRADES]["K5"].value
    assert '"A"' not in book[GRADES]["K5"].value
    values = build_report_values(book)
    assert values.cells[GRADES, "K5"] == 3
    assert values.cells["1a_플랫폼 기준", "J5"] >= 1
    assert all(
        '"A"' not in formula
        for rules in book[MATRIX].conditional_formatting._cf_rules.values()
        for rule in rules for formula in rule.formula
    )
    source = tmp_path / "source.xlsx"
    book.save(source)
    target = tmp_path / "target.xlsx"
    write_workbook(collection(), [], target, interview_workbook=source)
    matrix = load_workbook(target)[MATRIX]
    assert {cell.value for row in matrix.iter_rows(min_row=8, max_row=33, min_col=5, max_col=11)
            for cell in row} <= {"○", "△", "X", "미대상"}


def test_sheet_tab_colors_group_overview_sy_interview_and_report_sheets() -> None:
    from easm_agent.report_integrated import format_integrated_workbook

    book = load_workbook(assessment_template_path())
    format_integrated_workbook(book)
    overview = ("0_안내", "1_진단 개요", "1a_플랫폼 기준")
    sy = (RAW, "2a_월별 추이", "2b_세부 내역", "2c_수집 매트릭스", GRADES, "3a_단계 신뢰도")
    interview = (PROCESS, "5_문서 실사", "6_인터뷰 기록")
    report = ("7_보고서 산출", "7a_보고서 산출(범위·신뢰도)")
    colors = {book[name].sheet_properties.tabColor.rgb[-6:] for name in overview}
    assert len(colors) == 1
    sy_colors = {book[name].sheet_properties.tabColor.rgb[-6:] for name in sy}
    interview_colors = {book[name].sheet_properties.tabColor.rgb[-6:] for name in interview}
    report_colors = {book[name].sheet_properties.tabColor.rgb[-6:] for name in report}
    assert len(sy_colors) == 1 and len(interview_colors) == 1 and len(report_colors) == 1
    assert len({*colors, *sy_colors, *interview_colors, *report_colors}) == 4


def test_sample_responses_never_claim_document_or_system_verification(tmp_path: Path) -> None:
    path, filled = tmp_path / "input.xlsx", tmp_path / "sample.xlsx"
    write_workbook(collection(), [], path)
    path.write_bytes(result_cell_updates(path, {
        f"{column}{row}": None for row in range(5, 59) for column in ("F", "G", "H", "I", "M")
    }, sheet_name=PROCESS))
    rows = write_interview_responses(path, filled)
    assert len(rows) == 54
    book = load_workbook(filled)
    assert not book[PROCESS]["G5"].value and not book[PROCESS]["H5"].value
    assert "실측·증적 확인 아님" in book[PROCESS]["M5"].value
    assert all(item.score <= 2 for item in read_assessment(filled).interview_items)


def test_agent_builder_entra_agent_id_displays_not_provided_without_breaking_ms_subtotal(tmp_path: Path) -> None:
    data = collection()
    data.facts["copilot_inventory_complete"] = True
    data.copilot_agents = [
        CopilotAgentEvidence(
            environment_id="env-1", agent_id="studio-1", display_name="Studio One",
            platform="copilot_studio", entra_agent_id="11111111-1111-1111-1111-111111111111",
        ),
        CopilotAgentEvidence(
            environment_id="env-1", agent_id="builder-1", display_name="Builder One",
            platform="agent_builder", entra_agent_id=None,
        ),
    ]
    path = tmp_path / "agent_builder_entra.xlsx"
    write_workbook(data, [], path)
    ws = load_workbook(path, data_only=False)["1a_플랫폼 기준"]
    assert ws["J5"].value == 1
    assert ws["J6"].value == "미제공"
    assert ws["J12"].value == '=IF(AND(ISNUMBER(J5),ISNUMBER(J7)),SUM(J5:J7),"미제공·미확인")'


def test_collect_package_and_deck_use_the_new_default_without_azure(tmp_path: Path) -> None:
    fixture = ROOT / "tests" / "fixtures" / "three_subscriptions.json"
    with patch("easm_agent.cli.DefaultAzureCredential", side_effect=AssertionError("Azure 호출 금지")):
        assert main(["collect", "--fixture", str(fixture), "--output-dir", str(tmp_path)]) == 0
        result = load_result(tmp_path)
        workbook = next(tmp_path.rglob("AI Agent Governance Readiness*.xlsx"))
        presentation = next(tmp_path.rglob("AI Agent Governance Readiness*.pptx"))
        assert all(item.score is None for item in read_assessment(workbook).interview_items)
        assert main(["package", "--output-dir", str(workbook.parent)]) == 0
        assert main(["deck", "--output-dir", str(workbook.parent)]) == 0
    assert presentation.is_file() and result["mode"] == "fixture"
    assert len(read_assessment(workbook).system_items) == 41
    assert len(json.loads(next(tmp_path.rglob("raw-data-*.json")).read_text(encoding="utf-8"))["findings"]) == 41


def test_authentication_failure_outputs_both_reports_and_extractable_values(tmp_path: Path) -> None:
    with patch("easm_agent.cli.DefaultAzureCredential"), patch(
        "easm_agent.cli.collect", side_effect=AccessError("permission_denied", "private token not logged"),
    ):
        assert main(["collect", "--output-dir", str(tmp_path)]) == 2
    workbook = next(tmp_path.rglob("AI Agent Governance Readiness*.xlsx"))
    assert next(tmp_path.rglob("AI Agent Governance Readiness*.pptx")).is_file()
    result = load_result(workbook.parent)
    assert len(result["findings"]) == 41
    assert all(row["level"] == "N/A" and row["reason"] for row in result["findings"])
    supplemental = load_criteria()["report_items"]
    assert all(row["reason"] == "permission_denied" for row in result["findings"] if row["se_code"] not in supplemental)
    assert "private token" not in json.dumps(result)
    cached = load_workbook(workbook, data_only=True)
    assert cached["7_보고서 산출"]["J11"].value == "확인 중"
    assert cached["7_보고서 산출"]["K11"].value == "확인 중"
    values = tmp_path / "values.json"
    assert main(["report-values", "--workbook", str(workbook), "--output", str(values)]) == 0
    assert len(json.loads(values.read_text(encoding="utf-8"))["system_table"]) == 41


def test_unrounded_gap_and_configured_threshold_control_correction() -> None:
    from easm_agent.report_system_layout import canonical_workbook
    from easm_agent.report_values import build_report_values

    book = canonical_workbook(assessment_template_path())
    book["1_진단 개요"]["B43"] = "낮음"
    for row, score in enumerate((3, 3, 4, 3, 4, 3, 4, 3, 4), 5):
        book[PROCESS][f"F{row}"] = score
        for column in "GHI":
            book[PROCESS][f"{column}{row}"] = "Y"
    book[GRADES]["U5"] = 2
    book[MATRIX]["E8"] = "A"
    values = build_report_values(book)
    assert values.cells["7_보고서 산출", "F5"] == pytest.approx(1.4583333333333)
    assert values.areas["DM"].final == 3.5 and values.areas["DM"].status == "미보정"
    book["1_진단 개요"]["B34"] = 1.4
    assert build_report_values(book).areas["DM"].final == 3.0


def test_explicit_manual_source_and_existing_run_are_preserved(tmp_path: Path) -> None:
    manual = tmp_path / "manual.xlsx"
    manual.write_bytes(result_cell_updates(assessment_template_path(), {"M5": "원본 보존 검증"}, sheet_name=PROCESS))
    inputs = load_workbook(manual)
    inputs["1_진단 개요"]["B34"] = 1.4
    inputs.save(manual)
    with patch("easm_agent.cli.DefaultAzureCredential", side_effect=AssertionError("Azure 호출 금지")):
        assert main(["collect", "--fixture", str(ROOT / "tests" / "fixtures" / "three_subscriptions.json"),
                     "--interview-workbook", str(manual), "--output-dir", str(tmp_path)]) == 0
        workbook = next(tmp_path.rglob("AI Agent Governance Readiness*.xlsx"))
        assert main(["package", "--output-dir", str(workbook.parent)]) == 0
    assert load_workbook(workbook)[PROCESS]["M5"].value == "원본 보존 검증"
    assert load_workbook(workbook)["1_진단 개요"]["B34"].value == 1.4
    source, result = load_workbook(manual), load_workbook(workbook)
    for name, first, last, columns in (
        (PROCESS, 5, 58, (6, 7, 8, 9, 13)), ("5_문서 실사", 5, 66, (4, 5, 6, 7, 10)),
        ("6_인터뷰 기록", 5, 16, (1, 2, 3, 4, 5, 6)),
    ):
        for row in range(first, last+1):
            for column in columns:
                assert result[name].cell(row, column).value == source[name].cell(row, column).value


def test_invalid_code_fails_before_output_is_written(tmp_path: Path) -> None:
    path = tmp_path / "invalid.xlsx"
    with pytest.raises(ValueError, match="템플릿에 없는 SY 코드"):
        write_workbook(collection(), [Finding(
            se_code="BAD-SY-99", scope="partial", level="N/A", rationale="잘못된 코드",
        )], path)
    assert not path.exists()


@pytest.mark.parametrize("generated", [False, True])
def test_current_raw_units_are_static_metadata_not_measurements(tmp_path: Path, generated: bool) -> None:
    from easm_agent.report_system_layout import canonical_workbook

    criteria = load_criteria()
    if generated:
        data = Collection(collected_at=NOW)
        data.assessment_provenance = assessment_provenance(criteria, {}, "evaluation")
        path = tmp_path / "units.xlsx"
        write_workbook(data, [], path)
        book = canonical_workbook(path)
    else:
        book = canonical_workbook(assessment_template_path())
    raw = book[RAW]
    for code, grade_row in system_rows(book).items():
        first = raw_row_for_grade(grade_row)
        config = criteria["items"][code]
        if config["classification"] == "metric_only":
            units = {
                "months": ("개월", "months", "#,##0"),
                "series": ("월별 계열", "series", "General"),
                "ratio": ("비율", "ratio", "0.00%"),
            }
            second = ("개", "count", "#,##0") if generated and code in (
                "DS-SY-11", "DP-SY-22", "DP-SY-23", "OE-SY-33",
            ) else (None, None, "General")
            expected = (units[config.get("unit", "ratio")], second)
        else:
            expected = (("금액", "amount", "General") if code == "OT-SY-36" else ("개", "count", "#,##0"),) * 2
        for row, (label, unit, number_format) in enumerate(expected, first):
            assert (raw[f"G{row}"].value, raw[f"M{row}"].value, raw[f"F{row}"].number_format) == (
                label, unit, number_format,
            ), code
            value = raw[f"F{row}"].value
            assert (isinstance(value, str) and bool(value)) if generated else value is None
            assert raw[f"N{row}"].value is None
        assert book[GRADES][f"U{grade_row}"].value is None


def test_expanded_rows_inherit_headers_and_status_styles_without_live_values() -> None:
    from easm_agent.report_system_layout import canonical_workbook

    criteria = load_criteria()
    criteria["items"]["OE-SY-32"] = {
        **criteria["report_items"]["OE-SY-32"], "scope": "partial", "classification": "metric_only",
    }
    book = canonical_workbook(assessment_template_path())
    prepare_assessment_template(book, criteria)
    prepare_assessment_template(book, criteria)
    grades, matrix = book[GRADES], book[MATRIX]
    rows = system_rows(book)
    first, last = rows["DM-SY-02"], rows["DM-SY-04"]
    descriptive = rows["OE-SY-32"]
    assert grades[f"J{first-1}"].value == grades["J4"].value
    assert copy(grades[f"J{first-1}"].border) == copy(grades["J4"].border)
    assert grades[f"G{first}"].number_format == grades["G30"].number_format
    assert grades[f"J{first}"].fill.fgColor.rgb == "FFFFF2CC"
    assert copy(grades[f"J{descriptive}"].fill) == copy(grades[f"K{descriptive}"].fill)
    assert grades[f"M{descriptive}"].value == criteria["items"]["OE-SY-32"]["limit"]
    assert grades[f"M{first}"].value == "수집 전"
    assert matrix[f"R{first+3}"].value == "-"
    assert matrix[f"R{descriptive+3}"].value == "-"
    assert all(matrix[f"{column}{first+3}"].value is None for column in "MNOP")
    for name, address, anchor in (
        (MATRIX, f"E{first+3}:K{last+3}", f"E{first+3}"),
        (MATRIX, f"S{first+3}:T{last+3}", f"S{first+3}"),
        (GRADES, f"L{first}:L{last}", f"L{first}"),
    ):
        rules = book[name].conditional_formatting[address]
        assert any(anchor in formula for rule in rules for formula in rule.formula)
    assert matrix.conditional_formatting[f"Y{first+3}:Y{last+3}"][0].formula == ['"OK"']
    assert len(grades.conditional_formatting[f"K{first}:K{last}"]) == len(grades.conditional_formatting["K5:K30"])
