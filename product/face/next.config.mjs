import path from "path";
import { fileURLToPath } from "url";

const appDir = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const repoRoot = path.join(appDir, "..", "..");

const nextConfig = {
  // The face reads two shared packs outside product/face/: the screenshot-read model context
  // and the intake rules. Trace from the repo root and include the pack files so the
  // Vercel functions ship them (Vercel project rootDirectory = product/face).
  outputFileTracingRoot: repoRoot,
  outputFileTracingIncludes: {
    "/**": [
      "../../ax-agent/feature-context/features/screenshot-read/**/*",
      "../../ax-agent/intake_rules.json",
      // read at runtime with createRequire, which the tracer cannot see (2026-12-01: operator chat 500 on the preview)
      "./features/operator-chat/engine/boundary.json",
      "./features/operator-chat/engine/vectors.json",
    ],
  },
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
          "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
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
