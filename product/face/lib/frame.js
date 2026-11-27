import { spawnSync } from "node:child_process";
import path from "node:path";

export function loadFrame(guild) {
  const root = path.resolve(process.cwd(), "../..");
  const result = spawnSync(process.env.PYTHON || "python3", ["-m", "product.service.frame_view", guild], {
    cwd: root,
    encoding: "utf8",
    timeout: 20000,
    env: process.env,
  });
  const text = result.stdout || "";
  const line = text.trim().split("\n").pop();
  if (!line) return null;
  try {
    return JSON.parse(line);
  } catch {
    return null;
  }
}
