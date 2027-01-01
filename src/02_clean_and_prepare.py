"""
Part 1 - Step 2: Reusable Data Cleaning & Feature Preparation Pipeline.
Cleans all 8 VoltRelay Energy tables, applies all documented data quality fixes
with full audit logging, and saves compressed Parquet files to data_clean/.
"""
from pathlib import Path
import json
import time
import pandas as pd
import numpy as np

DATA_DIR = Path(__file__).resolve().parent.parent
CLEAN_DIR = DATA_DIR / "data_clean"
OUT_DIR = DATA_DIR / "outputs" / "part1"
CLEAN_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "delhi ncr": "Delhi NCR",
    "delhi": "Delhi NCR",
    "new delhi": "Delhi NCR",
    "gurgaon": "Delhi NCR",
    "gurugram": "Delhi NCR",
    "noida": "Delhi NCR",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "pune": "Pune",
    "pun": "Pune",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "mum": "Mumbai",
    "jaipur": "Jaipur",
    "jai": "Jaipur",
}


def standardize_city(val):
    if pd.isna(val):
        return np.nan
    key = str(val).strip().lower()
    return CITY_MAP.get(key, str(val).strip())


def main():
    t0 = time.time()
    report = {"steps": []}

    # 1. fleet_partners.csv
    print("[1/8] Cleaning fleet_partners.csv ...")
    fp = pd.read_csv(DATA_DIR / "fleet_partners.csv")
    fp["contract_start_date"] = pd.to_datetime(fp["contract_start_date"])
    fp["amendment_date"] = pd.to_datetime(fp["amendment_date"])
    fp["peak_surcharge_billable_bool"] = fp["peak_surcharge_billable"].eq("Y")
    fp.to_parquet(CLEAN_DIR / "fleet_partners_clean.parquet", index=False)

    # 2. city_daily_context.csv
    print("[2/8] Cleaning city_daily_context.csv ...")
    cdc = pd.read_csv(DATA_DIR / "city_daily_context.csv")
    cdc["date"] = pd.to_datetime(cdc["date"])
    cdc.to_parquet(CLEAN_DIR / "city_daily_context_clean.parquet", index=False)

    # 3. stations.csv
    print("[3/8] Cleaning stations.csv ...")
    stations = pd.read_csv(DATA_DIR / "stations.csv")
    stations["commissioned_date"] = pd.to_datetime(stations["commissioned_date"])
    stations["decommissioned_date"] = pd.to_datetime(stations["decommissioned_date"])
    stations["firmware_updated_date"] = pd.to_datetime(stations["firmware_updated_date"])
    stations["competitor_within_1_5km_since"] = pd.to_datetime(stations["competitor_within_1_5km_since"])
    stations["is_test_station"] = stations["station_id"].str.startswith("STN-TST", na=False)
    n_test_stns = int(stations["is_test_station"].sum())
    stations.to_parquet(CLEAN_DIR / "stations_clean.parquet", index=False)
    report["steps"].append({
        "table": "stations",
        "issue": "Internal test stations (STN-TST*)",
        "action": "Flagged with is_test_station=True (excluded from network KPIs by default)",
        "count_affected": n_test_stns,
    })

    # 4. batteries.csv
    print("[4/8] Cleaning batteries.csv ...")
    bat = pd.read_csv(DATA_DIR / "batteries.csv")
    bat["manufacture_date"] = pd.to_datetime(bat["manufacture_date"])
    bat["commission_date"] = pd.to_datetime(bat["commission_date"])
    bat["retired_date"] = pd.to_datetime(bat["retired_date"])
    bat["is_retired"] = bat["retired_date"].notna()
    bat["soh_loss_pct"] = bat["initial_soh_pct"].clip(upper=100.0) - bat["current_soh_pct"].clip(upper=100.0)
    bat.to_parquet(CLEAN_DIR / "batteries_clean.parquet", index=False)

    # 5. riders.csv
    print("[5/8] Cleaning riders.csv ...")
    riders = pd.read_csv(DATA_DIR / "riders.csv")
    raw_unique_cities = int(riders["home_city"].nunique(dropna=True))
    riders["home_city_clean"] = riders["home_city"].apply(standardize_city)
    clean_unique_cities = int(riders["home_city_clean"].nunique(dropna=True))
    n_city_standardized = int((riders["home_city"] != riders["home_city_clean"]).sum())
    riders["signup_date"] = pd.to_datetime(riders["signup_date"])
    riders["is_fleet_rider"] = riders["partner_id"].notna()
    riders.to_parquet(CLEAN_DIR / "riders_clean.parquet", index=False)
    report["steps"].append({
        "table": "riders",
        "issue": "Inconsistent home_city spellings",
        "action": f"Mapped {raw_unique_cities} raw strings -> {clean_unique_cities} canonical cities",
        "count_affected": n_city_standardized,
    })

    # 6. support_tickets.csv
    print("[6/8] Cleaning support_tickets.csv ...")
    tickets = pd.read_csv(DATA_DIR / "support_tickets.csv")
    tickets["created_ts"] = pd.to_datetime(tickets["created_ts"])
    tickets["created_date"] = tickets["created_ts"].dt.normalize()
    tickets["csat_missing"] = tickets["csat_score"].isna()
    tickets["is_test_station"] = tickets["station_id"].str.startswith("STN-TST", na=False)
    tickets.to_parquet(CLEAN_DIR / "support_tickets_clean.parquet", index=False)
    report["steps"].append({
        "table": "support_tickets",
        "issue": "MNAR csat_score & unverified agent category",
        "action": "Preserved NaN values (no imputation); added csat_missing flag",
        "count_affected": int(tickets["csat_missing"].sum()),
    })

    # 7. station_hourly_status.csv
    print("[7/8] Cleaning station_hourly_status.csv ...")
    shs = pd.read_csv(DATA_DIR / "station_hourly_status.csv")
    shs["hour_start"] = pd.to_datetime(shs["hour_start"])
    shs["hour_date"] = shs["hour_start"].dt.normalize()
    shs["is_test_station"] = shs["station_id"].str.startswith("STN-TST", na=False)
    shs["telemetry_is_complete"] = shs["telemetry_status"].eq("ok")
    n_partial_missing = int((~shs["telemetry_is_complete"]).sum())
    shs.to_parquet(CLEAN_DIR / "station_hourly_status_clean.parquet", index=False)
    report["steps"].append({
        "table": "station_hourly_status",
        "issue": "Partial/missing telemetry rows (do NOT fill with 0)",
        "action": "Preserved NaN values; added telemetry_is_complete flag & is_test_station flag",
        "count_affected": n_partial_missing,
    })
    del shs

    # 8. swap_events.csv
    print("[8/8] Cleaning swap_events.csv (3.88M rows) ...")
    se = pd.read_csv(
        DATA_DIR / "swap_events.csv",
        dtype={
            "event_type": "category",
            "tariff_code": "category",
            "payment_mode": "category",
            "station_firmware": "category",
            "sync_mode": "category",
        },
    )
    raw_rows = int(len(se))

    # Parse timestamp & preserve raw copy of hour for verification
    se["event_ts_raw"] = pd.to_datetime(se["event_ts"])
    se.drop(columns=["event_ts"], inplace=True)

    # Flag test stations
    se["is_test_station"] = se["station_id"].str.startswith("STN-TST", na=False)
    n_se_test = int(se["is_test_station"].sum())

    # Fix firmware v3.2.0 timezone bug (+5h30m between 2025-03-10 and 2025-04-14 inclusive)
    fw_tz_mask = (
        (se["station_firmware"] == "v3.2.0")
        & (se["event_ts_raw"] >= "2025-03-10")
        & (se["event_ts_raw"] < "2025-04-15")
    )
    se["is_fw_tz_corrected"] = fw_tz_mask
    se["event_ts"] = se["event_ts_raw"].copy()
    se.loc[fw_tz_mask, "event_ts"] = se.loc[fw_tz_mask, "event_ts_raw"] + pd.Timedelta(hours=5, minutes=30)
    n_fw_fixed = int(fw_tz_mask.sum())

    # Save before/after hourly profile for verification plot
    tz_check = pd.DataFrame({
        "hour_v320_raw": se.loc[fw_tz_mask, "event_ts_raw"].dt.hour.value_counts().sort_index(),
        "hour_v320_fixed": se.loc[fw_tz_mask, "event_ts"].dt.hour.value_counts().sort_index(),
        "hour_other_fw": se.loc[
            (se["station_firmware"] != "v3.2.0")
            & (se["event_ts_raw"] >= "2025-03-10")
            & (se["event_ts_raw"] < "2025-04-15")
            & (~se["is_test_station"]),
            "event_ts_raw"
        ].dt.hour.value_counts().sort_index(),
    }).fillna(0)
    tz_check.to_csv(OUT_DIR / "firmware_tz_verification.csv")

    # Drop raw timestamp to save RAM/disk
    se.drop(columns=["event_ts_raw"], inplace=True)

    # Derive time dimensions
    se["event_date"] = se["event_ts"].dt.normalize()
    se["year_month"] = se["event_ts"].dt.to_period("M").astype(str)
    se["event_hour"] = se["event_ts"].dt.hour.astype("int8")
    se["is_completed"] = se["event_type"].eq("swap_completed")

    # Flag near-duplicates (offline_batch retry within 180s for same rider & station)
    se.sort_values(["rider_id", "station_id", "event_ts"], inplace=True)
    same_rs = (se["rider_id"] == se["rider_id"].shift(1)) & (se["station_id"] == se["station_id"].shift(1))
    dt_sec = (se["event_ts"] - se["event_ts"].shift(1)).dt.total_seconds()
    near_dup_offline = same_rs & (dt_sec >= 0) & (dt_sec <= 180) & (se["sync_mode"] == "offline_batch")
    se["is_near_dup_offline"] = near_dup_offline
    n_near_dup = int(near_dup_offline.sum())

    # Restore natural event_id ordering for clean storage
    se.sort_values("event_ts", inplace=True)
    se.reset_index(drop=True, inplace=True)

    # Outlier cleaning: km_since_last_swap (valid range: 0 to 250 km)
    km = se["km_since_last_swap"]
    km_outlier_mask = km.notna() & ((km < 0) | (km > 250))
    se["km_is_outlier"] = km_outlier_mask
    se["km_clean"] = km.where(~km_outlier_mask, np.nan)
    n_km_outliers = int(km_outlier_mask.sum())

    # Sensor drift clipping: SoC / SoH > 100% clipped to 100.0%
    n_soc_out_clip = int((se["soc_out_pct"] > 100).sum())
    n_soh_in_clip = int((se["soh_in_pct"] > 100).sum())
    n_soh_out_clip = int((se["soh_out_pct"] > 100).sum())
    se["soc_out_pct_clean"] = se["soc_out_pct"].clip(lower=0, upper=100)
    se["soh_in_pct_clean"] = se["soh_in_pct"].clip(lower=0, upper=100)
    se["soh_out_pct_clean"] = se["soh_out_pct"].clip(lower=0, upper=100)

    # Join lightweight station & rider attributes for fast Part 1-3 analysis
    stn_cols = ["station_id", "city", "zone", "location_type", "host_type",
                "expansion_wave", "charger_generation", "grid_tariff_inr_kwh", "connectivity_tier"]
    se = se.merge(stations[stn_cols], on="station_id", how="left")

    rider_cols = ["rider_id", "partner_id", "vehicle_class", "plan_type", "signup_date", "signup_channel"]
    se = se.merge(riders[rider_cols], on="rider_id", how="left")

    # Calculate direct unit economics proxy (completed swaps only):
    # Energy cost = energy_to_recharge_kwh * local grid_tariff_inr_kwh
    # Variable battery wear cost proxy (using typical pack cost / ~1500 cycles):
    #   2W (~2.1 kWh): ~₹14.5/swap | 3W (~4.8 kWh): ~₹29/swap
    #   We'll refine exact cohort wear cost in Part 2 using batteries.csv purchase_cost_inr.
    se["est_energy_cost_inr"] = np.where(
        se["is_completed"],
        se["energy_to_recharge_kwh"] * se["grid_tariff_inr_kwh"],
        0.0,
    )
    wear_proxy = np.where(se["vehicle_class"] == "3W", 29.0, 14.5)
    se["est_wear_cost_inr"] = np.where(se["is_completed"], wear_proxy, 0.0)
    se["est_contribution_margin_inr"] = np.where(
        se["is_completed"],
        se["amount_charged_inr"] - se["est_energy_cost_inr"] - se["est_wear_cost_inr"],
        np.nan,
    )

    # Convert low-cardinality strings to category for compact Parquet
    for col in ["city", "zone", "location_type", "host_type", "expansion_wave",
                "charger_generation", "connectivity_tier", "partner_id", "vehicle_class",
                "plan_type", "signup_channel"]:
        se[col] = se[col].astype("category")

    se.to_parquet(CLEAN_DIR / "swap_events_clean.parquet", index=False)

    # Record cleaning steps
    report["swap_events_raw_rows"] = raw_rows
    report["swap_events_clean_rows_excl_test_and_dups"] = int((~se["is_test_station"] & ~se["is_near_dup_offline"]).sum())
    report["steps"].extend([
        {
            "table": "swap_events",
            "issue": "Internal test station events (STN-TST-01, STN-TST-02)",
            "action": "Flagged with is_test_station=True (excluded from KPIs)",
            "count_affected": n_se_test,
        },
        {
            "table": "swap_events",
            "issue": "Firmware v3.2.0 timezone shift (-5h30m, 2025-03-10 to 2025-04-14)",
            "action": "Added +5h30m to event_ts; flagged is_fw_tz_corrected=True",
            "count_affected": n_fw_fixed,
        },
        {
            "table": "swap_events",
            "issue": "Near-duplicate offline_batch sync retries (<=180s, same rider & station)",
            "action": "Flagged with is_near_dup_offline=True (excluded from KPIs)",
            "count_affected": n_near_dup,
        },
        {
            "table": "swap_events",
            "issue": "km_since_last_swap outliers (<0 or >250 km)",
            "action": "Set to NaN in km_clean; flagged km_is_outlier=True",
            "count_affected": n_km_outliers,
        },
        {
            "table": "swap_events",
            "issue": "Sensor calibration drift (>100% SoC/SoH)",
            "action": "Clipped to 100.0% in *_clean columns",
            "count_affected": n_soc_out_clip + n_soh_in_clip + n_soh_out_clip,
        },
    ])

    elapsed = round(time.time() - t0, 1)
    report["elapsed_seconds"] = elapsed
    with open(OUT_DIR / "cleaning_report.json", "w") as f:
        json.dump(report, f, indent=2)

    print(f"\nDone in {elapsed}s!")
    print(f"Saved cleaned Parquet tables to: {CLEAN_DIR}")
    print(f"Raw swap_events:   {raw_rows:,}")
    print(f"Active clean rows: {report['swap_events_clean_rows_excl_test_and_dups']:,}")


if __name__ == "__main__":
    main()
