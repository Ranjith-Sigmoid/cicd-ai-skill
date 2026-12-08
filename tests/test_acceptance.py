"""Acceptance tests for master-devops-agent (stdlib unittest; plain python3, PyYAML is bundled).

Run: bash tests/run_tests.sh
Each class maps to one acceptance scenario from the project spec.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures")
PY = sys.executable
sys.path.insert(0, os.path.join(ROOT, "scripts", "lib"))
import common  # noqa: E402,F401  (adds the bundled PyYAML to sys.path)
import yaml  # noqa: E402


def read(path):
    with open(path) as fh:
        return fh.read()


def load_json(path):
    return json.loads(read(path))


def load_yaml(path):
    return yaml.safe_load(read(path))


def dump_yaml(data, path):
    with open(path, "w") as fh:
        yaml.safe_dump(data, fh, sort_keys=False)


def run(script, *args, stdin=None):
    p = subprocess.run([PY, os.path.join(ROOT, script), *args], capture_output=True, text=True, input=stdin)
    return p.returncode, p.stdout, p.stderr


def jrun(script, *args):
    code, out, err = run(script, *args)
    try:
        return code, json.loads(out)
    except ValueError:
        raise AssertionError(f"{script} {args} did not print JSON (exit {code}): {out[:300]} {err[:300]}")


def analyze(fixture):
    return jrun("scripts/analyze_codebase.py", os.path.join(FIX, fixture))[1]


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mda-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_json(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as fh:
            json.dump(data, fh)
        return p

    def recommend(self, fixture, req):
        a = self.write_json("analysis.json", analyze(fixture))
        r = self.write_json("req.json", req)
        code, out = jrun("scripts/recommend_service.py", "--analysis", a, "--requirements", r)
        self.assertEqual(code, 0)
        pick = lambda k: (out.get(k) or {}).get("id")  # noqa: E731
        return out, pick("recommended"), pick("alternative"), pick("advanced")

    def plan(self, **changes):
        plan = load_yaml(os.path.join(ROOT, "templates", "deployment-plan.yaml"))
        for path, value in changes.items():
            node = plan
            keys = path.split("__")
            for k in keys[:-1]:
                node = node.setdefault(k, {})
            node[keys[-1]] = value
        p = os.path.join(self.tmp, "deployment-plan.yaml")
        dump_yaml(plan, p)
        return p


class S01_SimpleWebAppAzure(Tmp):
    def test_node_express_gets_paas_not_kubernetes(self):
        a = analyze("s1-node-express")
        self.assertIn("javascript", json.dumps(a["detected"]["language"]).lower())
        out, rec, alt, adv = self.recommend("s1-node-express", {"cloud": "azure"})
        self.assertEqual(rec, "azure-app-service")
        self.assertEqual(alt, "azure-container-apps")
        self.assertNotIn(rec, ("azure-aks",))
        arts = " ".join(map(str, out["recommended"]["required_artifacts"])).lower()
        self.assertNotIn("helm", arts)


class S02_Microservices(Tmp):
    def test_detects_services_and_dependencies(self):
        a = analyze("s2-microservices")
        self.assertGreaterEqual(len(a["services"]), 3)
        blob = json.dumps(a["detected"]).lower()
        for dep in ("kafka", "mongo"):
            self.assertIn(dep, blob)
        self.assertTrue(a["existing_deployment_config"]["docker_compose"])

    def test_kubernetes_only_when_required(self):
        _, rec, _, _ = self.recommend("s2-microservices", {"cloud": "aws"})
        self.assertEqual(rec, "aws-ecs")
        _, rec, alt, _ = self.recommend("s2-microservices", {"cloud": "aws", "kubernetes_required": True, "team_kubernetes_experience": "high"})
        self.assertEqual(rec, "aws-eks")
        self.assertEqual(alt, "aws-ecs")


class S03_EventDrivenGCP(Tmp):
    def test_serverless_first(self):
        _, rec, alt, adv = self.recommend("s3-python-events-gcp", {"cloud": "gcp"})
        self.assertIn(rec, ("gcp-cloud-functions", "gcp-cloud-run"))
        self.assertIn(alt, ("gcp-cloud-functions", "gcp-cloud-run"))
        self.assertEqual(adv, "gcp-gke")


class S04_DockerizedUserPreference(Tmp):
    def test_existing_dockerfile_and_user_choice_wins(self):
        a = analyze("s4-dockerized-app")
        self.assertTrue(a["existing_deployment_config"]["dockerfile"])
        _, rec, _, _ = self.recommend("s4-dockerized-app", {"cloud": "azure", "preferred_service": "azure-container-apps"})
        self.assertEqual(rec, "azure-container-apps")


class S05_LegacyVM(Tmp):
    def test_os_dependencies_push_to_vm_on_every_cloud(self):
        expected = {"azure": "azure-vm", "aws": "aws-ec2", "gcp": "gcp-compute-engine"}
        for cloud, svc in expected.items():
            with self.subTest(cloud=cloud):
                _, rec, _, _ = self.recommend("s5-legacy-vm", {"cloud": cloud})
                self.assertEqual(rec, svc)


class S06_SkillSelectionNonKubernetes(Tmp):
    def test_no_kubernetes_work_for_container_apps(self):
        code, out = jrun("scripts/plan_skills.py", self.plan())
        self.assertEqual(code, 0)
        areas = [w["area"] for w in out["work"]]
        self.assertNotIn("kubernetes", areas)
        self.assertIn("cicd", areas)
        self.assertFalse(any("helm" in s or "k8s" in s for s in out["consent_needed"]))
        self.assertTrue(all(w["internal_skill"].startswith("master-devops-agent:") for w in out["work"]))


class S07_SkillSelectionKubernetes(Tmp):
    def test_aks_plan_adds_kubernetes_and_helm(self):
        p = self.plan(deployment__service="azure-aks", deployment__kind="kubernetes",
                      kubernetes={"enabled": True, "user_requested": False},
                      helm={"enabled": True, "user_requested": False})
        code, out = jrun("scripts/plan_skills.py", p, "--installed", "azure")
        self.assertEqual(code, 0)
        k = [w for w in out["work"] if w["area"] == "kubernetes"]
        self.assertEqual(len(k), 1)
        self.assertIn("devops-skills:helm-generator", out["consent_needed"])
        devops = [e for w in out["work"] for e in w["external_skills"] if e["source"] == "devops-skills"]
        self.assertTrue(devops and all(e["installed"] is False for e in devops))

    def test_helm_on_paas_is_rejected_by_plan_validation(self):
        p = self.plan(helm={"enabled": True, "user_requested": False})
        code, out = jrun("scripts/validate_plan.py", p)
        self.assertEqual(code, 1)


class S07b_ConsentPerSkill(Tmp):
    def test_one_approval_does_not_imply_another(self):
        p = self.plan()
        self.assertEqual(run("scripts/consent.py", "skill", p, "devops-skills:github-actions-generator", "approved")[0], 0)
        self.assertEqual(run("scripts/consent.py", "check", p, "skill", "devops-skills:github-actions-generator")[0], 0)
        self.assertEqual(run("scripts/consent.py", "check", p, "skill", "devops-skills:github-actions-validator")[0], 1)
        self.assertEqual(run("scripts/consent.py", "skill", p, "devops-skills:dockerfile-generator", "declined")[0], 0)
        self.assertEqual(run("scripts/consent.py", "check", p, "skill", "devops-skills:dockerfile-generator")[0], 1)
        self.assertEqual(run("scripts/consent.py", "skill", p, "evil:skill", "approved")[0], 1)
        self.assertEqual(run("scripts/consent.py", "check", p, "perm", "C")[0], 1)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "consent-log.md")))
        self.assertEqual(jrun("scripts/validate_plan.py", p)[0], 0)


class S08_ValidationHonesty(Tmp):
    def test_good_artifacts_pass_and_missing_tools_are_blocked(self):
        rep = os.path.join(self.tmp, "r.json")
        code, _, _ = run("scripts/validate_artifacts.py", os.path.join(FIX, "artifacts-good"), "--json", rep)
        self.assertEqual(code, 0)
        r = load_json(rep)
        statuses = {x["status"] for x in r["results"]}
        self.assertNotIn("failed", statuses)
        self.assertTrue(statuses <= {"passed", "failed", "not_executed", "blocked"})
        # terraform validate needs network: must say not_executed, never passed
        tv = [x for x in r["results"] if "validate" in x["check"] and "terraform" in x["check"]]
        self.assertTrue(all(x["status"] == "not_executed" for x in tv))

    def test_bad_artifacts_fail(self):
        rep = os.path.join(self.tmp, "r.json")
        code, _, _ = run("scripts/validate_artifacts.py", os.path.join(FIX, "artifacts-bad"), "--json", rep)
        self.assertEqual(code, 1)
        failed = {x["check"].split(":")[0] for x in load_json(rep)["results"] if x["status"] == "failed"}
        self.assertGreaterEqual(len(failed), 3)

    def test_shipped_templates_validate(self):
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(repo, ".github", "workflows"))
        for f, dest in (("github-actions-container.yml", "build.yml"), ("github-actions-deploy-env.yml", "deploy-env.yml"),
                        ("github-actions-code-deploy.yml", "code.yml")):
            shutil.copy(os.path.join(ROOT, "skills", "cicd-specialist", "assets", f), os.path.join(repo, ".github", "workflows", dest))
        subprocess.run(["git", "init", "-q", repo])
        shutil.copy(os.path.join(ROOT, "skills", "cicd-specialist", "assets", "azure-pipelines-container.yml"), os.path.join(repo, "azure-pipelines.yml"))
        os.makedirs(os.path.join(repo, "k8s"))
        md = read(os.path.join(ROOT, "skills", "kubernetes-helm-specialist", "references", "baseline.md"))
        with open(os.path.join(repo, "k8s", "app.yaml"), "w") as fh:
            fh.write(md.split("```yaml")[1].split("```")[0])
        rep = os.path.join(self.tmp, "r.json")
        code, out, err = run("scripts/validate_artifacts.py", repo, "--json", rep)
        r = load_json(rep)
        self.assertEqual(code, 0, [x for x in r["results"] if x["status"] == "failed"])


class S09_Troubleshooting(Tmp):
    def guard(self, tool, ti):
        code, out, _ = run("hooks/guard.py", stdin=json.dumps({"tool_name": tool, "tool_input": ti}))
        self.assertEqual(code, 0)
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "allow"

    def test_opensre_bypass_denied_readonly_allowed(self):
        self.assertEqual(self.guard("Bash", {"command": "opensre --json ask --dangerously-bypass-approvals x"}), "deny")
        self.assertEqual(self.guard("Bash", {"command": "opensre ask --allowed-tool kubectl_delete x"}), "deny")
        self.assertEqual(self.guard("Bash", {"command": "OPENSRE_NO_TELEMETRY=1 opensre --json ask --ephemeral 'why'"}), "allow")
        self.assertEqual(self.guard("Bash", {"command": "kubectl logs -n app pod/x --previous"}), "allow")
        self.assertEqual(self.guard("Bash", {"command": "kubectl rollout restart deploy/x"}), "ask")

    def test_collectors_are_read_only(self):
        d = os.path.join(ROOT, "skills", "troubleshooting-specialist", "scripts")
        for f in os.listdir(d):
            src = read(os.path.join(d, f))
            self.assertEqual(subprocess.run(["bash", "-n", os.path.join(d, f)]).returncode, 0)
            for verb in ("apply", "delete", "rollout restart", "scale", "rerun", "patch", "exec "):
                self.assertNotIn(f" {verb}", src.replace("# ", "#"), f"{f} contains '{verb}'")


class S10_ClientIsolation(Tmp):
    def test_profiles_load_and_unknown_fails(self):
        for c in ("_default", "example-client-a", "example-client-b"):
            with self.subTest(client=c):
                self.assertEqual(jrun("scripts/load_client.py", c)[0], 0)
        self.assertEqual(jrun("scripts/load_client.py", "no-such-client")[0], 1)

    def test_plan_cannot_borrow_other_clients_rules(self):
        p = self.plan(client_id="example-client-b")  # client B is AWS-only; plan is Azure
        code, out = jrun("scripts/validate_plan.py", p)
        self.assertEqual(code, 1)
        self.assertTrue(any("does not allow cloud" in e for e in out["errors"]))

    def test_secret_in_client_profile_is_rejected(self):
        d = os.path.join(self.tmp, "clients")
        shutil.copytree(os.path.join(ROOT, "clients", "example-client-a"), os.path.join(d, "example-client-a"))
        with open(os.path.join(d, "example-client-a", "security-policies.md"), "a") as fh:
            fh.write("\npassword: Sup3rS3cretValue!2024\n")
        env = dict(os.environ, DEVOPS_CLIENTS_DIR=d)
        p = subprocess.run([PY, os.path.join(ROOT, "scripts", "load_client.py"), "example-client-a"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 1, p.stdout)


class S11_ExistingInfrastructure(Tmp):
    def test_existing_files_detected_and_problems_flagged(self):
        a = analyze("s11-existing-infra")
        self.assertEqual(a["existing_deployment_config"]["dockerfile"], ["Dockerfile"])
        self.assertEqual(a["existing_deployment_config"]["terraform"], ["infra/main.tf"])
        rep = os.path.join(self.tmp, "r.json")
        code, _, _ = run("scripts/validate_artifacts.py", os.path.join(FIX, "s11-existing-infra"), "--json", rep)
        self.assertEqual(code, 1)
        failed = [x for x in load_json(rep)["results"] if x["status"] == "failed"]
        self.assertTrue(any("docker" in x["check"] for x in failed))


class S12_ProductionAuthorization(Tmp):
    def report(self, fixture):
        rep = os.path.join(self.tmp, fixture + "-report.json")
        run("scripts/validate_artifacts.py", os.path.join(FIX, fixture), "--json", rep)
        return rep

    def test_authorization_chain(self):
        p = self.plan()
        c = lambda *a: run("scripts/consent.py", *a)[0]  # noqa: E731
        self.assertEqual(c("authorize", p, "prod", "--scope", "terraform apply", "--by", "tester"), 1)  # no E/F
        c("grant", p, "D", "--scope", ".devops and infra/")
        c("grant", p, "E", "--scope", "read subscription")
        c("grant", p, "F", "--scope", "dev only")
        self.assertEqual(c("authorize", p, "prod", "--scope", "terraform apply", "--by", "tester"), 1)  # no validation
        self.assertEqual(run("scripts/record_validation.py", p, self.report("artifacts-bad"))[0], 0)
        self.assertEqual(c("authorize", p, "dev", "--scope", "x", "--by", "tester"), 1)  # failing validation
        self.assertEqual(run("scripts/record_validation.py", p, self.report("artifacts-good"))[0], 0)
        self.assertEqual(c("authorize", p, "staging", "--scope", "x", "--by", "tester"), 1)  # not planned
        self.assertEqual(c("authorize", p, "dev", "--scope", "terraform apply -var-file=dev.tfvars", "--by", "tester"), 0)
        self.assertEqual(c("check", p, "deploy", "dev"), 0)
        self.assertEqual(c("check", p, "deploy", "prod"), 1)  # dev authorization never covers prod
        code, out = jrun("scripts/validate_plan.py", p)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["warnings"], [])
        c("revoke", p, "F")
        self.assertEqual(c("check", p, "deploy", "dev"), 1)

    def test_guard_asks_for_apply_and_denies_auto_approve(self):
        g = S09_Troubleshooting.guard
        self.assertEqual(g(self, "Bash", {"command": "terraform apply tfplan"}), "ask")
        self.assertEqual(g(self, "Bash", {"command": "terraform apply -auto-approve"}), "deny")
        self.assertEqual(g(self, "Bash", {"command": "terraform plan -out tfplan"}), "allow")
        self.assertEqual(g(self, "Skill", {"skill": "azure:azure-deploy"}), "ask")
        self.assertEqual(g(self, "Skill", {"skill": "master-devops-agent:docker-specialist"}), "allow")


class S13_ApiWithWorker(Tmp):
    def test_commands_port_and_monitoring_detected(self):
        a = analyze("s13-fastapi-worker")
        d = a["detected"]
        self.assertEqual([c["cmd"] for c in d["commands"]["test"]], ["pytest"])
        self.assertTrue(any(c.get("process") == "worker" for c in d["commands"]["run"]))
        self.assertIn("8000", [p["value"] for p in d["ports"]])
        self.assertTrue(any("Application Insights" in m["value"] for m in d["monitoring"]))

    def test_worker_tips_azure_to_container_apps(self):
        _, rec, alt, adv = self.recommend("s13-fastapi-worker", {"cloud": "azure", "traffic": "medium",
                                                                 "team_kubernetes_experience": "low", "containerize": True})
        self.assertEqual((rec, alt, adv), ("azure-container-apps", "azure-app-service", "azure-aks"))

    def test_unknown_requirement_value_is_rejected(self):
        r = self.write_json("req.json", {"cloud": "azure", "traffic": "huge"})
        code, out, err = run("scripts/recommend_service.py", "--requirements", r)
        self.assertNotEqual(code, 0)
        self.assertIn("traffic", out + err)


class SecretScan(unittest.TestCase):
    def test_placeholders_and_variable_refs_are_not_secrets(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts", "lib"))
        import common
        cases = {
            "DATABASE_URL=postgresql://user:password@localhost:5432/orders": 0,
            "administrator_password = var.pg_password": 0,
            "redis://:${REDIS_PASSWORD}@host": 0,
            "postgresql://admin:S3cr3tPw9@db.internal/x": 1,
            "Password=Hunter2Hunter;Server=x": 1,
            "password: Sup3rS3cretValue2024": 1,
            "AKIAABCDEFGHIJKLMNOP": 1,
            'API_TOKEN = "sk_live_abcdefghijklmnop1234"': 1,
            '"client_secret": "abcdefghijklmnopqr"': 1,
            'DB_PASSWORD = os.environ["X"]': 0,
            'token_url = "https://login.example.com"': 0,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(min(len(common.find_secrets(text)), 1), expected)


WF_TAGGED = """name: ci
on: {push: {branches: [main]}}
permissions: {contents: read}
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pytest
  deploy:
    needs: test
    runs-on: ubuntu-latest
    environment: prod
    steps:
      - run: echo deploying
"""
WF_REUSABLE = """name: deploy-env
on:
  workflow_call:
    inputs:
      environment: {type: string, required: true}
permissions: {contents: read}
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: ${{ inputs.environment }}
    steps:
      - run: echo deploying
"""
WF_CALLER_NO_TEST_DEP = """name: ci
on: {push: {branches: [main]}}
permissions: {contents: read}
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: pytest
  deploy-prod:
    uses: ./.github/workflows/deploy-env.yml
    with: {environment: prod}
"""


class ReviewFixes(Tmp):
    """Fixes for the issues found in the end-to-end review."""

    def repo_with(self, files, client=None):
        repo = os.path.join(self.tmp, "repo")
        for rel_path, text in files.items():
            p = os.path.join(repo, rel_path)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as fh:
                fh.write(text)
        subprocess.run(["git", "init", "-q", repo])
        if client:
            os.makedirs(os.path.join(repo, ".devops"), exist_ok=True)
            shutil.copy(self.plan(client_id=client), os.path.join(repo, ".devops", "deployment-plan.yaml"))
        return repo

    def gate(self, repo, *extra):
        rep = os.path.join(self.tmp, "gate.json")
        code, _, _ = run("scripts/validate_artifacts.py", repo, "--json", rep, *extra)
        rows = [x for x in load_json(rep)["results"] if x["check"] == "pipeline gate rules (built-in)"]
        return code, rows, load_json(rep)

    def test_sha_pinning_enforced_only_when_client_requires_it(self):
        repo = self.repo_with({".github/workflows/ci.yml": WF_TAGGED}, client="example-client-a")
        _, rows, _ = self.gate(repo)
        self.assertEqual(rows[0]["status"], "failed")
        self.assertIn("commit SHA", rows[0]["detail"])
        repo2 = os.path.join(self.tmp, "repo2")
        shutil.copytree(repo, repo2)
        os.remove(os.path.join(repo2, ".devops", "deployment-plan.yaml"))
        _, rows, _ = self.gate(repo2)
        self.assertEqual(rows[0]["status"], "passed")

    def test_reusable_deploy_workflow_is_gated_by_its_caller(self):
        repo = self.repo_with({".github/workflows/deploy-env.yml": WF_REUSABLE,
                               ".github/workflows/ci.yml": WF_CALLER_NO_TEST_DEP})
        _, rows, _ = self.gate(repo)
        by = {r["target"]: r for r in rows}
        self.assertEqual(by[".github/workflows/deploy-env.yml"]["status"], "passed")
        self.assertEqual(by[".github/workflows/ci.yml"]["status"], "failed")

    def test_only_scopes_every_check_including_secrets(self):
        repo = self.repo_with({"infra/main.tf": 'terraform {\n  required_providers {}\n}\n',
                               "app/settings.py": 'API_TOKEN = "sk_live_abcdefghijklmnop1234"\n'})
        _, _, full = self.gate(repo)
        _, _, scoped = self.gate(repo, "--only", "infra")
        sec = lambda r: next(x for x in r["results"] if x["check"].startswith("secret"))  # noqa: E731
        self.assertEqual(sec(full)["status"], "failed")
        self.assertEqual(sec(scoped)["status"], "passed")
        self.assertEqual(scoped["scope"], ["infra"])

    def test_open_cidr_is_classified(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("va", os.path.join(ROOT, "scripts", "validate_artifacts.py"))
        va = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(va)
        route = 'resource "azurerm_route" "r" {\n  address_prefix = "0.0.0.0/0"\n  next_hop_type = "VirtualAppliance"\n}'
        nsg = 'resource "azurerm_network_security_rule" "r" {\n  direction = "Inbound"\n  source_address_prefix = "0.0.0.0/0"\n}'
        self.assertEqual(va.open_cidr_kinds(route), [va.OUTBOUND])
        self.assertEqual(va.open_cidr_kinds(nsg), [va.INBOUND])

    def test_plan_checks_secret_names_name_lengths_and_registry(self):
        p = self.plan(client_id="example-client-a", cloud__region="westeurope",
                      application__name="orders", infrastructure__iac="terraform",
                      security__secret_names=["DATABASE_URL", "BAD NAME"],
                      deployment__environments=[{"name": "dev", "production": False, "approval_required": False},
                                                {"name": "staging", "production": False, "approval_required": True},
                                                {"name": "prod", "production": True, "approval_required": True}],
                      containerization__registry={"type": "acr", "name": "acrcla"})
        code, out = jrun("scripts/validate_plan.py", p)
        self.assertTrue(any("BAD NAME" in e for e in out["errors"]))
        self.assertEqual(out["derived"]["secret_store_names"], {"DATABASE_URL": "DATABASE-URL"})
        self.assertTrue(any("one registry per environment" in w for w in out["warnings"]))
        self.assertFalse(any("kv name" in e for e in out["errors"]))  # env_codes keep staging short
        long = self.plan(client_id="example-client-a", cloud__region="westeurope", application__name="ordersplatform",
                         deployment__environments=[{"name": "staging", "production": False, "approval_required": True}])
        code, out = jrun("scripts/validate_plan.py", long)
        self.assertTrue(any(e.startswith("kv name") for e in out["errors"]), out["errors"])

    def test_client_files_cannot_reference_another_client(self):
        d = os.path.join(self.tmp, "clients")
        shutil.copytree(os.path.join(ROOT, "clients", "example-client-a"), os.path.join(d, "acme"))
        cfg = os.path.join(d, "acme", "client-config.yaml")
        text = read(cfg).replace("client_id: example-client-a", "client_id: acme") \
            .replace("display_name: Example Client A (Azure, private networking)", "display_name: Acme") \
            .replace("aliases: [Client A]", "aliases: []")
        with open(cfg, "w") as fh:
            fh.write(text)
        env = dict(os.environ, DEVOPS_CLIENTS_DIR=d)
        p = subprocess.run([PY, os.path.join(ROOT, "scripts", "load_client.py"), "acme"], capture_output=True, text=True, env=env)
        out = json.loads(p.stdout)
        self.assertEqual(p.returncode, 1)
        self.assertTrue(any("Client A" in e for e in out["errors"]))

    def test_record_validation_merges_area_reports(self):
        a = self.write_json("a.json", {"results": [{"check": "tflint", "target": "infra", "status": "blocked"}]})
        b = self.write_json("b.json", {"results": [{"check": "tflint", "target": "infra", "status": "passed"},
                                                   {"check": "actionlint", "target": ".github/workflows/ci.yml", "status": "passed"}]})
        p = self.plan()
        code, out = jrun("scripts/record_validation.py", p, a, b)
        self.assertEqual(code, 0)
        self.assertEqual(out["counts"], {"passed": 2})
        self.assertEqual(len(load_yaml(p)["validation"]["results"]), 2)


class EvalFixes(unittest.TestCase):
    """Regressions found by the isolated `claude plugin eval` runs."""

    def test_tflint_environment_errors_are_blocked(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import validate_artifacts as va
        self.assertEqual(va.tflint_status(0, "")[0], "passed")
        self.assertEqual(va.tflint_status(2, "2 issue(s) found")[0], "failed")
        self.assertEqual(va.tflint_status(1, "Failed to load the root module; Unclosed configuration block")[0], "failed")
        self.assertEqual(va.tflint_status(1, 'Failed to initialize plugins; Plugin "azurerm" not found. Did you run "tflint --init"?')[0], "blocked")
        self.assertEqual(va.tflint_status(1, "Failed to start plugin terraform: plugin exited before we could connect")[0], "blocked")
        self.assertEqual(va.tflint_status(124, "timed out")[0], "blocked")


class Docs(unittest.TestCase):
    def test_registry_doc_matches_json(self):
        reg = load_json(os.path.join(ROOT, "knowledge", "external-skills.json"))
        doc = read(os.path.join(ROOT, "docs", "external-skill-registry.md"))
        for sid in reg["skills"]:
            self.assertIn(f"`{sid}`", doc)
        for src in reg["sources"].values():
            self.assertIn(src["commit"][:12], doc)

    def test_catalog_skill_refs_are_registered(self):
        reg = load_json(os.path.join(ROOT, "knowledge", "external-skills.json"))["skills"]
        cat = load_json(os.path.join(ROOT, "knowledge", "services.json"))
        services = cat["services"] if isinstance(cat, dict) and "services" in cat else cat
        items = services.values() if isinstance(services, dict) else services
        for svc in items:
            for sid in svc.get("external_skills", []):
                self.assertIn(sid, reg, f"{sid} referenced by catalog but not registered")


if __name__ == "__main__":
    unittest.main(verbosity=2)
