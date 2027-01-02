"""
Part 2 (Rishi) — Core Question 6: Root Cause Analysis of New-Rider Retention
  - Monthly acquisition cohorts & 30/60/90-day active retention (with proper right-censoring!)
  - Primary vs. Secondary churn drivers among mature cohorts (>= 90 days since signup):
      * Early failed/stockout/abandoned swap rate (first 14 days & first 10 attempts)
      * Mean queue wait time
      * Low-SoH / short-range exposure
      * City, plan_type, fleet vs independent, signup_channel, vehicle_class, kyc_verified
      * Support ticket filed in first 30 days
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


def main():
    print("Loading cleaned Parquet tables for Q6 ...")
    se = pd.read_parquet(CLEAN_DIR / "swap_events_clean.parquet")
    riders = pd.read_parquet(CLEAN_DIR / "riders_clean.parquet")
    tickets = pd.read_parquet(CLEAN_DIR / "support_tickets_clean.parquet")

    active = se[(~se["is_test_station"]) & (~se["is_near_dup_offline"])].copy()
    max_date = active["event_date"].max()
    print(f"Dataset max event_date: {max_date.date()}")

    # Per-rider swap activity windows relative to signup_date
    active["days_since_signup"] = (active["event_date"] - active["signup_date"]).dt.days
    active["is_failed"] = ~active["is_completed"]
    active["is_stockout"] = active["event_type"].eq("failed_no_charged_battery")
    active["is_abandoned"] = active["event_type"].eq("abandoned_queue")
    active["low_soh_out"] = active["soh_out_pct_clean"].lt(70.0) & active["soh_out_pct_clean"].notna()

    # Define retention windows strictly:
    #   Retained 30d: active at least once in days 31..60 (observable if signup <= max_date - 60d)
    #   Retained 60d: active at least once in days 61..90 (observable if signup <= max_date - 90d)
    #   Retained 90d: active at least once in days 91..120 (observable if signup <= max_date - 120d)
    r_30 = active[(active["days_since_signup"] >= 31) & (active["days_since_signup"] <= 60)]["rider_id"].unique()
    r_60 = active[(active["days_since_signup"] >= 61) & (active["days_since_signup"] <= 90)]["rider_id"].unique()
    r_90 = active[(active["days_since_signup"] >= 91) & (active["days_since_signup"] <= 120)]["rider_id"].unique()

    # Early experience (first 14 days from signup)
    early = active[(active["days_since_signup"] >= 0) & (active["days_since_signup"] <= 14)]
    early_agg = early.groupby("rider_id", observed=True).agg(
        early_attempts=("event_id", "count"),
        early_failed=("is_failed", "sum"),
        early_stockouts=("is_stockout", "sum"),
        early_abandoned=("is_abandoned", "sum"),
        early_fail_rate=("is_failed", "mean"),
        early_avg_wait_sec=("queue_wait_sec", "mean"),
        early_low_soh_share=("low_soh_out", "mean"),
        early_avg_km=("km_clean", "mean"),
    ).reset_index()

    # Support ticket in first 30 days
    tk = tickets.merge(riders[["rider_id", "signup_date"]], on="rider_id", how="inner")
    tk["days_from_signup"] = (tk["created_date"] - tk["signup_date"]).dt.days
    tk_early = tk[(tk["days_from_signup"] >= 0) & (tk["days_from_signup"] <= 30)].groupby("rider_id").size().rename("early_tickets").reset_index()

    # Assemble rider-level table
    rdf = riders.copy()
    rdf["signup_month"] = rdf["signup_date"].dt.to_period("M").astype(str)
    rdf["obs_30d"] = rdf["signup_date"] <= (max_date - pd.Timedelta(days=60))
    rdf["obs_60d"] = rdf["signup_date"] <= (max_date - pd.Timedelta(days=90))
    rdf["obs_90d"] = rdf["signup_date"] <= (max_date - pd.Timedelta(days=120))
    rdf["ret_30d"] = rdf["rider_id"].isin(r_30)
    rdf["ret_60d"] = rdf["rider_id"].isin(r_60)
    rdf["ret_90d"] = rdf["rider_id"].isin(r_90)
    rdf["segment"] = np.where(rdf["is_fleet_rider"], "Fleet-Affiliated", "Independent")

    rdf = rdf.merge(early_agg, on="rider_id", how="left")
    rdf = rdf.merge(tk_early, on="rider_id", how="left")
    rdf["early_tickets"] = rdf["early_tickets"].fillna(0).astype(int)
    rdf["has_early_ticket"] = rdf["early_tickets"] > 0
    rdf["had_early_failure"] = rdf["early_failed"].fillna(0) >= 1
    rdf["had_2plus_early_failures"] = rdf["early_failed"].fillna(0) >= 2
    rdf["had_early_stockout"] = rdf["early_stockouts"].fillna(0) >= 1
    rdf["had_early_abandon"] = rdf["early_abandoned"].fillna(0) >= 1
    rdf["had_low_soh_pack"] = rdf["early_low_soh_share"].fillna(0) > 0

    # 1. Monthly acquisition cohorts (right-censored properly!)
    cohort = rdf.groupby("signup_month").agg(
        signups=("rider_id", "count"),
        ret_30d_pct=("ret_30d", lambda s: s[rdf.loc[s.index, "obs_30d"]].mean() * 100 if rdf.loc[s.index, "obs_30d"].any() else np.nan),
        ret_60d_pct=("ret_60d", lambda s: s[rdf.loc[s.index, "obs_60d"]].mean() * 100 if rdf.loc[s.index, "obs_60d"].any() else np.nan),
        ret_90d_pct=("ret_90d", lambda s: s[rdf.loc[s.index, "obs_90d"]].mean() * 100 if rdf.loc[s.index, "obs_90d"].any() else np.nan),
        early_fail_pct=("early_fail_rate", lambda s: s.mean() * 100),
    ).reset_index()
    cohort.to_csv(OUT_DIR / "q6_monthly_retention_cohorts.csv", index=False)

    # 2. Driver analysis on mature 90-day observable riders who made at least 1 early attempt
    mature = rdf[rdf["obs_90d"] & (rdf["early_attempts"].fillna(0) >= 1)].copy()
    print(f"Mature 90d observable riders (with >=1 early attempt): {len(mature):,}")
    base_ret90 = mature["ret_90d"].mean() * 100

    # Compare binary risk factors (retention rate WITH vs WITHOUT factor -> pp lift/drop)
    binary_drivers = [
        ("2+ Failed Swaps (Day 0–14)", "had_2plus_early_failures"),
        ("1+ Failed Swap (Day 0–14)", "had_early_failure"),
        ("1+ Stockout (Day 0–14)", "had_early_stockout"),
        ("1+ Queue Abandon (Day 0–14)", "had_early_abandon"),
        ("Low-SoH Pack <70% (Day 0–14)", "had_low_soh_pack"),
        ("Support Ticket (Day 0–30)", "has_early_ticket"),
        ("Independent (vs Fleet)", "is_fleet_rider"),
        ("KYC Not Verified", "kyc_verified"),
    ]
    driver_rows = []
    for label, col in binary_drivers:
        if col in ("is_fleet_rider", "kyc_verified"):
            # Flip so True = risk group (Independent / Not KYC Verified)
            m_risk = ~mature[col].fillna(False)
        else:
            m_risk = mature[col].fillna(False)
        r_yes = mature.loc[m_risk, "ret_90d"].mean() * 100
        r_no = mature.loc[~m_risk, "ret_90d"].mean() * 100
        driver_rows.append({
            "factor": label,
            "n_affected": int(m_risk.sum()),
            "pct_affected": round(float(m_risk.mean() * 100), 1),
            "ret90_with_factor_pct": round(float(r_yes), 2),
            "ret90_without_factor_pct": round(float(r_no), 2),
            "delta_pp": round(float(r_yes - r_no), 2),
        })
    drivers_df = pd.DataFrame(driver_rows).sort_values("delta_pp")
    drivers_df.to_csv(OUT_DIR / "q6_retention_driver_deltas.csv", index=False)

    # 3. Dose-response: early failure count (0, 1, 2, 3, 4+) vs 90-day retention
    mature["early_fail_bucket"] = np.where(
        mature["early_failed"].fillna(0) >= 4, "4+",
        mature["early_failed"].fillna(0).astype(int).astype(str)
    )
    dose = mature.groupby("early_fail_bucket").agg(
        riders=("rider_id", "count"),
        ret_30d_pct=("ret_30d", lambda s: s.mean() * 100),
        ret_60d_pct=("ret_60d", lambda s: s.mean() * 100),
        ret_90d_pct=("ret_90d", lambda s: s.mean() * 100),
    ).reindex(["0", "1", "2", "3", "4+"]).reset_index()
    dose.to_csv(OUT_DIR / "q6_early_failure_dose_response.csv", index=False)

    # 4. Segmentation tables: City, Plan Type, Signup Channel, Vehicle Class
    seg_tables = {}
    for col in ["home_city_clean", "plan_type", "signup_channel", "vehicle_class"]:
        tbl = mature.groupby(col).agg(
            riders=("rider_id", "count"),
            ret_90d_pct=("ret_90d", lambda s: s.mean() * 100),
            avg_early_fail_pct=("early_fail_rate", lambda s: s.mean() * 100),
        ).reset_index().sort_values("ret_90d_pct")
        tbl.to_csv(OUT_DIR / f"q6_retention_by_{col}.csv", index=False)
        seg_tables[col] = tbl.round(2).to_dict(orient="records")

    # =========================================================================
    # FIGURE 12: Cohort Retention Trend & Driver Impact (pp drop)
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 5.5))
    fig.suptitle("Core Q6: New-Rider Retention Over Time & Key Drivers", fontsize=14, fontweight="bold")

    ax = axes[0]
    cohort_plot = cohort[cohort["signup_month"] >= "2024-01"].copy()
    xc = np.arange(len(cohort_plot))
    cl = [m[2:] for m in cohort_plot["signup_month"]]
    ax.plot(xc, cohort_plot["ret_30d_pct"], "o-", color=PALETTE["teal"], lw=2.3, label="30-Day Retention")
    ax.plot(xc, cohort_plot["ret_60d_pct"], "s-", color=PALETTE["primary"], lw=2.3, label="60-Day Retention")
    ax.plot(xc, cohort_plot["ret_90d_pct"], "^-", color=PALETTE["red"], lw=2.3, label="90-Day Retention")
    ax.set_title("Acquisition Cohort Retention (2024–2025 Signups)", fontweight="bold")
    ax.set_ylabel("% of Cohort Still Active")
    ax.set_ylim(60, 95)
    ax.set_xticks(xc)
    ax.set_xticklabels(cl, rotation=45, ha="right")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(fontsize=9)

    ax = axes[1]
    dp = drivers_df[drivers_df["delta_pp"].notna()].copy()
    colors = [PALETTE["red"] if v < -2 else (PALETTE["accent"] if v < 0 else PALETTE["teal"]) for v in dp["delta_pp"]]
    ax.barh(dp["factor"], dp["delta_pp"], color=colors, alpha=0.9)
    ax.axvline(0, color="black", lw=0.9)
    ax.set_xlim(dp["delta_pp"].min() - 1.8, dp["delta_pp"].max() + 1.8)
    ax.set_title("90-Day Retention Impact (pp: With vs Without Factor)", fontweight="bold")
    ax.set_xlabel("Percentage-Point Difference in 90-Day Retention")
    for i, v in enumerate(dp["delta_pp"]):
        off = -0.25 if v < 0 else 0.25
        ha = "right" if v < 0 else "left"
        ax.text(v + off, i, f"{v:+.1f} pp", va="center", ha=ha, fontsize=8.5, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "12_q6_retention_cohorts_and_drivers.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 13: Dose-Response — Early Failures vs Retention
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5))
    fig.suptitle("Core Q6: Early Failure Dose-Response & City Retention", fontsize=14, fontweight="bold")

    ax = axes[0]
    xd = np.arange(len(dose))
    ax.plot(xd, dose["ret_30d_pct"], "o-", color=PALETTE["teal"], lw=2.3, label="30-Day Retention")
    ax.plot(xd, dose["ret_60d_pct"], "s-", color=PALETTE["primary"], lw=2.3, label="60-Day Retention")
    ax.plot(xd, dose["ret_90d_pct"], "^-", color=PALETTE["red"], lw=2.3, label="90-Day Retention")
    ax.set_xticks(xd)
    ax.set_xticklabels(dose["early_fail_bucket"])
    ax.set_xlabel("Number of Failed/Abandoned Swaps in First 14 Days")
    ax.set_ylabel("Retention Rate (%)")
    ax.set_title("Retention Drops with Early Failed Swaps", fontweight="bold")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(fontsize=9)

    ax = axes[1]
    city_ret = pd.read_csv(OUT_DIR / "q6_retention_by_home_city_clean.csv")
    sns.barplot(data=city_ret, y="home_city_clean", x="ret_90d_pct", color=PALETTE["primary"], alpha=0.88, ax=ax)
    ax.axvline(base_ret90, color=PALETTE["red"], linestyle="--", lw=1.3, label=f"Avg ({base_ret90:.1f}%)")
    ax.set_title("90-Day Retention by City (Mature Cohorts)", fontweight="bold")
    ax.set_xlabel("90-Day Retention (%)")
    ax.set_ylabel("")
    ax.set_xlim(65, 82)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(fontsize=9)
    for i, v in enumerate(city_ret["ret_90d_pct"]):
        ax.text(v + 0.4, i, f"{v:.1f}%", va="center", fontsize=8.5, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "13_q6_early_failure_dose_response.png", dpi=150)
    plt.close(fig)

    metrics = {
        "mature_90d_riders": int(len(mature)),
        "overall_ret_90d_pct": round(float(base_ret90), 2),
        "top_drivers": drivers_df.head(5).to_dict(orient="records"),
        "dose_response": dose.round(2).to_dict(orient="records"),
        "by_city": seg_tables["home_city_clean"],
        "by_plan_type": seg_tables["plan_type"],
        "by_vehicle_class": seg_tables["vehicle_class"],
    }
    with open(OUT_DIR / "q6_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print("\n=== Q6 HEADLINE METRICS ===")
    print(json.dumps(metrics, indent=2))
    print(f"Saved Q6 charts to: {FIG_DIR}")


if __name__ == "__main__":
    main()
