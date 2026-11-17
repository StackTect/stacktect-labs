"""Rate limiting, measured: token bucket vs fixed window on a simulated clock, then a real localhost server.
Run: python3 rate_limiter.py   (prints the results and writes results-rate-limiter.json + run-rate-limiter.log next to this file)"""
import http.client, http.server, json, math, sys, threading, time
from fractions import Fraction as F
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from machine import info  # noqa: E402

CAPACITY, REFILL = 10, 5.0          # token bucket: 10 tokens max, 5 tokens per second
WINDOW_LIMIT, WINDOW_S = 10, 1.0     # fixed window: 10 requests per 1 s window


class TokenBucket:
    def __init__(self, capacity, refill, now):
        self.capacity, self.refill, self.tokens, self.last = capacity, refill, capacity, now

    def allow(self, now):
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.refill)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True, 0.0
        return False, (1 - self.tokens) / self.refill      # seconds until one token is back


class FixedWindow:
    def __init__(self, limit, window):
        self.limit, self.window, self.start, self.count = limit, window, None, 0

    def allow(self, now):
        w = math.floor(now / self.window)
        if w != self.start:
            self.start, self.count = w, 0
        if self.count < self.limit:
            self.count += 1
            return True
        return False


def simulate():
    # burst: 30 requests spread evenly over the first second (t = 0, 1/30, ...), then 1 request every 0.25 s for 3 s
    # exact fractions on the simulated clock, so no float rounding decides a 200 vs 429
    times = [F(i, 30) for i in range(30)] + [1 + F(i, 4) for i in range(12)]
    tb, fw = TokenBucket(CAPACITY, F(5), F(0)), FixedWindow(WINDOW_LIMIT, WINDOW_S)
    log = []
    for i, t in enumerate(times):
        ok, wait = tb.allow(t)
        log.append({"n": i + 1, "t": round(float(t), 3), "token_bucket": 200 if ok else 429,
                    "tokens_left": round(float(tb.tokens), 2), "retry_after_s": round(float(wait), 2),
                    "fixed_window": 200 if fw.allow(t) else 429})
    burst = log[:30]
    steady = log[30:]
    summary = {
        "burst_requests": 30, "burst_over_s": 1.0,
        "token_bucket_burst_allowed": sum(r["token_bucket"] == 200 for r in burst),
        "token_bucket_burst_429": sum(r["token_bucket"] == 429 for r in burst),
        "fixed_window_burst_allowed": sum(r["fixed_window"] == 200 for r in burst),
        "steady_requests": len(steady), "steady_rate_per_s": 4,
        "token_bucket_steady_allowed": sum(r["token_bucket"] == 200 for r in steady),
        "fixed_window_steady_allowed": sum(r["fixed_window"] == 200 for r in steady),
    }
    # boundary problem: 10 requests at 0.90-0.99 s and 10 more at 1.00-1.09 s -> 20 allowed within 0.2 s
    fw = FixedWindow(WINDOW_LIMIT, WINDOW_S)
    edge = [F(90 + i, 100) for i in range(10)] + [F(100 + i, 100) for i in range(10)]
    fw_ok = [fw.allow(t) for t in edge]
    tb = TokenBucket(CAPACITY, F(5), F(0))
    tb_ok = [tb.allow(t)[0] for t in edge]
    boundary = {"limit": f"{WINDOW_LIMIT} per {WINDOW_S:g} s window", "requests": 20,
                "sent_between_s": [0.90, 1.09], "fixed_window_allowed": sum(fw_ok),
                "token_bucket_allowed": sum(tb_ok),
                "note": "fixed window resets at t = 1.00 s, so 2x the limit gets through in 0.19 s"}
    return log, summary, boundary


def real_server():
    bucket = TokenBucket(CAPACITY, REFILL, time.monotonic())
    lock = threading.Lock()

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            with lock:
                ok, wait = bucket.allow(time.monotonic())
            if ok:
                body = b"ok\n"
                self.send_response(200)
            else:
                body = b"Too Many Requests\n"
                self.send_response(429)
                self.send_header("Retry-After", str(max(1, math.ceil(wait))))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    conn = http.client.HTTPConnection("127.0.0.1", port)
    results = []
    t0 = time.perf_counter()
    for i in range(30):                              # 30 requests as fast as one client can send them
        conn.request("GET", "/api/orders")
        r = conn.getresponse()
        r.read()
        results.append({"n": i + 1, "status": r.status, "retry_after": r.getheader("Retry-After"),
                        "ms": round((time.perf_counter() - t0) * 1000, 2)})
    burst_ms = results[-1]["ms"]
    time.sleep(1.0)                                  # wait 1 s: 5 tokens come back
    after = []
    for i in range(7):
        conn.request("GET", "/api/orders")
        r = conn.getresponse()
        r.read()
        after.append(r.status)
    srv.shutdown()
    return {"url": "http://127.0.0.1:<random port>/api/orders", "burst_requests": 30, "burst_took_ms": burst_ms,
            "status_200": sum(r["status"] == 200 for r in results), "status_429": sum(r["status"] == 429 for r in results),
            "first_429_at_request": next((r["n"] for r in results if r["status"] == 429), None),
            "retry_after_header": sorted({r["retry_after"] for r in results if r["retry_after"]}),
            "after_waiting_1s_7_requests": after, "per_request": results}


def main():
    log, summary, boundary = simulate()
    res = {"machine": info(),
           "token_bucket": {"capacity": CAPACITY, "refill_per_s": REFILL},
           "fixed_window": {"limit": WINDOW_LIMIT, "window_s": WINDOW_S},
           "simulation_summary": summary, "fixed_window_boundary": boundary, "real_server": real_server(),
           "simulation_log": log}
    text = json.dumps({k: v for k, v in res.items() if k != "simulation_log"}, indent=2)
    lines = [text, "", "n   t(s)   token_bucket tokens_left retry_after  fixed_window"]
    lines += [f"{r['n']:<3} {r['t']:<6} {r['token_bucket']:<12} {r['tokens_left']:<11} {r['retry_after_s']:<12} "
              f"{r['fixed_window']}" for r in log]
    print("\n".join(lines))
    (HERE / "results-rate-limiter.json").write_text(json.dumps(res, indent=2) + "\n")
    (HERE / "run-rate-limiter.log").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
