# 미대상·수집 불가 수동 확인 가이드

## 확인·기록 순서

- **범위:** `2c_수집 매트릭스`에서 항목 코드와 플랫폼을 찾습니다. `미대상`은 범위 밖 또는 적용 대상 없음, `X`는 대상이지만 조회 못 함, `○`는 자동 조회입니다. `○`는 충족 표시가 아닙니다.
- **증적:** 읽기 권한으로 같은 모집단·기간을 확인합니다. 확인일(KST), 코드, 플랫폼, 범위, 분자·분모, 근거를 남깁니다. 권한·라이선스 부족이나 화면 미확인은 0으로 기록하지 않습니다.
- **캡처:** 클릭 위치는 빨간 네모로 표시하고 계정·테넌트·리소스 식별자, 비밀과 본문은 가립니다. 가이드의 스크린샷은 위치 예시이며 현재 설정의 증거는 아닙니다.
- **수동 입력:** 같은 범위·판정 조건으로 확인하고 수동 반영을 승인받은 경우에만 매트릭스에 `△`, `3_SE 판정` J열에 승인된 점수를 입력합니다. API 원천은 수정하지 않습니다.
- **별도 참고:** 다른 제품의 비슷한 통제는 `미대상`을 유지합니다. Bedrock·Snowflake 원본 데이터는 Agent 365 등록 상태·30일 집계나 Azure 구독 통제를 대신하지 않습니다.

## 화면 예시

- **A. Agent 365 등록부:** [관리 센터 목록·상세 화면](imgs/23-agent365-admin-details.png)에서 Agent의 세부 정보·관리 탭을 확인합니다. 화면에 없는 필드는 추정하지 않습니다.
- **B. Agent 365 연결:** [Bedrock 연결](../demo/imgs/agent365-bedrock-sync.png)·[Snowflake 연결](../demo/imgs/agent365-snowflake-sync.png)에서 제공자·동기화 범위를 원본과 대조합니다. 연결 상태와 원본 게시 상태는 별개입니다.
- **C. 제품별 설정:** [점검 항목 상세](checklist.md)에서 계산 기준과 확인 화면을 봅니다.

## Agent 365를 거치지 않는 원본 포털 절차

- **조회만 수행:** 생성·게시·평가 실행·설정 저장은 하지 않습니다.
- 아래 두 이미지는 실제 테스트 포털을 캡처해 식별자·본문을 가린 것입니다. 그 외 화면은 공식 문서 또는 별도 캡처 위치를 안내합니다.

### Amazon Bedrock - Agent 원본과 CloudWatch

- **AgentCore:** 승인 리전 → **Agents → 대상 Agent → Configuration**.
  - `DS-SY-07` **Model**, `DS-SY-11` **Type**, `BI-SY-16` **Versioned configurations**, `OE-SY-30` 상단 리전.
  - **Created date**는 선택한 버전의 생성 시각으로, `DM-SY-02`의 Agent 생성 시각이 아닙니다. **Last Updated**도 등록부 동기화 시각과 다릅니다.
  - 런타임 ID·인증·네트워크는 해당 리소스에서만 확인합니다. 화면에 없으면 승인된 [GetAgentRuntime](https://docs.aws.amazon.com/bedrock-agentcore-control/latest/APIReference/API_GetAgentRuntime.html)을 사용합니다. 하네스 ID·실행 역할 ARN을 다른 ID나 소유자로 입력하지 않습니다.
- **클래식 Agent:** [Bedrock 콘솔](https://console.aws.amazon.com/bedrock) → 승인 리전 → **Agents (classic) → 대상 Agent**. [상세 절차](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-view.html)에서 ID·시각·버전·별칭을 봅니다. 별칭·버전은 `Published`나 게시 승인과 다릅니다. 화면에 없는 시각은 승인된 [GetAgent](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent_GetAgent.html)로 확인합니다.
- **관측(참고):** [AgentCore Observability](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-view.html) → **Overview → 대상 Agent → Sessions / Traces**. CloudWatch **Alarms**에서 경보·작업을 확인합니다. 세션·오류·지연 시간을 등록부의 활성 사용자·실행 시간으로 변환하지 않습니다. [AWS 화면 예시: Figures 4~5](https://aws.amazon.com/blogs/mt/launching-amazon-cloudwatch-generative-ai-observability-preview/).

![AWS Bedrock AgentCore 상세의 Configuration, 리전, 버전, 생성 시각, 모델 확인 위치](portal/imgs/bedrock-agentcore-configuration.png)

### Snowflake Cortex - Snowsight

- **구성:** 승인 계정·역할 → **AI → Agent Studio → Agents → 대상 Agent → Configuration**. [공식 문서](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-manage)에서는 시작 메뉴를 **AI & ML → Agents**로 표기합니다.
  - `DM-SY-02`: **Last updated** 옆 정보 아이콘의 **Created on**. `DP-SY-23`: **Last updated**.
  - `BI-SY-16`: 오른쪽 위 [버전 이력](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-versioning). 기본 버전·별칭과 `DRAFT`를 구분합니다. **Publish**는 누르지 않습니다.
  - `BI-SY-17`: **General**의 설명 또는 **Instructions**의 지침 존재 여부만 확인합니다.
  - `OE-SY-34`: 상단 DB·스키마. 모델(`auto` 포함)·도구는 원본 설정으로 기록합니다. 화면에 없는 값은 승인된 [SQL 조회](https://docs.snowflake.com/en/sql-reference/commands-cortex-agent)로 확인합니다.
- **관측·평가(참고):** **Evaluations**에서 기존 평가, [**Observability**](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-monitor#view-cortex-agent-logs-in-snowsight)에서 기간·스레드·추적을 확인합니다. 스레드·턴·SQL 세션을 구분합니다. 직접 캡처가 없는 화면은 탭·기간만 담고 사용자·대화·요청 본문은 가립니다.

![Snowsight Agent 상세의 Configuration, 최근 수정 시각, 생성 시각 정보와 버전 이력 확인 위치](portal/imgs/snowflake-agent-configuration.png)

### Microsoft 원본 포털 - 환경·인증·모델·구독

- **Power Platform** (`DS-SY-05`, `OE-SY-30`): [관리 센터](https://admin.powerplatform.microsoft.com) → **Manage → Environments**에서 목록·지역 확인. **Security → Data and privacy → Data policy**의 [**Applied to** 화면](https://learn.microsoft.com/ko-kr/power-platform/admin/prevent-data-loss)에서 포함·제외를 대조하고 중복 환경은 한 번만 셉니다.
- **Copilot Studio·Agent Builder:** Copilot Studio의 **환경 → Agents → 대상 Agent → [Settings](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/settings-overview) / Tools**에서 모델·인증·공유·도구를 확인합니다. 기존 게시·평가 이력은 별도 화면에서 봅니다. Agent Builder는 원래 작성 화면의 제공 필드만 확인합니다.
- **Entra** (`DP-SY-20`, `OE-SY-31`): **Entra ID → Conditional Access → Policies → 기존 정책 → [Assignments](https://learn.microsoft.com/en-us/entra/identity/conditional-access/howto-target-agent-identities#assignments)**. 사용 설정과 개별 Agent ID 명시 여부를 확인합니다. 전체 Agent·청사진 대상이나 보고 전용은 같은 조건이 아닙니다.
- **Foundry:** 프로젝트에서 모델 배포 또는 Agent를 선택해 [콘텐츠 필터](portal/imgs/BI-SY-11.png), [평가](portal/imgs/BI-SY-09.png), [버전](portal/imgs/BI-SY-12.png)을 확인합니다. [네트워크](portal/imgs/DS-SY-05.png)는 Azure 리소스 설정에서 확인합니다.
- **Azure 구독:** **Monitor**의 [경보](portal/imgs/OE-SY-20.png)·[작업 그룹](portal/imgs/OE-SY-21.png), **Cost Management**의 [비용](portal/imgs/OT-SY-24.png)·[예산](portal/imgs/OT-SY-26.png)을 확인합니다.
- **Defender** (`OT-SY-37`): **Microsoft Defender for Cloud → Environment settings → 대상 구독 → [Defender plans](https://learn.microsoft.com/en-us/azure/defender-for-cloud/tutorial-enable-cspm-plan#enable-the-defender-cspm-plan)**. AI 서비스·Defender CSPM 및 CSPM **Settings**의 민감 데이터 검색을 확인합니다.

### ChatGPT Enterprise와 Claude Enterprise - 별도 참고로만 기록

- **ChatGPT Enterprise:** 작업 영역 → 프로필 → **Workspace settings → [GPTs](https://help.openai.com/en/articles/8555535)**에서 공유·외부 GPT·앱/작업 정책 확인. **Analytics**의 작업 영역·GPT 집계를 구분합니다.
- **Claude Enterprise:** 조직 → 프로필 → [**Analytics**](https://support.claude.com/en/articles/12883420-view-usage-analytics-for-team-and-enterprise-plans)에서 제품·기간 확인. 감사 증적은 조직 소유자에게 [승인된 내보내기](https://support.claude.com/en/articles/9970975-access-audit-logs)를 요청합니다.
- **공통:** 현재 자동 수집 범위 밖입니다. 작업 영역·조직 집계를 Agent별 값으로 환산하지 않습니다. 실제 캡처가 없어 직접 캡처할 때는 정책 상태·기간·지표 이름만 남깁니다.

## 항목별 확인

코드로 검색하세요. `참고만`은 같은 분모·조건이 아니므로 진단 점수에 합산하지 않는다는 뜻입니다.

| 항목 | 화면·확인할 값 | 수동 판정 시 주의 |
| --- | --- | --- |
| [DM-SY-01](checklist.md#dm-sy-01) | A - 목록과 상세를 대조해 등록 ID·플랫폼·생성 시각 확인 | 원본 플랫폼 목록은 등록 여부의 대체 근거가 아님 |
| [DM-SY-02](checklist.md#dm-sy-02) | 위 Bedrock·Snowsight 원본 상세에서 생성 시각을 확인한 뒤 B의 연결 레코드와 대조 | Microsoft 플랫폼은 원본 연결 시각 점검 대상 아님 |
| [DM-SY-03](checklist.md#dm-sy-03) | A - Agent 상세의 업무 분류가 1개 이상인지 확인 | UI에 분류가 없으면 빈 배열로 간주하지 않음 |
| [DM-SY-04](checklist.md#dm-sy-04) | A - Agent 목록에서 표시 이름이 있는 항목을 셈 | 원본 이름과 중앙 목록 표시 이름을 구별 |
| [DS-SY-05](checklist.md#ds-sy-05) | Power Platform 관리 센터 - 환경 목록과 데이터 정책의 포함·제외 환경 대조 | AWS·Snowflake의 데이터 보호 설정은 참고만 |
| [DS-SY-06](checklist.md#ds-sy-06) | A·B - 플랫폼, 패키지 유형, 연결 공급자·원본 저장소 대조 | 표시 이름으로 등록 출처를 판단하지 않음 |
| [DS-SY-07](checklist.md#ds-sy-07) | C - 모델 배포/Agent 설정의 모델·오케스트레이션, B - Bedrock 원본 모델 대조 | Snowflake 설정은 현행 분모 밖 |
| [DS-SY-08](checklist.md#ds-sy-08) | C - Azure 네트워크 경계 및 Copilot 인증·공유 범위, B - 연결 패키지 접근 범위 확인 | 설정과 실제 차단 테스트를 구별 |
| [DS-SY-09](checklist.md#ds-sy-09) | C - MCP 도구의 실행 승인과 활성 Copilot 커넥터 작업의 사용자 동의 확인 | 활성 작업이 없으면 미대상; 외부 도구 제어는 참고만 |
| [DS-SY-10](checklist.md#ds-sy-10) | C - 구성된 외부 도구 URL, B - Snowflake Agent endpoint의 HTTPS와 URL 내 인증정보 포함 여부 확인 | URL에 비밀이 있으면 값이나 화면을 남기지 않음 |
| [DS-SY-11](checklist.md#ds-sy-11) | 위 Bedrock·Snowsight 원본 상세에서 실행 유형 또는 엔진 식별자 확인 후 B와 대조 | 모델 이름만으로 실행 유형을 확정하지 않음 |
| [BI-SY-12](checklist.md#bi-sy-12) | A·B - 원본 게시 상태 또는 등록부 배포 상태 확인 | 등록됨과 게시·배포됨을 구별 |
| [BI-SY-13](checklist.md#bi-sy-13) | C - Foundry 프로젝트와 평가 대상 Copilot Agent의 평가 실행 목록에서 완료 여부 확인 | 원본 플랫폼의 유사 평가나 원래 평가 대상이 아닌 Agent는 참고만 |
| [BI-SY-14](checklist.md#bi-sy-14) | A - 관리자 사용 차단 여부를 확인 | 일반 사용자에게 보이지 않는다는 이유만으로 차단 판정하지 않음 |
| [BI-SY-15](checklist.md#bi-sy-15) | C - Foundry 모델 배포의 콘텐츠 필터 연결과 활성 상태 확인 | 외부 안전 정책은 이 지표에 합산하지 않음 |
| [BI-SY-16](checklist.md#bi-sy-16) | C - Foundry 버전, Copilot 게시 시각, B - 외부 원본 버전 확인 | 게시 요청 승인과 구별 |
| [BI-SY-17](checklist.md#bi-sy-17) | A·B - 설명 또는 적용 가능한 실행 지침 존재 확인 | 지침 내용과 비밀은 캡처에서 제거 |
| [BI-SY-18](checklist.md#bi-sy-18) | A - 배포 범위와 일부 배포 시 대상 확인 | 원본 플랫폼 공유 설정과 별도 |
| [BI-SY-19](checklist.md#bi-sy-19) | A - 상세 화면에서 이름·유형·허용 대상·버전 확인 | 화면에 없는 API 필드는 미확인 |
| [DP-SY-20](checklist.md#dp-sy-20) | C - Entra Agent ID·청사진 연결, B - 외부 원본 Agent ID 대조 | Agent Builder의 제품 ID를 Entra Agent ID로 대신하지 않음 |
| [DP-SY-21](checklist.md#dp-sy-21) | B - 한 연결에서 공급자·연결 ID·원본 Agent ID 조합별 등록 수 비교 | 표시 이름이 같다고 중복으로 보지 않음 |
| [DP-SY-22](checklist.md#dp-sy-22) | 위 Bedrock 버전·별칭 또는 Snowsight 버전 패널의 상태와 B의 `Published`를 구분해 확인 | 승인이나 Microsoft 플랫폼의 마지막 게시 시각은 대체 근거가 아님 |
| [DP-SY-23](checklist.md#dp-sy-23) | 위 Bedrock·Snowsight 원본 상세의 최종 수정 시각을 B의 연결 정의와 대조 | 연결 동기화나 중앙 등록부 수정 시각과 구별 |
| [OE-SY-24](checklist.md#oe-sy-24) | A - Agent 등록부에 소유자가 지정됐는지 확인 | 작성자나 외부 계정 관리자로 대신하지 않음 |
| [OE-SY-25](checklist.md#oe-sy-25) | A - 허용·배포·공유 대상의 사용자·그룹 집계 각각 확인 | 하나의 공유 목록으로 세 집계를 대신하지 않음 |
| [OE-SY-26](checklist.md#oe-sy-26) | A - 동일 테넌트의 완료된 두 등록부 스냅샷 비교 | 단일 화면 캡처로 변경 이력을 대신하지 않음 |
| [OE-SY-27](checklist.md#oe-sy-27) | C - Azure ID·역할·키 설정과 Copilot Agent 인증 방식 확인 | 이기종 IAM 설정은 참고만; 키 값은 조회하지 않음 |
| [OE-SY-28](checklist.md#oe-sy-28) | C - Azure Monitor 경보 규칙의 활성 상태와 AI 계정 적용 범위 대조 | 외부 모니터링 경보는 이 분모 밖 |
| [OE-SY-29](checklist.md#oe-sy-29) | C - AI 대상 경보에서 작업 그룹 연결 및 수신자 존재 확인 | 수신자 주소는 가리고 전송 성공을 추론하지 않음 |
| [OE-SY-30](checklist.md#oe-sy-30) | C - Azure 지역·작업 영역 보존 설정 또는 Power Platform 환경 지역, B - Bedrock 원본 지역 확인 | Snowflake의 유사 지역·보존 설정은 참고만 |
| [OE-SY-31](checklist.md#oe-sy-31) | Microsoft Entra 관리 센터 - 조건부 액세스의 사용 상태 및 명시 대상 Agent ID 대조 | 대상 ID가 없는 플랫폼은 미대상; 보고 전용은 사용 설정 아님 |
| [OE-SY-32](checklist.md#oe-sy-32) | A - 같은 30일 기간의 Agent별 활성 사용자 값 존재 여부 확인 | 값이 표시되지 않으면 0 또는 미사용으로 판단하지 않음 |
| [OE-SY-33](checklist.md#oe-sy-33) | A - Agent의 허용 대상이 일부 또는 없음인지 확인 | 배포 상태를 허용 상태로 대신하지 않음 |
| [OE-SY-34](checklist.md#oe-sy-34) | B - Bedrock 런타임 또는 Snowflake DB·스키마를 연결 정의와 대조 | 플랫폼 자체에 다른 범위 개념이 있더라도 현행 기준에 합산하지 않음 |
| [OT-SY-35](checklist.md#ot-sy-35) | A - 중앙 등록부 생성·수정 시각의 순서와 관측 시각 대조 | 원본 생성·수정 시각과 별도 |
| [OT-SY-36](checklist.md#ot-sy-36) | C - Cost Management 비용 내역에서 동일 기간·통화의 단일 Agent 귀속 금액 확인 | 공유 비용·다른 통화·외부 청구 금액을 근거 없이 합산하지 않음 |
| [OT-SY-37](checklist.md#ot-sy-37) | Defender for Cloud 환경 설정에서 대상 구독의 AI·CSPM 플랜과 민감 데이터 검색 확인 | 다른 공급자의 민감 데이터 검색은 참고만 |
| [OT-SY-38](checklist.md#ot-sy-38) | C - 대상 Azure 구독의 예산에서 실제·예측 알림 각각 확인 | 다른 제품의 예산이나 예약 할인은 이 지표에 합산하지 않음 |
| [OT-SY-39](checklist.md#ot-sy-39) | A - 최근 30일 세션 수가 명시된 Agent를 셈 | 다른 기간이나 전체 세션 합계로 대신하지 않음 |
| [OT-SY-40](checklist.md#ot-sy-40) | A - 최근 30일 예외 값이 명시된 Agent를 셈 | 오류 로그가 화면에 보이지 않는 것을 예외 0으로 간주하지 않음 |
| [OT-SY-41](checklist.md#ot-sy-41) | A - 최근 30일 실행 시간 값이 명시된 Agent를 셈 | 가동률이나 세션 길이로 대신하지 않음 |

별도 캡처가 없는 항목은 해당 포털 절차의 캡처 대상을 기준으로 보완합니다. 필드가 화면에 표시되지 않으면 `화면 미확인`으로 남기고, 공식 문서가 읽기 API에서만 제공한다고 확인한 경우에만 `API 전용`으로 기록합니다.
