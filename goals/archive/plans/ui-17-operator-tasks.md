# UI-17 · 총무 할 일 화면 (분배금 지급·아이템 전달·경매) + 주간 정산
**흡수(2026-11-27): 갈래 B2(`goals/archive/plans/v3-b2-personal-bank-withdrawal.md`)가 처리함·아이템 전달·주 경계를 넣었다. 이 플랜은 기록으로만 남는다.**

**보류(2026-11-26):** 사용자가 새 방향(시트 계산 그대로 재현·검사기 필수, 공성·포인트 기준 불변, 개인 은행 출금 요청)을 지시했다. 이 플랜의 '공성은 금액 없음'과 '지급 체크' 설계는 그 방향과 부딪히므로 실행하지 않고 다시 설계한다. `wiki/findings.md` 2026-11-26 "시트 그대로" 항 참고.
상태: 결정 반영 완료(2026-11-26) / 미실행. UI-15b, UI-16이 끝난 뒤 실행한다. 패치 요일·시각 값은 없어도 진행하며 `미확인`으로 표시한다.

- 근거: 사용자 지시(2026-11-26). 총무가 해야 할 일(분배금을 누구에게 얼마, 아이템을 누구에게)이 준비되어 있어야 하고, 하면 **체크하듯이** 일정을 추적하는 화면이 총무에게 있어야 한다. 정산은 **1주일 단위**로 잡고 **어떤 정산이 이루어졌는지** 보여야 한다. **공성 분배와 보스 분배는 서로 다르다.** 체크한 결과는 구성원 **내 현황**에도 `지급 완료`로 보인다.
- 이전: [UI-14 보탐 위저드](ui-14-raid-wizard.md), [UI-15b 입찰](ui-15b-bid-simplify-and-hours.md)
- 관련 제안(미채택): `wiki/findings.md` 2026-11-26 항. 보스 알림·패치 수집·공지는 이 플랜의 범위가 아니다.

## 정해진 것 (사용자, 2026-11-26)
- **공성과 보스는 별개의 영역이다.** 분배가 바로바로 자동으로 적용되면 총무가 있을 이유가 없다. 그래서 **공성 분배는 시스템이 금액을 계산하지 않는다.** 요구사항 R19(세금·공성 풀은 캐릭터 지급이 아니고 금액·캐릭터는 비어 있다)를 그대로 지킨다. 공성은 **종류 구분과 총무 체크 항목**만 한다(이 플랜의 "공성 처리" 참고). 공성 분배의 실제 규칙을 시스템에 넣는 일은 사용자가 규칙을 정해 채택한 뒤 별도 플랜이다. 보스 분배는 지금의 승인된 분배 흐름 그대로다.
- **주 경계는 게임사 패치 요일·시간이다.** 게임마다 다르므로 게임 프로필에 `weekly_reset`(요일, 시각, 시간대)을 두고 거기서 읽는다. 값은 게임 프로필 규칙(D65)대로 **출처가 있어야 하고 사용자 확인 전에는 `unverified`**다. 값이 없으면 월요일 00:00(한국 시간)으로 계산하되 화면에 `패치 시각 미확인`을 작은 글씨로 표시한다.

## 사용자에게 받아야 할 값 (없어도 진행은 되고 미확인으로 표시)
세 게임(제우스, 로드나인, 히트2)의 **패치 요일과 시각**. 모르면 비워 둔다. 저장소에 이미 있는 근거는 `wiki/findings.md`의 로드나인 길드 보스 월요일 04:00 초기화뿐이고, 이것도 패치 시각이 아니라 보스 초기화라서 **쓰지 않는다.**
- **지급 체크의 의미**: `지급함`은 게임 안에서 실제로 줬다는 총무의 표시다. 은행 잔액·원장은 바꾸지 않는다(원장 반영은 승인으로만).

## 목표
총무 전용 **`할 일`** 영역(`area=tasks`). 승인자·구성원에게는 메뉴도 화면도 없다.

1. **이번 주 정산** 한눈에: 이번 주 **보스** 분배마다 `누구에게 얼마`, 체크하면 줄이 완료로 바뀐다. **공성**은 아래 "공성 처리"대로 금액 없이 항목만 보인다. 상단에 진행 표시 `지급 12/20 · 전달 3/5`와 `완료 N건`.
2. **세 묶음**(위 탭, JS 없이도 열림): **분배금 지급**, **아이템 전달**, **경매**(열기·마감).
   - 분배금 지급: 승인되어 은행에 반영된(`posted`) 분배의 구성원별 줄 `이름 · 금액 · [지급함]`. 분배마다 `보스` 배지와 날짜·이름. 승인 전 초안은 금액이 확정이 아니므로 **할 일에 넣지 않는다**(목록 밑에 `승인 대기 N건`만 숫자로).
   - 아이템 전달: 마감된 경매의 낙찰 결과 `아이템 · 낙찰자 · [전달함]`. 낙찰자가 없는(유찰) 아이템은 `유찰`로 표시하고 체크 대상이 아니다.
   - 경매: 등급이 없어 아직 경매가 안 열린 아이템(`경매 열기`로 입찰 화면 이동), 마감 시각이 지났는데 아직 닫지 않은 경매(`마감하기`). 이 두 종류는 체크가 아니라 바로가기다.
3. **주 선택**: `이번 주`, `지난 주`, 그 이전 주. 지난 주에 남은 미완료는 **눈에 띄게** 위에 보인다(`밀린 일 N건`).
4. **되돌리기**: 체크는 되돌릴 수 있다(실수 방지). 되돌림도 기록에 남는다.
5. **구성원 표시(2단계)**: 구성원 `내 현황`의 은행 내역 줄과 아이템 줄에 `지급 완료`/`전달 완료` 라벨. 표시만 하고 금액을 바꾸지 않는다.

## 작업 A — SQL (새 파일, 추가만. 원격 적용 안 함)
- `product/db/v07/021_operator_tasks.sql`. 기존 파일 수정 금지.
- `events`에 `kind text not null default 'boss' check (kind in ('boss','siege'))`를 **추가**(`alter table … add column if not exists`). 기존 줄은 `boss`. 보탐 위저드 1단계에 `보스 | 공성` 토글을 더해 새 기록부터 값이 들어간다(UI 작업 C).
- **주 경계는 SQL에 두지 않는다.** 게임 프로필 `weekly_reset`에서 서버(JS)가 `[주 시작, 주 끝)` 시각을 계산해 함수 인자로 넘긴다. `guild_policies`는 바꾸지 않는다.
- 표 `guildops_v07.operator_task_marks`: `id bigint identity pk`, `guild_id`(길드 복합 키 규칙 D58), `task_kind text check in ('payout','item_delivery')`, `run_id uuid null`/`auction_id uuid null`(종류별로 정확히 하나만 not null, check), `character_id uuid not null`(받는 사람), `done_by uuid not null`, `done_at timestamptz not null default now()`, `undone_at timestamptz null`, `undone_by uuid null`. 같은 (guild, kind, run_or_auction, character)에 **활성 줄은 하나만**(부분 unique index: `where undone_at is null`). RLS 켬.
- 함수(`security definer`, `set search_path`, 역할 검사는 `010`·`019`의 규칙 복사):
  - `list_operator_tasks(p_guild, p_actor, p_week_start timestamptz, p_week_end timestamptz) returns jsonb` — 총무만. 그 주(`[시작, 끝)`)에 **반영된(`posted`)** 분배의 구성원별 줄과 그 주에 마감된 경매의 낙찰 줄을 돌려준다. 각 줄에 `done`(활성 표시 여부), 분배 `kind`, 이벤트 이름·날짜, 이름(`characters`), 금액은 **`settlement_lines`에 이미 있는 확정 값 그대로**(계산하지 않는다). 지난 주 미완료 개수도 함께.
  - `mark_task_done(p_guild, p_actor, p_kind, p_ref, p_character) returns bigint`, `unmark_task_done(p_mark, p_actor)` — 총무만, 같은 길드만, 반영 안 된 분배·열려 있는 경매에는 거절(`task_not_ready`). 각 호출은 `audit_events`에 한 줄(`action`, `target`, `detail`)을 남긴다.
  - 구성원 표시용: 기존 `face_read` 계약에는 손대지 않고(2단계), 별도 읽기 함수 `my_task_marks(p_guild, p_actor)`를 둔다 — 호출자 본인 캐릭터의 완료 표시만 반환.
- `check/check_v07_schema.py` 목록에 `021` 추가와 단언(권한 검사, 총무 외 거절, 되돌림 기록, 활성 줄 하나만), `product/bin/guildops-v07-apply` 목록에 추가. 원격 적용·검증자 적용 상태는 보고서에 적는다.

## 공성 처리 (R19를 지킨다)
- 보탐 위저드 1단계 토글 `보스 | 공성`(기본 `보스`). **`공성`을 고르면** 3단계(내판가·분배)는 나오지 않는다. 대신 참여 명단만 확정하고 `공성 기록 저장`으로 끝난다. 서버는 `events.kind='siege'` 이벤트와 참여 기록만 만들고 **정산 실행(`settlement_runs`)·분배 줄·금액을 만들지 않는다.** 분배 초안과 `#split-preview`도 나오지 않는다.
- `할 일`의 공성 묶음에는 공성 기록마다 항목 하나가 생긴다: `공성 분배 처리 · 날짜 · 참여 N명`과 체크(`처리함`). 금액·구성원별 줄은 없다. 총무가 시트나 게임 안에서 규칙대로 처리하고 체크한다. 체크는 원장을 바꾸지 않는다.
- 공성 분배 규칙을 시스템이 계산하는 일은 하지 않는다. 사용자가 규칙을 정해 채택하면 별도 플랜이다(gap으로 기록).

## 게임 프로필의 패치 시각
- `ax-agent/feature-context/features/screenshot-read/games/{zeus,lordsnine,hit2}.json`과 `PROFILE_FORMAT.md`에 선택 항목 `weekly_reset: { weekday: 1-7, time: "HH:MM", timezone: "Asia/Seoul", status: "unverified", source: null }`을 **추가**한다. 값은 모두 `null`로 둔다(사용자가 줄 때까지). 이 항목은 **모델 입력에 들어가지 않아야 한다**(`product/face/lib/screenshot/profile.js`와 `schema.json`을 읽고, 모델에 보내는 프로필 모양이 바뀌거나 검증이 실패하면 이 항목을 프로필에 두지 말고 `product/face/lib/games/calendar.js`의 한 곳으로 옮긴다. 이유를 보고서에 적는다).
- `product/face/lib/games/week.js`(신규, 순수 함수): `weekRange(now, weeklyReset)` → `{ start, end, label, unverified }`. `week=` 쿼리가 오면 그 주로 이동. 시간대 변환은 `Intl`이나 고정 오프셋 중 서버·테스트에서 같은 결과가 나오는 쪽을 쓴다. JS 테스트: 경계 직전·직후, 주 이동, 값 없음 대체.

## 작업 B — 서버·스토어
- `product/face/lib/data/tasks-fixture.js`·`tasks-postgres.js`(신규), `store.js` 선택. 픽스처는 합성 승인된 분배·마감된 경매를 가진다(실데이터 금지).
- `product/face/lib/query.js`의 `area` 허용 목록에 `tasks`를 **추가**(총무 전용). 기존 `role/area/tab/period` 계약은 다른 값을 바꾸지 않는다. 역할이 갖지 않은 영역은 내 현황으로 떨어지는 기존 규칙을 그대로 따른다. 쿼리에 `week=YYYY-MM-DD`를 **추가**한다(없으면 이번 주).
- `product/face/app/g/[guild]/tasks/route.js`(신규, `POST`): `action=done|undo`. `gateWrite(["operator"])`, CSRF, 같은 길드. 성공하면 `invalidateGuild` 후 `redirectFace(area=tasks, week)`. 실패는 기존 거절 응답과 같다.
- `product/face/lib/data/read.js`·`face_read` 계약 v2: `area=tasks`일 때만 한 번 더 읽는다(`faceRead` 한 번 규칙). 홈과 은행 응답에는 섞지 않는다.

## 작업 C — 화면
- `product/face/features/tasks/view.js`(신규): `PageHeader`(제목 `할 일`, 설명 없음), 주 선택, 진행 표시, 탭 3개. 줄은 `이름 · 금액 · [지급함]` 체크 버튼(터치 높이 이상, `aria-pressed`). 분배 묶음 제목 `공성`/`보스` 배지·날짜·이름·`n/m`. 묶음마다 처음 8줄, 나머지는 `<details>더 보기 (N)`. `모두 지급함`은 **만들지 않는다**(실수로 한 번에 체크하는 사고 방지).
- 사이드바·모바일 메뉴에 `할 일`(총무만), 내 현황 위쪽 총무 요약 배지 `밀린 일 N건`(0이면 숨김)은 **2단계 선택 사항**.
- 보탐 위저드 1단계에 `보스 | 공성` 토글(기본 보스)을 더하고, 제출 때 `kind`를 보낸다. 서버 `recordAttendance`가 `events.kind`를 쓰도록 스토어 인자를 **추가**한다(없으면 `boss`).
- 구성원 내 현황(2단계): 은행 내역·아이템 줄에 완료 라벨. 홈의 기존 ID(`my-bank`, `my-items`)와 텍스트 단언을 깨지 않는다.
- 문구는 쉽게 한 줄씩: `지급함`, `전달함`, `밀린 일`, `이번 주`, `지난 주`. 설명 문장을 두지 않는다.
- 375px 한 열, 1440px에서는 진행 표시와 묶음이 스크롤 없이 첫 화면에 들어온다(줄이 8개 이하일 때).

## 완료 조건 (DoD)
새 테스트는 나쁜 경우를 실패시켜야 한다.
- `test_ui_tasks_operator_only` — 구성원·승인자는 `area=tasks`가 내 현황으로 떨어지고 체크 폼이 없다. 체크 POST는 거절된다. 다른 길드 총무는 404.
- `test_ui_tasks_payout_only_from_posted_runs` — 승인 전 초안 금액은 할 일에 없다. 승인 후 줄이 나타나고 금액이 `settlement_lines`와 같다(테스트 안에서 금액을 다시 계산하지 않는다).
- `test_ui_tasks_item_delivery_from_closed_auction` — 마감된 경매의 낙찰 줄만 나온다. 열린 경매·유찰은 체크 대상이 아니다.
- `test_ui_tasks_mark_and_undo_leave_ledger_unchanged` — 체크·되돌림 뒤 은행 잔액·원장·승인 상태가 그대로이고 `audit_events`에 줄이 남는다.
- `test_ui_tasks_duplicate_mark_is_idempotent` — 같은 줄을 두 번 체크해도 활성 표시는 하나다.
- `test_ui_tasks_week_boundary_and_overdue` — 게임 프로필 `weekly_reset`(합성 값, 예: 목요일 05:00)의 앞뒤 분배가 서로 다른 주에 들어가고, 지난 주 미완료가 `밀린 일`로 센다. 프로필에 값이 없으면 월요일 00:00(KST)로 계산하고 화면에 `패치 시각 미확인`이 보인다.
- `test_ui_tasks_week_reset_comes_from_game_profile` — 같은 시각의 분배가 `weekly_reset`이 다른 두 게임에서 서로 다른 주에 들어간다(길드마다 자기 게임의 값만 쓴다).
- `test_ui_tasks_siege_has_no_system_amount` — 공성 기록은 금액·캐릭터별 지급 줄을 만들지 않는다(R19). 공성 항목은 체크 항목만 있고 금액이 화면에 없다. 공성에서 분배 초안이 생기면 실패한다.
- `test_ui_tasks_siege_and_boss_grouped_separately` — 공성과 보스가 서로 다른 묶음·배지로 나온다.
- `test_ui_tasks_member_sees_completion_label_only` — (2단계) 구성원은 자기 줄의 `지급 완료`만 보고 남의 줄·금액은 못 본다.
- SQL: `python3 check/check_v07_schema.py`가 `021`을 포함해 통과, 권한·부분 unique·감사 기록 단언 추가.
- JS: 주 경계 계산, 진행 개수, 묶음 분할 순수 함수 테스트.
- 기존 전부 통과(`product.service.test_next_face`, `product.service.test_face_bids`, `npm run test`, `npm run build`, 문서·매핑 검사). 기존 단언은 약하게 만들지 않는다.
- 브라우저 확인은 감독자가 한다.

## 금지 범위
- 금액 계산(`splits.js`)·승인 규칙·원장 반영·입찰 규칙, 세션·권한의 기존 규칙 변경, 모델 호출 계약, 게임 프로필, `VERSION`, 기존 SQL 수정.
- 원격 SQL 적용, 접속값·`.env`·토큰·실제 워크북·`var/` 열람, 실데이터.
- 보스 알림, 패치 수집, 공지(별도 제안). 서버가 외부 사이트에서 가져오는 코드. **공성 분배 금액·규칙을 시스템에 넣는 일.**
- 문서 갱신, commit, push, 배포.

## 완료 보고
변경 파일, 명령과 결과, 바꾼 기존 단언, 공성 처리 범위(금액 없음)와 gap, 게임 프로필 `weekly_reset`을 어디에 뒀는지, `021` 원격 미적용 상태, 새 gap.
