"""
`aletheia.tangential_aperture`: `SOP-28` / `K-12` Tangential Aperture & Anti-Tunnel-Vision Gate.

Zero-dependency, exact-rational (`fractions.Fraction`) implementation matching
`studies/aletheia_sop28_formal/TangentialApertureGate.lean` (24/24 literal `[]` axioms):
  1. Domain-Concentration / Herfindahl Gate (`K-12`): flags tunnel vision whenever
     top-2 domain share exceeds `3/4` (`4 * top2 > 3 * T`), normalized Herfindahl
     `H*` exceeds `1/2` (`2 * D * sumSq > (D + 1) * T^2`), raw Herfindahl `H` exceeds
     `1/2` (`2 * sumSq > T^2`), or orthogonal strike count outside the top-2 cluster is `0`.
  2. 3-Step Law-5 Anti-Smuggling Gate: accepts a tangential strike if and only if
     (a) disciplinary labels are stripped to a Stage A->B bare exact invariant,
     (b) `target_domain` lies strictly outside the active top-2 cluster, and
     (c) an explicit falsifiable exact-Q or matched-null kill gate is attached.
  3. Anti-Tunnel-Vision Wave Schedule Verifier: enforces bounded consecutive cluster
     monopoly streak (`<= 4`), immediate orthogonal escape whenever `K-12` alerts,
     at least `1` accepted orthogonal strike per `5`-slot window (`>= 20%` quota),
     and strictly positive exact Rényi-2 / Gini-Simpson orthogonal diversity on mixed waves.

Zero bare asserts, zero floats on trust decisions, LF-only, R4-parity clean across
`-I -B`, `-I -O -B`, and `-I -B -W error`.
"""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import re
from typing import Any, Mapping, Sequence

from .strict_io import AletheiaError

SCHEMA_K12 = "aletheia.tangential_aperture.k12.v1"
SCHEMA_STRIKE = "aletheia.tangential_aperture.strike.v1"
SCHEMA_SCHEDULE = "aletheia.tangential_aperture.schedule.v1"

DEFAULT_PILLARS: tuple[str, ...] = (
    "ML/Quant/Kernels",
    "Pure Math/Geometry/Lean",
    "Physics/Materials/Metrology",
    "Biology/Connectomics/History",
    "Commercial/Systems/Tooling",
)

_PILLAR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Physics/Materials/Metrology",
        re.compile(
            r"\b(physics|continuum|optifab|optical|phase[- ]?unwrap|interferometr|spin[- ]?chain|"
            r"quantum|hamiltonian|truss|prestress|bloch|caelis|causal[- ]?current|thermodynamic|"
            r"gravity|stieltjes|hankel|material|metrology|so\(3\)|riesz|modulo[- ]?adc|hinged)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Biology/Connectomics/History",
        re.compile(
            r"\b(connectome|drosophila|flyem|endocrine|biology|bio[- ]?connect|hist0ria|historia|"
            r"bayt|heritage|islamic|historical|philology|classical[- ]?corpora)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ML/Quant/Kernels",
        re.compile(
            r"\b(hone|siliquant|silikernels|quant|gguf|halo|smollm|gemma|qwen|tokgroup|"
            r"tokenizer|llm|lora|bpw|wgmma|cuda|neural|voronoi|jerk)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Pure Math/Geometry/Lean",
        re.compile(
            r"\b(lean|math0|incentre|sphere[- ]?cover|four[- ]?cube|six[- ]?cube|borsuk|gram|"
            r"proof|retrodiction|verge|formal|schur|algebraic|lattice|quotient[- ]?lp|"
            r"split[- ]?reflection|expander|golden[- ]?thompson)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Commercial/Systems/Tooling",
        re.compile(
            r"\b(blueprint|quote|cad|dxf|commercial|grant|compute|burn|upstream|"
            r"portal|crystal|kaizen|aletheia|tangential[- ]?aperture|credential)\b",
            re.IGNORECASE,
        ),
    ),
)

_OPEN_STATUS_RE = re.compile(r"\b(QUEUED|IN_PROGRESS|READY)\b")


class TangentialApertureError(AletheiaError):
    """Fail-closed validation error for SOP-28 / K-12 tangential aperture checks."""


def _require_nonneg_int(val: Any, field: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        raise TangentialApertureError("INVALID_COUNT", f"{field} must be a non-negative integer")
    return val


def _require_bool(val: Any, field: str) -> bool:
    if not isinstance(val, bool):
        raise TangentialApertureError("INVALID_BOOL", f"{field} must be a boolean")
    return val


def _require_nonempty_str(val: Any, field: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise TangentialApertureError("INVALID_STRING", f"{field} must be a non-empty string")
    return val.strip()


def _frac_str(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}"


def evaluate_concentration(pillar_counts: Mapping[str, int]) -> dict[str, Any]:
    """Evaluate exact-Q `K-12` concentration and Herfindahl triggers over `D >= 3` pillars."""
    if not isinstance(pillar_counts, Mapping) or len(pillar_counts) < 3:
        raise TangentialApertureError(
            "INSUFFICIENT_PILLARS",
            "pillar_counts must map at least 3 distinct domain pillars",
        )
    cleaned: dict[str, int] = {}
    for raw_k, raw_v in pillar_counts.items():
        k = _require_nonempty_str(raw_k, "pillar_name")
        if k in cleaned:
            raise TangentialApertureError("DUPLICATE_PILLAR", f"duplicate pillar key: {k}")
        cleaned[k] = _require_nonneg_int(raw_v, f"pillar_counts[{k}]")

    d = len(cleaned)
    total = sum(cleaned.values())
    ordered = sorted(cleaned.items(), key=lambda kv: (-kv[1], kv[0]))
    top2_pillars = [ordered[0][0], ordered[1][0]]
    top2_sum = ordered[0][1] + ordered[1][1]
    ortho_count = total - top2_sum
    sum_sq = sum(v * v for v in cleaned.values())
    under_explored = [
        name
        for name, _ in sorted(
            ((k, v) for k, v in cleaned.items() if k not in top2_pillars),
            key=lambda kv: (kv[1], kv[0]),
        )
    ]

    if total == 0:
        return {
            "schema": SCHEMA_K12,
            "status": "WARN",
            "needs_tangential_aperture": True,
            "pillar_count": d,
            "total_items": 0,
            "pillar_counts": cleaned,
            "top2_pillars": top2_pillars,
            "top2_share_q": "0/1",
            "herfindahl_q": "0/1",
            "norm_herfindahl_q": "0/1",
            "orthogonal_count": 0,
            "orthogonal_share_q": "0/1",
            "diversity_q": "0/1",
            "under_explored_pillars": under_explored,
            "triggers": {
                "top2_exceeds_3_4": False,
                "norm_herfindahl_exceeds_1_2": False,
                "raw_herfindahl_exceeds_1_2": False,
                "zero_orthogonal_strikes": True,
            },
            "alert_code": "TUNNEL_VISION_ALERT",
        }

    top2_share = Fraction(top2_sum, total)
    raw_h = Fraction(sum_sq, total * total)
    norm_h = (raw_h - Fraction(1, d)) / (Fraction(1, 1) - Fraction(1, d))
    ortho_share = Fraction(ortho_count, total)
    diversity = Fraction(1, 1) - raw_h

    top2_exceeds = (4 * top2_sum) > (3 * total)
    norm_h_exceeds = (2 * d * sum_sq) > ((d + 1) * total * total)
    raw_h_exceeds = (2 * sum_sq) > (total * total)
    zero_ortho = ortho_count < 1
    fires = top2_exceeds or norm_h_exceeds or raw_h_exceeds or zero_ortho

    return {
        "schema": SCHEMA_K12,
        "status": "WARN" if fires else "PASS",
        "needs_tangential_aperture": fires,
        "pillar_count": d,
        "total_items": total,
        "pillar_counts": cleaned,
        "top2_pillars": top2_pillars,
        "top2_share_q": _frac_str(top2_share),
        "herfindahl_q": _frac_str(raw_h),
        "norm_herfindahl_q": _frac_str(norm_h),
        "orthogonal_count": ortho_count,
        "orthogonal_share_q": _frac_str(ortho_share),
        "diversity_q": _frac_str(diversity),
        "under_explored_pillars": under_explored,
        "triggers": {
            "top2_exceeds_3_4": top2_exceeds,
            "norm_herfindahl_exceeds_1_2": norm_h_exceeds,
            "raw_herfindahl_exceeds_1_2": raw_h_exceeds,
            "zero_orthogonal_strikes": zero_ortho,
        },
        "alert_code": "TUNNEL_VISION_ALERT" if fires else None,
    }


def validate_tangential_strike(
    strike: Mapping[str, Any],
    active_top_two: Sequence[str],
) -> dict[str, Any]:
    """Validate a candidate tangential strike against the 3-step `SOP-28` / Law-5 gate."""
    if not isinstance(strike, Mapping):
        raise TangentialApertureError("INVALID_STRIKE", "strike must be a mapping")
    if isinstance(active_top_two, (str, bytes)) or len(active_top_two) != 2:
        raise TangentialApertureError(
            "INVALID_CLUSTER",
            "active_top_two must contain exactly 2 domain pillar names",
        )
    top1 = _require_nonempty_str(active_top_two[0], "active_top_two[0]")
    top2 = _require_nonempty_str(active_top_two[1], "active_top_two[1]")
    if top1 == top2:
        raise TangentialApertureError("DUPLICATE_CLUSTER", "active_top_two pillars must be distinct")

    bare = strike.get("bare_operator")
    if not isinstance(bare, Mapping):
        raise TangentialApertureError("MISSING_BARE_OPERATOR", "strike.bare_operator must be a mapping")
    kill_gate = strike.get("kill_gate")
    if not isinstance(kill_gate, Mapping):
        raise TangentialApertureError("MISSING_KILL_GATE", "strike.kill_gate must be a mapping")

    label_stripped = _require_bool(bare.get("label_stripped"), "bare_operator.label_stripped")
    has_invariant = _require_bool(bare.get("has_exact_invariant"), "bare_operator.has_exact_invariant")
    source_domain = _require_nonempty_str(strike.get("source_domain"), "source_domain")
    target_domain = _require_nonempty_str(strike.get("target_domain"), "target_domain")
    falsifiable = _require_bool(kill_gate.get("falsifiable"), "kill_gate.falsifiable")
    exact_or_null = _require_bool(
        kill_gate.get("has_exact_q_or_matched_null"),
        "kill_gate.has_exact_q_or_matched_null",
    )

    rejection_reasons: list[str] = []
    if not label_stripped:
        rejection_reasons.append("LAW5_VOCABULARY_SMUGGLING_UNSTRIPPED")
    if not has_invariant:
        rejection_reasons.append("LAW5_MISSING_BARE_INVARIANT")
    if target_domain in (top1, top2):
        rejection_reasons.append("TARGET_IN_ACTIVE_TOP_TWO_CLUSTER")
    if not falsifiable:
        rejection_reasons.append("KILL_GATE_NOT_FALSIFIABLE")
    if not exact_or_null:
        rejection_reasons.append("KILL_GATE_MISSING_EXACT_Q_OR_NULL")

    accepted = len(rejection_reasons) == 0
    return {
        "schema": SCHEMA_STRIKE,
        "accepted": accepted,
        "source_domain": source_domain,
        "target_domain": target_domain,
        "active_top_two": [top1, top2],
        "rejection_reasons": rejection_reasons,
    }


def verify_wave_schedule(
    steps: Sequence[Mapping[str, Any]],
    active_top_two: Sequence[str],
    *,
    initial_streak: int = 0,
) -> dict[str, Any]:
    """Verify the `SOP-28` bounded-streak (`<= 4`) and immediate `K-12` escape invariant."""
    streak = _require_nonneg_int(initial_streak, "initial_streak")
    if streak > 4:
        raise TangentialApertureError("STREAK_EXCEEDS_BOUND", "initial_streak must be <= 4")
    if isinstance(steps, (str, bytes)):
        raise TangentialApertureError("INVALID_SCHEDULE", "steps must be a sequence of mappings")

    violations: list[str] = []
    max_streak = streak
    ortho_count = 0
    core_count = 0

    for idx, step in enumerate(steps):
        if not isinstance(step, Mapping):
            raise TangentialApertureError("INVALID_STEP", f"step {idx} must be a mapping")
        k12_alert = _require_bool(step.get("k12_alert"), f"steps[{idx}].k12_alert")
        kind = _require_nonempty_str(step.get("kind"), f"steps[{idx}].kind")
        if kind not in ("core", "orthogonal"):
            raise TangentialApertureError("INVALID_STEP_KIND", f"steps[{idx}].kind must be core or orthogonal")

        is_accepted_ortho = False
        if kind == "orthogonal":
            verdict = validate_tangential_strike(step.get("strike"), active_top_two)
            is_accepted_ortho = verdict["accepted"]
            if not is_accepted_ortho:
                violations.append(f"step[{idx}]: rejected tangential strike {verdict['rejection_reasons']}")

        if is_accepted_ortho:
            ortho_count += 1
            streak = 0
        else:
            core_count += 1
            if k12_alert:
                violations.append(f"step[{idx}]: K-12 alert active without accepted orthogonal strike")
            streak += 1
            if streak > 4:
                violations.append(f"step[{idx}]: consecutive same-cluster monopoly streak {streak} > 4")
            if streak > max_streak:
                max_streak = streak

    total = core_count + ortho_count
    if total > 0:
        ortho_diversity = Fraction(2 * core_count * ortho_count, total * total)
    else:
        ortho_diversity = Fraction(0, 1)

    return {
        "schema": SCHEMA_SCHEDULE,
        "valid": len(violations) == 0,
        "total_slots": total,
        "core_count": core_count,
        "orthogonal_count": ortho_count,
        "max_streak": max_streak,
        "final_streak": streak,
        "orthogonal_diversity_q": _frac_str(ortho_diversity),
        "violations": violations,
    }


def classify_pillar_text(title: str, body: str = "") -> str:
    """Deterministically map a queue row or wave dispatch to one of the 5 canonical pillars."""
    best_name = _PILLAR_PATTERNS[-1][0]
    best_score = -1
    for name, pat in _PILLAR_PATTERNS:
        score = 3 * len(pat.findall(title)) + len(pat.findall(body))
        if score > best_score:
            best_score = score
            best_name = name
    return best_name


def audit_queue_aperture(queue_markdown: str | Path) -> dict[str, Any]:
    """Parse active open markdown queue rows (`QUEUED`/`IN_PROGRESS`/`READY`) and run `K-12`."""
    if isinstance(queue_markdown, Path):
        if not queue_markdown.is_file() or queue_markdown.is_symlink():
            raise TangentialApertureError("QUEUE_FILE_INVALID", "queue_markdown path must be a regular file")
        text = queue_markdown.read_text(encoding="utf-8", errors="replace")
    elif isinstance(queue_markdown, str):
        text = queue_markdown
    else:
        raise TangentialApertureError("INVALID_QUEUE_INPUT", "queue_markdown must be str or Path")

    counts: dict[str, int] = {name: 0 for name in DEFAULT_PILLARS}
    for line in text.splitlines():
        if line.startswith("|") and _OPEN_STATUS_RE.search(line):
            cols = [c.strip() for c in line.strip("|").split("|")]
            title = cols[1] if len(cols) > 1 else line[:80]
            body = cols[4] if len(cols) > 4 else line
            pillar = classify_pillar_text(title, body)
            counts[pillar] += 1
    return evaluate_concentration(counts)


__all__ = [
    "DEFAULT_PILLARS",
    "SCHEMA_K12",
    "SCHEMA_SCHEDULE",
    "SCHEMA_STRIKE",
    "TangentialApertureError",
    "audit_queue_aperture",
    "classify_pillar_text",
    "evaluate_concentration",
    "validate_tangential_strike",
    "verify_wave_schedule",
]
