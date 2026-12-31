# Datasets

What each source is, how we read it, and the traps. The method that combines
them is at the end. Written December 17, 2026, after the national build; it
describes the code as it stands in `scripts/`.

## Daily update

Since December 30, 2026, `scripts/daily.sh` runs every morning on Eric's
computer (a launchd job). It downloads this year's and last year's House
filing indexes, the member lists, new House and Senate filings, committee
seats, the SEC's ticker list and new prices; reads new scanned filings; and
rebuilds the page. It pushes to the live site only when `tieout.py` finds no
differences; otherwise nothing is pushed and the day's log says why. New
scanned filings are read by OCR only (graded as in "Scanned paper filings");
the scans transcribed from the page images were done once, when the project
was built. Dates and counts written in this file are from the day they were
written; the page shows the latest filing date ("Data through"). Research
done by hand (committee mapping for the 100 largest companies, outside
events) is not updated by the daily run.

## House financial disclosures (Clerk of the House)

**What it is.** Every financial disclosure filing by members of the House:
periodic transaction reports (PTRs), annual reports, amendments, new filer and
termination reports, and extension requests. A PTR lists trades: asset, owner
(self, spouse, joint, dependent child), trade type, trade date, notification
date and a dollar range. Annual reports list trades in Schedule B.

**Where it comes from.** Yearly indexes at
`https://disclosures-clerk.house.gov/public_disc/financial-pdfs/<year>FD.zip`
(XML and text), and one PDF per filing: PTRs at
`.../public_disc/ptr-pdfs/<year>/<doc_id>.pdf`, other filings at
`.../public_disc/financial-pdfs/<year>/<doc_id>.pdf`. No login.

**Version and vintage.** Indexes from 2012 on, downloaded again each day
(see "Daily update"); the first build ran through December 15, 2026. The
Clerk adds filings daily. A correction
comes as a new amendment filing; old PDFs are not replaced.

**Coverage.** Members of the 119th Congress from the 50 states, including
those who left during it, and their House filings back to 2012. Senators who
served in the House are matched too. Filings are matched to members by state,
last name, and first name, nickname or middle name (`scripts/national/roster.py`).
Delegates from DC and the territories are left out.

Filings come in two forms. Electronic filings have a text layer and are parsed
from it. Scanned paper filings are images; see "Scanned paper filings" below.
Of 15,284 filings matched (House and Senate), 1,575 scanned filings from 2014
on were not read at all (1,294 House, 281 Senate).

**Changes over time.** Some filers file on paper, which the Clerk posts as
scans. Several paper form layouts are
in use: the official form with checkboxes, typed forms with X marks, forms
with extra columns (capital gains, partial sale, account title), and letters.
Newer PDFs store some letters as null bytes, which the parser strips.

**Suppressed, censored or masked values.** Amounts are reported only as
ranges ($1,001 to $15,000, up to "Over $50,000,000"). The top range has no
upper bound. Spouse or dependent assets over $1,000,000 can be reported in a
separate column without a range.

**Missing data.** Some trades have no amount range (one in the built file).
Some trades have no trade date that parses; those are kept but not counted as
"in office" (509 trades have a blank `in_office`).

**Revisions.** Members file amendments. We keep each trade once, from the
earliest filing that reports it, and list later filings in
`also_reported_in`. Where an amendment changes an amount or a date, the
original filing's values stand.

**Units and rounding.** Dollars, as ranges. A few filings give an exact
amount, which is kept as both ends of the range.

**Known quirks.** Filers code ETFs as stock; names that look like funds are
reclassified (see Method). Trades by a spouse or child are listed with an
owner code, not always filled in. Asset names are free text, so one company
appears under many spellings. Many filers report one trade on both a PTR and
the annual report; those are matched and counted once.

The null-byte PDFs (filed about 2018 to 2021) lose letters unevenly, so codes
and tickers come out in mixed case ("sT" for [ST], "sP" for SP, "(AlB)" for
(ALB)). Asset codes, owner codes and tickers are read without regard to case.
Some filings print an account or line number and the owner code ahead of the
asset name ("2000076738 SP Albemarle Corporation (ALB)"); the number is
dropped and the code moved to the owner field.

A later filing, often an amendment, can repeat trades from an earlier one and
add an owner code the first left blank. For each member, asset (by ticker),
date, type and amount, we keep the rows of the one filing that lists the trade
most often (the earliest if tied) and list the others in `also_reported_in`; a
row with a blank owner joins a matching row with an owner code when there is
exactly one. Rows that differ in owner code (spouse and joint, say) are kept
as separate trades, so a few repeats with a mislabeled owner remain.

One exact-amount line was missed in the check: Clyburn's annual report
10001609 lists a $908 sale of an Oppenheimer fund that the parser did not
pick up. Other filings may have similar misses.

**Uncertainty.** None stated by the publisher. The filings are the members'
own statements; the Clerk does not verify them.

**License and attribution.** Public records. Credit: "House Clerk."

## Senate financial disclosures (Secretary of the Senate, eFD)

**What it is.** The same kinds of filings for senators: PTRs, annual reports
(Part 4b lists transactions), and paper filings.

**Where it comes from.** The Senate's Electronic Financial Disclosure site,
`https://efdsearch.senate.gov`. Visitors must agree to its terms of use; the
reports may not be used for a commercial purpose other than news media
publishing to the public. Electronic reports are HTML tables. Paper filings are
GIF images of each page (`scripts/national/senate_paper.py`).

**Version and vintage.** Searched again each day (see "Daily update"); the
first build ran through December 15, 2026.

**Coverage.** Everyone who served in the Senate in the 119th Congress,
including those who left during it (106 people), and their Senate filings
since 2012. House-era filings of senators come from the House Clerk.

**Changes over time.** Some senators file on paper. The paper PTR form is portrait with 11 amount columns; the
seventh is a box for spouse or child assets over $1,000,000. Some senators
filed typed letters instead of the form.

**Suppressed, censored or masked values.** Same ranges as the House. "Over
$1,000,000" appears for spouse or child assets.

**Missing data.** 487 of 715 Senate paper filings were not read.

**Revisions.** Amendments are filed as new reports. Handled as for the House.

**Known quirks.** The site sets a session cookie after the terms page; pages
are cached in `data/national/senate_html/`.

**License and attribution.** Public records, under the site's terms. Credit:
"Senate Office of Public Records."

## Scanned paper filings (our reading)

This is not a source of its own but a step that turns images into rows, and
it is where most errors in this project come from.

**How they are read.** `scripts/national/scan_read.py` renders each page,
finds the form's grid lines, reads the text columns by OCR (RapidOCR), and
measures the ink in each trade-type and amount box to find the X. A page whose
grid cannot be found is read again by finding the column headings. Senate
forms and typed letters have their own readers. Asset names are matched
against SEC company names (`scripts/national/scan_names.py`) when the match
is close (similarity score 90 of 100 or more). Scanned Senate filings the
reader could not handle were transcribed from the page images by an AI model
(`data/national/senate_transcribed.csv`). The Ohio House members' scans were
transcribed the same way (`data/manual_scanned_trades.csv`, `data/manual/`).

**Confidence grades.** Each trade from a scan has `scan_grade`:

- A: a House form line with OCR confidence of 0.9 or more and an owner code
  (SP, JT or DC) read in the owner box.
- B: OCR confidence from 0.8 to 0.9, an owner box read as blank or as an
  unknown code (owner left blank), any Senate scan line, or any AI
  transcription. A blank owner box usually means the member's own trade, but
  the reader also misses some printed codes, so it is not graded A.
- C: OCR confidence under 0.8, or stray ink in one other amount box.
- Left out: no readable asset name (fewer than three letters), no X or two
  Xs in the type or amount boxes, stray ink in two or more other amount
  boxes, a date that does not exist, is after the filing date or is more than
  365 days before it (most often a misread year), two broker-statement names
  in one line (two lines read as one), the form's printed example line
  ("Example: Mega Corp"), and every line on a House page read by its column
  headings.

A scanned line is also dropped when an electronic filing by the same member
reports a trade with the same date, type and amount and a name that starts
the same way; the electronic copy is kept. An owner code read at the start of
the name ("SP Celgene Corp") is moved to the owner field. The 365-day rule
applies to computer-read lines; the AI transcriptions of Ohio members' annual
reports keep their dates.

The grades were set against a hand check of 449 computer-read lines on 40
random pages. About 3% of A lines had an error, mostly in the asset name.
Lines from pages read by column headings were wrong in 8 of 14 checked,
mostly the month. The check had only 2 lines that would now be C, so the C
error rate is not known.

**Counts.** 659 scanned filings had at least one line kept; 434 of those had
some lines left out. 20,458 lines were left out in all. Each
member's counts are in `output/national/members.csv`
(`scanned_filings_ocr`, `scanned_rows_skipped`, `scanned_filings_unread`).

The left-out count covers only lines the reader found. On 2,246 pages it found
lines but could use none of them, and on such a page it can also miss lines
without seeing them (in the check, four trades on the first page of a
Gottheimer filing were missed this way). `ocr_pages_unused` in
`output/national/filings.csv` counts these pages for each filing.

**Known quirks.** A thick ruled line through a row can look like an X in the
top amount boxes; the stray-ink rule catches the cases we found. Two lines can
be read as one; the rule on broker-statement names catches a "CMN" name
followed by a second name or company suffix, but not every merge. Month 9 is
sometimes read as 8. Text printed over a name (such as "SPX" on option lines)
can be read as the owner. OCR'd names that contain a ticker in parentheses
are matched by that ticker even when the rest of the name is garbled.

## Members and terms (congress-legislators)

**What it is.** Every member's name, IDs (bioguide), party, state, district
and term dates.

**Where it comes from.** `unitedstates/congress-legislators` on GitHub,
`legislators-current.yaml` and `legislators-historical.yaml`. Public domain.

**Coverage.** Everyone who served in the 119th Congress on or after January 3,
2025: 551 members (445 House, 106 Senate rows, counting a member once per
chamber served in this Congress).

**Known quirks.** A trade is "in office" when its date falls inside one of
the member's terms, House or Senate. Counts start January 1, 2013.

**License and attribution.** Public domain (CC0). Credit:
"congress-legislators."

## Committee seats (congress-legislators history)

**What it is.** Each member's committee and subcommittee seats, with titles
(chair, ranking member).

**Where it comes from.** The git history of `committee-membership-current.yaml`
and `committees-current.yaml` in `unitedstates/congress-legislators`, sampled
once a quarter from 2013 (`scripts/national/committees.py`).

**Coverage.** House and Senate, 2013 to now, quarterly snapshots.

**Known quirks.** Some snapshots leave out subcommittee seats, most often in
the months after a new Congress begins. A snapshot is complete when it has at
least 70% of the rows of the largest snapshot in the same Congress, and it is
used for a member only if it lists at least 70% of the most seats that member
has in any snapshot of that Congress. "Complete" below means both tests, for
that member. A trade uses the latest complete snapshot on or before its date
in the same Congress.

Before a new Congress's first complete snapshot for that member (as late as
October 1 in 2021), a trade uses that first complete snapshot, but only its seats the
member already held: in the last complete snapshot of the previous Congress,
or in a partial snapshot of the new Congress dated on or before the trade. A
new seat is not counted until a snapshot shows it. Seats between snapshots
can be missed.

**License and attribution.** Public domain (CC0).

## Company industries (SEC EDGAR)

**What it is.** The SEC's industry code (SIC) for each company whose stock was
traded.

**Where it comes from.** `https://www.sec.gov/files/company_tickers.json`
(ticker, name, CIK), `cik-lookup-data.txt` (every name the SEC has, including
companies no longer listed), and `https://data.sec.gov/submissions/CIK##########.json`
(SIC code). The SEC asks for a contact address in the User-Agent header.

**Coverage.** 11,272 stock asset names in the national build; 7,904 matched to
an SEC company, 7,781 of them with an industry code. Of 57,067 stock trades
counted, 50,271 have an industry. Unmatched stocks have no industry and cannot
be flagged.

**Known quirks.** Matching is by the ticker in the asset name, "(AAPL)", or
an identical cleaned name. Scanned names with the spaces lost
("STRYKERCORPCMN") are matched with spaces, punctuation, "CMN" and company
suffixes removed from both names. A ticker can be reused by a later company;
in the check, SunEdison (SUNE) was matched to SUNation Energy, which reuses
the ticker. Matching by a former company name can pick the wrong company; the
check found PerkinElmer matched to Applied Biosystems, W.R. Grace to Sealed
Air, and Wells Fargo to a Wells Fargo subsidiary. "(NEW)" after a name is not
read as a ticker. Merged or delisted companies keep their last SIC code.

**License and attribution.** Public, U.S. government. Credit: "SEC."

## Committee jurisdictions (our mapping)

**What it is.** A list of the industries each committee or subcommittee
oversees (`data/committees/committee_sector_rules.csv`), written by us from
the House and Senate rules on committee jurisdiction. Each row gives the
committee, subcommittee, the sectors and a short description of the
jurisdiction.

**Known quirks.** This is a judgment, not a published table. It is used for
every stock except the 100 largest companies, which have their own list (next
section). A full-committee
seat counts for the whole committee's list, and a flag names the
full-committee seat; a subcommittee seat is named only when a rule is written
for that subcommittee. Appropriations counts only by subcommittee, because
each subcommittee writes the spending bill for its own agencies. Ways and
Means and Senate Finance (taxes and trade) touch every industry and are
matched only for health care: Senate Finance for all of it, since its rule
covers health programs under the Social Security Act (Medicare and Medicaid),
and Ways and Means for health services and insurance only, since its rule
leaves out health programs paid from general revenue rather than payroll
taxes. Industry sectors come from SIC codes grouped by
us (`SIC_SECTORS` in `scripts/flag_overlaps.py`). As of December 18, 2026,
16,728 of 57,067 stock trades (29%) cannot be flagged: 6,459 (11%) could not
be matched to an SEC company, and 10,269 (18%) are outside the 100 largest
companies and have SIC codes outside every group (retail, consumer goods,
restaurants, machinery). Health care is two sectors. Drugs and medical
devices (SIC 2833 to 2836, 3841 to 3851, 5047, 5122) are matched to the
agriculture spending subcommittees, which fund the FDA, and not to the Labor,
Health and Human Services subcommittees, whose bill leaves out the FDA. Health
services and insurance (health insurers, SIC 6324; drugstores, 5912;
hospitals, doctors and labs, 8000 to 8099) are matched to Labor, Health and
Human Services. Other insurers (SIC 6300 to 6499) are Insurance, which House
Financial Services and the Financial Services appropriations subcommittees
cover and Senate Banking does not (its rule lists deposit insurance only).

Choices made from the rules (December 17, 2026): House Science, Space, and
Technology covers Energy and Defense and aerospace (NASA contractors), not
Technology. House and Senate Homeland Security and the Homeland Security
appropriations subcommittees cover Cybersecurity only; defense buying belongs
to Armed Services. Intelligence keeps Defense and aerospace because its rules
include the Defense Department's intelligence activities. Judiciary
antitrust subcommittees are not matched, since antitrust law covers all
commerce; the intellectual property and internet subcommittees are. The
Transportation and HUD appropriations subcommittees cover Transportation and
Construction, not Real estate, because the Real estate sector holds every
REIT, not housing alone.

## Committees for the 100 largest companies (our research)

**What it is.** For each of the 100 largest US companies by market value, a
list of the committees and subcommittees that oversee it, researched and
sourced one company at a time (`data/committees/company_rules.csv`, one row
per match). These lists replace the industry rule for these companies' stock.
`data/committees/company_list.csv` gives the companies, their SEC CIK numbers
and the annual report (10-K) used; `data/committees/company_rejected.csv`
gives the committees considered and not matched, with the reason.

**Where it comes from.** The company list is the US list at
companiesmarketcap.com, read December 18, 2026, skipping two private companies
(SpaceX and Anthropic). Each company's most recent 10-K gives its main lines
of business and regulators. The committee rules are House Rule X and Senate
Rule XXV, the committees' own subcommittee jurisdiction statements, and the
House and Senate appropriations subcommittee jurisdiction lists. Hearings,
reports and investigations come from govinfo.gov, congress.gov and committee
websites. FTC and CPSC actions come from ftc.gov and cpsc.gov. Drugs selected
for Medicare price negotiation come from cms.gov and each company's 10-K.
Every row links its sources, and each flag in the viz links to the sources
of the match behind it. A flag from the industry rule links to the committee's
own clause in the House or Senate rules the mapping is drawn from
(`data/committees/committee_rule_links.csv`): House Rule X, the Senate rules
PDF from rules.senate.gov (Rule XXV), S. Res. 400 for Senate Intelligence,
and the committee's founding resolution, as reprinted in the Congressional
Record, for Senate Aging.

**Links to the page or passage.** Where we could, a source link opens at the
spot the decision rests on. A PDF link ends in `#page=N` and opens at that
page; a web page link ends in a text fragment (`#:~:text=...`) that scrolls to
a quoted phrase and highlights it. To place them, we downloaded each source,
found the evidence quoted in the row (or, failing that, the subcommittee's
name, the drug named for Medicare negotiation, or the committee's own clause),
and kept a phrase of 3 to 10 words that appears only once on the page. Each
web page link was opened in Chrome to confirm it lands on the phrase. A link
stays plain when the page is short, when the spot is already at the top, when
the site blocks automated reading (ftc.gov, webharvest.gov), or when the text
sits behind a menu that a link cannot open (Senate Appropriations subcommittee
pages). Older browsers and some phone browsers ignore the page or phrase and
open the document at the top.

**Coverage.** 100 companies; 575 committee matches, 493 on jurisdiction
and 82 on oversight of the company itself. 16,198 of 57,067 stock trades
counted (28%) are in these companies.

**How a match is made.** Each row rests on one of two grounds.
- *Jurisdiction*: a written rule names a subject that is one of the company's
  main lines of business, or names its main regulator. Broad clauses that fit
  every company (interstate commerce, taxes, antitrust, patents) do not count.
  An appropriations subcommittee counts only if it funds the company's main
  regulator or a major customer named in the 10-K.
- *Company oversight*: a hearing, investigation, subpoena or report about the
  company, from 2013 on. A hearing or report about a named group of five
  companies or fewer counts, as a weaker match. A letter counts only if the
  committee followed it with a hearing or report; letters from single members
  or from the minority party do not count.

Rules applied to every company (accepted December 18, 2026):
1. A jurisdiction match counts for every member of the full committee, and
   for the subcommittees it names. Appropriations counts only by subcommittee.
   Oversight of a company counts only for the panel that held it.
2. Oversight of a company counts from the start of the Congress in which it
   happened, onward. It does not reach back to earlier trades.
3. Each match is graded strong or weaker. Weaker matches are kept and are
   labeled "weaker match" on the flag.
4. The consumer protection subcommittees (House Energy and Commerce, Senate
   Commerce) count only for companies the FTC or CPSC took action against: a
   lawsuit, complaint, settlement, consent order or civil penalty, from 2013
   on, including merger orders where the company was the buyer or the target.
   A company that only sold a business to the merging buyer does not count.
   The spending subcommittees that fund the FTC
   and CPSC count only where, in addition, the 10-K names the FTC or CPSC as a
   main regulator (Amazon, Meta, Procter & Gamble). An action against a
   business the company bought later is not counted.
5. A committee that oversees a company's customers does not count (for
   example, utilities that buy power plant equipment).
6. Export controls (House Foreign Affairs, Senate Banking) count only where
   the 10-K ties them to the company's main products or a large share of
   revenue, not where it lists them as a general risk.
7. For drug makers, the Ways and Means health subcommittee and Senate Finance
   count, as weaker matches, only where the 10-K names a drug selected for
   Medicare price negotiation, from the date CMS selected it.
8. Senate Banking is not matched to insurers.
9. Senate Homeland Security is matched to the cybersecurity companies
   (Palo Alto Networks, CrowdStrike, Fortinet, Cloudflare), as the industry
   rule does for cybersecurity.

**Known quirks.** The market value list shows no "as of" date and may lag
current prices; it was not checked against a second dated source. A company
is matched by CIK, so a trade in a company the SEC files under a different CIK
(an older registrant, a holding company) is matched only when that CIK is
listed. GE's health care and finance matches end when it left those
businesses; its jet engine and defense matches apply in all years. Searches for hearings used govinfo.gov, congress.gov and committee
sites; a hearing not indexed there may be missing. Older subcommittee
jurisdiction statements (before the 118th Congress) were not all read; the
subcommittee names in each row cover the names used since 2013.

## Stock prices (Yahoo Finance)

- **What:** daily closing prices for every stock and ETF in
  `data/company/universe.csv` and for SPY, a fund that tracks the S&P 500,
  from January 2012 (or the first day Yahoo has, if later).
- **Where:** Yahoo Finance's public chart service, read by
  `scripts/company/fetch_prices.py` into `data/company/prices/<TICKER>.csv`.
  First pulled December 29, 2026. Each day, the last five weeks are
  downloaded for every ticker and the new days are added. If the overlapping
  days do not match the saved file (a new dividend or split rewrites
  adjusted prices all the way back, or Yahoo corrected a price), the whole
  history is downloaded again. Two downloads of the same history can differ
  by about one part in a million, so days match when they agree within
  0.001%. Tickers Yahoo had no prices for are retried on Sundays. The current day is dropped, since its price is
  not final until the market closes. Only the price files for Nvidia, Exxon,
  XLE and SPY are kept in the repo; the rest (about 280 MB) are rebuilt by
  running the script again. Yahoo's dividend-adjusted prices change after
  each new dividend, so a later download can give slightly different daily
  returns.
- **Coverage:** Yahoo had no prices for 890 of the 4,229 tickers
  (`data/company/prices/_missing.csv`), covering 4,723 trades. Most are
  companies that were bought, merged or taken private, foreign shares sold
  only over the counter, and tickers filers typed wrong.
- **Fields:** `close` is adjusted for stock splits, the price a reader sees
  on a stock chart; `adj_close` is also adjusted for dividends and is used
  for daily returns.
- **Checks:** SPY's daily moves were compared with the Federal Reserve's
  S&P 500 index series (FRED `SP500`, 2,511 days from December 2016): the
  typical gap was 0.03 percentage points, and the largest gaps were on days of
  sharp swings (March 2020, April 2025), when the fund's and the index's
  closing prices are set at slightly different moments. Nvidia's own prices
  have no second full source yet: Stooq and Nasdaq block scripted downloads.
  Its 17.0% drop on January 27, 2025 matches the drop given in news reports
  of that day. No other ticker's prices were checked against a second
  source.

## Company filings (SEC 8-K)

- **What:** 8-K reports from the 100 largest companies (the list in
  "Committees for the 100 largest companies"), which companies file within four
  business days of events they judge important to investors: results,
  executive changes, major agreements, shareholder votes and other events.
- **Where:** the company's SEC filing index (data.sec.gov submissions) and
  each filing's main document, read by `scripts/company/fetch_8k.py` into
  `data/company/8k/<TICKER>.csv`. Requests carry a contact address, as the
  SEC asks. The daily update downloads each company's index again, so new
  filings are added; a filing the SEC could not serve that day is listed
  without a summary and read on a later run.
- **Fields:** the label comes from the filing's item numbers in plain words
  ("2.02" is "Quarterly or yearly results"); a filing with item 2.02 is an
  earnings release, which the page draws as its own layer; item 9.01 (exhibits) is not
  counted as an event, and a filing with no other item (about 1,200 since
  2013, mostly banks filing papers for bond sales) is kept in the file but
  not shown on the page. The summary is the first sentences of the first item,
  cut at about 240 characters. A filing that only points to an exhibit has no
  summary.

## Outside events (our research)

- **What:** events outside the company that bear on its stock, such as
  export rules, antitrust actions and announcements by the President. Not
  the company's own results or product news, which are in its 8-K filings.
- **Where:** `data/company/events/<TICKER>.csv`, researched one event at a
  time, with a source link for each. Government sources (Federal Register,
  Commerce Department, White House, FTC) or the company's own 8-K are used
  where they exist; otherwise a news report.
- **Fields:** date the event became public, label, one-sentence description,
  source link and type, and confidence. Medium confidence means the date or
  the fact rests on one report or on unnamed sources.
- **Nvidia:** 21 events, December 2021 to December 2026; 18 high
  confidence, 3 medium. None from 2013 to 2020 was found that was about
  Nvidia alone and large enough to include.
- **Exxon Mobil and the energy fund XLE:** the same 34 events about Iran and
  the Iran war, February 2025 to December 2026. Each says whether it came
  before or after market hours where a source reports the time, and an event
  can link more than one source. Where a claim comes from one side (the US
  or Iran), the description says who made it, and gives the other side's
  response where one was reported. Three are news reports, not
  announcements: reports of large oil futures trades placed minutes before
  Trump's posts (March 24, 2026), and of regulators reviewing them (April 15
  and May 7, 2026). Those reports concern oil futures traders; each of the
  three says that no member of Congress is named, and no trader had been
  named or charged as of December 2026. The April 15 and May 7 reports rest
  on unnamed sources, so they are rated medium. A wider list of oil-market
  and Exxon events was researched but is not shown yet.

# Method

1. **Trades.** House and Senate filings are parsed into one list
   (`scripts/national/build.py`). Each trade is kept once, from the earliest
   filing that reports it. A trade on an annual report that matches one on a
   PTR (same member, date and type, and a matching asset name) is counted once.
2. **Asset class.** Stock, Fund, Bond, Real estate or Other, from the filer's
   asset code, or from the name. Names that look like funds (mutual fund
   tickers ending in X, "fund," "portfolio," TIAA, CREF, annuities, variable
   accounts, money market) are Funds even when coded as stock. A line with no
   code that names one company is Stock: a broker's "CMN" (common stock)
   label, or a company suffix or share class ("Inc.," "Corp.," "plc," "ADR,"
   "Class A"), with no fund, bond, partnership, option or account words. Names
   with no such marker ("MORGAN STANLEY," "ABBOTT LABORATORIES") stay Other,
   so some single-company trades are still not counted as stock. A line
   classed Stock (by code, Senate asset type or name) whose name is an ETF or
   fund family is a Fund, and an option ("SMCI PUT," "WYNN CALL") is Other.
3. **Counts.** A member's counts cover trades in office from January 1, 2013
   through the latest filing date in the pull, which moves forward with each
   daily update. A few trades are dated after that, most with impossible
   years (2104, 3031) that the filer typed; they are in the trade file as
   filed but not in the counts. About 120 counted trades are dated after the
   filing that reports them; they are counted and carry a note. About 500
   annual-report lines give "Monthly," "Quarterly" or "Bi-weekly" instead of
   a date; they are in the trade file but not in the counts, since they
   cannot be placed on a date.
   "Reported more than 45 days after the trade" compares the trade date with
   the PTR's filing date. The law's deadline is 30 days from when the member
   learns of the trade and no more than 45 days from the trade (5 U.S.C.
   13105(l)); a late fee of $200 applies past 30 days after the deadline and
   can be waived. Filings do not say whether a fee was paid.
4. **Flags.** A trade is flagged when it is a single-company stock and a
   committee or subcommittee the member sat on at the time of the trade
   oversees it (`scripts/national/flags.py`). For the 100 largest companies,
   that means the company's own list (`company_rules.csv`); for every other
   stock, its industry is on the committee's list
   (`committee_sector_rules.csv`). Funds
   are never flagged, even funds that invest in one industry. A flag is an
   overlap between a trade and a committee's subject, not a finding that a
   member broke a rule or used inside information.
5. **Trade stats** (in the viz) use every trade a member reported while in
   office. Average size and total value are ranges: the sum of the low ends
   and the sum of the high ends. A range with no top makes the result "or
   more."
6. **Company view.** The page shows every stock and ETF members traded that
   has prices: 3,199 of them (2,209 stocks and 990 ETFs). Nvidia, Exxon Mobil
   and the Energy Select Sector SPDR Fund (XLE) are matched by hand, and only
   they have outside events; the 100 largest companies have 8-K filings. Every other trade gets a ticker
   from `scripts/company/universe.py`: a stock from its SEC match (as in step
   4), and an ETF or a stock option from a ticker in parentheses at the end of
   its name. Five-letter tickers ending in X are mutual funds and are left
   out. An option counts only if its stock is on the list. Trades with no
   ticker (most bonds, mutual funds and other assets) are not in the view. A
   ticker is shown when it has at least 60 days of prices and at least one
   member trade inside them; 140 tickers with 733 trades fail that test
   (`output/company/skipped.csv`). 248 trades are dated before a ticker's
   first price: they count in the tables but have no price to sit on in the
   chart. For the three hand-matched names, a trade is in one when its asset
   name matches the name pattern in `data/company/companies.csv` (for
   Nvidia, "nvidia," "nvdia" or the ticker "NVDA"; for Exxon, "exxon" or
   "XOM"; for XLE, "XLE" or the fund's name) or, for stock, when its SEC
   company number is the company's (`scripts/company/match.py`; Exxon has
   two). Fund trades match only a fund (XLE); XLE trades are not flagged,
   like every fund trade.
   Options are trades with the filer's option code or the words put, call or
   option in the name or description; the kind (call, put) comes from those
   words. The view uses the same trades as the member view: in office, dated
   2013 through the latest filing.
7. **Unusual moves** (`scripts/company/build_company.py`). For each trading
   day, the stock's return is compared with what its relation to the market
   over the previous 250 trading days predicts: a straight-line fit of the
   stock's daily return on SPY's (a market model). The difference is the
   abnormal return. A day is an unusual move when it is at least 4 times the
   standard deviation of the differences over those 250 days and at least 2
   percentage points. The 2-point floor keeps out tiny gaps in funds that
   follow the market closely: funds that track the S&P 500, such as IVV,
   follow SPY so closely that a gap of 0.2 points can pass the first test.
   The floor removed 5,153 of 63,744 moves, mostly in bond and S&P 500
   funds; 145 tickers have no moves left. For Nvidia
   that gives 26 days from 2013 to December 28, 2026. For each move, the view
   counts member trades in the 30 calendar days before it and compares them
   with a typical 30 days: trades in the 365 days before that window,
   multiplied by 30/365. Trades before a move are not evidence that anyone
   knew of it: amounts are ranges, a spouse or adviser may have made the
   trade, and most trades became public weeks later. The count is a pointer
   to look closer, not a test. SPY is the market, so it has no unusual
   moves.
8. **Trading before moves, all tickers** (`scripts/company/before_moves.py`,
   not on the page). For each ticker with at least a year of prices, a
   trading day is one member trading one way (purchase or sale) on one date;
   exchanges are left out. The days counted run from 2014 (or a year after
   the first price) to the last price. The share of those days that fall in
   the 30 days before any unusual move gives the expected number of trading
   days before moves; the result compares that with the actual number. A
   trading day "matches" when a purchase comes before a rise or a sale before
   a fall, judged against the first move after it. Results are in
   `output/company/before_moves_by_ticker.csv` (one row per ticker) and
   `before_moves_top.csv` (single moves with the most members trading in the
   30 days before). With about 3,000 tickers tested, some will look unusual
   by chance alone.
