# VoltRelay Energy Hackathon — Part 1 Summary

## What Was Built Today (Part 1 of 3)
1. **Full Data Audit** ([01_data_audit.py](file:///e:/gradient_learning_project_Future-GEN/src/01_data_audit.py)) — Audited all 8 CSV tables (`data_audit_summary.json`).
2. **Reusable Cleaning Pipeline** ([02_clean_and_prepare.py](file:///e:/gradient_learning_project_Future-GEN/src/02_clean_and_prepare.py)) — Handled all 9 documented data quality issues and exported compressed Parquet tables to `data_clean/` (3.88M raw events → **3,813,995 active clean rows**).
3. **Core Question 1 Analysis & Verification Charts** ([03_part1_eda_and_q1.py](file:///e:/gradient_learning_project_Future-GEN/src/03_part1_eda_and_q1.py)) — Generated `monthly_network_kpis.csv`, `city_summary_kpis.csv`, and 4 presentation-ready figures.
4. **Runnable Colab/Jupyter Notebook** ([01_data_audit_cleaning_and_eda.ipynb](file:///e:/gradient_learning_project_Future-GEN/notebooks/01_data_audit_cleaning_and_eda.ipynb)).

## Data Quality Fixes Applied
| Table | Issue | Action | Rows Affected |
| :--- | :--- | :--- | ---: |
| `stations` | Internal test stations (`STN-TST-01`, `STN-TST-02`) | Flagged `is_test_station=True` (excluded from KPIs) | 2 stations |
| `swap_events` | Internal test station events | Flagged `is_test_station=True` (excluded from KPIs) | 62,031 |
| `swap_events` | Firmware `v3.2.0` timezone shift (`-5h30m`, Mar 10 – Apr 14, 2025) | Added `+5h30m` IST; flagged `is_fw_tz_corrected=True` | 139,490 |
| `swap_events` | `offline_batch` near-duplicates (`<=180s`, same rider & station) | Flagged `is_near_dup_offline=True` (excluded from KPIs) | 987 |
| `swap_events` | `km_since_last_swap` outliers (`<0` or `>250 km`) | Set to `NaN` in `km_clean`; flagged `km_is_outlier=True` | 15,526 |
| `swap_events` | Sensor calibration drift (`>100%` SoC/SoH) | Clipped to `100.0%` in `*_clean` columns | 9,853 |
| `riders` | Inconsistent `home_city` spellings | Mapped `21` raw strings → `6` canonical cities | 585 |
| `station_hourly_status` | Partial/missing telemetry | Preserved `NaN` (no zero-fill); added `telemetry_is_complete` | 46,371 |
| `support_tickets` | MNAR `csat_score` (65.6% missing; slower tickets omit CSAT) | Preserved `NaN`; added `csat_missing` flag | 28,871 |

## Key Part 1 Findings (Core Question 1)
- **Strong top-line growth:** Completed swaps rose **+192.9%** (`103,488` → `303,088`/month) and gross revenue rose **+217.6%** (`₹0.62 Cr` → `₹1.97 Cr`/month) as active stations expanded from `90` to `149`. Total revenue over 18 months: **₹22.91 Cr** (`3,585,756` completed swaps, `94.02%` overall completion).
- **Severe seasonal failure spikes:** Non-completion rate jumped from **~4.4%** in cool months to **12.39% in May 2024** and **9.97% in May 2025** (`8.60%` in Jun 2025), driven primarily by `failed_no_charged_battery` and `abandoned_queue`.
- **Geographic hotspot:** Jaipur (**7.8%** fail), Delhi NCR (**7.4%**), and Hyderabad (**6.7%**) have much higher failure rates than Mumbai (**4.4%**), Bengaluru (**4.6%**), and Pune (**5.0%**).
- **Early pricing/margin signal:** Average revenue per swap jumped in **July 2024** (`₹59.81` → `₹65.05`, base price change), then dipped in **November 2024** (`₹66.26` → `₹64.61`, exact month **FP-03 ZipDrop's** discount rose from `12%` → `28%`). Part 2 will layer in fixed station costs and exact battery cohort wear costs.

## Next Step: Part 2
- **Core Q2:** Service failures by station, hour of day, season, and vehicle class
- **Core Q3:** Station & geographic patterns (charger generation, expansion waves, turnaround time, complaints)
- **Core Q4:** Battery & equipment performance (SoH, cycles, supplier, manufacturing lot, delivered range)
- **Core Q5:** Pricing & partner economics (base price change, peak/off-peak pilot, ZipDrop amendment, true contribution margin)
- **Core Q6:** Root-cause analysis of new-rider retention
