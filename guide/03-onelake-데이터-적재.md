# 3. OneLake 데이터 적재

## 3.1 결정적 데모 데이터

```bash
python3 data/generate_data.py
```

| 파일 | 행 | 주요 열 |
|---|---:|---|
| `products.csv` | 12 | 제품·카테고리·단가 |
| `customers.csv` | 8 | 고객·지역·세그먼트 |
| `sales.csv` | 300 | 2025-12-17~2026-06-15 거래 |

기본 데이터의 전체 매출은 정확히 **$542,865.11**입니다. `--rows`를 사용하면 행 수와 기대값이
달라집니다.

## 3.2 OneLake `Files/raw` 업로드

```bash
python3 scripts/20_upload_to_onelake.py
```

스크립트는 Fabric REST API로 워크스페이스/Lakehouse GUID를 찾고, ADLS Gen2 호환 OneLake
엔드포인트에 다음 경로로 업로드합니다.

```text
<workspace-id>/<lakehouse-id>/Files/raw/products.csv
<workspace-id>/<lakehouse-id>/Files/raw/customers.csv
<workspace-id>/<lakehouse-id>/Files/raw/sales.csv
```

호출 사용자에게 대상 Lakehouse 쓰기 권한이 필요합니다(일반적으로 워크스페이스
Contributor 이상).

스크립트는 Get Workspace API가 반환하는 지역별 `oneLakeEndpoints.dfsEndpoint`를
자동으로 사용합니다. 특별한 네트워크 구성이 있을 때만 `.env`의 `ONELAKE_DFS_URL`로
재정의합니다. 워크스페이스 수준 Private Link는 workspace API/DFS FQDN, VNet 실행 환경,
Private DNS 구성이 모두 필요하므로 별도 네트워크 절차도 적용해야 합니다.

## 3.3 CSV를 Delta 테이블로 변환

Data Agent는 독립 CSV 파일이 아니라 Lakehouse **Tables**를 질의합니다.

### 방법 1) Fabric Load Table REST API(권장)

```bash
python3 scripts/26_load_tables_direct.py
```

공식 Load Table API를 사용해 세 파일을 `products`, `customers`, `sales` 관리형 Delta
테이블로 덮어쓰고, 각 비동기 작업·테이블 검색·SQL analytics endpoint metadata refresh
완료를 확인합니다. 이 API와 Foundry 연동은 Preview이므로 프로덕션에서는 조직의
배포·검증 절차를 별도로 적용하세요.
SQL endpoint refresh에는 워크스페이스 Contributor 이상이 필요하며, 스크립트가 Preview
API의 필수 `preview=true` 확인 매개 변수를 자동으로 추가합니다.

### 방법 2) Fabric Notebook

1. Lakehouse → **Open notebook** → **New notebook**
2. Lakehouse를 기본 Lakehouse로 연결
3. `scripts/25_load_tables_notebook.py`를 셀에 붙여넣고 실행

Notebook 경로는 `OrderDate`를 명시적으로 날짜 형식으로 변환합니다.

### 방법 3) 포털

`Files/raw`의 각 CSV → **Load to tables** → **New table**을 선택합니다.

## 3.4 검증

SQL analytics endpoint는 T-SQL을 사용하므로 `LIMIT`이 아니라 `TOP`을 사용합니다.

```sql
SELECT TOP (3)
    p.ProductName,
    ROUND(SUM(s.TotalAmount), 2) AS revenue
FROM dbo.sales AS s
JOIN dbo.products AS p ON s.ProductID = p.ProductID
GROUP BY p.ProductName
ORDER BY revenue DESC;
```

기대값:

1. Contoso Ultrabook 14 — 169059.00
2. Contoso Ultrabook 16 — 161096.00
3. Contoso 4K Monitor — 58293.00

`scripts/26`은 SQL endpoint metadata refresh API도 호출합니다. 포털에서 만든 테이블이
즉시 보이지 않으면 Lakehouse/SQL endpoint Explorer에서 **Refresh**를 실행하세요.

다음 → [04-fabric-data-agent-생성.md](04-fabric-data-agent-생성.md)
