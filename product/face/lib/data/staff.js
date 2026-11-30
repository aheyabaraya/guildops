export async function extrasFromStaff(payload, { store, guild, userId = "" } = {}) {
  const extras = {};
  const staff = payload?.staff;
  if (staff) {
    extras.splitMethod = staff.split_method_default;
    extras.pendingRuns = (staff.pending_runs || []).map((run) => ({
      id: run.run_id,
      runId: run.run_id,
      run_id: run.run_id,
      contentKind: run.content_kind === "siege" ? "siege" : "boss",
      rosterStatus: run.roster_status === "draft" ? "draft" : "confirmed",
      // face_read (029): state "pending" is a draft waiting for approval, "calculated" is an approved run.
      status: run.state === "calculated" ? "approved" : "draft",
      method: run.method,
      createdBy: run.created_by_me ? "me" : "other",
      // Which record this is: without these the desk showed every draft as "침공" with no date or total (QA F2).
      boss: run.boss || "",
      date: run.date || "",
      totalMinor: run.total_minor,
      remainderMinor: run.remainder_minor,
    }));
  }
  // The Postgres store: the staff roster and the latest draft's split (face_read does not carry the lines).
  if (staff && store?.name !== "fixture") {
    if (typeof store.listRoster === "function") extras.roster = await store.listRoster(guild, userId);
    if (typeof store.splitPreviewRead === "function") extras.splitPreview = await store.splitPreviewRead({ guildId: guild, userId });
  }
  if (store?.name === "fixture" && typeof store.getFaceState === "function") {
    const state = await store.getFaceState({ guildId: guild, userId: "", role: payload?.role });
    extras.roster = state.roster;
    extras.powerSnapshots = state.powerSnapshots;
    extras.splitPreview = state.splitPreview;
    extras.splitMethod = extras.splitMethod || state.splitMethod;
    extras.powers = state.powers;
    extras.pendingRuns = extras.pendingRuns || state.pendingRuns;
    extras.isAdmin = false;
    extras.game = state.game;
    extras.userId = state.userId;
  }
  return extras;
}
