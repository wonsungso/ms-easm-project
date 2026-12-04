from __future__ import annotations

from typing import Any, Literal

from easm_agent.agent365_grading import (
    AUTOMATIC_REGISTRY_CHECKS,
    REGISTRY_CHECKS,
    REGISTRY_PROFILES,
    is_automatic_registry_check,
)
from easm_agent.api_grading import PROFILE, Measurement, measurements
from easm_agent.models import AssessmentMeasurement, Collection, Finding
from easm_agent.provenance import assessment_provenance


def matches(facts: dict[str, Any], conditions: dict[str, dict[str, Any]]) -> bool:
    operations = {
        "eq": lambda a, b: a == b, "gt": lambda a, b: a > b, "gte": lambda a, b: a >= b,
        "lt": lambda a, b: a < b, "lte": lambda a, b: a <= b,
    }
    for key, tests in conditions.items():
        value = facts.get(key)
        if value is None:
            return False
        for operator, threshold in tests.items():
            if operator not in operations:
                raise ValueError(f"Unknown criteria operator: {operator}")
            if isinstance(threshold, bool):
                if operator != "eq" or value is not threshold:
                    return False
            elif not operations[operator](value, threshold):
                return False
    return True


def readiness(data: Collection, config: dict[str, Any]) -> str | None:
    for key in config.get("complete_flags", []):
        if data.facts.get(key) is not True:
            return f"API 목록 수집 완료 확인 없음: {key}"
    for key in config.get("complete_subscriptions", []):
        collector = key.removesuffix("_complete_subscriptions")
        excluded = {
            row["subscription_id"] for row in data.facts.get("signal_scope_exclusions", [])
            if row["collector"] == collector and row["status"] == "excluded"
            and data.facts.get("inventory_complete") is True
            and row["subscription_id"] in data.completed_subscriptions
            and not any(
                resource.get("subscriptionId") == row["subscription_id"]
                and str(resource.get("type", "")).lower() == "microsoft.cognitiveservices/accounts"
                and str(resource.get("kind", "")).lower() in ("aiservices", "openai")
                for resource in data.resources
            )
        }
        if set(data.subscriptions) - excluded - set(data.facts.get(key, [])):
            return f"일부 구독의 API 목록 수집 미완료: {key}"
    if config.get("requires") not in ("entra", "tenant", "report_evidence"):
        if not data.facts.get("inventory_complete"):
            return "구독 인벤토리 수집 미완료"
        if config.get("agent_denominator") and not data.facts.get("agent_inventory_complete"):
            return "Agent 인벤토리 수집 미완료"
    return None


def evaluate(
    data: Collection, criteria: dict[str, Any],
    conventions: dict[str, Any], policy_facts: dict[str, Any] | None = None,
    interviews: dict[str, float] | None = None,
    *, provenance_origin: Literal["evaluation", "saved_snapshot_reassessment"] = "evaluation",
) -> list[Finding]:
    profile = criteria.get("grading_profile")
    if profile not in (PROFILE, *REGISTRY_PROFILES):
        raise ValueError("지원되지 않는 등급 기준입니다. config/criteria.yaml의 grading_profile을 확인하세요.")
    if profile in REGISTRY_PROFILES and any(
        criteria["items"].get(code, {}).get("registry_check") != check for code, check in REGISTRY_CHECKS.items()
    ):
        raise ValueError("공통 등록부 항목의 구성·메타데이터 정의가 일치하지 않습니다.")
    if profile == PROFILE and any(item.get("registry_check") for item in criteria["items"].values()):
        raise ValueError("공통 등록부 항목의 grading_profile이 올바르지 않습니다.")
    if profile in REGISTRY_PROFILES and any(
        config.get("registry_check") is not None
        and (not is_automatic_registry_check(code, config["registry_check"])
             or config.get("classification", "graded") != "graded" or config.get("requires") != "tenant")
        for code, config in criteria["items"].items() if code in AUTOMATIC_REGISTRY_CHECKS
    ):
        raise ValueError("자동 등록부 항목의 구성·메타데이터 정의가 일치하지 않습니다.")
    if policy_facts:
        raise ValueError("policy_facts는 API 구성 등급의 입력으로 사용할 수 없습니다. API 조회값을 사용하세요.")
    observed = measurements(data, criteria, conventions)
    if observed.keys() != criteria["items"].keys():
        raise ValueError("구현 API 지표와 criteria.yaml의 항목이 일치하지 않습니다.")
    findings = []
    data.facts["grading_profile"] = profile
    data.assessment_provenance = assessment_provenance(criteria, conventions, provenance_origin)
    for code, config in criteria["items"].items():
        classification = config.get("classification", "graded")
        measurement: Measurement = observed[code]
        uses_report_evidence = config.get("requires") == "report_evidence"
        review_collector = "governance_review" if config.get("governance_review") is True else "report_evidence"
        issues = [
            row for row in data.issues if (
                row.collector == review_collector and row.target == code if uses_report_evidence else
                row.collector == "collection_startup" or row.collector in config.get("collectors", [])
            )
        ]
        incomplete = readiness(data, config)
        reason = None
        ratio = measurement.ratio
        if issues:
            priority = {"permission_denied": 0, "error": 1, "license_missing": 2,
                        "feature_unavailable": 3, "not_found": 4}
            reason = min(issues, key=lambda row: priority[row.reason]).reason
            incomplete = "; ".join(sorted({row.detail for row in issues}))
        elif incomplete:
            reason = "error"
        elif measurement.unavailable:
            reason = measurement.reason_code or ("not_found" if classification == "graded" else None)
            incomplete = measurement.unavailable
        if incomplete or classification == "metric_only":
            ratio = None
        rule = (
            next((rule for rule in config["rules"] if matches({"coverage": ratio}, rule["when"])), None)
            if classification == "graded" else None
        )
        level = rule["level"] if rule else "N/A"
        if level == "N/A" and reason is None and classification == "graded":
            reason = "not_found"
        rationale = measurement.detail
        if ratio is not None:
            label = "승인 원천 증적" if uses_report_evidence else "API"
            rationale += f". {label} 충족 {measurement.compliant:g} / 대상 {measurement.total:g}, 비율 {ratio:.2%}"
        else:
            rationale += ". " + (incomplete or "충족률을 확정할 수 없음")
        rationale += "; " + config["limit"]
        if classification == "metric_only":
            next_step = "보조 지표에서 관측값과 조회 사유 확인"
        elif level == "L5":
            next_step = (
                "Level 5: 현재 기록·구성 충족률 유지" if uses_report_evidence else "Level 5: 현재 API 구성 충족률 유지"
            )
        elif level == "N/A":
            next_step = (
                "조회 사유 확인 후 승인된 원천 증적 보완" if uses_report_evidence else "조회 사유 확인 후 API 수집 재실행"
            )
        else:
            next_level = f"L{int(level[1:]) + 1}"
            next_step = f"다음 단계 조건: {config['levels'][next_level]}"
        interview = (interviews or {}).get(code)
        findings.append(Finding(
            se_code=code, scope=config["scope"], classification=classification, metric_value=ratio, level=level,
            measurement=AssessmentMeasurement(
                numerator=measurement.compliant if ratio is not None else None,
                denominator=measurement.total if ratio is not None else None,
                unit=measurement.unit, currency=measurement.currency,
                complete=ratio is not None, reason=incomplete or measurement.unavailable,
                targets=measurement.decisions,
            ),
            level_criterion=config.get("levels", {}).get(level),
            rationale=rationale, reason=reason,
            evidence_refs=sorted(set(measurement.refs) | {
                ref for entry in measurement.decisions for ref in entry.evidence_refs
            } | {ref for issue in issues for ref in issue.evidence_refs}),
            next_step=next_step, interview_level=interview,
            gap_flag=interview is not None and level != "N/A" and interview - int(level[1]) >= criteria["interview_gap"],
        ))
    return findings
