from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from easm_agent.azure import AccessError, EvidenceStore
from easm_agent.collect_admin_evidence import PURVIEW_LICENSE_URL, read_admin_evidence
from easm_agent.models import AdminEvidenceExport, AdminReadResult, Settings
from easm_agent.report_integrated import license_checks
from scripts.collect_assessment import (
    collection_progress,
    export_admin_evidence,
    output_files,
    retain_admin_sources,
    run_collection,
)
from scripts.export_purview_license import export_purview_license

TENANT = "00000000-0000-4000-8000-000000000001"
CLIENT = "00000000-0000-4000-8000-000000000002"
PRINCIPAL = "00000000-0000-4000-8000-000000000003"
NOW = datetime(2026, 11, 29, tzinfo=UTC)


@pytest.mark.parametrize("fails", [False, True])
def test_progress_reports_elapsed_time_and_stops_on_exit(
    capsys: pytest.CaptureFixture[str], fails: bool,
) -> None:
    signal = Mock()
    signal.wait.side_effect = [False, True]
    with patch("scripts.collect_assessment.Event", return_value=signal), patch(
        "scripts.collect_assessment.monotonic", side_effect=[100, 115],
    ):
        if fails:
            with pytest.raises(RuntimeError, match="read failed"), collection_progress():
                raise RuntimeError("read failed")
        else:
            with collection_progress():
                pass
    signal.set.assert_called_once_with()
    assert signal.wait.call_args_list[0].args == (15,)
    text = capsys.readouterr().out
    assert "실행 중" in text
    assert "경과 15초" in text
    assert "완료" not in text


def test_local_evaluation_reader_rejects_another_tenant_before_exports(tmp_path: Path) -> None:
    setup = tmp_path / "setup.json"
    setup.write_text(json.dumps({
        "tenant_id": TENANT, "client_id": CLIENT, "principal_id": PRINCIPAL,
    }), encoding="utf-8")
    local = tmp_path / ".easm-agent" / "copilot-evaluation-reader.json"
    local.parent.mkdir()
    local.write_text(json.dumps({
        "tenant_id": "00000000-0000-4000-8000-000000000099", "evaluation_client_id": CLIENT,
    }), encoding="utf-8")
    args = argparse.Namespace(
        setup_file=setup, temporary_certificate=False, certificate_path=None,
        config=tmp_path / "config.yaml", evaluation_client_id=None,
    )
    with patch("scripts.collect_assessment.AzureCLI") as cli, patch(
        "scripts.collect_assessment.load_settings", return_value=Settings(),
    ), patch("scripts.collect_assessment.export_admin_evidence") as export:
        cli.return_value.run.return_value = {"tenantId": TENANT}
        with pytest.raises(ValueError, match="평가 읽기 앱의 테넌트"):
            run_collection(args, root=tmp_path)
    export.assert_not_called()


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


@pytest.mark.parametrize("fresh_source", ["powerplatform.dlp_policies", "microsoft365.purview_audit_license"])
def test_fresh_admin_reads_replace_overlaps_without_rewriting_original_evidence(
    tmp_path: Path, fresh_source: str,
) -> None:
    reads = [AdminReadResult(
        source=source, command="command", module_version="2.0.220", scope="tenant",
        completed=False, observed_at=NOW, object_count=None, reason="feature_unavailable", detail="unavailable",
    ) for source in ("powerplatform.environments", "powerplatform.environment_roles", fresh_source)]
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


@pytest.mark.parametrize(("sku_status", "plan_status", "expected"), [
    ("Enabled", "Success", "Y"),
    ("Suspended", "Success", None),
    ("Enabled", "PendingActivation", None),
    ("denied", "Success", None),
])
def test_purview_license_only_uses_confirmed_audit_premium(
    tmp_path: Path, sku_status: str, plan_status: str, expected: str | None,
) -> None:
    rows = [
        {"capabilityStatus": "Enabled", "servicePlans": [
            {"servicePlanName": "UNRELATED_PLAN", "provisioningStatus": "Success"},
        ]},
        {"capabilityStatus": sku_status, "servicePlans": [
            {"servicePlanName": "M365_ADVANCED_AUDITING", "provisioningStatus": plan_status},
        ]},
    ]
    with patch("scripts.export_purview_license.ReaderHTTP") as reader, patch(
        "scripts.export_purview_license.DelegatedReaderCredential", return_value=Mock(verified=True),
    ):
        graph = reader.return_value.list_graph
        if sku_status == "denied":
            graph.side_effect = AccessError("permission_denied", "HTTP 403")
        else:
            graph.return_value = rows
        export = export_purview_license(TENANT, Mock())
    graph.assert_called_once_with(PURVIEW_LICENSE_URL)
    target = tmp_path / "purview-license.json"
    payload = export.model_dump_json()
    assert "UNRELATED_PLAN" not in payload
    target.write_text(payload, encoding="utf-8")
    data = read_admin_evidence(target, TENANT, datetime.now(UTC), EvidenceStore(tmp_path, NOW))
    assert license_checks(data, [])[28] == expected
    read = data.admin_evidence[0]
    if sku_status == "denied":
        assert read.reason == "permission_denied" and read.object_count is None
    else:
        assert read.completed and read.object_count == int(expected == "Y")


@pytest.mark.parametrize("collection_status", [0, 1, 2])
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
        skip_agent365=False, criteria=None, report_cost_history=configured_retry, require_complete=False,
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
        report_evidence_files=[tmp_path / "intake.json"],
    )
    reader_client = "00000000-0000-4000-8000-000000000004"
    evaluation_reader_client = "00000000-0000-4000-8000-000000000005"
    if configured_retry:
        reader_path = tmp_path / ".easm-agent" / "report-reader.json"
        reader_path.parent.mkdir(parents=True)
        reader_path.write_text(json.dumps({
            "tenant_id": TENANT, "conditional_access_client_id": reader_client,
        }), encoding="utf-8")
        reader_path.with_name("copilot-evaluation-reader.json").write_text(json.dumps({
            "tenant_id": TENANT, "evaluation_client_id": evaluation_reader_client,
        }), encoding="utf-8")
    with patch("scripts.collect_assessment.AzureCLI", return_value=cli), patch(
        "scripts.collect_assessment.load_settings", return_value=settings,
    ), patch("scripts.collect_assessment.export_admin_evidence", return_value={
        "admin_evidence_files": ["fresh-env.json", "fresh-dlp.json"],
        "copilot_inventory_files": ["fresh-copilot.json"],
        "report_evidence_files": ["fresh-conditional-access.json"],
    }) as export, patch("scripts.collect_assessment.CertificateCredential", return_value=certificate), patch(
        "scripts.collect_assessment.verify_identity",
    ), patch("scripts.collect_assessment.TemporaryCertificate") as temporary, patch(
        "scripts.collect_assessment.latest_raw", side_effect=[old_source, new_source],
    ), patch("scripts.collect_assessment.load_result", return_value=result):
        if collection_status == 0:
            assert run_collection(args, tmp_path, runner) == 0
            assert not old_source.exists() and not old_book.exists()
        elif collection_status == 2:
            assert run_collection(args, tmp_path, runner) == 2
            assert old_source.is_file() and old_book.is_file()
        else:
            with pytest.raises(RuntimeError, match="진단 SP 수집 실패"):
                run_collection(args, tmp_path, runner)
            assert old_source.is_file() and old_book.is_file()
    temporary.assert_not_called()
    command, environment = runner.call_args.args
    assert command[:3] == ["-m", "easm_agent.cli", "collect"]
    assert ("--report-cost-history" in command) is configured_retry
    assert environment["AZURE_CLIENT_ID"] == CLIENT
    assert "AZURE_CLIENT_SECRET" not in environment
    config = json.loads(Path(command[command.index("--config") + 1]).read_text(encoding="utf-8"))
    assert config["expected_principal_id"] == PRINCIPAL and config["agent365_registry"] is True
    assert config["admin_evidence_files"] == ["fresh-env.json", "fresh-dlp.json"]
    assert config["report_evidence_files"] == [str(tmp_path / "intake.json"), "fresh-conditional-access.json"]
    assert export.call_args.kwargs["evaluation_cli"] == settings.evaluation_cli
    assert export.call_args.kwargs["evaluation_project"] == settings.evaluation_project
    assert export.call_args.kwargs["conditional_access_client_id"] == (reader_client if configured_retry else None)
    assert export.call_args.kwargs["evaluation_client_id"] == (evaluation_reader_client if configured_retry else None)
    reloaded = Settings.model_validate(config)
    assert reloaded.evaluation_cli == settings.evaluation_cli
    assert reloaded.evaluation_project == settings.evaluation_project
    assert reloaded.evaluation_client_id == (evaluation_reader_client if configured_retry else None)


def test_complete_mode_stops_on_failed_copilot_read(tmp_path: Path) -> None:
    def run(command: list[str], environment: dict[str, str] | None) -> int:
        Path(command[command.index("--output") + 1]).write_text("{}", encoding="utf-8")
        return 2

    runner = Mock(side_effect=run)
    with pytest.raises(RuntimeError, match="Copilot.*진단 SP 수집은 시작하지 않았습니다"):
        export_admin_evidence(tmp_path, TENANT, tmp_path, runner, require_complete=True)
    runner.assert_called_once()


@pytest.mark.parametrize(("evaluation_client", "has_cost_history", "status", "published"), [
    (None, True, 0, False),
    (CLIENT, True, 2, False),
    (CLIENT, False, 0, False),
    (CLIENT, True, 0, True),
])
def test_complete_mode_only_publishes_verified_full_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, evaluation_client: str | None,
    has_cost_history: bool, status: int, published: bool,
) -> None:
    setup = tmp_path / "setup.json"
    setup.write_text(json.dumps({"tenant_id": TENANT, "principal_id": PRINCIPAL, "client_id": CLIENT}), encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()
    existing = output / "previous.xlsx"
    existing.write_bytes(b"previous")
    stamp = "20261129T000000000000Z"
    name = f"raw-data-{stamp}.json"
    args = argparse.Namespace(
        setup_file=setup, config=tmp_path / "config.yaml", output_dir=output,
        certificate_path=tmp_path / "diagnostic.pem", temporary_certificate=False,
        clean_output=True, evaluation_client_id=evaluation_client, conditional_access_client_id=CLIENT,
        evaluation_cli=None, evaluation_project=None, skip_agent365=False, criteria=None,
        report_cost_history=False, require_complete=True,
    )
    monkeypatch.setenv("AZURE_CLIENT_CERTIFICATE_PASSWORD", "")

    def run(command: list[str], environment: dict[str, str] | None) -> int:
        assert "--report-cost-history" in command
        staging = Path(command[command.index("--output-dir") + 1]) / stamp
        assert staging.is_relative_to(tmp_path / ".easm-agent") and not staging.is_relative_to(output)
        staging.mkdir(parents=True)
        (staging / "report.xlsx").write_bytes(b"report")
        (staging / name).write_text(json.dumps({
            "schema_version": 1,
            "collection": {
                "facts": {}, "subscriptions": [TENANT], "completed_subscriptions": [TENANT],
                "issues": [{"collector": "agent365", "reason": "permission_denied"}] if status else [],
                "report_evidence": [{"kind": "cost_history", "complete": True}] if has_cost_history else [],
            },
            "manifest": {"files": [{"path": "report.xlsx", "sha256": hashlib.sha256(b"report").hexdigest()}]},
        }), encoding="utf-8")
        return status

    runner = Mock(side_effect=run)
    with patch("scripts.collect_assessment.AzureCLI") as cli, patch(
        "scripts.collect_assessment.load_settings", return_value=Settings(),
    ), patch("scripts.collect_assessment.export_admin_evidence", return_value={}) as export, patch(
        "scripts.collect_assessment.CertificateCredential",
    ), patch("scripts.collect_assessment.verify_identity"):
        cli.return_value.run.return_value = {"tenantId": TENANT}
        if evaluation_client is None:
            with pytest.raises(ValueError, match="위임 읽기 앱이 모두 필요"):
                run_collection(args, tmp_path, runner)
            export.assert_not_called()
            runner.assert_not_called()
        else:
            assert run_collection(args, tmp_path, runner) == (0 if published else 2)
            assert bool(list((tmp_path / ".easm-agent").rglob(name))) is not published
    assert (output / stamp / name).is_file() is published
    assert existing.is_file() is not published
