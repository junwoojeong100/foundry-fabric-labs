# 2. Fabric 환경 생성

Data Agent를 호스팅할 지원 용량, 워크스페이스, Lakehouse를 준비합니다.

## 2.1 지원되는 용량

- **권장 랩 경로**: Azure F2 이상
- **기존 고객 대안**: Fabric이 활성화된 Power BI Premium P1 이상
- **지원되지 않음**: Fabric Trial, Power BI PPU

> Fabric Trial은 Lakehouse 같은 일반 Fabric 항목을 만들 수 있지만, 현재 Data Agent를 포함한
> AI Experiences는 지원하지 않습니다.

## 2.2 F2 용량 생성

`.env`에서 다음 값을 채웁니다.

```dotenv
AZURE_SUBSCRIPTION_ID=
AZURE_RESOURCE_GROUP=
FABRIC_CAPACITY_NAME=
FABRIC_CAPACITY_SKU=F2
FABRIC_CAPACITY_LOCATION=
FABRIC_CAPACITY_ADMIN=
```

용량 이름은 소문자로 시작하는 3~63자의 소문자·숫자 조합이어야 합니다. 관리자는 같은
테넌트의 사용자 UPN이어야 하며 B2B 게스트는 용량 관리자가 될 수 없습니다.
`AZURE_RESOURCE_GROUP`은 이미 존재해야 합니다.

```bash
./scripts/10_create_fabric_capacity.sh
```

스크립트는 `Microsoft.Fabric` 공급자를 등록하고 Bicep으로 용량을 생성합니다. 가격은 지역별로
다르므로 [Microsoft Fabric 가격](https://azure.microsoft.com/pricing/details/microsoft-fabric/)에서
확인하세요. 공급자가 아직 등록되지 않았다면 구독 범위의 공급자 등록 권한이 필요하고, 배포
대상 리소스 그룹에는 Contributor 이상 권한이 필요합니다.

## 2.3 워크스페이스·용량 할당·Lakehouse 자동 생성

```bash
python3 scripts/15_setup_fabric_workspace.py
```

필요 권한:

- 워크스페이스 생성: Fabric에서 워크스페이스 생성이 허용된 사용자
- 워크스페이스 용량 할당: 워크스페이스 **Admin** + 용량 **Admin 또는 Contributor 권한**
- Lakehouse 생성: 워크스페이스 **Contributor** 이상

스크립트는 다음을 수행합니다.

1. `FABRIC_CAPACITY_NAME`의 활성 F2+ 용량 선택
2. `FABRIC_WORKSPACE_NAME` 워크스페이스가 없으면 생성
3. 용량 할당 완료까지 polling
4. `FABRIC_LAKEHOUSE_NAME` Lakehouse 생성 완료까지 polling

여러 F2+ 용량이 보이면 안전을 위해 임의 선택하지 않고 `FABRIC_CAPACITY_NAME` 설정을
요구합니다. 출력된 `FABRIC_WORKSPACE_ID=<GUID>`를 `.env`에 기록해야 이후 Foundry 연결
스크립트가 정확한 워크스페이스를 사용합니다. 이 값은 이름이 같은 워크스페이스가 여러 개일
때 잘못 선택되는 것도 방지합니다.

## 2.4 포털 수동 경로

기존 P1+ 용량을 사용하거나 포털에서 직접 설정하려면:

1. Fabric → **Workspaces** → **New workspace**
2. Workspace settings → **Workspace type/License info**
3. 지원되는 F2+ 또는 Fabric 사용 P1+ 용량 선택
4. **New item** → **Lakehouse**
5. 이름을 `.env`의 `FABRIC_LAKEHOUSE_NAME`과 같게 설정

워크스페이스 URL의 `/groups/<workspace-id>/` GUID를 `FABRIC_WORKSPACE_ID`에 기록할 수
있습니다. 비워두면 스크립트가 이름으로 찾습니다.

다음 → [03-onelake-데이터-적재.md](03-onelake-데이터-적재.md)
