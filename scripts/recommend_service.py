#!/usr/bin/env python3
"""Deployment service recommender (deterministic first pass).

Scores every service of the chosen cloud in knowledge/services.json against
the codebase analysis and the user's requirements, and prints a recommended,
alternative and advanced option with the reasons behind each score. The
advisor skill explains the result to the user; this script never decides
alone and never defaults to Kubernetes.

Usage:
  recommend_service.py --cloud azure [--analysis analysis.json] [--requirements req.json]
  recommend_service.py --requirements req.json            (cloud read from the file)

requirements.json keys (all optional except cloud):
  cloud                       azure | aws | gcp
  preferred_service           a service id from the catalog (user's own pick)
  existing_platform           a service id already in use (e.g. azure-aks)
  kubernetes_required         true/false
  team_kubernetes_experience  none | some | strong
  traffic                     low | moderate | high | spiky
  scale_to_zero               true/false
  availability                standard | high
  portability                 low | medium | high
  cost_sensitivity            low | medium | high
  complex_service_communication  true/false (service mesh, many sync calls)
  os_level_control            true/false
  long_running_requests       true/false (single requests or jobs > 15 min)
  containerize                yes | no | either
  traits                      extra traits to add, e.g. ["event-driven"]
Stdlib only.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "..", "knowledge", "services.json")

LANG_TO_RUNTIME = {
    "JavaScript": "node", "TypeScript": "node", "Python": "python", "Go": "go",
    "Java/Kotlin (JVM)": "jvm", "C# (.NET)": "dotnet", "Ruby": "ruby", "PHP": "php",
}
HTTP_FRAMEWORKS = {"Express", "Fastify", "NestJS", "Koa", "Flask", "Django", "FastAPI", "Spring Boot",
                   "Gin", "Echo", "Fiber", "Rails", "Laravel", "ASP.NET Core", "Next.js"}
OS_SERVICE_SIGNALS = ("systemctl", "systemd", "/etc/init.d", "iis", "windows service", "registry key", "com+", ".dll", "msiexec", "choco")


def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def facts_from_analysis(analysis):
    det = (analysis or {}).get("detected", {})
    vals = lambda k: [x["value"] for x in det.get(k, [])]
    langs = vals("language")
    runtimes = sorted({LANG_TO_RUNTIME[l] for l in langs if l in LANG_TO_RUNTIME})
    os_deps = [v.lower() for v in vals("os_dependencies")]
    existing = (analysis or {}).get("existing_deployment_config", {})
    return {
        "traits": set((analysis or {}).get("traits", [])),
        "runtimes": runtimes,
        "frameworks": set(vals("framework")),
        "serverless_handlers": vals("serverless_handlers"),
        "os_deps": os_deps,
        "needs_os_services": any(s in d for d in os_deps for s in OS_SERVICE_SIGNALS),
        "has_dockerfile": bool(existing.get("dockerfile")),
        "has_k8s": bool(existing.get("kubernetes") or existing.get("helm")),
        "n_services": len({s.get("path") for s in (analysis or {}).get("services", [])}),
    }


def score_service(svc, f, req):
    t = f["traits"]
    reasons = []

    def add(delta, why):
        reasons.append({"delta": delta, "why": why})

    kind = svc["kind"]
    fit = [x for x in svc.get("fits", []) if x in t]
    if fit:
        add(min(len(fit), 3), "fits detected traits: " + ", ".join(fit))
    add(-0.5 * (svc["ops_complexity"] - 1), f"operational complexity {svc['ops_complexity']}/5")

    micro = "microservices" in t
    mono = "monolith" in t
    web = bool({"api", "web-frontend"} & t)
    handlers = bool(f["serverless_handlers"])
    http_server = bool(f["frameworks"] & HTTP_FRAMEWORKS) or "api" in t
    traffic = req.get("traffic", "moderate")
    team = req.get("team_kubernetes_experience", "some")
    containerize = req.get("containerize", "either")
    s2z = bool(req.get("scale_to_zero"))
    k8s_req = bool(req.get("kubernetes_required")) or f["has_k8s"]
    complex_comm = bool(req.get("complex_service_communication"))
    long_running = bool(req.get("long_running_requests"))
    os_ctrl = bool(req.get("os_level_control"))
    os_deps = "os-level-dependencies" in t

    if kind == "kubernetes":
        if req.get("kubernetes_required"):
            add(6, "Kubernetes explicitly required")
        elif f["has_k8s"]:
            add(4, "repo already has Kubernetes manifests or Helm charts")
        if micro and complex_comm:
            add(2, "many services with complex service-to-service communication")
        if micro and f["n_services"] >= 5:
            add(1, f"{f['n_services']} services benefit from one shared platform")
        if team == "none":
            add(-2, "team has no Kubernetes experience")
        elif team == "strong":
            add(1.5, "team has strong Kubernetes experience")
        if mono and not k8s_req and traffic in ("low", "moderate"):
            add(-2, "a single service at low/moderate traffic does not need a cluster")
        if req.get("portability") == "high":
            add(1, "portability is a priority; Kubernetes manifests move between clouds")
        if req.get("cost_sensitivity") == "high":
            add(-1, "cluster has a fixed baseline cost")
        if s2z and svc["id"] != "gcp-gke":
            add(-1, "clusters do not scale to zero")
    elif kind in ("serverless-containers", "container-orchestrator"):
        if containerize == "no":
            add(-4, "user does not want containers")
        if f["has_dockerfile"]:
            add(1, "repo already has a Dockerfile")
        if s2z and kind == "serverless-containers":
            add(1, "scales to zero")
        if f["needs_os_services"]:
            add(-2, "app needs OS services (systemd, Windows services) that containers do not run")
        elif os_deps:
            add(0, "OS packages can be installed in the image")
        if "background-processing" in t:
            add(1.5, "API and worker run as separate apps from one image, each scaled on its own")
        if kind == "container-orchestrator" and micro:
            add(1, "service discovery and per-service scaling without Kubernetes")
        if kind == "container-orchestrator" and micro and complex_comm and not req.get("kubernetes_required"):
            add(1, "Service Connect covers service-to-service calls without a mesh")
        if svc["id"] == "aws-app-runner" and ({"background-processing", "scheduled-jobs"} & t or micro):
            add(-3, "App Runner runs HTTP services only")
        if svc["id"] == "aws-app-runner":
            add(-0.5, "fewer controls; confirm current availability")
        if long_running and kind == "serverless-containers":
            add(-1, "request timeouts apply; use jobs for long work")
        if handlers and not http_server and kind == "serverless-containers":
            add(1, "event handlers can run as a containerised function")
    elif kind == "paas":
        runtimes = svc.get("runtimes", [])
        if f["runtimes"] and not set(f["runtimes"]) & set(runtimes):
            add(-4, "runtime " + "/".join(f["runtimes"]) + " not supported natively")
        if (mono or not micro) and web and (not f["runtimes"] or set(f["runtimes"]) & set(runtimes)):
            add(2, "single web/API app on a supported runtime: deploy code directly")
        if micro:
            add(-3, "many separately deployed services fit poorly on one PaaS plan")
        if f["needs_os_services"]:
            add(-4, "app needs OS services (systemd, Windows services) that PaaS does not run")
        elif os_deps:
            add(-2, "system packages need a custom container on PaaS")
        if "background-processing" in t:
            add(-1.5, "a separate worker process does not fit App Service/App Engine well (WebJobs or a second app needed)")
        if containerize == "yes":
            add(0, "custom container supported")
        if svc["id"] == "gcp-app-engine":
            add(-1, "Google recommends Cloud Run for new services")
        if s2z and svc["id"] == "azure-app-service":
            add(-1, "App Service plans do not scale to zero")
    elif kind == "faas":
        if handlers:
            add(4, "code already uses function handlers")
        if "event-driven" in t and not http_server:
            add(2, "event-driven workload without a long-running server")
        if http_server and not handlers:
            add(-3, "HTTP server app would need rewriting to the function model")
        if long_running:
            add(-4, "long-running work exceeds function time limits")
        if os_deps:
            add(-3, "OS-level dependencies do not fit functions")
        if micro:
            add(-1, "several services become many functions to manage")
        if s2z:
            add(1, "scales to zero")
    elif kind == "vm":
        if f["needs_os_services"]:
            add(4, "app needs OS services (systemd, Windows services, registry)")
        elif os_deps:
            add(2, "app needs OS-level packages or binaries")
        if os_ctrl:
            add(3, "user needs OS-level control")
        if not os_deps and not os_ctrl:
            add(-2, "no OS-level need; VMs add patching and scaling work")
        if s2z:
            add(-1, "VMs do not scale to zero")

    if req.get("existing_platform") == svc["id"]:
        add(4, "team already runs this platform")
    if req.get("preferred_service") == svc["id"]:
        add(10, "user selected this service")

    score = round(sum(r["delta"] for r in reasons), 2)
    return score, reasons


def compatibility_warnings(svc, f, req):
    t = f["traits"]
    w = []
    http_server = bool(f["frameworks"] & HTTP_FRAMEWORKS) or "api" in t
    if svc["kind"] == "faas" and http_server and not f["serverless_handlers"]:
        w.append("The app is a long-running HTTP server; functions need handler code or an adapter.")
    if svc["kind"] == "faas" and req.get("long_running_requests"):
        w.append("Work longer than the platform time limit will fail.")
    if svc["id"] == "aws-app-runner" and ({"background-processing", "scheduled-jobs"} & t):
        w.append("App Runner cannot run background workers or scheduled jobs.")
    if svc["kind"] == "paas" and "microservices" in t:
        w.append("Several services would each need their own app and plan.")
    if svc["kind"] == "kubernetes" and req.get("team_kubernetes_experience") == "none":
        w.append("The team has no Kubernetes experience; plan for training or a managed alternative.")
    if svc["kind"] in ("serverless-containers", "container-orchestrator") and f["needs_os_services"]:
        w.append("OS services such as systemd do not run inside containers.")
    if svc["kind"] == "paas" and f["runtimes"] and not set(f["runtimes"]) & set(svc.get("runtimes", [])):
        w.append("Runtime not supported natively; a custom container would be required.")
    return w


def artifacts_for(svc, f, req):
    arts = list(svc["artifacts"])
    if svc["container"] == "optional" and "dockerfile" not in arts and req.get("containerize") == "yes":
        arts.insert(1, "dockerfile")
    if "dockerfile" in arts and f["has_dockerfile"]:
        arts[arts.index("dockerfile")] = "dockerfile (review and update the existing one)"
    if svc["kind"] != "kubernetes":
        arts = [a for a in arts if a not in ("kubernetes-manifests", "helm-chart")]
    return arts


ENUMS = {
    "traffic": ("low", "moderate", "high", "spiky"),
    "team_kubernetes_experience": ("none", "some", "strong"),
    "availability": ("standard", "high"),
    "portability": ("low", "medium", "high"),
    "cost_sensitivity": ("low", "medium", "high"),
    "containerize": ("yes", "no", "either"),
}
SYNONYMS = {
    "traffic": {"medium": "moderate", "normal": "moderate", "bursty": "spiky", "very high": "high"},
    "team_kubernetes_experience": {"no": "none", "low": "some", "basic": "some", "medium": "some",
                                   "moderate": "some", "high": "strong", "expert": "strong"},
    "availability": {"normal": "standard", "ha": "high"},
    "portability": {"moderate": "medium"},
    "cost_sensitivity": {"moderate": "medium"},
    "containerize": {True: "yes", False: "no", "true": "yes", "false": "no", "any": "either"},
}


def normalize_requirements(req):
    """Map common synonyms to the values the scorer uses; reject anything else.

    Returns (normalized_req, notes). Raises SystemExit on unknown values so a
    typo can never silently change the recommendation.
    """
    req = dict(req)
    notes = []
    for key, allowed in ENUMS.items():
        if key not in req or req[key] is None:
            continue
        val = req[key]
        mapped = SYNONYMS.get(key, {}).get(val.lower() if isinstance(val, str) else val, val)
        if isinstance(mapped, str):
            mapped = mapped.lower()
        if mapped not in allowed:
            raise SystemExit(f"requirements.{key}: '{val}' is not one of {', '.join(allowed)}")
        if mapped != val:
            notes.append(f"{key}: '{val}' read as '{mapped}'")
        req[key] = mapped
    return req, notes


def recommend(cloud, analysis, req):
    req, notes = normalize_requirements(req)
    catalog = load_json(CATALOG)["services"]
    f = facts_from_analysis(analysis)
    f["traits"] |= set(req.get("traits", []))
    pool = [s for s in catalog if s["cloud"] == cloud]
    if not pool:
        raise SystemExit(f"no services for cloud '{cloud}' in catalog")
    scored = []
    for svc in pool:
        score, reasons = score_service(svc, f, req)
        scored.append({"id": svc["id"], "name": svc["name"], "kind": svc["kind"], "score": score,
                       "ops_complexity": svc["ops_complexity"], "reasons": reasons})
    scored.sort(key=lambda s: (-s["score"], s["ops_complexity"]))
    by_id = {s["id"]: s for s in pool}

    def detail(entry, role):
        svc = by_id[entry["id"]]
        return {
            "role": role, "id": svc["id"], "name": svc["name"], "kind": svc["kind"], "score": entry["score"],
            "why": [r["why"] for r in entry["reasons"] if r["delta"] > 0],
            "against": [r["why"] for r in entry["reasons"] if r["delta"] < 0],
            "strengths": svc["strengths"], "limits": svc["limits"],
            "ops_complexity": svc["ops_complexity"], "portability": svc["portability"],
            "compute_options": svc.get("compute_options", []),
            "cost_drivers": svc["cost_drivers"], "security": svc["security"], "lock_in": svc["lock_in"],
            "required_artifacts": artifacts_for(svc, f, req),
            "external_skills": svc.get("external_skills", []),
            "warnings": compatibility_warnings(svc, f, req),
        }

    top = scored[0]
    alt = scored[1] if len(scored) > 1 else None
    advanced = None
    k8s = [s for s in scored if s["kind"] == "kubernetes" and s["id"] not in (top["id"], alt and alt["id"])]
    if k8s and top["kind"] != "kubernetes" and (not alt or alt["kind"] != "kubernetes"):
        advanced = k8s[0]
    elif len(scored) > 2:
        advanced = scored[2]

    out = {
        "schema": "service-recommendation/v1",
        "cloud": cloud,
        "inputs": {"traits": sorted(f["traits"]), "runtimes": f["runtimes"], "requirements": req, "normalized": notes},
        "recommended": detail(top, "recommended"),
        "alternative": detail(alt, "alternative") if alt else None,
        "advanced": detail(advanced, "advanced") if advanced else None,
        "evaluated": [{"id": s["id"], "score": s["score"]} for s in scored],
        "note": "Deterministic first pass. Explain it to the user, ask about anything marked unknown, and let the user choose. No pricing figures are produced.",
    }
    pref = req.get("preferred_service")
    if pref and pref not in by_id:
        out["preferred_service_error"] = f"'{pref}' is not a {cloud} service in the catalog"
    elif pref:
        out["preferred_service_warnings"] = compatibility_warnings(by_id[pref], f, req)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cloud", choices=["azure", "aws", "gcp"])
    ap.add_argument("--analysis", help="JSON from analyze_codebase.py")
    ap.add_argument("--requirements", help="JSON requirements file")
    args = ap.parse_args(argv)
    req = load_json(args.requirements) if args.requirements else {}
    cloud = args.cloud or req.get("cloud")
    if not cloud:
        ap.error("cloud is required (--cloud or requirements.cloud); ask the user, do not assume")
    analysis = load_json(args.analysis) if args.analysis else None
    print(json.dumps(recommend(cloud, analysis, req), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
