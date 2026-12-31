# stock_transparency

Trades disclosed by members of Congress, pulled from House and Senate
financial disclosure filings, with each member's committee seats and a flag
for trades in companies and industries their committees oversee. A company
view shows the price of any stock or ETF members traded, with every member
trade in it and unusual moves in the price (and, for Nvidia, Exxon Mobil and
the energy fund XLE, outside events). Covers every senator and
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
- `../company/universe.py`, `../company/fetch_prices.py`,
  `../company/fetch_8k.py` and `../company/build_company.py`: the company
  view. `universe.py` lists every stock and ETF members traded
  (`data/company/universe.csv`); the page shows the 3,199 with prices, each
  with its daily price, member trades, unusual moves in the price and the
  member trades before them (`dist/congress/company/<TICKER>.json`,
  `output/company/moves.csv`). Nvidia, Exxon Mobil and the energy fund XLE
  (`data/company/companies.csv`) also have outside events
  (`data/company/events/`), and the 100 largest companies their 8-K
  filings, with earnings releases as their own layer. Only the price files
  for those three and SPY are kept in the repo; `fetch_prices.py` downloads
  the rest.
- `../company/before_moves.py`: for every ticker, member trading in the 30
  days before unusual moves compared with what chance would give
  (`output/company/before_moves_by_ticker.csv`, `before_moves_top.csv`). Not
  on the page.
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
- `data/manual_scanned_trades.csv`: trades from scanned paper forms,
  transcribed from the page images by an AI model, with links to the source
  PDFs.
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
- `data/committees/company_rules.csv`: for the 100 largest US companies by
  market value, the committees that oversee each one, researched one company
  at a time, with links to the sources (`company_list.csv` lists the
  companies; `company_rejected.csv` lists committees considered and not
  matched, with the reason). These replace the industry rule for those
  companies.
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
- Committees for the 100 largest companies: House Rule X, Senate Rule XXV,
  committee and appropriations subcommittee jurisdiction statements, hearings
  and reports (govinfo.gov, congress.gov, committee websites), FTC and CPSC
  actions, CMS's Medicare drug price negotiation lists, and each company's
  10-K. The company list is companiesmarketcap.com, read December 18, 2026.

## Daily update

`scripts/daily.sh` runs every morning (launchd job
`org.data4thepeople.stock-transparency-daily`). It fetches new filings and
prices, reads new scanned filings (`scripts/national/scan_new.py`), rebuilds
the page and pushes only when `scripts/national/tieout.py` passes. The log is
in `logs/daily.log`, which is not kept in git.

## Rebuild

```bash
for s in roster house_fetch senate_fetch committees build; do python3 scripts/national/$s.py; done
python3 scripts/fetch_sectors.py output/national/trades.csv.gz data/sectors/stock_sic_national.csv
python3 scripts/company/universe.py && python3 scripts/company/fetch_prices.py
python3 scripts/company/fetch_8k.py
python3 scripts/national/flags.py && python3 scripts/company/build_company.py
python3 scripts/company/before_moves.py
python3 scripts/national/build_viz.py && python3 scripts/national/build_still.py
python3 scripts/build_delegation.py              # Ohio House delegation
python3 scripts/fetch_committees.py              # committee seats
python3 scripts/fetch_sectors.py                 # company industries (SEC)
python3 scripts/flag_overlaps.py                 # committee overlaps
python3 scripts/build_viz.py && python3 scripts/build_still.py
python3 scripts/build_trades.py --last Beatty --first Joyce   # one member
```

To read the scanned filings again (slow; the results are already in
`data/national/scanned/` and `data/national/senate_scanned/`), run these before
`build.py`:

```bash
python3 scripts/national/scan_read.py batch data/national/scan_list.csv data/national/scanned 5
python3 scripts/national/scan_read.py repair data/national/scan_list.csv data/national/scanned 5
python3 scripts/national/senate_paper.py
python3 scripts/national/scan_read.py batch data/national/senate_paper_list.csv data/national/senate_scanned 5
```

Needs `pdfplumber`; the scan reader also needs `rapidocr_onnxruntime`,
`opencv-python`, `pypdfium2` and `rapidfuzz`.

## Method notes

- Trades are reported in dollar ranges, not exact amounts.
- A trade repeated in an amendment is kept once, with the first filing as the
  source and later filings listed in `also_reported_in`.
- Newer report PDFs store some letters as null bytes; the script strips them
  before parsing.
- A committee overlap flag means a trade is in a company or industry that
  one of the member's committees or subcommittees oversees, using the roster
  in effect on the trade date. For the 100 largest companies, a committee
  oversees a company when its written rules cover one of the company's main
  businesses or main regulator, or when it held a hearing, investigation or
  report on the company (counted from that Congress on). Each flag in the viz
  links to the sources behind it, and weaker matches are labeled. It is not a finding that the member broke a rule or traded
  on information the public did not have. Only single-company stocks can be
  flagged. Funds, even ones that invest in one industry, are not, because a
  fund holds many companies.
- In the national build, a quarterly roster snapshot is used for a member only
  if it lists at least 70% of the most seats that member has in any snapshot
  of the same Congress, because some snapshots leave out subcommittee seats.
  Before a new Congress's first complete snapshot, only seats the member
  already held (in the previous Congress, or in a partial snapshot dated on or
  before the trade) count.
- Scanned paper filings have no text layer. `scripts/national/scan_read.py`
  reads them by computer (OCR): it finds the form's grid, reads the text
  columns, and finds the X in the trade-type and amount columns. Names are
  matched against SEC company names where close. Scanned Senate filings it
  could not read, and Ohio's House members' scans, were transcribed from the
  page images by an AI model (`data/national/senate_transcribed.csv`,
  `data/manual_scanned_trades.csv`).
- Each trade from a scan has a confidence grade in `scan_grade`. A: a House
  form line with OCR confidence of 0.9 or more and an owner code read in the
  owner box. B: OCR confidence from 0.8 to 0.9, an owner box read as blank or
  unreadable, a Senate scan line, or an AI transcription. C: OCR confidence under 0.8, or stray ink in
  one other amount cell. Lines below C are left out: no readable asset name,
  a missing or doubled X, stray ink in two or more other amount cells, an impossible
  date or one more than a year before the filing, two lines read as one, the
  form's printed example line, or a House page read by its column
  headings (8 of 14 such lines checked had an error, mostly dates). A hand
  check of 449 computer-read lines on 40 random pages found an error in about
  3% of A lines, mostly in the asset name. Each member's counts of lines left
  out (`scanned_rows_skipped`) and of scanned filings not read are in
  `output/national/members.csv`.
- A line with no asset code that names one company (a broker's "CMN" label,
  or "Inc.," "Corp.," "plc," "ADR" or a share class, with no fund, bond or
  partnership words) is counted as stock. ETFs filed as stock are counted as
  funds, and options as Other. When a later filing repeats a trade (same
  member, ticker, date, type and amount), it is kept once. Asset codes, owner codes and
  tickers are read without regard to case, because some PDFs garble the case.
- Bank-issued structured notes (autocallable or market-linked notes) are
  counted as "Other," not as stock in the issuing bank.
