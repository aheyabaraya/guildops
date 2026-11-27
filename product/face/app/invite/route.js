import { invitePost } from "../../lib/invite-flow";

export const dynamic = "force-dynamic";

export async function POST(request) {
  return invitePost(request);
}
