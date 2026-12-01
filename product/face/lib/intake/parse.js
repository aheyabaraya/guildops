import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { PassThrough } from "node:stream";

import { assertZipLimits, inspectZip, readZipCentralDirectory, reorderXlsxForStream } from "../zip.js";

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 512 * 1024;
// A queued upload is read by the job server (sheet_inventory: 200MB per entry, 500MB total), not in Node, so the
// web guard only stops zip bombs. Real guild workbooks have one sheet near 57MB unzipped (QA 2026-12-01: the Zeus
// workbook was refused at 시트 넣기). Same limits as the chat's whole-workbook read (2026-11-27 min).
export const QUEUE_ZIP_LIMITS = Object.freeze({
  maxEntries: 300,
  maxEntryUncompressed: 96 * 1024 * 1024,
  maxTotalUncompressed: 192 * 1024 * 1024,
  maxRatio: 100,
});

// The check a queued upload gets before its bytes are stored. Throws like inspectZip.
export function inspectQueuedWorkbook(buffer) {
  inspectZip(buffer, QUEUE_ZIP_LIMITS);
}

// The same check for a chunked upload (052): the face only sees the last pieces, so the zip's end record and central
// directory must sit inside them. No whole-file fallback: a zip whose directory cannot be read from its end is refused.
export function inspectQueuedZipTail(tail, tailOffset) {
  const entries = readZipCentralDirectory(tail, Number(tailOffset) || 0);
  if (!entries || entries.length === 0) {
    const err = new Error("intake_file_rejected");
    err.code = "intake_file_rejected";
    err.reason = "zip_unreadable";
    throw err;
  }
  assertZipLimits(entries, QUEUE_ZIP_LIMITS);
}
export const MAX_SHEETS = 100;
export const MAX_ROWS = 5000;
export const MAX_COLS = 200;

function loadExcelJS() {
  const spec = ["excel", "js"].join("");
  const pkgs = [
    path.join(process.cwd(), "package.json"),
    path.join(process.cwd(), "product", "face", "package.json"),
  ];
  let lastErr = null;
  for (const pkg of pkgs) {
    if (!existsSync(pkg)) continue;
    try {
      const mod = createRequire(pkg)(spec);
      return mod?.default || mod;
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr || new Error("exceljs_missing");
}

export function rejectUpload({ name, size } = {}) {
  const fileName = String(name || "").toLowerCase();
  if (!fileName.endsWith(".xlsx")) return "intake_file_rejected";
  if (Number(size) > MAX_UPLOAD_BYTES) return "intake_file_rejected";
  return null;
}

function valueToString(raw) {
  if (raw == null) return null;
  if (typeof raw === "string") return raw;
  if (typeof raw === "number" || typeof raw === "boolean" || typeof raw === "bigint") {
    return String(raw);
  }
  if (raw instanceof Date) return raw.toISOString();
  if (typeof raw === "object") {
    if (Array.isArray(raw.richText)) {
      return raw.richText.map((part) => part.text || "").join("");
    }
    if (raw.text != null) return String(raw.text);
    if (raw.hyperlink && raw.text == null && raw.richText == null) {
      return String(raw.hyperlink);
    }
    if (raw.error) return String(raw.error);
    if (raw.result !== undefined) return valueToString(raw.result);
  }
  return String(raw);
}

function formulaOf(cell) {
  if (cell.formula) return String(cell.formula);
  const value = cell.value;
  if (value && typeof value === "object") {
    if (value.formula) return String(value.formula);
    if (value.sharedFormula) return String(value.sharedFormula);
  }
  return null;
}

function cachedValueOf(cell, formula) {
  if (formula) {
    if (cell.result !== undefined) return valueToString(cell.result);
    const value = cell.value;
    if (value && typeof value === "object" && "result" in value) {
      return valueToString(value.result);
    }
    return null;
  }
  return valueToString(cell.value);
}

function asCell(cell) {
  const f = formulaOf(cell);
  return { v: cachedValueOf(cell, f), f };
}

function bufferToStream(buffer) {
  const stream = new PassThrough();
  stream.end(Buffer.from(buffer));
  return stream;
}

async function drain(iterable) {
  for await (const _item of iterable) {
    /* consume so unzipper does not hang */
  }
}

function rowCells(row, maxCols = MAX_COLS) {
  const cells = [];
  let truncated = false;
  if (typeof row.eachCell === "function") {
    row.eachCell({ includeEmpty: false }, (cell, colNumber) => {
      if (colNumber > maxCols) {
        truncated = true;
        return;
      }
      while (cells.length < colNumber - 1) cells.push({ v: null, f: null });
      cells[colNumber - 1] = asCell(cell);
    });
    return { cells, truncated };
  }
  const values = Array.isArray(row.values) ? row.values : [];
  const last = values.length - 1;
  if (last > maxCols) truncated = true;
  const end = Math.min(Math.max(last, 0), maxCols);
  for (let c = 1; c <= end; c += 1) {
    cells.push(asCell({ value: values[c] }));
  }
  return { cells, truncated };
}

export function tabHash(name, rows) {
  const canonical = JSON.stringify({ name, rows });
  return createHash("sha256").update(canonical).digest();
}

// options (defaults are the intake limits): zipLimits for inspectZip, maxSheets, maxRows, maxCols.
export async function parseWorkbook(buffer, options = {}) {
  const maxSheets = options.maxSheets ?? MAX_SHEETS;
  const maxRows = options.maxRows ?? MAX_ROWS;
  const maxCols = options.maxCols ?? MAX_COLS;
  inspectZip(buffer, options.zipLimits || {});
  const ordered = reorderXlsxForStream(buffer);
  const ExcelJS = loadExcelJS();
  const reader = new ExcelJS.stream.xlsx.WorkbookReader(bufferToStream(ordered), {
    worksheets: "emit",
    sharedStrings: "cache",
    styles: "cache",
    hyperlinks: "ignore",
    entries: "ignore",
  });
  const tabs = [];
  let sheetCount = 0;
  for await (const worksheetReader of reader) {
    sheetCount += 1;
    if (sheetCount > maxSheets) {
      await drain(worksheetReader);
      continue;
    }
    const name = worksheetReader.name || "";
    const rows = [];
    let truncated = false;
    let rowCount = 0;
    for await (const row of worksheetReader) {
      rowCount += 1;
      if (rowCount > maxRows) {
        truncated = true;
        continue;
      }
      const parsed = rowCells(row, maxCols);
      if (parsed.truncated) truncated = true;
      rows.push(parsed.cells);
    }
    tabs.push({
      name,
      rows,
      hash: tabHash(name, rows),
      truncated,
    });
  }
  return tabs;
}

export function workbookHash(buffer) {
  return createHash("sha256").update(Buffer.from(buffer)).digest();
}
