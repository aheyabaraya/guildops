// /try/enter (D107): same-origin POST with role → a short session for that showcase user → 303 into g-showcase.
import { getStore } from "./data/store.js";
import { csrfRejected, refusalResponse, requireSameOrigin } from "./http.js";
import { SHOWCASE, SHOWCASE_REFUSALS, createShowcaseSession, showcaseCookie } from "./showcase.js";

// Where each role lands first: the screen with that role's finished results.
export const SHOWCASE_LANDING = {
  operator: `/g/${SHOWCASE}?area=guild&tab=roster`,
  approver: `/g/${SHOWCASE}?area=bank&tab=split`,
  member: `/g/${SHOWCASE}`,
};

export function showcaseRefusal(reason) {
  const entry = SHOWCASE_REFUSALS[reason] || SHOWCASE_REFUSALS.showcase_off;
  return refusalResponse(entry.status, entry.message, "/try");
}

export async function showcasePost(request, { store = getStore() } = {}) {
  if (!requireSameOrigin(request)) return csrfRejected();
  let role = "";
  try {
    const form = await request.formData();
    role = String(form.get("role") || "");
  } catch {
    role = "";
  }
  const out = await createShowcaseSession(store, { role, request });
  if (!out.ok) return showcaseRefusal(out.reason);
  const response = new Response(null, { status: 303, headers: { Location: SHOWCASE_LANDING[role] } });
  response.headers.append("Set-Cookie", showcaseCookie(out.token));
  return response;
}
