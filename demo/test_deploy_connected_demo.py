import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from demo.deploy_connected_demo import (
    ENRICHED_PROMPT,
    MODELS,
    REGIONS,
    configure_demo_limits,
    deploy_aws,
    deploy_classic,
    enable_connector_observability_reads,
    enable_demo_runtime_logs,
    enable_demo_trace_write,
    enable_demo_transaction_search,
    enrich_harness,
    harness_request,
    invoke_synthetic_harness,
    matching_harness,
    verify_role,
)

ACCOUNT = "123456789012"
ROLE = f"arn:aws:iam::{ACCOUNT}:role/Demo"


@pytest.mark.parametrize("already_configured", [False, True])
def test_demo_limit_update_preserves_model_role_and_idle_timeout(already_configured):
    from copy import deepcopy

    arn = f"arn:aws:bedrock-agentcore:ap-northeast-2:{ACCOUNT}:harness/sample"
    before = {
        "arn": arn, "harnessId": "sample", "harnessName": "EasmSeoulSample", "status": "READY",
        "harnessVersion": "2", "model": {"bedrockModelConfig": {"modelId": "existing", "maxTokens": 128}},
        "executionRoleArn": ROLE, "maxTokens": 256,
        "maxIterations": 8 if already_configured else 2,
        "timeoutSeconds": 180 if already_configured else 30,
        "environment": {"agentCoreRuntimeEnvironment": {"agentRuntimeArn": "read-only-runtime-arn",
            "agentRuntimeId": "read-only-runtime-id", "agentRuntimeName": "read-only-runtime-name",
            "lifecycleConfiguration": {
            "idleRuntimeSessionTimeout": 60, "maxLifetime": 600 if already_configured else 120,
        }}},
    }
    after = deepcopy(before)
    after["maxIterations"], after["timeoutSeconds"] = 8, 180
    after["environment"]["agentCoreRuntimeEnvironment"]["lifecycleConfiguration"]["maxLifetime"] = 600
    client = Mock()
    client.meta.region_name = "ap-northeast-2"
    client.get_harness.side_effect = [{"harness": before}, {"harness": after}, {"harness": after}]
    client.list_tags_for_resource.return_value = {"tags": {"project": "easm-connected-demo"}}
    configure_demo_limits(client, "sample", arn)
    if already_configured:
        client.update_harness.assert_not_called()
    else:
        request = client.update_harness.call_args.kwargs
        assert set(request) == {"harnessId", "maxIterations", "timeoutSeconds", "environment", "clientToken"}
        assert before["environment"]["agentCoreRuntimeEnvironment"]["lifecycleConfiguration"]["maxLifetime"] == 120
        assert request["environment"]["agentCoreRuntimeEnvironment"]["lifecycleConfiguration"]["idleRuntimeSessionTimeout"] == 60
        session = pytest.importorskip("botocore.session").get_session()
        shape = session.get_service_model("bedrock-agentcore-control").operation_model("UpdateHarness").input_shape
        pytest.importorskip("botocore.validate").validate_parameters(request, shape)


def test_runtime_logging_preserves_existing_policy_and_limits_two_demo_runtime_groups():
    from demo.deploy_connected_demo import REGIONS

    session, sts, control, iam = Mock(), Mock(), Mock(), Mock()
    sts.get_caller_identity.return_value = {"Account": ACCOUNT, "Arn": ROLE}
    names = iter(REGIONS.values())
    control.list_harnesses.side_effect = [
        {"harnesses": [{"harnessName": name, "harnessId": name}]} for name in REGIONS.values()
    ]
    control.get_harness.side_effect = [{"harness": {
        "arn": f"arn:aws:bedrock-agentcore:{region}:{ACCOUNT}:harness/{name}", "executionRoleArn": ROLE,
    }} for region, name in REGIONS.items()]
    control.list_tags_for_resource.return_value = {"tags": {"project": "easm-connected-demo"}}
    control.get_paginator.return_value.paginate.side_effect = lambda: [{
        "agentRuntimes": [{"agentRuntimeName": "harness_" + next(names), "agentRuntimeId": "demo-runtime"}],
    }]
    control.get_agent_runtime.return_value = {"roleArn": ROLE}
    iam.list_role_policies.return_value = {"PolicyNames": ["existing-model-policy"]}
    iam.get_role_policy.side_effect = lambda **kw: {
        "PolicyDocument": json.loads(iam.put_role_policy.call_args.kwargs["PolicyDocument"]),
    }
    session.client.side_effect = lambda name, **kw: {
        "sts": sts, "iam": iam, "bedrock-agentcore-control": control,
    }[name]
    assert enable_demo_runtime_logs(session, ACCOUNT)["runtime_count"] == 2
    request = iam.put_role_policy.call_args.kwargs
    assert request["PolicyName"] == "EasmDemoRuntimeLogs" and request["RoleName"] == "Demo"
    assert "existing-model-policy" not in request["PolicyDocument"]
    assert "/runtimes/demo-runtime-*" in request["PolicyDocument"]
    assert "xray" not in request["PolicyDocument"]


@pytest.mark.parametrize("conflicting", [False, True])
def test_connector_observability_policy_keeps_inventory_and_excludes_write_or_unmask(conflicting):
    session, iam = Mock(), Mock()
    session.client.return_value = iam
    iam.get_access_key_last_used.return_value = {"UserName": "connector"}
    iam.get_user.return_value = {"User": {"UserName": "connector", "Arn": f"arn:aws:iam::{ACCOUNT}:user/connector"}}
    name = "Agent365BedrockObservabilityRead"
    iam.list_user_policies.return_value = {"PolicyNames": ["Agent365BedrockInventoryRead", *([name] if conflicting else [])]}
    if conflicting:
        iam.get_user_policy.return_value = {"PolicyDocument": {"unexpected": True}}
    else:
        iam.get_user_policy.side_effect = lambda **kw: {
            "PolicyDocument": json.loads(iam.put_user_policy.call_args.kwargs["PolicyDocument"]),
        }
    with patch("demo.deploy_connected_demo.demo_runtime_log_scope", return_value=(ROLE, ["demo-log-group"])):
        if conflicting:
            with pytest.raises(ValueError, match="덮어쓰지"):
                enable_connector_observability_reads(session, "synthetic-key-id", ACCOUNT)
            iam.put_user_policy.assert_not_called()
            return
        result = enable_connector_observability_reads(session, "synthetic-key-id", ACCOUNT)
    assert len(result["read_actions"]) == 3
    document = json.loads(iam.put_user_policy.call_args.kwargs["PolicyDocument"])
    assert document["Statement"][0]["Resource"][0] == "demo-log-group"
    for region in REGIONS:
        assert f"arn:aws:logs:{region}:{ACCOUNT}:log-group:aws/spans" in document["Statement"][0]["Resource"]
        assert f"arn:aws:logs:{region}:{ACCOUNT}:log-group:aws/spans:*" in document["Statement"][0]["Resource"]
    assert document["Statement"][1]["Condition"]["StringEquals"]["aws:RequestedRegion"] == list(REGIONS)
    assert all(word not in json.dumps(document) for word in ("Unmask", "PassRole", "Delete", "PutLogEvents"))


def test_demo_trace_policy_adds_only_authorized_action_and_regions():
    iam, session = Mock(), Mock()
    session.client.return_value = iam
    iam.list_role_policies.return_value = {"PolicyNames": ["existing-model-policy"]}
    iam.get_role_policy.side_effect = lambda **kw: {
        "PolicyDocument": json.loads(iam.put_role_policy.call_args.kwargs["PolicyDocument"]),
    }
    with patch("demo.deploy_connected_demo.demo_runtime_log_scope", return_value=(ROLE, [])):
        enable_demo_trace_write(session, ACCOUNT)
    request = iam.put_role_policy.call_args.kwargs
    statement = json.loads(request["PolicyDocument"])["Statement"][0]
    assert request["PolicyName"] == "EasmDemoRuntimeTraces"
    assert statement["Action"] == "xray:PutTraceSegments"
    assert statement["Condition"]["StringEquals"]["aws:RequestedRegion"] == list(REGIONS)


@pytest.mark.parametrize("already_owned,mismatch", [(True, False), (False, True)])
def test_demo_owner_reassignment_validates_all_source_ids_before_any_write(already_owned, mismatch):
    from datetime import UTC, datetime

    from demo.enrich_registered_demo import DEMO_PLATFORMS, reassign_demo_owners
    from easm_agent.models import Agent365Package, Collection, ConnectedAgentMetadata

    owner = "11111111-1111-4111-8111-111111111111"
    packages = [Agent365Package(
        package_id=name, display_name=name, platform=platform,
        connected_metadata=ConnectedAgentMetadata(source_agent_id_sha256="known"),
    ) for name, platform in DEMO_PLATFORMS.items()]
    data = Collection(collected_at=datetime.now(UTC), agent365_packages=packages)
    responses = [Mock(json=Mock(return_value={"id": owner, "userPrincipalName": "owner@example.invalid"}))]
    responses.extend(Mock(json=Mock(return_value={
        "platform": package.platform, "owners": [{"id": owner}] if already_owned else [],
    })) for package in packages)
    session = Mock()
    session.get.side_effect = responses
    with patch("demo.enrich_registered_demo.read_connected_metadata") as metadata:
        metadata.side_effect = [
            ConnectedAgentMetadata(source_agent_id_sha256="known"),
            ConnectedAgentMetadata(source_agent_id_sha256="known"),
            ConnectedAgentMetadata(source_agent_id_sha256="wrong" if mismatch else "known"),
        ]
        if mismatch:
            with pytest.raises(ValueError, match="원본"):
                reassign_demo_owners(session, data, "owner@example.invalid")
        else:
            assert reassign_demo_owners(session, data, "owner@example.invalid") == 3
    session.post.assert_not_called()


@pytest.mark.parametrize("events,success", [
    ([{"contentBlockDelta": {"delta": {"text": "Synthetic scope."}}},
      {"messageStop": {"stopReason": "end_turn"}}], True),
    ([{"metadata": {}}], False),
    ([{"messageStop": {"stopReason": "max_iterations_exceeded"}}], False),
    ([{"runtimeClientError": {"message": "Do not expose this payload"}}], False),
])
def test_synthetic_invocation_closes_stream_and_does_not_hide_failure(events, success):
    stream = Mock()
    stream.__iter__ = Mock(return_value=iter(events))
    client = Mock()
    client.invoke_harness.return_value = {"stream": stream}
    if success:
        assert invoke_synthetic_harness(
            client, "demo-arn", model={"bedrockModelConfig": {"modelId": "synthetic-model"}},
        )["response_characters"] == 16
    else:
        with pytest.raises(ValueError) as failure:
            invoke_synthetic_harness(client, "demo-arn", model={"bedrockModelConfig": {"modelId": "synthetic-model"}})
        assert "Do not expose" not in str(failure.value)
        assert next(iter(events[0])) in str(failure.value)
        if "messageStop" in events[0]:
            assert "max_iterations_exceeded" in str(failure.value)
    stream.close.assert_called_once()
    client.invoke_harness.assert_called_once()
    assert client.invoke_harness.call_args.kwargs["model"]["bedrockModelConfig"]["maxTokens"] == 64
    assert client.invoke_harness.call_args.kwargs["maxTokens"] == 256


@pytest.mark.parametrize("conflicting", [False, True])
def test_trace_setup_limits_policy_and_preserves_conflicting_policy(conflicting):
    sts, logs, xray, session = Mock(), Mock(), Mock(), Mock()
    sts.get_caller_identity.return_value = {"Account": ACCOUNT, "Arn": ROLE}
    logs.get_paginator.return_value.paginate.return_value = [{
        "resourcePolicies": (
            [{"policyName": "EasmDemoTransactionSearch", "policyDocument": "{}"}]
            if conflicting else []
        ),
    }]
    xray.get_trace_segment_destination.return_value = {"Destination": "CloudWatchLogs"}
    session.client.side_effect = lambda service, **kw: {"sts": sts, "logs": logs, "xray": xray}[service]
    if conflicting:
        with pytest.raises(ValueError, match="기존"):
            enable_demo_transaction_search(session, "ap-northeast-2", ACCOUNT)
        logs.put_resource_policy.assert_not_called()
        xray.update_trace_segment_destination.assert_not_called()
    else:
        import json

        enable_demo_transaction_search(session, "ap-northeast-2", ACCOUNT)
        statement = json.loads(logs.put_resource_policy.call_args.kwargs["policyDocument"])["Statement"][0]
        assert statement["Action"] == "logs:PutLogEvents"
        assert statement["Condition"]["StringEquals"]["aws:SourceAccount"] == ACCOUNT
        assert all(f":ap-northeast-2:{ACCOUNT}:" in arn for arn in statement["Resource"])
        xray.update_indexing_rule.assert_called_once_with(
            Name="Default", Rule={"Probabilistic": {"DesiredSamplingPercentage": 1}},
        )


def test_aws_request_uses_region_specific_model_without_optional_services():
    session = pytest.importorskip("botocore.session").get_session()
    validate = pytest.importorskip("botocore.validate").validate_parameters
    operation = session.get_service_model("bedrock-agentcore-control").operation_model("CreateHarness")
    for region, model in MODELS.items():
        request = harness_request(region, ROLE, model)
        validate(request, operation.input_shape)
        assert request["memory"] == {"disabled": {}}
        assert request["tools"] == []
        assert request == harness_request(region, ROLE, model)
    assert harness_request("ap-northeast-2", ROLE, MODELS["ap-northeast-2"])["clientToken"] != (
        harness_request("ap-northeast-1", ROLE, MODELS["ap-northeast-1"])["clientToken"]
    )


def test_preflight_then_apply_without_overwriting(monkeypatch):
    boto3 = pytest.importorskip("boto3")
    sts, bedrock, harness = Mock(), Mock(), Mock()
    sts.get_caller_identity.return_value = {"Account": ACCOUNT, "Arn": ROLE}
    harness.list_harnesses.return_value = {"harnesses": []}
    harness.create_harness.return_value = {"harness": {"harnessId": "new-id"}}
    harness.get_harness.return_value = {"harness": {"status": "READY"}}
    session = Mock()
    clients = {"sts": sts, "bedrock": bedrock, "bedrock-agentcore-control": harness}
    session.client.side_effect = lambda name, **kwargs: clients[name]
    monkeypatch.setattr(boto3, "Session", lambda **kwargs: session)
    args = SimpleNamespace(
        account=ACCOUNT, profile="demo", execution_role=ROLE, region="ap-northeast-2", apply=False,
    )
    deploy_aws(args)
    harness.create_harness.assert_not_called()
    args.apply = True
    deploy_aws(args)
    harness.create_harness.assert_called_once()
    harness.get_harness.assert_called_once_with(harnessId="new-id")
    harness.list_harnesses.return_value = {
        "harnesses": [{"harnessName": "EasmSeoulSample", "status": "READY"}],
    }
    with pytest.raises(ValueError, match="덮어쓰지"):
        deploy_aws(args)
    harness.create_harness.assert_called_once()


def test_reject_wrong_identity_and_incomplete_pagination():
    with pytest.raises(ValueError, match="비루트"):
        verify_role({"Account": ACCOUNT, "Arn": f"arn:aws:iam::{ACCOUNT}:root"}, ACCOUNT, ROLE)
    client = Mock()
    client.list_harnesses.return_value = {"harnesses": [], "nextToken": "repeat"}
    with pytest.raises(ValueError, match="반복"):
        matching_harness(client, "EasmSeoulSample")


def test_metadata_enrichment_preserves_model_role_tools_and_existing_tags():
    from copy import deepcopy

    arn = f"arn:aws:bedrock-agentcore:ap-northeast-2:{ACCOUNT}:harness/sample"
    before = {
        "arn": arn, "harnessId": "sample", "harnessName": "EasmSeoulSample", "harnessVersion": "1",
        "status": "READY", "model": {"bedrockModelConfig": {"modelId": "existing"}},
        "executionRoleArn": ROLE, "tools": [], "memory": {"disabled": {}}, "maxTokens": 256,
    }
    after = deepcopy(before)
    after.update(harnessVersion="2", systemPrompt=[{"text": ENRICHED_PROMPT}])
    client = Mock()
    client.meta.region_name = "ap-northeast-2"
    client.get_harness.side_effect = [{"harness": before}, {"harness": after}, {"harness": after}]
    client.list_tags_for_resource.return_value = {"tags": {"project": "easm-connected-demo", "purpose": "keep"}}
    result = enrich_harness(client, "sample", arn)
    assert result["version"] == "2" and result["model_preserved"] and result["permissions_preserved"]
    request = client.update_harness.call_args.kwargs
    assert set(request) == {"harnessId", "systemPrompt", "clientToken"}
    assert client.tag_resource.call_args.kwargs["tags"]["purpose"] == "keep"
    with pytest.raises(ValueError, match="ARN"):
        client.get_harness.side_effect = None
        client.get_harness.return_value = {"harness": before}
        enrich_harness(client, "sample", arn + "-wrong")
    assert client.update_harness.call_count == 1


@pytest.mark.parametrize("denied", [False, True])
def test_classic_prepares_or_preserves_service_denial(monkeypatch, denied):
    boto3 = pytest.importorskip("boto3")
    error = pytest.importorskip("botocore.exceptions").ClientError
    sts, client = Mock(), Mock()
    sts.get_caller_identity.return_value = {"Account": ACCOUNT, "Arn": ROLE}
    client.get_paginator.return_value.paginate.return_value = [{"agentSummaries": []}]
    client.create_agent.return_value = {"agent": {"agentId": "sample"}}
    client.get_agent.side_effect = [
        {"agent": {"agentStatus": "NOT_PREPARED"}},
        {"agent": {"agentStatus": "PREPARED"}},
    ]
    session = Mock()
    session.client.side_effect = lambda service, **kw: sts if service == "sts" else client
    monkeypatch.setattr(boto3, "Session", lambda **kw: session)
    args = SimpleNamespace(
        account=ACCOUNT, profile="demo", execution_role=ROLE, region="ap-northeast-1", apply=True,
    )
    if denied:
        client.create_agent.side_effect = error({
            "Error": {"Code": "AccessDeniedException", "Message": "Maintenance Mode"},
        }, "CreateAgent")
        with pytest.raises(error, match="Maintenance Mode"):
            deploy_classic(args)
        client.prepare_agent.assert_not_called()
    else:
        deploy_classic(args)
        client.prepare_agent.assert_called_once_with(agentId="sample")
    client.create_agent.assert_called_once()
