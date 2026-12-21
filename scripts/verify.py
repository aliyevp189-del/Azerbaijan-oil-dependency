"""Checks on the finished pipeline. Fails loudly if something does not add up."""
import hashlib
import re

import numpy as np
import pandas as pd

from analyse import load
from common import CHARTS, CLEAN, LAST_YEAR, RAW, REPORT, RESULTS


def main():
    p = load()
    a = p.loc["AZE"]
    done = []

    def check(name, ok):
        assert ok, "FAILED: " + name
        done.append(name)

    m = pd.read_csv(RAW / "manifest.csv")
    check("raw files match their checksums",
          all(hashlib.sha256((RAW / r.file).read_bytes()).hexdigest() == r.sha256 for r in m.itertuples()))
    check("every raw file has a source URL", m.source_page.str.startswith("https://").all() and m.download_url.notna().all())

    long = pd.read_csv(CLEAN / "data_long.csv")
    check("no forecast years", long.year.max() == LAST_YEAR)
    check("no duplicate observations", not long.duplicated(["country", "year", "variable"]).any())

    parts = (a.oilgas_azn + a.nonoil_azn + a.nettax_azn - a.gdp_azn).dropna().abs() / a.gdp_azn
    check("Azerbaijan sector values add up to GDP (within 0.1%)", len(parts.dropna()) == 26 and parts.max() < 0.001)
    check("official and World Bank fuel export shares agree within 1 pp",
          (a.fuel_share_official - a.fuel_export_share).abs().max() < 1)
    check("World Bank and official export totals agree within 1% (2019-2025; earlier gaps are reported)",
          a.export_gap.loc[2019:2025].abs().max() < 1)

    # Recompute one headline coefficient without statsmodels
    d = a.loc[2008:2025, ["nonoil_growth_cmp", "d_oil", "d_oil_lag"]]
    beta = np.linalg.lstsq(np.column_stack([np.ones(len(d)), d.d_oil, d.d_oil_lag]), d.nonoil_growth_cmp, rcond=None)[0]
    r = pd.read_csv(RESULTS / "regressions.csv").query(
        "country == 'AZE' and outcome == 'nonoil_growth_cmp' and sample == '2008-2025' and spec == 'baseline'").iloc[0]
    check("headline coefficient recomputed independently", abs(10 * (beta[1] + beta[2]) - r.two_year_per10) < 1e-3)

    text = (REPORT / "paper.md").read_text(encoding="utf-8")
    check("stationarity wording: ADF does not reject for Azerbaijan and Kazakhstan, does for Norway and oil",
          (lambda s: s["AZE", "nonoil_growth_cmp"] > .1 and s["KAZ", "nonoil_growth_cmp"] > .1 and s["NOR", "nonoil_growth_cmp"] < .05 and s["AZE", "d_oil"] < .05)(
              pd.read_csv(RESULTS / "stationarity.csv").set_index(["country", "series"]).p))
    check("paper has no empty values or unfilled fields", not re.search(r"\bnan\b|\binf\b|\{\{|@[a-z]+\d{4}", text))
    images = re.findall(r"\.\./charts/([\w.]+)", text)
    check("all charts exist and are used", len(images) == len(set(images)) and set(images) == {f.name for f in CHARTS.glob("*.png")})

    # The paper's wording was written for these patterns. If new data break one, the text must be rewritten.
    def rows(name, **where):
        t = pd.read_csv(RESULTS / f"{name}.csv")
        for k, v in where.items():
            t = t[t[k] == v]
        assert len(t), f"{name}: no rows for {where}"
        return t
    NO, FULL, LATE = "nonoil_growth_cmp", "2001-2025", "2008-2025"
    r = rows("regressions", country="AZE", outcome=NO)
    check("wording H1: non-oil interval above zero in every specification", (r.two_year_low > 0).all())
    c = rows("checks")
    check("wording H1: also with lagged growth and devaluation dummy", (c[c.check.str.startswith("non-oil growth")].low > 0).all())
    d = rows("country_differences", outcome=NO)
    check("wording H2: Norway gap above zero in all four cases", (d[d.minus == "NOR"].low > 0).all())
    k = d[(d.minus == "KAZ") & (d.spec == "baseline")].set_index("sample")
    check("wording H2: Kazakhstan gap only from 2008", k.low[LATE] > 0 > k.low[FULL])
    check("wording H2: no baseline gap survives Holm", (d[d.spec == "baseline"].p_holm > 0.05).all())
    m = rows("mediation")
    check("wording H3: share through spending always includes zero", ((m.through_low < 0) & (m.through_high > 0)).all())
    k = rows("links").set_index(["outcome", "driver", "sample"]).sort_index()
    check("wording H3: revenue, spending and growth links above zero",
          all((k.loc[key].low > 0).all() for key in [("g_revenue", "oil price"), ("g_spending", "oil price"),
              ("nonoil_growth", "real spending"), ("nonoil_growth", "real spending, oil held fixed"),
              ("nonoil_growth", "oil price, spending held fixed")]))
    check("wording H3: no clear transfer link", (k.loc[("g_transfer", "oil price")].p > 0.1).all())
    s = rows("asymmetry", outcome=NO)
    z = s[s.country == "AZE"]
    check("wording H4: rises include zero everywhere", ((z.rises_low < 0) & (z.rises_high > 0)).all())
    check("wording H4: falls exclude zero except without 2015-2016 from 2008",
          list(z[z.falls_low <= 0][["sample", "check"]].itertuples(index=False, name=None)) == [(LATE, "without 2015-2016")])
    z = s[s.check == "baseline"].set_index(["country", "sample"]).difference_p
    check("wording H4: Azerbaijan both samples, Kazakhstan from 2008, Norway none",
          z["AZE", FULL] < .05 and z["AZE", LATE] < .05 and z["KAZ", LATE] < .05 < z["KAZ", FULL] and min(z["NOR", FULL], z["NOR", LATE]) > .05)
    check("wording H5: oil link for non-tradables, not tradables",
          (k.loc[("nontradable_growth", "oil price")].low > 0).all() and (k.loc[("tradable_growth", "oil price")].low < 0).all())
    c = c.set_index("check")
    check("wording H5: gap between non-tradables and tradables above zero", (c.loc["non-tradable minus tradable growth"].low > 0).all())
    q = rows("quarterly", sample=LATE).set_index(["price", "quarters_after"]).sort_index()
    check("wording quarterly: from 2008 gains after rises too, equality not rejected",
          q.low["up", 2] > 0 and q.low["down", 2] > 0 and q.difference_p["up", 2] > .05)
    q = rows("quarterly", sample="2002-2025").set_index(["price", "quarters_after"]).sort_index()
    check("wording quarterly: above zero for quarters 0-4, not after",
          all(q.low["oil", h] > 0 for h in range(5)) and all(q.low["oil", h] < 0 for h in range(5, 13)))
    check("wording quarterly: falls exceed rises in first year", all(q.estimate["down", h] > q.estimate["up", h] for h in range(5)))
    check("wording quarterly: equality rejected in first year only after two quarters",
          [h for h in range(5) if q.difference_p["up", h] < .05] == [2])
    print(f"{len(done)} checks passed:", *done, sep="\n  - ")


if __name__ == "__main__":
    main()
