from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook
from pptx import Presentation

from easm_agent.report_pptx import presentation_template_path, write_presentation
from easm_agent.report_system_data import (
    EVIDENCE,
    FIELDS,
    PLATFORMS,
    RAW,
    composites,
    read_system_report,
)
from easm_agent.report_system_pptx import TITLES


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


def test_default_system_deck_uses_api_evidence_instead_of_manual_overrides(tmp_path: Path) -> None:
    workbook, output = tmp_path / "source.xlsx", tmp_path / "system.pptx"
    system_workbook(workbook)
    write_presentation(workbook, output)
    deck = Presentation(output)
    assert len(deck.slides) == 15
    for slide, title in zip(deck.slides, TITLES, strict=True):
        assert title in [shape.text for shape in slide.shapes if shape.has_text_frame]
    with ZipFile(output) as package, ZipFile(presentation_template_path()) as template:
        notes = "\n".join(package.read(name).decode() for name in package.namelist()
                          if name.startswith("ppt/notesSlides/notesSlide") and name.endswith(".xml"))
        assert "MANUAL-QUOTE-MUST-NOT-APPEAR" not in notes
        assert "DM-SY-01 등록부: L5" in notes
        assert "DS-SY-05 DLP: 미확인" in notes and "permission_denied" in notes
        assert "3_SE 판정!U5:V5, 2_SE 원천데이터!F5:H5" in notes
        assert not any(name.startswith("docMetadata/") for name in package.namelist())
        assert package.read("ppt/slideMasters/slideMaster1.xml") == template.read("ppt/slideMasters/slideMaster1.xml")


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
