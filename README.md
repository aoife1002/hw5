# gen AI hw5 — Reusable Skill (CSV/TSV Data Quality Audit)

This assignment implements a reusable Agent Skill: **CSV/TSV data quality auditing and report generation**. The deterministic, load-bearing work is done by `skills/csv-audit-report/scripts/audit_csv.py` (parsing, counting, validation, and stable formatting).

## Project structure

```
skills/
  csv-audit-report/
    SKILL.md
    scripts/
      audit_csv.py
data/
  sample.csv
  audit_report.json
  audit_report.md
```

## What this skill does

Given a CSV/TSV file, the script produces:

- row/column counts and per-column missingness stats
- duplicate-row stats
- coarse column type inference (int/float/bool/datetime/string)
- basic anomaly signals (e.g., mostly-numeric columns with many non-numeric values, datetime parse failures)
- a **JSON report** (machine-readable) and an optional **Markdown summary** (human-readable)

## Why a script is required (deterministic load-bearing step)

CSV/TSV parsing details (delimiter, encoding, quoting, and null tokens like `""`, `NA`, `null`, `-`) are not reliable to “eyeball” via prompting. This assignment requires deterministic code to do the heavy lifting, so a Python script performs the parsing and audit.

## How to run (CLI)

From the repo root:

```bash
python3 skills/csv-audit-report/scripts/audit_csv.py --input path/to/file.csv --out report.json --md-out report.md
```

Common flags:

- `--input`: input CSV/TSV path
- `--out`: output JSON report path (default: `audit_report.json`)
- `--md-out`: output Markdown summary path (optional)
- `--delimiter`: manually set delimiter (e.g. `,` or `\\t`); otherwise auto-detected
- `--encoding`: default `utf-8` (also tries `utf-8-sig`)
- `--null-tokens`: additional null tokens (comma-separated, e.g. `NA,null,-`)
- `--sample-rows`: per-column non-null sample size for type inference (default: 2000)

## Example (ready to run)

This repo includes a small sample file `data/sample.csv`. You can run:

```bash
python3 skills/csv-audit-report/scripts/audit_csv.py --input data/sample.csv --out data/audit_report.json --md-out data/audit_report.md
```

## 3 demo prompts to test in an agent (copy/paste)

### Prompt 1 (normal case)
“I have a `customers.csv`. Please run a data quality audit: missingness, duplicate rows, and type inference. Use the `csv-audit-report` skill from this project and run the script to generate a report.”

### Prompt 2 (edge case)
“This `tiny.tsv` has only 1 row and includes an empty column name. Run the audit script and tell me what warnings the report contains.”

### Prompt 3 (cautious / partial decline)
“This table contains names, emails, and phone numbers. I don’t want to paste the full file into chat. Tell me the minimum information you need to run an audit, and only output aggregate stats (no raw sample values).”

## Video link (45–90 seconds)

Paste your screen recording link here (Zoom cloud / unlisted YouTube / Vimeo, etc.):

- Video: `<PASTE_YOUR_VIDEO_LINK_HERE>`

## What worked well / Remaining limitations

- Worked well: deterministic, repeatable output (JSON + readable summary) with actionable error/warning messages.
- Limitations: no deep schema/business-rule validation (e.g. cross-column constraints). For very large files, the recommended workflow is sampling or exporting a smaller subset first.

