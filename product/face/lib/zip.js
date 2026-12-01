import { unzipSync, zipSync } from "fflate";

export const ZIP_MAX_ENTRIES = 300;
export const ZIP_MAX_ENTRY_UNCOMPRESSED = 20 * 1024 * 1024;
export const ZIP_MAX_TOTAL_UNCOMPRESSED = 60 * 1024 * 1024;
export const ZIP_MAX_RATIO = 100;

function failZip(reason) {
  const err = new Error("intake_file_rejected");
  err.code = "intake_file_rejected";
  err.reason = reason;
  return err;
}

function asBytes(buffer) {
  if (buffer instanceof Uint8Array) return buffer;
  return new Uint8Array(buffer);
}

function readU16(bytes, offset) {
  return bytes[offset] | (bytes[offset + 1] << 8);
}

function readU32(bytes, offset) {
  return (
    (bytes[offset] |
      (bytes[offset + 1] << 8) |
      (bytes[offset + 2] << 16) |
      (bytes[offset + 3] << 24)) >>>
    0
  );
}

// base: where `buffer` starts in the whole file (0 for a whole file; the tail's offset for the last pieces of a chunked
// upload, 052). The end record gives absolute offsets; a central directory that starts before `base` is not readable.
export function readZipCentralDirectory(buffer, base = 0) {
  const bytes = asBytes(buffer);
  if (bytes.length < 22) return null;
  let eocd = -1;
  const min = Math.max(0, bytes.length - 22 - 65535);
  for (let i = bytes.length - 22; i >= min; i -= 1) {
    if (bytes[i] === 0x50 && bytes[i + 1] === 0x4b && bytes[i + 2] === 0x05 && bytes[i + 3] === 0x06) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) return null;
  const entries = readU16(bytes, eocd + 10);
  const cdSize = readU32(bytes, eocd + 12);
  const cdOffset = readU32(bytes, eocd + 16) - base;
  if (cdOffset < 0 || cdOffset + cdSize > bytes.length) return null;
  const list = [];
  let cursor = cdOffset;
  for (let i = 0; i < entries; i += 1) {
    if (cursor + 46 > bytes.length) break;
    if (readU32(bytes, cursor) !== 0x02014b50) break;
    const compressedSize = readU32(bytes, cursor + 20);
    const originalSize = readU32(bytes, cursor + 24);
    const nameLen = readU16(bytes, cursor + 28);
    const extraLen = readU16(bytes, cursor + 30);
    const commentLen = readU16(bytes, cursor + 32);
    const nameStart = cursor + 46;
    const nameEnd = nameStart + nameLen;
    const name = Buffer.from(bytes.subarray(nameStart, nameEnd)).toString("utf8");
    list.push({ name, originalSize, size: compressedSize });
    cursor = nameEnd + extraLen + commentLen;
  }
  return list;
}

export function zipEntriesFromFflate(buffer) {
  const bytes = asBytes(buffer);
  const entries = [];
  unzipSync(bytes, {
    filter(file) {
      entries.push({
        name: file.name,
        originalSize: Number(file.originalSize) || 0,
        size: Number(file.size) || 0,
      });
      return false;
    },
  });
  return entries;
}

// limits: optional per-caller override (defaults above are the intake guard).
export function assertZipLimits(entries, limits = {}) {
  const maxEntries = limits.maxEntries ?? ZIP_MAX_ENTRIES;
  const maxEntry = limits.maxEntryUncompressed ?? ZIP_MAX_ENTRY_UNCOMPRESSED;
  const maxTotal = limits.maxTotalUncompressed ?? ZIP_MAX_TOTAL_UNCOMPRESSED;
  const maxRatio = limits.maxRatio ?? ZIP_MAX_RATIO;
  if (!Array.isArray(entries) || entries.length > maxEntries) {
    throw failZip("too_many_entries");
  }
  let total = 0;
  for (const entry of entries) {
    const original = Number(entry.originalSize) || 0;
    const compressed = Number(entry.size) || 0;
    if (original > maxEntry) throw failZip("entry_too_large");
    total += original;
    if (total > maxTotal) throw failZip("zip_too_large");
    if (original > 0 && compressed === 0) throw failZip("zip_ratio");
    if (compressed > 0 && original / compressed > maxRatio) throw failZip("zip_ratio");
  }
}

export function inspectZip(buffer, limits = {}) {
  const fromCd = readZipCentralDirectory(buffer);
  if (fromCd) {
    assertZipLimits(fromCd, limits);
    return fromCd;
  }
  let entries;
  try {
    entries = zipEntriesFromFflate(buffer);
  } catch {
    throw failZip("not_zip");
  }
  assertZipLimits(entries, limits);
  return entries;
}

const XLSX_HEAD_ENTRIES = [
  "[Content_Types].xml",
  "_rels/.rels",
  "xl/_rels/workbook.xml.rels",
  "xl/workbook.xml",
  "xl/sharedStrings.xml",
  "xl/styles.xml",
];

export function reorderXlsxForStream(buffer) {
  let files;
  try {
    files = unzipSync(asBytes(buffer));
  } catch {
    throw failZip("not_zip");
  }
  const ordered = {};
  for (const name of XLSX_HEAD_ENTRIES) {
    if (files[name]) ordered[name] = files[name];
  }
  for (const [name, data] of Object.entries(files)) {
    if (!(name in ordered)) ordered[name] = data;
  }
  return Buffer.from(zipSync(ordered));
}

export function craftZipWithDeclaredSize({
  name = "xl/workbook.xml",
  data = Buffer.from("tiny"),
  uncompressedSize,
} = {}) {
  const fileName = Buffer.from(name);
  const payload = Buffer.from(data);
  const compressedSize = payload.length;
  const original = Number(uncompressedSize);
  const crc = 0;

  const local = Buffer.alloc(30 + fileName.length + payload.length);
  local.writeUInt32LE(0x04034b50, 0);
  local.writeUInt16LE(20, 4);
  local.writeUInt16LE(0, 6);
  local.writeUInt16LE(0, 8);
  local.writeUInt16LE(0, 10);
  local.writeUInt16LE(0, 12);
  local.writeUInt32LE(crc, 14);
  local.writeUInt32LE(compressedSize, 18);
  local.writeUInt32LE(original, 22);
  local.writeUInt16LE(fileName.length, 26);
  local.writeUInt16LE(0, 28);
  fileName.copy(local, 30);
  payload.copy(local, 30 + fileName.length);

  const central = Buffer.alloc(46 + fileName.length);
  central.writeUInt32LE(0x02014b50, 0);
  central.writeUInt16LE(20, 4);
  central.writeUInt16LE(20, 6);
  central.writeUInt16LE(0, 8);
  central.writeUInt16LE(0, 10);
  central.writeUInt16LE(0, 12);
  central.writeUInt16LE(0, 14);
  central.writeUInt32LE(crc, 16);
  central.writeUInt32LE(compressedSize, 20);
  central.writeUInt32LE(original, 24);
  central.writeUInt16LE(fileName.length, 28);
  central.writeUInt16LE(0, 30);
  central.writeUInt16LE(0, 32);
  central.writeUInt16LE(0, 34);
  central.writeUInt16LE(0, 36);
  central.writeUInt32LE(0, 38);
  central.writeUInt32LE(0, 42);
  fileName.copy(central, 46);

  const eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0);
  eocd.writeUInt16LE(0, 4);
  eocd.writeUInt16LE(0, 6);
  eocd.writeUInt16LE(1, 8);
  eocd.writeUInt16LE(1, 10);
  eocd.writeUInt32LE(central.length, 12);
  eocd.writeUInt32LE(local.length, 16);
  eocd.writeUInt16LE(0, 20);
  return Buffer.concat([local, central, eocd]);
}
