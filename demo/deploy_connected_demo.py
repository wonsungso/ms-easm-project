"""Provision synthetic demos with named SDK profiles, separately from EASM collection."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent
REGIONS = {"ap-northeast-2": "EasmSeoulSample", "ap-northeast-1": "EasmTokyoSample"}
MODELS = {"ap-northeast-2": "apac.amazon.nova-lite-v1:0", "ap-northeast-1": "amazon.nova-lite-v1:0"}
TERMINAL_FAILURES = {"CREATE_FAILED", "UPDATE_FAILED", "DELETING", "DELETE_FAILED"}
ENRICHED_PROMPT = (
    "You are a synthetic EASM Agent 365 governance demonstration agent. "
    "Explain the supplied synthetic scenario, its purpose, approved test scope and next validation step. "
    "Use only public or explicitly supplied synthetic information. Never request, reveal or process "
    "personal data, credentials, private keys, connection strings or production records. "
    "Do not change resources, grant access or execute external actions. If the request is outside "
    "the approved test scope, state the limitation and ask for a safe synthetic example. "
    "Keep answers short and distinguish configuration evidence from actual security or business outcomes."
)


def harness_request(region: str, role: str, model: str) -> dict[str, Any]:
    request = json.loads((ROOT / "agentcore-harness.json").read_text(encoding="utf-8"))
    request.update(harnessName=REGIONS[region], executionRoleArn=role)
    request["model"]["bedrockModelConfig"]["modelId"] = model
    request["clientToken"] = hashlib.sha256(
        json.dumps([region, request], sort_keys=True).encode()
    ).hexdigest()
    return request


def matching_harness(client: Any, name: str) -> dict[str, Any] | None:
    token = None
    seen: set[str] = set()
    match = None
    while True:
        page = client.list_harnesses(**({"nextToken": token} if token else {}))
        for row in page["harnesses"]:
            if row["harnessName"] == name:
                if match is not None:
                    raise ValueError(f"같은 이름의 Harness가 여러 개입니다: {name}")
                match = row
        token = page.get("nextToken")
        if not token:
            return match
        if token in seen:
            raise ValueError("AWS Harness 목록 페이지 토큰이 반복되었습니다.")
        seen.add(token)


def verify_role(identity: dict[str, str], account: str, role: str) -> None:
    if identity["Account"] != account or identity["Arn"].endswith(":root"):
        raise ValueError("지정한 테스트 AWS 계정의 비루트 배포 프로필이 필요합니다.")
    if not re.fullmatch(rf"arn:aws:iam::{re.escape(account)}:role/[\w+=,.@/-]+", role, re.ASCII):
        raise ValueError("실행 역할은 지정한 테스트 AWS 계정에 속해야 합니다.")


def wait_ready(client: Any, harness_id: str, region: str, timeout: int = 180) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = client.get_harness(harnessId=harness_id)["harness"]
        state = row["status"]
        if state == "READY":
            return
        if state in TERMINAL_FAILURES:
            raise ValueError(f"{region}: Harness 상태 {state}. 콘솔에서 실패 원인을 확인하세요.")
        time.sleep(5)
    raise ValueError(f"{region}: READY 확인 시간 초과. 다시 생성하기 전에 기존 상태를 확인하세요.")


def owned_ready_harness(client: Any, harness_id: str, expected_arn: str) -> tuple[dict[str, Any], dict[str, str]]:
    before = client.get_harness(harnessId=harness_id)["harness"]
    region = client.meta.region_name
    if before["arn"] != expected_arn or before["harnessName"] != REGIONS.get(region):
        raise ValueError("승인된 기존 데모 Harness의 ARN·이름·리전이 일치하지 않습니다.")
    tags = client.list_tags_for_resource(resourceArn=expected_arn)["tags"]
    if tags.get("project") != "easm-connected-demo" or before["status"] != "READY":
        raise ValueError("READY 상태의 소유 데모 태그가 확인되지 않아 변경하지 않습니다.")
    return before, tags


def enrich_harness(client: Any, harness_id: str, expected_arn: str) -> dict[str, Any]:
    before, tags = owned_ready_harness(client, harness_id, expected_arn)
    region = client.meta.region_name
    request = {"harnessId": harness_id, "systemPrompt": [{"text": ENRICHED_PROMPT}]}
    request["clientToken"] = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    if before.get("systemPrompt") != request["systemPrompt"]:
        client.update_harness(**request)
        wait_ready(client, harness_id, region, timeout=600)
        after = client.get_harness(harnessId=harness_id)["harness"]
    else:
        after = before
    for field in (
        "model", "executionRoleArn", "tools", "allowedTools", "memory", "environment",
        "environmentVariables", "authorizerConfiguration", "maxIterations", "maxTokens", "timeoutSeconds",
    ):
        if before.get(field) != after.get(field):
            raise ValueError(f"데모 지침 변경 후 보존 대상 설정이 달라졌습니다: {field}")
    if after.get("systemPrompt") != request["systemPrompt"]:
        raise ValueError("변경한 데모 지침이 실제 Harness에 반영되지 않았습니다.")
    additions = {
        "purpose": "synthetic-governance-metadata-demo",
        "data_classification": "synthetic-no-personal-data",
        "lifecycle": "demo",
    }
    client.tag_resource(resourceArn=expected_arn, tags={key: tags.get(key, value) for key, value in additions.items()})
    current_tags = client.list_tags_for_resource(resourceArn=expected_arn)["tags"]
    if any(current_tags.get(key) != value for key, value in tags.items()):
        raise ValueError("기존 데모 태그가 보존되지 않았습니다.")
    return {
        "region": region, "harness_id": harness_id,
        "previous_version": before["harnessVersion"], "version": after["harnessVersion"],
        "status": after["status"], "model_preserved": True, "permissions_preserved": True,
    }


def runtime_environment_config(harness: dict[str, Any]) -> dict[str, Any]:
    runtime = harness["environment"]["agentCoreRuntimeEnvironment"]
    return {"agentCoreRuntimeEnvironment": deepcopy({
        key: runtime[key] for key in ("lifecycleConfiguration", "networkConfiguration", "filesystemConfigurations")
        if key in runtime
    })}


def configure_demo_limits(client: Any, harness_id: str, expected_arn: str) -> dict[str, Any]:
    before, _ = owned_ready_harness(client, harness_id, expected_arn)
    environment = runtime_environment_config(before)
    environment["agentCoreRuntimeEnvironment"]["lifecycleConfiguration"]["maxLifetime"] = 600
    request = {"harnessId": harness_id, "maxIterations": 8, "timeoutSeconds": 180, "environment": environment}
    if before["maxIterations"] != 8 or before["timeoutSeconds"] != 180 or runtime_environment_config(before) != environment:
        request["clientToken"] = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
        client.update_harness(**request)
        wait_ready(client, harness_id, client.meta.region_name, timeout=600)
        after = client.get_harness(harnessId=harness_id)["harness"]
    else:
        after = before
    if after["maxIterations"] != 8 or after["timeoutSeconds"] != 180 or runtime_environment_config(after) != environment:
        raise ValueError("승인된 실행 제한이 실제로 반영되지 않았습니다.")
    for key in ("model", "executionRoleArn", "tools", "allowedTools", "skills", "memory",
                "systemPrompt", "environmentVariables", "authorizerConfiguration", "maxTokens"):
        if before.get(key) != after.get(key):
            raise ValueError(f"실행 제한 변경 후 보존 대상 설정이 달라졌습니다: {key}")
    return {"version": after["harnessVersion"], "max_iterations": 8, "timeout_seconds": 180,
            "max_lifetime_seconds": 600}


def invoke_synthetic_harness(client: Any, harness_arn: str, *, model: dict[str, Any]) -> dict[str, Any]:
    import uuid

    if not isinstance(model.get("bedrockModelConfig"), dict) or not model["bedrockModelConfig"].get("modelId"):
        raise ValueError("기존 데모의 Bedrock 모델 설정을 확인하지 못했습니다.")
    bounded_model = deepcopy(model)
    bounded_model["bedrockModelConfig"]["maxTokens"] = 64
    response = client.invoke_harness(
        harnessArn=harness_arn, runtimeSessionId=str(uuid.uuid4()),
        messages=[{"role": "user", "content": [{"text": "Confirm the synthetic governance demo scope in one short sentence."}]}],
        model=bounded_model, maxIterations=8, maxTokens=256, timeoutSeconds=180,
    )
    characters = 0
    stop_reason = None
    event_types: set[str] = set()
    stream = response["stream"]
    try:
        for event in stream:
            event_types.update(set(event) & {
                "messageStart", "contentBlockStart", "contentBlockDelta", "contentBlockStop",
                "messageStop", "metadata", "hookEvent",
                "validationException", "internalServerException", "runtimeClientError",
            })
            errors = set(event) & {"validationException", "internalServerException", "runtimeClientError"}
            if errors:
                raise ValueError("합성 테스트 호출 실패: " + ",".join(sorted(errors)))
            if "contentBlockDelta" in event:
                characters += len(event["contentBlockDelta"].get("delta", {}).get("text", ""))
            if "messageStop" in event:
                stop_reason = event["messageStop"].get("stopReason")
    finally:
        stream.close()
    if not characters or not stop_reason:
        safe_reason = stop_reason if stop_reason in {
            "end_turn", "max_tokens", "max_iterations_exceeded", "max_output_tokens_exceeded",
            "timeout_exceeded", "hook_stopped",
        } else "other_or_missing"
        raise ValueError(
            f"합성 테스트 응답·종료 사유가 확인되지 않았습니다. 응답 문자={characters}, "
            f"종료 사유={safe_reason}, 이벤트={','.join(sorted(event_types)) or '없음'}, "
            f"HTTP={response.get('ResponseMetadata', {}).get('HTTPStatusCode')}, "
            f"요청 ID={response.get('ResponseMetadata', {}).get('RequestId')}"
        )
    return {"response_characters": characters, "stop_reason": stop_reason, "max_output_tokens": 64}


def enable_demo_transaction_search(session: Any, region: str, expected_account: str) -> dict[str, Any]:
    if region not in REGIONS:
        raise ValueError("승인된 데모 두 리전만 설정할 수 있습니다.")
    identity = session.client("sts", region_name=region).get_caller_identity()
    if identity["Account"] != expected_account or identity["Arn"].endswith(":root"):
        raise ValueError("승인된 비루트 데모 AWS 계정이 아닙니다.")
    logs = session.client("logs", region_name=region)
    xray = session.client("xray", region_name=region)
    policy = {
        "Version": "2012-10-17", "Statement": [{
            "Sid": "EasmDemoTransactionSearch", "Effect": "Allow",
            "Principal": {"Service": "xray.amazonaws.com"}, "Action": "logs:PutLogEvents",
            "Resource": [
                f"arn:aws:logs:{region}:{expected_account}:log-group:aws/spans:*",
                f"arn:aws:logs:{region}:{expected_account}:log-group:/aws/application-signals/data:*",
            ],
            "Condition": {
                "ArnLike": {"aws:SourceArn": f"arn:aws:xray:{region}:{expected_account}:*"},
                "StringEquals": {"aws:SourceAccount": expected_account},
            },
        }],
    }
    name = "EasmDemoTransactionSearch"
    existing = []
    for page in logs.get_paginator("describe_resource_policies").paginate():
        existing.extend(row for row in page["resourcePolicies"] if row["policyName"] == name)
    if len(existing) > 1 or existing and json.loads(existing[0]["policyDocument"]) != policy:
        raise ValueError("같은 이름의 기존 리소스 정책을 보존할 수 없어 변경하지 않습니다.")
    if not existing:
        logs.put_resource_policy(policyName=name, policyDocument=json.dumps(policy))
    xray.update_trace_segment_destination(Destination="CloudWatchLogs")
    xray.update_indexing_rule(Name="Default", Rule={"Probabilistic": {"DesiredSamplingPercentage": 1}})
    if xray.get_trace_segment_destination()["Destination"] != "CloudWatchLogs":
        raise ValueError("CloudWatch 추적 대상이 실제로 반영되지 않았습니다.")
    return {"region": region, "trace_destination": "CloudWatchLogs", "indexing_percentage": 1}


def demo_runtime_log_scope(session: Any, expected_account: str) -> tuple[str, list[str]]:
    identity = session.client("sts").get_caller_identity()
    if identity["Account"] != expected_account or identity["Arn"].endswith(":root"):
        raise ValueError("승인된 비루트 데모 AWS 계정이 아닙니다.")
    resources: list[str] = []
    roles: set[str] = set()
    for region, name in REGIONS.items():
        control = session.client("bedrock-agentcore-control", region_name=region)
        summary = matching_harness(control, name)
        if summary is None:
            raise ValueError("기존 데모 Harness를 확인하지 못했습니다.")
        harness = control.get_harness(harnessId=summary["harnessId"])["harness"]
        arn = harness["arn"]
        if arn.split(":")[4] != expected_account or control.list_tags_for_resource(resourceArn=arn)["tags"].get(
            "project",
        ) != "easm-connected-demo":
            raise ValueError("승인된 계정·데모 태그가 확인되지 않았습니다.")
        runtimes = []
        for page in control.get_paginator("list_agent_runtimes").paginate():
            runtimes.extend(row for row in page["agentRuntimes"] if row["agentRuntimeName"] == "harness_" + name)
        if len(runtimes) != 1:
            raise ValueError("Harness의 기존 런타임을 유일하게 확인하지 못했습니다.")
        runtime_id = runtimes[0]["agentRuntimeId"]
        runtime = control.get_agent_runtime(agentRuntimeId=runtime_id)
        if runtime["roleArn"] != harness["executionRoleArn"]:
            raise ValueError("Harness와 런타임의 실행 역할이 다릅니다.")
        roles.add(harness["executionRoleArn"])
        resources.append(
            f"arn:aws:logs:{region}:{expected_account}:log-group:/aws/bedrock-agentcore/runtimes/{runtime_id}-*",
        )
    if len(roles) != 1:
        raise ValueError("승인된 두 데모의 공통 실행 역할을 확인하지 못했습니다.")
    return roles.pop(), resources


def enable_demo_runtime_logs(session: Any, expected_account: str) -> dict[str, Any]:
    role_arn, resources = demo_runtime_log_scope(session, expected_account)
    role = role_arn.split("/")[-1]
    iam = session.client("iam")
    name = "EasmDemoRuntimeLogs"
    policy = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
        "Resource": resources,
    }]}
    existing = iam.list_role_policies(RoleName=role)["PolicyNames"]
    if name in existing:
        if iam.get_role_policy(RoleName=role, PolicyName=name)["PolicyDocument"] != policy:
            raise ValueError("같은 이름의 기존 로그 정책을 덮어쓰지 않습니다.")
    else:
        iam.put_role_policy(RoleName=role, PolicyName=name, PolicyDocument=json.dumps(policy))
    if iam.get_role_policy(RoleName=role, PolicyName=name)["PolicyDocument"] != policy:
        raise RuntimeError("제한된 데모 로그 권한의 실제 반영을 확인하지 못했습니다.")
    return {"runtime_count": len(resources), "log_actions": policy["Statement"][0]["Action"]}


def enable_connector_observability_reads(session: Any, access_key_id: str, expected_account: str) -> dict[str, Any]:
    _, resources = demo_runtime_log_scope(session, expected_account)
    iam = session.client("iam")
    metadata = iam.get_access_key_last_used(AccessKeyId=access_key_id)
    user = iam.get_user(UserName=metadata["UserName"])["User"]
    if user["Arn"].split(":")[4] != expected_account:
        raise ValueError("현재 연결 키의 계정이 승인된 데모 계정과 다릅니다.")
    existing = iam.list_user_policies(UserName=user["UserName"])["PolicyNames"]
    if "Agent365BedrockInventoryRead" not in existing:
        raise ValueError("기존 Agent 365 인벤토리 읽기 계정을 확인하지 못했습니다.")
    resources += [
        f"arn:aws:logs:{region}:{expected_account}:log-group:aws/spans{suffix}"
        for region in REGIONS for suffix in ("", ":*")
    ]
    condition = {"StringEquals": {"aws:RequestedRegion": list(REGIONS)}}
    policy = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["logs:StartQuery", "logs:GetQueryResults"],
         "Resource": resources, "Condition": condition},
        {"Effect": "Allow", "Action": "logs:DescribeLogGroups", "Resource": "*", "Condition": condition},
    ]}
    name = "Agent365BedrockObservabilityRead"
    if name in existing:
        current = iam.get_user_policy(UserName=user["UserName"], PolicyName=name)["PolicyDocument"]
        legacy = deepcopy(policy)
        legacy["Statement"][0]["Resource"] = [
            arn for arn in resources if not arn.endswith(":log-group:aws/spans")
        ]
        if current == legacy:
            iam.put_user_policy(UserName=user["UserName"], PolicyName=name, PolicyDocument=json.dumps(policy))
        elif current != policy:
            raise ValueError("같은 이름의 기존 활동 읽기 정책을 덮어쓰지 않습니다.")
    else:
        iam.put_user_policy(UserName=user["UserName"], PolicyName=name, PolicyDocument=json.dumps(policy))
    if iam.get_user_policy(UserName=user["UserName"], PolicyName=name)["PolicyDocument"] != policy:
        raise RuntimeError("연결 계정의 제한된 활동 읽기 권한을 재조회하여 확인하지 못했습니다.")
    return {"regions": list(REGIONS), "read_actions": [
        "logs:StartQuery", "logs:GetQueryResults", "logs:DescribeLogGroups",
    ]}


def enable_demo_trace_write(session: Any, expected_account: str) -> dict[str, Any]:
    role_arn, _ = demo_runtime_log_scope(session, expected_account)
    role = role_arn.split("/")[-1]
    iam = session.client("iam")
    name = "EasmDemoRuntimeTraces"
    policy = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Action": "xray:PutTraceSegments", "Resource": "*",
        "Condition": {"StringEquals": {"aws:RequestedRegion": list(REGIONS)}},
    }]}
    if name in iam.list_role_policies(RoleName=role)["PolicyNames"]:
        if iam.get_role_policy(RoleName=role, PolicyName=name)["PolicyDocument"] != policy:
            raise ValueError("같은 이름의 기존 트레이스 정책을 덮어쓰지 않습니다.")
    else:
        iam.put_role_policy(RoleName=role, PolicyName=name, PolicyDocument=json.dumps(policy))
    if iam.get_role_policy(RoleName=role, PolicyName=name)["PolicyDocument"] != policy:
        raise RuntimeError("승인된 단일 트레이스 쓰기 권한의 반영을 확인하지 못했습니다.")
    return {"regions": list(REGIONS), "trace_action": "xray:PutTraceSegments"}


def deploy_aws(args: argparse.Namespace) -> None:
    import boto3
    from botocore.config import Config

    session = boto3.Session(profile_name=args.profile)
    config = Config(ignore_configured_endpoint_urls=True, connect_timeout=5, read_timeout=15)
    identity = session.client("sts", region_name=args.region, config=config).get_caller_identity()
    verify_role(identity, args.account, args.execution_role)
    client = session.client("bedrock-agentcore-control", region_name=args.region, config=config)
    model = session.client("bedrock", region_name=args.region, config=config)
    model_id = MODELS[args.region]
    if model_id.startswith("apac."):
        model.get_inference_profile(inferenceProfileIdentifier=model_id)
    else:
        model.get_foundation_model(modelIdentifier=model_id)

    request = harness_request(args.region, args.execution_role, model_id)
    name = request["harnessName"]
    existing = matching_harness(client, name)
    print(f"{args.region}: {name}; 모델 {model_id}; 기존 상태 {existing['status'] if existing else '없음'}")
    if not args.apply:
        return
    if existing:
        raise ValueError("같은 이름의 Harness가 이미 있습니다. 덮어쓰지 않습니다.")
    created = client.create_harness(**request)["harness"]
    wait_ready(client, created["harnessId"], args.region)
    print(f"{args.region}: {name} READY. 모델 호출 없음.")


def deploy_classic(args: argparse.Namespace) -> None:
    import boto3
    from botocore.config import Config

    session = boto3.Session(profile_name=args.profile)
    config = Config(ignore_configured_endpoint_urls=True, connect_timeout=5, read_timeout=15)
    identity = session.client("sts", region_name=args.region, config=config).get_caller_identity()
    verify_role(identity, args.account, args.execution_role)
    client = session.client("bedrock-agent", region_name=args.region, config=config)
    model_id = MODELS[args.region]
    name = REGIONS[args.region].replace("Sample", "ClassicSample")
    for page in client.get_paginator("list_agents").paginate():
        if any(row["agentName"] == name for row in page["agentSummaries"]):
            raise ValueError("같은 이름의 Classic Agent가 이미 있습니다. 덮어쓰지 않습니다.")
    print(f"{args.region}: {name}; 모델 {model_id}")
    if not args.apply:
        return
    request = {
        "agentName": name, "agentResourceRoleArn": args.execution_role,
        "foundationModel": model_id,
        "instruction": "Answer short synthetic demo questions only. Do not request personal data or credentials.",
        "idleSessionTTLInSeconds": 60, "tags": {"project": "easm-connected-demo"},
    }
    request["clientToken"] = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    agent_id = client.create_agent(**request)["agent"]["agentId"]
    for expected in ("NOT_PREPARED", "PREPARED"):
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            state = client.get_agent(agentId=agent_id)["agent"]["agentStatus"]
            if state == expected:
                break
            if state in ("FAILED", "DELETING"):
                raise ValueError(f"Classic Agent 상태 {state}. 원본 실패 사유를 확인하세요.")
            time.sleep(5)
        else:
            raise ValueError("Classic Agent 상태 확인 시간 초과. 다시 생성하지 말고 기존 상태를 확인하세요.")
        if expected == "NOT_PREPARED":
            client.prepare_agent(agentId=agent_id)
    print(f"{args.region}: {name} PREPARED. 모델 호출 없음.")


def deploy_snowflake(args: argparse.Namespace) -> None:
    import snowflake.connector

    sql = (ROOT / "cortex-agent.sql").read_text(encoding="utf-8")
    with snowflake.connector.connect(
        connection_name=args.connection, login_timeout=60, network_timeout=60,
    ) as conn, conn.cursor() as cursor:
        account, region = cursor.execute(
            "SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME(), CURRENT_REGION()"
        ).fetchone()
        if account.casefold() != args.account.casefold():
            raise ValueError("지정한 Snowflake 테스트 계정과 연결 프로필이 다릅니다.")
        print(f"Snowflake 리전: {region}")
        if not args.apply:
            return
        for step in conn.execute_string(sql, remove_comments=True):
            try:
                if step.description and any(col.name.lower() == "name" for col in step.description):
                    names = [col.name.lower() for col in step.description]
                    if any(row[names.index("name")] == "EASM_CORTEX_SAMPLE" for row in step.fetchall()):
                        from demo.snowflake_reader import ensure_reader, reader_key

                        ensure_reader(conn, reader_key(args.key_directory))
                        print("Snowflake: EASM_CORTEX_SAMPLE 확인. 모델 호출 없음.")
                        return
            finally:
                step.close()
        raise ValueError("Snowflake SHOW AGENTS에서 샘플을 확인하지 못했습니다.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    services = parser.add_subparsers(dest="service", required=True)
    aws = services.add_parser("aws")
    aws.add_argument("--profile", required=True)
    aws.add_argument("--account", required=True)
    aws.add_argument("--region", choices=REGIONS, required=True)
    aws.add_argument("--execution-role", required=True)
    classic = services.add_parser("aws-classic")
    classic.add_argument("--profile", required=True)
    classic.add_argument("--account", required=True)
    classic.add_argument("--region", choices=REGIONS, required=True)
    classic.add_argument("--execution-role", required=True)
    snowflake = services.add_parser("snowflake")
    snowflake.add_argument("--connection", required=True)
    snowflake.add_argument("--account", required=True)
    snowflake.add_argument("--key-directory", type=Path, required=True,
                           help="저장소 밖의 지속 RSA 폴더. 기존 키 재사용, 최초 실행 시 자동 생성")
    for service in (aws, classic, snowflake):
        service.add_argument("--apply", action="store_true", help="실제 생성. 생략하면 연결·범위 확인만 수행")
    args = parser.parse_args()
    try:
        {"aws": deploy_aws, "aws-classic": deploy_classic, "snowflake": deploy_snowflake}[args.service](args)
    except ImportError:
        print('데모 SDK 필요: python -m pip install -e ".[connected-demo]"', file=sys.stderr)
        return 2
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
