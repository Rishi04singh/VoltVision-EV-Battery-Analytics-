"""
Part 2 (Rishi) — Core Question 2 & Core Question 3:
  Q2: Service Failures & Customer Experience (hour, season, vehicle class, station concentration)
  Q3: Station & Geographic Patterns (charger gen, location/host type, expansion waves, turnaround time, heat/outages, complaints)

Reads from data_clean/*.parquet and writes outputs to outputs/part2/
(preserving Palak's 01-05 figures untouched).
"""
from pathlib import Path
import json
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns

DATA_DIR = Path(__file__).resolve().parent.parent
CLEAN_DIR = DATA_DIR / "data_clean"
OUT_DIR = DATA_DIR / "outputs" / "part2"
FIG_DIR = OUT_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

sns.set_theme(style="whitegrid", context="notebook", font_scale=1.05)
PALETTE = {
    "primary": "#1B4965",
    "accent": "#E07A5F",
    "teal": "#2A9D8F",
    "amber": "#E9C46A",
    "slate": "#5C6B73",
    "red": "#C1121F",
}


def season_from_month(m: int) -> str:
    if m in (4, 5, 6):
        return "Summer (Apr–Jun)"
    if m in (7, 8, 9):
        return "Monsoon (Jul–Sep)"
    if m in (10, 11):
        return "Post-Monsoon (Oct–Nov)"
    return "Winter (Dec–Mar)"


def main():
    print("Loading cleaned Parquet tables for Q2 & Q3 ...")
    se_cols = [
        "event_id", "station_id", "event_ts", "event_date", "event_hour",
        "event_type", "queue_wait_sec", "city", "vehicle_class",
        "is_completed", "is_test_station", "is_near_dup_offline",
    ]
    se = pd.read_parquet(CLEAN_DIR / "swap_events_clean.parquet", columns=se_cols)
    stations = pd.read_parquet(CLEAN_DIR / "stations_clean.parquet")
    shs = pd.read_parquet(
        CLEAN_DIR / "station_hourly_status_clean.parquet",
        columns=[
            "station_id", "hour_start", "avg_charge_minutes", "ambient_temp_c",
            "cabinet_temp_c", "outage_minutes", "packs_quarantined",
            "telemetry_is_complete", "is_test_station",
        ],
    )
    cdc = pd.read_parquet(CLEAN_DIR / "city_daily_context_clean.parquet")
    tickets = pd.read_parquet(
        CLEAN_DIR / "support_tickets_clean.parquet",
        columns=["station_id", "is_test_station"],
    )

    # Active events (excl. internal test stations & offline_batch near-dups)
    active = se[(~se["is_test_station"]) & (~se["is_near_dup_offline"])].copy()
    del se
    active["is_failed"] = ~active["is_completed"]
    active["is_stockout"] = active["event_type"].eq("failed_no_charged_battery")
    active["is_abandoned"] = active["event_type"].eq("abandoned_queue")
    active["is_sys_err"] = active["event_type"].eq("failed_system_error")
    active["month"] = active["event_ts"].dt.month
    active["season"] = active["month"].map(season_from_month)

    # =========================================================================
    # CORE Q2: Hour, Season, Vehicle Class & Station Concentration
    # =========================================================================
    print("Computing Core Q2 aggregations ...")
    by_hour = active.groupby("event_hour", observed=True).agg(
        attempts=("event_id", "count"),
        fail_rate=("is_failed", "mean"),
        stockout_rate=("is_stockout", "mean"),
        abandon_rate=("is_abandoned", "mean"),
        avg_wait_sec=("queue_wait_sec", "mean"),
        p90_wait_sec=("queue_wait_sec", lambda s: s.quantile(0.90)),
    ).reset_index()
    by_hour["fail_pct"] = by_hour["fail_rate"] * 100
    by_hour["stockout_pct"] = by_hour["stockout_rate"] * 100
    by_hour["abandon_pct"] = by_hour["abandon_rate"] * 100
    by_hour.to_csv(OUT_DIR / "q2_failures_by_hour.csv", index=False)

    season_order = ["Winter (Dec–Mar)", "Summer (Apr–Jun)", "Monsoon (Jul–Sep)", "Post-Monsoon (Oct–Nov)"]
    by_season_vc = active.groupby(["season", "vehicle_class"], observed=True).agg(
        attempts=("event_id", "count"),
        fail_pct=("is_failed", lambda s: s.mean() * 100),
        stockout_pct=("is_stockout", lambda s: s.mean() * 100),
        abandon_pct=("is_abandoned", lambda s: s.mean() * 100),
        avg_wait_sec=("queue_wait_sec", "mean"),
    ).reset_index()
    by_season_vc["season"] = pd.Categorical(by_season_vc["season"], categories=season_order, ordered=True)
    by_season_vc.sort_values(["season", "vehicle_class"], inplace=True)
    by_season_vc.to_csv(OUT_DIR / "q2_failures_by_season_vehicle.csv", index=False)

    # Station-level failure concentration (Pareto)
    stn_stats = active.groupby("station_id", observed=True).agg(
        attempts=("event_id", "count"),
        completed=("is_completed", "sum"),
        failed=("is_failed", "sum"),
        stockouts=("is_stockout", "sum"),
        abandoned=("is_abandoned", "sum"),
        avg_wait_sec=("queue_wait_sec", "mean"),
        p90_wait_sec=("queue_wait_sec", lambda s: s.quantile(0.90)),
    ).reset_index()
    stn_stats["fail_pct"] = stn_stats["failed"] / stn_stats["attempts"] * 100
    stn_stats["stockout_pct"] = stn_stats["stockouts"] / stn_stats["attempts"] * 100
    stn_stats["abandon_pct"] = stn_stats["abandoned"] / stn_stats["attempts"] * 100

    # Join ticket counts per station
    tkt_stn = tickets[(~tickets["is_test_station"]) & (tickets["station_id"].notna())].groupby("station_id").size().rename("ticket_count")
    stn_stats = stn_stats.merge(tkt_stn, on="station_id", how="left")
    stn_stats["ticket_count"] = stn_stats["ticket_count"].fillna(0).astype(int)
    stn_stats["tickets_per_10k_swaps"] = np.where(
        stn_stats["completed"] > 0,
        stn_stats["ticket_count"] / stn_stats["completed"] * 10000,
        0.0,
    )

    # Join station attributes
    stn_full = stn_stats.merge(
        stations[~stations["is_test_station"]],
        on="station_id",
        how="inner",
    )

    # Telemetry stats (DO NOT fill NaN with 0!)
    shs_active = shs[~shs["is_test_station"]].copy()
    shs_stn = shs_active.groupby("station_id").agg(
        avg_charge_min=("avg_charge_minutes", "mean"),
        avg_ambient_temp=("ambient_temp_c", "mean"),
        avg_cabinet_temp=("cabinet_temp_c", "mean"),
        total_outage_hrs=("outage_minutes", lambda s: s.sum() / 60.0),
        avg_quarantined=("packs_quarantined", "mean"),
        pct_telemetry_ok=("telemetry_is_complete", lambda s: s.mean() * 100),
    ).reset_index()
    stn_full = stn_full.merge(shs_stn, on="station_id", how="left")
    stn_full.sort_values("failed", ascending=False, inplace=True)
    stn_full.to_csv(OUT_DIR / "q2_q3_station_scorecard.csv", index=False)

    # Pareto concentration metrics
    total_failed = stn_full["failed"].sum()
    stn_pareto = stn_full.sort_values("failed", ascending=False).reset_index(drop=True)
    stn_pareto["cum_failed_pct"] = stn_pareto["failed"].cumsum() / total_failed * 100
    stn_pareto["stn_pct"] = (np.arange(len(stn_pareto)) + 1) / len(stn_pareto) * 100
    top10_n = max(1, int(round(0.10 * len(stn_pareto))))
    top20_n = max(1, int(round(0.20 * len(stn_pareto))))
    top10_fail_share = float(stn_pareto.loc[:top10_n - 1, "failed"].sum() / total_failed * 100)
    top20_fail_share = float(stn_pareto.loc[:top20_n - 1, "failed"].sum() / total_failed * 100)

    # City-level heat alert vs non-heat-alert failure rate
    active_cdc = active.merge(
        cdc[["city", "date", "max_temp_c", "heat_alert", "flood_disruption", "grid_outage_hours"]],
        left_on=["city", "event_date"],
        right_on=["city", "date"],
        how="left",
    )
    heat_comp = active_cdc.groupby("heat_alert", observed=True).agg(
        attempts=("event_id", "count"),
        fail_pct=("is_failed", lambda s: s.mean() * 100),
        stockout_pct=("is_stockout", lambda s: s.mean() * 100),
        abandon_pct=("is_abandoned", lambda s: s.mean() * 100),
        avg_wait_sec=("queue_wait_sec", "mean"),
    ).reset_index()
    heat_comp.to_csv(OUT_DIR / "q2_heat_alert_impact.csv", index=False)

    # Temperature bins vs failure rate & avg charge time
    active_cdc["temp_bin"] = pd.cut(
        active_cdc["max_temp_c"],
        bins=[0, 30, 35, 38, 42, 60],
        labels=["≤30°C", "30–35°C", "35–38°C", "38–42°C", ">42°C"],
    )
    temp_bins = active_cdc.groupby("temp_bin", observed=True).agg(
        attempts=("event_id", "count"),
        fail_pct=("is_failed", lambda s: s.mean() * 100),
        stockout_pct=("is_stockout", lambda s: s.mean() * 100),
        avg_wait_sec=("queue_wait_sec", "mean"),
    ).reset_index()
    temp_bins.to_csv(OUT_DIR / "q2_temp_bin_failures.csv", index=False)
    del active_cdc

    # =========================================================================
    # CORE Q3: Charger Gen, Location Type, Host Type & Expansion Waves
    # =========================================================================
    print("Computing Core Q3 aggregations ...")
    q3_charger = stn_full.groupby("charger_generation").agg(
        stations=("station_id", "count"),
        attempts=("attempts", "sum"),
        failed=("failed", "sum"),
        avg_wait_sec=("avg_wait_sec", "mean"),
        avg_charge_min=("avg_charge_min", "mean"),
        avg_cabinet_temp=("avg_cabinet_temp", "mean"),
        avg_tickets_per_10k=("tickets_per_10k_swaps", "mean"),
        avg_monthly_rent=("monthly_rent_inr", "mean"),
    ).reset_index()
    q3_charger["fail_pct"] = q3_charger["failed"] / q3_charger["attempts"] * 100
    q3_charger.to_csv(OUT_DIR / "q3_by_charger_generation.csv", index=False)

    q3_wave = stn_full.groupby("expansion_wave").agg(
        stations=("station_id", "count"),
        attempts=("attempts", "sum"),
        failed=("failed", "sum"),
        avg_attempts_per_stn=("attempts", "mean"),
        avg_wait_sec=("avg_wait_sec", "mean"),
        avg_charge_min=("avg_charge_min", "mean"),
        avg_tickets_per_10k=("tickets_per_10k_swaps", "mean"),
        avg_monthly_rent=("monthly_rent_inr", "mean"),
    ).reset_index()
    q3_wave["fail_pct"] = q3_wave["failed"] / q3_wave["attempts"] * 100
    q3_wave.to_csv(OUT_DIR / "q3_by_expansion_wave.csv", index=False)

    q3_location = stn_full.groupby("location_type").agg(
        stations=("station_id", "count"),
        attempts=("attempts", "sum"),
        failed=("failed", "sum"),
        avg_wait_sec=("avg_wait_sec", "mean"),
        avg_tickets_per_10k=("tickets_per_10k_swaps", "mean"),
    ).reset_index()
    q3_location["fail_pct"] = q3_location["failed"] / q3_location["attempts"] * 100
    q3_location.sort_values("fail_pct", ascending=False, inplace=True)
    q3_location.to_csv(OUT_DIR / "q3_by_location_type.csv", index=False)

    q3_host = stn_full.groupby("host_type").agg(
        stations=("station_id", "count"),
        attempts=("attempts", "sum"),
        failed=("failed", "sum"),
        avg_monthly_rent=("monthly_rent_inr", "mean"),
        avg_tickets_per_10k=("tickets_per_10k_swaps", "mean"),
    ).reset_index()
    q3_host["fail_pct"] = q3_host["failed"] / q3_host["attempts"] * 100
    q3_host.to_csv(OUT_DIR / "q3_by_host_type.csv", index=False)

    # Wave city mix
    wave_city = pd.crosstab(stn_full["expansion_wave"], stn_full["city"])
    wave_city.to_csv(OUT_DIR / "q3_wave_city_mix.csv")

    # Hourly charge turnaround vs cabinet temp (from station_hourly_status)
    shs_valid = shs_active[shs_active["telemetry_is_complete"] & shs_active["avg_charge_minutes"].notna()].copy()
    shs_valid["cab_temp_bin"] = pd.cut(
        shs_valid["cabinet_temp_c"],
        bins=[0, 30, 35, 40, 45, 70],
        labels=["≤30°C", "30–35°C", "35–40°C", "40–45°C", ">45°C"],
    )
    temp_charge = shs_valid.groupby("cab_temp_bin", observed=True).agg(
        hours=("hour_start", "count"),
        avg_charge_min=("avg_charge_minutes", "mean"),
        avg_quarantined=("packs_quarantined", "mean"),
    ).reset_index()
    temp_charge.to_csv(OUT_DIR / "q3_cabinet_temp_vs_charge_time.csv", index=False)

    # =========================================================================
    # FIGURE 06: Q2 — Failures by Hour, Season & Vehicle Class
    # =========================================================================
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    fig.suptitle("Core Q2: Service Failures by Hour, Season & Vehicle Class", fontsize=14, fontweight="bold")

    ax = axes[0]
    ax.plot(by_hour["event_hour"], by_hour["fail_pct"], "o-", color=PALETTE["red"], lw=2.3, label="Total Non-Completed")
    ax.plot(by_hour["event_hour"], by_hour["stockout_pct"], "s--", color=PALETTE["accent"], lw=1.8, label="No Charged Battery")
    ax.set_title("Failure Rate by Hour of Day (IST Fixed)", fontweight="bold")
    ax.set_xlabel("Hour of Day (0–23)")
    ax.set_ylabel("% of Attempts")
    ax.set_xticks(range(0, 24, 3))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    ax.legend(fontsize=8.5)

    ax = axes[1]
    sns.barplot(data=by_season_vc, x="season", y="fail_pct", hue="vehicle_class",
                palette={"2W": PALETTE["primary"], "3W": PALETTE["accent"]}, ax=ax)
    ax.set_title("Failure Rate by Season & Vehicle Class", fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("% of Attempts")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    ax.tick_params(axis="x", rotation=18)

    ax = axes[2]
    sns.barplot(data=temp_bins, x="temp_bin", y="fail_pct", color=PALETTE["red"], alpha=0.85, ax=ax)
    ax.set_title("Failure Rate by Daily Max Temp", fontweight="bold")
    ax.set_xlabel("City Max Temperature (°C)")
    ax.set_ylabel("% of Attempts")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    for i, v in enumerate(temp_bins["fail_pct"]):
        ax.text(i, v + 0.3, f"{v:.1f}%", ha="center", fontsize=8.5, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "06_q2_failures_hour_season_vehicle.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 07: Q2 — Station Failure Concentration (Pareto + Top 12 Worst)
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    fig.suptitle("Core Q2: Are Service Failures Spread Evenly or Concentrated?", fontsize=14, fontweight="bold")

    ax = axes[0]
    ax.plot(stn_pareto["stn_pct"], stn_pareto["cum_failed_pct"], color=PALETTE["primary"], lw=2.5, label="Actual Failure Concentration")
    ax.plot([0, 100], [0, 100], "--", color=PALETTE["slate"], lw=1.3, label="Equal Distribution")
    ax.axvline(20, color=PALETTE["red"], linestyle=":", lw=1.4)
    ax.scatter([20], [top20_fail_share], color=PALETTE["red"], s=70, zorder=5)
    ax.annotate(f"Top 20% stations\n= {top20_fail_share:.1f}% of failures",
                xy=(20, top20_fail_share), xytext=(32, top20_fail_share - 12),
                arrowprops=dict(arrowstyle="->", color=PALETTE["red"]), fontsize=9, fontweight="bold", color=PALETTE["red"])
    ax.set_title("Pareto Curve of Failed Swaps Across 150 Stations", fontweight="bold")
    ax.set_xlabel("% of Stations (Ranked Worst → Best)")
    ax.set_ylabel("Cumulative % of All Failures")
    ax.legend(fontsize=9)

    ax = axes[1]
    top12 = stn_full.sort_values("fail_pct", ascending=False).head(12)
    labels = [f"{r.station_id} ({r.city[:3]}, {r.charger_generation})" for r in top12.itertuples()]
    ax.barh(range(len(top12)), top12["fail_pct"], color=PALETTE["red"], alpha=0.85)
    ax.set_yticks(range(len(top12)))
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlabel("Failure / Non-Completion Rate (%)")
    ax.set_title("Top 12 Highest-Failure Stations", fontweight="bold")
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    for i, v in enumerate(top12["fail_pct"]):
        ax.text(v + 0.25, i, f"{v:.1f}%", va="center", fontsize=8.5, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "07_q2_station_failure_concentration.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 08: Q3 — Charger Generation & Expansion Wave Performance
    # =========================================================================
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5))
    fig.suptitle("Core Q3: Station Equipment & Expansion Wave Performance", fontsize=14, fontweight="bold")

    gen_order = ["Gen1", "Gen2", "Gen3"]
    q3_cg = q3_charger.set_index("charger_generation").reindex(gen_order).reset_index()

    ax = axes[0]
    sns.barplot(data=q3_cg, x="charger_generation", y="fail_pct",
                palette=[PALETTE["red"], PALETTE["amber"], PALETTE["teal"]],
                hue="charger_generation", legend=False, ax=ax)
    ax.set_title("Failure Rate by Charger Generation", fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("Failure Rate (%)")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    for i, v in enumerate(q3_cg["fail_pct"]):
        ax.text(i, v + 0.2, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=9)

    ax = axes[1]
    sns.barplot(data=q3_cg, x="charger_generation", y="avg_charge_min",
                palette=[PALETTE["red"], PALETTE["amber"], PALETTE["teal"]],
                hue="charger_generation", legend=False, ax=ax)
    ax.set_title("Avg Charge Turnaround Time (min)", fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("Minutes / Pack")
    for i, v in enumerate(q3_cg["avg_charge_min"]):
        ax.text(i, v + 1.5, f"{v:.0f}m", ha="center", fontweight="bold", fontsize=9)

    wave_order = ["Launch", "Wave1_2024H2", "Wave2_2025H1"]
    q3_wv = q3_wave.set_index("expansion_wave").reindex(wave_order).reset_index()
    ax = axes[2]
    sns.barplot(data=q3_wv, x="expansion_wave", y="fail_pct",
                palette=[PALETTE["primary"], PALETTE["teal"], PALETTE["accent"]],
                hue="expansion_wave", legend=False, ax=ax)
    ax.set_title("Failure Rate by Expansion Wave", fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("Failure Rate (%)")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    for i, v in enumerate(q3_wv["fail_pct"]):
        ax.text(i, v + 0.15, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=9)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "08_q3_charger_gen_and_waves.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 09: Q3 — Cabinet Temp vs Charge Time & Location Type Complaints
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5))
    fig.suptitle("Core Q3: Thermal Charging Bottleneck & Site Profile", fontsize=14, fontweight="bold")

    ax = axes[0]
    ax.plot(temp_charge["cab_temp_bin"].astype(str), temp_charge["avg_charge_min"],
            "o-", color=PALETTE["red"], lw=2.5, markersize=8)
    ax.set_title("Cabinet Temperature vs Avg Charge Time", fontweight="bold")
    ax.set_xlabel("Internal Cabinet Temperature (°C)")
    ax.set_ylabel("Avg Charge Duration (Minutes)")
    for i, v in enumerate(temp_charge["avg_charge_min"]):
        ax.text(i, v + 2.0, f"{v:.0f}m", ha="center", fontsize=9, fontweight="bold")

    ax = axes[1]
    sns.barplot(data=q3_location, y="location_type", x="fail_pct",
                color=PALETTE["primary"], alpha=0.88, ax=ax)
    ax.set_title("Failure Rate by Station Location Type", fontweight="bold")
    ax.set_xlabel("Failure Rate (%)")
    ax.set_ylabel("")
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    for i, v in enumerate(q3_location["fail_pct"]):
        ax.text(v + 0.15, i, f"{v:.1f}%", va="center", fontsize=9, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "09_q3_temp_turnaround_and_host.png", dpi=150)
    plt.close(fig)

    metrics = {
        "top10_pct_stations_fail_share_pct": round(top10_fail_share, 2),
        "top20_pct_stations_fail_share_pct": round(top20_fail_share, 2),
        "peak_failure_hour": int(by_hour.loc[by_hour["fail_pct"].idxmax(), "event_hour"]),
        "peak_failure_hour_pct": round(float(by_hour["fail_pct"].max()), 2),
        "heat_alert_comparison": heat_comp.to_dict(orient="records"),
        "charger_generation": q3_cg[["charger_generation", "stations", "fail_pct", "avg_charge_min", "avg_tickets_per_10k"]].round(2).to_dict(orient="records"),
        "expansion_wave": q3_wv[["expansion_wave", "stations", "fail_pct", "avg_attempts_per_stn", "avg_tickets_per_10k"]].round(2).to_dict(orient="records"),
        "cabinet_temp_charge_time": temp_charge.round(2).to_dict(orient="records"),
    }
    with open(OUT_DIR / "q2_q3_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print("\n=== Q2 & Q3 HEADLINE METRICS ===")
    print(json.dumps(metrics, indent=2))
    print(f"Saved Q2 & Q3 charts to: {FIG_DIR}")


if __name__ == "__main__":
    main()
