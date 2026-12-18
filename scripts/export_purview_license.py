"""Export tenant-level Purview Audit license evidence without reading audit data."""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from azure.core.exceptions import ClientAuthenticationError
from azure.identity import AzureCliCredential

from easm_agent.azure import (
    MSGRAPH_SCOPE,
    AccessError,
    Credential,
    DelegatedReaderCredential,
    ReaderHTTP,
)
from easm_agent.collect_admin_evidence import PURVIEW_LICENSE_URL
from easm_agent.models import AdminEvidenceExport, AdminReadResult

AUDIT_PREMIUM_PLAN = "M365_ADVANCED_AUDITING"


def export_purview_license(tenant: str, credential: Credential) -> AdminEvidenceExport:
    tenant = str(uuid.UUID(tenant))
    delegated = DelegatedReaderCredential(credential, tenant, MSGRAPH_SCOPE)
    http = ReaderHTTP(delegated)
    count: int | None = None
    reason = None
    try:
        rows = http.list_graph(PURVIEW_LICENSE_URL)
        count = 0
        for row in rows:
            status, plans = row.get("capabilityStatus"), row.get("servicePlans")
            if not isinstance(status, str) or not isinstance(plans, list) or not all(
                isinstance(plan, dict)
                and isinstance(plan.get("servicePlanName"), str)
                and isinstance(plan.get("provisioningStatus"), str)
                for plan in plans
            ):
                raise ValueError("구독 SKU 또는 서비스 플랜 응답 형식 오류")
            if status == "Enabled" and any(
                plan["servicePlanName"] == AUDIT_PREMIUM_PLAN and plan["provisioningStatus"] == "Success"
                for plan in plans
            ):
                count += 1
    except AccessError as exc:
        reason = exc.reason
    except ClientAuthenticationError:
        reason = "permission_denied"
    except ValueError:
        reason = "error"
    finally:
        http.close()
    if reason:
        count = None
        logging.getLogger(__name__).warning("Purview Audit 라이선스 읽기 실패: %s - 응답·토큰 원문 미저장", reason)
    instant = datetime.now(UTC)
    return AdminEvidenceExport(
        schema_version=1, source_type="official_admin_read", tenant_id=tenant,
        tenant_verified=delegated.verified, exported_at=instant,
        reads=[AdminReadResult(
            source="microsoft365.purview_audit_license", command=PURVIEW_LICENSE_URL,
            module_version="Microsoft Graph v1.0", scope="테넌트의 사용 설정된 구독 SKU",
            completed=reason is None, observed_at=instant, object_count=count, reason=reason,
            detail=(
                "M365_ADVANCED_AUDITING (Success)이 포함된 Enabled SKU 건수. "
                "사용자 할당, 감사 활성화, DSPM for AI 정책·이벤트는 확인하지 않음."
            ),
        )],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant-id", required=True, type=lambda value: str(uuid.UUID(value)))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        with AzureCliCredential(tenant_id=args.tenant_id) as credential:
            export = export_purview_license(args.tenant_id, credential)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as target:
            target.write(export.model_dump_json(indent=2))
        read = export.reads[0]
        print(f"Purview Audit 라이선스: 완료={read.completed}; 확인된 SKU={read.object_count}; 사유={read.reason}")
        return 0 if read.completed else 2
    except (ValueError, OSError) as exc:
        print(f"Purview Audit 라이선스 내보내기 중단: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
