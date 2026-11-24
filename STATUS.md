# GuildOps 현재 상태

목적과 분리한다. 목적은 `sources/vision/PURPOSE.md`이다. 이 파일은 매 PR마다 고친다.

| 항목 | 지금 |
| --- | --- |
| 워크스페이스 | 기존 GuildOps CORE 케이스의 작업 공간. 네 번째 포트폴리오 프로젝트가 아니다. |
| 파운데이션 버전 | `0.2.8` (`VERSION`) |
| 기준 문서 | GuildOps AX v0.4, 기준일 2026-11-20. 면 추가본 v0.5. 스택 추가본 v0.6. |
| 매핑 계약 | `0.1.0-unapproved`. min 승인 전인 초안이며 Phase 0 잠금이 아니다. |
| 출시 | 이 워크스페이스는 서비스를 출시하지 않았다. 서비스 URL은 없다. 소스 원격은 비공개 GitHub이며 주소는 `NEXT.md`에 있다. |
| 다음 작업 | 사람이 로컬 면 `127.0.0.1:3456`에서 세 길드 기록의 정합을 본다. 분류 `python3 ax-agent/classify_frame.py`. 화면 JSON `python3 -m service.frame_view`. 제품 면 서버는 `face/` Next. 테스트 면은 합성. 라이브 면은 `var/`를 읽는다. SQL 함수는 아직 없다. 다음 손은 `NEXT.md`. |
| 측정 | 처리 시간, 매핑 적중, 비용, 사용자 신뢰에 대한 측정값은 없다. |
| 구현된 실행 파일 | 매핑 제안 계약 검사. 합성 시트 3종을 검사 뒤에 승인하는 로컬 파이프라인. 균등 분배, 잔여금, 원장, 정정, 길드 범위 조회. 어댑터가 전투력·포인트·은행 후보를 스펙 필드로 뽑고 원장에 넣지 않는다. `bin/guildops serve`는 7일 대시보드다. 시트는 연결과 기록 POST에만 연다. 챗봇은 칸 요약으로 답하고 승인을 거절한다. 로컬 Next 면은 `./bin/guildops-face`다. `python3 -m unittest service.test_next_face`가 그 서버를 호출한다. 구성원에게 오늘 보탐 폼이 없고, 은행과 보탐은 한 응답에 같이 없다. 그 면은 금액을 나누지 않는다. 총무는 초안을 만들지 않는다. 시트가 없으면 참석을 이 화면에 남기고, 세 길드 워크북 이름의 시트는 `python3 -m service.convert_local`이 `var/`에만 옮긴다. 닉네임은 저장소와 화면 문구에 없다. 원격 표 이름은 `python3 check/check_remote_schema.py`가 SQLite·Prisma·적용 SQL을 맞춘다. 시트 MCP는 참석·내판 칸만 쓰고 원장 반영 도구는 거절한다. 세션 묶음 아홉 노드는 `python3 ax-agent/check_session.py`가 검사한다. PR 문서·버전은 `python3 check/check_pr_docs.py`가 검사한다. 공개 URL은 없다. |
| 전용 데이터베이스 | 조직 `guildops`의 프로젝트 `ax-guildops`. 표 26개, RLS, anon 권한 없음, 합성 시드. 기본 `serve`는 SQLite. `serve --remote`는 원격이 진실이고 조회는 캐시다. 쓰기는 커밋 때 원격에 남는다. `aheyabaraya_prod`는 쓰지 않았다. G1–G4는 열린다. |
| 끝난 플랜 | 01–09는 `goals/archive/plans/`. 면·엔진·그래프 목표 원문은 `goals/archive/`. |
| 열린 플랜 | `goals/next-sql-face.md`. 10 Next 면은 `face/`. 11 첫 화면과 분류 실행은 로컬 진입점이 있다. 12 SQL 분배는 아직 없다. |

`schema/draft/schema.sql`은 로컬 슬라이스가 쓰는 초안이다. min이 승인한 Phase 0 잠금이 아니다. `DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본은 아직 없다.

원본 설계서 부록의 셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

기계가 읽는 버전은 `VERSION`과 `model-context/contracts/mapping-proposal.v0.1.unapproved.json`이 같아야 한다. 검사기가 어긋남을 실패로 본다.
