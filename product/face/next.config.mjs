import path from "path";
import { fileURLToPath } from "url";

const appDir = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const repoRoot = path.join(appDir, "..", "..");

const nextConfig = {
  // Packs outside product/face/ (screenshot-read, intake_rules.json) are built in, not traced: file tracing did not put
  // them in the Vercel function (2026-12-01 chat, 2026-12-02 보상 등록). The intake rules are a static JSON import and the
  // screenshot-read pack comes through lib/screenshot/pack.generated.js (prebuild). Trace from the repo root.
  outputFileTracingRoot: repoRoot,
  poweredByHeader: false,
  reactStrictMode: true,
  serverExternalPackages: ["postgres", "@anthropic-ai/sdk", "@anthropic-ai/sdk/helpers/beta/zod"],
  experimental: {
    authInterrupts: true,
    staleTimes: { dynamic: 30, static: 180 },
  },
  async headers() {
    const security = [
      {
        key: "Content-Security-Policy",
        value:
          "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
      },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      {
        key: "Permissions-Policy",
        value: "camera=(), microphone=(), geolocation=(), payment=()",
      },
      { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
    ];
    return [
      { source: "/", headers: security },
      { source: "/:path*", headers: security },
      {
        source: "/invite",
        headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
      },
      {
        source: "/invite/:path*",
        headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
      },
      {
        source: "/g/:guild/auctions/:id/live",
        headers: [{ key: "Cache-Control", value: "no-store" }],
      },
      {
        source: "/g/:guild",
        headers: [{ key: "Cache-Control", value: "private, no-store" }],
      },
    ];
  },
};

export default nextConfig;
