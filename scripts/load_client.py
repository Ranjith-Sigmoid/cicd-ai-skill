#!/usr/bin/env python3
"""Load and check one client profile. Prints JSON with the config and the
standards file contents, or errors. Usage: run.sh load_client.py <client-id>
Never mixes clients: only the named folder is read."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402

PLACEHOLDERS = {"type", "client", "app", "env", "region"}
REQUIRED = ["client_id", "display_name", "clouds_allowed", "approved_services", "approved_regions", "iac", "cicd", "naming", "tags", "environments", "security"]


def client_names(cfg):
    names = set(cfg.get("aliases") or [])
    dn = cfg.get("display_name") or ""
    if dn:
        names.add(dn)
        names.add(re.sub(r"\s*\(.*\)\s*$", "", dn))
    if cfg.get("client_id"):
        names.add(cfg["client_id"])
    return {n for n in names if n and len(n) >= 3}


def other_client_names(client_id):
    """Names of every other known client (client dir and the plugin's bundled examples)."""
    out = {}
    for base in {common.clients_dir(), os.path.join(common.ROOT, "clients")}:
        if not os.path.isdir(base):
            continue
        for d in os.listdir(base):
            cp = os.path.join(base, d, "client-config.yaml")
            if d in (client_id, "_default") or not os.path.exists(cp):
                continue
            try:
                out[d] = client_names(common.load_yaml(cp) or {})
            except Exception:  # noqa: BLE001
                continue
    return out


def check_consistency(cfg, errors, warnings):
    pin = (cfg.get("cicd") or {}).get("action_pinning")
    if pin is not None and pin not in ("sha", "tag"):
        errors.append(f"cicd.action_pinning must be 'sha' or 'tag', not '{pin}'")
    naming = cfg.get("naming") or {}
    for key in ("pattern",):
        for ph in re.findall(r"\{(\w+)\}", naming.get(key) or ""):
            if ph not in PLACEHOLDERS:
                errors.append(f"naming.pattern uses unknown placeholder '{{{ph}}}' (known: {', '.join(sorted(PLACEHOLDERS))})")
    envs = set(cfg.get("environments") or [])
    for e in (naming.get("env_codes") or {}):
        if e not in envs:
            warnings.append(f"naming.env_codes has '{e}', which is not in environments")
    regions = {r for rs in (cfg.get("approved_regions") or {}).values() for r in (rs or [])}
    for r in (naming.get("region_codes") or {}):
        if "*" not in regions and r not in regions:
            warnings.append(f"naming.region_codes has '{r}', which is not an approved region")
    for k in ((cfg.get("tags") or {}).get("required") or {}):
        if not re.match(r"^[A-Za-z][A-Za-z0-9_.:/-]{0,127}$", k):
            errors.append(f"required tag key '{k}' is not a valid tag key (letters, digits, _ . : / -; max 128)")
    for e in (cfg.get("cicd") or {}).get("require_approval_for") or []:
        if envs and e not in envs:
            errors.append(f"cicd.require_approval_for has '{e}', which is not in environments")


def load(client_id):
    errors, warnings = [], []
    if not client_id:
        client_id = "_default"
    base = os.path.join(common.clients_dir(), client_id)
    if not os.path.isdir(base):
        known = sorted(d for d in os.listdir(common.clients_dir()) if os.path.isdir(os.path.join(common.clients_dir(), d)))
        return {"status": "failed", "errors": [f"no client folder '{client_id}'"], "known_clients": known}
    cfg_path = os.path.join(base, "client-config.yaml")
    if not os.path.exists(cfg_path):
        return {"status": "failed", "errors": [f"{cfg_path} missing"]}
    cfg = common.load_yaml(cfg_path) or {}
    for k in REQUIRED:
        if k not in cfg:
            errors.append(f"client-config.yaml missing '{k}'")
    if cfg.get("client_id") != client_id:
        errors.append(f"client_id '{cfg.get('client_id')}' does not match folder '{client_id}'")
    cat = common.catalog()
    for sid in cfg.get("approved_services", []):
        if sid != "*" and sid not in cat:
            errors.append(f"approved service '{sid}' is not in knowledge/services.json")
        elif sid != "*" and cat[sid]["cloud"] not in cfg.get("clouds_allowed", []):
            errors.append(f"approved service '{sid}' is on a cloud the client does not allow")
    check_consistency(cfg, errors, warnings)
    others = other_client_names(client_id)
    own = client_names(cfg) | {client_id}
    standards = {}
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        text = open(path).read()
        hits = common.find_secrets(text)
        if hits:
            errors.append(f"{name}: looks like it contains a secret ({', '.join(sorted({h['rule'] for h in hits}))}); remove it")
        for oid, names in others.items():
            hit = next((n for n in names if n not in own and re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", text, re.I)), None)
            if hit:
                errors.append(f"{name}: mentions '{hit}' from client '{oid}' — copied content? one client's files must not reference another")
        if name.endswith(".md"):
            standards[name] = text
            head = next((l for l in text.splitlines() if l.startswith("#")), "")
            if head and not any(n.lower() in head.lower() for n in own) and re.search(r"\bclient\b", head, re.I):
                warnings.append(f"{name}: heading '{head.strip('# ')}' does not name this client ({cfg.get('display_name')})")
    for f in cfg.get("standards_files", []):
        if f not in standards:
            warnings.append(f"standards file listed but missing: {f}")
    return {"status": "failed" if errors else "passed", "client_id": client_id, "path": base,
            "config": cfg, "standards": standards, "errors": errors, "warnings": warnings}


if __name__ == "__main__":
    res = load(sys.argv[1] if len(sys.argv) > 1 else "_default")
    print(json.dumps(res, indent=2, default=str))
    sys.exit(0 if res["status"] == "passed" else 1)
