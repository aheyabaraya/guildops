import defaultRules from "../../../../ax-agent/intake_rules.json" with { type: "json" };

const RESULT_RATIO = 0.2;
const FLAG_ORDER = ["external_ref", "indirect", "name_conflict"];

function cellOf(raw) {
  if (raw == null || typeof raw !== "object") {
    return { v: raw == null || raw === "" ? null : raw, f: null };
  }
  const f = raw.f == null || raw.f === "" ? null : String(raw.f);
  return { v: raw.v === undefined ? null : raw.v, f };
}

function isNumeric(value) {
  if (value == null || value === "") return false;
  if (typeof value === "number") return Number.isFinite(value);
  const text = String(value).replace(/,/g, "").trim();
  if (!text) return false;
  return /^-?\d+(\.\d+)?$/.test(text);
}

function matchNeedles(name, needles) {
  const hay = String(name || "")
    .trim()
    .toLowerCase();
  for (const needle of needles || []) {
    const token = String(needle);
    if (token && hay.includes(token.toLowerCase())) return token;
  }
  return null;
}

function matchCalcGroup(name, rules) {
  for (const group of rules.calc_groups || []) {
    const needle = matchNeedles(name, group.any);
    if (needle) return { group, needle };
  }
  return { group: null, needle: null };
}

function formulaText(raw) {
  if (raw == null || raw === "") return "";
  let text = String(raw);
  if (text.startsWith("=")) text = text.slice(1);
  return text;
}

function stripIndirectCalls(text) {
  let out = text;
  const pattern = /\bINDIRECT\s*\(/gi;
  let match = pattern.exec(out);
  while (match) {
    const start = match.index;
    const open = match.index + match[0].length - 1;
    let depth = 1;
    let i = open + 1;
    while (i < out.length && depth > 0) {
      const ch = out[i];
      if (ch === "(") depth += 1;
      else if (ch === ")") depth -= 1;
      i += 1;
    }
    out = `${out.slice(0, start)} ${out.slice(i)}`;
    pattern.lastIndex = 0;
    match = pattern.exec(out);
  }
  return out;
}

export function extractFormulaRefs(formula, tabNames, selfName = "") {
  const existing = new Set(tabNames || []);
  const flags = [];
  const refs = [];
  const text = formulaText(formula);
  if (!text) return { refs, flags };

  if (/\bINDIRECT\s*\(/i.test(text)) flags.push("indirect");
  if (/\[[^\]]+\]/.test(text)) flags.push("external_ref");

  let rest = stripIndirectCalls(text);
  rest = rest.replace(/'(?:\[[^\]]+\][^']*)'/g, " ");
  rest = rest.replace(/\[[^\]]+\][A-Za-z0-9_가-힣]*/g, " ");

  const quoted = [];
  rest = rest.replace(/'((?:[^']|'')+)'!/g, (_whole, inner) => {
    quoted.push(String(inner).replace(/''/g, "'"));
    return " ";
  });

  const unquoted = [];
  rest.replace(/(?:^|[^A-Za-z0-9_가-힣])([A-Za-z0-9_가-힣]+)!/g, (_whole, name) => {
    unquoted.push(name);
    return _whole;
  });

  for (const name of [...quoted, ...unquoted]) {
    if (!name || name === selfName) continue;
    if (existing.has(name) && !refs.includes(name)) refs.push(name);
  }
  return { refs, flags };
}

function countCells(rows) {
  let formula_cells = 0;
  let literal_cells = 0;
  let numeric_cells = 0;
  for (const row of rows || []) {
    for (const raw of row || []) {
      const cell = cellOf(raw);
      const hasFormula = Boolean(cell.f);
      const hasValue = cell.v != null && String(cell.v) !== "";
      if (hasFormula) formula_cells += 1;
      else if (hasValue) literal_cells += 1;
      if (hasValue && isNumeric(cell.v)) numeric_cells += 1;
    }
  }
  return { formula_cells, literal_cells, numeric_cells };
}

function mergeFlags(list) {
  const seen = new Set(list || []);
  return FLAG_ORDER.filter((name) => seen.has(name));
}

function inWorkbookOrder(names, order) {
  const wanted = new Set(names || []);
  return order.filter((name) => wanted.has(name));
}

function formulaRatio(formulaCells, nonempty) {
  if (!nonempty) return "0.00";
  return (formulaCells / nonempty).toFixed(2);
}

function decideRole(name, stats, feeds, fedBy, rules, workbookHasFormulas) {
  const matched = matchCalcGroup(name, rules);
  const flags = [...(stats.flags || [])];
  let calcRole;
  let area;
  let bankTab;
  let keyword = matched.needle;

  if (matched.group) {
    calcRole = matched.group.role;
    area = matched.group.area;
    bankTab = matched.group.bank_tab ?? null;
    if (matched.group.area === "memo" && feeds.length > 0) {
      calcRole = "input";
      flags.push("name_conflict");
    }
  } else if (feeds.length > 0) {
    calcRole = "input";
    area = "guild";
    bankTab = null;
  } else if (
    (stats.numeric_cells > 0 && stats.formula_cells / stats.numeric_cells >= RESULT_RATIO) ||
    fedBy.length > 0
  ) {
    calcRole = "result";
    area = "bank";
    bankTab = "checks";
  } else if (!workbookHasFormulas) {
    calcRole = "none";
    area = "unplaced";
    bankTab = null;
  } else {
    calcRole = "none";
    area = "source";
    bankTab = null;
  }

  const nonempty = stats.formula_cells + stats.literal_cells;
  const evidence = [];
  for (const feeder of feeds) evidence.push(`referenced_by:${feeder}`);
  evidence.push(`formula_ratio:${formulaRatio(stats.formula_cells, nonempty)}`);
  if (keyword) evidence.push(`name:${keyword}`);

  return {
    tab: name,
    calc_role: calcRole,
    area,
    bank_tab: bankTab,
    feeds,
    fed_by: fedBy,
    formula_cells: stats.formula_cells,
    literal_cells: stats.literal_cells,
    evidence,
    flags: mergeFlags(flags),
    status: "proposed",
    amount_effect: "none",
  };
}

export function buildCalcGraph(tabs) {
  const list = Array.isArray(tabs) ? tabs : [];
  const names = list.map((tab) => tab?.name || "");
  const perTab = {};
  const edges = [];
  const seenEdge = new Set();

  for (const tab of list) {
    const name = tab?.name || "";
    const counts = countCells(tab?.rows || []);
    const refs = [];
    const flags = [];
    for (const row of tab?.rows || []) {
      for (const raw of row || []) {
        const cell = cellOf(raw);
        if (!cell.f) continue;
        const found = extractFormulaRefs(cell.f, names, name);
        for (const flag of found.flags) {
          if (!flags.includes(flag)) flags.push(flag);
        }
        for (const ref of found.refs) {
          if (!refs.includes(ref)) refs.push(ref);
        }
      }
    }
    perTab[name] = {
      formula_cells: counts.formula_cells,
      literal_cells: counts.literal_cells,
      numeric_cells: counts.numeric_cells,
      refs,
      flags: mergeFlags(flags),
    };
    for (const to of inWorkbookOrder(refs, names)) {
      const key = `${name}\0${to}`;
      if (seenEdge.has(key)) continue;
      seenEdge.add(key);
      edges.push({ from: name, to });
    }
  }

  return { edges, perTab };
}

function structureStats(tab) {
  return {
    formula_cells: Number(tab?.formula_cells) || 0,
    literal_cells: Number(tab?.literal_cells) || 0,
    numeric_cells: Number(tab?.numeric_cells) || 0,
    flags: [...(tab?.flags || [])],
  };
}

export function classifyCalcRolesFromStructure(structure, rules = defaultRules) {
  const table = rules || defaultRules;
  const listing = Array.isArray(structure?.tabs) ? structure.tabs : [];
  const names = listing.map((tab) => tab?.name || "");
  const feedsOf = {};
  const fedByOf = {};
  for (const name of names) {
    feedsOf[name] = [];
    fedByOf[name] = [];
  }
  for (const edge of structure?.edges || []) {
    if (!feedsOf[edge.to]) feedsOf[edge.to] = [];
    if (!fedByOf[edge.from]) fedByOf[edge.from] = [];
    if (!feedsOf[edge.to].includes(edge.from)) feedsOf[edge.to].push(edge.from);
    if (!fedByOf[edge.from].includes(edge.to)) fedByOf[edge.from].push(edge.to);
  }
  const workbookHasFormulas = listing.some((tab) => structureStats(tab).formula_cells > 0);

  return listing.map((tab) => {
    const name = tab?.name || "";
    const stats = structureStats(tab);
    const feeds = inWorkbookOrder(feedsOf[name] || [], names);
    const fedBy = inWorkbookOrder(fedByOf[name] || [], names);
    return decideRole(name, stats, feeds, fedBy, table, workbookHasFormulas);
  });
}

export function classifyCalcRoles(tabs, rules = defaultRules) {
  const list = Array.isArray(tabs) ? tabs : [];
  const graph = buildCalcGraph(list);
  const structureTabs = list.map((tab) => {
    const name = tab?.name || "";
    const stats = graph.perTab[name] || {
      formula_cells: 0,
      literal_cells: 0,
      numeric_cells: 0,
      flags: [],
    };
    return {
      name,
      formula_cells: stats.formula_cells,
      literal_cells: stats.literal_cells,
      numeric_cells: stats.numeric_cells,
      flags: stats.flags,
    };
  });
  return classifyCalcRolesFromStructure({ tabs: structureTabs, edges: graph.edges }, rules);
}
