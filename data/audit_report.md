# CSV/TSV Data Quality Audit Summary

## Overview

- Input: `/Users/aoife/Desktop/gen AI hw5/data/sample.csv`
- Encoding: `utf-8`
- Delimiter: `','`
- Rows: **5**; Columns: **6**
- Duplicate rows: **1** (rate 20.00%)

## Highest missingness columns (Top 5)

- `age`: missing 2/5 (40.00%)
- `name`: missing 1/5 (20.00%)
- `spend`: missing 1/5 (20.00%)
- `id`: missing 0/5 (0.00%)
- `signup_date`: missing 0/5 (0.00%)

## Suspicious columns (mixed types / parse failures / etc.)

- `spend`: Mostly-integer column but contains decimals/scientific-notation values

## Column type inference (all columns)

| Column | Inferred type | Null rate | Unique (non-null) |
| --- | --- | ---: | ---: |
| `id` | `int` | 0.00% | 4 |
| `name` | `string` | 20.00% | 3 |
| `age` | `string` | 40.00% | 3 |
| `signup_date` | `datetime` | 0.00% | 4 |
| `is_active` | `bool` | 0.00% | 4 |
| `spend` | `float` | 20.00% | 3 |
