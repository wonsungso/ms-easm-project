# 점검 항목별 확인 가이드 (System Evidence 41개)

[요약·실행 절차](../README.md#점검-항목-system-evidence-41개) | [평가 규칙](api-notes.md#평가-규칙)

- **산식:** `충족률 = 충족 분자 / 측정 분모`. 조회 실패·빈 분모는 `null` 유지. 실제 규칙·임계값은 [criteria.yaml](../config/criteria.yaml) 기준.

### 수동 확인 공통 원칙

- **대상 확인:** `2c_수집 매트릭스`에서 항목·플랫폼 확인 (`○` 자동 수집, `X` 수집 실패, `△` 수동 반영, `미대상` 범위 밖). `○`는 수집 완료이며 충족을 뜻하지 않음.
- **기록 기준:** 승인 읽기 권한으로 동일 모집단·기간 확인. 확인일(KST)·항목·플랫폼·분자·분모·근거 기록. 미표시·권한 부족을 `0`으로 기재 금지.
- **수동 반영:** 동일 판정 조건으로 승인된 경우만 매트릭스 `△`, `3_SE 판정` J열 점수 입력. API 원천 수정 금지. 타 제품 유사 통제는 참고만 기록하고 `미대상` 유지.
- **읽기 전용·보안:** 조회만 수행(생성·게시·평가 실행·저장 금지). 스크린샷의 빨간 네모(`#D40000`)는 확인 위치 표시. 계정·테넌트·리소스 ID·비밀 마스킹. [이미지 출처](portal/NOTICE.md).
- **Excel 대조:** 각 항목의 `확인 절차 (Excel I열)` 표는 `2_SE 원천데이터` 5개 플랫폼 안내와 동일. ChatGPT Enterprise([GPTs](https://help.openai.com/en/articles/8555535))·Claude Enterprise([Analytics](https://support.claude.com/en/articles/12883420-view-usage-analytics-for-team-and-enterprise-plans)·[감사 로그](https://support.claude.com/en/articles/9970975-access-audit-logs))는 자동 수집 범위 밖 참고용.

### 포털 바로가기와 Agent 상세 진입

| 포털 | 바로가기 | 주요 확인 경로 | 비고 |
| --- | --- | --- | --- |
| **Agent 365 (M365 관리 센터)** | [admin.cloud.microsoft](https://admin.cloud.microsoft/) | **에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry)** | 상세 탭: **세부 정보(Details)**·**사용자(Users)**·**활성(Activity)** / **도구(Tools)** / **설정(Settings) → 연결된 플랫폼(Connected platforms)** |
| **Amazon Bedrock AgentCore** | [Bedrock AgentCore](https://console.aws.amazon.com/bedrock-agentcore/) | 리전 선택 → **에이전트(Agents)** / **빌드(Build) → 런타임(Runtime)** → 대상 | **구성(Configuration)**·**관찰성(Observability)** 탭 ([예시](portal/imgs/bedrock-agentcore-configuration.png)) |
| **Amazon Bedrock Classic** | [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | 리전 선택 → **빌드(Build) → 에이전트(Agents)** → 대상 | 설정·버전·별칭 조회 ([공식 안내](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-view.html)) |
| **Snowflake (Snowsight)** | [app.snowflake.com](https://app.snowflake.com/) | 계정·역할 선택 → **AI → Agent Studio → Agents** → 대상 | **Configuration**·**Evaluations**·**Observability** 탭 ([예시](portal/imgs/snowflake-agent-configuration.png) · [공식 안내](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-manage)) |
| **Copilot Studio** | [copilotstudio.microsoft.com](https://copilotstudio.microsoft.com/) | 환경 선택 → **에이전트(Agents)** → 대상 | 모델·인증·공유·도구·게시·평가 확인 |
| **Agent Builder** | [m365.cloud.microsoft](https://m365.cloud.microsoft/chat) | **Agent Builder** → 대상 | 공유 범위 확인 (인증은 Copilot 인벤토리 API) |
| **MS Foundry** | [ai.azure.com](https://ai.azure.com/) | 프로젝트 선택 → **에이전트(Agents)** / **모델(Models)** / **평가(Evaluations)** / **가드레일(Guardrails)** | 모델 배포·필터·MCP 승인·버전·평가 실행 대조 |
| **Azure Portal** | [portal.azure.com](https://portal.azure.com/) | AI 계정(**네트워킹**·**ID**) / **모니터(Monitor)** / **Cost Management** / **Defender for Cloud** | 인바운드·경고·비용·예산·Defender 플랜 확인 |
| **Power Platform 관리 센터** | [admin.powerplatform.microsoft.com](https://admin.powerplatform.microsoft.com/) | **관리(Manage) → 환경(Environments)** / **보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy)** | 환경 지역 및 DLP 커넥터 정책 확인 |
| **Microsoft Entra 관리 센터** | [entra.microsoft.com](https://entra.microsoft.com/) | **에이전트(Agents) → 에이전트 ID·청사진** / **조건부 액세스(Conditional Access) → 정책(Policies)** | Agent ID·청사진·개별 조건부 액세스 확인 |

- **등록부 vs 원본:** `Agent 365 Graph` 항목은 [연결된 플랫폼(Connected platforms)](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform) 동기화 상태 및 [Graph API](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) 기준으로 판정. 원본 포털은 대조용.
- **대상 미노출 시:** 계정·역할(Snowflake), 계정·리전·Agent 유형(AWS) 먼저 점검.

<a id="dm-sy-01"></a>
## DM-SY-01 Agent 관리 인벤토리 등록·기본정보 완전성

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 레지스트리(Registry) / Graph (ID·플랫폼·생성 시각) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 레지스트리(Registry) / Graph (ID·플랫폼·생성 시각) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 레지스트리(Registry) / Graph (ID·플랫폼·생성 시각) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 레지스트리(Registry) / Graph (ID·플랫폼·생성 시각) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 레지스트리(Registry) / Graph (ID·플랫폼·생성 시각) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry)** → **합계(Total)** 카드 및 **이름·상태·플랫폼** 컬럼 확인. 대상 **세부 정보(Details)** 의 **만들어짐** 시각과 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `id`·`platform`·`createdDateTime` 대조.

![DM-SY-01 Microsoft 365 관리 센터 모든 에이전트(All agents) 레지스트리 합계·이름·상태·플랫폼 실화면](portal/imgs/checklist/DM-SY-01.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | ID·플랫폼·생성 시각이 모두 기록된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog의 id·platform·createdDateTime |
| 한계 | 등록부 관리 범위이며 원본 플랫폼 전체 Agent 수·실행 성공을 뜻하지 않음 |

<a id="dm-sy-02"></a>
## DM-SY-02 외부 연결 에이전트의 원본 플랫폼 생성 시각 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | AgentCore → 빌드(Build) → 런타임(Runtime) → 대상 → 구성(Configuration) / Graph (원본 생성 시각) |
| [Snowflake](https://app.snowflake.com/) | Snowsight → AI → Agent Studio → Agents → 대상 → Configuration / Graph (원본 생성 시각) |

- **Bedrock AgentCore:** [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/) → 리전 → **빌드(Build) → 런타임(Runtime)** → 대상 → **구성(Configuration)** → **마지막 업데이트** 및 **버전 세부 정보 → 생성 날짜** 확인 (원본 생성 시각은 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `CreatedDateTime` 대조).
- **Snowflake:** [Snowsight](https://app.snowflake.com/) → **AI → Agent Studio → Agents** → 대상 → **Configuration** → **Last updated** 옆 **ⓘ** 에서 **Created on** 확인.

![DM-SY-02 Amazon Bedrock AgentCore 구성(Configuration) 탭 마지막 업데이트 및 버전 생성 날짜 실화면](portal/imgs/checklist/DM-SY-02.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 원본 플랫폼 생성 시각이 기록된 외부 연결 Agent 수 |
| 측정 분모 | Agent 365 외부 연결 Agent 수 (Bedrock·Snowflake) |
| 확인 근거 | Agent 365 catalog 상세의 연결 정의 CreatedDateTime |
| 한계 | 외부 연결 정의의 원본 생성 시각 기록만 확인. 등록 시각이나 생성 요청 승인 아님 |

<a id="dm-sy-03"></a>
## DM-SY-03 등록 패키지 업무 분류 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 속성 / Graph (업무 분류) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 속성 / Graph (업무 분류) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 속성 / Graph (업무 분류) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 속성 / Graph (업무 분류) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 속성 / Graph (업무 분류) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **속성(Properties)** 확인. 화면 미표시 분류는 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `categories` 배열로 확인.

![DM-SY-03 Microsoft 365 관리 센터 에이전트 세부 정보(Details) 탭 속성 영역 실화면](portal/imgs/checklist/DM-SY-03.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 업무 분류(categories)가 1개 이상 지정된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog 상세의 categories 항목 수 |
| 한계 | API가 반환한 분류 기록만 확인. 빈 배열은 0개이며 누락과 다름. 업무 목적·분류 적정성은 확인하지 않음 |

<a id="dm-sy-04"></a>
## DM-SY-04 등록 Agent 거버넌스 유형 메타데이터 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 게시자 유형·속성 / Graph (agenticType) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 게시자 유형·속성 / Graph (agenticType) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 게시자 유형·속성 / Graph (agenticType) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 게시자 유형·속성 / Graph (agenticType) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 게시자 유형·속성 / Graph (agenticType) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **게시자 유형(Publisher type)**·**속성(Properties)** 확인. `governanceMetadata` / `agenticType` 원천 값은 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) 대조.

![DM-SY-04 Microsoft 365 관리 센터 에이전트 세부 정보(Details) 탭 게시자 유형·속성 실화면](portal/imgs/checklist/DM-SY-04.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 거버넌스 유형(agenticType)이 기록된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog의 governanceMetadata(agenticType) |
| 한계 | 공식 허용 목록의 거버넌스 유형 기록 여부만 확인. 위험 등급 판정이나 정책 승인을 뜻하지 않음 |

<a id="ds-sy-05"></a>
## DS-SY-05 Power Platform 환경의 데이터 정책(DLP) 적용

- **수집도구 메뉴:** Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) / 보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://admin.powerplatform.microsoft.com/) | Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) / 보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy) |
| [Agent Builder](https://admin.powerplatform.microsoft.com/) | Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) / 보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy) |
| MS Foundry | 미대상 - Power Platform 환경 기준 |
| Amazon Bedrock | 미대상 - Power Platform 환경 기준 |
| Snowflake | 미대상 - Power Platform 환경 기준 |

- **확인:** [Power Platform 관리 센터](https://admin.powerplatform.microsoft.com/security/dataprotection) → **보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy)** → 환경별 정책·커넥터 분류(비즈니스·비비즈니스·차단) 확인. 환경 목록은 **관리(Manage) → 환경(Environments)** 대조.

![DS-SY-05 Power Platform 관리 센터 보안(Security) 데이터 및 개인 정보(Data and privacy) 데이터 정책(Data policy) 실화면](portal/imgs/checklist/DS-SY-05.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 데이터 정책(DLP)이 적용된 Power Platform 환경 수 |
| 측정 분모 | 조회된 Power Platform 전체 환경 수 |
| 확인 근거 | 관리자 환경·DLP API의 AllEnvironments·OnlyEnvironments·ExceptEnvironments와 대상 ID |
| 한계 | 적용 범위만 확인. 커넥터 분류·차단 효과·정책 승인 아님 |

<a id="ds-sy-06"></a>
## DS-SY-06 Agent 등록 출처·플랫폼 유형 식별

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 게시자 유형·플랫폼 / Graph (등록 출처·유형) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 게시자 유형·플랫폼 / Graph (등록 출처·유형) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 게시자 유형·플랫폼 / Graph (등록 출처·유형) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 게시자 유형·플랫폼 / Graph (등록 출처·유형) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 게시자 유형·플랫폼 / Graph (등록 출처·유형) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents) → 레지스트리(Registry)** → **게시자 유형(Publisher type)** 필터·**플랫폼(Platform)** 컬럼 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `originatingStore`·`agentType` 대조.

![DS-SY-06 Microsoft 365 관리 센터 모든 에이전트(All agents) 게시자 유형·플랫폼 실화면](portal/imgs/checklist/DS-SY-06.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 플랫폼·유형과 외부 출처(공급자·저장소)가 확인된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | catalog platform·type 및 이기종 연결 정의의 등록 유형·공급자·원본 저장소 |
| 한계 | 등록 출처 기록이며 Entra 청사진·공급자 신뢰성·정책 승인의 증거가 아님 |

<a id="ds-sy-07"></a>
## DS-SY-07 플랫폼별 모델·오케스트레이션 구성

- **수집도구 메뉴:** Foundry → 모델(Models) → 배포(Deployments) / Copilot Studio → 설정(Settings) / Agent 365 Graph → Bedrock 모델

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 에이전트(Agents) → 대상 → 모델·오케스트레이션 설정 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Copilot 인벤토리 API → 모델·오케스트레이션 |
| [MS Foundry](https://ai.azure.com/) | Foundry → 모델(Models) → 배포(Deployments) → 모델·버전 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock-agentcore/) | AgentCore → 빌드(Build) → 런타임(Runtime) → 대상 → 구성(Configuration) → 모델 / 등록부 연결 모델 |
| Snowflake | 미대상 - Snowflake 모델은 이 항목 분모 밖 |

- **Foundry:** [Foundry](https://ai.azure.com/) → 프로젝트 → **모델(Models) → 배포(Deployments)** 모델·버전 확인.
- **Copilot Studio:** [설정(Settings)](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/settings-overview) 모델·오케스트레이션 확인.
- **Bedrock:** [AgentCore 콘솔](https://console.aws.amazon.com/bedrock-agentcore/) → 대상 → **구성(Configuration)** 원본 모델 대조. (Snowflake 모델은 분모 제외.)

![DS-SY-07 전용 확인 화면](portal/imgs/checklist/DS-SY-07.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 사용 모델·오케스트레이션이 확인된 대상 수 (Azure·Copilot·Bedrock) |
| 측정 분모 | Azure 모델 배포·Copilot Agent·Bedrock 등록 Agent 수 |
| 확인 근거 | Azure 모델 배포 구성·Copilot model/orchestration·Agent 365 Bedrock 정의 SourceIds.mac.modelInfo |
| 한계 | Copilot은 모델 레이블·오케스트레이션, Bedrock은 Agent 365 정의의 mac.modelInfo만 확인. 실제 모델 버전·정책 승인·퇴역 대응 아님 |

<a id="ds-sy-08"></a>
## DS-SY-08 Azure·Copilot·외부 연결 Agent의 접근 범위 제한 구성

- **수집도구 메뉴:** Azure Portal → AI 계정 → 네트워킹(Networking) / Copilot Studio → 설정(Settings) / Agent 365 Graph → 연결 상세

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 에이전트(Agents) → 대상 → 설정(Settings) → 보안(Security) → 인증(Authentication) / 공유(Share) |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Microsoft 365 Copilot → 대상 → 공유(Share) / 인증은 인벤토리 API |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Foundry 계정 → 네트워킹(Networking) → 인바운드 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 허용 대상·차단 여부 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 허용 대상·차단 여부 |

- **MS Foundry:** [Azure Portal](https://portal.azure.com/) → AI 계정 → **네트워킹(Networking)** 공개 액세스·인바운드 제한 확인.
- **Copilot Studio / Agent Builder:** [인증 설정](https://learn.microsoft.com/en-us/microsoft-copilot-studio/configuration-end-user-authentication)·[공유(Share)](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/agent-builder-share-manage-agents)에서 인증 방식·테넌트 전체 공유 여부(`authentication`, `sharedWithViewers.entireTenant`) 확인.
- **Bedrock / Snowflake:** [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `isBlocked=true` 또는 `availableTo!=allowedForAll` 제한 구성 확인 (원본 IAM·역할은 대체 불가).

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 비공개 접근·인증·전체 공개 제한을 충족한 대상 수 |
| 측정 분모 | Azure AI 계정·Copilot Agent·외부 연결 Agent 수 |
| 확인 근거 | Azure 비공개 인바운드·접근 제한, Copilot authentication·sharedWithViewers.entireTenant, 외부 Agent 365 isBlocked=true 또는 availableTo!=allowedForAll 제한 구성 |
| 한계 | 외부 플랫폼은 Agent 365의 관리자 차단 또는 전체 공개 제한(availableTo!=allowedForAll) 구성만 평가하며 원본 IAM 인증·최소 권한·격리·공유 승인을 뜻하지 않음 |

![DS-SY-08 MS Foundry 전용 화면 - Azure AI 계정 Networking 인바운드 설정](portal/imgs/checklist/DS-SY-08.png)

<a id="ds-sy-09"></a>
## DS-SY-09 도구 승인·사용자 동의 구성

- **수집도구 메뉴:** Foundry·Copilot Studio → 에이전트(Agents) → 대상 → 도구(Tools)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 에이전트(Agents) → 대상 → 도구(Tools) → 활성 커넥터 사용자 동의 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | 인벤토리 API → 활성 커넥터가 있을 때만 사용자 동의 |
| [MS Foundry](https://ai.azure.com/) | Foundry → 에이전트(Agents) → 대상 → 도구(Tools) → MCP 승인 |
| Amazon Bedrock | 미대상 - Foundry MCP·Copilot 커넥터 기준 |
| Snowflake | 미대상 - Foundry MCP·Copilot 커넥터 기준 |

- **MS Foundry:** [Foundry](https://ai.azure.com/) → **에이전트(Agents)** → 대상 → **도구(Tools)** → MCP 승인(`require_approval=always`) 확인.
- **Copilot Studio:** [Copilot Studio](https://copilotstudio.microsoft.com/) → **에이전트(Agents)** → 대상 → **도구(Tools)** → 활성 커넥터 사용자 동의 확인. 도구 미보유·타 제품 제어는 별도 기록.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 실행 승인(MCP always) 또는 사용자 동의가 설정된 도구 수 |
| 측정 분모 | Foundry MCP 도구 및 활성 Copilot 커넥터 작업 수 |
| 확인 근거 | Azure MCP require_approval=always 및 Copilot 커넥터 requiresEndUserConsent |
| 한계 | 사용자 동의는 실행별 사람 승인과 다름. 비활성·함수·내장 도구 제외. 200개 제한·건수 불일치는 보류 |

![DS-SY-09 Foundry Tools 진입 위치 - MCP 승인 값은 도구 상세 확인](portal/imgs/checklist/DS-SY-09.png)

<a id="ds-sy-10"></a>
## DS-SY-10 외부 도구·Agent URL의 HTTPS 사용(인증정보 미포함)

- **수집도구 메뉴:** Foundry → 에이전트(Agents) → 대상 → 도구(Tools) / Agent 365 Graph → Snowflake endpoint

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Foundry 도구·Snowflake endpoint 기준 |
| Agent Builder | 미대상 - Foundry 도구·Snowflake endpoint 기준 |
| [MS Foundry](https://ai.azure.com/) | Foundry → 에이전트(Agents) → 대상 → 도구(Tools) → 외부 URL |
| Amazon Bedrock | 미대상 - 이 항목의 연결 endpoint는 Snowflake만 포함 |
| [Snowflake](https://app.snowflake.com/) | Snowsight → Agent Studio → 대상 → API endpoint / 연결 정의 대조 |

- **MS Foundry:** [Foundry](https://ai.azure.com/) → **에이전트(Agents)** → 대상 → **도구(Tools)** → 외부 도구 URL 확인.
- **Snowflake:** [Snowsight](https://app.snowflake.com/) → **Agent Studio → Agents** → 대상 → **API endpoint** 확인 후 Agent 365 연결 정의 대조. URL 촬영 금지(HTTPS·인증정보 포함 여부만 기록).

![DS-SY-10 전용 확인 화면](portal/imgs/checklist/DS-SY-10.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 인증정보 없는 HTTPS로 연결된 외부 도구·Agent URL 수 |
| 측정 분모 | 외부 도구 URL 및 Snowflake Agent 엔드포인트 수 |
| 확인 근거 | 도구 server_url·url 또는 Agent 365 정의의 AgentEndpoints.EndpointUrl. 경로·인증값·URL 원문 미저장 |
| 한계 | 엔드포인트 업무 승인·상대 서버 신뢰·인증 성공을 뜻하지 않음 |

<a id="ds-sy-11"></a>
## DS-SY-11 외부 연결 Agent의 실행 유형·엔진 식별

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 실행 유형) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 엔진 ID) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all/connected-platforms) → **에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms)** → **AWS**·**Snowflake** 연결 상태(`정상`)·출처·동기화 수 확인. 원본 실행 유형·엔진 ID는 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) 대조.

![DS-SY-11 Microsoft 365 관리 센터 설정(Settings) 연결된 플랫폼(Connected platforms) AWS·Snowflake 실화면](portal/imgs/checklist/DS-SY-11.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 실행 유형(Bedrock) 또는 엔진 ID(Snowflake)가 확인된 외부 Agent 수 |
| 측정 분모 | Agent 365 외부 연결 Agent 수 (Bedrock·Snowflake) |
| 확인 근거 | Agent 365 catalog 상세의 mac.agentSubType 또는 mac.engineId SHA-256 |
| 한계 | 연결 정의에 남은 실행 유형·엔진 기록만 확인. 엔진 구성·실행 성공을 뜻하지 않음 |

<a id="bi-sy-12"></a>
## BI-SY-12 Agent 등록·게시·배포 상태 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (배포 상태) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (배포 상태) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (배포 상태) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (배포 상태) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (배포 상태) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents) → 레지스트리(Registry)** → **상태(Status)** 필터·컬럼(`사용 가능` 등) 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `publishStatus` 대조.

![BI-SY-12 Microsoft 365 관리 센터 모든 에이전트(All agents) 상태(Status) 필터 및 컬럼 실화면](portal/imgs/checklist/BI-SY-12.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 게시 상태(외부) 또는 배포 상태(MS)가 기록된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | 이기종 PublishedStatus 또는 MS 패키지 deployedTo |
| 한계 | Published·Draft·미배포 등 상태 기록의 완전성. 원본 관리형 환경·배포 승인·실행 성공과 다름 |

<a id="bi-sy-13"></a>
## BI-SY-13 Foundry Agent 버전과 완료 평가 연결

- **수집도구 메뉴:** Foundry → 에이전트(Agents) ID·버전 / 평가(Evaluations) → 완료 실행

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Foundry Agent ID·버전 대조 기준 |
| Agent Builder | 미대상 - Foundry Agent ID·버전 대조 기준 |
| [MS Foundry](https://ai.azure.com/) | Foundry → Agents의 ID·버전과 Evaluations 실행 기록 대조 |
| Amazon Bedrock | 미대상 - Foundry Agent ID·버전 대조 기준 |
| Snowflake | 미대상 - Foundry Agent ID·버전 대조 기준 |

- **MS Foundry:** [Foundry](https://ai.azure.com/) → 프로젝트 → **에이전트(Agents)** ID·버전과 **평가(Evaluations)** 완료 실행 대조. 완료 시각 미반환 시 완료 상태만 인정, Copilot 평가는 참고.

![BI-SY-13 Foundry 평가 화면과 합성 증적 예시 - 프로젝트, Agent ID, 버전, 완료 상태 대조](portal/imgs/checklist/BI-SY-13.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 현재 Agent ID·버전과 연결된 완료 평가가 있는 Foundry 프로젝트 수 |
| 측정 분모 | 발견된 Foundry 프로젝트 수 |
| 확인 근거 | Foundry 평가 조회의 완료 상태·증적과 동일 프로젝트의 Agent ID·버전 대조 |
| 한계 | 완료 시각이 미제공이면 조회된 완료 상태만 인정. 배포 전 실행·운영 배포·품질 기준 통과를 뜻하지 않음. Copilot 평가는 참고 |

<a id="bi-sy-14"></a>
## BI-SY-14 Agent 관리자 사용 차단 상태 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (관리자 차단 여부) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (관리자 차단 여부) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (관리자 차단 여부) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (관리자 차단 여부) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 상태(Status) / Graph (관리자 차단 여부) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents) → 레지스트리(Registry)** → **상태(Status)** 필터·컬럼(`사용 가능`/`차단됨`)으로 관리자 차단 여부(`isBlocked`) 확인.

![BI-SY-14 Microsoft 365 관리 센터 모든 에이전트(All agents) 상태(Status) 차단 여부 실화면](portal/imgs/checklist/BI-SY-14.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 관리자 차단 여부(isBlocked)가 기록된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | catalog isBlocked |
| 한계 | true·false 상태 기록만 확인. 보안 평가·취약점·네이티브 플랫폼 접근 차단의 실효성은 별도 |

<a id="bi-sy-15"></a>
## BI-SY-15 콘텐츠 필터 정책 연결

- **수집도구 메뉴:** Foundry → 가드레일(Guardrails) / 모델(Models) → 배포(Deployments)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Foundry 모델 배포 기준 |
| Agent Builder | 미대상 - Foundry 모델 배포 기준 |
| [MS Foundry](https://ai.azure.com/) | Foundry → 모델(Models) → 배포(Deployments) → 콘텐츠 필터 연결 / 가드레일(Guardrails) 대조 |
| Amazon Bedrock | 미대상 - Foundry 모델 배포 기준 |
| Snowflake | 미대상 - Foundry 모델 배포 기준 |

- **확인:** [Foundry](https://ai.azure.com/) → 프로젝트 → **가드레일(Guardrails)** 정책 확인 후 **모델(Models) → 배포(Deployments)** 에서 대상 배포의 활성 필터 연결 여부 대조.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 활성 콘텐츠 필터(RAI) 정책이 연결된 모델 배포 수 |
| 측정 분모 | Foundry 모델 배포 수 |
| 확인 근거 | deployments.raiPolicyName과 accounts/raiPolicies의 name·contentFilters.enabled 대조 |
| 한계 | 필터 실제 차단 효과·강도 승인을 뜻하지 않음 |

![BI-SY-15 Foundry Guardrails의 Applied to 참고 - 실제 필터 연결은 배포와 대조](portal/imgs/checklist/BI-SY-15.png)

<a id="bi-sy-16"></a>
## BI-SY-16 플랫폼별 Agent 버전·게시 기록

- **수집도구 메뉴:** Foundry → 에이전트(Agents) 버전 / Copilot Studio → 게시 기록 / Agent 365 Graph → 연결 버전

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 에이전트(Agents) → 대상 → 마지막 게시 기록 |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Copilot 인벤토리 API → 마지막 게시 기록 |
| [MS Foundry](https://ai.azure.com/) | Foundry → 에이전트(Agents) → 대상 → 버전(Versions) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 등록 버전 / AgentCore 구성(Configuration) 버전은 참고 |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 등록 버전 / Snowsight 버전 이력은 참고 |

- **MS Foundry / Copilot Studio:** [Foundry](https://ai.azure.com/) Agent 버전 및 [Copilot Studio](https://copilotstudio.microsoft.com/) 마지막 게시 기록 확인.
- **Bedrock / Snowflake (참고):** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/) **구성(Configuration) → 버전 관리된 구성**, [Snowsight](https://app.snowflake.com/) 우측 상단 버전 이력 확인 (등록 버전 대체 불가).

![BI-SY-16 Bedrock AgentCore 원본 버전 선택 위치 - Agent 365 등록 버전은 별도 확인](portal/imgs/checklist/BI-SY-16.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 버전(Foundry·외부) 또는 최근 게시 시각(Copilot)이 있는 Agent 수 |
| 측정 분모 | Foundry·Copilot·외부 연결 Agent 수 |
| 확인 근거 | Foundry Agent version, Copilot lastPublishedAt, 외부 Agent 365 패키지 version |
| 한계 | 패키지 버전·Copilot 게시 시각의 존재만 확인. 원본 코드·모델 버전·운영 배포·승인·롤백 아님 |

<a id="bi-sy-17"></a>
## BI-SY-17 Agent 설명·실행 지침 메타데이터 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 이 에이전트 정보 / Graph (설명 기록) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 이 에이전트 정보 / Graph (설명 기록) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 이 에이전트 정보 / Graph (설명 기록) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 이 에이전트 정보 / Graph (설명 기록) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 이 에이전트 정보 / Graph (설명 기록) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **이 에이전트 정보** 버전·설명 기록 확인.

![BI-SY-17 Microsoft 365 관리 센터 에이전트 세부 정보(Details) 이 에이전트 정보 설명 영역 실화면](portal/imgs/checklist/BI-SY-17.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 설명(MS) 또는 실행 지침(외부)이 기록된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | MS shortDescription 존재 여부 또는 이기종 Instructions 존재 여부만 선별 저장 |
| 한계 | 존재 여부만 저장. 지침 품질·안전성·승인 아님. 소유자는 OE-SY-24에서 평가 |

<a id="bi-sy-18"></a>
## BI-SY-18 Agent 조직 배포 범위 구성 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치 / Graph (조직 배포 범위) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치 / Graph (조직 배포 범위) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치 / Graph (조직 배포 범위) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치 / Graph (조직 배포 범위) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치 / Graph (조직 배포 범위) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **사용자(Users)** → **사용자 및 설치**·**설치 대상**·**공유 대상** 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `deployedTo` 대조.

![BI-SY-18 Microsoft 365 관리 센터 에이전트 사용자(Users) 탭 사용자 및 설치 배포 범위 실화면](portal/imgs/checklist/BI-SY-18.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 조직 배포 범위와 일부 배포 시 대상 지정이 일관된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | catalog deployedTo·acquireUsersAndGroups 건수 |
| 한계 | acquiredForNone도 명시된 구성. Azure Policy 준수·원본 AWS 또는 Snowflake 배포·사용량으로 해석하지 않음 |

<a id="bi-sy-19"></a>
## BI-SY-19 Agent 365 도구·커넥터 카탈로그 공개 범위 통제

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Graph (도구·커넥터 상태·게시자) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Graph (도구·커넥터 상태·게시자) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Graph (도구·커넥터 상태·게시자) |
| Amazon Bedrock | 미대상 - Agent 365 도구·커넥터 카탈로그 기준 |
| Snowflake | 미대상 - Agent 365 도구·커넥터 카탈로그 기준 |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/tools) → **에이전트(Agents) → 도구(Tools)** → 상단 **플러그 인·기술·MCP 서버·커넥터** 집계 및 목록 **유형·상태(`사용 가능`/차단)·게시자** 컬럼 확인.

![BI-SY-19 Microsoft 365 관리 센터 에이전트 도구(Tools) 카탈로그 요약 및 상태·게시자 목록 실화면](portal/imgs/checklist/BI-SY-19.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 관리자 차단 또는 전체 공개 제한이 적용된 도구·커넥터 수 |
| 측정 분모 | Agent 365 도구·커넥터 카탈로그 수 |
| 확인 근거 | Agent 365 catalog 도구·커넥터(AgentConnectors·AgentSkills)의 isBlocked·availableTo |
| 한계 | 카탈로그 수준 차단 또는 전체 허용 제한 구성만 확인. 개별 커넥터의 실제 호출 차단·승인 적정성은 별도 확인 |

<a id="dp-sy-20"></a>
## DP-SY-20 Azure·Copilot Agent의 Entra 청사진 또는 외부 원본 ID 연결

- **수집도구 메뉴:** Entra → 에이전트(Agents) → 에이전트 ID(Agent identities)·청사진(Agent blueprints) / Agent 365 Graph → 원본 연결

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 인벤토리 Agent ID → Entra → 에이전트 ID(Agent identities)·청사진(Agent blueprints) 대조 |
| Agent Builder | 미대상 - Agent Builder 제품 ID는 Entra Agent ID 아님 |
| [MS Foundry](https://entra.microsoft.com/) | Entra → 에이전트 ID(Agent identities)·청사진(Agent blueprints) / Foundry 태그 대조 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 연결 ID·Bedrock 원본 ID |
| [Snowflake](https://app.snowflake.com/) | Agent 365 Graph → 연결 ID·Snowflake 원본 ID |

- **Microsoft Entra:** [Entra 관리 센터](https://entra.microsoft.com/) → **에이전트(Agents) → 에이전트 ID(Agent identities) / 청사진(Agent blueprints)** 대조 (Agent Builder 제품 ID 제외).
- **Bedrock / Snowflake:** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/)·[Snowsight](https://app.snowflake.com/) 원본 ID와 Agent 365 연결 정의 대조.

![DP-SY-20 전용 확인 화면](portal/imgs/checklist/DP-SY-20.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | Entra 청사진(Azure·Copilot) 또는 원본 ID(외부)가 연결된 Agent 수 |
| 측정 분모 | Azure·Copilot Studio·외부 연결 Agent 수 |
| 확인 근거 | Azure·Copilot의 실제 청사진 연결 또는 Agent 365 정의의 SourceAgentId·SourceIds.ConnectionId 연결 기록 |
| 한계 | 외부 원본 연결은 Entra Agent ID·청사진·실행 인증 연결을 뜻하지 않음. Agent Builder 신원 필드 미적용은 제외 |

<a id="dp-sy-21"></a>
## DP-SY-21 외부 연결 Agent 원본 ID 중복 등록 여부

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (연결·원본 ID 중복) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (연결·원본 ID 중복) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **이 에이전트 정보·지침·ID·환경·속성** 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) 패키지 정의 상세 응답 대조.

![DP-SY-21 Microsoft 365 관리 센터 에이전트 세부 정보(Details) 패키지 정의 상세 영역 실화면](portal/imgs/checklist/DP-SY-21.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 공급자·연결·원본 ID 조합이 중복 없이 1회만 등록된 외부 Agent 수 |
| 측정 분모 | Agent 365 외부 연결 Agent 수 (Bedrock·Snowflake) |
| 확인 근거 | 패키지 플랫폼과 연결 정의 ConnectionId·SourceAgentId의 SHA-256 조합 |
| 한계 | 등록부에서 관측된 조합의 중복만 검사. 등록 차단 기능이나 원본 플랫폼 전체의 중복 방지를 증명하지 않음 |

<a id="dp-sy-22"></a>
## DP-SY-22 외부 연결 Agent의 원본 생성·수정·수집 시각 순서 검증

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 생성·수정 시각 순서) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 생성·수정 시각 순서) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all/connected-platforms) → **설정(Settings) → 연결된 플랫폼(Connected platforms)** → **마지막 동기화** 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `CreatedDateTime <= LastModifiedDateTime` 순서 대조.

![DP-SY-22 Microsoft 365 관리 센터 연결된 플랫폼(Connected platforms) 마지막 동기화 시각 실화면](portal/imgs/checklist/DP-SY-22.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 원본 생성 → 수정 → 수집 시각 순서가 정상인 외부 Agent 수 |
| 측정 분모 | Agent 365 외부 연결 Agent 수 (Bedrock·Snowflake) |
| 확인 근거 | 연결 정의 CreatedDateTime·LastModifiedDateTime과 Agent 365 관측 시각 대조 |
| 한계 | 원본 시각의 일관성만 확인. 게시 승인·실제 배포를 추정하지 않음 |

<a id="dp-sy-23"></a>
## DP-SY-23 등록 Agent의 Entra Agent ID 연결 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → Entra 에이전트 ID / Graph (agentIdentityId) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → Entra 에이전트 ID / Graph (agentIdentityId) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → Entra 에이전트 ID / Graph (agentIdentityId) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 세부 정보(Details) → Entra 에이전트 ID / Graph (agentIdentityId) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 세부 정보(Details) → Entra 에이전트 ID / Graph (agentIdentityId) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **Entra 에이전트 ID** GUID 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `agentIdentityId` 대조.

![DP-SY-23 Microsoft 365 관리 센터 에이전트 세부 정보(Details) Entra 에이전트 ID 필드 실화면](portal/imgs/checklist/DP-SY-23.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | Entra Agent ID(agentIdentityId)가 연결된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog의 agentIdentityId |
| 한계 | 등록부에 기록된 Agent ID 연결 여부만 확인. 실제 실행 인증·조건부 접근·청사진 연결은 별도 항목에서 확인 |

<a id="oe-sy-24"></a>
## OE-SY-24 등록 Agent 소유자 지정 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 소유자 없음·담당자 / Graph (등록 소유자 수) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 소유자 없음·담당자 / Graph (등록 소유자 수) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 소유자 없음·담당자 / Graph (등록 소유자 수) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 소유자 없음·담당자 / Graph (등록 소유자 수) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 소유자 없음·담당자 / Graph (등록 소유자 수) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents) → 레지스트리(Registry)** → **소유자 없음(Without owners)** 카드 및 대상 **세부 정보(Details) → 담당자(Owner)** 확인. 전체 소유자·스폰서 기록은 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `owners` 및 Entra 대조.

![OE-SY-24 Microsoft 365 관리 센터 모든 에이전트(All agents) 소유자 없음(Without owners) 카드 실화면](portal/imgs/checklist/OE-SY-24.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 소유자가 1명 이상 지정된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | catalog owners 건수 |
| 한계 | 명시적 소유자 0개는 미충족. 필드 미확인은 null. 재직·스폰서 지정·업무 책임 승인은 추론하지 않음 |

<a id="oe-sy-25"></a>
## OE-SY-25 Agent 허용·배포·공유 대상 구분

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 공유 대상 / Graph (허용·배포·공유 대상) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 공유 대상 / Graph (허용·배포·공유 대상) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 공유 대상 / Graph (허용·배포·공유 대상) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 사용자(Users) → 공유 대상 / Graph (허용·배포·공유 대상) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 사용자(Users) → 공유 대상 / Graph (허용·배포·공유 대상) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **사용자(Users)** → **공유 대상** 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `availableTo`·`deployedTo`·`sharedWith` 대조.

![OE-SY-25 Microsoft 365 관리 센터 에이전트 사용자(Users) 탭 공유 대상 영역 실화면](portal/imgs/checklist/OE-SY-25.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 허용·배포·공유 대상의 사용자·그룹 구분이 확인된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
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

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **만들어짐·마지막 업데이트 날짜·마지막 사용** 타임스탬프 확인.

![OE-SY-26 Microsoft 365 관리 센터 에이전트 세부 정보(Details) 만들어짐·마지막 업데이트 날짜·마지막 사용 실화면](portal/imgs/checklist/OE-SY-26.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 이전·현재 두 API 스냅샷으로 변경 이력이 비교된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | 이전·현재 API 목록 증적과 등록·변경·목록 제외 비교 기록 |
| 한계 | 등록부 변경 이력이며 실행 로그·동기화 작업 감사 로그가 아님. 목록 제외는 원본 삭제 증거가 아님 |

<a id="oe-sy-27"></a>
## OE-SY-27 Azure·Copilot Agent의 인증 구성(관리 ID·키 비활성)

- **수집도구 메뉴:** Azure Portal → AI 계정 → ID(Identity) / IAM / Copilot Studio → 설정(Settings) → 인증

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://copilotstudio.microsoft.com/) | 에이전트(Agents) → 대상 → 설정(Settings) → 보안(Security) → 인증(Authentication) |
| [Agent Builder](https://m365.cloud.microsoft/chat) | Copilot 인벤토리 API → 인증 유형 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Foundry 계정 → ID(Identity) / IAM / 키 사용 설정 |
| Amazon Bedrock | 미대상 - AWS IAM은 참고 |
| Snowflake | 미대상 - Snowflake 인증·역할은 참고 |

- **Azure:** [Azure Portal](https://portal.azure.com/) → AI 계정 → **ID(Identity)**·**IAM**·로컬 키 비활성화 확인 (키 값 조회 금지).
- **Copilot Studio:** [설정(Settings)](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/settings-overview) 인증 방식 확인. 이기종 IAM은 참고.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 관리 ID·키 비활성(Azure) 또는 인증(Copilot)이 구성된 대상 수 |
| 측정 분모 | Azure AI 계정 및 Copilot Agent 수 |
| 확인 근거 | Azure 관리 ID(identity.principalId·type), 동일 구독 roleAssignments, disableLocalAuth 및 Copilot 인벤토리 authentication |
| 한계 | 플랫폼별 조건·단위가 다름. 타 구독·상속·데이터 평면 역할·로그인 성공 제외 |

![OE-SY-27 전용 확인 화면](portal/imgs/checklist/OE-SY-27.png)

<a id="oe-sy-28"></a>
## OE-SY-28 AI 리소스 활성 경보 범위

- **수집도구 메뉴:** Azure Portal → 모니터(Monitor) → 경고(Alerts) → 경고 규칙(Alert rules)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → 모니터(Monitor) → 경고(Alerts) → 경고 규칙(Alert rules) |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **Azure:** [Azure Portal](https://portal.azure.com/) → **모니터(Monitor) → 경고(Alerts) → 경고 규칙(Alert rules)** → 승인 구독 필터 후 활성 규칙 범위의 AI 계정 수 집계.
- **AWS (참고):** [CloudWatch 예시](https://aws.amazon.com/blogs/mt/launching-amazon-cloudwatch-generative-ai-observability-preview/)·[AgentCore 관측 안내](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-view.html).

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 활성 모니터링 경보 범위에 포함된 Azure AI 계정 수 |
| 측정 분모 | Azure AI 계정 수 |
| 확인 근거 | metricAlerts·scheduledQueryRules·activityLogAlerts의 enabled와 scopes를 실제 AI 리소스 ID에 대조 |
| 한계 | 경보 발생·SLO 충족·trace 유입을 뜻하지 않음 |

![OE-SY-28 전용 확인 화면](portal/imgs/checklist/OE-SY-28.png)

<a id="oe-sy-29"></a>
## OE-SY-29 AI 경보의 작업 그룹·수신자 연결

- **수집도구 메뉴:** Azure Portal → 모니터(Monitor) → 경고(Alerts) → 대상 규칙 → 작업(Actions) / 작업 그룹(Action groups)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → 모니터(Monitor) → 경고(Alerts) → 대상 규칙 → 작업(Actions) / 작업 그룹(Action groups) |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → **모니터(Monitor) → 경고(Alerts) → 경고 규칙 → 대상 규칙 → 작업(Actions)** → 연결된 **작업 그룹(Action groups)** 및 수신자 존재 확인 (수신자 주소 마스킹).

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 작업 그룹과 알림 수신자가 연결된 AI 경보 수 |
| 측정 분모 | Azure AI 대상 경보 수 |
| 확인 근거 | 경보 actionGroupId·actionGroups와 email·SMS·webhook·armRole·Function·LogicApp·ITSM receivers |
| 한계 | 실제 전달 성공·온콜 대응 시간·복구 시험을 뜻하지 않음 |

![OE-SY-29 전용 확인 화면](portal/imgs/checklist/OE-SY-29.png)

<a id="oe-sy-30"></a>
## OE-SY-30 플랫폼별 지역·보존 구성 정보

- **수집도구 메뉴:** Azure Portal → AI 계정·Log Analytics / Power Platform → 관리(Manage) → 환경(Environments) / Agent 365 Graph → Bedrock 리전

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://admin.powerplatform.microsoft.com/) | Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) → 지역 |
| [Agent Builder](https://admin.powerplatform.microsoft.com/) | Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) → 지역 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Foundry 지역 / Log Analytics 보존 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | Agent 365 Graph → 연결 리전 / AgentCore 상단 리전 대조 |
| Snowflake | 미대상 - Snowflake 리전·보존은 이 항목 분모 밖 |

- **Azure:** [Azure Portal](https://portal.azure.com/) → AI 계정 **개요(Overview)** 지역 및 Log Analytics 보존 기간 확인.
- **Power Platform:** [Power Platform 관리 센터](https://admin.powerplatform.microsoft.com/) → **관리(Manage) → 환경(Environments)** 지역 확인.
- **Bedrock:** [AgentCore](https://console.aws.amazon.com/bedrock-agentcore/) 상단 리전과 연결 정의 대조.

![OE-SY-30 Azure AI 계정 Location 위치 - 보존 기간은 연결된 작업 영역에서 확인](portal/imgs/checklist/OE-SY-30.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 리전 및 로그 보존 기준(Azure 90일 이상)을 충족한 대상 수 |
| 측정 분모 | Azure AI 계정·Copilot Agent·Bedrock 등록 Agent 수 |
| 확인 근거 | Azure 지역·workspace 보존·Copilot 관리자 환경 azureRegion·Agent 365 Bedrock 정의 SourceIds.mac.region |
| 한계 | Copilot은 관리 환경 지역, Bedrock은 Agent 365 정의의 mac.region만 확인. 실제 모델 처리 지역·로그 보존 준수·법적 삭제 아님 |

<a id="oe-sy-31"></a>
## OE-SY-31 조건부 액세스의 명시적 Agent ID 대상 구성

- **수집도구 메뉴:** Entra → 조건부 액세스(Conditional Access) → 정책(Policies) → 대상 정책 → 할당(Assignments)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://entra.microsoft.com/) | Entra → 조건부 액세스(Conditional Access) → 정책(Policies) → 기존 정책의 개별 Agent ID |
| Agent Builder | 미대상 - 개별 Entra Agent ID 없음 |
| [MS Foundry](https://entra.microsoft.com/) | Entra → 조건부 액세스(Conditional Access) → 정책(Policies) → 기존 정책의 개별 Agent ID |
| Amazon Bedrock | 미대상 - Microsoft Entra Agent ID 기준 |
| Snowflake | 미대상 - Microsoft Entra Agent ID 기준 |

- **확인:** [Entra 관리 센터](https://entra.microsoft.com/) → **조건부 액세스(Conditional Access) → 정책(Policies) → 대상 정책 → 할당(Assignments)** → [개별 Agent 선택](https://learn.microsoft.com/en-us/entra/identity/conditional-access/howto-target-agent-identities#assignments) 및 사용 상태 확인. 전체/청사진 대상·보고 전용·Foundry 프로젝트 기본 Agent Identity 제외.

![OE-SY-31 전용 확인 화면](portal/imgs/checklist/OE-SY-31.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 활성 조건부 액세스 정책에 명시적으로 포함된 개별 Agent ID 수 |
| 측정 분모 | 조회된 개별 Entra Agent ID 수 (프로젝트 기본 제외) |
| 확인 근거 | 관리자 정책 읽기의 enabled 상태와 명시적 포함·제외 대상 ID |
| 한계 | enabled 정책의 명시적 대상 구성만 확인. 미확인 All·속성 필터는 보류하며 실제 토큰 집행을 증명하지 않음 |

<a id="oe-sy-32"></a>
## OE-SY-32 등록 Agent 30일 운영 지표 가용성

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자·총 세션 수 / Graph (30일 4종 집계) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자·총 세션 수 / Graph (30일 4종 집계) |
| [MS Foundry](https://ai.azure.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자·총 세션 수 / Graph (30일 4종 집계) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자·총 세션 수 / Graph (30일 4종 집계) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자·총 세션 수 / Graph (30일 4종 집계) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **세부 정보(Details)** → **채널(Channel)**·**환경(Environment)** 확인. 지원 호스트 목록은 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `supportedHosts` 대조.

![OE-SY-32 Microsoft 365 관리 센터 에이전트 세부 정보(Details) 채널·환경 영역 실화면](portal/imgs/checklist/OE-SY-32.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 최근 30일 4종 운영 지표(사용자·세션·예외·실행시간)가 모두 확인된 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog 상세의 activeUsers·totalSessions·exceptionRate·totalRunTimeInHours |
| 한계 | 0은 명시적 반환값으로 인정. 필드 누락은 보류하며 값의 존재만으로 활용도·안정성·성능을 판정하지 않음 |

<a id="oe-sy-33"></a>
## OE-SY-33 차단되지 않은 Agent의 전체 공개 범위 점검

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치·공유 대상 / Graph (차단·허용 범위) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치·공유 대상 / Graph (차단·허용 범위) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치·공유 대상 / Graph (차단·허용 범위) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치·공유 대상 / Graph (차단·허용 범위) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 사용자(Users) → 사용자 및 설치·공유 대상 / Graph (차단·허용 범위) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **사용자(Users)** → **사용자 및 설치·다음 기간까지 가능·공유 대상** 확인. [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) `isBlocked`·`availableTo` 대조.

![OE-SY-33 Microsoft 365 관리 센터 에이전트 사용자(Users) 탭 허용·공유 범위 실화면](portal/imgs/checklist/OE-SY-33.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 차단되지 않았고 전체 조직 공개가 제한된 등록 Agent 수 |
| 측정 분모 | 관리자 차단이 아닌 Agent 365 등록 Agent 수 |
| 확인 근거 | Agent 365 목록의 isBlocked와 availableTo |
| 한계 | 승인 적합성·실제 접근 차단을 뜻하지 않음. 전체 허용은 검토 후보이며 정책 위반 단정 금지 |

<a id="oe-sy-34"></a>
## OE-SY-34 연결 원본 런타임·DB 범위 식별

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| Agent Builder | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| MS Foundry | 미대상 - Bedrock·Snowflake 연결 패키지만 평가 |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 런타임 ID) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Graph (원본 DB·스키마) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all/connected-platforms) → **설정(Settings) → 연결된 플랫폼(Connected platforms)** → AWS·Snowflake 연결 확인. Bedrock 런타임 ID·Snowflake DB·스키마 범위는 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) 연결 정의 대조.

![OE-SY-34 Microsoft 365 관리 센터 연결된 플랫폼(Connected platforms) 외부 연결 런타임 범위 실화면](portal/imgs/checklist/OE-SY-34.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 런타임 ID(Bedrock) 또는 DB·스키마 ID(Snowflake)가 확인된 외부 Agent 수 |
| 측정 분모 | Agent 365 외부 연결 Agent 수 (Bedrock·Snowflake) |
| 확인 근거 | mac.agentRuntimeId 또는 mac.snowflakeDatabase·mac.snowflakeSchema의 SHA-256 |
| 한계 | 연결 정의의 원본 리소스 식별 범위만 확인. 실제 런타임 상태나 DB 접근 권한을 뜻하지 않음 |

<a id="ot-sy-35"></a>
## OT-SY-35 등록 Agent 생성·수정·수집 시각 순서 정합성

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 만들어짐·업데이트 / Graph (생성·갱신 시각) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 만들어짐·업데이트 / Graph (생성·갱신 시각) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 세부 정보(Details) → 만들어짐·업데이트 / Graph (생성·갱신 시각) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 만들어짐·업데이트 / Graph (생성·갱신 시각) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 세부 정보(Details) → 만들어짐·업데이트 / Graph (생성·갱신 시각) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents) → 레지스트리(Registry)** → **활성 사용자·총 세션 수** 컬럼 확인. 30일 4종 집계(`activeUsers`, `sessions`, `exceptions`, `runTime`)는 [Agent 365 Graph](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) 대조.

![OT-SY-35 Microsoft 365 관리 센터 모든 에이전트(All agents) 활성 사용자·총 세션 수 컬럼 실화면](portal/imgs/checklist/OT-SY-35.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 등록부 생성 → 수정 → 수집 시각 순서가 정상인 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | catalog createdDateTime·lastModifiedDateTime 및 Agent 365 수집 시각 |
| 한계 | 메타데이터 시각의 기록·일관성만 확인. 실제 사용량·마지막 실행·휴면·정기 동기화를 추론하지 않음 |

<a id="ot-sy-36"></a>
## OT-SY-36 AI 비용의 단일 Agent 귀속

- **수집도구 메뉴:** Azure Portal → Cost Management → 비용 분석(Cost analysis)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Cost Management → 비용 분석(Cost analysis) |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → 승인 구독 → **Cost Management → 비용 분석(Cost analysis)** → 동일 기간·통화 비용 중 단일 Agent 귀속 금액만 분자 집계 (공유 비용·이기종 청구 제외).

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 단일 Agent에 명확히 귀속된 AI 비용 금액 |
| 측정 분모 | 동일 통화의 전체 양수 Azure AI 비용 금액 |
| 확인 근거 | Cost Management Daily query의 ResourceId·UsageDate·Cost·Currency와 Agent/모델 ID 대조 |
| 한계 | 공유 모델 비용은 중복 배분하지 않으며 통화 혼재·음수 조정·분모 0은 산출하지 않음 |

![OT-SY-36 전용 확인 화면](portal/imgs/checklist/OT-SY-36.png)

<a id="ot-sy-37"></a>
## OT-SY-37 AI 민감 데이터 노출 점검 구성

- **수집도구 메뉴:** Azure Portal → Defender for Cloud → 환경 설정(Environment settings) → Defender 플랜(Defender plans)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Defender for Cloud → 환경 설정(Environment settings) → Defender 플랜(Defender plans) |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → **Defender for Cloud → 환경 설정(Environment settings) → 승인 구독 → Defender 플랜(Defender plans)** → [AI 서비스 플랜](https://learn.microsoft.com/en-us/azure/defender-for-cloud/ai-onboarding)·[Defender CSPM](https://learn.microsoft.com/en-us/azure/defender-for-cloud/tutorial-enable-cspm-plan)·**Sensitive data discovery** 구성 확인.

![OT-SY-37 Defender AI 보호 진입 참고 - AI·CSPM 플랜과 민감 데이터 검색은 Defender plans에서 대조](portal/imgs/checklist/OT-SY-37.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | Defender AI 위협 방지·CSPM·민감 데이터 검색이 모두 활성인 구독 수 |
| 측정 분모 | 진단 대상 승인 Azure 구독 수 |
| 확인 근거 | Microsoft.Security pricings의 AI 플랜 pricingTier, CloudPosture 플랜 pricingTier와 SensitiveDataDiscovery 확장 isEnabled |
| 한계 | Defender 플랜·확장 구성만 확인. 실제 노출·조치·모든 AI 리소스 적용 범위 아님 |

<a id="ot-sy-38"></a>
## OT-SY-38 구독 예산·실제·예측 경보 구성

- **수집도구 메뉴:** Azure Portal → Cost Management → 예산(Budgets)

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| Copilot Studio | 미대상 - Azure 리소스·구독 기준 |
| Agent Builder | 미대상 - Azure 리소스·구독 기준 |
| [MS Foundry](https://portal.azure.com/) | Azure Portal → Cost Management → 예산(Budgets) → 실제·예측 알림 |
| Amazon Bedrock | 미대상 - Azure 리소스·구독 기준 |
| Snowflake | 미대상 - Azure 리소스·구독 기준 |

- **확인:** [Azure Portal](https://portal.azure.com/) → 승인 구독 → **Cost Management → 예산(Budgets)** → 대상 예산의 금액·기간 및 실제·예측 지출 알림·수신자 구성 확인.

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 월간 예산과 실제·예측 경보·수신자가 모두 구성된 구독 수 |
| 측정 분모 | 진단 대상 승인 Azure 구독 수 |
| 확인 근거 | budgets amount·category·timePeriod·filter와 활성 notifications의 thresholdType·threshold·수신자 존재 |
| 한계 | Agent별 예산이나 통보 후 자동 조치·실제 전달 성공을 뜻하지 않음 |

![OT-SY-38 Cost Management Budgets 목록 - 실제·예측 알림은 예산 상세에서 확인](portal/imgs/checklist/OT-SY-38.png)

<a id="ot-sy-39"></a>
## OT-SY-39 최근 30일 세션 관측

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 활성(Activity) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 수) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 수) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 수) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 수) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 활성(Activity) → 세션 / Graph (30일 세션 수) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **활성(Activity)** 탭(지난 30일) → **사용 현황 → 세션(Sessions)** 카드 및 **시간 경과에 따른 세션** 차트 확인.

![OT-SY-39 Microsoft 365 관리 센터 에이전트 활성(Activity) 탭 세션 카드 및 추이 실화면](portal/imgs/checklist/OT-SY-39.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 최근 30일 세션이 1건 이상 관측된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog 상세의 totalSessions |
| 한계 | 0은 보고된 기간의 세션 없음. 휴면·폐기·성과를 판단하지 않음 |

<a id="ot-sy-40"></a>
## OT-SY-40 세션이 관측된 Agent의 예외 지표 0 기록

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 활성(Activity) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 세션·예외 지표) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 세션·예외 지표) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 세션·예외 지표) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 세션·예외 지표) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 대상 → 활성(Activity) → 예외 / Graph (30일 세션·예외 지표) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents)** → 대상 → **활성(Activity)** 탭(지난 30일) → **사용 현황 → 예외(Exceptions)** 카드 및 **시간 경과에 따른 세션** 차트 예외 비율 확인.

![OT-SY-40 Microsoft 365 관리 센터 에이전트 활성(Activity) 탭 예외(Exceptions) 카드 실화면](portal/imgs/checklist/OT-SY-40.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 최근 30일 세션이 있고 예외 지표가 0인 등록 Agent 수 |
| 측정 분모 | 최근 30일 세션이 관측된 등록 Agent 수 |
| 확인 근거 | Agent 365 catalog 상세의 totalSessions와 exceptionRate |
| 한계 | 예외 지표가 0인지 확인하며 오류율·원인·조치 효과를 추정하지 않음 |

<a id="ot-sy-41"></a>
## OT-SY-41 등록 Agent 30일 활성 사용자 관측

- **수집도구 메뉴:** Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph

| 플랫폼 | 확인 절차 (Excel I열) |
| --- | --- |
| [Copilot Studio](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자(Active users) / Graph (30일 활성 사용자 수) |
| [Agent Builder](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자(Active users) / Graph (30일 활성 사용자 수) |
| [MS Foundry](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/graph-api) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자(Active users) / Graph (30일 활성 사용자 수) |
| [Amazon Bedrock](https://console.aws.amazon.com/bedrock/) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자(Active users) / Graph (30일 활성 사용자 수) |
| [Snowflake](https://app.snowflake.com/) | M365 관리 센터 → 모든 에이전트(All agents) → 활성 사용자(Active users) / Graph (30일 활성 사용자 수) |

- **확인:** [M365 관리 센터](https://admin.cloud.microsoft/#/agents/all) → **모든 에이전트(All agents) → 레지스트리(Registry)** → **활성 사용자(Active users)** 컬럼(1명 이상 여부) 및 대상 **활성(Activity)** 탭 **활성 사용자** 카드 확인.

![OT-SY-41 Microsoft 365 관리 센터 모든 에이전트(All agents) 활성 사용자(Active users) 컬럼 실화면](portal/imgs/checklist/OT-SY-41.png)

| 구분 | 내용 |
| --- | --- |
| 충족 분자 | 최근 30일 활성 사용자가 1명 이상 관측된 등록 Agent 수 |
| 측정 분모 | Agent 365 등록 Agent 수 (5개 지원 플랫폼) |
| 확인 근거 | Agent 365 catalog 상세의 activeUsers |
| 한계 | 최근 30일 활성 사용자 수 양수 여부만 확인. 세션 수(OT-SY-39)와 구분하며 비즈니스 가치·만족도는 판단하지 않음 |
