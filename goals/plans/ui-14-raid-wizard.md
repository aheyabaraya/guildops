# UI-14 · 보탐 기록 단계형 입력 (사진 → 정리 → 값 → 초안)
상태: READY FOR LOCAL EXECUTION / 미실행. 기준 브랜치 `feat/ui-redesign-01-10` (PR #17 위에 쌓는다).

- 마스터: [UI Redesign Master](../ui-redesign-master.md). 이전: UI-08 · [AI 보탐 기록·전투력](ui-08-ai-raid-and-power.md)
- 결정(사용자, 2026-11-26): 총무는 **사진만 올리면** 정리된 결과를 바로 보고, **아이템 등급·내판가**만 적으면 분배 초안이 나온다. 단계는 한 번에 하나만 보인다. **참여/아이템 구분은 AI가 아니라 사람이 토글로 고른다.** 백엔드 기능(보스 이름, 비율, 분배 방식 폼)은 기본 화면에서 숨긴다.
- 적용 범위: `area=raid` 화면. 전투력 화면(`area=power`)과 다른 화면은 이 플랜이 건드리지 않는다.

## 문제 (지금 코드 기준)
- `RaidArea`(`product/face/features/staff/view.js`)에 사진 박스 둘(참여 사진, 아이템 사진), 그 아래 수동 폼(보스·내판가·분배 방식·비율·참석 체크박스)이 한 화면에 모두 있다. 스크롤이 길고 박스가 많아 헷갈린다.
- 사진을 올리면 `POST /g/[guild]/screenshot`이 **별도 HTML 확인 페이지**(`lib/screenshot/html.js`)를 돌려주고, 확인하면 `POST /g/[guild]/screenshot/confirm`이 사진 종류 하나당 `recordAttendance` 한 번을 부른다(`lib/screenshot/confirm.js`). 참여 사진과 아이템 사진이 **서로 다른 초안**이 되어 참여자와 아이템이 한 번에 분배되지 않는다.

## 목표 흐름
한 페이지, 한 번에 한 단계(위의 `StepIndicator`가 현재 단계를 표시).

1. **사진** — 큰 업로드 칸 **하나**. 그 위에 토글 `참여 명단 | 아이템`(세그먼트, `role="radiogroup"`, 기본 `참여 명단`). 토글 값이 서버로 가는 `kind_hint`(`participation` | `loot`)다. 사진은 최대 3장(기존 한도). 올리면 바로 읽는다. 읽은 결과는 칩으로 쌓인다: `참여 사진 1장 · 12명`, `아이템 사진 1장 · 3개`. 참여와 아이템을 모두 올릴 수 있고 순서는 상관없다. 읽을 결과가 하나라도 있으면 `다음`이 켜진다.
2. **정리 결과** — AI가 읽은 줄을 두 묶음으로 보여 준다. 참여자: 이름(명단 선택, 모르면 `확인 필요` 표시), 포함 체크. 아이템: 이름, 등급 선택, 분류 선택. 줄 추가·삭제가 가능하다. 사진 읽기가 꺼진 배포(`readDisabled`)면 빈 목록과 `줄 추가`만 보이고 안내 문구를 둔다(기존 `screenshot-disabled` 문구 의미 유지).
3. **값 입력** — 아이템마다 **내판가** 입력만 보인다. 분배 방식은 길드 기본값을 쓰고 숨긴다(`분배 방식 바꾸기`를 펼쳤을 때만 선택과 비율 입력이 보인다). 버튼 `분배 초안 만들기`.
4. **결과** — 제출하면 서버가 초안을 만들고 기존 `area=raid&notice=draft-preview`로 돌아온다. 이 화면은 `StepIndicator` 4단계 현재, 기존 `#split-preview`(`계산됨 · 승인 전`), `#draft-note`, 그리고 `다른 승인자가 승인하면 은행에 반영돼요` 안내를 보여 준다. 새 사진 올리기 링크도 둔다.

기존 수동 폼(`#tonight`)은 `<details id="tonight-manual">`의 `사진 없이 직접 적기` 안으로 옮긴다. 모든 기존 이름·ID·`participant` 체크박스·`split-preview`·`draft-note`를 그대로 유지한다.

## 변경 범위
- `product/face/features/staff/view.js` — `RaidArea`가 단계형 위저드를 그린다. 서버 컴포넌트를 유지하고 상호작용만 클라이언트 컴포넌트에 둔다.
- `product/face/features/staff/client/RaidWizard.js` (신규, `"use client"`) — 1~3단계. 사진은 `POST /g/${guild}/screenshot?format=json`을 `fetch`(FormData)로 보낸다. **서버 읽기 응답은 기존 JSON 모드를 그대로 쓴다.** 이미지는 업로드하는 순간 외에 어디에도 저장·미리보기하지 않는다(D61).
- `product/face/lib/raid-wizard.js` (신규) — 순수 함수. `mergeReads(state, kind, response)`, `canAdvance(step, state)`, `toConfirmFields(state)`(서버에 보낼 폼 필드 구성), 그리고 모르는 이름 표시 판정. 클라이언트에서 금액을 계산하지 않는다.
- `product/face/lib/raid-wizard.test.mjs` (신규).
- `product/face/lib/screenshot/confirm.js` + `product/face/app/g/[guild]/screenshot/confirm/route.js` — 새 `kind=raid`(합본) 처리를 **추가**한다. 각 행에 `row_kind`(`participation` | `loot`)가 있고, 한 번의 `recordAttendance`에 `participants`(참여 행)와 `loot`(아이템 행)과 `saleMinor`(아이템 행 `sale_minor`의 합, 기존 `saleOf` 규칙)를 같이 넘긴다. 기존 `participation`·`loot`·`combat_power` 처리는 한 줄도 바꾸지 않는다. 성공하면 HTML이 아니라 `redirectFace`로 `area=raid&notice=draft-preview`로 돌려보낸다(기존 `tonight` 라우트와 같다). 쓰기 게이트(`gateWrite`, operator만), CSRF, 업로드 한도는 그대로.
- `product/face/app/globals.css` — `.raid-wizard*` 규칙을 `.raid-area` 범위로만 추가. 라이트·다크 토큰만 쓴다.
- `product/face/lib/data/*` — **읽기만 한다**(스토어 `recordAttendance`의 인자 모양 확인). 바꾸지 않는다.
- `product/service/test_next_face.py`, 필요하면 `product/face/lib/screenshot/*.test.mjs` — 새 테스트.

## 레이아웃 규칙
- 데스크톱 1440×900에서 각 단계가 **스크롤 없이** 한 화면에 들어온다(줄이 8개 이하일 때). 그보다 많으면 목록 영역만 내부 스크롤(`max-height`)하고, 단계 표시와 아래쪽 주 버튼(`다음`/`분배 초안 만들기`)은 보이는 곳에 고정한다.
- 1단계 업로드 칸은 크다(최소 높이 약 40vh, 모바일 약 30vh). 터치 높이 `--touch` 이상. 키보드로 토글(화살표)과 업로드 칸(Enter/Space로 파일 선택)에 닿는다.
- 375px에서 body 가로 스크롤 없음. 질문 버튼(`#chat-launcher`)이 주 버튼을 덮지 않는다(주 버튼은 질문 버튼 위로 여백을 둔다).
- 단계를 되돌아가는 `이전` 버튼. 되돌아가도 읽은 결과와 입력한 값은 유지된다(페이지 안 상태).
- 화면 문구는 쉬운 말로: `사진 올리기`, `정리 결과`, `내판가`, `분배 초안 만들기`, `계산됨 · 승인 전`. 백엔드 용어(`recordAttendance`, `kind_hint`, `loot`)는 화면에 나오지 않는다.

## 지켜야 할 규칙 (AGENTS.md)
- AI 출력은 제안이다. 읽은 줄은 사람이 확인한 것만 보낸다. 모르는 사람은 `확인 필요`로 남기고 만들어 내지 않는다. 확인되지 않은 아이템 등급은 기존처럼 `unresolved` 상태로 기록된다(동작 변경 금지).
- 금액 계산·분배·잔여는 서버의 결정론적 코드다. 클라이언트는 입력 값을 보낼 뿐이다. 분배 미리보기는 제출 뒤 서버 결과(`#split-preview`)로만 보여 준다. 입력하는 동안의 실시간 미리보기는 만들지 않는다.
- 초안은 은행에 넣지 않는다. 작성자와 다른 승인자가 승인해야 한다(`ApproveArea` 규칙 그대로).
- 사진은 저장하지 않는다. 사진 안의 실제 이름·금액을 코드·테스트·문서에 넣지 않는다. 테스트는 합성 값(`fakeReadResult` 계열)만.

## 완료 조건 (DoD)
새 테스트는 나쁜 경우를 실패시켜야 한다.
- `test_ui_raid_wizard_single_drop_and_toggle` — 총무 보탐 화면에 파일 입력이 **하나**, 토글 라디오 `참여 명단`/`아이템` 둘, 기본 선택 `참여 명단`. 옛 `참여 사진`·`아이템 사진` 두 박스 제목이 없다. `#tonight`는 `#tonight-manual` 안에 있고 기존 `participant` 체크박스·`split_method` 이름이 그대로다.
- `test_ui_raid_wizard_steps_and_hidden_backend_fields` — 기본 화면(첫 단계)에 `보스`, `비율`, `분배 방식` 입력이 **보이는 영역에 없다**(`details` 닫힘 안에만).
- `test_ui_raid_combined_confirm_makes_one_draft` — 합본 확인 POST 한 번으로 초안이 **하나** 생기고, 그 초안의 크레딧 줄 수가 참여자 수와 같고 합계가 아이템 내판가 합과 맞다(합성 값). 같은 사진 종류 둘이 서로 다른 초안이 되면 실패한다.
- `test_ui_raid_combined_confirm_member_refused` — 구성원·승인자 역할은 합본 확인 POST가 거절된다.
- `test_ui_raid_combined_confirm_unknown_name_not_invented` — 명단에 없는 이름 줄은 참여자로 넣지 않고 건너뛴다. 새 인물이 생기지 않는다.
- `test_ui_raid_combined_keeps_legacy_confirm` — 기존 `kind=participation`·`loot`·`combat_power` 확인이 예전과 같이 동작한다.
- JS: `raid-wizard.test.mjs`(읽은 결과 병합, 같은 종류 재업로드 누적, `canAdvance`, `toConfirmFields`가 `row_kind`와 `sale_minor`를 올바로 싣는지, 비어 있는 경우).
- 기존 모든 테스트 통과: `python3 -m unittest product.service.test_next_face product.service.test_face_bids`, `cd face && npm run test`, `npm run build`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`. 기존 단언을 지우거나 약하게 만들지 않는다. 옛 박스 구조를 확인하던 단언은 새 구조로 **같은 사실을 확인하게** 바꾸고 어떤 줄을 바꿨는지 보고한다.
- 브라우저 시각 확인(1440, 1024, 375 × 라이트·다크)은 감독자(사람)가 한다. Grok은 캡처하지 않는다.

## 금지 범위
- 금액 계산·분배 함수(`product/face/lib/data/splits.js`), 승인 규칙, DB·SQL·RLS, 세션·권한, 모델 호출 계약, 게임 프로필, `VERSION`.
- 전투력 화면(`area=power`)과 그 확인 흐름, 홈·길드관리·은행관리·입찰·메모 화면.
- 새 테이블, 새 외부 API, 사진 저장·미리보기 저장, URL 쿼리 계약(`role/area/tab/period`) 변경. 단계는 페이지 안 상태이고 URL에 싣지 않는다.
- 실제 워크북, `var/`, 스크린샷, `.env`, 토큰을 읽지 않는다. 합성 값만 쓴다.
- 문서 갱신, commit, push, 배포. 문서는 감독자가 같은 PR에서 맞춘다.

## 완료 보고
변경 파일, 실제 실행한 명령과 결과(통과/실패 개수), 바꾼 기존 단언의 줄과 이유, 새로 생긴 gap(예: 입력 중 실시간 미리보기 없음)을 적는다.
