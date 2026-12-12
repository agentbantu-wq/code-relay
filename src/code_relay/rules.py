"""Rule catalog for Code-Relay.

Every rule maps to a principle from Google's *Site Reliability Engineering*
book (and the SRE Workbook). The mapping is the product: a finding is not
"a linter said so", it is "this is how services page people at 3am, here is
the chapter that explains why, and here is the fix".
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: str  # block | review | info
    category: str
    sre_chapter: str
    why: str
    fix: str


def _r(id, title, severity, category, chapter, why, fix):
    return Rule(id, title, severity, category, chapter, why, fix)


RULES = {r.id: r for r in [
    _r("no-http-timeout", "Outbound HTTP call with no timeout", "block",
       "Cascading failures", "Addressing Cascading Failures",
       "A dependency that hangs instead of failing will hang you too. "
       "Threads, connections and queues pile up behind one slow call until "
       "the whole service is down — the classic cascading failure.",
       "Set an explicit timeout well below your own SLO latency budget, "
       "e.g. requests.get(url, timeout=(1, 3)) or fetch(url, {signal: "
       "AbortSignal.timeout(3000)})."),
    _r("retry-no-backoff", "Retries without backoff/jitter", "review",
       "Cascading failures", "Addressing Cascading Failures",
       "Immediate retries multiply load on an already-struggling dependency "
       "and synchronize clients into retry storms that keep it down.",
       "Retry with exponential backoff + full jitter, a small attempt cap, "
       "and a total deadline. Never retry non-idempotent calls blindly."),
    _r("unbounded-retry", "Unbounded / excessive retries", "block",
       "Cascading failures", "Addressing Cascading Failures",
       "Retrying forever (or dozens of times) turns a partial outage into a "
       "total one and can keep a recovered dependency pinned under backlog.",
       "Cap attempts (usually 2-3), bound total retry time by a deadline, "
       "and shed load / fail fast once the budget is spent."),
    _r("swallowed-exception", "Exception swallowed silently", "review",
       "Monitoring & alerting", "Monitoring Distributed Systems",
       "Silently swallowed errors destroy the signal you need to detect, "
       "debug and postmortem failures. The system looks healthy while it "
       "is quietly corrupting state.",
       "Log with context (or count a metric) and either handle, degrade "
       "explicitly, or re-raise. Never bare-pass."),
    _r("secret-in-log", "Secret-looking value written to logs", "block",
       "Security & reliability", "Reliable Product Launches / Security",
       "Logs are copied everywhere — aggregators, tickets, screenshots. A "
       "leaked credential in logs becomes an incident and a forced rotation.",
       "Never log passwords/tokens/keys. Log an id or a redacted fingerprint "
       "instead, and rotate anything already emitted."),
    _r("select-star", "SELECT * / unbounded result set", "review",
       "Capacity", "Load Balancing / Capacity Planning",
       "Unbounded queries grow with the table. What is fine at 1k rows "
       "becomes a memory/latency incident at 10M, usually during peak.",
       "Select named columns, paginate or LIMIT, and stream large results."),
    _r("blocking-sleep", "Blocking sleep in service code", "info",
       "Capacity", "Addressing Cascading Failures",
       "Sleeping in a request/worker path holds capacity hostage and hides "
       "real backpressure signals.",
       "Use async waiting, a queue with backoff, or poll with a deadline "
       "outside the request path."),
    _r("k8s-single-replica", "Deployment runs a single replica", "review",
       "Availability", "Service Level Objectives / Eliminating Toil",
       "One replica means every deploy, node drain, AZ event or OOMKill is "
       "user-visible downtime. There is no redundancy to absorb failure.",
       "Run >=2 (ideally >=3 across zones) replicas with a "
       "PodDisruptionBudget and topology spread."),
    _r("k8s-no-resource-limits", "Container has no resource limits", "review",
       "Capacity", "Capacity Planning",
       "Without limits one noisy container can starve its neighbours and "
       "take down everything else on the node.",
       "Set cpu/memory limits from measured usage; alert on throttling/OOM."),
    _r("k8s-no-resource-requests", "Container has no resource requests", "info",
       "Capacity", "Capacity Planning",
       "Without requests the scheduler is guessing; bin-packing and capacity "
       "planning become fiction.",
       "Set requests near p50-p90 usage so scheduling and autoscaling work."),
    _r("k8s-no-liveness-probe", "No liveness probe", "review",
       "Availability", "Monitoring Distributed Systems",
       "A wedged process that never exits will serve errors forever unless "
       "something detects and restarts it.",
       "Add a cheap livenessProbe that checks the process can make progress "
       "(not its dependencies)."),
    _r("k8s-no-readiness-probe", "No readiness probe", "review",
       "Availability", "Release Engineering",
       "Without readiness, traffic hits pods that are still warming up or "
       "already shutting down — errors on every deploy.",
       "Add a readinessProbe that only passes when the pod can serve, and "
       "fails early in shutdown."),
    _r("k8s-latest-tag", "Image uses :latest / unpinned tag", "review",
       "Release engineering", "Release Engineering",
       "Unpinned images make deploys non-reproducible and rollbacks a "
       "guessing game: you cannot roll back to 'latest'.",
       "Pin immutable tags (version or digest) and promote the same artifact "
       "through environments."),
    _r("k8s-privileged", "Privileged / root container", "block",
       "Security & reliability", "Reliable Product Launches / Security",
       "Privileged containers erase the isolation boundary; a compromise or "
       "bug becomes a node/host incident.",
       "runAsNonRoot, drop ALL capabilities, allowPrivilegeEscalation: false."),
    _r("k8s-plain-secret-env", "Secret as plain env value in manifest", "block",
       "Security & reliability", "Reliable Product Launches / Security",
       "Plain-text secrets in manifests end up in git history forever and "
       "leak through every clone, fork and backup.",
       "Use a Secret / external secret store via valueFrom, and rotate the "
       "exposed value."),
    _r("k8s-recreate-strategy", "Recreate deployment strategy (downtime deploys)",
       "review", "Release engineering", "Release Engineering",
       "Recreate kills all old pods before starting new ones: guaranteed "
       "downtime on every release, no canary, no gradual rollback.",
       "Use RollingUpdate (maxUnavailable: 0) or canary/blue-green with "
       "automated rollback on SLO burn."),
    _r("k8s-no-pdb", "No PodDisruptionBudget", "info",
       "Availability", "Service Level Objectives",
       "Voluntary disruptions (drains, upgrades) can evict every replica at "
       "once without a PDB guarding availability.",
       "Add a PodDisruptionBudget with minAvailable that preserves quorum."),
    _r("k8s-no-hpa", "No HorizontalPodAutoscaler", "info",
       "Capacity", "Capacity Planning",
       "Fixed replica counts either waste money or fall over at peak. "
       "Capacity should follow demand signals, not hope.",
       "Add an HPA on a symptom signal (latency/queue depth/requests), with "
       "tested min/max bounds."),
    _r("docker-unpinned-base", "Docker base image unpinned / :latest", "review",
       "Release engineering", "Release Engineering",
       "Builds stop being reproducible; a silent upstream change can break "
       "or compromise your image with no diff in your repo.",
       "Pin base image by version tag or digest; update deliberately."),
    _r("docker-root-user", "Container runs as root (no USER)", "review",
       "Security & reliability", "Reliable Product Launches / Security",
       "Root in the container widens blast radius of any app compromise or "
       "path-traversal bug.",
       "Create an unprivileged user and add USER <uid> before CMD."),
    _r("docker-no-healthcheck", "No Docker HEALTHCHECK", "info",
       "Monitoring & alerting", "Monitoring Distributed Systems",
       "Orchestrators and humans get no cheap 'is it actually serving?' "
       "signal from the image itself.",
       "Add a HEALTHCHECK hitting a lightweight health endpoint."),
    _r("tf-public-ingress", "Security group open to 0.0.0.0/0", "block",
       "Security & reliability", "Reliable Product Launches / Security",
       "World-open ingress is how databases and admin ports get found by "
       "scanners within minutes of creation.",
       "Scope ingress to known CIDRs / security groups; put admin access "
       "behind a bastion or VPN."),
    _r("tf-public-bucket", "Public object-storage ACL", "block",
       "Security & reliability", "Reliable Product Launches / Security",
       "Public buckets are a top cause of data-breach incidents; defaults "
       "and one-off ACLs quietly expose data.",
       "Block public access at the account level; grant least-privilege "
       "per-object access."),
    _r("tf-unencrypted", "Encryption explicitly disabled", "block",
       "Security & reliability", "Data Integrity",
       "Unencrypted storage turns a snapshot/backup leak into a breach and "
       "fails most compliance baselines.",
       "Enable encryption at rest with managed keys; verify backups too."),
    _r("tf-public-database", "Database publicly accessible", "block",
       "Security & reliability", "Reliable Product Launches / Security",
       "A public database endpoint invites brute force and exploitation; "
       "it should only be reachable from the app tier.",
       "publicly_accessible = false; reach it via private subnets only."),
    _r("tf-no-deletion-protection", "Deletion protection disabled", "review",
       "Data integrity", "Data Integrity",
       "One fat-fingered apply/destroy can delete production data with no "
       "guardrail and no undo.",
       "Enable deletion protection + automated backups, and test restores."),
    _r("no-health-endpoint", "Service has no health/readiness endpoint", "review",
       "Monitoring & alerting", "Monitoring Distributed Systems",
       "Load balancers, orchestrators and oncall all need a cheap, honest "
       "'can I serve?' signal. Without one, bad instances keep traffic.",
       "Add /healthz (liveness) and /readyz (readiness) endpoints; keep "
       "liveness dependency-free."),
    _r("no-graceful-shutdown", "No graceful shutdown handling", "info",
       "Availability", "Release Engineering",
       "Hard-killed processes drop in-flight requests on every deploy and "
       "scale-in event.",
       "Handle SIGTERM: stop accepting, drain in-flight work within the "
       "termination grace period, then exit."),
    _r("no-slo", "No SLO / error budget defined", "review",
       "SLOs & error budgets", "Service Level Objectives",
       "Without an SLO there is no objective line between 'reliable enough' "
       "and 'stop shipping and fix reliability'. Every priority fight is "
       "opinion vs opinion.",
       "Define SLIs (availability, latency), an SLO target, and an error "
       "budget policy that gates releases when budget is spent."),
    _r("no-runbook", "No runbook / oncall documentation", "review",
       "Toil & operations", "Eliminating Toil / Being On-Call",
       "Pages without runbooks turn incidents into archaeology, lengthen "
       "MTTR, and burn out whoever is on call.",
       "Write runbooks for each alert: symptom, checks, mitigation, "
       "escalation. Link them from the alert itself."),
    _r("no-alerts", "No alert rules found", "review",
       "Monitoring & alerting", "Monitoring Distributed Systems",
       "A service with no alerts fails silently until users report it — "
       "the most expensive monitoring system there is.",
       "Alert on symptoms users feel (SLO burn rate, error ratio, latency), "
       "page only on actionable urgency."),
    _r("cause-based-alert", "Alert on cause (CPU) instead of symptom", "info",
       "Monitoring & alerting", "Monitoring Distributed Systems",
       "High CPU is not user pain; it may be the system working as designed. "
       "Cause-based pages create noise and alert fatigue.",
       "Page on symptom burn (errors/latency vs SLO); keep cause signals "
       "on dashboards for diagnosis."),
    _r("no-tests", "No tests found", "review",
       "Testing", "Testing for Reliability",
       "Untested changes are how reliability regressions ship. The SRE book "
       "treats testing as a reliability mechanism, not a nicety.",
       "Add unit + integration tests for critical paths; gate merges on CI."),
    _r("no-postmortem-template", "No postmortem template/process", "info",
       "Toil & operations", "Postmortem Culture",
       "Without blameless postmortems, the same incident recurs with a "
       "different timestamp. Learning is the reliability compounding.",
       "Adopt a blameless postmortem template: timeline, impact, root "
       "causes, action items with owners."),
    _r("deploy-no-rollout-verify", "Deploy without rollout verification", "info",
       "Release engineering", "Release Engineering",
       "kubectl apply succeeding says nothing about whether the new version "
       "is healthy. Unverified deploys discover failure via users.",
       "Wait on rollout status, watch SLO burn during canary, and automate "
       "rollback on regression."),
]}

SEVERITY_ORDER = {"block": 0, "review": 1, "info": 2}
SEVERITY_WEIGHT = {"block": 12, "review": 5, "info": 1}
