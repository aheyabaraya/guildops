import { createElement } from "react";

import { inviteRoleOptions } from "../../lib/invite-roles.js";

export function InviteForm({ guild, role, isAdmin }) {
  const options = inviteRoleOptions(isAdmin);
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
    createElement("button", { className: "btn", type: "submit" }, "초대 링크 만들기"),
  );
}
