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
import { loadFrame } from "../../../lib/frame";
import { loadBoundBlocks } from "../../../lib/binding/live";
import { cleanBlock } from "../../../lib/binding/blocks.js";
import { readSession } from "../../../lib/data/session.js";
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
    if (!["roster", "raids", "contribution", "source"].includes(tab)) tab = "roster";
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
  const extras = await extrasFromStaff(payload, { store, guild });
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
  return (
    <>
      <GuildFace
        payload={payload}
        query={{ ...query, role: payload.role }}
        view={view}
        extras={{ ...extras, bound, jobs, rerunEnabled }}
        frame={frame}
        signedIn={signedIn}
      />
      <RefusalGuard />
    </>
  );
}
