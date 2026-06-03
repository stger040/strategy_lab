"""Pipeline utilities for Bitcoin daily return prediction from OHLCVT bars."""

from __future__ import annotations

from dataclasses import dataclass
from math import floor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from kraken_strategy_lab.data.kraken_ohlcvt import OHLCVT_NAMES

FEATURE_COLUMNS = [
    "ret_lag_1",
    "ret_lag_2",
    "ret_lag_5",
    "volatility_20d",
    "range_pct",
    "close_in_range",
    "volume_ratio_20d",
    "sma_distance_20d",
    "momentum_20d",
]
TARGET_COLUMN = "target_fwd_log_return_1d"


@dataclass(frozen=True)
class SplitResult:
    """Container for chronological train/test split outputs."""

    train: pd.DataFrame
    test: pd.DataFrame
    split_index: int


def load_kraken_daily_ohlcvt(path: str | Path) -> pd.DataFrame:
    """Load a Kraken no-header OHLCVT CSV with canonical names and UTC datetime."""
    data_path = Path(path)
    df = pd.read_csv(data_path, header=None, names=OHLCVT_NAMES)
    df["datetime_utc"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def summarize_gaps(df: pd.DataFrame) -> dict[str, float | int]:
    """Compute gap statistics between consecutive rows in day units."""
    day_deltas = df["timestamp"].diff().dropna().div(86_400)
    if day_deltas.empty:
        return {
            "count": 0,
            "mean_days": 0.0,
            "max_days": 0.0,
            "pct_non_1day": 0.0,
        }
    return {
        "count": int(day_deltas.shape[0]),
        "mean_days": float(day_deltas.mean()),
        "max_days": float(day_deltas.max()),
        "pct_non_1day": float((day_deltas != 1.0).mean() * 100.0),
    }


def build_modeling_table(df: pd.DataFrame) -> pd.DataFrame:
    """Build features and 1-day forward return target with no lookahead in features."""
    frame = df.copy()
    log_close = np.log(frame["close"])
    daily_log_return = log_close.diff()

    frame["ret_lag_1"] = daily_log_return
    frame["ret_lag_2"] = daily_log_return.shift(1)
    frame["ret_lag_5"] = daily_log_return.shift(4)
    frame["volatility_20d"] = daily_log_return.rolling(20).std()

    frame["range_pct"] = (frame["high"] - frame["low"]) / frame["close"]
    bar_range = frame["high"] - frame["low"]
    close_in_range = (frame["close"] - frame["low"]) / bar_range
    frame["close_in_range"] = close_in_range.where(bar_range != 0.0, 0.5)

    volume_sma_20 = frame["volume"].rolling(20).mean()
    frame["volume_ratio_20d"] = frame["volume"] / volume_sma_20

    sma_20 = frame["close"].rolling(20).mean()
    frame["sma_distance_20d"] = (frame["close"] - sma_20) / sma_20
    frame["momentum_20d"] = daily_log_return.rolling(20).sum()

    frame[TARGET_COLUMN] = log_close.shift(-1) - log_close

    modeling_table = frame.dropna(subset=FEATURE_COLUMNS + [TARGET_COLUMN]).reset_index(
        drop=True
    )
    return modeling_table


def chronological_split(df: pd.DataFrame, train_ratio: float = 0.8) -> SplitResult:
    """Split a table chronologically without shuffling."""
    split_idx = floor(len(df) * train_ratio)
    return SplitResult(
        train=df.iloc[:split_idx].copy(),
        test=df.iloc[split_idx:].copy(),
        split_index=split_idx,
    )


def evaluate_regression(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Return core regression metrics for noisy return prediction."""
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(np.square(err))))
    direction = float(np.mean((y_true > 0) == (y_pred > 0)))
    ic = float(np.corrcoef(y_true, y_pred)[0, 1]) if np.std(y_pred) > 0 else np.nan
    return {
        "mae": mae,
        "rmse": rmse,
        "directional_accuracy": direction,
        "ic": ic,
    }


def evaluate_long_flat_rule(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Evaluate a simple long-flat strategy and compare with buy-and-hold."""
    signal = (y_pred > 0).astype(float)
    strategy_log_returns = y_true * signal
    buy_hold_log_returns = y_true

    strategy_total = float(np.exp(strategy_log_returns.sum()) - 1.0)
    buy_hold_total = float(np.exp(buy_hold_log_returns.sum()) - 1.0)
    return {
        "strategy_total_return": strategy_total,
        "buy_hold_total_return": buy_hold_total,
        "strategy_days_in_market_pct": float(signal.mean() * 100.0),
    }


def fit_ridge_model(
    train_df: pd.DataFrame,
    alpha: float = 1.0,
) -> Pipeline:
    """Fit a standardized Ridge baseline model."""
    model = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("ridge", Ridge(alpha=alpha)),
        ]
    )
    model.fit(train_df[FEATURE_COLUMNS], train_df[TARGET_COLUMN])
    return model

