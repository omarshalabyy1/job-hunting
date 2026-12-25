#!/usr/bin/env bash
# A hands-off radar check by a Haiku session: status, run, wait, review, through skill radar-haiku only.
# Omar starts it (bash scripts/haiku_run.sh); putting it in Task Scheduler is his host setting (docs/run-policy.md).
# The answer goes to output/haiku-runs/<date>.md. The session may run only `.venv/Scripts/python -m job_hunting.radar`.
set -euo pipefail
cd "$(dirname "$0")/.."
out="$(.venv/Scripts/python -c "from job_hunting.config import OUTPUT; print(OUTPUT.as_posix())")/haiku-runs"  # the OUTPUT folder .env names
mkdir -p "$out"
claude -p --model claude-haiku-5-5 \
  --allowedTools "Bash(.venv/Scripts/python -m job_hunting.radar:*)" \
  "Follow .claude/skills/radar-haiku/SKILL.md for 'run the radar': run, then follow each NEXT command until a tell-Omar line, FAIL or STOP. Then report the last RESULT and NEXT lines and the lines above them." \
  | tee "$out/$(date +%F).md"
