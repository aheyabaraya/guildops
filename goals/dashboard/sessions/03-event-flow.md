# 세션 03 — 일정과 승인

이 세션은 일정 화면과 기존 파이프라인 입력을 연결한다. 새 분배 공식을 만들지 않는다. 세션 02의 길드 홈이 있어야 한다.

## 읽을 것

1. `goals/dashboard/PLAN.md` 7.5, 7.6, 9절.
2. `add_boss_time`, `record_participation`, `set_item_grade_status`, `create_equal_split`, `approve_settlement`, `post_settlement`.

브랜치 이름은 `service/dashboard-03`이다. 세션 02 브랜치 위에서 시작한다. `ax-agent/`는 수정하지 않는다.

## 만들 것

`GET /g/{guild_id}/e/{event_id}?actor=`는 그 길드의 그 일정만 그린다. 다른 길드 actor는 홈과 같은 거부 문장이고 표가 없다.

`#event` 안에 요약, `table#participation-table`, `table#item-table`, `table#ledger-table`이 있다. 표시 글자는 `PLAN.md` 7.5다. 반영 전이면 원장 표에 “아직 반영되지 않았습니다.”

구성원 HTML에는 `form`이 없다. 초안 금액은 구성원에게 보이지 않는다.

운영자에게만:

- 길드 홈의 `#month` 아래에 새 일정 폼. 필드 `event_name`, `occurred_on`, `starts_at`, `event_kind`, `boss_name`. POST는 기존 `add_boss_time`.
- 일정 화면에 참여 폼. `present` 또는 `unmarked`만. `absent`는 “참여는 참석 또는 미체크만 기록합니다.”
- 등급 상태 폼. 검토 또는 유지. 등급 문자열과 금액은 바꾸지 않는다.
- 균등 분배 폼. 이 `event_id`, 참여 캐릭터, `budget_minor`, 재화. `create_equal_split`에 `event_id`를 넘긴다. 성공 문장 “초안을 만들었습니다.”와 잔여.

승인자에게만, 초안일 때 승인 버튼. 작성자와 같으면 버튼을 그리지 않는다. 서버는 여전히 `approver_must_differ`를 반환하고 화면 문장은 “초안을 만든 사람은 승인할 수 없습니다.”

운영자에게만, 승인된 일정에 반영 버튼. 성공하면 원장에 몫과 길드 잔여가 생긴다. 같은 반영을 다시 해도 행이 늘지 않는다.

세금·공성을 캐릭터에게 지급하는 버튼은 없다.

테스트는 출시 핸들러로 HTTP를 보낸다. 새 일정과 균등 분배는 `g-zeus`와 `u-zeus-op`만 쓴다. 로드나인과 히트2에는 `equal_split` 정책을 추가하지 않는다. 정정 버튼은 만들지 않는다.

- 운영자가 2026-11-18 일정을 추가한다.
- 참여 셋을 참석으로 기록하고, `absent`는 거절된다.
- 예산 10으로 초안을 만든다. 구성원 HTML에 그 초안과 `form`이 없다.
- 운영자의 승인은 위 한국어 문장이고 상태는 초안이다.
- 다른 승인자가 승인하고 운영자가 반영한다.
- 구성원 `#month-table`에 그 일정 행이 있고, 예산과 잔여는 핸들러가 읽은 데이터베이스 값과 같다.
- 다른 길드 actor의 일정 주소에는 그 금액이 없다.

기존 unittest 셋은 통과한다. `service.cli` 출력 조건은 유지한다. 코드를 바꾸면 GuildOps `CHANGELOG.md`와 위키 상태, 결정, 버전의 이 세션 절만 고친다. `VERSION`은 올리지 않는다.

## 검증

```
python3 -m unittest -v service.test_pipeline service.test_scenario_month service.test_local_service
```

브라우저에서 운영자 홈, 일정, 승인자 승인, 구성원 홈을 순서대로 연다. 표가 갱신되기 전에 완료라고 쓰지 않는다. 콘솔 오류가 있으면 실패다.

## 보고

- 브랜치, 커밋
- unittest 마지막 두 줄
- 자기 승인 실패 문장과, 반영 후 구성원 표에 남은 예산·잔여
- 브라우저에서 누른 순서
- diff 경로

## 하지 않는 일

가중치·포인트·히트2 수식으로 금액을 계산하는 것, 엑셀 적재, Discord, 배포, 스키마를 원격에 적용하는 것, 목록형 홈으로 되돌리는 것.
