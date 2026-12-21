"""Stage 2: turn raw files into one tidy table and one wide panel.

Rules: published values are never altered, interpolated or filled. Missing stays missing.
Derived columns are simple arithmetic on published values and are marked "derived".
"""
import json
import re
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from common import CLEAN, LAST_YEAR, RAW

rows = []


def add(country, year, variable, value, unit, file, status="published"):
    if variable == "gdp_growth" and not file.startswith("wb_"):
        variable = "gdp_growth_national"  # keep separate from the World Bank series
    value = pd.to_numeric(value, errors="coerce")
    if pd.notna(value) and int(year) <= LAST_YEAR:
        rows.append((country, int(year), variable, float(value), unit, file, status))


def excel(name, sheet=0):
    return pd.read_excel(RAW / name, sheet_name=sheet, header=None)


def world_bank():
    names = {
        "NY.GDP.MKTP.KD.ZG": ("gdp_growth", "%"), "NY.GDP.PETR.RT.ZS": ("oil_rents", "% of GDP"),
        "NY.GDP.NGAS.RT.ZS": ("gas_rents", "% of GDP"),
        "TX.VAL.FUEL.ZS.UN": ("fuel_export_share", "% of merchandise exports"),
        "TX.VAL.MRCH.CD.WT": ("exports_usd", "US$"), "NE.EXP.GNFS.ZS": ("exports_gdp", "% of GDP"),
        "FP.CPI.TOTL.ZG": ("inflation", "%"), "PA.NUS.FCRF": ("fx", "local currency per US$"),
        "NY.GDP.MKTP.CD": ("gdp_usd", "US$"),
    }
    for code, (name, unit) in names.items():
        file = f"wb_{code}.json"
        for x in json.loads((RAW / file).read_text(encoding="utf-8"))[1]:
            add(x["countryiso3code"], x["date"], name, x["value"], unit, file)


def world_growth():
    f = "wb_world_gdp_growth.json"
    for x in json.loads((RAW / f).read_text(encoding="utf-8"))[1]:
        add("WLD", x["date"], "world_growth", x["value"], "%", f)


def oil_price():
    for sheet, name, unit in (("Annual Prices (Nominal)", "brent_nominal", "US$/bbl"),
                              ("Annual Prices (Real)", "brent_real", "2010 US$/bbl")):
        t = excel("wb_pinksheet_annual.xlsx", sheet)
        header = t.index[t[2] == "Crude oil, Brent"][0]
        for _, r in t.loc[header + 2:].iterrows():
            if pd.notna(r[0]):
                add("WLD", r[0], name, r[2], unit, "wb_pinksheet_annual.xlsx")


def imf():
    names = {"GGR_NGDP": ("gov_revenue", "% of GDP"), "GGXCNL_NGDP": ("fiscal_balance", "% of GDP"),
             "NGDP_RPCH": ("gdp_growth_imf", "%"), "PCPIPCH": ("inflation_imf", "%"),
             "NGDPXO_RPCH": ("nonoil_growth_imf", "%"), "NGDPO_RPCH": ("oil_growth_imf", "%"),
             "GGXOFBXO_GDPXO": ("nonoil_balance", "% of non-oil GDP")}
    for file in ("imf_weo.xml", "imf_mcdreo.xml"):
        for s in ET.parse(RAW / file).iter("Series"):
            name, unit = names[s.get("INDICATOR")]
            for o in s.iter("Obs"):
                add(s.get("COUNTRY"), o.get("TIME_PERIOD"), name, o.get("OBS_VALUE"), unit, file,
                    "published; may be IMF staff estimate")


def azerbaijan_official():
    f = "ssc_gdp_oil_nonoil.xls"
    t = excel(f)
    label = t.apply(lambda r: " ".join(str(c) for c in r.iloc[:2] if isinstance(c, str)).lower(), axis=1)
    blocks = [i for i in t.index if pd.to_numeric(t.loc[i], errors="coerce").between(1999, 2100).sum() > 10]
    assert len(blocks) == 2, "GDP table layout changed"
    for block, (suffix, unit) in zip(blocks, (("azn", "million manat"), ("growth", "%"))):
        years = t.loc[block].astype(str).str.extract(r"((?:19|20)\d\d)")[0]
        for key, name in (("gross domestic", "gdp"), ("non - oil", "nonoil"), ("oil - gas", "oilgas"),
                          ("net taxes", "nettax")):
            i = next(i for i in range(block + 1, block + 6) if label[i].strip().startswith(key))
            for col, year in years.dropna().items():
                v = pd.to_numeric(t.loc[i, col], errors="coerce")
                # The second block is an index with previous year = 100
                status = "published" if suffix == "azn" else "published index minus 100"
                add("AZE", year, f"{name}_{suffix}", v if suffix == "azn" else v - 100, unit, f,
                    status + ("; preliminary" if int(year) == 2025 else ""))

    f = "ssc_state_budget.xls"
    for sheet in (0, 1):
        t = excel(f, sheet)
        head = next(i for i in t.index if t.loc[i].astype(str).str.match(r"^(19|20)\d\d").sum() > 3)
        for key, name in (("Revenues-total", "budget_revenue_azn"), ("Expenditures-total", "budget_spending_azn")):
            i = next(i for i in t.index if str(t.loc[i].dropna().iloc[0] if t.loc[i].notna().any() else "")
                     .startswith(key))
            for col in t.columns:
                m = re.match(r"^((?:19|20)\d\d)", str(t.loc[head, col]))
                if m and int(m[1]) >= 1995:  # earlier years use a different currency unit
                    add("AZE", m[1], name, t.loc[i, col], "million manat", f)

    f = "ssc_exports_sitc.xls"
    t = excel(f)
    head = next(i for i in t.index if "Sections of commodities" in t.loc[i].astype(str).values)
    name_col = t.columns[t.loc[head].astype(str) == "Sections of commodities"][0]
    top = t.loc[head:head + 14]
    for key, name in (("Total", "exports_total_kusd"), ("Mineral fuels", "exports_fuel_kusd")):
        r = top[top.iloc[:, :name_col + 1].astype(str).apply(lambda s: s.str.startswith(key)).any(axis=1)].iloc[0]
        for col in t.columns[name_col + 1:]:
            m = re.match(r"^((?:19|20)\d\d)", str(t.loc[head, col]))
            if m:
                add("AZE", m[1], name, r[col], "thousand US$", f)

    # "10 959.0 mln. manats were transferred" / "AZN 11 350.0 million were transferred" / 2019 wording
    number = r"(\d[\d ,]*\.\s?\d)"
    patterns = [number + r"\s*(?:mln\.?|million)(?: manats| AZN)? (?:were|has been|have been) transferred (?:in)?to the state budget",
                r"transferred to the state budget was equal to AZN " + number]
    for path in sorted(RAW.glob("sofaz_*.html")):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&nbsp;", " ", path.read_text(encoding="utf-8")))
        found = {m.replace(" ", "").replace(",", "") for p in patterns for m in re.findall(p, text)}
        assert len(found) == 1, f"{path.name}: expected one transfer figure, found {found}"
        add("AZE", path.stem[-4:], "sofaz_transfer_azn", found.pop(), "million manat", path.name)


def azerbaijan_sectors():
    """Growth of non-oil tradable and non-tradable value added (derived, 2006 onwards).

    Each sector's published volume index is weighted by its share of the group's value added in the
    previous year (chained Laspeyres). Tradable = agriculture (A) and manufacturing (C, which includes oil
    refining and petrochemicals). Non-tradable = construction and services (F to S; H includes pipelines).
    Mining (B) and utilities (D, E) are left out of both groups.
    """
    def table(f, sheet, head):
        t = excel(f, sheet)
        years = {c: int(m[1]) for c in t.columns if (m := re.match(r"((?:19|20)\d\d)", str(t.loc[head, c])))}
        t = t[t[1].astype(str).str.strip().str.fullmatch(r"[A-S]") & ~t[2].astype(str).str.strip().str.startswith("Total")].set_index(1)
        t.index = t.index.str.strip()
        assert list(t.index) == list("ABCDEFGHIJKLMNOPQRS"), f"{f}: layout changed"
        return t[list(years)].rename(columns=years).apply(pd.to_numeric, errors="coerce")

    f = "ssc_va_volume_index.xls"
    index, value = table(f, "29.1", 3), table("ssc_va_current.xls", 0, 3)
    for name, sectors in (("tradable_growth", list("AC")), ("nontradable_growth", list("FGHIJKLMNOPQRS"))):
        for year in range(2006, LAST_YEAR + 1):
            w = value.loc[sectors, year - 1]
            add("AZE", year, name, (w * index.loc[sectors, year]).sum(skipna=False) / w.sum() - 100, "%", f, "derived")


def quarterly():
    """Quarterly real value added outside mining (2005 prices) and Brent: data/clean/quarterly.csv."""
    t = excel("ssc_gdp_quarterly.xls", "Quarterly GDP in 2005 prices")
    head = next(i for i in t.index if "Q1" in t.loc[i].astype(str).values)
    year = pd.to_numeric(t.loc[head - 1], errors="coerce").ffill()
    cols = [c for c in t.columns if re.fullmatch(r"Q[1-4]", str(t.loc[head, c]))]
    label = t[1].astype(str).str.strip()
    first, last = label[label.str.startswith("Agriculture")].index[0], label[label.str.startswith("Other community")].index[0]
    body = t.loc[first:last, cols].apply(pd.to_numeric)
    assert len(body) == 15 and body.notna().all().all(), "quarterly GDP layout changed"
    mining = label.loc[first:last].str.startswith("Mining")
    q = pd.DataFrame({"year": year[cols].astype(int).values, "quarter": [int(t.loc[head, c][1]) for c in cols],
                      "nonmining_va": body[~mining].sum().values, "mining_va": body[mining].sum().values})
    assert (q.year * 4 + q.quarter).diff().dropna().eq(1).all(), "quarters not consecutive"

    m = excel("wb_pinksheet_monthly.xlsx", "Monthly Prices")
    c = next(c for c in m.columns if str(m.loc[4, c]).startswith("Crude oil, Brent"))
    m = m[m[0].astype(str).str.fullmatch(r"\d{4}M\d\d")]
    brent = pd.DataFrame({"year": m[0].str[:4].astype(int), "quarter": (m[0].str[5:].astype(int) + 2) // 3,
                          "brent": pd.to_numeric(m[c], errors="coerce")}).groupby(["year", "quarter"]).brent.agg(["mean", "count"])
    brent = brent[brent["count"] == 3]["mean"].rename("brent_nominal").reset_index()
    q = brent[brent.year >= 1998].merge(q, how="left")
    q = q[q.year <= LAST_YEAR]
    q.to_csv(CLEAN / "quarterly.csv", index=False)


def norway_official():
    f = "ssb_09189.json"
    j = json.loads((RAW / f).read_text(encoding="utf-8"))
    index = [j["dimension"][d]["category"]["index"] for d in j["id"]]
    values = np.array([np.nan if v is None else v for v in j["value"]], dtype=float).reshape(j["size"])
    names = {"bnpb.nr23_9": "gdp", "bnpb.nr23_9fn": "nonoil", "bnpb.nr23oljsj": "oilgas"}
    for code, name in names.items():
        for content, suffix, unit in (("Priser", "nok", "NOK million"), ("Volum", "growth", "%")):
            for year, k in index[2].items():
                add("NOR", year, f"{name}_{suffix}", values[index[0][code], index[1][content], k], unit, f)


def main():
    rows.clear()
    for step in (world_bank, world_growth, oil_price, imf, azerbaijan_official, azerbaijan_sectors, norway_official):
        step()
    cols = ["country", "year", "variable", "value", "unit", "raw_file", "status"]
    long = pd.DataFrame(rows, columns=cols).sort_values(["country", "variable", "year"])
    assert not long.duplicated(["country", "year", "variable"]).any()

    wide = long.pivot(index=["country", "year"], columns="variable", values="value")
    world = wide.loc["WLD"][["brent_nominal", "brent_real", "world_growth"]]
    wide = wide.drop(index="WLD").drop(columns=["brent_nominal", "brent_real", "world_growth"]).join(world, on="year")
    by = wide.groupby(level="country")

    derived = {
        "d_oil": (100 * np.log(wide.brent_real).groupby(level="country").diff(), "log points x100"),
        "oilgas_gdp_share": ((100 * wide.oilgas_azn / wide.gdp_azn).fillna(100 * wide.oilgas_nok / wide.gdp_nok), "% of GDP"),
        "d_exports": (100 * np.log(wide.exports_usd).groupby(level="country").diff(), "log points x100"),
        "d_exports_national": (100 * np.log(wide.exports_total_kusd).groupby(level="country").diff(), "log points x100"),
        "export_gap": (100 * (wide.exports_total_kusd * 1000 / wide.exports_usd - 1), "% difference, national vs World Bank"),
        "d_gov_revenue": (by.gov_revenue.diff(), "pp of GDP"),
        "d_inflation": (by.inflation.diff(), "pp"),
        "rents": (wide.oil_rents + wide.gas_rents, "% of GDP"),
        "nonoil_growth_cmp": (wide.nonoil_growth.where(wide.index.get_level_values("country") != "KAZ", wide.nonoil_growth_imf), "%"),
        "fuel_share_official": (100 * wide.exports_fuel_kusd / wide.exports_total_kusd, "% of merchandise exports"),
        "nonfuel_exports_musd": ((wide.exports_total_kusd - wide.exports_fuel_kusd) / 1000, "million US$"),
        "d_oil_nominal": (100 * np.log(wide.brent_nominal).groupby(level="country").diff(), "log points x100"),
        "nonfuel_exports_wb_musd": (wide.exports_usd * (1 - wide.fuel_export_share / 100) / 1e6, "million US$"),
        **{f"g_{new}": (100 * np.log(wide[old]).groupby(level="country").diff() - 100 * np.log(1 + wide.inflation / 100),
                        "log points x100, deflated by CPI")
           for new, old in (("revenue", "budget_revenue_azn"), ("spending", "budget_spending_azn"),
                            ("transfer", "sofaz_transfer_azn"))},
        "g_other_revenue": (100 * np.log(wide.budget_revenue_azn - wide.sofaz_transfer_azn).groupby(level="country").diff()
                            - 100 * np.log(1 + wide.inflation / 100), "log points x100, deflated by CPI"),
        "spending_nonoil_gdp": (100 * wide.budget_spending_azn / wide.nonoil_azn, "% of non-oil GDP"),
        "sofaz_budget_share": (100 * wide.sofaz_transfer_azn / wide.budget_revenue_azn, "% of state budget revenue"),
    }
    for name, (series, _) in derived.items():
        wide[name] = series
    CLEAN.mkdir(parents=True, exist_ok=True)
    wide.reset_index().to_csv(CLEAN / "panel.csv", index=False)
    extra = pd.concat([wide[name].dropna().rename("value").reset_index().assign(
        variable=name, unit=unit, raw_file="see scripts/clean.py", status="derived")
        for name, (_, unit) in derived.items()])
    long = pd.concat([long, extra[cols]])
    long.to_csv(CLEAN / "data_long.csv", index=False)
    quarterly()

    cov = (long.groupby(["country", "variable"])
           .agg(first=("year", "min"), last=("year", "max"), n=("year", "size"), unit=("unit", "first"),
                source=("raw_file", "first")).reset_index())
    present = long.groupby(["country", "variable"]).year.agg(set)
    cov["missing_years_inside_range"] = [
        " ".join(str(y) for y in range(first, last + 1) if y not in present[country, variable])
        for country, variable, first, last in zip(cov.country, cov.variable, cov["first"], cov["last"])]
    cov.to_csv(CLEAN / "coverage.csv", index=False)
    print(f"clean data ready: {len(long)} observations, {len(cov)} series")


if __name__ == "__main__":
    main()
