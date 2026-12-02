// D110 (P1-1): the 「할 일」 badge. One number for what this role can act on now, from reads the screens already use
// (operator_inbox_read, face_read's pending runs, the sheet candidates). A read that failed is `null`, and the badge
// then shows nothing rather than a 0 that is not true.

const list = (value) => (Array.isArray(value) ? value : []);

function approvableRun(run) {
  if (!run) return false;
  if (run.status && run.status !== "draft") return false; // calculated/approved runs are done
  if (run.rosterStatus === "draft") return false; // the roster is not confirmed yet: nothing to approve
  return !(run.createdByMe || run.createdBy === "me"); // D16: the author's own draft is someone else's to approve
}

export function todoCount(role, { inbox = null, pendingRuns = null, candidates = null } = {}) {
  if (role === "operator") {
    if (!inbox) return null;
    return (
      list(inbox.withdrawals_open).length +
      list(inbox.deliveries_open).length +
      list(inbox.auctions_to_close).length +
      list(candidates).length
    );
  }
  if (role === "approver") {
    const runs = list(pendingRuns).filter(approvableRun).length;
    if (!inbox) return pendingRuns ? runs : null;
    return (
      runs +
      list(inbox.withdrawals_unconfirmed).filter((row) => !row.processed_by_me).length +
      list(inbox.deliveries_done).filter((row) => !row.confirmed && !row.delivered_by_me).length +
      list(inbox.opening_batches).length
    );
  }
  return null; // members have no 할 일
}

export function badgeText(count) {
  if (typeof count !== "number" || !Number.isFinite(count) || count <= 0) return "";
  return count > 99 ? "99+" : String(count);
}
