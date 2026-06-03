#!/usr/bin/env python3
"""Phase 2 feature-table build for BTC daily return prediction."""

from __future__ import annotations

import argparse
from pathlib import Path

from kraken_strategy_lab.ml.btc_daily_returns import (
    FEATURE_COLUMNS,
    TARGET_COLUMN,
    build_modeling_table,
    chronological_split,
    load_kraken_daily_ohlcvt,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-csv",
        type=Path,
        default=Path("data/raw/kraken_history/selected/XBTUSD_1440.csv"),
        help="Path to Kraken no-header OHLCVT csv.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/ml"),
        help="Directory for modeling table and split outputs.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    raw_df = load_kraken_daily_ohlcvt(args.input_csv)
    table = build_modeling_table(raw_df)
    split = chronological_split(table, train_ratio=0.8)

    full_path = args.output_dir / "xbtusd_1440_modeling_table.csv"
    train_path = args.output_dir / "xbtusd_1440_train.csv"
    test_path = args.output_dir / "xbtusd_1440_test.csv"

    ordered_cols = ["timestamp", "datetime_utc"] + FEATURE_COLUMNS + [TARGET_COLUMN]
    table[ordered_cols].to_csv(full_path, index=False)
    split.train[ordered_cols].to_csv(train_path, index=False)
    split.test[ordered_cols].to_csv(test_path, index=False)

    print(f"Rows raw: {len(raw_df):,}")
    print(f"Rows modeling table (after warm-up + target drop): {len(table):,}")
    print(
        "Train/Test rows: "
        f"{len(split.train):,} / {len(split.test):,} "
        f"(split index: {split.split_index})"
    )
    print(
        "Train dates: "
        f"{split.train['datetime_utc'].iloc[0]} -> {split.train['datetime_utc'].iloc[-1]}"
    )
    print(
        "Test dates: "
        f"{split.test['datetime_utc'].iloc[0]} -> {split.test['datetime_utc'].iloc[-1]}"
    )
    print(f"Wrote table: {full_path}")
    print(f"Wrote split train: {train_path}")
    print(f"Wrote split test: {test_path}")


if __name__ == "__main__":
    main()

