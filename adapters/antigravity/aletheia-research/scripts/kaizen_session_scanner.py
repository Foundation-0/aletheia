#!/usr/bin/env python3
"""Cursor-watermarked rolling-window Kaizen scanner & fail-closed backup helper (`SOP-21` / `CS-30`).

Reads strictly `[watermark + 1 .. head]` across swarm board logs, session transcripts,
and `AUDIT-*.md` verification reports with zero duplicate rescanning, runs deterministic
quantitative detectors `K-01..K-06`, manages fail-closed pre-edit backups and atomic
rollbacks, and renders deterministic 4-part Markdown user notification cards.

Stdlib-only, zero bare asserts, LF-only, R4-parity safe across `-I -B`, `-I -O -B`,
and `-I -B -W error`.
"""
from __future__ import annotations

import argparse
from collections import defaultdict, deque
import errno as _errno
import fnmatch
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from typing import Any, Iterator


SCHEMA_WATERMARK = "aletheia.kaizen_watermark.v1"
SCHEMA_SCAN = "aletheia.kaizen_scan.v1"
SCHEMA_BACKUP = "aletheia.kaizen_backup.v1"
SCHEMA_RECLAIM = "aletheia.kaizen_reclaim_shm.v1"
SCHEMA_SELF_TEST = "aletheia.kaizen_session_scanner.self_test.v1"

MAX_JSON_DEPTH = 64
MAX_JSON_INT_DIGITS = 100
MAX_SCAN_BYTES = 128 * 1024 * 1024
MAX_AUDIT_FILE_BYTES = 8 * 1024 * 1024
MAX_BACKUP_FILE_BYTES = 16 * 1024 * 1024
DEFAULT_MAX_WINDOW = 500
_READ_CHUNK_BYTES = 65536

# Quantitative thresholds (K-01..K-06)
K01_MAX_INLINE_BYTES = 4096
K01_MAX_INLINE_LINES = 40
K01_MAX_INLINE_TRACEBACKS = 2
K01_MAX_BOARD_POST_BYTES = 2048
AGENTS_MD_MAX_BYTES = 24_000
AGENTS_MD_WARN_BYTES = 23_500
K02_MAX_CONTEXT_TOKENS = 150_000
K02_MAX_WORKER_CONTEXT_TOKENS = 450_000
K03_MIN_TRACKS = 2
K04_MAX_MUTATE_SECONDS = 600
K04_MAX_PROBE_WALL_SECONDS = 720
K04_MIN_DELTA_ROUNDS = 2
K04_MAX_LIVE_GPU_RUNS = 2
K04_MAX_SELFTEST_RUNS = 5
K06_STALL_SECONDS = 600
K06_RUNAWAY_ELAPSED_SECONDS = 180
K06_RUNAWAY_RSS_MIB = 512
K06_MONITOR_LAG_SEQS = 10
K06_WORKER_TAIL_BYTES = 131_072
K06_WORKER_BG_TAIL_BYTES = 524_288
K06_TMPFS_WARN_PCT = 70.0
K06_TMPFS_HIGH_PCT = 85.0
K04_WORKER_TELEMETRY_TAIL_BYTES = 4 * 1024 * 1024

_TOOL_ROLES = frozenset({"tool", "tool_result", "tool_output"})
_SAFE_FIX_ID_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")
_SAFE_CONV_ID_RE = re.compile(r"\A[A-Za-z0-9._-]{8,96}\Z")
_TRACK_ID_RE = re.compile(r"\b(S\d{2,4}[A-Za-z]?)\b", re.IGNORECASE)
_DELTA_ROUND_RE = re.compile(
    r"(?:^|(?<=[^A-Za-z0-9]))(?:DELTA[-_ ]?(\d+)|round[-_ ]?(\d+)|R(\d+))(?=(?:\.md)?$|[^A-Za-z0-9])",
    re.IGNORECASE,
)
_ISO_TS_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2}):(\d{2})")
_DURATION_MIN_RE = re.compile(r"(?<![0-9/.,])\b([0-9]+(?:\.[0-9]+)?)\s*(?:min|mins|minutes)\b(?!\s*/\s*[0-9])", re.IGNORECASE)
_DURATION_SEC_RE = re.compile(r"(?<![0-9/.,])\b([0-9]+(?:\.[0-9]+)?)\s*(?:s|sec|secs|seconds)\b(?!\s*/\s*[0-9])", re.IGNORECASE)
_PIPELINE_ARROW_RE = re.compile(r"(?:->|\\u003e)")
_CLAUSE_STOP_RE = re.compile(r"(?:\n|\\n|;|\)\s*,)")
_INLINE_TRACEBACK_RE = re.compile(r"Traceback \(most recent call last\):")
_SOP20_INLINE_SCRIPT_RE = re.compile(
    r"(?:FOUND\s+\d+\s+pre-compaction|SAVED\s+(?:step=|\d+\s+entries)[^.\n]{0,80}->|"
    r"inline\s+(?:transcript|file)\s+scripts?\s+in\s+@coordinator|"
    r"pulled\s+way\s+too\s+much\s+raw\s+data\s+into\s+the\s+main\s+session)",
    re.IGNORECASE,
)
_PYTHON_INLINE_CMD_RE = re.compile(r"\bpython3?(?:\.\d+)?\b[^;\n]{0,40}(?:\s-c\b|<<)", re.IGNORECASE)
_OOM_CRASH_RE = re.compile(
    r"(?:\bsystemd-oomd\b|\boom[- ]?kill(?:ed)?\b|\bout\s+of\s+memory\b|"
    r"\bmemory\s+pressure\b|\bsession/terminal\s+crashed\b|"
    r"\b(?:unexpected|hard|forced|crash(?:ed)?)\s+reboot\b|"
    r"\bpost-reboot\b[^\n]{0,40}\b(?:crash(?:ed)?|oom|kill(?:ed)?|panic|lost|hung|recover(?:y|ing)\s+from)\b)",
    re.IGNORECASE,
)
_BRIEF_LEAK_RE = re.compile(
    r"(?:\bunix_home_path\b|personal\s+path\s+or\s+credential\s+leaks)",
    re.IGNORECASE,
)
_BRIEF_LEAK_NEG_LEFT_RE = re.compile(
    r"(?:^|[^0-9A-Za-z_])(?:0|zero|no|without)\s+$",
    re.IGNORECASE,
)
_BRIEF_LEAK_NEG_RIGHT_RE = re.compile(
    r"^\s*(?:\(\s*0\b|(?:=|:)\s*0(?![0-9]))",
    re.IGNORECASE,
)
_BRIEF_LEAK_SCRUB_LINE_RE = re.compile(
    r"(?:\bredactions?\b|\bredacted\b|\bSECRET_SCRUB_RECEIPT\b|\bunchanged\s+historical\b)",
    re.IGNORECASE,
)
_BRIEF_LEAK_ZERO_REM_RE = re.compile(
    r"(?:\b0\s+live_secrets_remaining\b|\blive_secrets_remaining\s*[=:]\s*0(?![0-9])|\b0\s+leaks?\b|\b0\s+new\s+findings\b)",
    re.IGNORECASE,
)


def _has_brief_leak(text: str, *, is_brief_msg: bool) -> bool:
    """Return True only for positive `unix_home_path` / leak disclosures (never clean 0-leak, scrub redaction receipts, or brief instructions)."""
    if is_brief_msg:
        return False
    for match in _BRIEF_LEAK_RE.finditer(text):
        left = text[max(0, match.start() - 32) : match.start()]
        right = text[match.end() : min(len(text), match.end() + 16)]
        if _BRIEF_LEAK_NEG_LEFT_RE.search(left) or _BRIEF_LEAK_NEG_RIGHT_RE.search(right):
            continue
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.end())
        line = text[line_start : len(text) if line_end < 0 else line_end]
        if (
            _BRIEF_LEAK_SCRUB_LINE_RE.search(line)
            and _BRIEF_LEAK_ZERO_REM_RE.search(line)
            and not re.search(r"^\s*leaks?\b", right, re.IGNORECASE)
        ):
            continue
        return True
    return False
_UNIX_HOME_PATH_PAT = chr(47) + "ho" + "me" + chr(47) + r"[A-Za-z0-9._-]+"
_CLI_TIMEOUT_RETRY_RE = re.compile(
    r"(?:MUSE_(?:R\d+_)?RC=124|VIBE_(?:R\d+_)?RC=3\b|CLAUDE_(?:R\d+_)?RC=124|"
    r"(?:`|\b)(?:vibe|muse|claude|qwen)(?:\s+\d+(?:\.\d+)*)?[^\n]{0,600}`?RC=(?:3|53|124)\b"
    r"(?:\s*`?\s*\(`?Stopped:\s*(?:turn_limit|deadline)\b)?|"
    r"\b(?:hit|exited(?:\s+with)?)\s+`?(?:code\s+|RC=)?(?:53|55)\b|"
    r"Command\s+exited\s+with\s+code\s+(?:53|55)\b|"
    r"\bStopped:\s*(?:turn_limit|deadline)\b|"
    r"\bFatalBudgetExceededError\b|\bwall-clock\s+budget\s+of\s+\d+\s*s\s+exceeded\b|"
    r"\baborted[^\n]{0,40}\b(?:RC=|code\s+)55\b|"
    r"\bSubscription\s+quota\s+exhausted\b[^\n]{0,120}\bHTTP\s*429\b|"
    r"\bHTTP\s*429\b[^\n]{0,80}\bSubscription\s+quota\s+exhausted\b|"
    r"(?:HTTP\s*`?429`?|returned\s+`?429`?)[^\n]{0,30}\bweekly\s+quota\b)",
    re.IGNORECASE,
)
_DEADLOCK_UNSTICK_RE = re.compile(
    r"(?:\[unstick\]|\bdeadlocked\b[^\n]{0,160}\b(?:terminated|kill(?:ed)?)\s+PID\b)",
    re.IGNORECASE,
)
_PROBE_CHURN_RE = re.compile(
    r"(?:\[\s*PRIORITY\s+WRAP-UP\s+CHECK\s*\]|"
    r"\biterating\s+for\s+~?\d+(?:\.\d+)?\s*(?:h(?=\d|\b|\s)|hrs?\b|hours?\b)|"
    r"\bDO\s+NOT\s+start\s+another\s+full\s+GPU\s+re-?run\b|"
    r"\b(?:[3-9]|\d{2,})\+?\s+(?:full\s+)?GPU\s+re-?runs?\b)",
    re.IGNORECASE,
)
_INSPECT_CMD_PREFIX_RE = re.compile(
    r"^\s*(?:rg|grep|egrep|fgrep|git\s+grep|echo|printf|cat|sed|awk|head|tail)\b"
)
_PYTHON_C_SEGMENT_RE = re.compile(
    r"^\s*(?:[A-Z_][A-Z0-9_]*=\S*\s+)*(?:env\s+)?(?:[^\s/]+/)?python3?(?:\.\d+)?\b[^;\n]{0,40}\s-c\b"
)
_LIVE_GPU_SCRIPT_CMD_RE = re.compile(
    r"(?:^|\s|/)([A-Za-z0-9_.-]+\.py)['\"]?(?:\s+[^\n\"';|&`]*)?\s(--(?:run-live|verify)-gpu)(?:\s|$|[;|&>)'\"])"
)
_LIVE_GPU_SELFTEST_CMD_RE = re.compile(
    r"(?:^|\s|/)([A-Za-z0-9_.-]+\.py)['\"]?(?:\s+[^\n\"';|&`]*)?\s(--torch-selftest)(?:\s|$|[;|&>)'\"])"
)
_CODEQL_SARIF_CONFLICT_RE = re.compile(
    r"(?:##\[error\]Code\s+Scanning\s+could\s+not\s+process|"
    r"Analysis\s+upload\s+status\s+is\s+failed[^\n]{0,200}"
    r"CodeQL\s+analyses\s+from\s+advanced\s+configurations\s+cannot\s+be\s+processed)",
    re.IGNORECASE | re.DOTALL,
)
_CODEQL_DEFAULT_SETUP_RE = re.compile(r"code-scanning/default-setup", re.IGNORECASE)
_CODEQL_PATCH_METHOD_RE = re.compile(r"(?:-X\s*PATCH|--method(?:=|\s+)PATCH)\b", re.IGNORECASE)
_CODEQL_NOT_CONFIGURED_RE = re.compile(r"state(?:=|\":\s*\")not-configured", re.IGNORECASE)
_CODEQL_RERUN_RE = re.compile(r"\bgh\s+run\s+rerun\b", re.IGNORECASE)
_CODEQL_GIT_RM_RE = re.compile(r"\bgit\s+rm\b[^\n;|&]*codeql\.ya?ml", re.IGNORECASE)
_PROBE_WALL_RE = re.compile(
    r"(?:\bgpu_wall(?:_clock_s|_s)?\s*[=:]\s*([0-9]+(?:\.[0-9]+)?)(?:\s*s)?"
    r"(?:\b`?\s*\(?\s*`?\s*(<=?|>=?)\s*`?([0-9]+(?:\.[0-9]+)?)(?:\s*s)?)?\b|"
    r"\brun\s+took\s*`?~?([0-9]+(?:\.[0-9]+)?)(?:\s*s)?`?\s*\(`?(<=?|>=?)\s*`?([0-9]+(?:\.[0-9]+)?)(?:\s*s)?`?\))",
    re.IGNORECASE,
)
_EXEC_TIMEOUT_RE = re.compile(
    r"\bERROR\[EXEC_TIMEOUT\]:[^\n]{0,80}\btimeout_seconds=([1-9][0-9]*)\b",
    re.IGNORECASE,
)
_PROBE_TEARDOWN_ABORT_RE = re.compile(
    r"(?:\bABORTED_AT_TEARDOWN\b|"
    r"\[POST_RUN_VRAM_LEAK\]|"
    r"\b(?:[A-Z0-9_]*_)?VRAM_LEAK\b[^\n]{0,60}\ballocated=[1-9][0-9]*|"
    r"Isolated\s+GPU\s+teardown\s+leaked\s+[1-9][0-9]*\s+bytes|"
    r"\[POST_VRAM\]\s*[0-9]+(?:\.[0-9]+)?\s*MiB\s*>\s*[0-9]+|"
    r"\bPOST_TORCH_ALLOC\b[^\n]{0,80}>|"
    r"\baborted\s+at\b[^\n]{0,120}\b(?:before\s+writing\s+STAGE1_VERDICT|memory_allocated\s*=\s*[1-9][0-9]*|POST_VRAM|teardown))",
    re.IGNORECASE,
)
_PROBE_LIVE_GPU_FAIL_RE = re.compile(
    r"(?:\btorch\.OutOfMemoryError\b|"
    r"\bCUDA\s+out\s+of\s+memory\b|"
    r"RuntimeError:\s*Error\(s\)\s+in\s+loading\s+state_dict\b|"
    r"RuntimeError:\s*Invalid\s+device\s+argument\b|"
    r"RuntimeError:\s*The\s+size\s+of\s+tensor\s+[a-z]\s+\(|"
    r"RuntimeError:\s*expected\s+mat1\s+and\s+mat2\s+to\s+have\s+the\s+same\s+dtype\b|"
    r"RuntimeError:\s*[^\n]{0,120}\b(?:CUDA|NCCL|cuBLAS|cuDNN|device-side\s+assert)\b|"
    r"TypeError:\s*view\(\)\s+received\s+an\s+invalid\s+combination\s+of\s+arguments\b|"
    r"struct\.error:\s*pack\s+expected\s+\d+\s+items|"
    r"HygieneError:\s*(?:Symlink\s+rejected|HF\s+snapshot\s+symlink)\b|"
    r"GateFailureError:\s*[^\n]{0,160}\b(?:Non-finite|SQNR|NLL|parity|Stage\s+[AB]\s+bench(?:mark)?\s+failed|Mock\s+negative\s+control\s+failed|Mock\s+SL(?:QW|GB)\s+[^\n]{0,60}mismatch|LoRA\s+vector\s+length\s+mismatch|PREREG\s+sha\s+mismatch|cal/eval\s+overlap)\b|"
    r"ATen/native/cuda/[^\n]{0,120}\bAssertion\b[^\n]{0,160}\bfailed\.|"
    r"CUDA\s+error\s+[^\n]{0,120}\b(?:illegal\s+memory\s+access|invalid|misaligned|assert|timeout|launch\s+failure)\b|"
    r"Stage\s+[AB]\s+benchmark\s+failed\b|"
    r"SAFE_HALT\s+on\s+[^\n]{0,80}\bmismatch=[1-9]|"
    r"\bCUDA_BENCH_FAIL\b|"
    r"\bXid\s+(?:31|43|48|79|119)\b|\bNV_ERR_RESET_REQUIRED\b|\[GPU\s+requires\s+reset\]|"
    r"\bGPU_NEEDS_RESET\b|\bGPU_COMPUTE_BUSY\b[^\n]{0,80}\[N/A\])",
    re.IGNORECASE,
)
_WORKER_ENV_MISMATCH_RE = re.compile(
    r"(?:(?:ModuleNotFoundError:\s*)?No\s+module\s+named\s+['\"]?(?:torch|safetensors|transformers|numpy|huggingface_hub|pytest|vllm|aletheia|datasets|bs4|scipy|pyarrow|sympy|pyyaml|yaml|run_s\d+_[A-Za-z0-9_]+|research_dag)['\"]?|"
    r"\bBASELINE_TEST_FAILED[^\n]{0,160}No\s+module\s+named\s+['\"]?test_[A-Za-z0-9_]+['\"]?|"
    r"\bwhich:\s*no\s+pytest\s+in\b|"
    r"\baletheia:\s*command\s+not\s+found\b|"
    r"\btime:\s*command\s+not\s+found\b|"
    r"\brg:\s*regex\s+parse\s+error:|"
    r"\bERROR\s+NULL_MUTANT_KILLED\b|"
    r"\bLEAN4_NON_INIT_IMPORT\b|"
    r"\"pycache_count\":\s*[1-9]\d*\b|"
    r"\.local/libexec/aletheia:\s*Is\s+a\s+directory|"
    r"SyntaxError:\s*(?:unexpected\s+character\s+after\s+line\s+continuation\s+character|cannot\s+delete\s+function\s+call|invalid\s+syntax|['\"]?\\[^\n]{0,40}invalid\s+escape\s+sequence)|"
    r"SyntaxWarning:\s*(?:['\"]?\\|invalid\s+escape\s+sequence)|"
    r"Permission\s+prompt\s+for\s+action\s+[^\n]{0,120}\btimed\s+out\b|"
    r"\btimed\s+out\s+waiting\s+for\s+user\s+response\b|"
    r"Error:\s*Workflow\s+mode\s+is\s+unsupported\s+for\s+this\s+session|"
    r"\"reason\":\s*\"file_size_limit_exceeded\"|"
    r"\"gap_id\":\s*\"CYA-GAP-06\"[\s\S]{0,160}\"(?:tokenizer|vocab)\.json\")",
    re.IGNORECASE,
)
_AUDIT_DISP_LINE_RE = re.compile(
    r"(?:Joint\s+Adjudicated|Overall\s+(?:Verdict|Disposition)|Final\s+(?:Verdict|Disposition)|Audit\s+Verdict|^\s*(?:[-*]\s*)?Verdict\s*:)",
    re.IGNORECASE,
)
_AUDIT_ZERO_FINDINGS_RE = re.compile(
    r"\bPASS\b[^\n]{0,320}(?:"
    r"\bHIGH\s*[=:]?\s*0\b[^\n]{0,30}\bMED(?:IUM)?\s*[=:]?\s*0\b[^\n]{0,30}\bLOW\s*[=:]?\s*0\b|"
    r"\b0\s+HIGH\b[^\n]{0,30}\b0\s+MED(?:IUM)?\b[^\n]{0,30}\b0\s+LOW\b|\b0H\s*/\s*0M\s*/\s*0L\b|"
    r"\bP0\s*[=:]\s*0\b[^\n]{0,30}\bP1\s*[=:]\s*0\b[^\n]{0,30}\bP2\s*[=:]\s*0\b|"
    r"\b0\s*P0\b[^\n]{0,30}\b0\s*P1\b[^\n]{0,30}\b0\s*P2\b|\b0P0\s*/\s*0P1\s*/\s*0P2\b|"
    r"DEFECTS:\s*NONE\b"
    r")",
    re.IGNORECASE,
)
_AUDIT_BAD_DISP_RE = re.compile(r"\b(?:NEEDS-FIX|FAIL|FALSIFIED|PARTIAL/FRAGILE)\b", re.IGNORECASE)
_AUDIT_NONZERO_P_RE = re.compile(r"(?:\bP[012]\s*[=:]\s*[1-9]|\b[1-9]\d*\s*P[012]\b)", re.IGNORECASE)
_AUDIT_OPEN_HEADING_RE = re.compile(r"^\s*#{2,4}\s*(?:HIGH|MED(?:IUM)?|P[012])\s*\(\s*[1-9]", re.MULTILINE | re.IGNORECASE)
_AUDIT_OPEN_ITEM_RE = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(?:HIGH|MED|P[012])-\d+\b", re.MULTILINE | re.IGNORECASE)
_MUTATE_HINT_RE = re.compile(
    r"(?:aletheia\s+(?:v\d+(?:\.\d+)*\s+)?mutate\b|--max-mutants\s+0|\bfast_mutate(?:\.py)?\b|\bmutate\s+completed\b)",
    re.IGNORECASE,
)
_MUTATE_DISPATCH_RE = re.compile(
    r"(?:aletheia\s+(?:v\d+(?:\.\d+)*\s+)?mutate\s+--max-mutants|--max-mutants\s+0|"
    r"\brun\b[^.\n]{0,60}(?:aletheia\s+mutate|fast_mutate))",
    re.IGNORECASE,
)
_MUTATE_NEGATED_RE = re.compile(
    r"\b(?:never|not|avoid|refuse)\b[^.\n]{0,40}\bmutate\b|\bmutate\s+git\b",
    re.IGNORECASE,
)
_MULTI_PHASE_BRIEF_RE = re.compile(
    r"(?:profiles/(?:verifier|probe|council-router|shipper|cartographer|scout|engineer)\.md|"
    r"Stage-[12]\s+Fortress|\bREPORT\.md\b|\bAUDIT-[A-Z0-9._-]+\.md\b)",
    re.IGNORECASE,
)
_SWARM_WAIT_RECEIPT_RE = re.compile(
    r"Waiting for (?:a message that calls on you|any message posted after)",
    re.IGNORECASE,
)
_DONE_TAG_RE = re.compile(r"^\s*(?:@[a-z0-9][a-z0-9_-]*\s+)*\[done\](?:\s|$)", re.IGNORECASE)
_KILL_HINT_RE = re.compile(r"(?:swarm\s+kill|retired\s+per\s+sop-17|\bkilled\b)", re.IGNORECASE)
_BOARD_SEQ_JSON_RE = re.compile(r'"seq"\s*:\s*(\d+)')
_BOARD_SEQ_MSG_RE = re.compile(r"\bnew\s+board\s+message\s+#(\d+)\b", re.IGNORECASE)
_TZ_SUFFIX_RE = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})\s*$")
_TOKEN_MENTION_RE = re.compile(r"\b([0-9][0-9_,]{4,})\s*(?:tokens?|toks?)\b|\b([1-9][0-9]{2,3})\s*[kK]\s*(?:tokens?|toks?|-tok)\b")
_NON_CTX_TOKEN_RIGHT_RE = re.compile(
    r"^\s*(?:sum\b|processed\b|per\s+arm\b|/\s*J\b|,\s*[1-9]\d*\s+(?:steps?|turns?)\b)",
    re.IGNORECASE,
)
_NON_CTX_TOKEN_LEFT_RE = re.compile(
    r"(?:tokens_processed|cal(?:ibration)?\s+tokens?|token\s+sum|\btotal\s+tok(?:ens)?\s*[=:]?\s*$|"
    r"\b(?:vibe|qwen|qwen4-max|mistral-large-4-0|muse|claude|grok|hermes|opencode|deepseek-v4|zai-glm)\b[^\n]{0,120}\b(?:PASS|NEEDS-FIX|FAIL|RC=)\b[^\n]{0,60}$|"
    r"\bin\s*/\s*[^\n]{0,40}\bout\s*/\s*$)",
    re.IGNORECASE,
)


def _is_non_context_token_mention(text: str, start: int, end: int) -> bool:
    """Return True when a token count denotes benchmark throughput or external CLI billing rather than worker context."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    left = text[max(line_start, start - 140) : start]
    right = text[end : min(line_end, end + 36)]
    return bool(_NON_CTX_TOKEN_RIGHT_RE.search(right) or _NON_CTX_TOKEN_LEFT_RE.search(left))
_MUT_TEMP_DIR_RE = re.compile(r"\A(?:aletheia|fast)_mut_([1-9][0-9]*)_")
_RUNAWAY_TRACK_GLOB_RE = re.compile(r"(?:track-(?:s?\d|\*)|/expedition/?(?:\s|$))")
_STEM_IGNORE_TOKENS = frozenset({"cr", "audit", "snap", "snaps", "cache", "tmp", "temp", "ro", "ext", "d2", "d3", "d4", "d5"})

_K03_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "O_NOFOLLOW",
        re.compile(
            r"(?<!O_DIRECTORY\|)(?<!O_DIRECTORY \| )(?<!O_EXCL\|)(?<!O_EXCL \| )\bO_NOFOLLOW\b|symlink[- ]?(?:dir|ancestor|escape)|lstat.*st_nlink|parent walk|"
            r"--write[^.\n]*overwrite|logical[- ]?(?:CWD|symlink)|"
            r"(?:absent|stale)\s+\$?PWD|\bO_NONBLOCK\b|FIFO\s+read\s+block|"
            r"std::ifstream[^\n]{0,80}(?:without|missing|O_NOFOLLOW)|"
            r"\bS_ISREG\b[^\n]{0,40}(?:missing|without)|"
            r"uint64_t[^\n]{0,40}overflow|a\s*\+\s*b\s*>\s*limit|"
            r"untrusted\s+header\s+counts\s+(?:prior\s+to|before)|post-read\s+fstat|"
            r"lacks?\s+O_NOFOLLOW|bare\s+open\(\)|plain\s+open\(\)|"
            r"omits?\s+preload\s+validation|\bopenat2\b|leaf\s+O_NOFOLLOW\s+only|"
            r"non-adversarial\s+parent",
            re.IGNORECASE,
        ),
    ),
    (
        "bool==int",
        re.compile(
            r"bool(?:ean)?[`'\"]?[- ]?(?:==|for|as|/|subclasses)[`'\"]?[- ]?[`'\"]?int\b|BOOL_SPOOF|"
            r"(?:rather\s+than|instead\s+of|without|omits?|missing|lacks?)\s+[`'\"]?type\([^)]+\)\s+is\s+int\b|"
            r"bool[`'\"]?\s+subclasses\s+[`'\"]?int\b|accepts\s+[`'\"]?bool[`'\"]?(?:/float)?|"
            r"int\([^\n]{0,40}\)\s+accepts\s+bool\b|"
            r"\[True\]|non-?binary[^\n]{0,30}(?:accepted|passed|surviv\w*)|not\s+restricted\s+to\s+\{0,\s*1\}|"
            r"false\s*->\s*0|true\s*->\s*1|cert\s*==\s*(?:payload|live_cert)|"
            r"equat(?:es?|ing)\s+[`'\"]?(?:bool|True)[`'\"/ ]+(?:with|and|==)\s+[`'\"]?(?:int|1)\b|"
            r"(?:True|False)\s*==\s*[01]\b|\b1\b[^\n]{0,20}==[^\n]{0,20}\bTrue\b|"
            r"loaded\s*==\s*payload|rederived\s*==\s*verdict[^\n]{0,60}(?:bool|True|1)|"
            r"accepts?\s+`?bool`?\s+via\s+`?isinstance\([^\n]{0,30}int\)|"
            r"\btrue\b[`'\"]?\s+to\s+[`'\"]?1\b",
            re.IGNORECASE,
        ),
    ),
    (
        "UnicodeDecodeError",
        re.compile(
            r"\bUnicodeDecodeError\b|\bBAD_UTF8\b|text=True[^.\n]*utf-?8|"
            r"decode\([\"']utf-8[\"']\)",
            re.IGNORECASE,
        ),
    ),
    (
        "stale-results",
        re.compile(
            r"stale[- ]results|table[^.\n]{0,80}(?<!\b0\s)(?<!`0`\s)(?<!\bno\s)(?<!\bzero\s)\bmismatch|off by 10\^|6[0-3]-char|"
            r"broken provenance|rows?\s+wrong|(?<!\bno\s)(?<!\bnot\s)(?<!\bzero\s)(?<!\b0\s)(?<!`0`\s)discrepanc(?:y|ies)|"
            r"count[^\n]{0,20}misstated|\b9/9\s+vs\s+11\b|\b60/60\s+vs\s+58\b|"
            r"uncaught\s+std::stoi",
            re.IGNORECASE,
        ),
    ),
    (
        "prose-drift",
        re.compile(
            r"prose[- ]?drift|nonexistent[^.\n]*theorem|scope overclaim|"
            r"overstated[^.\n]*theorem|Law[- ]?5[^.\n]*(?:phrasing|overclaim)|"
            r"`?analytical_guarantee`?[^\n]{0,40}overstates|overstates[^\n]{0,30}proof\s+scope|"
            r"(?<!\bno\s)(?<!\bnot\s)(?<!\bnot\sa\s)(?<!\bzero\s)(?<!\b0\s)(?<!\bwithout\s)(?<!non-)(?<!bug/)\btautolog(?:ical|y)\b|"
            r"stale\s+inline\s+comment|stale[^\n]{0,40}(?:NVML[^\n]{0,20})?timing\s+range|"
            r"exceed(?:s|ing)[^\n]{0,50}`?PATCH_READINESS_REPORT\.md`?[^\n]{0,30}scope|"
            r"`?(?:PATCH_READINESS_REPORT\.md|timing\s+note|inline\s+comment)`?[^\n]{0,80}(?:drift|inaccurac|understates|stale|anchor\s+errors?|mis-?cites|exceed(?:s|ing)[^\n]{0,30}scope|cites\s+external\s+gates)|"
            r"analytical_guarantee_scope[^\n]{0,80}(?:false|without\s+implementing|omits?\s+unit[- ]trace)|"
            r"changes?\s+sign\s+on\s+\(0,\s*1\]|false\s+(?:domain\s+(?:claim|theorem)|analytical\s+prose)",
            re.IGNORECASE,
        ),
    ),
    (
        "lean-interp-or-drift",
        re.compile(
            r"dbg_trace[^.\n]{0,50}(?:bypass|interp|escape|init)|"
            r"throwError(?:At)?[^.\n]{0,50}(?:escape|desync|bypass)|"
            r"\bLEAN4?_AMBIG_INTERP\b|theorem[- ]to[- ]report\s+drift|"
            r"\bPINNED_LEAN_SHA256\b|True\s*:=\s*trivial|"
            r"Theorem[- ]?\d+[^.\n]{0,50}overclaim|"
            r"(?:\bsorryAx\b[^\n]{0,40}(?:bypass|escape|hid|leak|emit|found|depend|used|omits?|unbanned|present|inject)|"
            r"(?:hides?|depends?\s+on(?:\s+axioms?)?:?|omits?|uses?|contains?|found|unbanned|leaks?|injects?|accepts?)[^\n]{0,40}\bsorryAx\b)|"
            r"s!\"\{[^\"\n]{0,60}\}\"|s!\s+\"|println!\s+\"|"
            r"whitespace[- ]interpolation|binder[- ]form[^\n]{0,40}vacuous|"
            r"\(h\s*:\s*0\s*=\s*1\)|strict[- ]implicit|\u2983[^}\n]{0,40}\u2984|"
            r"\{\{[^}\n]{0,40}\}\}|local\s+instance[^\n]{0,60}shadowing|"
            r"open\s+[^\n]{0,30}\bin\b[^\n]{0,40}(?:private|notation|set_option|macro)|"
            r"@\[[^\]]+\][^\n]{0,40}(?:partial|macro|set_option)|"
            r"\brun_cmd\b|\baddDecl\b|\bimport\s+Lean\b|variable(?:/|\s*\+\s*)include|"
            r"attribute\s+\[(?:instance|extern)|mid[- ]?file\s+import|"
            r"theorem\s+[^\n]{0,30}\.\{|VerifyAxioms\.lean[^\n]{0,40}unscanned|"
            r"duplicate\s+(?:public\s+)?theorems?|meta\.json\[?[\"']axioms[\"']\]?|"
            r"trailing[^\n]{0,30}Spec\b|bare\s+leaf[^\n]{0,30}#print\s+axioms|"
            r"zero-hash\s+raw\s+string|r\"\\\\\"|"
            r"same-line[^\n]{0,40}(?:instance|variable|include|export)|"
            r"term-level\s+open|signature\s+match|"
            r"LIVE_LEAN_VERIFIED[^\n]{0,60}(?:skips|kernel_verified\s*=\s*False|forged)|"
            r"unbracketed\s+(?:\u2200|forall)|named-Pi|show\s+Prop\s+from|"
            r":\s*Prop\)[^\n]{0,30}(?:ascription|evade)|"
            r"(?:let|have|suffices)[^\n]{0,40}(?:wrapping\s+True|binder\s+premises|Prefixed\s+Propositions)|"
            r"\bletI\b[^\n]{0,40}\bhaveI\b|nested\s+universe\s+ascriptions?|"
            r"_root_\.(?:False|True)|expression-level\s+open\b|"
            r"conjunctive\s+(?:premises|absurd)|interpolated[- ]string[^\n]{0,50}_tokenize_lean_with_locs|"
            r"transitive\s+local\s+imports?[^\n]{0,60}(?:Evil\.lean|omitted|skips|unbound)|"
            r"nomatch[^\n]{0,40}alt_stack|"
            r"unstripped\s+(?:src_text|source)|"
            r"char\s+literal[^\n]{0,40}sorry|"
            r"(?:not\s+a\s+Lean\s+lexer|re\.sub\([^\n]{0,40}/-\.\*\?-/)|"
            r"mask(?:s|ing)?\s+real\s+imports?|"
            r"(?:r#\"[^\"\n]*\"#[^.\n,;]{0,40}\b(?:miss(?:ed|es|ing)?|omit(?:s|ted|ting)?|abort(?:s|ed|ing)?|unhandled|bypass(?:ed|es|ing)?|delim(?:iter)?\s+(?:miss|fail|error))|"
            r"(?:aborts?\s+on|fails?\s+(?:on|closed\s+on)|omits?|misses?|breaks?\s+on|not\s+(?:model|handle|support)|ignores?|desynchroniz[^\n]{0,30})[^\n]{0,120}(?<!handles )r#\"[^\"\n]*\"#)|"
            r"\bleanOptions\b|set_option[^\n]{0,40}\bbypass\b|"
            r"\bmoreLeanArgs\b|\[\[lean_lib\]\][^\n]{0,50}(?:ignore|allow|arbitrary|AttributeError)|"
            r"unlisted[^\n]{0,30}(?:theorem|constant)|"
            r"(?:evad(?:es?|ing)|omits?|misses?)[^\n]{0,30}`?dsimp`?|"
            r"`?'\\''`?[^\n]{0,40}(?:fail|unterminated|exclud)|"
            r"hardcoded[^\n]{0,40}literals\s+disconnected|self-differences[^\n]{0,30}X\s*-\s*X\s*=\s*0|"
            r"degenerate\s+over\s+`?Int`?|without\s+proving\s+any\s+2x2\s+minor|skips?\s+`?protected\s+theorem`?",
            re.IGNORECASE,
        ),
    ),
    (
        "ast-or-slot-bypass",
        re.compile(
            r"verify_pure_q_ast[^.\n]{0,50}miss|AST[^.\n]{0,30}(?:bypass|gate\s+bypass)|"
            r"\bBOOL_INT_EQ_RISK\b|incomplete\s+slot\s+restoration|"
            r"same-size[^.\n]{0,20}mtime[^.\n]{0,30}overwrite|"
            r"1st-order[^.\n]{0,30}2nd-order|"
            r"shadowed[^.\n]{0,40}stub|duplicate\s+top-level\s+(?:def|definition)|"
            r"(?:__truediv__|Fraction\s+as\s+F|\bimportlib\b[^\n]{0,40}bypass)|"
            r"(?:__(?:globals|builtins|subclasses|class|dict|base)__|Fraction\.__new__|AnnAssign|NamedExpr)[^\n]{0,50}(?:bypass|evade|escape|omit|miss|allow|unblocked)|"
            r"(?:skip(?:s|ping)|ignor(?:es?|ing)|miss(?:es|ing)|omit(?:s|ting))[^\n]{0,60}(?:(?-i:`?(?:If|For|AsyncFor|While|With|AsyncWith|Try|TryStar|Match|Raise|ClassDef|FunctionDef)`?\b)|\b(?:NamedExpr|AugAssign|compound\s+statements?|nested\s+defs?)\b)|"
            r"Fraction[^\n]{0,20}\*\*\s*Fraction|fractional\s+powers|"
            r"`?ast\.Div`?[^\n]{0,40}(?:int|float)|raw\s+`?int`?\s+division[^\n]{0,30}exact|"
            r"(?:`?\b(?:vars|dir|setattr|delattr)\b`?)[^\n]{0,40}(?:reflection|bypass|omit|miss)|"
            r"relative\s+(?:`?ImportFrom`?|imports?)[^\n]{0,40}(?:skip|omit|miss|node\.module\s+is\s+None)|"
            r"non-recursive[^\n]{0,60}(?:walk|iterdir|hygiene|suffix)|"
            r"(?:omits?|lacks?|without\s+(?:explicitly\s+)?scanning)[^\n]{0,40}(?:\\x7fELF|ELF\s+magic)|"
            r"ast\.AugAssign[^\n]{0,40}(?:omit|miss|bypass|Div|Pow)|"
            r"(?:spawnl\*|spawnv\*|execl\*|execv\*|bad_global_attrs)[^\n]{0,60}(?:omit|miss|allow|bypass)|"
            r"LABEL_FREE_GUARDED_FUNCS|split-literal\s+label|"
            r"ast\.Subscript[^\n]{0,40}(?:skip|omit|miss|never\s+resolves?|backprop)|"
            r"(?:skip(?:s|ping)|omit(?:s|ting)|miss(?:es|ing))[^\n]{0,40}Lambda\b[^\n]{0,30}default|"
            r"\[float\]\[0\]|variable-alias\s+float|\bf\s*=\s*float\b|"
            r"(?:q_bad_names|exact[- ]Q[^\n]{0,40}denylist)[^\n]{0,60}(?:omit|miss|allow|bypass)|"
            r"(?:bad_mod_names|bad_file_write_names|allowed_path_fns)[^\n]{0,60}(?:omit|miss|allow|bypass|runpy|copy_into|move_into|write_text)|"
            r"(?:chained\s+attr(?:ibute)?s?|nested\s+`?ast\.Attribute`?|1st-level\s+`?ast\.Name`?)[^\n]{0,60}(?:bypass|allow|skip|only|omit|from_address|_dump_snapshot)|"
            r"(?:stdlib_attr_only_mods|_torch_modules|F\.torch)[^\n]{0,60}(?:omit|miss|allow|bypass|alias)|"
            r"(?:q_module_unshadowable|tree\.body)[^\n]{0,60}(?:only|skip|omit|allow|bypass|shadow)",
            re.IGNORECASE,
        ),
    ),
    (
        "unicode-or-text-gate-gap",
        re.compile(
            r"(?:_ALL_HIDDEN_UNICODE|unicode\s+`?Cf`?|hidden[- ]unicode[^\n]{0,60}(?:omit|skip|bypass|split)|"
            r"omits?\s+(?:unicodedata\.normalize\([\"']NFKC[\"']|NFKC)|no\s+NFKC\b|"
            r"fullwidth[^\n]{0,40}homoglyph|math[- ]bold[^\n]{0,40}homoglyph|"
            r"combining\s+(?:marks?|diacritics?)|\b(?:Mn|Mc|Me)\b[^\n]{0,40}(?:CGJ|U\+034F|U\+2800|combining)|"
            r"\bU\+034F\b|\bU\+2800\b|unmapped\s+non-ASCII\s+Latin|"
            r"exotic\s+apostrophes|evade\s+`?_expand_contractions`?|"
            r"whole-doc\s+fallback[^\n]{0,60}_conflict_evidence_opposes|"
            r"multiline/newline-split\s+calls|erase\s+argument\s+tokens|"
            r"_is_short_retraction_sentence|"
            r"exempts?\s+short\s+(?:follow-?up\s+)?retractions?|"
            r"single-char\s+`?a`?\s+lookarounds?|"
            r"@media[^\n]{0,40}:dir\(rtl\))",
            re.IGNORECASE,
        ),
    ),
    (
        "unix-home-path",
        re.compile(
            _UNIX_HOME_PATH_PAT + r"|\bunix_home_path\b|personal\s+path\s+or\s+credential\s+leaks",
            re.IGNORECASE,
        ),
    ),
    (
        "vacuous-or-sass-gap",
        re.compile(
            r"(?<!\bzero\s)(?<!\bno\s)(?<!\bnot\s)(?<!\b0\s)(?<!`0`\s)(?<!non[- ])\bvacuous\b|zero\s+(?:live\s+)?(?:callers|call\s+sites)|"
            r"uninstantiated\s+template|SASS\s+(?:audit|coverage)|"
            r"SASS[^\n]{0,30}(?:evidence|telemetry|register|spill)|"
            r"omitting[^\n]{0,60}ptxas|never\s+re-?derives?\s+kill\s+gates",
            re.IGNORECASE,
        ),
    ),
    (
        "self-match-audit-gap",
        re.compile(
            r"(?:self[- ]?match(?:ing)?\s+[\"'`]|self[- ]?exempt\w*|backprop_bytes_0\s*=\s*false)",
            re.IGNORECASE,
        ),
    ),
    (
        "gate-or-state-bleed",
        re.compile(
            r"(?:does\s+not\s+re-?derive|silently\s+skips\s+validation|"
            r"share\s+(?:warm|accumulated)\s+HYST-2|"
            r"check_iris\s*=\s*false|batch[- ]median\s+max|"
            r"unweighted\s+per-?example|never\s+(?:asserted|re-?derives?)|"
            r"does\s+not\s+re-?render|report\s+drift\s+passes\s+--check|"
            r"mismatched\s+input\s+lengths|"
            r"fail[- ]?open\s+on\s+missing|skips\s+missing\s+[`'\"]?\.[a-z0-9]+|"
            r"never\s+verifies\s+[`'\"]?hf_rcpt|not\s+source[- ]?derived\s+by\s+[`'\"]?--check|"
            r"self[- ]?attested\s+[`'\"]?\*?_?wired|"
            r"guards\s+[^\n]{0,60}\bwith\s+[`'\"]?if\s+[^\n]{0,40}\bin\s+anc:|"
            r"[\"']PASS[\"']\s+in\s+v_upper|substring[- ]gaming[^\n]{0,40}PASS|"
            r"skipped[^\n]{0,50}(?:driver|referee)_model|kernel_decide_count\s+misnomer|"
            r"omits\s+PREREG\s+threshold|never\s+comparing\s+rederived|"
            r"hardcodes[^\n]{0,50}(?:booleans|literal\s+True|telemetry\s+literals)|"
            r"fails\s+to\s+enforce\s+[^\n]{0,50}True\s+values|"
            r"without\s+multiplying\s+by\s+batch_cap|omits\s+live\s+sec_cnt\s+readback|"
            r"pos\s*%\s*T_cap|omits\s+[^\n]{0,50}nvml_hz|"
            r"non-atomic[^\n]{0,50}(?:reload|update_slices_|hot[- ]?swap)|"
            r"mutates?\s+live\s+weights\s+before|"
            r"zeroes?\s+(?:slices|every\s+live\s+adapter)[^\n]{0,40}before|"
            r"bleeds?[^\n]{0,50}(?:across\s+(?:packed\s+)?sequence|1D\s+flattened)|"
            r"cross-sequence\s+bleed|"
            r"(?:fullgraph=True|CUDA[- ]Graph)[^\n]{0,60}\.item\(\)|\.item\(\)\s+host\s+syncs?|"
            r"bypass(?:es)?\s+(?:zero-norm\s+prev_delta|n_prev\s*<=\s*1e-12)|"
            r"without\s+running\s+C\+\+[^\n]{0,40}(?:--verify|verification)|"
            r"omits?\s+the\s+\d+\s+non-cosine\s+[`'\"]?KG-|std::exit\(3\)[^\n]{0,50}without\s+pre-step\s+KV\s+rollback|"
            r"query_start_loc[^\n]{0,60}(?:never\s+(?:read|consulted)|untrimmed|out-of-range)|"
            r"(?:forward\s+jumps?|equal\s+positions?)[^\n]{0,40}(?:bleed|positions)|"
            r"argparse\s+(?:abbreviation|prefix)[^\n]{0,40}(?:--tensor|--ten)|pass(?:es)?\s+into\s+EXTRA|"
            r"(?:first-load|__init__)[^\n]{0,60}(?:slice-dimension|width-1\s+broadcast)|"
            r"lacks?\s+[^\n]{0,20}math\.isfinite|math\.isfinite\(lora_alpha\)|"
            r"unbound\s+variable[^\n]{0,40}shift|lack\s+\$#\s*-lt\s*2|"
            r"--check[^\n]{0,80}(?:skips?|ignores?|without\s+verifying)\s+[`'\"]?STAGE1_REPORT\.md|"
            r"fail[- ]?open\s+`?\.get\(\)`?\s+defaults?|"
            r"(?:4/5|kill_gates|overall_pass)[^\n]{0,40}\b(?:are\s+)?literal\s+`?True`?|"
            r"hardcodes\s+[`'\"]?[A-Za-z0-9_]+=[0-9]+[`'\"]?|"
            r"silently\s+(?:degrade|passes)\b|"
            r"(?<!checks\s)(?<!rejects\s)(?<!enforces\s)(?<!handles\s)(?:unhandled|unknown)[^\n]{0,40}throttle\s+bits|"
            r"vacuous[^\n]{0,30}`?all\(|"
            r"allow_nan\s*=\s*True|emits\s+[^\n]{0,30}NaN|"
            r"(?:does\s+not\s+dynamically\s+validate|never\s+(?:inspected|bound\s+by|reads?\s+or\s+asserts?))[^\n]{0,90}(?:PREREG|required_r5_controls|mutation_gate|budget_spec|thresholds)|"
            r"PREREG[^\n]{0,80}\bnever\s+bound\s+by\b|"
            r"(?:accepts?|skips?|omits?|without|allow(?:s|ing)?)\s+duplicate\s+JSON\s+keys?|"
            r"(?:missing|without|omits?|lacks?|no|skips?|bypass(?:es)?)\s+[^\n]{0,40}object_pairs_hook|"
            r"object_pairs_hook[^\n]{0,40}(?:missing|absent|omitted|bypass|uncheck)|"
            r"subprocess\.CalledProcessError|"
            r"inherit(?:s|ing)?\s+caller\s+environment[^\n]{0,40}\.git/config|"
            r"propagate[^\n]{0,50}(?:Error|TimeoutExpired)\b|"
            r"int_max_str_digits|raises?\s+raw\s+`?ValueError`?|"
            r"pure_q_ast_and_r5_and_audit_pass|"
            r"(?:static[- ]only|run_live_lean\s*=\s*False)[^\n]{0,90}(?:unconditionally|claims?\s+[^\n]{0,40}leanchecker|STAGE1_REPORT)|"
            r"(?:silently\s+renamed|over-?claim)[^\n]{0,80}(?:kill_gates|STAGE1_REPORT)|"
            r"--static-lean[^\n]{0,60}(?:KG-1[^\n]{0,20}PASS|overall_pass\s*=\s*True)|"
            r"without\s+-fno-sanitize-recover=all|ignores?\s+[^\n]{0,30}cpu_features|"
            r"accept(?:s|ed)\s+[^\n]{0,20}0\.0\s*GiB|"
            r"\bunpreregistered\b|\bunvalidated\s+passthrough\b|checks?\s+only[^\n]{0,40}substrings?|"
            r"(?:never\s+reads?\s+(?:or\s+checks?\s+)?|unused\s+`?PREREG`?\s+)[^\n]{0,40}(?:PREREG|rank1_sepi_bits|operators\.)|"
            r"1e999\s*(?:->|parses?\s+to)\s*(?:float\([\"']?)?inf|parse_float\s+(?:default|missing|omits?)|_strict_json_eq[^\n]{0,40}inf\s*==\s*inf|"
            r"(?:missing|omits?|lacks?)\s+[^\n]{0,30}(?:scalar\s+)?domain\s+bounds|silently\s+truncates|"
            r"validate_nvml_telemetry[^\n]{0,40}lacks?|nvml_telemetry[^\n]{0,50}(?:unvalidated|not\s+cross-?checked|lacks?\s+physical)|"
            r"1e-999\s*(?:->|underflow)|exponent\s+underflow[^\n]{0,30}0\.0|"
            r"-0\.0\s*==\s*0\.0|(?<!checks\s)(?<!with\s)\bmath\.copysign\b[^\n]{0,40}(?:miss|omit)|"
            r"immutable_anchors[^\n]{0,40}(?:partially\s+)?unbound|"
            r"PARTIAL_UNLOCK[^\n]{0,40}hardcod(?:es?|ed)|"
            r"enforce_full_eval_count\s*=\s*False)",
            re.IGNORECASE,
        ),
    ),
    (
        "iris-or-watchdog-gap",
        re.compile(
            r"(?:iris_mismatch_count_u32[^.\n]{0,60}(?:no\s+device\s+writer|unwritten|never\s+populates)|"
            r"(?:no\s+CUDA\s+kernel\s+writes|only\s+reads)\s+iris_mismatch_count_u32|"
            r"(?:echoes\s+host\s+arg|host[- ]echoed)[^.\n]{0,60}IRIS|"
            r"no\s+on-device\s+hashing[^.\n]{0,80}IRIS|"
            r"expected_base_iris_fmix32[^\n]{0,60}never\s+compared|"
            r"hashes\s+only\s+[0-9.]+%\s+of[^\n]{0,40}weights|"
            r"iris_full_device_fmix32\s*=\s*base_fmix32)",
            re.IGNORECASE,
        ),
    ),
    (
        "r5-self-throw-or-guard-mask",
        re.compile(
            r"(?<!\bno\s)(?<!\bzero\s)(?<!\b0\s)(?<!\bwithout\s)\bself-throw(?:s|ing)?\b|"
            r"require_ok\(False\b|"
            r"(?:early|trivial)\s+(?:input|parameter|range|domain|type)[-/ ]?(?:bounds?|range)?\s*guards?[^\n]{0,50}(?:instead\s+of|mask)|"
            r"self-referential[^\n]{0,50}(?:parity|assert)",
            re.IGNORECASE,
        ),
    ),
)

_K05_DEFECT_RE = re.compile(
    r"(?:depth[- ]?0\s*(?:miss|trap|tunnel|blindness)|stopped\s+at\s+depth[- ]?0|"
    r"domain[- ]?silo\s*(?:miss|blindness)|missing\s+(?:turn[- ]?0|cs-?28)\s+interpos|"
    r"unfollowed\s+(?:embedded|outbound)\s+links?|cs-?27\s*(?:miss|violation|fail)|"
    r"cs-?28\s*(?:miss|violation|fail)|missing\s+hf\s+portfolio)",
    re.IGNORECASE,
)
_K05_PORTAL_INGEST_RE = re.compile(
    r"(?:new\s+portal\b|portal\s+ingest|ingest(?:ed|ing)?\s+(?:arxiv|paper|repo))",
    re.IGNORECASE,
)
_K05_INTERPOSE_MARK_RE = re.compile(
    r"(?:interpos|cs-?28|stage\s*a\b|nested_link|portfolio|turn[- ]?0|cross[- ]?pollinat|pillar)",
    re.IGNORECASE,
)
_NON_INGEST_BRIEF_RE = re.compile(
    r"(?:profiles/(?:council-router|verifier|shipper|engineer|kaizen-optimizer|kaizen-weaver|cartographer|corpus-compiler|probe|scout|thin-worker)\.md|"
    r"Disjoint\s+External\b|Delta-\d+\s+Audit\b)",
    re.IGNORECASE,
)
_QUOTA_WARN_RE = re.compile(r"\[quota\][^\n]*low on quota|quota_remaining", re.IGNORECASE)
_QUOTA_EXHAUSTED_RE = re.compile(
    r"(?:RESOURCE_EXHAUSTED\s*\(\s*code\s*429\s*\)|Third-party\s+quota\s+reached)",
    re.IGNORECASE,
)
_WORKER_BLOCKED_RE = re.compile(
    r"(?:blocked by Gemini(?:'s|\u2019s)? filters|RESOURCE_EXHAUSTED\s*\(\s*code\s*429\s*\)|Third-party\s+quota\s+reached)",
    re.IGNORECASE,
)
_WORKER_ERR_NAME_RE = re.compile(r"Swarm\s+Worker\s+\(([a-z0-9][a-z0-9_-]*)\)", re.IGNORECASE)
_BG_TASK_RUNNING_RE = re.compile(r"\btask\s+id:\s*([A-Za-z0-9._-]+/task-\d+)\b")
_BG_TASK_SENDER_RE = re.compile(r"\bsender=([A-Za-z0-9._-]+/task-\d+)\b")
_BG_TASK_FINISHED_RE = re.compile(r'\bTask\s+id\s+"([A-Za-z0-9._-]+/task-\d+)"\s+finished\b')
_WAKEUP_SYS_RE = re.compile(
    r"(?:\[swarm\]\s+new\s+board\s+message|You\s+have\s+just\s+started|\bWakeup\b)",
    re.IGNORECASE,
)
_KAIZEN_META_RE = re.compile(
    r"(?:kaizen_session_scanner|K-01\.\.K-06|Domain-Silo / Depth-0 Miss|Kaizen(?:\s+Cycle)?\s+#\d*|Kaizen Notification Card|\[FRESH\s+CYCLE-\d+\s+SIGNAL\b)",
    re.IGNORECASE,
)


class KaizenScannerError(ValueError):
    """Fail-closed domain error with stable machine-readable error code."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _require(cond: bool, code: str, message: str) -> None:
    if not cond:
        raise KaizenScannerError(code, message)


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _default_backup_dir() -> Path:
    return Path.home() / ".cache" / "aletheia-kaizen" / "backups"


def _default_snap_cache_dir() -> Path:
    return Path.home() / ".cache" / "aletheia-snaps"


def _default_shm_dir() -> Path:
    return Path(os.sep + "dev" + os.sep + "shm")


def _validate_fix_id(fix_id: Any) -> str:
    _require(type(fix_id) is str and bool(_SAFE_FIX_ID_RE.fullmatch(fix_id)), "INVALID_FIX_ID", f"invalid fix_id: {fix_id!r}")
    return fix_id


def _open_parent_dir_nofollow(parent: Path, label: str, *, create_dirs: bool = False) -> int:
    """Open `parent` directory with `O_DIRECTORY | O_NOFOLLOW` across every path segment."""
    parts = parent.parts
    _require(bool(parts), "INVALID_PATH", f"{label} empty path")
    for comp in parts:
        _require(comp != "..", "PATH_TRAVERSAL_REFUSED", f"{label} '..' traversal refused: {parent}")

    if create_dirs:
        # Walk existing segments fail-closed before creating missing trailing directories.
        existing_prefix = Path(os.sep) if parent.is_absolute() else Path(".")
        start_idx = 1 if parent.is_absolute() else 0
        for comp in parts[start_idx:]:
            if comp in ("", "."):
                continue
            cand = existing_prefix / comp
            try:
                st = os.lstat(cand)
                if stat.S_ISLNK(st.st_mode):
                    raise KaizenScannerError("SYMLINK_REFUSED", f"{label} symlink directory refused: {cand}")
                if not stat.S_ISDIR(st.st_mode):
                    raise KaizenScannerError("NOT_DIRECTORY", f"{label} non-directory parent: {cand}")
            except FileNotFoundError:
                os.mkdir(cand, 0o755)
            existing_prefix = cand

    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    anchor = os.sep if parent.is_absolute() else "."
    start_idx = 1 if parent.is_absolute() else 0
    open_fds: list[int] = []
    try:
        cur_fd = os.open(anchor, dir_flags)
        open_fds.append(cur_fd)
        for comp in parts[start_idx:]:
            if comp in ("", "."):
                continue
            next_fd = os.open(comp, dir_flags, dir_fd=cur_fd)
            open_fds.append(next_fd)
            os.close(cur_fd)
            open_fds.pop(0)
            cur_fd = next_fd
        return cur_fd
    except FileNotFoundError:
        for fd in open_fds:
            try:
                os.close(fd)
            except OSError:
                pass
        raise KaizenScannerError("DIR_NOT_FOUND", f"{label} directory does not exist: {parent}") from None
    except OSError as exc:
        for fd in open_fds:
            try:
                os.close(fd)
            except OSError:
                pass
        if exc.errno == _errno.ELOOP:
            raise KaizenScannerError("SYMLINK_REFUSED", f"{label} symlink directory refused: {parent}") from None
        raise KaizenScannerError("IO_ERROR", f"{label} directory open failed ({exc.strerror or exc}): {parent}") from None


def _open_regular_nofollow_fd(path: Path, *, label: str) -> int:
    """Open regular file read-only, refusing symlinks in any ancestor or leaf."""
    parts = path.parts
    _require(bool(parts), "INVALID_PATH", f"{label} path is empty")
    leaf = parts[-1]
    _require(leaf not in ("", ".", ".."), "INVALID_PATH", f"{label} invalid leaf component: {path}")

    parent_fd = _open_parent_dir_nofollow(path.parent, label, create_dirs=False)
    leaf_fd = -1
    try:
        try:
            leaf_fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
        except FileNotFoundError:
            raise KaizenScannerError("FILE_NOT_FOUND", f"{label} does not exist: {path}") from None
        except OSError as exc:
            if exc.errno == _errno.ELOOP:
                raise KaizenScannerError("SYMLINK_REFUSED", f"{label} symlink refused: {path}") from None
            raise KaizenScannerError("IO_ERROR", f"{label} open failed ({exc.strerror or exc}): {path}") from None

        st = os.fstat(leaf_fd)
        _require(stat.S_ISREG(st.st_mode), "NOT_REGULAR_FILE", f"{label} must be a regular file: {path}")
        ret_fd = leaf_fd
        leaf_fd = -1
        return ret_fd
    finally:
        if leaf_fd >= 0:
            try:
                os.close(leaf_fd)
            except OSError:
                pass
        try:
            os.close(parent_fd)
        except OSError:
            pass


def _stream_raw_lines(leaf_fd: int, *, label: str, max_line_bytes: int = MAX_SCAN_BYTES) -> Iterator[bytes]:
    """Stream newline-delimited raw lines from an already-opened regular file descriptor."""
    buf = bytearray()
    while True:
        chunk = os.read(leaf_fd, _READ_CHUNK_BYTES)
        if not chunk:
            break
        buf.extend(chunk)
        start = 0
        while True:
            nl = buf.find(b"\n", start)
            if nl < 0:
                break
            if nl - start > max_line_bytes:
                raise KaizenScannerError("BYTE_CAP_EXCEEDED", f"{label} line exceeds {max_line_bytes} bytes")
            yield bytes(buf[start:nl])
            start = nl + 1
        if start:
            del buf[:start]
        if len(buf) > max_line_bytes:
            raise KaizenScannerError("BYTE_CAP_EXCEEDED", f"{label} line exceeds {max_line_bytes} bytes")
    if buf:
        yield bytes(buf)


def _open_regular_nofollow_bytes(path: Path, *, max_bytes: int, label: str) -> bytes:
    """Read raw bytes of a regular file, refusing symlinks in any ancestor or leaf."""
    _require(type(max_bytes) is int and max_bytes >= 1, "INVALID_BYTE_CAP", f"{label} max_bytes must be positive int")
    leaf_fd = _open_regular_nofollow_fd(path, label=label)
    try:
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(leaf_fd, _READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise KaizenScannerError("BYTE_CAP_EXCEEDED", f"{label} exceeds {max_bytes} bytes: {path}")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        try:
            os.close(leaf_fd)
        except OSError:
            pass


def _decode_strict_utf8(raw: bytes, label: str, *, require_lf_only: bool = False) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise KaizenScannerError("INVALID_UTF8", f"{label} invalid UTF-8: {exc}") from None
    _require("\x00" not in text, "NUL_BYTE_FORBIDDEN", f"{label} contains NUL byte")
    for ch in text:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise KaizenScannerError("LONE_SURROGATE", f"{label} contains lone surrogate U+{cp:04X}")
    if require_lf_only:
        _require("\r" not in text, "CRLF_FORBIDDEN", f"{label} contains CR characters (LF-only required)")
    return text


def _atomic_write_bytes_nofollow(path: Path, raw: bytes, *, label: str, mode: int = 0o644) -> None:
    """Atomically write bytes after verifying parent chain has zero symlinks and target is not symlink/hardlink."""
    parts = path.parts
    _require(bool(parts), "INVALID_PATH", f"{label} empty path")
    leaf = parts[-1]
    _require(leaf not in ("", ".", ".."), "INVALID_PATH", f"{label} invalid leaf: {path}")

    parent_fd = _open_parent_dir_nofollow(path.parent, label, create_dirs=True)
    tmp_name = f".tmp_kaizen_{os.getpid()}_{hashlib.sha256(leaf.encode('utf-8')).hexdigest()[:8]}"
    tmp_fd = -1
    tmp_created = False
    try:
        try:
            st = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
            if stat.S_ISLNK(st.st_mode):
                raise KaizenScannerError("SYMLINK_REFUSED", f"{label} target symlink refused: {path}")
            if not stat.S_ISREG(st.st_mode):
                raise KaizenScannerError("NOT_REGULAR_FILE", f"{label} target is not regular file: {path}")
            if st.st_nlink > 1:
                raise KaizenScannerError("HARDLINK_REFUSED", f"{label} hardlink target refused (st_nlink={st.st_nlink}): {path}")
        except FileNotFoundError:
            pass

        # Clean stale same-name temp if any, or use mkstemp with real directory fd path.
        for attempt in range(32):
            cand = f"{tmp_name}_{attempt}"
            try:
                tmp_fd = os.open(cand, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=parent_fd)
                tmp_name = cand
                tmp_created = True
                break
            except FileExistsError:
                continue
        _require(tmp_created, "TEMP_CREATE_FAILED", f"{label} failed to allocate temp file in {path.parent}")

        view = memoryview(raw)
        written = 0
        while written < len(raw):
            n = os.write(tmp_fd, view[written:])
            if n <= 0:
                raise KaizenScannerError("SHORT_WRITE", f"{label} failed writing all bytes to {path}")
            written += n
        os.fchmod(tmp_fd, mode)
        os.fsync(tmp_fd)
        os.close(tmp_fd)
        tmp_fd = -1
        os.replace(tmp_name, leaf, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
        tmp_created = False
    except OSError as exc:
        raise KaizenScannerError("IO_ERROR", f"{label} write failed ({exc.strerror or exc}): {path}") from None
    finally:
        if tmp_fd >= 0:
            try:
                os.close(tmp_fd)
            except OSError:
                pass
        if tmp_created:
            try:
                os.unlink(tmp_name, dir_fd=parent_fd)
            except OSError:
                pass
        try:
            os.close(parent_fd)
        except OSError:
            pass


def _parse_strict_json_text(raw_text: str, label: str, *, allow_float: bool = False) -> Any:
    _require(type(raw_text) is str and bool(raw_text.strip()), "EMPTY_JSON", f"{label} JSON text is blank")

    def reject_const(tok: str) -> Any:
        raise KaizenScannerError("JSON_CONSTANT_FORBIDDEN", f"{label} non-standard JSON constant: {tok!r}")

    def reject_float(tok: str) -> Any:
        raise KaizenScannerError("JSON_FLOAT_FORBIDDEN", f"{label} float literal forbidden: {tok!r}")

    def reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise KaizenScannerError("JSON_DUPLICATE_KEY", f"{label} duplicate key: {k!r}")
            out[k] = v
        return out

    kwargs: dict[str, Any] = {
        "parse_constant": reject_const,
        "object_pairs_hook": reject_dup_keys,
    }
    if not allow_float:
        kwargs["parse_float"] = reject_float

    try:
        obj = json.loads(raw_text, **kwargs)
    except KaizenScannerError:
        raise
    except Exception as exc:
        raise KaizenScannerError("INVALID_JSON", f"{label} invalid JSON: {exc}") from None

    stack: list[tuple[Any, int]] = [(obj, 0)]
    while stack:
        cur, depth = stack.pop()
        if depth > MAX_JSON_DEPTH:
            raise KaizenScannerError("JSON_DEPTH_EXCEEDED", f"{label} depth exceeds {MAX_JSON_DEPTH}")
        if type(cur) is str:
            for ch in cur:
                if 0xD800 <= ord(ch) <= 0xDFFF:
                    raise KaizenScannerError("LONE_SURROGATE", f"{label} lone surrogate in JSON string")
        elif type(cur) is dict:
            for k, v in cur.items():
                stack.append((k, depth + 1))
                stack.append((v, depth + 1))
        elif type(cur) is list:
            for item in cur:
                stack.append((item, depth + 1))
    return obj


def _parse_ts_epoch_seconds(ts_raw: Any) -> int | None:
    """Parse ISO-like timestamp string into deterministic integer seconds since 1970-01-01 (UTC-naive)."""
    if type(ts_raw) is not str:
        return None
    match = _ISO_TS_RE.search(ts_raw)
    if match is None:
        return None
    date_part = match.group(1)
    hh = int(match.group(2))
    mm = int(match.group(3))
    ss = int(match.group(4))
    y, m, d = (int(x) for x in date_part.split("-"))
    # Howard Hinnant civil-from-days / days-from-civil algorithm (pure integer, TZ-independent).
    y_adj = y - (1 if m <= 2 else 0)
    era = y_adj // 400 if y_adj >= 0 else (y_adj - 399) // 400
    yoe = y_adj - era * 400
    m_adj = m + (-3 if m > 2 else 9)
    doy = (153 * m_adj + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    days = era * 146097 + doe - 719468
    return days * 86400 + hh * 3600 + mm * 60 + ss


def _has_tz_suffix(ts_raw: Any) -> bool:
    return type(ts_raw) is str and bool(_TZ_SUFFIX_RE.search(ts_raw.strip()))


def _round_tz_shift_seconds(delta: int) -> int:
    """Round signed seconds delta to nearest 900-second timezone step using pure integer math."""
    rem = delta % 900
    base = delta - rem
    return base + (900 if rem >= 450 else 0)


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    valid = sorted((s, e) for s, e in intervals if e > s)
    if not valid:
        return []
    merged: list[tuple[int, int]] = [valid[0]]
    for s, e in valid[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))
    return merged


def _interval_overlap_seconds(start: int, end: int, merged: list[tuple[int, int]]) -> int:
    if end <= start or not merged:
        return 0
    total = 0
    for iv_start, iv_end in merged:
        if iv_end <= start:
            continue
        if iv_start >= end:
            break
        ov_start = start if start > iv_start else iv_start
        ov_end = end if end < iv_end else iv_end
        if ov_end > ov_start:
            total += ov_end - ov_start
    return total


def _infer_board_to_utc_shift(
    board_events: list[dict[str, Any]],
    transcript_events: list[tuple[int, dict[str, Any]]],
) -> int:
    """Infer integer TZ shift aligning naive local `board.jsonl` timestamps to UTC transcript events."""
    naive_board_epochs: dict[int, int] = {}
    for ev in board_events:
        ts_raw = ev.get("time")
        if _has_tz_suffix(ts_raw):
            continue
        ep = _parse_ts_epoch_seconds(ts_raw)
        if ep is not None:
            naive_board_epochs[ev["_seq"]] = ep
    if not naive_board_epochs:
        return 0

    best_candidate: tuple[int, int] | None = None
    for _, ev in transcript_events:
        t_raw = ev.get("created_at")
        if not _has_tz_suffix(t_raw):
            continue
        t_ep = _parse_ts_epoch_seconds(t_raw)
        if t_ep is None:
            continue
        matched_seqs: list[int] = []
        is_tool, payload = _extract_tool_payload(ev)
        if is_tool and payload:
            for m in _BOARD_SEQ_JSON_RE.finditer(payload):
                matched_seqs.append(int(m.group(1)))
        content_txt = ev.get("content") if type(ev.get("content")) is str else ""
        if content_txt and ev.get("type") == "SYSTEM_MESSAGE":
            for m in _BOARD_SEQ_MSG_RE.finditer(content_txt):
                matched_seqs.append(int(m.group(1)))
        for seq_num in matched_seqs:
            b_ep = naive_board_epochs.get(seq_num)
            if b_ep is None:
                continue
            delta = t_ep - b_ep
            shift = _round_tz_shift_seconds(delta)
            if not (-43200 <= shift <= 50400):
                continue
            residual = abs(delta - shift)
            if residual <= 300:
                cand = (residual, abs(shift), shift)
                if best_candidate is None or cand[:2] < best_candidate[:2]:
                    best_candidate = (cand[0], shift)
    return 0 if best_candidate is None else best_candidate[1]


def _load_watermark(watermark_path: Path | None) -> dict[str, Any]:
    default_state: dict[str, Any] = {
        "schema": SCHEMA_WATERMARK,
        "scan_count": 0,
        "board_seq": 0,
        "board_lines": 0,
        "transcript_line": 0,
        "transcript_step_index": 0,
        "audit_files": {},
        "audit_glob": None,
        "last_event_timestamp": "",
        "last_finding_ids": [],
    }
    if watermark_path is None:
        return default_state
    try:
        raw = _open_regular_nofollow_bytes(watermark_path, max_bytes=MAX_AUDIT_FILE_BYTES, label="watermark")
    except KaizenScannerError as exc:
        if exc.code in ("FILE_NOT_FOUND", "DIR_NOT_FOUND"):
            return default_state
        raise
    text = _decode_strict_utf8(raw, "watermark", require_lf_only=True)
    obj = _parse_strict_json_text(text, "watermark", allow_float=False)
    _require(type(obj) is dict, "INVALID_WATERMARK", "watermark root must be JSON object")
    _require(obj.get("schema") == SCHEMA_WATERMARK, "INVALID_WATERMARK_SCHEMA", f"unexpected watermark schema: {obj.get('schema')!r}")

    for key in ("scan_count", "board_seq", "board_lines", "transcript_line", "transcript_step_index"):
        val = obj.get(key, 0)
        _require(type(val) is int and val >= 0, "INVALID_WATERMARK_CURSOR", f"watermark.{key} must be non-negative int")

    audit_files = obj.get("audit_files", {})
    _require(type(audit_files) is dict, "INVALID_WATERMARK_AUDITS", "watermark.audit_files must be object")
    clean_audits: dict[str, dict[str, Any]] = {}
    for fname, meta in audit_files.items():
        _require(type(fname) is str and type(meta) is dict, "INVALID_WATERMARK_AUDITS", "invalid watermark audit_files entry")
        sha = meta.get("sha256")
        sz = meta.get("size")
        _require(type(sha) is str and len(sha) == 64, "INVALID_WATERMARK_AUDITS", f"invalid sha256 for {fname!r}")
        _require(type(sz) is int and sz >= 0, "INVALID_WATERMARK_AUDITS", f"invalid size for {fname!r}")
        clean_audits[fname] = {"sha256": sha, "size": sz}

    raw_glob = obj.get("audit_glob")
    clean_glob: str | None = _validate_audit_glob(raw_glob) if raw_glob is not None else None

    last_ts = obj.get("last_event_timestamp", "")
    _require(type(last_ts) is str, "INVALID_WATERMARK", "last_event_timestamp must be str")
    last_ids = obj.get("last_finding_ids", [])
    _require(type(last_ids) is list and all(type(x) is str for x in last_ids), "INVALID_WATERMARK", "last_finding_ids must be list[str]")

    return {
        "schema": SCHEMA_WATERMARK,
        "scan_count": obj["scan_count"],
        "board_seq": obj["board_seq"],
        "board_lines": obj["board_lines"],
        "transcript_line": obj["transcript_line"],
        "transcript_step_index": obj["transcript_step_index"],
        "audit_files": clean_audits,
        "audit_glob": clean_glob,
        "last_event_timestamp": last_ts,
        "last_finding_ids": list(last_ids),
    }


def _extract_tool_payload(event: dict[str, Any]) -> tuple[bool, str]:
    etype = event.get("type")
    role = event.get("role")
    kind = event.get("kind")
    is_tool = etype == "GENERIC" or role in _TOOL_ROLES or kind in _TOOL_ROLES or etype in _TOOL_ROLES or event.get("is_tool_output") is True

    chunks: list[str] = []
    if is_tool:
        for field in ("content", "output", "tool_output", "text"):
            val = event.get(field)
            if type(val) is str and val:
                chunks.append(val)
            elif type(val) is list:
                for item in val:
                    if type(item) is str and item:
                        chunks.append(item)
                    elif type(item) is dict:
                        for sub in ("text", "output", "content"):
                            if type(item.get(sub)) is str and item[sub]:
                                chunks.append(item[sub])
        return True, "\n".join(chunks)

    msg = event.get("message")
    if type(msg) is dict:
        mc = msg.get("content")
        msg_is_tool = msg.get("role") in _TOOL_ROLES
        if type(mc) is list:
            for item in mc:
                if type(item) is dict and (msg_is_tool or item.get("type") in _TOOL_ROLES or item.get("role") in _TOOL_ROLES):
                    for sub in ("text", "output", "tool_output", "content"):
                        if type(item.get(sub)) is str and item[sub]:
                            chunks.append(item[sub])
            if chunks:
                return True, "\n".join(chunks)
        elif type(mc) is str and msg_is_tool:
            return True, mc
    return False, ""


def _count_lines(text: str) -> int:
    if not text:
        return 0
    n = text.count("\n")
    return n if text.endswith("\n") else n + 1


def _extract_context_tokens(event: dict[str, Any]) -> int:
    for key in ("context_tokens", "total_tokens"):
        val = event.get(key)
        if type(val) is int and val >= 0:
            return val
    in_tok = event.get("input_tokens") if type(event.get("input_tokens")) is int and event.get("input_tokens") >= 0 else 0
    cache_tok = event.get("cache_read_tokens") if type(event.get("cache_read_tokens")) is int and event.get("cache_read_tokens") >= 0 else 0
    msg = event.get("message")
    if type(msg) is dict and type(msg.get("usage")) is dict:
        u = msg["usage"]
        if type(u.get("input_tokens")) is int and u["input_tokens"] >= 0:
            in_tok += u["input_tokens"]
        if type(u.get("cache_read_input_tokens")) is int and u["cache_read_input_tokens"] >= 0:
            cache_tok += u["cache_read_input_tokens"]
    return in_tok + cache_tok


def _parse_board_raw_line(raw_line: bytes, idx: int) -> dict[str, Any]:
    text_line = _decode_strict_utf8(raw_line, f"board_log:{idx}")
    ev = _parse_strict_json_text(text_line, f"board_log:{idx}", allow_float=True)
    _require(type(ev) is dict, "INVALID_BOARD_EVENT", f"board_log:{idx} must be JSON object")
    seq_val = ev.get("seq")
    seq = seq_val if type(seq_val) is int and seq_val >= 0 else idx
    ev_copy = dict(ev)
    ev_copy["_seq"] = seq
    return ev_copy


def _scan_board_window(
    board_path: Path | None,
    members_path: Path | None,
    prev_seq: int,
    max_window: int,
    *,
    prev_lines: int = 0,
) -> tuple[list[dict[str, Any]], int, int, int, dict[str, dict[str, Any]]]:
    """Read board entries strictly in `[watermark+1 .. head]` and optional sibling `members.json`."""
    members: dict[str, dict[str, Any]] = {}
    resolved_members = members_path
    if resolved_members is None and board_path is not None:
        cand = board_path.parent / "members.json"
        try:
            st = os.lstat(cand)
            if stat.S_ISREG(st.st_mode) and not stat.S_ISLNK(st.st_mode):
                resolved_members = cand
        except OSError:
            resolved_members = None

    if resolved_members is not None:
        m_raw = _open_regular_nofollow_bytes(resolved_members, max_bytes=MAX_AUDIT_FILE_BYTES, label="members_file")
        m_obj = _parse_strict_json_text(_decode_strict_utf8(m_raw, "members_file"), "members_file", allow_float=True)
        _require(type(m_obj) is dict, "INVALID_MEMBERS_FILE", "members_file root must be JSON object")
        raw_members = m_obj.get("members", m_obj)
        if type(raw_members) is dict:
            for name, info in raw_members.items():
                if type(name) is str and type(info) is dict:
                    members[name] = info

    if board_path is None:
        return [], prev_seq, 0, prev_seq, members

    leaf_fd = _open_regular_nofollow_fd(board_path, label="board_log")
    try:
        if prev_lines > 0 and prev_seq > 0:
            nonempty_idx = 0
            anchor_raw: bytes | None = None
            delta_raw: list[tuple[int, bytes]] = []
            delta_bytes = 0
            for raw_line in _stream_raw_lines(leaf_fd, label="board_log"):
                if not raw_line.strip():
                    continue
                nonempty_idx += 1
                if nonempty_idx == prev_lines:
                    anchor_raw = raw_line
                elif nonempty_idx > prev_lines:
                    delta_bytes += len(raw_line) + 1
                    _require(
                        delta_bytes <= MAX_SCAN_BYTES,
                        "BYTE_CAP_EXCEEDED",
                        f"board_log delta exceeds {MAX_SCAN_BYTES} bytes: {board_path}",
                    )
                    delta_raw.append((nonempty_idx, raw_line))
            if nonempty_idx == 0:
                return [], prev_seq, 0, prev_seq, members
            if nonempty_idx >= prev_lines and anchor_raw is not None:
                anchor_ev = _parse_board_raw_line(anchor_raw, prev_lines)
                if anchor_ev["_seq"] == prev_seq:
                    if not delta_raw:
                        return [], prev_seq, nonempty_idx, prev_seq + 1, members
                    delta_parsed = [_parse_board_raw_line(raw_l, idx) for idx, raw_l in delta_raw]
                    if all(ev["_seq"] > prev_seq for ev in delta_parsed):
                        head_seq = max(ev["_seq"] for ev in delta_parsed)
                        if max_window > 0 and head_seq - prev_seq > max_window:
                            min_seq = max(prev_seq, head_seq - max_window)
                        else:
                            min_seq = prev_seq
                        window_events = [ev for ev in delta_parsed if ev["_seq"] > min_seq]
                        scan_start_seq = window_events[0]["_seq"] if window_events else head_seq + 1
                        return window_events, head_seq, nonempty_idx, scan_start_seq, members
            os.lseek(leaf_fd, 0, os.SEEK_SET)

        parsed: list[dict[str, Any]] = []
        head_seq = 0
        nonempty_idx = 0
        total_bytes = 0
        for raw_line in _stream_raw_lines(leaf_fd, label="board_log"):
            if not raw_line.strip():
                continue
            total_bytes += len(raw_line) + 1
            _require(
                total_bytes <= MAX_SCAN_BYTES,
                "BYTE_CAP_EXCEEDED",
                f"board_log exceeds {MAX_SCAN_BYTES} bytes: {board_path}",
            )
            nonempty_idx += 1
            ev_copy = _parse_board_raw_line(raw_line, nonempty_idx)
            if ev_copy["_seq"] > head_seq:
                head_seq = ev_copy["_seq"]
            parsed.append(ev_copy)

        if nonempty_idx == 0:
            return [], prev_seq, 0, prev_seq, members

        if prev_seq >= head_seq:
            return [], head_seq, nonempty_idx, head_seq + 1, members

        if prev_seq == 0 and max_window > 0:
            min_seq = max(0, head_seq - max_window)
        elif max_window > 0 and head_seq - prev_seq > max_window:
            min_seq = max(prev_seq, head_seq - max_window)
        else:
            min_seq = prev_seq

        window_events = [ev for ev in parsed if ev["_seq"] > min_seq]
        scan_start_seq = window_events[0]["_seq"] if window_events else head_seq + 1
        return window_events, head_seq, nonempty_idx, scan_start_seq, members
    finally:
        try:
            os.close(leaf_fd)
        except OSError:
            pass


def _scan_transcript_window(
    transcript_path: Path | None,
    prev_line: int,
    prev_step: int,
    max_window: int,
) -> tuple[list[tuple[int, dict[str, Any]]], int, int, int, bool]:
    """Read transcript lines strictly in `[prev_line + 1 .. head]` using bounded-memory streaming."""
    if transcript_path is None:
        return [], prev_line, prev_step, prev_line + 1, False

    leaf_fd = _open_regular_nofollow_fd(transcript_path, label="transcript")
    try:
        buf_cap = max_window if max_window > 0 else None
        tail_buf: deque[tuple[int, bytes]] = deque(maxlen=buf_cap)
        total_lines = 0
        for lineno, raw_line in enumerate(_stream_raw_lines(leaf_fd, label="transcript"), start=1):
            total_lines = lineno
            if lineno > prev_line:
                tail_buf.append((lineno, raw_line))

        if total_lines == 0:
            return [], 0, 0, 1, total_lines < prev_line

        rotated = total_lines < prev_line
        if rotated:
            os.lseek(leaf_fd, 0, os.SEEK_SET)
            tail_buf = deque(maxlen=buf_cap)
            total_lines = 0
            for lineno, raw_line in enumerate(_stream_raw_lines(leaf_fd, label="transcript"), start=1):
                total_lines = lineno
                tail_buf.append((lineno, raw_line))
        elif prev_line >= total_lines:
            return [], total_lines, prev_step, total_lines + 1, False

        window_bytes = sum(len(raw_l) + 1 for _, raw_l in tail_buf)
        _require(
            window_bytes <= MAX_SCAN_BYTES,
            "BYTE_CAP_EXCEEDED",
            f"transcript window exceeds {MAX_SCAN_BYTES} bytes: {transcript_path}",
        )

        start_idx = tail_buf[0][0] if tail_buf else total_lines + 1
        window: list[tuple[int, dict[str, Any]]] = []
        max_step = prev_step
        for lineno, raw_line in tail_buf:
            if not raw_line.strip():
                continue
            line = _decode_strict_utf8(raw_line, f"transcript:{lineno}")
            ev = _parse_strict_json_text(line, f"transcript:{lineno}", allow_float=True)
            _require(type(ev) is dict, "INVALID_TRANSCRIPT_EVENT", f"transcript:{lineno} must be JSON object")
            step_val = ev.get("step_index")
            if type(step_val) is int and step_val > max_step:
                max_step = step_val
            window.append((lineno, ev))
        return window, total_lines, max_step, start_idx, rotated
    finally:
        try:
            os.close(leaf_fd)
        except OSError:
            pass


def _validate_audit_glob(pattern: Any) -> str:
    _require(
        type(pattern) is str and bool(pattern.strip()) and "/" not in pattern and "\\" not in pattern and ".." not in pattern,
        "INVALID_AUDIT_GLOB",
        f"invalid audit_glob pattern: {pattern!r}",
    )
    parts = [part.strip() for part in pattern.split(",")]
    _require(
        bool(parts) and all(bool(part) for part in parts),
        "INVALID_AUDIT_GLOB",
        f"empty sub-pattern in audit_glob: {pattern!r}",
    )
    return ",".join(parts)


def _scan_audit_dir_incremental(
    audit_dir: Path | None,
    prev_audits: dict[str, dict[str, Any]],
    *,
    audit_glob: str = "AUDIT-*.md",
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Scan only new or changed audit reports matching `audit_glob` (zero duplicate rescanning)."""
    clean_glob = _validate_audit_glob(audit_glob)
    glob_parts = tuple(clean_glob.split(","))
    updated_map = dict(prev_audits)
    if audit_dir is None:
        return [], updated_map

    dir_fd = _open_parent_dir_nofollow(audit_dir, "audit_dir", create_dirs=False)
    try:
        entries = sorted(os.listdir(dir_fd))
    finally:
        os.close(dir_fd)

    new_docs: list[dict[str, Any]] = []
    for name in entries:
        if not any(fnmatch.fnmatchcase(name, pat) for pat in glob_parts):
            continue
        fpath = audit_dir / name
        raw = _open_regular_nofollow_bytes(fpath, max_bytes=MAX_AUDIT_FILE_BYTES, label=f"audit_report({name})")
        digest = _sha256_bytes(raw)
        prev_meta = prev_audits.get(name)
        if prev_meta is not None and prev_meta.get("sha256") == digest:
            continue
        text = _decode_strict_utf8(raw, f"audit_report({name})")
        updated_map[name] = {"sha256": digest, "size": len(raw)}
        new_docs.append({"name": name, "sha256": digest, "bytes": len(raw), "text": text})
    return new_docs, updated_map


_DATE_SUFFIX_RE = re.compile(r"[-_](?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\d{2}$", re.IGNORECASE)


def _normalize_track_id(filename: str) -> str:
    match = _TRACK_ID_RE.search(filename)
    if match is not None:
        return match.group(1).upper()
    stem = filename[:-3] if filename.endswith(".md") else filename
    matches = list(_DELTA_ROUND_RE.finditer(stem))
    if matches:
        last = matches[-1]
        if last.end() == len(stem) or stem[last.end() :].strip("-_").upper() in {"EXT", "BLIND", "AUDIT", "SUMMARY"}:
            norm = stem[: last.start()] + stem[last.end() :]
        else:
            norm = _DELTA_ROUND_RE.sub("", stem)
    else:
        norm = stem
    norm = re.sub(r"_{2,}", "_", re.sub(r"-{2,}", "-", norm)).strip("-_")
    norm = _DATE_SUFFIX_RE.sub("", norm).strip("-_")
    return norm or stem


def _extract_audit_round_tag(filename: str) -> str:
    """Return canonical round tag (`R1`, `R2`, ..., `DELTA2`, ...) for an audit filename."""
    matches = list(_DELTA_ROUND_RE.finditer(filename))
    if not matches:
        return "R1"
    delta_m = matches[-1]
    if delta_m.group(1) or delta_m.group(2):
        return f"DELTA{delta_m.group(1) or delta_m.group(2)}"
    return f"R{delta_m.group(3)}"


_AUDIT_CLOSED_ROW_RE = re.compile(
    r"^\s*\|(?![^\n]*\|\s*\*{0,2}`?(?:PARTIAL|OPEN|FAIL|NEEDS-FIX)`?\*{0,2}(?:\s*\*\([^|\n]*\)\*)?(?:\s*/\s*\*{0,2}`?(?:CLOSED|PARTIAL|OPEN|FAIL|NEEDS-FIX)`?\*{0,2})?\s*\|)"
    r"(?![^\n]*\|\s*\*{0,2}`?(?:CLOSED|VERIFIED(?:\s+CLOSED)?)`?\*{0,2}\s*/\s*\*{0,2}`?(?:PARTIAL|OPEN|FAIL|NEEDS-FIX)`?\*{0,2}(?:\s*\*?\([^|\n]*\)\*?)?\s*\|)"
    r"[^\n]*\|\s*"
    r"\*{0,2}`?(?:CLOSED|VERIFIED(?:\s+CLOSED)?)`?\*{0,2}"
    r"(?:\s*/\s*\*{0,2}`?(?:CLOSED|VERIFIED(?:\s+CLOSED)?)`?\*{0,2})?"
    r"(?:\s*\*{0,2}\([^|\n]*\)\*{0,2})?\s*\|(?:[^\n]*\|\s*)?$",
    re.MULTILINE | re.IGNORECASE,
)


def _strip_closed_audit_table_rows(text: str) -> str:
    """Drop closed remediation-matrix rows so historical fixes do not re-trigger K-03."""
    return _AUDIT_CLOSED_ROW_RE.sub("", text)


def _is_clean_zero_finding_audit(text: str) -> bool:
    """Return True when an audit report explicitly passes with 0 HIGH/MED/LOW (or 0 P0/P1/P2) findings."""
    stripped_lines = [ln.replace("`", "").replace("*", "") for ln in text.splitlines()[:45]]
    windows = list(stripped_lines) + [
        f"{stripped_lines[i]} {stripped_lines[i + 1]}" for i in range(len(stripped_lines) - 1)
    ]
    has_clean_disp = any(
        _AUDIT_DISP_LINE_RE.search(ln)
        and _AUDIT_ZERO_FINDINGS_RE.search(ln)
        and not _AUDIT_BAD_DISP_RE.search(ln)
        and not _AUDIT_NONZERO_P_RE.search(ln)
        for ln in windows
    )
    if not has_clean_disp:
        return False
    stripped_full = text.replace("`", "").replace("*", "")
    return not (_AUDIT_OPEN_HEADING_RE.search(stripped_full) or _AUDIT_OPEN_ITEM_RE.search(stripped_full))


def _extract_duration_seconds(text: str) -> int:
    best = 0
    for m in _DURATION_MIN_RE.finditer(text):
        val_str = m.group(1)
        sec_est = int(Fraction(val_str) * 60)
        if sec_est > best:
            best = sec_est
    for m in _DURATION_SEC_RE.finditer(text):
        val_str = m.group(1)
        sec_est = int(Fraction(val_str))
        if sec_est > best:
            best = sec_est
    return best


def _extract_mutate_duration_seconds(text: str) -> int:
    """Extract duration strictly in the same clause/line around non-pipeline-diagram mutate mentions."""
    best = 0
    for m in _MUTATE_HINT_RE.finditer(text):
        edge_ctx = text[max(0, m.start() - 8) : min(len(text), m.end() + 8)]
        if _PIPELINE_ARROW_RE.search(edge_ctx):
            continue
        win_start = max(0, m.start() - 140)
        left = text[win_start : m.start()]
        left_stops = list(_CLAUSE_STOP_RE.finditer(left))
        if left_stops:
            win_start += left_stops[-1].end()
        win_end = min(len(text), m.end() + 140)
        right = text[m.end() : win_end]
        right_stop = _CLAUSE_STOP_RE.search(right)
        if right_stop is not None:
            win_end = m.end() + right_stop.start()
        dur = _extract_duration_seconds(text[win_start:win_end])
        if dur > best:
            best = dur
    return best


def _extract_probe_wall_overrun(text: str) -> tuple[int, int] | None:
    """Return `(measured_s, budget_s)` when a probe post reports GPU wall-clock exceeding budget."""
    best: tuple[int, int] | None = None
    for m in _PROBE_WALL_RE.finditer(text):
        raw_measured = m.group(1) or m.group(4)
        op = m.group(2) or m.group(5)
        cap_raw = m.group(3) or m.group(6)
        if raw_measured is None:
            continue
        measured_f = Fraction(raw_measured)
        if op in ("<", "<=") and cap_raw is not None and measured_f <= Fraction(cap_raw):
            continue
        budget_f = Fraction(cap_raw) if cap_raw is not None else Fraction(K04_MAX_PROBE_WALL_SECONDS)
        if measured_f > budget_f:
            cand = (int(measured_f), int(budget_f))
            if best is None or cand[0] > best[0]:
                best = cand
    return best


def _match_active_snapshot_owners(entry_name: str, members: dict[str, dict[str, Any]]) -> list[str]:
    """Return active (non-killed) swarm members whose track or job tokens match a temp snapshot name."""
    if not members:
        return []
    active_names = [
        name
        for name, info in sorted(members.items())
        if not (info.get("killed") is True or info.get("phase") == "KILLED")
    ]
    if not active_names:
        return []
    track_match = _TRACK_ID_RE.search(entry_name)
    if track_match is not None:
        track_tok = track_match.group(1).lower()
        token_rx = re.compile(rf"(?<![a-z0-9]){re.escape(track_tok)}(?![a-z0-9])", re.IGNORECASE)
        return [m for m in active_names if token_rx.search(m)]
    stem_tokens = [
        tok
        for tok in re.split(r"[^a-z0-9]+", entry_name.lower())
        if len(tok) >= 4 and tok not in _STEM_IGNORE_TOKENS
    ]
    if not stem_tokens:
        return []
    owners: list[str] = []
    for m in active_names:
        m_tokens = set(re.split(r"[^a-z0-9]+", m.lower()))
        if any(tok in m_tokens for tok in stem_tokens):
            owners.append(m)
    return owners


def _is_pid_alive(pid: int) -> bool:
    """Return True when positive POSIX PID exists (fail-safe True on EPERM)."""
    if type(pid) is not int or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _dir_regular_bytes_nofollow(root: Path, *, max_entries: int = 20000) -> int:
    """Compute bounded regular-file byte total inside `root` without following symlinks."""
    total = 0
    seen = 0
    stack: list[Path] = [root]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    seen += 1
                    if seen > max_entries:
                        return total
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if stat.S_ISLNK(st.st_mode):
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(Path(entry.path))
                    elif stat.S_ISREG(st.st_mode):
                        total += int(st.st_size)
        except OSError:
            continue
    return total


def _delete_dir_tree_nofollow(parent_fd: int, name: str, *, dry_run: bool = False) -> tuple[int, int, int]:
    """Delete regular directory tree via `dir_fd` + `O_NOFOLLOW` without following symlinks."""
    cur_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    total_bytes = 0
    files_count = 0
    dirs_count = 0
    try:
        if not dry_run:
            cur_st = os.fstat(cur_fd)
            if (cur_st.st_mode & 0o700) != 0o700:
                os.fchmod(cur_fd, stat.S_IMODE(cur_st.st_mode) | 0o700)
        for child in sorted(os.listdir(cur_fd)):
            cst = os.stat(child, dir_fd=cur_fd, follow_symlinks=False)
            if stat.S_ISLNK(cst.st_mode):
                files_count += 1
                if not dry_run:
                    os.unlink(child, dir_fd=cur_fd)
            elif stat.S_ISDIR(cst.st_mode):
                c_bytes, c_files, c_dirs = _delete_dir_tree_nofollow(cur_fd, child, dry_run=dry_run)
                total_bytes += c_bytes
                files_count += c_files
                dirs_count += c_dirs
            else:
                if stat.S_ISREG(cst.st_mode):
                    total_bytes += int(cst.st_size)
                files_count += 1
                if not dry_run:
                    os.unlink(child, dir_fd=cur_fd)
    finally:
        try:
            os.close(cur_fd)
        except OSError:
            pass
    if not dry_run:
        os.rmdir(name, dir_fd=parent_fd)
    dirs_count += 1
    return total_bytes, files_count, dirs_count


def reclaim_dead_shm_mutators(
    *,
    shm_dir: Path | None = None,
    pid_alive_fn: Any = None,
    proc_exists_fn: Any = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Safely reclaim ONLY verified dead-PID `{aletheia,fast}_mut_<pid>_*` directories in `shm_dir`."""
    eff_shm = _default_shm_dir() if shm_dir is None else shm_dir
    shm_fd = _open_parent_dir_nofollow(eff_shm, "shm_dir", create_dirs=False)
    alive_check = _is_pid_alive if pid_alive_fn is None else pid_alive_fn
    if proc_exists_fn is not None:
        proc_check = proc_exists_fn
    elif os.path.isdir("/proc"):
        proc_check = lambda p: os.path.exists(f"/proc/{p}")
    else:
        proc_check = _is_pid_alive

    reclaimed: list[dict[str, Any]] = []
    preserved_live: list[dict[str, Any]] = []
    skipped_symlinks: list[str] = []
    reclaimed_bytes = 0
    reclaimed_files = 0
    reclaimed_dirs = 0
    self_pid = os.getpid()

    try:
        for name in sorted(os.listdir(shm_fd)):
            mut_match = _MUT_TEMP_DIR_RE.match(name)
            if mut_match is None:
                continue
            pid = int(mut_match.group(1))
            try:
                st = os.stat(name, dir_fd=shm_fd, follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode):
                skipped_symlinks.append(name)
                continue
            if not stat.S_ISDIR(st.st_mode):
                continue

            if pid == self_pid or bool(proc_check(pid)) or bool(alive_check(pid)):
                preserved_live.append({"name": name, "pid": pid})
                continue

            try:
                b_cnt, f_cnt, d_cnt = _delete_dir_tree_nofollow(shm_fd, name, dry_run=dry_run)
            except OSError as exc:
                raise KaizenScannerError(
                    "RECLAIM_SHM_FAILED",
                    f"failed reclaiming dead shm mutator {eff_shm / name}: {exc.strerror or exc}",
                ) from None
            reclaimed_bytes += b_cnt
            reclaimed_files += f_cnt
            reclaimed_dirs += d_cnt
            reclaimed.append({"name": name, "pid": pid, "bytes": b_cnt, "files": f_cnt, "dirs": d_cnt})
    finally:
        try:
            os.close(shm_fd)
        except OSError:
            pass

    return {
        "schema": SCHEMA_RECLAIM,
        "dry_run": bool(dry_run),
        "shm_dir": str(eff_shm),
        "reclaimed_count": len(reclaimed),
        "reclaimed_bytes": reclaimed_bytes,
        "reclaimed_files": reclaimed_files,
        "reclaimed_dirs": reclaimed_dirs,
        "preserved_live_count": len(preserved_live),
        "skipped_symlink_count": len(skipped_symlinks),
        "reclaimed": reclaimed,
        "preserved_live": preserved_live,
        "skipped_symlinks": skipped_symlinks,
    }


def _read_ancestor_pids() -> set[int]:
    """Return current PID and up to 32 `/proc/<pid>/stat` ancestor PIDs."""
    ancestors: set[int] = set()
    cur = os.getpid()
    for _ in range(32):
        if cur <= 1 or cur in ancestors:
            break
        ancestors.add(cur)
        stat_path = Path(f"/proc/{cur}/stat")
        try:
            raw = stat_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            break
        rparen = raw.rfind(")")
        if rparen < 0:
            break
        rest = raw[rparen + 2 :].split()
        if len(rest) < 2:
            break
        try:
            cur = int(rest[1])
        except ValueError:
            break
    return ancestors


def _collect_live_temp_proc_refs(
    temp_roots: tuple[Path, ...],
    *,
    ignore_pids: set[int] | None = None,
) -> list[tuple[int, tuple[str, ...]]]:
    """Return `(pid, referenced_paths)` for live processes holding/referencing entries under `temp_roots`."""
    if not temp_roots or not os.path.isdir("/proc"):
        return []
    root_pairs: list[tuple[str, str, re.Pattern[str]]] = []
    for root in temp_roots:
        r_str = os.path.normpath(str(root))
        r_prefix = "/" if r_str == "/" else (r_str.rstrip("/") + "/")
        rx = re.compile(re.escape(r_prefix) + r"[^\s\"'`;|&<>]+")
        root_pairs.append((r_str, r_prefix, rx))

    skip_pids = _read_ancestor_pids() if ignore_pids is None else set(ignore_pids)
    out: list[tuple[int, tuple[str, ...]]] = []
    try:
        with os.scandir("/proc") as proc_it:
            for entry in proc_it:
                if not entry.name.isdigit():
                    continue
                pid = int(entry.name)
                if pid in skip_pids:
                    continue
                proc_dir = Path(entry.path)
                refs: set[str] = set()
                try:
                    cwd_tgt = os.path.normpath(os.readlink(proc_dir / "cwd"))
                    for r_str, r_prefix, _ in root_pairs:
                        if cwd_tgt == r_str or cwd_tgt.startswith(r_prefix):
                            refs.add(cwd_tgt)
                except OSError:
                    pass
                try:
                    with os.scandir(proc_dir / "fd") as fd_it:
                        for fd_entry in fd_it:
                            try:
                                fd_tgt = os.path.normpath(os.readlink(fd_entry.path))
                            except OSError:
                                continue
                            for r_str, r_prefix, _ in root_pairs:
                                if fd_tgt == r_str or fd_tgt.startswith(r_prefix):
                                    refs.add(fd_tgt)
                except OSError:
                    pass
                try:
                    raw_cmd = (proc_dir / "cmdline").read_bytes()
                except OSError:
                    raw_cmd = b""
                if raw_cmd:
                    for part in raw_cmd.split(b"\x00"):
                        if not part:
                            continue
                        arg = part.decode("utf-8", errors="replace")
                        for _, r_prefix, rx in root_pairs:
                            if r_prefix not in arg:
                                continue
                            for m in rx.finditer(arg):
                                refs.add(os.path.normpath(m.group(0)))
                if refs:
                    out.append((pid, tuple(sorted(refs))))
    except OSError:
        return []
    out.sort(key=lambda item: item[0])
    return out


def _match_live_proc_owners(
    item_path: str,
    proc_refs: list[tuple[int, tuple[str, ...]]],
) -> list[str]:
    """Return `pid:<n>` owner tags for live processes holding or referencing `item_path`."""
    norm_item = os.path.normpath(item_path)
    item_sub = "/" if norm_item == "/" else (norm_item.rstrip("/") + "/")
    owners: list[str] = []
    for pid, refs in proc_refs:
        if any(ref == norm_item or ref.startswith(item_sub) for ref in refs):
            owners.append(f"pid:{pid}")
    return owners


def _sanitize_proc_text(text: str) -> str:
    """Replace user home directory prefix with `$HOME` so diagnostics never emit `unix_home_path`."""
    home_str = os.path.normpath(str(Path.home()))
    if home_str and home_str != "/" and home_str in text:
        return text.replace(home_str, "$HOME")
    return text


def _classify_runaway_worker_proc(
    argv: list[str],
    cwd: str,
    elapsed_s: int,
    rss_mib: int,
) -> str | None:
    """Return runaway kind when a search/audit process violates scope/resource bounds, else None."""
    if not argv:
        return None
    exe = os.path.basename(argv[0])
    if exe in ("bash", "sh", "zsh", "dash", "fish"):
        return None
    cmd = " ".join(argv)
    if "kaizen_session_scanner.py" in cmd or "--self-test" in argv or "--help" in argv:
        return None

    if exe in ("grep", "egrep", "fgrep"):
        has_bin_skip = any(
            a == "--binary-files=without-match"
            or (a.startswith("-") and not a.startswith("--") and "I" in a[1:])
            for a in argv[1:]
        )
        is_recursive = any(
            a == "--recursive"
            or (a.startswith("-") and not a.startswith("--") and ("r" in a[1:] or "R" in a[1:]))
            for a in argv[1:]
        )
        cwd_name = os.path.basename(cwd.rstrip("/"))
        broad_target = bool(
            _RUNAWAY_TRACK_GLOB_RE.search(cmd)
            or (
                is_recursive
                and cwd_name == "expedition"
                and any(a == "." or a.rstrip("/").endswith("/expedition") for a in argv[1:] if not a.startswith("-"))
            )
        )
        if is_recursive and not has_bin_skip and broad_target and (
            elapsed_s >= K06_RUNAWAY_ELAPSED_SECONDS or rss_mib >= K06_RUNAWAY_RSS_MIB
        ):
            return "unguarded_grep_binary_scan"

    is_aletheia_audit = "aletheia" in cmd and ("audit-check" in argv[1:] or "safety-scan" in argv[1:])
    if is_aletheia_audit:
        cwd_name = os.path.basename(cwd.rstrip("/"))
        has_root_dot = any(
            (a == "." and cwd_name == "expedition") or a.rstrip("/").endswith("/expedition")
            for a in argv[1:]
            if not a.startswith("-")
        )
        if has_root_dot and (
            elapsed_s >= K06_RUNAWAY_ELAPSED_SECONDS or rss_mib >= K06_RUNAWAY_RSS_MIB
        ):
            return "monorepo_root_audit_check"

    if (exe in ("grep", "egrep", "fgrep", "rg", "find") or is_aletheia_audit) and (
        elapsed_s >= K06_STALL_SECONDS or rss_mib >= 1024
    ):
        return "long_running_search_or_audit"
    return None


def _probe_tmpfs_pressure(
    tmp_path: Path | None = None,
    *,
    mounts_path: Path | None = None,
    statvfs_fn: Any = None,
) -> dict[str, Any]:
    """Read-only /tmp tmpfs utilization probe (`K-06` RAM-backed tmpfs pressure guard)."""
    target = Path("/tmp") if tmp_path is None else tmp_path
    mpath = Path("/proc/mounts") if mounts_path is None else mounts_path
    is_tmpfs = False
    try:
        target_s = str(target)
        for line in mpath.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[1] == target_s and parts[2] == "tmpfs":
                is_tmpfs = True
                break
    except OSError:
        is_tmpfs = False
    try:
        st = os.statvfs(target) if statvfs_fn is None else statvfs_fn(target)
        frsize = int(getattr(st, "f_frsize", 0) or getattr(st, "f_bsize", 0))
        blocks = int(getattr(st, "f_blocks", 0))
        bavail = int(getattr(st, "f_bavail", 0))
        bfree = int(getattr(st, "f_bfree", bavail))
        total_b = max(0, blocks * frsize)
        avail_b = max(0, bavail * frsize)
        used_b = max(0, (blocks - bfree) * frsize)
        used_pct = round((100.0 * used_b / total_b), 2) if total_b > 0 else 0.0
    except OSError:
        total_b = 0
        avail_b = 0
        used_b = 0
        used_pct = 0.0
    if is_tmpfs and used_pct >= K06_TMPFS_HIGH_PCT:
        level = "HIGH"
    elif is_tmpfs and used_pct >= K06_TMPFS_WARN_PCT:
        level = "MED"
    else:
        level = "OK"
    return {
        "path": str(target),
        "is_tmpfs": is_tmpfs,
        "total_bytes": total_b,
        "used_bytes": used_b,
        "avail_bytes": avail_b,
        "used_pct": used_pct,
        "pressure_level": level,
    }


def _collect_runaway_worker_procs(*, ignore_pids: set[int] | None = None) -> list[dict[str, Any]]:
    """Inspect live `/proc` processes for long-running or high-RSS search/audit runaways."""
    if not os.path.isdir("/proc"):
        return []
    try:
        uptime_raw = Path("/proc/uptime").read_text(encoding="utf-8", errors="replace").split()[0]
        uptime_s = int(Fraction(uptime_raw))
        clk_tck = int(os.sysconf("SC_CLK_TCK"))
        if clk_tck <= 0:
            return []
    except (OSError, ValueError, IndexError):
        return []

    skip_pids = _read_ancestor_pids() if ignore_pids is None else set(ignore_pids)
    found: list[dict[str, Any]] = []
    try:
        with os.scandir("/proc") as proc_it:
            for entry in proc_it:
                if not entry.name.isdigit():
                    continue
                pid = int(entry.name)
                if pid in skip_pids:
                    continue
                proc_dir = Path(entry.path)
                try:
                    raw_cmd = (proc_dir / "cmdline").read_bytes()
                    if not raw_cmd:
                        continue
                    argv = [
                        part.decode("utf-8", errors="replace")
                        for part in raw_cmd.split(b"\x00")
                        if part
                    ]
                    if not argv:
                        continue
                    stat_raw = (proc_dir / "stat").read_text(encoding="utf-8", errors="replace")
                    rparen = stat_raw.rfind(")")
                    if rparen < 0:
                        continue
                    stat_fields = stat_raw[rparen + 2 :].split()
                    if len(stat_fields) <= 19:
                        continue
                    start_ticks = int(stat_fields[19])
                    elapsed_s = max(0, uptime_s - (start_ticks // clk_tck))
                    rss_mib = 0
                    for st_line in (proc_dir / "status").read_text(encoding="utf-8", errors="replace").splitlines():
                        if st_line.startswith("VmRSS:"):
                            parts = st_line.split()
                            if len(parts) >= 2 and parts[1].isdigit():
                                rss_mib = int(parts[1]) // 1024
                            break
                    try:
                        cwd = os.path.normpath(os.readlink(proc_dir / "cwd"))
                    except OSError:
                        cwd = ""
                except (OSError, ValueError):
                    continue

                kind = _classify_runaway_worker_proc(argv, cwd, elapsed_s, rss_mib)
                if kind is None:
                    continue
                found.append(
                    {
                        "pid": pid,
                        "kind": kind,
                        "elapsed_seconds": elapsed_s,
                        "rss_mib": rss_mib,
                        "cwd": _sanitize_proc_text(cwd),
                        "cmd_preview": _sanitize_proc_text(" ".join(argv))[:180],
                    }
                )
    except OSError:
        return []
    found.sort(key=lambda item: item["pid"])
    return found


def _resolve_brain_root(board_log: Path | None, brain_root: Path | None) -> Path | None:
    """Resolve `<brain>` directory from explicit override or `<brain>/<id>/.system_generated/swarm/board.jsonl`."""
    if brain_root is not None:
        return brain_root
    if (
        board_log is not None
        and board_log.parent.name == "swarm"
        and board_log.parent.parent.name == ".system_generated"
    ):
        return board_log.parent.parent.parent.parent
    return None


def _read_transcript_tail_events(
    transcript_path: Path,
    *,
    max_bytes: int = K06_WORKER_TAIL_BYTES,
) -> list[dict[str, Any]]:
    """Read up to `max_bytes` trailing JSONL events from a worker transcript via `O_NOFOLLOW`."""
    try:
        leaf_fd = _open_regular_nofollow_fd(transcript_path, label="worker_transcript")
    except KaizenScannerError as exc:
        if exc.code in ("FILE_NOT_FOUND", "DIR_NOT_FOUND"):
            return []
        raise
    try:
        st = os.fstat(leaf_fd)
        offset = max(0, int(st.st_size) - max_bytes)
        if offset > 0:
            os.lseek(leaf_fd, offset, os.SEEK_SET)
        chunks: list[bytes] = []
        total = 0
        read_cap = max_bytes + 4096
        while total < read_cap:
            chunk = os.read(leaf_fd, min(_READ_CHUNK_BYTES, read_cap - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        try:
            os.close(leaf_fd)
        except OSError:
            pass

    raw = b"".join(chunks)
    if not raw:
        return []
    if offset > 0:
        if b"\n" not in raw:
            return []
        raw = raw.split(b"\n", 1)[1]
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    out: list[dict[str, Any]] = []
    for idx, raw_line in enumerate(lines):
        try:
            txt = _decode_strict_utf8(raw_line, "worker_transcript_tail")
            ev = _parse_strict_json_text(txt, "worker_transcript_tail", allow_float=True)
        except KaizenScannerError:
            # Tolerate a half-flushed final JSONL line on an actively writing worker.
            if idx == len(lines) - 1:
                continue
            raise
        if type(ev) is dict:
            out.append(ev)
    return out


def _has_pending_background_task(events: list[dict[str, Any]]) -> bool:
    """Return True when worker events leave an unresolved background task or timer pending."""
    pending_ids: set[str] = set()
    anon_running = False
    pending_schedule = False
    for ev in events:
        etype = ev.get("type")
        txt = ev.get("content") if type(ev.get("content")) is str else ""
        if etype == "GENERIC":
            is_running = ev.get("status") == "RUNNING"
            m_bg = _BG_TASK_RUNNING_RE.search(txt) if txt else None
            if m_bg is not None:
                pending_ids.add(m_bg.group(1))
            elif is_running:
                anon_running = True
        elif etype == "PLANNER_RESPONSE":
            tcalls = ev.get("tool_calls")
            if type(tcalls) is list:
                for tc in tcalls:
                    if type(tc) is dict and tc.get("name") == "schedule":
                        pending_schedule = True
        elif etype == "SYSTEM_MESSAGE" and txt:
            m_sender = _BG_TASK_SENDER_RE.search(txt)
            if m_sender is not None:
                pending_ids.discard(m_sender.group(1))
            for tid in list(pending_ids):
                if tid in txt:
                    pending_ids.discard(tid)
            low = txt.lower()
            if "timer" in low or "cron" in low or "schedule" in low:
                pending_schedule = False
            anon_running = False
    return bool(pending_ids or anon_running or pending_schedule)


def _saw_post_message_since_wakeup(events: list[dict[str, Any]]) -> bool:
    """Return True if the worker invoked `post_message` after its latest board/start wakeup."""
    saw_post = False
    for ev in events:
        etype = ev.get("type")
        txt = ev.get("content") if type(ev.get("content")) is str else ""
        if etype == "SYSTEM_MESSAGE" and txt and _WAKEUP_SYS_RE.search(txt):
            saw_post = False
        elif etype == "PLANNER_RESPONSE":
            tcalls = ev.get("tool_calls")
            if type(tcalls) is list:
                for tc in tcalls:
                    if type(tc) is dict and tc.get("name") == "post_message":
                        saw_post = True
    return saw_post


def _collect_active_worker_anomalies(
    members: dict[str, dict[str, Any]],
    *,
    board_log: Path | None = None,
    brain_root: Path | None = None,
    head_seq: int = 0,
    reference_epoch: int | None = None,
    prev_board_seq: int = 0,
    prev_event_epoch: int | None = None,
    done_agents: set[str] | frozenset[str] = frozenset(),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Detect silent worker filter/API crashes, silent completions without `post_message`, and dormant `@monitor` workers."""
    if not members:
        return [], []
    eff_brain = _resolve_brain_root(board_log, brain_root)
    candidate_members = [
        (name, info)
        for name, info in sorted(members.items())
        if name != "coordinator" and not name.startswith("kaizen-")
    ]
    active_non_monitor_count = sum(
        1
        for name, info in candidate_members
        if name != "monitor" and not (info.get("killed") is True or info.get("phase") == "KILLED")
    )

    worker_crashes: list[dict[str, Any]] = []
    dormant_monitors: list[dict[str, Any]] = []
    for name, info in candidate_members:
        is_killed = info.get("killed") is True or info.get("phase") == "KILLED"
        if is_killed and prev_board_seq <= 0 and prev_event_epoch is None:
            continue
        conv_id = info.get("conversation_id")
        tail_evs: list[dict[str, Any]] = []
        w_log: Path | None = None
        if eff_brain is not None and type(conv_id) is str and _SAFE_CONV_ID_RE.fullmatch(conv_id):
            w_log = eff_brain / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            tail_evs = _read_transcript_tail_events(w_log)
        if not tail_evs:
            continue

        last_ev = tail_evs[-1]
        last_txt = last_ev.get("content") if type(last_ev.get("content")) is str else ""
        last_tokens = _extract_context_tokens(last_ev)
        is_filter_or_api_crash = (
            last_ev.get("type") == "PLANNER_RESPONSE"
            and not last_ev.get("tool_calls")
            and last_tokens == 0
            and bool(_WORKER_BLOCKED_RE.search(last_txt))
        )
        is_unrecovered_quota_err = (
            last_ev.get("type") == "SYSTEM_MESSAGE"
            and bool(_QUOTA_EXHAUSTED_RE.search(last_txt))
        )
        is_silent_completion = False
        if (
            not (is_filter_or_api_crash or is_unrecovered_quota_err)
            and w_log is not None
            and last_ev.get("type") == "PLANNER_RESPONSE"
            and not last_ev.get("tool_calls")
            and bool(last_txt.strip())
            and last_tokens > 0
            and not _WORKER_BLOCKED_RE.search(last_txt)
            and name not in done_agents
            and not _saw_post_message_since_wakeup(tail_evs)
        ):
            bg_evs = _read_transcript_tail_events(w_log, max_bytes=K06_WORKER_BG_TAIL_BYTES)
            if not _has_pending_background_task(bg_evs):
                is_silent_completion = True

        if is_filter_or_api_crash or is_unrecovered_quota_err or is_silent_completion:
            in_window = True
            if is_killed:
                crash_ts = last_ev.get("created_at")
                crash_epoch = _parse_ts_epoch_seconds(crash_ts) if _has_tz_suffix(crash_ts) else None
                wait_since = info.get("wait_since")
                if prev_event_epoch is not None and crash_epoch is not None:
                    in_window = crash_epoch > prev_event_epoch
                elif prev_board_seq > 0 and type(wait_since) is int:
                    in_window = wait_since > prev_board_seq
                else:
                    in_window = False
            if in_window:
                if is_silent_completion:
                    kind = "silent_completion_no_post_message"
                elif "filter" in last_txt.lower():
                    kind = "safety_filter_block"
                else:
                    kind = "quota_or_api_block"
                rec: dict[str, Any] = {
                    "agent": name,
                    "step_index": last_ev.get("step_index"),
                    "created_at": str(last_ev.get("created_at", "")),
                    "kind": kind,
                    "wake_mode": str(info.get("wake_mode", "")),
                    "killed": is_killed,
                }
                if last_tokens > 0:
                    rec["tokens"] = last_tokens
                worker_crashes.append(rec)

        if not is_killed and name == "monitor" and active_non_monitor_count >= 1 and head_seq > 0:
            last_read = info.get("last_read_seq")
            lag_seqs = (head_seq - last_read) if type(last_read) is int else 0
            mon_epoch: int | None = None
            for m_ev in reversed(tail_evs):
                m_ts = m_ev.get("created_at")
                if _has_tz_suffix(m_ts):
                    mon_epoch = _parse_ts_epoch_seconds(m_ts)
                    if mon_epoch is not None:
                        break
            stale_s = (reference_epoch - mon_epoch) if (reference_epoch is not None and mon_epoch is not None) else 0
            if lag_seqs >= K06_MONITOR_LAG_SEQS and stale_s > K06_STALL_SECONDS:
                dormant_monitors.append(
                    {
                        "agent": name,
                        "last_read_seq": last_read,
                        "head_seq": head_seq,
                        "lag_seqs": lag_seqs,
                        "stale_seconds": stale_s,
                    }
                )
    return worker_crashes, dormant_monitors


def _split_shell_segments(cmd: str) -> list[str]:
    """Split potentially quoted/multiline CommandLine into trimmed segments outside quotes."""
    raw_cmd = cmd.strip()
    if len(raw_cmd) >= 2 and raw_cmd[0] == raw_cmd[-1] and raw_cmd[0] in ("'", '"'):
        if raw_cmd[0] == '"':
            try:
                decoded = json.loads(raw_cmd)
                raw_cmd = decoded if type(decoded) is str else raw_cmd[1:-1]
            except Exception:
                raw_cmd = raw_cmd[1:-1]
        else:
            raw_cmd = raw_cmd[1:-1]

    segments: list[str] = []
    cur: list[str] = []
    in_sq = False
    in_dq = False
    escaped = False
    i = 0
    n = len(raw_cmd)
    while i < n:
        ch = raw_cmd[i]
        if escaped:
            cur.append(ch)
            escaped = False
            i += 1
            continue
        if in_sq:
            if ch == "'":
                in_sq = False
            cur.append(ch)
            i += 1
            continue
        if ch == "\\" and raw_cmd[i : i + 2] == "\\n" and not in_dq:
            seg = "".join(cur).strip()
            if seg:
                segments.append(seg)
            cur = []
            i += 2
            continue
        if ch == "\\":
            escaped = True
            cur.append(ch)
            i += 1
            continue
        if ch == '"' and not in_sq:
            in_dq = not in_dq
            cur.append(ch)
            i += 1
            continue
        if ch == "'" and not in_dq:
            in_sq = True
            cur.append(ch)
            i += 1
            continue
        if not in_dq:
            if raw_cmd[i : i + 2] in ("&&", "||"):
                seg = "".join(cur).strip()
                if seg:
                    segments.append(seg)
                cur = []
                i += 2
                continue
            if ch in (";", "\n"):
                seg = "".join(cur).strip()
                if seg:
                    segments.append(seg)
                cur = []
                i += 1
                continue
        cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        segments.append(tail)
    return segments


def _extract_script_flag(cmd: str, needle: str, flag_rx: re.Pattern[str]) -> str | None:
    """Return matched script CLI flag when a non-inspection shell command invokes a Python script with `needle`."""
    if needle not in cmd or _KAIZEN_META_RE.search(cmd):
        return None
    for seg in _split_shell_segments(cmd):
        if needle not in seg:
            continue
        if _INSPECT_CMD_PREFIX_RE.match(seg) or _PYTHON_C_SEGMENT_RE.match(seg):
            continue
        if re.search(r"\b(?:rg|grep|egrep|fgrep|git\s+grep)\b[^\n;|&]*" + re.escape(needle), seg):
            continue
        match = flag_rx.search(seg)
        if match is not None:
            return match.group(2)
    return None


def _extract_live_gpu_flag(cmd: str) -> str | None:
    """Return matched `--run-live-gpu` or `--verify-gpu` flag when a shell command invokes a script, else None."""
    if "--run-live-gpu" not in cmd and "--verify-gpu" not in cmd:
        return None
    return _extract_script_flag(cmd, "--run-live-gpu", _LIVE_GPU_SCRIPT_CMD_RE) or _extract_script_flag(
        cmd, "--verify-gpu", _LIVE_GPU_SCRIPT_CMD_RE
    )


def _extract_selftest_flag(cmd: str) -> str | None:
    """Return `--torch-selftest` when a shell command invokes a script with `--torch-selftest`, else None."""
    return _extract_script_flag(cmd, "--torch-selftest", _LIVE_GPU_SELFTEST_CMD_RE)


def _is_live_gpu_run_command(cmd: str) -> bool:
    """Return True when a shell command invokes a Python script with `--run-live-gpu` or `--verify-gpu`."""
    return _extract_live_gpu_flag(cmd) is not None


def _classify_ci_codeql_command(cmd: str) -> tuple[bool, bool, bool, bool]:
    """Return `(has_default_setup_ref, has_patch_off, has_rerun, has_git_rm_codeql)` for non-inspect segments."""
    if _KAIZEN_META_RE.search(cmd):
        return False, False, False, False
    has_ds = False
    has_patch_off = False
    has_rerun = False
    has_git_rm = False
    for seg in _split_shell_segments(cmd):
        if _INSPECT_CMD_PREFIX_RE.match(seg) or _PYTHON_C_SEGMENT_RE.match(seg):
            continue
        seg_ds = bool(_CODEQL_DEFAULT_SETUP_RE.search(seg))
        if seg_ds:
            has_ds = True
            if (
                re.search(r"\bgh\s+api\b", seg, re.IGNORECASE)
                and _CODEQL_PATCH_METHOD_RE.search(seg)
                and _CODEQL_NOT_CONFIGURED_RE.search(seg)
            ):
                has_patch_off = True
        if _CODEQL_RERUN_RE.search(seg):
            has_rerun = True
        if _CODEQL_GIT_RM_RE.search(seg):
            has_git_rm = True
    return has_ds, has_patch_off, has_rerun, has_git_rm


def _has_unsandboxed_shell_chain(cmd: str) -> bool:
    """Return True when an unsandboxed command chains commands via unquoted `&&`/`||`/`;`/newline or `$(...)`/backtick."""
    in_single = False
    in_double = False
    escaped = False
    n = len(cmd)
    i = 0
    while i < n:
        ch = cmd[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if in_single:
            if ch == "'":
                in_single = False
            i += 1
            continue
        if ch == "\\":
            escaped = True
            i += 1
            continue
        if in_double:
            if ch == '"':
                in_double = False
            elif ch == "`":
                return True
            elif ch == "$" and i + 1 < n and cmd[i + 1] == "(":
                return True
            i += 1
            continue
        if ch == "'":
            in_single = True
        elif ch == '"':
            in_double = True
        elif ch in ("\n", ";", "`"):
            return True
        elif ch == "&" and i + 1 < n and cmd[i + 1] == "&":
            return True
        elif ch == "|" and i + 1 < n and cmd[i + 1] == "|":
            return True
        elif ch == "$" and i + 1 < n and cmd[i + 1] == "(":
            return True
        i += 1
    return False


def _parse_optional_line_num(raw: Any) -> int | None:
    if type(raw) is int and raw >= 1:
        return raw
    if type(raw) is str and raw.strip().isdigit():
        val = int(raw.strip())
        return val if val >= 1 else None
    return None


_UNBOUNDED_BULK_SUFFIXES = (".py", ".cu", ".hpp", ".c", ".cpp", ".lean", ".tex", ".json", ".jsonl")
_UNBOUNDED_BULK_EXACT_NAMES = frozenset(
    {"EXPERIMENTATION_QUEUE.md", "AUDIT_LOG.md", "frontier_portals.md", "KAIZEN_CHANGELOG.md", "AGENTS.md"}
)
_UNBOUNDED_SAFE_EXACT_NAMES = frozenset({"Makefile", "plugin.json", "hooks.json", "README.md"})


def _is_worker_bulk_read_call(tc: dict[str, Any]) -> bool:
    """Return True when a worker `read_file` call grabs `>120` lines, unbounded source/ledger files, or `steps/*/output.txt`."""
    if tc.get("name") != "read_file":
        return False
    args = tc.get("args")
    if type(args) is not dict:
        return False
    raw_path = args.get("Path")
    clean_path = raw_path.strip().strip('"').strip("'") if type(raw_path) is str else ""
    if clean_path and (
        ("/steps/" in clean_path and clean_path.endswith("/output.txt"))
        or ("/tasks/" in clean_path and clean_path.endswith(".log"))
        or clean_path.endswith("/audit_check.py")
    ):
        return True
    s_line = _parse_optional_line_num(args.get("StartLine"))
    e_line = _parse_optional_line_num(args.get("EndLine"))
    if e_line is not None:
        return (e_line - (s_line or 1) + 1) > 120
    if not clean_path:
        return False
    basename = Path(clean_path).name
    if basename.startswith("BRIEF_") or "/profiles/" in clean_path or basename in _UNBOUNDED_SAFE_EXACT_NAMES:
        return False
    return (
        clean_path.endswith(_UNBOUNDED_BULK_SUFFIXES)
        or clean_path.endswith(("_REPORT.md", "_PLAN.md", "_MAP.md", "_RECEIPT.md"))
        or basename.startswith(("AUDIT-", "PORTALS_", "STAGE"))
        or basename in _UNBOUNDED_BULK_EXACT_NAMES
    )


def _collect_worker_transcript_telemetry(
    members: dict[str, dict[str, Any]],
    *,
    board_log: Path | None = None,
    brain_root: Path | None = None,
    prev_board_seq: int = 0,
    prev_event_epoch: int | None = None,
    cli_retry_out: list[dict[str, Any]] | None = None,
    wall_overrun_out: list[dict[str, Any]] | None = None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    str,
]:
    """Single-pass scan of in-window worker transcripts for K-04 GPU/teardown/CI/env churn & K-02 context overflows."""
    if not members:
        return [], [], [], [], [], [], ""
    eff_brain = _resolve_brain_root(board_log, brain_root)
    if eff_brain is None:
        return [], [], [], [], [], [], ""

    churn_items: list[dict[str, Any]] = []
    ci_items: list[dict[str, Any]] = []
    k02_overflow_items: list[dict[str, Any]] = []
    teardown_items: list[dict[str, Any]] = []
    live_gpu_fail_items: list[dict[str, Any]] = []
    env_mismatch_items: list[dict[str, Any]] = []
    max_ts = ""
    max_ep: int | None = None
    for name, info in sorted(members.items()):
        if name == "coordinator" or name.startswith("kaizen-"):
            continue
        is_killed = info.get("killed") is True or info.get("phase") == "KILLED"
        if is_killed:
            if prev_board_seq <= 0 and prev_event_epoch is None:
                continue
            wait_since = info.get("wait_since")
            if prev_board_seq > 0 and type(wait_since) is int and wait_since <= prev_board_seq:
                continue
        conv_id = info.get("conversation_id")
        if type(conv_id) is not str or not _SAFE_CONV_ID_RE.fullmatch(conv_id):
            continue
        w_log = eff_brain / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
        tail_evs = _read_transcript_tail_events(w_log, max_bytes=K04_WORKER_TELEMETRY_TAIL_BYTES)
        if not tail_evs:
            continue

        launches: list[tuple[str, Any, str]] = []
        selftest_launches: list[tuple[str, Any]] = []
        teardown_hits: list[tuple[str, Any, str]] = []
        gpu_fail_hits: list[tuple[str, Any, str]] = []
        env_fail_hits: list[tuple[str, Any, str]] = []
        cli_fail_hits: list[tuple[str, Any, list[str]]] = []
        wall_hits: list[tuple[str, Any, int, int]] = []
        has_sarif_conflict = False
        has_ds_ref = False
        has_patch_off = False
        has_rerun = False
        has_git_rm = False
        ci_last_ts = ""
        worker_peak_tok = 0
        worker_cp_count = 0
        worker_bulk_reads = 0
        k02_last_ts = ""
        seen_bg_sigs: set[tuple[str, str, str]] = set()

        for ev in tail_evs:
            ts_str = ev.get("created_at")
            if prev_event_epoch is not None and _has_tz_suffix(ts_str):
                ev_epoch = _parse_ts_epoch_seconds(ts_str)
                if ev_epoch is not None and ev_epoch <= prev_event_epoch:
                    continue
            etype = ev.get("type")
            ev_tok = _extract_context_tokens(ev)
            if ev_tok > worker_peak_tok:
                worker_peak_tok = ev_tok
            if ev_tok > K02_MAX_WORKER_CONTEXT_TOKENS and type(ts_str) is str and ts_str:
                k02_last_ts = ts_str
            if etype == "CHECKPOINT":
                worker_cp_count += 1
                if type(ts_str) is str and ts_str:
                    k02_last_ts = ts_str
                continue
            if etype in ("GENERIC", "SYSTEM_MESSAGE"):
                txt = ev.get("content") if type(ev.get("content")) is str else ""
                is_board_read = etype == "GENERIC" and '{"messages":[' in txt[:1200]
                is_wakeup_brief = (
                    etype == "SYSTEM_MESSAGE"
                    and ("You have just started." in txt[:600] or "[swarm] new board message #" in txt[:600])
                    and not _BG_TASK_SENDER_RE.search(txt)
                    and "Command exited with code" not in txt[:300]
                )
                if (
                    txt
                    and not _KAIZEN_META_RE.search(txt)
                    and "Showing lines " not in txt[:300]
                    and "Partial read " not in txt[:300]
                    and not is_board_read
                    and not is_wakeup_brief
                ):
                    if etype == "GENERIC" and _CODEQL_SARIF_CONFLICT_RE.search(txt):
                        has_sarif_conflict = True
                        if type(ts_str) is str and ts_str:
                            ci_last_ts = ts_str
                    is_manage_task_status = (
                        txt.startswith("Created At:")
                        and "\nTask: " in txt[:300]
                        and "\nLog output:" in txt[:450]
                    )
                    has_nonzero_rc_echo = bool(re.search(r"(?:^|\n)RC=[1-9]\d*\b", txt))
                    if not is_manage_task_status and ("Command exited with code 0" not in txt[:800] or has_nonzero_rc_echo):
                        m_bg = (
                            _BG_TASK_RUNNING_RE.search(txt)
                            or _BG_TASK_SENDER_RE.search(txt)
                            or _BG_TASK_FINISHED_RE.search(txt)
                        )
                        bg_tid = m_bg.group(1) if m_bg is not None else ""
                        exec_to_m = _EXEC_TIMEOUT_RE.search(txt)
                        if exec_to_m is not None:
                            cap_s = int(exec_to_m.group(1))
                            bg_key = (bg_tid, "wall", str(cap_s))
                            if not bg_tid or bg_key not in seen_bg_sigs:
                                if bg_tid:
                                    seen_bg_sigs.add(bg_key)
                                wall_hits.append((str(ts_str or ""), ev.get("step_index"), cap_s, cap_s))
                        teardown_m = _PROBE_TEARDOWN_ABORT_RE.search(txt)
                        if teardown_m is not None:
                            td_sig = teardown_m.group(0)
                            bg_key = (bg_tid, "teardown", td_sig.lower())
                            if not bg_tid or bg_key not in seen_bg_sigs:
                                if bg_tid:
                                    seen_bg_sigs.add(bg_key)
                                teardown_hits.append((str(ts_str or ""), ev.get("step_index"), td_sig))
                        gpu_fail_m = _PROBE_LIVE_GPU_FAIL_RE.search(txt)
                        if gpu_fail_m is not None:
                            gf_sig = gpu_fail_m.group(0)
                            bg_key = (bg_tid, "gpu_fail", gf_sig.lower())
                            if not bg_tid or bg_key not in seen_bg_sigs:
                                if bg_tid:
                                    seen_bg_sigs.add(bg_key)
                                gpu_fail_hits.append((str(ts_str or ""), ev.get("step_index"), gf_sig))
                        env_fail_m = _WORKER_ENV_MISMATCH_RE.search(txt)
                        if env_fail_m is not None:
                            env_sig = " ".join(env_fail_m.group(0).split())[:120]
                            bg_key = (bg_tid, "env", env_sig)
                            if not bg_tid or bg_key not in seen_bg_sigs:
                                if bg_tid:
                                    seen_bg_sigs.add(bg_key)
                                env_fail_hits.append((str(ts_str or ""), ev.get("step_index"), env_sig))
                        is_audit_check_json = '"safety_scan":' in txt and ('"path_findings":' in txt or '"leak_findings":' in txt)
                        if (
                            cli_retry_out is not None
                            and not is_audit_check_json
                            and (etype == "SYSTEM_MESSAGE" or "Command exited with code " in txt[:800])
                        ):
                            w_cli = _CLI_TIMEOUT_RETRY_RE.findall(txt)
                            if w_cli:
                                cli_codes = sorted(set(w_cli))
                                bg_key = (bg_tid, "cli", ",".join(cli_codes))
                                if not bg_tid or bg_key not in seen_bg_sigs:
                                    if bg_tid:
                                        seen_bg_sigs.add(bg_key)
                                    cli_fail_hits.append(
                                        (str(ts_str or ""), ev.get("step_index"), cli_codes)
                                    )
                continue
            if etype != "PLANNER_RESPONSE":
                continue
            tcalls = ev.get("tool_calls")
            if type(tcalls) is not list:
                continue
            launched_here = False
            selftest_here = False
            for tc in tcalls:
                if type(tc) is not dict:
                    continue
                if _is_worker_bulk_read_call(tc):
                    worker_bulk_reads += 1
                if tc.get("name") == "run_command" and type(tc.get("args")) is dict:
                    cmd_str = tc["args"].get("CommandLine")
                    if type(cmd_str) is not str:
                        continue
                    if (
                        tc["args"].get("BypassSandbox") is True
                        and _has_unsandboxed_shell_chain(cmd_str)
                        and not _KAIZEN_META_RE.search(cmd_str)
                    ):
                        env_sig = f"unsandboxed_shell_chain: {' '.join(cmd_str.split())[:90]}"
                        env_fail_hits.append((str(ts_str or ""), ev.get("step_index"), env_sig))
                    gpu_flag = _extract_live_gpu_flag(cmd_str)
                    if not launched_here and gpu_flag is not None:
                        launches.append((str(ts_str or ""), ev.get("step_index"), gpu_flag))
                        launched_here = True
                    if not selftest_here and _extract_selftest_flag(cmd_str) is not None:
                        selftest_launches.append((str(ts_str or ""), ev.get("step_index")))
                        selftest_here = True
                    ds_f, patch_f, rerun_f, rm_f = _classify_ci_codeql_command(cmd_str)
                    if ds_f or patch_f or rerun_f or rm_f:
                        has_ds_ref = has_ds_ref or ds_f
                        has_patch_off = has_patch_off or patch_f
                        has_rerun = has_rerun or rerun_f
                        has_git_rm = has_git_rm or rm_f
                        if type(ts_str) is str and ts_str:
                            ci_last_ts = ts_str

        gpu_churn_hit = len(launches) > K04_MAX_LIVE_GPU_RUNS
        selftest_churn_hit = len(selftest_launches) > K04_MAX_SELFTEST_RUNS
        if gpu_churn_hit or selftest_churn_hit:
            sig_parts: list[str] = []
            if gpu_churn_hit:
                flag_counts: dict[str, int] = {}
                for _, _, flg in launches:
                    flag_counts[flg] = flag_counts.get(flg, 0) + 1
                if len(flag_counts) == 1:
                    sig_parts.append(f"{next(iter(flag_counts))} x{len(launches)}")
                else:
                    parts = ", ".join(f"{flg} x{cnt}" for flg, cnt in sorted(flag_counts.items()))
                    sig_parts.append(f"live-gpu({parts}) x{len(launches)}")
            if selftest_churn_hit:
                sig_parts.append(f"--torch-selftest x{len(selftest_launches)}")
            sig_str = "; ".join(sig_parts)
            span_src = launches if gpu_churn_hit else selftest_launches
            churn_items.append(
                {
                    "source": "worker_transcript",
                    "agent": name,
                    "launch_count": len(launches) if gpu_churn_hit else len(selftest_launches),
                    "selftest_count": len(selftest_launches),
                    "signal": sig_str,
                    "first_created_at": span_src[0][0],
                    "last_created_at": span_src[-1][0],
                    "killed": is_killed,
                }
            )
            if is_killed:
                last_ts = span_src[-1][0]
                last_ep = _parse_ts_epoch_seconds(last_ts) if _has_tz_suffix(last_ts) else None
                if last_ep is not None and (max_ep is None or last_ep > max_ep):
                    max_ep = last_ep
                    max_ts = last_ts

        for td_ts, td_step, td_sig in teardown_hits:
            teardown_items.append(
                {
                    "source": "worker_transcript",
                    "agent": name,
                    "step_index": td_step,
                    "signal": td_sig,
                    "created_at": td_ts,
                    "killed": is_killed,
                }
            )
            if is_killed and td_ts:
                td_ep = _parse_ts_epoch_seconds(td_ts) if _has_tz_suffix(td_ts) else None
                if td_ep is not None and (max_ep is None or td_ep > max_ep):
                    max_ep = td_ep
                    max_ts = td_ts

        for gf_ts, gf_step, gf_sig in gpu_fail_hits:
            live_gpu_fail_items.append(
                {
                    "source": "worker_transcript",
                    "agent": name,
                    "step_index": gf_step,
                    "signal": gf_sig,
                    "created_at": gf_ts,
                    "killed": is_killed,
                }
            )
            if is_killed and gf_ts:
                gf_ep = _parse_ts_epoch_seconds(gf_ts) if _has_tz_suffix(gf_ts) else None
                if gf_ep is not None and (max_ep is None or gf_ep > max_ep):
                    max_ep = gf_ep
                    max_ts = gf_ts

        for ef_ts, ef_step, ef_sig in env_fail_hits:
            env_mismatch_items.append(
                {
                    "source": "worker_transcript",
                    "agent": name,
                    "step_index": ef_step,
                    "signal": ef_sig,
                    "created_at": ef_ts,
                    "killed": is_killed,
                }
            )
            if is_killed and ef_ts:
                ef_ep = _parse_ts_epoch_seconds(ef_ts) if _has_tz_suffix(ef_ts) else None
                if ef_ep is not None and (max_ep is None or ef_ep > max_ep):
                    max_ep = ef_ep
                    max_ts = ef_ts

        if wall_overrun_out is not None:
            for w_ts, w_step, w_sec, w_bud in wall_hits:
                wall_overrun_out.append(
                    {
                        "source": "worker_transcript",
                        "agent": name,
                        "step_index": w_step,
                        "seconds": w_sec,
                        "budget_seconds": w_bud,
                        "created_at": w_ts,
                        "killed": is_killed,
                    }
                )
                if is_killed and w_ts:
                    w_ep = _parse_ts_epoch_seconds(w_ts) if _has_tz_suffix(w_ts) else None
                    if w_ep is not None and (max_ep is None or w_ep > max_ep):
                        max_ep = w_ep
                        max_ts = w_ts

        if cli_retry_out is not None:
            for cf_ts, cf_step, cf_codes in cli_fail_hits:
                cli_retry_out.append(
                    {
                        "source": "worker_transcript",
                        "agent": name,
                        "step_index": cf_step,
                        "codes": cf_codes,
                        "count": len(cf_codes),
                        "created_at": cf_ts,
                        "killed": is_killed,
                    }
                )
                if is_killed and cf_ts:
                    cf_ep = _parse_ts_epoch_seconds(cf_ts) if _has_tz_suffix(cf_ts) else None
                    if cf_ep is not None and (max_ep is None or cf_ep > max_ep):
                        max_ep = cf_ep
                        max_ts = cf_ts

        is_ci_collision = has_sarif_conflict or (
            has_ds_ref and (has_git_rm or (has_patch_off and has_rerun))
        )
        if is_ci_collision:
            ci_items.append(
                {
                    "source": "worker_transcript",
                    "agent": name,
                    "signal": "codeql_default_setup_collision",
                    "sarif_conflict": has_sarif_conflict,
                    "patch_off_rerun": has_patch_off and has_rerun,
                    "git_rm_codeql": has_git_rm,
                    "last_created_at": ci_last_ts,
                    "killed": is_killed,
                }
            )
            if is_killed and ci_last_ts:
                ci_ep = _parse_ts_epoch_seconds(ci_last_ts) if _has_tz_suffix(ci_last_ts) else None
                if ci_ep is not None and (max_ep is None or ci_ep > max_ep):
                    max_ep = ci_ep
                    max_ts = ci_last_ts

        if worker_cp_count > 0 or worker_peak_tok > K02_MAX_WORKER_CONTEXT_TOKENS:
            if not k02_last_ts:
                for rev_ev in reversed(tail_evs):
                    rev_ts = rev_ev.get("created_at")
                    if type(rev_ts) is str and rev_ts:
                        k02_last_ts = rev_ts
                        break
            k02_overflow_items.append(
                {
                    "source": "worker_transcript",
                    "agent": name,
                    "peak_tokens": worker_peak_tok,
                    "compaction_checkpoints": worker_cp_count,
                    "bulk_read_count": worker_bulk_reads,
                    "last_created_at": k02_last_ts,
                    "killed": is_killed,
                }
            )
            if is_killed and k02_last_ts:
                k02_ep = _parse_ts_epoch_seconds(k02_last_ts) if _has_tz_suffix(k02_last_ts) else None
                if k02_ep is not None and (max_ep is None or k02_ep > max_ep):
                    max_ep = k02_ep
                    max_ts = k02_last_ts

    return churn_items, ci_items, k02_overflow_items, teardown_items, live_gpu_fail_items, env_mismatch_items, max_ts


def _collect_worker_k04_churn(
    members: dict[str, dict[str, Any]],
    *,
    board_log: Path | None = None,
    brain_root: Path | None = None,
    prev_board_seq: int = 0,
    prev_event_epoch: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Single-pass scan of in-window worker transcripts for K-04 GPU rerun churn and CodeQL default-setup collisions."""
    churn_items, ci_items, _, _, _, _, max_ts = _collect_worker_transcript_telemetry(
        members,
        board_log=board_log,
        brain_root=brain_root,
        prev_board_seq=prev_board_seq,
        prev_event_epoch=prev_event_epoch,
    )
    return churn_items, ci_items, max_ts


def _collect_worker_probe_churn(
    members: dict[str, dict[str, Any]],
    *,
    board_log: Path | None = None,
    brain_root: Path | None = None,
    prev_board_seq: int = 0,
    prev_event_epoch: int | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Detect workers launching `--run-live-gpu` more than `K04_MAX_LIVE_GPU_RUNS` times in-window."""
    churn_items, _, max_ts = _collect_worker_k04_churn(
        members,
        board_log=board_log,
        brain_root=brain_root,
        prev_board_seq=prev_board_seq,
        prev_event_epoch=prev_event_epoch,
    )
    return churn_items, max_ts


def _classify_temp_residues(
    residues: list[dict[str, Any]],
    members: dict[str, dict[str, Any]],
    *,
    pid_alive_fn: Any = None,
    proc_refs_fn: Any = None,
    temp_roots: tuple[Path, ...] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split detected temp snapshots/mutators into orphaned residues vs active worker/process paths."""
    alive_check = _is_pid_alive if pid_alive_fn is None else pid_alive_fn
    has_non_mut = any(item.get("kind") != "shm_mut_temp" for item in residues)
    live_proc_refs: list[tuple[int, tuple[str, ...]]] = []
    if has_non_mut:
        if proc_refs_fn is not None:
            live_proc_refs = list(proc_refs_fn(temp_roots))
        elif temp_roots:
            live_proc_refs = _collect_live_temp_proc_refs(temp_roots)

    orphaned: list[dict[str, Any]] = []
    active: list[dict[str, Any]] = []
    for item in residues:
        if item.get("kind") == "shm_mut_temp" and type(item.get("pid")) is int:
            if alive_check(item["pid"]):
                active_item = dict(item)
                active_item["active_owners"] = [f"pid:{item['pid']}"]
                active.append(active_item)
            else:
                orphaned.append(item)
            continue
        owners = _match_active_snapshot_owners(item["name"], members)
        proc_owners = _match_live_proc_owners(str(item["path"]), live_proc_refs)
        combined = list(dict.fromkeys([*owners, *proc_owners]))
        if combined:
            active_item = dict(item)
            active_item["active_owners"] = combined
            active.append(active_item)
        else:
            orphaned.append(item)
    return orphaned, active


def _scan_temp_residue(shm_dir: Path | None, snap_cache_dir: Path | None) -> list[dict[str, Any]]:
    residues: list[dict[str, Any]] = []
    if shm_dir is not None and shm_dir.exists():
        try:
            st_shm = os.lstat(shm_dir)
            if stat.S_ISDIR(st_shm.st_mode) and not stat.S_ISLNK(st_shm.st_mode):
                with os.scandir(shm_dir) as it:
                    for entry in sorted(it, key=lambda e: e.name):
                        mut_match = _MUT_TEMP_DIR_RE.match(entry.name)
                        if not (entry.name.startswith("cr_") or mut_match is not None):
                            continue
                        st = os.lstat(entry.path)
                        is_dir = stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode)
                        byte_sz = _dir_regular_bytes_nofollow(Path(entry.path)) if is_dir else (
                            int(st.st_size) if stat.S_ISREG(st.st_mode) else 0
                        )
                        rec: dict[str, Any] = {
                            "kind": "shm_mut_temp" if mut_match is not None else "shm_snapshot",
                            "path": entry.path,
                            "name": entry.name,
                            "is_dir": is_dir,
                            "bytes": byte_sz,
                            "mtime": int(st.st_mtime),
                        }
                        if mut_match is not None:
                            rec["pid"] = int(mut_match.group(1))
                        residues.append(rec)
        except OSError:
            pass

    if snap_cache_dir is not None and snap_cache_dir.exists():
        try:
            st_snap = os.lstat(snap_cache_dir)
            if stat.S_ISDIR(st_snap.st_mode) and not stat.S_ISLNK(st_snap.st_mode):
                with os.scandir(snap_cache_dir) as it:
                    for entry in sorted(it, key=lambda e: e.name):
                        st = os.lstat(entry.path)
                        is_dir = stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode)
                        byte_sz = _dir_regular_bytes_nofollow(Path(entry.path)) if is_dir else (
                            int(st.st_size) if stat.S_ISREG(st.st_mode) else 0
                        )
                        residues.append(
                            {
                                "kind": "snap_cache",
                                "path": entry.path,
                                "name": entry.name,
                                "is_dir": is_dir,
                                "bytes": byte_sz,
                                "mtime": int(st.st_mtime),
                            }
                        )
        except OSError:
            pass
    return residues


def run_scan(
    *,
    watermark_file: Path | None = None,
    board_log: Path | None = None,
    members_file: Path | None = None,
    transcript: Path | None = None,
    audit_dir: Path | None = None,
    audit_glob: str | None = None,
    shm_dir: Path | None = None,
    snap_cache_dir: Path | None = None,
    agents_md: Path | None = None,
    skip_temp_scan: bool = False,
    max_window: int = DEFAULT_MAX_WINDOW,
    advance: bool = False,
    pid_alive_fn: Any = None,
    proc_refs_fn: Any = None,
    runaway_procs_fn: Any = None,
    worker_anomalies_fn: Any = None,
    tmpfs_probe_fn: Any = None,
    brain_root: Path | None = None,
) -> dict[str, Any]:
    """Execute one cursor-watermarked Kaizen scan over `[watermark+1 .. head]`."""
    _require(type(max_window) is int and max_window >= 0, "INVALID_MAX_WINDOW", "max_window must be non-negative int")
    prev_wm = _load_watermark(watermark_file)
    eff_audit_glob = _validate_audit_glob(
        audit_glob if audit_glob is not None else (prev_wm.get("audit_glob") or "AUDIT-*.md")
    )

    agents_md_bytes: int | None = None
    agents_md_headroom: int | None = None
    if agents_md is not None:
        agents_raw = _open_regular_nofollow_bytes(agents_md, max_bytes=MAX_AUDIT_FILE_BYTES, label="agents_md")
        agents_md_bytes = len(agents_raw)
        agents_md_headroom = AGENTS_MD_MAX_BYTES - agents_md_bytes

    board_events, head_seq, board_total_lines, scan_start_seq, members = _scan_board_window(
        board_log, members_file, prev_wm["board_seq"], max_window, prev_lines=prev_wm["board_lines"]
    )
    transcript_events, head_t_line, head_step, scan_start_t_line, rotated = _scan_transcript_window(
        transcript, prev_wm["transcript_line"], prev_wm["transcript_step_index"], max_window
    )
    new_audits, updated_audit_map = _scan_audit_dir_incremental(
        audit_dir, prev_wm["audit_files"], audit_glob=eff_audit_glob
    )

    eff_shm = None if skip_temp_scan else (shm_dir if shm_dir is not None else _default_shm_dir())
    eff_snap = None if skip_temp_scan else (snap_cache_dir if snap_cache_dir is not None else _default_snap_cache_dir())
    raw_temp_residues = _scan_temp_residue(eff_shm, eff_snap)
    temp_roots = tuple(p for p in (eff_shm, eff_snap) if p is not None)
    temp_residues, active_temp_snapshots = _classify_temp_residues(
        raw_temp_residues,
        members,
        pid_alive_fn=pid_alive_fn,
        proc_refs_fn=proc_refs_fn,
        temp_roots=temp_roots,
    )
    if skip_temp_scan:
        runaway_procs: list[dict[str, Any]] = []
        tmpfs_status: dict[str, Any] = {
            "path": "/tmp",
            "is_tmpfs": False,
            "total_bytes": 0,
            "used_bytes": 0,
            "avail_bytes": 0,
            "used_pct": 0.0,
            "pressure_level": "OK",
        }
    else:
        runaway_procs = list(runaway_procs_fn()) if runaway_procs_fn is not None else _collect_runaway_worker_procs()
        tmpfs_status = dict(tmpfs_probe_fn()) if tmpfs_probe_fn is not None else _probe_tmpfs_pressure()
    tmpfs_level = str(tmpfs_status.get("pressure_level", "OK"))
    tmpfs_high = tmpfs_level == "HIGH"
    tmpfs_med = tmpfs_level == "MED"

    # K-01: Inline Coordinator Bloat (CS-29: > 4096 bytes OR > 40 lines inline OR traceback/inline-python loops / AGENTS.md headroom)
    k01_tool_events = 0
    k01_violations: list[dict[str, Any]] = []
    k01_oversize_posts: list[dict[str, Any]] = []
    k01_max_bytes = 0
    k01_max_lines = 0
    k01_violation_bytes = 0
    k01_traceback_count = 0
    k01_inline_script_count = 0

    # K-02: Idle / Post-Done Worker Context Bloat (CS-26: > 150K tokens or unretired [done])
    k02_max_tokens = 0
    k02_high_token_steps: list[dict[str, Any]] = []
    k02_unretired_done: list[dict[str, Any]] = []
    k02_worker_token_mentions: list[dict[str, Any]] = []
    k02_quota_warnings = 0
    k02_quota_exhausted: list[dict[str, Any]] = []
    k02_compaction_checkpoints = 0

    # K-03, K-04, K-05 & K-06 trackers
    k03_brief_leaks: list[dict[str, Any]] = []
    k04_slow_mutates: list[dict[str, Any]] = []
    k04_cli_timeout_retries: list[dict[str, Any]] = []
    k04_probe_churn: list[dict[str, Any]] = []
    k04_probe_wall_overruns: list[dict[str, Any]] = []
    k04_probe_teardown_aborts: list[dict[str, Any]] = []
    k04_live_gpu_failures: list[dict[str, Any]] = []
    k04_ci_config_churn: list[dict[str, Any]] = []
    k04_env_mismatches: list[dict[str, Any]] = []
    k05_misses: list[dict[str, Any]] = []
    k06_stalls: list[dict[str, Any]] = []
    k06_wait_gaps: list[dict[str, Any]] = []
    k06_quota_stalls: list[dict[str, Any]] = []
    k06_oom_crashes: list[dict[str, Any]] = []
    wait_window_durations: list[int] = []
    wait_intervals: list[tuple[int, int]] = []

    last_event_ts = prev_wm["last_event_timestamp"]
    max_utc_epoch: int | None = (
        _parse_ts_epoch_seconds(last_event_ts) if _has_tz_suffix(last_event_ts) else None
    )
    prev_event_epoch: int | None = max_utc_epoch
    prev_t_epoch: int | None = None
    prev_was_swarm_wait = False
    prev_was_parked_reply = False

    for lineno, ev in transcript_events:
        if ev.get("type") == "CHECKPOINT":
            k02_compaction_checkpoints += 1
        ts_str = ev.get("created_at")
        if type(ts_str) is str and ts_str > last_event_ts:
            last_event_ts = ts_str
        content_txt = ev.get("content") if type(ev.get("content")) is str else ""
        epoch = _parse_ts_epoch_seconds(ts_str)
        if epoch is not None and _has_tz_suffix(ts_str):
            if max_utc_epoch is None or epoch > max_utc_epoch:
                max_utc_epoch = epoch
        is_monotonic = epoch is None or prev_t_epoch is None or epoch >= prev_t_epoch
        if epoch is not None:
            if prev_t_epoch is None:
                prev_t_epoch = epoch
                prev_was_swarm_wait = False
                prev_was_parked_reply = False
            elif epoch >= prev_t_epoch:
                deliberate_parked_reply = (
                    prev_was_parked_reply
                    and ev.get("type") in ("SYSTEM_MESSAGE", "USER_INPUT")
                    and not _OOM_CRASH_RE.search(content_txt)
                    and not _QUOTA_EXHAUSTED_RE.search(content_txt)
                )
                is_deliberate_wait = prev_was_swarm_wait or deliberate_parked_reply
                if is_deliberate_wait and epoch > prev_t_epoch:
                    wait_intervals.append((prev_t_epoch, epoch))
                if epoch - prev_t_epoch > K06_STALL_SECONDS:
                    gap_s = epoch - prev_t_epoch
                    if is_deliberate_wait:
                        wait_window_durations.append(gap_s)
                        k06_wait_gaps.append({"source": "transcript", "line": lineno, "gap_seconds": gap_s})
                    else:
                        k06_stalls.append({"source": "transcript", "line": lineno, "gap_seconds": gap_s})
                prev_t_epoch = epoch
                prev_was_swarm_wait = False
                prev_was_parked_reply = False

        if (
            is_monotonic
            and ev.get("type") == "PLANNER_RESPONSE"
            and bool(content_txt.strip())
            and not ev.get("tool_calls")
        ):
            prev_was_parked_reply = True

        is_tool, payload = _extract_tool_payload(ev)
        if is_tool:
            k01_tool_events += 1
            p_bytes = len(payload.encode("utf-8"))
            p_lines = _count_lines(payload)
            k01_max_bytes = max(k01_max_bytes, p_bytes)
            k01_max_lines = max(k01_max_lines, p_lines)
            if p_bytes > K01_MAX_INLINE_BYTES or p_lines > K01_MAX_INLINE_LINES:
                k01_violation_bytes += p_bytes
                k01_violations.append(
                    {
                        "line": lineno,
                        "step_index": ev.get("step_index"),
                        "bytes": p_bytes,
                        "lines": p_lines,
                    }
                )
            if is_monotonic and _SWARM_WAIT_RECEIPT_RE.search(payload):
                prev_was_swarm_wait = True
            if _INLINE_TRACEBACK_RE.search(payload) and not _KAIZEN_META_RE.search(payload):
                k01_traceback_count += 1
            if _SOP20_INLINE_SCRIPT_RE.search(payload) and not _KAIZEN_META_RE.search(payload):
                k01_inline_script_count += 1
            if _OOM_CRASH_RE.search(payload) and not _KAIZEN_META_RE.search(payload):
                k06_oom_crashes.append({"source": "transcript", "line": lineno, "kind": "oom_or_reboot_signal"})
            if _MUTATE_HINT_RE.search(payload) and not _MUTATE_NEGATED_RE.search(payload) and not _KAIZEN_META_RE.search(payload):
                dur = _extract_mutate_duration_seconds(payload)
                if dur > K04_MAX_MUTATE_SECONDS:
                    k04_slow_mutates.append({"source": "transcript", "line": lineno, "seconds": dur})

        tool_calls = ev.get("tool_calls")
        if type(tool_calls) is list:
            for tc in tool_calls:
                if type(tc) is dict and tc.get("name") == "run_command" and type(tc.get("args")) is dict:
                    cmd_str = tc["args"].get("CommandLine")
                    if type(cmd_str) is str and _PYTHON_INLINE_CMD_RE.search(cmd_str) and not _KAIZEN_META_RE.search(cmd_str):
                        k01_inline_script_count += 1
                    if (
                        type(cmd_str) is str
                        and tc["args"].get("BypassSandbox") is True
                        and _has_unsandboxed_shell_chain(cmd_str)
                        and not _KAIZEN_META_RE.search(cmd_str)
                    ):
                        k04_env_mismatches.append(
                            {
                                "source": "transcript",
                                "line": lineno,
                                "step_index": ev.get("step_index"),
                                "signal": f"unsandboxed_shell_chain: {' '.join(cmd_str.split())[:90]}",
                            }
                        )

        toks = _extract_context_tokens(ev)
        if toks > k02_max_tokens:
            k02_max_tokens = toks
        if toks > K02_MAX_CONTEXT_TOKENS:
            k02_high_token_steps.append(
                {
                    "line": lineno,
                    "step_index": ev.get("step_index"),
                    "tokens": toks,
                    "role": ev.get("source") or ev.get("type") or "session",
                }
            )

        content_txt = ev.get("content") if type(ev.get("content")) is str else ""
        if content_txt:
            if _QUOTA_WARN_RE.search(content_txt):
                k02_quota_warnings += 1
            if (
                ev.get("type") == "SYSTEM_MESSAGE"
                and not _KAIZEN_META_RE.search(content_txt)
                and _QUOTA_EXHAUSTED_RE.search(content_txt)
            ):
                w_match = _WORKER_ERR_NAME_RE.search(content_txt)
                q_rec = {
                    "source": "transcript",
                    "line": lineno,
                    "step_index": ev.get("step_index"),
                    "worker": w_match.group(1) if w_match else "",
                }
                k02_quota_exhausted.append(q_rec)
                k06_quota_stalls.append(q_rec)
            if (
                not is_tool
                and not _KAIZEN_META_RE.search(content_txt)
                and _SOP20_INLINE_SCRIPT_RE.search(content_txt)
            ):
                k01_inline_script_count += 1
            if (
                not is_tool
                and not _KAIZEN_META_RE.search(content_txt)
                and _OOM_CRASH_RE.search(content_txt)
            ):
                k06_oom_crashes.append({"source": "transcript", "line": lineno, "kind": "oom_or_reboot_signal"})
            if not _KAIZEN_META_RE.search(content_txt) and _K05_DEFECT_RE.search(content_txt):
                k05_misses.append({"source": "transcript", "line": lineno, "kind": "explicit_defect_signal"})

    # Inspect new board events
    done_by_agent: dict[str, int] = {}
    killed_on_board: set[str] = set()
    mutate_start_by_agent: dict[str, int] = {}
    prev_b_epoch: int | None = None
    prev_b_was_brief = False
    board_to_utc_shift = _infer_board_to_utc_shift(board_events, transcript_events)
    merged_wait_intervals = _merge_intervals(wait_intervals)

    for ev in board_events:
        seq = ev["_seq"]
        agent = str(ev.get("agent", ""))
        text = str(ev.get("text", ""))
        ts_raw = ev.get("time")
        if type(ts_raw) is str and ts_raw > last_event_ts:
            last_event_ts = ts_raw
        raw_epoch = _parse_ts_epoch_seconds(ts_raw)
        epoch = None if raw_epoch is None else raw_epoch + (board_to_utc_shift if not _has_tz_suffix(ts_raw) else 0)
        if epoch is not None:
            if max_utc_epoch is None or epoch > max_utc_epoch:
                max_utc_epoch = epoch
            if prev_b_epoch is None:
                prev_b_epoch = epoch
            elif epoch >= prev_b_epoch:
                if epoch - prev_b_epoch > K06_STALL_SECONDS:
                    gap_s = epoch - prev_b_epoch
                    covered_wait_s = _interval_overlap_seconds(prev_b_epoch, epoch, merged_wait_intervals)
                    uncovered_s = gap_s - covered_wait_s
                    matched_interval_wait = covered_wait_s > 0 and uncovered_s <= K06_STALL_SECONDS
                    matched_legacy_wait = prev_b_was_brief and any(
                        w_dur - 60 <= gap_s <= w_dur + 300 for w_dur in wait_window_durations
                    )
                    if matched_interval_wait:
                        k06_wait_gaps.append(
                            {
                                "source": "board",
                                "seq": seq,
                                "gap_seconds": gap_s,
                                "covered_wait_seconds": covered_wait_s,
                            }
                        )
                    elif matched_legacy_wait:
                        k06_wait_gaps.append({"source": "board", "seq": seq, "gap_seconds": gap_s})
                    else:
                        k06_stalls.append(
                            {
                                "source": "board",
                                "seq": seq,
                                "gap_seconds": gap_s,
                                "uncovered_seconds": uncovered_s,
                            }
                        )
                prev_b_epoch = epoch

        if _KILL_HINT_RE.search(text) and "@" in text:
            for m_name in re.findall(r"@([a-z0-9][a-z0-9_-]*)", text):
                killed_on_board.add(m_name)

        if agent and agent != "coordinator" and _DONE_TAG_RE.search(text):
            done_by_agent[agent] = seq

        # Check explicit >150K context token disclosures in board messages/events
        is_kaizen_or_carto = agent.startswith(("kaizen-", "cartographer-")) or bool(_KAIZEN_META_RE.search(text))
        is_brief_msg = (ev.get("kind") == "brief") or (agent == "coordinator" and "Load `" in text)
        post_bytes = len(text.encode("utf-8"))
        if (
            agent
            and agent != "coordinator"
            and not is_kaizen_or_carto
            and not is_brief_msg
            and post_bytes > K01_MAX_BOARD_POST_BYTES
        ):
            k01_oversize_posts.append({"seq": seq, "agent": agent, "bytes": post_bytes})
        ev_toks = _extract_context_tokens(ev)
        if ev_toks > K02_MAX_CONTEXT_TOKENS:
            k02_worker_token_mentions.append({"seq": seq, "agent": agent, "tokens": ev_toks})
        if not is_kaizen_or_carto and not is_brief_msg:
            for tm in _TOKEN_MENTION_RE.finditer(text):
                if _is_non_context_token_mention(text, tm.start(), tm.end()):
                    continue
                if tm.group(1):
                    val = int(tm.group(1).replace(",", "").replace("_", ""))
                else:
                    val = int(tm.group(2)) * 1000
                if val > K02_MAX_CONTEXT_TOKENS:
                    k02_worker_token_mentions.append({"seq": seq, "agent": agent, "tokens": val})
        if not is_kaizen_or_carto and not is_brief_msg:
            churn_m = _PROBE_CHURN_RE.search(text)
            if churn_m is not None:
                k04_probe_churn.append(
                    {
                        "source": "board",
                        "seq": seq,
                        "agent": agent,
                        "signal": churn_m.group(0),
                    }
                )
            wall_over = _extract_probe_wall_overrun(text)
            if wall_over is not None:
                k04_probe_wall_overruns.append(
                    {
                        "source": "board",
                        "seq": seq,
                        "agent": agent,
                        "seconds": wall_over[0],
                        "budget_seconds": wall_over[1],
                    }
                )
            teardown_m = _PROBE_TEARDOWN_ABORT_RE.search(text)
            if teardown_m is not None:
                k04_probe_teardown_aborts.append(
                    {
                        "source": "board",
                        "seq": seq,
                        "agent": agent,
                        "signal": teardown_m.group(0),
                    }
                )
            if "[blocker]" in text.lower():
                b_cli = _CLI_TIMEOUT_RETRY_RE.findall(text)
                if b_cli:
                    k04_cli_timeout_retries.append(
                        {
                            "source": "board",
                            "seq": seq,
                            "agent": agent,
                            "codes": sorted(set(b_cli)),
                            "count": len(b_cli),
                        }
                    )
                b_gpuf = _PROBE_LIVE_GPU_FAIL_RE.search(text)
                if b_gpuf is not None:
                    k04_live_gpu_failures.append(
                        {
                            "source": "board",
                            "seq": seq,
                            "agent": agent,
                            "signal": b_gpuf.group(0),
                        }
                    )
        if not is_kaizen_or_carto and _has_brief_leak(text, is_brief_msg=is_brief_msg):
            k03_brief_leaks.append({"source": "board", "seq": seq, "agent": agent})
        if not is_kaizen_or_carto and _OOM_CRASH_RE.search(text):
            k06_oom_crashes.append({"source": "board", "seq": seq, "agent": agent, "kind": "oom_or_reboot_signal"})
        if not is_kaizen_or_carto and not is_brief_msg and _DEADLOCK_UNSTICK_RE.search(text):
            k06_stalls.append({"source": "board_unstick", "seq": seq, "agent": agent, "kind": "deadlock_unstick"})
        if not is_kaizen_or_carto and _MUTATE_HINT_RE.search(text) and not _MUTATE_NEGATED_RE.search(text):
            dur = _extract_mutate_duration_seconds(text)
            if dur > K04_MAX_MUTATE_SECONDS:
                k04_slow_mutates.append({"source": "board", "seq": seq, "agent": agent, "seconds": dur})
            if epoch is not None:
                if agent == "coordinator":
                    if _MUTATE_DISPATCH_RE.search(text) and not _MULTI_PHASE_BRIEF_RE.search(text):
                        for target_w in re.findall(r"@([a-z0-9][a-z0-9_-]*)", text):
                            if target_w != "coordinator" and not target_w.startswith(("cartographer-", "kaizen-")):
                                mutate_start_by_agent[target_w] = epoch
                elif agent in mutate_start_by_agent:
                    start_ep = mutate_start_by_agent.pop(agent)
                    elapsed = epoch - start_ep
                    if elapsed > K04_MAX_MUTATE_SECONDS:
                        k04_slow_mutates.append(
                            {"source": "board_elapsed", "seq": seq, "agent": agent, "seconds": elapsed}
                        )

        if not _KAIZEN_META_RE.search(text):
            if _K05_DEFECT_RE.search(text):
                k05_misses.append({"source": "board", "seq": seq, "agent": agent, "kind": "explicit_defect_signal"})
            elif (
                _K05_PORTAL_INGEST_RE.search(text)
                and not _K05_INTERPOSE_MARK_RE.search(text)
                and not _NON_INGEST_BRIEF_RE.search(text)
            ):
                k05_misses.append({"source": "board", "seq": seq, "agent": agent, "kind": "portal_missing_interpose"})

        prev_b_was_brief = is_brief_msg

    for agent, done_seq in sorted(done_by_agent.items()):
        m_info = members.get(agent)
        if m_info is not None:
            is_killed = bool(m_info.get("killed") is True or m_info.get("phase") == "KILLED")
            if not is_killed and agent not in killed_on_board:
                k02_unretired_done.append({"agent": agent, "done_seq": done_seq, "phase": m_info.get("phase", "ACTIVE")})
        elif agent not in killed_on_board:
            # Explicit unretired marker check when no members.json or no retirement event followed
            k02_unretired_done.append({"agent": agent, "done_seq": done_seq, "phase": "UNRETIRED_IN_WINDOW"})

    # K-03 & K-04 & K-05 across newly scanned AUDIT-*.md reports
    k03_tracks_by_pattern: dict[str, set[str]] = {name: set() for name, _ in _K03_PATTERNS}
    k03_files_by_pattern: dict[str, list[str]] = {name: [] for name, _ in _K03_PATTERNS}
    rounds_by_track: dict[str, set[str]] = defaultdict(set)
    new_tracks: set[str] = set()

    for doc in new_audits:
        fname = doc["name"]
        txt = doc["text"]
        track_id = _normalize_track_id(fname)
        new_tracks.add(track_id)
        rounds_by_track[track_id].add(_extract_audit_round_tag(fname))

        if not _is_clean_zero_finding_audit(txt):
            k03_txt = _strip_closed_audit_table_rows(txt)
            for pat_name, rx in _K03_PATTERNS:
                if rx.search(k03_txt):
                    k03_tracks_by_pattern[pat_name].add(track_id)
                    k03_files_by_pattern[pat_name].append(fname)

        if _MUTATE_HINT_RE.search(txt):
            dur = _extract_mutate_duration_seconds(txt)
            if dur > K04_MAX_MUTATE_SECONDS:
                k04_slow_mutates.append({"source": "audit", "file": fname, "seconds": dur})

        cli_retries = _CLI_TIMEOUT_RETRY_RE.findall(txt)
        if cli_retries:
            k04_cli_timeout_retries.append(
                {
                    "source": "audit",
                    "file": fname,
                    "codes": sorted(set(cli_retries)),
                    "count": len(cli_retries),
                }
            )

        if _K05_DEFECT_RE.search(txt):
            k05_misses.append({"source": "audit", "file": fname, "kind": "explicit_defect_signal"})

    if new_tracks:
        for prev_fname in prev_wm["audit_files"]:
            prev_track = _normalize_track_id(prev_fname)
            if prev_track in new_tracks:
                rounds_by_track[prev_track].add(_extract_audit_round_tag(prev_fname))

    k03_recurring: list[dict[str, Any]] = []
    for pat_name, _ in _K03_PATTERNS:
        tracks = sorted(k03_tracks_by_pattern[pat_name])
        if len(tracks) >= K03_MIN_TRACKS:
            k03_recurring.append(
                {
                    "pattern": pat_name,
                    "track_count": len(tracks),
                    "tracks": tracks,
                    "files": sorted(k03_files_by_pattern[pat_name]),
                }
            )
    if k03_brief_leaks and not any(item["pattern"] == "unix-home-path" for item in k03_recurring):
        k03_recurring.append(
            {
                "pattern": "unix-home-path",
                "track_count": len({item["agent"] for item in k03_brief_leaks}),
                "tracks": sorted({item["agent"] for item in k03_brief_leaks}),
                "files": [f"board#{item['seq']}" for item in k03_brief_leaks[:10]],
            }
        )

    k04_multi_delta = [
        {"track": tr, "rounds": sorted(rnds), "round_count": len(rnds)}
        for tr, rnds in sorted(rounds_by_track.items())
        if len(rnds) >= K04_MIN_DELTA_ROUNDS
    ]
    k02_worker_overflows: list[dict[str, Any]] = []
    if worker_anomalies_fn is not None:
        k06_worker_crashes, k06_dormant_monitors = worker_anomalies_fn()
    else:
        k06_worker_crashes, k06_dormant_monitors = _collect_active_worker_anomalies(
            members,
            board_log=board_log,
            brain_root=brain_root,
            head_seq=head_seq,
            reference_epoch=max_utc_epoch,
            prev_board_seq=prev_wm["board_seq"],
            prev_event_epoch=prev_event_epoch,
            done_agents=set(done_by_agent),
        )
        for crash in k06_worker_crashes:
            if crash.get("killed") is True:
                c_ts = crash.get("created_at")
                c_epoch = _parse_ts_epoch_seconds(c_ts) if _has_tz_suffix(c_ts) else None
                if c_epoch is not None and (max_utc_epoch is None or c_epoch > max_utc_epoch):
                    max_utc_epoch = c_epoch
                    last_event_ts = str(c_ts)
        worker_cli_retries: list[dict[str, Any]] = []
        worker_wall_overruns: list[dict[str, Any]] = []
        worker_churn, worker_ci_churn, k02_worker_overflows, worker_teardown_aborts, worker_gpu_fails, worker_env_fails, worker_churn_max_ts = _collect_worker_transcript_telemetry(
            members,
            board_log=board_log,
            brain_root=brain_root,
            prev_board_seq=prev_wm["board_seq"],
            prev_event_epoch=prev_event_epoch,
            cli_retry_out=worker_cli_retries,
            wall_overrun_out=worker_wall_overruns,
        )
        if worker_churn:
            k04_probe_churn.extend(worker_churn)
        if worker_ci_churn:
            k04_ci_config_churn.extend(worker_ci_churn)
        if worker_teardown_aborts:
            k04_probe_teardown_aborts.extend(worker_teardown_aborts)
        if worker_gpu_fails:
            k04_live_gpu_failures.extend(worker_gpu_fails)
        if worker_env_fails:
            k04_env_mismatches.extend(worker_env_fails)
        if worker_cli_retries:
            k04_cli_timeout_retries.extend(worker_cli_retries)
        if worker_wall_overruns:
            k04_probe_wall_overruns.extend(worker_wall_overruns)
        if (
            worker_churn
            or worker_ci_churn
            or k02_worker_overflows
            or worker_teardown_aborts
            or worker_gpu_fails
            or worker_env_fails
            or worker_cli_retries
            or worker_wall_overruns
        ) and worker_churn_max_ts:
            wc_epoch = _parse_ts_epoch_seconds(worker_churn_max_ts) if _has_tz_suffix(worker_churn_max_ts) else None
            if wc_epoch is not None and (max_utc_epoch is None or wc_epoch > max_utc_epoch):
                max_utc_epoch = wc_epoch
                last_event_ts = worker_churn_max_ts
    k04_cli_retry_total = sum(item["count"] for item in k04_cli_timeout_retries)

    k01_agents_warn = agents_md_bytes is not None and agents_md_bytes > AGENTS_MD_WARN_BYTES
    k01_agents_breach = agents_md_bytes is not None and agents_md_bytes >= AGENTS_MD_MAX_BYTES
    k01_triggered = bool(
        k01_violations
        or k01_oversize_posts
        or k01_traceback_count >= K01_MAX_INLINE_TRACEBACKS
        or k01_inline_script_count >= 1
        or k01_agents_warn
    )
    k01_metrics: dict[str, Any] = {
        "tool_events_scanned": k01_tool_events,
        "violation_count": len(k01_violations),
        "oversize_board_post_count": len(k01_oversize_posts),
        "violation_bytes": k01_violation_bytes,
        "max_bytes": k01_max_bytes,
        "max_lines": k01_max_lines,
        "inline_traceback_count": k01_traceback_count,
        "inline_script_count": k01_inline_script_count,
    }
    if agents_md_bytes is not None and agents_md_headroom is not None:
        k01_metrics["agents_md_bytes"] = agents_md_bytes
        k01_metrics["agents_md_headroom"] = agents_md_headroom

    detectors = {
        "K-01": {
            "name": "Inline Coordinator Bloat (CS-29)",
            "triggered": k01_triggered,
            "severity": "HIGH"
            if (len(k01_violations) >= 3 or k01_traceback_count >= 3 or k01_inline_script_count >= 2 or k01_agents_breach)
            else ("MED" if k01_triggered else "OK"),
            "thresholds": {
                "max_inline_bytes": K01_MAX_INLINE_BYTES,
                "max_inline_lines": K01_MAX_INLINE_LINES,
                "max_inline_tracebacks": K01_MAX_INLINE_TRACEBACKS,
                "max_board_post_bytes": K01_MAX_BOARD_POST_BYTES,
                "agents_md_warn_bytes": AGENTS_MD_WARN_BYTES,
                "agents_md_max_bytes": AGENTS_MD_MAX_BYTES,
            },
            "metrics": k01_metrics,
            "evidence": (k01_violations or k01_oversize_posts)[:10],
        },
        "K-02": {
            "name": "Idle/Post-Done Worker Context Bloat (CS-26)",
            "triggered": bool(
                k02_unretired_done
                or k02_high_token_steps
                or k02_worker_token_mentions
                or k02_quota_exhausted
                or k02_worker_overflows
            ),
            "severity": "HIGH"
            if (k02_unretired_done or k02_quota_exhausted)
            else ("MED" if (k02_high_token_steps or k02_worker_token_mentions or k02_worker_overflows) else "OK"),
            "thresholds": {
                "max_context_tokens": K02_MAX_CONTEXT_TOKENS,
                "max_worker_context_tokens": K02_MAX_WORKER_CONTEXT_TOKENS,
            },
            "metrics": {
                "unretired_done_count": len(k02_unretired_done),
                "high_token_step_count": len(k02_high_token_steps),
                "worker_token_alert_count": len(k02_worker_token_mentions),
                "worker_compaction_count": sum(item["compaction_checkpoints"] for item in k02_worker_overflows),
                "worker_context_overflow_count": len(k02_worker_overflows),
                "worker_peak_context_tokens": max([0] + [x["peak_tokens"] for x in k02_worker_overflows]),
                "quota_warning_count": k02_quota_warnings,
                "quota_exhausted_count": len(k02_quota_exhausted),
                "compaction_checkpoint_count": k02_compaction_checkpoints,
                "compact_recommended": bool(k02_high_token_steps and k02_compaction_checkpoints == 0),
                "peak_context_tokens": max(
                    [k02_max_tokens] + [x["tokens"] for x in k02_worker_token_mentions]
                ),
            },
            "evidence": {
                "unretired_done_workers": k02_unretired_done[:10],
                "high_token_steps": k02_high_token_steps[-5:],
                "worker_token_mentions": k02_worker_token_mentions[:10],
                "worker_context_overflows": k02_worker_overflows[:10],
                "quota_exhausted_events": k02_quota_exhausted[:10],
            },
        },
        "K-03": {
            "name": "Recurring Audit-Failure Boilerplate Pattern",
            "triggered": len(k03_recurring) > 0,
            "severity": "HIGH" if any(r["track_count"] >= 3 for r in k03_recurring) else ("MED" if k03_recurring else "OK"),
            "thresholds": {"min_tracks": K03_MIN_TRACKS},
            "metrics": {
                "new_audits_scanned": len(new_audits),
                "recurring_pattern_count": len(k03_recurring),
                "brief_leak_count": len(k03_brief_leaks),
            },
            "evidence": k03_recurring,
        },
        "K-04": {
            "name": "Premature Ceremony / Slow Mutation Loop",
            "triggered": bool(
                k04_slow_mutates
                or k04_multi_delta
                or k04_cli_timeout_retries
                or k04_probe_churn
                or k04_probe_wall_overruns
                or k04_probe_teardown_aborts
                or k04_live_gpu_failures
                or k04_ci_config_churn
                or k04_env_mismatches
            ),
            "severity": "HIGH"
            if (
                k04_slow_mutates
                or k04_probe_churn
                or k04_probe_teardown_aborts
                or k04_live_gpu_failures
                or len(k04_ci_config_churn) >= 3
            )
            else (
                "MED"
                if (
                    k04_multi_delta
                    or k04_cli_timeout_retries
                    or k04_probe_wall_overruns
                    or k04_ci_config_churn
                    or k04_env_mismatches
                )
                else "OK"
            ),
            "thresholds": {
                "max_mutate_seconds": K04_MAX_MUTATE_SECONDS,
                "max_probe_wall_seconds": K04_MAX_PROBE_WALL_SECONDS,
                "min_delta_rounds": K04_MIN_DELTA_ROUNDS,
                "max_live_gpu_runs": K04_MAX_LIVE_GPU_RUNS,
                "max_selftest_runs": K04_MAX_SELFTEST_RUNS,
            },
            "metrics": {
                "slow_mutate_count": len(k04_slow_mutates),
                "multi_delta_track_count": len(k04_multi_delta),
                "cli_timeout_retry_count": k04_cli_retry_total,
                "probe_rerun_churn_count": len(k04_probe_churn),
                "probe_wall_overrun_count": len(k04_probe_wall_overruns),
                "probe_teardown_abort_count": len(k04_probe_teardown_aborts),
                "probe_live_gpu_failure_count": len(k04_live_gpu_failures),
                "ci_config_churn_count": len(k04_ci_config_churn),
                "env_mismatch_count": len(k04_env_mismatches),
            },
            "evidence": {
                "slow_mutates": k04_slow_mutates[:10],
                "multi_delta_tracks": k04_multi_delta,
                "cli_timeout_retries": k04_cli_timeout_retries[:10],
                "probe_rerun_churn": k04_probe_churn[:10],
                "probe_wall_overruns": k04_probe_wall_overruns[:10],
                "probe_teardown_aborts": k04_probe_teardown_aborts[:10],
                "probe_live_gpu_failures": k04_live_gpu_failures[:10],
                "ci_config_churn": k04_ci_config_churn[:10],
                "env_mismatches": k04_env_mismatches[:10],
            },
        },
        "K-05": {
            "name": "Domain-Silo / Depth-0 Miss (CS-27/CS-28)",
            "triggered": len(k05_misses) > 0,
            "severity": "MED" if k05_misses else "OK",
            "metrics": {"miss_count": len(k05_misses)},
            "evidence": k05_misses[:10],
        },
        "K-06": {
            "name": "Silent Stall / Orphaned Temp Residue",
            "triggered": bool(
                temp_residues
                or k06_stalls
                or k06_quota_stalls
                or k06_oom_crashes
                or runaway_procs
                or k06_worker_crashes
                or k06_dormant_monitors
                or tmpfs_high
                or tmpfs_med
            ),
            "severity": "HIGH"
            if (
                k06_quota_stalls
                or k06_oom_crashes
                or k06_worker_crashes
                or tmpfs_high
                or any(
                    int(p.get("elapsed_seconds", 0)) >= K06_STALL_SECONDS or int(p.get("rss_mib", 0)) >= 1024
                    for p in runaway_procs
                )
            )
            else ("MED" if (temp_residues or k06_stalls or runaway_procs or k06_dormant_monitors or tmpfs_med) else "OK"),
            "thresholds": {
                "stall_seconds": K06_STALL_SECONDS,
                "runaway_elapsed_seconds": K06_RUNAWAY_ELAPSED_SECONDS,
                "runaway_rss_mib": K06_RUNAWAY_RSS_MIB,
                "monitor_lag_seqs": K06_MONITOR_LAG_SEQS,
                "tmpfs_warn_pct": K06_TMPFS_WARN_PCT,
                "tmpfs_high_pct": K06_TMPFS_HIGH_PCT,
            },
            "metrics": {
                "orphaned_temp_count": len(temp_residues),
                "orphaned_temp_bytes": sum(int(item.get("bytes", 0)) for item in temp_residues),
                "active_temp_count": len(active_temp_snapshots),
                "silent_stall_count": len(k06_stalls),
                "wait_gap_count": len(k06_wait_gaps),
                "quota_stall_count": len(k06_quota_stalls),
                "oom_crash_count": len(k06_oom_crashes),
                "runaway_proc_count": len(runaway_procs),
                "silent_worker_crash_count": len(k06_worker_crashes),
                "dormant_monitor_count": len(k06_dormant_monitors),
                "tmpfs_used_pct": float(tmpfs_status.get("used_pct", 0.0)),
                "tmpfs_used_bytes": int(tmpfs_status.get("used_bytes", 0)),
                "tmpfs_avail_bytes": int(tmpfs_status.get("avail_bytes", 0)),
                "tmpfs_pressure": bool(tmpfs_high or tmpfs_med),
            },
            "evidence": {
                "temp_residues": temp_residues[:15],
                "active_temp_snapshots": active_temp_snapshots[:15],
                "silent_stalls": k06_stalls[:10],
                "wait_gaps": k06_wait_gaps[:10],
                "quota_stalls": k06_quota_stalls[:10],
                "oom_crash_events": k06_oom_crashes[:10],
                "runaway_procs": runaway_procs[:10],
                "silent_worker_crashes": k06_worker_crashes[:10],
                "dormant_monitors": k06_dormant_monitors[:5],
                "tmpfs_status": tmpfs_status,
            },
        },
    }

    triggered_ids = [kid for kid in ("K-01", "K-02", "K-03", "K-04", "K-05", "K-06") if detectors[kid]["triggered"]]
    new_items_scanned = len(board_events) + len(transcript_events) + len(new_audits)

    next_watermark = {
        "schema": SCHEMA_WATERMARK,
        "scan_count": prev_wm["scan_count"] + (1 if advance else 0),
        "board_seq": head_seq,
        "board_lines": board_total_lines if board_log is not None else prev_wm["board_lines"],
        "transcript_line": head_t_line,
        "transcript_step_index": head_step,
        "audit_files": updated_audit_map,
        "audit_glob": eff_audit_glob,
        "last_event_timestamp": last_event_ts,
        "last_finding_ids": triggered_ids,
    }

    if advance and watermark_file is not None:
        wm_bytes = (json.dumps(next_watermark, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _atomic_write_bytes_nofollow(watermark_file, wm_bytes, label="watermark")

    return {
        "schema": SCHEMA_SCAN,
        "advanced": bool(advance and watermark_file is not None),
        "cursor": {
            "prev_board_seq": prev_wm["board_seq"],
            "scan_start_board_seq": scan_start_seq,
            "head_board_seq": head_seq,
            "new_board_events": len(board_events),
            "prev_transcript_line": prev_wm["transcript_line"],
            "scan_start_transcript_line": scan_start_t_line,
            "head_transcript_line": head_t_line,
            "new_transcript_events": len(transcript_events),
            "transcript_rotated": rotated,
            "new_audit_files": len(new_audits),
            "new_items_scanned": new_items_scanned,
        },
        "triggered_ids": triggered_ids,
        "detectors": detectors,
        "watermark": next_watermark,
    }


def backup_files(*, fix_id: str, files: list[Path], backup_dir: Path | None = None) -> dict[str, Any]:
    """Fail-closed backup storing pre-edit SHA-256 digests and raw file copies."""
    clean_id = _validate_fix_id(fix_id)
    _require(bool(files), "NO_BACKUP_FILES", "backup_files requires at least one file path")
    root = _default_backup_dir() if backup_dir is None else backup_dir
    fix_root = root / clean_id
    files_dir = fix_root / "files"

    records: list[dict[str, Any]] = []
    seen_targets: set[Path] = set()
    for idx, src in enumerate(files):
        resolved_norm = src.absolute()
        _require(resolved_norm not in seen_targets, "DUPLICATE_BACKUP_FILE", f"duplicate backup target: {src}")
        seen_targets.add(resolved_norm)

        raw = _open_regular_nofollow_bytes(src, max_bytes=MAX_BACKUP_FILE_BYTES, label=f"backup_source({src})")
        st = os.lstat(src)
        digest = _sha256_bytes(raw)
        rel_name = f"{idx:03d}_{src.name}"
        dst = files_dir / rel_name
        _atomic_write_bytes_nofollow(dst, raw, label=f"backup_copy({rel_name})", mode=0o600)
        records.append(
            {
                "original_path": str(src),
                "backup_relpath": f"files/{rel_name}",
                "sha256": digest,
                "size": len(raw),
                "mode": stat.S_IMODE(st.st_mode),
            }
        )

    manifest = {
        "schema": SCHEMA_BACKUP,
        "fix_id": clean_id,
        "file_count": len(records),
        "files": records,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_path = fix_root / "manifest.json"
    _atomic_write_bytes_nofollow(manifest_path, manifest_bytes, label="backup_manifest", mode=0o600)
    return {
        "schema": SCHEMA_BACKUP,
        "fix_id": clean_id,
        "manifest_path": str(manifest_path),
        "manifest_sha256": _sha256_bytes(manifest_bytes),
        "file_count": len(records),
        "files": records,
    }


def rollback_fix(*, fix_id: str, backup_dir: Path | None = None) -> dict[str, Any]:
    """Fail-closed rollback verifying backup SHA-256s before and after atomic restore."""
    clean_id = _validate_fix_id(fix_id)
    root = _default_backup_dir() if backup_dir is None else backup_dir
    fix_root = root / clean_id
    manifest_path = fix_root / "manifest.json"
    m_raw = _open_regular_nofollow_bytes(manifest_path, max_bytes=MAX_AUDIT_FILE_BYTES, label="backup_manifest")
    manifest = _parse_strict_json_text(_decode_strict_utf8(m_raw, "backup_manifest", require_lf_only=True), "backup_manifest")
    _require(type(manifest) is dict and manifest.get("schema") == SCHEMA_BACKUP, "INVALID_BACKUP_MANIFEST", "invalid backup manifest schema")
    _require(manifest.get("fix_id") == clean_id, "FIX_ID_MISMATCH", "backup manifest fix_id mismatch")

    entries = manifest.get("files")
    _require(type(entries) is list and len(entries) > 0, "INVALID_BACKUP_MANIFEST", "manifest.files must be non-empty list")

    # Verify ALL backup copies match recorded SHA-256 BEFORE mutating any target.
    verified_payloads: list[tuple[Path, bytes, str, int]] = []
    for item in entries:
        _require(type(item) is dict, "INVALID_BACKUP_MANIFEST", "manifest entry must be object")
        orig_raw = item.get("original_path")
        rel_raw = item.get("backup_relpath")
        sha = item.get("sha256")
        mode = item.get("mode", 0o644)
        _require(type(orig_raw) is str and type(rel_raw) is str and type(sha) is str, "INVALID_BACKUP_MANIFEST", "missing backup entry fields")
        _require(type(mode) is int and 0 <= mode <= 0o777, "INVALID_BACKUP_MANIFEST", "invalid file mode in backup manifest")
        _require(not rel_raw.startswith("/") and ".." not in Path(rel_raw).parts, "PATH_TRAVERSAL_REFUSED", f"unsafe backup_relpath: {rel_raw!r}")

        copy_path = fix_root / rel_raw
        copy_bytes = _open_regular_nofollow_bytes(copy_path, max_bytes=MAX_BACKUP_FILE_BYTES, label=f"backup_copy({rel_raw})")
        actual_sha = _sha256_bytes(copy_bytes)
        _require(actual_sha == sha, "BACKUP_CHECKSUM_MISMATCH", f"backup checksum mismatch for {rel_raw}: {actual_sha} != {sha}")
        verified_payloads.append((Path(orig_raw), copy_bytes, sha, mode))

    restored: list[dict[str, Any]] = []
    for orig_path, payload, expected_sha, mode in verified_payloads:
        _atomic_write_bytes_nofollow(orig_path, payload, label=f"rollback_target({orig_path.name})", mode=mode)
        post_bytes = _open_regular_nofollow_bytes(orig_path, max_bytes=MAX_BACKUP_FILE_BYTES, label=f"rollback_verify({orig_path.name})")
        post_sha = _sha256_bytes(post_bytes)
        _require(post_sha == expected_sha, "ROLLBACK_VERIFY_FAILED", f"post-rollback SHA mismatch on {orig_path}")
        restored.append({"path": str(orig_path), "sha256": post_sha, "bytes": len(post_bytes)})

    return {
        "schema": "aletheia.kaizen_rollback.v1",
        "fix_id": clean_id,
        "restored_count": len(restored),
        "restored": restored,
    }


def render_notification_card(
    scan_result: dict[str, Any],
    *,
    fix_id: str = "kaizen-scan",
    fix_summary: str = "No mutation applied (audit-only scan); cursor watermark pinned cleanly.",
    verification_summary: str = "3x -I parity + audit-check --safety-scan + agy plugin validate --strict",
    rollback_cmd: str = "python3 -I -B scripts/kaizen_session_scanner.py --rollback --fix-id <fix_id>",
    option_b: str = "Tune detector thresholds in kaizen_session_scanner.py (`--max-window` / byte caps) without altering rules.",
    option_c: str = "Defer automated remediation to manual wave-boundary cleanup while keeping read-only cursor alerting active.",
    status_line: str = "ACTIVE — zero-wait autonomous loop armed; cursor watermark advanced without stalling pipeline.",
    compact: bool = False,
) -> str:
    """Render deterministic 4-part Markdown user notification card (full or `<=12`-line compact mode)."""
    cursor = scan_result["cursor"]
    detectors = scan_result["detectors"]
    triggered = scan_result["triggered_ids"]

    board_range = f"seq {cursor['scan_start_board_seq']}..{cursor['head_board_seq']}" if cursor["new_board_events"] else f"none (head {cursor['head_board_seq']})"
    t_range = f"lines {cursor['scan_start_transcript_line']}..{cursor['head_transcript_line']}" if cursor["new_transcript_events"] else f"none (head {cursor['head_transcript_line']})"
    if compact:
        det_summary = "; ".join(f"{kid}:{detectors[kid]['severity']}" for kid in triggered) if triggered else "NONE"
        lines = [
            f"@coordinator [done] Kaizen `{fix_id}` (window: b`{board_range}`/{cursor['new_board_events']}, t`{t_range}`/{cursor['new_transcript_events']}, audits={cursor['new_audit_files']}).",
            f"### 1. Problem Identified + Evidence — `{det_summary}`",
            f"- Findings: {', '.join(f'{kid}=' + json.dumps(detectors[kid]['metrics'], sort_keys=True) for kid in triggered) or 'NONE (0 findings)'}",
            "### 2. Implemented Fix + Verification + Rollback",
            f"- Fix: {fix_summary}",
            f"- Gates & Rollback: {verification_summary} | `{rollback_cmd}`",
            "### 3. Alternative Options (B / C)",
            f"- B: {option_b} | C: {option_c}",
            "### 4. Zero-Wait Active Status",
            f"- {status_line} (`scan_count={scan_result['watermark']['scan_count']}`, `board_seq={cursor['head_board_seq']}`, `t_line={cursor['head_transcript_line']}`)",
        ]
        return "\n".join(lines) + "\n"

    evidence_lines: list[str] = [
        f"- **Window Scanned:** board `{board_range}` (`{cursor['new_board_events']}` msgs), "
        f"transcript `{t_range}` (`{cursor['new_transcript_events']}` events), "
        f"new/changed audit reports `{cursor['new_audit_files']}` (`{cursor['new_items_scanned']}` new items).",
        f"- **Triggered Detectors:** {', '.join(triggered) if triggered else 'NONE (0 findings)'}.",
    ]
    for kid in triggered:
        det = detectors[kid]
        evidence_lines.append(f"- **`{kid}` ({det['name']}, `{det['severity']}`):** metrics `{json.dumps(det['metrics'], sort_keys=True)}`")

    lines = [
        f"## Kaizen Notification Card — `{fix_id}`",
        "",
        "### 1. Problem Identified + Evidence",
        *evidence_lines,
        "",
        "### 2. Implemented Fix + Verification + Rollback",
        f"- **Fix Applied:** {fix_summary}",
        f"- **Verification:** {verification_summary}",
        f"- **Rollback:** `{rollback_cmd}`",
        "",
        "### 3. Alternative Options (B / C)",
        f"- **Option B:** {option_b}",
        f"- **Option C:** {option_c}",
        "",
        "### 4. Zero-Wait Active Status",
        f"- **Status:** {status_line}",
        f"- **Cursor State:** `scan_count={scan_result['watermark']['scan_count']}`, "
        f"`board_seq={cursor['head_board_seq']}`, `transcript_line={cursor['head_transcript_line']}`, "
        f"`audits_pinned={len(scan_result['watermark']['audit_files'])}`",
    ]
    return "\n".join(lines) + "\n"


def run_self_test() -> dict[str, Any]:
    """Verify 3x -I parity, strict cursor monotonicity, synthetic K-01..K-06 detection, backup/rollback, & 4-part card."""
    with tempfile.TemporaryDirectory(prefix="kaizen_selftest_") as tmp_str:
        tmp = Path(tmp_str)
        wm_path = tmp / "kaizen_watermark.json"
        board_path = tmp / "board.jsonl"
        members_path = tmp / "members.json"
        transcript_path = tmp / "transcript.jsonl"
        audit_dir = tmp / "reports"
        shm_dir = tmp / "shm"
        snap_dir = tmp / "snaps"
        backup_dir = tmp / "backups"
        audit_dir.mkdir()
        shm_dir.mkdir()
        snap_dir.mkdir()

        # 1. Clean baseline fixture (with live auditor snapshot) -> 0 triggers
        clean_board = tmp / "clean_board.jsonl"
        clean_members = tmp / "clean_members.json"
        clean_t = tmp / "clean_t.jsonl"
        clean_aud = tmp / "clean_aud"
        clean_shm = tmp / "clean_shm"
        clean_snap = tmp / "clean_snap"
        clean_wm = tmp / "clean_wm.json"
        clean_aud.mkdir()
        clean_shm.mkdir()
        clean_snap.mkdir()
        (clean_shm / "cr_s902_live").mkdir()
        (clean_shm / f"fast_mut_{os.getpid()}_live").mkdir()
        _require(_is_pid_alive(os.getpid()) is True, "SELF_TEST_FAILED", "live PID probe returned False")
        _require(_is_pid_alive(0) is False and _is_pid_alive(-1) is False, "SELF_TEST_FAILED", "non-positive PID probe must return False")
        clean_members.write_text(
            json.dumps({"members": {"s902-ext-auditor": {"phase": "RUNNING", "killed": False}}}) + "\n",
            encoding="utf-8",
        )
        clean_board.write_text(
            json.dumps({"seq": 1, "agent": "coordinator", "text": "Assign @w1 check", "time": "2026-11-27 01:00:00"}) + "\n",
            encoding="utf-8",
        )
        clean_t.write_text(
            json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "input_tokens": 1000, "cache_read_tokens": 2000, "created_at": "2026-11-27T01:00:00Z"}) + "\n",
            encoding="utf-8",
        )
        clean_scan = run_scan(
            watermark_file=clean_wm,
            board_log=clean_board,
            members_file=clean_members,
            transcript=clean_t,
            audit_dir=clean_aud,
            shm_dir=clean_shm,
            snap_cache_dir=clean_snap,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        _require(clean_scan["triggered_ids"] == [], "SELF_TEST_FAILED", f"clean fixture triggered unexpectedly: {clean_scan['triggered_ids']}")
        _require(clean_scan["detectors"]["K-06"]["metrics"]["active_temp_count"] == 2, "SELF_TEST_FAILED", "active auditor/mutator snapshots were not tracked")
        _require(clean_scan["detectors"]["K-06"]["metrics"]["orphaned_temp_count"] == 0, "SELF_TEST_FAILED", "active auditor snapshot flagged as orphaned")

        # 2. Strict cursor monotonicity: second run on unchanged head returns 0 new items!
        second_scan = run_scan(
            watermark_file=clean_wm,
            board_log=clean_board,
            members_file=clean_members,
            transcript=clean_t,
            audit_dir=clean_aud,
            shm_dir=clean_shm,
            snap_cache_dir=clean_snap,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        _require(second_scan["cursor"]["new_items_scanned"] == 0, "SELF_TEST_FAILED", f"cursor rescan leaked items: {second_scan['cursor']}")
        _require(second_scan["cursor"]["new_board_events"] == 0, "SELF_TEST_FAILED", "board cursor rescanned")
        _require(second_scan["cursor"]["new_transcript_events"] == 0, "SELF_TEST_FAILED", "transcript cursor rescanned")
        _require(second_scan["cursor"]["new_audit_files"] == 0, "SELF_TEST_FAILED", "audit cursor rescanned")

        # 2b. Delta streaming append, K-04/K-06 false-positive isolation, & transcript rotation check
        clean_members.write_text(
            json.dumps(
                {
                    "members": {
                        "s902-ext-auditor": {"phase": "RUNNING", "killed": False},
                        "cartographer-p99": {"phase": "KILLED", "killed": True},
                        "kaizen-v9": {"phase": "KILLED", "killed": True},
                        "s903-stage2": {"phase": "KILLED", "killed": True},
                        "s904-flow": {"phase": "KILLED", "killed": True},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        with clean_board.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"seq": 2, "agent": "coordinator", "text": "@cartographer-p99 fold S174 (57/57 mutate) never mutate git history", "time": "2026-11-27 01:00:05"}) + "\n")
            fh.write(json.dumps({"seq": 3, "agent": "cartographer-p99", "text": "@coordinator [done] Folded S174 (57/57 mutate).", "time": "2026-11-27 01:01:05"}) + "\n")
            fh.write(json.dumps({"seq": 4, "agent": "kaizen-v9", "text": "@coordinator [done] Kaizen Cycle #9: fast_mutate quoted 908s.", "time": "2026-11-27 01:01:10"}) + "\n")
            fh.write(json.dumps({"seq": 5, "agent": "coordinator", "kind": "brief", "text": "@s903-stage2 Load profiles/verifier.md Stage-2 Fortress aletheia mutate --max-mutants 0 REPORT.md", "time": "2026-11-27 01:01:15"}) + "\n")
            fh.write(json.dumps({"seq": 6, "agent": "s903-stage2", "text": "@coordinator [done] Stage-2 Fortress complete with dual aletheia mutate 211/211.", "time": "2026-11-27 01:16:23"}) + "\n")
            fh.write(json.dumps({"seq": 7, "agent": "s904-flow", "text": "@coordinator [done] EXP-Q71c (297/1000 s preflight): (preflight -> ro_3xi -> live_lean -> fast_mutate -> external_cli) (10.32x conservative 900 s), 4/4 R5, plus 7.76 s fast_mutate < live_lean.", "time": "2026-11-27 01:16:30"}) + "\n")
            fh.write(json.dumps({"seq": 8, "agent": "coordinator", "kind": "brief", "text": "@s905-d2-auditor Load profiles/council-router.md Task: Disjoint External Delta-2 Audit verifying the new Portal 220 Thm 11.", "time": "2026-11-27 01:16:35"}) + "\n")
        with clean_t.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 2, "type": "GENERIC", "content": '{"seq": 4, "text": "Kaizen Cycle #9 fast_mutate 908s"}', "created_at": "2026-11-27T01:01:11Z"}) + "\n")
            fh.write(json.dumps({"step_index": 3, "type": "GENERIC", "content": "Waiting for a message that calls on you by name, or on @all posted after #5.", "created_at": "2026-11-27T01:01:20Z"}) + "\n")
            fh.write(json.dumps({"step_index": 4, "type": "SYSTEM_MESSAGE", "content": "Wakeup after wait", "created_at": "2026-11-27T01:15:42Z"}) + "\n")
            fh.write(json.dumps({"step_index": 5, "type": "GENERIC", "content": '{"seq": 7, "text": "EXP-Q71c (297/1000 s preflight): preflight -> fast_mutate -> external_cli (10.32x conservative 900 s), 4/4 R5, plus 7.76 s fast_mutate < live_lean"}', "created_at": "2026-11-27T01:16:31Z"}) + "\n")
            fh.write(json.dumps({"step_index": 6, "type": "SYSTEM_MESSAGE", "content": "[quota] model gemini-4-hydrogen-xhigh is low on quota (15% remaining)", "created_at": "2026-11-27T01:16:36Z"}) + "\n")
            fh.write(json.dumps({"step_index": 7, "type": "GENERIC", "content": "Kaizen Notification Card: Swarm Worker (x) RESOURCE_EXHAUSTED (code 429)", "created_at": "2026-11-27T01:16:37Z"}) + "\n")
            fh.write(json.dumps({"step_index": 8, "type": "GENERIC", "content": "Kaizen Notification Card: quoted Traceback (most recent call last): example", "created_at": "2026-11-27T01:16:38Z"}) + "\n")
            fh.write(json.dumps({"step_index": 9, "type": "GENERIC", "content": "Kaizen Notification Card: systemd-oomd and unix_home_path and FOUND 5 pre-compaction quote", "created_at": "2026-11-27T01:16:39Z"}) + "\n")
            fh.write(json.dumps({"step_index": 1, "type": "GENERIC", "content": "Async background cron started", "created_at": "2026-11-26T00:00:00Z"}) + "\n")
            fh.write(json.dumps({"step_index": 10, "type": "GENERIC", "content": "Post-cron check", "created_at": "2026-11-27T01:16:45Z"}) + "\n")
        clean_agents = tmp / "clean_AGENTS.md"
        clean_agents.write_bytes(b"a" * 22000)
        (clean_aud / "AUDIT-S904-CLEAN.md").write_text("MUSE_RC=0 VIBE_RC=0 CLAUDE_RC=0\n", encoding="utf-8")
        delta_scan = run_scan(
            watermark_file=clean_wm,
            board_log=clean_board,
            members_file=clean_members,
            transcript=clean_t,
            audit_dir=clean_aud,
            shm_dir=clean_shm,
            snap_cache_dir=clean_snap,
            agents_md=clean_agents,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        _require(delta_scan["cursor"]["new_board_events"] == 7, "SELF_TEST_FAILED", f"expected 7 delta board events, got {delta_scan['cursor']}")
        _require(delta_scan["cursor"]["new_transcript_events"] == 10, "SELF_TEST_FAILED", f"expected 10 delta transcript events, got {delta_scan['cursor']}")
        _require(delta_scan["detectors"]["K-01"]["metrics"]["inline_traceback_count"] == 0, "SELF_TEST_FAILED", "K-01 false-positived traceback on Kaizen card quote")
        _require(delta_scan["detectors"]["K-01"]["metrics"]["inline_script_count"] == 0, "SELF_TEST_FAILED", "K-01 false-positived inline_script on Kaizen card quote")
        _require(delta_scan["detectors"]["K-01"]["metrics"]["agents_md_headroom"] == 2000, "SELF_TEST_FAILED", "K-01 agents_md_headroom mismatch")
        _require(delta_scan["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 0, "SELF_TEST_FAILED", "K-04 false-positived cli_timeout_retry on RC=0")
        _require(delta_scan["detectors"]["K-04"]["triggered"] is False, "SELF_TEST_FAILED", f"K-04 false-positived on cartographer/kaizen/stage2/fraction: {delta_scan['detectors']['K-04']}")
        _require(delta_scan["detectors"]["K-05"]["triggered"] is False, "SELF_TEST_FAILED", f"K-05 false-positived on council-router Delta-2 brief: {delta_scan['detectors']['K-05']}")
        _require(delta_scan["detectors"]["K-02"]["metrics"]["quota_warning_count"] == 1, "SELF_TEST_FAILED", f"expected quota_warning_count=1, got {delta_scan['detectors']['K-02']}")
        _require(delta_scan["detectors"]["K-02"]["metrics"]["quota_exhausted_count"] == 0, "SELF_TEST_FAILED", f"K-02 false-positived quota_exhausted on tool quote: {delta_scan['detectors']['K-02']}")
        _require(delta_scan["detectors"]["K-06"]["triggered"] is False, "SELF_TEST_FAILED", f"K-06 false-positived on swarm_wait or async cron gap: {delta_scan['detectors']['K-06']}")
        _require(delta_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 0, "SELF_TEST_FAILED", f"K-06 fabricated stall on out-of-order cron timestamp: {delta_scan['detectors']['K-06']}")
        _require(delta_scan["detectors"]["K-06"]["metrics"]["oom_crash_count"] == 0, "SELF_TEST_FAILED", f"K-06 false-positived oom_crash on Kaizen quote: {delta_scan['detectors']['K-06']}")
        _require(delta_scan["detectors"]["K-06"]["metrics"]["quota_stall_count"] == 0, "SELF_TEST_FAILED", f"K-06 false-positived quota_stall on tool quote: {delta_scan['detectors']['K-06']}")
        _require(delta_scan["detectors"]["K-06"]["metrics"]["wait_gap_count"] == 2, "SELF_TEST_FAILED", f"expected 2 wait_gaps, got {delta_scan['detectors']['K-06']}")
        _require(delta_scan["triggered_ids"] == [], "SELF_TEST_FAILED", f"expected 0 triggers on false-positive isolation fixture, got {delta_scan['triggered_ids']}")
        clean_t.write_text(
            json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "input_tokens": 500, "cache_read_tokens": 500, "created_at": "2026-11-27T01:01:00Z"}) + "\n",
            encoding="utf-8",
        )
        rot_scan = run_scan(
            watermark_file=clean_wm,
            board_log=clean_board,
            members_file=clean_members,
            transcript=clean_t,
            audit_dir=clean_aud,
            shm_dir=clean_shm,
            snap_cache_dir=clean_snap,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        _require(rot_scan["cursor"]["transcript_rotated"] is True, "SELF_TEST_FAILED", "transcript rotation not detected")
        _require(rot_scan["cursor"]["new_transcript_events"] == 1, "SELF_TEST_FAILED", "rotated transcript line missed")

        # 2c. Multi-segment <600s + >600s swarm_wait coverage with -06:00 board vs UTC transcript TZ alignment
        tz_wm = tmp / "tz_wm.json"
        tz_board = tmp / "tz_board.jsonl"
        tz_t = tmp / "tz_t.jsonl"
        tz_board.write_text(
            "\n".join(
                [
                    json.dumps({"seq": 100, "agent": "corpus-p76", "text": "@coordinator [done] synced.", "time": "2026-11-27 05:36:11"}),
                    json.dumps({"seq": 101, "agent": "coordinator", "kind": "brief", "text": "@cartographer-p77 Fold wave", "time": "2026-11-27 05:59:31"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        tz_t.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "content": '{"messages":[{"seq":100}]}', "created_at": "2026-11-27T11:36:21Z"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "content": "Waiting for a message that calls on you by name", "created_at": "2026-11-27T11:36:27Z"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "content": "Scheduled check", "created_at": "2026-11-27T11:43:07Z"}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "content": "Waiting for a message that calls on you by name", "created_at": "2026-11-27T11:43:20Z"}),
                    json.dumps({"step_index": 5, "type": "SYSTEM_MESSAGE", "content": "Wakeup after wait", "created_at": "2026-11-27T11:58:20Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        tz_scan = run_scan(
            watermark_file=tz_wm,
            board_log=tz_board,
            transcript=tz_t,
            skip_temp_scan=True,
        )
        _require(
            tz_scan["detectors"]["K-06"]["triggered"] is False
            and tz_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 0
            and tz_scan["detectors"]["K-06"]["metrics"]["wait_gap_count"] == 2,
            "SELF_TEST_FAILED",
            f"multi-segment CST/UTC swarm_wait coverage failed: {tz_scan['detectors']['K-06']}",
        )

        # Negative control: uncovered board gap > 600s despite brief 200s wait MUST still fire silent_stall
        stall_wm = tmp / "stall_wm.json"
        stall_t = tmp / "stall_t.jsonl"
        stall_t.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "content": '{"messages":[{"seq":100}]}', "created_at": "2026-11-27T11:36:21Z"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "content": "Waiting for a message that calls on you by name", "created_at": "2026-11-27T11:36:27Z"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "content": "Short wakeup", "created_at": "2026-11-27T11:39:47Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        stall_scan = run_scan(
            watermark_file=stall_wm,
            board_log=tz_board,
            transcript=stall_t,
            skip_temp_scan=True,
        )
        _require(
            stall_scan["detectors"]["K-06"]["triggered"] is True
            and stall_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 1
            and stall_scan["detectors"]["K-06"]["evidence"]["silent_stalls"][0]["uncovered_seconds"] == 1200,
            "SELF_TEST_FAILED",
            f"uncovered board stall negative control failed: {stall_scan['detectors']['K-06']}",
        )

        # 2d. Parked user-facing PLANNER_RESPONSE + swarm_wait overlap + negative controls
        pr_board = tmp / "pr_board.jsonl"
        pr_board.write_text(
            "\n".join(
                [
                    json.dumps({"seq": 200, "agent": "kaizen-v9", "text": "@coordinator [done] Cycle #9.", "time": "2026-11-27 06:23:23"}),
                    json.dumps({"seq": 201, "agent": "coordinator", "kind": "brief", "text": "@corpus-p77 Sync wave.", "time": "2026-11-27 07:00:52"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        pr_t = tmp / "pr_t.jsonl"
        pr_t.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "content": '{"messages":[{"seq":200}]}', "created_at": "2026-11-27T12:23:29Z"}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "content": "Cycle #9 summary delivered to user.", "created_at": "2026-11-27T12:23:41Z"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "content": "[HYPERSPHERIC WATCHDOG] Check board.", "created_at": "2026-11-27T12:45:22Z"}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "content": "Waiting for a message that calls on you by name", "created_at": "2026-11-27T12:45:45Z"}),
                    json.dumps({"step_index": 5, "type": "SYSTEM_MESSAGE", "content": "[HYPERSPHERIC WATCHDOG] Wakeup.", "created_at": "2026-11-27T13:00:21Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        pr_scan = run_scan(
            watermark_file=tmp / "pr_wm.json",
            board_log=pr_board,
            transcript=pr_t,
            skip_temp_scan=True,
        )
        _require(
            pr_scan["detectors"]["K-06"]["triggered"] is False
            and pr_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 0
            and pr_scan["detectors"]["K-06"]["metrics"]["wait_gap_count"] == 3,
            "SELF_TEST_FAILED",
            f"parked PLANNER_RESPONSE + swarm_wait overlap failed: {pr_scan['detectors']['K-06']}",
        )

        # Negative controls: PLANNER_RESPONSE with tool_calls OR woken by OOM crash MUST fire silent_stall
        pr_neg_t = tmp / "pr_neg_t.jsonl"
        pr_neg_t.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "content": "", "tool_calls": [{"name": "run_command"}], "created_at": "2026-11-27T12:00:00Z"}),
                    json.dumps({"step_index": 2, "type": "SYSTEM_MESSAGE", "content": "Wakeup after stalled tool call", "created_at": "2026-11-27T12:20:00Z"}),
                    json.dumps({"step_index": 3, "type": "PLANNER_RESPONSE", "content": "Delivered summary.", "created_at": "2026-11-27T12:21:00Z"}),
                    json.dumps({"step_index": 4, "type": "USER_INPUT", "content": "terminal crashed due to systemd-oomd kill, rebooted", "created_at": "2026-11-27T12:40:00Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        pr_neg_scan = run_scan(
            watermark_file=tmp / "pr_neg_wm.json",
            transcript=pr_neg_t,
            skip_temp_scan=True,
        )
        _require(
            pr_neg_scan["detectors"]["K-06"]["triggered"] is True
            and pr_neg_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 2
            and pr_neg_scan["detectors"]["K-06"]["metrics"]["oom_crash_count"] == 1,
            "SELF_TEST_FAILED",
            f"PLANNER_RESPONSE negative controls failed: {pr_neg_scan['detectors']['K-06']}",
        )

        # 2e. K-04 probe GPU rerun churn positive control & brief/kaizen-meta negative controls
        churn_pos_board = tmp / "churn_pos_board.jsonl"
        churn_pos_board.write_text(
            json.dumps(
                {
                    "seq": 300,
                    "agent": "coordinator",
                    "text": "@s905-run [PRIORITY WRAP-UP CHECK] You've been iterating for ~2h45m (step 855). DO NOT start another full GPU re-run!",
                    "time": "2026-11-27 08:00:42",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        churn_pos_scan = run_scan(
            watermark_file=tmp / "churn_pos_wm.json",
            board_log=churn_pos_board,
            skip_temp_scan=True,
        )
        _require(
            churn_pos_scan["detectors"]["K-04"]["triggered"] is True
            and churn_pos_scan["detectors"]["K-04"]["severity"] == "HIGH"
            and churn_pos_scan["detectors"]["K-04"]["metrics"]["probe_rerun_churn_count"] == 1,
            "SELF_TEST_FAILED",
            f"K-04 probe churn positive control failed: {churn_pos_scan['detectors']['K-04']}",
        )

        churn_neg_board = tmp / "churn_neg_board.jsonl"
        churn_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 301,
                            "agent": "coordinator",
                            "kind": "brief",
                            "text": "@s906-run Load profiles/probe.md. Do NOT iterate endlessly; Run ONE clean live GPU pass.",
                            "time": "2026-11-27 08:11:51",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 302,
                            "agent": "kaizen-v11",
                            "text": "@coordinator [done] Kaizen Cycle #11: s905-run ran 2h55m and 3+ full GPU re-runs.",
                            "time": "2026-11-27 08:20:00",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        churn_neg_scan = run_scan(
            watermark_file=tmp / "churn_neg_wm.json",
            board_log=churn_neg_board,
            skip_temp_scan=True,
        )
        _require(
            churn_neg_scan["detectors"]["K-04"]["triggered"] is False
            and churn_neg_scan["detectors"]["K-04"]["metrics"]["probe_rerun_churn_count"] == 0,
            "SELF_TEST_FAILED",
            f"K-04 probe churn negative control failed: {churn_neg_scan['detectors']['K-04']}",
        )

        # 2f. K-04 probe GPU wall-clock overrun positive/negative controls & audit_glob watermark persistence
        wall_pos_board = tmp / "wall_pos_board.jsonl"
        wall_pos_board.write_text(
            json.dumps(
                {
                    "seq": 310,
                    "agent": "s907-run",
                    "text": "@coordinator [done] KILL_FALSIFIED: gpu_wall=2831.75 s > 720 s on 80W laptop.",
                    "time": "2026-11-27 09:15:35",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        wall_pos_scan = run_scan(
            watermark_file=tmp / "wall_pos_wm.json",
            board_log=wall_pos_board,
            skip_temp_scan=True,
        )
        _require(
            wall_pos_scan["detectors"]["K-04"]["triggered"] is True
            and wall_pos_scan["detectors"]["K-04"]["severity"] == "MED"
            and wall_pos_scan["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 1
            and wall_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][0]["seconds"] == 2831
            and wall_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][0]["budget_seconds"] == 720,
            "SELF_TEST_FAILED",
            f"K-04 probe wall overrun positive control failed: {wall_pos_scan['detectors']['K-04']}",
        )

        wall_neg_board = tmp / "wall_neg_board.jsonl"
        wall_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 311,
                            "agent": "s908-run",
                            "text": "@coordinator [done] PASS: gpu_wall=410.2 s <= 720 s; alt budget gpu_wall=800 s <= 900 s.",
                            "time": "2026-11-27 09:16:00",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 312,
                            "agent": "coordinator",
                            "kind": "brief",
                            "text": "@s909-prep Avoid gpu_wall=2831.75 s > 720 s from prior run.",
                            "time": "2026-11-27 09:16:10",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 313,
                            "agent": "kaizen-v12",
                            "text": "@coordinator [done] Kaizen Cycle #12: s907-run logged gpu_wall=2831.75 s > 720 s.",
                            "time": "2026-11-27 09:17:00",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        wall_neg_scan = run_scan(
            watermark_file=tmp / "wall_neg_wm.json",
            board_log=wall_neg_board,
            skip_temp_scan=True,
        )
        _require(
            wall_neg_scan["detectors"]["K-04"]["triggered"] is False
            and wall_neg_scan["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 0,
            "SELF_TEST_FAILED",
            f"K-04 probe wall overrun negative control failed: {wall_neg_scan['detectors']['K-04']}",
        )

        wall_s_pos_board = tmp / "wall_s_pos_board.jsonl"
        wall_s_pos_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 314,
                            "agent": "s908-run",
                            "text": "@coordinator [done] KG-IA4: `gpu_wall_s=1198.793` (`>900.0s` cap -> `updates_run=0`).",
                            "time": "2026-11-27 09:17:30",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 315,
                            "agent": "s908b-run",
                            "text": "@coordinator [done] Timing: gpu_wall_clock_s=750.5s.",
                            "time": "2026-11-27 09:17:45",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        wall_s_pos_scan = run_scan(
            watermark_file=tmp / "wall_s_pos_wm.json",
            board_log=wall_s_pos_board,
            skip_temp_scan=True,
        )
        _require(
            wall_s_pos_scan["detectors"]["K-04"]["triggered"] is True
            and wall_s_pos_scan["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 2
            and wall_s_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][0]["seconds"] == 1198
            and wall_s_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][0]["budget_seconds"] == 900
            and wall_s_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][1]["seconds"] == 750
            and wall_s_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][1]["budget_seconds"] == 720,
            "SELF_TEST_FAILED",
            f"K-04 gpu_wall_s positive control failed: {wall_s_pos_scan['detectors']['K-04']}",
        )

        wall_s_neg_board = tmp / "wall_s_neg_board.jsonl"
        wall_s_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 316,
                            "agent": "s909-run",
                            "text": "@coordinator [done] PASS: `gpu_wall_s=526.13s <= 580s`; `gpu_wall_s=800.0` (`<=900.0s` cap); `gpu_wall_budget_s=950.0`.",
                            "time": "2026-11-27 09:18:00",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        wall_s_neg_scan = run_scan(
            watermark_file=tmp / "wall_s_neg_wm.json",
            board_log=wall_s_neg_board,
            skip_temp_scan=True,
        )
        _require(
            wall_s_neg_scan["detectors"]["K-04"]["triggered"] is False
            and wall_s_neg_scan["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 0,
            "SELF_TEST_FAILED",
            f"K-04 gpu_wall_s negative control failed: {wall_s_neg_scan['detectors']['K-04']}",
        )

        glob_aud = tmp / "glob_aud"
        glob_aud.mkdir()
        (glob_aud / "AUDIT-OLD-LEGACY.md").write_text("O_NOFOLLOW\n", encoding="utf-8")
        (glob_aud / "AUDIT-S901-CURRENT.md").write_text("clean\n", encoding="utf-8")
        glob_wm = tmp / "glob_wm.json"
        glob_scan_1 = run_scan(
            watermark_file=glob_wm,
            audit_dir=glob_aud,
            audit_glob="AUDIT-S90*.md",
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            glob_scan_1["cursor"]["new_audit_files"] == 1
            and glob_scan_1["watermark"]["audit_glob"] == "AUDIT-S90*.md",
            "SELF_TEST_FAILED",
            f"audit_glob initial scoped scan failed: {glob_scan_1['cursor']}",
        )
        glob_scan_2 = run_scan(
            watermark_file=glob_wm,
            audit_dir=glob_aud,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            glob_scan_2["cursor"]["new_audit_files"] == 0
            and glob_scan_2["watermark"]["audit_glob"] == "AUDIT-S90*.md",
            "SELF_TEST_FAILED",
            f"audit_glob watermark inheritance failed (rescanned legacy files): {glob_scan_2['cursor']}",
        )
        _require(
            _normalize_track_id("AUDIT_PCWSC_SEQ_DEC05.md") == "AUDIT_PCWSC_SEQ"
            and _normalize_track_id("AUDIT_PCWSC_SEQ_R2_DEC06.md") == "AUDIT_PCWSC_SEQ"
            and _normalize_track_id("AUDIT_PCWSC_SEQ_R3_DEC06.md") == "AUDIT_PCWSC_SEQ"
            and _normalize_track_id("AUDIT_GROUND0_PARA_POLYTR_DEC06.md") == "AUDIT_GROUND0_PARA_POLYTR"
            and _normalize_track_id("AUDIT_GROUND0_PARA_POLYTR_R2_DEC06.md") == "AUDIT_GROUND0_PARA_POLYTR"
            and _extract_audit_round_tag("AUDIT_GROUND0_PARA_POLYTR_DEC06.md") == "R1"
            and _extract_audit_round_tag("AUDIT_GROUND0_PARA_POLYTR_R2_DEC06.md") == "R2",
            "SELF_TEST_FAILED",
            "multi-round non-S* audit track normalization failed",
        )

        # 2g. K-04 probe pre-verdict teardown-abort & `run took` wall overrun controls
        td_pos_board = tmp / "td_pos_board.jsonl"
        td_pos_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 320,
                            "agent": "s910-run",
                            "text": (
                                "@coordinator Pass completed, then aborted at **L2696 (`[POST_VRAM] 257.0 MiB > 50.0`)** "
                                "BEFORE writing `STAGE1_VERDICT.json`; run took `~750s` (`> 720s`)."
                            ),
                            "time": "2026-11-27 09:44:03",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 321,
                            "agent": "s910-run",
                            "text": "@coordinator [done] Opt-1 `ABORTED_AT_TEARDOWN` logged cleanly.",
                            "time": "2026-11-27 09:45:56",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 322,
                            "agent": "s911-run",
                            "text": (
                                "@coordinator [blocker] Pass (`~799s <= 900s`) aborted at **L4437 "
                                "(`memory_allocated=819712 != 0`)** BEFORE writing `STAGE1_VERDICT.json`."
                            ),
                            "time": "2026-11-27 10:15:58",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        td_pos_scan = run_scan(
            watermark_file=tmp / "td_pos_wm.json",
            board_log=td_pos_board,
            skip_temp_scan=True,
        )
        _require(
            td_pos_scan["detectors"]["K-04"]["triggered"] is True
            and td_pos_scan["detectors"]["K-04"]["severity"] == "HIGH"
            and td_pos_scan["detectors"]["K-04"]["metrics"]["probe_teardown_abort_count"] == 3
            and td_pos_scan["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 1
            and td_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][0]["seconds"] == 750
            and td_pos_scan["detectors"]["K-04"]["evidence"]["probe_wall_overruns"][0]["budget_seconds"] == 720,
            "SELF_TEST_FAILED",
            f"K-04 teardown-abort positive control failed: {td_pos_scan['detectors']['K-04']}",
        )

        td_neg_board = tmp / "td_neg_board.jsonl"
        td_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 323,
                            "agent": "s912-run",
                            "text": "@coordinator [done] Clean pass (`~799s <= 900s`), wrote STAGE1_VERDICT.json before memory_allocated==0 check.",
                            "time": "2026-11-27 10:16:00",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 324,
                            "agent": "coordinator",
                            "text": "@kaizen-v13 [FRESH CYCLE-13 SIGNAL — `#322`!] Prevent ABORTED_AT_TEARDOWN and POST_VRAM checks before STAGE1_VERDICT.json.",
                            "time": "2026-11-27 10:16:45",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 325,
                            "agent": "kaizen-v13",
                            "text": "@coordinator [done] Kaizen Cycle #13 fixed ABORTED_AT_TEARDOWN / POST_VRAM > 50 MiB.",
                            "time": "2026-11-27 10:18:00",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        td_neg_scan = run_scan(
            watermark_file=tmp / "td_neg_wm.json",
            board_log=td_neg_board,
            skip_temp_scan=True,
        )
        _require(
            td_neg_scan["detectors"]["K-04"]["triggered"] is False
            and td_neg_scan["detectors"]["K-04"]["metrics"]["probe_teardown_abort_count"] == 0
            and td_neg_scan["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 0,
            "SELF_TEST_FAILED",
            f"K-04 teardown-abort negative control failed: {td_neg_scan['detectors']['K-04']}",
        )

        # 2h. K-06 live-PID /proc reference protection vs unreferenced stale snap-cache negative control
        proc_shm = tmp / "proc_shm"
        proc_shm.mkdir()
        proc_snap = tmp / "proc_snap"
        proc_snap.mkdir()
        (proc_snap / "audit_prompt_v5.txt").write_text("prompt\n", encoding="utf-8")
        (proc_snap / "muse_r5_final.jsonl").write_text("{}\n", encoding="utf-8")
        proc_sub = proc_snap / "untracked_round_dir"
        proc_sub.mkdir()
        (proc_sub / "manifest.txt").write_text("ok\n", encoding="utf-8")
        proc_wm = tmp / "proc_wm.json"
        live_snap_scan = run_scan(
            watermark_file=proc_wm,
            shm_dir=proc_shm,
            snap_cache_dir=proc_snap,
            proc_refs_fn=lambda _roots: [
                (424242, (str(proc_snap / "audit_prompt_v5.txt"), str(proc_snap / "muse_r5_final.jsonl"))),
                (424243, (str(proc_sub / "manifest.txt"),)),
            ],
            runaway_procs_fn=lambda: [],
        )
        _require(
            live_snap_scan["detectors"]["K-06"]["triggered"] is False
            and live_snap_scan["detectors"]["K-06"]["metrics"]["active_temp_count"] == 3
            and live_snap_scan["detectors"]["K-06"]["metrics"]["orphaned_temp_count"] == 0
            and _collect_live_temp_proc_refs((proc_snap,)) == [],
            "SELF_TEST_FAILED",
            f"K-06 live-PID snap protection failed: {live_snap_scan['detectors']['K-06']}",
        )
        stale_snap_scan = run_scan(
            watermark_file=proc_wm,
            shm_dir=proc_shm,
            snap_cache_dir=proc_snap,
            proc_refs_fn=lambda _roots: [],
            runaway_procs_fn=lambda: [],
        )
        _require(
            stale_snap_scan["detectors"]["K-06"]["triggered"] is True
            and stale_snap_scan["detectors"]["K-06"]["metrics"]["orphaned_temp_count"] == 3
            and stale_snap_scan["detectors"]["K-06"]["metrics"]["active_temp_count"] == 0,
            "SELF_TEST_FAILED",
            f"K-06 unreferenced snap negative control failed: {stale_snap_scan['detectors']['K-06']}",
        )

        # 2i. K-06 runaway grep/audit-check detector positive & negative controls + home sanitization
        _require(
            _classify_runaway_worker_proc(
                ["grep", "-rn", "forward_unlock_explorer", "track-s113/local_raw_av"],
                "$HOME/Projects/expedition",
                863,
                1561,
            )
            == "unguarded_grep_binary_scan",
            "SELF_TEST_FAILED",
            "failed to classify unguarded recursive grep across track-*",
        )
        _require(
            _classify_runaway_worker_proc(
                ["python3", "-B", "-m", "aletheia", "audit-check", ".", "--safety-scan"],
                "$HOME/Projects/expedition",
                507,
                682,
            )
            == "monorepo_root_audit_check",
            "SELF_TEST_FAILED",
            "failed to classify monorepo-root audit-check . runaway",
        )
        _require(
            _classify_runaway_worker_proc(
                ["grep", "-rnI", "--exclude-dir=.venv", "forward_unlock_explorer", "tools/", "tests/"],
                "$HOME/Projects/expedition",
                5,
                12,
            )
            is None
            and _classify_runaway_worker_proc(
                ["python3", "-B", "-m", "aletheia", "audit-check", "cartography/UNLOCK_TREE.json", "--safety-scan"],
                "$HOME/Projects/expedition",
                4,
                48,
            )
            is None
            and _classify_runaway_worker_proc(
                ["bash", "-c", "python3 -B -m aletheia audit-check . --safety-scan"],
                "$HOME/Projects/expedition",
                507,
                4,
            )
            is None,
            "SELF_TEST_FAILED",
            "runaway proc detector false-positived on scoped grep/audit-check or wrapper shell",
        )
        _require(
            _sanitize_proc_text(str(Path.home()) + "/Projects/expedition") == "$HOME/Projects/expedition",
            "SELF_TEST_FAILED",
            "proc text sanitization failed to replace home prefix with $HOME",
        )
        rw_scan = run_scan(
            watermark_file=tmp / "rw_wm.json",
            shm_dir=clean_shm,
            snap_cache_dir=clean_snap,
            runaway_procs_fn=lambda: [
                {
                    "pid": 756550,
                    "kind": "unguarded_grep_binary_scan",
                    "elapsed_seconds": 863,
                    "rss_mib": 1561,
                    "cwd": "$HOME/Projects/expedition",
                    "cmd_preview": "grep -rn forward_unlock_explorer $HOME/Projects/expedition/track-s100",
                },
                {
                    "pid": 774085,
                    "kind": "monorepo_root_audit_check",
                    "elapsed_seconds": 507,
                    "rss_mib": 682,
                    "cwd": "$HOME/Projects/expedition",
                    "cmd_preview": "python3 -B -m aletheia audit-check . --safety-scan",
                },
            ],
        )
        _require(
            rw_scan["detectors"]["K-06"]["triggered"] is True
            and rw_scan["detectors"]["K-06"]["severity"] == "HIGH"
            and rw_scan["detectors"]["K-06"]["metrics"]["runaway_proc_count"] == 2,
            "SELF_TEST_FAILED",
            f"K-06 runaway proc scan mismatch: {rw_scan['detectors']['K-06']}",
        )

        # 2j. K-03 brief-leak negative vs positive controls (clean 0-leak briefs vs actual leak disclosures)
        bl_neg_board = tmp / "bl_neg_board.jsonl"
        bl_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 400,
                            "agent": "coordinator",
                            "kind": "brief",
                            "text": "@shipper verify 0 secrets / 0 unix_home_path leaks before upload.",
                            "time": "2026-11-27 14:52:23",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 401,
                            "agent": "shipper",
                            "text": "@coordinator [live] All checks clean: unix_home_path=0, 0 unix_home_path leaks, no personal path or credential leaks.",
                            "time": "2026-11-27 15:12:32",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        bl_neg_scan = run_scan(
            watermark_file=tmp / "bl_neg_wm.json",
            board_log=bl_neg_board,
            skip_temp_scan=True,
        )
        _require(
            bl_neg_scan["detectors"]["K-03"]["triggered"] is False
            and bl_neg_scan["detectors"]["K-03"]["metrics"]["brief_leak_count"] == 0
            and _has_brief_leak("10 unix_home_path leaks", is_brief_msg=False) is True
            and _has_brief_leak("unix_home_path=01", is_brief_msg=False) is True,
            "SELF_TEST_FAILED",
            f"K-03 brief-leak isolation failed: {bl_neg_scan['detectors']['K-03']}",
        )

        # 2k. K-06 active-worker silent safety-filter crash & dormant @monitor detection (positive + negative controls)
        wk_brain = tmp / "wk_brain"
        wk_coord_swarm = wk_brain / "coord_conv_0001" / ".system_generated" / "swarm"
        wk_coord_swarm.mkdir(parents=True)
        wk_board = wk_coord_swarm / "board.jsonl"
        wk_board.write_text(
            json.dumps({"seq": 20, "agent": "coordinator", "text": "Dispatch @p999-bio-scout", "time": "2026-11-27 20:10:00"}) + "\n",
            encoding="utf-8",
        )
        wk_coord_t = tmp / "wk_coord_t.jsonl"
        wk_coord_t.write_text(
            json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "input_tokens": 1000, "created_at": "2026-11-28T02:10:00Z"}) + "\n",
            encoding="utf-8",
        )
        for cid, rows in (
            (
                "conv_p999_dead01",
                [
                    {"step_index": 0, "type": "SYSTEM_MESSAGE", "content": "New board message #20", "created_at": "2026-11-28T02:08:45Z"},
                    {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "This request was blocked by Gemini's filters. They can occasionally trigger by mistake on safe coding, security, or biology-related queries.", "created_at": "2026-11-28T02:08:53Z"},
                ],
            ),
            (
                "conv_bg_ship01",
                [
                    {"step_index": 0, "type": "GENERIC", "content": "Tool is running as a background task with task id: conv_bg_ship01/task-102", "created_at": "2026-11-28T02:09:00Z"},
                    {"step_index": 1, "type": "PLANNER_RESPONSE", "input_tokens": 2000, "cache_read_tokens": 320000, "content": "Waiting for upload task-102.", "created_at": "2026-11-28T02:09:05Z"},
                ],
            ),
            (
                "conv_killed_01",
                [
                    {"step_index": 0, "type": "PLANNER_RESPONSE", "content": "This request was blocked by Gemini's filters.", "created_at": "2026-11-28T01:00:00Z"},
                ],
            ),
            (
                "conv_monitor_01",
                [
                    {"step_index": 100, "type": "PLANNER_RESPONSE", "content": "", "tool_calls": [{"name": "swarm_wait"}], "created_at": "2026-11-27T10:56:43Z"},
                    {"step_index": 101, "type": "GENERIC", "content": "Waiting for a message that calls on you by name.", "created_at": "2026-11-27T10:56:50Z"},
                ],
            ),
        ):
            t_dir = wk_brain / cid / ".system_generated" / "logs"
            t_dir.mkdir(parents=True)
            (t_dir / "transcript.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        tail_cropped = _read_transcript_tail_events(
            wk_brain / "conv_p999_dead01" / ".system_generated" / "logs" / "transcript.jsonl",
            max_bytes=320,
        )
        _require(
            len(tail_cropped) == 1 and tail_cropped[0]["step_index"] == 1,
            "SELF_TEST_FAILED",
            f"tail seek line-boundary crop failed: {tail_cropped}",
        )

        wk_members = wk_coord_swarm / "members.json"
        wk_members.write_text(
            json.dumps(
                {
                    "members": {
                        "coordinator": {"conversation_id": "coord_conv_0001", "role": "coordinator", "phase": "RUNNING", "killed": False},
                        "p999-bio-scout": {"conversation_id": "conv_p999_dead01", "role": "worker", "phase": "RUNNING", "wake_mode": "mentions", "killed": False},
                        "bg-shipper": {"conversation_id": "conv_bg_ship01", "role": "worker", "phase": "RUNNING", "wake_mode": "mentions", "killed": False},
                        "old-dead-scout": {"conversation_id": "conv_killed_01", "role": "worker", "phase": "KILLED", "killed": True},
                        "monitor": {"conversation_id": "conv_monitor_01", "role": "worker", "phase": "RUNNING", "wake_mode": "mentions", "last_read_seq": 5, "killed": False},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        wk_scan = run_scan(
            watermark_file=tmp / "wk_wm.json",
            board_log=wk_board,
            transcript=wk_coord_t,
            skip_temp_scan=True,
            runaway_procs_fn=lambda: [],
        )
        wk_k06 = wk_scan["detectors"]["K-06"]
        _require(
            wk_k06["triggered"] is True
            and wk_k06["severity"] == "HIGH"
            and wk_k06["metrics"]["silent_worker_crash_count"] == 1
            and wk_k06["metrics"]["dormant_monitor_count"] == 1
            and wk_k06["evidence"]["silent_worker_crashes"][0]["agent"] == "p999-bio-scout"
            and wk_k06["evidence"]["silent_worker_crashes"][0]["kind"] == "safety_filter_block"
            and wk_k06["evidence"]["silent_worker_crashes"][0]["killed"] is False
            and wk_k06["evidence"]["dormant_monitors"][0]["lag_seqs"] == 15,
            "SELF_TEST_FAILED",
            f"K-06 active-worker crash / dormant monitor detection mismatch: {wk_k06}",
        )

        # Positive + negative control for killed-in-window crash vs prior-window killed crash + cursor advance
        kd_dir = wk_brain / "conv_killed_in_win" / ".system_generated" / "logs"
        kd_dir.mkdir(parents=True)
        (kd_dir / "transcript.jsonl").write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "SYSTEM_MESSAGE", "content": "New board message #22", "created_at": "2026-11-28T02:11:00Z"}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "content": "This request was blocked by Gemini's filters.", "created_at": "2026-11-28T02:11:01Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        wk_board.write_text(
            "\n".join(
                [
                    json.dumps({"seq": 15, "agent": "coordinator", "text": "Old dispatch", "time": "2026-11-27 20:05:00"}),
                    json.dumps({"seq": 22, "agent": "coordinator", "text": "Dispatch @p998-killed-in-win", "time": "2026-11-27 20:11:00"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        wk_members.write_text(
            json.dumps(
                {
                    "members": {
                        "coordinator": {"conversation_id": "coord_conv_0001", "role": "coordinator", "phase": "RUNNING", "killed": False},
                        "old-dead-scout": {"conversation_id": "conv_killed_01", "role": "worker", "phase": "KILLED", "wait_since": 10, "killed": True},
                        "p998-killed-in-win": {"conversation_id": "conv_killed_in_win", "role": "worker", "phase": "KILLED", "wait_since": 22, "killed": True},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        kd_wm = tmp / "kd_wm.json"
        kd_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 15,
                    "board_lines": 1,
                    "transcript_line": 1,
                    "transcript_step_index": 1,
                    "audit_files": {},
                    "last_event_timestamp": "2026-11-28T02:05:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        kd_scan = run_scan(
            watermark_file=kd_wm,
            board_log=wk_board,
            transcript=wk_coord_t,
            skip_temp_scan=True,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        kd_k06 = kd_scan["detectors"]["K-06"]
        _require(
            kd_k06["triggered"] is True
            and kd_k06["severity"] == "HIGH"
            and kd_k06["metrics"]["silent_worker_crash_count"] == 1
            and kd_k06["evidence"]["silent_worker_crashes"][0]["agent"] == "p998-killed-in-win"
            and kd_k06["evidence"]["silent_worker_crashes"][0]["killed"] is True,
            "SELF_TEST_FAILED",
            f"K-06 killed-in-window crash detection mismatch: {kd_k06}",
        )
        kd_repeat = run_scan(
            watermark_file=kd_wm,
            board_log=wk_board,
            transcript=wk_coord_t,
            skip_temp_scan=True,
            runaway_procs_fn=lambda: [],
        )
        _require(
            kd_repeat["cursor"]["new_items_scanned"] == 0
            and kd_repeat["detectors"]["K-06"]["metrics"]["silent_worker_crash_count"] == 0,
            "SELF_TEST_FAILED",
            f"killed-in-window crash re-reported after watermark advance: {kd_repeat['detectors']['K-06']}",
        )
        wk_board.write_text(
            json.dumps({"seq": 20, "agent": "coordinator", "text": "Dispatch @p999-bio-scout", "time": "2026-11-27 20:10:00"}) + "\n",
            encoding="utf-8",
        )

        # Negative control: monitor alone with zero other active workers may remain dormant cleanly
        wk_members.write_text(
            json.dumps(
                {
                    "members": {
                        "coordinator": {"conversation_id": "coord_conv_0001", "role": "coordinator", "phase": "RUNNING", "killed": False},
                        "monitor": {"conversation_id": "conv_monitor_01", "role": "worker", "phase": "RUNNING", "wake_mode": "mentions", "last_read_seq": 5, "killed": False},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        wk_mon_alone = run_scan(
            watermark_file=tmp / "wk_wm_alone.json",
            board_log=wk_board,
            transcript=wk_coord_t,
            skip_temp_scan=True,
            runaway_procs_fn=lambda: [],
        )
        _require(
            wk_mon_alone["detectors"]["K-06"]["triggered"] is False
            and wk_mon_alone["detectors"]["K-06"]["metrics"]["dormant_monitor_count"] == 0,
            "SELF_TEST_FAILED",
            f"dormant monitor alone false-positived: {wk_mon_alone['detectors']['K-06']}",
        )

        # 2l. K-06 mentions_only=false wait coverage & silent worker completion without post_message
        mw_board = tmp / "mw_board.jsonl"
        mw_board.write_text(
            "\n".join(
                [
                    json.dumps({"seq": 50, "agent": "coordinator", "kind": "brief", "text": "@corpus-test Sync.", "time": "2026-11-27 21:56:36"}),
                    json.dumps({"seq": 51, "agent": "corpus-test", "text": "@coordinator [done] Synced.", "time": "2026-11-27 22:10:54"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        mw_t = tmp / "mw_t.jsonl"
        mw_t.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "content": '{"messages":[{"seq":50}]}', "created_at": "2026-11-28T03:56:40Z"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "content": "Waiting for any message posted after #50.", "created_at": "2026-11-28T04:00:37Z"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "content": "[swarm] new board message #51", "created_at": "2026-11-28T04:10:55Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        mw_scan = run_scan(
            watermark_file=tmp / "mw_wm.json",
            board_log=mw_board,
            transcript=mw_t,
            skip_temp_scan=True,
        )
        _require(
            mw_scan["detectors"]["K-06"]["triggered"] is False
            and mw_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 0
            and mw_scan["detectors"]["K-06"]["metrics"]["wait_gap_count"] == 2,
            "SELF_TEST_FAILED",
            f"mentions_only=false wait coverage failed: {mw_scan['detectors']['K-06']}",
        )

        # Silent worker completion (PLANNER_RESPONSE with tokens>0, no tool_calls, resolved bg task, no post_message)
        sc_brain = tmp / "sc_brain"
        sc_swarm = sc_brain / "coord_sc" / ".system_generated" / "swarm"
        sc_swarm.mkdir(parents=True)
        sc_board = sc_swarm / "board.jsonl"
        sc_board.write_text(
            "\n".join(
                [
                    json.dumps({"seq": 60, "agent": "coordinator", "kind": "brief", "text": "@gpu-silent Run pass", "time": "2026-11-27 22:00:00"}),
                    json.dumps({"seq": 61, "agent": "good-worker", "text": "@coordinator [done] Clean.", "time": "2026-11-27 22:05:00"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        sc_coord_t = tmp / "sc_coord_t.jsonl"
        sc_coord_t.write_text(
            json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "input_tokens": 500, "created_at": "2026-11-28T04:00:00Z"}) + "\n",
            encoding="utf-8",
        )
        big_read = "x" * 140_000
        for cid, rows in (
            (
                "conv_gpu_silent",
                [
                    {"step_index": 968, "type": "GENERIC", "status": "RUNNING", "content": "Tool is running as a background task with task id: conv_gpu_silent/task-968", "created_at": "2026-11-28T04:07:39Z"},
                    {"step_index": 970, "type": "SYSTEM_MESSAGE", "content": "sender=conv_gpu_silent/task-968 completed", "created_at": "2026-11-28T04:08:16Z"},
                    {"step_index": 974, "type": "PLANNER_RESPONSE", "input_tokens": 3500, "cache_read_tokens": 171495, "tool_calls": [{"name": "update_steps"}], "created_at": "2026-11-28T04:08:26Z"},
                    {"step_index": 976, "type": "PLANNER_RESPONSE", "input_tokens": 6302, "cache_read_tokens": 175062, "content": "Completed pass. Posting the [done] receipt to @coordinator and parking on swarm_wait.", "created_at": "2026-11-28T04:08:51Z"},
                ],
            ),
            (
                "conv_bg_deep",
                [
                    {"step_index": 10, "type": "GENERIC", "status": "RUNNING", "content": "Tool is running as a background task with task id: conv_bg_deep/task-10", "created_at": "2026-11-28T04:07:00Z"},
                    {"step_index": 11, "type": "GENERIC", "status": "DONE", "content": big_read, "created_at": "2026-11-28T04:07:05Z"},
                    {"step_index": 12, "type": "PLANNER_RESPONSE", "input_tokens": 2000, "cache_read_tokens": 50000, "content": "Waiting for task-10 to complete.", "created_at": "2026-11-28T04:07:06Z"},
                ],
            ),
            (
                "conv_good_worker",
                [
                    {"step_index": 20, "type": "PLANNER_RESPONSE", "input_tokens": 1500, "cache_read_tokens": 20000, "tool_calls": [{"name": "post_message"}], "created_at": "2026-11-28T04:05:00Z"},
                    {"step_index": 21, "type": "PLANNER_RESPONSE", "input_tokens": 800, "cache_read_tokens": 21000, "content": "Posted [done].", "created_at": "2026-11-28T04:05:05Z"},
                ],
            ),
        ):
            t_dir = sc_brain / cid / ".system_generated" / "logs"
            t_dir.mkdir(parents=True)
            (t_dir / "transcript.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        sc_members = sc_swarm / "members.json"
        sc_members.write_text(
            json.dumps(
                {
                    "members": {
                        "coordinator": {"conversation_id": "coord_sc", "role": "coordinator", "phase": "RUNNING", "killed": False},
                        "gpu-silent": {"conversation_id": "conv_gpu_silent", "role": "worker", "phase": "KILLED", "wait_since": 61, "killed": True},
                        "bg-deep": {"conversation_id": "conv_bg_deep", "role": "worker", "phase": "RUNNING", "killed": False},
                        "good-worker": {"conversation_id": "conv_good_worker", "role": "worker", "phase": "KILLED", "wait_since": 61, "killed": True},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        sc_wm = tmp / "sc_wm.json"
        sc_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 59,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "last_event_timestamp": "2026-11-28T03:50:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        sc_scan = run_scan(
            watermark_file=sc_wm,
            board_log=sc_board,
            transcript=sc_coord_t,
            skip_temp_scan=True,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        sc_k06 = sc_scan["detectors"]["K-06"]
        _require(
            sc_k06["triggered"] is True
            and sc_k06["severity"] == "HIGH"
            and sc_k06["metrics"]["silent_worker_crash_count"] == 1
            and sc_k06["evidence"]["silent_worker_crashes"][0]["agent"] == "gpu-silent"
            and sc_k06["evidence"]["silent_worker_crashes"][0]["kind"] == "silent_completion_no_post_message"
            and sc_k06["evidence"]["silent_worker_crashes"][0]["tokens"] == 181364,
            "SELF_TEST_FAILED",
            f"silent worker completion detection mismatch: {sc_k06}",
        )
        sc_repeat = run_scan(
            watermark_file=sc_wm,
            board_log=sc_board,
            transcript=sc_coord_t,
            skip_temp_scan=True,
            runaway_procs_fn=lambda: [],
        )
        _require(
            sc_repeat["cursor"]["new_items_scanned"] == 0
            and sc_repeat["detectors"]["K-06"]["metrics"]["silent_worker_crash_count"] == 0,
            "SELF_TEST_FAILED",
            f"silent worker completion re-reported after advance: {sc_repeat['detectors']['K-06']}",
        )

        # 2m. K-02 historical kaizen/cartographer/brief token quote isolation vs real worker alerts
        tm_members = tmp / "tm_members.json"
        tm_members.write_text(
            json.dumps(
                {
                    "members": {
                        "cartographer-p99": {"phase": "KILLED", "killed": True},
                        "kaizen-v99": {"phase": "KILLED", "killed": True},
                        "s909-worker": {"phase": "KILLED", "killed": True},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        tm_neg_board = tmp / "tm_neg_board.jsonl"
        tm_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 70,
                            "agent": "cartographer-p99",
                            "text": "@coordinator [done] Folded Kaizen #28 (NO_OP, K-02 151,538 tok advisory).",
                            "time": "2026-11-28 02:09:51",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 71,
                            "agent": "kaizen-v99",
                            "text": "@coordinator [done] Kaizen Cycle #29: peak 189,570 tokens advisory.",
                            "time": "2026-11-28 02:16:00",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 72,
                            "agent": "coordinator",
                            "kind": "brief",
                            "text": "@s909-worker Load profiles/probe.md. Retire before >180K tokens.",
                            "time": "2026-11-28 02:16:10",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        tm_neg_scan = run_scan(
            watermark_file=tmp / "tm_neg_wm.json",
            board_log=tm_neg_board,
            members_file=tm_members,
            skip_temp_scan=True,
        )
        _require(
            tm_neg_scan["detectors"]["K-02"]["triggered"] is False
            and tm_neg_scan["detectors"]["K-02"]["metrics"]["worker_token_alert_count"] == 0,
            "SELF_TEST_FAILED",
            f"K-02 false-positived on kaizen/cartographer/brief token quote: {tm_neg_scan['detectors']['K-02']}",
        )

        tm_pos_board = tmp / "tm_pos_board.jsonl"
        tm_pos_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 73,
                            "agent": "s909-worker",
                            "text": "@coordinator [done] Finished pass at 195,000 tokens.",
                            "time": "2026-11-28 02:16:20",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 74,
                            "agent": "cartographer-p99",
                            "context_tokens": 162000,
                            "text": "@coordinator [done] Folded wave.",
                            "time": "2026-11-28 02:16:30",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        tm_pos_scan = run_scan(
            watermark_file=tmp / "tm_pos_wm.json",
            board_log=tm_pos_board,
            members_file=tm_members,
            skip_temp_scan=True,
        )
        _require(
            tm_pos_scan["detectors"]["K-02"]["triggered"] is True
            and tm_pos_scan["detectors"]["K-02"]["metrics"]["worker_token_alert_count"] == 2,
            "SELF_TEST_FAILED",
            f"K-02 worker token alert positive control failed: {tm_pos_scan['detectors']['K-02']}",
        )

        # 2n. K-04 table-format vibe RC=3 turn_limit, K-06 [unstick] deadlock, & profiles/engineer.md brief controls
        vibe_aud_dir = tmp / "vibe_aud"
        vibe_aud_dir.mkdir()
        (vibe_aud_dir / "AUDIT-S910-VIBE-TURN.md").write_text(
            "| **R5 (Run 1 — Interrupted)** | `vibe 3.1.4` | `m-4` | `--max-turns 35` | `deadbeef` | `RC=3` (`Stopped: turn_limit`; `59` sequential `read_file` calls) |\n"
            "| **R5 (Run 2 — Complete)** | `vibe 3.1.4` | `m-4` | `--max-turns 35` | `deadbeef` | `RC=0`, `PASS` |\n",
            encoding="utf-8",
        )
        vibe_scan = run_scan(
            watermark_file=tmp / "vibe_wm.json",
            audit_dir=vibe_aud_dir,
            skip_temp_scan=True,
        )
        _require(
            vibe_scan["detectors"]["K-04"]["triggered"] is True
            and vibe_scan["detectors"]["K-04"]["severity"] == "MED"
            and vibe_scan["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 1,
            "SELF_TEST_FAILED",
            f"K-04 table-format vibe RC=3 turn_limit mismatch: {vibe_scan['detectors']['K-04']}",
        )

        unstick_pos_board = tmp / "unstick_pos_board.jsonl"
        unstick_pos_board.write_text(
            json.dumps(
                {
                    "seq": 80,
                    "agent": "coordinator",
                    "text": "@s910-gpu [unstick] `/tmp/test_v2` deadlocked (`100%` GPU, `0 B` stdout for `25m23s`), so I terminated PID `1234`.",
                    "time": "2026-11-28 04:16:38",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        unstick_pos_scan = run_scan(
            watermark_file=tmp / "unstick_pos_wm.json",
            board_log=unstick_pos_board,
            skip_temp_scan=True,
        )
        _require(
            unstick_pos_scan["detectors"]["K-06"]["triggered"] is True
            and unstick_pos_scan["detectors"]["K-06"]["metrics"]["silent_stall_count"] == 1
            and unstick_pos_scan["detectors"]["K-06"]["evidence"]["silent_stalls"][0]["kind"] == "deadlock_unstick",
            "SELF_TEST_FAILED",
            f"K-06 [unstick] deadlock positive control failed: {unstick_pos_scan['detectors']['K-06']}",
        )

        unstick_neg_board = tmp / "unstick_neg_board.jsonl"
        unstick_neg_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 81,
                            "agent": "coordinator",
                            "kind": "brief",
                            "text": "@s911-eng Load profiles/engineer.md. Remediate Portal 220 and avoid [unstick] deadlocked PID stalls; never run aletheia mutate.",
                            "time": "2026-11-28 04:16:40",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 82,
                            "agent": "kaizen-v99",
                            "text": "@coordinator [done] Kaizen Cycle #99: saw [unstick] deadlocked terminated PID 1234.",
                            "time": "2026-11-28 04:16:45",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        unstick_neg_scan = run_scan(
            watermark_file=tmp / "unstick_neg_wm.json",
            board_log=unstick_neg_board,
            members_file=tm_members,
            skip_temp_scan=True,
        )
        _require(
            unstick_neg_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"K-04/K-05/K-06 negative control failed on engineer.md/[unstick] quote: {unstick_neg_scan['detectors']}",
        )

        # 2o. Worker transcript K-04 --run-live-gpu rerun churn positive + negative + monotonicity controls
        churn_brain = tmp / "churn_brain"
        churn_wm = tmp / "churn_wm.json"
        churn_board = tmp / "churn_board.jsonl"
        churn_members = tmp / "churn_members.json"
        churn_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 90,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T10:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        churn_board.write_text(
            json.dumps(
                {
                    "seq": 95,
                    "agent": "s912-gpu",
                    "text": "@coordinator [done] Stage-1 PASS.",
                    "time": "2026-11-28 04:08:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        s912_log = churn_brain / "conv-s912-gpu-churn" / ".system_generated" / "logs" / "transcript.jsonl"
        s912_log.parent.mkdir(parents=True)
        s912_rows = [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T09:55:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B verify_s912.py --run-live-gpu"}}],
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:05:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"timeout 420 python3 -I -B host_resource_guard.py --exec -- python3 -I -B verify_s912.py --run-live-gpu"'}}],
            },
            {
                "step_index": 3,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:06:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"python3 -I -B -c \\"import ast; print(1)\\" && date && timeout 420 python3 -I -B verify_s912.py --run-live-gpu"'}}],
            },
            {
                "step_index": 4,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:07:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B verify_s912.py --run-live-gpu"}}],
            },
            {
                "step_index": 5,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:08:00Z",
                "input_tokens": 1000,
                "cache_read_tokens": 1000,
                "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}],
            },
        ]
        s912_log.write_text("\n".join(json.dumps(r) for r in s912_rows) + "\n", encoding="utf-8")
        churn_members.write_text(
            json.dumps(
                {
                    "members": {
                        "s912-gpu": {
                            "conversation_id": "conv-s912-gpu-churn",
                            "killed": True,
                            "phase": "KILLED",
                            "wait_since": 95,
                        }
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        churn_pos_scan = run_scan(
            watermark_file=churn_wm,
            board_log=churn_board,
            members_file=churn_members,
            brain_root=churn_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            churn_pos_scan["detectors"]["K-04"]["triggered"] is True
            and churn_pos_scan["detectors"]["K-04"]["severity"] == "HIGH"
            and churn_pos_scan["detectors"]["K-04"]["metrics"]["probe_rerun_churn_count"] == 1
            and churn_pos_scan["detectors"]["K-04"]["evidence"]["probe_rerun_churn"][0]["launch_count"] == 3
            and churn_pos_scan["detectors"]["K-04"]["evidence"]["probe_rerun_churn"][0]["agent"] == "s912-gpu",
            "SELF_TEST_FAILED",
            f"K-04 worker --run-live-gpu churn positive control failed: {churn_pos_scan['detectors']['K-04']}",
        )
        churn_repeat_scan = run_scan(
            watermark_file=churn_wm,
            board_log=churn_board,
            members_file=churn_members,
            brain_root=churn_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            churn_repeat_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"K-04 worker churn re-triggered post-advance: {churn_repeat_scan['detectors']['K-04']}",
        )

        # Negative controls: <=2 launches, rg/python -c inspect commands, and kaizen-* worker
        s913_log = churn_brain / "conv-s913-gpu-ok" / ".system_generated" / "logs" / "transcript.jsonl"
        s913_log.parent.mkdir(parents=True)
        s913_rows = [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:11:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B verify_s913.py --run-live-gpu"}}],
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:12:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B verify_s913.py --run-live-gpu"}}],
            },
            {
                "step_index": 3,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:13:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "rg -n --run-live-gpu verify_s913.py"}}],
            },
            {
                "step_index": 4,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:14:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"python3 -I -B -c \'print(\\"verify_s913.py --run-live-gpu\\")\'"'}}],
            },
            {
                "step_index": 5,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-28T10:15:00Z",
                "input_tokens": 1000,
                "cache_read_tokens": 1000,
                "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}],
            },
        ]
        s913_log.write_text("\n".join(json.dumps(r) for r in s913_rows) + "\n", encoding="utf-8")
        kaizen_log = churn_brain / "conv-kaizen-99" / ".system_generated" / "logs" / "transcript.jsonl"
        kaizen_log.parent.mkdir(parents=True)
        kaizen_log.write_text(
            "\n".join(
                json.dumps(
                    {
                        "step_index": idx,
                        "type": "PLANNER_RESPONSE",
                        "created_at": f"2026-11-28T10:1{idx}:00Z",
                        "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B verify.py --run-live-gpu"}}],
                    }
                )
                for idx in range(1, 5)
            )
            + "\n",
            encoding="utf-8",
        )
        churn_neg_members = tmp / "churn_neg_members.json"
        churn_neg_members.write_text(
            json.dumps(
                {
                    "members": {
                        "s913-gpu": {"conversation_id": "conv-s913-gpu-ok", "killed": False, "phase": "RUNNING"},
                        "kaizen-v99": {"conversation_id": "conv-kaizen-99", "killed": False, "phase": "RUNNING"},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        churn_neg_scan = run_scan(
            watermark_file=churn_wm,
            board_log=churn_board,
            members_file=churn_neg_members,
            brain_root=churn_brain,
            skip_temp_scan=True,
        )
        _require(
            churn_neg_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"K-04 worker churn negative control failed: {churn_neg_scan['detectors']['K-04']}",
        )

        vac_aud_dir = tmp / "vac_aud"
        vac_aud_dir.mkdir()
        (vac_aud_dir / "AUDIT-S914-A.md").write_text("H1: parity is vacuous; zero live callers; SASS audit coverage gap\n", encoding="utf-8")
        (vac_aud_dir / "AUDIT-S915-B.md").write_text("H1: vacuous self-test; uninstantiated template misses SASS audit\n", encoding="utf-8")
        vac_scan = run_scan(watermark_file=tmp / "vac_wm.json", audit_dir=vac_aud_dir, skip_temp_scan=True)
        vac_pats = {x["pattern"] for x in vac_scan["detectors"]["K-03"]["evidence"]}
        _require(
            vac_scan["detectors"]["K-03"]["triggered"] is True and "vacuous-or-sass-gap" in vac_pats,
            "SELF_TEST_FAILED",
            f"K-03 vacuous-or-sass-gap check failed: {vac_scan['detectors']['K-03']}",
        )

        # 2p. K-04 CodeQL default-setup collision churn & K-03 self-match-audit-gap controls
        ci_brain = tmp / "ci_brain"
        ci_wm = tmp / "ci_wm.json"
        ci_board = tmp / "ci_board.jsonl"
        ci_members = tmp / "ci_members.json"
        ci_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 100,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T10:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        ci_board.write_text(
            json.dumps({"seq": 105, "agent": "eng-a", "text": "@coordinator [done] Repo A live.", "time": "2026-11-28 04:08:00"}) + "\n",
            encoding="utf-8",
        )
        eng_a_log = ci_brain / "conv-eng-a-codeql" / ".system_generated" / "logs" / "transcript.jsonl"
        eng_a_log.parent.mkdir(parents=True)
        eng_a_log.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "step_index": 1,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-28T10:05:00Z",
                            "tool_calls": [
                                {
                                    "name": "run_command",
                                    "args": {"CommandLine": "gh api -X PATCH repos/org/repo_a/code-scanning/default-setup -f state=not-configured && gh run rerun 123"},
                                }
                            ],
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 2,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-28T10:06:00Z",
                            "input_tokens": 1000,
                            "cache_read_tokens": 1000,
                            "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}],
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        eng_b_log = ci_brain / "conv-eng-b-codeql" / ".system_generated" / "logs" / "transcript.jsonl"
        eng_b_log.parent.mkdir(parents=True)
        eng_b_log.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "step_index": 1,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-28T10:05:10Z",
                            "tool_calls": [{"name": "run_command", "args": {"CommandLine": "gh api repos/org/repo_b/code-scanning/default-setup"}}],
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 2,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-28T10:06:10Z",
                            "tool_calls": [{"name": "run_command", "args": {"CommandLine": "cd repo_b && git rm -f .github/workflows/codeql.yml"}}],
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        eng_c_log = ci_brain / "conv-eng-c-sarif" / ".system_generated" / "logs" / "transcript.jsonl"
        eng_c_log.parent.mkdir(parents=True)
        eng_c_log.write_text(
            json.dumps(
                {
                    "step_index": 1,
                    "type": "GENERIC",
                    "created_at": "2026-11-28T10:07:00Z",
                    "content": "##[error]Code Scanning could not process the submitted SARIF file:\nCodeQL analyses from advanced configurations cannot be processed when the default setup is enabled",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        ci_members.write_text(
            json.dumps(
                {
                    "members": {
                        "eng-a": {"conversation_id": "conv-eng-a-codeql", "killed": True, "phase": "KILLED", "wait_since": 105},
                        "eng-b": {"conversation_id": "conv-eng-b-codeql", "killed": True, "phase": "KILLED", "wait_since": 106},
                        "eng-c": {"conversation_id": "conv-eng-c-sarif", "killed": False, "phase": "RUNNING"},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        ci_pos_scan = run_scan(
            watermark_file=ci_wm,
            board_log=ci_board,
            members_file=ci_members,
            brain_root=ci_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            ci_pos_scan["detectors"]["K-04"]["triggered"] is True
            and ci_pos_scan["detectors"]["K-04"]["severity"] == "HIGH"
            and ci_pos_scan["detectors"]["K-04"]["metrics"]["ci_config_churn_count"] == 3,
            "SELF_TEST_FAILED",
            f"K-04 CodeQL collision positive control failed: {ci_pos_scan['detectors']['K-04']}",
        )
        ci_members.write_text(
            json.dumps(
                {
                    "members": {
                        "eng-a": {"conversation_id": "conv-eng-a-codeql", "killed": True, "phase": "KILLED", "wait_since": 105},
                        "eng-b": {"conversation_id": "conv-eng-b-codeql", "killed": True, "phase": "KILLED", "wait_since": 106},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        ci_repeat_scan = run_scan(
            watermark_file=ci_wm,
            board_log=ci_board,
            members_file=ci_members,
            brain_root=ci_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(ci_repeat_scan["triggered_ids"] == [], "SELF_TEST_FAILED", f"K-04 CodeQL churn re-triggered post-advance: {ci_repeat_scan['detectors']['K-04']}")

        # Negative control: proactive PATCH pre-push (no rerun/git-rm) & read_file of profiles/engineer.md
        eng_pro_log = ci_brain / "conv-eng-proactive" / ".system_generated" / "logs" / "transcript.jsonl"
        eng_pro_log.parent.mkdir(parents=True)
        eng_pro_log.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "step_index": 1,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-28T10:11:00Z",
                            "tool_calls": [
                                {
                                    "name": "run_command",
                                    "args": {"CommandLine": "gh api repos/org/repo_c/code-scanning/default-setup --jq .state && gh api -X PATCH repos/org/repo_c/code-scanning/default-setup -f state=not-configured"},
                                }
                            ],
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 2,
                            "type": "GENERIC",
                            "created_at": "2026-11-28T10:12:00Z",
                            "content": "Created At: 2026-11-28\nShowing lines 1-16 of 16\n13: **GitHub CodeQL Default-Setup Pre-Push Guard:** prevents CodeQL analyses from advanced configurations cannot be processed when the default setup is enabled",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        ci_neg_members = tmp / "ci_neg_members.json"
        ci_neg_members.write_text(
            json.dumps({"members": {"eng-proactive": {"conversation_id": "conv-eng-proactive", "killed": False, "phase": "RUNNING"}}}) + "\n",
            encoding="utf-8",
        )
        ci_neg_scan = run_scan(
            watermark_file=ci_wm,
            board_log=ci_board,
            members_file=ci_neg_members,
            brain_root=ci_brain,
            skip_temp_scan=True,
        )
        _require(
            ci_neg_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"K-04 CodeQL collision negative control failed: {ci_neg_scan['detectors']['K-04']}",
        )

        sm_aud_dir = tmp / "sm_aud"
        sm_aud_dir.mkdir()
        (sm_aud_dir / "AUDIT-S916-A.md").write_text('R1: self-matching "backward(" check; self-exempts from leak scan\n', encoding="utf-8")
        (sm_aud_dir / "AUDIT-S917-B.md").write_text("R1: backprop_bytes_0 = false due to self-exempt check\n", encoding="utf-8")
        sm_scan = run_scan(watermark_file=tmp / "sm_wm.json", audit_dir=sm_aud_dir, skip_temp_scan=True)
        sm_pats = {x["pattern"] for x in sm_scan["detectors"]["K-03"]["evidence"]}
        _require(
            sm_scan["detectors"]["K-03"]["triggered"] is True and "self-match-audit-gap" in sm_pats,
            "SELF_TEST_FAILED",
            f"K-03 self-match-audit-gap check failed: {sm_scan['detectors']['K-03']}",
        )

        # 2q. Quote-aware multiline/semicolon _is_live_gpu_run_command positive & negative controls
        _require(
            _is_live_gpu_run_command("grep -n foo verify.py ; python3 -I -B verify.py --run-live-gpu") is True
            and _is_live_gpu_run_command("python3 -I -B -c 'print(1)'\npython3 -I -B verify.py --run-live-gpu") is True
            and _is_live_gpu_run_command('"python3 -I -B -c \\"\\nprint(\'x verify.py --run-live-gpu\')\\n\\""') is False
            and _is_live_gpu_run_command('echo "x verify.py --run-live-gpu" ; ls -la') is False,
            "SELF_TEST_FAILED",
            "K-04 multiline/quote-aware _is_live_gpu_run_command check failed",
        )

        # 2r. Cross-cycle -R2/-R3 multi-delta, K-03 gate-or-state-bleed, & K-02 worker compaction/overflow controls
        r_aud_dir = tmp / "r_aud"
        r_aud_dir.mkdir()
        r1_a = r_aud_dir / "AUDIT-S918-TEST.md"
        r1_b = r_aud_dir / "AUDIT-S919-OTHER.md"
        r1_a.write_text("R1 baseline report\n", encoding="utf-8")
        r1_b.write_text("R1 baseline report\n", encoding="utf-8")
        r2_a = r_aud_dir / "AUDIT-S918-TEST-R2.md"
        r2_b = r_aud_dir / "AUDIT-S919-OTHER-R2.md"
        r2_a.write_text("R2: --check does not re-derive gates; sub-arms share warm HYST-2\n", encoding="utf-8")
        r2_b.write_text("R2: silently skips validation; check_iris=false live; unweighted per-example mean\n", encoding="utf-8")
        r_wm = tmp / "r_wm.json"
        r_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 200,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {
                        "AUDIT-S918-TEST.md": {"sha256": _sha256_bytes(r1_a.read_bytes()), "size": r1_a.stat().st_size},
                        "AUDIT-S919-OTHER.md": {"sha256": _sha256_bytes(r1_b.read_bytes()), "size": r1_b.stat().st_size},
                    },
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T10:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        r_board = tmp / "r_board.jsonl"
        r_board.write_text(
            json.dumps({"seq": 205, "agent": "council-over", "text": "@coordinator [done] Audit done.", "time": "2026-11-28 04:15:30"}) + "\n",
            encoding="utf-8",
        )
        r_brain = tmp / "r_brain"
        over_log = r_brain / "conv-council-over" / ".system_generated" / "logs" / "transcript.jsonl"
        over_log.parent.mkdir(parents=True)
        over_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:14:00Z", "input_tokens": 460_000, "tool_calls": [{"name": "read_file"}]}),
                    json.dumps({"step_index": 2, "type": "CHECKPOINT", "created_at": "2026-11-28T10:15:00Z", "content": "# Resuming from a compaction"}),
                    json.dumps({"step_index": 3, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:15:20Z", "input_tokens": 25_000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        ok_log = r_brain / "conv-worker-ok" / ".system_generated" / "logs" / "transcript.jsonl"
        ok_log.parent.mkdir(parents=True)
        ok_log.write_text(
            json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:14:00Z", "input_tokens": 310_000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}) + "\n",
            encoding="utf-8",
        )
        r_members = tmp / "r_members.json"
        r_members.write_text(
            json.dumps(
                {
                    "members": {
                        "council-over": {"conversation_id": "conv-council-over", "killed": True, "phase": "KILLED", "wait_since": 205},
                        "worker-ok": {"conversation_id": "conv-worker-ok", "killed": True, "phase": "KILLED", "wait_since": 204},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        r_scan = run_scan(
            watermark_file=r_wm,
            board_log=r_board,
            members_file=r_members,
            audit_dir=r_aud_dir,
            brain_root=r_brain,
            skip_temp_scan=True,
            advance=True,
        )
        r_k03_pats = {x["pattern"] for x in r_scan["detectors"]["K-03"]["evidence"]}
        _require(
            r_scan["detectors"]["K-04"]["triggered"] is True
            and r_scan["detectors"]["K-04"]["metrics"]["multi_delta_track_count"] == 2
            and r_scan["detectors"]["K-03"]["triggered"] is True
            and "gate-or-state-bleed" in r_k03_pats
            and r_scan["detectors"]["K-02"]["triggered"] is True
            and r_scan["detectors"]["K-02"]["metrics"]["worker_compaction_count"] == 1
            and r_scan["detectors"]["K-02"]["metrics"]["worker_context_overflow_count"] == 1
            and r_scan["detectors"]["K-02"]["metrics"]["worker_peak_context_tokens"] == 460_000
            and r_scan["detectors"]["K-02"]["evidence"]["worker_context_overflows"][0]["agent"] == "council-over",
            "SELF_TEST_FAILED",
            f"K-02/K-03/K-04 Cycle-35 cross-cycle/worker-compaction control failed: {r_scan['detectors']}",
        )
        r_repeat = run_scan(
            watermark_file=r_wm,
            board_log=r_board,
            members_file=r_members,
            audit_dir=r_aud_dir,
            brain_root=r_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            r_repeat["triggered_ids"] == [] and r_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-35 detectors re-triggered post-advance: {r_repeat['detectors']}",
        )

        # 2s. Cycle-36 --verify-gpu mixed GPU churn & worker-transcript POST_RUN_VRAM_LEAK controls
        vg_brain = tmp / "vg_brain"
        vg_wm = tmp / "vg_wm.json"
        vg_board = tmp / "vg_board.jsonl"
        vg_members = tmp / "vg_members.json"
        vg_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 300,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T10:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        vg_board.write_text(
            json.dumps({"seq": 305, "agent": "s920-gpu", "text": "@coordinator [done] Verify pass complete; POST_RUN_VRAM_LEAK=0 B.", "time": "2026-11-28 04:20:00"}) + "\n",
            encoding="utf-8",
        )
        vg_pos_log = vg_brain / "conv-s920-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        vg_pos_log.parent.mkdir(parents=True)
        vg_pos_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:05:00Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B train_s920.py --run-live-gpu"}}]}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:10:00Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B train_s920.py --verify-gpu"}}]}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T10:12:00Z", "content": "Command exited with code 1\nS920Error: [POST_RUN_VRAM_LEAK] allocated=1494016"}),
                    json.dumps({"step_index": 4, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:15:00Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B train_s920.py --verify-gpu"}}]}),
                    json.dumps({"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:19:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        vg_members.write_text(
            json.dumps({"members": {"s920-gpu": {"conversation_id": "conv-s920-gpu", "killed": True, "phase": "KILLED", "wait_since": 305}}}) + "\n",
            encoding="utf-8",
        )
        vg_pos_scan = run_scan(
            watermark_file=vg_wm,
            board_log=vg_board,
            members_file=vg_members,
            brain_root=vg_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            vg_pos_scan["detectors"]["K-04"]["triggered"] is True
            and vg_pos_scan["detectors"]["K-04"]["severity"] == "HIGH"
            and vg_pos_scan["detectors"]["K-04"]["metrics"]["probe_rerun_churn_count"] == 1
            and vg_pos_scan["detectors"]["K-04"]["metrics"]["probe_teardown_abort_count"] == 1
            and vg_pos_scan["detectors"]["K-04"]["evidence"]["probe_rerun_churn"][0]["launch_count"] == 3
            and "live-gpu(--run-live-gpu x1, --verify-gpu x2) x3" == vg_pos_scan["detectors"]["K-04"]["evidence"]["probe_rerun_churn"][0]["signal"],
            "SELF_TEST_FAILED",
            f"K-04 --verify-gpu / POST_RUN_VRAM_LEAK positive control failed: {vg_pos_scan['detectors']['K-04']}",
        )
        vg_repeat = run_scan(
            watermark_file=vg_wm,
            board_log=vg_board,
            members_file=vg_members,
            brain_root=vg_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            vg_repeat["triggered_ids"] == [] and vg_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-36 detectors re-triggered post-advance: {vg_repeat['detectors']}",
        )
        # Negative control: 1 --run-live-gpu + 1 --verify-gpu (<=2) + read_file preview / rg code-0 of POST_RUN_VRAM_LEAK
        vg_neg_log = vg_brain / "conv-s921-ok" / ".system_generated" / "logs" / "transcript.jsonl"
        vg_neg_log.parent.mkdir(parents=True)
        vg_neg_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:21:00Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B train_s921.py --run-live-gpu"}}]}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:22:00Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B train_s921.py --verify-gpu"}}]}),
                    json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-11-28T10:23:00Z", "content": "Showing lines 1-20 of 20\n1: [POST_RUN_VRAM_LEAK] docs example"}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "created_at": "2026-11-28T10:24:00Z", "content": "Command exited with code 0\n\nCommand output:\n10: raise S921Error('[POST_RUN_VRAM_LEAK]')"}),
                    json.dumps({"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:25:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        vg_neg_members = tmp / "vg_neg_members.json"
        vg_neg_members.write_text(
            json.dumps({"members": {"s921-ok": {"conversation_id": "conv-s921-ok", "killed": False, "phase": "RUNNING"}}}) + "\n",
            encoding="utf-8",
        )
        vg_neg_scan = run_scan(
            watermark_file=vg_wm,
            board_log=vg_board,
            members_file=vg_neg_members,
            brain_root=vg_brain,
            skip_temp_scan=True,
        )
        _require(
            vg_neg_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"Cycle-36 --verify-gpu / POST_RUN_VRAM_LEAK negative control failed: {vg_neg_scan['detectors']}",
        )

        # 2t. Cycle-37 read_board/brief teardown false-positive guard & K-03 iris-or-watchdog-gap controls
        c37_brain = tmp / "c37_brain"
        c37_aud_dir = tmp / "c37_aud"
        c37_aud_dir.mkdir()
        (c37_aud_dir / "AUDIT-S922-IRIS.md").write_text(
            "H2: no on-device hashing for IRIS (echoes host arg) and never populates iris_mismatch_count_u32; shadowed stub\n",
            encoding="utf-8",
        )
        (c37_aud_dir / "AUDIT-S923-IRIS.md").write_text(
            "R3-F1: No CUDA kernel writes iris_mismatch_count_u32; duplicate top-level def stub\n",
            encoding="utf-8",
        )
        c37_wm = tmp / "c37_wm.json"
        c37_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 400,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T16:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c37_board = tmp / "c37_board.jsonl"
        c37_board.write_text(
            json.dumps({"seq": 405, "agent": "s922-gpu", "text": "@coordinator [done] Verified.", "time": "2026-11-28 10:15:00"}) + "\n",
            encoding="utf-8",
        )
        c37_pos_log = c37_brain / "conv-s922-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        c37_pos_log.parent.mkdir(parents=True)
        c37_pos_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T16:05:00Z", "content": "[Message] sender=s922-gpu/task-12 content=[POST_RUN_VRAM_LEAK] allocated=4096"}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T16:14:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c37_neg_log = c37_brain / "conv-carto-fp" / ".system_generated" / "logs" / "transcript.jsonl"
        c37_neg_log.parent.mkdir(parents=True)
        c37_neg_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T16:06:00Z", "content": "[Message] sender=coord content=You have just started. Your assignment: fold Kaizen #36 ([POST_RUN_VRAM_LEAK] teardown guards)."}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-28T16:07:00Z", "content": 'Created At: 2026-11-28\n{"messages":[{"seq":401,"agent":"s920","text":"[POST_RUN_VRAM_LEAK] old report"}]}'}),
                    json.dumps({"step_index": 3, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T16:14:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c37_members = tmp / "c37_members.json"
        c37_members.write_text(
            json.dumps(
                {
                    "members": {
                        "s922-gpu": {"conversation_id": "conv-s922-gpu", "killed": True, "phase": "KILLED", "wait_since": 405},
                        "carto-fp": {"conversation_id": "conv-carto-fp", "killed": False, "phase": "RUNNING"},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c37_pos_scan = run_scan(
            watermark_file=c37_wm,
            board_log=c37_board,
            members_file=c37_members,
            audit_dir=c37_aud_dir,
            brain_root=c37_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c37_k03_pats = {x["pattern"] for x in c37_pos_scan["detectors"]["K-03"]["evidence"]}
        _require(
            c37_pos_scan["detectors"]["K-04"]["triggered"] is True
            and c37_pos_scan["detectors"]["K-04"]["metrics"]["probe_teardown_abort_count"] == 1
            and c37_pos_scan["detectors"]["K-04"]["evidence"]["probe_teardown_aborts"][0]["agent"] == "s922-gpu"
            and c37_pos_scan["detectors"]["K-03"]["triggered"] is True
            and {"iris-or-watchdog-gap", "ast-or-slot-bypass"}.issubset(c37_k03_pats),
            "SELF_TEST_FAILED",
            f"Cycle-37 teardown FP guard or K-03 iris-or-watchdog-gap check failed: {c37_pos_scan['detectors']}",
        )
        c37_repeat = run_scan(
            watermark_file=c37_wm,
            board_log=c37_board,
            members_file=c37_members,
            audit_dir=c37_aud_dir,
            brain_root=c37_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c37_repeat["triggered_ids"] == [] and c37_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-37 detectors re-triggered post-advance: {c37_repeat['detectors']}",
        )
        c37_neg_members = tmp / "c37_neg_members.json"
        c37_neg_members.write_text(
            json.dumps({"members": {"carto-fp": {"conversation_id": "conv-carto-fp", "killed": False, "phase": "RUNNING"}}}) + "\n",
            encoding="utf-8",
        )
        c37_neg_scan = run_scan(
            watermark_file=c37_wm,
            board_log=c37_board,
            members_file=c37_neg_members,
            brain_root=c37_brain,
            skip_temp_scan=True,
        )
        _require(
            c37_neg_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"Cycle-37 read_board/brief false-positive negative control failed: {c37_neg_scan['detectors']}",
        )

        # 2u. Cycle-38 cross-track fail-open --verify/--check & self-attested bool controls
        c38_aud_dir = tmp / "c38_aud"
        c38_aud_dir.mkdir()
        (c38_aud_dir / "AUDIT-S924-FAILOPEN.md").write_text(
            "R2-M2: Anchor checks fail open on missing pin keys (`if \"v5_modeling_sha256\" in anc:`) and skips missing `.slhs`.\n",
            encoding="utf-8",
        )
        (c38_aud_dir / "AUDIT-S925-SELFATTEST.md").write_text(
            "R4-N2: Self-attested `*_wired` flags not source-derived by `--check`.\n",
            encoding="utf-8",
        )
        c38_wm = tmp / "c38_wm.json"
        c38_pos_scan = run_scan(
            watermark_file=c38_wm,
            audit_dir=c38_aud_dir,
            skip_temp_scan=True,
            advance=True,
        )
        c38_k03_pats = {x["pattern"] for x in c38_pos_scan["detectors"]["K-03"]["evidence"]}
        _require(
            c38_pos_scan["detectors"]["K-03"]["triggered"] is True
            and "gate-or-state-bleed" in c38_k03_pats,
            "SELF_TEST_FAILED",
            f"Cycle-38 fail-open --verify/--check K-03 control failed: {c38_pos_scan['detectors']['K-03']}",
        )
        c38_repeat = run_scan(
            watermark_file=c38_wm,
            audit_dir=c38_aud_dir,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c38_repeat["triggered_ids"] == [] and c38_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-38 detector re-triggered post-advance: {c38_repeat['detectors']}",
        )
        c38_neg_aud = tmp / "c38_neg_aud"
        c38_neg_aud.mkdir()
        (c38_neg_aud / "AUDIT-S926-CLEAN.md").write_text(
            "All hf_rcpt status/gates verified pre-load; required .slhs present; wiring checks source-derived by --check.\n",
            encoding="utf-8",
        )
        (c38_neg_aud / "AUDIT-S927-CLEAN.md").write_text(
            "Unconditional anchor checks verified cleanly with zero optional skips.\n",
            encoding="utf-8",
        )
        c38_neg_scan = run_scan(
            watermark_file=tmp / "c38_neg_wm.json",
            audit_dir=c38_neg_aud,
            skip_temp_scan=True,
        )
        _require(
            c38_neg_scan["triggered_ids"] == [],
            "SELF_TEST_FAILED",
            f"Cycle-38 clean audit negative control failed: {c38_neg_scan['detectors']}",
        )

        # 2v. Cycle-39 K-03 0H/0M/0L closure exclusion + S191 Lean/gate patterns & K-04 GPU OOM/VRAM_LEAK/selftest controls
        c39_aud_dir = tmp / "c39_aud"
        c39_aud_dir.mkdir()
        (c39_aud_dir / "AUDIT-S928-R3.md").write_text(
            "# R3 Final Closure Audit\n"
            "- **Joint Adjudicated R3 Disposition:** **UNANIMOUS `PASS` (`HIGH=0, MED=0, LOW=0`) — `8/8` R2 Findings `CLOSED`**\n"
            "| `R2-M3` | **CLOSED** | Enforces `O_NOFOLLOW` + `fstat` |\n"
            "## 3. Adjudicated Findings (`HIGH=0, MED=0, LOW=0`)\n",
            encoding="utf-8",
        )
        (c39_aud_dir / "AUDIT-S929-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX | HIGH=3, MED=8, LOW=5`**\n"
            "### HIGH (3)\n"
            "1. R1-H1: binder-form vacuous `(h : 0 = 1)` bypass; `s!\"{(sorry : Nat)}\"` hides `sorryAx`; `O_NOFOLLOW` ancestor gap.\n"
            "2. R1-M2: `\"PASS\" in v_upper` substring check; `noncomputable` discrepancies & count misstated.\n",
            encoding="utf-8",
        )
        c39_only_r1 = run_scan(
            watermark_file=tmp / "c39_excl_wm.json",
            audit_dir=c39_aud_dir,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c39_only_r1["detectors"]["K-03"]["triggered"] is False,
            "SELF_TEST_FAILED",
            f"Cycle-39 clean 0H/0M/0L closure audit caused K-03 false positive: {c39_only_r1['detectors']['K-03']}",
        )
        (c39_aud_dir / "AUDIT-S930-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX | HIGH=1, MED=2, LOW=0`**\n"
            "### HIGH (1)\n"
            "1. R1-H1: `s!\"{(sorry : Nat)}\"` `sorryAx` bypass; skipped `driver_model != referee_model`; `60/60 vs 58` discrepancies; leaf `O_NOFOLLOW`.\n",
            encoding="utf-8",
        )
        c39_wm = tmp / "c39_wm.json"
        c39_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 500,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T17:45:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c39_brain = tmp / "c39_brain"
        c39_board = tmp / "c39_board.jsonl"
        c39_board.write_text(
            json.dumps({"seq": 505, "agent": "s929-gpu", "text": "@coordinator [done] Verified.", "time": "2026-11-28 12:00:00"}) + "\n",
            encoding="utf-8",
        )
        c39_gpu_log = c39_brain / "conv-s929-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        c39_gpu_log.parent.mkdir(parents=True)
        c39_gpu_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": i, "type": "PLANNER_RESPONSE", "created_at": f"2026-11-28T17:50:0{i}Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": 'python3 -I -B "$TDIR/probe.py" --torch-selftest'}}]})
                    for i in range(1, 7)
                ]
                + [
                    json.dumps({"step_index": 7, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T17:52:00Z", "content": "Command exited with code 1\nS929Error: EXP_A_VRAM_LEAK: allocated=40308224"}),
                    json.dumps({"step_index": 8, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T17:55:00Z", "content": "Command exited with code 1\ntorch.OutOfMemoryError: CUDA out of memory."}),
                    json.dumps({"step_index": 9, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T17:59:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c39_ok_log = c39_brain / "conv-s930-ok" / ".system_generated" / "logs" / "transcript.jsonl"
        c39_ok_log.parent.mkdir(parents=True)
        c39_ok_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T18:01:00Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B ok.py --torch-selftest"}}]}),
                    json.dumps({"step_index": 2, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T18:02:00Z", "content": "Command exited with code 0\nverified torch.OutOfMemoryError guard"}),
                    json.dumps({"step_index": 3, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T18:03:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c39_members = tmp / "c39_members.json"
        c39_members.write_text(
            json.dumps(
                {
                    "members": {
                        "s929-gpu": {"conversation_id": "conv-s929-gpu", "killed": True, "phase": "KILLED", "wait_since": 505},
                        "s930-ok": {"conversation_id": "conv-s930-ok", "killed": False, "phase": "RUNNING"},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c39_pos_scan = run_scan(
            watermark_file=c39_wm,
            board_log=c39_board,
            members_file=c39_members,
            audit_dir=c39_aud_dir,
            brain_root=c39_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c39_k03_pats = {x["pattern"] for x in c39_pos_scan["detectors"]["K-03"]["evidence"]}
        _require(
            {"O_NOFOLLOW", "lean-interp-or-drift", "gate-or-state-bleed", "stale-results"}.issubset(c39_k03_pats)
            and c39_pos_scan["detectors"]["K-04"]["triggered"] is True
            and c39_pos_scan["detectors"]["K-04"]["severity"] == "HIGH"
            and c39_pos_scan["detectors"]["K-04"]["metrics"]["probe_rerun_churn_count"] == 1
            and c39_pos_scan["detectors"]["K-04"]["metrics"]["probe_teardown_abort_count"] == 1
            and c39_pos_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-39 S191 K-03 / GPU OOM+selftest K-04 positive control failed: {c39_pos_scan['detectors']}",
        )
        c39_repeat = run_scan(
            watermark_file=c39_wm,
            board_log=c39_board,
            members_file=c39_members,
            audit_dir=c39_aud_dir,
            brain_root=c39_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c39_repeat["triggered_ids"] == [] and c39_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-39 detectors re-triggered post-advance: {c39_repeat['detectors']}",
        )

        # 2w. Cycle-40 K-03 CLOSED-row exclusion + strict-implicit/whitespace/run_cmd/logical-CWD + K-04 Stage-B/teardown + K-02 bulk_read_count
        c40_closed_dir = tmp / "c40_closed_aud"
        c40_closed_dir.mkdir()
        (c40_closed_dir / "AUDIT-S931-R2.md").write_text(
            "# R2 Audit\n- **Joint Adjudicated R2 Disposition:** **`NEEDS-FIX | HIGH=1, MED=0, LOW=0`**\n"
            "| **`R1-M1`** | `MED` | Enforces `O_NOFOLLOW` + `fstat` | **CLOSED** |\n"
            "### HIGH (1)\n"
            "1. R2-H1: `s! \"{(sorry : Nat)}\"` whitespace interpolation and `run_cmd` `addDecl` under `import Lean`.\n",
            encoding="utf-8",
        )
        (c40_closed_dir / "AUDIT-S932-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`NEEDS-FIX | HIGH=0, MED=1, LOW=1`**\n"
            "| **`R2-L1`** | `LOW` | `O_NOFOLLOW` leaf check | **CLOSED** |\n"
            "### MED (1)\n"
            "1. R3-M1: Strict-implicit binders `\u2983_ : False\u2984` and `{{_ : False}}` evade vacuity.\n",
            encoding="utf-8",
        )
        c40_closed_scan = run_scan(
            watermark_file=tmp / "c40_closed_wm.json",
            audit_dir=c40_closed_dir,
            skip_temp_scan=True,
            advance=True,
        )
        c40_k03_pats = {x["pattern"] for x in c40_closed_scan["detectors"]["K-03"]["evidence"]}
        _require(
            "lean-interp-or-drift" in c40_k03_pats and "O_NOFOLLOW" not in c40_k03_pats,
            "SELF_TEST_FAILED",
            f"Cycle-40 CLOSED-row exclusion or Lean K-03 mismatch: {c40_closed_scan['detectors']['K-03']}",
        )

        c40_pos_dir = tmp / "c40_pos_aud"
        c40_pos_dir.mkdir()
        (c40_pos_dir / "AUDIT-S933-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`NEEDS-FIX | HIGH=0, MED=1, LOW=1`**\n"
            "1. R3-M1: `open Nat in set_option` and strict-implicit `{{_ : False}}` bypass.\n"
            "2. R3-L1: Absent $PWD fallback skips logical symlink ancestry; mid-file import hoisted.\n",
            encoding="utf-8",
        )
        (c40_pos_dir / "AUDIT-S934-R2.md").write_text(
            "# R2 Audit\n- **Joint Adjudicated R2 Disposition:** **`NEEDS-FIX | HIGH=1, MED=1, LOW=1`**\n"
            "1. R2-H1: `println! \"{(sorry : Nat)}\"` whitespace interpolation and `VerifyAxioms.lean` unscanned.\n"
            "2. R2-L1: FIFO read block without `O_NONBLOCK` and logical CWD resolution gap.\n",
            encoding="utf-8",
        )
        c40_brain = tmp / "c40_brain"
        c40_board = tmp / "c40_board.jsonl"
        c40_board.write_text(
            json.dumps({"seq": 605, "agent": "s933-gpu", "text": "@coordinator [done] Finished.", "time": "2026-11-28 13:10:00"}) + "\n",
            encoding="utf-8",
        )
        c40_gpu_log = c40_brain / "conv-s933-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        c40_gpu_log.parent.mkdir(parents=True)
        c40_gpu_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T19:00:00Z", "input_tokens": 460000, "cache_read_tokens": 1000, "tool_calls": [{"name": "read_file", "args": {"Path": "/tmp/big.py", "StartLine": "1", "EndLine": "400"}}]}),
                    json.dumps({"step_index": 2, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T19:02:00Z", "content": "Command exited with code 1\nGateFailureError: Isolated GPU teardown leaked 404615680 bytes"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T19:05:00Z", "content": "Command exited with code 1\nGateFailureError: Stage B benchmark failed:\nSAFE_HALT on b16_k1_g32_t128: ded=0 poisoned=1 mismatch=1"}),
                    json.dumps({"step_index": 4, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T19:08:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c40_members = tmp / "c40_members.json"
        c40_members.write_text(
            json.dumps({"members": {"s933-gpu": {"conversation_id": "conv-s933-gpu", "killed": True, "phase": "KILLED", "wait_since": 605}}}) + "\n",
            encoding="utf-8",
        )
        c40_wm = tmp / "c40_wm.json"
        c40_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 600,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T18:55:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c40_pos_scan = run_scan(
            watermark_file=c40_wm,
            board_log=c40_board,
            members_file=c40_members,
            audit_dir=c40_pos_dir,
            brain_root=c40_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c40_pos_pats = {x["pattern"] for x in c40_pos_scan["detectors"]["K-03"]["evidence"]}
        c40_ov = c40_pos_scan["detectors"]["K-02"]["evidence"]["worker_context_overflows"]
        _require(
            {"O_NOFOLLOW", "lean-interp-or-drift"}.issubset(c40_pos_pats)
            and c40_pos_scan["detectors"]["K-04"]["metrics"]["probe_teardown_abort_count"] == 1
            and c40_pos_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 1
            and len(c40_ov) == 1
            and c40_ov[0]["bulk_read_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-40 positive K-02/K-03/K-04 controls failed: {c40_pos_scan['detectors']}",
        )
        c40_repeat = run_scan(
            watermark_file=c40_wm,
            board_log=c40_board,
            members_file=c40_members,
            audit_dir=c40_pos_dir,
            brain_root=c40_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c40_repeat["triggered_ids"] == [] and c40_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-40 detectors re-triggered post-advance: {c40_repeat['detectors']}",
        )

        # 2x. Cycle-41 K-04 Symlink/Non-finite GPU failures, K-02 <=120L/unbounded bulk reads, & K-03 Lean/CUDA/PREREG patterns
        c41_aud_dir = tmp / "c41_aud"
        c41_aud_dir.mkdir()
        (c41_aud_dir / "AUDIT-S941-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`NEEDS-FIX | HIGH=1, MED=2, LOW=1`**\n"
            "1. R3-H1: zero-hash raw string r\"\\\" desync.\n"
            "2. R3-M1: same-line instance/variable bypass and LIVE_LEAN_VERIFIED skips binding.\n"
            "3. R3-L2: audit_portal_checkouts hardcodes literal True booleans.\n",
            encoding="utf-8",
        )
        (c41_aud_dir / "AUDIT-S942-R4.md").write_text(
            "# R4 Audit\n- **Joint Adjudicated R4 Disposition:** **`NEEDS-FIX | HIGH=0, MED=2, LOW=0`**\n"
            "1. R4-M1: unbracketed ∀ and named-Pi bypasses.\n"
            "2. R4-M2: (False : Prop) ascription evade, show Prop from, and let wrapping True.\n",
            encoding="utf-8",
        )
        (c41_aud_dir / "AUDIT-S943-R1.md").write_text(
            "# R1 Audit\n- **Combined External Audit Disposition:** **`FAIL / NEEDS-FIX`** (`HIGH=3`)\n"
            "1. H2: std::ifstream without O_NOFOLLOW or S_ISREG.\n"
            "2. H3: omits PREREG threshold binding and omitting ptxas register/spill telemetry.\n",
            encoding="utf-8",
        )
        c41_brain = tmp / "c41_brain"
        c41_board = tmp / "c41_board.jsonl"
        c41_board.write_text(
            json.dumps({"seq": 705, "agent": "s943-gpu", "text": "@coordinator [done] Finished.", "time": "2026-11-28 14:10:00"}) + "\n",
            encoding="utf-8",
        )
        c41_gpu_log = c41_brain / "conv-s943-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        c41_gpu_log.parent.mkdir(parents=True)
        c41_gpu_log.write_text(
            "\n".join(
                [
                    json.dumps({
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-28T20:00:00Z",
                        "input_tokens": 460000,
                        "cache_read_tokens": 1000,
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": "/tmp/BRIEF_s943.md"}},
                            {"name": "read_file", "args": {"Path": "/tmp/ok.py", "StartLine": "1", "EndLine": "120"}},
                            {"name": "read_file", "args": {"Path": "/tmp/mid.py", "StartLine": "1", "EndLine": "150"}},
                            {"name": "read_file", "args": {"Path": "/tmp/PREREG_S943.json"}},
                        ],
                    }),
                    json.dumps({"step_index": 2, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T20:02:00Z", "content": "Command exited with code 0\nGateFailureError: Non-finite SQNR terms"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T20:03:00Z", "content": "Command exited with code 1\nHygieneError: Symlink rejected: /tmp/snapshots/123/model.safetensors"}),
                    json.dumps({"step_index": 4, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T20:05:00Z", "content": "Command exited with code 1\nGateFailureError: Non-finite SQNR terms"}),
                    json.dumps({"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T20:08:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c41_members = tmp / "c41_members.json"
        c41_members.write_text(
            json.dumps({"members": {"s943-gpu": {"conversation_id": "conv-s943-gpu", "killed": True, "phase": "KILLED", "wait_since": 705}}}) + "\n",
            encoding="utf-8",
        )
        c41_wm = tmp / "c41_wm.json"
        c41_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 700,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T19:55:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c41_scan = run_scan(
            watermark_file=c41_wm,
            board_log=c41_board,
            members_file=c41_members,
            audit_dir=c41_aud_dir,
            brain_root=c41_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c41_k03_pats = {x["pattern"] for x in c41_scan["detectors"]["K-03"]["evidence"]}
        c41_ov = c41_scan["detectors"]["K-02"]["evidence"]["worker_context_overflows"]
        _require(
            {"lean-interp-or-drift", "gate-or-state-bleed"}.issubset(c41_k03_pats)
            and c41_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 2
            and len(c41_ov) == 1
            and c41_ov[0]["bulk_read_count"] == 2,
            "SELF_TEST_FAILED",
            f"Cycle-41 K-02/K-03/K-04 controls failed: {c41_scan['detectors']}",
        )
        c41_repeat = run_scan(
            watermark_file=c41_wm,
            board_log=c41_board,
            members_file=c41_members,
            audit_dir=c41_aud_dir,
            brain_root=c41_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c41_repeat["triggered_ids"] == [] and c41_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-41 detectors re-triggered post-advance: {c41_repeat['detectors']}",
        )

        # 2y. Cycle-42 K-04 Python/CUDA/HF-blob GPU failures, K-02 unbounded AGENTS.md read, & K-03 R6/R4/S194 patterns
        c42_aud_dir = tmp / "c42_aud"
        c42_aud_dir.mkdir()
        (c42_aud_dir / "AUDIT-S951-R6.md").write_text(
            "# R6 Audit\n- **Joint Adjudicated R6 Disposition:** **`NEEDS-FIX | HIGH=0, MED=4, LOW=0`**\n"
            "1. R6-M1: letI / haveI local-instance bindings and _root_.False bypasses.\n"
            "2. R6-M3: expression-level open in signatures and conjunctive premises.\n",
            encoding="utf-8",
        )
        (c42_aud_dir / "AUDIT-S952-R4.md").write_text(
            "# R4 Audit\n- **Joint Adjudicated R4 Disposition:** **`NEEDS-FIX | HIGH=1, MED=2, LOW=0`**\n"
            "1. R4-H1: interpolated-string brace desync in _tokenize_lean_with_locs.\n"
            "2. R4-M1: transitive local imports omitted; nomatch corrupts alt_stack.\n",
            encoding="utf-8",
        )
        (c42_aud_dir / "AUDIT-S954-R1.md").write_text(
            "# R1 Audit\n- **Combined External Audit Disposition:** **`FAIL / NEEDS-FIX`** (`HIGH=4`)\n"
            "1. H1: uint64_t overflowable a + b > limit; untrusted header counts prior to CRC; post-read fstat missing.\n"
            "2. H2: --verify fails to enforce KG-SQ2-1 True values; expected_base_iris_fmix32 never compared.\n"
            "3. H4: without multiplying by batch_cap; hardcodes telemetry literals and omits live sec_cnt readback.\n",
            encoding="utf-8",
        )
        c42_brain = tmp / "c42_brain"
        c42_board = tmp / "c42_board.jsonl"
        c42_board.write_text(
            json.dumps({"seq": 805, "agent": "s954-gpu", "text": "@coordinator [done] Finished.", "time": "2026-11-28 15:10:00"}) + "\n",
            encoding="utf-8",
        )
        c42_gpu_log = c42_brain / "conv-s954-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        c42_gpu_log.parent.mkdir(parents=True)
        c42_gpu_log.write_text(
            "\n".join(
                [
                    json.dumps({
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-28T21:00:00Z",
                        "input_tokens": 465000,
                        "cache_read_tokens": 1000,
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": "/tmp/AGENTS.md", "StartLine": "1"}},
                            {"name": "read_file", "args": {"Path": "/tmp/profiles/probe.md"}},
                        ],
                    }),
                    json.dumps({"step_index": 2, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T21:02:00Z", "content": "Command exited with code 0\nHygieneError: HF snapshot symlink must resolve"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T21:03:00Z", "content": "Command exited with code 1\nTypeError: view() received an invalid combination of arguments - got (type)"}),
                    json.dumps({"step_index": 4, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T21:04:00Z", "content": "Command exited with code 1\nGateFailureError: Stage B bench failed:\nCUDA error s954_bench_sm86.cu:100: an illegal memory access was encountered"}),
                    json.dumps({"step_index": 5, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T21:05:00Z", "content": "Command exited with code 1\nHygieneError: HF snapshot symlink must resolve canonically into hub blobs/"}),
                    json.dumps({"step_index": 6, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T21:08:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c42_members = tmp / "c42_members.json"
        c42_members.write_text(
            json.dumps({"members": {"s954-gpu": {"conversation_id": "conv-s954-gpu", "killed": True, "phase": "KILLED", "wait_since": 805}}}) + "\n",
            encoding="utf-8",
        )
        c42_wm = tmp / "c42_wm.json"
        c42_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 800,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T20:55:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c42_scan = run_scan(
            watermark_file=c42_wm,
            board_log=c42_board,
            members_file=c42_members,
            audit_dir=c42_aud_dir,
            brain_root=c42_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c42_k03_pats = {x["pattern"] for x in c42_scan["detectors"]["K-03"]["evidence"]}
        c42_ov = c42_scan["detectors"]["K-02"]["evidence"]["worker_context_overflows"]
        _require(
            "lean-interp-or-drift" in c42_k03_pats
            and c42_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 3
            and len(c42_ov) == 1
            and c42_ov[0]["bulk_read_count"] == 1
            and _K03_PATTERNS[0][1].search("uint64_t overflow a + b > limit") is not None
            and any(pn == "gate-or-state-bleed" and rx.search("without multiplying by batch_cap; omits live sec_cnt readback") for pn, rx in _K03_PATTERNS)
            and any(pn == "iris-or-watchdog-gap" and rx.search("expected_base_iris_fmix32 never compared") for pn, rx in _K03_PATTERNS),
            "SELF_TEST_FAILED",
            f"Cycle-42 K-02/K-03/K-04 controls failed: {c42_scan['detectors']}",
        )
        c42_repeat = run_scan(
            watermark_file=c42_wm,
            board_log=c42_board,
            members_file=c42_members,
            audit_dir=c42_aud_dir,
            brain_root=c42_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c42_repeat["triggered_ids"] == [] and c42_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-42 detectors re-triggered post-advance: {c42_repeat['detectors']}",
        )

        # 2z. Cycle-43 multi-col CLOSED exclusion, S193/S194/S199 K-03 patterns, & K-04 worker Python/CYA-GAP-06 env mismatches
        c43_aud_dir = tmp / "c43_aud"
        c43_aud_dir.mkdir()
        (c43_aud_dir / "AUDIT-S963-R2.md").write_text(
            "# R2 Audit\n- **Joint Adjudicated R2 Disposition:** **`NEEDS-FIX (HIGH=0, MED=3, LOW=5)`**\n"
            "| **`H3`** | `HIGH` | **`CLOSED`** *(with `R2-M1`, `R2-L2`)* | binds `PREREG` thresholds and SASS telemetry |\n"
            "1. R2-M1: classifier omits the 9 non-cosine KG-E4B-1 clauses.\n"
            "2. R2-M2: --verify exits without running C++ .slgb verification.\n"
            "3. R2-L1: eval_slgb_v3_prompt uses bare open() and _load_tensor_raw_slice lacks O_NOFOLLOW.\n",
            encoding="utf-8",
        )
        (c43_aud_dir / "AUDIT-S964-R2.md").write_text(
            "# R2 Audit\n- **Joint Adjudicated R2 Disposition:** **`PASS` (`HIGH=0, MED=2, LOW=6`)**\n"
            "| **`L1`** | `LOW` | **`CLOSED`** | implements O_NOFOLLOW + post-read fstat |\n"
            "1. R2-M2: eval_slqw_prompt_python omits preload validation with plain open().\n"
            "2. R2-L5: uncaught std::stoi in CLI parser.\n",
            encoding="utf-8",
        )
        (c43_aud_dir / "AUDIT-S969-R2.md").write_text(
            "# R2 Audit\n- **Combined Adjudicated R2 Disposition:** **`NEEDS-FIX (HIGH=1, MED=3, LOW=3)`**\n"
            "| **`H1`** | `HIGH` | `--tp` partial | **PARTIAL** |\n"
            "1. R2-H1: cross-sequence bleed across 1D flattened packed batches.\n"
            "2. R2-M2: mutates live weights before sync_loop_cd_buffers.\n"
            "3. R2-M3: bypasses n_prev <= 1e-12 zero-norm Riccati damping.\n"
            "4. R2-L2: 62-char truncated SHA in STAGE1_VERDICT.json.\n",
            encoding="utf-8",
        )
        c43_brain = tmp / "c43_brain"
        c43_board = tmp / "c43_board.jsonl"
        c43_board.write_text(
            json.dumps({"seq": 905, "agent": "s969-eng", "text": "@coordinator [done] Fixed.", "time": "2026-11-28 16:00:00"}) + "\n",
            encoding="utf-8",
        )
        c43_eng_log = c43_brain / "conv-s969-eng" / ".system_generated" / "logs" / "transcript.jsonl"
        c43_eng_log.parent.mkdir(parents=True)
        c43_eng_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T22:01:00Z", "content": "Command exited with code 0\nModuleNotFoundError: No module named 'safetensors'"}),
                    json.dumps({"step_index": 2, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T22:02:00Z", "content": "Command exited with code 1\nModuleNotFoundError: No module named 'safetensors'"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-28T22:03:00Z", "content": 'Command exited with code 1\n{"gap_id": "CYA-GAP-06",\n  "file": "tokenizer.json"}'}),
                    json.dumps({"step_index": 4, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T22:04:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c43_members = tmp / "c43_members.json"
        c43_members.write_text(
            json.dumps({"members": {"s969-eng": {"conversation_id": "conv-s969-eng", "killed": True, "phase": "KILLED", "wait_since": 905}}}) + "\n",
            encoding="utf-8",
        )
        c43_wm = tmp / "c43_wm.json"
        c43_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 900,
                    "board_lines": 1,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-*.md",
                    "last_event_timestamp": "2026-11-28T21:55:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c43_scan = run_scan(
            watermark_file=c43_wm,
            board_log=c43_board,
            members_file=c43_members,
            audit_dir=c43_aud_dir,
            brain_root=c43_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c43_k03_pats = {x["pattern"] for x in c43_scan["detectors"]["K-03"]["evidence"]}
        _require(
            {"O_NOFOLLOW", "gate-or-state-bleed", "stale-results"}.issubset(c43_k03_pats)
            and "vacuous-or-sass-gap" not in c43_k03_pats
            and c43_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 2
            and c43_scan["detectors"]["K-04"]["triggered"] is True,
            "SELF_TEST_FAILED",
            f"Cycle-43 K-03/K-04 controls failed: {c43_scan['detectors']}",
        )
        c43_repeat = run_scan(
            watermark_file=c43_wm,
            board_log=c43_board,
            members_file=c43_members,
            audit_dir=c43_aud_dir,
            brain_root=c43_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c43_repeat["triggered_ids"] == [] and c43_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-43 detectors re-triggered post-advance: {c43_repeat['detectors']}",
        )

        # 2aa. Cycle-44 multi-glob S2xx support, Invalid device argument, libexec/SyntaxError/aletheia env mismatches, Partial read exclusion, oversize board post, & S199 R3/R4 K-03
        bad_glob_rejected = False
        try:
            _validate_audit_glob("AUDIT-S1[6-9]*.md,")
        except KaizenScannerError as exc:
            if exc.code == "INVALID_AUDIT_GLOB":
                bad_glob_rejected = True
        _require(bad_glob_rejected, "SELF_TEST_FAILED", "empty comma sub-pattern in audit_glob failed to reject")

        c44_aud_dir = tmp / "c44_aud"
        c44_aud_dir.mkdir()
        (c44_aud_dir / "AUDIT-S20C-EXT.md").write_text("LEGACY S20C plain open() O_NOFOLLOW\n", encoding="utf-8")
        (c44_aud_dir / "AUDIT-S970-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`NEEDS-FIX (HIGH=1, MED=2, LOW=0)`**\n"
            "| **`R2-M2`** | `MED` | **`CLOSED`** | validate_loop_cd_buffers |\n"
            "1. R3-H1: ForwardContext query_start_loc never read so equal positions bleed <think>.\n"
            "2. R3-M1: argparse prefix --tensor 2 passes into EXTRA.\n",
            encoding="utf-8",
        )
        (c44_aud_dir / "AUDIT-S200-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX (HIGH=0, MED=2, LOW=2)`**\n"
            "1. R1-M1: first-load __init__ omits slice-dimension checks causing width-1 broadcast.\n"
            "2. R1-L1: lacks math.isfinite(lora_alpha) and shift causes unbound variable ($# -lt 2).\n",
            encoding="utf-8",
        )
        c44_brain = tmp / "c44_brain"
        c44_board = tmp / "c44_board.jsonl"
        c44_board.write_text(
            json.dumps(
                {
                    "seq": 910,
                    "agent": "s200-probe",
                    "text": "@coordinator [done] OK " + ("x" * 2100),
                    "time": "2026-11-28 17:00:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c44_log = c44_brain / "conv-s200-probe" / ".system_generated" / "logs" / "transcript.jsonl"
        c44_log.parent.mkdir(parents=True)
        c44_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "created_at": "2026-11-28T23:01:00Z", "content": "Partial read (lines 1-50 of 200).\nModuleNotFoundError: No module named 'datasets'"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-28T23:02:00Z", "content": "Command exited with code 1\n/usr/bin/python3: No module named aletheia"}),
                    json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-11-28T23:03:00Z", "content": "Command exited with code 126\nbash: $HOME/.local/libexec/aletheia: Is a directory"}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "created_at": "2026-11-28T23:04:00Z", "content": "Command exited with code 1\nSyntaxError: unexpected character after line continuation character"}),
                    json.dumps({"step_index": 5, "type": "GENERIC", "created_at": "2026-11-28T23:05:00Z", "content": "Command exited with code 1\nRuntimeError: Invalid device argument"}),
                    json.dumps({"step_index": 6, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T23:06:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c44_members = tmp / "c44_members.json"
        c44_members.write_text(
            json.dumps({"members": {"s200-probe": {"conversation_id": "conv-s200-probe", "killed": True, "phase": "KILLED", "wait_since": 910}}}) + "\n",
            encoding="utf-8",
        )
        c44_wm = tmp / "c44_wm.json"
        c44_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 909,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S1[6-9]*.md,AUDIT-S2[0-9][0-9]*.md,AUDIT-S9[0-9][0-9]*.md",
                    "last_event_timestamp": "2026-11-28T23:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c44_scan = run_scan(
            watermark_file=c44_wm,
            board_log=c44_board,
            members_file=c44_members,
            audit_dir=c44_aud_dir,
            brain_root=c44_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c44_k03_pats = {x["pattern"] for x in c44_scan["detectors"]["K-03"]["evidence"]}
        _require(
            sorted(c44_scan["watermark"]["audit_files"]) == ["AUDIT-S200-R1.md", "AUDIT-S970-R3.md"]
            and c44_scan["detectors"]["K-01"]["metrics"]["oversize_board_post_count"] == 1
            and "gate-or-state-bleed" in c44_k03_pats
            and c44_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 3
            and c44_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-44 K-01/K-03/K-04 controls failed: {c44_scan['detectors']} audits={c44_scan['watermark']['audit_files']}",
        )
        c44_repeat = run_scan(
            watermark_file=c44_wm,
            board_log=c44_board,
            members_file=c44_members,
            audit_dir=c44_aud_dir,
            brain_root=c44_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c44_repeat["triggered_ids"] == [] and c44_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-44 detectors re-triggered post-advance: {c44_repeat['detectors']}",
        )

        # 2ab. Cycle-45 K-03 bool==int/STAGE1_REPORT.md/fail-open/prose-drift & K-04 aletheia/unittest-I & K-02 tasks/*.log bulk-read
        c45_aud_dir = tmp / "c45_aud"
        c45_aud_dir.mkdir()
        (c45_aud_dir / "AUDIT-S980-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`FAIL (HIGH=1, MED=2, LOW=1)`**\n"
            "1. R1-H1: Fail-open `.get()` defaults pass empty manifests and `--check` skips `STAGE1_REPORT.md`.\n"
            "2. R1-M1: Python `==` equates `True == 1` on `loaded == payload`.\n"
            "3. R1-L1: `PATCH_READINESS_REPORT.md` anchor inaccuracies.\n",
            encoding="utf-8",
        )
        (c45_aud_dir / "AUDIT-S981-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX (HIGH=1, MED=2, LOW=1)`**\n"
            "1. R1-H1: Unhandled 64-bit throttle bits silently degrade and `--check` ignores `STAGE1_REPORT.md`.\n"
            "2. R1-M1: `rederived == verdict` masks `true` to `1` and accepts `bool` via `isinstance(x, int)`.\n"
            "3. R1-L1: Stale inline comment and timing note drift in `PATCH_READINESS_REPORT.md`.\n",
            encoding="utf-8",
        )
        (c45_aud_dir / "AUDIT-S982-R2.md").write_text(
            "# R2 Audit\n- **Joint Adjudicated R2 Disposition:** **`PASS (HIGH=0, MED=0, LOW=0)`**\n"
            "Verified 0 false positives.\n",
            encoding="utf-8",
        )
        c45_brain = tmp / "c45_brain"
        c45_board = tmp / "c45_board.jsonl"
        c45_board.write_text(
            json.dumps({"seq": 920, "agent": "s980-worker", "text": "@coordinator [done] OK", "time": "2026-11-28 18:00:00"}) + "\n",
            encoding="utf-8",
        )
        c45_log = c45_brain / "conv-s980-worker" / ".system_generated" / "logs" / "transcript.jsonl"
        c45_log.parent.mkdir(parents=True)
        c45_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "created_at": "2026-11-29T00:01:00Z", "content": "Command exited with code 127\nbash: line 1: aletheia: command not found"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-29T00:02:00Z", "content": "Command exited with code 2\nBASELINE_TEST_FAILED: ModuleNotFoundError: No module named 'test_clock_regime_telemetry'"}),
                    json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-11-29T00:03:00Z", "content": "Command exited with code 0\nbash: line 1: aletheia: command not found"}),
                    json.dumps({"step_index": 4, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T00:04:00Z", "input_tokens": 1000, "cache_read_tokens": 460000, "tool_calls": [{"name": "read_file", "args": {"Path": "/tmp/conv/.system_generated/tasks/task-12.log"}}]}),
                    json.dumps({"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T00:05:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c45_members = tmp / "c45_members.json"
        c45_members.write_text(
            json.dumps({"members": {"s980-worker": {"conversation_id": "conv-s980-worker", "killed": True, "phase": "KILLED", "wait_since": 920}}}) + "\n",
            encoding="utf-8",
        )
        c45_wm = tmp / "c45_wm.json"
        c45_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 919,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S9[0-9][0-9]*.md",
                    "last_event_timestamp": "2026-11-29T00:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c45_scan = run_scan(
            watermark_file=c45_wm,
            board_log=c45_board,
            members_file=c45_members,
            audit_dir=c45_aud_dir,
            brain_root=c45_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c45_k03_pats = {x["pattern"] for x in c45_scan["detectors"]["K-03"]["evidence"]}
        _require(
            {"bool==int", "gate-or-state-bleed", "prose-drift"}.issubset(c45_k03_pats)
            and c45_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 2
            and c45_scan["detectors"]["K-02"]["metrics"]["worker_context_overflow_count"] == 1
            and c45_scan["detectors"]["K-02"]["evidence"]["worker_context_overflows"][0]["bulk_read_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-45 K-02/K-03/K-04 controls failed: {c45_scan['detectors']}",
        )
        c45_repeat = run_scan(
            watermark_file=c45_wm,
            board_log=c45_board,
            members_file=c45_members,
            audit_dir=c45_aud_dir,
            brain_root=c45_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c45_repeat["triggered_ids"] == [] and c45_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-45 detectors re-triggered post-advance: {c45_repeat['detectors']}",
        )

        # 2ac. Cycle-46 PREREG unbinding & PATCH_READINESS_REPORT drift (K-03), GPU selftest dtype/struct/CRC/LoRA/IndexKernel + SyntaxError/SyntaxWarning + CLI quota/budget aborts (K-04)
        c46_aud_dir = tmp / "c46_aud"
        c46_aud_dir.mkdir()
        (c46_aud_dir / "AUDIT-S990-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`NEEDS-FIX (HIGH=0, MED=2, LOW=1)`**\n"
            "1. R3-M6: PREREG `required_r5_controls` and `budget_spec` are never bound by `run_s990_check.py`.\n"
            "2. R3-M1: Uncited prose passes, exceeding `PATCH_READINESS_REPORT.md:11` scope phrasing.\n"
            "CLI: `qwen` aborted code 55 (`FatalBudgetExceededError`).\n",
            encoding="utf-8",
        )
        (c46_aud_dir / "AUDIT-S991-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`NEEDS-FIX (HIGH=0, MED=1, LOW=1)`**\n"
            "1. R3-M1: `run_s991_check.py` does not dynamically validate `PREREG` `required_r5_controls`, `thresholds`, or `mutation_gate`.\n"
            "2. R3-L1: `PATCH_READINESS_REPORT.md:44` stale NVML ioctl timing range.\n"
            "CLI: `muse` aborted (HTTP 429 weekly quota).\n",
            encoding="utf-8",
        )
        (c46_aud_dir / "AUDIT-S992-R3.md").write_text(
            "# R3 Audit\n- **Joint Adjudicated R3 Disposition:** **`PASS (HIGH=0, MED=0, LOW=0)`**\n"
            "Clean zero-finding audit.\n",
            encoding="utf-8",
        )
        c46_brain = tmp / "c46_brain"
        c46_board = tmp / "c46_board.jsonl"
        c46_board.write_text(
            json.dumps(
                {
                    "seq": 930,
                    "agent": "council-s991",
                    "text": "@coordinator [BLOCKER] muse exec failed with HTTP 429: Subscription quota exhausted.",
                    "time": "2026-11-28 19:00:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c46_log = c46_brain / "conv-s990-gpu" / ".system_generated" / "logs" / "transcript.jsonl"
        c46_log.parent.mkdir(parents=True)
        c46_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "created_at": "2026-11-29T01:01:00Z", "content": "Command exited with code 1\nSyntaxError: cannot delete function call"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-29T01:02:00Z", "content": "Command exited with code 1\n<stdin>:13: SyntaxWarning: \"\\|\" is an invalid escape sequence"}),
                    json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-11-29T01:03:00Z", "content": "Command exited with code 1\n/__w/pytorch/pytorch/aten/src/ATen/native/cuda/IndexKernel.cu:111: Assertion `idx` failed."}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "created_at": "2026-11-29T01:04:00Z", "content": "Command exited with code 1\nRuntimeError: expected mat1 and mat2 to have the same dtype"}),
                    json.dumps({"step_index": 5, "type": "GENERIC", "created_at": "2026-11-29T01:05:00Z", "content": "Command exited with code 1\nstruct.error: pack expected 28 items for packing (got 30)"}),
                    json.dumps({"step_index": 6, "type": "GENERIC", "created_at": "2026-11-29T01:06:00Z", "content": "Command exited with code 1\nGateFailureError: Mock SLQW header CRC mismatch"}),
                    json.dumps({"step_index": 7, "type": "GENERIC", "created_at": "2026-11-29T01:07:00Z", "content": "Command exited with code 1\nGateFailureError: LoRA vector length mismatch"}),
                    json.dumps({"step_index": 8, "type": "GENERIC", "created_at": "2026-11-29T01:08:00Z", "content": "Command exited with code 0\nSyntaxError: cannot delete function call"}),
                    json.dumps({"step_index": 9, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T01:09:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c46_members = tmp / "c46_members.json"
        c46_members.write_text(
            json.dumps({"members": {"s990-gpu": {"conversation_id": "conv-s990-gpu", "killed": True, "phase": "KILLED", "wait_since": 930}}}) + "\n",
            encoding="utf-8",
        )
        c46_wm = tmp / "c46_wm.json"
        c46_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 929,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S9[0-9][0-9]*.md",
                    "last_event_timestamp": "2026-11-29T01:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c46_scan = run_scan(
            watermark_file=c46_wm,
            board_log=c46_board,
            members_file=c46_members,
            audit_dir=c46_aud_dir,
            brain_root=c46_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c46_k03_pats = {x["pattern"] for x in c46_scan["detectors"]["K-03"]["evidence"]}
        _require(
            {"gate-or-state-bleed", "prose-drift"}.issubset(c46_k03_pats)
            and c46_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 2
            and c46_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 5
            and c46_scan["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] >= 3,
            "SELF_TEST_FAILED",
            f"Cycle-46 K-03/K-04 controls failed: {c46_scan['detectors']}",
        )
        c46_repeat = run_scan(
            watermark_file=c46_wm,
            board_log=c46_board,
            members_file=c46_members,
            audit_dir=c46_aud_dir,
            brain_root=c46_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c46_repeat["triggered_ids"] == [] and c46_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-46 detectors re-triggered post-advance: {c46_repeat['detectors']}",
        )

        # 2ad. Cycle-47 Unicode NFKC/Cf & text-gate patterns (K-03) + python3 -c SyntaxError / SyntaxWarning / -I CWD ModuleNotFoundError (K-04)
        c47_aud_dir = tmp / "c47_aud"
        c47_aud_dir.mkdir()
        (c47_aud_dir / "AUDIT-S993-R5.md").write_text(
            "# R5 Audit\n- **Joint Adjudicated R5 Disposition:** **`NEEDS-FIX (HIGH=2, MED=2, LOW=0)`**\n"
            "1. R5-H1: primary_docs omit `_ALL_HIDDEN_UNICODE` scan (`n\\u200bot` passes); `NFKC` omitted for fullwidth homoglyphs.\n"
            "2. R5-M1: whole-doc fallback in `_conflict_evidence_opposes` and exotic apostrophes evade `_expand_contractions`.\n",
            encoding="utf-8",
        )
        (c47_aud_dir / "AUDIT-S994-R2.md").write_text(
            "# R2 Audit\n- **Joint Adjudicated R2 Disposition:** **`NEEDS-FIX (HIGH=1, MED=1, LOW=0)`**\n"
            "1. R2-H1: Unicode `Cf` hidden-unicode split bypasses gate because `no NFKC` folding was applied.\n"
            "2. R2-M1: multiline/newline-split calls erase argument tokens.\n",
            encoding="utf-8",
        )
        c47_brain = tmp / "c47_brain"
        c47_board = tmp / "c47_board.jsonl"
        c47_board.write_text(
            json.dumps({"seq": 940, "agent": "s993-worker", "text": "@coordinator [done] OK", "time": "2026-11-28 20:00:00"}) + "\n",
            encoding="utf-8",
        )
        c47_log = c47_brain / "conv-s993-worker" / ".system_generated" / "logs" / "transcript.jsonl"
        c47_log.parent.mkdir(parents=True)
        c47_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "created_at": "2026-11-29T02:01:00Z", "content": "Command exited with code 1\nSyntaxError: unexpected character after line continuation character"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-29T02:02:00Z", "content": 'Command exited with code 0\n<stdin>:12: SyntaxWarning: "\\u" is an invalid escape sequence'}),
                    json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-11-29T02:03:00Z", "content": "Command exited with code 1\nModuleNotFoundError: No module named 'run_s993_check'"}),
                    json.dumps({"step_index": 4, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T02:04:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c47_members = tmp / "c47_members.json"
        c47_members.write_text(
            json.dumps({"members": {"s993-worker": {"conversation_id": "conv-s993-worker", "killed": True, "phase": "KILLED", "wait_since": 940}}}) + "\n",
            encoding="utf-8",
        )
        c47_wm = tmp / "c47_wm.json"
        c47_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 939,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S9[0-9][0-9]*.md",
                    "last_event_timestamp": "2026-11-29T02:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c47_scan = run_scan(
            watermark_file=c47_wm,
            board_log=c47_board,
            members_file=c47_members,
            audit_dir=c47_aud_dir,
            brain_root=c47_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c47_k03_pats = {x["pattern"] for x in c47_scan["detectors"]["K-03"]["evidence"]}
        _require(
            "unicode-or-text-gate-gap" in c47_k03_pats
            and c47_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 2,
            "SELF_TEST_FAILED",
            f"Cycle-47 K-03/K-04 controls failed: {c47_scan['detectors']}",
        )
        c47_repeat = run_scan(
            watermark_file=c47_wm,
            board_log=c47_board,
            members_file=c47_members,
            audit_dir=c47_aud_dir,
            brain_root=c47_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c47_repeat["triggered_ids"] == [] and c47_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-47 detectors re-triggered post-advance: {c47_repeat['detectors']}",
        )

        # 2ae. Cycle-48 Mn/U+034F/U+2800 (K-03), Qwen RC=53 + Xid 119 / GPU_NEEDS_RESET + -W error invalid escape + >400B exit-0 header false-positive guard (K-04)
        c48_aud_dir = tmp / "c48_aud"
        c48_aud_dir.mkdir()
        (c48_aud_dir / "AUDIT-S995-R6.md").write_text(
            "# R6 Audit\n- **Joint Adjudicated R6 Disposition:** **`NEEDS-FIX (HIGH=1, MED=0, LOW=0)`**\n"
            "1. R6-H1: combining marks (`Mn`), `U+034F`, `U+2800`, and unmapped non-ASCII Latin pass gate.\n"
            "qwen qwen4-max initial 14-turn run exited RC=53.\n",
            encoding="utf-8",
        )
        (c48_aud_dir / "AUDIT-S996-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX (HIGH=1, MED=0, LOW=0)`**\n"
            "1. R1-H1: combining diacritics (`Mn`) and CGJ `U+034F` bypass negation scanner.\n",
            encoding="utf-8",
        )
        c48_brain = tmp / "c48_brain"
        c48_board = tmp / "c48_board.jsonl"
        c48_board.write_text(
            json.dumps(
                {
                    "seq": 950,
                    "agent": "s995-gpu",
                    "text": "@coordinator [blocker] Blocked on host GPU0 Xid 119 (NV_ERR_RESET_REQUIRED); nvidia-smi [GPU requires reset].",
                    "time": "2026-11-28 21:00:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        trunc_hdr = (
            "Created At: 2026-11-28T21:00:00-06:00\nCompleted At: 2026-11-28T21:00:01-06:00\n"
            + "The tool's output was truncated due to being too long. You can find the full output in a file at "
            + "file:///tmp/" + ("x" * 220) + "/steps/37/output.txt.\n\n"
            + "Here is a preview with the middle of the output truncated:\n"
            + "Created At: 2026-11-28T21:00:00-06:00\nCompleted At: 2026-11-28T21:00:01-06:00\n"
            + "Command exited with code 0.\n\nCommand output:\nSyntaxError: cannot delete function call\n"
        )
        c48_log = c48_brain / "conv-s995-worker" / ".system_generated" / "logs" / "transcript.jsonl"
        c48_log.parent.mkdir(parents=True)
        c48_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "created_at": "2026-11-29T03:01:00Z", "content": trunc_hdr}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-29T03:02:00Z", "content": "Created At: 2026-11-28T21:02:00-06:00\nTask: conv-s995-worker/task-10\nStatus: DONE\nLog output:\n/usr/bin/python3: No module named aletheia"}),
                    json.dumps({"step_index": 3, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-29T03:03:00Z", "content": "Task id \"conv-s995-worker/task-10\" finished with result:\nCommand exited with code 1.\n\nCommand output:\n/usr/bin/python3: No module named aletheia"}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "created_at": "2026-11-29T03:04:00Z", "content": 'Command exited with code 1\nSyntaxError: "\\m" is an invalid escape sequence.'}),
                    json.dumps({"step_index": 5, "type": "GENERIC", "created_at": "2026-11-29T03:05:00Z", "content": "Command exited with code 2\nERROR[GPU_COMPUTE_BUSY]: active GPU compute apps present: ['[N/A], [N/A], [N/A]']"}),
                    json.dumps({"step_index": 6, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-29T03:06:00Z", "content": "Task id \"conv-s995-worker/task-20\" finished with result:\nCommand exited with code 53."}),
                    json.dumps({"step_index": 7, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T03:07:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c48_members = tmp / "c48_members.json"
        c48_members.write_text(
            json.dumps({"members": {"s995-gpu": {"conversation_id": "conv-s995-worker", "killed": True, "phase": "KILLED", "wait_since": 950}}}) + "\n",
            encoding="utf-8",
        )
        c48_wm = tmp / "c48_wm.json"
        c48_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 949,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S9[0-9][0-9]*.md",
                    "last_event_timestamp": "2026-11-29T03:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c48_scan = run_scan(
            watermark_file=c48_wm,
            board_log=c48_board,
            members_file=c48_members,
            audit_dir=c48_aud_dir,
            brain_root=c48_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c48_k03_pats = {x["pattern"] for x in c48_scan["detectors"]["K-03"]["evidence"]}
        _require(
            "unicode-or-text-gate-gap" in c48_k03_pats
            and c48_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 2
            and c48_scan["detectors"]["K-04"]["metrics"]["probe_live_gpu_failure_count"] == 2
            and c48_scan["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 2,
            "SELF_TEST_FAILED",
            f"Cycle-48 K-03/K-04 controls failed: {c48_scan['detectors']}",
        )
        c48_repeat = run_scan(
            watermark_file=c48_wm,
            board_log=c48_board,
            members_file=c48_members,
            audit_dir=c48_aud_dir,
            brain_root=c48_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c48_repeat["triggered_ids"] == [] and c48_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-48 detectors re-triggered post-advance: {c48_repeat['detectors']}",
        )

        # 2af. Cycle-49 PREREG gate-scope split + Lean comment/string lexer + retraction (K-03), NULL_MUTANT_KILLED/LEAN4_NON_INIT_IMPORT/pycache_count/time RC=127/Qwen RC=55 (K-04)
        c49_aud_dir = tmp / "c49_aud"
        c49_aud_dir.mkdir()
        (c49_aud_dir / "AUDIT-S997-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX (HIGH=1, MED=2, LOW=0)`**\n"
            "1. R1-H1: `pure_q_ast_and_r5_and_audit_pass` silently renamed to `pure_q_ast_and_r5_pass`; `STAGE1_REPORT.md` claims `leanchecker` on static-only path.\n"
            "2. R1-M1: `parse_lean_constants` uses unstripped `src_text` and misparses char literal `'\"'` swallowing `sorry`.\n",
            encoding="utf-8",
        )
        (c49_aud_dir / "AUDIT-S998-R1.md").write_text(
            "# R1 Audit\n- **Joint Adjudicated R1 Disposition:** **`NEEDS-FIX (HIGH=1, MED=1, LOW=0)`**\n"
            "1. R1-H1: `pure_q_ast_and_r5_and_audit_pass` unbound and `run_live_lean=False` unconditionally writes `STAGE1_REPORT` pass.\n"
            "2. R1-M1: `strip_lean_comments` is not a Lean lexer and masks real imports; CSS `@media { :dir(rtl) { margin-left: 8px; } }` bypasses check.\n",
            encoding="utf-8",
        )
        (c49_aud_dir / "AUDIT-S999-R8.md").write_text(
            "# R8 Audit\n- **Joint Adjudicated R8 Disposition:** **`PASS (HIGH=0, MED=1, LOW=2)`**\n"
            "1. R8-M1: `_is_short_retraction_sentence` exempts short follow-up retractions.\n",
            encoding="utf-8",
        )
        c49_brain = tmp / "c49_brain"
        c49_board = tmp / "c49_board.jsonl"
        c49_board.write_text(
            json.dumps({"seq": 960, "agent": "s997-cpu", "text": "@coordinator [done] OK", "time": "2026-11-28 22:00:00"}) + "\n",
            encoding="utf-8",
        )
        c49_log = c49_brain / "conv-s997-worker" / ".system_generated" / "logs" / "transcript.jsonl"
        c49_log.parent.mkdir(parents=True)
        c49_log.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "GENERIC", "created_at": "2026-11-29T04:01:00Z", "content": "Command exited with code 2\n[aletheia] ERROR NULL_MUTANT_KILLED: STAGE1_VERDICT_PARITY"}),
                    json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-11-29T04:02:00Z", "content": 'Command exited with code 1\n"code": "LEAN4_NON_INIT_IMPORT"'}),
                    json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-11-29T04:03:00Z", "content": 'Command exited with code 1\n"pycache_count": 3'}),
                    json.dumps({"step_index": 4, "type": "GENERIC", "created_at": "2026-11-29T04:04:00Z", "content": "Command exited with code 0\nbash: line 1: time: command not found\nRC=127"}),
                    json.dumps({"step_index": 5, "type": "GENERIC", "created_at": "2026-11-29T04:05:00Z", "content": 'Command exited with code 0\n"pycache_count": 0'}),
                    json.dumps({"step_index": 6, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-29T04:06:00Z", "content": 'Task id "conv-s997-worker/task-58" finished with result:\nCommand exited with code 55.'}),
                    json.dumps({"step_index": 7, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T04:07:00Z", "input_tokens": 1000, "cache_read_tokens": 1000, "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done]"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c49_members = tmp / "c49_members.json"
        c49_members.write_text(
            json.dumps({"members": {"s997-cpu": {"conversation_id": "conv-s997-worker", "killed": True, "phase": "KILLED", "wait_since": 960}}}) + "\n",
            encoding="utf-8",
        )
        c49_wm = tmp / "c49_wm.json"
        c49_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 959,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S9[0-9][0-9]*.md",
                    "last_event_timestamp": "2026-11-29T04:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c49_scan = run_scan(
            watermark_file=c49_wm,
            board_log=c49_board,
            members_file=c49_members,
            audit_dir=c49_aud_dir,
            brain_root=c49_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c49_k03_pats = {x["pattern"] for x in c49_scan["detectors"]["K-03"]["evidence"]}
        _require(
            {"gate-or-state-bleed", "lean-interp-or-drift", "unicode-or-text-gate-gap"}.issubset(c49_k03_pats)
            and c49_scan["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 4
            and c49_scan["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-49 K-03/K-04 controls failed: {c49_scan['detectors']}",
        )
        c49_repeat = run_scan(
            watermark_file=c49_wm,
            board_log=c49_board,
            members_file=c49_members,
            audit_dir=c49_aud_dir,
            brain_root=c49_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c49_repeat["triggered_ids"] == [] and c49_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-49 detectors re-triggered post-advance: {c49_repeat['detectors']}",
        )

        # 2ag. Cycle-50 controls: BypassSandbox chaining (#5077), Permission prompt timeout,
        #      SyntaxWarning invalid escape, S208/S209 AST+Lean patterns, & false-positive suppression
        #      for planned post-reboot headers + "non-vacuous" audits.
        _require(_has_unsandboxed_shell_chain('cd "$HOME/r" && git push') is True, "SELF_TEST_FAILED", "chain check missed &&")
        _require(_has_unsandboxed_shell_chain('git -C "$HOME/r" push origin main') is False, "SELF_TEST_FAILED", "chain check FP on -C")
        _require(_has_unsandboxed_shell_chain('git commit -s -m "a && b; ok"') is False, "SELF_TEST_FAILED", "chain check FP on double-quoted &&")
        _require(_has_unsandboxed_shell_chain("git commit -s -m 'a && b; $(ok)'") is False, "SELF_TEST_FAILED", "chain check FP on single-quoted $(")
        _require(_has_unsandboxed_shell_chain('git commit -s -m "bad $(date)"') is True, "SELF_TEST_FAILED", "chain check missed double-quoted $(")

        c50_aud_dir = tmp / "c50_audits"
        c50_aud_dir.mkdir()
        (c50_aud_dir / "AUDIT-S996C50-R2.md").write_text(
            "Overall Verdict: PASS (0H / 1M / 1L)\n"
            "All 18/18 pure-Init theorems verified non-vacuous.\n"
            "MED-1: pure_q_ast __globals__ bypass and Fraction.__new__ allow arbitrary calls; set_option bypass.\n",
            encoding="utf-8",
        )
        (c50_aud_dir / "AUDIT-S997C50-R2.md").write_text(
            "Overall Verdict: PASS (0H / 0M / 2L)\n"
            "All 21/21 theorems verified non-vacuous.\n"
            'LOW-1: AnnAssign NamedExpr bypass in AST gate; r#"sorry"# delimiter and leanOptions missed.\n',
            encoding="utf-8",
        )
        c50_brain = tmp / "c50_brain"
        c50_board = tmp / "c50_board.jsonl"
        c50_board.write_text(
            json.dumps({"seq": 970, "agent": "s998-shipper", "text": "@coordinator [done] OK", "time": "2026-11-29 00:10:00"}) + "\n",
            encoding="utf-8",
        )
        c50_wlog = c50_brain / "conv-s998-shipper" / ".system_generated" / "logs" / "transcript.jsonl"
        c50_wlog.parent.mkdir(parents=True)
        c50_wlog.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "step_index": 1,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-29T05:01:00Z",
                            "input_tokens": 1000,
                            "cache_read_tokens": 1000,
                            "tool_calls": [
                                {
                                    "name": "run_command",
                                    "args": {
                                        "BypassSandbox": True,
                                        "CommandLine": 'cd "$HOME/repo" && git push origin br && gh pr view 1',
                                    },
                                }
                            ],
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 2,
                            "type": "GENERIC",
                            "created_at": "2026-11-29T05:02:00Z",
                            "content": "Permission prompt for action 'command' timed out waiting for user response",
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 3,
                            "type": "GENERIC",
                            "created_at": "2026-11-29T05:03:00Z",
                            "content": "Command exited with code 1\nSyntaxWarning: invalid escape sequence '\\m'",
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 4,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-29T05:04:00Z",
                            "input_tokens": 1000,
                            "cache_read_tokens": 1000,
                            "tool_calls": [{"name": "post_message", "args": {"text": "@coordinator [done] OK"}}],
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c50_clog = tmp / "c50_coord_transcript.jsonl"
        c50_clog.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "USER_INPUT", "created_at": "2026-11-29T05:05:00Z", "content": "post-reboot crash recovery after kernel panic"}),
                    json.dumps(
                        {
                            "step_index": 2,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-29T05:06:00Z",
                            "tool_calls": [
                                {
                                    "name": "run_command",
                                    "args": {
                                        "BypassSandbox": True,
                                        "CommandLine": "git -C $HOME/repo push origin br && gh pr view 1",
                                    },
                                }
                            ],
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c50_members = tmp / "c50_members.json"
        c50_members.write_text(
            json.dumps({"members": {"s998-shipper": {"conversation_id": "conv-s998-shipper", "killed": True, "phase": "KILLED", "wait_since": 970}}}) + "\n",
            encoding="utf-8",
        )
        c50_wm = tmp / "c50_wm.json"
        c50_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 969,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[67]C50*.md",
                    "last_event_timestamp": "2026-11-29T05:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c50_pos = run_scan(
            watermark_file=c50_wm,
            board_log=c50_board,
            members_file=c50_members,
            transcript=c50_clog,
            audit_dir=c50_aud_dir,
            brain_root=c50_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c50_pos_pats = {x["pattern"] for x in c50_pos["detectors"]["K-03"]["evidence"]}
        _require(
            {"ast-or-slot-bypass", "lean-interp-or-drift"}.issubset(c50_pos_pats)
            and "vacuous-or-sass-gap" not in c50_pos_pats
            and c50_pos["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 4
            and c50_pos["detectors"]["K-06"]["metrics"]["oom_crash_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-50 positive controls failed: {c50_pos['detectors']}",
        )
        c50_repeat = run_scan(
            watermark_file=c50_wm,
            board_log=c50_board,
            members_file=c50_members,
            transcript=c50_clog,
            audit_dir=c50_aud_dir,
            brain_root=c50_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c50_repeat["triggered_ids"] == [] and c50_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-50 detectors re-triggered post-advance: {c50_repeat['detectors']}",
        )

        # Negative controls: standalone BypassSandbox commands, planned post-reboot headers, non-vacuous audits
        c50n_aud_dir = tmp / "c50n_audits"
        c50n_aud_dir.mkdir()
        (c50n_aud_dir / "AUDIT-S994C50-R2.md").write_text(
            "Joint Adjudicated Verdict: PASS (HIGH=0, MED=0, LOW=1)\nAll 21/21 theorems verified non-vacuous.\n",
            encoding="utf-8",
        )
        (c50n_aud_dir / "AUDIT-S995C50-R2.md").write_text(
            "Final Verdict: PASS (0H / 0M / 1L)\nAll 18/18 theorems verified non vacuous.\n",
            encoding="utf-8",
        )
        c50n_board = tmp / "c50n_board.jsonl"
        c50n_board.write_text(
            json.dumps({"seq": 980, "agent": "s999-shipper", "text": "@coordinator [done] OK", "time": "2026-11-29 00:15:00"}) + "\n",
            encoding="utf-8",
        )
        c50n_wlog = c50_brain / "conv-s999-shipper" / ".system_generated" / "logs" / "transcript.jsonl"
        c50n_wlog.parent.mkdir(parents=True)
        c50n_wlog.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "step_index": 1,
                            "type": "PLANNER_RESPONSE",
                            "created_at": "2026-11-29T06:01:00Z",
                            "input_tokens": 1000,
                            "cache_read_tokens": 1000,
                            "tool_calls": [
                                {"name": "run_command", "args": {"BypassSandbox": True, "CommandLine": 'git -C "$HOME/repo" push origin br'}},
                                {"name": "post_message", "args": {"text": "@coordinator [done] OK"}},
                            ],
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c50n_clog = tmp / "c50n_coord_transcript.jsonl"
        c50n_clog.write_text(
            "\n".join(
                [
                    json.dumps({"step_index": 1, "type": "SYSTEM_MESSAGE", "created_at": "2026-11-29T06:02:00Z", "content": "Queued Immediately Post-Reboot — GPU0 Online"}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": "2026-11-29T06:03:00Z", "content": "Post-Reboot Hardware & Automation Restored.", "tool_calls": [{"name": "run_command", "args": {"BypassSandbox": True, "CommandLine": "gh pr view 1 --json headRefOid 2>/dev/null"}}]}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c50n_members = tmp / "c50n_members.json"
        c50n_members.write_text(
            json.dumps({"members": {"s999-shipper": {"conversation_id": "conv-s999-shipper", "killed": True, "phase": "KILLED", "wait_since": 980}}}) + "\n",
            encoding="utf-8",
        )
        c50n_wm = tmp / "c50n_wm.json"
        c50n_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 979,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[45]C50*.md",
                    "last_event_timestamp": "2026-11-29T06:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c50_neg = run_scan(
            watermark_file=c50n_wm,
            board_log=c50n_board,
            members_file=c50n_members,
            transcript=c50n_clog,
            audit_dir=c50n_aud_dir,
            brain_root=c50_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c50_neg["detectors"]["K-03"]["metrics"]["new_audits_scanned"] == 2
            and c50_neg["detectors"]["K-03"]["metrics"]["recurring_pattern_count"] == 0
            and c50_neg["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 0
            and c50_neg["detectors"]["K-06"]["metrics"]["oom_crash_count"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-50 negative controls false-positived: {c50_neg['detectors']}",
        )

        # 2ah. Cycle-51 controls: K-03 sorryAx / r#"..."# passing-prose false-positive suppression,
        #      plus R5 self-throw/range-guard mask, bool-as-int variants, tautology, AST For/While/With,
        #      non-recursive ELF hygiene, moreLeanArgs, & C11 sanitizer/ISA/static-lean gates.
        c51_aud_dir = tmp / "c51_audits"
        c51_aud_dir.mkdir()
        (c51_aud_dir / "AUDIT-S992C51-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=1, MED=2, LOW=1)\n"
            "1. HIGH-1: unconditional require_ok(False, 'bad') self-throw; bool subclasses int; tautology.\n"
            "2. MED-1: AST scanner skips For, While, With; non-recursive walk lacks ELF magic scan.\n"
            "3. MED-2: lakefile allows moreLeanArgs; --static-lean emits KG-1 PASS; without -fno-sanitize-recover=all.\n",
            encoding="utf-8",
        )
        (c51_aud_dir / "AUDIT-S993C51-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=1, MED=2, LOW=1)\n"
            "1. HIGH-1: early parameter/range guards instead of named semantic invariants; `bool`-as-`int`; tautological.\n"
            "2. MED-1: skipping For, While, With in AST gate; omits \\x7fELF magic scan; accepted 0.0 GiB VRAM.\n"
            "3. MED-2: ignores [[lean_lib]] moreLeanArgs; ignores cpu_features; evades dsimp.\n",
            encoding="utf-8",
        )
        c51_wm = tmp / "c51_wm.json"
        c51_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 0,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[23]C51*.md",
                    "last_event_timestamp": "2026-11-29T18:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c51_pos = run_scan(watermark_file=c51_wm, audit_dir=c51_aud_dir, skip_temp_scan=True, advance=True)
        c51_pats = {x["pattern"] for x in c51_pos["detectors"]["K-03"]["evidence"]}
        _require(
            {
                "bool==int",
                "prose-drift",
                "lean-interp-or-drift",
                "ast-or-slot-bypass",
                "gate-or-state-bleed",
                "r5-self-throw-or-guard-mask",
            }.issubset(c51_pats),
            "SELF_TEST_FAILED",
            f"Cycle-51 positive controls missing expected K-03 patterns: {c51_pos['detectors']['K-03']}",
        )
        c51_repeat = run_scan(watermark_file=c51_wm, audit_dir=c51_aud_dir, skip_temp_scan=True, advance=True)
        _require(
            c51_repeat["triggered_ids"] == [] and c51_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-51 detectors re-triggered post-advance: {c51_repeat['detectors']}",
        )

        c51n_aud_dir = tmp / "c51n_audits"
        c51n_aud_dir.mkdir()
        (c51n_aud_dir / "AUDIT-S990C51-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=1)\n"
            "VerifyAxioms.lean RC=0 (LIVE_AXIOM_EXACT_MATCH=1, 0 Classical.choice/propext/Quot.sound/sorryAx).\n"
            'Live probes verified S212-L2 Char/r#"..."# succeed, S212-L3 PG_CERT_LEN fails (no self-throws).\n',
            encoding="utf-8",
        )
        (c51n_aud_dir / "AUDIT-S991C51-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=1)\n"
            "lake env lean VerifyAxioms.lean RC=0 (0 Classical.choice/propext/Quot.sound/sorryAx).\n"
            'strip_lean_comments handles s!"..." and m!"..." plus r#"..."# raw literals; handles r#"..."#/s!"..."/m!"..." and fails closed on foo!"bad".\n',
            encoding="utf-8",
        )
        c51n_wm = tmp / "c51n_wm.json"
        c51n_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 0,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[01]C51*.md",
                    "last_event_timestamp": "2026-11-29T18:05:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c51_neg = run_scan(watermark_file=c51n_wm, audit_dir=c51n_aud_dir, skip_temp_scan=True, advance=True)
        _require(
            c51_neg["detectors"]["K-03"]["metrics"]["new_audits_scanned"] == 2
            and c51_neg["detectors"]["K-03"]["metrics"]["recurring_pattern_count"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-51 negative controls false-positived on sorryAx/r#: {c51_neg['detectors']['K-03']}",
        )

        # 2ai. Cycle-52 controls: K-03 false-positive suppression (CLOSED/CLOSED rows, 0 HIGH / 0 MED / 0 LOW,
        #      Not a Bug/Tautology, type(x) is int Fix prose, object_pairs_hook enforcement, -1e999 blocked),
        #      plus Wave-27 recurring patterns (unpreregistered KG, 1e999->inf, Fraction**Fraction, TryStar,
        #      raw int ast.Div, vars/dir reflection, NVML physical bounds, ZSqrt2/2x2 minor/X-X=0, hit `RC=55`).
        c52_aud_dir = tmp / "c52_audits"
        c52_aud_dir.mkdir()
        (c52_aud_dir / "AUDIT-S994C52-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=1, MED=3, LOW=1)\n"
            "1. H1: hardcoded `(6+5*phi)` literals disconnected; `X - X = 0` self-differences tautology; `acc_01 = [True]*10`.\n"
            "2. M1: unpreregistered `KG-2` conjunct; `1e999 -> inf` via `parse_float` default.\n"
            "3. M2: `Fraction(2, 1) ** Fraction(1, 2)` fractional powers; omits `ast.TryStar`; `validate_nvml_telemetry` lacks physical bounds.\n"
            "Note: initial qwen run hit `RC=55` at 600.798s.\n",
            encoding="utf-8",
        )
        (c52_aud_dir / "AUDIT-S995C52-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=0, MED=4, LOW=1)\n"
            "1. M1: unvalidated passthrough `rank1_sepi_bits`; missing scalar domain bounds; `uses == rather than type(x) is int`.\n"
            "2. M2: `raw int division` in exact-Q (`ast.Div`); `vars`/`dir` reflection bypass; `nvml_telemetry` not cross-checked.\n"
            "3. M3: `u*u = 2*d*d` degenerate over `Int`; without proving any 2x2 minor; `analytical_guarantee` overstates proof scope.\n",
            encoding="utf-8",
        )
        c52_wm = tmp / "c52_wm.json"
        c52_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 0,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[45]C52*.md",
                    "last_event_timestamp": "2026-11-29T21:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c52_pos = run_scan(watermark_file=c52_wm, audit_dir=c52_aud_dir, skip_temp_scan=True, advance=True)
        c52_pats = {x["pattern"] for x in c52_pos["detectors"]["K-03"]["evidence"]}
        _require(
            {
                "bool==int",
                "prose-drift",
                "lean-interp-or-drift",
                "ast-or-slot-bypass",
                "gate-or-state-bleed",
            }.issubset(c52_pats)
            and c52_pos["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-52 positive controls mismatch: {c52_pos['detectors']}",
        )
        c52_repeat = run_scan(watermark_file=c52_wm, audit_dir=c52_aud_dir, skip_temp_scan=True, advance=True)
        _require(
            c52_repeat["triggered_ids"] == [] and c52_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-52 detectors re-triggered post-advance: {c52_repeat['detectors']}",
        )

        c52n_aud_dir = tmp / "c52n_audits"
        c52n_aud_dir.mkdir()
        (c52n_aud_dir / "AUDIT-S990C52-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (ALL 8/8 R1 CLOSED; 0 HIGH / 0 MED / 0 LOW DEFECTS) — HIGH=0, MED=0, LOW=0\n"
            "| **`S990-L4`** | Skips `protected theorem` | **`CLOSED`** | `CLOSED` / `CLOSED` | `VerifyAxioms.lean` matches |\n",
            encoding="utf-8",
        )
        (c52n_aud_dir / "AUDIT-S991C52-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=2)\n"
            "| **`S991-M2`** | `MED` | `CLOSED` / `CLOSED` | **CLOSED** (`x.py:1`): strict `type(x) is int` rejects `bool`; `unknown 64-bit throttle bits` enforced |\n"
            "Ledger: Direct `cap_upper_viol` parity `< 1e-12`; -1e999 JSON overflow (`nonbinary_acc_norm`, `bool_acc_01`) all 17/17 blocked.\n",
            encoding="utf-8",
        )
        (c52n_aud_dir / "AUDIT-S992C52-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: PASS (HIGH=0, MED=0, LOW=1)\n"
            "Verified Genuine Validation-Rollback (Not a Bug/Tautology); loads_strict_json enforces `object_pairs_hook` duplicate-key rejection; checks unknown 64-bit throttle bits.\n",
            encoding="utf-8",
        )
        c52n_wm = tmp / "c52n_wm.json"
        c52n_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 0,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[012]C52*.md",
                    "last_event_timestamp": "2026-11-29T21:05:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c52_neg = run_scan(watermark_file=c52n_wm, audit_dir=c52n_aud_dir, skip_temp_scan=True, advance=True)
        _require(
            c52_neg["detectors"]["K-03"]["metrics"]["new_audits_scanned"] == 3
            and c52_neg["detectors"]["K-03"]["metrics"]["recurring_pattern_count"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-52 negative controls false-positived: {c52_neg['detectors']['K-03']}",
        )

        # 2aj. Cycle-53 controls: K-02 benchmark/external-CLI token FP suppression,
        #      K-04 ERROR[EXEC_TIMEOUT] + file_size_limit_exceeded + audit-check RC=55 isolation,
        #      and Wave-28 K-03 AST/underflow/copysign/scope patterns.
        c53_aud_dir = tmp / "c53_audits"
        c53_aud_dir.mkdir()
        (c53_aud_dir / "AUDIT-S996C53-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=0, MED=2, LOW=2)\n"
            "1. M1: exact-Q omits `ast.AugAssign`; `bad_global_attrs` omits `spawnv*`; `[float][0]` bypass.\n"
            "2. M2: `1e-999 -> 0.0` underflow; `-0.0 == 0.0`; `analytical_guarantee_scope` claims `phi''(t)` changes sign on (0, 1].\n",
            encoding="utf-8",
        )
        (c53_aud_dir / "AUDIT-S997C53-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=0, MED=2, LOW=2)\n"
            "1. M1: `LABEL_FREE_GUARDED_FUNCS` skips `ast.Subscript` split-literal label; skips `Lambda` default expressions.\n"
            "2. M2: `immutable_anchors` partially unbound; `PARTIAL_UNLOCK` hardcodes 0.05; `enforce_full_eval_count=False`; false domain claim; exponent underflow to 0.0.\n",
            encoding="utf-8",
        )
        c53_brain = tmp / "c53_brain"
        c53_board = tmp / "c53_board.jsonl"
        c53_board.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "seq": 1001,
                            "agent": "council-s996",
                            "text": (
                                "@coordinator [done] vibe 3.1.4 (mistral-large-4-0) PASS 0H/0M/1L (155,265 tok, 3 steps); "
                                "qwen 0.29.0 (qwen4-max) NEEDS-FIX 0H/1M/5L (2,525,293 tok, 6 turns). "
                                "M1 3,510,060 token sum verified."
                            ),
                            "time": "2026-11-29 22:05:00",
                        }
                    ),
                    json.dumps(
                        {
                            "seq": 1002,
                            "agent": "probe-s996",
                            "text": "@coordinator [done] GPU run finished cleanly.",
                            "time": "2026-11-29 22:10:00",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c53_w1 = c53_brain / "conv-c53-probe" / ".system_generated" / "logs" / "transcript.jsonl"
        c53_w1.parent.mkdir(parents=True)
        c53_w1.write_text(
            json.dumps(
                {
                    "step_index": 10,
                    "type": "SYSTEM_MESSAGE",
                    "created_at": "2026-11-29T22:08:00Z",
                    "content": "Command exited with code 2\nERROR[EXEC_TIMEOUT]: guarded command exceeded timeout_seconds=900",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c53_w2 = c53_brain / "conv-c53-council" / ".system_generated" / "logs" / "transcript.jsonl"
        c53_w2.parent.mkdir(parents=True)
        c53_w2.write_text(
            json.dumps(
                {
                    "step_index": 12,
                    "type": "GENERIC",
                    "created_at": "2026-11-29T22:04:00Z",
                    "content": (
                        "Command exited with code 1\n"
                        "qwen aborted `RC=55`\n"
                        '{"safety_scan": {"clean": false, "skipped_files": [{"file": "AUDIT_LOG.md", "reason": "file_size_limit_exceeded"}]}, "leak_findings": []}'
                    ),
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c53_members = tmp / "c53_members.json"
        c53_members.write_text(
            json.dumps(
                {
                    "members": {
                        "probe-s996": {"conversation_id": "conv-c53-probe", "killed": True, "phase": "KILLED", "wait_since": 1002},
                        "council-s996": {"conversation_id": "conv-c53-council", "killed": True, "phase": "KILLED", "wait_since": 1001},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c53_wm = tmp / "c53_wm.json"
        c53_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 1000,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[67]C53*.md",
                    "last_event_timestamp": "2026-11-29T22:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c53_pos = run_scan(
            watermark_file=c53_wm,
            board_log=c53_board,
            members_file=c53_members,
            audit_dir=c53_aud_dir,
            brain_root=c53_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c53_pats = {x["pattern"] for x in c53_pos["detectors"]["K-03"]["evidence"]}
        _require(
            c53_pos["detectors"]["K-02"]["metrics"]["worker_token_alert_count"] == 0
            and c53_pos["detectors"]["K-02"]["metrics"]["peak_context_tokens"] == 0
            and {"ast-or-slot-bypass", "gate-or-state-bleed", "prose-drift"}.issubset(c53_pats)
            and c53_pos["detectors"]["K-04"]["metrics"]["probe_wall_overrun_count"] == 1
            and c53_pos["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 1
            and c53_pos["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-53 controls mismatch: {c53_pos['detectors']}",
        )
        c53_repeat = run_scan(
            watermark_file=c53_wm,
            board_log=c53_board,
            members_file=c53_members,
            audit_dir=c53_aud_dir,
            brain_root=c53_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c53_repeat["triggered_ids"] == [] and c53_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-53 detectors re-triggered post-advance: {c53_repeat['detectors']}",
        )

        c53n_aud_dir = tmp / "c53n_audits"
        c53n_aud_dir.mkdir()
        (c53n_aud_dir / "AUDIT-S998C53-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=1)\n"
            "| **`S998-L1`** | `1e-999 -> 0.0` & `-0.0 == 0.0` | **`CLOSED`** | `CLOSED` / `CLOSED` | Fixed with `math.copysign` |\n"
            "Summary: checks math.copysign for signed zero.\n",
            encoding="utf-8",
        )
        (c53n_aud_dir / "AUDIT-S999C53-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=0)\n"
            "Summary: `phi''(t) > 1/14 > 0` on `(0, 1]`; `math.copysign` verified.\n",
            encoding="utf-8",
        )
        c53n_wm = tmp / "c53n_wm.json"
        c53n_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 0,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[89]C53*.md",
                    "last_event_timestamp": "2026-11-29T22:15:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c53_neg = run_scan(watermark_file=c53n_wm, audit_dir=c53n_aud_dir, skip_temp_scan=True, advance=True)
        _require(
            c53_neg["detectors"]["K-03"]["metrics"]["new_audits_scanned"] == 2
            and c53_neg["detectors"]["K-03"]["metrics"]["recurring_pattern_count"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-53 negative controls false-positived: {c53_neg['detectors']['K-03']}",
        )

        # 2ak. Cycle-54 controls: background-task GENERIC + SYSTEM_MESSAGE dedup (K-04),
        #      and Wave-29 S230-R6/R7 AST/Path allowlist patterns (K-03).
        c54_aud_dir = tmp / "c54_audits"
        c54_aud_dir.mkdir()
        (c54_aud_dir / "AUDIT-S994C54-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=0, MED=2, LOW=2)\n"
            "1. M1: exact-Q denylist omits stdlib `math`/`json` in `q_bad_names`.\n"
            "2. M2: `bad_mod_names` omits `runpy`; `bad_file_write_names` omits Python 3.14 `copy_into` and `move_into`.\n",
            encoding="utf-8",
        )
        (c54_aud_dir / "AUDIT-S995C54-R1.md").write_text(
            "Joint Adjudicated R1 Disposition: NEEDS-FIX (HIGH=0, MED=0, LOW=3)\n"
            "1. L1: chained attributes allow `ctypes.c_void_p.from_address` and `_dump_snapshot` bypass.\n"
            "2. L2: `stdlib_attr_only_mods` omits `torch` alias and `F.torch`.\n"
            "3. L3: `tree.body` only scan skips nested `q_module_unshadowable` builtin shadow.\n",
            encoding="utf-8",
        )
        c54_brain = tmp / "c54_brain"
        c54_board = tmp / "c54_board.jsonl"
        c54_board.write_text(
            json.dumps(
                {
                    "seq": 2001,
                    "agent": "f0core-c54",
                    "text": "@coordinator [done] PR checks finished cleanly.",
                    "time": "2026-11-29 23:45:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c54_w1 = c54_brain / "conv-c54-w1" / ".system_generated" / "logs" / "transcript.jsonl"
        c54_w1.parent.mkdir(parents=True)
        c54_w1.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "step_index": 62,
                            "type": "GENERIC",
                            "created_at": "2026-11-29T23:40:21Z",
                            "content": (
                                "Tool is running as a background task with task id: conv-c54-w1/task-62\n"
                                "Command exited with code 1\n"
                                'verify.py:10: SyntaxWarning: "\\m" is an invalid escape sequence.\n'
                            ),
                        }
                    ),
                    json.dumps(
                        {
                            "step_index": 84,
                            "type": "SYSTEM_MESSAGE",
                            "created_at": "2026-11-29T23:42:12Z",
                            "content": (
                                "[Message] sender=conv-c54-w1/task-62\n"
                                'Task id "conv-c54-w1/task-62" finished with result:\n'
                                "Command exited with code 1\n"
                                'verify.py:10: SyntaxWarning: "\\m" is an invalid escape sequence.\n'
                            ),
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        c54_members = tmp / "c54_members.json"
        c54_members.write_text(
            json.dumps(
                {
                    "members": {
                        "f0core-c54": {"conversation_id": "conv-c54-w1", "killed": True, "phase": "KILLED", "wait_since": 2001}
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c54_wm = tmp / "c54_wm.json"
        c54_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 2000,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[45]C54*.md",
                    "last_event_timestamp": "2026-11-29T23:35:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c54_pos = run_scan(
            watermark_file=c54_wm,
            board_log=c54_board,
            members_file=c54_members,
            audit_dir=c54_aud_dir,
            brain_root=c54_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c54_pats = {x["pattern"] for x in c54_pos["detectors"]["K-03"]["evidence"]}
        _require(
            "ast-or-slot-bypass" in c54_pats
            and c54_pos["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 1,
            "SELF_TEST_FAILED",
            f"Cycle-54 positive controls mismatch (expected bg dedup env=1 & ast-or-slot-bypass): {c54_pos['detectors']}",
        )
        c54_repeat = run_scan(
            watermark_file=c54_wm,
            board_log=c54_board,
            members_file=c54_members,
            audit_dir=c54_aud_dir,
            brain_root=c54_brain,
            skip_temp_scan=True,
            advance=True,
        )
        _require(
            c54_repeat["triggered_ids"] == [] and c54_repeat["cursor"]["new_items_scanned"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-54 repeat scan re-triggered: {c54_repeat['detectors']}",
        )
        c54n_aud_dir = tmp / "c54n_audits"
        c54n_aud_dir.mkdir()
        (c54n_aud_dir / "AUDIT-S992C54-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=1)\n"
            "| **`S992-M1`** | `q_bad_names` & `bad_mod_names` | **`CLOSED`** | `CLOSED` / `CLOSED` | Enforces `q_allowed_attr_calls` allowlist |\n"
            "Summary: resolves nested `ast.Attribute` root names and checks `F.torch`.\n",
            encoding="utf-8",
        )
        (c54n_aud_dir / "AUDIT-S993C54-R2.md").write_text(
            "Joint Adjudicated R2 Disposition: PASS (HIGH=0, MED=0, LOW=0)\n"
            "Summary: enforces `Path` read-only `allowed_path_fns` and walks nested blocks beyond `tree.body`.\n",
            encoding="utf-8",
        )
        c54n_wm = tmp / "c54n_wm.json"
        c54n_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 0,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S99[23]C54*.md",
                    "last_event_timestamp": "2026-11-29T23:50:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c54_neg = run_scan(watermark_file=c54n_wm, audit_dir=c54n_aud_dir, skip_temp_scan=True, advance=True)
        _require(
            c54_neg["detectors"]["K-03"]["metrics"]["new_audits_scanned"] == 2
            and c54_neg["detectors"]["K-03"]["metrics"]["recurring_pattern_count"] == 0,
            "SELF_TEST_FAILED",
            f"Cycle-54 negative controls false-positived: {c54_neg['detectors']['K-03']}",
        )

        # 2al. Cycle-56 controls: worker transcript >512 KiB retains early K-04 SyntaxError
        #      and early *_PLAN.md / .json bulk reads instead of tail-truncation blindspot.
        c56_brain = tmp / "c56_brain"
        c56_board = tmp / "c56_board.jsonl"
        c56_board.write_text(
            json.dumps(
                {
                    "seq": 3001,
                    "agent": "coordinator",
                    "text": "@striker-c56 Execute Wave-1 strikes.",
                    "time": "2026-11-30T03:00:00Z",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c56_w1 = c56_brain / "conv-c56-w1" / ".system_generated" / "logs" / "transcript.jsonl"
        c56_w1.parent.mkdir(parents=True)
        c56_pad = "x" * 2048
        c56_lines = [
            json.dumps(
                {
                    "step_index": 2,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-11-30T03:00:05Z",
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": "scratch/LEFTTOSOLVE_CROSSREF_PLAN.md"}},
                        {"name": "read_file", "args": {"Path": "scratch/LEFTTOSOLVE_MATCHES.json"}},
                    ],
                }
            ),
            json.dumps(
                {
                    "step_index": 20,
                    "type": "GENERIC",
                    "created_at": "2026-11-30T03:01:00Z",
                    "content": (
                        "Command exited with code 1\n"
                        'SyntaxError: unexpected character after line continuation character\n'
                    ),
                }
            ),
        ]
        # Pad >512 KiB so old K06_WORKER_BG_TAIL_BYTES would have truncated steps 2 and 20
        for p_idx in range(280):
            c56_lines.append(
                json.dumps(
                    {
                        "step_index": 30 + p_idx,
                        "type": "GENERIC",
                        "created_at": "2026-11-30T03:02:00Z",
                        "content": f"Command exited with code 0\npad_{p_idx}={c56_pad}",
                    }
                )
            )
        c56_lines.append(
            json.dumps(
                {
                    "step_index": 310,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-11-30T03:15:00Z",
                    "input_tokens": 5000,
                    "cache_read_tokens": 452_000,
                    "tool_calls": [],
                }
            )
        )
        c56_w1.write_text("\n".join(c56_lines) + "\n", encoding="utf-8")
        c56_members = tmp / "c56_members.json"
        c56_members.write_text(
            json.dumps(
                {
                    "members": {
                        "striker-c56": {
                            "conversation_id": "conv-c56-w1",
                            "killed": False,
                            "phase": "RUNNING",
                        }
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c56_wm = tmp / "c56_wm.json"
        c56_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 3000,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S999C56*.md",
                    "last_event_timestamp": "2026-11-30T02:59:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c56_pos = run_scan(
            watermark_file=c56_wm,
            board_log=c56_board,
            members_file=c56_members,
            brain_root=c56_brain,
            skip_temp_scan=True,
            advance=True,
        )
        c56_ov = c56_pos["detectors"]["K-02"]["evidence"]["worker_context_overflows"]
        _require(
            c56_pos["detectors"]["K-04"]["metrics"]["env_mismatch_count"] == 1
            and c56_pos["detectors"]["K-02"]["metrics"]["worker_context_overflow_count"] == 1
            and len(c56_ov) == 1
            and c56_ov[0]["bulk_read_count"] == 2,
            "SELF_TEST_FAILED",
            f"Cycle-56 >512KiB worker telemetry mismatch: {c56_pos['detectors']}",
        )

        # 2am. Cycle-60 AUDIT[-_]S* underscore glob, P0/P1/P2 zero-finding clean PASS exemption, & scrub-receipt brief_leak isolation
        c60_aud = tmp / "c60_aud"
        c60_aud.mkdir()
        (c60_aud / "AUDIT_S998C60_CLEAN_R2.md").write_text(
            "- **Audit Verdict:** **`PASS`** (`P0: 0 | P1: 0 | P2: 0`)\n"
            "All R1 O_NOFOLLOW and dbg_trace items closed cleanly.\n",
            encoding="utf-8",
        )
        (c60_aud / "AUDIT_S999C60_CLEAN2_R2.md").write_text(
            "**Audit Verdict:** `PASS — DEFECTS: NONE`\n"
            "**P0: 0 | P1: 0 | P2: 0**\n"
            "| [P1-1] O_NOFOLLOW | CLOSED |\n",
            encoding="utf-8",
        )
        (c60_aud / "AUDIT_S997C60_OPEN_R2.md").write_text(
            "- **Audit Verdict:** **`PASS`** (`P0: 0 | P1: 0 | P2: 2`)\n"
            "P2-1: lacks O_NOFOLLOW on temp write.\n",
            encoding="utf-8",
        )
        (c60_aud / "AUDIT_S996C60_OPEN_R1.md").write_text(
            "- **Audit Verdict:** **`NEEDS-FIX`** (`P0: 0 | P1: 1 | P2: 0`)\n"
            "P1-1: plain open() lacks O_NOFOLLOW.\n",
            encoding="utf-8",
        )
        c60_board = tmp / "c60_board.jsonl"
        c60_board.write_text(
            json.dumps(
                {
                    "seq": 6001,
                    "agent": "corpus-c60",
                    "text": "@coordinator [done] Scrub (SECRET_SCRUB_RECEIPT.json abcdef12): passed=true, 100 files, 50 redactions/10 files (40 unix_home_path, 10 private_org_ref, 0 live_secrets_remaining).",
                    "time": "2026-12-03 04:00:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c60_wm = tmp / "c60_wm.json"
        c60_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 6000,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S1[6-9]*.md,AUDIT[-_]S[29][0-9][0-9]*.md",
                    "last_event_timestamp": "2026-12-03T03:59:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c60_scan = run_scan(
            watermark_file=c60_wm,
            board_log=c60_board,
            audit_dir=c60_aud,
            skip_temp_scan=True,
            advance=True,
        )
        c60_k03 = c60_scan["detectors"]["K-03"]
        c60_ono_files = next((item["files"] for item in c60_k03["evidence"] if item["pattern"] == "O_NOFOLLOW"), [])
        _require(
            c60_scan["cursor"]["new_audit_files"] == 4
            and c60_k03["metrics"]["brief_leak_count"] == 0
            and sorted(c60_ono_files) == ["AUDIT_S996C60_OPEN_R1.md", "AUDIT_S997C60_OPEN_R2.md"]
            and _has_brief_leak("redacted 5 unix_home_path; 1 live_secrets_remaining", is_brief_msg=False) is True
            and _has_brief_leak("redactions (40 unix_home_path leaks, 0 live_secrets_remaining)", is_brief_msg=False) is True,
            "SELF_TEST_FAILED",
            f"Cycle-60 underscore audit / P0-P2 clean PASS / scrub receipt isolation failed: {c60_scan['cursor']} {c60_k03}",
        )

        # 2an. Cycle-61 non-S2 underscore globbing (AUDIT_P*/AUDIT_WC_*), multi-round R03_R1/R2 tag extraction, and zero-negation K-03 isolation
        c61_aud = tmp / "c61_aud"
        c61_aud.mkdir()
        (c61_aud / "AUDIT_WC_C61_R03_R1.md").write_text(
            "- **Audit Verdict:** **`NEEDS-FIX`** (`P0: 0 | P1: 1 | P2: 0`)\n"
            "Zero vacuous checks, 186/186 table cells exact match (`0` mismatches), zero discrepancies, sound O_DIRECTORY|O_NOFOLLOW + fstat.\n"
            "P1-1: missing R5 negative tests.\n",
            encoding="utf-8",
        )
        (c61_aud / "AUDIT_WC_C61_R03_R2.md").write_text(
            "- **Audit Verdict:** **`PASS`** (`P0: 0 | P1: 0 | P2: 1`)\n"
            "R2-P2-1: decode(\"utf-8\") normalizes CRLF instead of rejecting \\r.\n",
            encoding="utf-8",
        )
        (c61_aud / "AUDIT-OLD-LEGACY.md").write_text("O_NOFOLLOW missing\n", encoding="utf-8")
        c61_wm = tmp / "c61_wm.json"
        c61_wm.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_WATERMARK,
                    "scan_count": 1,
                    "board_seq": 6100,
                    "board_lines": 0,
                    "transcript_line": 0,
                    "transcript_step_index": 0,
                    "audit_files": {},
                    "audit_glob": "AUDIT-S1[6-9]*.md,AUDIT-S[2-9][0-9][0-9]*.md,AUDIT_*.md",
                    "last_event_timestamp": "2026-12-03T12:00:00Z",
                    "last_finding_ids": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        c61_scan = run_scan(
            watermark_file=c61_wm,
            audit_dir=c61_aud,
            skip_temp_scan=True,
            advance=True,
        )
        c61_k03_pats = {item["pattern"] for item in c61_scan["detectors"]["K-03"]["evidence"]}
        c61_multi = c61_scan["detectors"]["K-04"]["evidence"]["multi_delta_tracks"]
        _require(
            c61_scan["cursor"]["new_audit_files"] == 2
            and c61_k03_pats == set()
            and len(c61_multi) == 1
            and c61_multi[0]["track"] == "AUDIT_WC_C61_R03"
            and c61_multi[0]["rounds"] == ["R1", "R2"],
            "SELF_TEST_FAILED",
            f"Cycle-61 glob/multi-round/negation isolation failed: {c61_scan['cursor']} {c61_k03_pats} {c61_multi}",
        )

        # 2ao. Cycle-67 auto-discovery helper, historical zero-new-findings K-03 scrub, and kaizen-weaver non-ingest filter
        c67_text = "unchanged historical 385 unix_home_path (<=6907) & 30 safety (<=6453), 0 new findings, 0 secrets."
        c67_brief = "Load profiles/kaizen-weaver.md and portal ingest new receipts."
        _require(
            _has_brief_leak(c67_text, is_brief_msg=False) is False
            and _has_brief_leak("redacted 5 unix_home_path; 1 live_secrets_remaining", is_brief_msg=False) is True
            and _NON_INGEST_BRIEF_RE.search(c67_brief) is not None,
            "SELF_TEST_FAILED",
            "Cycle-67 historical zero-new-findings or kaizen-weaver filter failed",
        )
        c67_brain = tmp / "c67_brain"
        c67_sw = c67_brain / "conv_coord_001" / ".system_generated" / "swarm"
        c67_logs = c67_brain / "conv_coord_001" / ".system_generated" / "logs"
        c67_sw.mkdir(parents=True)
        c67_logs.mkdir(parents=True)
        c67_b = c67_sw / "board.jsonl"
        c67_m = c67_sw / "members.json"
        c67_t = c67_logs / "transcript.jsonl"
        c67_b.write_text('{"seq": 1, "agent": "coordinator", "text": "ok"}\n', encoding="utf-8")
        c67_m.write_text('{"members": {}}\n', encoding="utf-8")
        c67_t.write_text('{"step_index": 1, "type": "PLANNER_RESPONSE"}\n', encoding="utf-8")
        c67_exp = tmp / "c67_exp"
        (c67_exp / "verification" / "reports").mkdir(parents=True)
        c67_plug = tmp / "c67_plug"
        (c67_plug / "rules").mkdir(parents=True)
        (c67_plug / "rules" / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
        c67_disc = _discover_live_paths(brain_root=c67_brain, expedition_root=c67_exp, plugin_root=c67_plug)
        _require(
            c67_disc["board_log"] == c67_b
            and c67_disc["members_file"] == c67_m
            and c67_disc["transcript"] == c67_t
            and c67_disc["audit_dir"] == (c67_exp / "verification" / "reports")
            and c67_disc["agents_md"] == (c67_plug / "rules" / "AGENTS.md"),
            "SELF_TEST_FAILED",
            f"Cycle-67 _discover_live_paths mismatch: {c67_disc}",
        )

        # 3. Synthetic detection of ALL K-01..K-06
        members_path.write_text(
            json.dumps(
                {
                    "members": {
                        "worker-a": {"phase": "RUNNING", "killed": False},
                        "monitor": {"phase": "RUNNING", "killed": False},
                        "s901-ext-auditor": {"phase": "KILLED", "killed": True},
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        board_rows = [
            {
                "seq": 10,
                "agent": "coordinator",
                "text": "Run @worker-a aletheia mutate --max-mutants 0 on verify.py",
                "time": "2026-11-27 01:00:00",
            },
            {
                "seq": 11,
                "agent": "worker-a",
                "text": "@coordinator [done] verify.py mutate completed in 15 min (195000 tokens); cs-28 violation missing turn-0 interposition; BRIEF_S901.md triggers unix_home_path",
                "time": "2026-11-27 01:15:00",
            },
            {
                "seq": 12,
                "agent": "monitor",
                "text": "@coordinator Swarm check: peer parked without posting [done].",
                "time": "2026-11-27 01:15:05",
            },
        ]
        board_path.write_text("\n".join(json.dumps(r) for r in board_rows) + "\n", encoding="utf-8")

        big_tool_payload = "\n".join(f"line {i:02d} bloat" for i in range(1, 50))
        t_rows = [
            {
                "step_index": 1,
                "type": "GENERIC",
                "content": big_tool_payload,
                "created_at": "2026-11-27T01:00:00Z",
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "input_tokens": 2500,
                "cache_read_tokens": 180_000,
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "python3 -I -B -c 'print(1)'"}}],
                "created_at": "2026-11-27T01:15:00Z",
            },
            {
                "step_index": 3,
                "type": "SYSTEM_MESSAGE",
                "content": "The subagent Swarm Worker (worker-b) (worker) encountered an error: RESOURCE_EXHAUSTED (code 429): Third-party quota reached. Resets in 146h.",
                "created_at": "2026-11-27T01:15:02Z",
            },
            {
                "step_index": 4,
                "type": "GENERIC",
                "content": "Command exited with code 1\nTraceback (most recent call last):\n  KeyError: 'per_layer'",
                "created_at": "2026-11-27T01:15:03Z",
            },
            {
                "step_index": 5,
                "type": "GENERIC",
                "content": "Command exited with code 1\nTraceback (most recent call last):\n  KeyError: 'step_norm_rel'",
                "created_at": "2026-11-27T01:15:04Z",
            },
            {
                "step_index": 6,
                "type": "USER_INPUT",
                "content": "the session/terminal crashed due to systemd-oomd kill. rebooted.",
                "created_at": "2026-11-27T01:15:05Z",
            },
        ]
        transcript_path.write_text("\n".join(json.dumps(r) for r in t_rows) + "\n", encoding="utf-8")

        (audit_dir / "AUDIT-S901-TEST.md").write_text(
            "HIGH-1: O_NOFOLLOW missing on --write; dbg_trace static Lean bypass; unix_home_path leak\n"
            "MED-1: bool == int spoof & UnicodeDecodeError RC=1; verify_pure_q_ast miss\n",
            encoding="utf-8",
        )
        (audit_dir / "AUDIT-S901-TEST-DELTA2.md").write_text(
            "Delta-2 audit: verified fixes; low prose-drift note\n",
            encoding="utf-8",
        )
        (audit_dir / "AUDIT-S902-TEST.md").write_text(
            "HIGH-1: O_NOFOLLOW symlink ancestor escape; stale-results mismatch; incomplete slot restoration; LEAN4_AMBIG_INTERP; unix_home_path\n"
            "External retries: VIBE_RC=3 deadline; MUSE_R2_RC=124 timeout\n",
            encoding="utf-8",
        )
        synth_agents = tmp / "synth_AGENTS.md"
        synth_agents.write_bytes(b"a" * 23600)
        (shm_dir / "cr_s901_orphan").mkdir()
        dead_mut = shm_dir / "aletheia_mut_99999999_dead"
        dead_mut.mkdir()
        (dead_mut / "payload.bin").write_bytes(b"x" * 128)
        (snap_dir / "s901-audit").mkdir()

        synth_scan = run_scan(
            watermark_file=wm_path,
            board_log=board_path,
            members_file=members_path,
            transcript=transcript_path,
            audit_dir=audit_dir,
            shm_dir=shm_dir,
            snap_cache_dir=snap_dir,
            agents_md=synth_agents,
            advance=True,
            pid_alive_fn=lambda pid: pid == os.getpid(),
            runaway_procs_fn=lambda: [],
        )
        expected_ids = ["K-01", "K-02", "K-03", "K-04", "K-05", "K-06"]
        _require(
            synth_scan["triggered_ids"] == expected_ids,
            "SELF_TEST_FAILED",
            f"synthetic detectors mismatch: got {synth_scan['triggered_ids']} != {expected_ids}",
        )
        _require(
            synth_scan["detectors"]["K-01"]["metrics"]["inline_traceback_count"] == 2
            and synth_scan["detectors"]["K-01"]["metrics"]["inline_script_count"] == 1
            and synth_scan["detectors"]["K-01"]["metrics"]["agents_md_headroom"] == 400,
            "SELF_TEST_FAILED",
            f"K-01 traceback/script/headroom mismatch: {synth_scan['detectors']['K-01']}",
        )
        _require(
            synth_scan["detectors"]["K-04"]["metrics"]["cli_timeout_retry_count"] == 2,
            "SELF_TEST_FAILED",
            f"K-04 cli_timeout_retry_count mismatch: {synth_scan['detectors']['K-04']}",
        )
        k03_pats = {item["pattern"] for item in synth_scan["detectors"]["K-03"]["evidence"]}
        _require(
            {"O_NOFOLLOW", "lean-interp-or-drift", "ast-or-slot-bypass", "unix-home-path"}.issubset(k03_pats)
            and synth_scan["detectors"]["K-03"]["metrics"]["brief_leak_count"] == 1,
            "SELF_TEST_FAILED",
            f"missing expected K-03 patterns/brief_leak in {synth_scan['detectors']['K-03']}",
        )
        unretired = [w["agent"] for w in synth_scan["detectors"]["K-02"]["evidence"]["unretired_done_workers"]]
        _require(unretired == ["worker-a"], "SELF_TEST_FAILED", f"expected only worker-a unretired, got {unretired}")
        _require(
            synth_scan["detectors"]["K-02"]["metrics"]["compaction_checkpoint_count"] == 0
            and synth_scan["detectors"]["K-02"]["metrics"]["compact_recommended"] is True,
            "SELF_TEST_FAILED",
            f"expected K-02 compact_recommended=True with 0 checkpoints, got {synth_scan['detectors']['K-02']}",
        )
        _require(
            synth_scan["detectors"]["K-06"]["metrics"]["orphaned_temp_count"] == 3,
            "SELF_TEST_FAILED",
            "killed worker snapshots / dead mutators were not counted as orphaned",
        )
        _require(
            synth_scan["detectors"]["K-06"]["metrics"]["orphaned_temp_bytes"] >= 128,
            "SELF_TEST_FAILED",
            "orphaned temp bytes did not include dead mutator payload",
        )
        _require(
            synth_scan["detectors"]["K-02"]["metrics"]["quota_exhausted_count"] == 1
            and synth_scan["detectors"]["K-06"]["metrics"]["quota_stall_count"] == 1
            and synth_scan["detectors"]["K-06"]["metrics"]["oom_crash_count"] == 1
            and synth_scan["detectors"]["K-06"]["severity"] == "HIGH"
            and synth_scan["detectors"]["K-06"]["evidence"]["quota_stalls"][0]["worker"] == "worker-b",
            "SELF_TEST_FAILED",
            f"expected quota_exhausted/stall/oom=1 for worker-b, got {synth_scan['detectors']['K-06']}",
        )

        # Verify cursor monotonicity on synthetic fixture too
        synth_repeat = run_scan(
            watermark_file=wm_path,
            board_log=board_path,
            members_file=members_path,
            transcript=transcript_path,
            audit_dir=audit_dir,
            shm_dir=shm_dir,
            snap_cache_dir=snap_dir,
            runaway_procs_fn=lambda: [],
            advance=True,
        )
        _require(synth_repeat["cursor"]["new_items_scanned"] == 0, "SELF_TEST_FAILED", "synthetic cursor rescanned items")

        # 4. 4-part Notification Card check (full & compact <=12 lines)
        card_md = render_notification_card(synth_scan, fix_id="self-test-fix")
        compact_md = render_notification_card(synth_scan, fix_id="self-test-fix", compact=True)
        for heading in (
            "### 1. Problem Identified + Evidence",
            "### 2. Implemented Fix + Verification + Rollback",
            "### 3. Alternative Options (B / C)",
            "### 4. Zero-Wait Active Status",
        ):
            _require(heading in card_md, "SELF_TEST_FAILED", f"notification card missing heading: {heading}")
            _require(heading in compact_md, "SELF_TEST_FAILED", f"compact card missing heading: {heading}")
        _require(len(compact_md.splitlines()) <= 12, "SELF_TEST_FAILED", f"compact card exceeds 12 lines: {len(compact_md.splitlines())}")

        # 4b. Fail-closed dead-PID /dev/shm mutator reclaim (read-only child + live/symlink preservation)
        live_mut = shm_dir / f"fast_mut_{os.getpid()}_live"
        live_mut.mkdir()
        (live_mut / "keep.bin").write_bytes(b"live")
        ro_sub = dead_mut / "slot_ro"
        ro_sub.mkdir()
        ro_file = ro_sub / "ro.txt"
        ro_file.write_bytes(b"z" * 64)
        os.chmod(ro_file, 0o444)
        os.chmod(ro_sub, 0o555)
        sym_mut = shm_dir / "aletheia_mut_99999998_sym"
        sym_mut.symlink_to(shm_dir / "cr_s901_orphan")

        dry_rec = reclaim_dead_shm_mutators(
            shm_dir=shm_dir,
            pid_alive_fn=lambda pid: pid == os.getpid(),
            proc_exists_fn=lambda pid: pid == os.getpid(),
            dry_run=True,
        )
        _require(dry_rec["reclaimed_count"] == 1 and dry_rec["preserved_live_count"] == 1 and dry_rec["skipped_symlink_count"] == 1, "SELF_TEST_FAILED", f"dry reclaim mismatch: {dry_rec}")
        _require(dead_mut.exists() and live_mut.exists(), "SELF_TEST_FAILED", "dry reclaim mutated directories")

        real_rec = reclaim_dead_shm_mutators(
            shm_dir=shm_dir,
            pid_alive_fn=lambda pid: pid == os.getpid(),
            proc_exists_fn=lambda pid: pid == os.getpid(),
            dry_run=False,
        )
        _require(real_rec["reclaimed_count"] == 1 and real_rec["reclaimed_bytes"] >= 192, "SELF_TEST_FAILED", f"real reclaim mismatch: {real_rec}")
        _require(not dead_mut.exists(), "SELF_TEST_FAILED", "dead mutator directory was not reclaimed")
        _require(live_mut.exists() and (shm_dir / "cr_s901_orphan").exists() and sym_mut.is_symlink(), "SELF_TEST_FAILED", "live dir, cr_* snapshot, or symlink target disturbed")

        # 5. Backup & Rollback round-trip + tamper rejection + symlink refusal
        target_file = tmp / "target_cfg.json"
        orig_bytes = b'{"threshold": 40, "mode": "kaizen"}\n'
        target_file.write_bytes(orig_bytes)
        orig_sha = _sha256_bytes(orig_bytes)

        b_info = backup_files(fix_id="fix_roundtrip", files=[target_file], backup_dir=backup_dir)
        _require(b_info["files"][0]["sha256"] == orig_sha, "SELF_TEST_FAILED", "backup SHA mismatch")

        target_file.write_bytes(b'{"threshold": 999}\n')
        rb_info = rollback_fix(fix_id="fix_roundtrip", backup_dir=backup_dir)
        _require(rb_info["restored"][0]["sha256"] == orig_sha, "SELF_TEST_FAILED", "rollback SHA mismatch")
        _require(target_file.read_bytes() == orig_bytes, "SELF_TEST_FAILED", "rollback bytes mismatch")

        # Negative control: tampered backup copy must fail closed with BACKUP_CHECKSUM_MISMATCH
        tampered_copy = backup_dir / "fix_roundtrip" / "files" / "000_target_cfg.json"
        tampered_copy.write_bytes(b"TAMPERED\n")
        tamper_rejected = False
        try:
            rollback_fix(fix_id="fix_roundtrip", backup_dir=backup_dir)
        except KaizenScannerError as exc:
            if exc.code == "BACKUP_CHECKSUM_MISMATCH":
                tamper_rejected = True
        _require(tamper_rejected, "SELF_TEST_FAILED", "tampered backup failed to reject")

        # Negative control: symlink target refused
        sym_file = tmp / "sym.json"
        sym_file.symlink_to(target_file)
        sym_rejected = False
        try:
            backup_files(fix_id="fix_sym", files=[sym_file], backup_dir=backup_dir)
        except KaizenScannerError as exc:
            if exc.code == "SYMLINK_REFUSED":
                sym_rejected = True
        _require(sym_rejected, "SELF_TEST_FAILED", "symlink backup target failed to reject")

        # 5b. K-06 /tmp tmpfs pressure guard (positive MED/HIGH + negative OK controls)
        tmpfs_wm = tmp / "tmpfs_wm.json"
        tmpfs_empty_shm = tmp / "tmpfs_empty_shm"
        tmpfs_empty_shm.mkdir()
        tmpfs_empty_snap = tmp / "tmpfs_empty_snap"
        tmpfs_empty_snap.mkdir()
        tmpfs_b = tmp / "tmpfs_b.jsonl"
        tmpfs_b.write_text('{"seq": 1, "agent": "coordinator", "text": "ok", "time": "2026-12-14 00:00:00"}\n', encoding="utf-8")
        scan_tmpfs_ok = run_scan(
            watermark_file=tmpfs_wm,
            board_log=tmpfs_b,
            shm_dir=tmpfs_empty_shm,
            snap_cache_dir=tmpfs_empty_snap,
            runaway_procs_fn=lambda: [],
            tmpfs_probe_fn=lambda: {
                "path": "/tmp", "is_tmpfs": True, "total_bytes": 16 * 1024**3,
                "used_bytes": 3 * 1024**3, "avail_bytes": 13 * 1024**3,
                "used_pct": 18.75, "pressure_level": "OK",
            },
        )
        _require(
            scan_tmpfs_ok["detectors"]["K-06"]["triggered"] is False
            and scan_tmpfs_ok["detectors"]["K-06"]["metrics"]["tmpfs_pressure"] is False,
            "SELF_TEST_FAILED",
            f"K-06 tmpfs negative control failed: {scan_tmpfs_ok['detectors']['K-06']}",
        )
        scan_tmpfs_med = run_scan(
            watermark_file=tmpfs_wm,
            board_log=tmpfs_b,
            shm_dir=tmpfs_empty_shm,
            snap_cache_dir=tmpfs_empty_snap,
            runaway_procs_fn=lambda: [],
            tmpfs_probe_fn=lambda: {
                "path": "/tmp", "is_tmpfs": True, "total_bytes": 16 * 1024**3,
                "used_bytes": 12 * 1024**3, "avail_bytes": 4 * 1024**3,
                "used_pct": 75.0, "pressure_level": "MED",
            },
        )
        _require(
            scan_tmpfs_med["detectors"]["K-06"]["triggered"] is True
            and scan_tmpfs_med["detectors"]["K-06"]["severity"] == "MED"
            and scan_tmpfs_med["detectors"]["K-06"]["metrics"]["tmpfs_pressure"] is True,
            "SELF_TEST_FAILED",
            f"K-06 tmpfs MED positive control failed: {scan_tmpfs_med['detectors']['K-06']}",
        )
        scan_tmpfs_high = run_scan(
            watermark_file=tmpfs_wm,
            board_log=tmpfs_b,
            shm_dir=tmpfs_empty_shm,
            snap_cache_dir=tmpfs_empty_snap,
            runaway_procs_fn=lambda: [],
            tmpfs_probe_fn=lambda: {
                "path": "/tmp", "is_tmpfs": True, "total_bytes": 16 * 1024**3,
                "used_bytes": 14 * 1024**3, "avail_bytes": 2 * 1024**3,
                "used_pct": 87.5, "pressure_level": "HIGH",
            },
        )
        _require(
            scan_tmpfs_high["detectors"]["K-06"]["triggered"] is True
            and scan_tmpfs_high["detectors"]["K-06"]["severity"] == "HIGH"
            and scan_tmpfs_high["detectors"]["K-06"]["metrics"]["tmpfs_pressure"] is True,
            "SELF_TEST_FAILED",
            f"K-06 tmpfs HIGH positive control failed: {scan_tmpfs_high['detectors']['K-06']}",
        )

    # 6. Live 3x -I bit-identical parity check on --scan deterministic dry-run
    script_path = Path(__file__).resolve()
    with tempfile.TemporaryDirectory(prefix="kaizen_r4_") as r4_str:
        r4_tmp = Path(r4_str)
        r4_b = r4_tmp / "b.jsonl"
        r4_b.write_text('{"seq": 1, "agent": "coordinator", "text": "hello", "time": "2026-11-27 00:00:00"}\n', encoding="utf-8")
        r4_wm = r4_tmp / "wm.json"
        r4_modes = (
            ("B", [sys.executable, "-I", "-B", str(script_path), "--watermark-file", str(r4_wm), "--board-log", str(r4_b), "--no-temp-scan", "--json"]),
            ("O_B", [sys.executable, "-I", "-O", "-B", str(script_path), "--watermark-file", str(r4_wm), "--board-log", str(r4_b), "--no-temp-scan", "--json"]),
            ("B_Werror", [sys.executable, "-I", "-B", "-W", "error", str(script_path), "--watermark-file", str(r4_wm), "--board-log", str(r4_b), "--no-temp-scan", "--json"]),
        )
        hashes: set[str] = set()
        for label, cmd in r4_modes:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=False)
            _require(
                proc.returncode == 0,
                "R4_MODE_FAILED",
                f"R4 mode {label} exited {proc.returncode}: {proc.stderr.decode('utf-8', errors='replace')}",
            )
            hashes.add(_sha256_bytes(proc.stdout))
        _require(len(hashes) == 1, "R4_PARITY_MISMATCH", f"R4 outputs differed across modes: {sorted(hashes)}")
        r4_sha = next(iter(hashes))

    return {
        "schema": SCHEMA_SELF_TEST,
        "passed": True,
        "detectors_verified": ["K-01", "K-02", "K-03", "K-04", "K-05", "K-06"],
        "cursor_monotonicity": True,
        "backup_rollback_roundtrip": True,
        "notification_card_sections": 4,
        "r4_parity": True,
        "r4_stdout_sha256": r4_sha,
    }


class _KaizenArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise KaizenScannerError("INVALID_CLI_ARGS", message)


_AUTO_SENTINEL = "__AUTO__"


def _discover_live_paths(
    *,
    brain_root: Path | None = None,
    expedition_root: Path | None = None,
    plugin_root: Path | None = None,
) -> dict[str, Path | None]:
    """Resolve active swarm board, members.json, coordinator transcript, audit dir, and AGENTS.md."""
    broot = brain_root if brain_root is not None else Path.home() / ".gemini" / "antigravity-cli" / "brain"
    eroot = expedition_root if expedition_root is not None else Path.home() / "Projects" / "expedition"
    proot = plugin_root if plugin_root is not None else Path(__file__).resolve().parent.parent

    best_mtime = -1.0
    best_swarm: Path | None = None
    best_conv: Path | None = None
    if broot.is_dir():
        try:
            with os.scandir(broot) as it:
                for entry in it:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    conv_dir = Path(entry.path)
                    sw = conv_dir / ".system_generated" / "swarm"
                    bf = sw / "board.jsonl"
                    if not bf.is_file():
                        continue
                    try:
                        mt = bf.stat(follow_symlinks=False).st_mtime
                    except OSError:
                        continue
                    if mt > best_mtime:
                        best_mtime = mt
                        best_swarm = sw
                        best_conv = conv_dir
        except OSError:
            pass

    board_p = (best_swarm / "board.jsonl") if best_swarm is not None and (best_swarm / "board.jsonl").is_file() else None
    members_p = (best_swarm / "members.json") if best_swarm is not None and (best_swarm / "members.json").is_file() else None
    trans_p = (
        best_conv / ".system_generated" / "logs" / "transcript.jsonl"
        if best_conv is not None and (best_conv / ".system_generated" / "logs" / "transcript.jsonl").is_file()
        else None
    )
    aud_cand = eroot / "verification" / "reports"
    audit_p = aud_cand if aud_cand.is_dir() else None
    agents_cand = proot / "rules" / "AGENTS.md"
    agents_p = agents_cand if agents_cand.is_file() else None
    return {
        "board_log": board_p,
        "members_file": members_p,
        "transcript": trans_p,
        "audit_dir": audit_p,
        "agents_md": agents_p,
    }


def _build_parser() -> _KaizenArgumentParser:
    parser = _KaizenArgumentParser(
        description="Cursor-watermarked rolling-window Kaizen session scanner & fail-closed backup/rollback tool.",
        allow_abbrev=False,
    )
    parser.add_argument("--watermark-file", type=Path, help="Cursor watermark JSON file.")
    parser.add_argument("--board-log", nargs="?", const=_AUTO_SENTINEL, default=None, help="Swarm board JSONL log path (or omit path to auto-discover).")
    parser.add_argument("--members-file", nargs="?", const=_AUTO_SENTINEL, default=None, help="Optional swarm members.json path (or omit path to auto-discover).")
    parser.add_argument("--transcript", nargs="?", const=_AUTO_SENTINEL, default=None, help="Session transcript JSONL path (or omit path to auto-discover).")
    parser.add_argument("--audit-dir", nargs="?", const=_AUTO_SENTINEL, default=None, help="Directory containing AUDIT-*.md reports (or omit path to auto-discover).")
    parser.add_argument(
        "--audit-glob",
        default=None,
        help="Filename glob filter inside --audit-dir (default: inherit watermark.audit_glob or AUDIT-*.md).",
    )
    parser.add_argument("--shm-dir", type=Path, help="Override shared-memory temp directory.")
    parser.add_argument("--snap-cache-dir", type=Path, help="Override snapshot cache directory.")
    parser.add_argument("--agents-md", nargs="?", const=_AUTO_SENTINEL, default=None, help="Optional rules/AGENTS.md path to monitor < 24000 B budget headroom.")
    parser.add_argument("--auto", action="store_true", help="Auto-discover live swarm board, members.json, coordinator transcript, audit dir, and AGENTS.md.")
    parser.add_argument("--no-temp-scan", action="store_true", help="Skip K-06 temp directory scan.")
    parser.add_argument("--max-window", type=int, default=DEFAULT_MAX_WINDOW, help="Max items on cold start / window cap (0=unbounded).")
    parser.add_argument("--advance", action="store_true", help="Atomically advance and persist watermark file.")
    parser.add_argument("--json", action="store_true", help="Emit canonical sorted JSON output.")
    parser.add_argument("--render-card", action="store_true", help="Render 4-part Markdown user notification card.")
    parser.add_argument("--compact-card", action="store_true", help="Render <=12-line compact 4-part notification card for board posts.")
    parser.add_argument("--card-out", type=Path, help="Optional file path to write rendered Markdown notification card.")
    parser.add_argument("--backup-files", nargs="+", type=Path, help="Backup files before applying an autonomous fix.")
    parser.add_argument("--rollback", action="store_true", help="Restore pre-edit backup for --fix-id.")
    parser.add_argument("--reclaim-dead-shm", action="store_true", help="Safely reclaim verified dead-PID {aletheia,fast}_mut_* dirs in --shm-dir.")
    parser.add_argument("--dry-run", action="store_true", help="Preview --reclaim-dead-shm without deleting files.")
    parser.add_argument("--fix-id", default="kaizen-scan", help="Identifier for backup/rollback and notification card.")
    parser.add_argument("--backup-dir", type=Path, help="Override backup directory root.")
    parser.add_argument("--self-test", action="store_true", help="Run deterministic self-test suite.")
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    if not raw_argv:
        try:
            report = run_self_test()
        except KaizenScannerError as exc:
            sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
            return 2
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0

    try:
        parser = _build_parser()
        args = parser.parse_args(raw_argv)
    except KaizenScannerError as exc:
        if "--json" in raw_argv:
            sys.stdout.write(json.dumps({"passed": False, "error": exc.code, "message": exc.message}, sort_keys=True) + "\n")
        else:
            sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
        return 2

    try:
        if args.self_test:
            report = run_self_test()
            sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
            return 0

        if args.backup_files:
            res = backup_files(fix_id=args.fix_id, files=args.backup_files, backup_dir=args.backup_dir)
            if args.json:
                sys.stdout.write(json.dumps(res, sort_keys=True) + "\n")
            else:
                sys.stdout.write(f"BACKUP_OK fix_id={res['fix_id']} files={res['file_count']} manifest={res['manifest_path']}\n")
            return 0

        if args.rollback:
            res = rollback_fix(fix_id=args.fix_id, backup_dir=args.backup_dir)
            if args.json:
                sys.stdout.write(json.dumps(res, sort_keys=True) + "\n")
            else:
                sys.stdout.write(f"ROLLBACK_OK fix_id={res['fix_id']} restored={res['restored_count']}\n")
            return 0

        if args.reclaim_dead_shm:
            res = reclaim_dead_shm_mutators(shm_dir=args.shm_dir, dry_run=args.dry_run)
            if args.json:
                sys.stdout.write(json.dumps(res, sort_keys=True) + "\n")
            else:
                sys.stdout.write(
                    f"RECLAIM_SHM_OK dry_run={res['dry_run']} reclaimed={res['reclaimed_count']} "
                    f"bytes={res['reclaimed_bytes']} preserved_live={res['preserved_live_count']}\n"
                )
            return 0

        use_auto = bool(args.auto or args.board_log == _AUTO_SENTINEL)
        discovered = _discover_live_paths() if use_auto or _AUTO_SENTINEL in (args.members_file, args.transcript, args.audit_dir, args.agents_md) else {}

        def _resolve_opt_path(raw_val: Any, key: str) -> Path | None:
            if raw_val == _AUTO_SENTINEL:
                return discovered.get(key)
            if raw_val is not None:
                return Path(raw_val)
            return discovered.get(key) if use_auto else None

        scan_res = run_scan(
            watermark_file=args.watermark_file,
            board_log=_resolve_opt_path(args.board_log, "board_log"),
            members_file=_resolve_opt_path(args.members_file, "members_file"),
            transcript=_resolve_opt_path(args.transcript, "transcript"),
            audit_dir=_resolve_opt_path(args.audit_dir, "audit_dir"),
            audit_glob=args.audit_glob,
            shm_dir=args.shm_dir,
            snap_cache_dir=args.snap_cache_dir,
            agents_md=_resolve_opt_path(args.agents_md, "agents_md"),
            skip_temp_scan=args.no_temp_scan,
            max_window=args.max_window,
            advance=args.advance,
        )

        card_text = ""
        if args.render_card or args.compact_card or args.card_out is not None:
            card_text = render_notification_card(scan_res, fix_id=args.fix_id, compact=args.compact_card)
            if args.card_out is not None:
                _atomic_write_bytes_nofollow(args.card_out, card_text.encode("utf-8"), label="card_out")

        if args.json:
            payload = dict(scan_res)
            if args.render_card or args.compact_card:
                payload["notification_card"] = card_text
            sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
        elif args.render_card or args.compact_card:
            sys.stdout.write(card_text)
        else:
            c = scan_res["cursor"]
            sys.stdout.write(
                f"KAIZEN_SCAN new_items={c['new_items_scanned']} triggered={','.join(scan_res['triggered_ids']) or 'NONE'} "
                f"board_seq={c['head_board_seq']} transcript_line={c['head_transcript_line']}\n"
            )
        return 0
    except KaizenScannerError as exc:
        if getattr(args, "json", False):
            sys.stdout.write(json.dumps({"passed": False, "error": exc.code, "message": exc.message}, sort_keys=True) + "\n")
        else:
            sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
