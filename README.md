# GuildOps

기존 GuildOps CORE 케이스의 작업 공간이다. 네 번째 포트폴리오 프로젝트가 아니다.

문서 지도: `wiki/INDEX.md`  
작업 방법: `AGENTS.md`  
다음 작업: `NEXT.md`  
목적: `wiki/sources/vision/PURPOSE.md`  
지금 상태: `STATUS.md`  
한눈에(코드에서 만든 문서): `wiki/sources/docs/generated/site/index.html`(HTML)과 `wiki/sources/docs/generated/*.md` — 기능 지도, 유저 플로우, DB 아키텍처, 코드 트리. `python3 check/docgen.py --write`로 다시 만들고 CI가 코드와 같은지 검사한다.

최종 설계 목적지는 `wiki/sources/implementation/`의 v0.4다. 면 잠금은 v0.5, 스택 분리는 v0.6, 2026-11-24 방향 전환(스크린샷 입력·시트 공식 분배·사전 입찰·웹 배포·새 화면)은 v0.7 추가본이다. 지금 코드가 하는 일은 `wiki/sources/docs/FUNCTIONAL_SPEC.md`다. 기계 버전은 루트 `VERSION` 하나다.

테스트 · 시연 영상(합성 데이터): [`examples/demo-videos/`](examples/demo-videos/README.md). 직접 써 보기: https://guildops-gray.vercel.app/try

채용 패키지 문서(`ax-portfolio/docs/`, `control/BACKLOG.yaml`)는 별도다. 이 저장소는 그 목록 없이 돈다.

## 로컬 슬라이스

합성 데이터만 저장소에 둔다. 서버는 이 컴퓨터의 `127.0.0.1:8765`에만 연다.

```sh
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
python3 -m unittest check.test_check_mapping_proposal product.service.test_pipeline
./product/bin/guildops serve
./product/bin/guildops serve --remote
```

`serve`는 7일 대시보드와 챗봇이다. 기본은 SQLite다. `--remote`는 `ax-guildops`가 진실이다. Discord 로그인은 없다.

## 같이 읽을 문서

- `wiki/sources/docs/DASHBOARD_SPEC.md`, `wiki/sources/docs/SHEET_MERGE.md` — 면 규격
- `wiki/sources/docs/FUNCTIONAL_SPEC.md`, `wiki/sources/docs/REQUIREMENTS.md`, `wiki/sources/docs/ARCHITECTURE.md` — 지금 동작
- `wiki/sources/implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md` — Next 면·SQL 정산 목표. 지금 코드가 아니다
- `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md` — v0.7 방향(D50–D60, 채택). 지금 코드가 아니다
- `wiki/sources/docs/SCREEN_DESIGN.md`, `wiki/sources/references/screen-design-v0.7.html` — 화면 설계(채택)
- `wiki/sources/docs/DB_TENANCY_v0.7.md` — DB 테넌트 설계(D58)
- `product/bin/grok-implement` — 플랜을 Grok 4.6 xhigh에 넘기는 진입점(D60)
- `wiki/sources/docs/SERVICE_GAPS.md` — 열린 서비스 격차. 로컬 슬라이스가 닫지 않는다
- `CHANGELOG.md` — 변경 서사
- `goals/v0.7-direction.md` — 열린 플랜. `goals/archive/`는 끝난 원문
