#!/usr/bin/env python3
"""200 egyidejű vendéget szimuláló terhelésteszt gyenge térerő / esküvői terem ellenőrzéséhez."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import http.cookiejar
import re
import statistics
import time
import urllib.parse
import urllib.request
from uuid import uuid4

CSRF_RE = re.compile(r'name="_csrf"\s+value="([^"]+)"')
PRED_RE = re.compile(r'name="prediction_id"\s+value="([^"]+)"')
OUT_RE = re.compile(r'name="outcome_id"\s+value="([^"]+)"')


def simulate_guest(base_url: str, slug: str, idx: int) -> tuple[bool, float, str]:
    t0 = time.perf_counter()
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    event_url = f"{base_url.rstrip('/')}/e/{slug}"

    try:
        html = opener.open(event_url, timeout=15).read().decode("utf-8", "ignore")
        csrf_m = CSRF_RE.search(html)
        if not csrf_m:
            return False, time.perf_counter() - t0, "missing_csrf_on_join"

        join_data = urllib.parse.urlencode(
            {
                "_csrf": csrf_m.group(1),
                "action": "join",
                "display_name": f"LoadTest {idx}-{uuid4().hex[:4]}",
            }
        ).encode()
        feed_html = opener.open(urllib.request.Request(event_url, data=join_data), timeout=15).read().decode("utf-8", "ignore")

        csrf2 = CSRF_RE.search(feed_html)
        pred = PRED_RE.search(feed_html)
        out = OUT_RE.search(feed_html)
        if csrf2 and pred and out:
            pick_data = urllib.parse.urlencode(
                {
                    "_csrf": csrf2.group(1),
                    "prediction_id": pred.group(1),
                    "outcome_id": out.group(1),
                    "stake": "50",
                    "client_request_id": str(uuid4()),
                }
            ).encode()
            opener.open(urllib.request.Request(f"{event_url}/tipp", data=pick_data), timeout=15).read()

        opener.open(f"{event_url}/ranglista", timeout=15).read()
        return True, time.perf_counter() - t0, "ok"
    except Exception as exc:
        return False, time.perf_counter() - t0, str(exc)


def main():
    parser = argparse.ArgumentParser(description="Esküvői tippjáték terhelésteszt (200 párhuzamos vendég)")
    parser.add_argument("--base-url", default="http://127.0.0.1:8020")
    parser.add_argument("--slug", default="demo-eskuvo")
    parser.add_argument("--guests", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=40)
    args = parser.parse_args()

    print(f"Indítás: {args.guests} vendég ({args.concurrency} párhuzamos szál) -> {args.base_url}/e/{args.slug}")
    t_start = time.perf_counter()
    latencies: list[float] = []
    errors: list[str] = []

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futs = [pool.submit(simulate_guest, args.base_url, args.slug, i) for i in range(1, args.guests + 1)]
        for f in as_completed(futs):
            ok, elapsed, msg = f.result()
            latencies.append(elapsed)
            if not ok:
                errors.append(msg)

    total_time = time.perf_counter() - t_start
    latencies.sort()
    p50 = statistics.median(latencies)
    p95 = latencies[int(len(latencies) * 0.95) - 1]
    print(f"Kész {total_time:.2f}s alatt | Sikeres: {args.guests - len(errors)}/{args.guests} | p50: {p50:.2f}s | p95: {p95:.2f}s")
    if errors:
        print("Hibaminták:", errors[:5])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
