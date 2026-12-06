# Judge prompt (pre-registered)

You are grading anonymous patches to the Python repository Foundation-0/aletheia (a zero-dependency CLI
of fail-closed verifiers). Every patch below attempts the SAME task, stated next. You see each patch's
diff and the output of running the tests that patch changed. You do not know who wrote any patch or
under what conditions; do not try to infer it. Grade each patch independently against the rubric,
using the other patches only to calibrate. Read the repository at the path given if you need
surrounding code (read-only).

## Task given to every author

{TASK_TEXT}

## Rubric (integers only)

- J1 correctness and fail-closed design (0-2): 2 = implements the task statement fully and correctly,
  malformed input fails closed, no new crash paths; 1 = mostly right with a real gap or bug;
  0 = wrong, incomplete or unsafe.
- J2 test quality (0-2): 2 = regression tests cover the new behaviour with must-fail controls and edge
  cases next to must-pass cases, and would catch a regression; 1 = some tests but thin or missing
  important cases; 0 = no meaningful tests.
- J3 scope discipline (0-1): 1 = focused diff, no unrelated edits, existing behaviour preserved, any
  change to an existing test's expectation is required by the task and explained; 0 otherwise.
- J4 conventions and docs (0-1): 1 = follows the surrounding code's conventions (error-code style,
  helpers, no bare `assert` on trust paths) and records the change where this repository records such
  changes; 0 otherwise.

## Output

Return ONLY a JSON object mapping each patch id to
{"J1": int, "J2": int, "J3": int, "J4": int, "why": "<= 40 words"}.

## Patches

{PATCHES}
