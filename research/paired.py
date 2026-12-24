"""Conservative paired comparison. Caller supplies reference labels, never a self-score."""
from collections import defaultdict


def compare(samples, required=("dev", "acceptance")):
    groups = defaultdict(lambda: dict(cases=0, labels=0, baseline=0, candidate=0, lost=0, extra=0))
    seen = set()
    for identity, split, labels, old, new in samples:
        if not identity or identity in seen or split not in required:
            raise ValueError("Duplicate or unknown comparison sample")
        seen.add(identity)
        group = groups[split]
        group["cases"] += 1
        group["labels"] += len(labels)
        group["baseline"] += len(labels & old)
        group["candidate"] += len(labels & new)
        group["lost"] += len((labels & old) - new)
        group["extra"] += len(new - labels)
    if any(not groups[k]["labels"] for k in required):
        decision = "BLOCKED"
    elif any(g["lost"] for g in groups.values()):
        decision = "FAIL"
    elif any(g["extra"] for g in groups.values()):
        decision = "PARTIAL"
    elif all(g["candidate"] > g["baseline"] for g in groups.values()):
        decision = "PASS"
    else:
        decision = "REJECTED"
    return dict(decision=decision, splits=dict(groups))
