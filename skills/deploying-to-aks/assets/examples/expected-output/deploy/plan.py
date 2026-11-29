#!/usr/bin/env python3
"""Decide which services CI builds / CD deploys, and their image tags.

Copied into the application repo at deploy/plan.py (next to services.json). Stdlib only.

Image tag per service = first 12 chars of the last commit that touched the
service path, its watch_paths or the global shared_paths. Unchanged services
keep their tag, so CI can skip them and CD still knows which image to deploy.

  CI: plan.py --mode build  --event <event> [--base <sha>] [--all]
  CD: plan.py --mode deploy [--services a,b]
Prints 'matrix=<json>' for $GITHUB_OUTPUT.
"""
import argparse
import json
import os
import subprocess
import sys

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "services.json")
ZERO = "0" * 40


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


def paths_for(svc, shared):
    return [svc["path"]] + svc.get("watch_paths", []) + shared


def tag_for(paths):
    sha = git("log", "-1", "--format=%H", "--", *paths)
    if not sha:
        sys.exit("cannot compute tag: no commit touches %s (is fetch-depth: 0 set?)" % paths)
    return sha[:12]


def changed(paths, base):
    if not base or base == ZERO or not git("cat-file", "-t", base):
        return True  # first push / unknown base: treat as changed
    files = git("diff", "--name-only", base, "HEAD").splitlines()
    prefixes = [p.rstrip("/") + "/" for p in paths]
    return any(f.startswith(tuple(prefixes)) or f in paths for f in files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("build", "deploy"), required=True)
    ap.add_argument("--event", default="")
    ap.add_argument("--base", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--services", default="")
    args = ap.parse_args()

    cfg = json.load(open(CONFIG))
    shared = cfg.get("shared_paths", [])
    wanted = {s.strip() for s in args.services.split(",") if s.strip()}
    unknown = wanted - {s["name"] for s in cfg["services"]}
    if unknown:
        sys.exit("unknown services: %s" % ", ".join(sorted(unknown)))

    out = []
    for svc in sorted(cfg["services"], key=lambda s: (s.get("deploy_order", 50), s["name"])):
        if svc.get("status") == "pending":  # e.g. Dockerfile not yet available
            continue
        if wanted and svc["name"] not in wanted:
            continue
        paths = paths_for(svc, shared)
        item = dict(svc, tag=tag_for(paths), context=svc.get("context", svc["path"]),
                    dockerfile=svc.get("dockerfile", svc["path"].rstrip("/") + "/Dockerfile"))
        for k in ("install", "lint", "test", "build", "runtime_version"):
            item.setdefault(k, "")
        if args.mode == "build" and not args.all and args.event != "workflow_dispatch":
            if not changed(paths, args.base):
                continue
        out.append(item)
    print("matrix=" + json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
