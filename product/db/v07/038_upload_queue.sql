-- 038: the web face queues an uploaded workbook for the work server (plan 23, NEXT step 3).
-- Not applied remotely: min says when. Project ax-guildops, schema guildops_v07 only. Idempotent.
--
-- The face (role guildops_app) calls ingest_enqueue_upload with the session's user id. The function checks that the
-- caller is the operator or approver of that guild, stores the bytes in ingest_files (030, no table grants to the app)
-- and queues one ingest_jobs row whose workbook_ref is 'ingest_files:<file id>'. The work server (guildops_worker)
-- claims it with ingest_claim_job (030). One active job per guild; at most five stored uploads per guild.
-- The row holds ids and a hash; no cell values and no member names.

create or replace function guildops_v07.ingest_enqueue_upload(p_guild text, p_actor uuid, p_bytes bytea)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_demo boolean;
  v_game text;
  v_role text;
  v_size integer;
  v_sha text;
  v_file uuid;
  v_job uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select coalesce(g.is_demo, false), gm.slug into v_demo, v_game
  from guilds g join games gm on gm.id = g.game_id
  where g.id = v_guild;
  if v_demo then
    raise exception 'demo_guild';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null or v_role not in ('operator', 'approver') then
    raise exception 'not_staff';
  end if;
  v_size := coalesce(octet_length(p_bytes), 0);
  if v_size = 0 then
    raise exception 'file_empty';
  end if;
  if v_size > 10485760 then
    raise exception 'file_too_large';
  end if;
  if substring(p_bytes from 1 for 4) <> '\x504b0304'::bytea then
    raise exception 'not_xlsx';
  end if;
  -- two uploads for one guild at the same moment: the second waits here, then sees the first job
  perform pg_advisory_xact_lock(hashtextextended('ingest_enqueue_upload:' || v_guild::text, 0));
  if exists (select 1 from ingest_jobs where guild_id = v_guild and status in ('queued', 'running')) then
    raise exception 'job_active';
  end if;
  if (select count(*) from ingest_files where guild_id = v_guild) >= 5 then
    raise exception 'too_many_files';
  end if;
  v_sha := encode(sha256(p_bytes), 'hex');
  insert into ingest_files (guild_id, sha256, size_bytes, bytes, uploaded_by)
  values (v_guild, v_sha, v_size, p_bytes, p_actor::text)
  returning id into v_file;
  insert into ingest_jobs (guild_id, game, workbook_ref, actor, status)
  values (v_guild, v_game, 'ingest_files:' || v_file::text, p_actor::text, 'queued')
  returning id into v_job;
  return jsonb_build_object('job_id', v_job, 'file_id', v_file, 'sha256', v_sha);
end;
$$;

revoke all on function guildops_v07.ingest_enqueue_upload(text, uuid, bytea) from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    grant execute on function guildops_v07.ingest_enqueue_upload(text, uuid, bytea) to guildops_app;
  end if;
end
$$;
