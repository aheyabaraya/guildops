# v3-B3 · 시트 계산 결과 연결 (길드원 투명성)

갈래 B(`goals/streams/B-platform-final.md` 3번). B1·B2 위에 쌓는다. 마스터 플랜 `goals/v2-sheet-fidelity.md` §5.3: 레이아웃·디자인은 고정이고 길드별 차이는 데이터(라벨, 기준표, 탭 목록, 계산 정의)뿐이다.

## 목표
확정된 분류(`service_binding`, D81·D82)와 검증된 계산 결과(`calc_results`, D80)를 **지금 화면의 고정 자리**에 데이터로 그린다.
- 살림(`keep`) 항목은 그 `slot`의 화면에, 조합(`combine`) 항목은 그 `feature`의 기능 화면에 들어간다.
- 길드원은 **결과**(`part=result`, 살림 항목)와 그 **근거**(원본 탭 이름·칸 주소·검사 상태)를 본다. 입력·중간 계산(`part=input|calc`)은 총무·승인자만 근거로 본다.
- 개인 은행 결과는 구성원에게 **자기 줄만**: 그 줄의 이름 칸이 구성원 캐릭터 이름과 **글자 그대로 같을 때만** 보인다(신원 병합 아님, 비슷한 이름 추정 금지). 총무·승인자는 전부.
- 버림(`discard`)·미정은 그리지 않는다. 적용 불가 탭(검사 상태가 `match`·`spill_of`·`display_only` 밖인 칸이 하나라도 있는 탭)은 `원본 보기`에만 남긴다.
- 누적 기록: 기간에 `전체`(`all`)를 더해 1일/7일/1달/전체를 고른다.

## 읽지 않는다 (구현자)
`var/`, `*.xlsx`, 스크린샷, `.env`, 토큰, `~/Downloads`. 실제 이름·금액 금지. 테스트·픽스처는 합성 바인딩·합성 칸만. 실제 데이터 확인은 감독자가 개수만 본다.

## 화면 자리 표 (한 곳)
`product/face/lib/binding/screen-map.json`(신규)이 Python과 JS가 함께 읽는 유일한 표다.
- `slots`: `home`→`home`, `guild.roster`→`guild/roster`, `guild.participation`→`guild/raids`, `guild.contribution`→`guild/contribution`, `guild.source`→`guild/source`, `bank.settlements`→`bank/split`, `bank.guild_balance`→`bank/ledger`, `bank.personal`→`bank/personal`, `bank.withdrawals`→`bank/personal`(총무·승인자만), `bank.check`→`bank/checks`, `bank.storage`→`bank/warehouse`, `memo`→`memo`, `staff.raid`→`raid`(총무만), `staff.bids`→`bid`, `staff.tasks`→`tasks`(총무만).
- `features`: `distribution`·`siege_distribution`·`tax`·`grade_table`→`bank/split`, `points`→`guild/contribution`, `bank_ledger`→`bank/ledger`, `personal_bank`→`bank/personal`, `attendance`→`guild/raids`, `combat_power`·`roster`→`guild/roster`, `item_price`·`auction`→`bid`.
- `staff_only_slots`, `member_parts`(`result`, 그리고 기준표 `reference`는 `grade_table`·`tax`·`siege_distribution`·`points`일 때만).
- 목록 밖 slot·feature는 그리지 않고 `unplaced` 개수로 센다(조용히 새 화면을 만들지 않는다).

## 작업 A — 저장 (SQL·로컬 SQLite·적재 진입점)
1. `product/db/v07/026_service_binding.sql`(새 파일만, 원격 적용 안 함):
   - `service_bindings`: `id uuid pk`, `guild_id uuid`, `definition_id uuid`(복합 FK → `calc_definitions(guild_id,id)`), `binding_hash text`, `binding_json text`, `confirmed_by text not null`, `confirmed_at timestamptz not null`, `unique(guild_id, binding_hash)`, `unique(guild_id,id)`.
   - `service_binding_items`: `id bigint identity`, `guild_id`, `binding_id`(복합 FK), `item_id text`, `tab text`, `r1 int, c1 int, r2 int, c2 int`(칸 주소를 쓰는 쪽이 풀어 넣는다, 1부터), `decision text check in ('keep','combine')`(버림·미정은 넣지 않는다), `slot text null`, `feature text null`, `part text null`, `screen text not null`, `member_visible boolean not null`. `unique(binding_id,item_id,r1,c1)`.
   - 둘 다 RLS. 원본 칸 표(`calc_inputs`/`calc_results`) 규칙(022: 총무·승인자만 직접 읽기)은 그대로 둔다.
   - 읽기 함수 `binding_screen_read(p_guild text, p_actor uuid, p_screen text) returns jsonb`(`security definer`, `app.user_id`=`p_actor` 확인, 멤버십 역할로 거른다): 그 길드의 가장 최근 확정 바인딩 중 `screen`이 맞는 항목과, 항목 범위 안의 칸(`calc_inputs` ∪ `calc_results`, 결과가 있으면 결과 우선)을 `{binding:{hash,confirmed_by,confirmed_at}, items:[...], cells:[{item_id,row,col,kind,num,txt,status}], source_only_tabs:[...]}`로 돌려준다. 구성원에게는 `member_visible`인 항목만. 항목당 칸 최대 200행×30열, 넘으면 `truncated:true`. 다른 길드·세션 없음은 거절.
   - `face_read`를 다시 만든다(023의 본문 복사): 기간 `all`을 받는다(`v_from = '-infinity'`, 범위 표시는 `range.start = 가장 이른 기록일 또는 v_end`). 나머지 그대로.
   - `check/check_v07_schema.py` 단언·적용 목록 추가(적용 안 함).
2. 로컬 SQLite: `product/service/binding_store.py`(신규) — `python3 -m product.service.binding_store load --guild <packet-guild> [--calc-db var/calc.sqlite] [--packets var/packets]`가 그 길드의 확정 바인딩(`confirmed-<CURRENT>.json`, 없으면 가장 최근 `confirmed-*.json`)을 읽어 같은 calc DB에 `service_bindings`·`service_binding_items`(SQLite판, 같은 열)를 쓴다. 칸 주소 풀기(`A1`, `A1:F40`, `A1,C3`, 열 전체 `A:C`는 그 탭 결과·입력의 실제 최대 행까지)는 이 파일의 함수 하나. 출력은 개수만(`items: N, unplaced: M`), 이름·값을 출력하지 않는다. 같은 입력이면 같은 결과(멱등, 해시로 덮어쓰기 안 함).
   - `python3 -m product.service.binding_view <face-guild> <screen> [--role member|operator|approver] [--character-name-hash <sha256>]`가 그 화면의 `{binding, items, cells, source_only_tabs}`를 SQL 함수와 **같은 모양**으로 한 줄 JSON 출력(LIVE 화면 전용). 얼굴 길드 → 패킷 길드: `g-zeus`→`g-zeus`, `g-lords`→`g-lordsnine`, `g-hit`→`g-hit2`.
   - 테스트 `product/service/test_binding_store.py`: 합성 바인딩·합성 calc DB(테스트 안에서 임시로 만든다)로 범위 풀기, 버림·미정 제외, 목록 밖 slot은 `unplaced`, 구성원에게 staff-only 항목 없음, 적용 불가 탭은 `source_only_tabs`, 멱등.

## 작업 B — 화면 데이터 (세 출처, 한 조립기)
- `product/face/lib/binding/blocks.js`(신규, 순수): `buildBlocks({binding, items, cells, source_only_tabs}, {role, characterName})` → `[{id, title, tab, cells, kind:'keep'|'combine', feature, part, header:[...], rows:[[...]], truncated, evidence:{tab, cells, status:'검사 통과', confirmed_by, confirmed_at}}]`. 머리글 = 범위 첫 줄이 모두 글이면 그 줄, 아니면 열 문자. 개인 은행(`personal_bank`, `bank.personal`)은 구성원이면 첫 열(또는 머리글이 `이름`/`캐릭터`/`닉네임`인 열) 값이 `characterName`과 글자 그대로 같은 줄만 남긴다. 숫자는 `figureMinor`가 아닌 시트 값 그대로 보이되 `tabular-nums`. 오류 칸은 `#오류` 글자.
- 출처:
  - 픽스처: `product/face/lib/data/binding-fixture.js` — g-zeus용 합성 바인딩(살림 3개: `guild.participation`, `bank.guild_balance`, `memo`; 조합 3개: `distribution/result`, `points/result`, `personal_bank/result`; 버림 1개; staff-only `distribution/input` 1개)과 합성 칸. g-lords용으로 머리글 위치·열 수가 다른 두 번째 합성 바인딩(같은 컴포넌트로 그려지는지 보기 위함).
  - 포스트그레스: `product/face/lib/data/binding-postgres.js` — `binding_screen_read` 호출.
  - LIVE(로컬, `GUILDOPS_FACE_LIVE=1`, Vercel 아님): `product/face/lib/binding/live.js` — `product.service.binding_view`를 `frame.js`와 같은 방식(spawnSync)으로 부른다.
- `product/face/app/g/[guild]/page.js`: 화면이 `guild/*`, `bank/*`, `home`, `memo`, `bid`, `raid`, `tasks` 중 하나이면 그 화면의 블록을 한 번 읽어 `extras.boundBlocks`로 넘긴다(face_read 한 번 + 바인딩 한 번).

## 작업 C — 화면 (고정 레이아웃, 같은 컴포넌트)
- `product/face/components/ui/BoundSheet.js`(신규): 블록 하나 = `Section`(제목 = 원본 탭 이름 + 칸 주소, 배지 `시트 결과`) + 기존 `DataTable`(가로 스크롤 래퍼, 375px에서 표만 가로 스크롤) + `EvidencePanel`(근거: 탭·칸·`검사 통과`·확정자·확정 시각). `data-slot`/`data-feature` 속성, `id="bound-<item_id>"`. 새 색·토큰 없음.
- 각 영역 view(`home`, `guild`, `bank`, `memo`, `bid`, `staff`, `tasks`)는 기존 내용 **아래**에 `<div id="bound-sheets">`로 블록을 그린다. 블록이 없으면 아무것도 그리지 않는다(빈 상태 문구 없음). 기존 ID·순서 그대로.
- `원본 보기` 탭: `source_only_tabs`의 탭 이름 옆에 `원본 보기만` 라벨.
- 기간: `product/face/lib/query.js` `PERIODS`에 `all: { key:"all", label:"전체", ... }`, `PeriodNav`에 `전체`. 픽스처 face_read가 `all`이면 범위 필터 없이 계산. 계약 `face_read.schema.json`의 `period` enum에 `all`.

## 작업 D — 시트 잔액을 시작 잔액으로 (B2 배치에 연결)
- 총무 `개인 은행` 탭에 `시트 잔액 옮기기` 폼(`id="opening-from-sheet"`): `personal_bank/result` 블록에서 후보를 만든다. 이름 칸이 명단 캐릭터 이름과 **글자 그대로 같은** 줄만 후보(`character_id`, 금액 = 그 줄의 잔액 칸 숫자, 정수가 아니면 후보 아님). 안 맞는 줄은 `맞는 캐릭터 없음 N줄`로 개수만 보이고 후보에 넣지 않는다(병합·추정 금지). 금액 열은 머리글이 `잔액`/`보유`/`balance`인 열 하나일 때만, 아니면 폼 대신 `잔액 열을 정할 수 없어요`.
- 제출하면 B2의 `proposeOpeningBalances(source='sheet')`로 초안 배치. 승인은 B2의 승인자 화면(작성자≠승인자).
- 테스트 `test_opening_from_sheet_exact_names_only`(합성: 정확 일치 2줄, 불일치 1줄 → 배치 줄 2개, 불일치는 개수만), `test_opening_from_sheet_needs_other_approver`.

## 완료 조건 (나쁜 경우를 실패시키는 테스트)
새 파일 `product/service/test_face_binding.py`(`NextFaceTest` 상속):
- `test_binding_renders_with_fixed_layout` — g-zeus와 g-lords(머리글 위치·열 수가 다른 합성 바인딩)의 같은 화면이 **같은 영역 ID·같은 컴포넌트 구조**(`bound-sheets` 안의 `data-slot` 섹션, `DataTable` 표, 근거 패널)로 그려지고, 기존 영역 ID(`bank-area`, `bank-totals`, `guild-area` 등)와 탭 목록이 바인딩 없는 화면과 같다.
- `test_keep_goes_to_slot_combine_goes_to_feature_screen` — 살림 `guild.participation`은 `area=guild&tab=raids`에만, 조합 `points/result`는 `tab=contribution`에만 나온다.
- `test_member_sees_results_not_inputs` — 구성원 화면에 staff-only `distribution/input` 블록과 버림 블록이 없다. 총무 화면에는 input 블록이 있다.
- `test_member_personal_bank_only_exact_own_row` — 구성원 개인 은행 블록에 자기 캐릭터 이름 줄만 있다. 이름이 한 글자 다른 합성 줄(예: 끝에 공백·숫자)은 보이지 않는다.
- `test_source_only_tab_not_rendered_as_result` — 적용 불가 합성 탭의 칸은 결과 블록에 없고 `원본 보기만` 라벨로만 보인다.
- `test_unplaced_slot_is_not_drawn` — 목록 밖 slot 합성 항목은 어느 화면에도 없다.
- `test_period_all_shows_cumulative` — `period=all`의 기간 확정 분배가 `30d`보다 크거나 같고, 기간 버튼에 `전체`가 있다.
JS: `product/face/lib/binding/blocks.test.mjs`(머리글 판정, 개인 은행 정확 일치, 잘림, 오류 칸), `screen-map.json`을 읽는 테스트(모든 `SLOTS`·`FEATURES` 값이 표에 있음 — Python `product/service/triage.py`의 `SLOTS`/`FEATURES`와 같은 목록인지 `product/service/test_binding_store.py`가 확인).
SQL: `python3 check/check_v07_schema.py` 통과.
기존 전부 + `python3 -m unittest product.service.test_binding_store product.service.test_face_content_kind product.service.test_face_bank`, `cd face && npm test && npm run build`, 문서·매핑 검사. 기존 단언 약화 금지.

## 금지 범위
- 금액 계산·승인·원장 규칙, 계산 엔진(`product/service/formula/`), 분류·검토(`product/service/triage*.py`, `product/service/packet.py`)와 그래프(`ax-agent/`) — 갈래 A.
- 비슷한 이름으로 신원을 맞추는 모든 경로.
- 기존 SQL 파일 수정, 원격 SQL 적용, `VERSION`·계약 JSON, 문서, commit/push/배포, 디자인 토큰·레이아웃·기존 ID 변경.

## 완료 보고
변경 파일, 실행 명령과 결과, 바꾼 기존 단언, 025 원격 미적용, 새 gap.
