"""Administrator-only cleanup of EASM diagnostic identities and connected-platform resources."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

if __package__:
    from .setup_account import GRAPH_APP_ID, AzureCLI, role_spec, verify_custom_role
    from .setup_connected_platform import (
        DEFAULT_KEYLESS_STACK_NAME,
        DEFAULT_ORG_TARGET_MGMT_STACK_NAME,
        DEFAULT_ORG_TARGET_STACKSET_NAME,
        DEFAULT_SNOWFLAKE_ROLE,
        DEFAULT_SNOWFLAKE_USER,
        _run_aws_cli,
        cleanup_aws_wif,
        prepare_snowflake_cleanup,
    )
else:
    from setup_account import GRAPH_APP_ID, AzureCLI, role_spec, verify_custom_role
    from setup_connected_platform import (
        DEFAULT_KEYLESS_STACK_NAME,
        DEFAULT_ORG_TARGET_MGMT_STACK_NAME,
        DEFAULT_ORG_TARGET_STACKSET_NAME,
        DEFAULT_SNOWFLAKE_ROLE,
        DEFAULT_SNOWFLAKE_USER,
        _run_aws_cli,
        cleanup_aws_wif,
        prepare_snowflake_cleanup,
    )

POWER_PLATFORM_APP_ID = "8578e004-a5c6-46e7-913e-12f58912df43"
DELEGATED_READER_SPECS: tuple[tuple[str, str, int], ...] = (
    ("EASM Report Evidence Reader", GRAPH_APP_ID, 2),
    ("EASM-Copilot-Evaluation-Reader", POWER_PLATFORM_APP_ID, 1),
)
CONNECTED_PLATFORMS_URL = "https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform"


def load_target(path: Path) -> dict[str, Any]:
    target = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(target, dict):
        raise ValueError("setup.json은 객체여야 합니다.")
    for key in ("tenant_id", "client_id", "principal_id"):
        target[key] = str(uuid.UUID(target[key]))
    if target.get("account_type") != "service-principal" or not re.fullmatch(
        r"easmagent-diagnostic(?:[-_][A-Za-z0-9_-]+)?", target.get("account_name", ""),
    ):
        raise ValueError("진단 전용 easmagent-diagnostic 앱만 정리할 수 있습니다. 데모 ID는 삭제하지 않습니다.")
    subscriptions = target.get("subscription_ids")
    if not isinstance(subscriptions, list) or not subscriptions:
        raise ValueError("승인 subscription_ids가 필요합니다.")
    target["subscription_ids"] = list(dict.fromkeys(str(uuid.UUID(sid)) for sid in subscriptions))
    return target


def identities(cli: AzureCLI, target: dict[str, Any]) -> tuple[list[dict], list[dict]]:
    rows = []
    for kind in ("app", "sp"):
        found = cli.run("ad", kind, "list", "--all", "--filter", f"appId eq '{target['client_id']}'")
        if not isinstance(found, list) or len(found) > 1:
            raise ValueError("진단 앱·SP 조회가 유일하게 확인되지 않았습니다.")
        for item in found:
            if (
                item.get("appId", "").lower() != target["client_id"]
                or item.get("displayName") != target["account_name"]
            ):
                raise ValueError("삭제 대상 Client ID·앱 이름이 setup.json과 다릅니다.")
            if kind == "sp" and (
                item.get("id", "").lower() != target["principal_id"]
                or item.get("servicePrincipalType") != "Application"
            ):
                raise ValueError("삭제 대상 SP 개체 ID·유형이 다릅니다. 관리 ID는 삭제하지 않습니다.")
            if kind == "app" and item.get("signInAudience") != "AzureADMyOrg":
                raise ValueError("진단용 단일 테넌트 앱만 삭제할 수 있습니다.")
            uuid.UUID(item["id"])
        rows.append(found)
    return rows[0], rows[1]


def assignments(cli: AzureCLI, subscription: str) -> list[dict]:
    rows = cli.run("role", "assignment", "list", "--all", "--subscription", subscription)
    if not isinstance(rows, list):
        raise ValueError("역할 할당 목록 형식 불일치")
    return rows


def target_assignments(cli: AzureCLI, target: dict[str, Any]) -> list[tuple[str, str]]:
    found = []
    for sid in target["subscription_ids"]:
        for row in assignments(cli, sid):
            if str(row.get("principalId", "")).lower() != target["principal_id"]:
                continue
            scope = f"/subscriptions/{sid}".lower()
            identifier = row.get("id", "")
            if not isinstance(identifier, str) or not identifier.lower().startswith(scope + "/"):
                raise ValueError("승인 구독 밖의 역할 할당 ID는 삭제하지 않습니다.")
            found.append((sid, identifier))
    return found


def eligible_role_usage(cli: AzureCLI, sid: str, role_id: str) -> bool:
    prefix = f"/subscriptions/{sid}/"
    for resource in ("roleEligibilityScheduleInstances", "roleEligibilitySchedules"):
        url = ("https://management.azure.com" + prefix
               + f"providers/Microsoft.Authorization/{resource}?api-version=2020-10-01")
        seen = set()
        while url:
            parsed = urlparse(url)
            if (
                parsed.scheme != "https" or parsed.netloc.lower() != "management.azure.com"
                or not parsed.path.lower().startswith(prefix.lower()) or parsed.fragment or url in seen
            ):
                raise ValueError("PIM 페이지 경로가 승인 범위 밖이거나 반복됩니다.")
            seen.add(url)
            payload = cli.run("rest", "--method", "GET", "--url", url)
            if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):
                raise ValueError("PIM 적격 할당 목록 형식 불일치")
            if any(
                str((row.get("properties") or {}).get("roleDefinitionId", "")).split("/")[-1].lower() == role_id
                for row in payload["value"]
            ):
                return True
            url = payload.get("nextLink")
            if url is not None and not isinstance(url, str):
                raise ValueError("PIM 다음 페이지 형식 불일치")
    return False


def unused_custom_role(
    cli: AzureCLI, target: dict[str, Any],
) -> tuple[dict | None, str]:
    sid = target["subscription_ids"][0]
    spec = role_spec(target["subscription_ids"])
    rows = cli.run("role", "definition", "list", "--name", spec["Name"], "--subscription", sid)
    if not isinstance(rows, list) or len(rows) > 1:
        raise ValueError("사용자 지정 역할이 유일하게 확인되지 않았습니다.")
    if not rows:
        return None, "already_absent"
    role = rows[0]
    verify_custom_role(role, spec)
    role_id = str(uuid.UUID(role["name"]))
    if role.get("roleName") != spec["Name"]:
        raise ValueError("진단용 사용자 지정 역할 이름 불일치")
    for subscription in target["subscription_ids"]:
        if any(
            str(row.get("roleDefinitionId", "")).split("/")[-1].lower() == role_id
            for row in assignments(cli, subscription)
            if str(row.get("principalId", "")).lower() != target["principal_id"]
        ):
            return role, "retained_in_use"
        if eligible_role_usage(cli, subscription, role_id):
            return role, "retained_eligible"
    return role, "unused"


def wait_for_custom_role_deletion(cli: AzureCLI, role_id: str, subscriptions: list[str]) -> None:
    for attempt in range(6):
        remaining = []
        for sid in subscriptions:
            rows = cli.run("role", "definition", "list", "--name", role_id, "--subscription", sid)
            if not isinstance(rows, list) or any(row.get("name", "").lower() != role_id.lower() for row in rows):
                raise ValueError("사용자 지정 역할 삭제 확인 응답이 예상 ID와 다릅니다.")
            if rows:
                remaining.append(sid)
        if not remaining:
            return
        if attempt < 5:
            print(f"사용자 지정 역할 삭제 반영 대기: {attempt + 1}/6", flush=True)
            time.sleep(min(2 ** (attempt + 1), 15))
    raise RuntimeError(
        "진단 앱·SP·역할 할당 삭제는 확인됐지만 사용자 지정 역할 삭제 확인이 지연되고 있습니다. "
        "잠시 후 cleanup-plan으로 확인하고 cleanup-apply를 재실행하세요. 역할 삭제 완료로 처리하지 않았습니다."
    )


def _verify_delegated_reader_app(app: dict[str, Any], expected_resource_id: str, max_scopes: int) -> bool:
    if (
        app.get("signInAudience") != "AzureADMyOrg"
        or app.get("isFallbackPublicClient") is not True
        or app.get("passwordCredentials")
        or app.get("keyCredentials")
    ):
        return False
    required = app.get("requiredResourceAccess") or []
    if not isinstance(required, list) or not required:
        return False
    scopes = 0
    for api in required:
        if not isinstance(api, dict) or str(api.get("resourceAppId", "")).lower() != expected_resource_id.lower():
            return False
        entries = api.get("resourceAccess") or []
        if not isinstance(entries, list) or not entries:
            return False
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("type") != "Scope":
                return False
            scopes += 1
    try:
        uuid.UUID(str(app.get("id", "")))
        uuid.UUID(str(app.get("appId", "")))
    except ValueError:
        return False
    return 1 <= scopes <= max_scopes


def inspect_delegated_reader_apps(cli: AzureCLI) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for display_name, resource_id, max_scopes in DELEGATED_READER_SPECS:
        found = cli.run("ad", "app", "list", "--all", "--filter", f"displayName eq '{display_name}'")
        if not isinstance(found, list):
            raise ValueError("위임 읽기 앱 목록 형식 불일치")
        matched = [row for row in found if isinstance(row, dict) and row.get("displayName") == display_name]
        if not matched:
            continue
        if len(matched) > 1:
            results.append({"display_name": display_name, "client_id": None, "id": None, "status": "retained_ambiguous"})
            continue
        app = matched[0]
        if _verify_delegated_reader_app(app, resource_id, max_scopes):
            results.append({
                "display_name": display_name,
                "client_id": str(uuid.UUID(app["appId"])),
                "id": str(uuid.UUID(app["id"])),
                "status": "ready_to_delete",
            })
        else:
            results.append({
                "display_name": display_name,
                "client_id": app.get("appId"),
                "id": None,
                "status": "retained_unverified",
            })
    return results


def _find_existing_file(explicit: Path | None, *candidates: Path) -> Path | None:
    if explicit is not None:
        if not explicit.is_file():
            raise ValueError(f"지정한 파일을 찾을 수 없습니다: {explicit}")
        return explicit
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _resolve_aws_cleanup_options(
    config_file: Path,
    *,
    aws_region: str | None,
    aws_profile: str | None,
    aws_summary_file: Path | None,
    stack_name: str | None,
    mgmt_target_stack_name: str | None,
    stackset_name: str | None,
    runner: Any = _run_aws_cli,
) -> tuple[str, str, str, str]:
    summary_path = _find_existing_file(
        aws_summary_file,
        config_file.parent / "wif-aws" / "easm-aws-wif-summary.json",
        Path(".easm-agent/wif-aws/easm-aws-wif-summary.json"),
    )
    saved: dict[str, Any] = {}
    if summary_path is not None:
        loaded = json.loads(summary_path.read_text(encoding="utf-8-sig"))
        if isinstance(loaded, dict):
            saved = loaded
    region = aws_region or saved.get("deploy_region") or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    if not region:
        try:
            configured = runner(["configure", "get", "region"], profile=aws_profile, region=None).strip()
            region = configured or None
        except RuntimeError:
            region = None
    region = str(region or "ap-northeast-2")
    return (
        region,
        str(stack_name or saved.get("stack_name") or DEFAULT_KEYLESS_STACK_NAME),
        str(mgmt_target_stack_name or saved.get("mgmt_target_stack_name") or DEFAULT_ORG_TARGET_MGMT_STACK_NAME),
        str(stackset_name or saved.get("stackset_name") or DEFAULT_ORG_TARGET_STACKSET_NAME),
    )


def execute_connected_cleanup(
    config_file: Path,
    out_dir: Path,
    apply: bool,
    *,
    skip_aws: bool = False,
    aws_region: str | None = None,
    aws_profile: str | None = None,
    aws_summary_file: Path | None = None,
    aws_stack_name: str | None = None,
    aws_mgmt_target_stack_name: str | None = None,
    aws_stackset_name: str | None = None,
    snowflake_manifest: Path | None = None,
    snowflake_accounts: list[str] | None = None,
    snowflake_out_dir: Path | None = None,
    aws_runner: Any = _run_aws_cli,
    aws_which: Any = shutil.which,
) -> dict[str, Any]:
    explicit_aws = bool(
        aws_region or aws_profile or aws_summary_file
        or aws_stack_name or aws_mgmt_target_stack_name or aws_stackset_name
    )
    aws_result: dict[str, Any]
    if skip_aws:
        aws_result = {"status": "skipped_by_flag"}
    elif aws_which("aws") is None:
        if explicit_aws:
            raise RuntimeError("AWS CLI가 설치되어 있지 않아 AWS CloudFormation 스택을 정리할 수 없습니다.")
        aws_result = {
            "status": "skipped_aws_cli_missing",
            "note": "AWS CLI 미설치 - AWS 연동 리소스를 정리하려면 AWS CLI 환경에서 --aws-region <리전>으로 실행하세요.",
        }
    else:
        region, s_name, mgmt_name, ss_name = _resolve_aws_cleanup_options(
            config_file,
            aws_region=aws_region,
            aws_profile=aws_profile,
            aws_summary_file=aws_summary_file,
            stack_name=aws_stack_name,
            mgmt_target_stack_name=aws_mgmt_target_stack_name,
            stackset_name=aws_stackset_name,
            runner=aws_runner,
        )
        authenticated = True
        try:
            aws_runner(["sts", "get-caller-identity", "--output", "json"], profile=aws_profile, region=region)
        except RuntimeError:
            if explicit_aws:
                raise
            authenticated = False
        if not authenticated:
            aws_result = {
                "status": "skipped_aws_not_authenticated",
                "region": region,
                "note": "AWS CLI 미로그인 - AWS 관리 계정으로 로그인 후 --aws-region <리전>으로 다시 실행하세요.",
            }
        else:
            aws_result = cleanup_aws_wif(
                apply=apply,
                stack_name=s_name,
                mgmt_target_stack_name=mgmt_name,
                stackset_name=ss_name,
                profile=aws_profile,
                region=region,
                runner=aws_runner,
            )

    manifest_path = _find_existing_file(
        snowflake_manifest,
        config_file.parent / "wif-snowflake" / "easm-snowflake-wif-manifest.json",
        Path(".easm-agent/wif-snowflake/easm-snowflake-wif-manifest.json"),
    )
    sf_dir = snowflake_out_dir or (out_dir / "snowflake-cleanup")
    snowflake_result = prepare_snowflake_cleanup(
        sf_dir,
        apply=apply,
        manifest_path=manifest_path,
        accounts=snowflake_accounts,
        role_name=DEFAULT_SNOWFLAKE_ROLE,
        user_name=DEFAULT_SNOWFLAKE_USER,
    )
    manual_actions = [
        f"Microsoft 365 관리 센터 연결된 플랫폼({CONNECTED_PLATFORMS_URL})에서 불필요한 EASM-* 연결(AWS·Snowflake)을 삭제하세요.",
        "Snowflake 연동 시 생성된 정리 SQL을 각 계정 Snowsight(ACCOUNTADMIN)에서 실행해 AGENT365_SERVICE와 EASM_AGENT365_ROLE을 삭제하세요.",
        "로컬 인증 자료(고객 VM ZIP·공개 인증서·임시 PIM, MS Codespaces 개인키·.easm-agent/certificate-path·output/)를 보관 기간에 따라 폐기하세요.",
    ]
    return {
        "aws": aws_result,
        "snowflake": snowflake_result,
        "manual_actions": manual_actions,
    }


def execute(
    cli: AzureCLI, target: dict[str, Any], apply: bool, *, include_reader_apps: bool = True,
) -> dict[str, Any]:
    if cli.run("account", "show").get("tenantId", "").lower() != target["tenant_id"]:
        raise ValueError("로그인 테넌트가 setup.json과 다릅니다.")
    for sid in target["subscription_ids"]:
        if cli.run("account", "show", "--subscription", sid).get("tenantId", "").lower() != target["tenant_id"]:
            raise ValueError("승인 구독의 테넌트가 다릅니다.")
    apps, sps = identities(cli, target)
    selected = target_assignments(cli, target)
    role, role_status = unused_custom_role(cli, target)
    reader_apps = inspect_delegated_reader_apps(cli) if include_reader_apps else []
    summary: dict[str, Any] = {
        "mode": "apply" if apply else "plan",
        "client_id": target["client_id"], "principal_id": target["principal_id"],
        "role_assignments": len(selected), "applications": len(apps), "service_principals": len(sps),
        "custom_role": "delete_after_target_assignments" if role_status == "unused" and selected else role_status,
        "reader_apps": [
            {"display_name": row["display_name"], "client_id": row["client_id"], "status": row["status"]}
            for row in reader_apps
        ],
        "permanent_delete": False, "demo_resources_modified": False,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not apply:
        print("PLAN: Azure·Entra 변경 없음. cleanup-apply에서만 삭제합니다.")
        return summary
    for sid, identifier in selected:
        cli.run("role", "assignment", "delete", "--ids", identifier, "--subscription", sid)
    if target_assignments(cli, target):
        raise RuntimeError("진단 SP 역할 할당이 남아 있어 앱 삭제를 중단합니다.")
    if apps:
        cli.run("ad", "app", "delete", "--id", apps[0]["id"])
    elif sps:
        cli.run("ad", "sp", "delete", "--id", target["principal_id"])
    for attempt in range(6):
        remaining_apps, remaining_sps = identities(cli, target)
        if not remaining_apps and not remaining_sps:
            break
        if attempt == 5:
            raise RuntimeError("진단 앱·SP 삭제 완료를 재조회로 확인하지 못했습니다.")
        time.sleep(2)
    if target_assignments(cli, target):
        raise RuntimeError("진단 SP의 잔여 역할 할당이 확인되었습니다.")
    role, role_status = unused_custom_role(cli, target)
    if role is not None and role_status == "unused":
        sid = target["subscription_ids"][0]
        cli.run("role", "definition", "delete", "--name", role["name"], "--subscription", sid)
        wait_for_custom_role_deletion(cli, role["name"], target["subscription_ids"])
        role_status = "deleted"
    final_reader_apps: list[dict[str, Any]] = []
    for row in reader_apps:
        status = row["status"]
        if status == "ready_to_delete":
            cli.run("ad", "app", "delete", "--id", row["id"])
            for attempt in range(6):
                remaining = [
                    item for item in cli.run("ad", "app", "list", "--all", "--filter", f"displayName eq '{row['display_name']}'")
                    if isinstance(item, dict) and item.get("displayName") == row["display_name"]
                ]
                if not remaining:
                    status = "deleted"
                    break
                if attempt == 5:
                    raise RuntimeError(f"위임 읽기 앱({row['display_name']}) 삭제 완료를 재조회로 확인하지 못했습니다.")
                time.sleep(2)
        final_reader_apps.append({
            "display_name": row["display_name"],
            "client_id": row["client_id"],
            "status": status,
        })
    summary.update({
        "verified_at": datetime.now(UTC).isoformat(), "role_assignments": 0,
        "applications": 0, "service_principals": 0, "custom_role": role_status,
        "reader_apps": final_reader_apps,
    })
    if role_status.startswith("retained"):
        print("사용자 지정 역할은 다른 활성·적격 할당이 있어 보존했습니다.")
    print("정리 확인: 진단 앱·SP·해당 역할 할당 없음. 영구 삭제·파일 폐기·데모 변경은 수행하지 않았습니다.")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EASM 진단·연동 리소스 전체 정리 - 기본값 조회만")
    parser.add_argument("--config-file", type=Path, required=True)
    parser.add_argument("--result-file", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--include-connected", action="store_true",
                        help="AWS CloudFormation 스택·StackSet 정리 및 Snowflake 정리 SQL 생성 포함")
    parser.add_argument("--skip-reader-apps", action="store_true",
                        help="Entra 위임 읽기 앱(EASM Report Evidence Reader 등) 정리 제외")
    parser.add_argument("--skip-aws", action="store_true",
                        help="AWS CloudFormation·StackSet 정리 제외")
    parser.add_argument("--aws-region", default=None, help="AWS EASM IAM 스택 배포 리전 (예: ap-northeast-2)")
    parser.add_argument("--aws-profile", default=None, help="AWS CLI 프로필 이름")
    parser.add_argument("--aws-summary-file", type=Path, default=None, help="easm-aws-wif-summary.json 경로")
    parser.add_argument("--aws-stack-name", default=None, help="AWS 키리스 스택 이름(EASM-*)")
    parser.add_argument("--aws-mgmt-target-stack-name", default=None, help="AWS 관리 계정 대상 스택 이름(EASM-*)")
    parser.add_argument("--aws-stackset-name", default=None, help="AWS 조직 StackSet 이름(EASM-*)")
    parser.add_argument("--snowflake-manifest", type=Path, default=None, help="easm-snowflake-wif-manifest.json 경로")
    parser.add_argument("--snowflake-account", action="append", default=[], help="정리 SQL을 생성할 Snowflake 계정 식별자")
    parser.add_argument("--snowflake-out-dir", type=Path, default=None, help="Snowflake 정리 SQL 출력 폴더")
    args = parser.parse_args(argv)
    try:
        if args.result_file and args.result_file.resolve() == args.config_file.resolve():
            raise ValueError("정리 결과로 원본 setup.json을 덮어쓸 수 없습니다.")
        target = load_target(args.config_file)
        result = execute(AzureCLI(), target, args.apply, include_reader_apps=not args.skip_reader_apps)
        run_connected = bool(
            args.include_connected or args.aws_region or args.aws_profile or args.aws_summary_file
            or args.aws_stack_name or args.aws_mgmt_target_stack_name or args.aws_stackset_name
            or args.snowflake_manifest or args.snowflake_account or args.snowflake_out_dir
        )
        if run_connected:
            out_dir = args.result_file.parent if args.result_file else args.config_file.parent
            connected = execute_connected_cleanup(
                args.config_file,
                out_dir,
                args.apply,
                skip_aws=args.skip_aws,
                aws_region=args.aws_region,
                aws_profile=args.aws_profile,
                aws_summary_file=args.aws_summary_file,
                aws_stack_name=args.aws_stack_name,
                aws_mgmt_target_stack_name=args.aws_mgmt_target_stack_name,
                aws_stackset_name=args.aws_stackset_name,
                snowflake_manifest=args.snowflake_manifest,
                snowflake_accounts=args.snowflake_account,
                snowflake_out_dir=args.snowflake_out_dir,
            )
            result["connected_platforms"] = connected
            print(json.dumps({"connected_platforms": connected}, ensure_ascii=False, indent=2))
        if args.apply and args.result_file:
            args.result_file.parent.mkdir(parents=True, exist_ok=True)
            args.result_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0
    except (ValueError, KeyError, TypeError, RuntimeError, OSError) as exc:
        print(f"정리 중단: {exc} 정리 완료로 처리하지 않았습니다.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
