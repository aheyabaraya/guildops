# UI-15 · 은행관리 탭 일곱 → 「내 은행」·「길드 은행」 + 필터 칩 (P1-3, D110)

상태: 끝남(2026-12-03, Grok 구현 2회, 감독자 검증). 구현 위임(Grok, D60). 기준: `main` `2dc84f4`. 근거: `goals/ui-ux-redesign-2026-12-03.md` §3.10·§3.12·§5 P1-3, 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`, 내 현황 격자 #125(`product/face/features/home/Home.module.css`, `features/home/view.js`).

**읽지 않는다: `var/`, `*.xlsx`, 스크린샷, `.env*`, 토큰, `product/db/supabase/.temp`.** 예시 값은 합성(「합성-…」, alpha/bravo)만 쓴다. 커밋·푸시하지 않는다.

## 목표

1. 은행관리 탭은 둘이다: 「내 은행」(URL `tab=personal`)과 「길드 은행」(URL `tab=split|sales|ledger|support|warehouse`). 탭 순서는 내 은행, 길드 은행. `area=bank`에 탭이 없으면 지금처럼 `split`(길드 은행 › 분배)이다.
2. 길드 은행 안은 **필터 칩** 한 줄: 분배(`split`) · 판매(`sales`) · 입출금(`ledger`) · 지원(`support`) · 창고(`warehouse`). 칩은 링크이고 URL의 `tab` 값이 곧 칩이다(서버 `face_read` 계약 v2의 탭 그대로 — 서버·SQL은 바꾸지 않는다). 히트2에선 지원 칩이 없고, 창고 칩은 지금 `bankTabsFor` 규칙과 같다(프레임 없음 또는 히트2일 때만).
3. 옛 주소가 그대로 열린다: `area=bank&tab=split|ledger|sales|support|warehouse` → 길드 은행 + 그 칩, `tab=personal` → 내 은행, **`tab=checks` → 기타메모(`area=memo`)**. `area` 없이 `tab=checks`만 와도 기타메모.
4. 「검산」은 은행에서 빠지고 기타메모 › 검토 카드 안 `<section id="checks">`로 옮긴다. **총무·승인자만** 보인다(구성원 HTML에는 「검산」 글자도, 검산 줄도 없다).
5. 줄을 누르면 상세 패널(지금 `BankTable`의 `#bank-detail` 대화상자 그대로).
6. 「패치 시각 미확인」 문단(`WEEK_UNVERIFIED_NOTE`)은 문단이 아니라 목록 머리 옆 ⓘ(`<details id="week-unverified">`의 summary가 ⓘ, 펼치면 그 문장)다. 분배 칩에서 미확인일 때만.
7. 출금 요청 폼은 화면에 늘 펼쳐 두지 않는다. 내 은행 잔액 카드 아래쪽 「출금 요청」 버튼이 시트(`<dialog id="withdraw-sheet">`)를 열고, 그 안에 지금 폼(`id="withdraw-form"`, `data-refusal-form`, hidden 입력, `name` 값, action 주소 전부 그대로)이 있다. 읽기 전용(`readOnly`)이면 버튼도 시트도 없다.
8. 5줄이 넘는 목록은 처음 5줄만, 카드 맨 아래에 「더 보기 (n)」(n = 남은 줄 수), 펼치면 「접기」. 내 현황(#125)과 같은 말. 길드 은행 목록, 내 은행 내역, 내 출금 요청, (총무·승인자) 구성원 잔액에 모두 적용.
9. 데스크톱 카드 경계는 내 현황처럼: 한 격자, 같은 줄 카드는 높이가 같고(`align-items: stretch`), 카드 안 아래 버튼(더 보기·출금 요청)은 카드 바닥에 붙는다(`margin-top: auto`). 375px에선 한 열, 본문 가로 스크롤 없음(D63).
10. 구성원은 내 은행에서 자기 줄만, 길드 은행에서 길드 합계와 서버가 준 줄만 본다(D96, 지금과 같음 — 서버 무변경).

## 건드릴 파일

- `product/face/features/bank/view.js` — `BankArea` 재구성(두 탭, 칩, ⓘ, 검산 제거, 판매 칩은 서버 행을 `BankTable`로; 「판매·입찰은 다음 단계에서 열려요」 문장 삭제).
- `product/face/features/bank/personal.js` — 비동기 로더 `PersonalBank`(지금 쿠키·`resolveGuildAccess`·`bankPersonal` 그대로)와 **동기 화면** `export function PersonalBankView({ guild, role, state, bank, readOnly })`로 나눈다(테스트가 `renderToStaticMarkup`으로 부름). 내 잔액·요청 중·내역·내 출금 요청·(배열일 때만) 구성원 잔액 카드.
- `product/face/features/bank/client/BankTable.js` — `limit`(기본 5) 접기와 「더 보기 (n)」/「접기」 버튼(카드 바닥). 상세 대화상자는 그대로.
- 새 `product/face/features/bank/client/Fold.js` — `"use client"`. children 배열을 받아 앞 `limit`개만, 나머지는 펼친 뒤. 버튼 문구 「더 보기 (n)」/「접기」, `aria-expanded`. 내 은행 목록들이 씀.
- 새 `product/face/features/bank/client/WithdrawSheet.js` — `"use client"`. 「출금 요청」 버튼 + `<dialog id="withdraw-sheet">`(children = 서버가 만든 폼), 「닫기」, 열 때 `closeOtherDialogs`(`components/ui/dialogs.js`), 닫으면 버튼으로 포커스.
- 새 `product/face/features/bank/Bank.module.css` — `app/globals.css`의 토큰(`--surface`, `--line`, `--r-card`, `--shadow`, `--space-*`, `--muted`, `--text`, `--accent` 등)만 쓴다. 새 색 없음. 격자·카드·칩·ⓘ·시트(≤760px에서 아래 시트: 폭 100%, 위쪽 모서리만 둥글게)·접기 버튼. 375px보다 넓은 고정 px 폭 금지.
- `product/face/features/memo/view.js` — `#review` 카드 안 `<section id="checks">`: 제목 「검산」, 한 줄 「검산은 원장이 아니에요」, 줄 목록(상태·날짜·항목·근거, **금액 없음**, `lib/bank-display`의 `publicBankRows(rows, { includeAmounts: false })`, `evidenceDisplay`, `fieldOrMissing` 재사용), 비면 「검산 시트가 아직 없어요.」. `role`이 operator/approver이고 `Array.isArray(data.checks)`일 때만 렌더.
- `product/face/lib/query.js` — **작게**: `BANK_TABS = [["personal","내 은행"],["split","길드 은행"]]`, `BANK_CHIPS = [["split","분배"],["sales","판매"],["ledger","입출금"],["support","지원"],["warehouse","창고"]]`, `bankChipsFor(frame)`(지원·창고 규칙은 지금 `bankTabsFor`와 같음), `bankScreenTab(tab)` → `"personal"` 또는 `"split"`. `bankTabsFor(frame)`는 URL이 받는 탭 id(내 은행 + 칩, **checks 없음**)를 돌려준다. `resolveView`: `area=bank`(또는 area 없음)이고 `tab=checks`면 `area="memo"`, `tab=""`. `BANK_TABS_ALL`은 지우지 않는다(다른 파일과 `lib/small-ui-6-link-label.test.mjs`가 씀).
- `product/face/app/g/[guild]/page.js` — **작게**: ① `contractAreaTab`: `area=bank&tab=checks` → `{ area: "memo", tab: null }`. ② 첫 읽기 뒤, `requested.area === "memo"`이고 `payload.role`이 operator/approver이고 `payload.data?.kind === "memo"`면 `faceRead({ ..., area: "bank", tab: "checks" })`를 한 번 더 불러 그 `data.rows`를 `shownPayload.data.checks`에 붙인다(실패하면 `checks` 없음). 캐시된 payload는 바꾸지 않는다(다른 덧붙임과 같은 모양).
- `product/face/lib/data/live-payload.js` — **작게**: `liveAreaData`의 memo 갈래에 `checks: model.checks`를 은행 행 모양(`id,date,label,state,amount_minor:null,method:null,note:sheet`)으로 붙인다. 다른 갈래는 그대로.
- 새 `product/face/features/bank/bank.test.mjs` — 아래 테스트.
- `product/service/test_next_face.py` — **아래 세 함수만** 새 동작에 맞춘다: `test_bank_tabs_and_check_copy`, `test_live_frame_maps_areas_and_keeps_checks_off_the_ledger`, (깨지면) `test_home_and_bank_do_not_share_lists`. 다른 함수는 건드리지 않는다. 단언을 약하게 만들지 말고 새 위치를 단언한다(예: 검산은 `role=operator&area=memo`의 `id="checks"`에, 구성원 메모에는 검산 글자·검산 줄이 없음, `tab=checks` 옛 주소가 기타메모로 열림, 히트2의 `id="bank-chips"`에 「지원」 없음).

## 완료 조건 — 고치기 전에 실패하는 테스트 (`product/face/features/bank/bank.test.mjs`)

`features/home/home.test.mjs`처럼 `register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url)` 뒤 `react-dom/server`의 `renderToStaticMarkup`로 **출시된** `BankArea`·`PersonalBankView`·`BankTable`·`MemoArea`·`resolveView`를 부른다. 기대값을 테스트 안에서 다시 계산하지 않는다.

1. `bank shows exactly two tabs` — `BankArea`(tab `split`, 합성 rows) → `id="tab-nav"` 안 링크가 정확히 둘, 글자 「내 은행」·「길드 은행」, 「정산 내역」·「개인 은행」·「검산」 없음. `tab=ledger`에서도 길드 은행이 `aria-current="page"`.
2. `each chip filters` — 칩 다섯 각각: `id="bank-chips"`의 그 칩만 `aria-current="page"`, 각 칩 href에 `tab=<칩>`, 그 칩의 합성 줄이 보이고 표 id가 칩별(`split`→`bank-table`, `sales`→`sales-table`, `ledger`→`ledger-table`, `support`→`support-table`, `warehouse`→`warehouse-table`). 히트2 프레임(`{ game: "hit2" }`)에선 「지원」 칩 없음.
3. `old tab urls land on tab and chip` — `resolveView({ area: "bank", tab: X }, role, null)`가 X ∈ split·sales·ledger·support·warehouse → `{ area: "bank", tab: X }`이고 `bankScreenTab(X) === "split"`; `personal` → `personal`; `checks` → `area: "memo"`(operator·approver·member 모두); `{ tab: "checks" }`(area 없음)도 memo; 모르는 탭 → `split`; 히트2 프레임의 `support` → `split`.
4. `checks moved to memo review for staff only` — 모든 칩의 `BankArea` HTML에 「검산」 없음. `MemoArea({ role: "operator" | "approver", data: { kind: "memo", notes: [], reviews: [], checks: [합성 줄 둘] } })` → `id="review"` 안에 `id="checks"`, 「검산은 원장이 아니에요」, 두 줄 label, 금액 숫자 없음. `role: "member"`이면 같은 데이터여도 「검산」·`id="checks"`·줄 label 모두 없음.
5. `member 내 은행 has no other member name` — `createFixtureStore()`의 `sessionForRole("g-zeus", "member")`로 userId를 얻고 출시된 `bankPersonal("g-zeus", userId)` 결과를 `PersonalBankView`(role member)에 넣는다 → `lib/fixture.js`의 `ROSTER` 이름 중 그 구성원 자기 이름 말고는 HTML에 없음, `id="bank-members"` 없음. operator 세션이면 `id="bank-members"` 있음.
6. `more than five rows fold` — `BankTable` 7줄 → 처음 5줄만 렌더, 「더 보기 (2)」 있음; 5줄 → 「더 보기」 없음. `PersonalBankView` 내역 7줄 → 「더 보기 (2)」.
7. `withdraw form opens as a sheet` — 구성원·읽기 아님 → 「출금 요청」 버튼과 `<dialog id="withdraw-sheet"` 안에 `id="withdraw-form"`(같은 action `/g/g-zeus/withdrawals`, `name="amount_minor"`, `name="receive_character"`). `readOnly: true` → 버튼·시트·폼 없음.
8. `week note is an info popover` — 주 미확인 줄이 있는 분배 칩 → `id="week-unverified"`가 `<details`이고 summary가 「ⓘ」; 다른 칩엔 없음.
9. `375px one column and desktop footers at the bottom` — `Bank.module.css`(주석 제거 뒤): `@media (max-width: …)`(≤760) 안에서 격자 한 열(`grid-template-columns: minmax(0, 1fr)` 또는 `1fr`), 파일 안 고정 `width: NNNpx`/`min-width: NNNpx` 값이 모두 ≤ 375, 데스크톱 격자에 `align-items: stretch`, 카드 `display: flex; flex-direction: column`, 접기·출금 버튼 자리에 `margin-top: auto`.

그리고:

- `cd product/face && npm test` 전부 통과(새 파일 포함, 기존 테스트 약화 금지).
- `cd product/face && npm run build` 통과.
- `python3 -m unittest product.service.test_next_face` 중 위 세 함수 통과(감독자가 전체를 다시 돌린다).

## 금지 범위

- `app/globals.css`, `app/layout.js`, `features/shell/*`, `features/home/*`, 다른 `features/*`(bank·memo 말고), `components/*` 수정 금지.
- SQL(`product/db/`), `lib/data/*`(위 `live-payload.js` memo 갈래 한 곳 말고), `face_read` 계약, 세션·권한, 원장·금액 계산, POST 경로(`/g/[guild]/withdrawals` 포함) 수정 금지. 출금 폼의 필드·이름·action은 그대로.
- 새 의존성 금지. 새 맨 위 폴더 금지.
- `lib/query.js`는 위에 적은 은행 탭·칩 연결 말고 바꾸지 않는다(`AREAS`, `menuFor`, `GUILD_TABS`, `faceHref` 그대로).
- 문서(`wiki/`, `NEXT.md`, `STATUS.md`, `CHANGELOG.md`)와 `wiki/sources/docs/generated/`는 감독자가 쓴다. 손대지 않는다.

## 참고 스니펫

칩(서버 컴포넌트, `next/link`):

```js
<nav id="bank-chips" className={css.chips} aria-label="은행 줄 종류">
  {chips.map(([id, label]) => (
    <Link key={id} href={faceHref(guild, { ...state, tab: id })} prefetch={false}
      data-nav="chip" aria-current={tab === id ? "page" : undefined}>{label}</Link>
  ))}
</nav>
```

두 탭: `<TabNav guild={guild} state={state} tabs={BANK_TABS} current={bankScreenTab(tab)} />` (`features/shell/TabNav.js`는 읽기만, 고치지 않음).

## 검증 뒤 고칠 것 (감독자, 2026-12-03 1회차)

1. **접힌 줄도 HTML에 있어야 한다.** 지금 `BankTable`과 `Fold`는 접힌 줄을 렌더에서 빼서, 6번째 뒤의 줄이 응답에 없다. 그래서 `product.service.test_next_face`의 `test_ui_bank_pending_amount_not_in_member_response`(분배 표에 「반영됨」 없음)와 `test_ui_tokens_and_focus_states`(「승인 대기」 없음)가 실패한다. 내 현황(#125, `<details>`)처럼 **모든 줄을 그리고**, 접힌 동안 6번째부터는 CSS로 숨긴다: 표는 패널에 `data-folded="true"`를 두고 `Bank.module.css`에 `.panel[data-folded="true"] tbody tr:nth-child(n + 6) { display: none; }`, `Fold`는 줄들을 감싼 `<div className={css.items} data-folded=…>`와 `.items[data-folded="true"] > :nth-child(n + 6) { display: none; }`. 버튼(「더 보기 (n)」/「접기」, `aria-expanded`)은 그대로 카드 바닥. `bank.test.mjs`의 `more than five rows fold`를 이 동작으로 고친다(7줄이 모두 HTML에 있고, 패널/목록이 `data-folded="true"`, 「더 보기 (2)」; 5줄이면 버튼 없음). 위 두 Python 테스트는 고치지 않는다 — 코드가 통과시켜야 한다.
2. **`test_ui_bank_check_not_ledger`를 새 자리로 고친다**(은행·검산 테스트라 허용). 지금 `tab=checks`가 기타메모로 가서 `_chunk(checks, "checks")`가 구성원에게 빈 값이다. 역할별로: operator·approver는 `tab=checks` 응답(기타메모)의 `id="checks"`에 「검산은 원장이 아니에요」가 「검산 시트가 아직 없어요.」보다 앞, `id="ledger"`·`id="bank-table"` 없음; member는 `tab=checks` 응답에 `id="checks"`와 「검산」 글자가 없음. 판매 칩 단언(「판매·입찰은 다음 단계에서 열려요」, `bank-table` 없음)은 새 동작으로: `id="sales-table"`이 있고 그 문장은 없다. 나머지 단언(입출금 `#ledger`에 「일 침공 몫」·「33」, 「100」 없음, `#checks`가 CSS에 있음 등)은 유지한다. CSS 단언은 기타메모 응답의 CSS로 본다.
3. **내 은행 첫 카드.** 지금은 카드 안에 작은 `MetricCard` 둘이 겹친 상자이고 「출금 요청」이 글자 링크처럼 보인다. 내 현황 잔액 카드처럼: 머리 「내 잔액」(`.k`), 큰 숫자(`id="my-personal-balance"`, 내 현황 `.balance`와 같은 크기·`tabular-nums`; `_metric_value`가 읽는 마크업이 깨지면 안 되니 `product/service/test_next_face.py`의 `_metric_value`를 먼저 읽고 그 모양을 지킨다 — 가장 쉬운 길은 `MetricCard`를 그대로 쓰되 카드 안 상자 테두리를 없애는 것), 그 아래 한 줄 「요청 중 출금 N · 처리 전」(`id="my-open-request"` 유지), 카드 바닥에 「출금 요청」 **버튼 모양**(전역 `btn` 클래스, `margin-top: auto`). 시트 안 폼은 `className="card withdraw-form"` 때문에 상자가 이중이다 — 시트 안에서는 `card`를 빼고 `withdraw-form`만.
4. **구성원 잔액 줄**(총무·승인자)의 세 번째 숫자에 이름이 없다. 「요청 중 N」으로 쓰고, 이름·잔액·요청 중이 줄마다 같은 열에 오게(격자 `minmax(0,1fr) auto auto`).
5. **칩이 탭보다 커 보인다.** 칩은 탭 아래 보조 필터다: 데스크톱에서 `min-height: 32px`, 글자 13px, 좌우 `var(--space-3)`; 760px 이하에서만 `min-height: var(--touch)`.

완료 조건 추가: 위 두 Python 테스트와 고친 `test_ui_bank_check_not_ledger`, `bank.test.mjs`, `npm test`, `npm run build` 통과. 다른 실패(`#my-chips`, 「파일을 올리면 탭을 읽어요.」 등 main에서부터 낡은 기대)는 건드리지 않는다.
