from datetime import UTC, datetime, timedelta

import pytest

from easm_agent.models import (
    Agent365Package,
    AgentEvidence,
    Collection,
    ConnectedAgentMetadata,
    CopilotAgentEvidence,
    CostHistoryEvidence,
    CostRecord,
    EntraAgentIdentity,
    EntraBlueprint,
    FieldStatus,
    HistoricalCostRecord,
    LogSetting,
    ProposalObservation,
)
from easm_agent.report_agent_inventory import agent_report_records, monthly_inventory_cost

NOW = datetime(2026, 11, 27, tzinfo=UTC)


@pytest.fixture
def linked_usage_collection():
    return Collection(
        collected_at=NOW,
        facts={key: True for key in (
            "agent365_registry_complete", "entra_agents_complete",
            "entra_blueprints_complete", "agent_inventory_complete",
        )},
        agents=[AgentEvidence(
            collected_at=NOW, platform="foundry", agent_id="agent", agent_name="Agent",
            detection_confidence="tag", subscription_id="sub",
            resource_id="/subscriptions/sub/resourceGroups/rg/providers/Microsoft.CognitiveServices/accounts/acc/projects/proj",
            evidence_refs=["native.json"],
        )],
        entra_blueprints=[EntraBlueprint(
            blueprint_id="blueprint", tags=[
                "AgentName:Agent", "ProjectName:proj", "AccountName:acc", "SubscriptionId:sub",
            ], evidence_refs=["blueprint.json"],
        )],
        entra_agent_identities=[EntraAgentIdentity(
            identity_id="IDENTITY", blueprint_id="blueprint", evidence_refs=["identity.json"],
        )],
        agent365_packages=[Agent365Package(
            package_id="package", platform="Foundry", agent_identity_id="identity",
            last_used_at=NOW - timedelta(days=1), detail_read_completed=True,
            detail_evidence_refs=["detail.json"],
        )],
    )


def test_usage_links_scoped_blueprint_identity_and_preserves_native_precedence(linked_usage_collection):
    data = linked_usage_collection
    record = agent_report_records(data)[0]
    assert record.last_used_at == NOW - timedelta(days=1)
    assert "Agent 365 패키지" in record.last_used_basis
    assert set(record.evidence_refs) == {"native.json", "blueprint.json", "identity.json", "detail.json"}
    assert data.agents[0].last_used_at is None
    from openpyxl import Workbook

    from easm_agent.report_integrated import _unified_agent_details

    book = Workbook()
    sheet = book.create_sheet("2b_세부 내역")
    _unified_agent_details(book, data)
    assert sheet["J37"].value == (NOW - timedelta(days=1)).replace(tzinfo=None) + timedelta(hours=9)
    assert sheet["J37"].number_format == "yyyy-mm-dd"
    assert "Agent 365 패키지" in sheet["J37"].comment.text
    assert "detail.json" in sheet["J37"].comment.text
    data.agents[0].last_used_at = NOW - timedelta(days=2)
    assert agent_report_records(data)[0].last_used_at == NOW - timedelta(days=2)
    assert "원천 사용 기록 우선" in agent_report_records(data)[0].last_used_basis


@pytest.mark.parametrize("problem", [
    "scope", "multiple_agents", "multiple_identities", "multiple_packages", "platform",
    "incomplete", "detail", "field", "future", "missing",
])
def test_usage_does_not_guess_or_accept_ambiguous_invalid_registry_links(linked_usage_collection, problem):
    data = linked_usage_collection
    if problem == "scope":
        data.entra_blueprints[0].tags[-1] = "SubscriptionId:another-sub"
    elif problem == "multiple_agents":
        data.agents.append(data.agents[0].model_copy(update={"agent_id": "other"}))
    elif problem == "multiple_identities":
        data.entra_agent_identities.append(
            data.entra_agent_identities[0].model_copy(update={"identity_id": "other"}),
        )
    elif problem == "multiple_packages":
        data.agent365_packages.append(
            data.agent365_packages[0].model_copy(update={"package_id": "other", "last_used_at": NOW}),
        )
    elif problem == "platform":
        data.agent365_packages[0].platform = "Copilot Studio"
    elif problem == "incomplete":
        data.facts["entra_blueprints_complete"] = False
    elif problem == "detail":
        data.agent365_packages[0].detail_read_completed = False
    elif problem == "field":
        data.agent365_packages[0].field_status["last_used_at"] = FieldStatus(reason="error", detail="invalid")
    elif problem == "future":
        data.agent365_packages[0].last_used_at = NOW + timedelta(seconds=1)
    else:
        data.agent365_packages[0].last_used_at = None
    record = agent_report_records(data)[0]
    assert record.last_used_at is None
    assert "미확인" in record.last_used_basis


def test_copilot_usage_requires_explicit_identity_not_name_or_manifest(linked_usage_collection):
    data = linked_usage_collection
    data.agents = []
    data.copilot_agents = [CopilotAgentEvidence(
        agent_id="bot", environment_id="env", platform="agent_builder", display_name="Agent",
        entra_agent_id="identity",
    )]
    package = data.agent365_packages[0]
    package.platform = "Microsoft 365 Copilot Agent Builder"
    assert agent_report_records(data)[0].last_used_at == NOW - timedelta(days=1)
    data.copilot_agents[0].entra_agent_id = None
    package.display_name, package.manifest_id = "Agent", "bot"
    assert agent_report_records(data)[0].last_used_at is None


def test_unclassified_copilot_identity_keeps_unknown_usage_without_crashing(linked_usage_collection):
    data = linked_usage_collection
    data.agents = []
    data.copilot_agents = [CopilotAgentEvidence(
        agent_id="bot", environment_id="env", platform="unclassified_copilot", entra_agent_id="identity",
    )]
    record = agent_report_records(data)[0]
    assert record.last_used_at is None and "미확인" in record.last_used_basis


def test_unified_records_include_each_observed_platform_without_catalog_duplicates():
    data = Collection(
        collected_at=NOW,
        agents=[AgentEvidence(collected_at=NOW, platform="foundry", agent_id="foundry", detection_confidence="tag",
                              agent_name="Foundry", resource_id="/account/agent")],
        copilot_agents=[CopilotAgentEvidence(agent_id="bot", environment_id="env", platform="agent_builder",
                                            last_published_at=NOW)],
        agent365_packages=[
            Agent365Package(package_id="azure-copy", platform="Foundry"),
            Agent365Package(package_id="aws", platform="AmazonBedrock", connected_metadata=ConnectedAgentMetadata(
                published_status="Published", source_agent_id_sha256="a" * 64, region="ap-northeast-1")),
            Agent365Package(package_id="snow", platform="SnowflakeAI"),
        ],
    )
    records = agent_report_records(data)
    assert len(records) == 4
    assert [record.published for record in records] == [None, True, True, None]
    assert [record.lifecycle_confirmed for record in records] == [True, True, True, None]
    assert records[0].lifecycle_status == "생성·등록 확인"
    assert "실행 성공은 별도" in records[0].lifecycle_basis
    assert records[2].identifier_sha256 == "a" * 64
    assert records[0].identifier_kind == "Foundry Agent ID"


def test_host_is_excluded_even_with_deployment_evidence_and_registry_is_retained():
    host = AgentEvidence(collected_at=NOW, platform="langchain", agent_id="host", detection_confidence="tag",
                         agent_name="Host")
    data = Collection(
        collected_at=NOW, agents=[host],
        agent365_packages=[Agent365Package(package_id="external", platform="AmazonBedrock",
            connected_metadata=ConnectedAgentMetadata(source_agent_id_sha256="b" * 64))],
    )
    records = agent_report_records(data)
    assert len(records) == 1
    assert records[0].lifecycle_confirmed is True and records[0].published is None
    host.deployed_at = NOW
    assert agent_report_records(data) == records


def test_monthly_matching_requires_exact_observed_cost_rows_not_historical_assumptions():
    agent = AgentEvidence(collected_at=NOW, platform="foundry", agent_id="host", detection_confidence="tag",
                          agent_name="Host", resource_id="/sites/host")
    data = Collection(
        collected_at=NOW, agents=[agent],
        costs=[CostRecord(subscription_id="sub", resource_id="/sites/host", amount=2.0,
                          currency="USD", usage_date="20261120")],
        report_evidence=[CostHistoryEvidence(
            kind="cost_history", code="OT-SY-34", source_kind="official_admin_read",
            source_ref="azure-costmanagement-2023-03-01", scope="observed AI cost",
            observed_at=NOW, period_start=datetime(2026, 6, 1, tzinfo=UTC), period_end=NOW,
            complete=True, population_complete=True, reason=None,
            records=[HistoricalCostRecord(subject="cost", evidence_ids=["/sites/host"],
                                          occurred_at=datetime(2026, 11, 20, tzinfo=UTC),
                                          amount=2.0, currency="USD", attributed_amount=None)],
        )],
    )
    assert monthly_inventory_cost(data) == {"202611": 2.0}
    data.agents.append(agent.model_copy(update={"agent_id": "shared"}))
    assert monthly_inventory_cost(data) == {"202611": 0.0}
    data.costs[0].amount = 3.0
    assert monthly_inventory_cost(data) == {"202611": None}


def test_host_scope_removes_exclusive_evidence_but_preserves_shared_foundry_resources():
    data = Collection(
        collected_at=NOW,
        agents=[
            AgentEvidence(collected_at=NOW, platform="custom", agent_id="host", agent_name="Host",
                          detection_confidence="tag", resource_id="/host", cost_resource_ids=["/shared"]),
            AgentEvidence(collected_at=NOW, platform="foundry", agent_id="agent", agent_name="Agent",
                          detection_confidence="tag", resource_id="/project", cost_resource_ids=["/shared"]),
        ],
        costs=[
            CostRecord(subscription_id="sub", resource_id=rid, amount=2, currency="USD", usage_date="20261120")
            for rid in ("/HOST", "/shared")
        ],
        logs=[LogSetting(subscription_id="sub", resource_id="/host", enabled=True)],
        resources=[{"id": "/host", "tags": {"agent-type": "custom-agent"}}, {"id": "/shared"}],
        proposal_observations=[
            ProposalObservation(code="BI-SY-12", subject="/host", kind="agent_host"),
            ProposalObservation(code="BI-SY-14", subject="/host", kind="policy_resource"),
            ProposalObservation(code="DS-SY-05", subject="/account", kind="ai_account"),
        ],
        report_evidence=[CostHistoryEvidence(
            kind="cost_history", source_kind="official_admin_read", source_ref="cost",
            scope="observed AI cost", observed_at=NOW, complete=True, population_complete=True, reason=None,
            period_start=NOW - timedelta(days=2), period_end=NOW,
            records=[HistoricalCostRecord(subject=rid, evidence_ids=[rid], occurred_at=NOW - timedelta(days=1),
                                          amount=2, currency="USD") for rid in ("/host", "/shared")],
        )],
        facts={"resource_metrics": [{"resource_id": "/host"}, {"resource_id": "/account"}]},
    )
    assert data.exclude_host_candidates()
    assert [agent.platform for agent in data.agents] == ["foundry"]
    assert [row.resource_id for row in data.costs] == ["/shared"]
    assert data.logs == []
    assert [row.subject for row in data.proposal_observations] == ["/account"]
    assert [row["id"] for row in data.resources] == ["/shared"]
    assert [row.subject for row in data.report_evidence[0].records] == ["/shared"]
    assert data.facts["resource_metrics"] == [{"resource_id": "/account"}]
    assert not data.exclude_host_candidates()
    assert data.facts["excluded_host_candidates"]["count"] == 1


def test_only_host_costs_do_not_become_zero_agent_costs():
    data = Collection(
        collected_at=NOW,
        agents=[AgentEvidence(collected_at=NOW, platform="langchain", agent_id="host",
                              agent_name="Host", detection_confidence="name_heuristic", resource_id="/host")],
        costs=[CostRecord(subscription_id="sub", resource_id="/host", amount=2, currency="USD")],
    )
    assert monthly_inventory_cost(data) == {}
    from easm_agent.api_grading import cost_measurement

    result = cost_measurement(data, data.agents)
    assert result.ratio is None and result.unavailable is not None
