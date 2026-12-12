# Code-Relay × Google SRE book — rule map

Every Code-Relay rule exists because a chapter of Google's *Site Reliability
Engineering* (or the SRE Workbook) explains the failure it prevents. This is
the map. `code-relay explain <rule-id>` gives the full why + fix.

## Addressing Cascading Failures

| Rule | Severity | Checks |
|---|---|---|
| `no-http-timeout` | block | Outbound HTTP call with no timeout |
| `unbounded-retry` | block | Unbounded / excessive retries |
| `retry-no-backoff` | review | Retries without backoff/jitter |
| `blocking-sleep` | info | Blocking sleep in service code |

## Capacity Planning

| Rule | Severity | Checks |
|---|---|---|
| `k8s-no-resource-limits` | review | Container has no resource limits |
| `k8s-no-hpa` | info | No HorizontalPodAutoscaler |
| `k8s-no-resource-requests` | info | Container has no resource requests |

## Data Integrity

| Rule | Severity | Checks |
|---|---|---|
| `tf-unencrypted` | block | Encryption explicitly disabled |
| `tf-no-deletion-protection` | review | Deletion protection disabled |

## Eliminating Toil / Being On-Call

| Rule | Severity | Checks |
|---|---|---|
| `no-runbook` | review | No runbook / oncall documentation |

## Load Balancing / Capacity Planning

| Rule | Severity | Checks |
|---|---|---|
| `select-star` | review | SELECT * / unbounded result set |

## Monitoring Distributed Systems

| Rule | Severity | Checks |
|---|---|---|
| `k8s-no-liveness-probe` | review | No liveness probe |
| `no-alerts` | review | No alert rules found |
| `no-health-endpoint` | review | Service has no health/readiness endpoint |
| `swallowed-exception` | review | Exception swallowed silently |
| `cause-based-alert` | info | Alert on cause (CPU) instead of symptom |
| `docker-no-healthcheck` | info | No Docker HEALTHCHECK |

## Postmortem Culture

| Rule | Severity | Checks |
|---|---|---|
| `no-postmortem-template` | info | No postmortem template/process |

## Release Engineering

| Rule | Severity | Checks |
|---|---|---|
| `docker-unpinned-base` | review | Docker base image unpinned / :latest |
| `k8s-latest-tag` | review | Image uses :latest / unpinned tag |
| `k8s-no-readiness-probe` | review | No readiness probe |
| `k8s-recreate-strategy` | review | Recreate deployment strategy (downtime deploys) |
| `deploy-no-rollout-verify` | info | Deploy without rollout verification |
| `no-graceful-shutdown` | info | No graceful shutdown handling |

## Reliable Product Launches / Security

| Rule | Severity | Checks |
|---|---|---|
| `k8s-plain-secret-env` | block | Secret as plain env value in manifest |
| `k8s-privileged` | block | Privileged / root container |
| `secret-in-log` | block | Secret-looking value written to logs |
| `tf-public-bucket` | block | Public object-storage ACL |
| `tf-public-database` | block | Database publicly accessible |
| `tf-public-ingress` | block | Security group open to 0.0.0.0/0 |
| `docker-root-user` | review | Container runs as root (no USER) |

## Service Level Objectives

| Rule | Severity | Checks |
|---|---|---|
| `no-slo` | review | No SLO / error budget defined |
| `k8s-no-pdb` | info | No PodDisruptionBudget |

## Service Level Objectives / Eliminating Toil

| Rule | Severity | Checks |
|---|---|---|
| `k8s-single-replica` | review | Deployment runs a single replica |

## Testing for Reliability

| Rule | Severity | Checks |
|---|---|---|
| `no-tests` | review | No tests found |

## Principles behind the design

- **Error budgets gate change.** The reliability score is a budget you can
  spend in a PR, not a vibe. `--min-score` / `--fail-on` make the policy
  explicit, exactly like an error-budget policy gates releases.
- **Page on symptoms, not causes.** `cause-based-alert` flags CPU paging;
  the good example pages on SLO burn rate.
- **Cascading failures are the enemy.** Timeouts, bounded retries with
  backoff+jitter, and load shedding are checked where they are written:
  in the diff.
- **Toil is a reliability bug.** No runbook / no postmortem template are
  findings, not paperwork.
- **Blameless, evidence-first.** Findings cite evidence and a fix; the
  optional AI layer prioritizes verified findings and never invents them.
