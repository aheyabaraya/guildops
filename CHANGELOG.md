# GuildOps changelog

## 0.1.0 — 2026-11-20 — 파운데이션

기준선: GuildOps AX v0.4 설계서와 목적 원고. 설계서 기준일 2026-11-20. 의사결정 표기는 min. 이 버전은 min의 스키마 승인이 아니다.

가져온 것:

- 설계서와 목적 원고의 Markdown, docx. Markdown을 수정 원본으로 두고 docx 표지 차이를 기록.
- 목적과 현재 상태를 분리.
- 작업 지침, 위키, 모델 컨텍스트 초안, `source-to-schema` 스킬 초안.
- 매핑 제안 계약 `0.1.0-unapproved`와 표준 라이브러리 검사.
- 아이돌 저장소와 공개 제품 기능 비교.
- v0.4가 명세하지 않은 서비스 항목을 포함한 격차 목록.

만들지 않은 것: 수집기, 데이터베이스, 정산, 로그인, 화면, 배포, 측정값.

이전 버전 없음.

## 0.1.0 기록 — 2026-11-20 — 다음 작업과 비공개 저장소

기계가 비교하는 `VERSION`과 매핑 계약은 바꾸지 않았다. 계약은 계속 `0.1.0-unapproved`이다.

- `NEXT.md`를 추가하고 `AGENTS.md`의 읽을 순서 2번에 두었다.
- 소스 원격을 비공개 `https://github.com/aheyabaraya/guildops` 로 둔다.
- GitHub MCP와 Vercel MCP는 이 세션에서 응답했다. Supabase MCP는 사용자 설정에 읽기 전용 주소로 추가했고, OAuth 전에는 연결 완료가 아니다.
- 기존 Supabase 프로젝트 `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다. Vercel 프로젝트와 Supabase 프로젝트는 만들지 않았다.
- 토큰과 연결 문자열은 저장소에 넣지 않았다.
