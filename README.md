# EASM 거버넌스 진단·수집

EASM(Enterprise Agent Service Management)은 **Agent의 구성·기록을 읽기 전용 API로 수집**하여 Excel·PPT·JSON을 만듭니다. 권한 설정·배포·정리는 승인된 관리자만 수행하며 진단 앱은 쓰기·삭제·비밀 조회를 하지 않습니다.

## 지원 Agent 플랫폼

| 플랫폼 | 수집 경로 | 평가 범위·조건 |
| --- | --- | --- |
| Microsoft Foundry | Azure·Foundry 읽기 API | Agent·모델·도구·평가·운영 구성 |
| Copilot Studio | Power Platform 인벤토리·기존 평가 읽기 API | 모델·접근·커넥터·게시·소유자 등 제공 필드 |
| Microsoft 365 Copilot Agent Builder | Power Platform 인벤토리 읽기 API | 구성·게시·소유자·평가 기록. Entra Agent ID 평가는 제외 |
| Amazon Bedrock Agents Classic·AgentCore | Agent 365 연결·동기화 후 Graph 패키지 API | 모델·접근·버전·소유자·원본 연결·리전 기록 |
| Snowflake Cortex Agents | Agent 365 연결·동기화 후 Graph 패키지 API | 접근·HTTPS endpoint·버전·소유자·원본 연결 기록. 활동 관측은 문서상 미지원 |

API 필드 미제공·조회 실패는 사유와 `null`로 보존합니다. **지원 플랫폼이라고 26개 항목 모두 충족하는 것은 아닙니다.**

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

**AWS·Snowflake 수집에만 필요합니다.** [이기종 에이전트 설정](docs/connected-platforms.md)에 따라 연결 전용 읽기 자격 증명을 준비합니다.

[Microsoft 365 관리 센터](https://admin.cloud.microsoft/#/agents/all/connected-platforms?type=Platform)의 **Agents → All Agents → Connected platforms**에서 **Validate → Save → Sync agents**를 실행합니다. 기존 연결은 재사용하며 활동 수집은 별도 승인 없이는 켜지 않습니다.

`Success`·`Healthy`와 대상 목록을 확인한 뒤 Step 5의 `--agent365-registry`로 읽습니다. 포털 동기화 성공과 API 조회 성공은 별개입니다.

## Step 2. <span style="background-color: #fff5b1; color: #24292f;">[MS EASM 관리자]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> - 환경·인증서 준비

- **환경 준비:** 저장소 **Code → Codespaces → Create codespace**에서 엽니다.
- **인증서 생성:** 아래 명령을 실행하고 개인키 암호는 안전하게 보관합니다.

```bash
umask 077
cert_dir="$HOME/.config/easm-agent/auth-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$HOME/.config/easm-agent"
mkdir -m 700 "$cert_dir" || exit 1
openssl req -x509 -newkey rsa:3072 -sha256 -days 90 \
  -subj '/CN=easmagent-diagnostic' \
  -keyout "$cert_dir/private-key.pem" -out "$cert_dir/public-cert.pem"
cat "$cert_dir/private-key.pem" "$cert_dir/public-cert.pem" > "$cert_dir/diagnostic.pem"
chmod 600 "$cert_dir/private-key.pem" "$cert_dir/diagnostic.pem"
mkdir -p .easm-agent
printf '%s\n' "$cert_dir/diagnostic.pem" > .easm-agent/certificate-path
```

- **고객 전달:** 프로젝트에 포함된 [**customer-setup.zip**](docs/downloads/customer-setup.zip) 파일과 위에서 만든 **public-cert.pem**을 전달합니다.

## Step 3. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 진단 앱 등록

실행 위치: 고객 VM의 브라우저 - Azure Portal.

- **앱 등록:** [Azure Portal](https://portal.azure.com) → **Microsoft Entra ID → 앱 등록 → 새 등록**에서 이름은 `easmagent-diagnostic`, 계정 유형은 **Single tenant**로 등록합니다.

![앱 등록 위치](docs/imgs/07-register-sp.png)

- **ID 확인:** **개요**에서 Tenant ID와 Client ID를 기록합니다. SP 개체 ID는 Step 4 스크립트가 자동 조회합니다.

![앱 ID 확인 위치](docs/imgs/08-sp-overview.png)

- **인증서 등록:** **인증서 및 암호 → 인증서 → 인증서 업로드**에서 받은 `public-cert.pem`을 등록합니다.

![공개 인증서 업로드](docs/imgs/09-upload-certificate.png)

- **MS에 전달:** Tenant ID, Client ID, 승인 구독 ID 목록.

## Step 4. <span style="background-color: #dcffe4; color: #24292f;">[고객사 담당자]</span> <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 읽기 권한 설정

실행 위치: 고객 VM의 Bash 터미널.

- **부여 대상:** 아래 읽기 권한을 **모두 부여**합니다. Azure 역할과 Entra 권한은 별개입니다.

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

Python 3.11 이상·Azure CLI·Bash와 구독 역할 설정·Entra 동의 권한이 필요합니다. **진단 앱에는 Owner·Contributor를 부여하지 않습니다.**

받은 [**customer-setup.zip**](docs/downloads/customer-setup.zip)을 압축 해제합니다.

```bash
python3 -m zipfile -e customer-setup.zip customer-setup
cd customer-setup
```

- **설정값 입력:** 아래 ID를 고객 환경의 값으로 바꾸어 `setup.json`을 생성합니다.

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

- **권한 설정 실행:** 로그인 후 부여할 권한을 확인하고 적용합니다.

```bash
bash setup.sh login
bash setup.sh plan     # 부여할 권한 확인, Azure 변경 없음
bash setup.sh apply    # 기본 읽기 권한 전체 부여 및 결과를 setup.json에 저장
```

- **완료 확인:** 요청한 권한이 `확인됨`이고 `setup.json` 저장 메시지가 있어야 합니다. 아래는 승인 구독 3개의 예시입니다.

![고객 VM 권한 설정 성공 결과 예시](docs/imgs/20-customer-setup-success.png)

- **Graph 동의 단계에서 중단될 때:** PIM에서 **Privileged Role Administrator 또는 Global Administrator**를 활성화한 관리자가 아래를 재실행합니다. Global Reader만으로는 동의할 수 없으며 기존 Azure 역할은 중복 생성하지 않습니다.

```bash
bash setup.sh login --login-resource graph
bash setup.sh apply
```

완료된 **`setup.json`만 MS에 반환**합니다. 관리자 인증 정보는 전달하지 않고 개인키는 MS가 보관합니다. Azure·Entra 관리자가 다르면 같은 파일로 이어서 진행합니다.

아래 화면은 확인용이며 **스크립트 성공 후 같은 권한을 포털에서 다시 부여하지 않습니다.**

<details>
<summary>권한 확인 화면 펼치기 - Azure 역할·Foundry·Graph</summary>

**구독 → 액세스 제어(IAM)**에서 진단 앱의 역할을 확인하고 누락 시에만 관리자가 추가합니다.

![Azure Reader 역할 선택 위치](docs/imgs/10-reader-role.png)

**Foundry:** 스크립트가 생성한 **EASMAgent Foundry Evidence Reader v2**를 확인합니다.

![Foundry 사용자 지정 읽기 역할 선택](docs/imgs/17-foundry-reader.png)

**Graph:** **Entra → 앱 등록 → 진단 앱 → API 사용 권한**에서 `AgentIdentity.Read.All`, `AgentIdentityBlueprint.Read.All`, `Application.Read.All` 3개 권한과 관리자 동의를 확인합니다.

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

[통합 수집 스크립트](scripts/collect_assessment.py) 실행 시 관리자 API 읽기, 진단 SP 수집, 평가·보고서 생성을 순서대로 실행합니다.

### 관리자 실행 명령

1. 고객이 반환한 `setup.json`을 `.easm-agent/setup.json`에 저장합니다.
2. **Step 2에서 사용한 동일 Codespaces 터미널의 저장소 루트**에서 실행합니다.

```bash
# 고객 테넌트에 이미 로그인했다면 생략
az login --tenant "<고객 테넌트 ID>" --use-device-code --allow-no-subscriptions

# 수집은 이 명령 하나로 실행
python3 -m scripts.collect_assessment
```

Step 2 인증서 경로는 자동으로 찾으며 암호만 입력합니다. Windows 관리자 터미널에서는 `python -m scripts.collect_assessment`를 사용합니다. 기존 보고서를 정리하려면 `--clean-output`을 추가합니다. **새 결과 검증 후 기존 보고서만 삭제**하므로 수집 실패 시 기존 파일은 유지됩니다.

| 자동 수행 | 실행 신원·조건 |
| --- | --- |
| Copilot 인벤토리·기존 평가, 환경·DLP, 조건부 접근 읽기 | 승인된 관리자 Azure CLI 로그인. 항목에 필요한 Global Reader·AI Reader·Power Platform 읽기 권한 필요 |
| Foundry·Entra·Agent 365·비용·로그·보안 읽기 | Step 4에서 준비한 진단 SP와 기존 인증서. 구독은 setup.json 범위 사용 |
| 26개 항목 평가·Excel·PPT·JSON 생성 | 미조회·권한 부족·빈 분모는 null·사유 유지. 새 평가 실행·리소스 배포·역할 부여 없음 |

기존 인증서 대신 일회성 인증서가 필요한 **승인된 진단 앱 소유 관리자**는 `--temporary-certificate`를 사용할 수 있습니다. 이 옵션만 진단 앱에 임시 공개 인증서를 추가하고 종료 후 제거하며 개인키는 저장소 밖에 보관·정리합니다. 상세 읽기·평가 옵션은 [API 참고](docs/api-notes.md#관리자-읽기-내보내기)를 따릅니다.

평가 API가 권한을 거부하면 설정의 `evaluation_cli`·`evaluation_project`에 지정한 기존 승인 공식 CLI로 자동 재시도합니다. 한 번 설정하면 같은 통합 명령에서 처리하며 실행 설정에도 보존합니다. 429·일시 장애는 기존 재시도 정책을 적용합니다. 실제 권한·라이선스 부재는 반복 호출로 해결되지 않으므로 사유·판정 보류를 유지하며 권한을 자동 추가하지 않습니다.

![Codespaces 점검·수집 완료 예시](docs/imgs/21-codespaces-collection-success.png)

| 실행 폴더의 파일 | 용도 |
| --- | --- |
| `raw-data-<타임스탬프>.json` | 수집 원본·증적·메타데이터 |
| `AI Agent Governance Readiness 진단 결과 보고서 (프로세스·System 통합)_<수집일>.xlsx` | API 26개 항목·수동 입력·증적, 총 18개 시트 |
| 같은 보고서명의 `.pptx` | Excel 기반 27장 결과 보고서. 인터뷰 입력 전에는 잠정본 |

[PPT 템플릿](docs/assessment-report-template.pptx)의 제목·서브제목·디자인을 유지하며 Excel의 점수·관측값으로 사실, 경영 영향, 확대·보류 판단 기준을 작성합니다. 인터뷰·문서·인용은 API 검증 결과가 아닙니다. 발표자 노트에는 근거 시트·셀과 제공 인터뷰 원문을 기록합니다.

통합 수집의 기본 3종 산출물에 경영진용 PPTX가 포함됩니다. 별도 사본을 작성하지 않습니다. [PPTX 작성 지침](docs/pptx-skill.md)은 생성 코드·LLM의 공통 기준이며 관리자가 수정할 수 있습니다. 자동 수집·`deck`은 LLM을 호출하지 않고 생성 코드의 기준을 적용합니다. 지침의 변경을 자동 생성에 반영하려면 생성 코드와 검증도 함께 수정합니다.

종료 코드는 `0` 정상, `2` 부분 수집·판정 보류입니다. 설정·템플릿·쓰기 오류는 실패로 종료합니다. `NOT_CHECKED`는 대상 없음·프로젝트 미지정이며 수집을 계속합니다. 조회 실패·빈 분모는 0이 아니라 사유와 함께 보존합니다.

### 중요 - 인터뷰 입력 후 PPT 재생성

**인터뷰 54개는 수동 평가입니다.** 기본 [Excel 템플릿](docs/assessment-result-template.xlsx)의 System Evidence는 [API 기준](config/criteria.yaml)의 26개 항목이며 원본 폰트·크기와 노란 입력 셀을 유지합니다.

| 구분 | 입력·결과 위치 |
| --- | --- |
| System Evidence 26개 | API 분자·분모는 `2_SE 원천데이터` F열에 자동 기록. △ 항목의 수동 점수는 `3_SE 판정` J열에 입력하여 최종 판정에 반영 |
| 인터뷰 54개 | `4_프로세스 점수` F열 응답 점수, G/H/I열 문서·시스템·개선 이력 확인, M열 근거 |
| 문서·인용 | `5_문서 실사`, `6_인터뷰 기록` |
| 수집 증적 | 뒤에 추가되는 `8_수집결과 근거`, `8a_수집 Raw 데이터`, `8b_수집이슈 Raw 데이터`, `8c_필드누락사유` |

API 분자·분모는 수기 조정하지 않습니다. △ 항목의 수동 판정은 API 원천과 구분하며, 미확인·빈 분모는 `N/A`와 사유로 남깁니다.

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
- 빈칸과 `N/A`는 평균에서 제외하며 0점으로 취급하지 않습니다. 일부만 입력해도 PPT를 만들 수 있고 입력하지 않은 영역은 실측 기준 잠정값입니다.
- 관점 점수는 질문 점수 평균, 영역 점수는 인터뷰 4개 관점 평균입니다. 영역 점수가 System Evidence 점수보다 **1.5점 이상 높으면** System Evidence + 1.0으로 보정하고 "인터뷰-실측 괴리"로 표시합니다. 6개 영역이 모두 확정되어야 종합 점수의 잠정 표시가 없어지며 목표는 Level 3입니다.

## Step 6. <span style="background-color: #e5dcf7; color: #24292f;">[고객/MS 공동]</span> <span style="background-color: #ddf4ff; color: #24292f;">[Codespaces]</span> / <span style="background-color: #ffe8d6; color: #24292f;">[고객 VM]</span> - 결과 검토·정리

| Excel 시트 | 확인할 내용 |
| --- | --- |
| 0_안내 · 1_진단 개요 · 1a_플랫폼 기준 | 진단·라이선스 정보, 플랫폼별 Agent ID와 생성·등록·배포 확인 수. Foundry 생성·등록, Copilot 게시, 이기종 원본 ID 연결을 구분하며 실제 실행 성공을 뜻하지 않음 |
| 2_SE 원천데이터 · 2a_월별 추이 · 2b_세부 내역 | 통합 분자·분모, 생성월·현재 플랫폼 상태·Agent 상세. Azure 비용은 현재 인벤토리 매칭이며 과거 귀속·이기종 비용 아님 |
| 2c_수집 매트릭스 | 항목 × 플랫폼 수집 방식과 측정 범위·미측정 사유 |
| 3_SE 판정 · 3a_단계 신뢰도 | 26개 API 등급·충족률·판정 근거, 단계별 측정 범위·신뢰도·보정 적용 |
| 4_프로세스 점수 · 5_문서 실사 · 6_인터뷰 기록 | 인터뷰 54개 점수·문서 확인·인용 입력 |
| 7_보고서 산출 · 7a_보고서 산출(범위·신뢰도) | 상단 단계별 점수·보정 여부, 하단 보고서 페이지별 대응표(판정과 원천 측정값 분리), 26개 항목의 측정 범위·신뢰도 |
| 8_수집결과 근거 | 상단에서 플랫폼·Agent/리소스 이름·SY 코드·대상 판정으로 필터하여 설정현황 확인. 이름 또는 `원본 필드` 링크로 해당 대상의 세부 설정 이동. 항목 종합 등급과 개별 대상 판정은 구분 |
| 8a_수집 Raw 데이터 | 상단에서 Agent/리소스별 설정 필드·값·조회 사유·증적 확인. `원본 레코드` 링크로 하단의 원형 보존 표 이동. null·조회 실패와 실제 0·false를 구분. 기준 사본·해시는 결과 JSON에 보관 |
| 8b_수집이슈 Raw 데이터 · 8c_필드누락사유 | 조회 실패·자료 부족 원인 |

**수집 방식 표기(2c_수집 매트릭스)**

| 표기 | 의미 |
| --- | --- |
| ○ | 자동수집. 승인된 위임 사용자의 API 조회 파일 포함 |
| △ | 운영자 직접 확인. 해당 항목의 수동 점수를 최종 판정에 반영 |
| X | 수집 대상이지만 조회 실패·권한 부족·필수 값 미확인으로 값을 확보하지 못함 |
| 미대상 | 해당 항목·플랫폼을 수집 범위에 포함하지 않음. 적용 대상 없음·범위 밖·현재 수집 경로 없음 |

`측정 플랫폼 수`는 해당 항목의 ○+△ 플랫폼 수입니다. 이는 Agent 수·충족률과 다릅니다. API 필수 값 미확인은 N/A로 남기며, 낮은 신뢰도를 이유로 L2를 부여하지 않습니다. 안내·항목명은 현행 기준을 따르고 기존 인터뷰·문서의 인용 원문은 보존합니다.

**수동 점수 반영**

1. `2c_수집 매트릭스`에서 대상 항목의 플랫폼 셀을 `△`로 선택합니다.
2. `3_SE 판정`의 같은 항목 **J열(수동 점수)** 에 **1~5 정수** 를 입력합니다.
3. K열 최종 판정·단계 평균·보고서 점수에 반영됩니다. 하나의 플랫폼만 △여도 **항목 전체 점수** 를 대체합니다.

△인데 점수가 없으면 N/A입니다. △가 없으면 J열 점수는 무시하고 자동 판정을 사용합니다. X·미대상만 있는 항목은 N/A이며 두 표기의 사유를 구분해 보존합니다.
자동 판정·API 분자·분모는 그대로 보존합니다. 재생성 시 `--interview-workbook "<수정한 Excel>"`로 입력본을 지정하면 수동 점수와 △를 유지합니다.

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

## 점검 항목 (System Evidence 26개)

기준은 [criteria.yaml](config/criteria.yaml), 분자·분모·한계는 [점검표](docs/checklist.md)를 따릅니다. 등록부 앱·도구·미귀속 패키지는 Agent로 채점하지 않습니다. OE-SY-18은 같은 테넌트의 완료된 두 API 스냅샷을 비교합니다. 최초 수집은 기준 목록과 현재 목록을 각각 조회하며, 완료된 기준은 `evidence_dir` 상위의 `registry-snapshots`에 보존하여 출력 삭제와 분리합니다. 조회 실패·불완전 목록은 판정 보류이며 기존 완료 기준을 덮어쓰지 않습니다.

충족률은 0% L1, 80% 미만 L2, 90% 미만 L3, 100% 미만 L4, 100% L5입니다. ✅는 구현 여부이며 미조회·빈 분모는 `null`입니다. DLP·환경은 별도 관리자 신원으로 읽으며, 데모 원클릭은 [자동 내보내기](demo/README.md#api-샘플-추가와-반복-배포)를 수행합니다. 일반 `collect`에는 Step 5의 증적 파일을 전달합니다.

| 코드 | 영역 | 점검 내용 | 수집 방법 | 수집 |
| --- | --- | --- | --- | --- |
| [DM-SY-01](docs/checklist.md#dm-sy-01) | 1. Demand | Agent 관리 인벤토리 등록·기본정보 완전성 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DS-SY-02](docs/checklist.md#ds-sy-02) | 2. Design | 데이터 정책(DLP) 적용 환경 | Power Platform Admin Center → Policies → Data policies | ✅ |
| [DS-SY-03](docs/checklist.md#ds-sy-03) | 2. Design | Agent 등록 출처·플랫폼 유형 식별 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DS-SY-04](docs/checklist.md#ds-sy-04) | 2. Design | 플랫폼별 모델·오케스트레이션 구성 | Azure → Model deployments / Copilot 인벤토리 / Agent 365 → 모델 메타데이터 | ✅ |
| [DS-SY-05](docs/checklist.md#ds-sy-05) | 2. Design | 플랫폼별 접근 범위 구성 | Azure → Networking / Copilot 인증·공유 | ✅ |
| [DS-SY-06](docs/checklist.md#ds-sy-06) | 2. Design | 도구 승인·사용자 동의 구성 | Foundry → Tools / Copilot 커넥터 구성 | ✅ |
| [DS-SY-07](docs/checklist.md#ds-sy-07) | 2. Design | 외부 도구·Agent HTTPS 연결 구성 | Foundry → Tools / Agent 365 → Agent endpoint | ✅ |
| [BI-SY-08](docs/checklist.md#bi-sy-08) | 3. Build | Agent 등록·게시·배포 상태 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-09](docs/checklist.md#bi-sy-09) | 3. Build | 플랫폼별 완료 평가 실행 기록 | Foundry → Evaluation / Copilot 평가 GET·검토 화면 | ✅ |
| [BI-SY-10](docs/checklist.md#bi-sy-10) | 3. Build | Agent 관리자 사용 차단 상태 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-11](docs/checklist.md#bi-sy-11) | 3. Build | 콘텐츠 필터 정책 연결 | Azure → Microsoft Foundry → Content filters | ✅ |
| [BI-SY-12](docs/checklist.md#bi-sy-12) | 3. Build | 플랫폼별 Agent 버전·게시 기록 | Foundry → Agent versions / Copilot 게시 기록 | ✅ |
| [BI-SY-13](docs/checklist.md#bi-sy-13) | 3. Build | Agent 설명·실행 지침 메타데이터 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [BI-SY-14](docs/checklist.md#bi-sy-14) | 3. Build | Agent 조직 배포 범위 구성 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [DP-SY-15](docs/checklist.md#dp-sy-15) | 4. Deploy | 플랫폼별 Agent ID·청사진·원본 연결 | Entra → Agent identities·Blueprints / Copilot 인벤토리 / Agent 365 → 원본 연결 | ✅ |
| [OE-SY-16](docs/checklist.md#oe-sy-16) | 5. Operate | Agent 책임 주체 지정 기록 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-17](docs/checklist.md#oe-sy-17) | 5. Operate | Agent 허용·배포·공유 대상 구분 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-18](docs/checklist.md#oe-sy-18) | 5. Operate | Agent 중앙 등록부 변경 이력 추적 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OE-SY-19](docs/checklist.md#oe-sy-19) | 5. Operate | 플랫폼별 인증·권한 구성 | Azure → Identity / IAM / Copilot 인벤토리 | ✅ |
| [OE-SY-20](docs/checklist.md#oe-sy-20) | 5. Operate | AI 리소스 활성 경보 범위 | Azure → Monitor → Alerts | ✅ |
| [OE-SY-21](docs/checklist.md#oe-sy-21) | 5. Operate | AI 경보의 작업 그룹·수신자 연결 | Azure → Monitor → Action groups | ✅ |
| [OE-SY-22](docs/checklist.md#oe-sy-22) | 5. Operate | 플랫폼별 지역·보존 구성 정보 | Azure → 위치·보존 / Copilot 관리 환경 지역 / Agent 365 → 원본 리전 | ✅ |
| [OT-SY-23](docs/checklist.md#ot-sy-23) | 6. Optimize | Agent 등록정보 생성·갱신 시각 관리 | Agent 365 → Registry → Agent 상세·API 스냅샷 | ✅ |
| [OT-SY-24](docs/checklist.md#ot-sy-24) | 6. Optimize | AI 비용의 단일 Agent 귀속 | Azure → Cost Management → Cost analysis | ✅ |
| [OT-SY-25](docs/checklist.md#ot-sy-25) | 6. Optimize | AI 민감 데이터 노출 점검 구성 | Azure → Defender for Cloud → Defender plans | ✅ |
| [OT-SY-26](docs/checklist.md#ot-sy-26) | 6. Optimize | 구독 예산·실제·예측 경보 구성 | Azure → Cost Management → Budgets | ✅ |

## 보고서 전용 점검 항목

보조 지표 13개(27~39)는 **26개 등급에 합산하지 않습니다.** [추가 보고서 증적](docs/api-notes.md#추가-보고서-증적)이 없으면 `null`·사유를 남깁니다.

## Agent 365 수집 항목

아래는 **Agent 365 등록부를 Microsoft Graph로 조회하는 경로에 한정한 필드 목록**입니다. 프로젝트 전체의 플랫폼별 수집 범위를 비교하는 표가 아닙니다. 예시값은 가상 값이며, 표에 있는 필드도 원천 플랫폼·권한·응답에 따라 `null`일 수 있습니다.

| 수집 경로 | 대상·범위 |
| --- | --- |
| Agent 365 등록부 공통 조회 | 등록된 MS·이기종 패키지의 공통 필드 조회. 모든 플랫폼에서 모든 값이 제공된다는 뜻은 아님 |
| Agent 365 연결 정의 추가 추출 | Bedrock·Snowflake의 연결 정의에 포함된 원본 메타데이터를 선별 추출. 원본 서비스 전체 설정 조회가 아님 |
| MS 플랫폼별 별도 API 수집 | Foundry·Azure·Power Platform·Entra에서 모델·도구·평가·인증·운영 구성 등을 별도 조회. 아래 표에는 포함하지 않으며, [지원 Agent 플랫폼](#지원-agent-플랫폼)과 [점검 항목](#점검-항목-system-evidence-26개) 참조 |

**이기종 전용 추출 필드가 있다는 것이 MS 에이전트보다 수집 범위가 넓거나 정보가 더 풍부하다는 뜻은 아닙니다.** 공통 조회 필드와 연결 전용 필드는 서로 다른 응답 구조를 처리하기 위한 구분입니다.

| 적용 대상 | 정보 구분 | 수집하도록 구현된 항목 | 예시값 |
| --- | --- | --- | --- |
| Agent 365 등록부 공통 조회 | 기본 식별 | 패키지 ID, 이름, 플랫폼, Entra Agent ID, 매니페스트 ID, 앱 ID | ID: `<package-id>` / `<agent-identity-id>` / `<manifest-id>` / `<app-id>`, 이름: `고객지원 Agent`, 플랫폼: `Copilot Studio` |
| Agent 365 등록부 공통 조회 | 유형·버전 | 패키지 유형, 패키지 버전, 매니페스트 버전 | `custom`, `1.2.3`, `2.0` |
| Agent 365 등록부 공통 조회 | 생성·변경 | 생성 시각, 마지막 수정 시각 | `2026-01-15T00:00:00Z`, `2026-02-01T03:00:00Z` |
| Agent 365 등록부 공통 조회 | 접근·배포 | 접근 허용 범위 `availableTo`, 배포 범위 `deployedTo`, 차단 여부 `isBlocked` | `allowedForSome`, `acquiredForSome`, `false` |
| Agent 365 등록부 공통 조회 | 요청·관리 상태 | 요청 유형, 요청 상태, 거버넌스 유형 | `publish`, `pending`, `Unmanaged` |
| Agent 365 등록부 공통 조회 | 소유자 | 소유자 수 | `owner_count=2` |
| Agent 365 등록부 공통 조회 | 허용·배포·공유 대상 | `allowedUsersAndGroups`, `acquireUsersAndGroups`, `sharedWithUsersAndGroups` | 각 목록의 집계 예: 전체 `3`, 사용자 `2`, 그룹 `1` |
| Agent 365 등록부 공통 조회 | 호스트·요소 분류 | 지원 호스트, 요소 유형, MCP/Skill 카탈로그 유형 | 호스트 `["teams"]`, 요소 `["AgentMetadatas"]`, 도구 카탈로그 유형 `["AgentConnectors", "AgentSkills"]` - 각각 별도 패키지 예 |
| Agent 365 등록부 공통 조회 | 분류·민감도 | 분류 목록, 분류 항목 수, 민감도 문자열, 민감도 문자열 존재 여부 | `["Development"]`, `1`, `general`, `true` |
| Agent 365 등록부 공통 조회 | 설명 | 짧은 설명 존재 여부 | `description_present=true` |
| Agent 365 등록부 공통 조회 | 활동 관련 응답 필드 | 30일 활성 사용자·세션·실행 시간·예외 건수, 마지막 사용 시각 | 사용자 `12`, 세션 `40`, 실행 `1.5`시간, 예외 `2`, `2026-02-01T03:00:00Z` |
| Agent 365 등록부 공통 조회 | 필드 제공 현황 | 문서화된 상세 필드와 연결 원본 키의 존재·빈 값·미제공·제외 상태 | `present`, `empty`, `not_found`, `content_excluded`, `projected_only` |
| Agent 365 등록부 공통 조회 | 수집 신뢰도·증적 | 상세 조회 완료 여부, 메타데이터 완전성, 필드별 수집 원천, 증적 참조, 누락·오류 사유 | `detail_read_completed=true`, `metadata_complete=false`, 원천 `detail`, 증적 `evidence:<sha256>`, 사유 `permission_denied` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 연결 식별 | 원본 Agent ID, 연결 ID | `source_agent_id_sha256="<64자리 SHA256>"`, `connection_id_sha256="<64자리 SHA256>"` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 구성 | 모델 식별자, 지역, Agent 하위 유형 | Bedrock 예: `amazon.nova-lite-v1:0`, `ap-northeast-1`, `AWS.AgentCore.Harness` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 수명주기 | 게시 상태, 원본 버전, 원본 상태, 원본 생성·수정 시각 | `Published`, `2`, `Active`, `2026-01-15T00:00:00Z`, `2026-02-01T03:00:00Z` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 등록 경로 | 등록 유형, 등록 공급자, 원본 저장소 | Bedrock: `ConnectedPlatform` / `AWSBedrock` / `BedrockAgentCore`, Snowflake: `ConnectedPlatform` / `SnowflakeAI` / `SnowflakeAI` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 원본 식별자 집합 | Agent ID, Runtime ID·ARN, Engine ID, Project ID, Snowflake Database·Schema 식별자 | `identifiers_sha256["mac.agentRuntimeId"]="<64자리 SHA256>"` 또는 `identifiers_sha256["mac.snowflakeSchema"]="<64자리 SHA256>"` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 내용 존재 여부 | 원본 ID·관리 주체·실행 지침·설명·위치·URL의 존재 여부 | `Instructions_present=true`, `AgentLocation_present=false`, `ManagedBy_present=null` |
| 연결 정의 추가 추출(Bedrock,Snowflake) | 엔드포인트 | 엔드포인트별 HTTPS 사용 및 URL 내 인증정보 부재 여부 | `endpoint_https=[true, false]` |

- 공통 조회 대상은 해당 인증·테넌트에서 조회 가능한 Agent 365 등록 패키지입니다. 미등록 Agent까지 자동 발견하거나 모든 필드가 채워진다는 뜻은 아닙니다.
- 예시는 필드별 형식을 보여주며, 동일 Agent에서 모든 항목이 제공된다는 뜻은 아닙니다.
- 소유자·사용자·그룹은 개수만, 원본 식별자는 SHA256만, 설명·지침·URL은 존재 여부·보안 형태만 보관합니다. 등록부 구성으로 원본 IAM 권한·실행 성공·민감도 레이블 적용을 추론하지 않습니다.
- 다른 연결 플랫폼도 공통 필드는 수집하지만, 원본별 내부 메타데이터의 추가 해석은 별도 구현이 필요합니다. 내부 `SourceIds`·`mac.*`의 공개된 안정 스키마는 없어 누락·형식 변경 시 `null`과 사유를 유지합니다.
- `Collect agent observability data`를 해제해도 등록부 메타데이터 조회와 기존 API 응답의 활동 필드 파싱은 유지됩니다. 반환된 `0`을 실제 미사용으로 판정하지 않습니다.

구현: [수집 로직](src/easm_agent/collect_agent365.py) · [저장 모델](src/easm_agent/models.py). 공식 문서: [Connected platforms](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/connected-platforms) · [패키지 상세 조회](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/api/admin-settings/package/copilotpackagedetail-get). 세부 한계는 [API 참고](docs/api-notes.md#이기종-agent)를 따릅니다.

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
