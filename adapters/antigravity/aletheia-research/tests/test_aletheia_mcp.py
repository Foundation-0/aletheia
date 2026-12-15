#!/usr/bin/env python3
"""End-to-end live subprocess JSON-RPC 2.0 & unit test suite for `aletheia-mcp`.

Stdlib-only, zero bare asserts, zero home-path literals, R4-parity clean under
`-I -B`, `-I -O -B`, and `-I -B -W error`.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from typing import Any


PLUGIN_DIR = Path(__file__).resolve().parent.parent
MCP_DIR = PLUGIN_DIR / "mcp_server"
SERVER_SCRIPT = MCP_DIR / "aletheia_mcp_server.py"
EXPEDITION_DIR = Path.home() / "Projects" / "expedition"


def _send_ndjson(proc: subprocess.Popen[bytes], payload: Any) -> None:
    line = json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n"
    if proc.stdin is None:
        raise RuntimeError("stdin closed")
    proc.stdin.write(line)
    proc.stdin.flush()


def _recv_ndjson(proc: subprocess.Popen[bytes]) -> Any:
    if proc.stdout is None:
        raise RuntimeError("stdout closed")
    raw = proc.stdout.readline()
    if not raw:
        raise RuntimeError("unexpected EOF from MCP server")
    return json.loads(raw.decode("utf-8"))


def _send_content_length(proc: subprocess.Popen[bytes], payload: Any) -> None:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    hdr = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
    if proc.stdin is None:
        raise RuntimeError("stdin closed")
    proc.stdin.write(hdr + body)
    proc.stdin.flush()


def _recv_content_length(proc: subprocess.Popen[bytes]) -> Any:
    if proc.stdout is None:
        raise RuntimeError("stdout closed")
    length = None
    while True:
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("unexpected EOF reading Content-Length headers")
        if line in (b"\r\n", b"\n"):
            break
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1].strip())
    if length is None:
        raise RuntimeError("missing Content-Length header")
    body = proc.stdout.read(length)
    return json.loads(body.decode("utf-8"))


def _spawn_server(extra_env: dict[str, str] | None = None) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env:
        env.update(extra_env)
    return subprocess.Popen(
        [sys.executable, "-I", "-B", str(SERVER_SCRIPT)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )


def _close_server(proc: subprocess.Popen[bytes]) -> tuple[int, str]:
    if proc.stdin is not None:
        try:
            proc.stdin.close()
        except OSError:
            pass
    stderr_bytes = b""
    if proc.stderr is not None:
        try:
            stderr_bytes = proc.stderr.read()
        finally:
            proc.stderr.close()
    if proc.stdout is not None:
        try:
            proc.stdout.close()
        except OSError:
            pass
    rc = proc.wait(timeout=10)
    return rc, stderr_bytes.decode("utf-8", errors="replace")


SAMPLE_CRYSTAL = """# Hot-Cache Mind Crystal: `sandbox`

> Static prefix header without volatile timestamps.

## Slot 1 — Verbatim Active Equations & Verified Invariants
- Wishart: $H_a = H + a I$ with $a = 3/20$ and $\\det G_{ijk} \\ge 0$.
- Ratio: $R_G(r) = I_1(V^{(B)}) / I_1(V^{(A)})$, `alpha = 1/2`.
- Norm bound: `err <= 1/1000`, `cond = 258/1`, `gap >= 0`, `tr = 995/1000`.
- Linear-RoPE: $R_t(W_k h_t + b_k) = R_t(W_k h_t) + R_t(b_k)$, `bpw = 20897/10000`.

## Slot 2 — Active Blockers
- Pool cap: `lean <= 2`, `ext_cli <= 3`.

## Slot 3 — Convergences
- Dual bound: $y^T b \\le c^T x$.

## Slot 4 — Living Threads
- Active thread `LPI-01` (`k = 3`).

## Slot 5 — Tail Watermark
- Watermark `seq = 100`.
"""


class TestAletheiaMcpEndToEnd(unittest.TestCase):
    def test_01_cold_startup_under_50ms(self) -> None:
        # Warm OS page cache once, then measure 7 fresh cold subprocess initialize round-trips.
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}},
        }
        times_ms: list[float] = []
        for idx in range(8):
            t0 = time.perf_counter()
            proc = _spawn_server()
            try:
                _send_ndjson(proc, init_req)
                resp = _recv_ndjson(proc)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                self.assertEqual(resp["id"], 1)
                self.assertEqual(resp["result"]["serverInfo"]["name"], "aletheia-mcp")
                if idx > 0:
                    times_ms.append(elapsed_ms)
            finally:
                rc, _ = _close_server(proc)
                self.assertEqual(rc, 0)
        med = statistics.median(times_ms)
        self.assertLess(med, 50.0, f"Median cold startup {med:.2f}ms exceeded 50ms budget: {times_ms}")

    def test_02_protocol_lifecycle_ndjson_and_content_length(self) -> None:
        proc = _spawn_server()
        try:
            # 1) initialize
            _send_ndjson(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-03-26", "capabilities": {}},
                },
            )
            init = _recv_ndjson(proc)
            self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
            meta = init["result"]["_meta"]["org.foundation0/aletheia-mcp"]
            self.assertTrue(meta["h4_0_claude_enforced"])
            self.assertTrue(meta["mlabs_hard_blocked"])
            self.assertTrue(meta["poolboy_gated"])

            # 2) notifications/initialized (must be silent!) followed by ping
            _send_ndjson(proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
            _send_ndjson(proc, {"jsonrpc": "2.0", "id": 2, "method": "ping"})
            pong = _recv_ndjson(proc)
            self.assertEqual(pong, {"jsonrpc": "2.0", "id": 2, "result": {}})

            # 3) tools/list
            _send_ndjson(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
            tlist = _recv_ndjson(proc)
            names = [t["name"] for t in tlist["result"]["tools"]]
            self.assertEqual(
                names,
                [
                    "aletheia_interpose",
                    "crystal_read",
                    "crystal_patch",
                    "lean_verify",
                    "ext_peer_ask",
                    "swarm_health_snapshot",
                    "pi_ledger_query",
                    "audit_gate",
                ],
            )

            # 4) resources/list + resources/read
            _send_ndjson(proc, {"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
            rlist = _recv_ndjson(proc)
            uris = [r["uri"] for r in rlist["result"]["resources"]]
            self.assertEqual(
                uris,
                [
                    "aletheia://crystals/coordinator",
                    "aletheia://crystals/kaizen-core",
                    "aletheia://ledgers/pi-ideas",
                    "aletheia://ledgers/credits",
                    "aletheia://ledgers/recovery-map",
                ],
            )
            if EXPEDITION_DIR.is_dir():
                for idx, uri in enumerate(uris, start=10):
                    _send_ndjson(proc, {"jsonrpc": "2.0", "id": idx, "method": "resources/read", "params": {"uri": uri}})
                    rread = _recv_ndjson(proc)
                    contents = rread["result"]["contents"]
                    self.assertEqual(len(contents), 1)
                    self.assertEqual(contents[0]["uri"], uri)
                    self.assertGreater(len(contents[0]["text"]), 100)

            # 5) Content-Length framed request on same stream
            _send_content_length(proc, {"jsonrpc": "2.0", "id": 50, "method": "ping"})
            cl_resp = _recv_content_length(proc)
            self.assertEqual(cl_resp, {"jsonrpc": "2.0", "id": 50, "result": {}})

            # 6) Duplicate JSON key rejected cleanly without killing server
            if proc.stdin is None:
                raise RuntimeError("stdin closed")
            proc.stdin.write(b'{"jsonrpc":"2.0","id":60,"id":61,"method":"ping"}\n')
            proc.stdin.flush()
            dup_err = _recv_ndjson(proc)
            self.assertEqual(dup_err["error"]["code"], -32700)

            # Server still alive after parse error
            _send_ndjson(proc, {"jsonrpc": "2.0", "id": 62, "method": "ping"})
            self.assertEqual(_recv_ndjson(proc)["id"], 62)
        finally:
            rc, stderr = _close_server(proc)
            self.assertEqual(rc, 0, stderr)

    def test_03_live_ro_tools_and_security_gates(self) -> None:
        proc = _spawn_server()
        try:
            def call_tool(req_id: int, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                _send_ndjson(
                    proc,
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": arguments},
                    },
                )
                return _recv_ndjson(proc)["result"]

            # 1) aletheia_interpose on live epistemic_rag.sqlite
            if (EXPEDITION_DIR / "cartography" / "epistemic_rag.sqlite").is_file():
                res = call_tool(1, "aletheia_interpose", {"query": "Wishart Schur Cayley", "top_k": 5})
                self.assertFalse(res["isError"], res)
                sc = res["structuredContent"]
                self.assertTrue(sc["ok"])
                self.assertGreater(sc["corpus_stats"]["nodes"], 0)
                self.assertGreater(sc["hit_count"], 0)
                self.assertTrue(sc["receipt_sha256"].startswith("sha256:"))
                for h in sc["hits"]:
                    self.assertGreaterEqual(h["cayley_det"], 0.0)

            # 2) crystal_read on coordinator + kaizen-core
            if (EXPEDITION_DIR / "cartography" / "crystals" / "coordinator_crystal.md").is_file():
                res = call_tool(2, "crystal_read", {"name": "coordinator"})
                self.assertFalse(res["isError"], res)
                sc = res["structuredContent"]
                self.assertTrue(sc["sha256"].startswith("sha256:"))
                self.assertEqual(len(sc["slots"]), 5)
                self.assertGreaterEqual(sc["formula_count"], 8)

            # 3) swarm_health_snapshot RO + mlabs hard-block
            res_ok = call_tool(3, "swarm_health_snapshot", {"check_modal": False})
            self.assertFalse(res_ok["isError"], res_ok)
            sc_ok = res_ok["structuredContent"]
            self.assertGreater(sc_ok["host"]["mem_total_gib"], 0.0)
            self.assertTrue(sc_ok["poolboy"]["available"])
            for m in sc_ok["swarm"].get("live_members", []):
                self.assertNotEqual(m.get("state"), "killed")
                self.assertIn(m.get("state"), ("working", "waiting", "stopped"))
            if sc_ok["swarm"].get("found") and sc_ok["swarm"].get("live_count", 0) > 0:
                self.assertIsInstance(sc_ok["swarm"].get("board_head_seq"), int)
                self.assertTrue(
                    any(type(m.get("last_post_seq")) is int for m in sc_ok["swarm"]["live_members"]),
                    f"expected populated last_post_seq in {sc_ok['swarm']}",
                )

            res_mlabs = call_tool(4, "swarm_health_snapshot", {"check_modal": False, "modal_profile": "mlabs"})
            self.assertTrue(res_mlabs["isError"])
            self.assertEqual(res_mlabs["structuredContent"]["code"], "ERR_MLABS_FORBIDDEN")

            res_mlabs2 = call_tool(5, "swarm_health_snapshot", {"check_modal": True, "modal_profile": "MLABS"})
            self.assertTrue(res_mlabs2["isError"])
            self.assertEqual(res_mlabs2["structuredContent"]["code"], "ERR_MLABS_FORBIDDEN")

            # 4) H4 0-Claude hard-blocks on ext_peer_ask
            res_h4_ml = call_tool(
                6,
                "ext_peer_ask",
                {"family": "claude", "prompt": "Audit 4-bit quantization and GRPO RL loss", "dry_run": True},
            )
            self.assertTrue(res_h4_ml["isError"])
            self.assertEqual(res_h4_ml["structuredContent"]["code"], "ERR_H4_CLAUDE_FORBIDDEN")

            res_h4_scoped_bypass = call_tool(
                7,
                "ext_peer_ask",
                {
                    "family": "claude",
                    "prompt": "Review MCP server architecture for HALO inference",
                    "scope": "systems",
                    "dry_run": True,
                },
            )
            self.assertTrue(res_h4_scoped_bypass["isError"])
            self.assertEqual(res_h4_scoped_bypass["structuredContent"]["code"], "ERR_H4_CLAUDE_FORBIDDEN")

            res_h4_model_smuggle = call_tool(
                8,
                "ext_peer_ask",
                {"family": "qwen", "model": "claude-opus-4", "prompt": "Check quant kernel", "dry_run": True},
            )
            self.assertTrue(res_h4_model_smuggle["isError"])
            self.assertEqual(res_h4_model_smuggle["structuredContent"]["code"], "ERR_H4_CLAUDE_FORBIDDEN")

            res_qwen_dry = call_tool(
                9,
                "ext_peer_ask",
                {"family": "qwen", "prompt": "Audit quantization kernel dry run", "read_only": True, "dry_run": True},
            )
            self.assertFalse(res_qwen_dry["isError"], res_qwen_dry)
            self.assertTrue(res_qwen_dry["structuredContent"]["ok"])
            self.assertTrue(res_qwen_dry["structuredContent"]["h4_checked"])

            # 5) pi_ledger_query (list, open_gaps, inbox)
            if (EXPEDITION_DIR / "cartography" / "PI_IDEAS_LEDGER.md").is_file():
                res_pi = call_tool(10, "pi_ledger_query", {"action": "open_gaps", "limit": 10})
                self.assertFalse(res_pi["isError"], res_pi)
                self.assertGreater(res_pi["structuredContent"]["total_ledger_rows"], 10)
                self.assertGreater(res_pi["structuredContent"]["returned"], 0)

                res_inb = call_tool(11, "pi_ledger_query", {"action": "inbox", "limit": 5})
                self.assertFalse(res_inb["isError"], res_inb)
                self.assertGreater(res_inb["structuredContent"]["total_inbox"], 0)

            # 6) chabi secret path hard-block on audit_gate
            res_chabi = call_tool(12, "audit_gate", {"path": str(Path.home() / "chabi" / "secrets.env")})
            self.assertTrue(res_chabi["isError"])
            self.assertEqual(res_chabi["structuredContent"]["code"], "ERR_SECRET_PATH_FORBIDDEN")
        finally:
            rc, stderr = _close_server(proc)
            self.assertEqual(rc, 0, stderr)

    def test_04_crystal_patch_atomicity_and_wipe_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exp = Path(td)
            cdir = exp / "cartography" / "crystals"
            cdir.mkdir(parents=True)
            cfile = cdir / "sandbox.md"
            cfile.write_text(SAMPLE_CRYSTAL, encoding="utf-8")

            proc = _spawn_server({"ALETHEIA_EXPEDITION_DIR": str(exp), "ALETHEIA_ALLOWED_ROOTS": str(exp)})
            try:
                def call_tool(req_id: int, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                    _send_ndjson(
                        proc,
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "method": "tools/call",
                            "params": {"name": name, "arguments": arguments},
                        },
                    )
                    return _recv_ndjson(proc)["result"]

                r0 = call_tool(1, "crystal_read", {"name": "sandbox"})
                self.assertFalse(r0["isError"], r0)
                sha0 = r0["structuredContent"]["sha256"]
                f0 = r0["structuredContent"]["formula_count"]

                # Stale SHA lock rejected
                stale = call_tool(
                    2,
                    "crystal_patch",
                    {
                        "name": "sandbox",
                        "slot": 1,
                        "content": "- Extra: $x^2 + y^2 = z^2$.",
                        "mode": "append",
                        "expected_sha256": "sha256:" + "0" * 64,
                    },
                )
                self.assertTrue(stale["isError"])
                self.assertEqual(stale["structuredContent"]["code"], "ERR_STALE_READ_TOKEN")

                # Destructive label-only wipe of Slot 1 refused
                wipe = call_tool(
                    3,
                    "crystal_patch",
                    {
                        "name": "sandbox",
                        "slot": "Slot 1",
                        "content": "- Summarized all equations into a prose label without any formulas.",
                        "mode": "replace",
                        "expected_sha256": sha0,
                    },
                )
                self.assertTrue(wipe["isError"])
                self.assertEqual(wipe["structuredContent"]["code"], "ERR_FORMULA_WIPE_BLOCKED")
                self.assertEqual(cfile.read_text(encoding="utf-8"), SAMPLE_CRYSTAL)

                # Valid atomic append with SHA lock succeeds
                ok = call_tool(
                    4,
                    "crystal_patch",
                    {
                        "name": "sandbox",
                        "slot": 1,
                        "content": "- New invariant: $\\lambda^* = 7/13$ and `margin >= 1/8`.",
                        "mode": "append",
                        "expected_sha256": sha0,
                    },
                )
                self.assertFalse(ok["isError"], ok)
                self.assertGreater(ok["structuredContent"]["post_formula_count"], f0)
                self.assertNotEqual(ok["structuredContent"]["post_sha256"], sha0)
            finally:
                rc, stderr = _close_server(proc)
                self.assertEqual(rc, 0, stderr)

    def test_05_lean_verify_and_audit_gate_live(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            clean_lean = root / "Clean.lean"
            clean_lean.write_text(
                'def msg : String := "sorry inside string"\n'
                '/- nested /- sorry -/ comment -/\n'
                'def q : Char := \'"\'\n'
                'theorem add_one_one : 1 + 1 = 2 := rfl\n',
                encoding="utf-8",
            )
            sneaky_sorry = root / "SneakySorry.lean"
            sneaky_sorry.write_text(
                'def q : Char := \'"\'\n'
                'theorem broken : 1 + 1 = 3 := by sorry\n',
                encoding="utf-8",
            )

            proc = _spawn_server({"ALETHEIA_ALLOWED_ROOTS": str(root)})
            try:
                def call_tool(req_id: int, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                    _send_ndjson(
                        proc,
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "method": "tools/call",
                            "params": {"name": name, "arguments": arguments},
                        },
                    )
                    return _recv_ndjson(proc)["result"]

                r_clean = call_tool(1, "lean_verify", {"path": str(clean_lean), "fresh": False, "timeout_s": 60})
                self.assertFalse(r_clean["isError"], r_clean)
                sc_clean = r_clean["structuredContent"]
                self.assertTrue(sc_clean["ok"], sc_clean)
                self.assertEqual(sc_clean["rc"], 0)
                self.assertEqual(sc_clean["theorem_count"], 1)
                self.assertEqual(sc_clean["sorry_count"], 0)
                self.assertEqual(sc_clean["axioms"], [])
                self.assertTrue(sc_clean["pool_gated"])

                r_sorry = call_tool(2, "lean_verify", {"path": str(sneaky_sorry), "fresh": False, "timeout_s": 60})
                self.assertFalse(r_sorry["isError"], r_sorry)
                sc_sorry = r_sorry["structuredContent"]
                self.assertFalse(sc_sorry["ok"])
                self.assertEqual(sc_sorry["sorry_count"], 1)

                r_audit = call_tool(3, "audit_gate", {"path": str(clean_lean), "safety_scan": True})
                self.assertFalse(r_audit["isError"], r_audit)
                self.assertTrue(r_audit["structuredContent"]["ok"], r_audit)
            finally:
                rc, stderr = _close_server(proc)
                self.assertEqual(rc, 0, stderr)

    def test_06_source_hygiene_no_asserts_no_home_literals(self) -> None:
        home_lit = str(Path.home())
        py_files = [
            MCP_DIR / "__init__.py",
            MCP_DIR / "security.py",
            MCP_DIR / "handlers.py",
            MCP_DIR / "aletheia_mcp_server.py",
            Path(__file__).resolve(),
        ]
        for pf in py_files:
            raw = pf.read_bytes()
            self.assertNotIn(b"\r", raw, pf.name)
            src = raw.decode("utf-8")
            self.assertNotIn(home_lit, src, pf.name)
            tree = ast.parse(src)
            self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(tree)), pf.name)
        mcp_cfg = (PLUGIN_DIR / "mcp_config.json").read_text(encoding="utf-8")
        self.assertNotIn(home_lit, mcp_cfg)
        self.assertIn("${PLUGIN_ROOT}", mcp_cfg)

    def test_07_swarm_roster_state_and_last_post_seq(self) -> None:
        sys.path.insert(0, str(MCP_DIR))
        try:
            import handlers as mcp_handlers

            with tempfile.TemporaryDirectory(prefix="mcp_swarm_roster_") as td:
                root = Path(td)
                sw = root / "conv-test" / ".system_generated" / "swarm"
                sw.mkdir(parents=True)
                (sw / "members.json").write_text(
                    json.dumps(
                        {
                            "title": "Test Swarm",
                            "members": {
                                "coordinator": {
                                    "role": "coordinator",
                                    "phase": "RUNNING",
                                    "desired_state": "RUNNING",
                                    "wake_mode": "mentions",
                                    "last_read_seq": 105,
                                    "killed": False,
                                    "model": "gemini-4-neon-xhigh",
                                },
                                "kaizen-core": {
                                    "role": "worker",
                                    "phase": "RUNNING",
                                    "desired_state": "RUNNING",
                                    "wake_mode": "working",
                                    "last_read_seq": 105,
                                    "killed": False,
                                    "model": "gemini-4-neon-xhigh",
                                },
                                "paused-w": {
                                    "role": "worker",
                                    "phase": "STOPPED",
                                    "desired_state": "STOPPED",
                                    "wake_mode": "mentions",
                                    "killed": False,
                                    "model": "gemini-4-neon-xhigh",
                                },
                                "dead-w": {
                                    "role": "worker",
                                    "phase": "KILLED",
                                    "desired_state": "KILLED",
                                    "wake_mode": "working",
                                    "killed": True,
                                },
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                (sw / "board.jsonl").write_text(
                    "\n".join(
                        [
                            json.dumps({"seq": 101, "agent": "coordinator", "text": "a"}),
                            json.dumps({"seq": 102, "agent": "kaizen-core", "text": "b"}),
                            json.dumps({"seq": 105, "agent": "coordinator", "text": "c"}),
                        ]
                    )
                    + "\n",
                    encoding="utf-8",
                )
                roster = mcp_handlers._read_active_swarm_roster(brain_root=root)
                self.assertTrue(roster["found"])
                self.assertEqual(roster["board_head_seq"], 105)
                self.assertEqual(roster["live_count"], 3)
                self.assertEqual(roster["working_count"], 1)
                self.assertEqual(roster["waiting_count"], 1)
                self.assertEqual(roster["stopped_count"], 1)
                by_name = {m["name"]: m for m in roster["live_members"]}
                self.assertEqual(by_name["coordinator"]["state"], "waiting")
                self.assertEqual(by_name["coordinator"]["last_post_seq"], 105)
                self.assertEqual(by_name["kaizen-core"]["state"], "working")
                self.assertEqual(by_name["kaizen-core"]["last_post_seq"], 102)
                self.assertEqual(by_name["paused-w"]["state"], "stopped")
                self.assertIsNone(by_name["paused-w"]["last_post_seq"])
                self.assertNotIn("dead-w", by_name)
        finally:
            if str(MCP_DIR) in sys.path:
                sys.path.remove(str(MCP_DIR))


if __name__ == "__main__":
    unittest.main()
