# 갈래 B · guildops 플랫폼 최종 기능·UX 마감

브랜치 `feat/v3-b-platform`, worktree `../guildops-wt-b-platform`. 먼저 `goals/streams/README.md`(공통 규칙)를 읽는다. 화면은 지금 Vercel 미리보기의 UI/UX를 **그대로** 쓰고(레이아웃 고정, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`), 길드별 차이는 데이터로만(§5.3).

## 할 일 (우선순위순)
1. **공통 기준 세 묶음(D84)**: ① 공동 콘텐츠 보상 등록·분배 — **보탐과 공성을 같은 분류** ② 참여 기록 ③ 길드 은행 자산 + 기타. 화면·데이터 이름을 이 구조로 정리. **공성 추가**: 보탐과 같은 기록·보상 등록·분배 흐름(단계형 입력, 분배 초안, 작성자≠승인자, 원장 반영은 승인 뒤). 공성 분배 기준은 길드 계산 정의(시트 기준 그대로, D72)를 따르고, 시트가 없으면 기본값.
2. **은행 마무리(F3, D76)**: 정산 내역(주차·보탐/공성 구분), 길드 보유금, **개인 은행**(구성원별 잔액·내역). 구성원 **출금 요청**(금액, 받을 캐릭터, 잔액 초과 거절) → 총무 **처리함**(게임 안에서 준 뒤 `처리함` → 개인 은행 차감 원장 거래) → 다른 승인자 사후 확인(확인 전 `미확인`). 아이템 전달도 같은 처리함. 주 경계는 게임 프로필 `weekly_reset`(없으면 `미확인`). 시트의 기존 잔액을 시작 잔액으로 옮기는 경로(작성자≠승인자). 보류 플랜 `goals/plans/ui-17-operator-tasks.md` 흡수.
3. **시트 계산 결과 연결(길드원 투명성)**: 확정된 분류(`service_binding`)와 계산 결과(`calc_results`)를 고정 화면 자리에 데이터로 그린다 — 살림 항목은 그 자리, 조합 기능(분배·참여 집계·포인트·개인 은행 등)은 그 기능 화면. 길드원은 승인된 결과와 근거, **누적 기록**(기간 1일/7일/1달 + 전체 누적)을 본다. 적용 불가 탭은 원본 보기만. 테스트 `test_binding_renders_with_fixed_layout`.
4. **오류·불일치 관리 화면(총무)**: A가 내는 `ingest_issues`(틀린 칸, 계산 거절, 없는 탭, 미정, 적용 불가 탭, 재업로드 차이, 서비스 입력과 시트의 어긋남)를 총무 영역에 보이고, 항목별로 할 수 있는 일(재업로드, 원본 보기 유지, 기본값 사용 등)을 둔다. 값·이름은 권한 있는 화면에만.
5. **작업 서버 연결 쪽(Next)**: 업로드 → `ingest_jobs`에 넣기, 진행 상태 표시, 결과 읽기(D68). 지금 `시트 넣기`의 1차 JS 분류기는 그래프 결과가 들어오면 대체(그 전까지는 그대로).
6. **CSV 내보내기**: 참여 기록·분배 결과·은행 원장·개인 잔액. 총무는 전체, 구성원은 자기 것만. CSV 수식 주입 방지(G17: `=`,`+`,`-`,`@` 시작 칸 앞에 `'`).
7. **열린 화면 일**: UI-11 반응형·접근성 회귀(375px, D63), UI-12 인계, UI-16 임시 사진(D70·D77 비공개 표), postgres `loot_records` 내판가·종류 칸, `face_read` 메모 날짜·출처.

## 하지 않는 것
- 시트 분석 파이프라인 자체(갈래 A), 대화창(갈래 C).
- 원격 SQL 적용·배포·병합은 min이 말할 때만(새 SQL 파일은 `product/db/v07/0NN_*.sql`로 추가만, `check_v07_schema.py` 통과).

## 완료 조건
- 각 기능에 나쁜 경우를 실패시키는 테스트(`product.service.test_next_face`·`test_face_*`, JS 테스트), `npm run build`, `check_v07_schema.py`, `check_pr_docs.py`, `check_mapping_proposal.py` 통과.
- 로컬 실제 데이터 화면(`GUILDOPS_FACE_LIVE=1`, `goals/v2-handoff.md` §7)에서 세 길드의 확정 결과가 고정 레이아웃에 보인다(상태 코드·개수만 확인, 값 출력 금지).
- 375px·1024·1440 × 라이트·다크 확인.

## 진행 기록 (2026-11-27 세션, 다음 세션은 여기서 시작)

**상태: 일단 마감, `main` 병합 완료(PR #22 → `f54587e`, 2차 #18 커밋 포함).** 최종 QA·기능 점검은 min이 ax-agent(갈래 A) 마무리 뒤에 한다. 그 결과를 받기 전에는 B3–B6·B1b를 시작하지 않는다.

들어간 것:
- B1 공동 콘텐츠 보상(보탐·공성 같은 흐름, D84), B1c 참여 기록(총무 `명단 기록`·구성원 `참여 내역`), B1d 명단 작성 중·확정과 신규 인원 총무 승인, B2 개인 은행·출금 요청 → 처리함 → 다른 승인자 사후 확인·아이템 전달·시작 잔액(D76). SQL `023`–`025`.
- 생성 문서(`check/docgen.py`·`docsite.py` → `wiki/sources/docs/generated/`)와 CI(`.github/workflows/docs.yml`), AGENTS "최종 반영" 절.
- 실제 폴더 이동(min 지시): `product/`·`ax-agent/`·`examples/`·`check/`·`.github/`·`wiki/`·`goals/`. 지도·재작성·검사 `check/relayout.py`, AGENTS `## 폴더`·PR 확인 6번.
- 로컬 Postgres 17 확인: 001–025 적용, SQL 테스트 48개(`product.service.test_v07_platform_remote` 5 포함), 면 데이터 층 흐름(보상 등록 → 명단 확정 → 승인·반영 → 출금 → 사후 확인 → 시작 잔액, `face_read` 계약 검사) 통과. 방법은 `product/db/v07/README.md` "로컬 Postgres로 먼저 확인". 거기서 잡은 버그 둘(025 없는 열, 024 잠금 트리거 순서)을 고쳤다.
- Vercel 루트 `product/face`(원본 설정 변경), main 미리보기 재배포 Ready(`guildops-git-main-yuminseoks-projects.vercel.app`, Vercel 로그인 필요). 브라우저 화면 확인은 하지 않았다.

검증(병합 직전 머리 `d9ea777`): Python 1114 OK(건너뜀 51), JS 164, `check` 전부, ax-agent·어댑터 테스트, `check_v07_schema`·`check_pr_docs`·`check_mapping_proposal`·`docgen --check`·`relayout --check` PASS, GitHub CI `docs` 성공(PR·main).

남은 것(min):
- 원격 SQL `023`–`025` 적용 여부(로컬 확인은 끝).
- 갈래 A·C PR(#21·#20) 기준을 `main`으로 옮길지. 합칠 때 `check/relayout.py --rewrite <자기 파일…>` → `--check`(`goals/streams/README.md` 9).
- 원본 worktree(`../guildops`)의 추적 안 되는 Supabase 링크 상태 폴더를 `product/db/supabase/.temp`로 옮긴다(`guildops-wire-db`·원격 SQL 도구가 거기서 읽는다).
- 분류 컨텍스트 팩 경로를 고쳐 컨텍스트 해시가 바뀌었다. `var/`의 저장된 분류 결과는 다음 실제 실행 때 모델을 한 번 다시 부른다.
- 결정 대기: 세 게임 주간 초기화 시각(`product/face/lib/games/calendar.js`), `docs / check` 필수 검사 여부(저장소가 비공개 무료라 브랜치 보호 없음), 갈래 C의 결정 3건(PR #20 본문).

다음 손(QA 뒤): B3 시트 결과 고정 자리(`026`), B4 작업·오류 화면(`027`), B5 CSV(`028`), B6 임시 사진·내판가·메모 날짜(`029`). B1b(새 기록 → 시트 기록 탭)는 ax-agent 완료 뒤. 플랜은 `goals/plans/v3-b3…b6`, 이 갈래는 Grok 위임 없이 직접 구현(min 지시).

