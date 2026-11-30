# UI-04b · 내 현황 묶음 배치 (스크롤 줄이기)
상태: READY FOR LOCAL EXECUTION / 미실행. 기준 브랜치 `feat/ui-redesign-01-10` (PR #17).

- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 이전: UI-04 · [내 현황·모바일 홈](ui-04-home-dashboard.md). 이 플랜은 UI-04의 배치를 바꾼다.
- 결정(사용자, 2026-11-26): 홈은 **3열 묶음**(은행 | 참여 | 입찰). 모바일은 상단 탭으로 한 묶음씩. 적용 범위는 **내 현황만**. 다른 화면은 이 플랜이 건드리지 않는다.

## 문제
- 지금 홈은 위에 지표 카드 3개, 아래에 목록 카드 3개(최근 참여, 내 아이템·입찰, 내 은행 내역)로 따로 놓여 있다. 은행 내역은 전체 폭 카드가 맨 아래라서 스크롤을 내려야 보인다.
- 지표(예: 기간 내 참여 3회)와 그 목록(최근 참여)이 떨어져 있어서 같이 읽히지 않는다.

## 목표
1. 지표와 그 목록을 **한 묶음(카드)** 으로 합친다. 묶음은 셋이다.
   - **은행:** 내 은행(지금 잔액), 기간 내 몫 + 내 은행 내역 목록(`#my-bank`)
   - **참여:** 기간 내 참여 + 최근 참여 목록(`#my-raids`, 줄마다 AskRow)
   - **입찰:** 진행 중 입찰 + `입찰해요` 링크 + 내 아이템·입찰 목록(`#my-items`)
2. 데스크톱(1440×900)에서 전투력 줄, 세 묶음의 지표와 각 목록의 첫 줄들이 **스크롤 없이 한 화면에** 들어온다.
3. 모바일(≤ 기존 모바일 breakpoint, 375px 포함)은 묶음 선택 탭(은행 / 참여 / 입찰)으로 **한 묶음씩** 보인다. 탭 라벨에 그 묶음의 핵심 수치를 함께 적는다(예: `참여 3회`, `입찰 2건`, `은행 120`). 수치는 기존 `chipValue`/`chipCount`와 같은 값이다.

## 변경 범위
- `product/face/features/home/view.js` — 묶음 구조로 재배치. 서버 컴포넌트를 유지한다.
- `product/face/features/home/client/HomeGroupTabs.js` (신규, `"use client"`) — 모바일 탭만. 상태는 활성 묶음 하나. 세 묶음의 HTML은 항상 모두 렌더한다(서버 렌더 결과에 세 목록이 다 있어야 한다). 비활성 묶음 숨김은 CSS(`display:none`)로만 하고 모바일 폭에서만 적용한다.
- `product/face/lib/home-groups.js` (신규) — 순수 함수 `splitVisibleRows(rows, limit = 5)`는 `{ visible, rest }`를 돌려준다. `limit` 이하면 `rest`는 빈 배열.
- `product/face/lib/home-groups.test.mjs` (신규) — 위 함수 테스트(0줄, limit 이하, 초과, 원본 배열 불변).
- `product/face/app/globals.css` — `.home-activity*` 규칙을 새 묶음 규칙으로 바꾼다. 쓰지 않는 규칙은 지운다. 라이트·다크 토큰만 쓴다(하드코딩 색 금지).
- `product/service/test_next_face.py` — 새 단언 추가. 기존 단언은 지우거나 약하게 만들지 않는다(아래 "기존 테스트와 ID").

## 배치 규칙
- 목록은 기본 **5줄**만 보인다. 더 있으면 같은 묶음 안에서 `<details><summary>더 보기 (N)</summary>…</details>`로 나머지를 접는다. JS 없이 동작해야 한다. `summary`는 터치 높이 이상.
- 데스크톱 ≥ 1100px: 세 묶음 3열 동등 폭(`minmax(0, 1fr)`), 간격 16px, 높이는 내용에 맞추되 한 줄 높이를 36px 안팎으로 줄여 한 화면에 넣는다.
- 중간 폭(모바일 breakpoint 초과 ~ 1099px): 2열, 은행 묶음이 위에서 전체 폭, 참여·입찰이 그 아래 나란히.
- 모바일: 탭(`role="tablist"`, 각 탭 `role="tab"`, `aria-selected`, `aria-controls`)과 패널(`role="tabpanel"`). 좌우 화살표 키로 탭 이동, 탭 높이 ≥ 기존 `--touch`. 기본 활성은 은행. 데스크톱·중간 폭에서는 탭 줄이 보이지 않는다(CSS).
- 모바일에서 질문 버튼(`#chat-launcher`)이 마지막 줄을 덮지 않도록 홈 하단 여백을 둔다. 375px에서 body 가로 스크롤 없음.
- 각 묶음 제목 옆의 보조 문구(예: `왜 이 숫자예요? 줄을 눌러요`)는 참여 묶음에만 둔다.
- 화면 문구는 지금 것을 그대로 쓴다: `내 현황`, `내 은행`, `지금 잔액`, `기간 내 몫`, `이 기간 반영 합`, `기간 내 참여`, `진행 중 입찰`, `입찰해요`, `최근 참여`, `내 아이템·입찰`, `내 은행 내역`, 빈 상태 문구 3개. 새 문구는 탭 라벨과 `더 보기 (N)`만 추가한다.

## 기존 테스트와 ID (바꾸지 않는다)
- 유지할 ID: `combat`, `my-chips`, `my-raids`, `my-items`, `my-bank`. 유지할 하위 값: `내 은행`, `기간 내 몫`, `기간 내 참여`, `진행 중 입찰`, 합성 값 `33`, `120`.
- `#my-chips`는 지표 묶음을 감싸는 요소로 유지한다. 3열 묶음 전체를 감싸게 하면 기간 테스트의 `assertNotIn("100", chunk(my-chips))`가 은행 내역 줄에 걸릴 수 있다. 그렇다면 `#my-chips`는 **세 묶음의 지표 부분만** 감싸게 두지 말고, 다음 방식을 쓴다.
  1. 먼저 `#my-chips`를 3열 묶음 전체 래퍼로 두고 기존 테스트를 그대로 실행한다.
  2. `100` 단언만 은행 내역 줄 때문에 실패하면, 그 두 줄(1d·7d)을 지표 전용 새 ID(`home-metric-bank`, `home-metric-attend`, `home-metric-bids`)의 합친 chunk로 옮긴다. 기대값은 같다. 어떤 줄을 옮겼는지 완료 보고에 적는다.
  3. 그 외 기존 단언은 한 줄도 바꾸지 않는다.
- `AskRow`, `StatusLabel`, `EmptyState`, `MetricCard`의 동작은 바꾸지 않는다.

## 완료 조건 (DoD)
- 신규 테스트(나쁜 경우를 실패시켜야 한다):
  - `test_ui_home_groups_bundle_metric_and_list` — 멤버 홈 HTML에서 묶음 3개가 있고, 각 묶음 안에 그 지표 라벨과 그 목록 ID(`my-bank`/`my-raids`/`my-items`)가 같이 있다. 한 묶음의 목록이 다른 묶음에 들어 있으면 실패한다.
  - `test_ui_home_tabs_present_and_all_groups_rendered` — 탭리스트·탭 3개·`aria-controls`가 있고, 세 묶음이 모두 서버 렌더에 있다.
  - `test_ui_home_member_safe_unchanged` — 새 배치에서도 기존 `_assert_member_safe`가 통과하고 원장 금액 폼이 없다.
  - JS: `home-groups.test.mjs` (`cd face && npm run test`).
- 기존 `product.service.test_next_face`, `product.service.test_face_bids`, `npm run test`, `npm run build`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`가 통과한다.
- 브라우저 시각 확인(1440, 1024, 375 × 라이트·다크)은 **감독자(사람)가 한다.** Grok은 캡처하지 않는다.

## 금지 범위
- `product/face/lib/query.js`의 role/area/tab/period 계약, 서버 데이터 읽기(`faceRead`), 권한, 금액 계산, DB, RLS, 모델 계약, `VERSION`.
- 홈 이외 화면(길드관리·은행관리·입찰·메모 등)과 그 CSS 규칙. 공유 규칙(`.card`, `.row`)을 바꿔야 하면 `.home-` 범위 선택자로 덮는다.
- 새 API, 가짜 버튼, 쿼리 파라미터 추가. 활성 탭은 화면 상태일 뿐 URL에 싣지 않는다.
- 실제 워크북, `var/`, 스크린샷, `.env`, 토큰을 읽지 않는다. 합성 값만 쓴다.
- 문서 갱신, commit, push, 배포. 문서는 감독자가 같은 PR에서 맞춘다.

## 완료 보고
변경 파일, 실제 실행한 명령과 결과(통과/실패 개수), 옮긴 기존 단언이 있으면 그 줄, 새로 생긴 gap을 적는다.
