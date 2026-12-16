#!/usr/bin/env python3
"""pdf_layout_audit.py -- fail-closed PDF layout & overflow gate (SOP-26).

Usage:
  python3 -I -B scripts/pdf_layout_audit.py <pdf> [--tex T] [--log L]
      [--min-span-ratio 0.68] [--min-margin-pt 36.0] [--min-vmargin-pt 18.0]
      [--max-overfull-pt 1.0]
      [--render-dir DIR] [--json]

Checks (exit 0 only if ALL pass; 1 on any gate failure; 2 on tool/usage error):
  G1 edge bleed     : every word box (pdftotext -bbox) and every inked region
                      (gs -sDEVICE=bbox) must lie >= min_margin_pt inside the
                      MediaBox left/right and >= min_vmargin_pt top/bottom
                      (heads/folios live in the vertical margins), every page.
  G2 narrow column  : median (x_max - x_min) / W over body pages (>= 10 text
                      lines) must be >= min_span_ratio.
  G3 overfull boxes : (with --log) max "Overfull \\hbox (X pt too wide)" must be
                      <= max_overfull_pt; undefined refs/citations also fail.
  G4 source guard   : (with --tex) amsart without geometry; long \\title without
                      a short running head (or a short head > 52 chars);
                      missing microtype / xurl.
Stdlib only; no asserts; deterministic output (safe under -I, -O, -W error).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys

TOOL_ERROR = 2
GATE_FAIL = 1
LONG_TITLE_CHARS = 55
MAX_SHORT_TITLE_CHARS = 52
BODY_PAGE_MIN_LINES = 10

_WORD_RE = re.compile(
    r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>'
)
_LINE_RE = re.compile(r'<line xMin="([-\d.]+)" yMin="[-\d.]+" xMax="([-\d.]+)"')
_PAGE_RE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">')
_GS_BBOX_RE = re.compile(
    r"%%HiResBoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"
)
_OVERFULL_RE = re.compile(
    r"Overfull \\hbox \(([\d.]+)pt too wide\)\s*(.*?)$", re.MULTILINE
)
_UNDEF_RE = re.compile(
    r"(LaTeX Warning: (?:Reference|Citation) [`'].*?' on page \d+ undefined"
    r"|There were undefined references"
    r"|Package natbib Warning: Citation .*? undefined)"
)


class ToolError(Exception):
    """Raised when an external tool is missing or fails."""


def _run(cmd):
    exe = shutil.which(cmd[0])
    if exe is None:
        raise ToolError("required tool not found on PATH: %s" % cmd[0])
    proc = subprocess.run(
        [exe] + cmd[1:], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=False,
    )
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), \
        proc.stderr.decode("utf-8", "replace")


def _unescape(text):
    return (text.replace("&lt;", "<").replace("&gt;", ">")
            .replace("&quot;", '"').replace("&apos;", "'")
            .replace("&amp;", "&"))


def extract_text_boxes(pdf):
    """Return a list of pages: {w, h, words:[(x0,y0,x1,y1,text)], lines:int}."""
    rc, out, err = _run(["pdftotext", "-bbox-layout", pdf, "-"])
    if rc != 0:
        raise ToolError("pdftotext failed (rc=%d): %s" % (rc, err.strip()))
    pages = []
    for chunk in out.split("</page>"):
        m = _PAGE_RE.search(chunk)
        if m is None:
            continue
        words = []
        for wm in _WORD_RE.finditer(chunk):
            x0, y0, x1, y1 = (float(v) for v in wm.groups()[:4])
            words.append((x0, y0, x1, y1, _unescape(wm.group(5))))
        pages.append({
            "w": float(m.group(1)), "h": float(m.group(2)),
            "words": words,
            "line_x": [(float(a), float(b)) for a, b in _LINE_RE.findall(chunk)],
            "lines": len(re.findall(r"<line[ >]", chunk)),
        })
    if not pages:
        raise ToolError("pdftotext returned no pages for %s" % pdf)
    return pages


def extract_ink_boxes(pdf):
    """Per-page inked bbox from ghostscript (PDF coords, origin bottom-left)."""
    rc, out, err = _run(["gs", "-q", "-dSAFER", "-dNOPAUSE", "-dBATCH",
                         "-sDEVICE=bbox", pdf])
    if rc != 0:
        raise ToolError("gs bbox failed (rc=%d): %s" % (rc, err.strip()[:400]))
    boxes = []
    for m in _GS_BBOX_RE.finditer(out + "\n" + err):
        boxes.append(tuple(float(v) for v in m.groups()))
    return boxes


def _pct(values, q):
    """Nearest-rank percentile (q in [0,100]) of a non-empty list."""
    vals = sorted(values)
    k = int(round((q / 100.0) * (len(vals) - 1)))
    return vals[max(0, min(len(vals) - 1, k))]


def audit_geometry(pdf, min_margin, min_span, min_vmargin):
    pages = extract_text_boxes(pdf)
    ink = extract_ink_boxes(pdf)
    if len(ink) != len(pages):
        raise ToolError("page count mismatch: pdftotext=%d gs=%d"
                        % (len(pages), len(ink)))
    per_page = []
    bleeds = []
    for idx, (pg, ib) in enumerate(zip(pages, ink), start=1):
        w, h = pg["w"], pg["h"]
        xs0 = [wd[0] for wd in pg["words"]]
        xs1 = [wd[2] for wd in pg["words"]]
        ys0 = [wd[1] for wd in pg["words"]]
        ys1 = [wd[3] for wd in pg["words"]]
        ink_empty = ib[2] <= ib[0] or ib[3] <= ib[1]
        if not ink_empty:
            # convert gs (bottom-left origin) to top-left origin like pdftotext
            xs0.append(ib[0])
            xs1.append(ib[2])
            ys0.append(h - ib[3])
            ys1.append(h - ib[1])
        if not xs0:
            per_page.append({"page": idx, "width": w, "height": h,
                             "empty": True, "lines": 0})
            continue
        x_min, x_max = min(xs0), max(xs1)
        y_min, y_max = min(ys0), max(ys1)
        text_x_min = min((wd[0] for wd in pg["words"]), default=None)
        text_x_max = max((wd[2] for wd in pg["words"]), default=None)
        rec = {
            "page": idx, "width": w, "height": h, "lines": pg["lines"],
            "x_min": round(x_min, 2), "x_max": round(x_max, 2),
            "y_min": round(y_min, 2), "y_max": round(y_max, 2),
            "text_x_min": None if text_x_min is None else round(text_x_min, 2),
            "text_x_max": None if text_x_max is None else round(text_x_max, 2),
            "span_ratio": round((x_max - x_min) / w, 4),
            # Typeset column width, robust to a few outlier lines (overfull
            # boxes, bleeding running heads) that would otherwise inflate span.
            "column_span_ratio": (round((_pct([b for _, b in pg["line_x"]], 90)
                                         - _pct([a for a, _ in pg["line_x"]], 10)) / w, 4)
                                  if pg["line_x"] else None),
            "left_margin": round(x_min, 2),
            "right_margin": round(w - x_max, 2),
            "top_margin": round(y_min, 2),
            "bottom_margin": round(h - y_max, 2),
        }
        per_page.append(rec)
        for wd in pg["words"]:
            sides = []
            if wd[2] > w - min_margin:
                sides.append("right")
            if wd[0] < min_margin:
                sides.append("left")
            if wd[1] < min_vmargin:
                sides.append("top")
            if wd[3] > h - min_vmargin:
                sides.append("bottom")
            if sides:
                bleeds.append({"page": idx, "sides": sides, "source": "text",
                               "box": [round(v, 2) for v in wd[:4]],
                               "text": wd[4][:60]})
        if not ink_empty:
            ink_top = [ib[0], h - ib[3], ib[2], h - ib[1]]
            sides = []
            if ink_top[2] > w - min_margin:
                sides.append("right")
            if ink_top[0] < min_margin:
                sides.append("left")
            if ink_top[1] < min_vmargin:
                sides.append("top")
            if ink_top[3] > h - min_vmargin:
                sides.append("bottom")
            if sides:
                bleeds.append({"page": idx, "sides": sides, "source": "ink",
                               "box": [round(v, 2) for v in ink_top],
                               "text": ""})
    body = [p for p in per_page
            if not p.get("empty") and p["lines"] >= BODY_PAGE_MIN_LINES]
    if body:
        median_span = statistics.median(p["column_span_ratio"] for p in body)
        median_extent = statistics.median(p["span_ratio"] for p in body)
    else:
        median_span = None
        median_extent = None
    nonempty = [p for p in per_page if not p.get("empty")]
    min_right = min((p["right_margin"] for p in nonempty), default=None)
    min_left = min((p["left_margin"] for p in nonempty), default=None)
    span_ok = median_span is not None and median_span >= min_span
    return {
        "pages": len(per_page),
        "page_size": [per_page[0]["width"], per_page[0]["height"]],
        "per_page": per_page,
        "body_pages": len(body),
        "median_span_ratio": None if median_span is None else round(median_span, 4),
        "median_extent_ratio": None if median_extent is None else round(median_extent, 4),
        "min_right_margin_pt": min_right,
        "min_left_margin_pt": min_left,
        "bleed_count": len(bleeds),
        "bleeds": bleeds[:50],
        "bleed_pages": sorted({b["page"] for b in bleeds}),
        "bleed_pass": not bleeds,
        "span_pass": span_ok,
    }


def audit_log(log_path, max_overfull):
    with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    lines = text.splitlines()
    items = []
    for i, line in enumerate(lines):
        m = _OVERFULL_RE.search(line)
        if m is None:
            continue
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        items.append({"pt": float(m.group(1)), "where": m.group(2).strip(),
                      "snippet": nxt[:110]})
    undefined = sorted(set(_UNDEF_RE.findall(text)))
    worst = max((it["pt"] for it in items), default=0.0)
    over = [it for it in items if it["pt"] > max_overfull]
    return {
        "overfull_count": len(items),
        "overfull_over_threshold": len(over),
        "max_overfull_pt": worst,
        "overfull": items,
        "overfull_vbox_count": text.count("Overfull \\vbox"),
        "undefined": undefined,
        "pass": not over and not undefined,
    }


def _strip_comments(src):
    out = []
    for line in src.splitlines():
        out.append(re.sub(r"(?<!\\)%.*$", "", line))
    return "\n".join(out)


def _balanced(src, start, open_ch, close_ch):
    """Return (content, end_index) of a balanced group starting at src[start]."""
    if start >= len(src) or src[start] != open_ch:
        return None, start
    depth = 0
    for j in range(start, len(src)):
        ch = src[j]
        if ch == "\\":
            continue
        if ch == open_ch and (j == 0 or src[j - 1] != "\\"):
            depth += 1
        elif ch == close_ch and (j == 0 or src[j - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return src[start + 1:j], j + 1
    return None, start


def _plain_len(tex):
    s = re.sub(r"\\[a-zA-Z]+\*?", "", tex)
    s = re.sub(r"[{}$\\^_]", "", s)
    s = s.replace("--", "-").replace("~", " ")
    return len(re.sub(r"\s+", " ", s).strip())


def audit_tex(tex_path):
    with open(tex_path, "r", encoding="utf-8", errors="replace") as fh:
        src = _strip_comments(fh.read())
    problems = []
    cls = re.search(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}", src)
    docclass = cls.group(1).strip() if cls else None
    pkgs = set()
    for m in re.finditer(r"\\(?:usepackage|RequirePackage)(?:\[[^\]]*\])?\{([^}]+)\}", src):
        for name in m.group(1).split(","):
            pkgs.add(name.strip())
    if docclass == "amsart" and "geometry" not in pkgs:
        problems.append("amsart without geometry: \\textwidth=360pt (5.0in, 58.8% of letter width)")
    for need in ("microtype", "xurl"):
        if need not in pkgs:
            problems.append("missing package: %s" % need)
    title = {"present": False}
    tm = re.search(r"\\title\s*", src)
    if tm is not None:
        pos = tm.end()
        short = None
        if pos < len(src) and src[pos] == "[":
            short, pos = _balanced(src, pos, "[", "]")
        full, _ = _balanced(src, pos, "{", "}")
        full_len = _plain_len(full) if full is not None else 0
        short_len = _plain_len(short) if short is not None else None
        title = {"present": True, "full_chars": full_len,
                 "short_chars": short_len, "short": short}
        if short is None and full_len > LONG_TITLE_CHARS:
            problems.append("\\title is %d chars (> %d) with no \\title[...] short running head"
                            % (full_len, LONG_TITLE_CHARS))
        if short_len is not None and short_len > MAX_SHORT_TITLE_CHARS:
            problems.append("short running head is %d chars (> %d)"
                            % (short_len, MAX_SHORT_TITLE_CHARS))
    return {"documentclass": docclass, "packages": sorted(pkgs),
            "title": title, "problems": problems, "pass": not problems}


def render(pdf, outdir):
    os.makedirs(outdir, exist_ok=True)
    rc, _, err = _run(["pdftoppm", "-png", "-r", "150", pdf,
                       os.path.join(outdir, "page")])
    if rc != 0:
        raise ToolError("pdftoppm failed (rc=%d): %s" % (rc, err.strip()))
    return sorted(f for f in os.listdir(outdir) if f.startswith("page") and f.endswith(".png"))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def build_report(args):
    report = {"pdf": os.path.basename(args.pdf), "pdf_sha256": _sha256(args.pdf),
              "thresholds": {"min_span_ratio": args.min_span_ratio,
                             "min_margin_pt": args.min_margin_pt,
                             "min_vmargin_pt": args.min_vmargin_pt,
                             "max_overfull_pt": args.max_overfull_pt}}
    geo = audit_geometry(args.pdf, args.min_margin_pt, args.min_span_ratio,
                         args.min_vmargin_pt)
    report["geometry"] = geo
    failures = []
    if not geo["bleed_pass"]:
        failures.append("EDGE_BLEED: %d box(es) within %.1fpt (L/R) or %.1fpt (T/B) of / past"
                        " page edge on pages %s" % (geo["bleed_count"], args.min_margin_pt,
                                                    args.min_vmargin_pt, geo["bleed_pages"]))
    if not geo["span_pass"]:
        failures.append("NARROW_COLUMN: median body column span ratio %s < %.3f"
                        % (geo["median_span_ratio"], args.min_span_ratio))
    if args.log:
        lg = audit_log(args.log, args.max_overfull_pt)
        report["log"] = lg
        if lg["overfull_over_threshold"]:
            failures.append("OVERFULL_HBOX: %d warning(s) > %.2fpt (max %.2fpt)"
                            % (lg["overfull_over_threshold"], args.max_overfull_pt,
                               lg["max_overfull_pt"]))
        if lg["undefined"]:
            failures.append("UNDEFINED_REFS: %d" % len(lg["undefined"]))
    if args.tex:
        tx = audit_tex(args.tex)
        report["tex"] = tx
        for prob in tx["problems"]:
            failures.append("TEX_GUARD: " + prob)
    if args.render_dir:
        report["rendered_pages"] = len(render(args.pdf, args.render_dir))
    report["failures"] = failures
    report["verdict"] = "PASS" if not failures else "FAIL"
    return report


def print_human(rep):
    geo = rep["geometry"]
    print("pdf_layout_audit: %s  [%s]" % (rep["pdf"], rep["verdict"]))
    print("  pages=%d size=%sx%s body_pages=%d median_column_span=%s median_extent=%s"
          " min_left=%s min_right=%s bleeds=%d"
          % (geo["pages"], geo["page_size"][0], geo["page_size"][1], geo["body_pages"],
             geo["median_span_ratio"], geo["median_extent_ratio"], geo["min_left_margin_pt"],
             geo["min_right_margin_pt"], geo["bleed_count"]))
    for p in geo["per_page"]:
        if p.get("empty"):
            print("    p%-3d (empty)" % p["page"])
            continue
        print("    p%-3d lines=%-3d x=[%7.2f,%7.2f] extent=%.3f column=%s Lmargin=%7.2f Rmargin=%7.2f"
              % (p["page"], p["lines"], p["x_min"], p["x_max"], p["span_ratio"],
                 p["column_span_ratio"],
                 p["left_margin"], p["right_margin"]))
    for b in geo["bleeds"][:10]:
        print("    BLEED p%d %s %s %s %r" % (b["page"], "/".join(b["sides"]),
                                         b["source"], b["box"], b["text"]))
    if "log" in rep:
        lg = rep["log"]
        print("  log: overfull=%d (>thr %d) max=%.2fpt vbox=%d undefined=%d"
              % (lg["overfull_count"], lg["overfull_over_threshold"],
                 lg["max_overfull_pt"], lg["overfull_vbox_count"], len(lg["undefined"])))
        for it in lg["overfull"]:
            print("    OVERFULL %8.3fpt %s | %s" % (it["pt"], it["where"], it["snippet"][:70]))
    if "tex" in rep:
        tx = rep["tex"]
        print("  tex: class=%s title=%s" % (tx["documentclass"], tx["title"]))
    if "rendered_pages" in rep:
        print("  rendered %d PNG page(s)" % rep["rendered_pages"])
    for f in rep["failures"]:
        print("  FAIL " + f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fail-closed PDF layout & overflow gate.")
    ap.add_argument("pdf")
    ap.add_argument("--tex")
    ap.add_argument("--log")
    ap.add_argument("--min-span-ratio", type=float, default=0.68)
    ap.add_argument("--min-margin-pt", type=float, default=36.0)
    ap.add_argument("--min-vmargin-pt", type=float, default=18.0,
                    help="top/bottom bleed threshold; running heads and folios "
                         "legitimately sit inside the vertical text margins")
    ap.add_argument("--max-overfull-pt", type=float, default=1.0)
    ap.add_argument("--render-dir")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    for label, path in (("pdf", args.pdf), ("tex", args.tex), ("log", args.log)):
        if path is not None and not os.path.isfile(path):
            print("pdf_layout_audit: ERROR %s not found: %s" % (label, path), file=sys.stderr)
            return TOOL_ERROR
    try:
        rep = build_report(args)
    except (ToolError, OSError, ValueError) as exc:
        print("pdf_layout_audit: ERROR %s" % exc, file=sys.stderr)
        return TOOL_ERROR
    if args.json:
        print(json.dumps(rep, indent=1, sort_keys=True))
    else:
        print_human(rep)
    return 0 if rep["verdict"] == "PASS" else GATE_FAIL


if __name__ == "__main__":
    sys.exit(main())
