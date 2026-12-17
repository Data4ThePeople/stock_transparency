"""Still PNG for dist/congress/index.html: the 15 members with the most trades reported while in
office since 2013, with the flagged trades shown in their own color.

Writes dist/congress/congress-trades.png, .csv and .meta.json (CHARTS.md, "Outputs").

Usage: python3 scripts/national/build_still.py
"""
import csv, os, sys
from collections import Counter

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
import d4tp_chart_style as d4

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/output/national"
TOP = 15


def main():
    summ = list(csv.DictReader(open(f"{OUT}/members.csv")))
    flagged = Counter()
    seen = set()
    for o in csv.DictReader(open(f"{OUT}/overlaps.csv")):
        if o["row_id"] not in seen:
            seen.add(o["row_id"]); flagged[o["bioguide"]] += 1
    asof = max(f["filing_date"] for f in csv.DictReader(open(f"{OUT}/filings.csv")))
    top = sorted(summ, key=lambda s: -int(s["trades"]))[:TOP]
    total = sum(int(s["trades"]) for s in summ)

    d4.use()
    fig, ax = d4.figure(1600, 1000)
    labels, rows = [], []
    for k, s in enumerate(top):
        y = TOP - 1 - k
        n, f = int(s["trades"]), flagged[s["bioguide"]]
        ax.barh(y, n - f, color=d4.SERIES[0], height=0.7, zorder=2)
        ax.barh(y, f, left=n - f, color=d4.SERIES[6], height=0.7, zorder=2)
        ax.text(n, y, f"  {n:,}", va="center", fontsize=d4.LABEL_PT - 2, color=d4.TEXT)
        where = f"{s['state']} senator" if s["chamber"] == "Senate" else f"{s['state']}-{'AL' if s['district'] == '0' else s['district']}"
        if s["current"] != "True":
            where += ", former"
        labels.append((y, f"{s['name']} ({s['party']}, {where})"))
        rows.append({"member": s["name"], "party": s["party"], "state": s["state"], "chamber": s["chamber"],
                     "trades": n, "flagged": f})
    ax.set_yticks([y for y, _ in labels]); ax.set_yticklabels([l for _, l in labels])
    ax.set_ylim(-0.7, TOP - 0.3)
    ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, max(int(s["trades"]) for s in top) * 1.12)
    ax.xaxis.set_major_formatter(lambda v, _: f"{int(v):,}")
    from matplotlib.ticker import MaxNLocator
    ax.xaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 5, 10]))   # room for 5-digit labels
    ax.set_title(" ", pad=34)
    fig.canvas.draw()
    fig.set_layout_engine("none")
    r = fig.canvas.get_renderer()
    x0 = 0.0
    for word, slot in [("Trades", 0), ("Committee overlap", 6)]:
        t = ax.text(x0, 1.025, word, color=d4.SERIES_TEXT[slot], transform=ax.transAxes,
                    fontsize=d4.LABEL_PT, fontweight=600)
        t.set_in_layout(False)
        bb = t.get_window_extent(renderer=r).transformed(ax.transAxes.inverted())
        x0 = bb.x1 + 0.03
    out = f"{ROOT}/dist/congress/congress-trades"
    d4.save(fig, out + ".png")
    with open(out + ".csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    t25 = sum(r["trades"] for r in rows)
    lead = rows[0]
    d4.write_meta(out, title="Members of Congress with the most disclosed trades",
                  caption=f"Trades reported while in office, January 2013 to {asof[:4]}. The {TOP} members with the most.",
                  source="House Clerk; Senate Office of Public Records; SEC; congress-legislators",
                  alt=(f"Bar chart of the {TOP} members of the 119th Congress with the most trades reported while in "
                       f"office since 2013. {lead['member']} has the most, {lead['trades']:,}. Together the {TOP} "
                       f"account for {t25:,} of {total:,} trades, or {round(100 * t25 / total)}%. The part of each bar "
                       f"in a second color is trades in an industry one of the member's committees oversaw at the time."),
                  width="wide", data_through=asof, cadence="As filed")
    print("wrote", out + ".png")


if __name__ == "__main__":
    main()
