<!-- 생성 문서. `python3 check/docgen.py --write`로 만든다. 손으로 고치지 않는다. CI가 코드와 같은지 검사한다. -->

# 코드 트리 (생성)

파일 1271개 기준(`git ls-files`의 추적·새 파일, 무시 목록과 `var/` 제외). 맨 위 폴더가 곧 묶음이다(`product/` 제품, `ax-agent/` AX 에이전트, `examples/` 예시·합성 자료, `check/`·`.github/` 검사·CI, `wiki/` 문서, `goals/` 플랜). 폴더 설명과 순서는 `wiki/sources/docs/tree-notes.json`. 설명이 없거나 순서에 없는 맨 위 폴더가 생기면 CI가 실패한다. 괄호는 그 아래 파일 수.

```text
GuildOps
├── product/ (745)  제품 — 사람이 쓰는 서비스(화면·Python 서비스·DB·실행 진입점)
│   ├── bin/ (20)  로컬 실행 진입점(serve, face, v07 적용, Grok 위임, Modal 배포 guildops-modal, 작업 서버 비밀 연결 guildops-wire-worker, 로컬 모델 경로 guildops-remote-run·guildops-local-env, 업로드 전송 시간 재기 guildops-upload-timing)
│   ├── db/ (73)  DB: v0.7 테넌트 SQL과 외부 연결 메모
│   │   ├── prisma/ (1)  원격 public 표 Prisma 스키마(DualConn 대조용)
│   │   ├── supabase/ (2)  Supabase CLI 링크 메모(--workdir product/db)
│   │   └── v07/ (70)  guildops_v07 테넌트 SQL(001부터 순서대로, 원격 적용은 검증자)
│   ├── face/ (540)  Next 화면(로컬·Vercel 루트). 화면 계약 face_read, 픽스처·포스트그레스 데이터 층
│   │   ├── app/ (49)  Next 경로: 페이지와 POST 경로
│   │   ├── components/ (32)  공통 UI 컴포넌트(고정 레이아웃)
│   │   ├── features/ (127)  영역별 화면(내 현황·길드관리·은행·메모·보상 등록·처리함·입찰·시트)
│   │   ├── lib/ (230)  화면 로직: 데이터 층, 계약, 스크린샷 읽기, 입찰 규칙, 주 경계
│   │   ├── public/ (93)  면이 그대로 내주는 정적 파일. fonts/pretendard: Pretendard Variable 동적 부분집합 woff2와 OFL 라이선스(D110)
│   │   └── scripts/ (2)  빌드 전 도구(prebuild): 면 밖 팩을 번들에 넣는 생성기(screenshot-read → lib/screenshot/pack.generated.js), 테마 대비 검사(check-contrast.mjs, D110)
│   └── service/ (111)  Python 서비스(패키지 product.service): 로컬 serve, 시트 전수 조사·검사기·계산 엔진·분류·정지점
│       └── formula/ (9)  자체 수식 엔진(D78, 표준 라이브러리)
├── ax-agent/ (175)  AX 에이전트 — 시트 분석 제작 그래프, 모델 컨텍스트, MCP, 스킬(갈래 A)
│   ├── feature-context/ (27)  제품 기능 단위 모델 컨텍스트와 매핑 계약(노드 팩과 합치지 않는다)
│   │   ├── contracts/ (9)  매핑 제안 계약 JSON(VERSION과 같아야 함)
│   │   └── features/ (17)  기능별 모델 팩(스크린샷 읽기, 질문 답 등)
│   ├── harness/ (13)  노드별 산출물 스키마(하네스)
│   │   └── nodes/ (13)  노드 하나에 스키마 하나
│   ├── jobserver/ (35)  작업 서버(FastAPI /jobs·/recalc·/records·/policy, 일꾼, 로컬 SQLite 또는 Postgres 대기열, Modal 호스팅 설정 modal_app.py — 배포는 min)
│   ├── mcp/ (1)  시트 MCP 설정
│   ├── model-context/ (23)  그래프 노드·작업 단위 모델 컨텍스트 팩
│   │   ├── applications/ (2)  적용 대상(guildops-service) 팩
│   │   ├── nodes/ (10)  노드별 분석 기준
│   │   ├── phases/ (3)  단계별 기준
│   │   └── work_units/ (6)  작업 단위 팩
│   ├── model-output/ (5)  모델 출력 스키마(강제용)
│   ├── pipeline/ (44)  시트 분석 LangGraph 그래프(아홉 노드, 오류 종류표, 서비스 계획 연결, 운영 안내서)
│   └── skills/ (2)  스킬
│       ├── ax-workflow/ (1)  ax-workflow 스킬
│       └── source-to-schema/ (1)  시트 → 스키마 매핑 스킬
├── examples/ (70)  예시·합성 자료 — 검사기·엔진·어댑터가 읽는 합성 예시(실제 이름·금액 없음)
│   ├── adapters/ (11)  게임별 시트 어댑터(로컬 초안 슬라이스, 패키지 examples.adapters)
│   │   ├── hit2/ (3)  히트2 시트 모양
│   │   ├── lordsnine/ (3)  로드나인 시트 모양
│   │   └── zeus/ (3)  제우스 시트 모양
│   ├── ax-agent/ (36)  ax-agent 단위 예시
│   │   ├── fixtures/ (8)  노드 출력 검사기의 나쁜 경우·맞는 경우
│   │   ├── operator-chat/ (1)  총무 대화창 인젝션 합성 세트(지시가 든 탭 이름·총무 글, 플랜 22)
│   │   ├── oracle/ (10)  구글 시트가 계산한 합성 정답 벡터
│   │   ├── ratio_cases/ (1)  길드 모양별 비율을 바꿨을 때 결과 칸 정답(합성)
│   │   ├── screenshots/ (1)  합성 스크린샷 생성기(이미지는 커밋하지 않음): 보상·전투력 사진 `make_synthetic.py`, 표준 라이브러리 글꼴
│   │   ├── sessions/ (10)  과거 세션 산출물 묶음
│   │   └── workbooks/ (5)  합성 워크북 생성기(바이너리는 커밋하지 않음): g-zeus 모양 장비 점수 열 `zeus_power.py`(H1)
│   ├── db/ (10)  DB 단위 예시
│   │   ├── derived-flow/ (1)  판매 합계 되짚기 흐름 시험용 합성 시드(lordsnine_total_like)
│   │   ├── draft/ (3)  로컬 SQLite 초안 스키마와 한 달 시나리오
│   │   ├── parity/ (2)  얼굴 Postgres 대 fixture 화면 비교용 합성 시드와 비교 스크립트
│   │   └── review/ (4)  public 표 적용 패킷(과거)
│   ├── demo-videos/ (8)  합성 데이터로 녹화한 테스트·시연 영상 7편과 순서 안내
│   └── mapping-proposal/ (4)  매핑 제안 계약 검사의 맞는 예·거절 예
├── check/ (20)  검사·CI — 검사기, 생성 문서(docgen·docsite), 폴더 이동 지도(relayout). PR 확인과 CI가 부른다.
├── .github/ (2)  검사·CI — GitHub 설정
│   └── workflows/ (2)  CI: 생성 문서·옛 경로 검사(PR·작업 브랜치), 통합 브랜치에서 자동 갱신(docs.yml)
├── .claude/ (9)  Claude Code 프로젝트 설정 — 저장소와 같이 버전 관리하는 스킬(세션 작업 폴더 `.claude/worktrees`는 git 밖)
│   └── skills/ (9)  프로젝트 스킬. 세션이 이 저장소에서 반복하는 절차
│       └── guildops-walkthrough-qa/ (9)  끝까지 QA 절차 스킬: Haiku 시험 세션이 합성 길드 g-zeus를 총무·승인자·구성원으로 밟고, 감독 세션이 업로드·수정 세션·병합·원격 SQL·보고서를 맡는다. scripts/(합성 초대·업로드·원격 SQL·병합 보조·스크린샷), assets/(보고서 예시, 합성)
├── wiki/ (65)  문서 — 지도(상태·결정·버전·조사 기록)와 원문
│   └── sources/ (60)  기획·설계 원문과 지금 동작 문서
│       ├── disagreements/ (1)  원문 사이 차이 기록
│       ├── docs/ (21)  지금 동작 문서(기능명세·요구사항·아키텍처)와 생성 문서
│       ├── implementation/ (5)  설계 기준선 v0.4와 추가본 v0.5–v0.7(덮어쓰지 않음)
│       ├── origin/ (2)  기원 대화
│       ├── references/ (27)  외부 레퍼런스·UI 규격
│       └── vision/ (3)  목적 원고
└── goals/ (176)  플랜 — 플랜·인계·보고서. 끝난 것은 archive
    ├── archive/ (94)  끝난 플랜과 목표 원문
    ├── plans/ (7)  실행 플랜(NN-*, ui-*, v2-*, v3-b*)
    ├── reports/ (2)  점검 보고서
    └── streams/ (65)  세 갈래 인계 문서(D85)
```

## 루트 파일

- `.gitignore`
- `.vercelignore`
- `AGENTS.md`
- `CHANGELOG.md`
- `NEXT.md`
- `README.md`
- `STATUS.md`
- `VERSION`
- `requirements-agent.txt`
