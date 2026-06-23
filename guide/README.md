# 가이드: Foundry 에이전트 ↔ Fabric OneLake 연동

Microsoft Foundry 에이전트가 Microsoft Fabric **OneLake**의 데이터를 자연어로 분석하도록
만드는 전체 과정을 단계별로 안내합니다. 순서대로 따라 하세요.

| 단계 | 문서 | 내용 |
|---|---|---|
| 1 | [01-사전준비.md](01-사전준비.md) | 구독·라이선스·역할·도구 등 사전 요건 점검 |
| 2 | [02-fabric-환경-생성.md](02-fabric-환경-생성.md) | Fabric 용량(Trial 또는 F2) + 워크스페이스 + 레이크하우스 |
| 3 | [03-onelake-데이터-적재.md](03-onelake-데이터-적재.md) | 데모 데이터 생성 → OneLake 업로드 → Delta 테이블 |
| 4 | [04-fabric-data-agent-생성.md](04-fabric-data-agent-생성.md) | Fabric Data Agent 생성·테스트·**게시** |
| 5 | [05-foundry-연결-및-에이전트.md](05-foundry-연결-및-에이전트.md) | Foundry에 Fabric 연결 만들고 에이전트에 도구 부착 |
| 6 | [06-테스트-및-문제해결.md](06-테스트-및-문제해결.md) | 플레이그라운드/스크립트 테스트 + 문제 해결 |

## 전체 아키텍처

```mermaid
sequenceDiagram
    participant U as 사용자
    participant FA as Foundry 에이전트
    participant CN as Foundry "Microsoft Fabric" 연결
    participant DA as Fabric Data Agent (게시됨)
    participant LH as Lakehouse / OneLake
    U->>FA: 자연어 질문 (예: "매출 상위 제품?")
    FA->>FA: Fabric 도구를 쓸지 판단
    FA->>CN: 사용자 ID(OBO)로 호출
    CN->>DA: workspace-id + artifact-id
    DA->>LH: NL2SQL 질의(사용자 권한 범위)
    LH-->>DA: 결과 행
    DA-->>FA: 요약/데이터
    FA-->>U: 최종 답변
```

## 소요 시간 / 난이도

- 약 45–90분(승인·게시 대기 포함). 대부분의 시간은 Fabric 포털 작업입니다.
- Azure·Fabric 포털 기본 사용 경험이 있으면 충분합니다.

> 모든 명령은 저장소 루트의 `.env` 값을 사용합니다. 시작 전에 `cp .env.sample .env` 후
> 본인 환경 값으로 채워두세요.
