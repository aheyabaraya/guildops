# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다. 끝난 일은 여기 남기지 않는다(이력은 `CHANGELOG.md`, 갈래별 기록은 `goals/streams/*.md` 끝의 세션 노트).

기준일: 2026-12-03. 기계 버전은 `0.4.0`이다(2026-12-02). 매핑 계약은 `1.0.0`이고 2026-12-02 min이 승인했다(D106, 계약 파일 `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json`). 결정은 `wiki/decisions.md` D107까지다(D107 공개 샘플 길드 `/try`. D106 매핑 계약 1.0.0 승인. D100–D105 2026-12-02 min의 답: D100 시트 넣기는 총무만, D101 원본 보기 탭 제목 그대로, D102 전투력은 시트·사진은 대체, D103 비율은 시트 수식대로·조정은 서비스에서, D104 분배 세부는 길드 시트 단위, D105 몫은 게임 재화 1 단위·버림 나머지는 길드 잔여. D99는 경매 B11 갈래 몫. D98 초대로 구성원↔캐릭터 연결, D93 시트 이름은 명단 후보, D94 전투력 규칙, D95 분배 비율은 총무 혼자 적용, D96 구성원은 시트 표에서 자기 줄만, D97 제외한 시트 이름은 다음 업로드에서도 빠짐).
기준일: 2026-12-03. 기계 버전은 `0.4.0`이다(2026-12-02). 매핑 계약은 `1.0.0`이고 2026-12-02 min이 승인했다(D106, 계약 파일 `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json`). 결정은 `wiki/decisions.md` D108까지다(D108 시트 넣기는 구글 시트 링크로. D107 공개 샘플 길드 `/try`. D106 매핑 계약 1.0.0 승인. D100–D105 2026-12-02 min의 답: D100 시트 넣기는 총무만, D101 원본 보기 탭 제목 그대로, D102 전투력은 시트·사진은 대체, D103 비율은 시트 수식대로·조정은 서비스에서, D104 분배 세부는 길드 시트 단위, D105 몫은 게임 재화 1 단위·버림 나머지는 길드 잔여. D99는 경매 B11 갈래 몫. D98 초대로 구성원↔캐릭터 연결, D93 시트 이름은 명단 후보, D94 전투력 규칙, D95 분배 비율은 총무 혼자 적용, D96 구성원은 시트 표에서 자기 줄만, D97 제외한 시트 이름은 다음 업로드에서도 빠짐).
기준일: 2026-12-03. 기계 버전은 `0.4.0`이다(2026-12-02). 매핑 계약은 `1.0.0`이고 2026-12-02 min이 승인했다(D106, 계약 파일 `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json`). 결정은 `wiki/decisions.md` D110까지다(D110 UI/UX 정비안 §6 여덟 답: 테마는 시스템 설정을 따름, 나머지는 안대로. D109 AI 대화 진입 하나: 오른쪽 아래 고정 런처, 세션 역할이 총무 AI·승인자 AI·내 현황 AI를 고름. D108은 같은 날 다른 갈래 몫. D107 공개 샘플 길드 `/try`. D106 매핑 계약 1.0.0 승인. D100–D105 2026-12-02 min의 답: D100 시트 넣기는 총무만, D101 원본 보기 탭 제목 그대로, D102 전투력은 시트·사진은 대체, D103 비율은 시트 수식대로·조정은 서비스에서, D104 분배 세부는 길드 시트 단위, D105 몫은 게임 재화 1 단위·버림 나머지는 길드 잔여. D99는 경매 B11 갈래 몫. D98 초대로 구성원↔캐릭터 연결, D93 시트 이름은 명단 후보, D94 전투력 규칙, D95 분배 비율은 총무 혼자 적용, D96 구성원은 시트 표에서 자기 줄만, D97 제외한 시트 이름은 다음 업로드에서도 빠짐).

## 지금

목표: 각 길드의 시트 결과를 GuildOps에서 그대로 재현한다. ax-agent가 시트를 분석하고, 총무가 확인한 결과가 서비스(분배·원장·개인 은행)에 반영되며, 비율 같은 조정은 코드가 아니라 서비스 안에서 한다(D91, v0.7 D50–D60).

2026-12-02 기준(PR #75–#113 병합, 원격 브랜치는 `main` 하나): 원격 `ax-guildops`의 `guildops_v07`은 `001`–`066` 적용(표 60, 함수 137, RLS 없는 표 0). 매핑 계약 1.0.0 승인(D106). 배포 경로(Vercel 미리보기 `guildops-preview.vercel.app` 하나 → Modal 작업 서버 `serve`·`run_job` → Anthropic API · Supabase)에서 ax-agent가 돈다: 시트 분석(Sonnet 5.5), 총무 AI(Haiku), 스크린샷 읽기(Haiku, 작업 서버 경유 #108). 실제 제우스·히트2 시트로 7단계 통과, 제우스 첫 실행(모델 5호출) 가져감→확정 5분 8초 $0.85, 합성 길드로 B11·승인자 업로드 막힘·스샷·작은 화면 통과. 세션 노트 `goals/streams/QA-2026-12-02.md`.

## 다음 손

- **역할별 AI 대화(플랜 24, #137 병합·배포 2026-12-21).** Modal 작업 서버·Vercel 운영(`guildops-gray`)·미리보기 배포 뒤 운영 `/try`에서 구성원(3주 조회·욕설 거절)·승인자(승인 대기 초안)·총무(시트 없는 대화) 확인. 남은 손: 총무 시트 대화창의 역할 답이 약 40초로 느리다(조회 뒤 두 번째 모델 호출) — 줄일지 본다. CI `face / test`의 `test_server_binds_loopback_only`(러너 `lsof`)는 main에서도 실패 중.
- **시트 링크 같은 내용 다시 가져오기(ui-22, 이 PR).** 구글 xlsx 내보내기의 sharedStrings를 칸 순으로 정규화했다. 남은 손: 병합 뒤 감독이 Modal 작업 서버를 다시 배포한다(`POST /intake/sheet-link`). 확인: 합성 구글 시트를 바꾸지 않고 「다시 가져오기」→「바뀌지 않았어요」.
- **승인 카드 만든 사람 이름(ui-21, 이 PR).** `face_read` 총무·승인자 `pending_runs`에 `author_name`(그 길드에서 작성자가 주인인 캐릭터 이름, 여럿이면 이름 순 첫째). 카드는 이름 있으면 「…이/가 만듦」, 내가 만든 것은 「내가 만든 초안」, 없으면 「총무가 만듦」. 구성원 응답은 그대로 `staff` 없음. 남은 손: 병합 뒤 069 원격 적용 → Vercel. 운영 `/try`에서 승인자 할 일 카드의 만든 사람 이름, 구성원 응답에 초안 없음.
- **은행 금액 쉼표·시트 조각 카드(ui-20, 이 PR).** 은행 금액은 천 단위 쉼표, BoundSheets 카드는 어느 화면에도 없음, 분배·판매 머리에 「원본에서 보기」, 구성원 은행 D96 안내 한 줄. 남은 손: 병합·배포 뒤 운영 `/try`에서 총무 은행관리 › 길드 은행의 「41,950」 쉼표와 표 아래 시트 카드 없음을 1280·375px로 본다.
- **D110 UI 정비 1차 S-E 뒤(메뉴·초대).** 이 PR이 메뉴 「할 일」·「＋ 기록하기」와 명단 「초대」 시트를 넣었다. 남은 손: (a) S-B(`features/guild/view.js`)가 명단 머리에 `features/shell/InviteSheet.js`를 그리고 껍질의 임시 자리(`features/shell/view.js` 명단 위)를 지운다. 캐릭터 줄의 「연결 안 됨」 칩은 `selected`로 그 캐릭터를 고른 채 연다. (c) 초대 확인 화면에 길드·역할·캐릭터를 미리 쓰려면 초대를 쓰기 전 읽는 SQL 함수가 필요하다(지금은 들어간 뒤 첫 화면 한 줄). (d) `product.service.test_next_face`의 D108·D109 문구 기대 9개가 main에서부터 실패한다(뺀 문장 「이 줄로 물어요」「파일을 올리면 탭을 읽어요」 등). 이 PR은 껍질에 닿는 4개만 맞췄다.
- **D110 UI 정비 2차 S-F 뒤(할 일·보상 등록·입찰).** 남은 손: (a) 병합 뒤 운영 `/try`에서 총무·승인자·구성원으로 할 일·승인 카드·「＋ 기록하기 › 입찰 열기」를 1280·375px로 본다(샘플 길드에 승인 대기 초안이 있어야 승인 카드가 보인다, W2-J). (b) 만든 사람 이름은 ui-21(SQL 069)이 넣었다. 남은 것은 069 원격 적용 → Vercel. (c) 보상 등록 「보상 없이 참여만」은 아직 없다(아래 항목 그대로). (d) 할 일의 「접수 처리할 것」(시트 넣기 작업)은 넣지 않았다.
- **은행관리 두 탭(UI 정비 P1-3).** 탭 일곱 → 「내 은행」·「길드 은행」 + 칩, 검산 → 기타메모 › 검토(운영진만), 출금 폼 시트, 5줄 더 보기. 시트 결과 카드는 ui-20이 뺐다. 남은 손: (a) 개선안의 「전체」 칩·주 단위 묶음 머리(주 합계)는 칩마다 `face_read` 탭 하나를 읽는 지금 구조로는 여러 번 읽어야 해 넣지 않았다. (b) 구성원이 은행을 열면 먼저 내 은행을 보게 하는 기본값은 `test_next_face`의 은행 기대(구성원 `area=bank` → `#bank-table`) 여러 곳과 묶여 있어 길드 은행 › 분배로 두었다. (c) 시트 넣기 안내의 「은행관리 › 검산」 링크(`lib/jobs/actions.js` `SCREEN_TAB`, `lib/binding/blocks.js`)는 기타메모로 열리지만 글은 옛 이름이고, 다른 은행 화면 이름(정산 내역·개인 은행)도 옛 탭 이름이다(시트 넣기 갈래 W2-I 파일). 병합·배포 뒤 운영 `/try`에서 세 역할 데스크톱·375px로 본다.
- **샘플 길드 배너·승인 대기 초안(P1-7, 이 PR).** 병합·Vercel 배포 뒤 감독 세션이 운영 시드를 다시 돌린다(`GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`을 셸에 두고 `product/bin/guildops-showcase-seed https://guildops-gray.vercel.app`, 12단계 `pending draft … pending=1`). 그다음 운영 `/try`에서 세 역할로 띠(375px 한 줄)·첫 안내·닫기 유지, 승인자 할 일 배지 1과 승인 대기 「합성 보스 C」를 본다. `app/globals.css`의 옛 `.showcase-banner`·`.showcase-switch` 규칙은 이제 쓰이지 않는다(S-A 쪽 정리 때 지움, `.showcase-role`은 `/try`가 씀). 로컬 스택에서만: 초기화 없는 `--dry-run` 재실행은 3단계(명단 후보가 이미 있음)에서 멈추고, 스크린샷 `fake` 백엔드는 Postgres 사용 기록 쓰기에서 500(`off`로 돌림) — 운영 경로와 무관, 고치지 않음.
- **D110 UI 정비 1차 S-E 뒤(메뉴·초대).** 이 PR이 메뉴 「할 일」·「＋ 기록하기」와 명단 「초대」 시트를 넣었다. 남은 손: (a) S-B(`features/guild/view.js`)가 명단 머리에 `features/shell/InviteSheet.js`를 그리고 껍질의 임시 자리(`features/shell/view.js` 명단 위)를 지운다. 캐릭터 줄의 「연결 안 됨」 칩은 `selected`로 그 캐릭터를 고른 채 연다. (b) 2차 S-F가 할 일 화면 내용(카드 목록·승인 카드)을 만든다. 지금 할 일은 옛 처리함·반영 대기 화면이다. (c) 초대 확인 화면에 길드·역할·캐릭터를 미리 쓰려면 초대를 쓰기 전 읽는 SQL 함수가 필요하다(지금은 들어간 뒤 첫 화면 한 줄). (d) `product.service.test_next_face`의 D108·D109 문구 기대 9개가 main에서부터 실패한다(뺀 문장 「이 줄로 물어요」「파일을 올리면 탭을 읽어요」 등). 이 PR은 껍질에 닿는 4개만 맞췄다.
- **분배 방식 화면·원본 장비 점수 칸(ui-16, PR 병합 전).** P1-4와 원본 보기 빈 장비 점수 칸을 고쳤다. 남은 손: 병합·배포 뒤 운영 `/try`에서 원본 보기 길드원 C열 값과 분배 방식 미리보기(전투력이 있는 샘플 길드)를 1280·375px로 본다. 픽스처의 명단 읽기는 전투력을 `null`로 주어(SQL은 값을 줌) 로컬 픽스처에서는 전투력 방식 미리보기가 「전투력 기록이 없는 사람이 있어요」다.
- **내 현황 데스크톱 격자(ui-13, 이 PR).** S-C 뒤 카드 경계를 맞추고 내역·아이템을 5줄+「더 보기」로 바꿨다. 남은 손: 병합 뒤 운영 `/try`에서 1280·1024·900·375px로 같은 줄 카드 위·아래 경계를 본다. #121의 `formatNumber`·`formatSigned`로 `features/home/ledger.js`의 `won`·`signedWon`을 바꾸는 일은 그대로다. 줄의 승인자 이름은 구성원이 읽는 응답에 없어 SQL 읽기를 더해야 한다(개선안은 SQL 범위 밖이라 min이 정함). `product/service/test_next_face.py`의 낡은 내 현황·D109 기대를 정리하는 일도 남음.
- **면 시험 CI(ui-19, 이 PR).** `.github/workflows/face.yml`이 PR마다 면 `npm test`와 `product.service.test_next_face`를 돌린다. 병합 뒤 첫 실행 시간(빌드 포함)을 보고, `face / test`를 필수 검사로 걸지는 min이 정한다(`docs / check`와 같이). 웨이브 2 화면 PR은 이 스위트의 자기 화면 시험을 같은 PR에서 맞춘다(옛 `#my-chips`·`#my-raids`·`#chat-panel`은 없다, 내 현황은 `#my-home`).
- **D110 UI 정비 1차 S-E 뒤(메뉴·초대).** 이 PR이 메뉴 「할 일」·「＋ 기록하기」와 명단 「초대」 시트를 넣었다. 남은 손: (a) S-B(`features/guild/view.js`)가 명단 머리에 `features/shell/InviteSheet.js`를 그리고 껍질의 임시 자리(`features/shell/view.js` 명단 위)를 지운다. 캐릭터 줄의 「연결 안 됨」 칩은 `selected`로 그 캐릭터를 고른 채 연다. (b) 2차 S-F가 할 일 화면 내용(카드 목록·승인 카드)을 만든다. 지금 할 일은 옛 처리함·반영 대기 화면이다. (c) 초대 확인 화면에 길드·역할·캐릭터를 미리 쓰려면 초대를 쓰기 전 읽는 SQL 함수가 필요하다(지금은 들어간 뒤 첫 화면 한 줄).
- **내 현황 데스크톱 격자(ui-13, 이 PR).** S-C 뒤 카드 경계를 맞추고 내역·아이템을 5줄+「더 보기」로 바꿨다. 남은 손: 병합 뒤 운영 `/try`에서 1280·1024·900·375px로 같은 줄 카드 위·아래 경계를 본다. #121의 `formatNumber`·`formatSigned`로 `features/home/ledger.js`의 `won`·`signedWon`을 바꾸는 일은 그대로다. 줄의 승인자 이름은 구성원이 읽는 응답에 없어 SQL 읽기를 더해야 한다(개선안은 SQL 범위 밖이라 min이 정함).
- **D110 UI 정비 1차 S-E 뒤(메뉴·초대).** 이 PR이 메뉴 「할 일」·「＋ 기록하기」와 명단 「초대」 시트를 넣었다. 남은 손: (a) S-B(`features/guild/view.js`)가 명단 머리에 `features/shell/InviteSheet.js`를 그리고 껍질의 임시 자리(`features/shell/view.js` 명단 위)를 지운다. 캐릭터 줄의 「연결 안 됨」 칩은 `selected`로 그 캐릭터를 고른 채 연다. (b) 2차 S-F가 할 일 화면 내용(카드 목록·승인 카드)을 만든다. 지금 할 일은 옛 처리함·반영 대기 화면이다. (c) 초대 확인 화면에 길드·역할·캐릭터를 미리 쓰려면 초대를 쓰기 전 읽는 SQL 함수가 필요하다(지금은 들어간 뒤 첫 화면 한 줄). (d) `product.service.test_next_face`의 D108·D109 문구 기대 9개가 main에서부터 실패한다(뺀 문장 「이 줄로 물어요」「파일을 올리면 탭을 읽어요」 등). 이 PR은 껍질에 닿는 4개만 맞췄다.
- **시트 넣기 화면(ui-17, D110 P1-6·P2-4, 이 PR).** 지금 쓰는 시트 카드, 네 단계 한 번에 하나, 기술 정보는 「기록」 접힘, 알아 둘 것 문장, 경과 초·skeleton. 남은 손: 병합 뒤 운영에서 합성 구글 시트 링크로 「지금 쓰는 시트」 카드와 대기→도는 중→확정 단계 이동을 1280·375px로 본다(로컬 픽스처에는 068 링크 읽기가 없어 카드는 렌더 시험으로만 봤다). `product/service/test_next_face.py`의 intake 함수 넷(`calc-used` 묶음 제목·`#jobs-open` 등 옛 id)은 W2-K가 새 id(`intake-todo`·`intake-notes`·`intake-record`)로 맞춘다.
- **내 현황 데스크톱 격자(ui-13, 이 PR).** S-C 뒤 카드 경계를 맞추고 내역·아이템을 5줄+「더 보기」로 바꿨다. 남은 손: 병합 뒤 운영 `/try`에서 1280·1024·900·375px로 같은 줄 카드 위·아래 경계를 본다. #121의 `formatNumber`·`formatSigned`로 `features/home/ledger.js`의 `won`·`signedWon`을 바꾸는 일은 그대로다. 줄의 승인자 이름은 구성원이 읽는 응답에 없어 SQL 읽기를 더해야 한다(개선안은 SQL 범위 밖이라 min이 정함). `product/service/test_next_face.py`의 낡은 내 현황·D109 기대를 정리하는 일도 남음.
- **UI/UX 최종 정비(2026-12-03 개선안, 채택 전).** `goals/ui-ux-redesign-2026-12-03.md` §6의 질문 8개에 min이 답하면 §5의 P0(S-A 밝은 테마·토큰 → S-B 원본 보기 격자·조각 카드 제거, S-C 내 현황, S-D 경매 카드, S-E 초대 자리)부터 세션별로 구현한다. S-C 내 현황(P0-4)은 PR로 올라감(병합 전). 시트 넣기(P1-6)는 L1(Google 시트 링크 접수) 병합 뒤, 「이 줄로 물어요」 대체는 L2(AI 모달 하나) 병합 뒤. 보는 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`.
- **보상 등록의 「보상 없이 참여만」(P1-5).** 생기면 참여 기록 맨 아래 「보상 없이 참여만 기록」 접힘(`features/guild/participation.js` `RosterForm`)을 지운다.
- **원본 보기 줄 번호 어림.** SQL이 빈 줄을 버려 범위 줄 수와 받은 줄 수가 다른 블록은 줄 번호가 어림이다(격자 위 한 줄로 알림). 정확히 하려면 `binding_screen_read`가 줄 번호를 같이 보내야 한다(새 SQL, 계약 v2 밖 필드) — 필요해지면 min에게.
- **UI/UX 최종 정비(2026-12-03 개선안, 채택 전).** `goals/ui-ux-redesign-2026-12-03.md` §6의 질문 8개에 min이 답하면 §5의 P0(S-A 밝은 테마·토큰 → S-B 원본 보기 격자·조각 카드 제거, S-C 내 현황, S-D 경매 카드, S-E 초대 자리)부터 세션별로 구현한다. 시트 넣기(P1-6)는 L1(Google 시트 링크 접수) 병합 뒤, 「이 줄로 물어요」 대체는 L2(AI 모달 하나) 병합 뒤. 보는 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`.
  - P0-5(S-D 경매 카드)는 PR로 올라왔다(병합 전, 면만). 병합·배포 뒤 운영 `/try`에서 총무·구성원으로 B11 마감 카드(결과 한 문장·건너뜀 문장, 추첨 칸 없음, 「⋯」 안 정정)를 데스크톱·375px로 확인한다.
- **UI/UX 최종 정비(2026-12-03, D110 채택).** min이 §6에 답했다(테마는 시스템 설정, 나머지는 안대로). §5 P0을 세션별로 구현 중이다: S-A 테마·토큰·글꼴·숫자 쉼표(P0-1·P2-6, 브랜치 `claude/recursing-wu-acc20f`, 병합 전), S-B 원본 보기 격자·조각 카드 제거, S-C 내 현황, S-D 경매 카드, S-E 초대 자리. 다른 세션은 `goals/ui-ux-redesign-2026-12-03.md` §4.5 토큰 이름만 쓰고, 숫자는 `formatNumber`로 옮긴다. 시트 넣기(P1-6)는 L1(Google 시트 링크 접수) 병합 뒤, 「이 줄로 물어요」 대체는 L2(AI 모달 하나) 병합 뒤. 보는 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`.
0. **승인 카드 만든 사람 이름(ui-21, 이 PR 병합 뒤 감독 세션).** SQL 069 원격 적용(068 뒤) → Vercel 운영·미리보기 배포. 승인자 할 일 카드가 작성자 캐릭터 이름(합성 시드는 `synthetic-zeus-bravo`)을 보이고, 구성원 응답에 `pending_runs`가 없는지.
0. **시트 넣기 구글 시트 링크 열기(D108, 이 PR 병합 뒤 감독 세션).** SQL 068 원격 적용(052·063·064 뒤) → Modal 작업 서버 배포(`POST /intake/sheet-link`) → Vercel 운영·미리보기 배포. 확인: 합성 시트를 「링크가 있는 사람 보기」로 공유하고 총무로 붙여 넣기 → 접수 작업이 돌고 확정, 「다시 가져오기」 → 「바뀌지 않았어요」, 공유를 끄고 다시 → 공유 안내, 375px. min이 링크만 받기로 하면 패널의 「파일로 올리기」 접힌 칸을 지우는 한 줄 후속.
0. **공개 샘플 길드 열기(D107, 이 PR 병합 뒤 감독 세션).** SQL 067 원격 적용 → Modal 작업 서버 배포(`POST /showcase/reset`) → Vercel 운영·미리보기 배포 → `GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`을 셸에 두고 `product/bin/guildops-showcase-seed https://guildops-gray.vercel.app` → 운영 `/try`에서 세 역할 375px 확인. 시드가 시트 확정에서 멈추면(`needs_review`) 그 결과를 보고 다시 돌린다(초기화가 먼저라 되풀이해도 된다).
0b. **D109 AI 대화창 배포 확인.** 이 PR 병합·배포 뒤 운영 `/try`에서 세 역할로 오른쪽 아래 런처 → 창(375px 아래 시트, 데스크톱 오른쪽 아래), 구성원 질문 「내 은행 잔액은?」이 자기 숫자로 답하는지, 총무 AI가 그대로 도는지 본다. `goals/ui-ux-2026-12-03.md` 목록을 샘플 길드로 한 번 더 훑는다.
1. **운영 배포 열기.** 지금은 미리보기만 있다(운영 주소는 내려 둠). 열 때 Vercel 운영 환경의 `GUILDOPS_SCREENSHOT_BACKEND=off`를 지운다(미리보기에는 없음 — 작업 서버 경로가 기본). 운영 별칭·도메인, 운영 DB 연결은 미리보기와 같은 `ax-guildops`인지 정한다.
2. **구성원이 자기 화면에서 입찰하는 것.** 2026-12-02 B11 시험은 입찰 둘을 총무 권한으로 넣었다(직접 입력 보상에 아이템 칸이 없고, 확정 명단은 `roster_confirmed`로 잠김, D98로 같은 캐릭터 재로그인 불가). 사진 보상(아이템 있음) → 구성원 둘이 각자 화면에서 입찰 → 마감을 한 번 걷는다. 직접 입력 보상에 아이템 칸을 둘지도 같이 본다.
3. **작업 쓰기 가드의 남은 창.** #112: 뒤 검사와 commit 사이 초 단위 창이 남아 있다(`wiki/findings.md`).
4. **열 전체 읽기 수식.** #110으로 범위 노드가 됐다. 실제 제우스 시트에서 implement 48.6초·judge_result 42.2초가 남은 큰 시간이다.

## min이 정할 것

- **총무 겸 승인자(플랜 25, 2026-12-14 제안, 코드 없음).** 승인자가 없는 길드는 돈 반영이 영원히 대기한다. `goals/plans/25-operator-can-approve.md`의 (C) 사람 단위 권한 `memberships.can_approve`(총무에게 승인 권한을 함께, 그 사람은 자기 초안 반영도 허용, 기본 없음, 관리자만 줌, 자기 반영은 감사·구성원 표시)를 채택할지, (A) 대리 승인을 먼저 할지, 켤 수 있는 사람과 표시 문구를 정한다. 채택 전에는 D16·AGENTS 잠금 그대로.

- 역할별 AI 대화 D111(`wiki/findings.md` 2026-12-19): 세 역할 모두 모델, 조회 결과로 그 사람이 화면에서 보는 숫자(금액 포함)를 모델에 넘김, 하루 질문 구성원 10·승인자 20·총무 30 — 「채택」하면 decisions에 올린다. 사용 기록 feature를 따로 나눌지(새 SQL).
- UI/UX 목록(D109 PR, `goals/ui-ux-2026-12-03.md`의 「min에게 남기는 제안」): 총무 머리 줄의 `총무` 두 번, 401 화면의 데모 길드 문장, 은행관리 판매·입찰 탭, 분배 비율 설명 줄 접기, 구성원 대화를 모델로 넓힐지. 고를 것만 골라 주면 한 PR로 고친다.

- 샘플 길드 한도(D107): IP별 하루 20 세션, 하루 500 세션, 시트 분석 5회(1MB), 총무 AI 40회, 스크린샷 10회가 기본값이다(환경 변수 `GUILDOPS_SHOWCASE_*`). 실제 방문 뒤 정한다. 샘플 길드를 매일 자동으로 초기화할지(지금은 시드를 다시 돌릴 때만).
- 구성원 명단: 2026-12-02 감독 세션 전달로 min이 명단은 길드원 전원을 그대로 보이기로 했다(061은 명단을 거르지 않음). `wiki/decisions.md`에는 아직 올리지 않았다 — 채택 문장으로 올릴지.
- D96 이름 비교: 앞뒤 공백을 떼고 정확히 비교한다(#97, 비슷한 이름은 아님). D96 문구는 "공백 다듬기 없음"이었다 — 이대로 둘지.


모두 제안이고 `wiki/decisions.md` 채택 전이다. 채택하면 decisions에 올리고 해당 코드·문서를 같은 PR에서 맞춘다.

- 분배: 기록에 없는 구성원(부재)의 몫 규칙(품목 판매 금액·히트2 `1/N`의 N은 D104로 길드 시트를 따른다).
- 되짚기: 계산식 `trunc(합계 × (1 − 뗄 비율) ÷ 점수 합)`과 뗄 비율, "기록 = 그 주 이벤트 전체(기록에 없는 줄은 0)"를 운영 규칙으로 올릴지.
- ax-agent: FALSE 체크박스 줄임을 D91 보충으로 채택할지, 히트2처럼 새 호출마다 흔들리는 분류를 규칙으로 고정할지, 운영 이미지에서 `psql` 대신 고정 버전 드라이버(psycopg)를 쓸지.
- 총무 대화창: 플랫폼 `시트 넣기`도 대화창 읽기 한도로 올릴지(지금 옛 한도라 가장 큰 실제 워크북을 못 읽는다), 대기열로 보내는 첨부는 038 한도 10MB라 대화창 20MB보다 작다(올릴지), 허용 어휘(`triage_vocab`)에 "기록" 같은 흔한 운영 단어를 더할지(지금은 총무 글에서 `[가림]`이 된다, `wiki/findings.md` 2026-11-30). 플랜 22의 질문 다섯은 D92로 정했다.
- 되풀이 창(G2 제안): 같은 경매·출금 요청 60초, 보상 폼 키 10분. 같은 아이템을 1분 안에 따로 두 번 열어야 하는 경우가 있으면 개수(qty)로 열거나 1분 뒤에 연다.
- 사진 정리 크론: 만료 사진은 읽기에서 항상 거절되고 다음 저장 때 지워지지만, 업로드가 없으면 실제 삭제가 늦어진다. `vercel.json`의 `crons`와 `CRON_SECRET`으로 `/api/purge-images`를 돌릴지(D70).
- 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지. 지금은 AI 후보로 고치되 결과가 그대로일 때만 쓴다.
- 기타: 세 게임 주간 초기화 요일·시각(`product/face/lib/games/calendar.js`, 지금 월요일 00:00 KST 가정), 게임 프로필 세 개 실제 대조(`goals/plans/R02-verify-game-profiles.md`), `docs / check`를 필수 검사로 걸지와 Actions 봇 푸시 허용.
- 배포본 스샷 읽기는 Vercel이 아니라 작업 서버가 키를 쓴다(2026-12-02 브랜치, SQL 065). 길드마다 분당 20장·하루 200만 토큰 한도(`GUILDOPS_SCREENSHOT_PER_MINUTE`·`GUILDOPS_SCREENSHOT_DAILY_TOKENS`)가 맞는지 실제 사용 뒤 정한다.

## 작은 남은 일

- **DB 점검(2026-12-21, 읽기만).** 운영 `ax-guildops`: 오류·잠금 대기·긴 쿼리 0, RLS 없는 표 0, `search_path` 없는 함수 0, `anon`은 스키마 사용 권한 없음, 19MB. 남은 것: (a) 외래키 52개에 인덱스 없음 — 지금은 느린 곳이 없어 두고, 데이터가 커지거나 화면이 느려지면 `face_read`가 자주 조인하는 것만 골라 새 SQL로 단다. (b) 옛 `redeem_invite(bytea)`(005)는 `on conflict (user_id, …)`가 반환 열 `user_id`와 겹쳐 부르면 42702로 실패한다. 019 `redeem_invite_create_session`이 대신하고 면은 부르지 않는다(`lib/data/postgres.test.mjs`). 다음 SQL에서 지운다(`drop function guildops_v07.redeem_invite(bytea)`). (c) `db lint`의 `close_auction` `_pool` 없음은 함수 안 임시 표라 오탐. 나머지 경고는 text→배열 대입·`v_i` 겹침·안 쓰는 변수(동작 영향 없음). `db lint`는 `product/bin/guildops-supabase db lint --remote --workdir product/db --schema guildops_v07 --level warning`.
- **운영 규칙: 작업은 면이 보낸 작업 서버에서만 돈다(SQL 044, #63, 2026-11-30 원격 적용·확인).** 로컬 `guildops-remote-run`의 면과 작업 서버는 `GUILDOPS_JOB_RUNNER=local`이라 작업이 `local`로 쌓이고 Modal은 가져가지 않는다. Vercel 면이 쌓은 작업은 `modal`. 접수 작업 패널의 "작업 서버: 보낸 곳 · 돌린 곳"으로 확인한다. 로컬 면을 Modal 주소에 붙일 때는 `GUILDOPS_JOB_RUNNER=modal`을 같이 넣는다. 작업 서버 경로로 들어온 시트는 `sheet_tabs`를 채우지 않아 `길드관리 › 원본 보기`가 비어 있다(예전 Node 읽기 경로를 지울지와 같이 정한다).
- `next dev`로 화면을 열면 `face_read` 계약 검증(`lib/data/validate.js`)이 `fileURLToPath(new URL(...))`에서 500이다(웹팩이 URL을 객체로 바꿈). `GUILDOPS_FACE_VALIDATE=0`으로 우회한다. 운영(`next start`)은 검증이 꺼져 있어 영향 없다.
- 입찰 화면의 규칙 거절 화면, 전투력·클래스 우선 경매, 구성원 세션은 얼굴 Postgres·fixture 비교 시드에 아직 없다(`goals/streams/face-parity-fixture-postgres-2026-11-28.md` 끝 절).
- `product/service/record_calc.py make-demo`는 이제 어떤 면 시험도 쓰지 않는다(2026-12-02 064 PR). 지울지 본다.
- 구성원 화면 fixture의 정산 내역·홈 줄(`HISTORY`·`SPLITS`·`BANK_LINES`)은 아직 고정 줄이다. 숫자(내 은행·몫·보유금·잔여·기간 확정 분배)만 원장을 읽는다. 이번 세션에 반영한 분배는 숫자를 움직이지만 줄로는 나오지 않는다.
- 히트2 명단 탭이 새 모델 호출에서 가끔 원본 보기로 간다(2번 중 1번, `wiki/findings.md`).
- UI-11 반응형·회귀, UI-12 인계(`goals/ui-redesign-master.md`).

## 백로그

Discord 로그인·멤버십(세션 표 provider `discord`), 신생 길드 템플릿(`goals/memo-new-guild-template.md`, GuildOps 마무리 뒤).

## PR 확인

마무리할 때 같은 변경에서 맞춘다.

```sh
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```

`NEXT.md`, `STATUS.md`, `wiki/decisions.md`를 이 PR 기준으로 확인하고, `VERSION`과 계약 JSON이 같은지 본다.

## 작업 순서

1. `AGENTS.md`, `wiki/INDEX.md`, 기획·설계 현재본(`wiki/sources/vision/PURPOSE.md`, `wiki/sources/docs/DASHBOARD_SPEC.md`, `wiki/sources/docs/SHEET_MERGE.md`, `goals/v0.7-direction.md`), 이 파일, `STATUS.md`를 읽는다.
2. 손댈 계약, 모델 컨텍스트, 스킬을 읽는다.
3. `examples/db/draft/schema.sql`과 `examples/adapters/`는 로컬 초안이다. min 승인 없이 확정본으로 바꾸지 않는다.
4. 게임별 동작은 `examples/adapters/zeus`, `examples/adapters/lordsnine`, `examples/adapters/hit2`에 둔다. 데이터베이스는 하나다.
5. 금액 계산은 `product/service/pipeline.py`의 균등 분배만 새 이벤트에 쓴다. 매핑 제안은 금액을 승인하지 않는다.
6. `wiki/sources/docs/SERVICE_GAPS.md`의 항목은 그 항목을 구현하는 변경에서만 닫는다. 로컬 화면과 테스트 세션은 그 격차를 닫지 않는다.
7. 문서만 바뀌어도 `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md`, `wiki/versions.md`를 같은 변경에서 고친다.

## 외부 연결

토큰, 연결 문자열, 서비스 롤 키는 이 저장소에 없다.

| 서비스 | 확인 | 다음 사람이 할 일 |
| --- | --- | --- |
| GitHub | 원격은 비공개 `https://github.com/aheyabaraya/guildops` | 제품 코드를 올리기 전에 이 파일의 순서를 따른다. |
| Supabase | 조직 `guildops`, 프로젝트 `ax-guildops`. `public` 표 26개. v0.7 스키마 `guildops_v07` 표 54개·함수 87개, `001`–`037` 적용(2026-11-29, 로컬 적용본과 같음, RLS 없는 표 0개). `serve --remote`가 `public`을 읽고 쓴다. | 링크 상태를 `product/db/supabase/.temp`로 옮긴다(min). Discord 멤버십 RLS는 백로그. 토큰은 저장소와 채팅에 붙이지 않는다. |
| Discord | 연결하지 않았다. | 백로그. 로그인과 봇은 사람 승인 뒤에 별도 플랜으로 연다. |
| Vercel | 프로젝트 `guildops`(root `product/face`, `sin1`). 운영 주소는 내렸고 미리보기만. | 환경변수 `GUILDOPS_DATABASE_URL`(wire 스크립트), `GUILDOPS_SCREENSHOT_BACKEND=off`, `GUILDOPS_FACE_LIVE=0`. 작업 서버 배포 뒤 `GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`. 사진 정리 크론을 쓰면 `CRON_SECRET`과 `vercel.json`의 `crons`(min 확정 뒤). |
| Modal | CLI 1.6.4 설치·로그인(min, 2026-11-30). 설정과 진입점은 저장소에 있다. | min: `product/bin/guildops-modal checklist`. Secret `guildops-ax-agent`는 `product/bin/guildops-wire-worker`가 넣는다(지금은 `--skip-model-key`로 키 두 개, 배포는 `deploy --no-model`). |

## 아직 하지 않는 일

실제 XLSX 셀·스크린샷의 저장소 적재, Discord OAuth, 봇, 공식 게임 API 클라이언트, 시세 크롤링, 다른 Supabase 프로젝트 생성, 측정값 발표. 로고와 토스 SDK는 가져오지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
