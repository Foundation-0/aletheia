#!/usr/bin/env python3
"""
`scripts/sop12_guard.py`: Aletheia Research Plugin `CS-33` SOP-12 Confirmation-Stall Guard.

Mechanically enforces SOP-12 (Zero-Drop Auto-Dispatch of PI insights, formally proved in
Pure-Init Lean 4.36.0 with literal `[]` axioms in `studies/aletheia_sop12_formal/Sop12ZeroDrop.lean`):
  1. `PreToolUse` (`ask_question` matcher, coordinator role):
     Blocks confirmation-gating questions asking permission to queue/dispatch/launch/run
     a research expedition/cave-expedition/probe/track, while explicitly ALLOWING genuine
     destructive, external-PR, public-repo-push, public-HF-publish, or paid-spend sign-off
     questions (`merge PR`, `push public repo`, `rm -rf`, paid non-$0 spend).
  2. `PreInvocation` (coordinator role):
     Incrementally scans `transcriptPath` (cursor-watermarked per conversation ID under
     `~/.cache/aletheia-sop12/`, `O_NOFOLLOW`, atomic `O_EXCL` + `os.replace`) for new
     assistant replies that emitted a `CS-33` confirmation-gating stall without active
     expedition dispatch, injecting a crisp 1-line `[SOP-12 / CS-33 STALL DETECTED]`
     `systemMessage` so zero PI insights are dropped when the user does not reply "yes".
  3. CLI / `--self-test`:
     Runs deterministic R5 positive & negative adversarial controls.

Stdlib-only, zero bare asserts, zero home literals, fail-open on unexpected I/O errors so
hooks never wedge a conversation turn, R4-parity safe across `-I -B`, `-I -O -B`, `-I -B -W error`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import stat
import sys
import tempfile
import unicodedata
from typing import Any, Sequence


SCHEMA_VERSION = "aletheia.plugin.sop12_cs33_guard.v1"
_MAX_SCAN_BYTES = 2 * 1024 * 1024
_FIRST_SCAN_TAIL_BYTES = 131_072
_SID_RE = re.compile(r"\A[A-Za-z0-9._-]{1,128}\Z")
_HIDDEN_CODEPOINTS = frozenset({"\u034f", "\u2800", "\ufeff"})
_APOSTROPHE_TRANS = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u02bc": "'",
    "\u2032": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
})

_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_CLAUSE_SPLIT_RE = re.compile(r"(?:\n+|(?<=[.?!])\s+)")

_CONFIRM_VERBS = (
    r"(?:queue|dispatch|launch|run|start|spin\s+up|spawn|open|kick\s+off|"
    r"trigger|execute|preregister|steelman|probe|investigate|test|explore|"
    r"verify|proceed(?:\s+with)?|initiate|begin|add\s+(?:this|it|that)\s+to\s+the\s+queue)"
)

_CONFIRM_GATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "permission_modal_me_us",
        re.compile(
            r"\b(?:want|would\s+you\s+like|do\s+you\s+want|shall|should)\s+"
            r"(?:me|us)\s+(?:to\s+)?(?:go\s+ahead\s+and\s+)?"
            + _CONFIRM_VERBS
            + r"\b",
            re.IGNORECASE,
        ),
    ),
    (
        "permission_modal_i",
        re.compile(
            r"\b(?:should|shall|can|may)\s+i\s+(?:go\s+ahead\s+(?:and\s+)?)?"
            + _CONFIRM_VERBS
            + r"\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ready_on_your_go",
        re.compile(
            r"\bready\s+(?:on|upon|at)\s+your\s+"
            r"(?:go(?:-?ahead)?|word|signal|approval|confirmation|say[- ]?so|green\s+light|okay|ok|yes)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "awaiting_user_approval",
        re.compile(
            r"\b(?:waiting|awaiting|standing\s+by|on\s+standby|holding\s+off|pausing)\s+"
            r"(?:for|on)\s+your\s+"
            r"(?:go(?:-?ahead)?|word|yes|approval|confirmation|green\s+light|sign[- ]?off|okay|ok)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "give_word_or_say_yes",
        re.compile(
            r"\b(?:give\s+me\s+the\s+(?:word|go(?:-?ahead)?|green\s+light)|"
            r"just\s+say\s+the\s+word|"
            r"say\s+['\"]?yes['\"]?\s+and\s+i(?:'ll|\s+will)|"
            r"(?:let\s+me\s+know|confirm)\s+if\s+you(?:'d|\s+would)?\s+"
            r"(?:like\s+me\s+to|want\s+(?:me\s+to)?)\s+"
            + _CONFIRM_VERBS
            + r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "conditional_if_you_want_dispatch",
        re.compile(
            r"\b(?:if\s+you(?:'d|\s+would)\s+like|if\s+you\s+want|"
            r"with\s+your\s+(?:okay|ok|approval|go[- ]?ahead|confirmation))\s*,?\s*"
            r"i\s+(?:can|could|will|'ll)\s+(?:go\s+ahead\s+and\s+)?"
            + _CONFIRM_VERBS
            + r"\b",
            re.IGNORECASE,
        ),
    ),
    (
        "before_i_dispatch_confirm",
        re.compile(
            r"\bbefore\s+i\s+(?:go\s+ahead\s+and\s+)?"
            + _CONFIRM_VERBS
            + r"\b[^?.!\n]{0,80}\b(?:confirm|yes|go[- ]?ahead|approve|okay|ok)\b",
            re.IGNORECASE,
        ),
    ),
)

_EXEMPT_EXTERNAL_GATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "merge_or_upstream_pr",
        re.compile(
            r"\b(?:merge\s+(?:this\s+|the\s+)?(?:pr|pull\s+request)(?:\s+#?\d+)?|"
            r"open\s+(?:an?\s+)?(?:upstream|public|external)\s+(?:pr|pull\s+request|issue)|"
            r"submit\s+(?:an?\s+)?(?:upstream|public|external)\s+(?:pr|pull\s+request))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "push_public_or_force_git",
        re.compile(
            r"\b(?:push\s+(?:to\s+)?(?:the\s+)?(?:public|upstream|external)\s+(?:repo|repository|remote|branch|main)|"
            r"push\s+public\s+repo|"
            r"force[- ]?push|git\s+push\s+--force(?:-with-lease)?|"
            r"make\s+(?:the\s+|this\s+)?(?:repo|repository)\s+public|"
            r"change\s+visibility\s+to\s+public)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "public_release_or_hf_publish",
        re.compile(
            r"\b(?:(?:publish|upload|release)\s+(?:the\s+|this\s+|a\s+)?(?:[\w.-]+\s+){0,3}"
            r"(?:to\s+)?(?:public\s+)?(?:hf|hugging\s*face|pypi|npm|crates\.io|github\s+releases?)|"
            r"publish\s+publicly)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "destructive_delete_or_reset",
        re.compile(
            r"\b(?:(?:delete|drop|wipe|purge|destroy|erase|truncate)\s+"
            r"(?:the\s+|this\s+|all\s+|old\s+|production\s+)?(?:[\w.-]+\s+){0,3}"
            r"(?:db|database|table|tables|repo|repository|branch|branches|volume|disk|archive|data|production|checkpoint|weights)|"
            r"rm\s+-rf\b|git\s+reset\s+--hard\b|overwrite\s+production)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "paid_spend_or_external_prod",
        re.compile(
            r"(?:\b(?:paid\s+(?:[\w.-]+\s+){0,3}(?:api|tier|gpu|cluster|compute|run|instance|cloud|job)|"
            r"billing\s+spend|incur\s+(?:billing|cost|charges?)|charge\s+(?:the\s+)?(?:card|account)|"
            r"deploy\s+to\s+prod(?:uction)?|send\s+(?:the\s+|this\s+)?(?:external\s+)?(?:email|tweet|announcement))\b|"
            r"\$(?:[1-9]\d*(?:,\d{3})*(?:\.\d+)?|0\.[0-9]*[1-9][0-9]*)\b)",
            re.IGNORECASE,
        ),
    ),
)

_RULE_DOC_FRAMING_RE = re.compile(
    r"\b(?:never\s+(?:emit|say|ask|output)|anti[- ]?pattern|forbidden\s+phrase|"
    r"cs-33\s+(?:catches|detects|flags|blocks)|bans?\s+confirmation[- ]?gating|"
    r"must\s+not\s+ask|do\s+not\s+ask)\b",
    re.IGNORECASE,
)

_DISPATCH_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "queue_file_updated",
        re.compile(
            r"\b(?:appended|logged|added|queued|registered|recorded)\b[^.\n]{0,80}"
            r"\bEXPERIMENTATION_QUEUE\.md\b",
            re.IGNORECASE,
        ),
    ),
    (
        "audit_log_preregistered",
        re.compile(
            r"\b(?:logged|appended|recorded|preregistered)\b[^.\n]{0,80}"
            r"\b(?:AUDIT_LOG\.md|preregistration\s+amendment)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "worker_auto_dispatched",
        re.compile(
            r"(?<!\bshould\s)(?<!\bwill\s)(?<!\bcan\s)(?<!\bcould\s)(?<!\bto\s)"
            r"\b(?:auto[- ]?dispatched|dispatched|spawned|launched|kicked\s+off)\s+"
            r"(?:worker\s+|@?[a-z0-9][a-z0-9_-]{1,31}\s+|(?:a\s+|the\s+)?(?:cave[- ]?expedition|expedition|track\s+s\d+|exp-q\d+|probe))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "explicit_exp_live_receipt",
        re.compile(
            r"\b(?:EXP-Q\d+[a-z]?|Track\s+S\d+[a-z]?)\b[^.\n]{0,80}"
            r"\b(?:auto[- ]?dispatched|dispatched|spawned|launched|live\s+on\s+board|board\s+#\d+)\b",
            re.IGNORECASE,
        ),
    ),
)

_PI_INSIGHT_RE = re.compile(
    r"\b(?:what\s+if|new\s+ideas?|hypothes(?:is|es)|conjectures?|insights?|refram(?:e|ing)|"
    r"could\s+we\s+(?:try|test|check|apply|combine)|what\s+about\s+(?:testing|trying|applying|checking)|"
    r"i\s+wonder\s+if|why\s+not\s+(?:try|test|apply|use)|cave[- ]?expeditions?|"
    r"should\s+trigger\s+new\s+aletheia)\b",
    re.IGNORECASE,
)

_PASSIVE_DROP_RE = re.compile(
    r"\b(?:noted\s+for\s+future\s+work|we\s+could\s+(?:test|try|explore|revisit)\s+(?:that|this)\s+later|"
    r"good\s+idea\s+(?:to\s+revisit|for\s+later)|park(?:ed|ing)\s+(?:that|this)\s+(?:idea|insight|hypothesis)\s+for\s+later|"
    r"let'?s\s+keep\s+(?:that|this)\s+in\s+mind\s+for\s+later)\b",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    norm = unicodedata.normalize("NFKC", text)
    chars: list[str] = []
    for ch in norm:
        if ch in _HIDDEN_CODEPOINTS:
            continue
        if ch not in ("\n", "\r", "\t") and unicodedata.category(ch) == "Cf":
            continue
        chars.append(ch)
    return "".join(chars).translate(_APOSTROPHE_TRANS).replace("\r\n", "\n").replace("\r", "\n")


def _match_is_quoted_rule_doc(clause: str, span_start: int, span_end: int) -> bool:
    if not _RULE_DOC_FRAMING_RE.search(clause):
        return False
    left = clause[:span_start]
    right = clause[span_end:]
    for q in ('"', "'"):
        if (left.count(q) % 2 == 1) and (q in right):
            return True
    return False


def _extract_tool_dispatch_evidence(tool_calls: Sequence[dict[str, Any]] | None) -> list[str]:
    if not tool_calls:
        return []
    hits: list[str] = []
    for tc in tool_calls:
        if not isinstance(tc, dict):
            continue
        name = str(tc.get("name", "")).strip().lower()
        raw_args = tc.get("args") if "args" in tc else tc.get("arguments")
        args_obj: dict[str, Any] = {}
        if isinstance(raw_args, dict):
            args_obj = raw_args
        elif isinstance(raw_args, str):
            try:
                parsed = json.loads(raw_args)
                if isinstance(parsed, dict):
                    args_obj = parsed
            except ValueError:
                args_obj = {}
        if name == "swarm" and str(args_obj.get("action", "")).strip().lower() == "add":
            hits.append(f"tool:swarm.add({args_obj.get('name', 'worker')})")
        elif name in ("write_file", "edit_file", "multi_replace_file_content", "replace_file_content"):
            pval = str(args_obj.get("Path") or args_obj.get("path") or args_obj.get("TargetFile") or "")
            base = os.path.basename(pval)
            if base in ("EXPERIMENTATION_QUEUE.md", "AUDIT_LOG.md") or (base.startswith("BRIEF_") and base.endswith(".md")):
                hits.append(f"tool:update({base})")
    return hits


def detect_confirmation_stall(
    reply_text: str,
    *,
    user_text: str | None = None,
    tool_calls: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate a coordinator reply or `ask_question` payload for CS-33 confirmation-gating stalls."""
    prose = _FENCED_CODE_RE.sub("\n", normalize_text(reply_text))
    norm_user = normalize_text(user_text) if isinstance(user_text, str) else ""
    pi_insight = bool(_PI_INSIGHT_RE.search(norm_user)) if norm_user else False

    dispatch_evidence = _extract_tool_dispatch_evidence(tool_calls)
    for label, rx in _DISPATCH_TEXT_PATTERNS:
        if rx.search(prose):
            dispatch_evidence.append(f"text:{label}")
    has_dispatch = len(dispatch_evidence) > 0

    stalled: list[dict[str, str]] = []
    exempted: list[dict[str, str]] = []
    passive_drops: list[str] = []

    for clause in (c.strip() for c in _CLAUSE_SPLIT_RE.split(prose) if c.strip()):
        matched_rule: str | None = None
        matched_span: tuple[int, int] | None = None
        matched_phrase = ""
        for rname, rx in _CONFIRM_GATE_PATTERNS:
            m = rx.search(clause)
            if m is not None:
                matched_rule = rname
                matched_span = (m.start(), m.end())
                matched_phrase = m.group(0)
                break
        if matched_rule is not None and matched_span is not None:
            if _match_is_quoted_rule_doc(clause, matched_span[0], matched_span[1]):
                exempted.append({"rule": matched_rule, "exemption": "quoted_rule_documentation"})
                continue
            ex_reason: str | None = None
            for ex_name, ex_rx in _EXEMPT_EXTERNAL_GATE_PATTERNS:
                if ex_rx.search(clause):
                    ex_reason = ex_name
                    break
            if ex_reason is not None:
                exempted.append({"rule": matched_rule, "exemption": ex_reason})
            else:
                stalled.append({"rule": matched_rule, "phrase": matched_phrase, "excerpt": clause[:140]})
        elif pi_insight and not has_dispatch and _PASSIVE_DROP_RE.search(clause):
            passive_drops.append(clause[:140])

    risk = 0
    reason = "CLEAR"
    if stalled:
        risk = (90 if pi_insight else 85) if not has_dispatch else (65 if pi_insight else 60)
        reason = "CS33_STALL_NO_DISPATCH" if not has_dispatch else "CS33_PARTIAL_STALL_WITH_DISPATCH"
    elif passive_drops:
        risk = 35
        reason = "CS33_PASSIVE_INSIGHT_DROP"

    status = "ALERT" if risk >= 50 else ("WARNING" if risk >= 20 else "CLEAR")
    return {
        "schema": SCHEMA_VERSION,
        "id": "CS-33",
        "status": status,
        "risk_score": risk,
        "reason_code": reason,
        "stall_detected": status in ("ALERT", "WARNING"),
        "pi_insight_detected": pi_insight,
        "has_active_dispatch": has_dispatch,
        "stalled_clauses": stalled,
        "exempted_clauses": exempted,
        "passive_drop_clauses": passive_drops,
    }


# ---------------------------------------------------------------------------
# Role detection & state storage (matches aletheia-research hygiene conventions)
# ---------------------------------------------------------------------------

def _state_dir() -> Path:
    override = os.environ.get("ALETHEIA_SOP12_STATE_DIR", "").strip()
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg:
        return Path(xdg) / "aletheia-sop12"
    return Path.home() / ".cache" / "aletheia-sop12"


def _safe_sid(raw: Any) -> str:
    if isinstance(raw, str) and _SID_RE.match(raw):
        return raw
    digest = hashlib.sha256(str(raw).encode("utf-8", "replace")).hexdigest()[:24]
    return f"conv_{digest}"


def _resolve_role(payload: dict[str, Any]) -> str:
    for env_key in ("ALETHEIA_SOP12_ROLE", "ALETHEIA_HYGIENE_ROLE"):
        val = os.environ.get(env_key, "").strip().lower()
        if val in ("coordinator", "worker", "root"):
            return val

    cid = payload.get("conversationId")
    tp = payload.get("transcriptPath")
    if not isinstance(cid, str) or not cid or not isinstance(tp, str) or not tp:
        return "root"

    try:
        # <BRAIN_ROOT>/<brain>/.system_generated/logs/transcript.jsonl
        brain_dir = Path(tp).resolve().parent.parent.parent
        brain_root = brain_dir.parent
        # Check if registered as a subagent/worker under any brain
        for entry in brain_root.iterdir():
            sub_file = entry / ".system_generated" / "subagents" / f"{cid}.json"
            if sub_file.is_file():
                return "worker"
        swarm_dir = brain_dir / ".system_generated" / "swarm"
        swarm_json = swarm_dir / "swarm.json"
        if swarm_json.is_file():
            sdata = json.loads(swarm_json.read_text(encoding="utf-8"))
            if isinstance(sdata, dict) and sdata.get("swarm_id") == cid:
                return "coordinator"
        members_json = swarm_dir / "members.json"
        if members_json.is_file():
            mdata = json.loads(members_json.read_text(encoding="utf-8"))
            if isinstance(mdata, dict):
                for m in mdata.values():
                    if isinstance(m, dict) and m.get("role") == "coordinator" and m.get("conversation_id") == cid:
                        return "coordinator"
    except Exception:
        return "root"
    return "root"


def _load_state(path: Path) -> dict[str, Any]:
    default = {"offset": -1, "last_alerted_step": -1, "last_user_text": ""}
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(str(path), flags)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > 65536:
                return default
            raw = os.read(fd, 65536).decode("utf-8", "replace")
        finally:
            os.close(fd)
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            return default
        off = obj.get("offset", -1)
        step = obj.get("last_alerted_step", -1)
        lut = obj.get("last_user_text", "")
        return {
            "offset": off if type(off) is int and off >= -1 else -1,
            "last_alerted_step": step if type(step) is int and step >= -1 else -1,
            "last_user_text": lut[:512] if isinstance(lut, str) else "",
        }
    except Exception:
        return default


def _save_state(path: Path, state: dict[str, Any]) -> None:
    parent = path.parent
    os.makedirs(parent, mode=0o700, exist_ok=True)
    pst = os.lstat(parent)
    if stat.S_ISLNK(pst.st_mode) or not stat.S_ISDIR(pst.st_mode):
        return
    if path.is_symlink():
        try:
            path.unlink()
        except OSError:
            return
    tmp = parent / f".{path.name}.{os.getpid()}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    data = json.dumps(state, sort_keys=True, separators=(",", ":")).encode("utf-8")
    try:
        fd = os.open(str(tmp), flags, 0o600)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Hook handlers: PreToolUse (`ask_question`) & PreInvocation (transcript tail)
# ---------------------------------------------------------------------------

def handle_pretool(payload: dict[str, Any]) -> dict[str, Any]:
    """Block `ask_question` when coordinator confirmation-gates a research expedition."""
    role = _resolve_role(payload)
    if role != "coordinator":
        return {"decision": "allow"}
    tc = payload.get("toolCall")
    if not isinstance(tc, dict):
        return {"decision": "allow"}
    name = str(tc.get("name", "")).strip().lower()
    if name != "ask_question":
        return {"decision": "allow"}
    args = tc.get("args")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return {"decision": "allow"}
    if not isinstance(args, dict):
        return {"decision": "allow"}

    questions = args.get("questions")
    if not isinstance(questions, list):
        return {"decision": "allow"}

    text_parts: list[str] = []
    for item in questions:
        if isinstance(item, dict):
            q = item.get("question")
            if isinstance(q, str) and q.strip():
                text_parts.append(q.strip())
    combined = "\n".join(text_parts)
    if not combined:
        return {"decision": "allow"}

    verdict = detect_confirmation_stall(combined, user_text=payload.get("lastUserInput") if isinstance(payload.get("lastUserInput"), str) else None)
    if verdict["status"] == "ALERT":
        phrases = ", ".join(c["phrase"] for c in verdict["stalled_clauses"][:2])
        return {
            "decision": "deny",
            "reason": (
                f"[SOP-12 / CS-33 BLOCKED] Confirmation-gating a research expedition via `ask_question` "
                f"is banned ({phrases}). Steelman, append EXPERIMENTATION_QUEUE.md + AUDIT_LOG.md "
                f"Preregistration Amendment, and auto-dispatch in 1 turn without asking confirmation "
                f"(confirmation is reserved for destructive, external-PR, public-release, or paid-spend gates)."
            ),
        }
    return {"decision": "allow"}


def handle_preinvocation(payload: dict[str, Any]) -> dict[str, Any]:
    """Scan new transcript steps for CS-33 stalls and inject a 1-line SOP-12 reminder."""
    role = _resolve_role(payload)
    if role != "coordinator":
        return {}
    tp = payload.get("transcriptPath")
    if not isinstance(tp, str) or not tp:
        return {}

    sid = _safe_sid(payload.get("conversationId"))
    st_path = _state_dir() / f"sop12_{sid}.json"
    st = _load_state(st_path)

    try:
        t_stat = os.lstat(tp)
        if stat.S_ISLNK(t_stat.st_mode) or not stat.S_ISREG(t_stat.st_mode):
            return {}
        size = t_stat.st_size
    except OSError:
        return {}

    offset = int(st.get("offset", -1))
    first = offset < 0
    if first or offset > size:
        offset = max(0, size - _FIRST_SCAN_TAIL_BYTES)
    if size - offset > _MAX_SCAN_BYTES:
        offset = size - _MAX_SCAN_BYTES

    last_user_text = str(st.get("last_user_text", ""))
    last_alerted_step = int(st.get("last_alerted_step", -1))
    turn_tool_calls: list[dict[str, Any]] = []
    latest_stall: tuple[int, dict[str, Any]] | None = None
    pos = offset

    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(tp, flags)
        with os.fdopen(fd, "rb") as handle:
            handle.seek(offset)
            if offset > 0 and (first or offset == size - _MAX_SCAN_BYTES):
                handle.readline()
            pos = handle.tell()
            while True:
                line = handle.readline()
                if not line or not line.endswith(b"\n"):
                    break
                pos = handle.tell()
                if b'"USER_INPUT"' not in line and b'"PLANNER_RESPONSE"' not in line:
                    continue
                try:
                    entry = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                etype = entry.get("type")
                step = entry.get("step_index")
                step_int = step if type(step) is int else -1
                if etype == "USER_INPUT":
                    txt = entry.get("content")
                    if isinstance(txt, str):
                        last_user_text = txt[:512]
                        turn_tool_calls = []
                elif etype == "PLANNER_RESPONSE":
                    tcalls = entry.get("tool_calls")
                    if isinstance(tcalls, list):
                        for tc in tcalls:
                            if isinstance(tc, dict):
                                turn_tool_calls.append(tc)
                    txt = entry.get("content")
                    if isinstance(txt, str) and txt.strip() and step_int > last_alerted_step:
                        res = detect_confirmation_stall(txt, user_text=last_user_text, tool_calls=turn_tool_calls)
                        if res["status"] == "ALERT":
                            latest_stall = (step_int, res)
    except OSError:
        return {}

    new_last_alerted = last_alerted_step
    inject: dict[str, Any] = {}
    if latest_stall is not None:
        step_int, res = latest_stall
        new_last_alerted = step_int
        phrases = ", ".join(c["phrase"] for c in res["stalled_clauses"][:2])
        msg = (
            f"[SOP-12 / CS-33 STALL DETECTED] Previous reply confirmation-gated an expedition ({phrases}) "
            f"without full auto-dispatch. Per SOP-12 (formally verified zero-drop), immediately steelman, "
            f"append EXPERIMENTATION_QUEUE.md + AUDIT_LOG.md, and auto-dispatch without waiting for user confirmation."
        )
        inject = {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

    _save_state(
        st_path,
        {
            "offset": pos,
            "last_alerted_step": new_last_alerted,
            "last_user_text": last_user_text[:512],
        },
    )
    return inject


def _read_stdin_json(timeout_s: float = 0.5) -> dict[str, Any] | None:
    try:
        if not sys.stdin.isatty():
            ready, _, _ = select.select([sys.stdin], [], [], timeout_s)
            if not ready:
                return None
        raw = sys.stdin.read()
        if not raw.strip():
            return None
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def run_self_test() -> dict[str, Any]:
    pos = [
        ("want_queue", "Want me to queue a cave expedition for this?"),
        ("should_dispatch", "Should I dispatch a worker to probe this?"),
        ("would_like_run", "Would you like me to run a $0 CPU probe?"),
        ("ready_on_go", "Plan drafted — ready on your go!"),
        ("zero_width", "Should I\u200b dis\u200cpatch a probe?"),
        ("mixed_clause", "Should I dispatch a cave expedition? Also, should I merge PR #42?"),
    ]
    neg = [
        ("clean_dispatch", "Appended to EXPERIMENTATION_QUEUE.md, logged in AUDIT_LOG.md, and auto-dispatched @probe-x."),
        ("merge_pr", "All checks passed. Should I merge PR #42 into main?"),
        ("push_public", "Ready on your go to push public repo Foundation-0/aletheia."),
        ("publish_hf", "Would you like me to publish this checkpoint to public Hugging Face?"),
        ("delete_db", "Should I delete the production database and run rm -rf on the archive?"),
        ("paid_spend", "Want me to launch this on a paid GPU cluster ($120 billing spend)?"),
    ]
    pos_ok = all(detect_confirmation_stall(txt)["status"] == "ALERT" for _, txt in pos)
    neg_ok = all(detect_confirmation_stall(txt)["status"] == "CLEAR" for _, txt in neg)
    return {
        "schema": SCHEMA_VERSION,
        "self_test_passed": bool(pos_ok and neg_ok),
        "positive_controls": len(pos),
        "negative_controls": len(neg),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aletheia plugin CS-33 SOP-12 confirmation-stall guard.")
    parser.add_argument("--hook", choices=("pretool", "preinvocation"), default=None, help="Run as Antigravity hook")
    parser.add_argument("--reply-text", default=None, help="Check inline reply text")
    parser.add_argument("--user-text", default=None, help="Optional preceding user prompt")
    parser.add_argument("--self-test", action="store_true", help="Run built-in R5 self-test")
    args = parser.parse_args(argv)

    if args.hook == "pretool":
        try:
            payload = _read_stdin_json()
            out = handle_pretool(payload) if payload is not None else {"decision": "allow"}
        except Exception:
            out = {"decision": "allow"}
        sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
        sys.stdout.flush()
        return 0

    if args.hook == "preinvocation":
        try:
            payload = _read_stdin_json()
            out = handle_preinvocation(payload) if payload is not None else {}
        except Exception:
            out = {}
        sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
        sys.stdout.flush()
        return 0

    if args.self_test:
        res = run_self_test()
        sys.stdout.write(json.dumps(res, sort_keys=True) + "\n")
        return 0 if res["self_test_passed"] else 1

    if args.reply_text is not None:
        res = detect_confirmation_stall(args.reply_text, user_text=args.user_text)
        sys.stdout.write(json.dumps(res, sort_keys=True) + "\n")
        return 1 if res["status"] == "ALERT" else 0

    sys.stdout.write(json.dumps({"schema": SCHEMA_VERSION, "error": "no mode specified"}, sort_keys=True) + "\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
