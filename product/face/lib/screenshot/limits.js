export const MAX_IMAGES = 3;
export const MAX_BYTES = 5 * 1024 * 1024;
export const MAX_SIDE = 4096;
export const MAX_PIXELS = 16_000_000;
export const ALLOWED_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);
export const SCREENSHOT_MODEL = "claude-haiku-5-5";

export class UploadRejected extends Error {
  constructor(code, message) {
    super(message || code);
    this.name = "UploadRejected";
    this.code = code;
  }
}

export const SCREENSHOT_BACKENDS = new Set(["claude_cli", "anthropic_api", "job_server", "fake", "off"]);

export function screenshotBackend(env = process.env) {
  const forced = env.GUILDOPS_SCREENSHOT_BACKEND;
  // "off": screenshot reading disabled. No model call.
  if (SCREENSHOT_BACKENDS.has(forced)) return forced;
  // On Vercel the model key lives in the job server (D90/D92, 2026-12-02): the face sends the image there.
  if (env.VERCEL && env.GUILDOPS_JOB_URL) return "job_server";
  if (env.VERCEL) return "anthropic_api";
  return "claude_cli";
}

function asBytes(buffer) {
  if (buffer instanceof Uint8Array) return buffer;
  return new Uint8Array(buffer || []);
}

function readU16BE(bytes, offset) {
  return (bytes[offset] << 8) | bytes[offset + 1];
}

function readU32BE(bytes, offset) {
  return (
    ((bytes[offset] << 24) | (bytes[offset + 1] << 16) | (bytes[offset + 2] << 8) | bytes[offset + 3]) >>>
    0
  );
}

export function sniffMediaType(bytes) {
  const buf = asBytes(bytes);
  if (buf.length >= 4 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) {
    return "image/png";
  }
  if (buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) {
    return "image/jpeg";
  }
  if (
    buf.length >= 12 &&
    buf[0] === 0x52 &&
    buf[1] === 0x49 &&
    buf[2] === 0x46 &&
    buf[3] === 0x46 &&
    buf[8] === 0x57 &&
    buf[9] === 0x45 &&
    buf[10] === 0x42 &&
    buf[11] === 0x50
  ) {
    return "image/webp";
  }
  return null;
}

function pngSize(bytes) {
  if (bytes.length < 24) return null;
  return { width: readU32BE(bytes, 16), height: readU32BE(bytes, 20) };
}

function jpegSize(bytes) {
  let i = 2;
  while (i + 8 < bytes.length) {
    if (bytes[i] !== 0xff) return null;
    const marker = bytes[i + 1];
    if (marker === 0xd8 || marker === 0xd9 || (marker >= 0xd0 && marker <= 0xd7)) {
      i += 2;
      continue;
    }
    if (marker === 0x01) {
      i += 2;
      continue;
    }
    const len = readU16BE(bytes, i + 2);
    if (
      (marker >= 0xc0 && marker <= 0xc3) ||
      (marker >= 0xc5 && marker <= 0xc7) ||
      (marker >= 0xc9 && marker <= 0xcb) ||
      (marker >= 0xcd && marker <= 0xcf)
    ) {
      return { height: readU16BE(bytes, i + 5), width: readU16BE(bytes, i + 7) };
    }
    i += 2 + len;
  }
  return null;
}

function webpSize(bytes) {
  if (bytes.length < 30) return null;
  const tag = String.fromCharCode(bytes[12], bytes[13], bytes[14], bytes[15]);
  if (tag === "VP8X") {
    const width = 1 + (bytes[24] | (bytes[25] << 8) | (bytes[26] << 16));
    const height = 1 + (bytes[27] | (bytes[28] << 8) | (bytes[29] << 16));
    return { width, height };
  }
  if (tag === "VP8 ") {
    const width = bytes[26] | ((bytes[27] & 0x3f) << 8);
    const height = bytes[28] | ((bytes[29] & 0x3f) << 8);
    return { width, height };
  }
  if (tag === "VP8L") {
    const bits = bytes[21] | (bytes[22] << 8) | (bytes[23] << 16) | (bytes[24] << 24);
    return { width: (bits & 0x3fff) + 1, height: ((bits >> 14) & 0x3fff) + 1 };
  }
  return null;
}

export function imageSizeFromHeader(bytes, mediaType) {
  const buf = asBytes(bytes);
  if (mediaType === "image/png") return pngSize(buf);
  if (mediaType === "image/jpeg") return jpegSize(buf);
  if (mediaType === "image/webp") return webpSize(buf);
  return null;
}

export function pngHeader({ width, height }) {
  const buf = Buffer.alloc(33);
  buf[0] = 0x89;
  buf[1] = 0x50;
  buf[2] = 0x4e;
  buf[3] = 0x47;
  buf[4] = 0x0d;
  buf[5] = 0x0a;
  buf[6] = 0x1a;
  buf[7] = 0x0a;
  buf.writeUInt32BE(13, 8);
  buf.write("IHDR", 12);
  buf.writeUInt32BE(width >>> 0, 16);
  buf.writeUInt32BE(height >>> 0, 20);
  buf[24] = 8;
  buf[25] = 2;
  return buf;
}

export function jpegHeader({ width, height }) {
  const buf = Buffer.alloc(20);
  buf[0] = 0xff;
  buf[1] = 0xd8;
  buf[2] = 0xff;
  buf[3] = 0xc0;
  buf.writeUInt16BE(11, 4);
  buf[6] = 8;
  buf.writeUInt16BE(height, 7);
  buf.writeUInt16BE(width, 9);
  buf[11] = 1;
  buf[12] = 1;
  buf[13] = 0x11;
  buf[14] = 0;
  buf[15] = 0xff;
  buf[16] = 0xd9;
  return buf;
}

export function sniffImage(bytes) {
  if (!bytes || !bytes.length) {
    throw new UploadRejected("image_empty", "사진을 올려 주세요");
  }
  if (bytes.length > MAX_BYTES) {
    throw new UploadRejected("image_too_large", "사진이 너무 커요");
  }
  const mediaType = sniffMediaType(bytes);
  if (!mediaType) {
    throw new UploadRejected("media_type_refused", "이 파일은 사진이 아니에요");
  }
  const dim = imageSizeFromHeader(bytes, mediaType);
  if (!dim || !dim.width || !dim.height) {
    throw new UploadRejected("media_type_refused", "이 파일은 사진이 아니에요");
  }
  if (dim.width > MAX_SIDE || dim.height > MAX_SIDE || dim.width * dim.height > MAX_PIXELS) {
    throw new UploadRejected("image_dimensions_refused", "사진이 너무 커요");
  }
  return { mediaType, width: dim.width, height: dim.height };
}

export function assertUpload({ bytes, count }) {
  if (count > MAX_IMAGES) {
    throw new UploadRejected("too_many_images", "사진은 한 번에 세 장까지예요");
  }
  return sniffImage(bytes);
}

export function isBlobLike(value) {
  return Boolean(value && typeof value === "object" && typeof value.arrayBuffer === "function");
}

export async function filesFromForm(form) {
  const raw = [...form.getAll("image"), ...form.getAll("images")].filter(isBlobLike);
  const files = [];
  for (const file of raw) {
    const size = Number(file.size) || 0;
    if (size <= 0) continue;
    const bytes = Buffer.from(await file.arrayBuffer());
    const sniffed = sniffImage(bytes);
    files.push({
      bytes,
      mediaType: sniffed.mediaType,
      filename: String(file.name || "image"),
    });
  }
  if (files.length > MAX_IMAGES) {
    throw new UploadRejected("too_many_images", "사진은 한 번에 세 장까지예요");
  }
  return files;
}
