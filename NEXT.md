# 다음에 할 일

이 파일은 다음 세션이 작업을 시작하기 전에 읽는 작업 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-22. 기계 버전은 `0.2.8`이다. 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

AX 그래프는 `ax-agent/`에 있다. 노드를 쓰는 모델 컨텍스트는 `ax-agent/model-context/`다. 작성 계획 원문은 `goals/ax-agent-model-context.md`다. 로컬 서비스 화면은 한 달 시나리오 대시보드까지 동작하고, 목표 원문은 `goals/guildops-service.md`다.

지금 손대는 순서는 `goals/plans/`다. 면의 목적은 `goals/guildops-service-face.md`다. 01·02 문서는 이 PR에서 잠갔다. 03부터 07까지는 이 PR에 있다. 다음 코드는 `goals/plans/08-sheets-mcp.md`다. `ax-guildops` 적용 SQL은 사람 패킷이다. 이 코드는 적용하지 않는다. 챗봇은 Grok CLI 4.6 medium이다. 실 워크북으로 로컬 화면을 시험한다. 구글 시트는 연결과 기록 때만. `ax-agent/` 노드·러너 구현은 09다. 이 문서 PR의 `work_units`·적용 팩은 설계 맥락이다.

## 지금 저장소에 있는 것

- v0.4 설계서와 목적 원고, 목적과 상태의 분리, 작업 지침, 위키
- 매핑 제안 계약과 표준 라이브러리 검사
- 아이돌 패턴과 공개 제품 비교, 열린 서비스 격차 목록
- 이 다음 작업 목록

로컬에 있는 것: 합성 시트 어댑터, 계약 검사를 거치는 매핑 승인, 균등 분배와 원장, 길드 범위 조회, 7일 대시보드, 칸 요약 챗봇, 총무 시트 연결과 기록.

없는 것: min이 승인한 스키마 잠금, Discord 로그인, OCR, 공개 배포, 서비스 URL. `ax-agent/` 구현은 지금 하지 않는다. 구글 시트 OAuth는 08이다. `ax-guildops` SQL 적용은 사람 패킷(`schema/review/PACKET.md`) 뒤다.

채택: D27 대시보드+챗봇, D28 서비스 먼저·그래프는 나중, D29 시트 재조합은 도구. D26 한 시트 UI는 철회.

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

## 다음 세션이 이어서 할 일

2026-11-21에 사람이 정한 방향이다. 이 목록을 했다고 적기 전에는 구현하지 않는다. 스키마 잠금도 아니다. 상세 조사는 `wiki/findings.md`의 같은 날짜 절을 본다.

사람이 쓸 구조는 게임, 그 아래 길드, 그 아래 구성원이다. 사용자와 캐릭터, 운영자와 승인자의 예시 데이터는 가상 값만 쓴다. 실제 닉네임은 넣지 않는다.

시트는 유입의 첫 입력이다. 그 다음부터 참여, 보스 시간, 아이템, 분배는 사람이 이 데이터베이스에서 관리한다. 매번 시트를 다시 넣지 않는다. 처음 연결과 보탐 기록할 때만 시트에 붙는다. 조회는 DB다. 로컬은 실 xlsx가 연결의 대타다. `ax-guildops` 적용은 사람 패킷 뒤다. Google Sheets MCP는 `goals/plans/08`이다.

첫 시트는 공통 구조로 맞춘 뒤에 들어온다. 챗봇은 그 구조에 맞게 정리하는 방법을 안내하고, 들어온 기록이 그 구조를 따르게 한다. 챗봇은 금액을 승인하지 못하고, 신원을 합치지 못하고, 목록 밖 표를 만들지 못한다. 호출은 기능 팩 하나와 Grok CLI medium이다.

구성원 관리 안의 정산 요소는 보스 시간, 보스 아이템 등급, 공성 분배금, 세금, 그리고 시트에 이미 있는 다른 분배 요소다. 등급, 세율, 수식, 기초잔액은 게임마다 시트의 기존 기준을 읽어 제안한다. 시트에 없는 숫자를 만들지 않는다. 셀 원문과 닉네임은 저장소에 넣지 않는다.

공성전이 있는 게임은 별도 조사다. 조사 결과를 보기 전에 공성 규칙을 세 게임의 공통 정책으로 넣지 않는다. 조사를 새 포트폴리오 케이스로 만들지 않는다.

`operator=approver`는 가상 데이터에 운영자와 승인자를 두라는 표기다. 두 역할을 한 사람으로 합치면 D16과 충돌한다. 다음 세션은 구현 전에 이 한 줄을 확인하고, 확인 전에는 작성자와 승인자를 다른 사람으로 유지한다.

이 세션에서 초안까지 둔 것: `schema/draft/schema.sql`의 게임, 길드, 구성원, 보스 시간, 아이템 등급, 전리품, 지급, 기초잔액. `schema/draft/scenario_month.sql`의 2026-11-02부터 2026-11-27까지 가상 한 달. 검사 `python3 -m unittest service.test_scenario_month`가 그 파일을 스키마에 넣는다. 원격 데이터베이스에는 적용하지 않았다.

시트 이름 73개에는 `공성`과 `세금`이 없다. 그 두 요소는 원작 공개 정보로 종류만 두었고, 세율과 분배금 숫자는 비워 두었다. 제우스는 침공 보스와 요새전, 히트2는 공성, 로드나인은 월요일 초기화 길드 보스라는 공개 일정을 시나리오 시각에만 썼다.

서비스 세션은 한 달 시나리오 위의 로컬 화면에서 유입 이후 입력, 다른 사람의 승인, 원장, 구성원 조회를 동작시킨다. 등급, 세율, 수식, 기초잔액 칸은 로컬 워크북에 없어서 unresolved다. 에이전트 그래프와 노드 모델 컨텍스트는 `ax-agent/`에 있다. 챗봇 안내는 아직 없다.

다음 세션의 순서 (`goals/plans/README.md`):

1. 대시보드 규격. 7일, 전투력 포함, 토스 UX 원칙. `01-dashboard-spec.md` — **이 PR에서 문서 잠금.**
2. 시트 병합. 핵심 시트 다섯 장. `02-sheet-merge.md` — **이 PR에서 문서 잠금.**
3. 어댑터가 전투력·참여·포인트를 뽑게. `03-adapters-essentials.md` — **이 PR에 코드.**
4. 실파일로 로컬 대시보드. `04-local-dashboard.md` — **이 PR에 코드.**
5. Grok 4.6 medium 챗봇. `05-chatbot-grok.md` — **이 PR에 코드.**
6. 처음 연결과 기록할 때만 시트. `06-connect-and-record.md` — **이 PR에 코드.**
7. Supabase `ax-guildops`. `07-supabase.md` — **이 PR에 코드.** 적용은 사람.
8. 구글 시트 MCP. `08-sheets-mcp.md` — **다음 코드.**
9. 그다음 제작 그래프. `09-ax-agent-after.md`

`ax-guildops`에 SQL을 이 코드가 적용하지 않는다. Phase 0 잠금 문서를 승인된 것처럼 만들지 않는다.

## 아직 하지 않는 일

실제 XLSX 셀의 저장소 적재, Discord OAuth, 봇, OCR, 공식 게임 API 클라이언트, Vercel 프로젝트 생성, 다른 Supabase 프로젝트 생성, `ax-guildops`에 스키마 적용, 공개 배포, 측정값 발표. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/test_check_mapping_proposal.py`이다. 맞는 제안 하나를 받아들이고, 허용 목록 밖 대상, 출처 누락, 승인된 금액으로 적힌 제안을 거부하면 통과한다.
