# Frontier freshness: what one mapping session after the December 2026 proofs taught about the method

**Status:** Field report with proposals, not adopted. Adoption is for the
method's maintainers. AI-assisted; no human has reviewed it.

Date: 19 December 2026.

## What happened

One session was asked which results had become reachable after the December
2026 Lean proofs (the Riemann hypothesis and its extensions, abc with an
explicit constant, effective Roth, Siegel and Mordell, Vojta, Bombieri–Lang,
Zilber–Pink). Its outputs are a frontier atlas in math0
(`studies/post-abc-frontier-atlas`, with 16 portals in the
`aletheia.frontier_portal.v1` schema) and a reading note in continuum
(`studies/after-the-proofs-derivative-and-non-tree-distance`).

This report records what went wrong, what worked, and six changes to practice
that follow. Each proposal names the failure it answers and a test that would
show it is not worth having.

## Failures observed

**F1. Stale frontier.** The session's first list of "new consequences" was
drawn from what was open at the model's training cutoff. Most of it was already
proved in the release or in a second repository. The explicit Skolem bound, the
sum-product theorem in number fields, uniform Mordell, Fermat with an explicit
exponent bound and about sixty more were all taken. Only after reading the
theorem files line by line did a list of untaken items exist. The same error ran
the other way: several targets were first labelled infeasible on the strength
of pre-release beliefs.

**F2. Hypothesis conflation.** "Conditional on GRH" covers at least five
different hypotheses. The release proves the Riemann hypothesis for Dirichlet
L-functions, Dedekind zeta functions and Artin L-functions. It does not prove
it for L-functions of modular forms or elliptic curves. A first-pass harvest
list mixed results of both kinds.

**F3. Explicit taken for feasible.** An explicit constant was read as an
invitation to "check the finite range". The abc constant is `exp(2^2^113)` at
the exponent that Waring's problem needs. No finite check follows from it.

**F4. Fan-out before commit.** Eleven parallel agents were started before
anything had been committed. The usage limit was reached, nine of them returned
nothing, and for several hours the only durable output was two inventory files
in a scratch directory. A planned triage of 1,387 open formal statements was
never completed.

**F5. Summary drift.** After a context reset, the working summary said the
proof's substitutes for derivatives were arithmetic derivatives in the usual
sense. The source file says in so many words that they are not Buium's
p-derivations. The error was caught only because the file head was re-read
before writing.

**F6. The same failure again, inside the session that named it.** After this
report was first written, the session drafted a table of open formal statements
"one composition away" and delegated a Lean proof of the bridge they needed.
Both the bridge and the delegated proofs already existed: on the release's own
list of completed bridges, which the session had copied into its ledger hours
earlier, and in a sibling study that had been merged into the default branch
while the session was running. A reviewer's comment citing the merged study is
what exposed it. The delegated work was stopped and the table rewritten as a
reconciliation. Two things failed: the session did not re-read its own ledger
before proposing, and it did not re-fetch the default branch before delegating.

**F7. A reading note with seven errors.** The session wrote a note for the
continuum repository from the opening comments of the upstream files. A review
found seven errors and every one held up when checked against the source. Their
kinds, because the kinds repeat:

- *An unsettled point that the source settles.* The note said a question
  "could not be settled from the comment". The answer was in the docstring of
  the definition the note was about, a few lines from the statement it quoted.
- *A property attributed to the wrong step.* Large constants were blamed on a
  diagonal argument that is qualitative; they come from a later part. A measure
  on one period of a circle was read as "all scales at once".
- *A direction reversed.* A heat flow was described as running backwards when
  the smoothing direction was meant.
- *A scaling law stated without a one-line check.* A defect was said to be of
  second order in size for a norm. A norm is homogeneous, so it is linear; the
  second order was in another variable.
- *A sibling study cited for the opposite of what it contains.*
- *A test left as "to do" that takes five minutes by hand.* A kill condition
  was written for a closed-form computation. The reviewer did the computation
  and the kill fired.
- *A citation left as "from memory, check before citing" in a pushed file.*

None of these needed a proof to catch. Each needed either reading the passage
next to the one quoted, or doing the smallest instance by hand.

**F8. The stale frontier a third time.** The session closed Pillai's
conjecture in its Formal Conjectures form by restating an upstream theorem,
and reported it as a closure. A sibling study, on the default branch before
the session began, already had the theorem with coefficients and an explicit
bound. The session had cited that study by name for its other results and had
not read the file. It was noticed only when someone merged the default branch
into the session's branch and the session read the incoming study's table.
The repair took ten minutes: credit the sibling theorem and derive the Formal
Conjectures form from it, which gives a bound the first version lacked. F1
and F6 were about what is taken upstream and on the default branch at large.
This one is narrower: a study already cited, not opened.

**F9. And a fourth: the closures themselves were six days old.** A reviewer
then pointed out that Erdős 373 and the four Artin statements had been closed
in public six days before the session did it, by the same composition over
OpenAI's library, in two repositories by the author of a package the session
was depending on. One of them is named in that package's successor README.
The same reviewer's open pull request in the team repository, created half an
hour before the session's commit, contained a self-contained proof of
Erdős 373. The session's "freshness check" had been two web searches and a
look at the default branch. It did not open the other repositories of an
author it was citing, did not query the registry beyond the two entries it
was using, and did not list open pull requests. The claim of a closure stood
in the repository for about two hours.

What the review also showed, on the positive side: handed the pointer, the
session could check each claim against source within minutes, reproduce part
of the reviewer's own unmerged work by building it, and turn a constant the
reviewer supplied into a checked theorem inside an hour. The session is a
poor finder of prior art and a fast verifier of it. The method should use it
accordingly.

## What worked

**W1. Read the bound for its shape.** The effective Siegel bound upstream is
polynomial in the degree of the curve and linear in the height of its
coefficients. Existence of a bound gives decidability. Polynomial shape gives
more: polynomial bit-length of solutions and membership in NP. That corollary
is not in the release. It was found by asking what kind of function the bound
is, after the question "is there a bound" had been answered by someone else.

**W2. A budget table.** For each famous finite-range problem, compute in exact
arithmetic how small the constant would have to be to meet the published search
limit. This turned F3 into a number (about 11.8 million bits against `2^2^113`)
and redirected effort from "improve the general constant" to "build a
certificate for the special family".

**W3. Shape hypotheses in Lean.** The upstream development takes a long time to
build. The session's Lean file states the upstream theorem as a hypothesis,
copied character for character into a `Prop`, proves the consequence from it in
seconds against plain Mathlib, and leaves the one-line bridge in a comment. The
result is labelled conditional. This keeps the new argument small enough to
check and makes the dependency explicit.

**W4. Statement comparison before proof.** Artin's primitive root conjecture
was proved in Lean earlier in December conditional on a hypothesis written in
one library. The hypothesis has since been proved in Lean in another. Reading
the two definitions side by side showed that they are the same statement with
arguments reordered. No mathematics is needed to finish, only a build that
contains both.

## Proposals

### P1. A freshness check before any open/closed/infeasible label

Before a target is labelled open, closed or infeasible, re-pull the sources
that could have changed the answer and record their pins beside the label: the
head of the formal statement libraries used, the verification page of any
release in play, the theorem directory of each upstream proof repository, and
any competing repository. Search them for the target by theorem name and by
its key terms. A label without pins is a `hypothesis`, whatever the model
believes.

The sources include two that are easy to forget because they are one's own:
the ledger written earlier in the same session, and the team's default branch,
which must be re-fetched before any delegation and before any claim that
something is not yet done. F6 happened with both of these to hand.

In a field that moves weekly, the model's prior about what is open is the least
reliable input in the room, and a team working in parallel moves daily. The
check costs minutes.

*Kill:* if over the next ten frontier labels the check changes none of them,
drop it to a spot check.

### P2. A hypothesis-flavour column

Every conditional result entered in an atlas, ledger or portal carries the
exact hypothesis it uses, taken from the paper's statement and, where the
abstract is vague, from the section that uses it. For the Riemann family the
flavours that mattered here were: Riemann zeta; Dirichlet; Dedekind; Artin;
Hecke characters of infinite order; modular forms and elliptic curves; Selberg
class. For abc: the exponent, whether the constant must be explicit, whether
uniformity in the number field is needed.

Two worked cases from the session. The solution of `x² + y³ = z¹¹` by Freitas,
Naskręcki and Stoll uses the hypothesis only to certify class groups of five
number fields, so it is now unconditional. The proof that Elkies's curve has
rank exactly 28 uses it both for class groups and for an elliptic L-function;
it needs a section-level reading before any label.

If the portal schema is extended, an optional `hypothesis_flavour` string and
an optional `source_pins` array would hold this. That is a suggestion to the
schema's owners.

*Kill:* if the column is the same value on every row of a harvest, it is not
discriminating and can go.

### P3. A shape gate on every effective bound

When a bound becomes available, record for each parameter whether it enters
polynomially, exponentially, or as a tower, and then ask three separate
questions. Does a computable bound give a decision procedure? Does polynomial
shape give a complexity class? Is the number small enough for a finite check,
with the budget computed exactly? The third is rarely yes and must never be
assumed from the first.

*Kill:* if the gate yields no corollary beyond decidability on the next three
effective theorems examined, keep only the budget computation.

### P4. Composition first

Before any new mathematics, list pairs of existing formal artefacts where one
proves a hypothesis the other assumes. For each pair, compare the two
statements of the shared hypothesis as text. Where they agree, the remaining
work is engineering and should be done first. Where they differ, the difference
is itself a finding and goes in the ledger.

*Kill:* none needed. This is ordering, and it is cheap.

**Tried once, later in the same session.** (Read F8 and F9 with this: all six
had been closed before, five of them in public six days earlier. The
procedural lessons below stand; the word "closed" does not mean "first".)
Six statements that Formal
Conjectures marks open were closed this way in under an hour of wall time, on top of
an upstream build that was already running:
Erdős 373, the four Artin primitive root statements, and Pillai's conjecture
(`math0`, `studies/erdos-373-artin-closures`). None needed new mathematics.
What the run showed about the procedure:

1. The registry entry of a conditional proof names a public repository and a
   pinned commit. Fetch it, read it for build-time code execution, then build.
2. Expect a version gap. One conditional proof was a Lean minor version behind
   the proof of its hypothesis. The port was five lines. Budget for it; do not
   assume the two halves share a toolchain.
3. The composition can fail for reasons that are not mathematics. Here a
   structure that is not a class instance made unification unfold a splitting
   field and time out; restating the upstream theorem with explicit structure
   arguments fixed it.
4. Check the statement, not only the proof: copy the definitions from the
   statement library into the file and let the kernel compare.
5. The independent checker needed an unlimited stack on modules importing the
   large upstream development. A crash there was an environment limit, not a
   proof failure; say which it was in the receipt.
6. Say whose work each half is. The result is a composition and its write-up
   should not read as a proof of the conjecture by the composer.

One action in this run was blocked by the tool-permission layer and resumed
only after the user approved it. The work that did not depend on it continued
in the meantime. That ordering cost nothing and is the right default.

### P5. Audit definitions before proofs

The upstream authors say that their hand-written definitions (general type,
Faltings height, Shimura varieties) are not proved to agree with the standard
ones, and that no person has read the proof in full. A kernel-checked proof of
a mis-stated theorem is the main residual risk in this whole area, and it sits
in the definitions. Two independent routes to overlapping theorems now exist.
Comparing their statements of the same theorem, definition by definition, is an
audit that needs no proof search and can falsify.

*Kill:* if the two routes share their definitions by import, the comparison is
empty and a textbook comparison is the only option.

### P6. Commit before fan-out

No parallel fan-out until one commit containing the core findings is pushed.
Each delegated worker writes partial results to disk as it goes, so that a
budget stop leaves something. Cap the first wave at a size whose total cost has
been estimated against the remaining budget. Re-read primary sources for any
load-bearing sentence after a context reset (F5).

*Kill:* not a hypothesis. A rule from one expensive mistake.

### P7. Three checks before a reading note is pushed

From F7. Before a note that reports what a source says is pushed:

1. For every sentence of the form "X comes from step Y", open step Y and find
   the words that say so. If they are not there, the sentence goes.
2. For every scaling or direction claim, do the smallest instance by hand and
   write the instance into the note.
3. For every test with a kill condition, ask whether it can be decided on
   paper now. If it can, decide it and record the outcome; do not list it as
   untested.

No placeholder of the form "check before citing" may be pushed. Either the
check is done or the sentence is removed.

A fourth check, from F8: before reporting a statement as closed, search this
repository's own Lean sources for its name and for its equation, not only the
READMEs. A study cited for one result may hold another.

### P8. A prior-art protocol for any claimed closure

From F9. P1 said to check freshness and did not say how, and "two web
searches" passed for a check. Before the word "closed" is written about a
named open statement, all of the following, each recorded with what was
found:

1. The formal name of the statement, searched as an exact string on the code
   hosts, not as a web query.
2. Every other public repository of each author whose package is being
   composed, listed and skimmed.
3. The registry or tracker where such closures are filed, searched by
   statement name, not only at the entries already in hand.
4. This repository's open pull requests, by title and by changed file names.
5. A sentence in the study's status saying which of 1 to 4 were done.

And one structural change: when a session has composed something, hand the
claim to a second reader whose only job is to find it already done, before it
is reported as a result. In this session that reader existed only by luck.

*Kill:* if a closure that followed all five steps is again found to be
preceded, the steps are not the remedy; record which source would have
shown it and add that source, or stop reporting closures without an outside
check.

*Kill:* if a later note that followed these three checks still draws as many
corrections of the same kinds in review, the checks are not the remedy and
the note should have been read against the source by a second reader before
it was pushed.

## What this report does not claim

It reports one session. Only P4 has been tried after being written down, once.
P7 was written after the review that prompted it and has not been tried. P8 likewise. The trial of P4 recorded above
counted six statements closed; five of them had been closed by others six days
before and the sixth was already in the team's repository with a bound.
The one that was needed a second time (P1) was not applied until a reviewer
forced it. The count of failures is a count of the ones noticed.
