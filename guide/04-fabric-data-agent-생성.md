# 4. Fabric Data Agent 생성·게시

## 4.1 관리자 설정 확인

Fabric Admin portal → **Tenant settings**에서 다음을 확인합니다.

- **Users can use Copilot and other features powered by Azure OpenAI**
- **Capacities can be designated as Copilot in Fabric capacities**
- 용량 지역에 따라 cross-geo 처리·저장·대화 기록 설정

설정 반영에는 최대 약 1시간이 걸릴 수 있습니다. Foundry 같은 비-Fabric 서비스로 응답을
보내면 Fabric 규정 준수 경계나 지역 밖에서 처리·저장될 수 있으므로 조직 정책을 확인합니다.

## 4.2 Data Agent 만들기

### 방법 1) REST 자동화(권장)

```bash
python3 scripts/35_create_data_agent.py
```

스크립트는 공식 Fabric Data Agent public REST API(Preview)를 사용해 다음을 수행합니다.

- `FABRIC_DATA_AGENT_NAME`과 같은 이름의 Data Agent를 생성하거나 재사용
- `FABRIC_LAKEHOUSE_NAME`을 datasource로 추가
- `products`, `customers`, `sales` 선택
- 4.3의 영어 지침 적용
- staging 구성을 게시하고 게시된 테이블 선택을 재검증

출력된 `FABRIC_WORKSPACE_ID`와 `FABRIC_DATA_AGENT_ID`를 모두 `.env`에 입력합니다. 이
경로는 F2에서 동작하며 Fabric Notebook, Spark 세션, `fabric-data-agent-sdk` 설치가
필요하지 않습니다.
같은 이름의 항목을 삭제한 직후 이름이 예약됐다는 오류가 나면 워크스페이스 **Recycle bin**에서
해당 항목을 영구 삭제하거나 보존 기간이 끝난 뒤 다시 실행합니다.
같은 이름의 기존 Agent에 다른 datasource나 선택된 테이블이 있으면 스크립트는 이를 임의로
삭제하지 않고 중단합니다. 이 랩 전용 Agent 이름을 사용하거나 기존 구성을 먼저 정리하세요.

### 방법 2) Fabric 포털

1. 워크스페이스 → **New item**
2. **Fabric data agent** 검색·선택
3. 이름: `maf-onelake-dataagent`
4. OneLake catalog에서 `maf_lakehouse` 추가
5. `products`, `customers`, `sales` 테이블 선택

구버전 화면에서는 *AI skill*이라는 명칭이 보일 수 있습니다.

## 4.3 영어 지침과 예시 쿼리

현재 Data Agent는 비영어 언어를 지원하지 않으므로 지침·예시·직접 테스트를 영어로 작성합니다.

권장 지침:

```text
This is Contoso retail sales data.
Revenue means SUM(sales.TotalAmount).
Join sales to products by ProductID and to customers by CustomerID.
Use OrderDate for date filters. Return only data supported by the selected tables.
```

예시 질문:

```text
Question: What are the top 3 products by total revenue?
Question: Rank all regions by total revenue.
Question: How many sales transactions occurred in June 2026, and what was total revenue?
```

자주 쓰는 질문은 Data Agent 채팅에서 생성된 SQL과 기대 결과를 먼저 확인한 뒤 Example
queries로 등록합니다.
예를 들어 첫 질문에는 3단계의 `SELECT TOP (3) ... ORDER BY revenue DESC` 쿼리를 짝으로
등록할 수 있습니다.

Preview의 Example query 검증이 SQL endpoint에 연결하지 못해 `Failed to connect to server
...datawarehouse.fabric.microsoft.com`를 반환할 수 있습니다. 이때 `scripts/26` 성공과
Data Agent 채팅/E2E 응답을 먼저 확인합니다. 검증 상태가 `Invalid`인 예시는 삭제하고,
예시 없이 게시해도 Data Agent 질의 기능에는 문제가 없습니다.

## 4.4 Fabric 안에서 테스트

Data Agent 채팅에서 위 영어 질문을 실행하고 다음을 확인합니다.

- 생성 SQL이 읽기 전용인지
- 선택한 테이블만 사용하는지
- 3단계의 기대값과 일치하는지

## 4.5 게시

REST 자동화를 사용했다면 이미 게시가 완료됩니다. 포털 경로에서는 **Publish**를 선택합니다.
게시하면 공유 가능한 읽기 전용 버전이 생성되고, 초안은 계속 수정할 수 있습니다. Foundry는
게시되지 않은 버전을 사용할 수 없습니다.

게시된 endpoint 형식:

```text
https://fabric.microsoft.com/groups/<workspace-id>/aiskills/<artifact-id>
```

두 GUID를 `.env`에 기록합니다.

```dotenv
FABRIC_WORKSPACE_ID=<workspace-id>
FABRIC_DATA_AGENT_ID=<artifact-id>
```

## 4.6 사용자 공유

Foundry에서 호출할 각 사용자에게:

1. Data Agent를 공유합니다. 기본 공유 권한만으로 게시 버전을 질의할 수 있습니다.
2. 원본 Lakehouse에 **Read** 권한과 필요한 테이블 접근 권한을 부여합니다.

원본에 RLS/CLS 또는 기타 거버넌스 정책이 있으면 그대로 적용됩니다.

다음 → [05-foundry-연결-및-에이전트.md](05-foundry-연결-및-에이전트.md)
