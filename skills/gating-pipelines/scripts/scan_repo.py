#!/usr/bin/env python3
"""Scan a repository and print the CI intent as a JSON spec.

Read-only. Every command in the spec names the file it came from. A command
the repo doesn't declare is left null, never guessed.

Usage: scan_repo.py <repo-dir>
"""
import json
import os
import re
import subprocess
import sys

SKIP = {".git", "node_modules", "vendor", "dist", "build", "target", ".venv", "venv",
        "__pycache__", "bin", "obj", ".next", "coverage"}
NOT_CODE = {"e2e", "docs", "examples", "fixtures", "samples"}


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def node(d, rel):
    try:
        pkg = json.loads(read(os.path.join(d, "package.json")) or "{}")
    except ValueError:
        pkg = {}
    if pkg.get("workspaces"):
        return None
    scripts = pkg.get("scripts") or {}
    lock = next((f for f in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml") if os.path.exists(os.path.join(d, f))), None)
    pm = {"yarn.lock": "yarn", "pnpm-lock.yaml": "pnpm"}.get(lock, "npm")
    run = {"npm": "npm run", "yarn": "yarn", "pnpm": "pnpm"}[pm]
    install = {"npm": "npm ci" if lock else "npm install", "yarn": "yarn install --frozen-lockfile",
               "pnpm": "pnpm install --frozen-lockfile"}[pm]
    test = scripts.get("test")
    if test and "no test specified" in test:
        test = None
    return {
        "path": rel, "language": "node", "version": ((pkg.get("engines") or {}).get("node")
                                                    or read(os.path.join(d, ".nvmrc")).strip() or None),
        "install": install,
        "lint": "%s lint" % run if "lint" in scripts else None,
        "test": ("npm test" if pm == "npm" else "%s test" % run) if test else None,
        "evidence": {"install": lock or "package.json (no lockfile)",
                     "lint": "package.json scripts.lint" if "lint" in scripts else None,
                     "test": "package.json scripts.test" if test else None},
    }


def python(d, rel):
    texts = {f: read(os.path.join(d, f)) for f in ("requirements.txt", "requirements-dev.txt", "pyproject.toml",
                                                    "setup.cfg", "tox.ini", "Pipfile")}
    blob = "\n".join(texts.values()).lower()
    install = ("pip install -r requirements.txt" if texts["requirements.txt"]
               else "pip install -e ." if texts["pyproject.toml"] else None)
    if texts["requirements-dev.txt"]:
        install = (install + " && " if install else "") + "pip install -r requirements-dev.txt"
    has_tests = "pytest" in blob or os.path.isdir(os.path.join(d, "tests"))
    lint = None
    for tool, cmd in (("ruff", "ruff check ."), ("flake8", "flake8"), ("pylint", "pylint **/*.py")):
        if re.search(r"\b%s\b" % tool, blob) or os.path.exists(os.path.join(d, "%s.toml" % tool)) \
                or (tool == "flake8" and os.path.exists(os.path.join(d, ".flake8"))):
            lint = cmd
            break
    return {
        "path": rel, "language": "python", "version": read(os.path.join(d, ".python-version")).strip() or None,
        "install": install, "lint": lint, "test": "pytest" if has_tests else None,
        "evidence": {"install": "requirements.txt" if texts["requirements.txt"] else "pyproject.toml",
                     "lint": "%s declared in dependencies/config" % lint.split()[0] if lint else None,
                     "test": ("pytest in dependencies" if "pytest" in blob else "tests/ directory") if has_tests else None},
    }


def go(d, rel):
    mod = read(os.path.join(d, "go.mod"))
    m = re.search(r"^go\s+(\S+)", mod, re.M)
    return {"path": rel, "language": "go", "version": m.group(1) if m else None, "install": "go mod download",
            "lint": "go vet ./...", "test": "go test ./...",
            "evidence": {"install": "go.mod", "lint": "go toolchain (go.mod)", "test": "go toolchain (go.mod)"}}


def java(d, rel):
    if os.path.exists(os.path.join(d, "pom.xml")):
        mvn = "./mvnw" if os.path.exists(os.path.join(d, "mvnw")) else "mvn"
        pom = read(os.path.join(d, "pom.xml"))
        return {"path": rel, "language": "java", "version": None, "install": None,
                "lint": "%s -B checkstyle:check" % mvn if "checkstyle" in pom else None,
                "test": "%s -B verify" % mvn,
                "evidence": {"install": None, "lint": "checkstyle plugin in pom.xml" if "checkstyle" in pom else None,
                             "test": "pom.xml (maven lifecycle)"}}
    g = "./gradlew" if os.path.exists(os.path.join(d, "gradlew")) else "gradle"
    return {"path": rel, "language": "java", "version": None, "install": None, "lint": None, "test": "%s test" % g,
            "evidence": {"install": None, "lint": None, "test": "build.gradle (gradle lifecycle)"}}


def dotnet(d, rel):
    return {"path": rel, "language": "dotnet", "version": None, "install": "dotnet restore",
            "lint": "dotnet format --verify-no-changes", "test": "dotnet test --no-restore",
            "evidence": {"install": "*.csproj/*.sln", "lint": "dotnet SDK", "test": "dotnet SDK"}}


DETECT = [("package.json", node), ("go.mod", go), ("pom.xml", java), ("build.gradle", java),
          ("build.gradle.kts", java), ("pyproject.toml", python), ("requirements.txt", python), ("setup.py", python)]


def deploy_evidence(root):
    mk = read(os.path.join(root, "Makefile"))
    if re.search(r"^deploy:", mk, re.M):
        return {"command": "make deploy", "evidence": "Makefile target 'deploy'"}
    for cand in ("scripts/deploy.sh", "deploy.sh", "bin/deploy"):
        if os.path.exists(os.path.join(root, cand)):
            return {"command": "./" + cand, "evidence": cand}
    try:
        scripts = json.loads(read(os.path.join(root, "package.json")) or "{}").get("scripts") or {}
        if "deploy" in scripts:
            return {"command": "npm run deploy", "evidence": "package.json scripts.deploy"}
    except ValueError:
        pass
    return {"command": None, "evidence": None}


def main():
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    if not os.path.isdir(root):
        print("repo not found: %s" % root, file=sys.stderr)
        return 2
    comps = []
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = sorted(x for x in dirnames if x not in SKIP and not x.startswith("."))
        rel = os.path.relpath(dirpath, root)
        if rel.count(os.sep) >= 3 or set(rel.split(os.sep)) & NOT_CODE:
            dirnames[:] = []
            continue
        fn = next((f for name, f in DETECT if name in files), None)
        if fn is None and any(x.endswith((".csproj", ".sln")) for x in files):
            fn = dotnet
        if fn:
            c = fn(dirpath, rel)
            if c and (c["test"] or c["lint"]):
                comps.append(c)
    wf_dir = os.path.join(root, ".github", "workflows")
    existing = sorted(f for f in os.listdir(wf_dir) if f.endswith((".yml", ".yaml"))) if os.path.isdir(wf_dir) else []
    other_ci = [f for f in (".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", ".circleci/config.yml")
                if os.path.exists(os.path.join(root, f))]
    try:
        head = subprocess.run(["git", "-C", root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
                              capture_output=True, text=True).stdout.strip()
        branch = head.split("/", 1)[1] if "/" in head else (subprocess.run(
            ["git", "-C", root, "branch", "--show-current"], capture_output=True, text=True).stdout.strip() or "main")
    except OSError:
        branch = "main"
    spec = {
        "repo": root,
        "default_branch": branch,
        "components": comps,
        "deploy": dict(deploy_evidence(root), environment="production"),
        "existing_ci": {"github_workflows": existing, "other": other_ci},
        "gaps": [g for g in (
            None if comps else "no component with a test or lint command was found",
            None if any(c["test"] for c in comps) else "no test command declared in the repo",
            None if any(c["lint"] for c in comps) else "no repo linter declared (actionlint still runs on workflows)",
            None if deploy_evidence(root)["command"] else "no deploy command found (Makefile, scripts/deploy.sh, package.json)",
        ) if g],
    }
    print(json.dumps(spec, indent=2))
    return 0 if comps else 3


if __name__ == "__main__":
    sys.exit(main())
