# Ohio's U.S. House delegation: disclosed trades, 2013 to 2026

Source: House Clerk financial disclosures, https://disclosures-clerk.house.gov.
384 filings by the 15 current members, downloaded December 16, 2026. Of those,
49 are scanned paper forms; the 24 that could hold trades from 2013 on were
read by hand. Per-member table: `output/ohio_house_summary.csv`. Every trade,
with a link to its source filing: `output/ohio_house_trades.csv`.

Trades are counted from the later of January 2013 (when Joyce Beatty took
office) or the day the member was sworn in, through December 16, 2026.

## Trades reported while in office

| Member | Counted from | Periodic trade reports | Trades | Trades per year | Stock trades | Stock trades only on an annual report | Trades on a periodic report more than 45 days after the trade |
|---|---|---|---|---|---|---|---|
| David Taylor (R, OH-02) | Jan 2025 | 32 | 375 | 194.0 | 326 | 61 | 12 |
| Greg Landsman (D, OH-01) | Jan 2023 | 9 | 308 | 78.3 | 168 | 0 | 24 |
| Max Miller (R, OH-07) | Jan 2023 | 41 | 184 | 46.8 | 1 | 1 | 0 |
| Mike Turner (R, OH-10) | Jan 2013 | 4 | 563 | 40.4 | 6 | 6 | 0 |
| Mike Carey (R, OH-15) | Nov 2021 | 0 | 189 | 37.1 | 0 | 0 | 0 |
| Dave Joyce (R, OH-14) | Jan 2013 | 20 | 476 | 34.2 | 240 | 104 | 208 |
| Michael Rulli (R, OH-06) | Jun 2024 | 6 | 46 | 18.7 | 46 | 0 | 22 |
| Marcy Kaptur (D, OH-09) | Jan 2013 | 1 | 79 | 5.7 | 1 | 0 | 0 |
| Emilia Sykes (D, OH-13) | Jan 2023 | 0 | 18 | 4.6 | 0 | 0 | 0 |
| Bob Latta (R, OH-05) | Jan 2013 | 24 | 59 | 4.2 | 23 | 1 | 0 |
| Warren Davidson (R, OH-08) | Jun 2016 | 3 | 23 | 2.2 | 6 | 0 | 7 |
| Joyce Beatty (D, OH-03) | Jan 2013 | 2 | 13 | 0.9 | 2 | 0 | 0 |
| Jim Jordan (R, OH-04) | Jan 2013 | 1 | 6 | 0.4 | 1 | 0 | 1 |
| Troy Balderson (R, OH-12) | Sep 2018 | 0 | 1 | 0.1 | 0 | 0 | 0 |
| Shontel Brown (D, OH-11) | Nov 2021 | 0 | 0 | 0.0 | 0 | 0 | 0 |

## Things to note

- **Beatty's two stock trades are not unusual for Ohio.** Eight of the 15
  members reported two or fewer stock trades while in office. Four members
  (Brown, Balderson, Sykes, Carey) filed no periodic trade reports at all.
  Beatty and Jordan rank near the bottom on total trades as well.
- **Most trading is in funds, not single stocks.** Miller, Turner, Carey and
  Sykes report mostly mutual funds, ETFs and private funds. Funds and stocks
  are split by the asset code on the filing and, when the code is missing or
  the filer coded an ETF as a stock, by the name.
- **Three members account for most single-stock trades.** Taylor (326),
  Joyce (240) and Landsman (168) reported 734 of the 820 stock trades in the
  table, or 90%.
- **Stock trades reported only on an annual report.** These are stock trades
  with no matching periodic report:
  - Taylor: 61, all from 2025. 52 are in "Dave's IRA @ Schwab" and 9 in a
    trust brokerage account, mostly in February and June. His periodic reports
    cover other trades in his family trust's accounts.
  - Joyce: 104, mostly in 2013 and 2014, before his first periodic report
    (November 2014).
  - Turner: 6, Latta: 1, Miller: 1.

  A match can be missed when the two filings spell the asset differently, so
  each of these needs a look at the source filings before it is reported.
- **Reports filed more than 45 days after the trade.** The STOCK Act sets 45
  days after the trade as the outer limit.
  - Joyce: 208 trades on 9 reports, mostly 2014 to 2016 paper forms. The
    median gap is 230 days.
  - Rulli: 22 trades from November 2024 to May 2026, all on one report filed
    August 7, 2026.
  - Landsman: 24 trades from January to June 2024, all on one report filed
    August 14, 2024.
  - Davidson: 7. Taylor: 12, at 46 to 63 days. Jordan: 1.

  The filings don't say why these were late.

## Trades in industries their committees oversee

A trade is flagged when it is a stock, or a fund named for one industry, in an
industry overseen by a committee or subcommittee the member sat on that day.
The rules matching committees to industries are in
`data/committees/committee_sector_rules.csv`. A flag shows an overlap of
subject matter. It is not a finding that the member broke a rule or traded on
information the public did not have.

169 trades by five members are flagged (`output/ohio_house_overlaps.csv`):

| Member | Flagged trades | Main industries | Main overlapping seats | Dates |
|---|---|---|---|---|
| Dave Joyce | 95 | Energy and utilities (35), real estate and homebuilding (18), health care and drugs (16) | Appropriations subcommittees: Interior and Environment, Transportation and HUD, Military Construction and VA, Labor and HHS | July 2013 to June 2023 |
| Greg Landsman | 37 | Health care and drugs (20), technology (16) | Veterans' Affairs (118th Congress), Energy and Commerce (119th) | January 2023 to July 2025 |
| Michael Rulli | 30 | Technology (26), health care and drugs (4) | Energy and Commerce | January 2025 to November 2026 |
| Mike Turner | 4 | Defense and aerospace (all aerospace and defense ETFs) | Armed Services; Intelligence, which he chaired | January 2023 to March 2025 |
| David Taylor | 3 | Food and agriculture (J.M. Smucker) | Agriculture | February 2025 |

- **Four flagged trades came while the member led the overlapping seat.**
  Turner bought or sold aerospace and defense ETFs three times while chair of
  the Intelligence Committee. Joyce sold Boeing stock in June 2023 while chair
  of the Homeland Security spending subcommittee.
- **Ten members have no flagged trades.** Broad mutual funds and ETFs, which
  make up much of their trading, are never flagged.
- Beatty, who sits on Financial Services, has no flagged trades. Her two
  stock purchases (Attis Industries and Uber, 2019) are not in banking,
  finance or real estate.

What the flags leave out:

- Only committee seats are checked. Bills a member wrote or co-sponsored,
  caucuses, and votes are not; adding sponsored bills needs a Congress.gov
  API key.
- Industries come from SEC codes, which can be broad. For example, 3M is coded
  as medical instruments.
- Trades early in a new Congress use that Congress's first full committee
  roster, which may list a seat or title a few weeks before it was official.

## Limits

- Amounts are the dollar ranges filers check, not exact values.
- A trade reported on both a periodic report and an annual report is counted
  once. Matching uses the member, date, transaction type and ticker, then a
  looser name match on the same date.
- Latta's older annual reports list 95 recurring entries (dividend
  reinvestment, "Monthly" or "Quarterly") with no dates. They are in the trade
  file but not in the counts above.
- 6 rows have a date that is likely a typo in the filing (after the filing
  date, or years before the report year). They are kept as filed and marked in
  the `note` column.
- Hand-typed trades from scanned forms are in `data/manual/`. Readings the
  transcriber was unsure of are marked in each row's `note`.
- Ohio's senators, Bernie Moreno and Jon Husted, file with the Senate, not the
  House Clerk. They are not included yet.
