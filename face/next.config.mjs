import path from "path";
import { fileURLToPath } from "url";

const appDir = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const repoRoot = path.join(appDir, "..");

const nextConfig = {
  // The face reads two shared packs outside face/: the screenshot-read model context
  // and the intake rules. Trace from the repo root and include the pack files so the
  // Vercel functions ship them (Vercel project rootDirectory = face).
  outputFileTracingRoot: repoRoot,
  outputFileTracingIncludes: {
    "/**": [
      "../model-context/features/screenshot-read/**/*",
      "../ax-agent/intake_rules.json",
    ],
  },
  poweredByHeader: false,
  reactStrictMode: true,
  serverExternalPackages: ["postgres", "@anthropic-ai/sdk", "@anthropic-ai/sdk/helpers/beta/zod"],
  experimental: {
    authInterrupts: true,
    serverActions: { bodySizeLimit: "16mb" },
    staleTimes: { dynamic: 30, static: 180 },
  },
  async headers() {
    return [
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
