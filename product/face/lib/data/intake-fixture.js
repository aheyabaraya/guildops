import { randomUUID } from "node:crypto";

const PLACED = new Set(["guild", "bank", "memo", "source"]);
const ROSTER_NAME = /명단|길드원|전투력/;

function fail(code) {
  const err = new Error(code);
  err.code = code;
  throw err;
}

function asHash(value) {
  if (Buffer.isBuffer(value)) return Buffer.from(value);
  if (value instanceof Uint8Array) return Buffer.from(value);
  if (typeof value === "string") return Buffer.from(value, "hex");
  if (value?.type === "Buffer" && Array.isArray(value.data)) return Buffer.from(value.data);
  fail("intake_bad_hash");
}

function requireOperator(state, guildId, actorId) {
  const row = state.memberships.find((item) => item.userId === actorId && item.guildId === guildId);
  if (!row || row.role !== "operator") fail("intake_not_operator");
  return row;
}

function requireMember(state, guildId, userId) {
  const row = state.memberships.find((item) => item.userId === userId && item.guildId === guildId);
  if (!row) fail("intake_forbidden");
  return row;
}

function rosterNamesFromTabs(tabs) {
  const names = [];
  const seen = new Set();
  for (const tab of tabs) {
    const area = tab.area || tab.proposedArea || "unplaced";
    const tabName = tab.name || tab.tabName || "";
    if (area !== "guild") continue;
    if (!ROSTER_NAME.test(tabName)) continue;
    const rows = tab.rows || tab.cells || [];
    for (const row of rows) {
      const text = row?.[0]?.v == null ? "" : String(row[0].v).trim();
      if (!text || seen.has(text)) continue;
      seen.add(text);
      names.push(text);
    }
  }
  return names;
}

function asList(value) {
  return Array.isArray(value) ? value : [];
}

function publicTab(tab) {
  return {
    id: tab.id,
    tabIndex: tab.tabIndex,
    tabName: tab.tabName,
    area: tab.area,
    proposedArea: tab.proposedArea,
    cells: tab.cells,
    tabHash: Buffer.from(tab.tabHash).toString("hex"),
    calcRole: tab.calcRole || "none",
    bankTab: tab.bankTab ?? null,
    feeds: asList(tab.feeds),
    fedBy: asList(tab.fedBy),
    formulaCells: Number(tab.formulaCells || 0),
    literalCells: Number(tab.literalCells || 0),
    evidence: asList(tab.evidence),
    flags: asList(tab.flags),
    status: tab.status || "proposed",
    amountEffect: "none",
    truncated: Boolean(tab.truncated),
  };
}

function publicIntake(intake, tabs, proposals, characters) {
  const tabRows = tabs.filter((tab) => tab.intakeId === intake.id);
  const unplacedCount = tabRows.filter((tab) => tab.area === "unplaced").length;
  return {
    id: intake.id,
    guildId: intake.guildId,
    fileName: intake.fileName,
    status: intake.status,
    workbookHash: Buffer.from(intake.workbookHash).toString("hex"),
    committedAt: intake.committedAt,
    unplacedCount,
    tabs: tabRows.map(publicTab),
    roster: proposals
      .filter((row) => row.intakeId === intake.id)
      .map((row) => ({
        id: row.id,
        name: row.name,
        status: row.status,
        characterId: characters.find((item) => item.guildId === row.guildId && item.name === row.name)?.id || null,
      })),
  };
}

export function intakeFixtureMethods(state) {
  if (!state.intakes) state.intakes = [];
  if (!state.sheetTabs) state.sheetTabs = [];
  if (!state.rosterProposals) state.rosterProposals = [];
  if (!state.intakeCharacters) state.intakeCharacters = [];
  if (!state.templateStarted) state.templateStarted = {};
  let tabSeq = 1;
  let rosterSeq = 1;

  return {
    async createIntake({ guildId, actorId, fileName, workbookHash, tabs }) {
      requireOperator(state, guildId, actorId);
      const id = randomUUID();
      const list = Array.isArray(tabs) ? tabs : [];
      state.intakes.push({
        id,
        guildId,
        workbookHash: asHash(workbookHash),
        fileName: fileName || "workbook.xlsx",
        status: "preview",
        createdBy: actorId,
        createdAt: new Date().toISOString(),
        committedAt: null,
      });
      const storedTabs = [];
      list.forEach((tab, index) => {
        const proposed = tab.proposedArea || tab.area || "unplaced";
        const area = tab.area || proposed;
        const row = {
          id: tabSeq++,
          guildId,
          intakeId: id,
          tabIndex: tab.tabIndex ?? index,
          tabName: tab.name || tab.tabName || "",
          area,
          proposedArea: proposed,
          cells: JSON.parse(JSON.stringify(tab.rows || tab.cells || [])),
          tabHash: asHash(tab.hash),
          calcRole: tab.calcRole || tab.calc_role || "none",
          bankTab: tab.bankTab ?? tab.bank_tab ?? null,
          feeds: asList(tab.feeds),
          fedBy: asList(tab.fedBy || tab.fed_by),
          formulaCells: Number(tab.formulaCells ?? tab.formula_cells ?? 0),
          literalCells: Number(tab.literalCells ?? tab.literal_cells ?? 0),
          evidence: asList(tab.evidence),
          flags: asList(tab.flags),
          status: tab.status || "proposed",
          amountEffect: "none",
          truncated: Boolean(tab.truncated),
        };
        state.sheetTabs.push(row);
        storedTabs.push(row);
      });
      for (const name of rosterNamesFromTabs(list)) {
        state.rosterProposals.push({
          id: rosterSeq++,
          guildId,
          intakeId: id,
          name,
          status: "proposed",
          decidedBy: null,
        });
      }
      return publicIntake(state.intakes.at(-1), state.sheetTabs, state.rosterProposals, state.intakeCharacters);
    },
    async setIntakeArea({ intakeId, tabIndex, area, actorId, guildId }) {
      const intake = state.intakes.find(
        (row) => row.id === intakeId && (!guildId || row.guildId === guildId),
      );
      if (!intake) fail("intake_not_found");
      requireOperator(state, intake.guildId, actorId);
      if (intake.status !== "preview") fail("intake_not_preview");
      if (!PLACED.has(area)) fail("intake_bad_area");
      const tab = state.sheetTabs.find((row) => row.intakeId === intakeId && row.tabIndex === Number(tabIndex));
      if (!tab) fail("intake_tab_missing");
      tab.area = area;
      return { ok: true, area: tab.area };
    },
    async commitIntake({ intakeId, actorId, guildId }) {
      const intake = state.intakes.find(
        (row) => row.id === intakeId && (!guildId || row.guildId === guildId),
      );
      if (!intake) fail("intake_not_found");
      requireOperator(state, intake.guildId, actorId);
      if (intake.status !== "preview") fail("intake_not_preview");
      const unplaced = state.sheetTabs.some((row) => row.intakeId === intakeId && row.area === "unplaced");
      if (unplaced) fail("intake_unplaced_tabs");
      intake.status = "committed";
      intake.committedAt = new Date().toISOString();
      return { ok: true, status: intake.status };
    },
    async intakePreview(intakeId, userId, guildId) {
      const intake = state.intakes.find(
        (row) => row.id === intakeId && (!guildId || row.guildId === guildId),
      );
      if (!intake) fail("intake_not_found");
      const member = requireMember(state, intake.guildId, userId);
      if (intake.status !== "committed" && member.role !== "operator") fail("intake_forbidden");
      return publicIntake(intake, state.sheetTabs, state.rosterProposals, state.intakeCharacters);
    },
    async listSourceTabs(guildId, userId) {
      requireMember(state, guildId, userId);
      const committed = new Set(
        state.intakes.filter((row) => row.guildId === guildId && row.status === "committed").map((row) => row.id),
      );
      return state.sheetTabs
        .filter((row) => row.guildId === guildId && committed.has(row.intakeId))
        .map((row) => ({
          id: row.id,
          tabName: row.tabName,
          area: row.area,
          tabIndex: row.tabIndex,
          calcRole: row.calcRole || "none",
        }));
    },
    async sourceTab(guildId, tabId, userId) {
      requireMember(state, guildId, userId);
      const tab = state.sheetTabs.find((row) => row.guildId === guildId && String(row.id) === String(tabId));
      if (!tab) fail("intake_tab_missing");
      const intake = state.intakes.find((row) => row.id === tab.intakeId);
      if (!intake || intake.status !== "committed") fail("intake_forbidden");
      return {
        id: tab.id,
        tabName: tab.tabName,
        area: tab.area,
        calcRole: tab.calcRole || "none",
        cells: tab.cells.slice(0, 200),
      };
    },
    async listRosterProposals(intakeId, userId, guildId) {
      const intake = state.intakes.find(
        (row) => row.id === intakeId && (!guildId || row.guildId === guildId),
      );
      if (!intake) fail("intake_not_found");
      requireOperator(state, intake.guildId, userId);
      return publicIntake(intake, state.sheetTabs, state.rosterProposals, state.intakeCharacters).roster;
    },
    async decideRosterProposal({ id, accept, actorId, guildId }) {
      const proposal = state.rosterProposals.find((row) => String(row.id) === String(id));
      if (!proposal || (guildId && proposal.guildId !== guildId)) fail("intake_not_found");
      requireOperator(state, proposal.guildId, actorId);
      if (proposal.status !== "proposed") fail("intake_roster_decided");
      proposal.status = accept ? "accepted" : "rejected";
      proposal.decidedBy = actorId;
      let characterId = state.intakeCharacters.find(
        (row) => row.guildId === proposal.guildId && row.name === proposal.name,
      )?.id;
      if (accept && !characterId) {
        characterId = `c-intake-${proposal.id}`;
        state.intakeCharacters.push({
          id: characterId,
          guildId: proposal.guildId,
          name: proposal.name,
        });
      }
      return {
        ok: true,
        status: proposal.status,
        characterId: accept ? characterId : null,
      };
    },
    async startTemplate({ guildId, actorId }) {
      requireOperator(state, guildId, actorId);
      state.templateStarted[guildId] = true;
      if (!state.policies[guildId]) {
        state.policies[guildId] = { splitMethod: "equal_split", params: { template_started: true } };
      } else {
        state.policies[guildId].params = {
          ...(state.policies[guildId].params || {}),
          template_started: true,
        };
      }
      return { ok: true, templateStarted: true };
    },
  };
}
