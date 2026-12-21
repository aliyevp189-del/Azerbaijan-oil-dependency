# Oil Prices and Non-Oil Growth in Azerbaijan

**Evidence from Annual and Quarterly Data, 2001–2025**

Parviz Aliyev and Ibrahim Aliyev, Independent Researchers, Azerbaijan

**[Read the paper (PDF)](report/paper.pdf)** | [Markdown version](report/paper.md) | [Data sources](data/SOURCES.md)

*Independent working paper, December 2026. It has not been peer reviewed.*

## Research question

How dependent is Azerbaijan's economy on oil and gas, and how vulnerable is its non-oil economy to changes in world oil prices?

## Why it matters

Fuels still provide about 86% of Azerbaijan's goods exports, but the hydrocarbon sector employs only about 1% of workers. Jobs and long-run growth depend on the rest of the economy. If that part also moves with oil prices, a price fall reaches far beyond the oil sector.

## Main findings

All results are **associations, not causal effects**. Brackets show 95% intervals.

| Hypothesis | Result |
|---|---|
| H1. Non-oil growth moves with oil prices | **Supported.** A 10% oil price rise goes with 1.8 [1.0, 2.6] percentage points more non-oil growth over two years (2008–2025) |
| H2. The link is stronger than in Kazakhstan and Norway | **Partly supported.** Larger than Norway in both periods and than Kazakhstan from 2008, but not significant at 5% after adjusting for multiple tests |
| H3. It runs through public spending | **Plausible, not statistically established** |
| H4 (exploratory). Price falls matter more than rises | **Mixed evidence.** Clear in annual data, partial in quarterly data |
| H5 (exploratory). The link is stronger in construction and services than in agriculture and manufacturing | **Suggestive evidence** |

![Quarterly response of non-mining growth to oil prices](charts/08_quarterly_response.png)

## Method in brief

- **Annual regressions** of non-oil growth on this year's and last year's oil price change, with Newey-West errors, for 2001–2025 and 2008–2025.
- **Direct tests** of the differences between countries, adjusted for multiple tests.
- **Fiscal channel:** oil prices to budget revenue and Oil Fund transfers, to public spending, to non-oil growth.
- **Quarterly local projections** for 2002–2025.
- **Robustness:** block bootstrap, dropping one year at a time, world growth, time trend and lagged growth.

Data come from the World Bank, the IMF, the State Statistical Committee of Azerbaijan, the State Oil Fund (SOFAZ) and Statistics Norway. Some variables are constructed from published figures by stated formulas. Missing values are left blank and never imputed.

## Limitations

- There are only 25 yearly observations, or 18 from 2008, and few episodes of falling prices.
- Stationarity tests are inconclusive for Azerbaijan and Kazakhstan. Robustness checks reduce this concern but do not resolve it.
- The three countries define and measure non-oil output differently.
- H4 and H5 were chosen after the first results were known.
- Price changes caused by supply and by demand are not separated.
- Many of the cited papers were read only as abstracts. The reference list says which.

Section 8 of the paper gives the full list.

## Reproduce the analysis

Requires Python 3.13. The commands are for Windows PowerShell, run from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run_all.py
```

On macOS or Linux, use `.venv/bin/python` instead of `.\.venv\Scripts\python`.

`run_all.py` takes about half a minute. It rebuilds the clean data, results, charts and `report/paper.md` from the saved raw files, then runs 28 checks. It gives the same numbers each time.

To rebuild the PDF as well (Windows, with Microsoft Edge or Google Chrome):

```powershell
.\.venv\Scripts\python scripts\build_pdf.py
```

To download the latest data, add `--refresh` to `run_all.py`. Publishers revise their figures, so results can change. The checks stop the run if a result no longer fits the paper's main statements, but the rest of the text must be reread.

## Project structure

| Path | Content |
|---|---|
| `report/` | The paper as PDF and Markdown |
| `report/source/` | `paper.md`, the text to edit (numbers are filled in from `results/`), and `references.json` |
| `data/raw/` | Files as downloaded, plus `manifest.csv` with address, date and checksum |
| `data/clean/` | Tidy data (`data_long.csv`), annual panel, quarterly data, and `coverage.csv` listing gaps |
| `scripts/` | Run in order: `collect`, `clean`, `analyse`, `channel`, `charts`, `paper`, `verify`. `build_pdf` is run separately |
| `results/` | Every statistic as CSV or JSON |
| `charts/` | All figures in the paper |

`analyse.py` holds the main regressions. `channel.py` holds the country tests, bootstrap, fiscal channel, asymmetry, sector and quarterly analyses.

## Authors

- **Parviz Aliyev:** research question, economic framework, hypotheses, literature research, interpretation of findings, policy implications, and writing.
- **Ibrahim Aliyev:** data collection and organisation, Python implementation, statistical analysis, robustness testing, visualisations, and reproducibility.

## Use of AI assistance

AI assistance was used for coding, analysis, literature checks and drafting. The authors are responsible for the content.

## Citation

> Aliyev, P. and Aliyev, I. (2026). *Oil Prices and Non-Oil Growth in Azerbaijan: Evidence from Annual and Quarterly Data, 2001–2025*. Working paper.

## Rights

No licence has been chosen yet for the code and text. The files in `data/raw/` belong to their publishers and are included only so that the results can be reproduced. Their terms of use apply; see [data/SOURCES.md](data/SOURCES.md).
