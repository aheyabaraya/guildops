# GuildOps Reference Analysis — Popular Guild Management Tools

This document consolidates references for reducing treasurer workload, transparent member views, and post-boss distribution visibility. Focused on tools with real adoption (Discord + web dashboard patterns). Derived from the origin conversation with 김병성 and the direction discussion (A → B → D → C).

## Core Tools

### 1. CoGM (Co-Guild Master)
- **Strengths**: Discord-native attendance (voice auto-track), gear OCR from screenshots, DKP ledger, party builder, PvP recap. Free tier with no member limit for many features. Strong for BDO / Throne & Liberty.
- **Relevance to GuildOps**: Screenshot-based recognition (gear/OCR) aligns with preferred "photo only" participant check from the origin chat. Transparent personal dashboards + officer views. Attendance drives rewards.
- **Key flows**: Upload screenshot → roster update; voice channel → attendance; officer pays DKP in one command; member checks balance in Discord or web.
- **Images / previews**:
  - Landing / hero: https://cdn.aiwith.me/s2/screenshot_cogm-app.webp
  - Official: https://cogm.app (roster, DKP, attendance pages)

### 2. GuildManager (ex-TLGM)
- **Strengths**: Multi-game, Discord role sync, voice attendance snapshots, DKP/auctions, loot council, audit logs, guild bank/treasury. Free unlimited members; Core for advanced.
- **Relevance**: "One place for roster, activities, loot history." Member self-service + officer controls. Clear separation of Discord front-door vs dashboard depth. Auditability matches our ledger + correction trade design.
- **Key flows**: Activity post with buttons → signup; /track-activity for voice; /rewards list for balances; dashboard for rules & history.
- **Images / previews**:
  - Discord voice attendance visual: https://guildmanager.app/blog/discord-voice-attendance.webp
  - Dashboard concept: https://guildmanager.app/blog/meet-the-new-guild-manager.webp
  - Loot council visual: https://guildmanager.app/blog/loot-council-vs-dkp.webp

### 3. Raid-Helper
- **Strengths**: Extremely low-friction event signup inside Discord (reaction/button). Widely used as starting point before full tools.
- **Relevance**: Lowest barrier for "who is coming". Useful reference for the absolute minimum participant list-up before adding distribution.

## Mapping to Our Three Core Problems (from origin conversation)

| Problem | CoGM / GuildManager Pattern | GuildOps Direction (A→B→D→C) |
|---------|-----------------------------|-------------------------------------|
| Reduce treasurer work | Auto attendance (voice/PIN/screenshot), one-command payouts, OCR | Local: synthetic list-up → later screenshot AI (D) then Discord code (C) |
| Member easy access to own distribution & bank | Personal dashboard + Discord slash commands for balances/history | Role-based local views already exist; strengthen "my settlement + basis + history" |
| Post-boss clear allocation view | Immediate ledger update + public/role-filtered history | equal_split + approval → transparent bank + per-member line items |

## UI/UX Takeaways for Local Work (A stage)

- **Treasurer (operator)**: Minimal input after list-up (boss + internal price). Big "approve & distribute" action. Audit trail visible.
- **Member**: Own balance, this event's share, participation history, evidence (who approved, source list) in one screen. No need to ask treasurer.
- **Approver**: Review queue with participant list + proposed split before ledger write.
- Visual language: Dark fantasy dashboards with clear tables, status colors, and immediate feedback after action (common in both tools).

## Origin Sheet Insights

From the Google Sheets linked in the origin conversation:
- Boss point tables + weekly reset of "보탐" counts.
- Example distribution: total diamond income → officer cut (e.g. 20%) → remaining split by participation count (equal per attendance).
- Internal prices (내판가) entered manually by treasurer; no market scraping.
- Preference for photo-based check over pure code entry ("코드 시발 저걸 언제해… 무조건 사진임").

## Next Local Steps Suggestion

1. Expand synthetic scenarios (many participants, mixed attendance, officer cut optional, correction cases).
2. Polish role screens so the three problems are visually obvious in a single demo path.
3. Document "done" criteria for Option A (local strengthened demo).

This pack supports the confirmed sequence a-b-d-c and the three concrete problems to solve with both backend and visible UI/UX.
