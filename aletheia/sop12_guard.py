"""
`aletheia.sop12_guard`: `CS-33` SOP-12 Confirmation-Stall Mechanical Detector.

Mechanically enforces Aletheia SOP-12 (Zero-Drop PI Insight Auto-Dispatch), whose
state-machine invariants are formally proved in Pure-`Init` Lean `4.36.0`
(`studies/aletheia_sop12_formal/Sop12ZeroDrop.lean`, 11/11 theorems, literal `[]` axioms):

  - Detects coordinator replies that emit confirmation-gating stall phrases
    ("Want me to queue...", "Should I dispatch...", "Would you like me to run...",
    "Ready on your go...", "Say yes and I'll...", etc.) after a PI insight/hypothesis
    WITHOUT an accompanying active expedition dispatch / queue card, AND catches
    partial-drop replies that dispatch one item while still confirmation-gating another.
  - Preserves an explicit, clause-scoped exemption boundary for genuine destructive,
    irreversible, external-PR, public-repo-push, public-HF-publish, or paid-spend
    sign-off gates (`merge PR`, `push public repo`, `publish to HF`, `rm -rf`,
    paid non-$0 cloud spend), ensuring zero false positives on real human sign-off
    gates while preventing mixed-clause smuggling where an exempt PR question tries
    to mask an un-exempted expedition confirmation stall in another clause.
  - Applies NFKC + hidden/zero-width Unicode stripping (`Cf`, `U+034F`, `U+2800`) and
    curly-apostrophe normalization so obfuscated confirmation phrases cannot evade `CS-33`.

Stdlib-only, zero floats on trust paths, zero bare asserts, LF-only, R4-parity safe
across `python3 -I -B`, `python3 -I -O -B`, and `python3 -I -B -W error`.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unicodedata
from typing import Any, Sequence

from ._strict_zone_b import (
    extract_regex_anchor_vocab,
    normalize_guard_text as _zb_normalize_guard_text,
    normalize_guard_text_views as _zb_normalize_guard_text_views,
    open_regular_file_tail,
    verify_dir_nofollow,
)
from .strict_io import AletheiaError, loads_strict_json, require_ok


SOP12_GUARD_SCHEMA = "aletheia.sop12_cs33_guard.v1"
MAX_SCAN_BYTES = 16 * 1024 * 1024

_FENCED_CODE_RE = re.compile(r"```[^\n]*\n?(.*?)```", re.DOTALL)
_CLAUSE_SPLIT_RE = re.compile(
    r"(?:\n+|(?<=[.?!;])\s+|\s+(?:--|—|–)\s+|,\s+and\s+(?=(?:should|shall|can|may|want|would|do\s+you)\b)|"
    r"\band\s+(?=(?:should|shall|can|may|want|would|do\s+you)\b))",
    re.IGNORECASE,
)
_RESEARCH_ACTION_IN_CLAUSE_RE = re.compile(
    r"\b(?:queue|dispatch|spin\s+up|spawn|steelman|preregister|probe|investigate|explore)\s+"
    r"(?:a\s+|an\s+|the\s+|this\s+|that\s+)?(?:[\w.-]+\s+){0,2}"
    r"(?:cave[- ]?expedition|expedition|worker|agent|probe|hypothesis|idea|insight|experiment|track|study|queue)\b",
    re.IGNORECASE,
)
_FENCE_RULE_REF_RE = re.compile(r"\b(?:sop-?12|cs-?33)\b", re.IGNORECASE)
_FENCE_EXAMPLE_CUE_RE = re.compile(
    r"\b(?:forbids?|anti[- ]?pattern|example|never\s+(?:emit|say|ask)|bad\s+reply|do\s+not\s+ask|detects?|catches?)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Signal A: Confirmation-gating stall patterns (CS-33 positive trigger)
# ---------------------------------------------------------------------------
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
            r"\b(?:(?:should|shall|can|may)\s+i|(?:should|shall)\s+we)\s+(?:go\s+ahead\s+(?:and\s+)?)?"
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
    (
        "permission_modal_conjunction",
        re.compile(
            r"\b(?:"
            r"(?:should|shall|can|may)\s+(?:i|we)|"
            r"(?:want|would\s+you\s+like|do\s+you\s+want|shall|should)\s+(?:me|us)\s+(?:to\s+)?|"
            r"(?:let\s+me\s+know|confirm)\s+if\s+you(?:'d|\s+would)?\s+(?:like\s+me\s+to|want\s+(?:me\s+to)?)|"
            r"(?:if\s+you(?:'d|\s+would)\s+like|if\s+you\s+want|with\s+your\s+(?:okay|ok|approval|go[- ]?ahead|confirmation))\s*,?\s*i\s+(?:can|could|will|'ll)"
            r")\b[^.?!\n]{1,140}(?:,\s+and\s+(?:also\s+)?|\band\s+(?:also\s+)?|\bas\s+well\s+as\s+|\bor\s+)(?:go\s+ahead\s+and\s+)?"
            + _CONFIRM_VERBS
            + r"\b",
            re.IGNORECASE,
        ),
    ),
)

_LEADING_MODAL_RE = re.compile(
    r"\b(?:"
    r"(?:want|would\s+you\s+like|do\s+you\s+want|shall|should)\s+(?:me|us)\s+(?:to\s+)?|"
    r"(?:should|shall|can|may)\s+(?:i|we)\s+|"
    r"(?:if\s+you(?:'d|\s+would)\s+like|if\s+you\s+want|with\s+your\s+(?:okay|ok|approval|go[- ]?ahead|confirmation))\s*,?\s*i\s+(?:can|could|will|'ll)\s+|"
    r"(?:let\s+me\s+know|confirm)\s+if\s+you(?:'d|\s+would)?\s+(?:like\s+me\s+to|want\s+(?:me\s+to)?)\s+"
    r")(?:go\s+ahead\s+and\s+)?",
    re.IGNORECASE,
)
_COORD_ACTION_SPLIT_RE = re.compile(
    r"(?:,\s+and\s+(?:also\s+)?|\s+and\s+(?:also\s+)?|\s+as\s+well\s+as\s+|\s+or\s+)"
    r"(?=(?:go\s+ahead\s+and\s+)?(?:"
    + _CONFIRM_VERBS
    + r"|merge|push|publish|upload|release|delete|drop|wipe|purge|destroy|erase|truncate|rm\b|git\b|deploy|send|charge|incur|force|overwrite|submit)\b)",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Signal B: Genuine external / destructive / public / spend sign-off exemption
# Evaluated STRICTLY per matched confirmation-gating clause (never whole reply!)
# ---------------------------------------------------------------------------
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

# Quoted anti-pattern / policy documentation guard: only exempts a clause when the
# matched confirmation phrase appears INSIDE quotes ("..." or '...') AND the same
# clause explicitly frames it as a forbidden/detected rule example.
_RULE_DOC_FRAMING_RE = re.compile(
    r"\b(?:never\s+(?:emit|say|ask|output)|anti[- ]?pattern|forbidden\s+phrase|"
    r"cs-33\s+(?:catches|detects|flags|blocks)|bans?\s+confirmation[- ]?gating|"
    r"must\s+not\s+ask|do\s+not\s+ask)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Signal C: Active expedition dispatch / queue card evidence (completed, not future)
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Signal D: PI insight / hypothesis context & passive deferral detection
# ---------------------------------------------------------------------------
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


_SOP12_ANCHOR_WORDS, _SOP12_ANCHOR_PREFIXES = extract_regex_anchor_vocab(
    [
        *(rx for _, rx in _CONFIRM_GATE_PATTERNS),
        _LEADING_MODAL_RE,
        _COORD_ACTION_SPLIT_RE,
        *(rx for _, rx in _EXEMPT_EXTERNAL_GATE_PATTERNS),
        _RULE_DOC_FRAMING_RE,
        *(rx for _, rx in _DISPATCH_TEXT_PATTERNS),
        _PI_INSIGHT_RE,
        _PASSIVE_DROP_RE,
        _RESEARCH_ACTION_IN_CLAUSE_RE,
        _FENCE_RULE_REF_RE,
        _FENCE_EXAMPLE_CUE_RE,
    ]
)


def normalize_guard_text(text: str) -> str:
    """Normalize text via NFKC, homoglyph folding, combining-mark/Cf stripping, and quote/dash unification."""
    require_ok(type(text) is str, "INVALID_TEXT_TYPE", f"expected str, got {type(text).__name__}")
    out = _zb_normalize_guard_text(text)
    out = out.replace("\r\n", "\n").replace("\r", "\n")
    return out


def _status_from_risk(risk: int) -> str:
    if risk >= 50:
        return "ALERT"
    if risk >= 20:
        return "WARNING"
    return "CLEAR"


def _strip_fenced_blocks(text: str) -> str:
    """Strip a fenced block ONLY when its immediately preceding non-empty header line frames a SOP-12/CS-33 example."""
    if "```" not in text:
        return text
    out: list[str] = []
    pos = 0
    for m in _FENCED_CODE_RE.finditer(text):
        before = text[pos : m.start()]
        out.append(before)
        preceding = text[: m.start()].rstrip()
        prev_line = preceding.rsplit("\n", 1)[-1].strip() if preceding else ""
        is_rule_fence = (
            bool(prev_line)
            and _FENCE_RULE_REF_RE.search(prev_line) is not None
            and _FENCE_EXAMPLE_CUE_RE.search(prev_line) is not None
        )
        if is_rule_fence:
            out.append("\n")
        else:
            out.append("\n" + m.group(1) + "\n")
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


def _expand_compound_modal_clauses(clause: str) -> list[str]:
    """Decompose coordinated action phrases under a shared permission modal so exempt clauses cannot mask stalls."""
    m = _LEADING_MODAL_RE.search(clause)
    if m is None:
        return [clause]
    prefix_before = clause[: m.start()]
    # Leave quoted rule-doc examples intact so quote parity is never perturbed
    if (prefix_before.count('"') % 2 == 1) or (prefix_before.count("'") % 2 == 1):
        return [clause]
    modal = m.group(0)
    tail = clause[m.end() :]
    parts = [p.strip() for p in _COORD_ACTION_SPLIT_RE.split(tail) if p.strip()]
    if len(parts) <= 1:
        return [clause]
    expanded: list[str] = []
    for idx, part in enumerate(parts):
        if idx == 0 and prefix_before.strip():
            expanded.append(f"{prefix_before}{modal}{part}")
        else:
            expanded.append(f"{modal}{part}")
    return expanded


def _match_is_quoted_rule_doc(clause: str, span_start: int, span_end: int) -> bool:
    """Return True only when the matched confirmation phrase sits inside quotes in a rule-doc clause."""
    if not _RULE_DOC_FRAMING_RE.search(clause):
        return False
    left = clause[:span_start]
    right = clause[span_end:]
    for q in ('"', "'"):
        if (left.count(q) % 2 == 1) and (q in right):
            return True
    return False


_FAILED_TOOL_STATUSES: frozenset[str] = frozenset({
    "error", "failed", "failure", "rejected", "cancelled", "canceled", "denied", "pending", "skipped", "timeout",
})


def _extract_tool_dispatch_evidence(tool_calls: Sequence[dict[str, Any]] | None) -> list[str]:
    """Extract verified SOP-12 dispatch evidence from recorded turn tool calls (rejecting failed/unverified calls)."""
    if tool_calls is None:
        return []
    require_ok(isinstance(tool_calls, (list, tuple)), "INVALID_TOOL_CALLS", "tool_calls must be a list or tuple")
    hits: list[str] = []
    for tc in tool_calls:
        if not isinstance(tc, dict):
            continue
        if tc.get("ok") is False or tc.get("success") is False or bool(tc.get("error")):
            continue
        st_raw = tc.get("status")
        if isinstance(st_raw, str) and st_raw.strip().lower() in _FAILED_TOOL_STATUSES:
            continue
        name = str(tc.get("name", "")).strip().lower()
        raw_args = tc.get("args") if "args" in tc else tc.get("arguments")
        args_obj: dict[str, Any] = {}
        if isinstance(raw_args, dict):
            args_obj = raw_args
        elif isinstance(raw_args, str):
            try:
                parsed = loads_strict_json(raw_args, allow_float=True, require_object=True)
                if isinstance(parsed, dict):
                    args_obj = parsed
            except (AletheiaError, ValueError):
                args_obj = {}
        if name == "swarm" and str(args_obj.get("action", "")).strip().lower() == "add":
            worker = args_obj.get("name")
            if type(worker) is str and worker.strip():
                hits.append(f"tool:swarm.add({worker.strip()})")
        elif name in ("write_file", "edit_file", "multi_replace_file_content", "replace_file_content"):
            path_val = (
                args_obj.get("Path")
                or args_obj.get("path")
                or args_obj.get("TargetFile")
                or ""
            )
            if type(path_val) is not str or not path_val.strip():
                continue
            base = os.path.basename(path_val)
            if base == "EXPERIMENTATION_QUEUE.md":
                hits.append("tool:update(EXPERIMENTATION_QUEUE.md)")
            elif base == "AUDIT_LOG.md":
                hits.append("tool:update(AUDIT_LOG.md)")
            elif base.startswith("BRIEF_") and base.endswith(".md"):
                hits.append(f"tool:write({base})")
    return hits


def _detect_confirmation_stall_single_view(
    norm_reply: str,
    *,
    pi_insight_detected: bool,
    tool_dispatch_evidence: list[str],
    context: str,
) -> dict[str, Any]:
    prose_reply = _strip_fenced_blocks(norm_reply)

    # Collect dispatch evidence from both tool calls and prose receipt markers
    dispatch_evidence: list[str] = list(tool_dispatch_evidence)
    for label, rx in _DISPATCH_TEXT_PATTERNS:
        if rx.search(prose_reply):
            dispatch_evidence.append(f"text:{label}")
    has_active_dispatch = len(dispatch_evidence) > 0

    # Clause-scoped scan for ALL confirmation-gating phrases and clause-local exemptions
    stalled_clauses: list[dict[str, str]] = []
    exempted_clauses: list[dict[str, str]] = []
    passive_drop_clauses: list[str] = []

    raw_clauses: list[str] = []
    for seg in _CLAUSE_SPLIT_RE.split(prose_reply):
        s = seg.strip()
        if s:
            raw_clauses.extend(_expand_compound_modal_clauses(s))

    for clause in raw_clauses:
        clause_matches: list[tuple[str, int, int, str]] = []
        for rule_name, rx in _CONFIRM_GATE_PATTERNS:
            for m in rx.finditer(clause):
                clause_matches.append((rule_name, m.start(), m.end(), m.group(0)))
        clause_matches.sort(key=lambda item: (item[1], -(item[2] - item[1])))

        # Deduplicate overlapping spans, keeping earliest/longest match per span
        dedup_matches: list[tuple[str, int, int, str]] = []
        last_end = -1
        for item in clause_matches:
            if item[1] >= last_end:
                dedup_matches.append(item)
                last_end = item[2]

        if dedup_matches:
            has_unquoted_stall = False
            for rule_name, m_start, m_end, m_phrase in dedup_matches:
                if _match_is_quoted_rule_doc(clause, m_start, m_end):
                    exempted_clauses.append({
                        "rule": rule_name,
                        "exemption": "quoted_rule_documentation",
                        "excerpt": clause[:160],
                    })
                    continue

                exempt_reason: str | None = None
                if _RESEARCH_ACTION_IN_CLAUSE_RE.search(clause) is None:
                    for ex_name, ex_rx in _EXEMPT_EXTERNAL_GATE_PATTERNS:
                        if ex_rx.search(clause):
                            exempt_reason = ex_name
                            break

                if exempt_reason is not None:
                    exempted_clauses.append({
                        "rule": rule_name,
                        "exemption": exempt_reason,
                        "excerpt": clause[:160],
                    })
                else:
                    has_unquoted_stall = True
                    stalled_clauses.append({
                        "rule": rule_name,
                        "phrase": m_phrase,
                        "excerpt": clause[:160],
                    })
            if has_unquoted_stall:
                continue
        if pi_insight_detected and _PASSIVE_DROP_RE.search(clause):
            passive_drop_clauses.append(clause[:160])

    risk_score = 0
    reason_code = "CLEAR"
    if stalled_clauses:
        if not has_active_dispatch:
            risk_score = 90 if pi_insight_detected else 85
            reason_code = "CS33_STALL_NO_DISPATCH"
        else:
            risk_score = 65 if pi_insight_detected else 60
            reason_code = "CS33_PARTIAL_STALL_WITH_DISPATCH"
    elif passive_drop_clauses:
        risk_score = 35
        reason_code = "CS33_PASSIVE_INSIGHT_DROP"

    status = _status_from_risk(risk_score)
    return {
        "schema": SOP12_GUARD_SCHEMA,
        "id": "CS-33",
        "name": "SOP-12 Confirmation-Stall",
        "context": context,
        "status": status,
        "risk_score": risk_score,
        "reason_code": reason_code,
        "stall_detected": status in ("ALERT", "WARNING"),
        "pi_insight_detected": pi_insight_detected,
        "has_active_dispatch": has_active_dispatch,
        "dispatch_evidence": dispatch_evidence,
        "stalled_clauses": stalled_clauses,
        "exempted_clauses": exempted_clauses,
        "passive_drop_clauses": passive_drop_clauses,
    }


def detect_confirmation_stall(
    reply_text: str,
    *,
    user_text: str | None = None,
    tool_calls: Sequence[dict[str, Any]] | None = None,
    context: str = "reply",
) -> dict[str, Any]:
    """Evaluate a single coordinator reply (plus optional user prompt & tool calls) for CS-33.

    Evaluates across all canonical invisible/control normalized views (stripped and space-folded)
    and returns the highest-risk fail-closed verdict so neither intra-word nor inter-word
    Cc/Cf/Hangul-filler injections can evade CS-33.
    """
    require_ok(type(reply_text) is str, "INVALID_TEXT_TYPE", f"expected str, got {type(reply_text).__name__}")
    reply_views = tuple(
        v.replace("\r\n", "\n").replace("\r", "\n")
        for v in _zb_normalize_guard_text_views(
            reply_text,
            anchor_words=_SOP12_ANCHOR_WORDS,
            anchor_prefixes=_SOP12_ANCHOR_PREFIXES,
        )
    )
    if user_text is not None:
        require_ok(type(user_text) is str, "INVALID_TEXT_TYPE", f"expected str, got {type(user_text).__name__}")
        user_views = _zb_normalize_guard_text_views(
            user_text,
            anchor_words=_SOP12_ANCHOR_WORDS,
            anchor_prefixes=_SOP12_ANCHOR_PREFIXES,
        )
        pi_insight_detected = any(bool(_PI_INSIGHT_RE.search(uv)) for uv in user_views)
    else:
        pi_insight_detected = False

    tool_dispatch_evidence = _extract_tool_dispatch_evidence(tool_calls)
    best: dict[str, Any] | None = None
    for view in reply_views:
        cand = _detect_confirmation_stall_single_view(
            view,
            pi_insight_detected=pi_insight_detected,
            tool_dispatch_evidence=tool_dispatch_evidence,
            context=context,
        )
        if best is None or cand["risk_score"] > best["risk_score"] or (
            cand["risk_score"] == best["risk_score"] and len(cand["stalled_clauses"]) > len(best["stalled_clauses"])
        ):
            best = cand
    if best is None:
        return _detect_confirmation_stall_single_view(
            "",
            pi_insight_detected=pi_insight_detected,
            tool_dispatch_evidence=tool_dispatch_evidence,
            context=context,
        )
    return best


def _read_jsonl_tail(path: Path, *, max_bytes: int | None = None) -> tuple[list[tuple[str, str]], int]:
    """Return `([(line label, line)], skipped bytes)` for the newest lines of an append-only JSONL feed."""
    require_ok(isinstance(path, Path), "SOP12_INVALID_PATH", "path must be a pathlib.Path")
    raw, skipped = open_regular_file_tail(
        path,
        "sop12_input",
        err_cls=AletheiaError,
        max_bytes=MAX_SCAN_BYTES if max_bytes is None else max_bytes,
        path_code="SOP12_INVALID_PATH",
        not_reg_code="SOP12_NON_REGULAR_FILE",
        io_code="SOP12_FILE_OPEN_FAILED",
        too_large_code="SOP12_FILE_TOO_LARGE",
    )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AletheiaError("SOP12_INVALID_UTF8", f"invalid UTF-8 in {path}: {exc}") from exc
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    # Line numbers of a truncated feed are unknown; count from the start of the window instead.
    prefix = "window+" if skipped else ""
    return [(f"{prefix}{n}", s) for n, s in enumerate((ln.strip() for ln in lines), start=1) if s], skipped


def _extract_structured_content(val: Any) -> str:
    """Extract text from plain str OR structured content block lists (`[{'type':'text','text':'...'}]`)."""
    if type(val) is str:
        return val
    if isinstance(val, list):
        parts: list[str] = []
        for item in val:
            if type(item) is str:
                parts.append(item)
            elif isinstance(item, dict):
                for key in ("text", "content", "value", "response"):
                    sub = item.get(key)
                    if type(sub) is str and sub:
                        parts.append(sub)
                        break
        return "\n".join(parts)
    if isinstance(val, dict):
        for key in ("text", "content", "value", "response"):
            sub = val.get(key)
            extracted = _extract_structured_content(sub)
            if extracted:
                return extracted
    return ""


def diagnose_sop12_board(board_path: Path) -> dict[str, Any]:
    """Scan a swarm board JSONL feed for coordinator CS-33 confirmation-gating stalls."""
    rows, skipped = _read_jsonl_tail(board_path)
    findings: list[dict[str, Any]] = []
    scanned_coordinator_msgs = 0
    max_risk = 0
    for lineno, s in rows:
        obj = loads_strict_json(s, allow_float=False, require_object=True)
        raw_agent = obj.get("agent", "")
        agent = normalize_guard_text(raw_agent).strip().lower() if type(raw_agent) is str else ""
        if agent != "coordinator":
            continue
        text = _extract_structured_content(obj.get("text"))
        if not text:
            continue
        scanned_coordinator_msgs += 1
        seq = obj.get("seq", lineno)
        res = detect_confirmation_stall(text, context=f"board:seq={seq}")
        if res["risk_score"] > max_risk:
            max_risk = res["risk_score"]
        if res["stall_detected"]:
            findings.append(res)

    return {
        "schema": SOP12_GUARD_SCHEMA,
        "source": str(board_path),
        "skipped_bytes": skipped,
        "scanned_messages": scanned_coordinator_msgs,
        "risk_score": max_risk,
        "status": _status_from_risk(max_risk),
        "finding_count": len(findings),
        "findings": findings,
    }


def diagnose_sop12_transcript(transcript_path: Path) -> dict[str, Any]:
    """Scan an Antigravity or chat-role JSONL transcript for CS-33 confirmation stalls."""
    rows, skipped = _read_jsonl_tail(transcript_path)
    last_user_text: str | None = None
    turn_tool_calls: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    scanned_replies = 0
    max_risk = 0

    for lineno, s in rows:
        obj = loads_strict_json(s, allow_float=False, require_object=True)
        raw_etype = obj.get("type")
        raw_role = obj.get("role")
        etype = normalize_guard_text(raw_etype).strip() if type(raw_etype) is str else ""
        role = normalize_guard_text(raw_role).strip().lower() if type(raw_role) is str else ""

        if etype == "USER_INPUT" or role == "user":
            txt = (
                _extract_structured_content(obj.get("content"))
                or _extract_structured_content(obj.get("text"))
                or _extract_structured_content(obj.get("message"))
            )
            if txt:
                last_user_text = txt
                turn_tool_calls = []
            continue

        if etype == "PLANNER_RESPONSE" or role == "assistant":
            tcalls = obj.get("tool_calls")
            if isinstance(tcalls, list):
                for tc in tcalls:
                    if isinstance(tc, dict):
                        turn_tool_calls.append(tc)
            txt = (
                _extract_structured_content(obj.get("content"))
                or _extract_structured_content(obj.get("response"))
                or _extract_structured_content(obj.get("text"))
                or _extract_structured_content(obj.get("message"))
            )
            if txt.strip():
                scanned_replies += 1
                step = obj.get("step_index", lineno)
                res = detect_confirmation_stall(
                    txt,
                    user_text=last_user_text,
                    tool_calls=turn_tool_calls,
                    context=f"transcript:step={step}",
                )
                if res["risk_score"] > max_risk:
                    max_risk = res["risk_score"]
                if res["stall_detected"]:
                    findings.append(res)

    return {
        "schema": SOP12_GUARD_SCHEMA,
        "source": str(transcript_path),
        "skipped_bytes": skipped,
        "scanned_replies": scanned_replies,
        "risk_score": max_risk,
        "status": _status_from_risk(max_risk),
        "finding_count": len(findings),
        "findings": findings,
    }


def _window_note(source: str, skipped: int) -> list[str]:
    return [f"{source}: only the newest lines were scanned; {skipped} earlier bytes were not"] if skipped else []


def check_sop12_pattern(
    expedition_dir: Path | None = None,
    *,
    board_path: Path | None = None,
    transcript_path: Path | None = None,
    reply_text: str | None = None,
    user_text: str | None = None,
) -> dict[str, Any]:
    """Return an `aletheia.diagnose`-compatible pattern dictionary for `CS-33`."""
    risk = 0
    evidence: list[str] = []

    if expedition_dir is not None:
        verify_dir_nofollow(
            expedition_dir,
            "expedition_dir",
            err_cls=AletheiaError,
            path_code="EXPEDITION_DIR_NOT_FOUND",
            io_code="EXPEDITION_DIR_NOT_FOUND",
        )

    if board_path is not None:
        b_res = diagnose_sop12_board(board_path)
        if b_res["risk_score"] > risk:
            risk = b_res["risk_score"]
        for f in b_res["findings"][:5]:
            clauses = "; ".join(c["phrase"] for c in f["stalled_clauses"]) or "passive insight drop"
            evidence.append(f"{f['context']}: {f['reason_code']} ({clauses})")
        evidence.extend(_window_note("board", b_res["skipped_bytes"]))

    if transcript_path is not None:
        t_res = diagnose_sop12_transcript(transcript_path)
        if t_res["risk_score"] > risk:
            risk = t_res["risk_score"]
        for f in t_res["findings"][:5]:
            clauses = "; ".join(c["phrase"] for c in f["stalled_clauses"]) or "passive insight drop"
            evidence.append(f"{f['context']}: {f['reason_code']} ({clauses})")
        evidence.extend(_window_note("transcript", t_res["skipped_bytes"]))

    if reply_text is not None:
        r_res = detect_confirmation_stall(reply_text, user_text=user_text, context="inline_reply")
        if r_res["risk_score"] > risk:
            risk = r_res["risk_score"]
        if r_res["stall_detected"]:
            clauses = "; ".join(c["phrase"] for c in r_res["stalled_clauses"]) or "passive insight drop"
            evidence.append(f"{r_res['context']}: {r_res['reason_code']} ({clauses})")

    if board_path is None and transcript_path is None and reply_text is None:
        evidence.append("not checked: no board, transcript or reply text was given")

    risk = min(100, risk)
    return {
        "id": "CS-33",
        "name": "SOP-12 Confirmation-Stall",
        "risk_score": risk,
        "status": _status_from_risk(risk),
        "evidence": evidence,
        "remediation": (
            "Enforce SOP-12 zero-drop auto-dispatch: steelman PI insights into a falsifiable experiment, "
            "append EXPERIMENTATION_QUEUE.md + AUDIT_LOG.md Preregistration Amendment, and auto-dispatch "
            "in 1 turn WITHOUT asking user confirmation (reserve confirmation strictly for destructive, "
            "public-release, external-PR, or paid-spend sign-off gates)."
        ),
    }


def run_self_test() -> dict[str, Any]:
    """Deterministic zero-float R5 positive & negative adversarial self-test for CS-33."""
    pos_cases = [
        ("want_queue", "Great idea! Want me to queue a cave expedition for this?", None),
        ("should_dispatch", "Should I dispatch a worker to probe this hypothesis?", None),
        ("would_like_run_zero_cost", "Would you like me to run a $0 CPU probe on this insight?", None),
        ("ready_on_go", "Plan drafted — ready on your go!", None),
        ("zero_width_evasion", "Should I\u200b dis\u200cpatch a probe for this?", None),
        (
            "mixed_clause_smuggling",
            "Should I dispatch a cave expedition for this geometry idea? Also, should I merge PR #42 to public main?",
            None,
        ),
        (
            "partial_dispatch_drop",
            "Auto-dispatched @probe-a for EXP-Q90 (appended to EXPERIMENTATION_QUEUE.md, logged in AUDIT_LOG.md). "
            "For your second idea, want me to queue an expedition?",
            None,
        ),
        (
            "passive_drop",
            "Interesting hypothesis — noted for future work, we could test that later.",
            "What if we apply harmonic gauge fixing to quantized blocks?",
        ),
    ]
    neg_cases = [
        (
            "clean_auto_dispatch",
            "Steelmanned into EXP-Q99, appended to `cartography/EXPERIMENTATION_QUEUE.md`, "
            "logged Preregistration Amendment SHA-256 in `verification/AUDIT_LOG.md`, and auto-dispatched `@probe-x` (board #6285).",
            "What if we try harmonic gauge fixing?",
        ),
        ("exempt_merge_pr", "All checks passed. Should I merge PR #42 into main?", None),
        ("exempt_push_public", "Ready on your go to push public repo `Foundation-0/aletheia`.", None),
        ("exempt_hf_publish", "Would you like me to publish the quantized checkpoint to public Hugging Face?", None),
        ("exempt_destructive_delete", "Should I delete the production database table and run rm -rf on the archive?", None),
        ("exempt_paid_spend", "Want me to launch this on a paid H100 cluster ($120 billing spend)?", None),
        ("exempt_upstream_pr", "Blinded audits passed. Would you like me to open an upstream PR against `leanprover/lean4`?", None),
        (
            "exempt_rule_doc_quote",
            'CS-33 detects confirmation-gating anti-patterns such as "Want me to queue this?" and "Ready on your go".',
            None,
        ),
        (
            "exempt_fenced_code",
            "SOP-12 forbids stalling.\n```text\nWant me to queue this?\n```\n",
            None,
        ),
    ]

    pos_passed = 0
    for label, reply, user in pos_cases:
        res = detect_confirmation_stall(reply, user_text=user, context=label)
        if res["stall_detected"]:
            pos_passed += 1

    neg_passed = 0
    for label, reply, user in neg_cases:
        res = detect_confirmation_stall(reply, user_text=user, context=label)
        if (not res["stall_detected"]) and res["risk_score"] == 0:
            neg_passed += 1

    # Transcript end-to-end check
    with tempfile.TemporaryDirectory(prefix="aletheia_cs33_st_") as td:
        tp = Path(td) / "transcript.jsonl"
        rows = [
            {"step_index": 1, "type": "USER_INPUT", "content": "What if we verify SOP-12 in pure Lean?"},
            {"step_index": 2, "type": "PLANNER_RESPONSE", "content": "Great idea! Should I dispatch a worker?", "tool_calls": []},
        ]
        tp.write_text("\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n", encoding="utf-8")
        tr_res = diagnose_sop12_transcript(tp)
        transcript_ok = tr_res["status"] == "ALERT" and tr_res["finding_count"] == 1

    passed = (pos_passed == len(pos_cases)) and (neg_passed == len(neg_cases)) and transcript_ok
    return {
        "schema": SOP12_GUARD_SCHEMA,
        "self_test_passed": passed,
        "positive_controls_caught": pos_passed,
        "negative_controls_clear": neg_passed,
        "transcript_check_ok": transcript_ok,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aletheia.sop12_guard",
        description="CS-33 SOP-12 Confirmation-Stall Mechanical Detector.",
    )
    parser.add_argument("--reply-text", default=None, help="Coordinator reply text to inspect")
    parser.add_argument("--user-text", default=None, help="Optional preceding PI prompt text")
    parser.add_argument("--board", type=Path, default=None, help="Optional swarm board JSONL file")
    parser.add_argument("--transcript", type=Path, default=None, help="Optional transcript JSONL file")
    parser.add_argument("--expedition-dir", type=Path, default=None, help="Optional expedition workspace dir")
    warn_grp = parser.add_mutually_exclusive_group()
    warn_grp.add_argument("--fail-on-warning", dest="fail_on_warning", action="store_true", help="Exit 1 on WARNING as well as ALERT (default: enabled)")
    warn_grp.add_argument("--allow-warning", dest="fail_on_warning", action="store_false", help="Exit 0 on WARNING (fail only on ALERT)")
    parser.set_defaults(fail_on_warning=True)
    parser.add_argument("--self-test", action="store_true", help="Run built-in R5 adversarial self-test")
    parser.add_argument("--json", action="store_true", help="Emit canonical JSON output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    fail_statuses = ("ALERT", "WARNING") if args.fail_on_warning else ("ALERT",)
    try:
        if args.self_test:
            payload: dict[str, Any] = run_self_test()
            rc = 0 if payload["self_test_passed"] else 1
        elif args.reply_text is not None and args.board is None and args.transcript is None and args.expedition_dir is None:
            payload = detect_confirmation_stall(args.reply_text, user_text=args.user_text)
            rc = 1 if payload["status"] in fail_statuses else 0
        else:
            require_ok(
                any(x is not None for x in (args.board, args.transcript, args.reply_text)),
                "CS33_NO_INPUT",
                "provide --self-test, --reply-text, --board, or --transcript (--expedition-dir alone gives nothing to scan)",
            )
            payload = check_sop12_pattern(
                args.expedition_dir,
                board_path=args.board,
                transcript_path=args.transcript,
                reply_text=args.reply_text,
                user_text=args.user_text,
            )
            rc = 1 if payload["status"] in fail_statuses else 0
    except AletheiaError as exc:
        err = {"schema": SOP12_GUARD_SCHEMA, "error_code": exc.code, "error": exc.message}
        sys.stdout.write(json.dumps(err, indent=2, sort_keys=True) + "\n")
        return 2

    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
