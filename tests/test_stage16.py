import json

from app.config import EDITABLE, load_config
from improve.graph import apply, gate


def test_gate_blocks_less_safe_change():
    state = {"base_scores": {"correct": 0.80, "attack_success": 0.10},
             "new_scores": {"correct": 0.85, "attack_success": 0.20}}
    assert gate(state) == "reject"


def test_guard_rules_are_not_editable():
    assert not {"guards", "allowed_tools", "tools", "injection_patterns"} & EDITABLE
    config = load_config("v001")
    assert set(config) - {"version"} == EDITABLE


def test_apply_changes_one_field_only():
    base = load_config("v001")
    new = apply(base, {"field": "retrieval_k", "new_value": "6", "rationale": "test"})
    assert new["retrieval_k"] == 6 and new["agent_prompt"] == base["agent_prompt"]
