-- 006: model_usage_logs readable only by the service admin (D64, V20).
-- Scope: guildops_v07 only. Forbidden target: aheyabaraya_prod.
-- 005 let guild members read their guild's usage rows; an admin saw only their guilds.

create or replace function guildops_v07.current_user_is_admin()
returns boolean
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select coalesce(
    (select u.is_admin from guildops_v07.users u
      where u.id = nullif(current_setting('app.user_id', true), '')::uuid),
    false)
$$;

revoke all on function guildops_v07.current_user_is_admin() from public;
grant execute on function guildops_v07.current_user_is_admin() to guildops_app;

drop policy if exists app_select on guildops_v07.model_usage_logs;
drop policy if exists admin_select on guildops_v07.model_usage_logs;
create policy admin_select on guildops_v07.model_usage_logs
  for select
  to guildops_app
  using (guildops_v07.current_user_is_admin());
