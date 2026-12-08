#!/usr/bin/env python3
"""Validate a deployment-plan.yaml.

1. JSON Schema (schemas/deployment-plan.schema.json)
2. Catalog: service exists, matches cloud and kind
3. Client profile: cloud, service, region, IaC and CI/CD platform are allowed
4. Consent: approved skills are in the registry; authorization rules
5. No secret values anywhere in the plan

Usage: run.sh validate_plan.py <deployment-plan.yaml>
Exit 0 passed, 1 failed. Prints JSON.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402


def allowed(value, allowed_list):
    return "*" in (allowed_list or []) or value in (allowed_list or [])


# secret-store naming rules: (transform from env-var style, allowed pattern, description)
SECRET_STORES = {
    "azure": (lambda n: n.replace("_", "-"), re.compile(r"^[0-9A-Za-z-]{1,127}$"), "Key Vault: letters, digits and dashes, max 127"),
    "aws": (lambda n: n, re.compile(r"^[A-Za-z0-9/_+=.@-]{1,512}$"), "Secrets Manager: letters, digits and /_+=.@-"),
    "gcp": (lambda n: n, re.compile(r"^[A-Za-z0-9_-]{1,255}$"), "Secret Manager: letters, digits, _ and -, max 255"),
}
# Azure resource name limits checked against the client's naming pattern
AZURE_LIMITS = {"kv": (3, 24, r"^[A-Za-z][A-Za-z0-9-]*[A-Za-z0-9]$"), "st": (3, 24, r"^[a-z0-9]+$")}


def render(pattern, **kw):
    out = pattern
    for k, v in kw.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def naming_checks(plan, cfg, cloud, env_names, errors, warnings):
    """Secret names valid for the cloud's secret store, resource names within
    limits under the client's naming pattern, registry layout as the client wants."""
    sec = plan.get("security") or {}
    if cloud in SECRET_STORES:
        tr, rx, desc = SECRET_STORES[cloud]
        derived = {}
        for n in sec.get("secret_names") or []:
            d = tr(n)
            if not rx.match(d):
                errors.append(f"secret name '{n}' cannot be stored as '{d}' ({desc})")
            elif d != n:
                derived[n] = d
        if derived:
            plan.setdefault("_derived", {})["secret_store_names"] = derived  # informational: map them in IaC
    naming = cfg.get("naming") or {}
    pattern = naming.get("pattern")
    app = (plan.get("application") or {}).get("name")
    region = (plan.get("cloud") or {}).get("region")
    if cloud == "azure" and pattern and app and "{type}" in pattern:
        env_codes = naming.get("env_codes") or {}
        reg = (naming.get("region_codes") or {}).get(region, region)
        for typ, (lo, hi, rx) in AZURE_LIMITS.items():
            if typ == "st" and not (plan.get("infrastructure") or {}).get("storage"):
                continue
            for env in env_names:
                name = render(pattern, type=typ, app=app, env=env_codes.get(env, env), region=reg)
                if typ == "st":
                    name = name.replace("-", "").lower()
                if not (lo <= len(name) <= hi) or not re.match(rx, name):
                    errors.append(f"{typ} name '{name}' for {env} breaks the Azure limit ({lo}-{hi} chars); "
                                  f"add naming.env_codes / naming.region_codes to client {cfg.get('client_id')} or shorten the app name")
    reg_cfg = (cfg.get("registry") or {}).get("naming")
    reg_plan = ((plan.get("containerization") or {}).get("registry") or {}).get("name")
    if reg_cfg and reg_plan and "{env}" in reg_cfg and "{env}" not in reg_plan \
            and not ((plan.get("containerization") or {}).get("registry") or {}).get("per_environment"):
        warnings.append(f"client {cfg.get('client_id')} names one registry per environment ({reg_cfg}); "
                        f"plan uses a single '{reg_plan}'. Confirm with the user, or set registry.name to a "
                        "{env} pattern and add an image promotion step (e.g. az acr import)")


def validate(path):
    import jsonschema
    errors, warnings = [], []
    raw = open(path).read()
    for hit in common.find_secrets(raw):
        errors.append(f"secret-like value on line {hit['line']} ({hit['rule']}); store only secret names")
    plan = common.load_yaml(path)
    if not isinstance(plan, dict):
        return {"status": "failed", "errors": ["plan is not a YAML mapping"], "warnings": []}

    schema = common.load_json(os.path.join(common.ROOT, "schemas", "deployment-plan.schema.json"))
    validator = jsonschema.Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(plan), key=lambda e: list(e.absolute_path)):
        loc = "/".join(str(p) for p in err.absolute_path) or "(root)"
        errors.append(f"schema: {loc}: {err.message}")

    cat = common.catalog()
    dep = plan.get("deployment") or {}
    cloud = (plan.get("cloud") or {}).get("provider")
    sid = dep.get("service")
    svc = cat.get(sid)
    if sid and not svc:
        errors.append(f"deployment.service '{sid}' is not in knowledge/services.json")
    if svc:
        if svc["cloud"] != cloud:
            errors.append(f"service '{sid}' is on {svc['cloud']}, plan cloud is {cloud}")
        if dep.get("kind") and dep["kind"] != svc["kind"]:
            errors.append(f"deployment.kind '{dep['kind']}' does not match catalog kind '{svc['kind']}' for {sid}")
        cont = plan.get("containerization") or {}
        if svc["container"] == "required" and cont.get("required") is False:
            errors.append(f"{sid} runs containers: containerization.required must be true")

    # client profile
    client_id = plan.get("client_id") or "_default"
    cdir = os.path.join(common.clients_dir(), client_id)
    cfg_path = os.path.join(cdir, "client-config.yaml")
    if not os.path.exists(cfg_path):
        errors.append(f"client profile '{client_id}' not found under {common.clients_dir()}")
    else:
        cfg = common.load_yaml(cfg_path) or {}
        if cfg.get("client_id") != client_id:
            errors.append(f"client folder '{client_id}' holds a config for '{cfg.get('client_id')}'")
        if cloud and not allowed(cloud, cfg.get("clouds_allowed")):
            errors.append(f"client {client_id} does not allow cloud '{cloud}'")
        if sid and not allowed(sid, cfg.get("approved_services")):
            errors.append(f"client {client_id} has not approved service '{sid}'")
        region = (plan.get("cloud") or {}).get("region")
        if cloud and region and not allowed(region, (cfg.get("approved_regions") or {}).get(cloud)):
            errors.append(f"client {client_id} does not approve region '{region}' on {cloud}")
        iac = (plan.get("infrastructure") or {}).get("iac")
        if iac and iac != "none" and not allowed(iac, (cfg.get("iac") or {}).get("allowed")):
            errors.append(f"client {client_id} does not allow IaC '{iac}'")
        ci = (plan.get("cicd") or {}).get("platform")
        if ci and ci != "none" and not allowed(ci, (cfg.get("cicd") or {}).get("allowed")):
            errors.append(f"client {client_id} does not allow CI/CD platform '{ci}'")
        env_names = [e.get("name") for e in dep.get("environments", [])]
        naming_checks(plan, cfg, cloud, env_names, errors, warnings)
        for need in (cfg.get("cicd") or {}).get("require_approval_for", []):
            for e in dep.get("environments", []):
                if e.get("name") == need and not e.get("approval_required"):
                    errors.append(f"client {client_id} requires approval for '{need}'; set approval_required: true")
        _ = env_names

    # consent and authorization
    reg = common.registry()["skills"]
    for s in plan.get("external_skills") or []:
        if s.get("id") not in reg:
            errors.append(f"external skill '{s.get('id')}' is not in knowledge/external-skills.json; do not invoke unregistered skills")
        if s.get("status") == "approved" and not s.get("decided_at"):
            warnings.append(f"skill '{s.get('id')}' approved without decided_at timestamp")
    perms = plan.get("permissions") or {}
    auth = plan.get("authorization") or {}
    if auth.get("deployment_authorized"):
        envs = {e.get("name"): e for e in dep.get("environments", [])}
        target = auth.get("environment")
        if target not in envs:
            errors.append(f"authorization.environment '{target}' is not a planned environment")
        if not (perms.get("write_local_files") or {}).get("granted"):
            warnings.append("deployment authorized but local file writes were never granted")
        results = (plan.get("validation") or {}).get("results") or []
        failed = [r["check"] for r in results if r.get("status") in ("failed",)]
        if failed:
            errors.append("deployment authorized while validation has failures: " + ", ".join(failed))
        if not results:
            errors.append("deployment authorized before any validation results were recorded")
    if (perms.get("install_dependencies") or {}).get("granted") and not (perms.get("install_dependencies") or {}).get("scope"):
        warnings.append("install_dependencies granted without a scope; record exactly what may be installed")

    return {"status": "failed" if errors else "passed", "plan": path, "client_id": client_id,
            "service": sid, "errors": errors, "warnings": warnings,
            "derived": plan.get("_derived", {})}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    res = validate(sys.argv[1])
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["status"] == "passed" else 1)
