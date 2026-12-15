#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Fast zero-dependency Pareto model selector for Aletheia (`SOP-11`/`SOP-12`/`SOP-21`).

Selects optimal cross-family, cross-CLI external (or local `$0` Tier P0) panels
from `data/model_pareto_db.json` in <20 ms with zero API calls, pure stdlib,
exact rational (`int` + `math.gcd`) arithmetic, fail-closed H4/peak/banned-
variant enforcement, atomic `--mark-status` updates, and 25 R5 selftest controls.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
import re
import sys
import time


SCHEMA_DB = "aletheia.model_pareto_db.v1"
SCHEMA_SELECT = "aletheia.pareto_selection.v1"
SCHEMA_SELFTEST = "aletheia.pareto_selftest.v1"
SCHEMA_PEER_AUDIT = "aletheia.peer_diversity_audit.v1"

MAX_DB_BYTES = 24_576
MAX_TABLE_LINES = 18

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PLUGIN_ROOT, "data", "model_pareto_db.json")

VALID_TIERS = ("P0_local_free", "P1_high_pareto_workhorse", "P2_heavy_frontier")
VALID_REGIONS = ("local", "eastern", "western")
VALID_LINEAGES = ("north_america", "europe", "east_asia", "long_context_4m")
VALID_EFFORT_TIERS = ("medium", "high", "xhigh", "ultra")
VALID_STATUSES = ("active", "exhausted")
VALID_DOMAINS = ("rl_ml", "lean_c", "general")
VALID_TASKS = (
    "triage",
    "delta_audit",
    "full_audit",
    "pre_spend",
    "pre_spend_blocker",
    "p0_final_audit",
    "hard_proof",
    "non_rl_systems",
    "mega_context_weave",
    "cross_org_convergence",
    "corpus_braiding",
    "fast_engineering",
    "pr_hygiene",
    "scaffold_and_bench",
    "routine_review",
    "rote_packaging",
    "mechanical_ops",
    "frontier_open_problem",
    "novel_proof",
    "hard_kernel_breakthrough",
)
TASK_ALIASES = {
    "pre_spend_blocker": "pre_spend",
    "p0_final_audit": "pre_spend",
    "mechanical_ops": "rote_packaging",
}
FRONTIER_TASKS = frozenset({
    "pre_spend",
    "hard_proof",
    "frontier_open_problem",
    "novel_proof",
    "hard_kernel_breakthrough",
})
MEGA_CONTEXT_TASKS = frozenset({"mega_context_weave", "cross_org_convergence", "corpus_braiding"})
FAST_ROUTINE_TASKS = frozenset({"fast_engineering", "pr_hygiene", "scaffold_and_bench", "routine_review", "rote_packaging", "mechanical_ops"})
NON_FRONTIER_LOCKED_TASKS = MEGA_CONTEXT_TASKS | FAST_ROUTINE_TASKS | frozenset({"triage", "delta_audit"})
AUDIT_TASKS = frozenset({"delta_audit", "full_audit", "pre_spend", "hard_proof", "non_rl_systems"})
ROTE_FREE_P1_MODELS = frozenset({
    "devin/swe-2-1",
    "muse/ember-1.1",
    "opencode/subq-savant-1.4-free",
    "hermes/hy4-flash-free",
})
TASK_MIN_QUALITY = {
    "triage": 80,
    "delta_audit": 88,
    "full_audit": 94,
    "non_rl_systems": 88,
    "pre_spend": 100,
    "hard_proof": 100,
    "mega_context_weave": 94,
    "cross_org_convergence": 94,
    "corpus_braiding": 94,
    "fast_engineering": 88,
    "pr_hygiene": 88,
    "scaffold_and_bench": 88,
    "routine_review": 88,
    "rote_packaging": 80,
    "mechanical_ops": 80,
    "frontier_open_problem": 100,
    "novel_proof": 100,
    "hard_kernel_breakthrough": 100,
}
TASK_DEFAULT_ASTRA_EFFORT = {
    "triage": "medium",
    "delta_audit": "medium",
    "full_audit": "medium",
    "non_rl_systems": "medium",
    "fast_engineering": "medium",
    "pr_hygiene": "medium",
    "scaffold_and_bench": "medium",
    "routine_review": "medium",
    "rote_packaging": "medium",
    "mechanical_ops": "medium",
    "mega_context_weave": "medium",
    "cross_org_convergence": "medium",
    "corpus_braiding": "medium",
    "pre_spend": "high",
    "hard_kernel_breakthrough": "high",
    "hard_proof": "xhigh",
    "novel_proof": "xhigh",
    "frontier_open_problem": "xhigh",
}

REQUIRED_MODEL_KEYS = frozenset({
    "id",
    "cli",
    "model_arg",
    "family",
    "region",
    "lineage",
    "pareto_tier",
    "relative_cost_weight",
    "quality_band",
    "h4_rl_allowed",
    "zdr_private_ok",
    "off_peak_preferred",
    "status",
    "best_for",
    "avoid_for",
    "ro_flags",
})
OPTIONAL_MODEL_KEYS = frozenset({
    "context_window",
    "frontier_reserve_only",
    "free_until",
    "default_effort",
})

WEEKDAY_MAP = {
    "0": 0, "mon": 0, "monday": 0,
    "1": 1, "tue": 1, "tuesday": 1,
    "2": 2, "wed": 2, "wednesday": 2,
    "3": 3, "thu": 3, "thursday": 3,
    "4": 4, "fri": 4, "friday": 4,
    "5": 5, "sat": 5, "saturday": 5,
    "6": 6, "sun": 6, "sunday": 6,
}

CLI_CANONICAL_RO = {
    "sili_standby": "python3 -I -B $HOME/Projects/expedition/scratch/sili_standby_accel/sili_standby_worker.py --host 127.0.0.1",
    "hermes": "ext_worker_run.py --cli hermes --read-only",
    "vibe": "ext_worker_run.py --cli vibe --read-only --thinking low",
    "commandcode": "ext_worker_run.py --cli commandcode --read-only",
    "muse": "ext_worker_run.py --cli muse --read-only --thinking low",
    "claude": "ext_worker_run.py --cli claude --read-only --thinking low",
    "opencode": "ext_worker_run.py --cli opencode --read-only",
    "qwen": "ext_worker_run.py --cli qwen --read-only --timeout 600",
    "codex": "ext_worker_run.py --cli codex --read-only",
    "devin": "ext_worker_run.py --cli devin --read-only",
    "grok": "grok --reasoning-effort high",
}

USAGE_TEXT = """\
usage: select_pareto_model.py [--task TASK] [--domain DOMAIN] [--private] [--frontier]
                              [--effort-tier medium|high|xhigh|ultra]
                              [--include-local] [--allow-batch] [--count N]
                              [--utc-hour H] [--utc-weekday W] [--json]
                              [--table] [--mark-status CLI_OR_ID STATUS]
                              [--audit-recent-peers DIR] [--window-hours H]
                              [--selftest] [--db PATH]

Zero-waste Pareto model selector (stdlib only, <20 ms, exact rational scoring).
  --task         triage|delta_audit|full_audit|pre_spend|pre_spend_blocker|p0_final_audit|hard_proof|non_rl_systems|
                 mega_context_weave|cross_org_convergence|corpus_braiding|
                 fast_engineering|pr_hygiene|scaffold_and_bench|routine_review|rote_packaging|mechanical_ops|
                 frontier_open_problem|novel_proof|hard_kernel_breakthrough
  --domain       rl_ml|lean_c|general (default: general; rl_ml enforces H4 zero-Claude)
  --private      Legacy compat no-op (PI enables data retention everywhere; 0 ZDR bans)
  --frontier     Explicitly unlock Tier P2 heavy frontier models (never overrides routine/weave locks)
  --effort-tier  Explicit gpt-6.3-astra effort override: medium|high|xhigh|ultra (ultra is reserve-only, NEVER default)
  --include-local Allow Tier P0 local standby models on non-triage tasks
  --allow-batch  Allow async :batch models
  --count N      Panel size 1..8 (default: 2; enforces cross-family, cross-CLI & cross-lineage)
  --utc-hour H   Explicit UTC hour 0..23 (defaults weekday=0 Mon for peak safety)
  --utc-weekday W Explicit UTC weekday 0..6 or mon..sun
  --json         Emit canonical machine-readable JSON
  --table        Print compact <=18-line Pareto cheat-sheet table
  --mark-status  CLI_OR_ID active|exhausted (atomic DB update)
  --audit-recent-peers DIR  Fail-open trailing peer/lineage diversity telemetry on LOG_* in DIR
  --window-hours H Trailing window in hours 1..168 for --audit-recent-peers (default: 12)
  --selftest     Run 25 genuine R5 controls (3x -I bit-exact, 0 bare asserts)
  --db PATH      Override path to model_pareto_db.json
"""


class ParetoError(ValueError):
    """Fail-closed schema, routing, security, or selection error."""


class Rat:
    """Exact immutable rational (zero float arithmetic, C-builtin math.gcd)."""

    __slots__ = ("num", "den")

    def __init__(self, num: int, den: int = 1) -> None:
        if type(num) is not int or type(den) is not int or den == 0:
            raise ParetoError(f"invalid rational ({num!r}, {den!r})")
        if den < 0:
            num, den = -num, -den
        g = math.gcd(abs(num), den)
        self.num = num // g
        self.den = den // g

    def __mul__(self, other: Rat) -> Rat:
        return Rat(self.num * other.num, self.den * other.den)

    def __neg__(self) -> Rat:
        return Rat(-self.num, self.den)

    def __lt__(self, other: Rat) -> bool:
        return self.num * other.den < other.num * self.den

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Rat):
            return NotImplemented
        return self.num == other.num and self.den == other.den

    def fmt_dec2(self) -> str:
        """Exact integer half-up 2-decimal string (non-negative)."""
        n = abs(self.num)
        scaled = (n * 100 + self.den // 2) // self.den
        sign = "-" if self.num < 0 else ""
        return f"{sign}{scaled // 100}.{scaled % 100:02d}"

    def fmt_ratio(self) -> str:
        return f"{self.num}/{self.den}"


def _is_strict_int(val: object) -> bool:
    return type(val) is int


def _is_strict_bool(val: object) -> bool:
    return type(val) is bool


def _is_str_list(val: object) -> bool:
    return type(val) is list and all(type(x) is str and bool(x.strip()) for x in val)


def _strict_pairs_hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, val in pairs:
        if key in out:
            raise ParetoError(f"duplicate JSON key rejected: {key!r}")
        out[key] = val
    return out


def _reject_nonfinite(tok: str) -> object:
    raise ParetoError(f"non-finite JSON constant rejected: {tok!r}")


def parse_strict_json(raw_text: str) -> object:
    try:
        return json.loads(
            raw_text,
            object_pairs_hook=_strict_pairs_hook,
            parse_constant=_reject_nonfinite,
        )
    except ParetoError:
        raise
    except Exception as exc:
        raise ParetoError(f"malformed JSON: {exc}") from exc


def format_db_json(db: dict[str, object]) -> str:
    """Compact human-readable canonical JSON serializer (deterministic)."""
    sep = (",", ":")
    top_order = ["schema", "updated", "peak_windows_utc", "quality_scores", "banned_rules", "astra_effort_tiers"]
    extras = [k for k in db if k not in top_order and k != "models"]
    lines = ["{"]
    for key in top_order + extras:
        if key not in db:
            continue
        lines.append(
            "  " + json.dumps(key, ensure_ascii=True) + ":" + json.dumps(db[key], separators=sep, ensure_ascii=True) + ","
        )
    lines.append('  "models":[')
    models = db["models"]
    if type(models) is not list:
        raise ParetoError("models must be a list")
    for idx, entry in enumerate(models):
        comma = "," if idx + 1 < len(models) else ""
        lines.append("  " + json.dumps(entry, separators=sep, ensure_ascii=True) + comma)
    lines.append("  ]")
    lines.append("}")
    return "\n".join(lines) + "\n"


def check_banned_entry(entry: dict[str, object], banned_rules: dict[str, object]) -> str | None:
    """Fail-closed banned-variant & cross-CLI guard. Returns reason string or None."""
    cli = str(entry["cli"]).strip().lower()
    model_arg = str(entry["model_arg"]).strip()
    m_low = model_arg.lower()
    id_low = str(entry["id"]).strip().lower()
    base = m_low.split("#", 1)[0]

    for tok in banned_rules["markup_markers"]:  # type: ignore[index]
        t = tok.lower()
        if t in m_low or t in id_low:
            return f"banned markup variant {tok!r} in {model_arg!r}"

    for pat in banned_rules["retired_regexes"]:  # type: ignore[index]
        if re.search(pat, m_low) or re.search(pat, id_low):
            return f"retired model pattern {pat!r} matched {model_arg!r}"

    qwen_only = str(banned_rules["qwen4_max_cli_only"]).lower()
    if "qwen4-max" in m_low and cli != qwen_only:
        return f"qwen4-max is ONLY permitted on cli={qwen_only!r} (got cli={cli!r})"

    go_allowed = frozenset(x.lower() for x in banned_rules["opencode_go_allowed"])  # type: ignore[index]
    if base.startswith("opencode-go/"):
        if cli != "opencode":
            return f"opencode-go/* requires cli='opencode' (got cli={cli!r})"
        if base not in go_allowed:
            return f"unauthorized opencode-go model {model_arg!r}"

    return None


def validate_db(db: object) -> dict[str, object]:
    """Strictly validate full Pareto DB fail-closed."""
    if type(db) is not dict:
        raise ParetoError("DB root must be a JSON object")
    if db.get("schema") != SCHEMA_DB:
        raise ParetoError(f"unsupported schema: {db.get('schema')!r}")
    if type(db.get("updated")) is not str or not str(db["updated"]).strip():
        raise ParetoError("DB 'updated' must be a non-empty string")

    pw = db.get("peak_windows_utc")
    if type(pw) is not dict:
        raise ParetoError("peak_windows_utc must be an object")
    weekdays = pw.get("weekdays")
    if type(weekdays) is not list or not weekdays or not all(_is_strict_int(d) and 0 <= d <= 6 for d in weekdays):
        raise ParetoError("peak_windows_utc.weekdays must be ints in 0..6")
    hours = pw.get("hours")
    if type(hours) is not list or not hours:
        raise ParetoError("peak_windows_utc.hours must be non-empty list of [start, end]")
    for pair in hours:
        if type(pair) is not list or len(pair) != 2 or not (_is_strict_int(pair[0]) and _is_strict_int(pair[1]) and 0 <= pair[0] < pair[1] <= 24):
            raise ParetoError(f"invalid peak hour window: {pair!r}")
    if not _is_str_list(pw.get("hard_block_clis")):
        raise ParetoError("peak_windows_utc.hard_block_clis must be list[str]")

    qs = db.get("quality_scores")
    if type(qs) is not dict or not qs:
        raise ParetoError("quality_scores must be a non-empty object")
    for band, score in qs.items():
        if type(band) is not str or not band or not (_is_strict_int(score) and score >= 1):
            raise ParetoError(f"invalid quality_scores entry: {band!r}: {score!r}")

    br = db.get("banned_rules")
    if type(br) is not dict:
        raise ParetoError("banned_rules must be an object")
    for list_key in ("markup_markers", "retired_regexes", "non_zdr_train_markers", "non_zdr_stealth_markers", "opencode_go_allowed", "zdr_free_allowlist"):
        if not _is_str_list(br.get(list_key)):
            raise ParetoError(f"banned_rules.{list_key} must be list[str]")
    if type(br.get("qwen4_max_cli_only")) is not str or not str(br["qwen4_max_cli_only"]).strip():
        raise ParetoError("banned_rules.qwen4_max_cli_only must be non-empty string")
    for pat in br["retired_regexes"]:
        try:
            re.compile(pat)
        except re.error as exc:
            raise ParetoError(f"invalid retired_regex {pat!r}: {exc}") from exc

    if "astra_effort_tiers" in db:
        aet = db["astra_effort_tiers"]
        if type(aet) is not dict:
            raise ParetoError("astra_effort_tiers must be an object")
        if aet.get("order") != list(VALID_EFFORT_TIERS):
            raise ParetoError(f"astra_effort_tiers.order must equal {list(VALID_EFFORT_TIERS)!r}")
        def_eff = aet.get("default")
        if def_eff not in VALID_EFFORT_TIERS or def_eff == "ultra":
            raise ParetoError(f"astra_effort_tiers.default must be medium|high|xhigh (never ultra; got {def_eff!r})")
        res_only = aet.get("reserve_only")
        if not _is_str_list(res_only) or "ultra" not in res_only:
            raise ParetoError("astra_effort_tiers.reserve_only must be list[str] containing 'ultra'")

    models = db.get("models")
    if type(models) is not list or not models:
        raise ParetoError("models must be a non-empty list")

    seen_ids: set[str] = set()
    for idx, entry in enumerate(models):
        if type(entry) is not dict:
            raise ParetoError(f"models[{idx}] must be an object")
        keys = set(entry.keys())
        missing = sorted(REQUIRED_MODEL_KEYS - keys)
        extra = sorted(keys - REQUIRED_MODEL_KEYS - OPTIONAL_MODEL_KEYS)
        if missing or extra:
            raise ParetoError(f"models[{idx}] key mismatch missing={missing} extra={extra}")

        for sk in ("id", "cli", "model_arg", "family", "region", "lineage", "pareto_tier", "quality_band", "status", "ro_flags"):
            if type(entry[sk]) is not str or not entry[sk].strip():
                raise ParetoError(f"models[{idx}].{sk} must be a non-empty string")

        mid = entry["id"]
        if mid in seen_ids:
            raise ParetoError(f"duplicate model id: {mid!r}")
        seen_ids.add(mid)

        if entry["region"] not in VALID_REGIONS:
            raise ParetoError(f"{mid}: invalid region {entry['region']!r}")
        if entry["lineage"] not in VALID_LINEAGES:
            raise ParetoError(f"{mid}: invalid lineage {entry['lineage']!r}")
        if entry["pareto_tier"] not in VALID_TIERS:
            raise ParetoError(f"{mid}: invalid pareto_tier {entry['pareto_tier']!r}")
        if entry["status"] not in VALID_STATUSES:
            raise ParetoError(f"{mid}: invalid status {entry['status']!r}")
        if entry["quality_band"] not in qs:
            raise ParetoError(f"{mid}: unknown quality_band {entry['quality_band']!r}")
        if not (_is_strict_int(entry["relative_cost_weight"]) and entry["relative_cost_weight"] >= 1):
            raise ParetoError(f"{mid}: relative_cost_weight must be strict int >= 1 (got {entry['relative_cost_weight']!r})")
        for bk in ("h4_rl_allowed", "zdr_private_ok", "off_peak_preferred"):
            if not _is_strict_bool(entry[bk]):
                raise ParetoError(f"{mid}: {bk} must be strict bool")
        for lk in ("best_for", "avoid_for"):
            if type(entry[lk]) is not list or not all(type(x) is str and bool(x.strip()) for x in entry[lk]):
                raise ParetoError(f"{mid}: {lk} must be list[str]")
        if "frontier_reserve_only" in entry and not _is_strict_bool(entry["frontier_reserve_only"]):
            raise ParetoError(f"{mid}: frontier_reserve_only must be strict bool")
        if "context_window" in entry and not (_is_strict_int(entry["context_window"]) and entry["context_window"] >= 1024):
            raise ParetoError(f"{mid}: context_window must be strict int >= 1024 (got {entry['context_window']!r})")
        if "free_until" in entry and (type(entry["free_until"]) is not str or not entry["free_until"].strip()):
            raise ParetoError(f"{mid}: free_until must be a non-empty string")
        if "default_effort" in entry and entry["default_effort"] not in VALID_EFFORT_TIERS:
            raise ParetoError(f"{mid}: default_effort must be one of {VALID_EFFORT_TIERS} (got {entry['default_effort']!r})")

        is_claude = (
            entry["cli"].lower() == "claude"
            or entry["family"].lower() == "claude"
            or "claude" in entry["model_arg"].lower()
            or "claude" in mid.lower()
        )
        if is_claude and entry["h4_rl_allowed"] is not False:
            raise ParetoError(f"{mid}: H4 violation: Claude entry must have h4_rl_allowed=false")

        ban_reason = check_banned_entry(entry, br)
        if ban_reason:
            raise ParetoError(f"{mid}: {ban_reason}")

    return db


def load_db(db_path: str | os.PathLike[str] = DEFAULT_DB_PATH) -> dict[str, object]:
    p = os.fspath(db_path)
    try:
        with open(p, "rb") as handle:
            raw = handle.read(MAX_DB_BYTES + 1)
    except OSError as exc:
        raise ParetoError(f"cannot read DB {os.path.basename(p)}: {exc}") from exc
    if len(raw) > MAX_DB_BYTES:
        raise ParetoError(f"DB size > {MAX_DB_BYTES} B limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParetoError(f"DB is not valid UTF-8: {exc}") from exc
    parsed = parse_strict_json(text)
    return validate_db(parsed)


def is_peak_utc(db: dict[str, object], utc_hour: int, utc_weekday: int) -> bool:
    if not (_is_strict_int(utc_hour) and 0 <= utc_hour <= 23):
        raise ParetoError(f"utc_hour must be int in 0..23 (got {utc_hour!r})")
    if not (_is_strict_int(utc_weekday) and 0 <= utc_weekday <= 6):
        raise ParetoError(f"utc_weekday must be int in 0..6 (got {utc_weekday!r})")
    pw: dict[str, object] = db["peak_windows_utc"]  # type: ignore[assignment]
    if utc_weekday not in pw["weekdays"]:  # type: ignore[operator]
        return False
    return any(start <= utc_hour < end for start, end in pw["hours"])  # type: ignore[misc]


def _resolve_utc(utc_hour: int | None, utc_weekday: int | None) -> tuple[int, int, str]:
    if utc_hour is not None and utc_weekday is not None:
        return utc_hour, utc_weekday, "explicit_utc"
    if utc_hour is not None and utc_weekday is None:
        return utc_hour, 0, "explicit_hour_weekday_default"
    now = datetime.now(timezone.utc)
    if utc_weekday is not None:
        return now.hour, utc_weekday, "live_hour_explicit_weekday"
    return now.hour, now.weekday(), "live_utc"


def select_panel(
    db: dict[str, object],
    *,
    task: str,
    domain: str,
    private: bool = False,
    frontier: bool = False,
    include_local: bool = False,
    allow_batch: bool = False,
    count: int = 2,
    utc_hour: int | None = None,
    utc_weekday: int | None = None,
    effort_tier: str | None = None,
) -> dict[str, object]:
    """Deterministically select a cross-family, cross-CLI, cross-lineage Pareto panel."""
    if task not in VALID_TASKS:
        raise ParetoError(f"invalid task {task!r}; expected one of {VALID_TASKS}")
    if domain not in VALID_DOMAINS:
        raise ParetoError(f"invalid domain {domain!r}; expected one of {VALID_DOMAINS}")
    if not (_is_strict_int(count) and 1 <= count <= 8):
        raise ParetoError(f"count must be int in 1..8 (got {count!r})")
    if effort_tier is not None and effort_tier not in VALID_EFFORT_TIERS:
        raise ParetoError(f"invalid effort_tier {effort_tier!r}; expected one of {VALID_EFFORT_TIERS}")

    canonical_task = TASK_ALIASES.get(task, task)
    eff_hour, eff_wday, utc_source = _resolve_utc(utc_hour, utc_weekday)
    peak_active = is_peak_utc(db, eff_hour, eff_wday)

    use_frontier = frontier or (canonical_task in FRONTIER_TASKS)
    if canonical_task == "rote_packaging":
        allowed_tiers = ("P1_high_pareto_workhorse",)
    elif canonical_task == "triage":
        allowed_tiers = ("P0_local_free", "P1_high_pareto_workhorse") + (("P2_heavy_frontier",) if use_frontier else ())
    elif use_frontier:
        allowed_tiers = ("P2_heavy_frontier", "P1_high_pareto_workhorse")
    else:
        allowed_tiers = ("P1_high_pareto_workhorse",) + (("P0_local_free",) if include_local else ())

    quality_scores: dict[str, int] = db["quality_scores"]  # type: ignore[assignment]
    banned_rules: dict[str, object] = db["banned_rules"]  # type: ignore[assignment]
    pw: dict[str, object] = db["peak_windows_utc"]  # type: ignore[assignment]
    hard_block_clis = frozenset(c.lower() for c in pw["hard_block_clis"])  # type: ignore[misc]
    zdr_free_allow = frozenset(x.lower() for x in banned_rules["zdr_free_allowlist"])  # type: ignore[misc]
    min_q = TASK_MIN_QUALITY[canonical_task]

    excluded: dict[str, int] = {
        "exhausted": 0,
        "banned": 0,
        "h4_blocked": 0,
        "non_zdr_private": 0,
        "frontier_reserve": 0,
        "ultra_reserve": 0,
        "tier_excluded": 0,
        "avoid_for": 0,
        "peak_hard_blocked": 0,
    }
    eligible: list[dict[str, object]] = []

    for entry in db["models"]:  # type: ignore[misc]
        if entry["status"] != "active":
            excluded["exhausted"] += 1
            continue
        if check_banned_entry(entry, banned_rules) is not None:
            excluded["banned"] += 1
            continue
        cli_low = entry["cli"].lower()
        fam_low = entry["family"].lower()
        m_low = entry["model_arg"].lower()
        is_claude = cli_low == "claude" or fam_low == "claude" or "claude" in m_low or "claude" in entry["id"].lower()
        if domain == "rl_ml" and (not entry["h4_rl_allowed"] or is_claude):
            excluded["h4_blocked"] += 1
            continue
        if entry.get("frontier_reserve_only") is True and (not use_frontier or canonical_task in NON_FRONTIER_LOCKED_TASKS):
            excluded["frontier_reserve"] += 1
            continue
        if entry.get("default_effort") == "ultra" and effort_tier != "ultra":
            excluded["ultra_reserve"] += 1
            continue
        if entry["pareto_tier"] not in allowed_tiers:
            excluded["tier_excluded"] += 1
            continue
        if canonical_task == "rote_packaging" and str(entry["id"]) not in ROTE_FREE_P1_MODELS:
            excluded["tier_excluded"] += 1
            continue
        avoid = set(entry["avoid_for"])
        if canonical_task in avoid or task in avoid or domain in avoid:
            excluded["avoid_for"] += 1
            continue
        if canonical_task in AUDIT_TASKS and "audit" in avoid:
            excluded["avoid_for"] += 1
            continue
        if not allow_batch and ("sync" in avoid or ":batch" in m_low):
            excluded["avoid_for"] += 1
            continue
        if peak_active and entry["off_peak_preferred"] and cli_low in hard_block_clis:
            excluded["peak_hard_blocked"] += 1
            continue
        eligible.append(entry)

    selected: list[dict[str, object]] = []
    used_families: set[str] = set()
    used_clis: set[str] = set()
    used_regions: set[str] = set()
    used_lineages: set[str] = set()
    mult_task = Rat(5, 4)
    mult_dom = Rat(6, 5)
    mult_one = Rat(1, 1)

    for _slot in range(count):
        pool = [e for e in eligible if e["family"] not in used_families and e["cli"] not in used_clis]
        if not pool:
            break

        def _sort_key(e: dict[str, object]) -> tuple[object, ...]:
            q_val = quality_scores[e["quality_band"]]  # type: ignore[index]
            cost_val: int = e["relative_cost_weight"]  # type: ignore[assignment]
            base_score = Rat(q_val, cost_val)
            best = set(e["best_for"])  # type: ignore[arg-type]
            rote_bonus = Rat(5, 4) if (canonical_task == "rote_packaging" and str(e["id"]) in ROTE_FREE_P1_MODELS) else mult_one
            eff_score = (
                base_score
                * (mult_task if (canonical_task in best or task in best) else mult_one)
                * (mult_dom if domain in best else mult_one)
                * rote_bonus
            )
            tier = e["pareto_tier"]
            if canonical_task == "triage":
                tier_pref = 1 if tier == "P0_local_free" else 0
            elif use_frontier:
                tier_pref = 1 if tier == "P2_heavy_frontier" else 0
            else:
                tier_pref = 1 if tier == "P1_high_pareto_workhorse" else 0
            peak_safe = 0 if (peak_active and e["off_peak_preferred"]) else 1
            q_ok = 1 if q_val >= min_q else 0
            ctx_val = int(e["context_window"]) if "context_window" in e else 0
            mega_ctx_pref = 1 if (canonical_task in MEGA_CONTEXT_TASKS and ctx_val >= 1_000_000) else 0
            ultra_pref = 1 if (effort_tier == "ultra" and e.get("default_effort") == "ultra") else 0
            cross_lin = 1 if (used_lineages and e["lineage"] not in used_lineages) else 0
            cross_reg = 1 if (used_regions and e["region"] not in used_regions) else 0
            return (-tier_pref, -mega_ctx_pref, -ultra_pref, -peak_safe, -q_ok, -cross_lin, -eff_score, -q_val, -cross_reg, e["id"])

        pool.sort(key=_sort_key)
        pick = pool[0]
        q_val = quality_scores[pick["quality_band"]]  # type: ignore[index]
        cost_val: int = pick["relative_cost_weight"]  # type: ignore[assignment]
        base_score = Rat(q_val, cost_val)
        best = set(pick["best_for"])  # type: ignore[arg-type]
        rote_bonus = Rat(5, 4) if (canonical_task == "rote_packaging" and str(pick["id"]) in ROTE_FREE_P1_MODELS) else mult_one
        eff_score = (
            base_score
            * (mult_task if (canonical_task in best or task in best) else mult_one)
            * (mult_dom if domain in best else mult_one)
            * rote_bonus
        )

        used_families.add(str(pick["family"]))
        used_clis.add(str(pick["cli"]))
        used_regions.add(str(pick["region"]))
        used_lineages.add(str(pick["lineage"]))

        item_payload: dict[str, object] = {
            "slot": len(selected) + 1,
            "id": pick["id"],
            "cli": pick["cli"],
            "model_arg": pick["model_arg"],
            "family": pick["family"],
            "region": pick["region"],
            "lineage": pick["lineage"],
            "pareto_tier": pick["pareto_tier"],
            "quality_band": pick["quality_band"],
            "quality_score": q_val,
            "relative_cost_weight": cost_val,
            "base_pareto_ratio": base_score.fmt_ratio(),
            "effective_score_ratio": eff_score.fmt_ratio(),
            "effective_score_dec": eff_score.fmt_dec2(),
            "h4_rl_allowed": pick["h4_rl_allowed"],
            "zdr_private_ok": pick["zdr_private_ok"],
            "off_peak_preferred": pick["off_peak_preferred"],
            "frontier_reserve_only": bool(pick.get("frontier_reserve_only", False)),
            "ro_flags": pick["ro_flags"],
            "canonical_launcher": CLI_CANONICAL_RO.get(str(pick["cli"]), str(pick["cli"])),
        }
        if str(pick["cli"]) == "codex":
            rec_eff = effort_tier if effort_tier is not None else TASK_DEFAULT_ASTRA_EFFORT.get(canonical_task, "high")
            if effort_tier is None and rec_eff == "ultra":
                rec_eff = "high"
            base_m = str(pick["model_arg"]).split("#", 1)[0]
            item_payload["recommended_effort"] = rec_eff
            item_payload["recommended_model_arg"] = f"{base_m}#{rec_eff}"
        if "context_window" in pick:
            item_payload["context_window"] = int(pick["context_window"])
        if "free_until" in pick:
            item_payload["free_until"] = str(pick["free_until"])
        selected.append(item_payload)

    return {
        "schema": SCHEMA_SELECT,
        "task": task,
        "canonical_task": canonical_task,
        "domain": domain,
        "private": private,
        "frontier": use_frontier,
        "effort_tier_override": effort_tier,
        "requested_count": count,
        "returned_count": len(selected),
        "partial": len(selected) < count,
        "distinct_lineages": sorted(used_lineages),
        "utc_context": {
            "hour": eff_hour,
            "weekday": eff_wday,
            "source": utc_source,
            "is_deepseek_peak": peak_active,
        },
        "excluded_counts": excluded,
        "selected": selected,
    }


def mark_status(db_path: str | os.PathLike[str], target: str, new_status: str) -> dict[str, object]:
    """Atomically update model/CLI status in model_pareto_db.json (fail-closed)."""
    if new_status not in VALID_STATUSES:
        raise ParetoError(f"invalid status {new_status!r}; expected one of {VALID_STATUSES}")
    needle = (target or "").strip()
    if not needle:
        raise ParetoError("empty --mark-status target rejected")
    p = os.fspath(db_path)
    if os.path.islink(p):
        raise ParetoError(f"refusing symlink DB target: {os.path.basename(p)}")
    parent = os.path.dirname(os.path.abspath(p))
    if not os.path.isdir(parent) or os.path.islink(parent):
        raise ParetoError(f"invalid DB parent directory: {os.path.basename(parent)}")

    db = load_db(p)
    matched_ids: list[str] = []
    for entry in db["models"]:  # type: ignore[misc]
        hit = (
            entry["id"] == needle
            or entry["model_arg"] == needle
            or entry["cli"] == needle
            or ("/" not in needle and entry["id"].startswith(needle + "/"))
        )
        if hit:
            entry["status"] = new_status
            matched_ids.append(entry["id"])

    if not matched_ids:
        raise ParetoError(f"no model or CLI matched {needle!r}; zero changes written")

    validate_db(db)
    serialized = format_db_json(db)
    raw = serialized.encode("utf-8")
    if len(raw) > MAX_DB_BYTES:
        raise ParetoError(f"updated DB size {len(raw)} B exceeds limit {MAX_DB_BYTES} B")

    tmp_path = os.path.join(parent, f".{os.path.basename(p)}.tmp.{os.getpid()}")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        try:
            os.write(fd, raw)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp_path, p)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise

    return {
        "target": needle,
        "status": new_status,
        "updated_ids": matched_ids,
        "db_bytes": len(raw),
    }


def render_table(db: dict[str, object]) -> str:
    """Render a compact <=18-line family-diverse live Pareto cheat-sheet table."""
    qs: dict[str, int] = db["quality_scores"]  # type: ignore[assignment]
    models: list[dict[str, object]] = db["models"]  # type: ignore[assignment]
    active_cnt = sum(1 for m in models if m["status"] == "active")
    exhausted = [m for m in models if m["status"] == "exhausted"]
    p0 = [m for m in models if m["pareto_tier"] == "P0_local_free" and m["status"] == "active"]
    p1 = [m for m in models if m["pareto_tier"] == "P1_high_pareto_workhorse" and m["status"] == "active"]
    p2 = [m for m in models if m["pareto_tier"] == "P2_heavy_frontier" and m["status"] == "active"]

    def _by_ratio(m: dict[str, object]) -> tuple[object, ...]:
        q = qs[m["quality_band"]]  # type: ignore[index]
        c: int = m["relative_cost_weight"]  # type: ignore[assignment]
        return (-Rat(q, c), -q, m["id"])

    p1.sort(key=_by_ratio)
    p2.sort(key=_by_ratio)

    # Family-diverse P1 ordering: top representative per unique family first, then next-best workhorses.
    p1_diverse: list[dict[str, object]] = []
    seen_fams: set[str] = set()
    p1_rest: list[dict[str, object]] = []
    for m in p1:
        fam = str(m["family"])
        if fam not in seen_fams:
            seen_fams.add(fam)
            p1_diverse.append(m)
        else:
            p1_rest.append(m)
    p1_ordered = p1_diverse + p1_rest

    lines: list[str] = [
        f"Aletheia Pareto Model DB ({db['updated']}) | active={active_cnt} exhausted={len(exhausted)} | DS 2x Peak: M-F 01-04/06-10 UTC | H4: 0 Claude rl_ml",
        "| Tier | ID | CLI | Fam/Reg | Q | C | Q/C | Flags |",
        "|---|---|---|---|---|---|---|---|",
    ]

    if p0:
        p0_names = ",".join(str(m["model_arg"]).replace("-b2-pro", "") for m in p0)
        lines.append(f"| P0 | {p0_names} | sili_standby | local | A/A+ | 1 | 80-88 | $0 triage (+leanchecker) |")

    p2_rows = p2[:4]
    footer_lines = 1 if exhausted else 0
    max_p1 = MAX_TABLE_LINES - len(lines) - len(p2_rows) - footer_lines
    for m in p1_ordered[:max_p1]:
        ratio = Rat(qs[m["quality_band"]], int(m["relative_cost_weight"])).fmt_dec2()  # type: ignore[index]
        flags: list[str] = []
        if m["off_peak_preferred"]:
            flags.append("off-peak")
        if not m["h4_rl_allowed"]:
            flags.append("non-RL")
        if "long_context_4m" in m["best_for"] or int(m.get("context_window", 0)) >= 4_000_000:  # type: ignore[operator]
            flags.append("4M-ctx")
        if m.get("free_until") == "2026-12-15":
            flags.append("FREE<=12-15")
        if ":batch" in str(m["model_arg"]):
            flags.append("async")
        lines.append(
            f"| P1 | {m['id']} | {m['cli']} | {m['family']}/{str(m['region'])[:3]} | {m['quality_band']} | {m['relative_cost_weight']} | {ratio} | {','.join(flags) or 'std'} |"
        )

    for m in p2_rows:
        ratio = Rat(qs[m["quality_band"]], int(m["relative_cost_weight"])).fmt_dec2()  # type: ignore[index]
        flags = ["frontier-reserve" if m.get("frontier_reserve_only") is True else "frontier-only"]
        if m["off_peak_preferred"]:
            flags.append("off-peak")
        if not m["h4_rl_allowed"]:
            flags.append("non-RL")
        lines.append(
            f"| P2 | {m['id']} | {m['cli']} | {m['family']}/{str(m['region'])[:3]} | {m['quality_band']} | {m['relative_cost_weight']} | {ratio} | {','.join(flags)} |"
        )

    if exhausted:
        ex_list = ", ".join(str(m["id"]) for m in exhausted)
        lines.append(f"EXHAUSTED (excluded until --mark-status active): {ex_list}")

    return "\n".join(lines[:MAX_TABLE_LINES])


def render_selection_text(res: dict[str, object]) -> str:
    uc: dict[str, object] = res["utc_context"]  # type: ignore[assignment]
    pk = "PEAK" if uc["is_deepseek_peak"] else "off-peak"
    lins = ",".join(str(x) for x in res.get("distinct_lineages", []))  # type: ignore[union-attr]
    lines = [
        f"[pareto] task={res['task']} domain={res['domain']} private={res['private']} frontier={res['frontier']} "
        f"utc={int(uc['hour']):02d}Z(wd={uc['weekday']},{pk}) panel={res['returned_count']}/{res['requested_count']} lineages=[{lins}]"
    ]
    for item in res["selected"]:  # type: ignore[misc]
        tier_tag = str(item["pareto_tier"]).split("_", 1)[0]
        eff_tag = f" effort={item['recommended_effort']}" if "recommended_effort" in item else ""
        launch_model = item.get("recommended_model_arg", item["model_arg"])
        lines.append(
            f"  {item['slot']}. {item['id']} | cli={item['cli']} model={item['model_arg']}{eff_tag} "
            f"| fam={item['family']} lin={item['lineage']} tier={tier_tag} q={item['quality_band']} "
            f"cost={item['relative_cost_weight']} score={item['effective_score_dec']} ({item['effective_score_ratio']})"
        )
        lines.append(f"     ro: {item['canonical_launcher']} --model {launch_model}  [{item['ro_flags']}]")
    if res["partial"]:
        lines.append("  [WARN] fewer diverse models matched than requested count.")
    return "\n".join(lines)


def _short_home_path(path: str) -> str:
    home = os.path.expanduser("~")
    ap = os.path.abspath(os.path.expanduser(path))
    return "~" + ap[len(home):] if ap.startswith(home + os.sep) else ap


def _read_log_head(path: str, max_bytes: int = 4096) -> str:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return ""
    try:
        return os.read(fd, max_bytes).decode("utf-8", "replace")
    except OSError:
        return ""
    finally:
        os.close(fd)


def _classify_peer_log_ext(filename: str, head_text: str) -> tuple[str, str | None, str, bool, str | None]:
    """Classify a scratch LOG_* file into (cli, free_standout, lineage, is_astra_ultra, bench_key)."""
    low = filename.lower()
    toks = set(re.split(r"[^a-z0-9]+", low))
    head_low = head_text.lower()

    is_subq = "subq" in toks or "savant" in toks or "subq-savant" in head_low
    is_ember11 = "muse-ember-1.1" in head_low or ("ember" in toks and "1" in toks)
    is_ultra = (
        "ultra" in toks
        or "gpt-6.3-astra#ultra" in head_low
        or "model_reasoning_effort=ultra" in head_low
        or '"reasoning_effort":"ultra"' in head_low
        or '"reasoning_effort": "ultra"' in head_low
    )
    is_ea_head = any(k in head_low for k in ("deepseek", "glm-5", "qwen", "hy4", "mimo", "solar-mini"))
    is_mistral = "mistral" in toks or "mistral-large-4" in head_low or "mistral" in head_low
    is_qwen4 = "qwen4-max" in head_low or ("qwen" in toks and "3" not in toks)

    if "codex" in toks or "astra" in toks:
        return "codex", None, "north_america", is_ultra, None
    if is_subq:
        return "opencode", "opencode/subq-savant-1.4-free", "long_context_4m", False, "free_subq_savant_4m"
    if "opencode" in toks:
        if is_ember11 or "muse" in toks:
            return "opencode", "muse-ember-1.1", "north_america", False, "free_muse_ember_1_1"
        if is_ea_head or "glm" in toks or "deepseek" in toks or "hy4" in toks:
            return "opencode", None, "east_asia", False, None
        return "opencode", None, "north_america", False, None
    if "muse" in toks or "ember" in toks:
        if is_ember11 or ("wonder" not in toks and "wonder" not in head_low and "spark" not in toks):
            return "muse", "muse-ember-1.1", "north_america", False, "free_muse_ember_1_1"
        return "muse", None, "north_america", False, None
    if "qwen" in toks:
        return "qwen", None, "east_asia", False, ("east_asia_qwen4_max" if is_qwen4 else None)
    if "vibe" in toks or "mistral" in toks:
        if is_mistral or not is_ea_head:
            return "vibe", None, "europe", False, "europe_mistral_large_4"
        return "vibe", None, "east_asia", False, None
    if "hermes" in toks:
        if is_ember11:
            return "hermes", "muse-ember-1.1", "north_america", False, "free_muse_ember_1_1"
        return "hermes", None, "east_asia", False, None
    if "commandcode" in toks or "cmdcode" in toks or "inkling" in toks:
        if is_ember11:
            return "commandcode", "muse-ember-1.1", "north_america", False, "free_muse_ember_1_1"
        if "inkling" in toks or "inkling" in head_low:
            return "commandcode", None, "north_america", False, None
        return "commandcode", None, "east_asia", False, None
    if "devin" in toks or "fusion" in toks or "swe" in toks:
        return "devin", None, "north_america", False, None
    if "claude" in toks or "opus" in toks or "sonnet" in toks:
        return "claude", None, "north_america", False, None

    if '"thread.started"' in head_low:
        return "codex", None, "north_america", is_ultra, None
    if "muse:" in head_low:
        return (
            "muse",
            ("muse-ember-1.1" if is_ember11 else None),
            "north_america",
            False,
            ("free_muse_ember_1_1" if is_ember11 else None),
        )
    if '"sessionid":"ses_' in head_low:
        return (
            "opencode",
            ("opencode/subq-savant-1.4-free" if is_subq else None),
            ("long_context_4m" if is_subq else ("east_asia" if is_ea_head else "north_america")),
            False,
            ("free_subq_savant_4m" if is_subq else None),
        )
    return "other", None, "other", False, None


def _classify_peer_log(filename: str, head_text: str) -> tuple[str, str | None]:
    """Classify a scratch LOG_* file into (cli_name, free_standout_key_or_None)."""
    cli_name, free_tag, _lin, _ultra, _bench = _classify_peer_log_ext(filename, head_text)
    return cli_name, free_tag


def audit_recent_peers(
    scratch_dir: str | os.PathLike[str],
    *,
    window_hours: int = 12,
    now_epoch: float | None = None,
) -> dict[str, object]:
    """Fail-open trailing peer & cognitive-lineage diversity telemetry over LOG_* files."""
    if not (_is_strict_int(window_hours) and 1 <= window_hours <= 168):
        raise ParetoError(f"window_hours must be int in 1..168 (got {window_hours!r})")
    raw_dir = os.path.expanduser(os.fspath(scratch_dir))
    shown_dir = _short_home_path(raw_dir)
    now_ts = time.time() if now_epoch is None else float(now_epoch)
    cutoff = now_ts - float(window_hours * 3600)

    cli_counts: dict[str, int] = {}
    lineage_counts: dict[str, int] = {k: 0 for k in VALID_LINEAGES}
    free_standouts: dict[str, int] = {
        "muse-ember-1.1": 0,
        "opencode/subq-savant-1.4-free": 0,
    }
    bench_rep: dict[str, int] = {
        "europe_mistral_large_4": 0,
        "east_asia_qwen4_max": 0,
        "free_muse_ember_1_1": 0,
        "free_subq_savant_4m": 0,
    }
    astra_ultra_runs = 0
    note = ""
    try:
        if not os.path.isdir(raw_dir):
            note = "directory_unavailable"
            names: list[str] = []
        else:
            names = sorted(os.listdir(raw_dir))
    except OSError:
        note = "directory_unreadable"
        names = []

    total = 0
    for name in names:
        if not name.startswith("LOG_"):
            continue
        full = os.path.join(raw_dir, name)
        try:
            st = os.lstat(full)
        except OSError:
            continue
        if not os.path.isfile(full) or os.path.islink(full):
            continue
        if st.st_mtime < cutoff:
            continue
        head = _read_log_head(full, 4096)
        cli_name, free_tag, lin_name, is_ultra, bench_key = _classify_peer_log_ext(name, head)
        cli_counts[cli_name] = cli_counts.get(cli_name, 0) + 1
        if lin_name in lineage_counts:
            lineage_counts[lin_name] += 1
        else:
            lineage_counts["other"] = lineage_counts.get("other", 0) + 1
        if free_tag is not None and free_tag in free_standouts:
            free_standouts[free_tag] += 1
        if bench_key is not None and bench_key in bench_rep:
            bench_rep[bench_key] += 1
        if cli_name == "codex" and is_ultra:
            astra_ultra_runs += 1
        total += 1

    codex_cnt = cli_counts.get("codex", 0)
    cli_share_pct = (
        {k: Rat(v * 100, total).fmt_dec2() for k, v in sorted(cli_counts.items())}
        if total > 0
        else {}
    )
    lineage_share_pct = (
        {k: Rat(v * 100, total).fmt_dec2() for k, v in sorted(lineage_counts.items()) if v > 0}
        if total > 0
        else {}
    )
    lin_sum_sq = sum(v * v for v in lineage_counts.values())
    h_lin = Rat(lin_sum_sq, total * total) if total > 0 else Rat(0, 1)
    h_lin_exceeds_half = total >= 3 and (2 * lin_sum_sq > total * total)
    ultra_overuse = codex_cnt >= 3 and (3 * astra_ultra_runs > codex_cnt)
    codex_ratio = Rat(codex_cnt, total).fmt_ratio() if total > 0 else "0/1"
    codex_pct = Rat(codex_cnt * 100, total).fmt_dec2() if total > 0 else "0.00"
    free_total = free_standouts["muse-ember-1.1"] + free_standouts["opencode/subq-savant-1.4-free"]
    free_pct = Rat(free_total * 100, total).fmt_dec2() if total > 0 else "0.00"
    unused_free = [k for k, v in free_standouts.items() if v == 0]
    missing_bench = [k for k, v in bench_rep.items() if v == 0]

    codex_gt_60 = total >= 3 and (codex_cnt * 5 > total * 3)
    warn = False
    banner = ""
    if codex_gt_60 and unused_free:
        warn = True
        banner = (
            f"[PEER-DIVERSITY WARN] codex={codex_cnt}/{total} ({codex_pct}% > 60%), H_lin={h_lin.fmt_dec2()} ({h_lin.fmt_ratio()}), "
            f"while free standouts unused: {', '.join(unused_free)}; "
            f"reserve gpt-6.3-astra for frontier challenges and triangulate across Europe (vibe/mistral-large-4-0), "
            f"East Asia (qwen/qwen4-max), FREE muse-ember-1.1 & 4M subq-savant-1.4-free."
        )
    elif codex_gt_60:
        warn = True
        banner = (
            f"[PEER-DIVERSITY WARN] codex={codex_cnt}/{total} ({codex_pct}% > 60%), H_lin={h_lin.fmt_dec2()} ({h_lin.fmt_ratio()}); "
            f"free standouts only {free_total}/{total} ({free_pct}%: "
            f"muse-ember-1.1={free_standouts['muse-ember-1.1']}, "
            f"opencode/subq-savant-1.4-free={free_standouts['opencode/subq-savant-1.4-free']}); "
            f"reserve gpt-6.3-astra for frontier challenges and broaden cross-lineage 9-CLI bench usage."
        )
    elif h_lin_exceeds_half or ultra_overuse:
        warn = True
        reasons = []
        if h_lin_exceeds_half:
            reasons.append(f"H_lin={h_lin.fmt_dec2()} ({h_lin.fmt_ratio()} > 1/2)")
        if ultra_overuse:
            reasons.append(f"astra_ultra={astra_ultra_runs}/{codex_cnt} (> 1/3 cap)")
        banner = (
            f"[PEER-DIVERSITY WARN] cognitive-lineage concentration ({'; '.join(reasons)}); "
            f"missing bench perspectives: {', '.join(missing_bench) or 'none'}."
        )

    res: dict[str, object] = {
        "schema": SCHEMA_PEER_AUDIT,
        "scratch_dir": shown_dir,
        "window_hours": window_hours,
        "total_runs": total,
        "cli_counts": dict(sorted(cli_counts.items())),
        "cli_share_pct": cli_share_pct,
        "lineage_counts": lineage_counts,
        "lineage_share_pct": lineage_share_pct,
        "lineage_herfindahl_ratio": h_lin.fmt_ratio(),
        "lineage_herfindahl_dec": h_lin.fmt_dec2(),
        "lineage_herfindahl_exceeds_half": h_lin_exceeds_half,
        "free_standouts": free_standouts,
        "unused_free_standouts": unused_free,
        "bench_representation": bench_rep,
        "missing_bench_perspectives": missing_bench,
        "codex_count": codex_cnt,
        "codex_share_ratio": codex_ratio,
        "codex_share_pct": codex_pct,
        "astra_ultra_count": astra_ultra_runs,
        "ultra_overuse": ultra_overuse,
        "warning": warn,
        "warning_banner": banner,
        "status": "WARN" if warn else "OK",
    }
    if note:
        res["note"] = note
    return res


def render_peer_audit_text(res: dict[str, object]) -> str:
    cli_counts: dict[str, int] = res["cli_counts"]  # type: ignore[assignment]
    cli_share: dict[str, str] = res["cli_share_pct"]  # type: ignore[assignment]
    lin_counts: dict[str, int] = res["lineage_counts"]  # type: ignore[assignment]
    lin_share: dict[str, str] = res["lineage_share_pct"]  # type: ignore[assignment]
    free_s: dict[str, int] = res["free_standouts"]  # type: ignore[assignment]
    bench_s: dict[str, int] = res["bench_representation"]  # type: ignore[assignment]
    shares = ", ".join(f"{k}={v}({cli_share[k]}%)" for k, v in cli_counts.items()) or "none"
    lshares = ", ".join(f"{k}={v}({lin_share[k]}%)" for k, v in lin_counts.items() if v > 0) or "none"
    lines = [
        f"[peer-diversity] dir={res['scratch_dir']} window={res['window_hours']}h total={res['total_runs']} "
        f"H_lin={res['lineage_herfindahl_dec']} ({res['lineage_herfindahl_ratio']}) status={res['status']}",
        f"  cli_share: {shares}",
        f"  lineage_share: {lshares}",
        f"  bench: europe_mistral={bench_s['europe_mistral_large_4']}, east_asia_qwen4={bench_s['east_asia_qwen4_max']}, "
        f"free_ember11={free_s['muse-ember-1.1']}, free_subq4m={free_s['opencode/subq-savant-1.4-free']} | "
        f"astra_ultra={res['astra_ultra_count']}/{res['codex_count']}",
    ]
    if res.get("note"):
        lines.append(f"  note: {res['note']}")
    if res["warning"]:
        lines.append(f"  {res['warning_banner']}")
    return "\n".join(lines)


def _clone_db(db: dict[str, object]) -> dict[str, object]:
    return parse_strict_json(format_db_json(db))  # type: ignore[return-value]


def _expect_rejected(label: str, fn: object) -> tuple[bool, str]:
    try:
        fn()  # type: ignore[operator]
    except ParetoError as exc:
        return True, f"rejected:{exc}"
    return False, f"{label}: unexpectedly accepted"


def run_selftest(db_path: str | os.PathLike[str] = DEFAULT_DB_PATH) -> tuple[int, dict[str, object]]:
    """Run 25 genuine R5 positive + negative controls (0 bare asserts, 3x -I bit-exact)."""
    import tempfile

    p = os.fspath(db_path)
    checks: list[dict[str, object]] = []

    def rec(cid: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "pass": bool(ok), "detail": detail})

    # C01: Live DB schema, strict typing, size < 10 KB, zero banned/H4 defects
    with open(p, "rb") as handle:
        raw_bytes = handle.read()
    db = load_db(p)
    models: list[dict[str, object]] = db["models"]  # type: ignore[assignment]
    c01_ok = db["schema"] == SCHEMA_DB and len(raw_bytes) < MAX_DB_BYTES and len(models) >= 18
    rec("C01_db_schema_and_size", c01_ok, f"models={len(models)} bytes={len(raw_bytes)}<{MAX_DB_BYTES}")

    # C02: H4 blocks ALL Claude models on rl_ml across every task/frontier combo
    h4_leaks: list[str] = []
    for t_name, use_f in (("non_rl_systems", False), ("delta_audit", False), ("pre_spend", False), ("full_audit", True), ("hard_proof", True)):
        r = select_panel(db, task=t_name, domain="rl_ml", frontier=use_f, count=4, utc_hour=14, utc_weekday=2)
        for s in r["selected"]:  # type: ignore[misc]
            if s["cli"] == "claude" or s["family"] == "claude" or "claude" in s["model_arg"].lower():
                h4_leaks.append(f"{t_name}:{s['id']}")
    rec("C02_h4_blocks_all_claude_on_rl_ml", len(h4_leaks) == 0, f"leaks={len(h4_leaks)}")

    # C03: R5 negative control — corrupted DB setting h4_rl_allowed=True on Claude must fail closed
    bad_h4 = _clone_db(db)
    for m in bad_h4["models"]:  # type: ignore[misc]
        if m["cli"] == "claude":
            m["h4_rl_allowed"] = True
            break
    ok, det = _expect_rejected("C03", lambda: validate_db(bad_h4))
    rec("C03_h4_corrupted_db_rejected", ok, det)

    # C04: Exhausted opencode-go and grok excluded across all tasks (active opencode/subq-savant-1.4-free allowed)
    ex_leaks: list[str] = []
    for t_name in (
        "triage",
        "delta_audit",
        "full_audit",
        "pre_spend",
        "hard_proof",
        "non_rl_systems",
        "mega_context_weave",
        "cross_org_convergence",
        "corpus_braiding",
        "fast_engineering",
        "pr_hygiene",
        "scaffold_and_bench",
        "routine_review",
        "frontier_open_problem",
        "novel_proof",
        "hard_kernel_breakthrough",
    ):
        r = select_panel(db, task=t_name, domain="general", count=4, utc_hour=14, utc_weekday=2)
        for s in r["selected"]:  # type: ignore[misc]
            if s["id"].startswith(("opencode-go/", "grok/")):
                ex_leaks.append(f"{t_name}:{s['id']}")
    rec("C04_exhausted_clis_excluded", len(ex_leaks) == 0, f"leaks={len(ex_leaks)}")

    # C05: Zero ZDR filtering under PI retention policy (free & 4M subq-savant selectable even w/ legacy --private)
    r_pub = select_panel(db, task="full_audit", domain="rl_ml", private=False, count=2, utc_hour=14, utc_weekday=2)
    r_priv = select_panel(db, task="full_audit", domain="rl_ml", private=True, count=2, utc_hour=14, utc_weekday=2)
    has_subq_pub = any(s["id"] == "opencode/subq-savant-1.4-free" for s in r_pub["selected"])  # type: ignore[misc]
    has_subq_priv = any(s["id"] == "opencode/subq-savant-1.4-free" for s in r_priv["selected"])  # type: ignore[misc]
    zero_zdr_drops = r_priv["excluded_counts"]["non_zdr_private"] == 0  # type: ignore[index]
    rec("C05_no_zdr_filtering_retention_policy", has_subq_pub and has_subq_priv and zero_zdr_drops, f"subq_pub={has_subq_pub} subq_priv={has_subq_priv}")

    # C06: delta_audit selects P1 workhorses (DS Flash / Mistral / GLM-5.3), NEVER P2 frontier or P0 local
    r_da_off = select_panel(db, task="delta_audit", domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
    r_da_pk = select_panel(db, task="delta_audit", domain="rl_ml", count=2, utc_hour=8, utc_weekday=2)
    da_ids_off = [s["id"] for s in r_da_off["selected"]]  # type: ignore[misc]
    da_ids_pk = [s["id"] for s in r_da_pk["selected"]]  # type: ignore[misc]
    all_p1 = all(s["pareto_tier"] == "P1_high_pareto_workhorse" for s in r_da_off["selected"] + r_da_pk["selected"])  # type: ignore[operator]
    no_frontier = not any(m in da_ids_off + da_ids_pk for m in ("codex/gpt-6.3-astra", "codex/gpt-6.3-astra-ultra", "qwen/qwen4-max", "commandcode/deepseek-v4-pro", "muse/wonder-full-1.0", "claude/opus-5-5"))
    expected_workhorses = (
        "hermes/deepseek-v4.1-flash-1017" in da_ids_off
        and "vibe/mistral-large-4-0" in da_ids_off
        and "commandcode/glm-5.3" in da_ids_pk
        and "vibe/mistral-large-4-0" in da_ids_pk
    )
    rec("C06_delta_audit_prefers_p1_not_frontier", all_p1 and no_frontier and expected_workhorses, f"off={da_ids_off} pk={da_ids_pk}")

    # C07: Peak window avoids DeepSeek M-F 01-04 & 06-10 UTC; weekend off-peak allows DeepSeek
    r_mon_02 = select_panel(db, task="delta_audit", domain="rl_ml", count=2, utc_hour=2, utc_weekday=0)
    r_fri_08 = select_panel(db, task="delta_audit", domain="rl_ml", count=2, utc_hour=8, utc_weekday=4)
    r_pre_pk = select_panel(db, task="pre_spend", domain="rl_ml", count=2, utc_hour=8, utc_weekday=2)
    r_sat_02 = select_panel(db, task="delta_audit", domain="rl_ml", count=2, utc_hour=2, utc_weekday=5)
    c07_ok = (
        r_mon_02["utc_context"]["is_deepseek_peak"] is True  # type: ignore[index]
        and r_fri_08["utc_context"]["is_deepseek_peak"] is True  # type: ignore[index]
        and r_sat_02["utc_context"]["is_deepseek_peak"] is False  # type: ignore[index]
        and all(not s["off_peak_preferred"] for s in r_mon_02["selected"] + r_fri_08["selected"] + r_pre_pk["selected"])  # type: ignore[operator]
        and any("deepseek-v4.1-flash" in s["model_arg"] for s in r_sat_02["selected"])  # type: ignore[misc]
    )
    rec("C07_peak_window_avoids_deepseek", c07_ok, f"pre_pk={[s['id'] for s in r_pre_pk['selected']]} sat={[s['id'] for s in r_sat_02['selected']]}")  # type: ignore[misc]

    # C08: R5 negative control — all banned latency-markup variants rejected fail-closed
    markup_ok = True
    for variant in ("deepseek-v4.1-flash-ultrafast", "mimo-v2.6-ultraspeed", "glm-5.3-fast", "glm-5.3-flashx", "qwen3.8-max-prime", "glm-5.3-highspeed"):
        bad = _clone_db(db)
        bad["models"][3]["model_arg"] = variant  # type: ignore[index]
        ok_v, _ = _expect_rejected(variant, lambda b=bad: validate_db(b))
        if not ok_v:
            markup_ok = False
    rec("C08_banned_markup_variants_rejected", markup_ok, "checked=6")

    # C09: R5 control — retired gpt-*-luna & glm-5.2 rejected fail-closed; contributor/iceman allowed (0 ZDR bans)
    ret_ok = True
    for variant in ("gpt-6-luna", "gpt-5.6-luna", "glm-5.2"):
        bad = _clone_db(db)
        bad["models"][3]["model_arg"] = variant  # type: ignore[index]
        ok_v, _ = _expect_rejected(variant, lambda b=bad: validate_db(b))
        if not ok_v:
            ret_ok = False
    for allowed_variant in ("muse-spark-1.3-contributor", "iceman-free"):
        ok_db = _clone_db(db)
        ok_db["models"][3]["model_arg"] = allowed_variant  # type: ignore[index]
        try:
            validate_db(ok_db)
        except ParetoError:
            ret_ok = False
    rec("C09_banned_retired_rejected_contributors_allowed", ret_ok, "retired=3 allowed=2")

    # C10: R5 negative control — qwen4-max outside qwen CLI & banned opencode-go models rejected
    cross_ok = True
    for bad_cli, bad_mod in (
        ("opencode", "qwen4-max"),
        ("commandcode", "qwen4-max"),
        ("opencode", "opencode-go/deepseek-v4-pro"),
        ("opencode", "opencode-go/kimi-k3"),
        ("hermes", "opencode-go/glm-5.3"),
    ):
        bad = _clone_db(db)
        bad["models"][3]["cli"] = bad_cli  # type: ignore[index]
        bad["models"][3]["model_arg"] = bad_mod  # type: ignore[index]
        ok_v, _ = _expect_rejected(f"{bad_cli}:{bad_mod}", lambda b=bad: validate_db(b))
        if not ok_v:
            cross_ok = False
    rec("C10_banned_cross_cli_rejected", cross_ok, "checked=5")

    # C11: Strict cross-family AND cross-CLI diversity across full task x domain x peak grid
    div_ok = True
    grid_count = 0
    for t_name in (
        "triage",
        "delta_audit",
        "full_audit",
        "pre_spend",
        "hard_proof",
        "non_rl_systems",
        "mega_context_weave",
        "cross_org_convergence",
        "corpus_braiding",
        "fast_engineering",
        "pr_hygiene",
        "scaffold_and_bench",
        "routine_review",
        "frontier_open_problem",
        "novel_proof",
        "hard_kernel_breakthrough",
    ):
        for dom in VALID_DOMAINS:
            for hr in (2, 14):
                for cnt in (2, 3):
                    r = select_panel(db, task=t_name, domain=dom, count=cnt, utc_hour=hr, utc_weekday=2)
                    fams = [s["family"] for s in r["selected"]]  # type: ignore[misc]
                    clis = [s["cli"] for s in r["selected"]]  # type: ignore[misc]
                    if len(set(fams)) != len(fams) or len(set(clis)) != len(clis) or len(fams) < 2:
                        div_ok = False
                    grid_count += 1
    rec("C11_cross_family_and_cross_cli_diversity", div_ok, f"grid_cases={grid_count}")

    # C12: Atomic --mark-status round-trip + invalid target/status fail-closed on isolated temp copy
    c12_ok = False
    c12_det = ""
    with tempfile.TemporaryDirectory(prefix="pareto_selftest_") as tmpdir:
        tmp_db = os.path.join(tmpdir, "model_pareto_db.json")
        with open(tmp_db, "wb") as handle:
            handle.write(raw_bytes)
        res_on = mark_status(tmp_db, "opencode-go", "active")
        db_on = load_db(tmp_db)
        r_pk_on = select_panel(db_on, task="delta_audit", domain="rl_ml", count=2, utc_hour=8, utc_weekday=2)
        has_go_glm = any(s["id"] == "opencode-go/glm-5.3" for s in r_pk_on["selected"])  # type: ignore[misc]
        res_off = mark_status(tmp_db, "opencode-go", "exhausted")
        with open(tmp_db, "rb") as handle:
            restored_bytes = handle.read()
        restored_exact = restored_bytes == raw_bytes
        ok_bad_t, _ = _expect_rejected("bad_target", lambda: mark_status(tmp_db, "no-such-cli", "active"))
        ok_bad_s, _ = _expect_rejected("bad_status", lambda: mark_status(tmp_db, "grok", "paused"))
        with open(tmp_db, "rb") as handle:
            still_exact = handle.read() == raw_bytes
        c12_ok = (
            len(res_on["updated_ids"]) == 2  # type: ignore[arg-type]
            and len(res_off["updated_ids"]) == 2  # type: ignore[arg-type]
            and has_go_glm
            and restored_exact
            and ok_bad_t
            and ok_bad_s
            and still_exact
            and int(res_on["db_bytes"]) < MAX_DB_BYTES
        )
        c12_det = f"on={len(res_on['updated_ids'])} go_glm={has_go_glm} exact_restore={restored_exact}"  # type: ignore[arg-type]
    rec("C12_mark_status_atomic_roundtrip", c12_ok, c12_det)

    # C13: R3 strict JSON (dup keys, NaN, bool-as-int, float/zero/neg cost weight) rejected
    r3_ok = True
    ok_dup, _ = _expect_rejected("dup", lambda: parse_strict_json('{"a":1,"a":2}'))
    ok_nan, _ = _expect_rejected("nan", lambda: parse_strict_json('{"a":NaN}'))
    r3_ok = r3_ok and ok_dup and ok_nan
    for bad_cost in (True, False, 0, -3, 2.5, "2"):
        bad = _clone_db(db)
        bad["models"][3]["relative_cost_weight"] = bad_cost  # type: ignore[index]
        ok_c, _ = _expect_rejected(f"cost={bad_cost!r}", lambda b=bad: validate_db(b))
        if not ok_c:
            r3_ok = False
    rec("C13_strict_json_and_typing_rejected", r3_ok, "checked=8")

    # C14: Frontier reserved for pre_spend/hard_proof/p0_final_audit/--frontier; non_rl_systems unlocks Claude Sonnet
    r_fa = select_panel(db, task="full_audit", domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
    r_fa_f = select_panel(db, task="full_audit", domain="rl_ml", frontier=True, count=2, utc_hour=14, utc_weekday=2)
    r_p0 = select_panel(db, task="p0_final_audit", domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
    r_hp = select_panel(db, task="hard_proof", domain="lean_c", count=2, utc_hour=14, utc_weekday=2)
    r_nrl = select_panel(db, task="non_rl_systems", domain="general", count=2, utc_hour=14, utc_weekday=2)
    c14_ok = (
        all(s["pareto_tier"] == "P1_high_pareto_workhorse" for s in r_fa["selected"])  # type: ignore[misc]
        and all(s["pareto_tier"] == "P2_heavy_frontier" for s in r_fa_f["selected"])  # type: ignore[misc]
        and all(s["pareto_tier"] == "P2_heavy_frontier" for s in r_p0["selected"])  # type: ignore[misc]
        and all(s["pareto_tier"] == "P2_heavy_frontier" for s in r_hp["selected"])  # type: ignore[misc]
        and any(s["id"] == "claude/sonnet-5-5" for s in r_nrl["selected"])  # type: ignore[misc]
    )
    rec("C14_frontier_and_non_rl_routing", c14_ok, f"p0={[s['id'] for s in r_p0['selected']]} nrl={[s['id'] for s in r_nrl['selected']]}")  # type: ignore[misc]

    # C15: --table strictly bounded <= 18 lines and includes P0/P1/P2/EXHAUSTED + diverse P1 families
    tbl = render_table(db)
    tbl_lines = tbl.splitlines()
    c15_ok = (
        1 <= len(tbl_lines) <= MAX_TABLE_LINES
        and "| P0 |" in tbl
        and "| P1 |" in tbl
        and "| P2 |" in tbl
        and "EXHAUSTED" in tbl
        and "muse/" in tbl
        and "inkling" in tbl
        and "mistral" in tbl
    )
    rec("C15_table_bounded_le18_lines", c15_ok, f"lines={len(tbl_lines)}/{MAX_TABLE_LINES}")

    # C16: R5 security control — symlink DB target rejected fail-closed on mark_status
    c16_ok = False
    det16 = ""
    with tempfile.TemporaryDirectory(prefix="pareto_sym_") as tmpdir:
        real_db = os.path.join(tmpdir, "real.json")
        link_db = os.path.join(tmpdir, "link.json")
        with open(real_db, "wb") as handle:
            handle.write(raw_bytes)
        os.symlink(real_db, link_db)
        c16_ok, det16 = _expect_rejected("symlink", lambda: mark_status(link_db, "grok", "active"))
    rec("C16_symlink_mark_status_rejected", c16_ok, det16)

    # C17: R5 CLI arg parser negative controls — invalid task/domain/hour/count/unknown flag fail closed
    cli_ok = True
    for bad_argv in (
        ["--task", "bogus"],
        ["--task", "delta_audit", "--domain", "bad_dom"],
        ["--task", "delta_audit", "--utc-hour", "24"],
        ["--task", "delta_audit", "--count", "0"],
        ["--unknown-flag"],
    ):
        ok_a, _ = _expect_rejected("cli", lambda a=bad_argv: parse_cli_args(a))
        if not ok_a:
            cli_ok = False
    rec("C17_cli_invalid_args_rejected", cli_ok, "checked=5")

    # C18: Codex (gpt-6.3-astra xhigh/ultra) frontier-reserve wiring, canonical launcher, H4 safety, and negative controls
    codex_by_id = {str(m["id"]): m for m in models if m["cli"] == "codex"}
    has_cx_entries = (
        "codex/gpt-6.3-astra" in codex_by_id
        and "codex/gpt-6.3-astra-ultra" in codex_by_id
        and codex_by_id["codex/gpt-6.3-astra"]["model_arg"] == "gpt-6.3-astra"
        and codex_by_id["codex/gpt-6.3-astra-ultra"]["model_arg"] == "gpt-6.3-astra#ultra"
        and codex_by_id["codex/gpt-6.3-astra"]["pareto_tier"] == "P2_heavy_frontier"
        and codex_by_id["codex/gpt-6.3-astra-ultra"]["pareto_tier"] == "P2_heavy_frontier"
        and codex_by_id["codex/gpt-6.3-astra"].get("frontier_reserve_only") is True
        and codex_by_id["codex/gpt-6.3-astra-ultra"].get("frontier_reserve_only") is True
        and codex_by_id["codex/gpt-6.3-astra"]["h4_rl_allowed"] is True
        and codex_by_id["codex/gpt-6.3-astra-ultra"]["h4_rl_allowed"] is True
    )
    r_cx_pre = select_panel(db, task="pre_spend", domain="rl_ml", count=2, utc_hour=8, utc_weekday=2)
    r_cx_hp = select_panel(db, task="hard_proof", domain="lean_c", count=2, utc_hour=14, utc_weekday=2)
    r_cx_fa = select_panel(db, task="full_audit", domain="rl_ml", count=5, utc_hour=14, utc_weekday=2)
    cx_frontier_top1 = True
    for ft in ("frontier_open_problem", "novel_proof", "hard_kernel_breakthrough"):
        rf = select_panel(db, task=ft, domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
        if not rf["selected"] or rf["selected"][0]["model_arg"] != "gpt-6.3-astra":  # type: ignore[index]
            cx_frontier_top1 = False
    cx_blocked_non_frontier = True
    for nt in ("full_audit", "fast_engineering", "pr_hygiene", "scaffold_and_bench", "routine_review", "mega_context_weave", "cross_org_convergence", "corpus_braiding"):
        rn = select_panel(db, task=nt, domain="rl_ml", count=5, utc_hour=14, utc_weekday=2)
        if any(s["cli"] == "codex" for s in rn["selected"]):  # type: ignore[misc]
            cx_blocked_non_frontier = False
        if nt != "full_audit":
            rnf = select_panel(db, task=nt, domain="rl_ml", frontier=True, count=5, utc_hour=14, utc_weekday=2)
            if any(s["cli"] == "codex" for s in rnf["selected"]):  # type: ignore[misc]
                cx_blocked_non_frontier = False
    cx_pre_hits = [s for s in r_cx_pre["selected"] if s["cli"] == "codex"]  # type: ignore[misc]
    cx_hp_hits = [s for s in r_cx_hp["selected"] if s["cli"] == "codex"]  # type: ignore[misc]
    cx_fa_hits = [s for s in r_cx_fa["selected"] if s["cli"] == "codex"]  # type: ignore[misc]
    cx_launcher_ok = all(
        s["canonical_launcher"] == "ext_worker_run.py --cli codex --read-only"
        for s in cx_pre_hits + cx_hp_hits
    )
    cx_neg_ok = True
    for bad_mod in ("gpt-6-luna", "qwen4-max"):
        bad_cx = _clone_db(db)
        bad_cx["models"][3]["cli"] = "codex"  # type: ignore[index]
        bad_cx["models"][3]["model_arg"] = bad_mod  # type: ignore[index]
        ok_neg, _ = _expect_rejected(f"codex:{bad_mod}", lambda b=bad_cx: validate_db(b))
        if not ok_neg:
            cx_neg_ok = False
    c18_ok = (
        has_cx_entries
        and len(cx_pre_hits) == 1
        and len(cx_hp_hits) == 1
        and len(cx_fa_hits) == 0
        and cx_frontier_top1
        and cx_blocked_non_frontier
        and cx_launcher_ok
        and cx_neg_ok
    )
    rec("C18_codex_astra_frontier_reserve_controls", c18_ok, f"entries={len(codex_by_id)} top1={cx_frontier_top1} blocked_non_f={cx_blocked_non_frontier} neg={cx_neg_ok}")

    # C19: opencode/subq-savant-1.4-free (4M ctx, FREE) ranks #1 default for mega_context_weave/cross_org_convergence/corpus_braiding
    subq_ok = True
    for mt in ("mega_context_weave", "cross_org_convergence", "corpus_braiding"):
        for dom in VALID_DOMAINS:
            for hr in (2, 14):
                rm = select_panel(db, task=mt, domain=dom, count=2, utc_hour=hr, utc_weekday=2)
                sel = rm["selected"]  # type: ignore[assignment]
                if (
                    not sel
                    or sel[0]["id"] != "opencode/subq-savant-1.4-free"  # type: ignore[index]
                    or sel[0].get("context_window") != 4_000_000  # type: ignore[index]
                    or any(s["cli"] == "codex" for s in sel)  # type: ignore[misc]
                ):
                    subq_ok = False
    rec("C19_subq_savant_4m_convergence_default", subq_ok, "tasks=3 domains=3 hours=2")

    # C20: muse-ember-1.1 (FREE<=2026-12-15 across muse/opencode/commandcode/hermes) ranks #1 default for fast/hygiene/bench/routine
    ember_clis = {str(m["cli"]) for m in models if "ember-1.1" in str(m["id"])}
    ember_ok = ember_clis >= {"muse", "opencode", "commandcode", "hermes"}
    for ft in ("fast_engineering", "pr_hygiene", "scaffold_and_bench", "routine_review"):
        for dom in VALID_DOMAINS:
            for hr in (2, 14):
                rf = select_panel(db, task=ft, domain=dom, count=2, utc_hour=hr, utc_weekday=2)
                sel = rf["selected"]  # type: ignore[assignment]
                if (
                    not sel
                    or sel[0]["id"] != "muse/ember-1.1"  # type: ignore[index]
                    or sel[0]["model_arg"] != "muse-ember-1.1"  # type: ignore[index]
                    or sel[0].get("free_until") != "2026-12-15"  # type: ignore[index]
                    or any(s["cli"] == "codex" for s in sel)  # type: ignore[misc]
                ):
                    ember_ok = False
    # Fallback test: if muse/ember-1.1 is exhausted, opencode/muse-ember-1.1-free takes #1
    db_no_muse = _clone_db(db)
    for m in db_no_muse["models"]:  # type: ignore[misc]
        if m["id"] == "muse/ember-1.1":
            m["status"] = "exhausted"
    rf_fb = select_panel(db_no_muse, task="fast_engineering", domain="general", count=2, utc_hour=14, utc_weekday=2)
    fb_ok = bool(rf_fb["selected"]) and rf_fb["selected"][0]["id"] == "opencode/muse-ember-1.1-free"  # type: ignore[index]
    rec("C20_muse_ember11_fast_pareto_default", ember_ok and fb_ok, f"clis={sorted(ember_clis)} fallback_opencode={fb_ok}")

    # C21: R5 negative controls for optional metadata typing & P1 frontier_reserve_only fail-closed lock
    opt_neg_ok = True
    for key_name, bad_val in (
        ("frontier_reserve_only", "yes"),
        ("frontier_reserve_only", 1),
        ("context_window", True),
        ("context_window", 512),
        ("context_window", 4000000.0),
        ("free_until", ""),
        ("free_until", 20261215),
    ):
        bad_opt = _clone_db(db)
        bad_opt["models"][3][key_name] = bad_val  # type: ignore[index]
        ok_o, _ = _expect_rejected(f"{key_name}={bad_val!r}", lambda b=bad_opt: validate_db(b))
        if not ok_o:
            opt_neg_ok = False
    # Synthetic P1 model tagged frontier_reserve_only=True MUST still be excluded on non-frontier tasks
    syn_p1 = _clone_db(db)
    for m in syn_p1["models"]:  # type: ignore[misc]
        if m["id"] == "codex/gpt-6.3-astra":
            m["pareto_tier"] = "P1_high_pareto_workhorse"
            m["avoid_for"] = []
    r_syn = select_panel(syn_p1, task="fast_engineering", domain="general", count=5, utc_hour=14, utc_weekday=2)
    p1_lock_ok = not any(s["id"] == "codex/gpt-6.3-astra" for s in r_syn["selected"]) and r_syn["excluded_counts"]["frontier_reserve"] >= 1  # type: ignore[misc,index]
    rec("C21_frontier_reserve_and_optional_meta_controls", opt_neg_ok and p1_lock_ok, f"neg={opt_neg_ok} p1_lock={p1_lock_ok}")

    # C22: Rolling peer-diversity telemetry helper (warn on >60% codex, ok on diverse bench, stale ignore, fail-open missing dir)
    c22_ok = False
    c22_det = ""
    now_fixed = 1_800_000_000.0
    with tempfile.TemporaryDirectory(prefix="pareto_peers_") as tmpdir:
        d_heavy = os.path.join(tmpdir, "heavy")
        d_trickle = os.path.join(tmpdir, "trickle")
        d_diverse = os.path.join(tmpdir, "diverse")
        d_stale = os.path.join(tmpdir, "stale")
        for sub in (d_heavy, d_trickle, d_diverse, d_stale):
            os.makedirs(sub)
        for idx in range(5):
            fp = os.path.join(d_heavy, f"LOG_ASTRA_B{idx}_TEST.log")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write('{"type":"thread.started"}\n')
            os.utime(fp, (now_fixed - 600, now_fixed - 600))
        for idx in range(9):
            fp = os.path.join(d_trickle, f"LOG_ASTRA_T{idx}.log")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write('{"type":"thread.started"}\n')
            os.utime(fp, (now_fixed - 600, now_fixed - 600))
        for fname, body in (
            ("LOG_MUSE_M1_TEST.log", "muse: muse-ember-1.1\n"),
            ("LOG_SUBQ_SAVANT_4M_TEST.log", '{"sessionID":"ses_1"}\n'),
        ):
            fp = os.path.join(d_trickle, fname)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.utime(fp, (now_fixed - 300, now_fixed - 300))
        for fname, body in (
            ("LOG_ASTRA_F1.log", '{"type":"thread.started"}\n'),
            ("LOG_MUSE_M1.log", "muse: muse-ember-1.1\n"),
            ("LOG_QWEN_Q1.log", "qwen4-max\n"),
            ("LOG_SUBQ_SAVANT_1.log", '{"sessionID":"ses_2"}\n'),
            ("LOG_VIBE_V1.log", "mistral-large-4-0\n"),
        ):
            fp = os.path.join(d_diverse, fname)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.utime(fp, (now_fixed - 300, now_fixed - 300))
        for idx in range(4):
            fp = os.path.join(d_stale, f"LOG_ASTRA_OLD{idx}.log")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write('{"type":"thread.started"}\n')
            os.utime(fp, (now_fixed - 20 * 3600, now_fixed - 20 * 3600))

        a_heavy = audit_recent_peers(d_heavy, window_hours=12, now_epoch=now_fixed)
        a_trickle = audit_recent_peers(d_trickle, window_hours=12, now_epoch=now_fixed)
        a_diverse = audit_recent_peers(d_diverse, window_hours=12, now_epoch=now_fixed)
        a_stale = audit_recent_peers(d_stale, window_hours=12, now_epoch=now_fixed)
        a_missing = audit_recent_peers(os.path.join(tmpdir, "does_not_exist"), window_hours=12, now_epoch=now_fixed)
        c22_ok = (
            a_heavy["warning"] is True
            and "[PEER-DIVERSITY WARN]" in str(a_heavy["warning_banner"])
            and len(a_heavy["unused_free_standouts"]) == 2  # type: ignore[arg-type]
            and a_trickle["warning"] is True
            and "[PEER-DIVERSITY WARN]" in str(a_trickle["warning_banner"])
            and a_diverse["warning"] is False
            and a_diverse["status"] == "OK"
            and a_diverse["lineage_herfindahl_exceeds_half"] is False
            and a_stale["total_runs"] == 0
            and a_stale["warning"] is False
            and a_missing["total_runs"] == 0
            and a_missing["warning"] is False
        )
        c22_det = f"heavy={a_heavy['status']} trickle={a_trickle['status']} diverse={a_diverse['status']}(H={a_diverse['lineage_herfindahl_ratio']}) stale={a_stale['total_runs']} miss={a_missing['status']}"
    rec("C22_peer_diversity_audit_telemetry", c22_ok, c22_det)

    # C23: Global cognitive/geographic lineage coverage, cross-lineage triangulation, & K-13 telemetry controls
    active_lineages = {str(m["lineage"]) for m in models if m["status"] == "active"}
    all_four_lin = active_lineages == set(VALID_LINEAGES)
    by_id = {str(m["id"]): m for m in models}
    key_lin_ok = (
        by_id["vibe/mistral-large-4-0"]["lineage"] == "europe"
        and by_id["qwen/qwen4-max"]["lineage"] == "east_asia"
        and by_id["codex/gpt-6.3-astra"]["lineage"] == "north_america"
        and by_id["muse/ember-1.1"]["lineage"] == "north_america"
        and by_id["opencode/subq-savant-1.4-free"]["lineage"] == "long_context_4m"
        and by_id["devin/fusion"]["lineage"] == "north_america"
        and by_id["hermes/solar-mini4.5"]["lineage"] == "east_asia"
    )
    tri_ok = True
    for t_name in ("delta_audit", "fast_engineering", "cross_org_convergence", "frontier_open_problem"):
        rt = select_panel(db, task=t_name, domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
        if len(rt["distinct_lineages"]) < 2:  # type: ignore[arg-type]
            tri_ok = False
    bad_lin_db = _clone_db(db)
    bad_lin_db["models"][3]["lineage"] = "antarctica"  # type: ignore[index]
    ok_bad_lin, _ = _expect_rejected("bad_lineage", lambda: validate_db(bad_lin_db))
    ultra_audit_ok = False
    with tempfile.TemporaryDirectory(prefix="pareto_ultra_") as tmpdir:
        for idx, body in enumerate((
            "gpt-6.3-astra#ultra\n",
            "model_reasoning_effort=ultra\n",
            '{"type":"thread.started"}\n',
            "qwen4-max\n",
            "mistral-large-4-0\n",
            '{"sessionID":"ses_9"}\n',
        )):
            fname = (
                f"LOG_ASTRA_ULTRA_{idx}.log" if idx < 2 else
                f"LOG_ASTRA_STD_{idx}.log" if idx == 2 else
                f"LOG_QWEN_{idx}.log" if idx == 3 else
                f"LOG_VIBE_{idx}.log" if idx == 4 else
                f"LOG_SUBQ_SAVANT_{idx}.log"
            )
            fp = os.path.join(tmpdir, fname)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.utime(fp, (now_fixed - 200, now_fixed - 200))
        au = audit_recent_peers(tmpdir, window_hours=12, now_epoch=now_fixed)
        ultra_audit_ok = (
            au["astra_ultra_count"] == 2
            and au["codex_count"] == 3
            and au["ultra_overuse"] is True
            and au["warning"] is True
            and au["lineage_herfindahl_exceeds_half"] is False
        )
    rec(
        "C23_global_cognitive_lineage_and_triangulation",
        all_four_lin and key_lin_ok and tri_ok and ok_bad_lin and ultra_audit_ok,
        f"lineages={len(active_lineages)}/4 tri={tri_ok} bad_lin_rej={ok_bad_lin} ultra_overuse={ultra_audit_ok}",
    )

    # C24: Tiered gpt-6.3-astra effort policy (medium/high/xhigh/ultra; NEVER default ultra; strict overrides)
    r_eff_med = select_panel(db, task="full_audit", domain="rl_ml", frontier=True, count=2, utc_hour=14, utc_weekday=2)
    r_eff_high = select_panel(db, task="hard_kernel_breakthrough", domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
    r_eff_pre = select_panel(db, task="pre_spend", domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
    r_eff_xh = select_panel(db, task="frontier_open_problem", domain="rl_ml", count=2, utc_hour=14, utc_weekday=2)
    r_eff_u = select_panel(db, task="frontier_open_problem", domain="rl_ml", effort_tier="ultra", count=2, utc_hour=14, utc_weekday=2)
    r_eff_ov = select_panel(db, task="frontier_open_problem", domain="rl_ml", effort_tier="medium", count=2, utc_hour=14, utc_weekday=2)
    r_eff_blk = select_panel(db, task="fast_engineering", domain="rl_ml", effort_tier="ultra", count=4, utc_hour=14, utc_weekday=2)
    # Even if base codex/gpt-6.3-astra is exhausted, ultra MUST NOT become default when effort_tier is None
    db_no_base_astra = _clone_db(db)
    for m in db_no_base_astra["models"]:  # type: ignore[misc]
        if m["id"] == "codex/gpt-6.3-astra":
            m["status"] = "exhausted"
    r_no_base = select_panel(db_no_base_astra, task="frontier_open_problem", domain="rl_ml", count=4, utc_hour=14, utc_weekday=2)
    no_default_ultra_ever = not any(
        s.get("recommended_effort") == "ultra" or s["id"] == "codex/gpt-6.3-astra-ultra"
        for s in r_no_base["selected"]  # type: ignore[misc]
    )
    bad_eff_db = _clone_db(db)
    bad_eff_db["astra_effort_tiers"]["default"] = "ultra"  # type: ignore[index]
    ok_bad_def_u, _ = _expect_rejected("default_ultra_db", lambda: validate_db(bad_eff_db))
    ok_bad_cli_eff, _ = _expect_rejected("bad_effort_cli", lambda: parse_cli_args(["--task", "frontier_open_problem", "--effort-tier", "turbo"]))
    c24_ok = (
        r_eff_med["selected"][0].get("recommended_effort") == "medium"  # type: ignore[index]
        and r_eff_high["selected"][0].get("recommended_effort") == "high"  # type: ignore[index]
        and r_eff_pre["selected"][0].get("recommended_effort") == "high"  # type: ignore[index]
        and r_eff_xh["selected"][0].get("recommended_effort") == "xhigh"  # type: ignore[index]
        and r_eff_u["selected"][0]["id"] == "codex/gpt-6.3-astra-ultra"  # type: ignore[index]
        and r_eff_u["selected"][0].get("recommended_effort") == "ultra"  # type: ignore[index]
        and r_eff_ov["selected"][0].get("recommended_effort") == "medium"  # type: ignore[index]
        and not any(s["cli"] == "codex" for s in r_eff_blk["selected"])  # type: ignore[misc]
        and no_default_ultra_ever
        and ok_bad_def_u
        and ok_bad_cli_eff
    )
    rec(
        "C24_tiered_astra_effort_calibration",
        c24_ok,
        f"med={r_eff_med['selected'][0].get('recommended_effort')} high={r_eff_high['selected'][0].get('recommended_effort')} "  # type: ignore[index]
        f"xhigh={r_eff_xh['selected'][0].get('recommended_effort')} ultra_explicit={r_eff_u['selected'][0].get('recommended_effort')} "  # type: ignore[index]
        f"never_def_ultra={no_default_ultra_ever}",
    )

    # C25: SOP-11c rote/mechanical routing aliases to free/fast P1 coding peers and hard-excludes P2 frontier
    r_rote = select_panel(db, task="rote_packaging", domain="general", count=3, utc_hour=14, utc_weekday=2)
    r_mech = select_panel(db, task="mechanical_ops", domain="general", count=3, utc_hour=14, utc_weekday=2)
    r_rote_f = select_panel(db, task="rote_packaging", domain="general", frontier=True, count=4, utc_hour=14, utc_weekday=2)
    rote_ids = [str(s["id"]) for s in r_rote["selected"]]  # type: ignore[misc]
    mech_ids = [str(s["id"]) for s in r_mech["selected"]]  # type: ignore[misc]
    rote_f_ids = [str(s["id"]) for s in r_rote_f["selected"]]  # type: ignore[misc]
    c25_ok = (
        len(rote_ids) == 3
        and len(mech_ids) == 3
        and r_mech["canonical_task"] == "rote_packaging"
        and all(x in ROTE_FREE_P1_MODELS for x in rote_ids + mech_ids)
        and all(s["pareto_tier"] == "P1_high_pareto_workhorse" for s in r_rote_f["selected"])  # type: ignore[misc]
        and not any(s["pareto_tier"] == "P2_heavy_frontier" for s in r_rote_f["selected"])  # type: ignore[misc]
        and all(x in ROTE_FREE_P1_MODELS for x in rote_f_ids)
        and len(set(rote_f_ids)) == len(rote_f_ids)
    )
    rec("C25_rote_packaging_free_p1_no_frontier", c25_ok, f"rote={rote_ids} mech={mech_ids} frontier={rote_f_ids}")

    passed = sum(1 for c in checks if c["pass"])
    all_ok = passed == len(checks)
    payload: dict[str, object] = {
        "schema": SCHEMA_SELFTEST,
        "verdict": "PASS" if all_ok else "FAIL",
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }
    return (0 if all_ok else 1), payload


def _parse_strict_int_arg(name: str, raw: str) -> int:
    if not re.fullmatch(r"-?[0-9]+", raw.strip()):
        raise ParetoError(f"{name} requires an integer (got {raw!r})")
    return int(raw.strip())


def parse_cli_args(argv: list[str]) -> dict[str, object]:
    opts: dict[str, object] = {
        "help": False,
        "db": DEFAULT_DB_PATH,
        "task": None,
        "domain": "general",
        "private": False,
        "frontier": False,
        "effort_tier": None,
        "include_local": False,
        "allow_batch": False,
        "count": 2,
        "utc_hour": None,
        "utc_weekday": None,
        "json": False,
        "table": False,
        "mark_status": None,
        "audit_recent_peers": None,
        "window_hours": 12,
        "selftest": False,
    }
    i = 0
    n = len(argv)
    while i < n:
        tok = argv[i]
        val: str | None = None
        if tok.startswith("--") and "=" in tok:
            tok, val = tok.split("=", 1)

        def _take_one(flag: str) -> str:
            nonlocal i
            if val is not None:
                return val
            if i + 1 >= n:
                raise ParetoError(f"{flag} requires an argument")
            i += 1
            return argv[i]

        if tok in ("-h", "--help"):
            opts["help"] = True
        elif tok == "--private":
            if val is not None:
                raise ParetoError("--private takes no value")
            opts["private"] = True
        elif tok == "--frontier":
            if val is not None:
                raise ParetoError("--frontier takes no value")
            opts["frontier"] = True
        elif tok == "--include-local":
            if val is not None:
                raise ParetoError("--include-local takes no value")
            opts["include_local"] = True
        elif tok == "--allow-batch":
            if val is not None:
                raise ParetoError("--allow-batch takes no value")
            opts["allow_batch"] = True
        elif tok == "--json":
            if val is not None:
                raise ParetoError("--json takes no value")
            opts["json"] = True
        elif tok == "--table":
            if val is not None:
                raise ParetoError("--table takes no value")
            opts["table"] = True
        elif tok == "--selftest":
            if val is not None:
                raise ParetoError("--selftest takes no value")
            opts["selftest"] = True
        elif tok == "--db":
            opts["db"] = _take_one("--db")
        elif tok == "--task":
            t = _take_one("--task")
            if t not in VALID_TASKS:
                raise ParetoError(f"invalid --task {t!r}; expected one of {VALID_TASKS}")
            opts["task"] = t
        elif tok == "--domain":
            d = _take_one("--domain")
            if d not in VALID_DOMAINS:
                raise ParetoError(f"invalid --domain {d!r}; expected one of {VALID_DOMAINS}")
            opts["domain"] = d
        elif tok == "--effort-tier":
            et = _take_one("--effort-tier").strip().lower()
            if et not in VALID_EFFORT_TIERS:
                raise ParetoError(f"invalid --effort-tier {et!r}; expected one of {VALID_EFFORT_TIERS}")
            opts["effort_tier"] = et
        elif tok == "--count":
            c = _parse_strict_int_arg("--count", _take_one("--count"))
            if not (1 <= c <= 8):
                raise ParetoError(f"--count must be in 1..8 (got {c})")
            opts["count"] = c
        elif tok == "--utc-hour":
            h = _parse_strict_int_arg("--utc-hour", _take_one("--utc-hour"))
            if not (0 <= h <= 23):
                raise ParetoError(f"--utc-hour must be in 0..23 (got {h})")
            opts["utc_hour"] = h
        elif tok == "--utc-weekday":
            wd_raw = _take_one("--utc-weekday").strip().lower()
            if wd_raw not in WEEKDAY_MAP:
                raise ParetoError(f"invalid --utc-weekday {wd_raw!r}; use 0..6 or mon..sun")
            opts["utc_weekday"] = WEEKDAY_MAP[wd_raw]
        elif tok == "--mark-status":
            if val is not None:
                raise ParetoError("--mark-status takes two arguments: CLI_OR_ID STATUS")
            if i + 2 >= n:
                raise ParetoError("--mark-status requires two arguments: CLI_OR_ID STATUS")
            opts["mark_status"] = (argv[i + 1], argv[i + 2])
            i += 2
        elif tok == "--audit-recent-peers":
            opts["audit_recent_peers"] = _take_one("--audit-recent-peers")
        elif tok == "--window-hours":
            wh = _parse_strict_int_arg("--window-hours", _take_one("--window-hours"))
            if not (1 <= wh <= 168):
                raise ParetoError(f"--window-hours must be in 1..168 (got {wh})")
            opts["window_hours"] = wh
        else:
            raise ParetoError(f"unknown argument: {tok!r}")
        i += 1
    return opts


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    try:
        opts = parse_cli_args(raw_argv)
        if opts["help"]:
            print(USAGE_TEXT, end="")
            return 0
        db_path = os.path.expanduser(str(opts["db"]))

        if opts["selftest"]:
            rc, payload = run_selftest(db_path)
            if opts["json"]:
                print(json.dumps(payload, indent=2, sort_keys=True))
            else:
                print(f"[pareto-selftest] verdict={payload['verdict']} ({payload['passed']}/{payload['total']} R5 controls)")
                for chk in payload["checks"]:  # type: ignore[misc]
                    tag = "PASS" if chk["pass"] else "FAIL"
                    print(f"  [{tag}] {chk['id']}: {chk['detail']}")
            return rc

        if opts["audit_recent_peers"] is not None:
            res_audit = audit_recent_peers(
                str(opts["audit_recent_peers"]),
                window_hours=int(opts["window_hours"]),
            )
            if opts["json"]:
                print(json.dumps(res_audit, indent=2, sort_keys=True))
            else:
                print(render_peer_audit_text(res_audit))
            return 0

        if opts["mark_status"] is not None:
            target, status = opts["mark_status"]  # type: ignore[misc]
            res = mark_status(db_path, target, status)
            if opts["json"]:
                print(json.dumps(res, sort_keys=True))
            else:
                updated_ids: list[str] = res["updated_ids"]  # type: ignore[assignment]
                print(f"[pareto-status] target={res['target']} -> {res['status']} ({len(updated_ids)} updated: {', '.join(updated_ids)}; {res['db_bytes']} B)")
            return 0

        db = load_db(db_path)
        if opts["table"]:
            print(render_table(db))
            return 0

        if opts["task"] is None:
            raise ParetoError("provide --task, --table, --mark-status, --audit-recent-peers, or --selftest (see --help)")

        res = select_panel(
            db,
            task=str(opts["task"]),
            domain=str(opts["domain"]),
            private=bool(opts["private"]),
            frontier=bool(opts["frontier"]),
            include_local=bool(opts["include_local"]),
            allow_batch=bool(opts["allow_batch"]),
            count=int(opts["count"]),
            utc_hour=opts["utc_hour"],  # type: ignore[arg-type]
            utc_weekday=opts["utc_weekday"],  # type: ignore[arg-type]
            effort_tier=opts["effort_tier"],  # type: ignore[arg-type]
        )
        if opts["json"]:
            print(json.dumps(res, indent=2, sort_keys=True))
        else:
            print(render_selection_text(res))
        return 0 if int(res["returned_count"]) > 0 else 1
    except ParetoError as exc:
        print(f"[pareto-error] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
