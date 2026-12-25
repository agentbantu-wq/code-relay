# 🚨 Code-Relay

**CodeRabbit reviews your code. Code-Relay reviews whether it will page you at 3am.**

Code-Relay is an **AI SRE reviewer** for pull requests and repos. It checks
your change against the reliability principles in **Google's SRE book** —
SLOs & error budgets, cascading failures, symptom-based alerting, capacity,
release engineering, postmortem culture — and posts a review with a
reliability score, blockers, and concrete fixes.

```
$ code-relay review examples/bad-service
Code-Relay reliability review — examples/bad-service
Score: 0/100 (F)   Verdict: BLOCK   🔴 9 block · 🟠 17 review · 🔵 7 info

🔴 BLOCK  app.py:12  [no-http-timeout] Outbound HTTP call with no timeout
         SRE: Addressing Cascading Failures — Set an explicit timeout well
         below your own SLO latency budget…
🔴 BLOCK  app.py:14  [unbounded-retry] Unbounded / excessive retries
🔴 BLOCK  k8s.yaml:17 [k8s-plain-secret-env] Secret as plain env value
🟠 REVIEW (repo)     [no-slo] No SLO / error budget defined
🟠 REVIEW k8s.yaml:6 [k8s-single-replica] Deployment runs a single replica
…
```

The same review on `examples/good-service` scores **100/100 (A), PASS**.

## Why

Code review catches bugs. Almost nothing reviews *reliability* before merge:

- the `requests.post()` with **no timeout** that hangs every worker when a
  dependency hangs (cascading failure),
- retries with **no backoff/jitter** that turn a blip into a retry storm,
- a Deployment with **1 replica, no probes, no limits, `:latest`**,
- **no SLO, no error budget, no runbook, no alerts** — so the first sign of
  trouble is users, and the page lands on someone with no playbook.

SREs catch these in design reviews. Code-Relay catches them on every PR,
deterministically, before merge — the way an SRE would, citing the chapter.

## How it works

1. **Deterministic core (default, no API key, no network).** 35 rules over
   code (Python/JS/TS/Go/…), Kubernetes YAML, Dockerfiles, Terraform, alert
   rules, and repo-level reliability posture (SLOs, runbooks, tests,
   postmortems). Same input → same review, so it can gate CI. Your code
   never leaves the machine.
2. **Optional AI SRE layer (`--ai`).** An OpenAI-compatible model acts as
   the staff SRE on top of the *verified* findings: prioritizes by user
   impact and error-budget risk, sequences fixes, sketches patches. It
   never invents findings — the scanner is the reviewer of record.

Every finding carries: severity (🔴 block / 🟠 review / 🔵 info), location,
evidence, **why it pages you**, the **SRE-book chapter**, and a **fix**.

## Install

```sh
pip install "git+https://github.com/agentbantu-wq/code-relay"
# or, from a clone:
pip install .
```

Python 3.9+, zero dependencies.

## Usage

```sh
code-relay review .                      # review a repo
code-relay review src/ k8s/              # review paths
code-relay review . --diff               # only lines changed vs HEAD
code-relay review . --base origin/main   # only lines changed vs a ref (PR mode)
code-relay review . --format markdown    # PR-comment-ready review
code-relay review . --format json        # machine-readable
code-relay review . --format sarif       # GitHub code-scanning upload
code-relay review . --fail-on block --min-score 80
code-relay review . --ai                 # + AI SRE prioritization
code-relay rules                         # all 35 rules + SRE chapters
code-relay explain no-http-timeout       # deep-dive one rule
code-relay init                          # config + GitHub Action for your repo
```

Exit codes: `0` pass, `1` verdict at/above `--fail-on` (default: block) or
score below `--min-score`, `2` usage/IO error.

### GitHub Action (PR reviews)

```sh
code-relay init        # writes .code-relay.json + .github/workflows/code-relay.yml
```

Every PR then gets a Code-Relay review comment (score, verdict, findings
grouped by reliability category, collapsible why/fix per finding) and a CI
gate on 🔴 blockers. See [`examples/github-action.yml`](examples/github-action.yml).

### AI layer

```sh
export CODE_RELAY_AI_API_KEY=...            # or OPENAI_API_KEY
export CODE_RELAY_AI_MODEL=gpt-4o-mini      # optional
export CODE_RELAY_AI_BASE_URL=https://api.openai.com/v1   # any OpenAI-compatible endpoint
code-relay review . --ai
```

### Configuration

`.code-relay.json` in the repo root:

```json
{
  "ignore_paths": ["examples/", "fixtures/"],
  "ignore_rules": ["k8s-no-hpa"]
}
```

Suppress one line: `code-relay:ignore no-http-timeout` (or bare
`code-relay:ignore` for all rules on that line).

## What it checks (35 rules)

| Area | Examples | SRE book |
|---|---|---|
| Cascading failures | no HTTP timeout, retry storms, unbounded retries | Addressing Cascading Failures |
| SLOs & error budgets | no SLO defined | Service Level Objectives |
| Monitoring & alerting | no alerts, cause-based (CPU) paging, no health endpoint, swallowed exceptions | Monitoring Distributed Systems |
| Availability | single replica, no probes, no PDB, no graceful shutdown | SLOs / Release Engineering |
| Capacity | no limits/requests, no HPA, `SELECT *`, blocking sleep | Capacity Planning |
| Release engineering | `:latest`, Recreate strategy, unpinned base image, unverified deploys | Release Engineering |
| Security & reliability | privileged containers, plain-text secrets, public DB/bucket, 0.0.0.0/0 ingress, secrets in logs | Reliable Product Launches |
| Data integrity | encryption off, deletion protection off | Data Integrity |
| Toil & operations | no runbook, no postmortem template | Eliminating Toil / Postmortem Culture |
| Testing | no tests | Testing for Reliability |

Full mapping: [`docs/SRE-BOOK-MAP.md`](docs/SRE-BOOK-MAP.md) ·
`code-relay rules` · `code-relay explain <rule-id>`

## Scoring

Start at 100. 🔴 block −12, 🟠 review −5, 🔵 info −1, with diminishing
returns for repeats of the same rule (one systemic issue ≠ 40 outages).
Grades A–F. Gate merges with `--fail-on` / `--min-score`, or just post the
score on the PR and let the error budget do the arguing.

## Design principles

- **Deterministic first.** An SRE tool that hallucinates findings is worse
  than no tool. Rules are explicit, testable, and cite their principle.
- **AI where AI helps.** Prioritization, sequencing, patch sketches — on top
  of verified facts, only when you opt in with your own key.
- **No code exfiltration by default.** Local-only core; `--ai` is explicit.
- **Actionable or silent.** Every finding has a fix an engineer can apply
  in the same PR.

## Roadmap

- [ ] GitHub App (install once, reviews every PR — the full CodeRabbit shape)
- [ ] Inline review comments on exact diff lines
- [ ] More languages & IaC (Pulumi, Helm charts, Argo rollouts)
- [ ] SLO/error-budget file format + burn-rate alert generation
- [ ] Auto-fix PRs for mechanical findings (timeouts, probes, limits)
- [ ] Slack/Teams relay: reliability digest to the oncall channel

## Contributing

New rule? It needs: a real failure mode, an SRE-book chapter, a fix, a bad
example that triggers it, and a good example that doesn't. See
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

MIT. Built by an SRE who has been paged by every one of these rules.

## Citation

If you use code-relay in your work, please cite it using the metadata in [CITATION.cff](CITATION.cff) — GitHub's "Cite this repository" button uses the same file. Author: Shiva Sampathi.

## Related tools

Part of a small set of deterministic, local-first reliability tools by the same author:

- [diffguard](https://github.com/agentbantu-wq/diffguard) — review a git diff the way a human signs off AI-generated code
- [promptlint](https://github.com/agentbantu-wq/promptlint) — scan a repo for hidden instructions aimed at AI agents
- [postmortem-copilot](https://github.com/agentbantu-wq/postmortem-copilot) — turn incident timelines into blameless postmortem drafts, with a deterministic eval gate
