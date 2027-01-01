"""
Part 1 - Step 3: Exploratory Overview & Core Question 1 Analysis
(Network Performance Over Time) + Data Quality Verification Charts.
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
OUT_DIR = DATA_DIR / "outputs" / "part1"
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


def main():
    print("Loading cleaned Parquet tables ...")
    se = pd.read_parquet(CLEAN_DIR / "swap_events_clean.parquet")
    riders = pd.read_parquet(CLEAN_DIR / "riders_clean.parquet")
    tickets = pd.read_parquet(CLEAN_DIR / "support_tickets_clean.parquet")
    tz_check = pd.read_csv(OUT_DIR / "firmware_tz_verification.csv", index_col=0)

    # Active analysis slice: exclude internal test stations & offline_batch near-duplicates
    active = se[(~se["is_test_station"]) & (~se["is_near_dup_offline"])].copy()
    print(f"Active rows: {len(active):,} (excluded {len(se) - len(active):,} test/near-dup rows)")

    # =========================================================================
    # Core Question 1: Monthly Network Performance Over Time
    # =========================================================================
    active["is_failed_or_abandoned"] = active["event_type"].isin([
        "failed_no_charged_battery", "abandoned_queue", "failed_system_error"
    ])
    active["is_no_battery"] = active["event_type"].eq("failed_no_charged_battery")
    active["is_abandoned"] = active["event_type"].eq("abandoned_queue")
    active["is_cancelled"] = active["event_type"].eq("cancelled_by_rider")
    active["is_sys_error"] = active["event_type"].eq("failed_system_error")

    monthly = active.groupby("year_month", observed=True).agg(
        total_attempts=("event_id", "count"),
        completed_swaps=("is_completed", "sum"),
        failed_no_battery=("is_no_battery", "sum"),
        abandoned_queue=("is_abandoned", "sum"),
        cancelled_by_rider=("is_cancelled", "sum"),
        failed_system_error=("is_sys_error", "sum"),
        non_completed_attempts=("is_completed", lambda s: (~s).sum()),
        active_stations=("station_id", "nunique"),
        active_riders=("rider_id", "nunique"),
        gross_revenue_inr=("amount_charged_inr", "sum"),
        avg_revenue_per_swap=("amount_charged_inr", lambda s: s[active.loc[s.index, "is_completed"]].mean()),
        avg_queue_wait_sec=("queue_wait_sec", "mean"),
        median_queue_wait_sec=("queue_wait_sec", "median"),
        total_energy_cost_inr=("est_energy_cost_inr", "sum"),
        total_wear_cost_inr=("est_wear_cost_inr", "sum"),
        avg_contribution_margin_inr=("est_contribution_margin_inr", "mean"),
        total_contribution_margin_inr=("est_contribution_margin_inr", "sum"),
    ).reset_index()

    monthly["completion_rate_pct"] = monthly["completed_swaps"] / monthly["total_attempts"] * 100
    monthly["failure_rate_pct"] = monthly["non_completed_attempts"] / monthly["total_attempts"] * 100
    monthly["stockout_rate_pct"] = monthly["failed_no_battery"] / monthly["total_attempts"] * 100
    monthly["abandon_rate_pct"] = monthly["abandoned_queue"] / monthly["total_attempts"] * 100
    monthly["revenue_cr"] = monthly["gross_revenue_inr"] / 1e7
    monthly["margin_cr"] = monthly["total_contribution_margin_inr"] / 1e7
    monthly.to_csv(OUT_DIR / "monthly_network_kpis.csv", index=False)

    # Also compute city-level summary
    city_kpi = active.groupby("city", observed=True).agg(
        total_attempts=("event_id", "count"),
        completed_swaps=("is_completed", "sum"),
        active_stations=("station_id", "nunique"),
        active_riders=("rider_id", "nunique"),
        gross_revenue_inr=("amount_charged_inr", "sum"),
        avg_queue_wait_sec=("queue_wait_sec", "mean"),
        avg_contribution_margin_inr=("est_contribution_margin_inr", "mean"),
    ).reset_index()
    city_kpi["failure_rate_pct"] = (1 - city_kpi["completed_swaps"] / city_kpi["total_attempts"]) * 100
    city_kpi["revenue_cr"] = city_kpi["gross_revenue_inr"] / 1e7
    city_kpi.sort_values("completed_swaps", ascending=False, inplace=True)
    city_kpi.to_csv(OUT_DIR / "city_summary_kpis.csv", index=False)

    # =========================================================================
    # FIGURE 1: Firmware v3.2.0 Timezone Fix Verification
    # =========================================================================
    fig, ax = plt.subplots(figsize=(10, 5))
    h = tz_check.index
    v_raw = tz_check["hour_v320_raw"] / tz_check["hour_v320_raw"].sum() * 100
    v_fix = tz_check["hour_v320_fixed"] / tz_check["hour_v320_fixed"].sum() * 100
    oth = tz_check["hour_other_fw"] / tz_check["hour_other_fw"].sum() * 100

    ax.plot(h, v_raw, marker="o", linestyle="--", color=PALETTE["red"], linewidth=2.2,
            label="v3.2.0 RAW (shifted -5h30m)")
    ax.plot(h, v_fix, marker="s", color=PALETTE["teal"], linewidth=2.5,
            label="v3.2.0 CORRECTED (+5h30m IST)")
    ax.plot(h, oth, marker="^", linestyle=":", color=PALETTE["primary"], linewidth=2.2, alpha=0.85,
            label="Other firmware (control group)")

    ax.set_title("Firmware v3.2.0 Timezone Bug Fix Verification (Mar 10 – Apr 14, 2025)",
                 fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Hour of Day (0–23)")
    ax.set_ylabel("Share of Daily Swap Attempts (%)")
    ax.set_xticks(range(0, 24, 2))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(frameon=True, facecolor="white")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "01_firmware_tz_fix_verification.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 2: Core Q1 — Network Performance Over Time (2x2 Dashboard)
    # =========================================================================
    x = np.arange(len(monthly))
    labels = monthly["year_month"].tolist()
    short_labels = [l[2:] for l in labels]  # '24-01', etc.

    fig, axes = plt.subplots(2, 2, figsize=(14, 9), sharex=True)
    fig.suptitle("VoltRelay Network Performance Over Time (Jan 2024 – Jun 2025)",
                 fontsize=15, fontweight="bold", y=0.98)

    # (a) Completed Swaps
    ax = axes[0, 0]
    ax.bar(x, monthly["completed_swaps"] / 1000, color=PALETTE["primary"], alpha=0.88)
    ax.set_title("Completed Swaps per Month (Thousands)", fontweight="bold")
    ax.set_ylabel("Swaps (K)")
    ax.grid(axis="x", visible=False)

    # (b) Gross Revenue (INR Crore)
    ax = axes[0, 1]
    ax.plot(x, monthly["revenue_cr"], marker="o", color=PALETTE["teal"], linewidth=2.5)
    ax.fill_between(x, monthly["revenue_cr"], color=PALETTE["teal"], alpha=0.12)
    ax.set_title("Monthly Gross Revenue (INR Crore)", fontweight="bold")
    ax.set_ylabel("INR Crore")

    # (c) Non-Completion / Service Failure Rate (%)
    ax = axes[1, 0]
    ax.plot(x, monthly["failure_rate_pct"], marker="o", color=PALETTE["red"], linewidth=2.5,
            label="Total Non-Completed (%)")
    ax.plot(x, monthly["stockout_rate_pct"], marker="s", linestyle="--", color=PALETTE["accent"], linewidth=2,
            label="No Charged Battery (%)")
    ax.plot(x, monthly["abandon_rate_pct"], marker="^", linestyle=":", color=PALETTE["amber"], linewidth=2,
            label="Abandoned Queue (%)")
    ax.set_title("Service Failure & Abandonment Rate (%)", fontweight="bold")
    ax.set_ylabel("% of Attempts")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    ax.legend(fontsize=9, frameon=True, facecolor="white")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, rotation=45, ha="right")

    # (d) Est. Contribution Margin per Completed Swap (INR)
    ax = axes[1, 1]
    ax.plot(x, monthly["avg_contribution_margin_inr"], marker="o", color=PALETTE["accent"], linewidth=2.5)
    ax.axhline(monthly["avg_contribution_margin_inr"].iloc[0], color=PALETTE["slate"],
               linestyle="--", linewidth=1.2, label="Jan 2024 Baseline")
    ax.set_title("Est. Contribution Margin per Swap (INR)", fontweight="bold")
    ax.set_ylabel("INR / Swap")
    ax.legend(fontsize=9, frameon=True, facecolor="white")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, rotation=45, ha="right")

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(FIG_DIR / "02_network_overview_monthly.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 3: Monthly Non-Completed Outcome Mix (Stacked Area)
    # =========================================================================
    fig, ax = plt.subplots(figsize=(12, 5.2))
    ax.stackplot(
        x,
        monthly["failed_no_battery"] / 1000,
        monthly["abandoned_queue"] / 1000,
        monthly["cancelled_by_rider"] / 1000,
        monthly["failed_system_error"] / 1000,
        labels=["Failed: No Charged Battery", "Abandoned Queue", "Cancelled by Rider", "Failed: System Error"],
        colors=[PALETTE["red"], PALETTE["accent"], PALETTE["amber"], PALETTE["slate"]],
        alpha=0.88,
    )
    ax.set_title("Monthly Non-Completed Swap Attempts by Failure Reason (Thousands)",
                 fontsize=13, fontweight="bold", pad=12)
    ax.set_ylabel("Attempts (K)")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, rotation=45, ha="right")
    ax.legend(loc="upper left", frameon=True, facecolor="white")
    plt.tight_layout()
    fig.savefig(FIG_DIR / "03_event_type_trends.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 4: City Overview & MNAR CSAT Verification
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    # City completed swaps & failure rate
    ax = axes[0]
    y_pos = np.arange(len(city_kpi))
    bars = ax.barh(y_pos, city_kpi["completed_swaps"] / 1000, color=PALETTE["primary"], alpha=0.88)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(city_kpi["city"])
    ax.invert_yaxis()
    ax.set_xlabel("Completed Swaps (Thousands)")
    ax.set_title("Completed Swaps & Failure Rate by City", fontweight="bold")
    for bar, fail_pct in zip(bars, city_kpi["failure_rate_pct"]):
        w = bar.get_width()
        ax.text(w + 12, bar.get_y() + bar.get_height() / 2,
                f"{fail_pct:.1f}% fail", va="center", fontsize=9, fontweight="bold", color=PALETTE["red"])
    ax.set_xlim(0, city_kpi["completed_swaps"].max() / 1000 * 1.25)

    # MNAR CSAT check: resolution hours distribution
    ax = axes[1]
    res_df = tickets[tickets["resolution_hours"].notna()].copy()
    res_df["CSAT Status"] = np.where(res_df["csat_missing"], "CSAT Missing", "CSAT Recorded")
    sns.boxplot(data=res_df, x="CSAT Status", y="resolution_hours",
                hue="CSAT Status", legend=False,
                palette={"CSAT Missing": PALETTE["accent"], "CSAT Recorded": PALETTE["teal"]},
                showfliers=False, ax=ax)
    ax.set_title("MNAR Bias Check: Resolution Time vs CSAT Presence", fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("Ticket Resolution Time (Hours)")

    plt.tight_layout()
    fig.savefig(FIG_DIR / "04_city_and_csat_data_quality.png", dpi=150)
    plt.close(fig)

    # Save headline Part 1 metrics
    first = monthly.iloc[0]
    last = monthly.iloc[-1]
    metrics = {
        "total_raw_events": int(len(se)),
        "total_active_events": int(len(active)),
        "excluded_test_station_events": int(se["is_test_station"].sum()),
        "excluded_near_dup_offline_events": int(se["is_near_dup_offline"].sum()),
        "total_completed_swaps": int(active["is_completed"].sum()),
        "overall_completion_rate_pct": round(float(active["is_completed"].mean() * 100), 2),
        "overall_failure_rate_pct": round(float((~active["is_completed"]).mean() * 100), 2),
        "total_revenue_cr": round(float(active["amount_charged_inr"].sum() / 1e7), 2),
        "jan_2024": {
            "completed_swaps": int(first["completed_swaps"]),
            "revenue_cr": round(float(first["revenue_cr"]), 2),
            "failure_rate_pct": round(float(first["failure_rate_pct"]), 2),
            "avg_margin_inr": round(float(first["avg_contribution_margin_inr"]), 2),
            "active_stations": int(first["active_stations"]),
        },
        "jun_2025": {
            "completed_swaps": int(last["completed_swaps"]),
            "revenue_cr": round(float(last["revenue_cr"]), 2),
            "failure_rate_pct": round(float(last["failure_rate_pct"]), 2),
            "avg_margin_inr": round(float(last["avg_contribution_margin_inr"]), 2),
            "active_stations": int(last["active_stations"]),
        },
        "growth_swaps_pct": round(float((last["completed_swaps"] / first["completed_swaps"] - 1) * 100), 1),
        "growth_revenue_pct": round(float((last["revenue_cr"] / first["revenue_cr"] - 1) * 100), 1),
        "change_failure_rate_pp": round(float(last["failure_rate_pct"] - first["failure_rate_pct"]), 2),
        "change_margin_per_swap_inr": round(float(last["avg_contribution_margin_inr"] - first["avg_contribution_margin_inr"]), 2),
        "change_margin_per_swap_pct": round(float((last["avg_contribution_margin_inr"] / first["avg_contribution_margin_inr"] - 1) * 100), 1),
    }
    with open(OUT_DIR / "part1_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print("\n=== HEADLINE PART 1 METRICS ===")
    print(json.dumps(metrics, indent=2))
    print(f"\nSaved figures to: {FIG_DIR}")


if __name__ == "__main__":
    main()
