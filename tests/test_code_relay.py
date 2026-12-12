import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from code_relay.cli import main
from code_relay.report import render_json, render_markdown, render_sarif, render_text
from code_relay.rules import RULES
from code_relay.scanner import scan

ROOT = os.path.join(os.path.dirname(__file__), "..")
BAD = os.path.join(ROOT, "examples", "bad-service")
GOOD = os.path.join(ROOT, "examples", "good-service")


def ids(report):
    return {f.rule_id for f in report.findings}


class TestBadService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = scan([BAD])
        cls.ids = ids(cls.report)

    def test_verdict_block_and_low_score(self):
        self.assertEqual(self.report.verdict, "BLOCK")
        self.assertLess(self.report.score, 55)
        self.assertEqual(self.report.grade, "F")

    def test_code_rules_fire(self):
        for rule in ("no-http-timeout", "unbounded-retry", "retry-no-backoff",
                     "swallowed-exception", "secret-in-log", "select-star",
                     "blocking-sleep"):
            self.assertIn(rule, self.ids, rule)

    def test_k8s_rules_fire(self):
        for rule in ("k8s-single-replica", "k8s-no-resource-limits",
                     "k8s-no-liveness-probe", "k8s-no-readiness-probe",
                     "k8s-latest-tag", "k8s-privileged",
                     "k8s-plain-secret-env", "k8s-recreate-strategy",
                     "k8s-no-pdb", "k8s-no-hpa"):
            self.assertIn(rule, self.ids, rule)

    def test_docker_and_tf_rules_fire(self):
        for rule in ("docker-unpinned-base", "docker-root-user",
                     "docker-no-healthcheck", "tf-public-ingress",
                     "tf-public-database", "tf-unencrypted",
                     "tf-no-deletion-protection"):
            self.assertIn(rule, self.ids, rule)

    def test_repo_level_rules_fire(self):
        for rule in ("no-health-endpoint", "no-slo", "no-runbook",
                     "no-alerts", "no-tests", "no-postmortem-template"):
            self.assertIn(rule, self.ids, rule)


class TestGoodService(unittest.TestCase):
    def test_passes_clean(self):
        report = scan([GOOD])
        self.assertEqual(report.verdict, "PASS", render_text(report))
        self.assertEqual(report.findings, [], render_text(report))
        self.assertEqual(report.score, 100)
        self.assertEqual(report.grade, "A")


class TestRuleCatalog(unittest.TestCase):
    def test_every_rule_maps_to_sre_book(self):
        self.assertGreaterEqual(len(RULES), 30)
        for rule in RULES.values():
            self.assertTrue(rule.sre_chapter, rule.id)
            self.assertTrue(rule.why, rule.id)
            self.assertTrue(rule.fix, rule.id)
            self.assertIn(rule.severity, ("block", "review", "info"))


class TestReports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = scan([BAD])

    def test_markdown_pr_comment(self):
        md = render_markdown(self.report)
        self.assertIn("Code-Relay", md)
        self.assertIn("Reliability score", md)
        self.assertIn("no-http-timeout", md)
        self.assertIn("Addressing Cascading Failures", md)

    def test_json_round_trip(self):
        doc = json.loads(render_json(self.report))
        self.assertEqual(doc["verdict"], "BLOCK")
        self.assertTrue(doc["findings"])
        self.assertIn("sre_chapter", doc["findings"][0])

    def test_sarif_shape(self):
        doc = json.loads(render_sarif(self.report))
        run = doc["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "Code-Relay")
        self.assertTrue(run["results"])

    def test_text_report(self):
        text = render_text(self.report)
        self.assertIn("BLOCK", text)
        self.assertIn("Score:", text)


class TestSuppressionAndConfig(unittest.TestCase):
    def _scan_snippet(self, code, name="app.py", config=None):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, name), "w") as fh:
                fh.write(code)
            if config:
                with open(os.path.join(td, ".code-relay.json"), "w") as fh:
                    json.dump(config, fh)
            return scan([os.path.join(td, name)])

    def test_inline_ignore(self):
        report = self._scan_snippet(
            "import requests\n"
            "requests.get('https://x')  # code-relay:ignore no-http-timeout\n")
        self.assertNotIn("no-http-timeout", ids(report))

    def test_timeout_present_is_clean(self):
        report = self._scan_snippet(
            "import requests\nrequests.get('https://x', timeout=3)\n")
        self.assertNotIn("no-http-timeout", ids(report))

    def test_multiline_timeout_is_clean(self):
        report = self._scan_snippet(
            "import requests\nrequests.post(\n    'https://x',\n"
            "    json={}, timeout=(1, 3))\n")
        self.assertNotIn("no-http-timeout", ids(report))

    def test_js_fetch_without_signal(self):
        report = self._scan_snippet("await fetch('https://x');\n", "app.js")
        self.assertIn("no-http-timeout", ids(report))

    def test_js_fetch_with_signal_is_clean(self):
        report = self._scan_snippet(
            "await fetch('https://x', {signal: AbortSignal.timeout(3000)});\n",
            "app.js")
        self.assertNotIn("no-http-timeout", ids(report))

    def test_config_ignore_rules(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "app.py"), "w") as fh:
                fh.write("import requests\nrequests.get('https://x')\n")
            with open(os.path.join(td, ".code-relay.json"), "w") as fh:
                json.dump({"ignore_rules": ["no-http-timeout"]}, fh)
            report = scan([td])
            self.assertNotIn("no-http-timeout", ids(report))


class TestCli(unittest.TestCase):
    def test_review_exit_code_block(self):
        self.assertEqual(main(["review", BAD, "--fail-on", "block"]), 1)

    def test_review_exit_code_good(self):
        self.assertEqual(main(["review", GOOD]), 0)

    def test_min_score_gate(self):
        self.assertEqual(
            main(["review", GOOD, "--min-score", "101"]), 1)

    def test_explain_known_and_unknown(self):
        self.assertEqual(main(["explain", "no-slo"]), 0)
        self.assertEqual(main(["explain", "nope"]), 2)

    def test_rules_command(self):
        self.assertEqual(main(["rules"]), 0)

    def test_init_writes_config_and_action(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(main(["init", td]), 0)
            self.assertTrue(os.path.exists(os.path.join(td, ".code-relay.json")))
            self.assertTrue(os.path.exists(
                os.path.join(td, ".github", "workflows", "code-relay.yml")))


if __name__ == "__main__":
    unittest.main()
