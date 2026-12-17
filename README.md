# stock_transparency

Trades disclosed by members of Congress, pulled from House and Senate
financial disclosure filings, with each member's committee seats and a flag
for trades in industries their committees oversee. Covers every senator and
representative from the 50 states who served in the 119th Congress, with a
closer look at Ohio's delegation and Rep. Joyce Beatty (OH-03).

Interactive viz, all of Congress: https://data4thepeople.github.io/stock_transparency/dist/congress/index.html

Interactive viz, Ohio House delegation: https://data4thepeople.github.io/stock_transparency/dist/index.html

## All of Congress (`scripts/national/`)

Run in this order:

- `roster.py`: every member of the 119th Congress from the 50 states, from
  congress-legislators, matched to their House Clerk filings by state and
  name (`data/national/members.csv`, `data/national/house_filings.csv`).
- `house_fetch.py`: downloads and parses each House filing, with the same
  parser as the Ohio build. PDFs and parsed results are cached and not kept in
  git; every trade links to its PDF on the Clerk's site.
- `senate_fetch.py`: searches the Senate's Electronic Financial Disclosure
  site for each senator and reads the transaction tables of electronic
  periodic transaction reports and annual reports. The site asks each visitor
  to agree to its terms of use (no commercial use other than news media, no
  credit ratings, no soliciting money); this project is news media
  publishing to the public.
- `committees.py`: each member's House and Senate committee seats, once a
  quarter since 2013 (`data/national/assignments.csv`).
- `build.py`: keeps each trade once across filings and writes
  `output/national/trades.csv.gz`, `members.csv` (counts per member) and
  `filings.csv`.
- `../fetch_sectors.py output/national/trades.csv.gz data/sectors/stock_sic_national.csv`:
  SEC industry codes for every traded company.
- `flags.py`: committee overlap flags (`output/national/overlaps.csv`).
- `build_viz.py` and `build_still.py`: `dist/congress/index.html` and its still
  picture `dist/congress/congress-trades.png`.

## Ohio House delegation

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
- Senate financial disclosures, https://efdsearch.senate.gov (Senate Office
  of Public Records).
- Committee rosters: the unitedstates/congress-legislators project
  (https://github.com/unitedstates/congress-legislators), read from its git
  history once a quarter.
- Company industries: SEC EDGAR company tickers, company names and
  submissions (SIC codes).

## Rebuild

```bash
for s in roster house_fetch senate_fetch committees build; do python3 scripts/national/$s.py; done
python3 scripts/fetch_sectors.py output/national/trades.csv.gz data/sectors/stock_sic_national.csv
python3 scripts/national/flags.py && python3 scripts/national/build_viz.py && python3 scripts/national/build_still.py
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
- In the national build, a quarterly roster snapshot is used for a member only
  if it lists at least 70% of the most seats that member has in any snapshot
  of the same Congress, because some snapshots leave out subcommittee seats.
- Scanned paper filings have no text layer and are not read in the national
  build, except Ohio's House members' scans, which were typed in by hand. Each
  member's count of unread scanned filings is in `output/national/members.csv`.
- Bank-issued structured notes (autocallable or market-linked notes) are
  counted as "Other," not as stock in the issuing bank.
