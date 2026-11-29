"""Shared helpers for the aks-cicd-skill validators.

Every validator prints findings in one format so the skill (and the
validator test runner) can parse them the same way:

    [ERROR] DF004 path/to/Dockerfile:12 final stage runs as root
    RESULT: FAIL errors=1 warnings=0 info=0
"""
import json
import os
import re
import sys

SEVERITIES = ("ERROR", "WARN", "INFO")

SKIP_DIRS = {
    ".git", "node_modules", "vendor", "dist", "build", "target", "bin", "obj",
    ".venv", "venv", "__pycache__", ".next", ".nuxt", "coverage", ".terraform",
    ".idea", ".vscode", ".gradle", ".mvn", "out", ".aks-cicd",
}

# Names that usually hold credentials.
SECRET_NAME_RE = re.compile(
    r"(PASSWORD|PASSWD|PWD|SECRET|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY|"
    r"CLIENT_SECRET|CONNECTION_?STRING|CONN_?STR|CREDENTIAL|AUTH_KEY|SAS)",
    re.IGNORECASE,
)

# Values that are clearly references / placeholders rather than secrets.
PLACEHOLDER_RE = re.compile(
    r"^\s*$|\$\{\{|\$\{|\$\(|^\$[A-Za-z_]|__[A-Z0-9_]+__|^<[^>]+>$|\{\{.*\}\}|"
    r"^(true|false|null|none|changeme-in-keyvault)$|secretKeyRef|valueFrom",
    re.IGNORECASE,
)


def load_yaml_module():
    try:
        import yaml  # noqa: F401
        return yaml
    except ImportError:
        sys.stderr.write(
            "PyYAML is required. Install with: pip install -r "
            "<skill-dir>/scripts/requirements.txt\n"
        )
        sys.exit(4)


def looks_like_placeholder(value):
    return value is None or bool(PLACEHOLDER_RE.search(str(value)))


class Report:
    def __init__(self, tool):
        self.tool = tool
        self.findings = []

    def add(self, severity, rule, location, message):
        assert severity in SEVERITIES, severity
        self.findings.append(
            {"severity": severity, "rule": rule, "location": location, "message": message}
        )

    def count(self, severity):
        return sum(1 for f in self.findings if f["severity"] == severity)

    @property
    def failed(self):
        return self.count("ERROR") > 0

    def emit(self, as_json=False, quiet_info=False):
        if as_json:
            print(json.dumps({
                "tool": self.tool,
                "result": "FAIL" if self.failed else "PASS",
                "findings": self.findings,
            }, indent=2))
        else:
            for f in self.findings:
                if quiet_info and f["severity"] == "INFO":
                    continue
                print("[%s] %s %s %s" % (f["severity"], f["rule"], f["location"], f["message"]))
            print("RESULT: %s errors=%d warnings=%d info=%d" % (
                "FAIL" if self.failed else "PASS",
                self.count("ERROR"), self.count("WARN"), self.count("INFO")))
        return 1 if self.failed else 0


def walk_files(root, predicate):
    """Yield files under root (or root itself) matching predicate, skipping noise dirs."""
    if os.path.isfile(root):
        if predicate(root):
            yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            if predicate(path):
                yield path


def rel(path, base=None):
    try:
        r = os.path.relpath(path, base or os.getcwd())
    except ValueError:
        return path
    return os.path.abspath(path) if r.startswith("..") else r
