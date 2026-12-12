"""Verify a local or production RunwayAI deployment (Vercel + Supabase + Inference).

Uses Python stdlib only so it runs without extra package installs.

Examples:
    python scripts/verify_deployment.py --backend-url https://runwayai.vercel.app
    python scripts/verify_deployment.py --backend-url http://127.0.0.1:8000 --inference-url http://127.0.0.1:8001 --inference-key "$env:INFERENCE_API_KEY"
    python scripts/verify_deployment.py --check-supabase --backend-url https://runwayai.vercel.app
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EXPECTED_TABLES = [
    "profiles",
    "airports",
    "runways",
    "inspections",
    "inspection_images",
    "defects",
    "inspection_comparisons",
    "reports",
    "severity_criteria",
]

EXPECTED_BUCKETS = [
    "inspection-originals",
    "inspection-annotated",
    "inspection-reports",
]


def _http_json(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 10.0,
) -> Tuple[int, Any]:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(body)
            except json.JSONDecodeError:
                return resp.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body
    except urllib.error.URLError as exc:
        return 0, str(exc.reason)


def _http_status(url: str, *, timeout: float = 10.0) -> Tuple[int, str]:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except urllib.error.URLError as exc:
        return 0, str(exc.reason)


def check_backend(base_url: str, *, expect_yolo: bool = False) -> List[str]:
    failures: List[str] = []
    root = base_url.rstrip("/")

    status, ctype = _http_status(root)
    if status == 200:
        print(f"[PASS] Frontend / root reachable ({root}, content-type={ctype or 'unknown'})")
    else:
        print(f"[WARN] Root {root} returned status={status} (ok if checking standalone backend)")

    health_url = f"{root}/api/v1/health?deep=true"
    code, payload = _http_json(health_url)
    if code != 200 or not isinstance(payload, dict):
        failures.append(f"Backend health check failed at {health_url} (status={code}, body={payload})")
        print(f"[FAIL] {failures[-1]}")
        return failures

    print(
        "[PASS] Backend /api/v1/health?deep=true ok | "
        f"env={payload.get('environment')} | "
        f"supabase_configured={payload.get('supabase_configured')} | "
        f"ai_mode={payload.get('ai_inference_mode')} | "
        f"inference_reachable={payload.get('inference_reachable')}"
    )

    if not payload.get("supabase_configured"):
        failures.append("Backend reports supabase_configured=false")
        print(f"[FAIL] {failures[-1]}")

    if expect_yolo:
        if payload.get("ai_inference_mode") != "yolo":
            failures.append(f"Expected ai_inference_mode='yolo', got {payload.get('ai_inference_mode')!r}")
            print(f"[FAIL] {failures[-1]}")
        if not payload.get("inference_reachable"):
            failures.append("Inference service is not reachable from backend")
            print(f"[FAIL] {failures[-1]}")
        if payload.get("inference_service_mode") != "yolo":
            failures.append(
                f"Expected inference_service_mode='yolo', got {payload.get('inference_service_mode')!r}"
            )
            print(f"[FAIL] {failures[-1]}")

    return failures


def check_inference(
    base_url: str,
    *,
    api_key: Optional[str] = None,
    expect_yolo: bool = False,
) -> List[str]:
    failures: List[str] = []
    root = base_url.rstrip("/")

    code, payload = _http_json(f"{root}/health")
    if code != 200 or not isinstance(payload, dict):
        failures.append(f"Inference /health failed at {root}/health (status={code}, body={payload})")
        print(f"[FAIL] {failures[-1]}")
        return failures

    print(
        "[PASS] Inference /health ok | "
        f"mode={payload.get('inference_mode')} | "
        f"model_version={payload.get('model_version')} | "
        f"demo={payload.get('demo')}"
    )
    if expect_yolo and payload.get("inference_mode") != "yolo":
        failures.append(f"Inference service is running in {payload.get('inference_mode')!r} mode, not 'yolo'")
        print(f"[FAIL] {failures[-1]}")

    if api_key:
        m_code, m_payload = _http_json(f"{root}/v1/model", headers={"X-API-Key": api_key})
        if m_code != 200 or not isinstance(m_payload, dict):
            failures.append(f"Inference /v1/model auth check failed (status={m_code})")
            print(f"[FAIL] {failures[-1]}")
        else:
            print(
                "[PASS] Inference /v1/model authenticated | "
                f"classes={m_payload.get('classes')} | warnings={m_payload.get('warnings')}"
            )
    return failures


def check_supabase(supabase_url: str, service_role_key: str) -> List[str]:
    failures: List[str] = []
    root = supabase_url.rstrip("/")
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }

    for table in EXPECTED_TABLES:
        code, payload = _http_json(f"{root}/rest/v1/{table}?select=*&limit=1", headers=headers)
        if code == 200:
            print(f"[PASS] Supabase table '{table}' present")
        else:
            failures.append(f"Supabase table '{table}' check failed (status={code}, detail={payload})")
            print(f"[FAIL] {failures[-1]}")

    b_code, b_payload = _http_json(f"{root}/storage/v1/bucket", headers=headers)
    if b_code != 200 or not isinstance(b_payload, list):
        failures.append(f"Supabase storage buckets check failed (status={b_code})")
        print(f"[FAIL] {failures[-1]}")
        return failures

    by_id = {b.get("id") or b.get("name"): b for b in b_payload if isinstance(b, dict)}
    for bucket in EXPECTED_BUCKETS:
        info = by_id.get(bucket)
        if not info:
            failures.append(f"Supabase private bucket '{bucket}' missing")
            print(f"[FAIL] {failures[-1]}")
        elif info.get("public"):
            failures.append(f"Supabase bucket '{bucket}' MUST be private (public=true found)")
            print(f"[FAIL] {failures[-1]}")
        else:
            print(f"[PASS] Supabase private bucket '{bucket}' present (public=false)")

    return failures


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a RunwayAI deployment.")
    parser.add_argument("--backend-url", default="", help="Vercel or local backend base URL")
    parser.add_argument("--inference-url", default="", help="Independent inference service base URL")
    parser.add_argument(
        "--inference-key",
        default=os.getenv("AI_INFERENCE_API_KEY") or os.getenv("INFERENCE_API_KEY") or "",
        help="Shared inference API key for /v1/model check",
    )
    parser.add_argument(
        "--check-supabase",
        action="store_true",
        help="Verify all 9 tables and 3 private storage buckets via SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY",
    )
    parser.add_argument("--supabase-url", default=os.getenv("SUPABASE_URL", ""))
    parser.add_argument("--supabase-service-key", default=os.getenv("SUPABASE_SERVICE_ROLE_KEY", ""))
    parser.add_argument(
        "--expect-yolo",
        action="store_true",
        help="Fail unless backend and inference service are live in 'yolo' mode",
    )
    args = parser.parse_args(argv)

    if not args.backend_url and not args.inference_url and not args.check_supabase:
        parser.print_help()
        return 2

    failures: List[str] = []
    if args.backend_url:
        failures.extend(check_backend(args.backend_url, expect_yolo=args.expect_yolo))
    if args.inference_url:
        failures.extend(
            check_inference(
                args.inference_url,
                api_key=args.inference_key or None,
                expect_yolo=args.expect_yolo,
            )
        )
    if args.check_supabase:
        if not args.supabase_url or not args.supabase_service_key:
            failures.append(
                "--check-supabase requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY "
                "(or --supabase-url / --supabase-service-key)"
            )
            print(f"[FAIL] {failures[-1]}")
        else:
            failures.extend(check_supabase(args.supabase_url, args.supabase_service_key))

    if failures:
        print(f"\nDeployment verification FAILED ({len(failures)} issue(s)).")
        return 1
    print("\nAll deployment verification checks PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
