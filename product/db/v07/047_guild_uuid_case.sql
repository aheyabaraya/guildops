-- 047: guild_uuid(slug) must not cast a slug to uuid (2026-12-01, fresh guilds after a data wipe).
-- 015 wrote `slug = ref or (ref ~* uuid_pattern and id = ref::uuid)`. Postgres does not promise that order:
-- with an index plan on id (e.g. small or freshly truncated tables) it evaluates `ref::uuid` as the index key
-- and a slug like 'g-zeus-qa' raises "invalid input syntax for type uuid". The cast now sits inside CASE, so it
-- only runs for uuid-shaped input; the id index stays usable. Same signature, grants unchanged.

create or replace function guildops_v07.guild_uuid(p_ref text)
returns uuid
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select g.id from guildops_v07.guilds g
  where g.slug = p_ref
     or g.id = (case when p_ref ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then p_ref::uuid end)
  limit 1
$$;
revoke all on function guildops_v07.guild_uuid(text) from public;
grant execute on function guildops_v07.guild_uuid(text) to guildops_app;
