"""Run the whole project: python run_all.py [--refresh]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "scripts"))
import analyse  # noqa: E402
import channel  # noqa: E402
import charts  # noqa: E402
import clean  # noqa: E402
import collect  # noqa: E402
import paper  # noqa: E402
import verify  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--refresh", action="store_true", help="download all raw data again")
collect.main(p.parse_args().refresh)
for stage in (clean, analyse, channel, charts, paper, verify):
    stage.main()
