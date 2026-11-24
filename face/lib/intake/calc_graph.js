import defaultRules from "../../../ax-agent/intake_rules.json" with { type: "json" };

const RESULT_RATIO = 0.2;
const BANK_INPUT_ANY = ["내판", "가중", "비율", "가격"];
const SOURCE_ANY = ["작업시트"];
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

function numericAbs(value) {
  return Math.abs(Number(String(value).replace(/,/g, "").trim()));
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

function matchOld(name, rules) {
  const hay = String(name || "")
    .trim()
    .toLowerCase();
  for (const rule of rules.rules || []) {
    for (const needle of rule.any || []) {
      const token = String(needle);
      if (token && hay.includes(token.toLowerCase())) {
        return { area: rule.area || null, needle: token };
      }
    }
  }
  return { area: null, needle: null };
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

function hasAmountLikeColumn(rows) {
  const list = rows || [];
  if (!list.length) return false;
  const width = list.reduce((max, row) => Math.max(max, (row || []).length), 0);
  const header = list[0] || [];
  for (let col = 0; col < width; col += 1) {
    const title = String(cellOf(header[col]).v ?? "");
    if (/금액|액|원|amount|price|가격/i.test(title)) return true;
  }
  for (let col = 0; col < width; col += 1) {
    let nums = 0;
    let large = 0;
    for (const row of list) {
      const cell = cellOf((row || [])[col]);
      if (cell.f || !isNumeric(cell.v)) continue;
      nums += 1;
      if (numericAbs(cell.v) >= 100) large += 1;
    }
    if (nums >= 2 && large >= 1) return true;
  }
  return false;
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

function bankTabFor(role, name) {
  if (role === "result") return "checks";
  if (role === "ledger") {
    const hay = String(name || "").toLowerCase();
    if (hay.includes("창고")) return "warehouse";
    if (hay.includes("지원") || hay.includes("지급")) return "support";
    return "ledger";
  }
  if (role === "input" && matchNeedles(name, BANK_INPUT_ANY)) return "split";
  return null;
}

function areaFor(role, name, rules, workbookHasFormulas) {
  if (role === "result" || role === "ledger") return "bank";
  if (role === "input") {
    return matchNeedles(name, BANK_INPUT_ANY) ? "bank" : "guild";
  }
  const ledgerKw = matchNeedles(name, rules.ledger_any);
  const inputKw = matchNeedles(name, rules.input_any);
  const resultKw = matchNeedles(name, rules.result_any);
  const memoKw = matchNeedles(name, rules.memo_any);
  const old = matchOld(name, rules);
  const named = ledgerKw || inputKw || resultKw || memoKw || old.area;
  if (!workbookHasFormulas && !named) return "unplaced";
  if (matchNeedles(name, SOURCE_ANY)) return "source";
  if (memoKw || old.area === "memo") return "memo";
  return "source";
}

function nameKeyword(role, name, rules, old) {
  if (role === "ledger") return matchNeedles(name, rules.ledger_any);
  if (role === "result") return matchNeedles(name, rules.result_any);
  if (role === "input") {
    return matchNeedles(name, rules.input_any) || matchNeedles(name, rules.memo_any) || old.needle;
  }
  return matchNeedles(name, rules.memo_any) || matchNeedles(name, SOURCE_ANY) || old.needle;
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

export function classifyCalcRoles(tabs, rules = defaultRules) {
  const list = Array.isArray(tabs) ? tabs : [];
  const table = rules || defaultRules;
  const names = list.map((tab) => tab?.name || "");
  const graph = buildCalcGraph(list);
  const feedsOf = {};
  for (const name of names) feedsOf[name] = [];
  for (const edge of graph.edges) {
    if (!feedsOf[edge.to]) feedsOf[edge.to] = [];
    if (!feedsOf[edge.to].includes(edge.from)) feedsOf[edge.to].push(edge.from);
  }
  const workbookHasFormulas = names.some((name) => (graph.perTab[name]?.formula_cells || 0) > 0);

  return list.map((tab) => {
    const name = tab?.name || "";
    const stats = graph.perTab[name] || {
      formula_cells: 0,
      literal_cells: 0,
      numeric_cells: 0,
      refs: [],
      flags: [],
    };
    const nonempty = stats.formula_cells + stats.literal_cells;
    const mostlyLiteral = nonempty === 0 || stats.formula_cells / nonempty < RESULT_RATIO;
    const highFormula = stats.numeric_cells > 0 && stats.formula_cells / stats.numeric_cells >= RESULT_RATIO;
    const feeds = inWorkbookOrder(feedsOf[name] || [], names);
    const fedBy = inWorkbookOrder(stats.refs || [], names);
    const referenced = feeds.length > 0;
    const readsOthers = fedBy.length > 0;
    const ledgerKw = matchNeedles(name, table.ledger_any);
    const inputKw = matchNeedles(name, table.input_any);
    const resultKw = matchNeedles(name, table.result_any);
    const memoKw = matchNeedles(name, table.memo_any);
    const old = matchOld(name, table);
    const amountCol = hasAmountLikeColumn(tab?.rows || []);

    let calcRole;
    if (readsOthers || highFormula) {
      const guildLike = Boolean(inputKw || old.area === "guild");
      const demoteToInput = !readsOthers && !resultKw && guildLike;
      calcRole = demoteToInput ? "input" : "result";
    } else if (ledgerKw && mostlyLiteral && amountCol) {
      calcRole = "ledger";
    } else if (resultKw) {
      calcRole = "result";
    } else if (referenced && mostlyLiteral) {
      calcRole = "input";
    } else if (mostlyLiteral && (inputKw || old.area === "guild")) {
      calcRole = "input";
    } else {
      calcRole = "none";
    }

    const flags = [...(stats.flags || [])];
    if (memoKw && (calcRole === "input" || calcRole === "result" || calcRole === "ledger")) {
      flags.push("name_conflict");
    }

    const area = areaFor(calcRole, name, table, workbookHasFormulas);
    const bankTab = bankTabFor(calcRole, name);
    const keyword = nameKeyword(calcRole, name, table, old);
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
  });
}
