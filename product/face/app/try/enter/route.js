import { showcasePost } from "../../../lib/showcase-flow";

export const dynamic = "force-dynamic";

export async function POST(request) {
  return showcasePost(request);
}

export async function GET() {
  return new Response(null, { status: 303, headers: { Location: "/try" } });
}
