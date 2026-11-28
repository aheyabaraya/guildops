// B1b on the face: a new reward record goes into the guild's sheet calc (the engine recalculates the
// dependent cells) and the draft amounts come back. Deterministic code only; no model here.
// Enabled only with GUILDOPS_FACE_SHEET_CALC=1. Without it, drafts keep the existing split rules.
import { spawnSync } from "node:child_process";
import path from "node:path";

import { PACKET_FOLDER } from "../binding/live.js";

export function sheetCalcOn() {
  return process.env.GUILDOPS_FACE_SHEET_CALC === "1";
}

export function pipelineDir() {
  return process.env.GUILDOPS_PIPELINE_DIR || path.resolve(process.cwd(), "../../var/ax-pipeline");
}

// The record: budget (the sale amount) and one mark per roster member (1 participant, 0 not).
// Returns {ok, lines:[{name, amount}], unresolved:[...]}. A record the layout cannot take is unresolved.
export function applySheetRecord({ guild, record, roster, actor }) {
  const folder = Object.hasOwn(PACKET_FOLDER, guild) ? PACKET_FOLDER[guild] : "";
  if (!folder) return { ok: false, reason: "unresolved", unresolved: ["no_folder"], lines: [] };
  const pipeline = pipelineDir();
  const root = path.resolve(process.cwd(), "../..");
  const result = spawnSync(
    process.env.PYTHON || "python3",
    [
      "-m",
      "product.service.record_calc",
      "apply",
      "--pipeline",
      pipeline,
      "--folder",
      folder,
      "--layout",
      path.join(pipeline, folder, "record_layout.json"),
      "--record",
      JSON.stringify(record),
      "--roster",
      JSON.stringify(roster.map((row) => row.name)),
      "--actor",
      String(actor || ""),
    ],
    { cwd: root, encoding: "utf8", timeout: 60000, env: process.env, maxBuffer: 8 * 1024 * 1024 },
  );
  const line = (result.stdout || "").trim().split("\n").pop();
  if (!line) return { ok: false, reason: "unresolved", unresolved: ["engine_failed"], lines: [] };
  try {
    return JSON.parse(line);
  } catch {
    return { ok: false, reason: "unresolved", unresolved: ["engine_failed"], lines: [] };
  }
}

// Put back what a record replaced (a rejected draft). The token is the `restore` list from applySheetRecord.
export function restoreSheetRecord({ guild, restore, actor }) {
  const folder = Object.hasOwn(PACKET_FOLDER, guild) ? PACKET_FOLDER[guild] : "";
  if (!folder || !Array.isArray(restore) || !restore.length) return { ok: false, reason: "nothing_to_restore" };
  const pipeline = pipelineDir();
  const root = path.resolve(process.cwd(), "../..");
  const result = spawnSync(
    process.env.PYTHON || "python3",
    ["-m", "product.service.record_calc", "restore", "--pipeline", pipeline, "--folder", folder, "--actor", String(actor || ""), "--restore", JSON.stringify(restore)],
    { cwd: root, encoding: "utf8", timeout: 60000, env: process.env, maxBuffer: 8 * 1024 * 1024 },
  );
  const line = (result.stdout || "").trim().split("\n").pop();
  try {
    return JSON.parse(line);
  } catch {
    return { ok: false, reason: "engine_failed" };
  }
}
