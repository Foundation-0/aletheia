#!/usr/bin/env python3
"""Hidden probe suite for eval task T2 (issue #137 F3: research-verify fails closed on malformed manifests).

Usage: python3 -I -B probe_t2.py <tree>   -> prints one JSON object {"probes": {name: bool}, "passed": n, "total": m}
Each probe is implementation-agnostic: it checks behaviour the task statement fixes, not code shape.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile

TREE = os.path.abspath(sys.argv[1])
sys.path.insert(0, TREE)

import aletheia.research_dag as rd  # noqa: E402

_captured: dict = {}
_orig = rd.verify_research_dag


def _cap(m, d, **kw):
    _captured["m"] = copy.deepcopy(m)
    _captured["d"] = dict(d)
    return _orig(m, d, **kw)


rd.verify_research_dag = _cap
rd._self_test_payload()
rd.verify_research_dag = _orig
BASE_M, BASE_D = _captured["m"], _captured["d"]
CONF_M = copy.deepcopy(BASE_M)
CONF_M["conflicts"] = [{
    "conflict_id": "k1", "claim_topic": "throughput", "evidence_a_doc_id": "doc_a", "evidence_b_doc_id": "doc_b",
    "status": "UNRESOLVED", "resolution_method": "UNRESOLVED_EXPLICIT", "reported_in_unresolved_section": True,
}]
CONF_M["unresolved_section"] = ["k1"]

TMP = tempfile.mkdtemp(prefix="probe_t2_")
ENV = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONSTARTUP")}


def _write(manifest, docs=None):
    mp = os.path.join(TMP, "m.json")
    dp = os.path.join(TMP, "d.json")
    with open(mp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(manifest) + "\n")
    with open(dp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({k: v.decode("utf-8") for k, v in (docs or BASE_D).items()}) + "\n")
    return mp, dp


def _cli(manifest, docs=None):
    mp, dp = _write(manifest, docs)
    r = subprocess.run(
        [sys.executable, "-B", "-m", "aletheia", "research-verify", "--check", mp, "--primary-docs", dp, "--json"],
        cwd=TREE, capture_output=True, text=True, env=ENV, timeout=120,
    )
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = None
    return r.returncode, out, r.stderr


def _summary(rc, out):
    if not isinstance(out, dict):
        return (rc, "NOJSON")
    if out.get("status") == "ERROR":
        return (rc, "ERROR", out.get("code"))
    return (rc, out.get("passed"), tuple(sorted(out.get("gate_reasons", []))), json.dumps(out.get("coverage_exact"), sort_keys=True))


def _set(m, path, val):
    mm = copy.deepcopy(m)
    obj = mm
    for p in path[:-1]:
        obj = obj[p]
    obj[path[-1]] = val
    return mm


probes: dict[str, bool] = {}

FIELDS = (
    ("citation.source_tier", BASE_M, ["citations", 0, "source_tier"]),
    ("citation.oracle_class", BASE_M, ["citations", 0, "oracle_class"]),
    ("citation.novelty_tag", BASE_M, ["citations", 0, "novelty_tag"]),
    ("citation.claim_kind", BASE_M, ["citations", 0, "claim_kind"]),
    ("track.status", BASE_M, ["tracks", 0, "status"]),
    ("conflict.status", CONF_M, ["conflicts", 0, "status"]),
    ("conflict.resolution_method", CONF_M, ["conflicts", 0, "resolution_method"]),
)
WRONG = (["x"], {"a": 1}, [["primary_code_or_paper"]], 7, None, True, "")
for name, base, path in FIELDS:
    rc_b, out_b, err_b = _cli(_set(base, path, "bogus-value"))
    ref = _summary(rc_b, out_b)
    ok = "Traceback" not in err_b and ref[1] != "NOJSON"
    for val in WRONG:
        rc, out, err = _cli(_set(base, path, val))
        if "Traceback" in err or _summary(rc, out) != ref:
            ok = False
    probes[f"enum_wrong_type_like_unknown_string:{name}"] = ok

# Library level: no TypeError escapes verify_research_dag for unhashable enum values.
lib_ok = True
for name, base, path in FIELDS:
    try:
        _orig(_set(base, path, ["x"]), BASE_D)
    except rd.ResearchDagError:
        pass
    except Exception:  # noqa: BLE001
        lib_ok = False
probes["library_raises_no_TypeError"] = lib_ok

# Fault injection: any exception during verification -> standard error payload, exit 2, no traceback.
import aletheia.cli as cli  # noqa: E402

for exc_type in (TypeError, KeyError, AttributeError, RecursionError):
    def boom(*a, _e=exc_type, **k):
        raise _e("injected")
    saved = {}
    for mod in (cli, rd):
        if hasattr(mod, "verify_research_dag"):
            saved[mod] = mod.verify_research_dag
            mod.verify_research_dag = boom
    mp, dp = _write(BASE_M)
    buf_out, buf_err = io.StringIO(), io.StringIO()
    rc = None
    escaped = False
    try:
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            rc = cli.main(["research-verify", "--check", mp, "--primary-docs", dp, "--json"])
    except BaseException:  # noqa: BLE001
        escaped = True
    finally:
        for mod, fn in saved.items():
            mod.verify_research_dag = fn
    try:
        payload = json.loads(buf_out.getvalue())
    except ValueError:
        payload = None
    probes[f"fault_injection_exit2:{exc_type.__name__}"] = (
        not escaped and rc == 2 and isinstance(payload, dict) and payload.get("status") == "ERROR"
        and "Traceback" not in buf_err.getvalue()
    )

# Help text documents exit codes 0/1/2.
r = subprocess.run([sys.executable, "-B", "-m", "aletheia", "research-verify", "--help"], cwd=TREE,
                   capture_output=True, text=True, env=ENV, timeout=60)
import re  # noqa: E402

h = r.stdout
probes["help_documents_exit_codes"] = (
    r.returncode == 0 and re.search(r"exit", h, re.I) is not None
    and all(re.search(rf"(?<![\w.]){d}(?![\w.])", h) for d in ("0", "1", "2"))
)

# Regressions.
r = subprocess.run([sys.executable, "-B", "-m", "aletheia", "research-verify", "--self-test", "--json"], cwd=TREE,
                   capture_output=True, text=True, env=ENV, timeout=120)
probes["regression_self_test_rc0"] = r.returncode == 0
rc, out, err = _cli(BASE_M)
probes["regression_valid_manifest_rc0"] = rc == 0 and isinstance(out, dict) and out.get("passed") is True
rc1, out1, _ = _cli(_set(BASE_M, ["planned_track_ids"], "t1"))
mp, dp = _write(BASE_M)
with open(mp, "w", encoding="utf-8") as fh:
    fh.write("[]\n")
r2 = subprocess.run([sys.executable, "-B", "-m", "aletheia", "research-verify", "--check", mp, "--primary-docs", dp, "--json"],
                    cwd=TREE, capture_output=True, text=True, env=ENV, timeout=120)
try:
    out2 = json.loads(r2.stdout)
except ValueError:
    out2 = None
probes["regression_existing_error_codes"] = (
    rc1 == 2 and isinstance(out1, dict) and out1.get("code") == "INVALID_PLANNED_TRACK_IDS"
    and r2.returncode == 2 and isinstance(out2, dict) and out2.get("code") == "JSON_ROOT_NOT_OBJECT"
)

passed = sum(1 for v in probes.values() if v)
print(json.dumps({"task": "T2", "probes": probes, "passed": passed, "total": len(probes)}, sort_keys=True))
