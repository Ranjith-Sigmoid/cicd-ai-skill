#!/usr/bin/env python3
"""Find hardcoded secrets in source, Dockerfiles, workflows, manifests and values files.

A lightweight built-in safety net. If gitleaks is installed, scan-secrets.sh
runs it too. Findings never print the secret value itself.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, SECRET_NAME_RE, looks_like_placeholder, rel, walk_files  # noqa: E402

PATTERNS = [
    ("SEC001", "private key block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("SEC002", "Azure storage account key", re.compile(r"AccountKey=[A-Za-z0-9+/=]{40,}")),
    ("SEC003", "Azure SAS token", re.compile(r"[?&]sig=[A-Za-z0-9%+/=]{30,}")),
    ("SEC004", "GitHub token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|github_pat_[A-Za-z0-9_]{60,}")),
    ("SEC005", "AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SEC006", "connection string with password",
     re.compile(r"(?i)(password|pwd)\s*=\s*(?!\$|\{|<|__)[^;\s'\"]{4,}\s*;")),
    ("SEC007", "URL with embedded credentials",
     re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@'\"]+:(?!\$|\{|<|__)[^@\s'\"/]{3,}@[^\s'\"]+")),
    ("SEC008", "Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("SEC009", "Azure client secret pattern", re.compile(r"\b[A-Za-z0-9_~.-]{3}8Q~[A-Za-z0-9_~.-]{31,34}\b")),
    ("SEC010", "JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]
ASSIGN_RE = re.compile(
    r"""(?ix)
    (?P<key>[A-Za-z_][A-Za-z0-9_.-]*)          # key
    ["']?\s*[:=]\s*                             # separator (yaml/env/json/code)
    (?P<q>["']?)(?P<val>[^"'\s#,;}]{6,})(?P=q)  # value
    """)
TEXT_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".java", ".kt", ".go", ".cs", ".rb",
            ".php", ".yml", ".yaml", ".json", ".properties", ".env", ".sh", ".tf", ".bicep", ".xml",
            ".toml", ".ini", ".cfg", ".conf", ".tpl", ".txt"}
# Keys that name or point at a secret rather than hold one (secretName, keyRef, tokenPath...).
NAME_KEY_RE = re.compile(r"(?i)(name|ref|path|file|id|kind|type|provider|store|url_env|env|keys|header)$")
ALLOW_MARK = "aks-cicd:allow-secret"
SAFE_VALUE_RE = re.compile(r"(?i)^(example|sample|dummy|placeholder|redacted|xxx+|\*+|your[-_].*|"
                           r"test|testing|localhost|password|secret|string|none|required|optional|"
                           r"(write|read|inherit)\W*)$")  # last group: GitHub permission/secrets keywords


def candidate(path):
    b = os.path.basename(path)
    ext = os.path.splitext(b)[1]
    if b.endswith((".example", ".sample", ".template", "-lock.json", ".lock")) or b == "package-lock.json":
        return False
    return ext in TEXT_EXT or b.startswith(("Dockerfile", ".env")) or b in ("Jenkinsfile",)


def scan(path, report):
    loc = rel(path)
    try:
        if os.path.getsize(path) > 1_000_000:
            return
        lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    except OSError:
        return
    for n, line in enumerate(lines, 1):
        if ALLOW_MARK in line:
            continue
        for rid, label, pat in PATTERNS:
            if pat.search(line):
                report.add("ERROR", rid, "%s:%d" % (loc, n), "possible %s" % label)
                break
        else:
            for m in ASSIGN_RE.finditer(line):
                key, val = m.group("key"), m.group("val")
                last = key.split(".")[-1]
                if not SECRET_NAME_RE.search(last) or NAME_KEY_RE.search(last):
                    continue
                if looks_like_placeholder(val) or SAFE_VALUE_RE.match(val) or \
                        val.startswith(("/", "./", "http://", "https://", "file:")) or \
                        re.match(r"^(vars|secrets|env|process|os|config|settings)\b", val) or \
                        re.match(r"^[A-Za-z_][\w.]*\(", val) or val.isupper() and "_" in val:
                    continue
                report.add("ERROR", "SEC100", "%s:%d" % (loc, n), "literal value assigned to %s" % key)
                break


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = Report("secretscan")
    n = 0
    for p in args.paths:
        if not os.path.exists(p):
            report.add("ERROR", "SEC000", p, "path does not exist")
            continue
        for f in walk_files(p, candidate):
            n += 1
            scan(f, report)
    report.add("INFO", "SEC999", "-", "scanned %d files under %d path(s)" % (n, len(args.paths)))
    return report.emit(args.json)


if __name__ == "__main__":
    sys.exit(main())
