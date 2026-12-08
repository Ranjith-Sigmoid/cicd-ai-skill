#!/usr/bin/env python3
"""Work out which specialists a deployment plan needs.

Reads deployment-plan.yaml and prints, for each piece of work, the internal
specialist skill that owns it and the external skills it may use (from
knowledge/external-skills.json), with purpose and operations ready for the
consent request. Kubernetes/Helm work is only listed when the plan enables it.

Usage: run.sh plan_skills.py <deployment-plan.yaml> [--installed name,name]
  --installed  comma list of installed plugin prefixes (azure, aws-core,
               devops-skills, google-skills, opensre) to mark availability.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402

CICD_SKILL = {
    "github-actions": ("devops-skills:github-actions-generator", "devops-skills:github-actions-validator"),
    "azure-pipelines": ("devops-skills:azure-pipelines-generator", "devops-skills:azure-pipelines-validator"),
    "gitlab-ci": ("devops-skills:gitlab-ci-generator", None),
}
IAC_SKILL = {
    "terraform": ["devops-skills:terraform-generator"],
    "cloudformation": ["aws-core:aws-cloudformation"],
    "cdk": ["aws-core:aws-cdk"],
    "bicep": [],
    "arm": [],
    "pulumi": [],
    "none": [],
}
OPS = {
    "generator": ["read repo files", "write new files in the repo"],
    "validator": ["read generated files", "run local lint tools (may install them: see cautions)"],
    "advice": ["read plan and repo", "return guidance; no files changed"],
}


def ops_for(skill_id, reg):
    s = reg["skills"][skill_id]
    w = s.get("writes", "")
    ops = []
    if "local files" in w:
        ops.append("write files in the repo")
    if "venv" in w or "download" in w or s.get("installs"):
        ops.append("install or download tools: " + (s.get("installs") or w))
    if s.get("cloud_access", "none") not in ("none", ""):
        ops.append("cloud access: " + s["cloud_access"])
    if not ops:
        ops.append("read-only guidance")
    return ops


def plan_work(plan, installed):
    reg = common.registry()
    cat = common.catalog()
    dep = plan.get("deployment") or {}
    sid = dep.get("service")
    svc = cat.get(sid, {})
    work = []

    def add(area, internal, externals, why):
        items = []
        for e in [x for x in externals if x]:
            meta = reg["skills"].get(e)
            if not meta:
                continue
            src = meta["source"]
            items.append({
                "id": e, "source": src, "purpose": meta["purpose"], "operations": ops_for(e, reg),
                "installed": (src in installed) if installed is not None else "unknown",
                "install": reg["sources"][src]["install"], "cautions": reg["sources"][src].get("cautions", []),
                "pinned_commit": reg["sources"][src]["commit"],
            })
        work.append({"area": area, "internal_skill": f"master-devops-agent:{internal}", "why": why, "external_skills": items})

    iac = (plan.get("infrastructure") or {}).get("iac", "none")
    cloud_skills = [s for s in svc.get("external_skills", []) if not s.startswith("devops-skills:k8s") and not s.startswith("devops-skills:helm")]
    if iac != "none":
        add("infrastructure", "infrastructure-specialist", IAC_SKILL.get(iac, []) + [s for s in cloud_skills if not s.startswith("devops-skills:")],
            f"{iac} for {svc.get('name', sid)}")
    cont = plan.get("containerization") or {}
    if cont.get("required") and cont.get("dockerfile") in ("generate", "update-existing"):
        add("containerization", "docker-specialist", ["devops-skills:dockerfile-generator", "devops-skills:dockerfile-validator"],
            "Dockerfile " + cont["dockerfile"].replace("-", " "))
    elif cont.get("required"):
        add("containerization", "docker-specialist", [], "review the existing Dockerfile (no generation)")
    k8s = (plan.get("kubernetes") or {}).get("enabled")
    helm = (plan.get("helm") or {}).get("enabled")
    if k8s or helm:
        ext = []
        if k8s:
            ext += ["devops-skills:k8s-yaml-generator", "devops-skills:k8s-yaml-validator"]
        if helm:
            ext += ["devops-skills:helm-generator", "devops-skills:helm-validator"]
        if sid == "gcp-gke":
            ext.append("google-skills:gke-manifest-generation")
        add("kubernetes", "kubernetes-helm-specialist", ext, "manifests" + (" and Helm chart" if helm else ""))
    ci = (plan.get("cicd") or {}).get("platform", "none")
    if ci != "none":
        gen, val = CICD_SKILL.get(ci, (None, None))
        add("cicd", "cicd-specialist", [gen, val], f"{ci} pipeline")
    add("validation", "validation-specialist", [], "run validate_artifacts.py on everything generated")
    return work


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--installed", help="comma list of installed sources")
    args = ap.parse_args(argv)
    plan = common.load_yaml(args.plan)
    installed = None if args.installed is None else {x.strip() for x in args.installed.split(",") if x.strip()}
    work = plan_work(plan, installed)
    externals = [e for w in work for e in w["external_skills"]]
    print(json.dumps({"schema": "skill-plan/v1", "service": (plan.get("deployment") or {}).get("service"),
                      "work": work, "consent_needed": sorted({e["id"] for e in externals}),
                      "note": "Ask the user to approve or decline EACH external skill. Declined or unavailable -> internal specialist works without it."}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
