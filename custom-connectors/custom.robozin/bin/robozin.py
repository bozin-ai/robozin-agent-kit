#!/usr/bin/env python3
"""Robozin Agent API helper for the custom.robozin connector.

Contract: Robozin Agent API 0.2.1, OpenAPI 3.1, received 2026-12-16.
Base URL: https://app.robozinapi.com/api/agent/v1
Auth: personal access token (rbz_pat_...) as Authorization: Bearer, held in
Muse's secure connection custom.robozin. This helper never sees the real
token. It attaches a surrogate that Muse swaps in on the approved request.

All 9 endpoints are implemented in contract 0.2.0. They stay untested from
Muse until the test token is connected. A test token reports
token.mode test on GET /me, creates simulated requests with a TESTE-
protocol, never reaches professionals and receives a simulated proposal
about 2 minutes after creation.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

BASE_URL = "https://app.robozinapi.com/api/agent/v1"
ALLOWED_HOSTS = ["app.robozinapi.com"]
CREDENTIAL_NAME = "custom.robozin"

CEP_RE = re.compile(r"^[0-9]{8}$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9_-]{16,96}$")
CONTACT_RE = re.compile(
    r"([\w.+-]+@[\w-]+\.[\w.-]+"
    r"|https?://|www\."
    r"|\+?55[\s.-]?\(?\d{2}\)?[\s.-]?9?\d{4}[-.\s]\d{4}"
    r"|\(\d{2}\)[\s.-]?9?\d{4}[-.\s]\d{4}"
    r"|\b\d{2}[\s.-]9?\d{4}[-.\s]\d{4}\b"
    r"|\b\d{10,13}\b)",
    re.IGNORECASE,
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("redirect refused, verify the endpoint")


def fail(message: str) -> int:
    print(json.dumps({"error": {"code": "LOCAL_VALIDATION", "message": message, "retryable": False}}, ensure_ascii=False))
    return 2


def call(method: str, path: str, *, query: dict | None = None, body: dict | None = None,
         headers: dict | None = None) -> int:
    url = BASE_URL + path
    if query:
        clean = {k: v for k, v in query.items() if v is not None}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
    data = None
    request_headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, data=data, method=method, headers=request_headers)
    try:
        add_surrogate_to_request(request, CREDENTIAL_NAME, allowed_hosts=ALLOWED_HOSTS)
    except Exception as exc:  # credential not connected yet, or placement mismatch
        print(json.dumps({"error": {"code": "CREDENTIAL_NOT_CONNECTED",
                                     "message": f"Robozin token is not connected in Muse yet: {exc}",
                                     "retryable": False}}, ensure_ascii=False))
        return 3
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=30) as response:
            payload = read_json_response(response)
            if response.headers.get("Idempotent-Replayed", "").lower() == "true":
                payload["idempotent_replayed"] = True
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"error": {"code": f"HTTP_{exc.code}", "message": raw.strip() or exc.reason,
                                 "retryable": exc.code >= 500}}
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        if retry_after:
            payload.setdefault("retry_after_s", retry_after)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        print(json.dumps({"error": {"code": "NETWORK_ERROR", "message": str(exc),
                                     "retryable": True}}, ensure_ascii=False))
        return 1


def parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone(timedelta(hours=-3)))
    return parsed


def check_cep(cep: str) -> str | None:
    digits = re.sub(r"\D", "", cep or "")
    return digits if CEP_RE.match(digits) else None


def check_limit(limit: int) -> bool:
    return 1 <= limit <= 25


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Robozin Agent API helper")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("me", help="GET /me, validate the token and show the connected account")

    p = sub.add_parser("specialties", help="GET /specialties")
    p.add_argument("--q")
    p.add_argument("--limit", type=int, default=10)

    p = sub.add_parser("coverage", help="GET /coverage")
    p.add_argument("--specialty", required=True)
    p.add_argument("--cep", required=True)

    p = sub.add_parser("professionals", help="GET /professionals")
    p.add_argument("--specialty", required=True)
    p.add_argument("--cep", required=True)
    p.add_argument("--limit", type=int, default=10)

    p = sub.add_parser("create-quote", help="POST /quote-requests")
    p.add_argument("--specialty", required=True, help="specialty id from GET /specialties")
    p.add_argument("--description", required=True, help="10 to 1500 chars, no phone, email or links")
    p.add_argument("--cep", required=True)
    p.add_argument("--neighborhood")
    p.add_argument("--urgency", choices=["normal", "urgente"], default="normal")
    p.add_argument("--professional-id", help="direct the request to one professional")
    p.add_argument("--needs-invoice", action="store_true")
    p.add_argument("--preferred-from", help="ISO 8601 date-time")
    p.add_argument("--preferred-to", help="ISO 8601 date-time")
    p.add_argument("--idempotency-key", help="reuse the same key and body to retry safely")

    p = sub.add_parser("list-quotes", help="GET /quote-requests")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--cursor")

    p = sub.add_parser("get-quote", help="GET /quote-requests/{id}")
    p.add_argument("--id", required=True)

    p = sub.add_parser("proposals", help="GET /quote-requests/{id}/proposals")
    p.add_argument("--id", required=True)

    p = sub.add_parser("approval-link", help="POST .../proposals/{proposal_id}/approval-link")
    p.add_argument("--id", required=True)
    p.add_argument("--proposal-id", required=True)
    p.add_argument("--version", required=True, help="version of the proposal the user saw")

    args = parser.parse_args(argv)

    if args.command == "me":
        return call("GET", "/me")

    if args.command == "specialties":
        if not check_limit(args.limit):
            return fail("limit must be between 1 and 25")
        return call("GET", "/specialties", query={"q": args.q, "limit": args.limit})

    if args.command in ("coverage", "professionals"):
        cep = check_cep(args.cep)
        if not cep:
            return fail("cep must have 8 digits")
        query = {"specialty": args.specialty, "cep": cep}
        if args.command == "professionals":
            if not check_limit(args.limit):
                return fail("limit must be between 1 and 25")
            query["limit"] = args.limit
            return call("GET", "/professionals", query=query)
        return call("GET", "/coverage", query=query)

    if args.command == "create-quote":
        cep = check_cep(args.cep)
        if not cep:
            return fail("cep must have 8 digits")
        description = args.description.strip()
        if not 10 <= len(description) <= 1500:
            return fail("description must have 10 to 1500 characters")
        if CONTACT_RE.search(description):
            return fail("description must not contain phone, email or links; contact stays on Robozin")
        key = args.idempotency_key or str(uuid.uuid4())
        if not IDEMPOTENCY_RE.match(key):
            return fail("idempotency key must match ^[A-Za-z0-9_-]{16,96}$")
        body: dict = {
            "specialty": args.specialty,
            "description": description,
            "cep": cep,
            "urgency": args.urgency,
            "needs_invoice": bool(args.needs_invoice),
        }
        if args.neighborhood:
            body["neighborhood"] = args.neighborhood[:120]
        if args.professional_id:
            body["professional_id"] = args.professional_id
        if args.urgency == "urgente" and (args.preferred_from or args.preferred_to):
            return fail("urgente requests cannot carry a preferred window (URGENT_WITH_WINDOW)")
        window = {}
        if args.preferred_from:
            window["from"] = args.preferred_from
        if args.preferred_to:
            window["to"] = args.preferred_to
        if args.preferred_from and args.preferred_to:
            try:
                start = parse_datetime(args.preferred_from)
                end = parse_datetime(args.preferred_to)
            except ValueError:
                return fail("preferred window must be ISO 8601 date-times (INVALID_WINDOW)")
            if start >= end:
                return fail("preferred window from must be before to (INVALID_WINDOW)")
        if window:
            body["preferred_window"] = window
        print(f"Idempotency-Key: {key}", file=sys.stderr)
        return call("POST", "/quote-requests", body=body, headers={"Idempotency-Key": key})

    if args.command == "list-quotes":
        if not check_limit(args.limit):
            return fail("limit must be between 1 and 25")
        return call("GET", "/quote-requests", query={"limit": args.limit, "cursor": args.cursor})

    if args.command in ("get-quote", "proposals", "approval-link"):
        if not ID_RE.match(args.id):
            return fail("id must match ^[A-Za-z0-9_-]{6,64}$")
        if args.command == "get-quote":
            return call("GET", f"/quote-requests/{args.id}")
        if args.command == "proposals":
            return call("GET", f"/quote-requests/{args.id}/proposals")
        if not ID_RE.match(args.proposal_id):
            return fail("proposal id must match ^[A-Za-z0-9_-]{6,64}$")
        return call("POST", f"/quote-requests/{args.id}/proposals/{args.proposal_id}/approval-link",
                    body={"version": args.version})

    return fail(f"unknown command {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
