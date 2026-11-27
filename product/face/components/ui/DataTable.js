function classNames(parts) {
  return parts.filter(Boolean).join(" ");
}

function colClass(col) {
  return classNames([
    col.align === "end" || col.numeric ? "num" : "",
    col.hideOnMobile ? "ui-hide-mobile" : "",
    col.className,
  ]);
}

export function DataTable({ id, columns, rows, empty, wrapClassName }) {
  const hasRows = Boolean(rows?.length);
  return (
    <div className={classNames(["tablewrap", "ui-table-wrap", wrapClassName])}>
      <table id={id} className="ui-table">
        <thead>
          <tr>
            {(columns || []).map((col) => (
              <th key={col.key || col.label} className={colClass(col)}>
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hasRows ? (
            rows.map((row, index) => (
              <tr key={row.id || row.character_id || row.key || index}>
                {(columns || []).map((col) => (
                  <td key={col.key || col.label} className={colClass(col)}>
                    {col.render ? col.render(row) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))
          ) : (
            <tr>
              <td colSpan={Math.max((columns || []).length, 1)}>{empty || "줄이 아직 없어요."}</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
