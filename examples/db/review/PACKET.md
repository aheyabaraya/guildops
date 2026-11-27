# 사람 검토 패킷 — `ax-guildops` 표 적용

상태: 2026-11-23 사람이 빈 표 적용을 채택했다. 같은 날 RLS를 켰고 anon·authenticated 권한을 회수했다. 합성 시나리오만 넣었다. `product/bin/guildops serve --remote`는 DualConn이다. 조회는 캐시, 쓰기는 커밋 때 `ax-guildops`다. 기본 `serve`는 메모리 SQLite다. min의 Phase 0 잠금이 아니다. Discord 멤버십 RLS는 아직이다.

대상 프로젝트는 조직 `guildops`의 `ax-guildops`만이다. `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다.

## 이 패킷이 묻는 결정

**빈 표 26개를 `ax-guildops` 공개 스키마에 만들어도 되는가.**

이 결정은 대시보드를 원격 DB에 붙이는 일이 아니다. 표를 만든 뒤에도 `product/bin/guildops serve`는 메모리 SQLite를 읽는다. 원격에 행을 넣지 않는다. 닉네임과 금액을 올리지 않는다.

| 선택 | 의미 |
| --- | --- |
| 적용해 | 에이전트 또는 사람이 `examples/db/review/apply.sql`을 `ax-guildops`에 실행한다. 빈 표만 생긴다. |
| 보류 | 로컬 SQLite가 진실이다. 표는 만들지 않는다. |
| 거절 | SQL을 버린다. 로컬 초안은 남긴다. |

채팅에서 “채택, 적용해”라고 하면 그다음 손이 실행한다. 파일만 읽은 것은 채택이 아니다.

2026-11-23 채택: 빈 표 적용. 이어서 RLS와 합성 시드, `serve --remote` DualConn 읽기·쓰기를 진행했다. `aheyabaraya_prod`는 쓰지 않았다. Discord 로그인은 없다.

## 왜 사람 손인가

원격에 표를 만드는 일은 되돌리기 어렵다. 빈 프로젝트라도 공개 스키마가 바뀐다. RLS가 없어서 키를 가진 사람은 표를 읽고 쓸 수 있다. 그 위험을 에이전트가 대신 잠그지 않는다.

로컬 화면은 이미 SQLite로 돈다. 표를 지금 안 만들어도 대시보드·챗봇·연결·기록은 그대로다.

## 적용하면 생기는 것

- `ax-guildops` 공개 스키마에 표 26개. 이름은 로컬 `examples/db/draft/schema.sql`과 같다.
- 행은 0개. `apply.sql`에 INSERT가 없다.
- 검사 `python3 check/check_remote_schema.py`가 이미 맞춘 이름.

## 적용해도 안 생기는 것

- 대시보드가 원격을 읽기. `product/service/store.py`는 SQLite다. Postgres 드라이버를 이 패킷이 넣지 않는다.
- 합성 시나리오 데이터. `scenario_month.sql`은 로컬 검사 전용이다. 원격에 넣지 않는다.
- 실닉, 실금액, 로컬 xlsx 경로.
- Discord 로그인, 공개 URL.
- 보안 격차 종료. G1 시크릿, G2 회전, G3 길드 격리, G4 행 단위 권한, G18 암호화는 열린 채로 둔다. RLS를 이 SQL이 만들지 않는다.

## 표

금액은 정수 최소 단위다. 게임마다 데이터베이스를 나누지 않는다. 전투력은 `character_specs`이고 원장이 아니다.

| 묶음 | 표 | 사람이 볼 일 |
| --- | --- | --- |
| 범위 | `games`, `guilds`, `users`, `memberships`, `characters` | 게임 3, 길드, 사람, 역할(`operator`/`approver`/`member`), 캐릭터. |
| 연결 | `source_workbooks` | 시트 id와 마지막 동기화. `path`는 로컬 경로용이라 원격에는 비운 채로 둬도 된다. |
| 스펙 | `character_specs` | 전투력·포인트·은행 후보. `amount_effect`는 `none`. 원장 줄이 아니다. |
| 기록 | `events`, `participations` | 일정과 참석. 참여는 `present` 또는 `unmarked`. |
| 정책 | `policy_versions` | 새 일정은 `equal_split`. 과거 가중치 문구는 검토. |
| 가져오기 | `import_batches`, `source_refs`, `validation_issues` | 시트 유입 검사. 매핑이 금액을 승인하지 않는다. |
| 정산 | `settlement_runs`, `settlement_lines`, `ledger_entries` | 초안 → 다른 사람 승인 → 반영. 잔여는 `remainder`. |
| 거래 | `trades` | 수식 문구. 계산하지 않는다. |
| 아이템 | `items`, `loot_records`, `payouts`, `opening_balances` | 등급·세금·공성·기초잔액은 값이 비거나 검토. |
| 기타 | `aliases`, `character_links`, `evidence`, `audit_events`, `sheet_records` | 별칭·연결·근거·감사·시트 적재 메모. |

`discord_accounts`는 없다. 로그인은 이 패킷의 범위가 아니다.

## 적용 전에 사람이 여는 파일

1. 이 패킷. 위 결정 표에서 하나를 고른다.
2. `examples/db/review/apply.sql`. CREATE TABLE만 있는지, INSERT가 없는지 본다. 약 240줄.
3. `examples/db/draft/REVIEW.md`. 표 역할이 SQL과 같은지 본다.
4. (선택) `python3 check/check_remote_schema.py`. `decision: ACCEPT`이면 로컬·Prisma·적용 SQL 이름이 같다.

셀 값과 닉네임은 이 파일들에 없다. 없어도 된다.

## 위험

- RLS 없음. 서비스 롤 키 또는 anon 키가 있으면 빈 표라도 읽고 쓸 수 있다. 키는 채팅과 저장소에 붙이지 않는다.
- 한 번 만든 표 이름을 나중에 바꾸면 마이그레이션이 된다. 초안이라 Phase 0 잠금은 아니지만, 공개 스키마에 이름이 남는다.
- 잘못된 프로젝트. `aheyabaraya_prod`에 실행하면 다른 제품이다. SQL 편집기 프로젝트 이름이 `ax-guildops`인지 본다.

## 적용 방법 (사람이 “적용해” 한 뒤)

1. Supabase 대시보드에서 조직 `guildops`, 프로젝트 `ax-guildops`를 연다. 리전 ap-southeast-1.
2. SQL 편집기에 `examples/db/review/apply.sql` 전체를 붙여 실행한다. 또는 같은 파일을 에이전트에게 그 프로젝트에만 적용하라고 한다.
3. 공개 스키마에 표 26개가 생기는지 본다. 행 수는 0이다.
4. `wiki/sources/docs/SERVICE_GAPS.md`의 G1–G4, G18을 닫혔다고 고치지 않는다.
5. 대시보드가 원격을 읽게 바꾸는 코드는 이 패킷 다음 손이다.

## 거절

- 프로젝트 `aheyabaraya_prod`
- 사람 승인 없는 적용 요청
- 토큰·연결 문자열을 저장소나 채팅에 붙이는 일
- 이 패킷을 승인된 스키마 잠금으로 올리는 일
- 실닉·실금액을 같이 올리는 일
