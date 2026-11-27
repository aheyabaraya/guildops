import Link from "next/link";

import { ROLE_LABEL } from "../../lib/fixture";
import { AREAS, MAIN_AREAS, faceHref } from "../../lib/query";

export function extrasForRole(role) {
  return Object.entries(AREAS).filter(([id, meta]) => !MAIN_AREAS.includes(id) && meta.roles.includes(role));
}

export function extraGroupLabel(role) {
  if (role === "operator") return "총무";
  if (role === "approver") return "승인자";
  return "";
}

export function AreaNav({ guild, role, state, gameLabel, character }) {
  const extras = extrasForRole(role);
  const extraLabel = extraGroupLabel(role);
  return (
    <nav className="area-nav" id="area-nav">
      <Link className="brand" href="/" data-nav="home">
        GuildOps
      </Link>
      <p className="nav-identity">
        <span className="nav-identity-k">길드</span>
        <b>{gameLabel}</b>
      </p>
      <span className="nav-group">작업</span>
      {MAIN_AREAS.map((id) => (
        <Link
          key={id}
          className="nav-main"
          href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}
          data-nav="area"
          aria-current={state.area === id ? "page" : undefined}
        >
          <span className="nav-full">{AREAS[id].label}</span>
          <span className="nav-short">{AREAS[id].short}</span>
        </Link>
      ))}
      {extraLabel && extras.length ? <span className="nav-group nav-extra">{extraLabel}</span> : null}
      {extras.map(([id, meta]) => (
        <Link
          key={id}
          className="nav-extra"
          href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}
          data-nav="area"
          aria-current={state.area === id ? "page" : undefined}
        >
          {meta.label}
        </Link>
      ))}
      <div className="nav-account">
        <p className="nav-identity">
          <span className="nav-identity-k">내 캐릭터</span>
          <b>{character}</b>
        </p>
        <p className="nav-role">{ROLE_LABEL[role]}</p>
      </div>
    </nav>
  );
}
