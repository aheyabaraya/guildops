import { NextResponse } from "next/server";

export async function GET(request, context) {
  const { guild } = await context.params;
  const incoming = new URL(request.url);
  const dest = new URL(`/g/${guild}`, request.url);
  dest.searchParams.set("tab", "week");
  const role = incoming.searchParams.get("role");
  if (role) dest.searchParams.set("role", role);
  return NextResponse.redirect(dest, 302);
}
