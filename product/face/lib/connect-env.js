export function pythonConvertEnv(env = process.env) {
  const out = {};
  for (const [key, value] of Object.entries(env || {})) {
    if (value == null) continue;
    if (key === "PATH" || key === "HOME" || key === "PYTHONPATH" || key.startsWith("GUILDOPS_")) {
      out[key] = value;
    }
  }
  return out;
}

export function connectDisabled(env = process.env) {
  return Boolean(env?.VERCEL);
}
