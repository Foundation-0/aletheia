#!/usr/bin/env python3
"""Ground-up local Stdio MCP server (`aletheia-mcp`) for Antigravity (`aletheia-research`).

Pure Python 3 stdlib JSON-RPC 2.0 over stdio:
  - Runs cleanly under `/usr/bin/python3 -I -B` (`<50ms` cold startup, zero venv/PyTorch deps).
  - Supports both MCP standard newline-delimited JSON-RPC AND `Content-Length` framed stdio.
  - Exposes 8 proof-carrying tools + 5 read-only resources (`aletheia://...`).
  - Hard-enforces H4 (0-Claude on ML/RL/quant/inference/HALO/Meta/arch/WSP/MCP),
    zero-tolerance `mlabs` block, path confinement (`O_NOFOLLOW`), and Mind Crystal
    formula-survival verification.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, BinaryIO

# Ensure sibling modules resolve even under `python3 -I -B` isolated mode
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

MCP_SERVER_NAME = "aletheia-mcp"
MCP_SERVER_VERSION = "1.0.0"
META_NAMESPACE = "org.foundation0/aletheia-mcp"
SUPPORTED_PROTOCOLS = (
    "2024-11-05",
    "2025-03-26",
    "2025-06-18",
    "2025-11-25",
    "2026-07-28",
)
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_JSON_DEPTH = 32

_HANDLERS_MOD: Any = None
_SECURITY_MOD: Any = None

_RESOURCES_CATALOG: list[dict[str, str]] = [
    {
        "uri": "aletheia://crystals/coordinator",
        "name": "Coordinator Mind Crystal",
        "description": "Hot-Cache 5-slot executive & scientific Mind Crystal for @coordinator.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "aletheia://crystals/kaizen-core",
        "name": "Kaizen-Core Mind Crystal",
        "description": "Hot-Cache 5-slot deep synthesis Mind Crystal for @kaizen-core.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "aletheia://ledgers/pi-ideas",
        "name": "PI Ideas & Living Horizon Ledger",
        "description": "Canonical LPI-* & HWI-* PI ideas audit and active horizon ledger.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "aletheia://ledgers/credits",
        "name": "Compute & API Credits Ledger",
        "description": "Verified compute/API budget ledger (zero-spend default, Modal ahraz-arifuddin only).",
        "mimeType": "text/markdown",
    },
    {
        "uri": "aletheia://ledgers/recovery-map",
        "name": "Recovery & Convergence Map",
        "description": "Rescued proofs, cross-track convergences, and stranded PR recovery map.",
        "mimeType": "text/markdown",
    },
]


class _FrameParseError(ValueError):
    pass


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise _FrameParseError(f"ERR_DUPLICATE_JSON_KEY: Duplicate JSON object key: {k!r}")
        out[k] = v
    return out


def _reject_nonfinite(tok: str) -> Any:
    raise _FrameParseError(f"ERR_NONFINITE_JSON: Non-finite JSON constant rejected: {tok!r}")


def _loads_strict_json_fast(raw: bytes) -> Any:
    if len(raw) > MAX_JSON_BYTES:
        raise _FrameParseError(f"ERR_PAYLOAD_TOO_LARGE: JSON payload exceeds {MAX_JSON_BYTES} bytes")
    val = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_reject_dup_keys,
        parse_constant=_reject_nonfinite,
    )
    stack: list[tuple[Any, int]] = [(val, 1)]
    while stack:
        cur, depth = stack.pop()
        if depth > MAX_JSON_DEPTH:
            raise _FrameParseError(f"ERR_JSON_DEPTH_EXCEEDED: JSON nesting exceeds max depth {MAX_JSON_DEPTH}")
        if isinstance(cur, dict):
            for v in cur.values():
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
        elif isinstance(cur, list):
            for v in cur:
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
    return val


def _get_handlers() -> tuple[Any, Any]:
    global _HANDLERS_MOD, _SECURITY_MOD
    if _HANDLERS_MOD is None or _SECURITY_MOD is None:
        import handlers as _h  # noqa: PLC0415
        import security as _s  # noqa: PLC0415

        _HANDLERS_MOD = _h
        _SECURITY_MOD = _s
    return _HANDLERS_MOD, _SECURITY_MOD


SERVER_INFO: dict[str, str] = {
    "name": MCP_SERVER_NAME,
    "version": MCP_SERVER_VERSION,
}

SERVER_INSTRUCTIONS = (
    "Aletheia Research local Stdio MCP server (`aletheia-mcp`): proof-carrying tools for "
    "epistemic RAG + S^15 Cayley-Menger interposition (`aletheia_interpose`), formula-guarded "
    "Hot-Cache Mind Crystals (`crystal_read`, `crystal_patch`), poolboy-gated Lean 4 verification "
    "(`lean_verify`), H4-enforced external peer delegation (`ext_peer_ask`), live host/poolboy/swarm "
    "telemetry (`swarm_health_snapshot`, zero-tolerance mlabs block), PI ledger querying "
    "(`pi_ledger_query`), and deterministic audit gating (`audit_gate`), plus 5 read-only "
    "`aletheia://` resources."
)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "aletheia_interpose",
        "title": "Query Epistemic RAG & S^15 Cayley-Menger Operator Interposition",
        "description": (
            "Query cartography/epistemic_rag.sqlite via FTS5 + exact operator/obstruction tags + "
            "pure-Python SO(16)-invariant 3-body Cayley-Menger triangle Gram similarity, returning "
            "ranked hits, 1-hop graph neighbors, and local file:line pointers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Operator, obstruction, or mathematical query string."},
                "top_k": {"type": "integer", "default": 5, "minimum": 1, "maximum": 25},
                "use_caelis_cli": {"type": "boolean", "default": False},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "crystal_read",
        "title": "Read Hot-Cache Mind Crystal & Mint SHA-256 Read Lock",
        "description": (
            "Read a 5-slot Mind Crystal from cartography/crystals/<name>.md (e.g. 'coordinator' or "
            "'kaizen-core') with SHA-256 read lock, slot breakdown, and formula-survival health."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Crystal identifier (e.g. 'coordinator', 'kaizen-core')."},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "crystal_patch",
        "title": "Atomically Patch Mind Crystal Slot with Formula-Survival Gate",
        "description": (
            "Atomically append or replace content in Slot 1..5 of cartography/crystals/<name>.md. "
            "Supports read-before-write expected_sha256 lock and refuses destructive label-only wipes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Crystal identifier (e.g. 'coordinator', 'kaizen-core')."},
                "slot": {"oneOf": [{"type": "integer", "minimum": 1, "maximum": 5}, {"type": "string"}]},
                "content": {"type": "string", "description": "LF-only Markdown content to append or replace."},
                "mode": {"type": "string", "enum": ["append", "replace"], "default": "append"},
                "expected_sha256": {"type": "string", "description": "Optional sha256:<hex> from crystal_read."},
            },
            "required": ["name", "slot", "content"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "idempotentHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "lean_verify",
        "title": "Verify Lean 4 File or Lake Project via Poolboy & Leanchecker",
        "description": (
            "Run static comment/string-stripped Lean 4 audit plus poolboy-gated (--pool lean, max 2) "
            "`lake build` / `lean` and optional `leanchecker --fresh`, returning a proof-carrying JSON cert."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Confined path to a .lean file or Lake project directory."},
                "fresh": {"type": "boolean", "default": True},
                "timeout_s": {"type": "integer", "default": 120, "minimum": 5, "maximum": 300},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "ext_peer_ask",
        "title": "Delegate to External CLI Peer with Hard-Coded H4 & Poolboy Gate",
        "description": (
            "Invoke scripts/ext_worker_run.py gated by Erlang --pool ext-cli:3 and hard-coded H4 "
            "(0-Claude on ML/RL/quant/inference/HALO/Meta/arch/WSP/MCP). Defaults to read-only audit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "family": {
                    "type": "string",
                    "enum": ["qwen", "devin", "vibe", "muse", "opencode", "hermes", "commandcode", "claude"],
                },
                "prompt": {"type": "string", "description": "Task prompt to dispatch to external peer CLI."},
                "read_only": {"type": "boolean", "default": True},
                "timeout_s": {"type": "integer", "default": 300, "minimum": 10, "maximum": 600},
                "model": {"type": "string"},
                "scope": {"type": "string", "enum": ["pure-lean", "lean", "ui", "systems"]},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["family", "prompt"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "idempotentHint": False, "openWorldHint": True},
    },
    {
        "name": "swarm_health_snapshot",
        "title": "Inspect Host RAM, Poolboy Locks, Active Swarm Roster & Modal Status",
        "description": (
            "Return structured JSON of host MemAvailable/loadavg, poolboy lock slots, live active "
            "swarm members (killed!=true only), and optional read-only Modal app list on "
            "`ahraz-arifuddin` ONLY (hard-blocks `mlabs`)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "check_modal": {"type": "boolean", "default": False},
                "modal_profile": {"type": "string", "default": "ahraz-arifuddin"},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "pi_ledger_query",
        "title": "Query PI Ideas Ledger & PI Inbox",
        "description": (
            "Structured query over cartography/PI_IDEAS_LEDGER.md (LPI-* and HWI-* items, open gaps) "
            "and cartography/PI_INBOX.jsonl."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "open_gaps", "inbox"], "default": "list"},
                "limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 100},
                "query": {"type": "string", "description": "Optional case-insensitive filter substring."},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "audit_gate",
        "title": "Run Deterministic `aletheia audit-check` Gate",
        "description": (
            "Invoke `$HOME/.local/bin/aletheia audit-check --json` on a confined path (with optional "
            "--safety-scan and --lean-audit) and return a structured JSON verdict with receipt digest."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Confined file or directory path to audit."},
                "safety_scan": {"type": "boolean", "default": True},
                "lean_audit": {"type": "boolean", "default": False},
                "timeout_s": {"type": "integer", "default": 60, "minimum": 5, "maximum": 180},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
    },
]

_TOOL_NAMES = frozenset(t["name"] for t in TOOLS)


def _validate_tool_args_schema(tool_name: str, tool_args: Any, err_cls: Any) -> dict[str, Any]:
    if not isinstance(tool_args, dict):
        raise err_cls("ERR_INVALID_ARGS", "`arguments` must be a JSON object")
    spec = next((t for t in TOOLS if t["name"] == tool_name), None)
    if spec is None:
        raise err_cls("ERR_UNKNOWN_TOOL", f"Unknown tool: {tool_name!r}")
    schema = spec.get("inputSchema", {})
    allowed_props = set((schema.get("properties") or {}).keys())
    if schema.get("additionalProperties") is False:
        extra = sorted(set(tool_args.keys()) - allowed_props)
        if extra:
            raise err_cls("ERR_UNEXPECTED_ARGS", f"Unexpected argument keys for {tool_name}: {extra}")
    for req in schema.get("required") or []:
        if req not in tool_args:
            raise err_cls("ERR_MISSING_ARG", f"Missing required argument {req!r} for {tool_name}")
    return tool_args


def handle_jsonrpc_message(msg: Any) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 request or notification; return None for notifications."""
    if not isinstance(msg, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid Request: expected JSON object"},
        }

    method = msg.get("method")
    has_id = "id" in msg
    msg_id = msg.get("id")
    params = msg.get("params")
    if params is None:
        params = {}

    # Notifications carry no id (or null id for notifications/*) and must emit no response.
    if not has_id or (msg_id is None and isinstance(method, str) and method.startswith("notifications/")):
        return None

    if not isinstance(method, str) or not method:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32600, "message": "Invalid Request: missing string method"},
        }

    if not isinstance(params, dict):
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32602, "message": "Invalid params: expected JSON object"},
        }

    if method == "initialize":
        req_ver = params.get("protocolVersion", "2025-03-26")
        neg_ver = req_ver if req_ver in SUPPORTED_PROTOCOLS else "2025-03-26"
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": neg_ver,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": SERVER_INFO,
                "instructions": SERVER_INSTRUCTIONS,
                "_meta": {
                    META_NAMESPACE: {
                        "profile": "aletheia-mcp-v1",
                        "read_before_write_crystal_lock": True,
                        "h4_0_claude_enforced": True,
                        "mlabs_hard_blocked": True,
                        "poolboy_gated": True,
                        "stdlib_only": True,
                    }
                },
            },
        }

    if method == "server/discover":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersions": list(SUPPORTED_PROTOCOLS),
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": SERVER_INFO,
                "instructions": SERVER_INSTRUCTIONS,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name")
        if not isinstance(tool_name, str) or tool_name not in _TOOL_NAMES:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": f"Unknown tool: {tool_name!r}"},
            }
        tool_args = params.get("arguments")
        if tool_args is None:
            tool_args = {}
        h_mod, s_mod = _get_handlers()
        try:
            validated_args = _validate_tool_args_schema(tool_name, tool_args, s_mod.McpToolError)
            payload = h_mod.TOOL_DISPATCH[tool_name](validated_args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2, sort_keys=True)}],
                    "structuredContent": payload,
                    "isError": False,
                },
            }
        except s_mod.McpToolError as exc:
            err_payload = exc.to_payload(tool_name)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(err_payload, indent=2, sort_keys=True)}],
                    "structuredContent": err_payload,
                    "isError": True,
                },
            }
        except Exception as exc:  # noqa: BLE001
            err_payload = {
                "ok": False,
                "code": "ERR_INTERNAL",
                "error": f"{type(exc).__name__}: {exc}",
                "tool": tool_name,
            }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(err_payload, indent=2, sort_keys=True)}],
                    "structuredContent": err_payload,
                    "isError": True,
                },
            }

    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"resources": _RESOURCES_CATALOG}}

    if method == "resources/read":
        uri = params.get("uri", "")
        if not isinstance(uri, str) or not uri:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": "Missing string `uri`"}}
        h_mod, s_mod = _get_handlers()
        try:
            content = h_mod.read_resource_uri(uri)
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"contents": [content]}}
        except KeyError as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": str(exc)}}
        except s_mod.McpToolError as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}}

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method!r}"},
    }


def read_next_message(stream: BinaryIO) -> tuple[Any, bool] | None:
    """Read either newline-delimited JSON-RPC (MCP stdio standard) or Content-Length framed JSON-RPC."""
    while True:
        line = stream.readline(MAX_JSON_BYTES + 1)
        if not line:
            return None
        if len(line) > MAX_JSON_BYTES:
            raise _FrameParseError(f"ERR_PAYLOAD_TOO_LARGE: Input frame exceeds {MAX_JSON_BYTES} bytes")
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            try:
                length = int(stripped.split(b":", 1)[1].strip())
            except ValueError as exc:
                raise _FrameParseError("ERR_INVALID_HEADER: Malformed Content-Length header") from exc
            if length <= 0 or length > MAX_JSON_BYTES:
                raise _FrameParseError(f"ERR_PAYLOAD_TOO_LARGE: Content-Length {length} out of bounds")
            while True:
                hdr = stream.readline(8192)
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            if len(body) != length:
                raise _FrameParseError(f"ERR_TRUNCATED_FRAME: Expected {length} bytes, got {len(body)}")
            return _loads_strict_json_fast(body), True
        return _loads_strict_json_fast(stripped), False


def write_message(stream: BinaryIO, payload: Any, use_content_length: bool = False) -> None:
    encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    if use_content_length:
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stream.write(header + encoded)
    else:
        stream.write(encoded + b"\n")
    stream.flush()


def serve_stdio(stdin_bin: BinaryIO | None = None, stdout_bin: BinaryIO | None = None) -> int:
    in_s = stdin_bin if stdin_bin is not None else sys.stdin.buffer
    out_s = stdout_bin if stdout_bin is not None else sys.stdout.buffer
    while True:
        try:
            item = read_next_message(in_s)
        except _FrameParseError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            write_message(out_s, err, False)
            continue
        except Exception as exc:  # noqa: BLE001
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            write_message(out_s, err, False)
            continue
        if item is None:
            break
        msg, use_cl = item
        if isinstance(msg, list):
            if not msg:
                write_message(
                    out_s,
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Empty batch"}},
                    use_cl,
                )
                continue
            replies = [r for sub in msg if (r := handle_jsonrpc_message(sub)) is not None]
            if replies:
                write_message(out_s, replies, use_cl)
        else:
            reply = handle_jsonrpc_message(msg)
            if reply is not None:
                write_message(out_s, reply, use_cl)
    return 0


def main() -> int:
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
