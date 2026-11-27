import { createConversation, listConversations } from "../../../../../features/operator-chat/server/routes.js";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request, context) {
  return listConversations(request, await context.params);
}

export async function POST(request, context) {
  return createConversation(request, await context.params);
}
