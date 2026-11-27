import { spawnSync } from "node:child_process";
import path from "node:path";

import { invalidateGuild } from "./cache.js";
import { connectDisabled, pythonConvertEnv } from "./connect-env.js";
import { gateWrite, redirectFace } from "./http.js";

const ROOT = path.resolve(process.cwd(), "../..");

function asCount(value) {
  return Number.isInteger(value) && value >= 0 ? String(value) : "0";
}

export function convertWorkbook(workbookPath, env = process.env) {
  const proc = spawnSync("python3", ["-m", "product.service.convert_local", workbookPath], {
    cwd: ROOT,
    encoding: "utf8",
    timeout: 120000,
    env: pythonConvertEnv(env),
  });
  const line = String(proc.stdout || "")
    .trim()
    .split("\n")
    .pop();
  try {
    const parsed = JSON.parse(line || "");
    if (parsed && ["missing", "unknown", "loaded", "failed"].includes(parsed.reason)) {
      return {
        reason: parsed.reason,
        loaded: asCount(parsed.loaded),
        records: asCount(parsed.records),
      };
    }
  } catch {
    /* Counts only. A bad line is a failed convert, not a page message. */
  }
  return { reason: "failed", loaded: "0", records: "0" };
}

export async function connectPost(request, context, env = process.env) {
  if (connectDisabled(env)) {
    return new Response("Not Found", { status: 404 });
  }
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const target = (fields.workbook_path || "").trim();
  if (!target) {
    return redirectFace(request, guild, {
      role: access.role,
      area: "intake",
      sheet: "off",
      notice: "sheet-closed",
    });
  }
  const result = convertWorkbook(target, env);
  if (result.reason === "loaded") {
    await invalidateGuild(guild);
    return redirectFace(request, guild, {
      role: access.role,
      notice: "converted",
      loaded: result.loaded,
      records: result.records,
    });
  }
  if (result.reason === "unknown") {
    return redirectFace(request, guild, {
      role: access.role,
      notice: "unknown-workbook",
    });
  }
  if (result.reason === "missing") {
    return redirectFace(request, guild, {
      role: access.role,
      area: "intake",
      sheet: "off",
      notice: "sheet-closed",
    });
  }
  return redirectFace(request, guild, {
    role: access.role,
    notice: "convert-failed",
  });
}
