# 위키 상태

갱신: 로컬 초안 `0.2.8`. 목적과 분리된 구현 상태는 `STATUS.md`와 같다. 문서 지도는 `wiki/INDEX.md`다. 끝난 플랜은 `goals/archive/`다. `ax-guildops`에 표·합성 시드·RLS가 있다. 기본 `serve`는 SQLite다. `serve --remote`는 DualConn이다. 조회는 캐시, 쓰기는 원격이다.

## 있는 것

- v0.4 설계서와 목적 원고, v0.5 면 추가본, v0.6 스택 추가본. 덮어 쓰지 않음
- 열린 플랜 `goals/next-sql-face.md`, `goals/plans/10`–`12`. Next 앱과 SQL 함수는 아직 없음
- 목적 `sources/vision/PURPOSE.md`, 지금 숫자 `STATUS.md`, 다음 손 `NEXT.md`, 작업 방법 `AGENTS.md`
- 매핑 제안 계약 `0.1.0-unapproved`와 `python3 check/check_mapping_proposal.py`
- PR 문서·버전 검사 `python3 check/check_pr_docs.py`
- 합성 시트 어댑터, 매핑 승인, 균등 분배 원장, 길드 범위 조회
- 7일 대시보드와 칸 요약 챗봇. 시트는 연결·기록 POST만. 전투력은 스펙 필드
- 시트 MCP 넷. 원장 반영 도구 없음. 검사는 합성 시트
- 세션 묶음 `ax-agent/sessions/service-face-v0.5/`. `serve`는 그래프를 호출하지 않음
- 제품 팩 `model-context/features/`, 노드 팩 `ax-agent/model-context/`
- `ax-guildops` 공개 스키마 표 26개, RLS, 합성 시드. DualConn
- 칸 규격 `sources/docs/DASHBOARD_SPEC.md`, 병합 `sources/docs/SHEET_MERGE.md`
- 지금 동작 `sources/docs/FUNCTIONAL_SPEC.md`, `sources/docs/REQUIREMENTS.md`, `sources/docs/ARCHITECTURE.md`. 로컬 확인 주소와 DualConn·표 묶음 다이어그램이 있다
- 문서 원본은 `sources/`. 매핑 계약은 `model-context/contracts/`. 어댑터는 게임 패키지와 그 `test/`
- 채택 D14–D45. D26 한 시트 UI는 철회. D44는 Next 면·SQL 정산·Python 어댑터. D45는 큰 숫자+챗봇 / 명단 본문 / 이력 표, 데스크톱 웹
- 비공개 소스 원격 `https://github.com/aheyabaraya/guildops`

## 없는 것

- min이 승인한 canonical 필드 사전, 정책 카탈로그, ERD, SQL 잠금
- 실제 워크북 셀의 적재, Discord 로그인, OCR, 공식 게임 API
- 측정된 처리 시간, 매핑 적중, 운영 비용
- 출시된 서비스와 공개 URL
- Discord 멤버십 단위 RLS
- Next.js 앱, `dashboard_view` JSON 진입점, Postgres `equal_split` 함수
- 사람이 고른 시각 시스템
- `docs/review/` 보드, `service/ui.py` — 현재 트리에 없음

## 다음으로 미룬 일

다음 손은 `NEXT.md`다. 사람이 시각을 고른 뒤 플랜 10이다. Discord, OCR, 공개 배포, Phase 0 잠금은 아직이다. 포트폴리오 BACKLOG 측정 DoD는 이 저장소 완료가 아니다.
