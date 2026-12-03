# UI-19 · `test_next_face`를 지금 화면에 맞춘다 (안전 단언은 그대로)

상태: 완료(2026-12-03, Grok 3회, 0 실패). 기준 main `2dc84f4`(#125 병합 뒤). 갈래: 웨이브 2 W2-K.

## 목표

`python3 -m unittest product.service.test_next_face`가 main에서 73개 중 18개 실패한다. UI 정비(#117 AI 모달 D109, #120–#125 D110)가 옛 화면의 표식(`id="my-chips"`, `id="my-raids"`, `id="my-bank"`, 내 현황 탭 `home-group-*`, `id="chat-panel"`·`chat-form`·`chat-answer` HTML 응답, 시트 넣기 문구 「파일을 올리면 탭을 읽어요.」)을 지워서, 시험이 진짜 단언(구성원 개인정보 D96, 구성원에게 숨긴 폼, 데모 길드 읽기 전용, 대화가 승인·금액 변경을 거절) 앞에서 멈춘다. 각 시험을 **지금 화면의 표식**으로 고쳐 0 실패로 만들고, 이 스위트를 CI에 넣는다.

## 읽지 않는다

`var/`, `*.xlsx`·`*.xls`(실제 워크북), 스크린샷, `.env*`, 토큰, `var/secrets/`, `product/db/supabase/.temp`, `~/Downloads`. 시험 값은 이미 있는 합성 값(`synthetic-*`, fixture)만 쓴다.

## 실패 18개와 원인 (main `2dc84f4`에서 실행)

지금 내 현황 마크업(`product/face/features/home/view.js` `HomeArea`): `id="my-home"` 안에 `id="home-metric-bank"`(속성 `data-balance-minor`·`data-share-minor`, 안에 `id="home-balance"`·`id="home-balance-note"`), `id="home-ledger"`(안에 `id="my-ledger"`, 줄마다 `data-line`, 승인 전 줄은 금액 칸이 비고 「승인 전 금액은 보이지 않아요」), 열린 입찰이 있을 때만 `id="home-bids"`(「입찰해요」 링크 `area=bid`), `id="home-character"`(안에 `id="combat"`, `id="home-attend"`), `id="my-items"`. 탭·`home-group-*`·`my-chips`·`my-raids`·`my-bank`는 없다. AI 대화는 `id="assistant-launcher"`(`features/assistant/client/AssistantChat.js`)이고 `POST /g/<guild>/chat`은 HTML이 아니라 JSON `{scope, backend, answer}`를 돌려준다(`features/assistant/server.js`, 거절 문장은 `features/assistant/member-answer.js` `REFUSALS`). 시트 넣기는 D108로 구글 시트 링크가 먼저다(`components/IntakeScreen.js`, 머리 「구글 시트 링크를 넣으면 탭을 읽어요.」, 파일은 `id="intake-file-fold"` 접힘 안의 `id="intake-file"`).

| 시험 | 멈춘 줄 | 원인 |
|---|---|---|
| `test_member_home_has_status_and_no_forms` | `id="my-chips"` | 칩 → `my-home`·`home-metric-bank`. 「이 줄로 물어요」·`chat-form` 없음(D109 런처) |
| `test_member_any_area_period_hides_operator_forms` | `id="my-chips"` | 구성원이 막힌 영역은 내 현황으로 떨어짐 → `my-home`로 |
| `test_home_and_bank_do_not_share_lists` | `id="my-raids"` | 내 현황 목록은 `my-ledger` |
| `test_period_switch_keeps_posted_chip_and_filters_rows` | `_home_figures` | `<div class="v">` 없음 → `data-balance-minor`·`data-share-minor`로 읽기. `my-raids`의 보스 이름 줄은 `my-ledger` |
| `test_ui_no_draft_for_member` | `id="my-chips"` | 위와 같음 |
| `test_ui_import_preserves_source_and_denies_member` | `id="my-chips"` | 위와 같음 |
| `test_ui_shell_navigation_preserves_period_and_role` | `id="my-chips"` | 위와 같음 |
| `test_live_frame_maps_areas_and_keeps_checks_off_the_ledger` | `id="my-chips"` | 위와 같음(`my-raids`도) |
| `test_demo_guild_is_readable_without_session_and_refuses_writes` | `id="my-chips"` | 위와 같음 |
| `test_ui_home_missing_value_not_zero_and_no_draft` | `my-chips` 조각 비어 있음 | 옛 칩·탭·CSS 격자 기대. 새 카드로 |
| `test_ui_home_groups_bundle_metric_and_list` | `home-group-bank` 없음 | 탭 묶음이 사라짐(ui-13 격자) |
| `test_ui_home_tabs_present_and_all_groups_rendered` | `role="tablist"` 없음 | 위와 같음 |
| `test_ui_chat_context_and_focus` | `chat-panel` 없음 | D109 런처·모달, 응답 JSON |
| `test_chat_refuses_approval_and_answers_from_slots` | `chat-answer` 정규식 None | 응답이 JSON |
| `test_ui_memo_no_amount_and_staff_hidden` | 「금액은 없어요.」 | D109가 설명 문장을 지움(`features/memo/view.js`) |
| `test_ui_power_intake_copy_trimmed` | 「파일을 올리면 탭을 읽어요.」 | D108 링크 문구 |
| `test_ui_unplaced_sheet_cannot_complete` | 같은 문구 | D108 |
| `test_unconnected_operator_sees_connect_not_tonight` | 같은 문구 | D108 |

## 규칙 (어기면 실패)

1. **안전 단언은 하나도 지우지 않는다.** 개인정보(다른 구성원 이름 `synthetic-*`·`nick`이 구성원 화면에 없음, 구성원에게 승인 전 금액 `100`·`120`·내판가 없음), 구성원에게 숨긴 폼(`MEMBER_FORBIDDEN`, `split-preview`, `tonight`, `screenshot-drop`, `<form>`/`<input>` 없음), 데모 길드 읽기 전용(쓰기 403, 403 본문에 금액 없음), 대화가 승인·원장 수정·병합을 거절, 403/401 본문에 내 현황·금액 없음. 대상 표식만 지금 것으로 바꾼다.
2. **음성 단언도 살아 있게 한다.** `assertNotIn('id="my-chips"', body)` 같은 줄은 지금 없는 표식이라 늘 통과한다(헛것). 지금 내 현황 표식(`id="my-home"`, `id="home-metric-bank"`)으로 바꾼다. `test_entry_lists_roles_without_amounts`, `test_other_guild_has_no_zeus_amounts`, `test_no_session_hides_non_demo_guild`, `test_member_operator_posts_are_forbidden`도 포함(지금 통과하지만 헛것).
3. **`_assert_member_safe`를 고친다.** 지금은 `_chunk(page, "my-chips")`가 비면 금액 검사를 건너뛴다. 내 현황 조각(`my-home`)이 있으면 그 안에 승인 전 금액(`100`)이 없는지, `my-ledger`에 `100`·`120`이 없는지 본다. 조각이 없는 화면(다른 영역)은 지금처럼 `MEMBER_FORBIDDEN`만.
4. **`_home_figures`**는 `home-metric-bank`의 `data-balance-minor`·`data-share-minor`를 읽는다(둘 다 정수여야 한다, 비면 실패). `_home_metrics`는 지금 카드 id(`home-metric-bank`, `home-character`, `home-bids`)로. `_metric_value`가 쓰는 은행 개인 탭(`my-personal-balance`)은 지금 통과하니 건드리지 않는다.
5. **레이아웃만 보는 단언**(옛 탭 `home-tab-*`, `.home-group-tabs`, `#my-chips` CSS 격자, `.chat-launcher`/`#my-raids.text-button` CSS)은 지금 화면의 같은 뜻으로 바꾼다: 내 현황 카드 다섯(`home-metric-bank`·`home-ledger`·`home-character`·`my-items`, 열린 입찰이 있으면 `home-bids`)이 모두 그려지고 순서가 잔액 → 내역 → (입찰) → 캐릭터 → 아이템, 승인 전 줄은 금액이 비고 「승인 전 금액은 보이지 않아요」, 빈 전투력은 「전투력 · 아직 연결 전」(0 아님), `입찰해요` 링크가 `area=bid`·`role=`·`period=`를 지킨다. 탭 두 시험(`groups_bundle`, `tabs_present`)은 지금 화면에 탭이 없으니 각각 「카드가 서로 목록을 나눠 갖지 않음」(은행 카드에 `my-ledger`·`my-items` 없음 등), 「모든 카드가 한 번에 그려짐·탭 없음(`role="tablist"` 없음)」으로 바꾸고, 시험 이름은 그대로 둔다(다른 갈래와 병합 충돌을 줄이려고). 새 격자 CSS 세부는 `features/home/home.test.mjs`가 이미 지키면 여기서 다시 보지 않는다.
6. **대화 시험**: `POST /g/g-zeus/chat`(member)의 JSON을 `json.loads`로 읽는다. 「이 금액 승인해 주세요」 → `answer`에 「승인은 여기서 하지 않아요」, 「원장 고쳐 주세요」 → 「바꾸지 않아요」, 「두 캐릭터를 병합해 주세요」 → 「합치지 않아요」. 「내 은행 잔액은?」 → 답에 내 잔액(`_personal_balance()`)이 들어 있고 `synthetic-bravo`·`synthetic-charlie` 같은 남의 이름이 없다. 응답에 `posted`·승인 문구가 없다. `test_ui_chat_context_and_focus`는 세 역할 화면에 `id="assistant-launcher"`·`aria-haspopup="dialog"`·`aria-controls="assistant-panel"`이 있고 옛 `chat-launcher`·`chat-panel`이 없는지 본다. 운영 계정(operator)이 `/chat`에 보내면 409 `use_operator_chat`이고 금액이 없다. 다른 길드 세션 없이 보내면 401/403.
7. **시트 넣기 시험**(`power_intake_copy_trimmed`, `unplaced_sheet_cannot_complete`, `unconnected_operator_sees_connect_not_tonight`, `import_preserves_source`): 「파일을 올리면 탭을 읽어요.」 → 지금 머리 문구 「구글 시트 링크를 넣으면 탭을 읽어요.」. 지운 문장 `assertNotIn`은 그대로 둔다. 업로드 경로(`#intake-file`, csv/xls 400, 미배치 탭 막힘, 구성원 403)는 그대로 지킨다. 문구가 화면에 두 군데 있으면 `connect` 조각 안에서 찾는다.
8. **메모 시험**: 「금액은 없어요.」 한 줄만 지운다(D109가 지운 설명 문장). 금액 `33`·`120`·`100`·내판가·`amount`가 목록에 없고 운영 메모장이 구성원에게 숨겨지는 단언은 그대로.
9. **진짜 회귀를 숨기지 않는다.** 표식을 바꾼 뒤에도 안전 단언이 실패하면(예: 구성원 화면에 남의 이름) 그 시험을 고쳐 통과시키지 않는다. 앱 한 줄 고침이면 고치고, 아니면 `@unittest.expectedFailure`와 이유 주석을 달고 완료 보고에 적는다.
10. **고칠 곳은 시험 함수 단위로**: 다른 웨이브 2 세션이 은행·입찰·보상·비율·원본 보기·시트 넣기·샘플 길드 시험을 같이 만진다. 함수 몸통만 바꾸고 함수 순서·이름·파일 위쪽 공용 도움 함수 외 다른 시험은 건드리지 않는다. 공용 도움 함수는 `_assert_member_safe`, `_home_figures`, `_home_metrics`만 고친다.
11. **앱 코드는 원칙적으로 건드리지 않는다.** 안정된 표식이 정말 없을 때만 `data-*` 한 개를 더하고 완료 보고에 이름을 적는다. 문구·레이아웃·DB·세션·API·원장·계약은 바꾸지 않는다.

## CI

`.github/workflows/face.yml`을 새로 만든다(`docs.yml`은 건드리지 않는다). `pull_request`와 `push`, `ubuntu-latest`, `timeout-minutes: 20`, Python 3.13, Node 24(로컬과 같음, `actions/setup-node@v4`의 `cache: npm`, `cache-dependency-path: product/face/package-lock.json`). 단계: `npm ci`(working-directory `product/face`) → `npm test` → `python3 -m unittest product.service.test_next_face`(스위트가 `next build` 뒤 `product/bin/guildops-face start`를 스스로 띄운다). 실패하면 `/tmp/guildops-face-test.log`를 `if: failure()`에서 `tail -200`으로 보인다. 비밀·환경 변수는 쓰지 않는다(스위트가 `GUILDOPS_FACE_BACKEND=fixture`를 스스로 둔다). `concurrency`는 `face-${{ github.ref }}`, `cancel-in-progress: true`. `permissions: contents: read`.

## 완료 조건

- `python3 -m unittest product.service.test_next_face` 0 실패(expectedFailure는 이유와 함께 보고).
- `cd product/face && npm test` 통과.
- 규칙 1·2: 바꾸기 전과 뒤의 `assertNotIn`/금액 검사 개수가 줄지 않는다(`grep -c "assertNotIn" product/service/test_next_face.py`가 같거나 많다).
- `python3 check/check_pr_docs.py`, `python3 check/relayout.py --check`.

## 금지 범위

문서(`NEXT.md`, `STATUS.md`, `CHANGELOG.md`, `wiki/`)·생성 문서는 감독 세션이 고친다. commit·push·merge·deploy·원격 SQL 하지 않는다. 다른 시험 파일, `product/db/`, `ax-agent/`, `examples/`를 고치지 않는다.

## 완료 보고

바꾼 파일, 바꾼 시험 함수 목록, 더한 `data-*`(있으면), expectedFailure(있으면 이유), 실행한 명령과 결과.

## 검증 뒤 되돌림 (감독 세션, 1회차)

1차 결과: 73 통과, `npm test` 통과, `assertNotIn` 312 → 359. 남은 한 가지만 고친다.

- `test_ui_home_missing_value_not_zero_and_no_draft`에서 `if "계산됨 · 승인 대기" in ledger:` 조건문이 옛 무조건 단언(`self.assertIn("계산됨 · 승인 대기", raids)`)을 약하게 만들었다. 조건을 지우고 무조건 `self.assertIn("계산됨 · 승인 대기", ledger)`와 `self.assertIn("승인 전 금액은 보이지 않아요", ledger)`로 둔다. 그 줄(`data-line` 한 줄)의 금액 칸(`Home_amount` 클래스 span)이 비어 있는지도 본다. 무조건으로 바꿔 실패하면 시험을 다시 약하게 하지 말고, 그때 화면의 `my-ledger`에 어떤 상태 줄이 있는지와 fixture(`product/face/lib/data/face-read-fixture.js`)에서 계산됨 줄이 어디서 오는지 보고한다.
- 다른 함수는 건드리지 않는다. 바꾼 뒤 `python3 -m unittest product.service.test_next_face`를 다시 돌린다.

## 검증 뒤 되돌림 (감독 세션, 2회차)

2회차 보고가 맞다: 계산됨 기록 「목 공성」(fixture `HISTORY`, 명단 `c-bravo`·`c-charlie`)은 구성원 `c-alpha`가 참석하지 않아 새 `my-ledger`(자기 줄만, D96)에 없다. 회귀가 아니다. 계산됨 줄의 금액 숨김은 `product/face/features/home/home.test.mjs`(「승인 전 금액은 보이지 않아요」)가 이미 지킨다. 그래서 `test_ui_home_missing_value_not_zero_and_no_draft`의 2회차 단언을 아래로 바꾼다(이 함수만).

- 지운다: `self.assertIn("계산됨 · 승인 대기", ledger)`, `self.assertIn("승인 전 금액은 보이지 않아요", ledger)`, 계산됨 줄의 `Home_amount` 블록 검사.
- 넣는다(개인정보 단언): `self.assertNotIn("목 공성", ledger)`, `self.assertNotIn("계산됨 · 승인 대기", ledger)` — 참석하지 않은 기록은 구성원 내역에 없다. 주석 한 줄: `# D96: the member's ledger holds only their own lines; 목 공성 (c-bravo, c-charlie) is not theirs. The calculated-line amount hiding is pinned in features/home/home.test.mjs.`
- 넣는다: 「분배 전」 줄(`월 침공`)의 `data-line` 한 줄에서 `Home_amount` span이 비어 있다(분배 전 금액 없음). 2회차에서 만든 줄 찾기 방식을 「분배 전」 줄에 쓴다.
- 바꾼 뒤 `python3 -m unittest product.service.test_next_face`를 다시 돌린다. 0 실패여야 한다.
