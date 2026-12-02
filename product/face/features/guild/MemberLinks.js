import { createElement as h } from "react";

import { CharacterPicker } from "../shell/CharacterPicker.js";
import { InviteForm } from "../shell/InviteForm.js";
import { memberLabel, roleLabel } from "../../lib/member-link.js";

export const INVITE_SHEET_ID = "invite-sheet";

// D110 (P0-6): 명단 머리 「초대」 → a sheet with the invite form (role + character, D98/D100 rules unchanged). Operator
// only; the approver and member get nothing here and POST /invites still answers 403 for them. No script: the button
// opens the sheet with the popover attribute, so it works before the page hydrates. `selected` opens it on one
// character (명단's 「연결 안 됨」 chip). `classes` come from the caller's CSS module (features/shell/InviteSheet.js).
export function RosterInvite({ guild, role, isAdmin = false, characters = null, selected = "", classes = {} }) {
  if (role !== "operator") return null;
  const id = INVITE_SHEET_ID;
  return h(
    "div",
    { className: classes.slot || undefined, id: "roster-invite" },
    h("button", { className: "btn ghost", type: "button", popoverTarget: id, id: "invite-open", "aria-haspopup": "dialog" }, "초대"),
    h(
      "div",
      { id, popover: "auto", role: "dialog", "aria-labelledby": `${id}-title`, className: classes.sheet || undefined },
      h(
        "div",
        { className: classes.head || undefined },
        h("h2", { id: `${id}-title` }, "초대"),
        h("button", { className: "btn ghost", type: "button", popoverTarget: id, popoverTargetAction: "hide" }, "닫기"),
      ),
      h("p", { className: classes.note || undefined }, "링크를 만들어 들어올 사람에게 보내요."),
      h(InviteForm, { guild, role, isAdmin, characters, selected }),
    ),
  );
}

// 059 명단 › 구성원 연결 (operator only). A member sees their own share, bank and sheet rows only once linked to a roster
// character. The operator picks the member and the character; nothing is matched or linked by name (D93). One
// character per member, never two owners; both writes are audited. Unlinking needs the confirm box.
export function MemberLinks({ guild, role, state, links }) {
  if (role !== "operator" || !links) return null;
  const unlinked = links.unlinked || [];
  const linked = links.linked || [];
  const unowned = links.unowned || [];
  const hidden = (action) => [
    h("input", { key: "role", type: "hidden", name: "role", value: role }),
    h("input", { key: "action", type: "hidden", name: "action", value: action }),
    h("input", { key: "period", type: "hidden", name: "period", value: state?.period || "7d" }),
  ];
  return h(
    "details",
    { className: "ui-fold member-links", id: "member-links", open: unlinked.length ? true : undefined },
    h("summary", null, `구성원 연결 · 연결 안 된 사람 ${unlinked.length}`),
    h(
      "p",
      { className: "dim" },
      "구성원은 명단 캐릭터와 연결돼야 내 현황·은행에서 자기 몫을 봐요. 이름으로 자동 연결하지 않아요. 총무가 사람과 캐릭터를 골라요.",
    ),
    unlinked.length
      ? h(
          "ul",
          { className: "candidate-list", id: "member-links-unlinked" },
          unlinked.map((row) =>
            h(
              "li",
              { key: row.userId, className: "row", "data-unlinked-member": row.userId },
              h("span", { className: "main" }, memberLabel(row)),
              unowned.length
                ? h(
                    "form",
                    { method: "post", action: `/g/${guild}/members` },
                    ...hidden("link"),
                    h("input", { type: "hidden", name: "member_id", value: row.userId }),
                    h(CharacterPicker, { characters: unowned, emptyLabel: "캐릭터 고르기", required: true }),
                    h("button", { className: "btn ghost", type: "submit" }, "연결"),
                  )
                : h("span", { className: "dim" }, "연결할 수 있는 캐릭터가 없어요."),
            ),
          ),
        )
      : h("p", { className: "dim" }, "캐릭터 없이 들어온 구성원이 없어요."),
    linked.length
      ? h(
          "details",
          { className: "ui-fold", id: "member-links-linked" },
          h("summary", null, `연결된 캐릭터 ${linked.length}`),
          h(
            "ul",
            { className: "candidate-list" },
            linked.map((row) =>
              h(
                "li",
                { key: row.characterId, className: "row", "data-linked-character": row.characterId },
                h("span", { className: "main" }, row.name),
                h("span", { className: "dim" }, roleLabel(row.role)),
                h(
                  "form",
                  { method: "post", action: `/g/${guild}/members` },
                  ...hidden("unlink"),
                  h("input", { type: "hidden", name: "character_id", value: row.characterId }),
                  h(
                    "label",
                    { className: "confirm-unlink" },
                    h("input", { type: "checkbox", name: "confirm_unlink", value: "yes", required: true }),
                    "연결을 끊어요",
                  ),
                  h("button", { className: "btn ghost", type: "submit" }, "연결 끊기"),
                ),
              ),
            ),
          ),
        )
      : null,
  );
}
