# GuildOps AX | Next face and SQL settlement v0.6

**Date:** 2026-11-23 | **Status:** design addendum (does not overwrite v0.4 or v0.5 bodies) | **Decisions:** D44, D45, D47  
**Look:** D47. Each page follows its capture in `sources/references/UX_FLOW_RESEARCH.md`. D46 paper-only polish is withdrawn. Logos and the Toss SDK stay out (D35).  
**Owner of look:** human, by the captures already in `sources/references/ui-captures/`  
**Build order:** `goals/next-sql-face.md`  
**Prior:** `sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md`  
**Machine version:** foundation `0.2.8`. Mapping contract `0.1.0-unapproved`.

This addendum is written in **English** so implementers and models keep the stack split sharp. On-screen product copy stays Korean 해요체 (`DASHBOARD_SPEC.md`).

This file **splits the implementation stack.** The 7-day slots, game essentials, merged sheets, and connect-only sheet I/O from v0.5 stay locked. Plan 10 put a local Next face in `face/`. It does not read `dashboard_view` yet, and Postgres functions do not exist yet. No public URL. Do not create a Vercel project here.

---

## 00. What this addendum locks

Through v0.5 the product home is HTML strings in `service/web.py`. Amount math, approve split, ledger post, and dashboard read live in the same Python process on SQLite (or DualConn cache).

If face, money, and sheet parsing share one file, slot rules are hard to keep while changing the face, and money rules are hard to enforce in the database.

Three stack sentences. Implementation that breaks them fails.

1. **Face is Next.js.** Local first. `service/web.py` HTML strings leave the product face.
2. **Amount math, approver-must-differ, ledger post, and `dashboard_view` reads are Postgres** on `ax-guildops`.
3. **Python is xlsx/sheet adapters, mapping contract check, and the Grok chatbot pack.** It does not paint the product HTML.

SQLite and DualConn CLI stay local-only. Default `serve` is still SQLite today. Target truth is `ax-guildops`.

Page chrome: D47 captures (Splitwise shell, expense rows, Crisp panel). Desktop web. D46 paper tokens are withdrawn.

---

## 01. Locks kept from v0.5

The four v0.5 lock sentences and D31–D37 stay. This addendum does not change slots.

1. Product home is the **7-day dashboard + chatbot**.
2. Game essentials: **roster, combat power, attendance, points, sale price, share, bank, review**.
3. Destination sheets are the **five merged tabs** (roster, this week, contribution, bank, review), not original workbook tabs.
4. The sheet opens **only on first connect and on record**. Reads hit the DB.

Adopted ops locks stay: D14 input cells, D15 guild remainder, D16 operator drafts / other approver / member read, D27 dashboard+chatbot, D35 해요체 and no Toss assets/SDK, D41 DualConn local CLI, D42 PR docs, D43 `sources/` homes.

Slot spec: `sources/docs/DASHBOARD_SPEC.md`. Tabs hide slots; do not stack every table. Members have no tonight form and no draft amounts.

---

## 02. Stack split

```mermaid
flowchart LR
  face["Next face local"]
  json["dashboard_view JSON"]
  money["Postgres ax-guildops"]
  py["Python adapters contract chat"]

  face --> json --> money
  py -->|"sheet proposal"| money
  py -->|"slot summary"| face
```

| Layer | Does | Does not |
| --- | --- | --- |
| Next face | Paint 7-day slots. Role flows. Korean 해요체. Tabs hide slots. Chat launcher overlay | Divide money. Parse sheets. Public deploy |
| Postgres | `equal_split`, guild remainder, `approver_must_differ`, ledger post, `dashboard_view` read | Paint HTML. Treat mapping proposals as posted amounts |
| Python | `adapters/zeus` · `lordsnine` · `hit2`, `check/check_mapping_proposal.py`, Grok packs | Stack product HTML strings. Approve amounts |

Do not claim current `web.py` / memory SQLite / DualConn already is this target. Move order: `goals/next-sql-face.md`.

A Vercel project is created only after local Next keeps `DASHBOARD_SPEC.md`. Plans 10–12 do not create it.

---

## 03. Role flows (not pixels)

Flows stay in the research note. Page layout is the D47 capture table in `sources/references/UX_FLOW_RESEARCH.md`. Desktop web. Toss/Kakao app screens are flow-only. Do not reduce a capture to one sentence and draw a different page.

### Member

1. Large numbers first: my share, my bank, this-week attendance count. Posted amounts only. (Splitwise web glance)
2. Chatbot is not a layout column. **Bottom-right launcher → floating panel** (Intercom Messenger, Crisp Widget). Body of “why” is the history table.
3. This-week raids show whether I attended. No equal-split form.
4. Roster / this week / contribution / bank are **tabs**. Do not stack tables.
5. Import alone is not history. Empty attendance is not absence.
6. Officer work UI is not the member home.

### Treasurer

1. If no sheet, **connect once**. Load is not save.
2. Tonight’s **body is the attendance roster**. Sale price is one field. Draft sits under that card. (Raid-Helper web, WowAudit roster)
3. Default split is equal. Draft does not hit the bank.
4. Member large numbers and history change only after a different person approves and post.

### Approver

1. Sees draft numbers and evidence. No equal-split form.
2. Same person as creator is rejected. Copy: “초안을 만든 사람은 승인할 수 없습니다.”
3. After approve and post, ledger gets share credits and guild remainder.

No entry bottom sheet, no forced extra CTA. No Toss logo, icons, or SDK.

---

## 04. Open items

| Item | Status |
| --- | --- |
| Information order | D45. Large numbers + chat launcher / roster body / history table as why |
| Look | D47 captures. Do not paste logos or Linear/Vercel/Attio. D46 paper tokens are withdrawn |
| Local Next app | Plan 10. `face/`. `./bin/guildops-face` binds 127.0.0.1 |
| `dashboard_view` JSON | Plan 11. No entry point yet |
| Postgres `equal_split` | Plan 12. No functions yet |
| Retire `web.py` HTML | After 10–12. Local `serve` still runs today |
| Vercel project | After local Next keeps slots. Do not create now |
| Public URL | None |
| Discord login | Separate item after human approval |

---

## 05. Implementation gates

- No nicknames, xlsx, or tokens in the repo.
- Member face with tonight form or draft amounts = fail.
- Bank and raids stacked as tables on one page = fail. Use tabs.
- Missing combat slot = fail.
- Opening the sheet on every GET = fail.
- Next or the model dividing money = fail.
- Tests call shipped entry points. Do not reimplement expected values in the test.
- Agent picking a new visual system or cloning an off-job product UI = fail.
- Claiming this addendum created a public URL, Vercel project, or measured metrics = fail.

Finished 01–09: `goals/archive/plans/README.md`. Open plans: `goals/next-sql-face.md`. Next hand: `NEXT.md`.
