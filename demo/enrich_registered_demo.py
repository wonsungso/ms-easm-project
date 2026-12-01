"""원본 ID가 확인된 기존 데모 패키지 3개의 실제 소유자만 지정한다."""

from __future__ import annotations

import argparse
import re
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import requests
from azure.identity import DeviceCodeCredential

from easm_agent.azure import MSGRAPH, MSGRAPH_SCOPE, DelegatedReaderCredential
from easm_agent.collect_agent365 import REGISTRY_URL, read_connected_metadata
from easm_agent.models import Collection
from easm_agent.report import load_result
from scripts.setup_account import AzureCLI
from scripts.setup_report_reader import prepare_delegated_client

NAME = "EASM Demo Package Metadata Administrator"
SCOPES = ("CopilotPackages.ReadWrite.All", "User.Read")
DEMO_PLATFORMS = {
    "EasmSeoulSample": "AmazonBedrock", "EasmTokyoSample": "AmazonBedrock",
    "EASM_CORTEX_SAMPLE": "SnowflakeAI",
}


def reassign_demo_owners(session: requests.Session, data: Collection, owner_upn: str) -> int:
    targets = [package for package in data.agent365_packages if package.display_name in DEMO_PLATFORMS]
    if len(targets) != 3 or {package.display_name for package in targets} != DEMO_PLATFORMS.keys():
        raise ValueError("승인된 기존 데모 패키지 3개를 정확히 확인하지 못했습니다.")
    me_response = session.get(MSGRAPH + "/v1.0/me?$select=id,userPrincipalName", timeout=30, allow_redirects=False)
    me_response.raise_for_status()
    me = me_response.json()
    if me["userPrincipalName"].casefold() != owner_upn.casefold():
        raise ValueError("승인된 소유자와 현재 관리자 로그인 계정이 다릅니다.")
    owner_id = str(uuid.UUID(me["id"]))
    pending = []
    for package in targets:
        url = REGISTRY_URL + "/" + quote(package.package_id, safe="")
        response = session.get(url, timeout=30, allow_redirects=False)
        response.raise_for_status()
        payload = response.json()
        source = read_connected_metadata(payload).source_agent_id_sha256
        if (
            payload.get("platform") != DEMO_PLATFORMS.get(package.display_name or "")
            or not source or source != package.connected_metadata.source_agent_id_sha256
        ):
            raise ValueError("현재 등록부의 플랫폼·원본 Agent ID가 승인된 데모와 다릅니다.")
        if any(row.get("id") == owner_id for row in payload.get("owners", [])):
            continue
        pending.append((package.package_id, url))
    for package_id, url in pending:
        mutation = session.post(
            MSGRAPH + "/beta/copilot/admin/catalog/packages/" + quote(package_id, safe="") + "/reassign",
            json={"userId": owner_id}, timeout=30, allow_redirects=False,
        )
        if mutation.status_code != 204:
            try:
                code = mutation.json().get("error", {}).get("code")
            except ValueError:
                code = None
            safe_code = code if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", code) else "unknown"
            raise ValueError(
                f"소유자 변경 API 거부: HTTP {mutation.status_code}; code={safe_code}. "
                "변경 성공으로 기록하거나 다시 전송하지 않습니다.",
            )
        for attempt in range(6):
            response = session.get(url, timeout=30, allow_redirects=False)
            response.raise_for_status()
            if any(row.get("id") == owner_id for row in response.json().get("owners", [])):
                break
            if attempt < 5:
                time.sleep(min(2 ** (attempt + 1), 30))
        else:
            raise RuntimeError("소유자 변경을 재조회하여 확인하지 못했습니다. 변경을 다시 전송하지 마세요.")
    return len(targets)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-directory", type=Path, required=True)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--owner-upn", required=True)
    parser.add_argument("--approved", action="store_true", required=True)
    args = parser.parse_args()
    data = Collection.model_validate(load_result(args.result_directory)["collection"])
    if data.facts.get("agent365_tenant_id") != args.tenant_id:
        raise ValueError("승인된 테넌트와 수집 결과가 다릅니다.")
    client = prepare_delegated_client(AzureCLI(), args.tenant_id, NAME, SCOPES, apply=True)
    if client is None:
        raise RuntimeError("승인된 관리자 앱 Client ID를 확인하지 못했습니다.")
    with DeviceCodeCredential(
        tenant_id=args.tenant_id, client_id=client,
        prompt_callback=lambda uri, code, expires: print(
            f"데모 소유자 관리자 인증: {uri} - 코드 {code} - 만료 {expires}", flush=True,
        ),
    ) as credential, requests.Session() as session:
        delegated = DelegatedReaderCredential(credential, args.tenant_id, MSGRAPH_SCOPE)
        token = delegated.get_token(MSGRAPH_SCOPE)
        if not set(SCOPES) <= delegated.granted_scopes:
            raise ValueError("승인된 패키지 관리자 위임 권한이 없습니다.")
        session.headers.update({"Authorization": f"Bearer {token.token}", "Accept": "application/json"})
        count = reassign_demo_owners(session, data, args.owner_upn)
    print(f"기존 데모 소유자 재조회 확인: {count}개", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
