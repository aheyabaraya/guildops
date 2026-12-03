<!-- 생성 문서. `python3 check/docgen.py --write`로 만든다. 손으로 고치지 않는다. CI가 코드와 같은지 검사한다. -->

# DB 아키텍처 (생성)

대상: Supabase 프로젝트 `ax-guildops`의 스키마 `guildops_v07`. `product/db/v07/*.sql`을 번호 순서로 읽은 **최종 상태**다(뒤 파일의 `alter`·`create or replace`가 앞을 덮는다). 저장소 SQL 기준이며 원격 적용 여부는 `STATUS.md`. 로컬 SQLite(`schema/draft`, `var/calc.sqlite`)와 public 표는 여기 없다. 설명은 `wiki/sources/docs/ARCHITECTURE.md`, `wiki/sources/docs/DB_TENANCY_v0.7.md`.

표 63개 · 함수 145개(앱 역할 실행 78개) · 트리거 9개

## 한눈에

상자는 영역(표 묶음), 화살표는 아래 영역의 표가 위 영역의 표를 참조한다는 뜻이고 숫자는 외래키 수다.

```mermaid
flowchart LR
  d0["<b>테넌트·세션</b> · 표 7<br/><small>auth_attempts, games, guilds, invites 외 3</small>"]
  d1["<b>캐릭터·명단</b> · 표 4<br/><small>character_links, characters, combat_power_snapshots, roster_candidates</small>"]
  d2["<b>행사·참여·아이템</b> · 표 3<br/><small>events, loot_records, participations</small>"]
  d3["<b>분배·원장·은행</b> · 표 8<br/><small>guild_policies, item_deliveries, ledger_entries, opening_balance_batches 외 4</small>"]
  d4["<b>경매</b> · 표 5<br/><small>auction_results, auctions, bids, draws 외 1</small>"]
  d5["<b>게임 프로필</b> · 표 3<br/><small>game_classes, game_grades, game_item_categories</small>"]
  d6["<b>시트 넣기·계산</b> · 표 8<br/><small>calc_definitions, calc_formulas, calc_input_log, calc_inputs 외 4</small>"]
  d7["<b>읽기 모델</b> · 표 5<br/><small>rm_character_bank, rm_character_day, rm_character_power, rm_guild_day 외 1</small>"]
  d8["<b>감사·사용량·검토</b> · 표 3<br/><small>audit_events, model_usage_logs, validation_issues</small>"]
  d9["<b>기타</b> · 표 17<br/><small>auction_exclusions, binding_labels, calc_rules, combat_power_sheet_gaps 외 13</small>"]
  d0 -->|10| d1
  d0 -->|4| d2
  d0 -->|20| d3
  d0 -->|4| d4
  d0 -->|3| d5
  d0 -->|2| d6
  d0 -->|2| d7
  d0 -->|5| d8
  d0 -->|17| d9
  d1 -->|2| d2
  d1 -->|6| d3
  d1 -->|2| d4
  d1 -->|3| d7
  d1 -->|2| d9
  d2 -->|1| d1
  d2 -->|1| d3
  d2 -->|1| d4
  d4 -->|1| d3
  d4 -->|2| d9
  d5 -->|1| d1
  d6 -->|2| d9
```

## 관계

```mermaid
erDiagram
  auctions ||--o{ auction_exclusions : "guild_id_auction_id"
  characters ||--o{ auction_exclusions : "guild_id_character_id"
  auctions ||--o{ auction_results : "guild_id_auction_id"
  guilds ||--o{ auctions : "guild_id"
  events ||--o{ auctions : "guild_id_event_id"
  users ||--o{ audit_events : "actor_id"
  guilds ||--o{ audit_events : "guild_id"
  guilds ||--o{ bids : "guild_id"
  auctions ||--o{ bids : "guild_id_auction_id"
  characters ||--o{ bids : "guild_id_character_id"
  calc_definitions ||--o{ binding_labels : "guild_id_definition_id"
  guilds ||--o{ calc_definitions : "guild_id"
  calc_definitions ||--o{ calc_formulas : "guild_id_definition_id"
  calc_definitions ||--o{ calc_input_log : "guild_id_definition_id"
  calc_definitions ||--o{ calc_inputs : "guild_id_definition_id"
  calc_definitions ||--o{ calc_results : "guild_id_definition_id"
  calc_definitions ||--o{ calc_rules : "guild_id_definition_id"
  users ||--o{ character_links : "confirmed_by"
  guilds ||--o{ character_links : "guild_id"
  characters ||--o{ character_links : "guild_id_alt_id"
  characters ||--o{ character_links : "guild_id_main_id"
  game_classes ||--o{ characters : "class_id"
  guilds ||--o{ characters : "game_id_guild_id"
  guilds ||--o{ characters : "guild_id"
  users ||--o{ characters : "owner_user_id"
  guilds ||--o{ combat_power_sheet_gaps : "guild_id"
  characters ||--o{ combat_power_sheet_gaps : "guild_id_character_id"
  ingest_jobs ||--o{ combat_power_sheet_gaps : "guild_id_job_id"
  users ||--o{ combat_power_snapshots : "confirmed_by"
  guilds ||--o{ combat_power_snapshots : "guild_id"
  characters ||--o{ combat_power_snapshots : "guild_id_character_id"
  users ||--o{ distribution_policy_versions : "approved_by"
  users ||--o{ distribution_policy_versions : "created_by"
  guilds ||--o{ distribution_policy_versions : "guild_id"
  guilds ||--o{ draws : "guild_id"
  auctions ||--o{ draws : "guild_id_auction_id"
  characters ||--o{ draws : "guild_id_winner_character_id"
  guilds ||--o{ events : "guild_id"
  users ||--o{ events : "roster_confirmed_by"
  games ||--o{ game_classes : "game_id"
  games ||--o{ game_grades : "game_id"
  games ||--o{ game_item_categories : "game_id"
  guilds ||--o{ guild_policies : "guild_id"
  games ||--o{ guilds : "game_id"
  guilds ||--o{ ingest_files : "guild_id"
  guilds ||--o{ ingest_issues : "guild_id"
  ingest_jobs ||--o{ ingest_issues : "guild_id_job_id"
  guilds ||--o{ ingest_jobs : "guild_id"
  guilds ||--o{ ingest_sheet_links : "guild_id"
  ingest_uploads ||--o{ ingest_upload_chunks : "guild_id_upload_id"
  guilds ||--o{ ingest_uploads : "guild_id"
  users ||--o{ invites : "created_by"
  guilds ||--o{ invites : "guild_id"
  users ||--o{ invites : "used_by"
  guilds ||--o{ item_category_rules : "guild_id"
  users ||--o{ item_deliveries : "confirmed_by"
  users ||--o{ item_deliveries : "delivered_by"
  guilds ||--o{ item_deliveries : "guild_id"
  auctions ||--o{ item_deliveries : "guild_id_auction_id"
  characters ||--o{ item_deliveries : "guild_id_character_id"
  users ||--o{ item_deliveries : "undone_by"
  users ||--o{ ledger_entries : "created_by"
  guilds ||--o{ ledger_entries : "guild_id"
  characters ||--o{ ledger_entries : "guild_id_character_id"
  settlement_runs ||--o{ ledger_entries : "guild_id_run_id"
  guilds ||--o{ loot_records : "guild_id"
  characters ||--o{ loot_records : "guild_id_character_id"
  events ||--o{ loot_records : "guild_id_event_id"
  guilds ||--o{ memberships : "guild_id"
  users ||--o{ memberships : "user_id"
  guilds ||--o{ model_usage_logs : "guild_id"
  users ||--o{ model_usage_logs : "user_id"
  users ||--o{ opening_balance_batches : "approved_by"
  users ||--o{ opening_balance_batches : "created_by"
  guilds ||--o{ opening_balance_batches : "guild_id"
  guilds ||--o{ opening_balance_lines : "guild_id"
  opening_balance_batches ||--o{ opening_balance_lines : "guild_id_batch_id"
  characters ||--o{ opening_balance_lines : "guild_id_character_id"
  guilds ||--o{ participations : "guild_id"
  characters ||--o{ participations : "guild_id_character_id"
  events ||--o{ participations : "guild_id_event_id"
  characters ||--o{ rm_character_bank : "guild_id_character_id"
  characters ||--o{ rm_character_day : "guild_id_character_id"
  characters ||--o{ rm_character_power : "guild_id_character_id"
  guilds ||--o{ rm_guild_day : "guild_id"
  guilds ||--o{ rm_guild_version : "guild_id"
  users ||--o{ roster_candidates : "decided_by"
  guilds ||--o{ roster_candidates : "guild_id"
  characters ||--o{ roster_candidates : "guild_id_character_id"
  events ||--o{ roster_candidates : "guild_id_event_id"
  users ||--o{ roster_candidates : "proposed_by"
  sheet_intakes ||--o{ roster_proposals : "guild_id_intake_id"
  service_bindings ||--o{ service_binding_items : "guild_id_binding_id"
  guilds ||--o{ service_bindings : "guild_id"
  users ||--o{ sessions : "user_id"
  guilds ||--o{ settlement_lines : "guild_id"
  characters ||--o{ settlement_lines : "guild_id_character_id"
  settlement_runs ||--o{ settlement_lines : "guild_id_run_id"
  users ||--o{ settlement_runs : "approved_by"
  users ||--o{ settlement_runs : "created_by"
  guilds ||--o{ settlement_runs : "guild_id"
  events ||--o{ settlement_runs : "guild_id_event_id"
  users ||--o{ settlement_runs : "rejected_by"
  guilds ||--o{ sheet_intakes : "guild_id"
  sheet_intakes ||--o{ sheet_tabs : "guild_id_intake_id"
  guilds ||--o{ showcase_usage : "guild_id"
  guilds ||--o{ showcase_users : "guild_id"
  users ||--o{ showcase_users : "user_id"
  guilds ||--o{ temp_images : "guild_id"
  auctions ||--o{ temp_images : "guild_id_auction_id"
  users ||--o{ temp_images : "uploaded_by"
  guilds ||--o{ validation_issues : "guild_id"
  users ||--o{ withdrawal_requests : "confirmed_by"
  guilds ||--o{ withdrawal_requests : "guild_id"
  characters ||--o{ withdrawal_requests : "guild_id_character_id"
  characters ||--o{ withdrawal_requests : "guild_id_receive_character_id"
  users ||--o{ withdrawal_requests : "processed_by"
  users ||--o{ withdrawal_requests : "requested_by"
  users ||--o{ write_guards : "actor_id"
  guilds ||--o{ write_guards : "guild_id"
```

## 테넌트·세션

### `games`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `slug` | text |  |  |
| `name` | text |  |  |
| `power_name` | text |  | `007` |
| `power_unit` | text |  | `007` |

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public)

### `guilds`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `game_id` | uuid | games |  |
| `name` | text |  |  |
| `is_demo` | boolean |  | `004` |
| `slug` | text |  | `015` |
| `is_showcase` | boolean |  | `067` |

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public)

### `users`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `display_name` | text |  |  |
| `is_admin` | boolean |  |  |

정책: app_select (select → guildops_app), member_select (select → public)

### `sessions`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `user_id` | uuid | users |  |
| `token_hash` | bytea |  |  |
| `provider` | text |  |  |
| `created_at` | timestamptz |  |  |
| `expires_at` | timestamptz |  |  |
| `revoked_at` | timestamptz |  |  |
| `last_seen_at` | timestamptz |  | `019` |

정책: member_select (select → public)

### `memberships`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `user_id` | uuid | users |  |
| `guild_id` | uuid | guilds |  |
| `role` | text |  |  |

정책: app_select (select → guildops_app), member_select (select → public)

### `invites`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `created_by` | uuid | users |  |
| `code_hash` | bytea |  |  |
| `role` | text |  |  |
| `expires_at` | timestamptz |  |  |
| `used_at` | timestamptz |  |  |
| `used_by` | uuid | users |  |
| `character_id` | uuid |  | `004` |

정책: member_select (select → public)

### `auth_attempts`

RLS · 처음 `019`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `ip_hash` | bytea |  |  |
| `kind` | text |  |  |
| `ok` | boolean |  |  |
| `at` | timestamptz |  |  |

## 캐릭터·명단

### `characters`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `game_id` | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `name` | text |  |  |
| `owner_user_id` | uuid | users |  |
| `class_id` | bigint | game_classes | `010` |

복합 외래키: (game_id,guild_id) → guilds

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app)

### `character_links`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `main_id` | uuid |  |  |
| `alt_id` | uuid |  |  |
| `confirmed_by` | uuid | users |  |

복합 외래키: (guild_id,alt_id) → characters, (guild_id,main_id) → characters

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public)

### `combat_power_snapshots`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `character_id` | uuid |  |  |
| `value` | bigint |  |  |
| `measured_at` | timestamptz |  |  |
| `source` | text |  |  |
| `confirmed_by` | uuid | users |  |
| `job_id` | uuid |  | `046` |
| `sheet_tab` | text |  | `046` |
| `sheet_cell` | text |  | `046` |
| `sheet_column` | text |  | `046` |

복합 외래키: (guild_id,character_id) → characters

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app)

### `roster_candidates`

RLS · 처음 `024`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `name` | text |  |  |
| `source` | text |  |  |
| `event_id` | uuid |  |  |
| `status` | text |  |  |
| `proposed_by` | uuid | users |  |
| `proposed_at` | timestamptz |  |  |
| `decided_by` | uuid | users |  |
| `decided_at` | timestamptz |  |  |
| `character_id` | uuid |  |  |
| `job_id` | uuid |  | `048` |
| `sheet_tab` | text |  | `048` |
| `sheet_cell` | text |  | `048` |

복합 외래키: (guild_id,character_id) → characters, (guild_id,event_id) → events

정책: app_select (select → guildops_app)

## 행사·참여·아이템

### `events`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `boss` | text |  |  |
| `happened_at` | timestamptz |  |  |
| `content_kind` | text |  | `023` |
| `roster_status` | text |  | `024` |
| `roster_confirmed_by` | uuid | users | `024` |
| `roster_confirmed_at` | timestamptz |  | `024` |
| `reward_terms` | jsonb |  | `040` |

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app), operator_update (update → guildops_app)

### `participations`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `event_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `status` | text |  |  |

복합 외래키: (guild_id,character_id) → characters, (guild_id,event_id) → events

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app)

### `loot_records`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `event_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `item_name` | text |  |  |
| `grade` | text |  |  |
| `status` | text |  |  |
| `sale_minor` | bigint |  | `029` |
| `category` | text |  | `029` |
| `quantity` | integer |  | `029` |

복합 외래키: (guild_id,character_id) → characters, (guild_id,event_id) → events

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app)

## 분배·원장·은행

### `settlement_runs`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `event_id` | uuid |  |  |
| `status` | text |  |  |
| `method` | text |  |  |
| `budget_minor` | bigint |  |  |
| `remainder_minor` | bigint |  |  |
| `created_by` | uuid | users |  |
| `approved_by` | uuid | users |  |
| `params` | jsonb |  | `007` |
| `power_snapshot_ids` | bigint[] |  | `007` |
| `posted_idem_key` | text |  | `007` |
| `rejected_by` | uuid | users | `032` |

복합 외래키: (guild_id,event_id) → events

정책: app_select (select → guildops_app), approver_update (update → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app)

### `settlement_lines`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `run_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `amount_minor` | bigint |  |  |
| `kind` | text |  | `007` |

복합 외래키: (guild_id,character_id) → characters, (guild_id,run_id) → settlement_runs

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app)

### `ledger_entries`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `run_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `amount_minor` | bigint |  |  |
| `kind` | text |  |  |
| `created_at` | timestamptz |  |  |
| `withdrawal_id` | bigint |  | `025` |
| `opening_batch_id` | bigint |  | `025` |
| `created_by` | uuid | users | `025` |
| `auction_result_id` | bigint |  | `062` |

복합 외래키: (guild_id,character_id) → characters, (guild_id,run_id) → settlement_runs

정책: app_select (select → guildops_app), approver_insert (insert → guildops_app), demo_select (select → public), member_select (select → public)

### `withdrawal_requests`

RLS · 처음 `025`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `character_id` | uuid |  |  |
| `receive_character_id` | uuid |  |  |
| `amount_minor` | bigint |  |  |
| `status` | text |  |  |
| `reject_reason` | text |  |  |
| `requested_by` | uuid | users |  |
| `requested_at` | timestamptz |  |  |
| `processed_by` | uuid | users |  |
| `processed_at` | timestamptz |  |  |
| `confirmed_by` | uuid | users |  |
| `confirmed_at` | timestamptz |  |  |
| `ledger_entry_id` | bigint |  |  |

복합 외래키: (guild_id,character_id) → characters, (guild_id,receive_character_id) → characters

### `item_deliveries`

RLS · 처음 `025`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `auction_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `delivered_by` | uuid | users |  |
| `delivered_at` | timestamptz |  |  |
| `confirmed_by` | uuid | users |  |
| `confirmed_at` | timestamptz |  |  |
| `undone_by` | uuid | users |  |
| `undone_at` | timestamptz |  |  |

복합 외래키: (guild_id,auction_id) → auctions, (guild_id,character_id) → characters

### `opening_balance_batches`

RLS · 처음 `025`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `status` | text |  |  |
| `source` | text |  |  |
| `created_by` | uuid | users |  |
| `created_at` | timestamptz |  |  |
| `approved_by` | uuid | users |  |
| `approved_at` | timestamptz |  |  |

### `opening_balance_lines`

RLS · 처음 `025`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `batch_id` | bigint |  |  |
| `character_id` | uuid |  |  |
| `amount_minor` | bigint |  |  |

복합 외래키: (guild_id,batch_id) → opening_balance_batches, (guild_id,character_id) → characters

### `guild_policies`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `split_method` | text |  |  |
| `bid_unit` | integer |  |  |
| `auction_hours` | integer |  |  |
| `params` | jsonb |  | `007` |
| `bid_eligibility` | text |  | `010` |

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app), operator_update (update → guildops_app)

## 경매

### `auctions`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `event_id` | uuid |  |  |
| `item_name` | text |  |  |
| `start_minor` | bigint |  |  |
| `status` | text |  |  |
| `loot_record_id` | bigint, add column if not exists qty int |  | `010` |

복합 외래키: (guild_id,event_id) → events

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public), operator_insert (insert → guildops_app), operator_update (update → guildops_app)

### `bids`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `auction_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `min_minor` | bigint |  |  |
| `max_minor` | bigint |  |  |
| `placed_at` | timestamptz |  | `010` |

복합 외래키: (guild_id,auction_id) → auctions, (guild_id,character_id) → characters

정책: app_insert_bid (insert → guildops_app), app_select (select → guildops_app), app_update_bid (update → guildops_app), demo_select (select → public), member_select (select → public)

### `draws`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `auction_id` | uuid |  |  |
| `seed_commit` | bytea |  |  |
| `seed_reveal` | bytea |  |  |
| `winner_character_id` | uuid |  |  |
| `drawn_at` | timestamptz |  |  |

복합 외래키: (guild_id,auction_id) → auctions, (guild_id,winner_character_id) → characters

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public)

### `auction_results`

RLS · 처음 `010`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `auction_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `price_minor` | bigint |  |  |
| `rank` | int |  |  |
| `decided_by` | text |  |  |
| `cancelled` | boolean |  |  |
| `cancel_reason` | text |  |  |
| `created_at` | timestamptz |  |  |
| `paid_from_bank` | boolean |  | `062` |

복합 외래키: (guild_id,auction_id) → auctions

정책: app_select (select → guildops_app)

### `item_category_rules`

RLS · 처음 `010`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `category` | text |  |  |
| `rule` | text |  |  |
| `rule_classes` | text[] |  |  |

정책: app_select (select → guildops_app)

## 게임 프로필

### `game_grades`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `game_id` | uuid | games |  |
| `slug` | text |  |  |
| `name` | text |  |  |
| `rank` | integer |  | `007` |
| `color_hint` | text |  | `007` |

정책: app_select (select → guildops_app), member_select (select → public)

### `game_item_categories`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `game_id` | uuid | games |  |
| `slug` | text |  |  |
| `name` | text |  |  |
| `priority_rule_default` | text |  | `007` |

정책: app_select (select → guildops_app), member_select (select → public)

### `game_classes`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `game_id` | uuid | games |  |
| `slug` | text |  |  |
| `name` | text |  |  |
| `role` | text |  | `007` |

정책: app_select (select → guildops_app), member_select (select → public)

## 시트 넣기·계산

### `sheet_intakes`

RLS · 처음 `011`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `workbook_hash` | bytea |  |  |
| `file_name` | text |  |  |
| `status` | text |  |  |
| `created_by` | uuid |  |  |
| `created_at` | timestamptz |  |  |
| `committed_at` | timestamptz |  |  |

정책: app_select (select → guildops_app), operator_insert (insert → guildops_app), operator_update (update → guildops_app)

### `sheet_tabs`

RLS · 처음 `011`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `intake_id` | uuid |  |  |
| `tab_index` | int |  |  |
| `tab_name` | text |  |  |
| `area` | text |  |  |
| `proposed_area` | text |  |  |
| `cells` | jsonb |  |  |
| `tab_hash` | bytea |  |  |
| `calc_role` | text, add column if not exists bank_tab text, add column if not exists feeds text[] |  | `014` |

복합 외래키: (guild_id,intake_id) → sheet_intakes

정책: app_select (select → guildops_app), operator_insert (insert → guildops_app), operator_update (update → guildops_app)

### `roster_proposals`

RLS · 처음 `011`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `intake_id` | uuid |  |  |
| `name` | text |  |  |
| `status` | text |  |  |
| `decided_by` | uuid |  |  |

복합 외래키: (guild_id,intake_id) → sheet_intakes

정책: app_select (select → guildops_app), operator_insert (insert → guildops_app), operator_update (update → guildops_app)

### `calc_definitions`

RLS · 처음 `022`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `definition_hash` | text |  |  |
| `definition_json` | text |  |  |
| `confirmed_by` | text |  |  |
| `confirmed_at` | timestamptz |  |  |
| `created_at` | timestamptz |  |  |

정책: operator_approver_all (all → guildops_app)

### `calc_formulas`

RLS · 처음 `022`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `definition_id` | uuid |  |  |
| `tab` | text |  |  |
| `addr` | text |  |  |
| `family_id` | text |  |  |
| `formula_text` | text |  |  |
| `array_ref` | text |  |  |
| `kind` | text |  |  |

복합 외래키: (guild_id,definition_id) → calc_definitions

정책: operator_approver_all (all → guildops_app)

### `calc_inputs`

RLS · 처음 `022`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `definition_id` | uuid |  |  |
| `tab` | text |  |  |
| `row` | integer |  |  |
| `col` | integer |  |  |
| `kind` | text |  |  |
| `num` | double precision |  |  |
| `txt` | text |  |  |

복합 외래키: (guild_id,definition_id) → calc_definitions

정책: operator_approver_all (all → guildops_app)

### `calc_results`

RLS · 처음 `022`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `definition_id` | uuid |  |  |
| `tab` | text |  |  |
| `row` | integer |  |  |
| `col` | integer |  |  |
| `kind` | text |  |  |
| `num` | double precision |  |  |
| `txt` | text |  |  |
| `status` | text |  |  |

복합 외래키: (guild_id,definition_id) → calc_definitions

정책: operator_approver_all (all → guildops_app)

### `calc_input_log`

RLS · 처음 `022`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `definition_id` | uuid |  |  |
| `tab` | text |  |  |
| `row` | integer |  |  |
| `col` | integer |  |  |
| `old_kind` | text |  |  |
| `old_num` | double precision |  |  |
| `old_txt` | text |  |  |
| `new_kind` | text |  |  |
| `new_num` | double precision |  |  |
| `new_txt` | text |  |  |
| `actor` | text |  |  |
| `created_at` | timestamptz |  |  |

복합 외래키: (guild_id,definition_id) → calc_definitions

정책: operator_approver_all (all → guildops_app)

## 읽기 모델

### `rm_guild_version`

RLS · 처음 `016`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `guild_id` | uuid |  |  |
| `version` | bigint |  |  |
| `updated_at` | timestamptz |  |  |

정책: app_select (select → guildops_app)

### `rm_character_day`

RLS · 처음 `016`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `guild_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `day` | date |  |  |
| `attend_n` | int |  |  |
| `share_posted_minor` | bigint |  |  |
| `bank_delta_minor` | bigint |  |  |

복합 외래키: (guild_id,character_id) → characters

정책: app_select (select → guildops_app)

### `rm_guild_day`

RLS · 처음 `016`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `guild_id` | uuid |  |  |
| `day` | date |  |  |
| `events_n` | int |  |  |
| `posted_minor` | bigint |  |  |
| `remainder_minor` | bigint |  |  |
| `bank_delta_minor` | bigint |  |  |

정책: app_select (select → guildops_app)

### `rm_character_power`

RLS · 처음 `016`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `guild_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `value` | bigint |  |  |
| `measured_at` | timestamptz |  |  |

복합 외래키: (guild_id,character_id) → characters

정책: app_select (select → guildops_app)

### `rm_character_bank`

RLS · 처음 `016`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `guild_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `balance_minor` | bigint |  |  |

복합 외래키: (guild_id,character_id) → characters

정책: app_select (select → guildops_app)

## 감사·사용량·검토

### `audit_events`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `actor_id` | uuid | users |  |
| `action` | text |  |  |
| `target` | text |  |  |
| `detail` | text |  |  |
| `created_at` | timestamptz |  |  |

정책: app_select (select → guildops_app), member_select (select → public)

### `model_usage_logs`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `created_at` | timestamptz |  |  |
| `feature` | text |  |  |
| `backend` | text |  |  |
| `model` | text |  |  |
| `guild_id` | uuid | guilds |  |
| `user_id` | uuid | users |  |
| `input_tokens` | integer |  |  |
| `output_tokens` | integer |  |  |
| `cache_read_tokens` | integer |  |  |
| `cache_write_tokens` | integer |  |  |
| `cost_usd` | numeric(12, 6) |  |  |
| `latency_ms` | integer |  |  |
| `ok` | boolean |  |  |
| `error_kind` | text |  |  |
| `context_hash` | text |  | `039` |
| `job_id` | uuid |  | `057` |
| `node` | text |  | `057` |
| `call_index` | integer |  | `057` |

정책: admin_select (select → guildops_app), app_insert (insert → guildops_app), member_select (select → public)

### `validation_issues`

RLS · 처음 `001`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `code` | text |  |  |
| `detail` | text |  |  |
| `status` | text |  |  |

정책: app_select (select → guildops_app), demo_select (select → public), member_select (select → public)

## 기타

### `auction_exclusions`

RLS · 처음 `042`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `auction_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `reason` | text |  |  |
| `created_at` | timestamptz |  |  |

복합 외래키: (guild_id,auction_id) → auctions, (guild_id,character_id) → characters

정책: app_select (select → guildops_app)

### `binding_labels`

RLS · 처음 `056`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `definition_id` | uuid |  |  |
| `tab` | text |  |  |
| `row` | integer |  |  |
| `col` | integer |  |  |
| `txt` | text |  |  |

복합 외래키: (guild_id,definition_id) → calc_definitions

정책: no_direct_rows (all → public)

### `calc_rules`

RLS · 처음 `026`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `definition_id` | uuid |  |  |
| `tab` | text |  |  |
| `family_id` | text |  |  |
| `anchor` | text |  |  |
| `formula_text` | text |  |  |
| `cells` | text |  |  |
| `kind` | text |  |  |

복합 외래키: (guild_id,definition_id) → calc_definitions

정책: operator_approver_all (all → guildops_app)

### `combat_power_sheet_gaps`

RLS · 처음 `046`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `job_id` | uuid |  |  |
| `character_id` | uuid |  |  |
| `sheet_name` | text |  |  |
| `sheet_tab` | text |  |  |
| `sheet_cell` | text |  |  |
| `sheet_column` | text |  |  |
| `reason` | text |  |  |
| `created_at` | timestamptz |  |  |
| `sheet_value` | bigint |  | `048` |
| `cell_reason` | text |  | `048` |

복합 외래키: (guild_id,character_id) → characters, (guild_id,job_id) → ingest_jobs

### `distribution_policy_versions`

RLS · 처음 `029`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `version` | integer |  |  |
| `method` | text |  |  |
| `origin` | text |  |  |
| `params` | jsonb |  |  |
| `ratios` | jsonb |  |  |
| `text_conflicts` | jsonb |  |  |
| `unresolved` | jsonb |  |  |
| `status` | text |  |  |
| `note` | text |  |  |
| `created_by` | uuid | users |  |
| `created_at` | timestamptz |  |  |
| `approved_by` | uuid | users |  |
| `approved_at` | timestamptz |  |  |

정책: no_direct_rows (all → guildops_app)

### `ingest_files`

RLS · 처음 `030`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `sha256` | text |  |  |
| `size_bytes` | integer |  |  |
| `bytes` | bytea |  |  |
| `uploaded_by` | text |  |  |
| `uploaded_at` | timestamptz |  |  |
| `delete_after` | timestamptz |  |  |

### `ingest_issues`

RLS · 처음 `027`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `job_id` | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `kind` | text |  |  |
| `node` | text |  |  |
| `severity` | text |  |  |
| `guild_apply` | text |  |  |
| `retry` | boolean |  |  |
| `message` | text |  |  |
| `code` | text |  |  |
| `tab_index` | integer |  |  |
| `cells` | jsonb |  |  |
| `count` | integer |  |  |

복합 외래키: (guild_id,job_id) → ingest_jobs

정책: operator_approver_all (all → guildops_app)

### `ingest_jobs`

RLS · 처음 `027`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `game` | text |  |  |
| `workbook_ref` | text |  |  |
| `actor` | text |  |  |
| `status` | text |  |  |
| `step` | text |  |  |
| `run_id` | text |  |  |
| `workbook_sha256` | text |  |  |
| `confirmed_hash` | text |  |  |
| `summary` | jsonb |  |  |
| `fresh_classify` | boolean |  |  |
| `rerun_of` | uuid | ingest_jobs |  |
| `created_at` | timestamptz |  |  |
| `updated_at` | timestamptz |  |  |
| `attempts` | integer |  | `030` |
| `runner` | text |  | `044` |

정책: operator_approver_all (all → guildops_app)

### `ingest_sheet_links`

RLS · 처음 `068`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `guild_id` (PK) | uuid | guilds |  |
| `sheet_id` | text |  |  |
| `added_by` | uuid |  |  |
| `created_at` | timestamptz |  |  |
| `fetched_by` | uuid |  |  |
| `fetched_at` | timestamptz |  |  |
| `last_sha256` | text |  |  |
| `last_job_id` | uuid |  |  |
| `last_result` | text |  |  |

### `ingest_upload_chunks`

RLS · 처음 `052`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `upload_id` | uuid |  |  |
| `guild_id` | uuid |  |  |
| `seq` | integer |  |  |
| `bytes` | bytea |  |  |

복합 외래키: (guild_id,upload_id) → ingest_uploads

### `ingest_uploads`

RLS · 처음 `052`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `actor` | uuid |  |  |
| `size_bytes` | integer |  |  |
| `sha256` | text |  |  |
| `chunk_bytes` | integer |  |  |
| `created_at` | timestamptz |  |  |
| `expires_at` | timestamptz |  |  |
| `sheet_id` | text |  | `068` |

### `service_binding_items`

RLS · 처음 `028`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid |  |  |
| `binding_id` | uuid |  |  |
| `item_id` | text |  |  |
| `item_type` | text |  |  |
| `tab` | text |  |  |
| `cells` | text |  |  |
| `r1` | integer |  |  |
| `c1` | integer |  |  |
| `r2` | integer |  |  |
| `c2` | integer |  |  |
| `decision` | text |  |  |
| `slot` | text |  |  |
| `feature` | text |  |  |
| `part` | text |  |  |
| `screen` | text |  |  |

복합 외래키: (guild_id,binding_id) → service_bindings

정책: no_direct_rows (all → guildops_app)

### `service_bindings`

RLS · 처음 `028`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `binding_hash` | text |  |  |
| `definition_hash` | text |  |  |
| `item_count` | integer |  |  |
| `unplaced` | integer |  |  |
| `confirmed_by` | text |  |  |
| `confirmed_at` | timestamptz |  |  |

정책: no_direct_rows (all → guildops_app)

### `showcase_usage`

RLS · 처음 `067`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `day` | date |  |  |
| `kind` | text |  |  |
| `used` | integer |  |  |

### `showcase_users`

RLS · 처음 `067`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `role` | text |  |  |
| `user_id` | uuid | users |  |

### `temp_images`

RLS · 처음 `029`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | uuid |  |  |
| `guild_id` | uuid | guilds |  |
| `uploaded_by` | uuid | users |  |
| `purpose` | text |  |  |
| `mime` | text |  |  |
| `bytes` | bytea |  |  |
| `created_at` | timestamptz |  |  |
| `expires_at` | timestamptz |  |  |
| `auction_id` | uuid |  |  |

복합 외래키: (guild_id,auction_id) → auctions

정책: no_direct_rows (all → guildops_app)

### `write_guards`

RLS · 처음 `045`

| 열 | 타입 | 참조 | 추가 |
| --- | --- | --- | --- |
| `id` (PK) | bigint |  |  |
| `guild_id` | uuid | guilds |  |
| `actor_id` | uuid | users |  |
| `action` | text |  |  |
| `fingerprint` | text |  |  |
| `target` | text |  |  |
| `created_at` | timestamptz |  |  |

## 함수

| 함수 | 인자 | 반환 | 보안 | 앱 실행 | 마지막 정의 |
| --- | --- | --- | --- | --- | --- |
| `apply_ratio_draft` | p_guild text, p_actor uuid, p_policy bigint | integer | definer | ○ | `050` |
| `approve_distribution_version` | p_guild text, p_actor uuid, p_policy bigint | integer | definer | ○ | `035` |
| `approve_settlement` | p_run_id uuid, p_approver uuid | void | invoker | ○ | `007` |
| `approve_sheet_candidates` | p_guild text, p_actor uuid | jsonb | definer | ○ | `048` |
| `approved_ratio_weights` | p_guild uuid | jsonb | definer |  | `043` |
| `attach_sheet_power` | p_guild uuid, p_char uuid, p_name text, p_decided_by uuid | boolean | definer |  | `048` |
| `attach_temp_image_to_auction` | p_image uuid, p_auction uuid, p_actor uuid | timestamptz | definer | ○ | `029` |
| `auction_bid_count` | p_auction uuid | int | definer | ○ | `010` |
| `auction_charge_winners` | p_auction uuid, p_actor uuid | int | definer |  | `062` |
| `auction_draw_index` | p_seed bytea, p_auction uuid, p_n int | int | invoker | ○ | `010` |
| `auction_live` | p_token_hash bytea, p_guild text, p_auction uuid | jsonb | invoker | ○ | `019` |
| `auction_photo_ids` | p_guild text, p_actor uuid | table | definer | ○ | `029` |
| `bank_personal_read` | p_guild text, p_actor uuid | jsonb | definer | ○ | `062` |
| `bank_role` | p_guild uuid, p_user uuid | text | definer |  | `025` |
| `binding_cell_range` | p_row int, p_c1 int, p_c2 int | text | invoker |  | `058` |
| `binding_cell_value` | p_def uuid, p_guild uuid, p_tab text, p_row int, p_col int | jsonb | invoker | ○ | `056` |
| `binding_col_letters` | p_col int | text | invoker |  | `058` |
| `binding_own_refs` | p_refs text[] | text | invoker |  | `058` |
| `binding_provisional_text` | p_text text | boolean | invoker |  | `051` |
| `binding_screen_read` | p_guild text, p_actor uuid, p_screen text | jsonb | definer | ○ | `058` |
| `binding_text_cells` | p_def uuid, p_guild uuid, p_tab text, p_r1 int, p_c1 int, p_r2 int, p_c2 int | table | invoker |  | `056` |
| `binding_total_label` | p_text text | boolean | invoker |  | `051` |
| `cancel_auction_result` | p_result bigint, p_reason text, p_actor uuid | void | definer | ○ | `062` |
| `cancel_withdrawal` | p_guild text, p_actor uuid, p_id bigint | void | definer | ○ | `025` |
| `claim_reward_record` | p_guild text, p_actor uuid, p_terms jsonb | boolean | definer | ○ | `045` |
| `close_auction` | p_auction uuid, p_actor uuid | int | definer | ○ | `062` |
| `combat_power_roster` | p_guild text, p_actor uuid | jsonb | definer | ○ | `055` |
| `confirm_item_delivery` | p_guild text, p_actor uuid, p_delivery bigint | void | definer | ○ | `025` |
| `confirm_roster` | p_guild text, p_actor uuid, p_event uuid | void | definer | ○ | `040` |
| `confirm_withdrawal` | p_guild text, p_actor uuid, p_id bigint | void | definer | ○ | `025` |
| `create_calc_draft` | p_event_id uuid, p_budget bigint, p_author uuid, p_lines jsonb, p_calc jsonb | uuid | invoker | ○ | `031` |
| `create_invite` | p_guild_id uuid, p_created_by uuid, p_code_hash bytea, p_role text, p_expires_at timestamptz, p_character_id uuid | void | definer | ○ | `019` |
| `create_ratio_draft` | p_event_id uuid, p_budget bigint, p_author uuid | jsonb | definer | ○ | `043` |
| `create_split_draft` | p_event_id uuid, p_method text, p_budget bigint, p_author uuid, p_extra jsonb | uuid | invoker | ○ | `036` |
| `current_user_is_admin` | — | boolean | definer | ○ | `006` |
| `decide_opening_balances` | p_guild text, p_actor uuid, p_batch bigint, p_approve boolean | void | definer | ○ | `025` |
| `decide_roster_candidate` | p_guild text, p_actor uuid, p_candidate bigint, p_approve boolean | uuid | definer | ○ | `048` |
| `distribution_policy_read` | p_guild text, p_actor uuid | jsonb | definer | ○ | `041` |
| `excluded_sheet_names` | p_guild text, p_actor uuid | jsonb | definer | ○ | `053` |
| `export_rows` | p_guild text, p_actor uuid, p_kind text, p_period text | jsonb | definer | ○ | `062` |
| `extend_auction` | p_auction uuid, p_hours int, p_actor uuid | timestamptz | definer | ○ | `019` |
| `face_read` | p_token_hash bytea, p_guild text, p_area text, p_tab text, p_period text, p_today date | jsonb | invoker | ○ | `069` |
| `find_session` | p_token_hash bytea | table | definer | ○ | `019` |
| `guild_uuid` | p_ref text | uuid | definer | ○ | `047` |
| `ingest_claim_job` | p_worker text | table | definer |  | `044` |
| `ingest_enqueue_upload` | p_guild text, p_actor uuid, p_bytes bytea, p_runner text | jsonb | definer |  | `063` |
| `ingest_files_expire` | — | integer | definer |  | `052` |
| `ingest_guild_job_mark` | p_guild text, p_runner text | jsonb | definer |  | `064` |
| `ingest_job_binding_failed` | p_job uuid, p_code text, p_constraint text | void | definer |  | `064` |
| `ingest_job_binding_missing` | p_job uuid | boolean | definer |  | `064` |
| `ingest_job_file` | p_job uuid | table | definer |  | `030` |
| `ingest_job_finish` | p_job uuid, p_status text, p_run_id text, p_workbook_sha256 text, p_confirmed_hash text, p_summary jsonb, p_issues jsonb | void | definer |  | `030` |
| `ingest_job_read` | p_job uuid | jsonb | definer |  | `044` |
| `ingest_job_read_for_guild` | p_job uuid, p_guild text | jsonb | definer |  | `039` |
| `ingest_job_record_model_calls` | p_job uuid, p_calls jsonb | jsonb | definer |  | `057` |
| `ingest_job_rerun` | p_job uuid, p_requested_by text | uuid | definer |  | `044` |
| `ingest_job_step` | p_job uuid, p_step text | void | definer |  | `030` |
| `ingest_job_store_binding` | p_job uuid, p_payload jsonb | jsonb | definer |  | `064` |
| `ingest_job_store_power` | p_job uuid, p_power jsonb | jsonb | definer |  | `054` |
| `ingest_requeue_stale` | p_minutes integer | integer | definer |  | `044` |
| `ingest_sheet_link_begin` | p_guild text, p_operator uuid, p_sheet text, p_size integer, p_sha256 text | jsonb | definer |  | `068` |
| `ingest_sheet_link_chunk` | p_upload uuid, p_operator uuid, p_seq integer, p_b64 text | jsonb | definer |  | `068` |
| `ingest_sheet_link_finish` | p_upload uuid, p_operator uuid, p_runner text | jsonb | definer |  | `068` |
| `ingest_sheet_link_prepare` | p_guild text, p_operator uuid, p_sheet text | jsonb | definer |  | `068` |
| `ingest_sheet_link_read` | p_guild text | jsonb | definer |  | `068` |
| `ingest_upload_abort` | p_upload uuid, p_actor uuid | void | definer |  | `052` |
| `ingest_upload_begin` | p_guild text, p_actor uuid, p_size integer, p_sha256 text | jsonb | definer |  | `063` |
| `ingest_upload_chunk` | p_upload uuid, p_actor uuid, p_seq integer, p_b64 text | jsonb | definer |  | `052` |
| `ingest_upload_finish` | p_upload uuid, p_actor uuid, p_runner text | jsonb | definer |  | `052` |
| `ingest_upload_owned` | p_upload uuid, p_actor uuid | guildops_v07 | definer |  | `063` |
| `ingest_upload_tail` | p_upload uuid, p_actor uuid | table | definer |  | `052` |
| `insert_invite` | p_guild_id uuid, p_created_by uuid, p_code_hash bytea, p_role text, p_expires_at timestamptz, p_character_id uuid | void | definer | ○ | `059` |
| `insert_session` | p_user_id uuid, p_token_hash bytea, p_provider text, p_expires_at timestamptz | table | definer |  | `005` |
| `intake_commit` | p_intake uuid, p_actor uuid | void | invoker | ○ | `011` |
| `intake_set_area` | p_intake uuid, p_tab_index int, p_area text, p_actor uuid | void | invoker | ○ | `011` |
| `link_member_character` | p_guild text, p_actor uuid, p_member uuid, p_character uuid | uuid | definer | ○ | `059` |
| `link_operator_guild` | p_guild text, p_actor uuid | uuid | definer |  | `059` |
| `list_raid_evidence` | p_guild text, p_actor uuid | table | definer | ○ | `029` |
| `mark_item_delivered` | p_guild text, p_actor uuid, p_auction uuid | bigint | definer | ○ | `025` |
| `member_link_read` | p_guild text, p_actor uuid | jsonb | definer | ○ | `059` |
| `model_usage_record_worker` | p_guild text, p_feature text, p_backend text, p_model text, p_input integer, p_output integer, p_cache_read integer, p_cache_write integer, p_cost numeric, p_latency integer, p_ok boolean, p_error text, p_context_hash text | bigint | definer |  | `039` |
| `open_auction` | p_guild uuid, p_event uuid, p_loot bigint, p_item text, p_category text, p_qty int, p_start bigint, p_actor uuid | uuid | definer | ○ | `019` |
| `open_auction_once` | p_guild uuid, p_event uuid, p_loot bigint, p_item text, p_category text, p_qty int, p_start bigint, p_actor uuid | jsonb | definer | ○ | `045` |
| `operator_inbox_read` | p_guild text, p_actor uuid | jsonb | definer | ○ | `025` |
| `personal_balance` | p_guild uuid, p_character uuid | bigint | definer |  | `025` |
| `place_bid` | p_auction uuid, p_character uuid, p_min bigint, p_max bigint, p_actor uuid | void | definer | ○ | `019` |
| `post_settlement` | p_run_id uuid, p_idem_key text | bigint | invoker | ○ | `007` |
| `process_withdrawal` | p_guild text, p_actor uuid, p_id bigint | bigint | definer | ○ | `025` |
| `propose_distribution_version` | p_guild text, p_actor uuid, p_note text, p_ratios jsonb | bigint | definer | ○ | `035` |
| `propose_opening_balances` | p_guild text, p_actor uuid, p_source text, p_lines jsonb | bigint | definer | ○ | `025` |
| `propose_ratio_draft` | p_guild text, p_actor uuid, p_note text, p_method text, p_ratios jsonb, p_sheet jsonb | bigint | definer | ○ | `041` |
| `propose_roster_candidate` | p_guild text, p_actor uuid, p_name text, p_source text, p_event uuid | bigint | definer | ○ | `024` |
| `purge_expired_temp_images` | — | integer | definer | ○ | `029` |
| `read_temp_image` | p_image uuid, p_actor uuid | table | definer | ○ | `029` |
| `rebuild_read_models` | p_guild uuid | void | definer |  | `016` |
| `redeem_invite` | p_token_hash bytea | table | definer | ○ | `005` |
| `redeem_invite_create_session` | p_invite_hash bytea, p_session_hash bytea, p_expires_at timestamptz, p_ip_hash bytea | table | definer | ○ | `059` |
| `reject_settlement_draft` | p_run_id uuid, p_actor uuid, p_reason text | jsonb | invoker | ○ | `032` |
| `reject_withdrawal` | p_guild text, p_actor uuid, p_id bigint, p_reason text | void | definer | ○ | `025` |
| `release_reward_record` | p_guild text, p_actor uuid, p_terms jsonb | void | definer | ○ | `045` |
| `request_withdrawal` | p_guild text, p_actor uuid, p_character uuid, p_receive uuid, p_amount bigint | bigint | definer | ○ | `025` |
| `request_withdrawal_once` | p_guild text, p_actor uuid, p_character uuid, p_receive uuid, p_amount bigint | jsonb | definer | ○ | `045` |
| `restore_roster_candidate` | p_guild text, p_actor uuid, p_candidate bigint | bigint | definer | ○ | `053` |
| `revoke_all_sessions` | — | void | definer | ○ | `019` |
| `revoke_session` | p_id uuid | void | definer | ○ | `019` |
| `rm_bump_version` | p_guild uuid | void | definer |  | `016` |
| `rm_ledger_char_bank` | p_kind text, p_amount bigint | bigint | definer |  | `062` |
| `rm_ledger_remainder` | p_kind text, p_amount bigint | bigint | definer |  | `016` |
| `rm_ledger_share` | p_kind text, p_amount bigint | bigint | definer |  | `016` |
| `rm_refresh_character_power` | p_guild uuid, p_character uuid | void | definer |  | `016` |
| `rm_seoul_day` | p_ts timestamptz | date | definer |  | `016` |
| `rm_touch_character_bank` | p_guild uuid, p_character uuid, p_delta bigint | void | definer |  | `016` |
| `rm_touch_character_day` | p_guild uuid, p_character uuid, p_day date, p_attend int, p_share bigint, p_bank bigint | void | definer |  | `016` |
| `rm_touch_guild_day` | p_guild uuid, p_day date, p_events int, p_posted bigint, p_remainder bigint, p_bank bigint | void | definer |  | `016` |
| `save_temp_image` | p_guild text, p_actor uuid, p_purpose text, p_mime text, p_bytes bytea | uuid | definer | ○ | `029` |
| `screenshot_read_admit_worker` | p_guild text, p_game text, p_user text | jsonb | definer |  | `065` |
| `screenshot_usage_record_worker` | p_guild text, p_user text, p_backend text, p_model text, p_input integer, p_output integer, p_cache_read integer, p_cache_write integer, p_cost numeric, p_latency integer, p_ok boolean, p_error text, p_context_hash text | bigint | definer |  | `065` |
| `set_roster` | p_guild text, p_actor uuid, p_event uuid, p_characters uuid[] | jsonb | definer | ○ | `040` |
| `settlement_run_basis` | p_guild text, p_actor uuid, p_runs uuid[] | jsonb | definer | ○ | `043` |
| `sheet_power_status` | p_guild text, p_actor uuid | jsonb | definer | ○ | `050` |
| `sheet_tabs_immutable_cells` | — | trigger | invoker |  | `014` |
| `showcase_create_session` | p_role text, p_session_hash bytea, p_expires_at timestamptz, p_ip_hash bytea, p_ip_day_limit integer, p_day_limit integer | table | definer | ○ | `067` |
| `showcase_ensure` | — | uuid | definer |  | `067` |
| `showcase_link_characters` | — | jsonb | definer |  | `067` |
| `showcase_no_invites` | — | trigger | definer |  | `067` |
| `showcase_quota_take` | p_guild text, p_kind text, p_limit integer | jsonb | definer | ○ | `067` |
| `showcase_reset` | — | jsonb | definer |  | `067` |
| `showcase_seed_session` | p_role text, p_session_hash bytea | uuid | definer |  | `067` |
| `showcase_usage_clear` | — | void | definer |  | `067` |
| `split_by_power` | p_budget bigint, p_powers bigint[] | table | invoker | ○ | `007` |
| `split_custom_pct` | p_budget bigint, p_pcts numeric[] | table | invoker | ○ | `007` |
| `split_equal` | p_budget bigint, p_n int | table | invoker | ○ | `007` |
| `split_sheet_formula` | p_budget bigint, p_params jsonb, p_rows jsonb | table | invoker | ○ | `007` |
| `split_template_weights` | p_guild text, p_event_id uuid, p_budget bigint | table | definer | ○ | `043` |
| `split_weighted_pools` | p_budget bigint, p_w_participation integer, p_w_power integer, p_powers bigint[] | table | invoker | ○ | `043` |
| `trg_participations_roster_lock` | — | trigger | definer |  | `024` |
| `trg_rm_combat_power_snapshots` | — | trigger | definer |  | `016` |
| `trg_rm_events` | — | trigger | definer |  | `016` |
| `trg_rm_ledger_entries` | — | trigger | definer |  | `016` |
| `trg_rm_participations` | — | trigger | definer |  | `016` |
| `trg_rm_settlement_runs` | — | trigger | definer |  | `016` |
| `trg_settlement_roster_confirmed` | — | trigger | definer |  | `024` |
| `undo_item_delivered` | p_guild text, p_actor uuid, p_delivery bigint | void | definer | ○ | `025` |
| `unlink_member_character` | p_guild text, p_actor uuid, p_character uuid | uuid | definer | ○ | `059` |
| `withdraw_bid` | p_auction uuid, p_character uuid, p_actor uuid | void | definer | ○ | `019` |

## 트리거

| 트리거 | 표 | 시점 | 함수 | 파일 |
| --- | --- | --- | --- | --- |
| `trg_rm_combat_power_snapshots` | `combat_power_snapshots` | after insert or update or delete | `trg_rm_combat_power_snapshots` | `016` |
| `trg_rm_events` | `events` | after insert or update or delete | `trg_rm_events` | `016` |
| `invites_showcase_refuse` | `invites` | before insert | `showcase_no_invites` | `067` |
| `trg_rm_ledger_entries` | `ledger_entries` | after insert or update or delete | `trg_rm_ledger_entries` | `016` |
| `participations_roster_lock` | `participations` | after insert or update or delete | `trg_participations_roster_lock` | `024` |
| `trg_rm_participations` | `participations` | after insert or update or delete | `trg_rm_participations` | `016` |
| `settlement_roster_confirmed` | `settlement_runs` | before update | `trg_settlement_roster_confirmed` | `024` |
| `trg_rm_settlement_runs` | `settlement_runs` | after insert or update or delete | `trg_rm_settlement_runs` | `016` |
| `sheet_tabs_immutable_cells` | `sheet_tabs` | before update | `sheet_tabs_immutable_cells` | `011` |
