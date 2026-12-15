#!/usr/bin/env python3
"""PreInvocation hook: detect new compaction CHECKPOINT events in transcriptPath
and inject a one-shot Aletheia Method SOP re-anchor reminder.

Portable across machines, stdlib-only, zero bare asserts, fail-open to `{}` on
unexpected I/O issues so it can never wedge a conversation turn.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import sys
import tempfile
from pathlib import Path
from typing import Any


REMINDER_TEXT = (
    "[aletheia-research post-compaction re-anchor] Turn-1: run "
    "`python3 -I -B $HOME/.gemini/config/plugins/aletheia-research/scripts/reanchor_receipt.py`; "
    "SOP-6/8/17/20/21 (`SKILL.md` §4, `QUICK_REFERENCE.md`): "
    "(1) @coordinator: `read_board(limit<=2)`, <=40L/4KB (<=8L tables, <=20L or <=25L|cut -c1-160 reports/BRIEF_*/AUDIT-*), "
    "0 inline `hf`/search_web/`python3 -c`/`swarm status` (offload $HOME, 0 unix_home_path, strip Created At:, jq live members.json->thin-worker <=8L/1500B); "
    "(2) K-06 heavy_model_loader.lock, CS-01..31, isPrivate/PRs, SOP-8 corpus sync, SOP-21 kaizen_watermark.json; "
    "(3) @coordinator: 2-4L receipt pre-swarm_wait; workers: 0 `tool_calls=[]` (post_message <=8L/1500B [done]+swarm_wait)."
)
_HIGH_CONTEXT_TOKENS_THRESHOLD = 240_000
_WORKER_FLUSH_TOKENS_THRESHOLD = 360_000
_MAX_CRYSTAL_SLICE_BYTES = 2900
_WORKER_FLUSH_TEXT = (
    "[aletheia-worker-flush-guard] Worker context reached >=360K tokens approaching the 450K overflow ceiling (SOP-17 / K-02). "
    "STOP issuing new bulk/unbounded reads or starting additional sub-problems/PRs; flush completed derivations, exact formulae (`FINDINGS.md`), & a <=40L state card "
    "to `scratch/` (or assigned track/repo) and close via `post_message` (`<=8L` `[done]`) + `swarm_wait` immediately."
)
_CONTEXT_GUARD_TEXT = (
    "[aletheia-context-guard] Context >=240K tokens without a recent checkpoint:\n"
    "- @coordinator: keep `read_board limit=1`, <=8L/<=20L slices, & offload heavy reads/scripts (native auto-compaction re-anchors from `coordinator_crystal.md` + `PI_IDEAS_LEDGER.md`).\n"
    "- Workers: follow `profiles/<role>.md`, keep slices <=120L, flush verbatim formulae to `FINDINGS.md`, & close via `post_message` (<=8L `[done]`) + `swarm_wait` (deep R4/Lean guards: `references/R4_AST_LEAN_HYGIENE.md`)."
)


def _state_dir() -> Path:
    plugin_data = os.environ.get("PLUGIN_DATA", "").strip()
    if plugin_data:
        return Path(plugin_data)
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg_cache:
        return Path(xdg_cache) / "aletheia-research-hooks"
    return Path.home() / ".cache" / "aletheia-research-hooks"


def _state_file(conversation_id: str) -> Path:
    digest = hashlib.sha256(conversation_id.encode("utf-8")).hexdigest()[:24]
    return _state_dir() / f"compaction_state_{digest}.json"


def _load_state(path: Path) -> dict[str, int]:
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {
                "offset": 0,
                "last_checkpoint_step": -1,
                "high_ctx_warned_cp": -2,
                "coord_warned_cp": -2,
                "worker_flush_warned_cp": -2,
            }
        offset = data.get("offset", 0)
        last_cp = data.get("last_checkpoint_step", -1)
        warned_cp = data.get("high_ctx_warned_cp", -2)
        coord_cp = data.get("coord_warned_cp", -2)
        flush_cp = data.get("worker_flush_warned_cp", -2)
        if type(offset) is not int or offset < 0:
            offset = 0
        if type(last_cp) is not int:
            last_cp = -1
        if type(warned_cp) is not int:
            warned_cp = -2
        if type(coord_cp) is not int:
            coord_cp = -2
        if type(flush_cp) is not int:
            flush_cp = -2
        return {
            "offset": offset,
            "last_checkpoint_step": last_cp,
            "high_ctx_warned_cp": warned_cp,
            "coord_warned_cp": coord_cp,
            "worker_flush_warned_cp": flush_cp,
        }
    except Exception:
        return {
            "offset": 0,
            "last_checkpoint_step": -1,
            "high_ctx_warned_cp": -2,
            "coord_warned_cp": -2,
            "worker_flush_warned_cp": -2,
        }


def _save_state(
    path: Path,
    offset: int,
    last_checkpoint_step: int,
    high_ctx_warned_cp: int = -2,
    coord_warned_cp: int = -2,
    worker_flush_warned_cp: int = -2,
) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "offset": offset,
                "last_checkpoint_step": last_checkpoint_step,
                "high_ctx_warned_cp": high_ctx_warned_cp,
                "coord_warned_cp": coord_warned_cp,
                "worker_flush_warned_cp": worker_flush_warned_cp,
            },
            separators=(",", ":"),
            sort_keys=True,
        )
        fd, tmp_name = tempfile.mkstemp(prefix=".cp_state_", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    except Exception:
        pass


def _scan_new_checkpoints(transcript_path: Path, start_offset: int) -> tuple[int, int]:
    """Return (new_offset, highest_checkpoint_step_found_or_minus_one)."""
    try:
        size = transcript_path.stat().st_size
    except OSError:
        return start_offset, -1

    offset = 0 if size < start_offset else start_offset
    if size == offset:
        return offset, -1

    highest_cp = -1
    new_offset = offset
    try:
        with transcript_path.open("rb") as handle:
            handle.seek(offset)
            while True:
                line_start = handle.tell()
                raw_line = handle.readline()
                if not raw_line:
                    break
                if not raw_line.endswith(b"\n"):
                    # Partial line still being written; stop before it.
                    new_offset = line_start
                    break
                new_offset = handle.tell()
                if b"CHECKPOINT" not in raw_line:
                    continue
                try:
                    entry = json.loads(raw_line.decode("utf-8", errors="replace"))
                except Exception:
                    continue
                if isinstance(entry, dict) and entry.get("type") == "CHECKPOINT":
                    step_idx = entry.get("step_index", 0)
                    if type(step_idx) is int and step_idx > highest_cp:
                        highest_cp = step_idx
                    elif highest_cp < 0:
                        highest_cp = 0
    except OSError:
        return start_offset, -1
    return new_offset, highest_cp


def _latest_context_tokens(transcript_path: Path, *, tail_bytes: int = 32768) -> int:
    """Return latest positive `input_tokens + cache_read_tokens` from the tail of `transcript_path`."""
    try:
        size = transcript_path.stat().st_size
    except OSError:
        return 0
    if size <= 0:
        return 0
    offset = max(0, size - tail_bytes)
    try:
        with transcript_path.open("rb") as handle:
            if offset > 0:
                handle.seek(offset)
            raw = handle.read(tail_bytes)
    except OSError:
        return 0
    if not raw:
        return 0
    if offset > 0 and b"\n" in raw:
        raw = raw.split(b"\n", 1)[1]
    for raw_line in reversed(raw.splitlines()):
        if not raw_line.strip() or (b"input_tokens" not in raw_line and b"cache_read_tokens" not in raw_line):
            continue
        try:
            ev = json.loads(raw_line.decode("utf-8", errors="replace"))
        except Exception:
            continue
        if not isinstance(ev, dict):
            continue
        inp = ev.get("input_tokens")
        cache = ev.get("cache_read_tokens")
        total = (inp if type(inp) is int and inp >= 0 else 0) + (cache if type(cache) is int and cache >= 0 else 0)
        if total > 0:
            return total
    return 0


def _build_crystal_reanchor_slice(payload: dict[str, Any], max_bytes: int = _MAX_CRYSTAL_SLICE_BYTES) -> str:
    """Build a bounded <=3 KiB formula-preserving slice from coordinator_crystal.md + PI_IDEAS_LEDGER.md."""
    candidates: list[Path] = []
    env_exp = os.environ.get("ALETHEIA_EXPEDITION_DIR", "").strip()
    if env_exp:
        candidates.append(Path(os.path.expanduser(env_exp)))
    ws = payload.get("workspacePaths")
    if isinstance(ws, list):
        for w in ws:
            if isinstance(w, str) and w.strip():
                wp = Path(os.path.expanduser(w))
                candidates.extend([wp, wp / "Projects" / "expedition"])
    candidates.append(Path.home() / "Projects" / "expedition")

    exp: Path | None = None
    for cand in candidates:
        if (cand / "cartography" / "crystals" / "coordinator_crystal.md").is_file():
            exp = cand
            break
    if exp is None:
        return ""

    cpath = exp / "cartography" / "crystals" / "coordinator_crystal.md"
    lpath = exp / "cartography" / "PI_IDEAS_LEDGER.md"
    try:
        if cpath.is_symlink():
            return ""
        ctext = cpath.read_bytes()[:8192].decode("utf-8", errors="replace")
    except OSError:
        return ""

    # Keep header + Slot 1 (Verbatim Equations) + Slot 4 (Living PI Threads) + Slot 5 (Flight Deck)
    kept_lines: list[str] = ["[aletheia-crystal-reanchor] Verbatim equations & living PI threads (auto-restored post-compaction):"]
    in_keep = True
    for line in ctext.splitlines():
        if line.startswith("> "):
            continue
        if line.startswith("## Slot 2") or line.startswith("## Slot 3"):
            in_keep = False
            continue
        if line.startswith("## Slot 1") or line.startswith("## Slot 4") or line.startswith("## Slot 5"):
            in_keep = True
        if in_keep and line.strip():
            kept_lines.append(line)

    if lpath.is_file() and not lpath.is_symlink():
        try:
            ltext = lpath.read_bytes()[:8192].decode("utf-8", errors="replace")
            lpi_rows = [ln[:150] for ln in ltext.splitlines() if ln.startswith("| **`LPI-")][:4]
            if lpi_rows:
                kept_lines.append("PI_IDEAS_LEDGER active rows:")
                kept_lines.extend(lpi_rows)
        except OSError:
            pass

    out_lines: list[str] = []
    used = 0
    for ln in kept_lines:
        cost = len(ln.encode("utf-8")) + 1
        if used + cost > max_bytes:
            break
        out_lines.append(ln)
        used += cost
    return "\n".join(out_lines)


def process_event(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = payload.get("conversationId")
    transcript_raw = payload.get("transcriptPath")
    if not isinstance(conv_id, str) or not conv_id.strip():
        return {}
    if not isinstance(transcript_raw, str) or not transcript_raw.strip():
        return {}

    transcript_path = Path(transcript_raw)
    if not transcript_path.is_file():
        return {}

    state_path = _state_file(conv_id)
    state = _load_state(state_path)
    new_offset, found_cp = _scan_new_checkpoints(transcript_path, state["offset"])

    last_cp = state["last_checkpoint_step"]
    warned_cp = state["high_ctx_warned_cp"]
    coord_cp = state["coord_warned_cp"]
    flush_cp = state["worker_flush_warned_cp"]
    if found_cp > last_cp:
        _save_state(state_path, new_offset, found_cp, -2, -2, -2)
        steps = [{"systemMessage": {"systemMessage": REMINDER_TEXT}}]
        crystal_slice = _build_crystal_reanchor_slice(payload)
        if crystal_slice:
            steps.append({"systemMessage": {"systemMessage": crystal_slice}})
        return {"injectSteps": steps}

    is_coordinator = (transcript_path.parent.parent / "swarm" / "board.jsonl").is_file()
    latest_tokens = _latest_context_tokens(transcript_path)
    if not is_coordinator and latest_tokens >= _WORKER_FLUSH_TOKENS_THRESHOLD and flush_cp != last_cp:
        _save_state(state_path, new_offset, last_cp, last_cp, coord_cp, last_cp)
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": _WORKER_FLUSH_TEXT,
                    }
                }
            ]
        }
    if latest_tokens >= _HIGH_CONTEXT_TOKENS_THRESHOLD and warned_cp != last_cp:
        next_coord_cp = last_cp if is_coordinator else coord_cp
        _save_state(state_path, new_offset, last_cp, last_cp, next_coord_cp, flush_cp)
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": _CONTEXT_GUARD_TEXT,
                    }
                }
            ]
        }

    if new_offset != state["offset"]:
        _save_state(state_path, new_offset, last_cp, warned_cp, coord_cp, flush_cp)
    return {}


def _read_stdin_nonblocking() -> str:
    if sys.stdin is None or sys.stdin.isatty():
        return ""
    if os.name == "posix":
        try:
            ready, _, _ = select.select([sys.stdin], [], [], 0.05)
            if not ready:
                return ""
        except Exception:
            pass
    return sys.stdin.read()


def _self_test() -> dict[str, Any]:
    if len(REMINDER_TEXT.encode("utf-8")) >= 750:
        raise ValueError(f"REMINDER_TEXT exceeds 750 B cap: {len(REMINDER_TEXT.encode('utf-8'))} B")
    for req in (
        "[aletheia-research post-compaction re-anchor]",
        "reanchor_receipt.py",
        "read_board(limit<=2)",
        "SOP-6/8/17/20/21",
        "QUICK_REFERENCE.md",
        "<=40L/4KB",
        "Created At:",
        "heavy_model_loader.lock",
        "unix_home_path",
        "|cut -c1-160",
        "BRIEF_*/AUDIT-*",
        "kaizen_watermark.json",
        "<=8L/1500B",
        "tool_calls=[]",
    ):
        if req not in REMINDER_TEXT:
            raise ValueError(f"REMINDER_TEXT missing Kaizen #63 invariant: {req}")
    if len(_CONTEXT_GUARD_TEXT.encode("utf-8")) > 600 or len(_CONTEXT_GUARD_TEXT.splitlines()) > 3:
        raise ValueError("_CONTEXT_GUARD_TEXT exceeded crisp 3-line / <=600B slim pointer budget")
    for req in (
        "[aletheia-context-guard]",
        "coordinator_crystal.md",
        "profiles/<role>.md",
        "R4_AST_LEAN_HYGIENE.md",
        "swarm_wait",
    ):
        if req not in _CONTEXT_GUARD_TEXT:
            raise ValueError(f"_CONTEXT_GUARD_TEXT missing slim-pointer invariant: {req}")
    if "/compact" in _CONTEXT_GUARD_TEXT:
        raise ValueError("_CONTEXT_GUARD_TEXT must not emit /compact nags")
    with tempfile.TemporaryDirectory(prefix="reanchor_selftest_") as tmp_str:
        tpath = Path(tmp_str) / "transcript.jsonl"
        tpath.write_text(
            json.dumps({"type": "CHECKPOINT", "step_index": 7}) + "\n",
            encoding="utf-8",
        )
        coord_root = Path(tmp_str) / "coord_brain" / ".system_generated"
        (coord_root / "logs").mkdir(parents=True)
        (coord_root / "swarm").mkdir(parents=True)
        (coord_root / "swarm" / "board.jsonl").write_text("{}\n", encoding="utf-8")
        coord_tpath = coord_root / "logs" / "transcript.jsonl"
        coord_tpath.write_text(
            json.dumps(
                {
                    "type": "PLANNER_RESPONSE",
                    "step_index": 5,
                    "input_tokens": 5000,
                    "cache_read_tokens": 180000,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        exp_mock = Path(tmp_str) / "mock_exp"
        (exp_mock / "cartography" / "crystals").mkdir(parents=True)
        (exp_mock / "cartography" / "crystals" / "coordinator_crystal.md").write_text(
            "# Crystal\n## Slot 1 — Verbatim\n- $R_{opt} = u^2/(S-t^2/b)$\n## Slot 4 — PI\n- LPI-01\n## Slot 5 — Next\n- Go\n",
            encoding="utf-8",
        )
        old_pd = os.environ.get("PLUGIN_DATA")
        old_exp = os.environ.get("ALETHEIA_EXPEDITION_DIR")
        os.environ["PLUGIN_DATA"] = str(Path(tmp_str) / "state")
        os.environ["ALETHEIA_EXPEDITION_DIR"] = str(exp_mock)
        try:
            r1 = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            r2 = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            with tpath.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "type": "PLANNER_RESPONSE",
                            "step_index": 8,
                            "input_tokens": 5000,
                            "cache_read_tokens": 245000,
                        }
                    )
                    + "\n"
                )
            r3 = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            r4 = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            with tpath.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "type": "PLANNER_RESPONSE",
                            "step_index": 9,
                            "input_tokens": 5000,
                            "cache_read_tokens": 365000,
                        }
                    )
                    + "\n"
                )
            r4_flush = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            r4_flush_dup = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            with tpath.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"type": "CHECKPOINT", "step_index": 10}) + "\n")
            r5 = process_event({"conversationId": "selftest-conv", "transcriptPath": str(tpath)})
            rc1 = process_event({"conversationId": "selftest-coord", "transcriptPath": str(coord_tpath)})
            with coord_tpath.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "type": "PLANNER_RESPONSE",
                            "step_index": 6,
                            "input_tokens": 5000,
                            "cache_read_tokens": 245000,
                        }
                    )
                    + "\n"
                )
            rc3 = process_event({"conversationId": "selftest-coord", "transcriptPath": str(coord_tpath)})
        finally:
            if old_pd is None:
                os.environ.pop("PLUGIN_DATA", None)
            else:
                os.environ["PLUGIN_DATA"] = old_pd
            if old_exp is None:
                os.environ.pop("ALETHEIA_EXPEDITION_DIR", None)
            else:
                os.environ["ALETHEIA_EXPEDITION_DIR"] = old_exp
        if (
            "injectSteps" not in r1
            or len(r1["injectSteps"]) < 2
            or "[aletheia-crystal-reanchor]" not in r1["injectSteps"][1]["systemMessage"]["systemMessage"]
            or "R_{opt}" not in r1["injectSteps"][1]["systemMessage"]["systemMessage"]
            or len(r1["injectSteps"][1]["systemMessage"]["systemMessage"].encode("utf-8")) > 3072
            or r2 != {}
        ):
            raise ValueError("checkpoint re-anchor idempotency or crystal formula injection check failed")
        if "injectSteps" not in r3 or "[aletheia-context-guard]" not in r3["injectSteps"][0]["systemMessage"]["systemMessage"]:
            raise ValueError("240K context guard did not fire")
        if (
            r4 != {}
            or "injectSteps" not in r4_flush
            or "[aletheia-worker-flush-guard]" not in r4_flush["injectSteps"][0]["systemMessage"]["systemMessage"]
            or r4_flush_dup != {}
            or "injectSteps" not in r5
        ):
            raise ValueError("worker 240K/360K context guard idempotency or post-compaction reset failed")
        # Zero 180K /compact nag on @coordinator; 240K offload reminder still works without /compact nag
        if rc1 != {} or "injectSteps" not in rc3 or "/compact" in rc3["injectSteps"][0]["systemMessage"]["systemMessage"]:
            raise ValueError("coordinator zero-nag 180K policy or 240K guard failed")
    return {"schema": "aletheia.post_compaction_reanchor.self_test.v1", "passed": True}


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        try:
            sys.stdout.write(json.dumps(_self_test(), sort_keys=True) + "\n")
            return 0
        except Exception as exc:
            sys.stderr.write(f"ERROR[SELF_TEST_FAILED]: {exc}\n")
            return 2
    try:
        raw = _read_stdin_nonblocking()
        if not raw.strip():
            sys.stdout.write("{}\n")
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            sys.stdout.write("{}\n")
            return 0
        result = process_event(payload)
        sys.stdout.write(json.dumps(result, separators=(",", ":")) + "\n")
    except Exception:
        sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
