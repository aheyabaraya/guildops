export function Field({ label, children }) {
  return (
    <label className="ui-field">
      {label}
      {children}
    </label>
  );
}
