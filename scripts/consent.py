#!/usr/bin/env python3
"""Record and check consent in deployment-plan.yaml.

Every decision is also appended to .devops/consent-log.md next to the plan,
so there is a readable audit trail.

  run.sh consent.py skill  <plan> <skill-id> approved|declined|unavailable [--note TEXT]
  run.sh consent.py grant  <plan> <permission> --scope TEXT
  run.sh consent.py revoke <plan> <permission>
  run.sh consent.py authorize <plan> <environment> --scope "exact commands" --by NAME
  run.sh consent.py check  <plan> skill <skill-id>      exit 0 only if approved
  run.sh consent.py check  <plan> perm <permission>     exit 0 only if granted
  run.sh consent.py check  <plan> deploy <environment>  exit 0 only if authorized for it

permission is one of: inspect_codebase (A), use_external_skills (B),
install_dependencies (C), write_local_files (D), access_cloud (E),
provision_infrastructure (F). Letters A-F are accepted too.
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402

PERMS = {"A": "inspect_codebase", "B": "use_external_skills", "C": "install_dependencies",
         "D": "write_local_files", "E": "access_cloud", "F": "provision_infrastructure"}


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def perm_name(p):
    p = PERMS.get(p.upper(), p) if len(p) == 1 else p
    if p not in PERMS.values():
        raise SystemExit(f"unknown permission '{p}'")
    return p


def save(path, plan, line):
    import yaml
    with open(path, "w") as fh:
        yaml.safe_dump(plan, fh, sort_keys=False, default_flow_style=False)
    log = os.path.join(os.path.dirname(os.path.abspath(path)), "consent-log.md")
    new = not os.path.exists(log)
    with open(log, "a") as fh:
        if new:
            fh.write("# Consent log\n\nOne line per decision. Written by consent.py.\n\n")
        fh.write(f"- {now()} {line}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("skill"); s.add_argument("plan"); s.add_argument("skill"); s.add_argument("status", choices=["approved", "declined", "unavailable", "pending"]); s.add_argument("--note")
    g = sub.add_parser("grant"); g.add_argument("plan"); g.add_argument("perm"); g.add_argument("--scope", required=True)
    r = sub.add_parser("revoke"); r.add_argument("plan"); r.add_argument("perm")
    a = sub.add_parser("authorize"); a.add_argument("plan"); a.add_argument("environment"); a.add_argument("--scope", required=True); a.add_argument("--by", required=True)
    c = sub.add_parser("check"); c.add_argument("plan"); c.add_argument("what", choices=["skill", "perm", "deploy"]); c.add_argument("name")
    args = ap.parse_args(argv)
    plan = common.load_yaml(args.plan)
    perms = plan.setdefault("permissions", {})

    if args.cmd == "skill":
        reg = common.registry()["skills"]
        if args.skill not in reg:
            print(json.dumps({"ok": False, "error": f"{args.skill} is not in the external skill registry"}))
            return 1
        skills = plan.setdefault("external_skills", [])
        entry = next((x for x in skills if x.get("id") == args.skill), None)
        if entry is None:
            meta = reg[args.skill]
            entry = {"id": args.skill, "purpose": meta["purpose"], "operations": [meta.get("writes", "read-only")], "status": "pending", "decided_at": None, "note": None}
            skills.append(entry)
        entry["status"] = args.status
        entry["decided_at"] = now()
        entry["note"] = args.note
        if args.status == "approved":
            b = perms.setdefault("use_external_skills", {"granted": False})
            if not b.get("granted"):
                b.update({"granted": True, "granted_at": now(), "scope": "only skills listed as approved in external_skills"})
        save(args.plan, plan, f"skill {args.skill}: {args.status}" + (f" ({args.note})" if args.note else ""))
        print(json.dumps({"ok": True, "skill": args.skill, "status": args.status}))
        return 0
    if args.cmd in ("grant", "revoke"):
        p = perm_name(args.perm)
        if args.cmd == "grant":
            perms[p] = {"granted": True, "scope": args.scope, "granted_at": now()}
        else:
            perms[p] = {"granted": False, "scope": None, "granted_at": None}
            if p == "provision_infrastructure":
                plan.setdefault("authorization", {})["deployment_authorized"] = False
        save(args.plan, plan, f"permission {p}: {'granted (' + args.scope + ')' if args.cmd == 'grant' else 'revoked'}")
        print(json.dumps({"ok": True, "permission": p, "granted": args.cmd == "grant"}))
        return 0
    if args.cmd == "authorize":
        envs = [e.get("name") for e in (plan.get("deployment") or {}).get("environments", [])]
        if args.environment not in envs:
            print(json.dumps({"ok": False, "error": f"'{args.environment}' is not a planned environment {envs}"}))
            return 1
        for need in ("access_cloud", "provision_infrastructure"):
            if not (perms.get(need) or {}).get("granted"):
                print(json.dumps({"ok": False, "error": f"permission {need} not granted; ask for it first"}))
                return 1
        results = (plan.get("validation") or {}).get("results") or []
        if not results or any(x.get("status") == "failed" for x in results):
            print(json.dumps({"ok": False, "error": "validation results missing or failing; validate before authorizing"}))
            return 1
        plan["authorization"] = {"deployment_authorized": True, "environment": args.environment,
                                 "authorized_by": args.by, "authorized_at": now(), "scope": args.scope}
        save(args.plan, plan, f"deployment authorized for {args.environment} by {args.by}: {args.scope}")
        print(json.dumps({"ok": True, "environment": args.environment}))
        return 0
    # check
    ok = False
    if args.what == "skill":
        ok = any(x.get("id") == args.name and x.get("status") == "approved" for x in plan.get("external_skills") or [])
        ok = ok and (perms.get("use_external_skills") or {}).get("granted", False)
    elif args.what == "perm":
        ok = bool((perms.get(perm_name(args.name)) or {}).get("granted"))
    elif args.what == "deploy":
        auth = plan.get("authorization") or {}
        ok = bool(auth.get("deployment_authorized")) and auth.get("environment") == args.name and bool((perms.get("provision_infrastructure") or {}).get("granted"))
    print(json.dumps({"ok": ok, "check": args.what, "name": args.name}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
