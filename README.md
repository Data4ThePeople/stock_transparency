# stock_transparency

Trades disclosed by members of Congress, pulled from the House Clerk's
financial disclosure filings. Covers the 15 current members of Ohio's U.S.
House delegation, with a deeper look at Rep. Joyce Beatty (OH-03).

Interactive viz: https://data4thepeople.github.io/stock_transparency/dist/index.html

## What's here

- `scripts/build_delegation.py`: builds the Ohio House delegation files. It
  parses electronic periodic transaction reports and Schedule B of electronic
  annual reports, adds hand-typed trades from scanned forms in `data/manual/`,
  keeps each trade once across filings, and writes:
  - `output/ohio_house_trades.csv`: one row per trade, with source link.
  - `output/ohio_house_summary.csv` and `output/ohio_house_summary.md`: counts
    per member.
  - `data/ohio_house_filings_index.csv`: every filing found, and whether it
    has a text layer.

- `scripts/build_trades.py`: downloads the Clerk's yearly filing indexes and a
  member's filings, parses the transactions schedule of each electronic annual
  report, adds hand-transcribed trades from scanned forms, and writes the CSV.
- `data/manual_scanned_trades.csv`: trades from scanned paper forms, typed in
  by hand with links to the source PDFs.
- `data/<name>_filings_index.csv`: every filing found for the member.
- `data/raw/`, `data/ptr_pdfs/`, `data/text/`: downloaded indexes, PDFs and
  extracted text.
- `output/<name>_trades.csv`: one row per trade, with amount range, dates and
  source link.
- `output/<name>_summary.md`: plain-language summary.

- `scripts/fetch_committees.py`: committee and subcommittee seats for each
  member, once a quarter since 2013 (`data/committees/ohio_house_assignments.csv`).
- `scripts/fetch_sectors.py`: the SEC industry code for each traded company
  (`data/sectors/stock_sic.csv`).
- `scripts/flag_overlaps.py`: flags trades in an industry overseen by a
  committee or subcommittee the member sat on at the time
  (`output/ohio_house_overlaps.csv`). The rules it uses are written out in
  `data/committees/committee_sector_rules.csv` and `data/sectors/sector_rules.csv`.
- `scripts/build_viz.py` and `scripts/viz/template.html`: the interactive viz,
  `dist/index.html`. `scripts/build_still.py` makes its still picture,
  `dist/ohio-house-trades.png`.

## Data source

- House Clerk financial disclosures, https://disclosures-clerk.house.gov
  (yearly index files and filing PDFs).
- Committee rosters: the unitedstates/congress-legislators project
  (https://github.com/unitedstates/congress-legislators), read from its git
  history once a quarter.
- Company industries: SEC EDGAR company tickers, company names and
  submissions (SIC codes).

## Rebuild

```bash
python3 scripts/build_delegation.py              # Ohio House delegation
python3 scripts/fetch_committees.py              # committee seats
python3 scripts/fetch_sectors.py                 # company industries (SEC)
python3 scripts/flag_overlaps.py                 # committee overlaps
python3 scripts/build_viz.py && python3 scripts/build_still.py
python3 scripts/build_trades.py --last Beatty --first Joyce   # one member
```

Needs `pdfplumber`. Scanned filings have no text layer; their trades must be
added to `data/manual_scanned_trades.csv` by hand.

## Method notes

- Trades are reported in dollar ranges, not exact amounts.
- A trade repeated in an amendment is kept once, with the first filing as the
  source and later filings listed in `also_reported_in`.
- Newer report PDFs store some letters as null bytes; the script strips them
  before parsing.
- A committee overlap flag means a trade is in an industry that one of the
  member's committees or subcommittees oversees, using the roster in effect on
  the trade date. It is not a finding that the member broke a rule or traded
  on information the public did not have. Only stocks, and funds whose names
  name one industry, can be flagged.
