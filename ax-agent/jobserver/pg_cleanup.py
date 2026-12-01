"""Test helper: remove what a confirmed test job wrote on a throwaway local Postgres (046 power, 048 binding, 056 labels,
057 usage rows, sheet candidates, and characters the test approved from them). Synthetic rows only; never pointed at a remote DSN
(the tests build their runner with `local_only=True`)."""

from __future__ import annotations

JOB_ROWS = """
delete from guildops_v07.combat_power_snapshots where job_id = :'j'::uuid;
delete from guildops_v07.combat_power_sheet_gaps where job_id = :'j'::uuid;
delete from guildops_v07.combat_power_snapshots s using guildops_v07.roster_candidates rc
  where rc.job_id = :'j'::uuid and s.character_id = rc.character_id;
delete from guildops_v07.combat_power_sheet_gaps g using guildops_v07.roster_candidates rc
  where rc.job_id = :'j'::uuid and g.character_id = rc.character_id;
create temp table if not exists _made (id uuid);
truncate _made;
insert into _made select character_id from guildops_v07.roster_candidates where job_id = :'j'::uuid and character_id is not null;
delete from guildops_v07.roster_candidates where job_id = :'j'::uuid;
delete from guildops_v07.characters where id in (select id from _made);
delete from guildops_v07.service_bindings b using guildops_v07.ingest_jobs j
  where j.id = :'j'::uuid and b.guild_id = j.guild_id and b.binding_hash = j.confirmed_hash;
delete from guildops_v07.calc_results r using guildops_v07.calc_definitions d, guildops_v07.ingest_jobs j
  where j.id = :'j'::uuid and d.guild_id = j.guild_id and d.definition_hash = j.summary ->> 'definition_hash' and r.definition_id = d.id;
delete from guildops_v07.calc_inputs i using guildops_v07.calc_definitions d, guildops_v07.ingest_jobs j
  where j.id = :'j'::uuid and d.guild_id = j.guild_id and d.definition_hash = j.summary ->> 'definition_hash' and i.definition_id = d.id;
delete from guildops_v07.audit_events where action in ('sheet_power', 'sheet_binding') and target = :'j';
select set_config('guildops_cleanup.job', :'j', false);
do $$
begin
  -- 056 labels and 057 usage rows, when the local database has them
  if to_regclass('guildops_v07.binding_labels') is not null then
    delete from guildops_v07.binding_labels l using guildops_v07.calc_definitions d, guildops_v07.ingest_jobs j
      where j.id = current_setting('guildops_cleanup.job')::uuid and d.guild_id = j.guild_id
        and d.definition_hash = j.summary ->> 'definition_hash' and l.definition_id = d.id;
  end if;
  if exists (select 1 from information_schema.columns
             where table_schema = 'guildops_v07' and table_name = 'model_usage_logs' and column_name = 'job_id') then
    execute 'delete from guildops_v07.model_usage_logs where job_id = $1' using current_setting('guildops_cleanup.job')::uuid;
  end if;
end
$$;
"""


def remove_job_rows(run, job_id: str) -> None:
    run.execute(JOB_ROWS, j=job_id)
