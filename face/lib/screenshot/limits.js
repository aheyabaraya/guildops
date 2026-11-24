export const MAX_IMAGES = 3;
export const MAX_BYTES = 5 * 1024 * 1024;
export const ALLOWED_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);
export const SCREENSHOT_MODEL = "claude-haiku-5-5";

export class UploadRejected extends Error {
  constructor(code, message) {
    super(message || code);
    this.name = "UploadRejected";
    this.code = code;
  }
}

export function screenshotBackend() {
  const forced = process.env.GUILDOPS_SCREENSHOT_BACKEND;
  // "off": screenshot reading disabled (e.g. on Vercel until API credits exist). No model call.
  if (forced === "claude_cli" || forced === "anthropic_api" || forced === "fake" || forced === "off") return forced;
  if (process.env.VERCEL) return "anthropic_api";
  return "claude_cli";
}

export function assertUpload({ bytes, mediaType, count }) {
  if (count > MAX_IMAGES) {
    throw new UploadRejected("too_many_images", "사진은 한 번에 세 장까지예요");
  }
  if (!ALLOWED_TYPES.has(mediaType)) {
    throw new UploadRejected("media_type_refused", "이 파일은 사진이 아니에요");
  }
  if (!bytes || !bytes.length) {
    throw new UploadRejected("image_empty", "사진을 올려 주세요");
  }
  if (bytes.length > MAX_BYTES) {
    throw new UploadRejected("image_too_large", "사진이 너무 커요");
  }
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
    files.push({
      bytes,
      mediaType: String(file.type || ""),
      filename: String(file.name || "image"),
    });
  }
  if (files.length > MAX_IMAGES) {
    throw new UploadRejected("too_many_images", "사진은 한 번에 세 장까지예요");
  }
  for (const file of files) {
    assertUpload({ bytes: file.bytes, mediaType: file.mediaType, count: files.length });
  }
  return files;
}
