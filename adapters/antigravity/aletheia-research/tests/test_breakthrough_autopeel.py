#!/usr/bin/env python3
"""
R5 tests for `aletheia-research/scripts/breakthrough_autopeel_check.py` (`LPI-108`, SOP-27 auto-peel).

Verifies:
  1. Positive detection of synthetic unpeeled `N1` / `N2` / `STATUS=PASS+CERT_SHA256` breakthroughs.
  2. Negative filters: PR / packaging / sop26_ / baseten_ receipts, bare `STATUS=PASS`, stale mtimes.
  3. Automatic clearance once `SOP27_WHY_PEEL_*.md` (cluster dir) or a root treatise naming it exists.
  4. 1-shot dedup: first `PreInvocation` emits `[ALETHEIA AUTO-SOP27 TRIGGER]`, second is silent;
     a new artifact sha fires once more; worker roles stay silent without consuming the alert.
  5. `PostToolUse` queues pending alerts and always prints `{}` (agy PostToolUse contract).
  6. `--mark-peeled`, `--scan --json --strict`, fail-open on malformed/empty stdin JSON.
  7. `hooks.json` wiring, zero bare asserts, zero home literals.

Zero bare asserts (explicit `RuntimeError`), so results are identical under `-O`.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable


PLUGIN = Path(__file__).resolve().parent.parent
SCRIPT = PLUGIN / "scripts" / "breakthrough_autopeel_check.py"
TRIGGER = "[ALETHEIA AUTO-SOP27 TRIGGER] Unpeeled breakthrough detected: "
CERT = "CERT_SHA256=" + "c" * 64 + "\n"


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def _load_module() -> Any:
    spec = importlib.util.spec_from_file_location("breakthrough_autopeel_check_under_test", str(SCRIPT))
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load breakthrough_autopeel_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = _load_module()


class Sandbox:
    """Temporary scratch root + state file, isolated from the live `~/.cache` state."""

    def __init__(self, tmp: Path) -> None:
        self.root = tmp / "scratch"
        self.root.mkdir()
        self.state = tmp / "state" / "autopeel_state.json"

    def write(self, rel: str, text: str, *, age_hours: float = 0.0) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        if age_hours:
            ts = time.time() - age_hours * 3600.0
            os.utime(p, (ts, ts))
        return p

    def scan(self) -> dict[str, Any]:
        return MOD.scan(self.root, state_path=self.state)

    def env(self, role: str = "root") -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALETHEIA_")}
        env["ALETHEIA_AUTOPEEL_ROOT"] = str(self.root)
        env["ALETHEIA_AUTOPEEL_STATE"] = str(self.state)
        env["ALETHEIA_AUTOPEEL_ROLE"] = role
        return env

    def run(self, args: list[str], stdin: str = "", role: str = "root") -> tuple[int, str]:
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), *args],
            input=stdin,
            capture_output=True,
            text=True,
            env=self.env(role),
            timeout=20,
            check=False,
        )
        return proc.returncode, proc.stdout

    def hook(self, kind: str, payload: Any, role: str = "root") -> dict[str, Any]:
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        rc, out = self.run(["--hook", kind], stdin=raw, role=role)
        _check(rc == 0, f"hook {kind} must exit 0 (fail-open), got {rc}")
        obj = json.loads(out)
        _check(isinstance(obj, dict), f"hook {kind} must print a JSON object, got {out!r}")
        return obj


def _ids(items: list[dict[str, Any]]) -> list[str]:
    return sorted(i["cluster_id"] for i in items)


def _messages(out: dict[str, Any]) -> list[str]:
    _check(set(out) <= {"injectSteps"}, f"PreInvocation output must only use injectSteps (protojson strict): {out}")
    return [s["systemMessage"]["systemMessage"] for s in out.get("injectSteps", [])]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_positive_detection(sb: Sandbox) -> None:
    sb.write("portal_9001/probe/OPENQ_REPORT.md", "# Report\nResult: N1 exact identity verified.\n")
    sb.write("lone_n2_receipt.txt", CERT + "VERDICT=N2_CANDIDATE\n")
    sb.write("json_cert_dir/X_CERT.json", json.dumps({"verdict": "N1_SHARP", "cert_sha256": "d" * 64}))
    sb.write("pass_cert_receipt.txt", "STATUS=PASS\n" + CERT)
    sb.write("tier_b3_receipt.txt", "BREAKTHROUGH_TIER=B3\n")
    res = sb.scan()
    want = ["json_cert_dir", "lone_n2", "pass_cert", "portal_9001", "tier_b3"]
    _check(_ids(res["unpeeled"]) == want, f"positive detection mismatch: {_ids(res['unpeeled'])} != {want}")
    p9001 = next(u for u in res["unpeeled"] if u["cluster_id"] == "portal_9001")
    _check(p9001["artifact"] == "portal_9001/probe/OPENQ_REPORT.md", f"artifact path wrong: {p9001}")
    _check(len(p9001["sha12"]) == 12 and p9001["markers"] == ["N1 exact"], f"sha/markers wrong: {p9001}")


def test_negative_filters(sb: Sandbox) -> None:
    sb.write("quartic_lean_pr_receipt.txt", "PR_URL=https://example.invalid/pull/1\n" + CERT + "STATUS=PASS\n")
    sb.write("packaging_receipt.txt", "PR_URL=https://example.invalid/pull/2\nVERDICT=N1\n")
    sb.write("sop26_oversight_receipt.txt", CERT + "VERDICT=N1\n")
    sb.write("baseten_eval/run_receipt.txt", CERT + "VERDICT=N1\n")
    sb.write("aletheia_corpus_REPORT.md", "N1 exact\n")
    sb.write("api_pilot_receipt.txt", "STATUS=PASS\nnothing else\n")
    sb.write("n0_receipt.txt", CERT + "VERDICT=N0_CANDIDATE\nVERDICT=N12\n")
    sb.write("stale_n1_receipt.txt", CERT + "VERDICT=N1\n", age_hours=100.0)
    sb.write("notes.txt", "VERDICT=N1\n")
    res = sb.scan()
    _check(res["breakthrough_clusters"] == 0, f"negative filters leaked: {res['unpeeled'] + res['peeled']}")
    wide = MOD.scan(sb.root, state_path=sb.state, lookback_hours=200.0)
    _check(_ids(wide["unpeeled"]) == ["stale_n1"], f"lookback widening failed: {_ids(wide['unpeeled'])}")


def test_clearance_by_treatise(sb: Sandbox) -> None:
    sb.write("cluster_a/a_receipt.txt", CERT + "VERDICT=N1\n")
    sb.write("cluster_b_receipt.txt", CERT + "VERDICT=N1\n")
    sb.write("cluster_c/deep/c_receipt.txt", CERT + "VERDICT=N1\n")
    _check(_ids(sb.scan()["unpeeled"]) == ["cluster_a", "cluster_b", "cluster_c"], "setup: all three unpeeled")
    sb.write("cluster_a/SOP27_WHY_PEEL_A.md", "# L0..L5\n")
    sb.write("SOP27_WHY_PEEL_ROUNDUP.md", "Peels cluster_b down to L5 bedrock.\n")
    sb.write("cluster_c/deep/COMPANION_AND_KMS_ANALYSIS.md", "# companion\n")
    res = sb.scan()
    _check(res["unpeeled_count"] == 0, f"treatises failed to clear: {res['unpeeled']}")
    ev = {p["cluster_id"]: p["peel_evidence"] for p in res["peeled"]}
    _check(ev.get("cluster_a") == "cluster_a/SOP27_WHY_PEEL_A.md", f"cluster_a evidence: {ev}")
    _check(ev.get("cluster_b") == "SOP27_WHY_PEEL_ROUNDUP.md", f"cluster_b evidence: {ev}")
    _check(ev.get("cluster_c") == "cluster_c/deep/COMPANION_AND_KMS_ANALYSIS.md", f"cluster_c evidence: {ev}")


def test_preinvocation_one_shot_dedup(sb: Sandbox) -> None:
    rpath = sb.write("portal_7/p7_receipt.txt", CERT + "VERDICT=N1_EXACT\n")
    first = _messages(sb.hook("preinvocation", {"conversationId": "c1", "invocationNum": 0}))
    _check(len(first) == 1, f"first preinvocation must inject exactly one systemMessage: {first}")
    _check(first[0].startswith(TRIGGER + "portal_7 (portal_7/p7_receipt.txt). Automatically launch SOP-27"),
           f"trigger text mismatch: {first[0]!r}")
    for frag in ("L0->L5", "U-1..U-5", "exact-Q verifier", "FUTURE_BACK_UNLOCKS.md", "without waiting for PI prompt"):
        _check(frag in first[0], f"trigger missing {frag!r}")
    second = sb.hook("preinvocation", {"conversationId": "c1", "invocationNum": 1})
    _check(second == {}, f"second preinvocation must be silent (zero spam): {second}")
    third = sb.hook("preinvocation", {"conversationId": "c2", "invocationNum": 0})
    _check(third == {}, f"dedup must hold across conversations: {third}")
    state = json.loads(sb.state.read_text(encoding="utf-8"))
    sha12 = MOD._sha256_file(rpath)[:12]
    _check(f"portal_7|{sha12}" in state["alerted"], f"dedup key (cluster, sha12) not recorded: {state['alerted']}")
    rpath.write_text(CERT + "VERDICT=N1_EXACT\nREVISION=2\n", encoding="utf-8")
    fourth = _messages(sb.hook("preinvocation", {"conversationId": "c1"}))
    _check(len(fourth) == 1 and "portal_7" in fourth[0], f"new artifact sha must fire once: {fourth}")
    _check(sb.hook("preinvocation", {"conversationId": "c1"}) == {}, "re-fire after new sha must be silent")


def test_worker_role_silent_and_non_consuming(sb: Sandbox) -> None:
    sb.write("w_cluster/w_receipt.txt", CERT + "VERDICT=N2\n")
    _check(sb.hook("preinvocation", {"conversationId": "w"}, role="worker") == {}, "worker must stay silent")
    msgs = _messages(sb.hook("preinvocation", {"conversationId": "root"}))
    _check(len(msgs) == 1 and "w_cluster" in msgs[0], f"root must still receive the alert after worker: {msgs}")


def test_batch_cap(sb: Sandbox) -> None:
    for i in range(5):
        sb.write(f"cap_{i}/r_receipt.txt", CERT + "VERDICT=N1\n")
    m1 = _messages(sb.hook("preinvocation", {}))
    _check(len(m1) == 1 and m1[0].count(TRIGGER) == 3 and "+2 more" in m1[0], f"first batch must cap at 3: {m1}")
    m2 = _messages(sb.hook("preinvocation", {}))
    _check(len(m2) == 1 and m2[0].count(TRIGGER) == 2, f"deferred batch must carry the remaining 2: {m2}")
    _check(sb.hook("preinvocation", {}) == {}, "after both batches the hook must be silent")


def test_posttool_queues_pending(sb: Sandbox) -> None:
    deep = sb.write("deep_cl/a/b/c/d_receipt.txt", CERT + "VERDICT=N1\n")
    irrelevant = sb.hook("posttool", {"toolCall": {"name": "read_file", "args": {"AbsolutePath": str(deep)}}})
    _check(irrelevant == {} and not sb.state.exists(), "non-matching tool must be ignored without state writes")
    out = sb.hook("posttool", {"toolCall": {"name": "write_file", "args": {"TargetFile": str(deep), "CodeContent": "x"}}})
    _check(out == {}, f"PostToolUse must always print {{}}: {out}")
    state = json.loads(sb.state.read_text(encoding="utf-8"))
    pend = [v for v in state["pending"].values() if v.get("cluster_id") == "deep_cl"]
    _check(len(pend) == 1, f"deep breakthrough (beyond walk depth) must be queued pending: {state['pending']}")
    msgs = _messages(sb.hook("preinvocation", {}))
    _check(len(msgs) == 1 and "deep_cl (deep_cl/a/b/c/d_receipt.txt)" in msgs[0], f"pending must surface: {msgs}")
    state = json.loads(sb.state.read_text(encoding="utf-8"))
    _check(state["pending"] == {}, f"pending must drain once alerted: {state['pending']}")
    _check(sb.hook("preinvocation", {}) == {}, "pending alert must not repeat")
    cmd = {"toolCall": {"name": "run_command", "args": {"CommandLine": "python3 probe.py > scratch/x_receipt.txt"}}}
    _check(sb.hook("posttool", cmd) == {}, "run_command posttool must print {}")


def test_mark_peeled(sb: Sandbox) -> None:
    sb.write("mp_cluster/mp_receipt.txt", CERT + "VERDICT=N1\n")
    rc, out = sb.run(["--mark-peeled", "mp_cluster", "--treatise", "SOP27_WHY_PEEL_MP.md"])
    res = json.loads(out)
    _check(rc == 0 and res["ok"] and res["cluster_id"] == "mp_cluster", f"--mark-peeled failed: {rc} {out}")
    scan = sb.scan()
    _check(_ids(scan["peeled"]) == ["mp_cluster"] and scan["unpeeled_count"] == 0, f"mark not honoured: {scan}")
    _check(scan["peeled"][0]["peel_evidence"].startswith("state"), f"evidence must cite state: {scan['peeled']}")
    _check(sb.hook("preinvocation", {}) == {}, "peeled cluster must never trigger")
    rc_bad, out_bad = sb.run(["--mark-peeled", "../escape"])
    _check(rc_bad == 1 and not json.loads(out_bad)["ok"], f"invalid cluster id must be rejected: {out_bad}")


def test_scan_cli_json_strict(sb: Sandbox) -> None:
    rc0, out0 = sb.run(["--scan", "--json", "--strict"])
    _check(rc0 == 0 and json.loads(out0)["unpeeled_count"] == 0, f"empty root strict must exit 0: {rc0}")
    sb.write("s_cluster/s_receipt.txt", CERT + "VERDICT=N1\n")
    rc1, out1 = sb.run(["--scan", "--json"])
    res = json.loads(out1)
    _check(rc1 == 0 and res["unpeeled_count"] == 1, f"non-strict scan must exit 0: {rc1} {res}")
    _check(res["schema"] == MOD.SCHEMA_VERSION and not sb.state.exists(), "scan must be read-only")
    rc2, _ = sb.run(["--scan", "--strict"])
    _check(rc2 == 1, f"strict scan with unpeeled must exit 1, got {rc2}")
    rc3, out3 = sb.run([])
    _check(rc3 == 2 and "no mode" in out3, f"no-mode must exit 2: {rc3} {out3}")


def test_fail_open_malformed_stdin(sb: Sandbox) -> None:
    sb.write("fo_cluster/fo_receipt.txt", CERT + "VERDICT=N1\n")
    for kind in ("preinvocation", "posttool"):
        for raw in ("{not json", "", "[1, 2, 3]", "null", "\x00\xff garbage"):
            out = sb.hook(kind, raw)
            _check(out == {}, f"{kind} must fail open to {{}} on {raw!r}: {out}")
    sb.state.parent.mkdir(parents=True, exist_ok=True)
    sb.state.write_text("{corrupt", encoding="utf-8")
    msgs = _messages(sb.hook("preinvocation", {}))
    _check(len(msgs) == 1, f"corrupt state must reset gracefully and still alert once: {msgs}")
    missing = Sandbox.__new__(Sandbox)
    missing.root = sb.root.parent / "does_not_exist"
    missing.state = sb.state.parent / "other.json"
    _check(missing.hook("preinvocation", {}) == {}, "missing root must fail open silently")


def test_hooks_json_wiring(_sb: Sandbox) -> None:
    cfg = json.loads((PLUGIN / "hooks.json").read_text(encoding="utf-8"))
    hook = cfg.get("aletheia-breakthrough-autopeel")
    _check(isinstance(hook, dict) and hook.get("enabled") is True, "autopeel hook missing or disabled")
    pre = hook["PreInvocation"][0]
    _check(pre["command"] == "python3 -I -B ./scripts/breakthrough_autopeel_check.py --hook preinvocation"
           and pre["timeout"] == 5, f"PreInvocation wiring wrong: {pre}")
    post = hook["PostToolUse"][0]
    _check(post["matcher"] == "run_command|write_file", f"PostToolUse matcher wrong: {post}")
    _check(post["hooks"][0]["command"] == "python3 -I -B ./scripts/breakthrough_autopeel_check.py --hook posttool"
           and post["hooks"][0]["timeout"] == 5, f"PostToolUse wiring wrong: {post}")


def test_static_hygiene(_sb: Sandbox) -> None:
    home_literal = "/" + "home" + "/"
    for path in (SCRIPT, Path(__file__).resolve()):
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src)
        bare = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        _check(not bare, f"{path.name} has bare asserts at lines {bare}")
        _check(home_literal not in src, f"{path.name} contains a hardcoded home path")
        _check("\r" not in src, f"{path.name} must be LF-only")
    _check(os.access(SCRIPT, os.X_OK), "script must be executable")


def test_verify_3x_i_and_report_prefix_regression(sb: Sandbox) -> None:
    sb.write(
        "frontier_tao_beyond_companion_receipt.txt",
        "TAO BEYOND COMPANION\nVERIFY_3X_I=PASS\nCERT_SHA256=75c4f8ff\nLAW_4=N0 base, N1 local deductions, N2 unclaimed.\n",
    )
    sb.write(
        "portal_1337_dec16_wave_receipt.txt",
        "PORTAL wave\nVERIFY_3X_I: PASS\nCERT_SHA256: 6b611c13\nLAW-4: N2 none | N1 Cerny table\n",
    )
    sb.write(
        "cluster_report_prefix/REPORT_NEW_WALL.md",
        "# Wall\nN1 PROVED sharp bound.\n",
    )
    sb.write(
        "benign_n0_receipt.txt",
        "LAW_4=N0 background only, N2 unclaimed, N2 none.\nAUDIT_CHECK=PASS\n",
    )
    res = sb.scan()
    unpeeled = {item["cluster_id"]: item["markers"] for item in res["unpeeled"]}
    for cid in ("frontier_tao_beyond_companion", "portal_1337_dec16_wave", "cluster_report_prefix"):
        if cid not in unpeeled:
            raise AssertionError(f"expected unpeeled cluster {cid}, got {unpeeled}")
    if "benign_n0" in unpeeled:
        raise AssertionError(f"false positive on benign N0/unclaimed receipt: {unpeeled}")


def test_same_pass_peel_rejected_and_second_order_emergence_triggers(sb: Sandbox) -> None:
    # Gap A: peel written BEFORE the receipt (same-pass bundling) must NOT auto-clear.
    sb.write(
        "braid_x/SOP27_WHY_PEEL_BRAID_X.md",
        "# Braid\n\n### N1 theorem: all equal-weight folds are transcendental\n\n## 5. A fifth braid\n",
        age_hours=0.1,
    )
    sb.write("braid_x_receipt.txt", "VERIFY_3X_I=PASS\nCERT_SHA256=664a5e33\n")
    res = sb.scan()
    unpeeled = {item["cluster_id"]: item["markers"] for item in res["unpeeled"]}
    if "braid_x" not in unpeeled:
        raise AssertionError(f"pre-receipt bundled peel falsely cleared braid_x: {res}")
    if "braid_x__emergence" not in unpeeled:
        raise AssertionError(f"second-order N1 emergence inside peel missed: {res}")
    # Clearing with a separate, newer depth-2 emergence treatise clears BOTH cleanly without infinite recursion.
    sb.write(
        "braid_x/SOP27_WHY_PEEL_BRAID_X_EMERGENCE_D2.md",
        "# Depth-2 Emergence Peel\n\n### N1 theorem summary\n",
    )
    res2 = sb.scan()
    if res2["unpeeled_count"] != 0:
        raise AssertionError(f"depth-2 emergence treatise failed to clear or looped: {res2['unpeeled']}")


def test_prose_agnostic_second_order_emergence_and_bedrock_stop(sb: Sandbox) -> None:
    """LPI-113: catch body Theorems, Law-4 bullets, bracketed [N1], secondary certs, and honor bedrock stop."""
    c1 = sb.write("cerny_wave/BASE_CERT.json", '{"ok":true}\n')
    os.utime(c1, (time.time() - 120.0, time.time() - 120.0))
    c2 = sb.write("cerny_wave/SOP27_WAVE_CERT.json", '{"thm":"A"}\n')
    os.utime(c2, (time.time() - 15.0, time.time() - 15.0))
    p1 = sb.write(
        "cerny_wave/SOP27_WHY_PEEL_CERNY.md",
        "# SOP-27 why-peel\n\n> **Theorem A.** Reset threshold is n(n+1)/2 - 2.\n\n* **N1, candidate:**\n  * Theorem A.\n",
    )
    os.utime(p1, (time.time() - 5.0, time.time() - 5.0))
    p2 = sb.write(
        "pilot2_wave/SOP27_WHY_PEEL_PILOT2.md",
        "# Why-Peel\n\n## P1 · Three strict minima with five sites [N1]\n\nBody.\n",
    )
    os.utime(p2, (time.time() - 4.0, time.time() - 4.0))
    p3 = sb.write(
        "bedrock_wave/SOP27_WHY_PEEL_BEDROCK.md",
        "# Why-Peel\n\n> **Theorem 1.** Closed.\n<!-- SOP27-BEDROCK: STOP -->\n",
    )
    os.utime(p3, (time.time() - 3.0, time.time() - 3.0))
    res = sb.scan()
    by_id = {u["cluster_id"]: u for u in res["unpeeled"]}
    _check("cerny_wave__emergence" in by_id, f"body Theorem/Law-4/cert emergence missed: {by_id}")
    _check(
        "SECOND_ORDER_CERT_MINTED" in by_id["cerny_wave__emergence"]["markers"],
        f"secondary cert marker missing: {by_id['cerny_wave__emergence']}",
    )
    _check("pilot2_wave__emergence" in by_id, f"bracketed [N1] emergence missed: {by_id}")
    _check("bedrock_wave__emergence" not in by_id, f"bedrock stop marker ignored: {by_id}")


TESTS: list[Callable[[Sandbox], None]] = [
    test_positive_detection,
    test_negative_filters,
    test_verify_3x_i_and_report_prefix_regression,
    test_same_pass_peel_rejected_and_second_order_emergence_triggers,
    test_prose_agnostic_second_order_emergence_and_bedrock_stop,
    test_clearance_by_treatise,
    test_preinvocation_one_shot_dedup,
    test_worker_role_silent_and_non_consuming,
    test_batch_cap,
    test_posttool_queues_pending,
    test_mark_peeled,
    test_scan_cli_json_strict,
    test_fail_open_malformed_stdin,
    test_hooks_json_wiring,
    test_static_hygiene,
]


def main() -> int:
    failures: list[str] = []
    for test in TESTS:
        with tempfile.TemporaryDirectory(prefix="autopeel_t_") as tmp_s:
            try:
                test(Sandbox(Path(tmp_s)))
                print(f"PASS {test.__name__}")
            except Exception as exc:
                failures.append(test.__name__)
                print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
    print(json.dumps({"suite": "test_breakthrough_autopeel", "total": len(TESTS),
                      "passed": len(TESTS) - len(failures), "failed": failures}, sort_keys=True))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
