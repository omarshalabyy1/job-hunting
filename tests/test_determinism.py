"""The determinism rules of docs/run-policy.md, checked on the source: same inputs, same rows in the same order."""
import ast
import re
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "job_hunting"
# a key that ends ORDER BY must make the order total: a primary key, or a unique pair's last column
UNIQUE_TAIL = re.compile(r"(?:^|\.)(?:job_id|id|posting_id|message_id|label|user_id|skill|token|step)(?:\s+(?:ASC|DESC))?$")
STEP_RUN_TAIL = re.compile(r"started_at(?:\s+(?:ASC|DESC))?$")  # core.step_run: PRIMARY KEY (step, started_at)
# Claude calls that are not schema-checked, each with its reason
FREE_TEXT_CALLS = {("outreach.py", "create"): "web research with tools; its text is reviewed by Omar before any send"}


def strings():
    for f in sorted(PKG.rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                yield f, n.lineno, n.value


def test_picking_queries_have_a_total_order():
    loose = []
    for f, line, sql in strings():
        if not re.search(r"\bSELECT\b", sql) or not re.search(r"\bLIMIT\b|DISTINCT ON", sql):
            continue
        for m in re.finditer(r"ORDER BY (.*?)(?=\bLIMIT\b|\)\s*\w|$)", sql, re.S):
            last = m.group(1).strip().rstrip(",").split(",")[-1].strip()
            step_run = "core.step_run" in sql and STEP_RUN_TAIL.search(last)
            if not UNIQUE_TAIL.search(last) and not step_run and "count(*" not in m.group(1):
                loose.append(f"{f.name}:{line}: ORDER BY ... {last}")
    assert not loose, "add a unique tie key (normally the id) last:\n" + "\n".join(loose)


def test_free_models_run_at_temperature_zero():
    assert '"temperature": 0' in (PKG / "llm.py").read_text(encoding="utf-8")


def test_claude_answers_are_schema_checked():
    free = set()
    for f in sorted(PKG.rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Attribute) and n.attr == "create" and isinstance(n.value, ast.Attribute) and n.value.attr == "messages":
                free.add((f.name, "create"))
    assert free <= set(FREE_TEXT_CALLS), f"use messages.parse with a pydantic schema, or list the call with its reason: {free - set(FREE_TEXT_CALLS)}"
