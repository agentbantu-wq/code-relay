"""Code-Relay CLI.

  code-relay review [paths...]     reliability review (default command)
  code-relay review --diff         review only lines changed vs HEAD
  code-relay review --base main    review only lines changed vs a ref
  code-relay review --format markdown   PR-comment-ready review
  code-relay review --ai           add AI SRE prioritization (needs API key)
  code-relay rules                 list every rule + its SRE-book chapter
  code-relay explain <rule-id>     deep-dive one rule
  code-relay init                  write config + GitHub Action into a repo

Exit codes: 0 pass / below --fail-on, 1 verdict at/above --fail-on or
score below --min-score, 2 usage/IO error.
"""

import argparse
import json
import os
import sys

from . import __version__
from .report import render_json, render_markdown, render_sarif, render_text
from .rules import RULES, SEVERITY_ORDER
from .scanner import scan

ACTION_YAML = """\
name: Code-Relay reliability review
on: [pull_request]
permissions:
  contents: read
  pull-requests: write
jobs:
  code-relay:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install Code-Relay
        run: pip install "git+https://github.com/agentbantu-wq/code-relay"
      - name: Reliability review (changed lines)
        run: |
          code-relay review . --base "origin/${{ github.base_ref }}" \\
            --format markdown > code-relay-review.md || true
          cat code-relay-review.md >> "$GITHUB_STEP_SUMMARY"
      - name: Post PR comment
        env:
          GH_TOKEN: ${{ github.token }}
        run: gh pr comment "${{ github.event.pull_request.number }}" \\
          --body-file code-relay-review.md
      - name: Gate on blockers
        run: code-relay review . --base "origin/${{ github.base_ref }}" \\
          --fail-on block
"""

CONFIG_JSON = {
    "ignore_paths": ["examples/", "fixtures/"],
    "ignore_rules": [],
}


def _cmd_review(args):
    paths = args.paths or ["."]
    for p in paths:
        if not os.path.exists(p):
            print(f"code-relay: no such path: {p}", file=sys.stderr)
            return 2
    report = scan(paths, diff_base=args.base,
                  use_diff=bool(args.diff or args.base))
    render = {"text": render_text, "markdown": render_markdown,
              "json": render_json, "sarif": render_sarif}[args.format]
    print(render(report))

    if args.ai:
        from .ai import ai_review
        try:
            narrative = ai_review(report)
            print("\n---\n🤖 AI SRE prioritization\n")
            print(narrative)
        except RuntimeError as exc:
            print(f"\ncode-relay: {exc}", file=sys.stderr)

    if args.min_score is not None and report.score < args.min_score:
        return 1
    if args.fail_on != "never":
        threshold = SEVERITY_ORDER[args.fail_on]
        if any(SEVERITY_ORDER[f.rule.severity] <= threshold
               for f in report.findings):
            return 1
    return 0


def _cmd_rules(_args):
    for rule in sorted(RULES.values(),
                       key=lambda r: (SEVERITY_ORDER[r.severity], r.id)):
        print(f"{rule.severity.upper():6} {rule.id:28} {rule.title}")
        print(f"       └─ SRE: {rule.sre_chapter} · {rule.category}")
    print(f"\n{len(RULES)} rules, each mapped to Google's SRE book.")
    return 0


def _cmd_explain(args):
    rule = RULES.get(args.rule_id)
    if rule is None:
        print(f"code-relay: unknown rule '{args.rule_id}' "
              f"(try: code-relay rules)", file=sys.stderr)
        return 2
    print(f"{rule.id} — {rule.title} [{rule.severity}]")
    print(f"Category: {rule.category}")
    print(f"SRE book: {rule.sre_chapter}\n")
    print(f"Why it pages you:\n  {rule.why}\n")
    print(f"Fix:\n  {rule.fix}")
    return 0


def _cmd_init(args):
    root = args.path
    cfg_path = os.path.join(root, ".code-relay.json")
    if os.path.exists(cfg_path) and not args.force:
        print(f"code-relay: {cfg_path} exists (use --force)", file=sys.stderr)
        return 2
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(CONFIG_JSON, fh, indent=2)
        fh.write("\n")
    wf_dir = os.path.join(root, ".github", "workflows")
    os.makedirs(wf_dir, exist_ok=True)
    wf_path = os.path.join(wf_dir, "code-relay.yml")
    with open(wf_path, "w", encoding="utf-8") as fh:
        fh.write(ACTION_YAML)
    print(f"wrote {cfg_path}")
    print(f"wrote {wf_path}")
    print("Next PR gets a reliability review comment. "
          "Run `code-relay review .` locally anytime.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="code-relay",
        description="Code-Relay: AI SRE reliability review against "
                    "Google's SRE book. CodeRabbit reviews your code; "
                    "Code-Relay reviews whether it will page you at 3am.")
    parser.add_argument("--version", action="version",
                        version=f"code-relay {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_review = sub.add_parser("review", help="run a reliability review")
    p_review.add_argument("paths", nargs="*", help="files/dirs (default: .)")
    p_review.add_argument("--format", default="text",
                          choices=["text", "markdown", "json", "sarif"])
    p_review.add_argument("--diff", action="store_true",
                          help="only findings on lines changed vs HEAD")
    p_review.add_argument("--base", metavar="REF",
                          help="only findings on lines changed vs REF")
    p_review.add_argument("--fail-on", default="block",
                          choices=["block", "review", "info", "never"])
    p_review.add_argument("--min-score", type=int, default=None,
                          help="fail if reliability score is below N")
    p_review.add_argument("--ai", action="store_true",
                          help="add AI SRE prioritization (OpenAI-compatible "
                               "key via CODE_RELAY_AI_API_KEY)")
    p_review.set_defaults(func=_cmd_review)

    p_rules = sub.add_parser("rules", help="list all rules")
    p_rules.set_defaults(func=_cmd_rules)

    p_explain = sub.add_parser("explain", help="explain one rule")
    p_explain.add_argument("rule_id")
    p_explain.set_defaults(func=_cmd_explain)

    p_init = sub.add_parser("init", help="add config + GitHub Action")
    p_init.add_argument("path", nargs="?", default=".")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=_cmd_init)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        # bare `code-relay [paths]` behaves like `code-relay review`
        return _cmd_review(argparse.Namespace(
            paths=[], format="text", diff=False, base=None,
            fail_on="block", min_score=None, ai=False))
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
