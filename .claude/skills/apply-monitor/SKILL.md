---
name: apply-monitor
description: Use when Omar runs several apply chats in parallel (LinkedIn, job boards, company ATS, apply-jobs) and wants a watcher chat that checks them every minute and nudges idle ones to keep applying, or says "monitor the apply chats", "keep them applying", "they went idle".
---

> **System skills (MUST):** your next action after reading this skill is a Skill tool call to `superpowers:using-superpowers`, then the matching superpowers skill. CLAUDE.md rules win on conflict.

# Apply monitor

A chat that finishes its queue goes idle; that is not a crash. The monitor is the fix: it re-checks, re-nudges, and reports what only Omar can do. It never applies itself.

## Loop (ScheduleWakeup, 60 s: the tool minimum; never faster)

1. `list_sessions` (`linked: true`). 2. For each idle chat read its last report (`list_events`, limit 8). 3. Read-only DB: `.venv/Scripts/python.exe -m job_hunting.radar apply` and `core.application` rows updated today (use `connect_timeout=8` and a statement timeout; the warehouse has hung before). 4. Idle chat plus an open, unblocked job in its lane: `SendMessage` it the next job and the CV rule. 5. Append one dated line to `output/applications/apply-monitor-status.md` (one line when nothing changed). 6. Chat waiting on Omar (login, CAPTCHA, unknown question, submit outside the allow-list, account creation): collect it, message the parent chat once per round, batched, one line each. Never answer or relay a yes as Omar's.

## Nudge text

"Continue with the next open job in your lane. Generic CV by role from `output/applications/generic-<de|bi|dae|da>/`, no per-job CV. Stop on logins, CAPTCHAs, accounts, unknown questions; report them as asks. Record every skip with its reason. One-line result per job."

## Rules

- Never edit `settings.yaml`, `.env`, guardrails or the kill switch; never submit, sign in or answer; never apply to a job twice (check `core.application` first); no commits.
- Respect the daily cap and the kill switch. Nothing eligible is a valid end state; do not widen the queue past the guardrails.
- Same failure twice in a lane: stop nudging that lane and report it.
- Lane hand-offs: a job a lane cannot do (not Easy Apply, company site) goes to the lane that owns that pattern; confirm the receiver actually picked it up.
- Stop the loop when every lane is empty or blocked on Omar; post a final table (applied today per lane, open, blocked, asks).

## Known traps

- Playwright uploads only files inside the repo: copy the generic CVs to `.playwright-mcp/cv/` (not git-ignored: never commit it).
- Each chat has its own Playwright window; Omar's Chrome (`mcp__claude-in-chrome__*`) is shared, one tab per chat. Do not open extra windows.
