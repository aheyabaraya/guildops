# 사람 검토 패킷 — `ax-guildops` 표 적용

상태: 검토. min의 Phase 0 잠금이 아니다. 이 패킷을 읽었다고 스키마가 승인된 것이 아니다. 적용은 사람이 한다. 이 프로세스와 테스트는 SQL을 원격에 실행하지 않는다.

대상 프로젝트는 조직 `guildops`의 `ax-guildops`만이다. `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다.

## 사람에게 묻는 일

1. `schema/review/apply.sql`의 표 이름이 로컬 `schema/draft/schema.sql`과 같은지 본다. 검사 `python3 check/check_remote_schema.py`가 그 이름을 맞춘다.
2. 적용할 프로젝트 이름이 `ax-guildops`인지 확인한다.
3. 실닉과 실금액을 넣지 않는다. 넣을 데이터가 있으면 합성 시나리오(`schema/draft/scenario_month.sql`에서 `PRAGMA`를 뺀 것)만 쓴다.
4. 적용 뒤에 `gaps/SERVICE_GAPS.md`의 보안 항목(G1, G2, G3, G4, G18)을 닫혔다고 적지 않는다. 이 패킷은 RLS·시크릿 회전·행 단위 권한을 잠그지 않는다.
5. 적용을 결정하면 사람이 SQL 편집기에서 `apply.sql`을 실행한다. 에이전트에게 적용을 맡기지 않는다.

## 적용 SQL

파일: `schema/review/apply.sql`

포함하는 것: 로컬과 같은 표. `source_workbooks`(연결 메타), `character_specs`(전투력·포인트·은행 후보, `amount_effect`는 `none`).

넣지 않는 것: INSERT, 닉네임, 원장 금액, 로컬 파일 경로 값, 토큰.

`source_workbooks.path`는 로컬 경로용이다. 원격에는 `sheet_id`와 `last_sync_at`만 채워도 된다. 경로 값을 커밋하거나 채팅에 붙이지 않는다.

## 전환

적용 전 진실은 로컬 SQLite다. `bin/guildops serve`는 메모리 SQLite를 읽는다.

적용 뒤에도 이 슬라이스의 `service/store.py`는 SQLite다. 대시보드가 `ax-guildops`를 읽게 바꾸는 손은 사람 승인 다음이다. Postgres 드라이버를 이 패킷이 넣지 않는다.

## 거절

- 프로젝트 `aheyabaraya_prod`
- 사람 승인 없는 적용 요청
- 토큰·연결 문자열을 저장소나 채팅에 붙이는 일
- 이 패킷을 승인된 스키마 잠금으로 올리는 일
