import rules from "../../../../ax-agent/intake_rules.json" with { type: "json" };

export { rules };

export function classifyTabs(names, ruleTable = rules) {
  const list = Array.isArray(names) ? names : [];
  const table = ruleTable || rules;
  return list.map((raw) => {
    const tab = raw == null ? "" : String(raw);
    const hay = tab.trim().toLowerCase();
    let area = "unplaced";
    let rule_index = null;
    const rows = table.rules || [];
    for (let index = 0; index < rows.length; index += 1) {
      const rule = rows[index];
      const needles = rule.any || [];
      if (needles.some((needle) => hay.includes(String(needle).toLowerCase()))) {
        area = rule.area || "unplaced";
        rule_index = index;
        break;
      }
    }
    return {
      tab,
      area,
      rule_index,
      status: "proposed",
      amount_effect: "none",
    };
  });
}
