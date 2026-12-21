"""Stage 4: extensions. Country differences, the spending channel, asymmetry, sectors, quarterly responses.

All results are associations. The mediation decomposition is arithmetic on regression coefficients; it would
have a causal reading only under assumptions (no omitted common causes, no feedback) that annual data cannot support.
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests

from analyse import OUTCOMES, SAMPLES, fit, load
from common import CLEAN, RESULTS

OIL = ("d_oil", "d_oil_lag")
SPEND = ("g_spending", "g_spending_lag")
UP, DOWN = [n + "_up" for n in OIL], [n + "_down" for n in OIL]
DRAWS, BLOCK, SEED = 4999, 3, 20261221


def combo(model, names, sign=None):
    """Sum (or signed sum) of coefficients, per 10 log points, with 95% interval and p value."""
    w = np.array([(sign or {}).get(n, 1.0) if n in names else 0.0 for n in model.params.index])
    t = model.t_test(w)
    low, high = np.ravel(t.conf_int())
    return {"estimate": 10 * np.ravel(t.effect)[0], "low": 10 * low, "high": 10 * high, "p": float(np.ravel(t.pvalue)[0])}


def years(p, c, sample):
    r = SAMPLES[sample]
    return p.loc[c].loc[r.start:r.stop - 1]


def block_bootstrap(d, stat):
    """Percentile interval from resampling overlapping 3-year blocks of rows (outcome and regressors together)."""
    rng = np.random.default_rng(SEED)
    a, n = d.to_numpy(), len(d)
    k = int(np.ceil(n / BLOCK))
    start = rng.integers(0, n - BLOCK + 1, (DRAWS, k))
    rows = (start[:, :, None] + np.arange(BLOCK)).reshape(DRAWS, -1)[:, :n]
    return np.percentile(stat(a[rows]), [2.5, 97.5])


def oil_sum(a, k):
    """Two-year oil coefficient per 10 points from samples of shape (..., years, columns).

    Column 0 is the outcome, columns 1-2 the oil terms, and columns up to k are included as regressors.
    """
    x = np.concatenate([np.ones((*a.shape[:-1], 1)), a[..., 1:k + 1]], axis=-1)
    return 10 * (np.linalg.pinv(x) @ a[..., :1])[..., 1:3, 0].sum(axis=-1)


def country_differences(p):
    """Regress the gap between two countries' outcomes on the same oil prices: a direct test of equal coefficients."""
    out = []
    for y in OUTCOMES:
        for s in SAMPLES:
            for c in ("KAZ", "NOR"):
                for spec, x in (("baseline", OIL), ("with world growth", (*OIL, "world_growth"))):
                    d = years(p, "AZE", s).copy()
                    d["gap"] = d[y] - years(p, c, s)[y]
                    m, used = fit(d, "gap", x)
                    out.append({"outcome": y, "minus": c, "sample": s, "spec": spec, "n": len(used), **combo(m, OIL)})
    out = pd.DataFrame(out)
    out["p_holm"] = out.groupby(["outcome", "spec"]).p.transform(lambda s: multipletests(s, method="holm")[1])
    return out


def bootstrap(p):
    out = []
    for c in ("AZE", "KAZ", "NOR"):
        for y in OUTCOMES:
            for s in SAMPLES:
                d = years(p, c, s)[[y, *OIL]].dropna()
                low, high = block_bootstrap(d, lambda a: oil_sum(a, 2))
                out.append({"country": c, "outcome": y, "sample": s, "n": len(d), "low": low, "high": high})
    return pd.DataFrame(out)


def links(p):
    """Link 1: oil price to budget. Link 2: spending to non-oil growth. Link 3: both together."""
    a = p.loc["AZE"]
    out = []
    runs = [(y, OIL, OIL, "oil price") for y in ("g_revenue", "g_transfer", "g_other_revenue", "g_spending")]
    runs += [("nonoil_growth", SPEND, SPEND, "real spending"),
             ("nonoil_growth", (*OIL, *SPEND), SPEND, "real spending, oil held fixed"),
             ("nonoil_growth", (*OIL, *SPEND), OIL, "oil price, spending held fixed"),
             ("nontradable_growth", OIL, OIL, "oil price"), ("tradable_growth", OIL, OIL, "oil price"),
             ("nontradable_growth", SPEND, SPEND, "real spending"), ("tradable_growth", SPEND, SPEND, "real spending")]
    for y, x, names, label in runs:
        for s, r in SAMPLES.items():
            d = a.loc[r.start:r.stop - 1]
            m, used = fit(d, y, x)
            if s == "2001-2025" and used.index[0] > 2006:
                continue  # same years as the later sample
            low = {f"same_{k}": v for k, v in combo(m, names[:1]).items()}
            out.append({"outcome": y, "driver": label, "sample": f"{used.index[0]}-{used.index[-1]}", "n": len(used),
                        **combo(m, names), **low, "r2": m.rsquared})
    return pd.DataFrame(out).drop_duplicates(["outcome", "driver", "sample"])


def mediation(p):
    """Total two-year oil coefficient = part that disappears when spending is added + part that remains."""
    out = []
    specs = {"CPI-deflated spending": SPEND, "nominal spending": ("n_spending", "n_spending_lag"),
             "Oil Fund transfer (from 2011)": ("g_transfer", "g_transfer_lag")}
    a = p.loc["AZE"].copy()
    a["n_spending"] = 100 * np.log(a.budget_spending_azn).diff()
    a["n_spending_lag"] = a.n_spending.shift(1)
    for label, z in specs.items():
        for s, r in SAMPLES.items():
            d = a.loc[r.start:r.stop - 1, ["nonoil_growth", *OIL, *z]].dropna()
            if s == "2001-2025" and d.index[0] > 2006:
                continue
            v = d.to_numpy()
            total, direct = oil_sum(v, 2), oil_sum(v, 4)
            low, high = block_bootstrap(d, lambda v: oil_sum(v, 2) - oil_sum(v, 4))
            dlow, dhigh = block_bootstrap(d, lambda v: oil_sum(v, 4))
            out.append({"spending_measure": label, "sample": f"{d.index[0]}-{d.index[-1]}", "n": len(d), "total": total,
                        "remaining": direct, "remaining_low": dlow, "remaining_high": dhigh,
                        "through_spending": total - direct, "through_low": low, "through_high": high})
    return pd.DataFrame(out)


def split(s):
    return s.clip(lower=0), s.clip(upper=0)


def asymmetry(p):
    """Separate coefficients for price rises and falls, per 10-point change. Positive under falls = growth drops."""
    def record(c, y, s, d, label="baseline", extra=()):
        m, used = fit(d, y, (*UP, *DOWN, *extra))
        u, w = combo(m, UP), combo(m, DOWN)
        diff = combo(m, UP + DOWN, {n: -1.0 for n in DOWN})
        out.append({"country": c, "outcome": y, "sample": s, "check": label, "n": len(used), "rises": u["estimate"],
                    "rises_low": u["low"], "rises_high": u["high"], "falls": w["estimate"], "falls_low": w["low"],
                    "falls_high": w["high"], "difference": diff["estimate"], "difference_p": diff["p"]})

    p = p.copy()
    for n in OIL:
        p[n + "_up"], p[n + "_down"] = split(p[n])
    out = []
    for s in SAMPLES:
        for y in ("nonoil_growth_cmp", "gdp_growth", "inflation", "d_exports", "g_spending"):
            record("AZE", y, s, years(p, "AZE", s))
        for c in ("KAZ", "NOR"):
            record(c, "nonoil_growth_cmp", s, years(p, c, s))
        d, y = years(p, "AZE", s), "nonoil_growth_cmp"
        record("AZE", y, s, d, "with world growth", ("world_growth",))
        record("AZE", y, s, d.assign(trend=d.index - 2000.0), "with time trend", ("trend",))
        for drop in ([2020], [2020, 2021], [2015, 2016], [2009]):
            record("AZE", y, s, d.drop(drop), "without " + "-".join(map(str, drop)))
    d = years(p, "AZE", "2008-2025")
    for y in ("tradable_growth", "nontradable_growth"):
        record("AZE", y, "2008-2025", d)
    return pd.DataFrame(out)


def quarterly():
    """Local projections: year-on-year real non-mining growth h quarters after a change in the oil price.

    Growth and price are both changes on the same quarter a year earlier, as in Zulfigarov and Neuenkirch (2020).
    Controls: four lags of growth and of the price change. Newey-West errors with h + 4 lags.
    """
    q = pd.read_csv(CLEAN / "quarterly.csv")
    q["t"] = q.year + (q.quarter - 1) / 4
    q = q.set_index("t")
    q["y"] = 100 * np.log(q.nonmining_va).diff(4)
    q["oil"] = 100 * np.log(q.brent_nominal).diff(4)
    q["up"], q["down"] = split(q.oil)
    for k in range(1, 5):
        for v in ("y", "oil", "up", "down"):
            q[f"{v}{k}"] = q[v].shift(k)
    lags = lambda *v: [f"{n}{k}" for n in v for k in range(1, 5)]
    out = []
    for label, last in (("2002-2025", 2025.75), ("2002-2018", 2018.75), ("2008-2025", 2025.75), ("2002-2025*", 2025.75)):
        first = 2008 if label.startswith("2008") else 2002
        pandemic = label.endswith("*")
        for h in range(0, 13):
            d = q.assign(lead=q.y.shift(-h)).loc[first:last - h / 4]
            if pandemic:  # * = responses falling in 2020-2021 are left out
                d = d[(d.index + h / 4 < 2020) | (d.index + h / 4 >= 2022)]
            for spec, main, x in (("symmetric", ["oil"], ["oil", *lags("y", "oil")]),
                                  ("rises and falls", ["up", "down"], ["up", "down", *lags("y", "up", "down")])):
                u = d[["lead", *x]].dropna()
                m = sm.OLS(u.lead, sm.add_constant(u[x])).fit(
                    cov_type="HAC", cov_kwds={"maxlags": h + 4, "use_correction": True}, use_t=True)
                equal = combo(m, main, {"down": -1.0})["p"] if len(main) == 2 else np.nan
                for n in main:
                    out.append({"sample": label, "spec": spec, "price": n, "quarters_after": h, "n": len(u),
                                **combo(m, [n]), "difference_p": equal})
    return pd.DataFrame(out)


def checks(p):
    """Numbers behind individual statements in the paper."""
    a = p.loc["AZE"]
    out = []
    for s in SAMPLES:
        d = years(p, "AZE", s).assign(d_oil_nominal_lag=lambda x: a.d_oil_nominal.shift(1).loc[x.index])
        m, used = fit(d, "d_exports", ("d_oil_nominal", "d_oil_nominal_lag"))
        out.append({"check": "exports on nominal Brent", "sample": s, "n": len(used), **combo(m, ("d_oil_nominal", "d_oil_nominal_lag"))})
        m, used = fit(d.drop([2016, 2017]), "inflation")
        out.append({"check": "inflation without 2016-2017", "sample": s, "n": len(used), **combo(m, OIL)})
        d = d.assign(inflation_lag=a.inflation.shift(1).loc[d.index])
        m, used = fit(d, "inflation", (*OIL, "inflation_lag"))
        out.append({"check": "inflation with lagged inflation", "sample": s, "n": len(used), **combo(m, OIL)})
        d = d.assign(growth_lag=a.nonoil_growth.shift(1).loc[d.index])
        m, used = fit(d, "nonoil_growth", (*OIL, "growth_lag"))
        out.append({"check": "non-oil growth with lagged growth", "sample": s, "n": len(used), **combo(m, OIL)})
        d = years(p, "AZE", s)
        d = d.assign(peg=((d.index >= 2015) & (d.index <= 2016)).astype(float))
        m, used = fit(d, "nonoil_growth", (*OIL, "peg"))
        out.append({"check": "non-oil growth with 2015-2016 devaluation dummy", "sample": s, "n": len(used), **combo(m, OIL)})
    for first in (2006, 2008):
        d = a.loc[first:2025].assign(gap=a.nontradable_growth - a.tradable_growth)
        m, used = fit(d, "gap")
        out.append({"check": "non-tradable minus tradable growth", "sample": f"{first}-2025", "n": len(used), **combo(m, OIL)})
    d = a.loc[2009:2025].assign(t=lambda x: x.index - 2009.0)
    m, used = fit(d, "nonoil_balance", ("t",))
    r = {k: (v / 10 if k != "p" else v) for k, v in combo(m, ("t",)).items()}
    out.append({"check": "non-oil fiscal balance, trend per year (pp of non-oil GDP)", "sample": "2009-2025", "n": len(used), **r})
    d = d.loc[2010:]
    m, used = fit(d, "nonoil_balance", ("t",))
    r = {k: (v / 10 if k != "p" else v) for k, v in combo(m, ("t",)).items()}
    out.append({"check": "non-oil fiscal balance, trend per year (pp of non-oil GDP)", "sample": "2010-2025", "n": len(used), **r})
    return pd.DataFrame(out)


def main():
    p = load()
    lagged = {f"{v}_lag": p.groupby(level="country")[v].shift(1) for v in ("g_spending", "g_transfer")}
    p = p.assign(**lagged)
    for name, f in (("country_differences", country_differences), ("bootstrap", bootstrap), ("links", links),
                    ("mediation", mediation), ("asymmetry", asymmetry), ("checks", checks)):
        f(p).round(4).to_csv(RESULTS / f"{name}.csv", index=False)
    quarterly().round(4).to_csv(RESULTS / "quarterly.csv", index=False)
    print("extensions ready")


if __name__ == "__main__":
    main()
