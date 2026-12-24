# EASM 거버넌스 진단-수집 시스템

EASM(Enterprise Agent Service Management) 진단-수집 시스템은 **Agent 구성·기록을 읽기 전용으로 수집**해 Excel·PPT·JSON을 만듭니다. 
진단 앱은 쓰기·삭제·비밀 조회를 하지 않습니다.

> **고객 사전 준비**
> - **Azure · Microsoft Entra:** Step 1·3·4는 **Global Administrator** 또는 **Privileged Role Administrator** 권한이 필요합니다.
> - **AWS · Snowflake 사용 시:** Step 1에서 AWS Organizations 관리 계정 / Snowflake `ACCOUNTADMIN` 권한이 필요합니다.
> - **MS 수집 담당자:** 고객이 Step 4에서 만든 EASM 전용 사용자(Global Reader - 전역 읽기 권한자)로 수집합니다.

- [항목별 수동 확인 가이드](docs/checklist.md): 41개 항목의 평가 기준, 수동 확인 절차, Bedrock·Snowflake 등 포털 스크린샷
- [API 참고](docs/api-notes.md): API·권한·평가 기준·이기종 문제 해결
- [PPTX 작성 지침](docs/pptx-skill.md): Excel 근거와 보고서 템플릿 규칙
- [개발용 데모](demo/README.md): 고객 진단과 분리된 테스트 환경

## 지원 Agent 플랫폼

| 플랫폼 | 수집 경로 | 평가 범위·조건 |
| --- | --- | --- |
| Microsoft Foundry | Azure·Foundry 읽기 API | Agent·모델·도구·평가·운영 구성 |
| Copilot Studio | Power Platform 인벤토리·기존 평가 읽기 API | 모델·접근·커넥터·게시·소유자 등 제공 필드 |
| Microsoft 365 Copilot Agent Builder | Power Platform 인벤토리 읽기 API | 구성·게시·소유자·평가 기록. Entra Agent ID 평가는 제외 |
| Amazon Bedrock Agents Classic·AgentCore | Agent 365 연결·동기화 후 Graph 패키지 API | 모델·접근·버전·소유자·원본 연결·리전·30일 활동 관측(Observability) 기록 |
| Snowflake Cortex Agents | Agent 365 연결·동기화 후 Graph 패키지 API | 접근·HTTPS endpoint·버전·소유자·원본 연결 기록. |

## 진행 순서

1. **고객 · M365 관리 센터:** Bedrock·Snowflake를 쓰는 경우에만 연결
2. **MS · Codespaces:** 인증서 생성 후 ZIP·공개 인증서를 고객에게 전달
3. **고객 · Azure Portal:** 진단 앱 등록, 공개 인증서 업로드
4. **고객 · 터미널·Entra:** 읽기 권한 부여, EASM 전용 사용자 만들기, 파일 3개를 MS에 전달
5. **MS · Codespaces 및 Excel:** 수집, 인터뷰 점수 입력, PPT 확정
6. **고객/MS:** 결과 검토, 권한·키·데이터 정리

<details>
<summary><a id="step-1"></a><b><span style="font-size: 1.25em;">Step 1. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #d6f5f2; color: #24292f;">[M365 Admin Center]</span> - Agent 365 Connected platforms</span></b></summary>

- **적용 대상:** Amazon Bedrock 또는 Snowflake Cortex를 쓰는 경우에만 진행합니다. 쓰지 않으면 Step 2로 이동합니다.
- **인증 방식:** Bedrock은 **저장된 자격 증명(Stored credential)**, Snowflake는 키 없는 **워크로드 ID 페더레이션(WIF / Secretless)** 을 사용합니다.

### ① 단독 스크립트 다운로드 (1회)

- 터미널(AWS CLI 또는 로컬 Bash)에서 스크립트를 다운로드합니다.

```bash
curl -fL https://raw.githubusercontent.com/wonsungso/ms-easm-project/main/scripts/setup_connected_platform.py -o setup_connected_platform.py
```

### ② Amazon Bedrock - AWS Organization 일괄 연동 (Stored credential 기본 · Observability 포함)

- AWS Organizations **관리 계정**으로 AWS CLI 로그인 후 명령을 1회 실행합니다.
  - 관리 계정: 최소 권한 읽기 전용 IAM 사용자 `EASM-Agent365-OrgSync-User`(`organizations:ListAccounts` + `sts:AssumeRole`만 허용)
  - 조직 전체: `EASM-Agent365-OrgSync-Role` (관리 계정 스택 + StackSet, Bedrock·AgentCore·CloudWatch Logs Insights 읽기 전용)
  - `--region`에 에이전트 배포 리전을 쉼표로 나열합니다(첫 리전에 전역 IAM 스택 1회 배포).

```bash
python3 setup_connected_platform.py aws-stored \
  --region "ap-northeast-2,ap-northeast-1" \
  --apply
```

- 배포 완료 후 관리 계정에서 액세스 키를 발급합니다.
  - 비밀 키는 M365 연결 폼에만 직접 입력하고 파일·채팅·저장소에 보관하지 않습니다(종료 시 `cleanup-apply`로 자동 삭제).

```bash
aws iam create-access-key --user-name EASM-Agent365-OrgSync-User
```

- [연결된 플랫폼](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform) → **연결 추가 → 플랫폼 → Amazon Bedrock**에서 아래 값을 입력하고 **다음**을 누릅니다.
  - **연결 대상:** `전체 조직` / **계정 간 역할 이름:** `EASM-Agent365-OrgSync-Role`
  - **지역:** 에이전트 배포 리전 전체 선택 (예: Seoul, Tokyo)
  - **제외된 계정:** 미사용·중지 계정 ID (공백 없이 쉼표 구분)
  - **로그인 방법:** `저장된 자격 증명` → 발급한 **액세스 키 ID** · **비밀 액세스 키** 입력

![Agent 365 Amazon Bedrock 전체 조직 저장된 자격 증명 설정 화면](docs/portal/imgs/wif-aws-stored-access.png)

- **구성**에서 연결 이름(`EASM-AWS-Org-StoredCred`)과 **`에이전트 관측 가능성 데이터 수집`** 체크를 확인한 뒤 **다음 → 연결**합니다.
  - 동기화가 `Succeeded`가 되면 CloudWatch `aws/spans` 및 AgentCore 로그가 레지스트리의 **총 세션 수**·**마지막 사용**에 반영됩니다.
  - `활성` 탭 시계열 차트는 별도 리포트 배치 집계 후 표시됩니다.

![Agent 365 구성 단계의 에이전트 관측 가능성 데이터 수집 활성화](docs/portal/imgs/wif-aws-observability.png)

![Agent 365 Amazon Bedrock 전체 조직 저장된 자격 증명 동기화 완료](docs/portal/imgs/wif-aws-stored-org.png)

<details>
<summary>참고 - AWS Bedrock 워크로드 ID 페더레이션(WIF / Secretless) 연동 방법 (키 없음 · 현재 Activity 수집 미지원)</summary>

> **참고:** 현재 Agent 365(preview)는 Bedrock WIF 연결의 활동 수집을 미지원합니다([공식 안내](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/connected-platforms-amazon-bedrock)). 키 없는 인벤토리 동기화만 필요할 때 사용합니다.

- [연결된 플랫폼](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform) → **연결 추가 → Amazon Bedrock**에서 **워크로드 ID 페더레이션(권장) → 템플릿 없이 AWS 설정**을 펼쳐 `ID 공급자 URL`·`주체(sub)`를 복사합니다.
- AWS Organizations **관리 계정**에서 WIF 스택과 StackSet을 배포합니다.
  - `EASM-Agent365-Bedrock-Keyless` (`CREATE_COMPLETE`)
  - `EASM-Agent365-Bedrock-OrgTarget-Mgmt` (`CREATE_COMPLETE`)
  - StackSet `EASM-Agent365-Bedrock-OrgTarget` (`SUCCEEDED`)

```bash
python3 setup_connected_platform.py aws \
  --tenant-id "<테넌트 ID>" \
  --subject-id "<주체(sub) ID>" \
  --scope organization \
  --region "ap-northeast-2,ap-northeast-1" \
  --apply
```

![AWS CloudFormation EASM Secretless 스택 배포 완료](docs/portal/imgs/wif-aws-cfn.png)

- M365 **액세스** 단계에서 아래 값을 입력하고 **다음 → 구성(`EASM-AWS-Org-Secretless`) → 연결**합니다.
  - **연결 대상:** `전체 조직` / **계정 간 역할:** `EASM-Agent365-OrgSync-Role` / **지역:** 배포 리전 전체 선택
  - **인증:** `워크로드 ID 페더레이션(권장)`
  - **관리 계정 ID:** `<12자리 AWS 관리 계정 ID>` (예: `123456789012`) / **수임 역할:** `EASM-Agent365-KeylessSync-Role`

![Agent 365 Amazon Bedrock 전체 조직 액세스 및 워크로드 ID 페더레이션 설정](docs/portal/imgs/wif-aws-access.png)

![Agent 365 Amazon Bedrock 전체 조직 WIF 및 Observability 연동 완료](docs/portal/imgs/wif-aws-org.png)

</details>

### ③ Snowflake Cortex - Multi-Account 연동 (WIF / Secretless · 계정 전체)

- [연결된 플랫폼](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform) → **연결 추가 → 플랫폼 → Snowflake AI**에서 아래 값을 입력합니다.
  - **계정 식별자:** `<조직-계정>` / **DB·스키마:** 공란(계정 전체)
  - **웨어하우스:** Snowsight **Manage → Compute → Warehouses**에서 확인한 이름
  - **인증:** **워크로드 ID 페더레이션(권장)** → [서비스 사용자가 신뢰하는 값](docs/portal/imgs/wif-snowflake-trust.png)에서 **발급자**(`--tenant-id`)·**제목**(`--subject-id`) 복사. **대상 그룹**이 기본값과 다르면 `--audience`로 지정합니다.

![Snowflake 신규 연결의 계정 범위, 웨어하우스, WIF 선택 화면](docs/portal/imgs/wif-snowflake.png)

- 같은 웨어하우스 이름으로 아래 명령을 실행해 계정별 WIF SQL을 생성합니다.

```bash
python3 setup_connected_platform.py snowflake \
  --tenant-id "<테넌트 ID>" \
  --subject-id "<주체(sub) ID>" \
  --account "<조직-계정1>" --account "<조직-계정2>" \
  --warehouse "<웨어하우스명>"
```

- 각 계정의 Snowsight SQL 워크시트에서 생성된 SQL을 **`ACCOUNTADMIN`** 역할로 실행합니다. 권한 부여가 성공했는지 확인하고 마지막 조회에서 `OIDC`·`ACTIVE` 상태를 확인합니다.

![Snowflake Snowsight EASM Secretless OIDC 역할·서비스 사용자 적용 확인](docs/portal/imgs/wif-snowflake-snowsight.png)

- **액세스 → 다음 → 구성**에서 연결 이름과 자동 가져오기 방식을 지정하고 **에이전트 관측 가능성 데이터 수집**을 선택합니다. **다음 → 검토**에서 계정 전체, WIF, **가시성**을 확인한 뒤 **연결**합니다.
  - **연결 이름 예:** `EASM-Snowflake-Example-Secretless` (`Example`을 계정별 별칭으로 변경)
  - **설명 예(선택):** `계정 전체 WIF 연결 및 에이전트 관측 가능성 데이터 수집`
  - 기존 계정 전체 연결과 같은 계정에 중복 연결을 만들 수 없습니다.

![Snowflake 구성 화면의 연결 이름·설명 입력 예시와 관측 가능성 체크박스](docs/portal/imgs/wif-snowflake-observability.png)

### ④ 최종 동기화 확인

- [연결된 플랫폼](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)에서 모든 연결이 **`정상`** 이고 에이전트 수가 일치하는지 확인합니다.

![Agent 365 AWS Organization 및 Snowflake Multi-Account Secretless 연결 정상 상태](docs/portal/imgs/wif-a365-healthy.png)

<details>
<summary>참고 - 단일 AWS 계정 · 복수 Snowflake JSON · EASM 리소스 목록 · 문제 해결</summary>

- **단일 AWS 계정:** `--scope organization` 대신 `--scope single` 사용 (`--no-observability`로 관측 제외 가능).
- **AWS SCP 리전 제한:** IAM 역할은 글로벌 리소스이므로 SCP 허용 리전으로 `--region` 지정 후 미사용 계정은 `제외된 계정`에 입력합니다.
- **Snowflake JSON 파일:** 계정별 웨어하우스가 다르면 `--accounts-file` JSON으로 일괄 생성합니다.
- **생성 리소스:** AWS `EASM-Agent365-*` 스택·StackSet·역할·사용자 / Snowflake `EASM_AGENT365_ROLE`, `AGENT365_SERVICE`(커넥터 고정명).
- 상세 옵션·문제 해결은 [API 참고 - 이기종 Agent](docs/api-notes.md#이기종-agent)를 참조하세요.

![AWS CloudFormation StackSet 조직 멤버 계정 배포 완료](docs/portal/imgs/wif-aws-stackset.png)

</details>

</details>

<details>
<summary><b><span style="font-size: 1.25em;">Step 2. <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> - 환경·인증서 준비</span></b></summary>

- **Codespaces:** 저장소 **Code → Codespaces → Create codespace**를 엽니다.
- **인증서 생성:** 아래 명령을 실행하고 개인키 암호를 안전하게 보관합니다.

```bash
umask 077
repo_dir="/workspaces/ms-easm-project"
test -f "$repo_dir/pyproject.toml" || { echo "저장소 경로를 확인하세요." >&2; exit 1; }
cert_dir="$HOME/.config/easm-agent/auth-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$HOME/.config/easm-agent"
mkdir -m 700 "$cert_dir" || exit 1
openssl req -x509 -newkey rsa:3072 -sha256 -days 90 \
  -subj '/CN=easmagent-diagnostic' \
  -keyout "$cert_dir/private-key.pem" -out "$cert_dir/public-cert.pem"
cat "$cert_dir/private-key.pem" "$cert_dir/public-cert.pem" > "$cert_dir/diagnostic.pem"
chmod 600 "$cert_dir/private-key.pem" "$cert_dir/diagnostic.pem"
mkdir -p "$repo_dir/.easm-agent"
printf '%s\n' "$cert_dir/diagnostic.pem" > "$repo_dir/.easm-agent/certificate-path"
cd "$cert_dir"
```

- **고객 전달:** [**customer-setup.zip**](docs/downloads/customer-setup.zip)과 `public-cert.pem`을 전달합니다.
  - [ZIP 직접 다운로드](https://raw.githubusercontent.com/wonsungso/ms-easm-project/main/docs/downloads/customer-setup.zip)

</details>

<details>
<summary><b><span style="font-size: 1.25em;">Step 3. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 진단 앱 등록</span></b></summary>

- **앱 등록:** [Azure Portal](https://portal.azure.com) → **Microsoft Entra ID → 앱 등록 → 새 등록**
  - 이름: `easmagent-diagnostic` / 계정 유형: **Single tenant**

![앱 등록 위치](docs/imgs/07-register-sp.png)

- **ID 기록:** **개요**에서 **Tenant ID**·**Client ID**를 기록합니다(SP ID는 자동 조회).

![앱 ID 확인 위치](docs/imgs/08-sp-overview.png)

- **인증서 등록:** **인증서 및 암호 → 인증서 업로드**에서 `public-cert.pem`을 올립니다.

![공개 인증서 업로드](docs/imgs/09-upload-certificate.png)

- **MS 전달:** Tenant ID, Client ID, 승인 구독 ID 목록을 전달합니다.

</details>

<details>
<summary><b><span style="font-size: 1.25em;">Step 4. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 읽기 권한 설정 · EASM 전용 사용자</span></b></summary>

- **준비:** Python 3.11+·Azure CLI가 있는 Bash 터미널에서 **Global Administrator** 또는 **Privileged Role Administrator**(PIM이면 먼저 활성화)로 진행합니다.

### ① 도구 내려받기

- [**customer-setup.zip**](docs/downloads/customer-setup.zip)을 내려받아 압축을 풉니다.

```bash
curl -fL https://raw.githubusercontent.com/wonsungso/ms-easm-project/main/docs/downloads/customer-setup.zip -o customer-setup.zip
python3 -m zipfile -e customer-setup.zip customer-setup
cd customer-setup
```

### ② 설정 파일 만들기

- `<...>` 부분만 바꿉니다. Client ID는 Step 3의 **애플리케이션(클라이언트) ID**입니다.

```bash
cat > setup.json <<'EOF'
{
  "tenant_id": "<고객 테넌트 ID>",
  "subscription_ids": [
    "<승인 구독 1 ID>",
    "<승인 구독 2 ID>",
    "<승인 구독 3 ID>"
  ],
  "account_type": "service-principal",
  "account_name": "easmagent-diagnostic",
  "client_id": "<진단 앱의 애플리케이션(클라이언트) ID>"
}
EOF
```

### ③ 읽기 권한 부여

- 아래 3줄을 순서대로 실행합니다. 읽기 권한만 부여하며 리소스는 만들지 않습니다.

```bash
bash setup.sh login
bash setup.sh apply --agent365-reader
bash setup.sh report-reader
```

- `확인됨`이 표시되면 완료입니다.

![고객 VM 권한 설정 성공 결과 예시](docs/imgs/20-customer-setup-success.png)

### ④ EASM 전용 사용자 만들기

- MS 담당자가 수집에 사용할 계정입니다. 기존 직원 계정을 쓰지 않습니다.
- [Microsoft Entra 관리 센터](https://entra.microsoft.com) → **사용자 → 모든 사용자 → 새 사용자 → 새 사용자 만들기**에서 사용자를 만듭니다(예: `easm-reader@<고객 도메인>`).

![새 사용자 메뉴에서 새 사용자 만들기 선택](docs/imgs/24-entra-new-user.png)

- **역할 및 관리자 → Global Reader (전역 읽기 권한자) → 할당 추가**에서 그 사용자를 선택합니다. PIM 적격 할당이면 수집 전에 활성화합니다.

![전역 읽기 권한자 역할의 할당 추가 버튼](docs/imgs/25-entra-add-assignment.png)

- 다른 역할(Global Administrator, Azure 구독 IAM 등)은 부여하지 않습니다. 암호는 승인된 방법으로 MS 담당자에게 직접 전달합니다.

### ⑤ MS에 전달

- `customer-setup` 폴더의 **파일 3개**를 승인된 채널로 전달합니다.
  - `setup.json`
  - `report-reader.json`
  - `copilot-evaluation-reader.json`

<details>
<summary>참고 - 부여 권한 전체 목록 · Azure CLI 설치 · 오류 대응</summary>

| 종류 | 권한 전체 이름 | 부여 범위 |
| --- | --- | --- |
| Azure | `Reader`, `Cost Management Reader`, `Log Analytics Reader`, `Security Reader` | 승인 구독 |
| Foundry 사용자 지정 역할 | `EASMAgent Foundry Evidence Reader v2` | 승인 구독(프로젝트 상속) |
| Graph 애플리케이션 권한 | `AgentIdentity.Read.All`, `AgentIdentityBlueprint.Read.All`, `Application.Read.All`, `CopilotPackages.Read.All` | 테넌트(관리자 동의) |
| 위임 읽기 앱 2종(`report-reader`) | 조건부 액세스용 `AgentIdentity.Read.All`·`Policy.Read.All`(관리자 동의), Copilot 평가용 `CopilotStudio.MakerOperations.Read`(수집 사용자 동의). 비밀·인증서 없음 | 테넌트 / 수집 사용자 |
| EASM 전용 사용자 | Entra `Global Reader`(전역 읽기 권한자) | 테넌트 |

- **Azure CLI 설치 (Ubuntu/Debian):** 없는 경우 설치 후 `bash setup.sh login`을 재실행합니다([공식 안내](https://learn.microsoft.com/cli/azure/install-azure-cli-linux?pivots=apt)).

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl
set -o pipefail
curl -fsSL https://aka.ms/InstallAzureCLIDeb | sudo bash
az version
```

- **계획만 미리 보기:** `bash setup.sh plan --agent365-reader`
- **SP 조회 실패 시:** 로그인 테넌트와 `setup.json`의 `client_id` 일치를 확인합니다(기존 앱 재생성 금지).

```bash
client_id="$(python3 -c 'import json; print(json.load(open("setup.json"))["client_id"])')"
az account show --query tenantId -o tsv
az ad sp show --id "$client_id" --query '{name:displayName,clientId:appId}' -o table
```

- **Graph 동의 실패 시:** PIM에서 **Privileged Role Administrator** 또는 **Global Administrator** 활성화 후 재실행합니다.

```bash
bash setup.sh login --login-resource graph
bash setup.sh apply --agent365-reader
```

</details>

<details>
<summary>권한 확인 화면 펼치기 - Azure 역할·Foundry·Graph</summary>

- **구독 → 액세스 제어(IAM)**에서 진단 앱 역할을 확인하고 누락 시에만 추가합니다.

![Azure Reader 역할 선택 위치](docs/imgs/10-reader-role.png)

- **Foundry:** 스크립트가 생성한 **EASMAgent Foundry Evidence Reader v2**를 확인합니다.

![Foundry 사용자 지정 읽기 역할 선택](docs/imgs/17-foundry-reader.png)

- **Graph:** **Entra → 앱 등록 → 진단 앱 → API 사용 권한**에서 4개 권한·동의를 확인합니다.

![Graph 읽기 권한 3개와 관리자 동의 위치](docs/imgs/12-entra-consent.png)

![진단 앱과 구독 범위 확인](docs/imgs/11-reader-review.png)

![Cost Management Reader 선택](docs/imgs/14-cost-reader.png)

![Log Analytics Reader 선택](docs/imgs/15-log-reader.png)

![Security Reader 선택](docs/imgs/16-security-reader.png)

- **Foundry DataActions 3개:** `agents/read`, `evaluations/read`, `assets/read`

![Foundry JSON에서 읽기 DataActions 전체 이름 3개 확인](docs/imgs/18-foundry-permissions.png)

![관리자 동의 확인](docs/imgs/19-entra-confirm.png)

![Graph 읽기 권한 3개 승인 완료 확인](docs/imgs/13-entra-granted.png)

</details>

</details>

<details>
<summary><a id="step-5"></a><b><span style="font-size: 1.25em;">Step 5. <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> - 수집·보고서 확정</span></b></summary>

### ① 자동 수집 실행

- **전달받은 파일:** 고객이 Step 4에서 보낸 `setup.json`, `report-reader.json`, `copilot-evaluation-reader.json`을 사용합니다.
- **Codespaces:** **Step 2에서 사용한 동일 Codespaces 터미널**의 저장소 루트에서 실행합니다.
- **설정 저장:** `report-reader.json`·`copilot-evaluation-reader.json`은 저장소의 `.easm-agent/`에 저장합니다. `setup.json`은 편집기에 붙여 넣고 **Ctrl+S 저장 → 터미널 Enter**를 누릅니다.
- **인증 입력:** Azure CLI와 수집 중 표시되는 위임 로그인은 모두 고객이 만든 **EASM 전용 사용자**로 진행합니다. `[입력 대기]`에서 진단 SP 인증서의 개인키 암호를 입력합니다.
  - Step 2 인증서 경로는 자동으로 찾으며, Windows는 `python3` 대신 `python`을 사용합니다.
- **첫 수집 전 확인:** Power Platform 환경·DLP와 Copilot 평가 이력이 고객 기준 목록과 맞는지 대조합니다. Global Reader (전역 읽기 권한자) 만으로 전체 범위가 보장되지는 않습니다.

```bash
(
set -e
cd /workspaces/ms-easm-project
test -f pyproject.toml
test -f scripts/collect_assessment.py
mkdir -p .easm-agent
code .easm-agent/setup.json
read -r -p "setup.json을 Ctrl+S로 저장한 뒤 여기서 Enter를 누르세요: "

tenant_id="$(python3 -c 'import json, uuid; print(uuid.UUID(json.load(open(".easm-agent/setup.json", encoding="utf-8-sig"))["tenant_id"]))')"
python3 -m scripts.certificate_path

# Step 4의 EASM 전용 사용자로 로그인 (동일 계정·테넌트 세션이 있으면 생략)
az login --tenant "$tenant_id" --use-device-code --allow-no-subscriptions

# 통합 수집·보고서 생성 실행
python3 -m scripts.collect_assessment --require-complete
)
```

- **산출물 확인 (`output/<타임스탬프>/`):**
  - `raw-data-<타임스탬프>.json` (수집 원본·증적)
  - `AI Agent Governance Readiness 진단 결과 보고서 (프로세스·System 통합)_<수집일>.xlsx`
  - 같은 이름의 `.pptx` (Excel 기반 System 증적 전용 15장 보고서)
  - 새 수집에는 예시 답변을 넣지 않습니다. 인터뷰 응답·문서 실사·수동 점수는 별도 입력 원본을 지정하지 않으면 미입력으로 남습니다.

![Codespaces 점검·수집 완료 예시](docs/imgs/21-codespaces-collection-success.png)

### ② Excel 수동 입력 및 System PPT 갱신

- Excel의 **`4_프로세스 점수`** 에 점수(F), 증적 `Y`(G/H/I), 근거(M)를 입력합니다.
- 수동(`△`) 항목은 `2c_수집 매트릭스`를 `△`로 바꾸고 **`3_SE 판정`** J열(`1~5`)을 입력합니다.
- 수동 점수와 인터뷰는 통합 Excel에만 반영됩니다. 기본 PPTX는 API로 수집한 System 증적만 사용하며, 아래 명령으로 재생성할 수 있습니다.

```bash
easm-agent deck --output-dir output --customer "<고객사명>"
```

- **보고 디자인:** 수집·`package`·`deck` 결과 PPT에 자동 적용합니다(색·Arial·글자 크기·바닥글). 본문 텍스트·표·노트는 바꾸지 않고 페이지 번호는 현재 쪽만 표시합니다. 로고·표지 이미지는 저장소에 넣지 않으며 `.easm-agent/design-reference.pptx`(git 제외)가 있으면 자동으로 가져옵니다.

<details>
<summary>참고 - 통합 수집 동작 · 위임 인증 · 점수 보정 규칙</summary>

- **자동 수집 역할 분리:** 진단 SP에는 관리자 역할을 부여하지 않습니다.
  - **EASM 전용 사용자 위임 로그인:** Copilot 인벤토리·평가, Power Platform 환경·DLP, 조건부 액세스, Microsoft Purview Audit 라이선스 읽기
  - **Purview:** 테넌트의 Audit Premium 라이선스 신호만 자동 확인합니다. 사용자 할당·감사 활성화·DSPM for AI 정책은 확인하지 않습니다.
  - **진단 SP (인증서):** Foundry, Entra, Agent 365, 비용·로그·보안 읽기
- **실행·종료 코드:** `--require-complete`는 위임 API 사전 검증과 월별 Azure 비용을 포함합니다.
  - `0` 정상 / `2` 부분 수집·판정 보류(`NOT_CHECKED`는 대상 없음). 미완료 시 `.easm-agent/collection`에 기록하고 이전 보고서를 유지합니다.
- **위임 앱 재사용:** 조건부 접근·Copilot 평가 앱 설정은 `.easm-agent/report-reader.json`과 `copilot-evaluation-reader.json`에 저장됩니다([API 참고](docs/api-notes.md#관리자-읽기-내보내기)).
- **PPTX · 채점 규칙:** [템플릿](docs/assessment-report-template.pptx)과 [PPTX 작성 지침](docs/pptx-skill.md)을 따르며 LLM을 호출하지 않습니다.
  - 문서 증적 없음 최대 2점, 시스템 증적 없음 최대 3점. 프로세스 점수가 실측보다 **1.5점+ 높고 신뢰도 보통 이상**이면 실측 + 1.0으로 보정합니다.
- **수동 입력 보존:** `--interview-workbook "<수정한 Excel>"` 사용 시 수동 점수·`△`를 유지합니다. 확인 절차는 `2_SE 원천데이터` I열과 [점검 가이드](docs/checklist.md)를 보세요.

</details>

</details>

<details>
<summary><b><span style="font-size: 1.25em;">Step 6. <span style="background-color: #e5dcf7; color: #24292f;">[고객/MS 공동]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> / <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 결과 검토·정리</span></b></summary>

### ① 결과 검토

- **범위·등급:** `1_진단 개요`·`2_SE 원천데이터`·`2c_수집 매트릭스`·`3_SE 판정`을 확인합니다.
- **매트릭스 표기:** `○` 자동 / `△` 수동 / `X` 조회 실패 / `미대상` 범위 밖
- **보고서·증적:** `7_보고서 산출`과 `8_수집결과 근거`~`8c_필드누락사유`를 검토합니다.

### ② 종료 후 정리

#### 고객이 할 일

- **리소스 일괄 정리:** Step 4의 `customer-setup` 폴더에서 아래 두 명령을 실행합니다.
  - 삭제 대상: 진단 앱·SP, 승인 구독 IAM 역할, 미사용 Foundry 역할, 위임 읽기 앱 2종, AWS `EASM-*` 스택·StackSet(`--skip-aws`로 제외 가능)
  - Snowflake는 정리 SQL(`snowflake-cleanup/`)이 만들어지며, 각 계정 Snowsight(`ACCOUNTADMIN`)에서 직접 실행합니다.

```bash
bash setup.sh cleanup-plan
bash setup.sh cleanup-apply
```

- **IAM·Entra 확인:** 승인 구독 IAM 역할을 먼저 회수하고 잔여 앱·SP·동의를 확인합니다.
  - Foundry 역할은 다른 활성·적격 할당이 없을 때만 삭제합니다.
- **EASM 전용 사용자:** Global Reader (전역 읽기 권한자) 역할을 회수하고, 계정은 고객 보존 정책에 따라 비활성화하거나 삭제합니다.
- **M365 연결:** 동기화가 불필요하면 [연결된 플랫폼](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)에서 `EASM-*` 연결을 삭제합니다.
- **AWS 단독 정리:** `python3 setup_connected_platform.py cleanup-aws --region <리전> --apply`
- **마무리:** ZIP·인증서·임시 PIM을 종료합니다.

#### MS가 할 일

- 개인키·`certificate-path`와 보관 기간이 지난 결과를 삭제합니다.

</details>

## 점검 항목 (System Evidence 41개)

- **기준·계산:** [criteria.yaml](config/criteria.yaml) · [점검 가이드](docs/checklist.md) (앱·도구·미귀속 패키지 제외)
- **단계 번호:** Demand `01~04` / Design `05~11` / Build `12~19` / Deploy `20~23` / Operate `24~34` / Optimize `35~41`
- **충족률 등급:** **L1** 0% / **L2** 0% 초과 및 80% 미만 / **L3** 80% 이상 및 90% 미만 / **L4** 90% 이상 및 100% 미만 / **L5** 100%
- **미확인 처리:** 미조회·빈 분모는 `null`(판정 보류)로 두고 평균에서 제외합니다.
- **특수 수집:** `OE-SY-26`은 `registry-snapshots` 2개 스냅샷 비교, DLP·환경은 관리자 신원으로 자동 내보냅니다.

<details>
<summary>41개 점검 항목과 수집 방법 펼치기</summary>

| 코드 | 영역 | 점검 내용 | 수집 방법 | 수집 |
| --- | --- | --- | --- | --- |
| [DM-SY-01](docs/checklist.md#dm-sy-01) | 1. Demand | Agent 관리 인벤토리 등록·기본정보 완전성 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |
| [DM-SY-02](docs/checklist.md#dm-sy-02) | 1. Demand | 외부 연결 에이전트의 원본 플랫폼 생성 시각 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph | ✅ |
| [DM-SY-03](docs/checklist.md#dm-sy-03) | 1. Demand | 등록 패키지 업무 분류 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph | ✅ |
| [DM-SY-04](docs/checklist.md#dm-sy-04) | 1. Demand | 등록 Agent 거버넌스 유형 메타데이터 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph | ✅ |
| [DS-SY-05](docs/checklist.md#ds-sy-05) | 2. Design | Power Platform 환경의 데이터 정책(DLP) 적용 | Power Platform 관리 센터 → 관리(Manage) → 환경(Environments) / 보안(Security) → 데이터 및 개인 정보(Data and privacy) → 데이터 정책(Data policy) | ✅ |
| [DS-SY-06](docs/checklist.md#ds-sy-06) | 2. Design | Agent 등록 출처·플랫폼 유형 식별 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |
| [DS-SY-07](docs/checklist.md#ds-sy-07) | 2. Design | 플랫폼별 모델·오케스트레이션 구성 | Foundry → 모델(Models) → 배포(Deployments) / Copilot Studio → 설정(Settings) / Agent 365 Graph → Bedrock 모델 | ✅ |
| [DS-SY-08](docs/checklist.md#ds-sy-08) | 2. Design | Azure·Copilot·외부 연결 Agent의 접근 범위 제한 구성 | Azure Portal → AI 계정 → 네트워킹(Networking) / Copilot Studio → 설정(Settings) / Agent 365 Graph → 연결 상세 | ✅ |
| [DS-SY-09](docs/checklist.md#ds-sy-09) | 2. Design | 도구 승인·사용자 동의 구성 | Foundry·Copilot Studio → 에이전트(Agents) → 대상 → 도구(Tools) | ✅ |
| [DS-SY-10](docs/checklist.md#ds-sy-10) | 2. Design | 외부 도구·Agent URL의 HTTPS 사용(인증정보 미포함) | Foundry → 에이전트(Agents) → 대상 → 도구(Tools) / Agent 365 Graph → Snowflake endpoint | ✅ |
| [DS-SY-11](docs/checklist.md#ds-sy-11) | 2. Design | 외부 연결 Agent의 실행 유형·엔진 식별 | Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph | ✅ |
| [BI-SY-12](docs/checklist.md#bi-sy-12) | 3. Build | Agent 등록·게시·배포 상태 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |
| [BI-SY-13](docs/checklist.md#bi-sy-13) | 3. Build | Foundry Agent 버전과 완료 평가 연결 | Foundry → 에이전트(Agents) ID·버전 / 평가(Evaluations) → 완료 실행 | ✅ |
| [BI-SY-14](docs/checklist.md#bi-sy-14) | 3. Build | Agent 관리자 사용 차단 상태 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |
| [BI-SY-15](docs/checklist.md#bi-sy-15) | 3. Build | 콘텐츠 필터 정책 연결 | Foundry → 가드레일(Guardrails) / 모델(Models) → 배포(Deployments) | ✅ |
| [BI-SY-16](docs/checklist.md#bi-sy-16) | 3. Build | 플랫폼별 Agent 버전·게시 기록 | Foundry → 에이전트(Agents) 버전 / Copilot Studio → 게시 기록 / Agent 365 Graph → 연결 버전 | ✅ |
| [BI-SY-17](docs/checklist.md#bi-sy-17) | 3. Build | Agent 설명·실행 지침 메타데이터 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph | ✅ |
| [BI-SY-18](docs/checklist.md#bi-sy-18) | 3. Build | Agent 조직 배포 범위 구성 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph | ✅ |
| [BI-SY-19](docs/checklist.md#bi-sy-19) | 3. Build | Agent 365 도구·커넥터 카탈로그 공개 범위 통제 | Microsoft 365 관리 센터 → 에이전트(Agents) → 도구(Tools) / Agent 365 Graph | ✅ |
| [DP-SY-20](docs/checklist.md#dp-sy-20) | 4. Deploy | Azure·Copilot Agent의 Entra 청사진 또는 외부 원본 ID 연결 | Entra → 에이전트(Agents) → 에이전트 ID(Agent identities)·청사진(Agent blueprints) / Agent 365 Graph → 원본 연결 | ✅ |
| [DP-SY-21](docs/checklist.md#dp-sy-21) | 4. Deploy | 외부 연결 Agent 원본 ID 중복 등록 여부 | Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph | ✅ |
| [DP-SY-22](docs/checklist.md#dp-sy-22) | 4. Deploy | 외부 연결 Agent의 원본 생성·수정·수집 시각 순서 검증 | Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph | ✅ |
| [DP-SY-23](docs/checklist.md#dp-sy-23) | 4. Deploy | 등록 Agent의 Entra Agent ID 연결 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph | ✅ |
| [OE-SY-24](docs/checklist.md#oe-sy-24) | 5. Operate | 등록 Agent 소유자 지정 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |
| [OE-SY-25](docs/checklist.md#oe-sy-25) | 5. Operate | Agent 허용·배포·공유 대상 구분 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph | ✅ |
| [OE-SY-26](docs/checklist.md#oe-sy-26) | 5. Operate | Agent 중앙 등록부 변경 이력 추적 | Agent 365 Graph → 동일 테넌트의 등록부 API 스냅샷 2개 비교 | ✅ |
| [OE-SY-27](docs/checklist.md#oe-sy-27) | 5. Operate | Azure·Copilot Agent의 인증 구성(관리 ID·키 비활성) | Azure Portal → AI 계정 → ID(Identity) / IAM / Copilot Studio → 설정(Settings) → 인증 | ✅ |
| [OE-SY-28](docs/checklist.md#oe-sy-28) | 5. Operate | AI 리소스 활성 경보 범위 | Azure Portal → 모니터(Monitor) → 경고(Alerts) → 경고 규칙(Alert rules) | ✅ |
| [OE-SY-29](docs/checklist.md#oe-sy-29) | 5. Operate | AI 경보의 작업 그룹·수신자 연결 | Azure Portal → 모니터(Monitor) → 경고(Alerts) → 대상 규칙 → 작업(Actions) / 작업 그룹(Action groups) | ✅ |
| [OE-SY-30](docs/checklist.md#oe-sy-30) | 5. Operate | 플랫폼별 지역·보존 구성 정보 | Azure Portal → AI 계정·Log Analytics / Power Platform → 관리(Manage) → 환경(Environments) / Agent 365 Graph → Bedrock 리전 | ✅ |
| [OE-SY-31](docs/checklist.md#oe-sy-31) | 5. Operate | 조건부 액세스의 명시적 Agent ID 대상 구성 | Entra → 조건부 액세스(Conditional Access) → 정책(Policies) → 대상 정책 → 할당(Assignments) | ✅ |
| [OE-SY-32](docs/checklist.md#oe-sy-32) | 5. Operate | 등록 Agent 30일 운영 지표 가용성 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |
| [OE-SY-33](docs/checklist.md#oe-sy-33) | 5. Operate | 차단되지 않은 Agent의 전체 공개 범위 점검 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 사용자(Users) / Agent 365 Graph | ✅ |
| [OE-SY-34](docs/checklist.md#oe-sy-34) | 5. Operate | 연결 원본 런타임·DB 범위 식별 | Microsoft 365 관리 센터 → 에이전트(Agents) → 설정(Settings) → 연결된 플랫폼(Connected platforms) / Agent 365 Graph | ✅ |
| [OT-SY-35](docs/checklist.md#ot-sy-35) | 6. Optimize | 등록 Agent 생성·수정·수집 시각 순서 정합성 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 세부 정보(Details) / Agent 365 Graph | ✅ |
| [OT-SY-36](docs/checklist.md#ot-sy-36) | 6. Optimize | AI 비용의 단일 Agent 귀속 | Azure Portal → Cost Management → 비용 분석(Cost analysis) | ✅ |
| [OT-SY-37](docs/checklist.md#ot-sy-37) | 6. Optimize | AI 민감 데이터 노출 점검 구성 | Azure Portal → Defender for Cloud → 환경 설정(Environment settings) → Defender 플랜(Defender plans) | ✅ |
| [OT-SY-38](docs/checklist.md#ot-sy-38) | 6. Optimize | 구독 예산·실제·예측 경보 구성 | Azure Portal → Cost Management → 예산(Budgets) | ✅ |
| [OT-SY-39](docs/checklist.md#ot-sy-39) | 6. Optimize | 최근 30일 세션 관측 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 활성(Activity) / Agent 365 Graph | ✅ |
| [OT-SY-40](docs/checklist.md#ot-sy-40) | 6. Optimize | 세션이 관측된 Agent의 예외 지표 0 기록 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 대상 → 활성(Activity) / Agent 365 Graph | ✅ |
| [OT-SY-41](docs/checklist.md#ot-sy-41) | 6. Optimize | 등록 Agent 30일 활성 사용자 관측 | Microsoft 365 관리 센터 → 에이전트(Agents) → 모든 에이전트(All agents) → 레지스트리(Registry) / Agent 365 Graph | ✅ |

</details>


41개 System Evidence는 모두 읽기 API로 판정하며 필수 값 미확인은 판정 보류로 둡니다(`OE-SY-32` 가용성, `OT-SY-39~41` 세션·예외·활성 사용자).

## Agent 365 수집 항목

Graph의 **등록 패키지**를 대상으로 하며 미제공 필드는 `null`로 남깁니다. 별도 API 범위는 [지원 플랫폼](#지원-agent-플랫폼)을 참고하세요.

### 등록부 공통 필드

- **식별·버전:** 패키지·Entra Agent·앱 ID, 이름, 플랫폼, 버전, 생성·수정 시각
- **관리·배포:** 소유자 수, 허용·배포·공유 대상 수, 차단 상태, 거버넌스 유형
- **분류·설명:** 지원 호스트, MCP·Skill 유형, 업무 분류, 민감도, 설명 존재 여부
- **활동·증적:** 30일 사용자·세션·실행 시간·예외, 마지막 사용 시각, 누락 사유

### Bedrock·Snowflake 연결 정의

- **원본 대조:** Agent·연결·런타임·엔진·DB·스키마 식별자는 SHA256으로 보존합니다.
- **구성·상태:** 모델·리전·하위 유형, 원본 게시·버전·생성·수정 시각을 확인합니다.
- **내용·연결:** 지침·설명·URL 존재 여부와 HTTPS 여부만 선별합니다(원문 미저장).

연결 정의는 원본 서비스 전체 설정이 아니며, 필드별 한계는 [API 참고](docs/api-notes.md#이기종-agent)에 정리했습니다.

## 개발 참고

- **기준·설정 지정:** `collect --criteria config/criteria.yaml --config config/custom-config.yaml`
- **고객용 ZIP 갱신:** `python -m scripts.package_customer_setup` ([customer-setup.zip](docs/downloads/customer-setup.zip))
- **템플릿 갱신:** `python -m scripts.merge_assessment --source docs/assessment-result-template.xlsx --output <새-템플릿.xlsx>` ([PPT 템플릿](docs/assessment-report-template.pptx))
- **검사:** `python -m pytest -q`, `python -m ruff check src scripts demo tests`

<details>
<summary>Excel·PPT 보고서만 다시 만들기</summary>

| 목적 | 명령 |
| --- | --- |
| 원본 JSON에서 Excel·PPT 재생성(수동 입력 보존, Azure 호출 없음) | `easm-agent package --output-dir "<실행 폴더>"` |
| 다른 수동 입력 원본으로 재생성 | `easm-agent package --output-dir "<실행 폴더>" --interview-workbook "<수동 입력 원본.xlsx>"` |
| 수동 입력 원본을 보존하며 새로 수집 | `easm-agent collect --interview-workbook "<수동 입력 원본.xlsx>" --output-dir output` |
| Excel의 System 증적으로 PPT만 갱신 | `easm-agent deck --output-dir output --customer "<고객사명>"` |
| System 증적·결합 결과와 Excel 근거 추출 | `easm-agent report-values --workbook "<결과.xlsx>" --output "<새 매핑.json>"` |

기본 대상은 최신 실행 폴더이며 `package`는 새 기준·관리자 증적을 판정에 반영할 때 `--reassess`를 지정합니다.

</details>

<details>
<summary>개발용 데모 실행</summary>

고객 진단에는 필요 없으며 승인된 테스트 환경에서만 실행합니다. AWS·Snowflake 데모는 [이기종 데모 배포](demo/connected-platforms.md)를 따릅니다.

```bash
bash demo/run.sh --apply
bash demo/run.sh --apply --collect
```

첫 명령의 수집은 나중에 수동 실행합니다. 자세한 내용은 [demo/README.md](demo/README.md)를 참고하세요.

</details>
