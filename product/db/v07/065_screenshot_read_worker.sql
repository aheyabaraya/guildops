-- 065: screenshot reading in the work server (2026-12-02; D53, D61, D64, D65, D70) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it before the Modal deploy).
--
-- Before: the deployed face had no model key and GUILDOPS_SCREENSHOT_BACKEND=off, so no screenshot was read on the
-- preview. Now the face forwards one image to the work server (POST /screenshot/read, ax-agent/jobserver/screenshot.py),
-- which holds the key. The work server's role (guildops_worker) has no table access, so it gets two functions:
--
-- 1. screenshot_read_admit_worker(guild, game, user): refuses before any model call when the guild does not exist
--    (unknown_guild), plays another game (game_mismatch), or the user is given and is not this guild's operator or an
--    admin (unknown_user, not_operator). Returns the guild id and game slug.
-- 2. screenshot_usage_record_worker(...): one model_usage_logs row per screenshot model call, feature screenshot_read
--    fixed. Counts and codes only (no image, prompt, answer or name). The user is stored only when they are a member of
--    that guild; otherwise the row has no user. 039 model_usage_record_worker stays operator_chat only.

create or replace function guildops_v07.screenshot_read_admit_worker(p_guild text, p_game text, p_user text)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_game text;
begin
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select gm.slug into v_game from guilds g join games gm on gm.id = g.game_id where g.id = v_guild;
  if v_game is distinct from p_game then
    raise exception 'game_mismatch';
  end if;
  if p_user is not null then
    if p_user !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
       or not exists (select 1 from users u where u.id = p_user::uuid) then
      raise exception 'unknown_user';
    end if;
    if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_user::uuid and m.role = 'operator')
       and not exists (select 1 from users u where u.id = p_user::uuid and u.is_admin) then
      raise exception 'not_operator';
    end if;
  end if;
  return jsonb_build_object('guild_id', v_guild, 'game', v_game);
end;
$$;

create or replace function guildops_v07.screenshot_usage_record_worker(
  p_guild text, p_user text, p_backend text, p_model text, p_input integer, p_output integer,
  p_cache_read integer, p_cache_write integer, p_cost numeric, p_latency integer, p_ok boolean, p_error text,
  p_context_hash text
)
returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_user uuid;
  v_id bigint;
begin
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  if p_backend not in ('claude_cli', 'anthropic_api') then
    raise exception 'backend_not_allowed';
  end if;
  if p_user ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    select m.user_id into v_user from memberships m where m.guild_id = v_guild and m.user_id = p_user::uuid;
  end if;
  insert into model_usage_logs (feature, backend, model, guild_id, user_id, input_tokens, output_tokens,
    cache_read_tokens, cache_write_tokens, cost_usd, latency_ms, ok, error_kind, context_hash)
  values ('screenshot_read', p_backend, left(coalesce(p_model, ''), 80), v_guild, v_user, greatest(coalesce(p_input, 0), 0),
    greatest(coalesce(p_output, 0), 0), greatest(coalesce(p_cache_read, 0), 0), greatest(coalesce(p_cache_write, 0), 0),
    p_cost, p_latency, coalesce(p_ok, false), left(p_error, 60), p_context_hash)
  returning id into v_id;
  return v_id;
end;
$$;

revoke all on function guildops_v07.screenshot_read_admit_worker(text, text, text) from public, anon, authenticated;
revoke all on function guildops_v07.screenshot_usage_record_worker(text, text, text, text, integer, integer, integer, integer, numeric, integer, boolean, text, text) from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function guildops_v07.screenshot_read_admit_worker(text, text, text) to guildops_worker;
    grant execute on function guildops_v07.screenshot_usage_record_worker(text, text, text, text, integer, integer, integer, integer, numeric, integer, boolean, text, text) to guildops_worker;
  end if;
end
$$;
