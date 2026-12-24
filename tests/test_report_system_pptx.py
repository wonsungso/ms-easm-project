from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Inches

from easm_agent import report_design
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
    book = load_workbook(workbook)
    evidence = book.create_sheet(EVIDENCE)
    evidence["A3"] = "플랫폼"
    for platform, target in (("Copilot Studio", "native-agent"), ("Azure", "account")):
        for code in ("DS-SY-08", "OE-SY-27"):
            evidence.append([platform, None, code, None, "충족", None, None, None, "원천 범위", None, None, target])
    book.save(workbook)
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
    assert "접근 · 인증은 개별 판정 보류 포함" in summary
    labels = "\n".join(s.text_frame.text for s in deck.slides[7].shapes if s.has_text_frame)
    assert "Copilot Studio\n×1 · 미충족 1 · 미연결" in labels
    assert "Foundry\n×1 · 미충족 1 · 계정 확인" in labels
    headline = footnote(deck, 7, 31839)
    assert headline.startswith("항목 결과를 Agent 단위로 결합하면 Amazon Bedrock 1개는 책임·신원 · 노출·접근 영역")
    assert "Copilot Studio 1개 · Foundry 1개는 노출·접근 영역에서 미충족이 함께 나타나" in headline
    assert "패키지 1개당 항목 수(보류·미대상 제외)" in footnote(deck, 7, 167975)
    assert "등록부 개별 연결 안 됨" in footnote(deck, 7, 167975)
    assert footnote(deck, 7, 165901) == footnote(deck, 7, 166015) == "-"
    assert footnote(deck, 7, 165788) == "0"
    assert f"{EVIDENCE}!C4:L4" in deck.slides[7].notes_slide.notes_text_frame.text
    exposure = footnote(deck, 9, 177579)
    assert "개별 결합 1개 · 별도 확인 범위 2개" in exposure
    assert footnote(deck, 9, 176550) == "개별 판정 보류 2개"



def test_access_links_keep_foundry_account_results_separate(tmp_path: Path) -> None:
    workbook = tmp_path / "source.xlsx"
    collected_workbook(workbook)
    book = load_workbook(workbook)
    evidence = book.create_sheet(EVIDENCE)
    fields = book.create_sheet(FIELDS)
    evidence["A3"] = fields["A3"] = "플랫폼"
    account = "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.CognitiveServices/accounts/acct"

    def evidence_row(platform, code, target, status, scope="원천 범위"):
        evidence.append([platform, None, code, None, status, None, None, None, scope, None, None, target])

    def field_rows(platform, source, target, values):
        for key, value in values.items():
            fields.append([platform, None, None, source, key, value, "관측", None, None, None, target])

    for platform, target in (("Microsoft Foundry", "foundry-pkg"), ("Copilot Studio", "copilot-pkg")):
        evidence_row(platform, "DM-SY-01", target, "충족", "Agent 365 등록 패키지")
    field_rows("Microsoft Foundry", "Agent365 등록", "foundry-pkg", {"agent_identity_id": "entra-foundry"})
    field_rows("Microsoft Foundry", "Agent", "agent", {
        "agent_name": "agent", "subscription_id": "sub", "resource_id": f"{account}/projects/project",
    })
    field_rows("Microsoft Entra", "Blueprint", "bp", {
        "blueprint_id": "bp", "tags": "agentName:agent\nprojectName:project\naccountName:acct\nsubscriptionId:sub",
    })
    field_rows("Microsoft Entra", "AgentID", "entra-foundry", {"identity_id": "entra-foundry", "blueprint_id": "bp"})
    field_rows("Copilot Studio", "Agent365 등록", "copilot-pkg", {"agent_identity_id": "entra-copilot"})
    field_rows("Copilot Studio", "Copilot Agent", "bot", {"entra_agent_id": "entra-copilot"})
    evidence_row("Azure", "OE-SY-27", account, "충족")
    evidence_row("Copilot Studio", "OE-SY-27", "bot", "미충족")
    book.save(workbook)
    book.close()

    agents = {agent.platform: agent for agent in read_system_report(workbook).agents}
    assert agents["Copilot Studio"].states["OE-SY-27"] == "-"
    foundry = agents["Microsoft Foundry"]
    assert foundry.account_states["OE-SY-27"] == "+"
    assert foundry.states["OE-SY-27"] == "?"
    assert len(foundry.access_refs) == 4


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
    assert footnote(deck, 2, 138650) == "등록 패키지 (기준 20개)"
    assert footnote(deck, 2, 138779) == "18개 항목"
    assert "L3 80% 이상~90% 미만 · L4 90% 이상~100% 미만" in footnote(deck, 2, 140564)
    assert footnote(deck, 10, 180225).startswith("미확인\n")
    cells = {shape.text_frame.text: shape for shape in deck.slides[3].shapes
             if shape.has_text_frame and re.fullmatch(r"\d\d", shape.text_frame.text)}
    assert len(cells) == 41
    assert str(cells["01"].fill.fore_color.rgb) == "B4282E"
    assert str(cells["02"].fill.fore_color.rgb) == "D5DEE4"
    assert str(cells["05"].fill.fore_color.rgb) == "007F86"
    with ZipFile(output) as package:
        assert not any(name.startswith("docMetadata/") for name in package.namelist())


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


def design_reference(path: Path) -> None:
    image = BytesIO()
    Image.new("RGB", (8, 8), "#007F86").save(image, "PNG")
    reference = Presentation()
    cover = reference.slides.add_slide(reference.slide_layouts[6])
    for box in ((7, 0, 3, 7), (0.8, 6.3, 1.8, 0.4), (3, 6.3, 1.2, 0.4)):
        cover.shapes.add_picture(image, *(Inches(v) for v in box))
    body = reference.slides.add_slide(reference.slide_layouts[6])
    body.shapes.add_textbox(Inches(0.5), Inches(7.1), Inches(3), Inches(0.2)).text = "참고 | 바닥글"
    reference.save(path)


@pytest.mark.parametrize(("brand", "customer", "footer", "pictures"), [
    (False, DeckContext().customer, "EASM 진단 프로젝트", 0),
    (True, DeckContext().customer, "참고 | 바닥글", 3),
    (True, "고객", "고객  |  EASM 진단 프로젝트", 3),
])
def test_report_design_is_always_applied_without_changing_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    brand: bool, customer: str, footer: str, pictures: int,
) -> None:
    workbook, plain, styled = tmp_path / "source.xlsx", tmp_path / "plain.pptx", tmp_path / "d.pptx"
    collected_workbook(workbook)
    if brand:
        design_reference(tmp_path / "reference.pptx")
        monkeypatch.setattr(report_design, "REFERENCE_PATH", tmp_path / "reference.pptx")
    write_presentation(workbook, styled, DeckContext(customer=customer))
    with monkeypatch.context() as patch:
        patch.setattr(report_design, "apply_design", lambda *_: None)
        write_presentation(workbook, plain, DeckContext(customer=customer))

    before, after = Presentation(plain), Presentation(styled)

    def slide_text(slide) -> list[str]:
        return [node.text for node in slide._element.iter(qn("a:t")) if node.text]

    assert after.slide_width > before.slide_width
    for old, new in zip(before.slides, after.slides, strict=True):
        assert slide_text(new) == [t for t in slide_text(old) if t.strip() != "/\xa0\xa010"]
        assert old.has_notes_slide == new.has_notes_slide
        if old.has_notes_slide:
            assert new.notes_slide.notes_text_frame.text == old.notes_slide.notes_text_frame.text
    fonts = {node.get("typeface") for slide in after.slides
             for node in slide._element.iter(qn("a:latin"), qn("a:ea"))}
    assert fonts == {"Arial"}
    layout = after.slides[1].slide_layout
    assert footer in [s.text_frame.text for s in layout.shapes if s.has_text_frame]
    cover_pictures = [s for s in after.slides[0].shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
    assert len(cover_pictures) == pictures
