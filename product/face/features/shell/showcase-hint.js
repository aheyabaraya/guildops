// Same slug as lib/showcase.js `SHOWCASE`. This file is imported by the client hint, so it cannot
// import that module (it pulls node:crypto via session.js and the production bundle fails).
export const SHOWCASE_HINT_KEY = "guildops.showcase.hint.dismissed.v1";
export const SHOWCASE_HINT_STEPS = [
  { role: "operator", mark: "①", text: "총무: 보상 등록해 보기" },
  { role: "approver", mark: "②", text: "승인자: 반영해 보기" },
  { role: "member", mark: "③", text: "구성원: 내 몫 확인" },
];

const PREFIX = "/g/g-showcase";

export function isShowcasePath(pathname) {
  const path = String(pathname || "").split("?")[0];
  return path === PREFIX || path.startsWith(`${PREFIX}/`);
}

export function hintVisible({ pathname, storage }) {
  if (!isShowcasePath(pathname)) return false;
  let stored = null;
  try {
    stored = storage?.getItem?.(SHOWCASE_HINT_KEY) ?? null;
  } catch {
    stored = null;
  }
  return stored !== "1";
}

export function dismissHint(storage) {
  try {
    storage?.setItem?.(SHOWCASE_HINT_KEY, "1");
  } catch {
    // localStorage may be blocked; the hint just stays for this visit
  }
}
