#!/usr/bin/env python3
"""
`scripts/repo_rate_limit_guard.py`: Hard <=10 new repositories per UTC-day guard
across Foundation-0, Moissanite-Labs, and aska-physical.

Enforces the PI-approved modified C2-1 policy:
  - Org-level `members_can_create_repositories` remains `true`,
  - At most `--limit` (default 10) new repositories may be created per UTC day
    combined across the tracked GitHub organizations,
  - Fails closed (exit code 2) when `created_today >= limit` (or if `created_today
    + requested > limit`), or when GitHub API / input validation fails.

Pure Python 3 stdlib, zero bare asserts, zero home-path literals, R4-clean under
`-I -B`, `-I -O -B`, and `-I -B -W error`.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Sequence

SCHEMA_VERSION = "aletheia.plugin.repo_rate_limit_guard.v1"
DEFAULT_ORGS: tuple[str, ...] = (
    "Foundation-0",
    "Moissanite-Labs",
    "aska-physical",
)
DEFAULT_LIMIT = 10
DEFAULT_GH_LIMIT = 300
DEFAULT_TIMEOUT_SECONDS = 30
_UTC_DATE_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
_ORG_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9-]{0,38}\Z")


class GuardError(RuntimeError):
    """Fail-closed operational or validation error."""


def _validate_utc_date(raw: str | None) -> str:
    if raw is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not isinstance(raw, str) or not _UTC_DATE_RE.match(raw):
        raise GuardError(f"Invalid --date {raw!r}; expected YYYY-MM-DD.")
    try:
        date.fromisoformat(raw)
    except ValueError as exc:
        raise GuardError(f"Invalid calendar date {raw!r}: {exc}") from exc
    return raw


def _validate_orgs(orgs: Sequence[str]) -> tuple[str, ...]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in orgs:
        for part in str(item).split(","):
            org = part.strip()
            if not org:
                continue
            if not _ORG_RE.match(org):
                raise GuardError(f"Invalid organization name: {org!r}")
            if org not in seen:
                seen.add(org)
                cleaned.append(org)
    if not cleaned:
        raise GuardError("At least one GitHub organization must be specified.")
    return tuple(cleaned)


def parse_created_at_utc_date(raw_ts: Any) -> str:
    """Parse an ISO-8601 timestamp with explicit timezone into UTC YYYY-MM-DD."""
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        raise GuardError(f"Missing or invalid createdAt timestamp: {raw_ts!r}")
    norm = raw_ts.strip()
    if norm.endswith(("Z", "z")):
        norm = norm[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(norm)
    except ValueError as exc:
        raise GuardError(f"Unparseable createdAt timestamp {raw_ts!r}: {exc}") from exc
    if dt.tzinfo is None:
        raise GuardError(f"Timezone-naive createdAt timestamp rejected: {raw_ts!r}")
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def build_gh_command(org: str, gh_limit: int = DEFAULT_GH_LIMIT) -> list[str]:
    if not isinstance(gh_limit, int) or isinstance(gh_limit, bool) or gh_limit < 1:
        raise GuardError(f"Invalid gh repo list limit: {gh_limit!r}")
    return [
        "gh",
        "repo",
        "list",
        org,
        "--limit",
        str(gh_limit),
        "--json",
        "name,createdAt",
    ]


def fetch_org_repos_via_gh(
    org: str,
    gh_limit: int = DEFAULT_GH_LIMIT,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    cmd = build_gh_command(org, gh_limit=gh_limit)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
    except FileNotFoundError as exc:
        raise GuardError(f"`gh` CLI not found while querying {org}: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise GuardError(f"`gh repo list {org}` timed out after {timeout_seconds}s") from exc
    except OSError as exc:
        raise GuardError(f"Failed executing `gh repo list {org}`: {exc}") from exc

    if proc.returncode != 0:
        stderr_snippet = (proc.stderr or "").strip()[:300]
        raise GuardError(
            f"`gh repo list {org}` failed (rc={proc.returncode}): {stderr_snippet}"
        )

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise GuardError(f"Invalid JSON from `gh repo list {org}`: {exc}") from exc

    if not isinstance(payload, list):
        raise GuardError(
            f"Expected JSON list from `gh repo list {org}`, got {type(payload).__name__}"
        )
    return payload


def load_mock_repos(
    mock_path: Path,
    orgs: Sequence[str],
) -> dict[str, list[dict[str, Any]]]:
    try:
        raw_text = mock_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise GuardError(f"Unable to read --mock-json {mock_path}: {exc}") from exc
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise GuardError(f"Invalid JSON in --mock-json {mock_path}: {exc}") from exc

    org_set = set(orgs)
    grouped: dict[str, list[dict[str, Any]]] = {org: [] for org in orgs}

    if isinstance(data, dict):
        for org in orgs:
            if org in data:
                entries = data[org]
                if not isinstance(entries, list):
                    raise GuardError(
                        f"Mock JSON entry for {org!r} must be a list, got {type(entries).__name__}"
                    )
                grouped[org] = entries
        return grouped

    if isinstance(data, list):
        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                raise GuardError(f"Mock JSON list element {idx} must be an object.")
            org = item.get("org") or item.get("owner")
            if not isinstance(org, str) or not org.strip():
                raise GuardError(
                    f"Mock JSON list element {idx} missing string 'org' or 'owner'."
                )
            if org in org_set:
                grouped[org].append(item)
        return grouped

    raise GuardError(
        f"Mock JSON root must be a dict or list, got {type(data).__name__}"
    )


def evaluate_repo_budget(
    repos_by_org: dict[str, list[dict[str, Any]]],
    orgs: Sequence[str],
    utc_date: str,
    limit: int = DEFAULT_LIMIT,
    requested: int = 1,
    dry_run: bool = False,
) -> tuple[int, dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise GuardError(f"--limit must be a non-negative integer, got {limit!r}")
    if isinstance(requested, bool) or not isinstance(requested, int) or requested < 1:
        raise GuardError(f"--requested must be a positive integer, got {requested!r}")

    created_repos: list[dict[str, str]] = []
    per_org_today: dict[str, int] = {}
    per_org_scanned: dict[str, int] = {}

    for org in orgs:
        entries = repos_by_org.get(org)
        if not isinstance(entries, list):
            raise GuardError(f"Missing repository list for organization {org!r}")
        seen_names: set[str] = set()
        today_count = 0
        for idx, repo in enumerate(entries):
            if not isinstance(repo, dict):
                raise GuardError(f"Repo record {idx} in {org!r} is not an object.")
            name = repo.get("name")
            if not isinstance(name, str) or not name.strip():
                raise GuardError(f"Repo record {idx} in {org!r} missing valid 'name'.")
            if name in seen_names:
                continue
            seen_names.add(name)
            created_raw = repo.get("createdAt")
            created_day = parse_created_at_utc_date(created_raw)
            if created_day == utc_date:
                today_count += 1
                created_repos.append(
                    {
                        "org": org,
                        "name": name,
                        "full_name": f"{org}/{name}",
                        "createdAt": str(created_raw),
                    }
                )
        per_org_today[org] = today_count
        per_org_scanned[org] = len(seen_names)

    created_repos.sort(key=lambda r: (r["createdAt"], r["full_name"]))
    created_today = len(created_repos)
    remaining_budget = max(0, limit - created_today)
    allowed = (created_today < limit) and (created_today + requested <= limit)
    exit_code = 0 if allowed else 2

    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "utc_date": utc_date,
        "orgs": list(orgs),
        "limit": limit,
        "requested": requested,
        "created_today": created_today,
        "remaining_budget": remaining_budget,
        "allowed": allowed,
        "dry_run": dry_run,
        "per_org_today": per_org_today,
        "per_org_scanned": per_org_scanned,
        "created_repos_today": created_repos,
    }
    return exit_code, result


def _run_selftest() -> int:
    orgs = DEFAULT_ORGS
    day = "2026-12-12"
    # Case 1: 9 repos created today (< 10) -> allowed, remaining = 1, rc = 0
    sample_under = {
        "Foundation-0": [
            {"name": f"r{i}", "createdAt": f"{day}T0{i}:00:00Z"} for i in range(4)
        ] + [{"name": "old", "createdAt": "2026-12-11T23:59:59Z"}],
        "Moissanite-Labs": [
            {"name": f"m{i}", "createdAt": f"{day}T1{i}:00:00Z"} for i in range(3)
        ],
        "aska-physical": [
            {"name": f"a{i}", "createdAt": f"{day}T2{i}:00:00Z"} for i in range(2)
        ],
    }
    rc1, res1 = evaluate_repo_budget(sample_under, orgs, day, limit=10)
    if rc1 != 0 or not res1["allowed"] or res1["created_today"] != 9 or res1["remaining_budget"] != 1:
        print(json.dumps({"selftest": "FAIL", "case": "under_limit", "rc": rc1, "res": res1}))
        return 1

    # Case 2: 10 repos created today (>= 10) -> blocked, remaining = 0, rc = 2
    sample_at = {
        "Foundation-0": sample_under["Foundation-0"] + [{"name": "r4", "createdAt": f"{day}T23:59:59Z"}],
        "Moissanite-Labs": sample_under["Moissanite-Labs"],
        "aska-physical": sample_under["aska-physical"],
    }
    rc2, res2 = evaluate_repo_budget(sample_at, orgs, day, limit=10)
    if rc2 != 2 or res2["allowed"] or res2["created_today"] != 10 or res2["remaining_budget"] != 0:
        print(json.dumps({"selftest": "FAIL", "case": "at_limit", "rc": rc2, "res": res2}))
        return 1

    # Case 3: Timezone offset normalization (-05:00 on Dec 11 20:00 == Dec 12 01:00 UTC)
    sample_tz = {
        "Foundation-0": [{"name": "tz_cross", "createdAt": "2026-12-11T20:00:00-05:00"}],
        "Moissanite-Labs": [],
        "aska-physical": [],
    }
    rc3, res3 = evaluate_repo_budget(sample_tz, orgs, day, limit=1)
    if rc3 != 2 or res3["created_today"] != 1:
        print(json.dumps({"selftest": "FAIL", "case": "tz_offset", "rc": rc3, "res": res3}))
        return 1

    print(json.dumps({"selftest": "PASS", "cases": 3, "schema_version": SCHEMA_VERSION}))
    return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fail-closed daily repository creation rate-limit guard "
            "(<=10 new repos/UTC-day across Foundation-0, Moissanite-Labs, aska-physical)."
        )
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Maximum new repositories allowed per UTC day across all orgs (default: {DEFAULT_LIMIT}).",
    )
    parser.add_argument(
        "--requested",
        type=int,
        default=1,
        help="Number of new repositories about to be created (default: 1).",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="UTC date in YYYY-MM-DD format (default: current UTC date).",
    )
    parser.add_argument(
        "--orgs",
        nargs="+",
        default=list(DEFAULT_ORGS),
        help="GitHub organizations to aggregate (space- or comma-separated).",
    )
    parser.add_argument(
        "--gh-limit",
        type=int,
        default=DEFAULT_GH_LIMIT,
        help=f"Per-org --limit passed to `gh repo list` (default: {DEFAULT_GH_LIMIT}).",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Timeout in seconds per `gh repo list` call (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    parser.add_argument(
        "--mock-json",
        type=Path,
        default=None,
        help="Path to deterministic JSON fixture for offline/unit-test evaluation.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Dry-run mode. With --mock-json, evaluates the fixture; without "
            "--mock-json, prints the planned `gh repo list` commands without network calls."
        ),
    )
    parser.add_argument(
        "--self-test",
        "--selftest",
        dest="selftest",
        action="store_true",
        help="Run built-in deterministic self-test suite.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.selftest:
        return _run_selftest()

    try:
        utc_date = _validate_utc_date(args.date)
        orgs = _validate_orgs(args.orgs)
        if args.mock_json is not None:
            repos_by_org = load_mock_repos(args.mock_json, orgs)
            rc, payload = evaluate_repo_budget(
                repos_by_org=repos_by_org,
                orgs=orgs,
                utc_date=utc_date,
                limit=args.limit,
                requested=args.requested,
                dry_run=args.dry_run,
            )
            print(json.dumps(payload, indent=2, sort_keys=True))
            return rc

        if args.dry_run:
            if isinstance(args.limit, bool) or args.limit < 0:
                raise GuardError(f"--limit must be non-negative, got {args.limit!r}")
            if isinstance(args.requested, bool) or args.requested < 1:
                raise GuardError(f"--requested must be positive, got {args.requested!r}")
            planned = [build_gh_command(org, gh_limit=args.gh_limit) for org in orgs]
            payload = {
                "schema_version": SCHEMA_VERSION,
                "utc_date": utc_date,
                "orgs": list(orgs),
                "limit": args.limit,
                "requested": args.requested,
                "dry_run": True,
                "network_skipped": True,
                "allowed": args.requested <= args.limit,
                "remaining_budget": args.limit,
                "planned_commands": planned,
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0 if payload["allowed"] else 2

        repos_by_org = {
            org: fetch_org_repos_via_gh(
                org,
                gh_limit=args.gh_limit,
                timeout_seconds=args.timeout_seconds,
            )
            for org in orgs
        }
        rc, payload = evaluate_repo_budget(
            repos_by_org=repos_by_org,
            orgs=orgs,
            utc_date=utc_date,
            limit=args.limit,
            requested=args.requested,
            dry_run=False,
        )
        print(json.dumps(payload, indent=2, sort_keys=True))
        return rc
    except GuardError as exc:
        err_payload = {
            "schema_version": SCHEMA_VERSION,
            "allowed": False,
            "fail_closed": True,
            "error": str(exc),
        }
        print(json.dumps(err_payload, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
