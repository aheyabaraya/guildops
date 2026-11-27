import { contentKindLabel } from "../../lib/content-kind";

// Text badge for the shared-content kind (D84). Not a status: neutral outline,
// the word itself carries the meaning (never color alone).
export function KindBadge({ kind }) {
  if (kind !== "boss" && kind !== "siege") return null;
  return (
    <span className="kind-badge" data-kind={kind}>
      {contentKindLabel(kind)}
    </span>
  );
}
