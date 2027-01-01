"""
Part 1 - Step 1: Comprehensive Data Audit for VoltRelay Energy Dataset.
Checks shapes, columns, missingness, date ranges, keys, and quantifies every
documented data quality issue before cleaning.
"""
from pathlib import Path
import json
import pandas as pd
import numpy as np

DATA_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = DATA_DIR / "outputs" / "part1"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def sep(title: str):
    print("\n" + "=" * 78)
    print(f"  {title}")
    print("=" * 78)


def main():
    audit_summary = {}

    # 1. Load small/medium dimension & context tables
    sep("1. SMALL & MEDIUM TABLES OVERVIEW")
    small_tables = [
        "fleet_partners.csv",
        "stations.csv",
        "city_daily_context.csv",
        "batteries.csv",
        "riders.csv",
        "support_tickets.csv",
    ]
    dfs = {}
    for fname in small_tables:
        df = pd.read_csv(DATA_DIR / fname)
        dfs[fname] = df
        null_pct = (df.isna().mean() * 100).round(2)
        non_zero_nulls = null_pct[null_pct > 0].to_dict()
        print(f"\n{fname}: {df.shape[0]:,} rows x {df.shape[1]} cols")
        print(f"  Columns: {list(df.columns)}")
        if non_zero_nulls:
            print(f"  Missing (%): {non_zero_nulls}")
        else:
            print("  Missing (%): None")
        audit_summary[fname] = {
            "rows": int(df.shape[0]),
            "cols": int(df.shape[1]),
            "missing_pct": non_zero_nulls,
        }

    # 2. Check riders.home_city spellings
    sep("2. DATA QUALITY: riders.home_city SPELLINGS")
    riders = dfs["riders.csv"]
    print(riders["home_city"].value_counts(dropna=False).to_string())
    audit_summary["riders_home_city_raw"] = riders["home_city"].value_counts(dropna=False).to_dict()

    # 3. Check stations test stations & firmware
    sep("3. DATA QUALITY: stations.csv TEST STATIONS & ATTRIBUTES")
    stations = dfs["stations.csv"]
    test_stns = stations[stations["station_id"].str.startswith("STN-TST", na=False)]
    print(f"Test stations (STN-TST*): {len(test_stns)}")
    if len(test_stns) > 0:
        print(test_stns[["station_id", "city", "zone", "expansion_wave", "charger_generation", "firmware_version", "commissioned_date", "decommissioned_date"]].to_string(index=False))
    print("\nCanonical cities in stations.csv:", sorted(stations["city"].dropna().unique().tolist()))
    print("Expansion waves:\n", stations["expansion_wave"].value_counts(dropna=False).to_string())
    print("\nCharger generations:\n", stations["charger_generation"].value_counts(dropna=False).to_string())
    print("\nFirmware versions:\n", stations["firmware_version"].value_counts(dropna=False).to_string())
    audit_summary["test_stations"] = test_stns["station_id"].tolist()

    # 4. Check support_tickets CSAT MNAR & category
    sep("4. DATA QUALITY: support_tickets.csv CSAT & CATEGORIES")
    tickets = dfs["support_tickets.csv"]
    print(f"Total tickets: {len(tickets):,}")
    print(f"CSAT missing: {tickets['csat_score'].isna().mean()*100:.2f}%")
    print("CSAT presence by resolution_status:")
    print(tickets.groupby("resolution_status")["csat_score"].agg(
        total="size",
        has_csat=lambda s: s.notna().sum(),
        pct_has_csat=lambda s: round(s.notna().mean() * 100, 2),
        mean_csat="mean",
    ).to_string())
    has_csat = tickets["csat_score"].notna()
    res_with_csat = tickets.loc[has_csat & tickets["resolution_hours"].notna(), "resolution_hours"]
    res_without_csat = tickets.loc[~has_csat & tickets["resolution_hours"].notna(), "resolution_hours"]
    print(f"\nMedian resolution_hours WITH csat_score:    {res_with_csat.median():.2f}h (mean {res_with_csat.mean():.2f}h)")
    print(f"Median resolution_hours WITHOUT csat_score: {res_without_csat.median():.2f}h (mean {res_without_csat.mean():.2f}h)")
    print("\nCategory distribution:")
    print(tickets["category"].value_counts(dropna=False).to_string())
    print("\nrider_comment non-null count:", int(tickets["rider_comment"].notna().sum()))
    audit_summary["tickets_csat_missing_pct"] = round(float(tickets["csat_score"].isna().mean() * 100), 2)
    audit_summary["tickets_median_res_with_csat"] = round(float(res_with_csat.median()), 2)
    audit_summary["tickets_median_res_without_csat"] = round(float(res_without_csat.median()), 2)

    # 5. Audit station_hourly_status.csv
    sep("5. AUDIT: station_hourly_status.csv")
    shs = pd.read_csv(DATA_DIR / "station_hourly_status.csv")
    print(f"Shape: {shs.shape[0]:,} rows x {shs.shape[1]} cols")
    print(f"Date range: {shs['hour_start'].min()} to {shs['hour_start'].max()}")
    print("telemetry_status distribution:")
    print(shs["telemetry_status"].value_counts(dropna=False).to_string())
    print("\nMissing (%) by column:")
    shs_nulls = (shs.isna().mean() * 100).round(2)
    print(shs_nulls[shs_nulls > 0].to_string())
    shs_test = shs["station_id"].str.startswith("STN-TST", na=False).sum()
    print(f"\nRows from STN-TST* test stations: {shs_test:,}")
    audit_summary["station_hourly_status.csv"] = {
        "rows": int(shs.shape[0]),
        "cols": int(shs.shape[1]),
        "missing_pct": shs_nulls[shs_nulls > 0].to_dict(),
        "telemetry_status": shs["telemetry_status"].value_counts(dropna=False).to_dict(),
        "test_station_rows": int(shs_test),
    }
    del shs

    # 6. Audit swap_events.csv (memory-friendly usecols where possible)
    sep("6. AUDIT: swap_events.csv")
    se_cols = pd.read_csv(DATA_DIR / "swap_events.csv", nrows=0).columns.tolist()
    print(f"Columns ({len(se_cols)}): {se_cols}")
    se = pd.read_csv(
        DATA_DIR / "swap_events.csv",
        usecols=[
            "event_id", "rider_id", "station_id", "event_ts", "event_type",
            "battery_in_id", "battery_out_id", "soc_in_pct", "soc_out_pct",
            "soh_in_pct", "soh_out_pct", "km_since_last_swap",
            "tariff_code", "list_price_inr", "discount_inr", "amount_charged_inr",
            "energy_to_recharge_kwh", "station_firmware", "sync_mode",
        ],
        dtype={
            "event_type": "category",
            "tariff_code": "category",
            "station_firmware": "category",
            "sync_mode": "category",
        },
    )
    print(f"Shape: {se.shape[0]:,} rows")
    print(f"event_id unique: {se['event_id'].nunique():,} (dupes: {se['event_id'].duplicated().sum():,})")
    print(f"event_ts range: {se['event_ts'].min()} to {se['event_ts'].max()}")
    print("\nevent_type distribution:")
    et_vc = se["event_type"].value_counts(dropna=False)
    for k, v in et_vc.items():
        print(f"  {k:30s}: {v:>10,} ({v/len(se)*100:5.2f}%)")

    # Test station rows in swap_events
    se_test_mask = se["station_id"].str.startswith("STN-TST", na=False)
    print(f"\nRows at STN-TST* test stations: {se_test_mask.sum():,}")
    if se_test_mask.sum() > 0:
        print(se.loc[se_test_mask, ["station_id", "amount_charged_inr", "event_type"]].groupby(["station_id", "event_type"], observed=True).size().to_string())

    # Firmware v3.2.0 timezone bug window
    se_ts = pd.to_datetime(se["event_ts"])
    fw_mask = (
        (se["station_firmware"] == "v3.2.0")
        & (se_ts >= "2025-03-10")
        & (se_ts < "2025-04-15")
    )
    print(f"\nFirmware v3.2.0 rows in 2025-03-10..2025-04-14: {fw_mask.sum():,}")
    print(f"  Unique stations affected: {se.loc[fw_mask, 'station_id'].nunique()}")
    if fw_mask.sum() > 0:
        print("  Mean hour_of_day (v3.2.0 in window):", round(float(se_ts[fw_mask].dt.hour.mean()), 2))
        other_mask = (se["station_firmware"] != "v3.2.0") & (se_ts >= "2025-03-10") & (se_ts < "2025-04-15") & (~se_test_mask)
        print("  Mean hour_of_day (other fw in window):", round(float(se_ts[other_mask].dt.hour.mean()), 2))
        print("  Peak hour (v3.2.0 in window):", int(se_ts[fw_mask].dt.hour.mode().iloc[0]))
        print("  Peak hour (other fw in window):", int(se_ts[other_mask].dt.hour.mode().iloc[0]))

    # sync_mode distribution
    print("\nsync_mode distribution:")
    print(se["sync_mode"].value_counts(dropna=False).to_string())

    # Near-duplicates check: sort by rider_id, station_id, battery_in_id, event_ts
    se["_ts"] = se_ts
    offline_count = int((se["sync_mode"] == "offline_batch").sum())
    se_sorted = se.sort_values(["rider_id", "station_id", "battery_in_id", "_ts"])
    same_group = (
        (se_sorted["rider_id"] == se_sorted["rider_id"].shift(1))
        & (se_sorted["station_id"] == se_sorted["station_id"].shift(1))
        & (se_sorted["battery_in_id"].fillna("__NONE__") == se_sorted["battery_in_id"].fillna("__NONE__").shift(1))
        & (se_sorted["battery_out_id"].fillna("__NONE__") == se_sorted["battery_out_id"].fillna("__NONE__").shift(1))
    )
    dt_sec = (se_sorted["_ts"] - se_sorted["_ts"].shift(1)).dt.total_seconds()
    near_dup_180 = same_group & (dt_sec >= 0) & (dt_sec <= 180)
    near_dup_600 = same_group & (dt_sec >= 0) & (dt_sec <= 600)
    print(f"\nNear-duplicate check (same rider, station, battery_in, battery_out):")
    print(f"  Within <= 180 sec (3 min):  {near_dup_180.sum():,}")
    print(f"  Within <= 600 sec (10 min): {near_dup_600.sum():,}")
    if near_dup_180.sum() > 0:
        print("  By sync_mode (<=180s):")
        print(se_sorted.loc[near_dup_180, "sync_mode"].value_counts().to_string())

    # Outliers in km_since_last_swap and SoC
    km = se["km_since_last_swap"]
    print("\nkm_since_last_swap outliers:")
    print(f"  Non-null: {km.notna().sum():,} | Missing: {km.isna().sum():,}")
    print(f"  Min: {km.min():.2f} | P1: {km.quantile(0.01):.2f} | Median: {km.median():.2f} | P99: {km.quantile(0.99):.2f} | Max: {km.max():.2f}")
    print(f"  Negative (< 0): {(km < 0).sum():,}")
    print(f"  Implausibly high (> 250 km): {(km > 250).sum():,}")
    print(f"  Implausibly high (> 300 km): {(km > 300).sum():,}")

    for col in ["soc_in_pct", "soc_out_pct", "soh_in_pct", "soh_out_pct"]:
        s = se[col]
        print(f"\n{col}: min={s.min():.2f}, max={s.max():.2f}, >100: {(s > 100).sum():,}, <0: {(s < 0).sum():,}")

    # Missingness in swap_events
    se_nulls = (se.drop(columns=["_ts"]).isna().mean() * 100).round(2)
    print("\nswap_events missing (%):")
    print(se_nulls[se_nulls > 0].to_string())

    # Check fleet_partners & city_daily_context quick preview
    sep("7. FLEET PARTNERS SUMMARY")
    print(dfs["fleet_partners.csv"].to_string(index=False))

    sep("8. CITY DAILY CONTEXT SUMMARY")
    cdc = dfs["city_daily_context.csv"]
    print(f"Cities: {sorted(cdc['city'].unique().tolist())}")
    print(f"Date range: {cdc['date'].min()} to {cdc['date'].max()}")

    audit_summary["swap_events.csv"] = {
        "rows": int(len(se)),
        "cols": int(len(se_cols)),
        "test_station_rows": int(se_test_mask.sum()),
        "fw_v320_window_rows": int(fw_mask.sum()),
        "offline_batch_rows": offline_count,
        "near_dup_180s": int(near_dup_180.sum()),
        "near_dup_600s": int(near_dup_600.sum()),
        "km_negative": int((km < 0).sum()),
        "km_gt_250": int((km > 250).sum()),
        "soc_in_gt_100": int((se["soc_in_pct"] > 100).sum()),
        "soc_out_gt_100": int((se["soc_out_pct"] > 100).sum()),
    }

    with open(OUT_DIR / "data_audit_summary.json", "w") as f:
        json.dump(audit_summary, f, indent=2, default=str)
    print(f"\nSaved audit summary to: {OUT_DIR / 'data_audit_summary.json'}")


if __name__ == "__main__":
    main()
