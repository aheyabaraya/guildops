# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다. 끝난 일은 여기 남기지 않는다(이력은 `CHANGELOG.md`, 갈래별 기록은 `goals/streams/*.md` 끝의 세션 노트).

기준일: 2026-12-02. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다. 결정은 `wiki/decisions.md` D105까지다(D100–D105 2026-12-02 min의 답: D100 시트 넣기는 총무만, D101 원본 보기 탭 제목 그대로, D102 전투력은 시트·사진은 대체, D103 비율은 시트 수식대로·조정은 서비스에서, D104 분배 세부는 길드 시트 단위, D105 몫은 게임 재화 1 단위·버림 나머지는 길드 잔여. D99는 경매 B11 갈래 몫. D98 초대로 구성원↔캐릭터 연결, D93 시트 이름은 명단 후보, D94 전투력 규칙, D95 분배 비율은 총무 혼자 적용, D96 구성원은 시트 표에서 자기 줄만, D97 제외한 시트 이름은 다음 업로드에서도 빠짐).
기준일: 2026-12-02. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다. 결정은 `wiki/decisions.md` D99까지다(D99 경매 낙찰가는 모두 길드 은행에서(B11 필수, 우선 룰 낙찰 포함), D98 초대로 구성원↔캐릭터 연결, D93 시트 이름은 명단 후보, D94 전투력 규칙, D95 분배 비율은 총무 혼자 적용, D96 구성원은 시트 표에서 자기 줄만, D97 제외한 시트 이름은 다음 업로드에서도 빠짐).

## 지금

목표: 각 길드의 시트 결과를 GuildOps에서 그대로 재현한다. ax-agent가 시트를 분석하고, 총무가 확인한 결과가 서비스(분배·원장·개인 은행)에 반영되며, 비율 같은 조정은 코드가 아니라 서비스 안에서 한다(D91, v0.7 D50–D60).

2026-12-02 기준(PR #75–#106 병합, 원격 브랜치 `main`과 초안 `feat/balance-and-hosted-path`): 원격 `ax-guildops`의 `guildops_v07`은 `001`–`061` 적용(표 60, 함수 132, RLS 없는 표 0). 배포 경로가 실제 시트로 끝까지 돈다: Vercel 미리보기 별칭 `guildops-preview.vercel.app`(미리보기 배포는 이것 하나만 둔다) → Modal 작업 서버(웹 함수 `serve`와 작업 함수 `run_job` CPU 4·4GB·3600초, 모델 켬, Anthropic API) → Supabase. 실제 제우스·히트2 워크북으로 총무 → 승인자 → 구성원 7단계가 모두 통과했다(업로드 4–11초, 히트2 확정 약 70초, 제우스 가져감→확정 2분 39초는 모델 캐시 실행; 보상 직접 입력 → 다른 승인자 은행 반영 → 원장 참석자 줄 + 길드 잔여 줄; 구성원은 15화면에서 자기 줄만). 세션 노트: `goals/streams/QA-2026-12-02.md`(그 전 `QA-2026-12-01.md`), 시험 로그는 git 밖 `var/qa/walkthrough-live/supervisor-log.md`. Supabase CLI는 GuildOps 전용 토큰으로만(`product/bin/guildops-supabase`, `var/secrets/supabase.env`).

## 다음 손

0a. **063 원격 적용(감독).** 이 PR 병합 뒤 `ax-guildops`에 `063_operator_only_upload.sql`을 적용하고(062는 경매 갈래 몫, 번호 순서와 상관없이 독립) 승인자 세션으로 `ingest_upload_begin`이 `not_staff`인지 한 번 본다. 면을 다시 배포하면 승인자 메뉴의 `시트 넣기`·대화창 첨부가 사라지고, 시트 공식 초안이 1 단위로 안 떨어지는 몫을 버림 + 길드 잔여로 만든다(D105). 063만 먼저 적용해도 면은 그대로 돈다(승인자 업로드가 403으로 바뀔 뿐).
0. **작업이 도는 동안 기록 쓰기(Modal Volume).** #104 뒤 분석은 `run_job`에서 돌고 끝에 Volume을 commit한다. 그동안 같은 길드의 기록 쓰기(`/records/calc`, `/policy/apply`)가 그 commit에 덮이는지(파일마다 마지막 commit) 본다. 덮이면 길드에 도는 작업이 있을 때 기록 쓰기를 409로 막는다. 같이: 작업 서버가 다른 작업 중일 때 분배 비율 화면이 "작업 서버에 연결하지 못해"로 막히던 것(2026-12-02 #104 전, 정책 읽기 3초 제한)이 웹 컨테이너가 작업을 돌리지 않게 된 뒤 사라졌는지 다시 본다.
0. **064 배포 뒤 확인(감독).** 이 PR(작업이 도는 동안 길드 기록·비율 쓰기 409, 같은 파일 다시 올리기가 실패한 화면 저장을 다시 함)을 병합하면 064 원격 적용 → `product/bin/guildops-modal deploy` → Vercel 다시 배포. 미리보기에서 한 길드의 큰 시트가 도는 동안 분배 비율 화면이 열리고 적용은 「분석이 끝난 뒤 다시」인지, 끝난 뒤 적용이 되는지 본다. 남은 창(뒤 검사와 commit 사이, 초 단위)을 닫으려면 쓰기와 작업 가져가기를 한 잠금으로 묶어야 한다(`wiki/findings.md` 2026-12-02 064 절).
0b. **줄마다 열 전체를 읽는 수식의 제곱 그래프.** `COUNTIF($E$2:$E$4801,E2)`처럼 줄마다 같은 열 전체를 읽는 열은 의존 그래프에 (줄 × 열 칸) 간선을 만든다(`sheet_fidelity._compute_workbook`, `workbook.formula_graph`, 위상 정렬). 합성 `big_shape.py --lookups`의 0.5 크기(2400줄)에서 implement 48초(남은 시간은 prove 47초·formula_graph 20초)이고, 1.0 크기는 45분 넘게 끝나지 않았다(`wiki/findings.md` 2026-12-02). 범위 하나를 노드 하나로 두는 고침은 순환·자기 참조 판정을 바꿀 수 있어 증명(해시 같음)과 같이 따로 한다. 실제 Zeus 시트에 이 꼴이 있는지는 구조만(열 수·범위 크기) 세어 본다.
1. **제우스 첫 실행 시간(모델 호출 포함).** 2026-12-02 재시험은 같은 시트라 Modal Volume의 모델 캐시를 써서 모델 호출 0이었다. 새 길드 또는 바뀐 시트로 한 번 더 올려 모델 노드(findings·structure·human_packet)를 포함한 시간과 비용(`model_usage_logs`)을 잰다.
2. **글자 칸 상한.** `ax-agent/pipeline/sheet_labels.py`의 `MAX_CELLS = 50000`에 실제 히트2 시트가 걸렸다. 이번 구성원은 자기 줄이 보였지만 뒤쪽 범위의 이름 칸이 빠지면 그 범위의 구성원은 원본 보기에서 자기 줄을 못 본다(다른 사람 줄이 새는 쪽은 아님). 상한을 올리거나 이름 열만 모은다.
3. **060 뒤 남은 것.** 저장이 이미 실패한 길드는 같은 파일을 다시 올리면 `unchanged`라 다시 저장하지 않는다(바뀐 시트를 올려야 화면이 바뀜) — `unchanged` 작업이 실패한 저장을 다시 할지. `test_binding_store.py`의 `test_one_approval_also_attaches_the_power_and_a_blank_cell_stays_open`과 `sheet-binding.live.test.mjs`, `postgres-calc.live.test.mjs` 둘은 main에서도 실패한다(`wiki/findings.md`).
4. **화면에서 남은 작은 것.** 접수 「알아 둘 것」과 분배 비율의 비율 칸 설명이 같은지, 375px 화면 한 번 더. 스샷 업로드는 배포 면에서 아직 걷지 않았다: 작업 서버 경로(브랜치 claude/strange-robinson-8312f6, SQL 065)를 병합·적용·배포한 뒤 합성 사진(`examples/ax-agent/screenshots/make_synthetic.py`)으로 보상 등록·전투력 올리기를 한 번씩 올리고, `model_usage_logs`에 `screenshot_read` 줄(토큰·ms)이 생겼는지 본다.
3. **화면에서 남은 작은 것.** 접수 「알아 둘 것」과 분배 비율의 비율 칸 설명이 같은지, 375px 화면 한 번 더. 스샷 업로드는 배포 면에서 아직 걷지 않았다(아래 API 크레딧 항목).

**시작점(2026-11-30) 정리:** 플랜 24는 끝나 `goals/archive/plans/24-auction-balance-and-hosted-path.md`로 옮겼다(배포 경로 #85–#106, 경매 B11은 D99·SQL 062). 시험은 `.claude/skills/guildops-walkthrough-qa/`(스킬)로 한다.

1. **SQL 062 적용과 경매 미리보기 QA(D99, 이 PR 병합 뒤 감독).** `.claude/skills/guildops-walkthrough-qa/scripts/apply-sql.sh 062` 뒤 면 다시 배포. 합성 `g-zeus`에서 총무가 스킬류 경매를 열고, 구성원 둘이 입찰한다(하나는 전투력이 높고 은행 잔액이 시작가보다 적음). 마감하면 전투력이 낮아도 잔액이 되는 쪽이 「앞 순위의 은행 잔액이 부족해 다음 전투력 순으로 낙찰했어요」로 낙찰하고, 카드에 「전투력 우선 순서에서 … 1명을 건너뛰었어요」와 「낙찰가는 …의 길드 은행 잔액에서 빠졌어요 (−시작가)」, 낙찰자의 개인 은행 기록에 「경매 낙찰가」 줄이 보인다. 062 전에 마감된 낙찰은 은행에서 빠지지 않았다고 적힌다(소급 차감 없음).
2. **min: 실제 길드 QA(로컬).** `guildops-remote-run`의 로컬 화면에 실제 길드 시트를 올려 업로드 → 분석 → 총무 확인 → 분배를 본다(실제 데이터라 min이 직접). 같이 볼 것: 히트2·로드나인 기록 배치, 큰 시트에서 제우스 lift 증명 시간(로컬 약 73초).
3. **API 키·배포 경로(2026-12-02 확인).** 미리보기 → Modal → API로 분석·대화창이 화면에서 돈다(위 「지금」). 스샷 읽기는 작업 서버 경로 PR(SQL 065) 병합 뒤 본다: 065 원격 적용 → Modal 다시 배포 → Vercel `GUILDOPS_SCREENSHOT_BACKEND`(=off) 지우기 → Vercel 다시 배포.

## min이 정할 것

- 구성원 명단: 2026-12-02 감독 세션 전달로 min이 명단은 길드원 전원을 그대로 보이기로 했다(061은 명단을 거르지 않음). `wiki/decisions.md`에는 아직 올리지 않았다 — 채택 문장으로 올릴지.
- D96 이름 비교: 앞뒤 공백을 떼고 정확히 비교한다(#97, 비슷한 이름은 아님). D96 문구는 "공백 다듬기 없음"이었다 — 이대로 둘지.

- 경매 B11(은행 잔액): 지금 반영된 잔액은 보상 몫(4차 33)이라 시작가 2000 경매는 시작 잔액이 들어오기 전까지 늘 미거래다. 그대로 둘지, 잔액 검사를 끌 길드 정책을 둘지. 그리고 전투력 우선 낙찰(시작가)에는 지금 B11 잔액 검사가 없다(플랜 18 그대로). 우선 룰 낙찰에도 B11을 적용할지(적용하면 다음 순위 = 다음 전투력). `wiki/findings.md` 2026-11-30 G1.
- 전투력 출처(H1 제안, `wiki/findings.md` 2026-11-30 H1): 시트를 다시 올렸는데 어떤 캐릭터 칸이 비었을 때 예전 값(이전 시트·사진)을 계속 쓸지(지금: 예전 값을 쓰고 열린 칸으로만 보임), 열 머리글 낱말 목록(`ax-agent/power_column_rules.json`), 명단에 없는 시트 이름을 명단 후보로 올릴지(지금: 보이기만 함), 확정은 에이전트 검토(D82) 뒤 작업 확정으로 볼지 총무의 버튼 하나를 더 둘지.

모두 제안이고 `wiki/decisions.md` 채택 전이다. 채택하면 decisions에 올리고 해당 코드·문서를 같은 PR에서 맞춘다.

- 분배: 기록에 없는 구성원(부재)의 몫 규칙(품목 판매 금액·히트2 `1/N`의 N은 D104로 길드 시트를 따른다).
- 되짚기: 계산식 `trunc(합계 × (1 − 뗄 비율) ÷ 점수 합)`과 뗄 비율, "기록 = 그 주 이벤트 전체(기록에 없는 줄은 0)"를 운영 규칙으로 올릴지.
- ax-agent: FALSE 체크박스 줄임을 D91 보충으로 채택할지, 히트2처럼 새 호출마다 흔들리는 분류를 규칙으로 고정할지, 운영 이미지에서 `psql` 대신 고정 버전 드라이버(psycopg)를 쓸지.
- 총무 대화창: 플랫폼 `시트 넣기`도 대화창 읽기 한도로 올릴지(지금 옛 한도라 가장 큰 실제 워크북을 못 읽는다), 대기열로 보내는 첨부는 038 한도 10MB라 대화창 20MB보다 작다(올릴지), 허용 어휘(`triage_vocab`)에 "기록" 같은 흔한 운영 단어를 더할지(지금은 총무 글에서 `[가림]`이 된다, `wiki/findings.md` 2026-11-30). 플랜 22의 질문 다섯은 D92로 정했다.
- 대화 진입 자리(작은 화면 6건 PR): 설계 문서의 우하단 런처를 머리 아래 한 줄(`총무 AI`·`왜 이 숫자예요?`)로 바꿨다(375px에서 탭·입력칸을 가렸기 때문). 이 자리를 채택할지, 진입을 하나로 합칠지(예: 총무 AI 창 안에서 숫자 질문). `wiki/sources/docs/SCREEN_DESIGN.md`의 그림은 옛 자리 그대로다.
- 되풀이 창(G2 제안): 같은 경매·출금 요청 60초, 보상 폼 키 10분. 같은 아이템을 1분 안에 따로 두 번 열어야 하는 경우가 있으면 개수(qty)로 열거나 1분 뒤에 연다.
- 사진 정리 크론: 만료 사진은 읽기에서 항상 거절되고 다음 저장 때 지워지지만, 업로드가 없으면 실제 삭제가 늦어진다. `vercel.json`의 `crons`와 `CRON_SECRET`으로 `/api/purge-images`를 돌릴지(D70).
- 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지. 지금은 AI 후보로 고치되 결과가 그대로일 때만 쓴다.
- 기타: 세 게임 주간 초기화 요일·시각(`product/face/lib/games/calendar.js`, 지금 월요일 00:00 KST 가정), 게임 프로필 세 개 실제 대조(`goals/plans/R02-verify-game-profiles.md`), Pretendard 글꼴(CSP에 `font-src`가 없어 시스템 글꼴로 대체됨: 자체 호스팅 또는 CSP 변경), `docs / check`를 필수 검사로 걸지와 Actions 봇 푸시 허용.
- 배포본 스샷 읽기는 Vercel이 아니라 작업 서버가 키를 쓴다(2026-12-02 브랜치, SQL 065). 길드마다 분당 20장·하루 200만 토큰 한도(`GUILDOPS_SCREENSHOT_PER_MINUTE`·`GUILDOPS_SCREENSHOT_DAILY_TOKENS`)가 맞는지 실제 사용 뒤 정한다.

## 작은 남은 일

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

실제 XLSX 셀·스크린샷의 저장소 적재, Discord OAuth, 봇, 공식 게임 API 클라이언트, 시세 크롤링, 다른 Supabase 프로젝트 생성, 측정값 발표. 로고와 토스 SDK는 가져오지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다. 포트폴리오 `control/BACKLOG.yaml` 측정 DoD를 이 저장소에서 완료로 표시하지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
