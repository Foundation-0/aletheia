#!/usr/bin/env python3
"""PreInvocation turn/compaction reset + watermark ping delivery for aletheia-hygiene.

Antigravity has no `UserPromptSubmit` event, so before every model call this hook
incrementally scans `transcriptPath` for new `USER_INPUT` steps (and compares the
`lastUserInput` hash) to reset `turn_bytes` (and passive inspection count), and for new
`CHECKPOINT` steps (`<CONTEXT_SUMMARY>` compaction) to reset `session_bytes`.
A `hookEventName` of `UserPromptSubmit` (forward-compat) resets the turn directly.
Pending 1-line watermark pings from the PostToolUse accountant are injected once
as a `systemMessage`. Emits `{}` otherwise.
"""

from __future__ import annotations

import os
import sys


def _fail_open(hook_name: str, payload: dict, exc: BaseException) -> int:
    """Import/load-time crash must never brick the loop: log + emit an explicit fail-open verdict.

    Self-contained (does not depend on `_core_loader`/`hygiene_core`, which may be
    the very thing that failed to import, e.g. a half-written core mid-edit).
    """
    import json
    import time

    msg = f"{hook_name}: bootstrap error {type(exc).__name__}: {str(exc)[:200]} (fail-open)"
    try:
        d = os.environ.get("ALETHEIA_HYGIENE_STATE_DIR", "").strip() or os.path.expanduser("~/.cache/aletheia-hygiene")
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(os.path.join(d, "hook_errors.log"), "a", encoding="utf-8") as handle:
            handle.write(time.strftime("%Y-%m-%dT%H:%M:%S") + " " + msg + "\n")
    except BaseException:
        pass
    try:
        sys.stderr.write("[aletheia-hygiene WARNING] " + msg + "\n")
        sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except BaseException:
        pass
    return 0


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import _core_loader  # noqa: E402

    hc = _core_loader.load()
except BaseException as _exc:  # noqa: BLE001 - fail open on ANY bootstrap failure
    raise SystemExit(_fail_open("context_hygiene_reset", {}, _exc))


def _eval_sop26(role: str, payload: dict[str, Any], st: dict[str, Any]) -> str:
    """Fail-open SOP-26 / CS-36 PI Oversight one-shot directive (coordinator & root only)."""
    if role == "worker":
        return ""
    if not (isinstance(payload.get("lastUserInput"), str) and payload.get("lastUserInput", "").strip()):
        if not payload.get("transcriptPath"):
            return ""
    try:
        scripts_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import sop26_oversight_guard  # noqa: E402

        return sop26_oversight_guard.evaluate_preinvocation_for_reset(payload, st)
    except BaseException:
        return ""


def reset(payload: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    sid = hc.safe_sid(payload.get("conversationId"))
    with hc.StateTxn(policy, sid) as st:
        role = hc.resolve_role(payload, policy, st)
        if not hc.is_enforced(role, policy):
            sop26_msg = _eval_sop26(role, payload, st)
            if sop26_msg:
                return {"injectSteps": [{"systemMessage": {"systemMessage": sop26_msg}}]}
            return {}
        turn_reset = False
        if payload.get("hookEventName") == "UserPromptSubmit":
            hc.reset_turn(st)
            turn_reset = True
        if hc.check_turn_ttl(st, policy, reset=not turn_reset):
            turn_reset = True
        if hc.sync_invocation_meta(payload, st, reset=not turn_reset):
            turn_reset = True
        new_turn, compacted = hc.scan_transcript(payload, st)
        if hc.sync_input_hash(payload, st, reset=not turn_reset):
            turn_reset = True
        if new_turn and not turn_reset:
            hc.reset_turn(st)
        st["inflight"] = {}
        if compacted:
            hc.reset_session(st)
        messages: list[str] = []
        ping = st.get("pending_ping", "")
        if ping:
            messages.append(ping[:600])
            st["pending_ping"] = ""
        err_mtime = hc.error_log_mtime(policy)
        if err_mtime > float(st.get("errors_seen", 0.0)):
            st["errors_seen"] = err_mtime
            messages.append("[HYGIENE-WARN] aletheia-hygiene hook internal error logged (calls failed open): see $HOME/.cache/aletheia-hygiene/hook_errors.log")
        sop26_msg = _eval_sop26(role, payload, st)
        if sop26_msg:
            messages.append(sop26_msg)
    hc.prune_state(policy)
    if not messages:
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": m}} for m in messages]}


if __name__ == "__main__":
    raise SystemExit(hc.run_hook("context_hygiene_reset", reset))
