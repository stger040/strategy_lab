#!/usr/bin/env python3
"""Phase 1 EDA for Kraken XBTUSD daily OHLCVT data."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from kraken_strategy_lab.ml.btc_daily_returns import load_kraken_daily_ohlcvt, summarize_gaps


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-csv",
        type=Path,
        default=Path("data/raw/kraken_history/selected/XBTUSD_1440.csv"),
        help="Path to Kraken no-header OHLCVT csv.",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=Path("reports/ml_btc_daily_eda.md"),
        help="Where to write the markdown EDA summary.",
    )
    parser.add_argument(
        "--figures-dir",
        type=Path,
        default=Path("reports/figures"),
        help="Directory to save close/volume plots.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.figures_dir.mkdir(parents=True, exist_ok=True)
    args.report_path.parent.mkdir(parents=True, exist_ok=True)

    df = load_kraken_daily_ohlcvt(args.input_csv)
    dup_timestamps = int(df["timestamp"].duplicated().sum())
    null_count = int(df.isna().sum().sum())
    monotonic = bool(df["timestamp"].is_monotonic_increasing)
    gap_stats = summarize_gaps(df)
    gap_counts = (
        df["timestamp"].diff().dropna().div(86_400).value_counts().sort_index().head(10)
    )

    close_fig_path = args.figures_dir / "xbtusd_close.png"
    vol_fig_path = args.figures_dir / "xbtusd_volume.png"

    plt.figure(figsize=(12, 4))
    plt.plot(df["datetime_utc"], df["close"])
    plt.title("XBTUSD Daily Close (Kraken)")
    plt.xlabel("Date")
    plt.ylabel("Close (USD)")
    plt.tight_layout()
    plt.savefig(close_fig_path, dpi=140)
    plt.close()

    plt.figure(figsize=(12, 4))
    plt.plot(df["datetime_utc"], df["volume"])
    plt.title("XBTUSD Daily Volume (Kraken)")
    plt.xlabel("Date")
    plt.ylabel("Volume (BTC)")
    plt.tight_layout()
    plt.savefig(vol_fig_path, dpi=140)
    plt.close()

    lines = [
        "# Phase 1 EDA: Kraken XBTUSD 1440",
        "",
        f"- Input CSV: `{args.input_csv}`",
        f"- Rows: **{len(df):,}**",
        f"- Date range (UTC): **{df['datetime_utc'].iloc[0]}** → **{df['datetime_utc'].iloc[-1]}**",
        f"- Duplicate timestamps: **{dup_timestamps}**",
        f"- Total null cells: **{null_count}**",
        f"- Monotonic timestamps: **{monotonic}**",
        "",
        "## Gap statistics (consecutive row spacing in days)",
        f"- Mean spacing: **{gap_stats['mean_days']:.4f} days**",
        f"- Max spacing: **{gap_stats['max_days']:.1f} days**",
        f"- Non-1-day gaps: **{gap_stats['pct_non_1day']:.2f}%**",
        "",
        "### Most common day spacings (top 10)",
        "",
        "| delta_days | count |",
        "|---:|---:|",
    ]
    for delta, count in gap_counts.items():
        lines.append(f"| {delta:g} | {int(count):,} |")

    lines.extend(
        [
            "",
            "## Output plots",
            f"- Close: `{close_fig_path}`",
            f"- Volume: `{vol_fig_path}`",
            "",
        ]
    )
    args.report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"Wrote EDA report: {args.report_path}")
    print(f"Saved close plot: {close_fig_path}")
    print(f"Saved volume plot: {vol_fig_path}")


if __name__ == "__main__":
    main()

