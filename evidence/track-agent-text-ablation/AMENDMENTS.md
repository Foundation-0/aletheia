# Deviations from the pre-registration

Logged as they happened. None changes a condition, task, prompt, probe, score formula or the prune rule.

1. **Collection method.** `COLLECT.md` exports each patch as gzip + base64 parts printed in the transcript.
   The collectors extracted those parts from the stored transcript by script (byte for byte) rather than by
   retyping; every one of the 18 exports matched the sha256 the worker printed.
2. **Blinding and assembly scripts written after pre-registration.** `harness/prepare_judge.py`,
   `harness/leak_audit.py` and `harness/assemble_results.py` implement the blinding, leak-audit and
   assembly steps the pre-registration describes. They were written while the workers ran, before any
   patch content was read, and are not in the frozen hash list. Judge seeds: T1 202612061 / 202612062,
   T2 202612063 / 202612064. The judge read the repository at the base commit.
3. **Judge rerun (T2, pass 1).** The first T2 pass-1 judge stopped reading before the ninth patch and
   returned grades for eight. Treated as an infrastructure failure under the pre-registered one-rerun rule:
   the whole pass was rerun once with the same blinded prompt and seed, with an added sentence stating
   that there are nine patches. The incomplete output is kept in `results/judge/discarded/` and is not
   scored.
