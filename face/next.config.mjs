import path from "path";
import { fileURLToPath } from "url";

const appDir = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  outputFileTracingRoot: appDir,
  poweredByHeader: false,
  reactStrictMode: true,
  serverExternalPackages: ["postgres"],
  experimental: {
    authInterrupts: true,
  },
};

export default nextConfig;
