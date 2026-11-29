// Builds the record that the work server's record engine takes (POST /records/calc), from the layout the
// engine publishes (GET /records/layout/{guild}). The server decides which fields exist; the screen only sends
// the group the person chose and the numbers typed for the rows. Nothing here decides what a value means.
//
// budget_marks group: {group, budget, "mark:<name>": 1|0} (the sale amount and who was present).
// rate_rows group: {group, "value:<name>": number} for the rows that were typed (no budget cell).
// derived rate_rows group (accepts_total): the same, plus total = the sale total. A fixed group takes no total.
// Unresolved reasons (no draft is made): no_layout, group_ambiguous, group_unknown, budget_missing,
// layout_field, no_values, bad_value, name_not_on_layout.

export function resolveGroup(layout, groupId) {
  const groups = Array.isArray(layout?.groups) ? layout.groups : [];
  if (groupId) {
    const hit = groups.find((group) => group.id === groupId);
    return hit ? { group: hit } : { unresolved: ["group_unknown"] };
  }
  if (layout?.defaultGroup) {
    const hit = groups.find((group) => group.id === layout.defaultGroup);
    if (hit) return { group: hit };
  }
  if (groups.length === 1) return { group: groups[0] };
  return { unresolved: ["group_ambiguous"] };
}

export function buildEngineRecord({ layout, groupId, members = [], presentIds = [], saleMinor, values = null }) {
  if (!layout || !Array.isArray(layout.groups)) return { ok: false, unresolved: ["no_layout"] };
  const picked = resolveGroup(layout, groupId);
  if (picked.unresolved) return { ok: false, unresolved: picked.unresolved };
  const { group } = picked;
  const fields = new Set(group.fields || []);

  if (group.shape === "budget_marks") {
    const sale = Number(saleMinor);
    if (!Number.isFinite(sale) || sale <= 0) return { ok: false, unresolved: ["budget_missing"] };
    const record = { group: group.id, budget: String(Math.trunc(sale)) };
    for (const member of members) {
      const field = `mark:${member.name}`;
      if (!fields.has(field)) return { ok: false, unresolved: ["name_not_on_layout"] };
      record[field] = presentIds.includes(member.id) ? 1 : 0;
    }
    return { ok: true, group, record };
  }

  if (group.shape === "rate_rows") {
    // A drifted group (the proof held on the last upload and no longer does): no record for it until the sheet is checked.
    if (group.rateReason === "rate_drift") return { ok: false, unresolved: ["rate_drift"] };
    const entries = Object.entries(values || {}).filter(([, value]) => value !== "" && value != null);
    if (!entries.length) return { ok: false, unresolved: ["no_values"] };
    const record = { group: group.id };
    if (group.acceptsTotal) {
      // A derived group (the sheet explains its number): the sale total is the record's total; the engine works the rate out.
      if (saleMinor === "" || saleMinor == null) return { ok: false, unresolved: ["total_missing"] };
      const total = Number(saleMinor);
      if (!Number.isFinite(total) || total <= 0) return { ok: false, unresolved: ["bad_total"] };
      record.total = total;
    }
    for (const [field, value] of entries) {
      if (!fields.has(field)) return { ok: false, unresolved: ["layout_field"] };
      const number = Number(value);
      if (!Number.isFinite(number) || number < 0) return { ok: false, unresolved: ["bad_value"] };
      record[field] = number;
    }
    return { ok: true, group, record };
  }

  return { ok: false, unresolved: ["layout_field"] };
}

// The form's value inputs are named "value:<name>". Keep only those, as a {field: text} map.
export function valuesFromForm(form) {
  const out = {};
  if (!form || typeof form.entries !== "function") return out;
  for (const [key, value] of form.entries()) {
    if (typeof key === "string" && key.startsWith("value:")) out[key] = String(value);
  }
  return out;
}
