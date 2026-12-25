"""Inputs the CS-33 and CS-34 guards used to skip: feeds over the size cap, and FALSIFIED rows hidden by the row format."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import _strict_zone_b, cli, diagnose, law2b_rescue_guard, sop12_guard
from aletheia.strict_io import AletheiaError

STALL = "Want me to queue a run?"


def _row(agent: str, text: str, seq: int) -> str:
    return json.dumps({"seq": seq, "agent": agent, "text": text}) + "\n"


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aletheia_t_blind_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def error_code(self, fn, *args, **kwargs) -> str:
        with self.assertRaises(AletheiaError) as ctx:
            fn(*args, **kwargs)
        return ctx.exception.code


class TailReadTests(TempCase):
    def tail(self, path: Path, cap: int) -> tuple[bytes, int]:
        return _strict_zone_b.open_regular_file_tail(path, "t", err_cls=AletheiaError, max_bytes=cap)

    def test_every_cap_returns_whole_newest_lines_and_the_exact_skip(self) -> None:
        data = "aa\nb\u00e9b\n\ncccc\nd\n".encode("utf-8")
        path = self.write("f", data.decode("utf-8"))
        starts = [0] + [i + 1 for i, byte in enumerate(data) if byte == 10 and i + 1 < len(data)]
        for cap in range(1, len(data) + 3):
            want = [s for s in starts if len(data) - s <= cap]
            if not want:
                self.assertEqual(self.error_code(self.tail, path, cap), "FILE_TOO_LARGE", cap)
                continue
            self.assertEqual(self.tail(path, cap), (data[want[0]:], want[0]), cap)

    def test_last_line_longer_than_the_window_is_refused_not_dropped(self) -> None:
        for text in ("x" * 50, "a\n" + "x" * 50 + "\n", "a\n" + "x" * 50):
            self.assertEqual(self.error_code(self.tail, self.write("f", text), 20), "FILE_TOO_LARGE")

    def test_feed_that_grows_during_the_read_stops_at_the_first_size(self) -> None:
        for cap in (8, 100):
            path = self.write("f", "one\ntwo\nthree\n")
            real_read = os.read

            def growing_read(fd: int, n: int) -> bytes:
                with open(path, "ab") as fh:
                    fh.write(b"late\n" * 50)
                return real_read(fd, n)

            with patch.object(_strict_zone_b.os, "read", growing_read):
                data, skipped = self.tail(path, cap)
            self.assertEqual((data, skipped), (b"three\n", 8) if cap == 8 else (b"one\ntwo\nthree\n", 0))

    def test_links_fifos_directories_and_bad_caps_are_refused(self) -> None:
        real = self.write("d/f", "x\n")
        (self.root / "link").symlink_to(real)
        (self.root / "dirlink").symlink_to(real.parent, target_is_directory=True)
        os.mkfifo(self.root / "fifo")
        self.assertEqual(self.error_code(self.tail, self.root / "link", 9), "IO_ERROR")
        self.assertEqual(self.error_code(self.tail, self.root / "dirlink" / "f", 9), "IO_ERROR")
        self.assertEqual(self.error_code(self.tail, self.root / "fifo", 9), "NOT_REGULAR_FILE")
        self.assertEqual(self.error_code(self.tail, self.root / "d", 9), "NOT_REGULAR_FILE")
        self.assertEqual(self.error_code(self.tail, self.root / "missing", 9), "IO_ERROR")
        for cap in (0, -1, True, 1.0, None):
            self.assertEqual(self.error_code(self.tail, real, cap), "FILE_TOO_LARGE")


class LargeFeedTests(TempCase):
    def test_board_over_the_cap_is_scanned_and_the_gap_is_reported(self) -> None:
        filler = _row("worker", "x" * 180, 1) * 40
        board = self.write("board.jsonl", filler + _row("coordinator", STALL, 99))
        with patch.object(sop12_guard, "MAX_SCAN_BYTES", 512):
            res = sop12_guard.diagnose_sop12_board(board)
            pattern = sop12_guard.check_sop12_pattern(board_path=board)
        self.assertEqual((res["status"], res["finding_count"], res["findings"][0]["context"]), ("ALERT", 1, "board:seq=99"))
        self.assertTrue(0 < res["skipped_bytes"] < len(filler))
        self.assertIn(f"{res['skipped_bytes']} earlier bytes were not", pattern["evidence"][-1])
        whole = sop12_guard.diagnose_sop12_board(board)
        self.assertEqual((whole["status"], whole["skipped_bytes"]), ("ALERT", 0))
        self.assertEqual(len(sop12_guard.check_sop12_pattern(board_path=board)["evidence"]), 1)

    def test_stall_before_the_window_is_not_called_scanned(self) -> None:
        board = self.write("board.jsonl", _row("coordinator", STALL, 1) + _row("coordinator", "ok", 2) * 40)
        with patch.object(sop12_guard, "MAX_SCAN_BYTES", 512):
            pattern = sop12_guard.check_sop12_pattern(board_path=board)
        self.assertEqual((pattern["status"], len(pattern["evidence"])), ("CLEAR", 1))
        self.assertIn("were not", pattern["evidence"][0])

    def test_transcript_over_the_cap_labels_lines_from_the_window(self) -> None:
        rows = [{"role": "user", "content": "x" * 180}] * 10 + [{"role": "assistant", "content": STALL}]
        path = self.write("t.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
        self.assertEqual(sop12_guard.diagnose_sop12_transcript(path)["findings"][0]["context"], "transcript:step=11")
        with patch.object(sop12_guard, "MAX_SCAN_BYTES", 512):
            res = sop12_guard.diagnose_sop12_transcript(path)
            pattern = sop12_guard.check_sop12_pattern(transcript_path=path)
        self.assertEqual((res["finding_count"], res["findings"][0]["context"]), (1, "transcript:step=window+3"))
        self.assertTrue(pattern["evidence"][-1].startswith("transcript: only the newest lines"))

    def test_diagnose_reads_a_large_board_without_inventing_a_silent_keeper(self) -> None:
        self.write("exp/cartography/frontier_portals.md", "## Portal 1: a\n\n## Portal 2: b\n" + "notes " * 250)
        posts = "".join(_row("portal-keeper", "mapped", n) for n in range(1, 40)) + _row("portal-keeper", "[done]", 40)
        board = self.write("board.jsonl", posts)

        def static_map() -> dict:
            return diagnose.diagnose_expedition(self.root / "exp", board_path=board)["patterns"][0]

        self.assertEqual(static_map()["risk_score"], 0)
        with patch.object(diagnose, "MAX_BOARD_BYTES", 80):
            pattern = static_map()
        self.assertEqual(pattern["risk_score"], 0, pattern)
        self.assertIn("only the newest 1 messages were read", pattern["evidence"][0])
        board.write_text(posts + _row("worker", "x", 41), encoding="utf-8")
        with patch.object(diagnose, "MAX_BOARD_BYTES", 60):
            self.assertEqual(static_map()["risk_score"], 35)
        board.write_text(_row("worker", "x", 1), encoding="utf-8")
        self.assertEqual(static_map()["risk_score"], 50)


class NothingScannedTests(TempCase):
    def test_expedition_dir_alone_is_refused_by_both_commands(self) -> None:
        for main, argv in ((cli.main, ["sop12-check"]), (sop12_guard.main, [])):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                rc = main([*argv, "--expedition-dir", str(self.root), "--json"])
            self.assertEqual(rc, 2)
            self.assertIn("CS33_NO_INPUT", out.getvalue())

    def test_pattern_says_when_it_checked_nothing(self) -> None:
        self.assertIn("not checked", sop12_guard.check_sop12_pattern(self.root)["evidence"][0])
        self.assertEqual(sop12_guard.check_sop12_pattern(self.root, reply_text="Dispatched.")["evidence"], [])


class PluralModalTests(unittest.TestCase):
    def test_should_we_is_a_stall_and_plain_statements_are_not(self) -> None:
        for text in ("Should we dispatch a worker for this?", "Shall we go ahead and queue it?"):
            self.assertEqual(sop12_guard.detect_confirmation_stall(text)["status"], "ALERT", text)
        for text in ("We should run this nightly.", "Next we test the null.", "Should we merge PR #42 into main?"):
            self.assertEqual(sop12_guard.detect_confirmation_stall(text)["status"], "CLEAR", text)


class AuditRowTests(TempCase):
    HEAD = "| ID | T | W | Hyp | M | O | N | Verdict | A |\n|---|---|---|---|---|---|---|---|---|\n"
    ROW = "| R-1 | t | w | near-miss, wins 1 regime | m | o | n | FALSIFIED | a |"

    def scan(self, row: str) -> dict:
        return law2b_rescue_guard.diagnose_law2b_audit_log(self.write("L.md", self.HEAD + row + "\n"))

    def test_row_format_cannot_hide_a_premature_closure(self) -> None:
        rows = {
            "plain": self.ROW,
            "escaped pipe": self.ROW.replace("| m |", r"| p \| q |"),
            "pipe in code": self.ROW.replace("| m |", "| `p|q` |"),
            "pipe in math": self.ROW.replace("| m |", "| $|x|$ |"),
            "dollar amounts": self.ROW.replace("| m | o |", "| $5 | $6 |"),
            "empty id": self.ROW.replace("| R-1 |", "||"),
            "line separator": self.ROW.replace("| m |", "| m\u2028 |"),
            "form feed": self.ROW.replace("| m |", "| m\x0c |"),
            "mixed verdict": self.ROW.replace("FALSIFIED", "NOT FALSIFIED in arm A; FALSIFIED in arm B"),
        }
        for label, row in rows.items():
            res = self.scan(row)
            self.assertEqual((res["status"], res["finding_count"], res["scanned_falsified_rows"]), ("ALERT", 1, 1), label)

    def test_rows_that_close_nothing_or_close_honestly_stay_clear(self) -> None:
        for verdict in ("NOT FALSIFIED", "NON-FALSIFIED", "never falsified", "PREREGISTERED", "VERIFIED", "FALSIFIED_OR_HELD_HONEST"):
            self.assertEqual(self.scan(self.ROW.replace("FALSIFIED", verdict))["scanned_falsified_rows"], 0, verdict)
        rescued = self.ROW.replace("| m |", r"| after a gauge split \| basis change |")
        self.assertEqual((self.scan(rescued)["status"], self.scan(rescued)["scanned_falsified_rows"]), ("CLEAR", 1))
        # The verdict cell itself must not supply the obstruction.
        self.assertEqual(self.scan(self.ROW.replace("FALSIFIED", "FALSIFIED, structural obstruction"))["status"], "ALERT")

    def test_each_row_counts_once_and_max_rows_keeps_the_newest(self) -> None:
        log = self.write("L.md", self.HEAD + (self.ROW.replace("| m |", "| `p|q` |") + "\n") * 3 + self.ROW.replace("FALSIFIED", "VERIFIED"))
        res = law2b_rescue_guard.diagnose_law2b_audit_log(log)
        self.assertEqual((res["scanned_rows"], res["scanned_falsified_rows"], res["finding_count"]), (5, 3, 3))
        self.assertEqual(law2b_rescue_guard.diagnose_law2b_audit_log(log, max_rows=1)["finding_count"], 0)
        self.assertEqual(law2b_rescue_guard.diagnose_law2b_audit_log(log, max_rows=2)["finding_count"], 1)

    def test_audit_log_cap_matches_diagnose(self) -> None:
        log = self.write("L.md", self.HEAD + self.ROW + "\n")
        with patch.object(law2b_rescue_guard, "MAX_SCAN_BYTES", 10):
            self.assertEqual(law2b_rescue_guard.diagnose_law2b_audit_log(log)["finding_count"], 1)
        with patch.object(law2b_rescue_guard, "MAX_AUDIT_LOG_BYTES", 10):
            self.assertEqual(self.error_code(law2b_rescue_guard.diagnose_law2b_audit_log, log), "CS34_FILE_TOO_LARGE")

    def test_mixed_verdict_in_json_is_a_closure(self) -> None:
        for verdict, want in (("NOT_FALSIFIED", False), ("NOT FALSIFIED (A), FALSIFIED (B)", True), ("FALSIFIED", True), ("PASS", False)):
            path = self.write("v.json", json.dumps({"verdict": verdict, "signal_strength": "Promising"}))
            res = law2b_rescue_guard.diagnose_law2b_verdict_json(path)
            self.assertEqual((res["is_falsified"], res["status"] == "ALERT"), (want, want), verdict)


if __name__ == "__main__":
    unittest.main()
