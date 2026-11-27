-- 015: URL guild names (slugs). The face routes use /g/<slug>; queries resolve slug -> uuid.
-- Scope: guildops_v07 only. Forbidden target: aheyabaraya_prod.
alter table guildops_v07.guilds add column if not exists slug text;
create unique index if not exists guilds_slug_key on guildops_v07.guilds (slug) where slug is not null;

update guildops_v07.guilds set slug = 'g-zeus'  where id = 'bbbbbbbb-0001-4000-8000-000000000001' and slug is null;
update guildops_v07.guilds set slug = 'g-lords' where id = 'bbbbbbbb-0001-4000-8000-000000000002' and slug is null;
update guildops_v07.guilds set slug = 'g-hit'   where id = 'bbbbbbbb-0001-4000-8000-000000000003' and slug is null;
update guildops_v07.guilds set slug = 'g-demo'  where id = 'bbbbbbbb-0001-4000-8000-000000000099' and slug is null;

-- Resolve a slug or a uuid string to the guild uuid. Returns only the id, so it may run as definer
-- (callers still pass through RLS for every row they read).
create or replace function guildops_v07.guild_uuid(p_ref text)
returns uuid
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select g.id from guildops_v07.guilds g
  where g.slug = p_ref
     or (p_ref ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' and g.id = p_ref::uuid)
  limit 1
$$;
revoke all on function guildops_v07.guild_uuid(text) from public;
grant execute on function guildops_v07.guild_uuid(text) to guildops_app;
