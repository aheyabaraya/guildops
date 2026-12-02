import { membersPost } from "../../../../lib/member-link-routes";

// 명단 › 구성원 연결(059, D98, 총무만, 감사 줄). link: 캐릭터 없는 구성원 ↔ 주인 없는 캐릭터.
// unlink: 확인 칸(confirm_unlink=yes) 뒤 연결 끊기. 이름으로 맞추지 않는다(D93). 본문은 lib/member-link-routes.js(membersPost).
const OPERATOR_ACTIONS = new Set(["link", "unlink"]);

export async function POST(request, context) {
  return membersPost(request, context, { roles: ["operator"], actions: OPERATOR_ACTIONS });
}
