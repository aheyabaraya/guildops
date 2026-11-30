# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-30. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

## 지금

2026-11-24 min이 방향을 바꾸고 v0.7 문서와 화면 설계를 채택했다(D50–D60). 방향 원문은 `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md`, 열린 목표는 `goals/v0.7-direction.md`(플랜 13–19)다. 요약: AI는 스크린샷을 읽어 입력하고 금액은 코드가 계산한다. 분배는 그 길드 시트 공식, 없으면 균등. 총무는 등급과 내판가만 적는다. 판매는 봉인 범위 입찰과 동률 공개 추첨. 메인은 내 현황, 영역은 길드관리·은행관리·기타메모. 웹 배포가 Discord보다 먼저. 화면은 둥근·컴팩트·저채도로 새로 그린다.

`product/face/`는 채택된 화면 설계(내 현황·세 영역·1일/7일/1달)다. 로컬 `serve` 정산은 `product/service/pipeline.py`의 균등 분배다. Next 면 정산은 `guildops_v07` 분배 함수다. `serve --remote`는 `ax-guildops`에 연결한다. 기본 `serve`는 SQLite다. Discord 로그인은 없다. 플랜 16a SQL·검사·적용 스크립트는 `product/db/v07/`와 `./product/bin/guildops-v07-apply`다. 플랜 16 프로필 시드와 분배 함수는 `007`/`008`이다. 플랜 15a 세션·초대·데모 길드는 `product/face/lib/data/`다. 플랜 15b 사용량 화면은 `/admin/usage`다.

## 다음 손

**정리(2026-11-30, 감독 세션).** 열린 PR을 모두 main에 넣었다: #43(작업 서버 Modal 준비, 쓰지 않을 때 컨테이너 0개), #19(신생 길드 템플릿 메모), #44(갈래 C 총무 AI 대화창을 main 폴더 구조로 다시 만든 것, #20은 닫음). 병합된 갈래 브랜치와 하위 세션(A·B·main 맞추기)은 정리했다. 세션 노트는 `goals/streams/A-langgraph-ax-agent.md`·`B-platform-final.md`·`C-operator-chat.md` 끝. 아래 순서가 다음 손이다.

1. **min:** 작업 서버 배포. `product/bin/guildops-modal checklist`의 다섯 단계(Modal 로그인 → Secret 값 → `deploy` → `/health` → Vercel `GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN` 뒤 다시 배포). 쓰지 않을 때는 꺼져 있고(최소 0개) 요청이 오면 켜진다. 처음 배포에서만 확인되는 것: 이미지 빌드(Python 3.14), 지역 이름 `ap-southeast`.
2. **min:** 저장소 맨 위에 남은 Supabase 링크 상태(`.temp`)를 `product/db/supabase/.temp`로 옮긴다(원격 적용 스크립트용).
3. **웹 업로드 연결(코드, 아직 없음).** 총무가 웹에서 시트를 올리면 `ingest_files`에 저장하고 `ingest_jobs`에 작업을 쌓는 경로가 없다(지금 접수 화면은 웹 안에서 직접 읽는 예전 방식). 만들 때 같이 넣을 것: (a) 작업을 쌓은 뒤 작업 서버를 한 번 불러 깨운다(대기열 행만으로는 꺼진 컨테이너가 깨어나지 않는다), (b) 깨어날 때 `guildops_v07.ingest_requeue_stale`을 불러 10분을 넘겨 중간에 멈춘 작업을 다시 대기로 돌린다(지금은 아무 데서도 부르지 않는다). 그 뒤 총무 확인을 거쳐 서비스에 반영되는 흐름을 출시 진입점으로 끝까지 시험한다.
4. **min:** 실제 길드 시트로 웹 QA(업로드 → 분석 → 총무 확인 → 분배).
5. **min이 정할 것(모두 제안, decisions 채택 전):** 히트2 판매 금액 받는 사람 규칙, 되짚기 계산식·뗄 비율과 "기록 = 그 주 이벤트 전체", 몫이 원 단위로 안 떨어질 때(지금은 초안 안 만듦), 운영 이미지의 `psql` 대 psycopg, 대화창 세 가지(플랫폼 시트 넣기 한도, `model_usage_logs.feature`의 `operator_chat`, 대화 저장 정책).

**작업 서버 Modal 배포 준비(2026-11-29, 갈래 A, 브랜치 `feat/v3-a-modal-deploy`, D90). 준비만 했고 배포하지 않았다**(이 기계에는 `modal` CLI와 계정 로그인이 없다). 원격 SQL 022–037은 감독 세션이 `ax-guildops`에 적용했다(2026-11-29, 파일마다 한 트랜잭션, 적용 뒤 표 54개·함수 87개가 로컬 001–037 적용본과 같고 RLS 없는 표 0개, 적용 전 버리는 로컬 Postgres에서 001–037과 SQL 시험 80개 통과, 원격에는 SQL 시험을 돌리지 않음). 코드: `ax-agent/jobserver/modal_app.py`(한 컨테이너가 FastAPI와 작업 일꾼을 같이 돌린다: 길드별 계산 저장소·정책·배치 파일을 일꾼과 기록 경로가 같이 쓰므로 `max_containers=1`, 작업 폴더는 Volume `/data`, 끝난 작업과 쓰기 요청마다 Volume commit, 지역 `ap-southeast`·`GUILDOPS_MODAL_REGION`으로 바꿈, 요청 제한 900초, 그래프 한 번은 요청이 아니라 일꾼 스레드라 이 제한에 걸리지 않음, 모델 가설은 꺼짐 그대로), 진입점 `product/bin/guildops-modal check|checklist|deploy`. 작업은 `ingest_jobs`에 플랫폼이 쌓고 일꾼이 `ingest_files`에서 읽어 결과를 DB에 쓴다(10초 간격으로 확인). **min이 할 일:** (1) `pip install modal && modal token new`(계정·로그인). (2) Secret 만들기와 값 넣기: `modal secret create guildops-ax-agent GUILDOPS_JOB_TOKEN=<긴 무작위 값> GUILDOPS_JOB_DB_DSN=<ax-guildops 풀러 DSN> ANTHROPIC_API_KEY=<키>`. (3) `product/bin/guildops-modal deploy`(주소 `https://<작업공간>--guildops-ax-agent-serve.modal.run`이 나온다). (4) `curl <주소>/health`가 `{"ok":true}`인지 본다. (5) Vercel 프로젝트 `guildops`에 `GUILDOPS_JOB_URL`=그 주소, `GUILDOPS_JOB_TOKEN`=(2)와 같은 값을 넣고 다시 배포한다. 이미지 빌드가 Python 3.14를 거절하면 `modal_app.py`의 `PYTHON_VERSION`을 바꾼다. 처음 배포에서만 확인된다: 이미지 빌드, 지역 이름, `modal.concurrent` 데코레이터 순서.
**원격 적용 스크립트와 Supabase 링크 위치(min이 옮길 것).** `product/service/store.py`의 `linked_project_ref`는 `product/db/supabase/.temp`를 찾는데 Supabase 링크 상태가 아직 폴더 이동 전의 옛 자리(저장소 맨 위에 있던 링크 폴더의 `.temp`)에 있다. min이 그 링크를 `product/db/supabase/.temp`로 옮겨야 `product/bin/guildops-v07-apply`가 돈다(이 세션은 그 폴더를 열지 않았다).
**근거 이유 문장과 drift 막기(2026-11-29, 갈래 B, 브랜치 `feat/v3-b-rate-evidence`, PR #42로 main에 병합, 8844cd4).** 근거 이유·이슈를 한국어 문장으로 보이고, drift 그룹의 판매 합계 기록을 막는다. 근거 칸 지정 화면과 SQL 038은 min 판단으로 뺐다(옛 주 탭 고정 수는 마지막 총무 확인에서 거른다). 이전 근거 칸 지정 브랜치는 `backup/v3-b-rate-evidence-40e64da`에 남아 있다.

**판매 합계 되짚기 흐름(2026-11-29, 갈래 B, 브랜치 `feat/v3-b-derived-total`, PR #39).** 승인할 때 되짚은 수를 lift한 뒤 apply하고, 흐름 시험(`lib/data/derived-flow.live.test.mjs`)이 기록→승인→원장→은행→CSV를 실제 데이터베이스에서 맞춘다. 남음: 운영 데이터베이스에 037(`created_by`)을 적용하는 일은 min 또는 원격 적용 절차에서 한다. 원격 SQL은 이 PR에서 하지 않았다.

**보탐 기록 엔진 연결(2026-11-29).** 그룹 고르기와 값 입력, 레이아웃 기준 기록 본문, fixture 정리는 끝났다. 남음: 히트2형 품목 몫을 누구에게 줄지(min), 히트2·로드나인 레이아웃 검토 뒤 시험, 375px 화면 실제 확인.
**판매 합계 되짚기(2026-11-29, 갈래 A, 브랜치 `feat/v3-a-derived-rate`).** A 쪽은 끝났다: 시트가 설명하는 그룹만 `accepts_total`이고 `total`을 받아 결과값까지 엔진이 계산한다. 남음: (1) B 화면이 `accepts_total` 그룹에 판매 합계 칸을 보이고(`rate_reason`이 있으면 이유), `rate_not_lifted`를 만나면 승인자에게 lift(`POST /policy/lift`, `derived_by` 비율)를 먼저 보이고, 정책 화면이 `group: cut` 비율을 보여 `/policy/apply`로 바꾸게 한다. (2) min: 설명되지 않는 그룹(실제 시트의 근거 없음·한 수식에 숫자 여럿)의 수를 어디서 받을지, 히트2 `1/N`의 N 출처 확정, 기록이 이벤트 전체(기록에 없는 줄은 0)라는 규칙을 운영 규칙으로 올릴지.
**수식 안 숫자의 증거를 계속 찾기(2026-11-29, 갈래 A, 브랜치 `feat/v3-a-rate-evidence`).** A 쪽은 끝났다: 증거 패턴 목록·같은 증명·다시 올릴 때 이어받기와 `rate_drift`·모델 가리킴(기본 꺼짐, `GUILDOPS_RATE_HYPOTHESIS=1`일 때만). **남은 21그룹(로드나인 2, 히트2 1, 제우스 18)은 지금 풀지 않는다**(min 판단): 수는 고정값이고 그 그룹의 판매 합계 기록은 `rate_unexplained`로 거절한다. 근거 없는 옛 주 탭을 새 기록 대상으로 고르는 위험은 "마지막 총무 확인 검증 한 번에 따라 적용되도록" 맡긴다(min 판단, 아직 decisions 채택 아님이라 기록 대상을 최근 주 틀로 제한하는 고침은 하지 않는다). 총무가 근거 칸을 지정하는 화면·경로도 총무 부담이라 넣지 않았다(B의 #41 브랜치에 코드가 있음). 남음: B 화면이 `rate_reason`(`rate_drift` 등)과 이슈 `rate_unexplained`·`rate_drift`를 보인다. 새 패턴이 필요하면 `rate-evidence.v1.unapproved.json`에 검증기가 맞는 항목을 더하는 것이 첫 길이다.

**엔진 이전 2단계(2026-11-29).** Postgres 보상 기록은 작업 서버 엔진을 플래그 없이 쓴다. 남음: 히트2·로드나인 레이아웃 검토 뒤 기록 테스트, fixture 정리, 부재 구성원 몫 규칙(min).

**엔진 이전(2026-11-29, min 결정, 브랜치 `feat/v3-b-engine-split`).** 036으로 SQL 시트 공식 초안은 막았다. 남은 것: (1) 작업 서버 `POST /records/calc`·`/records/restore`(A가 만든다)에 face 클라이언트를 붙이고 플래그를 뺀다. (2) A의 `record_layout.json` 계약 확정 후 제우스·히트2·로드나인 기록 테스트(승인 전 기본값 = 시트, 승인 뒤 새 초안 = 엔진 정답, 원장·개인 은행·CSV). (3) fixture 몫을 엔진 결과와 맞추거나 시트 공식 몫을 fixture에서 숨기기.

**2차: 시트 그대로.** 새 세션은 먼저 [`goals/v2-handoff.md`](goals/v2-handoff.md)를 읽는다. 작업은 브랜치 `feat/v2-sheet-fidelity`의 초안 PR에 쌓는다. 흐름은 순차·결정론이고 사람 정지점은 엑셀을 모두 받은 뒤 최종 매칭 직전 한 번이다. 1차 화면 업데이트(UI-01~10, 04b, 14, 15a, 15b)는 PR #17로 합쳤다. 다음은 [2차 마스터 플랜](goals/v2-sheet-fidelity.md)의 F0 전수 조사 → F1 검사기 → F2 길드별 계산 정의 → F3 개인 은행·출금 요청 → F4 기능 분류 → F5 배포 가능이다. 잠금 변경은 2026-11-26 채택(D71–D75), 출금 D76, 사진 저장 D77(비공개 표), 엔진 D78(자체 구현). **F0 끝**(`python3 -m product.service.sheet_inventory`). **F1a 끝**(`python3 -m product.service.sheet_fidelity`, 세 워크북 틀린 칸 0, 결과는 `wiki/findings.md`). **F1c 끝**: 구글 시트 정답 벡터 625건 fail 0, QUERY, 빈 결과, 엄격 관문(`--strict`). 세 워크북 틀림 0, 막힘은 없는 탭 참조뿐(제우스 196, 로드나인 104). 2차 정답 사례도 끝(합계 723건 fail 0). F2a 끝(계산 정의·로컬 저장·쓸 때 부분 재계산, 세 워크북 사슬 검사 PASS, D80 엔진 하나). 없는 탭 규칙(구글 확인)과 적재 속도도 끝: **세 워크북 `--strict` PASS**(모든 수식 칸 검증, 모든 탭 적용 가능). 살림·조합·버림 분류 끝(`python3 -m product.service.triage --model local`, 노드·작업 단위 컨텍스트, 출력 스키마 강제, 표기 거절 0). 정지점 검토는 에이전트가 한다(D82): 세 길드 분류 확정(`product.service.packet apply-review --actor agent-review`), 사슬 검사 PASS. 머리글 가림은 허용 목록. **F4e 끝**: 추적 파일의 작업시트 탭 이름에서 개인 이름 접두를 뺐다. 제우스 작업시트는 `name_contains`로 검토에 둔다. 검사 `test_repo_has_no_known_nickname_tabname`. **남은 일은 세 갈래로 나눴다(D85, `goals/streams/README.md`)**: A `feat/v3-a-langgraph` ax-agent에 LangGraph·Anthropic API(D83, 오류·불일치 관리 설계), B `feat/v3-b-platform` 플랫폼 최종 기능·UX(공성을 보탐과 같은 분류 D84, 개인 은행·출금, 시트 계산 결과 연결, 오류 관리 화면, CSV), C `feat/v3-c-operator-chat` 총무 AI 대화창. 신생 길드 템플릿은 마무리 뒤(메모 PR). **min 결정:** Python 엔진 실행 위치(권장: 싱가포르 Python 작업 서버, README). 그 뒤 F2에서 계산 정의를 SQL로 옮긴다(D79, JS 엔진 없음). **min:** 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지 확인. 열린 화면 일: UI-16 임시 사진(D70·D77, A안), UI-11·12. UI-17은 F3에 흡수(보류). 화면 확인은 `npm run build` 뒤 `./product/bin/guildops-face start`(dev는 Node 26에서 500).

**비율 구조 후속(2026-11-28, 갈래 A → B).** 길드마다 비율 구조가 달라(제우스: 입력 칸 가중치 둘, 히트2·로드나인: 수식 안 숫자뿐) SQL 034는 전투력·참여 두 가중치만 안다. 다음 손은 B: `examples/ax-agent/ratio_cases/ratio_cases.json`의 세 모양 정답으로 승인된 비율이 길드마다 닿는지 시험하고 034를 키 목록으로 일반화한다. 새 기록 배치 `record_layout.json`과 작업 서버 `POST /records/calc`는 만들었다(계약은 `goals/streams/A-langgraph-ax-agent.md` 「연결 계약」). 다음 손은 B: B1b가 작업 서버의 `/records/calc`를 부르게 하고(그룹은 `group`/`content`로), SQL 시트 분배 대신 엔진 몫을 쓴다.

**갈래 A 진행**(`feat/v3-a-langgraph`, 인계 `goals/streams/A-langgraph-ax-agent.md`의 "진행"): A1 그래프 끝. `product/bin/ax-pipeline run --game G --guild S XLSX`가 아홉 노드를 한 번에 돌고 세 실제 워크북이 수동 확정과 같은 확정 해시에 닿는다. A2 Anthropic API 실행기 끝(`--model api`, 실제 키 호출은 크레딧 뒤). A3 검토 모델 끝(다 가려진 탭은 미정으로 남김). A4 오류·불일치 끝(재업로드·서비스 입력 우선, 종류표는 인계 문서, 채택 전 제안). A5 다른 양식 합성 세트 끝. A6 작업 서버 뼈대 끝(`product/bin/ax-pipeline serve`, 배포 안 함, 원격 표는 제안 SQL `ax-agent/jobserver/ingest_tables.sql`). D86–D90 채택(원문 전송, 묶음 셋·병렬, 자동 2회, 모델 비교, 임시 Modal) 뒤 A7–A10 끝(운영 안내서·화면 예시 `goals/streams/A-operator-guide-example.html`). A11 모델 비교 끝(기본 `sonnet-high`, 표는 `wiki/findings.md`). 세션 노트는 인계 문서 끝 "세션 노트 2026-11-27". D91 채택 뒤 A12–A15 끝: 시트를 칸째 DB로 옮기지 않고 확정 기능이 쓰는 것만 서비스 계획(`service_plan.json`)으로 증명 뒤 저장, 외부 값은 고정 입력 + 제공처 + 안내서, 없는 탭 참조는 AI 후보 → 결과가 그대로일 때만 고침, 엔진에 INDIRECT·OFFSET·이름 붙인 범위(구글 정답 v5). 남은 손: **B** 원격 `022_sheet_calc.sql`에 `calc_rules`를 더하고 기록 범위(`service_plan.records`)를 기록 표로 넣은 뒤 계산이 거기서 읽게 하기(그때 계산 표의 기록 입력을 뺌, 로드나인 75,590칸), **min** **min** Modal 계정·배포 준비 → 작업 서버를 "요청 안에서 그래프 실행"으로 바꿔 Modal에 올리기, 원격 `ingest_jobs`·`ingest_issues` 적용 여부. 모델 캐시는 폴더 이동 뒤 새 열쇠로 이었다(2026-11-28 min 지시, `wiki/findings.md`): `main` 코드·지금 팩으로 `--model cache` 세 길드 확정, 해시가 D91과 같다. 앞으로 노드 팩 글을 고치면 캐시가 다시 빗나간다. **제안(채택 전, D## 아님):** 작업 서버는 로컬 `product/bin/ax-pipeline serve`로 먼저 시험하고, 통과하면 Modal 웹 시험, Anthropic API 실제 호출도 그때 한다. 연결 계약 정리: A의 오류 종류(`ax-agent/pipeline/issues.py` 20종, `classification_failed` 포함)와 B가 적은 `ingest_issues.kind` 목록(8종, 이름이 다름)을 `027_ingest_jobs.sql` 만들 때 맞춘다. **A18(2026-11-28):** 실제 모델(`--model local`, Sonnet 높은 노력)을 빈 캐시로 새로 불러 세 워크북 한 번씩: 세 길드 `confirmed`·엄격·사슬 PASS, 저장 입력 206·75,963·8,639·증명 차이 0, 일회용 로컬 Postgres 왕복 PASS(`wiki/findings.md`). 서버에 올릴 컨텍스트 목록은 `ax-agent/jobserver/context_manifest.json`(`ax-agent/context_manifest.py --check`). 계약 어긋남은 B가 027 만들 때 맞춘다: `022`에 `calc_rules`·`array1`이 없고, `ingest_jobs` 상태·`ingest_issues` 종류·열 이름이 A 제안과 B 플랜이 다르다. 작업 서버가 `ingest_files`에서 파일을 읽는 SQL 030–039는 A의 다음 손이다. **A19(2026-11-28, min 답 반영):** 모델 호출이 모든 묶음에서 실패하면 `needs_review`(`classification_failed`)이고, 사람이 분류 단계만 다시 돌린다(`POST /jobs/{id}/rerun-classify {actor}`, CLI `ax-pipeline rerun-classify --job ID`). **B가 접수 화면(B3–B6)에 붙일 버튼 계약:** "분류 다시 실행" 버튼은 작업이 `needs_review`이고 오류 줄에 `classification_failed`(또는 `model_failed`)가 있을 때만 총무·승인자에게 보이고, 서버 간 토큰으로 위 엔드포인트를 불러 받은 `job_id`로 단계·상태를 다시 읽는다(202). 409 `detail`(`not_waiting_for_review`·`model_off`·`job_active`)은 문장으로, 404 `unknown_job`은 새로 고침으로 안내한다. 없는 탭 알림 겹침은 뺐고, 로드나인 저장 입력은 FALSE 체크박스 격자를 증명 가드로 빼 75,963 → 12,262가 됐다(`wiki/findings.md` 2026-11-28 두 번째). 발표 자료 `goals/streams/A-ax-agent-flow-deck.html`. min이 정할 것: 히트2처럼 같은 시트도 새 호출마다 바뀌는 항목(판매·입찰 ↔ 참여 기록)을 규칙으로 고정할지, FALSE 줄임을 D91 보충으로 채택할지. **A20(2026-11-28):** 히트2 분류 흔들림 조사. 흔들린 33개는 날짜마다 한 장씩인 지난 판매 기록 탭 11개(아이템·획득자·구매자·비용)로 "참여 기록"과 "판매·입찰"로 읽힌다. 분류 노드 팩 `feature_split.md`에 "자리의 뜻"·"결정 신호"를 넣어(제안, 채택 전) 히트2 새 호출 6번에서 33개가 모두 원본 보기(`guild.source`, 사람 검토와 같음)로 갔다. 로드나인·제우스 한 번씩 퇴보 없음. 남은 것: 잔액·메모 4개 항목이 사람 검토와 다르고 명단 탭이 가끔 원본 보기로 감, 모양 같은 탭의 자리가 다르면 막는 사후 검사는 아직 없음(`wiki/findings.md` 2026-11-28 히트2). FALSE 줄임은 min 지시로 유지(D91 보충 후보, 채택 전). **A21 계약(2026-11-28, B3–B4 빈칸):** 실행 폴더 `var/ax-pipeline/<길드>/runs/<run_id>/`에 `run.json`·`ingest_issues.json`·`operator_guide.json`(+html)이 상태와 상관없이 항상 생긴다(실패해도). `run.json`에 `origin`(`job`|`cli`)·`job_id`·`rerun_of`가 있고, "분류 다시 실행" 버튼은 `origin=="job"`·`status=="needs_review"`·`issue_summary.by_kind.classification_failed`(또는 `model_failed`)일 때 그 `job_id`로 `POST /jobs/{job_id}/rerun-classify`를 부른다(CLI 실행은 버튼 없음). 자세한 경로·모양은 인계 문서 연결 계약. **A22(2026-11-28, 제안·채택 전):** 서비스 기준 분류(자리 = 서비스가 그 정보를 어디에 쓰는가, 지난 판매 기록 → 원본 보기)와 길드 분배 정책 `distribution_policy`(제우스는 입력 칸 두 개 50/50이 조정 가능 비율, 히트2·로드나인은 비율이 수식 안 숫자라 lift 전에는 조정 불가). 작업 서버 `GET /policy/{길드}`·`POST /policy/apply`. B가 총무 비율 화면에서 쓰는 계약은 `ax-agent/feature-context/contracts/distribution-policy.v0.1.unapproved.json`. 다음 손: 수식 안 숫자를 입력 칸으로 옮기는 승인 절차(lift), 로드나인 회귀 몇 번 더, 묶음 화면의 원본 보기 탭 표시. 화면 `goals/streams/screens/A-*.png`, 발표 자료에 반영. **A23(2026-11-28, 제안·채택 전):** `POST /policy/lift`(수식 안 분배 숫자를 다른 승인자가 승인하면 입력 칸으로, 재계산 차이 0일 때만; B가 버튼을 붙인다), SQL 030(작업 서버가 `ingest_files`에서 업로드를 읽고 결과를 씀, 로컬 Postgres 시험, 원격 적용은 min이 말할 때)과 `GUILDOPS_JOB_DB_DSN` 저장소, 같은 모양 탭 사후 검사, 원본 보기 탭 묶음 수정. **min이 정할 것:** 운영 이미지에서 `psql` 대신 고정 버전 드라이버(psycopg)를 의존성에 넣을지. 실제 세 시트의 lift는 로컬 복사본에서 증명 차이 0으로 확인함(히트2 3개·로드나인 11개·제우스 10개, `wiki/findings.md`). 다음 손: 제우스 lift 증명이 약 73초라 작업 서버 시간 안에서 확인, 명단 탭의 가끔 원본 보기(히트2 2번 중 1번).

파운데이션 0.3.0. v0.7 플랜 13–20은 2026-11-24 끝났다. Vercel 프로젝트 `guildops`(root `product/face`, 지역 `sin1`). 운영 공개 주소는 2026-11-24 min 지시로 내렸고 미리보기만 있다(Vercel 로그인 필요). 공개 서비스 URL은 없다. 원격 `ax-guildops` 확인(2026-11-28, 감독 세션 읽기 쿼리): `guildops_v07` 표 37개, `019_hardening.sql`까지 적용됨. `022`–`025`와 `calc_rules`·`ingest_jobs`·`ingest_issues`는 원격에 없다. `020`·`021`은 UI-16·UI-17 플랜이 번호만 잡아 둔 것이고 파일이 없다. `026`–`029`는 B3–B6에서 만들 번호다. 원격 적용은 min이 말할 때. `public` 표는 그대로.

**갈래 C(총무 AI 대화창, 2026-11-30 PR #44로 main에 병합).** C1 엔진, C2 라우트(SSE 스트리밍·멈춤·재시도·첨부 제한·동시 턴 거절), C3 화면 `/g/[guild]/operator-chat`(375px 확인) 끝. 대화창 읽기 한도를 늘려 실제 세 워크북 모두 잘림 없이 읽고 가림 검사 유출 0(`wiki/findings.md`). 대화 모델은 Haiku(`claude-haiku-5-5`)로 준비만 했다. 플랫폼 `시트 넣기`(B)는 아직 옛 한도다(B가 `WORKBOOK_LIMITS`를 쓰면 된다). 다음 손은 min이 로컬 화면에서 실제 시트로 확인(모델 대화 포함), A 작업 서버가 생기면 `GUILDOPS_GRAPH_URL`로 바꿔 끝까지. 플랫폼 메뉴 연결·원격 저장은 나중. 연결 계약과 저장 정책 제안은 `goals/streams/C-operator-chat.md`.

1. **min:** Anthropic API 크레딧이 들어오면 Vercel의 `GUILDOPS_SCREENSHOT_BACKEND`(=off)를 지우고 미리보기를 다시 올려, 배포본 스샷 읽기(API 경로)를 한 번 실제로 돌린다. 그 전까지는 로컬 `claude -p`.
2. **min:** 게임 프로필 세 개(`unverified`)를 실제 게임과 대조한다.
3. **min:** 미리보기에서 실제 길드 시트를 시트 넣기로 올리고 초대 링크로 길드원을 들인다. `./product/bin/guildops-wire-db`는 실행할 때마다 비밀번호를 바꾸므로 그 뒤 다시 배포한다.
4. R04 점검의 면 쪽(플랜 21b)은 이 변경에 들어왔다. SQL 쪽(플랜 21a)은 다른 worktree다. 21a 원격 적용은 검증자.
5. 남은 작은 일: 세션 없는 시트 넣기 POST가 401이 아니라 400, 미리보기 로그에서 `[face_read]` 줄 확인.
6. Discord 로그인·멤버십은 백로그다(세션 표 provider `discord`).
7. `wiki/decisions.md`는 D91까지다(D86–D91: 원문 전송, 묶음, 자동 2회, 모델 비교, 임시 Modal, 칸째 적재 안 함). 임시 보관 구현은 `goals/plans/ui-16-temp-image-storage.md`(미실행)다.

### 3차 갈래 B (`feat/v3-b-platform`, `goals/streams/B-platform-final.md`)

2026-11-28 연결 브랜치 `feat/v3-b-wire`(PR 기준 `main`): 화면 고치기와 구성원 결과 표, 경매 아이템 사진 첨부, B1b 화면 연결(`GUILDOPS_FACE_SHEET_CALC=1`일 때만)을 넣었다. 계산이 맞지 않으면 초안을 만들지 않는다(`calc-unresolved`). **다음 손(2026-11-28, 3차):** 명단 변경의 계산 재계산(R99)과 Postgres 반려(R100)는 끝났다. 남은 것: (1) #34가 main에 들어가면 lift 승인 흐름을 비율 화면에 붙이고 main에서 apply 종단 시험을 다시 돈다. (2) 접수 SQL 흐름(업로드 → `ingest_files` → 작업 생성 → 재실행)은 #34의 030 뒤. (3) 얼굴 Postgres와 fixture 비교의 남은 차이: 봉인·마감 경매와 시작 잔액 요청을 scratch 시드에 넣기, 기간 표시는 픽스처 고정이라 차이로 보지 않는다(`goals/streams/face-parity-fixture-postgres-2026-11-28.md`). (4) 반려 실사 테스트는 계산 되돌리기 경로를 아직 돌리지 않았다(SQL 테스트는 토큰 반환까지). 원격 SQL 적용·배포·main 병합은 min이 말할 때.

2026-11-28 QA 후속과 min 결정 반영: POST 뒤 Location은 같은 출처 경로(`/g/…`). 입찰·정정·출금 거절(403·400)은 같은 화면 모달로 사유 한 문장을 보여 주고 돌아가기 링크를 둔다(상태 코드·원장 무변경, `RefusalGuard`). 낙찰 정정은 숨은 `synthetic-cancel`을 없애고 선택 사유 입력칸을 뒀다(비우면 사유 없이 기록). 스샷 획득 행은 읽은 이름이 명단과 정확히 같고 한 명일 때만 연결하고, 없거나 동명이면 미정이라 총무가 명단 id로 고른다(추정 없음, R76). 남은 것: PR #26 병합은 min이 결정한다. 4번의 실데이터 확인은 로컬 실제 워크북에서 아직 하지 않았다. 5번(모델 분류 실패 재실행)은 갈래 A 몫이다.
2026-11-28 계약·B3·B4·B5(LIVE): 026 `calc_rules`, 027 `ingest_jobs`·`ingest_issues`(A의 표와 20종 카탈로그에 맞춤, 원격 미적용). B3 LIVE 결과 표(세 길드 모두 화면에 나옴: 제우스·로드나인·히트2), B4 접수 작업 패널과 다시 분류 버튼(작업 번호가 있을 때만), B5 CSV 네 종류(포스트그레스는 501). 지난번 미완 둘(아이템 전달·시작 잔액 모달, 스샷 모름 선택)은 고쳤다. 남은 것: B6 전부(임시 사진·내판가·메모 날짜, 029), B1b(새 보상 → 계산 정의 탭 → 재계산), 포스트그레스 바인딩 읽기·CSV(028), 원격 SQL 022–027 적용은 min 확인 뒤에만. 답: ax-agent 결과는 로컬 LIVE 화면에 나온다. 원격 DB 경로는 아직 없다.
2026-11-28 2차 이어서(B6·B1b·Postgres): 029 임시 사진(24시간, 확인 썸네일, 정리 경로)·아이템 내판가/종류/수량·메모 날짜와 출처, 028 포스트그레스 B3 읽기·CSV(로컬 실제 적재와 LIVE 개수 같음), B1b 핵심(합성 시트에서 기록 → 엔진 재계산 → 미정 시 되돌림). 남은 것: 경매 사진 붙이기·경매 카드 썸네일 화면(gap), B1b 얼굴 연결과 세 실제 길드의 배치(A 검토 뒤), 크론 설정(min 확정 뒤), 원격 SQL 022–029 적용(min 확인 뒤에만, 지금 하지 않음).
2026-11-28 PR #29 마무리: 접수 화면과 작업 패널을 375px(iframe 없이 DevTools로 실제 폭)과 1440px에서 확인했다. 패널 여백만 고쳤다. 다음 손(이 PR 밖): 경매 사진 붙이기와 경매 카드 썸네일(사진 함수는 있고 화면이 없다), B1b 얼굴 연결(recordAttendance가 record_calc를 부르고 배치 없으면 초안을 만들지 않는 규칙)과 세 실제 길드의 배치(A 검토 뒤).
2026-11-28 분배 비율(브랜치 `feat/v3-b-ratio`, PR 기준 `feat/v3-b-platform`): A의 `distribution-policy` 계약(v0.1 제안)을 따른다. 총무 화면은 비율 칸을 보이고 조정 초안을 만든다(합 100, 조정 가능 칸만). 다른 승인자는 작업 서버 반영 뒤에만 승인이 기록된다. 구성원은 승인된 판과 근거만 본다. 남은 것: 작업 서버의 실제 `/policy/apply` 응답 연결(지금은 서버 없음이면 승인 503), 작업 서버 `GET /policy/{guild}` 연결(지금은 DB에 남은 첫 시트 판을 기본값으로 쓴다). 비율은 역할 가중치, 길드원별 몫은 정산 코드, 포스트그레스 쪽 화면 확인, 그리고 판 생성 첫 판(origin sheet 가져오기)은 A의 문서가 들어온 뒤에 한다.

B1 끝(공동 콘텐츠 보상, D84, `023_content_kind.sql` 원격 미적용). B1c 끝(참여 기록: 총무 `명단 기록`·구성원 `참여 내역`). B1d 끝(명단 작성 중·확정, 신규 인원 총무 승인, `024` 원격 미적용). B2 끝(개인 은행·출금 요청·처리함·사후 확인·시작 잔액, `025` 원격 미적용, UI-17 흡수). 생성 문서·CI 끝(`check/docgen.py`·`docsite.py`, HTML 사이트 `wiki/sources/docs/generated/site/`, `.github/workflows/docs.yml`; PR마다 `--write`, 통합 브랜치는 자동 갱신). **min:** 통합 브랜치 보호에서 GitHub Actions 봇 푸시를 막고 있으면 자동 갱신 단계가 실패한다 — 허용하거나, 병합한 사람이 `--write`로 맞춘다(AGENTS "최종 반영" 3). 병합을 막는 필수 검사로 `docs / check`를 걸지는 min이 정한다. 폴더 이동 끝(min 지시): 맨 위 `product/`·`ax-agent/`·`examples/`·`check/`·`.github/`·`wiki/`·`goals/`, 지도 `python3 check/relayout.py --map`. 원본 worktree의 추적 안 되는 Supabase 링크 상태 폴더(`.temp`, 옛 자리 그대로 남는다)는 `product/db/supabase/.temp`로 옮긴다(`product/bin/guildops-wire-db`가 거기서 읽는다). 갈래 A·C는 이 브랜치와 합친 뒤 `python3 check/relayout.py --rewrite <자기 파일…>`과 `--check`(`goals/streams/README.md` 9). **min:** 세 게임 패치 요일·시각(`product/face/lib/games/calendar.js`, 없으면 월요일 00:00 KST로 계산하고 미확인 표시). 2026-11-27 min 지시로 이 갈래는 Grok 위임 없이 감독 세션이 직접 구현한다. **2026-11-27 min: 갈래 B는 여기서 일단 마감하고 `main`에 병합했다(PR #22, 2차 #18 내용 포함). Vercel 루트는 `product/face`, main 미리보기 재배포.** 갈래 A PR #21은 2026-11-28 `main`을 합치고(폴더 이동 충돌은 `check/relayout.py --rewrite`·`--check`로 풂) `main`에 병합됐다. 갈래 C PR #20은 아직 기준이 `feat/v2-sheet-fidelity`이고 지금 합치지 않는다(min). 로컬 Postgres에서 001–025 적용·SQL 테스트 48개·면 데이터 층 흐름 통과(`product/db/v07/README.md`). ax-agent(갈래 A)를 마무리한 뒤 min이 최종 QA·기능 점검을 하고, 그 결과로 이어 간다. 그 뒤 다음 손 순서: B3 시트 결과 고정 자리, B4 작업·오류 화면, B5 CSV, B6 임시 사진·내판가 칸·메모 날짜. B1b 새 보상 기록 → 길드 계산 정의 기록 탭 → 엔진 재계산 → 초안 금액(`goals/plans/v3-b1b-record-to-sheet-calc.md`)은 ax-agent(갈래 A)가 끝난 뒤(min). 원격 SQL(`022`–`025`, 앞으로 `026`–`029`) 적용·배포는 min이 말할 때.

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
| Supabase | 조직 `guildops`, 프로젝트 `ax-guildops`. `public` 표 26개. v0.7 스키마 `guildops_v07` 표 54개·함수 87개, `037`까지 적용(2026-11-29, `022`–`037`을 파일마다 한 트랜잭션으로, 로컬 001–037과 같음, RLS 없는 표 0개). `serve --remote`가 `public`을 읽고 쓴다. | Discord 멤버십 RLS는 백로그. `007`·`008` 원격 적용은 검증자. 토큰은 저장소와 채팅에 붙이지 않는다. |
| Discord | 연결하지 않았다. | 백로그. 로그인과 봇은 사람 승인 뒤에 별도 플랜으로 연다. |
| Vercel | 프로젝트 `guildops`(root `product/face`, `sin1`). 운영 주소는 내렸고 미리보기만. | 환경변수 `GUILDOPS_DATABASE_URL`(wire 스크립트), `GUILDOPS_SCREENSHOT_BACKEND=off`, `GUILDOPS_FACE_LIVE=0`. |

## 아직 하지 않는 일

실제 XLSX 셀·스크린샷의 저장소 적재, Discord OAuth, 봇, 공식 게임 API 클라이언트, 시세 크롤링, 다른 Supabase 프로젝트 생성, 측정값 발표. Vercel 배포는 v0.7 플랜 15가 오기 전에는 만들지 않는다. 로고와 토스 SDK는 가져오지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다. 포트폴리오 `control/BACKLOG.yaml` 측정 DoD를 이 저장소에서 완료로 표시하지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
