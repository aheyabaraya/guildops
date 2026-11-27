import Link from "next/link";

import { faceHref } from "../../lib/query";

export function TabNav({ guild, state, tabs, current }) {
  return (
    <nav className="tabs" id="tab-nav">
      {tabs.map(([id, label]) => (
        <Link
          key={id}
          href={faceHref(guild, { ...state, tab: id })}
          prefetch={false}
          data-nav="tab"
          aria-current={current === id ? "page" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
