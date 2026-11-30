# Plan 14 — Face rebuild to the adopted v0.7 screen design

**Status: done 2026-11-24.** Implementer: Grok 4.6 (`./product/bin/grok-implement goals/archive/plans/14-face-rebuild.md`). Verifier: the planning session. Decisions: D52–D59 (screen parts), D57 (look). Source of truth for screens: `wiki/sources/docs/SCREEN_DESIGN.md` and the mock `wiki/sources/references/screen-design-v0.7.html` (open it as a file; all values there are synthetic).

## Goal

Rebuild the local Next face in `product/face/` so it follows the adopted screen design: **my-status main + three areas (길드관리 / 은행관리 / 기타메모)**, a **1일 / 7일 / 1달** period switch, operator and approver areas, and the soft rounded compact low-saturation tokens from the mock. Keep every existing safety behavior (member never sees drafts or input forms, operator writes, approver ≠ creator, chat refuses approvals).

Roles still come from the `?role=` query and the existing cookie path. Sessions are plan 15a — do not build login, sessions, or Discord here.

## Read first

1. `AGENTS.md`
2. `wiki/sources/docs/SCREEN_DESIGN.md` (sections 1–4)
3. `wiki/sources/references/screen-design-v0.7.html` (copy the CSS tokens and component shapes; do not copy its synthetic numbers into product logic)
4. `product/face/` (all files), `product/service/test_next_face.py`, `product/service/frame_view.py` (JSON shape only), `product/face/lib/fixture.js`

## Never

- Read, open, print, or copy `var/`, any `.xlsx/.xls`, screenshots, `.env`, tokens, or `~/Downloads`. Do not run `python3 -m product.service.frame_view` or `product.service.convert_local` against real files. When you start the face by hand, set `GUILDOPS_FACE_LIVE=0`.
- Put real character names or amounts anywhere. Tests and fixtures use `synthetic-*` names.
- Divide money in the face. Amounts shown are posted values from the fixture/frame only.
- Modify `product/service/web.py`, `product/service/pipeline.py`, `examples/adapters/`, `schema/`, `ax-agent/feature-context/contracts/`, `VERSION`.
- Commit, push, deploy, or create a Vercel project.

## Routes and query

`/g/[guild]` is the only work page. Query parameters:

| param | values | default |
| --- | --- | --- |
| `role` | `member`, `operator`, `approver` | `member` |
| `area` | `home`, `guild`, `bank`, `memo`, `raid` (operator), `intake` (operator), `rules` (operator), `power` (operator), `approve` (approver) | `home` |
| `tab` | guild: `roster`, `raids`, `contribution`, `source`; bank: `split`, `sales`, `ledger`, `support`, `checks`, `warehouse` | first tab |
| `period` | `1d`, `7d`, `30d` | `7d` |

- `/g/[guild]/bank` → redirect to `?area=bank` (keep `role`). `/g/[guild]/raid` → `?area=guild&tab=raids`.
- A role asking for an area it does not own (e.g. member `area=raid`) renders `home` and never the form.
- Keep the existing POST routes and their behavior/status codes: `/tonight`, `/connect`, `/approve`, `/chat`, plus `/health`, `/login/discord`, `/`.

## Element contract (tests assert these ids)

| Where | Must contain | Must NOT contain |
| --- | --- | --- |
| Every work page | `#topbar`, `#area-nav` (links 내 현황, 길드관리, 은행관리, 기타메모), `#period` (links 1일, 7일, 1달 with `aria-current` on the active one), `#range` (date range text for the period), chat launcher `#chat-launcher` with text "왜 이 숫자예요?" | — |
| member `home` | `#my-chips` (labels 기간 내 몫, 내 은행, 기간 내 참여, 진행 중 입찰), `#my-raids`, `#my-items`, `#my-bank`, `#combat` whose text is exactly "전투력 · 아직 연결 전" when combat is missing | `#tonight`, `#connect`, `#approve-desk`, `#bank-table`, `name="sale_minor"`, `name="participant"`, the word 내판가 |
| `area=guild` | tab nav; `#roster-table` (roster), `#raid-log` (raids), `#contribution-table` (contribution), `#source-sheets` (source). Roster combat cell says "아직 연결 전", never `0`. Sort links 투력순 / 참여율순 that change order only | `#bank-table` |
| `area=bank` | tab nav; `#bank-table` (split; status badges 계산됨 / 승인 대기 / 반영됨), `#checks` tab shows the sentence "검산은 원장이 아니에요" | `#my-raids`, `#tonight` |
| `area=memo` | `#memo-list`, `#review` (no amounts) | — |
| operator `raid` | `#screenshot-drop` (disabled, text "스샷 읽기는 다음 단계에서 열려요"), `#tonight` form posting to `/g/[guild]/tonight` with the existing fields (`sale_minor`, `participant`, boss) and button text "이 시스템에 참석을 적어요" | any computed share |
| operator `intake` | `#connect` form posting to `/g/[guild]/connect` (existing fields) with text "원본 칸은 바꾸지 않아요" | — |
| operator `rules`, `power` | placeholder card "아직 열리지 않았어요" (plans 16–18 fill them) | any form that posts |
| approver `approve` | `#approve-desk` with button "은행에 반영해요"; creator sees "초안을 만든 사람은 승인할 수 없어요" | `#tonight` |

Member responses for any area/tab must never include a draft amount, `#tonight`, `#connect`, or `#approve-desk`.

## Period

`period` changes `#range` text and which posted rows are listed (filter by row date when the row has one). It must never change a posted amount into a draft or add rows that are not posted. With the synthetic fixture, `7d` range is `2026-11-17 – 2026-11-23`, `1d` is `2026-11-23`, `30d` is `2026-10-25 – 2026-11-23`.

## Live frame (`GUILDOPS_FACE_LIVE` on, `frame=1`)

Map `product/service/frame_view.py` JSON into the same areas: `self_status` → home lists, `central` → bank area (support/checks/warehouse tabs), `combat_power` + `roster_auxiliary` → guild roster, `memo` → memo area, original sheet list → guild `source` tab. Empty slots speak per game: Hit2 "전투력 열이 없어요" and no support tab name; Lordsnine "내판 순번 시트가 없어요". Never place check rows in the ledger.

## Look (copy from the mock)

```css
:root{
  --bg:#F5F6F8; --surface:#FFFFFF; --surface2:#F0F2F5; --line:#E3E6EB;
  --text:#1E2229; --muted:#6A717D; --accent:#5C7BA8; --accent-soft:#E6ECF5;
  --ok:#5E9478; --wait:#B8904F; --warn:#B86E6E; --calc:#8A919C;
  --r-card:12px; --r-ctl:8px;
}
/* dark: same token names under @media (prefers-color-scheme: dark) as in the mock */
```

Body 13px, table rows ~36–38px, pills radius 999px, one faint shadow, 120–180ms transitions. Below 760px the side nav becomes a bottom bar (내 현황, 길드, 은행, 메모) and there is no horizontal page scroll. Remove the old dark top bar, red/green balance bars, stone plates, bronze borders, and Splitwise shell CSS (`#2b2b2b`, `#1f8f45`, `#d64545`, `.plate`, `.expense`).

## Tests (update `product/service/test_next_face.py`; tests call the shipped server)

Replace the D47 shell assertions with the element contract above. Keep the existing invariants. The suite must contain tests that FAIL when:

1. a member page (any area, any period) contains `#tonight`, `#connect`, `#approve-desk`, `name="sale_minor"`, or a draft amount;
2. member POST `/tonight` is not 403 or returns an amount table;
3. combat missing renders `0` instead of "아직 연결 전";
4. home contains `#bank-table`, or bank area contains `#my-raids`;
5. `period` switch changes a posted chip amount or shows a draft;
6. the creator can approve their own draft;
7. the shipped CSS lacks `--r-card:12px` and `--accent:#5C7BA8`, or still contains `#1f8f45`, `#d64545`, or `.plate`;
8. the server binds anything but 127.0.0.1;
9. the live frame (synthetic xlsx built inside the test, as today) puts a check-sheet row in `#bank-table` or shows a bank-sheet nickname on the member home.

## Docs to update in the same change

- `wiki/sources/docs/FUNCTIONAL_SPEC.md` "Next 면" section → new areas, routes, ids.
- `wiki/sources/docs/REQUIREMENTS.md` R39 and R42 → new behavior; move V10 and V16 from the target table into R rows if done.
- `wiki/sources/docs/ARCHITECTURE.md` Next 면 section (one paragraph).
- `STATUS.md`, `NEXT.md` (plan 14 done → next is 16a), `CHANGELOG.md`, `wiki/status.md`.

## Done when

```sh
python3 -m unittest product.service.test_next_face
python3 -m unittest product.service.test_pipeline product.service.test_local_service product.service.test_convert_local product.service.test_frame_view ax-agent.test_classify_frame
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```

all pass, and a final message lists changed files and the exact commands with results.
