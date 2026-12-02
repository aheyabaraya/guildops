# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다. 끝난 일은 여기 남기지 않는다(이력은 `CHANGELOG.md`, 갈래별 기록은 `goals/streams/*.md` 끝의 세션 노트).

기준일: 2026-12-01. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다. 결정은 `wiki/decisions.md` D97까지다(D93 시트 이름은 명단 후보, D94 전투력 규칙, D95 분배 비율은 총무 혼자 적용, D96 구성원은 시트 표에서 자기 줄만, D97 제외한 시트 이름은 다음 업로드에서도 빠짐).

## 지금

목표: 각 길드의 시트 결과를 GuildOps에서 그대로 재현한다. ax-agent가 시트를 분석하고, 총무가 확인한 결과가 서비스(분배·원장·개인 은행)에 반영되며, 비율 같은 조정은 코드가 아니라 서비스 안에서 한다(D91, v0.7 D50–D60).

2026-12-01 기준(PR #75–#82 병합, 원격 브랜치 `main`과 초안 `feat/balance-and-hosted-path`): 원격 `ax-guildops`의 `guildops_v07`은 `001`–`051` 적용(표 57, 함수 115, RLS 없는 표 0). 원격 길드 데이터는 실제 시트 시험을 위해 지웠고, 시험 길드 `g-*-qa`·`g-*-qa2`·`g-*-qa3`만 있다(합성 `g-zeus`·데모 `g-demo`도 지웠다 — 입장 화면 데모가 필요하면 `004`를 다시 넣는다). Modal 작업 서버는 모델 켬(Anthropic API)으로, Vercel 미리보기도 #82 뒤 다시 배포했다. 실제 시트 시험(제우스·히트2, 새 길드에서 처음부터): 업로드 → 확정 → 화면 저장(048) → 명단 후보 → 모두 추가 → 전투력 붙음(제우스 77명 77개)까지 된다. 세션 노트: `goals/streams/QA-2026-12-01.md`.

## 다음 손

0. **구성원 묶음·근거 병합 뒤(브랜치 `claude/member-privacy-groups-3b5c66`).** 원격에 SQL 058(`binding_screen_read` 교체, 칸 주소 함수 셋)을 056·057 뒤에 적용하고 Vercel 면을 다시 배포한다(근거 문구). 시트를 다시 올릴 필요는 없다(읽기만 바뀜). 그다음 합성 길드 `g-syn-web3`의 구성원 `synthetic-party1-f`로 원본 보기 「합성 공명방 편성」에 자기 공명방 칸만, 근거에 `C11:D11`만 보이는지 본다.
0. **구성원 자기 줄·모델 호출 기록 병합 뒤(브랜치 `claude/member-row-usage-log-d9ca44`).** 원격에 SQL 056(`binding_labels`, 저장·읽기 함수 교체)과 057(`model_usage_logs` 열·`ingest_job_record_model_calls`)을 적용하고 작업 서버(Modal)를 다시 배포한다. 그다음 같은 시트를 다시 확정해 구성원 계정으로 원본 보기에 자기 줄만 오는지, `/admin/usage`에 그 작업의 `mapping` 줄이 호출 수만큼 있는지 본다(이미 확정된 길드는 다시 올려야 글자 칸이 생긴다). min 결정 필요: D96 문구는 "공백 다듬기 없음"인데 056은 감독 세션 요청대로 이름 앞뒤 공백만 떼고 비교한다(비슷한 이름은 여전히 아님). 채택하면 D96 문구를 고치고, 아니면 056·`binding_view.py`의 `btrim`/`strip`을 되돌린다.
0. **바뀐 화면 걷기 8건 병합 뒤(브랜치 `claude/qa-changed-screens-fixes`).** 원격에 SQL 055를 적용하고 작업 서버(대화 규범 팩 v2)를 다시 배포한다. 구성원 자기 줄(바인딩 저장의 글자 칸)은 브랜치 `claude/member-row-usage-log-d9ca44`(SQL 056)가 맡았다.
0. **접수 작업 패널 자동 갱신 병합 뒤(브랜치 `claude/intake-auto-refresh-8957e8`, 새 SQL 없음).** 배포 프리뷰에서 합성 길드로 한 번 더 확인한다: 시트를 올린 뒤 새로 고침 없이 대기 중 → 분석 중 → 확정됨으로 바뀌는지, 확정 직후 「알아 둘 것」이 비율을 아직 적용하지 않았다고 말하다가 「적용해요」 뒤에 바뀌는지, 빈 길드 배너 문장을 눌러 시트 넣기로 가는지. 총무 AI 빈 화면은 확정된 시트가 있으면 "시트가 들어와 있어요"라고 말한다(브랜치 `claude/intake-seconds-wording-89663b`, 길드 페이지가 `hasSheet`를 넘김). 전체 화면 페이지 `app/g/[guild]/operator-chat/page.js`는 아직 `hasSheet`를 넘기지 않는다(떠 있는 창만 바뀜). 시트 넣기 폼 위 접수 줄의 단계·초와 비율 칸 문장도 같은 배포에서 한 번 더 본다.

1. **화면으로 한 번 더 걷기(실제 시트, 로컬).** #80–#82 뒤 화면은 아직 사람(시험자)이 걷지 않았다. 시험 길드 `g-zeus-qa3`(확정·모두 추가까지 됨)·`g-hit2-qa3`(확정, 후보 25 대기)로: 원본 보기 탭 목록, 총무 대화창이 확정 시트를 아는지, 분배 비율을 총무 혼자 「적용해요」(진행 초 표시, 큰 시트 약 75초), 구성원은 은행관리·원본에서 자기 줄만(D96), 전투력 열 없음 안내. 스킬 `.claude/skills/guildops-walkthrough-qa/`.
2. **히트2 전투력 `ambiguous`.** 히트2 시트의 전투력 낱말은 `스펙(공명방)` 하나뿐인데 첫 분석이 `ambiguous`로 남겨 총무 확인 항목(`power_unresolved`)이 됐다. 조용히 비지 않는 것은 맞지만(D94), 그 열을 스스로 고르지 못한 이유를 구조(탭 순번·열·개수)로만 보고 규칙이나 모델 맥락을 고친다. 제우스는 `전투력` 머리글 B열(80줄·이름 80·숫자 77)로 맞게 골랐다(출처 `rule`, 수식 길은 이번에 쓰이지 않았다).
3. **큰 워크북 업로드: 052 적용과 원격 측정.** 브랜치 `claude/big-upload-9bd486`(SQL 052, 병합 전)이 시트 넣기를 1 MiB 조각(조각마다 짧은 문장·요청, 진행 줄, 끝에서 크기·sha256 확인 뒤 044 대기열)으로 바꿨다. 병합 뒤 원격에 052 → 면 다시 배포 순서로 적용하고, 원격 DSN으로 `product/bin/guildops-upload-timing 8`을 한 번 돌려 MB당 몇 초인지 본다(읽기만, 합성 바이트). 몇 초를 넘으면 Supabase Storage 서명 업로드로 간다(필요한 비밀은 PR 본문). 실제 제우스 파일로 화면에서 한 번 올려 진행 줄과 시간을 확인한다. 속도 브랜치 `claude/speed-4c92d4`(병합 전, 새 SQL 없음)가 단계마다 왕복을 35 → 1로 줄이고(문장 묶음 하나, 1 MiB 이하는 `step=whole` 요청 하나, 깨우기 0.3초), evidence·findings의 제곱 비용과 빈 서식 칸 파싱을 없앴다(합성 같은 모양 44 → 7초·214 → 3초). 배포 경로 시험에서 원격으로 다시 잰다: 12 KB 업로드 시간, 조각 하나의 시간, 실제 제우스 분석의 노드별 초(`run.json` `node_log`). 로컬 비교 도구는 `product/bin/guildops-upload-bench`·`product/bin/guildops-analysis-timing`.
2. **히트2 전투력: 실제 시트로 확인.** 브랜치 `claude/power-side-by-side-groups-ac1042`(SQL 054)가 나란히 놓인 `이름 | 스펙(공명방)` 묶음을 한 구성원 표로 읽고, 스펙 칸이 비면 `empty`(머리글 칸과 함께 「처리할 것」, 사진·직접 적기 안내)로 남긴다. 병합 뒤 감독 세션이 할 일: 실제 히트2 워크북에 `product/bin/ax-power-explain <xlsx>`(구조만)를 돌려 묶음 넷·판단 `empty`를 본다. 원격에 054를 적용하고 작업 서버(로컬·Modal)를 다시 배포한 뒤 다시 올려 「처리할 것」 문장을 본다. 남은 작은 일: 작업 서버 `chat_guard.POWER_STATUSES`가 `empty`를 모르고 `unknown`으로 말한다, 면 `powerColumnNote`가 `empty`에도 "찾지 못했어요"라고 말한다(둘 다 이 PR 범위 밖 파일).
3. **큰 워크북 업로드.** 7.8MB 제우스 파일이 느린 연결에서 DB 저장까지 수 분 걸렸고, 두 업로드를 동시에 보내면 `intake_failed`가 잦았다(원인 로그는 #79부터 남는다). 바이트를 bytea 바인드로 풀러에 보내는 방식 대신 저장소 업로드(서명 URL)로 바꿀지 정한다. 제우스 분석은 7–13분(evidence·findings 단계가 절반).
4. **두 번째 업로드의 화면 저장(로컬 작업 폴더).** 같은 작업 폴더에서 같은 길드를 두 번째로 확정하면 앞 실행의 계산 줄이 그 길드의 `calc.sqlite`에 남아 저장이 `calc_results` 고유 키에서 실패한다(`binding_store: failed`, 화면은 앞 업로드의 것). Modal처럼 폴더가 새로 시작하면 생기지 않는다. 그리고 `test_binding_store.py`의 둘과 `sheet-binding.live.test.mjs`가 051 뒤 main에서도 실패한다(`wiki/findings.md` 2026-12-01 053 절). 053 병합 뒤 원격에 053을 적용한다.

**시작점(2026-11-30):** 남은 일은 경매 낙찰과 길드 은행 잔액(B11) 규칙, 서버 연결(배포 경로) 둘이다. 초안 PR 브랜치 `feat/balance-and-hosted-path`의 인계 `goals/plans/24-auction-balance-and-hosted-path.md`부터 읽는다. 시험은 `.claude/skills/guildops-walkthrough-qa/`(스킬)로 한다.

1. **min이 정할 것**(아래 절). 특히 경매 B11: 전투력 우선 낙찰(시작가)에 길드 은행 잔액 검사가 없어 6차에서 잔액 62인 구성원이 2000에 낙찰했다. 경매 대금이 게임 재화인지 길드 은행인지에 따라 정한다.
2. **min: 실제 길드 QA(로컬).** `guildops-remote-run`의 로컬 화면에 실제 길드 시트를 올려 업로드 → 분석 → 총무 확인 → 분배를 본다(실제 데이터라 min이 직접). 같이 볼 것: 히트2·로드나인 기록 배치, 큰 시트에서 제우스 lift 증명 시간(로컬 약 73초).
3. **API 키(2026-12-01 연결됨).** Modal은 모델 켬으로 배포했다. 미리보기에서 스샷 읽기·대화창·분석을 한 번씩 화면으로 본다(로그인은 min이 직접).
4. **배포 경로(이번 시험에서 뺌).** Vercel 미리보기 → Modal → Supabase를 화면으로 걷기. 배포 면의 대화 저장소는 브랜치 `claude/hosted-chat-store-8d2ac0`(작업 서버 `/chat/conversations`)에 있다: 병합 뒤 Modal 작업 서버와 Vercel 면을 다시 배포하고, 미리보기에서 대화 만들기·보내기·다시 열기·다른 사용자 안 보임과 `model_usage_logs`의 `operator_chat` 입력 토큰(수천 단위)을 본다. Modal에서 깨우기 요청이 열린 동안 컨테이너 유지, 원격 지연에서의 "처리 중…" 체감, 지역 표시 `us-east`(설정 `ap-southeast`) 확인.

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
- 대화 진입 자리(작은 화면 6건 PR): 설계 문서의 우하단 런처를 머리 아래 한 줄(`총무 AI`·`왜 이 숫자예요?`)로 바꿨다(375px에서 탭·입력칸을 가렸기 때문). 이 자리를 채택할지, 진입을 하나로 합칠지(예: 총무 AI 창 안에서 숫자 질문). `wiki/sources/docs/SCREEN_DESIGN.md`의 그림은 옛 자리 그대로다.
- 되풀이 창(G2 제안): 같은 경매·출금 요청 60초, 보상 폼 키 10분. 같은 아이템을 1분 안에 따로 두 번 열어야 하는 경우가 있으면 개수(qty)로 열거나 1분 뒤에 연다.
- 사진 정리 크론: 만료 사진은 읽기에서 항상 거절되고 다음 저장 때 지워지지만, 업로드가 없으면 실제 삭제가 늦어진다. `vercel.json`의 `crons`와 `CRON_SECRET`으로 `/api/purge-images`를 돌릴지(D70).
- 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지. 지금은 AI 후보로 고치되 결과가 그대로일 때만 쓴다.
- 기타: 세 게임 주간 초기화 요일·시각(`product/face/lib/games/calendar.js`, 지금 월요일 00:00 KST 가정), 게임 프로필 세 개 실제 대조(`goals/plans/R02-verify-game-profiles.md`), Pretendard 글꼴(CSP에 `font-src`가 없어 시스템 글꼴로 대체됨: 자체 호스팅 또는 CSP 변경), `docs / check`를 필수 검사로 걸지와 Actions 봇 푸시 허용.
- Anthropic API 크레딧이 들어오면 Vercel의 `GUILDOPS_SCREENSHOT_BACKEND`(=off)를 지우고 배포본 스샷 읽기(API 경로)를 한 번 실제로 돌린다. 그 전까지는 로컬 `claude -p`.

## 작은 남은 일

- **운영 규칙: 작업은 면이 보낸 작업 서버에서만 돈다(SQL 044, #63, 2026-11-30 원격 적용·확인).** 로컬 `guildops-remote-run`의 면과 작업 서버는 `GUILDOPS_JOB_RUNNER=local`이라 작업이 `local`로 쌓이고 Modal은 가져가지 않는다. Vercel 면이 쌓은 작업은 `modal`. 접수 작업 패널의 "작업 서버: 보낸 곳 · 돌린 곳"으로 확인한다. 로컬 면을 Modal 주소에 붙일 때는 `GUILDOPS_JOB_RUNNER=modal`을 같이 넣는다. 작업 서버 경로로 들어온 시트는 `sheet_tabs`를 채우지 않아 `길드관리 › 원본 보기`가 비어 있다(예전 Node 읽기 경로를 지울지와 같이 정한다).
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
