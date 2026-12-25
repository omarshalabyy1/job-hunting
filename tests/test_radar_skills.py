"""The radar skills and the code say the same thing: a command a skill names exists, a command the code has is in the Haiku
table, and every file a skill sends the reader to is there. A skill that drifts from the code fails here, not in a run."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
RADAR = sorted((SKILLS / "job-hunting").rglob("*.md")) + [SKILLS / "radar-haiku" / "SKILL.md"]
COMMANDS = set(re.findall(r'cmd == "(\w+)"', (ROOT / "job_hunting" / "radar.py").read_text(encoding="utf-8")))


def named(text: str) -> set[str]:
    """The radar commands a skill tells its reader to run: `radar eta`, `R eta`, `... job_hunting.radar eta`."""
    return set(re.findall(r"`(?:R|radar|\S+ -m job_hunting\.radar) (\w+)[^`]*`", text))


def test_every_command_a_skill_names_exists():
    wrong = {f"{path.relative_to(SKILLS)}: {c}" for path in RADAR for c in named(path.read_text(encoding="utf-8")) - COMMANDS}
    assert not wrong


def test_the_haiku_table_has_every_command():
    assert named((SKILLS / "radar-haiku" / "SKILL.md").read_text(encoding="utf-8")) == COMMANDS


def test_every_link_of_a_skill_opens_a_file():
    broken = {f"{path.relative_to(SKILLS)}: {link}" for path in RADAR
              for link in re.findall(r"\]\((?!https?:|#)([^)#\s]+)", path.read_text(encoding="utf-8")) if not (path.parent / link).exists()}
    assert not broken
