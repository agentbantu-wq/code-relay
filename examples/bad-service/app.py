import time

import requests
from flask import Flask, request

app = Flask(__name__)


@app.route("/checkout")
def checkout():
    # No timeout: if payments hangs, every worker hangs with it.
    resp = requests.post("https://payments.internal/charge",
                         json=request.get_json())
    while True:  # retry forever, no backoff, no jitter
        try:
            return resp.json()
        except Exception:
            time.sleep(1)
            resp = requests.post("https://payments.internal/charge",
                                 json=request.get_json())


@app.route("/admin/users")
def users():
    rows = db.execute("SELECT * FROM users").fetchall()
    print("admin login password=" + request.args.get("password", ""))
    try:
        audit(rows)
    except Exception:
        pass
    return {"users": rows}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
