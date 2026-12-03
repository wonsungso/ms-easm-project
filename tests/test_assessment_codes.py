from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest

from easm_agent.assessment_codes import (
    ASSESSMENT_REVISION,
    CURRENT_TO_LEGACY,
    LEGACY_TO_CURRENT,
    upgrade_criteria_codes,
)
from easm_agent.azure import EvidenceStore
from easm_agent.models import Collection, Finding, load_criteria
from easm_agent.provenance import digest
from easm_agent.report import load_result, write_reports
from easm_agent.report_evidence import read_report_evidence
from easm_agent.report_integrated import GRADES
from easm_agent.report_system_layout import canonical_workbook
from easm_agent.report_template import assessment_template_path

NOW = datetime(2026, 11, 17, tzinfo=UTC)
TENANT = "aa209080-1212-4242-ae09-9c2c626a4e9a"


def test_system_evidence_codes_use_one_continuous_se_sequence() -> None:
    expected = [
        f"{prefix}-SY-{number:02}"
        for prefix, start, end in (
            ("DM", 1, 4), ("DS", 5, 11), ("BI", 12, 19),
            ("DP", 20, 23), ("OE", 24, 34), ("OT", 35, 41),
        )
        for number in range(start, end + 1)
    ]
    config = load_criteria()
    assert list(config["items"]) == expected
    assert list(LEGACY_TO_CURRENT.values()) == expected
    assert {CURRENT_TO_LEGACY[code] for code in expected} == set(LEGACY_TO_CURRENT)
    assert Counter(code.split("-")[0] for code in expected) == dict(DM=4, DS=7, BI=8, DP=4, OE=11, OT=7)
    assert list(config["report_groups"]) == ["T1", "T2", "T3", "T4", "T5"]
    assert Counter(code for group in config["report_groups"].values() for code in group["codes"]) == Counter(expected)
    book = canonical_workbook(assessment_template_path())
    try:
        assert Counter(cell.value for cell in book[GRADES]["A"] if cell.value in expected) == Counter(expected)
    finally:
        book.close()


@pytest.mark.parametrize(
    "revision,first,second",
    [(None, "BI-SY-12", "BI-SY-08"), (7, "BI-SY-12", "BI-SY-08"), (8, "BI-SY-12", "OE-SY-30"),
     (9, "BI-SY-12", "OE-SY-30")],
)
def test_saved_result_preserves_scores_and_raw_evidence(
    tmp_path: Path, revision: int | None, first: str, second: str,
) -> None:
    codes = [first, second]
    criteria = {
        "items": {first: {"title": "first"}, second: {"title": "second"}},
        "report_items": {second: {"limit": "original description " + second}},
        "report_groups": {"T1": {"codes": codes}},
    }
    original_criteria_sha = digest(criteria)
    payload = {
        "schema_version": 1,
        "collection": {
            "facts": {} if revision is None else {"assessment_revision": revision},
            "agents": [{"se_codes": codes}],
            "assessment_provenance": {"criteria_snapshot": criteria, "criteria_sha256": original_criteria_sha},
        },
        "findings": [
            {"se_code": code, "level": "L3", "metric_value": 0.81 + i / 100, "evidence_refs": ["evidence:original"]}
            for i, code in enumerate(codes)
        ],
        "evidence": {"original": {"code": second}},
        "manifest": {"data_sha256": "source-manifest-digest"},
    }
    source = tmp_path / "raw-data-20261117T000000Z.json"
    original = json.dumps(payload)
    source.write_text(original, encoding="utf-8")
    result = load_result(tmp_path)
    assert source.read_text(encoding="utf-8") == original
    if revision == ASSESSMENT_REVISION:
        assert result == payload
        return
    expected = [LEGACY_TO_CURRENT[code] for code in codes]
    assert result["evidence"] == payload["evidence"]
    assert result["manifest"] == payload["manifest"]
    assert result["findings"] == [
        {**row, "se_code": code} for row, code in zip(payload["findings"], expected, strict=True)
    ]
    assert result["collection"]["agents"][0]["se_codes"] == expected
    provenance = result["collection"]["assessment_provenance"]
    assert provenance["criteria_snapshot"]["items"][expected[0]] == {"title": "first"}
    assert provenance["criteria_snapshot"]["report_items"][expected[1]] == criteria["report_items"][second]
    assert provenance["criteria_snapshot"]["report_groups"]["T1"]["codes"] == expected
    assert provenance["criteria_sha256"] == digest(provenance["criteria_snapshot"])
    assert result["provenance"]["legacy_source"] == {
        "assessment_revision": revision,
        "raw_file": source.name,
        "raw_file_sha256": sha256(original.encode()).hexdigest(),
        "findings_sha256": digest(payload["findings"]),
        "data_sha256": "source-manifest-digest",
        "criteria_sha256": original_criteria_sha,
    }


def test_upgrade_does_not_replace_invalid_snapshot_hash(tmp_path: Path) -> None:
    payload = {"schema_version": 1, "collection": {
        "facts": {"assessment_revision": 8},
        "assessment_provenance": {
            "criteria_snapshot": {"items": {"BI-SY-12": {"title": "modified"}}},
            "criteria_sha256": digest({"items": {"BI-SY-12": {"title": "original"}}}),
        },
    }}
    (tmp_path / "raw-data-20261117T000000Z.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="기준 사본과 해시"):
        load_result(tmp_path)


def test_standalone_criteria_uses_legacy_anchor_and_does_not_double_renumber() -> None:
    legacy = {
        "items": {"BI-SY-12": {"title": "second"}, "DS-SY-02": {"title": "first"}, "BI-SY-08": {"title": "other"}},
        "report_items": {"OE-SY-30": {"limit": "original OE-SY-30 description"}},
        "report_groups": {"T1": {"codes": ["BI-SY-08", "BI-SY-12"]}},
    }
    original = json.dumps(legacy)
    current = upgrade_criteria_codes(legacy)
    assert list(current["items"]) == ["DS-SY-05", "BI-SY-12", "BI-SY-16"]
    assert current["items"]["BI-SY-12"]["title"] == "other"
    assert current["report_items"]["OE-SY-31"]["limit"] == "original OE-SY-30 description"
    assert current["report_groups"]["T1"]["codes"] == ["BI-SY-12", "BI-SY-16"]
    assert json.dumps(legacy) == original
    assert upgrade_criteria_codes(current) == current


def test_packaging_legacy_results_preserves_raw_output_and_embedded_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from easm_agent import report

    evidence = {"code": "OE-SY-30"}
    identifier = digest(evidence)
    old_finding = Finding(
        se_code="OE-SY-30", scope="scope", level="L3", rationale="test", evidence_refs=["evidence:" + identifier],
    ).model_dump(mode="json")
    payload = {
        "schema_version": 1, "collection": {"collected_at": NOW.isoformat(), "facts": {"assessment_revision": 8}},
        "mode": "fixture", "findings": [old_finding], "evidence": {identifier: evidence},
    }
    source = tmp_path / "raw-data-20261117T000000Z.json"
    original = json.dumps(payload).encode()
    source.write_bytes(original)
    saved = load_result(tmp_path)

    def workbook_stub(data: Collection, findings: list[Finding], path: Path) -> None:
        path.write_bytes(b"workbook")

    def presentation_stub(workbook: Path, path: Path, context: report.DeckContext) -> None:
        path.write_bytes(b"presentation")

    monkeypatch.setattr(report, "write_workbook", workbook_stub)
    monkeypatch.setattr(report, "write_presentation", presentation_stub)
    workbook = write_reports(
        Collection.model_validate(saved["collection"]), [Finding.model_validate(row) for row in saved["findings"]],
        tmp_path, "fixture", new_run=False,
    )
    assert workbook.parent != tmp_path
    assert source.read_bytes() == original
    migrated = load_result(workbook.parent)
    assert migrated["collection"]["facts"]["assessment_revision"] == ASSESSMENT_REVISION
    assert migrated["findings"] == [{**old_finding, "se_code": "OE-SY-31"}]
    assert migrated["evidence"] == payload["evidence"]
    assert migrated["provenance"]["legacy_source"] == saved["provenance"]["legacy_source"]


@pytest.mark.parametrize(
    "revision,code,valid",
    [(None, "OE-SY-30", True), (None, "OE-SY-31", True), (8, "OE-SY-30", True), (9, "OE-SY-31", True),
     (8, "OE-SY-31", False), (9, "OE-SY-30", False)],
)
def test_report_evidence_ingestion_uses_dataset_type_and_preserves_input(
    tmp_path: Path, revision: int | None, code: str, valid: bool,
) -> None:
    source = tmp_path / "approved.json"
    payload = {
        "schema_version": 1, "source_type": "approved_report_evidence", "approved": True,
        "tenant_id": TENANT, "tenant_verified": True, "data_mode": "live", "exported_at": NOW.isoformat(),
        "datasets": [{
            "kind": "target_controls", "code": code, "scope": "tenant", "source_kind": "official_admin_read",
            "source_ref": "approved", "observed_at": NOW.isoformat(), "complete": True,
            "population_complete": True, "reason": None, "records": [{"subject": "agent-a", "value": True}],
        }],
    }
    if revision is not None:
        payload["assessment_revision"] = revision
    raw = json.dumps(payload).encode()
    source.write_bytes(raw)
    store = EvidenceStore(tmp_path, NOW)
    if not valid:
        with pytest.raises(ValueError):
            read_report_evidence(source, TENANT, NOW, store)
        assert not list(store.path.iterdir())
        assert source.read_bytes() == raw
        return
    collection = read_report_evidence(source, TENANT, NOW, store)
    dataset, = collection.report_evidence
    assert dataset.code == "OE-SY-31"
    ref, = dataset.evidence_refs
    response = json.loads(Path(ref).read_bytes())["response"]
    assert response["export"]["datasets"][0]["code"] == code
    assert response["input_sha256"] == sha256(raw).hexdigest()
    assert source.read_bytes() == raw


def test_unknown_revision_is_explicitly_rejected(tmp_path: Path) -> None:
    payload = {"schema_version": 1, "collection": {"facts": {"assessment_revision": 99}}}
    (tmp_path / "raw-data-20261117T000000Z.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="지원되지 않는 심사 기준 버전"):
        load_result(tmp_path)


def test_unknown_evidence_code_is_rejected_without_changing_the_file(tmp_path: Path) -> None:
    payload = {
        "schema_version": 1, "collection": {"facts": {"assessment_revision": ASSESSMENT_REVISION}},
        "findings": [{"se_code": "DM-XX-01", "level": "L3"}],
    }
    source = tmp_path / "raw-data-20261117T000000Z.json"
    original = json.dumps(payload)
    source.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError, match="알 수 없는 System Evidence 코드"):
        load_result(tmp_path)
    assert source.read_text(encoding="utf-8") == original
