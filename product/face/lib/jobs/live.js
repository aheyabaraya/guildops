import { spawnSync } from "node:child_process";
import path from "node:path";

import { PACKET_FOLDER } from "../binding/live.js";

// LIVE only (local). Reads the newest intake run for a guild through product.service.jobs_view.
export function loadJobView({ guild }) {
  const folder = Object.hasOwn(PACKET_FOLDER, guild) ? PACKET_FOLDER[guild] : "";
  if (!folder) return null;
  const root = path.resolve(process.cwd(), "../..");
  const result = spawnSync(process.env.PYTHON || "python3", ["-m", "product.service.jobs_view", "--guild", folder], {
    cwd: root,
    encoding: "utf8",
    timeout: 30000,
    env: process.env,
    maxBuffer: 16 * 1024 * 1024,
  });
  const line = (result.stdout || "").trim().split("\n").pop();
  if (!line) return null;
  try {
    return JSON.parse(line).run || null;
  } catch {
    return null;
  }
}
