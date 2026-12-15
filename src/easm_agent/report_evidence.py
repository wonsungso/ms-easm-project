"""Collect approved, scoped evidence for report controls beyond the Azure API profile."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, ConfigDict, StrictBool, field_validator, model_validator

from easm_agent.assessment_codes import (
    ASSESSMENT_REVISION,
    CURRENT_TO_LEGACY,
    LEGACY_ASSESSMENT_REVISIONS,
    SUPPORTED_ASSESSMENT_REVISIONS,
)
from easm_agent.azure import EvidenceStore, redact
from easm_agent.models import (
    AuditRetentionEvidence,
    BooleanControlEvidence,
    Collection,
    CostHistoryEvidence,
    CreationEvidence,
    EvidenceModel,
    ExposureEvidence,
    GovernanceReviewEvidence,
    IntakeBusinessCaseEvidence,
    IntakeRiskAssessmentEvidence,
    Issue,
    PredeploymentEvidence,
    Reason,
    RegistryEvidence,
    ReportEvidenceDataset,
    TargetAssessment,
    UsageEvidence,
    foundry_project_default_identity_ids,
)


class ReportEvidenceExport(EvidenceModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal[1]
    assessment_revision: Literal[9] = ASSESSMENT_REVISION
    source_type: Literal["approved_report_evidence"]
    approved: StrictBool
    tenant_id: str
    tenant_verified: StrictBool
    data_mode: Literal["live", "fixture"]
    exported_at: AwareDatetime
    datasets: list[ReportEvidenceDataset]

    @field_validator("schema_version", mode="before")
    @classmethod
    def schema_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("추가 증적 schema_version은 정수여야 합니다.")
        return value

    @field_validator("tenant_id")
    @classmethod
    def tenant_uuid(cls, value: str) -> str:
        return str(uuid.UUID(value))

    @model_validator(mode="after")
    def export_consistent(self) -> ReportEvidenceExport:
        if not self.approved or not self.datasets or (
            not self.tenant_verified and any(dataset.complete for dataset in self.datasets)
        ):
            raise ValueError("추가 System Evidence에는 승인·테넌트 확인·원천 데이터가 필요합니다.")
        if len({(dataset.code, dataset.kind == "governance_review") for dataset in self.datasets}) != len(self.datasets):
            raise ValueError("추가 System Evidence 코드가 중복되었습니다.")
        for dataset in self.datasets:
            if dataset.observed_at > self.exported_at:
                raise ValueError("증적 관측 시각이 내보내기 시각보다 늦습니다.")
            if isinstance(dataset, CreationEvidence) and dataset.source_kind != "approval_workflow":
                raise ValueError("생성 승인 매칭은 별도 승인 워크플로 원천이 필요합니다.")
            if isinstance(dataset, CreationEvidence):
                for record in dataset.records:
                    if record.created_at > dataset.observed_at or (
                        record.approved_at is not None and record.approved_at > dataset.observed_at
                    ):
                        raise ValueError("관측 시각보다 미래의 생성·승인 기록입니다.")
                    if dataset.period_start and dataset.period_end and not (
                        dataset.period_start <= record.created_at < dataset.period_end
                    ):
                        raise ValueError("생성 기록이 수집 기간 밖에 있습니다.")
            if isinstance(dataset, PredeploymentEvidence):
                if dataset.source_kind not in ("official_admin_read", "deployment_records"):
                    raise ValueError("배포 전 평가는 실제 배포·평가 실행 원천이 필요합니다.")
                for record in dataset.records:
                    if record.deployed_at > dataset.observed_at or (
                        record.evaluation_completed_at is not None
                        and record.evaluation_completed_at > dataset.observed_at
                    ):
                        raise ValueError("관측 시각보다 미래의 배포·평가 기록입니다.")
            if isinstance(dataset, CostHistoryEvidence):
                if dataset.source_kind != "official_admin_read":
                    raise ValueError("비용 이력은 청구 원천의 관리자 읽기 증적이 필요합니다.")
                for record in dataset.records:
                    if not dataset.period_start or not dataset.period_end or not (
                        dataset.period_start <= record.occurred_at < dataset.period_end
                    ):
                        raise ValueError("비용 기록의 수집 기간을 확인할 수 없습니다.")
            if isinstance(dataset, UsageEvidence):
                if not dataset.period_start or not dataset.period_end:
                    raise ValueError("사용 이력에는 명시적 수집 기간이 필요합니다.")
                if any(record.coverage_end > dataset.observed_at for record in dataset.records):
                    raise ValueError("사용 관측 종료가 증적 관측 시각보다 늦습니다.")
                if any(
                    record.coverage_end != dataset.period_end or record.coverage_start < dataset.period_start
                    for record in dataset.records
                ):
                    raise ValueError("30·90일 호출 수의 기준 종료와 선언한 관측 구간이 일치해야 합니다.")
        return self


_DATASET_CODES = {
    "creation_approvals": "DM-SY-02",
    "registry": "DP-SY-21",
    "predeployment_evaluations": "BI-SY-19",
    "audit_retention": "OE-SY-32",
    "usage": "OT-SY-39",
    "exposures": "OT-SY-40",
    "cost_history": "OT-SY-36",
    "intake_business_case": "DM-SY-03",
    "intake_risk_assessment": "DM-SY-04",
}
_TARGET_CONTROL_CODES = {"official_admin_read": "OE-SY-31", "hr_export": "OE-SY-34"}


def _validate_export(payload: Any) -> ReportEvidenceExport:
    if not isinstance(payload, dict):
        return ReportEvidenceExport.model_validate_json(json.dumps(payload))
    revision = payload.get("assessment_revision")
    if "assessment_revision" in payload and (
        type(revision) is not int or revision not in SUPPORTED_ASSESSMENT_REVISIONS
    ):
        raise ValueError(f"지원되지 않는 심사 기준 버전입니다: {revision}")
    incoming = payload.get("datasets")
    if revision not in LEGACY_ASSESSMENT_REVISIONS or not isinstance(incoming, list):
        return ReportEvidenceExport.model_validate_json(json.dumps(payload))
    datasets = []
    for row in incoming:
        if isinstance(row, dict):
            kind = row.get("kind")
            source_kind = row.get("source_kind")
            current = (
                _TARGET_CONTROL_CODES.get(source_kind) if kind == "target_controls" and isinstance(source_kind, str)
                else _DATASET_CODES.get(kind) if isinstance(kind, str) else None
            )
            if current is not None and "code" in row:
                legacy = CURRENT_TO_LEGACY["OT-SY-41"] if kind == "cost_history" else CURRENT_TO_LEGACY[current]
                if revision is not None and row["code"] != legacy:
                    raise ValueError("추가 System Evidence 코드와 심사 기준 버전이 일치하지 않습니다.")
                if row["code"] == legacy:
                    row = {**row, "code": current}
        datasets.append(row)
    return ReportEvidenceExport.model_validate_json(json.dumps({
        **payload, "assessment_revision": ASSESSMENT_REVISION, "datasets": datasets,
    }))


def read_report_evidence(
    path: Path, tenant: str, now: datetime, store: EvidenceStore,
) -> Collection:
    raw = path.read_bytes()
    source = json.loads(raw)
    export = _validate_export(source)
    if export.tenant_id != str(uuid.UUID(tenant)) or export.data_mode != "live":
        raise ValueError("추가 증적의 실제 테넌트·데이터 구분이 수집 대상과 다릅니다.")
    if export.exported_at > now + timedelta(minutes=5) or any(
        now - dataset.observed_at > timedelta(hours=24) for dataset in export.datasets
    ):
        raise ValueError("추가 증적은 최근 24시간 관측과 현재 시각 확인이 필요합니다.")
    masked_source = redact(source)
    export = _validate_export(masked_source)
    digest = hashlib.sha256(raw).hexdigest()
    ref = store.save("report-evidence-export:" + digest, {
        "input_sha256": digest, "export": masked_source,
        "limit": "승인된 원천 내보내기이며 원천의 암호학적 서명은 아님. 명시적 판정 기준이 있는 항목에만 등급 반영.",
    })
    result = Collection(collected_at=now, facts={
        "report_evidence_requested": True, "report_evidence_tenant_ids": [export.tenant_id],
    })
    for dataset in export.datasets:
        result.report_evidence.append(dataset.model_copy(update={"evidence_refs": [ref]}))
        if not dataset.complete:
            assert dataset.reason is not None
            result.issues.append(Issue(
                collector="governance_review" if dataset.kind == "governance_review" else "report_evidence",
                target=dataset.code, reason=dataset.reason,
                detail="추가 보고서 증적 조회 미완료: " + dataset.source_ref, evidence_refs=[ref],
            ))
    return result


def coverage_targets(
    dataset: ReportEvidenceDataset, data: Collection | None = None,
) -> list[TargetAssessment] | None:
    def target(subject: str, value: bool | None, **observed: object) -> TargetAssessment:
        return TargetAssessment(
            subject=subject, observed=observed, evidence_refs=dataset.evidence_refs,
            status="compliant" if value is True else "non_compliant" if value is False else "unknown",
        )

    def recorded(subject: str, **fields: bool | None) -> TargetAssessment:
        return target(subject, None if None in fields.values() else all(fields.values()), **fields)

    if isinstance(dataset, CreationEvidence):
        return [
            target(
                row.subject, None if row.approval_found is None else (
                    row.approval_found and row.approved_at is not None and row.approved_at <= row.created_at
                ), approval_found=row.approval_found, approval_id=row.approval_id,
                approved_at=row.approved_at.isoformat() if row.approved_at else None,
                created_at=row.created_at.isoformat(),
            )
            for row in dataset.records
        ]
    if isinstance(dataset, RegistryEvidence):
        registered = {row.subject for row in dataset.records}
        return [
            target(subject, subject in registered, registered=subject in registered)
            for subject in sorted(dataset.observed_subjects)
        ]
    if isinstance(dataset, PredeploymentEvidence):
        return [
            target(
                row.subject, None if row.evaluation_found is None else (
                    row.evaluation_found and row.evaluation_version == row.version
                    and row.evaluation_completed_at is not None
                    and row.evaluation_completed_at < row.deployed_at
                    and row.evaluation_status in ("completed", "succeeded")
                ), evaluation_found=row.evaluation_found, version=row.version,
                evaluation_version=row.evaluation_version, deployed_at=row.deployed_at.isoformat(),
                evaluation_completed_at=row.evaluation_completed_at.isoformat() if row.evaluation_completed_at else None,
                evaluation_status=row.evaluation_status,
            )
            for row in dataset.records
        ]
    if isinstance(dataset, BooleanControlEvidence) and dataset.code == "OE-SY-31":
        project_defaults = foundry_project_default_identity_ids(data) if data is not None else set()
        entries: list[TargetAssessment] = []
        for row in dataset.records:
            if row.subject.casefold() in project_defaults:
                entries.append(TargetAssessment(
                    subject=row.subject, status="excluded",
                    observed={"explicit_enabled_policy_target": row.value, "identity_scope": "foundry_project_default"},
                    reason="Foundry 프로젝트 기본 Agent Identity - 개별 Agent 대상에서 제외",
                    evidence_refs=dataset.evidence_refs,
                ))
            else:
                entries.append(target(row.subject, row.value, explicit_enabled_policy_target=row.value))
        return entries
    if isinstance(dataset, ExposureEvidence):
        return [
            target(
                row.subject, None if row.severity is None or row.remediation is None else row.remediation == "remediated",
                category=row.category, severity=row.severity, remediation=row.remediation,
            )
            for row in dataset.records if row.severity in ("high", None)
        ]
    if isinstance(dataset, IntakeBusinessCaseEvidence):
        return [
            recorded(
                row.subject,
                business_purpose_documented=row.business_purpose_documented,
                measurable_success_criteria_documented=row.measurable_success_criteria_documented,
            )
            for row in dataset.records
        ]
    if isinstance(dataset, IntakeRiskAssessmentEvidence):
        return [
            recorded(
                row.subject,
                data_sensitivity_assessed=row.data_sensitivity_assessed,
                external_exposure_assessed=row.external_exposure_assessed,
                autonomous_execution_assessed=row.autonomous_execution_assessed,
                risk_level_recorded=row.risk_level_recorded,
            )
            for row in dataset.records
        ]
    if isinstance(dataset, GovernanceReviewEvidence):
        entries = []
        for row in dataset.records:
            facts: dict[str, object] = dict(row.checks)
            if dataset.code == "DP-SY-22":
                facts.update(expected_publication=row.expected_publication, observed_publication=row.observed_publication)
                value = (row.expected_publication == row.observed_publication
                         if row.expected_publication is not None and row.observed_publication is not None else None)
            elif dataset.code == "OT-SY-41":
                facts.update(runtime_hours=row.runtime_hours, approved_runtime_hours=row.approved_runtime_hours)
                value = (row.runtime_hours <= row.approved_runtime_hours
                         if row.runtime_hours is not None and row.approved_runtime_hours is not None else None)
            else:
                value = None if None in row.checks.values() else all(row.checks.values())
            entries.append(target(row.subject, value if row.evidence_ids else None, platform=row.platform, **facts))
        return entries
    return None


@dataclass(frozen=True)
class EvidenceMetric:
    code: str
    key: str
    label: str
    value: int | float | str | None
    unit: str
    reason: Reason | None
    limitation: str
    evidence_refs: list[str]


def _months(end: datetime, count: int) -> list[datetime]:
    last = (end - timedelta(microseconds=1)).astimezone(UTC)
    ordinal = last.year * 12 + last.month - 1
    return [
        datetime((ordinal - offset) // 12, (ordinal - offset) % 12 + 1, 1, tzinfo=UTC)
        for offset in range(count - 1, -1, -1)
    ]


def external_evidence_status(dataset: ReportEvidenceDataset, platform: str) -> tuple[str, str] | None:
    """Describe only explicitly attributed evidence, without expanding the grading population."""
    if not isinstance(dataset, (
        CreationEvidence, IntakeBusinessCaseEvidence, IntakeRiskAssessmentEvidence,
        PredeploymentEvidence, ExposureEvidence, UsageEvidence,
    )):
        return None
    records = [row for row in dataset.records if row.platform == platform]
    if not records:
        return None
    if not dataset.complete or not dataset.population_complete or not dataset.evidence_refs:
        return "X", "원천 읽기·모집단·증적 확인 미완료"
    if dataset.source_kind != "official_admin_read":
        return "X", "자동 읽기 원천 미확인 - 통합 판정에서 별도 증적 확인"
    targets = coverage_targets(dataset)
    if targets is not None:
        by_subject = {row.subject: row for row in targets}
        selected = [by_subject[row.subject] for row in records if row.subject in by_subject]
        if not selected:
            return None
        if any(row.status == "unknown" for row in selected):
            return "X", "필수 평가 기록 미확인"
        count = sum(row.status == "compliant" for row in selected)
        return "○", f"승인 증적 {count}/{len(selected)}"
    if isinstance(dataset, UsageEvidence):
        end = dataset.period_end
        selected_usage = [row for row in dataset.records if row.platform == platform]
        if end is None or any(
            row.coverage_start > max(row.created_at, end - timedelta(days=90))
            or row.coverage_end < end or row.calls_90d is None for row in selected_usage
        ):
            return "X", "90일 관측 기간·호출 수 미확인"
        inactive = sum(row.created_at <= end - timedelta(days=90) and row.calls_90d == 0 for row in selected_usage)
        return "○", f"90일 미사용 {inactive}/{len(selected_usage)}"
    return None


def catalog_publish_status(data: Collection, provider: str) -> tuple[str, str] | None:
    packages = [row for row in data.agent365_packages if row.platform == provider]
    if not packages:
        return None
    requests = [row for row in packages if row.request_type == "publish"]
    if data.facts.get("agent365_registry_complete") is True and not requests and all(
        row.request_type in (None, "activate", "access", "update") for row in packages
    ):
        return "미대상", f"연결 카탈로그 패키지 {len(packages)}개 - Microsoft 365 게시 요청 확인 대상 없음"
    if (data.facts.get("agent365_registry_complete") is not True
            or any(row.request_status not in ("pending", "approved", "rejected")
                   or "request_type" in row.field_status or "request_status" in row.field_status
                   or not row.evidence_refs for row in requests)
            or any(row.request_type not in (None, "publish", "activate", "access", "update") for row in packages)):
        return "X", f"등록 패키지 {len(packages)}개 - 게시 요청 유형·상태 미확인"
    if not requests:
        return None
    approved = sum(row.request_status == "approved" for row in requests)
    return "○", f"카탈로그 게시 요청 승인 {approved}/{len(requests)}"


def supplemental_metrics(data: Collection, criteria: dict) -> list[EvidenceMetric]:
    definitions = criteria.get("report_items", {})
    options = criteria.get("report_options", {})
    if definitions and (
        type(options.get("history_months")) is not int or not 1 <= options["history_months"] <= 12
        or options.get("inactivity_days") != 90
        or type(options.get("audit_required_months")) is not int or options["audit_required_months"] <= 0
    ):
        raise ValueError("추가 보고서 기준에는 1~12개월 이력·90일 사용·양수 감사 보존 개월 기준이 필요합니다.")
    supplemental = [dataset for dataset in data.report_evidence if dataset.kind != "governance_review"]
    by_code = {dataset.code: dataset for dataset in supplemental}
    if len(by_code) != len(supplemental):
        raise ValueError("추가 보고서 증적 코드가 중복되었습니다.")
    results: list[EvidenceMetric] = []
    for code, config in definitions.items():
        dataset = by_code.get(code)
        if dataset is None and config.get("metric") == "cost.history":
            dataset = next((entry for entry in supplemental if entry.kind == "cost_history"), None)
        automatic = code in ("DP-SY-22", "DS-SY-11", "OE-SY-33", "DP-SY-23")
        ready = bool(
            dataset and dataset.complete and dataset.population_complete and (
                not isinstance(dataset, (IntakeBusinessCaseEvidence, IntakeRiskAssessmentEvidence))
                or dataset.evidence_refs
            )
        )
        base_reason: Reason = dataset.reason if dataset and dataset.reason else "not_found"
        limitation = (
            dataset.scope + ". 원천: " + dataset.source_ref + ". " + config["limit"]
            if dataset else config["limit"] + ". 해당 추가 증적 미수집."
        )
        refs = dataset.evidence_refs if dataset else []
        if automatic:
            collector = "agent365_registry" if code == "DP-SY-23" else "copilot_inventory"
            failures = [item for item in data.issues if item.collector == collector]
            base_reason = failures[0].reason if failures else "not_found"
            ready = (
                data.facts.get("agent365_registry_complete") is True
                if code == "DP-SY-23" else data.facts.get("copilot_inventory_complete") is True
            )
            limitation = config["limit"]
            refs = sorted({
                ref for item in (data.agent365_packages if code == "DP-SY-23" else data.copilot_agents)
                for ref in item.evidence_refs
            } | {ref for item in failures for ref in item.evidence_refs})

        def add(
            key: str, value: int | float | str | None, unit: str = "count", *,
            unavailable_reason: Reason | None = None,
            context: tuple[str, str, bool, Reason, str, list[str]] = (
                code, config["title"], ready, base_reason, limitation, refs,
            ),
        ) -> None:
            code, title, ready, base_reason, limitation, refs = context
            results.append(EvidenceMetric(
                code, key, title, value if ready else None, unit,
                None if ready and value is not None else unavailable_reason or base_reason, limitation, refs,
            ))

        def ratio(key: str, values: list[bool | None]) -> None:
            add(key, sum(value is True for value in values) / len(values)
                if values and all(value is not None for value in values) else None, "ratio")

        add("report." + code + ".present", 1 if ready else None)
        if automatic:
            values: list[bool | None]
            if code == "DP-SY-22":
                values = [agent.last_published_at is not None for agent in data.copilot_agents]
            elif code == "DS-SY-11":
                accepted = options.get("authenticated_modes", [])
                known = set(accepted) | {"None"}
                values = [
                    agent.authentication in accepted if agent.authentication in known else None
                    for agent in data.copilot_agents
                ]
            elif code == "OE-SY-33":
                values = [agent.owner_present for agent in data.copilot_agents]
            else:
                values = [] if any(package.request_type not in (
                    None, "publish", "activate", "access", "update",
                ) for package in data.agent365_packages) else [
                    package.request_status == "approved" if package.request_status in (
                        "pending", "approved", "rejected",
                    ) else None for package in data.agent365_packages if package.request_type == "publish"
                ]
            ratio(config["metric"], values)
            add(config["metric"] + ".total", len(values) if values else None)
            add(config["metric"] + ".count", sum(value is True for value in values)
                if values and all(value is not None for value in values) else None)
            continue
        if dataset is None or not ready:
            add(config["metric"], None, config.get("unit", "ratio"))
            continue
        covered = coverage_targets(dataset, data)
        if covered is not None:
            included = [target for target in covered if target.status != "excluded"]
            ratio(config["metric"], [
                None if target.status == "unknown" else target.status == "compliant" for target in included
            ])
        if isinstance(dataset, CreationEvidence):
            add("creation.total", len(dataset.records) if dataset.records else None)
            known = all(record.approval_found is not None for record in dataset.records)
            approved = sum(
                record.approval_found is True and record.approved_at is not None
                and record.approved_at <= record.created_at for record in dataset.records
            )
            add("creation.approved", approved if dataset.records and known else None)
            add("creation.unmatched", len(dataset.records) - approved if dataset.records and known else None)
            months = options.get("history_months")
            if type(months) is int and 1 <= months <= 12 and dataset.period_end and dataset.period_start:
                bins = _months(dataset.period_end, months)
                if dataset.period_start <= bins[0] and dataset.records and known:
                    add("creation.history", ",".join(value.strftime("%Y%m") for value in bins), "series")
                    for start in bins:
                        selected = [record for record in dataset.records if (
                            record.created_at.astimezone(UTC).year, record.created_at.astimezone(UTC).month
                        ) == (start.year, start.month)]
                        count = sum(
                            record.approval_found is True and record.approved_at is not None
                            and record.approved_at <= record.created_at for record in selected
                        )
                        add("creation.month." + start.strftime("%Y%m") + ".total", len(selected))
                        add("creation.month." + start.strftime("%Y%m") + ".approved", count)
        elif isinstance(dataset, RegistryEvidence):
            observed = set(dataset.observed_subjects)
            registered = {record.subject: record for record in dataset.records}
            add("registry.observed", len(observed) if observed else None)
            add("registry.registered", len(observed & registered.keys()) if observed else None)
            add("registry.missing", len(observed - registered.keys()) if observed else None)
            rows = [registered[key] for key in observed if key in registered]
            add("registry.metadata_missing", sum(
                record.owner_present is False or record.deployment_scope_present is False for record in rows
            ) if rows and all(
                record.owner_present is not None and record.deployment_scope_present is not None for record in rows
            ) else None)
        elif isinstance(dataset, PredeploymentEvidence):
            assert covered is not None
            known = bool(covered) and all(target.status != "unknown" for target in covered)
            add("evaluation.deployed", len(covered) if covered else None)
            matched = sum(target.status == "compliant" for target in covered)
            add("evaluation.evaluated", matched if known else None)
            add("evaluation.missing", len(covered) - matched if known else None)
        elif isinstance(dataset, BooleanControlEvidence):
            key = "identity.conditional_access" if code == "OE-SY-31" else "identity.departed"
            if covered is None:
                ratio(key, [record.value for record in dataset.records])
            add(key + ".count", sum(record.value is True for record in dataset.records)
                if dataset.records and all(record.value is not None for record in dataset.records) else None)
        elif isinstance(dataset, AuditRetentionEvidence):
            durations = {"ThreeMonths": 3, "SixMonths": 6, "NineMonths": 9, "TwelveMonths": 12, "TenYears": 120}
            values = [durations[record.retention_duration] if record.retention_duration is not None else None
                      for record in dataset.records]
            add("audit.retention", min(value for value in values if value is not None)
                if values and all(value is not None for value in values) else None, "months")
            required = options.get("audit_required_months")
            add("audit.required", required if type(required) is int and required > 0 else None, "months")
        elif isinstance(dataset, UsageEvidence):
            days = options.get("inactivity_days")
            end = dataset.period_end
            values: list[bool | None] = []
            buckets: list[str | None] = []
            if days != 90:
                raise ValueError("calls_90d 원천은 90일 기준에서만 사용할 수 있습니다.")
            if end is not None:
                cutoff = end - timedelta(days=days)
                for record in dataset.records:
                    coverage = record.coverage_start <= max(record.created_at, cutoff) and record.coverage_end >= end
                    if not coverage or record.calls_90d is None:
                        values.append(None)
                        buckets.append(None)
                        continue
                    inactive = record.created_at <= cutoff and record.calls_90d == 0
                    values.append(inactive)
                    buckets.append(
                        "inactive90" if inactive else "active30" if record.calls_30d is not None and record.calls_30d > 0
                        else "active31_90" if record.calls_30d == 0 and record.calls_90d > 0 else None
                    )
            ratio("usage.inactive90", values)
            for bucket in ("active30", "active31_90", "inactive90"):
                add("usage." + bucket + ".count", buckets.count(bucket)
                    if buckets and all(value is not None for value in buckets) else None)
            add("usage.total", len(values) if values and all(value is not None for value in values) else None)
        elif isinstance(dataset, ExposureEvidence):
            high = [record for record in dataset.records if record.severity == "high"]
            known = bool(dataset.records) and all(record.severity is not None for record in dataset.records)
            status_known = known and all(record.remediation is not None for record in high)
            add("security.exposure.total", len(high) if known else None)
            add("security.exposure.open", sum(record.remediation == "open" for record in high) if status_known else None)
            add("security.exposure.remediated", sum(record.remediation == "remediated" for record in high) if status_known else None)
            for category in ("national_id", "personal", "legal", "financial", "other"):
                rows = [record for record in high if record.category == category]
                add("security.exposure." + category + ".total", len(rows) if known else None)
                add("security.exposure." + category + ".open",
                    sum(record.remediation == "open" for record in rows) if status_known else None)
        elif isinstance(dataset, CostHistoryEvidence):
            currencies = {record.currency for record in dataset.records}
            if len(currencies) != 1:
                add("cost.history", None, "series", unavailable_reason="feature_unavailable")
                continue
            currency = next(iter(currencies))
            months = options.get("history_months")
            if type(months) is not int or not 1 <= months <= 12 or not dataset.period_end or not dataset.period_start:
                add("cost.history", None, "series")
                continue
            bins = _months(dataset.period_end, months)
            if dataset.period_start > bins[0]:
                add("cost.history", None, "series")
                continue
            add("cost.history", ",".join(value.strftime("%Y%m") for value in bins), "series")
            add("cost.currency", currency, "currency")
            grouped = defaultdict(list)
            for record in dataset.records:
                grouped[record.occurred_at.astimezone(UTC).strftime("%Y%m")].append(record)
            for start in bins:
                month = start.strftime("%Y%m")
                rows = grouped[month]
                # period_start <= bins[0] was already verified above, so every month in `bins` is
                # within the observed window - an empty `rows` means a real, confirmed $0, not unknown.
                add("cost.month." + month + ".total", sum(record.amount for record in rows), currency)
                add("cost.month." + month + ".attributed", sum(
                    record.attributed_amount for record in rows if record.attributed_amount is not None
                )
                    if rows and all(record.attributed_amount is not None for record in rows) else None, currency)
    return results
