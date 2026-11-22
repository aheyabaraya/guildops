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
| 단계 플랜 | `goals/plans/` | `service/` | 01·02 문서 잠금. 03 코드 있음. 다음 코드 04부터 09 그래프까지 |
| 지금 할 일 | `goals/work-now.md` | `service/` | plans 목록의 짧은 판 |
| 길드 서비스 면 | `goals/guildops-service-face.md` | `service/` | 면의 목적 |
| GuildOps 로컬 엔진 | `goals/guildops-service.md` | `service/` | 파이프라인, 시나리오. 면은 service-face가 이긴다 |
| 서비스 이후 제작 그래프 | `goals/ax-agent-after-service.md` | `ax-agent/` | 서비스 면이 보인 뒤에만 |
| AX 에이전트 그래프 초안 | `goals/ax-agent-graph.md` | `ax-agent/` | 지금 손대지 않는다 |
| AX 노드 모델 컨텍스트 | `goals/ax-agent-model-context.md` | `ax-agent/` | 지금 손대지 않는다 |

같은 비공개 저장소 `https://github.com/aheyabaraya/guildops` 에서 진행한다. PR은 접두사와 경로로 나눈다. 한 PR에 서비스 면과 `ax-agent/`를 섞지 않는다. 지금 손은 서비스 면이다. 공용 파일은 `CHANGELOG.md`, `NEXT.md`, `wiki/` 의 자기 절만 고친다.

서비스 세션은 그래프가 없다고 멈추지 않는다. 그래프 세션은 대시보드+챗봇이 보이기 전에 시작하지 않는다.
