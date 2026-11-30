// CSV downloads for the operator (their own workbook, local). UTF-8 BOM for
// Excel; cells that start like a formula are prefixed so Excel shows text.
import { DISCARD, bundleLabel } from "./bundles.js";
import { ISSUE_KINDS, STAGES } from "./graph.js";

function cell(value) {
  let text = value == null ? "" : String(value);
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  if (/[",\n\r]/.test(text)) text = `"${text.replaceAll('"', '""')}"`;
  return text;
}

function toCsv(rows) {
  return "\uFEFF" + rows.map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

export function classificationCsv(conv) {
  const tabs = new Map((conv.structure?.tabs || []).map((tab) => [tab.id, tab]));
  const rows = [["탭_id", "탭_이름", "묶음", "상태", "근거_단어", "정한_사람", "돈_표시", "수식_수"]];
  for (const item of conv.items || []) {
    const tab = tabs.get(item.tab_id) || {};
    rows.push([
      item.tab_id,
      tab.name || "",
      item.status === "discarded" ? DISCARD.label : item.bundle ? bundleLabel(item.bundle) : "미정",
      item.status,
      (item.basis || []).join(" "),
      item.decided_by || "",
      tab.money ? "예" : "",
      tab.formulas ?? "",
    ]);
  }
  return toCsv(rows);
}

export function checksCsv(conv) {
  const tabs = new Map((conv.structure?.tabs || []).map((tab) => [tab.id, tab]));
  const rows = [["구분", "단계_또는_종류", "탭_id", "탭_이름", "상태", "내용"]];
  for (const stage of STAGES) {
    const info = conv.run?.stages?.[stage.id] || {};
    rows.push(["단계", stage.label, "", "", info.status || "waiting", info.summary ? JSON.stringify(info.summary) : ""]);
  }
  for (const issue of conv.issues || []) {
    const tab = tabs.get(issue.tab_id) || {};
    const fns = issue.kind === "function_refused" ? ` (${(tab.refused_functions || []).join(", ")})` : "";
    rows.push(["불일치·미정", issue.kind, issue.tab_id, tab.name || "", issue.resolved ? "해소" : "남음", (ISSUE_KINDS[issue.kind] || issue.message || "") + fns]);
  }
  if (conv.confirmed) {
    rows.push(["확정", "", "", "", "확정", `${conv.confirmed.by} · ${conv.confirmed.at}`]);
  }
  return toCsv(rows);
}
