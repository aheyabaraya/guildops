# 로컬 Supabase CLI

원격 프로젝트는 조직 `guildops`의 `ax-guildops`만이다. `aheyabaraya_prod`에 링크하지 않는다.

`supabase init`과 `supabase link`가 만든 `config.toml`과 `.temp/`는 저장소에 넣지 않는다. 토큰과 DB 비밀번호도 넣지 않는다.

2026-11-23에 `schema/review/apply.sql`을 그 프로젝트에 실행했다. 공개 스키마 표 26개, 행 0개. `bin/guildops serve`는 이 프로젝트를 읽지 않고 메모리 SQLite를 쓴다.
