import { cookies } from "next/headers";
import { notFound, unauthorized } from "next/navigation";

import { GuildFace } from "../../../features/shell/view";
import { RefusalGuard } from "../../../features/shell/RefusalGuard";
import { getStore } from "../../../lib/data";
import { sessionCookieName } from "../../../lib/data/session";
import { faceRead } from "../../../lib/data/read";
import { extrasFromStaff } from "../../../lib/data/staff";
import { enterFaceTiming } from "../../../lib/data/timing";
import { one } from "../../../lib/fixture";
import { applySheetDefault } from "../../../lib/ratio/work-server";
import { readRecordLayout } from "../../../lib/record/engine-client.js";
import { loadFrame } from "../../../lib/frame";
import { loadBoundBlocks } from "../../../lib/binding/live";
import { cleanBlock } from "../../../lib/binding/blocks.js";
import { allowDevRoleOverride, readSession } from "../../../lib/data/session.js";
import { loadJobView } from "../../../lib/jobs/live";
import { syntheticJob } from "../../../lib/jobs/synthetic";
import { MAIN_AREAS, normalizePeriod, resolveView } from "../../../lib/query";

export const dynamic = "force-dynamic";

function maybeLoadFrame(guild, query) {
  if (process.env.VERCEL) return null;
  const forced = one(query.frame) === "1";
  const live = process.env.GUILDOPS_FACE_LIVE === "1";
  if (!forced && !live) return null;
  return loadFrame(guild);
}

function contractAreaTab(query) {
  const rawArea = one(query.area);
  const area = MAIN_AREAS.includes(rawArea) ? rawArea : "home";
  let tab = one(query.tab) || null;
  if (area === "guild") {
    if (!["roster", "raids", "contribution", "ratio", "source"].includes(tab)) tab = "roster";
  } else if (area === "bank") {
    if (!["split", "sales", "ledger", "support", "checks", "warehouse"].includes(tab)) tab = "split";
  } else {
    tab = null;
  }
  return { area, tab, period: normalizePeriod(query.period) };
}

export default async function GuildPage({ params, searchParams }) {
  enterFaceTiming();
  const { guild } = await params;
  const query = await searchParams;
  const jar = await cookies();
  const cookieValue =
    jar.get(sessionCookieName())?.value ||
    jar.get("go_session")?.value ||
    jar.get("__Host-go_session")?.value ||
    "";
  const roleHint = one(query.role);
  const requested = contractAreaTab(query);
  const store = getStore();
  const { payload, signedIn } = await faceRead({
    cookieValue,
    guild,
    area: requested.area,
    tab: requested.tab,
    period: requested.period,
    roleHint,
    store,
  });
  if (!payload.ok) {
    if (payload.status === 401) unauthorized();
    notFound();
  }
  const view = resolveView(query, payload.role, null);
  let viewer = await readSession(store, cookieValue);
  if (!viewer && allowDevRoleOverride() && roleHint) viewer = await store.sessionForRole(guild, roleHint);
  const extras = await extrasFromStaff(payload, { store, guild, userId: viewer?.userId || "" });
  const frame = maybeLoadFrame(guild, query);
  // B3: confirmed sheet results for this guild, LIVE on this Mac only (never on Vercel).
  // Postgres store: the database answers (028). Local fixture: the LIVE packet folder, on this Mac only.
  let bound = null;
  if (typeof store.bindingScreens === "function") {
    const session = await readSession(store, cookieValue);
    const out = session?.userId ? await store.bindingScreens({ guildId: guild, userId: session.userId }) : null;
    if (out && Array.isArray(out.blocks)) {
      bound = { blocks: out.blocks.map(cleanBlock), sourceOnly: out.source_only_tabs || [], unplaced: Number(out.unplaced) || 0 };
    }
  } else if (process.env.GUILDOPS_FACE_LIVE === "1" && !process.env.VERCEL) {
    bound = loadBoundBlocks({ guild, role: payload.role, characterName: payload.me?.name || "" });
  }
  // B4: the newest intake run, staff only. The job server URL and token are never sent to the page.
  const staffRole = payload.role === "operator" || payload.role === "approver";
  const synthJob = process.env.GUILDOPS_FACE_BACKEND === "fixture" && process.env.GUILDOPS_FACE_SYNTH_JOB === "1";
  const jobs =
    staffRole && synthJob
      ? syntheticJob()
      : process.env.GUILDOPS_FACE_LIVE === "1" && !process.env.VERCEL && staffRole
        ? loadJobView({ guild })
        : null;
  const rerunEnabled = Boolean(process.env.GUILDOPS_JOB_URL && process.env.GUILDOPS_JOB_TOKEN);
  // Distribution ratios (B ratio): read only on the guild's ratio tab. Members get the approved version.
  let ratio = null;
  let ratioResults = [];
  if (requested.area === "guild" && requested.tab === "ratio") {
    let who = await readSession(store, cookieValue);
    // Same rule as the access helper: the dev role hint works only where the dev override is on.
    if (!who && allowDevRoleOverride() && roleHint) who = await store.sessionForRole(guild, roleHint);
    ratio = who?.userId ? await store.distributionPolicyRead({ guildId: guild, userId: who.userId }) : null;
    // The sheet default is read from the work server for staff (GET /policy), with the store's first version as fallback.
    const membership = who?.userId ? await store.membership(who.userId, guild) : null;
    const staff = membership?.role === "operator" || membership?.role === "approver";
    ratio = await applySheetDefault(ratio, guild, { staff });
    ratioResults = who?.userId && typeof store.exportRows === "function" ? await store.exportRows(guild, who.userId, "splits", "all") : [];
  }
  const budget = /^\d{1,12}$/.test(String(one(query.budget) || "")) ? one(query.budget) : "";
  // The ratio tab's nomination form: the groups whose number the sheet does not explain yet (staff only). The result of a
  // check or a request comes back in the query, so the screen shows the server's sentence after the redirect.
  let nominable = [];
  if (requested.area === "guild" && requested.tab === "ratio" && staffRole) {
    const layout = await readRecordLayout(guild);
    nominable = layout.status === "ok" ? layout.groups.filter((g) => !g.acceptsTotal && g.rate === "fixed").map((g) => ({ id: g.id, tab: g.tab, tabIndex: g.tabIndex, rateReason: g.rateReason })) : [];
  }
  const evidence = {
    status: one(query.ev) || "",
    code: one(query.ev_code) || "",
    group: one(query.ev_group) || "",
    tab: one(query.ev_tab) || "",
    total: one(query.ev_total) || "",
    dist: one(query.ev_dist) || "",
    cut: one(query.ev_cut) || "",
    key: one(query.ev_key) || "",
  };
  return (
    <>
      <GuildFace
        payload={payload}
        query={{ ...query, role: payload.role }}
        view={view}
        extras={{ ...extras, bound, jobs, rerunEnabled, ratio, ratioResults, budget, nominable, evidence }}
        frame={frame}
        signedIn={signedIn}
      />
      <RefusalGuard />
    </>
  );
}
