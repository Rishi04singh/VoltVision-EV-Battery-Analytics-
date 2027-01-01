# VoltVision — EV Battery-Swapping Analytics (VoltRelay Energy)

End-to-end data analytics project for the **Gradient Learnings Data Analytics Hackathon**, analyzing **3.88M swap events** (Jan 2024 – Jun 2025) across 6 Indian cities, 152 swap stations, 20,000 riders, and 6,500 battery packs.

## Project Roadmap (3 Parts)
1. **Part 1 (Done):** Data Audit, Reusable Cleaning Pipeline & Core Question 1 (*Network Performance Over Time*)
2. **Part 2 (Next):** Deep-Dive Core Questions 2–6 (service failures, station/geo patterns, battery & supplier cohorts, pricing & fleet partner economics, new-rider retention root causes)
3. **Part 3 (Planned):** Budget decision evaluation, anomalies, optional Hinglish/English support-ticket text analysis, final report & 3-minute presentation script

## Part 1 Highlights
- **3,877,013 raw swap events → 3,813,995 clean active rows** (compressed to Parquet: `swap_events` dropped from 729 MB → 194 MB)
- Fixed **139,490** firmware `v3.2.0` timestamps shifted `-5h30m` across 60 stations (Mar 10 – Apr 14, 2025)
- Flagged **62,031** `STN-TST*` test-station events & **987** `offline_batch` near-duplicates
- Standardized **21 city-name variants → 6 canonical cities** (585 rider rows)
- Cleaned **15,526** `km_since_last_swap` outliers & clipped **9,853** `>100%` SoC/SoH sensor readings
- Preserved `NaN` for missing telemetry (46,371 rows) & documented MNAR bias in `csat_score` (65.6% missing)

### Key Charts (Part 1)
![Firmware Timezone Fix](outputs/part1/figures/01_firmware_tz_fix_verification.png)
![Network Performance Over Time](outputs/part1/figures/02_network_overview_monthly.png)
![City Failure Rates & MNAR CSAT](outputs/part1/figures/04_city_and_csat_data_quality.png)

## Quickstart
1. Place the 8 raw hackathon CSV files in the project root (excluded from Git via `.gitignore`).
2. Run the pipeline:
   ```bash
   python src/01_data_audit.py
   python src/02_clean_and_prepare.py
   python src/03_part1_eda_and_q1.py
   ```
3. Open `notebooks/01_data_audit_cleaning_and_eda.ipynb` and click **Run All**.

## Repository Structure
```
├── notebooks/
│   └── 01_data_audit_cleaning_and_eda.ipynb
├── src/
│   ├── 01_data_audit.py
│   ├── 02_clean_and_prepare.py
│   ├── 03_part1_eda_and_q1.py
│   └── build_part1_notebook.py
└── outputs/
    └── part1/
        ├── PART1_SUMMARY.md
        ├── cleaning_report.json
        ├── data_audit_summary.json
        ├── monthly_network_kpis.csv
        ├── city_summary_kpis.csv
        ├── firmware_tz_verification.csv
        ├── part1_metrics.json
        └── figures/
```
