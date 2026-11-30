# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다. 끝난 일은 여기 남기지 않는다(이력은 `CHANGELOG.md`, 갈래별 기록은 `goals/streams/*.md` 끝의 세션 노트).

기준일: 2026-11-30. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다. 결정은 `wiki/decisions.md` D92까지다.

## 지금

목표: 각 길드의 시트 결과를 GuildOps에서 그대로 재현한다. ax-agent가 시트를 분석하고, 총무가 확인한 결과가 서비스(분배·원장·개인 은행)에 반영되며, 비율 같은 조정은 코드가 아니라 서비스 안에서 한다(D91, v0.7 D50–D60).

로컬에서는 이 흐름이 돈다: 실제 세 워크북 분석 → 서비스 계획 저장 → 분배 정책·lift → 엔진 분배 → 초안 → 다른 승인자 → 원장. 원격 `ax-guildops`에는 `guildops_v07` `001`–`037`이 적용됐다. 작업 서버(Modal)는 코드만 있고 배포하지 않았다. 웹에서 올린 시트가 작업 서버 대기열로 가는 연결은 플랜 23 PR에 있다(병합 전, 작업 서버가 없으면 예전 Node 읽기). 2026-11-30 오후부터 병렬 세션(S0 작업 서버 DB 연결, S3 경매·결과 화면, 이 플랜 23)이 각자 PR을 연다. 열린 PR은 GitHub에서 본다.

## 다음 손

순서대로 한다. 앞 단계가 끝나야 뒤 단계의 확인이 된다.

1. **API 키 없이 두 경로 열기(min이 자기 터미널에서, 이 순서로).** 2026-11-30 min 지시: Anthropic API 키가 아직 없으므로 실제 `ax-guildops`와 Modal에서 지금 돌리고, 모델 호출은 min 맥의 로그인된 `claude -p`로 한다. Modal은 `claude -p`를 돌리지 못하므로 경로가 둘이다. (가) 호스팅 경로: Vercel 미리보기 → Modal 작업 서버(모델 꺼짐) → Supabase. 모델 단계는 `needs_review`에서 멈춘다. (나) 모델 경로: 로컬 면 + 로컬 작업 서버(모델 `local` = `claude -p`) → 같은 Supabase. 순서(`product/bin/guildops-modal checklist`와 같다):
   1. `product/bin/guildops-wire-db --local-env` — 웹 로그인 `guildops_app_login` 새 비밀번호 → Vercel `GUILDOPS_DATABASE_URL`(preview·production)과 git이 무시하는 600 권한 파일 `var/secrets/remote-run.env`.
   2. `product/bin/guildops-wire-worker --skip-model-key --local-env` — 작업 로그인 `guildops_worker_login` 새 비밀번호 → Modal Secret `guildops-ax-agent`(`GUILDOPS_JOB_TOKEN`·`GUILDOPS_JOB_DB_DSN` 두 키, 키 입력 없음), Vercel `GUILDOPS_JOB_TOKEN`, 같은 파일.
   (1·2는 2026-11-30 min이 실행함, OK. 038 원격 적용함. 3의 배포는 끝남: `https://aheayabaraya--guildops-ax-agent-serve.us-east.modal.run`, `/health` 200. 남은 것: Vercel `GUILDOPS_JOB_URL`과 미리보기 재배포.)
   3. 감독 세션: `product/bin/guildops-modal deploy --no-model` → `curl <주소>/health`가 `{"ok":true}` → Vercel 미리보기에 `GUILDOPS_JOB_URL`(비밀 아님)을 넣고 다시 배포. 쓰지 않을 때는 꺼져 있고(최소 0개) 요청이 오면 켜진다. 처음 배포에서만 확인되는 것: 이미지 빌드(Python 3.14, 거절하면 `modal_app.py`의 `PYTHON_VERSION`), 지역 이름 `ap-southeast`, `modal.concurrent` 데코레이터 순서.
   4. `product/bin/guildops-remote-run` — 로컬 작업 서버(127.0.0.1:8790, 모델 `local`)와 로컬 면(127.0.0.1:3456, Postgres 백엔드)을 같이 켜고 두 주소만 출력한다. Ctrl-C로 둘 다 끈다. 파일이 없거나 600이 아니거나 `ax-guildops` 풀러가 아니면 거절한다. 로그는 `var/remote-run/`.
   원격에서 처음 도는 것이라 확인되지 않은 것: `supabase db query --linked`가 `guildops_worker` 부여 권한을 가졌는지, 풀러 6543에서 `sslmode=require` 접속, 로컬 면이 풀러 URL(sslmode 없음)로 붙는지, 로컬 맥에 `psql`이 있는지. 두 wire 스크립트를 다시 돌리면 그 비밀번호와 토큰이 DB·Modal·Vercel·로컬 파일에서 같이 바뀐다. 키가 생기면 `product/bin/guildops-wire-worker`(키 숨김 입력) 뒤 `product/bin/guildops-modal deploy`. 웹에서 올린 시트가 두 경로의 작업 서버로 가려면 원격 SQL 038 적용(2번)이 먼저다.
2. **웹 업로드 연결: 원격 SQL 038 적용(감독 세션).** 플랜 `goals/plans/23-web-upload-queue.md`, #48로 main에 병합(2026-11-30). 총무·승인자 업로드 → `ingest_enqueue_upload`(038) → `ingest_files`·`ingest_jobs` → `POST /jobs/wake`(멈춘 작업 되돌리기·만료 파일 삭제·요청 안에서 대기열 비우기) → 접수 작업 패널. 로컬 버리는 Postgres·로컬 `serve`·합성 시트로 끝까지 확인했다. 남은 것: 원격 `ax-guildops`에 038 적용(min), Modal에서 깨우기 요청이 열려 있는 동안 컨테이너가 살아 있는지와 면의 짧은 연결이 끊길 때 입력이 끝나는지(배포 뒤 첫 확인, 끝나도 다음 깨우기가 되돌림), 작업 서버가 있을 때 예전 Node 읽기 경로를 지울지(실제 길드 QA 뒤). 업로드 → 분석 결과 → **총무 확인 → 분배 초안**까지의 종단 시험은 아직이다(이번 PR은 분석 결과·패널까지).
3. **min: 실제 길드 웹 QA.** 미리보기에서 실제 길드 시트를 올리고(업로드 → 분석 → 총무 확인 → 분배), 초대 링크로 길드원을 들인다. `product/bin/guildops-wire-db`는 실행할 때마다 비밀번호를 바꾸므로 그 뒤 다시 배포한다. 이때 같이 본다: 히트2·로드나인 기록 배치로 기록 시험(지금 종단 시험은 제우스형 합성 예시뿐), 구성원 "내 현황"을 Postgres 경로로 실제 화면에서 보기(지금은 SQL 함수와 fixture로만 확인), 보상 기록 엔진 연결과 판매 합계 최종 단계의 375px 실제 확인, 제우스 lift 증명(로컬 약 73초)이 배포된 작업 서버 시간 안에 끝나는지.
4. **총무 대화창 → 작업 서버(플랜 22, D92) PR 검토·병합과 원격 SQL 039(min·감독 세션).** 브랜치 `claude/peaceful-feynman-ff05fc`. 면은 모델을 부르지 않고 한 턴을 작업 서버 `POST /chat/turn`으로 넘긴다. 작업 서버가 맥락을 만들고(맥락만, 도구 없음) Haiku를 부르고(로컬 `claude -p`, 배포 API, 키가 없으면 꺼짐 문장) 답을 검사해 SSE로 돌려준다. 첨부는 업로드 대기열로 간다(`POST /jobs` 제거). 남은 것: 원격 `ax-guildops`에 039 적용(`operator_chat`, `context_hash`, `suspicious_label`, 작업 서버용 사용량 함수 — 적용 전에는 Postgres 작업 저장소에서 작업 id가 붙은 대화 턴이 503 `store_unavailable`이 되고, 사용량 줄 쓰기도 실패한다(대화는 막지 않고 서버 로그에 코드만 남는다)), **배포 면의 대화 저장소**(지금 면의 대화 목록·저장은 로컬 파일이라 Vercel에서는 쓸 수 없다. D92대로 작업 서버 Volume을 저장소로 쓰는 API를 더해야 배포에서 돈다), 작업 서버의 탭별 묶음 제안을 화면 카드에 쓰기, 작업 서버가 깨는 동안 "켜는 중" 표시, 병합 뒤 Modal 다시 배포(지금 배포된 작업 서버에는 `/chat/turn`이 없다. 모델 꺼진 배포에서는 대화가 "모델이 아직 꺼져 있어요"로 답한다), 원격 경로(`guildops-remote-run`, 작업 서버 모델 `local`)로 대화창 한 번 확인. 플랫폼 메뉴 연결은 그 뒤.
5. **F3 분배 비율 초안 PR 검토·병합과 원격 SQL 041(감독 세션).** 브랜치 `claude/fix-ratio-draft-5ee167`(main 병합됨, #58). 보상 경로 인계는 G3가 했다(아래).
5. **G3 승인된 비율 → 보상 초안 PR 검토·병합과 원격 SQL 043(감독 세션, 규칙은 min).** 브랜치 `claude/ratio-in-drafts-e22e99`. 승인된 판이 기본 방식 참여·전투력 비율이면 보상 등록에 「참여·전투력 비율 (참여 60 / 전투력 40, 비율 버전 1)」이 생기고 기본값이 되며, 그 초안은 `create_ratio_draft`가 비율로 나누고 판 번호를 남긴다. 전투력 없는 참석자가 있으면 초안이 없고 보상이 행사에 남는다. 043은 041(`propose_ratio_draft`·`split_template_weights`)과 040(`reward_terms`)을 전제로 하므로 **040·041 다음에** 적용한다(042는 G1 예약). 043 적용 전에 면을 배포하면 화면의 근거는 방식 이름(엔빵·시트 공식…)으로만 보이고(`settlement_run_basis`가 없으면 빈 목록), 승인된 참여·전투력 비율이 있는 길드에서 그 방식으로 보상을 적을 때만 실패한다(`create_ratio_draft` 없음). 그래서 **병합·배포와 043 적용을 같이** 한다. 그 뒤 g-zeus에서 비율 승인 → 보상(참여·전투력 비율) → 다른 승인자 반영 → 구성원 정산 내역 근거를 미리보기에서 한 번 본다. 남은 것: 전투력이 없는 사람의 이름을 명단 기록 줄에서 바로 보이기(지금은 안내 문장과 저장소 응답에만).
5. **H2 화면 다듬기 PR 검토·병합(감독 세션).** 브랜치 `claude/ui-polish-53f83e`. 면만(SQL 없음). 보상 결과의 명단 확정은 기존 `POST /g/[guild]/roster`를 쓰고 규칙은 그대로다. 병합 뒤 `goals/streams/screens/h2-*.png`의 전·후를 사람이 한 번 본다. 375px 총무 화면 전체(내 현황·채팅 열기)는 실제 브라우저로 다시 확인할 것.
5. **F2 반영 대기 수정 PR 병합과 원격 SQL 040(감독 세션).** 브랜치 `claude/fix-approval-queue-798dd2`. 참석자 없이 적은 엔빵·전투력 보상이 첫 명단 저장 때 초안이 되고, 초안 없는 확정은 거절된다. 040 적용 전에는 Postgres 면에서 참석자 없이 적은 보상만 실패하므로(그때만 `reward_terms` 열을 쓴다) **병합·배포와 040 적용을 같이** 한다. 그 뒤 합성 길드 g-zeus에서 총무 보상(참석자 없이) → 명단 저장·확정 → 다른 승인자 반영 → 구성원 몫을 미리보기에서 한 번 본다. 2026-11-30 시험에서 이미 확정된 0명 `침공` 행사는 내판가가 저장되지 않아 되살리지 않는다(다시 적는다).

6. **G2 한 번 누르면 한 번 PR 병합과 원격 SQL 045(감독 세션).** 브랜치 `claude/fix-double-submit-ace4ae`. Postgres 면의 경매 열기·출금 요청·보상 적기가 045 함수(`open_auction_once`·`request_withdrawal_once`·`claim_reward_record`)를 부르므로 **병합·배포와 045 적용을 같이** 한다(적용 전에는 그 세 쓰기가 실패한다). 그 뒤 미리보기에서 버튼 일곱 곳(초안 만들기·승인·출금 요청·입찰·처리함·마감·사후 확인)이 누른 즉시 "처리 중…"이 되는지 한 번 본다. 원격(Vercel → Supabase) 지연에서의 체감은 아직 보지 않았다. 사진 확인(`screenshot/confirm`)과 명단 저장(`roster`)의 보상 기록은 면 잠금만 있고 서버 키는 없다.
7. **H3 "처리 중…"·접수 작업 목록·노드 초 PR 병합(감독 세션).** 브랜치 `claude/pending-intake-log-eea426`. 새 SQL 없음, 면만 다시 배포하면 된다(작업 서버 로그 키 `store_seconds`·`skipped`는 Modal 다시 배포 때). 그 뒤 원격 경로(Vercel → Supabase)에서 경매 열기·처리함·사후 확인을 한 번씩 눌러 결과 문장이 바로 보이고 결과 화면이 한 번 그려지는지, 시트 넣기에서 지난 작업을 골라 여는지 본다. 원격 지연에서의 12초 대체(이동이 끝나지 않을 때)는 로컬 Chromium에서만 확인했다.
6. **G1 경매 마감 이유 PR 검토·병합과 원격 SQL 042(감독 세션).** 브랜치 `claude/fix-auction-close-2726d3`. 042 적용 전 배포도 돈다(이유 표가 없으면 읽지 않음). 4차 경매처럼 이미 `no_bids`로 기록된 마감은 고치지 않고 "이유가 남아 있지 않아요"로 보인다.
7. **H1 전투력은 시트에서 PR 검토·병합과 원격 SQL 046(감독 세션, 규칙은 min).** 브랜치 `claude/power-from-sheet-a8e954`. 적용 순서: 046 → 작업 서버 다시 배포(로컬 `guildops-remote-run`·Modal) → 면. 046 전의 작업 서버는 저장을 부르지 않고, 046 전의 면은 출처 없이 전투력만 보인다. 그 뒤 감독이 `python3 examples/ax-agent/workbooks/zeus_power.py --out var/qa/synthetic-zeus-power.xlsx`로 만든 합성 시트를 `g-zeus`에 올리고(원격 `g-zeus`에는 echo가 있으므로 네 캐릭터 모두 시트 전투력이 된다) Haiku 시험에서 참여·전투력 비율 보상 → 초안(참여 60/전투력 40, 1000이면 alpha 1000·bravo 3000·charlie 6000 기준 240/320/440) → 반영 → 구성원 몫을 한 번 본다.

## min이 정할 것

- 전투력 출처(H1 제안, `wiki/findings.md` 2026-11-30 H1): 시트를 다시 올렸는데 어떤 캐릭터 칸이 비었을 때 예전 값(이전 시트·사진)을 계속 쓸지(지금: 예전 값을 쓰고 열린 칸으로만 보임), 열 머리글 낱말 목록(`ax-agent/power_column_rules.json`), 명단에 없는 시트 이름을 명단 후보로 올릴지(지금: 보이기만 함), 확정은 에이전트 검토(D82) 뒤 작업 확정으로 볼지 총무의 버튼 하나를 더 둘지.

- 경매 B11(은행 잔액): 지금 반영된 잔액은 보상 몫(4차 33)이라 시작가 2000 경매는 시작 잔액이 들어오기 전까지 늘 미거래다. 그대로 둘지, 잔액 검사를 끌 길드 정책을 둘지. 그리고 전투력 우선 낙찰(시작가)에는 지금 B11 잔액 검사가 없다(플랜 18 그대로). 우선 룰 낙찰에도 B11을 적용할지(적용하면 다음 순위 = 다음 전투력). `wiki/findings.md` 2026-11-30 G1.

모두 제안이고 `wiki/decisions.md` 채택 전이다. 채택하면 decisions에 올리고 해당 코드·문서를 같은 PR에서 맞춘다.

- 분배 비율(G3 제안, `wiki/findings.md` 2026-11-30 G3): 승인된 참여·전투력 비율을 "금액 몫"(참여 w1%는 똑같이, 전투력 w2%는 전투력에 비례)으로 읽을지, 그 비율을 「참여·전투력 비율」 방식에만 쓸지, 승인 뒤 보상 등록 기본값을 그 방식으로 둘지, 전투력 없는 참석자가 있으면 초안을 만들지 않고 기다리게 할지, 명단 저장으로 다시 만든 초안이 그때 승인된 판을 쓸지.
- 분배: 히트2형 품목 판매 금액을 누구에게 줄지, 히트2 `1/N`의 N 출처, 기록에 없는 구성원(부재)의 몫 규칙.
- 되짚기: 계산식 `trunc(합계 × (1 − 뗄 비율) ÷ 점수 합)`과 뗄 비율, "기록 = 그 주 이벤트 전체(기록에 없는 줄은 0)"를 운영 규칙으로 올릴지.
- 몫이 원 단위로 안 떨어질 때: 지금은 초안을 만들지 않는다(`amount_not_whole`). 잔여를 길드 잔여로 둘지 등.
- ax-agent: FALSE 체크박스 줄임을 D91 보충으로 채택할지, 히트2처럼 새 호출마다 흔들리는 분류를 규칙으로 고정할지, 운영 이미지에서 `psql` 대신 고정 버전 드라이버(psycopg)를 쓸지.
- 총무 대화창: 플랫폼 `시트 넣기`도 대화창 읽기 한도로 올릴지(지금 옛 한도라 가장 큰 실제 워크북을 못 읽는다), 대기열로 보내는 첨부는 038 한도 10MB라 대화창 20MB보다 작다(올릴지), 허용 어휘(`triage_vocab`)에 "기록" 같은 흔한 운영 단어를 더할지(지금은 총무 글에서 `[가림]`이 된다, `wiki/findings.md` 2026-11-30). 플랜 22의 질문 다섯은 D92로 정했다.
- 되풀이 창(G2 제안): 같은 경매·출금 요청 60초, 보상 폼 키 10분. 같은 아이템을 1분 안에 따로 두 번 열어야 하는 경우가 있으면 개수(qty)로 열거나 1분 뒤에 연다.
- 사진 정리 크론: 만료 사진은 읽기에서 항상 거절되고 다음 저장 때 지워지지만, 업로드가 없으면 실제 삭제가 늦어진다. `vercel.json`의 `crons`와 `CRON_SECRET`으로 `/api/purge-images`를 돌릴지(D70).
- 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지. 지금은 AI 후보로 고치되 결과가 그대로일 때만 쓴다.
- 기타: 세 게임 주간 초기화 요일·시각(`product/face/lib/games/calendar.js`, 지금 월요일 00:00 KST 가정), 게임 프로필 세 개 실제 대조(`goals/plans/R02-verify-game-profiles.md`), Pretendard 글꼴(CSP에 `font-src`가 없어 시스템 글꼴로 대체됨: 자체 호스팅 또는 CSP 변경), `docs / check`를 필수 검사로 걸지와 Actions 봇 푸시 허용.
- Anthropic API 크레딧이 들어오면 Vercel의 `GUILDOPS_SCREENSHOT_BACKEND`(=off)를 지우고 배포본 스샷 읽기(API 경로)를 한 번 실제로 돌린다. 그 전까지는 로컬 `claude -p`.

## 작은 남은 일

- **운영 규칙: 작업은 면이 보낸 작업 서버에서만 돈다(G4, SQL 044, 브랜치 `claude/queue-per-server-4f204c`, 병합 전).** 로컬 `guildops-remote-run`의 작업 서버(`local`)와 배포된 Modal 작업 서버(`modal`)가 같은 `ax-guildops` 대기열을 본다. 로컬에서 모델 경로(`claude -p`)를 `ax-guildops`에 대고 시험할 때는 `guildops-remote-run`의 면으로 올린다: 그 면과 작업 서버는 둘 다 `GUILDOPS_JOB_RUNNER=local`이라 작업이 `local`로 쌓이고, Modal은 깨어 있어도 가져가지 않는다(깨우기 비우기·일꾼 폴링·멈춘 작업 되돌리기 모두). Vercel 면이 쌓은 작업은 `modal`이고 로컬 서버가 가져가지 않는다. 044 전에 쌓인 작업(보낸 곳 없음)만 어느 서버든 가져간다. 접수 작업 패널의 "작업 서버: 보낸 곳 · 돌린 곳" 줄로 확인한다. 감독 세션 순서: 원격 `ax-guildops`에 044 적용 → `product/bin/guildops-modal deploy --no-model`로 Modal 다시 배포(다시 배포 전의 Modal은 이름 없는 작업만 가져간다) → 면 배포(044 전에 배포하면 업로드가 `queue_failed`로 거절된다). Vercel의 `GUILDOPS_JOB_RUNNER`는 넣지 않아도 `modal`이다. 로컬 면을 Modal 주소(`GUILDOPS_JOB_URL`)에 붙일 때는 `GUILDOPS_JOB_RUNNER=modal`을 같이 넣는다(없으면 `local`로 쌓여 Modal이 가져가지 않고 대기로 남는다, 패널의 보낸 곳 줄로 보인다). 원격에서 아직 확인하지 않은 것: 두 서버가 실제로 같은 `ax-guildops`를 볼 때 로컬 작업이 로컬 `job.log`에만 줄을 남기는지(`var/remote-run/job.log`의 `job_claimed`·`runner: local`, 패널 "돌린 곳 local"). 접수 작업 패널(F4): 패널에 운영 안내와 항목별 할 일이 보이는지 원격 경로에서 한 번 더 본다. F4 전에 끝난 작업 줄에는 `summary.guide`가 없어 "운영 안내가 저장되지 않았어요"로 보인다(다시 올리면 생긴다). 작업 서버 경로로 들어온 시트는 `sheet_tabs`를 채우지 않아 `길드관리 › 원본 보기`가 비어 있다("열린 시트가 아직 없어요"). 원본 보기로 가는 할 일은 그 화면이 채워져야 쓸모가 있다(예전 Node 읽기 경로를 지울지와 같이 정한다).
- `next dev`로 화면을 열면 `face_read` 계약 검증(`lib/data/validate.js`)이 `fileURLToPath(new URL(...))`에서 500이다(웹팩이 URL을 객체로 바꿈). `GUILDOPS_FACE_VALIDATE=0`으로 우회한다. 운영(`next start`)은 검증이 꺼져 있어 영향 없다.
- 입찰 화면의 규칙 거절 화면, 전투력·클래스 우선 경매, 구성원 세션은 얼굴 Postgres·fixture 비교 시드에 아직 없다(`goals/streams/face-parity-fixture-postgres-2026-11-28.md` 끝 절).
- 옛 실사 시험 둘(`postgres-calc.live.test.mjs`의 처음 두 개)은 엔진 이전 전의 `record_calc make-demo` 경로를 쓰고 작업 서버 없이는 실패한다. 작업 서버(가짜 fetch)로 바꾸거나 지운다.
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

실제 XLSX 셀·스크린샷의 저장소 적재, Discord OAuth, 봇, 공식 게임 API 클라이언트, 시세 크롤링, 다른 Supabase 프로젝트 생성, 측정값 발표. 로고와 토스 SDK는 가져오지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다. 포트폴리오 `control/BACKLOG.yaml` 측정 DoD를 이 저장소에서 완료로 표시하지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
