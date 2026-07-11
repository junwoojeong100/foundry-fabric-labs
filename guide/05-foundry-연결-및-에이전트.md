# 5. Foundry 연결·에이전트 생성

## 5.1 Microsoft Fabric 연결

### 방법 1) 에이전트 UI(권장)

1. [Microsoft Foundry](https://ai.azure.com) → 프로젝트 → **Build and Customize → Agents**
2. 새 에이전트를 만들거나 기존 에이전트 선택
3. **Knowledge → Add → Microsoft Fabric**
4. **New connection**
5. custom key 입력:
   - `workspace-id`: 게시 URL의 workspace GUID
   - `artifact-id`: 게시 URL의 Data Agent GUID
6. 두 값 모두 **Is Secret** 선택
7. 연결 이름을 `.env`의 `FABRIC_CONNECTION_NAME`과 같게 지정

이미 연결이 있으면 새로 만들지 않고 재사용합니다.

### 방법 2) 스크립트

UI 롤아웃 차이가 있거나 반복 가능한 자동화가 필요하면:

```bash
./scripts/32_create_fabric_connection.sh
```

스크립트는 동일한 `workspace-id`와 `artifact-id`를 Custom Keys 연결로 저장합니다.
이 경로는 ARM 프로젝트 연결 리소스를 쓰므로 Foundry User와 별도로 관리 평면 쓰기 권한
(예: Azure Contributor 또는 Foundry Owner)이 필요합니다.

연결 조회:

```bash
python3 scripts/30_get_fabric_connection.py
```

UI에서 연결하고 에이전트를 개발·테스트하는 사용자에게는 최소 Foundry User가 필요합니다.

## 5.2 Fabric 도구가 있는 에이전트 버전 생성

```bash
python3 scripts/40_create_agent.py
```

스크립트는 현재 공식 Prompt Agent 패턴을 사용합니다.

```python
from azure.ai.projects.models import (
    FabricDataAgentToolParameters,
    MicrosoftFabricPreviewTool,
    PromptAgentDefinition,
    ToolProjectConnection,
)
```

`FABRIC_CONNECTION_NAME`을 찾지 못하면 일반 에이전트를 대신 만들지 않고 오류로 종료합니다.
연결 형식은 `CustomKeys`여야 합니다. scripts/32로 만든 연결은 비밀이 아닌 metadata의
workspace/Data Agent ID까지 `.env`와 비교합니다. UI 연결은 비밀 custom key 값을 다시
조회할 수 없고 target을 노출하지 않을 수 있으므로 형식만 사전 확인하며, 이 경우 6단계
`FORCE_TOOL=1` E2E 검증이 실제 연결 대상의 최종 확인입니다. 성공 출력에는 반드시
`Fabric tool attached: yes`가 포함됩니다.

## 5.3 UI에서 직접 부착

5.1에서 **Knowledge → Add → Microsoft Fabric**으로 연결을 선택하면 같은 결과를 만들 수
있습니다. Instructions에는 영어로 도구 사용 조건을 명시합니다.

```text
For questions about products, customers, sales, revenue, orders, regions, or
segments, always use the Microsoft Fabric tool. Never answer those questions
from memory.
```

Foundry 모델은 도구 선택·오케스트레이션·최종 응답 생성에만 사용됩니다. Fabric Data Agent의
NL2SQL 내부 모델과는 별개입니다.

다음 → [06-테스트-및-문제해결.md](06-테스트-및-문제해결.md)
