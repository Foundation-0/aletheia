"""Transitive-definition layer for `claims-lock`.

`claims-lock` hashes source text inside one tree. A claim can still change meaning when a
definition it uses changes elsewhere: in a dependency, an instance, a notation, or the toolchain.
This layer hashes what Lean's kernel reads instead, for every constant a statement reaches.

Two independent checks:

* the digest lock compares today's elaborated definitions with the recorded ones (`compare_sections`);
* `con-leche --compare` checks a solution against a separately written challenge (`compare_verdict`).

The digest says nothing about whether a proof is valid. Kernel replay stays a separate gate.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Iterable, Sequence

SCHEMA = "aletheia.claims_lock.transitive.v1"
STANDARD_AXIOMS = ("Classical.choice", "Quot.sound", "propext")
TOOLCHAIN_ROOTS = frozenset({"Init", "Std", "Lean", "Lake"})
_CHILDREN = {"app": (0, 1), "lam": (0, 1), "pi": (0, 1), "let": (0, 1, 2), "proj": (2,)}


class TransitiveLockError(Exception):
    """The input cannot be judged. This is never a pass."""


def _sha(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def finding(code: str, claim: str, detail: str) -> dict[str, str]:
    return {"code": code, "claim": claim, "detail": detail}


def export_closure(exporter: Path, modules: Sequence[str], claims: Sequence[str], *, lean: str, lean_path: str, timeout: int = 600) -> str:
    # The exporter asks `lean` on PATH where the core library is, so that has to be this same `lean`.
    path = os.pathsep.join([str(Path(lean).parent), os.environ.get("PATH", "")]) if os.sep in lean else os.environ.get("PATH", "")
    env = dict(os.environ, LEAN_PATH=lean_path, PATH=path)
    ran = subprocess.run([lean, "--run", str(exporter), ",".join(modules), *claims], env=env, capture_output=True, text=True, timeout=timeout)
    if ran.returncode != 0:
        raise TransitiveLockError(f"exporter failed: {(ran.stdout + ran.stderr)[-400:].strip()}")
    return ran.stdout


def _parse(lines: Iterable[str]) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    constants: dict[str, dict[str, Any]] = {}
    axioms: dict[str, list[str]] = {}
    nodes: list[str] = []
    for line in lines:
        row = json.loads(line)
        if row[0] == "n":
            _, index, tag, *fields = row
            if index != len(nodes):
                raise TransitiveLockError("expression nodes are out of order")
            for i in _CHILDREN.get(tag, ()):
                fields[i] = nodes[fields[i]]
            nodes.append(_sha([tag, *fields]))
        elif row[0] == "c":
            _, name, kind, module, universes, ty, value, flags, refs = row
            if name in constants:
                raise TransitiveLockError(f"{name} appears twice")
            constants[name] = {
                "kind": kind,
                "module": module,
                "type": nodes[ty],
                "sha256": _sha([name, kind, universes, nodes[ty], None if value is None else nodes[value], flags]),
                "refs": refs,
            }
            nodes = []
        elif row[0] == "a":
            axioms[row[1]] = sorted(row[2])
        else:
            raise TransitiveLockError(f"unknown record {row[0]}")
    return constants, axioms


def _reach(constants: dict[str, dict[str, Any]], start: str) -> list[str]:
    seen, todo = {start}, [start]
    while todo:
        for ref in constants[todo.pop()]["refs"]:
            if ref not in constants:
                raise TransitiveLockError(f"{ref} is used but was not exported")
            if ref not in seen:
                seen.add(ref)
                todo.append(ref)
    return sorted(seen)


def build_section(export: str, claims: Sequence[str], toolchain: str) -> dict[str, Any]:
    """The lock section. Toolchain constants are rolled into one digest per claim, the rest are listed."""
    constants, axioms = _parse(export.splitlines())
    if not claims or set(axioms) != set(claims):
        raise TransitiveLockError("the export does not cover exactly the requested claims")
    entries, listed = [], {}
    for claim in sorted(claims):
        reached = [n for n in _reach(constants, claim) if n != claim]
        own = [n for n in reached if constants[n]["module"].split(".")[0] not in TOOLCHAIN_ROOTS]
        rest = sorted(set(reached) - set(own))
        for n in own:
            listed[n] = {k: constants[n][k] for k in ("kind", "module", "sha256")}
        entries.append({
            "name": claim,
            "kind": constants[claim]["kind"],
            "sha256": constants[claim]["sha256"],
            "definitions": own,
            "toolchain_count": len(rest),
            "toolchain_sha256": _sha([[n, constants[n]["sha256"]] for n in rest]),
            "closure_sha256": _sha([[n, constants[n]["sha256"]] for n in [claim, *reached]]),
            "axioms": axioms[claim],
        })
    section = {"schema": SCHEMA, "toolchain": toolchain, "claims": entries, "definitions": dict(sorted(listed.items()))}
    return {**section, "root_sha256": _sha(section)}


def check_section(section: dict[str, Any]) -> None:
    body = {k: v for k, v in section.items() if k != "root_sha256"}
    if section.get("schema") != SCHEMA or section.get("root_sha256") != _sha(body) or not section.get("claims"):
        raise TransitiveLockError("the lock does not agree with itself")


def compare_sections(lock: dict[str, Any], now: dict[str, Any]) -> list[dict[str, str]]:
    """Findings, empty when every locked claim still means the same and rests on allowed axioms."""
    check_section(lock)
    check_section(now)
    out: list[dict[str, str]] = []
    if lock["toolchain"] != now["toolchain"]:
        out.append(finding("TOOLCHAIN_DRIFT", "", f"{lock['toolchain']} -> {now['toolchain']}"))
    before, after = ({c["name"]: c for c in s["claims"]} for s in (lock, now))
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name), after.get(name)
        if old is None or new is None:
            out.append(finding("CLAIM_ADDED" if old is None else "CLAIM_REMOVED", name, ""))
            continue
        start = len(out)
        if old["sha256"] != new["sha256"]:
            out.append(finding("STATEMENT_CHANGED", name, "the elaborated statement differs"))
        for d in sorted(set(old["definitions"]) | set(new["definitions"])):
            was = lock["definitions"][d]["sha256"] if d in old["definitions"] else None
            is_ = now["definitions"][d]["sha256"] if d in new["definitions"] else None
            if was != is_:
                how = "is new here" if was is None else "is no longer used" if is_ is None else "changed"
                out.append(finding("DEFINITION_CHANGED", name, f"{d} {how}"))
        if old["toolchain_sha256"] != new["toolchain_sha256"]:
            out.append(finding("TOOLCHAIN_DEFINITION_CHANGED", name, "the core definitions it reaches differ, in which ones or in content"))
        if len(out) == start and old["closure_sha256"] != new["closure_sha256"]:
            raise TransitiveLockError(f"{name}: closure differs but no part does")
    for name, new in sorted(after.items()):
        extra = sorted(set(new["axioms"]) - set(STANDARD_AXIOMS))
        if extra:
            out.append(finding("AXIOM_NOT_ALLOWED", name, ", ".join(extra)))
    return out


_JUSTIFIED = re.compile(r"^con-leche: theorem (.+) justified by the solution$", re.M)


def compare_verdict(returncode: int, output: str, claims: Sequence[str]) -> list[dict[str, str]]:
    """Reads one `con-leche --compare` run.

    Exit status 0 is not enough: a challenge that carries its own proof is accepted with nothing
    compared. Every claim must be named as justified by the solution.
    """
    if returncode != 0:
        why = [line for line in output.splitlines() if "stats:" not in line]
        return [finding("COMPARE_REFUSED", "", (why or ["no output"])[0][:400])]
    done = set(_JUSTIFIED.findall(output))
    return [finding("COMPARE_NOT_JUSTIFIED", c, "accepted without being compared") for c in sorted(set(claims) - done)]
