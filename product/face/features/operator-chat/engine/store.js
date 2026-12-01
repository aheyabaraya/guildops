// Local conversation store. Conversations and attached workbooks live under
// the repo's `var/operator-chat/` (gitignored, local processing input).
// Used only when no job server is configured and the face is not on Vercel (server/routes.js chatStoreKind); a deployed
// face keeps conversations in the job server (remote-store.js, D92). Each conversation has an `owner` (the session user):
// get/list/remove with another owner read nothing.
// Storage policy (C 인계 문서):
//   - operator-typed text and raw tab names are kept locally only, never in git
//   - the attached workbook is kept by sha256, deleted with its conversation
//   - model usage rows hold counts only (recordModelCall refuses content fields)
// A remote store (ax-guildops) is a later step; it must keep the same interface.
import { createHash, randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
import { mkdir, readFile, readdir, rm, writeFile, rename } from "node:fs/promises";
import path from "node:path";

const ID_RE = /^[a-f0-9-]{36}$/;
const GUILD_RE = /^[A-Za-z0-9_-]{1,64}$/;
const SHA_RE = /^[a-f0-9]{64}$/;

export function defaultChatDir() {
  if (process.env.GUILDOPS_CHAT_DIR) return process.env.GUILDOPS_CHAT_DIR;
  const cwd = process.cwd();
  const root = path.basename(cwd) === "face" ? path.dirname(cwd) : cwd;
  return path.join(root, "var", "operator-chat");
}

export function createFileStore(dir = defaultChatDir()) {
  const convDir = path.join(dir, "conversations");
  const uploadDir = path.join(dir, "uploads");

  function convPath(guild, id) {
    if (!GUILD_RE.test(guild) || !ID_RE.test(id)) throw new Error("conversation_id_invalid");
    return path.join(convDir, guild, `${id}.json`);
  }

  async function writeAtomic(file, text) {
    await mkdir(path.dirname(file), { recursive: true });
    const tmp = `${file}.${process.pid}.${Date.now()}.tmp`;
    await writeFile(tmp, text, "utf8");
    await rename(tmp, file);
  }

  const mine = (conv, owner) => (conv.owner ?? null) === (owner ?? null);

  return {
    dir,
    kind: "file",
    keepsUploads: true,
    async create(guild, { kind = "sheet", title, owner = null } = {}) {
      const now = new Date().toISOString();
      const conv = {
        id: randomUUID(),
        guild,
        owner,
        kind,
        title: title || (kind === "new_game" ? "시트 없이 시작" : "새 시트 작업"),
        created_at: now,
        updated_at: now,
        attachments: [],
        structure: null,
        run: null,
        items: [],
        issues: [],
        review: [],
        confirmed: null,
        messages: [],
      };
      await writeAtomic(convPath(guild, conv.id), JSON.stringify(conv));
      return conv;
    },
    async get(guild, id, owner = null) {
      const file = convPath(guild, id);
      if (!existsSync(file)) return null;
      const conv = JSON.parse(await readFile(file, "utf8"));
      return conv.guild === guild && mine(conv, owner) ? conv : null;
    },
    async save(conv) {
      conv.updated_at = new Date().toISOString();
      await writeAtomic(convPath(conv.guild, conv.id), JSON.stringify(conv));
      return conv;
    },
    async list(guild, owner = null) {
      if (!GUILD_RE.test(guild)) return [];
      const folder = path.join(convDir, guild);
      if (!existsSync(folder)) return [];
      const out = [];
      for (const name of await readdir(folder)) {
        if (!name.endsWith(".json")) continue;
        try {
          const conv = JSON.parse(await readFile(path.join(folder, name), "utf8"));
          if (!mine(conv, owner)) continue;
          out.push({
            id: conv.id,
            title: conv.title,
            kind: conv.kind,
            updated_at: conv.updated_at,
            confirmed: Boolean(conv.confirmed),
            unresolved: (conv.items || []).filter((i) => i.status === "unresolved").length,
          });
        } catch {
          /* skip unreadable */
        }
      }
      return out.sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)));
    },
    async remove(guild, id, owner = null) {
      const conv = await this.get(guild, id, owner);
      if (!conv) return false;
      for (const att of conv.attachments || []) await this.removeUpload(id, att.sha256);
      await rm(convPath(guild, id), { force: true });
      return true;
    },
    // Uploads are per conversation so deleting one conversation never removes another's file.
    async saveUpload(convId, buffer) {
      if (!ID_RE.test(convId)) throw new Error("conversation_id_invalid");
      const sha256 = createHash("sha256").update(buffer).digest("hex");
      const file = path.join(uploadDir, `${convId}.${sha256}.xlsx`);
      if (!existsSync(file)) await writeAtomic(file, buffer);
      return { sha256, ref: file };
    },
    async readUpload(convId, sha256) {
      if (!ID_RE.test(convId) || !SHA_RE.test(sha256)) throw new Error("upload_ref_invalid");
      return readFile(path.join(uploadDir, `${convId}.${sha256}.xlsx`));
    },
    async removeUpload(convId, sha256) {
      if (!ID_RE.test(convId) || !SHA_RE.test(sha256)) return;
      await rm(path.join(uploadDir, `${convId}.${sha256}.xlsx`), { force: true });
    },
  };
}
