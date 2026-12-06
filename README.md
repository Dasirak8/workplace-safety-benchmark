# Workplace Safety Benchmark

**Operations question:** Which groups of OSHA Form 300A submitters show the highest reported nonfatal case rates, and do those comparisons change after checking the employee-hours denominator?

[Open or download the one-page dashboard](results/dashboard.html) · [Benchmark CSV](results/sector_benchmark.csv) · [Coverage audit](results/audit.json)

## What the submissions show

In the screened 2024 reporting cohort, transportation and warehousing had the highest reported DART rate among the four groups: **4.56 cases per 200,000 employee-hours**. Manufacturing moved from **0.036 to 1.76** after excluding suspect hour totals; **435** manufacturing filings accounted for roughly **98%** of the positive hours reported in that group before screening. That sensitivity is a reason to validate the exposure denominator before using the ranking, not evidence of a change in safety.

| Group of reporting establishments | Screened filings | DART before screening | Screened DART | Screened nonfatal rate |
| --- | ---: | ---: | ---: | ---: |
| Transportation and warehousing | 42,019 | 2.92 | 4.56 | 5.54 |
| Manufacturing | 61,433 | 0.036 | 1.76 | 2.70 |
| Construction | 38,827 | 0.52 | 1.07 | 1.73 |
| Mining, quarrying, oil and gas | 821 | 0.39 | 0.42 | 0.74 |

## Method and limitations

- **Grain and coverage:** One Form 300A summary per establishment ID in the locked calendar-year 2024 file, with submissions through December 31, 2025. The analysis groups NAICS prefixes 21, 23, 31–33, and 48–49. It starts with 398,620 submissions, of which 254,210 are outside the selected groups, 330 have zero hours, 980 positive-hours filings fail the hours screen, and 143,100 pass. No filings failed the numeric or NAICS format checks in the selected groups. Only aggregate outputs are included.
- **Incidence rates:** 200,000 × sum of cases ÷ sum of hours. DART adds days-away cases and restriction/transfer cases (columns H + I). The nonfatal total adds other recordable cases (column J); deaths are not included. The calculation uses pooled counts and hours, not an average of establishment rates.[1][3]
- **Denominator screen:** Positive-hours filings were flagged if reported average employment was zero, or if annual hours were at least 8,784 × reported average employment (all calendar hours in leap year 2024). This is a transparent plausibility screen, not an OSHA validation rule or a correction. Reported headcount can also be wrong, other bad records may remain, and removing filings can bias the rates. The `raw_` columns retain the positive-hours baseline; zero-hour filings are excluded from both versions and separately audited.
- **Interpretation:** These are descriptions of reporting cohorts, not representative industry incidence rates, company safety scores, or causal estimates. OSHA notes coverage varies by establishment size and industry; for representative industry estimates, use the BLS Survey of Occupational Injuries and Illnesses.[1][4]
- **Source provenance:** OSHA publishes the historical download.[1] The publisher endpoint returned HTTP 403 during the build. The lock records the exact archive member, byte size and SHA-256 of OSHA's ZIP as captured by the Internet Archive on April 10, 2026.[5] The builder tries the official URL and then that fixed capture, accepting only matching bytes. This does not claim a byte-for-byte comparison against a fresh official download.

## Reproduce

Requires Python 3.11+ (standard library only). From the repository root:

```sh
python -m unittest -v
python benchmark.py
python benchmark.py --cache .cache/fresh --out .cache/replay
```

The first build downloads the pinned ZIP on a cache miss. For an offline build, place the matching ZIP at `<cache>/osha2024.zip`. `benchmark.py` validates the source, streams the selected fields into an in-memory SQLite table, runs `benchmark.sql`, and writes the CSV, JSON audit, and standalone HTML dashboard. Use `results/dashboard.html` directly in a browser to view it. The source archive is ignored by Git.

## Sources

[1] https://www.osha.gov/itadata
[3] https://www.osha.gov/sites/default/files/summary_data_dictionary.pdf
[4] https://www.osha.gov/sites/default/files/ITA_data_users_guide.pdf
[5] https://web.archive.org/web/20260410220919id_/https://www.osha.gov/sites/default/files/ITA_300A_Summary_Data_2024_through_12-31-2025.zip
