# UI-18 · 샘플 길드 배너 36px 띠 + 승인 대기 초안 한 건 (P1-7)

상태: 완료(2026-12-03, W2-J). Grok 한 번에 통과, 「검증 뒤 고칠 것」 없음. 로컬 Postgres + next start에서 시드 12단계 두 번, 브라우저 데스크톱·375px 세 역할 확인. 근거: `goals/ui-ux-redesign-2026-12-03.md` §2.3·§5 P1-7, min 승인 D110(Q6: 승인자도 할 일이 하나 보이게 시드에 승인 대기 초안 한 건).

## 읽지 않는다

`var/`, `*.xlsx`·`*.xls`, 스크린샷, `.env*`, 토큰·키, `var/secrets/`, `product/db/supabase/.temp`, `~/Downloads`. 실제 캐릭터 이름·금액을 코드·테스트·문서에 넣지 않는다. 합성 값만.

## 목표

1. 샘플 길드(`g-showcase`, D107) 화면 맨 위 배너를 **36px 띠 하나**로 바꾼다: `샘플 길드 · 합성 데이터` + 역할 세그먼트 `총무 | 승인자 | 구성원`(지금 역할 표시). 375px에서도 한 줄.
2. 띠 아래에 **처음 들어왔을 때만** 3단계 안내: `① 총무: 보상 등록해 보기 → ② 승인자: 반영해 보기 → ③ 구성원: 내 몫 확인`(지금 역할의 단계 강조) + 「닫기」. 닫으면 그 브라우저에서 다시 안 보인다(localStorage). `g-showcase` 밖에서는 절대 안 보인다.
3. 시드(`product/service/showcase_seed.py`)에 12번째 단계 `pending draft`: 총무로 보상 하나를 더 기록·명단 확정하고 **승인하지 않는다**. 승인자의 할 일(`?area=approve`)에 승인 대기 초안이 **정확히 한 건**. reset 뒤 두 번 돌려도, reset 없이(dry-run) 두 번 돌려도 한 건.

## 건드릴 파일 (이것만)

- `product/face/features/shell/ShowcaseBanner.js` — `ShowcaseBanner`만 바꾼다. `ShowcaseRolePick`(/try 화면)과 `RoleButton`의 /try 쪽 모양은 그대로 둔다.
- `product/face/features/shell/ShowcaseBanner.module.css` (신규)
- `product/face/features/shell/ShowcaseHint.js` (신규, `"use client"`)
- `product/face/features/shell/showcase-hint.js` (신규, 순수 함수, React 없음)
- `product/face/features/shell/p1-7-showcase.test.mjs` (신규)
- `product/service/showcase_seed.py`, `product/service/test_showcase_seed.py`

## 금지 범위

- `app/globals.css`, `app/layout.js`, `features/shell/view.js`(배너를 그리는 줄 말고는), 다른 `features/*`, `components/*`, `lib/*` 수정 금지. globals.css의 옛 `.showcase-banner`/`.showcase-switch` 규칙은 지우지 않는다(남아도 새 배너는 그 클래스를 쓰지 않는다). `.showcase-role`/`.showcase-role-form`은 /try 화면이 쓰므로 그대로.
- SQL 파일 추가·수정 금지. 새 SQL 함수 호출 금지(시드는 기존 HTTP 경로만).
- `product/service/test_next_face.py`는 건드리지 않는다(다른 세션이 고치는 중).
- 시드를 원격(production)에 돌리지 않는다. 커밋·푸시하지 않는다.
- 시드 출력에 토큰·쿠키·이름·금액을 찍지 않는다(단계 이름·상태·개수만).

## A. 배너 (face)

`ShowcaseBanner({ role })` (서버 컴포넌트, 기존 export 이름 유지 — `view.js` 두 곳이 `<ShowcaseBanner role={role} />`로 부른다):

```jsx
import s from "./ShowcaseBanner.module.css";
import { ShowcaseHint } from "./ShowcaseHint";

export function ShowcaseBanner({ role }) {
  const current = SHOWCASE_ROLES.includes(role) ? role : "member";
  return (
    <div className={s.wrap}>
      <div className={s.strip} id="showcase-banner" role="note" data-role={current}>
        <span className={s.label}><b>샘플 길드</b> · 합성 데이터</span>
        <span className={s.segment} role="group" aria-label="역할 바꾸기">
          {SHOWCASE_ROLES.map((item) => (
            <form key={item} method="post" action="/try/enter" className={s.segForm}>
              <input type="hidden" name="role" value={item} />
              <button className={s.seg} type="submit"
                aria-current={item === current ? "true" : undefined}
                disabled={item === current}
                aria-label={`${SHOWCASE_ROLE_LABEL[item]}로 보기`}>
                {SHOWCASE_ROLE_LABEL[item]}
              </button>
            </form>
          ))}
        </span>
      </div>
      <ShowcaseHint role={current} />
    </div>
  );
}
```

- 띠 안 문장은 `샘플 길드 · 합성 데이터` 하나. 옛 문장 「실제 길드와 이어지지 않아요」「지금 … 화면이에요」는 없앤다. 버튼은 세 개뿐(역할 이름만).
- 폼은 JS 없이 동작(같은 출처 POST `/try/enter`, 이미 있는 경로). 현재 역할 버튼은 `disabled` + `aria-current="true"`.

`ShowcaseBanner.module.css`:
- `.strip`: `display:flex; flex-wrap:nowrap; align-items:center; gap:8px; height:36px; box-sizing:border-box; padding:0 4px 0 12px; white-space:nowrap; overflow:hidden; background:var(--wait-soft); color:var(--wait-ink); border:1px solid var(--line); border-radius:var(--r-ctl);` 
- `.label`: `flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; font-size:13px;`
- `.segment`: `display:inline-flex; flex:none; height:28px; border:1px solid var(--line); border-radius:var(--r-ctl); overflow:hidden; background:var(--surface);`
- `.segForm{display:contents}` 또는 `display:flex; margin:0`.
- `.seg`: `height:100%; padding:0 10px; border:0; background:transparent; color:var(--text); font:inherit; font-size:13px; cursor:pointer;` 사이 경계선(`.segForm + .segForm .seg { border-left:1px solid var(--line) }`). `.seg[aria-current="true"]`: `background:var(--cta); color:var(--cta-ink); font-weight:600; cursor:default; opacity:1`. `.seg:focus-visible` 포커스 링.
- `.wrap`: `margin:0 0 12px; max-width:100%;`
- `@media (max-width: 480px)`: `.strip{padding-left:8px; gap:6px}` `.label{font-size:12px}` `.seg{padding:0 7px; font-size:12px}` — 375px에서 띠가 한 줄(줄바꿈 없음).
- 안내 줄 `.hint`: 띠 아래 `display:flex; align-items:center; gap:8px; margin-top:4px; padding:4px 4px 4px 12px; font-size:13px; color:var(--muted, var(--text));` `.steps`: `display:flex; flex-wrap:wrap; gap:4px 10px; margin:0; padding:0; list-style:none; flex:1 1 auto; min-width:0;` `.step[aria-current="step"]{font-weight:600; color:var(--text)}`. 닫기 버튼은 작은 ghost(`btn ghost` 클래스 + `.hintClose`). 375px에서 안내는 줄바꿈 가능(띠만 한 줄).
- 색은 토큰만(fallback 허용). 하드코딩 색 금지.

`showcase-hint.js` (순수):

```js
export const SHOWCASE_HINT_KEY = "guildops.showcase.hint.dismissed.v1";
export const SHOWCASE_HINT_STEPS = [
  { role: "operator", mark: "①", text: "총무: 보상 등록해 보기" },
  { role: "approver", mark: "②", text: "승인자: 반영해 보기" },
  { role: "member", mark: "③", text: "구성원: 내 몫 확인" },
];
export function isShowcasePath(pathname) { /* "/g/g-showcase" 또는 "/g/g-showcase/..." 또는 "/g/g-showcase?..."만 true */ }
export function hintVisible({ pathname, storage }) { /* isShowcasePath && 저장값 !== "1"; storage.getItem이 throw하면 저장 안 된 것으로 */ }
export function dismissHint(storage) { /* setItem(KEY,"1"); throw는 삼킨다 */ }
```
`SHOWCASE`(`lib/showcase.js`의 `"g-showcase"`)를 import해서 경로를 만든다.

`ShowcaseHint.js` (`"use client"`): `useState(false)`로 시작(서버 HTML에는 안내 없음 → 닫은 사람에게 깜빡임 없음), `useEffect`에서 `hintVisible({ pathname: window.location.pathname, storage: window.localStorage })`(localStorage 접근 자체가 throw하면 null storage로) → 보이면 `true`. 「닫기」(`aria-label="안내 닫기"`)는 `dismissHint` 뒤 숨김. 마크업: `<div className={s.hint} id="showcase-hint" role="status"><ol className={s.steps}>{steps.map(<li className={s.step} aria-current={step.role===role?"step":undefined}>{mark} {text}</li>)}</ol><button …>닫기</button></div>`. 단계 사이 화살표는 CSS(`.step + .step::before { content: "→"; margin-right: 6px; }`)나 텍스트.

## B. 시드 12단계 (service)

`Seed`에 메서드 `pending_draft`(단계 이름 `"pending draft"`)를 추가하고 `run()`의 순서 맨 끝(`member_view` 뒤)에 넣는다. 맨 위 docstring 단계 목록에도 `11. member 내 현황`, `12. pending draft` 줄을 맞춘다.

```python
PENDING_BOSS = "합성 보스 C"

def pending_runs(self) -> list[str]:
    """The approver's 할 일 (?area=approve): run ids of the drafts waiting for approval (one approve form each)."""
    page = self.faces["approver"].get(f"/g/{GUILD}?area=approve")
    self.need(page.status == 200, f"approve_page_{page.status}")
    ids = []
    for form in forms_of(page.text):
        if form["action"].endswith(f"/g/{GUILD}/approve"):
            run_id = dict(form["fields"]).get("run_id", "")
            if run_id and run_id not in ids:
                ids.append(run_id)
    return ids

# 12
def pending_draft(self) -> None:
    before = len(self.pending_runs())
    if before == 0:
        # rewards()의 한 줄과 같은 경로: /tonight(equal_split, 앞 세 사람) → /roster confirm. 승인하지 않는다.
        ...
        status = "draft-preview + roster-confirmed (left for the approver)"
    else:
        status = "already pending"   # reset 없이 다시 돌린 경우: 새로 만들지 않는다
    after = len(self.pending_runs())
    self.need(after == 1, f"pending_drafts_{after}")
    self.counts["pending"] = after
    self.say("pending draft", status, pending=after)
```

- 참여자는 `rewards()`가 쓴 `/g/{GUILD}?area=raid` 폼에서 다시 읽는다(`self.events`에 기대지 말 것 — 그래도 되지만 폼에서 읽는 편이 독립적). 금액은 합성 `"9000"`, `split_method=equal_split`, `once=uuid4`, `content_kind=boss`, `boss_name=PENDING_BOSS`. 응답 `draft-preview` → `record_event` → `/roster` `confirm` → `roster-confirmed`. 거절이면 `SeedError`(다른 단계와 같은 `self.notice`).
- 마지막 출력 줄에 `pending=<n>`을 더한다(`done: steps=12 … pending=1`).
- `before > 1`이면 새로 만들지 않고 `pending_drafts_N`으로 멈춘다(위 `need`가 처리).

## C. 테스트 (나쁜 경우를 실패시키는 것; 출시 진입점을 부른다)

`product/face/features/shell/p1-7-showcase.test.mjs` (`node --test`, `register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url)`, `GUILDOPS_FACE_BACKEND=fixture`; 패턴은 `features/assistant/d109.test.mjs`):
1. `banner is one strip with three role buttons and the current role marked` — `renderToStaticMarkup(ShowcaseBanner({role:"approver"}))`: `id="showcase-banner"` 한 번; 그 띠 텍스트가 `샘플 길드 · 합성 데이터`(태그 지운 뒤); `<button` 세 개, 이름 `총무`/`승인자`/`구성원` 순서; `aria-current="true"`는 승인자 버튼 하나; 각 폼 `action="/try/enter"`와 hidden `role` 값 셋; 옛 문장 `이어지지 않아요` 없음; 서버 HTML에 `showcase-hint` 없음. 알 수 없는 역할이면 구성원이 표시.
2. `hint dismiss persists in the browser storage` — 가짜 storage(Map 기반 getItem/setItem): `/g/g-showcase`에서 처음 true → `dismissHint` → 같은 storage로 false; 새 storage면 다시 true; getItem/setItem이 throw하는 storage에서도 `hintVisible`이 throw하지 않고 `dismissHint`도 throw하지 않음.
3. `hint never shows outside g-showcase` — `/g/g-zeus`, `/g/g-showcase-x`, `/`, `/try`에서 새 storage여도 false; `/g/g-showcase?area=approve`·`/g/g-showcase/` 경로 이름은 true. 그리고 `GuildFace`(`../shell/view.js`)를 fixture `g-zeus` 총무 페이지로 그리면(`extras:{}`) `showcase-banner`·`showcase-hint`가 없다; fixture `g-showcase`를 `extras:{showcase:true}`로 그리면 `showcase-banner`가 정확히 한 번(가능하면 — fixture에 그 길드 읽기가 안 되면 이 하위 단언은 빼고 이유를 보고).
4. `375px banner stays one line` — `ShowcaseBanner.module.css`(주석 제거 뒤): `.strip`에 `height: 36px`, `flex-wrap: nowrap`, `white-space: nowrap`; `.label`에 `text-overflow: ellipsis`와 `min-width: 0`; `@media (max-width: 480px)`(또는 더 작은 값 ≤ 480) 블록 안에 `.seg` 규칙. 그리고 `ShowcaseBanner.js`가 `showcase-switch`나 `showcase-banner` 전역 클래스를 쓰지 않는다.

`product/service/test_showcase_seed.py`:
- `FakeFace`: 승인 대기 목록을 상태로 둔다(초안마다 run id, roster confirm 뒤 승인 대기). `?area=approve`(승인자)는 **대기 중인 run마다** approve 폼 하나 + reject 폼 하나를 그린다(지금은 한 번에 하나). `/approve`는 받은 `run_id`를 대기에서 뺀다. `showcase_reset` SQL이 오면(테스트 `sql_runner`에서) 초안·대기·승인 상태를 비운다.
- 기존 `test_every_step_is_reached_in_order`: 기대 단계 목록 끝에 `"pending draft"`; `[drafts, approved, bids] == [3, 2, 2]`; 대기 run 정확히 1; 출력에 `pending=1`. (기존 단언 `statements[-1]`이 usage_clear인 것은 그대로 맞아야 한다 — 12단계는 SQL을 쓰지 않는다.)
- 기존 `test_dry_run_takes_sessions_from_try_and_runs_no_sql`: `len(s.steps) == 12`.
- 새 `test_reset_then_seed_twice_leaves_one_pending_draft`: 같은 FakeFace로 dsn 모드 `Seed` 두 번 `run()` → 두 번 다 0, 끝에 대기 1.
- 새 `test_a_rerun_without_reset_does_not_add_a_second_pending_draft`: dry-run(SQL 없음) 두 번 → 대기 1, 두 번째 출력에 `already pending`.
- 새 `test_two_pending_drafts_stop_the_seed`: 12단계 전에 대기 2가 되게 FakeFace를 조작(예: 플래그로 approve가 한 번만 반영) → `SeedError`에 `pending_drafts_2` 또는 approve 단계 멈춤; 어느 쪽이든 조용히 성공하지 않는다. 가장 단순한 방법: `pending_draft`를 직접 부르기 전에 대기 2를 넣어 두고 `pending_drafts_2`를 확인.

## 완료 조건

- `python3 -m unittest product.service.test_showcase_seed` 통과.
- `cd product/face && npm test` 통과(새 테스트 포함), `npm run build` 통과.
- `python3 check/check_pr_docs.py`, `python3 check/relayout.py --check`.
- 문서(FUNCTIONAL_SPEC·REQUIREMENTS·CHANGELOG 등)는 Claude가 쓴다 — Grok은 코드와 테스트만.
- 보고: 바뀐 파일 목록, 돌린 명령과 결과.
