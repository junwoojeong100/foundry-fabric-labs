# 4. Fabric Data Agent 생성·게시

Lakehouse 위에 **Fabric Data Agent**를 만들고, 테스트한 뒤 **게시(Publish)** 합니다.
게시된 Data Agent의 URL에서 Foundry 연결에 필요한 두 GUID(`workspace-id`, `artifact-id`)를
얻습니다. 이 단계는 Fabric 포털에서 진행합니다(코드 자동화 대상이 아님).

> 전제: 테넌트 관리자 설정에서 **Copilot/AI 기능**과 **Fabric Data Agent**가 허용되어 있어야
> 합니다(관리 포털 → Tenant settings). 용량은 **F2 이상 또는 Trial**.

> 🛈 **처음 만드는 경우**: 아래 **4.1부터** 진행하세요(워크스페이스에서 Data Agent 항목을 새로 만듭니다).
> *이 저장소의 레퍼런스 환경*에서는 `maf-onelake-dataagent` 항목이 이미 API로 생성돼 있어 4.1을
> 건너뛰고 4.2~4.4(데이터 원본 추가 → 테이블 선택 → 게시)만 했습니다.
>
> 프로그래밍 방식 구성·게시는 Data Agent SDK가 **Fabric Spark 런타임 안에서만** 동작하므로
> 노트북 잡으로 실행해야 합니다(`scripts/35`). 단, 작은 **F2에서는 Spark 잡이 실패**할 수 있어
> (이 환경에서 확인됨) **포털 구성·게시를 권장**합니다.

## 4.1 Data Agent 만들기

1. 워크스페이스(`maf-onelake-ws`) → **+ New item** → **Data agent**
   (구버전 명칭: *AI skill*). 이름 예: `maf-onelake-dataagent`.
2. **데이터 원본 추가**: 방금 만든 레이크하우스 `maf_lakehouse` 선택.
3. 노출할 **테이블 선택**: `products`, `customers`, `sales` 체크.

## 4.2 품질 높이기(권장)

NL2SQL 정확도를 위해 다음을 추가하면 좋습니다.

- **에이전트 지침(Instructions)**: 예) "이 데이터는 Contoso 리테일 판매 데이터다. 매출은
  sales.TotalAmount를 사용하고, 제품/지역은 products/customers와 조인한다."
- **예시 질문/쿼리(Example queries)**: 자주 쓰는 질문과 정답 SQL을 1–3개 등록.

## 4.3 테스트(Fabric 안에서)

Data Agent 화면의 채팅창에서 먼저 확인합니다.

- "매출 상위 3개 제품은?"
- "지역별 매출 합계를 알려줘"
- "지난달 주문 건수와 총액은?"

원하는 결과가 나오면 다음으로 진행합니다.

## 4.4 **게시(Publish)** — 필수

오른쪽 위 **Publish**를 눌러 게시합니다. **게시하지 않으면 Foundry에서 사용할 수 없습니다.**

게시 후 Data Agent의 URL을 확인하면 다음 형식입니다.

```
https://fabric.microsoft.com/groups/<workspace-id>/aiskills/<artifact-id>
```

두 GUID를 `.env`에 기록하세요.

```bash
# .env
FABRIC_WORKSPACE_ID=<workspace-id>
FABRIC_DATA_AGENT_ID=<artifact-id>
```

## 4.5 사용자 권한 부여(OBO 대비)

에이전트를 호출할 **각 사용자**에게:

- Data Agent **공유(Share)** → 최소 **읽기/실행** 권한.
- 원본 레이크하우스 **Read**(테이블 접근 포함).

> 권한이 없으면 5–6단계 테스트에서 Fabric 호출이 403으로 실패합니다.

다음 → [05-foundry-연결-및-에이전트.md](05-foundry-연결-및-에이전트.md)
