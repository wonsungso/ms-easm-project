from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from easm_agent.models import AdminEvidenceExport, AdminReadResult, Settings
from scripts.collect_assessment import output_files, retain_admin_sources, run_collection

TENANT = "00000000-0000-4000-8000-000000000001"
CLIENT = "00000000-0000-4000-8000-000000000002"
PRINCIPAL = "00000000-0000-4000-8000-000000000003"
NOW = datetime(2026, 11, 29, tzinfo=UTC)


def test_output_cleanup_refuses_open_office_documents(tmp_path: Path) -> None:
    run = tmp_path / "20261129T000000000000Z"
    run.mkdir()
    report = run / "report.xlsx"
    report.write_bytes(b"report")
    lock = run / "~$report.xlsx"
    lock.write_bytes(b"lock")
    with pytest.raises(ValueError, match="열려 있습니다"):
        output_files(tmp_path)
    assert report.is_file() and lock.is_file()


def test_fresh_admin_reads_replace_overlaps_without_rewriting_original_evidence(tmp_path: Path) -> None:
    reads = [AdminReadResult(
        source=source, command="command", module_version="2.0.220", scope="tenant",
        completed=False, observed_at=NOW, object_count=None, reason="feature_unavailable", detail="unavailable",
    ) for source in ("powerplatform.environments", "powerplatform.environment_roles", "powerplatform.dlp_policies")]
    original = tmp_path / "original.json"
    original.write_text(AdminEvidenceExport(
        schema_version=1, source_type="official_admin_read", tenant_id=TENANT,
        tenant_verified=True, exported_at=NOW, reads=reads,
    ).model_dump_json(), encoding="utf-8")
    before = original.read_bytes()
    files = retain_admin_sources([original], tmp_path)
    retained = AdminEvidenceExport.model_validate_json(files[0].read_text(encoding="utf-8"))
    assert [read.source for read in retained.reads] == ["powerplatform.environment_roles"]
    assert retained.exported_at == NOW
    assert original.read_bytes() == before


@pytest.mark.parametrize("collection_status", [0, 1])
@pytest.mark.parametrize("configured_retry", [False, True])
def test_unified_collection_uses_existing_certificate_and_cleans_only_after_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, collection_status: int, configured_retry: bool,
) -> None:
    setup = tmp_path / "setup.json"
    setup.write_text(json.dumps({"tenant_id": TENANT, "client_id": CLIENT, "principal_id": PRINCIPAL}), encoding="utf-8")
    output = tmp_path / "output"
    old = output / "20261128T000000000000Z"
    old.mkdir(parents=True)
    old_source = old / "raw-data-20261128T000000000000Z.json"
    old_source.write_text("old", encoding="utf-8")
    old_book = old / "report-old.xlsx"
    old_book.write_bytes(b"old workbook")
    new = output / "20261129T000000000000Z"
    new.mkdir()
    new_source = new / "raw-data-20261129T000000000000Z.json"
    new_source.write_text("new", encoding="utf-8")
    report = new / "report.xlsx"
    report.write_bytes(b"new workbook")
    result = {"collection": {"facts": {}}, "manifest": {"files": [{
        "path": report.name, "sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
    }]}}
    args = argparse.Namespace(
        setup_file=setup, config=tmp_path / "config.yaml", output_dir=output,
        certificate_path=tmp_path / "existing.pem", temporary_certificate=False, clean_output=True,
        evaluation_client_id=None, evaluation_cli=None, evaluation_project=None,
        conditional_access_client_id=None,
        skip_agent365=False, criteria=None,
    )
    monkeypatch.setenv("AZURE_CLIENT_CERTIFICATE_PASSWORD", "fixture-password")
    monkeypatch.setenv("AZURE_CLIENT_SECRET", "fixture-secret")
    runner = Mock(return_value=collection_status)
    cli = Mock()
    cli.run.return_value = {"tenantId": TENANT}
    certificate = MagicMock()
    settings = Settings(
        evaluation_cli=tmp_path / "msagent.exe" if configured_retry else None,
        evaluation_project=tmp_path / "connected-project" if configured_retry else None,
    )
    reader_client = "00000000-0000-4000-8000-000000000004"
    if configured_retry:
        reader_path = tmp_path / ".easm-agent" / "report-reader.json"
        reader_path.parent.mkdir(parents=True)
        reader_path.write_text(json.dumps({
            "tenant_id": TENANT, "conditional_access_client_id": reader_client,
        }), encoding="utf-8")
    with patch("scripts.collect_assessment.AzureCLI", return_value=cli), patch(
        "scripts.collect_assessment.load_settings", return_value=settings,
    ), patch("scripts.collect_assessment.export_admin_evidence", return_value={
        "admin_evidence_files": ["fresh-env.json", "fresh-dlp.json"],
        "copilot_inventory_files": ["fresh-copilot.json"],
    }) as export, patch("scripts.collect_assessment.CertificateCredential", return_value=certificate), patch(
        "scripts.collect_assessment.verify_identity",
    ), patch("scripts.collect_assessment.TemporaryCertificate") as temporary, patch(
        "scripts.collect_assessment.latest_raw", side_effect=[old_source, new_source],
    ), patch("scripts.collect_assessment.load_result", return_value=result):
        if collection_status == 0:
            assert run_collection(args, tmp_path, runner) == 0
            assert not old_source.exists() and not old_book.exists()
        else:
            with pytest.raises(RuntimeError, match="진단 SP 수집 실패"):
                run_collection(args, tmp_path, runner)
            assert old_source.is_file() and old_book.is_file()
    temporary.assert_not_called()
    command, environment = runner.call_args.args
    assert command[:3] == ["-m", "easm_agent.cli", "collect"]
    assert environment["AZURE_CLIENT_ID"] == CLIENT
    assert "AZURE_CLIENT_SECRET" not in environment
    config = json.loads(Path(command[command.index("--config") + 1]).read_text(encoding="utf-8"))
    assert config["expected_principal_id"] == PRINCIPAL and config["agent365_registry"] is True
    assert config["admin_evidence_files"] == ["fresh-env.json", "fresh-dlp.json"]
    assert export.call_args.kwargs["evaluation_cli"] == settings.evaluation_cli
    assert export.call_args.kwargs["evaluation_project"] == settings.evaluation_project
    assert export.call_args.kwargs["conditional_access_client_id"] == (reader_client if configured_retry else None)
    reloaded = Settings.model_validate(config)
    assert reloaded.evaluation_cli == settings.evaluation_cli
    assert reloaded.evaluation_project == settings.evaluation_project
