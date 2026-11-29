#!/usr/bin/env python3
"""Checks for GitHub Actions workflows: syntax, structure, OIDC, secrets, scope guards.

Runs actionlint as well when it is on PATH (see validate-workflows.sh).
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, SECRET_NAME_RE, load_yaml_module, looks_like_placeholder, rel, walk_files  # noqa: E402

yaml = load_yaml_module()

REQUIRED_AKS_VARS = ["AZURE_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_SUBSCRIPTION_ID",
                     "AKS_RESOURCE_GROUP", "AKS_CLUSTER_NAME", "AKS_NAMESPACE", "ACR_NAME"]
FORBIDDEN_CMDS = [
    (re.compile(r"\baz\s+aks\s+create\b"), "creates an AKS cluster (out of scope)"),
    (re.compile(r"\baz\s+aks\s+(delete|update|scale|upgrade|nodepool\s+(add|delete|update|scale))\b"),
     "modifies AKS infrastructure"),
    (re.compile(r"\baz\s+group\s+(create|delete)\b"), "creates/deletes a resource group"),
    (re.compile(r"\baz\s+acr\s+(create|delete)\b"), "creates/deletes a container registry"),
    (re.compile(r"\bterraform\s+(apply|destroy)\b"), "applies infrastructure changes"),
    (re.compile(r"\baz\s+deployment\s+(group|sub)\s+create\b"), "deploys ARM/Bicep infrastructure"),
]
DESTRUCTIVE = [
    (re.compile(r"\bkubectl\s+delete\s+(ns|namespace)\b"), "deletes a namespace"),
    (re.compile(r"\bkubectl\s+delete\b.*--all\b"), "bulk-deletes resources"),
    (re.compile(r"\bhelm\s+(uninstall|delete)\b"), "uninstalls a release"),
]
DEPLOY_RE = re.compile(r"\b(helm\s+(upgrade|install)|kubectl\s+(apply|set\s+image|rollout)|"
                       r"azure/k8s-deploy)")


def wf_on(doc):
    # PyYAML (YAML 1.1) parses the bare key `on` as boolean True.
    return doc.get("on", doc.get(True))


def step_text(step):
    return "%s\n%s\n%s" % (step.get("run", ""), step.get("uses", ""), yaml.safe_dump(step.get("with", {}) or {}))


def has_id_token(perms):
    return isinstance(perms, dict) and perms.get("id-token") == "write" or perms == "write-all"


def lint(path, report, require_vars):
    loc = rel(path)
    raw = open(path, encoding="utf-8").read()
    try:
        doc = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        report.add("ERROR", "WF001", loc, "YAML parse error: %s" % str(exc).splitlines()[0])
        return
    if not isinstance(doc, dict):
        report.add("ERROR", "WF001", loc, "workflow is not a mapping")
        return
    if wf_on(doc) is None:
        report.add("ERROR", "WF002", loc, "missing 'on' trigger")
    jobs = doc.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        report.add("ERROR", "WF002", loc, "missing or empty 'jobs'")
        return
    triggers = wf_on(doc)
    trig_names = list(triggers) if isinstance(triggers, dict) else (triggers if isinstance(triggers, list) else [triggers])
    is_reusable = "workflow_call" in trig_names
    if "pull_request_target" in trig_names:
        report.add("WARN", "WF010", loc, "pull_request_target runs with secrets on untrusted code; avoid")
    wf_perms = doc.get("permissions")
    if wf_perms is None:
        report.add("WARN", "WF011", loc, "no top-level 'permissions'; set least privilege (e.g. contents: read)")

    tag_pinned = set()
    referenced = set(re.findall(r"\b(?:vars|secrets)\.([A-Z][A-Z0-9_]*)", raw))
    for jid, job in jobs.items():
        jloc = "%s jobs.%s" % (loc, jid)
        if not isinstance(job, dict):
            report.add("ERROR", "WF003", jloc, "job is not a mapping")
            continue
        if "uses" in job:  # reusable workflow call
            continue
        if "runs-on" not in job:
            report.add("ERROR", "WF003", jloc, "missing runs-on")
        steps = job.get("steps")
        if not isinstance(steps, list) or not steps:
            report.add("ERROR", "WF003", jloc, "missing steps")
            continue
        uses_azure_login = False
        deploys = False
        for i, st in enumerate(steps):
            sloc = "%s.steps[%d]" % (jloc, i)
            if not isinstance(st, dict) or not ("uses" in st or "run" in st):
                report.add("ERROR", "WF003", sloc, "step needs 'uses' or 'run'")
                continue
            uses = str(st.get("uses", ""))
            if uses and not uses.startswith(("./", "docker://")):
                if "@" not in uses:
                    report.add("ERROR", "WF006", sloc, "action '%s' has no version" % uses)
                else:
                    ref = uses.split("@", 1)[1]
                    if ref in ("main", "master", "latest", "HEAD"):
                        report.add("WARN", "WF006", sloc, "action '%s' pinned to a moving branch" % uses)
                    elif not re.fullmatch(r"[0-9a-f]{40}", ref):
                        tag_pinned.add(uses)
            if uses.startswith("azure/login"):
                uses_azure_login = True
                w = st.get("with") or {}
                if "creds" in w or "client-secret" in w:
                    v = str(w.get("creds") or w.get("client-secret"))
                    if not looks_like_placeholder(v):
                        report.add("ERROR", "WF005", sloc, "literal Azure credentials in azure/login")
                    else:
                        report.add("WARN", "WF012", sloc, "client-secret auth; prefer OIDC federation")
            text = step_text(st)
            for pat, why in FORBIDDEN_CMDS:
                if pat.search(text):
                    report.add("ERROR", "WF007", sloc, "%s; not allowed without explicit approval" % why)
            for pat, why in DESTRUCTIVE:
                if pat.search(text):
                    report.add("ERROR", "WF013", sloc, "%s; destructive action needs explicit approval" % why)
            if DEPLOY_RE.search(text):
                deploys = True
            if re.search(r"\$\{\{\s*github\.event\.(issue|pull_request|comment|review|head_commit)\.[^}]*"
                         r"(title|body|message|name|ref)", str(st.get("run", ""))):
                report.add("WARN", "WF010", sloc, "untrusted event data interpolated into run; pass via env")
            for k, v in list((st.get("env") or {}).items()) + list((st.get("with") or {}).items()):
                if SECRET_NAME_RE.search(str(k)) and isinstance(v, str) and not looks_like_placeholder(v):
                    report.add("ERROR", "WF005", sloc, "literal secret in %s" % k)
        for k, v in (job.get("env") or {}).items():
            if SECRET_NAME_RE.search(str(k)) and isinstance(v, str) and not looks_like_placeholder(v):
                report.add("ERROR", "WF005", jloc, "literal secret in job env %s" % k)
        if uses_azure_login and not (has_id_token(job.get("permissions")) or
                                     (job.get("permissions") is None and has_id_token(wf_perms))):
            report.add("ERROR", "WF004", jloc, "azure/login with OIDC needs permissions: id-token: write")
        if deploys and not job.get("environment") and not is_reusable:
            report.add("ERROR", "WF008", jloc, "deploy job has no 'environment'; approval gates cannot apply")
        if deploys and is_reusable and not job.get("environment"):
            report.add("WARN", "WF008", jloc, "reusable deploy job without 'environment'")

    if tag_pinned:
        report.add("INFO", "WF006", loc, "%d actions pinned by tag, not commit SHA (pin before production): %s"
                   % (len(tag_pinned), ", ".join(sorted(tag_pinned))))
    if require_vars:
        missing = [v for v in REQUIRED_AKS_VARS if v not in referenced]
        if missing:
            report.add("ERROR", "WF009", loc, "required AKS variables not referenced: %s" % ", ".join(missing))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--require-aks-vars", action="store_true",
                    help="fail if the 7 standard AKS variables are not all referenced (use for CD workflows)")
    args = ap.parse_args()
    report = Report("wflint")
    files = [f for p in args.paths for f in walk_files(p, lambda x: x.endswith((".yml", ".yaml")))]
    for p in args.paths:
        if not os.path.exists(p):
            report.add("ERROR", "WF000", p, "path does not exist")
    if not files and not report.failed:
        report.add("ERROR", "WF000", " ".join(args.paths), "no workflow files found")
    for f in files:
        lint(f, report, args.require_aks_vars)
    return report.emit(args.json)


if __name__ == "__main__":
    sys.exit(main())
