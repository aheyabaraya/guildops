// How an approved distribution ratio reaches reward drafts (G3, QA 2026-11-30 run 4). Pure: no I/O.
//
// Proposed rule (wiki/findings.md 2026-11-30 G3, not adopted until min says so):
// - The approved ratio applies only to the reward method 참여·전투력 비율 (id ratio_weights). It exists only while the
//   guild's approved version is a template weights version (origin template, method sheet_formula, w1 + w2 = 100).
//   엔빵, 전투력 and 기타 % never read the ratio. 시트 공식 stays the calc engine's (036).
// - Once such a version is approved, the reward form starts on 참여·전투력 비율; the operator can still pick another method.
// - The draft records the ratio version and weights that made it (SQL 043 settlement_runs.params, source "ratio").
// - A present member without a combat power record makes no draft (never counted as 0); the reward waits.
// The split itself is SQL 043 split_weighted_pools (fixture mirror: lib/data/splits.js splitWeightedPools).
import { METHOD_LABEL } from "./shares.js";

export const RATIO_METHOD = "ratio_weights";

// The approved template weights from distribution_policy_read (041), or null.
export function approvedWeights(ratio) {
  const approved = ratio?.approved;
  if (!approved || approved.origin !== "template" || approved.method !== "sheet_formula") return null;
  const pctOf = (role) => {
    const pct = (approved.ratios || []).find((item) => item.role === role)?.pct;
    return Number.isInteger(pct) ? pct : null;
  };
  const w1 = pctOf("participation");
  const w2 = pctOf("power");
  if (w1 == null || w2 == null || w1 + w2 !== 100) return null;
  return { version: Number(approved.version), participation: w1, power: w2 };
}

export function weightsText(weights) {
  return `참여 ${weights.participation} / 전투력 ${weights.power}`;
}

// The reward method options. 참여·전투력 비율 is listed only while approved weights exist.
export function rewardMethods(methods, weights) {
  if (!weights) return methods;
  return [
    { id: RATIO_METHOD, label: `참여·전투력 비율 (${weightsText(weights)}, 비율 버전 ${weights.version})` },
    ...methods,
  ];
}

// The method the reward form starts on. guild_policies says sheet_formula for a template approval too (041 mirror),
// which would send the record to the calc engine; with approved weights the form starts on the weights instead.
export function rewardMethodDefault(splitMethodDefault, weights) {
  if (weights) return RATIO_METHOD;
  return splitMethodDefault || "equal_split";
}

// What a person reads for the method and ratio version that made a run.
// basis: { method, source, ratio_version, w_participation_pct, w_power_pct } (SQL 043 settlement_run_basis).
export function runBasisLabel(basis) {
  if (!basis || !basis.method) return "";
  if (basis.method === "sheet_formula" && basis.source === "ratio") {
    const w1 = basis.w_participation_pct;
    const w2 = basis.w_power_pct;
    const version = basis.ratio_version;
    if (w1 == null || w2 == null || version == null) return "참여·전투력 비율 (버전 기록 없음)";
    return `참여 ${w1} / 전투력 ${w2}, 비율 버전 ${version}`;
  }
  return METHOD_LABEL[basis.method] || String(basis.method);
}

// Basis rows by run id.
export function basisById(bases) {
  const out = new Map();
  for (const row of Array.isArray(bases) ? bases : []) {
    if (row && row.run_id) out.set(String(row.run_id), row);
  }
  return out;
}

// 정산 내역 rows (face_read bank split rows carry the run id as id and note null): the note becomes the basis label.
export function withRunBasis(rows, bases) {
  const byId = basisById(bases);
  return (Array.isArray(rows) ? rows : []).map((row) => {
    const basis = byId.get(String(row?.id || ""));
    const label = runBasisLabel(basis);
    if (!label) return row;
    const methodLabel = basis.method === "sheet_formula" && basis.source === "ratio" ? "참여·전투력 비율" : METHOD_LABEL[basis.method] || "";
    return { ...row, note: label, ...(methodLabel ? { method_label: methodLabel } : {}) };
  });
}

// The run ids that look like settlement run ids (uuid) on a page payload.
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export function runIdsOf(rows) {
  return [...new Set((Array.isArray(rows) ? rows : []).map((row) => String(row?.id || row?.run_id || row?.runId || "")).filter((id) => UUID.test(id)))];
}
