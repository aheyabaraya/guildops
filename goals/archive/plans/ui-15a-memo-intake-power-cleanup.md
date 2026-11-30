# UI-15a · 기타메모 읽기 쉽게, 시트 넣기·전투력 문구 정리
상태: READY FOR LOCAL EXECUTION / 미실행. 기준 브랜치 `feat/ui-redesign-01-10` (작업 트리에 UI-04b, UI-14가 쌓여 있다).

- 마스터: [UI Redesign Master](../ui-redesign-master.md). 관련: UI-07 · [메모](ui-07-memo-and-rules.md), UI-08 · [전투력](ui-08-ai-raid-and-power.md), UI-09 · [시트 가져오기](ui-09-sheet-intake.md).
- 결정(사용자, 2026-11-26): 기타메모가 맥락 없이 항목 이름만 나열돼서 사람이 읽을 수 없다. 시트 넣기와 전투력 화면을 최종으로 정리한다. **쓸데없는 설명·주석 문장은 없앤다.** 다음 플랜(UI-15b)이 입찰을 맡으므로 이 플랜은 입찰 파일을 건드리지 않는다.

## 문제
1. **기타메모.** 실제 데이터 모드에서 메모는 시트 한 칸의 글자(예: `이름 3`, `11.24 …`, `13:20 …`)가 줄 하나씩, 446줄이 날짜·출처 없이 제목만 나열된다. `product/face/lib/data/live-payload.js`의 메모 변환이 `title`과 공개 범위만 남기고 날짜·시트 이름을 버린다(`product/face/lib/model.js`의 `memos`도 `title`만 담는다). 사람은 이 줄이 어느 시트의 언제 줄인지 알 수 없다.
2. **시트 넣기·전투력.** 단계 표시, 제목 설명, 안내 문장이 겹쳐서 화면이 말이 많다.

## 작업 A — 기타메모
- 각 메모 줄에 **날짜(있으면)와 출처 시트 이름**을 보여 준다. `product/service/frame_view.py`의 `_line(row)`와 `product/face/lib/model.js`에서 이미 쓰는 `day`·`sheet`를 `memos`에 싣고(`title`, `day`, `sheet`), `live-payload.js`가 `notes[]`에 `date`, `source`로 넘긴다. **금액은 싣지 않는다**(메모는 금액 효과 없음. 기존 `금액은 없어요`와 `test_*memo*`의 금액 없음 단언 유지).
- **시트별로 묶는다.** 같은 시트의 메모는 한 묶음(제목 = 시트 이름 + 줄 수). 묶음 안은 날짜 내림차순. 묶음마다 처음 **5줄**만 보이고 나머지는 `<details><summary>더 보기 (N)</summary>`로 접는다(JS 없이 동작). 시트 이름이 없으면 `출처 없음` 묶음.
- 제목이 비어 있거나 내부 ID처럼 생긴 값(영문·숫자·하이픈만으로 된 8자 이상 토큰, UUID)이면 그 글자를 그대로 보이지 않고 `이름 없는 줄`로 쓴다. 판정은 `product/face/lib/display.js`의 순수 함수 `memoTitle(value)`로 두고 `display.test.mjs`에 테스트를 추가한다(한글 문장, 숫자·시간 섞인 글, ID 모양, 빈 값).
- 줄 하나는 `제목 · 날짜`와 작은 글씨 `시트 이름`. 한 줄이 길면 말줄임이 아니라 두 줄까지 줄바꿈.
- 공개/운영진 구분은 유지(역할별로 운영진 메모가 구성원에게 안 보이는 기존 테스트 유지). 구성원 홈에 은행 시트 닉네임이 새지 않는 기존 규칙 유지.
- `검토` 카드의 제목 설명 `출처만 보여 줘요`, `메모 공개 범위` 같은 보조 문구는 지운다. 제목 옆 보조 문구는 두지 않는다.

## 작업 B — 시트 넣기·전투력 문구 정리
공통 규칙(이 두 화면에만 적용):
- `PageHeader`의 `description`은 **한 문장, 20자 안팎**. 단계 표시(`StepIndicator`)가 이미 말하는 내용을 되풀이하는 문장, 사진을 저장하지 않는다는 반복 안내, "~해요. ~해요." 식 두 번째 문장은 지운다.
- 상태·오류·결과 문구(예: 읽기 꺼짐, 확인 필요, 미배치 N개, 확정 결과)는 **남긴다.** 규칙을 설명하는 문장만 지운다.
- 버튼·탭·라벨 이름은 바꾸지 않는다. 기능은 바꾸지 않는다.
- 전투력 화면에서 `아직 연결 전`은 그대로 둔다(0으로 바꾸지 않는다).
대상 파일: `product/face/components/IntakeScreen.js`, `product/face/components/SourceTabs.js`, `product/face/features/intake/*`, `product/face/features/staff/view.js`의 `PowerArea`, 두 화면의 CSS(`IntakeScreen.module.css`, `globals.css`의 `.power-area`/`.intake-area`). 보탐 위저드(`RaidArea`, UI-14)와 입찰은 건드리지 않는다.
- 지울 문구의 기준을 보고서에 표로 적는다(파일, 지운 문장, 지운 이유).

## 완료 조건 (DoD)
새 테스트는 나쁜 경우를 실패시켜야 한다.
- `test_ui_memo_rows_show_source_and_date` — 합성 메모 줄이 날짜와 시트 이름을 같이 보여 준다. 제목만 나열되면 실패한다.
- `test_ui_memo_grouped_by_sheet_and_folded` — 한 시트에 6줄이 넘으면 5줄만 보이고 나머지는 `더 보기 (N)` 안에 있다. 다른 시트 줄이 한 묶음에 섞이면 실패한다.
- `test_ui_memo_id_like_title_not_shown` — ID처럼 생긴 제목은 화면에 그대로 나오지 않고 `이름 없는 줄`이다.
- `test_ui_memo_no_amount_and_staff_hidden` — 메모에 금액이 없고, 구성원에게 운영진 메모가 없다.
- `test_ui_power_intake_copy_trimmed` — 전투력·시트 넣기 화면에서 지운 설명 문장이 사라졌고, 상태·오류 문구와 `아직 연결 전`은 남아 있다.
- JS: `display.test.mjs`에 `memoTitle` 테스트.
- 기존 모든 테스트 통과: `python3 -m unittest product.service.test_next_face product.service.test_face_bids`, `product.service.test_frame_view`, `cd face && npm run test`, `npm run build`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`. **문구만 확인하던 기존 단언**은 지운 문장을 더 확인하지 않아도 된다(어떤 줄을 바꿨는지 보고). 금액·권한·기능 단언은 한 줄도 약하게 만들지 않는다.
- 브라우저 시각 확인은 감독자(사람)가 한다.

## 금지 범위
- 입찰·보탐 위저드·홈·길드관리·은행관리 화면, 금액 계산, 권한, DB·SQL·RLS, 모델 호출 계약, 매핑 계약, `VERSION`.
- 실제 워크북·`var/`·스크린샷·`.env`·토큰을 읽지 않는다. **실제 이름·메모 내용을 코드·테스트·문서에 넣지 않는다.** 합성 값만.
- 문서 갱신, commit, push, 배포. 문서는 감독자가 맞춘다.

## 완료 보고
변경 파일, 실행한 명령과 결과, 바꾼 기존 단언의 줄과 이유, 지운 문구 표, 새 gap.
