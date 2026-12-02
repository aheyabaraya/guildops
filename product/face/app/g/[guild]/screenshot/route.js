import { NextResponse } from "next/server";

import { deniedResponse, gateWrite, unauthorizedResponse } from "../../../../lib/http";
import { UploadRejected, filesFromForm } from "../../../../lib/screenshot/limits.js";
import { confirmationPage, screenshotErrorPage } from "../../../../lib/screenshot/html.js";
import { GAMES, loadGameProfile } from "../../../../lib/screenshot/profile.js";
import { readScreenshots } from "../../../../lib/screenshot/read.js";
import { SHOWCASE_REFUSALS, showcaseModelGate } from "../../../../lib/showcase.js";

export const runtime = "nodejs";
export const maxDuration = 60;

function wantsJson(request) {
  const accept = request.headers.get("accept") || "";
  const url = new URL(request.url);
  return accept.includes("application/json") || url.searchParams.get("format") === "json";
}

function errorResponse(request, message, status) {
  if (wantsJson(request)) {
    return NextResponse.json({ ok: false, error: message }, { status });
  }
  return new Response(screenshotErrorPage(message), {
    status,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
}

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const kindHint = fields.kind_hint || fields.kind || "";
  let files;
  try {
    files = await filesFromForm(fields.form);
  } catch (err) {
    if (err instanceof UploadRejected) return errorResponse(request, err.message, 400);
    throw err;
  }
  if (!files.length) return errorResponse(request, "사진을 올려 주세요", 400);

  // D107: the public showcase guild has a daily count of screenshot reads (one per press; no-op elsewhere).
  const showcase = await showcaseModelGate(access.store, { guildId: guild, session: access.session, kind: "screenshot" });
  if (showcase) return errorResponse(request, SHOWCASE_REFUSALS[showcase].message, SHOWCASE_REFUSALS[showcase].status);
  const game = GAMES.has(access.guild?.game) ? access.guild.game : "zeus";
  const roster =
    typeof access.store.listRoster === "function"
      ? await access.store.listRoster(guild, access.session?.userId)
      : access.store.state?.characters?.filter((row) => row.guildId === guild) || [];
  const rosterNames = roster.map((row) => row.name);
  let result;
  try {
    result = await readScreenshots({
      files,
      game,
      rosterNames,
      kindHint,
      store: access.store,
      guildId: guild,
      userId: access.session?.userId,
    });
  } catch (err) {
    if (err instanceof UploadRejected) return errorResponse(request, err.message, 400);
    return errorResponse(request, "사진을 읽지 못했어요", 500);
  }

  // UI-16 (D70): keep the read photos for 24 hours, after the model call. A save failure never
  // blocks the reading result; the log says only the error code, never the bytes.
  const images = [];
  if (typeof access.store.saveTempImage === "function") {
    for (const file of files.slice(0, 3)) {
      try {
        const saved = await access.store.saveTempImage({
          guildId: guild,
          actorId: access.session?.userId,
          purpose: "raid_evidence",
          mediaType: file.mediaType,
          bytes: file.bytes,
        });
        images.push({ id: saved.id, expires_at: saved.expiresAt });
      } catch (err) {
        console.warn("[images] save_failed", err?.code || "error");
      }
    }
  }

  const profile = loadGameProfile(game);
  const snapshots =
    typeof access.store.listCombatPowerSnapshots === "function"
      ? await access.store.listCombatPowerSnapshots(guild, null, access.session?.userId)
      : [];
  const payload = {
    guild,
    role: access.role,
    kind: result.kind || kindHint || "unknown",
    rows: result.rows,
    loginRequired: result.loginRequired,
    readDisabled: Boolean(result.readDisabled),
    errorKind: result.errorKind,
    profile,
    roster,
    snapshots,
    powers: {},
    period: fields.period || "7d",
    images,
  };

  if (wantsJson(request)) {
    return NextResponse.json({
      ok: true,
      kind: payload.kind,
      rows: payload.rows,
      loginRequired: payload.loginRequired,
      readDisabled: payload.readDisabled,
      errorKind: payload.errorKind,
      grades: (profile.item_grades || []).map((row) => row.name),
      categories: (profile.item_categories || []).map((row) => row.name),
      roster,
      images,
    });
  }

  return new Response(confirmationPage(payload), {
    status: 200,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
}
