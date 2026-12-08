"""Shared helpers for plugin scripts."""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Bundled pure-Python PyYAML (MIT) so scripts work offline with plain python3.
# Appended, so an installed PyYAML still wins.
_VENDOR = os.path.join(os.path.dirname(__file__), "_vendor")
if _VENDOR not in sys.path:
    sys.path.append(_VENDOR)


def schema_validator(schema):
    """jsonschema's Draft 2020-12 validator if installed, else the bundled subset."""
    try:
        import jsonschema
        return jsonschema.Draft202012Validator(schema)
    except ImportError:
        import minischema
        return minischema.Validator(schema)

SECRET_PATTERNS = [
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("azure-storage-key", re.compile(r"AccountKey=[A-Za-z0-9+/=]{40,}")),
    ("connection-string-password", re.compile(r"(?i)\b(?:password|pwd)\s*=\s*(?!var\.|local\.|data\.|module\.|each\.)([^;\s'\"]{6,})")),
    ("url-credentials", re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:([^/\s:@]{4,})@")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("generic-assignment", re.compile(r"(?i)(?<![a-z0-9])(?:secret|token|api[_-]?key|password|passwd|client[_-]?secret)(?![a-z0-9])['\"]?\s*[:=]\s*['\"]?(?!\$\{|\$\(|<|\{\{|null|none|changeme|example|\*\*\*)([A-Za-z0-9/+_\-]{12,})")),
]


# obvious placeholders in examples and docs, e.g. postgresql://user:password@localhost
PLACEHOLDER_RE = re.compile(r"(?i)^(pass(word|wd)?|pwd|secret|changeme|change-me|example|dummy|test|xxx+|\*+|<[^>]*>|\$\{[^}]*\}|\$\w+|%\w+%|your[_-]?\w*)$")


def find_secrets(text):
    hits = []
    for name, rx in SECRET_PATTERNS:
        for m in rx.finditer(text):
            value = m.group(1) if m.groups() else None
            if value and PLACEHOLDER_RE.match(value):
                continue
            line = text.count("\n", 0, m.start()) + 1
            hits.append({"rule": name, "line": line})
    return hits


def load_yaml(path):
    import yaml  # installed or bundled in lib/_vendor
    with open(path) as fh:
        return yaml.safe_load(fh)


def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def clients_dir():
    return os.environ.get("DEVOPS_CLIENTS_DIR") or os.path.join(ROOT, "clients")


def catalog():
    return {s["id"]: s for s in load_json(os.path.join(ROOT, "knowledge", "services.json"))["services"]}


def registry():
    return load_json(os.path.join(ROOT, "knowledge", "external-skills.json"))
