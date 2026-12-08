#!/usr/bin/env python3
"""Read-only application codebase analyzer.

Scans a repo and prints JSON describing what it found. Every detected fact
carries the file it came from (evidence). Anything guessed is listed under
"inferred" with the reason, never mixed with facts. The script never writes
to the scanned repo.

Usage: analyze_codebase.py <repo-dir> [--max-files N]
Stdlib only.
"""
import json
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
             "target", ".terraform", ".next", ".idea", ".vscode", "vendor", ".devops"}
TEXT_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".go", ".java", ".kt",
            ".cs", ".rb", ".php", ".rs", ".json", ".yaml", ".yml", ".toml", ".env",
            ".properties", ".cfg", ".ini", ".tf", ".bicep", ".sh", ".conf", ".xml",
            ".gradle", ".csproj", ".txt", ".md", ""}
MAX_BYTES = 200_000
# run/test commands documented in README/Makefile
DOC_CMD_RE = re.compile(r"(?m)(?<![\w-])(uvicorn|gunicorn|hypercorn|celery|flask run|python -m [\w.]+|pytest|npm (?:run )?(?:start|test|dev)|node [\w./-]+\.js|go run [\w./]+|dotnet run|java -jar [\w./-]+)[^`\n]*")
# monitoring configured only through environment variables
ENV_MONITORING = {"APPLICATIONINSIGHTS_CONNECTION_STRING": "Application Insights", "APPINSIGHTS_INSTRUMENTATIONKEY": "Application Insights",
                  "OTEL_EXPORTER_OTLP_ENDPOINT": "OpenTelemetry", "SENTRY_DSN": "Sentry", "DD_API_KEY": "Datadog", "NEW_RELIC_LICENSE_KEY": "New Relic"}

# dependency name (lower-case substring match on manifest dependency names) -> (category, label)
DEP_SIGNALS = {
    # frameworks
    "express": ("framework", "Express"), "fastify": ("framework", "Fastify"),
    "@nestjs/core": ("framework", "NestJS"), "next": ("framework", "Next.js"),
    "koa": ("framework", "Koa"), "react-scripts": ("framework", "Create React App"),
    "vite": ("framework", "Vite"),
    "flask": ("framework", "Flask"), "django": ("framework", "Django"),
    "fastapi": ("framework", "FastAPI"), "functions-framework": ("framework", "Google Functions Framework"),
    "azure-functions": ("framework", "Azure Functions (Python)"), "@azure/functions": ("framework", "Azure Functions (Node)"),
    "aws-lambda-powertools": ("framework", "AWS Lambda Powertools"), "mangum": ("framework", "Mangum (ASGI on Lambda)"),
    "spring-boot": ("framework", "Spring Boot"), "gin-gonic/gin": ("framework", "Gin"),
    "labstack/echo": ("framework", "Echo"), "gofiber/fiber": ("framework", "Fiber"),
    "rails": ("framework", "Rails"), "laravel/framework": ("framework", "Laravel"),
    "microsoft.aspnetcore": ("framework", "ASP.NET Core"),
    # databases
    "pg": ("database", "PostgreSQL"), "psycopg": ("database", "PostgreSQL"), "asyncpg": ("database", "PostgreSQL"),
    "postgresql": ("database", "PostgreSQL"), "lib/pq": ("database", "PostgreSQL"), "jackc/pgx": ("database", "PostgreSQL"),
    "mysql": ("database", "MySQL"), "pymysql": ("database", "MySQL"), "mongodb": ("database", "MongoDB"),
    "mongoose": ("database", "MongoDB"), "pymongo": ("database", "MongoDB"), "sqlalchemy": ("database", "SQL (SQLAlchemy)"),
    "prisma": ("database", "SQL (Prisma)"), "sequelize": ("database", "SQL (Sequelize)"), "typeorm": ("database", "SQL (TypeORM)"),
    "mssql": ("database", "SQL Server"), "pyodbc": ("database", "SQL Server/ODBC"), "@azure/cosmos": ("database", "Cosmos DB"),
    "azure-cosmos": ("database", "Cosmos DB"), "dynamodb": ("database", "DynamoDB"), "google-cloud-firestore": ("database", "Firestore"),
    "sqlite": ("database", "SQLite"),
    # cache
    "redis": ("cache", "Redis"), "ioredis": ("cache", "Redis"), "memcached": ("cache", "Memcached"),
    # queues / events
    "kafkajs": ("queue", "Kafka"), "kafka-python": ("queue", "Kafka"), "confluent-kafka": ("queue", "Kafka"),
    "amqplib": ("queue", "RabbitMQ"), "pika": ("queue", "RabbitMQ"), "celery": ("worker", "Celery"),
    "bull": ("worker", "Bull/BullMQ"), "bullmq": ("worker", "BullMQ"), "rq": ("worker", "RQ"),
    "@azure/service-bus": ("queue", "Azure Service Bus"), "azure-servicebus": ("queue", "Azure Service Bus"),
    "@azure/event-hubs": ("queue", "Azure Event Hubs"), "azure-eventhub": ("queue", "Azure Event Hubs"),
    "@aws-sdk/client-sqs": ("queue", "Amazon SQS"), "google-cloud-pubsub": ("queue", "Google Pub/Sub"),
    "@google-cloud/pubsub": ("queue", "Google Pub/Sub"),
    # scheduling
    "node-cron": ("scheduler", "node-cron"), "apscheduler": ("scheduler", "APScheduler"), "celery-beat": ("scheduler", "Celery beat"),
    # storage / external
    "@azure/storage-blob": ("storage", "Azure Blob Storage"), "azure-storage-blob": ("storage", "Azure Blob Storage"),
    "@aws-sdk/client-s3": ("storage", "Amazon S3"), "boto3": ("cloud_sdk", "AWS SDK (boto3)"),
    "google-cloud-storage": ("storage", "Google Cloud Storage"), "stripe": ("integration", "Stripe"),
    "twilio": ("integration", "Twilio"), "sendgrid": ("integration", "SendGrid"), "openai": ("integration", "OpenAI API"),
    # observability
    "applicationinsights": ("monitoring", "Application Insights"), "@opentelemetry": ("monitoring", "OpenTelemetry"),
    "opentelemetry": ("monitoring", "OpenTelemetry"), "prom-client": ("monitoring", "Prometheus client"),
    "prometheus": ("monitoring", "Prometheus client"), "winston": ("logging", "winston"), "pino": ("logging", "pino"),
    "structlog": ("logging", "structlog"), "sentry": ("monitoring", "Sentry"), "dd-trace": ("monitoring", "Datadog APM"),
    "ddtrace": ("monitoring", "Datadog APM"), "newrelic": ("monitoring", "New Relic"),
    # auth
    "passport": ("auth", "Passport"), "jsonwebtoken": ("auth", "JWT"), "pyjwt": ("auth", "JWT"),
    "@azure/msal-node": ("auth", "MSAL / Entra ID"), "msal": ("auth", "MSAL / Entra ID"),
    "next-auth": ("auth", "NextAuth"), "authlib": ("auth", "Authlib (OAuth)"), "django-allauth": ("auth", "django-allauth"),
    "spring-boot-starter-security": ("auth", "Spring Security"), "firebase-admin": ("auth", "Firebase Auth"),
}

CI_PATTERNS = [
    (r"^\.github/workflows/[^/]+\.ya?ml$", "GitHub Actions"),
    (r"(^|/)azure-pipelines[^/]*\.ya?ml$", "Azure Pipelines"),
    (r"^\.gitlab-ci\.yml$", "GitLab CI"),
    (r"(^|/)Jenkinsfile$", "Jenkins"),
    (r"^bitbucket-pipelines\.yml$", "Bitbucket Pipelines"),
    (r"^\.circleci/config\.yml$", "CircleCI"),
    (r"(^|/)cloudbuild\.ya?ml$", "Google Cloud Build"),
    (r"(^|/)buildspec\.ya?ml$", "AWS CodeBuild"),
]

PORT_RES = [
    re.compile(r"\.listen\(\s*(?:process\.env\.PORT\s*\|\|\s*)?(\d{2,5})"),
    re.compile(r"PORT\s*(?:\|\||\?\?|,|or)\s*['\"]?(\d{2,5})"),
    re.compile(r"port\s*=\s*(?:int\()?\s*(?:os\.environ\.get\([^)]*?,\s*)?['\"]?(\d{2,5})"),
    re.compile(r"^EXPOSE\s+(\d{2,5})", re.M),
    re.compile(r"server\.port\s*[=:]\s*(\d{2,5})"),
    re.compile(r"--port[= ](\d{2,5})"),
    re.compile(r"-b\s+0\.0\.0\.0:(\d{2,5})"),
    re.compile(r"ListenAndServe\(\s*\":(\d{2,5})\""),
    re.compile(r"\bport:\s*[^,}\n]*?\b(\d{4,5})\b"),
]
ENV_RES = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"process\.env\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"),
    re.compile(r"os\.environ(?:\.get)?\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"os\.environ\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"),
    re.compile(r"os\.getenv\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"os\.Getenv\(\s*\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"System\.getenv\(\s*\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"Environment\.GetEnvironmentVariable\(\s*\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"ENV\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"),
]
ENV_FILE_RE = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]+)\s*=", re.M)
SECRETISH = re.compile(r"(SECRET|PASSWORD|PASSWD|TOKEN|API_KEY|APIKEY|PRIVATE_KEY|CONN(ECTION)?_STR|ACCESS_KEY|CREDENTIAL)")
OS_DEP_RE = re.compile(r"\b(apt-get install|yum install|apk add|dnf install|choco install|msiexec|libreoffice|wkhtmltopdf|ffmpeg|imagemagick|tesseract|ghostscript|systemctl|cron(tab)?\b|/etc/init\.d|IIS|windows service|\.dll\b|COM\+|registry key)", re.I)
CRON_RE = re.compile(r"(node-cron|cron\.schedule|@app\.schedule|BlockingScheduler|BackgroundScheduler|schedule\.every|@Scheduled|TimerTrigger|timer_trigger|crontab|CronJob|celery\.beat|beat_schedule)")
WORKER_RE = re.compile(r"(new Worker\(|\.process\(|@app\.task|@shared_task|consumer\.run|channel\.consume|subscribe\(|receiveMessage|ServiceBusReceiver|on_message|\.subscription\()")
SERVERLESS_FILE_HINTS = {
    "host.json": "Azure Functions host.json",
    "function_app.py": "Azure Functions (Python v2 model)",
    "serverless.yml": "Serverless Framework",
    "serverless.yaml": "Serverless Framework",
    "template.yaml": "AWS SAM / CloudFormation template (check content)",
    "samconfig.toml": "AWS SAM",
    "app.yaml": "Google App Engine app.yaml (check content)",
    "Procfile": "Procfile (Heroku-style process list)",
}


def rel(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


def read(path):
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_BYTES)
        return data.decode("utf-8", errors="replace")
    except OSError:
        return ""


def walk(root, max_files):
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            files.append(os.path.join(dirpath, name))
            if len(files) >= max_files:
                return files, True
    return files, False


class Facts:
    def __init__(self):
        self.items = {}

    def add(self, key, value, evidence):
        bucket = self.items.setdefault(key, {})
        entry = bucket.setdefault(value, set())
        entry.add(evidence)

    def out(self, key):
        return [{"value": v, "evidence": sorted(e)[:5]} for v, e in sorted(self.items.get(key, {}).items())]

    def values(self, key):
        return set(self.items.get(key, {}).keys())


def parse_package_json(text):
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def py_requirements(text):
    names = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        names.append(re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].lower())
    return names


def pyproject_deps(text):
    names = re.findall(r"^\s*['\"]([A-Za-z0-9_.\-]+)", text, re.M)
    names += re.findall(r"^([A-Za-z0-9_\-]+)\s*=\s*['\"{]", text, re.M)
    return [n.lower() for n in names]


def match_deps(dep_names, evidence, facts):
    for dep in dep_names:
        d = dep.lower()
        for key, (cat, label) in DEP_SIGNALS.items():
            if d == key or (len(key) > 3 and (d.startswith(key) or key in d and "/" in key)):
                facts.add(cat, label, evidence)


def analyze(root, max_files=20000):
    root = os.path.abspath(root)
    files, truncated = walk(root, max_files)
    relfiles = [rel(f, root) for f in files]
    facts = Facts()
    inferred = []
    services = []  # deployable units
    existing = {k: [] for k in ("dockerfile", "docker_compose", "dockerignore", "kubernetes", "helm",
                                 "terraform", "bicep", "arm", "cloudformation", "cdk", "pulumi",
                                 "serverless", "ci_cd", "kustomize")}
    commands = {"build": [], "run": [], "test": []}
    entrypoints = []

    for path, rp in zip(files, relfiles):
        name = os.path.basename(path)
        low = name.lower()
        ext = os.path.splitext(name)[1].lower()
        directory = os.path.dirname(rp) or "."

        # ---- existing deployment configuration ----
        if low == "dockerfile" or low.startswith("dockerfile.") or low.endswith(".dockerfile"):
            existing["dockerfile"].append(rp)
            text = read(path)
            for m in PORT_RES[3].finditer(text):
                facts.add("port", m.group(1), rp)
            for m in OS_DEP_RE.finditer(text):
                facts.add("os_dependency", m.group(0).lower(), rp)
        elif low in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml") or re.match(r"docker-compose\..+\.ya?ml", low):
            existing["docker_compose"].append(rp)
        elif low == ".dockerignore":
            existing["dockerignore"].append(rp)
        elif low == "chart.yaml":
            existing["helm"].append(directory)
        elif low == "kustomization.yaml":
            existing["kustomize"].append(rp)
        elif ext == ".tf":
            existing["terraform"].append(rp)
        elif ext == ".bicep":
            existing["bicep"].append(rp)
        elif low == "cdk.json":
            existing["cdk"].append(rp)
        elif low == "pulumi.yaml":
            existing["pulumi"].append(rp)
        for pat, platform in CI_PATTERNS:
            if re.search(pat, rp):
                existing["ci_cd"].append({"platform": platform, "file": rp})
        if low in SERVERLESS_FILE_HINTS and directory.count("/") < 3:
            text = read(path)
            hint = SERVERLESS_FILE_HINTS[low]
            if low == "template.yaml" and "AWS::Serverless" not in text and "AWSTemplateFormatVersion" not in text:
                hint = None
            if low == "template.yaml" and "AWSTemplateFormatVersion" in text and "AWS::Serverless" not in text:
                existing["cloudformation"].append(rp)
                hint = None
            if low == "app.yaml" and "runtime:" not in text:
                hint = None
            if hint:
                existing["serverless"].append({"kind": hint, "file": rp})
        if ext in (".yaml", ".yml", ".json") and not rp.startswith(".github/"):
            text = read(path) if ext != ".json" or os.path.getsize(path) < MAX_BYTES else ""
            if ext in (".yaml", ".yml") and re.search(r"^apiVersion:\s*\S+", text, re.M) and re.search(r"^kind:\s*(Deployment|Service|Ingress|StatefulSet|DaemonSet|CronJob|Job|ConfigMap|HorizontalPodAutoscaler|Namespace)\b", text, re.M):
                if "/templates/" not in "/" + rp:
                    existing["kubernetes"].append(rp)
            if ("AWSTemplateFormatVersion" in text or "AWS::" in text and "Resources" in text) and rp not in existing["cloudformation"] and "AWS::Serverless" not in text:
                existing["cloudformation"].append(rp)
            if ext == ".json" and "deploymentTemplate.json#" in text:
                existing["arm"].append(rp)

        # ---- language manifests ----
        if low == "package.json":
            pkg = parse_package_json(read(path))
            if pkg is not None:
                deps = list((pkg.get("dependencies") or {}).keys()) + list((pkg.get("devDependencies") or {}).keys())
                ts = "typescript" in deps or any(f.endswith("tsconfig.json") for f in relfiles)
                facts.add("language", "TypeScript" if ts else "JavaScript", rp)
                facts.add("runtime", "Node.js", rp)
                pm = "npm"
                if os.path.exists(os.path.join(os.path.dirname(path), "pnpm-lock.yaml")):
                    pm = "pnpm"
                elif os.path.exists(os.path.join(os.path.dirname(path), "yarn.lock")):
                    pm = "yarn"
                facts.add("package_manager", pm, rp)
                engines = (pkg.get("engines") or {}).get("node")
                if engines:
                    facts.add("runtime_version", "node " + str(engines), rp)
                match_deps(list((pkg.get("dependencies") or {}).keys()), rp, facts)
                scripts = pkg.get("scripts") or {}
                for k in ("build",):
                    if k in scripts:
                        commands["build"].append({"cmd": f"{pm} run {k}", "evidence": rp})
                if "start" in scripts:
                    commands["run"].append({"cmd": f"{pm} start  ({scripts['start']})", "evidence": rp})
                if "test" in scripts and "no test specified" not in scripts["test"]:
                    commands["test"].append({"cmd": f"{pm} test", "evidence": rp})
                if pkg.get("main"):
                    entrypoints.append({"value": pkg["main"], "evidence": rp})
                services.append({"path": directory, "kind": "node", "manifest": rp, "name": pkg.get("name") or os.path.basename(os.path.dirname(path))})
        elif low in ("requirements.txt", "pyproject.toml", "pipfile", "setup.py", "setup.cfg"):
            text = read(path)
            facts.add("language", "Python", rp)
            facts.add("runtime", "Python", rp)
            pm = {"pyproject.toml": "pip/poetry/uv (pyproject)", "pipfile": "pipenv"}.get(low, "pip")
            if low == "pyproject.toml" and "[tool.poetry" in text:
                pm = "poetry"
            facts.add("package_manager", pm, rp)
            deps = py_requirements(text) if low == "requirements.txt" else pyproject_deps(text)
            match_deps(deps, rp, facts)
            if (any(d.lower().split("[")[0] in ("pytest", "pytest-asyncio") for d in deps) or "[tool.pytest" in text) \
                    and not any(c["cmd"] == "pytest" for c in commands["test"]):
                commands["test"].append({"cmd": "pytest", "evidence": rp})
            m = re.search(r"requires-python\s*=\s*['\"]([^'\"]+)", text)
            if m:
                facts.add("runtime_version", "python " + m.group(1), rp)
            if low in ("requirements.txt", "pyproject.toml") and not any(s["path"] == directory for s in services):
                services.append({"path": directory, "kind": "python", "manifest": rp, "name": os.path.basename(os.path.dirname(path)) or "app"})
        elif low == "go.mod":
            text = read(path)
            facts.add("language", "Go", rp)
            facts.add("package_manager", "go modules", rp)
            m = re.search(r"^go\s+(\S+)", text, re.M)
            if m:
                facts.add("runtime_version", "go " + m.group(1), rp)
            match_deps(re.findall(r"^\s*([\w./\-]+)\s+v", text, re.M), rp, facts)
            commands["build"].append({"cmd": "go build ./...", "evidence": rp})
            commands["test"].append({"cmd": "go test ./...", "evidence": rp})
            services.append({"path": directory, "kind": "go", "manifest": rp, "name": os.path.basename(os.path.dirname(path)) or "app"})
        elif low in ("pom.xml", "build.gradle", "build.gradle.kts"):
            text = read(path)
            facts.add("language", "Java/Kotlin (JVM)", rp)
            facts.add("package_manager", "maven" if low == "pom.xml" else "gradle", rp)
            match_deps(re.findall(r"<artifactId>([^<]+)</artifactId>", text) + re.findall(r"['\"]([\w.\-]+:[\w.\-]+)", text), rp, facts)
            commands["build"].append({"cmd": "mvn -B package" if low == "pom.xml" else "./gradlew build", "evidence": rp})
            commands["test"].append({"cmd": "mvn -B test" if low == "pom.xml" else "./gradlew test", "evidence": rp})
            services.append({"path": directory, "kind": "jvm", "manifest": rp, "name": os.path.basename(os.path.dirname(path)) or "app"})
        elif ext == ".csproj":
            text = read(path)
            facts.add("language", "C# (.NET)", rp)
            facts.add("package_manager", "dotnet/nuget", rp)
            m = re.search(r"<TargetFramework>([^<]+)<", text)
            if m:
                facts.add("runtime_version", m.group(1), rp)
            match_deps([x.lower() for x in re.findall(r'PackageReference Include="([^"]+)"', text)], rp, facts)
            if "Microsoft.NET.Sdk.Web" in text:
                facts.add("framework", "ASP.NET Core", rp)
            if "Microsoft.NET.Sdk.Functions" in text or "Microsoft.Azure.Functions.Worker" in text:
                facts.add("framework", "Azure Functions (.NET)", rp)
            commands["build"].append({"cmd": "dotnet build", "evidence": rp})
            services.append({"path": directory, "kind": "dotnet", "manifest": rp, "name": name[:-7]})
        elif low == "gemfile":
            facts.add("language", "Ruby", rp)
            facts.add("package_manager", "bundler", rp)
            match_deps(re.findall(r"^\s*gem\s+['\"]([^'\"]+)", read(path), re.M), rp, facts)
            services.append({"path": directory, "kind": "ruby", "manifest": rp, "name": os.path.basename(os.path.dirname(path)) or "app"})
        elif low == "composer.json":
            facts.add("language", "PHP", rp)
            facts.add("package_manager", "composer", rp)
            pkg = parse_package_json(read(path)) or {}
            match_deps(list((pkg.get("require") or {}).keys()), rp, facts)
        elif low in (".env.example", ".env.sample", ".env.template", "env.example", ".env"):
            for var in ENV_FILE_RE.findall(read(path)):
                facts.add("env_var", var, rp)
            if low == ".env":
                facts.add("risk", ".env file committed (may contain secrets; contents not read into the report)", rp)
        elif low in ("readme.md", "readme", "readme.rst", "makefile", "justfile"):
            for m in DOC_CMD_RE.finditer(read(path)):
                cmd = m.group(0).strip().rstrip("`").strip()
                kind = "test" if re.match(r"(pytest|python -m pytest|npm test|go test|mvn .*test|dotnet test)", cmd) else "run"
                entry = {"cmd": cmd, "evidence": rp}
                if cmd.startswith("celery") and " worker" in cmd:
                    entry["process"] = "worker"
                if not any(c["cmd"] == cmd for c in commands[kind]):
                    commands[kind].append(entry)
                pm_ = re.search(r"(?:--port[ =]|-p |-b \S*:|--bind \S*:)(\d{2,5})", cmd)
                if pm_ and kind == "run":
                    facts.add("port", pm_.group(1), rp)
        elif low == "procfile":
            for line in read(path).splitlines():
                if ":" in line:
                    proc, cmd = line.split(":", 1)
                    commands["run"].append({"cmd": cmd.strip(), "evidence": rp, "process": proc.strip()})
                    if proc.strip() in ("worker", "clock", "scheduler"):
                        facts.add("worker" if proc.strip() == "worker" else "scheduler", f"Procfile {proc.strip()} process", rp)

        # ---- source scanning ----
        if ext in (".js", ".mjs", ".cjs", ".ts", ".py", ".go", ".java", ".kt", ".cs", ".rb", ".php") and "/test" not in "/" + rp.lower():
            text = read(path)
            for r_ in PORT_RES[:3] + PORT_RES[4:]:
                for m in r_.finditer(text):
                    facts.add("port", m.group(1), rp)
            for r_ in ENV_RES:
                for var in r_.findall(text):
                    facts.add("env_var", var, rp)
            if CRON_RE.search(text):
                facts.add("scheduler", CRON_RE.search(text).group(0), rp)
            if WORKER_RE.search(text) and (facts.values("queue") or facts.values("worker")):
                facts.add("worker", "consumer/worker code (" + WORKER_RE.search(text).group(0) + ")", rp)
            if re.search(r"(def\s+(lambda_)?handler\s*\(\s*event\s*,\s*context|exports\.handler\s*=|export\s+(const|async function)\s+handler)", text):
                facts.add("serverless_handler", "AWS Lambda-style handler(event, context)", rp)
            if re.search(r"@functions_framework\.(http|cloud_event)|functions\.cloud_event|functions\.http\(", text):
                facts.add("serverless_handler", "Google Functions Framework handler", rp)
            if re.search(r"func\.FunctionApp\(|\[Function\(", text) or ("azure.functions" in text and re.search(r"app\.(route|timer_trigger|queue_trigger|blob_trigger|event_grid_trigger|service_bus_queue_trigger)\(", text)):
                facts.add("serverless_handler", "Azure Functions trigger", rp)
            if re.search(r"(app\.listen\(|uvicorn\.run|app\.run\(|http\.ListenAndServe|SpringApplication\.run|WebApplication\.CreateBuilder|gunicorn)", text):
                facts.add("http_server", "HTTP server start", rp)
                if os.path.basename(rp) in ("server.js", "index.js", "app.js", "main.py", "app.py", "main.go", "server.ts", "index.ts", "main.ts", "Program.cs", "wsgi.py", "asgi.py", "manage.py"):
                    entrypoints.append({"value": rp, "evidence": rp})
            if OS_DEP_RE.search(text) and ext in (".py", ".js", ".ts", ".rb", ".php", ".cs", ".java"):
                hit = OS_DEP_RE.search(text).group(0)
                if hit.lower() in ("libreoffice", "wkhtmltopdf", "ffmpeg", "imagemagick", "tesseract", "ghostscript", "iis", "windows service", "com+", "registry key"):
                    facts.add("os_dependency", hit, rp)
            if re.search(r"(subprocess|child_process|exec\(|Process\.Start)", text) and re.search(r"(libreoffice|soffice|wkhtmltopdf|ffmpeg|convert |tesseract|gs )", text):
                facts.add("os_dependency", "shells out to a system binary", rp)
        elif ext == ".sh" or low in ("install.sh", "setup.sh", "bootstrap.sh"):
            text = read(path)
            for m in OS_DEP_RE.finditer(text):
                facts.add("os_dependency", m.group(0).lower(), rp)

    for var, label in ENV_MONITORING.items():
        if var in facts.values("env_var"):
            for ev in facts.items["env_var"][var]:
                facts.add("monitoring", label + " (configured by env var " + var + ")", ev)

    # ---- derived classification (inferred, with reasons) ----
    secret_vars = sorted(v for v in facts.values("env_var") if SECRETISH.search(v))
    n_services = len({s["path"] for s in services})
    compose_services = 0
    for f in existing["docker_compose"]:
        text = read(os.path.join(root, f))
        m = re.search(r"^services:\s*\n((?:[ \t]+.*\n?)*)", text, re.M)
        if m:
            compose_services = max(compose_services, len(re.findall(r"^[ \t]{2}[A-Za-z0-9_.\-]+:\s*$", m.group(1), re.M)))

    def infer(trait, reason):
        inferred.append({"trait": trait, "reason": reason})

    traits = set()
    if n_services >= 2:
        traits.add("microservices")
        infer("microservices", f"{n_services} separately built units: " + ", ".join(sorted({s['path'] for s in services})))
    elif n_services == 1:
        traits.add("monolith")
        infer("monolith", "one buildable unit found")
    if compose_services >= 3 and "microservices" not in traits:
        infer("multi-container", f"docker compose defines {compose_services} services")
    if facts.values("serverless_handler") or existing["serverless"]:
        traits.add("serverless")
        infer("serverless", "function handlers or serverless manifests present")
    if facts.values("queue") or any("trigger" in v.lower() for v in facts.values("serverless_handler")) or "Google Functions Framework handler" in facts.values("serverless_handler"):
        traits.add("event-driven")
        infer("event-driven", "message queue clients or event triggers present")
    if facts.values("http_server") or facts.values("framework") & {"Express", "Fastify", "NestJS", "Flask", "Django", "FastAPI", "Spring Boot", "Gin", "Echo", "Fiber", "Rails", "Laravel", "ASP.NET Core", "Koa"}:
        traits.add("api")
        infer("api/web", "HTTP framework or server start found")
    if facts.values("framework") & {"Next.js", "Create React App", "Vite"}:
        traits.add("web-frontend")
        infer("web-frontend", "frontend framework found")
    if facts.values("worker"):
        traits.add("background-processing")
        infer("background-processing", "worker/consumer code or worker process found")
    if facts.values("scheduler"):
        traits.add("scheduled-jobs")
        infer("scheduled-jobs", "scheduler library or cron usage found")
    if facts.values("os_dependency"):
        traits.add("os-level-dependencies")
        infer("os-level-dependencies", "system packages or binaries needed: " + ", ".join(sorted(facts.values("os_dependency"))))
    if not services and not facts.values("language"):
        infer("unknown", "no language manifest found; ask the user")

    gaps = []
    if not facts.values("port") and "api" in traits:
        gaps.append("HTTP port not found in code; ask or default to the platform's PORT variable")
    if not commands["test"]:
        gaps.append("no test command found")
    if not facts.values("language"):
        gaps.append("language/runtime not detected")
    if not existing["dockerfile"]:
        gaps.append("no Dockerfile (only needed if the chosen service runs containers)")

    report = {
        "schema": "codebase-analysis/v1",
        "root": root,
        "files_scanned": len(files),
        "truncated": truncated,
        "detected": {
            "language": facts.out("language"),
            "runtime": facts.out("runtime"),
            "runtime_version": facts.out("runtime_version"),
            "framework": facts.out("framework"),
            "package_manager": facts.out("package_manager"),
            "entrypoints": entrypoints[:10],
            "commands": commands,
            "ports": facts.out("port"),
            "env_vars": facts.out("env_var"),
            "secret_like_env_vars": secret_vars,
            "databases": facts.out("database"),
            "caches": facts.out("cache"),
            "queues": facts.out("queue"),
            "workers": facts.out("worker"),
            "scheduled_jobs": facts.out("scheduler"),
            "storage": facts.out("storage"),
            "integrations": facts.out("integration") + facts.out("cloud_sdk"),
            "monitoring": facts.out("monitoring") + facts.out("logging"),
            "auth": facts.out("auth"),
            "serverless_handlers": facts.out("serverless_handler"),
            "os_dependencies": facts.out("os_dependency"),
            "risks": facts.out("risk"),
        },
        "services": services,
        "existing_deployment_config": existing,
        "inferred": inferred,
        "traits": sorted(traits),
        "gaps": gaps,
        "note": "detected = read from files (see evidence); inferred = reasoning, confirm with the user",
    }
    return report


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    max_files = 20000
    if "--max-files" in argv:
        max_files = int(argv[argv.index("--max-files") + 1])
    root = argv[1]
    if not os.path.isdir(root):
        print(json.dumps({"error": f"not a directory: {root}"}))
        return 2
    print(json.dumps(analyze(root, max_files), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
