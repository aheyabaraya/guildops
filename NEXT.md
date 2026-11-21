# 다음에 할 일

이 파일은 다음 세션이 작업을 시작하기 전에 읽는 작업 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-21. 기계 버전은 `0.2.2`이다. 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

## 지금 저장소에 있는 것

- v0.4 설계서와 목적 원고, 목적과 상태의 분리, 작업 지침, 위키
- 매핑 제안 계약과 표준 라이브러리 검사
- 아이돌 패턴과 공개 제품 비교, 열린 서비스 격차 목록
- 이 다음 작업 목록

로컬에 있는 것: 합성 시트 어댑터, 계약 검사를 거치는 매핑 승인, 균등 분배와 원장, 길드 범위 조회, `127.0.0.1` 화면.

없는 것: min이 승인한 스키마 잠금, 실제 워크북 셀의 적재, Discord 로그인, OCR, 공식 게임 API, 공개 배포, 측정값, 서비스 URL. `ax-guildops`의 공개 스키마에는 표가 없다.

## 외부 연결

토큰, 연결 문자열, 서비스 롤 키는 이 저장소에 없다. 로컬 키체인과 MCP 자격 증명 파일도 커밋하지 않는다.

| 서비스 | 확인 | 다음 사람이 할 일 |
| --- | --- | --- |
| GitHub | `gh`와 GitHub MCP가 계정 `aheyabaraya`로 동작한다. 이 작업 공간의 원격은 비공개 `https://github.com/aheyabaraya/guildops` 이다. | 제품 코드를 올리기 전에 이 파일의 순서를 따른다. |
| Vercel | 이 세션의 Vercel MCP가 팀 `aheyabaraya`에 연결되어 있다. 로컬 `vercel` CLI 토큰은 유효하지 않다. GuildOps Vercel 프로젝트는 없다. | 화면을 배포하기 전에 `vercel login`으로 CLI 로그인을 다시 한다. 그 전에 프로젝트를 만들지 않는다. |
| Supabase | 2026-11-21 CLI로 확인했다. 조직 `guildops`, 프로젝트 `ax-guildops`, 리전 ap-southeast-1, 상태 ACTIVE_HEALTHY, 생성 2026-11-21T06:09:09Z. 공개 스키마의 표는 0개다. 로컬 Grok MCP 주소는 이 프로젝트의 읽기 전용이다. `~/.grok/mcp_credentials.json`에는 Supabase OAuth 항목이 없다. | `/mcps`에서 supabase를 고르고 `i`로 이 세션의 OAuth를 연다. 토큰을 쓰면 `~/.config/guildops/supabase.token`에만 두고 채팅에 붙이지 않는다. 스키마 초안은 사람 검토 전에 적용하지 않는다. `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다. |
| Discord | 연결하지 않았다. | 로그인과 봇은 사람 승인 뒤에 별도 항목으로 연다. |
| Notion, Slack | 사용자 설정에 있으나 꺼져 있다. | GuildOps 다음 작업에 필요하지 않다. |

CLI로 프로젝트 이름을 본 것과 Grok MCP 도구를 쓰는 것은 별개다. MCP 도구가 이 세션 목록에 보이기 전에는 연결 완료로 고치지 않는다.

## 작업 순서

1. 이 파일, `AGENTS.md`, `PURPOSE.md`, `STATUS.md`를 읽는다.
2. 손댈 계약, 모델 컨텍스트, 스킬을 읽는다. 위키는 그 다음이다.
3. `schema/draft/schema.sql`과 `adapters/`는 로컬 초안이다. min 승인 없이 `DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본으로 바꾸지 않는다.
4. 게임별 동작은 `adapters/zeus`, `adapters/lordsnine`, `adapters/hit2`에 둔다. 데이터베이스는 하나다.
5. 금액 계산은 `service/pipeline.py`의 균등 분배만 새 이벤트에 쓴다. 매핑 제안은 금액을 승인하지 않는다. 과거 게임별 가중 규칙을 소급 적용하지 않는다.
6. `gaps/SERVICE_GAPS.md`의 항목은 그 항목을 구현하는 변경에서만 닫는다. 로컬 화면과 테스트 세션은 그 격차를 닫지 않는다.
7. 문서만 바뀌어도 `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md`, `wiki/versions.md`를 같은 변경에서 고친다. 계약 값이 바뀌면 `VERSION`과 계약 JSON을 같이 맞춘다.

## 이 세션에서 제안하는 다음 일

아래는 제안이다. 사람이 고르기 전에는 구현하지 않는다.

1. `/mcps`에서 supabase OAuth를 끝내고, 읽기 전용으로 `ax-guildops`를 다시 본다.
2. `schema/draft/REVIEW.md`를 사람이 검토한다. 고칠 점이 있으면 초안만 고친다. 승인 문장이 생기기 전에는 Phase 0 잠금으로 적지 않고 SQL을 적용하지 않는다.
3. 그 다음 제품 작업은 실제 워크북 3개를 로컬에서만 읽어, 기존 계약 검사를 통과한 매핑 초안을 만드는 일이다. 닉네임, 원장 셀, 파일은 저장소와 모델 팩에 넣지 않는다.
4. 히트2의 `1.6×0.7` 수식과 수기 기초잔액은 사람 판단이 없다. 판단 전에는 정산 금액으로 쓰지 않는다.

## 아직 하지 않는 일

실제 XLSX 셀의 저장소 적재, Discord OAuth, 봇, OCR, 공식 게임 API 클라이언트, Vercel 프로젝트 생성, 다른 Supabase 프로젝트 생성, `ax-guildops`에 스키마 적용, 공개 배포, 측정값 발표. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/test_check_mapping_proposal.py`이다. 맞는 제안 하나를 받아들이고, 허용 목록 밖 대상, 출처 누락, 승인된 금액으로 적힌 제안을 거부하면 통과한다.
