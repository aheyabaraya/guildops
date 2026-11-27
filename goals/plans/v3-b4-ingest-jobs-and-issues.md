# v3-B4 · 작업 서버 연결(Next 쪽)과 오류·불일치 관리 화면

갈래 B(`goals/streams/B-platform-final.md` 4·5번). B1–B3 위에 쌓는다. 작업 서버(FastAPI + LangGraph)와 그래프는 갈래 A다. 이 플랜은 **표(B 경계 `product/db/v07/`)와 Next 쪽**(작업 넣기, 진행 상태, 결과·오류 읽기, 총무 처리 버튼)만 만든다. 표 열 이름은 A 인계 문서 `goals/streams/A-langgraph-ax-agent.md`의 "연결 계약"에 같이 적혀 있다(A는 이 열에 쓴다).

## 정해진 것
- 흐름(README 권장안, D68): 총무 업로드 → Next가 원본 파일을 비공개 표에 두고 `ingest_jobs`에 작업을 넣는다 → 작업 서버가 가져가 그래프 실행 → 결과·검사·분류·불일치를 DB에 씀 → Next는 읽기만.
- 작업 서버가 아직 없으므로 지금 작업은 `queued`에 머문다. 화면은 그것을 정직하게 `대기 중 · 계산 서버 연결 전`으로 보인다. 그 사이 기존 `시트 넣기`의 1차 JS 분류기는 **그대로** 돈다. 그 길드에 `done` 작업과 확정 바인딩(B3 `service_bindings`)이 생기면 시트 넣기 화면은 그래프 결과(바인딩 요약)를 먼저 보이고 1차 분류 결과는 `이전 방식 분류`로 접는다.
- 오류·불일치 항목은 값·이름 없이 종류·탭·칸 주소·개수만 가진다. 총무·승인자만 본다. 구성원에게는 개수도 없다.
- D72: 시트 고유 기준(`siege_distribution`, `tax`, `points`)에 걸린 항목에는 `기본값 사용`을 **주지 않는다**(서비스 규칙으로 시트 기준을 대신하지 않는다).

## 읽지 않는다
`var/`, `*.xlsx` 실제 파일, 스크린샷, `.env`, 토큰, `~/Downloads`. 테스트는 합성 xlsx(기존 `product.service.test_local_service._xlsx_book` 또는 face 테스트의 합성 워크북 생성기)만.

## 작업 A — SQL `product/db/v07/027_ingest_jobs.sql` (새 파일만, 원격 적용 안 함)
1. `ingest_files`: `id uuid pk`, `guild_id`, `sha256 text not null`, `bytes bytea not null`, `size_bytes int check (<= 10485760)`, `uploaded_by uuid`, `uploaded_at timestamptz default now()`, `delete_after timestamptz not null`(작업 끝 + 24시간, 기본 업로드 + 7일). RLS 켜고 앱 역할에 select 권한 **없음**(쓰기·삭제는 함수로만). D70·D77의 비공개 표와 같은 원칙.
2. `ingest_jobs`: `id uuid pk`, `guild_id`, `file_id uuid`(복합 FK), `status text check in ('queued','running','stopped_for_review','applying','done','failed','cancelled')`, `step text null`(그래프 노드 이름, 자유 글 아님: check `step ~ '^[a-z_]{1,40}$'`), `progress int check 0..100 default 0`, `error_code text null`(check `^[a-z_]{1,60}$`), `attempts int default 0`, `requested_by uuid not null`, `requested_at`, `started_at`, `finished_at`, `worker text null`, `binding_id uuid null`(완료 시 B3 바인딩), `unique(guild_id,id)`. 길드당 활성(`queued`,`running`,`applying`) 작업 하나(부분 unique).
3. `ingest_issues`: `id bigint identity`, `guild_id`, `job_id uuid null`(복합 FK), `kind text check in ('wrong_cell','calc_refused','missing_tab','unresolved','source_only_tab','reupload_diff','service_sheet_drift','model_failed')`, `feature text null`, `tab text null`, `cells text null`(주소만, check `^[A-Z0-9:,$]{0,200}$`), `count int not null default 1 check (>=1)`, `severity text check in ('block','warn','info')`, `guild_applies boolean not null`, `message_code text not null`(check `^[a-z_]{1,60}$`), `retry text check in ('auto','manual','none')`, `status text check in ('open','resolved','kept_source','use_default','dismissed') default 'open'`, `resolved_by uuid null`, `resolved_at`, `resolution_note text null`(200자 이하), `created_at`. RLS.
4. 함수(`security definer`, `app.user_id`=`p_actor`, 역할 확인, `audit_events` 한 줄):
   - `enqueue_ingest_job(p_guild, p_actor, p_sha256, p_bytes bytea) returns uuid` — 총무만. 크기 상한, 활성 작업이 있으면 `job_already_active`. 같은 sha256의 `done` 작업이 있으면 새 작업 없이 그 id(`duplicate_workbook` 표시는 화면이).
   - `cancel_ingest_job(p_guild, p_actor, p_job)` — 총무, `queued`만.
   - `ingest_jobs_read(p_guild, p_actor) returns jsonb` — 총무·승인자: 최근 20개 `{id,status,step,progress,error_code,requested_at,started_at,finished_at,issue_counts:{block,warn,info}}`. 파일 바이트·sha256 전체는 내보내지 않는다(앞 8자만).
   - `ingest_issues_read(p_guild, p_actor, p_status text) returns jsonb` — 총무·승인자.
   - `resolve_ingest_issue(p_guild, p_actor, p_issue, p_action text, p_note text)` — 총무만. `p_action` ∈ `keep_source`(→`kept_source`), `use_default`(→`use_default`; `feature`가 `siege_distribution`·`tax`·`points`이면 `sheet_native_no_default`로 거절, `kind`가 `source_only_tab`·`missing_tab`·`unresolved`일 때만), `dismiss`(→`dismissed`, `severity='block'`이면 거절 `blocking_issue`, 이유 필수), `reopen`. 재업로드는 상태를 바꾸지 않고 시트 넣기로 보낸다(화면 링크).
   - 작업 서버용 가져가기·갱신 함수는 **A가 만든다**(SQL 번호 030–039, A 연결 계약). 이 파일은 표와 Next 쪽 함수만.
   - `purge_ingest_files()` — `delete_after` 지난 파일 삭제(호출 주기는 배포 때).
5. `check/check_v07_schema.py` 단언(새 표 RLS, `ingest_files` 앱 select 없음, 활성 작업 부분 unique, kind·status check, 자유 글 열 정규식 check, `sheet_native_no_default`), 적용 목록 추가(적용 안 함).

## 작업 B — 스토어 (픽스처·포스트그레스)
- `product/face/lib/data/ingest-fixture.js`·`ingest-postgres.js`(신규), 각 store에 spread. 메서드: `enqueueIngestJob`, `cancelIngestJob`, `listIngestJobs`, `listIngestIssues`, `resolveIngestIssue`. 픽스처는 SQL과 같은 규칙·오류 코드. 픽스처 시드: g-zeus에 합성 `done` 작업 하나와 그 작업의 합성 이슈 다섯(`calc_refused`+`siege_distribution` block, `missing_tab` warn, `source_only_tab` warn, `unresolved` warn, `reupload_diff` info). 탭 이름은 `synthetic-tab-1` 같은 합성.
- 테스트 전용 픽스처 훅으로 작업 상태를 바꾸는 경로를 두지 않는다(실제 작업 서버가 하는 일). 픽스처 시드로만.

## 작업 C — 경로·화면
- `product/face/app/g/[guild]/jobs/route.js`: `POST` `action=enqueue`(multipart 파일 하나, 기존 `product/face/lib/intake/parse.js`의 크기·zip 검사 `rejectUpload` 재사용, 총무, CSRF) / `action=cancel`; `GET ?format=json` 총무·승인자에게 작업 목록 JSON(진행 표시 폴링용, 다른 역할 404).
- `product/face/app/g/[guild]/issues/route.js`: `POST action=keep_source|use_default|dismiss|reopen`(총무, CSRF, 같은 길드). 오류 코드 → notice: `sheet_native_no_default` `시트 고유 기준은 기본값으로 바꿀 수 없어요.`, `blocking_issue` `막는 항목은 넘길 수 없어요. 다시 올리거나 원본 보기로 두세요.`
- 시트 넣기(`area=intake`) 위쪽에 섹션 `계산 서버 작업`(`id="ingest-jobs"`): `계산 서버로 보내기` 업로드(기존 업로드 폼과 따로, `id="ingest-enqueue"`), 작업 줄(상태 라벨 `대기 중`/`계산 중 · <단계>`/`확인 대기`/`적용 중`/`끝`/`실패 · <코드>`/`취소됨`, 진행 막대 `role="progressbar"` + 글자 %, 이슈 개수). 진행 중이면 작은 클라이언트 컴포넌트가 10초마다 `GET jobs?format=json`으로 줄만 갱신(JS 없으면 새로고침 링크). 작업 서버 연결 전이면 `계산 서버 연결 전이라 대기해요.` 한 줄.
- 총무 영역 `처리함`(B2 `area=tasks`)에 네 번째 탭 `시트 오류`(`id="ingest-issues"`): 종류별 묶음, 줄마다 종류 라벨(`틀린 칸`, `계산 거절`, `없는 탭`, `미정`, `원본 보기만`, `재업로드 차이`, `서비스·시트 어긋남`, `모델 실패`), 탭·칸 주소·개수·적용 여부(`길드 적용 중`/`적용 안 함`), 그리고 할 수 있는 일 버튼만(`다시 올리기` 링크, `원본 보기로 두기`, 허용될 때만 `기본값 사용`, info만 `넘기기`(이유)). 승인자는 같은 목록을 읽기만(`반영 대기` 화면 아래 개수 링크).
- `message_code` → 한국어 한 줄은 `product/face/lib/ingest/messages.js` 한 곳(모르는 코드는 `확인이 필요해요`).
- 375px 한 열, 버튼 44px, 기존 토큰.

## 완료 조건 (나쁜 경우를 실패시키는 테스트)
새 파일 `product/service/test_face_ingest.py`(`NextFaceTest` 상속):
- `test_enqueue_creates_queued_job_operator_only` — 총무 합성 xlsx 업로드 → 작업 목록에 `대기 중` 한 줄. 구성원·승인자 POST 403, 다른 길드 404.
- `test_second_active_job_is_refused` — 대기 중에 다시 보내면 거절 notice, 작업 수 그대로.
- `test_oversize_or_non_xlsx_is_rejected_before_enqueue` — 상한 초과·zip 아님 → 4xx, 작업 없음.
- `test_jobs_json_hides_file_and_member` — JSON에 파일 바이트·sha256 전체 없음, 구성원 GET 404.
- `test_issues_visible_to_staff_only_without_values` — 총무·승인자 화면에 이슈 종류·주소·개수, 구성원 화면·응답에 `ingest-issues` 없음.
- `test_sheet_native_feature_refuses_default` — `siege_distribution` 이슈의 `use_default` POST → 거절, 상태 그대로.
- `test_blocking_issue_cannot_be_dismissed` — block 이슈 dismiss 거절, info는 이유 있으면 `dismissed`.
- `test_keep_source_marks_issue` — `원본 보기로 두기` 뒤 상태 `kept_source`, 다시 열기 가능.
- `test_js_classifier_kept_until_graph_result` — 작업이 `queued`뿐인 길드의 시트 넣기에는 1차 분류 화면이 그대로, `done`+바인딩이 있는 g-zeus 픽스처에는 바인딩 요약이 먼저 나온다.
JS: `product/face/lib/ingest/messages.test.mjs`(모든 kind 라벨, 모르는 코드), 진행 표시 순수 함수.
SQL: `python3 check/check_v07_schema.py` 통과.
기존 전부 + 이전 B 테스트 파일들, `cd face && npm test && npm run build`, 문서·매핑 검사. 기존 단언 약화 금지.

## 금지 범위
- 작업 서버·그래프·이슈를 만드는 분석 로직(갈래 A), 대화창(갈래 C).
- 금액·승인·원장 규칙, 기존 시트 넣기(1차 분류기) 동작 변경(접기 표시만).
- 기존 SQL 수정, 원격 SQL 적용, 배포, `VERSION`·계약 JSON, 문서, commit/push.

## 완료 보고
변경 파일, 실행 명령과 결과, 바꾼 기존 단언, 026 원격 미적용, 새 gap.
