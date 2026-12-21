"""Stage 3: statistics. Every result is an association, not a causal effect.

Oil price change = 100 x change in log real Brent price. Coefficients are reported per
10 log points, which is roughly a 10% price change.
"""
import json
import re

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.tsa.stattools import adfuller

from common import CLEAN, END, NAMES, RAW, RESULTS, START

OUTCOMES = {
    "gdp_growth": "GDP growth (%)",
    "nonoil_growth_cmp": "Non-oil GDP growth (%)",
    "d_gov_revenue": "Change in government revenue (pp of GDP)",
    "d_exports": "Export value growth (log pts)",
    "inflation": "Consumer price inflation (%)",
}
SAMPLES = {"2001-2025": range(2001, 2026), "2008-2025": range(2008, 2026)}


def load():
    p = pd.read_csv(CLEAN / "panel.csv").set_index(["country", "year"]).sort_index()
    p["d_oil_lag"] = p.groupby(level="country").d_oil.shift(1)
    return p


def fit(d, y, x=("d_oil", "d_oil_lag")):
    """OLS with Newey-West (2 lags) errors, small-sample correction and t distribution."""
    d = d[[y, *x]].dropna()
    model = sm.OLS(d[y], sm.add_constant(d[list(x)])).fit(
        cov_type="HAC", cov_kwds={"maxlags": 2, "use_correction": True}, use_t=True)
    return model, d


def correlations(p):
    out = []
    for c in NAMES:
        for y in OUTCOMES:
            d = p.loc[c].loc[START:END, [y, "d_oil", "d_oil_lag"]].dropna()
            for x, lag in (("d_oil", 0), ("d_oil_lag", 1)):
                r = stats.pearsonr(d[x], d[y])
                ci = r.confidence_interval()
                rho = stats.spearmanr(d[x], d[y])
                out.append({"country": c, "outcome": y, "oil_lag_years": lag, "n": len(d), "pearson_r": r.statistic,
                            "ci_low": ci.low, "ci_high": ci.high, "p": r.pvalue,
                            "spearman_rho": rho.statistic, "spearman_p": rho.pvalue})
    out = pd.DataFrame(out)
    out["p_holm"] = out.groupby("country").p.transform(lambda s: multipletests(s, method="holm")[1])
    return out


def regressions(p):
    out = []

    def record(c, y, sample, spec, d, x):
        m, used = fit(d, y, x)
        both = np.array([1.0 if n in ("d_oil", "d_oil_lag") else 0.0 for n in m.params.index])
        t = m.t_test(both)
        low, high = np.ravel(t.conf_int())
        out.append({"country": c, "outcome": y, "sample": sample, "spec": spec, "n": len(used),
                    "same_year_per10": 10 * m.params["d_oil"], "same_year_p": m.pvalues["d_oil"],
                    "next_year_per10": 10 * m.params["d_oil_lag"], "next_year_p": m.pvalues["d_oil_lag"],
                    "two_year_per10": 10 * np.ravel(t.effect)[0], "two_year_low": 10 * low,
                    "two_year_high": 10 * high, "two_year_p": float(np.ravel(t.pvalue)[0]), "r2": m.rsquared})

    for c in NAMES:
        for y in OUTCOMES:
            for name, years in SAMPLES.items():
                d = p.loc[c].loc[years.start:years.stop - 1]
                record(c, y, name, "baseline", d, ("d_oil", "d_oil_lag"))
                record(c, y, name, "with world growth", d, ("d_oil", "d_oil_lag", "world_growth"))
    aze = p.loc["AZE"].loc[START:END]
    for name, years in SAMPLES.items():
        d = p.loc["AZE"].loc[years.start:years.stop - 1]
        record("AZE", "nonoil_growth_cmp", name, "with time trend", d.assign(trend=d.index - 2000.0),
               ("d_oil", "d_oil_lag", "trend"))
    record("AZE", "oilgas_growth", "2001-2025", "baseline", aze, ("d_oil", "d_oil_lag"))
    for name, years in SAMPLES.items():
        record("AZE", "d_exports_national", name, "national export series",
               p.loc["AZE"].loc[years.start:years.stop - 1], ("d_oil", "d_oil_lag"))
    record("AZE", "gdp_growth_national", "2001-2025", "national GDP series", aze, ("d_oil", "d_oil_lag"))
    record("AZE", "gdp_growth", "2001-2025", "without 2005-2007", aze.drop([2005, 2006, 2007]), ("d_oil", "d_oil_lag"))
    record("AZE", "inflation", "2001-2025", "without 2016-2017", aze.drop([2016, 2017]), ("d_oil", "d_oil_lag"))
    record("AZE", "d_gov_revenue", "2001-2025", "without 2001-2003, 2008",
           aze.drop([2001, 2002, 2003, 2008]), ("d_oil", "d_oil_lag"))
    return pd.DataFrame(out)


def leave_one_out(p):
    """Range of the two-year coefficient when each year is dropped in turn."""
    out = []
    for y in OUTCOMES:
        for name, years in SAMPLES.items():
            d = p.loc["AZE"].loc[years.start:years.stop - 1]
            b = {yr: 10 * fit(d.drop(yr), y)[0].params[["d_oil", "d_oil_lag"]].sum() for yr in d.index}
            out.append({"outcome": y, "sample": name, "min": min(b.values()), "year_dropped_min": min(b, key=b.get),
                        "max": max(b.values()), "year_dropped_max": max(b, key=b.get)})
    return pd.DataFrame(out)


def stationarity(p):
    out = []
    for c in NAMES:
        for y in [*OUTCOMES, "d_oil"]:
            s = p.loc[c].loc[START:END, y].dropna()
            a = adfuller(s, maxlag=1, autolag=None, result_object=False)
            out.append({"country": c, "series": y, "n": len(s), "adf_stat": a[0], "p": a[1]})
    return pd.DataFrame(out)


def dependence(p):
    """Latest value and period averages. Blank = not published by a comparable source."""
    names = ["oilgas_gdp_share", "fuel_export_share", "exports_gdp", "rents", "gov_revenue", "nonoil_balance",
             "gdp_growth", "nonoil_growth_cmp", "inflation"]
    out = []
    for c in NAMES:
        for v in names:
            s = p.loc[c].loc[START:END, v].dropna()
            if len(s):
                out.append({"country": c, "variable": v, "mean_2001_2010": s.loc[:2010].mean(),
                            "mean_2011_2025": s.loc[2011:].mean(), "sd_2001_2025": s.std(),
                            "sd_2008_2025": s.loc[2008:].std(), "latest": s.iloc[-1], "latest_year": s.index[-1]})
    return pd.DataFrame(out)


def episodes(p):
    """What happened when real Brent fell sharply. Descriptive only."""
    out = []
    for a, b in ((2008, 2009), (2014, 2016), (2019, 2020), (2022, 2025)):
        for c in NAMES:
            d = p.loc[c]
            out.append({"episode": f"{a}-{b}", "country": c,
                        "brent_real_pct": 100 * (d.brent_real[b] / d.brent_real[a] - 1),
                        "mean_gdp_growth": d.gdp_growth.loc[a + 1:b].mean(),
                        "mean_nonoil_growth": d.nonoil_growth_cmp.loc[a + 1:b].mean(),
                        "exports_usd_pct": 100 * (d.exports_usd[b] / d.exports_usd[a] - 1),
                        "gov_revenue_pp": d.gov_revenue[b] - d.gov_revenue[a],
                        "currency_vs_usd_pct": 100 * (d.fx[a] / d.fx[b] - 1),
                        "peak_inflation": d.inflation.loc[a + 1:b].max()})
    return pd.DataFrame(out)


def source_check(p):
    """Where the World Bank, IMF and national series disagree by more than 1 pp."""
    out = []
    for c in NAMES:
        d = p.loc[c].loc[START:END]
        for v, others in {"gdp_growth": ["gdp_growth_imf", "gdp_growth_national"], "inflation": ["inflation_imf"],
                          "nonoil_growth": ["nonoil_growth_imf"], "fuel_export_share": ["fuel_share_official"]}.items():
            for o in others:
                gap = (d[v] - d[o]).dropna()
                if len(gap):
                    out.append({"country": c, "series": v, "compared_with": o, "n": len(gap),
                                "largest_gap": gap.abs().max(), "year": gap.abs().idxmax(),
                                "years_over_1pp": " ".join(map(str, gap.index[gap.abs() > 1]))})
    return pd.DataFrame(out)


def buffers(p):
    """Simple arithmetic on published 2025 values. The price-fall row is an ILLUSTRATION, not a forecast."""
    a = p.loc["AZE"].loc[2025]
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&nbsp;", " ", (RAW / "sofaz_2025.html").read_text(encoding="utf-8")))
    assets = float(re.search(r"totaling (\d[\d ]*\.\d) million US", text)[1].replace(" ", ""))
    fuel = a.exports_fuel_kusd / 1000
    return {"gdp_2025_musd": a.gdp_usd / 1e6, "sofaz_assets_2025_musd": assets,
            "sofaz_assets_pct_gdp": 100 * assets / (a.gdp_usd / 1e6), "fuel_exports_2025_musd": fuel,
            "fuel_exports_pct_gdp": 100 * fuel / (a.gdp_usd / 1e6),
            "illustration_30pct_fall_musd": 0.3 * fuel,
            "illustration_30pct_fall_pct_gdp": 30 * fuel / (a.gdp_usd / 1e6),
            "nonfuel_exports_2014_musd": p.loc["AZE"].nonfuel_exports_musd[2014],
            "nonfuel_exports_2025_musd": a.nonfuel_exports_musd}


def main():
    RESULTS.mkdir(exist_ok=True)
    p = load()
    for name, f in (("correlations", correlations), ("regressions", regressions), ("leave_one_out", leave_one_out),
                    ("stationarity", stationarity), ("dependence", dependence), ("episodes", episodes),
                    ("source_check", source_check)):
        f(p).round(4).to_csv(RESULTS / f"{name}.csv", index=False)
    (RESULTS / "buffers.json").write_text(json.dumps(buffers(p), indent=2))
    print("results ready")


if __name__ == "__main__":
    main()
