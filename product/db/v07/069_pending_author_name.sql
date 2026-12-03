-- 069: pending_runs author_name for the approval card (min 2026-12-03 "sql 업데이트", D16).
--
-- The approval card named the author by role only ("총무가 만듦"). The approver needs the
-- creator's character name. face_read is the 061 definition copied whole; only pending_runs
-- jsonb objects gain author_name: the first character name (order by name) in that guild whose
-- owner_user_id is settlement_runs.created_by, else null. pending_runs stays operator/approver
-- only (members still get staff = null, D96). No other field, grant, RLS or signature change.
-- Apply after 068. Not applied remotely: the supervisor applies it. Project ax-guildops, schema
-- guildops_v07 only. Idempotent.

create or replace function guildops_v07.face_read(
  p_token_hash bytea,
  p_guild text,
  p_area text,
  p_tab text,
  p_period text,
  p_today date default (now() at time zone 'Asia/Seoul')::date
)
returns jsonb
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_user uuid;
  v_guild uuid;
  v_role text;
  v_slug text;
  v_name text;
  v_game text;
  v_demo boolean;
  v_area text;
  v_tab text;
  v_period text;
  v_start date;
  v_end date;
  v_me_id uuid;
  v_me_name text;
  v_version bigint;
  v_data jsonb;
  v_guild_json jsonb;
  v_me_json jsonb;
  v_can_draft boolean;
  v_attend_of int;
  v_from timestamptz;
  v_to timestamptz;
  v_staff jsonb;
begin
  if current_user <> 'guildops_app' then
    raise exception 'app_role_required';
  end if;
  v_area := case
    when p_area in ('home', 'guild', 'bank', 'memo') then p_area
    else 'home'
  end;
  v_period := case
    when p_period in ('1d', '7d', '30d') then p_period
    else '7d'
  end;
  v_end := coalesce(p_today, (now() at time zone 'Asia/Seoul')::date);
  v_start := case v_period
    when '1d' then v_end
    when '30d' then v_end - 29
    else v_end - 6
  end;
  v_tab := case v_area
    when 'guild' then
      case when p_tab in ('roster', 'raids', 'contribution', 'source') then p_tab else 'roster' end
    when 'bank' then
      case when p_tab in ('split', 'sales', 'ledger', 'support', 'checks', 'warehouse') then p_tab else 'split' end
    else null
  end;
  v_from := (v_start::timestamp at time zone 'Asia/Seoul');
  v_to := ((v_end + 1)::timestamp at time zone 'Asia/Seoul');

  v_user := null;
  if p_token_hash is not null then
    select s.user_id into v_user
    from find_session(p_token_hash) s
    limit 1;
  end if;
  perform set_config('app.user_id', coalesce(v_user::text, ''), true);

  v_guild := guild_uuid(p_guild);
  v_slug := null;
  v_name := null;
  v_game := null;
  v_demo := false;
  if v_guild is not null then
    select g.slug, g.name, gm.slug, g.is_demo
      into v_slug, v_name, v_game, v_demo
    from guilds g
    join games gm on gm.id = g.game_id
    where g.id = v_guild;
  end if;

  v_role := null;
  if v_user is null then
    if v_slug is not null and coalesce(v_demo, false) then
      v_role := 'member';
    else
      return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 401,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
    end if;
  else
    if v_guild is null or v_slug is null then
      return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 404,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
    end if;
    select m.role into v_role
    from memberships m
    where m.user_id = v_user
      and m.guild_id = v_guild;
    if v_role is null then
      if coalesce(v_demo, false) then
        v_role := 'member';
      else
        return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 404,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
      end if;
    end if;
  end if;

  v_can_draft := v_role in ('operator', 'approver');

  if v_role in ('operator', 'approver') then
    v_staff := jsonb_build_object(
      'split_method_default', coalesce((
        select gp.split_method
        from guild_policies gp
        where gp.guild_id = v_guild
      ), 'equal_split'),
      'pending_runs', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'run_id', sr.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', coalesce(e.boss, ''),
            'content_kind', e.content_kind,
            'roster_status', e.roster_status,
            'method', sr.method,
            'state', case
              when sr.status = 'approved' then 'calculated'
              else 'pending'
            end,
            'total_minor', sr.budget_minor,
            'remainder_minor', sr.remainder_minor,
            'created_by_me', (sr.created_by is not distinct from v_user),
            'author_name', (
              select c.name
              from characters c
              where c.guild_id = v_guild
                and sr.created_by is not null
                and c.owner_user_id = sr.created_by
              order by c.name
              limit 1
            )
          ) as rec
          from settlement_runs sr
          join events e on e.id = sr.event_id
          where sr.guild_id = v_guild
            and sr.status in ('draft', 'approved')
          order by e.happened_at desc, sr.id
          limit 50
        ) x
      ), '[]'::jsonb)
    );
  else
    v_staff := null;
  end if;

  v_guild_json := jsonb_build_object(
    'slug', coalesce(v_slug, ''),
    'name', coalesce(v_name, ''),
    'game', v_game,
    'is_demo', coalesce(v_demo, false)
  );

  select c.id, c.name
    into v_me_id, v_me_name
  from characters c
  where c.guild_id = v_guild
    and v_user is not null
    and c.owner_user_id = v_user
  order by c.id
  limit 1;

  if v_me_id is null then
    v_me_json := null;
  else
    v_me_json := jsonb_build_object(
      'character_id', v_me_id::text,
      'name', coalesce(v_me_name, '')
    );
  end if;

  select coalesce(v.version, 0) into v_version
  from rm_guild_version v
  where v.guild_id = v_guild;
  v_version := coalesce(v_version, 0);

  if v_area = 'home' then
    v_data := jsonb_build_object(
      'kind', 'home',
      'chips', jsonb_build_object(
        'share_minor', coalesce((
          select sum(d.share_posted_minor)::bigint
          from rm_character_day d
          where d.guild_id = v_guild
            and d.character_id = v_me_id
            and d.day between v_start and v_end
        ), 0),
        'bank_minor', coalesce((
          select b.balance_minor
          from rm_character_bank b
          where b.guild_id = v_guild
            and b.character_id = v_me_id
        ), 0),
        'attend_count', coalesce((
          select sum(d.attend_n)::int
          from rm_character_day d
          where d.guild_id = v_guild
            and d.character_id = v_me_id
            and d.day between v_start and v_end
        ), 0),
        'open_bids', coalesce((
          select count(*)::int
          from bids bd
          join auctions a on a.id = bd.auction_id
          where bd.character_id = v_me_id
            and bd.withdrawn = false
            and a.status in ('open', 'sealed')
            and a.closed_at is null
        ), 0)
      ),
      'combat', coalesce((
        select jsonb_build_object(
          'value', p.value,
          'measured_at', p.measured_at
        )
        from rm_character_power p
        where p.guild_id = v_guild
          and p.character_id = v_me_id
      ), jsonb_build_object('value', null, 'measured_at', null)),
      'raids', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'event_id', e.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', e.boss,
            'attended', exists (
              select 1 from participations p
              where p.event_id = e.id
                and p.character_id = v_me_id
                and p.status = 'present'
            ),
            'state', case
              when exists (
                select 1
                from ledger_entries le
                join settlement_runs sr on sr.id = le.run_id
                where sr.event_id = e.id
                  and le.character_id = v_me_id
                  and le.kind = 'credit'
              ) then 'posted'
              when exists (
                select 1 from settlement_runs sr
                where sr.event_id = e.id
                  and sr.status in ('draft', 'approved')
              ) then 'calculated'
              else 'pending'
            end,
            'share_minor', (
              select le.amount_minor
              from ledger_entries le
              join settlement_runs sr on sr.id = le.run_id
              where sr.event_id = e.id
                and le.character_id = v_me_id
                and le.kind = 'credit'
              limit 1
            )
          ) as rec
          from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
          order by e.happened_at desc, e.id
          limit 50
        ) x
      ), '[]'::jsonb),
      'items', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'auction_id', a.id::text,
            'item', a.item_name,
            'grade', lr.grade,
            'status', case
              when a.status in ('open', 'sealed') or a.closed_at is null then 'open'
              when exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.character_id = v_me_id
                  and r.rank = 1
                  and not r.cancelled
              ) then 'won'
              when exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.decided_by = 'draw'
              ) then 'drawn_lost'
              else 'lost'
            end,
            'price_minor', (
              select r.price_minor
              from auction_results r
              where r.auction_id = a.id
                and r.character_id = v_me_id
                and r.rank = 1
                and not r.cancelled
              limit 1
            )
          ) as rec
          from auctions a
          left join loot_records lr on lr.id = a.loot_record_id
          where a.guild_id = v_guild
            and v_me_id is not null
            and (
              exists (
                select 1 from bids b
                where b.auction_id = a.id
                  and b.character_id = v_me_id
                  and b.withdrawn = false
              )
              or exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.character_id = v_me_id
              )
            )
          order by a.closes_at desc nulls last, a.id
          limit 20
        ) x
      ), '[]'::jsonb),
      'bank_lines', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
            'label', le.kind,
            'amount_minor', le.amount_minor
          ) as rec
          from ledger_entries le
          where le.guild_id = v_guild
            and le.character_id = v_me_id
            and le.created_at >= v_from and le.created_at < v_to
          order by le.created_at desc, le.id desc
          limit 50
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'roster' then
    select count(*)::int into v_attend_of
    from events e
    where e.guild_id = v_guild
      and e.happened_at >= v_from and e.happened_at < v_to;
    v_attend_of := coalesce(v_attend_of, 0);
    v_data := jsonb_build_object(
      'kind', 'guild_roster',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'character_id', c.id::text,
            'name', c.name,
            'class', gc.name,
            'role', gc.role,
            'power', p.value,
            'attend_n', coalesce((
              select sum(d.attend_n)::int
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0),
            'attend_of', v_attend_of
          ) as rec
          from characters c
          left join game_classes gc on gc.id = c.class_id
          left join rm_character_power p
            on p.guild_id = c.guild_id and p.character_id = c.id
          where c.guild_id = v_guild
          order by c.name, c.id
          limit 300
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'raids' then
    v_data := jsonb_build_object(
      'kind', 'guild_raids',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'event_id', e.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', e.boss,
            'content_kind', e.content_kind,
            'roster_status', e.roster_status,
            'attendees', (
              select count(*)::int
              from participations p
              where p.event_id = e.id
                and p.status = 'present'
            ),
            'attended_me', case
              when v_me_id is null then null
              else exists (
                select 1 from participations p
                where p.event_id = e.id
                  and p.character_id = v_me_id
                  and p.status = 'present'
              )
            end,
            -- roster names: operator/approver only (명단 기록). Members get null.
            'roster', case
              when v_role in ('operator', 'approver') then coalesce((
                select jsonb_agg(jsonb_build_object('character_id', c.id::text, 'name', c.name) order by c.name)
                from participations p
                join characters c on c.id = p.character_id and c.guild_id = p.guild_id
                where p.event_id = e.id
                  and p.status = 'present'
              ), '[]'::jsonb)
              else null
            end
          ) as rec
          from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
          order by e.happened_at desc, e.id
          limit 100
        ) x
      ), '[]'::jsonb),
      -- 신규 인원 후보: operator/approver only. Members get null.
      'candidates', case
        when v_role in ('operator', 'approver') then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'candidate_id', rc.id,
              'name', rc.name,
              'source', rc.source,
              'event_id', rc.event_id::text,
              'proposed_at', ((rc.proposed_at at time zone 'Asia/Seoul')::date)::text
            ) as rec
            from roster_candidates rc
            where rc.guild_id = v_guild
              and rc.status = 'pending'
            order by rc.proposed_at, rc.id
            limit 100
          ) x
        ), '[]'::jsonb)
        else null
      end,
      -- 참여 내역 summary: this period and all time. Counts only.
      'summary', jsonb_build_object(
        'events', (
          select count(*)::int from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
        ),
        'attended_me', case when v_me_id is null then null else (
          select count(*)::int
          from events e
          join participations p on p.event_id = e.id
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
            and p.character_id = v_me_id
            and p.status = 'present'
        ) end,
        'events_all', (
          select count(*)::int from events e where e.guild_id = v_guild
        ),
        'attended_me_all', case when v_me_id is null then null else (
          select count(*)::int
          from events e
          join participations p on p.event_id = e.id
          where e.guild_id = v_guild
            and p.character_id = v_me_id
            and p.status = 'present'
        ) end
      )
    );
  elsif v_area = 'guild' and v_tab = 'contribution' then
    v_data := jsonb_build_object(
      'kind', 'guild_contribution',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'character_id', c.id::text,
            'name', c.name,
            'attend_n', coalesce((
              select sum(d.attend_n)::int
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0),
            'share_minor', coalesce((
              select sum(d.share_posted_minor)::bigint
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0)
          ) as rec
          from characters c
          where c.guild_id = v_guild
            -- 061 (D96): a member gets only their own character(s); staff get the whole guild.
            and (v_can_draft or (v_user is not null and c.owner_user_id = v_user))
          order by c.name, c.id
          limit 300
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'source' then
    v_data := jsonb_build_object(
      'kind', 'guild_source',
      'tabs', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'tab_id', st.id,
            'name', st.tab_name,
            'area', st.area,
            'calc_role', st.calc_role
          ) as rec
          from sheet_tabs st
          join sheet_intakes si on si.id = st.intake_id
          where st.guild_id = v_guild
            and si.status = 'committed'
          order by st.tab_index, st.id
          limit 200
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'bank' then
    v_data := jsonb_build_object(
      'kind', 'bank',
      'tab', v_tab,
      'totals', jsonb_build_object(
        'guild_bank_minor', coalesce((
          select sum(b.balance_minor)::bigint
          from rm_character_bank b
          where b.guild_id = v_guild
        ), 0),
        'remainder_minor', coalesce((
          select sum(d.remainder_minor)::bigint
          from rm_guild_day d
          where d.guild_id = v_guild
        ), 0),
        'posted_in_range_minor', coalesce((
          select sum(d.posted_minor)::bigint
          from rm_guild_day d
          where d.guild_id = v_guild
            and d.day between v_start and v_end
        ), 0),
        'pending_runs', coalesce((
          select count(*)::int
          from settlement_runs sr
          join events e on e.id = sr.event_id
          where sr.guild_id = v_guild
            and sr.status in ('draft', 'approved')
            and e.happened_at >= v_from and e.happened_at < v_to
        ), 0)
      ),
      'rows', case v_tab
        when 'split' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', sr.id::text,
              'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(e.boss, sr.method),
              'content_kind', e.content_kind,
              'state', case when sr.status = 'posted' then 'posted' else 'calculated' end,
              'amount_minor', case
                when sr.status = 'posted' or v_can_draft then sr.budget_minor
                else null
              end,
              'method', sr.method,
              'note', null
            ) as rec
            from settlement_runs sr
            join events e on e.id = sr.event_id
            where sr.guild_id = v_guild
              and e.happened_at >= v_from and e.happened_at < v_to
            order by e.happened_at desc, sr.id
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'sales' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', a.id::text,
              'date', (coalesce(
                (a.closed_at at time zone 'Asia/Seoul')::date,
                (a.closes_at at time zone 'Asia/Seoul')::date,
                v_end
              ))::text,
              'label', a.item_name,
              'state', case
                when a.closed_at is not null or a.status = 'closed' then 'posted'
                else 'pending'
              end,
              'amount_minor', case
                when a.closed_at is not null or a.status = 'closed' or v_can_draft then (
                  select r.price_minor
                  from auction_results r
                  where r.auction_id = a.id
                    and r.rank = 1
                  order by r.id
                  limit 1
                )
                else null
              end,
              'method', a.rule,
              'note', null
            ) as rec
            from auctions a
            where a.guild_id = v_guild
              and (
                coalesce(
                  (a.closed_at at time zone 'Asia/Seoul')::date,
                  (a.closes_at at time zone 'Asia/Seoul')::date,
                  v_end
                ) between v_start and v_end
                or a.closed_at is null
              )
            order by a.closes_at desc nulls last, a.id
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'ledger' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(c.name, le.kind),
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            left join characters c on c.id = le.character_id and c.guild_id = le.guild_id
            where le.guild_id = v_guild
              and le.kind = 'credit'
              -- 061 (D96): a member gets the lines of their own character(s) and guild lines with no character (label
              -- = kind), never another member's line or name.
              and (v_can_draft or le.character_id is null or (v_user is not null and c.owner_user_id = v_user))
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'support' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(c.name, le.kind),
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            left join characters c on c.id = le.character_id and c.guild_id = le.guild_id
            where le.guild_id = v_guild
              and le.kind = 'adjustment'
              -- 061 (D96): a member gets the lines of their own character(s) and guild lines with no character (label
              -- = kind), never another member's line or name.
              and (v_can_draft or le.character_id is null or (v_user is not null and c.owner_user_id = v_user))
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'warehouse' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', le.kind,
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            where le.guild_id = v_guild
              and le.kind = 'remainder'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        else coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', st.id::text,
              'date', (coalesce((si.committed_at at time zone 'Asia/Seoul')::date, v_end))::text,
              'label', st.tab_name,
              'state', 'pending',
              'amount_minor', null,
              'method', st.calc_role,
              'note', null
            ) as rec
            from sheet_tabs st
            join sheet_intakes si on si.id = st.intake_id
            where st.guild_id = v_guild
              and st.calc_role = 'result'
              and si.status = 'committed'
            order by st.tab_index, st.id
            limit 100
          ) x
        ), '[]'::jsonb)
      end
    );
  else
    v_data := jsonb_build_object(
      'kind', 'memo',
      'notes', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'title', st.tab_name,
            'visibility', 'public',
            'date', (coalesce(si.committed_at at time zone 'Asia/Seoul', now() at time zone 'Asia/Seoul'))::date::text,
            'source', '시트 · ' || st.tab_name
          ) as rec
          from sheet_tabs st
          join sheet_intakes si on si.id = st.intake_id
          where st.guild_id = v_guild
            and st.area = 'memo'
            and si.status = 'committed'
          order by st.tab_index, st.id
          limit 100
        ) x
      ), '[]'::jsonb),
      'reviews', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'title', vi.code,
            'severity', case
              when vi.code ilike '%block%' then 'blocked'
              when vi.status = 'open' then 'check'
              else 'info'
            end
          ) as rec
          from validation_issues vi
          where vi.guild_id = v_guild
          order by vi.id
          limit 100
        ) x
      ), '[]'::jsonb)
    );
  end if;

  return jsonb_build_object(
    'v', 2,
    'ok', true,
    'status', 200,
    'role', v_role,
    'guild', v_guild_json,
    'me', v_me_json,
    'version', v_version,
    'area', v_area,
    'tab', v_tab,
    'period', v_period,
    'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
    'data', v_data,
    'staff', v_staff
  );
end;
$$;

revoke all on function guildops_v07.face_read(bytea, text, text, text, text, date) from public;
grant execute on function guildops_v07.face_read(bytea, text, text, text, text, date) to guildops_app;
