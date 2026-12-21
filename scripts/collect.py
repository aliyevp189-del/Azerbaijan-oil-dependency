"""Stage 1: download raw data, unmodified, into data/raw and log every source.

Default: keep raw files that already exist, so results are reproducible.
--refresh: download everything again (publishers revise data; results may change).
"""
import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd
import requests

from common import RAW

HEADERS = {"User-Agent": "Mozilla/5.0 (academic research data pipeline)"}
WB = "https://api.worldbank.org/v2/country/AZE;KAZ;NOR/indicator/{}?format=json&per_page=500"
IMF = "https://api.imf.org/external/sdmx/2.1/data/"
SSC = "https://www.stat.gov.az/source/"
SSC_NAME = "State Statistical Committee of Azerbaijan"
SSB_QUERY = {
    "query": [
        {"code": "Makrost", "selection": {"filter": "item", "values": [
            "bnpb.nr23_9", "bnpb.nr23_9fn", "bnpb.nr23oljsj"]}},
        {"code": "ContentsCode", "selection": {"filter": "item", "values": ["Priser", "Volum"]}},
    ],
    "response": {"format": "json-stat2"},
}

# Year -> id of the State Oil Fund's January-December statement (from its news archive)
SOFAZ = {2009: 977, 2010: 984, 2011: 1012, 2012: 1054, 2013: 1088, 2014: 1116, 2015: 1156, 2016: 1263,
         2017: 1318, 2018: 1385, 2019: 1433, 2020: 1477, 2021: 1514, 2022: 1558, 2023: 1620, 2024: 1682, 2025: 1759}
SOFAZ_URL = "https://www.oilfund.az/en/fund/press-room/news-archive/"

# (file, publisher, description, download URL, human-readable page)
SOURCES = [
    *[(f"wb_{code}.json", "World Bank, World Development Indicators", desc, WB.format(code),
       f"https://data.worldbank.org/indicator/{code}")
      for code, desc in {
          "NY.GDP.MKTP.KD.ZG": "Real GDP growth, annual %",
          "NY.GDP.PETR.RT.ZS": "Oil rents, % of GDP",
          "NY.GDP.NGAS.RT.ZS": "Natural gas rents, % of GDP",
          "TX.VAL.FUEL.ZS.UN": "Fuel exports, % of merchandise exports",
          "TX.VAL.MRCH.CD.WT": "Merchandise exports, current US$",
          "NE.EXP.GNFS.ZS": "Exports of goods and services, % of GDP",
          "FP.CPI.TOTL.ZG": "Consumer price inflation, annual %",
          "PA.NUS.FCRF": "Official exchange rate, local currency per US$",
          "NY.GDP.MKTP.CD": "GDP, current US$",
      }.items()],
    ("wb_world_gdp_growth.json", "World Bank, World Development Indicators", "World real GDP growth, annual %",
     WB.format("NY.GDP.MKTP.KD.ZG").replace("AZE;KAZ;NOR", "WLD"),
     "https://data.worldbank.org/indicator/NY.GDP.MKTP.KD.ZG?locations=1W"),
    ("wb_pinksheet_annual.xlsx", "World Bank, Commodity Price Data (Pink Sheet)",
     "Brent crude price, annual, nominal and real 2010 US$",
     "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Annual.xlsx",
     "https://www.worldbank.org/en/research/commodity-markets"),
    ("imf_weo.xml", "IMF, World Economic Outlook",
     "General government revenue and balance (% of GDP); GDP growth and inflation for cross-checks",
     IMF + "IMF.RES,WEO/AZE+KAZ+NOR.NGDP_RPCH+GGR_NGDP+GGXCNL_NGDP+PCPIPCH.A",
     "https://data.imf.org/en/datasets/IMF.RES:WEO"),
    ("imf_mcdreo.xml", "IMF, Regional Economic Outlook: Middle East and Central Asia",
     "Real oil and non-oil GDP growth; non-oil fiscal balance (% of non-oil GDP)",
     IMF + "IMF.MCD,MCDREO/AZE+KAZ.NGDPXO_RPCH+NGDPO_RPCH+GGXOFBXO_GDPXO.A",
     "https://data.imf.org/en/datasets/IMF.MCD:MCDREO"),
    ("ssc_gdp_oil_nonoil.xls", SSC_NAME, "GDP by oil-gas and non oil-gas sectors: values and volume indices",
     SSC + "system_nat_accounts/en/007_1en.xls", SSC + "system_nat_accounts/?lang=en"),
    ("ssc_state_budget.xls", SSC_NAME, "Revenues and expenditures of the state budget",
     SSC + "finance/en/006en.xls", SSC + "finance/?lang=en"),
    ("ssc_exports_sitc.xls", SSC_NAME, "Structure of exports by SITC section, thousand US$",
     SSC + "trade/en/f_trade/xt006_3-4en.xls", SSC + "trade/?lang=en"),
    ("ssc_gdp_quarterly.xls", SSC_NAME, "Quarterly GDP by economic activity, current and constant 2005 prices",
     SSC + "system_nat_accounts/en/03qua.xls", SSC + "system_nat_accounts/?lang=en"),
    ("ssc_va_volume_index.xls", SSC_NAME, "Volume indices of output and value added by economic activity",
     SSC + "system_nat_accounts/en/029en.xls", SSC + "system_nat_accounts/?lang=en"),
    ("ssc_va_current.xls", SSC_NAME, "Value added by economic activity, current prices",
     SSC + "system_nat_accounts/en/014en.xls", SSC + "system_nat_accounts/?lang=en"),
    ("wb_pinksheet_monthly.xlsx", "World Bank, Commodity Price Data (Pink Sheet)",
     "Brent crude price, monthly, nominal US$",
     "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx",
     "https://www.worldbank.org/en/research/commodity-markets"),
    ("ssb_09189.json", "Statistics Norway, table 09189",
     "GDP total, Mainland Norway, and petroleum activities and ocean transport",
     "https://data.ssb.no/api/v0/en/table/09189", "https://www.ssb.no/en/statbank/table/09189"),
    *[(f"sofaz_{year}.html", "State Oil Fund of Azerbaijan (SOFAZ)",
       f"Revenue and expenditure statement, January-December {year}: transfer to state budget",
       f"{SOFAZ_URL}{i}", f"{SOFAZ_URL}{i}") for year, i in SOFAZ.items()],
]


def fetch(url, post=None, tries=5):
    """Short timeouts with retries: the World Bank API sometimes hangs, then answers at once."""
    error = None
    for attempt in range(tries):
        try:
            r = (requests.post(url, json=post, headers=HEADERS, timeout=30) if post
                 else requests.get(url, headers=HEADERS, timeout=12 if "worldbank.org/v2" in url else 30))
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            error = e
            time.sleep(1 + attempt)
    raise RuntimeError(f"Could not download {url}: {error}")


def check(name, content):
    """Reject error pages saved under a data file name."""
    if name.startswith("wb_") and name.endswith(".json"):
        body = json.loads(content)
        assert len(body) == 2 and body[0]["pages"] == 1 and body[1], f"{name}: unexpected API answer"
    elif name.endswith(".json"):
        assert "value" in json.loads(content), name
    elif name.endswith(".xml"):
        assert b"<Obs " in content, f"{name}: no observations"
    elif name.endswith(".html"):
        assert name[6:10].encode() in content and b"tate" in content, f"{name}: wrong page"
    else:
        assert content[:4] in (b"\xd0\xcf\x11\xe0", b"PK\x03\x04"), f"{name}: not an Excel file"


def main(refresh=False):
    RAW.mkdir(parents=True, exist_ok=True)
    manifest_path = RAW / "manifest.csv"
    old = (pd.read_csv(manifest_path).set_index("file").to_dict("index")
           if manifest_path.exists() else {})

    def one(source):
        name, publisher, desc, url, page = source
        path = RAW / name
        row = {"file": name, "publisher": publisher, "description": desc, "download_url": url, "source_page": page}
        if path.exists() and name in old and not refresh:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest == old[name]["sha256"], f"{name} changed since it was downloaded"
            return row | {k: old[name][k] for k in ("retrieved_utc", "publisher_last_modified", "sha256")}
        r = fetch(url, SSB_QUERY if name.startswith("ssb_") else None)
        check(name, r.content)
        path.write_bytes(r.content)
        print("downloaded", name)
        return row | {"retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
                      "publisher_last_modified": r.headers.get("Last-Modified", ""),
                      "sha256": hashlib.sha256(r.content).hexdigest()}

    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(one, SOURCES))
    pd.DataFrame(rows).to_csv(manifest_path, index=False)
    print(f"raw data ready: {len(rows)} files")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--refresh", action="store_true")
    main(p.parse_args().refresh)
