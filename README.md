# Foundry Agent ↔ Microsoft Fabric OneLake 연동 랩

Microsoft Foundry의 프롬프트 에이전트가 Microsoft Fabric Data Agent를 도구로 사용해
OneLake Lakehouse의 정형 데이터를 질의하는 실습입니다. 단계별 한국어 가이드와 자동화
스크립트를 제공합니다.

> **검증 기준: 2026-07-11**
>
> - Fabric Data Agent 자체는 GA이지만 **Foundry Agent Service와의 연결은 Preview**입니다.
>   Preview 기능은 SLA가 없으며 프로덕션 사용 전 별도 검토가 필요합니다.
> - 현재 Fabric Data Agent는 **영어 질문·지침을 지원 기준**으로 합니다. 이 문서는 한국어지만
>   Data Agent 구성과 합격 테스트는 영어로 진행합니다.
> - **Fabric Trial과 Power BI PPU는 Data Agent를 지원하지 않습니다.**
>   유료 **F2 이상** 또는 Fabric이 활성화된 기존 **P1 이상** 용량이 필요합니다.

```mermaid
flowchart LR
    U[사용자] -->|질문| A[Foundry 프롬프트 에이전트]
    A -->|Microsoft Fabric 도구<br/>사용자 OBO| C[Foundry Fabric 연결]
    C --> D[게시된 Fabric Data Agent]
    D -->|NL2SQL| L[(Lakehouse / OneLake<br/>products · customers · sales)]
    L --> D --> A -->|답변| U
```

## 언제 Fabric Data Agent를 쓰나

| 기준 | Azure AI Search | Fabric Data Agent |
|---|---|---|
| 데이터 | PDF·문서·웹페이지 같은 비정형 데이터 | Lakehouse·Warehouse·KQL·시맨틱 모델 같은 정형 데이터 |
| 처리 | 벡터/하이브리드 검색과 인용 | SQL/DAX/KQL 집계·조인·필터 |
| 질문 예 | “환불 정책은?” | “지역별 매출 합계는?” |
| 권한 | 인덱스와 보안 필터 | 호출 사용자 권한으로 OBO; 원본에 설정된 RLS/CLS도 적용 |

한 에이전트에 AI Search와 Fabric 도구를 함께 연결할 수도 있습니다. 단, 현재 Foundry
에이전트 하나에는 Fabric Data Agent를 하나만 추가할 수 있습니다.

## 저장소 구성

| 경로 | 설명 |
|---|---|
| [`guide/`](guide/README.md) | 1~6단계 전체 가이드 |
| `data/generate_data.py` | 결정적 Contoso 데모 CSV 생성 |
| `scripts/10_create_fabric_capacity.sh` | F2+ Fabric 용량 생성 |
| `scripts/15_setup_fabric_workspace.py` | 워크스페이스 생성·용량 할당·Lakehouse 생성 |
| `scripts/20_upload_to_onelake.py` | CSV를 OneLake `Files/raw`에 업로드 |
| `scripts/26_load_tables_direct.py` | 공식 Fabric Load Table API로 Delta 테이블 생성 |
| `scripts/25_load_tables_notebook.py` | Fabric Notebook용 Delta 적재 대안 |
| `scripts/35_create_data_agent.py` | Data Agent 생성·테이블 선택·게시 |
| `scripts/32_create_fabric_connection.sh` | Foundry Fabric 연결 자동 생성(UI 대안) |
| `scripts/40_create_agent.py` | Fabric 도구가 부착된 에이전트 버전 생성 |
| `scripts/50_invoke_agent.py` | Responses API로 에이전트 테스트 |
| `tests/test_lab.py` | REST 인증·API 계약·결정적 기대값 회귀 테스트 |

## 필수 요건

- Fabric과 Foundry가 **같은 Microsoft Entra 테넌트**에 있어야 합니다.
- 로컬 실행자는 `az login`으로 같은 테넌트의 사용자 계정에 로그인해야 합니다.
- Fabric 용량은 **F2 이상** 또는 Fabric이 활성화된 기존 **P1 이상**이어야 합니다.
- Fabric 관리자 설정에서 Data Agent에 필요한 Copilot/Azure OpenAI 설정을 허용해야 합니다.
- 개발자와 이 랩의 호출 사용자에게 Foundry **Foundry User** 역할이 필요합니다.
- 호출 사용자에게 게시된 Data Agent와 원본 Lakehouse의 **Read** 권한이 필요합니다.
- 이 Foundry 연결은 사용자 OBO를 사용하므로 **서비스 주체 호출은 지원되지 않습니다**.
  Fabric Data Agent 직접 호출의 별도 서비스 주체 Preview와는 다른 경로입니다.

자세한 체크리스트는 [`guide/01-사전준비.md`](guide/01-사전준비.md)를 따르세요.

## Foundry 프로젝트가 없는 경우

포털에서는 [Microsoft Foundry](https://ai.azure.com)에서 새 프로젝트를 만들고, **Discover →
Models**에서 사용 가능한 채팅 모델을 배포합니다. 프로젝트 Overview에서 표시되는
**프로젝트 엔드포인트를 그대로 복사**하세요.

Azure CLI 2.67.0 이상을 사용할 경우:

```bash
RG=rg-foundry-fabric-lab
LOC=eastus
ACCOUNT="replace-with-a-globally-unique-name"
PROJECT=proj-foundry-fabric-lab

az group create --name "$RG" --location "$LOC"
az cognitiveservices account create \
  --name "$ACCOUNT" \
  --resource-group "$RG" \
  --kind AIServices \
  --sku S0 \
  --location "$LOC" \
  --custom-domain "$ACCOUNT" \
  --allow-project-management

az cognitiveservices account project create \
  --name "$ACCOUNT" \
  --resource-group "$RG" \
  --project-name "$PROJECT" \
  --location "$LOC"
```

모델 이름·버전·SKU는 지역과 할당량에 따라 달라지므로 포털의 기본 배포를 권장합니다.
CLI 예제가 필요하면 최신 [Foundry 리소스 빠른 시작](https://learn.microsoft.com/azure/foundry/tutorials/quickstart-create-foundry-resources)을
기준으로 선택하세요.

## 빠른 시작

```bash
# 1) 로그인과 로컬 설정
TENANT_ID="replace-with-tenant-id"
SUBSCRIPTION_ID="replace-with-subscription-id"
az login --tenant "$TENANT_ID"
az account set --subscription "$SUBSCRIPTION_ID"
cp .env.sample .env
# .env에 실제 값 입력
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

# 2) F2 용량 생성
./scripts/10_create_fabric_capacity.sh

# 3) 워크스페이스 + Lakehouse
python3 scripts/15_setup_fabric_workspace.py
# 출력된 workspace ID를 .env의 FABRIC_WORKSPACE_ID에 입력

# 4) 결정적 데모 데이터 생성·업로드·Delta 테이블 적재
python3 data/generate_data.py
python3 scripts/20_upload_to_onelake.py
python3 scripts/26_load_tables_direct.py

# 5) Data Agent 생성·세 테이블 선택·Publish
python3 scripts/35_create_data_agent.py
# 출력된 workspace/artifact ID를 .env의
# FABRIC_WORKSPACE_ID/FABRIC_DATA_AGENT_ID에 입력
# 포털에서 영어 질문 3개도 직접 테스트

# 6) Foundry 연결 생성
#    UI: Agents > Add knowledge > Microsoft Fabric > New connection
#    또는 자동화:
./scripts/32_create_fabric_connection.sh

# 7) 에이전트 생성·강제 도구 테스트
python3 scripts/40_create_agent.py
FORCE_TOOL=1 python3 scripts/50_invoke_agent.py
```

Python 스크립트와 저장소의 셸 스크립트는 루트 `.env`를 자동으로 읽습니다. 반면 아래처럼
직접 실행하는 `az` 명령은 `.env`를 현재 셸에 먼저 로드해야 합니다. 새 셸을 열면 먼저
`source .venv/bin/activate`를 실행합니다.

## 로컬 검증

Azure 리소스를 변경하지 않는 회귀 검사는 다음과 같이 실행합니다.

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q data scripts tests
bash -n scripts/*.sh
az bicep build --file scripts/bicep/fabric-capacity.bicep --stdout >/dev/null
```

## 합격 기준

기본 300행 데이터의 결정적 결과:

| 검증 | 기대값 |
|---|---:|
| 전체 매출 | `$542,865.11` |
| 1위 제품 | Contoso Ultrabook 14 — `$169,059.00` |
| 2위 제품 | Contoso Ultrabook 16 — `$161,096.00` |
| 3위 제품 | Contoso 4K Monitor — `$58,293.00` |
| 2026년 6월 거래 | 29건, `$50,334.88` |

Foundry 플레이그라운드 또는 `FORCE_TOOL=1` 스크립트 응답이 이 값과 일치해야 합니다.

## F 용량 비용 관리

F SKU 가격은 **지역과 계약 조건에 따라 달라집니다**. 최신 금액은
[Microsoft Fabric 가격](https://azure.microsoft.com/pricing/details/microsoft-fabric/)에서 확인하세요.
F SKU는 초 단위로 청구되며 최소 청구 단위는 1분입니다. 사용하지 않을 때 pause하면 컴퓨트
비용을 줄일 수 있지만, pause 전에 해당 용량의 콘텐츠가 사용 중이 아닌지 확인해야 합니다.

```bash
source .env

# 상태
az rest --method get \
  --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME?api-version=2023-11-01" \
  --query properties.state -o tsv

# 일시 중지 / 재개
az rest --method post \
  --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/suspend?api-version=2023-11-01"
az rest --method post \
  --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/resume?api-version=2023-11-01"
```

전체 절차는 [`guide/README.md`](guide/README.md)에서 시작하세요.
