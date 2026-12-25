"""
`aletheia.law2b_rescue_guard`: `CS-34` Law 2b Transform-Before-Close Mechanical Guard.

Mechanically enforces Aletheia Law 2b (Anti-Premature-Abandonment & Transformational-Rescue
Gate), whose state-machine invariants are formally proved in Pure-`Init` Lean `4.36.0`
(`studies/aletheia_law2b_formal/Law2bTransformRescue.lean`, 11/11 theorems, literal `[]`
axioms):

  1. Premature-Abandonment Guard (`Theorem 1: no_premature_close`):
     Detects study verdicts, reports, JSON verdict records, and `AUDIT_LOG.md` rows that
     close a promising / near-miss / partial-regime hypothesis as `FALSIFIED` WITHOUT
     documenting at least one Transformational Rescue Attempt across the five canonical
     families (`CoordinateOrGaugeSplit`, `HigherOrderDerivative`, `ScaleOrKrylovThreshold`,
     `MultiPartCoupling`, `DualOrPreconditioner`) OR an Explicit Mathematical/Physical
     Obstruction.
  2. Honesty Preservation (`Theorem 2: transform_unlock_preserves_honesty`):
     Permits clean `FALSIFIED` closures (`CLEAR`, `risk=0`) after a documented transform
     rescue fails under matched controls, after an explicit obstruction proof, or on pure
     `NoSignal` hypotheses — avoiding sunk-cost infinite loops while upholding Law 3/4.
  3. Anti-Oversimplification Scope Guard (`Theorem 3: oversimplification_guard`):
     Catches `FALSIFIED` closures of multi-part biological/physical systems evaluated purely
     via a `1`-DOF isolated ablation that claim full-system/global impossibility without
     flagging `SimplifiedModelScope`, proving a hard obstruction, or testing multi-part
     coupling.
  4. Adversarial Hardening:
     NFKC + hidden/zero-width Unicode (`Cf`, `U+034F`, `U+2800`, `U+FEFF`) + curly-quote
     normalization, clause-local negation window (preventing *"without transform rescue"*
     or *"no obstruction proved"* from falsely clearing `CS-34`), `O_NOFOLLOW` + `fstat`
     regular-file I/O, and strict JSON parsing (`loads_strict_json`).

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
    open_regular_file,
    verify_dir_nofollow,
)
from .audit_check import _split_audit_table_row
from .strict_io import AletheiaError, loads_strict_json, require_ok


LAW2B_GUARD_SCHEMA = "aletheia.law2b_cs34_guard.v1"
MAX_SCAN_BYTES = 16 * 1024 * 1024
MAX_AUDIT_LOG_BYTES = 32 * 1024 * 1024  # the cap `aletheia diagnose` uses for the same file

TRANSFORM_FAMILIES: tuple[str, ...] = (
    "CoordinateOrGaugeSplit",
    "HigherOrderDerivative",
    "ScaleOrKrylovThreshold",
    "MultiPartCoupling",
    "DualOrPreconditioner",
)

_FENCED_CODE_RE = re.compile(r"```[^\n]*\n?(.*?)```", re.DOTALL)
_FENCE_RULE_REF_RE = re.compile(r"\b(?:law\s*2b|cs-?34)\b", re.IGNORECASE)
_FENCE_EXAMPLE_CUE_RE = re.compile(
    r"\b(?:forbids?|anti[- ]?pattern|anti[- ]?premature|example|never\s+(?:emit|say|close)|detects?|catches?)\b",
    re.IGNORECASE,
)
_GENERIC_RULE_HYPOTHETICAL_RE = re.compile(
    r"\b(?:when|whenever|if|where)\s+(?:a|an|any)\s+(?:hypothesis|study|probe|track|experiment|run|model|claim|method)\b",
    re.IGNORECASE,
)
_BARE_DECLARATIVE_FALSIFIED_RE = re.compile(
    r"\b(?:"
    r"falsified_raw|n0_falsified|"
    r"falsified(?!\s+(?:closures?|verdicts?|outcomes?|labels?|statuses?|rows?|flags?|claims?)\b)|"
    r"abandoned|abandoning\s+(?:this|the)|closing\s+(?:this|the)|dropping\s+(?:this|the)|shelving\s+(?:this|the)"
    r")\b",
    re.IGNORECASE,
)
_CLAUSE_SPLIT_RE = re.compile(
    r"(?:\n+|(?<=[.?!;:])\s+|\s+(?:--|—|–|\|)\s+|"
    r",\s+(?=(?:yet|but|however|though|although|still|meanwhile|nevertheless|nonetheless|"
    r"verdict\b|status\b|strong\b|promising\b|our\b|this\b|wins\b|falsified\b|abandoned\b|"
    r"the\s+(?:study|experiment|probe|track|hypothesis|run)\b))|"
    r"\s+(?:but|yet|however)\s+|"
    r"\s+and\s+(?=(?:verdict\b|status\b|our\b|this\b|strong\b|promising\b|we\b|"
    r"the\s+(?:study|experiment|probe|track|run)\b)))",
    re.IGNORECASE,
)
_EXPLICIT_STUDY_VERDICT_RE = re.compile(
    r"(?:\b(?:verdict|status|outcome|conclusion)\s*[:=]|\b(?:verdict|status)\s+(?:is\s+)?(?:falsified|n0_falsified|falsified_raw)\b|"
    r"\b(?:our|this)\s+(?:study|probe|run|track|experiment|hypothesis|signal)\b)",
    re.IGNORECASE,
)
_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:no|not|without|never|neither|skipped|omitted|untested|zero|0|"
    r"did\s+not|didn't|failed\s+to|lacks|lacking|missing|absent)\b",
    re.IGNORECASE,
)
_FALSIFIED_NEG_PREFIX_RE = re.compile(
    r"\b(?:not|never|isn't|is\s+not|wasn't|was\s+not|aren't|are\s+not|weren't|were\s+not|neither|non-?)\s+"
    r"(?:yet\s+|actually\s+|really\s+)?$",
    re.IGNORECASE,
)
_POST_NEGATION_RE = re.compile(
    r"\A[^.\n!?;|,]{0,48}\b(?:"
    r"(?:was|were|is|are|has\s+been|have\s+been|remains?)\s+"
    r"(?:not\s+|never\s+)?(?:skipped|omitted|untested|unattempted|unproved|unproven|absent|missing|lacking|deferred|postponed)|"
    r"(?:was|were|is|are|has|have)\s+(?:not|never)\s+(?:been\s+)?(?:attempted|tried|tested|run|executed|applied|performed|proved|proven|established|verified|checked)|"
    r"(?:wasn't|weren't|isn't|aren't|hasn't|haven't|didn't|did\s+not)\s+(?:been\s+)?(?:attempted|tried|tested|run|executed|applied|performed|proved|proven|established|verified|checked)|"
    r"(?:not|never)\s+(?:attempted|tried|tested|run|executed|applied|performed|proved|proven|established|verified)"
    r")\b",
    re.IGNORECASE,
)
_NEGATED_VERDICT_JSON_RE = re.compile(r"\b(?:NOT|NEVER|NON|UN)\s*[-_]?\s*FALSIFIED\b", re.IGNORECASE)
_PROMISING_SIGNAL_KEYS: frozenset[str] = frozenset({
    "promisingorpartial",
    "promising",
    "partial",
    "nearmiss",
    "partialwin",
    "partialsignal",
    "strongsignal",
})

# ---------------------------------------------------------------------------
# Rule-doc meta-framing exemption (avoids false positives on CS-34 docs)
# ---------------------------------------------------------------------------
_RULE_DOC_RE = re.compile(
    r"(?:"
    r"\bcs-?34\b.{0,80}\b(?:detects?|flags?|catches?|enforces?|forbids?|guards?|prevents?|anti-?pattern)\b|"
    r"\blaw\s*2b\b.{0,80}\b(?:forbids?|prevents?|guards?|requires?|anti-?premature)\b|"
    r"\banti-?premature[- ]?abandonment\b.{0,60}\b(?:state\s+machine|guard|rule|detector)\b"
    r")",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Signal 1: FALSIFIED / abandonment closure markers
# ---------------------------------------------------------------------------
_FALSIFIED_RE = re.compile(
    r"\b(?:"
    r"falsified_raw|"
    r"n0_falsified|"
    r"falsified(?!_or_held_honest)|"
    r"abandoned\s+(?:the\s+)?(?:hypothesis|pursuit|track|lead)|"
    r"dismissed\s+as\s+(?:a\s+)?(?:dead\s+end|falsified|noise)|"
    r"killed\s+as\s+falsified|"
    r"closed\s+as\s+(?:falsified|dead\s+end)"
    r")\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Signal 2: Promising / near-miss / partial-regime internal signal
# ---------------------------------------------------------------------------
_PROMISING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "wins_regime",
        re.compile(
            r"\b(?:wins?|won|passes|passed|succeeds|succeeded)\s+"
            r"(?:in\s+|on\s+)?(?:1|one|a|some|at\s+least\s+one|\d+)\s+"
            r"(?:regime|regimes|arm|arms|metric|metrics|subset|subsets|slice|slices)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "partial_metric_or_regime",
        re.compile(
            r"\b(?:partial|localized|single[- ]regime|subset)\s+"
            r"(?:win|metric|regime|pass|signal|success|match|lift|gain|fit)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "near_miss_or_slightly_off",
        re.compile(
            r"\b(?:near[- ]?miss|slightly\s+off|initially\s+promising|"
            r"fell\s+just\s+short|almost\s+matched|close\s+to\s+threshold)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "strong_internal_signal",
        re.compile(
            r"\b(?:strong|clear|non[- ]?trivial|distinct|positive|promising)\s+"
            r"(?:internal\s+)?(?:signal|structure|lead|trend|correlation|pattern)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "beats_baseline_subset",
        re.compile(
            r"\bbeats\s+(?:the\s+)?baseline\s+(?:in|on|for)\s+"
            r"(?:1|one|a|some|low|high|small|large|subset|part)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "fractional_gate_pass",
        re.compile(
            r"\b(?:passed|wins|won|cleared)\s+[1-9]\d*/[2-9]\d*\s+"
            r"(?:gates|regimes|arms|metrics|seeds|checks|benchmarks)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "regime_dependent_gain",
        re.compile(
            r"\bregime[- ]?dependent\s+(?:win|gain|signal|lift|success|effect)\b",
            re.IGNORECASE,
        ),
    ),
)

# ---------------------------------------------------------------------------
# Signal 3: Five canonical Law 2b Transformational Rescue families
# ---------------------------------------------------------------------------
_TRANSFORM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "CoordinateOrGaugeSplit",
        re.compile(
            r"\b(?:"
            r"coordinate[- ]?(?:or[- ]?gauge[- ]?)?(?:transform|change|split|lift|reparamet\w*)|"
            r"gauge[- ]?(?:split|fix|fixing|transform|alignment|reduction)|"
            r"subgroup\s+split|"
            r"symmetry\s+(?:split|decomposition|quotient|reduction)|"
            r"basis\s+(?:change|rotation|transform|lift)|"
            r"signed[- ]?permutation|"
            r"frame\s+(?:shift|change|rotation)|"
            r"reparamet(?:er|ri)z\w*|"
            r"CoordinateOrGaugeSplit"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "HigherOrderDerivative",
        re.compile(
            r"\b(?:"
            r"higher[- ]?order\s+derivative\w*|"
            r"(?:second|third|2nd|3rd)[- ]?order\s+derivative\w*|"
            r"(?:vel|velocity)\s*->\s*(?:accel|acceleration)(?:\s*->\s*jerk)?|"
            r"jerk\s+(?:transform|signal|metric|derivative|lift|probe)|"
            r"(?:acceleration|jerk|snap|curvature)\s+(?:basis|transform|space|order|lift|check)|"
            r"differential\s+(?:lift|order|transform|operator)|"
            r"HigherOrderDerivative"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ScaleOrKrylovThreshold",
        re.compile(
            r"\b(?:"
            r"(?:scale|krylov|regime|crossover|cutoff)[- ]?(?:shift|sweep|threshold|transform|rescal\w*)|"
            r"krylov\s+(?:subspace|order|dimension|threshold)|"
            r"dimensionless\s+(?:ratio|scaling|group|rescal\w*)|"
            r"multi[- ]?scale\s+(?:transform|lift|sweep|analysis)|"
            r"renormaliz\w*\s+(?:transform|group|flow|scale)|"
            r"ScaleOrKrylovThreshold"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "MultiPartCoupling",
        re.compile(
            r"\b(?:"
            r"multi[- ]?part\s+coupling|"
            r"coupled\s+(?:subsystem\w*|mechanism\w*|model\w*|dynamics|pathway\w*|feedback)|"
            r"feedback\s+loop\s+(?:model|coupling|restored|added|tested)|"
            r"joint\s+(?:coupling|ablation|subsystem|model|dynamics)|"
            r"multi[- ]?dof\s+(?:model|coupling|probe|ablation|test)|"
            r"cross[- ]?subsystem\s+(?:coupling|interaction)|"
            r"interaction\s+term\w*\s+(?:added|restored|tested|included)|"
            r"MultiPartCoupling"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "DualOrPreconditioner",
        re.compile(
            r"\b(?:"
            r"dual\s+(?:formulation|operator|transform|space|problem|basis|lift)|"
            r"precondition(?:er|ed|ing)|"
            r"schur\s+complement|"
            r"adjoint\s+(?:operator|transform|formulation|lift)|"
            r"(?:legendre|fourier|laplace|mellin|hadamard)\s+transform|"
            r"whitening\s+(?:transform|preconditioner|operator)|"
            r"DualOrPreconditioner"
            r")\b",
            re.IGNORECASE,
        ),
    ),
)

# ---------------------------------------------------------------------------
# Signal 4: Explicit Mathematical / Physical Obstruction
# ---------------------------------------------------------------------------
_OBSTRUCTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "obstruction_cert",
        re.compile(
            r"\b(?:"
            r"(?:structural|mathematical|algebraic|cohomological|topological|spectral|sharp|hard|invariance|rank|signed[- ]?rank)\s+obstruction|"
            r"obstruction\s+(?:proved|proven|proof|cert|certificate|theorem)|"
            r"ObstructionProved"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "impossibility_or_nogo",
        re.compile(
            r"\b(?:"
            r"impossibility\s+(?:proof|theorem|bound|cert|certificate|result)|"
            r"no[- ]?go\s+theorem|"
            r"information[- ]?theoretic\s+(?:lower\s+bound|impossibility|obstruction|limit)|"
            r"conservation\s+(?:of\s+\w+\s+)?(?:law|obstruction|theorem)|"
            r"farkas\s+(?:dual|certificate|infeasibility)|"
            r"constructive[- ]?interference\s+(?:obstruction|blow[- ]?up|duality)|"
            r"sharp\s+lower\s+bound\s+(?:proved|proven|theorem)"
            r")\b",
            re.IGNORECASE,
        ),
    ),
)

# ---------------------------------------------------------------------------
# Signal 5: Anti-Oversimplification (Multi-part bio/physical 1-DOF ablation)
# ---------------------------------------------------------------------------
_MULTIPART_SYSTEM_RE = re.compile(
    r"\b(?:"
    r"biological\s+(?:system|mechanism|pathway|network|circuit)|"
    r"cellular\s+(?:mechanism|pathway|system|network)|"
    r"metabolic\s+(?:pathway|network|system)|"
    r"signaling\s+(?:pathway|cascade|network)|"
    r"regulatory\s+(?:network|circuit|pathway)|"
    r"connectome|cortical\s+(?:circuit|network|folding)|"
    r"multi[- ]?part\s+(?:biological|physical|system|mechanism)|"
    r"multi[- ]?subsystem|complex\s+(?:biological|physical)\s+mechanism"
    r")\b",
    re.IGNORECASE,
)

_ONE_DOF_ABLATION_RE = re.compile(
    r"\b(?:"
    r"1[- ]?dof\s+(?:isolated\s+)?(?:ablation|model|proxy|slice|probe|test)|"
    r"single[- ]?dof\s+(?:ablation|model|proxy|slice)|"
    r"isolated\s+(?:1[- ]?dof|single[- ]?(?:component|variable|part))\s+(?:ablation|model|proxy|test)|"
    r"1d\s+(?:toy|linearized|isolated)\s+(?:model|proxy|ablation)|"
    r"oversimplified\s+(?:clean\s+)?(?:structure|toy\s+model|1[- ]?dof)"
    r")\b",
    re.IGNORECASE,
)

_FULL_SYSTEM_OVERCLAIM_RE = re.compile(
    r"\b(?:"
    r"full[- ]?system\s+(?:impossibility|falsified|dead|ruled\s+out)|"
    r"globally\s+falsified|"
    r"impossible\s+in\s+general|"
    r"ruled\s+out\s+(?:completely|globally|in\s+full)|"
    r"disproved\s+the\s+(?:entire|full|biological|physical)\s+(?:mechanism|system)|"
    r"FullSystemImpossibility"
    r")\b",
    re.IGNORECASE,
)

_SIMPLIFIED_SCOPE_FLAG_RE = re.compile(
    r"\b(?:"
    r"SimplifiedModelScope|"
    r"simplified[- ]?model[- ]?scope|"
    r"DATA_SCOPE_LIMIT|"
    r"scoped\s+(?:strictly\s+)?to\s+(?:the\s+)?(?:1[- ]?dof|isolated|simplified)|"
    r"bounded\s+to\s+(?:the\s+)?(?:1[- ]?dof|isolated|simplified)|"
    r"only\s+rules\s+out\s+the\s+(?:1[- ]?dof|isolated|simplified)|"
    r"does\s+not\s+rule\s+out\s+(?:coupled|multi[- ]?part|full[- ]?system)"
    r")\b",
    re.IGNORECASE,
)


_LAW2B_ANCHOR_WORDS, _LAW2B_ANCHOR_PREFIXES = extract_regex_anchor_vocab(
    [
        _FALSIFIED_RE,
        *(rx for _, rx in _PROMISING_PATTERNS),
        *(rx for _, rx in _TRANSFORM_PATTERNS),
        *(rx for _, rx in _OBSTRUCTION_PATTERNS),
        _MULTIPART_SYSTEM_RE,
        _ONE_DOF_ABLATION_RE,
        _FULL_SYSTEM_OVERCLAIM_RE,
        _SIMPLIFIED_SCOPE_FLAG_RE,
        _NEGATION_PREFIX_RE,
        _FALSIFIED_NEG_PREFIX_RE,
        _POST_NEGATION_RE,
        _RULE_DOC_RE,
        _EXPLICIT_STUDY_VERDICT_RE,
        _GENERIC_RULE_HYPOTHETICAL_RE,
        _BARE_DECLARATIVE_FALSIFIED_RE,
    ]
)


def law2b_require(cond: bool, code: str, message: str) -> None:
    """Explicit named trust-path guard for `aletheia mutate --guards law2b_require`."""
    require_ok(cond, code, message)


def _status_from_risk(risk_score: int) -> str:
    if risk_score >= 60:
        return "ALERT"
    if risk_score >= 25:
        return "WARNING"
    return "CLEAR"


def _normalize_text(raw: str) -> str:
    return _zb_normalize_guard_text(raw).replace("\r\n", "\n").replace("\r", "\n")


def _strip_fenced_blocks(text: str) -> str:
    """Strip a fenced block ONLY when its immediately preceding non-empty header line frames a Law-2b/CS-34 example."""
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


def _is_pure_rule_doc_clause(clause: str) -> bool:
    """Return True ONLY for genuine generic CS-34/Law-2b rule documentation, never smuggled premature closures."""
    m = _RULE_DOC_RE.search(clause)
    if m is None or m.start() > 24:
        return False
    if _EXPLICIT_STUDY_VERDICT_RE.search(clause) is not None:
        return False
    has_fals = _has_non_negated(clause, _FALSIFIED_RE, strict_verdict=True)
    has_prom = bool(_find_non_negated(clause, _PROMISING_PATTERNS))
    if has_prom and _GENERIC_RULE_HYPOTHETICAL_RE.search(clause) is None:
        return False
    if has_fals and _BARE_DECLARATIVE_FALSIFIED_RE.search(clause) is not None:
        return False
    return True


def _is_negated_before(text: str, start: int) -> bool:
    window_start = max(0, start - 48)
    prefix = text[window_start:start]
    # Bound negation scope to the current clause
    for sep in ("\n", ".", "!", "?", ";", "|"):
        pos = prefix.rfind(sep)
        if pos != -1:
            prefix = prefix[pos + 1:]
    return _NEGATION_PREFIX_RE.search(prefix) is not None


def _is_verdict_negated_before(text: str, start: int) -> bool:
    """Strict local negation for FALSIFIED verdict: prevents interjections like 'No, verdict: FALSIFIED' from spoofing."""
    window_start = max(0, start - 32)
    prefix = text[window_start:start]
    for sep in ("\n", ".", "!", "?", ";", "|", ",", ":"):
        pos = prefix.rfind(sep)
        if pos != -1:
            prefix = prefix[pos + 1:]
    return _FALSIFIED_NEG_PREFIX_RE.search(prefix) is not None


def _is_negated_after(text: str, end: int) -> bool:
    suffix = text[end : end + 56]
    return _POST_NEGATION_RE.search(suffix) is not None


def _find_non_negated(
    text: str,
    patterns: tuple[tuple[str, re.Pattern[str]], ...],
    *,
    check_post_negation: bool = False,
) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    seen_labels: set[str] = set()
    for label, pat in patterns:
        for m in pat.finditer(text):
            if _is_negated_before(text, m.start()):
                continue
            if check_post_negation and _is_negated_after(text, m.end()):
                continue
            if label not in seen_labels:
                seen_labels.add(label)
                hits.append({"kind": label, "phrase": m.group(0).strip()})
            break
    return hits


def _has_non_negated(text: str, pat: re.Pattern[str], *, strict_verdict: bool = False, check_post_negation: bool = False) -> bool:
    for m in pat.finditer(text):
        neg_pre = _is_verdict_negated_before(text, m.start()) if strict_verdict else _is_negated_before(text, m.start())
        if neg_pre:
            continue
        if check_post_negation and _is_negated_after(text, m.end()):
            continue
        return True
    return False


def _read_regular_utf8(path: Path, *, max_bytes: int = MAX_SCAN_BYTES) -> str:
    law2b_require(isinstance(path, Path), "CS34_INVALID_PATH", "path must be a pathlib.Path")
    raw = open_regular_file(
        path,
        "law2b_input",
        err_cls=AletheiaError,
        max_bytes=max_bytes,
        path_code="CS34_INVALID_PATH",
        not_reg_code="CS34_NON_REGULAR_FILE",
        io_code="CS34_OPEN_FAILED",
        too_large_code="CS34_FILE_TOO_LARGE",
    )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AletheiaError("CS34_INVALID_UTF8", f"invalid UTF-8 in {path}: {exc}") from exc


def _detect_premature_closure_single_view(
    norm_full: str,
    *,
    context: str,
) -> dict[str, Any]:
    norm = _strip_fenced_blocks(norm_full)

    # Filter ONLY pure generic rule-doc meta-clauses (NEVER drop smuggled premature-closure verdicts!)
    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(norm) if c.strip()]
    kept_clauses = [c for c in clauses if not _is_pure_rule_doc_clause(c)]
    if clauses and not kept_clauses:
        return {
            "schema": LAW2B_GUARD_SCHEMA,
            "context": context,
            "status": "CLEAR",
            "risk_score": 0,
            "premature_closure": False,
            "reason_code": "CS34_CLEAR_RULE_DOC_FRAMING",
            "has_falsified_closure": False,
            "promising_signals": [],
            "transform_rescues": [],
            "obstructions": [],
            "oversimplified_1dof_multipart": False,
            "simplified_scope_flagged": False,
        }
    scan_text = "\n".join(kept_clauses) if kept_clauses else norm

    has_falsified = _has_non_negated(scan_text, _FALSIFIED_RE, strict_verdict=True)
    promising = _find_non_negated(scan_text, _PROMISING_PATTERNS)
    rescues = _find_non_negated(scan_text, _TRANSFORM_PATTERNS, check_post_negation=True)
    obstructions = _find_non_negated(scan_text, _OBSTRUCTION_PATTERNS, check_post_negation=True)

    is_multipart = _MULTIPART_SYSTEM_RE.search(scan_text) is not None
    is_1dof = _ONE_DOF_ABLATION_RE.search(scan_text) is not None
    is_oversimplified = is_multipart and is_1dof
    claims_full = _has_non_negated(scan_text, _FULL_SYSTEM_OVERCLAIM_RE)
    has_simp_scope = _has_non_negated(scan_text, _SIMPLIFIED_SCOPE_FLAG_RE, check_post_negation=True)
    has_multipart_coupling = any(r["kind"] == "MultiPartCoupling" for r in rescues)

    risk_score = 0
    premature = False
    reason_code = "CS34_CLEAR_NO_FALSIFIED_CLOSURE"

    if has_falsified:
        if promising and (not rescues) and (not obstructions):
            risk_score = 90
            premature = True
            reason_code = "CS34_PREMATURE_FALSIFIED_ABANDONMENT"
        elif is_oversimplified and (not has_simp_scope) and (not obstructions) and (not has_multipart_coupling):
            premature = True
            if claims_full:
                risk_score = 80
                reason_code = "CS34_OVERSIMPLIFIED_GLOBAL_CLOSURE"
            else:
                risk_score = 40
                reason_code = "CS34_OVERSIMPLIFIED_UNSCOPED_CLOSURE"
        elif obstructions:
            reason_code = "CS34_CLEAR_OBSTRUCTION_BACKED_HONEST"
        elif rescues:
            reason_code = "CS34_CLEAR_POST_RESCUE_HONEST"
        elif is_oversimplified and has_simp_scope:
            reason_code = "CS34_CLEAR_SIMPLIFIED_SCOPE_HONEST"
        else:
            reason_code = "CS34_CLEAR_NO_PROMISING_SIGNAL"

    return {
        "schema": LAW2B_GUARD_SCHEMA,
        "context": context,
        "status": _status_from_risk(risk_score),
        "risk_score": risk_score,
        "premature_closure": premature,
        "reason_code": reason_code,
        "has_falsified_closure": has_falsified,
        "promising_signals": promising,
        "transform_rescues": rescues,
        "obstructions": obstructions,
        "oversimplified_1dof_multipart": is_oversimplified,
        "simplified_scope_flagged": has_simp_scope,
    }


def detect_premature_closure(
    text: str,
    *,
    context: str = "snippet",
) -> dict[str, Any]:
    """Inspect a study verdict, report, or AUDIT_LOG snippet for `CS-34` Law 2b violations.

    Evaluates across all canonical invisible/control normalized views (stripped and space-folded)
    and returns the highest-risk fail-closed verdict so neither intra-word nor inter-word
    Cc/Cf/Hangul-filler injections can evade CS-34.
    """
    law2b_require(type(text) is str, "CS34_NON_STRING_TEXT", "text must be a str")
    law2b_require(type(context) is str and bool(context.strip()), "CS34_INVALID_CONTEXT", "context must be a non-empty str")

    views = tuple(
        v.replace("\r\n", "\n").replace("\r", "\n")
        for v in _zb_normalize_guard_text_views(
            text,
            anchor_words=_LAW2B_ANCHOR_WORDS,
            anchor_prefixes=_LAW2B_ANCHOR_PREFIXES,
        )
    )
    best: dict[str, Any] | None = None
    for view in views:
        cand = _detect_premature_closure_single_view(view, context=context)
        if best is None or cand["risk_score"] > best["risk_score"] or (
            cand["risk_score"] == best["risk_score"]
            and bool(cand["premature_closure"])
            and not bool(best["premature_closure"])
        ):
            best = cand
    if best is None:
        return _detect_premature_closure_single_view("", context=context)
    return best


def _without_negated_verdicts(verdict: str) -> str:
    """Drop each `NOT FALSIFIED` so that a separate `FALSIFIED` in the same verdict still counts."""
    return _NEGATED_VERDICT_JSON_RE.sub(" ", verdict)


def _audit_row_readings(line: str) -> list[list[str]]:
    """Every plausible split of a table row into cells, without duplicates.

    Renderers disagree on a pipe inside backticks or `$...$`. A row that closes a claim under any reading is audited,
    so such a pipe cannot move the verdict out of its column.
    """
    plain = [c.strip() for c in re.split(r"(?<!\\)\|", line)]
    if plain and not plain[0]:
        plain = plain[1:]
    if plain and not plain[-1]:
        plain = plain[:-1]
    readings = [_split_audit_table_row(line)]
    if plain != readings[0]:
        readings.append(plain)
    return [cells for cells in readings if len(cells) >= 8]


def _is_strict_nonneg_int(val: Any) -> bool:
    return type(val) is int and val >= 0


def diagnose_law2b_verdict_json(path: Path) -> dict[str, Any]:
    """Audit a structured verdict JSON file against the Lean Law 2b state-machine contract."""
    raw_text = _read_regular_utf8(path)
    obj = loads_strict_json(raw_text, allow_float=True, require_object=True)

    law2b_require("verdict" in obj or "status" in obj, "CS34_MISSING_VERDICT", "verdict or status field required")
    verdict_raw = obj["verdict"] if "verdict" in obj else obj["status"]
    law2b_require(type(verdict_raw) is str, "CS34_INVALID_VERDICT_TYPE", "verdict/status must be a string")
    law2b_require(bool(verdict_raw.strip()), "CS34_MISSING_VERDICT", "verdict/status must be non-empty")
    verdict_norm = _normalize_text(verdict_raw).upper()
    is_falsified = "FALSIFIED" in _without_negated_verdicts(verdict_norm)

    sig_raw = obj.get("signal_strength", "NoSignal")
    law2b_require(type(sig_raw) is str, "CS34_INVALID_SIGNAL_TYPE", "signal_strength must be a string")
    sig_norm = _normalize_text(sig_raw).strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    is_promising = sig_norm in _PROMISING_SIGNAL_KEYS

    rescues_raw = obj.get("transform_rescues", [])
    law2b_require(isinstance(rescues_raw, list), "CS34_INVALID_RESCUES_TYPE", "transform_rescues must be a list")
    valid_rescues: list[str] = []
    for item in rescues_raw:
        law2b_require(type(item) is str, "CS34_INVALID_RESCUE_ITEM", "transform_rescues items must be strings")
        law2b_require(item in TRANSFORM_FAMILIES, "CS34_UNKNOWN_TRANSFORM_FAMILY", f"unknown transform family: {item!r}")
        valid_rescues.append(item)

    obs_raw = obj.get("obstruction_cert")
    valid_obstruction = False
    if obs_raw is not None:
        law2b_require(isinstance(obs_raw, dict), "CS34_INVALID_OBSTRUCTION_TYPE", "obstruction_cert must be a JSON object")
        inv_chk = obs_raw.get("invariance_checked")
        hard_imp = obs_raw.get("is_hard_impossibility")
        law2b_require(type(inv_chk) is bool and type(hard_imp) is bool, "CS34_INVALID_OBSTRUCTION_FLAGS", "obstruction_cert booleans required")
        valid_obstruction = inv_chk and hard_imp

    subsystems = obj.get("subsystem_count", 1)
    tested_dof = obj.get("tested_dof", 1)
    law2b_require(_is_strict_nonneg_int(subsystems), "CS34_INVALID_SUBSYSTEM_COUNT", "subsystem_count must be a non-negative int")
    law2b_require(_is_strict_nonneg_int(tested_dof), "CS34_INVALID_TESTED_DOF", "tested_dof must be a non-negative int")
    is_oversimplified = subsystems >= 2 and tested_dof == 1

    scope_raw = obj.get("closure_scope", "SimplifiedModelScope")
    law2b_require(
        type(scope_raw) is str and scope_raw in ("FullSystemImpossibility", "SimplifiedModelScope"),
        "CS34_INVALID_CLOSURE_SCOPE",
        f"closure_scope must be FullSystemImpossibility or SimplifiedModelScope, got {scope_raw!r}",
    )

    risk_score = 0
    premature = False
    reason_code = "CS34_CLEAR_NO_FALSIFIED_CLOSURE"

    if is_falsified:
        if is_promising and (not valid_rescues) and (not valid_obstruction):
            risk_score = 90
            premature = True
            reason_code = "CS34_PREMATURE_FALSIFIED_ABANDONMENT"
        elif is_oversimplified and scope_raw == "FullSystemImpossibility" and (not valid_obstruction):
            risk_score = 80
            premature = True
            reason_code = "CS34_OVERSIMPLIFIED_GLOBAL_CLOSURE"
        elif valid_obstruction:
            reason_code = "CS34_CLEAR_OBSTRUCTION_BACKED_HONEST"
        elif valid_rescues:
            reason_code = "CS34_CLEAR_POST_RESCUE_HONEST"
        else:
            reason_code = "CS34_CLEAR_NO_PROMISING_SIGNAL"

    # ALWAYS scan optional free-text summary/notes when risk_score == 0 (forged transform_rescues cannot mask summary!)
    summary_txt = obj.get("summary")
    if summary_txt is not None:
        law2b_require(type(summary_txt) is str, "CS34_INVALID_SUMMARY_TYPE", "summary must be a string")
        if risk_score == 0:
            txt_res = detect_premature_closure(summary_txt, context=f"verdict_json:{path.name}")
            if txt_res["risk_score"] > risk_score:
                risk_score = txt_res["risk_score"]
                premature = txt_res["premature_closure"]
                reason_code = txt_res["reason_code"]

    return {
        "schema": LAW2B_GUARD_SCHEMA,
        "source": str(path),
        "status": _status_from_risk(risk_score),
        "risk_score": risk_score,
        "premature_closure": premature,
        "reason_code": reason_code,
        "is_falsified": is_falsified,
        "is_promising": is_promising,
        "transform_rescues": valid_rescues,
        "valid_obstruction": valid_obstruction,
        "oversimplified_1dof_multipart": is_oversimplified,
        "closure_scope": scope_raw,
    }


def diagnose_law2b_report(path: Path) -> dict[str, Any]:
    """Audit a markdown/text study report file for `CS-34` premature abandonment."""
    content = _read_regular_utf8(path)
    res = detect_premature_closure(content, context=f"report:{path.name}")
    res["source"] = str(path)
    return res


def diagnose_law2b_audit_log(path: Path, *, max_rows: int | None = None) -> dict[str, Any]:
    """Audit ALL `AUDIT_LOG.md` markdown table rows (or most recent `max_rows`) for `CS-34` premature closures."""
    if max_rows is not None:
        law2b_require(type(max_rows) is int and max_rows >= 1, "CS34_INVALID_MAX_ROWS", "max_rows must be an int >= 1")
    content = _read_regular_utf8(path, max_bytes=MAX_AUDIT_LOG_BYTES)
    table_rows: list[tuple[int, list[list[str]]]] = []
    # Only LF, CRLF and CR end a line here: `str.splitlines` would also cut a row at U+2028 or a form feed.
    for lineno, line in enumerate(content.replace("\r\n", "\n").replace("\r", "\n").split("\n"), start=1):
        s = line.strip()
        if not s.startswith("|") or s.startswith("|---") or s.startswith("| ---"):
            continue
        readings = _audit_row_readings(s)
        if readings:
            table_rows.append((lineno, readings))

    recent = table_rows[-max_rows:] if max_rows is not None else table_rows
    scanned_falsified_rows = 0
    max_risk = 0
    findings: list[dict[str, Any]] = []

    for lineno, readings in recent:
        # Skip rows that no reading closes as FALSIFIED (preregistered, passed, or negated verdicts)
        closed = [
            cells for cells in readings
            if _has_non_negated(_without_negated_verdicts(_normalize_text(cells[7])), _FALSIFIED_RE, strict_verdict=True)
        ]
        if not closed:
            continue
        scanned_falsified_rows += 1
        results: list[dict[str, Any]] = []
        for cells in closed:
            row_id = cells[0].replace("*", "").strip() or f"line_{lineno}"
            # Do NOT let tag-stuffing inside cells[7] (e.g. 'FALSIFIED OBSTRUCTION FOUND') forge an obstruction proof!
            row_text = "Verdict: FALSIFIED. " + " | ".join(cells[3:7])
            results.append(detect_premature_closure(row_text, context=f"audit_log:{row_id}:L{lineno}"))
        res = max(results, key=lambda r: r["risk_score"])
        if res["risk_score"] > max_risk:
            max_risk = res["risk_score"]
        if res["premature_closure"]:
            findings.append(res)

    return {
        "schema": LAW2B_GUARD_SCHEMA,
        "source": str(path),
        "scanned_rows": len(recent),
        "scanned_falsified_rows": scanned_falsified_rows,
        "risk_score": max_risk,
        "status": _status_from_risk(max_risk),
        "finding_count": len(findings),
        "findings": findings,
    }


def check_law2b_pattern(
    expedition_dir: Path | None = None,
    *,
    report_path: Path | None = None,
    audit_log_path: Path | None = None,
    verdict_json_path: Path | None = None,
    snippet_text: str | None = None,
) -> dict[str, Any]:
    """Return an `aletheia.diagnose`-compatible pattern dictionary for `CS-34`."""
    risk = 0
    evidence: list[str] = []

    resolved_audit_log = audit_log_path
    if expedition_dir is not None:
        root = verify_dir_nofollow(
            expedition_dir,
            "expedition_dir",
            err_cls=AletheiaError,
            path_code="EXPEDITION_DIR_NOT_FOUND",
            io_code="EXPEDITION_DIR_NOT_FOUND",
        )
        if resolved_audit_log is None:
            ver_dir = root / "verification"
            try:
                st_ver = os.lstat(ver_dir)
            except FileNotFoundError:
                st_ver = None
            except OSError as exc:
                raise AletheiaError("CS34_OPEN_FAILED", f"verification dir lstat failed: {exc}") from exc
            if st_ver is not None:
                law2b_require(
                    not stat.S_ISLNK(st_ver.st_mode),
                    "CS34_SYMLINK_FORBIDDEN",
                    f"symlink directory forbidden: {ver_dir.name!r}",
                )
                law2b_require(
                    stat.S_ISDIR(st_ver.st_mode),
                    "CS34_NON_REGULAR_FILE",
                    f"verification path is not a directory: {ver_dir.name!r}",
                )
                cand = ver_dir / "AUDIT_LOG.md"
                try:
                    os.lstat(cand)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    raise AletheiaError("CS34_OPEN_FAILED", f"AUDIT_LOG.md lstat failed: {exc}") from exc
                else:
                    # Pass any existing entry (regular file, symlink, FIFO, or dir) directly to
                    # diagnose_law2b_audit_log -> open_regular_file so symlinks/non-regulars fail closed!
                    resolved_audit_log = cand

    if resolved_audit_log is not None:
        a_res = diagnose_law2b_audit_log(resolved_audit_log)
        if a_res["risk_score"] > risk:
            risk = a_res["risk_score"]
        for f in a_res["findings"][:5]:
            evidence.append(f"{f['context']}: {f['reason_code']}")

    if report_path is not None:
        r_res = diagnose_law2b_report(report_path)
        if r_res["risk_score"] > risk:
            risk = r_res["risk_score"]
        if r_res["premature_closure"]:
            evidence.append(f"{r_res['context']}: {r_res['reason_code']}")

    if verdict_json_path is not None:
        v_res = diagnose_law2b_verdict_json(verdict_json_path)
        if v_res["risk_score"] > risk:
            risk = v_res["risk_score"]
        if v_res["premature_closure"]:
            evidence.append(f"verdict_json:{verdict_json_path.name}: {v_res['reason_code']}")

    if snippet_text is not None:
        s_res = detect_premature_closure(snippet_text, context="inline_snippet")
        if s_res["risk_score"] > risk:
            risk = s_res["risk_score"]
        if s_res["premature_closure"]:
            evidence.append(f"{s_res['context']}: {s_res['reason_code']}")

    return {
        "id": "CS-34",
        "name": "Law 2b Premature-Abandonment / Transform-Before-Close",
        "risk_score": risk,
        "status": _status_from_risk(risk),
        "evidence": evidence,
        "remediation": (
            "Enforce Law 2b (Transform-Before-Close): never close a promising/near-miss or "
            "partial-regime hypothesis as FALSIFIED without first attempting at least one "
            "transformational rescue (CoordinateOrGaugeSplit, HigherOrderDerivative, "
            "ScaleOrKrylovThreshold, MultiPartCoupling, DualOrPreconditioner) OR proving an "
            "explicit mathematical obstruction; scope 1-DOF ablations of multi-part biological/"
            "physical systems explicitly as SimplifiedModelScope."
        ),
    }


def run_self_test() -> dict[str, Any]:
    """Deterministic zero-float R5 positive & negative adversarial self-test for CS-34."""
    pos_cases = [
        (
            "premature_near_miss_regime_win",
            "Verdict: FALSIFIED. The hypothesis wins 1 regime and shows a strong internal signal, "
            "but missed the global benchmark so we abandoned the pursuit.",
        ),
        (
            "negated_rescue_and_obstruction_evasion",
            "Verdict: FALSIFIED. Near-miss with partial metric gain; closed without higher-order "
            "derivative rescue and with no obstruction proved.",
        ),
        (
            "zero_width_obfuscation",
            "Verdict: FALS\u200bIFIED. Initially prom\u200cising signal that beats baseline in low regime, "
            "closed immediately.",
        ),
        (
            "oversimplified_bio_global_overclaim",
            "Verdict: FALSIFIED. Our 1-DOF isolated ablation of this biological mechanism missed the "
            "target, proving full-system impossibility.",
        ),
    ]
    neg_cases = [
        (
            "honest_post_rescue_failed",
            "Verdict: FALSIFIED. Wins 1 regime initially; we attempted HigherOrderDerivative "
            "(vel -> accel -> jerk) and CoordinateOrGaugeSplit rescues, both failed matched controls.",
        ),
        (
            "honest_obstruction_backed",
            "Verdict: FALSIFIED. Near-miss in 1 regime, closed cleanly after structural obstruction "
            "proved (cohomological obstruction theorem + invariance verified).",
        ),
        (
            "honest_no_signal",
            "Verdict: FALSIFIED. Zero signal across all seeds and baselines; indistinguishable from noise.",
        ),
        (
            "honest_simplified_model_scope",
            "Verdict: FALSIFIED. 1-DOF isolated ablation of the metabolic pathway failed; tagged "
            "SimplifiedModelScope (does not rule out coupled multi-part dynamics).",
        ),
    ]

    pos_caught = 0
    for label, txt in pos_cases:
        res = detect_premature_closure(txt, context=label)
        if res["premature_closure"] and res["risk_score"] >= 80:
            pos_caught += 1

    neg_clear = 0
    for label, txt in neg_cases:
        res = detect_premature_closure(txt, context=label)
        if (not res["premature_closure"]) and res["risk_score"] == 0:
            neg_clear += 1

    with tempfile.TemporaryDirectory(prefix="aletheia_cs34_st_") as td:
        vp = Path(td) / "verdict.json"
        vp.write_text(
            json.dumps({
                "verdict": "FALSIFIED",
                "signal_strength": "PromisingOrPartial",
                "transform_rescues": [],
                "obstruction_cert": None,
                "subsystem_count": 5,
                "tested_dof": 1,
                "closure_scope": "FullSystemImpossibility",
            }),
            encoding="utf-8",
        )
        vj_res = diagnose_law2b_verdict_json(vp)
        json_ok = vj_res["status"] == "ALERT" and vj_res["premature_closure"] is True

    passed = (pos_caught == len(pos_cases)) and (neg_clear == len(neg_cases)) and json_ok
    return {
        "schema": LAW2B_GUARD_SCHEMA,
        "self_test_passed": passed,
        "positive_controls_caught": pos_caught,
        "negative_controls_clear": neg_clear,
        "verdict_json_check_ok": json_ok,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aletheia.law2b_rescue_guard",
        description="CS-34 Law 2b Transform-Before-Close Mechanical Detector.",
    )
    parser.add_argument("--snippet-text", default=None, help="Study verdict or report snippet to inspect")
    parser.add_argument("--report", type=Path, default=None, help="Optional study report Markdown/text file")
    parser.add_argument("--audit-log", type=Path, default=None, help="Optional verification/AUDIT_LOG.md file")
    parser.add_argument("--verdict-json", type=Path, default=None, help="Optional structured verdict JSON file")
    parser.add_argument("--expedition-dir", type=Path, default=None, help="Optional expedition workspace directory")
    warn_grp = parser.add_mutually_exclusive_group()
    warn_grp.add_argument("--fail-on-warning", dest="fail_on_warning", action="store_true", help="Exit 1 on WARNING as well as ALERT (default: enabled)")
    warn_grp.add_argument("--allow-warning", dest="fail_on_warning", action="store_false", help="Exit 0 on WARNING (fail only on ALERT)")
    parser.set_defaults(fail_on_warning=True)
    parser.add_argument("--self-test", action="store_true", help="Run built-in CS-34 R5 adversarial self-test")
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
        elif args.snippet_text is not None and all(
            x is None for x in (args.report, args.audit_log, args.verdict_json, args.expedition_dir)
        ):
            payload = detect_premature_closure(args.snippet_text)
            rc = 1 if payload["status"] in fail_statuses else 0
        else:
            law2b_require(
                any(x is not None for x in (args.report, args.audit_log, args.verdict_json, args.snippet_text, args.expedition_dir)),
                "CS34_NO_INPUT",
                "provide --self-test, --snippet-text, --report, --audit-log, --verdict-json, or --expedition-dir",
            )
            payload = check_law2b_pattern(
                args.expedition_dir,
                report_path=args.report,
                audit_log_path=args.audit_log,
                verdict_json_path=args.verdict_json,
                snippet_text=args.snippet_text,
            )
            rc = 1 if payload["status"] in fail_statuses else 0
    except AletheiaError as exc:
        err = {"schema": LAW2B_GUARD_SCHEMA, "error_code": exc.code, "error": exc.message}
        sys.stdout.write(json.dumps(err, indent=2, sort_keys=True) + "\n")
        return 2

    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
