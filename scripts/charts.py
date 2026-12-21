"""Stage 5: charts. Each figure states its own source."""
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.text import Text
from scipy import stats

from analyse import OUTCOMES, load
from common import CHARTS, NAMES, RESULTS

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
COLOR = {"AZE": "#257de0", "KAZ": "#f47230", "NOR": "#00b894"}
BLUE, ORANGE = COLOR["AZE"], COLOR["KAZ"]
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.7,
    "axes.axisbelow": True, "axes.titlesize": 10.5, "axes.titlelocation": "left", "axes.titlecolor": INK,
    "lines.linewidth": 2, "text.color": INK, "legend.frameon": False, "savefig.dpi": 180})


def years(s):
    return re.sub(r"(\d{4})-(\d{4})", r"\1–\2", s)


def finish(fig, name, title, source):
    h = fig.get_figheight()
    title, source = years(title), years(source)
    for t in fig.findobj(Text):
        if re.search(r"\d{4}-\d{4}", t.get_text()):
            t.set_text(years(t.get_text()))
    fig.text(0.01, 1 - 0.1 / h, title, ha="left", va="top", fontsize=13, fontweight="bold").set_in_layout(False)
    fig.text(0.01, 0.06 / h, "Source: " + source, fontsize=7.5, color=MUTED, va="bottom").set_in_layout(False)
    fig.tight_layout(rect=(0, 0.28 / h, 1, 1 - 0.42 / h))
    fig.savefig(CHARTS / name)
    plt.close(fig)


def main():
    CHARTS.mkdir(exist_ok=True)
    p = load()
    a = p.loc["AZE"]

    fig, (x1, x2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    s = a.loc[2000:2025]
    x1.plot(s.index, s.brent_real, color=INK)
    x1.set(title="Real Brent oil price (2010 US$ per barrel)", ylim=(0, None))
    x2.plot(s.index, s.oilgas_gdp_share, color=BLUE)
    x2.set(title="Oil-gas sector share of Azerbaijan's GDP (%)", ylim=(0, 66))
    for yr in (2007, 2025):
        x2.annotate(f"{s.oilgas_gdp_share[yr]:.0f}%", (yr, s.oilgas_gdp_share[yr]), xytext=(0, 7),
                    textcoords="offset points", ha="center")
    finish(fig, "01_oil_price_and_gdp_share.png", "The oil-gas share of GDP peaked in 2007 and still moves with prices",
           "World Bank Pink Sheet; State Statistical Committee of Azerbaijan. 2025 GDP is preliminary.")

    fig, ax = plt.subplots(figsize=(8, 4.6))
    s = a.loc[2001:2025]
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.plot(s.index, s.oilgas_growth, color=ORANGE, label="Oil-gas sector")
    ax.plot(s.index, s.nonoil_growth, color=BLUE, label="Non-oil sector")
    ax.set_ylabel("Real growth (%)")
    ax.legend(loc="upper right")
    finish(fig, "02_sector_growth.png", "The 2005-2007 boom was a surge in oil and gas output",
           "State Statistical Committee of Azerbaijan. 2025 is preliminary.")

    fig, ax = plt.subplots(figsize=(8, 4.6))
    for c, name in NAMES.items():
        s = p.loc[c].fuel_export_share.loc[2000:2025]
        ax.plot(s.index, s, color=COLOR[c], label=name)
        ax.annotate(f"{name} {s[2025]:.0f}%", (2025, s[2025]), xytext=(6, 0), textcoords="offset points", va="center")
    ax.set(ylim=(0, 100), xlim=(2000, 2030), xticks=range(2000, 2026, 5), ylabel="% of merchandise exports")
    finish(fig, "03_fuel_export_share.png", "Azerbaijan's exports are the most concentrated in fuels",
           "World Bank, World Development Indicators (TX.VAL.FUEL.ZS.UN).")

    fig, axes = plt.subplots(2, 3, figsize=(10, 6.6))
    boom = [2005, 2006, 2007]
    for ax, (v, label) in zip(axes.flat, OUTCOMES.items()):
        d = a.loc[2001:2025, ["d_oil", v]].dropna()
        ax.scatter(d.d_oil, d[v], s=34, color=BLUE, edgecolor="white", linewidth=1)
        b = d.loc[boom]
        ax.scatter(b.d_oil, b[v], s=34, color=ORANGE, edgecolor="white", linewidth=1)
        fit = stats.linregress(d.d_oil, d[v])
        xs = np.array([d.d_oil.min(), d.d_oil.max()])
        ax.plot(xs, fit.intercept + fit.slope * xs, color=MUTED, lw=1.3)
        ax.set_title(f"{label}\nr = {fit.rvalue:.2f}, n = {len(d)}", fontsize=9.5)
        ax.set_xlabel("Change in real Brent (log pts)", fontsize=8.5)
    ax = axes.flat[-1]
    ax.axis("off")
    ax.scatter([0.05], [0.75], s=40, color=BLUE)
    ax.scatter([0.05], [0.6], s=40, color=ORANGE)
    ax.text(0.12, 0.75, "Other years", va="center")
    ax.text(0.12, 0.6, "2005-2007 output boom", va="center")
    ax.text(0.03, 0.25, "Same-year association only.\nCorrelation does not show causation.", color=MUTED, fontsize=9)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    finish(fig, "04_oil_price_scatter.png", "Azerbaijan: exports track oil prices closely, growth much less so",
           "World Bank; IMF WEO; State Statistical Committee of Azerbaijan. 2001-2025.")

    r = pd.read_csv(RESULTS / "regressions.csv").query("spec == 'baseline' and sample == '2008-2025'")
    shown = {k: OUTCOMES[k] for k in ("gdp_growth", "nonoil_growth_cmp", "d_gov_revenue", "inflation")}
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.4), sharey=True)
    for ax, (v, label) in zip(axes, shown.items()):
        ax.axvline(0, color=MUTED, lw=0.8)
        for i, c in enumerate(reversed(NAMES)):
            k = r[(r.country == c) & (r.outcome == v)].iloc[0]
            ax.plot([k.two_year_low, k.two_year_high], [i, i], color=COLOR[c])
            ax.scatter([k.two_year_per10], [i], s=55, color=COLOR[c], edgecolor="white", zorder=3)
        ax.set_title(label.replace(" (", "\n("), fontsize=9.5)
        ax.set(yticks=range(3), yticklabels=[NAMES[c] for c in reversed(NAMES)], ylim=(-0.6, 2.6))
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("pp per 10% oil price rise", fontsize=8.5)
    finish(fig, "05_oil_price_coefficients.png",
           "Two-year association with a 10% oil price rise, 2008-2025 (dot) and 95% interval (line)",
           "Own regressions (results/regressions.csv) on World Bank, IMF and national data. Association, not causation.")

    fig, (x1, x2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    s = a.loc[2009:2025]
    x1.bar(s.index, s.sofaz_budget_share, color=BLUE, width=0.7)
    x1.set_title("Oil Fund transfer as share of state budget revenue (%)")
    x1.set(ylim=(0, 68), xticks=range(2009, 2026, 2))
    x2.bar(s.index, s.nonoil_balance, color=ORANGE, width=0.7)
    x2.set_title("Non-oil fiscal balance (% of non-oil GDP)")
    for yr in (2013, 2022, 2025):
        x1.annotate(f"{s.sofaz_budget_share[yr]:.0f}", (yr, s.sofaz_budget_share[yr]), xytext=(0, 3),
                    textcoords="offset points", ha="center")
    for yr in (2010, 2012, 2025):
        x2.annotate(f"{s.nonoil_balance[yr]:.0f}", (yr, s.nonoil_balance[yr]), xytext=(0, -12),
                    textcoords="offset points", ha="center")
    x2.set_ylim(s.nonoil_balance.min() * 1.15, 0)
    finish(fig, "06_fiscal_dependence.png", "The budget relies less on oil money than in 2013, but still heavily",
           "SOFAZ annual statements; State Statistical Committee; IMF Regional Economic Outlook (may include estimates).")

    fig, axes = plt.subplots(1, 3, figsize=(11, 4), sharex=True)
    for c, name in NAMES.items():
        d = p.loc[c].loc[2012:2025]
        axes[0].plot(d.index, d.gdp_growth, color=COLOR[c], label=name)
        axes[1].plot(d.index, d.inflation, color=COLOR[c])
        axes[2].plot(d.index, 100 * d.fx[2014] / d.fx, color=COLOR[c])
    for ax, t in zip(axes, ("Real GDP growth (%)", "Consumer price inflation (%)",
                            "Currency value against US$ (2014 = 100)")):
        ax.axvspan(2014, 2016, color="#f3f3f3", zorder=0)
        ax.set_title(t)
        ax.set_xticks(range(2012, 2026, 4))
    axes[0].axhline(0, color=MUTED, lw=0.8)
    axes[0].legend(loc="lower right", fontsize=8.5)
    axes[2].set_ylim(0, None)
    finish(fig, "07_oil_shock_comparison.png", "After the 2014-2016 oil price fall (shaded), all three currencies weakened",
           "World Bank, World Development Indicators.")
    q = pd.read_csv(RESULTS / "quarterly.csv")
    q = q[q["sample"] == "2002-2025"]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4), sharey=True)
    for ax, (v, title, color) in zip(axes, (("oil", "All price changes", BLUE), ("down", "Price falls only", ORANGE),
                                            ("up", "Price rises only", COLOR["NOR"]))):
        d = q[q.price == v]
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.fill_between(d.quarters_after, d.low, d.high, color=color, alpha=0.18, lw=0)
        ax.plot(d.quarters_after, d.estimate, color=color)
        ax.set(title=title, xticks=range(0, 13, 2))
        ax.set_xlabel("Quarters after the change", fontsize=8.5)
    axes[0].set_ylabel("Percentage points per 10-point change")
    finish(fig, "08_quarterly_response.png", "Quarterly non-mining growth moves with oil prices for about a year",
           "Own estimates (results/quarterly.csv) on State Statistical Committee and World Bank data, 2002-2025. Shading: 95% "
           "interval. For falls, a positive value means weaker growth.")

    fig, (x1, x2) = plt.subplots(2, 1, figsize=(8, 6.4), sharex=True)
    s = a.loc[2006:2025]
    x1.plot(s.index, s.g_spending, color=ORANGE, label="Real state budget spending (log pts)")
    x1.plot(s.index, s.nonoil_growth, color=BLUE, label="Non-oil GDP (%)")
    x1.set_title("Growth of public spending and non-oil GDP")
    x2.plot(s.index, s.nontradable_growth, color=BLUE, label="Non-tradable: construction and services")
    x2.plot(s.index, s.tradable_growth, color=COLOR["NOR"], label="Tradable: agriculture and manufacturing")
    x2.set_title("Real growth of non-tradable and tradable non-oil output (%)")
    for ax in (x1, x2):
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.legend(loc="upper right", fontsize=8.5)
        ax.set_xticks(range(2006, 2026, 3))
    finish(fig, "09_spending_and_sectors.png", "Azerbaijan: public spending, non-oil growth and its two main parts",
           "State Statistical Committee of Azerbaijan; World Bank (consumer prices); own calculations. 2025 is preliminary.")
    print("charts ready")


if __name__ == "__main__":
    main()
