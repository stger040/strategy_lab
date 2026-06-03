# strategy_lab

ML workflow for predicting **1-day forward Bitcoin log returns** from Kraken
XBTUSD daily OHLCVT data.

## Quick start

```bash
python -m pip install -e .
```

## Data expectations

- Input CSV has **no header** and columns ordered:
  `timestamp,open,high,low,close,volume,trades`
- Default location:
  `data/raw/kraken_history/selected/XBTUSD_1440.csv`

For this cloud handoff run, the uploaded dataset path is:
`/home/ubuntu/.cursor/projects/workspace/uploads/XBTUSD_1440_546e.csv`

## Phase scripts

### 1) EDA

```bash
python scripts/ml_btc_daily_eda.py \
  --input-csv /home/ubuntu/.cursor/projects/workspace/uploads/XBTUSD_1440_546e.csv
```

Outputs:
- `reports/ml_btc_daily_eda.md`
- `reports/figures/xbtusd_close.png`
- `reports/figures/xbtusd_volume.png`

### 2) Modeling table + chronological split

```bash
python scripts/ml_btc_daily_features.py \
  --input-csv /home/ubuntu/.cursor/projects/workspace/uploads/XBTUSD_1440_546e.csv
```

Outputs under `data/processed/ml/`:
- `xbtusd_1440_modeling_table.csv`
- `xbtusd_1440_train.csv`
- `xbtusd_1440_test.csv`

### 3) Baselines (zero, ret_lag_1, Ridge)

```bash
python scripts/ml_btc_daily_baseline.py \
  --input-csv /home/ubuntu/.cursor/projects/workspace/uploads/XBTUSD_1440_546e.csv
```

Outputs:
- timestamped markdown report at `reports/ml_btc_daily_baseline_<timestamp>.md`
