# UI-16 · 분배 방식(P1-4) · 원본 보기 장비 점수 칸

상태: 완료(2026-12-03, Grok 두 번, 감독자 검증). 구현 위임(D60). 기준 main `2dc84f4`. min 승인 D110(UI 재설계 2026-12-03).
설계: [`goals/ui-ux-redesign-2026-12-03.md`](../../ui-ux-redesign-2026-12-03.md) §3.6, §5 P1-4 · 프로토타입 [`goals/streams/ui-ux-redesign-2026-12-03.html`](../../streams/ui-ux-redesign-2026-12-03.html)의 `vRatio()`.

## 읽지 않는다

`var/`, `*.xlsx`, `*.xls`, 스크린샷·이미지, `.env*`, `var/secrets/`, `product/db/supabase/.temp`, 토큰·자격증명, `~/Downloads`. 실제 캐릭터 이름·금액을 코드·테스트·문서에 넣지 않는다. 테스트 값은 `synthetic-…` 이름과 합성 숫자만.

## 목표

1. 「분배 비율」 탭을 **분배 방식** 화면으로 바꾼다. 총무는 방식 카드에서 고르고, 고르면 그 아래 미리보기가 바로 바뀌고, 가중치가 있는 방식만 슬라이더 하나(합 100 고정), 맨 아래 「이 방식으로 적용해요」. 승인자·구성원은 카드·슬라이더 없이 지금 방식 문장과 미리보기만. 같은 설명 반복을 없앤다.
2. 원본 보기 「길드원」 탭에서 **장비 점수 칸이 비는 문제**를 고친다(아래 「원인」).

적용 규칙은 그대로다: 총무 혼자 적용(D95), 작업 서버가 작업 중이면 쓰기 409(#112), 라우트 `app/g/[guild]/ratio/route.js`·`lib/ratio/*` 검사·POST 필드 이름(`action=apply`, `ratio_method`, `pct_<key>`, `note`)은 바꾸지 않는다.

## 원인 (원본 보기 장비 점수, 감독자가 확인함)

- 쇼케이스 시드의 합성 시트(`examples/ax-agent/workbooks/zeus_power.py`)는 `길드원!C2:C5`에 장비 점수 숫자가 **있다**(데이터 문제 아님).
- 원본 격자는 `binding_screen_read`(058)의 블록에서 그린다. 칸 값은 `binding_cell_value`(056)가 `calc_results`·`calc_inputs`·`binding_labels`에서만 읽는다. `길드원!C`열은 어떤 시트 공식의 입력도 아니라서 셋 다에 없다(D91: 계산이 쓰는 칸만 저장). 그래서 머리글 「장비 점수」(라벨)만 오고 값은 `""`.
- 같은 값은 시트 전투력(046)으로 `rm_character_power`에 **그 칸 주소와 함께** 있다: `store.rosterPower({guildId,userId})` → `characters[]`의 `{value, source:"sheet", sheet_tab, sheet_cell, sheet_column}`.
- 고침(새 SQL 없음): 원본 탭을 열 때 그 값을 `bound.powerCells`로 붙이고, `sheetGrids`가 비어 있는 그 칸에 값을 채운다.

## 건드릴 파일

- `product/face/features/guild/RatioPanel.js` (다시 짠다)
- `product/face/features/guild/client/RatioPreview.js` (미리보기 표시로 다시 짠다)
- `product/face/features/guild/client/RatioApply.js` (`submitLabel` prop 하나만 추가, 동작 그대로)
- 새 `product/face/features/guild/client/RatioMethods.js` (클라이언트: 카드·슬라이더·미리보기 상태)
- 새 `product/face/features/guild/ratio-preview.js` (순수 모듈) + `ratio-preview.test.mjs`
- 새 `product/face/features/guild/ratio.module.css`
- 새 `product/face/features/guild/ratio-panel.test.mjs` (렌더 테스트)
- `product/face/features/guild/view.js` (RatioPanel에 `rows={data.rows}`와 `me` 전달만)
- `product/face/features/guild/sheet-grid.js` + `sheet-grid.test.mjs` (powerCells)
- `product/face/app/g/[guild]/page.js` (원본 탭에서 powerCells 붙이는 블록 하나만)
- `product/face/lib/query.js` (길드 탭 이름 `["ratio", "분배 비율"]` → `["ratio", "분배 방식"]` 한 줄만)
- `product/service/test_face_ratio.py` (바뀐 구조에 맞춰 단언 고치기. 나쁜 경우 단언은 약하게 만들지 않는다)
- 위 변경 때문에 깨지는 기존 테스트 단언(예: `lib/ratio/draft.test.mjs`의 RatioPanel 소스 검사, 탭 이름 「분배 비율」을 찾는 테스트)

## 금지 범위

- `app/globals.css`, `app/layout.js`, `features/bank/*`, `features/home/*`, `features/shell/view.js`·메뉴 파일, 다른 feature 폴더, `components/*`(SourceTabs.js 제외 — 이번에는 고칠 필요 없으면 손대지 않는다).
- `product/service/test_next_face.py`는 길드·분배·원본 테스트 함수가 이 변경으로 깨질 때만 그 함수만.
- SQL(`product/db/**`), `lib/ratio/*.js`(테스트 제외), `lib/data/splits.js`, 라우트, 세션·권한, 계약 파일. 분배 계산을 새로 구현하지 않는다: 미리보기는 `lib/data/splits.js`의 함수를 **그대로 호출**한다.
- 금액은 BigInt 그대로. 나머지는 「길드 잔여」 줄(한 사람에게 몰지 않음).
- 미리보기 금액 입력은 주소에도, POST에도 들어가지 않는다: `name` 속성 없음, `method="get"` 폼 없음, `?budget` 읽지 않음.
- 커밋·푸시·병합·배포 하지 않는다.

## 설계

### 1) 순수 모듈 `features/guild/ratio-preview.js`

```js
import { splitEqual, splitByPower, splitWeightedPools, splitSheetFormula } from "../../lib/data/splits.js";
import { amountsByRatio, METHOD_LABEL } from "../../lib/ratio/shares.js";
import { TEMPLATE_METHOD_LABEL, methodLabel } from "../../lib/ratio/draft.js";
```

- `withRo(word)` 한국어 조사: 끝 글자 받침이 없거나 ㄹ이면 `로`, 아니면 `으로`. `methodSentence(label)` → `` `이 길드는 ${label}${조사} 나눠요` `` (엔빵→「엔빵으로」, 전투력→「전투력으로」, 참여·전투력 비율→「비율로」, 시트 공식→「공식으로」).
- `currentMethod(ratio)` → `{ key, label }`. key는 `"equal_split" | "combat_power" | "sheet_formula"`(템플릿 참여·전투력 비율) `| "sheet"`(시트 기준 시트 공식) `| "custom"`.
  - approved.origin `sheet` → `sheet`/「시트 공식」. approved.origin `template` → approved.method(라벨은 `methodLabel(method, "template", METHOD_LABEL)`). approved 없음 → `ratio.split_default?.method` 중 템플릿 방식, 없으면 `equal_split`.
- `methodCards(start, current)` → 카드 배열 `{ key, label, note, chosen, value }`. note는 짧은 한 줄(한 카드 한 문장, 다른 곳에 같은 문장 반복 금지):
  - 엔빵 「참여한 사람 수로 똑같이」, 전투력 「마지막 전투력에 비례」, 참여·전투력 비율 「두 몫을 섞어요」, 시트 공식 「시트가 정한 공식」.
  - `start.basis === "template"` → 엔빵·전투력·참여·전투력 비율 세 장(`value`는 `ratio_method`로 보낼 `equal_split`/`combat_power`/`sheet_formula`), chosen은 `start.method`.
  - `start.basis` 가 `sheet_approved`·`sheet_server` → 시트 공식 한 장만(chosen, value 없음: 시트가 방식을 정함). 템플릿 카드는 보이지 않는다.
  - 기타 %는 카드가 아니다(보상마다 고름). 접힘 「이 화면이 다루지 않는 것」에 한 줄.
- `previewPeople(rows, { member })` → `{ people: [{ key, label, power, participation }], basis }`.
  - 이 기간 참여자(`attend_n > 0`)를 쓴다(`basis: "period"`). 없으면 명단 전체(`basis: "roster"`), 명단도 없으면 `basis: "none"`, 빈 배열.
  - `participation = attend_n`, `power = row.power ?? null`.
  - 구성원(`member: true`)은 이름을 쓰지 않는다: label `참여자 1`, `참여자 2` …. key도 이름이 아닌 순번. (D96 결: 구성원 화면에 다른 길드원 이름·금액을 엮지 않는다.)
- `weightPair(start)` → 편집 가능한 `group === "weights"` 줄이 정확히 둘이면 `{ a: {key,label,value}, b: {key,label,value} }`(value는 `row.start`), 아니면 `null`. 템플릿은 w1(참여)·w2(전투력).
- `previewSplit({ method, budget, people, pair, sheetRows })` → `{ ok: true, kind: "people"|"pools", rows: [{key,label,amount}], residue }` 또는 `{ ok: false, code, text }`. 금액은 문자열(BigInt.toString()).
  - `equal_split` → `splitEqual(budget, people.length)`
  - `combat_power` → `splitByPower(budget, people.map(p => p.power))`
  - `sheet_formula`(템플릿) → `splitWeightedPools(budget, pair.a.value, pair.b.value, powers)` (a=참여, b=전투력; 역할로 찾을 것: 템플릿 줄 `w1` 참여, `w2` 전투력)
  - `sheet`: 가중치 짝의 역할이 참여·전투력이면 `splitSheetFormula(budget, { w_participation: 참여/100, w_power: 전투력/100 }, people.map(p => ({ participation: p.participation, power: p.power })))`; 아니면 사람별이 아니라 비율 줄별 `amountsByRatio(budget, sheetRows)`(`kind: "pools"`).
  - 함수가 던지면 잡아서 `ok:false`. `missing_power` → 「전투력 기록이 없는 사람이 있어요. 0으로 치지 않고 이 방식으로는 나누지 않아요.」, `participants_required`/`n_required`/빈 people → 「미리 볼 참여자가 없어요.」, 그 밖 → 「이 값으로는 미리 볼 수 없어요.」
  - budget은 `/^\d{1,12}$/`만. 아니면 `ok:false`, 「0 이상의 정수로 적어 주세요.」
- `foldRows(rows, limit = 5)` → `{ shown, rest }`.
- `moneyText(minor)` → `Number(...).toLocaleString("ko-KR")` (BigInt 문자열 그대로 받기; 12자리 이하).

### 2) 클라이언트 `features/guild/client/RatioMethods.js`

`"use client"`. props `{ cards, pair, fields, people, peopleBasis, sheetRows, editable, member, defaultBudget = "10000", initialMethod }`.

- 상태: `method`(카드 고름), `w`(짝의 a 값, b = 100 − a), `budget`(문자열).
- `editable`일 때만:
  - 카드: `<fieldset className={css.methods} id="ratio-methods"><legend>분배 방식</legend>` 안에 카드마다 `<label className={css.method} data-method={key} data-chosen={chosen ? "yes" : "no"}>`, 템플릿이면 `<input type="radio" name="ratio_method" value={value} checked={...} onChange>`, 시트 공식 한 장이면 radio 없이 `data-chosen="yes"`. 카드 안: 굵은 라벨 + note 한 줄.
  - 슬라이더: 고른 방식이 가중치를 쓸 때만(`sheet_formula` 템플릿, 또는 `sheet`이고 `pair`가 있을 때). `<input type="range" id="ratio-weight" name={`pct_${pair.a.key}`} min="0" max="100" step="1" value={w} aria-label={`${pair.a.label} %`}>` + `<input type="hidden" name={`pct_${pair.b.key}`} value={100 - w}>` + 눈에 보이는 `<output>` 「참여 60 · 전투력 40」. 엔빵·전투력을 고르면 슬라이더를 그리지 않는다(그 필드가 안 가도 `readDraftFields`가 받아들인다).
  - 시트 기준에서 짝이 아닌 편집 줄(factors, 셋 이상의 weights)은 지금처럼 `<input type="number" name={`pct_${key}`}>`, 편집 불가 줄은 값 텍스트만. `row.why` 문장은 줄마다 반복하지 말고 `title` 속성이나 생략.
- 미리보기(모든 역할): `<div id="ratio-preview">` 안에 금액 입력 `<label>미리 볼 보상 <input type="text" inputMode="numeric" id="ratio-preview-amount" autoComplete="off">` — **name 없음**. 머리 한 줄 「보상 10,000 · 참여 4명」(basis `roster`면 「이 기간 참여 기록이 없어 명단 N명으로 보여요」, `none`이면 「미리 볼 사람이 없어요」). 결과는 `previewSplit`. 줄은 `<ul id="ratio-preview-rows">`의 `<li data-key>` 이름 · 금액(쉼표), 마지막 `<li>` 「길드 잔여」. 5줄 넘으면 `foldRows` 나머지를 `<details className={css.more}><summary><span className={css.moreOpen}>더 보기 ({rest.length})</span><span className={css.moreClose}>접기</span></summary>…</details>`(내 현황 #125 `features/home/view.js` MoreRows와 같은 모양). `ok:false`면 그 text를 `role="status"`로.
- 미리보기 금액·슬라이더 값은 주소·저장소에 넣지 않는다(`location`, `router`, `fetch` 없음).

`RatioPreview.js`는 RatioMethods가 쓰는 표시 부분(금액 입력 + 줄 목록 + 더 보기)으로 다시 짠다. 기존 bad-case 테스트가 보는 `preventDefault`·`action=`/`method=`/`router`/`location` 없음 규칙을 지킨다. 금액 입력을 감싸는 별도 `<form id="ratio-preview-form" onSubmit={e => e.preventDefault()}>`는 **적용 폼 안에 중첩될 수 없으니** 쓰지 않는다: 대신 Enter가 적용 폼을 보내지 않도록 금액 입력의 `onKeyDown`에서 Enter를 `preventDefault`. 테스트의 `id="ratio-preview-form"` 단언은 `id="ratio-preview"`로 고친다.

### 3) `RatioPanel.js`

```
<div className="ratio-panel" id="ratio-panel">
  <Section title="분배 방식" id="ratio-current" meta="버전 N · YYYY-MM-DD 적용">   // 없으면 meta ""
    <p id="ratio-headline" className={css.headline}>이 길드는 <strong>엔빵</strong>으로 나눠요</p>
    [읽기 전용(승인자·구성원, 또는 총무인데 start 없음)이고 시트 비율 줄이 있으면 기존 ratio-chips 한 줄]
    [staff && draft: 기존 ratio-approve-row 그대로(승인자는 「분배 비율은 총무가 적용해요.」)]
  </Section>
  편집(총무, start.canDraft):
    <RatioApply formId="ratio-new-form" className={css.board} submitLabel="이 방식으로 적용해요" note=...한 줄>
      <div className={css.card} id="ratio-new">  카드 + 슬라이더 + 메모(선택) </div>
      <div className={css.card}> 미리보기 </div>
    </RatioApply>
  읽기 전용: <div className={css.board}><div className={css.card}>미리보기</div></div>  (start가 canDraft=false면 start.reason 한 줄)
  구성원: 기존 「내 분배 결과」 접힘(ratio-results) 그대로
  staff: 기존 「근거와 시트 기본값」 접힘(ratio-evidence) 그대로
  staff && draft: 「적용 전 초안」 접힘(ratio-draft) — 초안이 있을 때만. 「적용 전 초안 없음」「검토 중인 초안이 없어요」 없앤다.
  접힘 하나 <details id="ratio-history" (staff) 또는 id="ratio-notes" (구성원)>
    summary: staff 「이력 N건 · 이 화면이 다루지 않는 것」, 구성원 「이 화면이 다루지 않는 것」
    staff: 이력 표(ratio-history-table) + start.reason
    모두: SCOPE_NOTE, REMAINDER_NOTE, 「기타 %는 보상 등록에서 보상마다 골라요.」
</div>
```

- 없앨 문장(다시 넣지 않는다): 긴 템플릿 섞기 문단(`ratio-template-mix-note`), 「이 비율은 「시트 공식」 방식으로 나누는 기록에만 적용돼요…」, 「다음 보상 초안의 분배 방식이 …먼저 골라져 있어요…」, 「비율을 바꾸려면 고친 뒤 「적용해요」를 눌러요…」와 「비율 고치기」 링크, 「적용 전 초안 없음」, 「검토 중인 초안이 없어요.」, 「금액 미리 보기」 접힘, 「금액을 적으면 지금 비율과 초안 비율의 결과를 나란히 보여요…」, 줄마다 반복되는 `why`.
- 적용 note 한 줄: 템플릿 「적용하면 다음 보상부터 이 방식이 먼저 골라져요.」, 시트 「적용하면 작업 서버가 시트를 다시 계산해요(큰 시트는 1–2분).」
- 구성원 페이지에는 원본 칸 주소(「탭 1 · B2」), 초안, 이력이 없다(지금 규칙 유지).
- `draftStart(ratio)` 호출은 패널에 남긴다(`lib/ratio/draft.test.mjs`가 소스에서 찾는다).
- 「적용 전」 대기 초안이 있으면 지금처럼 카드 폼(start)은 없다.

### 4) `ratio.module.css` (globals.css 토큰만)

- `.board`: 데스크톱(`min-width: 900px`) `display:grid; grid-template-columns: minmax(0,1.2fr) minmax(0,1fr); gap: var(--space-4); align-items: stretch;` → 같은 줄 카드 높이 같음. 그 아래 `.board > .ratio-action-row, .board > .ratio-approve-status { grid-column: 1 / -1 }`. 좁으면 한 열.
- `.card`: `display:flex; flex-direction:column; background: var(--surface); border:1px solid var(--line); border-radius: var(--r-card); padding: var(--space-4); min-width:0;`
- `.methods`: `display:grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; align-items: stretch; border:0; padding:0; margin:0; min-width:0`. `.method`: flex column, 같은 줄 높이 같음, `min-height: var(--touch)`, `[data-chosen="yes"]` 테두리 `var(--accent)`, radio는 시각적으로 숨기되 초점 가능(`:focus-visible` 2px `var(--focus)`는 label `:has(input:focus-visible)`).
- 슬라이더 `width:100%`. 375px에서 아무것도 본문보다 넓지 않다(`min-width:0`, `overflow-wrap:anywhere`, `word-break:keep-all`). 금액은 `font-variant-numeric: tabular-nums`.
- `.more`·`.moreOpen`·`.moreClose`: `features/home/Home.module.css` 201–240줄과 같은 규칙(닫힘이면 카드 맨 아래 `margin-top:auto`, 열리면 「접기」가 맨 아래).

### 5) 원본 보기 `sheet-grid.js` + `page.js`

```js
// sheet-grid.js
// 046: the sheet's power column is stored as rm_character_power with its cell address, not as a calc input (D91), so
// binding_cell_value returns "" there. rosterPower → [{tab, cell, value}] (sheet source only).
export function powerCellsOf(power) { … source === "sheet" && sheet_tab && /^[A-Z]{1,3}[1-9][0-9]*$/.test(sheet_cell) && value != null … }
```

- `sheetGrids(bound, { staff })`: 블록을 다 놓은 뒤, `finish` 전에 `bound.powerCells`의 칸마다: 그 탭의 격자가 이미 있고(새 탭을 만들지 않는다) `grid.approx`가 아니고, 그 칸이 비어 있을 때만 `put(grid, r, c, String(value), "guild/roster")`. 구성원 격자는 `grid.ownRows.has(r)`인 줄만(다른 길드원 줄에 값이 생기면 안 된다, D96). 시트 블록 값이 있으면 그것이 이긴다.
- `page.js`: 기존 「046: 명단 says where each power came from」 블록 바로 아래에, `requested.area === "guild" && requested.tab === "source" && viewer?.userId && typeof store.rosterPower === "function"`일 때 `rosterPower`를 읽어 `bound`가 만들어진 뒤 `bound = { ...bound, powerCells: powerCellsOf(power) }`. 읽기 실패는 무시(격자는 그대로). `bound`를 만드는 코드 아래에 둘 것.

## 완료 조건 — 지금 실패하고 고친 뒤 통과하는 테스트

`product/face/features/guild/ratio-preview.test.mjs` (새):
- `method cards list the guild's options and mark the chosen one` — 템플릿 start(전투력)면 카드 셋, chosen은 전투력 하나; 시트 start면 시트 공식 한 장만, 템플릿 카드 없음.
- `the preview equals the shipped split for the same inputs` — 합성 4명(power 1000/3000/6000/2000, attend_n 2/1/2/1), budget 10000: 엔빵·전투력·참여·전투력 비율(50/50)·시트 공식 각각 `previewSplit` 결과가 `lib/data/splits.js` 함수의 shares·remainder와 같다(테스트 안에서 다시 계산하지 말고 그 함수를 부른다).
- `moving the weight changes the preview` — 참여·전투력 비율 w=50과 w=80의 줄이 다르고, 80은 `splitWeightedPools(10000, 80, 20, …)`와 같다.
- `a missing power is refused, never counted as 0` — 전투력 하나가 null이면 전투력·참여·전투력 비율 모두 `ok:false`, code `missing_power`.
- `a member preview carries no names` — `previewPeople(rows, {member:true})`의 label·key에 합성 이름이 없다.
- `period attendees first, the roster when nobody attended` — basis `period`/`roster`/`none`.
- `the sentence uses the right particle` — 엔빵으로 / 참여·전투력 비율로 / 시트 공식으로.
- `more than five rows fold` — `foldRows` 7줄 → shown 5, rest 2.

`product/face/features/guild/ratio-panel.test.mjs` (새, `renderToStaticMarkup`; `features/assistant/d109.test.mjs`의 jsx-loader 등록 방식을 따른다. 합성 ratio 객체를 직접 만들어 `RatioPanel`을 렌더):
- `operator sees method cards with the chosen one marked and one apply button` — `data-chosen="yes"` 정확히 하나, `name="ratio_method"` radio, 「이 방식으로 적용해요」, `id="ratio-preview"`.
- `approver and member read only` — 승인자·구성원 렌더에 `id="ratio-methods"`, `type="range"`, `name="action" value="apply"`(대기 초안 없음) 없음; 「이 길드는」 문장과 `id="ratio-preview"`는 있음.
- `the repeated sentences are gone` — 위 「없앨 문장」 목록이 어떤 역할 렌더에도 없다; 「적용 전 초안 없음」 없음.
- `a member preview shows no roster names` — 합성 이름을 rows로 넣어도 구성원 HTML에 그 이름이 없다.
- `preview over five rows has 더 보기 (n) at the card bottom` — 7명이면 「더 보기 (2)」, 「접기」.
- `375px: nothing is wider than the screen` — `ratio.module.css`에 `min-width: 0`, `.board` 한 열이 기본이고 두 열은 `@media (min-width: 900px)` 안에만, `.methods`가 `minmax(…, 1fr)` auto-fit, 슬라이더 `width: 100%`. 고정 px 너비(>375) 없음.

`product/face/features/guild/sheet-grid.test.mjs` (추가):
- `numeric cells, including cached formula values, are drawn` — 숫자(0 포함)와 수식 캐시 숫자가 든 블록이 격자에 그 값으로 그려진다.
- `the sheet power fills the empty 장비 점수 cells at their address` — `길드원` 블록(머리글 닉네임·직업·장비 점수, C열 값 `""`) + `powerCells` C2:C5 → 격자 C2..C5에 값. 지금은 빈 칸(실패).
- `powerCells never fill another member's row or a new tab` — 구성원 격자는 own 줄만, 격자 없는 탭은 생기지 않음, approx 격자는 채우지 않음, 시트 값이 있으면 덮지 않음.
- `powerCellsOf keeps sheet sources only`.

기존 테스트: `product/service/test_face_ratio.py`를 새 구조에 맞춘다(id 이름·문장). 나쁜 경우(주소의 금액, 99% 거부, 구성원·승인자 적용 불가, 구성원에게 원본 칸·초안·이력 없음)는 그대로 지킨다.

## 검증 명령 (구현자가 돌리고 결과를 적는다)

```
cd product/face && npm test
cd product/face && npm run build
python3 -m unittest product.service.test_face_ratio
python3 check/check_pr_docs.py
python3 check/relayout.py --check
```

문서(FUNCTIONAL_SPEC·REQUIREMENTS·CHANGELOG·wiki)는 감독자가 쓴다. 구현자는 코드·테스트만.

## 검증 뒤 고칠 것 (1차, 감독자 브라우저·코드 확인 2026-12-03)

`npm test`·`npm run build`·`test_face_ratio`의 분배 검사 8개는 통과했다. 아래만 고친다. 다른 파일·문장은 건드리지 않는다.

1. **읽기 전용 미리보기가 가중치 방식에서 비어 있다.** 승인자·구성원(그리고 start가 없는 총무)은 `start`가 없어 `pair`가 `null`이라, 승인된 판이 템플릿 「참여·전투력 비율」(origin template, method sheet_formula)이면 미리보기가 「이 값으로는 미리 볼 수 없어요.」다(브라우저 g-lords 승인자·구성원에서 확인). 시트 기준 판(역할 participation·power 두 가중치)도 사람별이 아니라 비율 줄별로만 나온다.
   - `ratio-preview.js`에 `approvedPair(approved)`: 승인된 판의 `ratios`에서 `group`이 없거나 `weights`이고 `pct`가 정수인 줄 중 역할(`role`) participation·power가 하나씩 있으면 `{a: 참여, b: 전투력}`(value는 pct), 아니면 `null`. `RatioPanel`은 `weightPair(start) || approvedPair(approved)`를 쓴다(편집 폼의 슬라이더는 지금처럼 start 짝만).
   - 테스트(`ratio-panel.test.mjs`, 지금 실패): 템플릿 가중치 판(참여 100, 전투력 0, 합성 3명, attend_n 0) 승인자·구성원 렌더에 「이 값으로는 미리 볼 수 없어요」가 없고 금액 줄이 `splitWeightedPools(10000, 100, 0, …)` 결과와 같다(함수를 불러서 비교). `ratio-preview.test.mjs`에 `approvedPair` 경우 몇 개.
2. **수식 안 숫자 줄이 키(「c1」)로 보인다.** 편집 폼의 짝이 아닌 줄(`extra`)의 이름은 `RatioPanel`의 `nameOf`와 같은 규칙: `label`이 비면 `pct == null`일 때 「시트 공식 안의 숫자」. 키(`c1`, `r1`, `w1` …)를 화면 글자로 쓰지 않는다. 테스트: 합성 시트 판(빈 label, pct null 줄 포함) 총무 렌더에 `>c1<`가 없고 「시트 공식 안의 숫자」가 있다.
3. **「분배 방식」 반복.** 탭·섹션 제목이 이미 「분배 방식」이다. 카드 묶음 `<legend>`는 화면에서 숨기고(시각적으로만, 스크린리더는 읽음: `ratio.module.css`에 `.srOnly` 같은 클래스) 글자는 그대로 둔다.
4. **머리 문장 아래 여백.** `#ratio-headline`이 섹션 아래 경계에 붙어 있다. `css.headline`에 아래 여백(예: `margin: 0 0 var(--space-3)`)을 준다.
5. **같은 문장 두 번(R239).** 시트에 조정 칸이 없는 길드(start.basis template, 이유 no_rows)에서 `NO_ADJUSTABLE_RATIO_CELLS` 문장이 「이력 · 이 화면이 다루지 않는 것」 접힘(`start.reason`)과 「근거와 시트 기본값」의 `#ratio-sheet-default-empty`에 둘 다 나온다. 패널 전체에서 한 번만: `#ratio-sheet-default-empty`는 그대로 두고, 이력 접힘에서는 `start.reason`에 그 문장이 들어 있으면 `start.reason` 줄을 그리지 않는다. 테스트: 그런 ratio로 총무 렌더 시 문장 개수 1.

검증: `cd product/face && npm test && npm run build`, `python3 -m unittest product.service.test_face_ratio`(분배 검사 8개; 부모 클래스의 내 현황·시트 넣기·채팅 실패 18개는 main에서도 실패하는 것이라 이 작업 밖).
