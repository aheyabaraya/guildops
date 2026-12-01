import assert from "node:assert/strict";
import { test } from "node:test";

import ExcelJS from "exceljs";

import { ACTOR } from "../fixture.js";
import { createFixtureStore } from "../data/fixture.js";
import { MAX_ROWS, MAX_UPLOAD_BYTES, parseWorkbook, rejectUpload, tabHash } from "./parse.js";
import { craftZipWithDeclaredSize, inspectZip } from "../zip.js";

async function syntheticBook() {
  const workbook = new ExcelJS.Workbook();
  const guild = workbook.addWorksheet("길드원 정보");
  guild.getCell("A1").value = "synthetic-delta";
  guild.getCell("A2").value = "synthetic-echo";
  guild.getCell("B1").value = 10;
  guild.getCell("C1").value = { formula: "B1*2", result: 20 };
  const unknown = workbook.addWorksheet("synthetic-orphan-tab");
  unknown.getCell("A1").value = "keep-me";
  return Buffer.from(await workbook.xlsx.writeBuffer());
}

test("csv xls and oversized uploads are rejected before parse", () => {
  assert.equal(rejectUpload({ name: "sheet.csv", size: 12 }), "intake_file_rejected");
  assert.equal(rejectUpload({ name: "sheet.xls", size: 12 }), "intake_file_rejected");
  assert.equal(rejectUpload({ name: "sheet.xlsx", size: MAX_UPLOAD_BYTES + 1 }), "intake_file_rejected");
  assert.equal(rejectUpload({ name: "sheet.xlsx", size: 12 }), null);
});

test("parseWorkbook keeps cached values and formula text", async () => {
  const tabs = await parseWorkbook(await syntheticBook());
  const guild = tabs.find((tab) => tab.name === "길드원 정보");
  assert.ok(guild);
  const formulaCell = guild.rows[0][2];
  assert.equal(formulaCell.f, "B1*2");
  assert.notEqual(formulaCell.f, "20");
  assert.equal(formulaCell.v, "20");
  assert.equal(guild.rows[0][0].v, "synthetic-delta");
  assert.equal(guild.rows[0][0].f, null);
  assert.deepEqual(guild.hash, tabHash(guild.name, guild.rows));
});

test("fixture stores parsed cells and refuses unplaced commit and silent roster", async () => {
  const store = createFixtureStore();
  const tabs = await parseWorkbook(await syntheticBook());
  const preview = await store.createIntake({
    guildId: "g-zeus",
    actorId: ACTOR.operator,
    fileName: "synthetic.xlsx",
    workbookHash: Buffer.from("ab", "hex"),
    tabs: tabs.map((tab, index) => ({
      ...tab,
      tabIndex: index,
      area: tab.name.includes("길드원") ? "guild" : "unplaced",
      proposedArea: tab.name.includes("길드원") ? "guild" : "unplaced",
    })),
  });
  assert.equal(preview.tabs[0].cells[0][2].f, "B1*2");
  assert.notEqual(preview.tabs[0].cells[0][2].f, "20");
  assert.deepEqual(preview.tabs[0].cells, tabs[0].rows);
  assert.equal(store.state.intakeCharacters.length, 0);
  assert.ok(preview.roster.some((row) => row.name === "synthetic-delta" && row.characterId == null));
  await assert.rejects(() => store.commitIntake({ intakeId: preview.id, actorId: ACTOR.operator }), {
    code: "intake_unplaced_tabs",
  });
  const decided = await store.decideRosterProposal({
    id: preview.roster.find((row) => row.name === "synthetic-delta").id,
    accept: true,
    actorId: ACTOR.operator,
  });
  assert.ok(decided.characterId);
  assert.equal(store.state.intakeCharacters.length, 1);
  await store.setIntakeArea({
    intakeId: preview.id,
    tabIndex: 1,
    area: "source",
    actorId: ACTOR.operator,
  });
  const committed = await store.commitIntake({ intakeId: preview.id, actorId: ACTOR.operator });
  assert.equal(committed.status, "committed");
});

test("zip with a 1GB declared entry is rejected before exceljs load", async () => {
  const bomb = craftZipWithDeclaredSize({ uncompressedSize: 1073741824 });
  assert.throws(
    () => inspectZip(bomb),
    (err) => err.code === "intake_file_rejected" && err.reason === "entry_too_large",
  );
  await assert.rejects(() => parseWorkbook(bomb), { code: "intake_file_rejected" });
});

test("a 6000-row sheet is stored at 5000 rows and marked truncated", async () => {
  const workbook = new ExcelJS.Workbook();
  const sheet = workbook.addWorksheet("tall");
  for (let i = 1; i <= 6000; i += 1) {
    sheet.getCell(i, 1).value = i;
  }
  const tabs = await parseWorkbook(Buffer.from(await workbook.xlsx.writeBuffer()));
  assert.equal(tabs.length, 1);
  assert.equal(tabs[0].rows.length, MAX_ROWS);
  assert.equal(tabs[0].truncated, true);
});

// QA 2026-12-01: a real guild workbook has one sheet ~57MB unzipped (6.8MB zipped). The queue path takes it;
// the in-Node fallback keeps its smaller limits, and a bomb is still refused on both.
test("a queued workbook with one 57MB sheet passes; the in-Node limits still refuse it", async () => {
  const { inspectQueuedWorkbook } = await import("./parse.js");
  const big = craftZipWithDeclaredSize({ name: "xl/worksheets/sheet22.xml", data: Buffer.alloc(700 * 1024), uncompressedSize: 57 * 1024 * 1024 });
  assert.doesNotThrow(() => inspectQueuedWorkbook(big));
  assert.throws(() => inspectZip(big), (err) => err.reason === "entry_too_large");
});

test("the queue path still refuses a 1GB declared entry and a 100x+ ratio", async () => {
  const { inspectQueuedWorkbook } = await import("./parse.js");
  assert.throws(() => inspectQueuedWorkbook(craftZipWithDeclaredSize({ uncompressedSize: 1073741824 })), (err) => err.reason === "entry_too_large");
  const ratio = craftZipWithDeclaredSize({ data: Buffer.alloc(100 * 1024), uncompressedSize: 20 * 1024 * 1024 });
  assert.throws(() => inspectQueuedWorkbook(ratio), (err) => err.reason === "zip_ratio");
});

test("a chunked upload's zip check reads the central directory from the last pieces only (052)", async () => {
  const { zipSync } = await import("fflate");
  const { inspectQueuedZipTail } = await import("./parse.js");
  const filler = new Uint8Array(3 * 1024 * 1024);
  for (let i = 0; i < filler.length; i += 1) filler[i] = (i * 2654435761) >>> 24;
  const book = Buffer.from(zipSync({ "[Content_Types].xml": new TextEncoder().encode("<Types/>"), "xl/media/a.bin": [filler, { level: 0 }] }));
  const offset = book.length - 1024 * 1024 - 17;
  assert.doesNotThrow(() => inspectQueuedZipTail(book.subarray(offset), offset));
  // a tail that starts after the central directory began cannot be read: refused, never guessed
  assert.throws(() => inspectQueuedZipTail(book.subarray(book.length - 30), book.length - 30), /intake_file_rejected/);
  // not a zip at all
  assert.throws(() => inspectQueuedZipTail(Buffer.from("not a zip"), 0), /intake_file_rejected/);
  // the zip bomb guard still holds on the tail: a 1GB declared entry
  const bomb = craftZipWithDeclaredSize({ uncompressedSize: 1024 * 1024 * 1024 });
  assert.throws(() => inspectQueuedZipTail(bomb, 0), (err) => err.code === "intake_file_rejected" && err.reason === "entry_too_large");
});
