import { createElement } from "react";

import { inviteRoleOptions } from "../../lib/invite-roles.js";
import { CharacterPicker } from "./CharacterPicker.js";

// 059: a member invite may carry one roster character with no owner (`characters`, from member_link_read). The joining
// member is linked to it. The select belongs to member invites only: an admin choosing 승인자·총무 hides it (CSS) and the
// route ignores it for those roles.
export function InviteForm({ guild, role, isAdmin, characters = null }) {
  const options = inviteRoleOptions(isAdmin);
  const unowned = Array.isArray(characters) ? characters : [];
  return createElement(
    "form",
    { className: "invite-form", method: "post", action: `/g/${guild}/invites` },
    createElement("input", { type: "hidden", name: "role", value: role }),
    createElement(
      "label",
      null,
      "초대 역할",
      createElement(
        "select",
        { name: "invite_role", defaultValue: "member" },
        options.map((item) =>
          createElement("option", { key: item.value, value: item.value }, item.label),
        ),
      ),
    ),
    Array.isArray(characters)
      ? createElement(
          "div",
          { className: "invite-character", "data-for-role": "member" },
          createElement(CharacterPicker, { characters: unowned }),
          createElement(
            "p",
            { className: "dim" },
            unowned.length
              ? "고른 캐릭터로 들어온 구성원은 바로 자기 몫을 봐요. 아직 누구와도 연결되지 않은 캐릭터만 보여요."
              : "연결할 수 있는 캐릭터가 없어요. 「나중에 연결」로 만들고 명단에서 연결해요.",
          ),
        )
      : null,
    createElement("button", { className: "btn", type: "submit" }, "초대 링크 만들기"),
  );
}
