#!/usr/bin/env python3
"""Lean standalone Epistemic Health Checker (`K-07..K-14`, `SOP-21`/`SOP-26`/`SOP-28`; stdlib-only).

Complements mechanical `kaizen_session_scanner.py` (`K-01..K-06`) by auditing scientific &
epistemic retention directly (`GAP-02..GAP-08` from `cave-expedition` Issue #39 / PR #40 + `LPI-13`):
  - K-07: Hot-Cache Mind Crystal verbatim formula retention + `Track S129` char-3-shingle /
          zlib contraction & period-1/2 Markov trapping check on summary sequences.
  - K-08: Living PI Ideas fidelity (`PI_INBOX.jsonl > 0 B` strict JSONL + `PI_IDEAS_LEDGER.md`
          coverage of `ALIVE`/`PARTIAL`/`RESCUE` threads without premature ticket death).
  - K-09: Epistemic RAG index freshness (`epistemic_rag.sqlite`, `EPISTEMIC_WEB_INDEX.json` <= 72h)
          + `EXPERIMENTATION_QUEUE.md` open WIP backlog accounting + track survival summary.
  - K-10: `Track S20d` prose-to-witness & permutation Holm p-value floor check (`p_Holm >= m/(B+1)`).
  - K-11: Portal anti-skim convergence depth check (`SOP-26` / `CS-36`): verifies recent portal
          batches in `frontier_portals.md` have matching convergence/braid receipts in
          `CONVERGENCE_WEAVES.md` or `scratch/PORTALS_*_CONVERGE*.md` (warning on skimmed portals).
  - K-11b: GitHub repo portal `SOP-9`/`SOP-10` receipt check (`SOP-26` Option A): verifies
          `scratch/portal_receipts/*.json` (`aletheia.portal_repo_excavate.v1`) carry valid
          canonical SHA-256 digests, `branches_checked`, `open_prs_checked`, `contributors_expanded`,
          `author_repos_enumerated`, and strict `isPrivate==False` public-only hygiene.
  - K-12: Tangential aperture & anti-tunnel-vision concentration check (`SOP-28` / `LPI-49`):
          classifies active open queue rows & recent frontier wave dispatches across 5 orthogonal
          pillars using exact-Q top-2 share (> 3/4), Herfindahl H (> 1/2), normalized Herfindahl
          H* (> 1/2), and active orthogonal strike presence (`>= 1` outside top-2 cluster).
  - K-13: Global cognitive & geographic multi-lineage diversity + Astra `ultra`-tier budget check
          (`SOP-26` / `LPI-55`, fail-open advisory `PASS`/`WARN` only — never `ALERT`): audits
          trailing external CLI `LOG_*` files for lineage Herfindahl `H_lin` (> 1/2), single-region
          share (> 1/2), `ultra` overuse (`3 * ultra > astra`), and representation of European
          (`vibe/mistral-large-4-0`), East Asian (`qwen/qwen4-max`), FREE `muse-ember-1.1`,
          and FREE 4M `opencode/subq-savant-1.4-free`.
  - K-14: Frontier-only Gemini routing discipline (`SOP-11c` / `LPI-84`): verifies
          `hooks/frontier_routing_pre.py` exists, is enabled in `hooks.json` for
          `invoke_subagent|swarm`, and `select_pareto_model.py` exposes the strict
          `rote_packaging`/`mechanical_ops` free-P1 route.

Zero bare asserts, LF-only, zero host-path leaks, R4-parity clean across `-I -B`, `-I -O -B`, `-I -B -W error`.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import zlib
from typing import Any

SCHEMA = "aletheia.epistemic_health_check.v1"
_HOLM_FLOOR_RE = re.compile(
    r"B\s*=\s*([0-9][0-9,]*).{0,120}?m\s*=\s*(\d+).{0,120}?p[_-]?(?:Holm|holm)\s*=\s*(0\.\d+)",
    re.DOTALL,
)


def _load_crystal_checker() -> Any:
    p = Path(__file__).resolve().parent / "crystal_formula_check.py"
    spec = importlib.util.spec_from_file_location("crystal_formula_check", str(p))
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load crystal_formula_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def s129_shingle_jaccard(a: str, b: str, k: int = 3) -> float:
    sa = {a[i:i + k] for i in range(max(0, len(a) - k + 1))} if len(a) >= k else ({a} if a else set())
    sb = {b[i:i + k] for i in range(max(0, len(b) - k + 1))} if len(b) >= k else ({b} if b else set())
    if not sa and not sb:
        return 0.0
    return 1.0 - (len(sa & sb) / len(sa | sb))


def check_s129_sequence(texts: list[str]) -> dict[str, Any]:
    """Compute Track S129 contraction index E and period-1/2 Markov trapping on text sequence."""
    if len(texts) < 2:
        return {"steps": len(texts), "trapped_p1_p2": False, "contraction_e": 0.0}
    c0 = max(1, len(zlib.compress(texts[0].encode("utf-8"))))
    ct = len(zlib.compress(texts[-1].encode("utf-8")))
    dj_0_t = s129_shingle_jaccard(texts[0], texts[-1], k=3)
    contraction_e = 0.5 * dj_0_t + 0.5 * max(0.0, 1.0 - (ct / c0))
    lag1 = s129_shingle_jaccard(texts[-1], texts[-2], k=3)
    lag2 = s129_shingle_jaccard(texts[-1], texts[-3], k=3) if len(texts) >= 3 else 1.0
    return {
        "steps": len(texts),
        "dj_c3_origin_to_end": round(dj_0_t, 4),
        "zlib_ratio_end": round(ct / c0, 4),
        "contraction_e": round(contraction_e, 4),
        "min_lag1_lag2_distance": round(min(lag1, lag2), 4),
        "trapped_p1_p2": min(lag1, lag2) < 0.08,
    }


def check_k07_crystals(exp: Path) -> dict[str, Any]:
    cfc = _load_crystal_checker()
    cdir = exp / "cartography" / "crystals"
    req = [cdir / "kaizen-core.md", cdir / "coordinator_crystal.md"]
    res = [cfc.check_crystal(p, min_formulas=8) for p in req]
    ok = all(r["ok"] for r in res)
    return {
        "gate": "K-07",
        "status": "PASS" if ok else "ALERT",
        "crystals": [{k: r.get(k) for k in ("path", "ok", "formula_count", "approx_tokens", "errors")} for r in res],
    }


def check_k08_pi_fidelity(exp: Path) -> dict[str, Any]:
    inbox = exp / "cartography" / "PI_INBOX.jsonl"
    ledger = exp / "cartography" / "PI_IDEAS_LEDGER.md"
    errors: list[str] = []
    inbox_rows = 0
    open_or_active = 0
    if not inbox.is_file() or inbox.stat().st_size == 0:
        errors.append("PI_INBOX.jsonl missing or 0 bytes (GAP-03 regression)")
    else:
        for idx, line in enumerate(inbox.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except ValueError as exc:
                errors.append(f"PI_INBOX.jsonl:{idx} invalid JSON: {exc}")
                continue
            if not isinstance(obj, dict) or not obj.get("id") or not obj.get("text"):
                errors.append(f"PI_INBOX.jsonl:{idx} missing id or text (aletheia-deck preview field)")
            inbox_rows += 1
            if obj.get("status") in ("open", "active"):
                open_or_active += 1

    hwi_count = 0
    lpi_count = 0
    if not ledger.is_file() or ledger.stat().st_size < 1024:
        errors.append("PI_IDEAS_LEDGER.md missing or under-populated")
    else:
        ltxt = ledger.read_text(encoding="utf-8", errors="replace")
        hwi_count = len(re.findall(r"\*\*`HWI-\d+\.\d+`\*\*", ltxt))
        lpi_count = len(re.findall(r"\*\*`LPI-\d+`\*\*", ltxt))
        if hwi_count < 67 or lpi_count < 8:
            errors.append(f"PI_IDEAS_LEDGER.md incomplete: LPI={lpi_count}, HWI={hwi_count} (expected >=8, >=67)")

    return {
        "gate": "K-08",
        "status": "PASS" if not errors else "ALERT",
        "inbox_bytes": inbox.stat().st_size if inbox.is_file() else 0,
        "inbox_records": inbox_rows,
        "inbox_open_or_active": open_or_active,
        "ledger_lpi_threads": lpi_count,
        "ledger_hwi_ideas": hwi_count,
        "errors": errors,
    }


def check_k09_rag_and_queues(exp: Path, *, max_rag_age_hours: float = 96.0, now: float | None = None) -> dict[str, Any]:
    ref_now = time.time() if now is None else now
    rag = exp / "cartography" / "epistemic_rag.sqlite"
    web_idx = exp / "cartography" / "EPISTEMIC_WEB_INDEX.json"
    map_md = exp / "cartography" / "RECOVERY_AND_CONVERGENCE_MAP.md"
    q_md = exp / "cartography" / "EXPERIMENTATION_QUEUE.md"
    warnings: list[str] = []
    errors: list[str] = []

    rag_age_h = round((ref_now - rag.stat().st_mtime) / 3600.0, 2) if rag.is_file() else -1.0
    idx_age_h = round((ref_now - web_idx.stat().st_mtime) / 3600.0, 2) if web_idx.is_file() else -1.0
    if rag_age_h < 0 or rag_age_h > max_rag_age_hours:
        errors.append(f"epistemic_rag.sqlite stale or missing (age_hours={rag_age_h} > {max_rag_age_hours})")
    if idx_age_h < 0 or idx_age_h > max_rag_age_hours:
        errors.append(f"EPISTEMIC_WEB_INDEX.json stale or missing (age_hours={idx_age_h} > {max_rag_age_hours})")
    if not map_md.is_file() or map_md.stat().st_size < 2048:
        errors.append("RECOVERY_AND_CONVERGENCE_MAP.md missing or under-populated")

    queued_rows = 0
    if q_md.is_file():
        for line in q_md.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("|") and re.search(r"\b(QUEUED|IN_PROGRESS|READY)\b", line):
                queued_rows += 1
        if queued_rows > 25:
            warnings.append(f"EXPERIMENTATION_QUEUE.md has {queued_rows} historical open/queued table rows (>25 WIP target; prune/archive stale rows)")

    status = "ALERT" if errors else ("WARN" if warnings else "PASS")
    return {
        "gate": "K-09",
        "status": status,
        "rag_age_hours": rag_age_h,
        "web_index_age_hours": idx_age_h,
        "queue_open_rows": queued_rows,
        "warnings": warnings,
        "errors": errors,
    }


def check_k10_claim_witness_spot(exp: Path) -> dict[str, Any]:
    rep_dir = exp / "verification" / "reports"
    violations: list[str] = []
    scanned = 0
    if rep_dir.is_dir():
        recent = sorted(
            (p for p in rep_dir.glob("*.md") if p.is_file() and not p.is_symlink()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:20]
        for p in recent:
            scanned += 1
            txt = p.read_text(encoding="utf-8", errors="replace")
            for m in _HOLM_FLOOR_RE.finditer(txt):
                b_val = int(m.group(1).replace(",", ""))
                m_val = int(m.group(2))
                p_val = float(m.group(3))
                floor = m_val / (b_val + 1)
                if b_val > 0 and p_val + 1e-9 < floor:
                    violations.append(f"{p.name}: p_Holm={p_val} < m/(B+1)={floor:.6f} (B={b_val}, m={m_val})")
    return {
        "gate": "K-10",
        "status": "PASS" if not violations else "ALERT",
        "recent_reports_scanned": scanned,
        "violations": violations,
    }


_PORTAL_HEADING_RE = re.compile(r"^#{1,4}\s+(?:\*\*)?(?:Portal|P)\s*(\d+)\b", re.MULTILINE | re.IGNORECASE)
_PORTAL_RANGE_RE = re.compile(r"\b(?:Portals?\s+|P)(\d{1,5})\s*(?:\.\.|–|-|—|to)\s*(?:P)?(\d{1,5})\b", re.IGNORECASE)
_PORTAL_SINGLE_RE = re.compile(r"\b(?:Portal\s+|P)(\d{1,5})\b", re.IGNORECASE)
_CONVERGE_EVIDENCE_RE = re.compile(
    r"(?:CONV-|OPERATOR_CARD|3x\s*-I|5x\s*bit-exact|oracle|PASS|exact-?\$?\\mathbb|Fraction)",
    re.IGNORECASE,
)


def _extract_covered_portals(text: str) -> set[int]:
    covered: set[int] = set()
    for m in _PORTAL_RANGE_RE.finditer(text):
        lo = int(m.group(1))
        hi = int(m.group(2))
        if lo <= hi and (hi - lo) <= 50:
            covered.update(range(lo, hi + 1))
    for m in _PORTAL_SINGLE_RE.finditer(text):
        covered.add(int(m.group(1)))
    return covered


def check_k11_portal_convergence_depth(exp: Path, *, recent_window: int = 10) -> dict[str, Any]:
    """K-11 Portal Anti-Skim Depth Check: recent portals must have convergence/braid receipts."""
    fp = exp / "cartography" / "frontier_portals.md"
    weaves = exp / "cartography" / "CONVERGENCE_WEAVES.md"
    scratch = exp / "scratch"
    warnings: list[str] = []

    if not fp.is_file():
        return {
            "gate": "K-11",
            "status": "WARN",
            "recent_portals_checked": [],
            "covered_portals": [],
            "uncovered_portals": [],
            "convergence_sources": [],
            "warnings": ["frontier_portals.md missing; cannot audit portal convergence depth"],
        }

    portal_ids = sorted({int(m.group(1)) for m in _PORTAL_HEADING_RE.finditer(fp.read_text(encoding="utf-8", errors="replace"))})
    recent = portal_ids[-recent_window:] if portal_ids else []

    conv_texts: list[str] = []
    conv_sources: list[str] = []
    if weaves.is_file():
        conv_texts.append(weaves.read_text(encoding="utf-8", errors="replace"))
        conv_sources.append("cartography/CONVERGENCE_WEAVES.md")
    if scratch.is_dir():
        for pat in ("PORTALS_*CONVERGE*.md", "SUBQ_4M_RETRO_WEAVE*.md"):
            for p in sorted(scratch.glob(pat)):
                if p.is_file() and not p.is_symlink():
                    conv_texts.append(p.read_text(encoding="utf-8", errors="replace"))
                    conv_sources.append(f"scratch/{p.name}")

    combined = "\n".join(conv_texts)
    covered_all = _extract_covered_portals(combined)
    has_evidence = _CONVERGE_EVIDENCE_RE.search(combined) is not None

    covered = [pid for pid in recent if pid in covered_all]
    uncovered = [pid for pid in recent if pid not in covered_all]
    if recent and not conv_sources:
        warnings.append(f"No convergence receipt files found for recent portals P{recent[0]}..P{recent[-1]}")
    elif uncovered:
        uncov_s = ", ".join(f"P{pid}" for pid in uncovered)
        warnings.append(f"Recent portals lack convergence/braid receipt coverage (K-11 anti-skim): {uncov_s}")
    elif recent and not has_evidence:
        warnings.append("Convergence receipts lack verified oracle/operator-card evidence markers")

    return {
        "gate": "K-11",
        "status": "WARN" if warnings else "PASS",
        "recent_portals_checked": recent,
        "covered_portals": covered,
        "uncovered_portals": uncovered,
        "convergence_sources": conv_sources,
        "warnings": warnings,
    }


_PORTAL_RECEIPT_SCHEMA = "aletheia.portal_repo_excavate.v1"


def _portal_receipt_sha256(payload: dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "receipt_sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def check_k11b_repo_portal_receipts(exp: Path) -> dict[str, Any]:
    """K-11b GitHub Repo Portal SOP-9/SOP-10 Receipt Check (SOP-26 Option A)."""
    rdir = exp / "scratch" / "portal_receipts"
    warnings: list[str] = []
    valid_files: list[str] = []
    invalid_files: list[str] = []
    total_contributors = 0
    total_author_repos = 0

    if not rdir.is_dir():
        return {
            "gate": "K-11b",
            "status": "PASS",
            "receipts_checked": 0,
            "valid_receipts": 0,
            "invalid_receipts": [],
            "total_contributors_expanded": 0,
            "total_author_repos_enumerated": 0,
            "warnings": [],
        }

    files = [p for p in sorted(rdir.glob("*.json")) if p.is_file() and not p.is_symlink()]
    for p in files:
        file_errs: list[str] = []
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError) as exc:
            invalid_files.append(p.name)
            warnings.append(f"{p.name}: invalid JSON ({exc})")
            continue

        if not isinstance(data, dict):
            invalid_files.append(p.name)
            warnings.append(f"{p.name}: receipt root is not a JSON object")
            continue

        if data.get("schema") != _PORTAL_RECEIPT_SCHEMA:
            file_errs.append(f"bad schema {data.get('schema')!r}")

        digest = data.get("receipt_sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            file_errs.append("missing/malformed receipt_sha256")
        elif digest != _portal_receipt_sha256(data):
            file_errs.append("receipt_sha256 mismatch")

        sop9 = data.get("sop9") if isinstance(data.get("sop9"), dict) else {}
        sop10 = data.get("sop10") if isinstance(data.get("sop10"), dict) else {}
        branches_checked = data.get("branches_checked", sop9.get("branches_checked"))
        open_prs_checked = data.get("open_prs_checked", sop9.get("open_prs_checked"))
        contributors_expanded = data.get("contributors_expanded", sop10.get("contributors_expanded"))
        author_repos_enumerated = data.get("author_repos_enumerated", sop10.get("author_repos_enumerated"))

        if branches_checked is not True:
            file_errs.append("SOP-9 branches_checked!=True")
        if open_prs_checked is not True:
            file_errs.append("SOP-9 open_prs_checked!=True")
        if not isinstance(contributors_expanded, list) or len(contributors_expanded) < 1 or not all(
            isinstance(u, str) and bool(u.strip()) for u in contributors_expanded
        ):
            file_errs.append("SOP-10 contributors_expanded empty/invalid")
        if (
            not isinstance(author_repos_enumerated, int)
            or isinstance(author_repos_enumerated, bool)
            or author_repos_enumerated < 0
        ):
            file_errs.append("SOP-10 author_repos_enumerated invalid")

        for author in sop10.get("authors", []) if isinstance(sop10.get("authors"), list) else []:
            if isinstance(author, dict):
                for r in author.get("public_repos", []) if isinstance(author.get("public_repos"), list) else []:
                    if isinstance(r, dict) and r.get("isPrivate") is not False:
                        file_errs.append(f"private repo leaked: {r.get('full_name')!r}")
        for r in sop10.get("org_recent_public_repos", []) if isinstance(sop10.get("org_recent_public_repos"), list) else []:
            if isinstance(r, dict) and r.get("isPrivate") is not False:
                file_errs.append(f"private org repo leaked: {r.get('full_name')!r}")

        if file_errs:
            invalid_files.append(p.name)
            warnings.append(f"{p.name}: " + "; ".join(file_errs))
        else:
            valid_files.append(p.name)
            total_contributors += len(contributors_expanded)
            total_author_repos += author_repos_enumerated

    return {
        "gate": "K-11b",
        "status": "WARN" if warnings else "PASS",
        "receipts_checked": len(files),
        "valid_receipts": len(valid_files),
        "invalid_receipts": invalid_files,
        "total_contributors_expanded": total_contributors,
        "total_author_repos_enumerated": total_author_repos,
        "warnings": warnings,
    }


_K12_PILLAR_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Physics/Materials/Metrology",
        re.compile(
            r"\b(physics|continuum|optifab|optical|phase[- ]?unwrap|interferometr|spin[- ]?chain|"
            r"quantum|hamiltonian|truss|prestress|bloch|caelis|causal[- ]?current|thermodynamic|"
            r"gravity|stieltjes|hankel|material|metrology|so\(3\)|riesz|nedo|thomson[- ]?schur|"
            r"modulo[- ]?adc|hinged)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Biology/Connectomics/History",
        re.compile(
            r"\b(connectome|drosophila|flyem|endocrine|biology|bio[- ]?connect|hist0ria|historia|"
            r"bayt|heritage|islamic|historical|philology|corpus[- ]?sync|classical[- ]?corpora)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ML/Quant/Kernels",
        re.compile(
            r"\b(hone|siliquant|silikernels|quant|gguf|halo|smollm|gemma|qwen|tokgroup|"
            r"tokenizer|llm|lora|bpw|wgmma|cuda|neural|hf[- ]?card|hf[- ]?pareto|e8qat|strataflux|"
            r"voronoi|jerk|d3[- ]?jerk)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Pure Math/Geometry/Lean",
        re.compile(
            r"\b(lean|math0|incentre|sphere[- ]?cover|four[- ]?cube|six[- ]?cube|borsuk|gram|"
            r"proof|retrodiction|triad|core[- ]?init|verge|formal|schur|algebraic|lattice|"
            r"quotient[- ]?lp|split[- ]?reflection|expander|golden[- ]?thompson)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Commercial/Systems/Tooling",
        re.compile(
            r"\b(blueprint|quote|cad|dxf|commercial|grant|compute|burn|pr[- ]?merge|upstream|"
            r"alphaxiv|portal|crystal|kaizen|aletheia|sop28|tangential[- ]?aperture|cave|"
            r"credential|audit[- ]?resync|tangible[- ]?frontier)\b",
            re.IGNORECASE,
        ),
    ),
)
_WAVE_BRIEF_RE = re.compile(r"^BRIEF_ASTRA_B(\d+)_.*\.md$")


def _classify_k12_pillar(title: str, body: str) -> str:
    scores: dict[str, int] = {}
    for name, pat in _K12_PILLAR_RULES:
        scores[name] = 3 * len(pat.findall(title)) + len(pat.findall(body))
    best_name = _K12_PILLAR_RULES[-1][0]
    best_score = -1
    for name, _ in _K12_PILLAR_RULES:
        sc = scores[name]
        if sc > best_score:
            best_score = sc
            best_name = name
    return best_name


def check_k12_tangential_aperture(exp: Path, *, wave_window: int = 5) -> dict[str, Any]:
    """K-12 Tangential Aperture & Anti-Tunnel-Vision Monitor (`SOP-28` / `LPI-49`).

    Computes exact rational top-2 domain share, raw Herfindahl H = sum(p_i^2),
    normalized Herfindahl H* = (D*H - 1)/(D - 1), and active orthogonal strike count
    across 5 domain pillars from active open rows of `EXPERIMENTATION_QUEUE.md` plus
    the latest `wave_window` numbered frontier wave briefs (`scratch/BRIEF_ASTRA_B*.md`).
    """
    q_md = exp / "cartography" / "EXPERIMENTATION_QUEUE.md"
    scratch = exp / "scratch"
    counts: dict[str, int] = {name: 0 for name, _ in _K12_PILLAR_RULES}
    queue_open_items = 0
    wave_dispatch_items = 0

    if not q_md.is_file():
        return {
            "gate": "K-12",
            "status": "WARN",
            "total_items": 0,
            "queue_open_items": 0,
            "wave_dispatch_items": 0,
            "pillar_counts": counts,
            "top2_pillars": [],
            "top2_share": "0/1",
            "herfindahl": "0/1",
            "norm_herfindahl": "0/1",
            "orthogonal_count": 0,
            "orthogonal_share": "0/1",
            "under_explored_pillars": [name for name, _ in _K12_PILLAR_RULES],
            "warnings": ["EXPERIMENTATION_QUEUE.md missing; cannot audit K-12 tangential aperture"],
        }

    for line in q_md.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("|") and re.search(r"\b(QUEUED|IN_PROGRESS|READY)\b", line):
            cols = [c.strip() for c in line.strip("|").split("|")]
            title = cols[1] if len(cols) > 1 else line[:80]
            body = cols[4] if len(cols) > 4 else line
            pillar = _classify_k12_pillar(title, body)
            counts[pillar] += 1
            queue_open_items += 1

    if wave_window > 0 and scratch.is_dir():
        numbered: list[tuple[int, Path]] = []
        for p in scratch.iterdir():
            if not p.is_file() or p.is_symlink():
                continue
            m = _WAVE_BRIEF_RE.match(p.name)
            if m:
                numbered.append((int(m.group(1)), p))
        numbered.sort(key=lambda kv: (-kv[0], kv[1].name))
        for _, p in numbered[:wave_window]:
            head = p.read_text(encoding="utf-8", errors="replace")[:2048]
            pillar = _classify_k12_pillar(p.name, head)
            counts[pillar] += 1
            wave_dispatch_items += 1

    total = sum(counts.values())
    d = len(_K12_PILLAR_RULES)
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    top2_pillars = [ordered[0][0], ordered[1][0]]
    top2_sum = ordered[0][1] + ordered[1][1]
    ortho_count = total - top2_sum
    sum_sq = sum(v * v for v in counts.values())
    under_explored = [
        name for name, _ in sorted(
            ((k, v) for k, v in counts.items() if k not in top2_pillars),
            key=lambda kv: (kv[1], kv[0]),
        )
    ]

    if total == 0:
        return {
            "gate": "K-12",
            "status": "WARN",
            "total_items": 0,
            "queue_open_items": 0,
            "wave_dispatch_items": 0,
            "pillar_counts": counts,
            "top2_pillars": top2_pillars,
            "top2_share": "0/1",
            "herfindahl": "0/1",
            "norm_herfindahl": "0/1",
            "orthogonal_count": 0,
            "orthogonal_share": "0/1",
            "under_explored_pillars": under_explored,
            "warnings": ["TUNNEL_VISION_ALERT: 0 active open queue/wave items found for K-12 aperture check"],
        }

    top2_share = Fraction(top2_sum, total)
    raw_h = Fraction(sum_sq, total * total)
    norm_h = (raw_h - Fraction(1, d)) / (Fraction(1, 1) - Fraction(1, d))
    ortho_share = Fraction(ortho_count, total)

    top2_exceeds = (4 * top2_sum) > (3 * total)
    norm_h_exceeds = (2 * d * sum_sq) > ((d + 1) * total * total)
    raw_h_exceeds = (2 * sum_sq) > (total * total)
    zero_ortho = ortho_count < 1

    warnings: list[str] = []
    if top2_exceeds or norm_h_exceeds or raw_h_exceeds or zero_ortho:
        reasons: list[str] = []
        if top2_exceeds:
            reasons.append(f"top2_share={top2_share} ({float(top2_share) * 100:.1f}% > 75%)")
        if raw_h_exceeds:
            reasons.append(f"H={raw_h} ({float(raw_h):.3f} > 0.500)")
        if norm_h_exceeds:
            reasons.append(f"H*={norm_h} ({float(norm_h):.3f} > 0.500)")
        if zero_ortho:
            reasons.append("orthogonal_strikes=0")
        under_s = ", ".join(f"{name}={counts[name]}" for name in under_explored)
        warnings.append(
            f"TUNNEL_VISION_ALERT ({'; '.join(reasons)}); top2={top2_pillars}; "
            f"under-explored orthogonal pillars: {under_s}"
        )

    return {
        "gate": "K-12",
        "status": "WARN" if warnings else "PASS",
        "total_items": total,
        "queue_open_items": queue_open_items,
        "wave_dispatch_items": wave_dispatch_items,
        "pillar_counts": counts,
        "top2_pillars": top2_pillars,
        "top2_share": f"{top2_share.numerator}/{top2_share.denominator}",
        "top2_share_float": round(float(top2_share), 4),
        "herfindahl": f"{raw_h.numerator}/{raw_h.denominator}",
        "herfindahl_float": round(float(raw_h), 4),
        "norm_herfindahl": f"{norm_h.numerator}/{norm_h.denominator}",
        "norm_herfindahl_float": round(float(norm_h), 4),
        "orthogonal_count": ortho_count,
        "orthogonal_share": f"{ortho_share.numerator}/{ortho_share.denominator}",
        "under_explored_pillars": under_explored,
        "triggers": {
            "top2_exceeds_3_4": top2_exceeds,
            "norm_herfindahl_exceeds_1_2": norm_h_exceeds,
            "raw_herfindahl_exceeds_1_2": raw_h_exceeds,
            "zero_orthogonal_strikes": zero_ortho,
        },
        "warnings": warnings,
    }


_K13_LINEAGES: tuple[str, ...] = (
    "north_america",
    "europe",
    "east_asia",
    "long_context_4m",
)

_K13_BENCH_LABELS: dict[str, str] = {
    "europe_mistral_large_4": "vibe/mistral-large-4-0 (Europe)",
    "east_asia_qwen4_max": "qwen/qwen4-max (East Asia)",
    "free_muse_ember_1_1": "muse-ember-1.1 (FREE fast Pareto)",
    "free_subq_savant_4m": "opencode/subq-savant-1.4-free (FREE 4M ctx)",
}


def _k13_read_log_head(path: Path, max_bytes: int = 4096) -> str:
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return ""
    try:
        return os.read(fd, max_bytes).decode("utf-8", "replace")
    except OSError:
        return ""
    finally:
        os.close(fd)


def _k13_classify_peer_log(filename: str, head_text: str) -> tuple[str, str, bool, str | None]:
    """Classify a scratch LOG_* file into (cli, lineage, is_astra_ultra, bench_key)."""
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
        return "codex", "north_america", is_ultra, None
    if is_subq:
        return "opencode", "long_context_4m", False, "free_subq_savant_4m"
    if "opencode" in toks:
        if is_ember11 or "muse" in toks:
            return "opencode", "north_america", False, "free_muse_ember_1_1"
        if is_ea_head or "glm" in toks or "deepseek" in toks or "hy4" in toks:
            return "opencode", "east_asia", False, None
        return "opencode", "north_america", False, None
    if "muse" in toks or "ember" in toks:
        if is_ember11 or ("wonder" not in toks and "wonder" not in head_low and "spark" not in toks):
            return "muse", "north_america", False, "free_muse_ember_1_1"
        return "muse", "north_america", False, None
    if "qwen" in toks:
        return "qwen", "east_asia", False, ("east_asia_qwen4_max" if is_qwen4 else None)
    if "vibe" in toks or "mistral" in toks:
        if is_mistral or not is_ea_head:
            return "vibe", "europe", False, "europe_mistral_large_4"
        return "vibe", "east_asia", False, None
    if "hermes" in toks:
        if is_ember11:
            return "hermes", "north_america", False, "free_muse_ember_1_1"
        return "hermes", "east_asia", False, None
    if "commandcode" in toks or "cmdcode" in toks or "inkling" in toks:
        if is_ember11:
            return "commandcode", "north_america", False, "free_muse_ember_1_1"
        if "inkling" in toks or "inkling" in head_low:
            return "commandcode", "north_america", False, None
        return "commandcode", "east_asia", False, None
    if "devin" in toks or "fusion" in toks or "swe" in toks:
        return "devin", "north_america", False, None
    if "claude" in toks or "opus" in toks or "sonnet" in toks:
        return "claude", "north_america", False, None

    if '"thread.started"' in head_low:
        return "codex", "north_america", is_ultra, None
    if "muse:" in head_low:
        return "muse", "north_america", False, ("free_muse_ember_1_1" if is_ember11 else None)
    if '"sessionid":"ses_' in head_low:
        return (
            "opencode",
            ("long_context_4m" if is_subq else ("east_asia" if is_ea_head else "north_america")),
            False,
            ("free_subq_savant_4m" if is_subq else None),
        )
    return "other", "other", False, None


def check_k13_cognitive_diversity(
    exp: Path,
    *,
    window_hours: int = 12,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """K-13: Fail-open global cognitive/geographic diversity & Astra ultra-tier telemetry.

    Audits trailing external CLI `scratch/LOG_*` files for lineage Herfindahl `H_lin`,
    single-region dominance (> 1/2), Astra `ultra` overuse (`3 * ultra > astra`), and
    representation of European (`vibe/mistral-large-4-0`), East Asian (`qwen/qwen4-max`),
    FREE `muse-ember-1.1`, and FREE 4M `opencode/subq-savant-1.4-free`.
    Strictly advisory (`status` in `{"PASS", "WARN"}`, NEVER `"ALERT"`).
    """
    scratch = exp / "scratch"
    now_ts = time.time() if now_epoch is None else float(now_epoch)
    cutoff = now_ts - float(window_hours * 3600)

    cli_counts: dict[str, int] = {}
    lin_counts: dict[str, int] = {k: 0 for k in _K13_LINEAGES}
    bench_rep: dict[str, int] = {k: 0 for k in _K13_BENCH_LABELS}
    ultra_runs = 0
    total = 0

    try:
        entries = sorted(scratch.iterdir(), key=lambda p: p.name) if scratch.is_dir() else []
    except OSError:
        entries = []

    for p in entries:
        if not p.name.startswith("LOG_"):
            continue
        try:
            st = os.lstat(str(p))
        except OSError:
            continue
        if p.is_symlink() or not p.is_file():
            continue
        if st.st_mtime < cutoff:
            continue
        head = _k13_read_log_head(p)
        cli_name, lin_name, is_ultra, bench_key = _k13_classify_peer_log(p.name, head)
        cli_counts[cli_name] = cli_counts.get(cli_name, 0) + 1
        lin_counts[lin_name] = lin_counts.get(lin_name, 0) + 1
        if cli_name == "codex" and is_ultra:
            ultra_runs += 1
        if bench_key is not None:
            bench_rep[bench_key] = bench_rep.get(bench_key, 0) + 1
        total += 1

    astra_runs = cli_counts.get("codex", 0)
    missing_bench = [k for k, v in bench_rep.items() if v == 0]

    if total == 0:
        return {
            "gate": "K-13",
            "status": "PASS",
            "advisory_only": True,
            "window_hours": window_hours,
            "total_runs": 0,
            "cli_counts": {},
            "lineage_counts": lin_counts,
            "herfindahl": "0/1",
            "herfindahl_float": 0.0,
            "max_lineage": "none",
            "single_region_share": "0/1",
            "single_region_share_float": 0.0,
            "astra_runs": 0,
            "ultra_runs": 0,
            "ultra_share": "0/1",
            "bench_representation": bench_rep,
            "missing_bench_perspectives": missing_bench,
            "triggers": {
                "herfindahl_exceeds_half": False,
                "single_region_exceeds_half": False,
                "ultra_overuse": False,
                "missing_key_perspectives": False,
            },
            "warnings": [],
        }

    sum_sq = sum(c * c for c in lin_counts.values())
    h_lin = Fraction(sum_sq, total * total)
    max_lin_name, max_lin_cnt = max(lin_counts.items(), key=lambda kv: (kv[1], kv[0]))
    single_share = Fraction(max_lin_cnt, total)
    ultra_share = Fraction(ultra_runs, astra_runs) if astra_runs > 0 else Fraction(0, 1)

    h_exceeds = (2 * sum_sq) > (total * total)
    single_exceeds = (2 * max_lin_cnt) > total
    ultra_overuse = (astra_runs >= 3) and ((3 * ultra_runs) > astra_runs)
    missing_key_flag = (total >= 3) and bool(missing_bench) and (h_exceeds or single_exceeds)

    warnings: list[str] = []
    if total >= 3 and (h_exceeds or single_exceeds):
        reasons: list[str] = []
        if h_exceeds:
            reasons.append(f"H_lin={h_lin} ({float(h_lin):.3f} > 0.500)")
        if single_exceeds:
            reasons.append(f"max_lineage={max_lin_name}={single_share} ({float(single_share) * 100:.1f}% > 50%)")
        miss_desc = ", ".join(_K13_BENCH_LABELS[k] for k in missing_bench) if missing_bench else "none"
        warnings.append(
            f"COGNITIVE_ECHO_CHAMBER_WARN ({'; '.join(reasons)}; total={total}, "
            f"window={window_hours}h); unrepresented peers: {miss_desc}"
        )
    if ultra_overuse:
        warnings.append(
            f"ASTRA_ULTRA_OVERUSE_WARN (ultra={ultra_runs}/{astra_runs}={ultra_share}, "
            f"exceeds 1/3 cap; reserve ultra strictly for hardest frontier edge-cases)"
        )

    return {
        "gate": "K-13",
        "status": "WARN" if warnings else "PASS",
        "advisory_only": True,
        "window_hours": window_hours,
        "total_runs": total,
        "cli_counts": dict(sorted(cli_counts.items())),
        "lineage_counts": lin_counts,
        "herfindahl": f"{h_lin.numerator}/{h_lin.denominator}",
        "herfindahl_float": round(float(h_lin), 4),
        "max_lineage": max_lin_name,
        "single_region_share": f"{single_share.numerator}/{single_share.denominator}",
        "single_region_share_float": round(float(single_share), 4),
        "astra_runs": astra_runs,
        "ultra_runs": ultra_runs,
        "ultra_share": f"{ultra_share.numerator}/{ultra_share.denominator}",
        "bench_representation": bench_rep,
        "missing_bench_perspectives": missing_bench,
        "triggers": {
            "herfindahl_exceeds_half": h_exceeds,
            "single_region_exceeds_half": single_exceeds,
            "ultra_overuse": ultra_overuse,
            "missing_key_perspectives": missing_key_flag,
        },
        "warnings": warnings,
    }


def _evaluate_k14_frontier_routing(plugin_root: Path) -> dict[str, Any]:
    """Evaluate SOP-11c/K-14 hook wiring and free-P1 rote routing without host-path leaks."""
    errors: list[str] = []
    hook_rel = Path("hooks") / "frontier_routing_pre.py"
    hooks_json_rel = Path("hooks.json")
    selector_rel = Path("scripts") / "select_pareto_model.py"
    hook_path = plugin_root / hook_rel
    hooks_json_path = plugin_root / hooks_json_rel
    selector_path = plugin_root / selector_rel

    hook_exists = hook_path.is_file()
    if not hook_exists:
        errors.append("missing hooks/frontier_routing_pre.py")

    hook_enabled = False
    matcher_ok = False
    command_ok = False
    hooks_json_valid = False
    if not hooks_json_path.is_file():
        errors.append("missing hooks.json")
    else:
        try:
            hooks_data = json.loads(hooks_json_path.read_text(encoding="utf-8"))
            hooks_json_valid = isinstance(hooks_data, dict)
        except (OSError, json.JSONDecodeError, ValueError):
            hooks_data = {}
            errors.append("hooks.json is not valid strict JSON")
        block = hooks_data.get("aletheia-frontier-routing-guard") if isinstance(hooks_data, dict) else None
        if not isinstance(block, dict):
            errors.append("missing aletheia-frontier-routing-guard block")
        else:
            hook_enabled = block.get("enabled") is True
            if not hook_enabled:
                errors.append("aletheia-frontier-routing-guard is not enabled")
            pre = block.get("PreToolUse")
            if not isinstance(pre, list):
                errors.append("aletheia-frontier-routing-guard lacks PreToolUse list")
            else:
                for item in pre:
                    if not isinstance(item, dict):
                        continue
                    matcher = str(item.get("matcher", ""))
                    if matcher == "invoke_subagent|swarm":
                        matcher_ok = True
                        hs = item.get("hooks")
                        if isinstance(hs, list):
                            for h in hs:
                                if isinstance(h, dict) and h.get("command") == "python3 -I -B ./hooks/frontier_routing_pre.py":
                                    command_ok = True
                if not matcher_ok:
                    errors.append("frontier guard PreToolUse matcher is not invoke_subagent|swarm")
                if not command_ok:
                    errors.append("frontier guard command is not python3 -I -B ./hooks/frontier_routing_pre.py")

    rote_route_ok = False
    mechanical_alias_ok = False
    strict_peer_set_ok = False
    if not selector_path.is_file():
        errors.append("missing scripts/select_pareto_model.py")
    else:
        try:
            selector_text = selector_path.read_text(encoding="utf-8")
        except OSError:
            selector_text = ""
            errors.append("scripts/select_pareto_model.py is unreadable")
        rote_route_ok = '"rote_packaging"' in selector_text
        mechanical_alias_ok = '"mechanical_ops": "rote_packaging"' in selector_text
        strict_peer_set_ok = all(
            token in selector_text
            for token in (
                "ROTE_FREE_P1_MODELS",
                "devin/swe-2-1",
                "muse/ember-1.1",
                "opencode/subq-savant-1.4-free",
                "hermes/hy4-flash-free",
            )
        )
        if not rote_route_ok:
            errors.append("select_pareto_model.py lacks rote_packaging route")
        if not mechanical_alias_ok:
            errors.append("select_pareto_model.py lacks mechanical_ops -> rote_packaging alias")
        if not strict_peer_set_ok:
            errors.append("select_pareto_model.py lacks strict free-P1 rote peer set")

    return {
        "gate": "K-14",
        "status": "PASS" if not errors else "ALERT",
        "hook_exists": hook_exists,
        "hooks_json_valid": hooks_json_valid,
        "hook_enabled": hook_enabled,
        "matcher_ok": matcher_ok,
        "command_ok": command_ok,
        "rote_route_ok": rote_route_ok,
        "mechanical_alias_ok": mechanical_alias_ok,
        "strict_peer_set_ok": strict_peer_set_ok,
        "errors": errors,
    }


def check_k14_frontier_routing_discipline(exp: Path) -> dict[str, Any]:
    """K-14: Frontier-only Gemini discipline (`SOP-11c`) wired into hooks and Pareto routing."""
    del exp  # Plugin-internal invariant; expedition root is intentionally unused.
    plugin_root = Path(__file__).resolve().parents[1]
    return _evaluate_k14_frontier_routing(plugin_root)


def run_all(exp: Path, *, max_rag_age_hours: float = 96.0) -> dict[str, Any]:
    gates = [
        check_k07_crystals(exp),
        check_k08_pi_fidelity(exp),
        check_k09_rag_and_queues(exp, max_rag_age_hours=max_rag_age_hours),
        check_k10_claim_witness_spot(exp),
        check_k11_portal_convergence_depth(exp),
        check_k11b_repo_portal_receipts(exp),
        check_k12_tangential_aperture(exp),
        check_k13_cognitive_diversity(exp),
        check_k14_frontier_routing_discipline(exp),
    ]
    alerts = sum(1 for g in gates if g["status"] == "ALERT")
    warns = sum(1 for g in gates if g["status"] == "WARN")
    return {
        "schema": SCHEMA,
        "overall_status": "HEALTHY" if alerts == 0 else "ALERT",
        "alert_count": alerts,
        "warn_count": warns,
        "gates": gates,
    }


def _self_test() -> dict[str, Any]:
    s129 = check_s129_sequence(["alpha beta gamma delta epsilon", "fixed loop", "fixed loop"])
    if not s129["trapped_p1_p2"] or s129["contraction_e"] <= 0.2:
        raise RuntimeError(f"S129 trap detector failed: {s129}")
    with tempfile.TemporaryDirectory(prefix="epi_chk_") as tmp_s:
        tmp = Path(tmp_s)
        (tmp / "cartography").mkdir()
        (tmp / "cartography" / "PI_INBOX.jsonl").write_text("", encoding="utf-8")
        k08_bad = check_k08_pi_fidelity(tmp)
        if k08_bad["status"] != "ALERT":
            raise RuntimeError("Zero-byte PI_INBOX.jsonl failed to trigger K-08 ALERT")
        (tmp / "cartography" / "frontier_portals.md").write_text("## Portal 998: Foo\n## Portal 999: Bar\n", encoding="utf-8")
        (tmp / "cartography" / "CONVERGENCE_WEAVES.md").write_text("Verified P998 via CONV-TEST PASS.\n", encoding="utf-8")
        k11_skim = check_k11_portal_convergence_depth(tmp)
        if k11_skim["status"] != "WARN" or k11_skim["uncovered_portals"] != [999]:
            raise RuntimeError(f"K-11 failed to flag skimmed portal P999: {k11_skim}")
        (tmp / "cartography" / "CONVERGENCE_WEAVES.md").write_text("Verified P998..P999 via CONV-TEST PASS.\n", encoding="utf-8")
        k11_ok = check_k11_portal_convergence_depth(tmp)
        if k11_ok["status"] != "PASS" or k11_ok["uncovered_portals"]:
            raise RuntimeError(f"K-11 failed to pass covered portals P998..P999: {k11_ok}")

        # K-11b self-test: absent dir -> PASS, incomplete/tampered receipt -> WARN, valid SHA-256 receipt -> PASS
        k11b_empty = check_k11b_repo_portal_receipts(tmp)
        if k11b_empty["status"] != "PASS" or k11b_empty["receipts_checked"] != 0:
            raise RuntimeError(f"K-11b failed empty-dir non-breaking PASS: {k11b_empty}")
        pr_dir = tmp / "scratch" / "portal_receipts"
        pr_dir.mkdir(parents=True, exist_ok=True)
        bad_rec = {
            "schema": _PORTAL_RECEIPT_SCHEMA,
            "repo": "demo/bad",
            "branches_checked": True,
            "open_prs_checked": False,
            "contributors_expanded": [],
            "author_repos_enumerated": 0,
            "receipt_sha256": "0" * 64,
        }
        (pr_dir / "demo__bad.json").write_text(json.dumps(bad_rec), encoding="utf-8")
        k11b_bad = check_k11b_repo_portal_receipts(tmp)
        if k11b_bad["status"] != "WARN" or k11b_bad["invalid_receipts"] != ["demo__bad.json"]:
            raise RuntimeError(f"K-11b failed to warn on invalid receipt: {k11b_bad}")
        (pr_dir / "demo__bad.json").unlink()
        good_rec: dict[str, Any] = {
            "schema": _PORTAL_RECEIPT_SCHEMA,
            "repo": "demo/good",
            "branches_checked": True,
            "open_prs_checked": True,
            "contributors_expanded": ["alice"],
            "author_repos_enumerated": 4,
            "sop9": {"branches_checked": True, "open_prs_checked": True},
            "sop10": {
                "contributors_expanded": ["alice"],
                "author_repos_enumerated": 4,
                "authors": [{"login": "alice", "public_repos": [{"full_name": "alice/x", "isPrivate": False}]}],
                "org_recent_public_repos": [],
            },
        }
        good_rec["receipt_sha256"] = _portal_receipt_sha256(good_rec)
        (pr_dir / "demo__good.json").write_text(json.dumps(good_rec), encoding="utf-8")
        k11b_ok = check_k11b_repo_portal_receipts(tmp)
        if (
            k11b_ok["status"] != "PASS"
            or k11b_ok["valid_receipts"] != 1
            or k11b_ok["total_author_repos_enumerated"] != 4
        ):
            raise RuntimeError(f"K-11b failed to pass valid SHA-256 receipt: {k11b_ok}")
        q_file = tmp / "cartography" / "EXPERIMENTATION_QUEUE.md"
        q_file.write_text(
            "| 1 | `EXP-Q1-HONE-QUANT` | 2026-12-12 | 10/1 | SiliQuant SmolLM2 GGUF quant | W1 | `QUEUED` |\n"
            "| 2 | `EXP-Q2-SILIQUANT-CUDA` | 2026-12-12 | 10/1 | WGMMA CUDA kernel LoRA | W2 | `QUEUED` |\n"
            "| 3 | `EXP-Q3-GEMMA-BPW` | 2026-12-12 | 10/1 | Gemma neural tokenizer quant | W3 | `IN_PROGRESS` |\n"
            "| 4 | `EXP-Q4-HALO-LLM` | 2026-12-12 | 10/1 | HALO LLM quant sweep | W4 | `READY` |\n"
            "| 5 | `EXP-Q5-QWEN-QUANT` | 2026-12-12 | 10/1 | Qwen4 quantization test | W5 | `QUEUED` |\n",
            encoding="utf-8",
        )
        k12_tv = check_k12_tangential_aperture(tmp)
        if k12_tv["status"] != "WARN" or not any("TUNNEL_VISION_ALERT" in w for w in k12_tv["warnings"]):
            raise RuntimeError(f"K-12 failed to flag tunnel-vision queue: {k12_tv}")
        q_file.write_text(
            "| 1 | `EXP-Q1-HONE-QUANT` | 2026-12-12 | 10/1 | SiliQuant SmolLM2 GGUF quant | W1 | `QUEUED` |\n"
            "| 2 | `EXP-Q2-LEAN-SPHERE` | 2026-12-12 | 10/1 | Lean Borsuk sphere proof | W2 | `QUEUED` |\n"
            "| 3 | `EXP-Q3-OPTIFAB-PHASE` | 2026-12-12 | 10/1 | Optical interferometry phase unwrapping | W3 | `IN_PROGRESS` |\n"
            "| 4 | `EXP-Q4-CONNECTOME-BIO` | 2026-12-12 | 10/1 | Drosophila connectome biology endocrine | W4 | `READY` |\n"
            "| 5 | `EXP-Q5-BLUEPRINT-CAD` | 2026-12-12 | 10/1 | Blueprint CAD quote commercial system | W5 | `QUEUED` |\n",
            encoding="utf-8",
        )
        k12_ok = check_k12_tangential_aperture(tmp)
        if k12_ok["status"] != "PASS" or k12_ok["orthogonal_count"] < 1:
            raise RuntimeError(f"K-12 failed to pass balanced multi-domain queue: {k12_ok}")

        # K-13 self-test: monoculture WARN (never ALERT), ultra-overuse WARN, balanced 4-lineage PASS
        sc_mono = tmp / "k13_mono"
        (sc_mono / "scratch").mkdir(parents=True)
        for idx in range(5):
            (sc_mono / "scratch" / f"LOG_CODEX_{idx}.log").write_text("gpt-6.3-astra#high\n", encoding="utf-8")
        k13_mono = check_k13_cognitive_diversity(sc_mono)
        if (
            k13_mono["status"] != "WARN"
            or k13_mono["herfindahl"] != "1/1"
            or not k13_mono["triggers"]["herfindahl_exceeds_half"]
            or not k13_mono["triggers"]["single_region_exceeds_half"]
        ):
            raise RuntimeError(f"K-13 monoculture failed expected advisory WARN: {k13_mono}")

        sc_ultra = tmp / "k13_ultra"
        (sc_ultra / "scratch").mkdir(parents=True)
        (sc_ultra / "scratch" / "LOG_CODEX_1.log").write_text("gpt-6.3-astra#ultra\n", encoding="utf-8")
        (sc_ultra / "scratch" / "LOG_CODEX_2.log").write_text("gpt-6.3-astra#ultra\n", encoding="utf-8")
        (sc_ultra / "scratch" / "LOG_CODEX_3.log").write_text("gpt-6.3-astra#high\n", encoding="utf-8")
        (sc_ultra / "scratch" / "LOG_VIBE_1.log").write_text("mistral-large-4-0\n", encoding="utf-8")
        (sc_ultra / "scratch" / "LOG_VIBE_2.log").write_text("mistral-large-4-0\n", encoding="utf-8")
        (sc_ultra / "scratch" / "LOG_QWEN_1.log").write_text("qwen4-max\n", encoding="utf-8")
        (sc_ultra / "scratch" / "LOG_QWEN_2.log").write_text("qwen4-max\n", encoding="utf-8")
        k13_ultra = check_k13_cognitive_diversity(sc_ultra)
        if k13_ultra["status"] != "WARN" or not k13_ultra["triggers"]["ultra_overuse"]:
            raise RuntimeError(f"K-13 ultra overuse failed expected advisory WARN: {k13_ultra}")

        sc_bal = tmp / "k13_bal"
        (sc_bal / "scratch").mkdir(parents=True)
        (sc_bal / "scratch" / "LOG_CODEX_1.log").write_text("gpt-6.3-astra#high\n", encoding="utf-8")
        (sc_bal / "scratch" / "LOG_MUSE_1.log").write_text("muse-ember-1.1\n", encoding="utf-8")
        (sc_bal / "scratch" / "LOG_VIBE_1.log").write_text("mistral-large-4-0\n", encoding="utf-8")
        (sc_bal / "scratch" / "LOG_VIBE_2.log").write_text("mistral-large-4-0\n", encoding="utf-8")
        (sc_bal / "scratch" / "LOG_QWEN_1.log").write_text("qwen4-max\n", encoding="utf-8")
        (sc_bal / "scratch" / "LOG_QWEN_2.log").write_text("qwen4-max\n", encoding="utf-8")
        (sc_bal / "scratch" / "LOG_SUBQ_1.log").write_text("opencode/subq-savant-1.4-free\n", encoding="utf-8")
        k13_bal = check_k13_cognitive_diversity(sc_bal)
        if (
            k13_bal["status"] != "PASS"
            or k13_bal["herfindahl"] != "13/49"
            or k13_bal["missing_bench_perspectives"]
            or k13_bal["triggers"]["ultra_overuse"]
        ):
            raise RuntimeError(f"K-13 balanced 4-lineage bench failed PASS: {k13_bal}")

        # K-14 self-test: missing guard -> ALERT; correctly wired minimal plugin fixture -> PASS
        plugin_missing = tmp / "plugin_missing"
        plugin_missing.mkdir()
        k14_missing = _evaluate_k14_frontier_routing(plugin_missing)
        if k14_missing["status"] != "ALERT" or not k14_missing["errors"]:
            raise RuntimeError(f"K-14 missing fixture failed expected ALERT: {k14_missing}")
        (plugin_missing / "hooks").mkdir()
        (plugin_missing / "scripts").mkdir()
        (plugin_missing / "hooks" / "frontier_routing_pre.py").write_text("# hook\n", encoding="utf-8")
        (plugin_missing / "hooks.json").write_text(json.dumps({
            "aletheia-frontier-routing-guard": {
                "enabled": True,
                "PreToolUse": [{
                    "matcher": "invoke_subagent|swarm",
                    "hooks": [{"type": "command", "command": "python3 -I -B ./hooks/frontier_routing_pre.py", "timeout": 5}],
                }],
            }
        }), encoding="utf-8")
        (plugin_missing / "scripts" / "select_pareto_model.py").write_text(
            '"rote_packaging" "mechanical_ops": "rote_packaging" ROTE_FREE_P1_MODELS devin/swe-2-1 muse/ember-1.1 opencode/subq-savant-1.4-free hermes/hy4-flash-free\n',
            encoding="utf-8",
        )
        k14_ok = _evaluate_k14_frontier_routing(plugin_missing)
        if k14_ok["status"] != "PASS" or k14_ok["errors"]:
            raise RuntimeError(f"K-14 wired fixture failed expected PASS: {k14_ok}")
    return {"schema": SCHEMA, "self_test": "PASS"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Standalone Epistemic Health Checker (K-07..K-14).")
    ap.add_argument("--expedition", default=os.path.expanduser("~/Projects/expedition"))
    ap.add_argument("--max-rag-age-hours", type=float, default=96.0)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(argv)
    if ns.self_test:
        print(json.dumps(_self_test(), sort_keys=True))
        return 0
    report = run_all(Path(os.path.expanduser(ns.expedition)), max_rag_age_hours=ns.max_rag_age_hours)
    if ns.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"[epistemic-health] {report['overall_status']} (alerts={report['alert_count']}, warns={report['warn_count']})")
        for g in report["gates"]:
            if g["gate"] == "K-11b":
                print(
                    f"  K-11b: {g['status']} (receipts={g['receipts_checked']}, valid={g['valid_receipts']}, "
                    f"authors={g['total_contributors_expanded']}, author_repos={g['total_author_repos_enumerated']})"
                )
            elif g["gate"] == "K-12" and g["status"] == "PASS":
                print(
                    f"  K-12: PASS (top2={g['top2_share']}, H={g['herfindahl']}, "
                    f"H*={g['norm_herfindahl']}, ortho={g['orthogonal_count']}/{g['total_items']})"
                )
            elif g["gate"] == "K-13":
                print(
                    f"  K-13: {g['status']} (runs={g['total_runs']}, H_lin={g['herfindahl']}, "
                    f"max={g['max_lineage']}@{g['single_region_share']}, ultra={g['ultra_runs']}/{g['astra_runs']})"
                )
            else:
                print(f"  {g['gate']}: {g['status']}")
            for err in g.get("errors", []) + g.get("violations", []):
                print(f"    - ALERT: {err}")
            for w in g.get("warnings", []):
                print(f"    - WARN: {w}")
    return 0 if report["alert_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
