import { approvedWeights, rewardMethodDefault, runBasisLabel, basisById, runIdsOf } from "../ratio/reward.js";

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
      createdByMe: Boolean(run.created_by_me),
      authorName: run.author_name ?? run.authorName ?? null,
      author_name: run.author_name ?? run.authorName ?? null,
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
  // 043: an approved 참여·전투력 ratio is a reward method of its own, and the form starts on it. Each waiting run says
  // which method and ratio version made it (반영 대기, 계산 결과).
  if (staff && userId && typeof store?.distributionPolicyRead === "function") {
    let ratio = null;
    try {
      ratio = await store.distributionPolicyRead({ guildId: guild, userId });
    } catch {
      ratio = null; // a policy read that fails leaves the form on the guild's default method (never the weights)
    }
    extras.ratioWeights = approvedWeights(ratio);
    extras.splitMethod = rewardMethodDefault(extras.splitMethod, extras.ratioWeights);
  }
  if (staff && userId && typeof store?.runBases === "function") {
    const runs = extras.pendingRuns || [];
    const previewId = extras.splitPreview?.runId ? [{ id: extras.splitPreview.runId }] : [];
    const ids = store.name === "fixture" ? [...runs, ...previewId].map((run) => String(run.id || run.runId)) : runIdsOf([...runs, ...previewId]);
    const byId = basisById(ids.length ? await store.runBases({ guildId: guild, userId, runIds: ids }) : []);
    const labelOf = (id, method) => runBasisLabel(byId.get(String(id))) || runBasisLabel({ method });
    extras.pendingRuns = runs.map((run) => ({ ...run, basisLabel: labelOf(run.id || run.runId, run.method) }));
    if (extras.splitPreview) {
      extras.splitPreview = {
        ...extras.splitPreview,
        basisLabel: runBasisLabel(extras.splitPreview.basis) || labelOf(extras.splitPreview.runId, extras.splitPreview.method),
      };
    }
  }
  // 059: the operator's lists for the invite form's character select and 명단 › 구성원 연결. A failed read leaves the
  // form with "나중에 연결" only and hides the link panel; nothing else on the page depends on it.
  if (payload?.role === "operator" && userId && typeof store?.memberLinkRead === "function") {
    try {
      extras.memberLinks = await store.memberLinkRead({ guildId: guild, userId });
    } catch {
      extras.memberLinks = null;
    }
  }
  return extras;
}
