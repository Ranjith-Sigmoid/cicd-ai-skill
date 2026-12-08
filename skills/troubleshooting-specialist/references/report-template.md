# Incident findings: <short title>

| | |
|---|---|
| Date | <yyyy-mm-dd> |
| Environment | <dev/qa/staging/prod> |
| Component | <pipeline / image build / k8s workload / cloud service / app> |
| Investigator | native diagnostics \| OpenSRE (approved) \| <skill> |

## Problem summary
<one or two sentences: what fails, since when>

## Root cause
<cause, or "Not proven" + ranked candidates with confidence>

## Supporting evidence
```
$ <command>
<relevant output lines only>
```

## Impact
<who/what is affected, severity>

## Recommended solution
<what to change and why>

## Remediation steps (not executed — need approval)
1. <exact command or file diff> — permission needed: <D / F for env>

## Validation
| Check | Result |
|---|---|
| <how to confirm the fix> | not executed |
| <what was already verified> | passed / failed |
