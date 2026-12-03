# EASM 거버넌스 진단·수집

EASM(Enterprise Agent Service Management)은 **Agent 구성·기록을 읽기 전용으로 수집**하여 Excel·PPT·JSON을 만듭니다.
진단 앱은 쓰기·삭제·비밀 조회를 하지 않으며, 권한 설정·배포·정리는 승인된 관리자만 수행합니다.

## 지원 Agent 플랫폼

| 플랫폼 | 수집 경로 | 평가 범위·조건 |
| --- | --- | --- |
| Microsoft Foundry | Azure·Foundry 읽기 API | Agent·모델·도구·평가·운영 구성 |
| Copilot Studio | Power Platform 인벤토리·기존 평가 읽기 API | 모델·접근·커넥터·게시·소유자 등 제공 필드 |
| Microsoft 365 Copilot Agent Builder | Power Platform 인벤토리 읽기 API | 구성·게시·소유자·평가 기록. Entra Agent ID 평가는 제외 |
| Amazon Bedrock Agents Classic·AgentCore | Agent 365 연결·동기화 후 Graph 패키지 API | 모델·접근·버전·소유자·원본 연결·리전 기록 |
| Snowflake Cortex Agents | Agent 365 연결·동기화 후 Graph 패키지 API | 접근·HTTPS endpoint·버전·소유자·원본 연결 기록. 활동 관측은 문서상 미지원 |

미제공·조회 실패는 `null`과 사유로 남깁니다. **플랫폼 지원은 41개 항목의 충족을 뜻하지 않습니다.**

| 문서 | 내용 |
| --- | --- |
| 아래 Step 1~6 | 준비·연결·수집·결과 확인·정리 |
| [점검 항목 상세](docs/checklist.md) | 항목별 계산 방식·한계·확인 화면 |
| [API 참고](docs/api-notes.md) | API·권한·평가·PPT 작성 계약 |
| [PPTX 작성 지침](docs/pptx-skill.md) | Excel 근거·템플릿 제목 보존·제언 문장 작성 기준 |
| [이기종 에이전트 설정](docs/connected-platforms.md) | 기존 AWS·Snowflake 워크로드 연결·화면별 설정 |
| [개발용 데모](demo/README.md) | 개발·검증 전용 테스트 환경. 고객 진단에는 불필요 |

## 진행 순서

| 순서 | 담당 | 실행 위치 | 할 일 |
| --- | --- | --- | --- |
| 1(이기종 선택) | <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> | <span style="background-color: #d6f5f2; color: #24292f;">[M365 Admin Center]</span> | 연결 전용 읽기 자격 증명 준비, Agent 365 연결·동기화 |
| 2 | <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> | <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> 터미널 | 인증서 생성, 고객용 ZIP·공개 인증서 전달 |
| 3 | <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> | <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> 브라우저 - Azure Portal | 진단 앱 등록, 공개 인증서 업로드 |
| 4 | <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> | <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> Bash 터미널 | 읽기 권한 설정, `setup.json` 반환 |
| 5 | <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> | <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> 터미널·로컬 Excel | 검증·수집, 인터뷰 점수 입력 후 PPT 확정 |
| 6 | <span style="background-color: #e5dcf7; color: #24292f;">[고객/MS 공동]</span> | <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> / <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> | 결과 검토, 권한 회수·키·데이터 정리 |

<a id="step-1"></a>

## Step 1. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #d6f5f2; color: #24292f;">[M365 Admin Center]</span> - Agent 365 Connected platforms

**AWS·Snowflake 사용 시에만 수행합니다.** [설정 안내](docs/connected-platforms.md)에 따라 연결 전용 읽기 자격 증명을 준비합니다.

[관리 센터](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)의 **Agents → All Agents → Connected platforms**에서 **Validate → Save → Sync agents**를 실행합니다.
기존 연결은 재사용하고 Preview 활동 수집은 별도 승인 없이 켜지 않습니다.

`Success`·`Healthy`와 대상 목록을 확인합니다. Step 5 통합 명령은 Agent 365도 읽습니다. 동기화 성공과 API 조회 성공은 별개입니다.

## Step 2. <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> - 환경·인증서 준비

- **환경 준비:** 저장소 **Code → Codespaces → Create codespace**에서 엽니다.
- **인증서 생성:** 아래 명령을 실행하고 개인키 암호는 안전하게 보관합니다.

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

- **고객 전달:** 프로젝트에 포함된 [**customer-setup.zip**](docs/downloads/customer-setup.zip) 파일과 위에서 만든 **public-cert.pem**을 전달합니다.
- **ZIP 직접 다운로드:** [https://raw.githubusercontent.com/wonsungso/ms-easm-project/main/docs/downloads/customer-setup.zip](https://raw.githubusercontent.com/wonsungso/ms-easm-project/main/docs/downloads/customer-setup.zip)

## Step 3. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 진단 앱 등록

- **앱 등록:** [Azure Portal](https://portal.azure.com) → **Microsoft Entra ID → 앱 등록 → 새 등록**. 이름은 `easmagent-diagnostic`, 계정 유형은 **Single tenant**입니다.

![앱 등록 위치](docs/imgs/07-register-sp.png)

- **ID 확인:** **개요**에서 Tenant ID와 Client ID를 기록합니다. SP 개체 ID는 Step 4 스크립트가 자동 조회합니다.

![앱 ID 확인 위치](docs/imgs/08-sp-overview.png)

- **인증서 등록:** **인증서 및 암호 → 인증서 → 인증서 업로드**에서 받은 `public-cert.pem`을 등록합니다.

![공개 인증서 업로드](docs/imgs/09-upload-certificate.png)

- **MS에 전달:** Tenant ID, Client ID, 승인 구독 ID 목록.

## Step 4. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 읽기 권한 설정

고객 VM의 Bash 터미널에서 아래 권한을 **모두 부여**합니다. Azure 역할과 Graph 권한은 별개입니다.

| 종류 | 권한 전체 이름 | 부여 범위 |
| --- | --- | --- |
| Azure | `Reader` | 승인 구독 |
| Azure | `Cost Management Reader` | 승인 구독 |
| Azure | `Log Analytics Reader` | 승인 구독 |
| Azure | `Security Reader` | 승인 구독 |
| Foundry 사용자 지정 역할 | `EASMAgent Foundry Evidence Reader v2` | 승인 구독의 프로젝트에 상속 |
| Graph 애플리케이션 권한 | `AgentIdentity.Read.All` | 테넌트, 관리자 동의 필요 |
| Graph 애플리케이션 권한 | `AgentIdentityBlueprint.Read.All` | 테넌트, 관리자 동의 필요 |
| Graph 애플리케이션 권한 | `Application.Read.All` | 테넌트, 관리자 동의 필요 |
| Graph 애플리케이션 권한 | `CopilotPackages.Read.All` | Agent 365 등록부, 관리자 동의·Agent 365 라이선스 필요 |

Python 3.11 이상·Azure CLI·Bash와 구독 역할 설정·Entra 동의 권한이 필요합니다. **진단 앱에는 Owner·Contributor를 부여하지 않습니다.**

고객 측 담당자가 Graph 애플리케이션 권한에 관리자 동의를 부여할 때는 기본 제공 Entra 역할 기준 **Privileged Role Administrator** 또는 **Global Administrator**가 필요합니다. PIM으로 작업 기간에만 활성화할 수 있으며, 구독 Owner만으로는 Graph 관리자 동의를 할 수 없습니다.

**Azure CLI가 없는 Ubuntu/Debian VM:** 아래 [공식 설치](https://learn.microsoft.com/cli/azure/install-azure-cli-linux?pivots=apt)를 먼저 실행합니다. `root` 계정은 `sudo`를 생략합니다. 다른 배포판은 공식 문서의 해당 설치 방법을 사용합니다.

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
set -o pipefail
curl -fsSL https://aka.ms/InstallAzureCLIDeb | sudo bash
az version
```

`az version`이 정상 출력되면 `bash setup.sh login`을 다시 실행합니다. DNS 오류가 나면 VM의 네트워크·DNS부터 확인합니다.

받은 [**customer-setup.zip**](docs/downloads/customer-setup.zip)을 사용하거나 아래 HTTPS 주소로 다운로드한 뒤 압축을 해제합니다.

```bash
curl -fL https://raw.githubusercontent.com/wonsungso/ms-easm-project/main/docs/downloads/customer-setup.zip -o customer-setup.zip
python3 -m zipfile -e customer-setup.zip customer-setup
cd customer-setup
```

- **설정값 입력:** 아래 ID를 고객 환경의 값으로 바꾸어 `setup.json`을 생성합니다. `client_id`는 앱 개요의 **애플리케이션(클라이언트) ID**이며 개체 ID가 아닙니다. `account_name`은 실제 앱 이름과 일치해야 합니다.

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

- **권한 설정 실행:** 로그인 후 적용합니다. 이미 같은 테넌트에 로그인했다면 `login`은 생략합니다.

```bash
bash setup.sh login
bash setup.sh apply --agent365-reader    # 읽기 권한 부여·관리자 동의 후 setup.json 저장
```

`plan`은 선택 사항입니다. 변경 전 계획만 보려면 `bash setup.sh plan --agent365-reader`를 실행합니다. 앱·SP 존재나 권한을 검증하지는 않습니다.

- **Client ID에 해당하는 SP 조회 실패 시:** 설정의 Client ID와 로그인 테넌트를 확인합니다. 기존 앱을 다시 만들거나 다른 SP로 대체하지 않습니다.

```bash
client_id="$(python3 -c 'import json; print(json.load(open("setup.json"))["client_id"])')"
az account show --query tenantId -o tsv
az ad sp show --id "$client_id" --query '{name:displayName,clientId:appId}' -o table
```

테넌트가 다르면 `setup.json`의 `tenant_id`를 확인하고 `bash setup.sh login`부터 재실행합니다. 올바른 ID로도 조회되지 않으면 관리자에게 앱·SP 존재, 디렉터리 읽기 권한과 생성 직후 전파 상태를 확인받습니다.

- **완료 확인:** 권한 `확인됨`과 `setup.json` 저장 메시지를 확인합니다. 아래는 승인 구독 3개 예시입니다.

![고객 VM 권한 설정 성공 결과 예시](docs/imgs/20-customer-setup-success.png)

- **Graph 동의 실패 시:** PIM의 **Privileged Role Administrator 또는 Global Administrator** 활성화 후 재실행합니다.

```bash
bash setup.sh login --login-resource graph
bash setup.sh apply --agent365-reader
```

완료된 **`setup.json`만 MS에 반환**합니다. 관리자 인증 정보는 전달하지 않으며 개인키는 MS가 보관합니다. Azure·Entra 관리자는 같은 파일로 이어서 작업합니다.

아래 화면은 확인용입니다. **스크립트 성공 후 같은 권한을 다시 부여하지 않습니다.**

<details>
<summary>권한 확인 화면 펼치기 - Azure 역할·Foundry·Graph</summary>

**구독 → 액세스 제어(IAM)**에서 진단 앱의 역할을 확인하고 누락 시에만 관리자가 추가합니다.

![Azure Reader 역할 선택 위치](docs/imgs/10-reader-role.png)

**Foundry:** 스크립트가 생성한 **EASMAgent Foundry Evidence Reader v2**를 확인합니다.

![Foundry 사용자 지정 읽기 역할 선택](docs/imgs/17-foundry-reader.png)

**Graph:** **Entra → 앱 등록 → 진단 앱 → API 사용 권한**에서 위 표의 4개 애플리케이션 권한과 관리자 동의를 확인합니다. 아래 캡처는 기본 3개 권한 예시이며 `CopilotPackages.Read.All`도 별도로 확인합니다.

![Graph 읽기 권한 3개와 관리자 동의 위치](docs/imgs/12-entra-consent.png)

나머지 Azure 역할도 같은 IAM 화면에서 확인합니다.

![진단 앱과 구독 범위 확인](docs/imgs/11-reader-review.png)

![Cost Management Reader 선택](docs/imgs/14-cost-reader.png)

![Log Analytics Reader 선택](docs/imgs/15-log-reader.png)

![Security Reader 선택](docs/imgs/16-security-reader.png)

- **Foundry 권한 확인:** **View → JSON** 또는 **Permissions → DataActions**에서 아래 읽기 권한 3개만 있는지 확인합니다.

| Foundry DataActions 전체 이름 |
| --- |
| `Microsoft.CognitiveServices/accounts/AIServices/agents/read` |
| `Microsoft.CognitiveServices/accounts/AIServices/evaluations/read` |
| `Microsoft.CognitiveServices/accounts/AIServices/assets/read` |

![Foundry JSON에서 읽기 DataActions 전체 이름 3개 확인](docs/imgs/18-foundry-permissions.png)

![관리자 동의 확인](docs/imgs/19-entra-confirm.png)

![Graph 읽기 권한 3개 승인 완료 확인](docs/imgs/13-entra-granted.png)

권한 누락 항목은 **판정 보류**이며 보완 후 다시 수집합니다.
</details>

<a id="step-5"></a>

## Step 5. <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> - 수집·보고서 확정

[통합 명령](scripts/collect_assessment.py)은 관리자 읽기 → 진단 SP 수집 → 평가·보고서 생성을 수행합니다.

### 관리자 실행 명령

**① 고객 VM에서** Step 4 결과를 복사합니다. 개인키·관리자 인증 정보는 옮기지 않습니다.

```bash
# 현재 위치: /root/customer-setup
cat setup.json
```

**② Step 2에서 사용한 동일 Codespaces 터미널에서 아래 블록을 실행합니다.** 저장소 루트로 이동한 뒤 편집기에 JSON을 붙여 넣고 **Ctrl+S로 저장 → 터미널에서 Enter**를 누릅니다. 파일 탭은 닫지 않아도 됩니다. 기존 파일은 대상 테넌트·앱부터 확인합니다.

경로가 다르면 `ls /workspaces`로 폴더명을 확인하고 아래 경로만 바꿉니다. `.easm-agent/setup.json`은 **저장소 아래 파일**이며 고객 VM·인증서 폴더의 파일과는 다릅니다.

```bash
(
set -e
cd /workspaces/ms-easm-project
test -f pyproject.toml
test -f scripts/collect_assessment.py
mkdir -p .easm-agent
code .easm-agent/setup.json
read -r -p "setup.json을 Ctrl+S로 저장한 뒤 여기서 Enter를 누르세요: "

# 저장 후 설정에서 테넌트 ID 읽기
tenant_id="$(python3 -c 'import json, uuid; print(uuid.UUID(json.load(open(".easm-agent/setup.json", encoding="utf-8-sig"))["tenant_id"]))')"
python3 -m scripts.certificate_path

# 고객 테넌트에 이미 로그인했다면 생략
az login --tenant "$tenant_id" --use-device-code --allow-no-subscriptions

# 승인된 관리자가 조건부 접근·평가 읽기 앱 준비 - 기존 동일 구성 재사용
python3 -m scripts.setup_report_reader --tenant-id "$tenant_id" --apply --include-copilot-evaluations

# 수집은 이 명령 하나로 실행
python3 -m scripts.collect_assessment --require-complete
)
```

Step 2 인증서 경로는 자동으로 찾으며 암호만 입력합니다. Windows에서는 `python -m scripts.collect_assessment --require-complete`를 사용합니다.

**실제 진단에는 `--require-complete`를 사용합니다.** 두 읽기 앱 설정을 먼저 확인하고, Copilot 평가 등 위임 API가 미완료면 진단 SP 수집 전에 중단합니다. Copilot 평가는 대상 에이전트의 기존 평가를 읽을 수 있는 사용자로 인증합니다. 월별 Azure 비용 이력은 이 모드에서 자동 조회하며, 일반 수집에서는 `--report-cost-history`로 요청할 수 있습니다.

새 결과는 수집 이슈가 없고 대상 구독과 월별 비용 이력 검증이 끝나야 출력 폴더에 반영됩니다. 미완료 결과는 `.easm-agent/collection`의 해당 실행에 남고, `--clean-output`을 지정해도 이전 보고서는 보존됩니다. 정상 조회된 빈 Copilot 평가 목록은 권한 오류와 구분합니다.

`[입력 대기]`에서는 인증서 암호를 입력합니다(화면에 표시 안 됨). 실제 수집은 `[3/4]`에서 시작하며 15초마다 경과시간을 출력합니다. 경과시간은 완료율·API 성공을 뜻하지 않습니다.

인증서 경로 오류는 `.easm-agent/certificate-path`를 확인합니다. 파일이 여러 개면 앱에 업로드한 공개 인증서와 일치하는 `diagnostic.pem`의 절대경로를 기록합니다. 인증서를 임의 재생성하거나 최신 파일로 추정하지 않습니다.

경로·JSON 오류 시 중단합니다. 조건부 접근 읽기 앱은 `AgentIdentity.Read.All`·`Policy.Read.All`, 별도 평가 읽기 앱은 `CopilotStudio.MakerOperations.Read`만 사용합니다. 조건부 접근 읽기 앱의 최초 준비에는 별도 위임 권한 관리자 동의가 필요하며, 이미 승인된 동일 구성은 재사용합니다. 표시되는 기기 코드로 각각 인증합니다. 평가 앱은 사용자 동의를 사용하며 테넌트 전체 동의를 추가하지 않습니다. **진단 SP에는 관리자 역할을 주지 않습니다.**

| 자동 수행 | 실행 신원·조건 |
| --- | --- |
| Copilot 인벤토리·기존 평가, 환경·DLP, 조건부 접근 읽기 | 승인된 관리자 Azure CLI 로그인. 항목에 필요한 Global Reader·AI Reader·Power Platform 읽기 권한 필요 |
| Foundry·Entra·Agent 365·비용·로그·보안 읽기 | Step 4에서 준비한 진단 SP와 기존 인증서. 구독은 setup.json 범위 사용 |
| 41개 항목 점검·Excel·PPT·JSON 생성 | 미조회·권한 부족·빈 분모는 null·사유 유지. 새 평가 실행·리소스 배포·역할 부여 없음 |

Codespaces는 `.devcontainer` 준비가 완료되어야 합니다. 관리자 사용자의 Copilot·Power Platform 읽기 권한과 라이선스도 별도 확인합니다. 설정·역할만으로 모든 API의 성공을 보장하지 않습니다.

`--temporary-certificate`는 **승인된 진단 앱 소유 관리자 전용**입니다. 임시 공개 인증서를 추가·회수하고 개인키는 저장소 밖에서 보관·정리합니다. 상세 옵션은 [API 참고](docs/api-notes.md#관리자-읽기-내보내기)를 따릅니다.

평가 API 권한 거부 시 `evaluation_cli`·`evaluation_project`의 기존 승인 CLI로 한 번 재시도합니다. 429·일시 장애도 재시도하지만, 실제 권한·라이선스 부재는 사유·판정 보류로 남깁니다. 권한은 자동 추가하지 않습니다.

읽기 앱 설정은 `.easm-agent/report-reader.json`·`.easm-agent/copilot-evaluation-reader.json`에 저장하며 같은 테넌트의 다음 수집에서 재사용합니다. 평가 읽기는 Windows CLI 없이 Codespaces의 기기 코드 인증으로 실행합니다. 앱을 직접 지정하려면 `--evaluation-client-id`를 사용합니다. 권한·사용자 동의·Agent 접근이 없으면 실패를 그대로 기록합니다.

![Codespaces 점검·수집 완료 예시](docs/imgs/21-codespaces-collection-success.png)

| 실행 폴더의 파일 | 용도 |
| --- | --- |
| `raw-data-<타임스탬프>.json` | 수집 원본·증적·메타데이터 |
| `AI Agent Governance Readiness 진단 결과 보고서 (프로세스·System 통합)_<수집일>.xlsx` | System Evidence 41개 항목·수동 입력·증적, 총 18개 시트 |
| 같은 보고서명의 `.pptx` | Excel 기반 27장 결과 보고서. 인터뷰 입력 전에는 잠정본 |

기본 PPTX는 **Excel 기반 경영진 보고서**이며 별도 사본을 만들지 않습니다. [템플릿](docs/assessment-report-template.pptx)의 제목·디자인과 [PPTX 작성 지침](docs/pptx-skill.md)을 따릅니다. 근거 시트·셀·인터뷰 원문은 발표자 노트에 기록하며, 수동 입력을 API 검증 결과로 표시하지 않습니다. 자동 생성은 LLM을 호출하지 않으며 지침 변경 시 코드·검증도 함께 수정합니다.

종료 코드: `0` 정상, `2` 부분 수집·판정 보류. 설정·템플릿·쓰기 오류는 실패입니다. `NOT_CHECKED`는 대상 없음·프로젝트 미지정이며 수집을 계속합니다.

### 중요 - 인터뷰 입력 후 PPT 재생성

**인터뷰 54개는 수동 평가**이며, [평가 기준](config/criteria.yaml)의 System Evidence 41개는 별도로 집계합니다.

| 구분 | 입력·결과 위치 |
| --- | --- |
| System Evidence 41개 | `2_SE 원천데이터` F열에 확인된 측정값 또는 미확인·미대상 상태를 표시. 상태 문구는 숫자·점수로 계산하지 않음. 채점 대상인 △ 항목의 수동 점수는 `3_SE 판정` J열에 입력 |
| 인터뷰 54개 | `4_프로세스 점수` F열 응답 점수, G/H/I열 문서·시스템·개선 이력 확인, M열 근거 |
| 문서·인용 | `5_문서 실사`, `6_인터뷰 기록` |
| 수집 증적 | 뒤에 추가되는 `8_수집결과 근거`, `8a_수집 Raw 데이터`, `8b_수집이슈 Raw 데이터`, `8c_필드누락사유` |

API 분자·분모는 수정하지 않습니다. △ 수동 판정과 API 원천은 구분합니다.

| 순서 | 작업 |
| --- | --- |
| 1 | 해당 실행의 Excel을 **다운로드**하여 로컬 Excel로 열기 |
| 2 | `4_프로세스 점수` F열에 `1`~`5`, G/H/I에 확인한 증적만 `Y`, M에 근거 입력 |
| 3 | 저장 후 실행 폴더에 **같은 이름으로 덮어쓰기** |
| 4 | 아래 `deck` 명령 실행 후 인터뷰 완료 수·잠정 표시 확인 |

```bash
easm-agent deck --output-dir output --customer "<고객사명>"
```

**`deck`은 Azure에 접속하지 않으며 입력 점수·원본 JSON을 변경하지 않습니다.** 로컬 실행은 JSON·Excel이 있는 폴더를 지정합니다.

- 문서 증적이 없으면 최대 2점, 시스템 증적이 없으면 최대 3점이며 인터뷰 답변만으로는 Level 3 이상을 주지 않습니다.
- 빈칸·`N/A`는 평균에서 제외합니다. 미입력 영역은 실측 기준 잠정값이며 목표는 Level 3입니다.
- 관점 점수는 질문 평균, 영역 점수는 4개 관점 평균입니다. 프로세스 점수가 실측보다 **1.5점 이상 높고 단계 신뢰도가 보통 이상**이면 실측 + 1.0으로 보정합니다. 6개 영역 확정 전에는 종합 점수를 잠정 표시합니다.

## Step 6. <span style="background-color: #e5dcf7; color: #24292f;">[고객/MS 공동]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> / <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 결과 검토·정리

| Excel 시트 | 확인할 내용 |
| --- | --- |
| 0_안내 · 1_진단 개요 · 1a_플랫폼 기준 | 진단·라이선스·플랫폼별 ID·구성 상태. 생성·게시·원본 연결 확인은 실행 성공과 별개 |
| 2_SE 원천데이터 · 2a_월별 추이 · 2b_세부 내역 | 분자·분모, 생성월·구성·Agent 상세, Azure 비용의 현재 인벤토리 매칭 |
| 2c_수집 매트릭스 | 항목 × 플랫폼 수집 방식과 측정 범위·미측정 사유 |
| 3_SE 판정 · 3a_단계 신뢰도 | 41개 항목의 등급·충족률·판정 근거, 단계별 판정 수·신뢰도·보정 적용 |
| 4_프로세스 점수 · 5_문서 실사 · 6_인터뷰 기록 | 인터뷰 54개 점수·문서 확인·인용 입력 |
| 7_보고서 산출 · 7a_보고서 산출(범위·신뢰도) | 단계 점수·보정, 보고서별 근거, 항목별 측정 범위·신뢰도 |
| 8_수집결과 근거 | 플랫폼·Agent/리소스·SY·판정으로 필터. 이름·`원본 필드` 링크는 해당 대상의 전체 설정 범위를 선택하여 이동 |
| 8a_수집 Raw 데이터 | 대상별 필드·값·조회 사유·증적. `원본 레코드` 링크로 하단 원형 보존 표 이동 |
| 8b_수집이슈 Raw 데이터 · 8c_필드누락사유 | 조회 실패·자료 부족 원인 |

**수집 방식 표기(2c_수집 매트릭스)**

| 표기 | 의미 |
| --- | --- |
| ○ | 자동수집. 승인된 위임 사용자의 API 조회 파일 포함 |
| △ | 운영자 직접 확인. 해당 항목의 수동 점수를 최종 판정에 반영 |
| X | 수집 대상이지만 조회 실패·권한 부족·필수 값 미확인으로 값을 확보하지 못함 |
| 미대상 | 해당 항목·플랫폼을 수집 범위에 포함하지 않음. 적용 대상 없음·범위 밖·현재 수집 경로 없음 |

`측정 플랫폼 수`는 ○+△의 개수이며 Agent 수·충족률과 다릅니다. 미확인은 N/A로 남기고 L2를 부여하지 않습니다.

**수동 점수 반영**

1. `2c_수집 매트릭스`에서 대상 항목의 플랫폼 셀을 `△`로 선택합니다.
2. `3_SE 판정`의 같은 항목 **J열(수동 점수)** 에 **1~5 정수** 를 입력합니다.
3. K열 최종 판정·단계 평균·보고서 점수에 반영됩니다. 하나의 플랫폼만 △여도 **항목 전체 점수** 를 대체합니다.

△ 점수 미입력 또는 X·미대상만 있으면 N/A입니다. △가 없으면 J열 점수는 적용하지 않습니다. `--interview-workbook "<수정한 Excel>"`로 재생성하면 수동 점수·△를 보존하며 API 값은 바꾸지 않습니다.

**자동 판정 L5는 API 구성·기록 충족률 100%, 수동 L5는 운영자의 직접 판정입니다.** 둘 다 조직 성숙도·실제 실행 성공을 입증하지 않습니다. 패키지·Agent ID 단위는 [API 참고](docs/api-notes.md#이기종-agent)를 따릅니다.

### 종료 후 정리

- **고객사 VM에서 실행:** Step 4의 `setup.json` 기반으로 생성한 리소스를 정리합니다. 삭제 대상을 먼저 확인합니다.

```bash
bash setup.sh cleanup-plan   # 삭제 대상 조회만
bash setup.sh cleanup-apply  # 진단 앱·SP·해당 역할 할당 삭제, 미사용 진단 역할만 삭제
```

- 역할 삭제 확인이 지연되면 `cleanup-plan` 확인 후 `cleanup-apply`를 재실행합니다. 이미 삭제한 앱·SP는 다시 생성하지 않습니다.

| 담당 | 정리할 항목 | 수행 방법 |
| --- | --- | --- |
| 고객 | 진단 SP의 Azure 역할 할당 | 승인 구독 IAM의 해당 SP 할당을 먼저 회수하고 잔여 여부 확인 |
| 고객 | 진단 앱·SP·등록 인증서·Graph 동의 | Entra → 앱 등록 → `easmagent-diagnostic` → **Delete** 후 엔터프라이즈 애플리케이션에서 잔여 여부 확인 |
| 고객 | Foundry 사용자 지정 역할 정의 | 재사용 계획이 없고 다른 활성·적격 할당도 없을 때만 `EASMAgent Foundry Evidence Reader v2` 삭제 |
| 고객 | 전달 파일·관리자 세션 | ZIP·공개 인증서 정리, CLI 로그아웃, 임시 PIM 종료 |
| MS | 개인키·인증서·암호·경로 기록 | Step 2 인증서 폴더와 .easm-agent/certificate-path 정리, 인증 관련 환경변수 해제 |
| 고객/MS | 보고서·증적·다운로드·공유 사본 | 승인된 보관 기간에 따라 output·evidence·setup.json·공유 사본 폐기. 전용 Codespaces도 불필요하면 삭제 |

## 점검 항목 (System Evidence 41개)

기준은 [criteria.yaml](config/criteria.yaml), 계산·한계는 [점검표](docs/checklist.md)를 따릅니다. 앱·도구·미귀속 패키지는 Agent로 채점하지 않습니다.

- 단계별 번호: Demand `01~04`, Design `05~11`, Build `12~19`, Deploy `20~23`, Operate `24~34`, Optimize `35~41`. 단계 평균에는 판정된 항목만 반영하며 판정 수와 전체 문항 수를 나란히 표시합니다.
- 충족률: 0% L1, 0% 초과~80% 미만 L2, 80~90% 미만 L3, 90~100% 미만 L4, 100% L5. ✅는 구현 여부이며 미조회·빈 분모는 `null`입니다.
- OE-SY-26은 동일 테넌트의 완료된 두 스냅샷을 비교합니다. 최초에는 목록을 두 번 읽고, 기준은 `evidence_dir` 상위 `registry-snapshots`에 보존합니다. 불완전 목록은 기존 기준을 덮어쓰지 않습니다.
- DLP·환경은 별도 관리자 신원으로 읽습니다. 통합 명령은 자동 내보내며, 일반 `collect`에는 증적 파일을 전달합니다.

| 코드 | 영역 | 점검 내용 | 수집 방법 | 수집 |
| --- | --- | --- | --- | --- |
| [DM-SY-01](docs/checklist.md#dm-sy-01) | 1. Demand | Agent 관리 인벤토리 등록·기본정보 완전성 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DM-SY-02](docs/checklist.md#dm-sy-02) | 1. Demand | 연결 원본 생성 시각 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DM-SY-03](docs/checklist.md#dm-sy-03) | 1. Demand | 등록 패키지 업무 분류 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DM-SY-04](docs/checklist.md#dm-sy-04) | 1. Demand | 등록 Agent 표시 이름 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DS-SY-05](docs/checklist.md#ds-sy-05) | 2. Design | 데이터 정책(DLP) 적용 환경 | Power Platform Admin Center → Policies → Data policies | ✅ |
| [DS-SY-06](docs/checklist.md#ds-sy-06) | 2. Design | Agent 등록 출처·플랫폼 유형 식별 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DS-SY-07](docs/checklist.md#ds-sy-07) | 2. Design | 플랫폼별 모델·오케스트레이션 구성 | Azure → Model deployments / Copilot 인벤토리 / Agent 365 → 모델 메타데이터 | ✅ |
| [DS-SY-08](docs/checklist.md#ds-sy-08) | 2. Design | 플랫폼별 접근 범위 구성 | Azure → Networking / Copilot 인증·공유 | ✅ |
| [DS-SY-09](docs/checklist.md#ds-sy-09) | 2. Design | 도구 승인·사용자 동의 구성 | Foundry → Tools / Copilot 커넥터 구성 | ✅ |
| [DS-SY-10](docs/checklist.md#ds-sy-10) | 2. Design | 외부 도구·Agent HTTPS 연결 구성 | Foundry → Tools / Agent 365 → Agent endpoint | ✅ |
| [DS-SY-11](docs/checklist.md#ds-sy-11) | 2. Design | 이기종 원본 실행 유형·엔진 식별 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-12](docs/checklist.md#bi-sy-12) | 3. Build | Agent 등록·게시·배포 상태 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-13](docs/checklist.md#bi-sy-13) | 3. Build | 플랫폼별 완료 평가 실행 기록 | Foundry → Evaluation / Copilot 평가 GET·검토 화면 | ✅ |
| [BI-SY-14](docs/checklist.md#bi-sy-14) | 3. Build | Agent 관리자 사용 차단 상태 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-15](docs/checklist.md#bi-sy-15) | 3. Build | 콘텐츠 필터 정책 연결 | Azure → Microsoft Foundry → Content filters | ✅ |
| [BI-SY-16](docs/checklist.md#bi-sy-16) | 3. Build | 플랫폼별 Agent 버전·게시 기록 | Foundry → Agent versions / Copilot 게시 기록 | ✅ |
| [BI-SY-17](docs/checklist.md#bi-sy-17) | 3. Build | Agent 설명·실행 지침 메타데이터 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-18](docs/checklist.md#bi-sy-18) | 3. Build | Agent 조직 배포 범위 구성 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-19](docs/checklist.md#bi-sy-19) | 3. Build | 등록 Agent 정의 상세 조회 범위 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DP-SY-20](docs/checklist.md#dp-sy-20) | 4. Deploy | 플랫폼별 Agent ID·청사진·원본 연결 | Entra → Agent identities·Blueprints / Copilot 인벤토리 / Agent 365 → 원본 연결 | ✅ |
| [DP-SY-21](docs/checklist.md#dp-sy-21) | 4. Deploy | 연결 내 원본 Agent 중복 방지 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DP-SY-22](docs/checklist.md#dp-sy-22) | 4. Deploy | 이기종 원본 게시 상태 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DP-SY-23](docs/checklist.md#dp-sy-23) | 4. Deploy | 연결 원본 수정 시각 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-24](docs/checklist.md#oe-sy-24) | 5. Operate | Agent 책임 주체 지정 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-25](docs/checklist.md#oe-sy-25) | 5. Operate | Agent 허용·배포·공유 대상 구분 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-26](docs/checklist.md#oe-sy-26) | 5. Operate | Agent 중앙 등록부 변경 이력 추적 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-27](docs/checklist.md#oe-sy-27) | 5. Operate | 플랫폼별 인증·권한 구성 | Azure → Identity / IAM / Copilot 인벤토리 | ✅ |
| [OE-SY-28](docs/checklist.md#oe-sy-28) | 5. Operate | AI 리소스 활성 경보 범위 | Azure → Monitor → Alerts | ✅ |
| [OE-SY-29](docs/checklist.md#oe-sy-29) | 5. Operate | AI 경보의 작업 그룹·수신자 연결 | Azure → Monitor → Action groups | ✅ |
| [OE-SY-30](docs/checklist.md#oe-sy-30) | 5. Operate | 플랫폼별 지역·보존 구성 정보 | Azure → 위치·보존 / Copilot 관리 환경 지역 / Agent 365 → 원본 리전 | ✅ |
| [OE-SY-31](docs/checklist.md#oe-sy-31) | 5. Operate | 조건부 접근의 명시적 Agent ID 대상 구성 | 승인된 조건부 접근 정책 대상 내보내기 | ✅ |
| [OE-SY-32](docs/checklist.md#oe-sy-32) | 5. Operate | 등록 Agent 30일 활성 사용자 집계 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-33](docs/checklist.md#oe-sy-33) | 5. Operate | 등록 Agent 허용 대상 제한 설정 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-34](docs/checklist.md#oe-sy-34) | 5. Operate | 연결 원본 런타임·DB 범위 식별 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OT-SY-35](docs/checklist.md#ot-sy-35) | 6. Optimize | Agent 등록정보 생성·갱신 시각 관리 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OT-SY-36](docs/checklist.md#ot-sy-36) | 6. Optimize | AI 비용의 단일 Agent 귀속 | Azure → Cost Management → Cost analysis | ✅ |
| [OT-SY-37](docs/checklist.md#ot-sy-37) | 6. Optimize | AI 민감 데이터 노출 점검 구성 | Azure → Defender for Cloud → Defender plans | ✅ |
| [OT-SY-38](docs/checklist.md#ot-sy-38) | 6. Optimize | 구독 예산·실제·예측 경보 구성 | Azure → Cost Management → Budgets | ✅ |
| [OT-SY-39](docs/checklist.md#ot-sy-39) | 6. Optimize | 등록 Agent 30일 세션 집계 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OT-SY-40](docs/checklist.md#ot-sy-40) | 6. Optimize | 등록 Agent 30일 예외 지표 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OT-SY-41](docs/checklist.md#ot-sy-41) | 6. Optimize | 등록 Agent 30일 실행 시간 집계 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |

41개 모두 API 구성·기록의 자동 수집 판정 대상입니다. Bedrock·Snowflake 전용 항목은 해당 플랫폼의 등록 패키지만 분모로 사용합니다. 미제공 필드·조회 실패·빈 분모는 `null`과 사유로 남기고, 판정 평균에서 제외합니다. 별도 첨부 자료는 [참고 분석](docs/api-notes.md#추가-보고서-증적)에만 사용합니다.

## Agent 365 수집 항목

**Agent 365의 Graph 조회 필드**입니다. 프로젝트 전체 수집 범위와는 다르며, 필드가 제공되지 않으면 `null`입니다. 예시값은 가상 값입니다.

| 수집 경로 | 대상·범위 |
| --- | --- |
| Agent 365 등록부 공통 조회 | MS·이기종 등록 패키지의 공통 필드. 플랫폼별 제공 여부는 다름 |
| Agent 365 연결 정의 추가 추출 | Bedrock·Snowflake 연결 메타데이터만 선별. 원본 서비스 전체 설정은 아님 |
| MS 플랫폼별 별도 API 수집 | Foundry·Azure·Power Platform·Entra의 모델·도구·평가·인증·운영 구성. 아래 표에서는 제외 |

**이기종 전용 필드는 응답 구조의 차이이며, MS보다 더 많은 정보를 수집한다는 뜻이 아닙니다.** 전체 범위는 [지원 플랫폼](#지원-agent-플랫폼)을 참고하세요.

| 적용 대상 | 정보 구분 | 수집하도록 구현된 항목 | 예시값 |
| --- | --- | --- | --- |
| Agent 365 등록부 공통 조회 | 기본 식별 | 패키지·Entra Agent·매니페스트·앱 ID, 이름, 플랫폼 | `<package-id>`, `고객지원 Agent`, `Copilot Studio` |
| Agent 365 등록부 공통 조회 | 유형·버전 | 패키지 유형, 패키지 버전, 매니페스트 버전 | `custom`, `1.2.3`, `2.0` |
| Agent 365 등록부 공통 조회 | 생성·변경 | 생성 시각, 마지막 수정 시각 | `2026-01-15T00:00:00Z`, `2026-02-01T03:00:00Z` |
| Agent 365 등록부 공통 조회 | 접근·배포 | `availableTo`, `deployedTo`, `isBlocked` | `allowedForSome`, `acquiredForSome`, `false` |
| Agent 365 등록부 공통 조회 | 요청·관리 상태 | 요청 유형, 요청 상태, 거버넌스 유형 | `publish`, `pending`, `Unmanaged` |
| Agent 365 등록부 공통 조회 | 소유자 | 소유자 수 | `owner_count=2` |
| Agent 365 등록부 공통 조회 | 허용·배포·공유 대상 | 각 대상 목록의 전체·사용자·그룹 수 | 전체 `3`, 사용자 `2`, 그룹 `1` |
| Agent 365 등록부 공통 조회 | 호스트·요소 분류 | 지원 호스트, 요소 유형, MCP/Skill 유형 | 별도 예: `teams`, `AgentMetadatas`, `AgentConnectors`, `AgentSkills` |
| Agent 365 등록부 공통 조회 | 분류·민감도 | 분류 목록·개수, 민감도 문자열·존재 여부 | `["Development"]`, `1`, `general`, `true` |
| Agent 365 등록부 공통 조회 | 설명 | 짧은 설명 존재 여부 | `description_present=true` |
| Agent 365 등록부 공통 조회 | 활동 관련 응답 필드 | 30일 사용자·세션·실행 시간·예외, 마지막 사용 시각 | 사용자 `12`, 세션 `40`, 실행 `1.5`시간, 예외 `2` |
| Agent 365 등록부 공통 조회 | 필드 제공 현황 | 존재·빈 값·미제공·제외 상태 | `present`, `empty`, `not_found`, `content_excluded`, `projected_only` |
| Agent 365 등록부 공통 조회 | 수집 신뢰도·증적 | 완료·완전성, 원천, 증적 참조, 누락·오류 사유 | 완료 `true`, 원천 `detail`, `evidence:<sha256>`, `permission_denied` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 연결 식별 | 원본 Agent ID·연결 ID의 SHA256 | `<64자리 SHA256>` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 구성 | 모델 식별자, 지역, Agent 하위 유형 | Bedrock 예: `amazon.nova-lite-v1:0`, `ap-northeast-1`, `AWS.AgentCore.Harness` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 수명주기 | 게시·원본 상태, 버전, 생성·수정 시각 | `Published`, `Active`, `2`, `2026-02-01T03:00:00Z` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 등록 경로 | 등록 유형·공급자·원본 저장소 | `ConnectedPlatform`, `AWSBedrock` / `SnowflakeAI` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 식별자 집합 | Agent·Runtime·Engine·Project·Database·Schema 식별자의 SHA256 | `identifiers_sha256["mac.agentRuntimeId"]="<SHA256>"` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 내용 존재 여부 | 원본 ID·관리 주체·지침·설명·위치·URL의 존재 여부 | `Instructions_present=true`, `ManagedBy_present=null` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 엔드포인트 | 엔드포인트별 HTTPS 사용 및 URL 내 인증정보 부재 여부 | `endpoint_https=[true, false]` |

조회 가능한 등록 패키지만 대상이며, 미등록 Agent 발견·모든 필드 제공을 보장하지 않습니다. 상세 한계는 [API 참고](docs/api-notes.md#이기종-agent)를 따릅니다.

## 개발 참고

| 파일 | 용도 |
| --- | --- |
| [criteria.yaml](config/criteria.yaml) | API 지표·분모·증거·한계·Level 규칙. 설치본에도 기본 기준 포함 |
| [custom-config.yaml](config/custom-config.yaml) | 선택 수집 설정: `workers`·`projects`. 없어도 기본 수집 가능 |
| [고객 권한 설정 ZIP](docs/downloads/customer-setup.zip) | 권한 설정·정리용 4개 파일. 변경 후 `python -m scripts.package_customer_setup`으로 갱신 |
| [Excel 템플릿](docs/assessment-result-template.xlsx) / [PPT 템플릿](docs/assessment-report-template.pptx) | 평가 기준·보고서 서식 |

별도 설정은 `easm-agent collect --criteria <기준.yaml> --config <고객설정.yaml>`로 지정하며, 파일이 없거나 YAML이 잘못되면 오류로 종료합니다. 기준 문장·규칙을 바꿀 때는 `python -m scripts.merge_assessment --source docs/assessment-result-template.xlsx --output <갱신할-템플릿.xlsx>`로 **별도 파일**을 만들어 검토한 뒤 교체합니다. 검사는 `python -m pytest -q`, `python -m ruff check src scripts demo tests`입니다.

<details>
<summary>Excel·PPT 보고서만 다시 만들기</summary>

| 목적 | 명령 |
| --- | --- |
| 원본 JSON에서 Excel·PPT 재생성(수동 입력 보존, Azure 호출 없음) | `easm-agent package --output-dir "<실행 폴더>"` |
| 다른 수동 입력 원본으로 재생성 | `easm-agent package --output-dir "<실행 폴더>" --interview-workbook "<수동 입력 원본.xlsx>"` |
| 수동 입력 원본을 보존하며 새로 수집 | `easm-agent collect --interview-workbook "<수동 입력 원본.xlsx>" --output-dir output` |
| 인터뷰 점수로 PPT만 갱신 | `easm-agent deck --output-dir output --customer "<고객사명>"` |
| PPT 표시값·Excel 셀 매핑 추출 | `easm-agent report-values --workbook "<결과.xlsx>" --output "<새 매핑.json>"` |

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
