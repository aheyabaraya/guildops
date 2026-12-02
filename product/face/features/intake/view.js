import { IntakeScreen } from "../../components/IntakeScreen";

export function IntakeArea({ guild, role, job, sheetLink = null, linkEnabled = false }) {
  return <IntakeScreen guild={guild} role={role} job={job} sheetLink={sheetLink} linkEnabled={linkEnabled} />;
}
