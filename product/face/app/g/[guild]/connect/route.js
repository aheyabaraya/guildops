import { connectPost } from "../../../../lib/connect-flow";

export const dynamic = "force-dynamic";

export async function POST(request, context) {
  return connectPost(request, context);
}
