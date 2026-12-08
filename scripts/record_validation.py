#!/usr/bin/env python3
"""Copy a validate_artifacts.py report into deployment-plan.yaml.

Sets validation.results (check, target, status, detail, tool) and
validation.report, so consent.py authorize and validate_plan.py see the real
outcome. Findings stay in the report file, not the plan.

Usage: run.sh record_validation.py <deployment-plan.yaml> <report.json> [<report.json> ...]

Several reports (e.g. one per area from `validate_artifacts.py --only`) are
merged: results are keyed by (check, target); a later report replaces an
earlier one for the same key. Pass a fresh full-repo report last to be sure.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    import yaml
    plan_path, reports = argv[0], argv[1:]
    plan = common.load_yaml(plan_path)
    merged = {}
    for rp in reports:
        for r in common.load_json(rp).get("results", []):
            row = {k: r.get(k) for k in ("check", "target", "status", "detail", "tool") if r.get(k) is not None}
            merged[(row.get("check"), row.get("target"))] = row
    results = list(merged.values())
    base = os.path.dirname(os.path.abspath(plan_path))
    v = plan.setdefault("validation", {"required_checks": []})
    v["results"] = results
    v["report"] = ", ".join(os.path.relpath(r, base) for r in reports)
    with open(plan_path, "w") as fh:
        yaml.safe_dump(plan, fh, sort_keys=False, default_flow_style=False)
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(json.dumps({"ok": True, "reports": len(reports), "recorded": len(results), "counts": counts}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
