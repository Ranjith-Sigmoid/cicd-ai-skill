#!/usr/bin/env python3
"""Copy a validate_artifacts.py report into deployment-plan.yaml.

Sets validation.results (check, target, status, detail, tool) and
validation.report, so consent.py authorize and validate_plan.py see the real
outcome. Findings stay in the report file, not the plan.

Usage: run.sh record_validation.py <deployment-plan.yaml> <validation-report.json>
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    import yaml
    plan_path, report_path = argv
    plan = common.load_yaml(plan_path)
    report = common.load_json(report_path)
    results = []
    for r in report.get("results", []):
        results.append({k: r.get(k) for k in ("check", "target", "status", "detail", "tool") if r.get(k) is not None})
    v = plan.setdefault("validation", {"required_checks": []})
    v["results"] = results
    v["report"] = os.path.relpath(report_path, os.path.dirname(os.path.abspath(plan_path)))
    with open(plan_path, "w") as fh:
        yaml.safe_dump(plan, fh, sort_keys=False, default_flow_style=False)
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(json.dumps({"ok": True, "recorded": len(results), "counts": counts}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
