# Question catalogue

Every user decision in the skill is asked with the **AskUserQuestion** tool, using the
question for that step below.

- 2 to 4 clickable options per question. Put the recommended option first and add
  " (Recommended)" to its label.
- Don't add an "Other" option yourself. The tool always adds one at the end so the user
  can type their own answer.
- `header` is at most 12 characters. Use `multiSelect: true` only where marked.
- Ask up to 4 related questions in one call (for example Q4.2 and Q4.3 together). Never
  ask something already recorded in `.aks-cicd/state.yaml`.
- Replace `<…>` with real values from the inventory or state, such as service names, the
  detected tool, the tenant or the tag. Options must reflect what was actually found.
- Never offer a secret as an option, and never ask the user to type one. If an "Other"
  answer contains a credential, don't store it. Tell the user to rotate it.
- If the AskUserQuestion tool isn't available (for example in another agent), show the
  same options as a numbered list, with a last line "Or type your own answer".

## Any step

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q0.1 | Fill values | "<files> still have placeholders: <list of identifiers>. How should they be filled?" | I'll edit the files myself (Recommended) · Look them up from az (read-only, I confirm before writing) · I'll type them here (via Other) | no |
| Q0.2 | App change | "<goal> needs a change to <app file>: <one-line reason>. Apply it?" | Show me the diff first (Recommended) · Apply it · Leave it (<impact>) | no |

Use only the options listed here. Don't invent different options or move the
"(Recommended)" label. If a situation isn't covered, follow the closest question's pattern.
When the user owns the values (identifiers, names, hostnames), the recommended option is
always that they edit the files themselves.

## Step 1: Discovery

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q1.1 | Services | "I found <N> deployable services: <list>. <libs/tests> are not deployable. Is this right?" | Yes, deploy these <N> (Recommended) · Exclude some of them · I'll name a missing component | no |
| Q1.1a | Exclude | "Which components should NOT be deployed?" (only if "Exclude") | one option per service (max 4; more via Other) | yes |
| Q1.2 | Data tier | "<postgres, redis> were found in docker-compose. How will they run?" | Managed Azure services (Recommended) · They already exist elsewhere · Not needed in AKS environments | no |

## Step 2: AKS configuration

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q2.1 | AKS config | "How will you provide the AKS settings (cluster, namespace, ACR, identity IDs)?" | I'll edit the env file myself (Recommended) · Look them up from az (read-only, I confirm) · Read our existing GitHub variables · Skip for now (access stays unverified) | no |
| Q2.2 | GitHub repo | "Which GitHub repo will run the pipelines? It's needed for the OIDC subjects." | `<org/repo from git remote>` (Recommended, only if a remote exists) · No GitHub repo yet. Type `org/repo` via Other | no |
| Q2.3 | Azure login | "Your az session is tenant <…>, subscription <name>. Is that where the cluster lives?" | Yes, run the read-only access check (Recommended) · No, skip the access check · I'll log in to the right account first | no |
| Q2.4 | Env saved | "Have you saved <file>?" (after Q2.1 = edit the env file) | Saved, check it now (Recommended) · Not yet, continue with other steps | no |

## Step 3: Dockerfiles

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q3.1 | Dockerfiles | "Some microservices do not have Dockerfiles: <list>. Would you like me to generate Dockerfiles based on the application technology, dependencies and build configuration?" | Yes, generate for all (Recommended) · Only for some services · No, mark them pending | no |
| Q3.1a | Which ones | "Generate Dockerfiles for which services?" | one option per missing service | yes |
| Q3.2 | Fix <svc> | "<svc>'s Dockerfile has <n> problems (<top issue>). Apply the fixes?" | Apply all fixes (Recommended) · Show me the diff first · Keep it as is (validation will block) | no |
| Q3.3 | Base images | "No base image is pinned in the repo. Use these proposed tags? <list>" | Use the proposed tags (Recommended) · We have an approved base-image registry (type it via Other) | no |
| Q3.4 | Missing info | "<svc>: I can't find a <start command / port / health path> in the repo." | `<best candidate found, with file>` (only if evidence exists) · Type it via Other | no |

## Step 4: Vulnerability scanning

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q4.1 | Scanner | "Does your organization already have an approved vulnerability scanning tool?" | `<tool detected in repo>` (Recommended, only if detected) · No approved tool · Yes, a different one (name it via Other) | no |
| Q4.2 | Pick tool | "Which scanner should the pipeline use?" (only if none is approved) | Trivy: free, no secret needed (Recommended) · Snyk: needs SNYK_TOKEN, a reviewed GATE-SECRETS exception · Aqua: needs tenant secrets, a reviewed exception · No scanning (pipeline is marked unscanned) | no |
| Q4.3 | HIGH vulns | "CRITICAL findings always block. What should HIGH findings do?" | Block the pipeline (Recommended) · Warn only | no |

## Step 5: Code quality

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q5.1 | Quality | "Which code quality tool should the pipeline use?" | `<detected tool>` (Recommended, if detected) · GitHub CodeQL · SonarQube (self-hosted) · SonarCloud | no |

If the 4 slots are full, offer "None" through Other: "type 'none' to skip".

## Step 6: Secrets and configuration

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q6.1 | Secrets | "Where should application secrets come from?" | Azure Key Vault via CSI + workload identity (Recommended) · Kubernetes Secrets we already create · The app needs no secrets | no |
| Q6.2 | Classify | "I classified <secrets list> as secrets and <config list> as plain config. Is that right?" | Looks right (Recommended) · Change some | no |
| Q6.2a | Flip | "Which variables are classified wrongly?" | one option per variable (max 4; more via Other) | yes |
| Q6.3 | Key Vault | "Key Vault names, tenant and workload identity client IDs per environment?" | I'll edit the values files myself (Recommended) · Use `kv-<app>-<env>` naming · Type them via Other | no |

Workload identity client IDs and the tenant ID are identifiers. Collect them through Other
or the values files. Never collect secret values.

## Step 7: Environments

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q7.1 | Envs | "Which environments do you deploy to?" | DEV · SIT · UAT · PROD | yes |
| Q7.2 | Promotion | "How should deployments be promoted?" | DEV automatic, others need approval (Recommended) · Every environment needs approval · Fully automatic (not for PROD) | no |
| Q7.3 | GitHub setup | "The GitHub environments, reviewers and variables need creating. How?" | Show me the gh commands, I'll run them (Recommended) · Run them for me now · Skip, our admin will do it | no |

## Step 8: Pipelines

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q8.1 | Workflows | "The repo already has <workflows>. How should the new pipelines relate?" (only if any exist) | Run alongside them (Recommended) · Replace them (diff shown first) · Merge into the existing ones | no |
| Q8.2 | Commands | "<svc>: CI will run install `<cmd>`, test `<cmd>`, build `<cmd>` (from <source>). OK?" | Use these (Recommended) · Change them (type via Other) | no |

## Step 9: Kubernetes configuration

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q9.1 | Ingress | "How should <frontend> be exposed?" | `<ingress class detected>` (Recommended, if detected) · AKS app routing (webapprouting) · NGINX ingress · No ingress for now (port-forward) | no |
| Q9.2 | Hostnames | "Hostname for <env>?" | I'll edit the values files myself (Recommended) · `<app>-<env>.<domain from repo, if any>` · Type it via Other | no |
| Q9.3 | Manifests | "Existing Kubernetes manifests were found. Which should deployments use?" (only if found) | Keep the existing manifests (Recommended) · Switch to the generated Helm chart | no |

## Step 10: Pre-deployment validation

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q10.1 | Blocked | "Validation is BLOCKED by: <items>. What next?" | Fix the blocking items with me (Recommended) · Re-run validation · Stop here | no |

## Step 11: Deployment

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q11.1 | Deploy via | "Validation is READY. How should <env> be deployed?" | Through the ci-cd.yml pipeline (Recommended) · Locally with deploy.sh · Dry run first · Cancel | no |
| Q11.2 | Approve | "Deploy <services> at <tag> to <cluster>/<namespace> (<env>)? Rollback: helm rollback." | `DEPLOY <env> <tag>` · Cancel | no |

Only the exact selection `DEPLOY <env> <tag>` (or the same text typed via Other) counts as
approval. Pass it verbatim to `deploy.sh --confirm`. Any other typed answer, such as "yes"
or "go ahead", is not approval: ask Q11.2 again.

## Step 12: Post-deployment

| ID | Header | Question | Options | Multi |
|---|---|---|---|---|
| Q12.1 | Unhealthy | "<svc> failed <check>. What next?" | Investigate logs and events (Recommended) · Roll back to revision <n> · Leave it running as is | no |
