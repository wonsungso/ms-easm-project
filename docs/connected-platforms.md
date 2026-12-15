# 이기종 에이전트 연결·수집

**고객이 운영 중인 AWS·Snowflake 에이전트**를 Agent 365에 연결하고 읽기 전용으로 수집합니다. 에이전트 배포·모델 변경·실행 역할 변경은 이 절차에 포함하지 않습니다.

## 1. 대상·권한 확인

| 담당 | 확인할 내용 |
| --- | --- |
| 플랫폼 관리자 | 승인 AWS 계정·리전 또는 Snowflake 계정·DB·스키마, 대상 에이전트, 연결 전용 읽기 자격 증명 |
| AI 관리자 | 고객 테넌트의 Agent 365 라이선스, Microsoft 365 관리 센터의 Connected platforms 관리 권한 |
| 진단 담당자 | 진단 앱의 `CopilotPackages.Read.All` 읽기 권한·관리자 동의와 인증 준비 |

연결 범위·동기화할 메타데이터를 승인하고 기존 연결은 재사용합니다. 진단 앱에는 AWS·Snowflake 관리자 권한을 부여하지 않습니다.

## 2. 연결 자격 증명 준비

### Amazon Bedrock Agents Classic·AgentCore

루트·관리자 키가 아닌 **연결 전용 IAM 사용자**의 Access key ID·Secret access key를 사용합니다. 신규 사용자·키가 필요하면 플랫폼 관리자가 승인된 절차로 생성합니다.

| 읽기 범위 | 필요한 권한 |
| --- | --- |
| 리전 확인 | `ec2:DescribeRegions` |
| Classic | `bedrock:ListAgents`, `bedrock:GetAgent` |
| AgentCore | `bedrock-agentcore:ListHarnesses`, `bedrock-agentcore:GetHarness`, `bedrock-agentcore:ListAgentRuntimes`, `bedrock-agentcore:GetAgentRuntime` |
| AgentCore 활동 조회 | 별도 승인 후 `logs:StartQuery`, `logs:GetQueryResults`, `logs:DescribeLogGroups`. 조회 로그 그룹·리전을 제한하며 원본 실행 역할의 로그 쓰기 권한과 구분 |

[공식 Bedrock 안내](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/connected-platforms-amazon-bedrock)의 선택 유형만 허용합니다. 상세 조회는 승인 ARN으로 제한하며 Harness·Runtime ARN을 구분합니다. 호출·삭제 권한은 제외합니다.

### Snowflake Cortex Agents

승인 DB·스키마의 에이전트만 조회하는 **서비스 사용자와 RSA 키 쌍**을 사용합니다. 기존 연결용 키를 우선 사용하고, 신규 공개키 등록·회전은 고객의 자격 증명 관리 절차를 따릅니다.

| 항목 | 확인 |
| --- | --- |
| 계정 식별자 | Snowsight 계정 메뉴 → **View Account Details** |
| 읽기 역할 | 대상 DB·스키마 `USAGE`, 대상 Agent `USAGE`·`MONITOR`, Observability 조회용 웨어하우스 `USAGE` 및 서비스 사용자 `DEFAULT_WAREHOUSE` 지정, `SNOWFLAKE.CORTEX_USER` 데이터베이스 역할. 관리자·Agent `MODIFY`·실행 권한은 제외 |
| 인증 | 서비스 사용자에 공개키 등록, 해당 개인키로 목록·상세 읽기 확인 |
| 개인키 | Agent 365 양식이 요구하는 PEM 내용 전체. 공개키나 Azure 진단 인증서를 대신 입력하지 않음 |

[RSA 인증](https://docs.snowflake.com/en/user-guide/key-pair-auth)·[Cortex 안내](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/connected-platforms-snowflake-cortex)를 따릅니다. 운영 키를 재발급하거나 Azure 인증서와 공유하지 않습니다.

## 3. Agent 365 연결

[Microsoft 365 관리 센터](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)에서 **Agents → All Agents → Connected platforms → Manage → Connect a platform**을 엽니다.

| 양식 | 고객 환경 입력 |
| --- | --- |
| Amazon Bedrock with AgentCore | `Single AWS account`, 승인 리전 목록, 연결 전용 Access key ID·Secret access key |
| Snowflake Cortex | 계정 식별자, 대상 Database·Schema, 서비스 사용자, RSA 개인키 |
| 자동 가져오기 | 수동 검증은 `Never` 선택 |
| 활동 수집 | 승인되지 않았다면 선택 해제. 활성화는 로그 접근 범위·데이터 처리·추가 비용 검토 후 별도 승인 |

**키는 공식 연결 양식에만 입력합니다.** 채팅·보고서·스크린샷·저장소에는 저장하지 않습니다. 연결 생성·동기화의 공개 API는 확인되지 않아 이 단계는 관리 센터에서 수행합니다.

`Collect agent observability data`를 활성화하고 저장해야 활동 읽기가 설정됩니다. 이 옵션은 기본 설명·소유자·채널·Bot 등록 정보를 생성하지 않습니다. 연결 계정에 활동 조회 권한이 있어도 실제 로그·트레이스와 유효한 조직 정책이 필요하며, 활성화 성공을 활동 수집 성공으로 간주하지 않습니다.

![AWS 연결 양식과 확인 위치](../demo/imgs/agent365-bedrock-connection.png)

화면은 사용 방법 예시입니다. 식별자·키는 가렸으며 입력은 승인된 고객 값으로 바꿉니다.

## 4. 동기화 확인

**Validate → Save → Sync agents**를 실행합니다. 고객의 대상 목록과 등록부 결과를 대조하고, 에이전트 변경 후 기존 연결에서 재동기화합니다.

| 확인 | 기준 |
| --- | --- |
| 연결 상세 | `Success`, 최근 실행 시각, 예상 동기화 수, 대상 에이전트 목록 |
| 연결 목록 | `Healthy`, 조회 범위가 승인 계정·리전·DB·스키마와 일치 |
| API 결과 | 동일 패키지 ID의 목록·상세 읽기 성공. 이름으로 추정 매칭하지 않음 |

![Bedrock 연결 상세와 동기화 목록 예시](../demo/imgs/agent365-bedrock-sync.png)

![Snowflake 연결 상세와 동기화 목록 예시](../demo/imgs/agent365-snowflake-sync.png)

![연결 상태 목록 예시](../demo/imgs/agent365-connections-healthy.png)

캡처의 빨간 네모는 클릭 위치입니다. 동기화 성공이 전체 필드 제공·통제 충족을 뜻하지는 않습니다.

## 5. 읽기 전용 수집

[README의 인증·권한 준비](../README.md#step-5)를 완료한 뒤 저장소 루트에서 실행합니다.

```bash
easm-agent collect --setup-file .easm-agent/setup.json \
  --agent365-registry --output-dir output
```

수집기는 Agent 365 Graph 목록·상세(`v1.0`)만 읽으며 AWS·Snowflake에 직접 접속하거나 에이전트를 호출하지 않습니다. Agent 365 연결에서 `Collect agent observability data`를 활성화하고 원본 플랫폼의 활동 수집(Bedrock AgentCore의 CloudWatch Logs Transaction Search, Snowflake Cortex의 AI observability events)이 설정되면, Agent 365가 동기화한 30일 Observability 지표(`totalSessions`·`exceptionRate`·`totalRunTimeInHours`·`activeUsers`·`lastUsedDateTime`)가 Graph 상세 API로 함께 수집되어 `2b_세부 내역` 표5와 41개 항목(`OE-SY-32`·`OT-SY-39`·`OT-SY-40`·`OT-SY-41`)에 반영됩니다. (Bedrock의 경우 stored credential 연결에서만 활동 수집 지원, workload identity federation은 현재 미지원. 연결 화면의 `observability_enabled` 상태는 `--agent365-connections-file`로 함께 첨부 가능)

| 지원 범위 | 현재 동작 |
| --- | --- |
| 공식 Supported platforms의 등록부 목록 | 연결·동기화된 Graph 패키지는 플랫폼 필터 없이 조회 |
| 플랫폼별 상세 파싱·41개 항목·보고서 분해 | Bedrock·Snowflake는 Agent 365가 제공하는 확인된 필드만 자동 기록. 연결 목록에서 `publish` 요청이 식별되지 않으면 Microsoft 365 게시 요청 항목은 `미대상`, 요청이 확인됐으나 상태를 못 읽으면 `X` |
| 별도 원천 증적 | 접수·승인, 배포 전 평가, 90일 관측, 고위험 조치는 승인된 내보내기를 `report_evidence_files`로 첨부할 수 있음. 원천에서 확인한 레코드의 `platform`에 `AmazonBedrock` 또는 `SnowflakeAI`를 지정. 완전한 자동 읽기 증적만 `○` |
| 원본 활동 | Snowflake [CORTEX_AGENT_USAGE_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/cortex_agent_usage_history)는 호출·크레딧 원천 후보. 전체 관측 기간과 원본 Agent ID 대사가 필요하며 Azure 청구 금액과 합치지 않음 |
| 빈 공통 필드 | 실제 소유자·게시·채널·환경·Bot 연결이 없거나 커넥터가 제공하지 않으면 임의로 채우지 않음 |

| 결과 | 확인할 내용 |
| --- | --- |
| 1a_플랫폼 기준 | Bedrock·Snowflake 등록 패키지 수. 고유·활성 Agent 수와 구분 |
| 2c_수집 매트릭스 | `A` 자동수집, `△` 운영자 직접 확인, `X` 대상 조회 실패·필수 값 미확인, `미대상` 수집 범위 밖·적용 대상 없음. 사유는 비고·근거 참조 |
| 3_SE 판정 | 공통 등록부의 기본정보·출처·상태·차단·설명·배포 범위·소유자·대상 구분·변경 이력·시각을 평가. 원본 연결·버전·접근 구성도 반영하며 Bedrock 모델·리전, Snowflake HTTPS endpoint는 항목별 근거로 사용 |
| 근거·원본 시트 | 대상별 필드·출처·미제공 사유 |

필드 미확인은 사유를 유지합니다. 패키지 버전·소유자를 원본 코드·IAM·Snowflake 역할로 추론하지 않습니다. 출력은 XLSX·PPTX·JSON입니다.

## 문제 해결

| 상황 | 확인 |
| --- | --- |
| 인증 실패 | 키 상태·등록 공개키, 읽기 권한, 정확한 ARN, 조직 정책·권한 경계, 네트워크 제한 |
| 목록 누락 | 승인 범위, 동기화 시각, 원본 대상과 패키지 ID 대조 |
| 사용 집계 0 | 활동 활성화·기간·완전성을 확인하기 전 실제 실행 0회로 판정하지 않음 |
| Activity 탭 자체가 없음 | 외부 활동 화면은 [Frontier 기능](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/third-party-agent-observability). 연결 옵션·원본 기록·실제 연결 조회 결과·라이선스를 각각 확인하고, 화면 기능 제공 여부는 별도로 확인. 등록부 동기화 성공이나 E7 보유만으로 Frontier 화면 제공을 단정하지 않음 |
| 원본에는 트레이스가 있으나 포털 집계 0 | 연결이 실제 실행한 조회 조건·시간 구간을 대조. 트레이스 생성 전 조회와 이후 증분 조회의 0건을 실패로 혼동하지 않음. 모델 호출 span 수를 Agent 실행·세션 수로 대신 입력하지 않음 |
| 활동 수집 | AWS는 로그·Transaction Search 설정과 추가 비용 검토 필요. Snowflake는 서비스 사용자의 기본 웨어하우스(`DEFAULT_WAREHOUSE`)·웨어하우스 `USAGE`·Agent `USAGE`/`MONITOR`·`SNOWFLAKE.CORTEX_USER` 권한이 필요 |
| 조직 정책의 명시적 거부 | IAM 허용을 추가해도 SCP 거부는 해제되지 않음. 진단 코드로 조직 정책을 우회하지 않으며 별도 관리자의 정책 검토 필요 |
| SCP 원인 확인 | 먼저 Organizations의 관리 계정 여부·계정/상위 정책을 확인. SCP는 관리 계정의 사용자·역할에 적용되지 않으므로 시뮬레이터의 `OrganizationsDecisionDetail`만으로 차단을 단정하지 않음 |
| 활동 조회 ARN | `aws/spans` 로그 그룹 자체 ARN과 `:*` 형식을 구분. `StartQuery`·`GetQueryResults`의 대상 로그 그룹 ARN을 실제 값과 대조 |
| 모델 호출 429 | 트레이스의 실제 오류와 적용 할당량을 확인. 일일 토큰 할당량 0은 짧은 재시도로 해결되지 않으며 추가 합성 호출을 중단. 모델·리전 변경·할당량 증가는 별도 승인 |

소유자 변경은 별도 관리자 위임 `CopilotPackages.ReadWrite.All`과 [beta reassign API](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/api/admin-settings/package/copilotpackage-reassign)가 필요합니다. `demo/enrich_registered_demo.py`는 이름만으로 쓰지 않고 기존 원본 ID가 확인된 데모 3개를 사전 검증합니다. API가 해당 패키지를 거부하면 재시도하거나 소유자 변경 성공으로 기록하지 않습니다. 읽기 수집기에는 이 관리 모듈을 연결하지 않습니다.

공식 참고: [Connected platforms](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/connected-platforms) · [Graph API](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) · [평가 계약](./api-notes.md#이기종-agent)
