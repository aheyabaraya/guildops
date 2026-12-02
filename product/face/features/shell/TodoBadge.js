import { cookies } from "next/headers";

import { getStore } from "../../lib/data";
import { allowDevRoleOverride, readSession, sessionCookieName } from "../../lib/data/session";
import { badgeText, todoCount } from "./todo-count.js";
import s from "./shell.module.css";

// The session's user for this page (the dev role hint only where the dev override is on, as in the access helper).
async function viewerId(guild, role) {
  const jar = await cookies();
  const store = getStore();
  // Same cookie names the page reads (app/g/[guild]/page.js).
  const cookieValue =
    jar.get(sessionCookieName())?.value || jar.get("go_session")?.value || jar.get("__Host-go_session")?.value || "";
  let session = await readSession(store, cookieValue);
  if (!session && allowDevRoleOverride() && role) session = await store.sessionForRole(guild, role);
  return { store, userId: session?.userId || "" };
}

async function loadCount({ guild, role, pendingRuns, candidates }) {
  try {
    const { store, userId } = await viewerId(guild, role);
    if (!userId || typeof store.operatorInbox !== "function") return todoCount(role, { pendingRuns });
    // operator_inbox_read checks the caller is staff of this guild in SQL; a member never gets here (no 할 일).
    const inbox = await store.operatorInbox(guild, userId);
    let sheet = candidates;
    if (role === "operator" && !Array.isArray(sheet) && typeof store.sheetCandidates === "function") {
      sheet = await store.sheetCandidates({ guildId: guild, userId });
    }
    return todoCount(role, { inbox, pendingRuns, candidates: sheet });
  } catch {
    return null; // no badge rather than a wrong number
  }
}

// D110: the number next to 「할 일」 (operator and approver). Nothing when there is nothing to do or the read failed.
export async function TodoBadge({ guild, role, pendingRuns = null, candidates = null, live = false }) {
  if (live) return null; // the LIVE frame has no inbox to count
  const text = badgeText(await loadCount({ guild, role, pendingRuns, candidates }));
  if (!text) return null;
  return (
    <span className={s.badge} id="todo-badge" data-todo-count={text} aria-label={`할 일 ${text}건`}>
      {text}
    </span>
  );
}
