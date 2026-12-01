import { spawnSync } from "node:child_process";
import path from "node:path";

import { cleanBlock, cleanMemberScope } from "./blocks.js";

// LIVE (local only, GUILDOPS_FACE_LIVE=1, not on Vercel): reads stream A's confirmed results
// through product.service.binding_view. The guild id must look like g-<slug>; role is one of three.
const GUILD_RE = /^g-[a-z0-9-]{1,40}$/;
const ROLES = new Set(["member", "operator", "approver"]);

// Face guild id -> stream A's packet folder (the fixture ids and the packet folders differ).
export const PACKET_FOLDER = { "g-zeus": "g-zeus", "g-lords": "g-lordsnine", "g-hit": "g-hit2" };

export function loadBoundBlocks({ guild, role, characterName = "" }) {
  const folder = Object.hasOwn(PACKET_FOLDER, guild) ? PACKET_FOLDER[guild] : "";
  if (!GUILD_RE.test(folder) || !ROLES.has(role)) return { blocks: [], sourceOnly: [], unplaced: 0 };
  const root = path.resolve(process.cwd(), "../..");
  const args = ["-m", "product.service.binding_view", "--guild", folder, "--role", role];
  if (characterName) args.push("--character-name", String(characterName));
  const result = spawnSync(process.env.PYTHON || "python3", args, {
    cwd: root,
    encoding: "utf8",
    timeout: 60000,
    env: process.env,
    maxBuffer: 64 * 1024 * 1024,
  });
  const line = (result.stdout || "").trim().split("\n").pop();
  if (!line) return { blocks: [], sourceOnly: [], unplaced: 0 };
  try {
    const out = JSON.parse(line);
    return {
      blocks: (out.blocks || []).map(cleanBlock),
      sourceOnly: out.source_only_tabs || [],
      unplaced: Number(out.unplaced) || 0,
      memberScope: cleanMemberScope(out.member_scope),
    };
  } catch {
    return { blocks: [], sourceOnly: [], unplaced: 0 };
  }
}
