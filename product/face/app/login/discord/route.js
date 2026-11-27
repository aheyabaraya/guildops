import { NextResponse } from "next/server";

export function GET(request) {
  return NextResponse.redirect(new URL("/", request.url), 302);
}
