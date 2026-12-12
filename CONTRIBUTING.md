# Contributing to Code-Relay

Code-Relay reviews reliability the way an SRE would. Contributions should
make that review sharper, not noisier.

## Adding a rule

A new rule needs all five:

1. **A real failure mode** — ideally one that has paged someone. Describe it
   in the PR.
2. **An SRE-book chapter** (or SRE Workbook) that explains the principle.
3. **A fix** an engineer can apply in the same PR.
4. **Examples** — a bad snippet that triggers it and a good snippet that
   doesn't, as tests.
5. **Low false positives.** When in doubt, severity `info`, or don't ship it.
   A reviewer that cries wolf gets muted, and then it protects nothing.

Add the rule to `src/code_relay/rules.py`, detection to
`src/code_relay/scanner.py`, tests to `tests/test_code_relay.py`, and
regenerate `docs/SRE-BOOK-MAP.md` if the chapter mapping changes.

## Running tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m code_relay review .          # self-review must PASS
PYTHONPATH=src python3 -m code_relay review examples/bad-service   # must BLOCK
PYTHONPATH=src python3 -m code_relay review examples/good-service  # must PASS 100
```

Zero dependencies, Python 3.9+. Keep it that way for the core: the
deterministic reviewer must run anywhere CI runs, offline.
