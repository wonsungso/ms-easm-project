from __future__ import annotations

from typing import Any

from easm_agent.agent365_grading import EXTERNAL_REGISTRY_CHECKS

MENU_PLATFORMS = ("Copilot Studio", "Agent Builder", "MS Foundry", "Amazon Bedrock", "Snowflake")
_REGISTRY_FIELDS = {
    "inventory": "ID·플랫폼·생성 시각",
    "category_record": "업무 분류",
    "display_name_record": "표시 이름",
    "provenance": "등록 출처·유형",
    "lifecycle": "배포 상태",
    "block": "관리자 차단 여부",
    "metadata": "설명 기록",
    "distribution": "조직 배포 범위",
    "definition_detail": "패키지 정의 상세",
    "owner": "등록 소유자 수",
    "audience": "허용·배포·공유 대상",
    "changes": "동일 테넌트 스냅샷 2개 비교",
    "timestamps": "등록부 생성·갱신 시각",
    "active_users_coverage": "30일 활성 사용자 집계",
    "governance_metadata_record": "거버넌스 유형 메타데이터(agenticType)",
    "catalog_tool_governance": "도구·커넥터 카탈로그 차단·허용 범위",
    "agent_identity_binding": "Entra Agent ID 연결(agentIdentityId)",
    "active_user_adoption": "30일 활성 사용자 수",
    "supported_host_record": "지원 호스트 목록",
    "nonblocked_audience": "관리자 차단 여부·전체 사용 허용 범위",
    "session_activity": "30일 세션 수",
    "exception_free_sessions": "30일 세션 수·예외 지표",
    "runtime_session_consistency": "30일 세션 수·누적 실행 시간",
    "telemetry_coverage": "30일 사용자·세션·예외·실행 시간 집계",
    "restricted_availability": "허용 대상 제한",
    "sessions_coverage": "30일 세션 집계",
    "exception_coverage": "30일 예외 집계",
    "run_time_coverage": "30일 실행 시간 집계",
}
_EXTERNAL_FIELDS = {
    "source_time_order": ("원본 생성·수정 시각 순서", "원본 생성·수정 시각 순서"),
    "source_created_at": ("원본 생성 시각", "원본 생성 시각"),
    "source_execution_type": ("원본 실행 유형", "원본 엔진 ID"),
    "source_identity_unique": ("연결 ID·원본 ID 중복", "연결 ID·원본 ID 중복"),
    "source_published": ("원본 Published 상태", "원본 Published 상태"),
    "source_modified_at": ("원본 수정 시각", "원본 수정 시각"),
    "source_runtime_scope": ("원본 런타임 ID", "원본 DB·스키마"),
}
_AZURE_ONLY = "미대상 - Azure 리소스·구독 기준"
_FOUNDRY_ONLY = "미대상 - Foundry 모델 배포 기준"
_POWER_PLATFORM = "Power Platform → Environments / Security → Data policy"
_ACCESS_REGISTRY = "Agent 365 Graph → 허용 대상·차단 여부"
_TENANT_POLICY = "Entra → 조건부 액세스 → 기존 정책의 개별 Agent ID"
_MS_ID_ONLY = "미대상 - Microsoft Entra Agent ID 기준"
_MENUS = {
    "DS-SY-05": (_POWER_PLATFORM, _POWER_PLATFORM, *("미대상 - Power Platform 환경 기준",) * 3),
    "DS-SY-07": (
        "Agents → 대상 → 모델·오케스트레이션 설정",
        "Copilot 인벤토리 API → 모델·오케스트레이션",
        "Foundry → Models → Deployments → 모델·버전",
        "AgentCore → Configuration → Model / 등록부 연결 모델",
        "미대상 - Snowflake 모델은 이 항목 분모 밖",
    ),
    "DS-SY-08": (
        "Agents → 대상 → Settings → Security → Authentication / Share",
        "Microsoft 365 Copilot → 대상 → Share / 인증은 인벤토리 API",
        "Azure Portal → Foundry 계정 → Networking → 인바운드",
        _ACCESS_REGISTRY, _ACCESS_REGISTRY,
    ),
    "DS-SY-09": (
        "Agents → 대상 → Tools → 활성 커넥터 사용자 동의",
        "인벤토리 API → 활성 커넥터가 있을 때만 사용자 동의",
        "Foundry → Agents → 대상 → Tools → MCP 승인",
        "미대상 - Foundry MCP·Copilot 커넥터 기준",
        "미대상 - Foundry MCP·Copilot 커넥터 기준",
    ),
    "DS-SY-10": (
        "미대상 - Foundry 도구·Snowflake endpoint 기준",
        "미대상 - Foundry 도구·Snowflake endpoint 기준",
        "Foundry → Agents → 대상 → Tools → 외부 URL",
        "미대상 - 이 항목의 연결 endpoint는 Snowflake만 포함",
        "Snowsight → Agent Studio → 대상 → API endpoint / 연결 정의 대조",
    ),
    "BI-SY-13": (
        "Agents → 대상 → 기존 Evaluations / 완료 상태",
        "평가 API 대상 하니스·승인 화면 증적만 확인 / 없으면 미대상",
        "Foundry → 프로젝트 → Evaluations → 완료 실행",
        "미대상 - Bedrock 자체 평가는 참고",
        "미대상 - Snowsight Evaluations는 참고",
    ),
    "BI-SY-15": (
        _FOUNDRY_ONLY, _FOUNDRY_ONLY,
        "Foundry → Models → Deployments → 필터 연결 / Guardrails 대조",
        _FOUNDRY_ONLY, _FOUNDRY_ONLY,
    ),
    "BI-SY-16": (
        "Agents → 대상 → 마지막 게시 기록",
        "Copilot 인벤토리 API → 마지막 게시 기록",
        "Foundry → Agents → 대상 → 버전",
        "Agent 365 Graph → 등록 버전 / AgentCore 버전은 참고",
        "Agent 365 Graph → 등록 버전 / Snowsight 버전 이력은 참고",
    ),
    "DP-SY-20": (
        "인벤토리 Agent ID → Entra → Agent identities·청사진 대조",
        "미대상 - Agent Builder 제품 ID는 Entra Agent ID 아님",
        "Entra → Agent identities·청사진 / Foundry 태그 대조",
        "Agent 365 Graph → 연결 ID·Bedrock 원본 ID",
        "Agent 365 Graph → 연결 ID·Snowflake 원본 ID",
    ),
    "OE-SY-27": (
        "Agents → 대상 → Settings → Security → Authentication",
        "Copilot 인벤토리 API → 인증 유형",
        "Azure Portal → Foundry 계정 → Identity / IAM / 키 사용 설정",
        "미대상 - AWS IAM은 참고",
        "미대상 - Snowflake 인증·역할은 참고",
    ),
    "OE-SY-30": (
        "Power Platform 관리 센터 → Manage → Environments → 지역",
        "Power Platform 관리 센터 → Manage → Environments → 지역",
        "Azure Portal → Foundry 지역 / Log Analytics 보존",
        "Agent 365 Graph → 연결 리전 / AgentCore 상단 리전 대조",
        "미대상 - Snowflake 리전·보존은 이 항목 분모 밖",
    ),
    "OE-SY-31": (
        _TENANT_POLICY, "미대상 - 개별 Entra Agent ID 없음", _TENANT_POLICY, _MS_ID_ONLY, _MS_ID_ONLY,
    ),
}
_AZURE_MENUS = {
    "OE-SY-28": "Azure Portal → Monitor → Alerts → Alert rules",
    "OE-SY-29": "Azure Portal → Monitor → Alerts → 대상 규칙 → Actions",
    "OT-SY-36": "Azure Portal → Cost Management → Cost analysis",
    "OT-SY-37": "Azure Portal → Defender for Cloud → Environment settings → Defender plans",
    "OT-SY-38": "Azure Portal → Cost Management → Budgets → 실제·예측 알림",
}


def platform_menu_rows(code: str, definition: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    if definition.get("classification") == "metric_only":
        return ()
    check = definition.get("registry_check")
    if definition.get("governance_review"):
        approved = "승인된 운영 기록 내보내기 → 해당 항목과 원천 증적 대조"
        routes = (("미대상 - 외부 연결 게시 상태 기준",) * 3 + (approved, approved)
                  if code == "DP-SY-22" else (approved,) * len(MENU_PLATFORMS))
    elif definition.get("evaluation_version_match"):
        other = "미대상 - Foundry Agent ID·버전 대조 기준"
        routes = (other, other, "Foundry → Agents의 ID·버전과 Evaluations 실행 기록 대조", other, other)
    elif check in EXTERNAL_REGISTRY_CHECKS:
        missing = "미대상 - Bedrock·Snowflake 연결 패키지만 평가"
        bedrock, snowflake = _EXTERNAL_FIELDS[check]
        routes = (missing, missing, missing, f"Agent 365 Graph → {bedrock}", f"Agent 365 Graph → {snowflake}")
    elif check in _REGISTRY_FIELDS:
        route = f"Agent 365 Graph → {_REGISTRY_FIELDS[check]}"
        if check == "catalog_tool_governance":
            external_missing = "미대상 - Agent 365 도구·커넥터 카탈로그 기준"
            routes = (route, route, route, external_missing, external_missing)
        elif check in ("lifecycle", "metadata", "provenance"):
            external_route = route + "·연결 정의"
            routes = (route, route, route, external_route, external_route)
        else:
            routes = (route,) * len(MENU_PLATFORMS)
    elif code in _AZURE_MENUS:
        routes = (_AZURE_ONLY, _AZURE_ONLY, _AZURE_MENUS[code], _AZURE_ONLY, _AZURE_ONLY)
    else:
        routes = _MENUS.get(code, ())
    return tuple(zip(MENU_PLATFORMS, routes, strict=True)) if routes else ()
