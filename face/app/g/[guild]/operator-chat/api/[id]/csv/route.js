import { downloadCsv } from "../../../../../../../features/operator-chat/server/routes.js";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request, context) {
  return downloadCsv(request, await context.params);
}
