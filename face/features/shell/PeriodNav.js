import Link from "next/link";

import { PERIODS, faceHref } from "../../lib/query";

export function PeriodNav({ guild, state }) {
  return (
    <nav id="period" className="seg">
      {Object.values(PERIODS).map((item) => (
        <Link
          key={item.key}
          href={faceHref(guild, { ...state, period: item.key })}
          prefetch={false}
          data-nav="period"
          aria-current={state.period === item.key ? "true" : undefined}
        >
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
