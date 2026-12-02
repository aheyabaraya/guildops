// Static JSON import so the bundler builds the schema in (no runtime disk read off the module URL).
import schema from "../contract/face_read.schema.json" with { type: "json" };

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
  validator = ajv.compile(structuredClone(schema));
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
