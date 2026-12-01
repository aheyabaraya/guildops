// QA 2026-12-01 #5: the guild's newest confirmed sheet had no combat power column. 명단 and 내 현황 say so in one line;
// the operator gets the link to the 전투력 사진 칸 (전투력 올리기). `note` is lib/roster-power.js powerColumnNote().
export function PowerColumnNote({ note, href }) {
  if (!note) return null;
  return (
    <p className="notice power-column-note" id="power-column-note">
      {note.text}
      {note.link && href ? (
        <>
          {" "}
          <a href={href}>{note.action}</a>에서 넣어 주세요.
        </>
      ) : null}
    </p>
  );
}
