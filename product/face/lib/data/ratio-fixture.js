// Distribution policy versions (029b), fixture store. Same rules as the SQL functions:
// the operator proposes adjustments to adjustable ratios; a different approver approves after the
// work server applied them; members read the approved version without source cells.
// The seeded version is synthetic (w1 50, w2 50, one formula literal), never a real sheet.

function fail(code) {
  const err = new Error(code);
  err.code = code;
  throw err;
}

function seedVersion(guildId) {
  return {
    id: 1,
    guildId,
    version: 1,
    method: "sheet_formula",
    origin: "sheet",
    params: { w_power: 0.5, w_participation: 0.5 },
    ratios: [
      { key: "w1", role: "power", label: "합성 전투력 비율", value: 0.5, pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 1, cell: "B2" } },
      { key: "w2", role: "participation", label: "합성 참여 비율", value: 0.5, pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 1, cell: "B3" } },
      { key: "c1", role: "other", label: "", value: null, pct: null, adjustable: false, source: { kind: "formula_literal", tab_index: 1, cell: "G7" } },
      // The cut (뗄 비율) of a derived sheet: shown as one line here; it is set by /policy/apply, not on this screen (fixture: not adjustable, so the weights still sum to 100).
      { key: "r1", role: "other", label: "뗄 비율", value: 0.2, pct: 20, adjustable: false, group: "cut", source: { kind: "derived", tab_index: 1, cell: "F3" } },
    ],
    textConflicts: [{ text_cell: { tab_index: 1, cell: "A4" }, text_pct: [60, 40], adopted: "input_cell" }],
    unresolved: [],
    status: "approved",
    note: "",
    createdBy: "u-zeus-op",
    approvedBy: "u-zeus-ap",
    approvedAt: "2026-11-20T00:00:00.000Z",
  };
}

export function ratioFixtureMethods(state, bump) {
  state.ratioVersions = state.ratioVersions || [seedVersion("g-zeus")];
  const roleOf = (guildId, userId) => state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.role || null;
  const current = (guildId) => state.ratioVersions.find((row) => row.guildId === guildId && row.status === "approved") || null;
  const shown = (row, staff) => ({
    id: row.id,
    version: row.version,
    method: row.method,
    origin: row.origin,
    params: row.params,
    note: row.note,
    approved_at: row.approvedAt || null,
    ratios: row.ratios.map((item) => {
      if (staff) return item;
      const { source, ...rest } = item;
      return rest;
    }),
    text_conflicts: staff ? row.textConflicts : [],
    unresolved: row.unresolved || [],
    remainder: { to: "guild" },
  });
  return {
    async proposeDistributionVersion({ guildId, actorId, note, ratios }) {
      if (roleOf(guildId, actorId) !== "operator") fail("not_operator");
      const base = current(guildId);
      if (!base) fail("no_policy");
      if (state.ratioVersions.some((row) => row.guildId === guildId && row.status === "draft")) fail("draft_exists");
      const list = Array.isArray(ratios) ? ratios : [];
      if (list.length === 0) fail("ratios_missing");
      let total = 0;
      for (const item of list) {
        if (!Number.isInteger(item.pct) || item.pct < 0 || item.pct > 100) fail("bad_percent");
        const found = base.ratios.find((row) => row.key === item.key && row.adjustable);
        if (!found) fail("not_adjustable");
        total += item.pct;
      }
      // A's rule: the adjustable pct sum is exactly 100. Fixed rows (formula literals) are not counted.
      if (total !== 100) fail("pct_not_100");
      const doc = base.ratios.map((row) => {
        const hit = list.find((item) => item.key === row.key && row.adjustable);
        return hit ? { ...row, pct: hit.pct, value: Math.round(hit.pct) / 100 } : row;
      });
      const version = state.ratioVersions.filter((row) => row.guildId === guildId).reduce((max, row) => Math.max(max, row.version), 0) + 1;
      const draft = {
        id: state.ratioVersions.length + 1,
        guildId,
        version,
        method: base.method,
        origin: base.origin,
        params: base.params,
        ratios: doc,
        textConflicts: base.textConflicts,
        unresolved: base.unresolved,
        status: "draft",
        note: String(note || "").slice(0, 200),
        createdBy: actorId,
        approvedBy: null,
        approvedAt: null,
      };
      state.ratioVersions.push(draft);
      bump();
      return { id: draft.id, version };
    },
    // The workbook a nomination is read against. The fixture has none unless GUILDOPS_RATE_WORKBOOK_REF names one.
    async latestWorkbookRef() {
      return String(process.env.GUILDOPS_RATE_WORKBOOK_REF || "");
    },
    // A nomination (038): the same checks as a ratio draft, and the new cut row is appended to the approved rows.
    async proposeEvidenceDraft({ guildId, actorId, note, ratio, evidence }) {
      if (roleOf(guildId, actorId) !== "operator") fail("not_operator");
      const base = current(guildId);
      if (!base) fail("no_policy");
      if (state.ratioVersions.some((row) => row.guildId === guildId && row.status === "draft")) fail("draft_exists");
      if (!ratio || ratio.group !== "cut" || !ratio.key) fail("bad_evidence");
      // A cut this guild already has (same key and value) is shared; a different cut under a used key is refused.
      const existing = base.ratios.find((row) => row.key === ratio.key);
      if (existing && !(existing.group === "cut" && Number(existing.value) === Number(ratio.value))) fail("bad_evidence");
      const version = state.ratioVersions.filter((row) => row.guildId === guildId).reduce((max, row) => Math.max(max, row.version), 0) + 1;
      const draft = {
        id: state.ratioVersions.length + 1,
        guildId,
        version,
        method: base.method,
        origin: base.origin,
        params: base.params,
        ratios: existing ? base.ratios : [...base.ratios, ratio],
        textConflicts: base.textConflicts,
        unresolved: base.unresolved,
        status: "draft",
        note: String(note || "").slice(0, 200),
        createdBy: actorId,
        approvedBy: null,
        approvedAt: null,
        evidence: evidence || null,
      };
      state.ratioVersions.push(draft);
      bump();
      return { id: draft.id, version };
    },
    async approveDistributionVersion({ guildId, actorId, policyId }) {
      if (roleOf(guildId, actorId) !== "approver") fail("not_approver");
      const draft = state.ratioVersions.find((row) => row.id === Number(policyId) && row.guildId === guildId);
      if (!draft || draft.status !== "draft") fail("not_a_draft");
      if (draft.createdBy === actorId) fail("approver_must_differ");
      for (const row of state.ratioVersions) {
        if (row.guildId === guildId && row.status === "approved") row.status = "superseded";
      }
      draft.status = "approved";
      draft.approvedBy = actorId;
      draft.approvedAt = new Date().toISOString();
      state.policies = state.policies || {};
      state.policies[guildId] = { ...(state.policies[guildId] || {}), splitMethod: draft.method, params: draft.params };
      bump();
      return { version: draft.version };
    },
    async distributionPolicyRead({ guildId, userId }) {
      const role = roleOf(guildId, userId);
      if (!role) return null;
      const staff = role === "operator" || role === "approver";
      const approved = current(guildId);
      const mine = state.ratioVersions.filter((row) => row.guildId === guildId);
      const draft = mine.find((row) => row.status === "draft");
      return {
        approved: approved ? shown(approved, staff) : null,
        draft: staff && draft ? { ...shown(draft, true), id: draft.id, created_by_me: draft.createdBy === userId, created_by: draft.createdBy, evidence: draft.evidence || null } : null,
        sheet_default: staff ? (() => {
          const first = mine.filter((row) => row.origin === "sheet").sort((a, b) => a.version - b.version)[0];
          return first ? { version: first.version, ratios: first.ratios } : null;
        })() : null,
        history: staff ? (() => {
          const firstSheet = mine.filter((row) => row.origin === "sheet").reduce((min, row) => (min == null || row.version < min ? row.version : min), null);
          return mine
            .map((row) => ({
              version: row.version,
              method: row.method,
              origin: row.origin,
              status: row.status,
              adjusted: firstSheet != null && row.version > firstSheet,
              approved_by: row.approvedBy ? (state.users || []).find((u) => u.id === row.approvedBy)?.displayName || null : null,
              approved_at: row.approvedAt || null,
            }))
            .sort((a, b) => b.version - a.version);
        })() : null,
      };
    },
  };
}
