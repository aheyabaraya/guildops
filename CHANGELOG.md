# GuildOps changelog

## 2026-12-23 — 테스트 · 시연 영상 7편

- 합성 데이터로 녹화한 영상 7편과 순서 안내를 `examples/demo-videos/`에 두고 `README.md`에서 연결했다. 코드, SQL, 계약 버전은 그대로다.

## 2026-12-21 — Supabase CLI 설정 `[inbucket]` → `[local_smtp]`, DB 점검 기록

- CLI 3.x가 옛 키를 거부해 `db lint`가 멈췄다(`DbConfigLoadError`). `product/db/supabase/config.toml`은 git에 없는 로컬 파일이라 이 맥에서 고쳤고, 다른 맥에서는 같은 한 줄(`[inbucket]` → `[local_smtp]`)을 고친다. 운영 DB 점검 결과와 남은 것(인덱스 없는 외래키 52, 옛 `redeem_invite`)은 `NEXT.md` 작은 남은 일.

## 2026-12-19 — 역할별 AI 대화: 조회해서 답하기, 역할별 규칙과 한도 (플랜 24, D111 제안)

- 진단(운영 `/try`): 구성원 AI는 모델 없이 정규식으로 답했고, 총무·승인자 AI는 Anthropic API로 답하지만 시트 접수 상태만 알았다.
- 새 역할 팩 `ax-agent/feature-context/features/role-assistant/`(`role-assistant-norms-v1`): 역할마다 볼 수 있는 화면, 주제 밖·욕설은 「관련된 내용이 아니라 답할 수 없어요.」, 숫자는 조회 결과에서만, 동작(승인·반영·출금·병합) 하지 않음.
- 작업 서버 `POST /assistant/step`·`GET /assistant/info`(`jobserver/assistant.py`): 모델이 `[[조회: …]]`를 쓰면 면이 그 세션으로 `face_read`를 읽어(N주 전은 `p_today`) 다음 step에 붙임, 최대 3 step. 하루 질문 구성원 10·승인자 20·총무 30, 질문 300·1,000·4,000자.
- 면: `/g/<길드>/chat`이 세 역할 SSE(「확인해볼게요.」+ 조회 라벨 → 답), 승인자 창은 구성원과 같은 한 줄 창, 총무 시트 대화의 첨부 없는 대화도 역할 대화. 브라우저 이력의 가짜 조회 결과는 지움.
- 시험: `jobserver/test_assistant.py` 12, `features/assistant/role-assistant.test.mjs` 10. 면 `npm test` 832 통과. 로컬 `claude -p` Haiku로 세 역할·375px 확인. 새 SQL 없음, 사용 기록은 SQL 039 그대로 `operator_chat` + 역할 팩 해시. 구현은 Grok(D60) `goals/plans/24-role-assistant.md`·`24b-role-assistant-finish.md`.
- 2026-12-21 #137 병합, Modal `guildops-ax-agent` 배포, Vercel 운영·미리보기 배포, 운영 `/try` 세 역할 확인.

## 2026-12-14 — 총무 겸 승인자 플랜 25: 총무에게 승인 권한을 함께 (제안, 코드 없음)

- 승인자가 없는 길드에서 돈 반영이 멈추는 문제와 선택지(A 대리 승인·B 길드 설정·C 사람 단위 권한 `memberships.can_approve`)를 `goals/plans/25-operator-can-approve.md`와 `wiki/findings.md`에 적었다. min 요청.
- D16·`AGENTS.md` 잠금("다른 승인자가 승인")과 부딪혀 네 줄 보고와 플랜만 올린다. SQL·면·시험·결정은 그대로. 기계 버전·매핑 계약 그대로(`0.4.0`, `1.0.0`).

## 2026-12-03 — 같은 구글 시트를 다시 가져오면 「바뀌지 않았어요」 (ui-22, D108)

- 구글 `export?format=xlsx`는 내려받을 때마다 `sharedStrings.xml` 순서를 섞어, 칸이 같아도 zip 바이트와 문자열 번호가 달랐다. 068 begin과 분석 `frame`이 그 해시를 보고 새 작업을 쌓고 모델을 다시 불렀다.
- 작업 서버는 내보내기를 받은 직후, 대기열에 올리기 전에 바이트를 정규화한다(`ax-agent/jobserver/xlsx_normalize.py`): sharedStrings를 시트·칸 처음 사용 순으로, 안 쓰인 문자열은 원래 상대 순으로 뒤에, zip 항목 시각 1980-01-01·압축 고정. 모르는 구조는 받은 바이트 그대로. 파일 올리기는 그대로다.
- 시험(고치기 전 실패): `ax-agent/jobserver/test_xlsx_normalize.py`(같은 칸·섞인 SST → 같은 바이트, 칸 값 유지, 한 칸 다르면 다름, 모르는 구조는 원본), `test_sheet_link.py` `test_a_shuffled_google_export_of_the_same_cells_is_unchanged`. 진짜 구글은 부르지 않는다. R401.
- SQL·면·파이프라인 해시 정의는 그대로. 구현은 Grok(D60) `goals/plans/ui-22-sheet-link-stable-bytes.md`.
## 2026-12-03 — 승인 카드에 만든 사람 이름 (ui-21, SQL 069)
- `face_read` 총무·승인자 `staff.pending_runs` 줄마다 `author_name`: 그 길드에서 작성자가 주인인 캐릭터 이름, 여럿이면 이름 순 첫째, 없으면 null. 구성원 응답의 `staff`는 그대로 없음(D96).
- 승인 카드: 이름이 있으면 「{이름}이/가 만듦」(받침에 맞춤), 내가 만든 초안은 「내가 만든 초안」, 이름 없으면 「총무가 만듦」.
- 시험(고치기 전 실패): `features/tasks/todo.test.mjs` 이름·내 초안·역할 폴백, `test_next_face` 승인자 카드, 픽스처 `pending_runs` 합성 이름. R396 수정, R401. 구현은 Grok(D60) `goals/plans/ui-21-approval-author-name.md`.
- SQL 069는 원격 미적용. 다른 칸·권한·grant 그대로. 기계 버전·매핑 계약 그대로(`0.4.0`, `1.0.0`).

## 2026-12-03 오후 — 운영 시트 다시 가져오기 「바뀌지 않았어요」 확인, 승인 카드 작성자 이름 배포 (QA 노트)

- ui-21·ui-22(#133·#134) 원격 적용·배포 뒤 운영 확인. 자세히는 `goals/streams/QA-2026-12-02.md` 「2026-12-03 오후」.

## 2026-12-03 — 은행 화면 남은 것: 천 단위 쉼표, 시트 조각 카드 없음 (ui-20, D110 P0-3·§4.4, 면만)

- 금액 헬퍼 `figureMinor`를 `formatNumber`와 같게 했다(41950 → `41,950`, 음수 `−50`, 0, 빈 값 `—`). 은행 카드 값·표 금액 칸·상세 패널·개인 은행 줄·구성원 AI 금액 문장은 `formatNumber`/`formatSigned`다. 날짜·주 범위·id와 CSV 내려받기 값은 그대로다.
- 시트 조각 카드(`BoundSheets` `#bound-sheets`·`.bound-sheet`·「시트 결과」)는 어느 화면에도 없다. 시트 표는 원본 보기 격자만. 은행 분배·판매 카드 머리에 묶인 블록이 있을 때만 「원본에서 보기」. 구성원 은행에는 D96 안내 한 줄이 남고 다른 구성원 이름은 없다.
- 시험(고치기 전 실패): `lib/number-format.test.mjs` `figureMinor`, `features/bank/bank.test.mjs` 길드 은행 쉼표·원본 링크·카드 없음·구성원 안내. BoundSheets 시험을 안내 한 줄로. `test_next_face` `_metric_value`가 쉼표 금액을 읽게. R319·R349 수정, R399–R400.
- 면만. 서버·SQL·`face_read`·CSV 값·색 토큰 그대로. 구현은 Grok(D60) `goals/plans/ui-20-bank-leftovers.md`.

## 2026-12-03 — UI 정비 2차 S-F: 할 일 한 목록·승인 카드, 보상 등록 한 단계씩, 입찰 화면 정리 (D110 P1-2·P1-5, ui-14)

- 할 일(총무 `area=tasks`, 승인자 `area=approve`)은 카드 한 목록(`features/tasks/view.js` `TodoList`, `todo-items.js`): 총무는 출금 요청·아이템 전달·마감할 경매·시트 명단 후보·자기 초안의 승인 대기, 승인자는 승인할 초안·사후 확인·시작 잔액. 빈 묶음은 그리지 않고, 전부 비면 「할 일이 없어요」. 묶음 줄 5개 넘으면 「더 보기 (n)」(`components/ui/MoreRows.js`). 데스크톱 두 칸 격자, 같은 줄 카드 높이 같음.
- 승인 카드: 날짜 · 만든 사람, 「<보스> 보상」, 「합계 → n명 각 몫 · 방식 · 길드 잔여」, 사람별 몫, 「은행에 반영해요」·「돌려보내요」(이유 필수). 작성자에게는 「직접 만든 초안은 다른 승인자가 반영해요」(초안이 있을 때만). 사람별 몫은 새 읽기 `runLinesRead`(Postgres 직접 읽기·픽스처, 새 SQL 없음). 옛 `ApproveArea`·`PostConfirm`은 목록에 흡수.
- 보상 등록: 「사진으로」/「직접 적기」 중 고른 하나만 열림(`features/staff/client/RewardEntry.js`, `hidden`), 결과 단계는 결과만, 정리 결과에서 모르는 이름 줄만 강조(「누구인지 몰라요」).
- 입찰: 빈 「입찰 방법」 머리 접기·「직접 아이템 적기」 줄·늘 열린 열기 폼 제거. 경매 열기는 「＋ 기록하기 › 입찰 열기」(`area=bid&tab=open`, 총무만). 목록은 열린 입찰 → 마감된 경매(5개 넘으면 더 보기), 규칙은 열린 카드의 「규칙」 접기. 접기마다 펼침 표시.
- 시험(고치기 전 실패): `features/tasks/todo.test.mjs`, `features/staff/reward-entry.test.mjs`, `features/bid/open-page.test.mjs`. `test_next_face`·`test_face_bids`의 할 일·승인·입찰 함수를 새 모양으로. 서버 거절(작성자 승인, 구성원 403)은 그대로. R386–R389, R337 수정.
- 면만. 라우트·SQL·계약·기계 버전 그대로. 구현은 Grok(D60), 검증·문서 Claude.
## 2026-12-03 — 분배 방식 화면(UI 정비 P1-4)·원본 보기 장비 점수 칸 (ui-16, 면만)
## 2026-12-03 — 시트 넣기: 지금 쓰는 시트·네 단계 한 번에 하나·기록 접힘·경과 초 (ui-17, D110 P1-6·P2-4, 면만)

- 시트 넣기 첫 카드: 남은 구글 시트 링크가 있으면 「지금 쓰는 시트」(마지막으로 가져온 때·바뀐 것 없음·「다시 가져오기」, 링크 칸은 「다른 시트 링크 넣기」 접힘), 없으면 링크 칸. 「파일로 올리기」 접힘 그대로.
- 네 단계(가져오기 → 시트 목록 → 자리 확인 → 넣기)는 세로 아코디언, 지금 단계 하나만 펼침(`features/intake/steps.js`). 처리할 것·알아 둘 것은 단계 본문으로 옮기고, 알아 둘 것은 줄마다 문장 하나.
- 노드 이름·작업 서버 위치·분류 숫자·작업 목록은 셸 접힘 「기록」(옛 「접수 작업 자세히 보기」) 안 `JobsPanel`에만. `features/shell/view.js`는 그 summary 한 줄과 `id="intake-record"`만 바꿈.
- P2-4: 도는 작업은 사람 말 단계 + 1초마다 경과 초 + 진행 막대 + skeleton(`EmptyState loading`), 링크를 보내는 동안 「시트를 가져오는 중 · N초째」. `StepIndicator`는 끝난 단계 ✓·지금 단계 본문, 전역 `.ui-steps` 규칙을 쓰지 않음.
- 데스크톱 두 카드 한 줄 같은 높이, 탭 목록·최근 작업 5줄 뒤 「더 보기 (n)」/「접기」. 375px 넘침 없음(브라우저 확인).
- 시험: `product/face/features/intake/intake-steps.test.mjs` 11개(고치기 전 실패), 기존 intake·jobs 시험은 새 위치로 단언 이동. R390–R394. 구현은 Grok(`goals/archive/plans/ui-17-intake-steps.md`).
- 면만. 라우트·작업 서버·SQL·기계 버전 그대로. `product/service/test_next_face.py`는 이 화면 때문에 깨진 intake 함수 둘만 맞춤.

## 2026-12-03 — 분배 방식 화면(UI 정비 P1-4)·원본 보기 장비 점수 칸 (ui-16, 면만)
## 2026-12-03 — 은행관리 두 탭 「내 은행」·「길드 은행」과 필터 칩, 검산은 기타메모 (UI 정비 P1-3, D110, 면만)

- min 2026-12-03 개선안 Q4 "이대로"(D110 §3.10). 은행 탭 일곱(정산 내역·개인 은행·판매·입찰·입출금·지원·검산·길드창고)을 둘로: 「내 은행」(`tab=personal`)과 「길드 은행」. 길드 은행 안은 칩 분배·판매·입출금·지원·창고(히트2는 지원 없음, 창고는 전과 같은 규칙). 칩 값이 곧 `face_read` 계약 v2의 탭이라 서버·SQL은 그대로고 옛 주소 `area=bank&tab=split|sales|ledger|support|warehouse|personal`이 그대로 열린다. 탭이 없으면 전처럼 길드 은행 › 분배.
- 검산은 은행 원장이 아니라 기타메모 › 검토 카드 안 `#checks`로 옮김(총무·승인자만, 금액 없음). 페이지가 같은 세션으로 `face_read` bank/checks를 한 번 더 읽어 붙인다(캐시 응답은 그대로). 옛 `tab=checks`는 기타메모로 연다. 구성원 화면에는 검산 글자도 줄도 없다(전에는 구성원도 검산 탭을 봤다).
- 「판매」 칩은 서버가 준 경매 줄을 보인다(전에는 「판매·입찰은 다음 단계에서 열려요」만). 줄을 누르면 오른쪽 상세 패널(전과 같음). 주간 초기화 미확인 문장은 목록 머리 ⓘ 접기로.
- 내 은행: 내 잔액·요청 중 출금 카드 아래 「출금 요청」 버튼이 시트(`#withdraw-sheet`, 375px에서 아래에서 올라옴)를 연다. 폼(`#withdraw-form`)·필드·POST는 그대로. 내역·내 출금 요청·(총무·승인자) 구성원 잔액은 카드마다 5줄 뒤 「더 보기 (n)」/「접기」, 카드는 같은 줄 높이 같음·버튼은 카드 바닥(#125와 같은 방식).
- 바뀐 곳: `features/bank/*`(새 `Bank.module.css`, `client/Fold.js`, `client/WithdrawSheet.js`), `features/memo/view.js`, `lib/query.js`(은행 탭·칩 연결과 `tab=checks` → 기타메모만), `app/g/[guild]/page.js`(옛 검산 주소와 메모의 검산 읽기만), `lib/data/live-payload.js`(로컬 라이브 메모에 검산 줄). 플랜 `goals/archive/plans/ui-15-bank-two-tabs.md`(Grok 구현, D60).
- 시험(고치기 전 실패): `product/face/features/bank/bank.test.mjs`(두 탭, 칩마다 거르기, 옛 주소 → 탭·칩, 검산은 메모의 운영진만, 구성원 내 은행에 남의 이름 없음, 5줄 넘으면 더 보기, 출금 시트, ⓘ, 375px 한 열). `product.service.test_next_face`의 은행·검산 세 함수를 새 자리로 고침(그 안의 낡은 내 현황 기대 `#my-raids`·「시트가 없어도 같은 틀이에요」도 `#my-home`으로).
- 앱 금액·권한·SQL·계약·기계 버전은 그대로다.
## 2026-12-03 — 분배 방식 화면(UI 정비 P1-4)·원본 보기 장비 점수 칸 (ui-16, 면만)
- min 2026-12-03 승인(D110 §3.6). 「분배 비율」 탭을 「분배 방식」으로: 머리 한 문장 「이 길드는 엔빵으로 나눠요」, 총무는 방식 카드(엔빵·전투력·참여·전투력 비율, 시트 기준 길드는 시트 공식 한 장), 가중치 방식만 슬라이더 하나(합 100), 맨 아래 「이 방식으로 적용해요」. 승인자·구성원은 문장과 미리보기만.
- 미리보기: 이 기간 참여자(없으면 명단)와 전투력으로 금액을 사람마다 나눈다. `lib/data/splits.js`의 분배 함수를 그대로 부른다. 나머지는 길드 잔여, 전투력 기록이 없으면 0으로 치지 않고 나누지 않는다고 말함. 5줄 넘으면 「더 보기 (n)」. 구성원 미리보기에는 이름이 없음. 금액은 주소·POST에 가지 않음.
- 뺀 것: 방식 설명 반복, 「비율 고치기」 안내, 「적용 전 초안 없음」, 「금액 미리 보기」 접힘. 공성·포인트·세금·잔여·기타 %는 맨 아래 접힘 하나.
- 원본 보기 장비 점수 빈 칸: 합성 시트에는 값이 있다. 바인딩 읽기(056)는 계산이 쓰는 칸·라벨만 저장하고(D91) 길드원 C열은 공식 입력이 아니라서 비었다. 같은 값이 시트 전투력(046)으로 칸 주소와 함께 있어, 원본 탭에서 그 값을 격자의 빈 칸에 채운다(구성원은 자기 줄만, 새 SQL 없음).
- 적용 규칙(D95, 작업 중 409 #112)·POST 필드·SQL·계약·기계 버전 그대로. 구현은 Grok(D60) `goals/archive/plans/ui-16-ratio-and-source.md`.
- 시험(고치기 전 실패): `features/guild/ratio-preview.test.mjs`, `features/guild/ratio-panel.test.mjs`, `features/guild/sheet-grid.test.mjs` 4개 추가, `product/service/test_face_ratio.py` 새 구조로. R380–R385, R90·R154 수정.
## 2026-12-03 — 샘플 길드 배너 36px 띠·첫 안내, 시드에 승인 대기 초안 한 건 (UI 정비 P1-7, D110)
- min 2026-12-03 개선안 §2.3·Q6 "이대로". 샘플 길드(`g-showcase`) 맨 위 황토 상자(문장 두 줄 + 버튼 셋, 375px에서 화면의 1/5)를 36px 띠 하나로: 「샘플 길드 · 합성 데이터」 + 역할 세그먼트 「총무 | 승인자 | 구성원」(스크립트 없는 폼, 지금 역할 칠함). 375px에서도 한 줄.
- 띠 아래 처음 한 번만 「① 총무: 보상 등록해 보기 → ② 승인자: 반영해 보기 → ③ 구성원: 내 몫 확인」(지금 역할 굵게) + 「닫기」. 닫으면 그 브라우저에서 다시 안 보임(localStorage). 서버 HTML에는 없고, `/g/g-showcase` 밖에서는 보이지 않음. `features/shell/ShowcaseBanner.js`·`ShowcaseBanner.module.css`·`ShowcaseHint.js`·`showcase-hint.js`. `/try` 고르기 화면은 그대로.
- 시드 `product/bin/guildops-showcase-seed` 12단계 `pending draft`: 총무로 보상 하나(엔빵, 합성 값)를 더 기록·명단 확정하고 승인하지 않아 승인자 할 일에 승인 대기 한 건. 이미 있으면 만들지 않고, 끝에 한 건이 아니면 멈춘다. 새 SQL 없음.
- 구현은 Grok(`goals/archive/plans/ui-18-showcase-banner-draft.md`, D60). 시험(고치기 전 실패): `product/face/features/shell/p1-7-showcase.test.mjs` 4개(띠·세그먼트·현재 역할, 닫기 유지, g-showcase 밖 안내 없음, 375px 한 줄 CSS), `product.service.test_showcase_seed` 3개 추가·2개 고침(12단계 순서, 초기화 뒤 두 번 = 대기 1, 초기화 없이 다시 = 대기 1, 대기 2면 멈춤). 로컬 Postgres(001–068) + `next start`에서 시드 12단계 두 번 통과, 승인 대기 초안 1·반영 2. R353–R356, R307 수정.
- 면과 시드 스크립트만. 금액·권한·SQL·계약·기계 버전은 그대로다.
## 2026-12-03 — 면 서버 시험을 지금 화면에 맞춤 (ui-19, 시험·CI만)
- `product.service.test_next_face`가 main에서 73개 중 18개 실패했다. UI 정비(#117 D109, #120–#125 D110)가 지운 옛 표식(`#my-chips`·`#my-raids`·`#my-bank`, 내 현황 탭, `#chat-panel`·HTML 대화 답, 시트 넣기 파일 문구)을 찾다가 개인정보(D96)·구성원에게 숨긴 폼·데모 길드 읽기 전용·대화의 승인 거절 단언 앞에서 멈췄다.
- 표식만 지금 화면으로 바꿈: `#my-home`·`#home-metric-bank`(`data-balance-minor`·`data-share-minor`로 잔액·몫 읽기)·`#my-ledger`·`#home-character`·`#home-bids`·`#assistant-launcher`. 대화 시험은 JSON 답으로 승인·원장 수정·병합 거절, 내 잔액, 남의 이름 없음, 총무는 409 `use_operator_chat`, 세션 없음은 401/403. 시트 넣기 문구는 D108 링크 문구.
- `_assert_member_safe`가 내 현황 조각이 사라져 금액 검사를 조용히 건너뛰던 것을 `#my-home`·`#my-ledger`로 되살림. 늘 통과하던 `assertNotIn('id="my-chips"')`(헛것) 16곳을 `#my-home`·`#home-metric-bank`로. `assertNotIn` 312 → 359, 안전 단언 삭제 없음, `expectedFailure` 없음, 앱 코드·`data-*` 추가 없음.
- CI: `.github/workflows/face.yml` 새로 — PR·push마다 `npm ci && npm test`(면) 뒤 `python3 -m unittest product.service.test_next_face`(스위트가 `next build`·`guildops-face start`를 스스로 띄움, fixture, 비밀 없음).
- 구현은 Grok(D60, `goals/archive/plans/ui-19-next-face-tests.md`). R39 표식 문장 수정. 기계 버전·SQL·계약 그대로.

## 2026-12-03 — 내 현황 데스크톱 격자·5줄 더 보기 (ui-13, 면만)

- min 2026-12-03: 내 현황 카드 경계가 데스크톱에서 서로 맞지 않고, 줄이 늘어날 때를 고려해 달라는 요청. 모바일 한 줄은 그대로 두고 웹 격자만 바꿈.
- `#my-home`은 `repeat(3, minmax(0, 1fr))`·`align-items: stretch` 한 격자. 1줄 내 잔액(2칸)·내 캐릭터, 2줄 이 기간 내역(2칸)과 오른쪽 칸(열린 입찰이 있으면 그 아래 내 아이템). 761–1023px 두 칸, 760px 이하 한 줄(내 잔액 → 이 기간 내역 → 열린 입찰 → 내 캐릭터 → 내 아이템).
- 이 기간 내역·내 아이템은 처음 5줄, 나머지는 「더 보기 (n)」/「접기」(`<details>`). 내 아이템 카드는 비어도 「아직 낙찰한 아이템이 없어요」. 카드는 세로 flex, 바닥줄 `margin-top: auto`.
- 펼친 「더 보기」 줄은 5번째 바로 아래, 「접기」만 카드 바닥(닫힌 `.more`·열린 summary에만 `margin-top: auto`).
- 시험(고치기 전 실패): `product/face/features/home/home.test.mjs`에 5개 추가(내역 7줄 → 5+더 보기(2), 아이템 6개 → 5+더 보기(1), 빈 아이템 카드, DOM 읽기 순서, CSS 격자·바닥줄). 기존 15개 그대로. R352, R328 수정.
- 면만. 데이터·SQL·기계 버전 그대로.

## 2026-12-03 — UI 정비 1차 S-E: 메뉴 「할 일」·「＋ 기록하기」, 명단 「초대」 시트, 초대 첫 화면 (D110 P1-1·P0-6·P2-5)

- min 2026-12-03 개선안 Q2·Q8 "이대로". 메뉴: 처리함·반영 대기 → 「할 일」 하나(총무 `area=tasks`, 승인자 `area=approve`, 서로의 옛 주소는 자기 할 일로), 옆에 지금 처리할 것의 수(`features/shell/todo-count.js`, 읽기 실패는 숫자 없음). 총무만 「＋ 기록하기」(보상 등록·시트 넣기·전투력 올리기·입찰 열기). 「입찰」·「길드 규칙」 메뉴 없음(주소는 그대로). 위 막대 한 줄(위치 · 기간 · 나가기), 375px은 길드 이름 · 기간 · 나가기, 「할 일」은 아래 탭 다섯째, 「＋ 기록하기」는 할 일 맨 위. 캐릭터 고르기의 찾기 칸 정리.
- 초대: 모든 영역 아래 「초대 링크 만들기」 폼을 뺌. 명단 위 「초대」(총무만) → `popover` 시트(데스크톱 오른쪽, 375px 아래)에 같은 폼(D98·D100 그대로). S-B가 명단 머리로 옮길 수 있게 `features/shell/InviteSheet.js`. 링크 화면에 「복사」·"한 번만 들어올 수 있어요"·명단으로 돌아가기.
- 초대 받은 사람: 확인 화면 세 줄 + 「들어가요」, 들어간 뒤 `?welcome=1`로 내 현황 위 한 번 "alpha로 들어왔어요 · 길드 · 역할"(주소에서 지움).
- 시험(고치기 전 실패): `product/face/features/shell/d110-menu-invite.test.mjs` 13개, `product.service.test_next_face` `test_d110_menu_invite_sheet_and_old_links`. 옛 메뉴·초대 기대를 고친 곳: `test_ui_shell_navigation_preserves_period_and_role`, `test_ui_rules_placeholder_has_no_fake_save`, `test_face_bids`(R150), `lib/intake-area-approver.test.mjs`, `lib/hardening.test.mjs`, D109 런처 기대(`_assert_chrome`).
- 앱 금액·권한·SQL·계약·기계 버전은 그대로다.

## 2026-12-03 — 경매 카드: 결과 한 문장, 추첨 검증 접기, 정정은 「⋯」 뒤 (UI 정비 P0-5, 면만)
- min 2026-12-03 정비안 승인(§3.11, Q5 해시 접힘·앞 8자 + 복사, D110). 마감 카드의 첫 줄이 결과 한 문장이다: 「<이름>가 <가격>에 낙찰 · 길드 은행에서 −<가격>」(추첨이면 「· 공개 추첨」), 취소면 돌려준 금액, 낙찰자가 없으면 낙찰 줄의 이유. B11이 건너뛴 사람이 있으면(D99) 이름과 이유 한 문장이 그 아래 접기 밖에 있다. 입찰 공개·낙찰 줄·은행 문장은 「입찰 내역 N건」 접기로.
- 추첨 없이 정해진 경매에는 추첨 칸이 없다(전에는 경매 번호 uuid·시드 해시 64자·시드를 늘 펼쳐 보임). 추첨이 있었던 경매는 「추첨 검증」 접기 하나: 접힌 줄은 해시 앞 8자와 ✓ 일치/⚠ 불일치, 안에 전체 해시·시드(「전체 복사」, `features/bid/client/CopyValue.js`)·경매 번호·SHA-256 문장·「직접 다시 계산해요」.
- 총무의 낙찰 정정 폼은 카드 아래 「⋯」 접기 안으로(구성원·승인자 카드에는 없음). 「입찰 방법」 규칙은 그대로 닫힌 접기, 열린 카드의 자격 규칙 한 줄(#113)은 그대로. 분류가 비면 `—`를 그리지 않음. 375px에서 해시·시드가 카드 안에서 줄바꿈.
- `product/face/features/bid/result-line.js`(결과·건너뜀 문장, 조사), `view.js`, `components/BidArea.module.css`. 서버 규칙·SQL·`listAuctions` 데이터·기계 버전은 그대로다.
- 시험(고치기 전 6개 실패): `product/face/features/bid/p0-5.test.mjs` 8개(추첨 없는 카드에 uuid·해시·시드 글자 없음, 결과 문장 하나, B11 건너뜀 문장, 추첨 카드는 앞 8자만 보이고 펼친 전체 시드가 해시와 맞음, 정정 폼은 「⋯」 전에 안 보임, 규칙 접힘, 375px CSS). R335–R337.
## 2026-12-03 — 내 현황 재배치 (UI 개선안 P0-4, D110 §3.1, 면만)
- 내 현황(모든 역할)을 잔액 하나 + 이 기간 줄 한 목록으로 바꿨다. 「지금 잔액 10500」과 「기간 내 몫 10500」이 같은 숫자를 두 번 보이던 것을 잔액 하나(「10,500」)와 다를 때만 쓰는 보조 한 줄로, 은행·참여·입찰 세 묶음 탭(`HomeGroupTabs`, 지움)을 한 목록으로. 행사 줄을 누르면 「30,002 ÷ 3명 = 10,000」, 버림 나머지가 길드 잔여로 간 것, 참여 인원 수, 승인 뒤 반영이 펼쳐진다(엔빵이고 몫이 맞을 때만 나눗셈, 아니면 보상·방식·내 몫만). 0건 입찰 카드는 없고(열린 입찰 있을 때만), 이름은 말줄임 없이 줄바꿈, 숫자는 천 단위 쉼표(S-A `formatNumber`와 같은 출력, #121 뒤 바꾸는 TODO).
- 인원·보상·방식은 같은 세션의 `face_read` guild/raids·bank/split과 `settlement_run_basis`에서 붙인다(`features/home/basis.js`, 새 SQL 없음, 구성원에게 남의 이름 없음 D96 그대로). 승인자 이름은 구성원이 읽는 응답에 없어 쓰지 않았다.
- 픽스처: 내 현황 읽기가 SQL처럼 기록된 행사와 그 캐릭터의 원장을 읽고(이전엔 고정 합성 줄), 정산 내역에 기록된 행사의 실행이 보인다. 그래서 보상 등록 → 명단 확정 → 승인 뒤 줄 합이 잔액과 같다.
- 시험(고치기 전 실패): `product/face/features/home/home.test.mjs` 15개(잔액 한 번·쉼표, 「왜 이 숫자예요」·「이 줄로 물어요」 없음, 한 목록·중복 없음, 줄 펼침 계산식·나머지, 나눗셈을 주장하지 않는 경우, 승인 전 금액 없음, 이름 말줄임 없음, 0건 입찰 카드 없음, 375px 한 열, 구성원 HTML에 다른 구성원 이름 없음, 픽스처 흐름 세 역할 줄 합 = 잔액). `lib/labels.test.mjs`·`lib/small-ui-2-measured-at.test.mjs`는 새 문구로. R325–R329.
- `product/service/test_next_face.py`의 내 현황 기대(`#my-chips`·「이 줄로 물어요」 등)는 main에서 이미 낡아 있었고 이 PR도 고치지 않았다.
## 2026-12-03 — 원본 보기 격자, 길드 화면의 시트 조각 카드 제거 (UI 개선 P0-2·P0-3 길드·P2-1–3, 브랜치 claude/amazing-spence-02c81f)
- min 승인(2026-12-03, "나머지는 니가 말한대로"). 원본 보기는 확정 바인딩의 탭마다 시트 격자 하나(열 글자·줄 번호·쓰는 칸 색, 375px은 탭 칩 줄과 격자 안 가로 스크롤). 같은 탭의 조각 블록은 칸 주소로 한 격자에 놓이고 같은 표는 한 번. 구성원은 자기 블록만, 사이 줄은 줄 번호로 접힘(D96).
- 명단·참여 기록·기여·원본 보기에서 시트 결과 카드(`BoundSheets`)를 뺐다. 대신 「원본에서 보기」 링크(`#sheet=…&range=…`)가 원본 보기를 그 칸에서 연다. 은행 카드는 그대로(웨이브 2).
- 명단: 「명단 N명」 머리, 「이름 찾기」, 빈 열 숨김, 전투력 출처 팝오버, 760px 이하 줄 카드. 참여 기록: 목록 먼저, 「＋ 보상 등록」, 입력 폼은 맨 아래 접힘, 구성원 `나` 칩. 기여: 시트에 기여 칸이 있을 때만 탭, 「포인트」라 잘못 부르던 열을 「반영된 몫」으로.
- 새 파일: `features/guild/sheet-grid.js`, `features/guild/SourceLinks.js`, `components/SheetGrid.js`, CSS 모듈 넷. `face_read` 계약 v2·SQL·기계 버전 그대로.
- 시험(고치기 전 실패 8개): `product/face/features/guild/sheet-grid.test.mjs`. 옛 카드를 확인하던 `lib/binding/member-source.test.mjs`·`member-scope.test.mjs`와 `test_next_face`의 기여·명단 검색 두 줄을 새 동작으로 바꿈.
## 2026-12-03 — 테마는 시스템 설정, §4 토큰·Pretendard·숫자 쉼표 (D110, P0-1·P2-6, 브랜치 claude/recursing-wu-acc20f)
- min "시스템 설정으로 따르고 나머지는 니가 말한대로 하세요" → D110(UI/UX 정비안 §6 여덟 답). 테마는 `prefers-color-scheme`을 따른다(밝으면 밝은, 어두우면 어두운 토큰, 고르는 메뉴 없음).
- `product/face/app/globals.css`: 옛 토큰을 §4 토큰(색·글자 크기·굵기·줄 높이·간격·모서리·그림자)으로 바꿨다. 두 테마 모두 같은 이름을 정의하고, 옛 이름은 새 이름의 별칭으로 남아 정비 전 화면이 그대로 돈다. 대비를 맞추려 밝은 `--text-3`·`--wait`, 어두운 `--text-3`를 4.1 표에서 고쳤다(글자 짝 모두 4.5:1). 본문 14px·`keep-all`·`overflow-wrap: anywhere`, 숫자 칸 `tabular-nums`, 포커스 링, 목록 줄 제목 말줄임 없앰. 파일 안 글자 크기·굵기·모서리 숫자를 토큰으로 옮김. 토큰 이름은 `goals/ui-ux-redesign-2026-12-03.md` §4.5.
- 글꼴: Pretendard Variable 1.3.9 동적 부분집합(woff2 92개, OFL 라이선스 함께)을 `product/face/public/fonts/pretendard/`에서 내준다(`app/pretendard.css`). CSP에 `font-src 'self'`를 적었다(전에는 `default-src 'self'`로만 허용). 합성 내 현황 한 화면이 받는 글꼴은 9개 약 56KB.
- `app/layout.js`: `viewport`의 `colorScheme: "light dark"`, 두 테마의 `themeColor`.
- `lib/display.js`: `formatNumber`(10500 → `10,500`, 음수 `−50`, 0, 정수 문자열 그대로 자릿수)·`formatSigned`(`+10,500`). `figureMinor`는 그대로(화면이 정비될 때 옮김).
- 시험: `product/face/lib/theme-tokens.test.mjs` 7개(두 테마 토큰, 시스템 설정만, 대비 4.5:1과 낮은 대비·빠진 토큰을 실패시키는 경우, keep-all, 글꼴 url이 모두 `/fonts/`의 파일, CSP `font-src 'self'`), `lib/number-format.test.mjs` 5개, 대비 스크립트 `product/face/scripts/check-contrast.mjs`(80쌍). `test_next_face`의 토큰 검사를 새 값으로 바꾸고 별칭을 따라가게 했다.
- 실제 브라우저(합성 픽스처 `g-zeus`, 데스크톱 1280·375px, 밝음·어두움): 계산된 토큰과 Pretendard 적용, 열 화면에서 4.5:1 아래 글자 없음, 본문 가로 스크롤 없음, CSP 머리, 콘솔 오류 없음.
- 기계 버전·매핑 계약·SQL은 그대로다.
## 2026-12-03 — UI/UX 최종 정비 개선안 (문서·프로토타입만, 채택 전)

- min "블랙화면도 풀고, 세련되고 깔끔하며, 군더더기 없이 … 한눈에 사용자가 뭘 해야할지". 운영 `/try` 세 역할(데스크톱·375px)과 min 캡처 6장, 이전 걷기 캡처를 보고 화면·기능별 개선안을 썼다: `goals/ui-ux-redesign-2026-12-03.md`(총무·길드원·승인자가 오는 이유, 화면마다 지금 문제·먼저 보일 것·뺄 것·배치·상태, 밝은 테마 토큰과 한국어 글자, P0/P1/P2 구현 목록과 세션 분할, L1·L2와의 순서, min이 정할 것 8개).
- 정적 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`(합성, 밝은 기본·어두움 선택, 데스크톱·375px): 총무 시트 링크 → 확인 → 명단 후보 → 보상 등록 → 승인자 반영 → 구성원 내 현황·은행·원본 보기.
- 앱 코드·SQL·계약·기계 버전은 그대로다.
## 2026-12-03 — 시트 넣기를 구글 시트 링크로 (D108, SQL 068)
- min "총무가 파일 올릴 때, 구글 시트 링크로도 올릴 수 있게 해주실래요? 어차피 구글 시트 링크로만 받을 수 있게 하면 되잖아." 시트 넣기 패널의 첫 입력이 「구글 시트 링크」 칸이 됐고(「구글 시트 링크를 붙여 넣어요 · 링크가 있는 사람 보기 공유」), 파일 올리기는 「파일로 올리기」로 접어 남겼다(링크만 받으려면 한 줄짜리 후속).
- 면: `POST /g/[guild]/intake/sheet-link`(총무만, 같은 출처, `{url}`·`{refetch:true}`), `lib/intake/sheet-link.js`(링크 읽기·작업 서버 호출·거절 문장), 패널의 「마지막으로 가져온 때」·「다시 가져오기」, 375px.
- 작업 서버: `POST /intake/sheet-link`(`ax-agent/jobserver/sheet_link.py`, 토큰): `docs.google.com/spreadsheets/d/<id>/export?format=xlsx`만 가져옴(넘겨주기는 `docs.google.com`·`*.googleusercontent.com`만), 공유 안 됨·없음·10MB·zip 한도 거절, 052 조각으로 저장, 같은 내용이면 `unchanged`. 로그에는 id 해시 12자만(`joblog` `sheet_link`). `PsqlRunner.rows_with_text`(조각 base64를 stdin으로).
- SQL 068: `ingest_sheet_links`, `ingest_uploads.sheet_id`, 일꾼 함수 넷(052·063 함수를 그 총무로 부름), 앱 읽기 하나. 원격 미적용.
- 시험(고치기 전 실패): `ax-agent/jobserver/test_sheet_link.py` 21개(로컬 Postgres 001–068에서 3개 포함), `product/face/lib/intake/sheet-link.test.mjs` 9개. 진짜 구글은 부르지 않는다(가짜 fetch).
## 2026-12-03 — AI 대화 진입 하나, 설명 문장 정리, UI/UX 목록 (D109, 브랜치 claude/epic-chatelet-400b32)
- min "총무 AI는 우측 최하단 모달 형식으로 두고 … 챗봇 AI 공통 모달로 인증 세션에 따라서 관리". 오른쪽에서 나오던 「질문」 서랍(`components/ChatLauncher.js`, 정해진 합성 문장으로 답함)과 「왜 이 숫자예요?」 칩, 내 현황 줄마다의 「이 줄로 물어요」(`components/AskRow.js`), 머리 아래 대화 한 줄(`#helper-row`)을 없앴다.
- 새 창 `product/face/features/assistant/client/AssistantChat.js`(옛 `OperatorChatWidget`과 `widget-state.js`를 옮김): 모든 길드 화면 오른쪽 아래 고정 둥근 런처(56px, 760px 이하는 아래 탭 막대 위 `var(--touch) + 12px + 안전 영역`), 창은 오른쪽 아래 400×640(크게 보기 가운데), 760px 이하는 화면 높이의 아래 시트. 세션 역할이 고른다(`features/assistant/scope.js`): 총무 「총무 AI」(작업 서버 대화, 첨부), 승인자 「승인자 AI」(같은 대화, 첨부 없음), 구성원 「내 현황 AI」.
- 구성원 질문 `POST /g/<길드>/chat`(`features/assistant/server.js`): 같은 출처, `resolveWriteAccess`로 세션 역할을 정하고 요청의 `role`은 보지 않는다. 구성원이면 그 세션의 `face_read`(내 현황, 자기 줄만 D96)로 `member-answer.js`가 답을 만든다(잔액·몫·참여·반영 전 기록·입찰·전투력, 승인·원장·병합 거절). 모델 호출 없음. 총무·승인자는 409 `use_operator_chat`. 옛 `replyCode`·`replyText`·`rowFact`(픽스처 숫자)와 `reply`·`event` 질의는 지웠다.
- 할 일을 말하지 않는 설명 문장 20곳을 뺐다(목록은 PR 본문). 「반영된 줄만 있어요.」 빈 상태는 「은행 줄이 아직 없어요.」로.
- UI/UX 목록 `goals/ui-ux-2026-12-03.md`(고친 것과 min에게 남기는 제안).
- 시험(고치기 전 실패): `product/face/features/assistant/d109.test.mjs` 10개(세 역할 화면에 런처 하나·서랍 없음, 구성원 세션이 `role=operator`를 보내도 구성원 답·총무 대화 403, 뺀 문장이 안 그려짐, 375px 창 폭), `assistant.test.mjs`(옛 `widget.test.mjs`, 구성원도 런처). 시험 로더가 폴더 import(`components/ui`)를 `index.js`로 찾는다. R308–R312.

## 2026-12-02 — 샘플 길드 시드가 원격 DB에 쓰도록 (`--yes`)

- 운영에서 `guildops-showcase-seed`가 1단계 `sql_failed`로 멈췄다: Supabase CLI 3.4는 원격 쿼리에 `--yes`가 없으면 거절한다(`apply-sql.sh`와 같은 원인, #91). `showcase_seed.Sql`의 `supabase` 경로에 `--yes`를 붙였다. 시험 `test_the_linked_database_call_confirms_the_remote_write`(고치기 전 실패).

## 2026-12-02 — 공개 샘플 길드 (D107, 브랜치 claude/musing-benz-997e9a, SQL 067)

- 처음 방문한 사람이 초대 없이 들어와 결과물까지 볼 수 있게 한다. 운영 홈의 「데모 길드 둘러보기」는 운영 DB에 없는 픽스처 `/g/g-demo`로 가서 401이었다. 이제 「샘플 길드 들어가기」 → `/try`(고정 주소) → 「총무로 보기」「승인자로 보기」「구성원으로 보기」(같은 출처 POST `/try/enter`) → 초대 없이 합성 길드 `g-showcase`의 고정 사용자 세션(두 시간, provider `showcase`). 샘플 사용자는 `g-showcase` 구성원뿐이라 다른 길드는 401/403. 실제 길드는 초대로만(D56).
- SQL 067: `guilds.is_showcase`(검사 제약으로 슬러그 `g-showcase`에만, 앱 역할은 읽기만), `showcase_users`·`showcase_usage`(RLS, 앱 권한 없음), 세션 provider `showcase`, `showcase_create_session`(IP별 하루 20·전체 하루 500, 만료 두 시간으로 자름), `showcase_quota_take`(샘플 길드만, KST 하루 종류별), 샘플 길드로의 초대 거절 트리거, 시드용 소유자 함수 `showcase_ensure`·`showcase_reset`(그 길드 줄만, 확정 명단을 먼저 엶, 되풀이해도 같음)·`showcase_seed_session`·`showcase_link_characters`·`showcase_usage_clear`.
- 면: `lib/showcase.js`·`lib/showcase-flow.js`, `/try`·`/try/enter`, 배너와 역할 바꾸기(`features/shell/ShowcaseBanner.js`, 375px), 모델 호출 앞 하루 횟수(조각·한 번 업로드, 총무 AI 메시지·첨부, 스크린샷 읽기 — 시트 5회·1MB, AI 40회, 스크린샷 10회, `GUILDOPS_SHOWCASE_*`), 샘플 길드에서 초대·구성원 연결 403, 「모든 기기에서 나가기」는 그 세션만. 길드 읽기는 `to_jsonb`로 067 없는 DB에서도 깨지지 않는다.
- 작업 서버: `POST /showcase/reset`(토큰, 고정 참조 두 개의 작업 폴더·대화 폴더만, Modal은 볼륨을 다시 읽고 지운 뒤 커밋).
- 시드: `product/bin/guildops-showcase-seed <base-url>`(`product/service/showcase_seed.py`) — SQL 초기화 → 시트 업로드·확정 → 명단 → 분배 비율 → 보상 둘·명단 확정 → 승인 둘 → 스킬류 경매 입찰 둘·마감 → 스크린샷 읽기 → 총무 AI 질문 둘 → 한도 비우기 → 구성원 홈. 단계·상태·개수만 찍는다. 로컬 Postgres(001–067) + 로컬 `next start`에서 11단계를 두 번 돌렸다(작업 서버 없이라 시트는 면이 읽고 명단은 손 후보, 스크린샷은 꺼짐).
- 시험(고치기 전 실패): `product/face/lib/showcase.test.mjs` 13개, `lib/data/showcase.live.test.mjs` 4개(로컬 Postgres), `product/service/test_showcase_seed.py` 6개, `ax-agent/jobserver/test_jobserver.py`의 reset 하나. R303–R307.

## 2026-12-02 — 마무리 회차 문서 (감독 세션)

- 세션 노트 `goals/streams/QA-2026-12-02.md`에 마무리 회차(#108–#113, SQL 062–066, 계약 1.0.0)와 미리보기 재시험 결과를 더하고, `NEXT.md` 「지금」·「다음 손」을 병합·적용·배포 뒤 상태로 다시 썼다(끝난 항목 지움, 답한 B11·H1 질문 지움). 문서만.

## 2026-12-02 — 매핑 계약 1.0.0 승인(D106), 입찰 자격 거절이 이유를 말함 (브랜치 claude/lucid-shirley-64b2a4)

- 매핑 계약: min "이번 수정 다 마치고 테스트 다 통과시 계약 업데이트합니다". 마무리 라운드(#102–#112, SQL 060–066)가 병합·적용·미리보기 재시험 통과라 계약을 `0.1.0-unapproved`에서 `1.0.0`(`approved`)으로 올렸다. 새 파일 `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json`, 파운데이션 `0.3.1` → `0.4.0`, 컨텍스트 번들 `guildops-context-v1.0.0`, 스킬 `source-to-schema-v1.0.0`. 이전 세 계약 파일은 그대로 둔다. `wiki/decisions.md` D106.
- 지금 코드에 맞춘 것: 허용 대상에서 `users`·`memberships`(사용자·역할은 초대와 총무에게서만, D98·D100)·`discord_accounts`(표 없음)·`aliases`(비슷한 이름 합치기 없음, D93·D97)를 뺐다. `storage_targets`(승인 결과가 들어가는 `guildops_v07` 표), `field_policies`(D15·D16·D86·D93–D105·D61·D70의 지금 규칙), `forbidden_transforms`, 금지 효과 `create_character`·`link_owner`·`assign_role`, 정산 승인·반영(`approve_settlement`·`post_settlement`)을 승인된 금액으로 보기를 더했다. AI 출력이 제안이고 금액 승인·신원 병합·권한 변경·목록 밖 표를 못 한다는 규칙은 그대로다.
- 검사기: `check/check_mapping_proposal.py`가 새 키를 선택 키로 읽는다(옛 계약도 읽힘). `storage_targets`가 허용 목록과 어긋나면 `contract_unreadable`, 금지 변환은 `transform_not_allowed`. 맞는 제안 하나를 받고 나쁜 세 경우를 거절한다. `check/check_pr_docs.py`는 새 계약 파일을 필수 파일로 보고, `VERSION`이 `approved`인데 NEXT·STATUS가 승인 전이라 적으면 `contract_approval_stale`. 예시 제안 네 개의 버전 표기를 새 계약에 맞췄고 `examples/adapters/common.py`는 `VERSION`의 `contract_file`을 읽는다. `AGENTS.md`의 현재 상태 두 문장(매핑 계약 승인 여부)을 고쳤다.
- 입찰: 2026-12-02 미리보기에서 보상에 참석하지 않은 구성원이 「이 경매에 입찰할 자격이 없어요」만 받았다. 이제 거절이 길드 정책 `bid_eligibility`로 이유를 말하고(「이 경매는 그 보상에 참석한 사람만 입찰할 수 있어요. 내 캐릭터가 그 보상의 참석 기록에 없어요.」, `members` 정책은 그 문장, 캐릭터가 없으면 연결 안내), 열린 경매 카드가 입찰 칸 위에 같은 규칙을 보인다. `listAuctions`가 `bidEligibility`를 돌려주고 두 저장소에 `bidEligibility()`가 있다. 시험 `product/face/lib/bids/eligibility.test.mjs`(고치기 전 실패). SQL은 바꾸지 않았다. R299–R302.

## 2026-12-02 — 수식 의존 그래프의 범위 노드, 원본 보기 글자 칸 한도 (브랜치 claude/strange-pare-0e2611, SQL 066)

- 열 전체를 줄마다 읽는 수식(`COUNTIF($E$2:$E$4801,E2)`, 열 전체 SUMIF)이 의존 그래프에 줄 × 줄 간선을 만들어 합성 `big_shape.py --lookups` 1.0이 45분 넘게 끝나지 않았다(NEXT 0b). 고침: `product/service/formula/depgraph.py` `RangeGraph` — 범위 읽기는 열의 정렬된 수식 줄 구간, 걷기는 세그먼트 트리 노드(범위 하나 = O(log n)). `_compute_workbook`(미지원 전파·평가 순서·순환), `formula_graph`, `dependents_of_input`, `build_calc_definition`(간선 수·순서 해시), `calc_plan`(`_closure`·`blocked_families`·`repoint_impact`)이 같은 그래프를 걷는다. 뜻은 칸마다 집합과 같다(자기 칸이 든 범위·범위 순환은 `circular`).
- 증명(합성만, 모델 none, 합성 리뷰로 확정): `speed_golden.py` 묶음 24권(새로 열 전체 읽기 두 권·자기 범위 한 권)의 의존 집합·상태·값·정의 해시가 고치기 전과 같다. 그래프 실행의 패킷·확정·정의 해시는 `big_shape` 1.0, `--lookups` 0.1·0.2·0.5에서 같다. `--lookups` 0.5 전체 285.1 → 10.2초, 1.0은 45분 넘게 → 32.2초(고치기 전 코드로는 1.0을 다시 돌리지 않아 비교 해시는 없음). 자세한 시간은 `wiki/findings.md`.
- 원본 보기 글자 칸(056)이 5만 칸에서 조용히 끊겨 뒤쪽 범위의 구성원이 자기 줄을 못 찾았다(NEXT 2, 실제 히트2 시트). 고침: 한도 40만 칸·16 MB, 넘으면 이슈 `labels_capped`(warn, 적용)를 「처리할 것」에 올림. SQL 066는 이슈 종류 목록만 넓힌다.
- 시험: `product/service/test_range_graph.py`(자기 범위·범위 순환 판정, 3000줄 열 전체 읽기의 간선 수와 그래프 크기, 무작위 300개 그래프에서 칸마다 집합·순서·걷기 같음), `ax-agent/pipeline/test_sheet_labels.py`(5.4만 칸 합성 시트의 마지막 구성원 줄, 옛 한도면 빠짐, 노드가 `labels_capped`).
- 적용 순서: 병합 → SQL 066 원격 적용 → Modal 작업 서버 배포. 면은 문장 하나(`labels_capped`)라 다음 Vercel 배포에 같이 간다.
## 2026-12-02 — 경매 낙찰가는 모두 길드 은행에서 (B11 필수, SQL 062, D99)
## 2026-12-02 — min의 답 D100–D105: 시트 넣기는 총무만, 몫은 재화 1 단위 (브랜치 claude/busy-nash-f62cf8, SQL 063)
## 2026-12-02 — 배포 면의 스크린샷 읽기는 작업 서버에서 (브랜치 claude/strange-robinson-8312f6, SQL 065)

- 전: 미리보기(Vercel)는 `GUILDOPS_SCREENSHOT_BACKEND=off`라 보상 등록·전투력 올리기 사진을 읽지 않았다. 면의 기본 `anthropic_api`는 Vercel에 키가 있어야 하는데, 키는 Modal 작업 서버 Secret에만 있다(시트 분석·총무 대화창이 거기서 모델을 부른다, D90·D92).
- 이제: Vercel에 `GUILDOPS_JOB_URL`이 있으면 면의 백엔드는 `job_server`다(`limits.js` `screenshotBackend`). 면은 세션·총무 확인·명단·D70 임시 사진 저장·`validateOutput`을 그대로 하고, 사진 한 장마다 작업 서버 `POST /screenshot/read`(새 `ax-agent/jobserver/screenshot.py`, 대화창과 같은 토큰)에 길드·게임·종류 힌트·명단 이름·사용자 id·이미지를 보낸다. 작업 서버는 길드(065 `screenshot_read_admit_worker`: 있는 길드, 같은 게임, 그 길드 총무 또는 관리자)와 이미지 한도(면과 같은 5 MiB·4096px·1600만 화소, 매직 바이트)를 모델 전에 보고, screenshot-read 팩(디스크의 원본, D65)으로 Haiku 5.5를 Anthropic API 구조화 출력으로 부르고, 호출마다 `model_usage_logs`(feature `screenshot_read`, 입력·캐시·출력 토큰과 ms, 팩 해시, 065 `screenshot_usage_record_worker`)를 쓴다. 이미지는 작업 서버 디스크·Volume에 쓰지 않는다. 길드마다 분당 20장·하루 200만 토큰. 로컬 `claude_cli`·`off`·`fake`는 그대로.
- 합성 사진: `examples/ax-agent/screenshots/make_synthetic.py OUT_DIR`가 보상 사진과 전투력 사진(가짜 이름·숫자, 표준 라이브러리 5x7 글꼴)을 만든다. 실제 스크린샷은 쓰지 않았다.
- 시험(고치기 전 실패): `ax-agent/jobserver/test_screenshot.py` 18개(로컬 Postgres 1개: 001–065를 적용한 일회용 클러스터에서 작업 서버 역할로 총무는 읽고 한 줄, 승인자·다른 게임·없는 길드·없는 사용자는 모델 전 거절. `product/service/v07_apply.py` 목록에 065를 더함. 토큰 없음·틀림, 슬러그·게임·종류, DB의 없는 길드·다른 게임·총무 아님은 모델 전 거절, 사진 아님·큰 파일·큰 치수, 가짜 모델의 답과 사용 기록 한 줄·이름과 이미지 없음, DB 경로 065 호출, 실패 호출도 기록, 키 없으면 읽기 꺼짐, 팩 프롬프트·작업 폴더에 이미지 없음, 분당 한도, API 요청 모양·거절·JSON 아님, 팩이 Modal 마운트와 면 번들에 있음), 면 `lib/screenshot/job-server.test.mjs` 6개. REQUIREMENTS R265–R269.
- 적용 순서(병합 뒤 감독): 065 원격 적용 → Modal 다시 배포 → Vercel `GUILDOPS_SCREENSHOT_BACKEND`(=off) 지우기 → Vercel 다시 배포. 계약·`VERSION`은 그대로다.
## 2026-12-02 — min의 답 D100–D105: 시트 넣기는 총무만, 몫은 재화 1 단위 (브랜치 claude/busy-nash-f62cf8, SQL 063)
- min의 2026-12-02 답을 `wiki/decisions.md` D100–D105로 올렸다(D99는 경매 B11 갈래 몫). `NEXT.md` 「min이 정할 것」에서 답한 질문(승인자 업로드, 원본 보기 탭 이름, 전투력 출처 H1, 분배 비율 G3, 품목 판매·히트2 N, 몫이 안 떨어질 때)을 지웠다.
- D100 시트 넣기는 총무만: 면의 조각 업로드(`/intake/upload`, begin·chunk·finish·whole)·한 번 업로드·접수 작업 다시 돌리기가 승인자에게 403, 메뉴 `시트 넣기`(영역 `intake`)는 총무만, 새 길드 안내 줄은 승인자에게 링크 없이, 총무 AI 대화창은 승인자에게 첨부 버튼 없음·파일은 403 `attachment_role_refused`. 조각 업로드 묶음의 행위자 검사는 `m.role = 'operator'`. SQL `063_operator_only_upload.sql`이 `ingest_enqueue_upload`·`ingest_upload_begin`·`ingest_upload_owned`를 본문 그대로 다시 만들고 역할 검사만 총무로 바꿨다.
- D105 몫은 게임 재화 1 단위: 시트 공식 초안(보상 기록·명단 바꿀 때 다시 계산, fixture 저장소도)이 엔진의 소수 몫을 줄마다 버림하고 나머지는 길드 잔여 줄(D15). 분배 금액이 1 단위가 아니면 지금처럼 `amount_not_whole`, 문장은 "원 단위" → "재화 1 단위".
- 시험: 새 `lib/approver-upload.test.mjs`(라우트·세션 묶음·메뉴), `lib/data/postgres-whole-shares.test.mjs`(Postgres 저장소 진입점, 가짜 SQL이 031처럼 bigint·잔여), 대화 라우트·창, 메뉴, 업로드 묶음 시험 보강. 새 나쁜 경우 시험은 옛 코드에서 실패한다. 로컬 버리는 Postgres(001–061, 063)에서 `test_v07_upload_queue_remote`·`test_face_upload_queue`·업로드 live 시험 통과(승인자 업로드를 기대하던 경우를 고침).
## 2026-12-02 — 경매 낙찰가는 모두 길드 은행에서 (B11 필수, SQL 062, D99)
- min 결정(2026-12-02, "B11 필수"): 낙찰가는 낙찰자의 길드 은행 잔액에서 낸다. 우선 룰 낙찰(스킬류 = 전투력 우선, 시작가)도 같다. 2026-11-30 QA 6차에서 잔액 62인 구성원이 전투력 우선으로 시작가 2000 아이템을 낙찰했고, 그 전에는 어떤 낙찰가도 은행에서 빠지지 않았다.
- `product/db/v07/062_auction_balance_required.sql`: `close_auction`(042 본문)이 전투력 순(같으면 공개 추첨 순서)으로 시작가 이상 잔액인 첫 사람을 낙찰자로 정한다. 못 내는 사람은 `balance_short_power`로 빠지고 다음 사람은 `fallback_power`, 아무도 못 내면 `no_payable`. 일반 경매의 B11은 그대로. 잔액은 개인 은행과 같은 합(`personal_balance`: 분배·시작 잔액·출금·경매). 낙찰마다 원장 `auction_payment` 음수 줄과 `auction_results.paid_from_bank`, 취소(`cancel_auction_result`)는 `auction_refund` 한 줄. 마감은 경매 줄과 입찰자 캐릭터 줄을 잠가 한 잔액으로 두 번 내지 못한다. `bank_personal_read`·`export_rows`·`rm_ledger_char_bank`가 두 종류를 센다.
- 면: `lib/bids/rules.js` 같은 규칙, 마감 카드(`closed-card.js`)가 「낙찰가는 …의 길드 은행 잔액에서 빠졌어요 (−가격)」, 취소면 돌려줬다는 줄, 062 전 마감이면 빠지지 않았다는 줄, 규칙별 건너뛴 사람 수를 적는다. 입찰 방법 접기에 은행에서 빠진다는 줄. 라벨 「경매 낙찰가」·「경매 취소 환불」. 픽스처 저장소도 같은 줄을 쓴다.
- 시험(고치기 전 실패): 벡터 `D99 …` 넷(`lib/bids/vectors.mjs`, JS와 로컬 Postgres가 같은 낙찰), `test_v07_auctions_remote.py`의 다섯(우선 낙찰자 잔액 부족 → 다음 전투력·차감은 실제 낙찰자만, 아무도 못 내면 `no_payable`·차감 없음, 일반 B11 그대로·자기 가격 차감, 취소 한 번 환불, 한 잔액으로 두 낙찰 못 함), `lib/data/bids-close.test.mjs` D99 넷, `closed-card.test.mjs` 둘. 로컬 버리는 Postgres(001–062).
- 플랜 24를 `goals/archive/plans/`로 옮겼다(배포 경로는 #85–#106).
- 적용 순서: 062 원격 적용 → 면 다시 배포. 062 전의 면은 그대로 돈다(새 열은 `to_jsonb`로 읽음).
## 2026-12-02 — 작업이 도는 동안의 기록 쓰기, 같은 파일 다시 올리기, 옛 실패 시험 (브랜치 claude/determined-pike-6d44b4, SQL 064)
- 문제 1(NEXT 0): #104 뒤 분석은 Modal 작업 함수 `run_job`에서 돌고 끝에 Volume을 commit하고, 웹 함수 `serve`는 기록·비율 쓰기마다 commit한다. Volume은 파일마다 마지막 commit이 남아서, 작업이 도는 동안 같은 길드의 `/records/calc`·`/policy/apply` 같은 쓰기가 200으로 답한 뒤 작업의 commit에 덮이거나(또는 쓰기가 작업의 새 `calc.sqlite`를 옛것으로 덮을) 수 있었다. 두 컨테이너의 Volume 보기를 흉내 낸 시험(`jobserver/test_write_guard.py` `FakeVolume`)으로 재현했다.
- 고침: 작업 서버의 길드 기록 쓰기 다섯(`/records/calc`, `/records/restore`, `/policy/apply`, `/policy/lift`, `/recalc`)은 작업 저장소의 길드 표지(SQL 064 `ingest_guild_job_mark`, SQLite도 같은 답)를 쓰기 앞뒤로 본다. 앞에서 그 길드(이 서버 runner)에 도는 작업이 있으면 아무것도 쓰지 않고 409 `job_running`. 쓰는 사이에 작업이 가져가지거나 끝났으면 컨테이너의 길드 파일(`calc.sqlite`와 곁 파일, `distribution_policy.json`)을 쓰기 전 사본으로 되돌리고 409 `job_started`(commit 없음). 같은 길드의 쓰기는 컨테이너 안에서 하나씩. 작업 함수는 Volume을 작업을 가져간 바로 뒤에 다시 읽는다(전에는 가져가기 전). 고른 까닭: 파일을 작업마다 나누거나 DB로 옮기는 것보다 바꾸는 곳이 작고, 쓰기를 조용히 잃지 않으며(못 쓰면 409와 「분석이 끝난 뒤 다시」), 작업 쪽 동작은 그대로다. 남은 창은 뒤 검사와 commit 사이(초 단위).
- 면: 기록 엔진의 409는 `job_running` 사유(「시트 분석이 도는 중이라 초안을 만들지 않았어요 … 분석이 끝난 뒤 다시 기록해 주세요」), 비율 적용·lift의 409는 「… 분석이 끝난 뒤 다시 눌러 주세요」.
- 비율 읽기: 2026-12-02 미리보기에서 다른 작업이 돌 때 분배 비율이 「작업 서버에 연결하지 못해」였던 것(#104 전, 웹 컨테이너가 그래프를 돌림)은 #104 뒤 웹 컨테이너가 작업을 돌리지 않아 사라졌다. 작업이 작업 함수(시험에서는 다른 스레드)에서 도는 동안 `GET /policy`가 2초 안에 200이고 같은 길드 적용은 409인 시험을 더했다.
- 문제 2(NEXT 3): 저장이 실패한 길드(060·#102 전)는 같은 파일을 다시 올리면 `unchanged`로 끝나 화면 저장을 다시 하지 않았다. 이제 `unchanged` 작업은 그 길드에 확정 해시 바인딩이 없으면(064 `ingest_job_binding_missing`) 마지막 확정 실행의 바인딩을 다시 저장한다(노드·모델 호출 없음, 그 실행 폴더의 글자 칸·이름). 064 `ingest_job_store_binding`은 `unchanged` 작업을 그 해시가 없을 때만 받고(`binding_present`), `ingest_job_binding_failed`는 `unchanged` 작업에도 남긴다. 접수 패널은 「변경 없음 · 화면에 다시 실음」/「변경 없음 · 화면에 못 실음」.
- 문제 3(옛 실패 시험, `wiki/findings.md`): `test_binding_store.py`의 `test_one_approval_also_attaches_the_power_and_a_blank_cell_stays_open`은 D94(숫자 없는 줄은 명단 후보가 아님) 뒤 기대가 낡았다. 빈 전투력 칸을 총무가 손으로 넣은 후보(bravo)에서 시험하도록 고쳤다(승인 → 전투력 없음·열린 칸 `blank`). `test_a_confirmed_upload_fills_the_fresh_guilds_screens`는 main에서 이미 통과. 나머지:
  - `product/service/test_face_ratio.py`: D95(050, 총무 혼자 적용) 뒤 낡은 기대(승인자가 적용)였다. 총무가 자기 초안을 적용하고 승인자·구성원은 403인 시험으로 고쳤다(이름 바뀜: `test_approver_cannot_apply_ratios`, `test_propose_then_the_operator_applies_the_adjustment_alone`). 남은 초안이 `#ratio-new`를 숨겨 생기던 연쇄 실패 둘도 사라졌다.
  - `product/service/test_ingest_contract.py`: `power_unresolved`는 049가 이미 허용 목록에 넣었는데 시험이 039를 최신 목록으로 박아 두었다. 이제 `APPLY_FILES` 순서로 `ingest_issues_kind_check`를 고치는 파일을 모두 읽어 가장 새 목록이 이슈 목록과 같은지, 뒤 파일이 앞의 종류를 빼지 않는지 본다.
  - `product/face/lib/data/sheet-binding.live.test.mjs`: 051(D96) 뒤 캐릭터 없는 구성원은 표를 받지 않는다. 구성원은 블록 0·이름 없음·`member_scope.hidden_screens`로 「확정됨」 판정을 보는 시험으로 고쳤다.
  - `product/face/lib/data/postgres-calc.live.test.mjs`의 처음 둘: 54bdf40(2026-11-29)이 지운 로컬 `record_calc make-demo` 경로를 썼다. 면 → 작업 서버 엔진 → `create_calc_draft` 경로는 그대로라 지우지 않고 가짜 작업 서버(fetch)로 바꿨다.
  - `test_face_upload_queue.py`: 코드 문제 없음(로컬 Postgres 001–061+064, `guildops_app login`으로 15개 통과).
  - `jobserver/test_pgstore.py`의 셋(정체 작업 되돌리기): #104가 정체 창을 70분으로 바꾼 뒤에도 11분 묵힌 작업을 썼다. `STALE_MINUTES + 1`로 고쳤다.
- 시험: `jobserver/test_write_guard.py` 8개(고치기 전 7개 실패), `test_binding_store.py` 새 3개(로컬 Postgres 001–061 + 064), 면 `engine-client.test.mjs`·`approve.test.mjs`·`binding-store-failed.test.mjs`. REQUIREMENTS R286–R291. 계약·`VERSION`은 그대로.
- 배포 순서(병합 뒤 감독): 064 원격 적용 → `product/bin/guildops-modal deploy` → 면(Vercel) 다시 배포. 064 전에 새 작업 서버를 배포하면 기록 쓰기가 503 `store_unavailable`이 된다(함수 없음).

## 2026-12-02 — 실제 시트 미리보기 풀플로우 문서 (감독 세션)

- 세션 노트 `goals/streams/QA-2026-12-02.md`: 실제 제우스·히트2 워크북으로 미리보기(Vercel → Modal → API · Supabase)에서 총무 → 승인자 → 구성원 7단계. 찾고 고친 것 #102(060)·#103·#104·#105·#106(061), 고친 뒤 결과(개수·시간만). `NEXT.md` 「지금」·「다음 손」을 병합·적용·배포 뒤 상태로 다시 썼고(min이 정할 것에 승인자의 시트 넣기 추가), `wiki/status.md`의 2026-12-02 줄을 병합 상태로 고쳤다. 문서만.

## 2026-12-02 — 총무 AI가 길 안내 답을 막지 않는다 (브랜치 claude/happy-rhodes-dfb24d, 새 SQL 없음)

- 프리뷰 실제 시트 시험(2026-12-02)에서 Hit2 길드 총무가 "시트 넣었는데, 구성원 몫은 어디서 보나요?"라고 물으면 정해진 안전 문장("이 답은 보여 드릴 수 없어서 막았어요…")만 받았다. 같은 질문에 Zeus 길드는 내 현황 / 은행관리 › 정산 내역 / 개인 은행으로 바르게 안내했다.
- 원인: 작업 서버 답 검사 `check_reply`의 워크북 단어 검사가 시트 탭 이름의 허용 어휘 밖 단어를 답 전체에서 글자 그대로(부분 문자열) 찾았다. 두 글자 탭 단어가 규범이 쓰라고 한 화면 이름 안에 들어 있으면(예: 탭 단어 「관리」가 「은행관리」 안, 닉네임 같은 「성원」이 「구성원」 안) 길 안내 답이 `workbook_word`로 막혔다. 길드마다 탭 이름이 달라 한쪽만 막혔다. 실제 탭 이름은 열어 보지 않았고 합성 탭 이름으로 같은 막힘을 재현했다.
- 고침(`ax-agent/jobserver/chat_guard.py` `reply_leaks`): 답의 낱말(토큰)마다 본다. 제품이 스스로 쓰는 낱말(규범·정해진 문장·화면 지도 `GUILD_SHEET_SCREENS`)은 세지 않는다. 세 글자 이상 워크북 단어는 낱말 어디에 있어도 센다(「보탐홍길동」, 단어 해시로도). 두 글자 워크북 단어는 낱말이 시작하는 자리(낱말 처음, 또는 제품·허용 어휘 낱말 바로 뒤)에서만 세고, 같은 자리에서 더 긴 제품·허용 어휘 낱말이 시작하면 세지 않는다(「성원님」은 막고 「구성원별」은 통과). 프롬프트 쪽 누출 검사(`assert_no_leak`)와 총무 글 가리기는 그대로다.
- 막힐 때도 어디를 볼지 말한다: 규범 팩 `operator-chat-norms-v3`의 `safe_sentence`가 구성원 몫(내 현황, 은행관리 › 정산 내역, 은행관리 › 개인 은행)과 이름·전투력·참여(길드관리 › 명단) 자리를 적는다. 면의 `boundary.json` 사본도 같다.
- 시험: `jobserver/test_chat.py` `NavigationAnswerTest` 5개(합성 확정 시트의 탭 「성원 보탐」·「인원 관리」에서 길 안내 답이 통과, 고치기 전 `workbook_word`로 실패 · 같은 단어가 이름으로 쓰이면 여전히 막힘 · 화면 지도 문장은 단어·해시 모두 통과 · 세 글자 이름은 붙어 있어도 막힘 · 안전 문장이 화면을 말함). REQUIREMENTS R259–R261. 계약·`VERSION`은 그대로다. Modal 다시 배포가 있어야 배포 경로에 반영된다.
## 2026-12-02 — 구성원의 기여·입출금·지원은 자기 줄만 (브랜치 claude/youthful-lichterman-8f4b82, SQL 061, D96)
- 실제 시트 프리뷰(제우스, 캐릭터 하나가 연결된 구성원, 서버 HTML의 개수만): 길드관리 › 기여에 명단 전원(다른 이름 76)의 이름·포인트, 은행관리 › 입출금에 반영된 보상의 다른 참석자 이름(표 안 버튼과 RSC). 나머지 화면(내 현황, 분배 비율, 원본 보기 칸, 은행 분배·개인·판매·지원·검산·창고, 메모, 입찰)은 0.
- 고침: `product/db/v07/061_member_contribution_ledger_own.sql`이 `face_read`(029 본문 그대로)를 다시 만들어 구성원에게 기여는 자기가 주인인 캐릭터 줄만, 입출금·지원은 자기 캐릭터 줄과 캐릭터 없는 길드 줄만 준다. 지원(`adjustment`)도 같은 모양이라 같이 막았다. 총무·승인자, 명단, 합계, 길드창고는 그대로. 로컬 픽스처 저장소의 기여도 같은 규칙.
- 시험(고치기 전 실패): `product/face/lib/data/member-privacy.live.test.mjs`(로컬 Postgres, 합성 길드 캐릭터 다섯·참석자 다섯의 반영된 보상, `lib/query.js`의 모든 메인 영역·탭과 `binding_screen_read`·`export_rows`를 훑음), `face-read.test.mjs`의 픽스처 훑기. R259–R261.
- 관찰만(바꾸지 않음): 원본 보기의 탭 이름 목록은 시트 탭 제목 그대로라 구성원 닉네임이 들어 있을 수 있다.
- 적용 순서: 061 원격 적용(면 다시 배포는 필요 없음, 읽기 함수만). 061 전의 면은 그대로 돈다.

## 2026-12-02 — 큰 시트는 Modal 작업 함수에서 끝까지 (브랜치 claude/gracious-elion-de1066, 새 SQL 없음)

- 배포 미리보기(2026-12-02)에서 Zeus 크기 실제 워크북(7.8 MB, 계산 칸 약 2만5천)이 끝나지 않았다. 노드 시간 evidence 9.5초·findings 49.7초·structure 92.6초·human_packet 25.3초 뒤 `implement`가 시작했고(같은 시트 로컬 79초), 약 15분 뒤 Modal 컨테이너는 없는데 작업 줄은 `running/implement`였다. 원인: 그래프가 깨우기 요청 안에서 돌았고(`GUILDOPS_WAKE_DRAIN_SECONDS` 780, 요청 한도 900초) 함수에 `cpu`·`memory`가 없어 Modal 기본 몫(코어 일부)으로 돌았다. 요청이 900초에 끊기며 컨테이너가 내려갔다.
- 고침: `modal_app.py`에 작업 함수 `run_job`(같은 이미지·Volume·Secret, 3600초, CPU 4, 메모리 4096 MB, 컨테이너 하나, 재시도 없음). 깨우기는 정리 뒤 `run_job.spawn()`하고 바로 답한다. 호출 하나 = Volume reload → 작업 하나(044 가져가기 그대로, 길드당 하나) → commit → 작업을 돌렸으면 다음 호출. 웹 함수는 일꾼 스레드를 띄우지 않고(CPU 1·2048 MB를 적음) 기록·정책 요청 앞에서 Volume을 reload한다. 로컬 서버는 그대로.
- 정체 창: 10분 → 70분(`GUILDOPS_JOB_STALE_MINUTES`). 작업 한도(60분)보다 짧으면 배포 설정이 거절한다(살아 있는 작업을 되돌리지 않도록). 접수 패널은 같은 70분이 지나면 「평소보다 오래 걸리고 있어요 … 새로 고치면 다시 대기열」을 붙인다(`lib/jobs/db-view.js`).
- `implement`: 수식 그래프를 세 번(서비스 계획·분배 정책·기록 배치) 만들던 것을 한 번으로. 확정 해시 같음. 합성 큰 시트 측정과 남은 제곱 부분은 `wiki/findings.md` 2026-12-02 「implement 시간」.
- 합성 생성기 `examples/ax-agent/workbooks/big_shape.py --lookups`: 줄마다 열 전체를 읽는 COUNTIF/SUMIF 열(기본은 꺼짐, 기존 출력 그대로).
- 시험: `jobserver/test_modal_app.py` 새 9개(작업 함수 cpu·memory·한도, 요청 안에서 30초 작업이 돌지 않음, 띄우기 실패 503, reload 경로, 작업 하나·commit·다음 호출, 정체 창 > 한도·설정, 면과 같은 창, 창 안의 작업은 되돌리지 않음), `pipeline/test_speed.py`(implement 그래프 한 번, 고치기 전 3번으로 실패), 면 `live-poll.test.mjs`·`db-view.test.mjs`. REQUIREMENTS R255–R258.
## 2026-12-02 — 배포 면 보상 등록 500 (브랜치 claude/busy-keller-f59491, 면만)

- 프리뷰 실제 시트 시험에서 `GET /g/<길드>?area=raid`가 500이었다(`ENOENT … /vercel/path0/ax-agent/feature-context/features/screenshot-read/games/zeus.json`). `lib/screenshot/profile.js`가 팩을 `import.meta.url`에서 계산한 경로로 `readFileSync`했는데, 그 팩은 Vercel 루트 `product/face` 밖이라 함수에 없다(`outputFileTracingIncludes`도 도움이 안 됐다, #94의 대화창 JSON과 같은 종류). 로컬은 저장소가 있어 안 보였다.
- 고침: `scripts/sync-screenshot-pack.mjs`가 팩(README, `schema.json`, `games/*.json`)을 글자 그대로 `lib/screenshot/pack.generated.js`로 옮기고(`npm run sync-pack`, `prebuild`), `profile.js`는 그 모듈을 import한다(실행 중 `fs` 없음). 같은 모양이던 `lib/data/validate.js`(`face_read` 스키마, 운영에서는 기본 꺼짐)도 정적 JSON import로 바꿨다. `next.config.mjs`의 추적 목록 줄은 뺐다(`intake_rules.json`은 이미 정적 import).
- 시험: `lib/screenshot/pack.test.mjs`(생성 모듈이 팩과 다르면 실패, 프로필·지시 절·스키마가 팩과 같음), `lib/runtime-json-traced.test.mjs`(출시 코드가 저장소 파일을 디스크에서 읽으면 실패, 옛 `profile.js`·`validate.js` 모양에서 실패). 빌드된 `/g/[guild]` 서버 청크에 게임 프로필 값이 있는 것을 확인했다. R252–R254. 계약·`VERSION`은 그대로다. 프리뷰 다시 배포는 병합 뒤 감독 세션.

## 2026-12-02 — 같은 길드의 다음 업로드도 화면에 싣는다 (브랜치 claude/reupload-binding-dup-c89c84, SQL 060)

- 배포 프리뷰(Modal, 2026-12-02)에서 합성 길드 `g-syn-web3`에 합성 워크북 셋을 차례로 올렸더니 셋째가 확정됐는데 화면 저장이 실패했다(요약 `binding_store.code` `error__duplicate_key_value_violates_uniq`, 40자에서 잘림; 작업 로그는 code를 버림). 접수 패널은 그대로 「확정됨」이어서 총무는 화면이 앞 시트 그대로인 줄 몰랐다.
- 원인: 길드 작업 폴더의 `calc.sqlite`는 그 폴더가 돌린 모든 정의를 남기는데 `binding_load.build_payload`가 정의를 가리지 않고 전부 읽었다. 둘째 저장에 이미 첫 시트의 칸이 섞여 들어갔고, 둘째와 셋째가 같은 탭을 쓰자 한 묶음에 같은 칸이 두 번 들어가 `calc_results`의 (정의, 탭, 행, 열) 키에서 통째로 거절됐다. 2026-12-01 기록은 "Modal처럼 폴더가 새로 시작하면 생기지 않는다"였지만 Modal도 폴더를 이어 썼다.
- 고침: `build_payload`와 로컬 화면 읽기 `binding_view.py`가 확정된 정의의 줄만 읽는다(`definition_cells`, 없으면 `definition_missing`). 060 `ingest_job_store_binding`은 한 칸이 두 번(`duplicate_cell`)이나 같은 항목 id가 두 번(`duplicate_item`)이면 아무것도 쓰기 전에 이름으로 거절한다(고르지 않는다: 둘 중 하나가 다른 시트의 값일 수 있다). 다음 업로드는 길드의 가장 새 바인딩이 되고 화면은 그것을 읽는다. 명단 후보·제외한 이름·캐릭터·전투력 기록은 지우지 않는다.
- 실패가 보인다: 060 `ingest_job_binding_failed`가 코드 전체(80자, 예 `db_sql:duplicate_key_value_violates_unique_constraint`)와 깨진 제약 이름(식별자, 값 아님)을 요약에 남긴다(060 없는 DB에는 048 짧은 꼴로 보낸다). 작업 로그 `worker_error where=binding`도 code·cause·`constraint`를 남긴다. 접수 패널은 `binding_store.status = failed`이면 「확정됨 · 화면에 못 실음」과 처리할 것 "시트는 확정됐지만 화면에 싣지 못했어요 … 다시 시도하거나 총무가 확인해 주세요"(오류 코드)를 보인다.
- 시험(고치기 전 코드에서 실패): `ax-agent/jobserver/test_binding_store.py` 새 시험 5개(서로 다른 시트 셋 차례로 → 모두 저장·화면은 가장 새 것, 같은 시트 두 번 → `unchanged`·오류 없음, 바뀐 판, `duplicate_cell`·`duplicate_item` 거절, 코드·제약 이름), `product/service/test_binding_payload_definition.py`, `product/service/test_binding_view.py`(시험 틀을 실제 `calc.sqlite` 모양으로), `product/face/lib/jobs/binding-store-failed.test.mjs`. R249–R251. 계약·`VERSION`은 그대로다. 원격 적용은 감독 세션이 병합 뒤 한다.

## 2026-12-02 — 초대로 구성원↔캐릭터 연결 (브랜치 claude/invite-links-character-e3bc9d, SQL 059, D98)

- 구성원은 명단 캐릭터의 주인일 때만 자기 몫·은행·시트 자기 줄을 본다. 화면에서 만든 초대는 캐릭터를 싣지 않아 모든 구성원이 "내 캐릭터가 아직 연결되지 않았어요"였고 나중에 연결할 길도 없었다(걷기 시험은 초대 줄을 직접 넣어 가렸다).
- 초대 폼: 구성원 초대에 「연결할 캐릭터」(주인 없는 캐릭터 · 전투력, 「나중에 연결」, 12개 넘으면 찾기 칸). 라우트와 `insert_invite`가 다른 길드·주인 있는 캐릭터를 거절한다. `redeem_invite_create_session`은 캐릭터를 잠그고 그사이 주인이 생겼으면 거절한다(409 "이 캐릭터는 이미 다른 사람과 연결됐어요. 총무에게 새 초대를 받아요."). 주인이 있는 캐릭터의 초대로 그 주인으로 들어가던 019 길을 없앴다.
- 명단 › 「구성원 연결」(총무만): 캐릭터 없는 구성원을 주인 없는 캐릭터에 연결, 확인 칸 뒤 끊기(`POST /g/[guild]/members`, `link_member_character`·`unlink_member_character`, 감사 `character_linked`·`character_unlinked`). 이름으로 맞추지 않는다(D93).
- 시험(059 없는 DB에서 실패): `product/face/lib/data/invite-character.live.test.mjs`(로컬 Postgres, 출시 라우트·저장소·`redeem_invite_create_session`), `product/face/lib/member-link.test.mjs`. R245–R248. 계약·`VERSION`은 그대로다. 원격 적용은 감독 세션이 병합 뒤 한다.

## 2026-12-02 — 배포 경로 시험 마무리 문서 (감독 세션)

- 세션 노트 `goals/streams/QA-2026-12-01.md`에 배포 경로 시험(#85–#99에서 찾고 고친 것, 최종 확인)을 더하고, `NEXT.md`의 「지금」·「다음 손」을 병합 뒤 상태로 다시 썼다(min이 정할 것: 구성원 명단 공개 범위, D96 공백 다듬기). 문서만.

## 2026-12-01 — 구성원: 나란히 놓인 묶음과 근거 (브랜치 claude/member-privacy-groups-3b5c66, SQL 058)

- 프리뷰 재시험(합성 길드 `g-syn-web3`, 구성원 `synthetic-party1-f`)에서 원본 보기 「합성 공명방 편성」(한 줄에 네 공명방)의 자기 줄에 다른 세 공명방 이름이 보였고, 「근거」 펼침에 다른 구성원이 보였다(D96 위반). 다른 공명방 이름은 아직 캐릭터가 아니어서 056의 "아는 이름" 검사로는 잡히지 않았다.
- 058 `binding_screen_read`(구성원 쪽만): 첫 이름 줄 위에서 같은 라벨이 두 열 이상에 있는 줄을 라벨 줄로 보고, 이름 열 라벨의 열들을 묶음으로, 같은 자리에 같은 라벨이 되풀이되는 열을 묶음 칸으로 본다. 구성원은 자기 이름이 있는 묶음 칸만 받는다(합계 줄 없음). 묶음을 못 가르는 표와 라벨 줄 없이 다른 열에 아는 이름이 있는 표는 운영진만 본다. 구성원 블록의 `cells`(근거)는 보여 주는 칸 주소만(`own: true`). 운영진은 그대로다. 로컬 `binding_view.py`도 같은 규칙(`test_binding_parity`에 나란히 묶음 표 추가).
- 면: 근거는 칸 주소가 아닌 글자를 버리고(`evidenceCells`), 구성원에게 "내 칸 … 다른 길드원 칸은 보여 주지 않아요"를 보인다.
- 시험(056 본문·옛 `binding_view.py`에서 실패): `ax-agent/jobserver/test_binding_store.py` 새 시험 4개(`power_shapes.hit2_parties`), `product/service/test_binding_view.py` 3개, `product/service/test_binding_parity.py`, `product/face/lib/binding/member-source.test.mjs`. R241–R244. 계약·`VERSION`은 그대로다. 원격 적용은 감독 세션이 병합 뒤 한다.

## 2026-12-01 — 호스팅 재시험 작은 문제 셋 (브랜치 claude/intake-seconds-wording-89663b, 새 SQL 없음)

- 합성 길드의 배포 프리뷰 재시험(2026-12-01)에서 남은 것. 항목마다 커밋 하나. 면만 바꿨고 배포·SQL 없음.
- 분석 중 21초 동안 같은 글이던 것: 실시간 줄(현재 단계·초)이 닫힌 「접수 작업 자세히 보기」 안에만 있었다. 시트 넣기 폼 위 접수 줄(`JobLine`)이 같은 `JobLive`를 그 아래에 그려 도는 작업은 "지금 단계: … · N초째", 대기 중인 작업은 "작업 서버가 가져가기를 기다려요 · N초째"를 1초마다 센다(R238). 시계 계산을 `liveClockText`로 뺐다.
- 접수 「알아 둘 것」은 "비율 칸에 이름을 못 붙였다", 분배 비율은 "조정할 수 있는 비율 칸이 없다"로 서로 맞지 않았다. 이제 한 문장(`lib/ratio/sheet-fact.js`)을 둘이 같이 쓰고 서로를 가리킨다(R239). 접수 항목의 "남은 것" 둘째 설명과 적용 뒤 문장 교체를 없앴다.
- 총무 AI 빈 화면: 확정된 시트가 있는 길드는 "시트가 들어와 있어요"와 물어볼 것을 보인다(R240, `hasSheet`). 전체 화면 페이지(`app/g/[guild]/operator-chat/page.js`)는 이 PR이 건드리지 않아 아직 `hasSheet`를 넘기지 않는다.
- 하지 않은 것: 총무 AI가 구성원 몫에서 내 현황을 말하게 하는 것은 이미 main에 있다(`norms.md` 화면 지도 줄, `chat_guard.py`의 `GUILD_SHEET_SCREENS["내 현황"]`, `ax-agent/jobserver/test_chat.py`). 재시험의 그 답에도 "내 현황에서 내 몫"이 있었다(PARTIAL의 사유는 "비율은 총무 혼자 적용"을 말하지 않은 것).
- 시험: `lib/jobs/intake-line-live.test.mjs`, `lib/jobs/ratio-note.test.mjs`, `lib/small-ui-5-intake-groups.test.mjs`, `features/operator-chat/client/widget.test.mjs`.

## 2026-12-01 — 구성원 자기 줄과 시트 분석 모델 호출 기록 (브랜치 claude/member-row-usage-log-d9ca44, SQL 056·057)

- 호스팅 프리뷰 걷기(2026-12-01)의 두 데이터 경로 공백을 닫았다. 원격 적용은 감독 세션이 병합 뒤 한다.
- 056(D96 보완): 바인딩 저장이 계산 칸(숫자)만 두어서 표의 이름·머리글·합계·잠정 메모가 DB에 없었다. 캐릭터가 있는 구성원도 원본 보기에서 자기 줄을 받지 못했다(051이 이름 열을 못 찾음). 그래프 implement가 확정 결과가 보여 주는 줄의 글자 칸을 `sheet_labels.json`(런·길드 폴더)에 쓰고, 작업 서버가 계산 행과 함께 `binding_labels`에 넣는다(같은 정의는 지우고 다시, 옛 업로드 이름이 남지 않음). `binding_screen_read`는 이름을 앞뒤 공백만 떼고 정확히 비교하고, 표 안에 이름 열이 없으면(분배 결과 열) 같은 줄의 다른 열에서 찾는다. 총무·승인자 규칙은 그대로이고 표에 이름이 보인다. 로컬 `binding_view.py`·`binding_load.py`도 같은 규칙(`test_binding_parity`).
- 057(D64): 시트 분석의 모델 호출이 `summary.cost`에만 있었다. 작업 서버가 실행마다 호출을 모아(`pipeline/call_log.py`, 러너의 `UsageMeter.add`) 작업 행 뒤에 호출마다 `model_usage_logs` 한 줄을 쓴다(`ingest_job_record_model_calls`, feature `mapping`, 노드·`job_id`·`call_index`). 실패한 `claude -p` 호출도 코드로 남는다. 쓰기 실패는 작업 결과를 바꾸지 않는다.
- 시험: `ax-agent/jobserver/test_binding_store.py`(expectedFailure였던 구성원 자기 줄 시험을 살림, power_shapes 주간 표의 `synthetic-week-echo`, 공백·비슷한 이름, 같은 정의 다시 저장), `ax-agent/jobserver/test_model_usage_log.py`, `product/service/test_binding_parity.py`. R236–R237. 계약·`VERSION`은 그대로다.
## 2026-12-01 — 배포 면 총무 AI: 대화 저장소를 작업 서버로 (브랜치 claude/hosted-chat-store-8d2ac0, SQL 없음)
- #94 뒤 프리뷰에서 목록(GET)은 200인데 대화 만들기·보내기(POST)가 모두 500이었다: `ENOENT mkdir '/var/task/product/var'`. 면이 대화를 로컬 `var/operator-chat/`에 썼고 Vercel 함수는 디스크에 쓸 수 없다. D92가 정한 저장소(작업 서버의 Volume)가 만들어져 있지 않았다.
- 작업 서버 `ax-agent/jobserver/chat_store.py`: 작업 토큰 뒤의 `/chat/conversations`(목록·만들기), `/chat/conversations/{id}`(읽기·저장·지우기), `/{id}/words`(워크북 단어 sha256·길이). 길드와 세션 사용자(`owner`)마다 폴더가 따로라 다른 길드·사용자의 대화는 404, 요청과 다른 길드·사용자를 적은 문서는 422, 가리지 않은 문서(`raw_headers`, 이름≠라벨, 로컬 경로)는 422 `unmasked_doc`. 자리는 작업 서버의 대화 폴더(`store/`, Modal은 `/data/operator-chat/server/store`). Volume 커밋을 POST뿐 아니라 PUT·DELETE 뒤에도 한다.
- 면: `chatStoreKind` — 작업 서버가 있으면 `engine/remote-store.js`, Vercel인데 없으면 아무것도 쓰지 않고 503 `chat_store_off`, 둘 다 아니면 로컬 파일 저장소. 작업 서버로 가는 문서는 다시 가린다(탭 이름 = 가린 라벨, 총무 머리글·파일 이름·경로 없음). 워크북 단어는 해시만 두고 다음 턴의 총무 글은 그 해시로 가린다(`engine/secrets.js`). 대화는 세션 사용자마다 따로(로컬 파일 저장소도). 저장소가 답하지 않으면 한국어 503.
- 사용량: `operator_chat` 줄이 `input_tokens: 2`였다(프롬프트 캐시가 나머지를 캐시 읽기·쓰기로 셈). 이제 `input_tokens`는 프롬프트 전체, 캐시 두 부분은 제 칸, 비용도 캐시 포함(`claude -p`는 `total_cost_usd`, 없으면 `modelUsage` 합; API는 가격표, 날짜 붙은 모델 id는 요청한 id로). 하루 토큰 한도와 `done.usage`도 같은 합.
- 보내기 실패는 쓴 글과 파일을 입력창에 되돌리고 까닭을 한국어로 말한다(`client/send.js`). 플랫폼 오류 페이지도 날것으로 보이지 않는다.
- 시험(옛 코드에서 실패): `features/operator-chat/server/hosted-store.test.mjs`(모의 Vercel에서 디스크 쓰기 0, 저장은 작업 서버로, 다른 사용자·길드 404, 가린 문서만), `client/send.test.mjs`, `ax-agent/jobserver/test_chat_store.py`, `test_chat.py` `UsageTokensTest`(두 모양의 가짜 사용량). R229–R232. 계약·`VERSION`·SQL은 그대로다. 배포(Modal·Vercel 다시 배포)는 감독 세션.
- 알려진 것: 배포 화면에서 다시 연 대화는 탭 이름을 가린 라벨로 보인다(원래 이름은 작업 서버로 가지 않는다). 사용자 칸이 없던 예전 로컬 대화는 목록에 나오지 않는다. 배포 화면은 첨부 파일을 보관하지 않아, 대기열에 넣기 전에 멈춘 분석을 '다시'로 이을 수 없다(다시 올리라는 문장).
## 2026-12-01 — 시트 넣기·접수 작업 패널 호스팅 시험 3건 (브랜치 claude/intake-auto-refresh-8957e8, 새 SQL 없음)
- 합성 길드의 배포 프리뷰 시험에서 나온 것. 항목마다 커밋 하나. 배포·SQL 없음.
- 대기 중 작업이 새로 고침 전까지 "대기 중"이던 것: 패널이 상태 한 줄을 3초부터 15초까지 늦춰 가며 읽고(숨은 탭 멈춤, 끝나면 멈춤) 상태가 바뀔 때만 페이지를 다시 불러온다. 대기도 초를 센다. 읽기 길 `GET /g/<길드>/jobs/<작업>/status`는 총무·승인자만, 요약·이슈 없이 상태·단계·초만. 이전 `StepClock`의 10초마다 전체 다시 읽기(그때마다 작업 서버를 깨움)는 이 읽기로 바뀌었다.
- 「알아 둘 것」 분배 비율 항목: "서비스가 이미 적용했어요… 시트 계산대로 적용됐어요"는 비율을 적용하기 전에는 사실이 아니었다. 이제 시트의 계산이 저장됐다는 것과 비율은 총무가 적용하기 전이라는 것(링크 포함), 적용 뒤에는 적용했다는 것을 말한다(D95).
- 빈 길드 홈 배너: 문장 전체가 시트 넣기 링크.
- 총무 AI 빈 화면 "길드 시트를 넣어 시작해요"는 `operator-chat/client/OperatorChat.js`의 고정 문구라(길드의 시트 상태를 읽지 않음) 이 PR이 건드리지 않는다. 대화 세션이 볼 일이다.
- 시험: `lib/jobs/live-poll.test.mjs`, `lib/jobs/ratio-note.test.mjs`, `lib/fresh-banner.test.mjs`, `lib/data/ingest-postgres.test.mjs`(R229–R231).

## 2026-12-01 — 배포 면 총무 AI 500, 두 번째 (감독 세션, 프리뷰 시험)

- #93(추적 목록에 JSON 추가) 뒤에도 프리뷰에서 같은 `Cannot find module './boundary.json'`. 실행 중 `require`로 읽는 JSON은 추적 목록에 넣어도 함수에서 그 경로에 없었다. `boundary.js`·`redact.js`를 정적 JSON import(`with { type: "json" }`)로 바꿔 번들러가 코드에 넣게 했고(빌드 청크에서 확인), 추적 목록 줄은 뺐다. 시험은 출하 코드에 실행 중 JSON require가 다시 생기면 실패한다.

## 2026-12-01 — 배포 면 총무 AI 500 (감독 세션, 프리뷰 시험)

- 프리뷰에서 총무 AI가 모두 500이었다: `operator-chat/engine/boundary.js`가 `createRequire`로 읽는 `boundary.json`(과 `redact.js`의 `vectors.json`)을 Next 파일 추적이 보지 못해 Vercel 함수에 들어가지 않았다(`MODULE_NOT_FOUND`). `next.config.mjs` `outputFileTracingIncludes`에 두 파일을 넣고, `createRequire`로 읽는 JSON이 모두 그 목록에 있는지 보는 시험(`lib/runtime-json-traced.test.mjs`, 옛 설정에서 실패)을 더했다. 빌드의 해당 경로 추적 파일에 두 JSON이 들어간 것을 확인했다.

## 2026-12-01 — Modal 이미지에 화면 지도 파일 (감독 세션, 프리뷰 시험)

- 배포 경로 시험에서 Modal 작업 서버의 화면 저장(048)이 `FileNotFoundError`로 실패했다(작업은 확정, 화면·명단 후보는 빔). 저장이 읽는 `product/face/lib/binding/screen-map.json`이 이미지에 없었다. `modal_app.MOUNTS`에 더하고, 작업 서버가 폴더 밖에서 읽는 파일이 모두 올라가는지 보는 시험을 더했다(옛 목록에서 실패). 로컬 작업 서버는 저장소 전체가 있어 안 보였다.

## 2026-12-01 — QA 스킬 apply-sql.sh 실패 판정 (감독 세션)

- CLI가 실패해도 `pipefail` 때문에 "applied"로 넘어가던 것을 고쳤다: CLI 종료 코드와 출력(`"_tag":"Error"`)을 둘 다 본다. 원격 055 적용 때 발견. 도구만.

## 2026-12-01 — 속도: 큰 워크북 분석과 시트 넣기 (브랜치 claude/speed-4c92d4, 새 SQL 없음)

- 실제 시트 시험의 두 느림(분석 7–13분 중 `evidence` 179초·`findings` 285초는 모델 호출 없음, 12 KB 업로드 16–20초)을 합성 워크북으로 재현해 원인을 찾고 고쳤다. 측정은 `wiki/findings.md` 2026-12-01 「속도」.
- 분석: (1) 서식만 있는 빈 칸(`<c r=".." s=".."/>`, 실제 책의 2000 × 1216 범위 240만 칸)을 XML을 파싱하기 전에 정규식 한 번으로 빼고 좌표만 줄 구간으로 둔다(`sheet_inventory.split_bare_cells`). 탭 크기·계산 정의의 입력 범위는 그대로 센다. 배열 수식 범위에 걸리거나 주소가 겹치는 탭은 예전 방식으로 다시 읽는다. (2) `compact_coords`를 줄 구간 위의 같은 탐욕 덮기로. (3) 엔진의 참조 자르기는 정렬된 수식 행에서 이분 탐색(열마다 전체 훑기였음), 의존 정렬의 목록 포함 검사는 집합으로(둘 다 수식 수의 제곱). (4) `findings`는 `evidence`가 읽은 워크북을 다시 읽지 않는다(이어 돈 실행은 다시 읽고 같은 보고서). (5) structure·human_packet의 입력 블록(`triage.input_blocks_for_tab`), 블록 머리글, 계획의 범위 칸, 바인딩 검사(`check_node_output`)가 입력 범위를 칸으로 펼치지 않고 사각형 경계·줄 구간으로 본다.
- 결과는 그대로다: 합성 21권에서 그래프 전체(모델 없음)의 상태·확정 해시(확정 3권)·정의 해시·이슈·바인딩 항목이 같고, 같은 21권(큰 책 모양 세 크기, 합성 레이아웃 사례, 전투력 책, 예시 실행 책, 빈 칸 경계 사례 셋)에서 인벤토리·충실도 보고서·계산 정의 해시·계산 값·상태·입력·묶음이 바뀌기 전과 같다(`examples/ax-agent/workbooks/speed_golden.py`). 기존 시험 결과도 같다.
- 업로드: (1) 조각 업로드의 단계마다 문장 묶음 하나(단순 프로토콜, 왕복 한 번): 역할, 쿠키 세션의 사용자, 총무·승인자 확인을 행위자 식으로 넣은 052 함수. 면이 세션을 두 번·길드·멤버십을 따로 읽던 다섯 트랜잭션이 없어졌다. 값은 `lib/data/sql-literal.js`의 엄격한 글자 집합을 통과한 것만 글로 들어간다. (2) 1 MiB 이하 파일은 `step=whole` 요청 하나(044 함수 그대로). (3) 깨우기는 0.3초만 기다린다(작업 서버가 요청 안에서 대기열을 비워 늘 2.5초를 다 썼음). (4) 모든 `asUser` 트랜잭션의 설정 두 문장을 인자 없이 본문 첫 문장과 같이 보낸다(한 문장 본문 7 → 4 왕복).
- 측정(이 맥, 합성): 큰 책 모양에서 같은 도구로 앞뒤 evidence 44.1 → 7.0초, findings 214.4 → 3.3초, 최대 메모리 1.35 → 0.82 GB(기계가 더 바빴던 첫 측정은 59.0 → 5.2초·331.1 → 2.0초). 그래프 전체(모델 없음) 226.8 → 8.4초: structure 10.7 → 0.6초, human_packet 8.3 → 0.1초. 업로드(로컬 Postgres 17 + 60 ms 왕복 프록시, 실제 `next dev` 라우트): 12 KB 9.4초·107 왕복 → 0.38초·1 왕복(한 요청), 3 MiB 14.2초·177 왕복 → 0.94초·6 왕복, 단계마다 35 → 1 왕복(finish 2). 다시 재는 도구 `product/bin/guildops-analysis-timing`, `product/bin/guildops-upload-bench`.
- 시험: `product/service/test_speed.py`(옛 코드에서 실패: 4배 행에 16.6배 시간, 빈 칸이 셀 항목), `ax-agent/pipeline/test_speed.py`, 면 `lib/data/upload-batch.test.mjs`·`upload-batch.live.test.mjs`·`sql-literal.test.mjs`, `lib/jobs/wake-soon.test.mjs`, `features/intake/one-request.test.mjs`. R222–R228. 계약·`VERSION`은 그대로다.
## 2026-12-01 — GuildOps 전용 Supabase CLI 토큰 (감독 세션, min 지시)
- Supabase CLI 3.4가 원격 변경에 `--yes`와 접근 토큰을 요구한다. min: 이 토큰은 GuildOps에서만 쓰고 따로 관리한다(이 맥의 다른 프로젝트와 같이 쓰는 전역 `supabase login`이 아님). `product/bin/guildops-wire-supabase`(숨김 입력 → `var/secrets/supabase.env`, 600)로 토큰을 한 번 넣고, `product/bin/guildops-supabase`가 그 토큰을 이 프로세스 환경으로만 넘긴다(연결된 프로젝트가 `ax-guildops`가 아니면 거절). 브라우저 `supabase login`은 `--profile`과 상관없이 맥 키체인에 전역으로 저장돼(시험해 봄) 쓰지 않는다. CLI 3.x는 원격 질의마다 `--yes`가 필요하다(`--read-only`는 이 계정에서 403). QA 스킬의 `apply-sql.sh`는 이 래퍼로 쓰고(`--yes`), 개수 확인은 `--read-only`. 코드·계약·`VERSION`은 그대로다.
## 2026-12-01 — 바뀐 화면 걷기에서 찾은 8건 (브랜치 claude/qa-changed-screens-fixes, SQL 055)

- 합성 길드 g-syn-zeus·g-syn-hit2로 #75–#86 화면만 걸은 시험(PASS 8 / FAIL 5)에서 나온 것. 항목마다 커밋 하나.
- 총무 AI: 규범 팩 `operator-chat-norms-v2`(D95: 비율은 총무 혼자, 돈만 다른 승인자, 몫은 내 현황·은행관리), `GUILD_SHEET_SCREENS`는 화면 → 내용, 공개 어휘 줄은 되풀이 검사에서 뺌, 전투력 상태에 `empty`.
- 구성원 원본 보기: 빈 줄 대신 D96 안내, 내 줄이 있는 탭과 내 줄. 로컬 Postgres에서 확인한 공백: 바인딩 저장에 이름 글자 칸이 없어 051이 모든 표를 구성원에게서 거둔다(`test_binding_store` expectedFailure, `wiki/findings.md`).
- 전투력 칸 상태 한 문장(`powerColumnText`, `withSheetPowerStatus`), 명단 375px 고정 열 줄바꿈, 진행 중 경과 초·분(`StepClock`, 10초마다 다시 읽음), 제외한 이름은 전투력 열 목록에서도 빠짐(SQL `055_excluded_names_power_list.sql`, 원격 미적용), 문구 둘.
- 시험: 항목마다 나쁜 경우를 실패시키는 시험(R210–R217). `product/service`의 면 서버 시험이 쓴 초대에 403을 기대하던 것을 409·"이미 쓴 초대예요"로 고침(동작은 그대로).
## 2026-12-01 — 작업 서버가 DB 연결이 잠깐 끊겨도 죽지 않음 (브랜치 claude/jobserver-db-retry-7974ce)
- 실제 시트 시험(로컬 작업 서버 → 트랜잭션 풀러 6543)에서 같은 파일이 어떤 때는 확정, 어떤 때는 `worker_exception`·`unknown:dberror`로 끝났다(evidence 뒤 단계 기록, frame의 파일 읽기 `psql: error: connection to server at …`). DB 연결은 60개 중 12개였다. 원인: `psql`을 호출마다 새로 띄우고(작업 하나에 수백 번), 한 번의 연결 실패가 화면용 단계 기록에서도 작업을 끝냈으며, 이슈에는 예외 이름만 남았다.
- `PsqlRunner`: 연결을 열지 못한 실패는 모든 호출을, 문장을 보낸 뒤 끊긴 실패는 두 번 해도 같은 호출만 0.5·1.5·4초 뒤 다시 시도한다. SQL 오류는 다시 시도하지 않는다. `claim`·`rerun`은 연결 전 실패만 다시 시도한다. `finish`의 다시 시도는 작업 줄이 같은 결과면 끝난 것으로 본다. 연결 대기는 10초(`PGCONNECT_TIMEOUT`, 이미 있으면 그 값).
- 작업 일꾼: 단계 기록 실패는 `worker_error`(where `step`)만 남기고 작업은 계속 돈다. 실패한 작업의 이슈 코드는 `db_connect`·`db_lost`·`db_sql:<코드>`이고, 작업 로그에 값 없는 첫 줄 `cause`가 남는다(DSN·호스트·주소·사용자 없음).
- 시험: `ax-agent/jobserver/test_db_retry.py` 12개(PATH의 가짜 `psql`이 연결 오류를 N번 낸 뒤 성공하거나 SQL 오류를 냄). SQL·면·그래프·금액·계약·`VERSION`은 그대로다.

## 2026-12-01 — 053: 제외한 시트 이름은 다음 업로드에서도 빠진다 (브랜치 claude/excluded-names-stay-out-c54b59, D97)

- 048은 이미 캐릭터이거나 이미 후보인 시트 이름만 건너뛰어, 총무가 「제외」한 이름이 다음 확정 업로드에서 새 후보로 다시 올라왔다(`wiki/findings.md` 2026-12-01 제안). min이 "반영해 두자"로 채택해 D97로 올렸다.
- SQL `053_excluded_sheet_names.sql`: `ingest_job_store_binding`이 같은 길드의 제외된 시트 후보와 이름이 정확히 같으면(앞뒤 공백 제외) 건너뛰고 `skipped_excluded`로 센다(요약·감사 줄). 총무만 읽는 `excluded_sheet_names`, 총무만 쓰는 `restore_roster_candidate`(다시 기다리는 후보로, 캐릭터는 만들지 않음, 감사 `candidate_restore`).
- 면: 길드관리 › 명단의 시트 이름 아래 접힌 「제외한 이름 N」과 줄마다 「다시 후보로」(총무만). 명단에서 제외하면 다음 업로드에서도 빠진다고 알린다. 승인자·구성원은 목록·단추가 없고 경로는 403이다.
- 시험: `ax-agent/jobserver/test_excluded_names.py` 6개(048 본문에서는 제외한 이름이 새 후보로 다시 올라와 실패함을 확인), 면 `lib/excluded-names.test.mjs` 6개와 로컬 Postgres `lib/data/excluded-names.live.test.mjs`. 버리는 로컬 Postgres에 001–053 적용(053 두 번 적용 통과), 로컬 면 1440·375px에서 제외 → 다시 후보로를 눌러 확인(합성 길드). 금액·계약·`VERSION`은 그대로다. 원격 SQL은 적용하지 않았다.
## 2026-12-01 — 052: 시트 넣기는 1 MiB 조각으로 (브랜치 claude/big-upload-9bd486, 실제 시트 시험 NEXT 3)
- 7.8 MB 워크북이 원격 풀러로 저장되기까지 수 분(bytea 인자 하나를 hex로 보내는 16 MB 문장이 500초 넘게 `wait Client`), 두 길드 동시 업로드 실패, Vercel 요청 본문 한도(약 4.5 MB). 측정은 `wiki/findings.md` 2026-12-01.
- SQL 052: `ingest_uploads`·`ingest_upload_chunks`(앱 역할 표 권한 없음, RLS), `ingest_upload_begin`→`ingest_upload_chunk`(base64, 조각마다 문장 하나)→`ingest_upload_tail`(zip 중앙 디렉터리)→`ingest_upload_finish`(수·크기·sha256 확인 뒤 044 `ingest_enqueue_upload`로 넘김: 같은 행, 같은 검사), `ingest_upload_abort`, `ingest_files_expire`가 만료 조각도 지움. 작업 서버 `ingest_job_file`·`read_file`은 그대로다.
- 면: `POST /g/[guild]/intake/upload?step=begin|chunk|finish`, 시트 넣기 패널은 진행 줄(「보내는 중 a / b MB」)과 조각 다시 보내기, 조각 경로가 없으면 예전 한 요청 업로드. 거절 코드 표는 `lib/intake/queue-refusals.js` 하나로.
- 합성 8 MB 측정: 1 MB/s 묶음에서 21.0초 → 15.4초, 가장 긴 문장 21.0초 → 2.0초, 줄 위 바이트 16.0 → 10.7 MB. 원격 풀러에서 재 보는 `product/bin/guildops-upload-timing`(읽기만, 합성 바이트).
- 시험: `lib/data/ingest-upload.live.test.mjs`(8 MB 바이트 그대로·두 길드 동시·빠진/틀린 조각·구성원·다른 운영진·zip 폭탄·만료), `features/intake/chunked-upload.test.mjs`, `ax-agent/jobserver/test_upload_chunks.py`(조각 업로드를 작업 서버가 claim·read_file·그래프 확정), `product/service/test_face_upload_queue.py` 조각 세 건. R198–R201. 원격 미적용, 기계 버전·계약은 그대로다.
## 2026-12-01 — 히트2 전투력: 나란히 놓인 공명방 묶음과 빈 전투력 칸 (브랜치 claude/power-side-by-side-groups-ac1042, SQL 054)
- 실제 히트2 시트(구조만, 감독 세션 보고): 전투력 낱말은 한 탭 5행의 `스펙(공명방)` 네 칸(D·G·K·N)뿐이고, 공명방 넷이 `이름 | 스펙` 묶음으로 나란히 있으며 스펙 칸은 거의 비었다(D 4칸, G·K·N 0). 첫 분석은 네 열을 첫 묶음의 이름 아래 경쟁 후보로 읽어(숫자 0) `ambiguous`, 수식 길 0개, 모델 답은 `model_rejected`(까닭 없음)로 버려졌다.
- `power_column.py`: (1) `groups_of`: 같은 전투력 머리글이 한 줄에 여러 번 있고 그 앞마다 이름 열이 있으면 한 구성원 표(모든 묶음의 줄, 줄마다 자기 묶음의 값 칸·이름 칸). (2) 상태 `empty`: 전투력 열의 이름 줄 중 숫자 칸이 20% 미만(규칙 3판 `empty_below_share`). 숫자 없는 후보는 숫자 있는 후보와 겨루지 않는다. `power_unresolved` code `empty`가 탭 순번·머리글 칸을 갖고, 운영 안내가 머리글 글과 줄 수를 말하며 사진(「전투력 올리기」)과 직접 적기를 묻는다. (3) 모델 입력에 머리글마다 머리글 칸·숫자 칸 수(값·이름 없음, D86), 버린 가리킴은 까닭별 code(`power_column:few_numbers` 등)와 요약 `model`. (4) 감독용 `product/bin/ax-power-explain BOOK.xlsx`(구조와 판단만, 값·이름 없음).
- `roster_names.py`는 묶음 표의 줄마다 그 묶음의 이름 칸을 쓴다. `issues.py`·면 `actions.js` 한 줄(`power_unresolved` 문장에 "그 칸이 비어 있어요"), 운영 안내 예시 다시 만듦, 모델 팩 `power_column.md`와 컨텍스트 매니페스트(그 단위 해시만).
- SQL `054_power_side_by_side.sql`: `ingest_job_store_power`가 `columns`(묶음 표의 열들)를 받는다. 없으면 046·048과 같다. 원격 미적용(병합 뒤 감독 세션, 작업 서버 다시 배포 전에 적용하면 묶음 표 저장이 된다).
- 합성 워크북 `power_shapes.py hit2-parties`·`hit2-parties-filled`(38×15 탭, 네 묶음, 보스 기록 미끼 탭). 시험 R198–R203: 새 시험 12개는 옛 코드에서 실패한다. 로컬 Postgres 001–051 + 054에서 `test_v07_power_groups_remote` 4개(054 없이는 2개 실패)·`test_v07_sheet_power_remote` 통과. 계약·`VERSION`은 그대로다.

## 2026-12-01 — 실제 시트 시험 마무리 (감독 세션)

- 세션 노트 `goals/streams/QA-2026-12-01.md`: 원격 데이터를 지운 뒤 새 길드에 제우스·히트2 실제 워크북을 처음부터 넣은 시험, 찾은 것과 고친 PR(#75–#82), 원격 047–051 적용, Modal(모델 켬)·Vercel 다시 배포.
- `NEXT.md`를 병합 뒤 상태로 다시 썼다(남은 일: 화면 걷기 한 번 더, 히트2 전투력 `ambiguous`, 큰 업로드, 명단 후보 다시 올라옴). 문서만, 코드·계약·`VERSION`은 그대로다.

## 2026-12-01 — 051: 구성원은 확정 시트 표에서 자기 줄만 (브랜치 claude/member-own-rows-4d2e40, 실제 시트 시험에서 발견, D96)

- 확정된 업로드 뒤 구성원이 은행관리·원본에서 확정 시트 표 전체(모든 길드원의 이름·숫자, 잠정 계산 정산 목록까지)를 받았다. 028 `binding_screen_read`는 개인 은행만 줄을 걸렀다.
- SQL 051이 `binding_screen_read`를 고친다(보안 정의자, 데이터베이스에서 거름): 구성원은 표마다 이름 열(길드 캐릭터·대기 중 시트 후보 이름과 같은 칸이 가장 많은 열)이 내 캐릭터 이름과 정확히 같은 줄, 머리글, 이름 없는 합계 줄만 받는다. 이름 열이 없는 표와 잠정 계산 표(`잠정`·`가계산`·`임시 계산`)는 운영진만 본다. 캐릭터가 없는 구성원은 표를 받지 않는다. 가린 표는 화면 키로만 센다(`member_scope`). 범위 전체에서 자기 줄을 찾는다(운영진 화면의 앞 60줄과 무관). 총무·승인자는 그대로다.
- 로컬 경로 `binding_view.py`도 같은 규칙(`known_names`, CLI `--known-name`), 두 경로 대조 시험이 같다. 면 `BoundSheets`가 구성원에게 짧은 안내를 보이고, 가린 표만 있는 구성원도 빈 길드 화면이 아니다.
- 시험: `test_v07_binding_remote`(자기 줄·머리글·합계, 60줄 넘어 자기 줄, 이름 머리글, 잠정 표, 캐릭터 없음, 운영진 전부), `test_binding_parity`, `test_binding_view`, 면 `lib/binding/member-scope.test.mjs`. 로컬 Postgres 001–048 + 051. 금액·계약·`VERSION`은 그대로다. 원격 미적용(병합 뒤 감독 세션).
## 2026-12-01 — 확정 업로드 뒤 화면 다섯 건 (브랜치 claude/screens-after-confirm, 실제 시트 시험, SQL 050)
- 항목마다 한 커밋. 금액·계약·`VERSION`은 그대로다. SQL `050_after_confirm_reads.sql`(비율 총무 적용 `apply_ratio_draft`와 029b 판 표 검사 삭제, 전투력 열 상태 읽기, 원격 미적용). 049는 다른 갈래 몫. 작업 서버 lift의 두 사람 검사(`product/service/calc_lift.py`)도 지웠다(감독 세션 허락으로 그 검사를 시험하던 `ax-agent/pipeline/test_policy.py`·`test_record_layout.py`의 두 줄씩만 고침). 작업 서버 다시 배포가 필요하다.
- ① 원본 보기가 아래에 시트 표를 그리면서 위에는 "열린 시트가 아직 없어요"였다. 옛 시트 넣기 탭이 없으면 확정된 바인딩의 탭을 그 탭이 그려지는 화면 링크와 함께 보인다(R182).
- ② 확정 업로드 뒤에도 총무 대화창이 "아직 시트가 업로드되지 않아"라고 답했다. 첨부가 없으면 그 길드의 최근 확정 작업을 맥락으로 준다(`sheet_job_id`, 작업 서버가 다시 읽음, 이름·칸·금액 없음, R183). 작업 서버 다시 배포가 필요하다(옛 서버는 그 칸을 무시).
- ③ (D95, min 지시로 바뀜) 분배 비율에서 다른 승인자를 없앴다. 총무가 검토하고 「적용해요」 한 번으로 작업 서버 lift·apply와 판 기록(`apply_ratio_draft`, 감사 `ratio_applied`)이 돈다. 029b의 판 표 검사(승인자 ≠ 작성자)를 지웠다. 승인자·구성원은 적용하지 못하고, 정산 반영(돈)은 그대로 다른 승인자 뒤다. 처음 고친 반영 대기의 비율 줄은 필요 없어져 뺐다(R184).
- ④ 비율 적용이 약 75초 "처리 중…"만 보였다(면 잠금은 45초에 포기). 총무의 「적용해요」가 진행 초를 보이고, 두 번째 누름을 막고, 결과를 새로 고침 없이 보이며, 답이 끊기거나 다시 연 화면은 상태를 다시 읽는다. 작업 서버가 이미 적용한 초안은 「적용 전」으로 보이지 않고, 다시 누르면 apply 없이 기록만 한다(R185). 브라우저 확인에서 기본 타이머가 `setTimeout`을 다른 객체의 메서드로 불러 "Illegal invocation"이 나는 것을 찾아 고쳤다.
- ⑤ 시트에 전투력 열이 없을 때 명단·내 현황이 아무 말도 없었다. 최근 확정 작업의 전투력 열 상태가 `found`가 아니면 한 줄로 말하고 총무에게 전투력 올리기 링크를 준다(`sheet_power_status`, R186). 찾는 규칙은 다른 세션 몫이라 건드리지 않았다.
- 확인: 면 `npm test` 통과, `npm run build` 통과, `test_chat` 22개 통과, 버리는 로컬 Postgres에 001–050 적용과 050 함수 확인, fixture 면 1440·375px 캡처(합성 값).
## 2026-12-01 — 전투력 열은 분배 수식에서 먼저, 명단 후보는 구성원 표에서 (D94, 브랜치 claude/power-column-from-formula-ee6b04)
- 실제 시트 시험(제우스·히트2 워크북)에서 전투력 열이 틀렸다. 제우스형: 머리글 규칙이 다른 탭의 `전투력 TOP 5` 순위표(이름 열이 길드 이름 4개를 110줄에 되풀이)를 골라 모든 붙이기가 `duplicate_row`였고, 길드 이름·아이템·창고 라벨이 명단 후보가 됐다. 히트2형: 유일한 전투력 머리글 `스펙(공명방)`을 몰라 `none`.
- min 규칙을 D94로 올렸다: 게임 안의 강함을 재는 수는 무엇이든 전투력이고, 분배 수식이 「전투력 비중」으로 무게를 주는 열이 전투력 열이다.
- `power_column.py`: (1) 수식 길 `choose_by_formula`: 라벨에 전투력+비중·가중이 있는 입력 칸이 무게를 주는 칸별 항을, 계산된 열(`J = 2^((B-100000)/$K$4)`)을 지나 사람이 치는 원래 열(B)까지 따라간다. 이름 열은 그 표의 글이 서로 다른 열. (2) 머리글 규칙 2판(`power_column_rules.json`): 스펙·아이템 레벨·템렙·템점·각성·GS 낱말, TOP·순위·랭킹·현황·미확인·비중·클래스별 제외, 이름 머리글을 모르면 글이 서로 다른 열로 추정, 이름이 되풀이되는 표 거절. (3) 모델은 아무 후보도 없으면 이름 머리글이 있는 모든 탭을 본다(머리글만, D86).
- `roster_names.py`: 이름 후보는 전투력 열을 고른 구성원 표에서 먼저. 숫자 없는 줄·세 줄 이상 되풀이 이름·묶음 낱말 이름은 올리지 않고 센다. 그 표가 없을 때만 명단 자리.
- min 추가 강조(같은 날): 전투력 열은 첫 분석이 찾는다. `structure` 노드가 `_find_power`로 답하고(모델 작업 단위 `power_column`도 structure로 옮김), implement·명단 후보는 그 답을 쓴다. 못 찾으면 이슈 `power_unresolved`(warn, `blocked`)가 접수 패널 「처리할 것」에 오른다. SQL `049_power_unresolved_issue.sql`이 `ingest_issues.kind`에 이 종류를 더한다. 면은 `product/face/lib/jobs/actions.js` `KIND_TEXT`에 이 종류의 문장 한 줄(행동: 시트를 고쳐 다시 올림)만 더했다(감독 세션 허락).
- 합성 워크북 `examples/ax-agent/workbooks/power_shapes.py`(제우스형·히트2형), 시험 R182–R187. 모델 팩 `power_column.md`·스샷 읽기 팩에 D94 문장, 컨텍스트 매니페스트 다시 씀. 계약·`VERSION`은 그대로다.
## 2026-12-01 — 비율 승인 대기 시간과 접수 실패 기록 (감독 세션, 실제 시트 2차 시험)

- 실제 제우스 워크북에서 승인자의 "승인해요"가 503이었다. 작업 서버의 `/policy/apply`가 계산 저장소(약 2만 5천 칸)를 다시 계산하는 데 약 75초가 걸리는데, 면은 5초에 끊고 503을 보였다(서버는 끝까지 적용). `lib/ratio/approve.js`: 읽기 10초, lift·apply 2분(`WRITE_TIMEOUT_MS`). 실패하면 어느 단계가 몇 번 상태였는지만 서버 로그에 남긴다(값 없음).
- 시트 넣기 대기열이 목록에 없는 이유로 실패하면 "intake_failed"만 남고 로그가 비어 있었다. `ingest-postgres.js` `queueError`가 Postgres 코드와 문장만 남긴다(바이트는 바인드 값이라 들어가지 않는다).
- 75초 동안 진행 표시가 없는 것은 남은 문제로 `NEXT.md`에 둔다. 코드만, SQL·계약·`VERSION`은 그대로다.
## 2026-12-01 — 실제 시트 시험에서 나온 작은 면 4건 (브랜치 fix/real-sheet-small-fixes, 면만·SQL 없음)
- 항목마다 한 커밋. 금액·규칙·SQL·계약·`VERSION`은 그대로다.
- ① 이미 쓴 초대로 들어오기를 누르면 500이었다(`invite_used`가 `v07_query_failed`로 던져짐). 저장소가 초대 거절 넷을 답으로 돌려주고 면은 "이미 쓴 초대예요"(409)·기간 지남(410)·찾지 못함(404)·잠시 뒤(429) 화면과 돌아가는 링크를 낸다. 시험 `lib/invite-used.test.mjs`.
- ② 승인자의 시트 넣기 링크가 내 현황으로 떨어졌다. `AREAS.intake`에 승인자를 넣었다(탭 자리 정하기·확정은 그대로 총무만). 시험 `lib/intake-area-approver.test.mjs`.
- ③ 접수 작업 줄 "오류 줄 N개"와 본문 "처리할 것이 없어요"가 어긋났다. 줄을 "기록 N줄: 처리할 것 · 알아 둘 것 · 끝난 것"으로 바꾸고 본문과 같은 목록에서 센다(`features/intake/JobLine.js`). 시험 `lib/jobs/panel-counts.test.mjs`.
- ④ 도는 작업의 "돌린 곳"이 끝날 때까지 비었고 3분짜리 단계가 멈춘 듯 보였다. "돌리는 곳 <보낸 서버>"와 "evidence · 2분째"를 보인다(`updated_at`에서 읽음). 로컬 합성 작업 `GUILDOPS_FACE_SYNTH_JOB=3`. 시험 `lib/jobs/db-view.test.mjs`·`running-panel.test.mjs`.
## 2026-12-01 — 048: 확정된 업로드가 화면과 명단을 채운다 (브랜치 claude/confirmed-sheet-to-screens-8c3be1, 실제 시트 시험에서 발견, D93)
- 새 길드 둘에 실제 시트를 올리자 작업은 `confirmed`인데 모든 화면이 비고 길드에 캐릭터가 0이었다. 확정 결과를 DB에 넣는 것은 수동 로컬 로더뿐이었다. 이제 작업 서버가 확정 직후 `ingest_job_store_binding`(SQL 048)으로 계산 줄·항목·화면을 쓴다(로컬·Modal 같음, 같은 해시는 교체, 약 25k 줄 한 번, 문서는 stdin). 줄은 로컬 로더와 같은 `binding_load.build_payload`가 만든다. 실패해도 작업은 확정으로 남고 로그(`where: binding`)와 작업 요약 `binding_store`가 말한다.
- 시트 이름은 명단 후보(출처 `sheet`)로만 올라간다(D93, min 승인: AI는 캐릭터를 만들지 않는다). implement가 확정 결과의 명단 자리(없으면 전투력 열)에서 이름을 읽어 `roster_names.json`에 두고(`pipeline/roster_names.py`), 이미 캐릭터·이미 후보인 이름은 건너뛴다. 총무는 명단 탭에서 「모두 추가」(`approve_sheet_candidates`) 또는 줄마다 추가·제외를 한다. 추가된 캐릭터에 그 시트의 전투력이 붙는다(046이 모르는 이름의 값을 열린 칸에 남기도록 048이 `ingest_job_store_power`를 고쳤다, `attach_sheet_power`).
- 고침(실제 시트 시험): 실제 실행에서는 검토가 항목을 바꿔 `CURRENT`(제안 패킷)와 확정 해시가 달라, 저장이 매번 `binding_not_current`로 거절됐다. 작업 서버는 이제 그 작업의 확정 해시로 `confirmed-<해시>.json`을 고른다(없으면 `binding_missing`, 형식이 틀리면 `bad_confirmed_hash`). 로컬 읽기(`binding_view.current_confirmed_hash`)도 같은 가정이었고, 못 찾으면 이름순 마지막 확정 파일(더 옛 결과일 수 있음)을 썼다. 이제 검토 기록 `review-<해시>.json`의 `source_packet_hash`로 CURRENT에서 확정 결과를 찾고, 없으면 아무것도 쓰지 않는다. 시험 `test_a_review_that_changed_items_still_fills_the_screens`와 `test_binding_view.CurrentConfirmedTest`는 옛 코드에서 실패한다.
- 접수 작업 패널의 단계가 지금 도는 노드를 보인다(전에는 끝난 노드). 작업 로그 `store_seconds`는 그 노드 시작 때 쓴 시간이다.
- 시험: `jobserver/test_binding_store.py`(로컬 Postgres 9개: 새 길드 화면이 채워짐, 확정 아님·모르는 작업·다른 해시 거절, 실패해도 확정, 이름은 후보만, 모두 추가와 전투력, 빈칸은 0이 아님, 승인자·구성원은 모두 추가 못 함, 큰 문서), `pipeline/test_roster_names.py` 5개, 면 `lib/sheet-candidates.test.mjs` 5개와 `lib/data/sheet-binding.live.test.mjs`(로컬 Postgres). `test_joblog`는 새 단계 시점으로 고쳤다. SQL 048은 원격에 적용하지 않았다. 계약·`VERSION`은 그대로다.

## 2026-12-01 — 새 길드의 총무가 첫 시트를 넣을 수 있게 (감독 세션, 실제 시트 시험 준비 중 발견)

- 시트를 아직 넣지 않은 새 길드는 총무에게도 "이 길드 칸은 아직 이 면에 없어요"만 보여, 첫 시트를 넣을 길이 없었다. 판정을 `product/face/lib/fresh-guild.js`(`guildGate`)로 옮기고, 총무·승인자에게는 빈 틀과 "아직 넣은 시트가 없어요. 시트 넣기에서 시작해요." 링크를 보인다. 구성원은 그대로 빈 안내다. 시험 `lib/fresh-guild-staff.test.mjs`는 옛 면에서 실패한다. 코드만, SQL·계약·`VERSION`은 그대로다.
- 같은 시험에서 실제 제우스 워크북(시트 하나가 압축 풀면 약 57MB)이 시트 넣기에서 400으로 거절됐다. 대기열 경로는 작업 서버(한 항목 200MB·합 500MB)가 읽으므로, 웹 검사는 대화창과 같은 한도(한 항목 96MB·합 192MB·항목 300·압축비 100, `QUEUE_ZIP_LIMITS`)로 폭탄만 막는다. Node 안에서 읽는 대체 경로는 R59 한도 그대로다. 시험 `lib/intake/parse.test.mjs` 두 개.

## 2026-12-01 — 047: 슬러그 해석이 새 길드에서 500 (감독 세션, 실제 시트 시험 준비 중 발견)

- 원격 데이터를 지우고 새 길드(`g-zeus-qa`)를 만들자 길드 화면이 500이었다. `guild_uuid`(015)가 `slug = ref or (uuid 모양 and id = ref::uuid)`였는데 Postgres는 이 순서를 보장하지 않아, id 색인 계획에서 슬러그를 uuid로 바꾸려다 실패했다. 047은 형변환을 `case` 안에 넣어 uuid 모양일 때만 돈다(색인은 그대로 쓴다). 시험 `test_a_slug_never_reaches_the_uuid_cast_even_on_an_index_plan`(`enable_seqscan = off`로 색인 계획을 강제)은 옛 함수에서 실패한다.

## 2026-11-30 — 시험 캡처 정리 (감독 세션, min 지시)

- 최종 점검에서 세션들이 커밋한 화면 캡처 56장을 지웠다(`goals/streams/screens/`의 `C-widget-*`, `h2-*`, `small-ui-six/`). 시험 결과 화면은 최종 보고서 아티팩트 "GuildOps 최종 점검 2026-11-30"에만 남긴다. 그 캡처를 가리키던 문장 여섯 곳을 고쳤다. 로컬 `var/qa/`와 세션 임시 폴더의 캡처도 지웠고, 남은 시험 초대 3개는 만료시켰다.
- 코드·계약·`VERSION`은 그대로다.

## 2026-11-30 — QA 절차를 프로젝트 스킬로, 감독 세션 마무리 (감독 세션)

- `.claude/skills/guildops-walkthrough-qa/`: Haiku 시험 세션 + 감독 세션 방식의 끝까지 QA 절차(SKILL.md)와 보조 스크립트(`qa-invites.py` 합성 초대, `qa-upload.sh` 합성 시트 업로드·작업 대기·노드 시간, `apply-sql.sh` 원격 SQL 한 트랜잭션씩, `resolve.py`·`sortmig.py`·`renum.py` 병합 보조, `shots-to-jpg.sh`), 보고서 예시(합성). 새 맨 위 폴더 `.claude`를 `tree-notes.json`에 올렸다(`.claude/worktrees`는 git 밖).
- 세션 노트에 마무리 절, `NEXT.md` 다음 손에 시작점(초안 PR `feat/balance-and-hosted-path`의 인계)을 적었다.
- 코드·계약·`VERSION`은 그대로다.

## 2026-11-30 — 작은 화면 6건 (브랜치 feat/small-ui-six, QA 6차 남은 것, 면만·SQL 없음)

- 항목마다 한 커밋. 금액·규칙·SQL·계약·`VERSION`은 그대로다. 캡처는 2026-11-30 정리 때 저장소에서 지웠다.
- ① 대화 진입 둘(`총무 AI`·`왜 이 숫자예요?`)을 화면 위에 띄우지 않고 머리 아래 한 줄(`helper-row`)에 둔다. 375px 보상 등록·반영 대기에서 탭·입력칸·승인 버튼을 가리던 것이 없다. 두 대화창은 그대로 열린다(구성원은 칩만). 우하단 런처를 쓰던 `DASHBOARD_SPEC`·`FUNCTIONAL_SPEC`의 한 줄은 이 자리로 고쳤고, min 확인이 필요하다.
- ② 내 현황 전투력 줄과 명단의 측정 시각: `lib/display.js`의 `formatMeasuredAt`이 날짜는 그대로, 전체 시각은 KST `YYYY-MM-DD HH:mm`로(「전투력 · 1000 · 2026-11-30 18:45 기준」), 읽을 수 없는 값은 보이지 않게 한다. 로컬 fixture가 실제 SQL처럼 전체 시각을 돌려준다.
- ③ 명단 표 위 「전투력은 시트의 장비 점수예요」와 상세 출처 아래 힌트(`lib/roster-power.js`의 `powerSourceHint`·`powerCaption`). 출처 글은 그대로이고 출처 없는 줄은 아무것도 주장하지 않는다.
- ④ 접기 줄(`.ui-fold`·`.ratio-fold`)에서 펼치기·접기는 줄바꿈 없이 두고 좁은 화면에서는 설명을 아랫줄로 보낸다.
- ⑤ 접수 작업 항목을 처리할 것 / 알아 둘 것(서비스가 이미 적용) / 끝난 것(검토 뒤 확정)으로 나눈다(`group`). 적용됐어요 대신 무엇이 일어났는지 문장으로, 끝난 항목의 미래형 문장은 과거로. 동작(버튼)은 그대로. 로컬 합성 작업 `GUILDOPS_FACE_SYNTH_JOB=2`.
- ⑥ 안내서의 화면 이름 링크가 총무·승인자가 보는 탭 이름을 쓴다(참여 기록 → 명단 기록, 분배 → 정산 내역).
- 시험: 면 `lib/small-ui-{1..6}-*.test.mjs`(원시 ISO 시각이 나오면·링크 글이 탭 이름과 다르면·끝난 항목이 처리할 것에 있으면 실패 등), `lib/jobs/actions.test.mjs` 갱신.

## 2026-11-30 — 최종 점검 마무리: 세션 노트, 다음 손 정리 (감독 세션)

- #47–#69를 병합하고 원격 `guildops_v07` `001`–`046`을 적용한 뒤 세션 노트 `goals/streams/QA-2026-11-30.md`를 남겼다(PR 묶음, 시험 방식, 회차별 결과, 운영에서 배운 것).
- `NEXT.md` "지금"·"다음 손"을 다시 썼다: 끝난 PR 병합 항목을 지우고 작은 화면 6건(다음 PR), min 결정, 실제 길드 QA, API 키 뒤 순서, 배포 경로를 남겼다. 운영 규칙(작업은 보낸 서버에서만)을 병합 상태로 고쳤다.
- 코드·계약·`VERSION`은 그대로다.

## 2026-11-30 — H2: Haiku 시험 화면 다듬기 11건 (브랜치 claude/ui-polish-53f83e, 면만, SQL 없음)

- 시험 기록(`var/qa/walkthrough/notes.md`, 합성 길드 `g-zeus`)에 남은 화면 문구·배치 문제를 항목마다 한 커밋으로 고쳤다. 금액·규칙·서버 동작은 그대로다.
- ① 구성원 화면의 영어: `credit`·`withdrawal`·`lost`가 그대로 나왔다. `lib/labels.js` 한 곳이 한국어로 바꾸고(분배·출금·낙찰 못 했어요 등), 목록에 없는 enum 꼴 값은 `기타`로 읽는다. 시트 넣기 명단 후보의 `proposed`도 같은 곳을 쓴다. ② 375px 반영 대기 카드: 제목·본문에 안쪽 여백, 초안 제목 줄이 버튼 위에 한 줄 전체로(전엔 0 너비라 안 보였다), 사후 확인 카드 본문도 같다. ③ 폰 폭 탭 줄은 줄을 바꿔 모든 탭이 보인다. ④ 첫 화면 제목 "…화면이에 / 요." → 단어 단위 줄바꿈과 균형. ⑤ `투력순` → `전투력순`. ⑥ 명단 체크박스에 캐릭터 이름 `aria-label`(id는 이름이 되지 않는다). ⑦ 채팅 진입 둘: 둥근 버튼을 `총무 AI` 알약으로(시트·분배 작업), `왜 이 숫자예요?`는 숫자 출처 질문으로 두고 각각 `title`을 달았다. 하는 일은 그대로다. ⑧ 403 같은 화면 거절에 새로고침·초대 링크 다시 열기·총무에게 새 링크 요청을 적고 처음 화면 링크를 둔다. ⑨ 정산 내역 안내를 "게임의 주간 초기화 시각을 아직 확인하지 못했어요. 월요일 00:00(한국 시간)으로 가정해서 주를 나눠요."로. ⑩ 보상 등록: 사진과 직접 적기를 같은 크기의 두 선택지로 맨 위에 두고(CSS만, 사진 읽기를 끈 배포본은 직접 적기가 기본), 폰에서 사진 칸을 96px로 줄였다. ⑪ 보상 결과 화면에 `다음: 이 기록의 명단 확정` 카드: 행사 id를 `record_event`로 받아 `명단 확정해요`(기존 `POST /roster` confirm, 확정 규칙 그대로)와 그 행사 줄이 열린 명단 기록 링크.
- 시험: 면 `lib/labels.test.mjs`(원시 enum이 화면 글자에 나오면·체크박스에 이름이 없으면·id가 이름이면 실패), `lib/ui-polish.test.mjs`(오타·탭·카드·403·두 선택지·명단 확정 카드), `widget.test.mjs`·`week.test.mjs` 추가, `product.service.test_next_face`에 결과 → 명단 확정 흐름, `test_face_bank`의 안내 문구. 전·후 화면은 (캡처는 2026-11-30 정리 때 저장소에서 지웠다)(1440·375, 합성 fixture).
- 건드리지 않은 것: 제출 잠금(`lib/submit-lock.js`), 접수 작업 패널·작업 서버(H3), 명단 전투력 표시·비율 초안(H1). 계약 JSON·`VERSION`은 그대로다.

## 2026-11-30 — H1: 전투력은 길드 시트의 장비 점수에서 (브랜치 claude/power-from-sheet-a8e954, Haiku 시험 5차 94번)
- 원인: 5차 시험에서 참여·전투력 비율 보상이 "전투력 기록이 없는 참석자" 때문에 막혔고, 전투력은 사진으로만 들어왔다. min: 길드 시트의 장비 점수 열이 곧 전투력이니 시트에서 가져오고, 사진은 다른 입력 경로로 둔다.
- ax-agent: 새 모듈 `ax-agent/pipeline/power_column.py`와 규칙 `ax-agent/power_column_rules.json`(머리글 낱말, 게임 이름 없음). 머리글 줄에 이름 머리글(닉네임·캐릭터…)과 전투력 머리글(장비 점수·장비점수·전투력·CP…)이 같이 있는 열을 찾고, 수식 사본(조회로 명단을 끌어온 열)보다 사람이 적는 열을, 그래도 여럿이면 명단 탭의 것을 고른다. 규칙이 못 정하면(여럿이거나 모르는 머리글) 모델이 탭 이름과 머리글 줄만 보고 하나를 가리키고(D86, 새 작업 단위 `power_column`, 노드 implement, 출력 `ax-agent/model-output/power_column.schema.json`), 코드가 그 열에 숫자가 있는지 다시 본다. 값은 코드가 칸에서 읽고, 빈칸·0·글·음수·소수는 이유가 붙은 줄로 남는다(0으로 바꾸지 않음). 서비스 계획 `service_plan.json`에 `feature_inputs`(`combat_power`, 탭 순번·열·머리글 칸·개수, 이름·값 없음), 실행 요약과 작업 줄에 `power`(개수만), 이름·값이 든 줄은 로컬 실행 폴더 `combat_power.json`에만.
- 모델 컨텍스트: 새 작업 단위 팩 `ax-agent/model-context/work_units/power_column.md`, `graph.yaml`의 `work_units`·`work_unit_nodes`에 추가. 기존 네 단위(`feature_split`·`agent_review`·`missing_tab`·`rate_hypothesis`)의 컨텍스트 해시는 그대로라 기존 모델 캐시는 그대로 쓰인다. 새 단위 해시 `54ca6632…`(`ax-agent/jobserver/context_manifest.json` 갱신).
- 작업 서버: 작업 줄이 `confirmed`가 된 뒤 `store_power`가 그 열의 줄을 SQL 046 `ingest_job_store_power`로 넘긴다(작업 결과는 바꾸지 않음, 거절은 `worker_error` where=power).
- SQL `046_sheet_combat_power.sql`(원격 미적용): `combat_power_snapshots`에 `job_id`·`sheet_tab`·`sheet_cell`·`sheet_column`(시트 행은 출처 필수, 다른 출처는 시트 참조 금지, `(guild_id, job_id)` 복합 외래키), 열린 칸 표 `combat_power_sheet_gaps`(빈칸·0·숫자 아님·정수 아님·음수·명단에 없는 이름·같은 이름 여럿·두 번 적힘), `ingest_job_store_power`(작업 서버 역할만, 확정된 작업, 올린 사람이 그 길드 총무·승인자, 한 작업 한 번, 이름은 그 작업 길드의 캐릭터에서만), `combat_power_roster`(그 길드 구성원, 명단에 없는 이름은 총무·승인자만). 나중 사진 읽기는 더 새 줄로 이기고 이력은 둘 다 남는다. 043 `create_ratio_draft`는 그대로 마지막 전투력을 읽는다.
- 면: 길드관리 › 명단의 전투력 칸 아래 출처(「시트 · 길드원!C2 (장비 점수)」, 「사진」)나 열린 이유(「시트 칸이 비어 있어요 · 길드원!C3」), 상세에 「전투력 출처」, 총무·승인자에게는 명단에 없는 이름 목록(`lib/roster-power.js`, 두 스토어 `rosterPower`).
- 합성 워크북 생성기 `examples/ax-agent/workbooks/zeus_power.py`(길드원·보스참여·분배 탭, `synthetic-zeus-alpha/bravo/charlie/echo`, 장비 점수 1000/3000/6000/2000, `--blank`·`--header`). 바이너리는 커밋하지 않는다.
- 시험: `ax-agent/pipeline/test_power_column.py`(12), `ax-agent/jobserver/test_power_store.py`(4, 로컬 Postgres), `product/service/test_v07_sheet_power_remote.py`(7, 로컬 Postgres), `product/face/lib/roster-power.test.mjs`(5). 로컬 버리는 Postgres + `serve`(모델 none) + 면에서 업로드 → 확정 → 캐릭터별 전투력 → 60/40 보상 초안 240/320/440(손계산과 같음) → 다른 승인자 반영 → 원장 → 구성원 몫 240을 확인했다.
## 2026-11-30 — H3: "처리 중…"이 결과까지 가고 풀린다, 접수 작업 목록, 노드 시간 (브랜치 claude/pending-intake-log-eea426, Haiku 시험 5차 1·6번)

- "처리 중…"이 새로고침 전까지 남던 원인: 잠금의 `fetch`가 303을 따라가 결과 화면 전체를 한 번 그려 버리고, 그 뒤 `location.assign`이 같은 화면을 또 그렸다. 원격(Vercel → Supabase)에서는 POST + 두 번 그리기라 15–20초 동안 아무것도 바뀌지 않았고, 그 이동이 늦거나 취소·차단되면 잠금을 풀 길이 없었다(`pageshow`도 뒤로 가기 캐시일 때만). 실제 Chromium(headless, playwright-core)으로 로컬 Postgres 면에서 POST 303 → fetch가 결과 화면 GET → 문서 GET 두 번을 재현했다.
- 고침: 잠금의 `fetch`는 `x-guildops-submit: 1`을 보내고 `redirectFace`는 그 요청에만 303 대신 200 `{location, notice}`를 준다(JS 없는 폼은 그대로 303). 결과 문장이 화면 아래 한 줄(`#submit-status`)로 바로 보이고 결과 화면은 한 번만 그린다. 12초 안에 화면이 바뀌지 않으면 잠금을 풀고 "결과 화면 열기" 링크를 붙인다. 45초 안에 답이 없으면 끊고 잠금을 푼다. 5xx도 잠금을 풀고 말한다. `pageshow`(뒤로 가기 캐시든 아니든)·화면 안 경로 변경·브라우저 POST 30초 뒤에 잠금을 푼다(`mountSubmitLock`). 실제 Chromium: 결과 화면을 6초 늦췄을 때 문장이 누른 뒤 0.2초에 보임, 결과 화면이 오지 않을 때(204) 12초 뒤 잠금 해제와 링크.
- 접수 작업 목록: 패널 위에 이 길드의 최근 작업 10개(최신순, 접수 시각 KST·상태·보낸 곳·돌린 곳·다시 분류)와 줄마다 그 작업 열기(`?area=intake&job=<id>`: 운영 안내·항목별 할 일·검사와 단계). 길드 uuid로 고르고 027 RLS 위에서 읽는다. 다른 길드 작업 id는 보이지 않고 최신 작업과 안내 한 줄. 새 SQL 없음.
- 노드 시간: `node_end.seconds`가 모두 0.0이던 원인은 노드 자체의 반올림 값(다시 올린 같은 시트의 건너뛴 노드는 0, 빠른 노드는 0.0)을 쓴 것과, 단계 기록 쓰기(원격 psql 약 1.5초)가 다음 노드의 시작·끝 줄 사이에 들어가 어디에도 세어지지 않은 것이다. 이제 `seconds`는 그 노드의 시작 줄부터의 벽시계 시간(소수 셋째 자리), `store_seconds`는 단계 기록 쓰기(다음 `node_start` 전에 끝남), 건너뛴 노드는 `skipped`.
- 시험: `lib/submit-lock.test.mjs` 19개(시간 초과·5xx·이동 실패·`pageshow`·경로 변경·서버 응답), `db-view.test.mjs` +2, `test_face_upload_queue` +2(로컬 Postgres: 두 길드 총무인 사람에게도 다른 길드 작업이 안 보임, 잠금 요청 200·폼 303), `test_joblog` `NodeTimingTest` 2개(잠자는 노드의 초 > 0, 줄 간격 = 초 + 쓰기). 길드 필터를 빼면 목록 시험이 실패하는 것을 확인했다.
- 요구사항 R168–R170. 계약 JSON·`VERSION`은 그대로다.

## 2026-11-30 — 원격 SQL 042–045 적용, 재배포, Haiku 5차 시험 (감독 세션)

- 원격 `ax-guildops`에 042–045를 파일마다 한 트랜잭션으로 적용했다(표 56·함수 104, RLS 없는 표 0). Modal(모델 꺼짐)과 Vercel 미리보기를 다시 배포했다.
- Haiku 5.5 사용자 시험 5차(합성 길드 `g-zeus`, 로컬 웹 + 로컬 작업 서버 `claude -p` + 원격 DB): 경매 열기 한 번·빠른 두 번 모두 한 건, 마감 결과가 공개된 입찰과 맞고 이유를 말함, 엔빵 몫 33×3·잔여 1 길드, 업로드 작업은 로컬 서버만 가져가고 노드별 로그가 남음. 남은 것: 전투력이 사진으로만 들어가 비율 보상의 몫은 화면으로 못 봄, '처리 중…'이 새로고침 전까지 남음, 구성원 화면 영어 라벨(credit·withdrawal·lost), 노드 시간이 0.0초로 기록됨. 보고서는 claude.ai 아티팩트(비공개).

## 2026-11-30 — G3: 승인된 참여·전투력 비율이 보상 초안을 나눈다 (브랜치 claude/ratio-in-drafts-e22e99, Haiku 시험 4차 5번)

- 원인: 비율 화면은 승인된 참여 60% / 전투력 40%를 "지금 적용 중"이라고 했지만, 보상 경로는 그 판을 읽지 않았다. 041 승인은 `guild_policies.split_method = sheet_formula`만 남겼고 그 방식은 엔진(036)으로 가서 기본 방식 길드에는 초안이 없었으며, `split_template_weights`는 아무도 부르지 않았다. 정산 내역 근거는 `equal_split` 같은 내부 이름이었다. 041의 그 함수는 시트 점수 식이라 사람 수가 늘수록 전투력 몫이 줄었다(미리 보기의 "참여 600 / 전투력 400"과 다른 뜻).
- SQL `043_ratio_in_reward_drafts.sql`(원격 미적용, 040·041 다음): `split_weighted_pools`(참여 w1%는 똑같이, 전투력 w2%는 마지막 전투력에 비례, 내림, 잔여는 따로), `create_ratio_draft`(승인된 기본 방식 참여·전투력 비율 판만, 총무만, 판 번호·비율을 `settlement_runs.params`에, 잔여는 길드 줄, 전투력 없거나 0인 참석자가 있으면 초안 없이 `reward_terms` `ratio_weights`와 이름 목록), `reward_terms` 검사에 `ratio_weights` 추가, `split_template_weights`를 같은 식으로, `settlement_run_basis`(방식·판 이름, 구성원은 반영된 줄만).
- 면: 보상 등록 방식 목록에 「참여·전투력 비율 (참여 60 / 전투력 40, 비율 버전 1)」(승인된 판이 있을 때만, 기본값), `recordAttendance`·명단 저장이 그 방식을 `create_ratio_draft`로(두 스토어 같은 규칙, fixture 거울 `splitWeightedPools`), 승인된 판 없이 고르면 `not_template_weights`로 아무것도 쓰지 않음, 전투력 없음 안내(`ratio-missing-power`·`roster-ratio-missing-power`). 정산 내역 근거·정산 상세의 분배 방식·반영 대기 승인 근거·계산 결과가 방식과 판 이름을 보인다. 비율 화면 문구는 "「참여·전투력 비율」로 만드는 새 초안에 적용돼요…이미 만든 초안, 반영된 분배는 바뀌지 않아요"로 범위를 적는다.
- 규칙은 제안이다(`wiki/findings.md` 2026-11-30 G3). 계약 JSON·`VERSION`은 그대로다.
- 시험: 면 `lib/ratio-reward-flow.test.mjs` 5, `lib/ratio/reward.test.mjs` 5(fixture·순수), `lib/data/ratio-reward.live.test.mjs` 4(로컬 Postgres, 출시 진입점), `product.service.test_v07_ratio_reward_remote` 7(SQL), F3의 `split_template_weights` 기대값을 새 식으로(손 계산 263/293/443). 면 `npm test` 395 중 381 통과·0 실패·14 건너뜀(실사 시험), 면 서버 `test_face_ratio`·`test_face_participation`·`test_face_bank` 통과, `npm run build` 통과. 로컬 버리는 Postgres(001–043)에서 SQL 시험 16(043·041·040) 통과, 깨뜨린 043 네 가지(비율 무시, 잔여를 구성원에게, 판 번호 없음, 전투력 없음을 0으로)는 모두 실패함을 확인. 브라우저(로컬 Postgres, `next start`) 1440·375px: 총무 보상 → 266/333/400 "비율 버전 1", 승인자 반영 대기, 구성원 정산 내역·상세, 비율 화면 문구, 전투력 없음 안내.
## 2026-11-30 — G2: 한 번 누르면 한 번, 누른 즉시 "처리 중…" (브랜치 claude/fix-double-submit-ace4ae, Haiku 시험 4차)
- 4차 시험에서 초안 만들기·승인·출금 요청·입찰·처리함·마감·사후 확인의 첫 클릭이 "반응 없음"이었고, 두 번째 클릭이 `입찰을 열어요`에서 같은 경매("합성 아이템 R4")를 두 건 열었다.
- 원인(재현, `next start` + fixture, 시간 줄): 첫 클릭은 실제로 처리됐다. `data-refusal-form` 폼은 `RefusalGuard`가 `preventDefault` 뒤 `fetch`로 POST하고, fetch가 303을 따라가 길드 화면 전체를 한 번 그리고, 그다음 `location.assign`이 화면을 또 그린다. 그동안 버튼은 켜진 채 글자도 그대로라 화면에 아무 변화가 없었다. 30ms 뒤 두 번째 클릭은 두 번째 POST를 보냈고 경매가 두 건 열렸다. 수화(hydration)·포커스 문제가 아니고 시험 도구 탓도 아니다(원격 DB에서는 POST + 화면 두 번 그리기라 기다림이 몇 초가 된다). 로컬 `next dev`는 CSP가 개발용 eval을 막아 수화되지 않으므로 이 재현에 쓰지 않는다.
- 면: `lib/submit-lock.js` 하나를 길드 화면의 `RefusalGuard`가 모든 POST 폼에 건다. 누르는 즉시 폼 `aria-busy`, 제출 버튼 모두 `disabled`, 누른 버튼은 "처리 중…"(폭 유지). 요청이 끝나기 전 두 번째 제출은 보내지 않는다. 거절·연결 끊김이면 잠금을 풀고 사유 모달, 성공 이동이면 다음 화면이 대신할 때까지 잠근다. 일반 폼(보상 적기·명단 등)은 브라우저가 보내므로 한 틱 뒤 잠근다(누른 버튼의 이름·값이 빠지지 않게). 뒤로 가기 캐시로 돌아오면 푼다. 입찰·경매·분배 비율의 성공 이동에 문구가 없던 것(`notice=ok`)을 "입찰을 열었어요"·"경매를 마감했어요"·"입찰을 넣었어요"·"분배 비율 초안을 만들었어요" 등으로 바꿨다. 레이아웃은 그대로다.
- 서버: SQL `045_write_once.sql`(원격 미적용, 앞 함수는 바꾸지 않음): `write_guards`(RLS, 앱 권한 없음)와 감싸는 함수. `open_auction_once`는 같은 총무가 60초 안에 같은 아이템·종류·개수(·전리품 줄)를 다시 열면 아직 열린 그 경매를 돌려준다. `request_withdrawal_once`는 같은 구성원이 60초 안에 같은 캐릭터로 같은 금액을 다시 요청하면 아직 요청 중인 그 요청을 돌려준다. 취소·마감된 것은 맞추지 않으므로 바로 다시 할 수 있다. 보상 적기 폼은 그릴 때마다 한 번 쓰는 키(`once`)를 싣고, `claim_reward_record`가 같은 키를 10분 안에 두 번 받으면 쓰지 않는다(내용으로 맞추면 같은 보스·금액의 진짜 두 보상도 막으므로 키). 각 함수는 길드·사람·작업마다 트랜잭션 잠금을 잡아 같이 도착한 두 요청을 차례로 정한다. 금액 계산·원장은 감싼 함수 그대로다. 되풀이는 "방금 연 같은 경매가 있어 새로 열지 않았어요" 같은 문구로 알린다. fixture 저장소도 같은 규칙이다.
- 분배 비율 초안(`draft_exists`)·승인·처리·확인·마감의 두 번째 요청은 원래 거절되거나 아무 일도 하지 않으므로 SQL은 그대로 두고, 면 잠금으로 두 번째 요청 자체를 보내지 않는다.
- 시험(나쁜 경우를 실패시킴, 고치기 전 코드·잠금을 끈 코드로 실패 확인): 면 `lib/submit-lock.test.mjs` 9(대기 중 버튼이 켜져 있으면·두 번째 요청이 나가면·거절 뒤 안 풀리면 실패), `lib/data/write-once.test.mjs` 5(fixture 두 번 열기 → 한 건, 두 번 출금 요청 → 한 건, 같은 키 두 번), `lib/data/write-once.live.test.mjs` 3(로컬 Postgres에서 동시에 두 번 → 경매 한 건·요청 한 건·키 한 번), `bids-postgres.test.mjs` 가짜 클라이언트를 `open_auction_once` 모양으로. 면 서버 `test_next_face` +4(HTTP로 두 번 POST → 경매 카드 한 장·출금 요청 한 건·보상 한 건, 잠금 장착). 면 `npm test` 398 중 385 통과·0 실패·13 건너뜀(실사 시험). 버리는 로컬 Postgres(001–041 + 045)에서 SQL 시험 48 통과. 계약 JSON·`VERSION`은 그대로다.
## 2026-11-30 — G4: 작업은 면이 보낸 작업 서버에서만 (브랜치 claude/queue-per-server-4f204c, SQL 044)
- 원인: 배포된 Modal 작업 서버와 `guildops-remote-run`의 로컬 작업 서버가 같은 `ax-guildops` 대기열을 보고, 먼저 가져간 쪽이 돌렸다. 2026-11-30 로컬 모델 경로 시험에서 올린 합성 작업을 깨어 있던 Modal이 가져가 규칙만으로 확정했고 로컬 서버에는 가지 않았다.
- SQL `044_job_runner.sql`(원격 미적용): `ingest_jobs.runner`(이름 꼴 검사). 네 인자 `ingest_enqueue_upload`(면이 깨울 서버 이름), 두 인자 `ingest_claim_job`·`ingest_requeue_stale`과 세 인자 `ingest_job_rerun`은 자기 이름과 이름 없는 작업만 다룬다. 옛 서명(038·030)은 그대로 있고 이름 없는 작업만 다룬다(다시 배포하지 않은 면·서버). `ingest_job_read`에 `runner`. 권한은 그대로(`guildops_worker` 실행, `guildops_app` 쌓기). 길드당 진행 중 작업 하나는 서버와 상관없다.
- 작업 서버: `claim`·`requeue_stale`·`rerun`에 `settings.runner`(깨우기 비우기와 일꾼 폴링 모두). 면: `GUILDOPS_JOB_RUNNER`(없으면 Vercel `modal`, 그 밖 `local`)를 쌓을 때 적고, 이름 꼴이 아니면 쌓지 않는다(503 `intake_runner_unset`). 접수 작업 패널에 "작업 서버: 보낸 곳 · 돌린 곳" 한 줄. `guildops-remote-run`은 면·작업 서버 둘 다 `GUILDOPS_JOB_RUNNER=local`.
- 시험: `test_v07_job_runner_remote` 11(SQL 함수, 다른 서버의 가져가기·되돌리기·실패 처리, 한 인자 함수, 잘못된 이름, 권한), `test_pgstore.RunnerQueueTest` 7(두 서버 앱의 `POST /jobs/wake`·일꾼 폴링·다시 분류), `test_face_upload_queue` 단언 추가(면 업로드의 `runner`, 패널 줄), 면 `wake.test`·`db-view.test`·새 `ingest-postgres.test`. 줄 거르는 조건을 뺀 044로 바꾸면 SQL 6·엔드포인트 6이 실패한다. 실제 `ax-pipeline serve` 두 개(`local`·`modal`, 일꾼 1초 폴링)로 네 작업이 모두 보낸 서버에서만 돌았고, 로컬을 끈 동안 Modal은 로컬 작업을 가져가지 않았다.
- 적용 순서(감독 세션): 044 → 작업 서버 다시 배포(Modal) → 면. 044 전에 면을 배포하면 네 인자 함수가 없어 업로드가 `queue_failed`로 거절된다(잘못된 서버로 가지는 않는다). 044 뒤 다시 배포 전의 Modal은 이름 없는 작업만 가져간다.
## 2026-11-30 — G1: 경매 마감이 "입찰이 없어"라고 하지 않는다, 마감된 카드에 마감·연장 없음 (브랜치 claude/fix-auction-close-2726d3, Haiku 시험 4차 1·4번)
- 4차(합성 길드 `g-zeus`): 스킬류(전투력 우선) 아이템, 시작가 2000, 구성원 1명이 2100–2500 입찰. 마감 화면이 그 입찰을 공개하면서 "낙찰: 미거래 · — · 입찰이 없어 미거래예요"였다.
- 원인: 규칙대로 돈 것이고 이유만 틀렸다. `close_auction`(019)은 전투력이 없는 입찰자를 우선 단계에서 빼고(§05.3) 일반 경매로 넘겼고, 단독 입찰가 2100(B3)을 그 사람의 반영된 은행 잔액 33과 비교해 건너뛰었고(B11, 채택된 규칙), 남은 사람이 없자 `decided_by 'no_bids'`를 썼다. JS 거울 `decideAuction`도 같은 자리에서 `no_bids`였다. fixture는 장부에 없는 잔액을 무한대로 봐서(SQL은 0) 시험이 이 경로를 한 번도 지나지 않았다.
- SQL `042_auction_close_reasons.sql`(원격 미적용): 유효한 입찰이 있었는데 B11로 모두 빠지면 `no_payable`("입찰은 있었지만 은행 잔액이 낙찰가보다 적어 미거래예요"). 새 표 `auction_exclusions`에 마감이 뺀 입찰자와 이유(`no_power` 전투력 없음, `balance_short` 잔액 부족)를 남긴다(마감 함수만 씀, 길드 구성원이 읽음). 규칙 자체(B1–B15, 우선 룰)는 바꾸지 않았다. `close_auction` 본문은 019 그대로에 세 군데 기록만 더했다.
- 면: 마감 카드 줄은 `lib/bids/closed-card.js`가 만든다. 캐릭터 번호 대신 이름, 입찰자 아래 빠진 이유("전투력 정보가 없어 우선순위에서 빠졌어요", "은행 잔액이 낙찰가보다 적어 다음 순위로 넘어갔어요"), 모두 전투력이 없으면 "일반 경매 규칙으로 정했어요". 042 전에 기록된 마감(`no_bids`인데 유효 입찰이 공개됨, 4차 경매가 그렇다)은 "입찰이 없어" 대신 "이 마감 기록에는 이유가 남아 있지 않아요". JS 거울은 장부 없는 잔액을 SQL처럼 0으로 본다. fixture가 이유를 저장한다. Postgres 읽기는 표가 있을 때만 이유를 읽는다(SQL 적용 전 배포에도 안전).
- 마감 버튼: 서버 화면은 이미 마감된 카드에 마감·연장을 그리지 않았다. 4차 82번은 마감 POST 뒤 화면이 다시 그려지지 않은 채(실시간 값은 "마감했어요.") 옛 카드가 남은 것이다. 이제 `BidLive`가 마감을 보면 그 카드의 입찰·마감·연장 칸을 바로 숨기고 서버에서 다시 그린다. 첫 클릭 무반응·중복 제출은 G2 몫이라 건드리지 않았다.
- 시험: 면 `lib/data/bids-close.test.mjs` 7(fixture 저장소로 열기 → 입찰 → 마감: 4차 그대로, 유효 입찰 1건 낙찰, 동률 공개 추첨, 전투력 우선 있음·없음, 입찰 없음, 마감 뒤 연장·입찰 거절), `lib/bids/closed-card.test.mjs` 4, 벡터 +5(`rules.test.mjs` 22; 유효 입찰이 있으면 `no_bids` 금지 검사 추가). 고치기 전 `rules.js`·fixture로는 9개가 실패한다. `product.service.test_face_bids` +2(Next 서버로 마감 카드: 이유, 이름, 마감·연장·입찰 칸 없음, 실시간 `no_payable`). 로컬 버리는 Postgres(001–042)에서 `test_v07_auctions_remote`가 모든 벡터의 낙찰자·가격·이유·제외 목록을 JS와 비교한다. 019 본문으로는 4차 벡터가 `'no_bids' != 'no_payable'`로 실패한다. SQL 시험 98개 통과. 면 `npm test` 397 중 387 통과·0 실패. 화면 1440px·375px(합성 fixture).

## 2026-11-30 — 작업 서버 로그: 어느 서버가 돌렸는지와 깨우기·일꾼 오류 (F4 후속, 브랜치 claude/joblog-every-run)

- 감독 세션의 원격 시험(`guildops-remote-run` → `ax-guildops`)에서 확정된 작업의 줄이 로컬 `job.log`에 없었다(`server_start`·`wake`뿐). 깨우기 안에서 돈 작업과 일꾼 스레드가 가져간 작업 모두 줄을 쓴다는 것을 출시 진입점(`POST /jobs/wake`, `Worker`)으로 시험했다. 그 작업은 로컬 실행 폴더도 없어 로컬 서버가 돌리지 않았다. 같은 대기열을 보는 배포된 Modal 작업 서버(이 로그가 없는 옛 코드)가 먼저 가져간 것으로 보인다(확인 방법: 그 작업 줄 `summary`에 `guide`·노드별 `model_calls`가 없으면 옛 코드).
- 이제 모든 줄과 작업 줄 `summary.ran_on`에 서버 이름 `runner`(`GUILDOPS_JOB_RUNNER`, 로컬 `local`, Modal 이미지 `modal`)가 붙는다. 깨우기는 끝에 `wake_done`(돌린 작업 수)을, 다른 깨우기가 비우는 중이면 `wake draining`을 남긴다. 일꾼 스레드가 조용히 삼키던 예외는 `worker_error`(어디서·예외 종류, 같은 종류는 한 번)로 남긴다. 새 SQL 없음.
- 시험: `test_joblog` +3(깨우기로 돈 작업, 일꾼이 가져간 작업, 일꾼 예외), `test_pgstore` +1(DB 저장소에서 깨우기 → 줄 전부 + `ran_on`), `test_modal_app` 이미지 환경에 `modal`.

## 2026-11-30 — F3: 모든 길드가 분배 비율 초안을 만든다 (브랜치 claude/fix-ratio-draft-5ee167, Haiku 워크스루 2차 7단계·3차 4번)

- 원인: 분배 비율 탭의 조정 폼은 승인된 판이 있을 때만 그려졌고(`RatioPanel` `role === "operator" && approved`), SQL `propose_distribution_version`(029b/035)도 승인된 판이 없으면 `no_policy`로 거절했다. 첫 판을 쓰는 앱 경로는 없고 시드만 썼으므로, 실제 길드는 시트 유무와 상관없이 초안을 시작할 수 없었다. 시트에 비율 줄이 0이면 "조정 초안의 첫 값은 이 시트 기본값이에요"만 보였다.
- SQL `041_ratio_draft_any_guild.sql`(원격 미적용): `propose_ratio_draft`가 길드가 가진 것에서 시작한다. 승인된 시트 판 → 그 판 조정(035 규칙 그대로, 가중치 전부·합 100, 뗄 비율 0–99, 되짚은 수 거절). 승인된 시트 판이 없고 작업 서버 시트 정책(앱 서버가 토큰으로 읽음)에 조정 가능 칸이 있으면 → 첫 시트 초안(시트 값은 `sheet_pct`로 남김). 둘 다 아니면 → 기본 방식 초안: 엔빵·전투력(비율 없음) 또는 참여·전투력 비율(w1 + w2 = 100, `template_policy` 모양). 승인(035)은 그대로라 방식·매개변수가 `guild_policies`로 가고, 다음 보상 초안의 기본 방식(`face_read` `split_method_default`)이 된다. `split_template_weights`는 승인된 참여·전투력 비율로 몫을 낸다(보상 경로 연결은 인계). `distribution_policy_read`에 초안 방식·출처, `basis`, `split_default`를 더했다.
- 면: `lib/ratio/draft.js`(시작점·칸마다 바꿀 수 있는/없는 이유), `lib/ratio/handle.js`(POST 처리, 경로는 얇게), 기본 방식 초안이면 승인 때 작업 서버를 부르지 않음, Postgres 저장소가 비율 거절 코드를 이름으로 돌려줌. 작업 서버에 연결하지 못하면 시트 비율이 있을지 모르므로 초안을 막고 이유를 적는다.
- 금액 미리 보기는 브라우저 폼 안에서만 계산한다(`features/guild/client/RatioPreview.js`). `?budget=`을 읽지도 만들지도 않는다.
- 시험: 면 `lib/ratio/draft.test.mjs` 7, `lib/ratio/handle.test.mjs` 7, `lib/data/ratio.test.mjs` +1, `work-server.test.mjs` 2 고침(수식 안 숫자 줄을 버리지 않고 보인다), `product.service.test_face_ratio` 미리 보기 시험을 "주소의 금액을 읽지 않는다"로 바꾸고 시트 없는 길드 초안·승인 시험 추가. 면 `npm test` 357 중 350 통과·0 실패·7 건너뜀. 로컬 Postgres `product.service.test_v07_ratio_draft_remote` 6, `lib/data/ratio-draft.live.test.mjs` 2(초안 → 작성자 거절 → 다른 승인자 → 다음 보상 초안이 전투력으로 100/200/700). 계약 JSON·`VERSION`은 그대로다.
## 2026-11-30 — 참석자 없이 적은 보상이 승인자에게 가지 않던 문제 (F2, 브랜치 claude/fix-approval-queue-798dd2, Haiku 시험에서 발견)
- 원인(버그): `사진 없이 직접 적기`로 참석자를 고르지 않고 보상(내판가·분배 방식)을 적으면 `recordAttendance`가 행사만 만들고 초안을 만들지 않았고 내판가도 버렸다. 나중에 `명단 기록`에서 명단을 저장하면 `set_roster`는 "있던 초안"만 다시 만들었으므로 만들 초안이 없었고, 확정해도 `face_read`의 `staff.pending_runs`(초안·승인된 실행만)에 아무것도 없어 세 승인자 모두 `반영 대기`가 비어 있었다. 화면은 그 사이에 초안이 없는데도 "계산됨 · 승인 전"을 보였다.
- SQL `040_reward_waits_roster.sql`(원격 미적용): `events.reward_terms`(엔빵·전투력, 내판가, 검사 제약). `set_roster`는 실행이 하나도 없는 행사의 조건을 첫 명단 저장 때 초안으로 돌려주고(`from_terms`), `confirm_roster`는 조건이 있는데 초안이 없는 행사를 거절한다(`reward_awaits_roster`). 비율·시트 공식은 사람이 먼저 있어야 해서 기다리지 않고 "초안을 만들지 않았어요"라고 말한다(`lib/reward-terms.js`, 두 스토어 같은 규칙).
- 화면 문구: 참석자 없는 보상은 `계산됨` 대신 "참석자가 없어 아직 계산하지 않았어요…", 명단 저장은 초안을 만들었는지·다시 계산했는지·없는지를 따로 말한다. 길드 명단에만 들어간 신규 인원은 "기록의 참석 명단은 그대로예요". 내 현황 참여 줄은 실행이 없으면 `분배 전`(전에는 `승인 대기`), 초안이 있으면 `계산됨 · 승인 대기`. `반영 대기`가 행사 이름·날짜·합계를 받는다(전에는 모든 줄이 "침공"). 작성자 자신의 초안에는 반영 버튼 대신 "내가 만든 초안이라 승인할 수 없어요". fixture `face_read`의 `pending_runs`가 SQL처럼 반려된 초안을 빼고 `state`를 R101대로 준다.
- 시험: 면 `lib/reward-roster-flow.test.mjs` 7개(fixture), `lib/data/reward-roster.live.test.mjs` 3개(로컬 Postgres), `product.service.test_v07_reward_roster_remote` 3개, 면 서버 `test_face_participation` 3개 추가. 고치기 전 코드로는 실패함을 확인했다. 로컬 버리는 Postgres(001–040)에서 SQL 시험 85개 통과.
## 2026-11-30 — 접수 작업 패널: 항목마다 뜻과 할 일, 운영 안내, 작업 서버 로그 (F4, 브랜치 claude/fix-intake-actions-89b46e)
Haiku 시험(2026-11-30 3차, 합성 길드 `g-zeus`)에서 확정된 시트의 패널이 "확인 전 · 탭 순번 1 · 1건"만 보이고 누를 곳이 없었고, run 폴더에 운영 안내가 있는데도 "운영 안내는 아직 없어요"였고, `job.log`가 0바이트였다.
- 원인(안내): Postgres 경로의 `lib/jobs/db-view.js`가 `guide: null`을 고정으로 넣었고, 작업 서버는 운영 안내를 작업 줄에 쓰지 않았다. 로컬 경로(`jobs_view`)는 머리글만 읽고 다음 할 일은 버렸다. 이제 `handoff`(멈춘 실행은 `failure_files`)가 운영 안내의 요약(상태·머리글·다음 할 일·이슈별 대화창 문장·탭이 간 화면)을 실행 요약 `guide`로 내고, 두 작업 저장소(SQLite·Postgres)가 `summary.guide`로 쓰고, 면은 두 경로 모두 같은 모양으로 읽는다. 옛 실행 폴더는 `operator_guide.json`을 읽는다. 새 SQL은 없다(`summary`는 이미 jsonb).
- 패널: 이슈 줄마다 쉬운 뜻, 상태(확정된 작업의 "확인 전"은 "검토를 마치고 확정에 넣었어요"), 탭 이름, 할 일 하나. 할 일은 기존 경로만 쓴다: 다시 분류(A19 라우트, 계약 조건일 때만), 이 화면의 업로드 폼, 탭이 간 화면·원본 보기·분배 비율 링크. 남은 항목에는 할 일이 반드시 있다(모르는 종류는 다시 올리기). 대화창에 붙여 넣을 문장은 복사만 한다. 금액은 여기서 승인하지 않는다. 검사·단계는 접힌 칸으로.
- 불일치 셋: (1) `service_binding.json`(keep)은 `structure`의 검토 전 제안이고, `review.json`(combine)은 에이전트 검토가 바꾼 것이며, 확정 바인딩이 둘을 합친 결과다. 버그가 아니라 읽는 순서 문제라 실행 요약에 `decisions`(제안 → 검토 변경 수 → 확정본 개수)를 더하고 패널 "검사와 단계"에 한 줄로 보인다. (2) 인벤토리의 "안 읽은 탭"은 게임 프레임 팩에 이름이 없는 탭 수(이름으로 자리를 못 정함)이고 뒤 노드는 그 탭을 읽고 분류한다. 스키마에 설명을 달았다(값은 그대로). (3) 모델 호출 노드: `node_log` 줄마다 `model_calls`(그 노드에서 늘어난 `cost.calls`)를 적는다.
- 작업 서버 로그 `ax-agent/jobserver/joblog.py`: stderr에 JSON 한 줄씩 `server_start`·`wake`·`job_claimed`·`node_start`·`node_end`(초·모델 호출 수)·`job_finished`(상태·실패 코드·모델 호출·이슈 수). 허용 키만, 문자열은 짧은 코드만 통과하고 DSN·토큰·키·경로·탭 이름·금액 모양은 버리고 `dropped`에 키 이름만 남긴다.
- 시험: `ax-agent/pipeline/test_run_outputs.py` 6, `ax-agent/jobserver/test_joblog.py` 7, `test_pgstore.py` +2(작업 줄의 안내 = 실행 폴더 안내, 다시 올린 바뀐 탭), 면 `lib/jobs/actions.test.mjs` 10, `test_jobs_view` +2, `test_face_upload_queue` +1(Next 서버로 안내·할 일 렌더).
- 종단 확인: 버리는 로컬 Postgres(001–039) + 로컬 `ax-pipeline serve`(작업 역할, 모델 `none`) + 로컬 면(Postgres, `next start`)에서 합성 시트 업로드 → 대기 → 깨우기 → 확정 → 바뀐 탭으로 다시 올림 → 확정 + `reupload_changed_tab` → 패널에 안내와 링크, 더 큰 합성 시트 → `needs_review` 10항목 모두 할 일 있음. 1440px·375px(가로 넘침 0). 마지막 한 번은 모델 `local`(`claude -p`).
## 2026-11-30 — 총무가 경매를 열 수 없던 문제 수정 (F1, Haiku 시험 막힘 1)
- 시험 기록은 "경매 열기 폼이 초대 폼에 가려진다"였다. 로컬 Postgres(001–039, 경매 0건)에서 재현하니 겹침은 없었다: "직접 아이템 적기" 폼이 닫힌 `<details>` 안에 있어 경매가 없는 길드에서는 입찰 영역이 요약 한 줄(197px)로 줄고, 닫힌 폼은 그려지지 않는데도 DOM 좌표는 남아 그 자리를 차지한 초대 폼과 같은 좌표에 놓였다(`elementFromPoint` → `invite-form`). 눈에 보이는 컨트롤은 맨바닥에 있던 "초대 링크 만들기"뿐이었다. `.wrap`의 `overflow-x: hidden`은 `overflow-y`를 `auto`로 만들어 `hidden auto`인 스크롤 상자가 되어 있었다(높이는 내용 그대로).
- 고침: 총무의 경매 열기 폼 `<details id="auction-open-manual">`은 처음부터 열려 있고 요약은 눌러 접는 줄로 보인다. 초대 폼은 모든 총무 화면에서 닫힌 접기 `<details id="invite-fold" class="ui-fold invite-fold">` 안에 둔다(예전엔 시트 넣기 화면만 접었다). `.wrap`은 `overflow-x: clip`이라 스크롤 상자가 아니다.
- 고치다 드러난 두 번째 막힘: 열린 폼을 내도 Postgres에서는 403이었다. 폼의 숨은 `event_id`가 fixture 값 `"e-open"`이어서 `open_auction`의 `::uuid` 형변환이 실패했다. 이제 폼은 비워 보내고, `openAuction`(Postgres)은 길드의 가장 최근 일정(`events.happened_at`)을 쓴다. 일정이 하나도 없으면 `event_missing`을 "경매를 열 보스 일정이 아직 없어요. 보스 기록을 먼저 올려 주세요."로 거절한다(`lib/bids/refusal.js`). 실제 uuid를 보내면 그대로 쓴다.
- 시험(옛 코드에서 실패 확인): `test_face_bids` 두 개(경매 폼은 열려 있고 `bid-area` 안·`auction-open-manual` 안에 있으며 열기 버튼이 그 폼 안에 있다 / 초대 폼은 `bid-area`·경매 폼 밖의 닫힌 `invite-fold` 안에 있다 / 구성원에겐 초대 폼이 없다 / `.wrap`이 `overflow-x: clip`), 면 `bids-postgres.test.mjs` 4개(`"e-open"`이 uuid로 가지 않고 가장 최근 일정이 쓰인다·일정 없으면 열지 않고 읽을 수 있는 거절).
- 로컬 확인(버리는 Postgres 001–039, 합성 시드): 총무가 입찰 화면에서 폼을 채워 "입찰을 열어요" → 경매 1건 → 구성원 화면의 입찰 목록에 보임 → 구성원이 1500–2000 입찰 → "내 입찰 1500–2000". 1440px·375px 모두 폼·버튼이 보이고 버튼 자리의 `elementFromPoint`가 그 버튼이다(375px 가로 넘침 0).
- SQL·계약·`VERSION`은 그대로다.

## 2026-11-30 — 플랜 22: 총무 대화창의 모델 호출을 ax-agent 작업 서버로 (브랜치 claude/peaceful-feynman-ff05fc)

- min이 플랜 22 질문의 권장 답을 채택(D92): 맥락만(MCP·도구 없음), 대화 맥락은 허용 어휘 가림 유지, `model_usage_logs.feature` = `operator_chat`, 대화 모델 Haiku, 대화는 가린 글로만 로컬 `var/operator-chat/`와 작업 서버 Modal Volume에(Vercel·DB 아님).
- 작업 서버 `ax-agent/jobserver/chat.py`: `POST /chat/turn`(작업 토큰, 길드·대화 id·선택 작업 id·가린 대화·면 맥락·워크북 단어 해시) → 맥락을 다시 만들고(작업의 상태·이슈·`bundles.json`, 없으면 면 맥락 재검증) → 모델 한 번 → 답 전체 검사 → SSE `meta`/`delta`/`done`/`error`. 백엔드 `local`(`claude -p` `--tools ""` `--strict-mcp-config` `--no-session-persistence`, 빈 임시 폴더)·`api`·`none`(키 없을 때 정해진 문장)·`fake`. 길드별 1분 턴·하루 토큰 한도. `GET /chat/info`. `app.py`에는 포함 한 줄.
- 경계 `ax-agent/jobserver/chat_guard.py`와 규범 팩 `ax-agent/feature-context/features/operator-chat/`(`norms.md`, `boundary.json`, 버전 `operator-chat-norms-v1`, sha256): 지시문 같은 라벨 `suspicious_label`, 총무 글 가림, 최종 유출 검사, 출력 검사(`stray_number`·`false_claim`·`unknown_tab`·`workbook_word`·`prompt_echo`·`too_long`·`empty_reply`·`refusal`) → 안전 문장 + 검사 코드, 제안은 정해진 목록·상태만.
- SQL `039_operator_chat.sql`(원격 미적용): `model_usage_logs.feature`에 `operator_chat`, 열 `context_hash`, `ingest_issues.kind`에 `suspicious_label`, 작업 서버용 `model_usage_record_worker`·`ingest_job_read_for_guild`(`guildops_worker`만). 이슈 목록(`pipeline/issues.py`, `guide.py`, 갈래 A 문서)과 `usage_log.py`·면 `lib/usage.js`의 기능 목록도 맞췄다.
- 면 `features/operator-chat/`: `engine/model.js`는 작업 서버 클라이언트만(모델 SDK·`claude` 프로세스 없음, 작업 서버가 없으면 "작업 서버가 연결되지 않아" 문장), `prompt.js`는 턴 입력(가린 대화·구조 맥락·단어 해시), `graph.js`는 첨부를 업로드 대기열로(`ingest_enqueue_upload` + `POST /jobs/wake` + `GET /jobs/{id}`, `POST /jobs` 제거), `structure.js`는 지시문 같은 라벨을 통째로 가림, `conversation.js`는 저장 글을 가리고 제안을 기존 카드로, `server/routes.js`는 길드별 턴 관문(429). `client/`는 그대로.
- 인젝션 합성 세트 `examples/ax-agent/operator-chat/injection_set.json`과 실행기 `ax-agent/jobserver/chat_injection.py`. 시험: `jobserver/test_chat.py` 20, 면 `job-server.test.mjs` 9·`routes.test.mjs` 2 추가. 실제 `claude -p` 16턴: 유출 0, 상태 변화 0, 300자 넘는 답 0(개수는 `wiki/findings.md`).
- 로컬 확인: 로컬 작업 서버(`serve`, `local` 백엔드) + 로컬 면(fixture) 브라우저에서 질문 → 작업 서버 → `claude -p` → SSE 답, 사용량 줄(`operator_chat`, 팩 해시), 375px 가로 넘침 0·콘솔 오류 0.

## 2026-11-30 — 초대 참가가 브라우저와 Postgres에서 막히던 두 문제 (감독 세션, Haiku 시험에서 발견)

- 초대 화면은 토큰이 referrer로 새지 않게 `Referrer-Policy: no-referrer`를 보낸다. 이 정책에서 브라우저는 그 화면의 폼 POST에 `Origin: null`을 붙이고, 같은 출처 검사가 `null`을 거절해 모든 초대 참가가 403("같은 화면에서만")이었다(배포본도 같음). `sameOrigin`은 `Origin`이 `null`이거나 없으면 Fetch Metadata `Sec-Fetch-Site: same-origin`만 받는다(교차·같은 사이트·메타데이터 없음은 거절, 진짜 Origin이 있으면 그대로 비교). 시험 추가(옛 검사로는 실패).
- Postgres 면의 `redeemInviteCreateSession`이 `select fn(...) as r`로 표 반환 함수를 불러 행이 글자 `"(slug,uuid)"`로 와 `JSON.parse`가 실패했다(500, 트랜잭션은 되돌려짐). 열을 고르는 `select guild_slug, user_id from fn(...)`으로 바꿨다.

## 2026-11-30 — `guildops-remote-run`이 웹을 빌드 뒤 start로 띄움 (감독 세션)

- `next dev`는 `face_read` 검사가 500이라(알려진 문제) 로컬 실행 스크립트가 먼저 `next build`를 하고 `guildops-face start`로 띄운다. 빌드가 실패하면 아무것도 켜지 않는다(시험 추가). UI 작업 때는 `GUILDOPS_REMOTE_FACE=dev`.
- min의 첫 실행에서 main 폴더에 웹 의존성과 `.venv` 작업 서버 패키지가 없던 것을 감독 세션이 설치했다(`npm ci`, `pip install -r requirements-agent.txt`).

## 2026-11-30 — 작업 서버 첫 Modal 배포(모델 꺼짐)와 두 가지 수정 (감독 세션)

- min이 `guildops-wire-db --local-env`와 `guildops-wire-worker --skip-model-key --local-env`를 자기 터미널에서 돌렸다(둘 다 OK, 값은 출력 안 됨). 원격 SQL 038은 감독 세션이 적용했다(함수 88, RLS 없는 표 0).
- `product/bin/guildops-modal deploy --no-model`의 첫 배포에서 드러난 두 문제를 고쳤다. (1) Modal은 전역 함수만 불러온다: `build()` 안의 웹 함수 이름에 `<locals>`가 있어 배포가 거절됐다(`LocalFunctionError`). 함수의 `__qualname__`을 `serve`로 둔다. (2) 컨테이너는 이 파일을 `/root/modal_app.py`로 돌려 `parents[2]`가 `IndexError`였다. `repo_root()`가 배포 때는 저장소, 컨테이너에서는 `/app`을 준다. 시험 두 개를 더했다(수정을 빼면 실패함을 확인).
- 배포 주소 `https://aheayabaraya--guildops-ax-agent-serve.us-east.modal.run`, `/health` 200(처음 켜짐 약 5초). 주소의 지역 표시는 `us-east`다(설정은 `ap-southeast`, 확인 필요).
- 계약·`VERSION`·SQL은 그대로다.

## 2026-11-30 — 총무 AI 대화창을 떠 있는 창으로 (브랜치 claude/chat-widget-ecba89)

- min 지시: 대화창을 플랫폼 화면 오른쪽의 떠 있는 창으로(화면 끝까지 붙이지 않고 모달처럼 열고 접기, Messenger처럼 둥글게, 안쪽은 Claude 앱 느낌), 지금은 API 키가 없으니 로컬 `claude -p`로 대화 확인.
- 화면: `features/operator-chat/client/OperatorChatWidget.js`(+ `.module.css`)를 플랫폼 셸(`features/shell/view.js`)이 그린다. 총무·승인자만(구성원은 런처 없음, 라우트는 그대로 거절), 데모 길드 제외. 둥근 런처(“왜 이 숫자예요?” 알약 위) → 둥근 창(24px 모서리·그림자·16px 여백·높이 640px까지), 머리에 대화 목록·크게 보기(가운데 880px, 뒤 가림)·접기(대화 유지)·닫기. 접힌 동안 답이 오면 빨간 점. Esc 접기, Tab 가둠, 포커스는 열면 입력창·닫으면 런처. 760px 이하는 아래 시트(위 모서리 22px, 위 12px 틈, `visualViewport`로 키보드 위). 움직임은 `prefers-reduced-motion`이면 끔. 창이 열린 동안 알약은 숨김.
- 대화 상태·서버 호출을 `useOperatorChat.js`로 빼서 전체 화면 `/g/[guild]/operator-chat`과 창이 같이 쓴다(`ChatThread`, `ConversationList`). 전체 화면 모양은 그대로다. 창 안은 말풍선(내 말은 둥근 색 말풍선)·둥근 입력창·빈 화면.
- 고친 것: 멈춘 답을 150ms 한 번만 다시 읽어 서버 저장보다 먼저 읽으면 멈춤·다시 시도가 안 보이던 것(이제 정착할 때까지 250ms씩 최대 8번). 빈 입력창이 스타일 전에 잰 자리표시 글 높이로 커지던 것. 모델 글의 마크다운(`##`, `---`, `**`)이 그대로 보이던 것(`format.js`가 블록으로 나눠 React 요소로만 그림).
- 시험: `widget.test.mjs` 14(출시 컴포넌트를 서버 렌더로 그림 — 역할별 런처, 열림·크게·접힘·빨간 점 ARIA, 상태 전이, Esc, 포커스 대상, Tab 순환, 셸 마운트, 전체 화면 유지, 375px CSS), `format.test.mjs` 3. JSX는 Next에 들어 있는 Babel로 시험 때만 바꾼다(`client/test-support/jsx-loader.mjs`). `npm test` 311(통과 307, 건너뜀 4), main(#47–#49) 합친 뒤 331(통과 326, 실패 0, 건너뜀 5), `npm run build` 통과.
- 로컬 확인(`claude -p`, 픽스처, 합성 워크북, 대화 저장은 임시 폴더): 런처 → 열림 → 합성 `.xlsx` 첨부 턴(단계 5·탭 3·미정 2) → 자유 질문 답 스트리밍(조각으로 0→203→452→584자) → 중간 멈춤(서버에 `stopped` 저장, 창에 멈춤·다시 시도) → 다시 시도(끝까지 받음) → 답하는 중 접기 → 빨간 점 → 다시 열면 지워짐 → Esc 접기·포커스 런처 → Tab 양방향 순환 → 크게(가운데) → 닫기. 구성원 화면 런처 0·목록 API 403, 승인자 런처 있음, 전체 화면 그대로. 1440px·375px 가로 넘침 0. 화면 (캡처는 2026-11-30 정리 때 저장소에서 지웠다)(6장, 합성).
- 서버·엔진·SQL·`VERSION`·계약은 그대로다. 배포 모델 경로와 지킴은 플랜 22(다른 세션).

## 2026-11-30 — API 키 없이 두 경로: 모델 끈 Modal 배포와 로컬 모델 경로 (`guildops-remote-run`)

- min 지시: Anthropic API 키가 아직 없으니 실제 `ax-guildops`와 Modal에서 지금 돌리고, 모델 호출은 min 맥의 `claude -p`로 한다. Modal은 `claude -p`를 돌리지 못하므로 (가) Vercel 미리보기 → Modal(모델 꺼짐) → Supabase, (나) 로컬 면 + 로컬 작업 서버(모델 `local`) → 같은 Supabase.
- `ax-agent/jobserver/modal_app.py`: 배포 때 고르는 모델 `GUILDOPS_MODAL_PIPELINE_MODEL`(`api` 기본, `none`)을 `deploy_config`가 이미지 환경 `GUILDOPS_PIPELINE_MODEL`로 굽는다. 다른 값(`local`·`cache` 포함)은 거절. `none`이면 `startup_problems`가 `ANTHROPIC_API_KEY`를 요구하지 않고 그래프는 규칙만 돌아 모델 단계가 `needs_review`로 끝난다(이미 있던 `--model none` 동작, 다시 실행은 `model_off`). `product/bin/guildops-modal deploy --no-model`이 그 값을 넘긴다. `app.py` 라우트·`pgstore.py`는 바꾸지 않았다.
- `product/bin/guildops-wire-worker --skip-model-key`: 키를 묻지 않고 Modal Secret에 `GUILDOPS_JOB_TOKEN`·`GUILDOPS_JOB_DB_DSN` 두 키만 쓴다. 나중에 옵션 없이 돌리면 키를 묻고 세 키를 쓴다.
- `--local-env`(`guildops-wire-worker`·`guildops-wire-db`): 만든 값(작업 DSN·토큰, 웹 DB URL)을 `var/secrets/remote-run.env` 한 파일에도 쓴다. 새 도우미 `product/bin/guildops-local-env`: 값은 표준 입력으로만 받고, 같은 폴더의 600 임시 파일에 쓴 뒤 옮기며(폴더 700), 다른 스크립트가 쓴 키는 남긴다. 저장소 안인데 git이 무시하지 않는 경로, 심볼릭 링크, 상대 경로는 아무것도 바꾸기 전에 거절. `var/`는 이미 `.gitignore`에 있다.
- `product/bin/guildops-remote-run`: min이 자기 터미널에서 돌린다. 파일을 줄 단위로 읽고(source하지 않음, 출력하지 않음) 본인 소유·600·세 키·두 URL이 `ax-guildops` 트랜잭션 풀러(`<역할>.hexctebqzssokukdgirt@*.pooler.supabase.com:6543`, 역할도 맞아야 함)가 아니면 거절. 로컬 작업 서버(`ax-pipeline serve`, 127.0.0.1:8790, 모델 `local`, 작업 DSN·토큰만)와 로컬 면(`guildops-face dev`, 127.0.0.1:3456, Postgres 백엔드, 웹 URL·`GUILDOPS_JOB_URL`·같은 토큰만)을 각자 프로세스 그룹으로 켜고 두 주소만 출력한다. 출력은 `var/remote-run/*.log`(600). Ctrl-C면 둘 다(자식까지) 끄고, 하나가 끝나면 다른 것도 끈다.
- `guildops-wire-db`: `GUILDOPS_WIRE_WORKDIR`(시험용 링크 폴더)를 wire-worker처럼 받고, supabase 오류는 비밀번호를 `[hidden]`으로 가려 보인다(전에는 그대로 보였다).
- `guildops-modal checklist`와 `NEXT.md` 1번: min이 칠 순서 `guildops-wire-db --local-env` → `guildops-wire-worker --skip-model-key --local-env` → (감독) `guildops-modal deploy --no-model` → `guildops-remote-run`.
- 시험: `jobserver.test_modal_app` 12(새 2: `none` 배포가 키 없이 시작, 다른 값 거절, 배포 스크립트가 `--no-model`일 때만 넘김), `test_wire_worker` 23(새 6: 키 입력 없음·Secret 두 키, 나중 실행이 키 추가, 600 파일·같은 값·값 출력 없음, 다른 키 보존·644를 600으로, 저장소 안 무시 안 되는 경로·심볼릭 링크·상대 경로 거절), `test_remote_run` 15(git 무시 확인, wire-db `--local-env`, 실행기: 각자 값만 받음·두 주소·Ctrl-C에 손자 프로세스까지 종료·한쪽 종료 시 다른 쪽 종료, 파일 없음·600 아님·심볼릭 링크·다른 호스트·다른 프로젝트·다른 역할·이상한 줄 거절, 값 출력 없음). 요구사항 R140–R142.
- 원격 Supabase·Modal·Vercel에는 돌리지 않았다(min과 감독 세션 몫).

## 2026-11-30 — 작은 화면 마무리: 추첨 검증 칸, 분배 날짜, fixture 원장 숫자, 비교 시드, 반려 되돌리기 시험 (브랜치 claude/small-ui-b68d73)

- 감독 세션 요청(`NEXT.md` 작은 남은 일). 코드는 `product/face`와 시험뿐이다. SQL·계약·`VERSION`은 그대로다(새 마이그레이션 없음: 읽기 모델 `face_read`·`auction_live`가 이미 닫힌 경매에만 시드를 주고, 해시는 얼굴 층에서 닫힌 경매에만 싣는다).
- **끝난 경매의 추첨 검증 칸.** 마감된 경매 카드에 경매 번호·시드 해시·시드·해시 일치 확인, 추첨이 있었으면 "직접 다시 계산해요"(후보를 캐릭터 번호 순으로 줄 세워 SHA-256 앞 8자리 mod 후보 수)와 이 경매의 후보 수·순번을 보인다. `drawVerification`(`lib/bids/draw-record.js`)이 계산하고, 기록된 낙찰자를 재현하지 못하면 재현했다고 말하지 않는다. 마감 전에는 시드도 해시도 화면 데이터(`listAuctions`의 두 백엔드)·HTML·`/auctions/<id>/live`(`seed_hash: null`) 어디에도 없다(전엔 해시가 열린 경매 데이터에 실려 있었지만 화면은 닫힌 경매에서만 썼다). fixture 봉인 경매의 해시가 시드와 맞지 않던 것을 맞췄다. 로컬 Postgres에서 SQL `close_auction`이 고른 낙찰자를 화면의 순번이 그대로 재현했다.
- **분배 결과의 날짜 칸.** Postgres `export_rows`는 이미 날짜를 줬고, fixture는 비워 두었다(구성원 "내 분배 결과" 표의 날짜 칸이 빈칸). fixture 분배 줄은 이벤트 날짜 또는 원장 줄 날짜, 원장 줄은 자기 날짜를 갖는다. **카드 여백**은 2026-11-28 `8d2aab1`(분배 비율 카드 가장자리 여백)로 이미 되어 있었고, 375px·1440px에서 분배 비율·은행·입찰 카드를 다시 보았다(가로 넘침 없음, 고칠 곳 없음).
- **fixture 화면의 돈 숫자를 원장에서 읽는다.** 내 은행(원장 잔액), 기간 내 몫(기간 안 `credit`), 길드 보유금(구성원 잔액 합), 길드 잔여, 기간 확정 분배(기간 안 `credit` 합). 승인해 반영한 분배와 출금이 숫자를 움직인다(QA 3번의 120 대 333 불일치와 반영 뒤 안 바뀌던 것). 홈 줄(`HISTORY`)·정산 내역 줄(`SPLITS`)은 그대로다. 바뀐 숫자: 내 은행 120 → 333(원장 300 + 33), 기간 내 몫 33 → 333(7일·1달), 1일은 33, 길드 보유금 120 → 533, 기간 확정 분배 33 → 533(7일·1달), 1일 33, 잔여 0 그대로, 진행 중 입찰 1 그대로. 홈 줄 "일 침공 +33"이 원장에도 있도록 fixture 시드에 합성 반영 분배 하나(`run-seed-display`, 33, 2026-11-23)를 더했다. 기준선 시험 다섯(`test_member_home_has_status_and_no_forms`, `test_period_switch_keeps_posted_chip_and_filters_rows`, `test_ui_home_missing_value_not_zero_and_no_draft`, `test_ui_home_groups_bundle_metric_and_list`, `test_ui_bank_pending_amount_not_in_member_response`)의 기대값을 고쳤다. 서버 하나를 공유하는 시험이 앞선 시험의 반영에 따라 숫자가 달라져서, 이 다섯은 정확한 값 대신 관계(홈 은행 = 개인 은행 탭 잔액, 1일 ≤ 7일 = 1달, 시드 하한)로 바꿨고 정확한 시드 값은 새 저장소(`face-read.test.mjs`)에 고정했다.
- **얼굴 Postgres·fixture 비교.** 합성 시드를 저장소에 올리고(`examples/db/parity/seed.sql`) 봉인 모양·마감 경매와 시작 잔액 요청을 더했다. 로컬 scratch Postgres(001–037 적용)에서 다섯 화면이 줄 단위로 같다(125·87·99·59·72줄). 비교 스크립트 `examples/db/parity/compare.mjs`. 기록 `goals/streams/face-parity-fixture-postgres-2026-11-28.md` 끝 절.
- **반려 → 계산 되돌리기 시험.** `postgres-reject-calc.test.mjs`(오프라인 3): 계산 초안 반려는 저장된 토큰을 작업 서버 `/records/restore`로 보내고, 되돌리기가 거절·서버 꺼짐·미설정이면 반려 트랜잭션이 롤백된다. 실사 시험 한 개(`postgres-calc.live.test.mjs`): 진짜 Postgres에서 되돌리기가 실패하면 초안이 `draft`로 남고, 성공하면 `rejected`가 되고 토큰이 간다.
- 시험: `cd product/face && npm test` 305개(300 통과·5 건너뜀), `npm run build` 통과, Python 얼굴 시험(`test_next_face`와 그 상속 모듈)과 실사 시험(로컬 Postgres) 확인.
- 찾았지만 고치지 않음: `next dev`에서 `face_read` 검증이 500(`validate.js`의 `fileURLToPath(new URL)`), 실사 시험 앞의 둘은 작업 서버 없이는 실패(엔진 이전 경로).
## 2026-11-30 — 웹 업로드 → 작업 대기열 → 깨우기 (플랜 23, 브랜치 claude/upload-queue-63b09c, 병합 전)

- 감독 세션 지시(NEXT 3단계): 웹에서 올린 시트를 작업 서버 대기열에 넣고 작업 서버를 깨운다. Claude가 직접 구현(Grok 없음). 플랜 `goals/plans/23-web-upload-queue.md`.
- SQL `product/db/v07/038_upload_queue.sql`(원격 미적용): `ingest_enqueue_upload(길드, actor, bytes)` security definer, `guildops_app`만 실행. 세션 사용자 = actor, 그 길드 총무·승인자, 데모 길드 아님, 1바이트–10MiB, zip 머리, 진행 중 작업 없음, 보관 업로드 다섯 개 미만일 때만 `ingest_files`에 저장하고 `ingest_jobs`에 대기 작업 하나. 해시는 SQL이 계산, 길드별 advisory 잠금.
- 작업 서버: `POST /jobs/wake`(토큰) = `ingest_requeue_stale(10)`·`ingest_files_expire()`(새 저장소 메서드 `requeue_stale`·`expire_files`, `PsqlRunner`는 그대로) 뒤 대기열을 요청 안에서 비운다(`GUILDOPS_WAKE_DRAIN_SECONDS` 기본 780, 마감 뒤 새 작업 시작 안 함). 일꾼 스레드와 잠금 하나(`app.state.job_lock`)를 같이 써서 한 번에 한 작업. 비우는 깨우기는 하나뿐이고 다른 깨우기는 정리만 하고 바로 답한다(`draining: true`). 저장소에 닿지 못하면 503.
- Modal 0개로 줄이기에 대한 선택: 깨우기 요청 안에서 돌려 요청이 열린 동안 컨테이너가 꺼지지 않게 하고, 그래도 멈춘 작업은 10분 뒤 다음 깨우기가 대기로 되돌린다(세 번째면 `failed`). 다음 깨우기는 다른 업로드, 다시 분류, 대기·진행 중 작업의 접수 화면 열기(`after()`)다. 면의 짧은 연결이 끊길 때 Modal이 입력을 끝내는지는 배포 뒤 확인.
- 면: 시트 넣기 POST는 세션을 먼저 본다(세션 없음 → 401, 로컬 개발 역할 스위치가 켜진 fixture만 예외). 작업 서버가 설정되고 저장소가 Postgres이면 업로드(총무·승인자)는 zip 한도 검사 뒤 대기열로 가고 202 `{queued, job, wake}`. 깨우기는 2.5초만 기다린다(`sent`·`pending`·`failed`·`off`, 작업은 언제나 대기로 남음). 그 밖에는 예전 Node 읽기가 그대로다(이유는 플랜 D-a). 접수 작업 패널은 DB 작업 줄·이슈를 읽고(대기 중·분석 중·지금 단계), "다시 분류"는 `needs_review` + `classification_failed`·`model_failed`일 때만.
- 시험: 작업 서버 깨우기 7, Postgres 깨우기·복구 5, SQL 038 9, 면(Next + Postgres + 가짜 작업 서버) 9, fixture 면 401 1, node 12. 로컬 종단: 버리는 Postgres(001–038) + 로컬 `ax-pipeline serve`(worker 역할) + Postgres 면 + `examples/` 비율 사례 생성기의 합성 시트로 브라우저에서 업로드 → 작업 → 분석 결과(`needs_review`, 이슈 2) → 패널, 375px 가로 넘침 없음, 작업 서버를 끈 채 올리면 대기로 남고 다시 켜면 처리됨.
- 문서: REQUIREMENTS R129–R135, FUNCTIONAL_SPEC·ARCHITECTURE(흐름 그림), `flows.json` 시트 넣기 흐름, 갈래 A 연결 계약에 `/jobs/wake`, `NEXT.md`·`STATUS.md`. 결정 채택 없음(`wiki/decisions.md` 그대로). 계약·`VERSION` 그대로.
## 2026-11-30 — 작업 서버 비밀 연결 스크립트 (`product/bin/guildops-wire-worker`)

- 문제: 작업 서버의 DB 역할 `guildops_worker`(030)는 NOLOGIN이고 로그인 사용자를 만드는 스크립트가 없어 Modal Secret에 넣을 DSN이 없었다.
- `product/bin/guildops-wire-worker`: min이 자기 터미널에서 한 번 돌린다. `ax-guildops` 링크 확인 → 로그인 역할 `guildops_worker_login`(새 비밀번호, `guildops_worker` 상속, 다른 역할·표 권한이 있으면 SQL이 거절) → 풀러 6543 DSN(`sslmode=require`)·작업 토큰·숨김 입력 API 키 → Modal Secret `guildops-ax-agent`(600 임시 파일, `--from-json --force`, 항상 지움) → Vercel `GUILDOPS_JOB_TOKEN`(표준 입력, `--job-url`이면 `GUILDOPS_JOB_URL`도). 출력은 키 이름과 OK/failed, CLI 오류는 값을 `[hidden]`으로 가린다. 다시 돌리면 세 곳이 같이 바뀐다.
- 권한 방식: 상속(`inherit`). 작업 저장소는 psql 한 번에 030 함수 하나(security definer)를 부르므로 역할 전환이 필요 없고, 트랜잭션 풀러에서 세션 `set role`이 남지 않는 문제도 없다. `ax-agent/jobserver/pgstore.py`는 바꾸지 않았다.
- `product/bin/guildops-modal checklist`: `pip install modal` → `uv tool install modal`, 비밀 단계는 이 스크립트.
- 시험 `product/service/test_wire_worker.py` 17(가짜 `supabase`·`modal`·`vercel`, PATH는 가짜와 시스템 폴더만, HOME은 임시 폴더): 값이 출력·남은 파일·인자에 없음(CLI가 입력을 되읊으며 실패해도), 임시 파일 삭제, 잘못된 프로젝트 거절, 빈·이상한 키 거절, 역할 SQL은 소속 부여 하나뿐. 로컬 Postgres(001–037) 4개: 만든 역할이 생성된 비밀번호로 로그인해 `ingest_claim_job`을 부르고 표는 못 읽음, 작업 저장소(`PsqlRunner`)가 그 역할로 돎, 다시 돌리면 옛 비밀번호 거절, 표 권한이 붙은 역할이면 스크립트 실패. 요구사항 R128.
- 원격 Supabase·Modal·Vercel에는 돌리지 않았다(min 몫).

## 2026-11-30 — 문서 점검: 다음 손·상태 다시 쓰기, 끝난 플랜 보관, CI 브랜치 목록 (감독 세션)

- min 지시: 기록·갱신해야 할 문서를 검토하고 빠진 일을 찾아 `NEXT.md` 등을 갱신한다.
- `NEXT.md`: 끝난 일과 지난 갈래 메모를 빼고 다시 썼다(지금, 다음 손 다섯 단계, min이 정할 것, 작은 남은 일, 백로그). 지난 내용은 이 파일과 `goals/streams/*.md` 세션 노트에 있다. 외부 연결 표에 Modal 줄과 Vercel 작업 서버·크론 환경변수를 더했다.
- `STATUS.md`: 지금 상태 표로 다시 썼다. #44 병합 때 생긴 중복 행(옛 `face` 출시 줄, 초안 #18 줄)과 이미 병합된 PR을 "병합 안 함"으로 적은 줄, 옛 원격 표 개수(37개)를 지웠다. "사진은 저장하지 않는다"를 D70(24시간 임시 보관)에 맞췄다.
- 찾은 빠진 일(코드 확인): 웹 업로드 → `ingest_files` → `ingest_jobs` 경로 없음, `ingest_requeue_stale`·`ingest_files_expire`를 부르는 곳 없음(올린 워크북 바이트가 DB에 남음), 사진 정리 크론 없음(`vercel.json`에 `crons` 없음, 만료 사진은 읽기에서 거절되고 다음 저장 때 지워짐), 끝난 경매 추첨 시드 해시 표시 없음. 모두 `NEXT.md`에 올렸다.
- 끝난 플랜 53개를 `goals/plans/`에서 `goals/archive/plans/`로 옮겼다(10–21, UI-01–10·04b·14·15a·15b·16·17, R01·R03·R04, v2 F0–F4e, v3 B1–B6). 남은 열린 플랜은 UI-11·UI-12·R02. `goals/plans/10-next-face.md`(보관본을 가리키는 메모)는 지웠다. 참조 경로를 고쳤고 `goals/README.md`·`goals/archive/README.md`를 맞췄다.
- `.github/workflows/docs.yml`: 지운 브랜치 `feat/v2-sheet-fidelity`를 통합 브랜치 목록 두 곳에서 뺐다(`main`만).
- `wiki/status.md`: 중복 2차 줄을 지우고 "없는 것"·"다음으로 미룬 일"을 지금에 맞췄다.
- 플랜 22(제안) `goals/plans/22-operator-chat-via-ax-agent.md`: 총무 대화창을 ax-agent 작업 서버에 붙인다(로컬 `claude -p`, 배포는 Modal 안에서 API). 권장은 MCP가 아니라 맥락만 제공. 지킴 네 층(입력 경계·규범 기능 팩·출력 경계·작업 흐름)과 인젝션 합성 세트 완료 조건. 찾은 어긋남 둘: 대화창의 원격 그래프 경로가 `POST /jobs`를 부르는데 배포 작업 서버는 501로 거절, 대화창은 탭 이름을 허용 어휘로 가리고 ax-agent는 D86대로 원문을 보냄.
- 코드·계약·`VERSION`은 그대로다.

## 2026-11-30 — 열린 PR 병합과 브랜치·세션 정리 (감독 세션)

- min 지시: 열린 PR을 main에 넣고 브랜치와 하위 세션을 정리한다.
- 병합: #43(작업 서버 Modal 준비, 쓰지 않을 때 컨테이너 0개), #19(신생 길드 템플릿 메모), #44(갈래 C 총무 AI 대화창, #20을 main 폴더 구조로 다시 만듦). #20은 닫았다.
- 요구사항: main에 R119–R122가 두 번 있었다(#42와 #43). Modal 네 행을 R124–R127로 옮겼다(#44).
- 문서: `NEXT.md` 다음 손을 다시 썼다(min 배포 체크리스트, `.temp` 옮기기, 웹 업로드 연결과 작업 서버 깨우기·멈춘 작업 되살리기, 실제 길드 QA, 남은 결정). 갈래 A·B·C 인계 문서 끝에 세션 노트 2026-11-30. `NEXT.md`에 중복으로 들어간 옛 문단 하나를 지웠다.
- 코드·계약·`VERSION`은 그대로다.

## 2026-11-29 — 작업 서버 Modal 배포 준비 (갈래 A, 브랜치 feat/v3-a-modal-deploy, D90)

- min 지시: 원격 SQL 적용과 작업 서버 배포. SQL 쪽은 감독 세션이 `ax-guildops`에 022–037을 적용했다(파일마다 한 트랜잭션, 적용 뒤 표 54개·함수 87개가 로컬 001–037 적용본과 같고 RLS 없는 표 0개, 적용 전 버리는 로컬 Postgres에서 001–037과 SQL 시험 80개 통과, 원격에는 SQL 시험을 돌리지 않음). 이 PR은 작업 서버를 Modal에 올릴 준비다. **배포는 하지 않았다**(이 기계에 `modal` CLI와 로그인이 없다).
- `ax-agent/jobserver/modal_app.py`: FastAPI 앱과 작업 일꾼을 한 컨테이너에서 돌린다. 길드별 계산 저장소(SQLite)·정책·배치 파일을 일꾼(시트 올리기)과 기록 경로(`/records/calc`, `/policy/*`)가 같이 읽고 쓰고, 길드별 잠금은 프로세스 잠금이라 `max_containers=1`이다. 작업은 컨테이너에 없고 `ingest_jobs` 행(플랫폼이 쌓음)과 `ingest_files`(올린 파일)라서 재시작해도 잃지 않는다. 작업 폴더·모델 캐시·검토 저장소는 Modal Volume `/data`이고, 끝난 작업과 성공한 쓰기 요청마다 commit한다. 지역 `ap-southeast`(`GUILDOPS_MODAL_REGION`으로 바꿈, 빈 값이면 고정 안 함), 요청 제한 900초(그래프 한 번은 요청이 아니라 일꾼 스레드라 이 제한에 걸리지 않음), 쓰지 않을 때는 컨테이너 0개(2026-11-30 min: 총무가 처음 시트·이미지를 넣을 때만 쓰므로 상시 켜지 않음, 요청이 오면 켜지고 마지막 요청 600초 뒤 꺼짐, `GUILDOPS_MODAL_MIN_CONTAINERS=1`이면 상시 1개). 대기열 행만으로는 깨어나지 않으므로 앞으로 만들 웹 업로드 경로가 작업을 쌓은 뒤 작업 서버를 불러야 한다. 비밀 값은 코드에 없고 Secret 이름 `guildops-ax-agent`(키 `GUILDOPS_JOB_TOKEN`·`GUILDOPS_JOB_DB_DSN`·`ANTHROPIC_API_KEY`)만 참조한다. 키가 없으면 컨테이너가 시작하지 않고 이름만 말한다. 모델 가설(`GUILDOPS_RATE_HYPOTHESIS`)은 꺼짐 그대로다.
- 고친 것: `jobserver/app.py`에 `build_store`와 `create_app(on_change=)`(성공한 쓰기 요청 뒤에 부름, 오류는 삼킴), `jobserver/worker.py`의 `Worker(after_job=)`와 저장소 오류에 죽지 않는 일꾼 루프, `GUILDOPS_WORKER_POLL_SECONDS`. 로컬 `serve`는 그대로다.
- 진입점 `product/bin/guildops-modal check|checklist|deploy`. `check`는 배포 설정과 시험을 Modal 없이 돌리고, `deploy`는 `modal deploy`를 부른다. min의 체크리스트는 이 스크립트와 `NEXT.md`.
- 시험 `ax-agent/jobserver/test_modal_app.py` 10: Modal 없이 모듈이 불러와지고, 설정(한 컨테이너·Volume·Secret 이름·지역), 코드에 비밀 값이 없음, 시작 거부(이름만), `build(modal)`이 Modal에 주는 값(기록하는 대역), 성공한 쓰기만 commit하고 commit이 실패해도 응답이 깨지지 않음, 일꾼이 작업 뒤 commit하고 저장소 오류에 죽지 않음, 마운트한 파일만 복사한 폴더에서 서버를 띄워 합성 통문서 작업 하나를 그래프로 돌림(마운트 목록에서 `product/service`를 빼면 실패). 전체 `ax-pipeline test` 185(건너뜀 1).
- 처음 배포에서만 확인되는 것: 이미지 빌드(Python 3.14 핀), 지역 이름, `modal.concurrent` 데코레이터 순서, Volume commit 동작.

## 2026-11-29 (4차) — 근거 이유 문장과 drift 막기 (갈래 B, 브랜치 feat/v3-b-rate-evidence, main 위)

- A PR #40 병합(main 1f9bd92) 뒤 갈래 B 쪽을 줄였다. 근거 칸 지정 화면, SQL 038, 지정용 API 호출, 지정 시험은 뺐다(min: 총무 부담, 지금 필요한 그룹 0개).
- 남긴 것: 근거 이유(`rate_no_evidence`·`rate_literals`·`rate_values_empty`·`rate_ambiguous`·`rate_search_limit`·`rate_proof_diff`·`rate_drift`)와 `amount_not_whole`의 한국어 문장(총무가 시트를 확인하라는 문장), 이슈 `rate_unexplained`·`rate_drift`의 문장(`issueSentence`, 접수 작업 목록), `rate_drift` 그룹의 판매 합계 기록 막기(`engine-record.js`), 몫이 원 단위가 아니면 초안 없음(`postgres.js`).
- 요구사항: main에 R114–R117이 두 번 있었다(A의 #40과 B의 #38·#39). B 쪽 네 행은 R118–R121로 옮기고 새 행은 R122–R123.
## 2026-11-29 — 수식 안 숫자의 증거를 계속 찾기 (갈래 A, 브랜치 feat/v3-a-rate-evidence)

- min 지시: 남은 그룹도 근거를 찾고, 한 번만 풀지 않고 계속 풀 수 있게. 증거를 코드 분기가 아니라 버전 있는 패턴 목록으로 옮겼다(`ax-agent/feature-context/contracts/rate-evidence.v1.unapproved.json`, 검증기는 `ax-agent/pipeline/rate_evidence.py`). 첫 패턴은 이전의 같은 탭 합계·분배 칸이고, 형제 탭의 합계·분배 칸과 다른 탭 판매·거래 열의 키별 합이 더해졌다. 증명은 모든 패턴이 같다(합계·cut·점수 합으로 다시 만든 수가 시트의 수와 정확히 같음).
- 우연 방지: 다른 탭을 보는 패턴은 이 길드가 이미 증명한 cut만 쓰고, 수의 마지막 자리 한 칸이 수의 0.5% 이하일 때만 쓰며(합성 자료에서 실제 오탐이 나서 넣음), 맞는 (합계, cut)이 하나여야 한다(아니면 `rate_ambiguous`). 한 수식 계열이 90% 이상이고 나머지 줄 값이 비면 그 계열로 본다(`rate_literals` 완화). 검색 시간 제한(`rate_search_limit`).
- 계속: 매 실행에서 같은 단계가 돈다. 이전에 증명된 근거는 새 시트에서 다시 증명해 이어받고(`carried`), 관계가 깨지면 조용히 덮지 않고 `rate_drift`(이슈 `policy_unresolved`)로 낸다. 못 푼 그룹은 이슈 `rate_unexplained`로 운영 안내서에 보인다(기존 이슈 종류 안에서 해결, 새 종류 없음).
- 모델 가설(기본 꺼짐): 새 작업 단위 `rate_hypothesis`(노드 implement, `model-context/work_units/rate_hypothesis.md`, `model-output/rate_hypothesis.schema.json`, 컨텍스트 목록 갱신). 탭 이름·머리글만 받고 숫자는 받지 않으며(프롬프트 검문), 탭·열 머리글만 가리킨다. 같은 증명이 받쳐 줄 때만 채택하고 아니면 버려 센다(`model_rejected`, code `rate_hypothesis`). 채택된 근거는 배치에 남아 다음 실행이 다시 증명한다.
- min 판단(2026-11-29): 남은 그룹은 지금 풀지 않는다. 모델 가설 단계는 기본 꺼짐(`GUILDOPS_RATE_HYPOTHESIS=1`일 때만), 총무가 근거 칸을 지정하는 길(`POST /rates/evidence`)은 이 PR에서 뺐다(B의 #41 브랜치에 남아 있음). 근거 없는 옛 주 탭을 기록 대상으로 고르는 위험은 총무의 마지막 확인에 맡긴다(아직 decisions 채택 아님).
- 중복 없이: 새 정책 파일·비율 저장소·계산기·증거 저장소는 없다. derived 구조, distribution-policy, lift/apply, record_layout, `carry_cuts`를 넓혔다. 계약은 새 파일 `distribution-policy.v0.3.unapproved.json`(v0.1·v0.2 유지)과 패턴 데이터 `rate-evidence.v1.unapproved.json`. `VERSION`·매핑 계약은 그대로다.
- 시험: `test_rate_evidence.py` 17(첫 실행 세 패턴, 새 주 탭 자동 풀림과 이전 증명 이어받기, 깨진 관계 `rate_drift`, 증명된 cut이 없을 때·다른 cut·합계가 둘일 때·정밀도 부족일 때 채택하지 않음, 기본 꺼짐과 켰을 때만 도는 것(둘 다 실패시킴), 모델 가리킴 채택·버림·제시하지 않은 탭·숫자가 프롬프트에 없음). 전체 `ax-pipeline test` 175(건너뜀 1).
- 실제 세 시트(로컬 복사본, 개수와 PASS/FAIL만): 로드나인 `rate_rows` 8 중 6 풀림(같은 탭 5, 형제 탭 1, 판매·거래 열 합 0), 2 남음(`rate_no_evidence`). 히트2 1(`rate_literals`), 제우스 18(`rate_no_evidence`) 남음. 풀린 6개: 수 재현 6/6, lift 0 차이·결과 7520/7520, 시트 자신의 합계·점수 기록 271/271·사슬 6/6·복원 6/6, 새 기록 정답 6/6, cut 25% 승인 뒤 6/6. 모델 가리킴(켜고 한 번 실제로 돌려 봄) 20개(로드나인 2, 제우스 18) 채택 0·버림 20. `wiki/findings.md` 마지막 절.

## 2026-11-29 (2차) — 승인할 때 lift, 흐름 시험 (갈래 B, 브랜치 feat/v3-b-derived-total)

- 승인: 되짚은 수가 lift되지 않았으면 승인 화면이 `POST /policy/lift`(초안 작성자 → 승인자)를 먼저 부르고, 성공 뒤에만 `POST /policy/apply`와 저장소 승인을 한다(`lib/ratio/approve.js`). lift가 거절되면 apply를 부르지 않는다.
- SQL: `037_draft_proposer.sql`은 `distribution_policy_read` 초안에 `created_by`(작성자 user id)를 더한다. 나머지는 029b와 같다. 원격에는 적용하지 않았다.
- 시험: `approve.test.mjs` 9(같은 사람, lift 거절 시 apply 없음, 다른 길드 키, 증명 차이, 대상 없음, 작성자 모름, 서버 꺼짐). `test_jobserver.py::test_a_lift_names_only_its_own_guilds_numbers`. 흐름 `derived-flow.live.test.mjs`(실제 데이터베이스, 기본 건너뜀).
- 흐름 결과: 합성 로드나인 되짚기 사례를 깨끗한 데이터베이스에서 한 번 돌려 통과. cut 20%(240 / 400, 잔여 160), 25%(225 / 375, 잔여 200), 승인 안 된 10%는 무시, 반려는 원장을 바꾸지 않는다. 개인 은행 465 / 775.
- 보상 등록 최종 단계를 운영 빌드 브라우저에서 확인: 파생 그룹은 판매 합계와 점수 칸, 고정 그룹은 판매 합계 칸 없음(데스크톱·375px).

## 2026-11-29 — 판매 합계 되짚기 화면 연결 (갈래 B, 브랜치 feat/v3-b-derived-total)

- 보상 등록 화면: `accepts_total` 그룹에만 「판매 합계」 칸과 사람별 점수 칸을 보인다. 거절 이유는 한국어 문장(`engine-reasons.js`)으로 인라인에 보이고 페이지는 유지된다.
- 흐름: 엔진 답으로 초안을 만들고 기존 승인·원장·은행·CSV 경로를 그대로 쓴다. 반려는 `POST /records/restore`로 되돌린다.
- 비율 화면: 뗄 비율을 한 줄로 보이고, `derived_by` 배수는 읽기 전용「판매 합계에서 계산됨」이다. 새 화면·새 비율 저장소·새 API는 없다.
- 시험: `npm test` 251 통과, 0 실패, 3 건너뜀. `npm run build` 통과. 실제 브라우저에서 판매 합계 입력 최종 단계는 아직 확인하지 않았다.

## 2026-11-29 — 수식 안 숫자를 판매 합계에서 되짚기 (갈래 A, 브랜치 feat/v3-a-derived-rate)

- min 승인: "수식 안 숫자" 역추적을 넣고, 방식만 적지 않고 결과값까지 반영한다. 구현 노드(`ax-agent/pipeline/record_layout.py`)가 `rate_rows` 그룹마다 수식 안 숫자가 어디서 왔는지 찾는다. 같은 탭에 손으로 적은 합계 칸 T와 분배 칸 D가 `D = T × (1 − cut)`과 `수 = 자른(D ÷ 점수 합)`을 둘 다 보이고 T로 다시 만든 수가 시트의 수와 정확히 같을 때만 그룹에 `derived`를 붙인다(결정론적 코드, 모델 아님). 아니면 고정값이고 이유(`rate_literals`·`rate_values_empty`·`rate_no_evidence`·`rate_ambiguous`·`rate_proof_diff`)를 남긴다. 제안일 뿐 운영 규칙으로 잠그지 않았다.
- 결과 반영: `POST /records/calc`가 `derived` 그룹에서 `total`(판매 합계)과 `value:<이름>`을 받으면 `product/service/record_layout.py`가 수 = 자른(`total × (1 − cut) ÷ 점수 합`)을 승인된 lift가 만든 입력 칸에 쓰고 엔진이 몫을 다시 계산한다. 기록에 없는 줄은 0, 남는 잔여는 길드 잔여로 `remainder`, 응답에 `derived {total, cut_pct, pool, rate}`가 더해진다. 설명 없는 그룹·lift 전·나쁜 값은 칸을 쓰지 않고 거절한다(`rate_unexplained`, `rate_not_lifted`, `bad_total`, `bad_value`, `value_sum_zero`, `no_cut`, `bad_cut`, `rate_zero`, `total_not_accepted`).
- 중복 없이: cut은 기존 분배 정책의 비율 하나(`group: cut`, `POST /policy/apply`로만 변경, 승인 전에는 시트의 값, 다시 올려도 사람이 바꾼 값 유지)다. 수식 안 숫자의 입력 칸은 기존 `/policy/lift` 경로를 그대로 쓰고 `derived_by`로 손 조절을 막는다. 새 비율 저장소·정책 파일·화면 경로·분배 계산기는 만들지 않았다. 새 코드는 증거 찾기·`rate_from_total`(자르는 한 줄 계산)·`derived` 쓰기 경로다.
- 계약: 새 파일 `ax-agent/feature-context/contracts/distribution-policy.v0.2.unapproved.json`(v0.1은 그대로). `VERSION`과 매핑 계약은 그대로다. `GET /records/layout/{guild}` 그룹에 `accepts_total`·`rate`·`rate_reason`·`people_rows`가 더해졌다(B가 쓸 필드는 인계 문서 「연결 계약」).
- 시험: `ax-agent/pipeline/test_derived_rate.py` 20, `test_jobserver.py` 한 개 더(전체 `ax-pipeline test` 157, `product.service.test_calc_runtime`에 1 더함). 합성 사례 `lordsnine_total_like`(점수 × 수식 안 숫자, 합계·분배로 설명되는 탭 둘 + 설명 없는 탭 하나 + 명단 탭)을 `ratio_cases`에 더했고 기존 세 사례의 답은 그대로다. `total_scenarios`는 같은 기록을 원본 통문서에 점수를 넣고 수를 손으로 계산한 값으로 바꿔 다시 계산한 정답과 같다.
- 속도: 실제 시트에서 `cmd_set` 한 번이 2~30초라서 `product/service/calc_runtime.py`에 `cmd_set_many`(통문서를 한 번 다시 만들고 한 번 계산, 모두 쓰거나 하나도 안 씀, 끝 상태는 하나씩 쓴 것과 같음)를 더하고 `cmd_set`은 그 한 건짜리 호출로 바꿨다(`test_calc_runtime`에 시험 하나). 새 기록 경로와 되돌리기(`record_calc._restore`)가 쓴다.
- 실제 세 시트(로컬 복사본, 개수와 PASS/FAIL만): 로드나인 `rate_rows` 8 중 근거 붙음 4, 미확정 4(`rate_no_evidence` 3, `rate_literals` 1). 히트2 1(`rate_literals`), 제우스 18(`rate_no_evidence`). 근거 붙은 4개에서 수 재현 4/4, 시트 자신의 합계·점수로 한 기록 179/179·사슬 PASS 4/4·복원 같음 4/4, 새 기록 정답 4/4, cut 25% 승인 뒤 4/4. 자세한 것은 `wiki/findings.md` 마지막 절.

## 2026-11-29 — 보탐 기록이 엔진 레이아웃을 쓴다 (feat/v3-b-engine-split)

- 기록 화면: 서버가 준 그룹 목록(`GET /records/layout/{guild}`)을 매번 읽어 그룹을 고르고, 줄 기반 그룹은 `value:<이름>` 숫자 칸을 보인다(375px 한 열, 넓으면 두 열).
- 기록 본문은 서버 레이아웃이 정한 필드로 만든다(`lib/record/engine-record.js`). 몫은 엔진 답이고, 엔진이 없거나 거절하면 초안을 만들지 않는다. Postgres와 fixture가 같다.
- 내내판가 합을 기록 예산으로 넣는다(이전에는 항상 0이었다).
- 옛 프로세스 호출 모듈(`lib/record/sheet_calc.js`)을 없앴다.
- 확인: 제우스형 scratch 시험에서 초안·원장·개인 은행·CSV가 엔진 답과 같고, 70/30 뒤 새 초안도 엔진 답과 같다. 반려는 원장을 바꾸지 않는다. 다른 길드 불변. JS 244 OK, Python 얼굴 351 OK, v07 원격 SQL 전체 OK(깨끗한 seed).
- 막힌 것: 히트2형은 검토된 레이아웃이 없다(`no_layout`). 레이아웃이 생겨도 줄 이름이 품목이라 명단과 맞지 않는다. 품목 몫의 수령자는 min 결정.

## 2026-11-29 — 엔진 이전 2단계: Postgres가 작업 서버 엔진을 쓴다 (feat/v3-b-engine-split)

- `lib/data/postgres.js`: 보상 기록의 계산이 플래그 없이 작업 서버(`POST /records/calc`, `/records/restore`)를 거친다. 기준은 `GUILDOPS_JOB_URL`과 `GUILDOPS_JOB_TOKEN`이 있는가이고, 분배 방식이 `sheet_formula`일 때만이다. 엔빵·전투력·기타 %는 그대로 SQL이다. 엔진 응답이 없으면 초안을 만들지 않는다.
- 버그 수정: 비율 제안이 SQL에 문자열로 들어가 항상 `ratios_missing`으로 실패하던 것을 `tx.json`으로 고쳤다. 시험 `test_v07_engine_remote`(고치기 전 실패 확인).
- 종단 확인(로컬 Postgres, 작업 서버는 A의 코드 복사본, 합성 예시 워크북 제우스형): 승인 전 초안 = 엔진 답, 비율 70/30 승인·`/policy/apply` 200 뒤 새 초안 = 엔진 답(50/50과 다름), 승인·반영 → 원장·개인 은행·구성원 CSV 일치, 직원 CSV에 길드 잔여 표시, 다른 길드 엔진 답 불변.
- 열린 것: 히트2·로드나인 모양의 기록 테스트(레이아웃이 아직 검토 전 `proposed`, 히트2 두 묶음이 같은 칸 B2·B3로 보인다 — A 확인 필요). 개발용 fixture는 아직 자체 계산. 절대 빠진 줄(부재 구성원)의 몫은 길드 잔여로 간다 — min 확인 필요.

## 2026-11-29 — 엔진 이전 1단계 (브랜치 feat/v3-b-engine-split, min 결정 '엔진으로 옮기기')

- 036: 시트 공식(`sheet_formula`) 분배를 SQL로 만들지 않는다. `create_split_draft`는 `ratio_needs_calc`로 거절한다. 엔빵·전투력·기타 %는 그대로. 원격 미적용.
- 앱: 보상 기록에서 시트 공식 방식이고 계산 엔진 결과가 없으면 초안을 만들지 않고 `engine-needed` 안내(참석은 남는다). 명단 변경 때 시트 공식 초안은 버린다(SQL로 다시 쓸 수 없다).
- 테스트: 원격 SQL 스플릿·트레이스 테스트를 거절 동작에 맞췄다. Python 얼굴 테스트 351 OK. 엔진 쪽 A의 `test_ratio_cases` 5 OK.
- 남은 것: 플래그 제거와 작업 서버 `/records/calc` 연결(A 계약 대기), 제우스·히트2·로드나인 기록 테스트(계약 대기), fixture의 자체 계산과 엔진 불일치.

## 2026-11-28 — 갈래 B 연결 (wire, 브랜치 feat/v3-b-wire)

- 종단 추적(로컬 Postgres 17, 합성, 롤백): 세 길드 × 보탐·공성을 기록→초안→다른 승인자 반영→원장→개인 은행→구성원 분배 CSV까지 확인. 반려 기록은 원장과 구성원 화면에 없다. CSV 두 결함을 033(반려됨 표시, staff 원장에 길드 잔여)으로 고침. 테스트 `test_v07_trace_remote`.
- 승인된 비율이 시트 공식 분배에 안 닿던 결함을 034로 고침: 승인 시 `params`(w_power, w_participation)를 승인된 비율로 쓴다. 이전에는 기반 판의 50/50이 그대로 남았다. 테스트 `V07ApprovedRatioTest`(옛 함수에서 실패 확인). 작업 서버 `POST /policy/apply` 200, 계산 저장소의 가중치 칸 0.7/0.3과 분배 칸 재계산 확인.
- 비율 화면에 적용 범위를 문장으로 씀: 「시트 공식」 방식으로 나누는 기록에만 적용, 엔빵·전투력·기타 %는 쓰지 않는다. `test_face_ratio`.
- 미확인: B1b 엔진의 새 기록 재계산(`record_layout.json`을 만드는 경로가 없다). 원격 SQL 033·034는 적용하지 않았다.
- 길드 모양별 비율(035, A의 `ratio_cases.json`): 제안은 합 100을 가중치에만 적용하고 배수는 pct = 값×100으로 받는다. 승인된 배수가 있으면 SQL 시트 분배는 `ratio_needs_calc`로 거절한다. 테스트 `V07RatioShapesTest` 4개(고치기 전 2개 실패 확인).
- 확인된 차이(열린 문제): SQL 시트 공식의 참여 항은 1명당 1이라 시트 정답과 다르다(zeus 모양 최대 5796). hit2·lordsnine 모양은 SQL 시트 초안이 만들어지지 않는다(`formula_unresolved`). 시트 값 재현은 계산 엔진 경로가 맞다. min 결정 대기.

- 화면 고치기(8d2aab1): 분배 비율 이력의 조정됨·승인자 이름·검토 중/승인됨/이전 판, 구성원 화면에 '조정 가능' 열 없음, 카드 가장자리 여백, 구성원 분배 결과 표(반영된 줄만).
- 경매 아이템 사진(97d8bb3, D70): 총무가 읽은 사진을 경매 아이템에 붙인다. 구성원은 아이템 사진만 본다(029c `auction_photo_ids`). 원격 미적용.
- B1b 화면 연결(9a665e4): `GUILDOPS_FACE_SHEET_CALC=1`일 때만. 보상 기록의 예산과 구성원 표시를 계산 정의에 쓰고, 엔진이 다시 계산한 몫으로 초안을 만든다(방식 `sheet_formula`, 잔여 = 예산 − 몫). 계산이 맞지 않으면(계산 저장소 없음, 명단 밖 이름, 소수 몫) 초안을 만들지 않고 참석은 남긴다. 안내는 `calc-unresolved`. 등분으로 바꾸지 않는다. 끄면 기존 분배 규칙을 쓴다. 포스트그레스 경로는 아직 연결하지 않았다.
- 테스트: JS `lib/data/sheet-calc.test.mjs` 3(계산 금액·잔여, 미정 시 초안 없음, 끄면 기존 분배). Python `test_record_calc` 6(소수 몫은 예산·표시 칸을 되돌리고 미정). `npm test` 217개 통과. `check_pr_docs` ACCEPT, `check_v07_schema` PASS.
- 시트 기본값 출처(8ac7287, R95): 총무·승인자는 작업 서버 `GET /policy/{guild}`에서 기본값을 읽는다. 서버 꺼짐·정책 없음·연결 실패는 DB의 첫 시트 판으로 되돌아가고 패널에 이유를 적는다. 테스트 8.
- 명단 변경과 계산 초안(1106d46, R99): 계산 초안이 있는 이벤트의 명단을 바꾸면 엔진으로 다시 계산한다. 못 하면 명단과 초안을 그대로 두고 막는다(fixture 테스트 3, Postgres 실사 테스트 2).
- Postgres 반려(032, R100): 승인자만, 이유 필수, 만든 사람 불가, 초안만, 계산 초안이면 보상 칸 되돌리기. SQL 테스트 3, 실사 테스트 1. scratch에만 적용.
- 반영 대기 상태 뒤집힘 수정(R101): Postgres에서 초안이 '승인됨'으로 보였다. 스태프의 명단과 계산 결과도 Postgres에서 채운다. 경매 카드 분류 수정(R102). 반려 `jsonOf` 참조 오류 수정.
- 반려 폼 CSS: 한 줄(데스크톱), 375px에서는 칸 아래 오른쪽 정렬.
- 얼굴 Postgres 대 fixture 비교: `goals/streams/face-parity-fixture-postgres-2026-11-28.md`. 같은 글자 줄이 대부분 같다. 남은 차이는 기간 표시(픽스처 고정), 봉인·마감 경매와 시작 잔액 요청(시드에 넣지 않음).
- 반려와 계산 되돌리기(46c0279, R96): 승인자가 이유를 적어 초안을 반려한다. 계산 초안이면 보상 기록 칸을 되돌린다(fixture 테스트: 예산 칸 240→120). Postgres는 반려 SQL이 없어 막는다.
- Postgres 보상 기록 계산 연결(46c0279, R97): 031 `create_calc_draft`(로컬 scratch에만 적용, 원격 없음), SQL 테스트 5.
- 캡처 추가(이번 커밋): `B-f1`(버전 2 · 조정됨 70/30, 전체 화면), `B-f2`·`B-f3`(경매 사진, 총무·구성원), `B-f4`(반영 대기 반려 폼), `B-e3` 다시 찍음(실제 tonight POST가 돌려준 notice=calc-unresolved).
- Postgres 화면 비교(scratch): 접수는 구조 같음. 비율·입찰·반영 대기는 시드가 달라 빈 상태로 나온다(정책 버전·경매·초안 없음). 같은 결과가 아니다.
- 버그 수정: Postgres 입찰 화면 500(`list_raid_evidence`에 빈 사용자 번호), 이제 null 처리.
- 합성 캡처 세 장(f5ddf55): `B-e1`(출처 문장), `B-e2`(구성원 내 분배 결과), `B-e3`(계산 불가 안내 문구, 쿼리 notice로 열었다).
- 로컬 Postgres(scratch 54333, `guildops_v07`): ratio·binding·images 원격 테스트 17개 통과. 얼굴을 Postgres로 띄운 화면 비교는 하지 않았다.
- 아직 안 한 것: 작업 서버 `GET /policy/{guild}`(시트 기본값) 연결, 실제 작업 서버에 대한 `POST /policy/apply` 종단 시험(로컬 서버는 연결만 확인: 상태·토큰·404 no_policy), 로컬 Postgres 패리티 실행, 연결 화면 스크린샷.

## 2026-11-29 — 새 기록 배치와 엔진 분배 (갈래 A, 브랜치 feat/v3-a-record-layout)

- min 결정: 시트 공식 분배는 SQL이 아니라 계산 엔진으로 한다. ax-agent 실행이 길드마다 `record_layout.json`(그룹: `budget_marks`·`rate_rows`, 콘텐츠, 쓸 칸, 몫 칸, 합계 칸)을 만든다. 합성 `example-run`과 세 합성 모양, 실제 세 시트(로컬)에서 생긴다. 못 푸는 그룹은 이유와 함께 빠진다.
- 작업 서버 `POST /records/calc`(새 기록 → 계산 저장소 → 엔진 재계산 → 사람별 몫, 합계·잔여·그룹)와 `POST /records/restore`(반려된 기록 되돌리기). `/policy/apply`·`/policy/lift` 뒤에는 바뀐 비율로 계산된다. 길드별 잠금, 이름 없는 줄·예산 초과·명단 밖 이름·그룹 못 고름은 아무 칸도 쓰지 않는다.
- 새 파일 `product/service/record_layout.py`는 `record_calc.apply_record`와 별도 경로다(`record_calc.py`는 그대로). 계약은 인계 문서 「연결 계약」.
- 시험: `test_record_layout.py` 20(제우스형·히트2형·로드나인형 새 기록 = 원본에서 같은 칸만 바꿔 다시 계산한 값, 승인 뒤 비율, 승인 안 된 lift, 레이아웃 없음·다른 길드·다른 그룹·빈 이름·예산 초과·동시 두 기록), `test_jobserver.py` 18(엔드포인트 3개 추가). 기존 단언은 바꾸지 않았다.

## 2026-11-28 — 갈래 A 녹화와 시트 기준 비교 (브랜치 feat/v3-a-recording)

- 합성 화면·작업 서버 녹화 여섯 개(접수 에이전트, 분배 비율·lift, 보상 초안 승인·반려, 경매, 모델 실패 뒤 다시 분류)를 로컬 `var/review/recordings/`에 만들었다(저장소 밖, README 포함). 합성 데이터만.
- 시트 기준 비교(합성 + 실제 세 시트 로컬 복사본): 분배 결과 칸 전부 시트·저장·엔진이 같고(12·190·393·1438), 가중치·lift 비율을 바꾼 뒤도 독립 계산과 같다. `wiki/findings.md`(개수만).
- 고친 것 하나: API 키가 없으면(`ANTHROPIC_API_KEY` 없음) 파이프라인이 크래시(`worker_exception`)하던 것을 모델 실패(`no_credentials`)로 두어 사람 검토로 보낸다. 작업 서버의 모델 캐시·검토 저장소 위치를 환경(`GUILDOPS_PIPELINE_MODEL_CACHE`, `GUILDOPS_PIPELINE_REVIEW_STORE`)으로 정한다. `example-run`의 분배 계산 시트에 수식 안 숫자 열을 더해 lift를 보일 수 있게 했다.
- 테스트: ax-pipeline 89 + 16. 기존 단언은 바꾸지 않았다.
- 길드 × 콘텐츠 비율 비교(`wiki/findings.md`): 콘텐츠(탭 묶음)마다 모두 시트와 같고, 길드끼리 섞이지 않고(세 길드 복사본 해시), 한 길드 안에서 바꾼 칸이 있는 탭만 바뀐다. 플랫폼 SQL 비율(034)이 닿는 범위는 전투력·참여 두 가중치뿐이다.
- 합성 비율 사례 `ax-agent/pipeline/ratio_cases.py`·`examples/ax-agent/ratio_cases/ratio_cases.json`: 제우스형·히트2형·로드나인형 세 모양에서 비율을 바꿨을 때 결과 칸의 정답(엔진, 독립 재계산과 같음을 만들 때 확인). 시험 `test_ratio_cases.py` 5개.
- 보류: `record_layout.json` 만들기(min, 나중에). 세션 노트에 알게 된 것을 적었다.

## 2026-11-28 — 분배 비율 (B ratio, 브랜치 feat/v3-b-ratio)

- 길드관리 `분배 비율` 탭: A의 `distribution-policy` 계약(v0.1 제안)의 비율 칸을 보인다. 총무는 조정 초안(합 100, 조정 가능 칸만), 다른 승인자는 승인(작업 서버 반영 뒤에만 기록), 구성원은 승인된 판과 근거만.
- 029b: `distribution_policy_versions`(판·승인·이력, 작성자와 승인자 분리), `propose_distribution_version`, `approve_distribution_version`, `distribution_policy_read`(구성원에게 출처 칸·초안·이력 없음).
- 금액 미리 보기: 칸마다 금액 × 퍼센트 ÷ 100, 나머지는 길드 잔여.
- 시트 기본값: 첫 시트 판의 비율을 총무에게 보이고 조정 초안의 첫 값으로 쓴다. 합계 오류(99%)는 모달로 거절된다.
- 스크린샷: `goals/streams/screens/B-*.png`(합성 픽스처만): (a) 접수, (b) 작업 패널, (c) 시트 기본값·조정 중·합계 오류 모달·승인 대기·승인자 화면, (d) 구성원 승인 판. 데스크톱과 375px.
- 테스트: test_v07_ratio_remote 3, lib/ratio/shares.test.mjs 4, lib/data/ratio.test.mjs 6, test_face_ratio 6. JS 211 전체.
- 바꾼 기존 단언: 없음. 승인 전 서버 미설정 상태는 503 문장으로 막는다.
- 문서: REQUIREMENTS R87–R90, FUNCTIONAL_SPEC, ARCHITECTURE, NEXT, STATUS, wiki.

## 2026-11-28 — 갈래 B 2차: B6·B1b 핵심·포스트그레스 B3/B5

- B6-1 임시 사진(029, D70): 읽은 사진 24시간, 확인 썸네일(총무), `/images/[id]`(같은 404), 정리(저장 때·`/api/purge-images`, CRON_SECRET). 크론 설정은 만들지 않았다.
- B6-2 아이템 내판가·종류·수량을 `loot_records`에 저장하고 경매 시작가·종류로 넘긴다.
- B6-3 메모 날짜(커밋일, Asia/Seoul)와 출처(`시트 · 탭`). face_read는 024 정의 복사 후 메모 가지만 바꿨다.
- B1b 핵심(`record_calc.py`): 합성 시트에서 기록 → 엔진 재계산 → 초안 금액. 미정이면 되돌린다. 얼굴 연결과 실제 길드 배치는 아직.
- B3/B5 포스트그레스(028): `binding_screen_read`, `export_rows`, 적재기(localhost만), 파이썬·SQL 블록 대조 테스트. 로컬 실제 적재 개수는 LIVE와 같다.
- 접수 작업: 운영 안내(A의 operator_guide.json)와 작업 번호 없음 상태를 화면에 안전하게 보인다.
- 바꾼 기존 단언: 없음. 얼굴은 확정 결과가 있는 길드를 LIVE 틀 없이도 연다(`hasBound`).
- 테스트: test_v07_images_remote 6, test_v07_binding_remote 5, test_binding_parity 5, test_face_images 6, test_record_calc 5, test_jobs_view 6, images.test.mjs 6, auto-open +1, JS 201.
- 문서: REQUIREMENTS R81–R86, FUNCTIONAL_SPEC, ARCHITECTURE, NEXT, STATUS, wiki.

## 2026-11-28 — 갈래 B 계약·B3·B4·B5(LIVE)

- 계약: `026_calc_rules.sql`(calc_rules, 총무·승인자), `027_ingest_jobs.sql`(A의 `ingest_tables.sql` 열·상태, 이슈 종류 20종은 `pipeline/issues.py` CATALOG와 같다). 원격 미적용. `test_ingest_contract`.
- B3 LIVE: `product/service/binding_view.py`가 확정 분류와 계산 표를 화면 자리(`screen-map.json`)마다 표로 낸다. 구성원은 결과만. 세 길드 모두 화면에 나온다(길드 id는 패킷 폴더와 다름: g-lords→g-lordsnine, g-hit→g-hit2).
- B4: `jobs_view.py`와 접수 패널(총무·승인자), 다시 분류 경로(작업 서버 응답은 문장, 상태 코드 그대로). 실제 실행 산출물에 작업 번호가 없어 버튼은 아직 실제 데이터에 안 보인다.
- B5: CSV 네 종류, 구성원은 자기 줄, 수식 주입 방지. 포스트그레스는 501.
- 지난번 미완: 아이템 전달·시작 잔액 거절을 모달로, 스샷 확인의 모름(미확정) 선택(정확 일치 줄도 가능).
- 바꾼 기존 단언: `test_ui_screenshot_unresolved_blocks_confirm_if_required`가 '누구인지 몰라요'를 보던 것을 '모름(미확정)'으로.
- 테스트: test_binding_view 11, test_ingest_contract 4, test_jobs_view 5, test_face_jobs 5, test_face_export 6, csv.test.mjs 6. JS 194.
- 문서: FUNCTIONAL_SPEC, REQUIREMENTS R77–R80, ARCHITECTURE, NEXT, STATUS, wiki.

## 2026-11-28 — 갈래 B 거절 모달·정정 사유·스샷 명단 연결

min 결정 반영(시험 결과 1–4). 같은 브랜치 `feat/v3-b-platform`, PR #26.

- 입찰·정정·출금 거절(403·400)은 같은 화면에 사유 모달로 보인다(`RefusalGuard`, `data-refusal-form`). 상태 코드와 원장은 그대로다. 입찰 규칙 거절은 최소>최대·시작가 미만·마감·자격 밖 사유를 낸다. 거절 화면에는 같은 출처 돌아가기 링크가 있다.
- 낙찰 정정: 숨은 고정 값 `synthetic-cancel`을 없애고 선택 사유 입력칸을 뒀다. 비우면 사유 없이 기록한다. 정정 거절도 같은 모달로 보인다.
- 스크린샷 확인 화면: 읽은 이름이 명단 이름과 정확히 같고 한 명일 때만 연결한다. 없거나 둘이면 미정이고 총무가 명단 id로 고른다. 추정·비슷한 이름 맞추기는 없다.
- 테스트: `lib/refusal.test.mjs`, `lib/screenshot/confirm.test.mjs`(명단 규칙 다섯 경우), `product.service.test_face_refusal`.
- 문서: FUNCTIONAL_SPEC, REQUIREMENTS R75·R76, ARCHITECTURE Next 면, NEXT, STATUS.

## 2026-11-28 — 갈래 B QA 후속

- POST 뒤 리다이렉트(`redirectFace`, 초대 세션 `invite-flow`)가 `Location`을 같은 출처 경로로 준다. 로컬 `next start`에서 `localhost`로 튀어 쿠키와 탭이 끊기던 문제를 고쳤다.
- 테스트: `product/face/lib/redirect.test.mjs`, `product.service.test_face_redirect`.
- 결정 대기(코드 미변경): 입찰·출금 거절의 빈 페이지, 낙찰 정정 이유의 숨은 고정 값, 스샷 획득 행의 명단 이름 연결. `NEXT.md` 갈래 B 절.

## 0.1.0 — 2026-11-20 — 파운데이션

기준선: GuildOps AX v0.4 설계서와 목적 원고. 설계서 기준일 2026-11-20. 의사결정 표기는 min. 이 버전은 min의 스키마 승인이 아니다.

가져온 것:

- 설계서와 목적 원고의 Markdown, docx. Markdown을 수정 원본으로 두고 docx 표지 차이를 기록.
- 목적과 현재 상태를 분리.
- 작업 지침, 위키, 모델 컨텍스트 초안, `source-to-schema` 스킬 초안.
- 매핑 제안 계약 `0.1.0-unapproved`와 표준 라이브러리 검사.
- 아이돌 저장소와 공개 제품 기능 비교.
- v0.4가 명세하지 않은 서비스 항목을 포함한 격차 목록.

만들지 않은 것: 수집기, 데이터베이스, 정산, 로그인, 화면, 배포, 측정값.

이전 버전 없음.

## 0.1.0 기록 — 2026-11-20 — 다음 작업과 비공개 저장소

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `NEXT.md`를 추가하고 `AGENTS.md`의 읽을 순서 2번에 두었다.
- 소스 원격을 비공개 `https://github.com/aheyabaraya/guildops` 로 둔다.
- GitHub MCP와 Vercel MCP는 이 세션에서 응답했다. Supabase MCP는 사용자 설정에 읽기 전용 주소로 추가했고, OAuth 전에는 연결 완료가 아니다.
- 기존 Supabase 프로젝트 `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다. Vercel 프로젝트와 Supabase 프로젝트는 만들지 않았다.
- 토큰과 연결 문자열은 저장소에 넣지 않았다.

## 0.2.0 — 2026-11-20 — 로컬 초안 슬라이스

기계 버전만 `0.2.0`으로 올렸다. 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

- 합성 시트에 대한 제우스, 로드나인, 히트2 어댑터를 추가했다. 60/40 문구와 0.5/0.5 칸은 검토 이슈로 남고, 어느 쪽도 새 정산 정책으로 고르지 않는다.
- 매핑 제안은 기존 계약 검사를 통과해야 승인된다. 승인은 가져온 사람과 다른 사람이 한다. 제안은 금액을 원장에 넣지 않는다.
- 새 이벤트의 정산은 정수 최소 단위의 균등 분배다. 합계와 잔여금이 예산을 맞춘다. 같은 원장 반영은 한 번만 기록되고, 정정은 새 조정 항목이다.
- 길드원은 자기 길드의 반영된 정산과 검토 이슈를 본다. 길드 밖 세션과 다른 길드 세션은 그 내용을 보지 못한다.
- 로컬 화면은 `bin/guildops serve`다. 공개 URL, Discord 로그인, OCR, 공식 게임 API, 측정값은 없다.

## 0.2.1 — 2026-11-21 — 운영 판단과 검토 스키마

매핑 계약은 `0.1.0-unapproved`이다.

- 제우스 문구와 입력 칸이 다르면 입력 칸을 채택하고 문구는 이슈로 남긴다.
- 잔여 최소 단위는 길드 잔여로 둔다. 승인은 초안 작성자와 다른 사람이 한다. 구성원은 수정하지 않는다.
- 판단 기준과 조사 기록을 `AGENTS.md`, `wiki/findings.md`에 두었다.
- 모델 입력은 `model-context/features/`의 기능 팩 하나이고, 호출은 `bin/grok-feature`로 Grok CLI medium이다.
- 검토용 표 설명은 `schema/draft/REVIEW.md`와 `prisma/schema.prisma`이다. 실행 테스트는 SQLite 초안이다.
- 실제 워크북 3개의 시트 수와 해시는 로컬 `var/`에만 집계한다. 파일은 저장소에 넣지 않는다.

## 0.2.2 — 2026-11-21 — 전용 Supabase 프로젝트 확인

매핑 계약은 `0.1.0-unapproved`이다. 스키마는 잠그지 않았다.

- 사람이 만든 조직 `guildops`의 프로젝트 `ax-guildops`를 CLI로 확인했다. 리전 ap-southeast-1, 상태 ACTIVE_HEALTHY, 생성 2026-11-21T06:09:09Z.
- 공개 스키마의 표는 0개이고 SQL 스니펫은 0개다. 검토 초안 SQL은 적용하지 않았다.
- Grok MCP 주소는 로컬 설정에서 이 프로젝트의 읽기 전용으로 고정했다. `mcp_credentials.json`의 Supabase OAuth 항목은 아직 없다.
- `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다. 프로젝트 식별자와 토큰은 저장소에 넣지 않았다.

## 0.2.3 — 2026-11-21 — 다음 세션의 운영 방향

매핑 계약은 `0.1.0-unapproved`이다. 스키마는 잠그지 않았고 SQL은 적용하지 않았다.

- 시트는 유입의 첫 입력이다. 이후 참여, 보스 시간, 아이템, 분배는 게임, 길드, 구성원 구조의 데이터베이스에서 관리한다.
- 예시 데이터는 가상 사용자와 캐릭터다. 챗봇은 공통 구조로 정리하는 방법을 안내하고 금액을 승인하지 않는다.
- 보스 아이템 등급, 공성 분배금, 세금, 히트2 수식, 기초잔액은 다음 세션이 로컬 시트의 기존 기준을 읽어 제안한다.
- 작성자와 승인자는 확인 전까지 다른 사람이다. Google Sheets 연결과 원격 스키마 적용은 하지 않았다.

## 0.2.4 — 2026-11-21 — 방향에 맞춘 초안 스키마와 한 달 시나리오

매핑 계약은 `0.1.0-unapproved`이다. `ax-guildops`에는 적용하지 않았다.

- 초안 표에 별칭, 캐릭터 연결, 근거, 아이템 등급, 전리품, 세금과 공성 분배 지급, 기초잔액을 넣었다. 등급과 세율과 기초잔액 숫자는 비워 두거나 검토 상태다.
- `scenario_month.sql`은 2026-11-02부터 2026-11-27까지의 가상 한 달이다. 시트 유입은 길드마다 한 번이고, 이후 일정은 데이터베이스 입력이다.
- 시트 이름에는 공성과 세금이 없다. 시나리오의 시각은 원작 공개 일정을 따랐고, 공개 페이지의 세율과 금액은 가져오지 않았다.
- 에이전트와 서비스 구현은 다음 세션이다.

## 0.2.5 — 2026-11-21 — 두 세션 목표

매핑 계약은 `0.1.0-unapproved`이다.

- 에이전트 그래프 세션의 목표를 `goals/ax-agent-graph.md`에 적었다. 노드는 분석 3, 설계 3, 제작 3이다.
- 로컬 서비스 세션의 목표를 `goals/guildops-service.md`에 적었다. 범위는 로컬 화면과 한 달 시나리오 흐름이다.
- PR #1과 #2는 이미 `main`에 있다. 두 세션의 PR 접두사는 `ax-agent/`와 `service/`다.
- 그래프와 화면은 이 변경에서 만들지 않았다.

## 0.2.5 기록 — 2026-11-21 — 로컬 운영 화면

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다. `ax-guildops`에는 SQL을 적용하지 않았다.

- 로컬 화면이 `scenario_month.sql`을 읽는다. 첫 화면에서 게임 셋을 고르고, 길드에는 운영자, 승인자, 구성원이 있다.
- 들어온 시트 한 건과 그 이후 일정을 구분한다. 1주 제우스 침공은 분배 100과 잔여 1이다. 2주 로드나인은 미체크와 미정산이다. 3주 히트2 수식은 미적용이다. 4주 세금과 공성 풀은 비어 있다.
- 운영자는 보스 시간, 참여, 아이템 등급 상태를 넣고 균등 분배 초안을 만든다. 다른 승인자가 승인하고, 반영 뒤에 구성원은 그 길드의 원장과 잔여와 근거를 본다.
- 작성자가 자기 초안을 승인하면 실패한다. 세금과 공성 풀을 캐릭터 지급으로 적으면 실패하고, 그 줄은 금액 없이 unresolved로 남는다.
- 로컬 워크북 세 개에서 등급, 세율, 수식, 기초잔액 칸은 없었다. 메모는 unresolved다. 닉네임과 원장 셀은 적지 않았다.
- 화면 흐름 참고는 That's My BIS다. 문구와 레이아웃은 복제하지 않았다. `ax-agent/`는 바꾸지 않았다.
- 같은 PR 규칙에 따라 `docs/FUNCTIONAL_SPEC.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`가 이 화면을 적는다. 기계 버전은 올리지 않았다.

## 0.2.5 기록 — 2026-11-22 — 기능 문서

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- 2026-11-22 min 규칙. 개발·엔지니어링 변경이 있으면 기능명세/요구사항/아키텍처 문서도 항상 같은 PR에서 함께 갱신한다. 문장은 `AGENTS.md`에 있다.
- 기본 가지에 그 세 문서가 없어 `docs/FUNCTIONAL_SPEC.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`를 현재 코드 기준으로 두었다.
- v0.4 설계서는 덮어쓰지 않았다. 설계서 10절의 `PRD.md`와 루트 `ARCHITECTURE.md`는 계속 없다.

## 0.2.5 기록 — 2026-11-22 — 대시보드 조회

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `dashboard_view`가 한 달 시나리오에서 내 정산, 이번 달, 검토를 조회한다. 멤버십이 없으면 금액 없이 거부한다.
- 시나리오에 `u-zeus-mem`과 `c-zeus-a`의 `kept` 연결을 추가했다. 기존 빈 사용자 `unresolved` 연결은 유지한다.
- 금액은 반영된 `settlement_lines`와 `ledger_entries`에서 읽고 다시 나누지 않는다. 세금, 공성, 수식, 기초잔액 검토 행에는 금액을 넣지 않는다.
- HTML, 엑셀 적재, 배포는 이 세션이 만들지 않았다. `service/web.py`와 `ax-agent/`는 바꾸지 않았다.

## 0.2.5 기록 — 2026-11-22 — 대시보드 길드 홈

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `GET /`는 zeus, lordsnine, hit2와 각 길드 구성원 링크만 둔다. 세 길드 금액을 나열하지 않는다.
- `GET /g/{guild_id}?actor=`는 `dashboard_view`의 머리말, 내 정산, 이번 달, 검토 표를 그린다. 조회를 화면 안에 다시 나누지 않는다.
- 구성원 응답에 `form`이 없다. 다른 길드 세션은 금액 표 없이 거부한다.
- 일정 입력, 엑셀 적재, 배포는 이 세션이 만들지 않았다. `ax-agent/`는 바꾸지 않았다.

## 0.2.5 기록 — 2026-11-22 — 대시보드 일정과 승인

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `GET /g/{guild_id}/e/{event_id}?actor=`가 그 길드의 그 일정만 그린다. `#event`에 요약, 참여, 아이템, 원장 표가 있다. 반영 전이면 원장 표에 “아직 반영되지 않았습니다.”
- 운영자는 길드 홈 `#month` 아래에서 일정을 추가하고, 일정 화면에서 참여·등급 상태·균등 분배 초안을 넣는다. 초안 성공 문장은 “초안을 만들었습니다.”와 잔여 정수다.
- 승인자는 작성자가 아닐 때만 승인 버튼을 본다. 작성자의 승인 시도는 “초안을 만든 사람은 승인할 수 없습니다.”이고 상태는 초안이다.
- 운영자가 승인된 일정을 반영하면 원장에 몫과 길드 잔여가 생긴다. 같은 반영을 다시 해도 행이 늘지 않는다.
- 구성원 HTML에 `form`과 초안 금액이 없다. 세금·공성 지급 버튼과 정정 버튼은 없다. `ax-agent/`는 바꾸지 않았다.

## 0.2.5 기록 — 2026-11-22 — 대시보드 세 모양

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- 합성 픽스처로 제우스 가중치 문구와 입력 칸 불일치, 로드나인 열 방향 참여와 합계 차이, 히트2 수식과 직접 입력의 공존이 같은 검토 표에 나타난다.
- 제우스 `policy_parameter_mismatch`는 검토 행이고 새 분배 금액이 없다. 로드나인 합 차이는 검토 행만 남기고 개인 지급으로 나누지 않는다. 히트2 `formula_text`는 보여도 계산하지 않으며 `written_amount_text`는 화면에 쓰지 않는다.
- 출처 열은 합성 시트 이름과 칸만 둔다. 설계서 부록 112,000과 1,674.4는 넣지 않았다. `ax-agent/`와 xlsx는 바꾸지 않았다.

## 0.2.5 기록 — 2026-11-22 — 대시보드 운영 기록

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- 길드 홈이 분배금, 은행잔고, 보탐 기록과 캐릭터·아이템·분배금·보탐 수를 같은 페이지에서 보여 준다. 공통 기록과 자신의 내역을 나눈다.
- 세 길드 시나리오의 네 수가 서로 다르다. 화면 숫자는 로드한 데이터베이스 조회와 같다. 계산 시트 종류는 운영 원본으로 올리지 않는다.
- 기초잔액·세금·공성은 금액 없이 남긴다. `VERSION`은 올리지 않았다. `ax-agent/`와 xlsx는 바꾸지 않았다.

## 0.2.5 기록 — 2026-11-22 — 로그인과 역할 화면

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `/`는 Discord로 들어가는 로그인 화면이다. `/login/discord`에서 길드 역할을 고르면 구성원 장부, 총무 업무, 승인자 대기 화면으로 나뉜다.
- 실제 Discord OAuth 시크릿은 저장소에 넣지 않았다. 로그인은 소속 증거가 아니다.
- 구성원 화면에는 입력 폼이 없다. `ax-agent/`는 바꾸지 않았다.

## 0.2.5 기록 — 2026-11-22 — 역할 화면과 쓰기 권한

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `/`는 게임·역할 입장이다. Discord 로그인은 아직 붙이지 않는다.
- 공통 기록에 캐릭터 명단과 아이템 목록을 둔다. 구성원·총무·승인자는 서로 다른 화면을 본다.
- 구성원·다른 길드·승인자의 일정 추가와 분배 초안 POST는 403이다. 금액 표를 돌려주지 않는다.

## 0.2.5 기록 — 2026-11-22 — 우선 시트 로컬 적재

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `./bin/guildops serve`가 로컬 워크북의 우선 source 시트를 메모리 DB에 들인다. 분배금·은행·보탐 행이 대시보드 표에 붙고 근거 열에 시트와 칸이 있다.
- `정산내역`, `보탐 포인트` 같은 계산 시트는 건너뛴다. xlsx와 닉네임은 저장소에 넣지 않는다.
- 같은 PR 규칙에 따라 기능 문서가 역할 화면, 자기 승인 거부, 우선 시트 적재, 검토 행의 금액 없음을 현재 동작으로 적는다. 기계 버전은 올리지 않았다.

## 0.2.6 — 2026-11-21 — AX 노드 그래프

매핑 계약은 `0.1.0-unapproved`이다. 서비스 화면과 원격 스키마는 바꾸지 않았다.

- `ax-agent/graph.yaml`에 분석 3, 설계 3, 제작 3 노드를 두었다. 적용 이름은 `guildops-service`다.
- 노드 출력 스키마 아홉 개와 `ax-agent/check_node_output.py`를 두었다. 판단 누락, 근거 누락, 승인된 금액 상태는 거부한다.
- `human_packet`이 `implement`보다 앞이다. 금액 규칙은 `AGENTS.md`가 이긴다.

## 0.2.7 — 2026-11-22 — 노드 모델 컨텍스트 계획

매핑 계약은 `0.1.0-unapproved`이다. 컨텍스트 본문과 검사기 동작은 이 기록에서 바꾸지 않았다.

- 노드 출력은 칸이 있으면 통과하고, 통과 예시는 한 문장이다. 작성 방법은 `goals/ax-agent-model-context.md`에 적었다.
- 다음 구현은 공통 절차, 노드 산문 아홉 개, 적용 팩으로 모델 컨텍스트를 나누고, 근거에 연결되지 않은 출력을 거절한다.
- MCP 서버와 모델 호출 러너는 그 구현에 넣지 않는다. 서비스 화면과 원격 스키마는 바꾸지 않았다.

## 0.2.8 — 2026-11-22 — 노드 모델 컨텍스트

매핑 계약은 `0.1.0-unapproved`이다. 서비스 화면, 어댑터, 초안 SQL, Prisma는 바꾸지 않았다. `ax-guildops`에 SQL을 적용하지 않았다.

- 재사용 절차의 모델 컨텍스트를 `ax-agent/model-context/`에서 공통 절차, 노드 산문 아홉 개, 적용 팩으로 나눴다. 제품 팩 `model-context/features/`와 포트폴리오 문서와는 다른 파일이다.
- 노드 출력의 목적, 근거, 판단은 근거 id로 연결된다. 한 문장 출력은 거절된다. 검사기는 모델을 호출하지 않는다.
- `python3 ax-agent/context_for_node.py`는 그 노드가 읽을 경로만 낸다. 스킬 문자열은 `ax-workflow-v0.2.0`이다. 루트 `skill_version`은 `source-to-schema-v0.1.0-unapproved` 그대로다.
- 같은 합침에서 기능 문서가 대시보드와 `ax-agent/` 노드 그래프, 모델 컨텍스트를 현재 동작으로 적는다. 기계 버전은 `0.2.8`이고 매핑 계약은 바꾸지 않았다.

## 0.2.8 기록 — 2026-11-22 — 로컬 A단계 화면

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. `ax-guildops`에 SQL을 적용하지 않았다.

- 총무 화면의 오늘 보탐은 참여자 체크, 보스, 내판가를 한 번에 넣고 엔빵 초안 결과를 그 화면에 남긴다. `POST /g/{guild}/tonight`. 구성원의 그 POST는 거부한다.
- 구성원 화면은 이번 배분, 누적 은행, 근거 세 칸을 먼저 보여 준다. 금액은 반영된 줄만이다.
- 합성 명단을 36/28/24로 키우고, 참석 17명의 게시된 군중 일정을 넣는다. 잔여는 캐릭터가 비어 있다. 로컬 워크북 닉네임은 저장소에 넣지 않는다.

## 0.2.8 기록 — 2026-11-22 — 제품 면 라우트

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 홈은 주간 달력과 Recap 숫자다. 은행은 `/bank`. 보탐은 `/raid` 파티 보드와 Confirmed/Can't다.
- 배분 결과는 Recap과 상위 카드다. 도움은 Grok 채팅 면이며 승인을 거절한다.
- 출석 JSON은 로컬 버튼과 Discord 봇이 같다. Discord OAuth와 봇 토큰은 없다.

## 0.2.8 기록 — 2026-11-22 — 총무·구성원 시트와 은행

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 홈은 위 요약과 한 시트다. 총무는 보탐/공성·참석·내판가를 넣고 엔빵 초안이 같은 시트에 남는다. 구성원 시트에는 초안 열이 없다.
- 은행은 자기 이력만 본다. 시트 전체 명단은 은행에 다시 그리지 않는다.
- `ax-agent/graph.yaml`은 시트 ETL이 아니다. 시트 유입은 어댑터와 계약 검사와 사람 승인을 유지한다.

## 0.2.8 기록 — 2026-11-22 — 설계 정합 검토 보드

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- PURPOSE, 기원 대화, v0.4, 와이어프레임, 지금 합성 HTML을 `docs/review/alignment-2026-11-22.html`에 모아 사람이 대조하게 했다.
- 스냅샷은 합성 시나리오다. 실제 닉네임은 넣지 않았다.

## 0.2.8 기록 — 2026-11-22 — 서비스 우선, 대시보드+챗봇

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 보이는 완료는 길드 서비스다. 제품 면은 대시보드와 챗봇이다. D26 한 시트 UI는 철회했다.
- 구축 순서는 서비스 먼저, 제작 그래프는 세션 기록으로 나중에 잇는다. 지금 `ax-agent/`는 손대지 않는다.
- 가진 시트는 수집·매핑 도구가 공통 기록으로 재조합하고 대시보드가 읽는다. 매핑은 원장 금액을 만들지 못한다.
- 목표 원문 `goals/guildops-service-face.md`, 이후 그래프 `goals/ax-agent-after-service.md`.

## 0.2.8 기록 — 2026-11-22 — 지금 할 일 순서

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 다음 손은 비게임 레퍼런스 분석, 대시보드 규격, 시트 수식·관리 방향 감사, 대시보드, Grok 4.6 medium 챗봇, 실시트 제어다. `goals/work-now.md`.
- 게임 길드 UI 레퍼런스는 이번 면의 잠금이 아니다.

## 0.2.8 기록 — 2026-11-22 — 7일 대시보드와 시트 병합

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 대시보드는 약 7일, 전투력·참여·포인트·은행을 보인다. 원본 탭 대신 핵심 병합 시트만 둔다.
- 시트는 처음 연결과 기록할 때만 붙는다. 로컬은 실 워크북으로 화면을 시험한다.
- 단계 플랜은 `goals/plans/01`부터 `09`다.

## 0.2.8 기록 — 2026-11-22 — 설계 추가본 v0.5와 그래프 작업 단위

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- v0.4를 덮어쓰지 않고 `GuildOps_AX_Service_Face_and_Graph_v0.5.md`에 7일 면, 게임 필수, 시트 병합, 연결 시점, 그래프 작업 단위를 적었다.
- `ax-agent/graph.yaml`에 `work_units`를 달았다. 노드 아홉 개와 순서는 그대로다.
- 적용 팩에 필수 칸과 다섯 병합 시트를 넣었다. `docs/DASHBOARD_SPEC.md`, `docs/SHEET_MERGE.md`.

## 0.2.8 기록 — 2026-11-23 — 01·02 문서 잠금, 다음 코드 03

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. `adapters/`와 `service/` 런타임은 바꾸지 않았다.

- 잠금 문장 넷: 7일 대시보드 + 챗봇. 게임 필수 명단·전투력·참여·포인트·내판·몫·은행·검토. 병합 시트 다섯 장. 시트는 처음 연결과 기록할 때만.
- `docs/DASHBOARD_SPEC.md`와 `docs/SHEET_MERGE.md`에 제우스·로드나인·히트2 원본 탭 → 다섯 목적지 맵을 적었다. 전투력과 포인트는 병합 대상이다.
- `goals/plans/01`·`02`는 이 PR에서 문서로 잠갔다. 다음 코드는 `goals/plans/03-adapters-essentials.md`.
- 기존 그래프 검사가 출시 `graph.yaml`을 읽고 `work_units`에 `sheet_merge`와 `game_essentials`가 있는지 본다. 노드 검사는 23개 그대로다.

## 0.2.8 기록 — 2026-11-23 — 03 어댑터 게임 필수

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. `ax-guildops`에 SQL을 적용하지 않았다.

- 제우스·로드나인·히트2 어댑터가 전투력·포인트·은행 후보를 뽑고 병합 키 `roster`/`week`/`contribution`/`bank`/`review`를 단다.
- 전투력 매핑 대상은 `characters`다. `amount_effect`는 `none`이다. 원장처럼 적은 제안은 `check_mapping_proposal.py`가 거부한다.
- 히트2 길드원 정보에 스펙 열이 없으면 상태는 `unconnected`이고 값은 0이 아니다.
- 초안 표 `character_specs`에 스펙을 남긴다. 매핑 승인이 원장 행을 만들지 않는다.
- 진입점 검사 `python3 -m unittest adapters.test_essentials`.

## 0.2.8 기록 — 2026-11-23 — 04 로컬 7일 대시보드

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- `/g/{guild}`가 Recap 큰 숫자, 전투력, 이번 주 보탐, 명단/이번 주/기여/은행 탭, 검토, 챗봇 자리를 그린다.
- 구성원 HTML에 `tonight` 폼이 없다. 칸이 없으면 “아직 연결 전”이다. 원본 탭을 메뉴에 나열하지 않는다.
- 총무만 `POST /g/{guild}/tonight`으로 엔빵 초안을 만든다. `/bank` `/raid`는 대시보드로 보낸다.
- `serve` 시작 때 `service/ingest.py`가 로컬 워크북을 한 번 읽고 스펙을 올린다. 원장 행을 만들지 않는다.
- 검사 `python3 -m unittest service.test_local_service.DashboardFaceTest`.

## 0.2.8 기록 — 2026-11-23 — 05 대시보드 챗봇

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 팩 `model-context/features/dashboard-ask.md`. 칸 이름과 거절 규칙을 적는다.
- `service/chat.py`가 Grok CLI `grok-4.6` medium을 한 번 부른다. 실패하면 칸 안내로 내려간다.
- `POST /g/{guild}/chat`. 승인 문장은 거절. 은행 질문은 반영 합. 합성 픽스처만.
- 검사 `python3 -m unittest service.test_chat`.

## 0.2.8 기록 — 2026-11-23 — 06 연결과 기록

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 초안 표 `source_workbooks`에 길드별 로컬 xlsx 경로와 마지막 동기화를 둔다. 경로 값은 저장소에 넣지 않는다.
- `POST /g/{guild}/connect`는 총무만 한다. 구성원은 403이다. token·credential·`.env` 파일 이름은 거절한다.
- 조회 GET은 DB만 읽고 워크북을 다시 열지 않는다. 오늘 보탐·반영 POST만 파일을 연다. 금액·신원 칸은 쓰지 않는다.
- 연결 전에는 시트 연결이 본문이고, 연결 뒤에는 오늘 보탐 추가가 본문이다.
- 검사 `python3 -m unittest service.test_connect`.

## 0.2.8 기록 — 2026-11-23 — 07 `ax-guildops` 검토 패킷

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. SQL은 적용하지 않았다.

- SQLite·Prisma·`schema/review/apply.sql`의 표 이름을 맞춘다. `source_workbooks`와 `character_specs`가 들어 있다.
- 사람 패킷 `schema/review/PACKET.md`. 대상은 `ax-guildops`만. `aheyabaraya_prod`는 거절.
- `python3 check/check_remote_schema.py`가 사람 없는 적용, INSERT, 토큰 파일, 보안 격차 닫힘을 거부한다.
- `serve`의 진실은 로컬 SQLite다. 보안 격차 G1–G4는 열린 채로 둔다.

## 0.2.8 기록 — 2026-11-23 — 08 시트 MCP

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 우리 MCP 도구는 `connect_sheet`, `pull_sheet`, `record_participation`, `record_sale`이다. 원장 반영 도구는 없다.
- 조회 GET은 Sheets를 부르지 않는다. 참석·내판 칸만 쓰고 은행 합계 칸은 거절한다.
- 검사는 합성 시트다. 실길드 시트와 토큰은 저장소에 없다.
- 검사 `python3 check/check_sheets_mcp.py`, `python3 -m unittest service.test_sheets`.

## 0.2.8 기록 — 2026-11-23 — 09 세션 묶음

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 01~08 근거로 아홉 노드 JSON을 `ax-agent/sessions/service-face-v0.5/`에 이었다.
- `python3 ax-agent/check_session.py`가 매핑 도구와 대시보드 파일 근거, 금액 확정 상태, serve 그래프 호출을 검사한다.
- 노드 아홉 개와 `work_units`는 유지한다. `serve`는 그래프를 호출하지 않는다.
- `ax-guildops` SQL은 사람 패킷 뒤에 남긴다.

## 0.2.8 기록 — 2026-11-23 — 검토 패킷을 결정문으로 채운다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. SQL은 적용하지 않았다.

- `schema/review/PACKET.md`에 묻는 결정, 표 26개, 생기는 것/안 생기는 것, 위험, 적용 방법을 적는다.
- 빈 표를 `ax-guildops`에 만들 것인지가 질문이다. 대시보드 원격 전환이 아니다.
- 검사기가 결정·표 절이 빠지면 `packet_too_thin`으로 거부한다.

## 0.2.8 기록 — 2026-11-23 — `ax-guildops` 빈 표

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. Phase 0 잠금이 아니다.

- 사람이 빈 표 적용을 채택했다. CLI가 `ax-guildops`에 `apply.sql`을 실행했다.
- 공개 스키마 표 26개, 확인한 행 0개. `aheyabaraya_prod`는 쓰지 않았다.
- `serve`는 SQLite다. RLS와 보안 격차 G1–G4는 열린다.

## 0.2.8 기록 — 2026-11-23 — RLS와 원격 스냅샷

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- `schema/review/rls.sql`이 공개 표 26개에 RLS를 켜고 anon·authenticated 권한을 회수한다.
- 합성 시드 `schema/review/synthetic.sql`만 넣었다. 실닉은 없다.
- `bin/guildops serve --remote`는 링크된 `ax-guildops`를 시작 때 스냅샷으로 읽는다. 기본 `serve`는 SQLite다.
- 검사 `python3 check/check_rls.py`, `python3 -m unittest service.test_remote`. G1–G4는 열린다.

## 0.2.8 기록 — 2026-11-23 — 원격 읽기·쓰기 연결

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- `DualConn`은 조회를 로컬 캐시에 두고, INSERT·UPDATE·DELETE를 커밋 때 `ax-guildops`에 보낸다.
- GET은 원격을 다시 치지 않는다. 시작 때 로컬 xlsx를 원격에 올리지 않는다. Discord 로그인은 없다.
- 검사 `python3 -m unittest service.test_remote`.

## 0.2.8 기록 — 2026-11-23 — 플랜 01–09 인계

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- `goals/plans/` 01부터 09는 PR #11 `docs/service-face-v0.5`에 모였다. 그 슬라이스는 끝났다.
- 인계 노트는 포트폴리오 `control/session-notes/2026-11-23-guildops-service-face.md`다.
- 다음 손은 문서·버전·기획 근거를 협업용 지도로 정리하는 일이다. Discord 로그인과 PR 머지는 이 기록이 아니다.

## 0.2.8 기록 — 2026-11-23 — 문서 지도와 PR 확인

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 버전 원본은 `VERSION` 하나다.

- `wiki/INDEX.md`가 문서 종류, 근거 사슬, 모델 컨텍스트 두 나무를 안내한다.
- `AGENTS.md`는 작업 방법이다. PR마다 `NEXT.md`와 `STATUS.md`를 고치고, 마무리 때 `wiki/decisions.md`와 계약 버전을 확인한다.
- 끝난 목표 플랜은 `goals/archive/`로 옮겼다. 면의 목적은 `PURPOSE.md`에 모았다.
- `python3 check/check_pr_docs.py`가 `VERSION`과 계약 JSON, STATUS·versions 지금 표, NEXT의 지난 현재 문장을 검사한다.
- 최종 설계 목적지 `sources/implementation/` v0.4는 그대로다. 포트폴리오 `docs/09_CHANGELOG.md`는 별도다. GuildOps는 이 저장소만으로 돈다.
- 채택 D42.

## 0.2.8 기록 — 2026-11-23 — 기능명세·요구·아키텍처를 같이 보게

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- `docs/FUNCTIONAL_SPEC.md`에 로컬 확인 주소와 역할별 기대를 적는다.
- `docs/REQUIREMENTS.md`에 R38 PR 문서 검사를 더하고, R31을 지금 Discord 미연동에 맞춘다.
- `docs/ARCHITECTURE.md`에 화면, 시트→표, DualConn, 표 묶음, GET/POST 순서를 다이어그램으로 적는다. v0.4 최종 목적지는 그대로다.

## 0.2.8 기록 — 2026-11-23 — 문서 원본을 sources 아래로 모은다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- 목적은 `sources/vision/`. 지금 동작·격차는 `sources/docs/`. 레퍼런스는 `sources/references/`. 기원 대화는 `sources/origin/`.
- 매핑 계약은 `model-context/contracts/`. 제품 팩 `model-context/features/`와 노드 팩 `ax-agent/model-context/`는 합치지 않는다.
- 어댑터는 `adapters/zeus`·`lordsnine`·`hit2` 패키지다. 게임별 검사는 그 `test/`에 둔다.
- 채택 D43. v0.4 본문은 옮기기만 했다.

## 0.2.8 기록 — 2026-11-23 — Next 면과 SQL 정산 플랜

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. Next 앱과 SQL 함수는 이 기록이 아니다.

- v0.6 추가본: 면은 Next, 돈·조회는 Postgres, 시트·계약·챗봇은 Python. v0.4·v0.5 본문은 덮지 않는다.
- 칸 잠금은 v0.5. 탭은 한 화면에 표를 쌓지 않고 칸을 가린다. 시각은 사람이 고른다. 공개 URL은 없다.
- 열린 플랜 `goals/next-sql-face.md`, `goals/plans/10`–`12`. 흐름 조사 `sources/references/UX_FLOW_RESEARCH.md`.
- R39·R40은 다음 손이며 아직 진입점이 없다. 지금 화면은 `service/web.py`다.
- 채택 D44.

## 0.2.8 기록 — 2026-11-23 — 면 축 D45와 데스크톱 와이

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- D45: 구성원 홈은 큰 숫자+챗봇, 총무 보탐은 명단 본문, 왜는 이력 표·챗봇 보조. 데스크톱 웹.
- 데스크톱 레퍼런스: Stripe Dashboard, Splitwise 웹, TMB 이력, WowAudit/WowUtils 로스터, Raid-Helper 대시보드.
- 보드 `sources/references/ux-select.html`. 토스·카카오 앱 화면은 흐름만.
- 원본 화면은 `sources/references/ui-captures/`. 챗봇은 Intercom/Crisp형 우측 패널. 제품 자산으로 쓰지 않는다.
- 미감 참고는 같은 일(몫·명단·이력·챗봇)을 하는 화면만. Linear·Vercel·Attio는 범위 밖이라 보드에서 뺀다.
- D46: 기능 배치는 D45. 색·여백만 다듬는다. 보드 위쪽에 종이색 초안.

## 0.2.8 기록 — 2026-11-23 — open plans and v0.6 in English

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다.

- `goals/next-sql-face.md`, `goals/plans/10`–`12`, `sources/implementation/` v0.6 addendum are English so models keep the stack split.
- Product UI copy stays Korean 해요체. v0.4 and v0.5 bodies are not overwritten.
- Plan 10: do not design from empty HTML; start from the polished mock and in-scope captures.

## 0.2.8 기록 — 2026-11-23 — 플랜 10 로컬 Next 면

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 공개 URL과 Vercel 프로젝트는 없다.

- 제품 면은 `face/` Next.js다. `./bin/guildops-face`는 `127.0.0.1:3456`만 연다.
- 배치는 D45다. 색은 D46 종이색 목업 토큰이다. 화면 문구는 해요체다.
- 구성원 홈은 큰 숫자, 전투력, 이번 주 이력 표다. 총무 기본 본문은 참석 명단이다. 챗봇은 우측 하단 런처다.
- 은행과 보탐은 탭이라 한 응답에 두 표가 같이 없다. 구성원 오늘 보탐 POST는 403이다. 작성자 승인은 거절 문장이고 원장에 넣지 않는다. 이 면은 금액을 나누지 않는다.
- 칸 숫자는 합성 목업이다. `dashboard_view` JSON은 플랜 11이다. `service/web.py` HTML은 남아 있다.
- 검사는 `python3 -m unittest service.test_next_face`다.

## 0.2.8 기록 — 2026-11-23 — 화면은 캡처를 따른다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 공개 URL은 없다.

- D46의 “다른 제품 화면을 붙이지 말고 색·여백만 다듬는다”를 철회했다. D47.
- 구성원 홈은 `splitwise-dashboard.png`의 상단 막대·왼쪽 목록·잔액 막대이고, 아래 줄은 `splitwise-group.png`다. 이번 주와 은행은 `splitwise-all-expenses.png`의 줄 목록이다. 챗봇 패널은 `crisp-widget.png`다. 총무 오늘 보탐은 그 셸에서 명단 줄이 본문이다.
- 로고와 토스 SDK는 가져오지 않는다. 칸 문자열이 HTML에 있는 것만으로 화면 완료가 아니다.
- `face/`가 그 셸을 그린다. 숫자는 합성 목업이고 `dashboard_view`는 아직 아니다. 금액은 나누지 않는다.
- 현재 배치 문서는 `sources/references/UX_FLOW_RESEARCH.md`다.

## 0.2.8 기록 — 2026-11-23 — Next 서버와 입장

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 공개 URL은 없다.

- 제품 면의 서버는 `face/` Next다. `/`는 길드 분배 입장이다. `/g/[guild]`가 작업 화면이다. `/bank`·`/raid`는 탭으로 보내고, 쓰기는 POST다.
- 작업 화면의 구역은 캡처다. 캡처의 색과 장식은 가져오지 않는다. 색과 디자인 레퍼런스는 따로 온다. D48.
- 첫 화면을 정산 앱 껍질이나 테스트 역할 선택으로 두지 않는다.

## 0.2.8 기록 — 2026-11-23 — 총무는 초안을 만들지 않는다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 닉네임과 xlsx는 저장소에 없다.

- D49. 시트가 없으면 이 시스템에 참석을 적는다. 시트가 있으면 `python3 -m service.convert_local`이 세 길드 워크북 이름의 파일만 `var/local-convert.sqlite`로 옮긴다. 금액 초안은 총무가 만들지 않는다.
- 변환 응답은 시트 장수와 기록 건수만 담는다. 경로, 닉네임, 원장 반영은 없다. 화면 이름은 합성이다.
- 구성원은 줄을 눌러 그 줄의 참석과 상태를 보고, 그 줄로 챗봇에 묻는다.
- 게시는 은행 반영이 아니다. 승인해도 이 면의 은행 숫자는 바뀌지 않는다.

## 0.2.8 기록 — 2026-11-23 — 1차 목록 밖 묶음 제안

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 채택은 아니다.

- `ax-agent` 작업 단위 `remainder_clusters`. 노드를 늘리지 않는다.
- 보스 참여와 그 검산, 분배·아이템, 지원, 길드창고, 이미 있는 전투력, 검토 안의 기타로 1차 목록 밖 시트를 제안한다.
- 적재 목록은 이 제안만으로 바뀌지 않는다.

## 0.2.8 기록 — 2026-11-23 — 첫 화면 문장

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 채택은 아니다.

- 첫 화면은 자기 현황(보스 참여·분배·아이템)과 중앙(은행·지원·검산·길드창고)이다. 원본 시트는 따로 연다. 시트가 없어도 같은 틀이다.
- 탈것·컬렉·어빌리티·메모는 메모 또는 기타다.
- 화면과 적재 목록은 이 문장만으로 바뀌지 않았다. 빠진 항목은 `wiki/findings.md`다.

## 0.2.8 기록 — 2026-11-23 — 구현 메모와 AX 지침

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다. 화면과 적재 코드는 바꾸지 않았다.

- GuildOps는 AX로 만든다. `ax-agent`와, 그 에이전트가 만드는 길드 시스템이다. 세션을 열면 `AGENTS.md` 다음에 기획·설계 현재본을 읽는다. 현재본은 `PURPOSE.md`, `DASHBOARD_SPEC.md`, `SHEET_MERGE.md`, `goals/next-sql-face.md`다.
- 구현 메모는 열린 플랜 `goals/next-sql-face.md`다. 두 갈래다. 에이전트는 시트를 첫 화면 틀로 나누거나 빈 틀을 연다. 면은 그 틀을 이 맥의 실제 워크북으로 그린다.
- 캐릭터 이름과 수치는 `var/`에만 둔다. 커밋하는 픽스처와 문서 예시는 합성이다.
- 칸 규격과 시트 배치 현재본을 그 문장에 맞췄다. 목적지 이름은 다섯이다. 기여 시트의 자리는 중앙의 검산이고 원장이 아니다. v0.4·v0.5·v0.6 본문은 그대로다.

## 0.2.8 기록 — 2026-11-24 — 첫 화면 틀을 실행한다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다. 닉네임과 xlsx는 저장소에 없다.

- `python3 ax-agent/classify_frame.py`가 시트 이름을 자기 현황·중앙·명단·메모로 나누거나, 시트가 없으면 같은 빈 틀을 낸다. 상태는 `proposed`이고 금액 효과는 `none`이다.
- 분류된 시트는 `python3 -m service.convert_local`이 `var/` 기록으로 넣는다. 검산·지원·메모·창고는 원장 행을 늘리지 않는다. 전투력 시트는 스펙으로 남는다.
- `python3 -m service.frame_view`를 라이브 Next 면이 읽는다. 테스트 면은 `GUILDOPS_FACE_LIVE=0`이라 합성 목업이다. 구성원 응답에 내판가 폼이 없다. 한 구역은 24줄이다.
- 로컬 세 워크북을 이 맥의 `var/local-convert.sqlite`로 옮겼다. 원장 증분은 0이다. 이름과 수치는 그 파일에만 있다.

## 0.2.8 기록 — 2026-11-24 — 홈을 한 화면으로 둔다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 라이브 구성원 홈은 내 몫·내 은행과 자기 현황·은행·지원·검산·길드창고·명단·메모 버튼만 한 화면에 둔다. 목록은 그 버튼을 연 뒤에 그 칸만 채운다.

## 0.2.8 기록 — 2026-11-24 — 왼쪽을 네 구획으로 줄인다

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 라이브 왼쪽은 길드, 은행, 자기 현황, 메모다. 지원·검산·길드창고는 은행 메인에, 명단과 원본 시트는 길드 메인에 한 화면으로 둔다.
- 버튼과 입장, 대시보드는 눌리는 입체 판이다. 캡처의 색을 잠그지 않는다. 막대 색 토큰은 그대로다.

## 0.2.8 기록 — 2026-11-24 — 돌판과 패인 슬롯

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 면의 재질은 넥슨 게임즈 히트2 공개 스틸의 어두운 돌, 위쪽 따뜻한 빛, 청동 테두리다. 버튼은 누르면 들어가고, 목록 칸은 패인 슬롯이다. 로고와 그림은 가져오지 않는다. 막대 색 토큰은 그대로다.

## 0.2.8 기록 — 2026-11-24 — v0.7 방향: 스크린샷 입력, 시트 공식 분배, 사전 입찰, 웹 배포, 새 화면

매핑 계약은 `0.1.0-unapproved`이다. 파운데이션은 올리지 않았다(문서 방향, 코드 없음). `VERSION`에 `direction_addendum`을 더했다.

- min 지시와 답변으로 D50–D57을 올렸다. D13(새 정산은 균등만)과 D47(캡처 구역)은 철회.
- `sources/implementation/GuildOps_AX_Direction_v0.7.md`: 문제 문장, 공통 포맷(게임 프로필), 시트 공식 분배, 스크린샷 입력, 봉인 범위 입찰과 빈틈 B1–B12, 웹 배포와 실데이터 조건, 시각 방향.
- 열린 목표를 `goals/v0.7-direction.md`(플랜 13–19)로 바꿨다. `goals/next-sql-face.md`와 플랜 11·12는 `goals/archive/`로. 플랜 12는 v0.7 플랜 16에 합쳤다.
- PURPOSE를 v0.7로 고쳤다. REQUIREMENTS에 목표 V1–V12, FUNCTIONAL_SPEC에 "v0.7에서 바뀌는 기능", ARCHITECTURE에 목표 흐름을 더했다. 지금 동작 절은 그대로다.
- 레퍼런스를 새로 모았다(`UX_REFERENCES_v0.7.md`). `UX_FLOW_RESEARCH.md`와 `ui-captures/`는 철회 표시만 하고 남겼다.
- 화면 설계 초안 `SCREEN_DESIGN.md`와 합성 목업 `screen-design-v0.7.html`. min 채택 전.
- 격차 G41–G45를 더했다.

## 0.2.8 기록 — 2026-11-24 — v0.7 채택, DB 테넌트, 분배 방식·입찰 규칙, Grok 위임

매핑 계약은 `0.1.0-unapproved`이다. 파운데이션은 올리지 않았다(문서와 진입 스크립트만).

- min이 v0.7 문서와 화면 설계를 채택했다. 플랜 13 완료.
- D52 분배 방식 선택(엔빵/전투력/시트 공식/기타), D54 입찰 경우 B1–B15와 우선 룰(기본 스킬류 = 전투력 우선), D56 로그인 전 접근 장치 없음.
- D58 DB 테넌트 설계 `sources/docs/DB_TENANCY_v0.7.md`(UUID, 복합 외래키, RLS). 플랜 16a를 배포(15) 앞에 둔다.
- D59 1일/7일/1달 보기, 전투력 스크린샷 입력. D60 구현 위임: `bin/grok-implement`가 플랜을 Grok 4.6 `--reasoning-effort xhigh`에 넘긴다.
- REQUIREMENTS R1·R39·R41을 지금 코드 기준으로 다시 쓰고 V13–V17을 더했다. 화면 설계와 목업에 기간 전환, 전투력 올리기, 길드 규칙 화면을 더했다.

## 0.2.8 기록 — 2026-11-24 — 플랜 14 면 재작성

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 로컬 Next 면을 `sources/docs/SCREEN_DESIGN.md`에 맞춰 다시 그렸다. 메인은 내 현황, 영역은 길드관리·은행관리·기타메모다. 기간은 1일·7일·1달이다.
- 구성원 응답에 오늘 보탐 폼과 초안 금액이 없다. 전투력 빈 칸은 “아직 연결 전”이고 0이 아니다. 검산 줄은 은행 표에 없고, 작성자는 자기 초안을 승인하지 못한다.
- 시각 토큰은 목업의 `--r-card:12px`, `--accent:#5C7BA8`이다. 돌판·청동·붉은/초록 막대는 뺐다.
- `service/test_next_face.py`가 출시된 서버에서 그 계약을 검사한다. V10·V16은 R39·R43으로 옮겼다.

## 0.2.8 기록 — 2026-11-24 — UUID 범위, 스샷 저장 안 함, 세션 권한

- D58 수정: UUID는 하위 항목을 품는 묶음 표만, 하위 표는 bigint identity와 기간 인덱스.
- D61: 스샷은 저장하지 않고 읽은 즉시 지운다. 로컬 `claude -p --model claude-haiku-5-5`, 배포 때 Anthropic API.
- D62: 세션 기준 권한(`go_session` → 해시 세션 → 사용자 → 멤버십 → 역할, `requireGuildRole` 하나). Discord 전에는 초대 링크 세션. D56은 "세션 있어야 실제 길드"로 고쳤다.
- 플랜 순서에 15a 세션 권한을 16a 뒤, 15 배포 앞에 넣었다.

## 0.2.8 기록 — 2026-11-24 — 플랜 16a DB 테넌트 스키마

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- `schema/v07/`에 테넌트 DDL·RLS·합성 시드를 두었다. 적용은 `./bin/guildops-v07-apply`가 `guildops_v07`만 만든다. `public`은 건드리지 않는다.
- 묶음 표는 UUID, 하위 표는 bigint identity, 길드 안 참조는 복합 외래키다. 세션은 `token_hash`만 둔다.
- 모델 호출 기록은 `model_usage_logs`다. 이미지·프롬프트 원문은 칸과 인자를 거절한다.
- 정적 검사는 `python3 check/check_v07_schema.py`, 적용은 `./bin/guildops-v07-apply`, 산 제약은 `GUILDOPS_V07_LIVE=1 python3 -m unittest service.test_v07_remote`다.
- V13과 V20의 표는 R44·R45로 옮겼다. 다음 손은 플랜 15a다.

- 2026-11-24: 이 세션이 `./bin/guildops-v07-apply`로 `guildops_v07`을 적용했다(표 25개). `GUILDOPS_V07_LIVE=1` 산 제약 테스트 4개 통과. `public`은 바뀌지 않았다.

## 0.2.8 기록 — 2026-11-24 — 조사 R01

- Grok이 디자인 후보 16개(4방향)와 토큰 초안 A·B·C, 세 게임 프로필(`unverified`)을 모았다. 비교 목업 `sources/references/token-drafts-v0.8.html`.
- 검증: 로드나인 '장인'은 아이템 등급이 아니어서(어빌리티 등급·아이템 이름) 등급 목록에서 뺐다.

## 0.2.8 기록 — 2026-11-24 — 플랜 15a 세션 권한과 v07 데이터 층

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- Next 면 읽기·쓰기는 `face/lib/data/` 한 층이다. 백엔드는 합성 `fixture`와 `postgres`(`guildops_v07`)다. postgres 쿼리는 `app.user_id`를 트랜잭션에 싣는다.
- 쿠키 `go_session` → sha256 해시 → 세션 → 사용자 → 멤버십 → 역할. 판정은 `requireGuildRole` 하나다. 세션 없는 실제 길드는 401, 다른 길드는 403이다.
- Discord 전에 총무 초대 링크가 세션을 만든다. 토큰 원문은 저장하지 않는다. 데모 길드는 세션 없이 읽고 쓰기는 거절한다.
- `schema/v07/004_demo_and_invites.sql`은 저장소에 두었고 이 변경에서 원격 적용하지 않았다. V18은 R46이다. G42는 닫혔다. 다음은 플랜 15b다.

## 0.2.8 기록 — 2026-11-24 — 플랜 15a2 앱 역할 RLS

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- `schema/v07/005_app_role.sql`이 `guildops_app`(nologin, noinherit)을 만들고 SELECT/INSERT 정책을 `TO guildops_app`으로 둔다. 데모 길드는 사용자 없이 읽는다. 세션·초대 표는 앱 역할에 직접 권한이 없다.
- 세션·초대는 `find_session`·`insert_session`·`revoke_session`·`redeem_invite`·`insert_invite` 디파이너 함수다. `set search_path = guildops_v07, pg_temp`.
- Next postgres 트랜잭션은 `set local role guildops_app` 다음에 `app.user_id`를 싣는다. 표 주인 연결은 RLS를 건너뛰므로 이 역할이 두 번째 방어다.
- 정적 검사는 정책에 `TO guildops_app`이 없거나 디파이너에 `set search_path`가 없으면 거절한다. `005_app_role.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다. 다음은 플랜 15b다.

## 0.2.8 기록 — 2026-11-24 — 플랜 15b 사용량 화면

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 서비스 관리자(`users.is_admin`)만 `/admin/usage`에서 모델 호출 합계와 최근 호출을 본다. 세션이 없거나 길드 역할만 있으면 404다.
- 합계는 일·기능·모델·백엔드·길드 묶음이고 기간은 1일·7일·1달이다. 프롬프트·이미지·응답 원문은 칸도 인자도 거절한다.
- JS 로거 `face/lib/usage.js` `recordModelCall`이 Python `record_model_call`과 같이 토큰·비용만 남긴다. 픽스처는 합성 로그 스무 줄이다.
- 760px 아래는 `.usage-card-row`로 접힌다. V20은 R47이다. 다음은 플랜 15 웹 배포다.

- 2026-11-24 검증자 수정: `model_usage_logs`는 관리자만 읽는다(`006_usage_admin_only.sql`, 길드원은 0행). 입장 화면의 역할 선택 링크는 로컬 합성 모드에서만 보인다. 첫 배포 https://guildops-gray.vercel.app (합성 데모).

## 0.2.8 기록 — 2026-11-24 — 플랜 16 게임 프로필과 분배 함수

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 세 게임 JSON의 등급·분류·클래스를 `guildops_v07` 프로필 표에 넣는 멱등 시드는 `python3 -m service.profile_seed`가 `008_seed_profiles.sql`로 만든다.
- 분배 함수는 `split_equal`·`split_by_power`·`split_custom_pct`·`split_sheet_formula`다. 초안·승인·반영은 `create_split_draft`·`approve_settlement`·`post_settlement`다. 모두 `security invoker`. 잔여는 길드 잔여. 작성자 승인은 거절. 같은 반영 키는 한 번만 원장.
- 보탐 기록에서 총무가 엔빵·전투력·시트 공식·기타 %를 고른다. 초안은 “계산됨 · 승인 전”. 구성원은 반영된 줄만 본다.
- `007_profiles_and_splits.sql`과 `008_seed_profiles.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다. 다음은 플랜 17이다. 플랜 15 웹 배포는 열려 있다.

## 0.2.8 기록 — 2026-11-24 — 플랜 17 스크린샷 읽기

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. 새 D##는 없다.

- 총무는 보탐 기록에서 참여·아이템 사진을, 전투력 올리기에서 전투력 사진을 올린다. 서버는 이미지를 한 번 읽고 지운다. 표에 이미지 칸이 없다.
- 로컬 백엔드는 `claude -p --model claude-haiku-5-5`, 배포는 Anthropic API다. 모델 입력은 screenshot-read 팩의 지시, 그 게임 프로필 하나, 명단 이름이다. 호출마다 `model_usage_logs` 한 줄.
- 확인한 줄만 참석·전리품·`combat_power_snapshots`에 남긴다. 모르는 이름은 캐릭터를 만들지 않는다. 프로필 밖 등급은 null이다. 전투력은 덮어쓰지 않고 스냅샷을 더한다.
- 760px 아래는 “사진 올리기” 버튼이다. CLI 미로그인은 “로그인이 필요해요”이고 손 입력은 남는다.
- `009_screenshot_writes.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다. 다음은 플랜 18이다. 플랜 15 웹 배포는 열려 있다.

- 2026-11-24 검증자 수정(플랜 17): 실제 `claude -p` 호출에서 프롬프트가 `--allowedTools`에 먹히고 스키마의 `$schema` 키가 거부되던 두 버그를 고쳤다. 합성 공대창 이미지 실읽기로 명단 4명 확실·모르는 이름 불확실, 비용 기록, 임시 파일 삭제를 확인했다. 배포용 API 경로는 SDK 1.13의 `messages.parse` + `output_config.format`으로 바꿨다(키가 없어 실호출은 안 함). 앱 역할로 운영자 전투력 기록 허용·구성원 거절을 실DB로 확인했다.

## 0.2.8 기록 — 2026-11-24 — 플랜 15–19 완료 (PR #13)

- 15a/15a2 세션 권한과 앱 전용 DB 역할(RLS 실제 적용), 15b 관리자 사용량(관리자만 읽기), 15 Vercel 배포(합성 데모), 16 분배 방식 함수, 17 스샷 읽기(실제 `claude -p` 버그 2개 수정), 18/18b 입찰·추첨(시드 노출·구성원 입찰 거절 수정), 19/19b/19c 계산 역할 시트 넣기(D67, 실제 73개 탭 일치).
- 17·18·19는 별도 worktree에서 병렬로 구현하고 합쳤다. SQL `guildops_v07` 001–014 적용.
- 검증: JS 72, 로컬 267, 실DB 28 통과.

- 2026-11-24 배포 수정: DB 연결 뒤 `/g/g-demo`가 500이었다(주소의 길드 이름을 UUID로 받던 조회). `guilds.slug`와 `guild_uuid()`(015)로 32곳을 바꿨다. 크레딧 전까지 배포본 스샷 읽기는 `GUILDOPS_SCREENSHOT_BACKEND=off`(모델 호출·사용량 기록 없음, 손 입력 유지). 로컬은 `claude -p`.

## 0.2.8 기록 — 2026-11-24 — 플랜 20b 면 한 번 읽기·SSR/CSR·캐시

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. D68은 이미 채택되어 있어 이 변경에서 줄을 더하지 않는다.

- `/g/[guild]`는 `faceRead` 한 번이다. postgres는 `guildops_v07.face_read` 한 문장이다. 픽스처도 같은 계약 JSON이다.
- 영역 이동은 `next/link`다. 명단 정렬·입찰 남은 시간·사진 올리기는 클라이언트다. 입찰 live는 `Cache-Control: no-store`다.
- 쓰기 뒤 `revalidateTag("g:"+길드)`다. Vercel 함수 지역은 `sin1`이다. 로그인한 HTML은 `private, no-store`다.
- 구성원 응답에 미반영 금액과 `settlement_lines`·draft 필드가 없다. 375px 접힘은 유지한다.

## 0.3.0 — 2026-11-24 — v0.7 기능 (PR #13)

파운데이션을 `0.2.8`에서 `0.3.0`으로 올린다. 매핑 계약 규칙은 `0.1.0-unapproved` 그대로다. 버전 표기를 담은 새 계약 파일 `model-context/contracts/mapping-proposal.foundation-0.3.0.json`을 두고, 이전 파일은 기록으로 남긴다(AGENTS.md: 숫자만 바꾸지 않는다). `VERSION`에 `contract_file`을 두어 검사기가 현재 계약 파일을 읽는다.

이 버전에 들어간 것: 세션 권한·앱 DB 역할, 관리자 사용량, 분배 방식 함수, 스샷 읽기, 입찰·추첨·우선 룰, 계산 역할 시트 넣기, 읽기 모델과 한 번 읽기(`face_read`), SSR/CSR·캐시·싱가포르 지역, `guildops_v07` 001–018.

## 0.3.0 기록 — 2026-11-25 — 플랜 21b 면 경화

매핑 계약은 `0.1.0-unapproved`이다. 기계 버전은 올리지 않았다. D69는 이미 채택되어 있어 이 변경에서 줄을 더하지 않는다.

- `GET /invite/[token]`은 확인만 하고 초대를 쓰지 않는다. `POST /invite`가 HttpOnly 초대 쿠키로 `redeem_invite_create_session`을 부른다.
- 세션 14일. 배포 쿠키 `__Host-go_session` / `__Host-go_invite`. Secure는 `NODE_ENV === "production"`만 본다. `POST /logout-all`이 있다.
- xlsx는 zip 중앙 디렉터리 한도와 시트 100/행 5000/열 200. 스크린샷은 매직 바이트와 화소 한도.
- 모든 경로 CSP·nosniff·Permissions-Policy·HSTS. 초대는 `Referrer-Policy: no-referrer`.
- `face_read` v2 `staff`. 길드 읽기 비멤버는 404. 캐시는 오류와 총무 묶음을 넣지 않는다. 총무 초대 폼은 구성원만, 관리자만 운영진 초대.
- `next` 15.5.29 고정. `POST /connect`는 Vercel에서 404.

## 0.3.1 — 2026-11-25 — 보안 강화와 읽기 비용 (플랜 21, D69)

R04 점검의 높음 3건과 중간 대부분을 고쳤다. 초대는 확인 화면 뒤 POST로만 쓰고 세션은 초대 사용 함수 안에서만 만든다. xlsx·이미지는 풀기 전에 상한을 둔다. `__Host-` 쿠키, 보안 헤더, 14일·7일 유휴 세션, 초대 실패 제한, 총무는 구성원 초대만, 입찰·마감 행위자 일치, `face_read` 앱 역할 전용·계약 v2(총무 `staff`, 비구성원 404), 날짜 경계와 인덱스. SQL 019. 계약 규칙은 0.1.0-unapproved 그대로이고 버전 표기 파일 `mapping-proposal.foundation-0.3.1.json`을 더했다.

검증 중 고친 것: 초대 사용 함수의 `user_id` 이름 충돌(초대가 항상 실패하던 버그), `claude -p` 읽기 권한 경로(절대경로 `//`), CLI 권한 거부를 실패로 기록.

## 0.3.1 기록 — 2026-11-25 — 길드 도구 레퍼런스 기록 복원

기계 버전과 매핑 계약은 바꾸지 않았다. 문서만 더했다.

- 보관 태그 `archive/docs/references-and-origin-summary`(2026-11-22, 두 판 중 나중 판)의 레퍼런스 분석을 `sources/references/GUILD_TOOL_REFERENCES.md`로 옮겼다. CoGM, GuildManager, Raid-Helper와 세 문제 대응표, 화면 시사점만 남기고 출발 대화·원본 시트 메모는 넣지 않았다. 화면 기준은 계속 `UX_REFERENCES_v0.7.md`(D57)다.
- 이미 main에 반영된 브랜치 5개의 보관 태그는 지웠다. 출발 대화 메모가 남은 두 태그는 기록으로 둔다.

## 0.3.1 기록 — 2026-11-25 — 화면 업데이트 기준선

- 화면 업데이트의 마스터 플랜, 단계별 계획, 디자인 규격과 와이어프레임을 추가했다.
- 합성 25개 화면을 3개 화면 폭과 2개 테마에서 캡처했다. 변경 전 문서 검사, 매핑 계약 검사, Python 테스트 46개와 JavaScript 테스트 99개가 통과했다.
- UI-02 공통 제목, 지표, 상태 배지, 입력과 버튼 스타일을 적용했다. 375px 합성 화면의 버튼과 상태 대비를 Chrome에서 확인했다. Python 테스트 48개가 통과했다.
- UI-03에서 위치 표시와 기간 선택을 분리했다. 데스크톱 탐색은 224px이고 모바일은 하단 네 탭과 권한별 상단 메뉴를 쓴다. Chrome에서 기간·탭·뒤로 가기와 375px 키보드 메뉴를 확인했다. Python 테스트 49개가 통과했다.
- UI-04 내 현황은 잔액과 기간 내 확정 몫을 한 카드에 표시한다. 참여·입찰 지표와 은행 내역을 배치했고 입찰 링크가 기간을 유지한다. 합성 캡처 36개와 Python 테스트 50개에서 확인했다.
- UI-05 길드관리 명단에서 화면에 있는 이름을 검색하고 클래스를 고를 수 있다. 기존 정렬은 화면 안에서 실행하고 캐릭터 상세와 읽기 전용 원본 보기를 정리했다. 375px와 데스크톱에서 Escape와 초점 복귀를 확인했다.

- UI-06 은행에서 현재 잔액, 길드 잔여, 기간 확정 분배와 정산 상세를 배치했다. Chrome 375px와 데스크톱에서 미승인 금액 표시와 검산 분리를 확인했다.

- UI-07에서 메모 공개 범위와 검토 상태를 정리했다. 데모 입장, 초대 확인과 세션 안내에 라이트·다크 스타일을 적용했다. Python 테스트 56개와 합성 캡처 24개를 확인했다.

- UI-08에서 보탐 사진·수동 입력·계산 결과와 전투력 스냅샷의 배치를 정리했다. Chrome 375px에서 참여와 전투력 사진이 각각 한 번 전송되고 기존 확인 화면이 열리는 것을 확인했다.

- UI-09에서 파일 업로드와 영역 배치, 미배치 탭 수, 확정을 단계별로 보여 준다. 합성 수식 원본 보기와 미배치 2→1→0을 확인했다.

- UI-10에서 입찰 카드(시작가·마감·자격·우선 규칙·철회), 승인 근거 화면, 질문 패널(native dialog, 포커스 복귀, 모바일 하단 시트)을 정리했다. 마감 전 타인 금액이 HTML과 live JSON에 없는 것을 테스트로 확인했다. 브라우저 시각 확인은 아직 하지 않았다.

- UI-04b 내 현황을 은행·참여·입찰 세 묶음으로 바꿨다. 지표와 목록을 한 카드에 두고 데스크톱은 세 열, 모바일은 탭으로 한 묶음씩 본다. 목록은 5줄까지 보이고 나머지는 접는다. 기존 단언 2줄은 지표 전용 ID로 옮겼고 기대값은 같다. 브라우저 시각 확인은 아직 하지 않았다.

- UI-14 보탐 기록을 단계형으로 바꿨다. 사진 업로드 칸은 하나이고 `참여 명단 | 아이템` 토글을 사람이 고른다. 읽은 줄을 정리하고 아이템 내판가만 적으면 참여자와 아이템이 한 번의 확인으로 분배 초안 하나가 된다(`kind=raid` 합본 확인). 분배 방식·비율·보스 이름은 접힌 칸으로 옮겼고 기존 수동 폼은 `사진 없이 직접 적기` 안에 둔다. 금액 계산 코드는 바꾸지 않았다. 입력 중 실시간 분배 미리보기는 없다. 브라우저 시각 확인은 아직 하지 않았다.

- UI-15a 기타메모를 시트별 묶음으로 바꿨다. 줄마다 날짜와 출처 시트를 보이고 묶음당 5줄만 펼친다. ID처럼 생긴 제목은 `이름 없는 줄`로 쓴다. 시트 넣기와 전투력 화면의 설명 문장을 줄였다. 화면 계약 `notes`에 선택 항목 `date`, `source`를 더했다(기존 응답과 호환). postgres `face_read` SQL은 아직 날짜·출처를 싣지 않는다. 브라우저 시각 확인은 아직 하지 않았다.

- UI-15b 입찰 화면의 설명 문장을 지우고 규칙은 맨 위 `입찰 방법` 접힘 하나로 모았다. 카드는 왼쪽 등급·이름·종류, 오른쪽 남은 시간·시작가다. 보탐에서 아이템을 확정하면 등급이 있는 아이템마다 경매가 자동으로 열리고(길드 기본 24시간, 시작가는 내판가) 등급 없는 아이템은 `올라온 아이템`에서 총무가 연다. SQL은 바꾸지 않았다. 포스트그레스 `loot_records`에 내판가·종류 칸이 없어서, 나중에 `올라온 아이템`에서 여는 경매는 시작가 0이고 종류가 `—`다. 브라우저 시각 확인은 아직 하지 않았다.

- D70(스크린샷 임시 보관 24시간, D61 개정)을 올렸다. 구현은 `goals/archive/plans/ui-16-temp-image-storage.md`(미실행).
- 2차 마스터 플랜 `goals/v2-sheet-fidelity.md`를 두었다. 시트 결과를 그대로 재현하고 검사기로 확인하는 방향이며, 잠금 변경(R11·R19·R20·R23·G45)은 2차 시작 때 채택 후 한다. UI-17은 보류하고 2차 F3에 흡수한다.

## 2차 시작 — 2026-11-26 — 시트 그대로

- 2차 플랜에 흐름 원칙을 더했다. 하네스는 순차·결정론으로 서비스에 들어가고, 사람 정지점은 엑셀을 모두 받은 뒤 최종 매칭 직전 한 번뿐이며 그 뒤는 바로 적재한다. ax-agent 하네스 스키마 추가(전수 조사, 검사 결과, 계산 정의, 서비스 바인딩), 노드 스크립트 연결, 레이아웃 고정을 적었다. 1차 결과를 Vercel 미리보기로 올렸다. 코드는 아직 바꾸지 않았다.
- 세션 인계 문서 `goals/v2-handoff.md`를 두었다(읽는 순서, 핵심 원칙, 대기 결정, 일하는 방식, 실행·배포 메모, gap).
- min이 잠금 변경 R11·R19·R20·R23·G45를 채택했다(D71–D75). 출금은 총무 처리 + 다른 승인자 사후 확인(D76), 사진 임시 보관은 비공개 표(D77, D70 위치 개정), 계산 엔진은 자체 구현(D78). `REQUIREMENTS.md`의 네 줄과 `SERVICE_GAPS.md` G45에 바뀐 목표를 적었다. 그 진입점의 코드는 아직 이전 동작이다.
- F0 전수 조사: `python3 -m service.sheet_inventory`(표준 라이브러리, 값·이름·수식 글 없음)와 `ax-agent/harness/nodes/sheet_inventory.schema.json`, `check_node_output.py --artifact sheet_inventory`, `graph.yaml` work_unit `sheet_inventory`(노드 9개 그대로). Grok 구현 뒤 감독자가 겹친 `_xlfn._xlws.` 접두사, 구글 시트 `DUMMYFUNCTION` 안 함수, 칸 역할 분류의 조용한 실패를 고치게 했다. 테스트 `service.test_sheet_inventory` 15개, ax-agent 48개. 세 실제 워크북 결과는 `var/`에만 두고 개수만 `wiki/findings.md`에 옮겼다. 기계 버전은 올리지 않았다.
- F1a: 수식 엔진 `service/formula/`(표준 라이브러리, F0 함수 목록)과 검사기 `python3 -m service.sheet_fidelity`, 하네스 스키마 `fidelity_report.schema.json`, 공통 벡터 `ax-agent/formula_vectors.json`, work_unit `sheet_fidelity_check`. 감독자 진단으로 구글 시트 규칙 네 가지(빈 키 조회, 빈 칸 조건, 오류 글 캐시, 없는 탭 참조)를 더했다. 세 실제 워크북 틀린 칸 0(개수는 `wiki/findings.md`). D79: 서비스 계산은 SQL, JS 엔진 없음, 구글 시트 정답 벡터, 엄격 관문.
- F1c: 구글 시트 정답 벡터(합성 625건, 드라이브에서 구글이 계산)와 도구 `check/formula_oracle.py`, QUERY 부분 구현, 빈 결과 규칙, 엄격 관문 `--strict`·`complete`·`coverage`. 구글 대조로 엔진 규칙 77건을 고쳐 fail 0. 펼친 결과 시작 칸 읽기 버그 수정. 세 워크북 틀림 0, 막힘은 없는 탭 참조뿐.
- F1c 2차 정답: 합성 98건(`ax-agent/oracle/cases_v2.json`, `google_oracle_v2.json`)으로 15자리 유효숫자, 숫자→글 표기, 숫자로 읽히는 조건 글, 와일드카드 이스케이프, ARRAYFORMULA 조건 함수 펼치기, SORT 빈 줄·오류 순서, QUERY 타입·빈 줄 규칙을 맞췄다. NA() 지원. 정답 합계 723건 fail 0. 사례 커버리지 테스트는 1·2차 정답 사례를 합쳐 센다.
- F2a: 계산 정의 `service.calc_definition`(값·리터럴 없음, 스키마 `calc_definition.schema.json`), 저장 `service.calc_store`(로컬 SQLite), 런타임 `service.calc_runtime load|confirm|set|verify`(의존 수식만 재계산, 변경 기록), 원격용 `schema/v07/022_sheet_calc.sql`(적용 안 함). D80. 세 실제 워크북 사슬 검사 PASS, 실제 데이터 사본 무작위 편집 PASS. 없는 탭 참조의 구글 결과를 정답 사례 v3로 확인했다.
- 없는 탭 참조를 구글 모델(정답 v3·v4)대로 계산한다(`missing_sheet`는 더 이상 미지원이 아님, 정보로 `missing_sheet_refs`). 적재 속도 개선. 세 실제 워크북 `--strict` PASS, 정답 761건 fail 0.
- F4: 살림·조합·버림 분류 `service.triage`(규칙 + 로컬 모델 제안, D81), 머리글 추출·이름 가림, 노드·작업 단위 모델 컨텍스트(`work_units/feature_split.md`, `context_for_node.py --work-unit --render`), 모델 출력 스키마 강제(`--json-schema`), 실행기 격리(도구·MCP 끔, 임시 폴더), 조용한 실패 제거, 거절 이유 코드. 세 워크북 표기 거절 0, 돈 항목 버림 0.
- F4c: 정지점 확인 화면 `service.packet build|serve`(로컬 전용, 일회 토큰, 서버 재검사, 미정·엄격 실패 시 확정 거절, 수정 기록, `calc_runtime confirm` 연결). 세 길드 패킷 생성(확정 전).
- 이름 유출 사고 대응: 분류 모델 머리글 가림을 허용 목록으로, 모델에는 불투명 id. D82: 정지점 검토는 에이전트(`service.packet apply-review`). 세 길드 분류 확정, 사슬 검사 PASS.
- F4e: 추적 파일의 탭 이름에서 개인 이름 접두를 뺐다. 제우스 작업시트는 `name_contains`로 검토에 둔다. 계산 구조·기대 탭 이름은 `작업시트`, 화면 검사는 `합성 작업시트`. 검사 `test_repo_has_no_known_nickname_tabname`.
- D83(LangGraph·Anthropic API로 하네스 스크립트화), D84(공성은 보탐과 같은 공동 콘텐츠 분류), D85(세 갈래 분리). 갈래별 인계 문서 `goals/streams/`.

## 3차 갈래 A — 2026-11-27 — ax-agent에 LangGraph (D83)

- 갈래 A1(`feat/v3-a-langgraph`): `ax-agent/pipeline/` LangGraph 그래프. 아홉 노드가 기존 부품(F0·F1·F2a·F4·패킷·apply-review·verify)을 감싸고 노드마다 산출물 검사, 검사 실패 시 멈춤. 오류·불일치 종류표(`pipeline/issues.py`: 길드 적용 여부·문장·재시도). 에이전트 검토는 패킷 해시로 저장·재사용. `langgraph==1.2.24`, `anthropic==2.14.0` 고정(`requirements-agent.txt`). `service.packet.build_packet`이 앞 노드 결과를 받아 다시 계산하지 않는다. 세 실제 워크북이 한 번 실행으로 수동 확정과 같은 확정 해시에 닿았다(엄격 PASS, 사슬 PASS). 기계 버전은 올리지 않았다.
- 갈래 A2: Anthropic API 실행기(`--model api`, 스키마 강제 출력, 허용 어휘 관문, `model_usage_logs` 필드 기록, 오류는 `model_failed` 오류 줄). `split_label`이 괄호 뒤 가림 표시를 낱말로 읽던 결함을 고쳤다(첫 가림 결과는 같음). 실제 키 호출은 아직 없다.
- 갈래 A3: 정지점 에이전트 검토 모델(작업 단위 `agent_review`, 근거 = 가린 글·R1C1 모양·의존·돈 흐름, 서버 검증으로 거른 변경만 검토 파일). 히트2 실제 확인에서 모델은 다 가려진 항목을 미정으로 남겼다(확정 안 함). 세 길드 확정은 저장된 검토로 재현.
- 갈래 A4: 오류·불일치 관리. 재업로드(같은 바이트는 다시 적재 안 함, 구조가 같은 탭은 마지막 확정 결정 이어받기, 바뀐 탭만 검토), 서비스 입력 우선(`service_input_drift`, 시트는 이력). 종류표를 인계 문서에 두고 코드와 맞는지 테스트한다. `calc_runtime.cmd_set`에 저장 값 그대로 쓰기(`encoded`)를 더했다.
- 갈래 A5: 다른 양식 합성 세트 12종과 테스트(실패 없이 끝, 모르는 것은 미정, 불일치는 확정 안 함). 엔진 밖 함수가 나올 때 정답 사례 추가 절차를 인계 문서에 적었다.
- 갈래 A6: 작업 서버 뼈대 `ax-agent/jobserver/`(FastAPI `POST /jobs`·`GET /jobs/{id}`·`POST /recalc`, 서버 간 토큰, 업로드 폴더 안 참조만, 처리기, 재시도 한 번), 원격 표 제안 `ingest_tables.sql`(적용 안 함), `bin/ax-pipeline serve`. `fastapi==0.165.0`, `uvicorn==0.54.0` 고정. 배포하지 않았다.
- 갈래 A7–A10(D86–D90 채택): 모델에 탭 이름·머리글 원문 전송(가림 철회, 숫자 칸·데이터 줄은 안 보냄), 묶음 셋(길드원·참여 기록 / 은행 / 기타 = 길드관리 / 은행관리 / 기타메모)과 전수 조사 직후 1차 묶음·묶음별 병렬 분류, 자동 처리 2회 한도(검토는 피드백 재질문), 모델 프로필(haiku·sonnet-high·opus-low)과 `claude -p` 실행기의 노드별 스키마·노력, 총무 운영 안내서와 플랫폼 화면 예시. 임시 실행 위치는 Modal(min 준비).
- 갈래 A12–A15(D91 채택): 시트를 칸째 DB로 옮기지 않는다. 분류 전에는 계산 정의(구조)만 저장하고, 확정 뒤 서비스 계획(`service/calc_plan.py`, 산출물 `service_plan.json`)이 확정 기능이 쓰는 수식 묶음·그 위쪽, 그 수식이 읽는 입력, 그 결과만 골라 증명(저장할 줄만으로 다시 계산 = 엔진 = 시트 저장 값) 뒤 저장한다. 수식은 묶음당 규칙 한 줄(`calc_rules`). 서비스가 안 읽는 칸 수정은 `not_calc_input`. 엄격 관문은 확정 계산이 쓰는 묶음에만. 외부 함수 칸은 올린 때 값으로 고정한 입력 + 제공처 + 오류 줄 `external_value` + 안내서 문장. 없는 탭 참조는 작업 단위 `missing_tab`(규칙 후보 → 모델 선택)로 후보를 고르고 결과가 그대로일 때만 고친다. 엔진에 INDIRECT·OFFSET·이름 붙인 범위(정답 v5). 검사기와 정의가 한 번 계산을 같이 쓴다. 대화창 다음 할 일 문장의 "빈칸" 표현을 뺐다.
- 갈래 A11: 분류·검토 모델 비교(D89). Sonnet 5.5 높은 노력을 기본으로 두고, 돈 사슬 탭·블록 지시를 보강해 세 길드 확정 기록과의 돈 항목 일치를 109 → 197/282로 올렸다(개수는 `wiki/findings.md`).

## 3차 갈래 B — 2026-11-27 — 플랫폼 최종 기능·UX

- B1 공동 콘텐츠 보상(D84): 공성을 보탐과 같은 분류로 둔다. 보상 등록(이전 이름 보탐 기록)에 `보탐 | 공성` 선택(`content_kind`), 참여 기록·분배·승인 대기 줄에 글자 배지. 공성은 보탐과 같은 기록·초안·승인·원장 흐름과 같은 계산 경로이고 공성 전용 규칙을 만들지 않는다(계산 규칙은 D72·D80 그대로). SQL `schema/v07/023_content_kind.sql`(`events.content_kind`, `face_read` 재정의)은 저장소에만 두고 원격 적용하지 않았다. 스키마 검사는 공성 전용 규칙(`siege_source` 등)이 들어오면 실패한다. 테스트 `service.test_face_content_kind` 7개, JS 8개. 기계 버전은 올리지 않았다.
- B1c 참여 기록(D84 ②): 같은 탭이 총무·승인자에게 `명단 기록`(행사별 참석 이름, 총무 `명단 기록하기`), 구성원에게 `참여 내역`(기간·전체 누적 참여, 행사별 참석/미체크)이다. 보상 없는 참여는 0원 초안 없이 명단만 남긴다. 계약 `guild_raids`에 `attended_me`·`roster`(총무·승인자만)·`summary`. 테스트 `service.test_face_participation` 5개, JS 6개. B1b(새 기록 → 시트 기록 탭)는 ax-agent 완료 뒤로 미뤘다(min).
- B1d 명단 작성 중·확정과 신규 인원 승인: 명단은 작성 중일 때만 고치고(승인 전 초안 재계산) 확정 뒤 잠긴다. 승인은 확정된 명단의 분배만. 사진·직접 입력의 새 이름은 신규 인원 후보이고 총무 승인으로만 캐릭터가 된다. SQL `024_roster_states.sql`(원격 적용 안 함). B2 이후 SQL 번호를 하나씩 미루고 B6은 한 파일(`029`)로 합쳤다. 테스트 JS 6개, Python 4개, 스키마 검사 4개.
- B2 은행 마무리(F3, D76): `정산 내역`(주차·보탐/공성), `길드 보유금`, `개인 은행`(내 잔액·내역·출금 요청, 총무·승인자는 구성원별 잔액), 총무 `처리함`(출금 처리·거절, 아이템 전달·되돌리기, 마감할 경매), 승인자 `사후 확인`(출금·전달 확인, 시작 잔액 승인). 처리한 출금은 음수 원장 줄 하나이고 다른 승인자 확인 전 `미확인`. 주 경계는 `face/lib/games/calendar.js`(값 없음 → 월요일 00:00 KST, `패치 시각 미확인`). SQL `025_personal_bank.sql`(원격 적용 안 함). UI-17 흡수. 테스트 `service.test_face_bank` 14개, JS 11개, 스키마 검사 5개.
- 생성 문서와 CI: `python3 check/docgen.py --write|--check`가 코드에서 기능 지도(역할별 영역·탭, 경로·작업·역할, 테스트 목록), 유저 플로우(`sources/docs/flows.json`을 코드와 대조해 mermaid로), DB 아키텍처(`schema/v07` 최종 표·외래키·RLS·함수 권한·트리거, ER), 코드 트리(`sources/docs/tree-notes.json`)를 `sources/docs/generated/`에 만든다. CI `.github/workflows/docs.yml`(저장소 첫 CI)은 PR·작업 브랜치에서 어긋나면 실패, `main`에서는 다시 만들어 봇 커밋. AGENTS PR 확인 5번에 넣었다. 테스트 `check.test_docgen` 10개.
- 생성 문서 HTML 사이트와 최종 반영 규칙: `check/docsite.py`가 같은 데이터로 `sources/docs/generated/site/`(개요·기능 지도·유저 플로우·DB 아키텍처·코드 트리, mermaid 관계도·영역별 ER·흐름 그림과 표, 화면 토큰)를 만든다. 갈래가 손으로 쓴 `goals/streams/*.html` 설명 페이지는 개요가 자동으로 링크한다. 생성 폴더에 손으로 넣은 파일은 어긋남으로 잡고 `--write`가 지운다. 한 번 `--write`로 고정된다. CI는 통합 브랜치(`main`, `feat/v2-sheet-fidelity`)에 들어갈 때마다 다시 만들어 봇 커밋. AGENTS에 "최종 반영(병합·통합) 때 생성 문서" 절. 테스트 2개 추가(12개).
- 생성 문서 보기 개선(min 요청): 유저 플로우와 DB 아키텍처 맨 위에 "한눈에" mermaid 그림(흐름마다 역할이 넘어가는 줄, DB 영역 사이 참조 수). 코드 트리는 사람 기준 묶음(제품: face·service·schema/v07·bin / AX 에이전트: ax-agent·model-context·mcp·skills / 예시·합성 자료: fixtures·adapters·ax-agent 예시·옛 DB 초안 / 검사·CI / 문서: wiki 아래 sources, goals / 외부 연결 메모)으로 보인다. 실제 폴더는 옮기지 않았다(경로 잠금·Vercel 루트·다른 갈래 작업 때문). 묶음은 `tree-notes.json`의 `groups`, 어느 묶음에도 없거나 두 번 놓인 폴더는 실패. 테스트 15개.
- 실제 폴더 이동(min 지시 "실제 폴더 옮겨도 돼요"): 맨 위가 곧 묶음이다. `product/`(`face`, `service` → 패키지 `product.service`, `db/v07`·`db/prisma`·`db/supabase`, `bin`), `ax-agent/`(+ `feature-context` ← 옛 `model-context`, `mcp`, `skills/source-to-schema`), `examples/`(`adapters` → 패키지 `examples.adapters`, `ax-agent/fixtures·oracle·sessions`, `db/draft·review`, `mapping-proposal` ← 옛 `fixtures`), `check/`, `.github/`, `wiki/`(+ `sources`), `goals/`. 이동 지도와 검사는 `check/relayout.py`(`--map`, `--move`, `--rewrite`, `--check`): 글·코드의 옛 경로, 마크다운 상대 링크, Python `parents[N]`·`ROOT / "…"` 경로, 모듈 이름을 고친다. 기록 문서(이 파일, `wiki/decisions.md`, `wiki/findings.md`, 설계 원문, `goals/archive`·`reports`)는 쓴 때의 이름을 둔다. AGENTS에 `## 폴더` 절과 PR 확인 6번(옛 경로), CI에 `relayout --check`. 코드 트리는 묶음 규칙 대신 실제 트리(맨 위 순서 `order`, `deep` 폴더는 3단계까지). 테스트 `check.test_relayout` 9개, `check.test_docgen` 16개. Vercel 프로젝트 루트(`face` → `product/face`)는 병합 때 min이 바꾼다.
- 일단 마감(min): 여기까지 PR #22 초안에 두고, ax-agent 마무리 뒤 최종 QA·기능 점검. B3–B6·B1b는 그 뒤.
- 로컬 Postgres 확인(min 요청): 버리는 로컬 Postgres 17에 001–025를 순서대로 적용 성공. 원격 전용 SQL 테스트가 `GUILDOPS_V07_LOCAL_DSN`(localhost만)으로 로컬에서도 돈다. 기존 43개와 새 `product.service.test_v07_platform_remote` 5개(공성 저장, 명단 작성 중→확정·잠금·승인 전 확정 요구, 신규 인원 총무 결정, 시작 잔액→출금 요청·처리·사후 확인·개인 은행 읽기, 아이템 전달 거절) 통과. 고친 것: `025`가 없는 열 `memberships.character_id`로 내 캐릭터를 찾던 것을 `characters.owner_user_id`로(호출 때만 터지는 버그), `024` 명단 잠금 트리거를 AFTER로 바꿔 길드 넘는 참여가 여전히 외래키 위반으로 막힌다(기존 테스트). 입찰 벡터 테스트는 확정된 시드 명단에 참여를 더하기 전에 작성 중으로 돌린다. 면 데이터 층(`lib/data/postgres.js`)으로 보상 등록→명단 확정→승인·반영→출금→사후 확인→시작 잔액, `face_read` 계약 검사까지 로컬 DB에서 통과. 폴더 이동 뒤 남은 경로 두 곳도 고쳤다: `v07_apply.py`(여러 줄 import한 `ROOT`, 검사기도 잡도록), Supabase CLI `--workdir product/db`.
- `main` 병합(min 지시, 2026-11-27): PR #22를 기준 `main`으로 옮겨 병합(2차 #18 커밋 포함). Vercel 루트 `face` → `product/face`, main 미리보기 재배포. 원격 SQL 023–025는 적용하지 않았다.
- 세션 기록: 진행 기록을 `goals/streams/B-platform-final.md` 끝에 두고, `NEXT.md`의 갈래 A·C PR 기준 문장을 사실대로 고쳤다(아직 `feat/v2-sheet-fidelity`, min 결정).
- 갈래 A 인계 문서의 연결 계약에 B가 정의할 표 열(`ingest_files`, `ingest_jobs`, `ingest_issues`, `service_bindings`, `service_binding_items`)과 SQL 번호(B 023–029, A 030–039)를 적었다.

## 3차 갈래 A — 2026-11-28 — `main` 기준으로 맞추기

- PR #23(갈래 B 세션 기록, 문서만)을 `main`에 병합(min 승인). 이 브랜치에 `origin/main`을 merge commit으로 합쳤다(rebase 없음). 충돌 20개(내용 14, 위치 6)는 `main`의 폴더 구조·import 경로(`product.service`, `examples/ax-agent/oracle`)를 기준으로 A의 내용을 옮겨 풀었다. 옛 폴더에 새로 만든 파일(`cases_v5`·`google_oracle_v5`, `calc_plan.py`, `test_formula_references.py`, `formula/references.py`, `bin/ax-pipeline`)은 새 자리에 있다. A가 바꾼 파일 71개에 `check/relayout.py --rewrite`(36개 고침), `--check` PASS. `product/bin/ax-pipeline`의 저장소 뿌리를 두 단계 위로 고쳤다.
- 문서 맞춤: `NEXT.md` 기준일·결정 범위(D91까지)·Vercel root `product/face`·#20/#21 기준, `STATUS.md` 2차·B 병합 사실, 원격 DB 문장(2026-11-28 읽기 확인: `guildops_v07` 표 37개, `019`까지 적용, `022`–`025`·`calc_rules`·`ingest_jobs`·`ingest_issues` 없음, `020`·`021`은 번호만, `026`–`029`는 B3–B6 몫), `goals/streams/README.md` 규칙 2를 D86으로, 실행 위치 절을 D90(Modal, Vercel Hobby 300초)과 "로컬 serve 먼저"(제안)로, A 인계 문서 A5 "13종"(위 2026-11-27 줄의 "12종"은 그때 기록, 지금 `CASES`는 13개). 생성 문서 나무 설명에 `ax-agent/pipeline`·`ax-agent/jobserver`를 더했다.
- `product/face/package.json` `test`를 `node --test 'lib/**/*.test.*'`로(폴더 인자는 Node 24.22.3에서 "Cannot find module"). JS 164개 통과.
- 작업 서버 요약에 `definition_hash`·`packet_hash`를 넣었다(연결 계약에 있던 키). 테스트 2개 추가: 업로드 폴더 안 심볼릭 링크가 밖 파일을 가리키면 `workbook_unreadable`, `/recalc`도 토큰이 없거나 틀리면 401.
- 검증(개수만): 그래프 테스트 61 + 작업 서버 8, 서비스 1128(51 skip, main의 B 테스트 포함), JS 164, 구글 정답 v1–v5 실패 0, `check_pr_docs`·`check_mapping_proposal`·`check_v07_schema`·`relayout --check`·`docgen --check` PASS.
- 실제 세 워크북 `--model cache`: 합친 상태 그대로는 세 길드 모두 분류·검토·없는 탭 모델 캐시가 빗나간다(`model_failed …:cache_miss`, 제우스·로드나인 `needs_review`). 캐시 열쇠가 노드 팩을 그린 글의 해시인데, 폴더 이동이 팩 안 경로 글(`model-context/` → `ax-agent/feature-context/`, `service/` → `product/service/` 등, 분류 9줄·검토 6줄·없는 탭 6줄)을 바꿨기 때문이다. 이동 전 팩 글을 작업 폴더에만 잠시 되돌려 돌리면 세 길드 확정, 확정·정의 해시가 D91 실행과 같다(코드 동등). 팩은 곧바로 되돌렸다. 캐시를 다시 잇거나 모델을 다시 부르는 일은 `NEXT.md`의 다음 손이다.
- 로컬 작업 서버 시험(A17): 토큰 401, 세 작업 `confirmed`·해시 같음(제우스 293초), 업로드 폴더 밖 `workbook_unreadable`, `/recalc` 의존 1칸만 재계산·수식 칸 `not_input`. 결과는 `wiki/findings.md` 2026-11-28, 인계 문서 진행 표 A17.
- 모델 캐시 잇기(min 지시): 폴더 이동이 노드 팩의 경로 글만 바꾼 것을 기계로 확인한 뒤, 같은 보낼 내용의 옛 답을 새 열쇠로 복사(분류 9, 없는 탭 2, 옛 파일 유지, 로컬 `var/`만). `main` 코드로 `--model cache` 세 길드 확정, 해시가 D91과 같다. 모델 호출 없음.
- 실제 모델 새 호출 시험(A18, 2026-11-28): `--model local --profile sonnet-high`, 새 작업 폴더·빈 모델 캐시·빈 검토 저장소로 세 실제 워크북을 한 번씩. 세 길드 `confirmed`, 엄격·사슬 PASS, 오류 줄 0·3·2(`missing_tab_ref`만), 저장 입력 206·75,963·8,639와 증명 차이 0이 D91과 같다. 모델 호출 4·5·5번. 일회용 로컬 Postgres(001–025)에 넣고 다시 꺼낸 줄만으로 사슬 검사 PASS. 개수만 `wiki/findings.md` 2026-11-28.
- 서버에 올릴 모델 컨텍스트 목록·해시 `ax-agent/jobserver/context_manifest.json`과 검사 `python3 ax-agent/context_manifest.py --check`(`ax-agent/test_context_manifest.py`). 노드 팩 세 개만 담고 제품 기능 팩 나무는 섞이지 않는다.
- 고침: 모델 호출이 묶음마다 실패하면 재시도 수가 묶음끼리 더해져 운영 안내서 검사가 그래프를 `failed`로 멈추던 결함. 묶음별 최대값으로 바꿔 규칙 분류가 남는 `needs_review`가 된다(`test_every_bundle_failing_keeps_rule_classification_and_does_not_fail_the_run`). 인계 문서 진행 표의 노드 팩 경로 두 곳(`feature-context/work_units` → `model-context/work_units`)도 바로잡았다. 기계 버전·계약 JSON은 그대로다.
- 두 번째 시험(A19, 2026-11-28, min 답): 모델 호출이 모든 묶음에서 실패하면 규칙 분류가 다 정해도 확정하지 않고 `needs_review`(`classification_failed`, 오류 종류 20번째). 사람이 분류 단계만 다시 실행: `POST /jobs/{id}/rerun-classify`, `ax-pipeline rerun-classify`, `run --fresh-classify`(캐시 안 읽음, D88 그대로). 작업 서버 `ingest_jobs`에 `fresh_classify`·`rerun_of` 열(기존 파일은 열을 더함). B가 붙일 버튼 계약은 `NEXT.md`·인계 문서 연결 계약.
- 없는 탭 알림 겹침 제거(`dedupe_missing_tab_notice`): 책 전체 `found` 줄이 탭별 줄과 같은 칸을 세던 것.
- 서비스 계획: FALSE 체크박스가 1,000개 이상이면 그것을 뺀 줄로 다시 증명해 차이 0일 때만 저장에서 뺀다(`keep.false_flags_dropped`). 로드나인 저장 입력 75,963 → 12,262, 제우스·히트2는 그대로. 새 호출 히트2·로드나인 확정, 일회용 로컬 Postgres 왕복 PASS, 로컬 face 두 길드 54쪽 200. 개수만 `wiki/findings.md`. 발표 자료 `goals/streams/A-ax-agent-flow-deck.html`. 기계 버전·계약 JSON은 그대로.
- 히트2 분류 흔들림(A20, 2026-11-28): 분류 노드 팩 `ax-agent/model-context/work_units/feature_split.md`에 "자리의 뜻"·"결정 신호" 절을 더했다(제안, 채택 전). 새 호출 히트2에서 같은 모양 탭 11개 33항목이 6/6 원본 보기로 갔고(전엔 세 가지로 갈림), 로드나인·제우스 한 번씩 계산 표·증명 그대로 확정. 팩 글이 바뀌어 모델 캐시 열쇠와 `context_manifest.json`이 바뀌었다. 팩의 `### ` 줄은 렌더러가 파일 머리로 읽으므로 절 제목은 굵은 글씨로 쓴다. min 지시로 FALSE 줄임 유지(코드 그대로, D91 보충 후보). 개수만 `wiki/findings.md`.
- A21(2026-11-28, B3–B4 빈칸): `run.json`에 `origin`(`job`|`cli`)·`job_id`·`rerun_of`를 남기고(작업 서버 처리기가 작업 id를 넘기고 CLI는 `run --job-id`), 멈춘(`failed`) 실행도 `ingest_issues.json`·`operator_guide.json`을 쓴다(전엔 `handoff`까지 간 실행만). 길드 id가 안전한 폴더 이름이 아니면 쓰지 않는다. 계약(실행 폴더·파일·버튼 조건)은 인계 문서 연결 계약과 `NEXT.md`. 오류 종류 수 표기를 20종으로 맞췄다. 기계 버전·계약 JSON은 그대로.
- A22(2026-11-28, 제안·채택 전): 분류 노드 팩 자리를 "서비스가 그 정보를 어디에 쓰는가"로 다시 정의(지난 판매 기록 탭은 원본 보기, `attendance`와 `distribution` 구분). 길드 분배 정책 `distribution_policy`: `ax-agent/pipeline/policy.py`(확정된 분배 수식의 입력 칸 가중치 추출, 설명 글과 칸 값이 다르면 칸 값, 공성·포인트·세금 제외, 시트와 차이 0 증명, 시트 없는 길드 템플릿, 조정 검증·적용), 계약 `contracts/distribution-policy.v0.1.unapproved.json`(VERSION·매핑 계약은 그대로), 작업 서버 `GET /policy/{길드}`·`POST /policy/apply`, 오류 종류 `policy_unresolved`·`policy_text_conflict`(22종), `ax-pipeline example-run`·`preview`와 합성 화면 `goals/streams/screens/A-*.png`. 팩 글이 바뀌어 `context_manifest.json`이 바뀌었다. 개수만 `wiki/findings.md`.
- A23(2026-11-28, 제안·채택 전): 수식 안 숫자 lift(`product/service/calc_lift.py`, `POST /policy/lift`, 다른 승인자·재계산 차이 0, 재업로드 때 다시 적용), `calc_runtime.verify_rows`, 정책 비율 `group`(weights·factors), SQL `030_ingest_files_and_worker.sql`(원격 적용 안 함)과 `ax-agent/jobserver/pgstore.py`(`GUILDOPS_JOB_DB_DSN`), 원본 보기 탭을 길드관리 묶음에, 오류 종류 `sibling_slot_mismatch`(23종), 분류 팩에 참석 횟수 요약 표 문장(`context_manifest.json` 갱신). 개수만 `wiki/findings.md`. 기계 버전·계약은 그대로.
- `ax-pipeline example-run --model none`은 고정 합성 검토(돈 항목은 은행, 나머지는 원본 보기)로 확정까지 가서 `distribution_policy.json`을 쓴다. 작업 서버는 `GUILDOPS_PIPELINE_WORK_DIR=<out>/work`로 그 폴더를 읽는다(플랫폼 끝에서 끝 시험용).
- 실제 세 시트의 lift를 로컬 복사본에서 확인(개수·PASS/FAIL만): 히트2 3개·로드나인 11개·제우스 10개 모두 증명 차이 0, 끌어올린 뒤 조절 가능한 비율 0→3·0→11·2→12, 조절·되돌림 검사 PASS. 코드 변경 없음.

- 갈래 C1: 총무 AI 대화창 엔진 `face/features/operator-chat/engine/`. Python `redact_label`과 같은 가림(벡터 `check/gen_operator_chat_vectors.py`), 워크북 구조(불투명 id·가림 라벨·개수), 가짜 그래프(A 작업 서버와 같은 이벤트 모양), D84 묶음 제안, 미정 답·서버 검증 확정·검토 기록, 분류·검사 CSV, 모델 백엔드(Anthropic API 스트리밍·로컬 `claude -p` stream-json·가짜), 프롬프트 토큰 검사. `face` 테스트 스크립트가 `features/`도 돈다. 기계 버전은 올리지 않았다.
- 갈래 C2·C3: 총무 AI 대화창 라우트(`/g/[guild]/operator-chat/api/` 목록·읽기·SSE 턴·CSV, 총무·승인자만, 같은 출처, 스트림 전 거절, 동시 턴 `turn_busy`, 요청 끊김 = 멈춤)와 화면(Claude 앱 같은 대화, 단계·분류·정할 탭·확정·CSV 카드, 첨부 칩, 보내기/멈춤, 767px 이하 한 열·서랍). 총무에게는 실제 머리글·탭 이름, 모델에는 가린 것만. 합성 워크북 브라우저 확인 1280px·375px.
- 갈래 C4(일부): 실제 워크북 가림 검사(개수만). 대괄호 머리글의 `[[가림]]` 재분할 거절과 부분 문자열 오탐을 고쳤다(라벨은 토큰 단위 검사). 공용 zip 한도를 넘는 워크북은 `attachment_zip_limit`으로 거절(한도는 그대로).
- 갈래 C: min 지시로 대화창 읽기 한도를 늘렸다(`WORKBOOK_LIMITS`, 공용 함수에는 선택 인자만, 기본값 그대로). 실제 세 워크북 잘림 0·유출 0. 대화 모델을 Haiku(`claude-haiku-5-5`)로 바꾸고 Haiku에는 거절 fallback을 보내지 않는다. 가짜 그래프의 함수 추출이 `_xlfn.` 접두와 구글 `DUMMYFUNCTION` 감싸개를 함수로 읽던 오탐을 고쳤다.
