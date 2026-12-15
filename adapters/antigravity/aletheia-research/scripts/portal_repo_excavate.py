#!/usr/bin/env python3
"""Deterministic SOP-9 + SOP-10 GitHub Portal Repo & Author-Graph Excavator.

Eliminates skipped non-default branch, open-PR, and lead-author personal public
repository excavations on GitHub portals (SOP-26 Option A systemic fix).

Stdlib-only, zero bare asserts, R4 parity under:
  python3 -I -B / python3 -I -O -B / python3 -I -B -W error
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Callable

SCHEMA = "aletheia.portal_repo_excavate.v1"
DEFAULT_OUT_DIR = Path(os.path.expanduser("~/Projects/expedition/scratch/portal_receipts"))

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_USER_RE = re.compile(r"^[A-Za-z0-9-]+$")
_KNOWN_BOT_LOGINS = frozenset(
    {
        "dependabot",
        "dependabot-preview",
        "github-actions",
        "renovate",
        "codecov",
        "pre-commit-ci",
        "mergify",
        "allcontributors",
        "copilot",
        "claude",
        "web-flow",
    }
)


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_receipt_sha256(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 over receipt payload excluding receipt_sha256."""
    body = {k: v for k, v in payload.items() if k != "receipt_sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def verify_receipt_integrity(payload: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify receipt schema, canonical SHA-256, SOP-9, SOP-10, and public-only hygiene."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return False, ["receipt is not a JSON object"]
    if payload.get("schema") != SCHEMA:
        errors.append(f"unexpected schema: {payload.get('schema')!r}")

    digest = payload.get("receipt_sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        errors.append("missing or malformed receipt_sha256")
    else:
        expected = compute_receipt_sha256(payload)
        if digest != expected:
            errors.append(f"receipt_sha256 mismatch: expected {expected[:16]}..., got {digest[:16]}...")

    sop9 = payload.get("sop9") if isinstance(payload.get("sop9"), dict) else {}
    sop10 = payload.get("sop10") if isinstance(payload.get("sop10"), dict) else {}

    branches_checked = payload.get("branches_checked", sop9.get("branches_checked"))
    open_prs_checked = payload.get("open_prs_checked", sop9.get("open_prs_checked"))
    contributors_expanded = payload.get("contributors_expanded", sop10.get("contributors_expanded"))
    author_repos_enumerated = payload.get("author_repos_enumerated", sop10.get("author_repos_enumerated"))

    if branches_checked is not True:
        errors.append("SOP-9 branches_checked is not True")
    if open_prs_checked is not True:
        errors.append("SOP-9 open_prs_checked is not True")
    if not isinstance(contributors_expanded, list) or len(contributors_expanded) < 1:
        errors.append("SOP-10 contributors_expanded must be a non-empty list")
    elif not all(isinstance(u, str) and bool(u.strip()) for u in contributors_expanded):
        errors.append("SOP-10 contributors_expanded contains invalid login entry")
    if not isinstance(author_repos_enumerated, int) or isinstance(author_repos_enumerated, bool) or author_repos_enumerated < 0:
        errors.append("SOP-10 author_repos_enumerated must be a non-negative integer")

    for author in sop10.get("authors", []) if isinstance(sop10.get("authors"), list) else []:
        if not isinstance(author, dict):
            continue
        for r in author.get("public_repos", []) if isinstance(author.get("public_repos"), list) else []:
            if isinstance(r, dict) and r.get("isPrivate") is not False:
                errors.append(f"private or unverified repo leaked in author {author.get('login')!r}: {r.get('full_name')!r}")
    for r in sop10.get("org_recent_public_repos", []) if isinstance(sop10.get("org_recent_public_repos"), list) else []:
        if isinstance(r, dict) and r.get("isPrivate") is not False:
            errors.append(f"private or unverified org repo leaked: {r.get('full_name')!r}")

    return len(errors) == 0, errors


def is_bot_account(login: str, account_type: str | None = None) -> bool:
    low = login.strip().lower()
    if not low:
        return True
    if account_type and account_type.lower() == "bot":
        return True
    if low.endswith("[bot]") or low.endswith("-bot") or low in _KNOWN_BOT_LOGINS:
        return True
    return False


def _gh_api_json(endpoint: str, *, paginate: bool = False, timeout_s: int = 45) -> Any:
    """Invoke `gh api` safely and parse JSON output."""
    cmd = ["gh", "api", "-H", "Accept: application/vnd.github+json"]
    if paginate:
        cmd.extend(["--paginate", "--slurp"])
    cmd.append(endpoint)
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0:
        err_msg = (proc.stderr or proc.stdout or "").strip()[:300]
        raise RuntimeError(f"gh api failed (rc={proc.returncode}) on {endpoint}: {err_msg}")
    raw = proc.stdout.strip()
    if not raw:
        return [] if paginate else {}
    data = json.loads(raw)
    if paginate and isinstance(data, list):
        flattened: list[Any] = []
        for page in data:
            if isinstance(page, list):
                flattened.extend(page)
            elif page is not None:
                flattened.append(page)
        return flattened
    return data


def _compact_repo_record(item: dict[str, Any]) -> dict[str, Any]:
    lic = item.get("license")
    lic_spdx = lic.get("spdx_id") if isinstance(lic, dict) else None
    topics = item.get("topics")
    return {
        "full_name": item.get("full_name") or "",
        "name": item.get("name") or "",
        "isPrivate": bool(item.get("private", False)),
        "fork": bool(item.get("fork", False)),
        "archived": bool(item.get("archived", False)),
        "pushed_at": item.get("pushed_at") or "",
        "updated_at": item.get("updated_at") or "",
        "stargazers_count": int(item.get("stargazers_count") or 0),
        "forks_count": int(item.get("forks_count") or 0),
        "language": item.get("language"),
        "default_branch": item.get("default_branch") or "main",
        "license": lic_spdx,
        "description": (item.get("description") or "")[:240],
        "homepage": (item.get("homepage") or "")[:240],
        "topics": [str(t) for t in topics[:12]] if isinstance(topics, list) else [],
        "html_url": item.get("html_url") or "",
    }


def _safe_quote_branch(branch: str) -> str:
    return urllib.parse.quote(branch, safe="")


def _inspect_sibling_repo_sop9(
    full_name: str,
    default_branch: str,
    api_fn: Callable[..., Any],
) -> dict[str, Any]:
    """Enumerate non-default branches and open PRs on a sibling/author repo."""
    branches_raw = api_fn(f"repos/{full_name}/branches?per_page=100", paginate=False)
    branches = branches_raw if isinstance(branches_raw, list) else []
    non_default = [
        {
            "name": str(b.get("name") or ""),
            "sha": str((b.get("commit") or {}).get("sha") or "")[:12],
        }
        for b in branches
        if isinstance(b, dict) and b.get("name") and b.get("name") != default_branch
    ]
    prs_raw = api_fn(f"repos/{full_name}/pulls?state=open&per_page=50", paginate=False)
    prs = prs_raw if isinstance(prs_raw, list) else []
    open_prs = [
        {
            "number": int(pr.get("number") or 0),
            "title": str(pr.get("title") or "")[:180],
            "author": str((pr.get("user") or {}).get("login") or ""),
            "head_ref": str((pr.get("head") or {}).get("ref") or ""),
            "draft": bool(pr.get("draft", False)),
            "updated_at": str(pr.get("updated_at") or ""),
        }
        for pr in prs
        if isinstance(pr, dict)
    ]
    return {
        "full_name": full_name,
        "default_branch": default_branch,
        "total_branches": len(branches),
        "non_default_branches": non_default,
        "open_pr_count": len(open_prs),
        "open_prs": open_prs,
    }


def _expand_author(
    login: str,
    *,
    contributions: int | None,
    target_repo_lower: str,
    max_author_repos: int,
    max_author_repo_deep: int,
    api_fn: Callable[..., Any],
) -> dict[str, Any]:
    profile: dict[str, Any] = {}
    try:
        prof_raw = api_fn(f"users/{login}", paginate=False)
        if isinstance(prof_raw, dict):
            profile = {
                "name": prof_raw.get("name"),
                "bio": (prof_raw.get("bio") or "")[:240],
                "company": prof_raw.get("company"),
                "blog": prof_raw.get("blog"),
                "twitter_username": prof_raw.get("twitter_username"),
                "public_repos_total": int(prof_raw.get("public_repos") or 0),
                "followers": int(prof_raw.get("followers") or 0),
                "html_url": prof_raw.get("html_url") or f"https://github.com/{login}",
            }
    except RuntimeError as exc:
        profile = {"error": str(exc)[:200]}

    per_page = max(1, min(100, max_author_repos))
    repos_raw = api_fn(
        f"users/{login}/repos?type=owner&sort=pushed&direction=desc&per_page={per_page}",
        paginate=False,
    )
    repos_list = repos_raw if isinstance(repos_raw, list) else []
    public_repos: list[dict[str, Any]] = []
    for item in repos_list:
        if not isinstance(item, dict):
            continue
        if bool(item.get("private", False)):
            continue
        public_repos.append(_compact_repo_record(item))
    public_repos.sort(key=lambda r: (r["pushed_at"], r["stargazers_count"]), reverse=True)
    public_repos = public_repos[:max_author_repos]

    # Deep SOP-9 check (branches + open PRs) on top active non-fork personal repos
    deep_candidates = [
        r
        for r in public_repos
        if r["full_name"].lower() != target_repo_lower and not r["archived"]
    ]
    non_forks = [r for r in deep_candidates if not r["fork"]]
    forks = [r for r in deep_candidates if r["fork"]]
    ordered_deep = (non_forks + forks)[:max_author_repo_deep]
    sibling_sop9: list[dict[str, Any]] = []
    for r in ordered_deep:
        try:
            sibling_sop9.append(
                _inspect_sibling_repo_sop9(r["full_name"], r["default_branch"], api_fn)
            )
        except RuntimeError as exc:
            sibling_sop9.append({"full_name": r["full_name"], "error": str(exc)[:200]})

    return {
        "login": login,
        "contributions": contributions,
        "profile": profile,
        "public_repos_count": len(public_repos),
        "public_repos": public_repos,
        "sibling_sop9_inspected": sibling_sop9,
    }


def excavate_repo(
    repo: str,
    *,
    max_contributors: int = 8,
    max_branch_compares: int = 50,
    max_author_repos: int = 30,
    max_author_repo_deep: int = 4,
    max_org_repos: int = 30,
    max_org_repo_deep: int = 5,
    extra_users: list[str] | None = None,
    api_fn: Callable[..., Any] = _gh_api_json,
) -> dict[str, Any]:
    """Run exhaustive SOP-9 + SOP-10 excavation on a GitHub repository."""
    if not _REPO_RE.match(repo):
        raise ValueError(f"Invalid --repo format (expected owner/repo): {repo!r}")
    owner, _name = repo.split("/", 1)
    repo_raw = api_fn(f"repos/{repo}", paginate=False)
    if not isinstance(repo_raw, dict) or not repo_raw.get("full_name"):
        raise RuntimeError(f"Failed to fetch repository metadata for {repo}")

    full_name = str(repo_raw["full_name"])
    default_branch = str(repo_raw.get("default_branch") or "main")
    owner_obj = repo_raw.get("owner") if isinstance(repo_raw.get("owner"), dict) else {}
    owner_type = str(owner_obj.get("type") or "User")
    owner_login = str(owner_obj.get("login") or owner)
    lic = repo_raw.get("license")
    metadata = {
        "full_name": full_name,
        "owner": owner_login,
        "owner_type": owner_type,
        "default_branch": default_branch,
        "isPrivate": bool(repo_raw.get("private", False)),
        "fork": bool(repo_raw.get("fork", False)),
        "archived": bool(repo_raw.get("archived", False)),
        "pushed_at": str(repo_raw.get("pushed_at") or ""),
        "created_at": str(repo_raw.get("created_at") or ""),
        "updated_at": str(repo_raw.get("updated_at") or ""),
        "stargazers_count": int(repo_raw.get("stargazers_count") or 0),
        "forks_count": int(repo_raw.get("forks_count") or 0),
        "open_issues_count": int(repo_raw.get("open_issues_count") or 0),
        "language": repo_raw.get("language"),
        "license": lic.get("spdx_id") if isinstance(lic, dict) else None,
        "description": str(repo_raw.get("description") or ""),
        "homepage": str(repo_raw.get("homepage") or ""),
        "html_url": str(repo_raw.get("html_url") or f"https://github.com/{full_name}"),
        "topics": [str(t) for t in (repo_raw.get("topics") or [])[:20]],
    }

    # SOP-9 (b): ALL branches + ahead/behind vs default_branch
    branches_raw = api_fn(f"repos/{full_name}/branches?per_page=100", paginate=True)
    branches_list = branches_raw if isinstance(branches_raw, list) else []
    default_head_sha = ""
    non_default_branches: list[dict[str, Any]] = []
    compared_count = 0
    for b in branches_list:
        if not isinstance(b, dict):
            continue
        b_name = str(b.get("name") or "")
        b_sha = str((b.get("commit") or {}).get("sha") or "")
        if b_name == default_branch:
            default_head_sha = b_sha
            continue
        entry: dict[str, Any] = {
            "name": b_name,
            "sha": b_sha[:12],
            "protected": bool(b.get("protected", False)),
            "ahead_by": None,
            "behind_by": None,
            "status": None,
        }
        if compared_count < max_branch_compares:
            compared_count += 1
            try:
                cmp_ep = (
                    f"repos/{full_name}/compare/"
                    f"{_safe_quote_branch(default_branch)}...{_safe_quote_branch(b_name)}"
                )
                cmp_raw = api_fn(cmp_ep, paginate=False)
                if isinstance(cmp_raw, dict):
                    entry["ahead_by"] = int(cmp_raw.get("ahead_by") or 0)
                    entry["behind_by"] = int(cmp_raw.get("behind_by") or 0)
                    entry["status"] = str(cmp_raw.get("status") or "")
                    entry["total_commits"] = int(cmp_raw.get("total_commits") or 0)
            except RuntimeError as exc:
                entry["compare_error"] = str(exc)[:180]
        non_default_branches.append(entry)
    metadata["default_branch_head_sha"] = default_head_sha

    # SOP-9 (c): ALL open PRs with changed_files count
    prs_raw = api_fn(f"repos/{full_name}/pulls?state=open&per_page=100", paginate=True)
    prs_list = prs_raw if isinstance(prs_raw, list) else []
    open_prs: list[dict[str, Any]] = []
    for pr in prs_list:
        if not isinstance(pr, dict):
            continue
        pr_num = int(pr.get("number") or 0)
        pr_rec: dict[str, Any] = {
            "number": pr_num,
            "title": str(pr.get("title") or ""),
            "author": str((pr.get("user") or {}).get("login") or ""),
            "head_ref": str((pr.get("head") or {}).get("ref") or ""),
            "base_ref": str((pr.get("base") or {}).get("ref") or ""),
            "draft": bool(pr.get("draft", False)),
            "created_at": str(pr.get("created_at") or ""),
            "updated_at": str(pr.get("updated_at") or ""),
            "html_url": str(pr.get("html_url") or ""),
            "changed_files": None,
            "additions": None,
            "deletions": None,
            "commits": None,
        }
        if pr_num > 0:
            try:
                pr_detail = api_fn(f"repos/{full_name}/pulls/{pr_num}", paginate=False)
                if isinstance(pr_detail, dict):
                    pr_rec["changed_files"] = int(pr_detail.get("changed_files") or 0)
                    pr_rec["additions"] = int(pr_detail.get("additions") or 0)
                    pr_rec["deletions"] = int(pr_detail.get("deletions") or 0)
                    pr_rec["commits"] = int(pr_detail.get("commits") or 0)
            except RuntimeError as exc:
                pr_rec["detail_error"] = str(exc)[:180]
        open_prs.append(pr_rec)

    # SOP-10 (d): Top human contributors (contributors endpoint + recent commits fallback)
    contrib_order: list[tuple[str, int | None]] = []
    seen_logins: set[str] = set()
    try:
        contribs_raw = api_fn(f"repos/{full_name}/contributors?per_page=100", paginate=False)
    except RuntimeError:
        contribs_raw = []
    if isinstance(contribs_raw, list):
        for c in contribs_raw:
            if not isinstance(c, dict):
                continue
            login = str(c.get("login") or "").strip()
            ctype = str(c.get("type") or "")
            if not login or is_bot_account(login, ctype):
                continue
            if login.lower() not in seen_logins:
                seen_logins.add(login.lower())
                contrib_order.append((login, int(c.get("contributions") or 0)))

    # Supplement from recent commits + open PR authors so brand-new repos or fork wrappers never miss leads
    try:
        commits_raw = api_fn(f"repos/{full_name}/commits?per_page=30", paginate=False)
    except RuntimeError:
        commits_raw = []
    if isinstance(commits_raw, list):
        for cm in commits_raw:
            if not isinstance(cm, dict):
                continue
            for key in ("author", "committer"):
                acc = cm.get(key)
                if not isinstance(acc, dict):
                    continue
                login = str(acc.get("login") or "").strip()
                ctype = str(acc.get("type") or "")
                if not login or is_bot_account(login, ctype):
                    continue
                if login.lower() not in seen_logins:
                    seen_logins.add(login.lower())
                    contrib_order.append((login, None))

    if owner_type != "Organization" and not is_bot_account(owner_login, owner_type):
        if owner_login.lower() not in seen_logins:
            seen_logins.add(owner_login.lower())
            contrib_order.insert(0, (owner_login, None))

    selected_contribs = contrib_order[: max(1, max_contributors)]
    for extra in extra_users or []:
        u = extra.strip()
        if u and _USER_RE.match(u) and not is_bot_account(u) and u.lower() not in seen_logins:
            seen_logins.add(u.lower())
            selected_contribs.append((u, None))

    authors: list[dict[str, Any]] = []
    total_author_repos = 0
    for login, count in selected_contribs:
        a_rec = _expand_author(
            login,
            contributions=count,
            target_repo_lower=full_name.lower(),
            max_author_repos=max_author_repos,
            max_author_repo_deep=max_author_repo_deep,
            api_fn=api_fn,
        )
        total_author_repos += a_rec["public_repos_count"]
        authors.append(a_rec)

    # SOP-10 (e): Organization recent public repos if owner is an Organization
    org_repos_checked = False
    org_recent_public_repos: list[dict[str, Any]] = []
    org_sibling_sop9: list[dict[str, Any]] = []
    if owner_type == "Organization":
        org_repos_checked = True
        per_page_org = max(1, min(100, max_org_repos))
        org_raw = api_fn(
            f"orgs/{owner_login}/repos?type=public&sort=pushed&direction=desc&per_page={per_page_org}",
            paginate=False,
        )
        org_list = org_raw if isinstance(org_raw, list) else []
        for item in org_list:
            if not isinstance(item, dict) or bool(item.get("private", False)):
                continue
            org_recent_public_repos.append(_compact_repo_record(item))
        org_recent_public_repos.sort(key=lambda r: (r["pushed_at"], r["stargazers_count"]), reverse=True)
        org_recent_public_repos = org_recent_public_repos[:max_org_repos]

        deep_org = [
            r
            for r in org_recent_public_repos
            if r["full_name"].lower() != full_name.lower() and not r["archived"]
        ][:max_org_repo_deep]
        for r in deep_org:
            try:
                org_sibling_sop9.append(
                    _inspect_sibling_repo_sop9(r["full_name"], r["default_branch"], api_fn)
                )
            except RuntimeError as exc:
                org_sibling_sop9.append({"full_name": r["full_name"], "error": str(exc)[:200]})

    contributors_expanded = [a["login"] for a in authors]
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "mode": "repo",
        "repo": full_name,
        "generated_utc": _utc_now_iso(),
        "metadata": metadata,
        "branches_checked": True,
        "open_prs_checked": True,
        "contributors_expanded": contributors_expanded,
        "author_repos_enumerated": total_author_repos,
        "sop9": {
            "branches_checked": True,
            "default_branch": default_branch,
            "total_branches": len(branches_list),
            "non_default_branch_count": len(non_default_branches),
            "branches_compared": compared_count,
            "non_default_branches": non_default_branches,
            "open_prs_checked": True,
            "open_pr_count": len(open_prs),
            "open_prs": open_prs,
        },
        "sop10": {
            "contributors_expanded": contributors_expanded,
            "contributors_expanded_count": len(contributors_expanded),
            "author_repos_enumerated": total_author_repos,
            "authors": authors,
            "org_repos_checked": org_repos_checked,
            "org_repos_enumerated": len(org_recent_public_repos),
            "org_recent_public_repos": org_recent_public_repos,
            "org_sibling_sop9_inspected": org_sibling_sop9,
        },
    }
    payload["receipt_sha256"] = compute_receipt_sha256(payload)
    return payload


def excavate_user(
    username: str,
    *,
    max_author_repos: int = 30,
    max_author_repo_deep: int = 8,
    api_fn: Callable[..., Any] = _gh_api_json,
) -> dict[str, Any]:
    """Run SOP-9 + SOP-10 excavation on a GitHub user profile (e.g., blog author portal)."""
    if not _USER_RE.match(username):
        raise ValueError(f"Invalid --user format: {username!r}")
    a_rec = _expand_author(
        username,
        contributions=None,
        target_repo_lower="",
        max_author_repos=max_author_repos,
        max_author_repo_deep=max_author_repo_deep,
        api_fn=api_fn,
    )
    all_non_default: list[dict[str, Any]] = []
    all_open_prs: list[dict[str, Any]] = []
    for s in a_rec["sibling_sop9_inspected"]:
        if "error" in s:
            continue
        for b in s.get("non_default_branches", []):
            all_non_default.append({"repo": s["full_name"], **b})
        for pr in s.get("open_prs", []):
            all_open_prs.append({"repo": s["full_name"], **pr})

    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "mode": "user",
        "repo": f"user:{username}",
        "generated_utc": _utc_now_iso(),
        "metadata": {
            "owner": username,
            "owner_type": "User",
            "html_url": f"https://github.com/{username}",
            "isPrivate": False,
        },
        "branches_checked": True,
        "open_prs_checked": True,
        "contributors_expanded": [username],
        "author_repos_enumerated": a_rec["public_repos_count"],
        "sop9": {
            "branches_checked": True,
            "repos_sop9_inspected": len(a_rec["sibling_sop9_inspected"]),
            "non_default_branch_count": len(all_non_default),
            "non_default_branches": all_non_default,
            "open_prs_checked": True,
            "open_pr_count": len(all_open_prs),
            "open_prs": all_open_prs,
        },
        "sop10": {
            "contributors_expanded": [username],
            "contributors_expanded_count": 1,
            "author_repos_enumerated": a_rec["public_repos_count"],
            "authors": [a_rec],
            "org_repos_checked": False,
            "org_repos_enumerated": 0,
            "org_recent_public_repos": [],
            "org_sibling_sop9_inspected": [],
        },
    }
    payload["receipt_sha256"] = compute_receipt_sha256(payload)
    return payload


def _self_test() -> dict[str, Any]:
    """Offline deterministic self-test covering SOP-9, SOP-10, bot filter, private filter, and SHA-256."""
    mock_responses: dict[str, Any] = {
        "repos/demo-org/demo-repo": {
            "full_name": "demo-org/demo-repo",
            "default_branch": "main",
            "private": False,
            "fork": False,
            "archived": False,
            "pushed_at": "2026-12-14T10:00:00Z",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-12-14T10:00:00Z",
            "stargazers_count": 42,
            "forks_count": 5,
            "open_issues_count": 2,
            "language": "Python",
            "license": {"spdx_id": "MIT"},
            "description": "Demo repo",
            "homepage": "https://example.org",
            "html_url": "https://github.com/demo-org/demo-repo",
            "topics": ["systems"],
            "owner": {"login": "demo-org", "type": "Organization"},
        },
        "repos/demo-org/demo-repo/branches?per_page=100": [
            {"name": "main", "commit": {"sha": "1111111111111111"}, "protected": True},
            {"name": "feat/fp4-fast", "commit": {"sha": "2222222222222222"}, "protected": False},
        ],
        "repos/demo-org/demo-repo/compare/main...feat%2Ffp4-fast": {
            "ahead_by": 3,
            "behind_by": 1,
            "status": "diverged",
            "total_commits": 3,
        },
        "repos/demo-org/demo-repo/pulls?state=open&per_page=100": [
            {
                "number": 7,
                "title": "Add FP4 kernel",
                "user": {"login": "alice"},
                "head": {"ref": "feat/fp4-fast"},
                "base": {"ref": "main"},
                "draft": False,
                "created_at": "2026-12-13T00:00:00Z",
                "updated_at": "2026-12-14T00:00:00Z",
                "html_url": "https://github.com/demo-org/demo-repo/pull/7",
            }
        ],
        "repos/demo-org/demo-repo/pulls/7": {
            "changed_files": 4,
            "additions": 120,
            "deletions": 15,
            "commits": 3,
        },
        "repos/demo-org/demo-repo/contributors?per_page=100": [
            {"login": "dependabot[bot]", "type": "Bot", "contributions": 99},
            {"login": "alice", "type": "User", "contributions": 50},
        ],
        "repos/demo-org/demo-repo/commits?per_page=30": [
            {"author": {"login": "alice", "type": "User"}, "committer": {"login": "bob", "type": "User"}}
        ],
        "users/alice": {
            "name": "Alice Researcher",
            "bio": "ML systems",
            "company": "Lab",
            "blog": "https://alice.example",
            "twitter_username": None,
            "public_repos": 2,
            "followers": 100,
            "html_url": "https://github.com/alice",
        },
        "users/alice/repos?type=owner&sort=pushed&direction=desc&per_page=30": [
            {
                "full_name": "alice/secret-private",
                "name": "secret-private",
                "private": True,
                "fork": False,
                "archived": False,
                "pushed_at": "2026-12-14T11:00:00Z",
                "updated_at": "2026-12-14T11:00:00Z",
                "stargazers_count": 0,
                "default_branch": "main",
            },
            {
                "full_name": "alice/fast-quant",
                "name": "fast-quant",
                "private": False,
                "fork": False,
                "archived": False,
                "pushed_at": "2026-12-14T09:00:00Z",
                "updated_at": "2026-12-14T09:00:00Z",
                "stargazers_count": 88,
                "language": "CUDA",
                "default_branch": "main",
                "license": {"spdx_id": "Apache-2.0"},
                "description": "Fast quant kernels",
            },
        ],
        "repos/alice/fast-quant/branches?per_page=100": [
            {"name": "main", "commit": {"sha": "aaaaaaaaaaaa"}},
            {"name": "dev/nvfp4", "commit": {"sha": "bbbbbbbbbbbb"}},
        ],
        "repos/alice/fast-quant/pulls?state=open&per_page=50": [],
        "users/bob": {
            "name": "Bob",
            "bio": "",
            "company": None,
            "blog": "",
            "twitter_username": None,
            "public_repos": 0,
            "followers": 5,
            "html_url": "https://github.com/bob",
        },
        "users/bob/repos?type=owner&sort=pushed&direction=desc&per_page=30": [],
        "orgs/demo-org/repos?type=public&sort=pushed&direction=desc&per_page=30": [
            {
                "full_name": "demo-org/demo-repo",
                "name": "demo-repo",
                "private": False,
                "fork": False,
                "archived": False,
                "pushed_at": "2026-12-14T10:00:00Z",
                "updated_at": "2026-12-14T10:00:00Z",
                "stargazers_count": 42,
                "default_branch": "main",
            },
            {
                "full_name": "demo-org/sibling-tool",
                "name": "sibling-tool",
                "private": False,
                "fork": False,
                "archived": False,
                "pushed_at": "2026-12-12T10:00:00Z",
                "updated_at": "2026-12-12T10:00:00Z",
                "stargazers_count": 19,
                "default_branch": "main",
            },
        ],
        "repos/demo-org/sibling-tool/branches?per_page=100": [
            {"name": "main", "commit": {"sha": "cccccccccccc"}}
        ],
        "repos/demo-org/sibling-tool/pulls?state=open&per_page=50": [],
    }

    def fake_api(endpoint: str, *, paginate: bool = False, timeout_s: int = 45) -> Any:
        del paginate, timeout_s
        if endpoint not in mock_responses:
            raise RuntimeError(f"Unexpected mock endpoint: {endpoint}")
        return mock_responses[endpoint]

    rec = excavate_repo("demo-org/demo-repo", api_fn=fake_api)
    ok, errs = verify_receipt_integrity(rec)
    if not ok:
        raise RuntimeError(f"Self-test receipt failed integrity verification: {errs}")
    if rec["contributors_expanded"] != ["alice", "bob"]:
        raise RuntimeError(f"Bot filtering or contributor discovery failed: {rec['contributors_expanded']}")
    if rec["author_repos_enumerated"] != 1:
        raise RuntimeError(f"Private repo exclusion failed: {rec['author_repos_enumerated']}")
    if rec["sop9"]["non_default_branches"][0]["ahead_by"] != 3:
        raise RuntimeError(f"Branch compare failed: {rec['sop9']['non_default_branches']}")
    if rec["sop9"]["open_prs"][0]["changed_files"] != 4:
        raise RuntimeError(f"PR changed_files failed: {rec['sop9']['open_prs']}")
    if rec["sop10"]["org_repos_enumerated"] != 2:
        raise RuntimeError(f"Org public repo enumeration failed: {rec['sop10']['org_repos_enumerated']}")

    # Tamper detection check
    tampered = dict(rec)
    tampered["author_repos_enumerated"] = 999
    t_ok, _t_errs = verify_receipt_integrity(tampered)
    if t_ok:
        raise RuntimeError("Tamper check failed to reject modified receipt")

    # User-mode check
    u_rec = excavate_user("alice", api_fn=fake_api)
    u_ok, u_errs = verify_receipt_integrity(u_rec)
    if not u_ok or u_rec["author_repos_enumerated"] != 1:
        raise RuntimeError(f"User-mode self-test failed: {u_ok} {u_errs}")

    return {"schema": SCHEMA, "self_test": "PASS", "checks": 7}


def _default_output_path(repo: str | None, user: str | None) -> Path:
    if repo:
        owner, name = repo.split("/", 1)
        fname = f"{owner}__{name}.json"
    else:
        fname = f"user__{user}.json"
    return DEFAULT_OUT_DIR / fname


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Deterministic SOP-9 (branches/open PRs) + SOP-10 (author/org public repos) GitHub portal excavator."
    )
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--repo", help="GitHub repository in owner/repo format")
    grp.add_argument("--user", help="GitHub username (for personal blog/author portals without a single repo)")
    ap.add_argument("--out", help="Output JSON receipt path (default: ~/Projects/expedition/scratch/portal_receipts/<owner>__<repo>.json)")
    ap.add_argument("--max-contributors", type=int, default=8, help="Max human contributors to expand (default: 8)")
    ap.add_argument("--max-branch-compares", type=int, default=50, help="Max non-default branches to compare ahead/behind (default: 50)")
    ap.add_argument("--max-author-repos", type=int, default=30, help="Max public repos per contributor (default: 30)")
    ap.add_argument("--max-author-repo-deep", type=int, default=4, help="Max sibling repos per author to inspect branches/PRs (default: 4)")
    ap.add_argument("--max-org-repos", type=int, default=30, help="Max recent public org repos (default: 30)")
    ap.add_argument("--max-org-repo-deep", type=int, default=5, help="Max recent org sibling repos to inspect branches/PRs (default: 5)")
    ap.add_argument("--extra-users", default="", help="Comma-separated extra GitHub usernames (e.g. co-authors from webpage) to expand")
    ap.add_argument("--self-test", action="store_true", help="Run offline deterministic self-test")
    ap.add_argument("--json", action="store_true", help="Print compact summary JSON to stdout")
    ns = ap.parse_args(argv)

    if ns.self_test:
        print(json.dumps(_self_test(), sort_keys=True))
        return 0

    if not ns.repo and not ns.user:
        ap.error("Specify --repo owner/repo, --user username, or --self-test")

    extra = [u.strip() for u in ns.extra_users.split(",") if u.strip()]
    if ns.repo:
        receipt = excavate_repo(
            ns.repo,
            max_contributors=ns.max_contributors,
            max_branch_compares=ns.max_branch_compares,
            max_author_repos=ns.max_author_repos,
            max_author_repo_deep=ns.max_author_repo_deep,
            max_org_repos=ns.max_org_repos,
            max_org_repo_deep=ns.max_org_repo_deep,
            extra_users=extra,
        )
    else:
        receipt = excavate_user(
            ns.user,
            max_author_repos=ns.max_author_repos,
            max_author_repo_deep=max(ns.max_author_repo_deep, 8),
        )

    out_path = Path(os.path.expanduser(ns.out)) if ns.out else _default_output_path(ns.repo, ns.user)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    summary = {
        "schema": receipt["schema"],
        "target": receipt["repo"],
        "out": str(out_path),
        "receipt_sha256": receipt["receipt_sha256"],
        "non_default_branches": receipt["sop9"]["non_default_branch_count"],
        "open_prs": receipt["sop9"]["open_pr_count"],
        "contributors_expanded": receipt["contributors_expanded"],
        "author_repos_enumerated": receipt["author_repos_enumerated"],
        "org_repos_enumerated": receipt["sop10"]["org_repos_enumerated"],
    }
    if ns.json:
        print(json.dumps(summary, sort_keys=True))
    else:
        print(
            f"[portal-repo-excavate] {summary['target']} -> {summary['out']} "
            f"(sha256:{summary['receipt_sha256'][:12]}, branches={summary['non_default_branches']}, "
            f"open_prs={summary['open_prs']}, authors={len(summary['contributors_expanded'])}, "
            f"author_repos={summary['author_repos_enumerated']}, org_repos={summary['org_repos_enumerated']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
