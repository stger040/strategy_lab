#!/usr/bin/env python3
"""Phase 3 baseline models and test-set evaluation for BTC daily returns."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from kraken_strategy_lab.ml.btc_daily_returns import (
    FEATURE_COLUMNS,
    TARGET_COLUMN,
    build_modeling_table,
    chronological_split,
    evaluate_long_flat_rule,
    evaluate_regression,
    fit_ridge_model,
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
        "--report-dir",
        type=Path,
        default=Path("reports"),
        help="Directory for markdown report output.",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=1.0,
        help="Ridge regularization alpha.",
    )
    return parser


def format_pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def main() -> None:
    args = build_parser().parse_args()
    args.report_dir.mkdir(parents=True, exist_ok=True)

    raw_df = load_kraken_daily_ohlcvt(args.input_csv)
    table = build_modeling_table(raw_df)
    split = chronological_split(table, train_ratio=0.8)

    y_train = split.train[TARGET_COLUMN].to_numpy()
    y_test = split.test[TARGET_COLUMN].to_numpy()

    preds = {
        "zero_baseline": np.zeros_like(y_test),
        "ret_lag_1_baseline": split.test["ret_lag_1"].to_numpy(),
    }

    ridge = fit_ridge_model(split.train, alpha=args.alpha)
    preds["ridge"] = ridge.predict(split.test[FEATURE_COLUMNS])

    report_metrics: dict[str, dict[str, float]] = {}
    report_pnl: dict[str, dict[str, float]] = {}
    for name, pred in preds.items():
        report_metrics[name] = evaluate_regression(y_test, pred)
        report_pnl[name] = evaluate_long_flat_rule(y_test, pred)

    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    report_path = args.report_dir / f"ml_btc_daily_baseline_{ts}.md"
    lines = [
        "# BTC Daily Returns Baseline Report",
        "",
        "## Dataset / split",
        f"- Input: `{args.input_csv}`",
        f"- Features: `{', '.join(FEATURE_COLUMNS)}`",
        f"- Target: `{TARGET_COLUMN}`",
        f"- Modeling rows: **{len(table):,}**",
        f"- Train rows: **{len(split.train):,}**",
        f"- Test rows: **{len(split.test):,}**",
        f"- Train date range: **{split.train['datetime_utc'].iloc[0]} → {split.train['datetime_utc'].iloc[-1]}**",
        f"- Test date range: **{split.test['datetime_utc'].iloc[0]} → {split.test['datetime_utc'].iloc[-1]}**",
        "",
        "## Test metrics",
        "",
        "| model | MAE | RMSE | directional accuracy | IC (corr) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, metrics in report_metrics.items():
        lines.append(
            f"| {name} | {metrics['mae']:.6f} | {metrics['rmse']:.6f} | "
            f"{format_pct(metrics['directional_accuracy'])} | {metrics['ic']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Test long-flat strategy vs buy-and-hold",
            "",
            "| model | strategy total return | buy-and-hold return | days in market |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, pnl in report_pnl.items():
        lines.append(
            f"| {name} | {format_pct(pnl['strategy_total_return'])} | "
            f"{format_pct(pnl['buy_hold_total_return'])} | "
            f"{pnl['strategy_days_in_market_pct']:.2f}% |"
        )

    lines.extend(
        [
            "",
            f"_Generated at {datetime.now(UTC).isoformat()}_",
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"Wrote baseline report: {report_path}")
    for name, metrics in report_metrics.items():
        print(
            f"{name}: mae={metrics['mae']:.6f} rmse={metrics['rmse']:.6f} "
            f"dir_acc={format_pct(metrics['directional_accuracy'])} ic={metrics['ic']:.4f}"
        )


if __name__ == "__main__":
    main()

