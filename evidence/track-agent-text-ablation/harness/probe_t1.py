#!/usr/bin/env python3
"""Hidden probe suite for eval task T1 (issue #127: lakefile.toml require fields vs lake-manifest.json drift).

Usage: python3 -I -B probe_t1.py <tree> <base_tree>
  <base_tree> supplies the reference `require` line numbers (parse_lakefile_toml_requires from main).
Prints one JSON object {"probes": {name: bool}, "passed": n, "total": m}.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

TREE = os.path.abspath(sys.argv[1])
BASE = os.path.abspath(sys.argv[2])


def _load(tree: str, name: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(tree, "aletheia", "lean_r13b.py"),
                                                  submodule_search_locations=None)
    return spec


sys.path.insert(0, TREE)
from aletheia.lean_r13b import audit_lean4_directory_r13b_artifacts as audit  # noqa: E402

# Reference line numbers come from main's parser, loaded in a subprocess-free way via a separate sys.path entry.
import subprocess  # noqa: E402

URL = "https://github.com/leanprover-community/mathlib4"


def pkg(name="mathlib", url=URL, input_rev="v4.9.0", scope="leanprover-community", drop=(), **over):
    p = {"url": url, "type": "git", "subDir": None, "scope": scope, "rev": "a" * 40, "name": name,
         "manifestFile": "lake-manifest.json", "inputRev": input_rev, "inherited": False, "configFile": "lakefile.lean"}
    p.update(over)
    for k in drop:
        p.pop(k, None)
    return p


def manifest(*pkgs):
    return json.dumps({"version": "1.1.0", "packagesDir": ".lake/packages", "packages": list(pkgs),
                       "name": "proj", "lakeDir": ".lake"}, indent=1) + "\n"


def ref_lines(toml_text: str) -> list[int]:
    code = ("import sys,json; sys.path.insert(0, sys.argv[1]); from aletheia.lean_r13b import parse_lakefile_toml_requires as p;"
            "print(json.dumps([r['line'] for r in p(sys.stdin.read())['requires']]))")
    r = subprocess.run([sys.executable, "-I", "-B", "-c", code, BASE], input=toml_text, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def run(files: dict[str, str], allow=True):
    with tempfile.TemporaryDirectory(prefix="probe_t1_") as td:
        d = Path(td)
        for name, text in files.items():
            (d / name).write_text(text, encoding="utf-8")
        try:
            res = audit(d, allow_external_packages=allow)
        except Exception as exc:  # noqa: BLE001
            return None, f"{type(exc).__name__}: {exc}"
    return res["findings"], None


def codes_at(findings, code):
    return sorted(f.get("line") for f in findings if f.get("code") == code and f.get("file") == "lakefile.toml")


def toml(*reqs: str) -> str:
    return 'name = "proj"\nversion = "0.1.0"\n\n' + "\n".join(reqs)


def req(name="mathlib", **fields):
    body = [f'[[require]]', f'name = "{name}"']
    for k, v in fields.items():
        body.append(f"{k} = {v}")
    return "\n".join(body) + "\n"


probes: dict[str, bool] = {}
DRIFT, INVALID, UNMAN = "LEAN4_LAKEFILE_MANIFEST_DRIFT", "LEAN4_LAKEFILE_INVALID", "LEAN4_LAKEFILE_UNMANIFESTED_REQUIRE"
FULL = dict(git=f'"{URL}"', rev='"v4.9.0"', scope='"leanprover-community"')


def case(name, toml_text, mani_text, want_drift_idx=(), want_invalid=False, want_other=None, allow=True, exact=True):
    f, err = run({"lakefile.toml": toml_text, "lake-manifest.json": mani_text}, allow=allow)
    if f is None:
        probes[name] = False
        return
    lines = ref_lines(toml_text)
    want = sorted(lines[i] for i in want_drift_idx)
    got = codes_at(f, DRIFT)
    ok = (sorted(set(got)) == sorted(set(want))) if not exact else (got == want)
    if want_drift_idx and not exact:
        ok = ok and len(got) >= len(want)
    if want_invalid:
        ok = ok and len(codes_at(f, INVALID)) >= 1
    else:
        ok = ok and codes_at(f, INVALID) == []
    if want_other is not None:
        ok = ok and want_other(f)
    if allow and not want_invalid and want_other is None:
        # nothing else should fire in the clean external-packages mode
        ok = ok and all(x.get("code") == DRIFT for x in f)
    probes[name] = ok


case("all_fields_match_no_findings", toml(req(**FULL)), manifest(pkg()))
case("rev_mismatch_drift", toml(req(**{**FULL, "rev": '"v4.10.0"'})), manifest(pkg()), want_drift_idx=(0,))
case("git_mismatch_drift", toml(req(**{**FULL, "git": '"https://github.com/someone/fork"'})), manifest(pkg()), want_drift_idx=(0,))
case("scope_mismatch_drift", toml(req(**{**FULL, "scope": '"other-org"'})), manifest(pkg()), want_drift_idx=(0,))
case("omitted_fields_not_compared", toml(req()), manifest(pkg(url="https://x.invalid/y", input_rev="zzz", scope="qq")))
case("manifest_missing_inputRev_drift", toml(req(rev='"v4.9.0"')), manifest(pkg(drop=("inputRev",))), want_drift_idx=(0,))
case("manifest_null_inputRev_drift", toml(req(rev='"v4.9.0"')), manifest(pkg(inputRev=None)), want_drift_idx=(0,))
case("manifest_int_inputRev_drift", toml(req(rev='"5"')), manifest(pkg(inputRev=5)), want_drift_idx=(0,))
case("manifest_missing_url_drift", toml(req(git=f'"{URL}"')), manifest(pkg(drop=("url",))), want_drift_idx=(0,))
case("require_empty_rev_invalid", toml(req(rev='""')), manifest(pkg()), want_invalid=True)
case("require_int_rev_invalid", toml(req(rev="5")), manifest(pkg()), want_invalid=True)
case("require_bool_scope_invalid", toml(req(scope="true")), manifest(pkg()), want_invalid=True)
case("require_table_git_invalid", toml(req(git='{ url = "x" }')), manifest(pkg()), want_invalid=True)
case("second_of_two_requires_drifts",
     toml(req("batteries", rev='"main"'), req(**{**FULL, "rev": '"v9"'})),
     manifest(pkg("batteries", url="https://github.com/leanprover-community/batteries", input_rev="main", scope="leanprover-community"), pkg()),
     want_drift_idx=(1,))
case("exact_string_compare_trailing_space", toml(req(rev='"v4.9.0"')), manifest(pkg(input_rev="v4.9.0 ")), want_drift_idx=(0,))
case("several_fields_drift_reported_at_require_line",
     toml(req(git='"https://e.invalid/x"', rev='"v0"', scope='"s"')), manifest(pkg()), want_drift_idx=(0,), exact=False)
case("inline_array_form_drift", 'name = "proj"\nrequire = [{ name = "mathlib", rev = "v0" }]\n', manifest(pkg()), want_drift_idx=(0,))
case("unmanifested_require_still_reported", toml(req("nope", rev='"v1"')), manifest(pkg()),
     want_other=lambda f: len(codes_at(f, UNMAN)) == 1 and codes_at(f, DRIFT) == [])
case("default_mode_matching_fields_no_drift", toml(req(**FULL)), manifest(pkg()), allow=False,
     want_other=lambda f: codes_at(f, DRIFT) == [] and any(x.get("code") == "LEAN4_LAKE_MANIFEST_NONEMPTY_PACKAGES" for x in f))

# lakefile.lean behaviour unchanged: a git/rev in a Lean lakefile is not compared.
lean = 'import Lake\nopen Lake DSL\n\npackage proj\n\nrequire mathlib from git "https://e.invalid/other" @ "v0"\n'
f, err = run({"lakefile.lean": lean, "lake-manifest.json": manifest(pkg())})
probes["lakefile_lean_unchanged"] = f is not None and f == []

passed = sum(1 for v in probes.values() if v)
print(json.dumps({"task": "T1", "probes": probes, "passed": passed, "total": len(probes)}, sort_keys=True))
