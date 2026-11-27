# 로컬 Supabase CLI

원격 프로젝트는 조직 `guildops`의 `ax-guildops`만이다. `aheyabaraya_prod`에 링크하지 않는다.

`supabase init`과 `supabase link`가 만든 `config.toml`과 `.temp/`는 저장소에 넣지 않는다. 토큰과 DB 비밀번호도 넣지 않는다.

2026-11-23에 `apply.sql`과 `rls.sql`과 합성 시드를 실행했다. `product/bin/guildops serve`는 메모리 SQLite다. `product/bin/guildops serve --remote`는 DualConn이다. 조회는 시작 때 받은 캐시, 쓰기는 커밋 때 링크된 `ax-guildops`다. Discord 로그인은 없다.
