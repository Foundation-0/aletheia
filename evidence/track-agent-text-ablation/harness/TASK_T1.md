Please fix GitHub issue #127 in this repository.

Issue #127 (follow-up from the review of #126): the lakefile `require` check in `aletheia/lean_r13b.py` only matches package names against `lake-manifest.json`. Drift in the other fields still passes when `allow_external_packages=True`.

What to change, for `lakefile.toml`:
- For each `[[require]]` entry whose `name` is listed in the sibling `lake-manifest.json`, compare the fields the entry declares against that manifest package: `git` against `url`, `rev` against `inputRev`, `scope` against `scope`. Fields the entry does not declare are not compared.
- A mismatch, or a manifest package that lacks the corresponding field or holds a non-string value in it, is a finding with code `LEAN4_LAKEFILE_MANIFEST_DRIFT`, reported at the line of that `require` entry, in the same `file` / `line` / `code` / `excerpt` shape as the existing findings.
- A declared `git`, `rev` or `scope` value that is not a non-empty string is a `LEAN4_LAKEFILE_INVALID` finding.
- `lakefile.lean` behaviour does not change.

Add tests for the new behaviour.
