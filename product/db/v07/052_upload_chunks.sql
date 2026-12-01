-- 052: a workbook upload goes in as 1 MiB pieces, then one finish call queues the job (real-sheet test 2026-12-01).
-- Not applied remotely: the supervisor applies it. Project ax-guildops, schema guildops_v07 only. Idempotent.
--
-- Why: 038/044 took the whole file as one bytea parameter. postgres.js sends bytea as hex text, so a 7.8 MB workbook
-- was one ~16 MB statement; through the pooler it sat "active, wait Client" for 500+ s, and two such uploads at once
-- failed. A Vercel request body also stops near 4.5 MB, so the deployed face could not carry such a file in one request.
--
-- Flow (the face, role guildops_app, with the session's user id in app.user_id):
--   1. ingest_upload_begin(guild, actor, size, sha256) -> upload id, piece size, piece count. Staff only; refuses early
--      when the guild already has a queued/running job or five stored files, so nobody sends 10 MB to be refused.
--   2. ingest_upload_chunk(upload, actor, seq, base64) once per piece, each its own short statement. Base64 text is
--      4/3 of the bytes (hex was 2x). A piece sent twice replaces itself (a retried request).
--   3. ingest_upload_tail(upload, actor): the last two pieces, so the face can check the zip's central directory
--      (QUEUE_ZIP_LIMITS) before anything is queued.
--   4. ingest_upload_finish(upload, actor, runner): every piece present, total size and sha256 equal to what begin
--      declared, then the pieces are joined in the database and handed to ingest_enqueue_upload (044), which keeps
--      every guard it had (staff, demo, size, zip magic, per-guild lock, one active job, five files) and writes the
--      same ingest_files / ingest_jobs rows. The job server's ingest_job_file read does not change.
--   ingest_upload_abort(upload, actor) drops an unfinished upload (a refused zip check).
-- Unfinished uploads expire after one hour: begin clears the guild's expired ones and the uploader's earlier unfinished
-- one; ingest_files_expire (030, job server housekeeping) clears the rest. Rows hold ids, sizes and a hash; the pieces
-- are the workbook's bytes and, like ingest_files, have no table grants to any app role.

-- 1. staged uploads and their pieces (private: the functions below are the only way in or out)
create table if not exists guildops_v07.ingest_uploads (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  actor uuid not null,
  size_bytes integer not null check (size_bytes > 0 and size_bytes <= 10485760),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  chunk_bytes integer not null check (chunk_bytes between 65536 and 1048576),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null default (now() + interval '1 hour'),
  unique (guild_id, id)
);
create index if not exists ingest_uploads_guild_idx on guildops_v07.ingest_uploads (guild_id, expires_at);

create table if not exists guildops_v07.ingest_upload_chunks (
  upload_id uuid not null,
  guild_id uuid not null,
  seq integer not null check (seq >= 0 and seq < 160),
  bytes bytea not null check (octet_length(bytes) between 1 and 1048576),
  primary key (upload_id, seq),
  foreign key (guild_id, upload_id) references guildops_v07.ingest_uploads (guild_id, id) on delete cascade
);

alter table guildops_v07.ingest_uploads enable row level security;
alter table guildops_v07.ingest_upload_chunks enable row level security;
revoke all on table guildops_v07.ingest_uploads, guildops_v07.ingest_upload_chunks from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    revoke all on table guildops_v07.ingest_uploads, guildops_v07.ingest_upload_chunks from guildops_app;
  end if;
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    revoke all on table guildops_v07.ingest_uploads, guildops_v07.ingest_upload_chunks from guildops_worker;
  end if;
end
$$;

-- 2. who may touch an upload: the session's user, still operator or approver of the upload's guild, who began it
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
  if v_role is null or v_role not in ('operator', 'approver') then
    raise exception 'not_staff';
  end if;
  if v_up.actor <> p_actor then
    raise exception 'upload_unknown';  -- another staff member's upload is not this person's to fill or finish
  end if;
  return v_up;
end;
$$;

-- 3. begin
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
  if v_role is null or v_role not in ('operator', 'approver') then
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

-- 4. one piece (base64 text). Every piece but the last is exactly chunk_bytes long; the last is the rest.
create or replace function guildops_v07.ingest_upload_chunk(p_upload uuid, p_actor uuid, p_seq integer, p_b64 text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_up ingest_uploads%rowtype;
  v_count integer;
  v_want integer;
  v_bytes bytea;
  v_have bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_up := ingest_upload_owned(p_upload, p_actor);
  v_count := (v_up.size_bytes + v_up.chunk_bytes - 1) / v_up.chunk_bytes;
  if p_seq is null or p_seq < 0 or p_seq >= v_count then
    raise exception 'bad_chunk';
  end if;
  v_want := case when p_seq = v_count - 1 then v_up.size_bytes - v_up.chunk_bytes * (v_count - 1) else v_up.chunk_bytes end;
  if p_b64 is null or length(p_b64) > 1398104 then
    raise exception 'bad_chunk';
  end if;
  begin
    v_bytes := decode(p_b64, 'base64');
  exception when others then
    raise exception 'bad_chunk';
  end;
  if coalesce(octet_length(v_bytes), 0) <> v_want then
    raise exception 'bad_chunk';
  end if;
  insert into ingest_upload_chunks (upload_id, guild_id, seq, bytes)
  values (v_up.id, v_up.guild_id, p_seq, v_bytes)
  on conflict (upload_id, seq) do update set bytes = excluded.bytes;
  select coalesce(sum(octet_length(c.bytes)), 0) into v_have from ingest_upload_chunks c where c.upload_id = v_up.id;
  return jsonb_build_object('seq', p_seq, 'received', v_have, 'size', v_up.size_bytes);
end;
$$;

-- 5. the last two pieces (at least 1 MiB unless the file is smaller): the zip's end record and central directory
create or replace function guildops_v07.ingest_upload_tail(p_upload uuid, p_actor uuid)
returns table (tail bytea, tail_offset integer, size_bytes integer)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_up ingest_uploads%rowtype;
  v_count integer;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_up := ingest_upload_owned(p_upload, p_actor);
  v_count := (v_up.size_bytes + v_up.chunk_bytes - 1) / v_up.chunk_bytes;
  if (select count(*) from ingest_upload_chunks c where c.upload_id = v_up.id) <> v_count then
    raise exception 'upload_incomplete';
  end if;
  return query
  select string_agg(c.bytes, ''::bytea order by c.seq), greatest(v_count - 2, 0) * v_up.chunk_bytes, v_up.size_bytes
  from ingest_upload_chunks c
  where c.upload_id = v_up.id and c.seq >= v_count - 2;
end;
$$;

-- 6. finish: join the pieces, check them against begin, queue through 044's ingest_enqueue_upload
create or replace function guildops_v07.ingest_upload_finish(p_upload uuid, p_actor uuid, p_runner text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_up ingest_uploads%rowtype;
  v_count integer;
  v_bytes bytea;
  v_out jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_up := ingest_upload_owned(p_upload, p_actor);
  v_count := (v_up.size_bytes + v_up.chunk_bytes - 1) / v_up.chunk_bytes;
  if (select count(*) from ingest_upload_chunks c where c.upload_id = v_up.id) <> v_count then
    raise exception 'upload_incomplete';
  end if;
  select string_agg(c.bytes, ''::bytea order by c.seq) into v_bytes from ingest_upload_chunks c where c.upload_id = v_up.id;
  if coalesce(octet_length(v_bytes), 0) <> v_up.size_bytes then
    raise exception 'upload_incomplete';
  end if;
  if encode(sha256(v_bytes), 'hex') <> v_up.sha256 then
    raise exception 'upload_hash_mismatch';
  end if;
  v_out := ingest_enqueue_upload(v_up.guild_id::text, p_actor, v_bytes, p_runner);
  delete from ingest_uploads where id = v_up.id;
  return v_out;
end;
$$;

-- 7. drop an unfinished upload of one's own (a refused zip check, a cancelled upload)
create or replace function guildops_v07.ingest_upload_abort(p_upload uuid, p_actor uuid)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_up ingest_uploads%rowtype;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_up := ingest_upload_owned(p_upload, p_actor);
  delete from ingest_uploads where id = v_up.id;
end;
$$;

-- 8. job server housekeeping (030) also clears expired unfinished uploads; the count it returns is still files only
create or replace function guildops_v07.ingest_files_expire()
returns integer
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n integer;
begin
  delete from ingest_files f
   where f.delete_after < now()
     and not exists (
       select 1 from ingest_jobs j
        where j.guild_id = f.guild_id
          and j.workbook_ref = 'ingest_files:' || f.id::text
          and j.status in ('queued', 'running'));
  get diagnostics v_n = row_count;
  delete from ingest_uploads where expires_at < now();
  return v_n;
end;
$$;

revoke all on function
  guildops_v07.ingest_upload_owned(uuid, uuid),
  guildops_v07.ingest_upload_begin(text, uuid, integer, text),
  guildops_v07.ingest_upload_chunk(uuid, uuid, integer, text),
  guildops_v07.ingest_upload_tail(uuid, uuid),
  guildops_v07.ingest_upload_finish(uuid, uuid, text),
  guildops_v07.ingest_upload_abort(uuid, uuid)
from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    grant execute on function
      guildops_v07.ingest_upload_begin(text, uuid, integer, text),
      guildops_v07.ingest_upload_chunk(uuid, uuid, integer, text),
      guildops_v07.ingest_upload_tail(uuid, uuid),
      guildops_v07.ingest_upload_finish(uuid, uuid, text),
      guildops_v07.ingest_upload_abort(uuid, uuid)
    to guildops_app;
  end if;
end
$$;
