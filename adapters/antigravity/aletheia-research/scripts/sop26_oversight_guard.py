#!/usr/bin/env python3
"""
`scripts/sop26_oversight_guard.py`: Aletheia Research Plugin `SOP-26` / `CS-36`
PI Oversight Systemic-Fix + Two-Alternates Guard.

Mechanically enforces SOP-26 / CS-36 (formally verified in Pure-Init Lean 4.36.0 with
literal `[]` axioms in `studies/aletheia_sop26_formal/Sop26OversightGuard.lean`):
  1. `PreInvocation` user-oversight detector (coordinator role, wired fail-open into
     `hooks/context_hygiene_reset.py` and callable standalone via `--hook preinvocation`):
     - Inspects the latest user turn (deduplicated by `(turn_step, sha256(user_text))`
       so it emits `<= 1` directive per oversight turn — matching Lean theorem
       `sop26_hook_loop_safe_one_shot` 1-to-1).
     - Detects PI oversight / skimming / defect / missed-step / wasteful-behavior signals
       while excluding benign praise, status checks, technical questions, and fenced code
       blocks (`0` false positives on normal prompts).
     - Injects the crisp 2-line `[SOP-26 / CS-36 PI OVERSIGHT DETECTED]` directive.
  2. Resolution validator (`--validate-reply`):
     - Programmatically checks a reply/receipt for:
       (a) `root_cause_investigated`,
       (b) `systemic_fix_applied` & `applied_fix_verified` (Option A applied & verified;
           rejects symptom-only patching, matching `sop26_no_symptom_only_escape`),
       (c) `Option A`, `Option B`, `Option C` ALL present and pairwise distinct
           (rejects duplicate-option padding, matching `sop26_three_way_choice_cardinality`),
       (d) `ledger_logged` (`PI_IDEAS_LEDGER` / `KAIZEN_CHANGELOG` / `AUDIT_LOG`).
  3. CLI & `--selftest` / `--self-test`:
     - Deterministic R5 positive & negative controls across `-I -B`, `-I -O -B`, `-I -B -W error`.

Stdlib-only, zero bare asserts, zero home literals, fail-open on I/O errors.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unicodedata
from typing import Any

SCHEMA_VERSION = "aletheia.plugin.sop26_cs36_guard.v1"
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
_INLINE_CODE_RE = re.compile(r"`[^`\n]{1,200}`")
_BLOCKQUOTE_LINE_RE = re.compile(r"^\s*>.*$", re.MULTILINE)

DIRECTIVE_TEXT = (
    "[SOP-26 / CS-36 PI OVERSIGHT DETECTED] Formally verified protocol active: "
    "(1) investigate systemic root cause, (2) apply & verify Recommended Fix (Option A) cleanly, "
    "(3) present TWO distinct alternate options (Option B & Option C) in case PI wants to swap, "
    "and (4) log in PI_IDEAS_LEDGER/KAIZEN_CHANGELOG."
)

# High-precision PI oversight / skimming / systemic-defect signals.
_OVERSIGHT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "explicit_oversight_flag",
        re.compile(
            r"\b(?:highlight(?:s|ed|ing)?\s+(?:an?\s+|this\s+)?oversight|"
            r"(?:that|this)\s+(?:was|is|looks\s+like)\s+an?\s+oversight|"
            r"(?:caught|found|spotted|flag(?:ged|ging)?)\s+an?\s+oversight|"
            r"major\s+oversight|real\s+oversight|glaring\s+oversight|"
            r"missed\s+(?:this|that|an?)\s+oversight)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "skimmed_over_signal",
        re.compile(
            r"\b(?:skimm(?:ed|ing)\s+over|"
            r"(?:feel|feels|felt|seem|seems|seemed)\s+like\s+[^.\n]{0,60}\bskimm(?:ed|ing)\b|"
            r"(?:just|only|merely)\s+skimm(?:ed|ing)\b|"
            r"superficial(?:ly)?\s+skimm(?:ed|ing))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "missed_or_slipped_through",
        re.compile(
            r"\b(?:you\s+missed\b|we\s+missed\b|"
            r"slipped\s+through(?:\s+the\s+cracks)?|"
            r"fell\s+through\s+the\s+cracks|"
            r"forgot\s+to\s+(?:check|verify|update|include|run|audit|converge|log|fix|test))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "not_utilized_or_unchecked",
        re.compile(
            r"\b(?:wasn'?t\s+(?:actually\s+)?(?:utilized|utilised|used|checked|verified|converged)|"
            r"was\s+not\s+(?:actually\s+)?(?:utilized|utilised|used|checked|verified|converged)|"
            r"didn'?t\s+actually\s+(?:check|verify|run|test|read|audit|converge|use)|"
            r"did\s+not\s+actually\s+(?:check|verify|run|test|read|audit|converge|use)|"
            r"never\s+actually\s+(?:checked|verified|ran|tested|used|converged))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "wasteful_behavior_eliminate",
        re.compile(
            r"\b(?:pointless\s+and\s+wasteful|"
            r"eliminate\s+this\s+behavio(?:u)?r(?:\s+permanently)?|"
            r"stop\s+(?:doing\s+)?this\s+(?:wasteful|pointless)\s+(?:behavio(?:u)?r|theater|scrubbing)|"
            r"(?:should|needs?\s+to)\s+have\s+a\s+feature\s+(?:where|to|that))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "why_didnt_you_systemic",
        re.compile(
            r"\b(?:why\s+didn'?t\s+you\s+(?:check|verify|catch|fix|update|converge|run|audit|notice)|"
            r"why\s+did\s+you\s+(?:skip|ignore|drop|skim|omit|forget))\b",
            re.IGNORECASE,
        ),
    ),
)

# Negative exclusions: suppress benign status/praise/academic/third-party references.
_BENIGN_EXCLUSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:oversight\s+(?:board|committee|council|agency|panel|review\s+board|body))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:paper|article|benchmark|dataset|repo|author)\s+[^.\n]{0,40}\b(?:skimmed|oversight)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\A\s*(?:looks\s+great|great\s+job|good\s+job|nice\s+work|thanks|thank\s+you|"
        r"awesome|lgtm|approved|go\s+ahead|proceed|continue|status\s*\??|"
        r"what\s+is\s+the\s+status|how\s+many|please\s+proceed)\b[^!\n]{0,60}\Z",
        re.IGNORECASE,
    ),
)


def _normalize_text(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text).translate(_APOSTROPHE_TRANS)
    return "".join(ch for ch in cleaned if ch not in _HIDDEN_CODEPOINTS)


def _strip_non_prose(text: str) -> str:
    s = _FENCED_CODE_RE.sub(" ", text)
    s = _BLOCKQUOTE_LINE_RE.sub(" ", s)
    s = _INLINE_CODE_RE.sub(" ", s)
    return s


def detect_pi_oversight(user_text: str) -> dict[str, Any]:
    """Deterministically detect PI oversight / skimming / systemic-defect feedback."""
    if not isinstance(user_text, str) or not user_text.strip():
        return {
            "schema": SCHEMA_VERSION,
            "triggered": False,
            "matched_rules": [],
            "matched_phrases": [],
            "directive": "",
        }

    norm = _normalize_text(user_text)
    prose = _strip_non_prose(norm).strip()
    if not prose:
        return {
            "schema": SCHEMA_VERSION,
            "triggered": False,
            "matched_rules": [],
            "matched_phrases": [],
            "directive": "",
        }

    for excl in _BENIGN_EXCLUSION_PATTERNS:
        if excl.search(prose):
            # Only short-circuit if NO strong direct PI oversight rule matches outside the excluded phrase.
            prose_cleaned = excl.sub(" ", prose)
            prose = prose_cleaned

    matched_rules: list[str] = []
    matched_phrases: list[str] = []
    for rule_name, pat in _OVERSIGHT_PATTERNS:
        m = pat.search(prose)
        if m is not None:
            matched_rules.append(rule_name)
            matched_phrases.append(m.group(0).strip())

    triggered = len(matched_rules) > 0
    return {
        "schema": SCHEMA_VERSION,
        "triggered": triggered,
        "matched_rules": matched_rules,
        "matched_phrases": matched_phrases,
        "directive": DIRECTIVE_TEXT if triggered else "",
    }


# ---------------------------------------------------------------------------
# Resolution Validator (mirrors Sop26OversightGuard.lean 1-to-1)
# ---------------------------------------------------------------------------

_ROOT_CAUSE_RE = re.compile(
    r"(?:\broot\s+cause\b|\bsystemic\s+(?:cause|gap|root|failure|defect)\b|\binvestigat(?:ed|ion)\b)",
    re.IGNORECASE,
)
_SYMPTOM_ONLY_RE = re.compile(
    r"\b(?:symptom[- ]only\s+(?:patch|fix)|band[- ]?aid\s+only|manual\s+one[- ]off\s+only\s+without\s+systemic)\b",
    re.IGNORECASE,
)
_APPLIED_VERIFIED_RE = re.compile(
    r"(?:\b(?:applied|implemented|landed|wired|updated|fixed)\b[^.\n]{0,120}\b(?:verified|pass(?:ed)?|rc=0|selftest|leanchecker|tests?\s+pass)\b|"
    r"\b(?:verified|pass(?:ed)?|rc=0|leanchecker)\b[^.\n]{0,120}\b(?:option\s*a|recommended\s+fix|systemic\s+fix|applied)\b)",
    re.IGNORECASE,
)
_LEDGER_LOG_RE = re.compile(
    r"\b(?:PI_IDEAS_LEDGER|PI_INBOX|KAIZEN_CHANGELOG|AUDIT_LOG|LPI-\d+)\b",
    re.IGNORECASE,
)

_OPTION_HEADER_RE = re.compile(
    r"(?:^|\n)([ \t]*)(?:[-*][ \t]+)?(?:\*\*)?Option[ \t]+([ABC])\b"
    r"(?:[ \t]*\(([^)\n]{0,180})\))?"
    r"[ \t]*(?:\*\*[ \t]*[:\-—]|[:\-—][ \t]*(?:\*\*)?)[ \t]*([^\n]*)",
    re.IGNORECASE,
)


def _extract_options(text: str) -> dict[str, str]:
    """Extract Option A/B/C bodies, supporting both single-line and indented-block markdown."""
    options: dict[str, str] = {}
    matches = list(_OPTION_HEADER_RE.finditer(text))
    for idx, match in enumerate(matches):
        letter = match.group(2).upper()
        if letter in options:
            continue
        paren = (match.group(3) or "").strip()
        inline = (match.group(4) or "").strip()
        if inline:
            options[letter] = inline
            continue
        # Multi-line indented bullet block under an Option header (stop at next Option or dedented heading)
        block_start = match.end()
        block_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        base_indent = len(match.group(1))
        collected: list[str] = []
        for raw_line in text[block_start:block_end].splitlines():
            if not raw_line.strip():
                if collected:
                    break
                continue
            lead = len(raw_line) - len(raw_line.lstrip(" \t"))
            if lead > base_indent:
                collected.append(raw_line.strip())
            else:
                break
        body = " ".join(collected).strip() or paren
        if body:
            options[letter] = body
    return options


def _canonical_option_tokens(desc: str) -> tuple[str, frozenset[str]]:
    norm = re.sub(r"[^a-z0-9\s]+", " ", _normalize_text(desc).lower())
    words = [w for w in norm.split() if len(w) >= 3 and w not in {"the", "and", "for", "with", "that", "this", "option", "applied", "alternate", "recommended", "swap", "into", "from"}]
    return " ".join(words), frozenset(words)


def _options_are_distinct(desc_x: str, desc_y: str) -> bool:
    norm_x, toks_x = _canonical_option_tokens(desc_x)
    norm_y, toks_y = _canonical_option_tokens(desc_y)
    if not norm_x or not norm_y:
        return False
    if norm_x == norm_y:
        return False
    union = toks_x | toks_y
    if not union:
        return False
    # Exact integer Jaccard threshold: reject if >= 80% token overlap (5 * inter >= 4 * union)
    inter = len(toks_x & toks_y)
    return (5 * inter) < (4 * len(union))


def validate_sop26_resolution(text: str) -> dict[str, Any]:
    """Validate an oversight resolution reply/receipt against Sop26OversightGuard invariants."""
    norm = _normalize_text(text or "")
    violations: list[str] = []

    root_cause_ok = _ROOT_CAUSE_RE.search(norm) is not None
    if not root_cause_ok:
        violations.append("missing_root_cause_investigation")

    symptom_only = _SYMPTOM_ONLY_RE.search(norm) is not None
    applied_verified_ok = (not symptom_only) and (_APPLIED_VERIFIED_RE.search(norm) is not None)
    if symptom_only:
        violations.append("symptom_only_escape_rejected")
    elif not applied_verified_ok:
        violations.append("missing_verified_applied_fix")

    options = _extract_options(norm)

    for req_key in ("A", "B", "C"):
        if req_key not in options:
            violations.append(f"missing_option_{req_key}")

    distinct_pairs = {
        "AB": False,
        "AC": False,
        "BC": False,
    }
    distinct_count = 0
    if "A" in options and "B" in options and "C" in options:
        ab = _options_are_distinct(options["A"], options["B"])
        ac = _options_are_distinct(options["A"], options["C"])
        bc = _options_are_distinct(options["B"], options["C"])
        distinct_pairs = {"AB": ab, "AC": ac, "BC": bc}
        distinct_count = 1 + (1 if ab else 0) + (1 if (ac and bc) else 0)
        if not (ab and ac and bc):
            violations.append("duplicate_option_padding_rejected")
    else:
        distinct_count = len(options)

    ledger_ok = _LEDGER_LOG_RE.search(norm) is not None
    if not ledger_ok:
        violations.append("missing_ledger_logging")

    passed = len(violations) == 0 and distinct_count == 3
    return {
        "schema": SCHEMA_VERSION,
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "root_cause_investigated": root_cause_ok,
        "applied_fix_verified": applied_verified_ok,
        "ledger_logged": ledger_ok,
        "options_found": sorted(options.keys()),
        "distinct_pairs": distinct_pairs,
        "distinct_option_count": distinct_count,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# PreInvocation Hook Integration (fail-open + one-shot dedup)
# ---------------------------------------------------------------------------

def _safe_sid(raw: Any) -> str:
    s = str(raw or "").strip()
    if _SID_RE.fullmatch(s):
        return s
    return "h_" + hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()[:16]


def _state_dir() -> Path:
    custom = os.environ.get("ALETHEIA_SOP26_STATE_DIR", "").strip()
    if custom:
        return Path(custom)
    return Path.home() / ".cache" / "aletheia-sop26"


def _extract_latest_user_turn(payload: dict[str, Any]) -> tuple[int, str]:
    """Extract `(step_index, text)` for the latest user turn from payload or transcriptPath."""
    last_inp = payload.get("lastUserInput")
    if isinstance(last_inp, str) and last_inp.strip():
        step_hint = payload.get("stepIndex")
        step_val = step_hint if type(step_hint) is int else 0
        return step_val, last_inp.strip()

    tp = payload.get("transcriptPath")
    if not isinstance(tp, str) or not tp:
        return -1, ""
    try:
        t_stat = os.lstat(tp)
        if stat.S_ISLNK(t_stat.st_mode) or not stat.S_ISREG(t_stat.st_mode):
            return -1, ""
        size = t_stat.st_size
        offset = max(0, size - _FIRST_SCAN_TAIL_BYTES)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(tp, flags)
        latest_step = -1
        latest_txt = ""
        with os.fdopen(fd, "rb") as handle:
            handle.seek(offset)
            if offset > 0:
                handle.readline()
            while True:
                line = handle.readline()
                if not line or not line.endswith(b"\n"):
                    break
                if b'"USER_INPUT"' not in line:
                    continue
                try:
                    entry = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(entry, dict) and entry.get("type") == "USER_INPUT":
                    txt = entry.get("content")
                    step = entry.get("step_index")
                    if isinstance(txt, str) and txt.strip():
                        latest_txt = txt.strip()
                        latest_step = step if type(step) is int else latest_step + 1
        return latest_step, latest_txt
    except OSError:
        return -1, ""


def _turn_key(step_idx: int, user_text: str) -> str:
    digest = hashlib.sha256(_normalize_text(user_text).encode("utf-8", "replace")).hexdigest()[:16]
    return f"{step_idx}:{digest}"


def evaluate_preinvocation_for_reset(payload: dict[str, Any], st: dict[str, Any]) -> str:
    """In-process fail-open PreInvocation helper for `hooks/context_hygiene_reset.py`.

    Returns the 2-line SOP-26 directive at most once per oversight user turn (updating
    `st['sop26_last_turn_key']` inside the caller's atomic `StateTxn`), or `""`.
    """
    step_idx, user_text = _extract_latest_user_turn(payload)
    if not user_text:
        return ""
    key = _turn_key(step_idx, user_text)
    if st.get("sop26_last_turn_key") == key:
        return ""
    res = detect_pi_oversight(user_text)
    if not res["triggered"]:
        return ""
    st["sop26_last_turn_key"] = key
    return str(res["directive"])


def _load_standalone_state(path: Path) -> dict[str, Any]:
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(str(path), flags)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > 16384:
                return {}
            raw = os.read(fd, 16384).decode("utf-8", "replace")
        finally:
            os.close(fd)
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _save_standalone_state(path: Path, state: dict[str, Any]) -> None:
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


def handle_preinvocation(payload: dict[str, Any]) -> dict[str, Any]:
    """Standalone PreInvocation hook entrypoint (fail-open, one-shot per user turn)."""
    sid = _safe_sid(payload.get("conversationId"))
    st_path = _state_dir() / f"sop26_{sid}.json"
    st = _load_standalone_state(st_path)
    msg = evaluate_preinvocation_for_reset(payload, st)
    if not msg:
        return {}
    _save_standalone_state(st_path, st)
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}


# ---------------------------------------------------------------------------
# Deterministic R5 Self-Test (`--selftest` / `--self-test`)
# ---------------------------------------------------------------------------

def run_selftest() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def rec(cid: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "pass": bool(ok), "detail": detail})

    # T1: True positives (incl. exact Dec-08 PI messages)
    positives = (
        "i turn on data retention for everything, here too, as an accelerationist, so the scrubbing is pointless and wasteful. should eliminate this behaviour permanently.",
        "it feels like portals 539..548 were skimmed over instead of deeply converged",
        "aletheia should have a feature where if a user highlights an oversight the coordinator investigates and fixes it",
        "you missed the broken SHA256SUMS entry on .gitattributes and forgot to verify the GGUF header",
        "why didn't you check the disjoint KiDS-1000 control before publishing that README?",
        "that bug slipped through because the new guard wasn't utilized",
    )
    tp_ok = all(detect_pi_oversight(txt)["triggered"] for txt in positives)
    rec("C01_true_positives", tp_ok, f"checked={len(positives)}")

    # T2: True negatives (0 false positives on normal messages & code quotes)
    negatives = (
        "great job on cycle 12, please proceed with corpus sync",
        "status?",
        "how many active items are in EXPERIMENTATION_QUEUE.md right now?",
        "The ethics oversight committee approved protocol v2 in the cited paper.",
        "```text\nThis code block quotes: you missed an oversight and skimmed over it\n```",
        "Let's run the 3-seed Modal evaluation once tests finish.",
        "Can you summarize the Theta Cayley retraction results?",
    )
    tn_ok = all(not detect_pi_oversight(txt)["triggered"] for txt in negatives)
    rec("C02_true_negatives_zero_fp", tn_ok, f"checked={len(negatives)}")

    # T3: One-shot dedup loop safety (1st call triggers, 2nd/3rd silent, new turn triggers)
    st: dict[str, Any] = {}
    p1 = {"lastUserInput": "it feels like portals 539..548 were skimmed over", "stepIndex": 10}
    m1 = evaluate_preinvocation_for_reset(p1, st)
    m2 = evaluate_preinvocation_for_reset(p1, st)
    m3 = evaluate_preinvocation_for_reset(p1, st)
    p2 = {"lastUserInput": "you missed updating the crystal watermark too", "stepIndex": 12}
    m4 = evaluate_preinvocation_for_reset(p2, st)
    rec("C03_one_shot_dedup_loop_safe", bool(m1) and not m2 and not m3 and bool(m4), f"m1={bool(m1)} m2={bool(m2)} m4={bool(m4)}")

    # T4: Valid 3-option SOP-26 resolution PASS
    good_reply = (
        "Root cause investigated: portal batch closure lacked an automated convergence depth check.\n"
        "Option A (Applied & Verified): Built Lean Sop26OversightGuard + sop26_oversight_guard.py hook + K-11 check; verified 17/17 axioms & tests PASS.\n"
        "Option B (Alternate): Keep K-11 warning-only in epistemic_health_check without PreInvocation transcript scanning.\n"
        "Option C (Alternate): Enforce hard PreToolUse deny gate on frontier_portals.md edits until CONVERGENCE_WEAVES.md updates.\n"
        "Logged in PI_IDEAS_LEDGER.md (LPI-13) and KAIZEN_CHANGELOG.md."
    )
    v_good = validate_sop26_resolution(good_reply)
    rec("C04_valid_3_option_resolution_passes", v_good["passed"] and v_good["distinct_option_count"] == 3, f"status={v_good['status']}")

    # T5: R5 negative controls — symptom-only, duplicate option, missing Option C rejected
    bad_symptom = (
        "Root cause investigated: manual slip. Symptom-only patch applied.\n"
        "Option A: patched single file.\n"
        "Option B: rewrite pipeline with formal Lean invariants.\n"
        "Option C: add PreInvocation hook scanner.\n"
        "Logged in KAIZEN_CHANGELOG.md."
    )
    bad_dup = (
        "Root cause investigated: missing check.\n"
        "Option A: Built sop26_oversight_guard hook and verified tests PASS.\n"
        "Option B: Built sop26_oversight_guard hook and verified tests PASS.\n"
        "Option C: Disable hook entirely and rely on manual weekly audits.\n"
        "Logged in PI_IDEAS_LEDGER.md."
    )
    bad_missing_c = (
        "Root cause investigated: missing check.\n"
        "Option A: Built sop26_oversight_guard hook and verified tests PASS.\n"
        "Option B: Disable hook and rely on manual weekly audits.\n"
        "Logged in PI_IDEAS_LEDGER.md."
    )
    v_sym = validate_sop26_resolution(bad_symptom)
    v_dup = validate_sop26_resolution(bad_dup)
    v_mc = validate_sop26_resolution(bad_missing_c)
    neg_ok = (
        (not v_sym["passed"]) and "symptom_only_escape_rejected" in v_sym["violations"]
        and (not v_dup["passed"]) and "duplicate_option_padding_rejected" in v_dup["violations"]
        and (not v_mc["passed"]) and "missing_option_C" in v_mc["violations"]
    )
    rec("C05_negative_controls_rejected", neg_ok, f"sym={v_sym['violations']} dup={v_dup['violations']} mc={v_mc['violations']}")

    # T6: Standalone PreInvocation hook with isolated temp state dir
    with tempfile.TemporaryDirectory(prefix="sop26_st_") as td:
        old_env = os.environ.get("ALETHEIA_SOP26_STATE_DIR")
        os.environ["ALETHEIA_SOP26_STATE_DIR"] = td
        try:
            out1 = handle_preinvocation({"conversationId": "selftest-cid", "lastUserInput": "this feels skimmed over", "stepIndex": 5})
            out2 = handle_preinvocation({"conversationId": "selftest-cid", "lastUserInput": "this feels skimmed over", "stepIndex": 5})
        finally:
            if old_env is None:
                os.environ.pop("ALETHEIA_SOP26_STATE_DIR", None)
            else:
                os.environ["ALETHEIA_SOP26_STATE_DIR"] = old_env
        rec("C06_standalone_preinvocation_one_shot", bool(out1.get("injectSteps")) and out2 == {}, f"first={bool(out1)} second={out2}")

    passed = sum(1 for c in checks if c["pass"])
    all_ok = passed == len(checks)
    return {
        "schema": SCHEMA_VERSION,
        "verdict": "PASS" if all_ok else "FAIL",
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SOP-26 / CS-36 PI Oversight Guard & Reply Validator.")
    ap.add_argument("--hook", choices=("preinvocation",), help="Run as stdin->stdout JSON PreInvocation hook.")
    ap.add_argument("--detect-text", help="Run PI oversight detector on literal string.")
    ap.add_argument("--validate-reply", help="Validate a reply file path (or literal text if path does not exist).")
    ap.add_argument("--selftest", "--self-test", dest="selftest", action="store_true", help="Run deterministic R5 selftests.")
    ap.add_argument("--json", action="store_true", help="Emit JSON output.")
    ns = ap.parse_args(argv)

    if ns.selftest:
        res = run_selftest()
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res["verdict"] == "PASS" else 1

    if ns.detect_text is not None:
        res = detect_pi_oversight(ns.detect_text)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0

    if ns.validate_reply is not None:
        p = Path(ns.validate_reply)
        body = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ns.validate_reply
        res = validate_sop26_resolution(body)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res["passed"] else 1

    if ns.hook == "preinvocation":
        try:
            raw = sys.stdin.read(1_048_576)
            payload = json.loads(raw) if raw.strip() else {}
            if not isinstance(payload, dict):
                payload = {}
            out = handle_preinvocation(payload)
        except BaseException:
            out = {}
        sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
        sys.stdout.flush()
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
