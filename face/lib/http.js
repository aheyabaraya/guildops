import { NextResponse } from "next/server";

export function deniedResponse() {
  const html = `<!DOCTYPE html>
<html lang="ko">
<head><meta charset="utf-8"><title>GuildOps</title></head>
<body><p class="denied">이 세션은 이 작업을 할 수 없어요.</p></body>
</html>`;
  return new Response(html, {
    status: 403,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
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
  };
}

export function redirectFace(request, guild, params) {
  const dest = new URL(`/g/${guild}`, request.url);
  for (const [key, value] of Object.entries(params)) {
    if (value) dest.searchParams.set(key, value);
  }
  return NextResponse.redirect(dest, 303);
}
