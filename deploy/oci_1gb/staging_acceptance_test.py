#!/usr/bin/env python3
"""
VAJRA AI — Reproducible 1 GB RAM / 1/8 OCPU Staging Acceptance & Soak Test Suite

Designed for execution directly on the provisioned Oracle Cloud 1 GB Linux VM
against staging endpoints (NEVER run destructive fault tests against production!).

Captures:
- Backend & Valkey process RSS, system RAM available, swap usage, CPU%, and disk free%
- Product A session bootstrap (/api/reviews/session), ideas, all 3 review styles,
  single & multi-category selection, user notes, and deterministic validation
- Product B public card API & HTML availability, social/WhatsApp/Featured Links,
  vCard field validation, and optional Playwright mobile viewport layout check
- Realistic 1/8 OCPU concurrency bursts (10 and 20 concurrent requests)
- Optional (--run-fault-tests) Valkey fail-closed test & systemd backend restart test
- Controlled 30-minute (configurable) soak test with P50/P95 latency & error summary
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import psutil
except ImportError:  # pragma: no cover
    print("ERROR: psutil is required (run inside /opt/vajra/app/.venv/bin/python).", file=sys.stderr)
    sys.exit(2)


def sample_system_and_processes(backend_proc_name: str = "uvicorn", valkey_proc_name: str = "valkey-server") -> Dict[str, Any]:
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    du = shutil.disk_usage("/")
    cpu_pct = psutil.cpu_percent(interval=0.2)

    backend_rss_mb = []
    valkey_rss_mb = []
    for p in psutil.process_iter(["name", "cmdline", "memory_info"]):
        try:
            name = (p.info.get("name") or "").lower()
            cmd = " ".join(p.info.get("cmdline") or []).lower()
            rss = round(p.info["memory_info"].rss / (1024 * 1024), 2)
            if backend_proc_name in name or "backend.app.main:app" in cmd:
                backend_rss_mb.append(rss)
            elif valkey_proc_name in name or "redis-server" in name:
                valkey_rss_mb.append(rss)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "backend_rss_mb": backend_rss_mb,
        "valkey_rss_mb": valkey_rss_mb,
        "sys_avail_mb": round(vm.available / (1024 * 1024), 2),
        "sys_ram_pct": vm.percent,
        "swap_used_mb": round(sm.used / (1024 * 1024), 2),
        "swap_total_mb": round(sm.total / (1024 * 1024), 2),
        "swap_pct": sm.percent,
        "cpu_pct": cpu_pct,
        "root_disk_used_pct": round((du.used / du.total) * 100.0, 2),
        "root_disk_free_gb": round(du.free / (1024 ** 3), 2),
    }


def http_call(
    url: str,
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 15.0,
) -> Tuple[int, Any, float]:
    t0 = time.monotonic()
    hdrs = dict(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if payload is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
            try:
                return resp.status, json.loads(raw), elapsed_ms
            except json.JSONDecodeError:
                return resp.status, raw, elapsed_ms
    except urllib.error.HTTPError as he:
        raw = he.read().decode("utf-8", errors="replace")
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
        try:
            return he.code, json.loads(raw), elapsed_ms
        except json.JSONDecodeError:
            return he.code, raw, elapsed_ms
    except Exception as exc:
        return 0, {"error": f"{type(exc).__name__}: {exc}"}, round((time.monotonic() - t0) * 1000.0, 2)


def mint_customer_session(api_base: str, business_id: str, origin: str) -> str:
    st, body, _ = http_call(
        f"{api_base}/api/reviews/session",
        payload={"business_id": business_id, "dining_type": "dine_in"},
        headers={"Origin": origin},
    )
    if st != 200 or not isinstance(body, dict) or not body.get("customer_session_token"):
        raise RuntimeError(f"Failed to mint customer session token: HTTP {st} {body}")
    return body["customer_session_token"]


def verify_product_a_functional(api_base: str, business_id: str, origin: str) -> Dict[str, Any]:
    tok = mint_customer_session(api_base, business_id, origin)
    hdrs = {"X-Customer-Session": tok, "Origin": origin}

    # 1. Review Ideas
    st_i, b_i, ms_i = http_call(
        f"{api_base}/api/reviews/ideas",
        payload={
            "business_id": business_id,
            "rating": 5,
            "aspects": ["Breakfast", "Chai & Tea"],
            "language": "english",
            "user_note": "Crisp bun maska and hot tea",
        },
        headers=hdrs,
    )
    assert st_i == 200 and b_i.get("generation_mode") == "dictionary" and len(b_i.get("ideas", [])) == 3, f"Ideas failed: {st_i} {b_i}"

    # 2. All 3 review styles + single & multiple category selections + user notes
    style_results = []
    cases = [
        ("short", "concise", ["Breakfast"], "Fresh poha"),
        ("medium", "natural", ["Breakfast", "Chai & Tea"], "Crisp bun maska and piping hot ginger tea"),
        ("detailed", "expressive", ["Breakfast", "Chai & Tea", "Service"], "Quick friendly staff"),
    ]
    for length, tone, aspects, note in cases:
        st_g, b_g, ms_g = http_call(
            f"{api_base}/api/reviews/generate",
            payload={
                "business_id": business_id,
                "rating": 5,
                "aspects": aspects,
                "language": "english",
                "tone": tone,
                "length": length,
                "user_note": note,
            },
            headers=hdrs,
        )
        assert st_g == 200, f"Generate ({length}/{tone}) failed: {st_g} {b_g}"
        assert b_g.get("generation_mode") == "dictionary"
        assert b_g.get("nlp_validated") is False
        assert b_g.get("validation_mode") == "deterministic_dictionary"
        assert note.split()[0].lower() in (b_g.get("review") or "").lower()
        style_results.append({"style": f"{length}/{tone}", "aspects": len(aspects), "ms": ms_g, "len": len(b_g.get("review", ""))})

    # 3. Deterministic Review Validation
    st_v, b_v, ms_v = http_call(
        f"{api_base}/api/reviews/validate",
        payload={"rating": 5, "review": "Great breakfast and friendly service!"},
        headers=hdrs,
    )
    assert st_v == 200 and b_v.get("nlp_validated") is False and b_v.get("validation_mode") == "deterministic_dictionary"

    return {"ideas_ms": ms_i, "styles": style_results, "validate_ms": ms_v}


def verify_product_b_functional(api_base: str, cards_url: str, business_id: str, check_browser: bool) -> Dict[str, Any]:
    st_api, card, ms_api = http_call(f"{api_base}/api/businesses/{business_id}/card")
    assert st_api == 200 and isinstance(card, dict), f"Card API failed: {st_api} {card}"

    st_html, html_body, ms_html = http_call(f"{cards_url}/b/{business_id}/card")
    assert st_html == 200 and '<div id="root">' in str(html_body), f"Cards SPA HTML failed: {st_html}"

    res: Dict[str, Any] = {
        "api_ms": ms_api,
        "html_ms": ms_html,
        "has_website": bool(card.get("website_url")),
        "has_whatsapp": bool(card.get("whatsapp_url")),
        "has_whatsapp_group": bool(card.get("whatsapp_group_url")),
        "custom_links_count": len(card.get("custom_links") or []),
        "social_present": {k: bool(card.get(f"{k}_url")) for k in ("instagram", "facebook", "youtube")},
    }

    if check_browser:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            res["playwright"] = "skipped_not_installed"
            return res

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            vp_checks = {}
            for vw, vh in [(320, 720), (390, 844), (1280, 800)]:
                ctx = browser.new_context(viewport={"width": vw, "height": vh}, accept_downloads=True)
                page = ctx.new_page()
                page.goto(f"{cards_url}/b/{business_id}/card", wait_until="networkidle", timeout=25000)
                page.wait_for_selector(".vcard-biz-title")
                metrics = page.evaluate("""() => ({
                    overflowX: document.documentElement.scrollWidth > window.innerWidth,
                    footerText: document.querySelector('.vcard-redesign-footer')?.innerText || '',
                    customLinks: Array.from(document.querySelectorAll('.vcard-custom-link-row')).map(a => a.getAttribute('href')),
                })""")
                assert not metrics["overflowX"], f"Overflow on {vw}x{vh}"
                assert "Vajra Tech" in metrics["footerText"]
                if (vw, vh) == (390, 844):
                    with page.expect_download() as dl_info:
                        page.click('button[aria-label="Save contact to phone address book"]')
                    vcf_content = dl_info.value.path().read_text(encoding="utf-8") if dl_info.value.path() else ""
                    metrics["vcard_has_begin"] = "BEGIN:VCARD" in vcf_content
                vp_checks[f"{vw}x{vh}"] = metrics
                ctx.close()
            browser.close()
            res["playwright"] = vp_checks

    return res


def run_concurrency_burst(api_base: str, business_id: str, origin: str, concurrency: int) -> Dict[str, Any]:
    """
    Runs bounded concurrency burst calibrated for 1/8 OCPU staging evaluation.
    Simulates distinct guests by minting per-worker CSTO sessions (matching rate_limiter.py limits:
    10/min per session on /generate, 15/min per session on /ideas, 60/min per IP on /session).
    """
    tokens = [mint_customer_session(api_base, business_id, origin) for _ in range(concurrency)]

    def task(idx: int):
        ep = "/api/reviews/generate" if idx % 2 == 0 else "/api/reviews/ideas"
        return http_call(
            f"{api_base}{ep}",
            payload={
                "business_id": business_id,
                "rating": 5,
                "aspects": ["Breakfast", "Chai & Tea"],
                "language": "english",
                "user_note": f"Burst check {idx}",
            },
            headers={"X-Customer-Session": tokens[idx], "Origin": origin},
            timeout=20.0,
        )

    t0 = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
        results = list(ex.map(task, range(concurrency)))
    wall_ms = round((time.monotonic() - t0) * 1000.0, 2)
    statuses = [r[0] for r in results]
    latencies = [r[2] for r in results]
    return {
        "concurrency": concurrency,
        "wall_ms": wall_ms,
        "status_counts": {str(code): statuses.count(code) for code in sorted(set(statuses))},
        "p50_ms": round(statistics.median(latencies), 2),
        "max_ms": round(max(latencies), 2),
        "telemetry": sample_system_and_processes(),
    }


def run_privileged_fault_and_restart_checks(api_base: str) -> Dict[str, Any]:
    """Tests Valkey unavailable fail-closed gate & systemd restart recovery (requires sudo/root on staging VM)."""
    out: Dict[str, Any] = {}
    subprocess.run(["systemctl", "stop", "vajra-valkey.service"], check=True)
    try:
        # Public card remains readable or auth health reflects Valkey outage; auth login must fail closed
        st_health, _, _ = http_call(f"{api_base}/healthz")
        st_login, body_login, _ = http_call(
            f"{api_base}/api/auth/login",
            payload={"email": "nonexistent@example.com", "password": "wrongpassword123"},
        )
        out["valkey_stopped_healthz"] = st_health
        out["valkey_stopped_login_status"] = st_login
        out["valkey_stopped_login_body"] = body_login
        # Fail-closed rejects login (403/429/503), never returning session cookie
        assert st_login in (403, 429, 503), f"Expected fail-closed login response, got {st_login}"
    finally:
        subprocess.run(["systemctl", "start", "vajra-valkey.service"], check=True)
        time.sleep(2.0)

    # Restart backend service & measure recovery time
    t0 = time.monotonic()
    subprocess.run(["systemctl", "restart", "vajra-backend.service"], check=True)
    recovered = False
    while time.monotonic() - t0 < 25.0:
        st, _, _ = http_call(f"{api_base}/healthz")
        if st == 200:
            recovered = True
            break
        time.sleep(0.5)
    out["backend_restart_recovered"] = recovered
    out["backend_restart_recovery_sec"] = round(time.monotonic() - t0, 2)
    assert recovered, "Backend failed to recover /healthz=200 within 25s after systemctl restart"
    return out


def run_soak_test(
    api_base: str,
    business_id: str,
    origin: str,
    duration_minutes: float,
    interval_seconds: float,
) -> Dict[str, Any]:
    """
    Executes a realistic controlled soak test suitable for 1/8 OCPU:
    - Paces requests steadily (default 1 request every 2.0s; mints fresh CSTO token every 180s).
    - Records system telemetry every 60s, latencies, HTTP status histogram, and max swap/RSS.
    """
    end_time = time.monotonic() + (duration_minutes * 60.0)
    next_telemetry = time.monotonic()
    token_minted_at = 0.0
    tok = ""

    latencies: List[float] = []
    status_counts: Dict[str, int] = {}
    samples: List[Dict[str, Any]] = []

    req_idx = 0
    while time.monotonic() < end_time:
        now = time.monotonic()
        # Rotate session every 30s (within session_bootstrap_ip=60/min & generate_session=10/min)
        if not tok or (now - token_minted_at) >= 30.0:
            tok = mint_customer_session(api_base, business_id, origin)
            token_minted_at = now

        ep = "/api/reviews/generate" if req_idx % 2 == 0 else "/api/reviews/ideas"
        st, _, ms = http_call(
            f"{api_base}{ep}",
            payload={
                "business_id": business_id,
                "rating": 5,
                "aspects": ["Breakfast", "Service"],
                "language": "english",
                "user_note": f"Soak sample {req_idx}",
            },
            headers={"X-Customer-Session": tok, "Origin": origin},
        )
        key = str(st)
        status_counts[key] = status_counts.get(key, 0) + 1
        latencies.append(ms)
        req_idx += 1

        if time.monotonic() >= next_telemetry:
            samples.append(sample_system_and_processes())
            next_telemetry = time.monotonic() + 60.0

        time.sleep(interval_seconds)

    samples.append(sample_system_and_processes())
    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, max(0, int(len(sorted_lat) * 0.95)))
    return {
        "duration_minutes": duration_minutes,
        "total_requests": len(latencies),
        "status_counts": status_counts,
        "p50_ms": round(statistics.median(sorted_lat), 2) if sorted_lat else 0.0,
        "p95_ms": round(sorted_lat[p95_idx], 2) if sorted_lat else 0.0,
        "max_ms": round(max(sorted_lat), 2) if sorted_lat else 0.0,
        "telemetry_samples": samples,
    }


def main():
    parser = argparse.ArgumentParser(description="VAJRA AI 1 GB OCI VM Staging Acceptance & Soak Runner")
    parser.add_argument("--api-base", default="https://reviews-staging.example.com", help="Product A / Backend base URL")
    parser.add_argument("--cards-url", default="https://cards-staging.example.com", help="Product B public frontend base URL")
    parser.add_argument("--business-id", default="default_business", help="Target tenant ID configured for staging")
    parser.add_argument("--duration-minutes", type=float, default=30.0, help="Soak test duration in minutes (default: 30)")
    parser.add_argument("--interval-seconds", type=float, default=2.0, help="Soak pacing interval in seconds (default: 2.0)")
    parser.add_argument("--check-browser", action="store_true", help="Run Playwright viewport & vCard checks on Product B")
    parser.add_argument("--run-fault-tests", action="store_true", help="Run privileged systemctl Valkey fail-closed & backend restart checks")
    parser.add_argument("--out", type=Path, default=Path("/tmp/vajra_staging_acceptance_report.json"), help="Output JSON report path")
    args = parser.parse_args()

    report: Dict[str, Any] = {
        "1_baseline": sample_system_and_processes(),
        "2_product_a_functional": verify_product_a_functional(args.api_base, args.business_id, args.api_base),
        "3_product_b_functional": verify_product_b_functional(args.api_base, args.cards_url, args.business_id, args.check_browser),
        "4_burst_10_concurrent": run_concurrency_burst(args.api_base, args.business_id, args.api_base, 10),
        "5_burst_20_concurrent": run_concurrency_burst(args.api_base, args.business_id, args.api_base, 20),
    }
    if args.run_fault_tests:
        report["6_fault_and_restart"] = run_privileged_fault_and_restart_checks(args.api_base)
    report["7_soak_test"] = run_soak_test(
        args.api_base,
        args.business_id,
        args.api_base,
        args.duration_minutes,
        args.interval_seconds,
    )

    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
