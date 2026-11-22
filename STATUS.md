# GuildOps 현재 상태

목적과 분리한다. 목적은 `PURPOSE.md`이다.

| 항목 | 지금 |
| --- | --- |
| 워크스페이스 | 기존 GuildOps CORE 케이스의 작업 공간. 네 번째 포트폴리오 프로젝트가 아니다. |
| 파운데이션 버전 | `0.2.8` (`VERSION`) |
| 기준 문서 | GuildOps AX v0.4, 기준일 2026-11-20 |
| 매핑 계약 | `0.1.0-unapproved`. min 승인 전인 초안이며 Phase 0 잠금이 아니다. |
| 출시 | 이 워크스페이스는 서비스를 출시하지 않았다. 서비스 URL은 없다. 소스 원격은 비공개 GitHub이며 주소는 `NEXT.md`에 있다. |
| 다음 작업 | 01부터 09까지는 이 PR에 있다. 다음 손은 사람 `schema/review/PACKET.md` 적용. `serve`는 그래프를 호출하지 않는다. |
| 측정 | 처리 시간, 매핑 적중, 비용, 사용자 신뢰에 대한 측정값은 없다. |
| 구현된 실행 파일 | 매핑 제안 계약 검사. 합성 시트 3종을 검사 뒤에 승인하는 로컬 파이프라인. 균등 분배, 잔여금, 원장, 정정, 길드 범위 조회. 어댑터가 전투력·포인트·은행 후보를 스펙 필드로 뽑고 원장에 넣지 않는다. `bin/guildops serve`는 7일 대시보드다. 시트는 연결과 기록 POST에만 연다. 챗봇은 칸 요약으로 답하고 승인을 거절한다. 원격 표 이름은 `python3 check/check_remote_schema.py`가 SQLite·Prisma·적용 SQL을 맞춘다. 시트 MCP는 참석·내판 칸만 쓰고 원장 반영 도구는 거절한다. 세션 묶음 아홉 노드는 `python3 ax-agent/check_session.py`가 검사한다. 공개 URL은 없다. |
| 전용 데이터베이스 | 조직 `guildops`의 프로젝트 `ax-guildops`. 2026-11-21 CLI 확인. 리전 ap-southeast-1, 상태 ACTIVE_HEALTHY. 공개 스키마 표 0개. 검토 패킷 `schema/review/PACKET.md`는 있다. 이 코드는 적용하지 않았다. 진실은 로컬 SQLite다. 이 세션의 Grok MCP OAuth는 연결되지 않았다. |

`schema/draft/schema.sql`은 로컬 슬라이스가 쓰는 초안이다. min이 승인한 Phase 0 잠금이 아니다. `DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본은 아직 없다.

원본 설계서 부록의 셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

기계가 읽는 버전은 `VERSION`과 `contracts/mapping-proposal.v0.1.unapproved.json`이 같아야 한다. 검사기가 어긋남을 실패로 본다.
