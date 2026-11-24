# Plan 10 — local Next face

Archived 2026-11-23. Development finished in `face/`. Current behavior: `sources/docs/FUNCTIONAL_SPEC.md`. Next plan: `goals/plans/11-json-api.md`.

The body below is the plan as written. It is not the current hand. D47 withdrew the “do not import another product’s UI / paper tokens only” lines in this body. Current page layout is `sources/references/UX_FLOW_RESEARCH.md`.

**Status: done.** Layout order is D45. Color and type: polish the existing layout (D46), do not import another product’s UI. Work unit `next_face`. Prerequisites: v0.5 slots, D44 stack, D45 axes, D46 polish.

## Constraints for this session

- Product face is Next.js. Local first. `service/web.py` HTML still exists. This plan does not delete it. Retirement is after 12.
- CSS is CSS modules or plain CSS with custom properties. Do not invent a new design system. Start from the paper-tone mock in `sources/references/ux-select.html` (large type, thin rules, no gray card stack).
- Do not hand an empty HTML file to a model and ask it to “make it pretty.” That yield is stiff gray cards. Design input is: D45 layout, D46 tokens in `ux-select.html`, in-scope captures (Splitwise, Stripe numbers, Crisp panel), and CSS custom properties. Optional later: Figma/Penpot for look; HTML/Next for structure and motion. HTML alone is not the design system.
- Slots: `sources/docs/DASHBOARD_SPEC.md`. Desktop web. Not a mobile-app layout.
- D45: member home = large numbers + chatbot launcher. Treasurer tonight = roster as the body. “Why” = history table as body; chatbot is auxiliary overlay.
- Chatbot is an Intercom/Crisp-style bottom-right launcher and floating panel. It does not push the table.
- Member `tonight` form = fail.
- `/bank` and `/raid` are not separate homes. Tabs hide those slots. Do not stack every table on one page.
- On-screen copy is Korean 해요체. No entry bottom sheet, no forced extra CTA. No Toss assets or SDK.
- No Discord OAuth. Test-role login.
- No nicknames or xlsx in the repo. Synthetic names only.
- Do not create a Vercel project.

## Work

1. Put a local Next app in this repo. Dev server binds this machine only.
2. Slot outline follows DASHBOARD_SPEC order. Empty combat is “아직 연결 전”, not 0.
3. Split member / operator / approver flows per v0.6 section 03.
4. Apply D46 polish (paper background, large number type, thin dividers, green-ink launcher). Human can still retune tokens.
5. Tests: member has no tonight form, combat slot present, bank and raids are tabs. Synthetic fixtures. Call shipped entry points.

## Done

Local operator / member / approver can enter; 7-day window, combat, and large numbers show; member has no equal-split form; original sheet tabs are not the menu; bank and raids are tabs. Not a public URL. JSON is plan 11.
