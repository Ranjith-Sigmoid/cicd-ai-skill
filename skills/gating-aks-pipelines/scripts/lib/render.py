#!/usr/bin/env python3
"""Render the CI/CD workflows into an application repo from the skill templates.

Splices the selected scanner and code-quality snippets into ci.yml markers,
sets severity thresholds from the security policy, and copies cd.yml + plan.py.
Never overwrites an existing file unless --force is given.
"""
import argparse
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_yaml_module  # noqa: E402

yaml = load_yaml_module()
SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TPL = os.path.join(SKILL_ROOT, "assets", "templates", "github-actions")
ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
LANG_TO_CODEQL = {"node": "javascript-typescript", "python": "python", "java": "java-kotlin",
                  "go": "go", "dotnet": "csharp", "ruby": "ruby"}
REQUIRED_SERVICE_KEYS = ("name", "path", "language", "image")


class Dumper(yaml.SafeDumper):
    pass


def _str(dumper, data):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


Dumper.add_representer(str, _str)


def dump(obj, indent):
    text = yaml.dump(obj, Dumper=Dumper, sort_keys=False, default_flow_style=False, width=200)
    pad = " " * indent
    return "\n".join(pad + line if line.strip() else line for line in text.rstrip().splitlines())


def splice(text, marker, block):
    pat = re.compile(r"^([ \t]*)# @@%s@@[ \t]*$" % marker, re.M)
    m = pat.search(text)
    if not m:
        raise SystemExit("marker %s not found in template" % marker)
    indent = len(m.group(1))
    repl = dump(block, indent) if block else "%s# (%s: none selected)" % (" " * indent, marker.lower())
    return text[:m.start()] + repl + text[m.end():]


def block_levels(policy_path):
    thresholds = {"critical": "block", "high": "block", "medium": "warn", "low": "report"}
    if policy_path:
        thresholds.update({k.lower(): v for k, v in
                           ((yaml.safe_load(open(policy_path)) or {}).get("thresholds") or {}).items()})
    levels = [lvl for lvl in ORDER if thresholds.get(lvl.lower()) == "block"]
    if not levels:
        raise SystemExit("policy blocks no severity; at least CRITICAL must block")
    return levels


def check_services(path):
    cfg = json.load(open(path))
    errs = []
    for i, s in enumerate(cfg.get("services", [])):
        for k in REQUIRED_SERVICE_KEYS:
            if not s.get(k):
                errs.append("services[%d] missing %s" % (i, k))
        if not re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", s.get("name", "")):
            errs.append("services[%d] name must be a DNS label" % i)
    if not cfg.get("services"):
        errs.append("no services defined")
    if errs:
        raise SystemExit("invalid services.json:\n  " + "\n  ".join(errs))
    return cfg


def write(path, content, force):
    if os.path.exists(path) and not force:
        print("SKIP (exists, use --force after reviewing): %s" % path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(content)
    print("WROTE %s" % path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True, help="application repository root")
    ap.add_argument("--scanner", default="none", help="trivy|snyk|aqua|none|<path to custom snippet yaml>")
    ap.add_argument("--quality", default="none", choices=("none", "codeql", "sonarqube", "sonarcloud"))
    ap.add_argument("--policy", help="security-policy.yaml (severity thresholds)")
    ap.add_argument("--services-json", help="services.json to install (else must already exist in repo)")
    ap.add_argument("--environments", default="dev sit uat prod",
                    help='space-separated environments for ci-cd.yml (default: "dev sit uat prod")')
    ap.add_argument("--allow-secret", action="append", default=[], metavar="NAME",
                    help="reviewed GATE-SECRETS exception, also applied by the in-pipeline gate step")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    wf = os.path.join(repo, ".github", "workflows")
    cicd = os.path.join(repo, "deploy")
    svc_target = os.path.join(cicd, "services.json")
    svc_src = args.services_json or svc_target
    if not os.path.exists(svc_src):
        raise SystemExit("services.json not found; generate it from the inventory first")
    cfg = check_services(svc_src)

    levels = block_levels(args.policy)
    ci = open(os.path.join(TPL, "ci-cd.yml")).read()
    ci = re.sub(r"BLOCK_SEVERITIES: .*", "BLOCK_SEVERITIES: %s\n  SEVERITY_THRESHOLD: %s"
                % (",".join(levels), levels[-1].lower()), ci, count=1)

    if args.scanner == "none":
        scanner = {}
        ci = ci.replace("permissions:\n  contents: read\n",
                        "permissions:\n  contents: read\n# WARNING: no vulnerability scanner selected; images are NOT scanned.\n", 1)
    else:
        sp = args.scanner if os.path.exists(args.scanner) else os.path.join(TPL, "scanners", args.scanner + ".yaml")
        if not os.path.exists(sp):
            raise SystemExit("unknown scanner %s" % args.scanner)
        scanner = yaml.safe_load(open(sp))
    ci = splice(ci, "DEPENDENCY_SCAN_STEPS", scanner.get("dependency_steps"))
    ci = splice(ci, "IMAGE_SCAN_STEPS", scanner.get("image_steps"))
    ci = splice(ci, "CONFIG_SCAN_JOB", scanner.get("config_scan_job"))

    quality_steps = None
    if args.quality in ("sonarqube", "sonarcloud"):
        q = yaml.safe_load(open(os.path.join(TPL, "code-quality", "sonarqube.yaml")))
        quality_steps = q["steps"]
        if args.quality == "sonarcloud":
            quality_steps[0]["with"]["args"] += " -Dsonar.organization=${{ vars.SONAR_ORGANIZATION }}"
    if args.quality == "codeql":
        ci = ci.replace("      # @@CODE_QUALITY_STEPS@@", "      # (code quality: CodeQL runs in codeql.yml)", 1)
    else:
        ci = splice(ci, "CODE_QUALITY_STEPS", quality_steps)
    envs = args.environments.split()
    if not envs or any(e not in ("dev", "sit", "uat", "prod") for e in envs):
        raise SystemExit("environments must be a subset of: dev sit uat prod")
    ci = ci.replace("options: [none, dev, sit, uat, prod]", "options: [none, %s]" % ", ".join(envs), 1)
    if "dev" not in envs:  # no automatic environment: drop the deploy-dev job
        ci = re.sub(r"\n  # >>> deploy-dev\n.*?  # <<< deploy-dev\n", "\n", ci, flags=re.S)
    else:
        ci = re.sub(r"  # (>>>|<<<) deploy-dev\n", "", ci)

    if args.allow_secret:
        allow = " ".join("--allow-secret %s" % n for n in args.allow_secret)
        ci = ci.replace("python deploy/check_gate.py .github/workflows/ci-cd.yml",
                        "python deploy/check_gate.py %s .github/workflows/ci-cd.yml" % allow, 1)
    write(os.path.join(wf, "ci-cd.yml"), ci, args.force)
    if args.quality == "codeql":
        langs = sorted({LANG_TO_CODEQL[s["language"]] for s in cfg["services"] if s["language"] in LANG_TO_CODEQL})
        codeql = open(os.path.join(TPL, "code-quality", "codeql.yml")).read().replace(
            "__CODEQL_LANGUAGES__", ", ".join(langs))
        write(os.path.join(wf, "codeql.yml"), codeql, args.force)
    write(os.path.join(cicd, "plan.py"), open(os.path.join(TPL, "aks-cicd", "plan.py")).read(), args.force)
    write(os.path.join(cicd, "release.sh"), open(os.path.join(TPL, "aks-cicd", "release.sh")).read(), args.force)
    # The same gate check the skill validates with, so the pipeline keeps enforcing it.
    write(os.path.join(cicd, "check_gate.py"),
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_gate.py")).read(), args.force)
    legacy = [f for f in ("ci.yml", "cd.yml") if os.path.exists(os.path.join(wf, f))]
    if legacy:
        print("NOTE: %s from an older layout still exist; ci-cd.yml replaces them. "
              "Remove them only after the user agrees." % ", ".join(legacy))
    if args.services_json and os.path.abspath(args.services_json) != svc_target:
        os.makedirs(cicd, exist_ok=True)
        shutil.copyfile(args.services_json, svc_target)
        print("WROTE %s" % svc_target)
    needs = sorted(set(scanner.get("requires_secrets", [])))
    if needs:
        print("REQUIRES GitHub secrets: %s" % ", ".join(needs))
    if scanner.get("requires_vars"):
        print("REQUIRES GitHub variables: %s" % ", ".join(scanner["requires_vars"]))
    if scanner.get("verified") is False:
        print("WARNING: %s integration is a placeholder; confirm with the tool admin" % scanner.get("name"))


if __name__ == "__main__":
    main()
