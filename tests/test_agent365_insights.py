from datetime import UTC, datetime, timedelta

import pytest

from easm_agent.agent365_insights import (
    PORTAL_URL,
    catalog_changes,
    connection_groups,
    read_catalog_snapshot,
    read_connections,
    save_catalog_snapshot,
    source_duplicates,
)
from easm_agent.azure import EvidenceStore
from easm_agent.models import Agent365Package, Collection, ConnectedAgentMetadata

NOW = datetime(2026, 11, 27, tzinfo=UTC)


def snapshot(packages):
    return Collection(collected_at=NOW, agent365_packages=packages, facts={
        "agent365_tenant_id": "test-tenant", "agent365_registry_complete": True,
    })


def package(identifier, source="a", connection="b"):
    return Agent365Package(package_id=identifier, platform="AmazonBedrock", version="1",
                           evidence_refs=["api-" + identifier],
                           connected_metadata=ConnectedAgentMetadata(
                               source_agent_id_sha256=source * 64, connection_id_sha256=connection * 64))


def test_source_duplicates_cross_connections_and_unknown_identity_counts():
    data = snapshot([package("one"), package("two", connection="c"), package("three", source="d")])
    assert len(source_duplicates(data)) == 1
    assert len(source_duplicates(data)[0]["connection_ids_sha256"]) == 2
    groups = connection_groups(data)
    assert groups[0]["registered_packages"] == 2 and groups[0]["unique_source_ids"] == 2
    data.agent365_packages[0].connected_metadata.source_agent_id_sha256 = None
    assert connection_groups(data)[0]["unique_source_ids"] is None


def test_snapshot_diff_distinguishes_configuration_and_observation_changes():
    previous = snapshot([package("same"), package("gone")])
    current = snapshot([package("same"), package("new")])
    current.facts["agent365_collected_at"] = (NOW + timedelta(seconds=1)).isoformat()
    current.agent365_packages[0].version = "2"
    current.agent365_packages[0].connected_metadata.region = "ap-northeast-1"
    result = catalog_changes(current, previous)
    assert result["status"] == "compared"
    assert {row["kind"] for row in result["changes"]} == {
        "added_to_catalog", "absent_from_catalog", "field_changed", "field_observation_changed",
    }
    current.facts["agent365_registry_complete"] = False
    assert catalog_changes(current, previous)["status"] == "not_comparable"
    current.facts["agent365_registry_complete"] = True
    current.facts["agent365_tenant_id"] = "another-tenant"
    assert catalog_changes(current, previous)["status"] == "not_comparable"


def test_connection_screen_evidence_checks_tenant_time_and_never_becomes_api_evidence(tmp_path):
    import json

    payload = {
        "schema_version": 1, "source_type": "official_admin_portal_read", "approved": True,
        "tenant_verified": True, "tenant_id": "test-tenant", "observed_at": NOW.isoformat(),
        "source_url": PORTAL_URL, "connections": [{
            "platform": "AmazonBedrock", "connection_label_sha256": "a" * 64,
            "status": "Healthy", "synchronized_count": 2,
        }],
    }
    path = tmp_path / "connections.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    store = EvidenceStore(tmp_path / "evidence", NOW)
    assert read_connections(path, "test-tenant", store, NOW)[0]["collection_method"] == "△"
    with pytest.raises(ValueError, match="테넌트"):
        read_connections(path, "other", store, NOW)
    with pytest.raises(ValueError, match="24시간"):
        read_connections(path, "test-tenant", store, NOW + timedelta(days=2))


def test_registry_baseline_survives_deleted_output_and_excludes_content(tmp_path):
    import json
    from pathlib import Path

    tenant = "11111111-1111-4111-8111-111111111111"
    previous = snapshot([package("one")])
    previous.facts.update(agent365_tenant_id=tenant, agent365_collected_at=NOW.isoformat())
    previous.agent365_packages[0].evidence_refs = ["original-api-reference"]
    previous.agent365_packages[0].display_name = "private-person@example.com"
    directory = tmp_path / "registry-snapshots"
    assert save_catalog_snapshot(directory, previous)
    output = tmp_path / "raw-data.json"
    output.write_text("old report", encoding="utf-8")
    output.unlink()
    store = EvidenceStore(tmp_path / "evidence", NOW + timedelta(days=1))
    retained = read_catalog_snapshot(directory, tenant, store)
    assert retained is not None and retained.agent365_packages[0].display_name is None
    assert "private-person@example.com" not in next(directory.glob("*.json")).read_text(encoding="utf-8")
    assert read_catalog_snapshot(directory, "22222222-2222-4222-8222-222222222222", store) is None
    current = snapshot([package("one")])
    current.facts.update(agent365_tenant_id=tenant, agent365_collected_at=(NOW + timedelta(days=1)).isoformat())
    current.agent365_packages[0].evidence_refs = ["current-api-reference"]
    comparison = catalog_changes(current, retained)
    assert comparison["status"] == "compared" and comparison["previous_observed_at"] == NOW.isoformat()
    historical = json.loads(Path(retained.agent365_packages[0].evidence_refs[0]).read_text(encoding="utf-8"))
    assert historical["response"]["source_kind"] == "retained_api_catalog_snapshot"


def test_partial_registry_never_replaces_complete_baseline(tmp_path):
    tenant = "11111111-1111-4111-8111-111111111111"
    data = snapshot([package("one")])
    data.facts.update(agent365_tenant_id=tenant, agent365_collected_at=NOW.isoformat())
    data.agent365_packages[0].evidence_refs = ["api-reference"]
    assert save_catalog_snapshot(tmp_path, data)
    path = next(tmp_path.glob("*.json"))
    before = path.read_bytes()
    data.facts["agent365_registry_complete"] = False
    assert save_catalog_snapshot(tmp_path, data) is False
    assert path.read_bytes() == before


@pytest.mark.parametrize("offset", [0, 1])
def test_snapshot_comparison_requires_ordered_observations_and_both_api_proofs(offset):
    previous = snapshot([package("same")])
    current = snapshot([package("same")])
    previous.facts["agent365_collected_at"] = (NOW + timedelta(seconds=offset)).isoformat()
    assert catalog_changes(current, previous)["status"] == "not_comparable"
    previous.facts["agent365_collected_at"] = (NOW - timedelta(seconds=1)).isoformat()
    previous.agent365_packages[0].evidence_refs = []
    assert catalog_changes(current, previous)["status"] == "not_comparable"


def test_agent365_bedrock_observability_reflected_in_connection_groups_and_inventory() -> None:
    from easm_agent.report_agent_inventory import agent_report_records

    data = Collection(
        collected_at=NOW,
        agent365_packages=[Agent365Package(
            package_id="pkg-bedrock-1",
            display_name="EasmSeoulSample",
            platform="AmazonBedrock",
            version="3",
            owner_count=0,
            total_sessions_30d=5,
            exception_count_30d=1.0,
            total_run_time_hours_30d=0.25,
            active_users_30d=0,
            detail_read_completed=True,
            evidence_refs=["ev:list"],
            detail_evidence_refs=["ev:detail"],
            connected_metadata=ConnectedAgentMetadata(
                model_identifier="apac.amazon.nova-lite-v1:0",
                region="ap-northeast-2",
                source_agent_id_sha256="a" * 64,
                connection_id_sha256="b" * 64,
                published_status="Published",
                source_status="Active",
                agent_subtype="AWS.AgentCore.Harness",
                origin_store="BedrockAgentCore",
                identifiers_sha256={"mac.agentId": "a" * 64, "mac.awsAccountId": "c" * 64},
                content_presence={"Instructions_present": True, "Guardrail_present": True},
            ),
        )],
        facts={
            "agent365_registry_complete": True,
            "agent365_connection_observations": [{
                "platform": "AmazonBedrock",
                "regions": ["ap-northeast-2"],
                "observability_enabled": True,
                "evidence_refs": ["ev:portal"],
            }],
        },
    )
    groups = connection_groups(data)
    assert len(groups) == 1
    assert groups[0]["observability_telemetry_packages"] == 1
    assert groups[0]["sessions_30d_packages"] == 1
    assert groups[0]["exceptions_30d_packages"] == 1
    assert groups[0]["total_sessions_30d"] == 5
    assert groups[0]["total_run_time_hours_30d"] == 0.25

    records = agent_report_records(data)
    assert len(records) == 1
    basis = records[0].lifecycle_basis
    assert "Agent 365 Observability(30일): 세션 5건, 예외 1, 실행시간 0.25h, 활성사용자 0명" in basis
    assert "Agent 365 연결 Observability: 활성화" in basis
    assert "가드레일" in basis
    assert "ev:portal" in records[0].evidence_refs

