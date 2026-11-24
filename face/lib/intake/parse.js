import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 512 * 1024;

function loadExcelJS() {
  const spec = ["excel", "js"].join("");
  const pkgs = [
    path.join(process.cwd(), "package.json"),
    path.join(process.cwd(), "face", "package.json"),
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

function usedBounds(worksheet) {
  let maxRow = 0;
  let maxCol = 0;
  worksheet.eachRow({ includeEmpty: false }, (row, rowNumber) => {
    maxRow = Math.max(maxRow, rowNumber);
    row.eachCell({ includeEmpty: false }, (_cell, colNumber) => {
      maxCol = Math.max(maxCol, colNumber);
    });
  });
  return { maxRow, maxCol };
}

function rowsOf(worksheet) {
  const { maxRow, maxCol } = usedBounds(worksheet);
  if (!maxRow || !maxCol) return [];
  const rows = [];
  for (let r = 1; r <= maxRow; r += 1) {
    const row = [];
    for (let c = 1; c <= maxCol; c += 1) {
      row.push(asCell(worksheet.getCell(r, c)));
    }
    rows.push(row);
  }
  return rows;
}

export function tabHash(name, rows) {
  const canonical = JSON.stringify({ name, rows });
  return createHash("sha256").update(canonical).digest();
}

export async function parseWorkbook(buffer) {
  const ExcelJS = loadExcelJS();
  const workbook = new ExcelJS.Workbook();
  await workbook.xlsx.load(buffer);
  const tabs = [];
  workbook.eachSheet((worksheet) => {
    const name = worksheet.name || "";
    const rows = rowsOf(worksheet);
    tabs.push({
      name,
      rows,
      hash: tabHash(name, rows),
    });
  });
  return tabs;
}

export function workbookHash(buffer) {
  return createHash("sha256").update(Buffer.from(buffer)).digest();
}
