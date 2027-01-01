// Role-assistant boundary. Static JSON import so the bundler builds it in (Vercel tracing root is the repo).
import boundary from "../../../../ax-agent/feature-context/features/role-assistant/boundary.json" with { type: "json" };

export const ROLE_PACK = boundary;

export function roleBoundary(role) {
  return ROLE_PACK.roles?.[role] || null;
}

export function roleMaxUserChars(role) {
  return Number(roleBoundary(role)?.max_user_chars) || 300;
}
