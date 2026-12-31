# Tie-out

## Claude's tie-out (December 18, 2026)

`python3 scripts/national/tieout.py` recomputes the national viz's numbers from
`output/national/trades.csv.gz` and `overlaps.csv` and compares them with
`members.csv`, the data inside `dist/congress/index.html`, and the still chart's
CSV. All checks pass.

| Number | Recomputed | Shown |
|---|---|---|
| Members | 551 | 551 |
| Trades in office, Jan 1, 2013 to Dec 15, 2026 | 139,181 | 139,181 |
| Stock trades | 57,067 | 57,067 |
| Flagged trades | 5,966 | 5,966 |
| Members with a flag | 159 | 159 |
| Flagged trades that are not stock | 0 | 0 |
| Members whose trade, stock or flag counts differ | 0 | 0 |
| Still chart: top 15 names, trades and flags | match | match |
| Scan rows without a grade | 0 | 0 |

Rerun after the fixes below, the committee mapping edits Eric accepted, and
the company-by-company mapping for the 100 largest companies (both at the end
of this file). The first run (139,998 trades, 51,373 stock,
6,841 flagged, 168 members) also passed; the changes come from the fixes, not
from a mismatch.

## Independent tie-out (December 17, 2026)

A fresh agent, given the sources, `DATASETS.md` and the built output but not
the scripts or this file, pulled 48 filings for 12 members again and
recomputed with its own code.

**Held up.** All headline numbers recomputed exactly. On electronic filings,
774 of 775 source trades matched on date, type, amount and owner. Senate
paper filings matched on every line checked. 25 of 25 sampled flags were
single companies with the right SEC industry; 24 had the seat on the trade
date. 15 of 15 sampled unflagged stocks were correctly unflagged.

**Found, and what changed.**

| Finding | Fix |
|---|---|
| Garbled asset codes ("sT", "gS") classed Other; 924 stock trades lost | Codes read without regard to case |
| Scanned "CMN" names and share-class names ("Alphabet Inc. - Class A") classed Other or Fund | Company-name rule (Method 2) |
| Scanned "CMN" names never matched an SEC company | Squeezed-name match; 4,538 of 6,087 such trades now have an industry |
| Two scanned lines merged into one, graded A (226 Khanna rows) | Lines with two "CMN" names left out |
| Misread years graded A (McCaul 8216935); 172 lines over 400 days before filing | Scanned dates over 365 days before the filing left out |
| 1,022 A rows with a blank owner | Blank owner box graded B |
| Lines lost on a page without being counted (Gottheimer 9112457) | Cannot be measured; pages with no usable line counted (`ocr_pages_unused`, 2,246) and disclosed |
| Gottheimer Microsoft 2/6/18 counted twice | Scanned line dropped when an electronic filing has the same trade |
| Ticker case defeated the PTR/annual match ("AlB" vs "ALB") | Tickers matched without regard to case |
| Account numbers ahead of asset names (141 rows) | Number dropped, owner code moved to owner |
| Owner "sP" left out of the spouse share (359 rows) | Owner codes upper-cased |
| Example "Mega Corp" lines in the trade file (5) | Dropped from every source |
| Early-Congress flags rest on seats not yet shown in the new Congress (129 of 867 checked) | Before the first complete roster, only seats already held count; flagged trades fell by 634 from this rule |
| Flags listed unrelated subcommittee seats | Subcommittee named only for a rule about that subcommittee |
| DATASETS: 14 trades after the cutoff, not 2; "6,148 with an industry"; "current senators only" | Corrected |
| Viz: "Most scanned paper filings were read by computer" | Corrected, with counts |

The agent described the roster problem as using the previous Congress's
January 1 snapshot. The build in fact used the first complete snapshot of the
new Congress (October 1, 2021, for Simpson's BHP trade), which can show seats
the member did not yet hold. The fix above covers both readings.

## Recheck of the fixes (December 17, 2026)

A second fresh agent, again without the scripts, checked each fix against
DATASETS.md and recomputed the headline numbers (139,345 trades, 57,493
stock, 6,502 flagged, 158 members: all matched).

| Finding | Result or fix |
|---|---|
| Garbled codes, owner codes, example lines, A rows with blank owner, McCaul year misreads, subcommittee seats | Pass |
| Roster rule | Pass with the per-member reading of "complete"; DATASETS now says "for that member" |
| SEC matches, random 40 | Pass; three wrong matches by former name found and disclosed; "(NEW)" no longer read as a ticker |
| 130 duplicate groups (157 extra rows), mostly amendments adding an owner code | Repeats across filings kept once; 10 groups with different owner codes remain |
| 285 Senate ETF rows and 38 options classed Stock; 24 ETF flags | ETF and fund-family names are Funds, options Other |
| 8 merged Khanna lines without a second "CMN" | Rule widened to a "CMN" name followed by another name |
| 120 Khanna rows with the owner code at the start of the name | Code moved to owner |
| Stock with no code, random 60: 4 not single companies | ETF and option rules cover 3 of the 4 |

After these fixes: 139,181 trades, 57,067 stock, 6,451 flagged, 158 members;
`tieout.py` passes.

**Not fixed, disclosed in DATASETS.md.** Clyburn's $908 exact-amount line
(10001609) missed by the parser. SunEdison matched by a reused ticker (its
industry code happens to match). Single-company names with no company marker
("MORGAN STANLEY") stay Other. The committee jurisdiction findings (Science,
Homeland Security, antitrust, THUD, Centene) went to Eric as proposed edits with
the "why" check.

## Committee mapping edits (December 17, 2026)

Eric accepted all 16 edits from the "why" check. The mapping changes (Science
without Technology, Homeland Security without Defense, no antitrust
subcommittees, THUD without Real estate, insurers out of Senate Banking,
health insurers to Health care) take flagged trades from 6,451 to 6,054: 577
trades lost every flag and 180 gained one, mostly health insurers now matched
to health committees. Members with a flag go from 158 to 157 (Christian D.
Menefee has none). Ohio delegation flags, built on the same rules, go from 156
to 143 trades. `tieout.py` passes.

## Company mapping for the 100 largest companies (December 18, 2026)

Eric accepted 14 rules for the researched company lists
(`data/committees/company_rules.csv`, 575 matches) and for splitting health
care into two sectors. Flagged trades go from 6,054 to 5,966: 1,228 trades lost
every flag and 1,140 gained one. In the 100 largest companies, flagged trades go
from 2,272 to 2,510 (1,370 flagged both before and after; 1,087 of the 2,510 rest
only on weaker matches). Outside them, splitting health care removes 326 flags
on drug and device makers (Ways and Means, Labor-HHS spending, House Education
and Judiciary patents subcommittees) and adds none, taking other stocks from
3,782 to 3,456. Members with a flag go from 157 to 159: Tom Cole, Linda T.
Sánchez, Thomas Massie, Adam B. Schiff and Steve Scalise now have none, and
Sara Jacobs, Tim Kaine, Shri Thanedar, David J. Taylor, Mike Kennedy, Lori
Trahan and J.D. Vance now have one or more. Ohio delegation flags go from 143
to 141 trades. `tieout.py` passes.

Source links: 203 distinct links in `company_rules.csv` were requested by
script. Of the first 173, 161 returned 200, nine were sec.gov annual reports
(403 to scripts, which the SEC blocks without a contact header), and three were
cut short by spaces or an apostrophe or had moved (now fixed). Of
the 30 links added for FTC and CPSC actions, ftc.gov and cpsc.gov refuse
scripted requests; seven ftc.gov links checked by hand all loaded.


## Links to the page or passage (December 21, 2026)

Source links now open at the page or passage a decision rests on, where we
could place one. Flag counts do not change: 5,966 flagged trades, 159 members
with a flag; `tieout.py` passes. Of 10,004 source links on flags, 6,386 open
at a PDF page, 969 at a highlighted phrase on a web page, and 2,649 stay plain.
Each of the 52 distinct web page phrase links outside sec.gov was opened in
headless Chrome: 46 passed a scripted check that the phrase is on screen, and
the other 6 were checked by screenshot, where 5 landed on the phrase and 1 did
not scroll (an Oversight Committee press release), so it was made plain. The
9 sec.gov annual report links could not be opened in a script (the SEC blocks
headless browsers); each phrase was confirmed to appear once in the filing's
text. Senate rules links moved from the rules.senate.gov web page, whose text
sits in collapsed sections, to the same site's PDF of the rules. Flags for
Senate Intelligence (22) and Senate Aging (2) had linked to the Senate rules,
which do not cover those committees; they now link to S. Res. 400 and to the
Aging committee's founding resolution, as reprinted in the Congressional
Record.


## Two judgment calls reversed (December 29, 2026)

Eric accepted four recommendations on judgment calls. Two keep the method as
it was: Medicare drug price matches start on the date Medicare picked the
drug, and FTC and CPSC matches apply in all years. Two change it. J&J's two
FTC rows were dropped; they rested only on the 2017 Integra merger order, in
which J&J was the seller. GE's six Armed Services and defense spending rows
now apply from 2013, not 2024. Flagged trades went from 5,966 to 6,023: 64
trades gained a flag (all GE) and 7 J&J trades lost their only flag. Members
with a flag stay at 159. Ohio flags are unchanged. `tieout.py` passes.


## Company view, Nvidia (December 29, 2026)

`tieout.py` now recomputes the company view with its own code: the trades
matched to each company, the unusual-move days (its own market-model fit),
the trades, purchases and sales in the 30 days before each move, and the
count of price days and 8-K filings. All pass for Nvidia: 552 trades by 66
members, 26 unusual moves, 3,518 price days and 142 8-K filings from 2013.
The page computes the moves table itself; its counts for January 27, 2025
(14 trades: 7 purchases, 7 sales; typical 5.3) and November 23, 2026 (9
trades) match `output/company/moves.csv`. Prices were checked as
described in DATASETS.md (SPY against FRED's S&P 500; Nvidia has no second
full source yet).
The viz checker ran at 360, 600, 780 and 1100 pixels for the company view's
default, 2025 and flagged views; its remaining warnings are text below the
frame's bottom edge inside the scrolling panel and label overlaps it
reports between the panel and the footer, the same kinds it reports for the
member view.


## Company view, Exxon Mobil and XLE (December 29, 2026)

`tieout.py` recomputes the same checks for Exxon Mobil and the energy fund
XLE, with its own code for matching trades (company numbers, name patterns,
fund-only matching for XLE). All pass: Exxon 195 trades and 20 unusual
moves; XLE 204 trades and 15 unusual moves; the trades, purchases and
sales before each move match `output/company/moves.csv`. Nvidia still
passes. The 29 Iran events shown on both charts come from news and
government sources linked in each row of `data/company/events/`; each date
was checked against at least one news report. The viz checker ran at 360,
600, 780 and 1100 pixels for Exxon 2026 and XLE 2025, with the same known
warnings as above.

## Iran events: fresh-agent tie-out and "why" check (December 29, 2026)

A fresh agent checked all 29 events against the web: every date held. It
found one wrong order of events (November 2: Brent fell during the day;
the Qeshm strike was reported after the close), one wrong count (August 24:
Treasury says "over 60," not "nearly 60"), two times no source confirms
(April 17, June 14; dropped), two confidence levels too high under the
method (April 15, May 7; now medium) and "up to $7 billion" (now "about").
A second fresh agent's "why" check flagged rows missing a cause or the other
side's account. Each was researched, the source text saved and the quotes
checked word for word; Eric accepted all 30 edits. One event was added
(March 2, 2026: Iran declares the Strait of Hormuz closed), for 30 in all. Four more that moved oil (May 18, June 11, July 25 and August 1, 2026) were then checked the same way by a fresh agent, with source text saved, for 34. July 25 and August 1 are dated to the Saturday each became public; markets first traded on them the next Monday.


## Company view, every traded stock and ETF (December 30, 2026)

`tieout.py` was rewritten for the full company view, with its own code for
giving each trade a ticker. It checks that the page's company list matches
every ticker in `data/company/universe.csv` that has a built file (3,199),
and that the total trades in the company view match: recomputed 64,273,
shown 64,273. Then, for Nvidia, Exxon, XLE and 12 tickers drawn at random
(seed 2026: CGCB, HENOY, OCDDY, OSK, SPYD, BX, ESS, SCHM, SLAB, QARP, LDSCY,
RGP), it recomputes each one's member trades, its unusual-move days (its
own market-model fit) and the trades, purchases and sales in the 30 days
before each move. All pass; 0 failures.

The viz checker ran at 360, 600, 780 and 1100 pixels for UnitedHealth 2025,
SPY 2020, PC Connection 2019 and Apple's default year, with the price files
served next to the page. It reports the same kinds of warnings as for
Nvidia: text inside the scrolling panel below the frame's bottom edge, and
overlaps it reports between that panel and the footer. The screenshots show
each chart drawn in full.

## Two-point floor for unusual moves (December 30, 2026)

IVV and VOO, which track the S&P 500, showed 37 and 28 "unusual moves," some
as small as 0.15 percentage points, because they follow SPY so closely.
Eric accepted a floor: a move must also be at least 2 percentage points
beyond the market. `tieout.py` applies the same floor in its own fit. Rerun:
0 failures; trades in the company view 64,273 recomputed and shown; Nvidia
26 moves, Exxon 20 and XLE 15, unchanged. Moves fell from 63,744 to 58,591;
IVV now has none. The trading-before-moves results were rerun with the new
moves.


## 8-K filings for the 100 largest companies (December 31, 2026)

8-K filings now come in for the 100 largest companies, 19,434 since 2013,
with earnings releases (item 2.02) drawn as their own layer. The filing
lists for five companies picked at random (AbbVie, Microsoft, Boeing, Wells
Fargo and Lowe's) match the SEC's own company filing search for each
company exactly: none missing and none extra. BlackRock's filings before its
2024 reorganization sit under its old SEC number, which is now in the
company list. About 1,200 filings that list only exhibits are kept in the
files but not shown. `tieout.py` passes after the rebuild, and the viz
checker shows only its known warnings for Nvidia, Wells Fargo, Apple, Exxon
Mobil and IVV at 360 and 1100 pixels.


## Outside events, quote check (December 31, 2026)

The research behind the event fixes had read pages through a tool that
summarizes them, so its quotes were not exact copies. Each cited page was
then downloaded and every quoted line in the research notes was checked
against the page's text: 289 of 328 match word for word. Eleven pages
refused the download; any claim that rested only on one of them was
rewritten from a page that loaded or cut. The rest of the misses were
search snippets the notes already marked as unchecked, and small wording
differences. One finding moved a row: Nvidia's H20 blog post went up late
on July 14, 2025, not July 15. DeepSeek's row moved to the model's release
on January 20, 2025. 41 edits went into the three event files, the same
for Exxon Mobil and XLE.
