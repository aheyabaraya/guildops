import {
  BANK_LINES,
  HISTORY,
  ITEMS,
  MEMBER,
  MEMOS,
  REVIEWS,
  ROSTER,
  SOURCE_SHEETS,
  SPLITS,
  ZEUS,
} from "../fixture.js";
import { PERIODS, inPeriod, normalizePeriod } from "../query.js";
import { personalBalance } from "./bank-fixture.js";
import { allowDevRoleOverride, readSession, requireGuildRole } from "./session.js";

const DEMO = "g-demo";

const ALL_ROLES = ["member", "operator", "approver"];
const GUILD_TABS = new Set(["roster", "raids", "contribution", "source"]);
const BANK_TABS = new Set(["split", "sales", "ledger", "support", "checks", "warehouse"]);
const DISPLAY_GUILDS = new Set([ZEUS, DEMO]);

function rangeFor(period) {
  const spec = PERIODS[normalizePeriod(period)];
  return { start: spec.start, end: spec.end };
}

function moneyState(row) {
  if (row.posted) return { state: "posted", amount: Number(row.share ?? row.amount) };
  if (row.status === "승인 대기") return { state: "pending", amount: null };
  if (row.status === "계산됨") return { state: "calculated", amount: null };
  return { state: "posted", amount: null };
}

function parseRate(rate) {
  const match = String(rate || "").match(/(\d+)\s*\/\s*(\d+)/);
  if (!match) return { n: 0, of: 0 };
  return { n: Number(match[1]), of: Number(match[2]) };
}

// Money figures come from the fixture ledger (the same rows the personal bank and the CSV export read),
// so a run approved during a fixture session moves them. A ledger row without a date was posted in this
// session: it sits on the frozen calendar's last day, like a recorded event does.
function ledgerDay(row) {
  return row.at ? String(row.at).slice(0, 10) : PERIODS["1d"].end;
}

function ledgerOf(store, guildId) {
  return (store.state.ledger || []).filter((row) => row.guildId === guildId);
}

// Posted shares of one character in the period (Postgres: rm_character_day.share_posted_minor).
function shareInPeriod(store, guildId, characterId, period) {
  if (!characterId) return 0;
  return ledgerOf(store, guildId)
    .filter((row) => row.kind === "credit" && row.characterId === characterId && inPeriod(ledgerDay(row), period))
    .reduce((sum, row) => sum + Number(row.amount || 0), 0);
}

// Everything the guild has posted in the period (Postgres: rm_guild_day.posted_minor).
function postedInPeriod(store, guildId, period) {
  return ledgerOf(store, guildId)
    .filter((row) => row.kind === "credit" && inPeriod(ledgerDay(row), period))
    .reduce((sum, row) => sum + Number(row.amount || 0), 0);
}

// Guild bank = sum of the members' balances (Postgres: sum of rm_character_bank.balance_minor).
function guildBank(store, guildId) {
  return store.state.characters
    .filter((row) => row.guildId === guildId)
    .reduce((sum, row) => sum + personalBalance(store.state, guildId, row.id), 0);
}

function guildRemainder(store, guildId) {
  return ledgerOf(store, guildId)
    .filter((row) => row.kind === "remainder")
    .reduce((sum, row) => sum + Number(row.amount || 0), 0);
}

function characterName(store, characterId) {
  const row = store.state.characters.find((item) => item.id === characterId);
  return row?.name || MEMBER.name;
}

function failPayload({ status, area, tab, period }) {
  const periodKey = normalizePeriod(period);
  return {
    v: 2,
    ok: false,
    status,
    role: null,
    guild: null,
    me: null,
    version: 0,
    area,
    tab,
    period: periodKey,
    range: rangeFor(periodKey),
    data: null,
    staff: null,
  };
}

function rosterStatusOf(store, run) {
  if (!run?.eventId) return "confirmed";
  const event = (store.state.attendance || []).find((row) => row.id === run.eventId);
  return event?.rosterStatus === "draft" ? "draft" : "confirmed";
}

function authorNameOf(store, guildId, userId) {
  if (!userId) return null;
  const owned = (store.state.characters || [])
    .filter((row) => row.guildId === guildId)
    .filter((row) => {
      if (row.ownerUserId) return row.ownerUserId === userId;
      return (store.state.memberships || []).some(
        (m) => m.guildId === guildId && m.userId === userId && m.characterId === row.id,
      );
    })
    .map((row) => row.name)
    .filter(Boolean)
    .sort();
  return owned[0] || null;
}

function buildStaff(store, { guildId, role, userId }) {
  if (role !== "operator" && role !== "approver") return null;
  const policy = store.state.policies[guildId] || { splitMethod: "equal_split" };
  // Same rows as SQL face_read (029): drafts and approved runs only. A rejected draft is not waiting for anyone.
  const pending = (store.state.runs || []).filter(
    (row) => row.guildId === guildId && (row.status === "draft" || row.status === "approved"),
  );
  return {
    split_method_default: policy.splitMethod || "equal_split",
    pending_runs: pending.slice(0, 50).map((row) => ({
      run_id: String(row.id),
      date: "2026-11-23",
      boss: row.event || "침공",
      content_kind: row.contentKind === "siege" ? "siege" : "boss",
      roster_status: rosterStatusOf(store, row),
      method: row.method || policy.splitMethod || "equal_split",
      state: row.status === "approved" ? "calculated" : "pending",
      total_minor: Number(row.budget) || 0,
      remainder_minor: Number(row.remainder) || 0,
      created_by_me: Boolean(userId) && row.createdBy === userId,
      author_name: row.author_name ?? row.authorName ?? authorNameOf(store, guildId, row.createdBy),
    })),
  };
}

function asGuild(row) {
  return {
    slug: row.id,
    name: row.label,
    game: row.game,
    is_demo: Boolean(row.isDemo),
  };
}

async function resolveRead(store, { cookieValue, guildId, roleHint }) {
  let session = await readSession(store, cookieValue);
  if (!session && allowDevRoleOverride() && ALL_ROLES.includes(roleHint)) {
    session = await store.sessionForRole(guildId, roleHint);
  }
  const guild = await store.getGuild(guildId);
  if (!guild) return { status: 404, session, guild: null, role: null, characterId: null };
  if (guild.isDemo) {
    if (session) {
      const access = await requireGuildRole(store, session, guildId, ALL_ROLES);
      if (access.ok) {
        return {
          status: 200,
          session,
          guild,
          role: access.role,
          characterId: access.characterId,
        };
      }
    }
    return {
      status: 200,
      session: null,
      guild,
      role: "member",
      characterId: DISPLAY_GUILDS.has(guildId) ? "c-alpha" : null,
    };
  }
  if (!session) return { status: 401, session: null, guild, role: null, characterId: null };
  const access = await requireGuildRole(store, session, guildId, ALL_ROLES);
  if (!access.ok) {
    return {
      status: access.status === 403 ? 404 : access.status,
      session,
      guild,
      role: null,
      characterId: null,
    };
  }
  return {
    status: 200,
    session,
    guild,
    role: access.role,
    characterId: access.characterId,
  };
}

// P0-4: the same events the guild read lists (recorded ones and the synthetic history, one event id each), so the home
// line and its head count meet on the event id like the SQL (061 face_read home.raids / guild.raids).
function recordedRuns(store, guildId) {
  return (store.state.runs || []).filter((run) => run.guildId === guildId && run.eventId);
}

function recordedRaidState(store, guildId, eventId, characterId) {
  const runs = recordedRuns(store, guildId).filter((run) => String(run.eventId) === String(eventId));
  const posted = runs.find((run) => run.status === "posted");
  const mine = posted?.lines?.find((line) => line.kind === "credit" && line.characterId === characterId);
  if (mine) return { state: "posted", amount: Number(mine.amount) };
  if (runs.some((run) => run.status === "draft" || run.status === "approved")) return { state: "calculated", amount: null };
  return { state: "pending", amount: null };
}

function buildHome(store, { guildId, characterId, period }) {
  const hasDisplay = DISPLAY_GUILDS.has(guildId);
  const history = hasDisplay ? HISTORY.map((row, index) => ({ row, event_id: `evt-${row.date}-${index}` })) : [];
  const recorded = raidEvents(store, guildId)
    .filter((event) => !event.event_id.startsWith("evt-") && inPeriod(event.date, period))
    .map((event) => {
      const money = recordedRaidState(store, guildId, event.event_id, characterId);
      return {
        event_id: event.event_id,
        date: event.date,
        boss: event.boss,
        attended: Boolean(characterId) && event.roster.includes(String(characterId)),
        state: money.state,
        share_minor: money.amount,
      };
    });
  const raids = [
    ...recorded,
    ...history
      .filter(({ row }) => inPeriod(row.date, period))
      .map(({ row, event_id }) => {
        const money = moneyState(row);
        // The synthetic history is one roster; a character's posted share is the ledger credit it really has that day.
        const credited =
          money.amount !== null &&
          ledgerOf(store, guildId).some(
            (line) =>
              line.kind === "credit" &&
              line.characterId === characterId &&
              ledgerDay(line) === row.date &&
              Number(line.amount) === money.amount,
          );
        return {
          event_id,
          date: row.date,
          boss: row.event,
          attended: characterId ? (row.roster || []).includes(String(characterId)) : row.attend === "참석",
          state: money.state,
          share_minor: credited ? money.amount : null,
        };
      }),
  ];
  const attend_count = raids.filter((row) => row.attended).length;
  const open = hasDisplay
    ? (store.state.auctions || []).filter(
        (row) => row.guildId === guildId && row.status === "open" && !row.closedAt,
      )
    : [];
  const myOpen = characterId
    ? open.filter((auction) =>
        (store.state.bidParticipations || []).some(
          (row) => row.eventId === auction.eventId && row.characterId === characterId && row.status === "present",
        ),
      )
    : open;
  const items = hasDisplay
    ? ITEMS.map((item, index) => ({
        auction_id: (store.state.auctions || [])[index]?.id || `item-${index}`,
        item: item.name,
        grade: null,
        status: item.state === "open" ? "open" : "lost",
        price_minor: null,
      }))
    : [];
  // My ledger lines in the period (SQL: ledger_entries of my character, created in range), label = kind.
  const bank_lines = characterId
    ? ledgerOf(store, guildId)
        .filter((row) => row.characterId === characterId && inPeriod(ledgerDay(row), period))
        .map((row) => ({ date: ledgerDay(row), label: row.kind, amount_minor: Number(row.amount || 0) }))
        .reverse()
    : [];
  const snap = (store.state.powerSnapshots || [])
    .filter((row) => row.characterId === characterId)
    .at(-1);
  return {
    kind: "home",
    chips: {
      share_minor: shareInPeriod(store, guildId, characterId, period),
      bank_minor: characterId ? personalBalance(store.state, guildId, characterId) : 0,
      attend_count,
      open_bids: myOpen.length,
    },
    combat: {
      value: snap ? Number(snap.value) : null,
      // The real SQL (017/046) returns the full timestamp; keep it so the screens' time formatting is exercised here too.
      measured_at: snap?.measuredAt ? String(snap.measuredAt) : null,
    },
    raids,
    items,
    bank_lines,
  };
}

function buildGuildRoster(store, { guildId, period }) {
  const of = period === "1d" ? 1 : period === "30d" ? 30 : 7;
  // Characters added later (operator-approved new members) follow the static synthetic rows.
  const listed = new Set(ROSTER.map((row) => row.id));
  const added = DISPLAY_GUILDS.has(guildId)
    ? store.state.characters
        .filter((row) => row.guildId === guildId && !listed.has(row.id))
        .map((row) => ({
          character_id: row.id,
          name: row.name,
          class: null,
          role: null,
          power: null,
          attend_n: 0,
          attend_of: of,
        }))
    : [];
  const rows = DISPLAY_GUILDS.has(guildId)
    ? ROSTER.map((row) => {
        const rate = parseRate(row.rate);
        return {
          character_id: row.id,
          name: row.name,
          class: row.klass || null,
          role: null,
          power: null,
          attend_n: rate.n,
          attend_of: rate.of || of,
        };
      })
    : store.state.characters
        .filter((row) => row.guildId === guildId)
        .map((row) => ({
          character_id: row.id,
          name: row.name,
          class: null,
          role: null,
          power: null,
          attend_n: 0,
          attend_of: of,
        }));
  return { kind: "guild_roster", rows: [...rows, ...added] };
}

// The fixture runs on a frozen calendar (PERIODS ends 2026-11-23). Events recorded
// during a fixture session are dated on that last day so every period shows them.
const FIXTURE_TODAY = PERIODS["1d"].end;

function raidEvents(store, guildId) {
  const recorded = (store.state.attendance || [])
    .filter((row) => row.guildId === guildId)
    .slice()
    .reverse()
    .map((row) => ({
      event_id: String(row.id),
      date: FIXTURE_TODAY,
      boss: row.boss || "침공",
      content_kind: row.contentKind === "siege" ? "siege" : "boss",
      roster_status: row.rosterStatus === "confirmed" ? "confirmed" : "draft",
      roster: (row.participants || []).map(String),
    }));
  const history = DISPLAY_GUILDS.has(guildId)
    ? HISTORY.map((row, index) => ({
        event_id: `evt-${row.date}-${index}`,
        date: row.date,
        boss: row.event,
        content_kind: row.kind === "siege" ? "siege" : "boss",
        roster_status: "confirmed",
        roster: row.roster || [],
      }))
    : [];
  return [...recorded, ...history];
}

function buildGuildRaids(store, { guildId, period, role, characterId }) {
  const staff = role === "operator" || role === "approver";
  const all = raidEvents(store, guildId);
  const inRange = all.filter((row) => inPeriod(row.date, period));
  const mine = (row) => (characterId ? row.roster.includes(String(characterId)) : null);
  const rows = inRange.map((row) => ({
    event_id: row.event_id,
    date: row.date,
    boss: row.boss,
    content_kind: row.content_kind,
    roster_status: row.roster_status,
    attendees: row.roster.length,
    attended_me: mine(row),
    roster: staff
      ? row.roster.map((id) => ({
          character_id: id,
          name: store.state.characters.find((item) => item.id === id)?.name || "이름 없음",
        }))
      : null,
  }));
  const candidates = staff
    ? (store.state.rosterCandidates || [])
        .filter((row) => row.guildId === guildId && row.status === "pending")
        .slice(0, 100)
        .map((row) => ({
          candidate_id: Number(row.id),
          name: row.name,
          source: row.source,
          event_id: row.eventId ? String(row.eventId) : null,
          proposed_at: FIXTURE_TODAY,
        }))
    : null;
  return {
    kind: "guild_raids",
    rows,
    candidates,
    summary: {
      events: inRange.length,
      attended_me: characterId ? inRange.filter((row) => mine(row)).length : null,
      events_all: all.length,
      attended_me_all: characterId ? all.filter((row) => mine(row)).length : null,
    },
  };
}

// Same rule as SQL face_read (061, D96): a member gets only their own character's row; staff get the whole guild.
function buildGuildContribution({ guildId, period, role, characterId }) {
  void period;
  const staff = role === "operator" || role === "approver";
  const rows = DISPLAY_GUILDS.has(guildId)
    ? ROSTER.filter((row) => staff || (characterId && row.id === characterId)).map((row) => ({
        character_id: row.id,
        name: row.name,
        attend_n: parseRate(row.rate).n,
        share_minor: 0,
      }))
    : [];
  return { kind: "guild_contribution", rows };
}

function buildGuildSource({ guildId }) {
  const tabs = DISPLAY_GUILDS.has(guildId)
    ? SOURCE_SHEETS.map((name, index) => ({
        tab_id: index + 1,
        name,
        area: index === 2 ? "bank" : "guild",
        calc_role: null,
      }))
    : [];
  return { kind: "guild_source", tabs };
}

function splitState(row) {
  if (row.status === "반영됨") return { state: "posted", amount: Number(row.amount) || 0 };
  if (row.status === "승인 대기") return { state: "pending", amount: null };
  return { state: "calculated", amount: null };
}

function buildBank(store, { guildId, tab, period, role }) {
  const staff = role === "operator" || role === "approver";
  const pending = (store.state.runs || []).filter((row) => row.guildId === guildId && row.status !== "posted");
  const postedLines = DISPLAY_GUILDS.has(guildId)
    ? SPLITS.filter((row) => inPeriod(row.date, period))
    : [];
  const ledger = DISPLAY_GUILDS.has(guildId)
    ? BANK_LINES.filter((row) => inPeriod(row.date, period))
    : [];
  let rows = [];
  if (tab === "split") {
    // Runs made in this session for a recorded event (SQL: settlement_runs joined to events), newest first.
    const events = new Map(raidEvents(store, guildId).map((event) => [event.event_id, event]));
    const recorded = recordedRuns(store, guildId)
      .filter((run) => run.status !== "rejected" && events.has(String(run.eventId)) && inPeriod(events.get(String(run.eventId)).date, period))
      .slice()
      .reverse()
      .map((run) => {
        const event = events.get(String(run.eventId));
        const posted = run.status === "posted";
        return {
          id: String(run.id),
          date: event.date,
          label: event.boss || run.method,
          content_kind: event.content_kind,
          state: posted ? "posted" : "calculated",
          amount_minor: posted || staff ? Number(run.budget) : null,
          method: run.method,
          note: null,
        };
      });
    rows = recorded.concat(postedLines.map((row, index) => {
      const money = splitState(row);
      return {
        id: `split-${index}`,
        date: row.date,
        label: row.event,
        content_kind: row.kind === "siege" ? "siege" : "boss",
        state: money.state,
        amount_minor: money.state === "posted" || staff ? money.amount : null,
        method: null,
        note: null,
      };
    }));
  } else if (tab === "ledger") {
    rows = ledger.map((row, index) => ({
      id: `ledger-${index}`,
      date: row.date,
      label: row.label,
      state: row.posted ? "posted" : "calculated",
      amount_minor: row.posted ? Number(String(row.value).replace(/[^\d-]/g, "")) || 0 : null,
      method: null,
      note: null,
    }));
  } else {
    rows = [];
  }
  return {
    kind: "bank",
    tab,
    totals: {
      guild_bank_minor: guildBank(store, guildId),
      remainder_minor: guildRemainder(store, guildId),
      posted_in_range_minor: postedInPeriod(store, guildId, period),
      pending_runs: pending.length,
    },
    rows,
  };
}

function buildMemo({ guildId }) {
  if (!DISPLAY_GUILDS.has(guildId)) {
    return { kind: "memo", notes: [], reviews: [] };
  }
  return {
    kind: "memo",
    notes: MEMOS.map((row) => ({
      title: row.title,
      date: row.day || "",
      source: row.sheet || "",
      visibility: row.visibility === "운영진" ? "staff" : "public",
    })),
    reviews: REVIEWS.map((title, index) => ({
      title,
      severity: index === 0 ? "check" : "info",
    })),
  };
}

function normalizeAreaTab(area, tab) {
  let nextArea = area || "home";
  let nextTab = tab || null;
  if (!["home", "guild", "bank", "memo"].includes(nextArea)) {
    nextArea = "home";
    nextTab = null;
  }
  if (nextArea === "guild") {
    if (!GUILD_TABS.has(nextTab)) nextTab = "roster";
  } else if (nextArea === "bank") {
    if (!BANK_TABS.has(nextTab)) nextTab = "split";
  } else {
    nextTab = null;
  }
  return { area: nextArea, tab: nextTab };
}

export async function buildFixtureFaceRead(store, opts = {}) {
  const period = normalizePeriod(opts.period);
  const requested = normalizeAreaTab(opts.area, opts.tab);
  const resolved = await resolveRead(store, {
    cookieValue: opts.cookieValue,
    guildId: opts.guild,
    roleHint: opts.roleHint,
  });
  if (resolved.status !== 200) {
    return {
      payload: failPayload({
        status: resolved.status,
        area: requested.area,
        tab: requested.tab,
        period,
      }),
      signedIn: false,
      userKey: "anon",
    };
  }
  const { area, tab } = requested;
  let data;
  if (area === "guild" && tab === "raids") {
    data = buildGuildRaids(store, {
      guildId: opts.guild,
      period,
      role: resolved.role,
      characterId: resolved.characterId,
    });
  }
  else if (area === "guild" && tab === "contribution") data = buildGuildContribution({
      guildId: opts.guild,
      period,
      role: resolved.role,
      characterId: resolved.characterId,
    });
  else if (area === "guild" && tab === "source") data = buildGuildSource({ guildId: opts.guild });
  else if (area === "guild") data = buildGuildRoster(store, { guildId: opts.guild, period });
  else if (area === "bank") data = buildBank(store, { guildId: opts.guild, tab, period, role: resolved.role });
  else if (area === "memo") data = buildMemo({ guildId: opts.guild });
  else data = buildHome(store, { guildId: opts.guild, characterId: resolved.characterId, period });

  const me = resolved.characterId
    ? { character_id: String(resolved.characterId), name: characterName(store, resolved.characterId) }
    : DISPLAY_GUILDS.has(opts.guild)
      ? { character_id: "c-alpha", name: MEMBER.name }
      : null;

  return {
    payload: {
      v: 2,
      ok: true,
      status: 200,
      role: resolved.role,
      guild: asGuild(resolved.guild),
      me,
      version: Number(store.state.version) || 1,
      area,
      tab,
      period,
      range: rangeFor(period),
      data,
      staff: buildStaff(store, {
        guildId: opts.guild,
        role: resolved.role,
        userId: resolved.session?.userId,
      }),
    },
    signedIn: Boolean(resolved.session),
    userKey: resolved.session?.userId || "anon",
  };
}
