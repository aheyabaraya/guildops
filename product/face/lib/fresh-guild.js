// Whether a guild page has anything behind it yet (QA 2026-12-01).
// "ready": a LIVE frame, confirmed sheet results, or one of the two built-in guilds.
// "fresh": nothing yet, and the viewer is staff: show the page so the first sheet can go in.
// "empty": nothing yet, and the viewer is a member: there is nothing to show.
import { ZEUS } from "./fixture.js";
import { DEMO } from "./data/fixture.js";

export function guildGate({ guild, role, live, hasBound }) {
  if (live || hasBound || guild === ZEUS || guild === DEMO) return "ready";
  return role === "operator" || role === "approver" ? "fresh" : "empty";
}
