# Manuscript Numbers Checker

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25169217.svg)](https://doi.org/10.5281/zenodo.25169217)

A small, dependency-free CLI that audits the numbers in a manuscript
(Markdown, plain text, or DOCX) against your source data, so a stale or
mistyped value is caught before submission instead of by a reviewer.

## What it checks

- **Percentages** — every `n/N (p%)` (or `n of N (p%)`) recomputed.
- **Confidence intervals** — estimate is the CI midpoint (linear or log
  scale for ratio measures), implied SE, and implied p-value versus the
  printed p.
- **Source values** — each value in a source CSV/JSON (your locked results
  file) appears in the manuscript at a correct rounding.
- **Totals and subtotals** — parts sum to the stated total.
- **Markdown table totals** — check explicitly labelled row and column sums
  without needing a source file.
- **Stale values** — a list of superseded values/phrases that must no
  longer appear anywhere.
- **Abstract / body / table consistency** — numbers in the abstract that
  appear nowhere in the body or tables are flagged for verification.

Reports are Markdown or JSON, with PASS/CHECK per item and line numbers.
Exit code is 1 when anything is flagged (use `--no-fail` to override),
so it drops into CI or a pre-submission script.

## Install

```bash
pip install manuscript-numbers-checker
# or from source
pip install git+https://github.com/mingstoneqian/manuscript-numbers-checker
```

## Use

```bash
manuscript-numbers-checker audit manuscript.md \
  --source source_values.json \
  --stale stale_values.txt \
  --output report.md
```

Source CSV format (`key,value,parts,total`):

```csv
key,value,parts,total
pooled_difference,-0.4657,,
participants_by_arm,,340;337,677
```

Source JSON format:

```json
{"values": {"pooled_difference": -0.4657},
 "totals": [{"label": "participants by arm", "parts": [340, 337], "total": 677}],
 "stale": ["-0.45"]}
```

Rounding: a printed number passes if it is the source value correctly
rounded to the printed decimals; widen with `--abs-tol` / `--rel-tol`.
Percentage tolerance defaults to 0.05 percentage points (`--pct-tol`).
Use `--log-scale` to force ratio-measure CIs, `--format json` for
machine-readable output, `--no-consistency` to skip the abstract check.

Try the synthetic example:

```bash
manuscript-numbers-checker audit examples/manuscript.md \
  --source examples/source_values.json --stale examples/stale_values.txt
```

### Markdown table sums

In `.md` and `.markdown` files, a simple pipe table can declare a `Total` or
`Sum` as its last column, final row, or both. The first column holds labels.
For example:

| Item | Blue | Red | Total |
|---|---:|---:|---:|
| Pens | 2 | 3 | 5 |
| Notebooks | 1 | 4 | 5 |
| Total | 3 | 7 | 10 |

The checker adds the printed values as exact decimals and reports discrepancies
at the row with the stated total. It skips any sum with a blank or nonnumeric
operand (including percentages and ranges), and ignores fenced code and tables
with uneven rows or escaped pipe separators. It does not infer a total from an
unlabelled row or column.

## Limitations

Pattern-based: it finds numbers written in the common forms above.
Implied p-values use a normal approximation. A CHECK means "verify",
not "wrong" — asymmetric CIs (e.g. bootstrap) will flag by design.
It never edits your manuscript and makes no network calls.

## Related

- [meta-analysis-audit-toolkit](https://github.com/mingstoneqian/meta-analysis-audit-toolkit)
  — PRISMA counts, effect sizes, heterogeneity, RoB/GRADE tables.

## License

MIT. See [CONTRIBUTING.md](CONTRIBUTING.md) to help.
