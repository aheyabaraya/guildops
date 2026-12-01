// Synthetic confirmed binding for the fixture screens and the screenshots (QA 2026-12-01 fixes). Only attached to the
// fixture store when GUILDOPS_FACE_BACKEND=fixture and GUILDOPS_FACE_SYNTH_BINDING=1. Never real data: made-up tab
// names and numbers, the shape of binding_screen_read (028).
export function syntheticBinding() {
  return {
    binding: { hash: "0".repeat(64), items: 3 },
    blocks: [
      { id: "s1", screen: "bank/split", decision: "keep", tab: "합성 보탐 분배", cells: "A1:C3", header: ["보스", "참여", "몫"], rows: [["합성 보스", 3, 100], ["합성 보스2", 2, 150]], truncated: false },
      { id: "s2", screen: "guild/raids", decision: "keep", tab: "합성 출석", cells: "A1:B3", header: ["날짜", "참여"], rows: [["2026-11-30", 3], ["2026-12-01", 2]], truncated: false },
      { id: "s3", screen: "guild/source", decision: "keep", tab: "합성 길드 규칙", cells: "A1:B2", header: ["항목", "값"], rows: [["세금", "10%"]], truncated: false },
    ],
    source_only_tabs: ["합성 메모장"],
    unplaced: 0,
  };
}
