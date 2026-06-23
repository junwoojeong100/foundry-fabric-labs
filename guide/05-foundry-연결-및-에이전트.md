# 5. Foundry 연결 생성 + 에이전트에 도구 부착

Foundry 프로젝트에 **Microsoft Fabric 연결**을 만들고, 그 연결을 에이전트의
**지식 원본(도구)** 으로 붙입니다.

## 5.1 "Microsoft Fabric" 연결 생성 (⚠️ 코드 전용 — 포털 UI 불가)

> **중요**: Microsoft Fabric 연결은 **새 Foundry 포털 UI에서 만들 수 없습니다.** 공식 문서에도
> *"Connection creation is supported only through code"* 로 명시되어 있습니다
> ([connections-add](https://learn.microsoft.com/azure/foundry/how-to/connections-add)).
> 그래서 새 포털엔 "Management center"나 Fabric 연결 항목이 안 보입니다. **스크립트로 생성하세요.**

검증된 ARM 스키마: `category=CustomKeys`, `authType=CustomKeys`, 키로 `workspace-id`+`artifact-id` 저장.

```bash
# .env 에 FABRIC_WORKSPACE_ID, FABRIC_DATA_AGENT_ID(게시된 data agent의 artifact-id),
# FABRIC_CONNECTION_NAME 가 채워져 있어야 함
./scripts/32_create_fabric_connection.sh
```

내부적으로 실행되는 명령(직접 쓰려면):

```bash
az rest --method put \
  --url "https://management.azure.com/subscriptions/<sub>/resourceGroups/rg-maf-lab/providers/Microsoft.CognitiveServices/accounts/<foundry-account>/projects/proj-maf-lab/connections/fabric-onelake-conn?api-version=2025-04-01-preview" \
  --body '{"properties":{"category":"CustomKeys","authType":"CustomKeys","target":"https://fabric.microsoft.com/groups/<workspace-id>/aiskills/<artifact-id>","isSharedToAll":false,"credentials":{"keys":{"workspace-id":"<workspace-id>","artifact-id":"<artifact-id>"}},"metadata":{}}}'
```

> 권한: 연결 생성은 **Foundry User / Contributor** 이상이 필요합니다(Cognitive Services User만으론 부족할 수 있음).

연결 ID 확인:

```bash
python3 scripts/30_get_fabric_connection.py
# id 형식: /subscriptions/…/projects/proj-maf-lab/connections/fabric-onelake-conn
```

## 5.2 에이전트에 Fabric 도구 부착

### 방법 1) 스크립트(권장)

```bash
source .env            # FABRIC_CONNECTION_NAME 이 채워져 있어야 함
python3 scripts/40_create_agent.py
```

- `FABRIC_CONNECTION_NAME`이 연결로 해석되면, 에이전트에 **Microsoft Fabric 도구**를 붙인
  **새 버전**을 만듭니다(최신 버전이 서비스됨).
- 출력 예: `Agent ready: name=fabric-onelake-analyst version=2 …  Fabric tool attached: yes`

스크립트가 사용하는 현재 API(요지):

```python
from azure.ai.projects.models import (
    PromptAgentDefinition, MicrosoftFabricPreviewTool,
    FabricDataAgentToolParameters, ToolProjectConnection)

conn = project.connections.get(FABRIC_CONNECTION_NAME)
agent = project.agents.create_version(
    agent_name=AGENT_NAME,
    definition=PromptAgentDefinition(
        model=MODEL_DEPLOYMENT_NAME,
        instructions="...Fabric 도구로 products/customers/sales를 질의하라...",
        tools=[MicrosoftFabricPreviewTool(
            fabric_dataagent_preview=FabricDataAgentToolParameters(
                project_connections=[ToolProjectConnection(project_connection_id=conn.id)]))],
    ),
)
```

### 방법 2) 포털 UI

1. **Build and customize** → **Agents** → 에이전트 선택(또는 **New agent**).
2. **Knowledge**의 **Add** → **Microsoft Fabric** → 위 연결 선택.
3. **지침(Instructions)** 에 도구 사용 규칙을 명시:
   "제품/고객/매출/주문 관련 질문은 반드시 Microsoft Fabric 도구로 레이크하우스를 질의하라."

> 제약: 현재 한 에이전트에는 **Fabric Data Agent를 1개**만 추가할 수 있습니다.

## 5.3 잘 호출되게 하는 팁

- 지침에 "어떤 질문일 때 Fabric 도구를 써라"를 구체적으로 적습니다.
- 테스트 시 강제로 도구를 쓰게 하려면 `tool_choice="required"`(스크립트 50의 `FORCE_TOOL=1`).

다음 → [06-테스트-및-문제해결.md](06-테스트-및-문제해결.md)
