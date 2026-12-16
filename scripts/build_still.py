"""Still PNG of the viz's default view: one row of dots per member, one dot per trade.

Writes dist/ohio-house-trades.png, .csv and .meta.json (CHARTS.md, "Outputs").

Usage: python3 scripts/build_still.py
"""
import csv, os, sys, zlib
from datetime import date

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
import d4tp_chart_style as d4

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_delegation import MEMBERS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    summ = {r["member"]: r for r in csv.DictReader(open(f"{ROOT}/output/ohio_house_summary.csv"))}
    trades = list(csv.DictReader(open(f"{ROOT}/output/ohio_house_trades.csv")))
    flagged = {int(r["row_id"]) for r in csv.DictReader(open(f"{ROOT}/output/ohio_house_overlaps.csv"))}
    asof = max(t["filing_date"] for t in trades)
    d4.use()
    fig, ax = d4.figure(1600, 1000)
    names = [m[3] for m in MEMBERS]
    rows = []
    for k, name in enumerate(names):
        y = len(names) - 1 - k
        s = summ[name]
        for i, t in enumerate(trades):
            td = t["transaction_date"]
            if t["member"] != name or not td[:1].isdigit() or not (s["counted_from"] <= td <= asof):
                continue
            d = date.fromisoformat(td)
            x = d.year + (d.timetuple().tm_yday - 1) / 365.25
            jit = ((zlib.crc32((t["asset"] + td).encode()) % 1000) / 1000 - 0.5) * 0.45
            buy = t["transaction_type"] == "Purchase"
            col = d4.SERIES[0] if buy else d4.SERIES[1] if t["transaction_type"].startswith("Sale") else d4.CONTEXT
            ax.scatter([x], [y + jit], s=10, color=col, alpha=0.8, linewidths=0, zorder=2)
            if i in flagged:
                ax.scatter([x], [y + jit], s=55, facecolors="none", edgecolors=d4.SERIES[6], linewidths=1.2, zorder=3)
            rows.append({"date": td, "value": 1, "series": name, "type": t["transaction_type"],
                         "flagged": int(i in flagged)})
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([f"{n} ({m[4]})" for n, m in zip(reversed(names), reversed(MEMBERS))])
    ax.set_xlim(2013, 2027)
    ax.set_xticks(range(2013, 2027, 3))
    ax.set_ylim(-0.7, len(names) - 0.3)
    ax.grid(axis="y", visible=True); ax.grid(axis="x", visible=False)
    ax.tick_params(axis="y", length=0)
    # Legend as colored words above the plot. Kept out of the layout so the plot keeps its width;
    # each word starts after the measured width of the one before it.
    ax.set_title(" ", pad=34)   # reserves room above the plot for the legend line
    fig.canvas.draw()
    fig.set_layout_engine("none")
    r = fig.canvas.get_renderer()
    x0 = 0.0
    for word, slot in [("Purchases", 0), ("Sales", 1), ("Circled: committee overlap", 6)]:
        t = ax.text(x0, 1.025, word, color=d4.SERIES_TEXT[slot], transform=ax.transAxes,
                    fontsize=d4.LABEL_PT, fontweight=600)
        t.set_in_layout(False)
        bb = t.get_window_extent(renderer=r).transformed(ax.transAxes.inverted())
        x0 = bb.x1 + 0.03
    out = f"{ROOT}/dist/ohio-house-trades"
    d4.save(fig, out + ".png")
    with open(out + ".csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    nflag = len(flagged)
    d4.write_meta(out, title="Ohio House members' disclosed trades",
                  caption="Each dot is one reported trade, January 2013 to December 2026.",
                  source="House Clerk financial disclosures; SEC; congress-legislators",
                  alt=(f"Dot chart of {len(rows):,} trades reported by Ohio's 15 House members from 2013 to 2026. "
                       f"Most trading is by Taylor, Landsman, Miller, Turner, Carey and Joyce; Brown reported none. "
                       f"{nflag} trades are circled as being in an industry one of the member's committees oversees."),
                  width="wide", data_through=asof, cadence="As filed")
    print("wrote", out + ".png")


if __name__ == "__main__":
    main()
