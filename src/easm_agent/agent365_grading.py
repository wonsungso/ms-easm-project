"""Platform-specific assessment of documented connected-agent catalog records."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from easm_agent.models import Agent365Package, Collection, TargetAssessment, try_timestamp

REGISTRY_PROFILE = "agent365_registry"
REGISTRY_PROFILES = (REGISTRY_PROFILE, "agent365_registry_v2")
REGISTRY_CHECKS = {
    "DM-SY-01": "inventory", "DS-SY-06": "provenance", "BI-SY-12": "lifecycle",
    "BI-SY-14": "block", "BI-SY-17": "metadata", "BI-SY-18": "distribution",
    "OE-SY-24": "owner", "OE-SY-25": "audience", "OE-SY-26": "changes", "OT-SY-35": "timestamps",
}
AUTOMATIC_REGISTRY_CHECKS = {
    "DM-SY-02": "source_created_at",
    "DM-SY-03": "category_record",
    "DM-SY-04": "display_name_record",
    "DS-SY-11": "source_execution_type",
    "BI-SY-19": "definition_detail",
    "DP-SY-21": "source_identity_unique",
    "DP-SY-22": "source_published",
    "DP-SY-23": "source_modified_at",
    "OE-SY-32": "active_users_coverage",
    "OE-SY-33": "restricted_availability",
    "OE-SY-34": "source_runtime_scope",
    "OT-SY-39": "sessions_coverage",
    "OT-SY-40": "exception_coverage",
    "OT-SY-41": "run_time_coverage",
}
SYSTEM_REGISTRY_CHECKS = {
    "DM-SY-04": "governance_metadata_record",
    "BI-SY-19": "catalog_tool_governance",
    "DP-SY-22": "source_time_order",
    "DP-SY-23": "agent_identity_binding",
    "OE-SY-32": "telemetry_coverage",
    "OE-SY-33": "nonblocked_audience",
    "OT-SY-39": "session_activity",
    "OT-SY-40": "exception_free_sessions",
    "OT-SY-41": "active_user_adoption",
}
LEGACY_SYSTEM_REGISTRY_CHECKS = {
    "DM-SY-04": "supported_host_record",
    "OT-SY-41": "runtime_session_consistency",
}
EXTERNAL_REGISTRY_CHECKS = frozenset({
    "source_created_at", "source_execution_type", "source_identity_unique",
    "source_published", "source_modified_at", "source_runtime_scope", "source_time_order",
})
_TELEMETRY_FIELDS = {
    "active_users_coverage": "active_users_30d",
    "sessions_coverage": "total_sessions_30d",
    "exception_coverage": "exception_count_30d",
    "run_time_coverage": "total_run_time_hours_30d",
}

CONNECTED_PLATFORMS = {"AmazonBedrock": "P5", "SnowflakeAI": "P6"}
CHECKS = {
    "DS-SY-07": "source_model_record",
    "DS-SY-08": "access_record",
    "DS-SY-10": "agent_endpoint_https",
    "BI-SY-16": "version_record",
    "BI-SY-17": "owner_record",
    "DP-SY-20": "source_identity_record",
    "OE-SY-30": "source_region_record",
}
PROVIDERS = {
    "source_model_record": {"AmazonBedrock"},
    "source_region_record": {"AmazonBedrock"},
    "agent_endpoint_https": {"SnowflakeAI"},
}


def is_automatic_registry_check(code: str, check: str) -> bool:
    return check in (
        SYSTEM_REGISTRY_CHECKS.get(code),
        LEGACY_SYSTEM_REGISTRY_CHECKS.get(code),
        AUTOMATIC_REGISTRY_CHECKS.get(code),
    )


def registry_targets(data: Collection, code: str, criteria: dict[str, Any]) -> list[TargetAssessment]:
    check = criteria["items"][code]["registry_check"]
    if is_automatic_registry_check(code, check):
        return _automatic_registry_targets(data, check, criteria)
    if check != REGISTRY_CHECKS.get(code):
        raise ValueError(f"{code}: 지원하지 않는 공통 등록부 점검 {check}")
    platforms = criteria["registry_platforms"]
    agent_types = set(criteria["registry_agent_element_types"])
    now = try_timestamp(data.facts.get("agent365_collected_at"))
    comparison = data.facts.get("agent365_comparison", {})
    previous_at = try_timestamp(comparison.get("previous_observed_at"))
    compared_at = try_timestamp(comparison.get("observed_at"))
    entries = []
    for package in data.agent365_packages:
        if package.platform not in platforms:
            continue
        refs = list(package.evidence_refs)
        metadata = package.connected_metadata
        external = package.platform in CONNECTED_PLATFORMS
        observed: dict[str, Any] = {
            "platform": platforms[package.platform], "catalog_platform": package.platform,
            "source": "agent365_registry", "subject_unit": "registered_agent_package", "registry_check": check,
        }
        value: bool | None = None
        reason = "공통 등록부 항목의 필수 API 필드 미확인"
        element_types = package.element_types
        if element_types is not None and not agent_types.intersection(kind.casefold() for kind in element_types):
            entries.append(TargetAssessment(
                subject=package.package_id, status="excluded", observed=observed,
                reason="명시적으로 확인된 비 Agent 패키지 - 도구·앱을 Agent로 채점하지 않음", evidence_refs=refs,
            ))
            continue
        if check == "inventory":
            created = try_timestamp(package.created_at)
            observed.update(package_id_present=bool(package.package_id), created_at=created)
            value = bool(package.package_id and package.platform) if created is not None else None
        elif check == "provenance":
            observed.update(package_type=package.package_type, registration_type=metadata.registration_type,
                            registration_provider=metadata.registration_provider, origin_store=metadata.origin_store)
            if package.package_type in criteria["registry_package_types"]:
                value = True
                if external:
                    refs.extend(package.detail_evidence_refs)
                    value = True if all((metadata.registration_type, metadata.registration_provider,
                                         metadata.origin_store)) else None
        elif check == "lifecycle":
            observed.update(published_status=metadata.published_status, deployed_to=package.deployed_to)
            if external:
                refs.extend(package.detail_evidence_refs)
                value = True if metadata.published_status in criteria["registry_published_statuses"] else None
            else:
                value = True if package.deployed_to in criteria["registry_acquire_statuses"] else None
        elif check == "block":
            observed["is_blocked"] = package.is_blocked
            value = True if type(package.is_blocked) is bool else None
        elif check == "metadata":
            refs.extend(package.detail_evidence_refs)
            present = metadata.content_presence.get("Instructions_present") if external else package.description_present
            observed["instruction_present" if external else "description_present"] = present
            value = present if type(present) is bool else None
        elif check == "distribution":
            observed.update(deployed_to=package.deployed_to,
                            acquire_count=package.audience_counts.get("acquireUsersAndGroups"))
            if package.deployed_to in criteria["registry_acquire_statuses"]:
                value = True
                if package.deployed_to == "acquiredForSome":
                    refs.extend(package.detail_evidence_refs)
                    count = package.audience_counts.get("acquireUsersAndGroups")
                    value = count > 0 if count is not None else None
        elif check == "owner":
            observed["catalog_owner_count"] = package.owner_count
            value = package.owner_count > 0 if package.owner_count is not None else None
            if value is False:
                reason = "등록부 소유자 0개 - 책임 주체 미지정"
        elif check == "audience":
            refs.extend(package.detail_evidence_refs)
            observed.update(audience_counts=package.audience_counts, audience_type_counts=package.audience_type_counts)
            values = []
            for field in criteria["registry_audience_fields"]:
                count, types = package.audience_counts.get(field), package.audience_type_counts.get(field)
                values.append(
                    count == types["user"] + types["group"]
                    if count is not None and types is not None and set(types) == {"user", "group"} else None
                )
            value = all(values) if None not in values else None
        elif check == "changes":
            refs.extend(comparison.get("evidence_refs", []))
            observed.update(previous_observed_at=previous_at, observed_at=compared_at,
                            comparison_status=comparison.get("status"))
            value = True if (
                comparison.get("status") == "compared" and now is not None and compared_at == now
                and previous_at is not None and previous_at < now
                and package.package_id in comparison.get("observed_package_ids", [])
                and comparison.get("evidence_refs")
            ) else None
            reason = "동일 테넌트의 완료된 이전·현재 API 스냅샷 비교 또는 대상별 비교 근거 미확인"
        elif check == "timestamps":
            created, modified = try_timestamp(package.created_at), try_timestamp(package.last_modified_at)
            observed.update(created_at=created, last_modified_at=modified, collected_at=now)
            value = created <= modified <= now if all((created, modified, now)) else None
            if value is False:
                reason = "생성·수정·API 관측 시각의 순서 불일치"
        detail_needed = check in ("metadata", "audience") or external and check in ("provenance", "lifecycle") \
            or check == "distribution" and package.deployed_to == "acquiredForSome"
        if not package.evidence_refs or detail_needed and (
            not package.detail_read_completed or not package.detail_evidence_refs
        ):
            value, reason = None, "항목의 직접 API 조회 완료·증적 참조 미확인"
        if element_types is None:
            value, reason = None, "Agent 종류 필드 미확인 - 앱·도구와 구분 불가"
        if data.facts.get("agent365_registry_complete") is not True:
            value, reason = None, "Agent 365 목록 수집 미완료"
        entries.append(TargetAssessment(
            subject=package.package_id, observed=observed,
            status="compliant" if value is True else "non_compliant" if value is False else "unknown",
            contribution=int(value) if value is not None else None,
            reason=None if value is True else reason,
            evidence_refs=sorted(set(refs)),
        ))
    return entries


def _digest(value: str | None) -> str | None:
    return value.lower() if isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9]{64}", value) else None


def _source_key(package: Agent365Package) -> tuple[str, str, str] | None:
    metadata = package.connected_metadata
    connection = _digest(metadata.connection_id_sha256)
    source = _digest(metadata.source_agent_id_sha256)
    if package.platform and connection and source and package.detail_read_completed and package.detail_evidence_refs:
        return package.platform, connection, source
    return None


def _automatic_registry_targets(
    data: Collection, check: str, criteria: dict[str, Any],
) -> list[TargetAssessment]:
    if check == "catalog_tool_governance":
        entries: list[TargetAssessment] = []
        allow_statuses = set(criteria["registry_allow_statuses"])
        complete = data.facts.get("agent365_registry_complete") is True
        for tool in data.agent365_tools:
            observed: dict[str, Any] = {
                "platform": "catalog_tool",
                "catalog_platform": tool.platform,
                "source": "agent365_registry",
                "subject_unit": "catalog_tool_package",
                "registry_check": check,
                "catalog_tool_types": list(tool.catalog_tool_types),
                "is_blocked": tool.is_blocked,
                "available_to": tool.available_to,
            }
            refs = sorted(set(tool.evidence_refs))
            value: bool | None = None
            reason = "도구·커넥터 카탈로그의 필수 API 필드 미확인"
            if not complete:
                reason = "Agent 365 목록 수집 미완료"
            elif not refs:
                reason = "목록 API 증적 참조 미확인"
            elif (
                type(tool.is_blocked) is bool
                and tool.available_to in allow_statuses
                and not {"is_blocked", "available_to"}.intersection(tool.field_status)
            ):
                value = tool.is_blocked is True or tool.available_to != "allowedForAll"
                if value is False:
                    reason = "차단되지 않은 도구·커넥터가 모든 대상에 허용됨"
            entries.append(TargetAssessment(
                subject=tool.package_id, observed=observed,
                status="compliant" if value is True else "non_compliant" if value is False else "unknown",
                contribution=int(value) if value is not None else None,
                reason=None if value is True else reason, evidence_refs=refs,
            ))
        return entries
    platforms = criteria["registry_platforms"]
    agent_types = set(criteria["registry_agent_element_types"])
    external_only = check in EXTERNAL_REGISTRY_CHECKS
    entries = []
    packages = [package for package in data.agent365_packages if package.platform in platforms]
    uniqueness_counts = Counter(
        key for package in packages
        if package.platform in CONNECTED_PLATFORMS and package.evidence_refs
        and any(kind.casefold() in agent_types for kind in package.element_types or [])
        and (key := _source_key(package)) is not None
    ) if check == "source_identity_unique" else Counter()
    for package in packages:
        observed: dict[str, Any] = {
            "platform": platforms[package.platform], "catalog_platform": package.platform,
            "source": "agent365_registry", "subject_unit": "registered_agent_package", "registry_check": check,
        }
        refs = list(package.evidence_refs)
        if external_only and package.platform not in CONNECTED_PLATFORMS:
            exclusion = "외부 연결 원본 범위 밖"
        elif package.element_types is not None and not any(
            kind.casefold() in agent_types for kind in package.element_types
        ):
            exclusion = "명시적으로 확인된 비 Agent 패키지"
        elif check == "nonblocked_audience" and package.is_blocked is True and "is_blocked" not in package.field_status:
            exclusion = "관리자가 차단한 Agent는 사용 허용 범위 측정 대상 아님"
        elif (check == "exception_free_sessions" and package.detail_read_completed and package.detail_evidence_refs
              and package.total_sessions_30d == 0 and "total_sessions_30d" not in package.field_status):
            exclusion = "최근 30일 세션 없는 Agent는 세션 대상 예외 측정에서 제외"
        else:
            exclusion = None
        if exclusion:
            entries.append(TargetAssessment(
                subject=package.package_id, status="excluded", observed=observed,
                reason=exclusion, evidence_refs=refs,
            ))
            continue
        detail_needed = (
            external_only or check in _TELEMETRY_FIELDS
            or check in ("category_record", "definition_detail", "telemetry_coverage",
                         "session_activity", "exception_free_sessions",
                         "runtime_session_consistency", "active_user_adoption")
            or (check == "supported_host_record" and package.metadata_field_sources.get("supported_hosts") == "detail")
            or package.metadata_field_sources.get("element_types") == "detail"
        )
        if detail_needed:
            refs.extend(package.detail_evidence_refs)
        value: bool | None = None
        reason = "등록부 항목의 필수 API 필드 미확인"
        if data.facts.get("agent365_registry_complete") is not True:
            reason = "Agent 365 목록 수집 미완료"
        elif not package.evidence_refs:
            reason = "목록 API 증적 참조 미확인"
        elif package.element_types is None:
            reason = "Agent 종류 필드 미확인 - 앱·도구와 구분 불가"
            status = package.field_status.get("element_types")
            if status:
                observed["field_reason"] = status.reason
        elif detail_needed and (not package.detail_read_completed or not package.detail_evidence_refs):
            reason = "상세 API 조회 완료·증적 참조 미확인"
            status = package.field_status.get("active_users_30d")
            if not package.detail_read_completed and status:
                observed["field_reason"] = status.reason
        else:
            value, reason = _automatic_registry_value(
                package, check, criteria, uniqueness_counts, observed, data.facts.get("agent365_collected_at"),
            )
        entries.append(TargetAssessment(
            subject=package.package_id, observed=observed,
            status="compliant" if value is True else "non_compliant" if value is False else "unknown",
            contribution=int(value) if value is not None else None,
            reason=None if value is True else reason, evidence_refs=sorted(set(refs)),
        ))
    return entries


def _automatic_registry_value(
    package: Agent365Package, check: str, criteria: dict[str, Any],
    counts: Counter[tuple[str, str, str]], observed: dict[str, Any], collected_at: Any,
) -> tuple[bool | None, str]:
    metadata = package.connected_metadata
    missing = "등록부 항목의 필수 API 필드 미확인"
    if check in (
        "telemetry_coverage", "session_activity", "exception_free_sessions",
        "runtime_session_consistency", "active_user_adoption",
    ):
        fields = {
            "telemetry_coverage": tuple(_TELEMETRY_FIELDS.values()),
            "session_activity": ("total_sessions_30d",),
            "exception_free_sessions": ("total_sessions_30d", "exception_count_30d"),
            "runtime_session_consistency": ("total_sessions_30d", "total_run_time_hours_30d"),
            "active_user_adoption": ("active_users_30d",),
        }[check]
        observed.update({field: getattr(package, field) for field in fields})
        unavailable = [field for field in fields if getattr(package, field) is None or field in package.field_status]
        if unavailable:
            observed["missing_telemetry_fields"] = unavailable
            for field in unavailable:
                if status := package.field_status.get(field):
                    observed["field_reason"] = status.reason
                    break
            return None, "30일 운영 지표의 필수 집계값 미확인"
        sessions = package.total_sessions_30d
        runtime = package.total_run_time_hours_30d
        if check == "session_activity":
            assert sessions is not None
            return sessions > 0, "최근 30일 세션 0건"
        if check == "active_user_adoption":
            active_users = package.active_users_30d
            assert active_users is not None
            return active_users > 0, "최근 30일 활성 사용자 0명"
        if check == "exception_free_sessions":
            return package.exception_count_30d == 0, "세션이 관측된 Agent에서 예외 지표가 0이 아님"
        if check == "runtime_session_consistency":
            assert sessions is not None and runtime is not None
            return (sessions > 0) == (runtime > 0), (
                "세션과 실행 시간의 양수 여부가 일치하지 않음"
            )
        return True, ""
    if check == "governance_metadata_record":
        observed["governance"] = package.governance
        status = package.field_status.get("governance")
        if status and status.reason != "not_found":
            observed["field_reason"] = status.reason
            return None, missing
        return bool(package.governance and package.governance.strip()), "거버넌스 유형 메타데이터 미기록"
    if check == "agent_identity_binding":
        observed["agent_identity_id_present"] = bool(package.agent_identity_id)
        status = package.field_status.get("agent_identity_id")
        if status and status.reason != "not_found":
            observed["field_reason"] = status.reason
            return None, missing
        return bool(package.agent_identity_id and package.agent_identity_id.strip()), "등록부에 Entra Agent ID 미연결"
    if check == "supported_host_record":
        hosts = package.supported_hosts
        observed["supported_host_count"] = len(hosts) if hosts is not None else None
        if hosts is None or "supported_hosts" in package.field_status:
            return None, missing
        return any(host.strip() for host in hosts), "지원 호스트 목록의 유효한 값 0개"
    if check == "nonblocked_audience":
        observed.update(is_blocked=package.is_blocked, available_to=package.available_to)
        if package.is_blocked is not False or package.available_to not in criteria["registry_allow_statuses"] \
                or {"available_to", "is_blocked"}.intersection(package.field_status):
            return None, missing
        return package.available_to != "allowedForAll", "차단되지 않은 Agent가 모든 대상에 허용됨"
    if check == "source_time_order":
        created, modified = metadata.created_at, metadata.modified_at
        observed.update(source_created_at=created, source_modified_at=modified)
        instant = try_timestamp(collected_at)
        if created is None or modified is None or instant is None \
                or {"created_at", "modified_at"}.intersection(metadata.field_status):
            return None, missing
        return created <= modified <= instant, "원본 생성·수정 시각 순서가 유효하지 않음"
    if check in ("source_created_at", "source_modified_at"):
        field = "created_at" if check == "source_created_at" else "modified_at"
        value = try_timestamp(getattr(metadata, field))
        observed["source_" + field] = value
        statuses = metadata.field_status
    elif check == "category_record":
        field, value, statuses = "category_count", package.category_count, package.field_status
        observed[field] = value
        if value is not None:
            return value > 0, "등록 패키지의 분류 수 0개"
    elif check == "display_name_record":
        field, value, statuses = "display_name", package.display_name, package.field_status
        observed["display_name_present"] = bool(value.strip()) if value is not None else None
        if value is not None:
            return bool(value.strip()), "등록 패키지의 표시 이름이 비어 있음"
    elif check == "source_execution_type":
        if package.platform == "AmazonBedrock":
            field, value, statuses = "agent_subtype", metadata.agent_subtype, metadata.field_status
            observed["agent_subtype_present"] = bool(value and value.strip())
            value = value.strip() if value else None
        else:
            field, statuses = "mac.engineId", metadata.field_status
            value = _digest(metadata.identifiers_sha256.get(field))
            observed["engine_id_digest_present"] = value is not None
    elif check == "definition_detail":
        detail_fields = {
            field: package.detail_field_inventory.get(field)
            for field in ("displayName", "elementTypes", "availableTo", "version")
        }
        observed.update(detail_read_completed=True, definition_field_statuses=detail_fields)
        values = (
            package.display_name, package.element_types, package.version, package.available_to,
        )
        return (
            True if all(detail_fields[field] == "present" for field in detail_fields)
            and all(values)
            and package.display_name and package.display_name.strip()
            and package.version and package.version.strip()
            and package.available_to in criteria["registry_allow_statuses"] else None,
            "상세 응답의 안전한 기본 정의 필드 미확인",
        )
    elif check == "source_identity_unique":
        key = _source_key(package)
        if key is not None:
            observed["matching_source_key_count"] = counts[key]
            return counts[key] == 1, "동일 제공자·연결·원본 Agent ID 조합이 중복됨"
        field = "connection_id_sha256" if not _digest(metadata.connection_id_sha256) else "source_agent_id_sha256"
        value, statuses = None, metadata.field_status
    elif check == "source_published":
        field, value, statuses = "published_status", metadata.published_status, metadata.field_status
        observed[field] = value
        if value in criteria["registry_published_statuses"]:
            return value == "Published", "원본 게시 상태가 Published가 아님"
        value = None
    elif check == "restricted_availability":
        field, value, statuses = "available_to", package.available_to, package.field_status
        observed[field] = value
        if value in criteria["registry_allow_statuses"]:
            return value in ("allowedForSome", "allowedForNone"), "등록 Agent가 모든 대상에 허용됨"
        value = None
    elif check == "source_runtime_scope":
        fields = ("mac.agentRuntimeId",) if package.platform == "AmazonBedrock" else (
            "mac.snowflakeDatabase", "mac.snowflakeSchema",
        )
        present = {field: _digest(metadata.identifiers_sha256.get(field)) is not None for field in fields}
        observed["source_scope_digest_present"] = present
        return True if all(present.values()) else None, missing
    else:
        field = _TELEMETRY_FIELDS[check]
        value, statuses = getattr(package, field), package.field_status
        observed[field] = value
    if status := statuses.get(field):
        observed["field_reason"] = status.reason
        return None, missing
    return True if value is not None and value != "" else None, missing


def connected_targets(data: Collection, code: str, check: str | None) -> list[TargetAssessment]:
    if check is not None and check != CHECKS.get(code):
        raise ValueError(f"{code}: 지원되지 않는 외부 플랫폼 점검 분기 {check}")
    entries = []
    for package in data.agent365_packages:
        if package.platform not in CONNECTED_PLATFORMS:
            continue
        active_check = check if package.platform in PROVIDERS.get(check, CONNECTED_PLATFORMS) else None
        observed: dict[str, Any] = {
            "platform": package.platform,
            "source": "agent365_catalog",
            "subject_unit": "synchronized_package",
        }
        refs = package.evidence_refs
        metadata = package.connected_metadata
        value: bool | None = None
        reason = "Agent 365 API가 이 항목의 필수 구성·기록 필드를 제공하지 않음"
        if active_check in ("source_model_record", "source_identity_record", "source_region_record", "agent_endpoint_https"):
            refs = package.detail_evidence_refs
            observed["metadata_profile"] = "connected_definition_v1"
            observed["subject_unit"] = "synchronized_package"
            reason = "Agent 365 연결 정의의 필수 필드 미확인"
            if package.detail_read_completed:
                if active_check == "source_model_record":
                    observed["source_model_identifier"] = metadata.model_identifier
                    value = True if metadata.model_identifier else None
                elif active_check == "source_region_record":
                    observed["source_region"] = metadata.region
                    value = True if metadata.region else None
                elif active_check == "source_identity_record":
                    observed.update(
                        source_agent_id_sha256=metadata.source_agent_id_sha256,
                        connection_id_sha256=metadata.connection_id_sha256,
                    )
                    value = True if metadata.source_agent_id_sha256 and metadata.connection_id_sha256 else None
                elif metadata.endpoint_https is not None and data.facts.get("agent365_registry_complete") is True:
                    for index, compliant in enumerate(metadata.endpoint_https):
                        entries.append(TargetAssessment(
                            subject=f"{package.package_id}#endpoint-{index + 1}",
                            observed={**observed, "subject_unit": "agent_endpoint", "https_without_userinfo": compliant},
                            status="compliant" if compliant else "non_compliant",
                            contribution=int(compliant),
                            reason=None if compliant else "Agent endpoint HTTPS·URL 인증정보 없음 조건 미충족",
                            evidence_refs=refs,
                        ))
                    continue
        elif active_check == "access_record":
            observed.update(available_to=package.available_to, is_blocked=package.is_blocked)
            if package.available_to in ("allowedForAll", "allowedForSome", "allowedForNone") \
                    and type(package.is_blocked) is bool:
                value = package.is_blocked is True or package.available_to != "allowedForAll"
            reason = (
                "차단되지 않은 외부 연결 Agent가 모든 대상에 허용됨"
                if value is False else "Agent 365 접근·차단 구성 필드 미확인"
            )
        elif active_check == "version_record":
            observed["catalog_version"] = package.version
            value = bool(package.version) if package.version is not None else None
            reason = "Agent 365 등록 버전 필드 미확인"
        elif active_check == "owner_record":
            observed["catalog_owner_count"] = package.owner_count
            value = package.owner_count > 0 if package.owner_count is not None else None
            reason = "Agent 365 등록부 소유자 수 미확인"
        if active_check and data.facts.get("agent365_registry_complete") is not True:
            value, reason = None, "Agent 365 목록 수집 미완료"
        status = "excluded" if active_check is None else (
            "compliant" if value is True else "non_compliant" if value is False else "unknown"
        )
        entries.append(TargetAssessment(
            subject=package.package_id, observed=observed, status=status,
            contribution=int(value) if value is not None else None,
            reason=None if value is True else (
                "등록부 소유자 없음" if active_check == "owner_record" and value is False else reason
            ),
            evidence_refs=refs,
        ))
    return entries
