# 위키 상태

갱신: 로컬 초안 `0.2.8`. 목적과 분리된 구현 상태는 `STATUS.md`와 같다. 01부터 09까지는 이 PR에 있다. `ax-guildops`에 표·합성 시드·RLS가 있다. 기본 `serve`는 SQLite다. `serve --remote`는 DualConn이다. 조회는 캐시, 쓰기는 원격이다.

## 있는 것

- v0.4 설계서와 목적 원고의 Markdown, docx 복사본과 역할 표지
- Markdown과 docx 표지 차이를 적어 둔 기록
- 목적 문서와 현재 상태 문서
- 작업 지침, 모델 컨텍스트 설명, `source-to-schema` 스킬 초안
- 매핑 제안 계약 `0.1.0-unapproved`와 표준 라이브러리 검사
- 아이돌 패턴과 공개 제품 기능 비교
- 서비스 격차 목록. 항목은 모두 미구현이다.
- `NEXT.md`. 다음 세션이 작업을 시작하기 전에 읽는 목록이다.
- 비공개 소스 원격 `https://github.com/aheyabaraya/guildops`
- 합성 시트 어댑터, 매핑 승인, 균등 분배 원장, 길드 범위 조회, 로컬 화면
- 한 달 시나리오를 읽는 로컬 운영 화면. 시트 유입 한 건과 이후 일정, 다른 승인자의 반영, 구성원의 자기 길드 조회
- 대시보드 조회 `dashboard_view`. 구성원은 확정 연결 캐릭터의 반영 줄과 게시된 월 표를 본다.
- 길드 홈 HTML. `GET /`는 게임 셋과 구성원 링크만 두고, `GET /g/{guild_id}?actor=`는 내 정산·이번 달·검토 표를 `dashboard_view`로 그린다.
- 일정 화면. `GET /g/{guild_id}/e/{event_id}?actor=`가 참여·아이템·원장을 그린다. 운영자는 일정·참여·등급 상태·균등 분배 초안을 넣고, 다른 승인자가 승인한 뒤 반영하면 구성원 표가 바뀐다.
- 합성 세 모양. 제우스 가중치 문구 불일치, 로드나인 열 방향 참여와 합계 차이, 히트2 수식이 각 길드 검토 표에 있고 그 항목의 계산 금액은 내 정산·원장에 없다.
- 로컬 워크북 시트 이름 역할 분류 `references/SHEET_ROLES.md`. 시트 수 25, 31, 17. 셀 값 없음.
- 길드 홈의 분배금·은행잔고·보탐 기록과 네 가지 수. 공통 기록과 자신의 내역을 한 대시보드에서 나눈다.
- 게임·역할 입장과 역할별 화면. 구성원 장부, 총무 업무, 승인자 대기. Discord 로그인은 아직 없다.
- 쓰기 권한. 구성원과 다른 길드의 일정 추가·분배 POST는 거부한다.
- 로컬 우선 시트 적재. 분배금·은행·보탐 source 시트만 메모리 DB에 들인다. 계산 시트는 건너뛴다.
- 기본 가지의 기능명세, 요구사항, 아키텍처 흐름. `docs/FUNCTIONAL_SPEC.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`
- AX 노드 그래프 `ax-agent/graph.yaml`. 분석 3, 설계 3, 제작 3. `human_packet`이 `implement`보다 앞이다.
- 노드 출력 검사 `ax-agent/check_node_output.py`. 판단 누락, 근거 누락, 승인된 금액 상태, 한 문장 출력을 거부한다.
- 노드 모델 컨텍스트 `ax-agent/model-context/`. 공통 절차, 노드 산문, 적용 팩. `python3 ax-agent/context_for_node.py`는 그 노드의 경로만 낸다.
- 총무 오늘 보탐 한 화면. 참여자 체크, 보스, 내판가, 엔빵 초안 결과. `POST /g/{guild}/tonight`.
- 구성원 glance. 이번 배분, 누적 은행, 근거. 반영된 줄만.
- 합성 군중 명단 `service/crowd.py`. 제우스 36, 로드나인 28, 히트2 24. 게시된 군중 일정은 참석 17, 잔여는 캐릭터 없음.
- 제품 면. 홈은 7일 Recap·전투력·이번 주·병합 탭·챗봇이다. `/bank` `/raid`는 대시보드 칸이다. Discord 출석 JSON은 자리만.
- 설계 추가본 v0.5, 칸 규격 `docs/DASHBOARD_SPEC.md`, 병합 표 `docs/SHEET_MERGE.md`. 그래프 `work_units`에 `sheet_merge`와 `game_essentials`. 노드 아홉 개는 그대로다.
- 채택 D27–D38. 7일 대시보드, 전투력·참여·포인트 필수, 핵심 병합 시트, 시트는 연결과 기록 때만. D26 철회.
- 단계 플랜 `goals/plans/`. 01·02 문서는 이 PR에서 잠갔다. 03 어댑터, 04 7일 대시보드, 05 챗봇, 06 연결과 기록, 07 `ax-guildops` DualConn, 08 시트 MCP, 09 세션 묶음. 다음 손은 Discord 로그인.
- 시트는 총무 연결 POST와 보탐·반영 POST에만 연다. 조회 GET은 DB다. 구성원은 연결하지 못한다.
- 원격 표 이름은 SQLite와 같다. 적용 SQL은 `schema/review/apply.sql`이다. 기본 `serve`는 SQLite다. `serve --remote`는 `ax-guildops`가 진실이다.
- 시트 MCP는 참석·내판 칸만 쓴다. 원장 반영 도구와 은행 합계 칸은 거절한다. 검사는 합성 시트다.
- 세션 묶음 `ax-agent/sessions/service-face-v0.5/`. 검사 `python3 ax-agent/check_session.py`. `serve`는 그래프를 호출하지 않는다.
- `ax-guildops` 공개 스키마 표 26개, RLS, 합성 시드. `serve --remote` DualConn. 조회는 캐시, 쓰기는 커밋 때 원격이다. 기본 `serve`는 SQLite다.
- 로컬 시트를 메모리 명단·일정에 붙인다. 닉네임은 저장소에 없다. 시트 금액은 미승인이다.
- 설계 정합 검토 보드 `docs/review/alignment-2026-11-22.html`. 합성 HTML 스냅샷은 `docs/review/current/`.

## 없는 것

- min이 승인한 canonical 필드 사전, 정책 카탈로그, ERD, SQL 잠금
- 실제 워크북 셀의 적재, Discord 로그인, OCR, 공식 게임 API
- 측정된 처리 시간, 매핑 적중, 운영 비용
- 출시된 서비스와 공개 URL
- min이 승인한 Phase 0 스키마 잠금. 표는 올렸고 잠금은 아니다.
- Discord 멤버십 단위 RLS

## 다음으로 미룬 일

01부터 09는 PR #11에 모였고 그 슬라이스는 끝났다. 인계는 포트폴리오 `control/session-notes/2026-11-23-guildops-service-face.md`다. 다음 손은 문서·버전·기획 근거를 협업용 지도로 정리하는 일이다. Discord, OCR, 공개 배포는 아직이다. `serve --remote`는 DualConn이다.
