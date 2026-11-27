# DB 설계 v0.7 — 게임·길드·캐릭터 독립 테넌트

상태: **적용됨 2026-11-24.** `ax-guildops`의 스키마 `guildops_v07`에 표 25개. 산 제약 테스트 `GUILDOPS_V07_LIVE=1 python3 -m unittest product.service.test_v07_remote` 4개 통과. 결정 D58·D61·D62·D64(`wiki/decisions.md`). SQL은 `product/db/v07/`. 적용은 `./product/bin/guildops-v07-apply`가 링크된 `ax-guildops`에 스키마 `guildops_v07`만 만든다. `public` 초안 26표는 그대로다. Phase 0 잠금이 아니다. 대상은 `ax-guildops` 하나. 이 문서가 R1의 "DB는 하나"를 고쳐 쓴다. `examples/db/draft/schema.sql`과 `product/db/prisma/schema.prisma`는 로컬 초안이다.

## 1. 문제

지금 초안은 키가 `g-zeus` 같은 TEXT이고, 참여(`participations`)는 `event_id`와 `character_id`를 따로 참조한다. 그래서 A 길드의 일정에 B 길드의 캐릭터가 붙어도 DB가 막지 못한다. 길드 범위는 앱 코드(`read_guild`)만 지킨다. 여러 게임·길드가 늘면 섞일 수 있다.

## 2. 결정

- **데이터베이스(Postgres 프로젝트)는 하나다.** 게임마다 DB를 나누면 공통 포맷(D51)과 공통 함수가 깨지고, 같은 사용자가 여러 게임에 있을 때 연결할 수 없다(D6).
- **그 안에서 게임 → 길드 → 캐릭터 → 전투력·돈이 독립 테넌트로 묶인다.** 섞이지 않는 것은 DB 제약이 보장한다. 앱 코드만 믿지 않는다.

| 규칙 | 방법 |
| --- | --- |
| UUID는 묶음(컨테이너)만 | 하위 항목을 품는 것만 UUID: `games`, `guilds`, `users`, `characters`, `events`(보탐: 참여·전리품·입찰을 품음), `settlement_runs`(분배 줄·원장을 품음), `auctions`(입찰·추첨을 품음). 이 UUID가 화면 주소와 SQL 묶음 조회의 기준이다 |
| 하위 항목은 bigint | 참여, 전투력 스냅샷, 입찰, 분배 줄, 원장 줄, 근거, 감사 기록은 `bigint generated always as identity`. 혼자 조회되지 않고 늘 부모 UUID로 묶여 읽히므로, 작은 키와 `(guild_id, 부모 id, 시각)` 인덱스로 기간 조회(1일/7일/1달)를 빠르게 한다 |
| 사람이 읽는 이름 | `slug`, 표시 이름은 별도 칸이고 유일 키가 아니다 |
| 계층 | `games` → `guilds(game_id)` → `characters(guild_id)` → `combat_power_snapshots(character_id)`, `ledger_entries(guild_id, character_id)`. 하위 표는 부모 UUID와 `guild_id`를 함께 들고 있어 한 번의 인덱스 조회로 묶인다 |
| 테넌트 칸 | 길드에 속하는 모든 표에 `guild_id`가 있다. 게임 공통 표(등급, 클래스, 전투력 체계)에는 `game_id`가 있다 |
| 섞임 방지 | 길드 안 참조는 **복합 외래키** `(guild_id, character_id) → characters(guild_id, id)`. A 길드 행이 B 길드 캐릭터를 가리키면 삽입이 실패한다 |
| 게임 일치 | `guilds`에 `unique (game_id, id)`, `characters`에 `game_id`를 두고 `(game_id, guild_id) → guilds(game_id, id)`. 캐릭터의 게임과 길드의 게임이 다르면 실패 |
| 조회 격리 | RLS: 길드 표는 `guild_id in (내 멤버십)`만. 앱은 `SET LOCAL ROLE guildops_app` 뒤에 `app.user_id`를 싣는다. 표 주인은 RLS를 건너뛰므로 이 역할이 두 번째 방어다. Discord 로그인 전에는 이 앱 역할을 쓴다 |
| 사람과 캐릭터 | `users`(사람, 나중에 Discord)는 게임 밖. `memberships(user_id, guild_id, role)`. 캐릭터는 사람에게 `owner_user_id`로 붙고, 한 사람이 여러 게임에 캐릭터를 가질 수 있다 |
| 부캐 | `character_links(guild_id, main_id, alt_id)`. 같은 길드 안에서만 복합 외래키로 연결. 확정은 총무 |

## 3. 표 묶음

| 층 | 표 | 키 |
| --- | --- | --- |
| 게임 | `games`, `game_grades`(등급 체계), `game_classes`(클래스·역할: 탱커, 힐러 등), `game_power_systems`(전투력 이름·단위) | `game_id` |
| 길드 | `guilds`, `memberships`, `guild_policies`(분배 방식, 입찰 규칙, 우선 룰), `source_workbooks`, `invites` | `guild_id` |
| 세션 | `sessions`(토큰 해시, user_id, provider `invite`/`discord`, 만료, 철회) | `user_id` |
| 캐릭터 | `characters`, `character_links`, `combat_power_snapshots`(값, 측정 시각, 근거 스샷) | `(guild_id, character_id)` |
| 활동 | `events`(보탐), `participations`, `items`, `loot_records`, `bids`, `draws` | `guild_id` + 복합 외래키 |
| 돈 | `settlement_runs`, `settlement_lines`, `ledger_entries`, `payouts` | `guild_id` + 복합 외래키 |
| 근거 | `source_refs`, `validation_issues`, `audit_events`. 스크린샷은 저장하지 않으므로 업로드 표가 없다(D61) | `guild_id` |

전투력은 스냅샷이다. 덮어쓰지 않고 시각별로 쌓고, 화면은 최신 값을 읽는다. 전투력으로 나누는 분배는 **정산 시점의 스냅샷 id**를 `settlement_runs`에 적어 나중에 같은 숫자를 재현한다.

## 4. 코드 스니펫 (구현 참고, 그대로 적용하지 않음)

```sql
create table games (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique,            -- 'zeus', 'lordsnine', 'hit2'
  name text not null
);

create table guilds (
  id uuid primary key default gen_random_uuid(),
  game_id uuid not null references games(id),
  name text not null,
  unique (game_id, id)
);

create table characters (
  id uuid primary key default gen_random_uuid(),
  game_id uuid not null,
  guild_id uuid not null,
  name text not null,
  class_id uuid,
  owner_user_id uuid,
  unique (guild_id, id),
  foreign key (game_id, guild_id) references guilds(game_id, id)
);

create table combat_power_snapshots (
  id bigint generated always as identity primary key,   -- 하위 항목: bigint
  guild_id uuid not null,
  character_id uuid not null,
  value bigint not null check (value >= 0),
  measured_at timestamptz not null,
  source text not null check (source in ('screenshot_read','sheet','manual')),
  confirmed_by uuid not null,            -- 확인한 총무. 이미지는 저장하지 않는다
  foreign key (guild_id, character_id) references characters(guild_id, id)
);
create index on combat_power_snapshots (guild_id, character_id, measured_at desc);

create table events (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guilds(id),
  boss text not null,
  happened_at timestamptz not null,
  unique (guild_id, id)
);

create table participations (
  id bigint generated always as identity primary key,   -- 하위 항목: bigint
  guild_id uuid not null,
  event_id uuid not null,
  character_id uuid not null,
  status text not null check (status in ('present','unmarked')),
  unique (event_id, character_id),
  foreign key (guild_id, event_id) references events(guild_id, id),
  foreign key (guild_id, character_id) references characters(guild_id, id)
);

create index on events (guild_id, happened_at desc);   -- 1일/7일/1달 조회

-- 세션: 토큰 원문은 저장하지 않고 해시만
create table sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  token_hash bytea not null unique,      -- sha256(쿠키 토큰)
  provider text not null check (provider in ('invite','discord')),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  revoked_at timestamptz
);

-- 요청마다 서버가 세션으로 찾은 user_id를 트랜잭션에 실어 보낸다.
-- Discord(Supabase Auth)가 붙으면 current_setting 대신 auth.uid()로 바꾼다.
alter table participations enable row level security;
create policy member_reads_own_guild on participations for select
  using (guild_id in (
    select guild_id from memberships
    where user_id = nullif(current_setting('app.user_id', true), '')::uuid
  ));
```

## 5. 검사 (완료 조건)

- A 길드 일정에 B 길드 캐릭터 참여를 넣으면 실패한다.
- 제우스 길드에 로드나인 캐릭터를 넣으면 실패한다.
- 다른 길드 멤버십으로 조회하면 0행이다(RLS, 로그인 붙은 뒤).
- 묶음 표(게임·길드·사용자·캐릭터·보탐·정산·경매)의 기본 키는 UUID, 하위 표는 bigint identity다. TEXT 키 `g-zeus` 같은 값은 `slug`로만 남는다.
- 세션 없이 실제 길드 조회는 거절된다. 세션의 사용자가 그 길드 멤버가 아니면 0행이다.
- 기존 합성 시드와 `var/` 변환은 UUID로 다시 넣는다. 실제 이름은 저장소에 없다.

## 6. 옮기는 길

1. 새 마이그레이션으로 UUID 표를 만든다(지금 빈 표 26개는 합성 시드만 있어 버려도 된다). `aheyabaraya_prod`는 건드리지 않는다.
2. `check/check_remote_schema.py`가 SQLite·Prisma·SQL 이름을 맞추는 검사를, UUID·복합 외래키 검사로 넓힌다.
3. 기본 `serve`의 SQLite는 로컬 개발용으로 같은 표 이름을 쓰되, 진실은 `ax-guildops`다.
