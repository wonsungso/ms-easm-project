from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.setup_connected_platform import (
    AWS_OBSERVABILITY_DESCRIBE_ACTIONS,
    AWS_OBSERVABILITY_QUERY_ACTIONS,
    AWS_READONLY_ACTIONS,
    DEFAULT_CROSS_ACCOUNT_ROLE_NAME,
    DEFAULT_KEYLESS_ROLE_NAME,
    DEFAULT_SNOWFLAKE_AUTH_POLICY,
    DEFAULT_SNOWFLAKE_ROLE,
    AwsWifConfig,
    SnowflakeWifConfig,
    build_aws_management_cfn,
    build_aws_org_target_cfn,
    build_snowflake_wif_sql,
    load_snowflake_accounts,
    main,
    normalize_tenant_id,
    parse_aws_regions,
)

TENANT = "11111111-2222-3333-4444-555555555555"
SUBJECT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def test_aws_single_account_wif_is_strictly_readonly_and_keyless() -> None:
    cfg = AwsWifConfig(tenant_id=TENANT, subject_id=SUBJECT, scope="single")
    assert "EASM" in DEFAULT_KEYLESS_ROLE_NAME and "EASM" in DEFAULT_CROSS_ACCOUNT_ROLE_NAME
    tpl = build_aws_management_cfn(cfg)
    role = tpl["Resources"]["Agent365KeylessRole"]["Properties"]
    cond = role["AssumeRolePolicyDocument"]["Statement"][0]["Condition"]["StringEquals"]
    assert cond[f"sts.windows.net/{TENANT}/:aud"] == cfg.audience
    assert cond[f"sts.windows.net/{TENANT}/:oaud"] == cfg.audience
    assert cond[f"sts.windows.net/{TENANT}/:sub"] == SUBJECT
    stmts = role["Policies"][0]["PolicyDocument"]["Statement"]
    assert tuple(stmts[0]["Action"]) == AWS_READONLY_ACTIONS
    assert tuple(stmts[1]["Action"]) == AWS_OBSERVABILITY_DESCRIBE_ACTIONS
    assert tuple(stmts[2]["Action"]) == AWS_OBSERVABILITY_QUERY_ACTIONS
    all_actions = [a for s in stmts for a in s["Action"]]
    assert not any("Delete" in a or "Invoke" in a for a in all_actions)

    no_obs = build_aws_management_cfn(AwsWifConfig(tenant_id=TENANT, subject_id=SUBJECT, scope="single", include_observability=False))
    assert len(no_obs["Resources"]["Agent365KeylessRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]) == 1


def test_aws_organization_wif_generates_management_and_org_guarded_target_templates() -> None:
    cfg = AwsWifConfig(
        tenant_id=TENANT,
        subject_id=SUBJECT,
        scope="organization",
        organization_id="o-abc1234567",
        management_account_id="123456789012",
    )
    mgmt = build_aws_management_cfn(cfg)
    stmts = mgmt["Resources"]["Agent365KeylessRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    assert stmts[0]["Action"] == ["organizations:ListAccounts"]
    assert stmts[1]["Action"] == ["sts:AssumeRole"]
    assert mgmt["Resources"]["Agent365KeylessRole"]["Properties"]["Policies"][0]["PolicyName"].startswith("EASM-")

    target = build_aws_org_target_cfn(cfg)
    trust = target["Resources"]["CrossAccountSyncRole"]["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]
    assert trust["Condition"]["StringEquals"] == {"aws:PrincipalOrgID": {"Ref": "OrganizationId"}}
    assert target["Parameters"]["OrganizationId"]["Default"] == "o-abc1234567"
    assert target["Parameters"]["SynchronizationRoleArn"]["Default"] == f"arn:aws:iam::123456789012:role/{DEFAULT_KEYLESS_ROLE_NAME}"
    target_stmts = target["Resources"]["CrossAccountSyncRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    assert len(target_stmts) == 3
    assert "logs:StartQuery" in target_stmts[2]["Action"]


def test_snowflake_multi_account_wif_supports_entire_account_and_rejects_overlap(tmp_path: Path) -> None:
    wif = SnowflakeWifConfig(tenant_id=TENANT, subject_id=SUBJECT)
    assert "EASM" in DEFAULT_SNOWFLAKE_ROLE and "EASM" in DEFAULT_SNOWFLAKE_AUTH_POLICY
    cfg_path = tmp_path / "accounts.json"
    cfg_path.write_text(
        json.dumps({
            "accounts": [
                {"account": "org-prod", "warehouse": "COMPUTE_WH"},
                {
                    "account": "org-analytics",
                    "warehouse": "BI_WH",
                    "database": "AI_DB",
                    "schema": "AGENTS",
                    "enable_auth_policy": True,
                },
            ]
        }),
        encoding="utf-8",
    )
    specs = load_snowflake_accounts(cfg_path)
    assert len(specs) == 2

    entire_sql = build_snowflake_wif_sql(wif, specs[0])
    assert "TYPE = OIDC" in entire_sql
    assert f"ISSUER = 'https://sts.windows.net/{TENANT}/'" in entire_sql
    assert f"SUBJECT = '{SUBJECT}'" in entire_sql
    assert f"CREATE ROLE IF NOT EXISTS {DEFAULT_SNOWFLAKE_ROLE}" in entire_sql
    assert "RESULT_SCAN(LAST_QUERY_ID())" in entire_sql
    assert "SNOWFLAKE_SAMPLE_DATA" in entire_sql
    assert "GRANT USAGE, MONITOR ON ALL AGENTS IN DATABASE" in entire_sql

    schema_sql = build_snowflake_wif_sql(wif, specs[1])
    assert f"GRANT USAGE, MONITOR ON ALL AGENTS IN SCHEMA AI_DB.AGENTS TO ROLE {DEFAULT_SNOWFLAKE_ROLE}" in schema_sql
    assert f"CREATE AUTHENTICATION POLICY IF NOT EXISTS AI_DB.AGENTS.{DEFAULT_SNOWFLAKE_AUTH_POLICY}" in schema_sql

    # Overlapping entire-account + schema on same account must fail
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(
        json.dumps({
            "accounts": [
                {"account": "org-prod", "warehouse": "COMPUTE_WH"},
                {"account": "org-prod", "warehouse": "COMPUTE_WH", "database": "DB1", "schema": "SC1"},
            ]
        }),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="overlaps"):
        load_snowflake_accounts(bad_path)


def test_cli_generates_aws_org_and_multi_snowflake_artifacts(tmp_path: Path) -> None:
    assert normalize_tenant_id(f"https://sts.windows.net/{TENANT}/") == TENANT
    assert normalize_tenant_id(TENANT) == TENANT
    assert parse_aws_regions("ap-northeast-2, ap-northeast-1, ap-northeast-2") == ["ap-northeast-2", "ap-northeast-1"]
    with pytest.raises(ValueError, match="Invalid AWS region"):
        parse_aws_regions("ap-northeast-2,not_a_region")

    aws_out = tmp_path / "aws"
    assert (
        main([
            "aws",
            "--tenant-id",
            f"https://sts.windows.net/{TENANT}/",
            "--subject-id",
            SUBJECT,
            "--scope",
            "organization",
            "--region",
            "ap-northeast-2,ap-northeast-1",
            "--out-dir",
            str(aws_out),
        ])
        == 0
    )
    assert (aws_out / "easm-agent365-aws-organization-wif.json").is_file()
    assert (aws_out / "easm-agent365-aws-org-target.json").is_file()
    summary = json.loads((aws_out / "easm-aws-wif-summary.json").read_text(encoding="utf-8"))
    assert summary["deploy_region"] == "ap-northeast-2"
    assert summary["agent365_regions"] == ["ap-northeast-2", "ap-northeast-1"]

    sf_out = tmp_path / "sf"
    assert main([
        "snowflake", "--tenant-id", TENANT, "--subject-id", SUBJECT,
        "--account", "org-acct1", "--account", "org-acct2", "--warehouse", "COMPUTE_WH",
        "--out-dir", str(sf_out),
    ]) == 0
    assert (sf_out / "easm-agent365-snowflake-org-acct1-entire_account.sql").is_file()
    assert (sf_out / "easm-agent365-snowflake-org-acct2-entire_account.sql").is_file()
    manifest = json.loads((sf_out / "easm-snowflake-wif-manifest.json").read_text(encoding="utf-8"))
    assert [a["account"] for a in manifest["accounts"]] == ["org-acct1", "org-acct2"]
    assert all(a["connection_name"].startswith("EASM-Snowflake-") for a in manifest["accounts"])


def test_cleanup_aws_wif_plans_without_mutations_and_deletes_in_dependency_order() -> None:
    from scripts.setup_connected_platform import (
        DEFAULT_KEYLESS_STACK_NAME,
        DEFAULT_ORG_TARGET_MGMT_STACK_NAME,
        DEFAULT_ORG_TARGET_STACKSET_NAME,
        DEFAULT_STORED_CRED_STACK_NAME,
        build_aws_stored_cred_user_cfn,
        cleanup_aws_wif,
    )

    user_tpl = build_aws_stored_cred_user_cfn()
    user_stmts = user_tpl["Resources"]["OrgSyncUser"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    assert user_stmts[0]["Action"] == ["organizations:ListAccounts"]
    assert user_stmts[1]["Action"] == ["sts:AssumeRole"]

    calls: list[list[str]] = []
    state = {"instances": 2, "stackset": True, "mgmt": True, "keyless": True, "stored_stack": True, "user_keys": ["AKIATEST123"]}

    def fake_runner(args: list[str], *, profile: str | None = None, region: str | None = None) -> str:
        calls.append(args)
        if args[:2] == ["sts", "get-caller-identity"]:
            return json.dumps({"Account": "123456789012"})
        if args[:2] == ["cloudformation", "describe-stack-set"]:
            if not state["stackset"]:
                raise RuntimeError("StackSetNotFoundException: does not exist")
            return json.dumps({"StackSet": {"Status": "ACTIVE", "PermissionModel": "SERVICE_MANAGED"}})
        if args[:2] == ["cloudformation", "list-stack-instances"]:
            if state["instances"] == 0:
                return json.dumps({"Summaries": []})
            return json.dumps({
                "Summaries": [
                    {"Account": "222222222222", "Region": "ap-northeast-2", "OrganizationalUnitId": "r-abcd"},
                    {"Account": "333333333333", "Region": "ap-northeast-2", "OrganizationalUnitId": "r-abcd"},
                ]
            })
        if args[:2] == ["cloudformation", "describe-stacks"]:
            name = args[args.index("--stack-name") + 1]
            if name == DEFAULT_ORG_TARGET_MGMT_STACK_NAME and state["mgmt"]:
                return json.dumps({"Stacks": [{"StackStatus": "CREATE_COMPLETE", "Parameters": []}]})
            if name == DEFAULT_KEYLESS_STACK_NAME and state["keyless"]:
                return json.dumps({
                    "Stacks": [{
                        "StackStatus": "CREATE_COMPLETE",
                        "Parameters": [{"ParameterKey": "CreateIdentityProvider", "ParameterValue": "Yes"}],
                    }]
                })
            if name == DEFAULT_STORED_CRED_STACK_NAME and state["stored_stack"]:
                return json.dumps({"Stacks": [{"StackStatus": "CREATE_COMPLETE", "Parameters": []}]})
            raise RuntimeError(f"Stack with id {name} does not exist")
        if args[:2] == ["iam", "get-user"]:
            if not state["stored_stack"]:
                raise RuntimeError("NoSuchEntity: user does not exist")
            return json.dumps({"User": {"UserName": "EASM-Agent365-OrgSync-User"}})
        if args[:2] == ["iam", "list-access-keys"]:
            return json.dumps({"AccessKeyMetadata": [{"AccessKeyId": k} for k in state["user_keys"]]})
        if args[:2] == ["iam", "list-user-policies"]:
            return json.dumps({"PolicyNames": ["EASM-Agent365-OrgListAndAssume"]})
        if args[:2] == ["iam", "delete-access-key"]:
            state["user_keys"] = []
            return ""
        if args[:2] == ["cloudformation", "delete-stack-instances"]:
            state["instances"] = 0
            return json.dumps({"OperationId": "op-123"})
        if args[:2] == ["cloudformation", "describe-stack-set-operation"]:
            return json.dumps({"StackSetOperation": {"Status": "SUCCEEDED"}})
        if args[:2] == ["cloudformation", "delete-stack-set"]:
            state["stackset"] = False
            return ""
        if args[:2] == ["cloudformation", "delete-stack"]:
            name = args[args.index("--stack-name") + 1]
            if name == DEFAULT_ORG_TARGET_MGMT_STACK_NAME:
                state["mgmt"] = False
            elif name == DEFAULT_KEYLESS_STACK_NAME:
                state["keyless"] = False
            elif name == DEFAULT_STORED_CRED_STACK_NAME:
                state["stored_stack"] = False
            return ""
        if args[:2] == ["cloudformation", "wait"]:
            return ""
        raise AssertionError(args)

    plan = cleanup_aws_wif(apply=False, region="ap-northeast-2", runner=fake_runner, sleep_fn=lambda _: None)
    assert plan["status"] == "planned" and plan["resources_found"] == 5
    assert plan["stackset"]["instances"] == 2 and plan["keyless_stack"]["oidc_provider_managed_by_stack"] is True
    assert plan["stored_cred_user"]["access_keys"] == 1
    assert not any("delete" in c[1] for c in calls if len(c) > 1)

    calls.clear()
    applied = cleanup_aws_wif(apply=True, region="ap-northeast-2", runner=fake_runner, sleep_fn=lambda _: None)
    assert applied["status"] == "deleted"
    assert applied["stackset"]["status"] == "deleted"
    assert applied["mgmt_target_stack"]["status"] == "deleted"
    assert applied["keyless_stack"]["status"] == "deleted"
    assert applied["stored_cred_stack"]["status"] == "deleted"
    assert applied["stored_cred_user"]["status"] == "deleted_with_stack"
    delete_sequence = [
        (c[1], c[c.index("--stack-name") + 1] if "--stack-name" in c else (
            c[c.index("--user-name") + 1] if "--user-name" in c else DEFAULT_ORG_TARGET_STACKSET_NAME
        ))
        for c in calls if len(c) > 1 and c[1].startswith("delete-")
    ]
    assert delete_sequence == [
        ("delete-stack-instances", DEFAULT_ORG_TARGET_STACKSET_NAME),
        ("delete-stack-set", DEFAULT_ORG_TARGET_STACKSET_NAME),
        ("delete-access-key", "EASM-Agent365-OrgSync-User"),
        ("delete-stack", DEFAULT_ORG_TARGET_MGMT_STACK_NAME),
        ("delete-stack", DEFAULT_KEYLESS_STACK_NAME),
        ("delete-stack", DEFAULT_STORED_CRED_STACK_NAME),
    ]

    # Non-EASM stack names are strictly rejected before any AWS call
    with pytest.raises(ValueError, match="EASM-"):
        cleanup_aws_wif(apply=True, stack_name="prod-core-vpc", runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError()))


def test_snowflake_cleanup_sql_and_manifest_generation(tmp_path: Path) -> None:
    from scripts.setup_connected_platform import (
        build_snowflake_cleanup_sql,
        prepare_snowflake_cleanup,
    )

    sql = build_snowflake_cleanup_sql(account="org-prod", policy_database="AI_DB", policy_schema="AGENTS")
    assert "USE ROLE ACCOUNTADMIN;" in sql
    assert "DROP AUTHENTICATION POLICY IF EXISTS AI_DB.AGENTS.EASM_AGENT365_KEYLESS_POLICY;" in sql
    assert "DROP USER IF EXISTS AGENT365_SERVICE;" in sql
    assert "DROP ROLE IF EXISTS EASM_AGENT365_ROLE;" in sql

    with pytest.raises(ValueError, match="EASM_"):
        build_snowflake_cleanup_sql(role_name="ACCOUNTADMIN")
    with pytest.raises(ValueError, match="AGENT365_SERVICE"):
        build_snowflake_cleanup_sql(user_name="ADMIN_USER")

    manifest = tmp_path / "easm-snowflake-wif-manifest.json"
    manifest.write_text(json.dumps({
        "accounts": [
            {"account": "org-a1", "role_name": "EASM_AGENT365_ROLE", "service_user": "AGENT365_SERVICE"},
            {"account": "org-a2", "role_name": "EASM_AGENT365_ROLE", "service_user": "AGENT365_SERVICE"},
        ]
    }), encoding="utf-8")
    out_dir = tmp_path / "out"
    planned = prepare_snowflake_cleanup(out_dir, apply=False, manifest_path=manifest)
    assert planned["status"] == "sql_planned" and len(planned["sql_files"]) == 2
    assert not out_dir.exists()

    applied = prepare_snowflake_cleanup(out_dir, apply=True, manifest_path=manifest)
    assert applied["status"] == "sql_generated"
    assert all(Path(p).is_file() for p in applied["sql_files"])
