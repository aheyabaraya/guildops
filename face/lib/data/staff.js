import { resolveGuildAccess } from "./access.js";

const STAFF_AREAS = new Set(["raid", "approve", "power"]);

export async function staffExtras({ cookieValue, guild, roleHint, area, role } = {}) {
  if (!STAFF_AREAS.has(area)) return {};
  if (role !== "operator" && role !== "approver") return {};
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint,
    cookieValue,
  });
  if (!access.ok) return {};
  if (typeof access.store.getFaceState !== "function") return {};
  return access.store.getFaceState({
    guildId: guild,
    userId: access.session?.userId,
    role: access.role,
  });
}
