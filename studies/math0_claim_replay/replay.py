"""Bind four Math0 resistance claims offline. Opt in to fresh Lean kernel replay."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[1]))

from aletheia.claim_witness import parse_strict_json_text, read_strict_utf8_file

MODULE = "SeriesParallelResistance"
SOURCE = HERE / "fixture" / f"{MODULE}.lean"
CLAIMS = HERE / "claims.json"
CHALLENGE = HERE / "Math0Replay.lean"
CHALLENGE_SHA256 = "4e0daf609400e967156f9a06e8019f31586ca5b6ee2082d86c24ae2a4ef29acb"
PROVENANCE = {
    "schema": "math0.resistance.v1",
    "source_url": "https://github.com/Foundation-0/math0/blob/"
                  "f19431067fd71efa4540faccb4a250ad9f1cebfe/"
                  "packages/series-parallel-resistance-lean/SeriesParallelResistance.lean",
    "source_sha256": "0c7cd6e81dfd1adf12e203f57744f4b21975a823f83e2613656deb90684cb3f9",
}
# Fixed 1-based docstring and last proof lines in this exact source only.
TARGETS = {
    "parallel_left": ("parallel_lt_left", 142, 149),
    "parallel_right": ("parallel_lt_right", 151, 159),
    "series_left": ("series_gt_left", 169, 179),
    "series_right": ("series_gt_right", 181, 191),
}


def bind(claims: Path, source: Path) -> bytes:
    """Return the checked bytes. Neither paths nor Lean inputs come from JSON."""
    raw, text = read_strict_utf8_file(source, max_bytes=32768)
    if sha256(raw).hexdigest() != PROVENANCE["source_sha256"]:
        raise ValueError("Math0 source digest mismatch")
    _, ledger = read_strict_utf8_file(claims, max_bytes=16384)
    manifest = parse_strict_json_text(ledger)
    rows = manifest.pop("claims", None)
    if manifest != PROVENANCE:
        raise ValueError("unexpected manifest schema or provenance")
    if not isinstance(rows, dict) or rows.keys() != TARGETS.keys():
        raise ValueError("expected exactly the four frozen claim IDs")

    lines = text.splitlines(keepends=True)
    for key, (name, start, end) in TARGETS.items():
        statement = lines[start].removesuffix(" := by\n")
        if not statement.startswith(f"theorem {name} "):
            raise ValueError(f"{key}: unexpected source declaration")
        expected = {
            "claim": lines[start - 1].removeprefix("/-- ").removesuffix(" -/\n"),
            "statement": statement,
            "witness": f"{MODULE}.{name}",
            "declaration_sha256": sha256("".join(lines[start:end]).encode()).hexdigest(),
        }
        row = rows[key]
        if not isinstance(row, dict) or row.keys() != expected.keys():
            raise ValueError(f"{key}: unexpected claim fields")
        for field, value in expected.items():
            if row[field] != value:
                raise ValueError(f"{key}: {field} mismatch")
    return raw


def _replay(raw: bytes, lean_bin: Path) -> str:
    """Use an explicitly trusted Lean distribution and a clean module search path."""
    if not lean_bin.is_absolute():
        raise ValueError("expected an absolute Lean bin directory")
    challenge, _ = read_strict_utf8_file(CHALLENGE, max_bytes=8192)
    if sha256(challenge).hexdigest() != CHALLENGE_SHA256:
        raise ValueError("replay challenge digest mismatch")
    with tempfile.TemporaryDirectory(prefix="math0-replay-") as tmp:
        def run(*args: str) -> str:
            result = subprocess.run(
                [str(lean_bin / args[0]), *args[1:]], cwd=tmp,
                env={"PATH": str(lean_bin), "LEAN_PATH": tmp},
                stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=240,
            )
            if result.returncode or result.stderr:
                raise ValueError(f"{' '.join(args)} (rc={result.returncode}): "
                                 f"{(result.stderr or result.stdout)[:1000]}")
            return result.stdout

        version = run("lean", "--version").strip()
        if not version.startswith("Lean (version 4.36.0, "):
            raise ValueError("expected Lean 4.36.0")
        (Path(tmp) / SOURCE.name).write_bytes(raw)
        (Path(tmp) / CHALLENGE.name).write_bytes(challenge)
        if run("lean", "-o", f"{MODULE}.olean", SOURCE.name):
            raise ValueError("unexpected Math0 compiler diagnostics")
        output = run("lean", "-o", "Math0Replay.olean", CHALLENGE.name)
        expected = [f"'Math0Replay.{key}' depends on axioms: [propext]" for key in TARGETS]
        if output.splitlines() != expected:
            raise ValueError(f"unexpected replay axiom report: {output[:1000]}")
        receipt = run("leanchecker", "--fresh", "--verbose", "Math0Replay")
        if receipt.splitlines() != ["replaying Math0Replay with --fresh"]:
            raise ValueError("missing or unexpected leanchecker receipt")
        return version


def check(claims: Path = CLAIMS, source: Path = SOURCE,
          lean_bin: Path | None = None) -> dict[str, object]:
    result: dict[str, object] = {
        "static_binding": "failed",
        "kernel_replay": "not_run",
        "prose_entailment": "not_assessed",
    }
    try:
        raw = bind(claims, source)
        result.update(static_binding="matched", source_sha256=PROVENANCE["source_sha256"],
                      claim_ids=list(TARGETS))
        if lean_bin is not None:
            result["kernel_replay"] = "failed"
            version = _replay(raw, lean_bin)
            result.update(kernel_replay="passed", lean_version=version, challenge_sha256=CHALLENGE_SHA256,
                          axioms={key: ["propext"] for key in TARGETS})
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        result["error"] = str(exc)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", type=Path, default=CLAIMS)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--lean-bin", type=Path,
                        help="require replay using this absolute path to a trusted Lean 4.36.0 bin directory")
    result = check(**vars(parser.parse_args()))
    print(json.dumps(result, sort_keys=True, indent=2))
    return 1 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())
