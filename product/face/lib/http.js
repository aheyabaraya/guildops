import { resolveWriteAccess } from "./data/access.js";
import { noticeText } from "./fixture.js";
import { LOCATION_HEADER, SUBMIT_HEADER } from "./submit-lock.js";
import { sameOrigin } from "./data/csrf.js";
import {
  inviteCookieName,
  inviteCookieOptions,
  sessionCookieName,
  sessionCookieOptions,
} from "./data/session.js";

function serializeCookie(name, value, options = {}) {
  const parts = [`${name}=${encodeURIComponent(value)}`];
  parts.push(`Path=${options.path || "/"}`);
  if (options.maxAge != null) parts.push(`Max-Age=${options.maxAge}`);
  if (options.httpOnly) parts.push("HttpOnly");
  if (options.secure) parts.push("Secure");
  if (options.sameSite) {
    const flag = String(options.sameSite);
    parts.push(`SameSite=${flag.charAt(0).toUpperCase()}${flag.slice(1)}`);
  }
  return parts.join("; ");
}

function page(status, body) {
  const html = `<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GuildOps</title>
<style>
  :root{
    --bg:#F5F6F8;--surface:#FFFFFF;--line:#E3E6EB;--text:#1E2229;--muted:#6A717D;
    --cta:#46678F;--cta-ink:#FFFFFF;--cta-hover:#3B587A;--focus:#46678F;--r-ctl:8px;
    color-scheme:light;
  }
  @media (prefers-color-scheme:dark){
    :root{
      --bg:#15171B;--surface:#1D2026;--line:rgb(46 51 59);--text:#E6E8EC;--muted:#9AA1AC;
      --cta:#88A2C8;--cta-ink:#15171B;--cta-hover:#9BB3D4;--focus:#A8BDD8;
      color-scheme:dark;
    }
  }
  *{box-sizing:border-box}
  html,body{margin:0;overflow-x:hidden;max-width:100%;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Pretendard","Apple SD Gothic Neo",sans-serif}
  main{max-width:40em;padding:48px 16px;box-sizing:border-box}
  h1{margin:0 0 12px;font-size:24px;line-height:1.3}
  p{margin:0 0 12px;color:var(--muted);word-break:keep-all}
  .invite-link{overflow-wrap:anywhere;word-break:break-all;margin:16px 0;padding:12px;color:var(--text);background:var(--surface);border:1px solid var(--line);border-radius:var(--r-ctl)}
  .btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:8px 14px;border:0;border-radius:var(--r-ctl);background:var(--cta);color:var(--cta-ink);font:inherit;font-weight:650;cursor:pointer}
  .btn:hover{background:var(--cta-hover)}
  main a{display:inline-flex;align-items:center;min-height:44px;color:var(--cta);font-weight:650;text-decoration:none}
  main a.btn{color:var(--cta-ink)}
  :focus-visible{outline:2px solid var(--focus);outline-offset:2px}
  @media (prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}}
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

// 거절 화면은 사유 문장이 첫 <p>이고, 다음에 돌아갈 링크를 둔다(JS가 꺼져 있어도 빈 페이지가 되지 않게).
// backHref는 같은 출처의 경로만 준다.
function backLink(backHref) {
  return backHref ? `<p><a class="btn" href="${escapeHtml(backHref)}">돌아가요</a></p>` : "";
}

export function deniedResponse(message, backHref) {
  const text = message || "이 세션은 이 작업을 할 수 없어요.";
  return page(403, `<main class="denied" id="denied"><p>${escapeHtml(text)}</p>${backLink(backHref)}</main>`);
}

// The same refusal page at a chosen status (404, 409, 503). The modal reads the first <p>.
export function refusalResponse(status, message, backHref) {
  const text = message || "이 요청은 처리하지 않았어요.";
  const id = status === 404 ? "not-found-job" : status === 503 ? "unavailable" : "conflict";
  return page(status, `<main class="denied" id="${id}"><p>${escapeHtml(text)}</p>${backLink(backHref)}</main>`);
}

export function badRequestResponse(message, backHref) {
  const text = message || "요청 값을 확인해 주세요.";
  return page(400, `<main class="denied" id="bad-request"><p>${escapeHtml(text)}</p>${backLink(backHref)}</main>`);
}

export function unauthorizedResponse() {
  return page(
    401,
    `<main class="logged-out" id="logged-out">
      <h1>세션이 없어요</h1>
      <p>총무가 보낸 링크로 들어와요. 데모 길드는 로그인 없이 볼 수 있어요.</p>
      <p><a class="btn" href="/">입장으로 돌아가요</a></p>
    </main>`,
  );
}

// D110 (P0-6): the page the 명단 「초대」 sheet lands on. The link once, the one-use rule in one line, and the way back.
export function inviteCreatedResponse(link, backHref = "") {
  return page(
    200,
    `<main class="invite-card" id="invite-card">
      <h1>초대 링크를 만들었어요</h1>
      <p class="invite-link" id="invite-link">${escapeHtml(link)}</p>
      <p><button class="btn" type="button" id="invite-copy" onclick="navigator.clipboard&&navigator.clipboard.writeText(document.getElementById('invite-link').textContent).then(()=>{this.textContent='복사했어요'})">복사</button></p>
      <p>한 번만 들어올 수 있어요. 이 화면에서만 보여요.</p>
      ${backHref ? `<p><a href="${escapeHtml(backHref)}">명단으로 돌아가요</a></p>` : ""}
    </main>`,
  );
}

// D110 (P2-5): the invite landing in three short lines and one button. The POST (not this GET) uses the invite, so a
// link preview never spends it. Guild, role and character are named on the first screen after joining (WelcomeHint):
// reading them here would need a read of the invite before it is used, which no SQL function offers yet.
export function inviteConfirmPage() {
  const response = page(
    200,
    `<main class="invite-confirm" id="invite-confirm">
      <h1>길드 초대</h1>
      <p>총무가 보낸 초대예요.</p>
      <p>역할과 캐릭터는 총무가 정해 두었어요.</p>
      <p>이 링크로는 한 번만 들어올 수 있어요.</p>
      <form method="post" action="/invite">
        <button class="btn" type="submit">들어가요</button>
      </form>
    </main>`,
  );
  response.headers.set("Referrer-Policy", "no-referrer");
  return response;
}

// A refusal with nowhere to go is a dead end (QA 2026-11-30): say what to do next and offer the way back.
export const CSRF_MESSAGE =
  "이 요청은 같은 화면에서만 보낼 수 있어요. 화면을 새로고침하고 다시 눌러 주세요. 초대 링크로 들어오는 중이면 링크를 다시 열어 주세요. 그래도 안 되면 총무에게 새 링크를 받아요.";

export function csrfRejected() {
  return deniedResponse(CSRF_MESSAGE, "/");
}

export function attachSessionCookie(response, token) {
  response.headers.append(
    "Set-Cookie",
    serializeCookie(sessionCookieName(), token, sessionCookieOptions()),
  );
  return response;
}

export function clearSessionCookie(response) {
  response.headers.append(
    "Set-Cookie",
    serializeCookie(sessionCookieName(), "", { ...sessionCookieOptions(), maxAge: 0 }),
  );
  return response;
}

export function attachInviteCookie(response, token) {
  response.headers.append(
    "Set-Cookie",
    serializeCookie(inviteCookieName(), token, inviteCookieOptions()),
  );
  return response;
}

export function clearInviteCookie(response) {
  response.headers.append(
    "Set-Cookie",
    serializeCookie(inviteCookieName(), "", { ...inviteCookieOptions(), maxAge: 0 }),
  );
  return response;
}

function cookieFromHeader(request, name) {
  const header = request?.headers?.get?.("cookie") || "";
  for (const part of header.split(";")) {
    const idx = part.indexOf("=");
    if (idx < 0) continue;
    const key = part.slice(0, idx).trim();
    if (key !== name) continue;
    const raw = part.slice(idx + 1).trim();
    try {
      return decodeURIComponent(raw);
    } catch {
      return raw;
    }
  }
  return "";
}

function cookieFrom(request, names) {
  if (request?.cookies && typeof request.cookies.get === "function") {
    for (const name of names) {
      const hit = request.cookies.get(name);
      if (hit?.value) return hit.value;
    }
  }
  for (const name of names) {
    const hit = cookieFromHeader(request, name);
    if (hit) return hit;
  }
  return "";
}

export function cookieValue(request) {
  return cookieFrom(request, [sessionCookieName(), "go_session", "__Host-go_session"]);
}

export function inviteCookieValue(request) {
  return cookieFrom(request, [inviteCookieName(), "go_invite", "__Host-go_invite"]);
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
    content_kind: get("content_kind"),
    sale_minor: get("sale_minor"),
    split_method: get("split_method"),
    group: get("group"),
    split_pcts: get("split_pcts"),
    run_id: get("run_id"),
    action: get("action"),
    event_id: get("event_id"),
    candidate_id: get("candidate_id"),
    candidate_name: get("candidate_name"),
    item_id: get("item_id"),
    amount_minor: get("amount_minor"),
    receive_character: get("receive_character"),
    reason: get("reason"),
    auction_id: get("auction_id"),
    kind: get("kind"),
    kind_hint: get("kind_hint"),
    once: get("once"),
    character_id: get("character_id"),
    member_id: get("member_id"),
    confirm_unlink: get("confirm_unlink"),
    participant: form.getAll("participant").map((value) => String(value)),
    row_text: form.getAll("row_text").map((value) => String(value)),
    row_name: form.getAll("row_name").map((value) => String(value)),
    row_read: form.getAll("row_read").map((value) => String(value)),
    row_character: form.getAll("row_character").map((value) => String(value)),
    row_grade: form.getAll("row_grade").map((value) => String(value)),
    row_category: form.getAll("row_category").map((value) => String(value)),
    row_qty: form.getAll("row_qty").map((value) => String(value)),
    row_power: form.getAll("row_power").map((value) => String(value)),
    row_confidence: form.getAll("row_confidence").map((value) => String(value)),
    row_sale: form.getAll("row_sale").map((value) => String(value)),
    row_kind: form.getAll("row_kind").map((value) => String(value)),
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

// 303 Location은 같은 출처의 경로만 준다. request.url은 로컬 next start에서 localhost로 보일 수 있어서
// 절대 주소로 만들면 127.0.0.1에서 연 탭이 localhost로 튄다(다른 호스트라 쿠키도 안 따라간다).
export function redirectFace(request, guild, params) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  const search = query.toString();
  const location = `/g/${guild}${search ? `?${search}` : ""}`;
  // H3: the page's submit lock (lib/submit-lock.js) asks with SUBMIT_HEADER. It gets the path and the notice sentence
  // instead of a redirect, so its fetch does not render the result page only to throw it away. A form sent without
  // JavaScript still gets the 303.
  if (request?.headers?.get?.(SUBMIT_HEADER) === "1") {
    const notice = noticeText(params.notice, params.loaded, params.records);
    return new Response(JSON.stringify({ location, notice }), {
      status: 200,
      headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", [LOCATION_HEADER]: location },
    });
  }
  return new Response(null, { status: 303, headers: { Location: location } });
}
