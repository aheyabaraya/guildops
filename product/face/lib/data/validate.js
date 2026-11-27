import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const SCHEMA_URL = new URL("../contract/face_read.schema.json", import.meta.url);

let validator = null;

function shouldValidate() {
  if (process.env.GUILDOPS_FACE_VALIDATE === "0") return false;
  if (process.env.GUILDOPS_FACE_VALIDATE === "1") return true;
  return process.env.NODE_ENV !== "production";
}

async function loadValidator() {
  if (validator) return validator;
  const Ajv = (await import("ajv")).default;
  const addFormats = (await import("ajv-formats")).default;
  const ajv = new Ajv({ allErrors: true, strict: false });
  addFormats(ajv);
  const schema = JSON.parse(readFileSync(fileURLToPath(SCHEMA_URL), "utf8"));
  validator = ajv.compile(schema);
  return validator;
}

export async function validateFaceRead(payload) {
  if (!shouldValidate()) return payload;
  const check = await loadValidator();
  if (check(payload)) return payload;
  const err = new Error("face_read_contract_mismatch");
  err.code = "face_read_contract_mismatch";
  err.errors = check.errors;
  throw err;
}
