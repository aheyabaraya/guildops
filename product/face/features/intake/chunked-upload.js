// 시트 넣기 in pieces (052): begin -> one request per 1 MiB piece -> finish. Client-safe (no environment access).
// The panel shows bytes sent / total from onProgress. A piece that fails on the network or with a 5xx is sent again
// (the database replaces a piece sent twice); a 4xx stops the upload with the server's answer. When the face has no
// chunked path (fixture backend, no job server) the answer is { fallback: true } and the panel posts the file whole.

export const CHUNK_RETRIES = 3;
// A file of at most one piece goes in one request (step=whole) when the caller asks for it (speed, 2026-12-01): one
// request and one transaction instead of begin, a piece and finish. Not retried: a repeat could queue the file twice.
export const ONE_REQUEST_MAX = 1024 * 1024;

function hex(buffer) {
  return Array.from(new Uint8Array(buffer), (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function sha256Hex(arrayBuffer, subtle = globalThis.crypto?.subtle) {
  if (!subtle) throw new Error("sha256_unavailable");
  return hex(await subtle.digest("SHA-256", arrayBuffer));
}

async function answer(res) {
  const text = await res.text();
  try {
    return { status: res.status, body: JSON.parse(text) };
  } catch {
    return { status: res.status, body: { ok: false, code: "intake_failed" } };
  }
}

export function uploadUrl(guild, step, extra = {}) {
  const params = new URLSearchParams({ step, ...extra });
  return `/g/${encodeURIComponent(guild)}/intake/upload?${params.toString()}`;
}

async function sendPiece(fetchImpl, url, piece, retries) {
  let last = null;
  for (let attempt = 0; attempt <= retries; attempt += 1) {
    try {
      const res = await fetchImpl(url, {
        method: "POST",
        body: piece,
        credentials: "same-origin",
        headers: { "content-type": "application/octet-stream" },
      });
      last = await answer(res);
      if (last.status < 500) return last;
    } catch {
      last = { status: 0, body: { ok: false, code: "intake_upload_network" } };
    }
  }
  return last;
}

// file: a Blob with name and size. Returns { status, body } of the last answer (finish on success), or { fallback: true }.
// oneRequestMax: files up to this size go as step=whole (0 = always in pieces).
export async function uploadInChunks({
  file,
  guild,
  role = "",
  fetchImpl = globalThis.fetch,
  digest = sha256Hex,
  onProgress = () => {},
  retries = CHUNK_RETRIES,
  oneRequestMax = 0,
}) {
  const extra = role ? { role } : {};
  const whole = await file.arrayBuffer();
  let sha256;
  try {
    sha256 = await digest(whole);
  } catch {
    return { fallback: true }; // no Web Crypto (a plain-http page other than localhost): the one-request upload
  }
  if (oneRequestMax > 0 && file.size > 0 && file.size <= oneRequestMax) {
    onProgress({ sent: 0, total: file.size });
    let out;
    try {
      out = await answer(
        await fetchImpl(uploadUrl(guild, "whole", { ...extra, name: file.name, sha256 }), {
          method: "POST",
          body: whole,
          credentials: "same-origin",
          headers: { "content-type": "application/octet-stream" },
        }),
      );
    } catch {
      return { status: 0, body: { ok: false, code: "intake_upload_network" } };
    }
    if (out.status === 409 && out.body?.code === "intake_chunks_off") return { fallback: true };
    if (!(out.status === 400 && out.body?.code === "intake_bad_step")) {
      if (out.body?.ok) onProgress({ sent: file.size, total: file.size });
      return out;
    }
    // a face without step=whole: the pieces below
  }
  const begun = await answer(
    await fetchImpl(uploadUrl(guild, "begin", extra), {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: file.name, size: file.size, sha256 }),
    }),
  );
  if (begun.status === 409 && begun.body?.code === "intake_chunks_off") return { fallback: true };
  if (!begun.body?.ok) return begun;
  const { id, chunkBytes, chunkCount } = begun.body.upload;
  let sent = 0;
  onProgress({ sent, total: file.size });
  for (let seq = 0; seq < chunkCount; seq += 1) {
    const piece = whole.slice(seq * chunkBytes, Math.min(file.size, (seq + 1) * chunkBytes));
    const out = await sendPiece(fetchImpl, uploadUrl(guild, "chunk", { ...extra, upload: id, seq: String(seq) }), piece, retries);
    if (!out.body?.ok) return out;
    sent += piece.byteLength;
    onProgress({ sent, total: file.size });
  }
  return answer(
    await fetchImpl(uploadUrl(guild, "finish", extra), {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ upload: id }),
    }),
  );
}

export function progressLabel({ sent, total }) {
  const mb = (n) => (n / (1024 * 1024)).toFixed(1);
  return `${mb(sent)} / ${mb(total)} MB`;
}
