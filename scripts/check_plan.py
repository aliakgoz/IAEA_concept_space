"""Check the development queue and list runnable work. Never dispatch a job."""

import json
from graphlib import TopologicalSorter
from pathlib import Path


def inspect_plan(plan: dict) -> dict:
    if plan["schema_version"] != 2:
        raise ValueError("Unknown task schema")
    nodes = {}
    parents = {}
    scores = {}

    def visit(item, parent=None):
        key = item["id"]
        if key in nodes:
            raise ValueError(f"Duplicate task {key}")
        nodes[key] = item
        parents[key] = parent
        scores[key] = item.get("priority", scores.get(parent))
        if type(scores[key]) is not int or not 0 <= scores[key] <= 100:
            raise ValueError(f"Invalid priority on {key}")
        for child in item.get("subtasks", []):
            visit(child, key)

    for stage in plan["tasks"]:
        visit(stage)
    starts = {}
    exits = {}
    for key, item in nodes.items():
        parent = parents[key]
        starts[key] = set(item["dependencies"]) | (starts[parent] if parent else set())
        children = {child["id"] for child in item.get("subtasks", [])}
        exits[key] = starts[key] | children | set(item.get("completion_dependencies", []))
        if missing := exits[key] - nodes.keys():
            raise ValueError(f"Unknown task references in {key}: {sorted(missing)}")
    sequence = tuple(TopologicalSorter(exits).static_order())
    completed = {key for key in nodes if nodes[key]["status"] == "completed"}
    ready = []
    blocked = {}
    for key in sequence:
        item = nodes[key]
        status = item["status"]
        if status not in ("pending", "in_progress", "completed", "ready", "blocked"):
            raise ValueError(f"Unknown task status on {key}")
        if status == "completed" and not exits[key] <= completed:
            raise ValueError(f"Unfinished dependencies on {key}")
        if status in ("in_progress", "ready") and not starts[key] <= completed:
            raise ValueError(f"Premature start on {key}")
        if status == "blocked":
            if not item.get("blocker"):
                raise ValueError(f"Missing reason on {key}")
            blocked[key] = item["blocker"]
        if status in ("ready", "in_progress") and not item.get("subtasks"):
            ancestor = parents[key]
            while ancestor:
                if nodes[ancestor]["status"] != "in_progress":
                    raise ValueError(f"Inactive parent for {key}")
                ancestor = parents[ancestor]
            ready.append(key)
    return {"ready": sorted(ready, key=lambda key: (-scores[key], key)),
            "blocked": dict(sorted(blocked.items()))}


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "TASK_QUEUE.json"
    print(json.dumps(inspect_plan(json.loads(path.read_text(encoding="utf-8"))), indent=2))
