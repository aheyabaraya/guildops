export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const http = process.getBuiltinModule?.("node:http");
  if (!http?.ServerResponse) return;
  const { ServerResponse } = http;
  const { takeFaceTiming, formatServerTiming } = await import("./lib/data/timing.js");
  const originalEnd = ServerResponse.prototype.end;
  ServerResponse.prototype.end = function faceTimingEnd(...args) {
    try {
      const timing = takeFaceTiming();
      if (timing && !this.headersSent) {
        this.setHeader("Server-Timing", formatServerTiming(timing));
      }
    } catch {
      /* header attach is best-effort */
    }
    return originalEnd.apply(this, args);
  };
}
