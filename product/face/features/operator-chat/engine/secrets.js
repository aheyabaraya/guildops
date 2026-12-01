// Workbook words the chat masks in operator text and refuses in outgoing turns (D81, D92). Two forms, one interface:
//   wordSecrets(words)   — the words themselves; local file store only (the attached workbook is on this disk)
//   hashSecrets({hashes, lengths}) — sha256 hashes and the lengths to scan; what the job-server store keeps, because the
//                          words never leave the face (Vercel has no disk to keep the workbook on)
// Each: mask(text) -> {text, masked}, leaks(text) -> number, hasToken(token) -> bool, hashes() -> [sha256 hex].
import { createHash } from "node:crypto";

export const MAX_SECRET_LENGTH = 64;

export function wordHash(word) {
  return createHash("sha256").update(String(word), "utf8").digest("hex");
}

const SENTINEL = "\u0001";
// A secret word is a word token of redact.js splitLabel (no space, punctuation or digit inside), so a match never spans one.
const BREAK_RE = /[\s()[\]{}<>/\\|@#$%^&*+=~`'",.:;!?_·ㆍ—–\-\d\u0001]/u;

export function wordSecrets(words = []) {
  const list = [...new Set((words || []).filter((w) => w && w.length >= 2))].sort((a, b) => b.length - a.length);
  const set = new Set(list);
  return {
    kind: "words",
    size: list.length,
    words: list,
    mask(text) {
      let out = String(text || "");
      let masked = 0;
      for (const secret of list) {
        if (!out.includes(secret)) continue;
        const parts = out.split(secret);
        masked += parts.length - 1;
        out = parts.join(SENTINEL);
      }
      return { text: out, masked };
    },
    leaks(text) {
      const hay = String(text || "");
      return list.filter((secret) => hay.includes(secret)).length;
    },
    hasToken(token) {
      return set.has(token);
    },
    hashes() {
      return list.map(wordHash);
    },
    lengths() {
      return [...new Set(list.map((w) => Array.from(w).length))].filter((n) => n <= MAX_SECRET_LENGTH).sort((a, b) => b - a);
    },
  };
}

export function hashSecrets({ hashes = [], lengths = [] } = {}) {
  const set = new Set((hashes || []).filter((h) => /^[0-9a-f]{64}$/.test(h)));
  const lens = [...new Set((lengths || []).map(Number).filter((n) => Number.isInteger(n) && n >= 2 && n <= MAX_SECRET_LENGTH))].sort(
    (a, b) => b - a,
  );
  // Longest match at each position, left to right, inside runs that a secret word can live in.
  function scan(text, onHit) {
    const chars = Array.from(String(text || ""));
    const out = [];
    let i = 0;
    while (i < chars.length) {
      let hit = 0;
      if (set.size && !BREAK_RE.test(chars[i])) {
        let run = i;
        while (run < chars.length && run - i < (lens[0] || 0) && !BREAK_RE.test(chars[run])) run += 1;
        for (const len of lens) {
          if (i + len > run) continue;
          if (set.has(wordHash(chars.slice(i, i + len).join("")))) {
            hit = len;
            break;
          }
        }
      }
      if (hit) {
        onHit();
        out.push(SENTINEL);
        i += hit;
      } else {
        out.push(chars[i]);
        i += 1;
      }
    }
    return out.join("");
  }
  return {
    kind: "hashes",
    size: set.size,
    mask(text) {
      let masked = 0;
      const out = scan(text, () => {
        masked += 1;
      });
      return { text: out, masked };
    },
    leaks(text) {
      let n = 0;
      scan(text, () => {
        n += 1;
      });
      return n;
    },
    hasToken(token) {
      return set.has(wordHash(token));
    },
    hashes() {
      return [...set];
    },
    lengths() {
      return lens;
    },
  };
}

export const NO_SECRETS = wordSecrets([]);

export function toSecrets(value) {
  if (!value) return NO_SECRETS;
  if (Array.isArray(value)) return wordSecrets(value);
  if (typeof value.mask === "function") return value;
  return NO_SECRETS;
}
