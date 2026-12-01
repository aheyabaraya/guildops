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
      const { source, sheet_pct: sheetPct, ...rest } = item;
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
        createdAt: new Date().toISOString(),
        approvedBy: null,
        approvedAt: null,
      };
      state.ratioVersions.push(draft);
      bump();
      return { id: draft.id, version };
    },
    // 041 propose_ratio_draft: every guild can start a draft (approved sheet version, the work server's sheet
    // policy, or the default method when there are no sheet ratios). Same codes and rules as the SQL.
    async proposeRatioDraft({ guildId, actorId, note, method, ratios, sheet }) {
      if (roleOf(guildId, actorId) !== "operator") fail("not_operator");
      if (state.ratioVersions.some((row) => row.guildId === guildId && row.status === "draft")) fail("draft_exists");
      const list = ratios == null ? [] : ratios;
      if (!Array.isArray(list)) fail("ratios_missing");
      if (new Set(list.map((item) => item?.key)).size !== list.length) fail("duplicate_key");
      for (const item of list) {
        if (!item || typeof item.key !== "string" || !Number.isInteger(item.pct) || item.pct < 0) fail("bad_percent");
      }
      const base = current(guildId);
      const sheetRows = Array.isArray(sheet?.ratios) ? sheet.ratios : [];
      let origin;
      let useMethod;
      let params;
      let doc;
      let textConflicts = [];
      let unresolved = [];
      if (base && base.origin === "sheet") {
        origin = "sheet";
        useMethod = base.method;
        params = base.params;
        doc = base.ratios;
        textConflicts = base.textConflicts;
        unresolved = base.unresolved;
      } else if (sheetRows.some((row) => row && row.adjustable)) {
        if (sheetRows.some((row) => !row || typeof row.key !== "string")) fail("bad_sheet");
        origin = "sheet";
        useMethod = sheet.method || "sheet_formula";
        if (!["equal_split", "combat_power", "sheet_formula", "custom"].includes(useMethod)) fail("method_unknown");
        params = sheet.params && typeof sheet.params === "object" ? sheet.params : {};
        doc = sheetRows.map((row) => ({ ...row, sheet_pct: row.pct ?? null }));
        textConflicts = Array.isArray(sheet.text_conflicts) ? sheet.text_conflicts : [];
        unresolved = Array.isArray(sheet.unresolved) ? sheet.unresolved : [];
      } else {
        origin = "template";
      }
      if (origin === "sheet") {
        if (method && method !== useMethod) fail("method_fixed_by_sheet");
        if (list.length === 0) fail("ratios_missing");
        let total = 0;
        let weights = 0;
        for (const item of list) {
          const row = doc.find((r) => r.key === item.key);
          if (!row || !row.adjustable) fail("not_adjustable");
          if (row.derived_by || row.derivedBy) fail("derived_rate");
          const group = row.group || "weights";
          if (group === "weights") {
            if (item.pct > 100) fail("bad_percent");
            total += item.pct;
            weights += 1;
          } else if (group === "cut" && item.pct >= 100) {
            fail("bad_percent");
          }
        }
        const allWeights = doc.filter((r) => r.adjustable && (r.group || "weights") === "weights" && !(r.derived_by || r.derivedBy)).length;
        if (weights !== allWeights) fail("ratios_missing");
        if (weights > 0 && total !== 100) fail("pct_not_100");
        doc = doc.map((row) => {
          const hit = list.find((item) => item.key === row.key);
          return hit ? { ...row, pct: hit.pct, value: Math.round(hit.pct * 10000) / 1000000 } : row;
        });
      } else {
        useMethod = method || "equal_split";
        if (!["equal_split", "combat_power", "sheet_formula"].includes(useMethod)) fail("method_unknown");
        if (useMethod !== "sheet_formula") {
          if (list.length > 0) fail("not_adjustable");
          doc = [];
          params = {};
        } else {
          let w1 = null;
          let w2 = null;
          for (const item of list) {
            if (item.pct > 100) fail("bad_percent");
            if (item.key === "w1") w1 = item.pct;
            else if (item.key === "w2") w2 = item.pct;
            else fail("not_adjustable");
          }
          if (w1 == null || w2 == null) fail("ratios_missing");
          if (w1 + w2 !== 100) fail("pct_not_100");
          const source = { kind: "template", tab_index: null, cell: null };
          doc = [
            { key: "w1", role: "participation", group: "weights", label: "참여 비율", value: w1 / 100, pct: w1, adjustable: true, source },
            { key: "w2", role: "power", group: "weights", label: "전투력 비율", value: w2 / 100, pct: w2, adjustable: true, source },
          ];
          params = { w_participation: w1 / 100, w_power: w2 / 100 };
        }
      }
      const version = state.ratioVersions.filter((row) => row.guildId === guildId).reduce((max, row) => Math.max(max, row.version), 0) + 1;
      const draft = {
        id: state.ratioVersions.reduce((max, row) => Math.max(max, row.id), 0) + 1,
        guildId,
        version,
        method: useMethod,
        origin,
        params,
        ratios: doc,
        textConflicts,
        unresolved,
        status: "draft",
        note: String(note || "").slice(0, 200),
        createdBy: actorId,
        createdAt: new Date().toISOString(),
        approvedBy: null,
        approvedAt: null,
      };
      state.ratioVersions.push(draft);
      bump();
      return { id: draft.id, version };
    },
    // 050 apply_ratio_draft (D94): the operator applies a ratio draft alone, their own draft included. Money is not here.
    async applyRatioDraft({ guildId, actorId, policyId }) {
      if (roleOf(guildId, actorId) !== "operator") fail("not_operator");
      const draft = state.ratioVersions.find((row) => row.id === Number(policyId) && row.guildId === guildId);
      if (!draft || draft.status !== "draft") fail("not_a_draft");
      for (const row of state.ratioVersions) {
        if (row.guildId === guildId && row.status === "approved") row.status = "superseded";
      }
      draft.status = "approved";
      draft.approvedBy = actorId;
      draft.approvedAt = new Date().toISOString();
      state.policies = state.policies || {};
      const params = { ...(draft.params || {}) };
      for (const row of draft.ratios) {
        if (row.role === "power" && row.value != null) params.w_power = row.value;
        if (row.role === "participation" && row.value != null) params.w_participation = row.value;
      }
      draft.params = params;
      state.policies[guildId] = { ...(state.policies[guildId] || {}), splitMethod: draft.method, params };
      state.audit = state.audit || [];
      state.audit.push({ guildId, actorId, action: "ratio_applied", detail: `v${draft.version}` });
      bump();
      return { version: draft.version };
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
      // 034/035: the approved weights become the params; the next reward draft starts from this method.
      const params = { ...(draft.params || {}) };
      for (const row of draft.ratios) {
        if (row.role === "power" && row.value != null) params.w_power = row.value;
        if (row.role === "participation" && row.value != null) params.w_participation = row.value;
      }
      draft.params = params;
      state.policies[guildId] = { ...(state.policies[guildId] || {}), splitMethod: draft.method, params };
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
        basis: approved ? approved.origin : "none",
        draft: staff && draft ? { ...shown(draft, true), id: draft.id, created_by_me: draft.createdBy === userId, created_by: draft.createdBy } : null,
        sheet_default: staff ? (() => {
          const first = mine.filter((row) => row.origin === "sheet").sort((a, b) => a.version - b.version)[0];
          if (!first) return null;
          const ratios = first.ratios.map((row) => {
            if (!("sheet_pct" in row)) return row;
            const { sheet_pct: sheetPct, ...rest } = row;
            return { ...rest, pct: sheetPct };
          });
          return { version: first.version, ratios };
        })() : null,
        split_default: staff
          ? { method: state.policies?.[guildId]?.splitMethod || "equal_split", params: state.policies?.[guildId]?.params || {} }
          : null,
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
