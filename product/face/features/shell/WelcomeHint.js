"use client";

import { useEffect, useState } from "react";

import { welcomeLine } from "./welcome-line.js";
import s from "./shell.module.css";

// D110 (P2-5): the first screen after an invite says once who you came in as. The invite route sends ?welcome=1; the
// line drops it from the address so a reload or a shared link does not show it again.
export function WelcomeHint({ character, guildName, role }) {
  const [open, setOpen] = useState(true);
  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.has("welcome")) {
      url.searchParams.delete("welcome");
      window.history.replaceState(window.history.state, "", `${url.pathname}${url.search}${url.hash}`);
    }
  }, []);
  if (!open) return null;
  const { lead, rest } = welcomeLine({ character, guildName, role });
  return (
    <div className={s.welcome} id="welcome-hint" role="status">
      <p>
        <b>{lead}</b>
        {rest}
      </p>
      <button className={`btn ghost ${s.welcomeClose}`} type="button" onClick={() => setOpen(false)}>
        닫기
      </button>
    </div>
  );
}
