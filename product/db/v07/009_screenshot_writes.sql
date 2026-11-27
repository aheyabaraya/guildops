-- Screenshot confirm writes for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. No image, prompt, or raw token columns.
-- Operator inserts combat power snapshots and loot rows after confirming
-- screenshot rows. Usage log insert is the calling user only.

grant insert on
  guildops_v07.combat_power_snapshots,
  guildops_v07.loot_records,
  guildops_v07.model_usage_logs
to guildops_app;

grant usage, select on all sequences in schema guildops_v07 to guildops_app;

drop policy if exists operator_insert on guildops_v07.combat_power_snapshots;
create policy operator_insert on guildops_v07.combat_power_snapshots
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists operator_insert on guildops_v07.loot_records;
create policy operator_insert on guildops_v07.loot_records
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists app_insert on guildops_v07.model_usage_logs;
create policy app_insert on guildops_v07.model_usage_logs
  for insert
  to guildops_app
  with check (
    (user_id is null or user_id = nullif(current_setting('app.user_id', true), '')::uuid)
    and (
      guild_id is null
      or guild_id in (
        select m.guild_id
        from guildops_v07.memberships m
        where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
      )
    )
  );
