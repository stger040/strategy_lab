# BTC Daily Returns Baseline Report

## Dataset / split
- Input: `/home/ubuntu/.cursor/projects/workspace/uploads/XBTUSD_1440_546e.csv`
- Features: `ret_lag_1, ret_lag_2, ret_lag_5, volatility_20d, range_pct, close_in_range, volume_ratio_20d, sma_distance_20d, momentum_20d`
- Target: `target_fwd_log_return_1d`
- Modeling rows: **4,436**
- Train rows: **3,548**
- Test rows: **888**
- Train date range: **2013-10-27 00:00:00+00:00 → 2023-07-25 00:00:00+00:00**
- Test date range: **2023-07-26 00:00:00+00:00 → 2025-12-30 00:00:00+00:00**

## Test metrics

| model | MAE | RMSE | directional accuracy | IC (corr) |
|---|---:|---:|---:|---:|
| zero_baseline | 0.017097 | 0.024279 | 49.10% | nan |
| ret_lag_1_baseline | 0.026017 | 0.035228 | 47.64% | -0.0555 |
| ridge | 0.017105 | 0.024258 | 52.36% | 0.0454 |

## Test long-flat strategy vs buy-and-hold

| model | strategy total return | buy-and-hold return | days in market |
|---|---:|---:|---:|
| zero_baseline | 0.00% | 198.27% | 0.00% |
| ret_lag_1_baseline | 59.03% | 198.27% | 51.01% |
| ridge | 110.92% | 198.27% | 55.74% |

_Generated at 2026-06-03T06:45:05.527155+00:00_