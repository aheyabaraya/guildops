import { askAssistant } from "../../../../features/assistant/server.js";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request, context) {
  return askAssistant(request, await context.params);
}
