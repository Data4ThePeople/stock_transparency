# Rep. Joyce Beatty (D-OH-03): disclosed trades, 2012 to 2026

Source: House Clerk financial disclosures, 29 filings from May 2013 to May 2026
(14 annual reports, 11 amendments, 2 periodic transaction reports, 2 extension
requests). Full list: `data/beatty_filings_index.csv`. Trades: `output/beatty_trades.csv`.

## What she reported

13 transactions in 14 years. Two were individual stocks. Ten were real estate.
One was a unit investment trust.

| Date | Type | Asset | Amount |
|---|---|---|---|
| 2013-06-28 | Sale | 1620 E. Broad St., Columbus | $15,001 - $50,000 |
| 2013-12-13 | Sale | 229-241 S. High St., Columbus | $1,000,001 - $5,000,000 |
| 2013-12-30 | Sale | 4226 Edison St., Dayton | $1,001 - $15,000 |
| 2014-01-02 | Purchase | 493 Parkwood Ave., Columbus | $15,001 - $50,000 |
| 2014-01-02 | Purchase | 803 Wager St., Columbus | $15,001 - $50,000 |
| 2014-02-28 | Sale | 229-243 S. High St., Columbus | $1,000,001 - $5,000,000 |
| 2014-09-30 | Purchase | 5628 Naiche Rd., Columbus | $250,001 - $500,000 |
| 2015-12-01 | Sale | 5628 Naiche Rd., Columbus | $100,001 - $250,000 |
| 2016-12-22 | Exchange | 803 Wager St. (donated to Nationwide Children's Hospital) | $1,001 - $15,000 |
| 2019-01-18 | Purchase | Attis Industries stock (ATIS) | $1,001 - $15,000 |
| 2019-05-10 | Purchase | Uber Technologies stock (UBER) | $15,001 - $50,000 |
| 2022-01-07 | Sale | 1421 Taylor Corners Circle, Columbus | $500,001 - $1,000,000 |
| 2026-01-22 | Purchase | FT AI Infrastructure Portfolio, Series 1 (unit trust) | $15,001 - $50,000 |

## Things to note

- **Only two stock trade reports.** The two 2019 stock purchases are the only
  periodic transaction reports she has filed. Both are handwritten paper forms.
- **Uber was bought on its first trading day.** The Uber purchase is dated May
  10, 2019, the day Uber's stock started trading. She marked "No" on the
  question asking whether the shares came from an IPO allocation.
- **The 2019 stocks come and go from the holdings lists.** Attis and Uber
  both appear as holdings on the 2018 annual report (filed May 2019, after the
  purchases). Attis never appears again, and no sale is reported. Uber is
  missing from the 2019 through 2022 reports, then is listed again on the 2023,
  2024 and 2025 reports at $15,001 to $50,000. No Uber sale or second purchase
  is reported in any year. The filings don't explain the gaps.
- **Uber income looks off.** The 2023 to 2025 reports list Uber income as
  dividends of $15,001 to $50,000. Uber has not paid a dividend as far as I
  know. Worth checking against Uber's records before using.
- **Stocks held for years with no trades reported.** Annual reports from 2017
  on list 10 to 15 stock and fund holdings (for example Cardinal Health,
  Facebook/Meta, JPMorgan Chase, Microsoft), mostly at $1,001 to $15,000 each.
  The list changes from year to year, but the only stock trades reported are
  the two in the table. A year-by-year holdings comparison would show which
  changes have no matching trade report.
- **Two High Street sales may be one property.** "229-241 S. High St" (December
  2013) and "229-243 S. High Street" (February 2014) are both listed as sales
  of $1 million to $5 million. The filings don't say whether they are the same
  property.
- **The 2026 purchase was reported only on the annual report.** The AI
  Infrastructure unit trust purchase (January 2026) appears on her calendar-year
  2025 annual report, filed May 2026. No periodic transaction report for it is
  in the Clerk's index. It is labeled "[OT]" (other), and the STOCK Act rules
  on which funds need a periodic report would need checking before drawing
  any conclusion.
- **Real estate owner not always given.** Most real estate entries leave the
  owner column blank. Her late husband, Otto Beatty Jr., ran Beatty Real Estate,
  which is listed as a separate holding.

## Limits

- Amounts are the ranges filers check. Exact dollar values are not disclosed.
- Two scanned stock reports were transcribed by hand
  (`data/manual_scanned_trades.csv`). Everything else was parsed from the
  electronic PDFs and checked against the source text.
- The index covers filings through the Clerk's 2026 file as downloaded on
  December 16, 2026.
