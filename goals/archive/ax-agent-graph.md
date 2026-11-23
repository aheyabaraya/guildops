# 목표 — AX 에이전트 그래프

## 목적

GuildOps에서 만든 분석, 설계, 제작 순서를 노드 단위 그래프로 고정한다. 이 그래프는 GuildOps 한 건의 메모가 아니다. 다른 AX 업무에도 같은 노드, 같은 판단 기준, 같은 출력 스키마를 붙여 자동으로 다시 돌리기 위한 하네스다.

AX의 목적은 현업의 문제를 찾아 업무 흐름을 설계하고, AI와 데이터를 나눠 실행 가능한 해결을 만들고, 사람이 최종 검토하게 하는 것이다. GuildOps에서는 그 현업이 길드 운영이다. 총무 한 사람에게 입력과 설명이 몰리는 일과, 구성원이 근거를 보지 못하는 일을 함께 줄인다.

결정론적 계산의 결과와, 결정론이 아닌 해석은 모두 AI가 목적에 맞는지 판단한다. 계산 자체를 AI가 대신하지는 않는다. 금액, 합계, 잔액, 중복, 권한은 코드가 만든다. AI는 그 코드 결과가 목적을 지키는지, 근거가 있는지, 위험이 낮은지 판단한다. 효율, 유지보수, 확장은 그 판단의 필수 항목이다. 위험만 낮추고 나중에 고치기 어려운 구조를 고르지 않는다. 사람이 최종 검토하고, 그 전에 운영 정책이나 스키마를 잠그지 않는다.

이 세션이 만드는 개발 절차도 ax-agent의 한 분류다. GuildOps 서비스 제작은 같은 그래프의 적용 하나다. 서비스 세션과 그래프를 서로 다른 방법론으로 만들지 않는다.

이 작업은 기존 GuildOps CORE 케이스 안의 하네스다. 네 번째 포트폴리오 프로젝트가 아니다. 담당 정체성은 AX 기획과 운영 실행이다.

## 이미 있는 것

저장소는 비공개 `https://github.com/aheyabaraya/guildops` 다. `main`에는 PR #1, #2가 머지되어 있다.

읽을 순서: `AGENTS.md`, `NEXT.md`, `sources/vision/PURPOSE.md`, `STATUS.md`, 매핑 계약, `model-context/MODEL_CONTEXT.md`, `skills/source-to-schema/SKILL.md`, `goals/README.md`. 위키와 이 목표 파일은 지침과 계약을 덮어쓰지 않는다.

이미 채택된 운영 판단은 `wiki/decisions.md`의 D14부터 D20이다. 입력 칸 우선, 길드 잔여, 작성자와 다른 승인자, 기능 단위 모델 팩, 로컬 워크북, `ax-guildops`만 전용 데이터베이스, 시트는 첫 유입.

매핑 제안은 `python3 check/check_mapping_proposal.py`가 허용 목록, 출처, 금액 오인을 거부한다. 모델 호출은 `./bin/grok-feature`와 `model-context/features/` 다. 아이돌에서 가져올 것은 스키마 검사, 스킬의 읽기/쓰기 계약, 사람 승인, 위키가 원본이 아니라는 점이다. MV 제작 파이프라인은 가져오지 않는다.

## 이 세션이 만들 것

경로 접두사는 `ax-agent/` 다. 브랜치와 PR 제목도 `ax-agent/` 로 시작한다. `service/`, `adapters/`, 로컬 화면은 이 세션이 수정하지 않는다.

1. `ax-agent/AGENTS.md`  
   재사용 그래프의 규칙. 제품 금액, 신원, 권한 규칙이 충돌하면 `guildops/AGENTS.md`와 매핑 계약이 이긴다.
2. `ax-agent/skills/ax-workflow/SKILL.md`  
   `## Required Reads`와 `## Read / Write Contract`가 있다. 읽기는 노드 입력 스키마와 허용된 근거. 쓰기는 그 노드의 출력 JSON 하나.
3. `ax-agent/graph.yaml`  
   아래 아홉 노드와 순서. 적용 이름 `guildops-service`를 하나 둔다. 다른 AX는 나중에 적용 이름만 추가한다.
4. `ax-agent/harness/nodes/*.schema.json`  
   노드마다 하나의 JSON Schema. 판단 요소가 빠지거나, 상태가 허용 목록 밖이거나, AI 출력이 승인된 금액이면 검사가 실패한다.
5. `ax-agent/check_node_output.py`와 테스트.  
   표준 라이브러리만 사용한다. 맞는 출력 하나를 받아들이고, 판단 누락, 근거 누락, 금액 승인 표현을 거부한다.

## 노드

각 노드의 출력에는 `node_id`, `application`, `status`, `purpose_link`, `evidence`, `ai_judgment`, `unresolved`가 있다. `ai_judgment`에는 `risk`, `efficiency`, `maintainability`, `extensibility`, `recommendation`이 있다. `status`는 `proposed`, `needs_human`, `rejected`만 허용한다. AI 출력의 상태에 `approved`, `posted`, `locked`를 넣으면 실패한다.

| 노드 | 단계 | 결정론적 일 | AI 판단 | 사람 |
| --- | --- | --- | --- | --- |
| `frame` | 분석 | 없음 | 누가 손해를 보거나 다투는지, 목적의 어느 문장과 연결되는지 | 없음 |
| `evidence` | 분석 | 파일 해시, 시트 수, 테스트 결과 | 그 근거가 규칙으로 충분한지. 부족하면 `unverified` | 없음 |
| `findings` | 분석 | 없음 | 선택지와 위험. 채택은 하지 않음 | 없음 |
| `options` | 설계 | 없음 | 둘 이상의 선택지. 목적, 위험, 효율, 유지보수, 확장을 함께 보고 하나를 제안 | 없음 |
| `structure` | 설계 | 허용 목록과 금액 효과 검사 | 제안이 공통 구조를 지키는지 | 없음 |
| `human_packet` | 설계 | 패킷에 잠금 상태가 없는지 검사 | 사람이 읽을 보고를 씀 | 이 노드의 보고를 보기 전에 정책을 잠그지 않음 |
| `implement` | 제작 | 테스트가 나쁜 경우를 실패시키는지 | 변경 범위가 노드 목적 안인지 | 없음 |
| `judge_result` | 제작 | 테스트 명령의 통과 여부 | 통과한 결과가 목적을 충족하는지. 실패를 통과로 쓰지 않음 | 없음 |
| `handoff` | 제작 | 버전과 변경 기록이 같은 PR에 있는지 | PR이 한 방향만 담는지 | 머지는 사람 |

순서는 `frame`에서 `handoff`까지다. `human_packet`을 건너뛰고 `implement`로 가지 않는다. 사람이 그 패킷을 보기 전에 스키마 잠금, 원격 데이터베이스 적용, 금액 정책 채택을 하지 않는다.

## 판단 기준

자료를 보면 네 가지를 출력한다.

1. 누가 손해를 보거나 다투게 되는가.
2. 선택지마다 위험, 효율, 유지보수, 확장이 어떤가.
3. 목적을 지키면서 위험이 낮고, 이후 게임이나 AX 적용을 노드 추가만으로 받을 수 있는 처리.
4. 사람에게 올릴 보고.

`operator=approver`는 가상 데이터에 두 역할을 둔다는 뜻으로 유지한다. 한 사람으로 합치면 D16과 충돌한다. 이 세션이 그 역할을 합치지 않는다.

워크북 전체, `.env`, 토큰, 자격 파일을 모델 입력에 붙이지 않는다. 닉네임과 원장 셀을 저장소와 스키마 예시에 넣지 않는다. 예시 이름은 `synthetic-`으로 시작한다.

## 완료

아래가 한 PR 안에서 끝나야 이 세션의 목표가 완료다.

- 그래프 파일과 노드 스키마 아홉 개.
- 검사기가 좋은 출력 하나를 받아들이고 나쁜 출력 셋을 거부한다.
- `guildops-service` 적용이 그래프에 하나 있다. 서비스 코드는 수정하지 않았다.
- `CHANGELOG.md`와 `wiki/decisions.md`에 이 하네스의 범위를 적었다. 매핑 계약 버전은 올리지 않는다. 파운데이션 버전은 계약 JSON과 `VERSION`을 같이 올린다.
- `ax-guildops`에 SQL을 적용하지 않았다. 공개 URL, 측정값, Discord, OCR, 공식 게임 API를 만들지 않았다.

## 하지 않는 일

로컬 화면, 정산 파이프라인 변경, 원격 스키마 적용, Google Sheets 연결, 다른 제품의 운영 데이터베이스 사용, 네 번째 포트폴리오 케이스, 아이돌 MV 파이프라인 복제.
