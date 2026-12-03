# ui-20 은행 화면 남은 것: 천 단위 쉼표, 시트 조각 카드 (2026-12-03)

## 왜

UI 정비 2차(#126–#131) 뒤 운영 샘플 길드 `/try` 총무 › 은행관리 › 길드 은행에서 감독이 본 것:

1. 금액에 천 단위 쉼표가 없다: 「41950」, 「42000」, 표의 「12000」, 「30000」. D110(§4.4)은 모든 금액을 쉼표로 쓴다. 원인: `lib/display.js`의 `figureMinor`가 `String(value)`만 한다. `features/bank/view.js`, `features/bank/personal.js`, `lib/bank-display.js`, `features/bank/client/BankTable.js`, `features/assistant/member-answer.js`가 이것이나 날 숫자를 쓴다.
2. 표 아래 「분배 · 시트 결과」 조각 카드가 아직 나온다. 개선안 P0-3(`goals/ui-ux-redesign-2026-12-03.md` §3.10, §5)은 시트 결과를 원본 보기 격자로만 보이게 한다. 1차(#124)는 길드관리 화면만 막았다: `features/shell/BoundSheets.js`의 `sheetCardsShown(screen)`이 `guild`·`guild/*`에서만 false다.

## 할 일

- `figureMinor`를 `formatNumber`와 같은 결과(쉼표, 음수는 `−`, null/undefined는 「—」)로 바꾼다. 금액을 날 숫자로 그리는 은행 화면 칸(카드 값, 표 금액 칸, 개인 은행 줄, 상세 패널)은 모두 `formatNumber`/`formatSigned`를 쓴다. 날짜·주 범위·id는 바꾸지 않는다. CSV 내려받기 값은 날 숫자 그대로(사람이 아닌 프로그램용).
- 시트 조각 카드(`BoundSheets`)는 어느 화면 아래에도 그리지 않는다. 시트 근거는 원본 보기 격자(`components/SourceTabs.js`)에서만 본다. 은행 화면의 분배·판매 카드 머리에는 길드관리 화면처럼 「원본에서 보기」 링크(원본 보기 탭의 해당 시트로)를 둔다 — 그 탭에 묶인 블록이 있을 때만.
- 구성원 범위 안내(`memberNote`, D96: "내 줄만 보여요"/"캐릭터가 연결되지 않았어요")가 조각 카드와 함께 사라지면 안 된다. 그 문장이 필요한 화면(구성원의 은행)에서는 카드 없이 한 줄로 남긴다.

## 건드릴 파일

`product/face/lib/display.js`, `lib/bank-display.js`, `features/bank/view.js`, `features/bank/personal.js`, `features/bank/client/BankTable.js`, `features/assistant/member-answer.js`(금액 문장의 숫자만), `features/shell/BoundSheets.js`, `features/shell/view.js`(BoundSheets 호출부만), 각 시험 파일(`lib/number-format.test.mjs`, `features/bank/bank.test.mjs`, BoundSheets 시험), `product/service/test_next_face.py`(이 변경으로 깨지는 단언만 새 화면에 맞춘다. 개인정보·숨김 단언은 지우지 않는다).

문서: `wiki/sources/docs/FUNCTIONAL_SPEC.md`(은행·시트 결과 절 한두 문장), `wiki/sources/docs/REQUIREMENTS.md`(새 R 번호는 main의 가장 큰 번호 다음), `CHANGELOG.md`, `wiki/status.md`, `wiki/versions.md`(지금 표 그대로), `STATUS.md`, `NEXT.md`.

## 금지

- 서버·SQL·`face_read`·CSV 값 변경 금지. 색은 기존 토큰만. `app/globals.css`·`layout.js` 금지.
- 다른 화면 배치 변경 금지(이 두 가지만).
- 읽지 않는다: `var/`, `*.xlsx`, 스크린샷, `.env*`, 토큰.

## 완료 조건 (고치기 전 실패하는 시험)

1. `figureMinor(41950) === "41,950"`, `figureMinor(-50) === "−50"`, `figureMinor(0) === "0"`, `figureMinor(null) === "—"`.
2. 은행 길드 탭 렌더(픽스처)에 `41950`처럼 쉼표 없는 4자리 이상 금액이 없다(쉼표 있는 형태만).
3. 은행·내 현황·기타메모·입찰 화면 HTML에 시트 조각 카드(`BoundSheets`의 표지 class/id)가 없다. 원본 보기 탭에는 격자가 그대로 있다.
4. 구성원 은행에 범위 안내 한 줄이 있고 다른 구성원 이름은 없다.
5. 기존 `npm test`, `python3 -m unittest product.service.test_next_face` 0 실패.

그리고 `cd product/face && npm test && npm run build`, `python3 check/check_pr_docs.py`, `python3 check/relayout.py --check`, `python3 check/docgen.py --write` 뒤 `--check`.
