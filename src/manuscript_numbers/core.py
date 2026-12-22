"""Core checks. Pure standard library; no network, no telemetry."""
from __future__ import annotations

import csv
import json
import math
import re
import zipfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from xml.etree import ElementTree

from ._markdown_tables import check_markdown_tables

NUMBER_RE = re.compile(r"(?<![\w.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])-?\d+(?:\.\d+)?")
# 19/102 (18.6%)  |  19 of 102 (18.6%)
PCT_RE = re.compile(
    r"(?P<n>\d[\d,]*)\s*(?:/|of)\s*(?P<N>\d[\d,]*)\s*\(\s*(?P<p>-?\d+(?:\.\d+)?)\s*%\s*\)"
)
# -0.47 (95% CI -0.83 to -0.10) ; 1.24 (95% CI 1.02, 1.51); optional p
CI_RE = re.compile(
    r"(?P<est>-?\d+(?:\.\d+)?)\s*\(\s*(?:95%\s*)?CI[:\s]*"
    r"(?P<lo>-?\d+(?:\.\d+)?)\s*(?:to|,|–|—|-)\s*(?P<hi>-?\d+(?:\.\d+)?)\s*\)"
    r"(?:\s*[,;]?\s*p\s*(?P<rel>[<=>])\s*(?P<p>\d+(?:\.\d+)?))?",
    re.IGNORECASE,
)


@dataclass
class Check:
    kind: str
    status: str  # PASS or CHECK
    label: str
    detail: str
    location: str = ""


@dataclass
class Report:
    source: str
    checks: list = field(default_factory=list)

    @property
    def passed(self):
        return sum(1 for c in self.checks if c.status == "PASS")

    @property
    def flagged(self):
        return sum(1 for c in self.checks if c.status != "PASS")

    def add(self, kind, ok, label, detail, location=""):
        self.checks.append(Check(kind, "PASS" if ok else "CHECK", label, detail, location))

    def to_dict(self):
        return {"source": self.source, "summary": {"pass": self.passed, "check": self.flagged},
                "checks": [asdict(c) for c in self.checks]}

    def to_markdown(self):
        lines = [f"# Manuscript numbers audit: {self.source}", "",
                 f"**{self.passed} PASS · {self.flagged} CHECK**", "",
                 "| Status | Kind | Item | Detail | Location |",
                 "|---|---|---|---|---|"]
        for c in self.checks:
            esc = lambda s: str(s).replace("|", "\\|")
            lines.append(f"| {c.status} | {c.kind} | {esc(c.label)} | {esc(c.detail)} | {esc(c.location)} |")
        return "\n".join(lines) + "\n"


def read_manuscript(path: str | Path) -> str:
    p = Path(path)
    if p.suffix.lower() == ".docx":
        with zipfile.ZipFile(p) as z:
            xml = z.read("word/document.xml")
        root = ElementTree.fromstring(xml)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paras = []
        for para in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
            paras.append("".join(t.text or "" for t in para.iter(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")))
        return "\n".join(paras)
    return p.read_text(encoding="utf-8", errors="replace")


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _decimals(s: str) -> int:
    s = s.replace(",", "")
    return len(s.split(".")[1]) if "." in s else 0


def matches(value: float, printed: str, abs_tol: float = 0.0, rel_tol: float = 0.0) -> bool:
    """True if printed number is value correctly rounded, or within tolerance."""
    p = _num(printed)
    if abs(p - value) <= abs_tol or (value and abs(p - value) / abs(value) <= rel_tol):
        return True
    return round(value, _decimals(printed)) == p


def line_of(text: str, pos: int) -> str:
    return f"line {text.count(chr(10), 0, pos) + 1}"


def check_percentages(text, report: Report, abs_tol=0.05):
    for m in PCT_RE.finditer(text):
        n, N, p = _num(m["n"]), _num(m["N"]), float(m["p"])
        if N == 0:
            report.add("percentage", False, m.group(0), "denominator is zero", line_of(text, m.start()))
            continue
        true = 100 * n / N
        ok = matches(true, m["p"], abs_tol=abs_tol)
        report.add("percentage", ok, m.group(0),
                   f"{n:g}/{N:g} = {true:.4g}%" + ("" if ok else f", printed {p:g}%"),
                   line_of(text, m.start()))


def _norm_sf(z):  # survival function of standard normal
    return 0.5 * math.erfc(z / math.sqrt(2))


def check_cis(text, report: Report, log_scale=False, tol=0.02):
    for m in CI_RE.finditer(text):
        est, lo, hi = float(m["est"]), float(m["lo"]), float(m["hi"])
        loc = line_of(text, m.start())
        if lo > hi:
            report.add("ci", False, m.group(0), "lower bound exceeds upper bound", loc)
            continue
        if not (lo - tol <= est <= hi + tol):
            report.add("ci", False, m.group(0), "estimate outside its CI", loc)
            continue
        use_log = log_scale or (est > 0 and lo > 0 and abs(math.log(est) - (math.log(lo) + math.log(hi)) / 2)
                                < abs(est - (lo + hi) / 2))
        if use_log and lo > 0:
            mid = math.exp((math.log(lo) + math.log(hi)) / 2)
            se = (math.log(hi) - math.log(lo)) / (2 * 1.959964)
            z = math.log(est) / se if se else 0.0
            scale = "log"
        else:
            mid = (lo + hi) / 2
            se = (hi - lo) / (2 * 1.959964)
            z = est / se if se else 0.0
            scale = "linear"
        p_calc = 2 * _norm_sf(abs(z))
        # midpoint agreement allowing rounding of printed bounds
        mid_ok = abs(mid - est) <= max(tol, 0.5 * 10 ** -_decimals(m["est"]) + 0.01)
        detail = f"{scale} midpoint {mid:.4g}, implied SE {se:.4g}, implied p {p_calc:.4g}"
        ok = mid_ok
        if m["p"]:
            p_print, rel = float(m["p"]), m["rel"]
            if rel == "=":
                p_ok = matches(p_calc, m["p"], abs_tol=0.01) or (p_calc < 0.001 and p_print <= 0.001)
            elif rel == "<":
                p_ok = p_calc < p_print * 1.5
            else:
                p_ok = p_calc > p_print / 1.5
            ok = ok and p_ok
            detail += f"; printed p{rel}{m['p']}" + ("" if p_ok else " disagrees")
        if not mid_ok:
            detail += f"; estimate {est:g} is not the CI midpoint (check rounding/asymmetry)"
        report.add("ci", ok, m.group(0), detail, loc)


def load_source(path: str | Path) -> dict:
    """CSV with columns key,value[,label] or JSON {values:{}, totals:[], stale:[]}."""
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "values" not in data and "totals" not in data:
            data = {"values": data}
        data.setdefault("values", {})
        data.setdefault("totals", [])
        data.setdefault("stale", [])
        return data
    values, totals = {}, []
    with p.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if row.get("parts") and row.get("total"):
                totals.append({"label": row.get("key") or row.get("label") or "total",
                               "parts": [float(x) for x in row["parts"].split(";") if x.strip()],
                               "total": float(row["total"])})
            elif row.get("key") and row.get("value"):
                values[row["key"]] = float(row["value"].replace(",", ""))
    return {"values": values, "totals": totals, "stale": []}


def check_source_values(text, source: dict, report: Report, abs_tol=0.0, rel_tol=0.0):
    printed = [(m.group(0), m.start()) for m in NUMBER_RE.finditer(text)]
    for key, value in source.get("values", {}).items():
        hits = [(s, pos) for s, pos in printed if matches(float(value), s, abs_tol, rel_tol)]
        # exact-ish hits only: avoid counting e.g. year 2026 matching value 2026.4 rounding
        if hits:
            report.add("source-value", True, key,
                       f"source {value:g} found as {hits[0][0]} ({len(hits)} occurrence(s))",
                       line_of(text, hits[0][1]))
        else:
            report.add("source-value", False, key,
                       f"source {value:g} not found in manuscript at any rounding")


def check_totals(source: dict, report: Report, abs_tol=1e-9):
    for t in source.get("totals", []):
        parts = [float(x) for x in t["parts"]]
        total = float(t["total"])
        s = sum(parts)
        report.add("total", abs(s - total) <= max(abs_tol, 1e-9), t.get("label", "total"),
                   f"parts {' + '.join(f'{x:g}' for x in parts)} = {s:g}, stated total {total:g}")


def check_stale(text, stale: list, report: Report):
    for item in stale:
        item = str(item).strip()
        if not item:
            continue
        hits = [m.start() for m in re.finditer(re.escape(item), text)]
        report.add("stale-value", not hits, item,
                   "not present" if not hits else f"still present {len(hits)} time(s)",
                   line_of(text, hits[0]) if hits else "")


def split_sections(text: str):
    """Return (abstract, body, tables) text blocks by simple heading heuristics."""
    lines = text.splitlines()
    abstract, body, tables = [], [], []
    mode = "body"
    for ln in lines:
        stripped = ln.strip().strip("#").strip().lower()
        if stripped.startswith("abstract"):
            mode = "abstract"
            continue
        if mode == "abstract" and re.match(
                r"(introduction|background|methods|materials|results|discussion|conclusion|keywords)\b",
                stripped):
            mode = "body"
        if ln.strip().startswith("|") and ln.count("|") >= 2:
            tables.append(ln)
        (abstract if mode == "abstract" else body).append(ln)
    return "\n".join(abstract), "\n".join(body), "\n".join(tables)


def _number_set(text):
    return {round(_num(m.group(0)), 6) for m in NUMBER_RE.finditer(text)}


def check_consistency(text, report: Report):
    abstract, body, tables = split_sections(text)
    if not abstract.strip():
        report.add("consistency", True, "abstract/body/tables",
                   "no abstract section detected; consistency check skipped")
        return
    abstract = re.sub(r"95%\s*CI", "CI", abstract, flags=re.IGNORECASE)
    elsewhere = _number_set(body) | _number_set(tables)
    for m in NUMBER_RE.finditer(abstract):
        v = _num(m.group(0))
        # ignore years, small integers (counts of sections etc.) unless decimal
        if "." not in m.group(0) and (v < 10 or 1900 <= v <= 2100):
            continue
        found = any(matches(v, f"{e:.10g}") or matches(e, m.group(0)) for e in elsewhere)
        report.add("consistency", found, f"abstract value {m.group(0)}",
                   "also appears in body/tables" if found
                   else "appears only in abstract; verify against body/tables",
                   line_of(text, text.find(m.group(0))))


def audit(manuscript_path, source_path=None, stale_path=None, abs_tol=0.0, rel_tol=0.0,
          pct_tol=0.05, log_scale=False, consistency=True) -> Report:
    text = read_manuscript(manuscript_path)
    report = Report(source=str(manuscript_path))
    check_percentages(text, report, abs_tol=pct_tol)
    check_cis(text, report, log_scale=log_scale)
    if Path(manuscript_path).suffix.lower() in {".md", ".markdown"}:
        check_markdown_tables(text, report)
    source = {"values": {}, "totals": [], "stale": []}
    if source_path:
        source = load_source(source_path)
        check_source_values(text, source, report, abs_tol, rel_tol)
        check_totals(source, report)
    stale = list(dict.fromkeys(str(x) for x in source.get("stale", [])))
    if stale_path:
        stale += [ln.strip() for ln in Path(stale_path).read_text(encoding="utf-8").splitlines()
                  if ln.strip() and not ln.strip().startswith("#")]
    stale = list(dict.fromkeys(stale))
    if stale:
        check_stale(text, stale, report)
    if consistency:
        check_consistency(text, report)
    return report
