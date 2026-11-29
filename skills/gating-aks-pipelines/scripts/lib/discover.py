#!/usr/bin/env python3
"""Build an application inventory for a repository (workflow Step 1).

Read-only. Emits JSON (default) or Markdown. Every fact records where it came
from so the skill never presents a guess as a finding.

Exit codes: 0 inventory produced, 3 no deployable components found.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SKIP_DIRS, SECRET_NAME_RE, load_yaml_module  # noqa: E402

yaml = load_yaml_module()

MANIFESTS = {
    "package.json": "node",
    "requirements.txt": "python",
    "pyproject.toml": "python",
    "setup.py": "python",
    "Pipfile": "python",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "java",
    "go.mod": "go",
    "Cargo.toml": "rust",
    "composer.json": "php",
    "Gemfile": "ruby",
}
NON_DEPLOYABLE_DIRS = {"e2e", "tests", "test", "cypress", "docs", "examples",
                       "scripts", "tools", "benchmarks", "fixtures", "samples"}
LIBRARY_DIR_HINTS = {"libs", "lib", "packages", "shared", "common", "core"}

FRONTEND_DEPS = {"react", "react-dom", "vue", "@angular/core", "svelte", "next",
                 "nuxt", "vite", "preact", "solid-js", "@sveltejs/kit"}
NODE_SERVER_DEPS = {"express", "fastify", "koa", "@nestjs/core", "hapi", "@hapi/hapi",
                    "restify", "apollo-server", "@apollo/server", "socket.io"}
PY_WEB_DEPS = {"fastapi": "FastAPI", "flask": "Flask", "django": "Django",
               "starlette": "Starlette", "aiohttp": "aiohttp", "tornado": "Tornado",
               "celery": "Celery (worker)", "gunicorn": None, "uvicorn": None}
DATA_IMAGES = {"postgres": "PostgreSQL", "mysql": "MySQL", "mariadb": "MariaDB",
               "mongo": "MongoDB", "redis": "Redis", "rabbitmq": "RabbitMQ",
               "kafka": "Kafka", "elasticsearch": "Elasticsearch",
               "mcr.microsoft.com/mssql": "SQL Server", "cassandra": "Cassandra",
               "memcached": "Memcached", "zookeeper": "ZooKeeper", "minio": "MinIO"}
MANAGED_ALTERNATIVE = {"PostgreSQL": "Azure Database for PostgreSQL Flexible Server",
                       "MySQL": "Azure Database for MySQL Flexible Server",
                       "SQL Server": "Azure SQL Database",
                       "MongoDB": "Azure Cosmos DB for MongoDB",
                       "Redis": "Azure Cache for Redis",
                       "RabbitMQ": "Azure Service Bus",
                       "Kafka": "Azure Event Hubs (Kafka endpoint)"}
CI_FILES = [".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile",
            "bitbucket-pipelines.yml", ".circleci/config.yml", "cloudbuild.yaml"]
SECURITY_TOOL_FILES = {
    ".snyk": "Snyk", "trivy.yaml": "Trivy", "trivy.yml": "Trivy", ".trivyignore": "Trivy",
    "sonar-project.properties": "SonarQube/SonarCloud", ".gitleaks.toml": "Gitleaks",
    ".checkov.yml": "Checkov", ".checkov.yaml": "Checkov", ".hadolint.yaml": "Hadolint",
    ".github/dependabot.yml": "Dependabot", ".github/codeql": "CodeQL",
    "renovate.json": "Renovate", ".semgrep.yml": "Semgrep", "aqua.yaml": "Aqua",
}
WORKFLOW_TOOL_HINTS = {
    "aquasecurity/trivy-action": "Trivy", "snyk/actions": "Snyk",
    "github/codeql-action": "CodeQL", "sonarsource/": "SonarQube/SonarCloud",
    "aquasecurity/aqua": "Aqua", "argonsecurity": "Aqua", "gitleaks": "Gitleaks",
    "checkov": "Checkov", "hadolint": "Hadolint", "anchore/scan-action": "Grype",
    "microsoft/security-devops-action": "Microsoft Security DevOps",
}
ENV_PATTERNS = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"process\.env\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"),
    re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.environ(?:\.get)?\(?\[?['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"os\.getenv\(['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"System\.getenv\(\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"os\.Getenv\(\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"GetEnvironmentVariable\(\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"\$\{([A-Z][A-Z0-9_]+)(?::[^}]*)?\}"),  # Spring / compose style
]
SOURCE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".java", ".kt",
              ".go", ".cs", ".rb", ".php", ".yml", ".yaml", ".properties"}
PORT_PATTERNS = [
    re.compile(r"\.listen\(\s*(\d{2,5})"),
    re.compile(r"PORT\s*(?:\|\||\?\?|or|,)\s*['\"]?(\d{2,5})"),
    re.compile(r"--port[= ](\d{2,5})"),
    re.compile(r"server\.port\s*[=:]\s*(\d{2,5})"),
    re.compile(r"port\s*=\s*(\d{2,5})"),
]


def read(path, limit=400_000):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def load_json(path):
    try:
        return json.loads(read(path))
    except (ValueError, TypeError):
        return {}


def iter_dirs(root, max_depth=5):
    root_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in SKIP_DIRS and not d.startswith("."))
        if dirpath.count(os.sep) - root_depth >= max_depth:
            dirnames[:] = []
        yield dirpath, filenames


def find_dockerfiles(path):
    try:
        names = os.listdir(path)
    except OSError:
        return []
    return sorted(n for n in names if n == "Dockerfile" or n.startswith("Dockerfile.")
                  or n.endswith(".Dockerfile"))


def py_deps(path):
    deps = set()
    for name in ("requirements.txt", "requirements.in", "Pipfile", "pyproject.toml", "setup.py"):
        text = read(os.path.join(path, name)).lower()
        for dep in PY_WEB_DEPS:
            if re.search(r"(^|[\s\"'\[,])%s([\s\"'=<>~!\[,;]|$)" % re.escape(dep), text, re.M):
                deps.add(dep)
        if "pytest" in text:
            deps.add("pytest")
    return deps


def detect_node(path, info):
    pkg = load_json(os.path.join(path, "package.json"))
    info["name"] = pkg.get("name") or os.path.basename(path)
    deps = set(pkg.get("dependencies", {})) | set(pkg.get("devDependencies", {}))
    scripts = pkg.get("scripts", {}) or {}
    if os.path.exists(os.path.join(path, "pnpm-lock.yaml")):
        tool = "pnpm"
    elif os.path.exists(os.path.join(path, "yarn.lock")):
        tool = "yarn"
    else:
        tool = "npm"
    info["build_tool"] = tool
    info["lockfile"] = any(os.path.exists(os.path.join(path, f)) for f in
                           ("package-lock.json", "yarn.lock", "pnpm-lock.yaml"))
    fw = sorted(deps & (FRONTEND_DEPS | NODE_SERVER_DEPS))
    info["frameworks"] = fw
    info["is_frontend"] = bool(deps & FRONTEND_DEPS) and not (deps & NODE_SERVER_DEPS)
    info["is_server"] = bool(deps & NODE_SERVER_DEPS)
    install = {"npm": "npm ci" if info["lockfile"] else "npm install",
               "yarn": "yarn install --frozen-lockfile", "pnpm": "pnpm install --frozen-lockfile"}[tool]
    run = {"npm": "npm run", "yarn": "yarn", "pnpm": "pnpm"}[tool]
    cmds = {"install": {"cmd": install, "source": "convention(%s lockfile)" % tool}}
    for key in ("build", "test", "lint", "start"):
        if key in scripts and "no test specified" not in scripts[key]:
            cmds[key] = {"cmd": "%s %s" % (run, key), "source": "package.json scripts.%s" % key,
                         "resolves_to": scripts[key]}
    info["commands"] = cmds
    info["has_entrypoint"] = "start" in scripts or bool(pkg.get("bin"))
    info["is_workspace_root"] = bool(pkg.get("workspaces"))
    info["declares_library"] = (not info["has_entrypoint"]) and bool(
        pkg.get("main") or pkg.get("exports") or pkg.get("types"))
    engines = (pkg.get("engines") or {}).get("node")
    nvmrc = read(os.path.join(path, ".nvmrc")).strip()
    info["runtime_version"] = {"value": engines or nvmrc or None,
                               "source": "package.json engines" if engines else (".nvmrc" if nvmrc else "not declared")}
    info["dependency_names"] = sorted(deps)
    local = {}
    for section in ("dependencies", "devDependencies"):
        for k, v in (pkg.get(section) or {}).items():
            if str(v).startswith(("file:", "link:", "workspace:")):
                local[k] = v
    if local:
        info["local_dependencies"] = local
        if any(str(v).startswith(("file:../", "link:../")) for v in local.values()):
            info["build_context_hint"] = "repo root (depends on paths outside the service directory)"


def detect_python(path, info):
    deps = py_deps(path)
    info["name"] = os.path.basename(path)
    info["frameworks"] = sorted(PY_WEB_DEPS[d] for d in deps if PY_WEB_DEPS.get(d))
    info["is_server"] = bool(deps & {"fastapi", "flask", "django", "starlette", "aiohttp",
                                     "tornado", "uvicorn", "gunicorn", "celery"})
    info["is_frontend"] = False
    if os.path.exists(os.path.join(path, "poetry.lock")):
        info["build_tool"] = "poetry"
        install = "poetry install --no-root"
    elif os.path.exists(os.path.join(path, "requirements.txt")):
        info["build_tool"] = "pip"
        install = "pip install -r requirements.txt"
    else:
        info["build_tool"] = "pip"
        install = "pip install ."
    cmds = {"install": {"cmd": install, "source": "convention(%s)" % info["build_tool"]}}
    if "pytest" in deps or os.path.isdir(os.path.join(path, "tests")):
        cmds["test"] = {"cmd": "pytest", "source": "pytest in deps" if "pytest" in deps else "tests/ dir present",
                        "needs_confirmation": "pytest" not in deps}
    entry = None
    for cand in ("manage.py", "main.py", "app.py", "wsgi.py", "asgi.py", "app/main.py", "src/main.py"):
        if os.path.exists(os.path.join(path, cand)):
            entry = cand
            break
    procfile = read(os.path.join(path, "Procfile")).strip()
    if procfile:
        cmds["start"] = {"cmd": procfile.split(":", 1)[-1].strip(), "source": "Procfile"}
    info["entry_module"] = entry
    info["commands"] = cmds
    info["has_entrypoint"] = bool(entry or procfile)
    info["declares_library"] = (not info["is_server"]) and (
        os.path.exists(os.path.join(path, "setup.py")) or os.path.exists(os.path.join(path, "pyproject.toml")))
    ver = read(os.path.join(path, ".python-version")).strip()
    info["runtime_version"] = {"value": ver or None, "source": ".python-version" if ver else "not declared"}
    info["is_workspace_root"] = False


def detect_java(path, info):
    pom = read(os.path.join(path, "pom.xml"))
    gradle = read(os.path.join(path, "build.gradle")) + read(os.path.join(path, "build.gradle.kts"))
    text = pom + gradle
    info["name"] = (re.search(r"<artifactId>([^<]+)</artifactId>", pom) or [None, os.path.basename(path)])[1]
    info["build_tool"] = "maven" if pom else "gradle"
    info["frameworks"] = (["Spring Boot"] if "spring-boot" in text else []) + \
                         (["Quarkus"] if "quarkus" in text else []) + (["Micronaut"] if "micronaut" in text else [])
    info["is_server"] = bool(info["frameworks"]) or "spring-boot-starter-web" in text
    info["is_frontend"] = False
    wrapper = os.path.exists(os.path.join(path, "mvnw" if pom else "gradlew"))
    if pom:
        b = "./mvnw" if wrapper else "mvn"
        cmds = {"build": {"cmd": "%s -B -DskipTests package" % b, "source": "convention(maven)"},
                "test": {"cmd": "%s -B test" % b, "source": "convention(maven)"}}
    else:
        b = "./gradlew" if wrapper else "gradle"
        cmds = {"build": {"cmd": "%s build -x test" % b, "source": "convention(gradle)"},
                "test": {"cmd": "%s test" % b, "source": "convention(gradle)"}}
    info["commands"] = cmds
    info["has_entrypoint"] = info["is_server"] or "<packaging>jar</packaging>" in pom
    info["is_workspace_root"] = "<modules>" in pom
    info["declares_library"] = not info["is_server"] and not info["is_workspace_root"]
    jv = re.search(r"<(?:java\.version|maven\.compiler\.release)>(\d+)<", pom) or \
        re.search(r"languageVersion\s*=\s*JavaLanguageVersion\.of\((\d+)\)", gradle)
    info["runtime_version"] = {"value": jv.group(1) if jv else None,
                               "source": "build file" if jv else "not declared"}


def detect_go(path, info):
    mod = read(os.path.join(path, "go.mod"))
    m = re.search(r"^module\s+(\S+)", mod, re.M)
    info["name"] = m.group(1).split("/")[-1] if m else os.path.basename(path)
    info["build_tool"] = "go"
    info["frameworks"] = [f for f in ("gin-gonic/gin", "labstack/echo", "gofiber/fiber", "go-chi/chi")
                          if f in mod]
    has_main = any("package main" in read(os.path.join(dp, f))
                   for dp, fs in iter_dirs(path, 3) for f in fs if f.endswith(".go"))
    info["is_server"] = has_main
    info["is_frontend"] = False
    info["commands"] = {"build": {"cmd": "go build ./...", "source": "convention(go)"},
                        "test": {"cmd": "go test ./...", "source": "convention(go)"}}
    info["has_entrypoint"] = has_main
    info["declares_library"] = not has_main
    gv = re.search(r"^go\s+(\d+\.\d+)", mod, re.M)
    info["runtime_version"] = {"value": gv.group(1) if gv else None, "source": "go.mod" if gv else "not declared"}
    info["is_workspace_root"] = False


def detect_dotnet(path, info, csproj):
    text = read(os.path.join(path, csproj))
    info["name"] = csproj[:-7]
    info["build_tool"] = "dotnet"
    web = "Microsoft.NET.Sdk.Web" in text
    info["frameworks"] = ["ASP.NET Core"] if web else []
    info["is_server"] = web or "<OutputType>Exe</OutputType>" in text
    info["is_frontend"] = False
    info["commands"] = {"build": {"cmd": "dotnet publish -c Release", "source": "convention(dotnet)"}}
    if "Test" in csproj or "xunit" in text.lower() or "nunit" in text.lower():
        info["commands"]["test"] = {"cmd": "dotnet test", "source": "test project"}
    info["has_entrypoint"] = info["is_server"]
    info["declares_library"] = not info["is_server"]
    tf = re.search(r"<TargetFramework>([^<]+)<", text)
    info["runtime_version"] = {"value": tf.group(1) if tf else None, "source": "csproj" if tf else "not declared"}
    info["is_workspace_root"] = False


def scan_source(path, max_files=400):
    env_vars, ports = {}, set()
    count = 0
    for dirpath, files in iter_dirs(path, 6):
        for f in files:
            ext = os.path.splitext(f)[1]
            if ext not in SOURCE_EXT and not f.startswith(".env"):
                continue
            count += 1
            if count > max_files:
                break
            fp = os.path.join(dirpath, f)
            text = read(fp, 200_000)
            relp = os.path.relpath(fp, path)
            for pat in ENV_PATTERNS:
                for m in pat.finditer(text):
                    env_vars.setdefault(m.group(1), set()).add(relp)
            for pat in PORT_PATTERNS:
                for m in pat.finditer(text):
                    ports.add(int(m.group(1)))
            if f.startswith(".env") and not f.endswith((".example", ".sample", ".template")):
                for line in text.splitlines():
                    if "=" in line and not line.strip().startswith("#"):
                        env_vars.setdefault(line.split("=", 1)[0].strip(), set()).add(relp)
    out = []
    for name in sorted(env_vars):
        out.append({"name": name, "files": sorted(env_vars[name])[:5],
                    "likely_secret": bool(SECRET_NAME_RE.search(name)) or (name.endswith(("_URL", "_URI", "_DSN")) and
                                    any(k in name for k in ("DATABASE", "DB_", "REDIS", "MONGO", "AMQP", "RABBIT", "SERVICEBUS", "POSTGRES", "MYSQL")))})
    return out, sorted(p for p in ports if 80 <= p <= 65535)


def dockerfile_ports(path, dockerfiles):
    ports = set()
    for d in dockerfiles:
        for m in re.finditer(r"^\s*EXPOSE\s+(\d+)", read(os.path.join(path, d)), re.M | re.I):
            ports.add(int(m.group(1)))
    return sorted(ports)


def parse_compose(root):
    found = []
    for name in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml",
                 "docker-compose.override.yml"):
        p = os.path.join(root, name)
        if not os.path.exists(p):
            continue
        try:
            doc = yaml.safe_load(read(p)) or {}
        except yaml.YAMLError:
            continue
        for svc, spec in (doc.get("services") or {}).items():
            spec = spec or {}
            build = spec.get("build")
            ctx = build if isinstance(build, str) else (build or {}).get("context")
            deps = spec.get("depends_on") or []
            if isinstance(deps, dict):
                deps = list(deps)
            env = spec.get("environment") or {}
            if isinstance(env, list):
                env = dict(e.split("=", 1) if "=" in e else (e, "") for e in env)
            ports = []
            for prt in spec.get("ports") or []:
                m = re.search(r"(\d+)(?:/\w+)?$", str(prt))
                if m:
                    ports.append(int(m.group(1)))
            found.append({"file": name, "service": svc, "image": spec.get("image"),
                          "build_context": os.path.normpath(os.path.join(root, ctx)) if ctx else None,
                          "depends_on": deps, "environment": env, "container_ports": ports})
    return found


def app_name(root):
    try:
        url = subprocess.run(["git", "-C", root, "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        if url:
            return re.sub(r"\.git$", "", url.rstrip("/").split("/")[-1].split(":")[-1]), "git remote origin"
    except (OSError, subprocess.SubprocessError):
        pass
    pkg = load_json(os.path.join(root, "package.json"))
    if pkg.get("name"):
        return pkg["name"], "root package.json"
    m = re.search(r"^#\s+(.+)$", read(os.path.join(root, "README.md")), re.M)
    if m:
        return m.group(1).strip(), "README.md title"
    return os.path.basename(os.path.abspath(root)), "directory name (confirm with user)"


def find_existing(root):
    workflows, helm, k8s, ci, sec, config = [], [], [], [], {}, []
    wf_dir = os.path.join(root, ".github", "workflows")
    if os.path.isdir(wf_dir):
        for f in sorted(os.listdir(wf_dir)):
            if f.endswith((".yml", ".yaml")):
                rp = os.path.join(".github", "workflows", f)
                workflows.append(rp)
                text = read(os.path.join(wf_dir, f)).lower()
                for hint, tool in WORKFLOW_TOOL_HINTS.items():
                    if hint in text:
                        sec.setdefault(tool, []).append(rp)
    for f in CI_FILES:
        if os.path.exists(os.path.join(root, f)):
            ci.append(f)
    for f, tool in SECURITY_TOOL_FILES.items():
        if os.path.exists(os.path.join(root, f)):
            sec.setdefault(tool, []).append(f)
    for dirpath, files in iter_dirs(root, 6):
        relp = os.path.relpath(dirpath, root)
        if "Chart.yaml" in files:
            helm.append(relp)
        for f in files:
            fp = os.path.join(dirpath, f)
            r = os.path.normpath(os.path.join(relp, f))
            if f.endswith((".yml", ".yaml")) and "templates" not in dirpath.split(os.sep) \
                    and not r.startswith(".github"):
                head = read(fp, 20_000)
                if re.search(r"^apiVersion:", head, re.M) and re.search(r"^kind:", head, re.M) \
                        and f != "Chart.yaml":
                    k8s.append(r)
            if f.startswith(("appsettings", "application")) and f.endswith((".json", ".yml", ".yaml", ".properties")) \
                    or f in (".env.example", ".env.sample", ".env.template", "config.json") or f == ".env":
                config.append(r)
    return {"github_workflows": workflows, "other_ci": ci, "helm_charts": helm,
            "kubernetes_manifests": k8s, "config_files": config,
            "security_tools": {k: sorted(set(v)) for k, v in sorted(sec.items())}}


def classify(info, relpath, compose_built):
    parts = set(relpath.split(os.sep))
    if info.get("is_workspace_root"):
        return "workspace-root", "declares workspaces/modules; aggregates other packages"
    if parts & NON_DEPLOYABLE_DIRS and not info["dockerfiles"] and not compose_built:
        return "non-deployable", "lives under a test/docs/tooling directory"
    if info["dockerfiles"] or compose_built:
        return "service", "has Dockerfile" if info["dockerfiles"] else "built by docker-compose"
    if info.get("is_frontend") and "build" in info.get("commands", {}):
        return "service", "frontend framework with a build script"
    if info.get("is_server") and info.get("has_entrypoint"):
        return "service", "server framework with an entrypoint"
    if info.get("declares_library") or parts & LIBRARY_DIR_HINTS:
        return "library", "no runnable entrypoint; declares main/exports or lives in a library dir"
    if info.get("is_server") or info.get("has_entrypoint"):
        return "needs-confirmation", "partial signals (framework or entrypoint, not both)"
    return "needs-confirmation", "build manifest only; purpose unclear"


def discover(root):
    root = os.path.abspath(root)
    compose = parse_compose(root)
    compose_by_ctx = {c["build_context"]: c for c in compose if c["build_context"]}
    components = []
    seen = set()
    for dirpath, files in iter_dirs(root):
        lang = None
        csproj = [f for f in files if f.endswith(".csproj")]
        for m, l in MANIFESTS.items():
            if m in files:
                lang = l
                break
        if csproj and not lang:
            lang = "dotnet"
        if not lang or dirpath in seen:
            continue
        seen.add(dirpath)
        relpath = os.path.relpath(dirpath, root)
        info = {"path": relpath, "language": lang, "dockerfiles": find_dockerfiles(dirpath)}
        if lang == "node":
            detect_node(dirpath, info)
        elif lang == "python":
            detect_python(dirpath, info)
        elif lang == "java":
            detect_java(dirpath, info)
        elif lang == "go":
            detect_go(dirpath, info)
        elif lang == "dotnet":
            detect_dotnet(dirpath, info, csproj[0])
        else:
            info.update(name=os.path.basename(dirpath), build_tool=lang, frameworks=[],
                        commands={}, is_server=False, is_frontend=False, has_entrypoint=False,
                        runtime_version={"value": None, "source": "not inspected"})
        comp = compose_by_ctx.get(dirpath)
        kind, reason = classify(info, relpath, bool(comp))
        info["classification"] = kind
        info["classification_reason"] = reason
        info["tier"] = ("frontend" if info.get("is_frontend") else "backend") if kind == "service" else None
        env_vars, ports = scan_source(dirpath)
        info["env_vars"] = env_vars
        info["port_candidates"] = sorted(set(ports + dockerfile_ports(dirpath, info["dockerfiles"]) +
                                             (comp or {}).get("container_ports", [])))
        info["compose_service"] = comp["service"] if comp else None
        info.pop("dependency_names", None)
        components.append(info)

    # Data tier from compose images and migration folders.
    data = []
    for c in compose:
        if c["build_context"] or not c["image"]:
            continue
        img = str(c["image"]).lower()
        for key, label in DATA_IMAGES.items():
            if img.startswith(key) or ("/" + key) in img:
                data.append({"name": c["service"], "technology": label, "image": c["image"],
                             "source": c["file"],
                             "recommendation": "Prefer %s; deploy in-cluster only if the team asks." %
                             MANAGED_ALTERNATIVE.get(label, "a managed Azure service")})
                break
    migrations = []
    for dirpath, files in iter_dirs(root):
        base = os.path.basename(dirpath)
        if base in ("migrations", "migration", "flyway", "liquibase", "alembic", "prisma") or \
                any(f.endswith(".sql") for f in files) and "db" in dirpath.split(os.sep):
            migrations.append(os.path.relpath(dirpath, root))

    # Dependencies: compose depends_on + env values pointing at another component.
    names = {c["compose_service"]: c["path"] for c in components if c["compose_service"]}
    names.update({d["name"]: "data:" + d["name"] for d in data})
    deps = []
    for c in compose:
        src = names.get(c["service"])
        if not src:
            continue
        for d in c["depends_on"]:
            deps.append({"from": src, "to": names.get(d, d), "evidence": "%s depends_on" % c["file"]})
        for k, v in c["environment"].items():
            for other in names:
                if other != c["service"] and re.search(r"(//|@|^)%s([:/]|$)" % re.escape(other), str(v)):
                    deps.append({"from": src, "to": names[other], "evidence": "%s env %s" % (c["file"], k)})
    uniq = {(d["from"], d["to"]): d for d in deps}

    name, name_src = app_name(root)
    services = [c for c in components if c["classification"] == "service"]
    return {
        "application": {"name": name, "name_source": name_src, "root": root},
        "languages": sorted({c["language"] for c in components}),
        "summary": {
            "services": len(services),
            "frontend": sum(1 for c in services if c["tier"] == "frontend"),
            "backend": sum(1 for c in services if c["tier"] == "backend"),
            "data_components": len(data),
            "missing_dockerfiles": [c["path"] for c in services if not c["dockerfiles"]],
            "needs_confirmation": [c["path"] for c in components if c["classification"] == "needs-confirmation"],
        },
        "components": components,
        "data_tier": data,
        "migrations": migrations,
        "dependencies": list(uniq.values()),
        "compose_files": sorted({c["file"] for c in compose}),
        "existing": find_existing(root),
    }


def to_markdown(inv):
    a = inv["application"]
    s = inv["summary"]
    lines = ["# Application inventory: %s" % a["name"], "",
             "_Name source: %s_" % a["name_source"], "",
             "| Path | Name | Class | Tier | Language | Framework | Dockerfile | Ports |",
             "|---|---|---|---|---|---|---|---|"]
    for c in inv["components"]:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            c["path"], c.get("name"), c["classification"], c["tier"] or "-", c["language"],
            ", ".join(c.get("frameworks") or []) or "-", ", ".join(c["dockerfiles"]) or "MISSING",
            ", ".join(map(str, c["port_candidates"])) or "?"))
    for c in inv["components"]:
        if c.get("build_context_hint"):
            lines.append("")
            lines.append("> %s: build context must be the %s: %s" % (
                c["path"], c["build_context_hint"], ", ".join("%s=%s" % kv for kv in c["local_dependencies"].items())))
    lines += ["", "## Data tier"]
    lines += ["- %s (%s, %s) - %s" % (d["name"], d["technology"], d["image"], d["recommendation"])
              for d in inv["data_tier"]] or ["- none detected"]
    lines += ["", "## Dependencies"]
    lines += ["- %s -> %s (%s)" % (d["from"], d["to"], d["evidence"]) for d in inv["dependencies"]] or ["- none detected"]
    e = inv["existing"]
    lines += ["", "## Existing configuration",
              "- GitHub workflows: %s" % (", ".join(e["github_workflows"]) or "none"),
              "- Other CI: %s" % (", ".join(e["other_ci"]) or "none"),
              "- Helm charts: %s" % (", ".join(e["helm_charts"]) or "none"),
              "- Kubernetes manifests: %s" % (", ".join(e["kubernetes_manifests"]) or "none"),
              "- Security tools: %s" % (", ".join("%s (%s)" % (k, ", ".join(v)) for k, v in e["security_tools"].items()) or "none"),
              "", "## Needs attention",
              "- Missing Dockerfiles: %s" % (", ".join(s["missing_dockerfiles"]) or "none"),
              "- Needs confirmation: %s" % (", ".join(s["needs_confirmation"]) or "none")]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--format", choices=("json", "md"), default="json")
    ap.add_argument("--out", help="also write the JSON inventory to this file")
    args = ap.parse_args()
    if not os.path.isdir(args.repo):
        print("ERROR: repository path not found: %s" % args.repo, file=sys.stderr)
        return 3
    inv = discover(args.repo)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as fh:
            json.dump(inv, fh, indent=2)
    print(json.dumps(inv, indent=2) if args.format == "json" else to_markdown(inv))
    if not inv["summary"]["services"] and not inv["summary"]["needs_confirmation"]:
        print("ERROR: no deployable components found. Ask the user where the application "
              "source lives before continuing.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
