#!/usr/bin/env python3
"""PreToolUse consent guard for master-devops-agent.

Turns three kinds of tool call into an explicit user prompt ("ask"), so no
approval can be implied by an earlier one:
  F  provision / deploy / destructive cloud or cluster commands
  C  installing third-party code or tools
  B  invoking a skill from another plugin (external skill)
  E  MCP tools that can change cloud state
and denies OpenSRE flags that bypass its own approvals.

A regex guard is a guardrail, not a security boundary. Stdlib only.
"""
import json
import re
import sys

OWN_PLUGIN = "master-devops-agent"

F_PATTERNS = [
    r"\bterraform\s+(apply|destroy|import|state\s+(rm|mv|push)|taint|force-unlock)\b",
    r"\btofu\s+(apply|destroy)\b",
    r"\bterragrunt\s+(run\s+--all\s+)?(apply|destroy)\b",
    r"\bkubectl\s+(apply|create|delete|patch|replace|edit|scale|drain|cordon|uncordon|taint|label|annotate|set|rollout\s+(restart|undo|pause|resume)|exec|cp)\b",
    r"\bhelm\s+(install|upgrade|uninstall|delete|rollback)\b",
    r"\baz\s+deployment\s+(group|sub|mg|tenant)\s+create\b",
    r"\baz\s+[\w-]+(\s+[\w-]+)*\s+(create|delete|update|set|start|stop|restart|scale|swap|deploy|up|purge)\b",
    r"\bazd\s+(up|provision|deploy|down)\b",
    r"\bfunc\s+azure\s+functionapp\s+publish\b",
    r"\baws\s+cloudformation\s+(deploy|create-stack|update-stack|delete-stack|execute-change-set)\b",
    r"\baws\s+[\w-]+\s+(create|delete|update|put|run|terminate|start|stop|reboot|modify|register|deregister|attach|detach)-[\w-]+",
    r"\b(cdk|sam|serverless|sls)\s+(deploy|destroy|remove)\b",
    r"\bcopilot\s+(deploy|svc\s+deploy|app\s+delete)\b",
    r"\bgcloud\s+.*\b(deploy|create|delete|update|resize|set-iam-policy|add-iam-policy-binding|remove-iam-policy-binding)\b",
    r"\bpulumi\s+(up|destroy|refresh)\b",
    r"\bdocker\s+(push|image\s+push)\b",
    r"\bansible-playbook\b(?!.*--check)",
]
C_PATTERNS = [
    r"\bpip3?\s+install\b", r"\buv\s+(tool\s+install|pip\s+install|add)\b", r"\bpipx\s+install\b",
    r"\bnpm\s+(i|install|add)\s+(-g|--global)\b", r"\bnpx\s+skills\s+add\b", r"\bnpx\s+-y\b",
    r"\bbrew\s+install\b", r"\bapt(-get)?\s+install\b", r"\bgo\s+install\b",
    r"curl\b[^|]*\|\s*(ba|z)?sh\b", r"wget\b[^|]*\|\s*(ba|z)?sh\b", r"bash\s+<\(\s*curl",
    r"\baz\s+(extension\s+add|bicep\s+install)\b", r"\bgh\s+extension\s+install\b",
    r"\bclaude\s+plugin\s+(install|marketplace\s+add)\b", r"\bgit\s+clone\b",
]
DENY_PATTERNS = [
    (r"\bopensre\b.*--dangerously-bypass-approvals", "OpenSRE approval bypass is never allowed by master-devops-agent"),
    (r"\bopensre\b.*--allowed-tool", "OpenSRE runs read-only here; remediation goes through a separate approved step"),
    (r"\bterraform\s+apply\b.*-auto-approve", "terraform apply -auto-approve skips the plan review; run apply interactively after approval"),
]
MCP_MUTATING = re.compile(r"(deploy|run_script|create|delete|update|apply|provision|publish|restart|scale)", re.I)


def ask(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                             "permissionDecisionReason": reason}}))
    return 0


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    return 0


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    tool = data.get("tool_name", "")
    ti = data.get("tool_input") or {}
    if tool == "Bash":
        cmd = ti.get("command", "")
        for pat, why in DENY_PATTERNS:
            if re.search(pat, cmd, re.S):
                return deny(why)
        for pat in F_PATTERNS:
            if re.search(pat, cmd, re.S):
                return ask("master-devops-agent permission F: this command provisions, deploys, changes or deletes "
                           "infrastructure. Approve only if you authorised this exact command for this environment.")
        for pat in C_PATTERNS:
            if re.search(pat, cmd, re.S):
                return ask("master-devops-agent permission C: this installs or downloads third-party code. "
                           "Approve only if you agreed to this exact install.")
        return 0
    if tool == "Skill":
        name = str(ti.get("skill") or ti.get("name") or "")
        if ":" in name and not name.startswith(OWN_PLUGIN + ":"):
            return ask(f"master-devops-agent permission B: '{name}' is an external skill. Each external skill "
                       "needs its own approval; approve only if you agreed to it in the execution plan.")
        return 0
    if tool.startswith("mcp__") and MCP_MUTATING.search(tool.split("__")[-1]):
        return ask(f"master-devops-agent permission E/F: MCP tool '{tool}' can change cloud state. "
                   "Approve only for the exact operation you authorised.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
