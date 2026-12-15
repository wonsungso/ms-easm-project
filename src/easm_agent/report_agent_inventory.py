"""One reporting population for observed MS agents and connected external agents."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from easm_agent.agent365_grading import CONNECTED_PLATFORMS
from easm_agent.api_grading import agent_blueprint_ids
from easm_agent.models import (
    HOSTED_AGENT_PLATFORMS,
    AgentEvidence,
    Collection,
    CopilotAgentEvidence,
    CostHistoryEvidence,
)


@dataclass(frozen=True)
class AgentReportRecord:
    platform: str
    name: str
    identifier_sha256: str
    identifier_kind: str
    owner_present: bool | None
    model: str | None
    version: str | None
    version_kind: str
    published: bool | None
    lifecycle_status: str
    lifecycle_confirmed: bool | None
    lifecycle_basis: str
    created_at: datetime | None
    last_used_at: datetime | None
    last_used_source: Literal["native", "agent365"] | None
    last_used_basis: str
    region: str | None
    evidence_refs: tuple[str, ...]


def _linked_usage(
    data: Collection, agent: AgentEvidence | CopilotAgentEvidence,
) -> tuple[datetime | None, str, tuple[str, ...]]:
    if isinstance(agent, AgentEvidence) and agent.last_used_at is not None:
        return agent.last_used_at, "Agent별 원천 사용 기록 우선", tuple(agent.evidence_refs)
    if not all(data.facts.get(key) for key in ("agent365_registry_complete", "entra_agents_complete")):
        return None, "미확인 - 등록부 또는 Graph Agent ID 목록 조회 미완료", ()
    identities = {identity.identity_id.casefold(): identity for identity in data.entra_agent_identities}
    if len(identities) != len(data.entra_agent_identities):
        return None, "미확인 - Graph Agent ID 중복", ()
    link_refs: set[str] = set()
    if isinstance(agent, AgentEvidence):
        if agent.platform != "foundry" or not all(
            data.facts.get(key) for key in ("entra_blueprints_complete", "agent_inventory_complete")
        ):
            return None, "미확인 - Foundry·에이전트 ID 청사진 조회 미완료", ()
        blueprints = {blueprint.blueprint_id.casefold(): blueprint for blueprint in data.entra_blueprints}
        blueprint_ids = agent_blueprint_ids(agent, data.entra_blueprints)
        if len(blueprints) != len(data.entra_blueprints) or len(blueprint_ids) != 1:
            return None, "미확인 - 구독·계정·프로젝트·Agent의 청사진 연결 없음 또는 모호", ()
        blueprint_id = next(iter(blueprint_ids))
        matches = [identity for identity in identities.values()
                   if (identity.blueprint_id or "").casefold() == blueprint_id]
        if len(matches) != 1 or sum(
            blueprint_id in agent_blueprint_ids(other, data.entra_blueprints) for other in data.agents
        ) != 1:
            return None, "미확인 - 청사진과 원본 Agent ID의 연결 모호", ()
        identity = matches[0]
        platform = "Foundry"
        link_refs.update(blueprints[blueprint_id].evidence_refs)
    else:
        identity = identities.get((agent.entra_agent_id or "").casefold())
        if identity is None or sum(
            (other.entra_agent_id or "").casefold() == identity.identity_id.casefold()
            for other in data.copilot_agents
        ) != 1:
            return None, "미확인 - 원본 Bot의 Entra Agent ID 연결 없음 또는 모호", ()
        platform = {
            "copilot_studio": "Copilot Studio", "agent_builder": "Microsoft 365 Copilot Agent Builder",
        }.get(agent.platform)
        if platform is None:
            return None, "미확인 - 원본 Copilot 플랫폼 미분류", ()
    link_refs.update(identity.evidence_refs)
    packages = [package for package in data.agent365_packages
                if (package.agent_identity_id or "").casefold() == identity.identity_id.casefold()]
    if len(packages) != 1 or packages[0].platform != platform:
        return None, "미확인 - 등록 패키지 ID 연결 없음·모호 또는 플랫폼 불일치", ()
    package = packages[0]
    link_refs.update(package.evidence_refs)
    link_refs.update(package.detail_evidence_refs)
    refs = tuple(sorted(link_refs))
    if not package.detail_read_completed:
        return None, "미확인 - 등록 패키지 상세 ID·버전 검증 미완료", refs
    if package.last_used_at is None or "last_used_at" in package.field_status:
        return None, "미확인 - 연결된 등록 패키지의 lastUsedDateTime 미확인", refs
    if package.last_used_at > data.collected_at:
        return None, "미확인 - 등록 패키지 사용 시각이 수집 시각보다 미래", refs
    return package.last_used_at, "Agent 365 패키지 사용 기록 - 정확한 Agent 실행 시각·성공 여부는 별도 확인", refs


def agent_report_records(data: Collection) -> list[AgentReportRecord]:
    records = []
    regions = {resource["id"].casefold(): resource.get("location")
               for resource in data.resources if isinstance(resource.get("id"), str)}
    environment_regions = {
        environment.environment_id.casefold(): environment.region
        for read in data.admin_evidence if read.completed and read.source == "powerplatform.environments"
        for environment in read.environments
    }
    for agent in data.agents:
        if agent.platform in HOSTED_AGENT_PLATFORMS:
            continue
        foundry_registered = agent.platform == "foundry" and bool(agent.agent_id)
        deployed = agent.deployed_at is not None
        last_used_at, last_used_basis, usage_refs = _linked_usage(data, agent)
        records.append(AgentReportRecord(
            platform=agent.platform, name=agent.agent_name,
            identifier_sha256=hashlib.sha256(agent.agent_id.encode()).hexdigest(),
            identifier_kind="Foundry Agent ID" if agent.platform == "foundry" else "자체 호스트 식별자",
            owner_present=bool(agent.owner) if agent.owner is not None else None,
            model=agent.model, version=agent.agent_version, version_kind="Agent 버전", published=None,
            lifecycle_status="생성·등록 확인" if foundry_registered else (
                "배포 기록 확인" if deployed else "호스트 관측·배포 미확인"),
            lifecycle_confirmed=True if foundry_registered or deployed else None,
            lifecycle_basis=(
                "Foundry Agent 생성·등록 확인. 실제 배포·채널 게시·실행 성공은 별도 확인"
                if foundry_registered else "호스트의 배포 기록 기준. 실제 실행 성공은 별도 확인"),
            created_at=agent.created_at, last_used_at=last_used_at, last_used_basis=last_used_basis,
            last_used_source="native" if agent.last_used_at is not None else "agent365" if last_used_at else None,
            region=regions.get((agent.resource_id or agent.model_resource_id or "").casefold()),
            evidence_refs=tuple(sorted(set(agent.evidence_refs) | set(usage_refs))),
        ))
    for agent in data.copilot_agents:
        published = True if agent.last_published_at is not None else (
            False if "last_published_at" not in agent.field_status else None)
        last_used_at, last_used_basis, usage_refs = _linked_usage(data, agent)
        records.append(AgentReportRecord(
            platform=agent.platform, name=agent.display_name or agent.agent_id,
            identifier_sha256=hashlib.sha256(agent.agent_id.encode()).hexdigest(),
            identifier_kind="Copilot Bot ID", owner_present=agent.owner_present,
            model=agent.model, version=None, version_kind="게시 시각 별도",
            published=published,
            lifecycle_status="게시 확인" if published is True else (
                "미게시 확인" if published is False else "게시 상태 미확인"),
            lifecycle_confirmed=published,
            lifecycle_basis="Copilot 게시 시각 기준. 실제 실행·활동 기록과 구분",
            created_at=agent.created_at, last_used_at=last_used_at, last_used_basis=last_used_basis,
            last_used_source="agent365" if last_used_at else None,
            region=environment_regions.get(agent.environment_id.casefold()),
            evidence_refs=tuple(sorted(set(agent.evidence_refs) | set(usage_refs))),
        ))
    conn_observations = [
        row for row in (data.facts.get("agent365_connection_observations") or [])
        if isinstance(row, dict)
    ]
    for package in data.agent365_packages:
        if package.platform not in CONNECTED_PLATFORMS:
            continue
        metadata = package.connected_metadata
        detail_parts = [f"원본 Published 상태: {metadata.published_status or '미확인'}"]
        if metadata.source_status:
            detail_parts.append(f"원본 상태: {metadata.source_status}")
        if metadata.agent_subtype:
            detail_parts.append(f"실행 유형: {metadata.agent_subtype}")
        if metadata.origin_store:
            detail_parts.append(f"저장소: {metadata.origin_store}")
        if metadata.endpoint_https is not None:
            https_ok = sum(bool(flag) for flag in metadata.endpoint_https)
            ep_label = f"HTTPS Endpoint: {https_ok}/{len(metadata.endpoint_https)}건"
            if metadata.endpoint_types:
                ep_label += f" ({', '.join(dict.fromkeys(metadata.endpoint_types))})"
            detail_parts.append(ep_label)
        id_keys = [key.removeprefix("mac.") for key in metadata.identifiers_sha256]
        if id_keys:
            detail_parts.append("식별자(SHA256): " + "/".join(id_keys))
        present_labels = [
            label for key, label in (
                ("Instructions_present", "지침"),
                ("Description_present", "설명"),
                ("ManagedBy_present", "관리주체"),
                ("Guardrail_present", "가드레일"),
                ("Memory_present", "메모리"),
                ("Url_present", "URL"),
            ) if metadata.content_presence.get(key) is True
        ]
        if present_labels:
            detail_parts.append("기록 확인: " + "/".join(present_labels))
        if package.detail_read_completed:
            obs_metrics = []
            if package.total_sessions_30d is not None and "total_sessions_30d" not in package.field_status:
                obs_metrics.append(f"세션 {package.total_sessions_30d}건")
            if package.exception_count_30d is not None and "exception_count_30d" not in package.field_status:
                obs_metrics.append(f"예외 {package.exception_count_30d:g}")
            if package.total_run_time_hours_30d is not None and "total_run_time_hours_30d" not in package.field_status:
                obs_metrics.append(f"실행시간 {package.total_run_time_hours_30d:g}h")
            if package.active_users_30d is not None and "active_users_30d" not in package.field_status:
                obs_metrics.append(f"활성사용자 {package.active_users_30d}명")
            if obs_metrics:
                detail_parts.append("Agent 365 Observability(30일): " + ", ".join(obs_metrics))
        matched_conns = [
            row for row in conn_observations
            if row.get("platform") == package.platform
            and isinstance(row.get("observability_enabled"), bool)
            and (not row.get("regions") or not metadata.region or metadata.region in row.get("regions", []))
        ]
        conn_refs: list[str] = []
        if matched_conns:
            enabled_any = any(row["observability_enabled"] for row in matched_conns)
            detail_parts.append("Agent 365 연결 Observability: " + ("활성화" if enabled_any else "비활성"))
            for row in matched_conns:
                conn_refs.extend(row.get("evidence_refs") or [])
        records.append(AgentReportRecord(
            platform=package.platform, name=package.display_name or package.package_id,
            identifier_sha256=metadata.source_agent_id_sha256 or "",
            identifier_kind="원본 SourceAgentId", owner_present=(
                package.owner_count > 0 if package.owner_count is not None else None),
            model=metadata.model_identifier, version=metadata.source_version or package.version,
            version_kind="원본 연결 버전" if metadata.source_version else "등록 패키지 버전",
            published=(
                metadata.published_status == "Published" if metadata.published_status is not None else None),
            lifecycle_status="등록·동기화 확인" if metadata.source_agent_id_sha256 else "등록 확인·원본 ID 미확인",
            lifecycle_confirmed=True if metadata.source_agent_id_sha256 else None,
            lifecycle_basis="Agent 365 원본 ID 연결 기준. " + " · ".join(detail_parts)
                + ". 원본 서비스 실행 성공은 별도 확인",
            created_at=metadata.created_at or package.created_at, last_used_at=package.last_used_at,
            last_used_source="agent365" if package.last_used_at else None,
            last_used_basis=(
                "Agent 365 패키지 사용 기록 - 원본 서비스 실행 성공은 별도 확인"
                if package.last_used_at else "미확인 - 등록 패키지의 lastUsedDateTime 미확인"),
            region=metadata.region,
            evidence_refs=tuple(sorted(set(package.detail_evidence_refs or package.evidence_refs) | set(conn_refs))),
        ))
    return records


def monthly_inventory_cost(data: Collection) -> dict[str, float | None]:
    """Match observed billing rows to the current inventory, not historical ownership."""
    from easm_agent.api_grading import cost_measurement

    data.exclude_host_candidates()

    measurement = cost_measurement(data, data.agents)
    lookup = {}
    for target in measurement.decisions:
        key = (target.observed.get("resource_id", "").casefold(), target.observed.get("usage_date"),
               target.observed.get("currency"))
        if key in lookup:
            return {}
        lookup[key] = target
    history = next((dataset for dataset in data.report_evidence if isinstance(dataset, CostHistoryEvidence)), None)
    if history is None or not history.complete:
        return {}
    result: dict[str, float | None] = {}
    for record in history.records:
        month = record.occurred_at.astimezone(UTC).strftime("%Y%m")
        target = lookup.get((
            record.evidence_ids[0].casefold() if len(record.evidence_ids) == 1 else "",
            record.occurred_at.astimezone(UTC).strftime("%Y%m%d"), record.currency,
        ))
        valid = (
            measurement.unavailable is None and target is not None
            and math.isclose(target.observed["amount"], record.amount, abs_tol=1e-12)
        )
        if not valid or month in result and result[month] is None:
            result[month] = None
        else:
            result[month] = (result.get(month) or 0.0) + (target.contribution or 0.0)
    return result
