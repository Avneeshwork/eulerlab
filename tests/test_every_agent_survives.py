"""Every agent, on a bare machine: no data, no internet, no model, no keys.

It must finish and say what it is waiting for. An agent that crashes here is an
agent that dies on the first morning something is missing. The first run of this
drill (2026-12-24) found the data agent ended by one missing key, and the stock
research agent reporting a missing file as a bug.

A new agent is tested as soon as its file is in `config/agents/`. Each runs in its
own process, in a copy of the settings and cards, because some write cards and commit.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
AGENTS = sorted(p.stem for p in (REPO / "config" / "agents").glob("*.yaml"))
COPIED = ("config", "hypotheses", "docs", "research")
FILES = ("mandate.yaml", "pyproject.toml", "CLAUDE.md", "STATE.md", "TASKS.md")

RUN = """
import sys, time
time.sleep = lambda seconds: None  # a polite retry waits; nothing here will answer
from eulerlab.agents import runtime
sys.argv = ["runtime", sys.argv[1]]
runtime.main()
"""


@pytest.fixture(scope="module")
def desk(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("bare_machine")
    for name in COPIED:
        shutil.copytree(REPO / name, root / name)
    for name in FILES:
        shutil.copy(REPO / name, root / name)
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "start"]):
        who = ["-c", "user.name=drill", "-c", "user.email=drill@localhost"]
        subprocess.run(["git", *who, *args], cwd=root, check=True, capture_output=True)
    return root


@pytest.mark.parametrize("name", AGENTS)
def test_an_agent_on_a_bare_machine_says_what_it_waits_for(
    name: str, desk: Path, tmp_path: Path
) -> None:
    keys = ("KEY", "TOKEN", "SECRET", "PASSWORD", "DATABASE_URL")
    env = {k: v for k, v in os.environ.items() if not any(word in k.upper() for word in keys)}
    dead = "http://127.0.0.1:9"  # nothing listens there
    env |= dict.fromkeys(("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"), dead)
    env |= {
        "EULERLAB_DATA_DIR": str(tmp_path),
        "EULERLAB_NO_CLOUD": "1",
        "PYTHONPATH": str(REPO / "src"),
    }
    done = subprocess.run(
        [sys.executable, "-c", RUN, name],
        cwd=desk,
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    saved = sorted((tmp_path / "agents" / name).glob("*/output.json"))
    assert saved, f"{name} left no output:\n{done.stderr[-2000:]}"
    out = json.loads(saved[-1].read_text(encoding="utf-8"))
    assert out["status"] in ("ok", "refused"), f"{name}: {out['summary']}\n{out['notes'][-1:]}"
    assert out["summary"].strip()
    assert "Traceback" not in out["summary"] and str(tmp_path) not in out["summary"]
