# 2. Fabric 환경 생성

Lakehouse와 Data Agent를 호스팅할 **Fabric 용량 + 워크스페이스 + 레이크하우스**를 만듭니다.
용량은 두 가지 경로 중 하나를 선택하세요.

---

## 2.A 경로 A — Fabric Trial 용량(무료, 권장: POC)

가장 쉽고 비용이 없습니다(60일 평가판). 테넌트에서 자체 서비스 평가판이 허용되어 있어야 합니다.

1. [https://app.fabric.microsoft.com](https://app.fabric.microsoft.com) 에 **Foundry와 같은 계정**으로 로그인.
2. 우측 상단 **계정 관리자(Account manager)** → **무료 평가판 시작(Start trial)** 클릭.
3. 평가판이 활성화되면 자동으로 **Trial 용량(FT1)** 이 생깁니다.

> ⚠️ **실전 주의 — 꼭 "Microsoft Fabric" 평가판을 켜세요.**
> - 처음 로그인하면 Power BI **Free 라이선스**가 자동 부여되고 테넌트가 초기화됩니다(좋음).
> - 하지만 "Start trial"이 **Power BI Premium Per User(PPU/PP3)** 만 켜는 경우가 있는데,
>   **PPU로는 레이크하우스/Data Agent를 만들 수 없습니다**(`FeatureNotAvailable` 403).
> - 반드시 **Fabric 용량 평가판(FT1)** 이 필요합니다.
>
> **가장 확실한 방법(in-context 시작)**: 워크스페이스에서 **+ New item → Lakehouse**를 누르면
> "Fabric 용량이 없습니다 / 평가판 시작" 배너가 뜹니다 → **Start trial** 클릭 → FT1 용량이
> 생기며 레이크하우스가 그 자리에서 만들어집니다.
>
> 평가판 버튼이 전혀 없거나 막혀 있으면 관리자에게 *자체 서비스 평가판 허용*을 요청하거나
> 경로 B(F2)로 진행하세요.

### 용량을 준비한 뒤 — 워크스페이스 + 레이크하우스 자동 생성

용량(Trial 또는 F2)이 준비되면, 아래 한 줄이 **워크스페이스 생성 + 용량 할당 + 레이크하우스
생성**까지 한 번에 처리합니다(워크스페이스가 없으면 만들어 줍니다):

```bash
python3 scripts/15_setup_fabric_workspace.py   # 워크스페이스 생성 → FT1/F 용량 할당 → 레이크하우스 생성 (전부 자동)
```

이 스크립트는 **워크스페이스(`FABRIC_WORKSPACE_NAME`)가 없으면 만들고**, `PP*`(PPU)는 무시하고
`FT*`/`F*`(Fabric) 용량만 골라 할당한 뒤 레이크하우스를 생성합니다. 따라서 아래 **§2.1·§2.2(포털
수동 생성)는 건너뛰어도 됩니다** — 포털로 직접 하고 싶을 때만 참고하세요.

---

## 2.B 경로 B — F2 용량(유료, 자동화/프로덕션)

평가판이 불가하거나 IaC로 재현 가능한 환경이 필요하면 **F2 용량**을 만듭니다.

```bash
source .env
scripts/10_create_fabric_capacity.sh
```

스크립트가 하는 일:
- `Microsoft.Fabric` 공급자 등록(이미 등록되어 있으면 통과)
- `scripts/bicep/fabric-capacity.bicep`로 **F2** 용량 생성(관리자 = `FABRIC_CAPACITY_ADMIN`)

> **비용**: F2는 활성 상태에서 과금(약 US$0.36/시간). 사용하지 않을 땐 **suspend** 또는
> **삭제**하세요(명령은 `scripts/10_create_fabric_capacity.sh` 하단 주석 참고).

수동으로 하려면:

```bash
az deployment group create -g rg-maf-lab \
  -f scripts/bicep/fabric-capacity.bicep \
  -p name=capmaflab location=eastus2 skuName=F2 \
     adminMembers='["<your-upn>"]'
```

---

## 2.1 워크스페이스 생성 + 용량 연결 (포털 수동 — 선택, `scripts/15`로 자동화 가능)

1. Fabric 포털 왼쪽 **Workspaces** → **+ New workspace**.
2. 이름: `maf-onelake-ws` (= `.env`의 `FABRIC_WORKSPACE_NAME`).
3. **License mode**(라이선스 모드)에서:
   - 경로 A: **Trial**
   - 경로 B: **Fabric capacity** → 위에서 만든 `capmaflab` 선택.
4. 만들기.

> 워크스페이스 URL에서 **workspace-id(GUID)** 를 확인할 수 있습니다:
> `https://app.fabric.microsoft.com/groups/<workspace-id>/...`
> 이 값을 `.env`의 `FABRIC_WORKSPACE_ID`에 적어두면 이후 스크립트가 편합니다.

## 2.2 레이크하우스 생성 (포털 수동 — 선택, `scripts/15`로 자동화 가능)

1. 워크스페이스 안에서 **+ New item** → **Lakehouse**.
2. 이름: `maf_lakehouse` (= `.env`의 `FABRIC_LAKEHOUSE_NAME`).
3. 생성하면 OneLake에 `maf_lakehouse.Lakehouse`가 만들어지고 **Files / Tables** 영역이 보입니다.

이제 OneLake에 데이터를 넣을 준비가 되었습니다.

다음 → [03-onelake-데이터-적재.md](03-onelake-데이터-적재.md)
