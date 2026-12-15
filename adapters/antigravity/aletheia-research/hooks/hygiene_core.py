#!/usr/bin/env python3
"""aletheia-hygiene core: deterministic incoming-context-bloat guard (stdlib only).

Shared by `context_hygiene_pre.py` (PreToolUse), `context_hygiene_post.py`
(PostToolUse), `context_hygiene_reset.py` (PreInvocation) and
`scripts/ext_worker_run.py` (H4 guard). Zero bare asserts, zero ML code.

Coordinator protection gates strictly on incoming text/context bytes entering
the context window (with NO restrictive tool-call count caps or blocks on
fundamental orchestration tools such as `swarm`, `write_file`, `update_steps`,
`send_message`, short `read_board` reads, or quick metadata commands).

Hook contract (Antigravity `agy-customizations/docs/hooks.md`):
  * stdin JSON is camelCase: `conversationId`, `transcriptPath`, `cwd`,
    `lastUserInput`, `hookEventName`, `toolCall{id,name,args}`, `stepIdx`.
  * PreToolUse stdout: `{"decision":"deny","reason":...}` blocks. `decision` is
    REQUIRED: agy rejects `{}` / unknown values as "tool call denied by pre-tool
    hook" (verified live 2026-12-01). Non-blocked calls therefore emit the policy
    `pretool_passthrough_decision` ("allow" matches this host's TURBO/EAGER preset;
    set "ask" on hosts that require per-call confirmation).
  * PostToolUse receives no tool output; we measure the persisted step output
    `<brain>/.system_generated/steps/<stepIdx>/output.txt` instead.
  * There is no `UserPromptSubmit` event: turn resets happen in PreInvocation by
    scanning new `USER_INPUT` transcript entries (+ `lastUserInput` hash), and
    compaction resets on new `CHECKPOINT` entries.

Role detection (exact on-disk Antigravity state, first match wins):
  transcriptPath == <BRAIN_ROOT>/<brain>/.system_generated/logs/transcript.jsonl
  1. env `ALETHEIA_HYGIENE_ROLE` in {coordinator, worker, root} (operator override).
  2. worker      : <BRAIN_ROOT>/*/.system_generated/subagents/<conversationId>.json
                   exists (every parent records each spawned subagent/swarm worker).
  3. coordinator : <brain>/.system_generated/swarm/swarm.json has
                   swarm_id == conversationId, or swarm/members.json lists
                   {"role": "coordinator", "conversation_id": conversationId}.
  4. root        : anything else (plain un-swarmed session); enforced only when
                   policy `scope.enforce_on_unswarmed_root` is true.
"""

from __future__ import annotations

import errno
import fcntl
import json
import os
import re
import sys
import time

HOOK_DIR = os.path.dirname(os.path.abspath(__file__))
POLICY_PATH = os.path.join(HOOK_DIR, "hygiene_policy.json")
STATE_SCHEMA = 1
_MAX_INFLIGHT = 32
_MAX_ERROR_LOG_BYTES = 262_144
_TRANSCRIPT_FIRST_SCAN_BYTES = 262_144
_TRANSCRIPT_MAX_SCAN_BYTES = 8_388_608
_SID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")
_ROLES = ("coordinator", "worker", "root")


class HygieneError(Exception):
    """Internal (non-policy) failure; hooks fail open on it with a logged warning."""


# --------------------------------------------------------------------------- policy

def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise HygieneError(f"duplicate policy key {key!r}")
        out[key] = value
    return out


_PASSTHROUGH_DECISIONS = ("allow", "ask", "force_ask")
_REQUIRED_SECTIONS = ("scope", "h1_read_file", "h2_commands", "h3_budget", "read_board", "h4_claude_ml", "post_watermarks", "content_tiers")
_POLICY_CACHE: dict[str, Any] = {}


def load_policy(path: str | None = None) -> dict[str, Any]:
    key = path or POLICY_PATH
    if key in _POLICY_CACHE:
        return _POLICY_CACHE[key]
    with open(key, encoding="utf-8") as handle:
        raw = handle.read()
    data = json.loads(raw, object_pairs_hook=_reject_dup_keys)
    if not isinstance(data, dict) or data.get("schema") != "aletheia.hygiene_policy.v1":
        raise HygieneError("policy schema mismatch")
    for section in _REQUIRED_SECTIONS:
        if not isinstance(data.get(section), dict):
            raise HygieneError(f"policy section {section!r} missing")
    if data.get("pretool_passthrough_decision") not in _PASSTHROUGH_DECISIONS:
        raise HygieneError("pretool_passthrough_decision must be allow|ask|force_ask")
    for rx in data["h4_claude_ml"]["patterns_ci"] + data["h4_claude_ml"]["patterns_cs"]:
        re.compile(rx)
    _POLICY_CACHE[key] = data
    return data


# --------------------------------------------------------------------------- logging / io

def state_dir(policy: dict[str, Any]) -> str:
    override = os.environ.get("ALETHEIA_HYGIENE_STATE_DIR", "").strip()
    return override if override else os.path.expanduser(str(policy.get("state_dir", "~/.cache/aletheia-hygiene")))


def _ensure_dir(path: str) -> None:
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if not os.path.isdir(path) or (st.st_mode & 0o170000) == 0o120000:
        raise HygieneError(f"state dir is not a real directory: {os.path.basename(path)}")


def log_warning(message: str) -> None:
    """Append a warning line (never raises). Also mirrors a one-liner to stderr."""
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {message}\n"
    try:
        sys.stderr.write(f"[aletheia-hygiene WARNING] {message}\n")
    except Exception:
        pass
    try:
        try:
            policy = load_policy()
        except Exception:
            policy = {}
        d = state_dir(policy)
        _ensure_dir(d)
        p = os.path.join(d, "hook_errors.log")
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            if os.lstat(p).st_size > _MAX_ERROR_LOG_BYTES:
                flags |= os.O_TRUNC
                flags &= ~os.O_APPEND
        except OSError:
            pass
        fd = os.open(p, flags, 0o600)
        try:
            os.write(fd, line.encode("utf-8", "replace"))
        finally:
            os.close(fd)
    except Exception:
        pass


def safe_sid(conversation_id: Any) -> str:
    sid = conversation_id if isinstance(conversation_id, str) else ""
    if _SID_RE.fullmatch(sid) and sid not in (".", ".."):
        return sid
    import hashlib  # lazy: rare path, keeps hook startup < 30 ms

    return "h-" + hashlib.sha256(str(conversation_id).encode("utf-8", "replace")).hexdigest()[:32]


def fresh_state(sid: str) -> dict[str, Any]:
    return {
        "v": STATE_SCHEMA,
        "sid": sid,
        "role": "",
        "role_ts": 0.0,
        "last_input_hash": "",
        "last_user_step": -1,
        "last_turn_step": -1,
        "last_cp_step": -1,
        "last_inv_num": -1,
        "last_init_steps": -1,
        "transcript_offset": -1,
        "turn_inspections": 0,
        "turn_bytes": 0,
        "code_bytes": 0,
        "sym_bytes": 0,
        "prose_bytes": 0,
        "turn_epoch": 0,
        "session_bytes": 0,
        "session_epoch": 0,
        "pending_ping": "",
        "pinged_turn_epoch": -1,
        "pinged_sym_epoch": -1,
        "pinged_s_warn_epoch": -1,
        "pinged_s_compact_epoch": -1,
        "blocks": 0,
        "last_block": "",
        "inflight": {},
        "unmeasured": 0,
        "errors_seen": 0.0,
        "sop26_last_turn_key": "",
        "updated": 0.0,
    }


def _coerce_state(raw: Any, sid: str) -> dict[str, Any]:
    base = fresh_state(sid)
    if not isinstance(raw, dict) or raw.get("v") != STATE_SCHEMA:
        return base
    for key, default in base.items():
        value = raw.get(key, default)
        if type(default) is float and type(value) is int:
            value = float(value)
        if type(value) is type(default):
            base[key] = value
    if base["role"] not in _ROLES:
        base["role"] = ""
    return base


class StateTxn:
    """flock-serialised read-modify-write of `<state_dir>/<sid>.json` (O_NOFOLLOW, atomic replace)."""

    def __init__(self, policy: dict[str, Any], sid: str) -> None:
        self.dir = state_dir(policy)
        self.sid = sid
        self.path = os.path.join(self.dir, f"{sid}.json")
        self._lock_fd = -1
        self.state: dict[str, Any] = fresh_state(sid)

    def __enter__(self) -> dict[str, Any]:
        _ensure_dir(self.dir)
        lock_path = os.path.join(self.dir, f"{self.sid}.lock")
        self._lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        fcntl.flock(self._lock_fd, fcntl.LOCK_EX)
        self.state = _coerce_state(self._read(), self.sid)
        return self.state

    def _read(self) -> Any:
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            return None
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                log_warning(f"state file for {self.sid} is a symlink; discarding")
                try:
                    os.unlink(self.path)
                except OSError:
                    pass
                return None
            raise
        try:
            with os.fdopen(fd, "rb") as handle:
                blob = handle.read(1_048_576)
        except OSError:
            return None
        try:
            return json.loads(blob.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            log_warning(f"state file for {self.sid} is corrupt; resetting")
            return None

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        try:
            if exc_type is None:
                self.state["updated"] = time.time()
                blob = json.dumps(self.state, separators=(",", ":"), sort_keys=True).encode("utf-8")
                tmp = os.path.join(self.dir, f".{self.sid}.{os.getpid()}.{time.monotonic_ns()}.tmp")
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(blob)
                    os.replace(tmp, self.path)
                except BaseException:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
                    raise
        finally:
            if self._lock_fd >= 0:
                try:
                    fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
                finally:
                    os.close(self._lock_fd)
                    self._lock_fd = -1
        return False


# --------------------------------------------------------------------------- payload helpers

def coerce_arg(value: Any) -> Any:
    """Tool args may arrive JSON-encoded (`"\\"/x\\""`, `"35"`); decode primitives safely."""
    if isinstance(value, str):
        s = value.strip()
        if s[:1] in ('"', "[", "{") or s in ("true", "false", "null") or re.fullmatch(r"-?\d+", s):
            try:
                return json.loads(s)
            except ValueError:
                return value
    return value


def tool_args(payload: dict[str, Any]) -> dict[str, Any]:
    call = payload.get("toolCall")
    args = call.get("args") if isinstance(call, dict) else None
    out: dict[str, Any] = {}
    if isinstance(args, dict):
        for key, value in args.items():
            if isinstance(key, str):
                out[key.lower()] = coerce_arg(value)
    return out


def tool_name(payload: dict[str, Any]) -> str:
    call = payload.get("toolCall")
    name = call.get("name") if isinstance(call, dict) else ""
    return name if isinstance(name, str) else ""


def as_int(value: Any) -> int | None:
    value = coerce_arg(value)
    if type(value) is int:
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def sysgen_dir(payload: dict[str, Any]) -> str | None:
    tp = payload.get("transcriptPath")
    if not isinstance(tp, str) or not tp.strip():
        return None
    logs = os.path.dirname(tp)
    sg = os.path.dirname(logs)
    if os.path.basename(logs) == "logs" and os.path.basename(sg) == ".system_generated":
        return sg
    return None


def payload_cwd(payload: dict[str, Any], args: dict[str, Any] | None = None) -> str:
    for candidate in ((args or {}).get("cwd"), payload.get("cwd")):
        if isinstance(candidate, str) and candidate.strip():
            return candidate
    ws = payload.get("workspacePaths")
    if isinstance(ws, list) and ws and isinstance(ws[0], str):
        return ws[0]
    return os.path.expanduser("~")


# --------------------------------------------------------------------------- role detection

def detect_role(payload: dict[str, Any], policy: dict[str, Any]) -> str:
    env_name = str(policy["scope"].get("role_env_override", "ALETHEIA_HYGIENE_ROLE"))
    forced = os.environ.get(env_name, "").strip().lower()
    if forced in _ROLES:
        return forced
    conv = payload.get("conversationId")
    sg = sysgen_dir(payload)
    if not isinstance(conv, str) or not conv or sg is None:
        return "root"
    if _SID_RE.fullmatch(conv):
        brain_root = os.path.dirname(os.path.dirname(sg))
        try:
            with os.scandir(brain_root) as entries:
                for entry in entries:
                    if os.path.isfile(os.path.join(entry.path, ".system_generated", "subagents", conv + ".json")):
                        return "worker"
        except OSError:
            pass
    swarm_dir = os.path.join(sg, "swarm")
    try:
        with open(os.path.join(swarm_dir, "swarm.json"), encoding="utf-8") as handle:
            sj = json.loads(handle.read(65536))
        if isinstance(sj, dict) and sj.get("swarm_id") == conv:
            return "coordinator"
    except (OSError, ValueError):
        pass
    try:
        with open(os.path.join(swarm_dir, "members.json"), encoding="utf-8") as handle:
            members = json.loads(handle.read())
        table = members.get("members") if isinstance(members, dict) else None
        if isinstance(table, dict):
            for entry in table.values():
                if isinstance(entry, dict) and entry.get("conversation_id") == conv:
                    return "coordinator" if entry.get("role") == "coordinator" else "worker"
    except (OSError, ValueError):
        pass
    return "root"


def resolve_role(payload: dict[str, Any], policy: dict[str, Any], state: dict[str, Any]) -> str:
    now = time.time()
    cached = state.get("role", "")
    ttl = float(policy["scope"].get("root_role_recheck_seconds", 120))
    env_name = str(policy["scope"].get("role_env_override", "ALETHEIA_HYGIENE_ROLE"))
    if not os.environ.get(env_name, "").strip():
        if cached in ("coordinator", "worker"):
            return cached
        if cached == "root" and now - float(state.get("role_ts", 0.0)) < ttl:
            return cached
    role = detect_role(payload, policy)
    state["role"] = role
    state["role_ts"] = now
    return role


def is_enforced(role: str, policy: dict[str, Any]) -> bool:
    if role in policy["scope"].get("enforce_roles", ["coordinator"]):
        return True
    return role == "root" and bool(policy["scope"].get("enforce_on_unswarmed_root", False))


# --------------------------------------------------------------------------- turn tracking

def input_hash(payload: dict[str, Any]) -> str:
    text = payload.get("lastUserInput")
    if not isinstance(text, str) or not text:
        return ""
    import zlib  # lazy: keep hook startup minimal

    data = text.encode("utf-8", "replace")
    return f"{zlib.crc32(data):08x}{zlib.adler32(data):08x}{len(data):x}"


def reset_turn(state: dict[str, Any]) -> None:
    state["turn_inspections"] = 0
    state["turn_bytes"] = 0
    state["code_bytes"] = 0
    state["sym_bytes"] = 0
    state["prose_bytes"] = 0
    state["turn_epoch"] = int(state.get("turn_epoch", 0)) + 1
    state["inflight"] = {}
    ping = str(state.get("pending_ping", ""))
    if ping:
        parts = [p.strip() for p in ping.removeprefix("[HYGIENE-WATERMARK]").split("|")]
        kept = [
            p for p in parts
            if p and not p.startswith((
                "turn incoming context",
                "turn code incoming",
                "turn symbolic incoming",
                "turn inspection",
            ))
        ]
        state["pending_ping"] = ("[HYGIENE-WATERMARK] " + " | ".join(kept)) if kept else ""


def reset_session(state: dict[str, Any]) -> None:
    state["session_bytes"] = 0
    state["session_epoch"] = int(state.get("session_epoch", 0)) + 1


def sync_input_hash(payload: dict[str, Any], state: dict[str, Any], *, reset: bool = True) -> bool:
    """Cheap turn detector usable from any hook: new `lastUserInput` => new turn."""
    h = input_hash(payload)
    if h and h != state.get("last_input_hash"):
        first = state.get("last_input_hash") == ""
        state["last_input_hash"] = h
        if not first:
            if reset:
                reset_turn(state)
            return True
    return False


def check_turn_ttl(state: dict[str, Any], policy: dict[str, Any], *, now: float | None = None, reset: bool = True) -> bool:
    """Reset stale per-turn state after `turn_ttl_seconds` of inactivity."""
    ttl = float(policy["h3_budget"].get("turn_ttl_seconds", 30))
    updated = float(state.get("updated", 0.0))
    cur = time.time() if now is None else float(now)
    if ttl > 0.0 and updated > 0.0 and (cur - updated) >= ttl:
        if reset:
            reset_turn(state)
        return True
    return False


def sync_invocation_meta(payload: dict[str, Any], state: dict[str, Any], *, reset: bool = True) -> bool:
    """Detect a fresh executor invocation loop via `initialNumSteps` / `invocationNum`."""
    inv = as_int(payload.get("invocationNum"))
    init = as_int(payload.get("initialNumSteps"))
    prev_inv = int(state.get("last_inv_num", -1))
    prev_init = int(state.get("last_init_steps", -1))
    new_run = False
    if prev_init >= 0 and init is not None and init > prev_init:
        new_run = True
    elif prev_inv >= 0 and inv is not None and inv < prev_inv:
        new_run = True
    if inv is not None:
        state["last_inv_num"] = inv
    if init is not None:
        state["last_init_steps"] = init
    if new_run and reset:
        reset_turn(state)
    return new_run


def _is_hook_sdk_system_message(entry: dict[str, Any]) -> bool:
    if entry.get("source") == "SYSTEM_SDK":
        return True
    content = entry.get("content")
    if not isinstance(content, str):
        return False
    head = content[:200]
    if "was injected by a PreInvocation hook:" in head:
        return True
    return head.lstrip().startswith(("[HYGIENE-", "[aletheia-", "[SOP-12"))


def _is_turn_ending_planner(entry: dict[str, Any]) -> bool:
    tcs = entry.get("tool_calls")
    if not isinstance(tcs, list) or len(tcs) == 0:
        return True
    return any(isinstance(tc, dict) and tc.get("name") == "swarm_wait" for tc in tcs)


def _is_swarm_wait_result(entry: dict[str, Any]) -> bool:
    content = entry.get("content")
    if not isinstance(content, str) or "Waiting for a message" not in content:
        return False
    body_lines = [
        ln.strip() for ln in content.splitlines()
        if ln.strip() and not ln.strip().startswith(("Created At:", "Completed At:"))
    ]
    if not body_lines:
        return False
    body = body_lines[0]
    return len(body_lines) <= 2 and len(body) < 240 and body.startswith("Waiting for a message")


def scan_transcript(payload: dict[str, Any], state: dict[str, Any]) -> tuple[bool, bool]:
    """Incrementally scan transcript for new turns/wakeups and compaction. Returns (new_turn, compacted)."""
    tp = payload.get("transcriptPath")
    if not isinstance(tp, str) or not tp:
        return False, False
    try:
        size = os.stat(tp).st_size
    except OSError:
        return False, False
    offset = int(state.get("transcript_offset", -1))
    first = offset < 0
    if not first and size == offset:
        return False, False
    if first or offset > size:
        offset = max(0, size - _TRANSCRIPT_FIRST_SCAN_BYTES)
    if size - offset > _TRANSCRIPT_MAX_SCAN_BYTES:
        offset = size - _TRANSCRIPT_MAX_SCAN_BYTES
    new_turn = compacted = False
    last_user = int(state.get("last_user_step", -1))
    last_cp = int(state.get("last_cp_step", -1))
    last_turn = int(state.get("last_turn_step", -1))
    pos = offset
    try:
        with open(tp, "rb") as handle:
            handle.seek(offset)
            if offset > 0 and (first or offset == size - _TRANSCRIPT_MAX_SCAN_BYTES):
                handle.readline()
            pos = handle.tell()
            while True:
                line = handle.readline()
                if not line or not line.endswith(b"\n"):
                    break
                pos = handle.tell()
                is_user = b'"USER_INPUT"' in line
                is_cp = b'"CHECKPOINT"' in line
                is_sys = b'"SYSTEM_MESSAGE"' in line
                is_pr = b'"PLANNER_RESPONSE"' in line
                is_wait = b"Waiting for a message" in line
                if not (is_user or is_cp or is_sys or is_pr or is_wait):
                    continue
                try:
                    entry = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                step = entry.get("step_index")
                step = step if type(step) is int else -1
                kind = entry.get("type")
                if kind == "USER_INPUT":
                    if step > last_user or (step < 0 and not first):
                        if step > last_user:
                            last_user = step
                        if step > last_turn:
                            last_turn = step
                        new_turn = True
                elif kind == "CHECKPOINT":
                    if step > last_cp or (step < 0 and not first):
                        if step > last_cp:
                            last_cp = step
                        compacted = True
                elif kind == "SYSTEM_MESSAGE":
                    if not _is_hook_sdk_system_message(entry) and (step > last_turn or (step < 0 and not first)):
                        if step > last_turn:
                            last_turn = step
                        new_turn = True
                elif kind == "PLANNER_RESPONSE":
                    if _is_turn_ending_planner(entry) and (step > last_turn or (step < 0 and not first)):
                        if step > last_turn:
                            last_turn = step
                        new_turn = True
                elif kind == "GENERIC":
                    if _is_swarm_wait_result(entry) and (step > last_turn or (step < 0 and not first)):
                        if step > last_turn:
                            last_turn = step
                        new_turn = True
    except OSError:
        return False, False
    state["transcript_offset"] = pos
    state["last_user_step"] = last_user
    state["last_cp_step"] = last_cp
    state["last_turn_step"] = last_turn
    if first:
        return False, False
    return new_turn, compacted


# --------------------------------------------------------------------------- path helpers

def _name_matches(name: str, globs: list[str]) -> bool:
    import fnmatch  # lazy: Python 3.14 fnmatch import adds ~10ms

    return any(fnmatch.fnmatchcase(name, g) for g in globs)


def _file_size(path: str) -> int | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_size if os.path.isfile(path) else None


def _count_lines(path: str, limit_bytes: int = 65536) -> int:
    try:
        with open(path, "rb") as handle:
            blob = handle.read(limit_bytes)
    except OSError:
        return 0
    return blob.count(b"\n") + (1 if blob and not blob.endswith(b"\n") else 0)


# --------------------------------------------------------------------------- H1 read_file

def _measure_read_file_slice(
    path: str,
    start: int | None,
    end: int | None,
    byte_offset: int,
    max_scan_bytes: int,
    stop_after_bytes: int,
    cut_width: int | None = None,
) -> tuple[int, bool]:
    """Measure incoming bytes for lines [start..end] starting at byte_offset.

    Stops reading early as soon as incoming bytes exceed `stop_after_bytes`.
    Returns `(byte_count, exceeded_stop)`.
    """
    size = _file_size(path)
    if size is None:
        return 0, False
    eff_start = 1 if (start is None or start < 1) else start
    eff_offset = max(0, byte_offset)
    if end is not None and end < eff_start:
        return 0, False
    if eff_start == 1 and end is None and cut_width is None:
        rem = max(0, size - eff_offset)
        return rem, rem > stop_after_bytes
    try:
        handle = open(path, "rb")
    except OSError:
        return 0, False
    try:
        rem_chunk = b""
        scanned = 0
        if eff_start > 1:
            needed_newlines = eff_start - 1
            while needed_newlines > 0 and scanned < max_scan_bytes:
                chunk = handle.read(min(65536, max_scan_bytes - scanned))
                if not chunk:
                    break
                scanned += len(chunk)
                cnt = chunk.count(b"\n")
                if cnt >= needed_newlines:
                    idx = -1
                    for _ in range(needed_newlines):
                        idx = chunk.find(b"\n", idx + 1)
                    rem_chunk = chunk[idx + 1:]
                    needed_newlines = 0
                    break
                needed_newlines -= cnt
            if needed_newlines > 0:
                if end is None and scanned >= max_scan_bytes:
                    return size, size > stop_after_bytes
                if end is not None and scanned >= max_scan_bytes:
                    span = end - eff_start + 1
                    if cut_width is not None:
                        est = span * (cut_width + 1)
                        return est, est > stop_after_bytes
                    if span > 200:
                        return stop_after_bytes + 1, True
                return 0, False
        start_pos = scanned - len(rem_chunk)
        if end is None and cut_width is None:
            rem = max(0, (size - start_pos) - eff_offset)
            return rem, rem > stop_after_bytes
        if cut_width is not None:
            handle.seek(start_pos)
            total = 0
            lines_left = (end - eff_start + 1) if end is not None else None
            cap = cut_width + 1
            for line in handle:
                total += min(len(line), cap)
                if lines_left is not None:
                    lines_left -= 1
                    if lines_left <= 0:
                        break
                if total - eff_offset > stop_after_bytes:
                    rem = max(0, total - eff_offset)
                    return rem, True
            rem = max(0, total - eff_offset)
            return rem, rem > stop_after_bytes
        total = 0
        lines_left = end - eff_start + 1
        buf = rem_chunk
        while lines_left > 0:
            if not buf:
                buf = handle.read(65536)
                if not buf:
                    break
            nl_cnt = buf.count(b"\n")
            if nl_cnt < lines_left:
                total += len(buf)
                lines_left -= nl_cnt
                buf = b""
            else:
                idx = -1
                for _ in range(lines_left):
                    idx = buf.find(b"\n", idx + 1)
                total += idx + 1
                lines_left = 0
            if total - eff_offset > stop_after_bytes:
                rem = max(0, total - eff_offset)
                return rem, True
        rem = max(0, total - eff_offset)
        return rem, rem > stop_after_bytes
    except OSError:
        return 0, False
    finally:
        handle.close()


_TIER_RANK = {"prose": 0, "code": 1, "symbolic": 2}
_SYMBOLIC_NAME_PREFIXES = ("sha256sums", "sha512sums", "md5sums", "checksums")
_SYMBOLIC_TXT_SUFFIXES = ("_trace.txt", "_sass.txt", "_ptx.txt", "_hex.txt", "_dump.txt", "_ast.txt", ".log.txt")
_SYMBOLIC_TXT_PREFIXES = ("sass_", "trace_", "hex_", "dump_", "ptx_")
_SAMPLE_RX_CACHE: dict[str, re.Pattern[str]] = {}


def _sample_rx(name: str, pattern: str) -> re.Pattern[str]:
    rx = _SAMPLE_RX_CACHE.get(name)
    if rx is None:
        rx = re.compile(pattern)
        _SAMPLE_RX_CACHE[name] = rx
    return rx


def _merge_tier(t1: str, t2: str) -> str:
    return t1 if _TIER_RANK.get(t1, 0) >= _TIER_RANK.get(t2, 0) else t2


def _classify_sample(blob: bytes) -> str:
    text = blob[:2048].decode("utf-8", "replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][:32]
    if not lines:
        return "prose"
    n = len(lines)
    json_hits = sum(
        1 for ln in lines
        if (ln.startswith(("{", "[")) and (ln.endswith(("}", "]", ",")) or '":' in ln)) or '": ' in ln
    )
    if json_hits >= max(2, n // 2) or (n == 1 and lines[0].startswith(("{", "[")) and len(lines[0]) > 200):
        return "symbolic"
    hex_rx = _sample_rx("hex", r"^(?:0x)?[0-9a-fA-F]{32,}\b|\b[0-9a-fA-F]{64}\b")
    if sum(1 for ln in lines if hex_rx.search(ln)) >= max(2, n // 2):
        return "symbolic"
    sass_rx = _sample_rx("sass", r"(?:/\*[0-9a-fA-F]{4,}\*/|^\s*[0-9a-fA-F]{4,8}:\s+[0-9a-fA-F]{2,}|\b(?:FFMA|IMAD|HFMA2|LDG|STG|MOV|ISETP|BRA|EXIT|S2R|BAR\.SYNC)\b)")
    if sum(1 for ln in lines if sass_rx.search(ln)) >= max(2, max(1, n // 3)):
        return "symbolic"
    if sum(1 for ln in lines if ln.count("\t") >= 2 or ln.count(",") >= 4) >= max(3, (n * 2) // 3):
        return "symbolic"
    if sum(1 for ln in lines if ln.startswith(("Module(body=[", "FunctionDef(", "Assign(", "Call(", "Expr(", "BinOp("))) >= 2:
        return "symbolic"
    code_rx = _sample_rx("code", r"^(?:def |class |import |from |#include\b|fn |pub fn |struct |theorem |lemma |inductive |namespace |function |const |let |export |return |if\s*\(|for\s*\()")
    if sum(1 for ln in lines if code_rx.match(ln)) >= max(3, max(1, n // 3)):
        return "code"
    return "prose"


def classify_path_tier(
    path: str,
    policy: dict[str, Any],
    *,
    byte_offset: int = 0,
    sample_file: bool = True,
) -> str:
    """Classify a path into 'prose' (unlimited), 'code' (<=12 KiB/24 KiB), or 'symbolic' (<=3 KiB/6 KiB)."""
    tiers = policy.get("content_tiers", {})
    base = os.path.basename(path)
    low = base.lower()
    ext = os.path.splitext(low)[1]
    norm_path = path.replace("\\", "/").lower()
    if base == "output.txt" and ("/.system_generated/steps/" in norm_path or "/steps/" in norm_path):
        return "symbolic"
    if low.startswith(_SYMBOLIC_NAME_PREFIXES) or low in {n.lower() for n in tiers.get("symbolic_names", [])}:
        return "symbolic"
    if ext in {e.lower() for e in tiers.get("symbolic_exts", [])}:
        return "symbolic"
    if ext == ".txt" and (low.endswith(_SYMBOLIC_TXT_SUFFIXES) or low.startswith(_SYMBOLIC_TXT_PREFIXES)):
        return "symbolic"
    if ext in {e.lower() for e in tiers.get("code_exts", [])} or low in {n.lower() for n in tiers.get("code_names", [])}:
        return "code"
    if ext in (".md", ".markdown", ".rst", ".adoc", ".org"):
        return "prose"
    prose_exts = {e.lower() for e in tiers.get("prose_exts", [".md", ".markdown", ".rst", ".adoc", ".org", ".txt"])}
    prose_names = {n.lower() for n in tiers.get("prose_names", ["README", "CHANGELOG", "LICENSE", "NOTICE", "AUTHORS"])}
    if ext in prose_exts or low in prose_names:
        if sample_file and os.path.isfile(path):
            try:
                with open(path, "rb") as handle:
                    if byte_offset > 0:
                        handle.seek(byte_offset)
                    blob = handle.read(2048)
                return _classify_sample(blob)
            except OSError:
                return "prose"
        return "prose"
    if sample_file and os.path.isfile(path):
        try:
            with open(path, "rb") as handle:
                if byte_offset > 0:
                    handle.seek(byte_offset)
                blob = handle.read(2048)
            sample_tier = _classify_sample(blob)
            return sample_tier if sample_tier != "prose" else "symbolic"
        except OSError:
            return "symbolic"
    return "symbolic"


def tier_limits(tier: str, policy: dict[str, Any]) -> tuple[int | None, int | None]:
    """Return (max_single_bytes, max_turn_bytes) for tier ('prose' returns (None, None))."""
    if tier == "prose":
        return None, None
    tiers = policy.get("content_tiers", {})
    tcfg = tiers.get(tier, {}) if isinstance(tiers, dict) else {}
    if tier == "symbolic":
        ms = int(tcfg.get("max_single_bytes", 3072))
        mt = int(tcfg.get("max_turn_bytes", policy["h3_budget"].get("max_symbolic_turn_bytes", 6144)))
        return ms, mt
    ms = int(tcfg.get("max_single_bytes", policy["h1_read_file"].get("max_single_bytes", 12288)))
    mt = int(tcfg.get("max_turn_bytes", policy["h3_budget"].get("max_turn_bytes", 24576)))
    return ms, mt


def check_read_file_tiered(args: dict[str, Any], policy: dict[str, Any], cwd: str) -> tuple[str | None, bool, int, str]:
    """Return (violation_message | None, counts_as_inspection, estimated_bytes, tier)."""
    cfg = policy["h1_read_file"]
    raw_path = args.get("path") or args.get("absolutepath") or args.get("file_path") or args.get("filepath")
    if not isinstance(raw_path, str) or not raw_path:
        return None, True, 0, "prose"
    path = os.path.expanduser(raw_path)
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    name = os.path.basename(path)
    if os.path.splitext(name)[1].lower() in [e.lower() for e in cfg["image_exts"]]:
        return None, False, 0, "prose"
    size = _file_size(path)
    if size is None:
        return None, True, 0, "prose"
    start = as_int(args.get("startline"))
    end = as_int(args.get("endline"))
    byte_offset = as_int(args.get("byteoffset")) or 0
    tier = classify_path_tier(path, policy, byte_offset=max(0, byte_offset))
    max_single, _max_turn = tier_limits(tier, policy)
    max_scan = int(cfg.get("max_scan_bytes", 16_777_216))
    if max_single is None:
        if start is None and end is None and byte_offset <= 0:
            return None, True, size, "prose"
        slice_bytes, _ = _measure_read_file_slice(path, start, end, byte_offset, max_scan, max_scan)
        return None, True, slice_bytes, "prose"
    bounded = start is not None and end is not None
    if not bounded and start is None and byte_offset <= 0 and size > max_single:
        return (
            f"[HYGIENE-H1 BLOCKED] read_file of {tier} `{name}` ({size} B > {max_single} B {tier} single-call limit) without StartLine/EndLine. "
            f"Pass StartLine/EndLine slicing <= {max_single} B, or delegate via scripts/ext_worker_run.py."
        ), True, size, tier
    slice_bytes, exceeded = _measure_read_file_slice(path, start, end, byte_offset, max_scan, max_single)
    if exceeded or slice_bytes > max_single:
        return (
            f"[HYGIENE-H1 BLOCKED] read_file slice of {tier} `{name}` (~{slice_bytes} B > {max_single} B {tier} single-call limit) in @coordinator. "
            f"Narrow StartLine/EndLine to <= {max_single} B or delegate via scripts/ext_worker_run.py."
        ), True, slice_bytes, tier
    return None, True, slice_bytes, tier


def check_read_file(args: dict[str, Any], policy: dict[str, Any], cwd: str) -> tuple[str | None, bool, int]:
    """Return (violation_message | None, counts_as_inspection, estimated_bytes)."""
    msg, insp, est, _tier = check_read_file_tiered(args, policy, cwd)
    return msg, insp, est


# --------------------------------------------------------------------------- shell analyzer

_HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(?:(['\"])([A-Za-z_][A-Za-z0-9_]*)\1|\\?([A-Za-z_][A-Za-z0-9_]*))")
_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
_SHELL_VAR_CHECK_RE = re.compile(r"(?<!\\)\$[A-Za-z_{(]")
_ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)
_SUB_RE = re.compile(r"__ALSUB(\d+)__")
_CONT_RE = re.compile(r"\\\r?\n")
_VENV_PKG_IMPORT_RE = re.compile(
    r"(?:^|\n|;)\s*(?:from|import)\s+(torch|numpy|scipy|safetensors|transformers|datasets|sympy|huggingface_hub|pytest|vllm|pynvml)\b"
)
_VENV_ONLY_MODULES = (
    "torch", "numpy", "scipy", "safetensors", "transformers",
    "datasets", "sympy", "huggingface_hub", "pytest", "vllm", "pynvml",
)
_PREFIX_WORDS = {"time", "nohup", "exec", "command", "builtin", "then", "do", "else", "elif", "if", "while", "until", "!", "{", "setsid", "sudo"}
_VALUE_FLAGS = {
    "head": {"-n", "-c"}, "tail": {"-n", "-c"}, "cut": {"-c", "-f", "-d", "-b"}, "sort": {"-k", "-t", "-o"},
    "grep": {"-e", "-f", "-m", "-A", "-B", "-C", "--include", "--exclude"}, "egrep": {"-e", "-f", "-m", "-A", "-B", "-C"},
    "fgrep": {"-e", "-f", "-m", "-A", "-B", "-C"}, "rg": {"-e", "-g", "-t", "-T", "-m", "-A", "-B", "-C", "-r", "-M", "--glob", "--type"},
    "sed": {"-e", "-f"}, "awk": {"-F", "-v", "-f"}, "gawk": {"-F", "-v", "-f"}, "mawk": {"-F", "-v", "-f"},
    "jq": {"--arg", "--argjson", "--slurpfile", "--rawfile", "-f", "--indent"}, "uniq": {"-f", "-s", "-w"},
    "nl": {"-b", "-w", "-s", "-v"}, "find": set(), "ls": set(), "xxd": {"-l", "-s", "-c"}, "od": {"-N", "-j", "-t"},
}
_PATTERN_FIRST = {"grep", "egrep", "fgrep", "rg", "sed", "awk", "gawk", "mawk", "jq"}
_PY_RE = re.compile(r"^python(?:\d+(?:\.\d+)?)?$")


def _scan_line_heredocs(line: str, in_sq: bool, in_dq: bool) -> tuple[list[str], bool, bool]:
    delims: list[str] = []
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and not in_sq:
            i += 2
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            i += 1
            continue
        if ch == '"' and not in_sq:
            in_dq = not in_dq
            i += 1
            continue
        if not in_sq and not in_dq:
            if ch == "#" and (i == 0 or line[i - 1] in " \t;|&()"):
                break
            if ch == "<" and i + 1 < n and line[i + 1] == "<":
                m = _HEREDOC_RE.match(line, i)
                if m is not None:
                    delims.append(m.group(2) or m.group(3))
                    i = m.end()
                    continue
        i += 1
    return delims, in_sq, in_dq


def _strip_heredocs(cmd: str) -> tuple[str, list[str]]:
    lines = cmd.split("\n")
    out: list[str] = []
    bodies: list[str] = []
    in_sq = False
    in_dq = False
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        delims, in_sq, in_dq = _scan_line_heredocs(line, in_sq, in_dq)
        i += 1
        for delim in delims:
            body: list[str] = []
            while i < len(lines) and lines[i].strip() != delim:
                body.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def _extract_subs(cmd: str) -> tuple[str, list[str]]:
    """Replace `$(...)` / backtick bodies by `__ALSUBn__` placeholders (outside single quotes)."""
    subs: list[str] = []
    out: list[str] = []
    i, n = 0, len(cmd)
    in_single = in_double = False
    while i < n:
        ch = cmd[i]
        if ch == "\\" and not in_single and i + 1 < n:
            out.append(cmd[i:i + 2])
            i += 2
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            out.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
            i += 1
            continue
        if not in_single and ch == "$" and i + 1 < n and cmd[i + 1] == "(":
            depth, j = 1, i + 2
            sq = dq = False
            while j < n and depth:
                c = cmd[j]
                if c == "\\" and not sq:
                    j += 2
                    continue
                if c == "'" and not dq:
                    sq = not sq
                elif c == '"' and not sq:
                    dq = not dq
                elif not sq and not dq:
                    if c == "(":
                        depth += 1
                    elif c == ")":
                        depth -= 1
                j += 1
            body = cmd[i + 2:j - 1] if depth == 0 else cmd[i + 2:]
            subs.append(body)
            out.append(f"__ALSUB{len(subs) - 1}__")
            i = j
            continue
        if not in_single and ch == "`":
            j = cmd.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(cmd[i + 1:j])
            out.append(f"__ALSUB{len(subs) - 1}__")
            i = j + 1
            continue
        out.append(ch)
        i += 1
    return "".join(out), subs


def _tokenize(cmd: str) -> list[tuple[str, str]]:
    """Return [(kind, text)] with kind in {'w','sep','redir'}; newline is a separator."""
    import shlex  # lazy: only needed when parsing shell commands

    lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = False
    lex.commenters = "#"
    lex.wordchars += "$%+,:@^!{}[]=~-./*?\\"
    tokens: list[tuple[str, str]] = []
    try:
        for tok in lex:
            if tok and all(c in ";&|()<>\n" for c in tok):
                tokens.append(("redir" if ("<" in tok or ">" in tok) else "sep", tok))
            else:
                tokens.append(("w", tok))
    except ValueError:
        for tok in cmd.replace(";", " ; ").replace("|", " | ").split():
            tokens.append(("sep" if tok in (";", "|", "&&", "||") else "w", tok))
    return tokens


def _expand(text: str, env: dict[str, str]) -> str:
    def repl(m: re.Match[str]) -> str:
        name = m.group(1) or m.group(2)
        if name in env:
            return env[name]
        if name == "HOME":
            return os.path.expanduser("~")
        return m.group(0)

    out = text
    for _ in range(4):
        nxt = _VAR_RE.sub(repl, out)
        if nxt == out:
            break
        out = nxt
    if out.startswith("~"):
        out = os.path.expanduser(out)
    return out


class Segment:
    __slots__ = (
        "verb", "args", "redirects", "stdin_files", "heredoc",
        "stdout_to_file", "raw_verb", "subs", "pipe", "local_env", "unset_env", "exported_env", "time_after_env",
    )

    def __init__(self) -> None:
        self.verb = ""
        self.raw_verb = ""
        self.args: list[str] = []
        self.redirects: list[str] = []
        self.stdin_files: list[str] = []
        self.heredoc = False
        self.stdout_to_file = False
        self.subs: list[int] = []
        self.pipe = 0
        self.local_env: dict[str, str] = {}
        self.unset_env: set[str] = set()
        self.exported_env: dict[str, str] = {}
        self.time_after_env = False


def parse_command(cmd: str) -> tuple[list[Segment], list[str], list[str], dict[str, str]]:
    """Parse into (segments, substitution bodies, heredoc bodies, assigned vars)."""
    stripped, heredocs = _strip_heredocs(_CONT_RE.sub(" ", cmd))
    body, subs = _extract_subs(stripped)
    tokens = _tokenize(body)
    env: dict[str, str] = {}
    exported_env: dict[str, str] = {}
    segments: list[Segment] = []
    cur: list[tuple[str, str]] = []
    pipe = [0]

    def flush() -> None:
        if cur:
            seg = _build_segment(cur, env)
            if seg is not None:
                seg.pipe = pipe[0]
                if seg.verb in ("export", "declare", "readonly"):
                    exported_env.update(seg.local_env)
                elif seg.verb == "unset":
                    for name in seg.args:
                        exported_env.pop(name, None)
                seg.exported_env = dict(exported_env)
                segments.append(seg)
        cur.clear()

    for kind, text in tokens:
        if kind == "sep":
            flush()
            if text not in ("|", "|&"):
                pipe[0] += 1
        else:
            cur.append((kind, text))
    flush()
    return segments, subs, heredocs, env


def _build_segment(tokens: list[tuple[str, str]], env: dict[str, str]) -> Segment | None:
    seg = Segment()
    words: list[str] = []
    i = 0
    while i < len(tokens):
        kind, text = tokens[i]
        if kind == "redir":
            target = tokens[i + 1][1] if i + 1 < len(tokens) and tokens[i + 1][0] == "w" else ""
            fd_prefixed = bool(words) and words[-1].isdigit() and words[-1] != "1"
            if fd_prefixed:
                words.pop()
            if text.startswith("<<") and not text.startswith("<<<"):
                seg.heredoc = True
            elif text == "<" and target:
                seg.stdin_files.append(_expand(target, env))
            if target:
                seg.redirects.append(_expand(target, env))
                i += 1
            if (">" in text) and not fd_prefixed and target != "&1" and not target.startswith("&"):
                seg.stdout_to_file = True
            if text in ("&>", "&>>") and target:
                seg.stdout_to_file = True
            if text == ">&" and target and not target.isdigit():
                seg.stdout_to_file = True
            i += 1
            continue
        words.append(text)
        i += 1
    for w in words:
        seg.subs.extend(int(m.group(1)) for m in _SUB_RE.finditer(w))
    # strip assignments and prefix words
    idx = 0
    while idx < len(words):
        w = words[idx]
        m = _ASSIGN_RE.match(w)
        if m:
            val = _expand(m.group(2), env)
            env[m.group(1)] = val
            seg.local_env[m.group(1)] = val
            idx += 1
            continue
        base = os.path.basename(w)
        if base in ("export", "local", "readonly", "declare"):
            for rest in words[idx + 1:]:
                m2 = _ASSIGN_RE.match(rest)
                if m2:
                    val2 = _expand(m2.group(2), env)
                    env[m2.group(1)] = val2
                    seg.local_env[m2.group(1)] = val2
            seg.verb = base
            seg.raw_verb = w
            return seg
        if base in _PREFIX_WORDS:
            if base == "time" and seg.local_env:
                seg.time_after_env = True
            idx += 1
            continue
        if base == "env":
            idx += 1
            while idx < len(words) and (words[idx].startswith("-") or _ASSIGN_RE.match(words[idx])):
                tok = words[idx]
                if tok == "-u" and idx + 1 < len(words):
                    seg.unset_env.add(words[idx + 1])
                    idx += 2
                    continue
                if tok in ("-i", "--ignore-environment"):
                    seg.unset_env.add("PYTHONPATH")
                    idx += 1
                    continue
                m_env = _ASSIGN_RE.match(tok)
                if m_env:
                    seg.local_env[m_env.group(1)] = _expand(m_env.group(2), env)
                    idx += 1
                    continue
                idx += 2 if tok in ("-C", "-S") else 1
            continue
        if base in ("timeout", "nice", "stdbuf", "ionice", "xargs", "taskset", "chrt"):
            idx += 1
            while idx < len(words) and words[idx].startswith("-"):
                idx += 2 if words[idx] in ("-n", "-s", "-k", "-I", "-P", "-L", "-c", "-p", "-d") else 1
            if base in ("timeout", "taskset", "chrt") and idx < len(words):
                idx += 1
            continue
        break
    if idx >= len(words):
        return seg if seg.redirects else None
    seg.raw_verb = words[idx]
    seg.verb = os.path.basename(_expand(words[idx], env))
    seg.args = [_expand(w, env) for w in words[idx + 1:]]
    return seg


def _resolve(arg: str, cwd: str) -> str:
    p = os.path.expanduser(arg)
    return p if os.path.isabs(p) else os.path.join(cwd, p)


def _operands(seg: Segment) -> list[str]:
    vflags = _VALUE_FLAGS.get(seg.verb, set())
    out: list[str] = []
    skip_next = False
    pattern_pending = seg.verb in _PATTERN_FIRST
    explicit_pattern = any(a in ("-e", "-f", "--regexp", "--file") for a in seg.args)
    if seg.verb == "jq" and any(a == "-n" or a == "--null-input" for a in seg.args):
        pattern_pending = True
    after_ddash = False
    for a in seg.args:
        if skip_next:
            skip_next = False
            continue
        if not after_ddash and a == "--":
            after_ddash = True
            continue
        if not after_ddash and a.startswith("-") and a != "-":
            if a in vflags:
                skip_next = True
            continue
        if pattern_pending and not explicit_pattern:
            pattern_pending = False
            continue
        if seg.verb in ("head", "tail") and re.fullmatch(r"\d+", a):
            continue
        out.append(a)
    return out


def _file_and_dir_operands(
    seg: Segment, cwd: str, extra_globs: list[str]
) -> tuple[list[tuple[str, str, int | None]], list[tuple[str, str]]]:
    """Return (files=[(name, abs_path, size)], dirs=[(name, abs_path)])."""
    found_files: list[tuple[str, str, int | None]] = []
    found_dirs: list[tuple[str, str]] = []
    for op in _operands(seg):
        if _SUB_RE.search(op):
            continue
        path = _resolve(op, cwd)
        name = os.path.basename(op.rstrip("/")) or op
        if any(c in op for c in "*?["):
            import glob  # lazy: only for wildcard operands

            matches = glob.glob(path)
            if matches:
                for m in matches[:16]:
                    if os.path.isdir(m):
                        found_dirs.append((os.path.basename(m), m))
                    else:
                        found_files.append((os.path.basename(m), m, _file_size(m)))
                continue
            if _name_matches(name, extra_globs):
                found_files.append((name, path, None))
            continue
        if os.path.isdir(path):
            found_dirs.append((name, path))
            continue
        size = _file_size(path)
        if size is not None or _name_matches(name, extra_globs):
            found_files.append((name, path, size))
    return found_files, found_dirs


def _file_operands(seg: Segment, cwd: str, extra_globs: list[str]) -> list[tuple[str, str, int | None]]:
    """Operands that are real files or look like ledgers: [(display_name, abs_path, size)]."""
    return _file_and_dir_operands(seg, cwd, extra_globs)[0]


def _headtail_lines_spec(seg: Segment) -> tuple[int | None, int | None]:
    """Return (edge_line_count, from_start_line) for head/tail."""
    args = seg.args
    for i, a in enumerate(args):
        raw = None
        if a == "-n" and i + 1 < len(args):
            raw = args[i + 1]
        else:
            m = re.fullmatch(r"-n?([+-]?\d+)", a) or re.fullmatch(r"--lines=([+-]?\d+)", a)
            if m:
                raw = m.group(1)
        if raw is not None:
            if raw.startswith("+") and raw[1:].isdigit():
                if seg.verb == "tail":
                    return None, int(raw[1:])
                return int(raw[1:]), None
            stripped = raw.lstrip("+-")
            return (int(stripped), None) if stripped.isdigit() else (None, None)
    return 10, None


def _headtail_lines(seg: Segment) -> int | None:
    return _headtail_lines_spec(seg)[0]


def _parse_byte_count(raw: str) -> int | None:
    s = raw.strip()
    if not s or s.startswith("+"):
        return None
    s = s.lstrip("-")
    m = re.fullmatch(r"(\d+)([KkMmGg][iI]?[Bb]?|[Bb])?", s)
    if not m:
        return None
    val = int(m.group(1))
    unit = (m.group(2) or "").lower()
    if not unit or unit == "b":
        return val
    if unit in ("k", "kib"):
        return val * 1024
    if unit == "kb":
        return val * 1000
    if unit in ("m", "mib"):
        return val * 1024 * 1024
    if unit == "mb":
        return val * 1000 * 1000
    if unit in ("g", "gib"):
        return val * 1024 * 1024 * 1024
    if unit == "gb":
        return val * 1000 * 1000 * 1000
    return None


def _headtail_bytes(seg: Segment) -> int | None:
    args = seg.args
    for i, a in enumerate(args):
        if a == "-c" and i + 1 < len(args):
            return _parse_byte_count(args[i + 1])
        if a.startswith("-c") and len(a) > 2:
            return _parse_byte_count(a[2:])
        if a.startswith("--bytes="):
            return _parse_byte_count(a.split("=", 1)[1])
    return None


def _parse_cut_spec(spec: str) -> int | None:
    total = 0
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            if not hi_s or not hi_s.isdigit():
                return None
            hi = int(hi_s)
            lo = int(lo_s) if lo_s.isdigit() else 1
            total += max(0, hi - max(1, lo) + 1)
        elif part.isdigit():
            total += 1
        else:
            return None
    return total if total > 0 else None


def _downstream_cut_width(seg: Segment, segments: list[Segment]) -> int | None:
    later = False
    best: int | None = None
    for other in segments:
        if other is seg:
            later = True
            continue
        if not later or other.pipe != seg.pipe:
            continue
        if other.verb == "cut":
            args = other.args
            spec = None
            for i, a in enumerate(args):
                if a in ("-c", "-b") and i + 1 < len(args):
                    spec = args[i + 1]
                    break
                if (a.startswith("-c") or a.startswith("-b")) and len(a) > 2:
                    spec = a[2:]
                    break
                if a.startswith("--characters=") or a.startswith("--bytes="):
                    spec = a.split("=", 1)[1]
                    break
            if spec is not None:
                w = _parse_cut_spec(spec)
                if w is not None:
                    best = w if best is None else min(best, w)
    return best


def _sed_line_range(seg: Segment) -> tuple[int, int] | None:
    args = seg.args
    has_n = any(
        a in ("-n", "--quiet", "--silent") or (a.startswith("-") and not a.startswith("--") and "n" in a[1:])
        for a in args
    )
    if not has_n:
        return None
    expr = None
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-e", "--expression") and i + 1 < len(args):
            if expr is not None:
                return None
            expr = args[i + 1]
            i += 2
            continue
        if a.startswith("--expression="):
            if expr is not None:
                return None
            expr = a.split("=", 1)[1]
            i += 1
            continue
        if a in ("-f", "--file") and i + 1 < len(args):
            return None
        if not a.startswith("-"):
            if expr is None:
                expr = a
            break
        i += 1
    if not expr:
        return None
    m = re.fullmatch(r"\s*(\d+)\s*(?:,\s*(\d+)\s*)?p\s*;?\s*", expr)
    if not m:
        return None
    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) is not None else start
    return start, max(start, end)


def _measure_headtail_bytes(
    path: str,
    is_tail: bool,
    lines: int,
    cut_width: int | None,
    max_scan_bytes: int,
    stop_after_bytes: int,
) -> tuple[int, bool]:
    if lines <= 0:
        return 0, False
    if not is_tail:
        return _measure_read_file_slice(path, 1, lines, 0, max_scan_bytes, stop_after_bytes, cut_width=cut_width)
    if cut_width is not None and lines * (cut_width + 1) <= stop_after_bytes:
        return lines * (cut_width + 1), False
    size = _file_size(path)
    if size is None:
        return 0, False
    window = min(size, max(stop_after_bytes * 4, 262_144))
    try:
        with open(path, "rb") as handle:
            if size > window:
                handle.seek(size - window)
            blob = handle.read(window)
    except OSError:
        return 0, False
    if size > window:
        idx = blob.find(b"\n")
        tail_blob = blob[idx + 1:] if idx >= 0 else b""
    else:
        tail_blob = blob
    tail_lines = tail_blob.splitlines(keepends=True)
    if size > window and len(tail_lines) < lines:
        if cut_width is None:
            return window, True
        est = lines * (cut_width + 1)
        return est, est > stop_after_bytes
    selected = tail_lines[-lines:]
    if cut_width is None:
        total = sum(len(line) for line in selected)
    else:
        cap = cut_width + 1
        total = sum(min(len(line), cap) for line in selected)
    return total, total > stop_after_bytes


def _grep_max_count(seg: Segment) -> int | None:
    args = seg.args
    for i, a in enumerate(args):
        if a in ("-m", "--max-count") and i + 1 < len(args) and args[i + 1].isdigit():
            return int(args[i + 1])
        m = re.fullmatch(r"-m(\d+)", a) or re.fullmatch(r"--max-count=(\d+)", a)
        if m:
            return int(m.group(1))
    return None


_SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}


def _shell_code(seg: Segment) -> str | None:
    """Return the inline script of `bash -c '...'` / `eval ...`, else None."""
    if seg.verb == "eval":
        return " ".join(seg.args)
    if seg.verb not in _SHELLS:
        return None
    for i, a in enumerate(seg.args):
        if a.startswith("-") and not a.startswith("--") and "c" in a[1:]:
            return seg.args[i + 1] if i + 1 < len(seg.args) else ""
        if not a.startswith("-"):
            return None
    return None


def _pipeline_bounded(
    seg: Segment,
    segments: list[Segment],
    cfg: dict[str, Any],
    *,
    max_single_override: int | None = None,
    require_cut: bool = False,
) -> bool:
    """True if a later `head`/`tail`/`sed -n` stage bounds stdout bytes safely."""
    max_lines_plain = int(cfg.get("pipeline_max_lines", 25))
    max_lines_cut = int(cfg.get("pipeline_max_lines_with_cut", 100))
    max_single = int(max_single_override if max_single_override is not None else cfg.get("max_single_bytes", 12288))
    cut_w = _downstream_cut_width(seg, segments)
    later = False
    for other in segments:
        if other is seg:
            later = True
            continue
        if not later or other.pipe != seg.pipe:
            continue
        if other.verb in cfg["headtail_verbs"] and not _operands(other):
            cb = _headtail_bytes(other)
            if cb is not None and cb <= max_single:
                return True
            n, from_off = _headtail_lines_spec(other)
            if from_off is not None:
                continue
            if n is not None:
                if cut_w is not None:
                    if n <= max_lines_cut and n * (cut_w + 1) <= max_single:
                        return True
                elif not require_cut and n <= max_lines_plain:
                    return True
        if other.verb == "sed" and not _operands(other):
            sr = _sed_line_range(other)
            if sr is not None:
                n = sr[1] - sr[0] + 1
                if cut_w is not None:
                    if n <= max_lines_cut and n * (cut_w + 1) <= max_single:
                        return True
                elif not require_cut and n <= max_lines_plain:
                    return True
    return False


class CommandVerdict:
    __slots__ = ("violations", "inspection", "launcher", "claude_launch", "predicted_bytes", "tier", "notes")

    def __init__(self) -> None:
        self.violations: list[str] = []
        self.inspection = False
        self.launcher = False
        self.claude_launch = False
        self.predicted_bytes = 0
        self.tier = "prose"
        self.notes: list[str] = []


def _python_details(seg: Segment) -> tuple[list[str], str, list[str], str | None]:
    """Return (interpreter_flags, script_basename|'-c'|'-m:<mod>'|'', script_args, inline_code)."""
    args = seg.args
    flags: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-W", "-X") and i + 1 < len(args):
            flags.extend((a, args[i + 1]))
            i += 2
            continue
        if a == "-m" and i + 1 < len(args):
            return flags, "-m:" + args[i + 1], args[i + 2:], None
        if a.startswith("-") and not a.startswith("--") and a.endswith("c") and a != "-":
            flags.append(a)
            code = args[i + 1] if i + 1 < len(args) else ""
            return flags, "-c", args[i + 2:], code
        if a.startswith("-") and a != "-":
            flags.append(a)
            i += 1
            continue
        return flags, os.path.basename(a), args[i + 1:], None
    return flags, "", [], None


def _python_script(seg: Segment) -> tuple[str, list[str], str | None]:
    """Return (script_basename|'-c'|'-m:<mod>'|'', script_args, inline_code)."""
    _, script, sargs, code = _python_details(seg)
    return script, sargs, code


def _resolve_python_bin(raw_verb: str) -> str:
    expanded = os.path.expanduser(raw_verb)
    if "/" in expanded:
        return expanded
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if not d:
            continue
        cand = os.path.join(d, expanded)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return expanded


def _effective_pythonpath(seg: Segment) -> str:
    if "PYTHONPATH" in seg.local_env:
        return seg.local_env["PYTHONPATH"]
    if "PYTHONPATH" in seg.unset_env:
        return ""
    return seg.exported_env.get("PYTHONPATH", "")


def check_python_command_preflight(cmd: str, policy: dict[str, Any], cwd: str, _depth: int = 0) -> str | None:
    """Catch deterministic Python/CLI footguns pre-exec (SyntaxError, PYTHONPATH+-I, bare venv/aletheia, libexec dir, VAR=val time)."""
    if "python" not in cmd and "libexec/aletheia" not in cmd and "time" not in cmd:
        return None
    segments, subs, heredocs, _env = parse_command(cmd)
    heredoc_segs = [s for s in segments if s.heredoc]
    heredoc_map: dict[int, str] = {}
    if len(heredoc_segs) == len(heredocs):
        for seg, body in zip(heredoc_segs, heredocs):
            heredoc_map[id(seg)] = body
    elif heredocs and heredoc_segs and all(_PY_RE.match(s.verb) for s in heredoc_segs):
        for seg, body in zip(heredoc_segs, heredocs):
            heredoc_map[id(seg)] = body

    venv_py = os.path.expanduser("~/.venvs/aletheia-gpu/bin/python3")
    has_gpu_venv = os.path.isfile(venv_py)

    for seg in segments:
        if seg.time_after_env and not os.path.isfile("/usr/bin/time"):
            return (
                "[HYGIENE-PY BLOCKED] Bash treats `VAR=val time ...` as missing `/usr/bin/time` (`time: command not found`). "
                "Put `time` FIRST: `time env VAR=val ...` (or `time VAR=val ...`)."
            )
        if seg.raw_verb.rstrip("/").endswith(".local/libexec/aletheia"):
            return (
                "[HYGIENE-PY BLOCKED] `$HOME/.local/libexec/aletheia` is a directory (`RC=126`), not the CLI. "
                "Invoke `aletheia` (`$HOME/.local/bin/aletheia`) or `PYTHONPATH=$HOME/Projects/expedition/publish/aletheia-s168-velocity-engine python3 -B -m aletheia`."
            )
        inline = _shell_code(seg)
        if inline is not None and _depth < 3:
            nested = check_python_command_preflight(inline, policy, cwd, _depth + 1)
            if nested:
                return nested
            continue
        if not _PY_RE.match(seg.verb):
            continue
        py_flags, script, _sargs, code = _python_details(seg)
        py_sources: list[tuple[str, str]] = []
        if script == "-c" and code is not None:
            py_sources.append(("-c", code))
        if id(seg) in heredoc_map and script in ("", "-"):
            py_sources.append(("heredoc", heredoc_map[id(seg)]))

        for src_kind, py_src in py_sources:
            try:
                compile(py_src, "<pretool>", "exec")
            except SyntaxError as exc:
                msg = exc.msg or "invalid syntax"
                has_shell_subst = bool(_SHELL_VAR_CHECK_RE.search(py_src) or _SUB_RE.search(py_src))
                if "unexpected character after line continuation" in msg or not has_shell_subst:
                    return (
                        f"[HYGIENE-PY BLOCKED] Inline Python ({src_kind}) has SyntaxError ({msg}, line {exc.lineno}). "
                        f"Bash does not unescape \\\" inside single quotes; write scripts via write_file to scratch/ or use unescaped quotes inside << 'PY'."
                    )

        pypath = _effective_pythonpath(seg)
        has_isolated = any(
            a in ("-I", "-E") or (a.startswith("-") and not a.startswith("--") and ("I" in a[1:] or "E" in a[1:]))
            for a in py_flags
        )
        if pypath and has_isolated and (script != "-c" or "sys.path" not in (code or "")):
            return (
                "[HYGIENE-PY BLOCKED] Python `-I`/`-E` ignores `PYTHONPATH` and will raise ModuleNotFoundError. "
                "Drop `-I` (use `python3 -B`) when setting `PYTHONPATH`, or use `sys.path.insert(0, ...)` inside `-I`."
            )
        if script == "-m:aletheia" and (has_isolated or not pypath) and not os.path.isfile(os.path.join(cwd, "aletheia", "__main__.py")):
            return (
                "[HYGIENE-PY BLOCKED] `python3 -m aletheia` without `PYTHONPATH` (or with `-I`) raises `No module named aletheia`. "
                "Invoke `aletheia` (`$HOME/.local/bin/aletheia`) or set `PYTHONPATH=$HOME/Projects/expedition/publish/aletheia-s168-velocity-engine` with `python3 -B -m aletheia`."
            )

        if has_gpu_venv:
            resolved = _resolve_python_bin(seg.raw_verb)
            if resolved.startswith("/usr/bin/"):
                missing_mod = ""
                if script in ("-m:pytest", *(f"-m:{m}" for m in _VENV_ONLY_MODULES)):
                    missing_mod = script.split(":", 1)[1]
                else:
                    for _, py_src in py_sources:
                        m_pkg = _VENV_PKG_IMPORT_RE.search(py_src)
                        if m_pkg:
                            missing_mod = m_pkg.group(1)
                            break
                if missing_mod:
                    return (
                        f"[HYGIENE-PY BLOCKED] `{seg.raw_verb}` resolves to system Python ({resolved}), which lacks `{missing_mod}`. "
                        f"Invoke `$HOME/.venvs/aletheia-gpu/bin/python3 -I -B` instead."
                    )

    if _depth < 3:
        for body in subs:
            nested = check_python_command_preflight(body, policy, cwd, _depth + 1)
            if nested:
                return nested
    return None


def _files_and_dirs_tier(
    files: list[tuple[str, str, int | None]],
    dirs: list[tuple[str, str]],
    policy: dict[str, Any],
    default_dir_tier: str = "code",
) -> str:
    tier = default_dir_tier if dirs else "prose"
    for _name, fpath, _sz in files:
        tier = _merge_tier(tier, classify_path_tier(fpath, policy))
    return tier


def _git_log_count(args: list[str]) -> int | None:
    for i, a in enumerate(args):
        if a in ("-n", "--max-count") and i + 1 < len(args) and args[i + 1].isdigit():
            return int(args[i + 1])
        m = re.fullmatch(r"-n?(\d+)", a) or re.fullmatch(r"--max-count=(\d+)", a)
        if m:
            return int(m.group(1))
    return None


def _git_path_operands(args: list[str], sub_idx: int, cwd: str, extra_globs: list[str]) -> tuple[list[tuple[str, str, int | None]], list[tuple[str, str]]]:
    files: list[tuple[str, str, int | None]] = []
    dirs: list[tuple[str, str]] = []
    skip_next = False
    after_ddash = False
    for a in args[sub_idx + 1:]:
        if skip_next:
            skip_next = False
            continue
        if not after_ddash and a == "--":
            after_ddash = True
            continue
        if not after_ddash and a.startswith("-"):
            if a in ("-n", "--max-count", "-U", "--unified", "-L"):
                skip_next = True
            continue
        path = _resolve(a, cwd)
        name = os.path.basename(a.rstrip("/")) or a
        if os.path.isdir(path):
            dirs.append((name, path))
            continue
        sz = _file_size(path)
        if sz is not None or _name_matches(name, extra_globs) or after_ddash:
            files.append((name, path, sz))
    return files, dirs


def _classify_git_command(
    seg: Segment,
    segments: list[Segment],
    cfg: dict[str, Any],
    h3: dict[str, Any],
    policy: dict[str, Any],
    cwd: str,
    report_globs: list[str],
    verdict: CommandVerdict,
) -> None:
    if seg.stdout_to_file:
        return
    positional: list[tuple[int, str]] = []
    skip_next = False
    for idx, a in enumerate(seg.args):
        if skip_next:
            skip_next = False
            continue
        if a in ("-C", "-c", "--git-dir", "--work-tree"):
            skip_next = True
            continue
        if not a.startswith("-"):
            positional.append((idx, a))
    if not positional:
        return
    sub_idx, subcmd = positional[0]
    if subcmd not in h3["git_inspection_subcommands"]:
        return
    verdict.inspection = True
    files, dirs = _git_path_operands(seg.args, sub_idx, cwd, report_globs)
    tgt_tier = _files_and_dirs_tier(files, dirs, policy) if (files or dirs) else "code"
    verdict.tier = _merge_tier(verdict.tier, tgt_tier)
    if subcmd in ("status", "ls-files"):
        return
    if tgt_tier == "prose" and not dirs and files:
        return
    t_max, _ = tier_limits(tgt_tier, policy)
    eff_max = t_max if t_max is not None else 12288
    bounded_pipe = _pipeline_bounded(seg, segments, cfg, max_single_override=eff_max, require_cut=(tgt_tier == "symbolic"))
    if subcmd in ("diff", "show", "cat-file"):
        safe_flags = {"--stat", "--shortstat", "--numstat", "--name-only", "--name-status", "--check", "--quiet", "--exit-code", "--summary"}
        if any(a in safe_flags or a.startswith(("--stat=", "--abbrev")) for a in seg.args) or bounded_pipe:
            return
        if files and not dirs and all(sz is not None for _, _, sz in files):
            total_sz = sum(sz for _, _, sz in files if sz is not None)
            if total_sz <= eff_max:
                verdict.predicted_bytes += total_sz
                return
        verdict.violations.append(
            f"[HYGIENE-H2 BLOCKED] unbounded `git {subcmd}` ({tgt_tier} limit {eff_max} B) in @coordinator. "
            f"Pass `--stat`, `--name-only`, a <= {eff_max} B file, or `| head -n 40 | cut -c1-160`."
        )
        return
    if subcmd in ("log", "shortlog", "reflog"):
        if bounded_pipe:
            return
        cnt = _git_log_count(seg.args)
        oneline = "--oneline" in seg.args or any(a.startswith("--pretty=oneline") or a.startswith("--format=") for a in seg.args)
        if cnt is not None and ((oneline and cnt <= 40) or (not oneline and cnt <= 25)):
            return
        verdict.violations.append(
            f"[HYGIENE-H2 BLOCKED] unbounded `git {subcmd}` in @coordinator. "
            f"Pass `-n 20` (`--oneline`) or pipe through `| head -n 25`."
        )
        return
    if subcmd in ("blame", "grep"):
        if subcmd == "grep" and any(a in cfg["count_only_flags"] for a in seg.args):
            return
        if bounded_pipe:
            return
        if files and not dirs and all(sz is not None for _, _, sz in files):
            total_sz = sum(sz for _, _, sz in files if sz is not None)
            if total_sz <= eff_max:
                verdict.predicted_bytes += total_sz
                return
        verdict.violations.append(
            f"[HYGIENE-H2 BLOCKED] unbounded `git {subcmd}` ({tgt_tier} limit {eff_max} B) in @coordinator. "
            f"Pipe through `| head -n 25` or delegate via scripts/ext_worker_run.py."
        )


def classify_command(cmd: str, policy: dict[str, Any], cwd: str, _depth: int = 0) -> CommandVerdict:
    cfg = policy["h2_commands"]
    h3 = policy["h3_budget"]
    tiers = policy.get("content_tiers", {})
    symbolic_verbs = set(tiers.get("symbolic_verbs", ["jq", "xxd", "od", "hexdump", "strings", "cuobjdump", "objdump", "readelf", "nm"]))
    symbolic_dump_verbs = {"cuobjdump", "objdump", "readelf", "nm"}
    max_scan = int(policy["h1_read_file"].get("max_scan_bytes", 16_777_216))
    verdict = CommandVerdict()
    segments, subs, _heredocs, _env = parse_command(cmd)
    worker_clis = set(cfg["worker_clis"])
    report_globs = list(cfg["report_globs"])
    dump_verbs = set(cfg.get("dump_verbs", ["cat", "less", "more", "bat", "nl"]))
    skip_subs: set[int] = set()
    seen_pipes: set[int] = set()
    for seg in segments:
        verb = seg.verb
        if not verb:
            continue
        if verb in ("export", "local", "readonly", "declare", "unset"):
            continue
        if verb == "cd":
            target = next((a for a in seg.args if not a.startswith("-")), os.path.expanduser("~"))
            cwd = _resolve(target, cwd)
            continue
        is_pipe_head = seg.pipe not in seen_pipes
        seen_pipes.add(seg.pipe)
        inline = _shell_code(seg)
        if inline is not None:
            if _depth < 3:
                sub = classify_command(inline, policy, cwd, _depth + 1)
                verdict.violations.extend(sub.violations)
                verdict.inspection = verdict.inspection or sub.inspection
                verdict.launcher = verdict.launcher or sub.launcher
                verdict.claude_launch = verdict.claude_launch or sub.claude_launch
                verdict.predicted_bytes += sub.predicted_bytes
                verdict.tier = _merge_tier(verdict.tier, sub.tier)
            continue
        # ---- worker launchers ---------------------------------------------------------
        script = ""
        script_args: list[str] = []
        code: str | None = None
        if _PY_RE.match(verb):
            script, script_args, code = _python_script(seg)
        elif verb.endswith(".py"):
            script, script_args = verb, seg.args
        if script == "ext_worker_run.py":
            verdict.launcher = True
            skip_subs.update(seg.subs)
            if "claude" in _cli_value(script_args):
                verdict.claude_launch = True
            continue
        if verb in worker_clis:
            helpish = any(a in ("-h", "--help", "-V", "-v", "--version", "--list-models", "help") for a in seg.args)
            prompting = not helpish and any(a in cfg["worker_prompt_flags"] or a.startswith("--prompt") for a in seg.args)
            if verb == "claude" and prompting:
                verdict.claude_launch = True
            if seg.stdout_to_file:
                verdict.launcher = True
                skip_subs.update(seg.subs)
                continue
            if prompting:
                verdict.violations.append(
                    f"[HYGIENE-H2 BLOCKED] `{verb}` worker launched with stdout streaming into @coordinator context. "
                    f"Redirect to a log (`> \"$LOG\" 2>&1`) or use scripts/ext_worker_run.py (<=18L receipt)."
                )
                skip_subs.update(seg.subs)
                continue
            verdict.inspection = True
            verdict.tier = _merge_tier(verdict.tier, "code")
            continue
        # ---- allowlisted scripts ----------------------------------------------------------
        if script in cfg["allow_scripts"]:
            skip_subs.update(seg.subs)
            continue
        req = cfg["allow_script_required_args"].get(script)
        if req is not None:
            if req in script_args:
                continue
            verdict.inspection = True
            verdict.tier = _merge_tier(verdict.tier, "code")
            continue
        if script == "-c" and code is not None and "\n" in code:
            verdict.violations.append(
                "[HYGIENE-H2 BLOCKED] multi-line `python3 -c` in @coordinator (inline excavation). "
                "Write a helper to scratch/ and delegate via scripts/ext_worker_run.py."
            )
            continue
        if _PY_RE.match(verb) and not seg.stdout_to_file:
            verdict.inspection = True
            verdict.tier = _merge_tier(verdict.tier, "code")
            continue
        # ---- system controls / quick metadata ---------------------------------------------
        if verb in cfg["system_verbs"]:
            continue
        prefix = cfg["system_verb_required_arg_prefix"].get(verb)
        if prefix is not None:
            if any(a.startswith(prefix) for a in seg.args):
                continue
            verdict.inspection = True
            verdict.tier = _merge_tier(verdict.tier, "symbolic")
            continue
        # ---- network / excavation ------------------------------------------------------------
        if verb in cfg["network_verbs"]:
            verdict.violations.append(
                f"[HYGIENE-H2 BLOCKED] `{verb}` network/excavation call in @coordinator. "
                f"Delegate excavation to a worker via scripts/ext_worker_run.py."
            )
            continue
        if verb == "gh":
            positional = [a for a in seg.args if not a.startswith("-")]
            banned = False
            for pat in cfg["gh_banned_subcommands"]:
                if positional[:len(pat)] == list(pat):
                    verdict.violations.append(
                        f"[HYGIENE-H2 BLOCKED] `gh {' '.join(pat)}` inline excavation in @coordinator. "
                        f"Delegate via scripts/ext_worker_run.py and read its <=18L receipt."
                    )
                    banned = True
                    break
            if not banned and len(positional) >= 2 and positional[1] in cfg["gh_inspection_subcommands"]:
                verdict.inspection = True
                verdict.tier = _merge_tier(verdict.tier, "code")
            continue
        if verb in symbolic_dump_verbs:
            if seg.stdout_to_file:
                continue
            verdict.inspection = True
            verdict.tier = _merge_tier(verdict.tier, "symbolic")
            sym_max, _ = tier_limits("symbolic", policy)
            if not _pipeline_bounded(seg, segments, cfg, max_single_override=sym_max or 3072, require_cut=True):
                verdict.violations.append(
                    f"[HYGIENE-H2 BLOCKED] `{verb}` symbolic/disassembly dump (> {sym_max} B limit) in @coordinator. "
                    f"Pipe through `| head -n 20 | cut -c1-120` or delegate via scripts/ext_worker_run.py."
                )
            continue
        # ---- incoming-bytes slicing / reading ------------------------------------------------
        if verb in cfg["slice_verbs"] or verb in cfg["headtail_verbs"] or verb in h3["filter_verbs"]:
            if seg.stdout_to_file or (verb == "sed" and any(a.startswith("-i") or a.startswith("--in-place") for a in seg.args)):
                continue
            files, dirs = _file_and_dir_operands(seg, cwd, report_globs)
            if verb in h3["filter_verbs"]:
                if not is_pipe_head or (not files and not dirs):
                    continue
                verdict.inspection = True
                tgt_tier = "symbolic" if verb in symbolic_verbs else _files_and_dirs_tier(files, dirs, policy)
                verdict.tier = _merge_tier(verdict.tier, tgt_tier)
                t_max, _ = tier_limits(tgt_tier, policy)
                if t_max is None:
                    continue
                if _pipeline_bounded(seg, segments, cfg, max_single_override=t_max, require_cut=(tgt_tier == "symbolic")):
                    continue
                if dirs:
                    verdict.violations.append(
                        f"[HYGIENE-H2 BLOCKED] `{verb}` on directory `{dirs[0][0]}` in @coordinator; "
                        f"pipe through `| head -n 20 | cut -c1-120` or delegate via scripts/ext_worker_run.py."
                    )
                    continue
                total_sz = sum(sz for _, _, sz in files if sz is not None)
                if total_sz > t_max:
                    verdict.violations.append(
                        f"[HYGIENE-H2 BLOCKED] `{verb}` on {tgt_tier} file ({total_sz} B > {t_max} B limit) in @coordinator. "
                        f"Pipe through `| head -n 20 | cut -c1-120` or delegate via scripts/ext_worker_run.py."
                    )
                else:
                    verdict.predicted_bytes += total_sz
                continue
            if verb in dump_verbs:
                if not files and not dirs:
                    continue
                verdict.inspection = True
                tgt_tier = _files_and_dirs_tier(files, dirs, policy)
                verdict.tier = _merge_tier(verdict.tier, tgt_tier)
                t_max, _ = tier_limits(tgt_tier, policy)
                if t_max is None:
                    continue
                if _pipeline_bounded(seg, segments, cfg, max_single_override=t_max, require_cut=(tgt_tier == "symbolic")):
                    continue
                if dirs:
                    verdict.violations.append(
                        f"[HYGIENE-H2 BLOCKED] `{verb}` on directory `{dirs[0][0]}` in @coordinator. "
                        f"Use `ls` or delegate via scripts/ext_worker_run.py."
                    )
                    continue
                total_sz = sum(sz for _, _, sz in files if sz is not None)
                if total_sz > t_max:
                    first_name = files[0][0]
                    verdict.violations.append(
                        f"[HYGIENE-H2 BLOCKED] raw `{verb}` of {tgt_tier} `{first_name}` ({total_sz} B > {t_max} B limit) in @coordinator. "
                        f"Slice <= {t_max} B or delegate via scripts/ext_worker_run.py."
                    )
                else:
                    verdict.predicted_bytes += total_sz
                continue
            if verb in cfg["headtail_verbs"]:
                if not files and not dirs:
                    continue
                verdict.inspection = True
                tgt_tier = _files_and_dirs_tier(files, dirs, policy)
                verdict.tier = _merge_tier(verdict.tier, tgt_tier)
                t_max, _ = tier_limits(tgt_tier, policy)
                if t_max is None:
                    continue
                cut_w = _downstream_cut_width(seg, segments)
                c_bytes = _headtail_bytes(seg)
                if c_bytes is not None:
                    if c_bytes > t_max:
                        verdict.violations.append(
                            f"[HYGIENE-H2 BLOCKED] `{verb} -c {c_bytes}` exceeds {t_max} B {tgt_tier} limit in @coordinator."
                        )
                    else:
                        verdict.predicted_bytes += c_bytes
                    continue
                n_lines, from_off = _headtail_lines_spec(seg)
                total_slice = 0
                exceeded = False
                bad_name = files[0][0] if files else (dirs[0][0] if dirs else "?")
                for name, path, _sz in files:
                    if from_off is not None:
                        b_cnt, over = _measure_read_file_slice(path, from_off, None, 0, max_scan, t_max - total_slice, cut_width=cut_w)
                    elif n_lines is not None:
                        b_cnt, over = _measure_headtail_bytes(path, verb == "tail", n_lines, cut_w, max_scan, t_max - total_slice)
                    else:
                        b_cnt, over = 0, False
                    total_slice += b_cnt
                    if over or total_slice > t_max:
                        exceeded = True
                        bad_name = name
                        break
                if exceeded:
                    verdict.violations.append(
                        f"[HYGIENE-H2 BLOCKED] `{verb}` of {tgt_tier} `{bad_name}` (~{total_slice} B > {t_max} B limit) in @coordinator. "
                        f"Narrow line count or pipe through `| cut -c1-120`."
                    )
                else:
                    verdict.predicted_bytes += total_slice
                continue
            # Remaining slice verbs: sed, awk, grep, rg, jq
            if verb in ("grep", "egrep", "fgrep", "rg") and any(a in cfg["count_only_flags"] for a in seg.args):
                continue
            cut_w = _downstream_cut_width(seg, segments)
            if verb == "sed":
                sed_rng = _sed_line_range(seg)
                if sed_rng is not None and files and not dirs:
                    verdict.inspection = True
                    tgt_tier = _files_and_dirs_tier(files, dirs, policy)
                    verdict.tier = _merge_tier(verdict.tier, tgt_tier)
                    t_max, _ = tier_limits(tgt_tier, policy)
                    if t_max is None:
                        continue
                    total_slice = 0
                    exceeded = False
                    bad_name = files[0][0]
                    for name, path, _sz in files:
                        b_cnt, over = _measure_read_file_slice(path, sed_rng[0], sed_rng[1], 0, max_scan, t_max - total_slice, cut_width=cut_w)
                        total_slice += b_cnt
                        if over or total_slice > t_max:
                            exceeded = True
                            bad_name = name
                            break
                    if exceeded:
                        verdict.violations.append(
                            f"[HYGIENE-H2 BLOCKED] `sed` slice on {tgt_tier} `{bad_name}` (~{total_slice} B > {t_max} B limit) in @coordinator. "
                            f"Narrow line range or delegate via scripts/ext_worker_run.py."
                        )
                    else:
                        verdict.predicted_bytes += total_slice
                    continue
            implicit_cwd = (
                not files
                and not dirs
                and is_pipe_head
                and (
                    verb == "rg"
                    or (
                        verb in ("grep", "egrep", "fgrep")
                        and any(
                            a == "--recursive" or (a.startswith("-") and not a.startswith("--") and ("r" in a[1:] or "R" in a[1:]))
                            for a in seg.args
                        )
                    )
                )
            )
            if not files and not dirs and not implicit_cwd:
                continue
            verdict.inspection = True
            tgt_tier = "symbolic" if verb in symbolic_verbs else (_files_and_dirs_tier(files, dirs, policy) if (files or dirs) else "code")
            verdict.tier = _merge_tier(verdict.tier, tgt_tier)
            t_max, _ = tier_limits(tgt_tier, policy)
            if t_max is None:
                continue
            if _pipeline_bounded(seg, segments, cfg, max_single_override=t_max, require_cut=(tgt_tier == "symbolic")):
                continue
            mc = _grep_max_count(seg) if verb in ("grep", "egrep", "fgrep", "rg") else None
            if mc is not None and not dirs and not implicit_cwd:
                max_mc = int(cfg.get("max_count_matches", 20))
                if cut_w is not None and mc * (cut_w + 1) <= t_max:
                    continue
                if tgt_tier != "symbolic" and mc <= max_mc:
                    continue
            if not dirs and not implicit_cwd and all(sz is not None for _, _, sz in files):
                total_sz = sum(sz for _, _, sz in files if sz is not None)
                if total_sz <= t_max:
                    verdict.predicted_bytes += total_sz
                    continue
            target_desc = dirs[0][0] if dirs else (files[0][0] if files else ".")
            size_desc = next((sz for _, _, sz in files if sz is not None and sz > t_max), None)
            detail = f" ({size_desc} B > {t_max} B)" if size_desc is not None else " (unbounded target)"
            verdict.violations.append(
                f"[HYGIENE-H2 BLOCKED] unbounded `{verb}` on {tgt_tier} `{target_desc}`{detail} in @coordinator. "
                f"Pipe through `| head -n 40 | cut -c1-160` or delegate via scripts/ext_worker_run.py."
            )
            continue
        if verb in h3["source_verbs"]:
            verdict.inspection = True
            verdict.tier = _merge_tier(verdict.tier, "code")
            continue
        if verb == "git":
            _classify_git_command(seg, segments, cfg, h3, policy, cwd, report_globs, verdict)
            continue
    if _depth < 3:
        for idx, body in enumerate(subs):
            if idx in skip_subs:
                continue
            sub = classify_command(body, policy, cwd, _depth + 1)
            verdict.violations.extend(sub.violations)
            verdict.inspection = verdict.inspection or sub.inspection
            verdict.launcher = verdict.launcher or sub.launcher
            verdict.claude_launch = verdict.claude_launch or sub.claude_launch
            verdict.predicted_bytes += sub.predicted_bytes
            verdict.tier = _merge_tier(verdict.tier, sub.tier)
    return verdict


def _cli_value(args: list[str]) -> str:
    for i, a in enumerate(args):
        if a == "--cli" and i + 1 < len(args):
            return args[i + 1]
        if a.startswith("--cli="):
            return a.split("=", 1)[1]
    return ""


# --------------------------------------------------------------------------- H4 claude-on-ML guard

def ml_hits(text: str, policy: dict[str, Any]) -> list[str]:
    cfg = policy["h4_claude_ml"]
    hits: list[str] = []
    for rx in cfg["patterns_ci"]:
        m = re.search(rx, text, re.IGNORECASE)
        if m:
            hits.append(m.group(0))
    for rx in cfg["patterns_cs"]:
        m = re.search(rx, text)
        if m:
            hits.append(m.group(0))
    return hits


def explicit_scope(text: str, args: list[str], policy: dict[str, Any]) -> str:
    cfg = policy["h4_claude_ml"]
    for i, a in enumerate(args):
        if a == cfg["scope_flag"] and i + 1 < len(args) and args[i + 1] in cfg["allowed_scopes"]:
            return args[i + 1]
        if a.startswith(cfg["scope_flag"] + "=") and a.split("=", 1)[1] in cfg["allowed_scopes"]:
            return a.split("=", 1)[1]
    m = re.search(cfg["scope_marker_regex"], text, re.IGNORECASE)
    return m.group(1).lower() if m else ""


def h4_message(hits: list[str], policy: dict[str, Any]) -> str:
    alt = "/".join(policy["h4_claude_ml"]["reroute_clis"])
    shown = ", ".join(sorted(set(h.strip() for h in hits))[:5])
    return (
        f"[HYGIENE-H4 BLOCKED] No-Claude-on-ML/RL/Quant/Inference: `claude` target matches [{shown}]. "
        f"Route this prompt to {alt} (e.g. scripts/ext_worker_run.py --cli qwen ...). "
        f"If it is genuinely pure-Lean/UI/systems work, add `ALETHEIA-SCOPE: systems|ui|pure-lean` to the prompt."
    )


def check_claude_text(text: str, args: list[str], policy: dict[str, Any]) -> str | None:
    if explicit_scope(text, args, policy):
        return None
    hits = ml_hits(text, policy)
    return h4_message(hits, policy) if hits else None


def _read_prompt(path: str, policy: dict[str, Any]) -> str | None:
    limit = int(policy["h4_claude_ml"]["prompt_file_max_bytes"])
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        with os.fdopen(fd, "rb") as handle:
            return handle.read(limit).decode("utf-8", "replace")
    except OSError:
        return None


def check_h4_command(cmd: str, policy: dict[str, Any], cwd: str) -> str | None:
    """Fail-closed H4 on any `claude` prompt launch (direct or via ext_worker_run.py --cli claude)."""
    if not re.search(r"\bclaude\b", cmd):
        return None
    segments, subs, heredocs, env = parse_command(cmd)
    texts: list[str] = []
    all_args: list[str] = []
    claude = False
    unresolved: list[str] = []
    candidates: list[str] = []
    for seg in segments:
        inline = _shell_code(seg)
        if inline:
            nested = check_h4_command(inline, policy, cwd)
            if nested:
                return nested
            continue
        is_claude = seg.verb == "claude" and any(
            a in ("-p", "--print") or a.startswith("--prompt") or not a.startswith("-") for a in seg.args
        )
        is_ewr = False
        if _PY_RE.match(seg.verb):
            script, sargs, _ = _python_script(seg)
            is_ewr = script == "ext_worker_run.py" and _cli_value(sargs) == "claude"
        elif seg.verb == "ext_worker_run.py":
            is_ewr = _cli_value(seg.args) == "claude"
        if not (is_claude or is_ewr):
            continue
        claude = True
        all_args.extend(seg.args)
        texts.append(" ".join([seg.raw_verb] + seg.args))
        if seg.heredoc:
            texts.extend(heredocs)
        for i, a in enumerate(seg.args):
            if a in ("--prompt", "--prompt-file") and i + 1 < len(seg.args):
                candidates.append(seg.args[i + 1])
            elif a.startswith("--prompt=") or a.startswith("--prompt-file="):
                candidates.append(a.split("=", 1)[1])
        candidates.extend(seg.stdin_files)
        for sidx in seg.subs:
            if 0 <= sidx < len(subs):
                ssegs, _s, _h, _e = parse_command(subs[sidx])
                for sseg in ssegs:
                    if sseg.verb in ("cat", "head", "tail", "sed"):
                        candidates.extend(_expand(a, env) for a in sseg.args if not a.startswith("-"))
    if not claude:
        return None
    for cand in candidates:
        if not cand or cand.startswith("&") or cand in ("/dev/null",):
            continue
        path = _resolve(cand, cwd)
        if os.path.isfile(path):
            body = _read_prompt(path, policy)
            if body is None:
                unresolved.append(os.path.basename(path))
            else:
                texts.append(body)
        elif "$" in cand or "__ALSUB" in cand:
            unresolved.append(cand)
        elif re.search(r"(PROMPT|BRIEF)_[^/]*\.md$", cand):
            unresolved.append(os.path.basename(cand))
    joined = "\n".join(texts)
    verdict = check_claude_text(joined, all_args, policy)
    if verdict:
        return verdict
    if unresolved:
        return (
            f"[HYGIENE-H4 BLOCKED] `claude` launch with unverifiable prompt source ({', '.join(unresolved[:3])}); "
            f"No-Claude-on-ML guard fails closed. Use scripts/ext_worker_run.py --cli claude --prompt <existing PROMPT_*.md>."
        )
    return None


# --------------------------------------------------------------------------- read_board

def estimate_read_board_bytes(
    args: dict[str, Any],
    policy: dict[str, Any],
    payload: dict[str, Any] | None = None,
) -> int:
    """Estimate or measure incoming JSON bytes for a `read_board` call."""
    if args.get("status"):
        return 0
    cfg = policy["read_board"]
    fallback = int(cfg.get("fallback_bytes_per_msg", 1536))
    default_limit = int(cfg.get("default_limit", 20))
    tail_scan = int(cfg.get("tail_scan_bytes", 262_144))
    seqs = args.get("seqs")
    limit = as_int(args.get("limit"))
    since = as_int(args.get("since"))
    if isinstance(seqs, list):
        if not seqs:
            return 0
        eff_limit = len(seqs)
    else:
        if limit is not None and limit <= 0:
            return 0
        eff_limit = limit if limit is not None else default_limit

    sg = sysgen_dir(payload) if isinstance(payload, dict) else None
    board_path = os.path.join(sg, "swarm", "board.jsonl") if sg else ""
    if board_path and os.path.isfile(board_path):
        try:
            fd = os.open(board_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                size = os.fstat(fd).st_size
                seek_off = max(0, size - tail_scan)
                if seek_off > 0:
                    os.lseek(fd, seek_off, os.SEEK_SET)
                chunks: list[bytes] = []
                remaining = size - seek_off
                while remaining > 0:
                    chunk = os.read(fd, min(65536, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                blob = b"".join(chunks)
            finally:
                os.close(fd)
            if seek_off > 0:
                nl = blob.find(b"\n")
                blob = blob[nl + 1:] if nl >= 0 else b""
            tail_entries: list[tuple[int, int]] = []
            by_seq: dict[int, int] = {}
            for line in blob.splitlines():
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(obj, dict) and type(obj.get("seq")) is int:
                    sq = obj["seq"]
                    sz = len(line) + 1
                    tail_entries.append((sq, sz))
                    by_seq[sq] = sz
            if isinstance(seqs, list):
                total = 0
                missing = 0
                for item in seqs:
                    si = as_int(item)
                    if si is not None and si in by_seq:
                        total += by_seq[si]
                    elif si is not None:
                        missing += 1
                if missing > 0 and seek_off > 0:
                    total += missing * fallback
                return total
            if since is not None:
                if seek_off == 0 or (tail_entries and tail_entries[0][0] <= since):
                    return sum([sz for sq, sz in tail_entries if sq > since][:eff_limit])
                return eff_limit * fallback
            if seek_off == 0 or len(tail_entries) >= eff_limit:
                return sum(sz for _, sz in tail_entries[-eff_limit:])
            return max(len(blob), eff_limit * fallback)
        except OSError:
            pass

    if isinstance(seqs, list):
        return len(seqs) * fallback
    return eff_limit * fallback


def check_read_board(
    args: dict[str, Any],
    policy: dict[str, Any],
    payload: dict[str, Any] | None = None,
) -> tuple[str | None, int]:
    """Return (violation_message | None, estimated_incoming_bytes). Unlimited under Tier 1 (prose/board)."""
    cfg = policy["read_board"]
    est = estimate_read_board_bytes(args, policy, payload)
    if cfg.get("unlimited", True):
        return None, est
    max_single = int(cfg.get("max_single_bytes", 0))
    if max_single > 0 and est > max_single:
        return (
            f"[HYGIENE-RB BLOCKED] read_board would inject ~{est} B > {max_single} B incoming context limit in @coordinator. "
            f"Pass a smaller `limit` or fetch specific `seqs`."
        ), est
    return None, est


# --------------------------------------------------------------------------- H3 + messages

def tier_turn_bytes(state: dict[str, Any], tier: str) -> int:
    if tier == "symbolic":
        return int(state.get("sym_bytes", 0))
    if tier == "code":
        return int(state.get("code_bytes", 0))
    return 0


def inflight_bytes(state: dict[str, Any], tier: str | None = None) -> int:
    inflight = state.get("inflight")
    if not isinstance(inflight, dict):
        return 0
    total = 0
    for info in inflight.values():
        if isinstance(info, dict):
            if tier is not None and info.get("tier") != tier:
                continue
            b = info.get("b", 0)
            if type(b) is int and b > 0:
                total += b
    return total


def is_h3_exempt_read_board(name: str, predicted_bytes: int, policy: dict[str, Any]) -> bool:
    if name != "read_board":
        return False
    if policy["read_board"].get("unlimited", True):
        return True
    exempt_cap = int(policy["read_board"].get("h3_exempt_max_bytes", 8192))
    return predicted_bytes <= exempt_cap


def burst_exhausted(state: dict[str, Any], policy: dict[str, Any], incoming_bytes: int = 0, tier: str = "code") -> bool:
    if tier == "prose":
        return False
    _ms, mt = tier_limits(tier, policy)
    cap = mt if mt is not None else int(policy["h3_budget"].get("max_burst_bytes", 24576))
    if cap <= 0 or incoming_bytes <= 0:
        return False
    return inflight_bytes(state, tier=tier) + int(incoming_bytes) > cap


def burst_message(state: dict[str, Any], policy: dict[str, Any], incoming_bytes: int = 0, tier: str = "code") -> str:
    _ms, mt = tier_limits(tier, policy)
    cap = mt if mt is not None else int(policy["h3_budget"].get("max_burst_bytes", 24576))
    inf = inflight_bytes(state, tier=tier)
    label = "symbolic/metadata" if tier == "symbolic" else "code"
    return (
        f"[HYGIENE-H3 BLOCKED] Coordinator single-step {label} incoming burst would exceed {cap} B "
        f"(inflight=~{inf} B, next=~{incoming_bytes} B). "
        f"Fetch smaller slices or delegate via scripts/ext_worker_run.py."
    )


def h3_tier_message(state: dict[str, Any], policy: dict[str, Any], tier: str, incoming_bytes: int = 0) -> str:
    _ms, max_turn = tier_limits(tier, policy)
    max_turn = max_turn or int(policy["h3_budget"]["max_turn_bytes"])
    tb = tier_turn_bytes(state, tier)
    field = "sym_bytes" if tier == "symbolic" else "code_bytes"
    label = "symbolic/metadata" if tier == "symbolic" else "code"
    if incoming_bytes > 0 and tb < max_turn:
        return (
            f"[HYGIENE-H3 BLOCKED] Coordinator per-turn {label} incoming context budget would be exceeded "
            f"({field}={tb}/{max_turn}, next=~{incoming_bytes} B). "
            f"Synthesize from existing receipts or delegate via scripts/ext_worker_run.py."
        )
    return (
        f"[HYGIENE-H3 BLOCKED] Coordinator per-turn {label} incoming context budget exhausted "
        f"({field}={tb}/{max_turn}). "
        f"Synthesize from existing receipts or delegate via scripts/ext_worker_run.py."
    )


def h3_tier_exhausted(state: dict[str, Any], policy: dict[str, Any], tier: str, incoming_bytes: int = 0) -> bool:
    _ms, max_turn = tier_limits(tier, policy)
    if max_turn is None:
        return False
    tb = tier_turn_bytes(state, tier)
    return tb >= max_turn or (incoming_bytes > 0 and tb + int(incoming_bytes) > max_turn)


def h3_message(state: dict[str, Any], policy: dict[str, Any], incoming_bytes: int = 0) -> str:
    return h3_tier_message(state, policy, "code", incoming_bytes)


def h3_exhausted(state: dict[str, Any], policy: dict[str, Any], incoming_bytes: int = 0) -> bool:
    return h3_tier_exhausted(state, policy, "code", incoming_bytes)


def emit(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def read_payload() -> dict[str, Any]:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    raw = sys.stdin.read(4_194_304)
    if not raw.strip():
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def deny(state: dict[str, Any], message: str) -> dict[str, Any]:
    state["blocks"] = int(state.get("blocks", 0)) + 1
    state["last_block"] = message[:240]
    return {"decision": "deny", "reason": message}


def passthrough(policy: dict[str, Any] | None) -> dict[str, Any]:
    """PreToolUse non-blocking verdict (agy requires an explicit decision)."""
    decision = (policy or {}).get("pretool_passthrough_decision", "allow")
    return {"decision": decision if decision in _PASSTHROUGH_DECISIONS else "allow"}


def run_hook(hook_name: str, handler: Any, fail_open: dict[str, Any] | None = None) -> int:
    """Common entry: parse stdin, run handler, emit JSON. Fail-open ONLY on internal crash (logged).

    `fail_open` is the output used when the payload is empty or the hook crashes
    (PreToolUse must pass an explicit decision; `{}` is a deny in agy). When
    `fail_open` carries a `decision` (PreToolUse), the emitted object is guaranteed
    to carry a known decision and — for denies — a non-empty reason, so agy can
    never surface a blank `tool call denied by pre-tool hook: `.
    """
    default = dict(fail_open or {})
    out: dict[str, Any] = default
    policy: dict[str, Any] | None = None
    try:
        payload = read_payload()
        if payload:
            policy = load_policy()
            result = handler(payload, policy)
            out = result if isinstance(result, dict) else default
    except Exception as exc:  # internal crash => fail-open, but never silently
        log_warning(f"{hook_name}: internal error {type(exc).__name__}: {str(exc)[:200]} (fail-open)")
        out = default
    if "decision" in default:
        if out.get("decision") not in _PASSTHROUGH_DECISIONS + ("deny",):
            out = default
        if out.get("decision") == "deny" and not str(out.get("reason") or "").strip():
            out = dict(out, reason=(
                f"[HYGIENE BLOCKED] {hook_name}: policy denial (reason unavailable). "
                f"Delegate excavation via scripts/ext_worker_run.py; see $HOME/.cache/aletheia-hygiene/hook_errors.log."
            ))
    emit(out)
    return 0


def error_log_mtime(policy: dict[str, Any]) -> float:
    try:
        return os.lstat(os.path.join(state_dir(policy), "hook_errors.log")).st_mtime
    except OSError:
        return 0.0


def prune_state(policy: dict[str, Any], max_age_s: float = 14 * 86400.0) -> None:
    d = state_dir(policy)
    marker = os.path.join(d, ".last_prune")
    now = time.time()
    try:
        if now - os.lstat(marker).st_mtime < 86400.0:
            return
    except OSError:
        pass
    try:
        for entry in os.scandir(d):
            if entry.name.endswith((".json", ".lock", ".marshal", ".tmp")) and entry.is_file(follow_symlinks=False):
                if now - entry.stat(follow_symlinks=False).st_mtime > max_age_s:
                    try:
                        os.unlink(entry.path)
                    except OSError:
                        pass
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        os.close(fd)
        os.utime(marker, None)
    except OSError:
        pass
