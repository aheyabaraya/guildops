// Whether the operator has applied a distribution ratio yet, from the store's policy read (distributionPolicyRead). Pure.
// Confirming a sheet stores the sheet's own version (the first sheet version, approved). The operator's 적용해요 (D95)
// makes a later version approved; so "applied by the operator" is: the approved version is newer than the first sheet
// version. true: applied · false: not yet · null: this read cannot tell (no read, or no sheet version to compare with).
export function ratioAppliedOf(read) {
  if (!read || typeof read !== "object") return null;
  const approved = Number(read.approved?.version);
  const sheet = Number(read.sheet_default?.version);
  if (!read.approved) return read.sheet_default?.version != null ? false : null;
  if (!Number.isFinite(approved) || !Number.isFinite(sheet)) return null;
  return approved > sheet;
}
