# v3-B2 · 은행 마무리: 정산 내역·길드 보유금·개인 은행·출금 요청·처리함 (F3, D76)

**2026-11-27 감독 세션이 직접 구현(min 지시, Grok 위임 없음).** 이 플랜과 다른 점: SQL 번호 `025`. 처리함은 탭 대신 한 화면의 세 묶음(출금 요청·아이템 전달·경매). 시트 잔액 → 시작 잔액 후보 만들기는 B3. 픽스처의 시작 잔액 초안은 합성 시드 하나. 실제 데이터 화면(`GUILDOPS_FACE_LIVE=1`)에서는 개인 은행·처리함·사후 확인이 합성 이름 대신 "아직 없어요"를 보인다(실제 원장 연결은 B3).

갈래 B(`goals/streams/B-platform-final.md` 2번). B1(`v3-b1-content-kind-siege.md`, `023_content_kind.sql`, `content_kind`) 위에 쌓는다. 보류 플랜 `goals/archive/plans/ui-17-operator-tasks.md`를 흡수한다(그 플랜의 '공성은 금액 없음'·'지급 체크' 설계는 버린다 — D72·D84가 이긴다).

## 정해진 것
- D76: 개인 은행 출금은 총무가 **게임 안에서 준 뒤** `처리함`을 누르고, 그때 개인 은행 차감 **원장 거래**가 생긴다. **다른 승인자**가 사후 확인하며, 확인 전 거래는 `미확인`으로 보인다. 작성자≠승인자(D16).
- 은행 = 정산 내역(주차, 보탐/공성 구분) + 길드 보유금 + 개인 은행(구성원별 잔액·내역).
- 구성원은 **자기 것만** 본다(다른 구성원 이름·잔액을 은행 화면에 나열하지 않는다). 총무·승인자는 구성원별 잔액 표를 본다.
- 주 경계는 게임별 `weekly_reset`. 값이 없으면 월요일 00:00 Asia/Seoul로 계산하고 `패치 시각 미확인`을 작은 글씨로 보인다. 세 게임 모두 지금 값이 없다.
- 금액은 결정론적 코드만 다룬다. 이 플랜은 새 분배 금액을 계산하지 않는다. 잔액 = 원장 합.

## 읽지 않는다
`var/`, `*.xlsx`, 스크린샷, `.env`, 토큰, `~/Downloads`. 실제 이름·금액 금지. 합성 값만.

## 작업 A — SQL `product/db/v07/025_personal_bank.sql` (새 파일만, 원격 적용 안 함)
1. 원장 확장(기존 표를 새 파일에서 `alter`):
   - `ledger_entries.run_id` not null 해제. 열 추가 `withdrawal_id bigint null`, `opening_batch_id bigint null`, `created_by uuid null references users(id)`.
   - `kind` check를 다시 정의(`drop constraint if exists ledger_entries_kind_check` 후 추가): `credit`,`remainder`,`adjustment`,`withdrawal`,`opening`.
   - 출처 check: `credit`/`remainder`는 `run_id` not null, `withdrawal`은 `withdrawal_id` not null·`amount_minor < 0`·`character_id` not null, `opening`은 `opening_batch_id` not null·`character_id` not null.
   - `rm_ledger_char_bank`를 다시 만들어 `withdrawal`, `opening`을 개인 잔액에 더한다(출금은 음수라 차감). 기존 `credit`,`adjustment`,`payment` 동작 그대로.
2. 표 `withdrawal_requests`: `id bigint identity pk`, `guild_id uuid not null`, `character_id uuid not null`(잔액 주인), `receive_character_id uuid not null`(받을 캐릭터: 주인 본인 또는 `character_links`로 묶인 캐릭터), `amount_minor bigint not null check (> 0)`, `status text check in ('requested','processed','rejected','cancelled')`, `reject_reason text null`(거절이면 not null, 200자 이하), `requested_by uuid not null`, `requested_at timestamptz default now()`, `processed_by`, `processed_at`, `confirmed_by`, `confirmed_at`, `ledger_entry_id bigint null`. 복합 FK `(guild_id, character_id)`, `(guild_id, receive_character_id)` → characters. check: `confirmed_by is distinct from processed_by`. RLS 켬, 앱 역할 직접 쓰기 없음(함수로만).
3. 표 `item_deliveries`: `id bigint identity pk`, `guild_id`, `auction_id uuid not null`(복합 FK), `character_id uuid not null`(낙찰자), `delivered_by`, `delivered_at`, `confirmed_by`, `confirmed_at`, `undone_at`, `undone_by`. 활성 줄 하나만(부분 unique `where undone_at is null`). check 확인자≠전달자. RLS.
4. 표 `opening_balance_batches`(`id`, `guild_id`, `status check in ('draft','posted','rejected')`, `source text check in ('sheet','manual')`, `created_by`, `created_at`, `approved_by`, `approved_at`, check 승인자≠작성자) + `opening_balance_lines`(`batch_id`, `guild_id`, `character_id`, `amount_minor bigint not null`, unique(batch_id, character_id)). 후보를 시트 결과에서 뽑는 경로는 B3가 붙인다. 이 플랜은 표·함수·승인 화면만.
5. 함수(`security definer`, `set search_path = guildops_v07, pg_temp`, 첫 줄에서 `app.user_id` = `p_actor` 확인, 역할은 memberships에서. `019_hardening.sql`의 `place_bid` 규칙을 따른다. 모두 `audit_events`에 한 줄):
   - `personal_balance(p_guild uuid, p_character uuid) returns bigint` — 그 캐릭터의 `rm_ledger_char_bank` 합(원장 기준). 내부 전용(앱 역할 실행 권한 없음).
   - `request_withdrawal(p_guild, p_actor, p_character, p_receive_character, p_amount) returns bigint` — 호출자의 멤버십 캐릭터만 `p_character`로 허용(`not_own_character`). 받을 캐릭터는 본인 또는 링크된 캐릭터(`receive_not_linked`). `p_amount > 0`. 가용 = 잔액 − 같은 캐릭터의 `requested` 합. 넘으면 `insufficient_balance`.
   - `cancel_withdrawal(p_guild, p_actor, p_id)` — 본인이 낸 `requested`만.
   - `process_withdrawal(p_guild, p_actor, p_id) returns bigint` — 총무만(`not_operator`). `requested`만(`withdrawal_not_open`). 처리 시점 잔액 재확인(`insufficient_balance`). `ledger_entries`에 `kind='withdrawal'`, `amount_minor = -amount`, `withdrawal_id`, `created_by` 한 줄. 요청을 `processed`로, `ledger_entry_id` 기록. 반환은 원장 줄 id.
   - `reject_withdrawal(p_guild, p_actor, p_id, p_reason)` — 총무만, 이유 필수(`reason_required`), 원장 변화 없음.
   - `confirm_withdrawal(p_guild, p_actor, p_id)` — 승인자 역할만, `processed`만, `p_actor <> processed_by`(`approver_must_differ`).
   - `mark_item_delivered(p_guild, p_actor, p_auction)` — 총무만, 마감되고 취소되지 않은 1순위 낙찰 결과가 있는 경매만(`task_not_ready`). 같은 경매 두 번이면 기존 활성 줄 id 반환(멱등). `undo_item_delivered(p_guild, p_actor, p_delivery)` — 총무만, 확인 전만. `confirm_item_delivery(p_guild, p_actor, p_delivery)` — 승인자, 전달자와 다름.
   - `propose_opening_balances(p_guild, p_actor, p_source, p_lines jsonb) returns bigint`(총무), `approve_opening_balances(p_guild, p_actor, p_batch)`(승인자, 작성자와 다름 → 줄마다 `kind='opening'` 원장), `reject_opening_balances(...)`. 한 길드에 `posted` 배치가 이미 있으면 새 제안 거절(`opening_already_posted`).
   - 읽기 `bank_personal_read(p_guild, p_actor) returns jsonb`: 구성원은 `{me:{character_id,name,balance_minor,entries[최근 50, date/kind/label/amount_minor/confirmed]}, requests[본인 것], receivable[받을 수 있는 캐릭터 id/name]}`; 총무·승인자는 그 위에 `members[{character_id,name,balance_minor,open_request_minor}]`(최대 300). 다른 길드는 거절.
   - 읽기 `operator_inbox_read(p_guild, p_actor) returns jsonb`: 총무는 `withdrawals_open[]`, `deliveries_open[]`(마감 낙찰 중 전달 안 된 것), `auctions_to_close[]`(마감 시각 지난 열린 경매), `processed_unconfirmed` 개수. 승인자는 `to_confirm.withdrawals[]`, `to_confirm.deliveries[]`, `opening_batches[]`(draft). 구성원은 거절.
   - `revoke all ... from public`, `grant execute ... to guildops_app`(읽기·쓰기 함수만, `personal_balance` 제외).
6. `check/check_v07_schema.py`: 025 목록·단언(새 표 RLS, 복합 FK, kind check, `withdrawal` 음수 check, 함수마다 `app.user_id` 확인과 역할 확인, `approver_must_differ`, `insufficient_balance`, `audit_events` insert, guildops_v07 밖 문장 없음). 적용 목록(`product/service/v07_apply.py` 또는 `product/bin/guildops-v07-apply`)에 025 추가(적용하지 않는다).

## 작업 B — 주 경계
- `product/face/lib/games/calendar.js`(신규, 한 곳): `WEEKLY_RESET = { zeus: null, lordsnine: null, hit2: null }`, 각 값의 모양 `{ weekday: 1-7, time: "HH:MM", timezone: "Asia/Seoul", status: "unverified", source: null }`. 게임 프로필 JSON(`ax-agent/feature-context/features/screenshot-read/games/*.json`)은 전체가 모델 입력으로 가므로 **거기에 넣지 않는다**(이유를 파일 머리 주석에 한 줄).
- `product/face/lib/games/week.js`(신규, 순수 함수): `weekRange(now, weeklyReset)` → `{ start, end, label, unverified }`, `weekOf(dateIso, weeklyReset)`, `groupByWeek(rows, weeklyReset)`. Asia/Seoul은 고정 +09:00로 계산(DST 없음)해 서버·테스트 같은 결과. 쿼리 `week=YYYY-MM-DD`로 주 이동.

## 작업 C — 스토어 (픽스처·포스트그레스 둘 다)
- `product/face/lib/data/bank-fixture.js`·`bank-postgres.js`(신규), 각 store에 펼쳐 넣는다(`fixture.js`·`postgres.js`는 한 줄 spread만 추가). 메서드: `bankPersonal(guild, userId)`, `operatorInbox(guild, userId)`, `requestWithdrawal`, `cancelWithdrawal`, `processWithdrawal`, `rejectWithdrawal`, `confirmWithdrawal`, `markItemDelivered`, `undoItemDelivered`, `confirmItemDelivery`, `proposeOpeningBalances`, `approveOpeningBalances`, `rejectOpeningBalances`. 픽스처는 SQL과 같은 규칙·같은 오류 코드(위 이름 그대로). 픽스처 잔액도 원장(`state.ledger`) 합으로만 계산하고, 출금 원장 줄은 음수 `withdrawal`.
- 픽스처 합성 시드: g-zeus에 이미 반영된(posted) 합성 분배 하나(구성원 `c-alpha`에 잔액이 생기도록), 마감된 합성 경매 하나(낙찰자 있음), 마감 시각 지난 열린 경매 하나. 기존 테스트가 세는 개수(승인 대기 개수 등)를 바꾸지 않게 시드는 `posted` 상태로만 넣는다. 바뀌는 기존 단언이 있으면 보고.
- `postgres.js`의 오류 코드 목록에 새 코드 추가.

## 작업 D — 경로·화면 (레이아웃 고정, 기존 ID 유지)
- `product/face/lib/query.js`: `BANK_TABS_ALL`에 `["personal","개인 은행"]`을 `split` 다음에 추가, `split` 라벨을 `정산 내역`으로. `AREAS`에 `tasks: { label: "처리함", roles: ["operator"] }` 추가. `week` 쿼리를 `faceHref`·`linkState`에 추가. `page.js`의 `contractAreaTab`은 face_read 계약 탭만 보내므로 `personal`이면 face_read에는 `split`을 보내고 화면 쪽에서 개인 은행을 따로 읽는다(face_read 계약은 이 플랜에서 바꾸지 않는다).
- 은행관리:
  - 상단 지표 `bank-guild-balance` 라벨 `현재 잔액` → `길드 보유금`(ID 그대로).
  - `정산 내역` 탭: 줄을 주 단위로 묶는다(`groupByWeek`, 머리 `11월 4주 · 11/20–11/26`), 각 줄 B1의 `보탐`/`공성` 배지. 주 경계 미확인이면 표 위에 `패치 시각 미확인`(class `note`).
  - `개인 은행` 탭(`id="bank-personal"`): 구성원 — 내 잔액 `MetricCard`(`id="my-personal-balance"`), 내역 표(`id="my-personal-entries"`, 미확인 출금은 `StatusLabel` `미확인`), 출금 요청 폼(`id="withdraw-form"`, 금액 `name="amount_minor"`, 받을 캐릭터 `select name="receive_character"`, CSRF, 버튼 `출금 요청`), 내 요청 목록(`id="my-withdrawals"`, 상태 `요청됨`/`처리됨`/`거절됨`(이유)/`취소됨`, 요청됨이면 `취소` 버튼). 총무·승인자 — 그 위에 구성원별 잔액 표(`id="bank-members"`). 데모 길드·세션 없음은 폼 없음.
- 처리함(`area=tasks`, 총무만, `features/tasks/view.js` 신규): `PageHeader` 제목 `처리함`. 세 묶음 탭(JS 없이 열림): `출금 요청`(줄: 캐릭터·받을 캐릭터·금액·요청 시각, 버튼 `처리함`, `거절`(이유 입력 필수)), `아이템 전달`(마감 낙찰: 아이템·낙찰자, 버튼 `전달함`, 되돌리기 `되돌리기`), `경매`(마감 시각 지난 경매는 입찰 화면 바로가기). 처리 버튼 위에 한 줄 `게임 안에서 먼저 준 뒤 눌러요.` `모두 처리` 버튼은 만들지 않는다. 미확인 개수 `미확인 N건`.
- 승인자 `반영 대기`(approve area)에 섹션 `사후 확인`(`id="post-confirm"`): 처리된 출금·전달 목록과 `확인` 버튼, 시작 잔액 배치(`id="opening-batches"`, `승인`/`거절`). 총무 본인이 처리한 것은 같은 사람이 승인자 역할로 와도 버튼 대신 `처리한 사람은 확인할 수 없어요`.
- 경로(모두 `gateWrite`, CSRF, 같은 길드, 성공 시 `invalidateGuild` 후 `redirectFace`):
  - `app/g/[guild]/withdrawals/route.js` POST `action=request|cancel` (모든 역할, 본인 것), `action=process|reject` (총무), `action=confirm` (승인자).
  - `app/g/[guild]/deliveries/route.js` POST `action=done|undo` (총무), `confirm` (승인자).
  - `app/g/[guild]/opening/route.js` POST `action=approve|reject` (승인자). (제안 생성은 B3.)
  - 거절 응답은 기존 `deniedResponse`/400 모양. 오류 코드 → 한국어 notice(`product/face/lib/fixture.js` `noticeText`): `insufficient_balance` `잔액보다 많이 요청할 수 없어요.`, `approver_must_differ` `처리한 사람은 확인할 수 없어요.`, `reason_required` `거절 이유를 적어 주세요.` 등.
- 375px 한 열, 버튼 44px, 기존 토큰만.

## 완료 조건 (나쁜 경우를 실패시키는 테스트)
새 파일 `product/service/test_face_bank.py`(`NextFaceTest` 상속 관례):
- `test_withdrawal_request_over_balance_is_refused` — 구성원이 잔액+1을 요청하면 거절 notice, 요청 목록·원장 그대로.
- `test_withdrawal_open_requests_reserve_balance` — 잔액 전부를 한 번 요청한 뒤 1을 더 요청하면 거절.
- `test_withdrawal_process_creates_one_negative_ledger_entry` — 총무가 처리하면 구성원 잔액이 정확히 요청액만큼 줄고(처리 전·후 화면 값 비교, 테스트 안에서 분배를 다시 계산하지 않는다) 내역에 `미확인` 출금 한 줄. 같은 요청을 두 번 처리하면 두 번째는 거절, 잔액 그대로.
- `test_withdrawal_reject_needs_reason_and_keeps_ledger` — 이유 없는 거절 400, 이유 있으면 `거절됨`과 이유가 구성원에게 보이고 잔액 그대로.
- `test_withdrawal_confirm_by_different_approver_only` — 처리한 사람과 같은 사용자의 확인은 거절, 다른 승인자 확인 뒤 `미확인`이 사라진다. 구성원·총무의 confirm POST는 403.
- `test_member_cannot_process_or_see_others` — 구성원 process POST 403, 구성원 개인 은행 화면에 다른 구성원 이름·`bank-members` 없음.
- `test_other_guild_withdrawal_is_404` — g-lords 세션으로 g-zeus 요청 처리/요청 404.
- `test_cancel_only_own_requested` — 남의 요청 취소 거절, 처리된 요청 취소 거절.
- `test_item_delivery_only_for_closed_auction_and_idempotent` — 열린 경매 전달 거절, 마감 낙찰은 전달 뒤 처리함에서 사라지고 두 번 눌러도 활성 줄 하나, 되돌리기 뒤 다시 나타난다, 원장 변화 없음.
- `test_opening_balance_needs_different_approver` — (픽스처에 합성 draft 배치 하나 시드) 작성자 승인 거절, 다른 승인자 승인 뒤 해당 캐릭터 잔액이 배치 금액만큼 늘고 두 번째 배치 제안은 `opening_already_posted`.
- `test_tasks_area_operator_only` — 구성원·승인자 `area=tasks` → 내 현황, 처리 폼 없음.
- `test_settlements_grouped_by_week_with_kind_badge` — 정산 내역 탭에 주 머리와 `보탐`/`공성` 배지, `패치 시각 미확인`.
JS (`npm test`): `product/face/lib/games/week.test.mjs` — 경계 직전·직후(합성 목요일 05:00), 값 없음 대체(월요일 00:00 KST, `unverified:true`), 주 이동, 서로 다른 게임 값이면 같은 시각이 다른 주. 픽스처 출금 규칙 단위 테스트 `product/face/lib/data/bank-fixture.test.mjs`(잔액 초과, 예약, 같은 사람 확인 거절, 음수 원장).
SQL: `python3 check/check_v07_schema.py` 통과.
기존 전부: `python3 -m unittest product.service.test_next_face product.service.test_face_bids product.service.test_face_intake product.service.test_face_content_kind`, `cd face && npm test && npm run build`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`. 기존 단언을 약하게 만들지 않는다(`현재 잔액`·`분배` 라벨 단언을 새 라벨로 바꾸는 것만 허용, 보고).

## 금지 범위
- 분배 금액 함수(`splits.js`, `split_*` SQL), 승인·반영 규칙(`approve_settlement`, `post_settlement`), 입찰·경매 금액 규칙, 세션·권한 규칙, 모델 호출, 게임 프로필 JSON, `face_read` 계약·SQL.
- 기존 SQL 파일 수정, 원격 SQL 적용, `VERSION`·계약 JSON, 문서, commit/push/배포.
- 디자인 토큰·레이아웃 변경, 기존 ID 변경.

## 완료 보고
변경 파일, 실행 명령과 결과, 바꾼 기존 단언, 025 원격 미적용, `weekly_reset` 위치와 이유, 새 gap.
