#!/usr/bin/env python3
"""Fetch the three input files named in PLAN.md section 2 and record what
was fetched.

With no arguments: download each file into the data folder and check it
against the committed manifest.json (URL, byte size, SHA-256). If there is no
manifest yet, write one.
With --verify: download nothing; check that the files in the data folder
match the committed manifest.json byte for byte. Exit 0 only if all match.

The data folder is the environment variable HRC_DATA_DIR if set, otherwise a
folder under the system temporary directory. The raw files are not committed.
Anyone can refetch them and check them against the manifest.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The raw files are kept outside the repository. One of them has Windows line
# endings, which the repository's own hygiene check refuses anywhere in the
# tree, and its bytes must stay exactly as fetched to match the manifest.
DATA = Path(os.environ.get("HRC_DATA_DIR") or (Path(tempfile.gettempdir()) / "aletheia_historical_record_calibration"))
MANIFEST = HERE / "manifest.json"
BASE = "https://www.ncei.noaa.gov/pub/data/paleo/"
SOURCES = {
    "K": BASE + "historical/phenology/japan/kyoto2010flower.txt",
    "B": BASE + "historical/france/burgundy2004.txt",
    "E": BASE + "climate_forcing/volcanic_aerosols/gao2008ivi2/IVI2TotalInjection_501-2000Version2.txt",
}
MAX_BYTES = 4 * 1024 * 1024


def local_name(key: str) -> str:
    return SOURCES[key].rsplit("/", 1)[1]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    entries = {}
    for key in sorted(SOURCES):
        url = SOURCES[key]
        request = urllib.request.Request(url, headers={"User-Agent": "research-client"})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read(MAX_BYTES + 1)
        if len(body) == 0 or len(body) > MAX_BYTES:
            sys.stderr.write(f"refusing {key}: unexpected size {len(body)}\n")
            return 2
        path = DATA / local_name(key)
        path.write_bytes(body)
        entries[key] = {
            "url": url,
            "file": local_name(key),
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "retrieved_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    if MANIFEST.is_file():
        # A manifest is already committed: never overwrite it. The fetched
        # bytes must match it, or the upstream files have changed.
        return verify()
    MANIFEST.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    sys.stdout.write(json.dumps(entries, indent=2, sort_keys=True) + "\n")
    return 0


def verify() -> int:
    if not MANIFEST.is_file():
        sys.stderr.write("manifest.json is missing\n")
        return 2
    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if sorted(entries) != sorted(SOURCES):
        sys.stderr.write("manifest does not list exactly K, B and E\n")
        return 2
    bad = 0
    for key in sorted(SOURCES):
        entry = entries[key]
        path = DATA / local_name(key)
        if entry.get("url") != SOURCES[key] or entry.get("file") != local_name(key):
            sys.stderr.write(f"{key}: manifest names a different source\n")
            bad += 1
            continue
        if not path.is_file():
            sys.stderr.write(f"{key}: {path.name} not present; run fetch.py first\n")
            bad += 1
            continue
        if path.stat().st_size != entry.get("bytes") or sha256_file(path) != entry.get("sha256"):
            sys.stderr.write(f"{key}: bytes differ from the manifest\n")
            bad += 1
    if bad:
        return 1
    sys.stdout.write("MANIFEST_OK\n")
    return 0


def main(argv: list) -> int:
    if argv == ["--verify"]:
        return verify()
    if argv == []:
        return fetch()
    sys.stderr.write("usage: fetch.py [--verify]\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
