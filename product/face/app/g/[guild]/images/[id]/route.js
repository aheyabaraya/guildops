import { resolveWriteAccess } from "../../../../../lib/data/access";
import { cookieValue, refusalResponse, unauthorizedResponse } from "../../../../../lib/http";

// 임시 사진 보기 (D70). A signed-in member only. The store decides who may see which image,
// and an expired or hidden image is the same 404 (no hint which one it was).
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function GET(request, context) {
  const { guild, id } = await context.params;
  const back = `/g/${guild}`;
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: new URL(request.url).searchParams.get("role") || "",
    cookieValue: cookieValue(request),
    roles: ["member", "operator", "approver"],
  });
  if (!access.ok) return access.status === 401 ? unauthorizedResponse() : refusalResponse(404, "이 사진은 볼 수 없거나 사라졌어요.", back);
  if (!UUID.test(String(id || ""))) return refusalResponse(404, "이 사진은 볼 수 없거나 사라졌어요.", back);
  const image = await access.store.readTempImage({ imageId: id, actorId: access.session?.userId, guildId: guild });
  if (!image) return refusalResponse(404, "이 사진은 볼 수 없거나 사라졌어요.", back);
  return new Response(image.bytes, {
    status: 200,
    headers: {
      "content-type": image.mediaType,
      "cache-control": "private, no-store",
      "x-content-type-options": "nosniff",
      "content-disposition": "inline",
    },
  });
}
