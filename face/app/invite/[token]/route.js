import { inviteGet } from "../../../lib/invite-flow";

export const dynamic = "force-dynamic";

export async function GET(request, context) {
  return inviteGet(request, context);
}
