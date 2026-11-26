export function splitVisibleRows(rows, limit = 5) {
  const list = Array.isArray(rows) ? rows : [];
  if (list.length <= limit) {
    return { visible: list.slice(), rest: [] };
  }
  return { visible: list.slice(0, limit), rest: list.slice(limit) };
}
