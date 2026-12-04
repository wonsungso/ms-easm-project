# 점검 항목별 확인 가이드 (System Evidence 41개)

[요약·실행 절차](../README.md#점검-항목-system-evidence-41개) | [평가 규칙](api-notes.md#평가-규칙)

충족률 = 충족 분자 / 측정 분모. 조회 실패·빈 분모는 `null`이며 구성·기록을 실행 성공·정책 승인으로 해석하지 않습니다. 실제 규칙·임계값은 [criteria.yaml](../config/criteria.yaml)이 기준입니다.

### 수동 확인 공통 원칙

- `2c_수집 매트릭스`에서 항목 코드와 플랫폼을 찾습니다. `X`는 대상이지만 조회 못 함, `미대상`은 범위 밖 또는 적용 대상 없음, `○`는 자동 조회입니다. `○`가 충족을 뜻하지는 않습니다.
- 승인된 읽기 권한으로 같은 모집단·기간을 확인합니다. 확인일(KST), 코드, 플랫폼, 대상 범위, 분자·분모와 근거를 기록합니다. 화면 미표시·권한 부족을 0으로 기록하지 않습니다.
- 같은 판정 조건으로 확인하고 수동 반영을 승인받은 경우에만 매트릭스에 `△`, `3_SE 판정` J열에 승인된 점수를 입력합니다. API 원천은 수정하지 않습니다. 다른 제품의 유사 통제는 참고로만 기록하고 `미대상`을 유지합니다.
- **화면 읽는 법:** 항목마다 전용 이미지 1장을 제공합니다. 빨간 네모는 해당 항목의 메뉴 또는 조회 위치만 표시합니다. 같은 포털 화면을 사용하더라도 필요한 부분만 잘라 표시했습니다. **진입 화면**이나 **참고 화면**은 필드값 자체를 보여주지 않으므로 해당 읽기 원천에서 별도로 확인합니다. 예시 화면은 현재 환경의 증적이 아닙니다. [공식 이미지 출처](portal/NOTICE.md).
- **Excel과 대조:** 각 항목의 **확인 절차 (Excel I열)** 표는 `2_SE 원천데이터`의 다섯 플랫폼별 안내와 같습니다. 정적 확인 경로이므로 실행별 적용 여부·수집 결과는 `2c_수집 매트릭스`를 따릅니다. 스크린샷은 캡처한 플랫폼의 화면만 보여줍니다.
- **이기종 원본과 등록부 구분:** [Connected platforms](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)의 동기화 목록과 [Bedrock·Snowflake 원본 상세](#dp-sy-20)를 대조합니다. 원본 설정과 관측값은 등록부의 상태·30일 집계나 Azure 구독 통제를 대신하지 않습니다.
- 포털에서 조회만 합니다. 생성·게시·평가 실행·설정 저장은 하지 않습니다. 새 캡처에 클릭 위치를 표시하고 계정·테넌트·리소스 식별자, 비밀과 본문은 가립니다.
- **ChatGPT Enterprise·Claude Enterprise:** 자동 수집 범위 밖입니다. ChatGPT의 **Workspace settings → [GPTs](https://help.openai.com/en/articles/8555535) / Analytics**, Claude의 [Analytics](https://support.claude.com/en/articles/12883420-view-usage-analytics-for-team-and-enterprise-plans)·[감사 로그](https://support.claude.com/en/articles/9970975-access-audit-logs)는 별도 참고로만 사용합니다.

### 포털 바로가기와 Agent 상세 진입

- **Snowflake:** [Snowsight 로그인](https://app.snowflake.com/) → 대상 계정과 승인된 역할 선택 → 왼쪽 **AI → Agent Studio → Agents** → 목록에서 Agent 이름 선택. 화면에 따라 왼쪽 메뉴가 **AI & ML → Agents**로 표시됩니다. 상세 화면에 들어온 뒤 상단에서 **Configuration**, **Evaluations**, **Observability** 등 항목에 필요한 탭을 선택합니다. [상세 화면 예시](portal/imgs/snowflake-agent-configuration.png) · [공식 조회 절차](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-manage)
- **Amazon Bedrock Agents Classic:** [Amazon Bedrock 콘솔](https://console.aws.amazon.com/bedrock/) → 오른쪽 위에서 대상 리전 선택 → 왼쪽 **Build → Agents (classic)** 또는 **Agents** → 목록에서 Agent 이름 선택. 상세 화면에서 Agent 설정·버전·별칭을 조회합니다. [공식 조회 절차](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-view.html)
- **Amazon Bedrock AgentCore:** [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/) → 오른쪽 위에서 대상 리전 선택 → 왼쪽 **Agents** → 대상 Agent 선택. 설정은 **Configuration**, 기존 관측 기록은 **Observability**에서 봅니다. 클래식 Agent 목록과는 다른 화면입니다. [상세 화면 예시](portal/imgs/bedrock-agentcore-configuration.png)
- **Agent 365:** [Microsoft 365 관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents**에서 대상을 찾습니다.
- **Copilot Studio:** [Copilot Studio](https://copilotstudio.microsoft.com/) → 환경 선택 → **Agents**에서 대상을 찾습니다.
- **Agent Builder:** [Microsoft 365 Copilot](https://m365.cloud.microsoft/chat) → **Agent Builder**에서 대상을 찾습니다.
- **MS Foundry:** [MS Foundry](https://ai.azure.com/) → 프로젝트 선택 → **Agents**에서 대상을 찾습니다.
- **Azure 리소스:** [Azure Portal](https://portal.azure.com/)에서 대상 리소스의 설정을 확인합니다.
- **Power Platform 환경:** [Power Platform 관리 센터](https://admin.powerplatform.microsoft.com/)에서 환경과 데이터 정책을 확인합니다.
- **Microsoft Entra:** [Microsoft Entra 관리 센터](https://entra.microsoft.com/)에서 Agent ID·청사진과 조건부 액세스 정책을 확인합니다.
- **등록부와 원본은 별개:** 항목 표의 Bedrock·Snowflake 링크는 원본 포털을 엽니다. 확인 절차가 **Agent 365 Graph**로 표시된 항목은 [Microsoft 365 관리 센터의 연결 목록](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)에서 대상을 찾고 [Graph 읽기 안내](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에 따라 등록부 값을 확인합니다. 원본 포털의 화면은 대조용입니다.
- 목록에 대상이 없다면 계정·역할(Snowflake), 계정·리전·Agent 유형(AWS)부터 확인합니다. 조회를 위해 새 Agent를 만들거나 설정을 저장하지 않습니다.

<a id="dm-sy-01"></a>
## DM-SY-01 Agent 관리 인벤토리 등록·기본정보 완전성

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → ID·플랫폼·생성 시각 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → ID·플랫폼·생성 시각 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → ID·플랫폼·생성 시각 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → ID·플랫폼·생성 시각 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → ID·플랫폼·생성 시각 |

- **확인:** [Microsoft 365 관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 Agent → Details**. 목록의 플랫폼과 상세의 생성 시각을 대조합니다. 중앙 등록 ID는 Graph 목록·상세에서 확인합니다. 원본 플랫폼 목록은 등록부를 대신하지 않습니다.

![DM-SY-01 전용 확인 화면](portal/imgs/checklist/DM-SY-01.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 등록 ID·플랫폼·생성 시각이 확인된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog의 id·platform·createdDateTime |
| 한계 | 등록부 관리 범위이며 원본 플랫폼 전체 Agent 수·실행 성공을 뜻하지 않음 |

<a id="dm-sy-02"></a>
## DM-SY-02 연결 원본 생성 시각 기록

- **수집도구 메뉴:** Agent 365 Graph → 등록 패키지 상세 → Bedrock·Snowflake 연결 정의

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 원본 생성 시각 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 원본 생성 시각 |

- **Snowflake**
  1. [Snowsight](https://app.snowflake.com/)에 로그인한 뒤 **AI → Agent Studio → Agents**에서 해당 Cortex Agent 이름을 선택합니다.
  2. 상세 화면에서 **Configuration** 탭을 열고, Agent 이름 아래의 **Last updated** 오른쪽 **ⓘ**에 마우스를 올립니다. [전체 화면에서 위치 보기](portal/imgs/snowflake-agent-configuration.png)
  3. 도움말의 **Created on**을 확인합니다. 화면에 바로 보이는 **Last updated**는 [DP-SY-23](#dp-sy-23)의 수정 시각입니다.
- **Amazon Bedrock**
  1. 클래식 Agent는 [Bedrock 콘솔](https://console.aws.amazon.com/bedrock/) → 대상 리전 → **Agents (classic) → Agent 이름**을 선택합니다. 상세에 생성 시각이 표시되지 않으면 승인된 [GetAgent](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent_GetAgent.html) 조회에서 원본 시각을 확인합니다.
  2. AgentCore는 [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/) → 대상 리전 → **Agents → 대상 Agent → Configuration**으로 들어갑니다. **Version details → Created date**는 선택한 버전의 생성 시각이므로 Agent 원본 생성 시각으로 기록하지 않습니다. 원본 시각이 화면에 없다면 해당 원본의 승인된 읽기 API를 확인합니다.
- **대조:** 두 원본에서 찾은 생성 시각을 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 연결 정의 `CreatedDateTime`과 대조합니다.

![DM-SY-02 전용 확인 화면](portal/imgs/checklist/DM-SY-02.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 유효한 원본 생성 시각이 기록된 외부 연결 Agent 패키지 수 |
| 측정 분모 | Agent 365에 등록된 Bedrock·Snowflake Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 연결 정의 CreatedDateTime |
| 한계 | 외부 연결 정의의 원본 생성 시각 기록만 확인. 등록 시각이나 생성 요청 승인 아님 |

<a id="dm-sy-03"></a>
## DM-SY-03 등록 패키지 업무 분류 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 업무 분류 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 업무 분류 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 업무 분류 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 업무 분류 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 업무 분류 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**. 분류가 화면에 없으면 [패키지 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 `categories`를 읽습니다. 미표시는 빈 배열이 아닙니다.

![DM-SY-03 전용 확인 화면](portal/imgs/checklist/DM-SY-03.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 분류가 1개 이상 기록된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 categories 항목 수 |
| 한계 | API가 반환한 분류 기록만 확인. 빈 배열은 0개이며 누락과 다름. 업무 목적·분류 적정성은 확인하지 않음 |

<a id="dm-sy-04"></a>
## DM-SY-04 등록 Agent 표시 이름 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 표시 이름 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 표시 이름 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 표시 이름 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 표시 이름 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 표시 이름 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**. 목록·상세의 표시 이름을 등록 패키지 `displayName`과 대조합니다. 원본 제품 이름과 구분합니다.

![DM-SY-04 전용 확인 화면](portal/imgs/checklist/DM-SY-04.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 공백이 아닌 표시 이름이 기록된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 목록의 displayName |
| 한계 | 표시 이름 기록만 확인. 이름 규칙 준수나 업무 정의의 완전성을 뜻하지 않음 |

<a id="ds-sy-05"></a>
## DS-SY-05 데이터 정책(DLP) 적용 환경

- **수집도구 메뉴:** Power Platform 관리 센터 → Manage → Environments / Security → Data and privacy → Data policy

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://admin.powerplatform.microsoft.com/) | Power Platform → Environments / Security → Data policy |
| [Agent Builder](https://admin.powerplatform.microsoft.com/) | Power Platform → Environments / Security → Data policy |
| MS Foundry | 미대상 - Power Platform 환경 기준 |
| Amazon Bedrock | 미대상 - Power Platform 환경 기준 |
| Snowflake | 미대상 - Power Platform 환경 기준 |

- **확인:** [Power Platform 관리 센터](https://admin.powerplatform.microsoft.com/) → **Manage → Environments**에서 분모 확인. **Security → Data and privacy → Data policy**에서 **Applied to**를 보고, 일부 환경 정책은 포함·제외 목록을 대조합니다. 중복 환경은 한 번만 셉니다. [공식 환경 범위 절차](https://learn.microsoft.com/ko-kr/power-platform/admin/prevent-data-loss).

![DS-SY-05 전용 확인 화면](portal/imgs/checklist/DS-SY-05.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 데이터 정책(DLP)이 적용된 환경 수 |
| 측정 분모 | 관리자에게 보이는 Power Platform 환경 수 |
| 확인 근거 | 관리자 환경·DLP API의 AllEnvironments·OnlyEnvironments·ExceptEnvironments와 대상 ID |
| 한계 | 적용 범위만 확인. 커넥터 분류·차단 효과·정책 승인 아님 |

<a id="ds-sy-06"></a>
## DS-SY-06 Agent 등록 출처·플랫폼 유형 식별

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록 출처·유형 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록 출처·유형 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록 출처·유형 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 등록 출처·유형·연결 정의 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 등록 출처·유형·연결 정의 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**. 표시된 호스트·등록 경로를 확인하고 [Graph 패키지 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 플랫폼·유형 및 연결 공급자·원본 저장소와 대조합니다. 이름만 보고 분류하지 않습니다.

![DS-SY-06 전용 확인 화면](portal/imgs/checklist/DS-SY-06.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼·패키지 유형과 적용 가능한 연결 공급자·원본 저장소가 확인된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | catalog platform·type 및 이기종 연결 정의의 등록 유형·공급자·원본 저장소 |
| 한계 | 등록 출처 기록이며 Entra 청사진·공급자 신뢰성·정책 승인의 증거가 아님 |

<a id="ds-sy-07"></a>
## DS-SY-07 플랫폼별 모델·오케스트레이션 구성

- **수집도구 메뉴:** Foundry → Models → Deployments / Copilot Studio → Settings / Agent 365 Graph → Bedrock 모델

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | Agents → 대상 → 모델·오케스트레이션 설정 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Copilot 인벤토리 API → 모델·오케스트레이션 |
| [MS Foundry](https://ai.azure.com/) | Foundry → Models → Deployments → 모델·버전 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock-agentcore/) | AgentCore → Configuration → Model / 등록부 연결 모델 |
| Snowflake | 미대상 - Snowflake 모델은 이 항목 분모 밖 |

- **Foundry:** [Foundry](https://ai.azure.com/) → 프로젝트 → **Models → Deployments**에서 모델·버전 확인.
- **Copilot Studio:** [Copilot Studio Settings](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/settings-overview)에서 모델·오케스트레이션을 확인합니다.
- **Amazon Bedrock:** [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/) → **Agents → 대상 → Configuration → Model**에서 원본 모델을 대조합니다.
- **Snowflake:** 모델은 이 항목의 분모 밖입니다.

![DS-SY-07 전용 확인 화면](portal/imgs/checklist/DS-SY-07.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 모델 구성 정보가 확인된 대상 수 |
| 측정 분모 | Azure 모델 배포·Copilot Agent 및 Bedrock 등록 패키지 수 |
| 확인 근거 | Azure 모델 배포 구성·Copilot model/orchestration·Agent 365 Bedrock 정의 SourceIds.mac.modelInfo |
| 한계 | Copilot은 모델 레이블·오케스트레이션, Bedrock은 Agent 365 정의의 mac.modelInfo만 확인. 실제 모델 버전·정책 승인·퇴역 대응 아님 |

<a id="ds-sy-08"></a>
## DS-SY-08 플랫폼별 접근 범위 구성

- **수집도구 메뉴:** Azure Portal → AI 계정 → Networking / Copilot Studio → Settings / Agent 365 Graph → 연결 상세

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | Agents → 대상 → Settings → Security → Authentication / Share |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Microsoft 365 Copilot → 대상 → Share / 인증은 인벤토리 API |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Foundry 계정 → Networking → 인바운드 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 허용 대상·차단 여부 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 허용 대상·차단 여부 |

- **Copilot Studio:** [인증 설정](https://learn.microsoft.com/en-us/microsoft-copilot-studio/configuration-end-user-authentication)에서 인증 방식, **Share**에서 조직 전체 공유 여부를 확인합니다.
- **Agent Builder:** [Agent Builder 공유 안내](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/agent-builder-share-manage-agents)를 따라 **Share**에서 대상 범위를 확인합니다. 인증 방식은 Copilot 인벤토리의 `authentication`, 전체 공유 여부는 `sharedWithViewers.entireTenant`를 대조합니다. Copilot Studio의 **Security → Authentication** 메뉴와 동일하다고 가정하지 않습니다.
- **MS Foundry:** [Azure Portal](https://portal.azure.com/)의 대상 계정 **Networking**에서 공개 네트워크 액세스 및 인바운드 제한을 확인합니다. 아래 스크린샷은 이 경로만 보여줍니다.
- **Amazon Bedrock:** [Graph 연결 패키지 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 Bedrock 패키지의 `availableTo`와 `isBlocked`가 명시됐는지 확인합니다. AWS IAM 설정은 대체 근거가 아닙니다.
- **Snowflake:** [Graph 연결 패키지 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 Snowflake 패키지의 두 필드를 확인합니다. Snowsight의 역할 설정은 대체 근거가 아닙니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 접근 범위 조건을 충족한 대상 수 |
| 측정 분모 | AI 계정·Copilot Agent 및 외부 동기화 패키지 수 |
| 확인 근거 | Azure 비공개 인바운드·접근 제한, Copilot authentication·sharedWithViewers.entireTenant, 외부 Agent 365 availableTo·isBlocked의 명시적 구성 기록 |
| 한계 | Copilot 인증·전체 공유 제한, 이기종 접근·차단 기록을 각각 확인. 원본 IAM·격리·공유 승인 아님 |

![DS-SY-08 MS Foundry 전용 화면 - Azure AI 계정 Networking 인바운드 설정](portal/imgs/checklist/DS-SY-08.png)

<a id="ds-sy-09"></a>
## DS-SY-09 도구 승인·사용자 동의 구성

- **수집도구 메뉴:** Foundry·Copilot Studio → Agents → 대상 → Tools

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | Agents → 대상 → Tools → 활성 커넥터 사용자 동의 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | 인벤토리 API → 활성 커넥터가 있을 때만 사용자 동의 |
| [MS Foundry](https://ai.azure.com/) | Foundry → Agents → 대상 → Tools → MCP 승인 |
| Amazon Bedrock | 미대상 - Foundry MCP·Copilot 커넥터 기준 |
| Snowflake | 미대상 - Foundry MCP·Copilot 커넥터 기준 |

- **MS Foundry:** [Foundry](https://ai.azure.com/) → 프로젝트 → **Agents → 대상 → Tools**에서 MCP 승인을 확인합니다.
- **Copilot Studio:** [Copilot Studio](https://copilotstudio.microsoft.com/) → **Agents → 대상 → Tools**에서 활성 커넥터 작업의 사용자 동의를 확인합니다.
- **기록 시 주의:** 도구가 없는 경우와 타 제품의 유사 제어는 별도로 기록합니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 승인·동의 조건을 충족한 도구 수 |
| 측정 분모 | MCP 도구 및 활성 Copilot 커넥터 작업 수 |
| 확인 근거 | Azure MCP require_approval=always 및 Copilot 커넥터 requiresEndUserConsent |
| 한계 | 사용자 동의는 실행별 사람 승인과 다름. 비활성·함수·내장 도구 제외. 200개 제한·건수 불일치는 보류 |

![DS-SY-09 전용 확인 화면](portal/imgs/checklist/DS-SY-09.png)

<a id="ds-sy-10"></a>
## DS-SY-10 외부 도구·Agent HTTPS 연결 구성

- **수집도구 메뉴:** Foundry → Agents → 대상 → Tools / Agent 365 Graph → Snowflake endpoint

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Foundry 도구·Snowflake endpoint 기준 |
| Agent Builder | 미대상 - Foundry 도구·Snowflake endpoint 기준 |
| [MS Foundry](https://ai.azure.com/) | Foundry → Agents → 대상 → Tools → 외부 URL |
| Amazon Bedrock | 미대상 - 이 항목의 연결 endpoint는 Snowflake만 포함 |
| [Snowflake](https://app.snowflake.com/) | Snowsight → Agent Studio → 대상 → API endpoint / 연결 정의 대조 |

- **MS Foundry:** [Foundry](https://ai.azure.com/) → 프로젝트 → **Agents → 대상 → Tools**에서 외부 도구 주소를 확인합니다.
- **Snowflake:** [Snowsight](https://app.snowflake.com/) → **AI → Agent Studio → Agents → 대상 → API endpoint**에서 원본 주소를 확인하고 Agent 365 연결 정의와 대조합니다.
- **기록 시 주의:** URL은 촬영하지 말고 HTTPS 사용 여부와 주소 내 인증정보 포함 여부만 기록합니다.

![DS-SY-10 전용 확인 화면](portal/imgs/checklist/DS-SY-10.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 유효한 HTTPS·인증정보 없음이 확인된 외부 도구·Agent URL 수 |
| 측정 분모 | 명시적 외부 도구 URL 및 Snowflake Agent endpoint 수 |
| 확인 근거 | 도구 server_url·url 또는 Agent 365 정의의 AgentEndpoints.EndpointUrl. 경로·인증값·URL 원문 미저장 |
| 한계 | 엔드포인트 업무 승인·상대 서버 신뢰·인증 성공을 뜻하지 않음 |

<a id="ds-sy-11"></a>
## DS-SY-11 이기종 원본 실행 유형·엔진 식별

- **수집도구 메뉴:** Agent 365 Graph → 등록 패키지 상세 → Bedrock·Snowflake 연결 정의

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 원본 실행 유형 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 원본 엔진 ID |

- **Amazon Bedrock:** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/) → 리전 → **Agents → 대상**의 **Type**을 확인합니다.
- **Snowflake:** [Graph 연결 정의](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 엔진 식별자를 확인합니다. Snowsight 모델 이름으로 추정하지 않습니다.

![DS-SY-11 전용 확인 화면](portal/imgs/checklist/DS-SY-11.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | Bedrock 실행 유형 또는 Snowflake 엔진 식별자가 기록된 외부 연결 Agent 패키지 수 |
| 측정 분모 | Agent 365에 등록된 Bedrock·Snowflake Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 mac.agentSubType 또는 mac.engineId SHA-256 |
| 한계 | 연결 정의에 남은 실행 유형·엔진 기록만 확인. 엔진 구성·실행 성공을 뜻하지 않음 |

<a id="bi-sy-12"></a>
## BI-SY-12 Agent 등록·게시·배포 상태 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 배포 상태 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 배포 상태 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 배포 상태 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 배포 상태·연결 정의 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 배포 상태·연결 정의 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**. 등록 여부, 배포 상태, 외부 원본 게시 상태를 구분합니다. 화면에 없는 상태는 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 확인합니다.

![BI-SY-12 전용 확인 화면](portal/imgs/checklist/BI-SY-12.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 적용 가능한 원본 게시 상태 또는 등록부 배포 상태가 명시된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | 이기종 PublishedStatus 또는 MS 패키지 deployedTo |
| 한계 | Published·Draft·미배포 등 상태 기록의 완전성. 원본 관리형 환경·배포 승인·실행 성공과 다름 |

<a id="bi-sy-13"></a>
## BI-SY-13 플랫폼별 완료 평가 실행 기록

- **수집도구 메뉴:** Foundry → Evaluations / Copilot Studio → 기존 평가 기록

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | Agents → 대상 → 기존 Evaluations / 완료 상태 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | 평가 API 대상 하니스·승인 화면 증적만 확인 / 없으면 미대상 |
| [MS Foundry](https://ai.azure.com/) | Foundry → 프로젝트 → Evaluations → 완료 실행 |
| Amazon Bedrock | 미대상 - Bedrock 자체 평가는 참고 |
| Snowflake | 미대상 - Snowsight Evaluations는 참고 |

- **MS Foundry:** [Foundry](https://ai.azure.com/) → 프로젝트 → **Evaluations**에서 기존 실행 상태를 확인합니다.
- **Copilot Studio:** [Copilot Studio](https://copilotstudio.microsoft.com/)에서 평가 대상 Agent의 기존 평가 기록을 확인합니다.
- **Snowflake:** [Snowflake Evaluations](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-evaluations)는 별도 참고입니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 완료된 평가 실행을 보유한 대상 수 |
| 측정 분모 | Foundry 프로젝트 및 평가 기록 확인 대상 Copilot Agent 수 |
| 확인 근거 | Foundry 평가 완료 상태, Copilot 공식 기존 평가 GET의 Completed·endTime 또는 승인된 실제 검토 화면의 No evaluation run |
| 한계 | Standard 기본, 다른 하니스는 직접 증적 필요. 성공한 빈 목록은 0건·실패는 미확인. 새 평가 실행·품질 통과·배포 전 평가 증명 아님 |

![BI-SY-13 전용 확인 화면](portal/imgs/checklist/BI-SY-13.png)

<a id="bi-sy-14"></a>
## BI-SY-14 Agent 관리자 사용 차단 상태 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 관리자 차단 여부 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 관리자 차단 여부 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 관리자 차단 여부 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 관리자 차단 여부 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 관리자 차단 여부 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상**에서 관리자 차단 상태를 조회합니다. 화면에 명시되지 않으면 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 차단 필드를 확인합니다. **Block**을 누르거나 사용자 목록에서 숨겨졌다는 이유로 차단을 추정하지 않습니다.

![BI-SY-14 전용 확인 화면](portal/imgs/checklist/BI-SY-14.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 관리자 사용 차단 여부가 명시된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | catalog isBlocked |
| 한계 | true·false 상태 기록만 확인. 보안 평가·취약점·네이티브 플랫폼 접근 차단의 실효성은 별도 |

<a id="bi-sy-15"></a>
## BI-SY-15 콘텐츠 필터 정책 연결

- **수집도구 메뉴:** Foundry → Guardrails / Models → Deployments

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Foundry 모델 배포 기준 |
| Agent Builder | 미대상 - Foundry 모델 배포 기준 |
| [MS Foundry](https://ai.azure.com/) | Foundry → Models → Deployments → 필터 연결 / Guardrails 대조 |
| Amazon Bedrock | 미대상 - Foundry 모델 배포 기준 |
| Snowflake | 미대상 - Foundry 모델 배포 기준 |

- **확인:** [Foundry](https://ai.azure.com/) → 프로젝트 → **Guardrails**에서 필터 정책을 찾고, 모델 **Deployments**에서 대상 배포에 활성 정책이 연결됐는지 대조합니다. 정책 목록만으로 연결 여부를 판단하지 않습니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 활성 필터 정책이 연결된 배포 수 |
| 측정 분모 | 모델 배포 수 |
| 확인 근거 | deployments.raiPolicyName과 accounts/raiPolicies의 name·contentFilters.enabled 대조 |
| 한계 | 필터 실제 차단 효과·강도 승인을 뜻하지 않음 |

![BI-SY-15 전용 확인 화면](portal/imgs/checklist/BI-SY-15.png)

<a id="bi-sy-16"></a>
## BI-SY-16 플랫폼별 Agent 버전·게시 기록

- **수집도구 메뉴:** Foundry → Agent 버전 / Copilot Studio → 게시 기록 / Agent 365 Graph → 연결 버전

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | Agents → 대상 → 마지막 게시 기록 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Copilot 인벤토리 API → 마지막 게시 기록 |
| [MS Foundry](https://ai.azure.com/) | Foundry → Agents → 대상 → 버전 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 등록 버전 / AgentCore 버전은 참고 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 등록 버전 / Snowsight 버전 이력은 참고 |

- **MS Foundry:** [Foundry](https://ai.azure.com/)에서 Agent 버전을 확인합니다.
- **Copilot Studio:** [Copilot Studio](https://copilotstudio.microsoft.com/)에서 마지막 게시 기록을 확인합니다.
- **Bedrock 원본 대조:** [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/)에서 대상 리전을 선택하고 **Agents → 대상 Agent → Configuration**을 엽니다. **Versioned configurations**의 버전 선택 목록과 **Version details**를 확인합니다. [클래식 콘솔](https://console.aws.amazon.com/bedrock/)에서는 **Agents (classic) → 대상 Agent**의 버전·별칭 목록을 봅니다.
- **Snowflake 원본 대조:** [Snowsight](https://app.snowflake.com/)에서 **AI → Agent Studio → Agents → 대상 Agent**를 엽니다. 오른쪽 위의 **시계 모양 버전 이력** 아이콘을 선택해 버전을 확인합니다. 원본 버전은 Agent 365 등록 버전이나 게시 요청 승인을 대신하지 않습니다.

![BI-SY-16 전용 확인 화면](portal/imgs/checklist/BI-SY-16.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 버전·게시 기록을 보유한 대상 수 |
| 측정 분모 | Foundry Agent·Copilot Agent 및 외부 동기화 패키지 수 |
| 확인 근거 | Foundry Agent version, Copilot lastPublishedAt, 외부 Agent 365 패키지 version |
| 한계 | 패키지 버전·Copilot 게시 시각의 존재만 확인. 원본 코드·모델 버전·운영 배포·승인·롤백 아님 |

<a id="bi-sy-17"></a>
## BI-SY-17 Agent 설명·실행 지침 메타데이터 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 설명 기록 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 설명 기록 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 설명 기록 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 설명 기록·연결 정의 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 설명 기록·연결 정의 |

- **Agent 365:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**에서 설명을 확인합니다.
- **Snowflake:** [Snowsight](https://app.snowflake.com/) → **AI → Agent Studio → Agents → 대상 → Configuration → General / Instructions**에서 원본을 대조합니다.
- **기록 시 주의:** 본문은 남기지 않고 존재 여부만 기록합니다.

![BI-SY-17 전용 확인 화면](portal/imgs/checklist/BI-SY-17.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 설명 또는 적용 가능한 원본 실행 지침이 비어 있지 않은 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | MS shortDescription 존재 여부 또는 이기종 Instructions 존재 여부만 선별 저장 |
| 한계 | 존재 여부만 저장. 지침 품질·안전성·승인 아님. 소유자는 OE-SY-24에서 평가 |

<a id="bi-sy-18"></a>
## BI-SY-18 Agent 조직 배포 범위 구성 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 조직 배포 범위 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 조직 배포 범위 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 조직 배포 범위 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 조직 배포 범위 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 조직 배포 범위 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상**에서 배포 상세를 확인합니다. 전체 또는 일부, 일부인 경우 대상 기록을 대조합니다. [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에만 나타나는 값은 포털 공유 목록으로 대체하지 않습니다.

![BI-SY-18 전용 확인 화면](portal/imgs/checklist/BI-SY-18.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 배포 범위와 일부 배포 시 대상 기록이 일관된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | catalog deployedTo·acquireUsersAndGroups 건수 |
| 한계 | acquiredForNone도 명시된 구성. Azure Policy 준수·원본 AWS 또는 Snowflake 배포·사용량으로 해석하지 않음 |

<a id="bi-sy-19"></a>
## BI-SY-19 등록 Agent 정의 상세 조회 범위

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 패키지 정의 상세 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 패키지 정의 상세 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 패키지 정의 상세 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 패키지 정의 상세 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 패키지 정의 상세 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**에서 이름·유형·버전을 확인합니다. 허용 범위와 조회 완료 여부는 [Graph 패키지 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 대조합니다.

![BI-SY-19 전용 확인 화면](portal/imgs/checklist/BI-SY-19.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 상세 조회를 완료하고 표시 이름·요소 종류·허용 대상·버전을 확인한 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | 상세 조회 완료 상태와 displayName·elementTypes·availableTo·version의 안전한 투영 |
| 한계 | 안전한 기본 메타데이터 조회 범위만 확인. 정의 원문·평가·실행 동작은 검사하지 않음 |

<a id="dp-sy-20"></a>
## DP-SY-20 플랫폼별 Agent ID·청사진·원본 연결

- **수집도구 메뉴:** Entra → Agents → Agent identities / Agent blueprints / Agent 365 Graph → 원본 연결

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 인벤토리 Agent ID → Entra → Agent identities·청사진 대조 |
| Agent Builder | 미대상 - Agent Builder 제품 ID는 Entra Agent ID 아님 |
| [MS Foundry](https://entra.microsoft.com/) | Entra → Agent identities·청사진 / Foundry 태그 대조 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 연결 ID·Bedrock 원본 ID |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 연결 ID·Snowflake 원본 ID |

- **Microsoft Entra:** [Entra 관리 센터](https://entra.microsoft.com/) → **Agents → Agent identities / Agent blueprints**에서 해당 신원과 청사진을 대조합니다.
- **Agent Builder:** 제품 ID는 Entra Agent ID가 아닙니다.
- **Amazon Bedrock:** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/)에서 Bedrock 원본 ID를 확인하고 Agent 365 연결 정의와 비교합니다.
- **Snowflake:** [Snowsight](https://app.snowflake.com/)에서 Snowflake 원본 ID를 확인하고 Agent 365 연결 정의와 비교합니다.

![DP-SY-20 전용 확인 화면](portal/imgs/checklist/DP-SY-20.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 청사진 또는 원본 Agent 연결 기록이 확인된 대상 수 |
| 측정 분모 | Azure·Copilot Studio Agent 및 외부 등록 패키지 수 |
| 확인 근거 | Azure·Copilot의 실제 청사진 연결 또는 Agent 365 정의의 SourceAgentId·SourceIds.ConnectionId 연결 기록 |
| 한계 | 외부 원본 연결은 Entra Agent ID·청사진·실행 인증 연결을 뜻하지 않음. Agent Builder 신원 필드 미적용은 제외 |

<a id="dp-sy-21"></a>
## DP-SY-21 연결 내 원본 Agent 중복 방지

- **수집도구 메뉴:** Agent 365 Graph → 등록 패키지 상세 → Bedrock·Snowflake 연결 정의

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 연결 ID·원본 ID 중복 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 연결 ID·원본 ID 중복 |

- **확인:** [Connected platforms](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform) → 제공자 → 연결 상세에서 대조 범위를 확인합니다. [Graph 연결 레코드](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 제공자·연결 ID·원본 Agent ID 조합별로 셉니다. 같은 이름을 중복으로 판정하지 않습니다.

![DP-SY-21 전용 확인 화면](portal/imgs/checklist/DP-SY-21.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 제공자·연결 ID·원본 Agent ID의 조합이 1회만 확인된 외부 연결 Agent 패키지 수 |
| 측정 분모 | Agent 365에 등록된 Bedrock·Snowflake Agent 패키지 수 |
| 확인 근거 | 패키지 플랫폼과 연결 정의 ConnectionId·SourceAgentId의 SHA-256 조합 |
| 한계 | 등록부에서 관측된 조합의 중복만 검사. 등록 차단 기능이나 원본 플랫폼 전체의 중복 방지를 증명하지 않음 |

<a id="dp-sy-22"></a>
## DP-SY-22 이기종 원본 게시 상태 기록

- **수집도구 메뉴:** Agent 365 Graph → 등록 패키지 상세 → Bedrock·Snowflake 연결 정의

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 원본 Published 상태 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 원본 Published 상태 |

- **확인:** [Connected platforms](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)에서 연결 대상을 찾고 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 연결 정의에서 `Published`를 확인합니다.
- **Amazon Bedrock 원본 대조:** [Bedrock 콘솔](https://console.aws.amazon.com/bedrock/) → 대상 리전 → **Agents (classic) → 대상 Agent → 별칭·버전**.
- **Snowflake 원본 대조:** [Snowsight](https://app.snowflake.com/) → **AI → Agent Studio → Agents → 대상 Agent → 오른쪽 위 시계 아이콘**.
- **기록 시 주의:** 자세한 진입 순서는 [BI-SY-16](#bi-sy-16)을 참고합니다. `DRAFT` 여부, AWS 활성 상태, **Publish** 버튼을 승인이나 등록부 `Published`로 해석하지 않습니다.

![DP-SY-22 전용 확인 화면](portal/imgs/checklist/DP-SY-22.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 연결 정의에 Published가 명시된 외부 연결 Agent 패키지 수 |
| 측정 분모 | Agent 365에 등록된 Bedrock·Snowflake Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 연결 정의 PublishedStatus |
| 한계 | Published만 충족, Draft·Unpublished는 미충족으로 집계. 게시 승인·실제 배포·실행을 뜻하지 않음 |

<a id="dp-sy-23"></a>
## DP-SY-23 연결 원본 수정 시각 기록

- **수집도구 메뉴:** Agent 365 Graph → 등록 패키지 상세 → Bedrock·Snowflake 연결 정의

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 원본 수정 시각 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 원본 수정 시각 |

- **Snowflake:** [Snowsight](https://app.snowflake.com/) → **AI → Agent Studio → Agents → 대상 Agent → Configuration**. Agent 이름 아래의 **Last updated**를 읽습니다. 옆 **ⓘ**에 표시되는 **Created on**은 생성 시각입니다.
- **Amazon Bedrock:** [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/) → 대상 리전 → **Agents → 대상 Agent → Configuration**. Agent 제목 아래 **Last Updated**를 연결 정의와 대조합니다. 선택한 버전의 생성 시각이나 Agent 365 동기화 시각과 구분합니다.

![DP-SY-23 전용 확인 화면](portal/imgs/checklist/DP-SY-23.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 유효한 원본 수정 시각이 기록된 외부 연결 Agent 패키지 수 |
| 측정 분모 | Agent 365에 등록된 Bedrock·Snowflake Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 연결 정의 LastModifiedDateTime |
| 한계 | 외부 연결 정의의 원본 수정 시각 기록만 확인. API 등록부 수정이나 게시 시각과 다름 |

<a id="oe-sy-24"></a>
## OE-SY-24 Agent 책임 주체 지정 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록 소유자 수 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록 소유자 수 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록 소유자 수 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 등록 소유자 수 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 등록 소유자 수 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**의 소유자 항목을 봅니다. [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 소유자 기록과 대조합니다. 작성자·외부 계정 관리자·IAM 역할로 대체하지 않습니다.

![OE-SY-24 전용 확인 화면](portal/imgs/checklist/OE-SY-24.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 소유자가 1개 이상 기록된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | catalog owners 건수 |
| 한계 | 명시적 소유자 0개는 미충족. 필드 미확인은 null. 재직·스폰서 지정·업무 책임 승인은 추론하지 않음 |

<a id="oe-sy-25"></a>
## OE-SY-25 Agent 허용·배포·공유 대상 구분

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 허용·배포·공유 대상 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 허용·배포·공유 대상 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 허용·배포·공유 대상 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 허용·배포·공유 대상 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 허용·배포·공유 대상 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상**의 관리·권한 탭으로 이동합니다. [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 허용·배포·공유 대상과 사용자·그룹 집계를 각각 대조합니다.

![OE-SY-25 전용 확인 화면](portal/imgs/checklist/OE-SY-25.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 허용·배포·공유 대상 건수와 사용자·그룹 구분이 확인된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | allowedUsersAndGroups·acquireUsersAndGroups·sharedWithUsersAndGroups의 최소화된 건수 |
| 한계 | 명시적 빈 목록과 미조회는 구분. 원본 IAM·Snowflake 역할·최소 권한 적정성으로 해석하지 않음 |

<a id="oe-sy-26"></a>
## OE-SY-26 Agent 중앙 등록부 변경 이력 추적

- **수집도구 메뉴:** Agent 365 Graph → 동일 테넌트의 등록부 API 스냅샷 2개 비교

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 동일 테넌트 스냅샷 2개 비교 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 동일 테넌트 스냅샷 2개 비교 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 동일 테넌트 스냅샷 2개 비교 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 동일 테넌트 스냅샷 2개 비교 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 동일 테넌트 스냅샷 2개 비교 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents**로 범위를 확인한 뒤, 같은 테넌트의 완료된 두 등록부 API 스냅샷을 비교합니다. [평가 규칙](api-notes.md#평가-규칙). 단일 화면은 두 시점의 증거가 아닙니다.

![OE-SY-26 전용 확인 화면](portal/imgs/checklist/OE-SY-26.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 동일 테넌트의 완료된 두 API 스냅샷 사이에서 비교된 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | 이전·현재 API 목록 증적과 등록·변경·목록 제외 비교 기록 |
| 한계 | 등록부 변경 이력이며 실행 로그·동기화 작업 감사 로그가 아님. 목록 제외는 원본 삭제 증거가 아님 |

<a id="oe-sy-27"></a>
## OE-SY-27 플랫폼별 인증·권한 구성

- **수집도구 메뉴:** Azure Portal → AI 계정 → Identity / IAM / Copilot Studio → Settings → 인증

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | Agents → 대상 → Settings → Security → Authentication |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Copilot 인벤토리 API → 인증 유형 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Foundry 계정 → Identity / IAM / 키 사용 설정 |
| Amazon Bedrock | 미대상 - AWS IAM은 참고 |
| Snowflake | 미대상 - Snowflake 인증·역할은 참고 |

- **Azure:** [Azure Portal](https://portal.azure.com/) → AI 계정 → **Identity**·**Access control (IAM)** 및 키 사용 설정을 확인합니다. 키 값은 열지 않습니다.
- **Copilot Studio:** [Copilot Studio 설정](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/settings-overview)에서 인증 방식을 확인합니다.
- **이기종 IAM:** 이 항목에서는 참고만 합니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 인증·권한 구성이 확인된 대상 수 |
| 측정 분모 | AI 계정 및 Copilot 인벤토리 Agent 수 |
| 확인 근거 | Azure 관리 ID(identity.principalId·type), 동일 구독 roleAssignments, disableLocalAuth 및 Copilot 인벤토리 authentication |
| 한계 | 플랫폼별 조건·단위가 다름. 타 구독·상속·데이터 평면 역할·로그인 성공 제외 |

![OE-SY-27 전용 확인 화면](portal/imgs/checklist/OE-SY-27.png)

<a id="oe-sy-28"></a>
## OE-SY-28 AI 리소스 활성 경보 범위

- **수집도구 메뉴:** Azure Portal → Monitor → Alerts → Alert rules

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Monitor → Alerts → Alert rules |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **Azure:** [Azure Portal](https://portal.azure.com/) → **Monitor → Alerts → Alert rules**. 승인 구독으로 필터링하고 활성 규칙의 범위에 포함된 AI 계정을 셉니다.
- **Amazon Bedrock:** AWS CloudWatch **Alarms**는 별도 참고입니다.
- **AWS 참고:** [CloudWatch 화면 예시](https://aws.amazon.com/blogs/mt/launching-amazon-cloudwatch-generative-ai-observability-preview/)와 [AgentCore 관측 절차](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-view.html)를 참고합니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 활성 경보 범위에 포함된 AI 계정 수 |
| 측정 분모 | AI 계정 수 |
| 확인 근거 | metricAlerts·scheduledQueryRules·activityLogAlerts의 enabled와 scopes를 실제 AI 리소스 ID에 대조 |
| 한계 | 경보 발생·SLO 충족·trace 유입을 뜻하지 않음 |

![OE-SY-28 전용 확인 화면](portal/imgs/checklist/OE-SY-28.png)

<a id="oe-sy-29"></a>
## OE-SY-29 AI 경보의 작업 그룹·수신자 연결

- **수집도구 메뉴:** Azure Portal → Monitor → Alerts → 대상 규칙 → Actions / Action groups

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Monitor → Alerts → 대상 규칙 → Actions |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → **Monitor → Alerts → Alert rules → 대상 규칙 → Actions**에서 작업 그룹을 확인합니다. **Action groups**에서 수신자 존재 여부를 확인하되 주소는 가립니다. 구성은 전송 성공의 증거가 아닙니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 작업 그룹·수신자가 연결된 경보 수 |
| 측정 분모 | AI 대상 경보 수 |
| 확인 근거 | 경보 actionGroupId·actionGroups와 email·SMS·webhook·armRole·Function·LogicApp·ITSM receivers |
| 한계 | 실제 전달 성공·온콜 대응 시간·복구 시험을 뜻하지 않음 |

![OE-SY-29 전용 확인 화면](portal/imgs/checklist/OE-SY-29.png)

<a id="oe-sy-30"></a>
## OE-SY-30 플랫폼별 지역·보존 구성 정보

- **수집도구 메뉴:** Azure Portal → AI 계정·Log Analytics / Power Platform → Manage → Environments / Agent 365 Graph → Bedrock 리전

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://admin.powerplatform.microsoft.com/) | Power Platform 관리 센터 → Manage → Environments → 지역 |
| [Agent Builder](https://admin.powerplatform.microsoft.com/) | Power Platform 관리 센터 → Manage → Environments → 지역 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Foundry 지역 / Log Analytics 보존 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 연결 리전 / AgentCore 상단 리전 대조 |
| Snowflake | 미대상 - Snowflake 리전·보존은 이 항목 분모 밖 |

- **Azure:** [Azure Portal](https://portal.azure.com/) → AI 계정 **Overview**와 연결된 Log Analytics 작업 영역에서 지역·보존을 확인합니다.
- **Power Platform:** [Power Platform 관리 센터](https://admin.powerplatform.microsoft.com/) → **Manage → Environments**에서 환경 지역을 확인합니다.
- **Bedrock:** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/)의 상단 리전을 연결 정의와 대조합니다. 콘솔 리전이 실제 모델 처리 지역이나 로그 보존 기간을 뜻하지 않습니다.

![OE-SY-30 전용 확인 화면](portal/imgs/checklist/OE-SY-30.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼별 지역·보존 정보 조건을 충족한 대상 수 |
| 측정 분모 | AI 계정·Copilot Agent 및 Bedrock 등록 패키지 수 |
| 확인 근거 | Azure 지역·workspace 보존·Copilot 관리자 환경 azureRegion·Agent 365 Bedrock 정의 SourceIds.mac.region |
| 한계 | Copilot은 관리 환경 지역, Bedrock은 Agent 365 정의의 mac.region만 확인. 실제 모델 처리 지역·로그 보존 준수·법적 삭제 아님 |

<a id="oe-sy-31"></a>
## OE-SY-31 조건부 접근의 명시적 Agent ID 대상 구성

- **수집도구 메뉴:** Entra → Conditional Access → Policies → 대상 정책 → Assignments

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://entra.microsoft.com/) | Entra → 조건부 액세스 → 기존 정책의 개별 Agent ID |
| Agent Builder | 미대상 - 개별 Entra Agent ID 없음 |
| [MS Foundry](https://entra.microsoft.com/) | Entra → 조건부 액세스 → 기존 정책의 개별 Agent ID |
| Amazon Bedrock | 미대상 - Microsoft Entra Agent ID 기준 |
| Snowflake | 미대상 - Microsoft Entra Agent ID 기준 |

- **확인:** [Entra 관리 센터](https://entra.microsoft.com/) → **Entra ID → Conditional Access → Policies → 기존 정책 → Assignments**. [개별 Agent 선택 화면](https://learn.microsoft.com/en-us/entra/identity/conditional-access/howto-target-agent-identities#assignments)을 참고해 사용 상태와 개별 ID를 확인합니다. 전체 Agent·청사진 대상이나 보고 전용은 같은 조건이 아닙니다.

![OE-SY-31 전용 확인 화면](portal/imgs/checklist/OE-SY-31.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 사용 설정된 정책에 명시적으로 포함된 Agent ID 수 |
| 측정 분모 | 정책 읽기에서 전체 목록이 확인된 대상 Agent ID 수 |
| 확인 근거 | 관리자 정책 읽기의 enabled 상태와 명시적 포함·제외 대상 ID |
| 한계 | enabled 정책의 명시적 대상 구성만 확인. 미확인 All·속성 필터는 보류하며 실제 토큰 집행을 증명하지 않음 |

<a id="oe-sy-32"></a>
## OE-SY-32 등록 Agent 30일 활성 사용자 집계 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 활성 사용자 집계 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 활성 사용자 집계 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 활성 사용자 집계 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 30일 활성 사용자 집계 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 30일 활성 사용자 집계 |

- **Agent 365:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**에서 대상을 확인한 뒤 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 Agent별 30일 집계 존재를 확인합니다.
- **Amazon Bedrock:** [AgentCore Observability](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-view.html)의 사용량은 별도 참고입니다.
- **Snowflake:** [Snowsight Observability](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-monitor#view-cortex-agent-logs-in-snowsight)의 사용량은 별도 참고입니다.

![OE-SY-32 전용 확인 화면](portal/imgs/checklist/OE-SY-32.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 30일 활성 사용자 집계값이 명시적으로 반환된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 activeUsers |
| 한계 | 0을 포함해 집계값의 반환 여부만 확인. 실제 사용자 활동 수준이나 감사 보존 정책을 뜻하지 않음 |

<a id="oe-sy-33"></a>
## OE-SY-33 등록 Agent 허용 대상 제한 설정

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 허용 대상 제한 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 허용 대상 제한 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 허용 대상 제한 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 허용 대상 제한 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 허용 대상 제한 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상**의 관리 상세에서 허용 범위를 확인합니다. [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 `allowedForSome`·`allowedForNone`을 대조합니다. 배포 상태나 공유 범위로 대신하지 않습니다.

![OE-SY-33 전용 확인 화면](portal/imgs/checklist/OE-SY-33.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 허용 대상이 allowedForSome 또는 allowedForNone인 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 목록의 availableTo |
| 한계 | 반환된 허용 대상 제한 구성만 확인. 대상 적정성이나 실제 접근 차단을 뜻하지 않음 |

<a id="oe-sy-34"></a>
## OE-SY-34 연결 원본 런타임·DB 범위 식별

- **수집도구 메뉴:** Agent 365 Graph → 등록 패키지 상세 → Bedrock·Snowflake 연결 정의

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 원본 런타임 ID |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 원본 DB·스키마 |

- **Amazon Bedrock:** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/) → 리전 → **Agents → 대상 → Configuration**에서 런타임인지 하네스인지 구분합니다. 하네스 ID와 런타임 ID는 다릅니다.
- **Snowflake:** [Snowsight](https://app.snowflake.com/) → **AI → Agent Studio → Agents → 대상** 상단에서 DB·스키마를 확인해 연결 정의와 대조합니다.

![OE-SY-34 전용 확인 화면](portal/imgs/checklist/OE-SY-34.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | Bedrock 런타임 ID 또는 Snowflake DB·스키마 ID가 확인된 외부 연결 Agent 패키지 수 |
| 측정 분모 | Agent 365에 등록된 Bedrock·Snowflake Agent 패키지 수 |
| 확인 근거 | mac.agentRuntimeId 또는 mac.snowflakeDatabase·mac.snowflakeSchema의 SHA-256 |
| 한계 | 연결 정의의 원본 리소스 식별 범위만 확인. 실제 런타임 상태나 DB 접근 권한을 뜻하지 않음 |

<a id="ot-sy-35"></a>
## OT-SY-35 Agent 등록정보 생성·갱신 시각 관리

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록부 생성·갱신 시각 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록부 생성·갱신 시각 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 등록부 생성·갱신 시각 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 등록부 생성·갱신 시각 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 등록부 생성·갱신 시각 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**의 **Created / Last updated**를 [Graph 등록부 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 대조합니다. 생성·수정·조회 시각의 순서를 확인하고 외부 원본 시각과 구분합니다.

![OT-SY-35 전용 확인 화면](portal/imgs/checklist/OT-SY-35.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 생성·최종 수정 시각이 순서에 맞고 API 관측 시각 이내인 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 Agent 패키지 수 |
| 확인 근거 | catalog createdDateTime·lastModifiedDateTime 및 Agent 365 수집 시각 |
| 한계 | 메타데이터 시각의 기록·일관성만 확인. 실제 사용량·마지막 실행·휴면·정기 동기화를 추론하지 않음 |

<a id="ot-sy-36"></a>
## OT-SY-36 AI 비용의 단일 Agent 귀속

- **수집도구 메뉴:** Azure Portal → Cost Management → Cost analysis

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Cost Management → Cost analysis |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → 승인 구독 → **Cost Management → Cost analysis**. 같은 기간·통화의 비용을 선택하고 인벤토리와 대조해 단일 Agent에 귀속되는 금액만 분자로 씁니다. 공유 비용이나 이기종 청구는 합산하지 않습니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 단일 Agent에 귀속 확인된 비용 금액 |
| 측정 분모 | 동일 통화의 양수 AI 비용 금액 |
| 확인 근거 | Cost Management Daily query의 ResourceId·UsageDate·Cost·Currency와 Agent/모델 ID 대조 |
| 한계 | 공유 모델 비용은 중복 배분하지 않으며 통화 혼재·음수 조정·분모 0은 산출하지 않음 |

![OT-SY-36 전용 확인 화면](portal/imgs/checklist/OT-SY-36.png)

<a id="ot-sy-37"></a>
## OT-SY-37 AI 민감 데이터 노출 점검 구성

- **수집도구 메뉴:** Azure Portal → Defender for Cloud → Environment settings → Defender plans

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Defender for Cloud → Environment settings → Defender plans |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → **Microsoft Defender for Cloud → Environment settings → 승인 구독 → Defender plans**. [AI 서비스 플랜](https://learn.microsoft.com/en-us/azure/defender-for-cloud/ai-onboarding), [Defender CSPM](https://learn.microsoft.com/en-us/azure/defender-for-cloud/tutorial-enable-cspm-plan), CSPM **Settings → Sensitive data discovery**를 각각 확인합니다. 실행 결과가 아니라 구성 확인입니다.

![OT-SY-37 전용 확인 화면](portal/imgs/checklist/OT-SY-37.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | AI 위협 방지·CSPM·민감 데이터 검색이 활성화된 구독 수 |
| 측정 분모 | 승인 구독 수 |
| 확인 근거 | Microsoft.Security pricings의 AI 플랜 pricingTier, CloudPosture 플랜 pricingTier와 SensitiveDataDiscovery 확장 isEnabled |
| 한계 | Defender 플랜·확장 구성만 확인. 실제 노출·조치·모든 AI 리소스 적용 범위 아님 |

<a id="ot-sy-38"></a>
## OT-SY-38 구독 예산·실제·예측 경보 구성

- **수집도구 메뉴:** Azure Portal → Cost Management → Budgets

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Cost Management → Budgets → 실제·예측 알림 |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → 승인 구독 → **Cost Management → Budgets → 대상 예산**. 금액·기간과 실제 지출·예측 지출 알림을 각각 확인합니다. 예산 목록만으로 알림 충족을 판단하지 않습니다.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 예산·경보가 구성된 구독 수 |
| 측정 분모 | 승인 구독 수 |
| 확인 근거 | budgets amount·category·timePeriod·filter와 활성 notifications의 thresholdType·threshold·수신자 존재 |
| 한계 | Agent별 예산이나 통보 후 자동 조치·실제 전달 성공을 뜻하지 않음 |

![OT-SY-38 전용 확인 화면](portal/imgs/checklist/OT-SY-38.png)

<a id="ot-sy-39"></a>
## OT-SY-39 등록 Agent 30일 세션 집계 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 세션 집계 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 세션 집계 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 세션 집계 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 30일 세션 집계 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 30일 세션 집계 |

- **Agent 365:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**로 대상을 확인하고 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)의 동일 30일 세션 집계를 봅니다.
- **Amazon Bedrock:** [AgentCore Sessions](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-view.html)는 별도 참고입니다.
- **Snowflake:** [Snowsight 스레드](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-monitor)는 별도 참고입니다.

![OT-SY-39 전용 확인 화면](portal/imgs/checklist/OT-SY-39.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 30일 세션 집계값이 명시적으로 반환된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 totalSessions |
| 한계 | 0을 포함해 집계값의 반환 여부만 확인. 세션 성과나 90일 전체 사용 이력을 뜻하지 않음 |

<a id="ot-sy-40"></a>
## OT-SY-40 등록 Agent 30일 예외 지표 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 예외 집계 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 예외 집계 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 예외 집계 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 30일 예외 집계 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 30일 예외 집계 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**로 대상을 확인한 뒤 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 30일 예외 집계가 명시됐는지 확인합니다. AWS·Snowflake 로그 미표시를 예외 0으로 보지 않습니다.

![OT-SY-40 전용 확인 화면](portal/imgs/checklist/OT-SY-40.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 30일 예외 지표값이 명시적으로 반환된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 exceptionRate |
| 한계 | 0을 포함해 지표값의 반환 여부만 확인. 예외 건수·비율의 단위나 성능·조치 상태를 추론하지 않음 |

<a id="ot-sy-41"></a>
## OT-SY-41 등록 Agent 30일 실행 시간 집계 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → Agents → All Agents → 대상 → Details / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 실행 시간 집계 |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 실행 시간 집계 |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | Agent 365 Graph → 30일 실행 시간 집계 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 30일 실행 시간 집계 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 30일 실행 시간 집계 |

- **확인:** [관리 센터](https://admin.cloud.microsoft/) → **Agents → All Agents → 대상 → Details**로 대상을 확인한 뒤 [Graph 상세](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api)에서 30일 실행 시간과 단위를 확인합니다. 세션 길이·요청 지연 시간·가동률로 대체하지 않습니다.

![OT-SY-41 전용 확인 화면](portal/imgs/checklist/OT-SY-41.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 30일 실행 시간 집계값이 명시적으로 반환된 Agent 패키지 수 |
| 측정 분모 | Agent 365에서 플랫폼이 식별된 등록 Agent 패키지 수 |
| 확인 근거 | Agent 365 catalog 상세의 totalRunTimeInHours |
| 한계 | 0을 포함해 집계값의 반환 여부만 확인. 실행 성능이나 Azure 청구 비용과는 별도 |
