import path from "path";
import { fileURLToPath } from "url";

const appDir = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  outputFileTracingRoot: appDir,
  poweredByHeader: false,
  reactStrictMode: true,
  serverExternalPackages: ["postgres", "@anthropic-ai/sdk", "@anthropic-ai/sdk/helpers/beta/zod"],
  experimental: {
    authInterrupts: true,
    serverActions: { bodySizeLimit: "16mb" },
  },
};

export default nextConfig;
