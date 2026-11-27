import { badgeClass } from "../../lib/fixture";

export function StatusLabel({ status, children }) {
  const label = children ?? status;
  return (
    <span className={badgeClass(status)} data-state={status}>
      {label}
    </span>
  );
}
