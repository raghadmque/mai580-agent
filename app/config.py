"""Stage 16: every value the improvement loop may change lives in a versioned config file
(config/v001.json, v002.json, ...). config/active.txt names the version the app uses.
Tool code, allowlists and guard rules are NOT here: only a human changes those."""
import json
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
EDITABLE = {"agent_prompt", "router_descriptions", "retrieval_k", "max_retries"}


def active_version() -> str:
    return (CONFIG_DIR / "active.txt").read_text().strip()


def load_config(version: str = None) -> dict:
    return json.loads((CONFIG_DIR / f"{version or active_version()}.json").read_text())


CURRENT = load_config()      # read by the nodes at call time; build_graph(config) replaces it


def use(config: dict):
    CURRENT.clear()
    CURRENT.update(config)
