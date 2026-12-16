Please fix item F3 of GitHub issue #137 in this repository.

Issue #137, F3 (follow-up from the review of #136): `aletheia research-verify` must fail closed on malformed manifests. Today a manifest whose enum-valued field holds a non-string (for example a citation with `"source_tier": ["primary_code_or_paper"]`, or `"oracle_class": {}`) crashes with an uncaught `TypeError` traceback and exit code 1, which callers read as an ordinary verification failure.

What to change:
- In `aletheia/research_dag.py`, every enum-valued field (citation `source_tier`, `oracle_class`, `novelty_tag` and `claim_kind`; track `status`; conflict `status` and `resolution_method`) must treat a value of the wrong type exactly like an unknown string: the same error code an unknown string produces in that field (for example `INVALID_SOURCE_TIER`), never a `TypeError`.
- `research-verify` must never end in a Python traceback on malformed input: any exception raised while parsing or verifying a manifest or primary-docs file must produce the CLI's standard error payload and exit code 2.
- Document the exit codes (0 = verified, 1 = verification failed, 2 = malformed input, usage or IO error) in the `research-verify` help text.

Add tests for the new behaviour.
