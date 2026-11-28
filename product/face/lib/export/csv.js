// CSV for the platform's downloads (B5). Pure. RFC 4180 quoting, UTF-8 BOM for Excel,
// CRLF line ends, and formula neutralizing: a text cell starting with = + - @ tab or CR gets a leading '.
const FORMULA_START = /^[=+\-@\t\r]/;

export function neutralize(text) {
  const value = text == null ? "" : String(text);
  return FORMULA_START.test(value) ? `'${value}` : value;
}

function quote(cell) {
  const value = String(cell);
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

// num columns hold whole numbers only (a withdrawal stays negative, not quoted). Anything else is blank.
export function numberCell(value) {
  const n = typeof value === "bigint" ? Number(value) : Number(value);
  return Number.isInteger(n) && String(value).trim() !== "" ? String(n) : "";
}

export function toCsv(columns, rows) {
  const header = columns.map((column) => quote(column.label)).join(",");
  const body = rows.map((row) =>
    columns
      .map((column) => {
        const raw = row[column.key];
        if (column.type === "num") return quote(numberCell(raw));
        return quote(neutralize(raw));
      })
      .join(","),
  );
  return `﻿${[header, ...body].join("\r\n")}\r\n`;
}

// guildops-<guild>-<kind>-<YYYYMMDD>.csv, ASCII only.
export function csvFilename(guild, kind, date = new Date()) {
  const safeGuild = String(guild || "guild").replace(/[^a-z0-9-]/gi, "").slice(0, 40) || "guild";
  const stamp = `${date.getUTCFullYear()}${String(date.getUTCMonth() + 1).padStart(2, "0")}${String(date.getUTCDate()).padStart(2, "0")}`;
  return `guildops-${safeGuild}-${kind}-${stamp}.csv`;
}
