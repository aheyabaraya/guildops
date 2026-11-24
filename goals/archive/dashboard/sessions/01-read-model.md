# 세션 01 — 대시보드 조회

이 세션은 조회와 테스트만 만든다. HTML, CSS, 엑셀 적재, 배포는 만들지 않는다.

## 읽을 것

1. `goals/dashboard/PLAN.md`의 3, 5, 6, 7, 9절.
2. `service/pipeline.py`의 `read_guild`, `operating_index`. `operating_index`의 주차별 깃발을 화면 모델로 재사용하지 않는다.
3. `schema/draft/scenario_month.sql`.

기준 브랜치는 `service/local-month-screen` `c78aa08` 또는 그 위에서 커맨더가 만든 `docs/dashboard-commander`다. 새 브랜치 이름은 `service/dashboard-01`이다. `ax-agent/`는 수정하지 않는다.

## 만들 것

`service/pipeline.py`에 함수 `dashboard_view(conn, actor_id, guild_id)`를 둔다. 반환은 `PLAN.md` 7.2, 7.3, 7.4가 표로 그릴 수 있는 구조다.

멤버십이 없으면 `{"allowed": False, "guild_id": guild_id}`만 반환한다. 이슈와 금액을 넣지 않는다.

있으면 다음 키를 둔다.

- `allowed`, `guild_id`, `game_key`, `guild_name`, `role`, `period` (`2026-11-02–2026-11-27`)
- `mine`: `character_links.user_id`가 이 actor이고 `status`가 `kept`인 캐릭터의 반영된 정산 줄만. `unresolved`와 빈 `user_id`는 연결이 아니다. 각 원소는 `occurred_on`, `event_id`, `event_name`, `status_label`(`참석` 또는 `미체크` 또는 `—`), `amount_minor`, `evidence`(`sheet`, `cell`만, 없으면 빈 목록). `raw_value`는 넣지 않는다. 시나리오에 합성 연결 하나를 추가한다. `u-zeus-mem`과 `c-zeus-a`만 `kept`다. 기존 `link-zeus-a`의 빈 사용자와 `unresolved`는 유지한다. 다른 캐릭터를 이 사용자에게 붙이지 않는다.
- `guild_remainder`: 그 길드에 반영된 잔여가 있으면 `{event_id, amount_minor}` 목록. 개인 금액과 섞지 않는다.
- `month`: 그 길드의 이벤트마다 한 행. `event_id`, `occurred_on`, `name`, `event_kind`, `origin`(`import` 또는 `operator_entry`), `present_count`, `unmarked_count`, `budget_minor`, `remainder_minor`, `state`. `state`는 `posted`, `draft`, `approved`, `open` 중 하나다. 반영이 없으면 예산과 잔여는 None이다. role이 `member`면 `draft`와 `approved` 행을 목록에서 뺀다.
- `review`: 금액이 없는 항목. `kind`, `reason_code`, `event_id` 또는 빈 값, `sheet`, `cell`. 금액 키를 만들지 않는다. 히트2 수식은 `formula_text`를 둘 수 있다. `written_amount_text`는 넣지 않는다.

`reason_code`는 기존 데이터에서만 고른다. `policy_parameter_mismatch`, `tax_unresolved`, `siege_unresolved`, `points_unsettled`, `formula_unapplied`, `opening_unresolved`, `unmarked`. 새 사실이면 코드를 지어내지 말고 `unresolved`를 쓴다.

금액은 이 함수 안에서 다시 나누지 않는다. `settlement_lines`와 `ledger_entries`를 읽는다.

`service/test_local_service.py`에 이 함수를 시나리오를 로드한 연결로 호출하는 테스트를 추가한다.

- 제우스 구성원 `u-zeus-mem`의 `month`에 예산 100, 잔여 1인 게시 행이 있다. 그 값은 테스트가 나눗셈으로 만들지 않고 조회 결과에서 읽는다.
- 같은 조회의 `mine`에는 `c-zeus-a`의 33과 30만 있다. `c-zeus-b`의 금액은 없다. `month`의 `origin`은 `import` 또는 `operator_entry`다.
- 같은 조회의 `mine`에 다른 길드 금액이 없고, `month`에 `draft`가 없다.
- `u-lords-mem`으로 `g-zeus`를 보면 `allowed`가 거짓이고 예산 100이 없다.
- 세금, 공성, 수식, 기초잔액 검토 원소에 금액 필드가 없거나 None이다.
- 로드나인 구성원 조회에 제우스 예산 100이 없다.

기존 `python3 -m unittest service.test_pipeline service.test_scenario_month service.test_local_service`를 깨뜨리지 않는다. `service/web.py`는 이 세션에서 바꾸지 않는다. 코드를 바꾸면 `CHANGELOG.md`와 `wiki/status.md`, `wiki/decisions.md`, `wiki/versions.md`의 이 세션 절만 고친다. `VERSION`은 올리지 않는다.

## 검증

작업 트리에서:

```
python3 -m unittest -v service.test_pipeline service.test_scenario_month service.test_local_service
```

종료 코드 0만 통과다.

## 보고

- 브랜치, 커밋
- 추가한 함수 이름과 테스트 이름
- 위 unittest의 마지막 두 줄
- `git diff --name-only`에 `ax-agent/`와 `service/web.py`가 없는지
- 하지 않은 일: HTML, 엑셀, 배포

## 하지 않는 일

화면, 스타일, 새 웹 프레임워크, 스키마 변경, 원격 SQL, 워크북 커밋, 카톡에서 규칙을 추정하는 것, `VERSION` 변경, `sources/docs/SERVICE_GAPS.md`를 닫는 것.
