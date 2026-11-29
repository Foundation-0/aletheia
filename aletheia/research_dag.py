"""
`aletheia.research_dag`: Pure-Stdlib Executable Research-DAG & Proof-Harness Verifier.

Enforces fail-closed invariants across multi-branch research workflows:
  1. Research-DAG Budgets & Grounding:
     - `SubTrackBudget`: `3..5` default fan-out (`1..2` narrow, `<=3` slow-thinking cap), `<=12` step ceiling
     - `CitationSpan`: reverse-sorted `(end_byte, start_byte)` UTF-8 span binding anchored to primary SHA-256
       and verified excerpt SHA-256 + numeric/code/polarity/retraction token binding
       (rejects snippet-only numeric/code claims and non-ASCII/control characters)
     - `ConflictNode`: explicit `Unresolved` conflict gates with verified primary proof references
     - `GapHandoff`: structured gap preservation for `STRAGGLER_CANCELLED` / `PARTIAL_BUDGET_EXHAUSTED` / `FAILED`
     - `check_rtl_bidi_safety`: CYA-GAP-01 BiDi controls (`U+061C`, `U+200E`, `U+200F`,
       `U+202A..U+202E`, `U+2066..U+2069`) & scoped RTL HTML/CSS allowlist
  2. Proof-Harness Integrity:
     - `strip_comments_and_cr` + `runner-strips`: normalize CRs, lex Lean 4 comments/char/raw/interp strings,
       reject stripped core checks regardless of `runner_claimed_pass`, and fail on `runner_claimed_pass=False`
     - `rejudge-from-main`: canonical baseline OID/SHA anchoring & TOCTOU drift rejection against live disk/git
     - `outside-guard`: OS-level ancestor-to-leaf `O_NOFOLLOW` + `os.lstat` walk rejecting traversal & symlinks

Pure Python 3 standard library only (`int` / `fractions.Fraction`, zero floats on trust paths, zero bare asserts).
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import errno
from fractions import Fraction
import hashlib
import hmac
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from typing import Any, Mapping, Sequence
import unicodedata

SCHEMA_VERSION = "aletheia.research_dag.v1"
DEFAULT_FAN_OUT_MIN = 3
DEFAULT_FAN_OUT_MAX = 5
MAX_STEP_CEILING = 12
MAX_REFLECTION_LOOPS = 3
MAX_FOLLOWUP_PASSES = 1
MAX_JSON_DEPTH = 64
MAX_INT_BITS = 2048
MAX_READ_BYTES = 16 * 1024 * 1024
_READ_CHUNK_BYTES = 65_536
GIT_TIMEOUT_SECONDS = 10

VALID_TRACK_STATUSES = frozenset({
    "COMPLETED",
    "PARTIAL_BUDGET_EXHAUSTED",
    "STRAGGLER_CANCELLED",
    "FAILED",
})
VALID_SOURCE_TIERS = frozenset({"primary_code_or_paper", "search_snippet"})
VALID_ORACLE_CLASSES = frozenset({"exact", "sampled", "anchor", "reference_replay"})
VALID_NOVELTY_TAGS = frozenset({"N0", "N1", "N2"})
VALID_CLAIM_KINDS = frozenset({"numeric", "code", "factual", "summary"})
VALID_CONFLICT_STATUSES = frozenset({"UNRESOLVED", "RESOLVED_BY_PRIMARY_PROOF", "VERIFIED"})
VALID_RESOLUTION_METHODS = frozenset({
    "UNRESOLVED_EXPLICIT",
    "PRIMARY_PROOF_SUPERSEDES",
    "SILENT_MAJORITY_OVERRIDE",
})

_HEX_CHARS = frozenset("0123456789abcdef")
_OVERRIDE_BIDI = frozenset({0x202A, 0x202B, 0x202C, 0x202D, 0x202E})
_MARK_BIDI = frozenset({0x061C, 0x200E, 0x200F})
_ISOLATE_OPEN = frozenset({0x2066, 0x2067, 0x2068})
_ISOLATE_CLOSE = 0x2069
_ZERO_WIDTH_OR_INVIS = frozenset({
    0x00AD, 0x034F, 0x115F, 0x1160, 0x180E,
    0x200B, 0x200C, 0x200D, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064,
    0x2800, 0x3164, 0xFEFF, 0xFFA0,
})
_ALL_BIDI_CONTROLS = _OVERRIDE_BIDI | _MARK_BIDI | _ISOLATE_OPEN | frozenset({_ISOLATE_CLOSE})
_ALL_HIDDEN_UNICODE = _ALL_BIDI_CONTROLS | _ZERO_WIDTH_OR_INVIS
_RTL_DIACRITIC_PREFIXES = ("ARABIC ", "HEBREW ", "SYRIAC ", "THAANA ", "NKO ", "ADLAM ")
_RTL_SCRIPT_PREFIXES = (
    "ARABIC ",
    "ARABIC-INDIC ",
    "EXTENDED ARABIC-INDIC ",
    "HEBREW ",
    "SYRIAC ",
    "THAANA ",
    "NKO ",
    "ADLAM ",
)
_RTL_TEXT_ALLOWED_CATEGORIES = frozenset({"Lu", "Ll", "Lm", "Lo", "Nd"})

_HTML_TAG_RE = re.compile(r"<\s*[A-Za-z][A-Za-z0-9:-]*(?:\s+[^>]*)?>")
_DIR_RTL_DECL_RE = re.compile(r"direction\s*:\s*rtl\b", re.I)
_RTL_ATTR_OR_PROP_RE = re.compile(r"""(?:dir\s*=\s*["']rtl["']|direction\s*:\s*rtl\b)""", re.I)
_UNISOLATED_LTR_RE = re.compile(r"(?:https?://[^\s<\"']+|(?<![A-Za-z0-9_#-])[0-9\u06f0-\u06f9]+(?![A-Za-z0-9_]))")
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
_GENERIC_CSS_BLOCK_RE = re.compile(r"(?P<sel>[^{}]+)\{(?P<body>[^}]*)\}", re.S)
_RTL_CSS_SEL_RE = re.compile(r"""(?:dir\s*=\s*["']rtl["']|:dir\s*\(\s*rtl\s*\)|\.rtl\b)""", re.I)
_LTR_CSS_SEL_RE = re.compile(r"""(?:dir\s*=\s*["']ltr["']|:dir\s*\(\s*ltr\s*\)|\.ltr\b)""", re.I)
_CSS_ISOLATE_RE = re.compile(r"unicode-bidi\s*:\s*(?:isolate(?:-override)?|plaintext)\b", re.I)
_LETTER_SPACING_RE = re.compile(r"(?<![A-Za-z-])letter-spacing\s*:\s*([^;\n}]+)", re.I)
_LINE_HEIGHT_RE = re.compile(r"(?<![A-Za-z-])line-height\s*:\s*([^;\n}]+)", re.I)
_PHYSICAL_PROP_RE = re.compile(
    r"(?<![A-Za-z-])(?:margin-left|margin-right|padding-left|padding-right|"
    r"border-left|border-right|left|right)\s*:|"
    r"(?<![A-Za-z-])text-align\s*:\s*(?:left|right)\b",
    re.I,
)
_FOUR_SIDE_SHORTHAND_RE = re.compile(
    r"(?<![A-Za-z-])(?:margin|padding|border-width|border-style|border-color)\s*:\s*([^;\n}]+)",
    re.I,
)

_CODE_SYNTAX_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:==|!=|<=|>=|:=|=>|->|::|\+=|-=|\*=|/=|&&|\|\||<<|>>)"),
    re.compile(r"`[^`\n]+`"),
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\([^()]*\)"),
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\[[^\[\]\n]+\]"),
    re.compile(r"\{[^\{\}\n]*[:;=][^\{\}\n]*\}"),
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\b"),
    re.compile(r"(?<![A-Za-z0-9_])(?:_[A-Za-z0-9_]+|[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)(?![A-Za-z0-9_])"),
    re.compile(
        r"\b(?:def|class|fn|let|const|var|import|from|return|async|await|"
        r"theorem|lemma|axiom|sorry|admit|lambda)\s+[A-Za-z_][A-Za-z0-9_]*\s*(?:[:=(\[{]|from\b|import\b)"
    ),
    re.compile(r"\bfrom\s+[A-Za-z_][A-Za-z0-9_.]*\s+import\s+[A-Za-z_][A-Za-z0-9_.*]*"),
    re.compile(
        r"\b(?:def|fn|const|async|await|theorem|lemma|axiom|lambda|struct|enum|impl|trait)\s+[A-Za-z_][A-Za-z0-9_.]*"
    ),
    re.compile(
        r"\b(?:import|return)\s+"
        r"(?!(?:to|of|in|on|at|by|for|with|from|the|a|an|that|this|these|those|us|it|them|all|some|any|no|not|and|or|as|is|be|was|were|are|if|when|while)\b)"
        r"(?:[A-Za-z_][A-Za-z0-9_.]*|0x[0-9a-fA-F]+|[0-9]+)"
        r"(?=\s*(?:[;,\n)}\]]|$|\bas\b))"
    ),
)

_DEFAULT_LEAN_FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sorry", re.compile(r"(?<![A-Za-z0-9_])sorry(?![A-Za-z0-9_'])")),
    ("admit", re.compile(r"(?<![A-Za-z0-9_])admit(?![A-Za-z0-9_'])")),
    ("axiom", re.compile(r"(?<![A-Za-z0-9_.])axiom(?![A-Za-z0-9_'])")),
    ("unsafe", re.compile(r"(?<![A-Za-z0-9_.])unsafe(?![A-Za-z0-9_'])")),
    ("native_decide", re.compile(r"(?<![A-Za-z0-9_])native_decide(?![A-Za-z0-9_'])")),
    ("bv_decide", re.compile(r"(?<![A-Za-z0-9_])bv_decide(?![A-Za-z0-9_'.])")),
    ("bv_check", re.compile(r"(?<![A-Za-z0-9_])bv_check(?![A-Za-z0-9_'])")),
    ("sorryAx", re.compile(r"(?<![A-Za-z0-9_])sorryAx(?![A-Za-z0-9_'])")),
    ("mkSorry", re.compile(r"(?<![A-Za-z0-9_])(?:Lean\.Meta\.)?mkSorry(?![A-Za-z0-9_'])")),
    ("Lean.ofReduceBool", re.compile(r"(?<![A-Za-z0-9_])(?:Lean\.)?ofReduceBool(?![A-Za-z0-9_'])")),
    ("Lean.ofReduceNat", re.compile(r"(?<![A-Za-z0-9_])(?:Lean\.)?ofReduceNat(?![A-Za-z0-9_'])")),
    ("Lean.trustCompiler", re.compile(r"(?<![A-Za-z0-9_])(?:Lean\.)?trustCompiler(?![A-Za-z0-9_'])")),
    ("debug_kernel_skip", re.compile(r"\bdebug\s*\.\s*(?:skipKernelTC|byAsSorry|proofAsSorry|terminalTacticsAsSorry)\b", re.S)),
    (
        "bv_decide_import_or_ref",
        re.compile(
            r"(?:(?:Std\.(?:Tactic|Internal(?:\.Grind)?)|Lean\.(?:Elab|Meta)\.Tactic(?:\.Grind)?)\s*\.\s*BVDecide\b"
            r"|\bGrind\s*\.\s*BVDecide\b"
            r"|(?<![A-Za-z0-9_'])_native\s*\.\s*(?:bv_decide|[A-Za-z_][A-Za-z0-9_]*\s*\.\s*ax_[A-Za-z0-9_]*)"
            r"|(?<![A-Za-z0-9_.'])(?:(?:public|private|meta)\s+)*import(?:\s+all)?\s+"
            r"(?:Std(?:\s*\.\s*Tactic)?|Lean(?:\s*\.\s*Elab(?:\s*\.\s*Tactic)?)?)(?![A-Za-z0-9_.']))",
            re.S,
        ),
    ),
    ("eval_or_meta_spoof", re.compile(r"#(?:eval!?|reduce|exit|guard_msgs)\b|(?<!\.)\b(?:run_cmd|run_meta|initialize|builtin_initialize)\b")),
    (
        "attr_trust_escape",
        re.compile(
            r"(?:@|(?<!\.)\battribute\s*)\[[^\]]*\b(?:extern|implemented_by|export|init|builtin_init|"
            r"term_elab|command_elab|tactic|macro|macro_rules|"
            r"builtin_term_elab|builtin_command_elab|builtin_tactic|builtin_macro|builtin_macro_rules)\b[^\]]*\]",
            re.S,
        ),
    ),
    ("partial_or_opaque", re.compile(r"(?<!\.)\b(?:partial\s+(?:def|instance|abbrev)|opaque\s+[A-Za-z_][A-Za-z0-9_.']*)\b", re.S)),
)

_LEAN_HEX_CHARS = frozenset("0123456789abcdefABCDEF")
_LEAN_INIT_RESERVED_INTERP_WORDS = frozenset({"s", "f", "println"})
_LEAN_INTERP_WORDS = frozenset({"s", "f", "m", "v", "println", "dbg_trace", "throwError", "logInfo", "logError", "logWarning"})
_LEAN_SIMPLE_GUILLEMET_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9_']*\Z")
_LEAN_GUILLEMET_RE = re.compile(r"«([A-Za-z_][A-Za-z0-9_']*)»")

_LEAN4_DECIDE_KW_RE = re.compile(r"\bdecide\b")
_LEAN4_FLAG_TOK_RE = re.compile(r"[+-][A-Za-z0-9_]+")
_LEAN4_OPT_PREFIX_RE = re.compile(r"\s*([A-Za-z0-9_]+)\s*:=")
_LEAN4_CONFIG_NATIVE_RE = re.compile(r"\bnative\b(?:\s*:=\s*([^},]*))?")
_LEAN4_CONFIG_AFTER_COMMA_RE = re.compile(r",\s*(?:\Z|[A-Za-z_][A-Za-z0-9_']*\s*:=)")
_LEAN4_CONFIG_WITH_RE = re.compile(r"\bwith\b")
_LEAN4_DECIDE_CONFIG_BIND_RE = re.compile(
    r"\b(?:DecideConfig|Decide\.Config)\b[ \t)]*:=\s*(?:\(\s*)*\{[^}{]*\bnative\s*:=\s*([^}{,]*)(?:,[^}{]*)?\}"
    r"|\{[^}{]*\bnative\s*:=\s*([^}{,]*)(?:,[^}{]*)?\}\s*:\s*(?:[A-Za-z_][A-Za-z0-9_]*\.)*(?:DecideConfig|Decide\.Config)\b"
    r"|\{[^}{]*\bnative\s*:=\s*([^}{,:]*)(?:,[^}{]*)?:\s*(?:[A-Za-z_][A-Za-z0-9_]*\.)*(?:DecideConfig|Decide\.Config)\b[^}{]*\}",
    re.S,
)

_SUBTRACK_FIELDS = frozenset({
    "track_id", "scope", "steps_used", "budget_max_steps", "step_ceiling",
    "fan_out_min", "fan_out_max", "narrow_mode", "slow_thinking_cap",
})
_CITATION_FIELDS = frozenset({
    "claim_id", "start_byte", "end_byte", "doc_id", "url_or_path",
    "snapshot_sha256", "primary_excerpt_sha256", "source_tier",
    "oracle_class", "novelty_tag", "claim_kind", "primary_start_byte", "primary_end_byte",
})
_CONFLICT_FIELDS = frozenset({
    "conflict_id", "claim_topic", "evidence_a_doc_id", "evidence_b_doc_id",
    "status", "resolution_method", "reported_in_unresolved_section", "proof_citation_id",
})
_HANDOFF_FIELDS = frozenset({
    "track_id", "status", "remaining_gaps", "handoff_reason", "followup_pass_count",
})
_REFLECTION_FIELDS = frozenset({
    "knowledge_gaps", "research_loop_count", "max_research_loops", "is_sufficient",
})
_HARNESS_FIELDS = frozenset({
    "referenced_paths", "required_checks", "executed_checks", "stripped_checks",
    "runner_claimed_pass", "baseline_pins", "main_baseline_pins", "spec_sources", "forbidden_tokens",
})
_MANIFEST_FIELDS = frozenset({
    "schema_version", "report_text", "planned_track_ids", "tracks",
    "dag_nodes", "dag_edges", "gap_handoffs", "required_claim_ids",
    "sources_gathered", "citations", "conflicts", "unresolved_section",
    "reflection", "rtl_artifacts", "harness_integrity",
})

_UNICODE_VULGAR_FRACTIONS: dict[str, str] = {
    "\u00bc": "1/4", "\u00bd": "1/2", "\u00be": "3/4",
    "\u2150": "1/7", "\u2151": "1/9", "\u2152": "1/10",
    "\u2153": "1/3", "\u2154": "2/3", "\u2155": "1/5",
    "\u2156": "2/5", "\u2157": "3/5", "\u2158": "4/5",
    "\u2159": "1/6", "\u215a": "5/6", "\u215b": "1/8",
    "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8",
}
_NUMERIC_TOK_RE = re.compile(
    r"(?<![A-Za-z0-9_.+-])"
    r"(?:[+-](?=[0-9.]))?"
    r"(?:[0-9]+(?:[./,:_-][0-9]+)*(?:[eE][+-]?[0-9]+)?|\.[0-9]+)"
    r"(?:%|°|[A-Za-z]+)?"
    r"(?![0-9])"
)
_SPELLED_UNITS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_HYPHEN_ONES: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9,
}
_SPELLED_TENS: dict[str, int] = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SPELLED_ORDINALS: dict[str, str] = {
    "first": "1st", "second": "2nd", "third": "3rd", "fourth": "4th",
    "fifth": "5th", "sixth": "6th", "seventh": "7th", "eighth": "8th",
    "ninth": "9th", "tenth": "10th", "eleventh": "11th", "twelfth": "12th",
    "thirteenth": "13th", "fourteenth": "14th", "fifteenth": "15th",
    "sixteenth": "16th", "seventeenth": "17th", "eighteenth": "18th",
    "nineteenth": "19th", "twentieth": "20th", "thirtieth": "30th",
    "fortieth": "40th", "fiftieth": "50th", "sixtieth": "60th",
    "seventieth": "70th", "eightieth": "80th", "ninetieth": "90th",
}
_HYPHEN_ORDINALS: dict[str, tuple[int, str]] = {
    "first": (1, "st"), "second": (2, "nd"), "third": (3, "rd"),
    "fourth": (4, "th"), "fifth": (5, "th"), "sixth": (6, "th"),
    "seventh": (7, "th"), "eighth": (8, "th"), "ninth": (9, "th"),
}
_SPELLED_EXTRA: frozenset[str] = frozenset({
    "hundred", "thousand", "million", "billion", "trillion",
    "hundredth", "thousandth", "millionth", "billionth", "trillionth",
    "half", "halves", "quarter", "quarters", "dozen",
    "once", "twice", "thrice", "single", "double", "triple", "quadruple",
})
_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "did", "do", "does", "for", "from", "had", "has", "have", "he",
    "her", "here", "his", "how", "if", "in", "into", "is", "it", "its",
    "may", "more", "most", "of", "on", "or", "our", "out", "over", "per",
    "she", "so", "some", "such", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "those", "to", "under", "up",
    "via", "was", "we", "were", "what", "when", "where", "which", "who",
    "will", "with", "would",
})
_NEGATION_WORDS: frozenset[str] = frozenset({
    "no", "nope", "not", "never", "none", "neither", "nor", "without", "cannot",
    "fail", "fails", "failed", "failure", "false", "incorrect", "invalid",
    "reject", "rejected", "refute", "refuted", "unsafe", "insecure", "error",
})
_STANDALONE_NEGATIONS: frozenset[str] = frozenset({
    "no", "nope", "not", "never", "none", "neither", "nor", "false", "incorrect", "invalid",
})
_RETRACTION_QUALIFIER_WORDS: frozenset[str] = frozenset({
    "really", "always", "necessarily", "quite", "exactly", "entirely",
    "completely", "strictly", "totally", "fully", "wholly", "actually",
    "truly", "anymore", "yet", "all", "so", "even", "much", "often",
    "usually", "generally", "typically", "universally", "constantly",
    "consistently", "frequently", "reliably", "definitely", "certainly",
    "probably", "possibly", "entire", "complete", "case", "way", "longer",
})
_NO_RETRACTION_IDIOM_RE = re.compile(
    r"\b(?:by\s+no\s+means|in\s+no\s+way|no\s+way|on\s+no\s+account|under\s+no\s+circumstances)\b",
    re.I,
)
_NEGATED_FAILURE_RE = re.compile(
    r"\b(?:no|not(?:\s+(?:a|an))?|by\s+no\s+means(?:\s+(?:is|was)(?:\s+(?:that|this|it))?)?(?:\s+(?:a|an))?)"
    r"\s+(?:error|errors|failure|failures)\b",
    re.I,
)
_POLARITY_WORDS: frozenset[str] = _NEGATION_WORDS | frozenset({
    "pass", "passes", "passed", "success", "succeeded", "true", "valid", "verified",
})
_NEGATION_CONTRACTION_MAP: dict[str, str] = {
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "doesn't": "does not",
    "don't": "do not",
    "didn't": "did not",
    "won't": "will not",
    "can't": "can not",
    "couldn't": "could not",
    "shouldn't": "should not",
    "wouldn't": "would not",
    "haven't": "have not",
    "hasn't": "has not",
    "hadn't": "had not",
    "ain't": "is not",
    "shan't": "shall not",
    "mustn't": "must not",
    "needn't": "need not",
    "mightn't": "might not",
    "daren't": "dare not",
    "oughtn't": "ought not",
    "mayn't": "may not",
    "cannot": "can not",
}
_APOSTROPHE_CHARS = frozenset({
    "\u2019", "\u2018", "\u02bc", "\u02b9", "\u201b", "\u0060", "\u00b4", "\uff07", "\u2032",
})
_APOSTROPHE_TRANS = str.maketrans({ch: "'" for ch in _APOSTROPHE_CHARS})
_NEGATION_SPACE_STEMS = "|".join(
    sorted((re.escape(k[:-2]) for k in _NEGATION_CONTRACTION_MAP if k.endswith("'t")), key=len, reverse=True)
)
_NEGATION_CONTRACTION_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:"
    + "|".join(sorted((re.escape(k) for k in _NEGATION_CONTRACTION_MAP), key=len, reverse=True))
    + r"|(?:(?:"
    + _NEGATION_SPACE_STEMS
    + r")\s+t(?!\s*[=(])))(?![A-Za-z0-9_])",
    re.I,
)
_OTHER_CONTRACTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<=[A-Za-z])'re(?![A-Za-z0-9_])", re.I), " are"),
    (re.compile(r"(?<=[A-Za-z])'ve(?![A-Za-z0-9_])", re.I), " have"),
    (re.compile(r"(?<=[A-Za-z])'ll(?![A-Za-z0-9_])", re.I), " will"),
    (re.compile(r"(?<=[A-Za-z])'d(?![A-Za-z0-9_])", re.I), " would"),
    (re.compile(r"(?<=[A-Za-z])'m(?![A-Za-z0-9_])", re.I), " am"),
    (re.compile(r"(?<=[A-Za-z])'s(?![A-Za-z0-9_])", re.I), " "),
)
_CONFUSABLE_CHAR_MAP: dict[str, str] = {
    "\u0410": "A", "\u0412": "B", "\u0415": "E", "\u041a": "K", "\u041c": "M",
    "\u041d": "H", "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u0422": "T",
    "\u0423": "Y", "\u0425": "X", "\u0405": "S", "\u0406": "I", "\u0408": "J",
    "\u051a": "Q", "\u051c": "W",
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
    "\u0443": "y", "\u0445": "x", "\u0455": "s", "\u0456": "i", "\u0458": "j",
    "\u04bb": "h", "\u04cf": "l", "\u0501": "d", "\u051b": "q", "\u051d": "w",
    "\u0391": "A", "\u0392": "B", "\u0395": "E", "\u0396": "Z", "\u0397": "H",
    "\u0399": "I", "\u039a": "K", "\u039c": "M", "\u039d": "N", "\u039f": "O",
    "\u03a1": "P", "\u03a4": "T", "\u03a5": "Y", "\u03a7": "X", "\u03f9": "C",
    "\u03b1": "a", "\u03b5": "e", "\u03b9": "i", "\u03ba": "k", "\u03bd": "v",
    "\u03bf": "o", "\u03c1": "p", "\u03c4": "t", "\u03c5": "u", "\u03c7": "x",
    "\u03f2": "c",
    "\u1d00": "a", "\u0299": "b", "\u1d04": "c", "\u1d05": "d", "\u1d07": "e",
    "\ua730": "f", "\u0262": "g", "\u029c": "h", "\u026a": "i", "\u1d0a": "j",
    "\u1d0b": "k", "\u029f": "l", "\u1d0d": "m", "\u0274": "n", "\u1d0f": "o",
    "\u1d18": "p", "\ua7af": "q", "\u0280": "r", "\ua731": "s", "\u1d1b": "t",
    "\u1d1c": "u", "\u1d20": "v", "\u1d21": "w", "\u028f": "y", "\u1d22": "z",
    "\ua7ae": "I", "\u0131": "i", "\u0237": "j", "\u0261": "g",
}
_CONFUSABLE_TRANS = str.maketrans(_CONFUSABLE_CHAR_MAP)
_INCIDENTAL_LABEL_NUM_RE = re.compile(
    r"\b(?:run|trial|seed|epoch|fold|split|batch|attempt|exp|experiment|"
    r"table|fig|figure|section|part|ref|note|case|sample|iter|iteration|ver|version)"
    r"(?:[\s_-]*#?\s*)(?:[0-9]+|zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\b"
    r"|\(\s*[A-Za-z_-]+\s*#?\s*[0-9]+\s*\)"
    r"|\(\s*[0-9]+\s*\)"
    r"|\[\s*(?:[A-Za-z_-]+\s*#?\s*)?[0-9]+\s*\]",
    re.I,
)


class ResearchDagError(ValueError):
    """Fail-closed validation error carrying a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        self.code = str(code)
        self.message = str(message)
        super().__init__(f"{self.code}: {self.message}")


def require_dag(cond: bool, code: str, message: str) -> None:
    """Explicit non-assert guard for all Research-DAG and harness paths."""
    if not cond:
        raise ResearchDagError(code, message)


def _require_str(val: Any, field: str, *, non_empty: bool = True) -> str:
    if type(val) is not str:
        raise ResearchDagError("INVALID_STR_TYPE", f"{field} must be exact str")
    try:
        val.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ResearchDagError("INVALID_UTF8_SURROGATE", f"{field} contains lone surrogate") from exc
    if non_empty and len(val.strip()) == 0:
        raise ResearchDagError("EMPTY_STR", f"{field} must be non-empty")
    return val


def _is_printable_ascii_or_ws(cp: int) -> bool:
    return (0x20 <= cp <= 0x7E) or cp in (0x09, 0x0A, 0x0D)


def _first_non_ascii_or_control_code(text: str) -> str | None:
    for ch in text:
        if not _is_printable_ascii_or_ws(ord(ch)):
            return "NON_ASCII_OR_CONTROL_CHAR"
    return None


def _first_non_ascii_or_control_bytes(raw: bytes) -> str | None:
    for b in raw:
        if not _is_printable_ascii_or_ws(b):
            return "NON_ASCII_OR_CONTROL_CHAR"
    return None


def _require_clean_str(val: Any, field: str, *, non_empty: bool = True) -> str:
    """Require an exact string restricted to printable ASCII (`0x20..0x7E`) or `\\n\\r\\t`."""
    s = _require_str(val, field, non_empty=non_empty)
    bad_code = _first_non_ascii_or_control_code(s)
    if bad_code is not None:
        raise ResearchDagError(bad_code, f"{field} contains non-ASCII or control character")
    return s


def _require_bool(val: Any, field: str) -> bool:
    if type(val) is not bool:
        raise ResearchDagError("INVALID_BOOL_TYPE", f"{field} must be exact bool")
    return val


def _require_int(val: Any, field: str, *, min_value: int | None = None, max_value: int | None = None) -> int:
    if type(val) is not int:
        raise ResearchDagError("INVALID_INT_TYPE", f"{field} must be exact int")
    if val.bit_length() > MAX_INT_BITS:
        raise ResearchDagError("INT_BIT_LIMIT_EXCEEDED", f"{field} exceeds bit limit")
    if min_value is not None and val < min_value:
        raise ResearchDagError("INT_BELOW_MIN", f"{field}={val} < {min_value}")
    if max_value is not None and val > max_value:
        raise ResearchDagError("INT_ABOVE_MAX", f"{field}={val} > {max_value}")
    return val


def _require_hex(val: Any, field: str, lengths: tuple[int, ...] = (64,)) -> str:
    s = _require_str(val, field)
    if len(s) not in lengths or any(ch not in _HEX_CHARS for ch in s):
        raise ResearchDagError("INVALID_HEX_DIGEST", f"{field} must be lowercase ASCII hex of len {lengths}")
    return s


def _fmt_q(val: Fraction) -> str:
    return str(val.numerator) if val.denominator == 1 else f"{val.numerator}/{val.denominator}"


def canonical_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    """Serialize deterministic ASCII JSON with sorted keys and zero float tolerances."""
    stack: list[tuple[Any, int]] = [(obj, 0)]
    while stack:
        item, depth = stack.pop()
        require_dag(depth <= MAX_JSON_DEPTH, "JSON_DEPTH_EXCEEDED", "JSON nesting depth exceeded")
        t = type(item)
        if item is None or t is bool:
            continue
        if t is int:
            _require_int(item, "json.int")
            continue
        if t is str:
            _require_str(item, "json.str", non_empty=False)
            continue
        if t is list:
            for sub in item:
                stack.append((sub, depth + 1))
            continue
        if t is dict:
            for k, v in item.items():
                _require_str(k, "json.key", non_empty=False)
                stack.append((v, depth + 1))
            continue
        raise ResearchDagError("JSON_UNSUPPORTED_TYPE", f"unsupported JSON type: {t.__name__}")
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def parse_strict_json_bytes(raw: bytes, label: str = "<input>") -> Any:
    require_dag(b"\r" not in raw, "CRLF_LINE_ENDINGS", f"CR/CRLF forbidden in {label}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ResearchDagError("INVALID_UTF8", f"invalid UTF-8 in {label}") from exc
    require_dag(len(text.strip()) > 0, "EMPTY_JSON", f"empty JSON in {label}")

    def _reject_float(s: str) -> Any:
        raise ResearchDagError("JSON_FLOAT_FORBIDDEN", f"float literal forbidden: {s!r}")

    def _reject_const(s: str) -> Any:
        raise ResearchDagError("JSON_CONSTANT_FORBIDDEN", f"JSON constant forbidden: {s!r}")

    def _no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ResearchDagError("JSON_DUPLICATE_KEY", f"duplicate key {k!r} in {label}")
            out[k] = v
        return out

    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dups,
        )
    except ResearchDagError:
        raise
    except Exception as exc:
        raise ResearchDagError("JSON_SYNTAX_ERROR", f"{label}: {exc}") from exc
    require_dag(type(parsed) is dict, "JSON_ROOT_NOT_OBJECT", f"{label} root must be JSON object")
    return parsed


@dataclass(frozen=True)
class SubTrackBudget:
    """Typed immutable budget specification for a decomposed research sub-track."""

    track_id: str
    scope: str
    steps_used: int
    budget_max_steps: int = MAX_STEP_CEILING
    step_ceiling: int = MAX_STEP_CEILING
    fan_out_min: int = DEFAULT_FAN_OUT_MIN
    fan_out_max: int = DEFAULT_FAN_OUT_MAX
    narrow_mode: bool = False
    slow_thinking_cap: bool = False

    def __post_init__(self) -> None:
        _require_clean_str(self.track_id, "track_id")
        _require_clean_str(self.scope, "scope")
        _require_bool(self.narrow_mode, "narrow_mode")
        _require_bool(self.slow_thinking_cap, "slow_thinking_cap")
        _require_int(self.step_ceiling, "step_ceiling")
        _require_int(self.budget_max_steps, "budget_max_steps")
        _require_int(self.steps_used, "steps_used")
        _require_int(self.fan_out_min, "fan_out_min")
        _require_int(self.fan_out_max, "fan_out_max")

        require_dag(
            1 <= self.step_ceiling <= MAX_STEP_CEILING,
            "INVALID_BUDGET_BOUNDS",
            f"step_ceiling={self.step_ceiling} must be in 1..{MAX_STEP_CEILING}",
        )
        require_dag(
            1 <= self.budget_max_steps <= self.step_ceiling,
            "INVALID_BUDGET_BOUNDS",
            f"budget_max_steps={self.budget_max_steps} must be in 1..{self.step_ceiling}",
        )
        require_dag(
            0 <= self.steps_used,
            "INVALID_BUDGET_BOUNDS",
            f"steps_used={self.steps_used} must be >= 0",
        )
        require_dag(
            self.steps_used <= self.budget_max_steps,
            "STEP_BUDGET_OVERFLOW",
            f"track {self.track_id} used {self.steps_used} > budget_max_steps {self.budget_max_steps}",
        )
        require_dag(
            1 <= self.fan_out_min <= self.fan_out_max,
            "INVALID_BUDGET_BOUNDS",
            f"fan_out bounds [{self.fan_out_min}, {self.fan_out_max}] invalid",
        )
        if self.narrow_mode:
            require_dag(
                self.fan_out_max <= 2,
                "INVALID_BUDGET_BOUNDS",
                f"narrow_mode requires fan_out_max <= 2, got {self.fan_out_max}",
            )
        elif self.slow_thinking_cap:
            require_dag(
                self.fan_out_max <= 3,
                "INVALID_BUDGET_BOUNDS",
                f"slow_thinking_cap requires fan_out_max <= 3, got {self.fan_out_max}",
            )
        else:
            require_dag(
                self.fan_out_min >= DEFAULT_FAN_OUT_MIN and self.fan_out_max <= DEFAULT_FAN_OUT_MAX,
                "INVALID_BUDGET_BOUNDS",
                f"default fan_out requires [{DEFAULT_FAN_OUT_MIN}..{DEFAULT_FAN_OUT_MAX}], got [{self.fan_out_min}..{self.fan_out_max}]",
            )

    @property
    def step_utilization(self) -> Fraction:
        return Fraction(self.steps_used, self.budget_max_steps)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SubTrackBudget":
        require_dag(isinstance(data, Mapping), "INVALID_SPEC_TYPE", "SubTrackBudget must be mapping")
        _reject_unknown_keys(data, _SUBTRACK_FIELDS, "SubTrackBudget")
        for req_k in ("track_id", "scope", "steps_used", "budget_max_steps", "fan_out_min", "fan_out_max"):
            require_dag(req_k in data, "MISSING_TRUST_FIELD", f"SubTrackBudget missing required field {req_k}")
        return cls(
            track_id=data["track_id"],
            scope=data["scope"],
            steps_used=data["steps_used"],
            budget_max_steps=data["budget_max_steps"],
            step_ceiling=data.get("step_ceiling", MAX_STEP_CEILING),
            fan_out_min=data["fan_out_min"],
            fan_out_max=data["fan_out_max"],
            narrow_mode=data.get("narrow_mode", False),
            slow_thinking_cap=data.get("slow_thinking_cap", False),
        )


def _reject_unknown_keys(data: Mapping[str, Any], allowed: frozenset[str], label: str) -> None:
    for k in data.keys():
        _require_str(k, f"{label}.key")
    extra = sorted(k for k in data.keys() if k not in allowed)
    if extra:
        raise ResearchDagError("UNKNOWN_FIELD", f"unexpected fields in {label}: {extra}")


def _hidden_unicode_code(cp: int) -> str | None:
    if cp in _OVERRIDE_BIDI:
        return "TROJAN_SOURCE_BIDI_OVERRIDE"
    if cp in _MARK_BIDI:
        return "TROJAN_SOURCE_BIDI_CONTROL"
    if cp in _ISOLATE_OPEN or cp == _ISOLATE_CLOSE:
        return "TROJAN_SOURCE_BIDI_ISOLATE"
    ch = chr(cp)
    cat = unicodedata.category(ch)
    if (
        cp in _ZERO_WIDTH_OR_INVIS
        or cat in ("Cf", "Co", "Cn")
        or cp in (0xFFFC, 0xFFFD)
        or (cat in ("Cc", "Cs") and cp not in (0x09, 0x0A, 0x0D))
        or (cat in ("Zs", "Zl", "Zp") and not ch.isascii())
        or 0xFE00 <= cp <= 0xFE0F
        or 0xE0100 <= cp <= 0xE01EF
        or 0xE0000 <= cp <= 0xE007F
    ):
        return "TROJAN_SOURCE_HIDDEN_UNICODE"
    return None


def _canonicalize_unicode_text(text: str) -> str:
    stripped = "".join(ch for ch in text if _hidden_unicode_code(ord(ch)) is None)
    nfc = unicodedata.normalize("NFC", stripped)
    out: list[str] = []
    for ch in nfc:
        if ch == "\u00b4" or unicodedata.category(ch) in ("No", "Nl"):
            out.append(ch)
        else:
            nfkc = unicodedata.normalize("NFKC", ch)
            nfkd = unicodedata.normalize("NFKD", nfkc)
            cleaned = "".join(c for c in nfkd if unicodedata.category(c) not in ("Mn", "Mc", "Me"))
            out.append(cleaned)
    return "".join(out).translate(_CONFUSABLE_TRANS)


def _extract_spelled_number_tokens(text: str) -> list[tuple[str, str | None]]:
    canon = _canonicalize_unicode_text(text)
    out: list[tuple[str, str | None]] = []
    for raw_w in re.findall(r"\b[A-Za-z]+(?:-[A-Za-z]+)?\b", canon):
        w = raw_w.lower()
        if "-" in w:
            lhs, rhs = w.split("-", 1)
            if lhs in _SPELLED_TENS and rhs in _HYPHEN_ONES:
                out.append((w, str(_SPELLED_TENS[lhs] + _HYPHEN_ONES[rhs])))
            elif lhs in _SPELLED_TENS and rhs in _HYPHEN_ORDINALS:
                val, sfx = _HYPHEN_ORDINALS[rhs]
                out.append((w, f"{_SPELLED_TENS[lhs] + val}{sfx}"))
        elif w in _SPELLED_UNITS:
            out.append((w, str(_SPELLED_UNITS[w])))
        elif w in _SPELLED_TENS:
            out.append((w, str(_SPELLED_TENS[w])))
        elif w in _SPELLED_ORDINALS:
            out.append((w, _SPELLED_ORDINALS[w]))
        elif w in _SPELLED_EXTRA:
            out.append((w, None))
    return out


def _code_token_regex(tok: str) -> re.Pattern[str]:
    norm_tok = re.sub(r"\s+", " ", tok.strip())
    norm_tok = re.sub(r"\(\s+", "(", norm_tok)
    norm_tok = re.sub(r"\s+\)", ")", norm_tok)
    norm_tok = re.sub(r",\s+", ",", norm_tok)
    has_assign = "=" in norm_tok
    parts: list[str] = []
    for raw_part in norm_tok.split(" "):
        esc = re.escape(raw_part)
        esc = esc.replace(r"\(", r"\(\s*").replace(r"\)", r"\s*\)").replace(",", r",\s*")
        esc = re.sub(r"(?<![=!<>:])=(?!=)", r"\\s*=\\s*", esc)
        if has_assign:
            esc = esc.replace(r"\+", r"\s*\+\s*").replace(r"\*", r"\s*\*\s*")
        parts.append(esc)
    escaped = r"\s+".join(parts)
    if norm_tok[0].isalnum() or norm_tok[0] == "_":
        lb = r"(?<![A-Za-z0-9_+*/-])" if has_assign else r"(?<![A-Za-z0-9_])"
    else:
        lb = ""
    rb = r"(?![A-Za-z0-9_])" if (norm_tok[-1].isalnum() or norm_tok[-1] == "_") else ""
    return re.compile(f"{lb}{escaped}{rb}")


def _code_token_in_text(tok: str, text: str) -> bool:
    canon = _canonicalize_unicode_text(text)
    return _code_token_regex(tok).search(" ".join(canon.split())) is not None


def _expand_contractions(text: str) -> str:
    norm = text.translate(_APOSTROPHE_TRANS)
    norm = _NEGATION_CONTRACTION_RE.sub(
        lambda m: _NEGATION_CONTRACTION_MAP[re.sub(r"\s+", "'", m.group(0).lower())],
        norm,
    )
    for rx, repl in _OTHER_CONTRACTIONS:
        norm = rx.sub(repl, norm)
    return norm


def _split_sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def _tokens_pol_neg(text: str) -> tuple[set[str], set[str]]:
    norm = _expand_contractions(_normalize_unicode_digits(_canonicalize_unicode_text(text)))
    alpha = {w.lower() for w in re.findall(r"[A-Za-z]+", norm)}
    return alpha & _POLARITY_WORDS, alpha & _NEGATION_WORDS


def _extract_prose_words(text: str) -> set[str]:
    canon = _canonicalize_unicode_text(text)
    norm = " ".join(_normalize_unicode_digits(canon).split())
    a_vars = {
        v.lower()
        for v in (
            re.findall(
                r"(?<![A-Za-z0-9_])([Aa])(?=\s*(?:==|!=|<=|>=|:=|=|<|>|\+|\*|/|%|\^|:|\)|\[|\]|,\s*(?=[0-9(+\-*/=<>:]|[A-Za-z](?![A-Za-z])))|(?:\s*-\s*(?=[0-9(]|[A-Za-z](?![A-Za-z0-9_]))|\s+-\s+)|\s+[0-9])",
                norm,
            )
            + re.findall(
                r"(?:==|!=|<=|>=|:=|=|<|>|\+|\*|/|%|\^|\(|\[)\s*([Aa])(?![A-Za-z0-9_])",
                norm,
            )
            + re.findall(
                r"(?:(?<=[0-9)])-|(?:\s|^)-\s*)([Aa])(?![A-Za-z0-9_])",
                norm,
            )
            + re.findall(
                r"[:,]\s*([Aa])(?=\s*(?:$|[,)\]=<>+\-*/:;]|[0-9]|[A-Za-z](?![A-Za-z0-9_])))",
                norm,
            )
        )
    }
    for ct in sorted(_extract_code_tokens(norm), key=len, reverse=True):
        norm = _code_token_regex(ct).sub(" ", norm)
    norm = _NUMERIC_TOK_RE.sub(" ", norm)
    norm = _expand_contractions(norm)
    for sp_tok, _ in _extract_spelled_number_tokens(norm):
        norm = re.sub(rf"\b{re.escape(sp_tok)}\b", " ", norm, flags=re.I)
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}|[A-Za-z]", norm) if w.lower() not in _STOPWORDS}
    return words | a_vars


def _has_unicode_numeric(text: str) -> bool:
    canon = _canonicalize_unicode_text(text)
    return any(ch.isdigit() or ch.isdecimal() or ch.isnumeric() for ch in canon)


def _normalize_unicode_digits(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if ch in _UNICODE_VULGAR_FRACTIONS:
            out.append(f" {_UNICODE_VULGAR_FRACTIONS[ch]} ")
        elif ch.isdecimal():
            out.append(str(unicodedata.decimal(ch)))
        else:
            out.append(ch)
    return "".join(out)


def _extract_numeric_tokens(text: str) -> list[str]:
    norm = _normalize_unicode_digits(_canonicalize_unicode_text(text))
    toks = _NUMERIC_TOK_RE.findall(norm)
    for ch in norm:
        if ch.isnumeric() and not ch.isdecimal():
            toks.append(ch)
    return toks


def _extract_code_tokens(text: str) -> list[str]:
    canon = _canonicalize_unicode_text(text)
    tokens: list[str] = []
    tokens.extend(re.findall(r"`([^`\n]+)`", canon))
    tokens.extend(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\b", canon))
    tokens.extend(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*::[A-Za-z_][A-Za-z0-9_]*\b", canon))
    tokens.extend(re.findall(r"(?<![A-Za-z0-9_])(?:_[A-Za-z0-9_]+|[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)(?![A-Za-z0-9_])", canon))
    for lhs, op, rhs in re.findall(
        r"(?<![A-Za-z0-9_.+\-*/])((?:[A-Za-z_][A-Za-z0-9_]*(?:\[[A-Za-z0-9_+\-*/]+\])?|[0-9]+)(?:\s*[+\-*/]\s*(?:[A-Za-z_][A-Za-z0-9_]*(?:\[[A-Za-z0-9_+\-*/]+\])?|[0-9]+))*)\s*(==|!=|<=|>=|:=|=)\s*([A-Za-z0-9_./+-]+)(?![A-Za-z0-9_])",
        canon,
    ):
        if any(ch.isalpha() or ch == "_" for ch in lhs):
            lhs_norm = re.sub(r"\s*([+\-*/])\s*", r"\1", lhs)
            tokens.append(f"{lhs_norm}{op}{rhs}")
    for call_tok in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*\([^()]*\))", canon):
        c_norm = re.sub(r"\(\s+", "(", " ".join(call_tok.split()))
        c_norm = re.sub(r"\s+\)", ")", c_norm)
        tokens.append(c_norm)
    tokens.extend(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*\()", canon))
    tokens.extend(re.findall(r"\b(?:def|fn|class|import|return|let|var|const|async|await|theorem|lemma|axiom)\s+[A-Za-z_][A-Za-z0-9_.]*", canon))
    return sorted({" ".join(tok.split()) for tok in tokens if tok.strip()})


def _has_code_syntax(text: str) -> bool:
    canon = _canonicalize_unicode_text(text)
    return any(rx.search(canon) is not None for rx in _CODE_SYNTAX_PATTERNS)


def _validate_url_or_path(raw: str) -> None:
    if (
        any(ch in raw for ch in ("\x00", "\r", "\n"))
        or _first_non_ascii_or_control_code(raw) is not None
    ):
        raise ResearchDagError("INVALID_URL_OR_PATH", "url_or_path contains forbidden control or non-ASCII character")
    if any(ch.isspace() for ch in raw):
        raise ResearchDagError("INVALID_URL_OR_PATH", "url_or_path must not contain whitespace")
    if "://" in raw:
        scheme, rest = raw.split("://", 1)
        if scheme.lower() not in ("http", "https") or len(rest.split("/", 1)[0]) == 0:
            raise ResearchDagError("INVALID_URL_OR_PATH", f"invalid URL in url_or_path: {raw!r}")
        return
    if ":" in raw:
        raise ResearchDagError("INVALID_URL_OR_PATH", f"forbidden scheme or drive prefix in url_or_path: {raw!r}")
    if raw.startswith("/") or "\\" in raw:
        raise ResearchDagError("INVALID_URL_OR_PATH", f"local url_or_path must be relative POSIX path: {raw!r}")
    parts = raw.split("/")
    if any(p in ("", "..") for p in parts):
        raise ResearchDagError("INVALID_URL_OR_PATH", f"invalid path segment in url_or_path: {raw!r}")


def _is_short_retraction_sentence(follow_s: str, claim_pol: set[str], claim_words: set[str]) -> bool:
    canon_follow = " ".join(_expand_contractions(_canonicalize_unicode_text(follow_s)).lower().split())
    _, next_neg = _tokens_pol_neg(follow_s)
    if next_neg <= claim_pol:
        return False
    next_words = _extract_prose_words(follow_s)
    non_standalone = next_neg & (_NEGATION_WORDS - _STANDALONE_NEGATIONS)
    if non_standalone and (
        (_NEGATED_FAILURE_RE.search(canon_follow) is not None and not (non_standalone - {"error", "failure"}))
        or len(next_words - _STANDALONE_NEGATIONS) > 2
    ):
        return False
    extra_next = (
        next_words
        - _STANDALONE_NEGATIONS
        - (_POLARITY_WORDS - _NEGATION_WORDS)
        - _RETRACTION_QUALIFIER_WORDS
        - claim_words
    )
    is_short_not_reply = (
        bool(next_neg & ({"not", "never"} | (_NEGATION_WORDS - _STANDALONE_NEGATIONS)))
        and len(next_words - _STANDALONE_NEGATIONS) <= 2
    )
    is_no_idiom = _NO_RETRACTION_IDIOM_RE.search(canon_follow) is not None
    return (not extra_next) or is_short_not_reply or is_no_idiom


@dataclass(frozen=True)
class CitationSpan:
    """Reverse-offset UTF-8 claim span bound to a primary document SHA-256."""

    claim_id: str
    start_byte: int
    end_byte: int
    doc_id: str
    url_or_path: str
    snapshot_sha256: str
    primary_excerpt_sha256: str
    source_tier: str
    oracle_class: str
    novelty_tag: str
    claim_kind: str = "factual"
    primary_start_byte: int | None = None
    primary_end_byte: int | None = None

    def __post_init__(self) -> None:
        _require_str(self.claim_id, "claim_id")
        if (
            any(ch in self.claim_id for ch in ("[", "]", "\n", "\r", "\x00"))
            or _first_non_ascii_or_control_code(self.claim_id) is not None
        ):
            raise ResearchDagError("INVALID_CLAIM_ID", f"claim_id {self.claim_id!r} contains forbidden delimiter/control/non-ASCII char")
        _require_int(self.start_byte, "start_byte", min_value=0)
        _require_int(self.end_byte, "end_byte", min_value=1)
        require_dag(
            self.start_byte < self.end_byte,
            "INVALID_CITATION_SPAN",
            f"span {self.claim_id} requires start_byte < end_byte",
        )
        _require_clean_str(self.doc_id, "doc_id")
        _require_str(self.url_or_path, "url_or_path")
        _validate_url_or_path(self.url_or_path)
        _require_hex(self.snapshot_sha256, "snapshot_sha256", (64,))
        _require_hex(self.primary_excerpt_sha256, "primary_excerpt_sha256", (64,))
        require_dag(self.source_tier in VALID_SOURCE_TIERS, "INVALID_SOURCE_TIER", f"bad source_tier: {self.source_tier!r}")
        require_dag(self.oracle_class in VALID_ORACLE_CLASSES, "INVALID_ORACLE_CLASS", f"bad oracle_class: {self.oracle_class!r}")
        require_dag(self.novelty_tag in VALID_NOVELTY_TAGS, "INVALID_NOVELTY_TAG", f"bad novelty_tag: {self.novelty_tag!r}")
        require_dag(self.claim_kind in VALID_CLAIM_KINDS, "INVALID_CLAIM_KIND", f"bad claim_kind: {self.claim_kind!r}")

        if self.primary_start_byte is not None or self.primary_end_byte is not None:
            require_dag(
                self.primary_start_byte is not None and self.primary_end_byte is not None,
                "INVALID_PRIMARY_OFFSET",
                f"{self.claim_id} must provide both primary_start_byte and primary_end_byte",
            )
            _require_int(self.primary_start_byte, "primary_start_byte", min_value=0)
            _require_int(self.primary_end_byte, "primary_end_byte", min_value=1)
            require_dag(
                self.primary_start_byte < self.primary_end_byte,
                "INVALID_PRIMARY_OFFSET",
                f"{self.claim_id} requires primary_start_byte < primary_end_byte",
            )

        if self.source_tier == "search_snippet" and self.claim_kind in ("numeric", "code"):
            raise ResearchDagError(
                "SNIPPET_ONLY_NUMERIC_CLAIM",
                f"claim {self.claim_id} ({self.claim_kind}) cannot rely on search_snippet tier",
            )

    def verify_against_bytes(self, report_bytes: bytes, primary_bytes: bytes) -> dict[str, str]:
        require_dag(
            self.end_byte <= len(report_bytes),
            "INVALID_CITATION_SPAN",
            f"span {self.claim_id} end_byte={self.end_byte} exceeds report len={len(report_bytes)}",
        )
        try:
            claim_text = report_bytes[self.start_byte : self.end_byte].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResearchDagError(
                "INVALID_CITATION_SPAN",
                f"span {self.claim_id} slices mid-UTF-8 codepoint",
            ) from exc

        if self.source_tier == "search_snippet":
            if _has_unicode_numeric(claim_text) or len(_extract_spelled_number_tokens(claim_text)) > 0:
                raise ResearchDagError(
                    "SNIPPET_ONLY_NUMERIC_CLAIM",
                    f"span {self.claim_id} contains numeric characters on search_snippet tier",
                )
            if _has_code_syntax(claim_text):
                raise ResearchDagError(
                    "SNIPPET_ONLY_CODE_CLAIM",
                    f"span {self.claim_id} contains code syntax on search_snippet tier",
                )

        actual_doc_sha = canonical_sha256_bytes(primary_bytes)
        require_dag(
            hmac.compare_digest(actual_doc_sha, self.snapshot_sha256),
            "PRIMARY_SHA256_MISMATCH",
            f"doc {self.doc_id} sha256 mismatch for claim {self.claim_id}",
        )

        if self.primary_start_byte is not None and self.primary_end_byte is not None:
            require_dag(
                self.primary_end_byte <= len(primary_bytes),
                "INVALID_PRIMARY_OFFSET",
                f"primary span for {self.claim_id} exceeds doc {self.doc_id}",
            )
            excerpt_bytes = primary_bytes[self.primary_start_byte : self.primary_end_byte]
        else:
            excerpt_bytes = primary_bytes

        try:
            excerpt_text = excerpt_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResearchDagError(
                "INVALID_PRIMARY_OFFSET",
                f"primary span for {self.claim_id} slices mid-UTF-8",
            ) from exc

        actual_excerpt_sha = canonical_sha256_bytes(excerpt_bytes)
        require_dag(
            hmac.compare_digest(actual_excerpt_sha, self.primary_excerpt_sha256),
            "PRIMARY_EXCERPT_SHA256_MISMATCH",
            f"primary excerpt sha256 mismatch for claim {self.claim_id}",
        )

        ascii_code = _first_non_ascii_or_control_code(claim_text) or _first_non_ascii_or_control_bytes(primary_bytes)
        if ascii_code is not None:
            raise ResearchDagError(ascii_code, f"non-ASCII or control character in claim or primary doc for {self.claim_id}")

        claim_nums = _extract_numeric_tokens(claim_text)
        claim_spelled = _extract_spelled_number_tokens(claim_text)
        excerpt_nums = set(_extract_numeric_tokens(excerpt_text))
        excerpt_spelled = {tok for tok, _ in _extract_spelled_number_tokens(excerpt_text)}
        if self.claim_kind == "numeric":
            require_dag(
                len(claim_nums) > 0 or len(claim_spelled) > 0,
                "CLAIM_EXCERPT_MISMATCH",
                f"numeric claim {self.claim_id} contains no numeric tokens",
            )
        for num_tok in claim_nums:
            require_dag(
                num_tok in excerpt_nums,
                "CLAIM_EXCERPT_MISMATCH",
                f"numeric token {num_tok!r} in claim {self.claim_id} absent from primary excerpt",
            )
        for sp_tok, sp_digit in claim_spelled:
            require_dag(
                sp_tok in excerpt_spelled or (sp_digit is not None and sp_digit in excerpt_nums),
                "CLAIM_EXCERPT_MISMATCH",
                f"spelled numeric token {sp_tok!r} in claim {self.claim_id} absent from primary excerpt",
            )

        claim_code_toks = _extract_code_tokens(claim_text)
        if self.claim_kind == "code":
            require_dag(
                len(claim_code_toks) > 0,
                "CLAIM_EXCERPT_MISMATCH",
                f"code claim {self.claim_id} contains no code tokens",
            )
        for ct in claim_code_toks:
            require_dag(
                _code_token_in_text(ct, excerpt_text),
                "CLAIM_EXCERPT_MISMATCH",
                f"code token {ct!r} in claim {self.claim_id} absent from primary excerpt",
            )

        if claim_text.strip() != excerpt_text.strip():
            claim_pol, _ = _tokens_pol_neg(claim_text)
            excerpt_pol, excerpt_neg = _tokens_pol_neg(excerpt_text)
            require_dag(
                claim_pol <= excerpt_pol,
                "CLAIM_EXCERPT_MISMATCH",
                f"polarity mismatch for claim {self.claim_id} vs primary excerpt",
            )
            claim_words = _extract_prose_words(claim_text)
            excerpt_words = _extract_prose_words(excerpt_text)
            if self.claim_kind in ("factual", "summary"):
                require_dag(
                    len(claim_words) > 0,
                    "CLAIM_EXCERPT_MISMATCH",
                    f"claim {self.claim_id} lacks non-stopword content tokens",
                )
            if claim_words:
                require_dag(
                    Fraction(len(claim_words & excerpt_words), len(claim_words)) >= Fraction(2, 3),
                    "CLAIM_EXCERPT_MISMATCH",
                    f"primary excerpt for {self.claim_id} does not ground claim_text",
                )
            if not (excerpt_neg <= claim_pol):
                require_dag(
                    self.primary_start_byte is None,
                    "CLAIM_EXCERPT_MISMATCH",
                    f"negation mismatch in primary excerpt for claim {self.claim_id}",
                )
                clean_match = False
                negated_match = False
                sentences = _split_sentences(excerpt_text)
                for idx, s in enumerate(sentences):
                    s_nums = set(_extract_numeric_tokens(s))
                    s_spelled = {tok for tok, _ in _extract_spelled_number_tokens(s)}
                    s_words = _extract_prose_words(s)
                    s_matches = (
                        all(nt in s_nums for nt in claim_nums)
                        and all(st in s_spelled or (sd is not None and sd in s_nums) for st, sd in claim_spelled)
                        and all(_code_token_in_text(ct, s) for ct in claim_code_toks)
                        and (not claim_words or Fraction(len(claim_words & s_words), len(claim_words)) >= Fraction(2, 3))
                    )
                    if s_matches:
                        s_pol, s_neg = _tokens_pol_neg(s)
                        if not (s_neg <= claim_pol):
                            negated_match = True
                        elif claim_pol <= s_pol and not s.rstrip().endswith("?"):
                            if any(
                                _is_short_retraction_sentence(follow_s, claim_pol, claim_words)
                                for follow_s in sentences[idx + 1 :]
                            ):
                                negated_match = True
                                continue
                            clean_match = True
                require_dag(
                    clean_match and not negated_match,
                    "CLAIM_EXCERPT_MISMATCH",
                    f"negation mismatch in primary excerpt for claim {self.claim_id}",
                )

        return {"claim_id": self.claim_id, "claim_text": claim_text, "doc_sha256": actual_doc_sha}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CitationSpan":
        require_dag(isinstance(data, Mapping), "INVALID_SPEC_TYPE", "CitationSpan must be mapping")
        _reject_unknown_keys(data, _CITATION_FIELDS, "CitationSpan")
        require_dag("claim_kind" in data, "MISSING_TRUST_FIELD", "CitationSpan missing required field claim_kind")
        return cls(
            claim_id=data.get("claim_id"),
            start_byte=data.get("start_byte"),
            end_byte=data.get("end_byte"),
            doc_id=data.get("doc_id"),
            url_or_path=data.get("url_or_path"),
            snapshot_sha256=data.get("snapshot_sha256"),
            primary_excerpt_sha256=data.get("primary_excerpt_sha256"),
            source_tier=data.get("source_tier"),
            oracle_class=data.get("oracle_class"),
            novelty_tag=data.get("novelty_tag"),
            claim_kind=data["claim_kind"],
            primary_start_byte=data.get("primary_start_byte"),
            primary_end_byte=data.get("primary_end_byte"),
        )


def reverse_sorted_citation_spans(spans: Sequence[CitationSpan]) -> list[CitationSpan]:
    """Sort spans in reverse `(end_byte, start_byte)` order and reject overlaps."""
    ordered = sorted(spans, key=lambda s: (-s.end_byte, -s.start_byte, s.claim_id))
    prev_start: int | None = None
    for sp in ordered:
        if prev_start is not None and sp.end_byte > prev_start:
            raise ResearchDagError(
                "OVERLAPPING_CITATION_SPAN",
                f"overlapping spans detected around {sp.claim_id} ({sp.start_byte}..{sp.end_byte})",
            )
        prev_start = sp.start_byte
    return ordered


def insert_reverse_citation_markers(report_text: str, spans: Sequence[CitationSpan]) -> str:
    """Splice `[claim_id]` citation markers in reverse byte order (offset-invariant)."""
    _require_str(report_text, "report_text", non_empty=False)
    raw = report_text.encode("utf-8")
    buf = bytearray(raw)
    for sp in reverse_sorted_citation_spans(spans):
        require_dag(sp.end_byte <= len(raw), "INVALID_CITATION_SPAN", f"span {sp.claim_id} out of range")
        try:
            raw[sp.start_byte : sp.end_byte].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResearchDagError(
                "INVALID_CITATION_SPAN",
                f"span {sp.claim_id} slices mid-UTF-8 codepoint",
            ) from exc
        marker = f" [{sp.claim_id}]".encode("utf-8")
        buf[sp.end_byte : sp.end_byte] = marker
    return bytes(buf).decode("utf-8")


@dataclass(frozen=True)
class ConflictNode:
    """Typed primary-source conflict gate forbidding silent majority overrides."""

    conflict_id: str
    claim_topic: str
    evidence_a_doc_id: str
    evidence_b_doc_id: str
    status: str
    resolution_method: str
    reported_in_unresolved_section: bool
    proof_citation_id: str | None = None

    def __post_init__(self) -> None:
        _require_clean_str(self.conflict_id, "conflict_id")
        _require_clean_str(self.claim_topic, "claim_topic")
        _require_clean_str(self.evidence_a_doc_id, "evidence_a_doc_id")
        _require_clean_str(self.evidence_b_doc_id, "evidence_b_doc_id")
        require_dag(
            self.evidence_a_doc_id != self.evidence_b_doc_id,
            "CONFLICT_SAME_DOCUMENT",
            f"conflict {self.conflict_id} must cite two distinct documents",
        )
        require_dag(self.status in VALID_CONFLICT_STATUSES, "INVALID_CONFLICT_STATUS", f"bad status: {self.status!r}")
        _require_bool(self.reported_in_unresolved_section, "reported_in_unresolved_section")

        if self.resolution_method == "SILENT_MAJORITY_OVERRIDE":
            raise ResearchDagError(
                "SILENT_MAJORITY_OVERRIDE_FORBIDDEN",
                f"conflict {self.conflict_id} attempted silent majority override",
            )
        if self.status == "VERIFIED":
            raise ResearchDagError(
                "CONFLICT_MARKED_VERIFIED",
                f"conflict {self.conflict_id} cannot be marked VERIFIED without resolving contradiction",
            )
        if self.status == "UNRESOLVED":
            require_dag(
                self.resolution_method == "UNRESOLVED_EXPLICIT",
                "INVALID_RESOLUTION_METHOD",
                f"unresolved conflict {self.conflict_id} must use UNRESOLVED_EXPLICIT",
            )
            require_dag(
                self.reported_in_unresolved_section,
                "CONFLICT_SILENTLY_DROPPED",
                f"unresolved conflict {self.conflict_id} missing from Unresolved section",
            )
            require_dag(
                self.proof_citation_id is None,
                "UNEXPECTED_CONFLICT_PROOF",
                f"unresolved conflict {self.conflict_id} must not set proof_citation_id",
            )
        else:
            require_dag(
                self.resolution_method == "PRIMARY_PROOF_SUPERSEDES",
                "INVALID_RESOLUTION_METHOD",
                f"resolved conflict {self.conflict_id} requires PRIMARY_PROOF_SUPERSEDES",
            )
            _require_clean_str(self.proof_citation_id, "proof_citation_id")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ConflictNode":
        require_dag(isinstance(data, Mapping), "INVALID_SPEC_TYPE", "ConflictNode must be mapping")
        _reject_unknown_keys(data, _CONFLICT_FIELDS, "ConflictNode")
        return cls(
            conflict_id=data.get("conflict_id"),
            claim_topic=data.get("claim_topic"),
            evidence_a_doc_id=data.get("evidence_a_doc_id"),
            evidence_b_doc_id=data.get("evidence_b_doc_id"),
            status=data.get("status"),
            resolution_method=data.get("resolution_method"),
            reported_in_unresolved_section=data.get("reported_in_unresolved_section"),
            proof_citation_id=data.get("proof_citation_id"),
        )


@dataclass(frozen=True)
class GapHandoff:
    """Explicit gap preservation record for cancelled/exhausted/failed sub-tracks."""

    track_id: str
    status: str
    remaining_gaps: tuple[str, ...]
    handoff_reason: str
    followup_pass_count: int = 0

    def __post_init__(self) -> None:
        _require_clean_str(self.track_id, "track_id")
        require_dag(self.status in VALID_TRACK_STATUSES, "INVALID_TRACK_STATUS", f"bad status: {self.status!r}")
        require_dag(type(self.remaining_gaps) is tuple, "INVALID_GAPS_TYPE", "remaining_gaps must be tuple")
        for g in self.remaining_gaps:
            _require_clean_str(g, "remaining_gap")
        _require_clean_str(self.handoff_reason, "handoff_reason")
        _require_int(self.followup_pass_count, "followup_pass_count", min_value=0)
        require_dag(
            self.followup_pass_count <= MAX_FOLLOWUP_PASSES,
            "FOLLOWUP_PASS_LIMIT_EXCEEDED",
            f"followup_pass_count={self.followup_pass_count} > {MAX_FOLLOWUP_PASSES}",
        )
        if self.status != "COMPLETED":
            require_dag(
                len(self.remaining_gaps) > 0,
                "STRAGGLER_MISSING_GAP_HANDOFF",
                f"track {self.track_id} ({self.status}) must record non-empty remaining_gaps",
            )
        else:
            require_dag(
                len(self.remaining_gaps) == 0,
                "COMPLETED_TRACK_HAS_GAPS",
                f"COMPLETED track {self.track_id} must not declare remaining_gaps",
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GapHandoff":
        require_dag(isinstance(data, Mapping), "INVALID_SPEC_TYPE", "GapHandoff must be mapping")
        _reject_unknown_keys(data, _HANDOFF_FIELDS, "GapHandoff")
        raw_gaps = data.get("remaining_gaps")
        require_dag(isinstance(raw_gaps, (list, tuple)), "INVALID_GAPS_TYPE", "remaining_gaps must be list or tuple")
        return cls(
            track_id=data.get("track_id"),
            status=data.get("status"),
            remaining_gaps=tuple(raw_gaps),
            handoff_reason=data.get("handoff_reason"),
            followup_pass_count=data.get("followup_pass_count", 0),
        )


def _is_rtl_char(cp: int) -> bool:
    return cp not in _ALL_BIDI_CONTROLS and unicodedata.bidirectional(chr(cp)) in ("R", "AL")


def _parse_line_height_fraction(raw_val: str) -> Fraction | None:
    token = raw_val.strip().lower().split()[0].strip(";")
    if token.endswith("%") and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", token[:-1]):
        return Fraction(token[:-1]) / 100
    if token.endswith(("rem", "em")):
        num = token[:-3] if token.endswith("rem") else token[:-2]
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", num):
            return Fraction(num)
    if token.endswith("px") and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", token[:-2]):
        return Fraction(token[:-2]) / 16
    if token.endswith("pt") and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", token[:-2]):
        return Fraction(token[:-2]) / 12
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", token):
        return Fraction(token)
    return None


def _is_zero_or_normal_spacing(raw_val: str) -> bool:
    token = raw_val.strip().lower().split()[0].strip(";")
    if token in ("normal", "0", "inherit", "initial"):
        return True
    m = re.fullmatch(r"([+-]?[0-9]+(?:\.[0-9]+)?)(?:px|em|rem|ch|%)", token)
    if m is not None:
        return Fraction(m.group(1)) == 0
    return False


def _scan_css_declarations(body: str, lineno: int, findings: list[dict[str, Any]]) -> None:
    for ls_m in _LETTER_SPACING_RE.finditer(body):
        if not _is_zero_or_normal_spacing(ls_m.group(1)):
            findings.append({
                "code": "RTL_CURSIVE_LETTER_SPACING",
                "line": lineno,
                "col": 1,
                "detail": f"non-normal letter-spacing breaks cursive joins: {ls_m.group(1).strip()}",
            })
    for lh_m in _LINE_HEIGHT_RE.finditer(body):
        raw_lh = lh_m.group(1).strip().lower()
        tok_lh = raw_lh.split()[0].strip(";") if raw_lh else ""
        lh_q = _parse_line_height_fraction(lh_m.group(1))
        if lh_q is None:
            if tok_lh not in ("normal", "inherit", "initial"):
                findings.append({
                    "code": "RTL_LINE_HEIGHT_TOO_TIGHT",
                    "line": lineno,
                    "col": 1,
                    "detail": f"unverified line-height {lh_m.group(1).strip()} clips RTL diacritics",
                })
        elif lh_q < Fraction(6, 5):
            findings.append({
                "code": "RTL_LINE_HEIGHT_TOO_TIGHT",
                "line": lineno,
                "col": 1,
                "detail": f"line-height {_fmt_q(lh_q)} < 6/5 clips RTL diacritics",
            })
    has_phys = _PHYSICAL_PROP_RE.search(body) is not None
    if not has_phys:
        for fs_m in _FOUR_SIDE_SHORTHAND_RE.finditer(body):
            vals = [v.strip().lower() for v in fs_m.group(1).split() if v.strip()]
            if len(vals) == 4 and vals[1] != vals[3]:
                has_phys = True
                break
    if has_phys:
        findings.append({
            "code": "RTL_PHYSICAL_CSS_PROPERTY",
            "line": lineno,
            "col": 1,
            "detail": "use CSS logical *-inline properties instead of left/right in RTL rules",
        })


class _ScopedRtlHtmlParser(HTMLParser):
    """Scoped HTML stack analyzer ensuring per-element `dir=rtl` and `<bdi>`/`unicode-bidi: isolate`."""

    _VOID_TAGS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"})

    def __init__(self, isolate_selectors: set[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.isolate_selectors = isolate_selectors
        self.stack: list[tuple[str, bool, bool, bool]] = []
        self.raw_mode_tag: str | None = None
        self.style_blocks: list[tuple[int, str]] = []
        self.inline_styles: list[tuple[int, str, bool, bool]] = []
        self.missing_dir_lines: list[int] = []
        self.unisolated_ltr_lines: list[int] = []
        self.saw_rtl_in_html = False
        self.saw_rtl_dir_attr = False

    def _matches_isolate_selector(self, tag: str, attrs: dict[str, str]) -> bool:
        if tag in self.isolate_selectors:
            return True
        el_id = attrs.get("id", "").strip()
        if el_id and f"#{el_id}" in self.isolate_selectors:
            return True
        for cls in attrs.get("class", "").split():
            if f".{cls}" in self.isolate_selectors:
                return True
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t_low = tag.lower()
        if t_low in ("style", "script"):
            self.raw_mode_tag = t_low
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        parent_rtl = self.stack[-1][1] if self.stack else False
        parent_iso = self.stack[-1][2] if self.stack else False
        parent_ltr = self.stack[-1][3] if self.stack else False

        dir_val = attr_map.get("dir", "").strip().lower()
        style_val = attr_map.get("style", "")
        self_declares_rtl = dir_val == "rtl" or _DIR_RTL_DECL_RE.search(style_val) is not None
        if self_declares_rtl:
            in_rtl = True
            in_ltr = False
            self.saw_rtl_dir_attr = True
        elif dir_val in ("ltr", "auto"):
            in_rtl = False
            in_ltr = dir_val == "ltr"
        else:
            in_rtl = parent_rtl
            in_ltr = parent_ltr

        if t_low == "bdi":
            is_iso = True
        elif self_declares_rtl:
            is_iso = False
        else:
            self_iso = _CSS_ISOLATE_RE.search(style_val) is not None or self._matches_isolate_selector(t_low, attr_map)
            is_iso = parent_iso or self_iso
        lineno, _ = self.getpos()
        if style_val.strip():
            self.inline_styles.append((lineno, style_val, in_rtl, in_ltr))
        if t_low not in self._VOID_TAGS:
            self.stack.append((t_low, in_rtl, is_iso, in_ltr))

    def handle_endtag(self, tag: str) -> None:
        t_low = tag.lower()
        if self.raw_mode_tag == t_low:
            self.raw_mode_tag = None
            return
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx][0] == t_low:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self.raw_mode_tag == "style":
            lineno, _ = self.getpos()
            self.style_blocks.append((lineno, data))
            return
        if self.raw_mode_tag == "script":
            return
        in_rtl = self.stack[-1][1] if self.stack else False
        is_iso = self.stack[-1][2] if self.stack else False
        lineno, _ = self.getpos()
        has_rtl_chars = any(_is_rtl_char(ord(ch)) for ch in data)
        if has_rtl_chars:
            self.saw_rtl_in_html = True
            if not in_rtl:
                self.missing_dir_lines.append(lineno)
        if (in_rtl or has_rtl_chars) and not is_iso and _UNISOLATED_LTR_RE.search(data) is not None:
            self.unisolated_ltr_lines.append(lineno)


def _extract_isolate_selectors(css_text: str) -> set[str]:
    clean_css = _CSS_COMMENT_RE.sub(" ", re.sub(r"<[^>]+>", " ", css_text))
    sels: set[str] = set()
    for m in _GENERIC_CSS_BLOCK_RE.finditer(clean_css):
        if _CSS_ISOLATE_RE.search(m.group("body")) is not None:
            for part in m.group("sel").split(","):
                tok = part.strip().split()[-1] if part.strip() else ""
                if re.fullmatch(r"(?:[.#][A-Za-z_-][A-Za-z0-9_-]*|[a-z][a-z0-9-]*)", tok):
                    sels.add(tok.lower())
    return sels


def _is_legit_rtl_diacritic(line: str, idx: int) -> bool:
    pos = idx - 1
    while (
        pos >= 0
        and unicodedata.category(line[pos]) in ("Mn", "Mc", "Me")
        and unicodedata.name(line[pos], "").startswith(_RTL_DIACRITIC_PREFIXES)
    ):
        pos -= 1
    return (
        unicodedata.name(line[idx], "").startswith(_RTL_DIACRITIC_PREFIXES)
        and pos >= 0
        and _is_rtl_char(ord(line[pos]))
    )


def _is_allowed_rtl_text_char(ch: str) -> bool:
    cp = ord(ch)
    if _is_printable_ascii_or_ws(cp):
        return True
    cat = unicodedata.category(ch)
    if cat not in _RTL_TEXT_ALLOWED_CATEGORIES:
        return False
    return unicodedata.name(ch, "").startswith(_RTL_SCRIPT_PREFIXES)


def check_rtl_bidi_safety(text_or_css: str) -> dict[str, Any]:
    """Check Trojan-Source BiDi controls (`U+061C`, `U+200E`, `U+200F`, `U+202A..202E`, `U+2066..2069`) & scoped RTL HTML/CSS allowlist."""
    _require_str(text_or_css, "text_or_css", non_empty=False)
    findings: list[dict[str, Any]] = []
    saw_rtl_script = False

    for lineno, line in enumerate(re.split(r"\r\n|\n|\r", text_or_css), start=1):
        line_isolates: list[int] = []
        for col, ch in enumerate(line, start=1):
            cp = ord(ch)
            if _is_rtl_char(cp):
                saw_rtl_script = True
            if cp in _OVERRIDE_BIDI:
                findings.append({
                    "code": "TROJAN_SOURCE_BIDI_OVERRIDE",
                    "line": lineno,
                    "col": col,
                    "detail": f"explicit BiDi override/embedding U+{cp:04X}",
                })
            elif cp in _MARK_BIDI:
                findings.append({
                    "code": "TROJAN_SOURCE_BIDI_CONTROL",
                    "line": lineno,
                    "col": col,
                    "detail": f"directional BiDi control mark U+{cp:04X}",
                })
            elif cp in _ISOLATE_OPEN:
                line_isolates.append(cp)
                findings.append({
                    "code": "TROJAN_SOURCE_BIDI_ISOLATE",
                    "line": lineno,
                    "col": col,
                    "detail": f"BiDi isolate opener U+{cp:04X}",
                })
            elif cp == _ISOLATE_CLOSE:
                findings.append({
                    "code": "TROJAN_SOURCE_BIDI_ISOLATE",
                    "line": lineno,
                    "col": col,
                    "detail": "BiDi isolate terminator U+2069",
                })
                if not line_isolates:
                    findings.append({
                        "code": "UNMATCHED_BIDI_ISOLATE",
                        "line": lineno,
                        "col": col,
                        "detail": "stray BiDi PDI U+2069 without matching isolate opener on line",
                    })
                else:
                    line_isolates.pop()
            elif _hidden_unicode_code(cp) == "TROJAN_SOURCE_HIDDEN_UNICODE":
                findings.append({
                    "code": "TROJAN_SOURCE_HIDDEN_UNICODE",
                    "line": lineno,
                    "col": col,
                    "detail": f"hidden/zero-width/tag/unassigned/PUA Unicode U+{cp:04X}",
                })
            elif unicodedata.category(ch) in ("Mn", "Mc", "Me") and not _is_legit_rtl_diacritic(line, col - 1):
                findings.append({
                    "code": "CONFUSABLE_OR_COMBINING_MARK",
                    "line": lineno,
                    "col": col,
                    "detail": f"non-RTL combining mark U+{cp:04X}",
                })
            elif unicodedata.category(ch) not in ("Mn", "Mc", "Me") and not _is_allowed_rtl_text_char(ch):
                findings.append({
                    "code": "DISALLOWED_NON_RTL_CHAR",
                    "line": lineno,
                    "col": col,
                    "detail": f"character outside dedicated RTL script allowlist U+{cp:04X}",
                })
        if line_isolates:
            findings.append({
                "code": "UNMATCHED_BIDI_ISOLATE",
                "line": lineno,
                "col": len(line),
                "detail": "unclosed BiDi isolate (U+2066..U+2068) at end of line",
            })

    has_markup = _HTML_TAG_RE.search(text_or_css) is not None
    css_source = text_or_css
    inline_styles: list[tuple[int, str, bool, bool]] = []
    saw_rtl_attr = False

    if has_markup:
        iso_sels = _extract_isolate_selectors(text_or_css)
        parser = _ScopedRtlHtmlParser(iso_sels)
        parser.feed(text_or_css)
        parser.close()
        saw_rtl_attr = parser.saw_rtl_dir_attr
        inline_styles = parser.inline_styles
        for ln in parser.missing_dir_lines:
            findings.append({
                "code": "MISSING_DIR_RTL",
                "line": ln,
                "col": 1,
                "detail": "RTL script HTML block lacks dir=\"rtl\" or CSS direction: rtl",
            })
        for ln in parser.unisolated_ltr_lines:
            findings.append({
                "code": "UNISOLATED_EMBEDDED_LTR_IN_RTL",
                "line": ln,
                "col": 1,
                "detail": "embedded LTR number/URL in RTL markup without <bdi> or unicode-bidi: isolate",
            })
        css_source = "\n".join(blk for _, blk in parser.style_blocks)

    clean_css = _CSS_COMMENT_RE.sub(" ", css_source)
    css_blocks = list(_GENERIC_CSS_BLOCK_RE.finditer(clean_css))
    has_rtl_css_rule = any(
        _DIR_RTL_DECL_RE.search(m.group("body")) is not None or _RTL_CSS_SEL_RE.search(m.group("sel")) is not None
        for m in css_blocks
    )
    has_rtl_context = saw_rtl_script or saw_rtl_attr or has_rtl_css_rule or (_RTL_ATTR_OR_PROP_RE.search(text_or_css) is not None)

    for ln, style_body, elem_rtl, elem_ltr in inline_styles:
        if elem_rtl or (has_rtl_context and not elem_ltr):
            _scan_css_declarations(style_body, ln, findings)

    for m in css_blocks:
        body = m.group("body")
        sel = m.group("sel")
        is_rtl_rule = _DIR_RTL_DECL_RE.search(body) is not None or _RTL_CSS_SEL_RE.search(sel) is not None
        is_ltr_only = _LTR_CSS_SEL_RE.search(sel) is not None and not is_rtl_rule
        if is_rtl_rule or (has_rtl_context and not is_ltr_only):
            lineno = clean_css.count("\n", 0, m.start()) + 1
            _scan_css_declarations(body, lineno, findings)

    gate_reasons = sorted({f["code"] for f in findings})
    passed = len(findings) == 0
    return {
        "passed": passed,
        "verdict": "PASS" if passed else "FAIL",
        "finding_count": len(findings),
        "findings": findings,
        "gate_reasons": gate_reasons,
    }


def _match_lean_char_literal_end(source: str, i: int, n: int) -> int | None:
    if i + 2 < n and source[i + 1] not in ("\\", "'", "\n") and source[i + 2] == "'":
        return i + 3
    if i + 3 < n and source[i + 1] == "\\":
        if source[i + 3] == "'" and source[i + 2] != "\n":
            return i + 4
        esc = source[i + 2]
        if esc == "x" and i + 5 < n and source[i + 5] == "'" and all(c in _LEAN_HEX_CHARS for c in source[i + 3 : i + 5]):
            return i + 6
        if esc == "u" and i + 7 < n and source[i + 7] == "'" and all(c in _LEAN_HEX_CHARS for c in source[i + 3 : i + 7]):
            return i + 8
    return None


def _is_lean_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "'")


def _strip_comments_and_cr_meta(source_text: str, *, strict_init_only: bool = False) -> tuple[dict[str, Any], bool]:
    """`runner-strips`: normalize CRs and strip comments/literals preserving Lean 4 `{...}` interpolations."""
    _require_str(source_text, "source_text", non_empty=False)
    cr_count = source_text.count("\r")
    normalized = source_text.replace("\r\n", "\n").replace("\r", "\n")

    out: list[str] = []
    i = 0
    n = len(normalized)
    block_depth = 0
    in_str = False
    in_interp = False
    pending_interp = False
    pending_ambig = False
    saw_ambig_interp = False
    raw_hashes = -1
    interp_stack: list[int] = []
    in_ident = False

    while i < n:
        ch = normalized[i]
        nxt = normalized[i + 1] if i + 1 < n else ""

        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                out.append("  ")
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        if raw_hashes >= 0:
            close_seq = '"' + ("#" * raw_hashes)
            if normalized.startswith(close_seq, i):
                out.append(" " * len(close_seq))
                i += len(close_seq)
                raw_hashes = -1
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        if in_str:
            if ch == "\\" and i + 1 < n:
                out.append(" \n" if nxt == "\n" else "  ")
                i += 2
            elif ch == '"':
                in_str = False
                out.append(" ")
                i += 1
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        if in_interp:
            if ch == "\\" and i + 1 < n:
                out.append(" \n" if nxt == "\n" else "  ")
                i += 2
            elif ch == "{":
                interp_stack.append(1)
                in_interp = False
                out.append(" ")
                i += 1
            elif ch == '"':
                in_interp = False
                out.append(" ")
                i += 1
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        if ch == "/" and nxt == "-":
            in_ident = False
            pending_interp = False
            pending_ambig = False
            block_depth = 1
            if i + 2 < n and normalized[i + 2] in ("-", "!"):
                out.append("   ")
                i += 3
            else:
                out.append("  ")
                i += 2
            continue

        if ch == "-" and nxt == "-":
            in_ident = False
            pending_interp = False
            pending_ambig = False
            while i < n and normalized[i] != "\n":
                out.append(" ")
                i += 1
            continue

        if ch.isspace():
            in_ident = False
            out.append(ch)
            i += 1
            continue

        if ch != '"':
            pending_interp = False
            pending_ambig = False

        if interp_stack:
            if ch == "{":
                in_ident = False
                interp_stack[-1] += 1
                out.append(ch)
                i += 1
                continue
            if ch == "}":
                in_ident = False
                interp_stack[-1] -= 1
                out.append(ch)
                i += 1
                if interp_stack[-1] == 0:
                    interp_stack.pop()
                    in_interp = True
                continue

        if ch == "#" and not in_ident and i + 1 < n and (normalized[i + 1].isalpha() or normalized[i + 1] == "_"):
            j = i + 1
            while j < n and _is_lean_ident_char(normalized[j]):
                if normalized[j] == "'" and _match_lean_char_literal_end(normalized, j, n) is not None:
                    break
                if normalized[j] == "r":
                    k = j + 1
                    while k < n and normalized[k] == "#":
                        k += 1
                    if k < n and normalized[k] == '"':
                        break
                j += 1
            if j < n and normalized[j] == "!":
                j += 1
            out.append(normalized[i:j])
            in_ident = False
            i = j
            continue

        if ch == '"':
            if pending_interp:
                in_interp = True
                if pending_ambig:
                    saw_ambig_interp = True
                pending_interp = False
                pending_ambig = False
            else:
                in_str = True
            in_ident = False
            out.append(" ")
            i += 1
            continue

        if ch == "«":
            in_ident = False
            end_g = normalized.find("»", i + 1)
            require_dag(end_g != -1, "UNTERMINATED_GUILLEMET", "unclosed French guillemet « identifier in source")
            inner = normalized[i + 1 : end_g]
            if _LEAN_SIMPLE_GUILLEMET_RE.match(inner) is not None:
                out.append(normalized[i : end_g + 1])
            else:
                out.append(" " + "".join("\n" if c == "\n" else " " for c in inner) + " ")
            i = end_g + 1
            continue

        if ch == "'" and not in_ident:
            char_end = _match_lean_char_literal_end(normalized, i, n)
            if char_end is not None:
                out.append(" \n " if normalized[i + 1] == "\n" else " " * (char_end - i))
                i = char_end
                continue

        ident_prev = in_ident or (i > 0 and normalized[i - 1] == ".")
        if ch == "r" and not ident_prev:
            j = i + 1
            while j < n and normalized[j] == "#":
                j += 1
            if j < n and normalized[j] == '"':
                in_ident = False
                raw_hashes = j - (i + 1)
                out.append(" " * (j - i + 1))
                i = j + 1
                continue

        if not ident_prev and (ch.isalpha() or ch == "_"):
            w_end = i + 1
            while w_end < n and (normalized[w_end].isalnum() or normalized[w_end] in ("_", "'")):
                w_end += 1
            word = normalized[i:w_end]
            nxt_ch = normalized[w_end] if w_end < n else ""
            if nxt_ch == "!":
                k_ws = w_end + 1
                while k_ws < n and normalized[k_ws] in (" ", "\t"):
                    k_ws += 1
                has_quote = k_ws < n and normalized[k_ws] == '"'
                if strict_init_only:
                    if word in _LEAN_INIT_RESERVED_INTERP_WORDS:
                        pending_interp = True
                elif word in _LEAN_INTERP_WORDS or has_quote:
                    pending_interp = True
                    pending_ambig = word not in _LEAN_INIT_RESERVED_INTERP_WORDS
                in_ident = True
                out.append(normalized[i : w_end + 1])
                i = w_end + 1
                continue
            if not strict_init_only and nxt_ch not in (".", "'", "!", "?") and word in _LEAN_INTERP_WORDS:
                pending_interp = True
                pending_ambig = True
            in_ident = True
            out.append(word)
            i = w_end
            continue

        in_ident = _is_lean_ident_char(ch)
        out.append(ch)
        i += 1

    require_dag(block_depth == 0, "UNTERMINATED_BLOCK_COMMENT", "unclosed /- block comment in source")
    require_dag(raw_hashes < 0, "UNTERMINATED_RAW_STRING", "unclosed raw string literal in source")
    require_dag(not in_str and not in_interp and not interp_stack, "UNTERMINATED_STRING", "unclosed string literal in source")

    raw_cleaned = "".join(out)

    def _norm_guillemet(m: re.Match[str]) -> str:
        text = m.string
        s, e = m.start(), m.end()
        lp = " " if s > 0 and _is_lean_ident_char(text[s - 1]) else ""
        rp = " " if e < len(text) and _is_lean_ident_char(text[e]) else ""
        return lp + m.group(1) + rp

    cleaned = _LEAN_GUILLEMET_RE.sub(_norm_guillemet, raw_cleaned)
    return {"cleaned_text": cleaned, "saw_cr": cr_count > 0, "cr_count": cr_count}, saw_ambig_interp


def strip_comments_and_cr(source_text: str) -> dict[str, Any]:
    """`runner-strips`: normalize CRs and strip comments/literals preserving Lean 4 `{...}` interpolations."""
    res, _ = _strip_comments_and_cr_meta(source_text, strict_init_only=False)
    return res


def _require_nofollow_flags() -> tuple[int, int]:
    o_nofollow = getattr(os, "O_NOFOLLOW", None)
    o_dir = getattr(os, "O_DIRECTORY", None)
    require_dag(
        type(o_nofollow) is int and o_nofollow != 0 and type(o_dir) is int and o_dir != 0,
        "OUTSIDE_GUARD_PLATFORM_UNSUPPORTED",
        "OS must support O_NOFOLLOW and O_DIRECTORY",
    )
    return o_nofollow, o_dir


def _is_symlink_at(dir_fd: int, name: str) -> bool:
    mode = 0
    try:
        mode = os.lstat(name, dir_fd=dir_fd).st_mode
    except OSError:
        mode = 0
    return stat.S_ISLNK(mode)


def _open_dir_nofollow(dir_path: Path) -> tuple[bool, str, int | None]:
    """Walk every ancestor component of `dir_path` with `O_DIRECTORY | O_NOFOLLOW`."""
    try:
        o_nofollow, o_dir = _require_nofollow_flags()
    except ResearchDagError as exc:
        return False, exc.code, None

    raw_str = str(dir_path)
    if not raw_str or "\x00" in raw_str or "\n" in raw_str or "\r" in raw_str:
        return False, "OUTSIDE_GUARD_INVALID_PATH", None

    if dir_path.is_absolute():
        parts = dir_path.parts[1:]
        if any(p in ("..", "") for p in parts):
            return False, "OUTSIDE_GUARD_PATH_TRAVERSAL", None
    else:
        cwd = Path(os.getcwd())
        rel_parts = [p for p in dir_path.parts if p != "."]
        if any(p == ".." for p in rel_parts):
            return False, "OUTSIDE_GUARD_PATH_TRAVERSAL", None
        parts = cwd.parts[1:] + tuple(rel_parts)

    cur_fd = os.open("/", os.O_RDONLY | o_dir | o_nofollow)
    close_on_exit = True
    try:
        for seg in parts:
            if seg == ".":
                continue
            try:
                nxt_fd = os.open(seg, os.O_RDONLY | o_dir | o_nofollow, dir_fd=cur_fd)
            except OSError as exc:
                if exc.errno == errno.ELOOP or _is_symlink_at(cur_fd, seg):
                    return False, "OUTSIDE_GUARD_SYMLINK_ESCAPE", None
                return False, f"OUTSIDE_GUARD_ROOT_ERROR:{errno.errorcode.get(exc.errno, 'OS')}", None
            os.close(cur_fd)
            cur_fd = nxt_fd
        close_on_exit = False
        return True, "OK", cur_fd
    finally:
        if close_on_exit:
            os.close(cur_fd)


def _canonicalize_rel_parts(rel_path: str | Path) -> tuple[bool, str, list[str]]:
    rel_str = str(rel_path) if isinstance(rel_path, Path) else rel_path
    if (
        type(rel_str) is not str
        or len(rel_str) == 0
        or "\x00" in rel_str
        or "\n" in rel_str
        or "\r" in rel_str
        or _first_non_ascii_or_control_code(rel_str) is not None
    ):
        return False, "OUTSIDE_GUARD_INVALID_PATH", []
    if rel_str.startswith("/") or os.path.isabs(rel_str) or "\\" in rel_str:
        return False, "OUTSIDE_GUARD_OUT_OF_TREE", []
    raw_parts = [p for p in rel_str.split("/") if p != ""]
    if any(p == ".." for p in raw_parts):
        return False, "OUTSIDE_GUARD_PATH_TRAVERSAL", []
    parts = [p for p in raw_parts if p != "."]
    if not parts:
        return False, "OUTSIDE_GUARD_INVALID_PATH", []
    return True, "OK", parts


def _read_fd_bounded(fd: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = os.read(fd, _READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_READ_BYTES:
            raise ResearchDagError("FILE_TOO_LARGE", f"file exceeds {MAX_READ_BYTES} byte limit")
        chunks.append(chunk)
    return b"".join(chunks)


def _open_contained_nofollow(repo_root: Path, rel_path: str | Path) -> tuple[bool, str, bytes | None, str]:
    """`outside-guard`: OS-level ancestor-to-leaf O_NOFOLLOW walk rejecting traversal & symlinks."""
    ok_p, p_code, parts = _canonicalize_rel_parts(rel_path)
    if not ok_p:
        return False, p_code, None, ""
    canon_rel = "/".join(parts)

    ok_root, r_code, cur_fd = _open_dir_nofollow(repo_root)
    if not ok_root or cur_fd is None:
        return False, r_code, None, canon_rel

    o_nofollow, o_dir = _require_nofollow_flags()
    o_nonblock = getattr(os, "O_NONBLOCK", 0)
    try:
        for seg in parts[:-1]:
            seg_st = os.lstat(seg, dir_fd=cur_fd)
            if stat.S_ISLNK(seg_st.st_mode):
                return False, "OUTSIDE_GUARD_SYMLINK_ESCAPE", None, canon_rel
            nxt_fd = os.open(seg, os.O_RDONLY | o_dir | o_nofollow, dir_fd=cur_fd)
            os.close(cur_fd)
            cur_fd = nxt_fd
        file_fd = os.open(parts[-1], os.O_RDONLY | o_nofollow | o_nonblock, dir_fd=cur_fd)
        try:
            st = os.fstat(file_fd)
            if not stat.S_ISREG(st.st_mode):
                return False, "OUTSIDE_GUARD_NON_REGULAR", None, canon_rel
            try:
                data = _read_fd_bounded(file_fd)
            except ResearchDagError as exc:
                return False, exc.code, None, canon_rel
            return True, "OK", data, canon_rel
        finally:
            os.close(file_fd)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            return False, "OUTSIDE_GUARD_SYMLINK_ESCAPE", None, canon_rel
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return False, "OUTSIDE_GUARD_MISSING_FILE", None, canon_rel
        return False, "OUTSIDE_GUARD_OUT_OF_TREE", None, canon_rel
    finally:
        os.close(cur_fd)


def _is_lean_native_false_span(text: str, lo: int, hi: int) -> bool:
    while True:
        while lo != hi and text[lo].isspace():
            lo += 1
        while hi != lo and text[hi - 1].isspace():
            hi -= 1
        if hi - lo >= 7 and text[lo] == "(" and text[hi - 1] == ")":
            lo += 1
            hi -= 1
            continue
        break
    rem = text[lo:hi] if hi - lo <= 10 else ""
    return rem in ("false", "Bool.false")


def _is_lean_safe_config_span(text: str, lo: int, hi: int, match_rparen: dict[int, int]) -> bool:
    while True:
        while lo != hi and text[lo].isspace():
            lo += 1
        while hi != lo and text[hi - 1].isspace():
            hi -= 1
        if match_rparen.get(lo) == hi - 1:
            lo += 1
            hi -= 1
            continue
        break
    if text[lo : lo + 1] != "{" or text[hi - 1 : hi] != "}":
        return False
    body_lo, body_hi = lo + 1, hi - 1
    if text.find("{", body_lo, body_hi) != -1 or text.find("}", body_lo, body_hi) != -1:
        return False
    if _LEAN4_CONFIG_WITH_RE.search(text, body_lo, body_hi) is not None:
        return False
    for m_nv in _LEAN4_CONFIG_NATIVE_RE.finditer(text, body_lo, body_hi):
        if not _is_lean_native_false_span(text, m_nv.start(1), m_nv.end(1)):
            return False
        sep = m_nv.end()
        if sep != body_hi and not _LEAN4_CONFIG_AFTER_COMMA_RE.match(text, sep, body_hi):
            return False
    return True


def _has_lean4_decide_native(cleaned: str) -> bool:
    if "decide" in cleaned:
        n = len(cleaned)
        match_rparen: dict[int, int] = {}
        paren_stack: list[int] = []
        for idx, ch in enumerate(cleaned):
            if ch == "(":
                paren_stack.append(idx)
            elif ch == ")" and paren_stack:
                match_rparen[paren_stack.pop()] = idx

        for m_dec in _LEAN4_DECIDE_KW_RE.finditer(cleaned):
            pos = m_dec.end()
            while True:
                ws = pos
                while ws != n and cleaned[ws].isspace():
                    ws += 1
                if ws == n:
                    break
                ch = cleaned[ws]
                if ch in "+-":
                    m_flag = _LEAN4_FLAG_TOK_RE.match(cleaned, ws)
                    if m_flag is None:
                        break
                    if m_flag.group(0) == "+native":
                        return True
                    pos = m_flag.end()
                    continue
                if ch == "(":
                    close_idx = match_rparen.get(ws)
                    if close_idx is None:
                        break
                    m_pfx = _LEAN4_OPT_PREFIX_RE.match(cleaned, ws + 1, close_idx)
                    if m_pfx is None:
                        break
                    opt_key = m_pfx.group(1)
                    rhs_lo = m_pfx.end()
                    if opt_key == "native" and not _is_lean_native_false_span(cleaned, rhs_lo, close_idx):
                        return True
                    if opt_key == "config" and not _is_lean_safe_config_span(cleaned, rhs_lo, close_idx, match_rparen):
                        return True
                    pos = close_idx + 1
                    continue
                break

    for m_dc in _LEAN4_DECIDE_CONFIG_BIND_RE.finditer(cleaned):
        if any(grp is not None and not _is_lean_native_false_span(grp, 0, len(grp)) for grp in m_dc.groups()):
            return True
    return False


def _scan_cleaned_lean_tokens(
    cleaned: str,
    token_res: list[tuple[str, re.Pattern[str]]],
    reasons: list[str],
    *,
    check_decide_native: bool,
) -> None:
    for tok, rx in token_res:
        if rx.search(cleaned) is not None:
            reasons.append(f"FORBIDDEN_TOKEN_AFTER_STRIP:{tok}")
    if check_decide_native and _has_lean4_decide_native(cleaned):
        reasons.append("FORBIDDEN_TOKEN_AFTER_STRIP:decide_native")


def _scan_lean_source_text(
    src: str,
    token_res: list[tuple[str, re.Pattern[str]]],
    reasons: list[str],
    *,
    check_decide_native: bool = True,
) -> None:
    non_ascii = _first_non_ascii_or_control_code(src)
    if non_ascii is not None:
        reasons.append(non_ascii)
    try:
        stripped, saw_ambig = _strip_comments_and_cr_meta(src, strict_init_only=False)
        stripped_plain = _strip_comments_and_cr_meta(src, strict_init_only=True)[0] if saw_ambig else None
    except ResearchDagError as exc:
        reasons.append(exc.code)
        return
    if stripped["saw_cr"]:
        reasons.append("CRLF_OR_CR_SMUGGLED")
    _scan_cleaned_lean_tokens(stripped["cleaned_text"], token_res, reasons, check_decide_native=check_decide_native)
    if stripped_plain is not None:
        _scan_cleaned_lean_tokens(
            stripped_plain["cleaned_text"], token_res, reasons, check_decide_native=check_decide_native
        )


def _scan_lean_bytes_safe(
    raw: bytes,
    token_res: list[tuple[str, re.Pattern[str]]],
    reasons: list[str],
    *,
    check_decide_native: bool = True,
) -> None:
    try:
        src = raw.decode("utf-8")
    except UnicodeDecodeError:
        reasons.append("INVALID_UTF8_LEAN_SOURCE")
        return
    _scan_lean_source_text(src, token_res, reasons, check_decide_native=check_decide_native)


def _isolated_git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _run_git_cmd(repo_root: Path, args: list[str], *, text: bool = True) -> subprocess.CompletedProcess[Any]:
    try:
        return subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-c", "status.showUntrackedFiles=all", "-C", str(repo_root), *args],
            capture_output=True,
            text=text,
            check=False,
            env=_isolated_git_env(),
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        empty: Any = "" if text else b""
        return subprocess.CompletedProcess(["git", *args], 124, empty, str(exc))


def _verify_git_commit_pin(
    repo_root: Path,
    commit_sha: str,
    key: str,
    reasons: list[str],
    token_res: list[tuple[str, re.Pattern[str]]],
    *,
    check_decide_native: bool = True,
) -> None:
    ok_p, p_code, parts = _canonicalize_rel_parts(key)
    if not ok_p:
        reasons.append(p_code)
        return
    canon_key = "/".join(parts)

    ok_r1, r_code1, r_fd1 = _open_dir_nofollow(repo_root)
    if not ok_r1 or r_fd1 is None:
        reasons.append(r_code1)
        return
    try:
        st_before = os.fstat(r_fd1)
        head_proc = _run_git_cmd(repo_root, ["rev-parse", "--verify", "HEAD"])
        if head_proc.returncode != 0:
            reasons.append("REJUDGE_COMMIT_PIN_UNVERIFIED")
            return
        if not hmac.compare_digest(head_proc.stdout.strip().lower(), commit_sha):
            reasons.append("REJUDGE_FROM_MAIN_TOCTOU_DRIFT")
            return
        status_proc = _run_git_cmd(repo_root, ["status", "--porcelain"])
        if status_proc.returncode != 0 or any(ln.strip() for ln in status_proc.stdout.splitlines()):
            reasons.append("REJUDGE_FROM_MAIN_TOCTOU_DRIFT")
            return
        tracked = _run_git_cmd(repo_root, ["ls-files", "--error-unmatch", "--", canon_key])
        if tracked.returncode != 0:
            reasons.append("REJUDGE_COMMIT_PIN_UNVERIFIED")
            return
        ok, code, raw, _ = _open_contained_nofollow(repo_root, canon_key)
        if not ok or raw is None:
            reasons.append(code)
            return
        cat_proc = _run_git_cmd(repo_root, ["cat-file", "blob", f"{commit_sha}:{canon_key}"], text=False)
        if cat_proc.returncode != 0:
            reasons.append("REJUDGE_COMMIT_PIN_UNVERIFIED")
            return
        if not hmac.compare_digest(canonical_sha256_bytes(cat_proc.stdout), canonical_sha256_bytes(raw)):
            reasons.append("REJUDGE_FROM_MAIN_TOCTOU_DRIFT")
            return
        ok_r2, r_code2, r_fd2 = _open_dir_nofollow(repo_root)
        if not ok_r2 or r_fd2 is None:
            reasons.append(r_code2)
            return
        try:
            st_after = os.fstat(r_fd2)
        finally:
            os.close(r_fd2)
        if (st_before.st_dev, st_before.st_ino) != (st_after.st_dev, st_after.st_ino):
            reasons.append("REJUDGE_FROM_MAIN_TOCTOU_DRIFT")
            return
        if canon_key.endswith(".lean"):
            _scan_lean_bytes_safe(raw, token_res, reasons, check_decide_native=check_decide_native)
    finally:
        os.close(r_fd1)


def verify_proof_harness_integrity(
    *,
    repo_root: Path | None = None,
    referenced_paths: Sequence[str | Path] = (),
    required_checks: Sequence[str] = (),
    executed_checks: Sequence[str] = (),
    stripped_checks: Sequence[str] = (),
    runner_claimed_pass: bool = True,
    baseline_pins: Mapping[str, str] | None = None,
    main_baseline_pins: Mapping[str, str] | None = None,
    spec_sources: Mapping[str, str] | None = None,
    forbidden_tokens: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Verify fused proof-harness guards: `outside-guard`, `runner-strips`, and `rejudge-from-main`."""
    require_dag(repo_root is None or isinstance(repo_root, Path), "INVALID_REPO_ROOT_TYPE", "repo_root must be Path or None")
    require_dag(isinstance(referenced_paths, (list, tuple)), "INVALID_HARNESS_FIELD", "referenced_paths must be list or tuple")
    require_dag(isinstance(required_checks, (list, tuple)), "INVALID_HARNESS_FIELD", "required_checks must be list or tuple")
    require_dag(isinstance(executed_checks, (list, tuple)), "INVALID_HARNESS_FIELD", "executed_checks must be list or tuple")
    require_dag(isinstance(stripped_checks, (list, tuple)), "INVALID_HARNESS_FIELD", "stripped_checks must be list or tuple")
    if forbidden_tokens is not None:
        require_dag(isinstance(forbidden_tokens, (list, tuple)), "INVALID_HARNESS_FIELD", "forbidden_tokens must be list or tuple")
    _require_bool(runner_claimed_pass, "runner_claimed_pass")

    reasons: list[str] = []
    details: dict[str, Any] = {"checked_paths": 0, "checked_pins": 0, "checked_sources": 0}
    file_bytes_cache: dict[str, bytes] = {}
    check_decide_native = forbidden_tokens is None

    if check_decide_native:
        token_res = list(_DEFAULT_LEAN_FORBIDDEN_PATTERNS)
    else:
        token_res = [
            (tok, re.compile(rf"(?<![A-Za-z0-9_]){re.escape(_require_clean_str(tok, 'forbidden_token'))}(?![A-Za-z0-9_])"))
            for tok in forbidden_tokens
        ]

    if referenced_paths:
        require_dag(repo_root is not None, "OUTSIDE_GUARD_MISSING_ROOT", "repo_root required for path checks")
        for ref in referenced_paths:
            ok, code, raw, canon_rel = _open_contained_nofollow(repo_root, ref)
            details["checked_paths"] += 1
            if not ok:
                reasons.append(code)
            elif raw is not None:
                file_bytes_cache[canon_rel] = raw
                if canon_rel.endswith(".lean"):
                    _scan_lean_bytes_safe(raw, token_res, reasons, check_decide_native=check_decide_native)

    if not runner_claimed_pass:
        reasons.append("RUNNER_DID_NOT_PASS")

    req_set = {_require_clean_str(c, "required_check") for c in required_checks}
    exec_set = {_require_clean_str(c, "executed_check") for c in executed_checks}
    strip_set = {_require_clean_str(c, "stripped_check") for c in stripped_checks}
    missing = sorted(req_set - exec_set)
    stripped_req = sorted(strip_set)
    if missing or stripped_req:
        reasons.append("RUNNER_STRIPPED_CORE_CHECKS")
        details["missing_checks"] = missing
        details["stripped_checks"] = stripped_req

    claimed_checks = req_set | exec_set
    if "outside_guard" in claimed_checks or "outside-guard" in claimed_checks:
        if repo_root is None:
            reasons.append("OUTSIDE_GUARD_MISSING_ROOT")
        elif len(referenced_paths) == 0 and not (isinstance(baseline_pins, Mapping) and len(baseline_pins) > 0):
            reasons.append("OUTSIDE_GUARD_UNEXERCISED")

    if "rejudge_from_main" in claimed_checks or "rejudge-from-main" in claimed_checks:
        if repo_root is None:
            reasons.append("REJUDGE_MISSING_REPO_ROOT")
        elif not (isinstance(baseline_pins, Mapping) and isinstance(main_baseline_pins, Mapping) and len(baseline_pins) > 0):
            reasons.append("REJUDGE_UNEXERCISED")

    if spec_sources is not None:
        require_dag(isinstance(spec_sources, Mapping), "INVALID_SPEC_SOURCES_TYPE", "spec_sources must be mapping")
        for label, src in spec_sources.items():
            _require_str(label, "spec_source.label")
            _require_str(src, f"spec_sources[{label}]", non_empty=False)
            details["checked_sources"] += 1
            _scan_lean_source_text(src, token_res, reasons, check_decide_native=check_decide_native)
            ok_p, p_code, parts = _canonicalize_rel_parts(label)
            if not ok_p:
                reasons.append(p_code)
                continue
            if repo_root is not None:
                canon_lbl = "/".join(parts)
                if canon_lbl not in file_bytes_cache:
                    ok, code, raw, _ = _open_contained_nofollow(repo_root, canon_lbl)
                    if not ok or raw is None:
                        reasons.append(code)
                        continue
                    file_bytes_cache[canon_lbl] = raw
                if file_bytes_cache[canon_lbl] != src.encode("utf-8"):
                    reasons.append("SPEC_SOURCE_DISK_MISMATCH")

    if baseline_pins is not None or main_baseline_pins is not None:
        if baseline_pins is None or main_baseline_pins is None:
            reasons.append("REJUDGE_MAIN_PIN_INCOMPLETE")
        else:
            require_dag(isinstance(baseline_pins, Mapping), "INVALID_HARNESS_FIELD", "baseline_pins must be mapping")
            require_dag(isinstance(main_baseline_pins, Mapping), "INVALID_HARNESS_FIELD", "main_baseline_pins must be mapping")
            b_keys = [_require_clean_str(k, "baseline_pin.key") for k in baseline_pins.keys()]
            m_keys = [_require_clean_str(k, "main_baseline_pin.key") for k in main_baseline_pins.keys()]
            b_set = set(b_keys)
            m_set = set(m_keys)
            if len(b_keys) == 0 or len(m_keys) == 0:
                reasons.append("REJUDGE_EMPTY_PINS")
            if b_set != m_set:
                reasons.append("REJUDGE_FROM_MAIN_DRIFT")
            if repo_root is None:
                reasons.append("REJUDGE_MISSING_REPO_ROOT")
            for key in sorted(b_set & m_set):
                b_val = _require_hex(baseline_pins[key], f"baseline_pins[{key}]", (40, 64))
                m_val = _require_hex(main_baseline_pins[key], f"main_baseline_pins[{key}]", (40, 64))
                details["checked_pins"] += 1
                if not hmac.compare_digest(b_val, m_val):
                    reasons.append("REJUDGE_FROM_MAIN_DRIFT")
                elif repo_root is not None:
                    if len(m_val) == 64:
                        ok_p, p_code, parts = _canonicalize_rel_parts(key)
                        if not ok_p:
                            reasons.append(p_code)
                            continue
                        canon_key = "/".join(parts)
                        raw = file_bytes_cache.get(canon_key)
                        if raw is None:
                            ok, code, raw, canon_key = _open_contained_nofollow(repo_root, canon_key)
                            if not ok or raw is None:
                                reasons.append(code)
                                continue
                            file_bytes_cache[canon_key] = raw
                        live_sha = canonical_sha256_bytes(raw)
                        if not hmac.compare_digest(live_sha, m_val):
                            reasons.append("REJUDGE_FROM_MAIN_TOCTOU_DRIFT")
                        if canon_key.endswith(".lean"):
                            _scan_lean_bytes_safe(raw, token_res, reasons, check_decide_native=check_decide_native)
                    else:
                        _verify_git_commit_pin(
                            repo_root, m_val, key, reasons, token_res, check_decide_native=check_decide_native
                        )

    unique_reasons = sorted(set(reasons))
    passed = len(unique_reasons) == 0
    return {
        "passed": passed,
        "verdict": "PASS" if passed else "FAIL",
        "gate_reasons": unique_reasons,
        "details": details,
    }


def compute_dag_coverage_fractions(
    *,
    completed_tracks: int,
    total_tracks: int,
    verified_spans: int,
    total_required_claims: int,
    primary_spans: int,
    total_spans: int,
    total_steps_used: int,
    total_budget_max_steps: int,
) -> dict[str, Fraction]:
    """Compute exact pure-Q Fraction coverage ratios (zero floats, strict bounds)."""
    _require_int(total_tracks, "total_tracks")
    require_dag(total_tracks > 0, "EMPTY_TRACKS", "total_tracks must be > 0")
    _require_int(total_budget_max_steps, "total_budget_max_steps")
    require_dag(total_budget_max_steps > 0, "INVALID_BUDGET_BOUNDS", "total_budget_max_steps must be > 0")
    _require_int(completed_tracks, "completed_tracks", min_value=0, max_value=total_tracks)
    _require_int(total_required_claims, "total_required_claims", min_value=1)
    _require_int(verified_spans, "verified_spans", min_value=0, max_value=total_required_claims)
    _require_int(total_spans, "total_spans", min_value=1)
    _require_int(primary_spans, "primary_spans", min_value=0, max_value=total_spans)
    _require_int(total_steps_used, "total_steps_used", min_value=0, max_value=total_budget_max_steps)

    return {
        "track_completion_ratio": Fraction(completed_tracks, total_tracks),
        "claim_grounding_ratio": Fraction(verified_spans, total_required_claims),
        "primary_source_ratio": Fraction(primary_spans, total_spans),
        "step_budget_utilization": Fraction(total_steps_used, total_budget_max_steps),
    }


def _check_dag_acyclic(nodes: Sequence[str], edges: Sequence[Sequence[str]]) -> None:
    node_set: set[str] = set()
    for n in nodes:
        require_dag(n not in node_set, "DUPLICATE_DAG_NODE", f"duplicate DAG node {n!r}")
        node_set.add(n)
    indeg: dict[str, int] = {n: 0 for n in nodes}
    adj: dict[str, list[str]] = {n: [] for n in nodes}
    seen_edges: set[tuple[str, str]] = set()
    for edge in edges:
        require_dag(
            isinstance(edge, (list, tuple)) and len(edge) == 2,
            "INVALID_DAG_EDGE",
            "each DAG edge must be [src, dst]",
        )
        src = _require_clean_str(edge[0], "edge.src")
        dst = _require_clean_str(edge[1], "edge.dst")
        require_dag(src in node_set and dst in node_set, "UNKNOWN_DAG_NODE", f"edge {src}->{dst} uses unknown node")
        require_dag((src, dst) not in seen_edges, "DUPLICATE_DAG_EDGE", f"duplicate edge {src}->{dst}")
        seen_edges.add((src, dst))
        adj[src].append(dst)
        indeg[dst] += 1

    q = deque(sorted(n for n, d in indeg.items() if d == 0))
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    require_dag(visited == len(node_set), "DAG_CYCLE_DETECTED", "research DAG contains a cycle")


def _extract_primary_doc_bytes(doc_val: Any, doc_id: str) -> bytes:
    if type(doc_val) is bytes:
        return doc_val
    if type(doc_val) is str:
        return _require_str(doc_val, f"primary_docs[{doc_id}]", non_empty=False).encode("utf-8")
    raise ResearchDagError("INVALID_PRIMARY_DOC_TYPE", f"primary_docs[{doc_id}] must be bytes or str")


def _doc_grounds_topic(topic: str, doc_bytes: bytes) -> bool:
    doc_text = doc_bytes.decode("utf-8", errors="replace")
    topic_words = _extract_prose_words(topic)
    topic_nums = set(_extract_numeric_tokens(topic))
    topic_spelled = _extract_spelled_number_tokens(topic)
    topic_code = _extract_code_tokens(topic)
    if not (topic_words or topic_nums or topic_spelled or topic_code):
        return False
    doc_words = _extract_prose_words(doc_text)
    doc_nums = set(_extract_numeric_tokens(doc_text))
    doc_spelled = {tok for tok, _ in _extract_spelled_number_tokens(doc_text)}
    if topic_words and Fraction(len(topic_words & doc_words), len(topic_words)) < Fraction(2, 3):
        return False
    if not (topic_nums <= doc_nums):
        return False
    for sp_tok, sp_d in topic_spelled:
        if sp_tok not in doc_spelled and not (sp_d is not None and sp_d in doc_nums):
            return False
    return all(_code_token_in_text(ct, doc_text) for ct in topic_code)


def _text_claim_signature(text: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    canon = _canonicalize_unicode_text(text)
    _, neg = _tokens_pol_neg(canon)
    cleaned = _INCIDENTAL_LABEL_NUM_RE.sub(" ", canon)
    nums = frozenset(_extract_numeric_tokens(cleaned))
    spelled = frozenset(sd if sd is not None else st for st, sd in _extract_spelled_number_tokens(cleaned))
    code = frozenset(_extract_code_tokens(cleaned))
    return frozenset(neg), nums | spelled, code


def _conflict_evidence_opposes(doc_a_bytes: bytes, doc_b_bytes: bytes, topic: str | None = None) -> bool:
    text_a = _canonicalize_unicode_text(doc_a_bytes.decode("utf-8", errors="replace"))
    text_b = _canonicalize_unicode_text(doc_b_bytes.decode("utf-8", errors="replace"))
    if topic is not None:
        sents_a = [s for s in _split_sentences(text_a) if _doc_grounds_topic(topic, s.encode("utf-8"))]
        sents_b = [s for s in _split_sentences(text_b) if _doc_grounds_topic(topic, s.encode("utf-8"))]
        if not sents_a or not sents_b:
            return False
        text_a = " ".join(sents_a)
        text_b = " ".join(sents_b)
    neg_a, vals_a, code_a = _text_claim_signature(text_a)
    neg_b, vals_b, code_b = _text_claim_signature(text_b)
    return (
        bool(neg_a) != bool(neg_b)
        or (bool(vals_a) and bool(vals_b) and bool(vals_a - vals_b) and bool(vals_b - vals_a))
        or (bool(code_a) and bool(code_b) and bool(code_a - code_b) and bool(code_b - code_a))
    )


def verify_research_dag(
    manifest: Mapping[str, Any],
    primary_docs: Mapping[str, bytes | str],
    *,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Fail-closed pure-stdlib verifier for `aletheia.research_dag.v1` manifests."""
    reasons: list[str] = []
    require_dag(isinstance(manifest, Mapping), "INVALID_MANIFEST_TYPE", "manifest must be mapping")
    require_dag(isinstance(primary_docs, Mapping), "INVALID_PRIMARY_DOCS_TYPE", "primary_docs must be mapping")

    try:
        _reject_unknown_keys(manifest, _MANIFEST_FIELDS, "manifest")
    except ResearchDagError as exc:
        reasons.append(exc.code)

    if manifest.get("schema_version") != SCHEMA_VERSION:
        reasons.append("INVALID_SCHEMA_VERSION")

    if "report_text" not in manifest:
        reasons.append("MISSING_REPORT_TEXT")
        report_text = ""
    else:
        report_text = _require_str(manifest["report_text"], "report_text", non_empty=False)
        if len(report_text.strip()) == 0:
            reasons.append("EMPTY_REPORT_TEXT")
    report_bytes = report_text.encode("utf-8")
    if report_text:
        rep_rtl = check_rtl_bidi_safety(report_text)
        if not rep_rtl["passed"]:
            reasons.extend(rep_rtl["gate_reasons"])
        ascii_rep = _first_non_ascii_or_control_code(report_text)
        if ascii_rep is not None:
            reasons.append(ascii_rep)

    raw_tracks = manifest.get("tracks")
    require_dag(isinstance(raw_tracks, list) and len(raw_tracks) > 0, "EMPTY_TRACKS", "manifest.tracks must be non-empty list")

    budgets: list[SubTrackBudget] = []
    planned_ids: list[str] = []
    track_statuses: dict[str, str] = {}
    for idx, t_item in enumerate(raw_tracks):
        try:
            require_dag(isinstance(t_item, Mapping), "INVALID_TRACK_ITEM", f"tracks[{idx}] must be mapping")
            _reject_unknown_keys(t_item, _SUBTRACK_FIELDS | {"status"}, f"tracks[{idx}]")
            budget = SubTrackBudget.from_dict({k: v for k, v in t_item.items() if k != "status"})
            require_dag(budget.track_id not in track_statuses, "DUPLICATE_TRACK_ID", f"duplicate track {budget.track_id}")
            require_dag("status" in t_item, "MISSING_TRACK_STATUS", f"tracks[{idx}].status required")
            status = _require_str(t_item["status"], f"tracks[{idx}].status")
            require_dag(status in VALID_TRACK_STATUSES, "INVALID_TRACK_STATUS", f"bad track status {status!r}")
            budgets.append(budget)
            planned_ids.append(budget.track_id)
            track_statuses[budget.track_id] = status
        except ResearchDagError as exc:
            reasons.append(exc.code)

    if budgets:
        fan_min = max(b.fan_out_min for b in budgets)
        fan_max = min(b.fan_out_max for b in budgets)
        if not (fan_min <= len(budgets) <= fan_max):
            reasons.append("FAN_OUT_OUT_OF_BOUNDS")
        if len({(b.narrow_mode, b.slow_thinking_cap) for b in budgets}) > 1:
            reasons.append("INCONSISTENT_BUDGET_MODE")

    if "dag_nodes" not in manifest or "dag_edges" not in manifest:
        reasons.append("MISSING_DAG_GRAPH")
    else:
        dag_nodes = manifest["dag_nodes"]
        dag_edges = manifest["dag_edges"]
        try:
            require_dag(isinstance(dag_nodes, list), "INVALID_DAG_NODES", "dag_nodes must be list")
            require_dag(isinstance(dag_edges, list), "INVALID_DAG_EDGES", "dag_edges must be list")
            node_strs = [_require_clean_str(n, "dag_node") for n in dag_nodes]
            for tid in planned_ids:
                require_dag(tid in node_strs, "MISSING_TRACK_DAG_NODE", f"track {tid} absent from dag_nodes")
            _check_dag_acyclic(node_strs, dag_edges)
        except ResearchDagError as exc:
            reasons.append(exc.code)

    raw_handoffs = manifest.get("gap_handoffs", [])
    handoffs_by_track: dict[str, GapHandoff] = {}
    all_remaining_gaps: list[str] = []
    try:
        require_dag(isinstance(raw_handoffs, list), "INVALID_HANDOFFS_TYPE", "gap_handoffs must be list")
        for h_item in raw_handoffs:
            gh = GapHandoff.from_dict(h_item)
            require_dag(gh.track_id not in handoffs_by_track, "DUPLICATE_GAP_HANDOFF", f"duplicate handoff for {gh.track_id}")
            handoffs_by_track[gh.track_id] = gh
            all_remaining_gaps.extend(gh.remaining_gaps)
    except ResearchDagError as exc:
        reasons.append(exc.code)

    for tid, gh in handoffs_by_track.items():
        if tid not in track_statuses:
            reasons.append("UNKNOWN_HANDOFF_TRACK")
        elif track_statuses[tid] == "COMPLETED":
            reasons.append("COMPLETED_TRACK_HANDOFF_FORBIDDEN")

    for tid, st in track_statuses.items():
        if st != "COMPLETED":
            if tid not in handoffs_by_track:
                reasons.append("STRAGGLER_MISSING_GAP_HANDOFF")
            elif handoffs_by_track[tid].status != st:
                reasons.append("HANDOFF_STATUS_MISMATCH")

    if "planned_track_ids" not in manifest:
        reasons.append("MISSING_PLANNED_TRACK_IDS")
    else:
        declared_planned = manifest["planned_track_ids"]
        require_dag(isinstance(declared_planned, list), "INVALID_PLANNED_TRACK_IDS", "planned_track_ids must be list")
        if len(declared_planned) == 0:
            reasons.append("EMPTY_PLANNED_TRACK_IDS")
        seen_planned: set[str] = set()
        for p_id in declared_planned:
            try:
                p_str = _require_clean_str(p_id, "planned_track_id")
                require_dag(p_str not in seen_planned, "DUPLICATE_PLANNED_TRACK_ID", f"duplicate planned_track_id {p_str}")
                seen_planned.add(p_str)
                if p_str not in track_statuses:
                    reasons.append("SILENT_DROPPED_TRACK")
            except ResearchDagError as exc:
                reasons.append(exc.code)
        for tid in track_statuses:
            if tid not in seen_planned:
                reasons.append("UNPLANNED_TRACK_ID")

    if "citations" not in manifest:
        reasons.append("MISSING_CITATIONS")
        raw_spans: list[Any] = []
    else:
        raw_spans = manifest["citations"]
        require_dag(isinstance(raw_spans, list), "INVALID_CITATIONS_TYPE", "citations must be list")
        if len(raw_spans) == 0:
            reasons.append("EMPTY_CITATIONS")

    spans: list[CitationSpan] = []
    verified_spans_by_id: dict[str, CitationSpan] = {}
    cited_doc_ids: set[str] = set()
    doc_meta_by_id: dict[str, tuple[str, str, str]] = {}
    seen_claim_ids: set[str] = set()
    for c_item in raw_spans:
        try:
            sp = CitationSpan.from_dict(c_item)
            require_dag(sp.claim_id not in seen_claim_ids, "DUPLICATE_CLAIM_ID", f"duplicate claim_id {sp.claim_id}")
            seen_claim_ids.add(sp.claim_id)
            spans.append(sp)
            meta = (sp.snapshot_sha256, sp.url_or_path, sp.source_tier)
            if sp.doc_id in doc_meta_by_id and doc_meta_by_id[sp.doc_id] != meta:
                reasons.append("INCONSISTENT_DOC_METADATA")
            else:
                doc_meta_by_id[sp.doc_id] = meta
            if sp.doc_id not in primary_docs:
                reasons.append("MISSING_PRIMARY_DOCUMENT")
            else:
                p_bytes = _extract_primary_doc_bytes(primary_docs[sp.doc_id], sp.doc_id)
                sp.verify_against_bytes(report_bytes, p_bytes)
                verified_spans_by_id[sp.claim_id] = sp
                cited_doc_ids.add(sp.doc_id)
        except ResearchDagError as exc:
            reasons.append(exc.code)

    try:
        reverse_sorted_citation_spans(spans)
    except ResearchDagError as exc:
        reasons.append(exc.code)

    for doc_id, doc_val in primary_docs.items():
        try:
            _require_clean_str(doc_id, "primary_doc.id")
            p_bytes = _extract_primary_doc_bytes(doc_val, str(doc_id))
            ascii_doc = _first_non_ascii_or_control_bytes(p_bytes)
            if ascii_doc is not None:
                reasons.append(ascii_doc)
        except ResearchDagError as exc:
            reasons.append(exc.code)

    if report_bytes:
        uncited_buf = bytearray(report_bytes)
        for sp in verified_spans_by_id.values():
            if sp.end_byte <= len(uncited_buf):
                uncited_buf[sp.start_byte : sp.end_byte] = b" " * (sp.end_byte - sp.start_byte)
        uncited_text = bytes(uncited_buf).decode("utf-8", errors="ignore")
        if _has_unicode_numeric(uncited_text) or len(_extract_spelled_number_tokens(uncited_text)) > 0:
            reasons.append("UNCITED_NUMERIC_ASSERTION")
        if _has_code_syntax(uncited_text):
            reasons.append("UNCITED_CODE_ASSERTION")

    required_claim_set: set[str] = set()
    if "required_claim_ids" not in manifest:
        reasons.append("MISSING_REQUIRED_CLAIMS")
        required_claims: list[Any] = []
    else:
        required_claims = manifest["required_claim_ids"]
        require_dag(isinstance(required_claims, list), "INVALID_REQUIRED_CLAIMS", "required_claim_ids must be list")
        if len(required_claims) == 0:
            reasons.append("EMPTY_REQUIRED_CLAIMS")
        for cid in required_claims:
            try:
                c_str = _require_clean_str(cid, "required_claim_id")
                require_dag(c_str not in required_claim_set, "DUPLICATE_REQUIRED_CLAIM_ID", f"duplicate required_claim_id {c_str}")
                required_claim_set.add(c_str)
                if c_str not in verified_spans_by_id:
                    reasons.append("UNBOUND_CITATION_SPAN")
            except ResearchDagError as exc:
                reasons.append(exc.code)

    if "sources_gathered" not in manifest:
        reasons.append("MISSING_SOURCES_GATHERED")
    else:
        sources_gathered = manifest["sources_gathered"]
        require_dag(isinstance(sources_gathered, list), "INVALID_SOURCES_GATHERED", "sources_gathered must be list")
        if len(sources_gathered) == 0:
            reasons.append("EMPTY_SOURCES_GATHERED")
        seen_sources: set[str] = set()
        for sid in sources_gathered:
            try:
                s_str = _require_clean_str(sid, "source_id")
                require_dag(s_str not in seen_sources, "DUPLICATE_SOURCE_ID", f"duplicate source_id {s_str}")
                seen_sources.add(s_str)
                if s_str not in cited_doc_ids:
                    reasons.append("UNCITED_SOURCE_NOT_PRUNED")
            except ResearchDagError as exc:
                reasons.append(exc.code)

    if "conflicts" not in manifest:
        reasons.append("MISSING_CONFLICTS")
        raw_conflicts: list[Any] = []
    else:
        raw_conflicts = manifest["conflicts"]
        require_dag(isinstance(raw_conflicts, list), "INVALID_CONFLICTS_TYPE", "conflicts must be list")

    if "unresolved_section" not in manifest:
        reasons.append("MISSING_UNRESOLVED_SECTION")
        unresolved_section: list[Any] = []
    else:
        unresolved_section = manifest["unresolved_section"]
        require_dag(isinstance(unresolved_section, list), "INVALID_UNRESOLVED_SECTION", "unresolved_section must be list")

    unresolved_ids: set[str] = set()
    for u in unresolved_section:
        try:
            u_str = _require_clean_str(u, "unresolved_section.item")
            require_dag(u_str not in unresolved_ids, "DUPLICATE_UNRESOLVED_CONFLICT_ID", f"duplicate unresolved_section item {u_str}")
            unresolved_ids.add(u_str)
        except ResearchDagError as exc:
            reasons.append(exc.code)

    seen_conflict_ids: set[str] = set()
    unresolved_conflict_ids: set[str] = set()
    for cf_item in raw_conflicts:
        try:
            cf = ConflictNode.from_dict(cf_item)
            require_dag(cf.conflict_id not in seen_conflict_ids, "DUPLICATE_CONFLICT_ID", f"duplicate conflict_id {cf.conflict_id}")
            seen_conflict_ids.add(cf.conflict_id)
            if cf.evidence_a_doc_id not in primary_docs or cf.evidence_b_doc_id not in primary_docs:
                reasons.append("MISSING_CONFLICT_EVIDENCE_DOC")
            else:
                doc_a_bytes = _extract_primary_doc_bytes(primary_docs[cf.evidence_a_doc_id], cf.evidence_a_doc_id)
                doc_b_bytes = _extract_primary_doc_bytes(primary_docs[cf.evidence_b_doc_id], cf.evidence_b_doc_id)
                if cf.evidence_a_doc_id not in cited_doc_ids or cf.evidence_b_doc_id not in cited_doc_ids:
                    reasons.append("UNCITED_CONFLICT_EVIDENCE")
                else:
                    if not (_doc_grounds_topic(cf.claim_topic, doc_a_bytes) and _doc_grounds_topic(cf.claim_topic, doc_b_bytes)):
                        reasons.append("CONFLICT_TOPIC_UNBOUND")
                    if not _conflict_evidence_opposes(doc_a_bytes, doc_b_bytes, topic=cf.claim_topic):
                        reasons.append("CONFLICT_NO_OPPOSITION")
            if cf.status == "UNRESOLVED":
                unresolved_conflict_ids.add(cf.conflict_id)
                if cf.conflict_id not in unresolved_ids:
                    reasons.append("CONFLICT_SILENTLY_DROPPED")
            elif cf.status == "RESOLVED_BY_PRIMARY_PROOF":
                proof_sp = verified_spans_by_id.get(cf.proof_citation_id or "")
                if proof_sp is None:
                    reasons.append("UNVERIFIED_CONFLICT_PROOF")
                elif proof_sp.source_tier != "primary_code_or_paper":
                    reasons.append("NON_PRIMARY_CONFLICT_PROOF")
                elif proof_sp.doc_id not in (cf.evidence_a_doc_id, cf.evidence_b_doc_id):
                    reasons.append("UNBOUND_CONFLICT_PROOF")
                else:
                    proof_bytes = _extract_primary_doc_bytes(primary_docs[proof_sp.doc_id], proof_sp.doc_id)
                    if proof_sp.primary_start_byte is not None and proof_sp.primary_end_byte is not None:
                        proof_excerpt = proof_bytes[proof_sp.primary_start_byte : proof_sp.primary_end_byte]
                    else:
                        proof_excerpt = proof_bytes
                    if not _doc_grounds_topic(cf.claim_topic, proof_excerpt):
                        reasons.append("CONFLICT_TOPIC_UNBOUND")
        except ResearchDagError as exc:
            reasons.append(exc.code)

    if unresolved_ids - unresolved_conflict_ids:
        reasons.append("UNKNOWN_UNRESOLVED_CONFLICT_ID")
    unresolved_conflict_count = len(unresolved_conflict_ids)

    loop_count = 0
    if "reflection" not in manifest:
        reasons.append("MISSING_REFLECTION")
    else:
        reflection = manifest["reflection"]
        require_dag(isinstance(reflection, Mapping), "INVALID_REFLECTION_TYPE", "reflection must be mapping")
        try:
            _reject_unknown_keys(reflection, _REFLECTION_FIELDS, "reflection")
        except ResearchDagError as exc:
            reasons.append(exc.code)
        if "knowledge_gaps" in reflection:
            knowledge_gaps = reflection["knowledge_gaps"]
            require_dag(isinstance(knowledge_gaps, list), "INVALID_KNOWLEDGE_GAPS", "knowledge_gaps must be list")
            for kg in knowledge_gaps:
                try:
                    _require_clean_str(kg, "knowledge_gap")
                except ResearchDagError as exc:
                    reasons.append(exc.code)
        if any(k not in reflection for k in ("knowledge_gaps", "research_loop_count", "max_research_loops", "is_sufficient")):
            reasons.append("MISSING_REFLECTION_FIELD")
        else:
            try:
                loop_count = _require_int(reflection["research_loop_count"], "research_loop_count", min_value=0)
                max_loops = _require_int(reflection["max_research_loops"], "max_research_loops", min_value=1)
                is_sufficient = _require_bool(reflection["is_sufficient"], "is_sufficient")
                if max_loops > MAX_REFLECTION_LOOPS or loop_count > max_loops:
                    reasons.append("BUDGET_EXCEEDED_LOOP")
                if is_sufficient and (
                    len(reflection["knowledge_gaps"]) > 0
                    or len(all_remaining_gaps) > 0
                    or unresolved_conflict_count > 0
                    or any(st != "COMPLETED" for st in track_statuses.values())
                ):
                    reasons.append("NON_EMPTY_GAP_WITH_SUFFICIENT_TRUE")
            except ResearchDagError as exc:
                reasons.append(exc.code)

    rtl_blocks = manifest.get("rtl_artifacts", [])
    require_dag(isinstance(rtl_blocks, list), "INVALID_RTL_ARTIFACTS", "rtl_artifacts must be list")
    for blk in rtl_blocks:
        try:
            rtl_res = check_rtl_bidi_safety(_require_str(blk, "rtl_artifact", non_empty=False))
            if not rtl_res["passed"]:
                reasons.extend(rtl_res["gate_reasons"])
        except ResearchDagError as exc:
            reasons.append(exc.code)

    if "harness_integrity" not in manifest:
        reasons.append("MISSING_HARNESS_INTEGRITY")
    else:
        harness_spec = manifest["harness_integrity"]
        require_dag(isinstance(harness_spec, Mapping), "INVALID_HARNESS_SPEC", "harness_integrity must be mapping")
        req_harness_keys = ("required_checks", "executed_checks", "stripped_checks", "runner_claimed_pass")
        if any(k not in harness_spec for k in req_harness_keys):
            reasons.append("MISSING_HARNESS_FIELD")
        else:
            try:
                _reject_unknown_keys(harness_spec, _HARNESS_FIELDS, "harness_integrity")
                req_chks = harness_spec["required_checks"]
                if isinstance(req_chks, (list, tuple)) and len(req_chks) == 0:
                    reasons.append("EMPTY_REQUIRED_CHECKS")
                h_res = verify_proof_harness_integrity(
                    repo_root=repo_root,
                    referenced_paths=harness_spec.get("referenced_paths", ()),
                    required_checks=req_chks,
                    executed_checks=harness_spec["executed_checks"],
                    stripped_checks=harness_spec["stripped_checks"],
                    runner_claimed_pass=harness_spec["runner_claimed_pass"],
                    baseline_pins=harness_spec.get("baseline_pins"),
                    main_baseline_pins=harness_spec.get("main_baseline_pins"),
                    spec_sources=harness_spec.get("spec_sources"),
                    forbidden_tokens=harness_spec.get("forbidden_tokens"),
                )
                if not h_res["passed"]:
                    reasons.extend(h_res["gate_reasons"])
            except ResearchDagError as exc:
                reasons.append(exc.code)

    completed_count = sum(1 for st in track_statuses.values() if st == "COMPLETED")
    total_tracks_count = max(1, len(track_statuses))
    if completed_count == 0:
        reasons.append("NO_COMPLETED_TRACKS")

    total_steps_used = sum(b.steps_used for b in budgets)
    total_budget_max = sum(b.budget_max_steps for b in budgets) if budgets else 1
    primary_tier_count = sum(1 for sp in verified_spans_by_id.values() if sp.source_tier == "primary_code_or_paper")

    req_denom = max(1, len(required_claim_set))
    verified_req_count = len(required_claim_set & set(verified_spans_by_id.keys()))
    span_denom = max(1, len(spans))
    cov_q = compute_dag_coverage_fractions(
        completed_tracks=min(completed_count, total_tracks_count),
        total_tracks=total_tracks_count,
        verified_spans=min(verified_req_count, req_denom),
        total_required_claims=req_denom,
        primary_spans=min(primary_tier_count, span_denom),
        total_spans=span_denom,
        total_steps_used=min(total_steps_used, total_budget_max),
        total_budget_max_steps=total_budget_max,
    )
    if cov_q["primary_source_ratio"] <= Fraction(0, 1):
        reasons.append("NO_PRIMARY_SOURCES")

    unique_reasons = sorted(set(reasons))
    passed = len(unique_reasons) == 0
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "verdict": "PASS" if passed else "FAIL",
        "passed": passed,
        "gate_reasons": unique_reasons,
        "coverage_ratios": {k: _fmt_q(v) for k, v in cov_q.items()},
        "coverage_exact": {
            k: {"numerator": v.numerator, "denominator": v.denominator} for k, v in cov_q.items()
        },
        "summary": {
            "total_tracks": len(track_statuses),
            "completed_tracks": completed_count,
            "total_spans": len(spans),
            "verified_spans": len(verified_spans_by_id),
            "unresolved_conflicts": unresolved_conflict_count,
            "remaining_gaps": len(all_remaining_gaps),
            "research_loop_count": loop_count,
        },
    }
    canon_bytes = canonical_json_bytes(payload)
    payload["payload_sha256"] = canonical_sha256_bytes(canon_bytes)
    payload["deterministic_json"] = canon_bytes.decode("ascii")
    return payload


def _self_test_payload() -> dict[str, Any]:
    doc_a = b"Primary benchmark evidence: accuracy 94/100 on held-out split.\n"
    doc_b = b"Secondary baseline note: synthetic throughput is 123.4 tok/s under FP16.\n"
    sha_a = canonical_sha256_bytes(doc_a)
    sha_b = canonical_sha256_bytes(doc_b)
    report = "Held-out accuracy reached 94/100 and synthetic throughput measured 123.4 tok/s."
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "report_text": report,
        "planned_track_ids": ["t1", "t2", "t3"],
        "tracks": [
            {"track_id": "t1", "scope": "accuracy", "steps_used": 4, "budget_max_steps": 12, "fan_out_min": 3, "fan_out_max": 5, "status": "COMPLETED"},
            {"track_id": "t2", "scope": "throughput", "steps_used": 5, "budget_max_steps": 12, "fan_out_min": 3, "fan_out_max": 5, "status": "COMPLETED"},
            {"track_id": "t3", "scope": "ablation", "steps_used": 3, "budget_max_steps": 12, "fan_out_min": 3, "fan_out_max": 5, "status": "COMPLETED"},
        ],
        "dag_nodes": ["t1", "t2", "t3"],
        "dag_edges": [["t1", "t3"], ["t2", "t3"]],
        "gap_handoffs": [],
        "required_claim_ids": ["c1", "c2"],
        "sources_gathered": ["doc_a", "doc_b"],
        "citations": [
            {
                "claim_id": "c1",
                "claim_kind": "numeric",
                "start_byte": 26,
                "end_byte": 32,
                "doc_id": "doc_a",
                "url_or_path": "primary/doc_a.txt",
                "snapshot_sha256": sha_a,
                "primary_excerpt_sha256": canonical_sha256_bytes(doc_a[37:43]),
                "primary_start_byte": 37,
                "primary_end_byte": 43,
                "source_tier": "primary_code_or_paper",
                "oracle_class": "exact",
                "novelty_tag": "N1",
            },
            {
                "claim_id": "c2",
                "claim_kind": "numeric",
                "start_byte": 67,
                "end_byte": 78,
                "doc_id": "doc_b",
                "url_or_path": "primary/doc_b.txt",
                "snapshot_sha256": sha_b,
                "primary_excerpt_sha256": canonical_sha256_bytes(doc_b[49:60]),
                "primary_start_byte": 49,
                "primary_end_byte": 60,
                "source_tier": "primary_code_or_paper",
                "oracle_class": "exact",
                "novelty_tag": "N1",
            },
        ],
        "conflicts": [],
        "unresolved_section": [],
        "reflection": {"research_loop_count": 1, "max_research_loops": 3, "is_sufficient": True, "knowledge_gaps": []},
        "rtl_artifacts": [],
        "harness_integrity": {
            "required_checks": ["primary_sha256", "runner_strips"],
            "executed_checks": ["primary_sha256", "runner_strips"],
            "stripped_checks": [],
            "runner_claimed_pass": True,
        },
    }
    return verify_research_dag(manifest, {"doc_a": doc_a, "doc_b": doc_b})


def _read_regular_file_nofollow(path: Path) -> bytes:
    """Open a regular file walking all ancestors from `/` with `O_NOFOLLOW` + `fstat` check."""
    if not isinstance(path, Path):
        raise ResearchDagError("INVALID_PATH_TYPE", "path must be Path")
    raw_str = str(path)
    if not raw_str or "\x00" in raw_str or "\n" in raw_str or "\r" in raw_str:
        raise ResearchDagError("INVALID_PATH_TYPE", "invalid path characters")
    o_nofollow, _ = _require_nofollow_flags()
    o_nonblock = getattr(os, "O_NONBLOCK", 0)
    ok_d, d_code, parent_fd = _open_dir_nofollow(path.parent)
    if not ok_d or parent_fd is None:
        if d_code == "OUTSIDE_GUARD_SYMLINK_ESCAPE":
            raise ResearchDagError("SYMLINK_REFUSED", f"refusing symlinked ancestor in path: {path}")
        raise ResearchDagError("IO_ERROR", f"cannot open ancestor directory for {path}: {d_code}")
    try:
        leaf = path.name
        require_dag(len(leaf) > 0 and leaf not in (".", ".."), "NON_REGULAR_FILE", f"not a regular file: {path}")
        try:
            fd = os.open(leaf, os.O_RDONLY | o_nofollow | o_nonblock, dir_fd=parent_fd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise ResearchDagError("SYMLINK_REFUSED", f"refusing symlinked input file: {path}") from exc
            raise ResearchDagError("IO_ERROR", f"cannot open {path}: {exc}") from exc
        try:
            st = os.fstat(fd)
            require_dag(stat.S_ISREG(st.st_mode), "NON_REGULAR_FILE", f"not a regular file: {path}")
            return _read_fd_bounded(fd)
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aletheia Research-DAG & Proof-Harness Verifier")
    mode = parser.add_mutually_exclusive_group(required=False)
    mode.add_argument("--self-test", action="store_true", help="Run deterministic zero-float self-test")
    mode.add_argument("--check", type=Path, help="Verify a research DAG manifest JSON file fail-closed")
    parser.add_argument("--primary-docs", type=Path, default=None, help="JSON map of doc_id -> primary text")
    parser.add_argument("--repo-root", type=Path, default=None, help="Optional repository root for outside-guard")
    parser.add_argument("--json", action="store_true", help="Emit canonical ASCII JSON output")
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        if args.check is None:
            res = _self_test_payload()
        else:
            raw_m = _read_regular_file_nofollow(args.check)
            manifest = parse_strict_json_bytes(raw_m, args.check.name)
            docs: dict[str, bytes] = {}
            if args.primary_docs is not None:
                raw_d = _read_regular_file_nofollow(args.primary_docs)
                parsed_d = parse_strict_json_bytes(raw_d, args.primary_docs.name)
                docs = {k: _require_str(v, f"primary_docs[{k}]", non_empty=False).encode("utf-8") for k, v in parsed_d.items()}
            res = verify_research_dag(manifest, docs, repo_root=args.repo_root)
    except (ResearchDagError, OSError, UnicodeError, ValueError) as exc:
        code = exc.code if isinstance(exc, ResearchDagError) else "IO_ERROR"
        sys.stderr.write(f"FAIL {code}: {exc}\n")
        return 1

    if args.json:
        print(canonical_json_bytes({k: v for k, v in res.items() if k != "deterministic_json"}).decode("ascii"))
    else:
        print(f"RESEARCH_DAG verdict={res['verdict']} payload_sha256={res['payload_sha256']}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
