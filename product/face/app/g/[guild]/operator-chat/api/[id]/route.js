import { deleteConversation, readConversation } from "../../../../../../features/operator-chat/server/routes.js";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request, context) {
  return readConversation(request, await context.params);
}

export async function DELETE(request, context) {
  return deleteConversation(request, await context.params);
}
