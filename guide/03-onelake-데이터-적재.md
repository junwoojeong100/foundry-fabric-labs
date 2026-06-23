# 3. OneLake에 테스트 데이터 적재

데모 데이터(Contoso 리테일)를 만들고 OneLake에 올린 뒤, Data Agent가 질의할 수 있는
**Delta 테이블**로 적재합니다.

## 3.1 데모 데이터 생성

```bash
python3 data/generate_data.py
```

생성물(결정적 — 매번 동일):

| 파일 | 행 | 스키마 |
|---|---|---|
| `data/products.csv` | 12 | `ProductID, ProductName, Category, UnitPrice` |
| `data/customers.csv` | 8 | `CustomerID, CustomerName, Region, Segment` |
| `data/sales.csv` | 300 | `SaleID, OrderDate, CustomerID, ProductID, Quantity, UnitPrice, TotalAmount` |

매출 합계 약 **$542,865** , 기간 최근 약 6개월. (행 수는 `--rows`로 조정 가능)

## 3.2 OneLake(Files)로 업로드

> **선행 조건**: 워크스페이스가 Fabric 용량(Trial/F)에 있고 **레이크하우스가 존재**해야 합니다.
> 아직이면 트라이얼을 켠 뒤 `python3 scripts/15_setup_fabric_workspace.py`로 용량 할당+레이크하우스를
> 먼저 만드세요(guide/02 참고).

OneLake는 ADLS Gen2(DFS) 프로토콜을 그대로 지원하므로 표준 SDK로 업로드합니다.

```bash
python3 scripts/20_upload_to_onelake.py   # .env 자동 로드(FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_NAME)
```

업로드 위치: `…/<FABRIC_LAKEHOUSE_NAME>.Lakehouse/Files/raw/*.csv`
엔드포인트: `https://onelake.dfs.fabric.microsoft.com`
인증: `az login` 사용자(해당 워크스페이스에 **Contributor** 이상 권한 필요).

> 포털에서 확인: 레이크하우스 → **Files/raw/** 아래 3개 CSV가 보이면 성공.
> 드래그&드롭 업로드도 가능하지만, 스크립트를 쓰면 재현·자동화가 쉽습니다.

## 3.3 CSV → Delta 테이블 적재

Data Agent는 **Tables**(Delta)만 질의합니다. 두 방법 중 하나를 쓰세요.

### 방법 1) 노트북(권장, 재현 가능)

1. 레이크하우스 → **Open notebook** → **New notebook**.
2. 왼쪽에서 이 **레이크하우스를 기본(default)으로 연결**.
3. `scripts/25_load_tables_notebook.py` 내용을 셀에 붙여넣고 **Run all**.

스크립트는 `Files/raw/*.csv`를 읽어 `products / customers / sales` Delta 테이블을 만들고,
카테고리별 매출 요약을 출력해 검증합니다.

### 방법 2) 포털 "Load to tables"

각 CSV 우클릭 → **Load to tables** → **New table**. (날짜 타입은 자동 추론에 의존)

## 3.4 검증

레이크하우스 **Tables** 아래에 `products`, `customers`, `sales`가 보이고, SQL 분석
엔드포인트(또는 노트북)에서 다음이 동작하면 완료입니다.

```sql
SELECT p.ProductName, SUM(s.TotalAmount) AS revenue
FROM sales s JOIN products p ON s.ProductID = p.ProductID
GROUP BY p.ProductName ORDER BY revenue DESC LIMIT 3;
```

다음 → [04-fabric-data-agent-생성.md](04-fabric-data-agent-생성.md)
