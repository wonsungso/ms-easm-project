"""Readable, identity-scoped projections of saved assessment evidence."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from easm_agent.models import Collection, TargetAssessment

PLATFORMS = {
    "foundry": "Microsoft Foundry",
    "Foundry": "Microsoft Foundry",
    "copilot_studio": "Copilot Studio",
    "agent_builder": "Microsoft 365 Copilot Agent Builder",
    "AmazonBedrock": "Amazon Bedrock",
    "SnowflakeAI": "Snowflake AI",
}
STATUSES = {
    "compliant": "충족", "non_compliant": "미충족",
    "unknown": "미확인", "excluded": "계산 제외",
}
FIELD_LABELS = {
    "platform": "플랫폼", "catalog_platform": "등록부 플랫폼",
    "owner_count": "소유자 수", "catalog_owner_count": "등록부 소유자 수",
    "sponsor_count": "스폰서 수", "owner_present": "소유자 지정 여부",
    "model": "사용 모델", "model_identifier": "원본 모델",
    "source_model_identifier": "원본 모델", "version": "버전",
    "catalog_version": "등록 패키지 버전", "source_version": "원본 버전",
    "source_status": "원본 상태", "agent_subtype": "원본 Agent 유형",
    "published_status": "원본 게시 상태", "region": "지역", "source_region": "원본 지역",
    "created_at": "생성 시각", "last_modified_at": "수정 시각",
    "modified_at": "원본 수정 시각", "last_used_at": "마지막 사용 시각",
    "available_to": "접근 허용 범위", "deployed_to": "배포 범위",
    "is_blocked": "차단 여부", "instruction_present": "지침 존재 여부",
    "description_present": "설명 존재 여부", "description_present_flag": "설명 존재 여부",
    "endpoint_https": "엔드포인트 HTTPS 여부",
    "endpoint_types": "엔드포인트 유형",
    "collection_counts": "연결 정의 항목 건수",
    "governance": "거버넌스 유형 메타데이터",
    "catalog_tool_types": "카탈로그 도구 유형",
    "mac.awsAccountId": "AWS 계정 ID (SHA256)",
    "mac.agentRuntimeId": "Bedrock 런타임 ID (SHA256)",
    "mac.agentRuntimeArn": "Bedrock 런타임 ARN (SHA256)",
    "mac.engineId": "Snowflake 엔진 ID (SHA256)",
    "mac.projectId": "Snowflake 프로젝트 ID (SHA256)",
    "mac.snowflakeDatabase": "Snowflake DB (SHA256)",
    "mac.snowflakeSchema": "Snowflake 스키마 (SHA256)",
    "https_without_userinfo": "HTTPS·URL 인증정보 없음",
    "source_agent_id_sha256": "원본 Agent ID (SHA256)",
    "connection_id_sha256": "연결 ID (SHA256)", "agent_identity_id": "Entra Agent ID",
    "package_id": "등록 패키지 ID", "agent_id": "Agent ID",
    "display_name": "표시 이름", "agent_name": "Agent 이름", "resource_id": "리소스 ID",
    "subscription_id": "구독 ID", "environment_id": "환경 ID",
    "registration_type": "등록 유형", "registration_provider": "등록 공급자",
    "origin_store": "원본 저장소", "source": "수집 원천", "subject_unit": "평가 대상 단위",
    "registry_check": "등록부 점검", "metadata_profile": "메타데이터 프로필",
    "complete": "조회 완료 여부", "enabled": "활성화 여부",
    "account_enabled": "계정 활성화 여부", "amount": "금액", "currency": "통화",
    "active_users_30d": "30일 활성 사용자 (API 반환값)",
    "total_sessions_30d": "30일 세션 (API 반환값)",
    "total_run_time_hours_30d": "30일 실행 시간 (API 반환값)",
    "exception_count_30d": "30일 예외 건수 (API 반환값)",
}


@dataclass(frozen=True)
class EvidenceIdentity:
    platform: str
    name: str
    identifier: str
    scope: str


def record_identity(record: BaseModel, data: Collection) -> EvidenceIdentity:
    values = record.model_dump(mode="json")
    identifier = next((values[key] for key in (
        "package_id", "agent_id", "identity_id", "blueprint_id", "resource_id",
        "environment_id", "project_id", "budget_id", "subject", "source",
    ) if isinstance(values.get(key), str) and values[key]), "")
    platform = values.get("platform")
    name = values.get("display_name") or values.get("agent_name") or values.get("name")
    resource = next((row for row in data.resources if (
        isinstance(row.get("id"), str) and row["id"].casefold() == identifier.casefold()
    )), {})
    name = name or resource.get("name") or identifier or "범위별 수집 기록"
    scope = "\n".join(str(values[key]) for key in ("subscription_id", "environment_id", "project_id")
                      if values.get(key))
    if "package_id" in values:
        region = values.get("connected_metadata", {}).get("region")
        scope = "Agent 365 등록 패키지" + (f"\n{region}" if region else "")
    if not platform:
        platform = "Microsoft Entra" if "identity_id" in values or "blueprint_id" in values else (
            "Power Platform" if "environment_id" in values or str(values.get("source", "")).startswith("powerplatform.")
            else "Azure" if values.get("subscription_id") or resource else "공통 수집 기록"
        )
    return EvidenceIdentity(PLATFORMS.get(platform, platform), str(name), identifier, scope)


def target_identity(data: Collection, target: TargetAssessment) -> EvidenceIdentity:
    """Resolve explicit IDs only; never join unrelated agents by display name or shared host."""
    subject = target.subject
    platform = str(target.observed.get("platform") or "")
    source = str(target.observed.get("source") or "")
    if source.startswith("agent365_"):
        subject_prefix = subject.split("#", 1)[0]
        candidates: list[BaseModel] = [
            pkg for pkg in (*data.agent365_packages, *data.agent365_tools)
            if pkg.package_id == subject_prefix
        ]
    else:
        candidates = [
            *data.agents, *data.copilot_agents, *data.entra_agent_identities,
            *data.entra_blueprints, *data.deployments, *data.budgets,
            *(environment for read in data.admin_evidence for environment in read.environments),
        ]
    matches = []
    for candidate in candidates:
        identity = record_identity(candidate, data)
        if not identity.identifier:
            continue
        candidate_values = candidate.model_dump()
        identifiers = [identity.identifier]
        if candidate_values.get("agent_id") and candidate_values.get("resource_id"):
            identifiers.append(candidate_values["resource_id"] + "#" + candidate_values["agent_id"])
        if not any(subject == key or subject.startswith(key + "#") for key in identifiers):
            continue
        sid = target.observed.get("subscription_id")
        if sid and candidate_values.get("subscription_id") != sid:
            continue
        if platform and platform not in ("P1", "P2", "P3", "P4", "P5", "P6", "P7") and (
            PLATFORMS.get(platform, platform) != identity.platform
        ):
            continue
        matches.append(identity)
    if len(matches) == 1:
        return matches[0]
    resource_id = target.observed.get("resource_id", subject.split("#", 1)[0])
    resource = next((row for row in data.resources if (
        isinstance(row.get("id"), str) and isinstance(resource_id, str)
        and row["id"].casefold() == resource_id.casefold()
    )), {})
    return EvidenceIdentity(
        PLATFORMS.get(platform, platform) or ("Azure" if resource else "미확인"),
        str(resource.get("name") or subject), str(resource_id) if resource else subject,
        str(target.observed.get("subscription_id") or resource.get("subscriptionId") or ""),
    )


def field_values(value: Any, prefix: str = "") -> Iterator[tuple[str, Any, dict[str, Any] | None]]:
    if isinstance(value, dict):
        statuses = value.get("field_status", {})
        for key, child in value.items():
            if key in ("field_status", "evidence_refs", "detail_evidence_refs", "metadata_evidence_refs"):
                continue
            path = prefix + "." + key if prefix else key
            status = statuses.get(key) if isinstance(statuses, dict) else None
            if status:
                yield path, None, status
            else:
                yield from field_values(child, path)
    elif isinstance(value, list):
        if any(isinstance(child, (dict, list)) for child in value):
            for index, child in enumerate(value):
                yield from field_values(child, f"{prefix}[{index}]")
        else:
            yield prefix, "\n".join("null" if child is None else
                                   str(child).lower() if isinstance(child, bool) else str(child)
                                   for child in value) if value else "[]", None
    else:
        yield prefix, value, None


def settings_text(values: dict[str, Any]) -> str:
    lines = []
    for field, value, _ in field_values(values):
        if field in ("platform", "catalog_platform", "source", "subject_unit", "registry_check", "metadata_profile"):
            continue
        label = FIELD_LABELS.get(field.rsplit(".", 1)[-1], field)
        shown = "미확인 (null)" if value is None else (
            str(value).lower() if isinstance(value, bool) else str(value)
        )
        lines.append(f"{label}: {shown}")
    return "\n".join(lines) or "확인한 설정 없음"
