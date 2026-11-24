-- 018: pooled login role starts as guildops_app on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. guildops_app_login stays without table grants. Role may be absent
-- on a fresh project, so the ALTER is guarded.

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app_login')
     and exists (select 1 from pg_roles where rolname = 'guildops_app') then
    execute 'alter role guildops_app_login set role guildops_app';
  end if;
end
$$;
