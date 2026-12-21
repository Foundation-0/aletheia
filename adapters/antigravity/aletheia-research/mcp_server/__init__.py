"""Ground-up stdlib-only local Stdio MCP server (`aletheia-mcp`) for `aletheia-research`.

Synthesizes proof-carrying receipts (`mcproof`), read-before-write SHA locks and
fail-closed confinement (`siliconcordat/mde`), dual NDJSON/Content-Length framing
and honest capability reporting (`ethos`/`soko`), and progressive context economy
(`Moissanite-Labs/MDE`). Zero third-party dependencies, zero bare asserts.
"""

from __future__ import annotations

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
