import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import ExcelJS from "exceljs";

import {
  buildCalcGraph,
  classifyCalcRoles,
  classifyCalcRolesFromStructure,
  extractFormulaRefs,
} from "./calc_graph.js";
import { parseWorkbook } from "./parse.js";

const ROOT = path.resolve(fileURLToPath(new URL("../../../../", import.meta.url)));
const VECTORS = JSON.parse(readFileSync(path.join(ROOT, "ax-agent", "calc_vectors.json"), "utf8"));
const RULES = JSON.parse(readFileSync(path.join(ROOT, "ax-agent", "intake_rules.json"), "utf8"));
const REAL_STRUCTURE = JSON.parse(
  readFileSync(path.join(ROOT, "ax-agent", "calc_real_structure.json"), "utf8"),
);
const REAL_EXPECTED = JSON.parse(
  readFileSync(path.join(ROOT, "ax-agent", "calc_real_expected.json"), "utf8"),
);

function pythonClassify(tabs) {
  const result = spawnSync("python3", ["ax-agent/calc_graph.py"], {
    cwd: ROOT,
    encoding: "utf8",
    input: JSON.stringify(tabs),
  });
  assert.equal(result.status, 0, result.stderr);
  return JSON.parse(result.stdout.trim().split("\n").at(-1));
}

function pythonClassifyStructure(structure) {
  const result = spawnSync("python3", ["ax-agent/calc_graph.py"], {
    cwd: ROOT,
    encoding: "utf8",
    input: JSON.stringify(structure),
  });
  assert.equal(result.status, 0, result.stderr);
  return JSON.parse(result.stdout.trim().split("\n").at(-1));
}

function byTab(rows) {
  return Object.fromEntries(rows.map((row) => [row.tab, row]));
}

async function workbookFromTabs(tabs) {
  const workbook = new ExcelJS.Workbook();
  for (const tab of tabs) {
    const sheet = workbook.addWorksheet(tab.name);
    (tab.rows || []).forEach((row, rowIndex) => {
      (row || []).forEach((cell, colIndex) => {
        const target = sheet.getCell(rowIndex + 1, colIndex + 1);
        const formula = cell?.f ? String(cell.f).replace(/^=/, "") : "";
        if (formula) {
          target.value = { formula, result: cell?.v == null ? undefined : cell.v };
        } else if (cell?.v != null && cell.v !== "") {
          const numeric = /^-?\d+(\.\d+)?$/.test(String(cell.v));
          target.value = numeric ? Number(cell.v) : cell.v;
        }
      });
    });
  }
  return Buffer.from(await workbook.xlsx.writeBuffer());
}

test("vector roles and areas match for the synthetic guild workbook", () => {
  const book = VECTORS.synthetic_guild;
  const rows = classifyCalcRoles(book.tabs, RULES);
  assert.equal(rows.length, book.expect.length);
  for (let index = 0; index < rows.length; index += 1) {
    assert.deepEqual(rows[index], book.expect[index], book.expect[index].tab);
  }
});

test("no-formula unknown tabs stay unplaced", () => {
  const book = VECTORS.no_formulas;
  const rows = classifyCalcRoles(book.tabs, RULES);
  assert.deepEqual(rows, book.expect);
  assert.ok(rows.every((row) => row.area === "unplaced"));
  assert.ok(rows.every((row) => row.amount_effect === "none"));
});

test("a result tab is never placed on bank ledger", () => {
  const rows = classifyCalcRoles(VECTORS.synthetic_guild.tabs, RULES);
  const results = rows.filter((row) => row.calc_role === "result");
  assert.ok(results.length > 0);
  for (const row of results) {
    assert.equal(row.area, "bank");
    assert.equal(row.bank_tab, "checks");
    assert.notEqual(row.bank_tab, "ledger");
  }
});

test("a tab referenced by formulas is not classified none", () => {
  const rows = classifyCalcRoles(VECTORS.synthetic_guild.tabs, RULES);
  for (const row of rows) {
    if (row.feeds.length) {
      assert.notEqual(row.calc_role, "none", row.tab);
    }
    assert.equal(row.amount_effect, "none", row.tab);
    assert.equal(row.status, "proposed", row.tab);
  }
});

test("python and js agree on every vector", () => {
  for (const [key, book] of Object.entries(VECTORS)) {
    const jsRows = classifyCalcRoles(book.tabs, RULES);
    const pyRows = pythonClassify(book.tabs);
    assert.deepEqual(jsRows, pyRows, key);
    assert.deepEqual(jsRows, book.expect, key);
  }
});

test("quoted unquoted escaped indirect and external refs", () => {
  const names = ["보스 참여 기록", "John's Tab", "Sheet1", "내판가표"];
  const quoted = extractFormulaRefs("SUM('보스 참여 기록'!B:B,'내판가표'!C:C)", names, "3주차 정산내역");
  assert.deepEqual(quoted.refs, ["보스 참여 기록", "내판가표"]);

  const unquoted = extractFormulaRefs("Sheet1!A1+내판가표!C1", names, "other");
  assert.ok(unquoted.refs.includes("Sheet1"));
  assert.ok(unquoted.refs.includes("내판가표"));

  const escaped = extractFormulaRefs("'John''s Tab'!A1:B9", names, "other");
  assert.deepEqual(escaped.refs, ["John's Tab"]);

  const missing = extractFormulaRefs("'없는탭'!A1", names, "other");
  assert.deepEqual(missing.refs, []);

  const indirect = extractFormulaRefs('INDIRECT("시트1!A1")', ["시트1"], "other");
  assert.ok(indirect.flags.includes("indirect"));
  assert.deepEqual(indirect.refs, []);

  const external = extractFormulaRefs("=[Other.xlsx]Sheet1!A1", names, "외부참조");
  assert.ok(external.flags.includes("external_ref"));
  assert.deepEqual(external.refs, []);
});

test("buildCalcGraph records edges flags and cell counts", () => {
  const graph = buildCalcGraph(VECTORS.synthetic_guild.tabs);
  assert.ok(graph.edges.some((edge) => edge.from === "3주차 정산내역" && edge.to === "보스 참여 기록"));
  assert.ok(graph.edges.some((edge) => edge.from === "3주차 정산내역" && edge.to === "내판가표"));
  assert.ok(graph.edges.some((edge) => edge.from === "3주차 정산내역" && edge.to === "메모장"));
  assert.ok(!graph.edges.some((edge) => edge.to === "외부참조" || edge.from === "외부참조"));
  assert.ok(graph.perTab["외부참조"].flags.includes("external_ref"));
  assert.equal(graph.perTab["보스 참여 기록"].formula_cells, 0);
  assert.equal(graph.perTab["3주차 정산내역"].formula_cells, 2);
});

test("73 real structure tabs match expected roles and areas", () => {
  let matched = 0;
  assert.equal(REAL_EXPECTED.tabs.length, 73);
  for (const book of REAL_STRUCTURE.workbooks) {
    const rows = classifyCalcRolesFromStructure({ tabs: book.tabs, edges: book.edges }, RULES);
    const expected = REAL_EXPECTED.tabs.filter((row) => row.game === book.game);
    assert.equal(rows.length, expected.length, book.game);
    const got = byTab(rows);
    for (const item of expected) {
      const row = got[item.name];
      assert.ok(row, item.name);
      assert.equal(row.calc_role, item.calc_role, item.name);
      assert.equal(row.area, item.area, item.name);
      assert.equal(row.bank_tab, item.bank_tab, item.name);
      assert.deepEqual(row.flags, item.flags, item.name);
      assert.equal(row.amount_effect, "none", item.name);
      assert.equal(row.status, "proposed", item.name);
      matched += 1;
    }
  }
  assert.equal(matched, 73);
});

test("python and js agree on all 73 real tabs", () => {
  for (const book of REAL_STRUCTURE.workbooks) {
    const structure = { tabs: book.tabs, edges: book.edges };
    const jsRows = classifyCalcRolesFromStructure(structure, RULES);
    const pyRows = pythonClassifyStructure(structure);
    assert.deepEqual(jsRows, pyRows, book.game);
  }
});

test("exceljs synthetic workbook round-trip keeps calc roles", async () => {
  const book = VECTORS.synthetic_guild;
  const buffer = await workbookFromTabs(book.tabs);
  const parsed = await parseWorkbook(buffer);
  const rows = classifyCalcRoles(parsed, RULES);
  const got = byTab(rows);
  for (const expected of book.expect) {
    const row = got[expected.tab];
    assert.ok(row, expected.tab);
    assert.equal(row.calc_role, expected.calc_role, expected.tab);
    assert.equal(row.area, expected.area, expected.tab);
    assert.equal(row.bank_tab, expected.bank_tab, expected.tab);
    assert.deepEqual(row.feeds, expected.feeds, expected.tab);
    assert.deepEqual(row.fed_by, expected.fed_by, expected.tab);
    assert.deepEqual(row.flags, expected.flags, expected.tab);
    assert.equal(row.amount_effect, "none", expected.tab);
    assert.notEqual(row.calc_role === "result" ? row.bank_tab : "ok", "ledger");
  }
});
