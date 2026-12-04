from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Any

from azure.core.exceptions import ClientAuthenticationError

from easm_agent.agent365_insights import (
    catalog_changes,
    read_catalog_snapshot,
    save_catalog_snapshot,
)
from easm_agent.azure import (
    ARM,
    AccessError,
    Credential,
    EvidenceStore,
    ReaderHTTP,
    issue,
    verify_identity,
)
from easm_agent.collect_admin_evidence import read_admin_evidence
from easm_agent.collect_agent365 import REGISTRY_URL, Agent365Collector, crosscheck_agent365
from easm_agent.collect_copilot import read_copilot_inventory, read_copilot_reviews
from easm_agent.collect_entra import EntraCollector
from easm_agent.collect_foundry import FoundryCollector
from easm_agent.collect_inventory import (
    InventoryCollector,
    ManualCollector,
)
from easm_agent.collect_proposals import ProposalCollector
from easm_agent.collect_report_evidence import collect_cost_history
from easm_agent.collect_signals import SignalCollector
from easm_agent.models import (
    HOSTED_AGENT_PLATFORMS,
    Collection,
    Issue,
    Settings,
    load_conventions,
    load_criteria,
)
from easm_agent.report_evidence import read_report_evidence


def merge(destination: Collection, source: Collection) -> None:
    identifiers = [
        (row.environment_id.lower(), row.agent_id.lower())
        for row in [*destination.copilot_agents, *source.copilot_agents]
    ]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("같은 환경의 Copilot 에이전트를 중복 반영할 수 없습니다.")
    reviews = [
        (row.environment_id.lower(), row.agent_id.lower())
        for row in [*destination.copilot_reviews, *source.copilot_reviews]
    ]
    if len(set(reviews)) != len(reviews):
        raise ValueError("같은 Agent의 Copilot 검토 화면을 중복 반영할 수 없습니다.")
    codes = [(row.code, row.kind == "governance_review")
             for row in [*destination.report_evidence, *source.report_evidence]]
    if len(set(codes)) != len(codes):
        raise ValueError("같은 추가 보고서 SY 원천을 중복 반영할 수 없습니다.")
    for field in (
        "agents", "copilot_agents", "copilot_reviews", "deployments", "evaluations", "costs", "security", "secure_scores", "defender_plans",
        "policy_assignments", "budgets", "entra_blueprints", "entra_agent_identities",
        "agent365_packages", "agent365_tools", "agent365_crosschecks",
        "admin_evidence", "report_evidence",
        "logs", "proposal_observations", "issues", "resources",
        "completed_subscriptions",
    ):
        getattr(destination, field).extend(getattr(source, field))
    for key, value in source.facts.items():
        if isinstance(value, list):
            destination.facts.setdefault(key, []).extend(value)
        elif isinstance(value, bool):
            if key.endswith("_complete"):
                destination.facts[key] = destination.facts.get(key, True) and value
            else:
                destination.facts[key] = destination.facts.get(key, False) or value
        else:
            destination.facts[key] = value


def collect_subscription(
    sid: str, credential: Credential, settings: Settings, store: EvidenceStore, now: datetime,
    criteria: dict[str, Any], tags: dict[str, Any],
) -> Collection:
    http = ReaderHTTP(credential, store=store, subscription=sid)
    result = Collection(collected_at=now, subscriptions=[sid])
    try:
        inventory = InventoryCollector(http, now).discover([sid])
        merge(result, inventory)
        merge(result, FoundryCollector(http, result.resources, settings, now).discover([sid]))
        merge(result, SignalCollector(
            http, result, now, criteria, settings.monitor, settings.subscriptions,
        ).discover([sid]))
        merge(result, ProposalCollector(http, result, now).discover([sid]))
    except AccessError as exc:
        result.facts["inventory_complete"] = False
        result.issues.append(issue(http, "subscription", sid, exc, ("Reader",)))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ClientAuthenticationError) as exc:
        result.facts["inventory_complete"] = False
        result.issues.append(Issue(
            subscription_id=sid, collector="subscription", target=sid, reason="error",
            detail=f"수집 응답/인증 처리 실패: {type(exc).__name__}; 원문·자격증명은 출력하지 않음",
            evidence_refs=store.refs(sid),
        ))
    finally:
        http.close()
    return result


def collect(settings: Settings, credential: Credential, now: datetime | None = None) -> Collection:
    instant = now or datetime.now(UTC)
    if not settings.tenant_id or not settings.expected_principal_id:
        raise ValueError("tenant_id와 expected_principal_id가 필요합니다. 관리자 계정으로 대체하지 않습니다.")
    verify_identity(credential, settings.tenant_id, settings.expected_principal_id)
    criteria = load_criteria(settings)
    tags = load_conventions(settings)
    subscriptions = settings.subscriptions
    if not subscriptions:
        http = ReaderHTTP(credential)
        try:
            rows = http.list_arm(ARM + "/subscriptions?api-version=2022-12-01")
            subscriptions = []
            for row in rows:
                if row.get("state") != "Enabled":
                    continue
                if any(not isinstance(row.get(key), str) or not row[key]
                       for key in ("subscriptionId", "tenantId")):
                    raise AccessError("error", "활성 구독 응답의 구독·테넌트 ID 형식 미확인")
                if row["tenantId"].lower() == settings.tenant_id:
                    subscriptions.append(row["subscriptionId"].lower())
        finally:
            http.close()
    if not subscriptions:
        raise AccessError("permission_denied", "접근 가능한 활성 구독이 없습니다.")
    store = EvidenceStore(settings.evidence_dir, instant)
    result = Collection(collected_at=instant, subscriptions=sorted(set(subscriptions)))
    resolved_settings = settings.model_copy(update={"subscriptions": result.subscriptions})
    with ThreadPoolExecutor(max_workers=min(settings.workers, len(result.subscriptions))) as executor:
        futures = [
            executor.submit(
                collect_subscription, sid, credential, resolved_settings, store, instant, criteria, tags,
            ) for sid in result.subscriptions
        ]
        for future in as_completed(futures):
            merge(result, future.result())
    result.facts["entra_requested"] = True
    graph = ReaderHTTP(credential, store=store)
    try:
        merge(result, EntraCollector(graph, instant, criteria).discover())
    finally:
        graph.close()
    if settings.manual_agents:
        merge(result, ManualCollector(settings.manual_agents, instant).discover([]))
    result.exclude_host_candidates()
    for agent in result.agents:
        if agent.platform not in HOSTED_AGENT_PLATFORMS:
            continue
        linked = [
            deployment for deployment in result.deployments
            if deployment.name == agent.model
            and deployment.account_id.lower() == (agent.model_resource_id or "").lower()
        ]
        if len(linked) == 1:
            agent.model, agent.model_version = linked[0].model, linked[0].version
            agent.field_status.pop("model", None)
            agent.field_status.pop("model_version", None)
    seen = set()
    for record in result.agents:
        identity = (record.platform, record.subscription_id, record.resource_id, record.agent_id)
        if identity in seen:
            raise ValueError("중복 Agent 식별자 발견; 중복 수치 집계를 중단합니다.")
        seen.add(identity)
    result.agents.sort(key=lambda row: (row.subscription_id or "", row.platform, row.agent_id))
    result.facts["inventory_complete"] = (
        result.facts.get("inventory_complete", False)
        and set(result.completed_subscriptions) == set(result.subscriptions)
    )
    result.facts["agent_inventory_complete"] = (
        result.facts["inventory_complete"]
        and not any(item.collector in ("foundry_agents", "foundry_projects") for item in result.issues)
    )
    result.facts["admin_evidence_requested"] = bool(settings.admin_evidence_files)
    for path in settings.admin_evidence_files:
        incoming = read_admin_evidence(path, settings.tenant_id, instant, store)
        if {read.source for read in result.admin_evidence} & {read.source for read in incoming.admin_evidence}:
            raise ValueError("같은 관리자 조회 원천을 중복 반영할 수 없습니다.")
        merge(result, incoming)
    result.facts["copilot_inventory_requested"] = bool(settings.copilot_inventory_files)
    for path in settings.copilot_inventory_files:
        merge(result, read_copilot_inventory(path, settings.tenant_id, instant, store))
    for path in settings.copilot_review_files:
        merge(result, read_copilot_reviews(path, settings.tenant_id, instant, store))
    for path in settings.report_evidence_files:
        merge(result, read_report_evidence(path, settings.tenant_id, instant, store))
    if settings.report_cost_history:
        merge(result, collect_cost_history(credential, result, settings, store, instant, criteria))
    registry_store = None
    if settings.agent365_registry:
        registry_store = EvidenceStore(store.path / "agent365", instant)
        registry_http = ReaderHTTP(credential, store=None)
        try:
            snapshot_directory = settings.evidence_dir.parent / "registry-snapshots"
            cache_error = None
            try:
                previous = read_catalog_snapshot(snapshot_directory, settings.tenant_id, registry_store)
            except (OSError, ValueError) as exc:
                cache_error = type(exc).__name__
                logging.getLogger(__name__).warning(
                    "이전 등록부 캐시 읽기 실패(%s). 실제 API 목록으로 기준 스냅샷을 재조회합니다.", cache_error,
                )
                previous = None
            baseline_source = "retained_api_snapshot"
            if previous is None:
                baseline_source = "first_run_api_snapshot"
                previous = Agent365Collector(
                    registry_http, datetime.now(UTC), registry_store, catalog_only=True,
                ).discover()
                previous.facts["agent365_tenant_id"] = settings.tenant_id
                if previous.facts.get("agent365_registry_complete") is not True:
                    result.issues.extend(
                        item.model_copy(update={"collector": "agent365_baseline"}) for item in previous.issues
                    )
            registry = Agent365Collector(
                registry_http, datetime.now(UTC), registry_store, include_tools=settings.agent365_tools_enabled,
            ).discover()
            registry.facts["agent365_tenant_id"] = settings.tenant_id
            merge(result, registry)
            result.facts["agent365_tenant_id"] = settings.tenant_id
            result.facts["agent365_comparison"] = catalog_changes(result, previous)
            result.facts["agent365_snapshot_cache"] = {
                "baseline_source": baseline_source, "read_error": cache_error, "saved": False,
            }
            try:
                result.facts["agent365_snapshot_cache"]["saved"] = save_catalog_snapshot(snapshot_directory, registry)
            except (OSError, ValueError) as exc:
                logging.getLogger(__name__).warning("등록부 스냅샷 저장 실패: %s", type(exc).__name__)
                result.issues.append(Issue(
                    collector="agent365_snapshot_cache", target="local_registry_snapshot", reason="error",
                    detail="등록부 스냅샷 캐시 저장 실패: " + type(exc).__name__ + " - 다음 실행 전 저장 위치 확인",
                ))
        except (ClientAuthenticationError, ValueError, KeyError, TypeError) as exc:
            result.facts.update(agent365_requested=True, agent365_registry_complete=False)
            error = AccessError(
                "permission_denied" if isinstance(exc, ClientAuthenticationError) else "error",
                "Agent 365 인증/응답 처리 실패: " + type(exc).__name__ + "; 원문/토큰 미저장",
            )
            registry_http.last_ref = registry_store.save(
                REGISTRY_URL, {"reason": error.reason, "detail": str(error)},
            )
            result.issues.append(issue(
                registry_http, "agent365_registry", REGISTRY_URL,
                error, Agent365Collector.required_roles,
            ))
        finally:
            registry_http.close()
        result.agent365_crosschecks = crosscheck_agent365(result, criteria)
    result.facts["evidence_directory"] = str(store.path.resolve())
    result.evidence_sources = store.sources()
    if registry_store is not None:
        result.evidence_sources.extend(registry_store.sources())
    return result
