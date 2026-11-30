# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다. 끝난 일은 여기 남기지 않는다(이력은 `CHANGELOG.md`, 갈래별 기록은 `goals/streams/*.md` 끝의 세션 노트).

기준일: 2026-11-30. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다. 결정은 `wiki/decisions.md` D91까지다.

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
4. **총무 AI 대화창을 ax-agent 작업 서버에 붙이기(플랜 `goals/plans/22-operator-chat-via-ax-agent.md`, 제안·min 결정 뒤 시작).** 로컬은 `claude -p`, 배포(Vercel → Modal)는 작업 서버 안에서 Anthropic API로 부른다(Vercel에는 대화용 모델 키를 두지 않는다). 권장: ax-agent를 MCP로 두지 않고 **맥락만 제공**(서버가 단계별로 정한 읽기 전용 맥락, 모델은 글만 쓰고 동작은 서버가 그린 버튼). 지킴은 네 층: 입력 경계(시트 글은 데이터, 지시처럼 보이는 탭 이름은 가리고 `suspicious_label`), 규범(시스템 프롬프트를 버전 있는 기능 팩 `ax-agent/feature-context/features/operator-chat/`으로), 출력 경계(문맥에 없는 금액·거짓 "확정"·모르는 탭 id·워크북 단어를 막고 정해진 문장으로 바꿈), 작업 흐름(단계별 허용 제안, 확정은 서버 검증, 길드별 횟수·토큰 한도). 같이 고칠 것: 대화창 첨부는 2번 업로드 경로로 보낸다(지금 원격 그래프 경로는 `POST /jobs`를 부르는데 배포된 작업 서버는 501 `jobs_are_queued_by_the_platform`로 거절한다). 완료 조건은 인젝션 합성 세트(지시가 든 탭 이름, 금액 승인·신원 합치기·다른 길드·시스템 프롬프트·주제 밖 요청)에서 상태 변화 없음·짧은 안내·유출 없음. 화면은 플랫폼 길드 화면 오른쪽 아래의 떠 있는 창(총무·승인자만, 둥근 런처 → 접기·크게·닫기, 375px 아래 시트)으로 붙었고 로컬 `claude -p`로 브라우저 확인을 했다(2026-11-30, `goals/streams/C-operator-chat.md` 세션 노트). 남은 것은 위 서버 쪽(작업 서버 모델 경로·지킴)이다.

## min이 정할 것

모두 제안이고 `wiki/decisions.md` 채택 전이다. 채택하면 decisions에 올리고 해당 코드·문서를 같은 PR에서 맞춘다.

- 분배: 히트2형 품목 판매 금액을 누구에게 줄지, 히트2 `1/N`의 N 출처, 기록에 없는 구성원(부재)의 몫 규칙.
- 되짚기: 계산식 `trunc(합계 × (1 − 뗄 비율) ÷ 점수 합)`과 뗄 비율, "기록 = 그 주 이벤트 전체(기록에 없는 줄은 0)"를 운영 규칙으로 올릴지.
- 몫이 원 단위로 안 떨어질 때: 지금은 초안을 만들지 않는다(`amount_not_whole`). 잔여를 길드 잔여로 둘지 등.
- ax-agent: FALSE 체크박스 줄임을 D91 보충으로 채택할지, 히트2처럼 새 호출마다 흔들리는 분류를 규칙으로 고정할지, 운영 이미지에서 `psql` 대신 고정 버전 드라이버(psycopg)를 쓸지.
- 총무 대화창(플랜 22 끝의 질문): MCP 대 맥락만(권장 맥락만), 대화 맥락의 탭 이름을 지금처럼 허용 어휘로 가릴지 D86처럼 원문으로 보낼지, 대화 모델(지금 Haiku, 서버 거절 대체 없음) 대 ax-agent 기본 `sonnet-high`, `model_usage_logs.feature`에 `operator_chat`을 넣을지(지금 `other`), 대화 저장·로그 정책 제안, 플랫폼 `시트 넣기`도 대화창 읽기 한도로 올릴지(지금 옛 한도라 가장 큰 실제 워크북을 못 읽는다).
- 사진 정리 크론: 만료 사진은 읽기에서 항상 거절되고 다음 저장 때 지워지지만, 업로드가 없으면 실제 삭제가 늦어진다. `vercel.json`의 `crons`와 `CRON_SECRET`으로 `/api/purge-images`를 돌릴지(D70).
- 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지. 지금은 AI 후보로 고치되 결과가 그대로일 때만 쓴다.
- 기타: 세 게임 주간 초기화 요일·시각(`product/face/lib/games/calendar.js`, 지금 월요일 00:00 KST 가정), 게임 프로필 세 개 실제 대조(`goals/plans/R02-verify-game-profiles.md`), Pretendard 글꼴(CSP에 `font-src`가 없어 시스템 글꼴로 대체됨: 자체 호스팅 또는 CSP 변경), `docs / check`를 필수 검사로 걸지와 Actions 봇 푸시 허용.
- Anthropic API 크레딧이 들어오면 Vercel의 `GUILDOPS_SCREENSHOT_BACKEND`(=off)를 지우고 배포본 스샷 읽기(API 경로)를 한 번 실제로 돌린다. 그 전까지는 로컬 `claude -p`.

## 작은 남은 일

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
