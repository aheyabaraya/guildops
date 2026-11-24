function asHash(value) {
  if (Buffer.isBuffer(value)) return value;
  if (value instanceof Uint8Array) return Buffer.from(value);
  if (typeof value === "string") return Buffer.from(value, "hex");
  if (value?.type === "Buffer" && Array.isArray(value.data)) return Buffer.from(value.data);
  const err = new Error("intake_bad_hash");
  err.code = "intake_bad_hash";
  throw err;
}

function hexOf(value) {
  if (!value) return "";
  if (typeof value === "string") return value.replace(/^\\x/i, "");
  return Buffer.from(value).toString("hex");
}

const ROSTER_NAME = /명단|길드원|전투력/;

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

function mapTab(row) {
  return {
    id: Number(row.id),
    tabIndex: Number(row.tab_index),
    tabName: row.tab_name,
    area: row.area,
    proposedArea: row.proposed_area,
    cells: row.cells,
    tabHash: hexOf(row.tab_hash),
  };
}

export function intakePostgresMethods(asUser) {
  return {
    async createIntake({ guildId, actorId, fileName, workbookHash, tabs }) {
      return asUser(actorId, async (tx) => {
        const created = await tx`
          insert into guildops_v07.sheet_intakes (
            guild_id, workbook_hash, file_name, status, created_by
          ) values (
            ${guildId}::uuid,
            ${asHash(workbookHash)},
            ${fileName || "workbook.xlsx"},
            'preview',
            ${actorId}::uuid
          )
          returning id, guild_id, file_name, status, workbook_hash, committed_at
        `;
        const intake = created[0];
        const list = Array.isArray(tabs) ? tabs : [];
        for (const [index, tab] of list.entries()) {
          const proposed = tab.proposedArea || tab.area || "unplaced";
          const area = tab.area || proposed;
          await tx`
            insert into guildops_v07.sheet_tabs (
              guild_id, intake_id, tab_index, tab_name, area, proposed_area, cells, tab_hash
            ) values (
              ${guildId}::uuid,
              ${intake.id}::uuid,
              ${tab.tabIndex ?? index},
              ${tab.name || tab.tabName || ""},
              ${area},
              ${proposed},
              ${tx.json(tab.rows || tab.cells || [])}::jsonb,
              ${asHash(tab.hash)}
            )
          `;
        }
        for (const name of rosterNamesFromTabs(list)) {
          await tx`
            insert into guildops_v07.roster_proposals (guild_id, intake_id, name, status)
            values (${guildId}::uuid, ${intake.id}::uuid, ${name}, 'proposed')
          `;
        }
        const stored = await tx`
          select id, tab_index, tab_name, area, proposed_area, cells, tab_hash
          from guildops_v07.sheet_tabs
          where intake_id = ${intake.id}::uuid
          order by tab_index
        `;
        const roster = await tx`
          select id, name, status from guildops_v07.roster_proposals
          where intake_id = ${intake.id}::uuid
          order by id
        `;
        const tabRows = stored.map(mapTab);
        return {
          id: String(intake.id),
          guildId: String(intake.guild_id),
          fileName: intake.file_name,
          status: intake.status,
          workbookHash: hexOf(intake.workbook_hash),
          committedAt: intake.committed_at,
          unplacedCount: tabRows.filter((tab) => tab.area === "unplaced").length,
          tabs: tabRows,
          roster: roster.map((row) => ({
            id: Number(row.id),
            name: row.name,
            status: row.status,
            characterId: null,
          })),
        };
      });
    },
    async setIntakeArea({ intakeId, tabIndex, area, actorId }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.intake_set_area(
            ${intakeId}::uuid,
            ${Number(tabIndex)}::int,
            ${area},
            ${actorId}::uuid
          )
        `;
        return { ok: true, area };
      });
    },
    async commitIntake({ intakeId, actorId }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.intake_commit(${intakeId}::uuid, ${actorId}::uuid)`;
        return { ok: true, status: "committed" };
      });
    },
    async intakePreview(intakeId, userId) {
      return asUser(userId, async (tx) => {
        const intakes = await tx`
          select id, guild_id, file_name, status, workbook_hash, committed_at
          from guildops_v07.sheet_intakes
          where id = ${intakeId}::uuid
        `;
        const intake = intakes[0];
        if (!intake) {
          const err = new Error("intake_missing");
          err.code = "intake_missing";
          throw err;
        }
        const stored = await tx`
          select id, tab_index, tab_name, area, proposed_area, cells, tab_hash
          from guildops_v07.sheet_tabs
          where intake_id = ${intake.id}::uuid
          order by tab_index
        `;
        const roster = await tx`
          select p.id, p.name, p.status, c.id as character_id
          from guildops_v07.roster_proposals p
          left join guildops_v07.characters c
            on c.guild_id = p.guild_id and c.name = p.name
          where p.intake_id = ${intake.id}::uuid
          order by p.id
        `;
        const tabRows = stored.map(mapTab);
        return {
          id: String(intake.id),
          guildId: String(intake.guild_id),
          fileName: intake.file_name,
          status: intake.status,
          workbookHash: hexOf(intake.workbook_hash),
          committedAt: intake.committed_at,
          unplacedCount: tabRows.filter((tab) => tab.area === "unplaced").length,
          tabs: tabRows,
          roster: roster.map((row) => ({
            id: Number(row.id),
            name: row.name,
            status: row.status,
            characterId: row.character_id ? String(row.character_id) : null,
          })),
        };
      });
    },
    async listSourceTabs(guildId, userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select t.id, t.tab_name, t.area, t.tab_index
          from guildops_v07.sheet_tabs t
          join guildops_v07.sheet_intakes i
            on i.id = t.intake_id and i.guild_id = t.guild_id
          where t.guild_id = ${guildId}::uuid
            and i.status = 'committed'
          order by t.id
        `;
        return rows.map((row) => ({
          id: Number(row.id),
          tabName: row.tab_name,
          area: row.area,
          tabIndex: Number(row.tab_index),
        }));
      });
    },
    async sourceTab(guildId, tabId, userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select t.id, t.tab_name, t.area, t.cells
          from guildops_v07.sheet_tabs t
          join guildops_v07.sheet_intakes i
            on i.id = t.intake_id and i.guild_id = t.guild_id
          where t.guild_id = ${guildId}::uuid
            and t.id = ${Number(tabId)}
            and i.status = 'committed'
        `;
        const row = rows[0];
        if (!row) {
          const err = new Error("intake_tab_missing");
          err.code = "intake_tab_missing";
          throw err;
        }
        const cells = Array.isArray(row.cells) ? row.cells.slice(0, 200) : [];
        return {
          id: Number(row.id),
          tabName: row.tab_name,
          area: row.area,
          cells,
        };
      });
    },
    async listRosterProposals(intakeId, userId) {
      const preview = await this.intakePreview(intakeId, userId);
      return preview.roster;
    },
    async decideRosterProposal({ id, accept, actorId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select id, guild_id, name, status
          from guildops_v07.roster_proposals
          where id = ${Number(id)}
        `;
        const proposal = rows[0];
        if (!proposal) {
          const err = new Error("intake_roster_missing");
          err.code = "intake_roster_missing";
          throw err;
        }
        if (proposal.status !== "proposed") {
          const err = new Error("intake_roster_decided");
          err.code = "intake_roster_decided";
          throw err;
        }
        const next = accept ? "accepted" : "rejected";
        await tx`
          update guildops_v07.roster_proposals
          set status = ${next}, decided_by = ${actorId}::uuid
          where id = ${proposal.id}
        `;
        let characterId = null;
        if (accept) {
          const existing = await tx`
            select id from guildops_v07.characters
            where guild_id = ${proposal.guild_id}::uuid
              and name = ${proposal.name}
            limit 1
          `;
          if (existing[0]) {
            characterId = String(existing[0].id);
          } else {
            const inserted = await tx`
              insert into guildops_v07.characters (game_id, guild_id, name)
              select g.game_id, g.id, ${proposal.name}
              from guildops_v07.guilds g
              where g.id = ${proposal.guild_id}::uuid
              returning id
            `;
            characterId = inserted[0] ? String(inserted[0].id) : null;
          }
        }
        return { ok: true, status: next, characterId };
      });
    },
    async startTemplate({ guildId, actorId }) {
      return asUser(actorId, async (tx) => {
        await tx`
          insert into guildops_v07.guild_policies (guild_id, split_method, params)
          values (
            ${guildId}::uuid,
            'equal_split',
            ${tx.json({ template_started: true })}::jsonb
          )
          on conflict (guild_id) do update
          set params = coalesce(guildops_v07.guild_policies.params, '{}'::jsonb)
            || ${tx.json({ template_started: true })}::jsonb
        `;
        return { ok: true, templateStarted: true };
      });
    },
  };
}
