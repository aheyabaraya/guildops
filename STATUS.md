# GuildOps 현재 상태

목적과 분리한다. 목적은 `wiki/sources/vision/PURPOSE.md`이다. 이 파일은 매 PR마다 고친다. 지나간 PR 이력은 `CHANGELOG.md`, 다음 손은 `NEXT.md`다.

갱신: 2026-11-30(플랜 23 웹 업로드 대기열 PR, 병합 전). 열린 PR은 병렬 세션마다 바뀌므로 GitHub에서 본다.

| 항목 | 지금 |
| --- | --- |
| 워크스페이스 | 기존 GuildOps CORE 케이스의 작업 공간. 네 번째 포트폴리오 프로젝트가 아니다. |
| 파운데이션 버전 | `0.3.1` (`VERSION`, 2026-11-25 플랜 21 보안 강화). 계약 파일 `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.3.1.json`(규칙은 0.1.0-unapproved와 같고 버전 표기만 다름). 이전 `0.2.8` 계약 파일은 기록으로 남김 |
| 기준 문서 | GuildOps AX v0.4, 기준일 2026-11-20. 면 추가본 v0.5. 스택 추가본 v0.6. 방향 추가본 v0.7(2026-11-24, D50–D60, min 채택). 화면 설계 `wiki/sources/docs/SCREEN_DESIGN.md` 채택. DB 설계 `wiki/sources/docs/DB_TENANCY_v0.7.md`. 플랜 14가 `product/face/`를 그 화면에 맞췄다. |
| 매핑 계약 | `0.1.0-unapproved`. min 승인 전인 초안이며 Phase 0 잠금이 아니다. |
| 결정 | `wiki/decisions.md` D91까지. 2026-11-29–30 작업(되짚기 계산식·뗄 비율, "기록 = 그 주 이벤트 전체", FALSE 줄임, 몫이 원 단위로 안 떨어질 때 초안 안 만듦)은 제안이며 채택 전이다. |
| 출시 | Vercel 프로젝트 `guildops`(root `product/face`, 지역 `sin1`). 운영 공개 주소는 2026-11-24 min 지시로 내렸고 미리보기만 있다(Vercel 로그인 필요). 공개 서비스 URL은 없다. 작업 서버 주소(`GUILDOPS_JOB_URL`)는 아직 Vercel에 없다. |
| 작업 서버 | `ax-agent/jobserver/`(FastAPI + 작업 일꾼). 로컬은 `product/bin/ax-pipeline serve`. Modal 호스팅 설정 `ax-agent/jobserver/modal_app.py`와 진입점 `product/bin/guildops-modal check|checklist|deploy`가 있고(D90, 한 컨테이너, Volume `/data`, 쓰지 않을 때 컨테이너 0개) **배포는 하지 않았다**. 비밀 연결 `product/bin/guildops-wire-worker`(DB 로그인 역할 `guildops_worker_login`, Modal Secret, Vercel 토큰)는 있고 원격에서 아직 돌리지 않았다(시험 17개, 로컬 Postgres 4개 포함). 플랜 23(병합 전): 웹 업로드가 `ingest_enqueue_upload`(SQL 038, 원격 미적용)로 `ingest_files`·`ingest_jobs`에 쌓이고, 면이 `POST /jobs/wake`를 한 번 부른다. 깨우기는 `ingest_requeue_stale(10)`·`ingest_files_expire()` 뒤 대기열을 요청 안에서 780초까지 비운다(일꾼 스레드와 잠금 하나). 로컬 버리는 Postgres·로컬 `serve`·합성 시트로 업로드 → 작업 → 분석 결과 → 패널까지 확인. Modal에서의 동작은 배포 뒤 확인. |
| 시트 분석(ax-agent) | `product/bin/ax-pipeline run`(LangGraph 아홉 노드)이 세 실제 워크북을 확정까지 돈다. 확정 해시가 수동 확정과 같다. 저장은 확정 기능이 쓰는 것만(D91, 증명 차이 0). 분배 정책·lift(`/policy/*`), 기록 배치와 엔진 분배(`/records/calc`·`/records/restore`), 판매 합계에서 수식 안 숫자 되짚기와 근거 패턴(로드나인 8그룹 중 6 증명, 남은 그룹은 고정값이고 판매 합계 기록은 `rate_unexplained`로 거절), 다시 올릴 때 이어받기·`rate_drift`. 모델 가설 단계는 기본 꺼짐. Anthropic API 실행기는 있고 실제 키 호출은 크레딧 뒤. `product/bin/ax-pipeline test` 153개·54개(작업 서버 쪽은 로컬 Postgres DSN이 있을 때, 플랜 23 브랜치) 통과(2026-11-30). 개수는 `wiki/findings.md`. |
| 플랫폼(면) | 공동 콘텐츠 보상(보탐·공성), 참여 기록, 명단 작성 중·확정, 개인 은행·출금·시작 잔액, 시트 결과 표·접수 작업 패널·CSV, 임시 사진(24시간)·내판가·메모 날짜, 분배 비율 화면과 승인(lift → apply), 시트 공식 분배는 작업 서버 엔진만(036), 판매 합계 칸과 근거 이유 문장, `rate_drift` 그룹 기록 막기, 원 단위로 안 떨어지는 몫은 초안 없음(`amount_not_whole`). 끝난 경매 추첨 검증 칸(시드·해시·다시 계산하는 법, 마감 전에는 어디에도 없음), fixture 화면의 돈 숫자는 원장을 읽는다. `cd product/face && npm test` 331개 중 326 통과·0 실패·5 건너뜀(실사 시험, 2026-11-30, 작은 화면 마무리·플랜 23·떠 있는 대화창 합침). |
| 총무 AI 대화창 | 플랫폼 길드 화면 오른쪽 아래 떠 있는 창(총무·승인자만, 구성원에게는 런처 없음)과 전체 화면 `/g/[guild]/operator-chat`. 엔진·라우트·화면, 허용 어휘 가림(Python과 같은 벡터), 그래프는 가짜(작업 서버 연결 전), 대화 모델 Haiku. 2026-11-30 로컬 `claude -p`로 떠 있는 창 브라우저 확인(1440px·375px). 배포 모델 경로(작업 서버)는 아직. |
| 폴더 | 맨 위가 곧 묶음: `product/` 제품, `ax-agent/` AX 에이전트, `examples/` 예시·합성, `check/`·`.github/` 검사·CI, `wiki/` 문서(`wiki/sources`), `goals/` 플랜. 지도·검사 `check/relayout.py`. |
| 생성 문서·CI | `check/docgen.py`가 `wiki/sources/docs/generated/`(기능 지도·유저 플로우·DB 아키텍처·코드 트리, HTML 사이트 `site/`)를 만든다. CI `.github/workflows/docs.yml`: PR·작업 브랜치는 검사, 통합 브랜치 `main`은 반영 때마다 자동 갱신. |
| 전용 데이터베이스 | 조직 `guildops`의 프로젝트 `ax-guildops`. `public` 표 26개(`serve --remote`가 씀). v0.7 테넌트 스키마 `guildops_v07`은 `001`–`037` 적용(2026-11-29 `022`–`037`을 파일마다 한 트랜잭션으로, 표 54개·함수 87개가 로컬 적용본과 같고 RLS 없는 표 0개, 원격에는 SQL 시험을 돌리지 않음). Next 면 postgres 백엔드는 `guildops_v07`만 읽고 `guildops_app` 역할로 RLS를 탄다. 기본 `serve`는 SQLite. `product/bin/guildops-v07-apply`는 Supabase 링크가 `product/db/supabase/.temp`에 있어야 도는데 아직 옛 자리다(min이 옮김). `aheyabaraya_prod`는 쓰지 않았다. G1–G2는 열린다. G3·G4는 진행. G17은 zip·이미지 상한만 부분 닫힘. G41·G42는 닫혔다. |
| 측정 | 처리 시간, 매핑 적중, 비용, 사용자 신뢰에 대한 측정값은 없다. |
| 구현된 실행 파일 | 매핑 제안 계약 검사. 합성 시트 3종을 검사 뒤에 승인하는 로컬 파이프라인. 균등 분배, 잔여금, 원장, 정정, 길드 범위 조회. 어댑터가 전투력·포인트·은행 후보를 스펙 필드로 뽑고 원장에 넣지 않는다. `product/bin/guildops serve`는 7일 대시보드다. 시트는 연결과 기록 POST에만 연다. 챗봇은 칸 요약으로 답하고 승인을 거절한다. 로컬 Next 면은 `./product/bin/guildops-face`다. `python3 -m unittest product.service.test_next_face`가 그 서버를 호출한다. 작업 화면은 `faceRead` 한 번이다. 데이터 층은 `product/face/lib/data/`(fixture / postgres)다. 배포 쿠키 `__Host-go_session`(로컬 `go_session`, 14일)과 `requireGuildRole`이 권한을 판정한다. postgres 트랜잭션은 `set local role guildops_app` 뒤에 `app.user_id`를 싣는다. `GET /invite`는 확인만 하고 `POST /invite`가 세션을 만든다. 다른 길드 멤버의 길드 읽기는 404다. 데모 길드는 세션 없이 읽는다. 서비스 관리자만 `/admin/usage`에서 모델 호출 합계를 본다. 길드 역할은 404다. 구성원에게 오늘 보탐 폼과 초안 금액이 없고, 홈과 은행은 한 응답에 같이 없다. 총무 보탐은 분배 방식을 고르고 시스템이 초안을 계산한다. 작성자와 다른 승인자가 원장에 넣는다. 시트가 없으면 참석을 이 화면에 남기고, 세 길드 워크북 이름의 시트는 `python3 -m product.service.convert_local`이 `var/`에만 옮긴다. 총무는 참여·아이템·전투력 사진을 올리고 확인한 줄만 남긴다. 사진은 비공개 표에 24시간만 두고 지운다(D70, 정리는 다음 업로드 때와 `/api/purge-images`). 닉네임은 저장소와 화면 문구에 없다. 원격 표 이름은 `python3 check/check_remote_schema.py`가 SQLite·Prisma·적용 SQL을 맞춘다. v0.7 테넌트는 `python3 check/check_v07_schema.py`와 `./product/bin/guildops-v07-apply`다. 시트 MCP는 참석·내판 칸만 쓰고 원장 반영 도구는 거절한다. 세션 묶음 아홉 노드는 `python3 ax-agent/check_session.py`가 검사한다. PR 문서·버전은 `python3 check/check_pr_docs.py`가 검사한다. 공개 URL은 없다. |
| 플랜 | 끝난 플랜은 `goals/archive/plans/`(01–21, UI-01–17 중 끝난 것, v2 F0–F4e, v3 B1–B6, 2026-11-30 정리). 열린 것은 `goals/README.md`: v2 F5(배포 가능), UI-11·UI-12, R02 게임 프로필 확인, 신생 길드 템플릿 메모. 점검 보고 `goals/reports/`(R03, R04). |

`examples/db/draft/schema.sql`은 로컬 슬라이스가 쓰는 초안이다. min이 승인한 Phase 0 잠금이 아니다. `DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본은 아직 없다.

원본 설계서 부록의 셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

기계가 읽는 버전은 `VERSION`과 `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.3.1.json`이 같아야 한다. 검사기가 어긋남을 실패로 본다.
