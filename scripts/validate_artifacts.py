#!/usr/bin/env python3
"""Validate generated deployment artifacts in a directory.

Finds Terraform, Dockerfiles, Compose files, Kubernetes manifests, Helm
charts, GitHub Actions, Azure Pipelines, GitLab CI and CloudFormation, runs
the tools that are installed, and our own built-in rules where a tool is
missing. Every check reports exactly one status:

  passed       the check ran and found no errors
  failed       the check ran and found errors
  not_executed the check was skipped on purpose (needs access not granted)
  blocked      the check could not run (tool missing)

A check is never reported as passed unless it actually ran.

Usage: run.sh validate_artifacts.py <dir> [--allow-network] [--only PATHS] [--plan FILE] [--json report.json]
  --allow-network  permit checks that download providers/plugins (permission C)
                   (terraform init -backend=false). Only after the user grants it.
  --only PATHS     comma list of repo-relative paths; check only files under them
                   (e.g. --only infra or --only Dockerfile,.github). Use it for
                   per-area reports; the secret scan is limited the same way.
  --plan FILE      deployment plan used to load the client's CI rules
                   (default <dir>/.devops/deployment-plan.yaml when present).
                   Client cicd.action_pinning: sha makes tag-pinned actions fail.
Exit: 0 when nothing failed, 1 when any check failed.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import common  # noqa: E402

SKIP = {".git", "node_modules", ".terraform", ".venv", "venv", "__pycache__", ".devops"}
RESULTS = []
ONLY = []          # repo-relative path prefixes from --only
ROOT = None
CLIENT_RULES = {"action_pinning": "tag"}


def record(check, target, status, detail="", tool=None, findings=None):
    RESULTS.append({"check": check, "target": target, "status": status, "tool": tool,
                    "detail": detail.strip()[:4000], "findings": findings or []})


def run(cmd, cwd=None, timeout=300):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, f"{cmd[0]} not found"
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def have(tool):
    return shutil.which(tool) is not None


def in_scope(path):
    if not ONLY:
        return True
    r = os.path.relpath(path, ROOT)
    return any(r == o or r.startswith(o.rstrip("/") + "/") for o in ONLY)


def walk(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP]
        for fn in fns:
            p = os.path.join(dp, fn)
            if in_scope(p):
                yield p


def rel(p, root):
    return os.path.relpath(p, root)


# ---------- YAML helpers (tolerant of CloudFormation / Azure template tags) ----------
def yaml_docs(path):
    import yaml

    class Loose(yaml.SafeLoader):
        pass

    def any_tag(loader, suffix, node):
        if isinstance(node, yaml.ScalarNode):
            return loader.construct_scalar(node)
        if isinstance(node, yaml.SequenceNode):
            return loader.construct_sequence(node)
        return loader.construct_mapping(node)

    Loose.add_multi_constructor("!", any_tag)
    with open(path) as fh:
        return [d for d in yaml.load_all(fh, Loader=Loose) if d is not None]


# ---------- Terraform ----------
# tflint exits 0 = clean, 2 = issues found, 1 = could not run. Exit 1 is a real
# failure when the config does not parse, but an environment problem when the
# plugins cannot start or are missing (sandbox, no `tflint --init`, no network).
TFLINT_ENV_RE = re.compile(r"(?i)failed to initialize plugins|tflint --init|plugin[^\n]*(not found|failed|exited|start|connection|permission)")


def tflint_status(code, out):
    if code == 0:
        return "passed", out
    if code == 124 or (code == 1 and TFLINT_ENV_RE.search(out)):
        return "blocked", ("tflint could not start its plugins in this environment; record as blocked and move on, "
                           "do not debug the environment. Rerun where `tflint --init` has run. Detail: " + out[-600:])
    return "failed", out


def check_terraform(root, allow_network):
    dirs = sorted({os.path.dirname(p) for p in walk(root) if p.endswith(".tf")})
    for d in dirs:
        t = rel(d, root) or "."
        if not have("terraform"):
            record("terraform fmt", t, "blocked", "terraform not installed", "terraform")
            record("terraform validate", t, "blocked", "terraform not installed", "terraform")
        else:
            code, out = run(["terraform", "fmt", "-check", "-diff", "-recursive"], cwd=d)
            record("terraform fmt", t, "passed" if code == 0 else "failed", out, "terraform fmt -check")
            if not allow_network:
                record("terraform validate", t, "not_executed",
                       "needs `terraform init -backend=false`, which downloads providers from the registry; rerun with --allow-network after the user grants permission", "terraform validate")
            else:
                tmp = tempfile.mkdtemp(prefix="tfval-")
                shutil.copytree(d, os.path.join(tmp, "m"), ignore=shutil.ignore_patterns(".terraform", "*.tfstate*"))
                m = os.path.join(tmp, "m")
                code, out = run(["terraform", "init", "-backend=false", "-input=false", "-no-color"], cwd=m, timeout=600)
                if code != 0:
                    record("terraform validate", t, "blocked", "terraform init failed: " + out[-1500:], "terraform init")
                else:
                    code, out = run(["terraform", "validate", "-no-color"], cwd=m)
                    record("terraform validate", t, "passed" if code == 0 else "failed", out, "terraform validate")
                shutil.rmtree(tmp, ignore_errors=True)
        if have("tflint"):
            code, out = run(["tflint", "--chdir", d, "--no-color"])
            record("tflint", t, *tflint_status(code, out), "tflint")
        else:
            record("tflint", t, "blocked", "tflint not installed (not in Homebrew core: release binary from github.com/terraform-linters/tflint/releases, verify checksums.txt; needs permission C)", "tflint")
        # built-in rules
        findings = []
        text = "".join(open(p).read() for p in glob.glob(os.path.join(d, "*.tf")))
        if "required_providers" not in text:
            findings.append("providers are not pinned in required_providers")
        if re.search(r'version\s*=\s*">=\s*[0-9]', text) and "~>" not in text:
            findings.append("provider versions use open-ended >= only; prefer ~>")
        if re.search(r'backend\s+"local"', text):
            findings.append("local backend: use remote state for shared environments")
        if re.search(r'(?i)(password|secret|access_key|client_secret)\s*=\s*"[^"$]{6,}"', text):
            findings.append("literal secret value in Terraform; use a variable marked sensitive or a secret store reference")
        for kind in open_cidr_kinds(text):
            findings.append(kind)
        hard = [f for f in findings if "literal secret" in f]
        record("terraform rules (built-in)", t, "failed" if hard else "passed",
               "; ".join(findings) or "no findings", "built-in", findings)


OPENERS = re.compile(r'resource\s+"(\w+)"\s+"[\w-]+"\s*\{|\b(ingress|egress|route|security_rule)\s*\{')
INBOUND = "inbound from the internet (0.0.0.0/0): confirm public exposure is intended"
OUTBOUND = "outbound default route/egress to 0.0.0.0/0 (not public exposure)"
UNKNOWN = "0.0.0.0/0 used: check whether it is inbound exposure or outbound routing"


def open_cidr_kinds(text):
    """Classify each "0.0.0.0/0" by its enclosing resource/block and attribute."""
    out = set()
    for m in re.finditer(r'"0\.0\.0\.0/0"', text):
        before = text[:m.start()]
        line = before.rsplit("\n", 1)[-1]
        resource, block = None, None
        for o in OPENERS.finditer(before):
            if o.group(1):
                resource, block = o.group(1), None
            else:
                block = o.group(2)
        after = text[m.end():m.end() + 600]
        ctx = before[-600:] + after
        if block == "egress" or "destination" in line or (resource or "").endswith("_route") or block == "route" \
                or re.search(r'direction\s*=\s*"(Outbound|EGRESS)"', ctx):
            out.add(OUTBOUND)
        elif block == "ingress" or "source" in line or re.search(r'direction\s*=\s*"(Inbound|INGRESS)"', ctx) \
                or resource == "google_compute_firewall":
            out.add(INBOUND)
        else:
            out.add(UNKNOWN)
    return sorted(out)


# ---------- Dockerfile ----------
def dockerfile_rules(path):
    lines = open(path).read().splitlines()
    text = "\n".join(lines)
    errors, warns = [], []
    froms = [l for l in lines if re.match(r"(?i)^\s*FROM\s", l)]
    if not froms:
        errors.append("no FROM instruction")
    for l in froms:
        img = l.split()[1]
        if img.lower() == "scratch":
            continue
        if ":" not in img.split("/")[-1] and "@" not in img and not re.match(r"^\$", img):
            errors.append(f"base image '{img}' has no tag (implicit latest)")
        elif img.endswith(":latest"):
            errors.append(f"base image '{img}' uses :latest")
    user = [l for l in lines if re.match(r"(?i)^\s*USER\s", l)]
    if not user:
        errors.append("no USER instruction: container runs as root")
    elif re.match(r"(?i)^\s*USER\s+(root|0)(\s|:|$)", user[-1]):
        errors.append("final USER is root")
    for l in lines:
        if re.match(r"(?i)^\s*(ENV|ARG)\s+\S*(PASSWORD|SECRET|TOKEN|API_KEY|APIKEY|PRIVATE_KEY|ACCESS_KEY)\S*[ =]\S+", l):
            errors.append(f"secret passed via ENV/ARG: '{l.strip()[:60]}'")
        if re.match(r"(?i)^\s*ADD\s+(?!https?://)", l) and not re.search(r"\.(tar|tgz|tar\.gz)\b", l):
            warns.append("ADD used for local files; prefer COPY")
    if re.search(r"apt-get install(?![^\n]*--no-install-recommends)", text):
        warns.append("apt-get install without --no-install-recommends")
    if "apt-get install" in text and "rm -rf /var/lib/apt/lists" not in text:
        warns.append("apt lists not cleaned in the same layer")
    if re.search(r"pip install(?![^\n]*--no-cache-dir)", text):
        warns.append("pip install without --no-cache-dir")
    if re.search(r"(?i)^\s*COPY\s+\.\s+\.", text, re.M) and not os.path.exists(os.path.join(os.path.dirname(path), ".dockerignore")):
        warns.append("COPY . . without a .dockerignore")
    if len(froms) == 1 and re.search(r"(npm (ci|install)|go build|mvn|gradle|dotnet publish|tsc)", text):
        warns.append("single-stage build with build tools: consider multi-stage")
    return errors, warns


def check_docker(root):
    files = [p for p in walk(root) if re.match(r"(?i)^(dockerfile(\..+)?|.+\.dockerfile)$", os.path.basename(p))]
    for f in files:
        t = rel(f, root)
        if have("hadolint"):
            code, out = run(["hadolint", "--no-color", f])
            record("hadolint", t, "passed" if code == 0 else "failed", out, "hadolint")
        else:
            record("hadolint", t, "blocked", "hadolint not installed (brew install hadolint); built-in rules ran instead", "hadolint")
        errs, warns = dockerfile_rules(f)
        record("dockerfile rules (built-in)", t, "failed" if errs else "passed",
               "; ".join(errs + ["warn: " + w for w in warns]) or "no findings", "built-in", errs + warns)
    composes = [p for p in walk(root) if re.match(r"^(docker-)?compose(\.[\w-]+)?\.ya?ml$", os.path.basename(p))]
    for c in composes:
        t = rel(c, root)
        if have("docker"):
            code, out = run(["docker", "compose", "-f", c, "config", "-q"])
            if code != 0 and ("is not a docker command" in out or "unknown command" in out):
                record("docker compose config", t, "blocked", "docker compose plugin missing", "docker compose")
            else:
                record("docker compose config", t, "passed" if code == 0 else "failed", out, "docker compose config")
        else:
            record("docker compose config", t, "blocked", "docker not installed", "docker compose")


# ---------- Kubernetes ----------
WORKLOADS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}


def pod_spec(doc):
    spec = doc.get("spec") or {}
    if doc.get("kind") == "CronJob":
        spec = ((spec.get("jobTemplate") or {}).get("spec") or {})
    return ((spec.get("template") or {}).get("spec") or {})


def k8s_rules(docs, label):
    errors, warns = [], []
    for d in docs:
        if not isinstance(d, dict) or d.get("kind") not in WORKLOADS:
            continue
        name = f"{d.get('kind')}/{(d.get('metadata') or {}).get('name')}"
        ps = pod_spec(d)
        psc = ps.get("securityContext") or {}
        if ps.get("hostNetwork") or ps.get("hostPID"):
            errors.append(f"{name}: hostNetwork/hostPID enabled")
        for c in ps.get("containers") or []:
            cn = f"{name}/{c.get('name')}"
            img = c.get("image", "")
            if ":" not in img.split("/")[-1] or img.endswith(":latest"):
                errors.append(f"{cn}: image '{img}' not pinned to a tag")
            sc = c.get("securityContext") or {}
            if sc.get("privileged"):
                errors.append(f"{cn}: privileged container")
            if not (sc.get("runAsNonRoot") or psc.get("runAsNonRoot")):
                warns.append(f"{cn}: runAsNonRoot not set")
            if sc.get("allowPrivilegeEscalation", True):
                warns.append(f"{cn}: allowPrivilegeEscalation not false")
            res = c.get("resources") or {}
            if not (res.get("requests") and res.get("limits")):
                warns.append(f"{cn}: resource requests/limits missing")
            if d.get("kind") in ("Deployment", "StatefulSet", "DaemonSet"):
                if not c.get("readinessProbe"):
                    warns.append(f"{cn}: readinessProbe missing")
                if not c.get("livenessProbe"):
                    warns.append(f"{cn}: livenessProbe missing")
            for e in c.get("env") or []:
                if isinstance(e, dict) and "value" in e and re.search(r"(?i)(password|secret|token|api_?key)", str(e.get("name"))):
                    errors.append(f"{cn}: env {e.get('name')} has a literal value; use secretKeyRef")
    return errors, warns


def is_k8s_doc(d):
    return isinstance(d, dict) and "apiVersion" in d and "kind" in d and "metadata" in d


def check_kubernetes(root):
    chart_dirs = {os.path.dirname(p) for p in walk(root) if os.path.basename(p) == "Chart.yaml"}
    manifests = []
    for p in walk(root):
        if not p.endswith((".yaml", ".yml")) or any(p.startswith(c + os.sep) for c in chart_dirs):
            continue
        if "/.github/" in p or os.path.basename(p).startswith(("azure-pipelines", ".gitlab-ci", "docker-compose", "compose")):
            continue
        try:
            docs = yaml_docs(p)
        except Exception as e:  # noqa: BLE001
            if re.search(r"^apiVersion:", open(p).read(), re.M):
                record("kubernetes yaml parse", rel(p, root), "failed", str(e), "pyyaml")
            continue
        if docs and all(is_k8s_doc(d) for d in docs):
            manifests.append((p, docs))
    for p, docs in manifests:
        t = rel(p, root)
        if have("kubeconform"):
            code, out = run(["kubeconform", "-strict", "-summary", "-ignore-missing-schemas", p])
            record("kubeconform", t, "passed" if code == 0 else "failed", out, "kubeconform")
        else:
            record("kubeconform", t, "blocked", "kubeconform not installed (brew install kubeconform)", "kubeconform")
        errs, warns = k8s_rules(docs, t)
        record("kubernetes security rules (built-in)", t, "failed" if errs else "passed",
               "; ".join(errs + ["warn: " + w for w in warns]) or "no findings", "built-in", errs + warns)
    for c in sorted(chart_dirs):
        t = rel(c, root)
        if not have("helm"):
            record("helm lint", t, "blocked", "helm not installed", "helm")
            record("helm template", t, "blocked", "helm not installed", "helm")
            continue
        code, out = run(["helm", "lint", c])
        record("helm lint", t, "passed" if code == 0 else "failed", out, "helm lint")
        values = sorted(glob.glob(os.path.join(c, "values*.yaml")))
        for v in values or [None]:
            args = ["helm", "template", "check", c] + (["-f", v] if v and not v.endswith("/values.yaml") else [])
            code, out = run(args)
            label = f"{t} ({os.path.basename(v) if v else 'defaults'})"
            if code != 0:
                record("helm template", label, "failed", out, "helm template")
                continue
            record("helm template", label, "passed", "rendered", "helm template")
            import yaml
            docs = [d for d in yaml.safe_load_all(out) if d]
            errs, warns = k8s_rules(docs, label)
            record("kubernetes security rules (built-in)", label, "failed" if errs else "passed",
                   "; ".join(errs + ["warn: " + w for w in warns]) or "no findings", "built-in", errs + warns)
            if have("kubeconform"):
                tmp = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
                tmp.write(out)
                tmp.close()
                code, kout = run(["kubeconform", "-strict", "-summary", "-ignore-missing-schemas", tmp.name])
                record("kubeconform", label, "passed" if code == 0 else "failed", kout, "kubeconform")
                os.unlink(tmp.name)


# ---------- CI/CD ----------
SECRET_ECHO = re.compile(r"(echo|printf|cat)\b[^\n]*\$\{\{\s*secrets\.", re.I)


def gha_gate(path):
    """Own gate rules for a workflow: deploy depends on tests, no secret echo,
    least-privilege permissions."""
    import yaml
    errors, warns = [], []
    text = open(path).read()
    try:
        wf = yaml.safe_load(text) or {}
    except Exception as e:  # noqa: BLE001
        return [f"YAML parse error: {e}"], []
    jobs = wf.get("jobs") or {}
    triggers = wf.get("on", wf.get(True))  # YAML 1.1 reads `on` as True
    trig_names = set(triggers) if isinstance(triggers, (dict, list)) else {triggers}
    reusable = trig_names == {"workflow_call"}
    if "permissions" not in wf and not all("permissions" in (j or {}) for j in jobs.values()):
        warns.append("no top-level permissions block (defaults may be broad)")
    test_jobs = {n for n, j in jobs.items() if re.search(r"test|lint|check|verify|scan", n, re.I)
                 or any(re.search(r"\b(npm (run )?test|pytest|go test|mvn .*test|gradle.*test|dotnet test|vitest|jest|tox)\b", str(s.get("run", ""))) for s in (j or {}).get("steps") or [] if isinstance(s, dict))}
    for n, j in jobs.items():
        j = j or {}
        is_deploy = bool(re.search(r"deploy|release|publish|apply|rollout", n, re.I)) or "environment" in j \
            or "environment" in (j.get("with") or {})
        if not is_deploy or n in test_jobs or reusable:
            continue  # a reusable workflow is gated by its caller
        needs = j.get("needs") or []
        needs = [needs] if isinstance(needs, str) else needs
        seen, stack = set(), list(needs)
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            nx = (jobs.get(x) or {}).get("needs") or []
            stack += [nx] if isinstance(nx, str) else nx
        if test_jobs and not (seen & test_jobs):
            errors.append(f"deploy job '{n}' does not depend on a test job ({', '.join(sorted(test_jobs))})")
        if not test_jobs:
            errors.append(f"deploy job '{n}' exists but the workflow has no test job")
    if SECRET_ECHO.search(text):
        errors.append("a step prints a secret to the log")
    if re.search(r"uses:\s*[^@\s]+@(main|master)\b", text):
        warns.append("an action is pinned to a branch; pin to a tag or commit SHA")
    unpinned = sorted({u for u in re.findall(r"uses:\s*([^\s#]+)", text)
                       if not u.startswith(("./", "docker://")) and not re.search(r"@[0-9a-f]{40}$", u)})
    if unpinned and CLIENT_RULES.get("action_pinning") == "sha":
        errors.append("client requires actions pinned to a full commit SHA: " + ", ".join(unpinned))
    if re.search(r"azure/login|aws-actions/configure-aws-credentials|google-github-actions/auth", text) and "id-token: write" not in text:
        warns.append("cloud login without id-token: write (OIDC); check for stored keys")
    return errors, warns


def check_cicd(root):
    gha = [p for p in walk(root) if re.search(r"/\.github/workflows/[^/]+\.ya?ml$", p)]
    for f in gha:
        t = rel(f, root)
        if have("actionlint"):
            code, out = run(["actionlint", "-no-color", f], cwd=ROOT)
            if code != 0 and re.search(r'label "[^"]+" is unknown', out):
                out += ("\nhint: custom self-hosted runner labels need .github/actionlint.yaml "
                        "(self-hosted-runner: labels: [...]) — include that file in the write scope — "
                        "or pick the runner through a variable: runs-on: ${{ vars.DEPLOY_RUNNER || 'ubuntu-latest' }}")
            record("actionlint", t, "passed" if code == 0 else "failed", out, "actionlint")
        else:
            record("actionlint", t, "blocked", "actionlint not installed (brew install actionlint)", "actionlint")
        errs, warns = gha_gate(f)
        record("pipeline gate rules (built-in)", t, "failed" if errs else "passed",
               "; ".join(errs + ["warn: " + w for w in warns]) or "no findings", "built-in", errs + warns)
    azp = [p for p in walk(root) if re.match(r"^azure-pipelines.*\.ya?ml$", os.path.basename(p))]
    for f in azp:
        t = rel(f, root)
        errs, warns = [], []
        try:
            docs = yaml_docs(f)
            doc = docs[0] if docs else {}
        except Exception as e:  # noqa: BLE001
            record("azure pipelines yaml", t, "failed", str(e), "pyyaml")
            continue
        if not isinstance(doc, dict) or not any(k in doc for k in ("stages", "jobs", "steps", "extends")):
            errs.append("no stages, jobs, steps or extends at top level")
        stages = doc.get("stages") or []
        names = [s.get("stage") for s in stages if isinstance(s, dict)]
        for s in stages:
            if not isinstance(s, dict):
                continue
            for j in s.get("jobs") or []:
                if isinstance(j, dict) and "deployment" in j and not j.get("environment"):
                    errs.append(f"deployment job '{j.get('deployment')}' has no environment (no approvals possible)")
            if re.search(r"deploy|release|prod", str(s.get("stage")), re.I) and not s.get("dependsOn") and names.index(s.get("stage")) == 0:
                errs.append(f"deploy stage '{s.get('stage')}' runs first with no dependsOn")
        text = open(f).read()
        if re.search(r"(echo|Write-Host)[^\n]*\$\((\w*(secret|password|token)\w*)\)", text, re.I):
            errs.append("a step prints a secret variable")
        record("azure pipelines structure (built-in)", t, "failed" if errs else "passed",
               "; ".join(errs + warns) or "no findings", "built-in", errs + warns)
        record("azure pipelines server validation", t, "not_executed",
               "needs an Azure DevOps organization and `az pipelines` access (permission E)", "az pipelines")
    glc = [p for p in walk(root) if os.path.basename(p) == ".gitlab-ci.yml"]
    for f in glc:
        t = rel(f, root)
        try:
            doc = yaml_docs(f)[0]
            ok = isinstance(doc, dict)
            record("gitlab ci yaml", t, "passed" if ok else "failed", "parsed" if ok else "not a mapping", "pyyaml")
        except Exception as e:  # noqa: BLE001
            record("gitlab ci yaml", t, "failed", str(e), "pyyaml")
        record("gitlab ci lint (server)", t, "not_executed", "needs `glab ci lint` with a GitLab token (permission E)", "glab")


# ---------- CloudFormation / Bicep ----------
def check_cfn_bicep(root):
    for p in walk(root):
        if p.endswith((".yaml", ".yml", ".json")) and "AWSTemplateFormatVersion" in open(p, errors="ignore").read(4000):
            t = rel(p, root)
            if have("cfn-lint"):
                code, out = run(["cfn-lint", p])
                record("cfn-lint", t, "passed" if code == 0 else "failed", out, "cfn-lint")
            else:
                record("cfn-lint", t, "blocked", "cfn-lint not installed (pip install cfn-lint)", "cfn-lint")
            try:
                yaml_docs(p)
                record("cloudformation parse", t, "passed", "parsed", "pyyaml")
            except Exception as e:  # noqa: BLE001
                record("cloudformation parse", t, "failed", str(e), "pyyaml")
        if p.endswith(".bicep"):
            t = rel(p, root)
            if have("bicep"):
                code, out = run(["bicep", "build", p, "--stdout"])
                record("bicep build", t, "passed" if code == 0 else "failed", out[-2000:], "bicep")
            else:
                record("bicep build", t, "blocked", "bicep CLI not installed (az bicep install downloads it: permission C)", "bicep")


# ---------- Secrets ----------
def check_secrets(root):
    hits = []
    for p in walk(root):
        if os.path.getsize(p) > 1_000_000:
            continue
        try:
            text = open(p, errors="ignore").read()
        except OSError:
            continue
        for h in common.find_secrets(text):
            hits.append(f"{rel(p, root)}:{h['line']} {h['rule']}")
    record("secret exposure scan (built-in)", ",".join(ONLY) or ".", "failed" if hits else "passed",
           "; ".join(hits) or "no secret-like values found", "built-in", hits)


def load_client_rules(root, plan_path):
    plan_path = plan_path or os.path.join(root, ".devops", "deployment-plan.yaml")
    if not os.path.exists(plan_path):
        return
    try:
        plan = common.load_yaml(plan_path) or {}
        cfg = common.load_yaml(os.path.join(common.clients_dir(), plan.get("client_id") or "_default", "client-config.yaml")) or {}
    except Exception:  # noqa: BLE001  (missing PyYAML or client: keep defaults)
        return
    pin = ((cfg.get("cicd") or {}).get("action_pinning") or "tag").lower()
    CLIENT_RULES["action_pinning"] = pin
    CLIENT_RULES["client_id"] = plan.get("client_id")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--allow-network", action="store_true")
    ap.add_argument("--json", help="also write the report to this file")
    ap.add_argument("--only", help="comma list of repo-relative paths to check")
    ap.add_argument("--plan", help="deployment plan (for client CI rules)")
    args = ap.parse_args(argv)
    global ROOT, ONLY
    root = os.path.abspath(args.dir)
    ROOT = root
    ONLY = [o.strip().strip("/") for o in (args.only or "").split(",") if o.strip()]
    load_client_rules(root, args.plan)
    check_terraform(root, args.allow_network)
    check_docker(root)
    check_kubernetes(root)
    check_cicd(root)
    check_cfn_bicep(root)
    check_secrets(root)
    summary = {s: sum(1 for r in RESULTS if r["status"] == s) for s in ("passed", "failed", "not_executed", "blocked")}
    report = {"schema": "validation-report/v1", "root": root, "scope": ONLY or ["."], "client_rules": CLIENT_RULES, "summary": summary,
              "overall": "failed" if summary["failed"] else ("incomplete" if summary["blocked"] or summary["not_executed"] else "passed"),
              "results": RESULTS,
              "note": "passed only means the listed check ran clean; blocked/not_executed checks did not run"}
    out = json.dumps(report, indent=2)
    if args.json:
        with open(args.json, "w") as fh:
            fh.write(out)
    print(out)
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
