#!/usr/bin/env python3
"""Run the NordicGreen Hub local PoC pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from poc.config import DB_PATH
from poc.pipeline import print_report, run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="NordicGreen Hub local PoC")
    parser.add_argument("--batch-id", help="Optional explicit batch id. Default is derived from source checksums.")
    parser.add_argument("--db-path", default=str(DB_PATH), help="SQLite database path")
    args = parser.parse_args()
    summary = run_pipeline(batch_id=args.batch_id, db_path=Path(args.db_path))
    print_report(summary)


if __name__ == "__main__":
    main()
