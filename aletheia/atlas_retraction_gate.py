"""Biconnected Open-Problem Atlas & Fail-Closed Retraction Propagation Gate.

Pure-stdlib, zero-float deterministic engine providing:
1. Canonical alias resolution with cycle detection and idempotence checks.
2. Graph normalization and edge deduplication.
3. Iterative Tarjan DFS for connected components, bridges, articulation points,
   and biconnected components (BCCs).
4. Fail-closed transitive retraction/quarantine propagation over dependency DAGs.
"""

from __future__ import annotations

COMPROMISED_STATUSES = frozenset({"RETRACTED", "QUARANTINED", "COMPROMISED"})
VALID_EPISTEMIC_STATUSES = frozenset(
    {"OPEN", "CONJECTURED", "PARTIAL", "FALSIFIED", "PROVED", "RETRACTED", "QUARANTINED", "COMPROMISED"}
)


def resolve_alias_canonical(node_id: str, alias_map: dict[str, str]) -> str:
    """Resolve node_id through alias_map with cycle detection and idempotence check."""
    if not isinstance(node_id, str) or not node_id:
        raise ValueError("node_id must be a non-empty string")
    seen: set[str] = set()
    cur = node_id
    while cur in alias_map:
        nxt = alias_map[cur]
        if not isinstance(nxt, str) or not nxt:
            raise ValueError(f"INVALID_ALIAS_TARGET: {cur} -> {nxt!r}")
        if nxt == cur:
            break
        if cur in seen:
            raise ValueError(f"ALIAS_CYCLE_DETECTED: {cur}")
        seen.add(cur)
        cur = nxt
    return cur


def normalize_atlas_graph(
    nodes: list[str],
    raw_edges: list[list[str] | tuple[str, str]],
    alias_map: dict[str, str],
) -> dict[str, object]:
    """Canonicalize nodes and edges via alias_map without dropping valid links."""
    if not nodes:
        raise ValueError("EMPTY_NODES")
    canon_nodes: list[str] = []
    canon_node_set: set[str] = set()
    for nid in nodes:
        cn = resolve_alias_canonical(nid, alias_map)
        if cn not in canon_node_set:
            canon_node_set.add(cn)
            canon_nodes.append(cn)

    canon_edges: list[tuple[str, str]] = []
    seen_edges: set[tuple[str, str]] = set()
    for edge in raw_edges:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            raise ValueError("INVALID_EDGE_TUPLE")
        u_raw, v_raw = edge[0], edge[1]
        u = resolve_alias_canonical(u_raw, alias_map)
        v = resolve_alias_canonical(v_raw, alias_map)
        if u not in canon_node_set or v not in canon_node_set:
            raise ValueError(f"UNRESOLVED_RAW_LINK: ({u_raw}, {v_raw}) -> ({u}, {v})")
        if u == v:
            continue
        pair = (u, v) if u < v else (v, u)
        if pair not in seen_edges:
            seen_edges.add(pair)
            canon_edges.append(pair)

    return {
        "nodes": sorted(canon_nodes),
        "edges": sorted(canon_edges),
        "raw_edge_count": len(raw_edges),
        "dedup_edge_count": len(canon_edges),
    }


def tarjan_biconnectivity(
    nodes: list[str],
    edges: list[tuple[str, str]],
) -> dict[str, object]:
    """Exact deterministic iterative Tarjan DFS for bridges, articulation points, and BCCs."""
    node_list = sorted(set(nodes))
    if not node_list:
        raise ValueError("EMPTY_GRAPH")
    adj: dict[str, list[str]] = {u: [] for u in node_list}
    for u, v in edges:
        if u not in adj or v not in adj:
            raise ValueError(f"DANGLING_EDGE: ({u}, {v})")
        if u != v:
            adj[u].append(v)
            adj[v].append(u)
    for u in adj:
        adj[u] = sorted(set(adj[u]))

    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    timer = 0
    bridges: list[tuple[str, str]] = []
    articulation_points: set[str] = set()
    edge_stack: list[tuple[str, str]] = []
    bccs: list[list[str]] = []
    components = 0

    for root in node_list:
        if root in disc:
            continue
        components += 1
        timer += 1
        disc[root] = timer
        low[root] = timer
        if not adj[root]:
            bccs.append([root])
            continue
        # Explicit stack frames: [node, parent, neighbor_idx, child_count]
        stack: list[list[object]] = [[root, None, 0, 0]]
        while stack:
            frame = stack[-1]
            u = str(frame[0])
            parent = frame[1]
            idx = int(frame[2])  # type: ignore[arg-type]
            child_count = int(frame[3])  # type: ignore[arg-type]
            neighbors = adj[u]
            if idx < len(neighbors):
                v = neighbors[idx]
                frame[2] = idx + 1
                if v not in disc:
                    frame[3] = child_count + 1
                    edge_stack.append((u, v))
                    timer += 1
                    disc[v] = timer
                    low[v] = timer
                    stack.append([v, u, 0, 0])
                elif v != parent and disc[v] < disc[u]:
                    edge_stack.append((u, v))
                    if disc[v] < low[u]:
                        low[u] = disc[v]
            else:
                stack.pop()
                if parent is not None:
                    p_str = str(parent)
                    if low[u] < low[p_str]:
                        low[p_str] = low[u]
                    if low[u] > disc[p_str]:
                        pair = (p_str, u) if p_str < u else (u, p_str)
                        bridges.append(pair)
                    p_frame = stack[-1]
                    p_parent = p_frame[1]
                    p_children = int(p_frame[3])  # type: ignore[arg-type]
                    if (p_parent is None and p_children > 1) or (
                        p_parent is not None and low[u] >= disc[p_str]
                    ):
                        articulation_points.add(p_str)
                    if low[u] >= disc[p_str]:
                        comp_verts: set[str] = set()
                        while edge_stack:
                            e_u, e_v = edge_stack.pop()
                            comp_verts.add(e_u)
                            comp_verts.add(e_v)
                            if (e_u, e_v) == (p_str, u):
                                break
                        bccs.append(sorted(comp_verts))

    is_connected = components == 1
    is_biconnected = (
        is_connected
        and len(node_list) >= 3
        and len(bridges) == 0
        and len(articulation_points) == 0
    )
    return {
        "components": components,
        "is_connected": is_connected,
        "bridges": sorted(set(bridges)),
        "articulation_points": sorted(articulation_points),
        "bcc_count": len(bccs),
        "is_biconnected": is_biconnected,
    }


def propagate_retractions(
    status_map: dict[str, str],
    deps_map: dict[str, list[str] | tuple[str, ...]],
) -> dict[str, object]:
    """Fail-closed transitive retraction/quarantine propagation."""
    for nid, st in status_map.items():
        if st not in VALID_EPISTEMIC_STATUSES:
            raise ValueError(f"INVALID_EPISTEMIC_STATUS: {nid} -> {st}")
    for nid, deps in deps_map.items():
        if nid not in status_map:
            raise ValueError(f"UNKNOWN_NODE_IN_DEPS: {nid}")
        for d in deps:
            if d not in status_map:
                raise ValueError(f"UNKNOWN_DEPENDENCY: {nid} -> {d}")

    effective: dict[str, str] = {}
    compromised_roots: dict[str, list[str]] = {}
    for nid in sorted(status_map.keys()):
        visited: set[str] = set()
        stack = [nid]
        bad_roots: set[str] = set()
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            if status_map[cur] in COMPROMISED_STATUSES:
                bad_roots.add(cur)
            for dep in deps_map.get(cur, ()):
                if dep not in visited:
                    stack.append(dep)
        if bad_roots:
            effective[nid] = "COMPROMISED"
            compromised_roots[nid] = sorted(bad_roots)
        else:
            effective[nid] = status_map[nid]
            compromised_roots[nid] = []
    return {
        "effective_status": effective,
        "compromised_roots": compromised_roots,
    }


def evaluate_atlas_retraction_gate(
    nodes: list[str],
    raw_edges: list[list[str] | tuple[str, str]],
    alias_map: dict[str, str],
    status_map: dict[str, str],
    deps_map: dict[str, list[str] | tuple[str, ...]],
) -> dict[str, object]:
    """Run canonical alias-dedup, Tarjan biconnectivity, and retraction propagation."""
    norm = normalize_atlas_graph(nodes, raw_edges, alias_map)
    topo = tarjan_biconnectivity(norm["nodes"], norm["edges"])  # type: ignore[arg-type]
    retraction = propagate_retractions(status_map, deps_map)
    eff = retraction["effective_status"]
    compromised_nodes = sorted(
        k for k, v in eff.items() if v in COMPROMISED_STATUSES  # type: ignore[union-attr]
    )
    return {
        "normalized": norm,
        "biconnectivity": topo,
        "retraction": retraction,
        "compromised_nodes": compromised_nodes,
        "gate_passed": bool(topo["is_connected"]) and len(compromised_nodes) == 0,
    }
