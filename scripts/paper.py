"""Stage 6: build report/paper.md from report/source/paper.md, and write data/SOURCES.md.

{{expression}} in the source text is evaluated with the names defined in main(), so every statistic comes from
the result files. @key is a citation: "@key find" -> "Author (year) find"; "(@key)" -> "(Author, year)".
"""
import json
import re

import pandas as pd

from analyse import load
from common import CLEAN, NAMES, RAW, REPORT, RESULTS, ROOT

SOURCE = REPORT / "source"
DASH = r"(?<=\d)-(?=\d)"
FULL, LATE, FQ = "2001-2025", "2008-2025", "2002-2025"
NO, CPI = "nonoil_growth_cmp", "CPI-deflated spending"
LABELS = {"d_exports": "Export value growth (log pts)", NO: "Non-oil GDP growth (pp)", "gdp_growth": "GDP growth (pp)",
          "d_gov_revenue": "Change in revenue/GDP (pp)", "inflation": "Inflation (pp)"}
MORE = {**LABELS, "g_spending": "Real budget spending growth", "g_revenue": "Real budget revenue growth",
        "g_transfer": "Real SOFAZ transfer growth", "g_other_revenue": "Real other budget revenue growth",
        "nonoil_growth": "Non-oil GDP growth (pp)", "tradable_growth": "Tradable non-oil growth (pp)",
        "nontradable_growth": "Non-tradable growth (pp)"}


def f0(x):
    return f"{x:.0f}".replace("-0", "0") if round(x) == 0 else f"{x:.0f}"


def f1(x):
    return "0.0" if f"{x:.1f}" == "-0.0" else f"{x:.1f}"


def f2(x):
    return "0.00" if f"{x:.2f}" == "-0.00" else f"{x:.2f}"


def pv(x):
    return "<0.001" if x < 0.001 else f"{x:.3f}"


def ci(e, low, high, f=f1):
    return f"{f(e)} [{f(low)}, {f(high)}]"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def write_sources():
    m = pd.read_csv(RAW / "manifest.csv")
    lines = ["# Data sources", "", "Generated from `data/raw/manifest.csv`, which also holds a SHA-256 checksum for each file.", "",
             "| Raw file | Publisher | Content | Page | Download | Retrieved (UTC) |", "|---|---|---|---|---|---|"]
    lines += [f"| `{r.file}` | {r.publisher} | {r.description} | [page]({r.source_page}) | [file]({r.download_url}) | {r.retrieved_utc} |"
              for r in m.itertuples()]
    lines += ["", "`ssb_09189.json` was requested by POST; the query is `SSB_QUERY` in `scripts/collect.py`."]
    (ROOT / "data" / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    def read(name, *index):
        t = pd.read_csv(RESULTS / f"{name}.csv")
        return t.set_index(list(index)).sort_index() if index else t

    p = load()
    a = p.loc["AZE"]
    reg = read("regressions", "country", "outcome", "sample", "spec")
    cor = read("correlations", "country", "outcome", "oil_lag_years")
    dep = read("dependence", "country", "variable")
    dif = read("country_differences", "outcome", "minus", "sample", "spec")
    boo = read("bootstrap", "country", "outcome", "sample")
    loo = read("leave_one_out", "outcome", "sample")
    ep = read("episodes", "episode", "country")
    link = read("links")
    med = read("mediation", "spending_measure", "sample")
    asy = read("asymmetry", "country", "outcome", "sample", "check")
    chk = read("checks", "check", "sample")
    qua = read("quarterly", "sample", "price", "quarters_after")
    qdiff = qua.xs("up", level="price").difference_p
    buf = json.loads((RESULTS / "buffers.json").read_text())

    def R(c, y, s=LATE, spec="baseline"):
        r = reg.loc[(c, y, s, spec)]
        return ci(r.two_year_per10, r.two_year_low, r.two_year_high)

    def same(y, s):
        r = reg.loc[("AZE", y, s, "baseline")]
        return f"{f1(r.same_year_per10)} (p = {pv(r.same_year_p)})"

    def K(name, s):
        r = chk.loc[(name, s)]
        return ci(r.estimate, r.low, r.high)

    def L(y, driver, s=LATE):
        r = link[(link.outcome == y) & (link.driver == driver) & (link["sample"] == s)].iloc[0]
        return ci(r.estimate, r.low, r.high)

    def M(name, s):
        r = med.loc[(name, s)]
        return ci(r.through_spending, r.through_low, r.through_high)

    def B(c, y, s=LATE):
        r = boo.loc[(c, y, s)]
        return f"[{f1(r.low)}, {f1(r.high)}]"

    def Q(s, price, h):
        r = qua.loc[(s, price, h)]
        return ci(r.estimate, r.low, r.high)

    def cell(c, v, col):
        return f1(dep.loc[(c, v), col]) if (c, v) in dep.index else "n/a"

    q = pd.read_csv(CLEAN / "quarterly.csv").groupby("year").nonmining_va.sum(min_count=4)
    qg = pd.concat([100 * (q / q.shift() - 1), a.nonoil_growth], axis=1).dropna()
    qcorr, qgap = qg.corr().iloc[0, 1], (qg.iloc[:, 0] - qg.iloc[:, 1]).abs().max()
    n_down = int((a.oilgas_growth.loc[2011:2025] < 0).sum())
    falls = pd.concat([asy.loc[("AZE", NO, s)].falls for s in (FULL, LATE)])
    falls_min, falls_max = falls.min(), falls.max()
    names = list(NAMES)

    T_dep = table(["Indicator", *NAMES.values(), "Year"], [
        [label, *(cell(c, v, "latest") for c in names), year] for v, label, year in [
            ("oilgas_gdp_share", "Oil-gas sector, % of GDP (a)", 2025), ("fuel_export_share", "Fuels, % of goods exports", 2025),
            ("rents", "Oil and gas rents, % of GDP", 2021), ("nonoil_balance", "Non-oil fiscal balance, % of non-oil GDP", 2025),
            ("gov_revenue", "Government revenue, % of GDP", 2025)]] + [
        [label + ", standard deviation", *(cell(c, v, "sd_2008_2025") for c in names), LATE] for v, label in [
            ("gdp_growth", "GDP growth"), (NO, "Non-oil growth"), ("inflation", "Inflation")]])
    T_reg = table(["Outcome", FULL, LATE, LATE + ", controlling for world growth"],
                  [[t, R("AZE", y, FULL), R("AZE", y), R("AZE", y, LATE, "with world growth")] for y, t in LABELS.items()])
    T_cmp = table(["Outcome", *NAMES.values()], [[t, *(R(c, y) for c in names)] for y, t in LABELS.items()])
    T_world = table(["Outcome", *NAMES.values()],
                    [[t, *(R(c, y, LATE, "with world growth") for c in names)] for y, t in LABELS.items()])
    T_diff = table(["Compared with", "Sample", "Control", "Difference", "p", "Holm-adjusted p"], [
        [NAMES[c], s, "none" if spec == "baseline" else "world growth", ci(r.estimate, r.low, r.high), pv(r.p), pv(r.p_holm)]
        for c in ("NOR", "KAZ") for s in (FULL, LATE) for spec in ("baseline", "with world growth")
        for r in [dif.loc[(NO, c, s, spec)]]])
    T_ep = table(["Period", "Country", "Real Brent, %", "Exports in US$, %", "Mean GDP growth", "Mean non-oil growth",
                  "Currency vs US$, %", "Peak inflation"], [
        [e, NAMES[c], f0(r.brent_real_pct), f0(r.exports_usd_pct), f1(r.mean_gdp_growth), f1(r.mean_nonoil_growth),
         f0(r.currency_vs_usd_pct), f1(r.peak_inflation)] for (e, c), r in ep.iterrows()])
    T_links = table(["Outcome", "Driver", "Sample", "Estimate", "p", "n"], [
        [MORE[r.outcome], r.driver, r["sample"], ci(r.estimate, r.low, r.high), pv(r.p), r.n]
        for _, r in link.iterrows() if "tradable" not in r.outcome])

    def asym_row(c, y, s, check, first):
        r = asy.loc[(c, y, s, check)]
        return [*first, s, ci(r.rises, r.rises_low, r.rises_high), ci(r.falls, r.falls_low, r.falls_high), pv(r.difference_p)]

    T_asym = table(["Country", "Sample", "Rises", "Falls", "p, equal"],
                   [asym_row(c, NO, s, "baseline", [NAMES[c]]) for c in names for s in (FULL, LATE)])
    T_asym_all = table(["Outcome", "Check", "Sample", "Rises", "Falls", "p, equal"], [
        asym_row("AZE", y, s, k, [MORE[y], k]) for c, y, s, k in pd.read_csv(RESULTS / "asymmetry.csv")[
            ["country", "outcome", "sample", "check"]].itertuples(index=False) if c == "AZE"])
    T_corr = table(["Outcome", *NAMES.values(), "Holm p, Azerbaijan"], [
        [t, *(ci(r.pearson_r, r.ci_low, r.ci_high, f2) for c in names for r in [cor.loc[(c, y, 0)]]),
         pv(cor.loc[("AZE", y, 0)].p_holm)] for y, t in LABELS.items()])
    adf = read("stationarity", "country", "series")
    T_adf = table(["Series", *(f"{n}, statistic (p)" for n in NAMES.values())], [
        [t, *(f"{f2(adf.loc[(c, y)].adf_stat)} ({pv(adf.loc[(c, y)].p)})" for c in names)]
        for y, t in {**LABELS, "d_oil": "Oil price change"}.items()])
    T_quarter = table(["Quarters after", "All changes, 2002-2025", "All changes, 2002-2018", "Rises, 2002-2025",
                       "Falls, 2002-2025", "Falls, without 2020-2021", "p, equal, 2002-2025"], [
        [h, Q(FQ, "oil", h), Q("2002-2018", "oil", h), Q(FQ, "up", h), Q(FQ, "down", h), Q("2002-2025*", "down", h),
         pv(qdiff.loc[(FQ, h)])] for h in range(13)])
    T_med = table(["Spending measure", "Sample", "Total", "Remaining", "Accounted for by spending", "n"], [
        [m, s, f1(r.total), ci(r.remaining, r.remaining_low, r.remaining_high),
         ci(r.through_spending, r.through_low, r.through_high), int(r.n)]
        for m, s in pd.read_csv(RESULTS / "mediation.csv")[["spending_measure", "sample"]].itertuples(index=False)
        for r in [med.loc[(m, s)]]])
    T_boot = table(["Azerbaijan: outcome", "Sample", "Newey-West", "Bootstrap interval", "Range when one year is dropped"], [
        [t, s, R("AZE", y, s), B("AZE", y, s), f"{f1(loo.loc[(y, s)]['min'])} to {f1(loo.loc[(y, s)]['max'])}"]
        for y, t in LABELS.items() for s in (FULL, LATE)])
    nice = {"gdp_growth": "GDP growth (World Bank)", "inflation": "Inflation (World Bank)", "nonoil_growth": "Non-oil growth (national)",
            "fuel_export_share": "Fuel export share (World Bank)", "gdp_growth_imf": "IMF", "gdp_growth_national": "national office",
            "inflation_imf": "IMF", "nonoil_growth_imf": "IMF", "fuel_share_official": "national office"}
    T_sources = table(["Country", "Series", "Compared with", "Largest gap (pp)", "Year"], [
        [NAMES[r.country], nice[r.series], nice[r.compared_with], f1(r.largest_gap), r.year] for r in read("source_check").itertuples()])
    T_vars = table(["Variable", "Definition", "Source", "Years used"], [
        ["Oil price", "Brent, annual average, constant 2010 US$; log change", "World Bank Pink Sheet", "2000-2025"],
        ["Oil price, quarterly", "Brent, average of monthly nominal prices; year-on-year log change", "World Bank Pink Sheet", "2001-2025"],
        ["GDP growth, inflation, exports, exchange rate", "Annual; exports are goods in current US$", "World Bank WDI", "2000-2025"],
        ["Fuel export share; oil and gas rents", "% of goods exports; % of GDP", "World Bank WDI", "to 2025; rents to 2021"],
        ["World growth", "Real GDP growth, world", "World Bank WDI", "2001-2025"],
        ["Non-oil growth", "Azerbaijan: non oil-gas sector. Norway: Mainland Norway. Kazakhstan: IMF non-oil GDP",
         "State Statistical Committee; Statistics Norway; IMF Regional Economic Outlook", "2001-2025"],
        ["Government revenue", "General government, % of GDP. Azerbaijan's series jumps in 2001-2003 and 2008", "IMF WEO", "2000-2025"],
        ["Non-oil fiscal balance", "% of non-oil GDP. This is the overall balance, not the primary balance in the fiscal rule", "IMF Regional Economic Outlook", "2001-2025"],
        ["State budget revenue and spending", "Million manat; log growth less CPI inflation", "State Statistical Committee", "1999-2025"],
        ["SOFAZ transfer", "Transfer to the state budget, million manat", "SOFAZ annual statements", "2009-2025"],
        ["Tradable growth", "Agriculture and manufacturing, volume indices weighted by previous-year value added", "State Statistical Committee; own calculation", "2006-2025"],
        ["Non-tradable growth", "Construction and services, same method. Mining and utilities are in neither group", "State Statistical Committee; own calculation", "2006-2025"],
        ["Quarterly non-mining output", "Sum of value added in all activities except mining, 2005 prices", "State Statistical Committee; own calculation", "2001-2025"]])

    refs = json.loads((SOURCE / "references.json").read_text(encoding="utf-8"))
    n_refs = len(refs)
    REFERENCES = "\n".join(f"- {re.sub(DASH, '–', v['text'])} <{v['url']}> *Read: {v['read']}.*"
                           for v in sorted(refs.values(), key=lambda v: v["text"].lower()))
    text = (SOURCE / "paper.md").read_text(encoding="utf-8")
    used = set(re.findall(r"@([a-z]+\d{4})", text))
    assert used == set(refs), f"citation mismatch: {used ^ set(refs)}"
    text = re.sub(r"\(@([a-z]+\d{4})\)", lambda m: f"([{refs[m[1]]['cite']}, {refs[m[1]]['year']}]({refs[m[1]]['url']}))", text)
    text = re.sub(r"@([a-z]+\d{4})", lambda m: f"{refs[m[1]]['cite']} ([{refs[m[1]]['year']}]({refs[m[1]]['url']}))", text)
    scope = {**globals(), **locals()}
    text = re.sub(r"\{\{(.+?)\}\}", lambda m: str(eval(m[1], scope)), text)  # our own template, not outside input
    text = re.sub(r"(?<![\w/.–-])((?:19|20)\d\d)-((?:19|20)\d\d)(?![\w-])", r"\1–\2", text)  # year ranges
    (REPORT / "paper.md").write_text(text, encoding="utf-8", newline="\n")
    write_sources()
    print(f"paper ready: {n_refs} references, all cited; {len(text.split())} words")


if __name__ == "__main__":
    main()
