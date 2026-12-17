"""Secretless (Workload Identity Federation) setup generator and applier for Agent 365 connected platforms.

Supports:
- Amazon Bedrock (Single AWS account or Entire AWS Organization via CloudFormation + StackSets)
- Snowflake Cortex (Single or Multi-Account, Entire Account or Database.Schema scope)

Admin-only script under scripts/. Never imported by the read-only collector.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Official Microsoft Agent 365 first-party OIDC application IDs (from M365 Admin Center WIF setup)
DEFAULT_AWS_AUDIENCE = "140b9ba7-c833-4e86-b65a-21d78633b3e3"
DEFAULT_SNOWFLAKE_AUDIENCE = "b0a5ce9a-f394-4e82-b6ff-76feafae67f5"
DEFAULT_KEYLESS_ROLE_NAME = "EASM-Agent365-KeylessSync-Role"
DEFAULT_CROSS_ACCOUNT_ROLE_NAME = "EASM-Agent365-OrgSync-Role"
DEFAULT_STORED_CRED_USER_NAME = "EASM-Agent365-OrgSync-User"
DEFAULT_KEYLESS_STACK_NAME = "EASM-Agent365-Bedrock-Keyless"
DEFAULT_STORED_CRED_STACK_NAME = "EASM-Agent365-Bedrock-StoredCred"
DEFAULT_ORG_TARGET_MGMT_STACK_NAME = "EASM-Agent365-Bedrock-OrgTarget-Mgmt"
DEFAULT_ORG_TARGET_STACKSET_NAME = "EASM-Agent365-Bedrock-OrgTarget"
DEFAULT_SNOWFLAKE_ROLE = "EASM_AGENT365_ROLE"
# Agent 365 WIF connector signs in as AGENT365_SERVICE; customize role/policy/comment with EASM prefix.
DEFAULT_SNOWFLAKE_USER = "AGENT365_SERVICE"
DEFAULT_SNOWFLAKE_AUTH_POLICY = "EASM_AGENT365_KEYLESS_POLICY"

_SAFE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")
_SAFE_ROLE = re.compile(r"^[A-Za-z0-9+=,.@_-]{1,64}$")
_SAFE_ORG_ID = re.compile(r"^o-[a-z0-9]{10,32}$")
_SAFE_ACCOUNT_ID = re.compile(r"^[0-9]{12}$")
_SAFE_EASM_STACK = re.compile(r"^EASM-[A-Za-z0-9-]{1,120}$")

AWS_READONLY_ACTIONS: tuple[str, ...] = (
    # Region discovery
    "ec2:DescribeRegions",
    # Bedrock Agents Classic (read-only)
    "bedrock:ListAgents",
    "bedrock:GetAgent",
    "bedrock:ListAgentAliases",
    "bedrock:GetAgentAlias",
    "bedrock:ListAgentVersions",
    "bedrock:GetAgentVersion",
    "bedrock:ListAgentActionGroups",
    "bedrock:GetAgentActionGroup",
    "bedrock:ListAgentCollaborators",
    "bedrock:ListAgentKnowledgeBases",
    "bedrock:ListDataSources",
    "bedrock:GetDataSource",
    # Bedrock AgentCore (read-only)
    "bedrock-agentcore:ListHarnesses",
    "bedrock-agentcore:GetHarness",
    "bedrock-agentcore:ListAgentRuntimes",
    "bedrock-agentcore:GetAgentRuntime",
    "bedrock-agentcore:ListGateways",
    "bedrock-agentcore:GetGateway",
    "bedrock-agentcore:ListGatewayTargets",
    "bedrock-agentcore:GetGatewayTarget",
    "bedrock-agentcore:GetMemory",
)

AWS_OBSERVABILITY_DESCRIBE_ACTIONS: tuple[str, ...] = (
    "logs:DescribeLogGroups",
    "xray:GetTraceSegmentDestination",
)

AWS_OBSERVABILITY_QUERY_ACTIONS: tuple[str, ...] = (
    "logs:StartQuery",
    "logs:GetQueryResults",
)


def _aws_bedrock_statements(include_observability: bool) -> list[dict[str, Any]]:
    statements: list[dict[str, Any]] = [
        {
            "Sid": "EASMAgent365BedrockReadOnly",
            "Effect": "Allow",
            "Action": list(AWS_READONLY_ACTIONS),
            "Resource": "*",
        }
    ]
    if include_observability:
        statements.extend([
            {
                "Sid": "EASMAgent365ObservabilityDescribeLogs",
                "Effect": "Allow",
                "Action": list(AWS_OBSERVABILITY_DESCRIBE_ACTIONS),
                "Resource": "*",
            },
            {
                "Sid": "EASMAgent365ObservabilityQuerySpans",
                "Effect": "Allow",
                "Action": list(AWS_OBSERVABILITY_QUERY_ACTIONS),
                "Resource": [
                    {"Fn::Sub": "arn:${AWS::Partition}:logs:*:${AWS::AccountId}:log-group:aws/spans"},
                    {"Fn::Sub": "arn:${AWS::Partition}:logs:*:${AWS::AccountId}:log-group:aws/spans:*"},
                    {"Fn::Sub": "arn:${AWS::Partition}:logs:*:${AWS::AccountId}:log-group:/aws/bedrock-agentcore/runtimes/*"},
                ],
            },
        ])
    return statements


def normalize_tenant_id(raw: str) -> str:
    """Accept either a bare Entra tenant GUID or a full sts.windows.net issuer URL."""
    text = raw.strip()
    m = re.fullmatch(r"(?:https?://)?sts\.windows\.net/([^/]+)/?", text, flags=re.IGNORECASE)
    if m:
        text = m.group(1)
    return str(uuid.UUID(text))


@dataclass(frozen=True)
class AwsWifConfig:
    tenant_id: str
    subject_id: str
    scope: str = "organization"  # "single" | "organization"
    audience: str = DEFAULT_AWS_AUDIENCE
    keyless_role_name: str = DEFAULT_KEYLESS_ROLE_NAME
    cross_account_role_name: str = DEFAULT_CROSS_ACCOUNT_ROLE_NAME
    organization_id: str | None = None
    management_account_id: str | None = None
    include_observability: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", normalize_tenant_id(self.tenant_id))

    def validate(self) -> None:
        uuid.UUID(self.tenant_id)
        uuid.UUID(self.subject_id)
        uuid.UUID(self.audience)
        if self.scope not in ("single", "organization"):
            raise ValueError("scope must be 'single' or 'organization'.")
        if not _SAFE_ROLE.fullmatch(self.keyless_role_name):
            raise ValueError(f"Invalid IAM role name: {self.keyless_role_name}")
        if not _SAFE_ROLE.fullmatch(self.cross_account_role_name):
            raise ValueError(f"Invalid cross-account role name: {self.cross_account_role_name}")
        if self.organization_id and not _SAFE_ORG_ID.fullmatch(self.organization_id):
            raise ValueError(f"Invalid AWS Organization ID (expected o-xxxxxxxxxx): {self.organization_id}")
        if self.management_account_id and not _SAFE_ACCOUNT_ID.fullmatch(self.management_account_id):
            raise ValueError(f"Invalid 12-digit AWS account ID: {self.management_account_id}")

    @property
    def issuer_url(self) -> str:
        return f"https://sts.windows.net/{self.tenant_id}/"

    @property
    def issuer_host_path(self) -> str:
        return f"sts.windows.net/{self.tenant_id}/"


@dataclass(frozen=True)
class SnowflakeAccountSpec:
    account: str
    warehouse: str
    database: str | None = None
    schema: str | None = None
    role_name: str = DEFAULT_SNOWFLAKE_ROLE
    user_name: str = DEFAULT_SNOWFLAKE_USER
    enable_auth_policy: bool = False
    policy_database: str | None = None
    policy_schema: str | None = None
    label: str | None = None

    def validate(self) -> None:
        if not self.account or not re.fullmatch(r"[A-Za-z0-9._-]+", self.account):
            raise ValueError(f"Invalid Snowflake account identifier: {self.account}")
        for field_name, val in (
            ("warehouse", self.warehouse),
            ("role_name", self.role_name),
            ("user_name", self.user_name),
        ):
            if not _SAFE_IDENT.fullmatch(val):
                raise ValueError(f"Invalid Snowflake {field_name}: {val}")
        if bool(self.database) != bool(self.schema):
            raise ValueError("Provide both database and schema, or omit both for entire-account scope.")
        if self.database and not _SAFE_IDENT.fullmatch(self.database):
            raise ValueError(f"Invalid Snowflake database: {self.database}")
        if self.schema and not _SAFE_IDENT.fullmatch(self.schema):
            raise ValueError(f"Invalid Snowflake schema: {self.schema}")
        if self.enable_auth_policy:
            pdb = self.policy_database or self.database
            psc = self.policy_schema or self.schema
            if not (pdb and psc):
                raise ValueError("enable_auth_policy requires policy_database and policy_schema (or database/schema).")
            if not (_SAFE_IDENT.fullmatch(pdb) and _SAFE_IDENT.fullmatch(psc)):
                raise ValueError("Invalid policy_database or policy_schema identifier.")


@dataclass(frozen=True)
class SnowflakeWifConfig:
    tenant_id: str
    subject_id: str
    audience: str = DEFAULT_SNOWFLAKE_AUDIENCE

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", normalize_tenant_id(self.tenant_id))

    def validate(self) -> None:
        uuid.UUID(self.tenant_id)
        uuid.UUID(self.subject_id)
        uuid.UUID(self.audience)

    @property
    def issuer_url(self) -> str:
        return f"https://sts.windows.net/{self.tenant_id}/"


def build_aws_management_cfn(cfg: AwsWifConfig) -> dict[str, Any]:
    """Generate CloudFormation JSON template for the EASM AWS Keyless (WIF) entry role.

    - Single account: read-only Bedrock Classic + AgentCore (+ optional Observability) permissions.
    - Entire organization: organizations:ListAccounts + sts:AssumeRole on member sync role.
    """
    cfg.validate()
    if cfg.scope == "single":
        policy_statements = _aws_bedrock_statements(cfg.include_observability)
    else:
        policy_statements = [
            {
                "Sid": "EASMListOrgAccounts",
                "Effect": "Allow",
                "Action": ["organizations:ListAccounts"],
                "Resource": "*",
            },
            {
                "Sid": "EASMAssumeCrossAccountSyncRole",
                "Effect": "Allow",
                "Action": ["sts:AssumeRole"],
                "Resource": {
                    "Fn::Sub": "arn:${AWS::Partition}:iam::*:role/${CrossAccountRoleName}"
                },
            },
        ]

    params: dict[str, Any] = {
        "CreateIdentityProvider": {
            "Type": "String",
            "Default": "Yes",
            "AllowedValues": ["Yes", "No"],
            "Description": "Set to No if an IAM OIDC provider for this Entra tenant URL already exists.",
        },
        "KeylessRoleName": {
            "Type": "String",
            "Default": cfg.keyless_role_name,
            "Description": "IAM role name entered in Agent 365 'AWS assumed role name'.",
        },
    }
    if cfg.scope == "organization":
        params["CrossAccountRoleName"] = {
            "Type": "String",
            "Default": cfg.cross_account_role_name,
            "Description": "Target IAM role name deployed in every organization account.",
        }

    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            f"EASM Microsoft Agent 365 Secretless (WIF) entry role ({cfg.scope}, read-only). "
            "No IAM users or long-term access keys are created."
        ),
        "Parameters": params,
        "Conditions": {
            "ShouldCreateProvider": {"Fn::Equals": [{"Ref": "CreateIdentityProvider"}, "Yes"]}
        },
        "Resources": {
            "EntraOidcProvider": {
                "Type": "AWS::IAM::OIDCProvider",
                "Condition": "ShouldCreateProvider",
                "Properties": {
                    "Url": cfg.issuer_url,
                    "ClientIdList": [cfg.audience],
                },
            },
            "Agent365KeylessRole": {
                "Type": "AWS::IAM::Role",
                "Properties": {
                    "RoleName": {"Ref": "KeylessRoleName"},
                    "Description": "EASM Secretless OIDC role trusted exclusively by Microsoft Agent 365.",
                    "AssumeRolePolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {
                                    "Federated": {
                                        "Fn::If": [
                                            "ShouldCreateProvider",
                                            {"Ref": "EntraOidcProvider"},
                                            {
                                                "Fn::Sub": (
                                                    f"arn:${{AWS::Partition}}:iam::${{AWS::AccountId}}:"
                                                    f"oidc-provider/{cfg.issuer_host_path}"
                                                )
                                            },
                                        ]
                                    }
                                },
                                "Action": "sts:AssumeRoleWithWebIdentity",
                                "Condition": {
                                    "StringEquals": {
                                        f"{cfg.issuer_host_path}:aud": cfg.audience,
                                        f"{cfg.issuer_host_path}:oaud": cfg.audience,
                                        f"{cfg.issuer_host_path}:sub": cfg.subject_id,
                                    }
                                },
                            }
                        ],
                    },
                    "Policies": [
                        {
                            "PolicyName": f"EASM-Agent365-{cfg.scope}-ReadOnly",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": policy_statements,
                            },
                        }
                    ],
                },
            },
        },
        "Outputs": {
            "AwsManagementAccountId": {"Value": {"Ref": "AWS::AccountId"}},
            "KeylessRoleName": {"Value": {"Ref": "Agent365KeylessRole"}},
            "KeylessRoleArn": {"Value": {"Fn::GetAtt": ["Agent365KeylessRole", "Arn"]}},
        },
    }


def build_aws_org_target_cfn(cfg: AwsWifConfig) -> dict[str, Any]:
    """Generate CloudFormation template for AWS Organization member + management accounts (StackSets Target)."""
    cfg.validate()
    default_mgmt_arn = (
        f"arn:aws:iam::{cfg.management_account_id}:role/{cfg.keyless_role_name}"
        if cfg.management_account_id
        else ""
    )
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "EASM Microsoft Agent 365 Organization target synchronization role (read-only + observability). "
            "Deploy to all member accounts via CloudFormation StackSets AND separately in the management account."
        ),
        "Parameters": {
            "CrossAccountRoleName": {
                "Type": "String",
                "Default": cfg.cross_account_role_name,
                "Description": "Must match 'Cross-account role name' in Agent 365.",
            },
            "OrganizationId": {
                "Type": "String",
                "Default": cfg.organization_id or "",
                "AllowedPattern": "^o-[a-z0-9]{10,32}$",
                "Description": "AWS Organizations ID (e.g. o-xxxxxxxxxx) for aws:PrincipalOrgID guard.",
            },
            "SynchronizationRoleArn": {
                "Type": "String",
                "Default": default_mgmt_arn,
                "Description": f"ARN of {cfg.keyless_role_name} in the AWS management account.",
            },
        },
        "Resources": {
            "CrossAccountSyncRole": {
                "Type": "AWS::IAM::Role",
                "Properties": {
                    "RoleName": {"Ref": "CrossAccountRoleName"},
                    "Description": "EASM Read-only Amazon Bedrock/AgentCore sync role assumed by Agent 365 management role.",
                    "AssumeRolePolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {"AWS": {"Ref": "SynchronizationRoleArn"}},
                                "Action": "sts:AssumeRole",
                                "Condition": {
                                    "StringEquals": {"aws:PrincipalOrgID": {"Ref": "OrganizationId"}}
                                },
                            }
                        ],
                    },
                    "Policies": [
                        {
                            "PolicyName": "EASM-Agent365-BedrockOrg-ReadOnly",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": _aws_bedrock_statements(cfg.include_observability),
                            },
                        }
                    ],
                },
            }
        },
        "Outputs": {
            "CrossAccountRoleArn": {"Value": {"Fn::GetAtt": ["CrossAccountSyncRole", "Arn"]}},
        },
    }


def build_aws_stored_cred_user_cfn(
    *,
    user_name: str = DEFAULT_STORED_CRED_USER_NAME,
    cross_account_role_name: str = DEFAULT_CROSS_ACCOUNT_ROLE_NAME,
) -> dict[str, Any]:
    """Generate minimal read-only IAM user CFN template for AWS Organization Stored Credential sync."""
    if not _SAFE_ROLE.fullmatch(user_name) or not user_name.startswith("EASM-"):
        raise ValueError(f"EASM 전용 IAM 사용자 이름(EASM-* 형식)만 허용됩니다: {user_name!r}")
    if not _SAFE_ROLE.fullmatch(cross_account_role_name):
        raise ValueError(f"Invalid cross-account role name: {cross_account_role_name}")
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "EASM Microsoft Agent 365 AWS Organization Stored Credential read-only entry IAM user "
            "(ListAccounts + AssumeRole only; required for Bedrock Activity/Observability collection)."
        ),
        "Parameters": {
            "SyncUserName": {"Type": "String", "Default": user_name},
            "CrossAccountRoleName": {"Type": "String", "Default": cross_account_role_name},
        },
        "Resources": {
            "OrgSyncUser": {
                "Type": "AWS::IAM::User",
                "Properties": {
                    "UserName": {"Ref": "SyncUserName"},
                    "Policies": [
                        {
                            "PolicyName": "EASM-Agent365-OrgListAndAssume",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": [
                                    {
                                        "Sid": "EASMListOrgAccounts",
                                        "Effect": "Allow",
                                        "Action": ["organizations:ListAccounts"],
                                        "Resource": "*",
                                    },
                                    {
                                        "Sid": "EASMAssumeOrgSyncRole",
                                        "Effect": "Allow",
                                        "Action": ["sts:AssumeRole"],
                                        "Resource": {
                                            "Fn::Sub": "arn:${AWS::Partition}:iam::*:role/${CrossAccountRoleName}"
                                        },
                                    },
                                ],
                            },
                        }
                    ],
                },
            }
        },
        "Outputs": {
            "SyncUserArn": {"Value": {"Fn::GetAtt": ["OrgSyncUser", "Arn"]}},
        },
    }


def build_snowflake_wif_sql(wif: SnowflakeWifConfig, spec: SnowflakeAccountSpec) -> str:
    """Generate idempotent Snowflake SQL for Secretless (OIDC Workload Identity Federation) setup."""
    wif.validate()
    spec.validate()
    scope_desc = (
        f"{spec.database}.{spec.schema}" if spec.database and spec.schema else "ENTIRE ACCOUNT (all standard DBs)"
    )
    lines = [
        f"-- EASM - Microsoft Agent 365 Secretless (WIF / OIDC) setup for Snowflake account: {spec.account}",
        f"-- Scope: {scope_desc} | Warehouse: {spec.warehouse} | Role: {spec.role_name}",
        "-- Run in a Snowsight SQL worksheet as ACCOUNTADMIN (entire account) or USERADMIN/SECURITYADMIN (single schema).",
        "-- Note: Agent 365 WIF connector signs in as AGENT365_SERVICE; EASM naming is applied to role, policy, and comments.",
        "",
        "USE ROLE USERADMIN;",
        "",
        f"CREATE ROLE IF NOT EXISTS {spec.role_name}",
        "  COMMENT = 'EASM - Microsoft Agent 365 read-only role for Cortex Agents and AI Observability.';",
        "",
        f"CREATE USER IF NOT EXISTS {spec.user_name}",
        "  TYPE = SERVICE",
        f"  DEFAULT_ROLE = {spec.role_name}",
        f"  DEFAULT_WAREHOUSE = {spec.warehouse}",
        "  DEFAULT_SECONDARY_ROLES = ()",
        "  WORKLOAD_IDENTITY = (",
        "    TYPE = OIDC",
        f"    ISSUER = '{wif.issuer_url}'",
        f"    SUBJECT = '{wif.subject_id}'",
        f"    OIDC_AUDIENCE_LIST = ('{wif.audience}')",
        "  )",
        "  COMMENT = 'EASM - Microsoft Agent 365 Secretless OIDC service user (read-only).';",
        "",
        f"GRANT ROLE {spec.role_name} TO USER {spec.user_name};",
        f"ALTER USER {spec.user_name} SET DEFAULT_ROLE = {spec.role_name};",
        "",
        "USE ROLE ACCOUNTADMIN;",
        "",
        "-- Required for Agent 365 registry sync and AI Observability (SNOWFLAKE.LOCAL.GET_AI_OBSERVABILITY_EVENTS):",
        f"GRANT USAGE ON WAREHOUSE {spec.warehouse} TO ROLE {spec.role_name};",
        f"ALTER USER {spec.user_name} SET DEFAULT_WAREHOUSE = {spec.warehouse};",
        "-- If SNOWFLAKE.CORTEX_USER was revoked from PUBLIC, uncomment:",
        f"-- GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE {spec.role_name};",
        "",
    ]

    if spec.database and spec.schema:
        db, sc = spec.database, spec.schema
        lines.extend([
            f"GRANT USAGE ON DATABASE {db} TO ROLE {spec.role_name};",
            f"GRANT USAGE ON SCHEMA {db}.{sc} TO ROLE {spec.role_name};",
            f"GRANT USAGE, MONITOR ON ALL AGENTS IN SCHEMA {db}.{sc} TO ROLE {spec.role_name};",
            f"GRANT USAGE, MONITOR ON FUTURE AGENTS IN SCHEMA {db}.{sc} TO ROLE {spec.role_name};",
            f"GRANT USAGE ON ALL MCP SERVERS IN SCHEMA {db}.{sc} TO ROLE {spec.role_name};",
            f"GRANT USAGE ON FUTURE MCP SERVERS IN SCHEMA {db}.{sc} TO ROLE {spec.role_name};",
        ])
    else:
        lines.extend([
            "-- Grant read-only Cortex Agent (USAGE + MONITOR for Observability) and MCP Server privileges across all standard DBs:",
            "EXECUTE IMMEDIATE $$",
            "DECLARE",
            "  database_list RESULTSET;",
            "  database_name VARCHAR;",
            "  granted INTEGER DEFAULT 0;",
            "  failed VARCHAR DEFAULT '';",
            "BEGIN",
            "  SHOW DATABASES;",
            "  database_list := (",
            "    SELECT \"name\" AS db_name",
            "    FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))",
            "    WHERE \"kind\" = 'STANDARD' AND \"name\" NOT IN ('SNOWFLAKE', 'SNOWFLAKE_SAMPLE_DATA')",
            "  );",
            "  FOR db IN database_list DO",
            "    database_name := '\"' || REPLACE(db.db_name, '\"', '\"\"') || '\"';",
            "    BEGIN",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE ON DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE ON ALL SCHEMAS IN DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE ON FUTURE SCHEMAS IN DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE, MONITOR ON ALL AGENTS IN DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE, MONITOR ON FUTURE AGENTS IN DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE ON ALL MCP SERVERS IN DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            f"      EXECUTE IMMEDIATE 'GRANT USAGE ON FUTURE MCP SERVERS IN DATABASE ' || database_name || ' TO ROLE {spec.role_name}';",
            "      granted := granted + 1;",
            "    EXCEPTION",
            "      WHEN OTHER THEN",
            "        failed := failed || ' ' || database_name || ' (' || SQLERRM || ');';",
            "    END;",
            "  END FOR;",
            f"  RETURN 'Granted {spec.role_name} access to ' || granted || ' databases.' ||",
            "    IFF(failed = '', '', ' Skipped:' || failed);",
            "END;",
            "$$;",
        ])

    if spec.enable_auth_policy:
        pdb = spec.policy_database or spec.database
        psc = spec.policy_schema or spec.schema
        lines.extend([
            "",
            f"CREATE AUTHENTICATION POLICY IF NOT EXISTS {pdb}.{psc}.{DEFAULT_SNOWFLAKE_AUTH_POLICY}",
            "  AUTHENTICATION_METHODS = ('WORKLOAD_IDENTITY')",
            "  WORKLOAD_IDENTITY_POLICY = (",
            "    ALLOWED_PROVIDERS = (OIDC)",
            f"    ALLOWED_OIDC_ISSUERS = ('{wif.issuer_url}')",
            "  )",
            "  COMMENT = 'EASM - Restrict Agent 365 service user to Entra OIDC WIF only.';",
            f"ALTER USER {spec.user_name} SET AUTHENTICATION POLICY {pdb}.{psc}.{DEFAULT_SNOWFLAKE_AUTH_POLICY};",
        ])

    lines.extend([
        "",
        "-- Verify WIF binding:",
        f"SHOW USER WORKLOAD IDENTITY AUTHENTICATION METHODS FOR USER {spec.user_name};",
        "",
        "-- Optional: after migrating from legacy RSA key-pair connection, remove old key:",
        "-- ALTER USER EASM_AGENT365_SERVICE UNSET RSA_PUBLIC_KEY;",
    ])
    return "\n".join(lines) + "\n"


def load_snowflake_accounts(path: Path) -> list[SnowflakeAccountSpec]:
    """Load multi-account Snowflake WIF specifications from a JSON file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("accounts") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise ValueError("Snowflake accounts file must contain a non-empty list under 'accounts'.")
    specs: list[SnowflakeAccountSpec] = []
    seen_scopes: set[tuple[str, str | None, str | None]] = set()
    entire_accounts: set[str] = set()
    for item in items:
        spec = SnowflakeAccountSpec(
            account=str(item["account"]).strip(),
            warehouse=str(item["warehouse"]).strip(),
            database=item.get("database"),
            schema=item.get("schema"),
            role_name=item.get("role_name", DEFAULT_SNOWFLAKE_ROLE),
            user_name=item.get("user_name", DEFAULT_SNOWFLAKE_USER),
            enable_auth_policy=bool(item.get("enable_auth_policy", False)),
            policy_database=item.get("policy_database"),
            policy_schema=item.get("policy_schema"),
            label=item.get("label"),
        )
        spec.validate()
        key = (spec.account.lower(), spec.database.lower() if spec.database else None, spec.schema.lower() if spec.schema else None)
        if key in seen_scopes:
            raise ValueError(f"Duplicate Snowflake connection scope in config: {spec.account} ({spec.database}.{spec.schema})")
        if spec.database is None:
            if any(k[0] == spec.account.lower() for k in seen_scopes):
                raise ValueError(f"Entire-account connection for {spec.account} cannot overlap schema connections.")
            entire_accounts.add(spec.account.lower())
        elif spec.account.lower() in entire_accounts:
            raise ValueError(f"Schema connection for {spec.account} overlaps an entire-account connection.")
        seen_scopes.add(key)
        specs.append(spec)
    return specs


_AWS_REGION_RE = re.compile(r"^[a-z]{2}(?:-[a-z]+)+-\d+$")


def parse_aws_regions(raw: str | None, *, default: str = "ap-northeast-2") -> list[str]:
    """Parse one or more comma-separated AWS region names, preserving order."""
    text = (raw or "").strip() or default
    regions: list[str] = []
    for part in text.split(","):
        region = part.strip()
        if not region:
            continue
        if not _AWS_REGION_RE.fullmatch(region):
            raise ValueError(f"Invalid AWS region: {region!r} (expected e.g. ap-northeast-2)")
        if region not in regions:
            regions.append(region)
    if not regions:
        raise ValueError("Provide at least one AWS region (e.g. ap-northeast-2,ap-northeast-1)")
    return regions


def _run_aws_cli(args: list[str], *, profile: str | None = None, region: str | None = None) -> str:
    cmd = ["aws"]
    if profile:
        cmd.extend(["--profile", profile])
    if region:
        cmd.extend(["--region", region])
    cmd.extend(args)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"aws {' '.join(args[:3])} failed: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout.strip()


def apply_aws_wif(
    cfg: AwsWifConfig,
    out_dir: Path,
    *,
    stack_name: str = DEFAULT_KEYLESS_STACK_NAME,
    mgmt_target_stack_name: str = DEFAULT_ORG_TARGET_MGMT_STACK_NAME,
    stackset_name: str = DEFAULT_ORG_TARGET_STACKSET_NAME,
    profile: str | None = None,
    region: str | None = None,
    ou_ids: list[str] | None = None,
    deploy_stackset: bool = True,
) -> dict[str, Any]:
    """Deploy EASM Secretless (WIF) CloudFormation stacks (+ StackSet for organization scope)."""
    cfg.validate()
    out_dir.mkdir(parents=True, exist_ok=True)
    identity = json.loads(_run_aws_cli(["sts", "get-caller-identity", "--output", "json"], profile=profile, region=region))
    account_id = identity["Account"]

    org_id = cfg.organization_id
    target_ou_ids = list(ou_ids or [])
    if cfg.scope == "organization":
        if not org_id:
            org_info = json.loads(_run_aws_cli(["organizations", "describe-organization", "--output", "json"], profile=profile, region=region))
            org_id = org_info["Organization"]["Id"]
        if deploy_stackset and not target_ou_ids:
            roots = json.loads(_run_aws_cli(["organizations", "list-roots", "--output", "json"], profile=profile, region=region))
            if roots.get("Roots"):
                target_ou_ids = [roots["Roots"][0]["Id"]]

    resolved_cfg = AwsWifConfig(
        tenant_id=cfg.tenant_id,
        subject_id=cfg.subject_id,
        scope=cfg.scope,
        audience=cfg.audience,
        keyless_role_name=cfg.keyless_role_name,
        cross_account_role_name=cfg.cross_account_role_name,
        organization_id=org_id,
        management_account_id=cfg.management_account_id or account_id,
        include_observability=cfg.include_observability,
    )
    resolved_cfg.validate()

    mgmt_path = out_dir / f"easm-agent365-aws-{resolved_cfg.scope}-wif.json"
    mgmt_path.write_text(json.dumps(build_aws_management_cfn(resolved_cfg), indent=2), encoding="utf-8")

    # Check if OIDC provider for this Entra tenant already exists
    providers = json.loads(_run_aws_cli(["iam", "list-open-id-connect-providers", "--output", "json"], profile=profile, region=region))
    existing_arn = next(
        (p["Arn"] for p in providers.get("OpenIDConnectProviderList", []) if p["Arn"].endswith(f"oidc-provider/{resolved_cfg.issuer_host_path.rstrip('/')}")),
        None,
    )
    create_provider = "No" if existing_arn else "Yes"
    if existing_arn:
        detail = json.loads(
            _run_aws_cli(
                ["iam", "get-open-id-connect-provider", "--open-id-connect-provider-arn", existing_arn, "--output", "json"],
                profile=profile,
                region=region,
            )
        )
        if resolved_cfg.audience not in detail.get("ClientIDList", []):
            _run_aws_cli(
                [
                    "iam", "add-client-id-to-open-id-connect-provider",
                    "--open-id-connect-provider-arn", existing_arn,
                    "--client-id", resolved_cfg.audience,
                ],
                profile=profile,
                region=region,
            )

    params = [
        f"CreateIdentityProvider={create_provider}",
        f"KeylessRoleName={resolved_cfg.keyless_role_name}",
    ]
    if resolved_cfg.scope == "organization":
        params.append(f"CrossAccountRoleName={resolved_cfg.cross_account_role_name}")

    _run_aws_cli(
        [
            "cloudformation", "deploy",
            "--stack-name", stack_name,
            "--template-file", str(mgmt_path),
            "--capabilities", "CAPABILITY_NAMED_IAM",
            "--no-fail-on-empty-changeset",
            "--parameter-overrides", *params,
        ],
        profile=profile,
        region=region,
    )

    result: dict[str, Any] = {
        "scope": resolved_cfg.scope,
        "account_id": account_id,
        "keyless_role_name": resolved_cfg.keyless_role_name,
        "stack_name": stack_name,
        "created_oidc_provider": create_provider == "Yes",
        "include_observability": resolved_cfg.include_observability,
    }

    if resolved_cfg.scope == "organization":
        assert org_id is not None
        target_path = out_dir / "easm-agent365-aws-org-target.json"
        target_path.write_text(json.dumps(build_aws_org_target_cfn(resolved_cfg), indent=2), encoding="utf-8")
        keyless_role_arn = f"arn:aws:iam::{account_id}:role/{resolved_cfg.keyless_role_name}"
        target_overrides = [
            f"CrossAccountRoleName={resolved_cfg.cross_account_role_name}",
            f"OrganizationId={org_id}",
            f"SynchronizationRoleArn={keyless_role_arn}",
        ]
        # StackSets skip the management account, so deploy the target role into the management account directly.
        _run_aws_cli(
            [
                "cloudformation", "deploy",
                "--stack-name", mgmt_target_stack_name,
                "--template-file", str(target_path),
                "--capabilities", "CAPABILITY_NAMED_IAM",
                "--no-fail-on-empty-changeset",
                "--parameter-overrides", *target_overrides,
            ],
            profile=profile,
            region=region,
        )
        result.update({
            "organization_id": org_id,
            "cross_account_role_name": resolved_cfg.cross_account_role_name,
            "mgmt_target_stack_name": mgmt_target_stack_name,
        })

        if deploy_stackset and target_ou_ids:
            # Ensure CloudFormation StackSets trusted access is activated in AWS Organizations.
            try:
                status = json.loads(
                    _run_aws_cli(["cloudformation", "describe-organizations-access", "--output", "json"], profile=profile, region=region)
                )
                if status.get("Status") != "ENABLED":
                    _run_aws_cli(["cloudformation", "activate-organizations-access"], profile=profile, region=region)
            except RuntimeError:
                _run_aws_cli(["cloudformation", "activate-organizations-access"], profile=profile, region=region)

            existing_sets = json.loads(
                _run_aws_cli(["cloudformation", "list-stack-sets", "--status", "ACTIVE", "--output", "json"], profile=profile, region=region)
            )
            exists = any(s.get("StackSetName") == stackset_name for s in existing_sets.get("Summaries", []))
            cfn_params = [
                {"ParameterKey": "CrossAccountRoleName", "ParameterValue": resolved_cfg.cross_account_role_name},
                {"ParameterKey": "OrganizationId", "ParameterValue": org_id},
                {"ParameterKey": "SynchronizationRoleArn", "ParameterValue": keyless_role_arn},
            ]
            if not exists:
                _run_aws_cli(
                    [
                        "cloudformation", "create-stack-set",
                        "--stack-set-name", stackset_name,
                        "--description", "EASM Microsoft Agent 365 Organization Read-Only Sync Role",
                        "--template-body", f"file://{target_path.resolve()}",
                        "--permission-model", "SERVICE_MANAGED",
                        "--auto-deployment", "Enabled=true,RetainStacksOnAccountRemoval=false",
                        "--capabilities", "CAPABILITY_NAMED_IAM",
                        "--parameters", json.dumps(cfn_params),
                    ],
                    profile=profile,
                    region=region,
                )
                op = json.loads(
                    _run_aws_cli(
                        [
                            "cloudformation", "create-stack-instances",
                            "--stack-set-name", stackset_name,
                            "--deployment-targets", json.dumps({"OrganizationalUnitIds": target_ou_ids}),
                            "--regions", region or "ap-northeast-2",
                            "--operation-preferences", "FailureTolerancePercentage=100,MaxConcurrentPercentage=100",
                            "--output", "json",
                        ],
                        profile=profile,
                        region=region,
                    )
                )
                result["stackset_operation_id"] = op.get("OperationId")
            else:
                op = json.loads(
                    _run_aws_cli(
                        [
                            "cloudformation", "update-stack-set",
                            "--stack-set-name", stackset_name,
                            "--template-body", f"file://{target_path.resolve()}",
                            "--permission-model", "SERVICE_MANAGED",
                            "--auto-deployment", "Enabled=true,RetainStacksOnAccountRemoval=false",
                            "--capabilities", "CAPABILITY_NAMED_IAM",
                            "--operation-preferences", "FailureTolerancePercentage=100,MaxConcurrentPercentage=100",
                            "--parameters", json.dumps(cfn_params),
                            "--output", "json",
                        ],
                        profile=profile,
                        region=region,
                    )
                )
                result["stackset_operation_id"] = op.get("OperationId")
            result["stackset_name"] = stackset_name
            result["stackset_ou_ids"] = target_ou_ids

    return result


def apply_aws_stored_cred(
    out_dir: Path,
    *,
    user_name: str = DEFAULT_STORED_CRED_USER_NAME,
    cross_account_role_name: str = DEFAULT_CROSS_ACCOUNT_ROLE_NAME,
    user_stack_name: str = DEFAULT_STORED_CRED_STACK_NAME,
    mgmt_target_stack_name: str = DEFAULT_ORG_TARGET_MGMT_STACK_NAME,
    stackset_name: str = DEFAULT_ORG_TARGET_STACKSET_NAME,
    include_observability: bool = True,
    profile: str | None = None,
    region: str = "ap-northeast-2",
    ou_ids: list[str] | None = None,
    deploy_stackset: bool = True,
) -> dict[str, Any]:
    """Deploy EASM AWS Organization Stored Credential IAM user + OrgTarget role (+ StackSet)."""
    deploy_region = parse_aws_regions(region)[0]
    out_dir.mkdir(parents=True, exist_ok=True)
    identity = json.loads(_run_aws_cli(["sts", "get-caller-identity", "--output", "json"], profile=profile, region=deploy_region))
    account_id = identity["Account"]
    org_id = json.loads(
        _run_aws_cli(["organizations", "describe-organization", "--output", "json"], profile=profile, region=deploy_region)
    )["Organization"]["Id"]
    target_ou_ids = list(ou_ids or [])
    if deploy_stackset and not target_ou_ids:
        roots = json.loads(_run_aws_cli(["organizations", "list-roots", "--output", "json"], profile=profile, region=deploy_region))
        if roots.get("Roots"):
            target_ou_ids = [roots["Roots"][0]["Id"]]

    user_tpl = build_aws_stored_cred_user_cfn(user_name=user_name, cross_account_role_name=cross_account_role_name)
    user_path = out_dir / "easm-agent365-aws-stored-cred-user.json"
    user_path.write_text(json.dumps(user_tpl, indent=2), encoding="utf-8")
    _run_aws_cli(
        [
            "cloudformation", "deploy",
            "--stack-name", user_stack_name,
            "--template-file", str(user_path),
            "--capabilities", "CAPABILITY_NAMED_IAM",
            "--no-fail-on-empty-changeset",
            "--parameter-overrides", f"SyncUserName={user_name}", f"CrossAccountRoleName={cross_account_role_name}",
        ],
        profile=profile,
        region=deploy_region,
    )

    dummy_cfg = AwsWifConfig(
        tenant_id="00000000-0000-4000-8000-000000000000",
        subject_id="00000000-0000-4000-8000-000000000001",
        scope="organization",
        cross_account_role_name=cross_account_role_name,
        organization_id=org_id,
        management_account_id=account_id,
        include_observability=include_observability,
    )
    user_arn = f"arn:aws:iam::{account_id}:user/{user_name}"
    target_tpl = build_aws_org_target_cfn(dummy_cfg)
    target_tpl["Parameters"]["SynchronizationRoleArn"]["Default"] = user_arn
    target_path = out_dir / "easm-agent365-aws-org-target.json"
    target_path.write_text(json.dumps(target_tpl, indent=2), encoding="utf-8")

    target_overrides = [
        f"CrossAccountRoleName={cross_account_role_name}",
        f"OrganizationId={org_id}",
        f"SynchronizationRoleArn={user_arn}",
    ]
    _run_aws_cli(
        [
            "cloudformation", "deploy",
            "--stack-name", mgmt_target_stack_name,
            "--template-file", str(target_path),
            "--capabilities", "CAPABILITY_NAMED_IAM",
            "--no-fail-on-empty-changeset",
            "--parameter-overrides", *target_overrides,
        ],
        profile=profile,
        region=deploy_region,
    )
    result: dict[str, Any] = {
        "auth_method": "stored_credential",
        "scope": "organization",
        "account_id": account_id,
        "organization_id": org_id,
        "sync_user_name": user_name,
        "cross_account_role_name": cross_account_role_name,
        "user_stack_name": user_stack_name,
        "mgmt_target_stack_name": mgmt_target_stack_name,
        "include_observability": include_observability,
        "next_step": f"aws iam create-access-key --user-name {user_name}",
    }
    if deploy_stackset and target_ou_ids:
        try:
            status = json.loads(
                _run_aws_cli(["cloudformation", "describe-organizations-access", "--output", "json"], profile=profile, region=deploy_region)
            )
            if status.get("Status") != "ENABLED":
                _run_aws_cli(["cloudformation", "activate-organizations-access"], profile=profile, region=deploy_region)
        except RuntimeError:
            _run_aws_cli(["cloudformation", "activate-organizations-access"], profile=profile, region=deploy_region)
        existing_sets = json.loads(
            _run_aws_cli(["cloudformation", "list-stack-sets", "--status", "ACTIVE", "--output", "json"], profile=profile, region=deploy_region)
        )
        exists = any(s.get("StackSetName") == stackset_name for s in existing_sets.get("Summaries", []))
        cfn_params = [
            {"ParameterKey": "CrossAccountRoleName", "ParameterValue": cross_account_role_name},
            {"ParameterKey": "OrganizationId", "ParameterValue": org_id},
            {"ParameterKey": "SynchronizationRoleArn", "ParameterValue": user_arn},
        ]
        if not exists:
            _run_aws_cli(
                [
                    "cloudformation", "create-stack-set",
                    "--stack-set-name", stackset_name,
                    "--description", "EASM Microsoft Agent 365 Organization Read-Only Sync Role",
                    "--template-body", f"file://{target_path.resolve()}",
                    "--permission-model", "SERVICE_MANAGED",
                    "--auto-deployment", "Enabled=true,RetainStacksOnAccountRemoval=false",
                    "--capabilities", "CAPABILITY_NAMED_IAM",
                    "--parameters", json.dumps(cfn_params),
                ],
                profile=profile,
                region=deploy_region,
            )
            op = json.loads(
                _run_aws_cli(
                    [
                        "cloudformation", "create-stack-instances",
                        "--stack-set-name", stackset_name,
                        "--deployment-targets", json.dumps({"OrganizationalUnitIds": target_ou_ids}),
                        "--regions", deploy_region,
                        "--operation-preferences", "FailureTolerancePercentage=100,MaxConcurrentPercentage=100",
                        "--output", "json",
                    ],
                    profile=profile,
                    region=deploy_region,
                )
            )
        else:
            op = json.loads(
                _run_aws_cli(
                    [
                        "cloudformation", "update-stack-set",
                        "--stack-set-name", stackset_name,
                        "--template-body", f"file://{target_path.resolve()}",
                        "--permission-model", "SERVICE_MANAGED",
                        "--auto-deployment", "Enabled=true,RetainStacksOnAccountRemoval=false",
                        "--capabilities", "CAPABILITY_NAMED_IAM",
                        "--operation-preferences", "FailureTolerancePercentage=100,MaxConcurrentPercentage=100",
                        "--parameters", json.dumps(cfn_params),
                        "--output", "json",
                    ],
                    profile=profile,
                    region=deploy_region,
                )
            )
        result["stackset_name"] = stackset_name
        result["stackset_ou_ids"] = target_ou_ids
        result["stackset_operation_id"] = op.get("OperationId")
    return result


def validate_easm_stack_name(name: str, label: str = "stack") -> str:
    """Only allow cleanup of explicitly EASM-prefixed CloudFormation stacks or StackSets."""
    text = name.strip()
    if not _SAFE_EASM_STACK.fullmatch(text):
        raise ValueError(f"EASM 전용 {label} 이름(EASM-* 형식)만 정리할 수 있습니다: {name!r}")
    return text


def _is_cfn_missing_error(exc: Exception) -> bool:
    text = str(exc)
    return any(
        marker in text
        for marker in ("does not exist", "StackSetNotFoundException", "not found")
    )


def _list_stack_instances(
    stackset_name: str,
    *,
    profile: str | None,
    region: str,
    runner: Callable[..., str],
) -> list[dict[str, Any]]:
    instances: list[dict[str, Any]] = []
    next_token: str | None = None
    while True:
        args = ["cloudformation", "list-stack-instances", "--stack-set-name", stackset_name, "--output", "json"]
        if next_token:
            args.extend(["--next-token", next_token])
        payload = json.loads(runner(args, profile=profile, region=region))
        instances.extend(payload.get("Summaries") or [])
        next_token = payload.get("NextToken")
        if not next_token:
            break
    return instances


def _wait_stackset_operation(
    stackset_name: str,
    operation_id: str,
    *,
    profile: str | None,
    region: str,
    runner: Callable[..., str],
    sleep_fn: Callable[[float], None],
    max_attempts: int = 60,
) -> str:
    for attempt in range(max_attempts):
        payload = json.loads(
            runner(
                [
                    "cloudformation", "describe-stack-set-operation",
                    "--stack-set-name", stackset_name,
                    "--operation-id", operation_id,
                    "--output", "json",
                ],
                profile=profile,
                region=region,
            )
        )
        status = str((payload.get("StackSetOperation") or {}).get("Status") or "")
        if status == "SUCCEEDED":
            return status
        if status in ("FAILED", "STOPPED"):
            reason = (payload.get("StackSetOperation") or {}).get("StatusReason") or status
            raise RuntimeError(f"StackSet {stackset_name} 인스턴스 삭제 실패: {reason}")
        if attempt + 1 < max_attempts:
            sleep_fn(min(5.0, 2.0 + attempt))
    raise RuntimeError(f"StackSet {stackset_name} 작업({operation_id}) 완료 대기 시간 초과")


def cleanup_aws_wif(
    *,
    apply: bool = False,
    stack_name: str = DEFAULT_KEYLESS_STACK_NAME,
    stored_cred_stack_name: str = DEFAULT_STORED_CRED_STACK_NAME,
    stored_cred_user_name: str = DEFAULT_STORED_CRED_USER_NAME,
    mgmt_target_stack_name: str = DEFAULT_ORG_TARGET_MGMT_STACK_NAME,
    stackset_name: str = DEFAULT_ORG_TARGET_STACKSET_NAME,
    profile: str | None = None,
    region: str = "ap-northeast-2",
    runner: Callable[..., str] = _run_aws_cli,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Plan or delete EASM AWS CloudFormation StackSet, stacks, and Stored Credential IAM user."""
    deploy_region = parse_aws_regions(region)[0]
    stack_name = validate_easm_stack_name(stack_name, "스택")
    stored_cred_stack_name = validate_easm_stack_name(stored_cred_stack_name, "저장 자격 증명 스택")
    stored_cred_user_name = validate_easm_stack_name(stored_cred_user_name, "IAM 사용자")
    mgmt_target_stack_name = validate_easm_stack_name(mgmt_target_stack_name, "관리 계정 대상 스택")
    stackset_name = validate_easm_stack_name(stackset_name, "StackSet")

    identity = json.loads(runner(["sts", "get-caller-identity", "--output", "json"], profile=profile, region=deploy_region))
    account_id = str(identity["Account"])

    # 1. Inspect StackSet and its instances
    stackset_info: dict[str, Any] = {"name": stackset_name, "status": "already_absent", "instances": 0}
    permission_model = "SERVICE_MANAGED"
    instance_ous: list[str] = []
    instance_accounts: list[str] = []
    instance_regions: list[str] = []
    try:
        ss_payload = json.loads(
            runner(
                ["cloudformation", "describe-stack-set", "--stack-set-name", stackset_name, "--output", "json"],
                profile=profile,
                region=deploy_region,
            )
        )
        ss = ss_payload.get("StackSet") or {}
        if ss.get("Status") != "DELETED":
            permission_model = str(ss.get("PermissionModel") or "SERVICE_MANAGED")
            instances = _list_stack_instances(stackset_name, profile=profile, region=deploy_region, runner=runner)
            instance_ous = sorted({str(row["OrganizationalUnitId"]) for row in instances if row.get("OrganizationalUnitId")})
            instance_accounts = sorted({str(row["Account"]) for row in instances if row.get("Account")})
            instance_regions = sorted({str(row["Region"]) for row in instances if row.get("Region")})
            if instances and permission_model == "SERVICE_MANAGED" and not instance_ous:
                roots = json.loads(
                    runner(["organizations", "list-roots", "--output", "json"], profile=profile, region=deploy_region)
                )
                instance_ous = [str(row["Id"]) for row in roots.get("Roots") or [] if row.get("Id")]
            stackset_info = {
                "name": stackset_name,
                "status": "ready_to_delete",
                "permission_model": permission_model,
                "instances": len(instances),
                "ou_ids": instance_ous,
                "accounts": instance_accounts,
                "regions": instance_regions,
            }
    except RuntimeError as exc:
        if not _is_cfn_missing_error(exc):
            raise

    # 2. Inspect management account stacks (target stack first, then keyless stack)
    def inspect_stack(name: str) -> dict[str, Any]:
        try:
            payload = json.loads(
                runner(
                    ["cloudformation", "describe-stacks", "--stack-name", name, "--output", "json"],
                    profile=profile,
                    region=deploy_region,
                )
            )
        except RuntimeError as exc:
            if _is_cfn_missing_error(exc):
                return {"name": name, "status": "already_absent"}
            raise
        stacks = payload.get("Stacks") or []
        if not stacks or stacks[0].get("StackStatus") == "DELETE_COMPLETE":
            return {"name": name, "status": "already_absent"}
        params = {p.get("ParameterKey"): p.get("ParameterValue") for p in stacks[0].get("Parameters") or []}
        info: dict[str, Any] = {
            "name": name,
            "status": "ready_to_delete",
            "stack_status": stacks[0].get("StackStatus"),
        }
        if "CreateIdentityProvider" in params:
            info["oidc_provider_managed_by_stack"] = params["CreateIdentityProvider"] == "Yes"
        return info

    mgmt_target_info = inspect_stack(mgmt_target_stack_name)
    keyless_info = inspect_stack(stack_name)
    stored_cred_stack_info = inspect_stack(stored_cred_stack_name)

    # 3. Inspect standalone/CFN EASM Stored Credential IAM user (keys block CFN stack deletion if present)
    stored_user_info: dict[str, Any] = {"name": stored_cred_user_name, "status": "already_absent", "access_keys": 0}
    user_access_keys: list[str] = []
    user_inline_policies: list[str] = []
    try:
        runner(["iam", "get-user", "--user-name", stored_cred_user_name, "--output", "json"], profile=profile, region=deploy_region)
        keys_payload = json.loads(
            runner(["iam", "list-access-keys", "--user-name", stored_cred_user_name, "--output", "json"], profile=profile, region=deploy_region)
        )
        user_access_keys = [str(k["AccessKeyId"]) for k in keys_payload.get("AccessKeyMetadata") or [] if k.get("AccessKeyId")]
        pol_payload = json.loads(
            runner(["iam", "list-user-policies", "--user-name", stored_cred_user_name, "--output", "json"], profile=profile, region=deploy_region)
        )
        user_inline_policies = [str(p) for p in pol_payload.get("PolicyNames") or []]
        stored_user_info = {
            "name": stored_cred_user_name,
            "status": "ready_to_delete",
            "access_keys": len(user_access_keys),
            "inline_policies": len(user_inline_policies),
        }
    except RuntimeError as exc:
        if not ("NoSuchEntity" in str(exc) or _is_cfn_missing_error(exc)):
            raise

    found_count = sum(
        entry["status"] == "ready_to_delete"
        for entry in (stackset_info, mgmt_target_info, keyless_info, stored_cred_stack_info, stored_user_info)
    )
    summary: dict[str, Any] = {
        "mode": "apply" if apply else "plan",
        "status": "nothing_to_delete" if found_count == 0 else ("planned" if not apply else "deleted"),
        "account_id": account_id,
        "region": deploy_region,
        "resources_found": found_count,
        "stackset": stackset_info,
        "mgmt_target_stack": mgmt_target_info,
        "keyless_stack": keyless_info,
        "stored_cred_stack": stored_cred_stack_info,
        "stored_cred_user": stored_user_info,
    }
    if not apply:
        return summary

    # Delete in dependency order: StackSet instances -> StackSet -> mgmt target stack -> keyless stack
    if stackset_info["status"] == "ready_to_delete":
        if stackset_info["instances"] > 0:
            delete_args = [
                "cloudformation", "delete-stack-instances",
                "--stack-set-name", stackset_name,
                "--regions", *(instance_regions or [deploy_region]),
                "--no-retain-stacks",
                "--operation-preferences", "FailureTolerancePercentage=100,MaxConcurrentPercentage=100",
                "--output", "json",
            ]
            if permission_model == "SERVICE_MANAGED":
                if not instance_ous:
                    raise RuntimeError(f"StackSet {stackset_name}의 대상 OU ID를 확인할 수 없어 삭제를 중단합니다.")
                delete_args.extend(["--deployment-targets", json.dumps({"OrganizationalUnitIds": instance_ous})])
            else:
                if not instance_accounts:
                    raise RuntimeError(f"StackSet {stackset_name}의 대상 계정 목록을 확인할 수 없어 삭제를 중단합니다.")
                delete_args.extend(["--accounts", *instance_accounts])
            op = json.loads(runner(delete_args, profile=profile, region=deploy_region))
            op_id = str(op.get("OperationId") or "")
            if not op_id:
                raise RuntimeError(f"StackSet {stackset_name} 인스턴스 삭제 OperationId가 반환되지 않았습니다.")
            _wait_stackset_operation(
                stackset_name, op_id, profile=profile, region=deploy_region, runner=runner, sleep_fn=sleep_fn,
            )
            remaining = _list_stack_instances(stackset_name, profile=profile, region=deploy_region, runner=runner)
            if remaining:
                raise RuntimeError(f"StackSet {stackset_name}에 잔여 인스턴스 {len(remaining)}건이 남아 있습니다.")
            stackset_info["delete_operation_id"] = op_id
            stackset_info["instances"] = 0
        runner(["cloudformation", "delete-stack-set", "--stack-set-name", stackset_name], profile=profile, region=deploy_region)
        stackset_info["status"] = "deleted"

    # Delete access keys before deleting Stored Credential stack or standalone IAM user
    if stored_user_info["status"] == "ready_to_delete":
        for key_id in user_access_keys:
            runner(
                ["iam", "delete-access-key", "--user-name", stored_cred_user_name, "--access-key-id", key_id],
                profile=profile,
                region=deploy_region,
            )
        stored_user_info["access_keys"] = 0

    for info in (mgmt_target_info, keyless_info, stored_cred_stack_info):
        if info["status"] == "ready_to_delete":
            runner(["cloudformation", "delete-stack", "--stack-name", info["name"]], profile=profile, region=deploy_region)
            runner(
                ["cloudformation", "wait", "stack-delete-complete", "--stack-name", info["name"]],
                profile=profile,
                region=deploy_region,
            )
            info["status"] = "deleted"

    if stored_user_info["status"] == "ready_to_delete":
        if stored_cred_stack_info["status"] == "deleted":
            stored_user_info["status"] = "deleted_with_stack"
        else:
            for policy_name in user_inline_policies:
                runner(
                    ["iam", "delete-user-policy", "--user-name", stored_cred_user_name, "--policy-name", policy_name],
                    profile=profile,
                    region=deploy_region,
                )
            runner(["iam", "delete-user", "--user-name", stored_cred_user_name], profile=profile, region=deploy_region)
            stored_user_info["status"] = "deleted"

    return summary


def build_snowflake_cleanup_sql(
    *,
    role_name: str = DEFAULT_SNOWFLAKE_ROLE,
    user_name: str = DEFAULT_SNOWFLAKE_USER,
    account: str | None = None,
    policy_database: str | None = None,
    policy_schema: str | None = None,
    auth_policy_name: str = DEFAULT_SNOWFLAKE_AUTH_POLICY,
) -> str:
    """Generate idempotent ACCOUNTADMIN cleanup SQL for EASM Agent 365 Snowflake WIF objects."""
    for label, value in (("role_name", role_name), ("user_name", user_name), ("auth_policy_name", auth_policy_name)):
        if not _SAFE_IDENT.fullmatch(value):
            raise ValueError(f"Invalid Snowflake identifier for {label}: {value}")
    if not role_name.upper().startswith("EASM_"):
        raise ValueError(f"EASM 전용 Snowflake 역할(EASM_* 형식)만 정리 SQL에 포함할 수 있습니다: {role_name!r}")
    if user_name != DEFAULT_SNOWFLAKE_USER and not user_name.upper().startswith("EASM_"):
        raise ValueError(f"AGENT365_SERVICE 또는 EASM_* 사용자만 정리 SQL에 포함할 수 있습니다: {user_name!r}")
    if (policy_database is None) != (policy_schema is None):
        raise ValueError("policy_database and policy_schema must be specified together.")
    if policy_database and policy_schema:
        for label, value in (("policy_database", policy_database), ("policy_schema", policy_schema)):
            if not _SAFE_IDENT.fullmatch(value):
                raise ValueError(f"Invalid Snowflake identifier for {label}: {value}")

    target_desc = f"Snowflake account: {account}" if account else "each connected Snowflake account"
    lines = [
        f"-- EASM - Microsoft Agent 365 Secretless (WIF / OIDC) cleanup SQL for {target_desc}",
        "-- Run in a Snowsight SQL worksheet as ACCOUNTADMIN.",
        "-- Note: Delete the Snowflake connection in Microsoft 365 Admin Center > Connected platforms first if syncing is no longer needed.",
        "",
        "USE ROLE ACCOUNTADMIN;",
        "",
        f"ALTER USER IF EXISTS {user_name} UNSET AUTHENTICATION POLICY;",
    ]
    if policy_database and policy_schema:
        lines.append(f"DROP AUTHENTICATION POLICY IF EXISTS {policy_database}.{policy_schema}.{auth_policy_name};")
    lines.extend([
        f"DROP USER IF EXISTS {user_name};",
        f"DROP ROLE IF EXISTS {role_name};",
        "",
        "-- Verify cleanup (both queries should return 0 rows):",
        f"SHOW USERS LIKE '{user_name}';",
        f"SHOW ROLES LIKE '{role_name}';",
    ])
    return "\n".join(lines) + "\n"


def prepare_snowflake_cleanup(
    out_dir: Path,
    *,
    apply: bool = False,
    manifest_path: Path | None = None,
    accounts: list[str] | None = None,
    role_name: str = DEFAULT_SNOWFLAKE_ROLE,
    user_name: str = DEFAULT_SNOWFLAKE_USER,
) -> dict[str, Any]:
    """Plan or write idempotent Snowflake cleanup SQL scripts (never connects to Snowflake directly)."""
    entries: list[dict[str, Any]] = []
    if manifest_path and manifest_path.is_file():
        raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        for item in raw.get("accounts") or []:
            acct = str(item.get("account") or "").strip()
            if not acct:
                continue
            entries.append({
                "account": acct,
                "role_name": str(item.get("role_name") or role_name),
                "user_name": str(item.get("service_user") or user_name),
            })
    for acct in accounts or []:
        text = acct.strip()
        if text and not any(e["account"].lower() == text.lower() for e in entries):
            entries.append({"account": text, "role_name": role_name, "user_name": user_name})
    if not entries:
        entries.append({"account": None, "role_name": role_name, "user_name": user_name})

    sql_files: list[str] = []
    if apply:
        out_dir.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        acct = entry["account"]
        filename = (
            f"easm-agent365-snowflake-cleanup-{re.sub(r'[^A-Za-z0-9_-]+', '_', acct)}.sql"
            if acct else "easm-agent365-snowflake-cleanup.sql"
        )
        sql_path = out_dir / filename
        sql_text = build_snowflake_cleanup_sql(
            role_name=entry["role_name"],
            user_name=entry["user_name"],
            account=acct,
        )
        if apply:
            sql_path.write_text(sql_text, encoding="utf-8")
        sql_files.append(str(sql_path))

    return {
        "mode": "apply" if apply else "plan",
        "status": "sql_generated" if apply else "sql_planned",
        "accounts": [e["account"] or "all_connected_accounts" for e in entries],
        "role_name": role_name,
        "user_name": user_name,
        "sql_files": sql_files,
        "note": "Snowsight에서 ACCOUNTADMIN 역할로 생성된 SQL을 실행해 AGENT365_SERVICE와 EASM_AGENT365_ROLE을 삭제하세요.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate or apply EASM Secretless (WIF) setup for Agent 365 AWS Organization and Snowflake Multi-Account."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_aws = sub.add_parser("aws", help="Generate (or apply) EASM AWS Bedrock Secretless WIF CloudFormation templates")
    p_aws.add_argument("--tenant-id", required=True, help="Microsoft Entra tenant ID (GUID)")
    p_aws.add_argument("--subject-id", required=True, help="Agent 365 service principal object ID (from M365 Admin Center)")
    p_aws.add_argument("--audience", default=DEFAULT_AWS_AUDIENCE, help="Agent 365 Bedrock OIDC audience GUID")
    p_aws.add_argument("--scope", choices=("single", "organization"), default="organization")
    p_aws.add_argument("--keyless-role-name", default=DEFAULT_KEYLESS_ROLE_NAME)
    p_aws.add_argument("--cross-account-role-name", default=DEFAULT_CROSS_ACCOUNT_ROLE_NAME)
    p_aws.add_argument("--org-id", default=None, help="AWS Organization ID (o-xxxxxxxxxx) for organization target template")
    p_aws.add_argument("--management-account-id", default=None, help="12-digit AWS management account ID")
    p_aws.add_argument("--no-observability", action="store_true", help="Exclude CloudWatch Logs Insights read-only permissions")
    p_aws.add_argument("--out-dir", type=Path, default=Path(".easm-agent/wif-aws"))
    p_aws.add_argument("--stack-name", default=DEFAULT_KEYLESS_STACK_NAME)
    p_aws.add_argument("--mgmt-target-stack-name", default=DEFAULT_ORG_TARGET_MGMT_STACK_NAME)
    p_aws.add_argument("--stackset-name", default=DEFAULT_ORG_TARGET_STACKSET_NAME)
    p_aws.add_argument("--ou-id", action="append", default=[], help="Target AWS Org Root/OU ID for StackSets (repeatable; auto-detects Root if omitted)")
    p_aws.add_argument("--skip-stackset", action="store_true", help="Skip creating/updating the member-account StackSet during --apply")
    p_aws.add_argument("--profile", default=None, help="AWS CLI profile name for --apply")
    p_aws.add_argument(
        "--region",
        default="ap-northeast-2",
        help="Comma-separated AWS regions (e.g. ap-northeast-2,ap-northeast-1); first region deploys global IAM stacks",
    )
    p_aws.add_argument("--apply", action="store_true", help="Deploy EASM keyless stack (+ org target & StackSet) via AWS CLI")

    p_aws_sc = sub.add_parser(
        "aws-stored",
        help="Generate (or apply) EASM AWS Organization Stored Credential IAM user + OrgTarget role/StackSet (supports Activity collection)",
    )
    p_aws_sc.add_argument("--user-name", default=DEFAULT_STORED_CRED_USER_NAME)
    p_aws_sc.add_argument("--cross-account-role-name", default=DEFAULT_CROSS_ACCOUNT_ROLE_NAME)
    p_aws_sc.add_argument("--no-observability", action="store_true")
    p_aws_sc.add_argument("--out-dir", type=Path, default=Path(".easm-agent/wif-aws"))
    p_aws_sc.add_argument("--user-stack-name", default=DEFAULT_STORED_CRED_STACK_NAME)
    p_aws_sc.add_argument("--mgmt-target-stack-name", default=DEFAULT_ORG_TARGET_MGMT_STACK_NAME)
    p_aws_sc.add_argument("--stackset-name", default=DEFAULT_ORG_TARGET_STACKSET_NAME)
    p_aws_sc.add_argument("--ou-id", action="append", default=[])
    p_aws_sc.add_argument("--skip-stackset", action="store_true")
    p_aws_sc.add_argument("--profile", default=None)
    p_aws_sc.add_argument("--region", default="ap-northeast-2")
    p_aws_sc.add_argument("--apply", action="store_true")

    p_sf = sub.add_parser("snowflake", help="Generate EASM Snowflake Secretless WIF SQL for one or multiple accounts")
    p_sf.add_argument("--tenant-id", required=True, help="Microsoft Entra tenant ID (GUID)")
    p_sf.add_argument("--subject-id", required=True, help="Agent 365 service principal object ID (from M365 Admin Center)")
    p_sf.add_argument("--audience", default=DEFAULT_SNOWFLAKE_AUDIENCE, help="Agent 365 Snowflake OIDC audience GUID")
    p_sf.add_argument("--accounts-file", type=Path, default=None, help="JSON file listing one or more Snowflake accounts")
    p_sf.add_argument("--account", action="append", default=[], help="Snowflake account identifier (repeatable)")
    p_sf.add_argument("--warehouse", default="COMPUTE_WH", help="Default warehouse for --account CLI shorthand")
    p_sf.add_argument("--role-name", default=DEFAULT_SNOWFLAKE_ROLE, help="Snowflake role name (default: EASM_AGENT365_ROLE)")
    p_sf.add_argument("--database", default=None, help="Optional single database (omit with --schema for entire account)")
    p_sf.add_argument("--schema", default=None, help="Optional single schema (omit with --database for entire account)")
    p_sf.add_argument("--enable-auth-policy", action="store_true")
    p_sf.add_argument("--out-dir", type=Path, default=Path(".easm-agent/wif-snowflake"))

    p_caws = sub.add_parser("cleanup-aws", help="Plan or delete EASM AWS Bedrock WIF CloudFormation StackSet and stacks")
    p_caws.add_argument("--stack-name", default=DEFAULT_KEYLESS_STACK_NAME)
    p_caws.add_argument("--mgmt-target-stack-name", default=DEFAULT_ORG_TARGET_MGMT_STACK_NAME)
    p_caws.add_argument("--stackset-name", default=DEFAULT_ORG_TARGET_STACKSET_NAME)
    p_caws.add_argument("--profile", default=None, help="AWS CLI profile name")
    p_caws.add_argument("--region", default="ap-northeast-2", help="AWS deployment region where EASM IAM stacks exist")
    p_caws.add_argument("--apply", action="store_true", help="Delete EASM StackSet instances, StackSet, and management stacks")

    p_csf = sub.add_parser("cleanup-snowflake", help="Generate ACCOUNTADMIN cleanup SQL for EASM Snowflake WIF objects")
    p_csf.add_argument("--manifest-file", type=Path, default=None, help="Optional easm-snowflake-wif-manifest.json path")
    p_csf.add_argument("--account", action="append", default=[], help="Snowflake account identifier (repeatable)")
    p_csf.add_argument("--role-name", default=DEFAULT_SNOWFLAKE_ROLE)
    p_csf.add_argument("--user-name", default=DEFAULT_SNOWFLAKE_USER)
    p_csf.add_argument("--out-dir", type=Path, default=Path(".easm-agent/wif-snowflake-cleanup"))
    p_csf.add_argument("--apply", action="store_true", help="Write cleanup SQL file(s) to --out-dir")

    args = parser.parse_args(argv)

    if args.command == "aws":
        regions = parse_aws_regions(args.region)
        deploy_region = regions[0]
        cfg = AwsWifConfig(
            tenant_id=args.tenant_id,
            subject_id=args.subject_id,
            scope=args.scope,
            audience=args.audience,
            keyless_role_name=args.keyless_role_name,
            cross_account_role_name=args.cross_account_role_name,
            organization_id=args.org_id,
            management_account_id=args.management_account_id,
            include_observability=not args.no_observability,
        )
        cfg.validate()
        args.out_dir.mkdir(parents=True, exist_ok=True)
        mgmt_path = args.out_dir / f"easm-agent365-aws-{cfg.scope}-wif.json"
        mgmt_path.write_text(json.dumps(build_aws_management_cfn(cfg), indent=2), encoding="utf-8")
        print(f"Wrote EASM AWS WIF entry template: {mgmt_path}")
        if cfg.scope == "organization":
            target_path = args.out_dir / "easm-agent365-aws-org-target.json"
            target_path.write_text(json.dumps(build_aws_org_target_cfn(cfg), indent=2), encoding="utf-8")
            print(f"Wrote EASM AWS Organization target StackSet template: {target_path}")
        summary_path = args.out_dir / "easm-aws-wif-summary.json"
        summary_path.write_text(
            json.dumps(
                {
                    "scope": cfg.scope,
                    "deploy_region": deploy_region,
                    "agent365_regions": regions,
                    "keyless_role_name": cfg.keyless_role_name,
                    "cross_account_role_name": cfg.cross_account_role_name if cfg.scope == "organization" else None,
                    "stack_name": args.stack_name,
                    "mgmt_target_stack_name": args.mgmt_target_stack_name if cfg.scope == "organization" else None,
                    "stackset_name": args.stackset_name if cfg.scope == "organization" else None,
                    "include_observability": cfg.include_observability,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"Wrote EASM AWS WIF summary ({', '.join(regions)}): {summary_path}")
        if args.apply:
            result = apply_aws_wif(
                cfg,
                args.out_dir,
                stack_name=args.stack_name,
                mgmt_target_stack_name=args.mgmt_target_stack_name,
                stackset_name=args.stackset_name,
                profile=args.profile,
                region=deploy_region,
                ou_ids=args.ou_id or None,
                deploy_stackset=not args.skip_stackset,
            )
            result["deploy_region"] = deploy_region
            result["agent365_regions"] = regions
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "aws-stored":
        regions = parse_aws_regions(args.region)
        deploy_region = regions[0]
        args.out_dir.mkdir(parents=True, exist_ok=True)
        user_tpl = build_aws_stored_cred_user_cfn(
            user_name=args.user_name,
            cross_account_role_name=args.cross_account_role_name,
        )
        user_path = args.out_dir / "easm-agent365-aws-stored-cred-user.json"
        user_path.write_text(json.dumps(user_tpl, indent=2), encoding="utf-8")
        print(f"Wrote EASM AWS Stored Credential IAM user template: {user_path}")
        summary_path = args.out_dir / "easm-aws-wif-summary.json"
        summary_path.write_text(
            json.dumps(
                {
                    "auth_method": "stored_credential",
                    "scope": "organization",
                    "deploy_region": deploy_region,
                    "agent365_regions": regions,
                    "sync_user_name": args.user_name,
                    "cross_account_role_name": args.cross_account_role_name,
                    "user_stack_name": args.user_stack_name,
                    "mgmt_target_stack_name": args.mgmt_target_stack_name,
                    "stackset_name": args.stackset_name,
                    "include_observability": not args.no_observability,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        if args.apply:
            result = apply_aws_stored_cred(
                args.out_dir,
                user_name=args.user_name,
                cross_account_role_name=args.cross_account_role_name,
                user_stack_name=args.user_stack_name,
                mgmt_target_stack_name=args.mgmt_target_stack_name,
                stackset_name=args.stackset_name,
                include_observability=not args.no_observability,
                profile=args.profile,
                region=deploy_region,
                ou_ids=args.ou_id or None,
                deploy_stackset=not args.skip_stackset,
            )
            result["deploy_region"] = deploy_region
            result["agent365_regions"] = regions
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "snowflake":
        wif = SnowflakeWifConfig(tenant_id=args.tenant_id, subject_id=args.subject_id, audience=args.audience)
        wif.validate()
        specs: list[SnowflakeAccountSpec] = []
        if args.accounts_file:
            specs.extend(load_snowflake_accounts(args.accounts_file))
        for acct in args.account:
            s = SnowflakeAccountSpec(
                account=acct,
                warehouse=args.warehouse,
                database=args.database,
                schema=args.schema,
                role_name=args.role_name,
                enable_auth_policy=args.enable_auth_policy,
            )
            s.validate()
            specs.append(s)
        if not specs:
            parser.error("Provide --accounts-file or at least one --account.")
        args.out_dir.mkdir(parents=True, exist_ok=True)
        manifest_entries: list[dict[str, Any]] = []
        for spec in specs:
            suffix = f"{spec.database}_{spec.schema}" if spec.database and spec.schema else "entire_account"
            safe_acct = re.sub(r"[^A-Za-z0-9_-]+", "_", spec.account)
            sql_path = args.out_dir / f"easm-agent365-snowflake-{safe_acct}-{suffix}.sql"
            sql_path.write_text(build_snowflake_wif_sql(wif, spec), encoding="utf-8")
            print(f"Wrote EASM Snowflake WIF SQL: {sql_path}")
            manifest_entries.append({
                "account": spec.account,
                "connection_name": f"EASM-Snowflake-{safe_acct}",
                "scope": f"{spec.database}.{spec.schema}" if spec.database and spec.schema else "entire_account",
                "warehouse": spec.warehouse,
                "role_name": spec.role_name,
                "service_user": spec.user_name,
                "sql_file": sql_path.name,
            })
        manifest_path = args.out_dir / "easm-snowflake-wif-manifest.json"
        manifest_path.write_text(
            json.dumps({"tenant_id": wif.tenant_id, "accounts": manifest_entries}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Wrote multi-account manifest: {manifest_path}")
        return 0

    if args.command == "cleanup-aws":
        result = cleanup_aws_wif(
            apply=args.apply,
            stack_name=args.stack_name,
            mgmt_target_stack_name=args.mgmt_target_stack_name,
            stackset_name=args.stackset_name,
            profile=args.profile,
            region=args.region,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "cleanup-snowflake":
        result = prepare_snowflake_cleanup(
            args.out_dir,
            apply=args.apply,
            manifest_path=args.manifest_file,
            accounts=args.account,
            role_name=args.role_name,
            user_name=args.user_name,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
