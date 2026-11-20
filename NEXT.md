# 다음에 할 일

이 파일은 다음 세션이 작업을 시작하기 전에 읽는 작업 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-20. 기계 버전은 그대로 `0.1.0`이다. 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

## 지금 저장소에 있는 것

- v0.4 설계서와 목적 원고, 목적과 상태의 분리, 작업 지침, 위키
- 매핑 제안 계약과 표준 라이브러리 검사
- 아이돌 패턴과 공개 제품 비교, 열린 서비스 격차 목록
- 이 다음 작업 목록

없는 것: 수집기, 데이터베이스, 정산, 로그인, 화면, 배포, 측정값, 서비스 URL.

## 외부 연결

토큰, 연결 문자열, 서비스 롤 키는 이 저장소에 없다. 로컬 키체인과 MCP 자격 증명 파일도 커밋하지 않는다.

| 서비스 | 2026-11-20 확인 | 다음 사람이 할 일 |
| --- | --- | --- |
| GitHub | `gh`와 GitHub MCP가 계정 `aheyabaraya`로 동작한다. 이 작업 공간의 원격은 비공개 `https://github.com/aheyabaraya/guildops` 이다. | 제품 코드를 올리기 전에 이 파일의 순서를 따른다. |
| Vercel | 이 세션의 Vercel MCP가 팀 `aheyabaraya`에 연결되어 있다. 로컬 `vercel` CLI 토큰은 유효하지 않다. GuildOps Vercel 프로젝트는 없다. | 화면을 배포하기 전에 `vercel login`으로 CLI 로그인을 다시 한다. 그 전에 프로젝트를 만들지 않는다. |
| Supabase | 사용자 MCP에 읽기 전용 `https://mcp.supabase.com/mcp?read_only=true` 를 추가했다. CLI는 기존 프로젝트 `aheyabaraya_prod`(서울, ACTIVE_HEALTHY)를 볼 수 있다. 키체인에 있던 CLI 비밀번호는 관리 API에서 거부되었다. | Grok에서 Supabase OAuth를 끝낸다. `aheyabaraya_prod`와 다른 제품에 고정된 Supabase 프로젝트는 GuildOps 데이터베이스가 아니다. GuildOps 프로젝트 생성은 Phase 0 승인 뒤다. |
| Discord | 연결하지 않았다. | 파운데이션 범위 밖이다. 로그인과 봇은 사람 승인 뒤에 별도 항목으로 연다. |
| Notion, Slack | 사용자 설정에 있으나 꺼져 있다. | GuildOps 다음 작업에 필요하지 않다. |

OAuth가 끝나기 전에는 Supabase 도구가 이 세션에 없다고 적는다. 도구 목록이 보인 뒤에만 연결 완료로 고친다.

## 작업 순서

1. 이 파일, `AGENTS.md`, `PURPOSE.md`, `STATUS.md`를 읽는다.
2. 손댈 계약, 모델 컨텍스트, 스킬을 읽는다. 위키는 그 다음이다.
3. min이 Phase 0를 승인하기 전에는 `DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `schema.sql`, `SOURCE_MAPPING` 확정본을 작성하지 않는다. 승인 요청 초안이 필요하면 그 사실을 상태 문서에 적고, 승인을 받은 것처럼 버전을 잠그지 않는다.
4. 승인 뒤에만 공유 canonical 모델과 세 어댑터 경계를 설계한다. 경로 이름은 `adapters/zeus`, `adapters/lordsnine`, `adapters/hit2`이다. 게임마다 데이터베이스를 복제하지 않는다.
5. 그 다음에 출처를 보존하는 임포트, 검증, 사람 승인, 결정론적 정산과 원장, 구성원이 같은 근거를 보는 읽기 모델을 순서대로 연다. 금액 계산은 결정론적 코드다. AI 제안은 금액을 승인하지 않는다.
6. `gaps/SERVICE_GAPS.md`의 항목은 그 항목을 구현하는 변경에서만 닫는다. 이름만 있는 격차를 완료로 바꾸지 않는다.
7. 문서만 바뀌어도 `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md`, `wiki/versions.md`를 같은 변경에서 고친다. 계약 값이 바뀌면 `VERSION`과 계약 JSON을 같이 맞춘다.

## 아직 하지 않는 일

XLSX 임포트, 데이터베이스 생성, 정산 엔진, Discord OAuth, 봇, 대시보드, OCR, 공식 게임 API 클라이언트, Vercel 프로젝트 생성, Supabase 프로젝트 생성, 측정값 발표.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/test_check_mapping_proposal.py`이다. 맞는 제안 하나를 받아들이고, 허용 목록 밖 대상, 출처 누락, 승인된 금액으로 적힌 제안을 거부하면 통과한다.
