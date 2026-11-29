#!/usr/bin/env python3
"""Schema-lite and security checks for Kubernetes manifests.

Reads files, directories or '-' (stdin, e.g. `helm template ... | k8slint.py -`).
Use kubeconform as well when installed for full OpenAPI schema validation.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, SECRET_NAME_RE, load_yaml_module, looks_like_placeholder, rel, walk_files  # noqa: E402

yaml = load_yaml_module()

API_VERSIONS = {
    "Deployment": {"apps/v1"}, "StatefulSet": {"apps/v1"}, "DaemonSet": {"apps/v1"},
    "ReplicaSet": {"apps/v1"}, "Service": {"v1"}, "ConfigMap": {"v1"}, "Secret": {"v1"},
    "ServiceAccount": {"v1"}, "Namespace": {"v1"}, "Pod": {"v1"},
    "PersistentVolumeClaim": {"v1"}, "ResourceQuota": {"v1"}, "LimitRange": {"v1"},
    "Ingress": {"networking.k8s.io/v1"}, "NetworkPolicy": {"networking.k8s.io/v1"},
    "HorizontalPodAutoscaler": {"autoscaling/v2"}, "PodDisruptionBudget": {"policy/v1"},
    "Job": {"batch/v1"}, "CronJob": {"batch/v1"},
    "Role": {"rbac.authorization.k8s.io/v1"}, "RoleBinding": {"rbac.authorization.k8s.io/v1"},
    "ClusterRole": {"rbac.authorization.k8s.io/v1"},
    "ClusterRoleBinding": {"rbac.authorization.k8s.io/v1"},
    "SecretProviderClass": {"secrets-store.csi.x-k8s.io/v1"},
}
WORKLOADS = {"Deployment", "StatefulSet", "DaemonSet", "ReplicaSet", "Job", "CronJob", "Pod"}
LONG_RUNNING = {"Deployment", "StatefulSet", "DaemonSet"}
CLUSTER_PROVISIONING_KINDS = {"ManagedCluster", "ManagedClustersAgentPool", "KubernetesCluster",
                              "AKSCluster", "ResourceGroup"}
NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$")


def pod_spec(doc):
    kind = doc.get("kind")
    spec = doc.get("spec") or {}
    if kind == "Pod":
        return spec
    if kind == "CronJob":
        return (((spec.get("jobTemplate") or {}).get("spec") or {}).get("template") or {}).get("spec") or {}
    return (spec.get("template") or {}).get("spec") or {}


def check_container(c, psc, loc, kind, report):
    name = c.get("name", "?")
    where = "%s[%s]" % (loc, name)
    image = str(c.get("image", ""))
    if not image:
        report.add("ERROR", "K8S010", where, "container has no image")
    else:
        last = image.split("/")[-1]
        if "@sha256:" not in image and (":" not in last or last.endswith(":latest")):
            report.add("ERROR", "K8S010", where, "image '%s' is untagged or :latest; use an immutable tag" % image)
    res = c.get("resources") or {}
    req, lim = res.get("requests") or {}, res.get("limits") or {}
    if not req.get("cpu") or not req.get("memory"):
        report.add("ERROR", "K8S011", where, "missing resources.requests cpu/memory")
    if not lim.get("memory"):
        report.add("WARN", "K8S011", where, "missing resources.limits.memory")
    if kind in LONG_RUNNING:
        for probe in ("readinessProbe", "livenessProbe"):
            if not c.get(probe):
                report.add("WARN", "K8S012", where, "missing %s" % probe)
    sc = c.get("securityContext") or {}
    if sc.get("privileged"):
        report.add("ERROR", "K8S013", where, "privileged container")
    if sc.get("allowPrivilegeEscalation", None) is not False:
        report.add("WARN", "K8S013", where, "set securityContext.allowPrivilegeEscalation: false")
    non_root = sc.get("runAsNonRoot", psc.get("runAsNonRoot"))
    uid = sc.get("runAsUser", psc.get("runAsUser"))
    if uid == 0:
        report.add("ERROR", "K8S013", where, "runAsUser: 0 (root)")
    elif non_root is not True:
        report.add("WARN", "K8S013", where, "set runAsNonRoot: true")
    caps = ((sc.get("capabilities") or {}).get("add")) or []
    if any(x in ("SYS_ADMIN", "NET_ADMIN", "ALL") for x in caps):
        report.add("ERROR", "K8S013", where, "adds dangerous capabilities %s" % caps)
    for e in c.get("env") or []:
        if "value" in e and SECRET_NAME_RE.search(str(e.get("name", ""))) and \
                not looks_like_placeholder(e.get("value")):
            report.add("ERROR", "K8S016", where, "env %s holds a literal secret; use secretKeyRef/Key Vault"
                       % e.get("name"))


def lint_doc(doc, loc, report, allow_cluster_scoped):
    if not isinstance(doc, dict):
        report.add("ERROR", "K8S001", loc, "document is not a mapping")
        return
    kind, api = doc.get("kind"), doc.get("apiVersion")
    meta = doc.get("metadata") or {}
    name = meta.get("name")
    if not kind or not api or not name:
        report.add("ERROR", "K8S001", loc, "missing apiVersion/kind/metadata.name")
        return
    loc = "%s %s/%s" % (loc, kind, name)
    if kind in CLUSTER_PROVISIONING_KINDS or "containerservice" in str(api).lower():
        report.add("ERROR", "K8S017", loc, "provisions cluster/Azure infrastructure; out of scope "
                   "(the skill targets an existing AKS cluster only)")
        return
    if kind in API_VERSIONS and api not in API_VERSIONS[kind]:
        report.add("ERROR", "K8S002", loc, "apiVersion %s is invalid/removed for %s (expected %s)"
                   % (api, kind, "/".join(sorted(API_VERSIONS[kind]))))
    if not NAME_RE.match(str(name)):
        report.add("ERROR", "K8S001", loc, "metadata.name is not a valid DNS-1123 name")
    if kind == "Secret" and (doc.get("data") or doc.get("stringData")):
        report.add("ERROR", "K8S015", loc, "Secret with inline data; source it from Key Vault (CSI driver) "
                   "or create it out-of-band")
    if kind in ("Namespace", "ClusterRole", "ClusterRoleBinding") and not allow_cluster_scoped:
        report.add("WARN", "K8S019", loc, "cluster-scoped resource; needs explicit approval to apply")
    if kind == "Service" and (doc.get("spec") or {}).get("type") == "LoadBalancer":
        anns = meta.get("annotations") or {}
        if anns.get("service.beta.kubernetes.io/azure-load-balancer-internal") != "true":
            report.add("WARN", "K8S018", loc, "public LoadBalancer Service; prefer Ingress or an internal LB")
    if kind in WORKLOADS:
        ps = pod_spec(doc)
        if not ps.get("containers"):
            report.add("ERROR", "K8S001", loc, "pod template has no containers")
            return
        for flag in ("hostNetwork", "hostPID", "hostIPC"):
            if ps.get(flag):
                report.add("ERROR", "K8S014", loc, "%s: true" % flag)
        for v in ps.get("volumes") or []:
            if "hostPath" in v:
                report.add("ERROR", "K8S014", loc, "hostPath volume '%s'" % v.get("name"))
        psc = ps.get("securityContext") or {}
        for c in (ps.get("initContainers") or []) + ps["containers"]:
            check_container(c, psc, loc, kind, report)


def load_docs(path, text, report):
    try:
        return [d for d in yaml.safe_load_all(text) if d is not None]
    except yaml.YAMLError as exc:
        report.add("ERROR", "K8S000", path, "YAML parse error: %s" % str(exc).splitlines()[0])
        return []


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-cluster-scoped", action="store_true")
    args = ap.parse_args()
    report = Report("k8slint")
    total = 0
    for p in args.paths:
        if p == "-":
            sources = [("stdin", sys.stdin.read())]
        elif not os.path.exists(p):
            report.add("ERROR", "K8S000", p, "path does not exist")
            continue
        else:
            sources = [(rel(f), open(f, encoding="utf-8").read())
                       for f in walk_files(p, lambda x: x.endswith((".yaml", ".yml")))
                       if os.path.basename(f) not in ("Chart.yaml", "kustomization.yaml")
                       and "/templates/" not in f and not os.path.basename(f).startswith("values")]
        for name, text in sources:
            for i, doc in enumerate(load_docs(name, text, report)):
                total += 1
                lint_doc(doc, "%s#%d" % (name, i), report, args.allow_cluster_scoped)
    if total == 0 and not report.failed:
        report.add("ERROR", "K8S000", " ".join(args.paths), "no Kubernetes documents found")
    return report.emit(args.json)


if __name__ == "__main__":
    sys.exit(main())
