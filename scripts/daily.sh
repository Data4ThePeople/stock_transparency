#!/bin/zsh
# Unattended daily update, run by launchd every morning at 7:30 (org.data4thepeople.stock-transparency-daily).
#   1. New House and Senate filings (electronic and scanned), committee seats and SEC matches.
#   2. New prices for every stock and ETF in the company view.
#   3. Rebuild the page, then run the tie-out. Push only if the tie-out has no failures.
# Failures show a macOS alert box; details are in logs/daily.log. A run that changes nothing
# pushes nothing.
set -u
ROOT="${0:A:h:h}"
PY=/usr/bin/python3
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"   # launchd has no ~/.local/bin, where gh lives
LOG="$ROOT/logs/daily.log"
mkdir -p "$ROOT/logs"
exec >>"$LOG" 2>&1
cd "$ROOT" || exit 1
echo "\n=== $(date '+%Y-%m-%d %H:%M %Z') ==="

alert() {
  b=$(osascript -e "display alert \"$1\" message \"$2\" buttons {\"Open log\", \"OK\"} default button \"OK\" giving up after 86400" 2>/dev/null)
  [[ "$b" == *"Open log"* ]] && open -e "$LOG"
}
fail() {
  echo "FAILED: $1"
  # Put generated files back to the last commit, so a half-built page is never left behind
  git checkout -q -- data output dist 2>/dev/null
  alert "Congress trades daily update failed" "$1. Nothing was pushed. Details in logs/daily.log."
  exit 1
}
step() { local name=$1; shift; echo "--- $name"; "$@" || fail "$name step"; }

# Work in progress (edits not yet committed) is never overwritten: skip the day instead
if ! git diff --quiet || ! git diff --cached --quiet; then
  fail "uncommitted changes in the project folder ($(git diff --name-only | head -3 | tr '\n' ' '))"
fi
git pull -q --rebase || fail "git pull"

# Sources that change: this year's and last year's House filing index, the member lists,
# the SEC ticker list, Nvidia's SEC filing index and the Senate search results
Y=$(date +%Y)
for y in $((Y - 1)) $Y; do
  if curl -sfL --retry 3 -A "Mozilla/5.0" -o "data/raw/${y}FD.zip.new" "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/${y}FD.zip"; then
    mv "data/raw/${y}FD.zip.new" "data/raw/${y}FD.zip"
  else
    rm -f "data/raw/${y}FD.zip.new"
    if [[ ! -f "data/raw/${y}FD.zip" ]]; then
      # Early in January the House has not posted the new year's index yet; carry on without it
      [[ $y == $Y ]] && echo "House filing index for $y not posted yet" || fail "House filing index for $y"
    fi
  fi
done
for f in legislators-current legislators-historical; do
  curl -sfL --retry 3 -o "data/committees/$f.yaml.new" "https://raw.githubusercontent.com/unitedstates/congress-legislators/main/$f.yaml" \
    && mv "data/committees/$f.yaml.new" "data/committees/$f.yaml" || fail "member list ($f)"
done
# The SEC ticker list: a fresh copy, kept only if the download works
/usr/bin/python3 - <<'EOF2' || fail "SEC ticker list"
import os, sys
sys.path.insert(0, "scripts"); import fetch_sectors as fs; fs.load_env(fs.ROOT)
p = "data/sectors/company_tickers.json"
ua = f"Data4ThePeople research {fs.get_key('D4TP_CONTACT_EMAIL')}"
if fs.get("https://www.sec.gov/files/company_tickers.json", p + ".new", ua) and os.path.getsize(p + ".new") > 100000:
    os.replace(p + ".new", p)
elif not os.path.exists(p):
    sys.exit(1)
EOF2
rm -f data/national/senate_html/search_*.json

step "member roster" $PY scripts/national/roster.py
step "House filings" $PY scripts/national/house_fetch.py
step "Senate filings" $PY scripts/national/senate_fetch.py
step "scanned filings" $PY scripts/national/scan_new.py
step "committee seats" $PY scripts/national/committees.py
step "trade list" $PY scripts/national/build.py
step "SEC industries" $PY scripts/fetch_sectors.py output/national/trades.csv.gz data/sectors/stock_sic_national.csv
step "committee flags" $PY scripts/national/flags.py
step "company list" $PY scripts/company/universe.py
step "prices" $PY scripts/company/fetch_prices.py --daily
step "8-K filings" $PY scripts/company/fetch_8k.py --refresh
step "company view" $PY scripts/company/build_company.py
step "page" $PY scripts/national/build_viz.py
step "still picture" $PY scripts/national/build_still.py

echo "--- tie-out"
tie=$($PY scripts/national/tieout.py 2>&1); echo "$tie" | grep -v "^PASS"
echo "$tie" | grep -q "^FAILURES: 0$" || fail "tie-out found differences"
step "trading before moves" $PY scripts/company/before_moves.py

if git diff --quiet -- data output dist && [[ -z "$(git ls-files --others --exclude-standard data output dist)" ]]; then
  echo "no changes"; exit 0
fi
[[ -n "${NO_PUSH:-}" ]] && { echo "NO_PUSH set: changes left uncommitted for review"; exit 0; }
asof=$($PY -c "import csv; print(max(f['filing_date'] for f in csv.DictReader(open('output/national/filings.csv'))))")
git add -A data output dist || fail "git add"
git commit -q -m "Daily update $(date +%F): filings through $asof, prices through the last close

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" || fail "git commit"
git push -q || fail "git push"
echo "pushed: filings through $asof"
exit 0
