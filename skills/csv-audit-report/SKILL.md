---
name: csv-audit-report
description: Deterministic CSV/TSV data quality audit (missingness, duplicates, type inference, anomaly signals) with a script-generated JSON report and readable summary.
---

## When to use this skill

Use this skill when the user needs a quick, repeatable quality check of a **structured tabular file (CSV/TSV)**, for example:

- per-column missingness rate (including empty strings, NA/null tokens, etc.)
- duplicate row detection (exact duplicates)
- coarse column type inference (int/float/bool/datetime/string)
- a shareable audit report (JSON/Markdown)

## When NOT to use

- The user cannot provide a file path or any sample rows (nothing to audit)
- They need complex business-rule validation (cross-column constraints, referential integrity, etc.) — this skill is only a general quality audit
- The file is extremely large (>1GB) and cannot be sampled or trimmed — recommend exporting a smaller subset first

## Required inputs

Prefer one of the following:

1) **A local file path** (best): e.g. `data/customers.csv` or `data/events.tsv`
2) A small pasted sample (at least header + ~20 rows) for a preliminary sample-level audit

Optional inputs (improve accuracy):

- delimiter: `,` or `\\t`
- encoding: `utf-8` / `utf-8-sig`
- null tokens: e.g. `NA`, `N/A`, `null`, `-`

## Workflow (you MUST run the script)

1) Confirm the user provided a file path, or a pasted sample.
2) If it’s a file path:
   - Generate a JSON report (required):
     - `python3 skills/csv-audit-report/scripts/audit_csv.py --input <PATH> --out audit_report.json`
   - If a readable summary is desired, also generate Markdown (optional):
     - `python3 skills/csv-audit-report/scripts/audit_csv.py --input <PATH> --out audit_report.json --md-out audit_report.md`
3) If the user only provided sample text:
   - Ask them to save it as a temporary file (or create `sample.csv` in the workspace), then run the script.
   - Clearly label results as “sample-based” and not necessarily representative of the full dataset.
4) Read the JSON output and respond with:
   - Overview (rows/cols, delimiter/encoding if known)
   - Top issues (highest-missingness columns, duplicate rate, most suspicious columns)
   - Next-step cleaning suggestions (dedupe, normalize null tokens, fix datetime formats, etc.)

## Output format (to the user)

Your final response should include:

- **Short summary** (5–10 lines; highest-signal risks)
- **Key stats** (Top 5 missingness, duplicates, type inference)
- **Artifact paths** (e.g. `audit_report.json`, and `audit_report.md` if generated)

## Safety & privacy

- If the table may contain PII (names, emails, phone numbers, addresses, etc.), default to **not echoing raw sample values**; only output aggregates and column names.
- If showing sample values is necessary, ask for permission and redact/truncate appropriately.

