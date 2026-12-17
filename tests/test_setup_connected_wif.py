from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.setup_connected_wif import (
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
