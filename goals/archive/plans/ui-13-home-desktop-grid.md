# ui-13 내 현황 데스크톱 격자 (2026-12-03)

## 왜

min 2026-12-03: "내 현황 페이지에서 각 레이아웃의 경계 크기가 딱 맞아떨어지지 않아, 이 부분만 수정을 해주세요. 지금은 아주 작은 데이터들만 있지만 데이터들이 늘어날 것을 고려하여서 (5행 이상) 더보기 등의 버튼 및 박스들의 크기 및 배치들을 고려해주세요. 모바일은 이미 괜찮으니까 웹 버젼에서 수정해서 모바일 반응형으로 수정하시면 될 것 같습니다."

지금 `product/face/features/home/view.js`의 `.board`는 왼쪽 열(내 잔액, 이 기간 내역)과 오른쪽 열(열린 입찰, 내 캐릭터, 내 아이템)이 따로 쌓인다(`align-items: start`, 두 열이 각자 grid). 그래서 데스크톱에서 카드 위·아래 경계가 서로 맞지 않고, 오른쪽 열이 왼쪽보다 짧게 끝난다. 내역은 8줄 뒤 「더 보기」, 아이템 목록은 제한이 없다.

## 목표 배치

데스크톱(폭 1024px 이상)은 한 격자에 두 줄이다. 같은 줄의 카드는 위·아래 경계가 정확히 같다.

```
| 내 잔액 (2칸)                 | 내 캐릭터 (1칸)      |   ← 1줄: 같은 높이
| 이 기간 내역 (2칸)            | 열린 입찰 (있을 때)  |   ← 2줄: 왼쪽 카드 높이 = 오른쪽 열 전체 높이
|                               | 내 아이템            |
```

- `.board`를 `grid-template-columns: repeat(3, minmax(0, 1fr))`, `align-items: stretch`의 격자 하나로 바꾸고, 지금의 `.primary`/`.side` 두 묶음 대신 카드를 격자 칸에 직접 놓는다(`grid-column: span 2` 등). 2줄의 오른쪽 칸은 열린 입찰과 내 아이템을 세로로 담는 칸 하나이고, 그 안의 마지막 카드가 남는 높이를 채운다(`display: flex; flex-direction: column`, 마지막 카드 `flex: 1`).
- 모든 카드는 `display: flex; flex-direction: column`. 제목 → 본문 → 바닥줄(「더 보기」) 순서이고 바닥줄은 `margin-top: auto`로 카드 아래에 붙는다. 그래서 줄 수가 달라도 버튼 자리가 카드마다 같은 높이에 온다.
- **5줄 규칙:** 이 기간 내역과 내 아이템은 처음에 5줄만 보인다(`splitVisibleRows(lines, 5)`). 나머지가 있으면 카드 바닥에 「더 보기 (n)」 버튼. 누르면 같은 카드 안에서 나머지가 펼쳐지고 버튼은 「접기」가 된다(`<details>` 그대로 써도 된다. 서버 렌더만으로 동작해야 하고 JS 없이도 열린다). 펼친 목록은 카드 안에서 `max-height`로 자르지 않고 카드가 늘어난다(줄을 넘기지 않는 스크롤 상자는 만들지 않는다).
- 내 아이템 카드는 비어 있어도 항상 보인다: 「아직 낙찰한 아이템이 없어요」. 그래야 2줄 오른쪽 칸이 비지 않는다. 열린 입찰 카드는 지금처럼 열린 입찰이 있을 때만.
- 숫자 줄의 오른쪽 끝(금액)은 카드마다 같은 오른쪽 여백(`var(--space-4)`)에 맞는다.
- 중간 폭(761–1023px): 두 칸 격자. 1줄 내 잔액 | 내 캐릭터, 2줄 이 기간 내역(두 칸 전체), 3줄 열린 입찰 | 내 아이템(열린 입찰이 없으면 내 아이템이 두 칸 전체). 같은 줄은 같은 높이.
- 모바일(760px 이하): 지금 모습 그대로 한 줄 세로 쌓기. 카드 순서는 내 잔액 → 이 기간 내역 → 열린 입찰 → 내 캐릭터 → 내 아이템(지금과 같다). 격자를 바꿔도 DOM 순서가 이 순서를 지키게 하거나, `order`로 맞춘다. 5줄 규칙은 모바일에도 같다.

## 건드릴 파일

- `product/face/features/home/view.js` — 카드 배치, 내 아이템 빈 상태, 내 아이템 5줄 + 더 보기, 내역 5줄.
- `product/face/features/home/Home.module.css` — 격자, 카드 flex, 바닥줄, 중간 폭·모바일 미디어 쿼리.
- `product/face/features/home/home.test.mjs` — 아래 시험 추가.
- 문서: `wiki/sources/docs/FUNCTIONAL_SPEC.md`(내 현황 절에 데스크톱 격자·5줄 규칙 한두 문장), `wiki/sources/docs/REQUIREMENTS.md`(새 R 번호는 main의 가장 큰 번호 다음), `CHANGELOG.md`, `wiki/status.md`, `wiki/versions.md`(지금 표는 그대로), `STATUS.md`, `NEXT.md`.

## 금지

- `app/globals.css`, `app/layout.js`, 다른 `features/*` 파일을 고치지 않는다. 색은 기존 토큰(`--surface`, `--line`, `--space-*`, `--r-card` 등)만 쓴다.
- 데이터·서버·SQL·`face_read`를 바꾸지 않는다. 구성원은 자기 줄만(D96) — 화면이 받는 데이터는 그대로다.
- 새 문구는 위 둘(「더 보기 (n)」/「접기」, 「아직 낙찰한 아이템이 없어요」)만. 설명 문장을 더하지 않는다.
- 이름 말줄임(`text-overflow: ellipsis`, `nowrap`) 금지.
- 읽지 않는다: `var/`, `*.xlsx`, 스크린샷, `.env*`, 토큰.

## 완료 조건 (고치기 전 실패하는 시험, `product/face/features/home/home.test.mjs`)

1. `ledger shows five lines then a more button`: 내역 7줄 데이터 → 처음 보이는 목록에 `data-line` 5개, 「더 보기 (2)」 하나, 접힌 곳에 2개.
2. `items show five then more`: 아이템 6개(낙찰됨) → 5개 + 「더 보기 (1)」.
3. `items card is always present`: 아이템 0개 → `id="my-items"` 카드와 「아직 낙찰한 아이템이 없어요」.
4. `cards sit in one grid in reading order`: `id="my-home"` 안에서 `home-metric-bank`, `home-ledger`(내역 카드에 id 추가), `home-bids`(있을 때), `home-character`, `my-items`의 DOM 순서가 이 순서이고, 이들이 `.board`의 직계 자식이거나 한 칸 묶음(오른쪽 칸) 안에만 있다.
5. `css: desktop grid stretches and footers stick to the bottom`: `Home.module.css`를 읽어 `.board`에 `repeat(3, minmax(0, 1fr))`와 `align-items: stretch`, 카드에 `flex-direction: column`, 바닥줄에 `margin-top: auto`, `@media (max-width: 1023px)`의 두 칸, `@media (max-width: 760px)`의 한 칸이 있는지.
6. 기존 시험 15개 그대로 통과.

그리고:
- `cd product/face && npm test && npm run build` 통과.
- 실제 브라우저(로컬 픽스처 면 `./product/bin/guildops-face` 또는 Next dev)에서 데스크톱 1280px, 1024px, 900px, 375px: 같은 줄 카드의 위·아래 경계가 1px 안에서 같다(브라우저에서 `getBoundingClientRect`로 확인), 375px 가로 스크롤 없음.
- `python3 check/check_pr_docs.py`, `python3 check/relayout.py --check`, `python3 check/docgen.py --write` 뒤 `--check`.

## 검증 뒤 고칠 것 (2026-12-03, 감독 브라우저 확인)

지금 구현은 거의 맞다(1280·1024·900px 경계 0px, 375px 넘침 없음, 시험 20개 통과). 하나만 고친다. 다른 것은 건드리지 않는다.

- **재현:** 1100px에서 이 기간 내역 7줄 + 열린 입찰 1건 + 내 아이템 6개. 오른쪽 칸이 왼쪽 내역 카드보다 길어 내역 카드가 늘어난 상태에서 「더 보기 (2)」를 누르면, 5번째 줄과 펼쳐진 6번째 줄 사이에 빈 공간(약 40–60px)이 생긴다. 원인: `.more`(details 전체)에 `margin-top: auto`가 있어 펼친 줄까지 함께 카드 아래로 밀린다.
- **기대:** 펼친 줄은 5번째 줄 바로 아래에 이어지고, 「접기」 바만 카드 바닥에 붙는다. 닫혀 있을 때 「더 보기」 바는 지금처럼 카드 바닥.
- **방법(예):** 닫힘 `.more:not([open]) { margin-top: auto; }`, 열림 `.more[open] { margin-top: 0; flex: 1; display: flex; flex-direction: column; }`, `.more[open] > summary { order: 1; margin-top: auto; }`. `.more`의 부모(내역·아이템 본문 칸)가 카드 안에서 `flex: 1` 세로 flex여야 한다.
- **시험 추가:** `Home.module.css`에서 `margin-top: auto`가 닫힌 `.more`와 열린 `.more` 안의 summary에만 붙고, 열린 `.more` 자체에는 없는지(`more opens rows right under the fifth`).
- 문서는 CHANGELOG 한 줄만 고친다.

## 검증 뒤 고칠 것 2 (같은 날)

펼쳤을 때 6번째 줄이 다른 줄과 다르게 보인다. 이것만 고친다.
- 열린 `.more`의 `padding-top`을 0으로(닫힘일 때만 `padding-top: var(--space-2)`).
- 펼친 목록의 첫 줄에도 다른 줄과 같은 위 구분선(`border-top: 1px solid var(--line)`)이 있어야 한다. 지금 `.line:first-child { border-top: 0 }` 규칙이 펼친 목록의 첫 줄에도 걸린다.
- 결과: 펼친 뒤 1–7줄의 줄 간격과 구분선이 모두 같다(브라우저에서 5·6번째 줄 사이 간격 = 4·5번째 줄 사이 간격).
- 시험: CSS에서 `.more[open]`의 `padding-top: 0`과 펼친 목록 첫 줄의 구분선 규칙을 확인하는 단언을 `more opens rows right under the fifth`에 더한다. CHANGELOG는 그대로.
