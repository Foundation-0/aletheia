#!/usr/bin/env python3
"""Deterministic PreToolUse frontier-routing guard for `aletheia-research` (`SOP-11c`/`K-14`).

Intercepts frontier Gemini subagent/spawn creation (`invoke_subagent` and `swarm` action `add`)
and denies mechanical rote-work dispatches that belong in free/unlimited external CLI workers.
Frontier scientific discovery remains allowed, with `[FRONTIER_SCIENCE]` or
`[FRONTIER_DISCOVERY]` as an explicit operator override tag.

Stdlib-only, zero bare asserts, zero home-path literals, LF-only. Always emits an explicit
JSON decision (`allow` or `deny`; never `{}`) and fails open on unexpected internal errors.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any


ROTE_PATTERNS = (
    r"palomar.*packag",
    r"package\s+pq-",
    r"form\s+sheet",
    r"copy-paste",
    r"backport",
    r"sha\s+check",
    r"pr\s+review\s+fix",
    r"review\s+changes",
    r"file\s+(?:an?\s+)?issue",
    r"open\s+pr",
    r"port\s+to\s+module",
    r"module\s+port",
    r"boilerplate",
    r"readme",
    r"formalization\.yaml",
    r"comparator\.json",
    r"sync\s+files",
    r"move\s+files",
    r"organize\s+folder",
    r"rename",
    r"workflow",
    r"preflight\s+ci",
    r"audit\s+fix",
    r"erratum\s+fix",
    r"conflict\s+fix",
    r"upload\s+pdf",
    r"text\s+files",
)

FRONTIER_PATTERNS = (
    r"novel\s+theorem",
    r"open\s+conjecture",
    r"open\s+problem",
    r"discover",
    r"falsif",
    r"counterexample",
    r"sop-27",
    r"layer\s+peel",
    r"cross-domain\s+braid",
    r"obstruction\s+theorem",
    r"new\s+lower\s+bound",
    r"novel\s+proof",
    r"architecture\s+design",
    r"physical\s+mechanism",
    r"spectral\s+gap\s+discovery",
    r"kaizen-core",
    r"frontier\s+science",
)

ROTE_ROLE_RE = re.compile(
    r"\b(?:PACKAGE|FORM|PR.*FIX|SHA-CHECK|ISSUE|SYNC|BACKPORT|UPLOAD|ERRATUM|CONFLICT)\b",
    re.IGNORECASE,
)
ROTE_RES = tuple(re.compile(p, re.IGNORECASE) for p in ROTE_PATTERNS)
FRONTIER_RES = tuple(re.compile(p, re.IGNORECASE) for p in FRONTIER_PATTERNS)
OVERRIDE_RE = re.compile(r"\[(?:FRONTIER_SCIENCE|FRONTIER_DISCOVERY)\]", re.IGNORECASE)

NON_FRONTIER_MODEL_TOKENS = (
    "flash",
    "hydrogen",
    "external",
    "devin",
    "swe-2",
    "muse",
    "ember",
    "opencode",
    "subq",
    "hermes",
    "hy4",
)
FRONTIER_MODEL_TOKENS = ("inherit", "pro", "neon", "carbon")


def _log_error(msg: str) -> None:
    try:
        d = os.environ.get("ALETHEIA_HYGIENE_STATE_DIR", "").strip() or os.path.expanduser("~/.cache/aletheia-hygiene")
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(os.path.join(d, "hook_errors.log"), "a", encoding="utf-8", newline="\n") as handle:
            handle.write(time.strftime("%Y-%m-%dT%H:%M:%S") + " frontier_routing_pre: " + msg + "\n")
    except BaseException:
        pass


def _ci_get(mapping: dict[str, Any], *names: str) -> Any:
    lowered = {str(k).lower(): v for k, v in mapping.items()}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return None


def _as_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _tool_call(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    call = payload.get("toolCall")
    if not isinstance(call, dict):
        call = payload.get("tool_call")
    if not isinstance(call, dict):
        call = payload
    name = _as_str(_ci_get(call, "name", "toolName", "tool_name")).lower()
    args = _ci_get(call, "args", "arguments", "input")
    if not isinstance(args, dict):
        args = call
    return name, args


def _norm_agent_name(value: str) -> str:
    return value.strip().lower().lstrip("@")


def _non_frontier_model(model: str) -> bool:
    low = model.strip().lower()
    if not low:
        return False
    return any(tok in low for tok in NON_FRONTIER_MODEL_TOKENS)


def _frontier_model(model: str) -> bool:
    low = model.strip().lower()
    if not low:
        return True
    if _non_frontier_model(low):
        return False
    if any(tok in low for tok in FRONTIER_MODEL_TOKENS):
        return True
    return "gemini" in low


def _hits(regexes: tuple[re.Pattern[str], ...], text: str) -> list[str]:
    out: list[str] = []
    for rx in regexes:
        if rx.search(text) and rx.pattern not in out:
            out.append(rx.pattern)
    return out


def _replacement_command() -> str:
    return (
        "python3 -I -B scripts/ext_worker_run.py --cli devin --model swe-2-1 "
        "--prompt '<same mechanical task>' --log scratch/LOG_DEVIN_ROTE.log "
        "--receipt scratch/RECEIPT_DEVIN_ROTE.json"
    )


def _deny_reason(kind: str, rote_hits: list[str], role_hit: bool) -> str:
    shown = ",".join(rote_hits[:4])
    if len(rote_hits) > 4:
        shown += ",..."
    role_note = " plus rote Role/name" if role_hit else ""
    return (
        f"[SOP-11c-FRONTIER-ROUTE-BLOCKED] {kind} frontier Gemini spawn matched rote/mechanical trigger(s) "
        f"{shown}{role_note}. Do not burn frontier scientific intelligence on rote work; run exactly: "
        f"{_replacement_command()} (free alternates: same script with `--cli muse --model muse-ember-1.1`, "
        "`--cli opencode --model opencode/muse-ember-1.1-free`, or `--cli hermes --model tencent/hy4-flash:free`). "
        "If this is genuinely novel science/discovery, resubmit with `[FRONTIER_SCIENCE]` and the exact frontier hypothesis."
    )


def decide(payload: dict[str, Any]) -> dict[str, Any]:
    name, args = _tool_call(payload)
    if name not in ("invoke_subagent", "swarm"):
        return {"decision": "allow"}

    if name == "swarm":
        action = _as_str(_ci_get(args, "action")).lower()
        if action != "add":
            return {"decision": "allow"}

    type_name = _norm_agent_name(_as_str(_ci_get(args, "TypeName", "type_name", "type")))
    agent_name = _norm_agent_name(_as_str(_ci_get(args, "name", "agent", "agentName")))
    model = _as_str(_ci_get(args, "Model", "model")).lower()
    role = _as_str(_ci_get(args, "Role", "role"))
    prompt = _as_str(_ci_get(args, "Prompt", "prompt", "brief", "Brief"))

    identity = agent_name or type_name
    if identity == "kaizen-core" or type_name == "image-generator":
        return {"decision": "allow"}
    if model in ("flash", "flash_lite") or _non_frontier_model(model):
        return {"decision": "allow"}
    if not _frontier_model(model):
        return {"decision": "allow"}

    text = "\n".join(x for x in (identity, role, prompt) if x)
    if OVERRIDE_RE.search(text):
        return {"decision": "allow"}

    rote_hits = _hits(ROTE_RES, text)
    frontier_hits = _hits(FRONTIER_RES, text)
    role_hit = bool(ROTE_ROLE_RE.search(identity) or ROTE_ROLE_RE.search(role))
    if (rote_hits and not frontier_hits) or (len(rote_hits) >= 2 and role_hit):
        kind = "swarm add" if name == "swarm" else "invoke_subagent"
        return {"decision": "deny", "reason": _deny_reason(kind, rote_hits, role_hit)}
    return {"decision": "allow"}


def _decide_raw(raw: str) -> dict[str, Any]:
    if not raw.strip():
        return {"decision": "allow"}
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return {"decision": "allow"}
    if not isinstance(payload, dict):
        return {"decision": "allow"}
    return decide(payload)


def _payload(tool: str, args: dict[str, Any]) -> str:
    return json.dumps({"toolCall": {"name": tool, "args": args}}, separators=(",", ":"))


def run_selftest() -> tuple[int, dict[str, Any]]:
    cases: list[tuple[str, str, str]] = [
        (
            "palomar_package_prep_denied",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "inherit", "Role": "PACKAGE-PREP", "Prompt": "Prepare Palomar package PQ-01 and copy-paste form sheet."}),
            "deny",
        ),
        (
            "pr_review_fix_denied",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "inherit", "Role": "PR-FIX", "Prompt": "Apply PR review fix and review changes."}),
            "deny",
        ),
        (
            "sha_check_denied",
            _payload("invoke_subagent", {"TypeName": "self", "Role": "SHA-CHECK", "Prompt": "Run sha check and sync files."}),
            "deny",
        ),
        (
            "file_issue_denied",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "pro", "Role": "ISSUE-FILER", "Prompt": "File an issue upstream with the erratum fix."}),
            "deny",
        ),
        (
            "novel_conjecture_counterexample_allowed",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "inherit", "Role": "FRONTIER-MATH", "Prompt": "Discover a counterexample for the open conjecture and prove a novel theorem."}),
            "allow",
        ),
        (
            "sop27_layer_peeling_allowed",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "pro", "Role": "DISCOVERY", "Prompt": "Run SOP-27 layer peel discovery across the cross-domain braid."}),
            "allow",
        ),
        (
            "frontier_tag_override_allowed",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "inherit", "Role": "PACKAGE", "Prompt": "[FRONTIER_SCIENCE] Package artifacts only after discovering the obstruction theorem."}),
            "allow",
        ),
        (
            "flash_lite_allowed",
            _payload("invoke_subagent", {"TypeName": "self", "Model": "flash_lite", "Role": "README", "Prompt": "Rewrite README boilerplate."}),
            "allow",
        ),
        (
            "swarm_kaizen_core_allowed",
            _payload("swarm", {"action": "add", "name": "kaizen-core", "brief": "Continue recursive frontier science."}),
            "allow",
        ),
        (
            "swarm_readme_formatter_denied",
            _payload("swarm", {"action": "add", "name": "readme-formatter", "brief": "Format README boilerplate and workflow text files."}),
            "deny",
        ),
        ("malformed_json_fail_open_allowed", "{\"toolCall\":", "allow"),
        (
            "swarm_hydrogen_rote_allowed",
            _payload("swarm", {"action": "add", "name": "sync-worker", "model": "gemini-4-hydrogen-xhigh", "brief": "sync files and rename workflow boilerplate"}),
            "allow",
        ),
        (
            "swarm_neon_rote_denied",
            _payload("swarm", {"action": "add", "name": "upload-pdf-worker", "model": "gemini-4-neon-xhigh", "brief": "upload pdf and organize folder text files"}),
            "deny",
        ),
    ]
    checks: list[dict[str, Any]] = []
    passed = 0
    for cid, raw, expected in cases:
        out = _decide_raw(raw)
        actual = str(out.get("decision", ""))
        ok = actual == expected and actual in ("allow", "deny") and bool(out)
        if expected == "deny":
            ok = ok and "scripts/ext_worker_run.py" in str(out.get("reason", "")) and "swe-2-1" in str(out.get("reason", ""))
        checks.append({"id": cid, "expected": expected, "actual": actual, "pass": ok})
        if ok:
            passed += 1
    if len(cases) < 10:
        raise RuntimeError("selftest invariant broken: fewer than 10 cases")
    verdict = "PASS" if passed == len(cases) else "FAIL"
    return (0 if verdict == "PASS" else 1), {
        "schema": "aletheia.frontier_routing_pre_selftest.v1",
        "verdict": verdict,
        "passed": passed,
        "total": len(cases),
        "checks": checks,
    }


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        rc, payload = run_selftest()
        print(f"[frontier-routing-selftest] verdict={payload['verdict']} ({payload['passed']}/{payload['total']} controls)")
        for chk in payload["checks"]:
            tag = "PASS" if chk["pass"] else "FAIL"
            print(f"  [{tag}] {chk['id']}: expected={chk['expected']} actual={chk['actual']}")
        return rc
    try:
        out = _decide_raw(sys.stdin.read())
    except BaseException as exc:  # noqa: BLE001 - fail open with explicit allow
        _log_error(f"{type(exc).__name__}: {str(exc)[:200]} (fail-open)")
        out = {"decision": "allow"}
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
