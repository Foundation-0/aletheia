"""Build and run the deterministic algebraic fingerprint engine."""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

_SOURCE = Path(__file__).with_name("csrc") / "alg_sieve.c"


def compile_binary(force=False, asan=False) -> Path:
    """Return a cached executable keyed by source, compiler command and flags."""
    command = shlex.split(os.environ.get("CC", "cc"))
    if not command:
        raise ValueError("empty CC")
    flags = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic"]
    flags += ["-O0", "-g", "-fsanitize=address,undefined"] if asan else ["-O3"]
    digest = hashlib.sha256(_SOURCE.read_bytes() + json.dumps(command + flags).encode())
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    cache = root / "aletheia" / "bin"
    cache.mkdir(parents=True, exist_ok=True)
    binary = cache / f"alg_sieve_{digest.hexdigest()[:12]}"
    if force or not (binary.is_file() and os.access(binary, os.X_OK)):
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            output = Path(tmp) / "sieve"
            subprocess.run([*command, *flags, _SOURCE, "-lm", "-o", output], check=True)
            os.replace(output, binary)
    return binary


def _execute(asan, *args):
    result = subprocess.run([compile_binary(asan=asan), *args], text=True, capture_output=True)
    if result.returncode or result.stderr:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or "engine failed")
    return result.stdout


def self_test(asan=False) -> str:
    return _execute(asan, "--self-test")


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON key")
    return obj


def _signed(value):
    return type(value) is int and -(2**63) <= value < 2**63


def _validate(data):
    if not isinstance(data, dict):
        raise ValueError("expected JSON object")
    keys = ("source_objects", "target_objects")
    legacy = ("historical_objects", "modern_objects")
    if set(keys) & data.keys():
        if set(legacy) & data.keys():
            raise ValueError("mixed object keys")
    else:
        keys = legacy
    for key in keys:
        objects = data.get(key)
        if not isinstance(objects, list) or not 1 <= len(objects) <= 64:
            raise ValueError(f"{key} requires 1 to 64 objects")
        seen = set()
        for obj in objects:
            if not isinstance(obj, dict):
                raise ValueError("expected object")
            name = obj.get("id")
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or name in seen:
                raise ValueError("invalid or duplicate id")
            seen.add(name)
            for field in ("domain", "scholar_or_domain", "description", "source_file"):
                if field in obj and not isinstance(obj[field], str):
                    raise ValueError(f"invalid {field}")
            if "century_ce" in obj and not _signed(obj["century_ce"]):
                raise ValueError("invalid century_ce")
            kind = obj.get("kind")
            if kind == "poly":
                field, low, high = "coeffs", 2, 13
            elif kind == "sequence":
                field, low, high = "terms", 4, 128
            elif kind == "sym_matrix":
                n = obj.get("dim")
                if not _signed(n) or not 1 <= n <= 8:
                    raise ValueError("invalid matrix dimension")
                field, low, high = "entries", n*n, n*n
            else:
                raise ValueError("unknown kind")
            v = obj.get(field)
            if not isinstance(v, list) or not low <= len(v) <= high or not all(map(_signed, v)):
                raise ValueError(f"invalid {field}")
            if kind == "poly" and not v[-1]:
                raise ValueError("zero leading coefficient")
            if kind == "sym_matrix" and any(
                v[i*n+j] != v[j*n+i] for i in range(n) for j in range(i)
            ):
                raise ValueError("matrix not symmetric")


def run_sieve(data_or_path, perms=10000, seed=42, alpha=0.05, json_out=None, *, asan=False):
    """Return the result packet, optionally saving the exact C output."""
    if type(perms) is not int or not 1 <= perms < 2**31-1:
        raise ValueError("invalid permutation count")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("invalid seed")
    if type(alpha) not in (int, float, Decimal) or not 0 < alpha <= 1:
        raise ValueError("invalid alpha")
    data = data_or_path
    if isinstance(data, (str, os.PathLike)):
        data = json.loads(Path(data).read_text(encoding="utf-8"), object_pairs_hook=_unique)
    _validate(data)
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "input.json", Path(tmp) / "result.json"
        src.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
        _execute(asan, "--input", src, "--json-out", dst, "--perms", str(perms),
                 "--seed", str(seed), "--alpha", format(Decimal(str(alpha)), "f"))
        raw = dst.read_bytes()
    result = json.loads(raw)
    if json_out is not None:
        Path(json_out).write_bytes(raw)
    return result


def add_arguments(parser):
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", type=Path)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--compile-only", action="store_true")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--perms", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--alpha", default=0.05, type=float)
    parser.add_argument("--asan", action="store_true")


def dispatch(args):
    try:
        if args.compile_only:
            print(compile_binary(asan=args.asan))
        elif args.self_test:
            print(self_test(args.asan), end="")
        else:
            packet = run_sieve(args.input, args.perms, args.seed, args.alpha, args.json_out,
                               asan=args.asan)
            print(json.dumps(packet if args.json_out is None else packet["holm_significant"]))
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError, RecursionError) as exc:
        print(f"alg-sieve error: {exc}", file=sys.stderr)
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog="aletheia alg-sieve")
    add_arguments(parser)
    return dispatch(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
