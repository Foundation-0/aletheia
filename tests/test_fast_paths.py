#!/usr/bin/env python3
"""Fast paths must not change results: word prefilters, statement-only assert count, row splitter, lazy imports."""
from __future__ import annotations

import ast
import importlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import aletheia
from aletheia import audit_check, cite_witness, cli, diagnose

SAMPLES = {
    "proxy": (diagnose._PROXY_HINT_RE, ["synthetic proxy", "toy stub", "mock matrix", "placeholder model"]),
    "compute_leak": (diagnose._COMPUTE_LEAK_RE, [
        "unbounded compute", "unbounded budget", "unbounded retries", "unbounded wall-clock", "no wall clock cap",
        "format-breaking cot escape", "unbounded cot scratchpad", "compute leakage confound"]),
    "truncation": (diagnose._TRUNCATION_MIRAGE_RE, [
        "top-p truncation mirage", "finite sample mirage", "asymptotic fixed point from finite sample",
        "tail-mass extinction ignored"]),
    "collision_denom": (diagnose._COLLISION_DENOM_RE, [
        "divide by collision count", "sparse-collision denominator collapse", "dropped invalid denominator"]),
    "unit_radix": (diagnose._UNIT_RADIX_FRAGILE_RE, [
        "unscaled raw-unit ridge", "(unit gauge fragil)", "radix-dependent grad", "include_percentage = True"]),
}


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


class FastPathTests(unittest.TestCase):
    def test_every_line_pattern_alternative_passes_its_word_filter(self) -> None:
        _req(set(SAMPLES) == set(diagnose._LINE_WORDS), "a pattern has no samples here")
        with tempfile.TemporaryDirectory(prefix="aletheia_t_fast_") as td:
            for kind, (pattern, samples) in SAMPLES.items():
                _req(len(samples) == pattern.pattern.count("|") + 1, f"{kind}: one sample per alternative")
                for i, sample in enumerate(samples):
                    # The last form uses U+017F, U+212A and U+0130, which IGNORECASE folds but str.lower() does not.
                    odd = sample.replace("s", "\u017f").replace("k", "\u212a").replace("i", "\u0130")
                    for text in (sample, sample.upper(), odd):
                        path = Path(td) / f"{kind}_{i}.md"
                        path.write_text(f"first line\nsee {text} here\nlast\n", encoding="utf-8")
                        doc = path.read_text(encoding="utf-8")
                        lines = doc.splitlines()
                        want = [n for n, line in enumerate(lines, 1) if pattern.search(line)]
                        got = [n for _, n, _ in diagnose._Corpus().matching_lines([(path, doc)], pattern, kind)]
                        _req(want == [2] and got == want, f"{kind}: {text!r} want {want} got {got}")

    def test_assert_count_is_statements_only(self) -> None:
        quoted = '"""\nassert x\n"""\n'
        for src in ("assert x\n", "if a: assert x\n", "a = 1; assert x\n", quoted, "# assert x\n",
                    "def f():\n\tassert x\n", "s = 'assert x'\n", "assertion = 1\n", "if a:assert(x)\n"):
            want = sum(isinstance(n, ast.Assert) for n in ast.walk(ast.parse(src)))
            _req(diagnose._count_bare_asserts(src, "x.py") == want, f"{src!r}: want {want}")

    def test_row_splitter_keeps_code_and_math_cells_together(self) -> None:
        for row, want in {
            "| a | b |": ["a", "b"],
            "| `x|y` | $a|b$ |": ["`x|y`", "$a|b$"],
            "| ``p`|`q`` | z |": ["``p`|`q``", "z"],
            "| `open | b |": ["`open", "b"],
        }.items():
            got = [c.strip() for c in audit_check._split_audit_table_row(row) if c.strip()]
            _req(got == want, f"{row!r}: {got}")

    def test_lazy_exports_resolve_and_cli_loads_only_what_it_runs(self) -> None:
        for name in aletheia.__all__:
            _req(getattr(aletheia, name, None) is not None, f"aletheia.{name} does not resolve")
        _req(set(aletheia.__all__) <= set(dir(aletheia)), "dir() lost exports")
        with self.assertRaises(AttributeError):
            getattr(aletheia, "no_such_name")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import aletheia.cli; print(*sorted(sys.modules))"
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(ROOT)], capture_output=True, text=True,
                              timeout=60, check=False)
        _req(proc.returncode == 0, proc.stderr[-800:])
        loaded = proc.stdout.split()
        eager = {"aletheia.audit_check", "aletheia.cite_witness", "aletheia.diagnose", "aletheia.research_dag"} & set(loaded)
        _req(not eager, f"eager import is back: {sorted(eager)}")
        _req(cli.MAX_CITE_FILE_BYTES == cite_witness.MAX_CITE_FILE_BYTES, "the CLI's copy of the cite-audit byte cap is stale")

    def test_every_on_demand_cli_function_exists_and_is_known_to_the_self_audit(self) -> None:
        src = (ROOT / "aletheia" / "cli.py").read_text(encoding="utf-8")
        pairs = re.findall(r'_on_call\("(\w+)", "(\w+)"\)', src)
        _req(len(pairs) >= 20, f"found only {len(pairs)} on-demand functions")
        for module, name in pairs:
            _req(callable(getattr(importlib.import_module(f"aletheia.{module}"), name, None)), f"{module}.{name} missing")
            _req(module in audit_check._CLI_MODULES, f"{module} missing from audit_check._CLI_MODULES")


if __name__ == "__main__":
    unittest.main()
