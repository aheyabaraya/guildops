-- 063: only the operator puts sheets in (D100, min 2026-12-02 "승인자라는 건 제외합니다").
--
-- 038/044/052 let the operator or the approver of a guild queue a workbook upload. The approver no longer uploads:
-- 시트 넣기 is the operator's alone. Approving money by another person (007·025·032) is unchanged, and the approver
-- keeps every read. The three functions that decide who may upload are re-created with the 044/052 bodies copied
-- whole; only the role check changed (marked "063"):
--   ingest_enqueue_upload(text, uuid, bytea, text)  one-request upload and the chat attachment (044; the 038
--                                                   three-argument form calls this one)
--   ingest_upload_begin(text, uuid, integer, text)  chunked upload, begin (052)
--   ingest_upload_owned(uuid, uuid)                 chunked upload, every later step: chunk, tail, finish, abort (052)
-- An approver now gets not_staff (the face answers 403). An upload an approver began before this is applied can no
-- longer be filled or finished; it expires as before (ingest_files_expire).
-- No table, grant or signature change (create or replace keeps the 044/052 grants). Apply after 061 (062 is another
-- stream's). The face change that goes with it (routes, nav, chat) works without 063, and 063 without it.

create or replace function guildops_v07.ingest_enqueue_upload(p_guild text, p_actor uuid, p_bytes bytea, p_runner text)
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
  if p_runner is not null and p_runner !~ '^[a-z0-9_-]{1,20}$' then
    raise exception 'bad_runner';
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
  if v_role is distinct from 'operator' then  -- 063 (D100): the operator only; was operator or approver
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
  insert into ingest_jobs (guild_id, game, workbook_ref, actor, status, runner)
  values (v_guild, v_game, 'ingest_files:' || v_file::text, p_actor::text, 'queued', p_runner)
  returning id into v_job;
  return jsonb_build_object('job_id', v_job, 'file_id', v_file, 'sha256', v_sha, 'runner', p_runner);
end;
$$;

create or replace function guildops_v07.ingest_upload_owned(p_upload uuid, p_actor uuid)
returns guildops_v07.ingest_uploads
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_up ingest_uploads%rowtype;
  v_role text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  select * into v_up from ingest_uploads where id = p_upload;
  if not found or v_up.expires_at < now() then
    raise exception 'upload_unknown';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_up.guild_id and m.user_id = p_actor;
  if v_role is distinct from 'operator' then  -- 063 (D100): the operator only; was operator or approver
    raise exception 'not_staff';
  end if;
  if v_up.actor <> p_actor then
    raise exception 'upload_unknown';  -- another staff member's upload is not this person's to fill or finish
  end if;
  return v_up;
end;
$$;

create or replace function guildops_v07.ingest_upload_begin(p_guild text, p_actor uuid, p_size integer, p_sha256 text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_demo boolean;
  v_role text;
  v_chunk constant integer := 1048576;
  v_id uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select coalesce(g.is_demo, false) into v_demo from guilds g where g.id = v_guild;
  if v_demo then
    raise exception 'demo_guild';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is distinct from 'operator' then  -- 063 (D100): the operator only; was operator or approver
    raise exception 'not_staff';
  end if;
  if p_size is null or p_size <= 0 then
    raise exception 'file_empty';
  end if;
  if p_size > 10485760 then
    raise exception 'file_too_large';
  end if;
  if p_sha256 is null or p_sha256 !~ '^[0-9a-f]{64}$' then
    raise exception 'bad_sha256';
  end if;
  -- early answers; finish checks both again under the per-guild lock
  if exists (select 1 from ingest_jobs where guild_id = v_guild and status in ('queued', 'running')) then
    raise exception 'job_active';
  end if;
  if (select count(*) from ingest_files where guild_id = v_guild) >= 5 then
    raise exception 'too_many_files';
  end if;
  delete from ingest_uploads where guild_id = v_guild and (expires_at < now() or actor = p_actor);
  if (select count(*) from ingest_uploads where guild_id = v_guild) >= 3 then
    raise exception 'too_many_uploads';
  end if;
  insert into ingest_uploads (guild_id, actor, size_bytes, sha256, chunk_bytes)
  values (v_guild, p_actor, p_size, p_sha256, v_chunk)
  returning id into v_id;
  return jsonb_build_object(
    'upload_id', v_id, 'chunk_bytes', v_chunk, 'chunk_count', (p_size + v_chunk - 1) / v_chunk, 'size', p_size);
end;
$$;
