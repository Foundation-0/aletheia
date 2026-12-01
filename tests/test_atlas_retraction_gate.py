"""Tests and independent BFS oracle parity for atlas_retraction_gate."""

from __future__ import annotations

import ast
import itertools
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia.atlas_retraction_gate import (
    evaluate_atlas_retraction_gate,
    normalize_atlas_graph,
    propagate_retractions,
    resolve_alias_canonical,
    tarjan_biconnectivity,
)


def _oracle_bfs_components(
    nodes: list[str],
    edges: list[tuple[str, str]],
    skip_edge: tuple[str, str] | None = None,
    skip_node: str | None = None,
) -> int:
    active = [u for u in nodes if u != skip_node]
    if not active:
        return 0
    adj: dict[str, list[str]] = {u: [] for u in active}
    for u, v in edges:
        if u == skip_node or v == skip_node:
            continue
        if skip_edge is not None:
            e = (u, v) if u < v else (v, u)
            if e == skip_edge:
                continue
        adj[u].append(v)
        adj[v].append(u)
    seen: set[str] = set()
    comps = 0
    for start in active:
        if start in seen:
            continue
        comps += 1
        queue = [start]
        seen.add(start)
        idx = 0
        while idx < len(queue):
            cur = queue[idx]
            idx += 1
            for nxt in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
    return comps


def _oracle_biconnectivity(nodes: list[str], edges: list[tuple[str, str]]) -> dict[str, object]:
    node_set = sorted(set(nodes))
    base_comps = _oracle_bfs_components(node_set, edges)
    bridges: list[tuple[str, str]] = []
    seen_edges: set[tuple[str, str]] = set()
    for u, v in edges:
        if u == v:
            continue
        e = (u, v) if u < v else (v, u)
        if e in seen_edges:
            continue
        seen_edges.add(e)
        if _oracle_bfs_components(node_set, edges, skip_edge=e) > base_comps:
            bridges.append(e)
    aps = [
        u
        for u in node_set
        if _oracle_bfs_components(node_set, edges, skip_node=u) > base_comps
    ]
    return {
        "components": base_comps,
        "bridges": sorted(bridges),
        "articulation_points": sorted(aps),
        "is_biconnected": (
            base_comps == 1
            and len(node_set) >= 3
            and len(bridges) == 0
            and len(aps) == 0
        ),
    }


def _oracle_bcc_count(nodes: list[str], edges: list[tuple[str, str]]) -> int:
    """Brute-force BCC count: union edges sharing any enumerated simple cycle.

    Independent of Tarjan/lowlink: two edges are in the same biconnected
    component iff they are equal or lie on a common simple cycle; each
    isolated vertex is its own component (matching `tarjan_biconnectivity`).
    """
    canon_edges = sorted({(u, v) if u < v else (v, u) for u, v in edges if u != v})
    edge_set = set(canon_edges)
    parent = list(range(len(canon_edges)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    node_list = sorted(set(nodes))
    for k in range(3, len(node_list) + 1):
        for cyc in itertools.permutations(node_list, k):
            cyc_edges = []
            ok = True
            for i in range(k):
                u, v = cyc[i], cyc[(i + 1) % k]
                e = (u, v) if u < v else (v, u)
                if e not in edge_set:
                    ok = False
                    break
                cyc_edges.append(canon_edges.index(e))
            if ok:
                for idx in cyc_edges[1:]:
                    union(cyc_edges[0], idx)
    edge_classes = len({find(i) for i in range(len(canon_edges))})
    touched = {n for e in canon_edges for n in e}
    isolated = len([n for n in node_list if n not in touched])
    return edge_classes + isolated


def _oracle_retraction_check(
    status_map: dict[str, str],
    deps_map: dict[str, list[str]],
) -> dict[str, str]:
    compromised = {
        nid
        for nid, st in status_map.items()
        if st in ("RETRACTED", "QUARANTINED", "COMPROMISED")
    }
    changed = True
    while changed:
        changed = False
        for nid, deps in deps_map.items():
            if nid not in compromised and any(d in compromised for d in deps):
                compromised.add(nid)
                changed = True
    return {
        nid: ("COMPROMISED" if nid in compromised else status_map[nid])
        for nid in status_map
    }


class TestAtlasRetractionGate(unittest.TestCase):
    def test_zero_floats_in_engine(self) -> None:
        src = (ROOT / "aletheia" / "atlas_retraction_gate.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Float literal forbidden: {node.value!r}")
            if isinstance(node, ast.Name) and node.id == "float":
                self.fail("float() reference forbidden")

    def test_alias_normalization_and_idempotence(self) -> None:
        alias_map = {"a1": "a", "a2": "a1", "b1": "b", "c": "c"}
        self.assertEqual(resolve_alias_canonical("a2", alias_map), "a")
        self.assertEqual(resolve_alias_canonical("a", alias_map), "a")
        self.assertEqual(resolve_alias_canonical("c", alias_map), "c")
        norm = normalize_atlas_graph(
            ["a2", "a1", "a", "b1", "b", "c"],
            [["a2", "b1"], ["a1", "b"], ["b", "c"], ["c", "a"], ["a", "a1"]],
            alias_map,
        )
        self.assertEqual(norm["nodes"], ["a", "b", "c"])
        self.assertEqual(norm["edges"], [("a", "b"), ("a", "c"), ("b", "c")])
        self.assertEqual(norm["raw_edge_count"], 5)
        self.assertEqual(norm["dedup_edge_count"], 3)

    def test_tarjan_vs_oracle_biconnected_and_bridges(self) -> None:
        nodes = ["a", "b", "c"]
        edges = [("a", "b"), ("b", "c"), ("a", "c")]
        t_res = tarjan_biconnectivity(nodes, edges)
        o_res = _oracle_biconnectivity(nodes, edges)
        self.assertTrue(t_res["is_biconnected"])
        self.assertEqual(t_res["bridges"], o_res["bridges"])
        self.assertEqual(t_res["articulation_points"], o_res["articulation_points"])
        self.assertEqual(t_res["components"], 1)
        self.assertEqual(t_res["bcc_count"], 1)
        self.assertEqual(t_res["bcc_count"], _oracle_bcc_count(nodes, edges))

        nodes2 = ["a", "b", "c", "d"]
        edges2 = [("a", "b"), ("b", "c"), ("c", "d"), ("b", "d")]
        t2 = tarjan_biconnectivity(nodes2, edges2)
        o2 = _oracle_biconnectivity(nodes2, edges2)
        self.assertFalse(t2["is_biconnected"])
        self.assertEqual(t2["bridges"], [("a", "b")])
        self.assertEqual(t2["articulation_points"], ["b"])
        self.assertEqual(t2["bridges"], o2["bridges"])
        self.assertEqual(t2["articulation_points"], o2["articulation_points"])
        self.assertEqual(t2["bcc_count"], 2)
        self.assertEqual(t2["bcc_count"], _oracle_bcc_count(nodes2, edges2))

        t3 = tarjan_biconnectivity(["a", "b", "c"], [("a", "b")])
        o3 = _oracle_biconnectivity(["a", "b", "c"], [("a", "b")])
        self.assertEqual(t3["components"], 2)
        self.assertEqual(t3["components"], o3["components"])
        self.assertEqual(t3["bridges"], o3["bridges"])
        self.assertFalse(t3["is_connected"])

        bowtie_nodes = ["a", "b", "c", "d", "e"]
        bowtie_edges = [("a", "b"), ("b", "c"), ("a", "c"), ("c", "d"), ("d", "e"), ("c", "e")]
        tb = tarjan_biconnectivity(bowtie_nodes, bowtie_edges)
        ob = _oracle_biconnectivity(bowtie_nodes, bowtie_edges)
        self.assertEqual(tb["bridges"], [])
        self.assertEqual(tb["articulation_points"], ["c"])
        self.assertEqual(tb["articulation_points"], ob["articulation_points"])
        self.assertFalse(tb["is_biconnected"])

    def test_retraction_propagation_parity_and_gate(self) -> None:
        status_map = {
            "root_bad": "RETRACTED",
            "root_q": "QUARANTINED",
            "root_ok": "PROVED",
            "mid": "PROVED",
            "leaf": "PROVED",
            "clean_leaf": "PARTIAL",
        }
        deps_map = {
            "root_bad": [],
            "root_q": [],
            "root_ok": [],
            "mid": ["root_bad"],
            "leaf": ["mid", "root_ok"],
            "clean_leaf": ["root_ok"],
        }
        res = propagate_retractions(status_map, deps_map)
        o_res = _oracle_retraction_check(status_map, deps_map)
        self.assertEqual(res["effective_status"], o_res)
        self.assertEqual(res["effective_status"]["leaf"], "COMPROMISED")
        self.assertEqual(res["compromised_roots"]["leaf"], ["root_bad"])
        self.assertEqual(res["effective_status"]["clean_leaf"], "PARTIAL")

        gate = evaluate_atlas_retraction_gate(
            list(status_map.keys()),
            [("root_bad", "mid"), ("mid", "leaf"), ("leaf", "clean_leaf"), ("clean_leaf", "root_ok"), ("root_ok", "root_q"), ("root_q", "root_bad")],
            {},
            status_map,
            deps_map,
        )
        self.assertFalse(gate["gate_passed"])
        self.assertEqual(gate["compromised_nodes"], ["leaf", "mid", "root_bad", "root_q"])

    def test_must_fail_controls(self) -> None:
        with self.assertRaises(ValueError):
            resolve_alias_canonical("x", {"x": "y", "y": "x"})
        with self.assertRaises(ValueError):
            tarjan_biconnectivity([], [])
        with self.assertRaises(ValueError):
            tarjan_biconnectivity(["a", "b"], [("a", "missing")])
        with self.assertRaises(ValueError):
            propagate_retractions({"n1": "BOGUS"}, {"n1": []})
        with self.assertRaises(ValueError):
            propagate_retractions({"n1": "PROVED"}, {"n1": ["missing"]})


class TestCrossModelReview142(unittest.TestCase):
    TRI_NODES = ["a", "b", "c"]
    TRI_EDGES = [("a", "b"), ("b", "c"), ("a", "c")]

    def test_bcc_count_bruteforce_oracle_parity(self) -> None:
        cases = [
            (["a", "b", "c"], [("a", "b"), ("b", "c"), ("a", "c")]),
            (["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("c", "d")]),
            (["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a"), ("a", "c")]),
            (["a", "b", "c", "d", "e"], [("a", "b"), ("b", "c"), ("a", "c"), ("c", "d"), ("d", "e"), ("c", "e")]),
            (["a", "b", "c"], [("a", "b")]),
            (["a"], []),
            (["a", "b"], [("a", "b")]),
        ]
        for nodes, edges in cases:
            t_res = tarjan_biconnectivity(nodes, edges)
            self.assertEqual(t_res["bcc_count"], _oracle_bcc_count(nodes, edges), (nodes, edges))

    def test_dependency_cycles_must_fail(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            propagate_retractions(
                {"a": "OPEN", "b": "OPEN"}, {"a": ["b"], "b": ["a"]}
            )
        self.assertIn("DEPENDENCY_CYCLE_DETECTED", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            propagate_retractions({"a": "OPEN"}, {"a": ["a"]})
        self.assertIn("DEPENDENCY_CYCLE_DETECTED", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            propagate_retractions(
                {"a": "OPEN", "b": "OPEN", "c": "RETRACTED"},
                {"a": ["b"], "b": ["c"], "c": ["a"]},
            )
        self.assertIn("DEPENDENCY_CYCLE_DETECTED", str(ctx.exception))

    def test_alias_self_loop_idempotence(self) -> None:
        self.assertEqual(resolve_alias_canonical("c", {"c": "c"}), "c")
        once = resolve_alias_canonical("a2", {"a2": "a1", "a1": "a", "a": "a"})
        self.assertEqual(resolve_alias_canonical(once, {"a2": "a1", "a1": "a", "a": "a"}), once)
        norm = normalize_atlas_graph(["c", "a", "b"], [["c", "a"], ["a", "b"], ["b", "c"]], {"c": "c"})
        self.assertEqual(norm["nodes"], ["a", "b", "c"])

    def test_unknown_node_in_deps_must_fail(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            propagate_retractions({"a": "OPEN"}, {"ghost": ["a"]})
        self.assertIn("UNKNOWN_NODE_IN_DEPS", str(ctx.exception))

    def test_empty_partial_unknown_status_map_gate_must_fail(self) -> None:
        full = {"a": "OPEN", "b": "OPEN", "c": "OPEN"}
        for bad_status, fragment in (
            ({}, "STATUS_MAP_MISSING_NODES"),
            ({"a": "OPEN"}, "STATUS_MAP_MISSING_NODES"),
            ({"a": "OPEN", "b": "OPEN", "c": "OPEN", "ghost": "OPEN"}, "STATUS_MAP_UNKNOWN_NODES"),
        ):
            with self.assertRaises(ValueError) as ctx:
                evaluate_atlas_retraction_gate(
                    self.TRI_NODES, list(self.TRI_EDGES), {}, bad_status, {}
                )
            self.assertIn(fragment, str(ctx.exception))
        ok = evaluate_atlas_retraction_gate(self.TRI_NODES, list(self.TRI_EDGES), {}, full, {})
        self.assertTrue(ok["gate_passed"])

    def test_biconnected_gate_enforced_by_default(self) -> None:
        nodes = ["a", "b", "c", "d"]
        edges = [("a", "b"), ("b", "c"), ("c", "d"), ("b", "d")]  # connected, not biconnected
        status = {n: "OPEN" for n in nodes}
        gate = evaluate_atlas_retraction_gate(nodes, edges, {}, status, {})
        self.assertTrue(gate["biconnectivity"]["is_connected"])
        self.assertFalse(gate["biconnectivity"]["is_biconnected"])
        self.assertFalse(gate["gate_passed"])
        relaxed = evaluate_atlas_retraction_gate(
            nodes, edges, {}, status, {}, require_biconnected=False
        )
        self.assertTrue(relaxed["gate_passed"])

    def test_gate_canonicalizes_alias_status_and_deps(self) -> None:
        gate = evaluate_atlas_retraction_gate(
            ["a1", "b", "c"],
            [("a1", "b"), ("b", "c"), ("a1", "c")],
            {"a1": "a"},
            {"a1": "OPEN", "b": "OPEN", "c": "OPEN"},
            {"a1": ["b"]},
        )
        self.assertTrue(gate["gate_passed"])
        self.assertEqual(gate["retraction"]["effective_status"]["a"], "OPEN")


if __name__ == "__main__":
    unittest.main()
