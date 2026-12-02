// The banner a staff member sees on a guild with no sheet yet. The whole line is one link to 시트 넣기: clicking the
// sentence used to do nothing, only the two words "시트 넣기" were a link (2026-12-01 hosted walkthrough). A real <a>,
// so Tab reaches it and Enter opens it.
// D100 (min 2026-12-02): only the operator puts sheets in. Without an href (the approver) the line says so, no link.
export function FreshBanner({ href }) {
  if (!href) {
    return (
      <p id="fresh-guild" className="notice">
        아직 넣은 시트가 없어요. 시트는 총무가 넣어요.
      </p>
    );
  }
  return (
    <p id="fresh-guild" className="notice">
      <a className="notice-link" href={href}>
        아직 넣은 시트가 없어요. <span className="notice-link-word">시트 넣기</span>에서 시작해요.
      </a>
    </p>
  );
}
