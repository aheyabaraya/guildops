import { cookies } from "next/headers";
import { notFound } from "next/navigation";

import { UsageScreen } from "../../../components/UsageScreen";
import { resolveAdminAccess } from "../../../lib/data/access";
import { sessionCookieName } from "../../../lib/data/session";
import { one } from "../../../lib/fixture";

export const dynamic = "force-dynamic";

export default async function AdminUsagePage({ searchParams }) {
  const query = await searchParams;
  const jar = await cookies();
  const access = await resolveAdminAccess({
    cookieValue: jar.get(sessionCookieName())?.value,
    adminHint: one(query.admin) === "1",
    roleHint: one(query.role),
  });
  if (!access.ok) notFound();
  const period = one(query.period);
  const groupBy = one(query.group);
  const { totals, groups } = await access.store.usageTotals({
    period,
    groupBy,
    userId: access.session?.userId,
  });
  const rows = await access.store.usageRows({
    period,
    limit: 50,
    userId: access.session?.userId,
  });
  return <UsageScreen query={query} totals={totals} groups={groups} rows={rows} />;
}
