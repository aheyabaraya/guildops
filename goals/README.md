# 두 세션을 열기 전에

이 파일은 지도다. `AGENTS.md`, 계약, 스키마를 덮어쓰지 않는다.

기준: 2026-11-22. 노드 그래프는 `ax-agent/harness`에 있다. 작성 계획은 `goals/ax-agent-model-context.md`다.

## 끝난 설계

- 게임, 길드, 구성원. 시트는 첫 유입이고 이후 운영은 데이터베이스.
- 초안 표와 2026-11-02부터 2026-11-27까지의 가상 한 달. 검사 22개 통과 당시의 규칙.
- 판단 D14부터 D20. 금액은 결정론적 코드. 모델은 기능 팩과 Grok CLI medium.
- 작성자와 승인자는 다른 사람. `operator=approver`를 한 사람으로 합치는 변경은 없다.

## 끝나지 않은 설계

- 유입 이후를 로컬 화면에서 관리하는 서비스. 분배, 보스 시간, 아이템 등급, 구성원 조회.
- 시트의 등급, 세율, 수식, 기초잔액 숫자. 시트 이름에는 공성과 세금이 없고, 시나리오 금액은 비어 있다.

AX 노드 그래프와 출력 검사는 `ax-agent/`에 있다. 적용 이름은 `guildops-service`다. 다른 AX는 적용 이름을 추가한다. 노드 산문은 `ax-agent/model-context/`에 있다. 작성 계획 원문은 `goals/ax-agent-model-context.md`다.

## 세션

| 세션 | 목표 원문 | 브랜치 접두사 | 주로 건드리는 경로 |
| --- | --- | --- | --- |
| AX 에이전트 그래프 | `goals/ax-agent-graph.md` | `ax-agent/` | `ax-agent/` |
| AX 노드 모델 컨텍스트 | `goals/ax-agent-model-context.md` | `ax-agent/` | `ax-agent/model-context/`, 노드 스키마, 검사기 |
| GuildOps 로컬 서비스 | `goals/guildops-service.md` | `service/` | `service/`, `adapters/`, 로컬 화면 |

같은 비공개 저장소 `https://github.com/aheyabaraya/guildops` 에서 진행한다. PR은 접두사와 경로로 나눈다. 한 PR에 두 방향을 섞지 않는다. 공용 파일은 `CHANGELOG.md`, `NEXT.md`, `wiki/` 의 자기 절만 고친다.

서비스 세션은 그래프가 머지되기 전에 `AGENTS.md`의 판단 기준으로 진행한다. 그래프 세션은 화면 구현을 기다리지 않는다.
