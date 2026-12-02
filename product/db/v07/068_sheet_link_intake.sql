-- 068: 시트 넣기 by Google Sheets link (D108, min 2026-12-03 "총무가 파일 올릴 때, 구글 시트 링크로도 올릴 수 있게
-- 해주실래요? 어차피 구글 시트 링크로만 받을 수 있게 하면 되잖아.").
-- Not applied remotely: the supervisor applies it. Project ax-guildops, schema guildops_v07 only. Idempotent.
--
-- Flow: the face checks the session (operator of the guild, D100) and sends the link to the job server; the job server
-- (role guildops_worker, token-protected) fetches docs.google.com/spreadsheets/d/<id>/export?format=xlsx and stores the
-- bytes through the 052 chunked upload, so the file lands exactly where a chunked file upload lands (ingest_files,
-- ingest_jobs, same sha256, same 044/063 guards). The functions below are the worker's only way in:
--   ingest_sheet_link_prepare(guild, actor, sheet)        before any fetch: operator, not demo, no active job, fewer
--                                                          than five stored files; sheet null -> the stored link
--   ingest_sheet_link_begin(guild, actor, sheet, size, sha256)
--                                                          the 052 begin, the upload marked with the sheet id. The same
--                                                          content as the guild's newest finished job (confirmed or
--                                                          unchanged, its binding stored) answers {unchanged} instead:
--                                                          no file, no job, only the link's fetched_at moves
--   ingest_sheet_link_chunk(upload, actor, seq, base64)    the 052 piece
--   ingest_sheet_link_finish(upload, actor, runner)       the 052 finish (hash check, 063 ingest_enqueue_upload), then
--                                                          the guild's link row is written
-- Each sets app.user_id to the operator for its own transaction and calls the 052/063 function, so the operator check,
-- the per-guild lock and every size/zip/hash guard are the ones a file upload gets.
-- Who: these four are the work server's (guildops_worker only, behind the job token), like 065's
-- screenshot_read_admit_worker(p_user). `p_operator` is the user id the face's session check found, not a session the
-- database can see (the worker has no session), which is why it is not named p_actor (019's rule binds p_actor to
-- app.user_id). The SQL checks it again: the user must be the guild's operator (membership role 'operator', D100).
-- The face reads the link's state with ingest_sheet_link_read(guild) (guildops_app, operator only): whether a link
-- is kept, when it was last fetched and how that ended. The sheet id itself never goes back to the page.
-- One link per guild (the newest one the operator gave). Rows hold the sheet id, ids, a hash and times; no cell value.

-- 1. the guild's sheet link (private: the functions below are the only way in or out)
create table if not exists guildops_v07.ingest_sheet_links (
  guild_id uuid primary key references guildops_v07.guilds(id),
  sheet_id text not null check (sheet_id ~ '^[A-Za-z0-9_-]{20,128}$'),
  added_by uuid not null,
  created_at timestamptz not null default now(),
  fetched_by uuid not null,
  fetched_at timestamptz not null default now(),
  last_sha256 text check (last_sha256 is null or last_sha256 ~ '^[0-9a-f]{64}$'),
  last_job_id uuid,
  last_result text not null default 'queued' check (last_result in ('queued', 'unchanged'))
);

alter table guildops_v07.ingest_sheet_links enable row level security;
revoke all on table guildops_v07.ingest_sheet_links from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    revoke all on table guildops_v07.ingest_sheet_links from guildops_app;
  end if;
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    revoke all on table guildops_v07.ingest_sheet_links from guildops_worker;
  end if;
end
$$;

-- an upload begun from a link carries its sheet id until finish writes the link row (052 rows are private too)
alter table guildops_v07.ingest_uploads add column if not exists sheet_id text;
do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'ingest_uploads_sheet_id_check' and conrelid = 'guildops_v07.ingest_uploads'::regclass
  ) then
    alter table guildops_v07.ingest_uploads
      add constraint ingest_uploads_sheet_id_check check (sheet_id is null or sheet_id ~ '^[A-Za-z0-9_-]{20,128}$');
  end if;
end
$$;

-- 2. before any fetch: who, which guild, which sheet, and the early refusals (finish checks them again under the lock)
create or replace function guildops_v07.ingest_sheet_link_prepare(p_guild text, p_operator uuid, p_sheet text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_demo boolean;
  v_role text;
  v_sheet text;
begin
  if p_operator is null then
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
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_operator;
  if v_role is distinct from 'operator' then  -- D100: the operator only
    raise exception 'not_staff';
  end if;
  v_sheet := nullif(p_sheet, '');
  if v_sheet is null then
    select l.sheet_id into v_sheet from ingest_sheet_links l where l.guild_id = v_guild;
    if v_sheet is null then
      raise exception 'no_sheet_link';
    end if;
  end if;
  if v_sheet !~ '^[A-Za-z0-9_-]{20,128}$' then
    raise exception 'bad_sheet_link';
  end if;
  if exists (select 1 from ingest_jobs where guild_id = v_guild and status in ('queued', 'running')) then
    raise exception 'job_active';
  end if;
  if (select count(*) from ingest_files where guild_id = v_guild) >= 5 then
    raise exception 'too_many_files';
  end if;
  return jsonb_build_object('guild_id', v_guild, 'sheet_id', v_sheet);
end;
$$;

-- 3. begin: the 052 begin for the actor, or {unchanged} when the guild's newest finished job read these same bytes
create or replace function guildops_v07.ingest_sheet_link_begin(p_guild text, p_operator uuid, p_sheet text, p_size integer, p_sha256 text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_prep jsonb;
  v_guild uuid;
  v_sheet text;
  v_last record;
  v_out jsonb;
begin
  v_prep := ingest_sheet_link_prepare(p_guild, p_operator, p_sheet);
  v_guild := (v_prep->>'guild_id')::uuid;
  v_sheet := v_prep->>'sheet_id';
  if p_sha256 is null or p_sha256 !~ '^[0-9a-f]{64}$' then
    raise exception 'bad_sha256';
  end if;
  select j.id, j.status, j.workbook_sha256 into v_last
  from ingest_jobs j
  where j.guild_id = v_guild and j.status not in ('queued', 'running')
  order by j.created_at desc, j.id desc
  limit 1;
  if v_last.id is not null and v_last.status in ('confirmed', 'unchanged') and v_last.workbook_sha256 = p_sha256
     and not ingest_job_binding_missing(v_last.id) then
    insert into ingest_sheet_links as l (guild_id, sheet_id, added_by, fetched_by, fetched_at, last_sha256, last_job_id, last_result)
    values (v_guild, v_sheet, p_operator, p_operator, now(), p_sha256, v_last.id, 'unchanged')
    on conflict (guild_id) do update
      set sheet_id = excluded.sheet_id,
          added_by = case when l.sheet_id = excluded.sheet_id then l.added_by else excluded.added_by end,
          created_at = case when l.sheet_id = excluded.sheet_id then l.created_at else now() end,
          fetched_by = excluded.fetched_by, fetched_at = now(), last_sha256 = excluded.last_sha256,
          last_job_id = excluded.last_job_id, last_result = 'unchanged';
    return jsonb_build_object('unchanged', true, 'job_id', v_last.id, 'sha256', p_sha256);
  end if;
  perform set_config('app.user_id', p_operator::text, true);
  v_out := ingest_upload_begin(v_guild::text, p_operator, p_size, p_sha256);
  update ingest_uploads set sheet_id = v_sheet where id = (v_out->>'upload_id')::uuid;
  return v_out || jsonb_build_object('unchanged', false);
end;
$$;

-- 4. one piece: the 052 piece for the actor (who must be the upload's own operator, 063)
create or replace function guildops_v07.ingest_sheet_link_chunk(p_upload uuid, p_operator uuid, p_seq integer, p_b64 text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_operator is null then
    raise exception 'actor_mismatch';
  end if;
  if not exists (select 1 from ingest_uploads u where u.id = p_upload and u.sheet_id is not null) then
    raise exception 'upload_unknown';  -- a file upload's pieces are the face's, never the worker's
  end if;
  perform set_config('app.user_id', p_operator::text, true);
  return ingest_upload_chunk(p_upload, p_operator, p_seq, p_b64);
end;
$$;

-- 5. finish: the 052 finish (every piece, size, sha256, then 063 ingest_enqueue_upload), then the guild's link row
create or replace function guildops_v07.ingest_sheet_link_finish(p_upload uuid, p_operator uuid, p_runner text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_up ingest_uploads%rowtype;
  v_out jsonb;
begin
  if p_operator is null then
    raise exception 'actor_mismatch';
  end if;
  select * into v_up from ingest_uploads u where u.id = p_upload;
  if not found or v_up.sheet_id is null then
    raise exception 'upload_unknown';
  end if;
  perform set_config('app.user_id', p_operator::text, true);
  v_out := ingest_upload_finish(p_upload, p_operator, p_runner);
  insert into ingest_sheet_links as l (guild_id, sheet_id, added_by, fetched_by, fetched_at, last_sha256, last_job_id, last_result)
  values (v_up.guild_id, v_up.sheet_id, p_operator, p_operator, now(), v_out->>'sha256', (v_out->>'job_id')::uuid, 'queued')
  on conflict (guild_id) do update
    set sheet_id = excluded.sheet_id,
        added_by = case when l.sheet_id = excluded.sheet_id then l.added_by else excluded.added_by end,
        created_at = case when l.sheet_id = excluded.sheet_id then l.created_at else now() end,
        fetched_by = excluded.fetched_by, fetched_at = now(), last_sha256 = excluded.last_sha256,
        last_job_id = excluded.last_job_id, last_result = 'queued';
  return v_out || jsonb_build_object('unchanged', false);
end;
$$;

-- 6. the panel's read (the face, guildops_app, the session's user in app.user_id): the operator of the guild only.
-- No sheet id: the page says a link is kept and when it was fetched, and 다시 가져오기 asks the job server by guild.
create or replace function guildops_v07.ingest_sheet_link_read(p_guild text)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_actor uuid;
  v_guild uuid;
  v_out jsonb;
begin
  v_actor := nullif(current_setting('app.user_id', true), '')::uuid;
  v_guild := guild_uuid(p_guild);
  if v_actor is null or v_guild is null then
    return null;
  end if;
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = v_actor and m.role = 'operator') then
    return null;
  end if;
  select jsonb_build_object('fetched_at', l.fetched_at, 'last_result', l.last_result, 'last_job_id', l.last_job_id)
    into v_out
  from ingest_sheet_links l where l.guild_id = v_guild;
  return v_out;
end;
$$;

revoke all on function
  guildops_v07.ingest_sheet_link_prepare(text, uuid, text),
  guildops_v07.ingest_sheet_link_begin(text, uuid, text, integer, text),
  guildops_v07.ingest_sheet_link_chunk(uuid, uuid, integer, text),
  guildops_v07.ingest_sheet_link_finish(uuid, uuid, text),
  guildops_v07.ingest_sheet_link_read(text)
from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function
      guildops_v07.ingest_sheet_link_prepare(text, uuid, text),
      guildops_v07.ingest_sheet_link_begin(text, uuid, text, integer, text),
      guildops_v07.ingest_sheet_link_chunk(uuid, uuid, integer, text),
      guildops_v07.ingest_sheet_link_finish(uuid, uuid, text)
    to guildops_worker;
  end if;
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    grant execute on function guildops_v07.ingest_sheet_link_read(text) to guildops_app;
  end if;
end
$$;
