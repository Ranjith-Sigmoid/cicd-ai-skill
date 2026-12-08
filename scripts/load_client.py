#!/usr/bin/env python3
"""Load and check one client profile. Prints JSON with the config and the
standards file contents, or errors. Usage: run.sh load_client.py <client-id>
Never mixes clients: only the named folder is read."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402

REQUIRED = ["client_id", "display_name", "clouds_allowed", "approved_services", "approved_regions", "iac", "cicd", "naming", "tags", "environments", "security"]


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
    standards = {}
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        text = open(path).read()
        hits = common.find_secrets(text)
        if hits:
            errors.append(f"{name}: looks like it contains a secret ({', '.join(sorted({h['rule'] for h in hits}))}); remove it")
        if name.endswith(".md"):
            standards[name] = text
    for f in cfg.get("standards_files", []):
        if f not in standards:
            warnings.append(f"standards file listed but missing: {f}")
    return {"status": "failed" if errors else "passed", "client_id": client_id, "path": base,
            "config": cfg, "standards": standards, "errors": errors, "warnings": warnings}


if __name__ == "__main__":
    res = load(sys.argv[1] if len(sys.argv) > 1 else "_default")
    print(json.dumps(res, indent=2, default=str))
    sys.exit(0 if res["status"] == "passed" else 1)
