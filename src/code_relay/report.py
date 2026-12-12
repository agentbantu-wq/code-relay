"""Report renderers: terminal text, PR-comment Markdown, JSON, SARIF."""

import json
from collections import defaultdict

ICON = {"block": "🔴", "review": "🟠", "info": "🔵"}


def render_text(report):
    c = report.counts()
    lines = [
        f"Code-Relay reliability review — {report.root}",
        f"Score: {report.score}/100 ({report.grade})   Verdict: {report.verdict}"
        f"   🔴 {c['block']} block · 🟠 {c['review']} review · 🔵 {c['info']} info"
        f"   ({report.files_scanned} files)",
        "",
    ]
    if not report.findings:
        lines.append("No reliability findings. Ship it — and keep the error "
                     "budget green. ✅")
        return "\n".join(lines)
    for f in report.sorted_findings():
        r = f.rule
        loc = f"{f.path}:{f.line}" if f.line else f"{f.path} (repo)"
        lines.append(f"{ICON[r.severity]} {r.severity.upper():6} {loc}  [{r.id}] {r.title}")
        if f.evidence:
            lines.append(f"         {f.evidence.strip()[:120]}")
        lines.append(f"         SRE: {r.sre_chapter} — {r.fix}")
    lines.append("")
    lines.append("Suppress a line with:  code-relay:ignore <rule-id>")
    return "\n".join(lines)


def render_markdown(report):
    """PR-comment-ready review, CodeRabbit-style but for reliability."""
    c = report.counts()
    verdict_icon = {"BLOCK": "🔴", "REVIEW": "🟠", "PASS": "🟢"}[report.verdict]
    out = [
        "## 🚨 Code-Relay — AI SRE reliability review",
        "",
        f"**Reliability score: {report.score}/100 ({report.grade})** · "
        f"Verdict: {verdict_icon} **{report.verdict}** · "
        f"🔴 {c['block']} block · 🟠 {c['review']} review · 🔵 {c['info']} info · "
        f"{report.files_scanned} files scanned",
        "",
        "_Reviewed against Google's SRE book: SLOs & error budgets, cascading "
        "failures, symptom-based alerting, capacity, release engineering._",
        "",
    ]
    if not report.findings:
        out.append("No reliability findings. This change respects the error "
                   "budget. ✅")
        return "\n".join(out)

    by_cat = defaultdict(list)
    for f in report.sorted_findings():
        by_cat[f.rule.category].append(f)
    for cat in sorted(by_cat, key=lambda k: min(
            {"block": 0, "review": 1, "info": 2}[f.rule.severity]
            for f in by_cat[k])):
        out.append(f"### {cat}")
        out.append("")
        out.append("| | Finding | Location | SRE principle |")
        out.append("|---|---|---|---|")
        for f in by_cat[cat]:
            r = f.rule
            loc = f"`{f.path}:{f.line}`" if f.line else "`repo`"
            out.append(f"| {ICON[r.severity]} | **{r.title}** (`{r.id}`) "
                       f"| {loc} | {r.sre_chapter} |")
        out.append("")
        for f in by_cat[cat]:
            r = f.rule
            loc = f"{f.path}:{f.line}" if f.line else "repo"
            out.append(f"<details><summary>{ICON[r.severity]} {r.title} — "
                       f"<code>{loc}</code></summary>")
            out.append("")
            if f.evidence:
                out.append(f"```\n{f.evidence.strip()[:200]}\n```")
            out.append(f"**Why it pages you:** {r.why}")
            out.append("")
            out.append(f"**Fix:** {r.fix}")
            out.append("")
            out.append("</details>")
            out.append("")
    out.append("---")
    out.append("_Suppress with `code-relay:ignore <rule-id>` · "
               "[Code-Relay](https://github.com/agentbantu-wq/code-relay) — "
               "CodeRabbit reviews your code. Code-Relay reviews whether it "
               "will page you at 3am._")
    return "\n".join(out)


def render_json(report):
    return json.dumps(report.to_dict(), indent=2)


def render_sarif(report):
    rules, seen = [], set()
    results = []
    level = {"block": "error", "review": "warning", "info": "note"}
    for f in report.sorted_findings():
        r = f.rule
        if r.id not in seen:
            seen.add(r.id)
            rules.append({
                "id": r.id, "name": r.id,
                "shortDescription": {"text": r.title},
                "fullDescription": {"text": r.why},
                "help": {"text": r.fix},
                "properties": {"sre_chapter": r.sre_chapter,
                               "category": r.category},
            })
        results.append({
            "ruleId": r.id, "level": level[r.severity],
            "message": {"text": f"{r.title}. {r.fix}"},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": f.path},
                    "region": {"startLine": max(f.line, 1)},
                }}],
        })
    doc = {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [{
            "tool": {"driver": {"name": "Code-Relay",
                                "informationUri":
                                    "https://github.com/agentbantu-wq/code-relay",
                                "rules": rules}},
            "results": results,
        }],
    }
    return json.dumps(doc, indent=2)
