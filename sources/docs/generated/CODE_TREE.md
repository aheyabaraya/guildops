<!-- 생성 문서. `python3 check/docgen.py --write`로 만든다. 손으로 고치지 않는다. CI가 코드와 같은지 검사한다. -->

# 코드 트리 (생성)

파일 582개 기준(`git ls-files`의 추적·새 파일, 무시 목록과 `var/` 제외). 사람이 보기 쉽게 **묶음**으로 보인다(실제 경로는 그대로, 묶음 규칙은 `sources/docs/tree-notes.json`의 `groups`). 설명이 없거나 어느 묶음에도 없는 폴더가 생기면 CI가 실패한다. 괄호는 그 아래 파일 수.

```text
GuildOps
├── [제품 — 사람이 쓰는 서비스]
│   ├── face/ (172)  Next 화면(로컬·Vercel). 화면 계약 face_read, 픽스처·포스트그레스 데이터 층
│   │   ├── app/ (31)  Next 경로: 페이지와 POST 경로
│   │   ├── components/ (25)  공통 UI 컴포넌트(고정 레이아웃)
│   │   ├── features/ (21)  영역별 화면(내 현황·길드관리·은행·메모·보상 등록·처리함·입찰·시트)
│   │   └── lib/ (88)  화면 로직: 데이터 층, 계약, 스크린샷 읽기, 입찰 규칙, 주 경계
│   ├── service/ (67)  Python 서비스: 로컬 serve, 시트 전수 조사·검사기·계산 엔진·분류·정지점
│   │   └── formula/ (7)  자체 수식 엔진(D78, 표준 라이브러리)
│   ├── schema/ (24)  DB 스키마: 로컬 초안, 검토 패킷, v0.7 테넌트
│   │   └── v07/ (24)  guildops_v07 테넌트 SQL(001부터 순서대로, 원격 적용은 검증자)
│   └── bin/ (7)  로컬 실행 진입점(serve, face, v07 적용, Grok 위임)
├── [AX 에이전트 — 시트 분석과 모델]
│   ├── ax-agent/ (56)  AX 제작 그래프: 노드 스키마·검사기·컨텍스트 팩·정답 벡터(갈래 A)
│   │   ├── harness/ (13)  노드별 산출물 스키마(하네스)
│   │   ├── model-context/ (19)  그래프 노드·작업 단위 모델 컨텍스트 팩
│   │   ├── model-output/ (1)  모델 출력 스키마(강제용)
│   │   └── skills/ (1)  ax-workflow 스킬
│   ├── model-context/ (16)  제품 기능 단위 모델 컨텍스트와 매핑 계약
│   │   ├── contracts/ (4)  매핑 제안 계약 JSON(VERSION과 같아야 함)
│   │   └── features/ (11)  기능별 모델 팩(스크린샷 읽기, 질문 답 등)
│   ├── mcp/ (1)  시트 MCP 설정
│   └── skills/ (1)  저장소 스킬
│       └── source-to-schema/ (1)  시트 → 스키마 매핑 스킬
├── [예시·합성 자료 — 검사와 테스트가 쓰는 본보기]
│   ├── fixtures/ (4)  매핑 제안 계약 검사의 예시
│   ├── adapters/ (11)  게임별 시트 어댑터(로컬 초안 슬라이스). 공통 파서에 게임 분기를 넣지 않는다.
│   │   ├── hit2/ (3)  히트2 시트 모양
│   │   ├── lordsnine/ (3)  로드나인 시트 모양
│   │   └── zeus/ (3)  제우스 시트 모양
│   ├── ax-agent/fixtures/ (8)  노드 출력 검사기의 나쁜 경우·맞는 경우 예시
│   ├── ax-agent/oracle/ (8)  구글 시트가 계산한 합성 정답 벡터
│   ├── ax-agent/sessions/ (10)  과거 세션 산출물 묶음
│   ├── schema/draft/ (3)  로컬 SQLite 초안 스키마와 한 달 시나리오
│   └── schema/review/ (4)  public 표 적용 패킷(과거)
├── [검사·CI]
│   ├── check/ (16)  검사기와 생성 문서(docgen·docsite). PR 확인과 CI가 부른다.
│   └── .github/ (1)  GitHub 설정
│       └── workflows/ (1)  CI: 생성 문서 검사(PR·작업 브랜치), 통합 브랜치에서 자동 갱신(docs.yml)
├── [문서 — 사람이 읽는 것]
│   ├── wiki/ (5)  지도: 상태·결정·버전·조사 기록
│   │   └── sources/ [루트 폴더] (59)  기획·설계 원문과 지금 동작 문서
│   │       ├── disagreements/ (1)  원문 사이 차이 기록
│   │       ├── docs/ (21)  지금 동작 문서(기능명세·요구사항·아키텍처)와 생성 문서
│   │       ├── implementation/ (5)  설계 기준선 v0.4와 추가본 v0.5–v0.7(덮어쓰지 않음)
│   │       ├── origin/ (2)  기원 대화
│   │       ├── references/ (26)  외부 레퍼런스·UI 규격
│   │       └── vision/ (3)  목적 원고
│   └── goals/ (98)  플랜·인계·보고서. 끝난 것은 archive
│       ├── archive/ (30)  끝난 플랜과 목표 원문
│       ├── plans/ (57)  실행 플랜(NN-*, ui-*, v2-*, v3-b*)
│       ├── reports/ (2)  점검 보고서
│       └── streams/ (4)  세 갈래 인계 문서(D85)
└── [외부 연결 메모]
    ├── prisma/ (1)  원격 public 표 Prisma 스키마(DualConn 대조용)
    └── supabase/ (2)  Supabase CLI 링크 메모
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
