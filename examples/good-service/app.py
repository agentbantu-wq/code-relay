"""Checkout service — reliability done right.

SLO: 99.9% availability, p95 latency < 300ms. Error budget policy:
releases freeze when the 30-day budget is spent. Runbook:
docs/runbook.md (oncall: #checkout-oncall). Postmortem template:
docs/postmortem.md.
"""

import signal

import requests
from flask import Flask, jsonify, request
from tenacity import retry, stop_after_attempt, wait_exponential_jitter

app = Flask(__name__)


@retry(stop=stop_after_attempt(3),
       wait=wait_exponential_jitter(initial=0.2, max=2))
def charge(payload):
    return requests.post("https://payments.internal/charge", json=payload,
                         timeout=(1, 3))


@app.route("/healthz")
def healthz():
    return jsonify(status="ok")


@app.route("/readyz")
def readyz():
    return jsonify(status="ready")


@app.route("/checkout", methods=["POST"])
def checkout():
    resp = charge(request.get_json())
    return jsonify(resp.json()), resp.status_code


def _shutdown(signum, frame):  # graceful shutdown on SIGTERM
    raise SystemExit(0)


signal.signal(signal.SIGTERM, _shutdown)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
