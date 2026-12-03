import { liveModel } from "../model.js";

function asInt(value) {
  const n = Number(String(value ?? "").replace(/[^\d-]/g, ""));
  return Number.isFinite(n) ? n : 0;
}

// Sheet rows carry no kind field. Mark a row siege only when its own text says 공성.
export function liveContentKind(text) {
  return String(text || "").includes("공성") ? "siege" : "boss";
}

function raidState(row) {
  if (row.posted) return "posted";
  if (row.status === "승인 대기") return "pending";
  return "calculated";
}

export function liveAreaData(frame, view) {
  const model = liveModel(frame, view);
  if (view.area === "guild" && view.tab === "raids") {
    // The local frame carries only the viewer's own mark per event, no per-event roster.
    const raids = model.raids || [];
    const attended = raids.filter((row) => row.attend === "참석").length;
    return {
      kind: "guild_raids",
      rows: raids.map((row, index) => ({
        event_id: `live-raid-${index}`,
        date: row.date || "",
        boss: row.event,
        content_kind: liveContentKind(row.event),
        roster_status: "confirmed",
        attendees: row.attend === "참석" ? 1 : 0,
        attended_me: row.attend === "참석",
        roster: null,
      })),
      candidates: null,
      summary: {
        events: raids.length,
        attended_me: attended,
        events_all: raids.length,
        attended_me_all: attended,
      },
    };
  }
  if (view.area === "guild" && view.tab === "contribution") {
    return {
      kind: "guild_contribution",
      rows: (model.contribution || []).map((row, index) => ({
        character_id: model.roster[index]?.id || `live-c-${index}`,
        name: row.name,
        attend_n: 0,
        share_minor: 0,
      })),
    };
  }
  if (view.area === "guild" && view.tab === "source") {
    return {
      kind: "guild_source",
      tabs: (model.sources || []).map((name, index) => ({
        tab_id: index + 1,
        name: typeof name === "string" ? name : name?.name || "",
        area: "guild",
        calc_role: null,
      })),
    };
  }
  if (view.area === "guild") {
    return {
      kind: "guild_roster",
      rows: (model.roster || []).map((row) => ({
        character_id: row.id,
        name: row.name,
        class: row.klass || null,
        role: null,
        power: row.combat === "아직 연결 전" ? null : asInt(row.combat) || null,
        attend_n: 0,
        attend_of: 0,
      })),
    };
  }
  if (view.area === "bank") {
    const tab = view.tab || "split";
    const source =
      tab === "ledger"
        ? model.ledger
        : tab === "support"
          ? model.support
          : tab === "checks"
            ? model.checks
            : tab === "warehouse"
              ? model.warehouse
              : model.splits;
    const rows = (source || []).map((row, index) => ({
      id: `${tab}-${index}`,
      date: row.date || "",
      label: row.event || row.label || "",
      ...(tab === "split" ? { content_kind: liveContentKind(row.event || row.label) } : {}),
      state: row.status === "반영됨" || row.posted ? "posted" : "calculated",
      amount_minor: asInt(row.amount || row.value) || null,
      method: null,
      note: row.sheet || null,
    }));
    return {
      kind: "bank",
      tab,
      totals: {
        guild_bank_minor: asInt(model.chips?.bank),
        remainder_minor: 0,
        posted_in_range_minor: rows.reduce(
          (sum, row) => (row.state === "posted" ? sum + (row.amount_minor || 0) : sum),
          0,
        ),
        pending_runs: 0,
      },
      rows,
    };
  }
  if (view.area === "memo") {
    return {
      kind: "memo",
      notes: (model.memos || []).map((row) => ({
        title: row.title,
        date: row.day || row.date || "",
        source: row.sheet || row.source || "",
        visibility: row.visibility === "운영진" || row.visibility === "staff" ? "staff" : "public",
      })),
      reviews: (model.gaps || []).map((title) => ({ title, severity: "info" })),
      checks: (model.checks || []).map((row, index) => ({
        id: `checks-${index}`,
        date: row.date || "",
        label: row.event || row.label || "",
        state: row.status === "반영됨" || row.posted ? "posted" : "calculated",
        amount_minor: null,
        method: null,
        note: row.sheet || null,
      })),
    };
  }
  return {
    kind: "home",
    chips: {
      share_minor: asInt(model.chips.share),
      bank_minor: asInt(model.chips.bank),
      attend_count: asInt(model.chips.attendance),
      open_bids: asInt(model.chips.bids),
    },
    combat: {
      value: model.combat && model.combat !== "아직 연결 전" ? asInt(model.combat) : null,
      measured_at: null,
    },
    raids: (model.raids || []).map((row, index) => ({
      event_id: `live-home-${index}`,
      date: row.date || "",
      boss: row.event,
      attended: row.attend === "참석",
      state: raidState(row),
      share_minor: row.posted ? asInt(row.share) : null,
    })),
    items: (model.items || []).map((item, index) => ({
      auction_id: `live-item-${index}`,
      item: item.name,
      grade: null,
      status: item.state === "open" ? "open" : "won",
      price_minor: item.note && /\d/.test(item.note) ? asInt(item.note) : null,
    })),
    bank_lines: (model.bankLines || []).map((row) => ({
      date: row.date || "",
      label: row.label,
      amount_minor: asInt(row.value),
    })),
  };
}

export function liveShell(frame, model) {
  return {
    emptyFrame: Boolean(model.emptyFrame || frame?.empty_frame),
    gaps: model.gaps || frame?.gaps || [],
    gameLabel: model.gameLabel,
    meName: model.me,
  };
}
