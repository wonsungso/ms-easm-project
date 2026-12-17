from __future__ import annotations

from typing import Any

from easm_agent.agent365_grading import EXTERNAL_REGISTRY_CHECKS

MENU_PLATFORMS = ("Copilot Studio", "Agent Builder", "MS Foundry", "Amazon Bedrock", "Snowflake")
_REGISTRY_FIELDS = {
    "inventory": "M365 관리 센터 → 모든 에이전트(All agents) → 레지스트리(Registry) / Graph (ID·플랫폼·생성 시각)",
    "category_record": "M365 관리 센터 → 대상 → 세부 정보(Details) → 속성 / Graph (업무 분류)",
    "display_name_record": "M365 관리 센터 → 모든 에이전트(All agents) / Graph (표시 이름)",
    "provenance": "M365 관리 센터 → 모든 에이전트(All agents) → 게시자 유형·플랫폼 / Graph (등록 출처·유형)",
    "lifecycle": "M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (배포 상태)",
    "block": "M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (관리자 차단 여부)",
    "metadata": "M365 관리 센터 → 대상 → 세부 정보(Details) → 이 에이전트 정보 / Graph (설명 기록)",
    "distribution": "M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치 / Graph (조직 배포 범위)",
    "definition_detail": "M365 관리 센터 → 대상 → 세부 정보(Details) → 지침·속성 / Graph (패키지 정의 상세)",
    "owner": "M365 관리 센터 → 모든 에이전트(All agents) → 소유자 없음·담당자 / Graph (등록 소유자 수)",
    "audience": "M365 관리 센터 → 대상 → 사용자(Users) → 공유 대상 / Graph (허용·배포·공유 대상)",
    "changes": "Agent 365 Graph → 동일 테넌트 스냅샷 2개 비교",
    "timestamps": "M365 관리 센터 → 대상 → 세부 정보(Details) → 만들어짐·업데이트 / Graph (생성·갱신 시각)",
    "active_users_coverage": "M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자 / Graph (30일 활성 사용자 집계)",
    "governance_metadata_record": "M365 관리 센터 → 대상 → 세부 정보(Details) → 게시자 유형·속성 / Graph (agenticType)",
    "catalog_tool_governance": "M365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Graph (도구·커넥터 상태·게시자)",
    "agent_identity_binding": "M365 관리 센터 → 대상 → 세부 정보(Details) → Entra 에이전트 ID / Graph (agentIdentityId)",
    "active_user_adoption": "M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자(Active users) / Graph (30일 활성 사용자 수)",
    "supported_host_record": "M365 관리 센터 → 대상 → 세부 정보(Details) → 채널·환경 / Graph (지원 호스트 목록)",
    "nonblocked_audience": "M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치·공유 대상 / Graph (차단·허용 범위)",
    "session_activity": "M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 수)",
    "exception_free_sessions": "M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 세션·예외 지표)",
    "runtime_session_consistency": "M365 관리 센터 → 대상 → 활성(Activity) → 에이전트 런타임 / Graph (30일 세션·실행 시간)",
    "telemetry_coverage": "M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자·총 세션 수 / Graph (30일 4종 집계)",
    "restricted_availability": "M365 관리 센터 → 대상 → 사용자(Users) / Graph (허용 대상 제한)",
    "sessions_coverage": "M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 집계)",
    "exception_coverage": "M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 예외 집계)",
    "run_time_coverage": "M365 관리 센터 → 대상 → 활성(Activity) → 에이전트 런타임 / Graph (30일 실행 시간 집계)",
}
_EXTERNAL_FIELDS = {
    "source_time_order": (
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 생성·수정 시각 순서)",
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 생성·수정 시각 순서)",
    ),
    "source_created_at": (
        "AgentCore → 빌드(Build) → 런타임(Runtime) → 대상 → 구성(Configuration) / Graph (원본 생성 시각)",
        "Snowsight → AI → Agent Studio → Agents → 대상 → Configuration / Graph (원본 생성 시각)",
    ),
    "source_execution_type": (
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 실행 유형)",
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 엔진 ID)",
    ),
    "source_identity_unique": (
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (연결·원본 ID 중복)",
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (연결·원본 ID 중복)",
    ),
    "source_published": (
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 Published 상태)",
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 Published 상태)",
    ),
    "source_modified_at": (
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 수정 시각)",
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 수정 시각)",
    ),
    "source_runtime_scope": (
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 런타임 ID)",
        "M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 DB·스키마)",
    ),
}
_AZURE_ONLY = "미대상 - Azure 리소스·구독 기준"
_FOUNDRY_ONLY = "미대상 - Foundry 모델 배포 기준"
_POWER_PLATFORM = "Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) / 보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy)"
_ACCESS_REGISTRY = "Agent 365 Graph → 허용 대상·차단 여부"
_TENANT_POLICY = "Entra → 조건부 액세스(Conditional Access) → 정책(Policies) → 기존 정책의 개별 Agent ID"
_MS_ID_ONLY = "미대상 - Microsoft Entra Agent ID 기준"
_MENUS = {
    "DS-SY-05": (_POWER_PLATFORM, _POWER_PLATFORM, *("미대상 - Power Platform 환경 기준",) * 3),
    "DS-SY-07": (
        "에이전트(Agents) → 대상 → 모델·오케스트레이션 설정",
        "Copilot 인벤토리 API → 모델·오케스트레이션",
        "Foundry → 모델(Models) → 배포(Deployments) → 모델·버전",
        "AgentCore → 빌드(Build) → 런타임(Runtime) → 대상 → 구성(Configuration) → 모델 / 등록부 연결 모델",
        "미대상 - Snowflake 모델은 이 항목 분모 밖",
    ),
    "DS-SY-08": (
        "에이전트(Agents) → 대상 → 설정(Settings) → 보안(Security) → 인증(Authentication) / 공유(Share)",
        "Microsoft 365 Copilot → 대상 → 공유(Share) / 인증은 인벤토리 API",
        "Azure Portal → Foundry 계정 → 네트워킹(Networking) → 인바운드",
        _ACCESS_REGISTRY, _ACCESS_REGISTRY,
    ),
    "DS-SY-09": (
        "에이전트(Agents) → 대상 → 도구(Tools) → 활성 커넥터 사용자 동의",
        "인벤토리 API → 활성 커넥터가 있을 때만 사용자 동의",
        "Foundry → 에이전트(Agents) → 대상 → 도구(Tools) → MCP 승인",
        "미대상 - Foundry MCP·Copilot 커넥터 기준",
        "미대상 - Foundry MCP·Copilot 커넥터 기준",
    ),
    "DS-SY-10": (
        "미대상 - Foundry 도구·Snowflake endpoint 기준",
        "미대상 - Foundry 도구·Snowflake endpoint 기준",
        "Foundry → 에이전트(Agents) → 대상 → 도구(Tools) → 외부 URL",
        "미대상 - 이 항목의 연결 endpoint는 Snowflake만 포함",
        "Snowsight → Agent Studio → 대상 → API endpoint / 연결 정의 대조",
    ),
    "BI-SY-13": (
        "에이전트(Agents) → 대상 → 기존 평가(Evaluations) / 완료 상태",
        "평가 API 대상 하니스·승인 화면 증적만 확인 / 없으면 미대상",
        "Foundry → 프로젝트 → 평가(Evaluations) → 완료 실행",
        "미대상 - Bedrock 자체 평가는 참고",
        "미대상 - Snowsight Evaluations는 참고",
    ),
    "BI-SY-15": (
        _FOUNDRY_ONLY, _FOUNDRY_ONLY,
        "Foundry → 모델(Models) → 배포(Deployments) → 콘텐츠 필터 연결 / 가드레일(Guardrails) 대조",
        _FOUNDRY_ONLY, _FOUNDRY_ONLY,
    ),
    "BI-SY-16": (
        "에이전트(Agents) → 대상 → 마지막 게시 기록",
        "Copilot 인벤토리 API → 마지막 게시 기록",
        "Foundry → 에이전트(Agents) → 대상 → 버전(Versions)",
        "Agent 365 Graph → 등록 버전 / AgentCore 구성(Configuration) 버전은 참고",
        "Agent 365 Graph → 등록 버전 / Snowsight 버전 이력은 참고",
    ),
    "DP-SY-20": (
        "인벤토리 Agent ID → Entra → 에이전트 ID(Agent identities)·청사진(Agent blueprints) 대조",
        "미대상 - Agent Builder 제품 ID는 Entra Agent ID 아님",
        "Entra → 에이전트 ID(Agent identities)·청사진(Agent blueprints) / Foundry 태그 대조",
        "Agent 365 Graph → 연결 ID·Bedrock 원본 ID",
        "Agent 365 Graph → 연결 ID·Snowflake 원본 ID",
    ),
    "OE-SY-27": (
        "에이전트(Agents) → 대상 → 설정(Settings) → 보안(Security) → 인증(Authentication)",
        "Copilot 인벤토리 API → 인증 유형",
        "Azure Portal → Foundry 계정 → ID(Identity) / IAM / 키 사용 설정",
        "미대상 - AWS IAM은 참고",
        "미대상 - Snowflake 인증·역할은 참고",
    ),
    "OE-SY-30": (
        "Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) → 지역",
        "Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) → 지역",
        "Azure Portal → Foundry 지역 / Log Analytics 보존",
        "Agent 365 Graph → 연결 리전 / AgentCore 상단 리전 대조",
        "미대상 - Snowflake 리전·보존은 이 항목 분모 밖",
    ),
    "OE-SY-31": (
        _TENANT_POLICY, "미대상 - 개별 Entra Agent ID 없음", _TENANT_POLICY, _MS_ID_ONLY, _MS_ID_ONLY,
    ),
}
_AZURE_MENUS = {
    "OE-SY-28": "Azure Portal → 모니터(Monitor) → 경고(Alerts) → 경고 규칙(Alert rules)",
    "OE-SY-29": "Azure Portal → 모니터(Monitor) → 경고(Alerts) → 대상 규칙 → 작업(Actions) / 작업 그룹(Action groups)",
    "OT-SY-36": "Azure Portal → Cost Management → 비용 분석(Cost analysis)",
    "OT-SY-37": "Azure Portal → Defender for Cloud → 환경 설정(Environment settings) → Defender 플랜(Defender plans)",
    "OT-SY-38": "Azure Portal → Cost Management → 예산(Budgets) → 실제·예측 알림",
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
        routes = (missing, missing, missing, bedrock, snowflake)
    elif check in _REGISTRY_FIELDS:
        route = _REGISTRY_FIELDS[check]
        if check == "catalog_tool_governance":
            external_missing = "미대상 - Agent 365 도구·커넥터 카탈로그 기준"
            routes = (route, route, route, external_missing, external_missing)
        else:
            routes = (route,) * len(MENU_PLATFORMS)
    elif code in _AZURE_MENUS:
        routes = (_AZURE_ONLY, _AZURE_ONLY, _AZURE_MENUS[code], _AZURE_ONLY, _AZURE_ONLY)
    else:
        routes = _MENUS.get(code, ())
    return tuple(zip(MENU_PLATFORMS, routes, strict=True)) if routes else ()
