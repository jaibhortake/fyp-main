from app.rate_limit import SlidingWindowLimiter, login_limiter


def test_sliding_window_limiter_blocks_after_threshold():
    limiter = SlidingWindowLimiter(max_attempts=3, window_seconds=60)
    key = "alice:127.0.0.1"
    assert not limiter.is_blocked(key)
    for _ in range(3):
        limiter.hit(key)
    assert limiter.is_blocked(key)
    limiter.reset(key)
    assert not limiter.is_blocked(key)


def test_login_endpoint_locks_out_after_repeated_bad_passwords(client, auth_headers):
    login_limiter._hits.clear()  # tests run in-process; start each test clean
    for _ in range(5):
        r = client.post("/api/auth/token", data={"username": "pilot", "password": "wrong"})
        assert r.status_code == 401

    r = client.post("/api/auth/token", data={"username": "pilot", "password": "wrong"})
    assert r.status_code == 429
    assert "Retry-After" in r.headers

    # A correct password is also blocked while the window is active —
    # this is deliberate: it stops an attacker from using the real password
    # as a probe once the account is already under attack.
    r = client.post("/api/auth/token", data={"username": "pilot", "password": "s3cret-pass"})
    assert r.status_code == 429

    login_limiter._hits.clear()
    r = client.post("/api/auth/token", data={"username": "pilot", "password": "s3cret-pass"})
    assert r.status_code == 200
