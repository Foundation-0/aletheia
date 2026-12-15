#!/usr/bin/env python3
"""PostToolUse budget accountant for aletheia-hygiene.

Measures the ACTUAL bytes/lines of `read_file` / `run_command` / `read_board`
results from `<brain>/.system_generated/steps/<stepIdx>/output.txt` (PostToolUse
payloads carry no tool output), falling back to the transcript `GENERIC` step or a
`read_file` span estimate. Updates `turn_bytes` (inspection calls only) and
`session_bytes` (since last compaction). Antigravity PostToolUse cannot inject
context, so threshold crossings queue ONE 1-line ping that the PreInvocation hook
(`context_hygiene_reset.py`) delivers before the next model call. Always emits `{}`.
"""

from __future__ import annotations

import json
import os
import sys


def _fail_open(hook_name: str, payload: dict, exc: BaseException) -> int:
    """Import/load-time crash must never brick the loop: log + emit an explicit fail-open verdict.

    Self-contained (does not depend on `_core_loader`/`hygiene_core`, which may be
    the very thing that failed to import, e.g. a half-written core mid-edit).
    """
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
    raise SystemExit(_fail_open("context_hygiene_post", {}, _exc))

_MAX_MEASURE = 8_388_608


def _measure_file(path: str) -> tuple[int, int] | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        size = os.fstat(fd).st_size
        lines = 0
        remaining = min(size, _MAX_MEASURE)
        while remaining > 0:
            chunk = os.read(fd, min(65536, remaining))
            if not chunk:
                break
            lines += chunk.count(b"\n")
            remaining -= len(chunk)
        return size, lines
    finally:
        os.close(fd)


def _from_transcript(payload: dict[str, Any], step: int) -> tuple[int, int] | None:
    tp = payload.get("transcriptPath")
    if not isinstance(tp, str):
        return None
    try:
        size = os.stat(tp).st_size
        with open(tp, "rb") as handle:
            handle.seek(max(0, size - 262_144))
            blob = handle.read()
    except OSError:
        return None
    for line in reversed(blob.splitlines()):
        if b'"GENERIC"' not in line:
            continue
        try:
            entry = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            continue
        if isinstance(entry, dict) and type(entry.get("step_index")) is int and entry["step_index"] in (step, step + 1):
            content = entry.get("content")
            if isinstance(content, str):
                data = content.encode("utf-8", "replace")
                return len(data), data.count(b"\n")
    return None


def _read_file_estimate(args: dict[str, Any], cwd: str) -> tuple[int, int] | None:
    raw = args.get("path") or args.get("absolutepath") or args.get("file_path") or args.get("filepath")
    if not isinstance(raw, str):
        return None
    path = os.path.expanduser(raw)
    path = path if os.path.isabs(path) else os.path.join(cwd, path)
    start = hc.as_int(args.get("startline")) or 1
    end = hc.as_int(args.get("endline"))
    total = lines = 0
    try:
        with open(path, "rb") as handle:
            for idx, line in enumerate(handle, 1):
                if idx < start:
                    continue
                if end is not None and idx > end:
                    break
                total += len(line)
                lines += 1
                if total > _MAX_MEASURE:
                    break
    except OSError:
        return None
    return total, lines


def measure(payload: dict[str, Any], name: str, args: dict[str, Any], cwd: str) -> tuple[int, int, str]:
    sg = hc.sysgen_dir(payload)
    step = hc.as_int(payload.get("stepIdx"))
    if sg is not None and step is not None:
        for idx in (step, step + 1):
            got = _measure_file(os.path.join(sg, "steps", str(idx), "output.txt"))
            if got is not None:
                return got[0], got[1], "step_output"
        got = _from_transcript(payload, step)
        if got is not None:
            return got[0], got[1], "transcript"
    if name == "read_file":
        got = _read_file_estimate(args, cwd)
        if got is not None:
            return got[0], got[1], "span_estimate"
    return 0, 0, "unmeasured"


def _pings(st: dict[str, Any], policy: dict[str, Any]) -> list[str]:
    wm = policy["post_watermarks"]
    frac = float(wm["turn_warn_fraction"])
    out: list[str] = []
    sb = int(st["session_bytes"])
    if sb >= int(wm["session_warn_bytes"]) and st["pinged_s_warn_epoch"] != st["session_epoch"]:
        st["pinged_s_warn_epoch"] = st["session_epoch"]
        out.append(f"session tool output {sb} B >= {wm['session_warn_bytes']} B since last compaction: delegate remaining excavation")
    cb = int(st.get("code_bytes", 0))
    _ms_c, code_limit = hc.tier_limits("code", policy)
    code_lim = code_limit or int(policy["h3_budget"]["max_turn_bytes"])
    if cb >= int(frac * code_lim) and st["pinged_turn_epoch"] != st["turn_epoch"]:
        st["pinged_turn_epoch"] = st["turn_epoch"]
        out.append(
            f"turn code incoming {cb}/{code_lim} B ({(100 * cb) // max(1, code_lim)}%): "
            f"approaching {code_lim} B code limit; use scripts/ext_worker_run.py"
        )
    sy = int(st.get("sym_bytes", 0))
    _ms_s, sym_limit = hc.tier_limits("symbolic", policy)
    sym_lim = sym_limit or int(policy["h3_budget"].get("max_symbolic_turn_bytes", 6144))
    if sy >= int(frac * sym_lim) and st.get("pinged_sym_epoch", -1) != st["turn_epoch"]:
        st["pinged_sym_epoch"] = st["turn_epoch"]
        out.append(
            f"turn symbolic incoming {sy}/{sym_lim} B ({(100 * sy) // max(1, sym_lim)}%): "
            f"approaching {sym_lim} B symbolic limit; use scripts/ext_worker_run.py"
        )
    return out


def account(payload: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    name = hc.tool_name(payload)
    if name not in ("read_file", "run_command", "read_board"):
        return {}
    args = hc.tool_args(payload)
    cwd = hc.payload_cwd(payload, args)
    sid = hc.safe_sid(payload.get("conversationId"))
    with hc.StateTxn(policy, sid) as st:
        role = hc.resolve_role(payload, policy, st)
        if not hc.is_enforced(role, policy):
            return {}
        hc.sync_input_hash(payload, st)
        call = payload.get("toolCall")
        call_id = call.get("id") if isinstance(call, dict) else None
        info = st["inflight"].pop(call_id[:128], None) if isinstance(call_id, str) else None
        if isinstance(info, dict):
            inspection = bool(info.get("i"))
            tier = str(info.get("tier") or "code")
        elif name == "read_file":
            _m, inspection, _e, tier = hc.check_read_file_tiered(args, policy, cwd)
        elif name == "run_command" and isinstance(args.get("commandline"), str):
            verdict = hc.classify_command(args["commandline"], policy, cwd)
            inspection = verdict.inspection
            tier = verdict.tier
        elif name == "read_board":
            inspection = False
            tier = "prose"
        else:
            inspection = False
            tier = "prose"
        nbytes, _lines, source = measure(payload, name, args, cwd)
        if source == "unmeasured":
            st["unmeasured"] = int(st.get("unmeasured", 0)) + 1
        if tier == "prose":
            st["prose_bytes"] = int(st.get("prose_bytes", 0)) + nbytes
        elif inspection:
            if tier == "symbolic":
                st["sym_bytes"] = int(st.get("sym_bytes", 0)) + nbytes
            else:
                st["code_bytes"] = int(st.get("code_bytes", 0)) + nbytes
            st["turn_bytes"] = int(st.get("code_bytes", 0)) + int(st.get("sym_bytes", 0))
        st["session_bytes"] = int(st["session_bytes"]) + nbytes
        pings = _pings(st, policy)
        if pings:
            line = "[HYGIENE-WATERMARK] " + " | ".join(pings)
            prev = st.get("pending_ping", "")
            st["pending_ping"] = (prev + " | " + line[20:]) if prev else line
    return {}


if __name__ == "__main__":
    raise SystemExit(hc.run_hook("context_hygiene_post", account))
