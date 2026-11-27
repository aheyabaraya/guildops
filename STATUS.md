# GuildOps 현재 상태

목적과 분리한다. 목적은 `sources/vision/PURPOSE.md`이다. 이 파일은 매 PR마다 고친다.

| 항목 | 지금 |
| --- | --- |
| 워크스페이스 | 기존 GuildOps CORE 케이스의 작업 공간. 네 번째 포트폴리오 프로젝트가 아니다. |
| 파운데이션 버전 | `0.3.1` (`VERSION`, 2026-11-25 플랜 21 보안 강화). 계약 파일 `model-context/contracts/mapping-proposal.foundation-0.3.1.json`(규칙은 0.1.0-unapproved와 같고 버전 표기만 다름). 이전 `0.2.8` 계약 파일은 기록으로 남김 |
| 기준 문서 | GuildOps AX v0.4, 기준일 2026-11-20. 면 추가본 v0.5. 스택 추가본 v0.6. 방향 추가본 v0.7(2026-11-24, D50–D60, min 채택). 화면 설계 `sources/docs/SCREEN_DESIGN.md` 채택. DB 설계 `sources/docs/DB_TENANCY_v0.7.md`. 플랜 14가 `face/`를 그 화면에 맞췄다. |
| 매핑 계약 | `0.1.0-unapproved`. min 승인 전인 초안이며 Phase 0 잠금이 아니다. |
| 출시 | Vercel 프로젝트 `guildops`(root `face`, 지역 `sin1`). 운영 공개 주소는 2026-11-24 min 지시로 내렸고 미리보기만 있다(Vercel 로그인 필요). 공개 서비스 URL은 없다. |
| 2차 시트 그대로 | 브랜치 `feat/v2-sheet-fidelity`, 초안 PR #18. 잠금 변경 D71–D75 채택, D76–D78. F0 전수 조사 도구 `python3 -m service.sheet_inventory` 있음(`service.test_sheet_inventory` 15개). 세 실제 워크북 결과는 `var/`에만 있고 개수는 `wiki/findings.md`. F1a 수식 엔진(`service/formula/`)과 검사기 `python3 -m service.sheet_fidelity` 있음: 세 워크북 틀린 칸 0. F1c 구글 정답 벡터 625건 fail 0, 엄격 관문: 히트2 통과, 제우스·로드나인은 없는 탭 참조로 막힘. D80(엔진 하나, 결과는 DB). F2a `service.calc_definition`·`service.calc_runtime`·`service.calc_store`, 로컬 `var/calc.sqlite` 세 워크북 사슬 검사 PASS. 세 워크북 `sheet_fidelity --strict` PASS(틀림·미지원·비교 불가 0), 구글 정답 761건 fail 0. 원격 SQL `022_sheet_calc.sql`은 저장소에만. F4 분류 `service.triage`(규칙 + 로컬 모델 제안 D81), 노드·작업 단위 컨텍스트 `context_for_node.py --work-unit --render`, 모델 출력 스키마 `ax-agent/model-output/feature_split.schema.json`. 정지점 확인 화면 `service.packet`(로컬 전용). 세 길드 분류 에이전트 검토로 확정(D82). F4e 추적 파일의 작업시트 탭 이름에서 개인 이름 접두를 뺐다(`name_contains`, `test_repo_has_no_known_nickname_tabname`). 서비스 계산은 아직 이전 동작이다. |
| 3차 갈래 B 플랫폼 | 브랜치 `feat/v3-b-platform`(기준 `feat/v2-sheet-fidelity`). B1 공동 콘텐츠 보상(D84): `content_kind`(`boss`·`siege`), 보상 등록 `보탐 | 공성`, 같은 흐름·같은 계산 경로, 배지. `023_content_kind.sql`은 저장소에만. 테스트 `service.test_face_content_kind` 7개, JS 141개. B1c 참여 기록: 총무 `명단 기록`·구성원 `참여 내역`, 보상 없는 참여는 초안 없음(`service.test_face_participation` 5개). B1d 명단 작성 중·확정(확정 전 승인 불가), 신규 인원 총무 승인, `024_roster_states.sql` 저장소에만. B2 은행: 정산 내역 주차, 개인 은행, 출금 요청 → 총무 처리 → 다른 승인자 확인, 아이템 전달, 시작 잔액 승인(`025_personal_bank.sql` 저장소에만, `service.test_face_bank` 14개). 새 기록을 계산 정의 기록 탭에 쓰는 연결(B1b)은 ax-agent 완료 뒤. |
| 생성 문서·CI | `check/docgen.py`가 `sources/docs/generated/`(기능 지도·유저 플로우·DB 아키텍처·코드 트리)를 만든다. CI `.github/workflows/docs.yml`: PR·작업 브랜치는 검사, `main`은 자동 갱신. 기계 버전은 그대로. |
| 다음 작업 | 파운데이션 0.3.1. v0.7 플랜 13–20 완료. 플랜 21b 면 경화 반영. `NEXT.md`에 UI 다음 단계, API 크레딧, 게임 프로필 확인, 실제 길드 시트 넣기·초대, 플랜 21a SQL 적용이 있다. |
| 측정 | 처리 시간, 매핑 적중, 비용, 사용자 신뢰에 대한 측정값은 없다. |
| 구현된 실행 파일 | 매핑 제안 계약 검사. 합성 시트 3종을 검사 뒤에 승인하는 로컬 파이프라인. 균등 분배, 잔여금, 원장, 정정, 길드 범위 조회. 어댑터가 전투력·포인트·은행 후보를 스펙 필드로 뽑고 원장에 넣지 않는다. `bin/guildops serve`는 7일 대시보드다. 시트는 연결과 기록 POST에만 연다. 챗봇은 칸 요약으로 답하고 승인을 거절한다. 로컬 Next 면은 `./bin/guildops-face`다. `python3 -m unittest service.test_next_face`가 그 서버를 호출한다. 작업 화면은 `faceRead` 한 번이다. 데이터 층은 `face/lib/data/`(fixture / postgres)다. 배포 쿠키 `__Host-go_session`(로컬 `go_session`, 14일)과 `requireGuildRole`이 권한을 판정한다. postgres 트랜잭션은 `set local role guildops_app` 뒤에 `app.user_id`를 싣는다. `GET /invite`는 확인만 하고 `POST /invite`가 세션을 만든다. 다른 길드 멤버의 길드 읽기는 404다. 데모 길드는 세션 없이 읽는다. 서비스 관리자만 `/admin/usage`에서 모델 호출 합계를 본다. 길드 역할은 404다. 구성원에게 오늘 보탐 폼과 초안 금액이 없고, 홈과 은행은 한 응답에 같이 없다. 총무 보탐은 분배 방식을 고르고 시스템이 초안을 계산한다. 작성자와 다른 승인자가 원장에 넣는다. 시트가 없으면 참석을 이 화면에 남기고, 세 길드 워크북 이름의 시트는 `python3 -m service.convert_local`이 `var/`에만 옮긴다. 총무는 참여·아이템·전투력 사진을 올리고 확인한 줄만 남긴다. 사진은 저장하지 않는다. 닉네임은 저장소와 화면 문구에 없다. 원격 표 이름은 `python3 check/check_remote_schema.py`가 SQLite·Prisma·적용 SQL을 맞춘다. v0.7 테넌트는 `python3 check/check_v07_schema.py`와 `./bin/guildops-v07-apply`다. 시트 MCP는 참석·내판 칸만 쓰고 원장 반영 도구는 거절한다. 세션 묶음 아홉 노드는 `python3 ax-agent/check_session.py`가 검사한다. PR 문서·버전은 `python3 check/check_pr_docs.py`가 검사한다. 공개 URL은 없다. |
| 전용 데이터베이스 | 조직 `guildops`의 프로젝트 `ax-guildops`. `public` 표 26개. v0.7 테넌트 스키마 `guildops_v07`(표 25개, RLS, 합성 시드)을 2026-11-24 적용했다. SQL은 `schema/v07/`, 적용은 `./bin/guildops-v07-apply`. `007`/`008`/`009`는 저장소에 있고 이 변경에서 원격 적용하지 않았다. 앱 `serve`는 아직 `public`을 쓴다. Next 면 postgres 백엔드는 `guildops_v07`만 읽는다. 트랜잭션은 `guildops_app` 역할로 RLS를 탄다. 기본 `serve`는 SQLite. `serve --remote`는 원격 `public`이 진실이고 조회는 캐시다. `aheyabaraya_prod`는 쓰지 않았다. G1–G2는 열린다. G3·G4는 진행. G17은 zip·이미지 상한만 부분 닫힘. G41·G42는 닫혔다. `guildops_v07` 001–018 적용(2026-11-24). `public` 표는 그대로. |
| 끝난 플랜 | 01–09는 `goals/archive/plans/`. 면·엔진·그래프 목표 원문은 `goals/archive/`. |
| 열린 플랜 | `goals/v0.7-direction.md` 플랜 13–20 완료. 점검 보고 `goals/reports/`(R03 병합 시험, R04 최적화·보안). |
| 화면 업데이트 | `goals/ui-redesign-master.md`. UI-01 기준선 캡처 150개. UI-02–09 합성 화면 매트릭스 캡처 252개. Python 테스트 63개와 JavaScript 테스트 109개 통과. UI-10은 코드와 자동 테스트(`service.test_next_face`·`service.test_face_bids` 162개, JavaScript 109개) 통과, 브라우저 시각 확인은 미완료. 이후 UI-04b(홈 묶음), UI-14(보탐 단계형), UI-15a(메모·시트·전투력 문구), UI-15b(입찰 간소화·확정 시 경매 자동 열기)를 더했다. `service.test_next_face`·`test_face_bids`·`test_face_intake` 348개, JavaScript 133개 통과. 다음은 2차 `goals/v2-sheet-fidelity.md`. |

`schema/draft/schema.sql`은 로컬 슬라이스가 쓰는 초안이다. min이 승인한 Phase 0 잠금이 아니다. `DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본은 아직 없다.

원본 설계서 부록의 셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

기계가 읽는 버전은 `VERSION`과 `model-context/contracts/mapping-proposal.foundation-0.3.1.json`이 같아야 한다. 검사기가 어긋남을 실패로 본다.
