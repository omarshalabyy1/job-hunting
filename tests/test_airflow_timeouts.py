"""Timeouts that a busy laptop must not trip (2026-12-24).

A task asks Airflow's own server before it starts, and gives up after the client's timeout (5 s by default): four tasks
failed unrun with httpx.ReadTimeout. The compose file gives it longer. The hourly applications tasks read a backlog of
mail after a missed hour (63 new emails took 177 s): two runs hit their 300 s."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "docker-compose.yml"
DAG = ROOT / "dags" / "job_hunting.py"


def test_a_task_waits_at_least_a_minute_for_airflows_own_server():
    env = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["airflow"]["environment"]
    assert float(env["AIRFLOW__WORKERS__EXECUTION_API_TIMEOUT"]) >= 60


def test_the_applications_tasks_get_ten_minutes():
    block = DAG.read_text(encoding="utf-8").split('dag_id="job_hunting_applications"')[1].split('step("track_applications")')[0]
    assert int(re.search(r'execution_timeout": timedelta\(seconds=(\d+)\)', block).group(1)) >= 600


def test_the_scheduler_starts_only_once_airflows_own_server_answers():
    # 2026-12-25: the scheduler was up 11 s before the server, so the first task after a start failed unrun (connection refused)
    command = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["airflow"]["command"]
    server, answers, scheduler = (command.index(part) for part in
                                  ("airflow api-server", "until curl -sf", "airflow scheduler"))
    assert server < answers < scheduler


def test_publish_is_tried_again_when_neon_drops_the_connection():
    line = next(x for x in DAG.read_text(encoding="utf-8").splitlines() if 'step("publish"' in x)
    assert int(re.search(r"retries=(\d+)", line).group(1)) >= 2 and "retry_delay" in line
