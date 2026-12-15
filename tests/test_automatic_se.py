from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from easm_agent.evaluation import evaluate
from easm_agent.models import (
    Agent365Package,
    BooleanControlEvidence,
    BooleanControlRecord,
    Collection,
    ConnectedAgentMetadata,
    EntraAgentIdentity,
    EntraBlueprint,
    FieldStatus,
    Finding,
    load_criteria,
)
from easm_agent.report_evidence import supplemental_metrics

NOW = datetime(2026, 12, 3, tzinfo=UTC)
EXTERNAL_CODES = ("DM-SY-02", "DS-SY-11", "DP-SY-21", "DP-SY-22", "OE-SY-34")
TELEMETRY = {
    "OE-SY-32": "active_users_30d",
    "OT-SY-39": "total_sessions_30d",
    "OT-SY-40": "exception_count_30d",
    "OT-SY-41": "active_users_30d",
}


@pytest.fixture
def catalog() -> Collection:
    bedrock = Agent365Package(
        package_id="bedrock", platform="AmazonBedrock", element_types=["AgentMetadatas"], version="1.0",
        display_name="Test Bedrock", available_to="allowedForSome", is_blocked=False, category_count=0,
        governance="PromptAgent", agent_identity_id="11111111-1111-1111-1111-111111111111",
        active_users_30d=1, total_sessions_30d=2, total_run_time_hours_30d=0, exception_count_30d=0,
        evidence_refs=["catalog"], detail_evidence_refs=["bedrock-detail"], detail_read_completed=True,
        detail_field_inventory=dict.fromkeys(("displayName", "elementTypes", "availableTo", "version"), "present"),
        connected_metadata=ConnectedAgentMetadata(
            source_agent_id_sha256="a" * 64, connection_id_sha256="b" * 64,
            created_at=NOW - timedelta(days=2), modified_at=NOW - timedelta(days=1), published_status="Published",
            agent_subtype="AgentRuntime", identifiers_sha256={"mac.agentRuntimeId": "c" * 64},
        ),
    )
    snowflake = bedrock.model_copy(deep=True, update={
        "package_id": "snowflake", "platform": "SnowflakeAI", "available_to": "allowedForNone",
        "detail_evidence_refs": ["snowflake-detail"],
        "connected_metadata": bedrock.connected_metadata.model_copy(update={
            "published_status": "Draft", "agent_subtype": None,
            "identifiers_sha256": {
                "mac.engineId": "d" * 64, "mac.snowflakeDatabase": "e" * 64, "mac.snowflakeSchema": "f" * 64,
            },
        }),
    })
    ms = bedrock.model_copy(deep=True, update={
        "package_id": "native", "platform": "Foundry", "available_to": "allowedForAll",
        "detail_evidence_refs": ["native-detail"], "connected_metadata": ConnectedAgentMetadata(),
    })
    tool = bedrock.model_copy(update={"package_id": "tool", "element_types": ["AgentSkills"]})
    catalog_tool = Agent365Package(
        package_id="cat-tool", platform="Not Available", catalog_tool_types=["AgentConnectors"],
        available_to="allowedForSome", is_blocked=False, evidence_refs=["catalog-tools"],
    )
    return Collection(
        collected_at=NOW,
        agent365_packages=[bedrock, snowflake, ms, tool],
        agent365_tools=[catalog_tool],
        facts={"agent365_registry_complete": True, "agent365_collected_at": NOW.isoformat()},
    )


def findings(data: Collection, criteria: dict[str, Any] | None = None) -> dict[str, Finding]:
    return {row.se_code: row for row in evaluate(data, criteria or load_criteria(), {})}


def test_automatic_se_uses_external_scope_and_preserves_known_zero(catalog: Collection) -> None:
    rows = findings(catalog)
    assert len(rows) == 41
    for code in EXTERNAL_CODES:
        row = rows[code]
        assert row.classification == "graded"
        assert row.measurement and row.measurement.denominator == 2
        assert row.measurement.numerator == 2
        assert [x.status for x in row.measurement.targets[2:]] == ["excluded", "excluded"]
    for code in ("DM-SY-04", "DP-SY-23", *TELEMETRY):
        assert rows[code].measurement and rows[code].measurement.denominator == 3
        assert rows[code].metric_value == 1
    assert rows["BI-SY-19"].measurement and rows["BI-SY-19"].measurement.denominator == 1
    assert rows["BI-SY-19"].metric_value == 1
    assert rows["DM-SY-03"].level == "L1" and rows["DM-SY-03"].metric_value == 0
    assert rows["OE-SY-33"].metric_value == pytest.approx(2 / 3)
    assert rows["BI-SY-12"].measurement
    assert rows["BI-SY-12"].measurement.targets[1].status == "compliant"  # Known Draft is a recorded lifecycle state.


def test_duplicate_is_scoped_to_provider_and_connection_and_unknown_key_is_not_unique(catalog: Collection) -> None:
    bedrock = catalog.agent365_packages[0]
    duplicate = bedrock.model_copy(deep=True, update={"package_id": "duplicate"})
    other_connection = bedrock.model_copy(deep=True, update={"package_id": "other-connection"})
    other_connection.connected_metadata.connection_id_sha256 = "0" * 64
    catalog.agent365_packages.extend([duplicate, other_connection])
    row = findings(catalog)["DP-SY-21"]
    assert row.metric_value == .5 and row.measurement
    assert {x.subject: x.status for x in row.measurement.targets} == {
        "bedrock": "non_compliant", "duplicate": "non_compliant", "snowflake": "compliant",
        "other-connection": "compliant", "native": "excluded", "tool": "excluded",
    }

    duplicate.connected_metadata.source_agent_id_sha256 = "not-a-digest"
    row = findings(catalog)["DP-SY-21"]
    assert row.level == "N/A" and row.measurement and row.measurement.denominator is None
    assert row.measurement.targets[-2].status == "unknown"
    assert row.measurement.targets[-2].contribution is None


@pytest.mark.parametrize(("code", "field"), TELEMETRY.items())
def test_absent_telemetry_value_is_not_a_zero(catalog: Collection, code: str, field: str) -> None:
    setattr(catalog.agent365_packages[0], field, None)
    row = findings(catalog)[code]
    assert row.level == "N/A" and row.reason == "not_found"
    assert row.measurement and row.measurement.numerator is row.measurement.denominator is None
    assert row.measurement.targets[0].status == "unknown"


def test_details_require_direct_evidence_without_poisoning_list_only_checks(catalog: Collection) -> None:
    bedrock, snowflake, ms, _ = catalog.agent365_packages
    snowflake.connected_metadata.identifiers_sha256.pop("mac.snowflakeSchema")
    bedrock.detail_read_completed = False
    bedrock.field_status["active_users_30d"] = FieldStatus(reason="permission_denied", detail="Denied")
    rows = findings(catalog)
    for code in ("DM-SY-02", "DM-SY-03", "OE-SY-34", *TELEMETRY):
        assert rows[code].metric_value is None and rows[code].reason == "permission_denied"
    assert rows["OE-SY-34"].measurement
    assert rows["OE-SY-34"].measurement.targets[1].status == "unknown"
    assert rows["DM-SY-04"].metric_value == 1 and rows["DP-SY-23"].metric_value == 1
    assert rows["BI-SY-19"].metric_value == 1 and rows["OE-SY-33"].metric_value == pytest.approx(2 / 3)


def test_empty_external_cohort_and_missing_required_registry_fields_remain_null(catalog: Collection) -> None:
    ms = catalog.agent365_packages[2]
    catalog.agent365_packages = [ms]
    catalog.agent365_tools = []
    ms.category_count = None
    ms.governance = None
    ms.field_status["governance"] = FieldStatus(reason="error", detail="invalid shape")
    ms.agent_identity_id = None
    ms.field_status["agent_identity_id"] = FieldStatus(reason="permission_denied", detail="denied")
    ms.available_to = "unrecognized"
    rows = findings(catalog)
    for code in (*EXTERNAL_CODES, "DM-SY-03", "DM-SY-04", "BI-SY-19", "DP-SY-23", "OE-SY-33"):
        assert rows[code].metric_value is None
        assert rows[code].measurement and rows[code].measurement.denominator is None
    assert rows["DM-SY-02"].measurement and rows["DM-SY-02"].measurement.targets[0].status == "excluded"


def test_oe_sy_31_excludes_foundry_project_default_identities(catalog: Collection) -> None:
    proj_bp = EntraBlueprint(
        blueprint_id="bp-proj", display_name="lab-AgentIdentityBlueprint",
        tags=["projectName:lab", "accountName:acc", "subscriptionId:sub"],
    )
    agent_bp = EntraBlueprint(
        blueprint_id="bp-agent", display_name="lab-a1-AgentIdentityBlueprint",
        tags=["agentName:a1", "agentGuid:g1", "projectName:lab"],
    )
    catalog.entra_blueprints = [proj_bp, agent_bp]
    catalog.entra_agent_identities = [
        EntraAgentIdentity(identity_id="proj-id", display_name="lab-AgentIdentity", blueprint_id="bp-proj"),
        EntraAgentIdentity(identity_id="agent-id", display_name="lab-a1-AgentIdentity", blueprint_id="bp-agent"),
    ]
    catalog.report_evidence = [BooleanControlEvidence(
        kind="target_controls", code="OE-SY-31", scope="test", source_kind="official_admin_read",
        source_ref="entra", observed_at=NOW, complete=True, population_complete=True, reason=None,
        records=[
            BooleanControlRecord(subject="proj-id", value=False),
            BooleanControlRecord(subject="agent-id", value=True),
        ],
        evidence_refs=["entra-policy"],
    )]
    row = findings(catalog)["OE-SY-31"]
    assert row.measurement and row.measurement.denominator == 1 and row.measurement.numerator == 1
    assert row.metric_value == 1 and row.level == "L5"
    assert {t.subject: t.status for t in row.measurement.targets} == {
        "proj-id": "excluded", "agent-id": "compliant",
    }


def test_conditional_access_and_legacy_supplemental_metrics_remain_independent(catalog: Collection) -> None:
    catalog.report_evidence = [BooleanControlEvidence(
        kind="target_controls", code="OE-SY-31", scope="test", source_kind="official_admin_read",
        source_ref="entra", observed_at=NOW, complete=True, population_complete=True, reason=None,
        records=[BooleanControlRecord(subject="entra-id", value=False)], evidence_refs=["entra-policy"],
    )]
    criteria = load_criteria()
    rows = findings(catalog, criteria)
    assert rows["OE-SY-31"].metric_value == 0 and rows["OE-SY-31"].evidence_refs == ["entra-policy"]
    assert rows["OT-SY-41"].metric_value == 1
    metrics = {row.key: row for row in supplemental_metrics(catalog, criteria)}
    assert metrics["cost.history"].value is None
    assert metrics["identity.conditional_access"].value == 0
