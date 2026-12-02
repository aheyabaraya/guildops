import { RosterInvite } from "../guild/MemberLinks.js";
import s from "./shell.module.css";

// D110 (P0-6): the 「초대」 button + sheet for the 명단 header. S-B's 명단 header renders this; until then the shell
// draws it above 명단 (features/shell/view.js). Operator only (RosterInvite returns nothing for other roles).
export function InviteSheet({ guild, role, isAdmin = false, characters = null, selected = "" }) {
  return (
    <RosterInvite
      guild={guild}
      role={role}
      isAdmin={isAdmin}
      characters={characters}
      selected={selected}
      classes={{ slot: s.inviteSlot, sheet: s.sheet, head: s.sheetHead, note: s.sheetNote }}
    />
  );
}
