export async function extrasFromStaff(payload, { store, guild } = {}) {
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
      status: run.state === "pending" ? "approved" : "draft",
      method: run.method,
      createdBy: run.created_by_me ? "me" : "other",
    }));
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
