import { NextResponse } from "next/server";

export async function GET(request, context) {
  const { guild } = await context.params;
  const incoming = new URL(request.url);
  const dest = new URL(`/g/${guild}`, request.url);
  dest.searchParams.set("area", "guild");
  dest.searchParams.set("tab", "raids");
  const role = incoming.searchParams.get("role");
  if (role) dest.searchParams.set("role", role);
  const period = incoming.searchParams.get("period");
  if (period) dest.searchParams.set("period", period);
  return NextResponse.redirect(dest, 302);
}
