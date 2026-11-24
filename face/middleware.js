import { NextResponse } from "next/server";

export function middleware(request) {
  const response = NextResponse.next();
  const path = request.nextUrl.pathname;
  if (path.includes("/auctions/") && path.endsWith("/live")) {
    response.headers.set("Cache-Control", "no-store");
    return response;
  }
  if (path.startsWith("/g/")) {
    response.headers.set("Cache-Control", "private, no-store");
  }
  return response;
}

export const config = {
  matcher: ["/g/:path*"],
};
