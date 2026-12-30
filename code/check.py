"""Local sample checks. No AWS credentials required."""
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parent
workflow = json.loads((root / "workflow.json").read_text())
states = workflow["States"]
assert workflow["StartAt"] in states
for state in states.values():
    for link in [state, *state.get("Choices", [])]:
        for key in ("Next", "Default"):
            if key in link:
                assert link[key] in states
for batch, expected in {"valid": [], "null": [4], "duplicate": [5], "invalid": [6]}.items():
    path = root.parent / "data/incoming/tickets" / ("batch=" + batch) / ("dataset-" + batch + ".csv")
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 100
    checks = [all(x["question"] is not None for x in rows), all(x["question"] for x in rows),
              all(x["answer"] is not None for x in rows), all(x["answer"] for x in rows),
              len(set(x["ticket_id"] for x in rows)) == len(rows),
              all(x["category"] in ("delivery", "billing", "support") for x in rows), len(rows) >= 100]
    failed = [n for n, ok in enumerate(checks, 1) if not ok]
    assert failed == expected
    print(batch, len(rows), failed)
