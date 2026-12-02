import { invitesPost } from "../../../../lib/member-link-routes";

// 총무 초대 링크. 구성원 초대는 주인 없는 명단 캐릭터 하나를 실을 수 있다(059, D98, 비우면 나중에 연결).
// 관리자만 승인자·총무 초대. 본문은 lib/member-link-routes.js(invitesPost).
export async function POST(request, context) {
  return invitesPost(request, context, { roles: ["operator"] });
}
