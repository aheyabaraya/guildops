import Link from "next/link";

import { AREAS, MAIN_AREAS, faceHref } from "../../lib/query";

export function AreaNav({ guild, role, state }) {
  const extras = Object.entries(AREAS).filter(([id, meta]) => !MAIN_AREAS.includes(id) && meta.roles.includes(role));
  return (
    <nav className="area-nav" id="area-nav">
      <Link className="brand" href="/" prefetch data-nav="home">
        GuildOps
      </Link>
      {MAIN_AREAS.map((id) => (
        <Link
          key={id}
          className="nav-main"
          href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}
          prefetch
          data-nav="area"
          aria-current={state.area === id ? "page" : undefined}
        >
          <span className="nav-full">{AREAS[id].label}</span>
          <span className="nav-short">{AREAS[id].short}</span>
        </Link>
      ))}
      {extras.length ? <span className="nav-group nav-extra">{role === "operator" ? "총무" : "승인자"}</span> : null}
      {extras.map(([id, meta]) => (
        <Link
          key={id}
          className="nav-extra"
          href={faceHref(guild, { ...state, area: id, tab: "", sort: "" })}
          prefetch
          data-nav="area"
          aria-current={state.area === id ? "page" : undefined}
        >
          {meta.label}
        </Link>
      ))}
    </nav>
  );
}
