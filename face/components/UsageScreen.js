import { GROUP_BY, normalizeGroupBy } from "../lib/data/usage-query";
import { PERIODS, normalizePeriod } from "../lib/query";

const GROUPS = ["day", "feature", "model", "backend", "guild"];

function usageHref(query, patch = {}) {
  const next = {
    period: normalizePeriod(query.period),
    group: normalizeGroupBy(query.group),
    admin: query.admin,
    ...patch,
  };
  const params = new URLSearchParams();
  if (next.period && next.period !== "7d") params.set("period", next.period);
  if (next.group && next.group !== "day") params.set("group", next.group);
  if (String(next.admin) === "1") params.set("admin", "1");
  const q = params.toString();
  return q ? `/admin/usage?${q}` : "/admin/usage";
}

function formatCost(value) {
  return Number(value || 0).toFixed(4);
}

function formatRate(value) {
  return `${Math.round((Number(value) || 0) * 100)}%`;
}

function formatTime(value) {
  return String(value || "").replace("T", " ").slice(0, 16);
}

function tokensLabel(row) {
  return `${Number(row.inputTokens) || 0}/${Number(row.outputTokens) || 0}`;
}

export function UsageScreen({ query, totals, groups, rows }) {
  const period = normalizePeriod(query.period);
  const group = normalizeGroupBy(query.group);
  const spec = PERIODS[period];
  return (
    <main className="usage-page" id="admin-usage">
      <header className="topbar" id="topbar">
        <h1>모델 사용량</h1>
        <nav id="period" className="seg">
          {Object.values(PERIODS).map((item) => (
            <a
              key={item.key}
              href={usageHref(query, { period: item.key })}
              aria-current={period === item.key ? "true" : undefined}
            >
              {item.label}
            </a>
          ))}
        </nav>
        <span className="pill" id="range">
          {spec.range}
        </span>
      </header>
      <p className="sub">호출 횟수와 토큰, 비용만 보여 줘요.</p>
      <section id="usage-chips" className="chips">
        <div className="chip" id="usage-calls">
          <div className="k">호출</div>
          <div className="v">{totals.calls}</div>
        </div>
        <div className="chip" id="usage-input">
          <div className="k">입력 토큰</div>
          <div className="v">{totals.inputTokens}</div>
        </div>
        <div className="chip" id="usage-output">
          <div className="k">출력 토큰</div>
          <div className="v">{totals.outputTokens}</div>
        </div>
        <div className="chip" id="usage-cost">
          <div className="k">비용</div>
          <div className="v">{formatCost(totals.costUsd)}</div>
        </div>
        <div className="chip" id="usage-errors">
          <div className="k">오류율</div>
          <div className="v">{formatRate(totals.errorRate)}</div>
        </div>
      </section>
      <nav id="usage-group" className="tabs">
        {GROUPS.map((key) => (
          <a
            key={key}
            href={usageHref(query, { group: key })}
            aria-current={group === key ? "page" : undefined}
          >
            {GROUP_BY[key].label}
          </a>
        ))}
      </nav>
      <section className="card" id="usage-groups">
        <h2>모아서 보기</h2>
        <div className="tablewrap usage-table-wrap">
          <table className="usage-table">
            <thead>
              <tr>
                <th>묶음</th>
                <th>호출</th>
                <th>입력</th>
                <th>출력</th>
                <th>비용</th>
                <th>오류율</th>
              </tr>
            </thead>
            <tbody>
              {groups.map((row) => (
                <tr key={row.key}>
                  <td>{row.key}</td>
                  <td>{row.calls}</td>
                  <td>{row.inputTokens}</td>
                  <td>{row.outputTokens}</td>
                  <td>{formatCost(row.costUsd)}</td>
                  <td>{formatRate(row.errorRate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="usage-cards">
          {groups.map((row) => (
            <li className="usage-card-row" key={`g-${row.key}`}>
              <strong>{row.key}</strong>
              <span className="meta">
                <span>호출 {row.calls}</span>
                <span>입력 {row.inputTokens}</span>
                <span>출력 {row.outputTokens}</span>
                <span>비용 {formatCost(row.costUsd)}</span>
                <span>오류율 {formatRate(row.errorRate)}</span>
              </span>
            </li>
          ))}
        </ul>
      </section>
      <section className="card" id="usage-recent">
        <h2>최근 호출</h2>
        <div className="tablewrap usage-table-wrap">
          <table className="usage-table">
            <thead>
              <tr>
                <th>시각</th>
                <th>기능</th>
                <th>백엔드</th>
                <th>모델</th>
                <th>토큰</th>
                <th>비용</th>
                <th>지연</th>
                <th>성공</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={`${row.createdAt}-${row.feature}-${row.model}`}>
                  <td>{formatTime(row.createdAt)}</td>
                  <td>{row.feature}</td>
                  <td>{row.backend}</td>
                  <td>{row.model}</td>
                  <td>{tokensLabel(row)}</td>
                  <td>{formatCost(row.costUsd)}</td>
                  <td>{row.latencyMs == null ? "—" : `${row.latencyMs}ms`}</td>
                  <td>{row.ok ? "성공" : "실패"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="usage-cards">
          {rows.map((row) => (
            <li className="usage-card-row" key={`r-${row.createdAt}-${row.feature}-${row.model}`}>
              <strong>{formatTime(row.createdAt)}</strong>
              <span className="meta">
                <span>{row.feature}</span>
                <span>{row.backend}</span>
                <span>{row.model}</span>
                <span>토큰 {tokensLabel(row)}</span>
                <span>비용 {formatCost(row.costUsd)}</span>
                <span>{row.latencyMs == null ? "지연 —" : `지연 ${row.latencyMs}ms`}</span>
                <span>{row.ok ? "성공" : "실패"}</span>
              </span>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
