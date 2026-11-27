import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { classifyTabs } from "./classify.js";

const ROOT = path.resolve(fileURLToPath(new URL("../../../../", import.meta.url)));
const SHEET_MERGE = path.join(ROOT, "wiki", "sources", "docs", "SHEET_MERGE.md");

const UNKNOWN = [
  "synthetic-orphan-alpha",
  "synthetic-orphan-bravo",
  "synthetic-orphan-charlie",
  "synthetic-orphan-delta",
  "synthetic-orphan-echo",
  "synthetic-orphan-foxtrot",
  "synthetic-orphan-golf",
  "synthetic-orphan-hotel",
  "synthetic-orphan-india",
  "synthetic-orphan-juliet",
];

function areaFromMerge(note) {
  const text = note.trim();
  if (text.startsWith("메모") || text.includes("메모 또는")) return "memo";
  if (text.includes("중앙")) return "bank";
  if (text.includes("명단") || text.includes("자기 현황") || text.includes("이번 주")) return "guild";
  if (text.includes("메모")) return "memo";
  throw new Error(note);
}

function areaFromCluster(cluster) {
  const name = cluster.trim();
  if (name === "중앙") return "bank";
  if (name === "메모") return "memo";
  if (name === "자기 현황" || name === "전투력" || name === "명단 보조") return "guild";
  throw new Error(cluster);
}

function sheetMergeExpected() {
  const text = readFileSync(SHEET_MERGE, "utf8");
  const rows = [];
  let mode = "";
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line.startsWith("|")) {
      mode = "";
      continue;
    }
    const cells = line
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((part) => part.trim());
    if (cells[0] === "원본 시트" && cells[1] === "병합") {
      mode = "merge";
      continue;
    }
    if (cells[0] === "묶음" && cells[1] === "붙는 곳" && cells[2] === "시트") {
      mode = "cluster";
      continue;
    }
    if (!cells[0] || cells[0].startsWith("---")) continue;
    if (mode === "merge" && cells.length >= 2) {
      rows.push({ name: cells[0].replaceAll("`", ""), area: areaFromMerge(cells[1]) });
    } else if (mode === "cluster" && cells.length >= 3) {
      const area = areaFromCluster(cells[0]);
      for (const item of cells[2].split(",")) {
        const name = item.trim().replaceAll("`", "").trim();
        if (name) rows.push({ name, area });
      }
    }
  }
  return rows;
}

function pythonClassify(names) {
  const result = spawnSync("python3", ["ax-agent/classify_any.py", ...names], {
    cwd: ROOT,
    encoding: "utf8",
  });
  assert.equal(result.status, 0, result.stderr);
  return JSON.parse(result.stdout.trim().split("\n").at(-1));
}

test("classifyTabs keeps unknown unplaced and does not pick source", () => {
  const rows = classifyTabs(["없는 탭", "클래스별 전투력"]);
  assert.equal(rows[0].area, "unplaced");
  assert.equal(rows[0].rule_index, null);
  assert.equal(rows[0].status, "proposed");
  assert.equal(rows[0].amount_effect, "none");
  assert.notEqual(rows[0].area, "source");
  assert.equal(rows[1].area, "guild");
});

test("sheet merge names land in the document areas", () => {
  const expected = sheetMergeExpected();
  assert.ok(expected.length > 40);
  const rows = classifyTabs(expected.map((item) => item.name));
  for (const [index, item] of expected.entries()) {
    assert.equal(rows[index].tab, item.name);
    assert.equal(rows[index].area, item.area, item.name);
  }
});

test("python classify_any and js classifyTabs agree on sheet merge plus unknowns", () => {
  const expected = sheetMergeExpected();
  const names = [...expected.map((item) => item.name), ...UNKNOWN];
  const jsRows = classifyTabs(names);
  const pyRows = pythonClassify(names);
  assert.equal(jsRows.length, pyRows.length);
  for (let index = 0; index < names.length; index += 1) {
    assert.deepEqual(jsRows[index], pyRows[index], names[index]);
  }
});
