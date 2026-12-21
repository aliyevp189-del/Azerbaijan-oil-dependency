"""Shared paths and settings."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
RESULTS = ROOT / "results"
CHARTS = ROOT / "charts"
REPORT = ROOT / "report"

LAST_YEAR = 2025          # last complete year; later IMF values are forecasts and are dropped
START, END = 2001, 2025   # main sample: first year with an official non-oil growth figure
NAMES = {"AZE": "Azerbaijan", "KAZ": "Kazakhstan", "NOR": "Norway"}
