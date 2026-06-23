# Foundry Agent ↔ Microsoft Fabric OneLake 연동 랩

Microsoft Foundry(Azure AI Foundry)의 **에이전트**가 Microsoft **Fabric OneLake**에 있는
데이터를 자연어로 질의·분석하도록 연결하고 테스트하는 실습입니다. 그대로 따라 할 수
있도록 단계별 가이드와 재사용 가능한 스크립트를 제공합니다.

연동 방식은 Foundry Agent Service의 **Microsoft Fabric data agent 도구**(identity
passthrough / OBO)를 사용합니다. 에이전트가 질문을 받으면, **로그인한 사용자의 권한으로**
Fabric data agent를 호출하고, Fabric data agent가 OneLake의 레이크하우스를 NL2SQL로
질의해 결과를 돌려줍니다.

```mermaid
flowchart LR
    U[사용자] -->|질문| A[Foundry 에이전트<br/>proj-maf-lab]
    A -->|Microsoft Fabric 도구<br/>OBO 사용자 ID| C[Foundry 연결<br/>workspace-id + artifact-id]
    C --> D[Fabric Data Agent<br/>게시됨]
    D -->|NL2SQL| L[(Lakehouse · OneLake<br/>products / customers / sales)]
    L --> D --> A -->|답변| U
```

## 언제 Fabric OneLake? 언제 Azure AI Search? (대부분은 AI Search)

Foundry 에이전트의 "지식 연결"은 데이터 형태에 따라 갈립니다.

- **Azure AI Search — 대부분의 RAG 시나리오**: 비정형/문서 데이터(PDF, 매뉴얼, 위키, 정책, 계약서,
  웹페이지)를 임베딩해 **벡터/시맨틱/하이브리드 검색**으로 근거를 찾고 인용합니다. "문서 기반 Q&A",
  "사내 지식봇"은 거의 다 여기에 해당합니다.
- **Fabric OneLake (Fabric data agent — 이 랩)**: 정형/표 형태의 **엔터프라이즈 데이터**
  (Lakehouse·Warehouse·KQL DB·Power BI 시맨틱 모델)에 **NL2SQL**로 집계·조인·필터를 수행합니다.
  "매출/고객/재고/지표 분석", "지역별 합계", "상위 N", 시계열 같은 질문이 여기입니다.

**한 줄 판단**: 답을 *문서에서 찾아 인용*해야 하면 → **AI Search**. 답을 *SQL 집계·조인으로 계산*해야
하면 → **Fabric OneLake**.

| 기준 | **Azure AI Search** (대부분) | **Fabric OneLake data agent** (이 랩) |
|---|---|---|
| 데이터 형태 | 비정형/문서(텍스트·PDF·HTML) | 정형/표(Lakehouse·Warehouse·KQL·Power BI) |
| 질의 방식 | 벡터/시맨틱/하이브리드 검색(RAG) | NL2SQL 집계·조인·필터 |
| 대표 질문 | "환불 정책이 뭐야?", "이 매뉴얼에서 설정 방법은?" | "지역별 매출 합계", "지난달 상위 제품은?" |
| 보안 | 인덱스 단위(+ 보안 필터) | **OBO 행수준**(사용자의 Fabric 권한 내 데이터만) |
| 준비물 | AI Search 인덱스 + 임베딩 모델 | Fabric 용량 + 레이크하우스 + 게시된 Data Agent |

> 💡 **둘 다 붙일 수 있습니다.** 한 에이전트에 AI Search(문서) + Fabric(지표)를 함께 연결하면,
> 질문 의도에 따라 에이전트가 알맞은 도구를 선택합니다. 예) "환불 규정"은 AI Search,
> "이번 분기 환불 총액"은 Fabric.

## 이 저장소 구성

| 경로 | 설명 |
|---|---|
| `guide/` | **단계별 가이드(한국어)**. 여기부터 보세요 → [`guide/README.md`](guide/README.md) |
| `data/generate_data.py` | Contoso 리테일 데모 데이터 생성기(결정적). `products/customers/sales` CSV |
| `scripts/10_create_fabric_capacity.sh` + `bicep/` | Fabric 용량(F2) 생성 IaC(유료 경로) |
| `scripts/15_setup_fabric_workspace.py` | 워크스페이스 생성 + 용량 할당 + 레이크하우스 생성(자동) |
| `scripts/20_upload_to_onelake.py` | CSV → OneLake(Files) 업로드(ADLS Gen2) |
| `scripts/25_load_tables_notebook.py` | OneLake CSV → Delta 테이블 적재(Fabric 노트북용 스니펫) |
| `scripts/26_load_tables_direct.py` | CSV → OneLake Delta 테이블 **직접 생성**(deltalake, 노트북 불필요) ✅ |
| `scripts/30_get_fabric_connection.py` | Foundry의 Fabric 연결 ID 조회 |
| `scripts/32_create_fabric_connection.sh` | Foundry **Microsoft Fabric 연결 생성**(코드 전용 — 포털 UI 불가) ✅ |
| `scripts/35_setup_dataagent_via_notebook.py` | (실험적) Data Agent 구성·게시 자동화 — Spark 가능 용량 필요 |
| `scripts/40_create_agent.py` | Fabric 도구를 붙인 에이전트 생성/버전업 |
| `scripts/50_invoke_agent.py` | 에이전트 질의(테스트) |
| `.env.sample` | 모든 스크립트가 읽는 환경 변수 템플릿 |

## 사전 준비: Foundry 리소스 (계정·프로젝트·모델)

이 랩은 **Foundry 프로젝트 + 채팅 모델 배포**가 있어야 시작합니다.
**이미 있으면** `.env`에 값만 채우면 되고, **없으면** 아래로 먼저 만드세요(약 3~5분).

### ① 이미 있는 경우 — `.env`에 본인 값 입력
| `.env` 변수 | 의미 | 이 랩의 예시 값(참고) |
|---|---|---|
| `AZURE_SUBSCRIPTION_ID` | 구독 ID | `<subscription-id>` |
| `AZURE_RESOURCE_GROUP` | 리소스 그룹 | `rg-maf-lab` |
| `FOUNDRY_ACCOUNT_NAME` | Foundry(AIServices) 계정 | `<foundry-account>` |
| `FOUNDRY_PROJECT_NAME` | Foundry 프로젝트 | `proj-maf-lab` |
| `PROJECT_ENDPOINT` | 프로젝트 엔드포인트 | `https://<foundry-account>.services.ai.azure.com/api/projects/proj-maf-lab` |
| `MODEL_DEPLOYMENT_NAME` | 채팅 모델 배포 | `gpt-5.4` (gpt-4.1, gpt-4o도 가능) |
| `AGENT_NAME` | 만들 에이전트 이름 | `fabric-onelake-analyst` (`scripts/40`이 생성) |

> 엔드포인트 형식: `https://<FOUNDRY_ACCOUNT_NAME>.services.ai.azure.com/api/projects/<FOUNDRY_PROJECT_NAME>`

### ② 없는 경우 — 새로 만들기

**방법 A) 포털(권장·간단)**: [https://ai.azure.com](https://ai.azure.com) → **+ Create project**(계정+프로젝트
동시 생성) → **Models + endpoints**에서 **gpt-5.4**(또는 gpt-4.1) 배포 → 위 표대로 `.env` 채우기.

**방법 B) az CLI**:
```bash
SUB=$(az account show --query id -o tsv); RG=rg-foundry-lab; LOC=eastus2
ACCT=myfoundry$RANDOM; PROJ=proj-lab
az group create -n $RG -l $LOC

# 1) Foundry(AIServices) 계정 — .services.ai.azure.com 엔드포인트용 custom-domain 필수
az cognitiveservices account create -n $ACCT -g $RG -l $LOC \
  --kind AIServices --sku S0 --custom-domain $ACCT --assign-identity --yes

# 2) Foundry 프로젝트 (preview API)
az rest --method put \
  --url "https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.CognitiveServices/accounts/$ACCT/projects/$PROJ?api-version=2025-04-01-preview" \
  --body "{\"location\":\"$LOC\",\"identity\":{\"type\":\"SystemAssigned\"},\"properties\":{}}"

# 3) 채팅 모델 배포 (gpt-5.4)
az cognitiveservices account deployment create -n $ACCT -g $RG \
  --deployment-name gpt-5.4 --model-name gpt-5.4 --model-version 2026-03-05 \
  --model-format OpenAI --sku-name GlobalStandard --sku-capacity 50

echo "PROJECT_ENDPOINT=https://$ACCT.services.ai.azure.com/api/projects/$PROJ"
# 위 ACCT/PROJ/엔드포인트를 .env 에 입력
```

> 에이전트를 만들고 호출하려면 본인(또는 사용자)에게 프로젝트 범위로 **Azure AI User(Foundry User)**
> 역할이 필요합니다(자세히는 [guide/01](guide/01-사전준비.md) §1.4). 모델 배포는 리전별 **할당량(quota)**
> 영향을 받습니다 — `GlobalStandard`가 막히면 `Standard` SKU로 시도하세요.

## 🧰 전체 설치·설정 순서 + 실전 함정 (필독)

> 이 랩을 **맨바닥에서 구축하며 실제로 막혔던 지점**들을 정리했습니다. 순서대로 따라오면 같은 함정을
> 피할 수 있습니다. (각 단계 상세는 `guide/01`~`guide/06` 참고)

### A. 로컬 설치
```bash
az login --tenant <tenant-id>                 # Foundry/Fabric과 같은 테넌트 계정
az account set --subscription <subscription-id>
az provider register -n Microsoft.Fabric      # 구독당 1회
python3 -m pip install -r requirements.txt    # azure-ai-projects, azure-identity,
                                              # azure-storage-file-datalake, python-dotenv,
                                              # deltalake, pyarrow
```

### B. ⭐ Fabric 테넌트 부트스트랩 (가장 먼저 — 안 하면 줄줄이 실패)
- [https://app.fabric.microsoft.com](https://app.fabric.microsoft.com) 에 **같은 계정으로 1회 로그인** →
  **Power BI Free 라이선스 자동 부여 + 테넌트 Fabric 초기화**.
- ⚠️ 미부트스트랩 상태면 F2 용량 ARM 생성이 **`Unable to authorize with Azure Active Directory`** 로 실패.
- ⚠️ 일부 테넌트는 **무료 평가판 비활성**(`no trials available on this tenant`) → 그땐 **F2(유료)** 로.

### C. 용량 → 워크스페이스 → 레이크하우스 → 데이터
1. `scripts/10_create_fabric_capacity.sh` → **F2 용량** 생성 (테넌트 Fabric 홈 리전에 맞추면 안전, 예: `westus3`).
2. `scripts/15_setup_fabric_workspace.py` → **워크스페이스 생성 + 용량 할당 + 레이크하우스 생성** (전부 자동).
   - ⚠️ 워크스페이스가 Fabric 용량에 할당되기 전엔 레이크하우스가 **`FeatureNotAvailable`(403)** 로 막힘(스크립트가 순서 처리).
3. `scripts/20_upload_to_onelake.py` (Files 업로드) → `scripts/26_load_tables_direct.py` (Delta 테이블, **Spark 불필요**).
   - ⚠️ 일부 테넌트는 OneLake 경로에서 **이름 사용 불가**(`FriendlyNameSupportDisabled`) → 워크스페이스/레이크하우스
     **GUID**로 접근해야 함(스크립트가 자동 처리).

### D. Data Agent (포털 작업)
- 포털에서 Data Agent에 레이크하우스 추가 → 테이블 선택 → **Publish** (게시 후 URL의 `aiskills/<artifact-id>` 확인).
- ⚠️ SDK 기반 헤드리스 구성은 **Fabric Spark 런타임 전용**이라 작은 F2에선 잡이 실패 → **포털 권장**(상세 guide/04).

### E. ⭐ Foundry 연결 (코드 전용 — 새 포털에 UI 없음)
- **새 Foundry 포털엔 Microsoft Fabric 연결 메뉴가 없습니다**(공식 문서: *"supported only through code"*).
  → `scripts/32_create_fabric_connection.sh` (category=CustomKeys + `workspace-id`/`artifact-id`).
- ⚠️ 연결 생성엔 **Foundry User / Contributor** 권한 필요(`Cognitive Services User`만으론 부족).

### F. 에이전트 + 테스트
- `scripts/40_create_agent.py` (Fabric 도구 부착) → `scripts/50_invoke_agent.py` (OBO 질의).
- ⚠️ **에이전트 호출은 Fabric 용량을 자동으로 켜지 않음** → 질의 전 capacity **resume** 필수.

### ⚠️ 함정 한눈에
| 증상 / 오류 | 원인 | 해결 |
|---|---|---|
| F2 생성 `Unable to authorize with AAD` | 테넌트 Fabric 미초기화 | app.fabric.microsoft.com **1회 로그인** 후 재시도 (B) |
| `no trials available on this tenant` | 테넌트가 Fabric 평가판 비활성 | **F2(유료)** 로 진행 |
| 레이크하우스 `FeatureNotAvailable` | 워크스페이스가 Fabric 용량 미할당 | 용량 할당 (`scripts/15`) |
| OneLake 업로드 `FriendlyNameSupportDisabled` | 이름 경로 비활성 | **GUID 경로** 사용(스크립트 자동) |
| 새 포털에 Fabric 연결 메뉴 없음 | 연결은 **코드 전용** | `scripts/32` 로 생성 |
| 연결 생성 403 | 권한 부족 | **Foundry User/Contributor** 부여 |
| 질의 시 `EndpointNotFound` | F2가 **suspend** 상태 | capacity **resume** |
| 에이전트가 Fabric 도구 안 씀 | 지침/강제 부족 | 지침 명시 + `FORCE_TOOL=1`(`tool_choice=required`) |

## 📋 포털(UI)에서만 하는 작업 — 나머지는 전부 스크립트

대부분 스크립트/CLI로 자동화됩니다. **포털에서 직접 해야 하는 작업은 아래뿐입니다.**

| # | 포털 작업 | 이유 | 문서 |
|---|---|---|---|
| 1 | **Fabric 첫 로그인(부트스트랩)** — [app.fabric.microsoft.com](https://app.fabric.microsoft.com) 1회 로그인 | 무료 Power BI 라이선스 자동 부여 + 테넌트 Fabric 초기화 | guide/01·02 |
| 2 | **Data Agent 구성·게시** — 데이터 원본에 레이크하우스 추가 → 테이블 선택 → **Publish** | SDK는 Fabric Spark 런타임 전용(F2 헤드리스 불가) | **guide/04** |
| 3 | **(OBO) 사용자 권한 공유** — Data Agent **Share**(읽기/실행) + 레이크하우스 **Read** (호출 사용자별) | identity passthrough 보안 | guide/04 §4.5 |
| 4 | **(관리자, 조건부) 테넌트 설정** — Copilot/AI·Data Agent·자체가입 허용 | 막혀 있을 때만 | guide/04 전제 |

**그 외 전부 스크립트/CLI**: 용량 생성(`10`) · 워크스페이스+용량할당+레이크하우스(`15`) ·
OneLake 업로드(`20`)+Delta 적재(`26`) · Foundry 연결 생성(`32`) · 도구 부착(`40`) · 테스트(`50`) ·
용량 resume/suspend.

> 즉 **실질적인 포털 작업은 2개**(첫 로그인 + Data Agent 게시)이고, 3·4는 권한/관리자 설정입니다.

## 빠른 시작(요약)

```bash
# 0) 사전: 위 "사전 준비"(Foundry 계정·프로젝트·모델) + 🧰 A(az login, provider 등록) 완료
cp .env.sample .env             # .env 를 열어 본인 값 입력(구독ID·계정·프로젝트·UPN 등)
python3 -m pip install -r requirements.txt
python3 data/generate_data.py   # 데모 CSV 생성

# 1) Fabric 용량 준비 — 둘 중 하나 (guide/02)
#    · 무료: app.fabric.microsoft.com 에서 Fabric Trial 시작
#    · 유료(F2): ./scripts/10_create_fabric_capacity.sh
# 2) 워크스페이스 + 레이크하우스 생성 (자동)
python3 scripts/15_setup_fabric_workspace.py
# 3) OneLake 데이터 적재
python3 scripts/20_upload_to_onelake.py    # CSV → OneLake Files 업로드
python3 scripts/26_load_tables_direct.py   # → Delta 테이블 직접 생성(Spark 노트북 불필요)
# 4) Fabric Data Agent 생성·게시 (포털, guide/04)
#    게시 후 URL의 workspace-id·artifact-id 를 .env(FABRIC_WORKSPACE_ID, FABRIC_DATA_AGENT_ID)에 입력
# 5) Foundry "Microsoft Fabric" 연결 생성 (⚠️ 코드 전용 — 새 포털 UI 불가, guide/05)
./scripts/32_create_fabric_connection.sh
# 6) 에이전트에 Fabric 도구 부착 + 테스트 (질의 전 F2가 Active인지 확인)
python3 scripts/40_create_agent.py
FORCE_TOOL=1 python3 scripts/50_invoke_agent.py "매출 상위 3개 제품은?"
```

> 모든 스크립트는 저장소 루트의 `.env`를 **자동으로 읽습니다**(python-dotenv).
> 따라서 `source .env` 없이 바로 실행해도 됩니다.

## 에이전트로 Fabric 연동 사용하기 (검증됨 ✅)

생성된 에이전트 **`fabric-onelake-analyst`** 에는 **Microsoft Fabric 도구가 부착**되어 있습니다.
질문하면 에이전트가 **로그인 사용자 권한(OBO/identity passthrough)** 으로 Fabric Data Agent를
호출하고, OneLake 레이크하우스 데이터를 근거로 답합니다. 즉 **이 에이전트 하나로 Fabric 연동이
끝납니다.** 두 가지 방법으로 사용하세요.

> ⚠️ **먼저 F2 용량을 resume** 하세요. 비용 절감을 위해 평소 suspend 상태이며, 라이브 Fabric
> 질의에는 용량이 **Active** 여야 합니다(데이터는 suspend 중에도 보존됨). (`set -a; source .env; set +a` 후)
> ```bash
> az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/resume?api-version=2023-11-01"
> ```

### 방법 1) Foundry 포털 플레이그라운드 (UI)
1. [https://ai.azure.com](https://ai.azure.com) → 프로젝트 **`proj-maf-lab`** → 왼쪽 **Agents**
2. **`fabric-onelake-analyst`** 선택 → **Playground/Try** 에서 채팅
3. 예시 질문: *"지역별 매출 합계는?"*, *"지난달 주문 건수와 총액은?"*, *"Enterprise 세그먼트 평균 주문액은?"*
   - 응답에 **Fabric 도구 호출 단계와 출처(citation)** 가 표시됩니다.
   - (OBO이므로 채팅하는 사용자가 Data Agent **읽기 권한** 필요 — 본인은 이미 보유)

### 방법 2) 스크립트 / SDK
```bash
FORCE_TOOL=1 python3 scripts/50_invoke_agent.py "매출 상위 3개 제품은?"
```
또는 Responses API: `extra_body={"agent_reference":{"name":"fabric-onelake-analyst","type":"agent_reference"}}`.

> **검증 결과**: *"매출 상위 3개 제품"* → Ultrabook 14(169,059)·Ultrabook 16(161,096)·4K Monitor(58,293)
> — 실제 OneLake 데이터와 **정확히 일치**(출처 인용 포함). 즉 에이전트↔Fabric OneLake 연동이
> 실제로 동작함을 확인했습니다.

## 핵심 요구사항(미리 확인)

- **Fabric 라이선스 + 용량**: data agent는 **F2 이상 용량 또는 Fabric Trial 용량**이 필요합니다.
- **동일 테넌트·동일 계정**: Fabric과 Foundry가 같은 Entra 테넌트이고, 같은 계정으로 로그인.
- **Foundry RBAC**: 개발자/사용자에게 최소 **Azure AI User(현 Foundry User)** 역할.
- **OBO(사용자 ID) 전용**: 호출 사용자가 Fabric data agent와 그 원본(레이크하우스 Read)에
  접근 권한이 있어야 합니다. **서비스 주체(SP) 인증은 지원되지 않습니다.**
- 현재 Azure AI 에이전트에는 **Fabric data agent를 1개만** 지식 원본으로 추가할 수 있습니다.

## ⚡ 용량 켜고 끄기 (비용 관리 — 중요)

> **F2는 Active일 때만 과금**됩니다(시간당 **$0.36** ≈ 24×7 시 **월 약 $263**). 그리고
> **에이전트를 호출해도 Fabric 용량은 자동으로 켜지지 않습니다**(`EndpointNotFound` 실패).
> 따라서 **필요할 때만 직접 resume → 질의 → 끝나면 suspend** 하세요. 이렇게 쓰면 보통 **월 몇 달러**면
> 충분합니다(예: 하루 1시간×20일 ≈ $7.2). suspend 중에도 **레이크하우스·Delta 테이블·Data Agent·
> 연결·에이전트는 전부 보존**됩니다(컴퓨트만 $0).

> 아래 명령은 `.env`의 값을 사용합니다. 먼저 로드하세요: `set -a; source .env; set +a`

**① 켜기 (resume) — `fabric-onelake-analyst`로 Fabric 질의하기 전에 실행:**
```bash
az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/resume?api-version=2023-11-01"
```

**② 끄기 (suspend) — 다 쓰고 나면 반드시 실행(과금 중지):**
```bash
az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/suspend?api-version=2023-11-01"
```

**상태 확인:**
```bash
az rest --method get --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME?api-version=2023-11-01" --query "properties.state" -o tsv   # Active / Paused
```

**완전 삭제(영구 정리, 더 이상 안 쓸 때):**
```bash
az resource delete -g "$AZURE_RESOURCE_GROUP" --resource-type Microsoft.Fabric/capacities -n "$FABRIC_CAPACITY_NAME" --api-version 2023-11-01
```

| 사용 방식 | 대략 비용/월 |
|---|---|
| 24×7 계속 켜둠 | **~$263** (권장 안 함) |
| 필요할 때만 켜고 끔(하루 1h×20일) | **~$7** |
| 1년 예약(reservation) | ~$155 |
| suspend 유지 | **$0**(컴퓨트) |

## 현재 진행 상태 (이 랩 인스턴스 기준) — ✅ 전체 완료·검증

> 아래는 **이 저장소를 만든 레퍼런스 환경(`rg-maf-lab`)의 완료 상태**입니다. 처음 시작하는
> 분은 위 "사전 준비 → 빠른 시작" 순서로 따라 하면 동일한 결과를 재현할 수 있습니다.

**End-to-end 작동 확인됨**: Foundry 에이전트가 Microsoft Fabric 도구(OBO) → Fabric Data Agent →
OneLake 레이크하우스를 질의해 **실제 데이터로 정확히 응답**합니다.

테스트 질문 *"매출 상위 3개 제품"* → 에이전트 응답(출처 인용 포함)이 실제 데이터와 **정확히 일치**:
- Contoso Ultrabook 14: 169,059 · Ultrabook 16: 161,096 · 4K Monitor: 58,293 ✅

완료 항목:
- Foundry 에이전트 **`fabric-onelake-analyst`** (v2, Fabric 도구 부착) — OBO 질의 테스트 통과
- **F2 용량 `capmaflab`**(westus3) → 워크스페이스 **`maf-onelake-ws`**
- **레이크하우스 `maf_lakehouse`** + OneLake **Delta 테이블 3개**(`products`/`customers`/`sales`)
- **Data Agent `maf-onelake-dataagent`** — 레이크하우스 데이터소스 + 3테이블로 **게시됨**
- **Foundry "Microsoft Fabric" 연결 `fabric-onelake-conn`** — `scripts/32`로 생성(코드 전용)

재현 순서: 용량 → `scripts/15` → `scripts/20`+`scripts/26` → (포털)Data Agent 게시 →
`scripts/32`(연결) → `scripts/40`(도구 부착) → `scripts/50`(테스트).

> 💸 **F2 비용**: 테스트가 끝나 `capmaflab`를 **suspend(일시중단)** 했습니다(과금 중지, 데이터 보존).
> 다시 쓰려면 resume, 영구 정리는 삭제(명령은 `scripts/10_create_fabric_capacity.sh` 하단).

> 비용: 위 경로는 **무료 Trial** 기준 $0. 유료 F2(시간당 $0.36, suspend 가능)는 대안일 뿐입니다.
