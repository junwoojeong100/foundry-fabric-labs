# 가이드: Foundry 에이전트 ↔ Fabric OneLake

아래 문서를 순서대로 진행합니다.

> **중요**
>
> - Foundry와 Fabric Data Agent 연결은 Preview입니다.
> - Fabric Trial·Power BI PPU는 Data Agent를 지원하지 않습니다. F2+ 또는 Fabric 사용 P1+가 필요합니다.
> - 현재 Fabric Data Agent는 영어 질문·지침을 지원 기준으로 합니다.

| 단계 | 문서 | 내용 |
|---|---|---|
| 1 | [01-사전준비.md](01-사전준비.md) | 테넌트·용량·RBAC·관리자 설정·도구 |
| 2 | [02-fabric-환경-생성.md](02-fabric-환경-생성.md) | F2+ 용량·워크스페이스·Lakehouse |
| 3 | [03-onelake-데이터-적재.md](03-onelake-데이터-적재.md) | CSV 업로드·Delta 테이블 적재 |
| 4 | [04-fabric-data-agent-생성.md](04-fabric-data-agent-생성.md) | REST/포털 Data Agent 구성·영어 테스트·게시·공유 |
| 5 | [05-foundry-연결-및-에이전트.md](05-foundry-연결-및-에이전트.md) | Foundry 연결·Fabric 도구 부착 |
| 6 | [06-테스트-및-문제해결.md](06-테스트-및-문제해결.md) | E2E 검증·문제 해결·정리 |

```mermaid
sequenceDiagram
    participant U as 사용자
    participant FA as Foundry 에이전트
    participant CN as Fabric 연결
    participant DA as 게시된 Fabric Data Agent
    participant LH as Lakehouse
    U->>FA: 영어 데이터 질문
    FA->>CN: 사용자 ID(OBO)
    CN->>DA: workspace-id + artifact-id
    DA->>LH: NL2SQL 읽기 질의
    LH-->>DA: 결과
    DA-->>FA: 근거 데이터
    FA-->>U: 최종 답변
```

모든 명령은 저장소 루트에서 실행합니다.
