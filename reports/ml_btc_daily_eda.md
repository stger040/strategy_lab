# Phase 1 EDA: Kraken XBTUSD 1440

- Input CSV: `/home/ubuntu/.cursor/projects/workspace/uploads/XBTUSD_1440_546e.csv`
- Rows: **4,457**
- Date range (UTC): **2013-10-06 00:00:00+00:00** → **2025-12-31 00:00:00+00:00**
- Duplicate timestamps: **0**
- Total null cells: **0**
- Monotonic timestamps: **True**

## Gap statistics (consecutive row spacing in days)
- Mean spacing: **1.0029 days**
- Max spacing: **3.0 days**
- Non-1-day gaps: **0.27%**

### Most common day spacings (top 10)

| delta_days | count |
|---:|---:|
| 1 | 4,444 |
| 2 | 11 |
| 3 | 1 |

## Output plots
- Close: `reports/figures/xbtusd_close.png`
- Volume: `reports/figures/xbtusd_volume.png`
