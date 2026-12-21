"""승인된 관리자 위임 클라이언트를 준비한다. 기본 보고서 앱은 읽기 전용이며 비밀·키·역할은 생성하지 않는다."""

from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

try:
    from scripts.setup_account import GRAPH_APP_ID, AzureCLI
except ModuleNotFoundError as exc:
    if exc.name != "scripts":
        raise
    from setup_account import GRAPH_APP_ID, AzureCLI  # type: ignore[no-redef]

NAME = "EASM Report Evidence Reader"
SCOPES = ("AgentIdentity.Read.All", "Policy.Read.All")
POWER_PLATFORM_APP_ID = "8578e004-a5c6-46e7-913e-12f58912df43"
EVALUATION_NAME = "EASM-Copilot-Evaluation-Reader"
EVALUATION_SCOPES = ("CopilotStudio.MakerOperations.Read",)


def prepare_delegated_client(
    cli: AzureCLI, tenant: str, name: str, scopes: tuple[str, ...], *, apply: bool,
    resource_app_id: str = GRAPH_APP_ID, tenant_consent: bool = True,
) -> str | None:
    tenant = str(uuid.UUID(tenant))
    if str(uuid.UUID(cli.run("account", "show")["tenantId"])) != tenant:
        raise ValueError("승인된 관리자 로그인 테넌트와 다릅니다.")
    graph = cli.run("ad", "sp", "show", "--id", resource_app_id)
    available = {row["value"]: row["id"] for row in graph["oauth2PermissionScopes"] if row["isEnabled"]}
    if not set(scopes) <= available.keys():
        raise ValueError("공식 리소스의 위임 읽기 권한을 확인하지 못했습니다.")
    access = [{"id": available[scope], "type": "Scope"} for scope in scopes]
    required = [{"resourceAppId": resource_app_id, "resourceAccess": access}]
    if not name or "'" in name:
        raise ValueError("지원하지 않는 앱 이름입니다.")
    apps = cli.run("ad", "app", "list", "--filter", f"displayName eq '{name}'")
    if len(apps) > 1:
        raise ValueError("같은 이름의 앱이 여러 개여서 선택하지 않습니다.")
    app = apps[0] if apps else None
    configured = {
        (api["resourceAppId"], entry["id"], entry["type"])
        for api in app.get("requiredResourceAccess", []) for entry in api["resourceAccess"]
    } if app else set()
    if app and (
        app.get("signInAudience") != "AzureADMyOrg" or app.get("isFallbackPublicClient") is not True
        or app.get("passwordCredentials") or app.get("keyCredentials")
        or configured != {(resource_app_id, row["id"], "Scope") for row in access}
    ):
        raise ValueError("기존 앱이 승인된 비밀 없는 위임 구성과 다릅니다. 덮어쓰지 않습니다.")
    if not apply:
        return app["appId"] if app else None
    if app is None:
        app = cli.run("rest", "--method", "POST", "--url", "https://graph.microsoft.com/v1.0/applications",
                      "--body", json.dumps({
                          "displayName": name, "signInAudience": "AzureADMyOrg",
                          "isFallbackPublicClient": True, "requiredResourceAccess": required,
                          "publicClient": {"redirectUris": ["http://localhost"]},
                      }))
    client = str(uuid.UUID(app["appId"]))
    principals = cli.run("ad", "sp", "list", "--filter", f"appId eq '{client}'")
    if len(principals) > 1:
        raise ValueError("읽기 앱의 서비스 주체가 중복되었습니다.")
    if not principals:
        cli.run("ad", "sp", "create", "--id", client)
    def granted_scopes() -> set[str]:
        grants = cli.run("ad", "app", "permission", "list-grants", "--id", client)
        return {scope for row in grants if row["resourceId"] == graph["id"]
                and (not tenant_consent or row["consentType"] == "AllPrincipals")
                for scope in row["scope"].split()}

    granted = granted_scopes()
    if granted - set(scopes):
        raise ValueError("승인 범위 밖의 기존 위임 권한이 있습니다. 변경하지 않습니다.")
    if not tenant_consent:
        return client
    if not set(scopes) <= granted:
        cli.run("ad", "app", "permission", "admin-consent", "--id", client)
    for attempt in range(6):
        granted = granted_scopes()
        if granted == set(scopes):
            return client
        if granted - set(scopes):
            raise ValueError("승인 범위 밖의 위임 권한이 확인되었습니다.")
        if attempt < 5:
            time.sleep(min(2 ** (attempt + 1), 30))
    raise RuntimeError("두 위임 읽기 권한의 관리자 동의 전파를 확인하지 못했습니다. 동의를 다시 전송하지 마세요.")


def prepare_reader(cli: AzureCLI, tenant: str, *, apply: bool) -> str | None:
    return prepare_delegated_client(cli, tenant, NAME, SCOPES, apply=apply)


def prepare_evaluation_reader(cli: AzureCLI, tenant: str, *, apply: bool) -> str | None:
    return prepare_delegated_client(
        cli, tenant, EVALUATION_NAME, EVALUATION_SCOPES, apply=apply,
        resource_app_id=POWER_PLATFORM_APP_ID, tenant_consent=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--include-copilot-evaluations", action="store_true",
                        help="별도 평가 읽기 앱 준비. 테넌트 전체 동의 대신 수집 시 사용자 동의")
    parser.add_argument("--output", type=Path, default=Path(".easm-agent/report-reader.json"))
    args = parser.parse_args()
    client = prepare_reader(AzureCLI(), args.tenant_id, apply=args.apply)
    if args.apply:
        values = {"tenant_id": str(uuid.UUID(args.tenant_id)), "conditional_access_client_id": client}
        if args.output.exists() and json.loads(args.output.read_text(encoding="utf-8")) != values:
            raise ValueError("다른 테넌트·읽기 앱의 기존 설정은 덮어쓰지 않습니다.")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(values, indent=2), encoding="utf-8")
    if args.include_copilot_evaluations:
        evaluation_client = prepare_evaluation_reader(AzureCLI(), args.tenant_id, apply=args.apply)
        if args.apply:
            target = args.output.with_name("copilot-evaluation-reader.json")
            values = {"tenant_id": str(uuid.UUID(args.tenant_id)), "evaluation_client_id": evaluation_client}
            if target.exists() and json.loads(target.read_text(encoding="utf-8")) != values:
                raise ValueError("다른 테넌트·평가 읽기 앱의 기존 설정은 덮어쓰지 않습니다.")
            target.write_text(json.dumps(values, indent=2), encoding="utf-8")
            print("Copilot 평가 읽기 앱 준비 완료 - 수집 시 사용자 인증·동의를 완료하세요.", flush=True)
    print("보고서 읽기 앱 준비 완료" if args.apply else "보고서 읽기 앱 사전 확인 완료")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
