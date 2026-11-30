import { postTurn } from "../../../../../../../features/operator-chat/server/routes.js";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";
// Graph runs and model replies can take minutes (README: job server for long runs).
export const maxDuration = 300;

export async function POST(request, context) {
  return postTurn(request, await context.params);
}
