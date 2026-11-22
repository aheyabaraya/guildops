# 기능명세 — 기본 가지 로컬 초안

기준: `main`의 파운데이션 `0.2.5`. 이 문서는 그 코드가 지금 하는 일을 적는다. 목적은 `PURPOSE.md`, 상태 숫자는 `STATUS.md`, 표 설명은 `schema/draft/REVIEW.md`이다. v0.4 설계서의 배포형 플랫폼 문장은 목적과 구축 순서이고, 이 명세의 구현 범위는 아래 진입점이다.

매핑 계약은 `0.1.0-unapproved`이다. 이 명세는 min의 스키마 잠금이 아니다.

## 사람

합성 길드마다 역할은 `operator`, `approver`, `member` 각 한 명이다. 길드 밖 `outsider`가 하나 더 있다. 이름과 금액은 합성 값이다.

| 역할 | 하는 일 |
| --- | --- |
| operator | 시트를 올리고, 균등 분배 초안을 만든다. 승인된 정산을 원장에 반영할 수 있다. |
| approver | 매핑과 정산 초안을 승인한다. 작성자와 같은 사람이면 거절된다. 반영된 정산에 정정 항목을 더할 수 있다. 원장 반영도 할 수 있다. |
| member | 자기 길드의 반영된 정산, 열린 이슈, 가져온 시트 상태를 본다. 초안 목록은 받지 않는다. 시트 적재와 승인은 거절된다. |
| 다른 길드 구성원, outsider | 그 길드 조회가 거절된다. |

로컬 화면은 로그인 없이 주소의 `actor`로 합성 사용자를 고른다. 승인 버튼은 그 길드의 합성 승인자 식별자를 폼에 넣는다. Discord 세션이 아니다.

## 시트 유입

operator가 게임 키와 맞는 길드에 합성 셀을 올린다. 어댑터는 제안과 적재용 묶음, 이슈를 만든다. `check/check_mapping_proposal.py`가 제안을 검사한다.

- 검사가 거부하면 배치 상태는 `rejected`이고 이벤트는 생기지 않는다. 인식하지 못한 시트도 같다.
- 검사가 통과하면 상태는 `review_required`이다. 금액 원장은 생기지 않는다.
- 다른 사람의 승인 뒤에 이벤트, 참여, 거래 문구, 정책 기록이 들어간다. 이름이 한 명으로 좁혀지지 않으면 참여를 만들지 않고 `ambiguous_name` 또는 `unresolved_character`를 남긴다.
- 같은 길드, 같은 파일 해시, 같은 시트는 다시 올리지 않고 기존 배치를 돌려준다.

게임이 다루는 합성 시트:

| 게임 | 시트 | 코드가 남기는 것 |
| --- | --- | --- |
| zeus | `distribution_rows` | `A7`의 60/40 문구와 `E4`/`H4`의 0.5/0.5를 `policy_parameter_mismatch`로 보여 준다. 채택 값은 입력 칸이다. 새 정산 정책으로 쓰지 않는다. |
| lordsnine | `participation_matrix` | `TRUE`만 `present`이다. `FALSE`는 `unmarked`로 남는다. |
| lordsnine | `point_rows` | 정수 줄의 합과 `C2`가 다르면 `source_total_mismatch`이다. 어느 쪽도 덮어쓰지 않는다. |
| hit2 | `trade_rows` | 수식 칸은 글자로 저장한다. `formula_not_applied`. 곱셈 결과를 계산하지 않는다. |

## 균등 분배

새 이벤트의 금액은 `equal_split`만 쓴다. 예산은 0 이상의 정수이고, 참여자는 그 길드 캐릭터이며 중복이 없다.

인원으로 나눈 몫은 정수 나눗셈이다. 남은 최소 단위는 캐릭터 지급이 아니다. `ledger_entries.kind = remainder`인 길드 잔여다. 예산 100을 세 명에게 나누면 한 사람 33, 잔여 1이고, 반영 뒤 원장 행은 4개다.

순서:

1. operator가 초안을 만든다. 상태는 `draft`.
2. 다른 approver가 승인한다. 승인 전에는 원장 반영이 `settlement_not_approved`이다. 작성자 본인의 승인은 `approver_must_differ`이다.
3. operator 또는 approver가 멱등 키와 함께 반영한다. 같은 정산의 두 번째 반영은 기존 행 수를 돌려주고 행을 더하지 않는다.
4. approver가 정정 이유를 남기면 원래 `credit` 금액은 유지되고, 반대 부호의 `adjustment` 행이 추가된다.

member는 반영 전에 그 정산을 조회 결과에서 보지 않는다. 반영 뒤에 이벤트 이름, `equal_split`, 예산, 잔여, 사람별 금액, 원본 셀을 본다.

## 진입점

```sh
python3 -m unittest check.test_check_mapping_proposal service.test_pipeline
python3 -m service.cli
./bin/guildops serve
```

`serve`는 `127.0.0.1:8765`이다. `GET /health`는 `ok`이다. `GET /`는 한 달 시나리오의 게임 셋과 주차별 상태다. `GET /g/{guild_id}?actor=`가 그 길드 조회다. 운영자 화면의 폼이 보스 시간, 참여, 등급 상태, 균등 분배 초안을 호출하고, 승인자 화면이 정산 승인을, 운영자 화면이 원장 반영을 호출한다.

`./bin/grok-feature`는 기능 팩 하나를 Grok CLI medium으로 연다. 로컬 파이프라인은 그 명령을 호출하지 않는다. 제안이 금액을 승인하지 않는다는 경계는 계약 검사가 지킨다.

`python3 -m service.workbook_index`는 로컬 워크북의 시트 수와 해시만 `var/`에 적는다. 워크북 파일은 저장소에 없다.

`schema/draft/scenario_month.sql`은 `service.test_scenario_month`와 `./bin/guildops serve`가 읽는다. `ax-guildops`에는 이 코드가 SQL을 적용하지 않는다.

## 한 달 시나리오 화면

`GET /`는 게임 셋 세 개, 각 길드의 운영자·승인자·구성원, 1주부터 4주 상태를 보여 준다. 로그인 없이 주소의 `actor`로 합성 사용자를 고른다.

| 주 | 화면이 보여 주는 상태 |
| --- | --- |
| 1주 | 제우스 침공. 반영된 예산 100, 잔여 1. |
| 2주 | 로드나인. 미체크와 미정산. 예산 문장은 없다. |
| 3주 | 히트2. 수식 미적용 unresolved. 수식 글은 보이고 곱셈 결과는 계산하지 않는다. |
| 4주 | 세금과 공성 풀, 기초잔액은 unresolved이고 금액이 없다. |

`GET /g/{guild_id}?actor=`는 그 길드만 그린다. 들어온 시트와 이후 일정을 구분한다. 구성원 HTML에는 `form`이 없고, 반영 전 초안 식별자는 보이지 않는다. 다른 길드 세션과 길드 밖 세션은 금액 없이 거절된다.

운영자만 보스 시간, 참여, 아이템 등급 상태, 균등 분배 초안을 넣는다. 참여 상태는 `present`와 `unmarked`만 받는다. `absent`는 `participation_status_invalid`이고 행을 만들지 않는다. 미체크는 불참이 아니다.

승인 버튼은 승인자 화면에만 있다. 초안을 만든 운영자가 `POST /runs/{run_id}/approve`를 하면 `approver_must_differ`이고 상태는 `draft`로 남는다. 다른 승인자가 승인한 뒤 운영자가 반영하면 구성원 화면에 예산, 잔여, 사람별 금액이 보인다.

세금과 공성 풀을 캐릭터 지급으로 적으면 `pool_not_character_payout`이다. 그 줄의 캐릭터와 금액은 비어 있고 상태는 unresolved다.

로컬 워크북에서 등급, 세율, 수식, 기초잔액은 칸 제목이 정확히 같을 때만 시트 이름과 칸을 돌려준다. 칸의 값은 반환하지 않는다. 제목이 없거나 더 긴 문장이면 unresolved다. 이 조회는 금액을 만들지 않는다.
