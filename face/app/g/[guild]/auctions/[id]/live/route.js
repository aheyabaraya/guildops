import { cookieValue } from "../../../../../../lib/http";
import { auctionLiveRead, noStoreJson } from "../../../../../../lib/data/auction-live";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export async function GET(request, context) {
  const { guild, id } = await context.params;
  const url = new URL(request.url);
  const payload = await auctionLiveRead({
    cookieValue: cookieValue(request),
    guild,
    auctionId: id,
    roleHint: url.searchParams.get("role") || "",
  });
  const status = payload?.ok === false ? payload.status || 404 : 200;
  return noStoreJson(payload, status);
}
