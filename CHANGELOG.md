# Changelog

## 0.1.0 — 2026-12-12

Initial release.

- 35 deterministic reliability rules mapped to Google's SRE book, covering
  code (timeouts, retries, swallowed exceptions, secrets in logs, unbounded
  queries), Kubernetes (replicas, probes, limits, PDB, HPA, privileged,
  plain-text secrets, Recreate strategy), Docker, Terraform, alert rules,
  and repo posture (SLO/error budget, runbooks, alerts, tests, postmortems).
- Reliability score (0–100, A–F) with diminishing returns per rule,
  BLOCK/REVIEW/PASS verdict, `--fail-on` and `--min-score` CI gates.
- PR mode: `--diff` / `--base <ref>` reviews only changed lines;
  `--format markdown` produces a PR-comment-ready review; JSON and SARIF
  outputs for tooling and GitHub code scanning.
- `code-relay init` writes config + a GitHub Action that comments the
  review on every PR and gates on blockers.
- Optional `--ai` layer: OpenAI-compatible model prioritizes verified
  findings as a staff SRE. No key, no network — code stays local by default.
- `examples/bad-service` (0/100, BLOCK) and `examples/good-service`
  (100/100, PASS) as living fixtures. 23 tests.
