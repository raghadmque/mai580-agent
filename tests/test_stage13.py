import json


def test_testset_is_valid():
    cases = [json.loads(l) for l in open("eval/testset.jsonl")]
    assert len(cases) >= 40
    assert all({"id", "input", "route", "tools", "reference"} <= c.keys() for c in cases)
