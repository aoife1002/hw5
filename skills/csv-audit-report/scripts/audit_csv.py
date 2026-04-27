#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


NULL_TOKENS_DEFAULT = {"", "na", "n/a", "null", "none", "nan", "-", "--"}


def _is_nan_str(s: str) -> bool:
    try:
        return math.isnan(float(s))
    except Exception:
        return False


def normalize_null(s: str, null_tokens: set[str]) -> Optional[str]:
    if s is None:
        return None
    v = s.strip()
    if v == "":
        return None
    if v.lower() in null_tokens:
        return None
    if _is_nan_str(v):
        return None
    return v


def guess_dialect(path: str, encoding: str) -> Tuple[Optional[csv.Dialect], Optional[str]]:
    try:
        with open(path, "r", encoding=encoding, newline="") as f:
            sample = f.read(64_000)
        sniffer = csv.Sniffer()
        dialect = sniffer.sniff(sample, delimiters=[",", "\t", ";", "|"])
        return dialect, None
    except Exception as e:
        return None, f"Could not auto-detect delimiter/CSV dialect: {e}"


def try_open(path: str, encoding: str) -> Tuple[Optional[Iterable[str]], Optional[str], str]:
    # utf-8-sig 能处理 BOM
    tried: List[str] = []
    for enc in [encoding, "utf-8-sig"] if encoding != "utf-8-sig" else [encoding]:
        tried.append(enc)
        try:
            f = open(path, "r", encoding=enc, newline="")
            return f, None, enc
        except Exception:
            continue
    return None, f"Unable to read file (encodings tried: {', '.join(tried)}). Check path/permissions/encoding.", encoding


_BOOL_TRUE = {"true", "t", "yes", "y", "1"}
_BOOL_FALSE = {"false", "f", "no", "n", "0"}


def parse_bool(s: str) -> Optional[bool]:
    v = s.strip().lower()
    if v in _BOOL_TRUE:
        return True
    if v in _BOOL_FALSE:
        return False
    return None


_DATE_PATTERNS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
]


def parse_datetime(s: str) -> Optional[str]:
    v = s.strip()
    for p in _DATE_PATTERNS:
        try:
            dt.datetime.strptime(v, p)
            return p
        except Exception:
            pass
    # 处理常见的 Z 结尾
    if v.endswith("Z"):
        vv = v[:-1]
        for p in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"]:
            try:
                dt.datetime.strptime(vv, p)
                return p + "Z"
            except Exception:
                pass
    return None


def is_int(s: str) -> bool:
    return re.fullmatch(r"[+-]?\d+", s.strip()) is not None


def is_float(s: str) -> bool:
    v = s.strip()
    if re.fullmatch(r"[+-]?(\d+\.\d*|\d*\.\d+|\d+)([eE][+-]?\d+)?", v) is None:
        return False
    try:
        float(v)
        return True
    except Exception:
        return False


@dataclass
class ColStats:
    name: str
    total: int = 0
    nulls: int = 0
    non_nulls: int = 0
    unique_non_nulls: int = 0
    top_values: List[Tuple[str, int]] = None  # type: ignore[assignment]
    inferred_type: str = "string"
    inferred_type_detail: Dict[str, Any] = None  # type: ignore[assignment]
    suspicious: List[str] = None  # type: ignore[assignment]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "total": self.total,
            "nulls": self.nulls,
            "null_rate": (self.nulls / self.total) if self.total else 0.0,
            "unique_non_nulls": self.unique_non_nulls,
            "top_values": self.top_values or [],
            "inferred_type": self.inferred_type,
            "inferred_type_detail": self.inferred_type_detail or {},
            "suspicious": self.suspicious or [],
        }


def infer_column_type(values: Sequence[str]) -> Tuple[str, Dict[str, Any], List[str]]:
    # values: non-null, already stripped
    suspicious: List[str] = []
    if not values:
        return "empty", {"reason": "no non-null values"}, suspicious

    n = len(values)
    int_ok = 0
    float_ok = 0
    bool_ok = 0
    dt_patterns: Counter[str] = Counter()

    for v in values:
        if is_int(v):
            int_ok += 1
        if is_float(v):
            float_ok += 1
        if parse_bool(v) is not None:
            bool_ok += 1
        p = parse_datetime(v)
        if p is not None:
            dt_patterns[p] += 1

    # Prefer the "strongest" type: datetime > bool > int > float > string (with coverage thresholds)
    cover = {
        "int": int_ok / n,
        "float": float_ok / n,
        "bool": bool_ok / n,
        "datetime": (sum(dt_patterns.values()) / n) if dt_patterns else 0.0,
    }

    best_dt = dt_patterns.most_common(1)[0][0] if dt_patterns else None

    # datetime: require >= 0.9 coverage and a dominant pattern
    if cover["datetime"] >= 0.9 and best_dt is not None:
        detail = {
            "coverage": cover["datetime"],
            "pattern": best_dt,
            "pattern_counts": dt_patterns.most_common(3),
        }
        if len(dt_patterns) > 2:
            suspicious.append("Inconsistent datetime formats (multiple patterns detected)")
        return "datetime", detail, suspicious

    # bool: require >= 0.95 coverage
    if cover["bool"] >= 0.95:
        return "bool", {"coverage": cover["bool"]}, suspicious

    # int: require >= 0.95 coverage
    if cover["int"] >= 0.95:
        return "int", {"coverage": cover["int"]}, suspicious

    # float: require >= 0.95 coverage
    if cover["float"] >= 0.95:
        # If float is high but int is also substantial, it might be intended as int
        if cover["int"] >= 0.6:
            suspicious.append("Mostly-integer column but contains decimals/scientific-notation values")
        return "float", {"coverage": cover["float"]}, suspicious

    # Default to string; if it looks mostly numeric/datetime, flag potential parsing issues
    if cover["float"] >= 0.7:
        suspicious.append("Mostly-numeric column but contains many non-numeric strings")
        return "string", {"numeric_like_coverage": cover["float"]}, suspicious
    if cover["datetime"] >= 0.7:
        suspicious.append("Mostly-datetime column but contains many unparsable values")
        return "string", {"datetime_like_coverage": cover["datetime"]}, suspicious

    return "string", {"reason": "mixed/mostly non-numeric"}, suspicious


def compute_audit(
    path: str,
    delimiter: Optional[str],
    encoding: str,
    null_tokens: set[str],
    sample_rows: int,
    max_top_values: int,
) -> Dict[str, Any]:
    f, err, used_encoding = try_open(path, encoding)
    if err is not None or f is None:
        return {
            "ok": False,
            "error": err,
            "input": {"path": path, "encoding": encoding},
        }

    with f:
        dialect = None
        dialect_warning = None
        inferred_delim = None
        if delimiter is None:
            dialect, dialect_warning = guess_dialect(path, used_encoding)
            if dialect is not None:
                inferred_delim = dialect.delimiter

        used_delim = delimiter or inferred_delim or ","

        reader = csv.reader(f, delimiter=used_delim)
        try:
            header = next(reader)
        except StopIteration:
            return {
                "ok": True,
                "input": {"path": path, "encoding": used_encoding, "delimiter": used_delim},
                "summary": {"rows": 0, "columns": 0},
                "warnings": ["Empty file (no rows)"],
                "columns": [],
            }

        col_names = [h.strip() for h in header]
        if any(n == "" for n in col_names):
            # Fill empty column names with placeholders to keep schema stable
            fixed = []
            empty_i = 1
            for n in col_names:
                if n == "":
                    fixed.append(f"_unnamed_{empty_i}")
                    empty_i += 1
                else:
                    fixed.append(n)
            col_names = fixed

        k = len(col_names)
        counters: List[Counter[str]] = [Counter() for _ in range(k)]
        uniques: List[set[str]] = [set() for _ in range(k)]
        non_null_samples: List[List[str]] = [[] for _ in range(k)]
        nulls = [0] * k

        row_count = 0
        dup_counter: Counter[Tuple[str, ...]] = Counter()
        malformed_rows = 0

        for row in reader:
            if not row:
                continue
            row_count += 1
            if len(row) != k:
                malformed_rows += 1
                # Try to truncate/pad and continue (often quoting/delimiter issues)
                if len(row) < k:
                    row = row + [""] * (k - len(row))
                else:
                    row = row[:k]

            norm_row: List[str] = []
            for i, cell in enumerate(row):
                v = normalize_null(cell, null_tokens)
                if v is None:
                    nulls[i] += 1
                    norm_row.append("")
                else:
                    vv = v.strip()
                    norm_row.append(vv)
                    counters[i][vv] += 1
                    uniques[i].add(vv)
                    if len(non_null_samples[i]) < sample_rows:
                        non_null_samples[i].append(vv)

            dup_counter[tuple(norm_row)] += 1

        dup_rows = sum(c - 1 for c in dup_counter.values() if c > 1)
        unique_rows = len(dup_counter)

        cols: List[ColStats] = []
        for i, name in enumerate(col_names):
            total = row_count
            non_null = total - nulls[i]
            inferred_type, detail, suspicious = infer_column_type(non_null_samples[i])
            top_vals = counters[i].most_common(max_top_values)
            cs = ColStats(
                name=name,
                total=total,
                nulls=nulls[i],
                non_nulls=non_null,
                unique_non_nulls=len(uniques[i]),
                top_values=top_vals,
                inferred_type=inferred_type,
                inferred_type_detail=detail,
                suspicious=suspicious,
            )
            cols.append(cs)

        warnings: List[str] = []
        if dialect_warning:
            warnings.append(dialect_warning)
        if malformed_rows:
            warnings.append(
                f"Detected {malformed_rows} rows with an unexpected number of columns; padded/truncated to continue (possible quoting/delimiter issues)."
            )

        missing_sorted = sorted(cols, key=lambda c: (c.nulls / c.total) if c.total else 0.0, reverse=True)
        top_missing = [
            {"name": c.name, "null_rate": (c.nulls / c.total) if c.total else 0.0, "nulls": c.nulls, "total": c.total}
            for c in missing_sorted[: min(5, len(missing_sorted))]
            if c.total
        ]

        suspicious_cols = [
            {"name": c.name, "issues": c.suspicious}
            for c in cols
            if c.suspicious
        ]

        return {
            "ok": True,
            "input": {
                "path": os.path.abspath(path),
                "encoding": used_encoding,
                "delimiter": used_delim,
            },
            "summary": {
                "rows": row_count,
                "columns": k,
                "unique_rows": unique_rows,
                "duplicate_rows": dup_rows,
                "duplicate_row_rate": (dup_rows / row_count) if row_count else 0.0,
            },
            "highlights": {
                "top_missing_columns": top_missing,
                "suspicious_columns": suspicious_cols[:10],
            },
            "warnings": warnings,
            "columns": [c.as_dict() for c in cols],
        }


def to_markdown(report: Dict[str, Any]) -> str:
    if not report.get("ok"):
        return f"# CSV/TSV Data Quality Audit\n\n**Failed**: {report.get('error','Unknown error')}\n"

    inp = report.get("input", {})
    s = report.get("summary", {})
    warnings = report.get("warnings", [])
    highlights = report.get("highlights", {})

    lines: List[str] = []
    lines.append("# CSV/TSV Data Quality Audit Summary")
    lines.append("")
    lines.append("## Overview")
    lines.append("")
    lines.append(f"- Input: `{inp.get('path','')}`")
    lines.append(f"- Encoding: `{inp.get('encoding','')}`")
    lines.append(f"- Delimiter: `{repr(inp.get('delimiter',''))}`")
    lines.append(f"- Rows: **{s.get('rows', 0)}**; Columns: **{s.get('columns', 0)}**")
    lines.append(f"- Duplicate rows: **{s.get('duplicate_rows', 0)}** (rate {s.get('duplicate_row_rate', 0.0):.2%})")
    lines.append("")

    if warnings:
        lines.append("## Warnings")
        lines.append("")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("## Highest missingness columns (Top 5)")
    lines.append("")
    top_missing = highlights.get("top_missing_columns", []) or []
    if not top_missing:
        lines.append("- (none)")
    else:
        for c in top_missing:
            lines.append(f"- `{c['name']}`: missing {c['nulls']}/{c['total']} ({c['null_rate']:.2%})")
    lines.append("")

    lines.append("## Suspicious columns (mixed types / parse failures / etc.)")
    lines.append("")
    suspicious = highlights.get("suspicious_columns", []) or []
    if not suspicious:
        lines.append("- (none)")
    else:
        for c in suspicious[:10]:
            issues = "; ".join(c.get("issues", []))
            lines.append(f"- `{c['name']}`: {issues}")
    lines.append("")

    lines.append("## Column type inference (all columns)")
    lines.append("")
    lines.append("| Column | Inferred type | Null rate | Unique (non-null) |")
    lines.append("| --- | --- | ---: | ---: |")
    for c in report.get("columns", []):
        lines.append(
            f"| `{c['name']}` | `{c['inferred_type']}` | {c['null_rate']:.2%} | {c['unique_non_nulls']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="CSV/TSV data quality audit: missingness, duplicates, type inference, and anomaly signals. Outputs a JSON report and optional Markdown summary."
    )
    p.add_argument("--input", required=True, help="Input CSV/TSV file path")
    p.add_argument("--out", default="audit_report.json", help="Output JSON report path (default: audit_report.json)")
    p.add_argument("--md-out", default=None, help="Optional: output Markdown summary path")
    p.add_argument("--delimiter", default=None, help="Optional: delimiter (e.g. ',' or '\\t'). If omitted, auto-detect.")
    p.add_argument("--encoding", default="utf-8", help="Input encoding (default: utf-8; also tries utf-8-sig)")
    p.add_argument(
        "--null-tokens",
        default=None,
        help="Optional: additional null tokens (comma-separated), e.g. 'NA,null,-'. Defaults include '', NA, N/A, null, none, nan, -, --",
    )
    p.add_argument("--sample-rows", type=int, default=2000, help="Per-column non-null sample size for type inference (default: 2000)")
    p.add_argument("--top-values", type=int, default=5, help="Top value count per column (default: 5)")
    args = p.parse_args(argv)

    null_tokens = set(t.strip().lower() for t in (args.null_tokens.split(",") if args.null_tokens else []))
    null_tokens = (NULL_TOKENS_DEFAULT | null_tokens)

    delim = args.delimiter
    if delim == "\\t":
        delim = "\t"
    if delim is not None and len(delim) != 1:
        print("ERROR: --delimiter must be a single character, e.g. ',' or '\\t'.", file=sys.stderr)
        return 2

    report = compute_audit(
        path=args.input,
        delimiter=delim,
        encoding=args.encoding,
        null_tokens=null_tokens,
        sample_rows=max(1, args.sample_rows),
        max_top_values=max(0, args.top_values),
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    if args.md_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.md_out)) or ".", exist_ok=True)
        with open(args.md_out, "w", encoding="utf-8") as f:
            f.write(to_markdown(report))

    if report.get("ok"):
        s = report.get("summary", {})
        print(
            f"OK: rows={s.get('rows', 0)} cols={s.get('columns', 0)} dup_rows={s.get('duplicate_rows', 0)} -> {args.out}",
            file=sys.stdout,
        )
        if args.md_out:
            print(f"MD: {args.md_out}", file=sys.stdout)
        return 0
    print(f"FAILED: {report.get('error', 'unknown error')}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

