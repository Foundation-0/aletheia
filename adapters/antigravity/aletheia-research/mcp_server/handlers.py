"""Modular tool and resource handlers for `aletheia-mcp`.

All handlers are pure Python 3 stdlib, zero bare asserts, zero home-path literals,
LF-only, and R4-parity clean under `-I -B`, `-I -O -B`, and `-I -B -W error`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Any

from security import (
    McpToolError,
    canonical_sha256,
    check_h4_forbidden,
    check_modal_profile_allowed,
    contains_home_literal,
    read_regular_file_nofollow,
    resolve_confined_path,
    sanitize_error_path,
    scan_lean_source,
    sha256_bytes,
    validate_crystal_name,
)


PLUGIN_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_DIR / "scripts"

MAX_CRYSTAL_BYTES = 32_768
MIN_CRYSTAL_FORMULAS = 8
REQUIRED_SLOTS = (
    "## Slot 1",
    "## Slot 2",
    "## Slot 3",
    "## Slot 4",
    "## Slot 5",
)
_PREFIX_TS_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
_DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
_INLINE_MATH_RE = re.compile(r"(?<!\$)\$(?!\$)([^$\n]{3,240}?)\$(?!\$)")
_CODE_REL_RE = re.compile(r"`([^`\n]{4,200}?(?:=|<=|>=|!=|->|<->|\\le|\\ge|\\equiv|\b\d+/\d+\b)[^`\n]*)`")
_REL_OP_RE = re.compile(
    r"(=|<=|>=|<|>|\\le\b|\\ge\b|\\equiv\b|\\approx\b|\\sim\b|\\succeq\b|\\preceq\b|\\implies\b|\\iff\b|\\subset|\\in\b|\b\d+/\d+\b)"
)
_SLOT_ARG_RE = re.compile(r"^(?:##\s*)?(?:slot\s*)?([1-5])$", re.IGNORECASE)
_SLOT_HEADER_RE = re.compile(r"^##\s+Slot\s+([1-5])\b.*$", re.MULTILINE)
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,48}")
_ALLOWED_EXT_FAMILIES = frozenset({"qwen", "devin", "vibe", "muse", "opencode", "hermes", "commandcode", "claude"})
_OPEN_GAP_MARKERS = ("DROPPED", "RESCUE", "PARTIAL", "BLOCKED", "PENDING", "ZERO-PUBLIC-TRACE")


def expedition_dir() -> Path:
    override = os.environ.get("ALETHEIA_EXPEDITION_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / "Projects" / "expedition").resolve()


def allowed_workspace_roots() -> list[Path]:
    roots: list[Path] = []
    extra = os.environ.get("ALETHEIA_ALLOWED_ROOTS", "").strip()
    if extra:
        for item in extra.split(os.pathsep):
            if item.strip():
                roots.append(Path(item.strip()).expanduser().resolve())
    exp = expedition_dir()
    roots.append(exp)
    projects = (Path.home() / "Projects").resolve()
    if projects.exists():
        roots.append(projects)
    roots.append(PLUGIN_DIR.resolve())
    # Deduplicate preserving order
    seen: set[Path] = set()
    uniq: list[Path] = []
    for r in roots:
        if r not in seen:
            seen.add(r)
            uniq.append(r)
    return uniq


def _extract_substantive_formulas(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for rx in (_DISPLAY_MATH_RE, _INLINE_MATH_RE, _CODE_REL_RE):
        for m in rx.finditer(text):
            norm = re.sub(r"\s+", " ", m.group(1).strip())
            if len(norm) < 4 or not _REL_OP_RE.search(norm):
                continue
            if norm not in seen:
                seen.add(norm)
                found.append(norm)
    return found


def _validate_crystal_text(text: str, *, min_formulas: int = MIN_CRYSTAL_FORMULAS) -> tuple[bool, list[str], int]:
    errors: list[str] = []
    raw = text.encode("utf-8")
    if b"\r" in raw:
        errors.append("CRLF line endings detected (LF-only required)")
    if len(raw) == 0 or len(raw) > MAX_CRYSTAL_BYTES:
        errors.append(f"byte size {len(raw)} outside (0, {MAX_CRYSTAL_BYTES}]")
    if contains_home_literal(text):
        errors.append("unix_home_path literal detected")
    prefix_head = "\n".join(text.splitlines()[:3])
    if _PREFIX_TS_RE.search(prefix_head):
        errors.append("volatile ISO timestamp in first 3 prefix lines")
    last_pos = -1
    for slot in REQUIRED_SLOTS:
        pos = text.find(slot)
        if pos < 0:
            errors.append(f"missing required heading prefix: {slot}")
        elif pos <= last_pos:
            errors.append(f"slot out of order: {slot}")
        else:
            last_pos = pos
    formulas = _extract_substantive_formulas(text)
    if len(formulas) < min_formulas:
        errors.append(f"formula_count {len(formulas)} < min_formulas {min_formulas}")
    return (len(errors) == 0), errors, len(formulas)


def _resolve_crystal_path(name: str) -> Path:
    clean = validate_crystal_name(name)
    crystals_dir = expedition_dir() / "cartography" / "crystals"
    if not crystals_dir.is_dir():
        raise McpToolError("ERR_CRYSTALS_DIR_MISSING", "cartography/crystals directory not found")
    candidates = [crystals_dir / f"{clean}.md"]
    if not clean.endswith("_crystal"):
        candidates.append(crystals_dir / f"{clean}_crystal.md")
    for cand in candidates:
        if cand.exists() or cand.is_symlink():
            return resolve_confined_path(str(cand), [crystals_dir])
    raise McpToolError("ERR_CRYSTAL_NOT_FOUND", f"Crystal not found: {clean}")


def _parse_crystal_slots(text: str) -> list[dict[str, Any]]:
    matches = list(_SLOT_HEADER_RE.finditer(text))
    slots: list[dict[str, Any]] = []
    for idx, m in enumerate(matches):
        slot_num = int(m.group(1))
        start = m.start()
        body_start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[body_start:end].strip()
        slots.append(
            {
                "slot": slot_num,
                "heading": m.group(0).strip(),
                "start_offset": start,
                "end_offset": end,
                "bytes": len(body.encode("utf-8")),
                "formula_count": len(_extract_substantive_formulas(body)),
            }
        )
    return slots


# ---------- Pure-Python SO(16) 3-Body Cayley-Menger Triangle Kernel (zero torch/numpy) ----------

def _hash_unit_vec(text: str, dim: int = 16) -> list[float]:
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall((text or "").lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    for tok in tokens:
        h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = h[0] % dim
        sign = 1.0 if (h[1] & 1) == 0 else -1.0
        vec[idx] += sign
        idx2 = h[2] % dim
        sign2 = 0.5 if (h[3] & 1) == 0 else -0.5
        vec[idx2] += sign2
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        vec[0] = 1.0
        return vec
    return [x / norm for x in vec]


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _cayley_triad_signature(lock_txt: str, mech_txt: str, inv_txt: str) -> tuple[float, float, float, float, float]:
    """Return exact SO(16)-invariant (g12, g23, g31, p123, det_G123) on S^15."""
    v1 = _hash_unit_vec(lock_txt)
    v2 = _hash_unit_vec(mech_txt)
    v3 = _hash_unit_vec(inv_txt)
    g12 = max(-1.0, min(1.0, _dot(v1, v2)))
    g23 = max(-1.0, min(1.0, _dot(v2, v3)))
    g31 = max(-1.0, min(1.0, _dot(v3, v1)))
    p123 = g12 * g23 * g31
    det = max(0.0, 1.0 + 2.0 * p123 - g12 * g12 - g23 * g23 - g31 * g31)
    return g12, g23, g31, p123, det


def _cayley_similarity(sig_a: tuple[float, ...], sig_b: tuple[float, ...]) -> float:
    dist_sq = sum((x - y) * (x - y) for x, y in zip(sig_a, sig_b))
    return 1.0 / (1.0 + math.sqrt(dist_sq))


def _find_local_file_pointers(terms: list[str], exp: Path, limit: int = 3) -> list[str]:
    if not terms:
        return []
    targets = [
        exp / "cartography" / "PI_IDEAS_LEDGER.md",
        exp / "cartography" / "crystals" / "coordinator_crystal.md",
        exp / "cartography" / "crystals" / "kaizen-core.md",
        exp / "cartography" / "RECOVERY_AND_CONVERGENCE_MAP.md",
    ]
    hits: list[str] = []
    lower_terms = [t.lower() for t in terms[:4] if len(t) >= 3]
    if not lower_terms:
        return hits
    for target in targets:
        if not target.is_file() or target.is_symlink():
            continue
        try:
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        rel = str(target.relative_to(exp))
        for lineno, line in enumerate(lines, start=1):
            low = line.lower()
            if all(t in low for t in lower_terms[:2]):
                hits.append(f"{rel}:{lineno}")
                if len(hits) >= limit:
                    return hits
                break
    return hits


# ==================== TOOL 1: aletheia_interpose ====================

def tool_aletheia_interpose(args: dict[str, Any]) -> dict[str, Any]:
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        raise McpToolError("ERR_INVALID_ARGS", "`query` must be a non-empty string")
    if len(query) > 4096:
        raise McpToolError("ERR_INVALID_ARGS", "`query` exceeds 4096 characters")
    top_k = args.get("top_k", 5)
    if type(top_k) is not int or top_k < 1 or top_k > 25:
        raise McpToolError("ERR_INVALID_ARGS", "`top_k` must be an integer in [1, 25]")
    use_caelis_cli = bool(args.get("use_caelis_cli", False))

    t0 = time.perf_counter()
    exp = expedition_dir()
    db_path = exp / "cartography" / "epistemic_rag.sqlite"
    if not db_path.is_file() or db_path.is_symlink():
        raise McpToolError("ERR_RAG_DB_MISSING", "cartography/epistemic_rag.sqlite not found")

    raw_terms = _TOKEN_RE.findall(query)
    dedup_terms: list[str] = []
    for tok in raw_terms:
        low = tok.lower()
        if low not in dedup_terms:
            dedup_terms.append(low)

    q_sig = _cayley_triad_signature(query, " ".join(dedup_terms), query)
    candidates: dict[str, dict[str, Any]] = {}

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    try:
        node_count = int(conn.execute("SELECT count(*) FROM nodes").fetchone()[0])
        edge_count = int(conn.execute("SELECT count(*) FROM edges").fetchone()[0])

        # 1) FTS5 BM25 query
        if dedup_terms:
            fts_query = " OR ".join(f'"{t}"' for t in dedup_terms[:10])
            try:
                rows = conn.execute(
                    """
                    SELECT n.id, n.node_type, n.org, n.title, n.summary, n.url,
                           n.operator_tags_json, n.obstruction_tags_json,
                           n.is_verified_cert, bm25(fts_chunks) AS rank_score
                    FROM fts_chunks
                    JOIN nodes n ON n.id = fts_chunks.node_id
                    WHERE fts_chunks MATCH ?
                    ORDER BY rank_score
                    LIMIT ?
                    """,
                    (fts_query, max(top_k * 6, 30)),
                ).fetchall()
                for row in rows:
                    nid = row[0]
                    bm25_val = float(row[9]) if row[9] is not None else 0.0
                    candidates[nid] = {
                        "id": nid,
                        "node_type": row[1],
                        "org": row[2],
                        "title": row[3],
                        "summary": (row[4] or "")[:360],
                        "url": row[5],
                        "operator_tags": json.loads(row[6] or "[]"),
                        "obstruction_tags": json.loads(row[7] or "[]"),
                        "is_verified_cert": bool(row[8]),
                        "fts_score": round(max(0.0, -bm25_val), 6),
                    }
            except sqlite3.OperationalError:
                pass

        # 2) Exact operator/obstruction tag + title scan fallback/enrichment
        if len(candidates) < top_k * 3 and dedup_terms:
            like_pat = f"%{dedup_terms[0]}%"
            rows = conn.execute(
                """
                SELECT id, node_type, org, title, summary, url,
                       operator_tags_json, obstruction_tags_json, is_verified_cert
                FROM nodes
                WHERE lower(operator_tags_json) LIKE ?
                   OR lower(obstruction_tags_json) LIKE ?
                   OR lower(title) LIKE ?
                LIMIT 40
                """,
                (like_pat, like_pat, like_pat),
            ).fetchall()
            for row in rows:
                nid = row[0]
                if nid not in candidates:
                    candidates[nid] = {
                        "id": nid,
                        "node_type": row[1],
                        "org": row[2],
                        "title": row[3],
                        "summary": (row[4] or "")[:360],
                        "url": row[5],
                        "operator_tags": json.loads(row[6] or "[]"),
                        "obstruction_tags": json.loads(row[7] or "[]"),
                        "is_verified_cert": bool(row[8]),
                        "fts_score": 0.0,
                    }

        # Score candidates with exact tag hits + pure-Python Cayley-Menger S^15 Gram similarity
        scored: list[dict[str, Any]] = []
        for item in candidates.values():
            op_tags = [str(x) for x in item["operator_tags"]]
            ob_tags = [str(x) for x in item["obstruction_tags"]]
            all_tags_low = " ".join(op_tags + ob_tags).lower()
            exact_tag_hits = sum(1 for t in dedup_terms if t in all_tags_low)
            title_hits = sum(1 for t in dedup_terms if t in item["title"].lower())
            n_sig = _cayley_triad_signature(
                " ".join(ob_tags) or item["summary"],
                " ".join(op_tags) or item["title"],
                item["title"] + " " + item["summary"],
            )
            cayley_sim = _cayley_similarity(q_sig, n_sig)
            combined = (
                2.5 * exact_tag_hits
                + 1.5 * title_hits
                + min(item["fts_score"], 15.0) * 0.35
                + cayley_sim * 1.25
                + (0.4 if item["is_verified_cert"] else 0.0)
            )
            item["exact_tag_hits"] = exact_tag_hits
            item["cayley_det"] = round(n_sig[4], 6)
            item["cayley_sim"] = round(cayley_sim, 6)
            item["score"] = round(combined, 6)
            scored.append(item)

        scored.sort(key=lambda x: (-x["score"], x["id"]))
        top_hits = scored[:top_k]

        # Attach 1-hop relational edges
        for hit in top_hits:
            edges = conn.execute(
                """
                SELECT dst, edge_type, weight_num, weight_den
                FROM edges WHERE src = ?
                ORDER BY (CAST(weight_num AS REAL) / MAX(weight_den, 1)) DESC, dst ASC
                LIMIT 3
                """,
                (hit["id"],),
            ).fetchall()
            hit["neighbors"] = [
                {"dst": e[0], "edge_type": e[1], "weight": f"{e[2]}/{e[3]}"}
                for e in edges
            ]
    finally:
        conn.close()

    file_pointers = _find_local_file_pointers(dedup_terms, exp, limit=5)

    caelis_cli_note: dict[str, Any] | None = None
    if use_caelis_cli:
        caelis_script = exp / "tools" / "caelis_interpose.py"
        if caelis_script.is_file() and not caelis_script.is_symlink():
            caelis_cli_note = {
                "available": True,
                "script": "tools/caelis_interpose.py",
                "invoked": False,
                "note": "Skipped heavy PyTorch subprocess under K-06 lightweight MCP mode; geometric S^15 Cayley-Menger scoring applied in-process.",
            }
        else:
            caelis_cli_note = {"available": False, "invoked": False}

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload: dict[str, Any] = {
        "ok": True,
        "query": query,
        "terms": dedup_terms,
        "corpus_stats": {"nodes": node_count, "edges": edge_count},
        "hit_count": len(top_hits),
        "hits": top_hits,
        "file_pointers": file_pointers,
        "elapsed_ms": elapsed_ms,
    }
    if caelis_cli_note is not None:
        payload["caelis_cli"] = caelis_cli_note
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== TOOL 2: crystal_read ====================

def tool_crystal_read(args: dict[str, Any]) -> dict[str, Any]:
    name = args.get("name")
    if not isinstance(name, str):
        raise McpToolError("ERR_INVALID_ARGS", "`name` must be a string")
    cpath = _resolve_crystal_path(name)
    raw = read_regular_file_nofollow(cpath, max_bytes=MAX_CRYSTAL_BYTES * 2)
    text = raw.decode("utf-8")
    ok, errors, fcount = _validate_crystal_text(text)
    payload: dict[str, Any] = {
        "ok": True,
        "name": validate_crystal_name(name),
        "file": cpath.name,
        "sha256": sha256_bytes(raw),
        "bytes": len(raw),
        "formula_count": fcount,
        "check_ok": ok,
        "check_errors": errors,
        "slots": _parse_crystal_slots(text),
        "content": text,
    }
    payload["receipt_sha256"] = canonical_sha256({k: v for k, v in payload.items() if k != "content"})
    return payload


# ==================== TOOL 3: crystal_patch ====================

def tool_crystal_patch(args: dict[str, Any]) -> dict[str, Any]:
    name = args.get("name")
    slot_raw = args.get("slot")
    content = args.get("content")
    mode = args.get("mode", "append")
    expected_sha = args.get("expected_sha256")

    if not isinstance(name, str):
        raise McpToolError("ERR_INVALID_ARGS", "`name` must be a string")
    if not isinstance(content, str) or not content.strip():
        raise McpToolError("ERR_INVALID_ARGS", "`content` must be a non-empty string")
    if mode not in ("append", "replace"):
        raise McpToolError("ERR_INVALID_ARGS", "`mode` must be 'append' or 'replace'")
    if "\r" in content:
        raise McpToolError("ERR_CRLF_FORBIDDEN", "Patch content must use LF-only line endings")
    if contains_home_literal(content):
        raise McpToolError("ERR_HOME_PATH_LEAK", "Patch content must not contain unix home path literals")

    if isinstance(slot_raw, int) and 1 <= slot_raw <= 5:
        slot_num = slot_raw
    elif isinstance(slot_raw, str):
        m_slot = _SLOT_ARG_RE.fullmatch(slot_raw.strip())
        if not m_slot:
            raise McpToolError("ERR_INVALID_SLOT", "`slot` must identify Slot 1..5 (e.g. 1, 'Slot 1', '## Slot 1')")
        slot_num = int(m_slot.group(1))
    else:
        raise McpToolError("ERR_INVALID_SLOT", "`slot` must be int 1..5 or 'Slot 1'..'Slot 5'")

    cpath = _resolve_crystal_path(name)
    pre_raw = read_regular_file_nofollow(cpath, max_bytes=MAX_CRYSTAL_BYTES * 2)
    pre_sha = sha256_bytes(pre_raw)
    if expected_sha is not None:
        if not isinstance(expected_sha, str) or expected_sha.strip() != pre_sha:
            raise McpToolError(
                "ERR_STALE_READ_TOKEN",
                f"Crystal modified since read (expected {expected_sha!r}, actual {pre_sha})",
                {"actual_sha256": pre_sha},
            )

    pre_text = pre_raw.decode("utf-8")
    pre_formulas = _extract_substantive_formulas(pre_text)
    pre_fcount = len(pre_formulas)

    matches = list(_SLOT_HEADER_RE.finditer(pre_text))
    target_idx = None
    for idx, m in enumerate(matches):
        if int(m.group(1)) == slot_num:
            target_idx = idx
            break
    if target_idx is None:
        raise McpToolError("ERR_SLOT_MISSING", f"Heading `## Slot {slot_num}` not found in {cpath.name}")

    m_target = matches[target_idx]
    body_start = m_target.end()
    section_end = matches[target_idx + 1].start() if target_idx + 1 < len(matches) else len(pre_text)
    old_slot_body = pre_text[body_start:section_end]
    old_slot_formulas = len(_extract_substantive_formulas(old_slot_body))

    clean_patch = content.strip("\n")
    if mode == "append":
        existing_body = old_slot_body.rstrip("\n")
        if existing_body:
            new_slot_body = existing_body + "\n" + clean_patch + "\n\n"
        else:
            new_slot_body = "\n" + clean_patch + "\n\n"
    else:
        new_slot_body = "\n" + clean_patch + "\n\n"

    candidate_text = pre_text[:body_start] + new_slot_body + pre_text[section_end:]
    if not candidate_text.endswith("\n"):
        candidate_text += "\n"

    # Pre-commit formula-survival & schema verification gate (refuse destructive label-only wipes!)
    ok, errors, post_fcount = _validate_crystal_text(candidate_text)
    new_slot_formulas = len(_extract_substantive_formulas(new_slot_body))

    if mode == "append" and post_fcount < pre_fcount:
        errors.append(f"formula regression on append: {post_fcount} < {pre_fcount}")
    if mode == "replace":
        if old_slot_formulas > 0 and new_slot_formulas == 0:
            errors.append(
                f"destructive label-only wipe blocked: Slot {slot_num} had {old_slot_formulas} formulas, replacement has 0"
            )
        if pre_fcount >= MIN_CRYSTAL_FORMULAS and post_fcount < max(MIN_CRYSTAL_FORMULAS, int(math.ceil(pre_fcount * 0.8))):
            errors.append(
                f"destructive formula loss blocked: total formulas dropped from {pre_fcount} to {post_fcount}"
            )

    if errors:
        raise McpToolError(
            "ERR_FORMULA_WIPE_BLOCKED",
            "; ".join(errors),
            {
                "pre_formula_count": pre_fcount,
                "post_formula_count": post_fcount,
                "old_slot_formulas": old_slot_formulas,
                "new_slot_formulas": new_slot_formulas,
            },
        )

    post_raw = candidate_text.encode("utf-8")
    post_sha = sha256_bytes(post_raw)

    # Atomic replace in same directory
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(cpath.parent),
            prefix=f".{cpath.name}.tmp.",
            delete=False,
        ) as tf:
            tmp_path = Path(tf.name)
            tf.write(post_raw)
            tf.flush()
            os.fsync(tf.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, cpath)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    payload: dict[str, Any] = {
        "ok": True,
        "name": validate_crystal_name(name),
        "file": cpath.name,
        "slot": slot_num,
        "mode": mode,
        "pre_sha256": pre_sha,
        "post_sha256": post_sha,
        "pre_formula_count": pre_fcount,
        "post_formula_count": post_fcount,
        "bytes": len(post_raw),
    }
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== TOOL 4: lean_verify ====================

def _find_lake_root(start: Path, boundary: Path) -> Path | None:
    cur = start if start.is_dir() else start.parent
    b_res = boundary.resolve()
    while True:
        if (cur / "lakefile.toml").is_file() or (cur / "lakefile.lean").is_file():
            return cur
        if cur.resolve() == b_res or cur.parent == cur:
            return None
        cur = cur.parent


def _collect_lean_files(target: Path, max_files: int = 128) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    for root, dirs, names in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in (".lake", ".git", "build", "__pycache__"))
        for nm in sorted(names):
            if nm.endswith(".lean"):
                p = Path(root) / nm
                if not p.is_symlink():
                    files.append(p)
                    if len(files) >= max_files:
                        return files
    return files


def tool_lean_verify(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = args.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise McpToolError("ERR_INVALID_ARGS", "`path` must be a non-empty string")
    fresh = bool(args.get("fresh", True))
    timeout_s = args.get("timeout_s", 120)
    if type(timeout_s) is not int or timeout_s < 5 or timeout_s > 300:
        raise McpToolError("ERR_INVALID_ARGS", "`timeout_s` must be an integer in [5, 300]")

    roots = allowed_workspace_roots()
    target = resolve_confined_path(raw_path, roots)
    if target.is_file() and target.suffix != ".lean":
        raise McpToolError("ERR_INVALID_TARGET", "File target for lean_verify must end in `.lean`")

    t0 = time.perf_counter()
    lean_files = _collect_lean_files(target)
    if not lean_files:
        raise McpToolError("ERR_NO_LEAN_FILES", f"No .lean files found under {sanitize_error_path(str(target))}")

    total_theorems = 0
    total_sorries = 0
    all_axioms: set[str] = set()
    all_forbidden: set[str] = set()
    sorry_locs: list[str] = []
    for lf in lean_files:
        src = read_regular_file_nofollow(lf, max_bytes=2 * 1024 * 1024).decode("utf-8", errors="replace")
        scan = scan_lean_source(src)
        total_theorems += int(scan["theorem_count"])
        total_sorries += int(scan["sorry_count"])
        for ax in scan["axioms"]:
            all_axioms.add(ax)
        for fb in scan["forbidden_constructs"]:
            all_forbidden.add(fb)
        for ln in scan["sorry_lines"]:
            sorry_locs.append(f"{lf.name}:{ln}")

    guard_script = SCRIPTS_DIR / "host_resource_guard.py"
    lake_bin = shutil.which("lake") or str(Path.home() / ".local" / "bin" / "lake")
    lean_bin = shutil.which("lean") or str(Path.home() / ".local" / "bin" / "lean")
    leanchecker_bin = str(Path.home() / ".local" / "bin" / "leanchecker")
    if not os.path.isfile(leanchecker_bin):
        leanchecker_bin = shutil.which("leanchecker") or ""

    # Determine Lake root if inside a Lake project
    matched_root = next((r for r in roots if str(target.resolve()).startswith(str(r.resolve()))), target.parent)
    lake_root = _find_lake_root(target, matched_root)

    if target.is_dir() and lake_root is not None:
        cmd_core = [lake_bin, "build"]
        run_cwd = lake_root
        mode = "lake_build"
    elif target.is_file() and lake_root is not None:
        cmd_core = [lake_bin, "env", lean_bin, str(target)]
        run_cwd = lake_root
        mode = "lake_env_lean"
    elif target.is_file():
        cmd_core = [lean_bin, str(target)]
        run_cwd = target.parent
        mode = "standalone_lean"
    else:
        raise McpToolError("ERR_NO_LAKEFILE", "Directory target has no lakefile.toml or lakefile.lean")

    pool_gated = False
    if guard_script.is_file():
        full_cmd = [
            sys.executable,
            "-I",
            "-B",
            str(guard_script),
            "--pool",
            "lean",
            "--wait-seconds",
            "15",
            "--exec",
            "--",
            *cmd_core,
        ]
        pool_gated = True
    else:
        full_cmd = cmd_core

    env = os.environ.copy()
    env.pop("LEAN_PATH", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    try:
        cp = subprocess.run(
            full_cmd,
            cwd=str(run_cwd),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
        )
        rc = cp.returncode
        stdout_tail = (cp.stdout or "")[-2000:]
        stderr_tail = (cp.stderr or "")[-2000:]
    except subprocess.TimeoutExpired:
        rc = 124
        stdout_tail = ""
        stderr_tail = f"lean_verify timed out after {timeout_s}s"
    except OSError as exc:
        raise McpToolError("ERR_LEAN_EXEC", f"Failed to execute Lean toolchain: {exc}") from exc

    fresh_checked = False
    fresh_rc: int | None = None
    fresh_tail = ""
    if rc == 0 and fresh and lake_root is not None and leanchecker_bin:
        checker_core = [lake_bin, "env", leanchecker_bin, "--fresh"]
        checker_cmd = (
            [sys.executable, "-I", "-B", str(guard_script), "--pool", "lean", "--wait-seconds", "15", "--exec", "--", *checker_core]
            if guard_script.is_file()
            else checker_core
        )
        rem_timeout = max(10, int(timeout_s - (time.perf_counter() - t0)))
        try:
            cp2 = subprocess.run(
                checker_cmd,
                cwd=str(lake_root),
                capture_output=True,
                text=True,
                timeout=rem_timeout,
                env=env,
            )
            fresh_checked = True
            fresh_rc = cp2.returncode
            fresh_tail = ((cp2.stdout or "") + "\n" + (cp2.stderr or "")).strip()[-1000:]
            if fresh_rc != 0:
                rc = fresh_rc
        except subprocess.TimeoutExpired:
            fresh_checked = True
            fresh_rc = 124
            rc = 124
            fresh_tail = "leanchecker --fresh timed out"

    elapsed_s = round(time.perf_counter() - t0, 3)
    ok = (rc == 0) and (total_sorries == 0) and (len(all_axioms) == 0) and (len(all_forbidden) == 0)
    payload: dict[str, Any] = {
        "ok": ok,
        "rc": rc,
        "mode": mode,
        "path": sanitize_error_path(str(target)),
        "files_scanned": len(lean_files),
        "theorem_count": total_theorems,
        "sorry_count": total_sorries,
        "sorry_locs": sorry_locs[:20],
        "axioms": sorted(all_axioms),
        "forbidden_constructs": sorted(all_forbidden),
        "fresh_checked": fresh_checked,
        "fresh_rc": fresh_rc,
        "pool_gated": pool_gated,
        "elapsed_s": elapsed_s,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }
    if fresh_tail:
        payload["fresh_tail"] = fresh_tail
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== TOOL 5: ext_peer_ask ====================

def tool_ext_peer_ask(args: dict[str, Any]) -> dict[str, Any]:
    family = args.get("family")
    prompt = args.get("prompt")
    read_only = bool(args.get("read_only", True))
    timeout_s = args.get("timeout_s", 300)
    model = args.get("model")
    scope = args.get("scope")
    dry_run = bool(args.get("dry_run", False))

    if not isinstance(family, str) or family.strip().lower() not in _ALLOWED_EXT_FAMILIES:
        raise McpToolError(
            "ERR_INVALID_FAMILY",
            f"`family` must be one of {sorted(_ALLOWED_EXT_FAMILIES)}",
        )
    fam = family.strip().lower()
    if not isinstance(prompt, str) or not prompt.strip():
        raise McpToolError("ERR_INVALID_ARGS", "`prompt` must be a non-empty string")
    if len(prompt) > 65536:
        raise McpToolError("ERR_INVALID_ARGS", "`prompt` exceeds 64 KiB cap")
    if type(timeout_s) is not int or timeout_s < 10 or timeout_s > 600:
        raise McpToolError("ERR_INVALID_ARGS", "`timeout_s` must be an integer in [10, 600]")
    if model is not None and not isinstance(model, str):
        raise McpToolError("ERR_INVALID_ARGS", "`model` must be a string if provided")
    if scope is not None and not isinstance(scope, str):
        raise McpToolError("ERR_INVALID_ARGS", "`scope` must be a string if provided")

    # HARD-CODED H4 (0-Claude on ML/RL/quant/inference/HALO/Meta/arch/WSP/MCP) GATE
    h4_reason = check_h4_forbidden(fam, prompt, model=model, scope=scope)
    if h4_reason is not None:
        raise McpToolError("ERR_H4_CLAUDE_FORBIDDEN", h4_reason, {"family": fam, "model": model, "scope": scope})

    runner = SCRIPTS_DIR / "ext_worker_run.py"
    if not runner.is_file():
        raise McpToolError("ERR_RUNNER_MISSING", "scripts/ext_worker_run.py not found")

    cache_dir = Path.home() / ".cache" / "aletheia-mcp" / "ext_runs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(cache_dir, 0o700)
    except OSError:
        pass

    run_id = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}_{secrets.token_hex(4)}"
    prompt_file = cache_dir / f"prompt_{run_id}.md"
    log_file = cache_dir / f"log_{run_id}.log"
    receipt_file = cache_dir / f"receipt_{run_id}.md"
    prompt_file.write_text(prompt, encoding="utf-8")

    cmd = [
        sys.executable,
        "-I",
        "-B",
        str(runner),
        "--cli",
        fam,
        "--prompt",
        str(prompt_file),
        "--log",
        str(log_file),
        "--receipt",
        str(receipt_file),
        "--cwd",
        str(expedition_dir()),
        "--timeout",
        str(timeout_s),
        "--pool-wait",
        "15",
    ]
    if read_only:
        cmd.append("--read-only")
    if model:
        cmd.extend(["--model", model.strip()])
    if scope:
        cmd.extend(["--scope", scope.strip()])
    if dry_run:
        cmd.append("--dry-run")

    t0 = time.perf_counter()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        cp = subprocess.run(
            cmd,
            cwd=str(expedition_dir()),
            capture_output=True,
            text=True,
            timeout=timeout_s + 20,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise McpToolError("ERR_EXT_TIMEOUT", f"ext_peer_ask ({fam}) exceeded {timeout_s}s")

    elapsed_s = round(time.perf_counter() - t0, 3)
    receipt_text = ""
    if receipt_file.is_file():
        receipt_text = receipt_file.read_text(encoding="utf-8", errors="replace")[:8000]

    payload: dict[str, Any] = {
        "ok": cp.returncode == 0,
        "rc": cp.returncode,
        "family": fam,
        "model": model,
        "scope": scope,
        "read_only": read_only,
        "dry_run": dry_run,
        "h4_checked": True,
        "pool": "ext-cli:3",
        "elapsed_s": elapsed_s,
        "stdout": (cp.stdout or "")[-3000:],
        "stderr": (cp.stderr or "")[-1500:],
        "receipt_text": receipt_text,
    }
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== TOOL 6: swarm_health_snapshot ====================

def _read_host_metrics() -> dict[str, Any]:
    meminfo: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].endswith(":") and parts[1].isdigit():
                meminfo[parts[0][:-1]] = int(parts[1])
    except OSError:
        pass
    load1 = load5 = load15 = None
    try:
        lparts = Path("/proc/loadavg").read_text(encoding="utf-8").split()
        load1, load5, load15 = float(lparts[0]), float(lparts[1]), float(lparts[2])
    except (OSError, ValueError, IndexError):
        pass
    return {
        "mem_total_gib": round(meminfo.get("MemTotal", 0) / (1024 * 1024), 3),
        "mem_available_gib": round(meminfo.get("MemAvailable", 0) / (1024 * 1024), 3),
        "swap_free_gib": round(meminfo.get("SwapFree", 0) / (1024 * 1024), 3),
        "loadavg": {"1m": load1, "5m": load5, "15m": load15},
    }


def _derive_member_state(meta: dict[str, Any]) -> str:
    explicit = meta.get("state")
    if isinstance(explicit, str) and explicit and explicit != "unknown":
        return explicit
    if meta.get("killed") is True:
        return "killed"
    phase = str(meta.get("phase") or "").upper()
    desired = str(meta.get("desired_state") or "").upper()
    wake = str(meta.get("wake_mode") or "").lower()
    if phase == "KILLED" or desired == "KILLED":
        return "killed"
    if phase in ("STOPPED", "IDLE") or desired == "STOPPED":
        return "stopped"
    if phase == "RUNNING" or desired == "RUNNING":
        if wake == "working":
            return "working"
        if wake in ("mentions", "all", "waiting", "parked"):
            return "waiting"
    return "unknown"


def _read_board_tail_posts(
    board_path: Path, target_names: set[str], max_tail_bytes: int = 1_048_576
) -> tuple[int | None, dict[str, int]]:
    head_seq: int | None = None
    last_posts: dict[str, int] = {}
    if not board_path.is_file() or board_path.is_symlink():
        return head_seq, last_posts
    try:
        fd = os.open(board_path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return head_seq, last_posts
    try:
        with os.fdopen(fd, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            start = max(0, size - max_tail_bytes)
            handle.seek(start)
            raw = handle.read(max_tail_bytes)
    except OSError:
        return head_seq, last_posts
    lines = raw.decode("utf-8", errors="replace").splitlines()
    if start > 0 and lines:
        lines = lines[1:]
    for line in reversed(lines):
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        seq = obj.get("seq")
        if type(seq) is not int:
            continue
        if head_seq is None:
            head_seq = seq
        agent = obj.get("agent")
        if isinstance(agent, str) and agent in target_names and agent not in last_posts:
            last_posts[agent] = seq
            if len(last_posts) >= len(target_names):
                break
    return head_seq, last_posts


def _read_active_swarm_roster(brain_root: Path | None = None) -> dict[str, Any]:
    root = brain_root if brain_root is not None else (Path.home() / ".gemini" / "antigravity-cli" / "brain")
    candidates: list[tuple[float, Path]] = []
    if root.is_dir():
        for entry in root.iterdir():
            mfile = entry / ".system_generated" / "swarm" / "members.json"
            if mfile.is_file() and not mfile.is_symlink():
                try:
                    candidates.append((mfile.stat().st_mtime, mfile))
                except OSError:
                    continue
    if not candidates:
        return {"found": False, "live_count": 0, "live_members": []}
    candidates.sort(key=lambda x: x[0], reverse=True)
    newest = candidates[0][1]
    try:
        raw = json.loads(newest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"found": True, "error": str(exc), "live_count": 0, "live_members": []}

    title = raw.get("title", "") if isinstance(raw, dict) else ""
    members_obj = raw.get("members", {}) if isinstance(raw, dict) else raw
    live: list[dict[str, Any]] = []
    total_recorded = 0
    raw_entries: list[tuple[str, dict[str, Any]]] = []
    if isinstance(members_obj, dict):
        total_recorded = len(members_obj)
        for name, meta in members_obj.items():
            if isinstance(meta, dict):
                raw_entries.append((str(meta.get("name", name)), meta))
    elif isinstance(members_obj, list):
        total_recorded = len(members_obj)
        for meta in members_obj:
            if isinstance(meta, dict):
                raw_entries.append((str(meta.get("name", "")), meta))

    for member_name, meta in raw_entries:
        state = _derive_member_state(meta)
        if state == "killed":
            continue
        live.append(
            {
                "name": member_name,
                "role": meta.get("role", "worker"),
                "state": state,
                "model": meta.get("model") or meta.get("applied_model") or meta.get("desired_model") or "",
                "last_read_seq": meta.get("last_read_seq"),
                "last_post_seq": meta.get("last_post_seq"),
            }
        )

    target_names = {str(m["name"]) for m in live if m.get("name")}
    board_head_seq, board_posts = _read_board_tail_posts(newest.parent / "board.jsonl", target_names)
    for m in live:
        if m.get("last_post_seq") is None and m["name"] in board_posts:
            m["last_post_seq"] = board_posts[m["name"]]

    live.sort(key=lambda x: str(x.get("name", "")))
    return {
        "found": True,
        "swarm_title": title,
        "board_head_seq": board_head_seq,
        "total_recorded_including_killed": total_recorded,
        "live_count": len(live),
        "working_count": sum(1 for m in live if m["state"] == "working"),
        "waiting_count": sum(1 for m in live if m["state"] == "waiting"),
        "stopped_count": sum(1 for m in live if m["state"] == "stopped"),
        "live_members": live,
    }


def tool_swarm_health_snapshot(args: dict[str, Any]) -> dict[str, Any]:
    check_modal = bool(args.get("check_modal", False))
    modal_profile = args.get("modal_profile", "ahraz-arifuddin")
    if not isinstance(modal_profile, str):
        raise McpToolError("ERR_INVALID_ARGS", "`modal_profile` must be a string")

    # ALWAYS enforce zero-tolerance mlabs block (even if check_modal=False)
    modal_err = check_modal_profile_allowed(modal_profile)
    if modal_err is not None:
        raise McpToolError("ERR_MLABS_FORBIDDEN", modal_err, {"modal_profile": modal_profile})

    t0 = time.perf_counter()
    host = _read_host_metrics()
    poolboy: dict[str, Any] = {"available": False}
    guard_script = SCRIPTS_DIR / "host_resource_guard.py"
    if guard_script.is_file():
        try:
            cp = subprocess.run(
                [sys.executable, "-I", "-B", str(guard_script), "--status", "--json"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if cp.returncode == 0 and cp.stdout.strip():
                raw_pb = json.loads(cp.stdout)
                # Strip lock_path home literals for clean telemetry
                pools_clean: dict[str, Any] = {}
                for pname, pinfo in (raw_pb.get("pools") or {}).items():
                    pools_clean[pname] = {
                        "occupied_slots": pinfo.get("occupied_slots", 0),
                        "free_slots": pinfo.get("free_slots", 0),
                        "max_slots": pinfo.get("max_slots", 0),
                    }
                poolboy = {
                    "available": True,
                    "backpressure": raw_pb.get("backpressure"),
                    "psi_memory_some_avg10": raw_pb.get("psi_memory_some_avg10"),
                    "pools": pools_clean,
                }
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            poolboy = {"available": True, "error": str(exc)}

    roster = _read_active_swarm_roster()

    modal_status: dict[str, Any] = {"checked": False, "profile": "ahraz-arifuddin"}
    if check_modal:
        modal_bin = shutil.which("modal") or str(Path.home() / ".local" / "bin" / "modal")
        if os.path.isfile(modal_bin):
            try:
                cp_m = subprocess.run(
                    [modal_bin, "--profile", "ahraz-arifuddin", "app", "list"],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                modal_status = {
                    "checked": True,
                    "profile": "ahraz-arifuddin",
                    "rc": cp_m.returncode,
                    "output_tail": (cp_m.stdout or "")[-2000:],
                    "stderr_tail": (cp_m.stderr or "")[-500:],
                }
            except (OSError, subprocess.TimeoutExpired) as exc:
                modal_status = {"checked": True, "profile": "ahraz-arifuddin", "error": str(exc)}
        else:
            modal_status = {"checked": False, "profile": "ahraz-arifuddin", "error": "modal CLI not found"}

    payload: dict[str, Any] = {
        "ok": True,
        "host": host,
        "poolboy": poolboy,
        "swarm": roster,
        "modal": modal_status,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== TOOL 7: pi_ledger_query ====================

def _parse_pi_ledger(ledger_path: Path) -> list[dict[str, Any]]:
    raw = read_regular_file_nofollow(ledger_path, max_bytes=2 * 1024 * 1024)
    text = raw.decode("utf-8", errors="replace")
    rows: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if not s.startswith("|") or s.startswith("| ---"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 4:
            continue
        id_cell = cells[0]
        m_id = re.search(r"\b((?:LPI|HWI)-[0-9]+(?:\.[0-9]+)?)\b", id_cell)
        if not m_id:
            continue
        item_id = m_id.group(1)
        status_cell = cells[-1]
        combined_upper = (id_cell + " " + status_cell).upper()
        is_gap = any(marker in combined_upper for marker in _OPEN_GAP_MARKERS)
        rows.append(
            {
                "id": item_id,
                "line": lineno,
                "title": cells[1][:260],
                "formula_core": cells[2][:260] if len(cells) > 2 else "",
                "status": status_cell[:120],
                "is_open_gap": is_gap,
            }
        )
    return rows


def _read_pi_inbox(inbox_path: Path, limit: int) -> list[dict[str, Any]]:
    if not inbox_path.is_file() or inbox_path.is_symlink():
        return []
    raw = read_regular_file_nofollow(inbox_path, max_bytes=1 * 1024 * 1024)
    entries: list[dict[str, Any]] = []
    for lineno, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), start=1):
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                obj["_line"] = lineno
                entries.append(obj)
        except json.JSONDecodeError:
            continue
    return entries[:limit]


def tool_pi_ledger_query(args: dict[str, Any]) -> dict[str, Any]:
    action = args.get("action", "list")
    if action not in ("list", "open_gaps", "inbox"):
        raise McpToolError("ERR_INVALID_ARGS", "`action` must be 'list', 'open_gaps', or 'inbox'")
    limit = args.get("limit", 20)
    if type(limit) is not int or limit < 1 or limit > 100:
        raise McpToolError("ERR_INVALID_ARGS", "`limit` must be an integer in [1, 100]")
    query = args.get("query")
    if query is not None and not isinstance(query, str):
        raise McpToolError("ERR_INVALID_ARGS", "`query` must be a string if provided")
    q_low = query.strip().lower() if isinstance(query, str) and query.strip() else None

    exp = expedition_dir()
    ledger_path = exp / "cartography" / "PI_IDEAS_LEDGER.md"
    inbox_path = exp / "cartography" / "PI_INBOX.jsonl"

    ledger_rows = _parse_pi_ledger(ledger_path)
    inbox_rows = _read_pi_inbox(inbox_path, limit=100)

    if action == "inbox":
        filtered_inbox = [
            e for e in inbox_rows
            if not q_low or q_low in json.dumps(e, ensure_ascii=False).lower()
        ]
        payload: dict[str, Any] = {
            "ok": True,
            "action": action,
            "total_inbox": len(inbox_rows),
            "returned": len(filtered_inbox[:limit]),
            "inbox_entries": filtered_inbox[:limit],
        }
    else:
        rows = [r for r in ledger_rows if (action != "open_gaps" or r["is_open_gap"])]
        if q_low:
            rows = [
                r for r in rows
                if q_low in (r["id"] + " " + r["title"] + " " + r["formula_core"] + " " + r["status"]).lower()
            ]
        payload = {
            "ok": True,
            "action": action,
            "total_ledger_rows": len(ledger_rows),
            "total_open_gaps": sum(1 for r in ledger_rows if r["is_open_gap"]),
            "total_inbox": len(inbox_rows),
            "returned": len(rows[:limit]),
            "entries": rows[:limit],
            "inbox_preview": [
                {"id": e.get("id"), "status": e.get("status"), "summary": str(e.get("pi_clause_summary", e.get("text", "")))[:180]}
                for e in inbox_rows[:5]
            ],
        }
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== TOOL 8: audit_gate ====================

def tool_audit_gate(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = args.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise McpToolError("ERR_INVALID_ARGS", "`path` must be a non-empty string")
    safety_scan = bool(args.get("safety_scan", True))
    lean_audit = bool(args.get("lean_audit", False))
    timeout_s = args.get("timeout_s", 60)
    if type(timeout_s) is not int or timeout_s < 5 or timeout_s > 180:
        raise McpToolError("ERR_INVALID_ARGS", "`timeout_s` must be an integer in [5, 180]")

    target = resolve_confined_path(raw_path, allowed_workspace_roots())
    aletheia_bin = str(Path.home() / ".local" / "bin" / "aletheia")
    if not os.path.isfile(aletheia_bin):
        aletheia_bin = shutil.which("aletheia") or ""
    if not aletheia_bin:
        raise McpToolError("ERR_ALETHEIA_BIN_MISSING", "`aletheia` CLI binary not found")

    cmd = [aletheia_bin, "audit-check", str(target), "--json"]
    if safety_scan:
        cmd.append("--safety-scan")
    if lean_audit:
        cmd.append("--lean-audit")

    t0 = time.perf_counter()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        cp = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise McpToolError("ERR_AUDIT_TIMEOUT", f"aletheia audit-check timed out after {timeout_s}s")

    elapsed_s = round(time.perf_counter() - t0, 3)
    verdict: Any
    raw_out = (cp.stdout or "").strip()
    try:
        verdict = json.loads(raw_out) if raw_out else {}
    except json.JSONDecodeError:
        verdict = {"raw_stdout": raw_out[-2500:]}

    payload: dict[str, Any] = {
        "ok": cp.returncode == 0,
        "rc": cp.returncode,
        "path": sanitize_error_path(str(target)),
        "safety_scan": safety_scan,
        "lean_audit": lean_audit,
        "elapsed_s": elapsed_s,
        "verdict": verdict,
        "stderr_tail": (cp.stderr or "")[-1000:],
    }
    payload["receipt_sha256"] = canonical_sha256(payload)
    return payload


# ==================== RESOURCES (5 READ-ONLY URIS) ====================

RESOURCE_MAP: dict[str, tuple[str, str, str]] = {
    "aletheia://crystals/coordinator": (
        "Coordinator Mind Crystal",
        "Hot-Cache 5-slot executive & scientific Mind Crystal for @coordinator.",
        "cartography/crystals/coordinator_crystal.md",
    ),
    "aletheia://crystals/kaizen-core": (
        "Kaizen-Core Mind Crystal",
        "Hot-Cache 5-slot deep synthesis Mind Crystal for @kaizen-core.",
        "cartography/crystals/kaizen-core.md",
    ),
    "aletheia://ledgers/pi-ideas": (
        "PI Ideas & Living Horizon Ledger",
        "Canonical LPI-* & HWI-* PI ideas audit and active horizon ledger.",
        "cartography/PI_IDEAS_LEDGER.md",
    ),
    "aletheia://ledgers/credits": (
        "Compute & API Credits Ledger",
        "Verified compute/API budget ledger (zero-spend default, Modal ahraz-arifuddin only).",
        "cartography/COMPUTE_CREDITS.md",
    ),
    "aletheia://ledgers/recovery-map": (
        "Recovery & Convergence Map",
        "Rescued proofs, cross-track convergences, and stranded PR recovery map.",
        "cartography/RECOVERY_AND_CONVERGENCE_MAP.md",
    ),
}


def list_resources_catalog() -> list[dict[str, Any]]:
    return [
        {
            "uri": uri,
            "name": name,
            "description": desc,
            "mimeType": "text/markdown",
        }
        for uri, (name, desc, _rel) in RESOURCE_MAP.items()
    ]


def read_resource_uri(uri: str) -> dict[str, Any]:
    if uri not in RESOURCE_MAP:
        raise KeyError(f"Unknown resource URI: {uri!r}")
    _name, _desc, rel = RESOURCE_MAP[uri]
    exp = expedition_dir()
    target = resolve_confined_path(str(exp / rel), [exp])
    raw = read_regular_file_nofollow(target, max_bytes=2 * 1024 * 1024)
    text = raw.decode("utf-8", errors="replace")
    return {
        "uri": uri,
        "mimeType": "text/markdown",
        "text": text,
    }


TOOL_DISPATCH = {
    "aletheia_interpose": tool_aletheia_interpose,
    "crystal_read": tool_crystal_read,
    "crystal_patch": tool_crystal_patch,
    "lean_verify": tool_lean_verify,
    "ext_peer_ask": tool_ext_peer_ask,
    "swarm_health_snapshot": tool_swarm_health_snapshot,
    "pi_ledger_query": tool_pi_ledger_query,
    "audit_gate": tool_audit_gate,
}
