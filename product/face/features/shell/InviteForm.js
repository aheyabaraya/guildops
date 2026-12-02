import { createElement } from "react";

import { inviteRoleOptions } from "../../lib/invite-roles.js";
import { CharacterPicker } from "./CharacterPicker.js";

// 059: a member invite may carry one roster character with no owner (`characters`, from member_link_read). The joining
// member is linked to it. The select belongs to member invites only: an admin choosing 승인자·총무 hides it (CSS) and the
// route ignores it for those roles. D110 (P0-6): the form lives in the 명단 「초대」 sheet only, not under every area.
export function InviteForm({ guild, role, isAdmin, characters = null, selected = "" }) {
  const options = inviteRoleOptions(isAdmin);
  const unowned = Array.isArray(characters) ? characters : [];
  return createElement(
    "form",
    { className: "invite-form", id: "invite-form", method: "post", action: `/g/${guild}/invites` },
    createElement("input", { type: "hidden", name: "role", value: role }),
    createElement(
      "label",
      null,
      "역할",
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
          createElement(CharacterPicker, { characters: unowned, selected }),
          createElement(
            "p",
            { className: "dim" },
            unowned.length
              ? "고른 캐릭터로 들어오면 바로 자기 몫을 봐요."
              : "연결할 캐릭터가 없어요. 「나중에 연결」로 만들어요.",
          ),
        )
      : null,
    createElement("button", { className: "btn", type: "submit" }, "초대 링크 만들기"),
    createElement("p", { className: "dim invite-once" }, "링크로는 한 번만 들어올 수 있어요."),
  );
}
