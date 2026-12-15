#!/usr/bin/env python3
"""Bounded 1-command post-compaction re-anchor receipt (<=22 lines, <=160 cols, <3,200 B; stdlib only).

    python3 -I -B $HOME/.gemini/config/plugins/aletheia-research/scripts/reanchor_receipt.py [--expedition DIR] [--conv-id ID] [--no-net]

Reports ledger SHA-256 prefixes, `rules/AGENTS.md` byte headroom, Host Guard status
(`MemAvailable`, `nvidia-smi`, `heavy_model_loader.lock`), `aletheia diagnose` status
with 1-line root-cause snippets for flagged `CS-*` codes, live swarm roster/head,
active repo pulse + open PR counts, compute-credit runway with <=7d expiry alarm,
display, `gh` account, and coordinator hygiene budget. Degrades cleanly to `n/a`.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as _dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 22
MAX_BYTES = 3199
COLS = 160
AGENTS_CAP = 24_000
LEDGERS = (
    "cartography/frontier_portals.md",
    "cartography/EXPERIMENTATION_QUEUE.md",
    "verification/AUDIT_LOG.md",
    "cartography/KAIZEN_CHANGELOG.md",
)
REPOS = (
    ("wc-opti", ("wc-opti",), "Foundation-0", "wc-opti"),
    ("wc-spec", ("wc-spec",), "Foundation-0", "wc-spec"),
    ("wc-showcase", ("wc-showcase",), "Foundation-0", "wc-showcase"),
    ("aletheia-corpus", ("expedition/publish/aletheia-corpus", "aletheia-corpus"), "Foundation-0", "aletheia-corpus"),
    ("transverse-interp", ("transverse-interp",), "Moissanite-Labs", "transverse-interp"),
)
_DATE_RE = re.compile(r"(?<!\d)(20\d{2}-\d{2}-\d{2})(?!\d)")


def _run(argv: list[str], timeout: float, env: dict[str, str] | None = None, cwd: str | None = None) -> str:
    try:
        cp = subprocess.run(argv, capture_output=True, timeout=timeout, env=env, cwd=cwd, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (cp.stdout or b"").decode("utf-8", "replace") + (cp.stderr or b"").decode("utf-8", "replace")


def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def _read_bounded_nofollow(path: Path, max_bytes: int = 1_048_576, *, from_tail: bool = False) -> bytes | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        with os.fdopen(fd, "rb") as handle:
            if from_tail:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                handle.seek(max(0, size - max_bytes))
            return handle.read(max_bytes)
    except OSError:
        return None


def _sha10(path: Path) -> str:
    try:
        h = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:10]
    except OSError:
        return "n/a"


def ledgers(exp: Path) -> str:
    return "ledgers: " + " ".join(f"{Path(rel).name.split('.')[0][:14]}={_sha10(exp / rel)}" for rel in LEDGERS)


def agents_md() -> str:
    p = PLUGIN_ROOT / "rules" / "AGENTS.md"
    try:
        n = p.stat().st_size
        return f"AGENTS.md: {n} B (headroom {AGENTS_CAP - n} B of <{AGENTS_CAP})"
    except OSError:
        return "AGENTS.md: n/a"


_MATH_SPAN_RE = re.compile(r"\$\$(.+?)\$\$|(?<!\$)\$(?!\$)([^$\n]{4,120}?)\$(?!\$)", re.DOTALL)


def crystal_anchor_line(exp: Path) -> str:
    raw = _read_bounded_nofollow(exp / "cartography" / "crystals" / "coordinator_crystal.md", 65_536)
    if not raw:
        return "crystal: n/a"
    txt = raw.decode("utf-8", "replace")
    eqs: list[str] = []
    for m in _MATH_SPAN_RE.finditer(txt):
        s = re.sub(r"\s+", " ", (m.group(1) or m.group(2) or "").strip())
        if len(s) >= 4 and ("=" in s or "\\le" in s or "\\ge" in s or "\\equiv" in s or "\\succeq" in s):
            if s not in eqs:
                eqs.append(s)
    if not eqs:
        return f"crystal: sha={_sha10(exp / 'cartography' / 'crystals' / 'coordinator_crystal.md')} eqs=0"
    preview = " ; ".join(eq[:44] for eq in eqs[:2])
    return f"crystal: eqs={len(eqs)} sha={_sha10(exp / 'cartography' / 'crystals' / 'coordinator_crystal.md')} | {preview}"[:COLS]


def pi_inbox_line(exp: Path) -> str:
    raw = _read_bounded_nofollow(exp / "cartography" / "PI_INBOX.jsonl", 65_536)
    if not raw:
        return "pi_inbox: 0 B (empty/n/a)"
    open_items: list[str] = []
    total = 0
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        total += 1
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("status") in ("open", "active"):
            tid = str(obj.get("id", "?"))
            txt = str(obj.get("text") or obj.get("pi_clause_summary") or "")
            txt = re.sub(r"^\[[A-Z]+\]\s*", "", txt)[:36].strip()
            open_items.append(f"{tid}:{txt}")
    top = " ; ".join(open_items[:2]) if open_items else "none"
    return f"pi_inbox: open={len(open_items)}/{total} | {top}"[:COLS]


def mem() -> str:
    try:
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    kib = int(line.split()[1])
                    return f"MemAvailable={kib / 1048576:.1f} GiB"
    except (OSError, ValueError, IndexError):
        pass
    return "MemAvailable=n/a"


def gpu() -> str:
    out = _run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"], 2.5)
    parts = [x.strip() for x in out.strip().splitlines()[0].split(",")] if out.strip() else []
    if len(parts) == 3 and all(p.replace(".", "").isdigit() for p in parts):
        return f"gpu={parts[0]}/{parts[1]} MiB util={parts[2]}%"
    return "gpu=n/a"


def default_lock_path() -> Path:
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "aletheia-locks" / "heavy_model_loader.lock"


def _find_flock_holder(st_dev: int, st_ino: int) -> str:
    exact = f"{os.major(st_dev):02x}:{os.minor(st_dev):02x}:{st_ino}"
    ino_suffix = f":{st_ino}"
    try:
        lines = Path("/proc/locks").read_text(encoding="ascii", errors="replace").splitlines()
    except OSError:
        return "pid=?"
    fallback_pid = ""
    for line in lines:
        fields = line.split()
        if len(fields) < 6 or fields[1] != "FLOCK":
            continue
        pid, dev_ino = fields[4], fields[5]
        if dev_ino == exact:
            return _pid_label(pid)
        if not fallback_pid and dev_ino.endswith(ino_suffix):
            fallback_pid = pid
    return _pid_label(fallback_pid) if fallback_pid else "pid=?"


def _pid_label(pid: str) -> str:
    if not pid.isdigit():
        return "pid=?"
    try:
        comm = Path(f"/proc/{pid}/comm").read_text(encoding="utf-8", errors="replace").strip()[:24]
    except OSError:
        comm = ""
    return f"pid={pid}:{comm}" if comm else f"pid={pid}"


def loader_lock(lock_path: Path | None = None) -> str:
    lp = lock_path or default_lock_path()
    try:
        fd = os.open(lp, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return "lock=idle"
    except OSError:
        return "lock=n/a"
    try:
        st = os.fstat(fd)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            return "lock=idle"
        except BlockingIOError:
            return f"lock=HELD({_find_flock_holder(st.st_dev, st.st_ino)})"
        except OSError:
            return f"lock=HELD({_find_flock_holder(st.st_dev, st.st_ino)})"
    finally:
        os.close(fd)


def _compact_cs_snippet(pat: dict[str, Any]) -> str:
    cid = str(pat.get("id", "?"))
    status = str(pat.get("status", "?"))
    ev = [str(x).strip() for x in pat.get("evidence", []) if str(x).strip()]
    if not ev:
        rem = str(pat.get("remediation", "")).strip()
        return f"  {cid} {status}: {rem}"[:COLS]
    areas: list[str] = []
    for item in ev:
        head = item.split(":", 1)[0]
        if head.startswith("verification/checks/"):
            tag = "checks"
        elif head.startswith("probes/"):
            tag = "probes"
        elif head.startswith("synthesis/"):
            tag = "synth"
        elif head.startswith(("studies/", "track-")):
            tag = "active"
        elif head.startswith(("cartography/", "AUDIT_LOG")):
            tag = "ledger"
        else:
            tag = "other"
        if tag not in areas:
            areas.append(tag)
    first = ev[0]
    if ":" in first:
        f_path, f_msg = first.split(":", 1)
        short_path = Path(f_path.strip()).name
        short_msg = f_msg.strip()
    else:
        short_path, short_msg = "", first
    for old, new in (
        (" statement(s) stripped by python3 -O", " (stripped -O)"),
        (" (allows trailing-newline smuggling)", ""),
        (" divides by collision count c_j instead of global W", " -> local c_j denom"),
        ("claims zero-float while containing float threshold/eigvalsh", "zero-float+float cutoff"),
        ("hex-digest regex uses `$` instead of `\\Z`", "hex regex `$` vs `\\Z`"),
    ):
        short_msg = short_msg.replace(old, new)
    lead = f"{short_path}: {short_msg}" if short_path else short_msg
    extra = f" (+{len(ev) - 1} more)" if len(ev) > 1 else ""
    area_s = "/".join(areas[:3])
    return f"  {cid} {status} ({len(ev)} {area_s}): {lead}{extra}"[:COLS]


def diagnose_lines(exp: Path) -> list[str]:
    engine = Path(os.path.expanduser("~/Projects/expedition/publish/aletheia-s168-velocity-engine"))
    env = dict(os.environ)
    env["PYTHONPATH"] = str(engine)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    out = _run(
        ["python3", "-B", "-m", "aletheia", "diagnose", "--check-sop12", "--check-law2b", "--json", str(exp)],
        25.0,
        env=env,
        cwd=str(engine),
    )
    try:
        data = json.loads(out[out.index("{"):]) if "{" in out else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return ["diagnose: n/a"]
    patterns = [p for p in data.get("patterns", []) if isinstance(p, dict) and p.get("status") not in ("CLEAR", None)]
    flagged = [str(p.get("id", "?")) for p in patterns]
    head = (
        f"diagnose: {data.get('overall_status', '?')} health={data.get('health_score', '?')} "
        f"alerts={data.get('alert_count', '?')} warn={data.get('warning_count', '?')} flagged={','.join(flagged[:6]) or '-'}"
    )
    lines = [head]
    for pat in patterns[:6]:
        lines.append(_compact_cs_snippet(pat))
    return lines


def _resolve_swarm_dir(brain_dir: Path, conv_id: str | None) -> Path | None:
    if not brain_dir.is_dir():
        return None
    if conv_id:
        direct = brain_dir / conv_id / ".system_generated" / "swarm"
        if (direct / "members.json").is_file() or (direct / "board.jsonl").is_file():
            return direct
        try:
            with os.scandir(brain_dir) as it:
                for entry in it:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    sub = Path(entry.path) / ".system_generated" / "subagents" / f"{conv_id}.json"
                    if sub.is_file():
                        sw = Path(entry.path) / ".system_generated" / "swarm"
                        if sw.is_dir():
                            return sw
        except OSError:
            pass
    best_mtime = -1.0
    best_dir: Path | None = None
    try:
        with os.scandir(brain_dir) as it:
            for entry in it:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                sw = Path(entry.path) / ".system_generated" / "swarm"
                if not sw.is_dir():
                    continue
                m_file = sw / "members.json"
                b_file = sw / "board.jsonl"
                mt = -1.0
                for cand in (b_file, m_file, sw):
                    try:
                        st = cand.stat(follow_symlinks=False)
                        if st.st_mtime > mt:
                            mt = st.st_mtime
                    except OSError:
                        pass
                if mt > best_mtime and (m_file.is_file() or b_file.is_file()):
                    best_mtime = mt
                    best_dir = sw
    except OSError:
        return None
    return best_dir


def swarm_status(brain_dir: Path | None = None, conv_id: str | None = None) -> str:
    bdir = brain_dir or Path.home() / ".gemini" / "antigravity-cli" / "brain"
    cid = conv_id if conv_id is not None else os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip() or None
    sw = _resolve_swarm_dir(bdir, cid)
    if sw is None:
        return "swarm: n/a"
    head_seq = "?"
    b_raw = _read_bounded_nofollow(sw / "board.jsonl", 32_768, from_tail=True)
    if b_raw:
        for line in reversed(b_raw.decode("utf-8", "replace").splitlines()):
            s = line.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict) and "seq" in obj:
                    head_seq = str(obj["seq"])
                    break
            except ValueError:
                continue
    active_names: list[str] = []
    m_raw = _read_bounded_nofollow(sw / "members.json", 8_388_608)
    if m_raw:
        try:
            m_obj = json.loads(m_raw.decode("utf-8", "replace"))
            members = m_obj.get("members", {}) if isinstance(m_obj, dict) else {}
            if isinstance(members, dict):
                names = [str(k) for k, v in members.items() if isinstance(v, dict) and v.get("killed") is not True]
                names.sort(key=lambda n: (0 if n == "coordinator" else 1, n))
                active_names = names
        except ValueError:
            pass
    prefix = f"swarm: head=#{head_seq} active={len(active_names)} ["
    if not active_names:
        return prefix + "]"
    shown: list[str] = []
    budget = min(COLS, 195) - len(prefix) - 1
    used = 0
    for idx, name in enumerate(active_names):
        piece = (", " if shown else "") + name
        rem = len(active_names) - idx
        if used + len(piece) > budget or (rem > 1 and used + len(piece) + len(f", +{rem - 1}") > budget):
            shown.append(f"+{rem}")
            break
        shown.append(name)
        used += len(piece)
    return (prefix + ", ".join(shown) + "]")[:COLS]


def _local_repo_pulse(projects_dir: Path) -> list[tuple[str, str]]:
    env = _git_env()
    out: list[tuple[str, str]] = []
    for label, rels, _owner, _gh_name in REPOS:
        repo_path = next((projects_dir / r for r in rels if (projects_dir / r).is_dir()), None)
        if repo_path is None:
            out.append((label, "missing"))
            continue
        sha = _run(["git", "-C", str(repo_path), "-c", "core.fsmonitor=false", "rev-parse", "--short", "HEAD"], 1.5, env=env).strip()
        if not sha or "\n" in sha or "fatal:" in sha.lower():
            out.append((label, "n/a"))
            continue
        dirty = _run(["git", "-C", str(repo_path), "-c", "core.fsmonitor=false", "status", "--porcelain"], 1.5, env=env).strip()
        out.append((label, f"{sha}{'*' if dirty else ''}"))
    return out


def _open_pr_counts() -> dict[str, str] | None:
    fields = " ".join(
        f'r{i}: repository(owner:"{owner}",name:"{gh_name}"){{pullRequests(states:OPEN){{totalCount}}}}'
        for i, (_lbl, _rels, owner, gh_name) in enumerate(REPOS)
    )
    out = _run(["gh", "api", "graphql", "-f", f"query=query {{ {fields} }}"], 2.5)
    try:
        idx = out.index("{")
        data = json.loads(out[idx:])
    except ValueError:
        return None
    root = data.get("data") if isinstance(data, dict) else None
    if not isinstance(root, dict):
        return None
    counts: dict[str, str] = {}
    for i, (label, _rels, _owner, _gh_name) in enumerate(REPOS):
        repo_obj = root.get(f"r{i}")
        prs = repo_obj.get("pullRequests") if isinstance(repo_obj, dict) else None
        cnt = prs.get("totalCount") if isinstance(prs, dict) else None
        counts[label] = str(cnt) if type(cnt) is int else "?"
    return counts


def repo_pulse_lines(projects_dir: Path | None = None, *, no_net: bool = False) -> list[str]:
    pdir = projects_dir or Path.home() / "Projects"
    local = _local_repo_pulse(pdir)
    pr_counts = None if no_net else _open_pr_counts()
    r_line = "repos: " + " ".join(f"{k}={v}" for k, v in local)
    if no_net:
        p_line = "prs(open): skipped(--no-net)"
    elif pr_counts is None:
        p_line = "prs(open): n/a"
    else:
        p_line = "prs(open): " + " ".join(f"{lbl}={pr_counts.get(lbl, '?')}" for lbl, *_ in REPOS)
    return [r_line[:COLS], p_line[:COLS]]


_SECTION_BAL_RES = (
    re.compile(
        r"(?i)(?:updated\s+)?remaining\s+(meta|modal|brev|nvidia\s+brev|baseten|nebius|openrouter|mistral|huggingface|hugging\s+face)\s+"
        r"(?:balance|runway|credit|credits)[^$\n]{0,90}?(~?\$[0-9,]+(?:\.[0-9]+)?)"
    ),
    re.compile(
        r"(?i)(meta|modal|brev|nvidia\s+brev|baseten|nebius|openrouter|mistral|huggingface|hugging\s+face)\s+"
        r"(?:active\s+)?(?:remaining|left)[^$\n]{0,40}?(~?\$[0-9,]+(?:\.[0-9]+)?)"
    ),
)
_PROV_CANON = {
    "meta": "Meta",
    "modal": "Modal",
    "brev": "NVIDIA Brev",
    "nvidia brev": "NVIDIA Brev",
    "baseten": "Baseten",
    "nebius": "Nebius",
    "openrouter": "OpenRouter",
    "mistral": "Mistral",
    "huggingface": "Hugging Face",
    "hugging face": "Hugging Face",
}
_SHORT_PROV = {
    "OpenRouter": "OR",
    "Firecrawl": "FC",
    "HuggingFace": "HF",
    "Hugging Face": "HF",
    "NVIDIA Brev": "Brev",
    "White Circle HALO API": "WC",
    "Baseten": "B10",
}


def _compact_balance(bal: str) -> str:
    clean = bal.replace("**", "").replace("`", "").strip()
    clean = re.sub(r"\*?\([^)]*\)\*?", "", clean)
    clean = clean.replace("*", "").strip()
    clean = re.sub(r"(?i)\bremaining\b", "", clean).strip()
    clean = re.sub(r"(?i)(\$[0-9,]+(?:\.[0-9]+)?)\s+credits\b", r"\1", clean)
    clean = clean.replace(" credits", "cr").replace(" cr", "cr").replace(" key", "").replace(" TF + ", "+").replace(" AI Cloud", "")
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean.replace(" / ", "/").replace(".00", "")


def _latest_section_balances(lines: list[str]) -> dict[str, str]:
    """Scan numbered spend sections (## 6..## N) top-to-bottom so newer receipts override stale §1 rows."""
    last_updated: str | None = None
    for line in lines[:40]:
        if "last updated" in line.lower():
            m_lu = _DATE_RE.search(line)
            if m_lu:
                last_updated = m_lu.group(1)
                break
    latest: dict[str, str] = {}
    in_spend_section = False
    sec_eligible = False
    for line in lines:
        s = line.strip()
        m_sec = re.match(r"^##\s+(\d+)\.", s)
        if m_sec:
            in_spend_section = int(m_sec.group(1)) >= 6
            m_sd = _DATE_RE.search(s)
            sec_date = m_sd.group(1) if m_sd else None
            sec_eligible = in_spend_section and (last_updated is None or sec_date is None or sec_date >= last_updated)
            continue
        if not sec_eligible:
            continue
        low = s.lower()
        if "pre-refill" in low or "intentionally lapsed" in low or "superseded" in low:
            continue
        s_clean = re.sub(r"\([^)]*\)", "", s)
        for rx in _SECTION_BAL_RES:
            m = rx.search(s_clean)
            if m:
                prov = _PROV_CANON.get(m.group(1).lower().strip())
                if prov:
                    latest[prov] = _compact_balance(m.group(2))
                break
    return latest


def credits_line(exp: Path, *, today: _dt.date | None = None) -> str:
    path = exp / "cartography" / "COMPUTE_CREDITS.md"
    raw = _read_bounded_nofollow(path, 262_144)
    if raw is None:
        return "credits: n/a (COMPUTE_CREDITS.md missing)"
    ref_day = today or _dt.date.today()
    text_lines = raw.decode("utf-8", "replace").splitlines()
    latest_bal = _latest_section_balances(text_lines)
    items: list[tuple[int, str]] = []
    alarms: list[str] = []
    prio = {"Meta": 0, "Modal": 1, "Brev": 2, "B10": 3, "HF": 4, "WC": 5}
    for idx, line in enumerate(text_lines):
        s = line.strip()
        if not s.startswith("|") or s.startswith("|---") or "| Provider |" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) < 4:
            continue
        prov = cols[0].replace("**", "").replace("`", "").split("(")[0].strip()
        if prov.startswith("Tier "):
            continue
        bal = latest_bal.get(prov, _compact_balance(cols[1]))
        status = cols[2].replace("`", "").strip()
        exp_col = cols[3].replace("**", "").replace("`", "").strip()
        tag = "(pend)" if "PENDING" in status.upper() else ""
        short_prov = _SHORT_PROV.get(prov, prov)
        items.append((prio.get(short_prov, 10 + idx), f"{short_prov}={bal}{tag}"))
        m = _DATE_RE.search(exp_col)
        if m:
            try:
                exp_date = _dt.date.fromisoformat(m.group(1))
                days = (exp_date - ref_day).days
                if days <= 7:
                    alarm_prov = short_prov if len(prov) > 10 else prov
                    alarms.append(f"{alarm_prov} {bal} exp {m.group(1)} ({days}d)")
            except ValueError:
                pass
    if not items:
        return "credits: parsed 0 rows"
    items.sort(key=lambda pair: pair[0])
    alarm_part = f" | EXP<=7d: {'; '.join(alarms)}" if alarms else " | exp<=7d: none"
    prefix = "credits: "
    budget = max(0, COLS - len(prefix) - len(alarm_part))
    shown: list[str] = []
    used = 0
    for _p, it in items:
        piece = (" " if shown else "") + it
        if used + len(piece) > budget:
            break
        shown.append(it)
        used += len(piece)
    return f"{prefix}{' '.join(shown)}{alarm_part}"[:COLS]


def display() -> str:
    out = _run(["hyprctl", "monitors", "-j"], 2.0)
    try:
        mons = json.loads(out)
    except ValueError:
        return "display: n/a"
    if not isinstance(mons, list):
        return "display: n/a"
    desc = " ".join(
        f"{m.get('name', '?')}({m.get('width', '?')}x{m.get('height', '?')}{'*' if m.get('focused') else ''}{' dpms-off' if m.get('dpmsStatus') is False else ''})"
        for m in mons if isinstance(m, dict)
    )
    return f"display: {len(mons)} monitor(s) {desc}"


def gh_account() -> str:
    out = _run(["gh", "auth", "status", "--active"], 2.5)
    for line in out.splitlines():
        if "Logged in to" in line and " account " in line:
            acct = line.split(" account ", 1)[1].split()[0]
            host = line.split("Logged in to", 1)[1].split()[0]
            return f"gh: active={acct}@{host}"
    return "gh: n/a (not logged in?)"


def hygiene() -> str:
    d = Path(os.environ.get("ALETHEIA_HYGIENE_STATE_DIR", "") or os.path.expanduser("~/.cache/aletheia-hygiene"))
    best: dict | None = None
    try:
        with os.scandir(d) as it:
            entries = [e for e in it if e.name.endswith(".json") and e.is_file(follow_symlinks=False)]
    except OSError:
        return "hygiene: no state yet"
    for entry in sorted(entries, key=lambda e: e.stat(follow_symlinks=False).st_mtime, reverse=True)[:64]:
        try:
            fd = os.open(entry.path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as handle:
                st = json.loads(handle.read(1_048_576).decode("utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(st, dict) and st.get("role") == "coordinator":
            best = st
            break
    if best is None:
        return "hygiene: no coordinator state yet"
    age = int(time.time() - float(best.get("updated", 0) or 0))
    try:
        h3 = json.loads((PLUGIN_ROOT / "hooks" / "hygiene_policy.json").read_text(encoding="utf-8"))["h3_budget"]
        max_bytes = int(h3["max_turn_bytes"])
    except (OSError, ValueError, KeyError, TypeError):
        max_bytes = 24576
    return (
        f"hygiene: coord {str(best.get('sid', '?'))[:8]} turn_bytes={best.get('turn_bytes', 0)}/{max_bytes} "
        f"session={best.get('session_bytes', 0)} B blocks={best.get('blocks', 0)} age={age}s"
    )


def build(
    exp: Path,
    *,
    conv_id: str | None = None,
    brain_dir: Path | None = None,
    projects_dir: Path | None = None,
    lock_file: Path | None = None,
    no_net: bool = False,
    today: _dt.date | None = None,
) -> str:
    with ThreadPoolExecutor(max_workers=6) as pool:
        f_diag = pool.submit(diagnose_lines, exp)
        f_gpu = pool.submit(gpu)
        f_disp = pool.submit(display)
        f_gh = pool.submit(gh_account)
        f_repos = pool.submit(repo_pulse_lines, projects_dir, no_net=no_net)
        diag = f_diag.result()
        gpu_s = f_gpu.result()
        disp_s = f_disp.result()
        gh_s = f_gh.result()
        repos_s = f_repos.result()

    lines = [
        f"[reanchor] {time.strftime('%Y-%m-%dT%H:%M:%S%z')}",
        ledgers(exp),
        agents_md(),
        crystal_anchor_line(exp),
        pi_inbox_line(exp),
        f"host: {mem()} {gpu_s} {loader_lock(lock_file)}",
        *diag,
        swarm_status(brain_dir=brain_dir, conv_id=conv_id),
        *repos_s,
        credits_line(exp, today=today),
        disp_s,
        gh_s,
        hygiene(),
    ]
    out: list[str] = []
    used = 0
    for line in lines[:MAX_LINES]:
        row = line[:COLS]
        cost = len(row.encode("utf-8")) + 1
        if used + cost > MAX_BYTES:
            break
        out.append(row)
        used += cost
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Bounded post-compaction re-anchor receipt (<=22L, <=160 cols, <3200 B).")
    ap.add_argument("--expedition", default=os.path.expanduser("~/Projects/expedition"))
    ap.add_argument("--conv-id", default=None, help="Conversation ID for swarm discovery (auto-detects latest if omitted).")
    ap.add_argument("--brain-dir", default=None, help="Override Antigravity brain directory.")
    ap.add_argument("--projects-dir", default=None, help="Override Projects directory.")
    ap.add_argument("--lock-file", default=None, help="Override heavy_model_loader.lock path.")
    ap.add_argument("--no-net", action="store_true", help="Skip remote gh PR counts (keep local git pulse).")
    ap.add_argument("--today", default=None, help="Override ISO date YYYY-MM-DD for expiry checks.")
    ns = ap.parse_args()
    today_d = _dt.date.fromisoformat(ns.today) if ns.today else None
    print(
        build(
            Path(os.path.expanduser(ns.expedition)),
            conv_id=ns.conv_id,
            brain_dir=Path(os.path.expanduser(ns.brain_dir)) if ns.brain_dir else None,
            projects_dir=Path(os.path.expanduser(ns.projects_dir)) if ns.projects_dir else None,
            lock_file=Path(os.path.expanduser(ns.lock_file)) if ns.lock_file else None,
            no_net=bool(ns.no_net),
            today=today_d,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
