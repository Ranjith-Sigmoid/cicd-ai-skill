#!/usr/bin/env python3
"""Apply a severity policy to scanner output (Trivy JSON, Snyk JSON or SARIF).

Policy file (YAML):
    thresholds: {critical: block, high: block, medium: warn, low: report}
    ignore:     [{id: CVE-2024-0001, until: 2026-12-31, reason: "..."}]

Actions: block -> exit 1, warn -> printed as WARN, report -> printed as INFO.
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, load_yaml_module  # noqa: E402

LEVELS = ("critical", "high", "medium", "low", "unknown")
DEFAULT_POLICY = {"critical": "block", "high": "block", "medium": "warn", "low": "report", "unknown": "report"}


def sarif_severity(result, rules):
    props = result.get("properties") or {}
    score = props.get("security-severity") or (rules.get(result.get("ruleId"), {}).get("properties") or {}).get("security-severity")
    if score is not None:
        s = float(score)
        return "critical" if s >= 9 else "high" if s >= 7 else "medium" if s >= 4 else "low"
    return {"error": "high", "warning": "medium", "note": "low"}.get(result.get("level"), "unknown")


def findings_from(data):
    out = []
    if isinstance(data, dict) and "Results" in data:  # Trivy
        for r in data.get("Results") or []:
            for v in r.get("Vulnerabilities") or []:
                out.append((v.get("VulnerabilityID"), v.get("Severity", "UNKNOWN").lower(),
                            "%s %s (%s)" % (v.get("PkgName"), v.get("InstalledVersion"), r.get("Target"))))
            for m in r.get("Misconfigurations") or []:
                if m.get("Status", "FAIL") == "FAIL":
                    out.append((m.get("ID"), m.get("Severity", "UNKNOWN").lower(),
                                "%s (%s)" % (m.get("Title"), r.get("Target"))))
            for s in r.get("Secrets") or []:
                out.append((s.get("RuleID"), s.get("Severity", "UNKNOWN").lower(), "secret in %s" % r.get("Target")))
        return out, "trivy"
    if isinstance(data, dict) and "runs" in data:  # SARIF
        for run in data["runs"]:
            rules = {r.get("id"): r for r in ((run.get("tool") or {}).get("driver") or {}).get("rules", [])}
            for res in run.get("results") or []:
                out.append((res.get("ruleId"), sarif_severity(res, rules),
                            ((res.get("message") or {}).get("text") or "")[:120]))
        return out, "sarif"
    items = data if isinstance(data, list) else [data]
    if all(isinstance(i, dict) and "vulnerabilities" in i for i in items):  # Snyk (one or many projects)
        for i in items:
            for v in i["vulnerabilities"]:
                out.append((v.get("id"), str(v.get("severity", "unknown")).lower(),
                            "%s@%s" % (v.get("packageName"), v.get("version"))))
        return out, "snyk"
    raise ValueError("unrecognised report format (expected Trivy JSON, Snyk JSON or SARIF)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reports", nargs="+")
    ap.add_argument("--policy", help="policy YAML (defaults: critical/high block)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    policy, ignore = dict(DEFAULT_POLICY), {}
    if args.policy:
        yaml = load_yaml_module()
        doc = yaml.safe_load(open(args.policy)) or {}
        for k, v in (doc.get("thresholds") or {}).items():
            if k.lower() not in LEVELS or v not in ("block", "warn", "report"):
                print("invalid policy entry %s: %s" % (k, v), file=sys.stderr)
                return 4
            policy[k.lower()] = v
        today = datetime.date.today()
        for item in doc.get("ignore") or []:
            until = item.get("until")
            if until and datetime.date.fromisoformat(str(until)) < today:
                continue  # expired exceptions stop applying
            ignore[item["id"]] = item.get("reason", "")
    report = Report("severity-gate")
    counts = {lvl: 0 for lvl in LEVELS}
    for path in args.reports:
        try:
            data = json.load(open(path))
            items, fmt = findings_from(data)
        except (OSError, ValueError) as exc:
            report.add("ERROR", "GATE000", path, "cannot read report: %s" % exc)
            continue
        for fid, sev, desc in items:
            sev = sev if sev in LEVELS else "unknown"
            if fid in ignore:
                report.add("INFO", "GATE-IGNORED", fid, "%s ignored: %s" % (desc, ignore[fid]))
                continue
            counts[sev] += 1
            action = policy[sev]
            label = {"block": "ERROR", "warn": "WARN", "report": "INFO"}[action]
            report.add(label, "GATE-%s" % sev.upper(), fid or "?", "%s [%s, policy=%s]" % (desc, fmt, action))
    print("SUMMARY: " + " ".join("%s=%d" % (k, counts[k]) for k in LEVELS))
    print("POLICY: " + " ".join("%s=%s" % (k, policy[k]) for k in LEVELS))
    return report.emit(args.json, quiet_info=False)


if __name__ == "__main__":
    sys.exit(main())
