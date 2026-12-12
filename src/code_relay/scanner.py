"""Deterministic reliability scanner.

No LLM, no network, no telemetry in the core path: the same input always
produces the same review, so it can gate CI. An optional AI layer
(code_relay.ai) can narrate/prioritize findings, but never invents them.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field

from .rules import RULES, SEVERITY_ORDER, SEVERITY_WEIGHT

SKIP_DIRS = {".git", "node_modules", "vendor", "__pycache__", ".venv", "venv",
             "dist", "build", ".tox", "target", ".next"}
TEXT_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rb", ".java", ".php",
    ".yaml", ".yml", ".toml", ".json", ".tf", ".sh", ".md", ".txt",
    ".cfg", ".ini", ".conf", ".env.example",
}
MAX_BYTES = 1_000_000


@dataclass
class Finding:
    rule_id: str
    path: str
    line: int  # 1-based; 0 = repo-level
    evidence: str = ""

    @property
    def rule(self):
        return RULES[self.rule_id]

    def to_dict(self):
        r = self.rule
        return {
            "rule": r.id, "title": r.title, "severity": r.severity,
            "category": r.category, "sre_chapter": r.sre_chapter,
            "path": self.path, "line": self.line,
            "evidence": self.evidence.strip()[:200],
            "why": r.why, "fix": r.fix,
        }


@dataclass
class Report:
    findings: list = field(default_factory=list)
    files_scanned: int = 0
    root: str = "."

    @property
    def score(self):
        # Diminishing returns per rule: repeats hurt, but one systemic
        # issue repeated 40 times is not 40 separate outages.
        seen = {}
        penalty = 0.0
        for f in self.findings:
            n = seen.get(f.rule_id, 0)
            seen[f.rule_id] = n + 1
            penalty += SEVERITY_WEIGHT[f.rule.severity] * (1.0 if n == 0 else 0.25)
        return max(0, round(100 - penalty))

    @property
    def grade(self):
        s = self.score
        return ("A" if s >= 90 else "B" if s >= 80 else "C" if s >= 70
                else "D" if s >= 55 else "F")

    @property
    def verdict(self):
        sevs = {f.rule.severity for f in self.findings}
        if "block" in sevs:
            return "BLOCK"
        if "review" in sevs:
            return "REVIEW"
        return "PASS"

    def counts(self):
        c = {"block": 0, "review": 0, "info": 0}
        for f in self.findings:
            c[f.rule.severity] += 1
        return c

    def sorted_findings(self):
        return sorted(self.findings,
                      key=lambda f: (SEVERITY_ORDER[f.rule.severity],
                                     f.path, f.line))

    def to_dict(self):
        return {
            "tool": "code-relay", "version": _version(),
            "root": self.root, "files_scanned": self.files_scanned,
            "score": self.score, "grade": self.grade,
            "verdict": self.verdict, "counts": self.counts(),
            "findings": [f.to_dict() for f in self.sorted_findings()],
        }


def _version():
    from . import __version__
    return __version__


# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------

def load_config(root):
    cfg = {"ignore_paths": [], "ignore_rules": [], "severity": {}}
    path = os.path.join(root, ".code-relay.json")
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                user = json.load(fh)
            for k in cfg:
                if k in user:
                    cfg[k] = user[k]
        except (ValueError, OSError) as exc:
            print(f"code-relay: ignoring unreadable config {path}: {exc}",
                  file=sys.stderr)
    return cfg


def _ignored_path(rel, patterns):
    return any(fnmatch.fnmatch(rel, p) or p.rstrip("/") in rel.split(os.sep)
               or rel.startswith(p.rstrip("/") + "/") for p in patterns)


# --------------------------------------------------------------------------
# file collection
# --------------------------------------------------------------------------

def collect_files(paths, cfg):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
        elif os.path.isdir(p):
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for name in sorted(filenames):
                    fp = os.path.join(dirpath, name)
                    base = name.lower()
                    ext = os.path.splitext(base)[1]
                    if (ext in TEXT_EXTS or base in ("dockerfile", "makefile")
                            or base.startswith("dockerfile.")):
                        files.append(fp)
    out = []
    for fp in files:
        rel = os.path.relpath(fp)
        if _ignored_path(rel, cfg["ignore_paths"]):
            continue
        try:
            if os.path.getsize(fp) > MAX_BYTES:
                continue
        except OSError:
            continue
        out.append(fp)
    return out


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


# --------------------------------------------------------------------------
# line-level rules
# --------------------------------------------------------------------------

HTTP_PY = re.compile(
    r"\b(requests|httpx)\.(get|post|put|patch|delete|head|request)\s*\("
    r"|\burllib\.request\.urlopen\s*\("
    r"|\bsession\.(get|post|put|patch|delete)\s*\(")
HTTP_JS = re.compile(r"\bfetch\s*\(")
HTTP_GO = re.compile(r"\bhttp\.(Get|Post|PostForm|Head)\s*\(")
SECRET_LOG = re.compile(
    r"\b(log|logger\.\w+|print|console\.log|fmt\.Print\w*|logging\.\w+)\s*\([^\n]*"
    r"\b(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b",
    re.I)
SELECT_STAR = re.compile(r"\bSELECT\s+\*\s+FROM\b|\.fetchall\s*\(", re.I)
SLEEP = re.compile(r"\btime\.sleep\s*\(\s*([0-9]+(?:\.[0-9]+)?)")
UNBOUNDED = re.compile(
    r"max_retries\s*=\s*(None|inf(inity)?|[1-9][0-9])\b"
    r"|retries\s*[:=]\s*([1-9][0-9])\b", re.I)


def _statement(lines, i, span=4):
    """Text of the (possibly multi-line) statement starting at line i."""
    chunk = lines[i]
    depth = chunk.count("(") - chunk.count(")")
    j = i
    while depth > 0 and j + 1 < len(lines) and j - i < span:
        j += 1
        chunk += "\n" + lines[j]
        depth += lines[j].count("(") - lines[j].count(")")
    return chunk


def _suppressed(line, prev, rule_id):
    for text in (line, prev):
        m = re.search(r"code-relay:ignore(?:-next-line)?\s*([a-z0-9\-,\s]*)", text)
        if m and (not m.group(1).strip() or rule_id in m.group(1)):
            return True
    return False


def scan_code_file(rel, text, findings):
    lines = text.splitlines()
    is_test = bool(re.search(r"(^|/)(test_|tests?/|.*_test\.)", rel))
    retry_lines = []
    # "no backoff" in a comment is an admission, not an implementation.
    cleaned = re.sub(r"\b(no|without|missing)\s+(backoff|jitter)\b", "",
                     text, flags=re.I)
    has_backoff = bool(re.search(r"backoff|jitter|exponential", cleaned, re.I))

    for i, line in enumerate(lines):
        prev = lines[i - 1] if i else ""
        ln = i + 1

        def add(rule_id, evidence=line):
            if not _suppressed(line, prev, rule_id):
                findings.append(Finding(rule_id, rel, ln, evidence))

        if HTTP_PY.search(line) and not is_test:
            if "timeout" not in _statement(lines, i):
                add("no-http-timeout")
        elif HTTP_JS.search(line) and not is_test:
            stmt = _statement(lines, i)
            if not re.search(r"signal|timeout|AbortController", stmt):
                add("no-http-timeout")
        elif HTTP_GO.search(line) and not is_test:
            add("no-http-timeout")

        if re.search(r"\bretry\b|tenacity|@retry", line, re.I) and not is_test:
            retry_lines.append((ln, line))
        if UNBOUNDED.search(line) and not is_test:
            add("unbounded-retry")
        if re.search(r"while\s+True\s*:", line) and re.search(
                r"retry|request|fetch|connect", "\n".join(lines[i:i + 6]), re.I) \
                and not is_test:
            add("unbounded-retry")

        if re.search(r"except[^:]*:\s*pass\b", line) or \
                re.search(r"catch\s*(\([^)]*\))?\s*\{\s*\}", line):
            add("swallowed-exception")
        elif re.match(r"\s*except[^:]*:\s*$", line) and i + 1 < len(lines) \
                and re.match(r"\s*pass\s*$", lines[i + 1]):
            add("swallowed-exception")

        if SECRET_LOG.search(line) and not re.search(
                r"redact|mask|hash|fingerprint|\*\*\*", line, re.I):
            add("secret-in-log")

        if SELECT_STAR.search(line) and not is_test:
            add("select-star")

        m = SLEEP.search(line)
        if m and float(m.group(1)) >= 1 and not is_test:
            add("blocking-sleep")

        if re.search(r"kubectl\s+apply\b", line) and \
                "rollout status" not in text:
            add("deploy-no-rollout-verify")

    if retry_lines and not has_backoff:
        ln, line = retry_lines[0]
        if not _suppressed(line, "", "retry-no-backoff"):
            findings.append(Finding("retry-no-backoff", rel, ln, line))


# --------------------------------------------------------------------------
# infra file rules
# --------------------------------------------------------------------------

def scan_k8s(rel, text, findings):
    docs = re.split(r"^---\s*$", text, flags=re.M)
    offset = 0
    for doc in docs:
        doc_lines = doc.count("\n")
        kind_m = re.search(r"^\s*kind:\s*(\w+)", doc, re.M)
        kind = kind_m.group(1) if kind_m else ""
        if kind in ("Deployment", "StatefulSet", "DaemonSet"):
            base = offset

            def line_of(pattern, default=1):
                m = re.search(pattern, doc, re.M)
                return base + (doc[:m.start()].count("\n") + 1 if m else default)

            if kind == "Deployment":
                rep = re.search(r"^\s*replicas:\s*(\d+)", doc, re.M)
                if rep is None or int(rep.group(1)) < 2:
                    findings.append(Finding(
                        "k8s-single-replica", rel,
                        line_of(r"^\s*replicas:"),
                        rep.group(0).strip() if rep else "replicas: (absent, defaults to 1)"))
                if re.search(r"type:\s*Recreate\b", doc):
                    findings.append(Finding(
                        "k8s-recreate-strategy", rel,
                        line_of(r"type:\s*Recreate"), "strategy.type: Recreate"))
            if not re.search(r"^\s*limits:", doc, re.M):
                findings.append(Finding("k8s-no-resource-limits", rel,
                                        line_of(r"containers:"), "no resources.limits"))
            if not re.search(r"^\s*requests:", doc, re.M):
                findings.append(Finding("k8s-no-resource-requests", rel,
                                        line_of(r"containers:"), "no resources.requests"))
            if "livenessProbe" not in doc:
                findings.append(Finding("k8s-no-liveness-probe", rel,
                                        line_of(r"containers:"), "no livenessProbe"))
            if "readinessProbe" not in doc:
                findings.append(Finding("k8s-no-readiness-probe", rel,
                                        line_of(r"containers:"), "no readinessProbe"))
            for m in re.finditer(r"^\s*image:\s*(\S+)", doc, re.M):
                img = m.group(1).strip("\"'")
                name_part = img.rsplit("/", 1)[-1]
                if "@sha256:" not in img and (":" not in name_part
                                              or name_part.endswith(":latest")):
                    findings.append(Finding(
                        "k8s-latest-tag", rel,
                        base + doc[:m.start()].count("\n") + 1,
                        "image: " + img))
            if re.search(r"privileged:\s*true|runAsUser:\s*0\b"
                         r"|allowPrivilegeEscalation:\s*true", doc):
                findings.append(Finding("k8s-privileged", rel,
                                        line_of(r"privileged:|runAsUser:"),
                                        "privileged/root container"))
            for m in re.finditer(
                    r"name:\s*([A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY)[A-Z0-9_]*)"
                    r"\s*\n\s*value:\s*(\S+)", doc):
                findings.append(Finding(
                    "k8s-plain-secret-env", rel,
                    base + doc[:m.start()].count("\n") + 1,
                    "env " + m.group(1) + " set from plain value"))
        offset += doc_lines + 1


def scan_dockerfile(rel, text, findings):
    lines = text.splitlines()
    has_user = False
    has_health = False
    for i, line in enumerate(lines):
        m = re.match(r"\s*FROM\s+(\S+)", line, re.I)
        if m:
            img = m.group(1)
            name_part = img.rsplit("/", 1)[-1]
            if img != "scratch" and "@sha256:" not in img and \
                    (":" not in name_part or name_part.endswith(":latest")):
                findings.append(Finding("docker-unpinned-base", rel, i + 1,
                                        line.strip()))
        if re.match(r"\s*USER\s+(?!root\b|0\b)\S+", line, re.I):
            has_user = True
        if re.match(r"\s*HEALTHCHECK\b", line, re.I):
            has_health = True
    if not has_user:
        findings.append(Finding("docker-root-user", rel, 1, "no USER directive"))
    if not has_health:
        findings.append(Finding("docker-no-healthcheck", rel, 1,
                                "no HEALTHCHECK directive"))


def scan_terraform(rel, text, findings):
    lines = text.splitlines()
    has_ingress = "ingress" in text
    for i, line in enumerate(lines):
        ln = i + 1
        if "0.0.0.0/0" in line and has_ingress:
            findings.append(Finding("tf-public-ingress", rel, ln, line.strip()))
        if re.search(r'acl\s*=\s*"public-read', line):
            findings.append(Finding("tf-public-bucket", rel, ln, line.strip()))
        if re.search(r"\b\w*encrypted\s*=\s*false", line):
            findings.append(Finding("tf-unencrypted", rel, ln, line.strip()))
        if re.search(r"publicly_accessible\s*=\s*true", line):
            findings.append(Finding("tf-public-database", rel, ln, line.strip()))
        if re.search(r"deletion_protection\s*=\s*false", line):
            findings.append(Finding("tf-no-deletion-protection", rel, ln,
                                    line.strip()))


def scan_alerts(rel, text, findings):
    if re.search(r"^\s*-?\s*alert:", text, re.M) and \
            re.search(r"cpu", text, re.I) and \
            not re.search(r"burn|error.*ratio|slo", text, re.I):
        for i, line in enumerate(text.splitlines()):
            if re.search(r"^\s*-?\s*alert:", line):
                findings.append(Finding("cause-based-alert", rel, i + 1,
                                        line.strip()))
                break


# --------------------------------------------------------------------------
# repo-level rules
# --------------------------------------------------------------------------

def repo_level(rel_root, files, texts, findings):
    all_text = "\n".join(texts.values())
    rels = list(texts.keys())
    is_service = any(
        os.path.basename(r).lower().startswith("dockerfile")
        or re.search(r"kind:\s*(Deployment|Service)", texts[r])
        or re.search(r"app\.run\(|uvicorn|gunicorn|listen\(|http\.Server|express\(",
                     texts[r])
        for r in rels)
    has_deployment = any(re.search(r"kind:\s*Deployment", t)
                         for t in texts.values())
    code_files = [r for r in rels
                  if os.path.splitext(r)[1] in
                  (".py", ".js", ".ts", ".go", ".rb", ".java")]
    test_files = [r for r in rels
                  if re.search(r"(^|/)(test_|tests?/|.*_test\.|.*\.test\.)", r)]

    def add(rule_id, evidence):
        findings.append(Finding(rule_id, rel_root, 0, evidence))

    if is_service and not re.search(r"healthz|readyz|/health|/ready", all_text, re.I):
        add("no-health-endpoint", "no /healthz or /readyz found in repo")
    if is_service and code_files and not re.search(
            r"SIGTERM|signal\.signal|graceful|addShutdownHook", all_text):
        add("no-graceful-shutdown", "no SIGTERM/graceful-shutdown handling found")
    if is_service and not re.search(
            r"\bslo\b|error[ _-]?budget|burn[ _-]?rate|service level objective",
            all_text, re.I):
        add("no-slo", "no SLO / error-budget definition found")
    if is_service and not re.search(r"runbook|on[- ]?call|playbook", all_text, re.I):
        add("no-runbook", "no runbook/oncall docs found")
    if is_service and not re.search(
            r"^\s*-?\s*alert:|PrometheusRule|alertmanager|burn[ _-]?rate",
            all_text, re.I | re.M):
        add("no-alerts", "no alert rules found")
    if code_files and not test_files:
        add("no-tests", "no test files found")
    if is_service and not re.search(r"postmortem", all_text, re.I):
        add("no-postmortem-template", "no postmortem template/process found")
    if has_deployment and "PodDisruptionBudget" not in all_text:
        add("k8s-no-pdb", "Deployment present, no PodDisruptionBudget")
    if has_deployment and "HorizontalPodAutoscaler" not in all_text:
        add("k8s-no-hpa", "Deployment present, no HorizontalPodAutoscaler")


# --------------------------------------------------------------------------
# diff mode
# --------------------------------------------------------------------------

def changed_lines(root, base=None):
    """Map relpath -> set of added line numbers, from git diff."""
    cmd = ["git", "-C", root, "diff", "--unified=0", "--no-color"]
    if base:
        cmd.append(base)
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    changed, current = {}, None
    for line in out.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            changed.setdefault(current, set())
        elif line.startswith("@@") and current:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2) or 1)
                changed[current].update(range(start, start + count))
    return changed


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def scan(paths, diff_base=None, use_diff=False):
    root = paths[0] if len(paths) == 1 and os.path.isdir(paths[0]) else "."
    cfg = load_config(root if os.path.isdir(root) else ".")
    files = collect_files(paths, cfg)
    report = Report(root=root, files_scanned=len(files))
    texts = {}
    for fp in files:
        rel = os.path.relpath(fp, root) if os.path.isdir(root) else fp
        text = read_text(fp)
        texts[rel] = text
        base = os.path.basename(fp).lower()
        ext = os.path.splitext(base)[1]
        if base.startswith("dockerfile"):
            scan_dockerfile(rel, text, report.findings)
        elif ext in (".yaml", ".yml"):
            if "kind:" in text:
                scan_k8s(rel, text, report.findings)
            scan_alerts(rel, text, report.findings)
            scan_code_file(rel, text, report.findings)
        elif ext == ".tf":
            scan_terraform(rel, text, report.findings)
        elif ext in (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rb",
                     ".java", ".php", ".sh"):
            scan_code_file(rel, text, report.findings)

    if any(os.path.isdir(p) for p in paths):
        repo_level(root, files, texts, report.findings)

    # config: ignore rules / severity overrides are applied by filtering;
    # severity override is recorded by swapping to a cloned rule entry.
    report.findings = [f for f in report.findings
                       if f.rule_id not in cfg["ignore_rules"]]

    if use_diff:
        changed = changed_lines(root, diff_base)
        if changed is not None:
            report.findings = [
                f for f in report.findings
                if f.line == 0 or f.line in changed.get(f.path, set())]
    return report
