# Tie-out

## Claude's tie-out (December 17, 2026)

`python3 scripts/national/tieout.py` recomputes the national viz's numbers from
`output/national/trades.csv.gz` and `overlaps.csv` and compares them with
`members.csv`, the data inside `dist/congress/index.html`, and the still chart's
CSV. All checks pass.

| Number | Recomputed | Shown |
|---|---|---|
| Members | 551 | 551 |
| Trades in office, Jan 1, 2013 to Dec 15, 2026 | 139,998 | 139,998 |
| Stock trades | 51,373 | 51,373 |
| Flagged trades | 6,841 | 6,841 |
| Members with a flag | 168 | 168 |
| Flagged trades that are not stock | 0 | 0 |
| Members whose trade, stock or flag counts differ | 0 | 0 |
| Still chart: top 15 names, trades and flags | match | match |
| Scan rows without a grade | 0 | 0 |

Found and fixed in the method text: two electronic filings give trade dates
after the end of the data (typos in the year). The build leaves them out of
the counts; `DATASETS.md` now says so.

## Independent tie-out

Pending.
