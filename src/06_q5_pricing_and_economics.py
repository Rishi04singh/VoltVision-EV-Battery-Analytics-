"""
Part 2 (Rishi) — Core Question 5: Pricing & Partner Economics
  - Base price change (timing & magnitude)
  - Peak/off-peak pricing pilot (identify pilot cities, dates, swap-timing shift & DiD vs control)
  - Fleet partner unit economics (true contribution margin: revenue - energy - exact battery wear - allocated station fixed cost)
  - FP-03 ZipDrop contract amendment (Nov 1, 2024: 12% -> 28% discount, no peak surcharge)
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
    print("Loading cleaned Parquet tables for Q5 ...")
    se_cols = [
        "event_id", "station_id", "event_date", "event_hour", "year_month",
        "battery_out_id", "tariff_code", "list_price_inr", "discount_inr",
        "amount_charged_inr", "energy_to_recharge_kwh", "grid_tariff_inr_kwh",
        "city", "partner_id", "vehicle_class", "plan_type",
        "is_completed", "is_test_station", "is_near_dup_offline",
    ]
    se = pd.read_parquet(CLEAN_DIR / "swap_events_clean.parquet", columns=se_cols)
    fp = pd.read_parquet(CLEAN_DIR / "fleet_partners_clean.parquet")
    stations = pd.read_parquet(CLEAN_DIR / "stations_clean.parquet")
    batteries = pd.read_parquet(CLEAN_DIR / "batteries_clean.parquet")

    # Completed, active swaps only for pricing/revenue/margin analysis
    comp = se[(~se["is_test_station"]) & (~se["is_near_dup_offline"]) & (se["is_completed"])].copy()
    del se
    print(f"Completed active swaps: {len(comp):,}")

    # =========================================================================
    # 1. Exact Battery Wear Cost Proxy (using batteries.csv purchase_cost_inr & pack life)
    #    Normal 2W/3W packs: ~2,000 cycles est. lifetime; Kyron bad lots degrade 3.2x faster!
    # =========================================================================
    bat_cost = batteries[["battery_id", "purchase_cost_inr", "supplier", "manufacturing_lot", "pack_type"]].copy()
    is_bad_kyron = bat_cost["manufacturing_lot"].isin(["KY-2407", "KY-2408", "KY-2409"])
    est_cycles = np.where(is_bad_kyron, 650.0, 2000.0)
    bat_cost["wear_cost_per_swap_inr"] = bat_cost["purchase_cost_inr"] / est_cycles
    comp = comp.merge(
        bat_cost[["battery_id", "wear_cost_per_swap_inr"]],
        left_on="battery_out_id",
        right_on="battery_id",
        how="left",
    ).drop(columns=["battery_id"])
    fallback_wear = pd.Series(
        np.where(comp["vehicle_class"] == "3W", 34.0, 16.0),
        index=comp.index,
    )
    comp["wear_cost_per_swap_inr"] = comp["wear_cost_per_swap_inr"].fillna(fallback_wear)

    # Exact Station Fixed Cost Allocation (monthly rent + maintenance allocated evenly to swaps that station-month)
    stn_fixed = stations[~stations["is_test_station"]][["station_id", "monthly_rent_inr", "monthly_maintenance_inr"]].copy()
    stn_fixed["monthly_fixed_inr"] = stn_fixed["monthly_rent_inr"] + stn_fixed["monthly_maintenance_inr"]
    swaps_per_stn_mo = comp.groupby(["station_id", "year_month"], observed=True)["event_id"].count().rename("stn_mo_swaps").reset_index()
    swaps_per_stn_mo = swaps_per_stn_mo.merge(stn_fixed[["station_id", "monthly_fixed_inr"]], on="station_id", how="left")
    swaps_per_stn_mo["alloc_fixed_inr"] = swaps_per_stn_mo["monthly_fixed_inr"] / swaps_per_stn_mo["stn_mo_swaps"]

    comp = comp.merge(swaps_per_stn_mo[["station_id", "year_month", "alloc_fixed_inr"]], on=["station_id", "year_month"], how="left")
    comp["energy_cost_inr"] = comp["energy_to_recharge_kwh"] * comp["grid_tariff_inr_kwh"]
    comp["gross_margin_before_fixed_inr"] = comp["amount_charged_inr"] - comp["energy_cost_inr"] - comp["wear_cost_per_swap_inr"]
    comp["true_cm_inr"] = comp["gross_margin_before_fixed_inr"] - comp["alloc_fixed_inr"]

    # Monthly True Unit Economics trend (comparing against Part 1 proxy!)
    monthly_econ = comp.groupby("year_month", observed=True).agg(
        completed_swaps=("event_id", "count"),
        avg_list_price=("list_price_inr", "mean"),
        avg_discount=("discount_inr", "mean"),
        avg_net_rev=("amount_charged_inr", "mean"),
        avg_energy_cost=("energy_cost_inr", "mean"),
        avg_wear_cost=("wear_cost_per_swap_inr", "mean"),
        avg_fixed_alloc=("alloc_fixed_inr", "mean"),
        avg_cm_before_fixed=("gross_margin_before_fixed_inr", "mean"),
        avg_true_cm=("true_cm_inr", "mean"),
        total_rev_cr=("amount_charged_inr", lambda s: s.sum() / 1e7),
        total_true_cm_cr=("true_cm_inr", lambda s: s.sum() / 1e7),
    ).reset_index()
    monthly_econ.to_csv(OUT_DIR / "q5_monthly_true_unit_economics.csv", index=False)

    # =========================================================================
    # 2. Identify Peak/Off-Peak Pricing Pilot (Cities, Dates & DiD Shift)
    # =========================================================================
    pilot_rows = comp[comp["tariff_code"].isin(["PEAK", "OFFPEAK"])]
    pilot_cities = sorted(pilot_rows["city"].astype(str).unique().tolist())
    pilot_start = str(pilot_rows["event_date"].min().date()) if len(pilot_rows) else None
    pilot_end = str(pilot_rows["event_date"].max().date()) if len(pilot_rows) else None
    peak_hours = sorted(pilot_rows[pilot_rows["tariff_code"] == "PEAK"]["event_hour"].unique().tolist())
    offpeak_hours = sorted(pilot_rows[pilot_rows["tariff_code"] == "OFFPEAK"]["event_hour"].unique().tolist())
    print(f"Detected Pricing Pilot: cities={pilot_cities}, window={pilot_start}..{pilot_end}, peak_hours={peak_hours}")

    # DiD check on peak-hour share: Pilot cities vs Control cities, Pre vs During pilot
    if pilot_cities and pilot_start:
        p_start_ts = pd.Timestamp(pilot_start)
        p_end_ts = pd.Timestamp(pilot_end)
        comp["is_pilot_city"] = comp["city"].astype(str).isin(pilot_cities)
        comp["is_peak_hr"] = comp["event_hour"].isin(peak_hours)
        # Pre window: same length before pilot start
        win_days = (p_end_ts - p_start_ts).days + 1
        pre_start_ts = p_start_ts - pd.Timedelta(days=win_days)
        did_df = comp[(comp["event_date"] >= pre_start_ts) & (comp["event_date"] <= p_end_ts)].copy()
        did_df["period"] = np.where(did_df["event_date"] >= p_start_ts, "During Pilot", "Pre-Pilot")

        did_summary = did_df.groupby(["is_pilot_city", "period"], observed=True).agg(
            swaps=("event_id", "count"),
            peak_hour_share_pct=("is_peak_hr", lambda s: s.mean() * 100),
            avg_net_rev=("amount_charged_inr", "mean"),
            avg_true_cm=("true_cm_inr", "mean"),
        ).reset_index()
        did_summary["group"] = np.where(did_summary["is_pilot_city"], "Pilot Cities", "Control Cities")
        did_summary.to_csv(OUT_DIR / "q5_pricing_pilot_did.csv", index=False)

        # Compute exact DiD estimate for peak-hour share
        def get_val(grp, per, col):
            return float(did_summary[(did_summary["group"] == grp) & (did_summary["period"] == per)][col].iloc[0])

        pilot_diff = get_val("Pilot Cities", "During Pilot", "peak_hour_share_pct") - get_val("Pilot Cities", "Pre-Pilot", "peak_hour_share_pct")
        ctrl_diff = get_val("Control Cities", "During Pilot", "peak_hour_share_pct") - get_val("Control Cities", "Pre-Pilot", "peak_hour_share_pct")
        did_peak_shift_pp = pilot_diff - ctrl_diff

        pilot_cm_diff = get_val("Pilot Cities", "During Pilot", "avg_true_cm") - get_val("Pilot Cities", "Pre-Pilot", "avg_true_cm")
        ctrl_cm_diff = get_val("Control Cities", "During Pilot", "avg_true_cm") - get_val("Control Cities", "Pre-Pilot", "avg_true_cm")
        did_cm_inr = pilot_cm_diff - ctrl_cm_diff

        # Segment-level peak hour shift inside pilot cities
        seg_did = did_df[did_df["is_pilot_city"]].groupby(["plan_type", "period"], observed=True).agg(
            peak_hour_share_pct=("is_peak_hr", lambda s: s.mean() * 100),
            avg_net_rev=("amount_charged_inr", "mean"),
        ).reset_index()
        seg_did.to_csv(OUT_DIR / "q5_pilot_segment_response.csv", index=False)
    else:
        did_summary = pd.DataFrame()
        did_peak_shift_pp = 0.0
        did_cm_inr = 0.0

    # =========================================================================
    # 3. Fleet Partner True Unit Economics & FP-03 ZipDrop Amendment
    # =========================================================================
    comp["partner_grp"] = comp["partner_id"].astype(str).replace({"nan": "INDEPENDENT"})
    partner_econ = comp.groupby("partner_grp", observed=True).agg(
        completed_swaps=("event_id", "count"),
        gross_rev_inr=("amount_charged_inr", "sum"),
        avg_list_price=("list_price_inr", "mean"),
        avg_discount=("discount_inr", "mean"),
        avg_net_rev=("amount_charged_inr", "mean"),
        avg_energy_cost=("energy_cost_inr", "mean"),
        avg_wear_cost=("wear_cost_per_swap_inr", "mean"),
        avg_fixed_alloc=("alloc_fixed_inr", "mean"),
        avg_true_cm=("true_cm_inr", "mean"),
        total_true_cm_inr=("true_cm_inr", "sum"),
    ).reset_index()
    partner_econ = partner_econ.merge(
        fp[["partner_id", "partner_name", "partner_segment", "vehicle_class", "contract_type",
            "discount_pct", "amendment_date", "discount_pct_after_amendment", "peak_surcharge_billable", "payment_terms_days"]],
        left_on="partner_grp",
        right_on="partner_id",
        how="left",
    )
    partner_econ["partner_name"] = partner_econ["partner_name"].fillna("Independent Riders")
    partner_econ["partner_segment"] = partner_econ["partner_segment"].fillna("independent")
    partner_econ["rev_cr"] = partner_econ["gross_rev_inr"] / 1e7
    partner_econ["total_cm_cr"] = partner_econ["total_true_cm_inr"] / 1e7
    partner_econ["cm_margin_pct"] = partner_econ["total_true_cm_inr"] / partner_econ["gross_rev_inr"] * 100
    partner_econ.sort_values("total_true_cm_inr", ascending=False, inplace=True)
    partner_econ.to_csv(OUT_DIR / "q5_fleet_partner_economics.csv", index=False)

    # ZipDrop (FP-03) before vs after amendment (2024-11-01)
    zd = comp[comp["partner_grp"] == "FP-03"].copy()
    zd["amend_period"] = np.where(zd["event_date"] >= "2024-11-01", "Post-Amendment (28% disc)", "Pre-Amendment (12% disc)")
    zd_comp = zd.groupby("amend_period").agg(
        completed_swaps=("event_id", "count"),
        avg_net_rev=("amount_charged_inr", "mean"),
        avg_energy_cost=("energy_cost_inr", "mean"),
        avg_wear_cost=("wear_cost_per_swap_inr", "mean"),
        avg_fixed_alloc=("alloc_fixed_inr", "mean"),
        avg_true_cm=("true_cm_inr", "mean"),
        total_cm_cr=("true_cm_inr", lambda s: s.sum() / 1e7),
    ).reset_index()
    zd_comp.to_csv(OUT_DIR / "q5_zipdrop_amendment_impact.csv", index=False)

    # Monthly ZipDrop vs Rest-of-Network true CM/swap
    comp["is_zipdrop"] = comp["partner_grp"] == "FP-03"
    zd_monthly = comp.groupby(["year_month", "is_zipdrop"], observed=True)["true_cm_inr"].mean().unstack()
    zd_monthly.columns = ["other_riders_cm", "zipdrop_cm"]
    zd_monthly.to_csv(OUT_DIR / "q5_zipdrop_vs_rest_monthly_cm.csv")

    # =========================================================================
    # FIGURE 10: Pricing Pilot DiD & Monthly True Unit Economics
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.2))
    fig.suptitle("Core Q5: Peak/Off-Peak Pricing Pilot & ZipDrop Contract Impact", fontsize=14, fontweight="bold")

    ax = axes[0]
    if len(did_summary):
        sns.barplot(data=did_summary, x="group", y="peak_hour_share_pct", hue="period",
                    palette={"Pre-Pilot": PALETTE["slate"], "During Pilot": PALETTE["teal"]}, ax=ax)
        ax.set_title(f"Peak-Hour Swap Share (DiD = {did_peak_shift_pp:+.2f} pp)", fontweight="bold")
        ax.set_xlabel(f"Pilot Cities: {', '.join(pilot_cities)}")
        ax.set_ylabel("% of Swaps in Peak Hours")
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))

    ax = axes[1]
    xm = np.arange(len(zd_monthly))
    ml = [m[2:] for m in zd_monthly.index]
    ax.plot(xm, zd_monthly["other_riders_cm"], "o-", color=PALETTE["teal"], lw=2.3, label="Rest of Network")
    ax.plot(xm, zd_monthly["zipdrop_cm"], "s-", color=PALETTE["red"], lw=2.3, label="FP-03 ZipDrop")
    if "2024-11" in zd_monthly.index:
        idx_nov = list(zd_monthly.index).index("2024-11")
        ax.axvline(idx_nov, color=PALETTE["red"], linestyle="--", lw=1.4, label="ZipDrop 12%→28% Disc")
    ax.axhline(0, color="black", lw=0.8, alpha=0.5)
    ax.set_title("True Contribution Margin per Swap: ZipDrop vs Network", fontweight="bold")
    ax.set_ylabel("INR / Completed Swap")
    ax.set_xticks(xm)
    ax.set_xticklabels(ml, rotation=45, ha="right")
    ax.legend(fontsize=8.5)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "10_q5_pricing_pilot_did.png", dpi=150)
    plt.close(fig)

    # =========================================================================
    # FIGURE 11: Fleet Partner Revenue vs True Contribution Margin
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    fig.suptitle("Core Q5: Partner Value — Volume & Revenue vs True Contribution Margin", fontsize=14, fontweight="bold")

    pe_plot = partner_econ.sort_values("avg_true_cm", ascending=True)
    ax = axes[0]
    colors = [PALETTE["red"] if r.partner_grp == "FP-03" else (PALETTE["teal"] if r.avg_true_cm > 0 else PALETTE["accent"]) for r in pe_plot.itertuples()]
    ax.barh(pe_plot["partner_name"], pe_plot["avg_true_cm"], color=colors, alpha=0.9)
    ax.axvline(0, color="black", lw=0.9)
    ax.set_title("Avg True Contribution Margin per Swap (INR)", fontweight="bold")
    ax.set_xlabel("INR / Swap (after energy, wear & station fixed cost)")
    for i, v in enumerate(pe_plot["avg_true_cm"]):
        off = 0.4 if v >= 0 else -0.4
        ha = "left" if v >= 0 else "right"
        ax.text(v + off, i, f"₹{v:.1f}", va="center", ha=ha, fontsize=8.5, fontweight="bold")

    ax = axes[1]
    fleet_only = partner_econ[partner_econ["partner_grp"] != "INDEPENDENT"].sort_values("rev_cr", ascending=True)
    y = np.arange(len(fleet_only))
    h = 0.38
    ax.barh(y + h / 2, fleet_only["rev_cr"], height=h, color=PALETTE["primary"], label="Gross Revenue (₹ Cr)")
    ax.barh(y - h / 2, fleet_only["total_cm_cr"], height=h, color=PALETTE["teal"], label="Total True Margin (₹ Cr)")
    ax.axvline(0, color="black", lw=0.9)
    ax.set_yticks(y)
    ax.set_yticklabels(fleet_only["partner_name"], fontsize=9)
    ax.set_title("Fleet Partners: Revenue vs Total Contribution Margin", fontweight="bold")
    ax.set_xlabel("INR Crore (18 Months)")
    ax.legend(fontsize=9)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "11_q5_fleet_partner_margins.png", dpi=150)
    plt.close(fig)

    metrics = {
        "pilot_cities": pilot_cities,
        "pilot_window": f"{pilot_start} to {pilot_end}",
        "peak_hours": peak_hours,
        "did_peak_hour_shift_pp": round(did_peak_shift_pp, 2),
        "did_true_cm_inr": round(did_cm_inr, 2),
        "zipdrop_amendment": zd_comp.round(2).to_dict(orient="records"),
        "top_3_partners_by_total_cm": partner_econ[["partner_name", "rev_cr", "total_cm_cr", "avg_true_cm"]].head(4).round(2).to_dict(orient="records"),
        "bottom_3_partners_by_avg_cm": partner_econ.sort_values("avg_true_cm")[["partner_name", "rev_cr", "total_cm_cr", "avg_true_cm"]].head(3).round(2).to_dict(orient="records"),
    }
    with open(OUT_DIR / "q5_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print("\n=== Q5 HEADLINE METRICS ===")
    print(json.dumps(metrics, indent=2))
    print(f"Saved Q5 charts to: {FIG_DIR}")


if __name__ == "__main__":
    main()
