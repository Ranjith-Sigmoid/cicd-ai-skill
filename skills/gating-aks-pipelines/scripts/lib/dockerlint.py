#!/usr/bin/env python3
"""Static checks for Dockerfiles (syntax + security). Exit 1 on any ERROR."""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, SECRET_NAME_RE, looks_like_placeholder, rel, walk_files  # noqa: E402

INSTRUCTIONS = {"FROM", "RUN", "CMD", "LABEL", "MAINTAINER", "EXPOSE", "ENV", "ADD", "COPY",
                "ENTRYPOINT", "VOLUME", "USER", "WORKDIR", "ARG", "ONBUILD", "STOPSIGNAL",
                "HEALTHCHECK", "SHELL"}
BUILD_TOOL_RE = re.compile(r"\b(npm (run )?build|yarn build|pnpm build|mvn|gradle|go build|"
                           r"dotnet (publish|build)|cargo build|gcc|make\b)")
SECRET_FILE_RE = re.compile(r"(^|\s|/)(\.env|id_rsa|id_ed25519|.*\.pem|.*\.pfx|.*\.key|"
                            r"credentials(\.json)?|\.npmrc|\.pypirc)(\s|$)")


def parse(text):
    """Return list of (lineno, INSTRUCTION, args). Handles continuations and comments."""
    out, buf, start = [], "", None
    escape = "\\"
    for i, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"^#\s*escape\s*=\s*(\S)", raw)
        if m and not out and not buf:
            escape = m.group(1)
            continue
        line = raw.rstrip()
        if not buf and (not line.strip() or line.lstrip().startswith("#")):
            continue
        if buf and line.lstrip().startswith("#"):
            continue
        if start is None:
            start = i
        if line.endswith(escape):
            buf += line[:-1] + " "
            continue
        buf += line
        parts = buf.strip().split(None, 1)
        out.append((start, parts[0], parts[1] if len(parts) > 1 else ""))
        buf, start = "", None
    if buf:
        parts = buf.strip().split(None, 1)
        out.append((start, parts[0], parts[1] if len(parts) > 1 else ""))
    return out


def env_pairs(args):
    args = args.strip()
    if "=" not in args.split(None, 1)[0]:  # legacy "ENV KEY value"
        p = args.split(None, 1)
        return [(p[0], p[1] if len(p) > 1 else "")]
    return re.findall(r"([A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|\S*)", args)


def lint(path, report):
    loc = rel(path)
    text = open(path, encoding="utf-8", errors="ignore").read()
    instrs = parse(text)
    if not instrs:
        report.add("ERROR", "DF001", loc, "empty Dockerfile")
        return
    first = next((x for x in instrs if x[1].upper() != "ARG"), None)
    if not first or first[1].upper() != "FROM":
        report.add("ERROR", "DF001", "%s:%d" % (loc, first[0] if first else 1),
                   "first instruction must be FROM (ARG allowed before it)")
    stages = []
    for ln, ins, args in instrs:
        up = ins.upper()
        where = "%s:%d" % (loc, ln)
        if up not in INSTRUCTIONS:
            report.add("ERROR", "DF002", where, "unknown instruction '%s'" % ins)
            continue
        if up in ("FROM", "COPY", "ADD", "RUN", "WORKDIR", "USER", "EXPOSE") and not args.strip():
            report.add("ERROR", "DF002", where, "%s requires arguments" % up)
            continue
        if up == "FROM":
            toks = [t for t in args.split() if not t.startswith("--")]
            image = toks[0] if toks else ""
            alias = toks[2] if len(toks) >= 3 and toks[1].lower() == "as" else None
            stage_refs = {s["alias"] for s in stages if s["alias"]}
            stages.append({"image": image, "alias": alias, "user": None, "line": ln, "build": False,
                           "copies_all": False})
            if image in stage_refs or image == "scratch" or "$" in image:
                continue
            name = image.split("@")[0]
            tag = name.rsplit(":", 1)[1] if ":" in name.split("/")[-1] else None
            if "@sha256:" in image:
                pass
            elif tag is None:
                report.add("WARN", "DF003", where, "base image '%s' has no tag; pin a version (or digest)" % image)
            elif tag == "latest":
                report.add("WARN", "DF003", where, "base image '%s' uses :latest; pin a version (or digest)" % image)
            else:
                report.add("INFO", "DF003", where, "consider pinning '%s' by digest for reproducibility" % image)
            continue
        if not stages:
            continue
        st = stages[-1]
        if up == "USER":
            st["user"] = args.strip().split(":")[0]
        elif up in ("ENV", "ARG"):
            for k, v in env_pairs(args) if up == "ENV" else [tuple((args.strip().split("=", 1) + [""])[:2])]:
                v = v.strip("\"'")
                if SECRET_NAME_RE.search(k) and v and not looks_like_placeholder(v):
                    report.add("ERROR", "DF005", where,
                               "hardcoded secret in %s %s; inject at runtime (Key Vault / K8s secret)" % (up, k))
        elif up == "ADD":
            if re.search(r"https?://", args):
                report.add("WARN", "DF006", where, "ADD with URL; download in RUN with checksum verification")
            elif not re.search(r"\.(tar|tgz|tar\.gz|tar\.xz|tar\.bz2)\b", args):
                report.add("WARN", "DF006", where, "use COPY instead of ADD for local files")
        elif up == "COPY":
            srcs = [t for t in args.split() if not t.startswith("--")][:-1]
            if "." in srcs or "./" in srcs:
                st["copies_all"] = True
            if SECRET_FILE_RE.search(" " + " ".join(srcs) + " "):
                report.add("ERROR", "DF014", where, "copies a credential/secret file into the image")
        elif up == "RUN":
            if re.search(r"(curl|wget)[^|;&]*\|\s*(ba|z)?sh", args):
                report.add("ERROR", "DF010", where, "pipes a remote script into a shell")
            if re.search(r"\bsudo\b", args):
                report.add("WARN", "DF012", where, "avoid sudo in containers")
            if "apt-get install" in args:
                if "--no-install-recommends" not in args:
                    report.add("WARN", "DF009", where, "apt-get install without --no-install-recommends")
                if "rm -rf /var/lib/apt/lists" not in args:
                    report.add("WARN", "DF009", where, "apt lists not cleaned in the same layer")
            if re.search(r"\bnpm (install|i)\b(?!.*(-g|--global)\b)", args):
                report.add("WARN", "DF015", where, "use 'npm ci' with a lockfile for reproducible installs")
            if BUILD_TOOL_RE.search(args):
                st["build"] = True
            for k, v in re.findall(r"\b([A-Z_]*(?:PASSWORD|TOKEN|SECRET|API_KEY)[A-Z_]*)=(\S+)", args):
                if not looks_like_placeholder(v):
                    report.add("ERROR", "DF005", where, "hardcoded secret %s in RUN" % k)

    if not stages:
        return
    final = stages[-1]
    if final["image"] != "scratch" and "distroless" not in final["image"]:
        if final["user"] is None:
            report.add("ERROR", "DF004", "%s:%d" % (loc, final["line"]),
                       "final stage has no USER; run as a non-root user")
        elif final["user"] in ("root", "0"):
            report.add("ERROR", "DF004", "%s:%d" % (loc, final["line"]), "final stage runs as root")
    elif "distroless" in final["image"] and final["user"] is None and ":nonroot" not in final["image"]:
        report.add("WARN", "DF004", "%s:%d" % (loc, final["line"]), "use a :nonroot distroless tag or set USER")
    if len(stages) == 1 and final["build"]:
        report.add("WARN", "DF008", loc, "build tools run in the runtime image; use a multi-stage build")
    ctx = os.path.dirname(os.path.abspath(path))
    ignore = os.path.join(ctx, ".dockerignore")
    if any(s["copies_all"] for s in stages):
        if not os.path.exists(ignore):
            report.add("WARN", "DF007", loc, "COPY . without a .dockerignore in the build context")
        else:
            ig = open(ignore).read()
            for must in (".git", ".env"):
                if must not in ig:
                    report.add("WARN", "DF007", rel(ignore), ".dockerignore does not exclude %s" % must)
    if not any(i[1].upper() == "HEALTHCHECK" for i in instrs):
        report.add("INFO", "DF011", loc, "no HEALTHCHECK (fine for AKS: Kubernetes probes are used instead)")
    last_cmd = [i for i in instrs if i[1].upper() in ("CMD", "ENTRYPOINT")]
    if not last_cmd:
        report.add("INFO", "DF013", loc, "no CMD/ENTRYPOINT; the base image's default is inherited (confirm it is intended)")
    elif not last_cmd[-1][2].strip().startswith("["):
        report.add("INFO", "DF013", "%s:%d" % (loc, last_cmd[-1][0]),
                   "shell-form %s; exec form handles SIGTERM correctly" % last_cmd[-1][1].upper())


def is_dockerfile(p):
    b = os.path.basename(p)
    return b == "Dockerfile" or b.startswith("Dockerfile.") or b.endswith(".Dockerfile")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+", help="Dockerfiles or directories to search")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = Report("dockerlint")
    files = [f for p in args.paths for f in walk_files(p, is_dockerfile)]
    missing = [p for p in args.paths if not os.path.exists(p)]
    for p in missing:
        report.add("ERROR", "DF000", p, "path does not exist")
    if not files and not missing:
        report.add("ERROR", "DF000", " ".join(args.paths), "no Dockerfile found")
    for f in files:
        lint(f, report)
    return report.emit(args.json)


if __name__ == "__main__":
    sys.exit(main())
