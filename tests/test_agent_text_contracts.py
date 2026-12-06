"""
Agent-facing text may only say what the code does. Each rule below used to live as prose in
AGENTS.md / CONTRIBUTING.md / the aletheia-research skill and is now checked instead:

  * every `aletheia <subcommand> --flag` named in a doc exists in `aletheia.cli.build_parser()`
    (a subcommand a spec proposal lists as planned may be named only inside spec/proposals/);
  * every relative Markdown link in a doc resolves to a file or directory in the repo;
  * a heading of the form "The <N> <Things>" that opens a list or table has exactly N items;
  * a line that says `aletheia diagnose` flags CS-xx ids names only ids diagnose implements;
  * the release version agrees across pyproject.toml, aletheia.__version__, every plugin.json,
    and the newest released CHANGELOG heading;
  * `aletheia install --target repo` ships adapters/repo/AGENTS.md (the research protocol), never
    this repository's own root instructions;
  * spec / schema changes carry a CHANGELOG entry and a regression test (tests/spec_change_gate.py);
  * the text agents load automatically when they open this repository stays within the budget that
    the pre-registered ablation in evidence/track-agent-text-ablation/ supports (root AGENTS.md only,
    no auto-loaded skill or rule directories).

Every rule is derived from the code or the files at test time (no pinned lists of commands, flags,
or files), so the checks hold whichever open pull request merges first.

Zero external dependencies. Zero bare assert statements (100% R4 parity across `-I -B`, `-I -O -B`,
and `-I -B -W error`).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
import tomllib
import time
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

from aletheia import __version__
from aletheia.cli import build_parser
from aletheia.diagnose import diagnose_expedition
from aletheia.installer import _build_install_plan
import spec_change_gate

# Every doc an agent or contributor may be pointed at. Evidence, studies and captures are records of
# past runs and may name historical commands; CHANGELOG is history.
DOC_GLOBS = (
    "*.md",
    ".agents/**/*.md",
    ".claude/**/*.md",
    ".cursor/**/*.mdc",
    "adapters/**/*.md",
    "adapters/**/*.mdc",
    "prompts/**/*.md",
    "domains/**/*.md",
    "spec/**/*.md",
    "examples/**/*.md",
)
NOT_DOCS = ("CHANGELOG.md",)
HTML_GLOBS = ("docs/**/*.html",)


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def doc_files(globs: tuple[str, ...] = DOC_GLOBS) -> list[Path]:
    out: set[Path] = set()
    for pattern in globs:
        for p in ROOT.glob(pattern):
            rel = p.relative_to(ROOT).as_posix()
            if p.is_file() and rel not in NOT_DOCS and ".git/" not in rel:
                out.add(p)
    return sorted(out)


def _rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


# --------------------------------------------------------------------------------------------
# 1. CLI references
# --------------------------------------------------------------------------------------------

def cli_catalog() -> dict[str, frozenset[str]]:
    """Map every `aletheia` subcommand to the option strings its parser accepts."""
    catalog: dict[str, frozenset[str]] = {}
    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                catalog[name] = frozenset(o for a in sub._actions for o in a.option_strings)
    _req(len(catalog) > 0, "aletheia.cli.build_parser() exposes no subcommands")
    return catalog


_CMD_RE = re.compile(
    r"(?:python3?(?:\s+-[A-Za-z]+(?:\s+error)?)*\s+-m\s+aletheia|(?<![\w/.#-])aletheia)"
    r"[ \t]+([a-z][a-z0-9-]*)((?:[ \t]+[^\s`|;&)]+)*)"
)
_FLAG_RE = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*)")
# `python3 -m aletheia audit-check .` (`--lean-audit`, `--strict-ancestors`): flags listed in
# backtick spans inside the parenthesis that directly follows a command span.
# Each separator matches in exactly one way (a comma with optional spaces, or spaces alone), so the
# match stays linear; two adjacent `\s*` here backtracked exponentially (CodeQL py/redos).
_FLAG_SPAN = r"`--[a-z][a-z0-9-]*(?:\s[^`]*)?`"
_TRAILING_FLAGS_RE = re.compile(
    r"\A\s*\(\s*(" + _FLAG_SPAN + r"(?:(?:\s*,\s*|\s+)" + _FLAG_SPAN + r")*)(?:\s*,)?\s*\)"
)
# A spec proposal may describe subcommands it plans to add: "the planned `aletheia x`" or
# "CLI wiring ... (`aletheia x`, `aletheia y`) ... deferred". Only spec/proposals/ may do so.
_PLANNED_CONTEXT_RE = re.compile(r"\b(planned|deferred|follow-up|follow up|post-merge)\b", re.IGNORECASE)


def _code_spans(text: str, is_html: bool) -> list[tuple[int, int, str]]:
    """(offset, end, content) of fenced blocks, inline code spans and HTML <code> elements."""
    spans: list[tuple[int, int, str]] = []
    taken: list[tuple[int, int]] = []
    for m in re.finditer(r"```[^\n]*\n(.*?)```", text, re.S):
        spans.append((m.start(1), m.end(), m.group(1)))
        taken.append((m.start(), m.end()))
    for m in re.finditer(r"`([^`\n]+)`", text):
        if any(a <= m.start() < b for a, b in taken):
            continue
        spans.append((m.start(1), m.end(), m.group(1)))
    if is_html:
        for m in re.finditer(r"<code>(.*?)</code>", text, re.S):
            spans.append((m.start(1), m.end(), re.sub(r"<[^>]+>", "", m.group(1))))
    return sorted(spans)


def cli_reference_problems(rel: str, text: str, catalog: dict[str, frozenset[str]]) -> list[str]:
    problems: list[str] = []
    is_html = rel.endswith(".html")
    in_proposal = rel.startswith("spec/proposals/")
    for off, end, span in _code_spans(text, is_html):
        trailing = _TRAILING_FLAGS_RE.match(text[end:])
        for line_off, line in _iter_lines(span):
            for m in _CMD_RE.finditer(line):
                sub, rest = m.group(1), m.group(2)
                lineno = text.count("\n", 0, off + line_off) + 1
                if sub not in catalog:
                    line_text = text.splitlines()[lineno - 1] if lineno - 1 < len(text.splitlines()) else ""
                    if in_proposal and _PLANNED_CONTEXT_RE.search(line_text):
                        continue
                    problems.append(f"{rel}:{lineno}: `aletheia {sub}` is not a subcommand of aletheia")
                    continue
                flags = _FLAG_RE.findall(rest)
                if trailing is not None and m.end() == len(line) and line_off + len(line) == len(span):
                    flags += _FLAG_RE.findall(trailing.group(1))
                for flag in flags:
                    if flag not in catalog[sub]:
                        problems.append(f"{rel}:{lineno}: `aletheia {sub}` has no option {flag}")
    return problems


def _iter_lines(span: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    pos = 0
    for line in span.split("\n"):
        out.append((pos, line))
        pos += len(line) + 1
    return out


# --------------------------------------------------------------------------------------------
# 2. Relative links
# --------------------------------------------------------------------------------------------

_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")


def broken_relative_links(path: Path, text: str) -> list[str]:
    stripped = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out: list[str] = []
    for m in _LINK_RE.finditer(stripped):
        target = m.group(1)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
            continue
        target_path = target.split("#", 1)[0].split("?", 1)[0]
        if not target_path:
            continue
        resolved = (path.parent / target_path).resolve()
        if not resolved.exists():
            lineno = stripped.count("\n", 0, m.start()) + 1
            out.append(f"{_rel(path)}:{lineno}: broken link {target}")
    return out


# --------------------------------------------------------------------------------------------
# 3. "The <N> <Things>" headings bind the length of the list or table they open
# --------------------------------------------------------------------------------------------

_NUMBER_WORDS = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
_COUNT_HEADING_RE = re.compile(
    r"^(#{1,6})\s+(?:\d+(?:\.\d+)*\.?\s+)?The\s+(\d+|" + "|".join(_NUMBER_WORDS) + r")[ -]([A-Za-z][\w-]*)",
    re.IGNORECASE,
)
_TABLE_SEP_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")


def count_heading_problems(rel: str, text: str) -> list[str]:
    lines = text.split("\n")
    out: list[str] = []
    for i, line in enumerate(lines):
        m = _COUNT_HEADING_RE.match(line)
        if m is None:
            continue
        word = m.group(2).lower()
        n = int(word) if word.isdigit() else _NUMBER_WORDS[word]
        level = len(m.group(1))
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines):
            continue
        first = lines[j]
        items = 0
        if re.match(r"^\d+[.)]\s", first):
            k = j
            while k < len(lines) and not re.match(r"^#{1,%d}\s" % level, lines[k]):
                if re.match(r"^\d+[.)]\s", lines[k]):
                    items += 1
                k += 1
        elif first.lstrip().startswith("|") and j + 1 < len(lines) and _TABLE_SEP_RE.match(lines[j + 1]):
            k = j + 2
            while k < len(lines) and lines[k].lstrip().startswith("|"):
                items += 1
                k += 1
        else:
            continue
        if items != n:
            out.append(f"{rel}:{i + 1}: heading says {n} but the list/table under it has {items} items: {line.strip()[:90]}")
    return out


# --------------------------------------------------------------------------------------------
# 4. Claims about which CS-xx patterns `aletheia diagnose` flags
# --------------------------------------------------------------------------------------------

# Files and directories that coding agents load automatically when they open a repository.
AUTOLOAD_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", ".windsurfrules", ".github/copilot-instructions.md")
AUTOLOAD_DIRS = (".agents", ".claude", ".cursor", ".gemini", ".windsurf", ".github/instructions")
# Condition C of the ablation (341 bytes) won; neither the 2.9 KB nor the 28 KB instruction set beat it
# by the pre-registered margin. The cap leaves room for small edits, not for a second protocol.
ROOT_INSTRUCTION_BUDGET = 512
BUDGET_HINT = (
    "agents working on this repository load these files automatically; the ablation in "
    "evidence/track-agent-text-ablation/ found no benefit from more text. Put method text in "
    "adapters/repo/AGENTS.md (what `aletheia install --target repo` ships) or adapters/<platform>/, "
    "and turn rules into tests or lints"
)


def root_instruction_problems(root: Path, budget: int = ROOT_INSTRUCTION_BUDGET) -> list[str]:
    """Auto-loaded agent text at `root`: total bytes within `budget`, no auto-loaded skill/rule dirs."""
    problems: list[str] = []
    total = 0
    for rel in AUTOLOAD_FILES:
        p = root / rel
        if p.is_file():
            total += len(p.read_bytes())
    if total > budget:
        problems.append(f"auto-loaded instruction files hold {total} bytes > budget {budget}")
    for rel in AUTOLOAD_DIRS:
        if (root / rel).exists():
            problems.append(f"{rel}/ is loaded automatically by coding agents")
    return problems


def diagnose_pattern_ids() -> frozenset[str]:
    with tempfile.TemporaryDirectory(prefix="aletheia_t_agent_text_") as td:
        res = diagnose_expedition(Path(td))
    ids = frozenset(str(p["id"]) for p in res["patterns"])
    _req(len(ids) > 0, "diagnose_expedition reported no pattern ids")
    return ids


_CS_RANGE_RE = re.compile(r"CS-(\d{2})`?\s*(?:\.\.|–|—|-|to)\s*`?CS-(\d{2})")
_CS_ID_RE = re.compile(r"CS-(\d{2})")
_DIAGNOSE_CLAIM_RE = re.compile(r"(?:flagged|checked|detected|automated|run)\s+(?:by|in)\s+`?(?:python3 -m )?aletheia diagnose|aletheia diagnose\b[^\n#]*#\s*(?:checks|flags|detects)", re.IGNORECASE)


def diagnose_claim_problems(rel: str, text: str, implemented: frozenset[str]) -> list[str]:
    """A line that attributes CS ids to diagnose (or heads a list of them) may name only implemented ids."""
    out: list[str] = []
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if _DIAGNOSE_CLAIM_RE.search(line) is None:
            continue
        named: set[str] = set()
        for a, b in _CS_RANGE_RE.findall(line):
            named.update(f"CS-{k:02d}" for k in range(int(a), int(b) + 1))
        body = [line]
        if line.lstrip().startswith("#"):
            # a heading: the ids are the items of the list it opens
            level = len(line) - len(line.lstrip("#"))
            for nxt in lines[i + 1:]:
                if re.match(r"^#{1,%d}\s" % level, nxt):
                    break
                body.append(nxt)
        if not named:
            named.update(f"CS-{x}" for x in _CS_ID_RE.findall("\n".join(body)))
        extra = sorted(named - implemented)
        if extra:
            out.append(f"{rel}:{i + 1}: attributes {', '.join(extra)} to `aletheia diagnose`, which implements {min(implemented)}..{max(implemented)} only")
    return out


# --------------------------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------------------------

class TestCliReferences(unittest.TestCase):
    def test_controls(self) -> None:
        cat = {"audit-check": frozenset({"--json", "--lean-audit"}), "mutate": frozenset({"--max-mutants"})}
        must_flag = (
            ("AGENTS.md", "Run `python3 -m aletheia audit-chek .`."),
            ("AGENTS.md", "Run `aletheia audit-check . --strict-everything`."),
            ("AGENTS.md", "```bash\npython3 -I -O -B -m aletheia mutate x.py --max-mutant 0\n```\n"),
            ("AGENTS.md", "Run `python3 -m aletheia audit-check .` (`--lean-audit`, `--bogus`)."),
            ("README.md", "the planned `aletheia flow-audit` subcommand"),  # planned only allowed in proposals
            ("docs/x.html", "<pre><code>python3 -m aletheia nope</code></pre>"),
        )
        for rel, text in must_flag:
            _req(cli_reference_problems(rel, text, cat) != [], f"not flagged: {text!r}")
        must_pass = (
            ("AGENTS.md", "Run `python3 -m aletheia audit-check . --json` and `aletheia mutate x.py --max-mutants 0`."),
            ("AGENTS.md", "Run `python3 -m aletheia audit-check .` (`--lean-audit`, `--json`)."),
            ("AGENTS.md", "See `Foundation-0/aletheia` and the `aletheia-research` skill (`aletheia#3`)."),
            ("AGENTS.md", "Import `aletheia.cli` or run `python3 -m aletheia.flow_audit --self-test`."),
            ("spec/proposals/X.md", "Expose `aletheia flow-audit` alongside the planned `aletheia zone-b-fuzz` subcommand."),
        )
        for rel, text in must_pass:
            got = cli_reference_problems(rel, text, cat)
            _req(got == [], f"flagged legitimate text {text!r}: {got}")

    def test_trailing_flag_list_matches_in_linear_time(self) -> None:
        # An unclosed list of flag spans made the earlier pattern backtrack exponentially
        # (about 17 s at 26 items, doubling per item); the current one takes microseconds.
        for text in ("(`--a`" + " `--a`" * 26, "(`--a`" + ", `--a`" * 26 + ",", "(`--a`" + " `--a`" * 20000 + ")"):
            t0 = time.perf_counter()
            _TRAILING_FLAGS_RE.match(text)
            elapsed = time.perf_counter() - t0
            _req(elapsed < 2.0, f"trailing-flag pattern took {elapsed:.2f}s on {len(text)} chars")
        for text, want in (
            ("(`--lean-audit`, `--json`)", ["--lean-audit", "--json"]),
            (" (`--lean-audit`,`--json`,)", ["--lean-audit", "--json"]),
            ("(`--lean-audit` `--dest <path>`)", ["--lean-audit", "--dest"]),
            ("(`--x`, see below)", None),
            ("(`--x`,, `--y`)", None),
        ):
            m = _TRAILING_FLAGS_RE.match(text)
            got = None if m is None else _FLAG_RE.findall(m.group(1))
            _req(got == want, f"{text!r}: got {got}, want {want}")

    def test_docs_name_only_real_subcommands_and_flags(self) -> None:
        cat = cli_catalog()
        problems: list[str] = []
        for path in doc_files() + doc_files(HTML_GLOBS):
            problems += cli_reference_problems(_rel(path), path.read_text(encoding="utf-8"), cat)
        _req(problems == [], "docs name CLI commands or options that do not exist:\n" + "\n".join(problems))


class TestRelativeLinks(unittest.TestCase):
    def test_controls(self) -> None:
        here = ROOT / "AGENTS.md"
        _req(broken_relative_links(here, "[x](no/such/file.md)") != [], "broken link not flagged")
        _req(broken_relative_links(here, "[x](spec/LAWS_AND_GATES.md#4-contracts)") == [], "anchor link flagged")
        _req(broken_relative_links(here, "[x](https://example.org/a) [y](#top)") == [], "url/anchor flagged")
        _req(broken_relative_links(here, "```\n[x](no/such)\n```\n") == [], "link inside code fence flagged")

    def test_every_relative_link_resolves(self) -> None:
        problems: list[str] = []
        for path in doc_files():
            problems += broken_relative_links(path, path.read_text(encoding="utf-8"))
        _req(problems == [], "broken relative links:\n" + "\n".join(problems))


class TestCountHeadings(unittest.TestCase):
    def test_controls(self) -> None:
        bad = "## 3. The 12 Cave-Shadow Anti-Patterns\n\n" + "".join(f"{k}. item\n" for k in range(1, 15))
        _req(count_heading_problems("x.md", bad) != [], "12-vs-14 heading not flagged")
        bad_table = "## The Seven Contracts\n\n| a | b |\n|---|---|\n| 1 | x |\n| 2 | y |\n"
        _req(count_heading_problems("x.md", bad_table) != [], "7-vs-2 table not flagged")
        ok = "## The Ten Gates\n\n" + "".join(f"{k}. gate\n" for k in range(1, 11)) + "\n## Next\n1. other\n"
        _req(count_heading_problems("x.md", ok) == [], "correct heading flagged")
        prose = "## The Four Pillars\n\n### 3.1 First\n1. a\n2. b\n"
        _req(count_heading_problems("x.md", prose) == [], "heading over subsections flagged")

    def test_count_headings_match_their_lists(self) -> None:
        problems: list[str] = []
        for path in doc_files():
            problems += count_heading_problems(_rel(path), path.read_text(encoding="utf-8"))
        _req(problems == [], "count headings disagree with their lists:\n" + "\n".join(problems))


class TestDiagnoseClaims(unittest.TestCase):
    def test_controls(self) -> None:
        impl = frozenset(f"CS-{k:02d}" for k in range(1, 13))
        heading = "## 3. The Cave-Shadow Anti-Patterns (Flagged by `aletheia diagnose`)\n\n1. (`CS-01`)\n2. (`CS-13`)\n"
        _req(diagnose_claim_problems("x.md", heading, impl) != [], "CS-13 under a diagnose heading not flagged")
        line = "python3 -m aletheia diagnose x   # checks CS-01..CS-14\n"
        _req(diagnose_claim_problems("x.md", line, impl) != [], "CS-01..CS-14 diagnose claim not flagged")
        ok = "python3 -m aletheia diagnose x   # checks CS-01..CS-12 (incl. root frontier_portals.md)\n"
        _req(diagnose_claim_problems("x.md", ok, impl) == [], "correct diagnose claim flagged")
        scoped = "Automated heuristics for `CS-01`–`CS-12` run in `aletheia diagnose`; `CS-13` is enforced by Gate 9.\n"
        _req(diagnose_claim_problems("x.md", scoped, impl) == [], "scoped spec sentence flagged")

    def test_docs_attribute_only_implemented_patterns_to_diagnose(self) -> None:
        implemented = diagnose_pattern_ids()
        problems: list[str] = []
        for path in doc_files():
            problems += diagnose_claim_problems(_rel(path), path.read_text(encoding="utf-8"), implemented)
        _req(problems == [], "docs credit diagnose with patterns it does not implement:\n" + "\n".join(problems))


class TestVersionAgreement(unittest.TestCase):
    def test_versions_agree(self) -> None:
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        _req(pyproject == __version__, f"pyproject.toml {pyproject} != aletheia.__version__ {__version__}")
        manifests = sorted(p for p in ROOT.glob("**/plugin.json") if ".git" not in p.parts and "evidence" not in p.parts)
        _req(manifests != [], "no plugin.json manifests found")
        for m in manifests:
            data = json.loads(m.read_text(encoding="utf-8"))
            if "version" in data:
                _req(data["version"] == __version__, f"{_rel(m)} version {data['version']} != {__version__}")
        released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        _req(released != [], "CHANGELOG.md has no released `## [x.y.z]` heading")
        _req(released[0] == __version__, f"newest released CHANGELOG heading {released[0]} != {__version__}")


class TestInstallerPayloadIsNotRootInstructions(unittest.TestCase):
    def test_repo_target_ships_the_protocol_payload(self) -> None:
        payload = ROOT / "adapters" / "repo" / "AGENTS.md"
        _req(payload.is_file(), "adapters/repo/AGENTS.md (install --target repo payload) is missing")
        plan = dict(_build_install_plan("repo", ROOT))
        _req(plan["AGENTS.md"] == payload.read_text(encoding="utf-8"), "install --target repo does not ship adapters/repo/AGENTS.md")

    def test_root_agents_md_is_only_a_fallback_for_other_source_trees(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_t_agent_text_") as td:
            src = Path(td)
            (src / "AGENTS.md").write_text("ROOT ONLY\n", encoding="utf-8")
            _req(dict(_build_install_plan("repo", src))["AGENTS.md"] == "ROOT ONLY\n", "root AGENTS.md fallback lost")
            (src / "adapters" / "repo").mkdir(parents=True)
            (src / "adapters" / "repo" / "AGENTS.md").write_text("PAYLOAD\n", encoding="utf-8")
            _req(dict(_build_install_plan("repo", src))["AGENTS.md"] == "PAYLOAD\n", "payload does not win over root")


class TestRootInstructionBudget(unittest.TestCase):
    def test_repository_root(self) -> None:
        problems = root_instruction_problems(ROOT)
        _req(problems == [], "; ".join(problems) + f" ({BUDGET_HINT})")

    def test_controls(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_t_agent_text_") as td:
            root = Path(td)
            _req(root_instruction_problems(root) == [], "empty root must pass")
            (root / "AGENTS.md").write_text("x" * 300, encoding="utf-8")
            _req(root_instruction_problems(root) == [], "300 bytes must pass a 512-byte budget")
            (root / "CLAUDE.md").write_text("y" * 300, encoding="utf-8")
            _req(len(root_instruction_problems(root)) == 1, "files are summed: 600 bytes must be flagged")
            (root / "CLAUDE.md").unlink()
            (root / ".claude" / "skills" / "s").mkdir(parents=True)
            _req(any(".claude/" in p for p in root_instruction_problems(root)), "an auto-loaded skill dir must be flagged")

    def test_moved_antigravity_plugin_is_still_installed(self) -> None:
        src = ROOT / "adapters" / "antigravity" / "aletheia-research"
        want = sorted(p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file())
        got = sorted(rel for rel, _ in _build_install_plan("antigravity", ROOT))
        _req(want != [] and got == want, f"install --target antigravity ships {got}, expected {want}")


class TestSpecChangeGate(unittest.TestCase):
    def test_gate(self) -> None:
        cases = (
            (["README.md"], True),
            (["spec/LAWS_AND_GATES.md"], False),
            (["spec/LAWS_AND_GATES.md", "CHANGELOG.md"], False),
            (["spec/LAWS_AND_GATES.md", "tests/test_x.py"], False),
            (["spec/LAWS_AND_GATES.md", "CHANGELOG.md", "tests/test_x.py"], True),
            (["schemas/audit_receipt.v1.schema.json", "CHANGELOG.md", "tests/test_schema.py"], True),
            (["schemas/audit_receipt.v1.schema.json", "CHANGELOG.md", "tests/helper.py"], False),
            (["schemas/sub/x.json"], True),  # only top-level schemas/*.json are spec
            (["spec/proposals/NEW.md"], True),  # proposals are not the normative spec
        )
        for paths, want in cases:
            got = spec_change_gate.evaluate(paths)["passed"]
            _req(got is want, f"spec_change_gate.evaluate({paths}) passed={got}, want {want}")
        _req(spec_change_gate.main(["--bogus"]) == 2, "usage error is not exit 2")

    def test_changelog_advisory(self) -> None:
        cases = (
            (["aletheia/cli.py", "tests/test_cli.py"], 1),  # must flag: code without an entry
            (["aletheia/cli.py", "CHANGELOG.md"], 0),
            (["tests/test_cli.py", "README.md"], 0),  # no package code
            (["aletheia/data/x.json"], 0),  # only .py under aletheia/
        )
        for paths, want in cases:
            res = spec_change_gate.evaluate(paths)
            _req(len(res["advisories"]) == want, f"advisories for {paths}: {res['advisories']}")
            _req(res["passed"] is True, f"the advisory must never fail the gate: {paths}")


if __name__ == "__main__":
    unittest.main()
