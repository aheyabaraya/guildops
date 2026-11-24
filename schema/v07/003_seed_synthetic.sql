-- Synthetic demo rows for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Names are synthetic-*. Not guild records. Idempotent.

insert into guildops_v07.games (id, slug, name) values
  ('aaaaaaaa-0001-4000-8000-000000000001', 'zeus', 'synthetic-zeus'),
  ('aaaaaaaa-0001-4000-8000-000000000002', 'lordsnine', 'synthetic-lordsnine'),
  ('aaaaaaaa-0001-4000-8000-000000000003', 'hit2', 'synthetic-hit2')
on conflict (id) do nothing;

insert into guildops_v07.guilds (id, game_id, name) values
  ('bbbbbbbb-0001-4000-8000-000000000001', 'aaaaaaaa-0001-4000-8000-000000000001', 'synthetic-zeus-guild'),
  ('bbbbbbbb-0001-4000-8000-000000000002', 'aaaaaaaa-0001-4000-8000-000000000002', 'synthetic-lordsnine-guild'),
  ('bbbbbbbb-0001-4000-8000-000000000003', 'aaaaaaaa-0001-4000-8000-000000000003', 'synthetic-hit2-guild')
on conflict (id) do nothing;

insert into guildops_v07.users (id, display_name, is_admin) values
  ('cccccccc-0001-4000-8000-000000000001', 'synthetic-zeus-operator', false),
  ('cccccccc-0001-4000-8000-000000000002', 'synthetic-zeus-approver', false),
  ('cccccccc-0001-4000-8000-000000000003', 'synthetic-zeus-member', false),
  ('cccccccc-0001-4000-8000-000000000004', 'synthetic-lordsnine-operator', false),
  ('cccccccc-0001-4000-8000-000000000005', 'synthetic-lordsnine-approver', false),
  ('cccccccc-0001-4000-8000-000000000006', 'synthetic-lordsnine-member', false),
  ('cccccccc-0001-4000-8000-000000000007', 'synthetic-hit2-operator', false),
  ('cccccccc-0001-4000-8000-000000000008', 'synthetic-hit2-approver', false),
  ('cccccccc-0001-4000-8000-000000000009', 'synthetic-hit2-member', false)
on conflict (id) do nothing;

insert into guildops_v07.memberships (user_id, guild_id, role) values
  ('cccccccc-0001-4000-8000-000000000001', 'bbbbbbbb-0001-4000-8000-000000000001', 'operator'),
  ('cccccccc-0001-4000-8000-000000000002', 'bbbbbbbb-0001-4000-8000-000000000001', 'approver'),
  ('cccccccc-0001-4000-8000-000000000003', 'bbbbbbbb-0001-4000-8000-000000000001', 'member'),
  ('cccccccc-0001-4000-8000-000000000004', 'bbbbbbbb-0001-4000-8000-000000000002', 'operator'),
  ('cccccccc-0001-4000-8000-000000000005', 'bbbbbbbb-0001-4000-8000-000000000002', 'approver'),
  ('cccccccc-0001-4000-8000-000000000006', 'bbbbbbbb-0001-4000-8000-000000000002', 'member'),
  ('cccccccc-0001-4000-8000-000000000007', 'bbbbbbbb-0001-4000-8000-000000000003', 'operator'),
  ('cccccccc-0001-4000-8000-000000000008', 'bbbbbbbb-0001-4000-8000-000000000003', 'approver'),
  ('cccccccc-0001-4000-8000-000000000009', 'bbbbbbbb-0001-4000-8000-000000000003', 'member')
on conflict (user_id, guild_id) do nothing;

insert into guildops_v07.characters (id, game_id, guild_id, name, owner_user_id) values
  ('dddddddd-0001-4000-8000-000000000001', 'aaaaaaaa-0001-4000-8000-000000000001', 'bbbbbbbb-0001-4000-8000-000000000001', 'synthetic-zeus-alpha', 'cccccccc-0001-4000-8000-000000000003'),
  ('dddddddd-0001-4000-8000-000000000002', 'aaaaaaaa-0001-4000-8000-000000000001', 'bbbbbbbb-0001-4000-8000-000000000001', 'synthetic-zeus-bravo', 'cccccccc-0001-4000-8000-000000000001'),
  ('dddddddd-0001-4000-8000-000000000003', 'aaaaaaaa-0001-4000-8000-000000000001', 'bbbbbbbb-0001-4000-8000-000000000001', 'synthetic-zeus-charlie', 'cccccccc-0001-4000-8000-000000000002'),
  ('dddddddd-0001-4000-8000-000000000004', 'aaaaaaaa-0001-4000-8000-000000000002', 'bbbbbbbb-0001-4000-8000-000000000002', 'synthetic-lordsnine-alpha', 'cccccccc-0001-4000-8000-000000000006'),
  ('dddddddd-0001-4000-8000-000000000005', 'aaaaaaaa-0001-4000-8000-000000000002', 'bbbbbbbb-0001-4000-8000-000000000002', 'synthetic-lordsnine-bravo', 'cccccccc-0001-4000-8000-000000000004'),
  ('dddddddd-0001-4000-8000-000000000006', 'aaaaaaaa-0001-4000-8000-000000000002', 'bbbbbbbb-0001-4000-8000-000000000002', 'synthetic-lordsnine-charlie', 'cccccccc-0001-4000-8000-000000000005'),
  ('dddddddd-0001-4000-8000-000000000007', 'aaaaaaaa-0001-4000-8000-000000000003', 'bbbbbbbb-0001-4000-8000-000000000003', 'synthetic-hit2-alpha', 'cccccccc-0001-4000-8000-000000000009'),
  ('dddddddd-0001-4000-8000-000000000008', 'aaaaaaaa-0001-4000-8000-000000000003', 'bbbbbbbb-0001-4000-8000-000000000003', 'synthetic-hit2-bravo', 'cccccccc-0001-4000-8000-000000000007'),
  ('dddddddd-0001-4000-8000-000000000009', 'aaaaaaaa-0001-4000-8000-000000000003', 'bbbbbbbb-0001-4000-8000-000000000003', 'synthetic-hit2-charlie', 'cccccccc-0001-4000-8000-000000000008')
on conflict (id) do nothing;

insert into guildops_v07.events (id, guild_id, boss, happened_at) values
  ('eeeeeeee-0001-4000-8000-000000000001', 'bbbbbbbb-0001-4000-8000-000000000001', 'synthetic-zeus-boss', '2026-11-23T21:00:00+00'),
  ('eeeeeeee-0001-4000-8000-000000000002', 'bbbbbbbb-0001-4000-8000-000000000002', 'synthetic-lordsnine-boss', '2026-11-23T04:00:00+00'),
  ('eeeeeeee-0001-4000-8000-000000000003', 'bbbbbbbb-0001-4000-8000-000000000003', 'synthetic-hit2-boss', '2026-11-23T20:00:00+00')
on conflict (id) do nothing;

insert into guildops_v07.participations (guild_id, event_id, character_id, status) values
  ('bbbbbbbb-0001-4000-8000-000000000001', 'eeeeeeee-0001-4000-8000-000000000001', 'dddddddd-0001-4000-8000-000000000001', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000001', 'eeeeeeee-0001-4000-8000-000000000001', 'dddddddd-0001-4000-8000-000000000002', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000001', 'eeeeeeee-0001-4000-8000-000000000001', 'dddddddd-0001-4000-8000-000000000003', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000002', 'eeeeeeee-0001-4000-8000-000000000002', 'dddddddd-0001-4000-8000-000000000004', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000002', 'eeeeeeee-0001-4000-8000-000000000002', 'dddddddd-0001-4000-8000-000000000005', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000002', 'eeeeeeee-0001-4000-8000-000000000002', 'dddddddd-0001-4000-8000-000000000006', 'unmarked'),
  ('bbbbbbbb-0001-4000-8000-000000000003', 'eeeeeeee-0001-4000-8000-000000000003', 'dddddddd-0001-4000-8000-000000000007', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000003', 'eeeeeeee-0001-4000-8000-000000000003', 'dddddddd-0001-4000-8000-000000000008', 'present'),
  ('bbbbbbbb-0001-4000-8000-000000000003', 'eeeeeeee-0001-4000-8000-000000000003', 'dddddddd-0001-4000-8000-000000000009', 'present')
on conflict (event_id, character_id) do nothing;
