"""Optional AI SRE narration layer.

The deterministic rule engine is the reviewer of record — it never invents
findings. With --ai, an OpenAI-compatible model acts as the staff SRE on
top: it prioritizes the verified findings, sequences the fixes, and drafts
patch sketches. No key = no network, ever. Code never leaves the machine
unless you explicitly pass --ai.
"""

import json
import os
import urllib.error
import urllib.request

SYSTEM = (
    "You are a staff Site Reliability Engineer reviewing a change against "
    "Google's SRE book. You are given VERIFIED findings from a deterministic "
    "scanner. Do not invent new findings, files, or line numbers. Prioritize "
    "by user impact and error-budget risk, sequence the fixes into a short "
    "plan, and sketch concrete patches for the top items. Be terse and "
    "specific. Call out what can safely wait."
)


def ai_review(report):
    """Return AI narrative string, or raise RuntimeError with a clear cause."""
    key = (os.environ.get("CODE_RELAY_AI_API_KEY")
           or os.environ.get("OPENAI_API_KEY"))
    if not key:
        raise RuntimeError(
            "--ai needs CODE_RELAY_AI_API_KEY (or OPENAI_API_KEY). "
            "The deterministic review above is complete without it.")
    base = os.environ.get("CODE_RELAY_AI_BASE_URL",
                          "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("CODE_RELAY_AI_MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content":
                "Reliability review findings (JSON):\n"
                + json.dumps(report.to_dict(), indent=2)[:24000]},
        ],
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"AI endpoint returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"AI endpoint unreachable: {exc}") from exc
    try:
        return doc["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("AI endpoint returned an unexpected response") from exc
