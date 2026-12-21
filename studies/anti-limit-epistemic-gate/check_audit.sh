#!/bin/sh
# Compare actual audit output against every theorem in the library.
set -eu
cd "$(dirname "$0")/lean"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
lake build
lake env lean AntiLimitEpistemicGate/Audit.lean > "$work/report"
awk '/^theorem / {print "\047AntiLimitEpistemicGate." $2 "\047 does not depend on any axioms"}' \
  AntiLimitEpistemicGate.lean > "$work/expected"
test -s "$work/expected"
diff -u "$work/expected" "$work/report"
echo "THEOREM_COUNT=$(wc -l < "$work/report")"
echo "AXIOMS_NONEMPTY=0"
