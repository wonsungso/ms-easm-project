from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from pptx import Presentation

from easm_agent.report_pptx import DeckContext, presentation_template_path, write_presentation
from easm_agent.report_system_data import (
    EVIDENCE,
    FIELDS,
    MATRIX_CODES,
    PLATFORMS,
    RAW,
    Agent,
    composites,
    read_system_report,
)
from easm_agent.report_system_pptx import populate_system_deck


def system_workbook(path: Path) -> None:
    book = Workbook()
    overview = book.active
    overview.title = "1_진단 개요"
    overview["B9"] = datetime(2026, 12, 18, 9)
    grades = book.create_sheet("3_SE 판정")
    grades["A5"], grades["D5"] = "DM-SY-01", "등록부"
    grades["A6"], grades["D6"] = "DS-SY-05", "DLP"
    grades["J5"], grades["K5"] = 1, 1
    grades["U5"], grades["V5"] = 5, 1
    grades["X6"] = "permission_denied"
    raw = book.create_sheet(RAW)
    raw["A5"], raw["F5"], raw["G5"], raw["H5"] = "DM-SY-01", 3, 3, "개"
    book.create_sheet(PLATFORMS)
    manual = book.create_sheet("6_인터뷰 기록")
    manual["A5"] = "MANUAL-QUOTE-MUST-NOT-APPEAR"
    book.save(path)


FORBIDDEN = ("가설", "가상", "예시", "For Discussion", "MICROSOFT")
TEMPLATE_WORKBOOK = Path(__file__).resolve().parents[1] / "docs" / "assessment-result-template.xlsx"


def deck_text(deck: Presentation) -> str:
    parts: list[str] = []
    for slide in deck.slides:
        parts += [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame]
        parts += [cell.text_frame.text for shape in slide.shapes if shape.has_table
                  for row in shape.table.rows for cell in row.cells]
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame.text)
    return "\n".join(parts)


def collected_workbook(path: Path, *, manual_final: bool = False) -> None:
    book = load_workbook(TEMPLATE_WORKBOOK)
    grades, raw = book["3_SE 판정"], book[RAW]
    ratios = {1: 0, 2: .5, 3: .85, 4: .95, 5: 1}
    index, scores = 0, []
    for row in range(5, grades.max_row + 1):
        code = grades.cell(row, 1).value
        if not (isinstance(code, str) and re.fullmatch(r"[A-Z]{2}-SY-\d{2}", code)):
            continue
        score = index % 5 + 1
        scores.append(score)
        index += 1
        grades.cell(row, 21).value, grades.cell(row, 22).value = score, ratios[score]
        grades.cell(row, 11).value = score
        for raw_row in range(5, raw.max_row + 1):
            if raw.cell(raw_row, 1).value == code:
                raw.cell(raw_row, 6).value, raw.cell(raw_row, 7).value = ratios[score] * 20, 20
                raw.cell(raw_row, 8).value = "개"
    if manual_final:
        grades["K5"] = 5
    grades["D56"] = sum(scores) / len(scores)
    for row, level in zip(range(69, 73), (1, 2, 3, 4), strict=True):
        grades.cell(row, 3).value = sum(s == level or (level == 4 and s >= 4) for s in scores)
    book["1_진단 개요"]["B9"] = datetime(2026, 12, 18, 9)
    book["1_진단 개요"]["B12"] = 1504
    book.create_sheet("수동메모")["A1"] = "MANUAL-QUOTE-MUST-NOT-APPEAR"
    book.save(path)


def footnote(deck: Presentation, page: int, shape_id: int) -> str:
    return next(s.text_frame.text for s in deck.slides[page].shapes if s.shape_id == shape_id)


def test_overview_reconciles_with_workbook_aggregates_and_flags_manual_scores(tmp_path: Path) -> None:
    clean, manual = tmp_path / "clean.xlsx", tmp_path / "manual.xlsx"
    collected_workbook(clean)
    collected_workbook(manual, manual_final=True)
    for source, expected in ((clean, False), (manual, True)):
        write_presentation(source, tmp_path / "out.pptx")
        deck = Presentation(tmp_path / "out.pptx")
        assert ("Excel 집계와 다름" in footnote(deck, 3, 151650)) is expected
        notes = deck.slides[3].notes_slide.notes_text_frame.text
        assert "Excel 집계 대조: 평균" in notes
        assert ("수동 점수 반영으로 Excel 최종 판정과 API 등급이 다른 항목: DM-SY-01" in notes) is expected


def test_unverified_platform_results_are_reported_as_unknown_not_as_zero(tmp_path: Path) -> None:
    workbook = tmp_path / "source.xlsx"
    collected_workbook(workbook)
    report = read_system_report(workbook)

    def agent(alias: str, platform: str, access: str, auth: str, owner: str = "+") -> Agent:
        states = dict.fromkeys(MATRIX_CODES, "+")
        states.update({"OE-SY-33": "-", "DS-SY-08": access, "OE-SY-27": auth, "OE-SY-24": owner})
        return Agent(alias, platform, states, {}, None)

    report = replace(report, agents=[
        agent("A01", "Copilot Studio", "?", "?"), agent("A02", "Microsoft Foundry", "?", "?"),
        agent("A03", "Amazon Bedrock", "-", "제외", owner="-"),
    ])
    deck = Presentation(presentation_template_path())
    populate_system_deck(list(deck.slides), report, "고객")
    summary = footnote(deck, 7, 167335)
    assert "공개" in summary.split("\n")[1].split(" - ")[0] and "접근" not in summary.split(" - ")[0]
    assert "미확인 포함" in summary
    assert "미확인으로 표시" in footnote(deck, 7, 167975)
    assert "Copilot Studio ¹⁾" in "\n".join(s.text_frame.text for s in deck.slides[7].shapes if s.has_text_frame)
    exposure = footnote(deck, 9, 177579)
    assert "인증 미확인 2개" in exposure and "확인된 우선 점검 대상" in exposure



def test_system_deck_follows_approved_template_and_api_evidence(tmp_path: Path) -> None:
    workbook, output = tmp_path / "source.xlsx", tmp_path / "system.pptx"
    collected_workbook(workbook)
    write_presentation(workbook, output, DeckContext(customer="테스트 고객"))
    deck = Presentation(output)
    template = Presentation(presentation_template_path())
    assert len(deck.slides) == len(template.slides) == 15
    for slide, source in zip(deck.slides, template.slides, strict=True):
        assert slide.slide_layout.name == source.slide_layout.name
    text = deck_text(deck)
    assert not [word for word in FORBIDDEN if word in text]
    assert "MANUAL-QUOTE-MUST-NOT-APPEAR" not in text
    assert "테스트 고객" in text and "2026년 12월 18일" in text
    assert "DM-SY-01" in text and "3_SE 판정!U5:V5" in text
    cells = {shape.text_frame.text: shape for shape in deck.slides[3].shapes
             if shape.has_text_frame and re.fullmatch(r"\d\d", shape.text_frame.text)}
    assert len(cells) == 41
    assert str(cells["01"].fill.fore_color.rgb) == "C00000"
    assert str(cells["02"].fill.fore_color.rgb) == "D9D9D9"
    assert str(cells["05"].fill.fore_color.rgb) == "0070C0"
    with ZipFile(output) as package, ZipFile(presentation_template_path()) as source:
        assert not any(name.startswith("docMetadata/") for name in package.namelist())
        assert package.read("ppt/slideMasters/slideMaster1.xml") == source.read("ppt/slideMasters/slideMaster1.xml")


def test_system_deck_keeps_unchecked_items_unknown_without_manual_inputs(tmp_path: Path) -> None:
    output = tmp_path / "empty.pptx"
    write_presentation(TEMPLATE_WORKBOOK, output)
    deck = Presentation(output)
    text = deck_text(deck)
    assert "미확인" in text and not [word for word in FORBIDDEN if word in text]
    cells = [shape for shape in deck.slides[3].shapes if shape.has_text_frame and re.fullmatch(r"\d\d", shape.text_frame.text)]
    assert {str(cell.fill.fore_color.rgb) for cell in cells} == {"FFFFFF"}

def test_composites_only_join_verified_target_ids_and_keep_unknowns(tmp_path: Path) -> None:
    from openpyxl import load_workbook

    path = tmp_path / "source.xlsx"
    system_workbook(path)
    book = load_workbook(path)
    evidence = book.create_sheet(EVIDENCE)
    fields = book.create_sheet(FIELDS)
    evidence["A3"] = "플랫폼"
    fields["A3"] = "플랫폼"

    def row(code: str, agent: str, state: str, registered: bool = True) -> None:
        evidence.append(["P", "동일 이름", code, None, state, None, None, None,
                         "Agent 365 등록 패키지" if registered else "Azure AI 계정", None, None, agent])

    for agent in ("a", "b", "c"):
        row("DM-SY-01", agent, "충족")
        row("OE-SY-33", agent, "충족" if agent == "c" else "미충족")
        row("OE-SY-24", agent, "미충족" if agent == "a" else "충족")
    row("OE-SY-27", "b", "미충족", registered=False)
    row("OT-SY-39", "a", "충족")
    row("OT-SY-39", "b", "미충족")
    row("OT-SY-41", "b", "충족")
    row("DP-SY-23", "a", "충족")
    row("OE-SY-31", "entra-a", "미충족", registered=False)
    fields.append([None, None, None, "Agent365 등록", "agent_identity_id", "entra-a", "관측", None, None, None, "a"])
    book.save(path)

    report = read_system_report(path)
    _, _, exposure, policy, usage, _ = composites(report.agents)
    assert (exposure.yes, exposure.evaluated, exposure.unknown) == (("A01",), 2, 1)
    assert (policy.yes, policy.evaluated, policy.unknown) == (("A01",), 1, 0)
    assert (usage.yes, usage.evaluated, usage.unknown) == ((), 0, 1)
    assert report.export()["agent_matrix"][0]["identity_ref"] == f"{FIELDS}!E4:K4"
