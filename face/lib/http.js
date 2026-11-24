import { NextResponse } from "next/server";

import { resolveWriteAccess } from "./data/access.js";
import { sameOrigin } from "./data/csrf.js";
import { COOKIE, sessionCookieOptions } from "./data/session.js";

function page(status, body) {
  const html = `<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GuildOps</title>
<style>
  html,body{margin:0;overflow-x:hidden;max-width:100%}
  main{max-width:100%;padding:24px 16px;box-sizing:border-box}
  .invite-link{overflow-wrap:anywhere;word-break:break-all}
</style>
</head>
<body>${body}</body>
</html>`;
  return new Response(html, {
    status,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
}

export function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function deniedResponse(message) {
  const text = message || "이 세션은 이 작업을 할 수 없어요.";
  return page(403, `<main class="denied" id="denied"><p>${escapeHtml(text)}</p></main>`);
}

export function unauthorizedResponse() {
  return page(
    401,
    `<main class="logged-out" id="logged-out">
      <h1>세션이 없어요</h1>
      <p>총무가 보낸 링크로 들어와요. 데모 길드는 로그인 없이 볼 수 있어요.</p>
      <p><a href="/">입장으로 돌아가요</a></p>
    </main>`,
  );
}

export function inviteCreatedResponse(link) {
  return page(
    200,
    `<main class="invite-card" id="invite-card">
      <h1>초대 링크를 만들었어요</h1>
      <p>이 화면에서만 한 번 보여 줘요. 주소창에 다시 남기지 마세요.</p>
      <p class="invite-link" id="invite-link">${escapeHtml(link)}</p>
    </main>`,
  );
}

export function csrfRejected() {
  return deniedResponse("이 요청은 같은 화면에서만 보낼 수 있어요.");
}

export function attachSessionCookie(response, token) {
  response.cookies.set(COOKIE, token, sessionCookieOptions());
  return response;
}

export function clearSessionCookie(response) {
  response.cookies.set(COOKIE, "", { ...sessionCookieOptions(), maxAge: 0 });
  return response;
}

export function cookieValue(request) {
  return request.cookies.get(COOKIE)?.value || "";
}

export function requireSameOrigin(request) {
  return sameOrigin(request);
}

export async function readForm(request) {
  const form = await request.formData();
  const get = (key) => {
    const value = form.get(key);
    return value == null ? "" : String(value);
  };
  return {
    role: get("role"),
    actor: get("actor"),
    tab: get("tab"),
    area: get("area"),
    period: get("period"),
    sheet: get("sheet"),
    question: get("question"),
    event: get("event"),
    workbook_path: get("workbook_path"),
    invite_role: get("invite_role"),
    boss_name: get("boss_name"),
    sale_minor: get("sale_minor"),
    split_method: get("split_method"),
    split_pcts: get("split_pcts"),
    run_id: get("run_id"),
    kind: get("kind"),
    kind_hint: get("kind_hint"),
    participant: form.getAll("participant").map((value) => String(value)),
    row_text: form.getAll("row_text").map((value) => String(value)),
    row_name: form.getAll("row_name").map((value) => String(value)),
    row_character: form.getAll("row_character").map((value) => String(value)),
    row_grade: form.getAll("row_grade").map((value) => String(value)),
    row_category: form.getAll("row_category").map((value) => String(value)),
    row_qty: form.getAll("row_qty").map((value) => String(value)),
    row_power: form.getAll("row_power").map((value) => String(value)),
    row_confidence: form.getAll("row_confidence").map((value) => String(value)),
    row_sale: form.getAll("row_sale").map((value) => String(value)),
    form,
  };
}

export async function gateWrite(request, guildId, roles) {
  if (!sameOrigin(request)) return { error: csrfRejected() };
  const fields = await readForm(request);
  const access = await resolveWriteAccess({
    guildId,
    roleHint: fields.role,
    cookieValue: cookieValue(request),
    roles,
  });
  if (!access.ok) {
    return {
      error: access.status === 401 ? unauthorizedResponse() : deniedResponse(),
      fields,
    };
  }
  return { access, fields };
}

export function redirectFace(request, guild, params) {
  const dest = new URL(`/g/${guild}`, request.url);
  for (const [key, value] of Object.entries(params)) {
    if (value) dest.searchParams.set(key, value);
  }
  return NextResponse.redirect(dest, 303);
}
