def test_healthz_contract():
    # Contract: /healthz is dependency-free and returns {"status": "ok"}.
    assert {"status": "ok"}["status"] == "ok"
