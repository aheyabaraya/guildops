import { cookies } from "next/headers";
import { notFound, unauthorized } from "next/navigation";
import { after } from "next/server";

import { GuildFace } from "../../../features/shell/view";
import { RefusalGuard } from "../../../features/shell/RefusalGuard";
import { getStore } from "../../../lib/data";
import { sessionCookieName } from "../../../lib/data/session";
import { faceRead } from "../../../lib/data/read";
import { extrasFromStaff } from "../../../lib/data/staff";
import { enterFaceTiming } from "../../../lib/data/timing";
import { one } from "../../../lib/fixture";
import { applySheetDefault } from "../../../lib/ratio/work-server";
import { runIdsOf, withRunBasis } from "../../../lib/ratio/reward.js";
import { loadHomeBasis, withHomeBasis } from "../../../features/home/basis.js";
import { unmatchedPowerRows, withRosterPower } from "../../../lib/roster-power.js";
import { powerCellsOf } from "../../../features/guild/sheet-grid.js";
import { loadFrame } from "../../../lib/frame";
import { loadBoundBlocks } from "../../../lib/binding/live";
import { cleanBlock, cleanMemberScope } from "../../../lib/binding/blocks.js";
import { allowDevRoleOverride, readSession } from "../../../lib/data/session.js";
import { dbJobView, isJobId, jobListView } from "../../../lib/jobs/db-view";
import { loadJobView } from "../../../lib/jobs/live";
import { syntheticJob } from "../../../lib/jobs/synthetic";
import { sheetLinkView } from "../../../lib/intake/sheet-link";
import { ratioAppliedOf } from "../../../lib/jobs/ratio-state";
import { jobServerConfigured, wakeJobServer } from "../../../lib/jobs/wake";
import { MAIN_AREAS, normalizePeriod, resolveView } from "../../../lib/query";
import { maybeShowcaseRef } from "../../../lib/showcase.js";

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
  const rawTab = one(query.tab);
  // UI-15: 검산 moved to 기타메모. Old bank?tab=checks (and tab=checks with no area) opens memo.
  if (rawTab === "checks" && (rawArea === "bank" || !rawArea)) {
    return { area: "memo", tab: null, period: normalizePeriod(query.period) };
  }
  const area = MAIN_AREAS.includes(rawArea) ? rawArea : "home";
  let tab = rawTab || null;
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
  // D107: the showcase guild shows a banner (synthetic data, switch role). No second guild read (plan 20b): 067's
  // check constraint keeps the showcase flag on the slug g-showcase alone, so the ref says it.
  const showcase = maybeShowcaseRef(guild) || maybeShowcaseRef(payload.guild?.slug);
  // 043: 정산 내역 says which method and ratio version made each run ("참여 60 / 전투력 40, 비율 버전 1", "엔빵").
  // The cached payload is not changed; the page gets a copy with the labels.
  let shownPayload = payload;
  // UI-15: 검산 rows stay on face_read bank/checks; staff 기타메모 gets a copy. The cached payload is unchanged.
  if (
    requested.area === "memo" &&
    (payload.role === "operator" || payload.role === "approver") &&
    payload.data?.kind === "memo"
  ) {
    try {
      const extra = await faceRead({
        cookieValue,
        guild,
        area: "bank",
        tab: "checks",
        period: requested.period,
        roleHint,
        store,
      });
      if (extra.payload?.ok && Array.isArray(extra.payload.data?.rows)) {
        shownPayload = {
          ...shownPayload,
          data: { ...shownPayload.data, checks: extra.payload.data.rows },
        };
      }
    } catch {
      // 검산 줄을 못 붙이면 검토 카드만 그린다
    }
  }
  if (requested.area === "bank" && requested.tab === "split" && Array.isArray(payload.data?.rows) && viewer?.userId && typeof store.runBases === "function") {
    const ids = runIdsOf(payload.data.rows);
    if (ids.length) {
      const bases = await store.runBases({ guildId: guild, userId: viewer.userId, runIds: ids });
      shownPayload = { ...payload, data: { ...payload.data, rows: withRunBasis(payload.data.rows, bases) } };
    }
  }
  // P0-4 (D110): 내 현황 opens each line to its calculation (budget ÷ head count, method). The parts come from reads the
  // same viewer already has; the cached home payload is not changed.
  if (requested.area === "home" && payload.data?.kind === "home") {
    const basis = await loadHomeBasis({
      read: async (area, tab) =>
        (await faceRead({ cookieValue, guild, area, tab, period: requested.period, roleHint, store })).payload,
      bases:
        viewer?.userId && typeof store.runBases === "function"
          ? (runIds) => store.runBases({ guildId: guild, userId: viewer.userId, runIds })
          : null,
    });
    shownPayload = withHomeBasis(shownPayload, basis);
  }
  // 046: 명단 says where each power came from (시트 tab!cell, 사진) and what the newest sheet left open.
  if (requested.area === "guild" && requested.tab === "roster" && Array.isArray(shownPayload.data?.rows) && viewer?.userId && typeof store.rosterPower === "function") {
    const power = await store.rosterPower({ guildId: guild, userId: viewer.userId });
    if (power) {
      shownPayload = {
        ...shownPayload,
        data: { ...shownPayload.data, rows: withRosterPower(shownPayload.data.rows, power), power_unmatched: unmatchedPowerRows(power) },
      };
    }
  }
  // 048: names read from a confirmed sheet wait on 명단 until the operator adds them (staff only; D93).
  if (requested.area === "guild" && requested.tab === "roster" && viewer?.userId && typeof store.sheetCandidates === "function") {
    const staffViewer = payload.role === "operator" || payload.role === "approver";
    const sheetCandidates = staffViewer ? await store.sheetCandidates({ guildId: guild, userId: viewer.userId }) : null;
    if (Array.isArray(sheetCandidates)) {
      shownPayload = { ...shownPayload, data: { ...(shownPayload.data || {}), sheet_candidates: sheetCandidates } };
    }
    // 053 (D97): the names the operator excluded stay out of later uploads; only the operator sees them (다시 후보로).
    if (payload.role === "operator" && typeof store.excludedSheetNames === "function") {
      const excluded = await store.excludedSheetNames({ guildId: guild, userId: viewer.userId });
      if (Array.isArray(excluded)) {
        shownPayload = { ...shownPayload, data: { ...(shownPayload.data || {}), excluded_sheet_names: excluded } };
      }
    }
  }
  // QA 2026-12-01 #5: 명단 and 내 현황 say when the newest confirmed sheet had no power column (050; staff fallback).
  let sheetPower = null;
  const powerScreen = requested.area === "home" || (requested.area === "guild" && requested.tab === "roster");
  if (powerScreen && viewer?.userId && typeof store.sheetPowerStatus === "function") {
    try {
      sheetPower = await store.sheetPowerStatus({ guildId: guild, userId: viewer.userId });
    } catch {
      sheetPower = null; // the screen still draws; it just does not say why the powers are empty
    }
  }
  const frame = maybeLoadFrame(guild, query);
  // B3: confirmed sheet results for this guild, LIVE on this Mac only (never on Vercel).
  // Postgres store: the database answers (028). Local fixture: the LIVE packet folder, on this Mac only.
  let bound = null;
  if (typeof store.bindingScreens === "function") {
    // The viewer: the session, or (fixture backend only) the dev role's synthetic user.
    const out = viewer?.userId ? await store.bindingScreens({ guildId: guild, userId: viewer.userId }) : null;
    if (out && Array.isArray(out.blocks)) {
      bound = {
        blocks: out.blocks.map(cleanBlock),
        sourceOnly: out.source_only_tabs || [],
        unplaced: Number(out.unplaced) || 0,
        memberScope: cleanMemberScope(out.member_scope),
      };
    }
  } else if (process.env.GUILDOPS_FACE_LIVE === "1" && !process.env.VERCEL) {
    bound = loadBoundBlocks({ guild, role: payload.role, characterName: payload.me?.name || "" });
  }
  // 046: 원본 보기의 장비 점수 칸 is stored as rm_character_power with its cell address, not as a calc input (D91).
  if (requested.area === "guild" && requested.tab === "source" && bound && viewer?.userId && typeof store.rosterPower === "function") {
    try {
      const power = await store.rosterPower({ guildId: guild, userId: viewer.userId });
      bound = { ...bound, powerCells: powerCellsOf(power) };
    } catch {
      // the grid still draws; empty 장비 점수 cells stay empty
    }
  }
  // B4: the newest intake run, staff only. The job server URL and token are never sent to the page.
  const staffRole = payload.role === "operator" || payload.role === "approver";
  const synthJob = process.env.GUILDOPS_FACE_BACKEND === "fixture" && ["1", "2", "3"].includes(process.env.GUILDOPS_FACE_SYNTH_JOB);
  let jobs = null;
  let jobList = null;
  let jobMissing = false;
  let ratioApplied = null;
  if (staffRole && synthJob) {
    jobs = syntheticJob(process.env.GUILDOPS_FACE_SYNTH_JOB);
  } else if (staffRole && view.area === "intake" && typeof store.ingestJobs === "function" && viewer?.userId) {
    // Postgres: the short job list (newest first) and the chosen job (?job=, default the newest) with its issues
    // (plan 23, H3). The read selects by this guild and the 027 RLS keeps it to this guild's staff.
    const wanted = one(query.job);
    const read = await store.ingestJobs({ guildId: guild, userId: viewer.userId, jobId: isJobId(wanted) ? wanted : null });
    jobs = dbJobView(read.job);
    jobList = jobListView(read.list, jobs?.job_id);
    jobMissing = Boolean(read.missing);
    // A job still queued or running gets one wake after the page is sent: a container stopped mid-run is requeued
    // and a queued job is drained without anyone uploading again. The page never waits for it.
    if (jobs?.unfinished && jobServerConfigured()) after(() => wakeJobServer());
    // The 알아 둘 것 sentence about 분배 비율 depends on whether the operator applied it yet (D95): one policy read, only
    // for a finished job that has that item. Unknown (null) when the read fails; the item then says to check 분배 비율.
    if (jobs && !jobs.unfinished && jobs.issues?.some((issue) => issue.kind === "policy_unresolved") && typeof store.distributionPolicyRead === "function") {
      try {
        ratioApplied = ratioAppliedOf(await store.distributionPolicyRead({ guildId: guild, userId: viewer.userId }));
      } catch {
        ratioApplied = null;
      }
    }
  } else if (process.env.GUILDOPS_FACE_LIVE === "1" && !process.env.VERCEL && staffRole) {
    jobs = loadJobView({ guild });
  }
  const rerunEnabled = jobServerConfigured();
  // 068 (D108): the kept Google Sheets link of 시트 넣기 (operator only): when it was last fetched, for 다시 가져오기.
  let sheetLink = null;
  if (payload.role === "operator" && view.area === "intake" && viewer?.userId && typeof store.sheetLinkRead === "function") {
    try {
      sheetLink = sheetLinkView(await store.sheetLinkRead({ guildId: guild, userId: viewer.userId }));
    } catch {
      sheetLink = null; // before 068 is applied the panel shows the link field without the kept link
    }
  }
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
  return (
    <>
      <GuildFace
        payload={shownPayload}
        query={{ ...query, role: payload.role }}
        view={view}
        extras={{ ...extras, showcase, bound, jobs, jobList, jobMissing, ratioApplied, rerunEnabled, ratio, ratioResults, sheetPower, sheetLink }}
        frame={frame}
        signedIn={signedIn}
      />
      <RefusalGuard />
    </>
  );
}
