# stock_transparency

Trades disclosed by members of Congress, pulled from the House Clerk's
financial disclosure filings. First member: Rep. Joyce Beatty (OH-03).

## What's here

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

## Data source

House Clerk financial disclosures, https://disclosures-clerk.house.gov
(yearly index files and filing PDFs).

## Rebuild

```bash
python3 scripts/build_trades.py --last Beatty --first Joyce
```

Needs `pdfplumber`. Scanned filings have no text layer; their trades must be
added to `data/manual_scanned_trades.csv` by hand.

## Method notes

- Trades are reported in dollar ranges, not exact amounts.
- A trade repeated in an amendment is kept once, with the first filing as the
  source and later filings listed in `also_reported_in`.
- Newer report PDFs store some letters as null bytes; the script strips them
  before parsing.
