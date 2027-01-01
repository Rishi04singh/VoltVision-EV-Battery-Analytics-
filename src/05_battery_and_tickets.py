"""
Part 2 (Palak) — Core Q4 (Battery Supplier, Lot Health & Range Impact)
                  + Optional Task (Support Ticket Text Audit: English + Hinglish vs Category)

Inputs:
  - batteries.csv
  - data_clean/swap_events_clean.parquet
  - support_tickets.csv

Outputs (saved under outputs/part2/):
  - battery_supplier_summary.csv
  - battery_lot_summary.csv
  - soh_monthly_trajectory_2w.csv
  - soh_vs_range_bins.csv
  - support_ticket_category_audit.csv
  - support_ticket_comment_mapping.csv
  - support_ticket_kyron_rates.csv
  - part2_palak_metrics.json
  - PALAK_PART2_SUMMARY.md
  - figures/01_battery_supplier_and_lot_soh.png
  - figures/02_soh_degradation_over_time.png
  - figures/03_soh_vs_range_impact.png
  - figures/04_support_tickets_comment_audit.png
  - figures/05_support_tickets_defective_kyron_link.png
"""
from pathlib import Path
import json
import re
import pandas as pd
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import matplotlib.dates as mdates
import seaborn as sns

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data_clean"
OUT_DIR = ROOT / "outputs" / "part2"
FIG_DIR = OUT_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

DEFECTIVE_LOTS = ["KY-2407", "KY-2408", "KY-2409"]

sns.set_theme(style="whitegrid", context="notebook", font_scale=1.0)
PALETTE = {
    "primary": "#1B4965",
    "teal": "#2A9D8F",
    "amber": "#E9C46A",
    "accent": "#E07A5F",
    "red": "#C1121F",
    "slate": "#5C6B73",
    "purple": "#6D597A",
}
LOT_COLORS = {
    "Cellora (Normal)": "#1B4965",
    "Amptek (Normal)": "#2A9D8F",
    "Kyron (Normal)": "#E9C46A",
    "Kyron (KY-2407/08/09)": "#C1121F",
}


# ---------------------------------------------------------------------------
# Text helpers for English + Hinglish + Typo Normalization (Task 2)
# ---------------------------------------------------------------------------
TYPO_MAP = {
    r"\bstaions\b": "stations",
    r"\bstaion\b": "station",
    r"\bbattry\b": "battery",
    r"\brnage\b": "range",
}

HINGLISH_PATTERN = re.compile(
    r"\b(ho gaya|hai|nahi|bahut|bohot|mein|tha|thi|aaj|aajkal|kal se|"
    r"lag raha|lagti|dikkat|gaadi|raha|kata|laga|bina|bataye|mila|"
    r"lamba|lambi|koi|sab|ke liye|ke time|is baar|pe)\b",
    flags=re.IGNORECASE,
)


def normalize_comment(text: str) -> str:
    s = str(text).strip().lower()
    for pat, repl in TYPO_MAP.items():
        s = re.sub(pat, repl, s)
    return s


def has_typo(text: str) -> bool:
    s = str(text).strip().lower()
    return any(re.search(pat, s) for pat in TYPO_MAP)


def detect_language(text: str) -> str:
    s = str(text).strip().lower()
    return "Hinglish" if HINGLISH_PATTERN.search(s) else "English"


def classify_comment_intent(text: str) -> str:
    """
    Independent rule-based intent classifier using English + Hinglish keywords
    after typo normalization.
    """
    s = normalize_comment(text)
    if any(k in s for k in ["app crash", "qr code", "nearby station", "app not showing"]):
        return "app_issue"
    if any(k in s for k in ["amount galat", "charged extra", "surcharge"]):
        return "billing_dispute"
    if any(k in s for k in ["queue", "lambi line", "waited 20 min"]):
        return "long_queue"
    if any(k in s for k in ["no battery available", "empty station", "koi charged battery nahi", "sab batteries discharge"]):
        return "no_battery_available"
    if any(k in s for k in ["proper range", "battery discharge fast", "range kam", "range bohot kam", "scooter dying at"]):
        return "low_range"
    if any(k in s for k in ["vehicle performance", "bike problem lag raha", "scooter weak"]):
        return "vague_vehicle_weak"
    return "unmatched"


# ---------------------------------------------------------------------------
# TASK 1: Battery Supplier, Manufacturing Lots & Range Impact (Core Q4)
# ---------------------------------------------------------------------------
def run_battery_analysis():
    print("\n=== TASK 1: Battery Health, Lots & Range Impact ===")
    bat = pd.read_csv(ROOT / "batteries.csv")
    bat["manufacture_date"] = pd.to_datetime(bat["manufacture_date"])
    bat["commission_date"] = pd.to_datetime(bat["commission_date"])
    bat["retired_date"] = pd.to_datetime(bat["retired_date"])
    bat["is_retired"] = bat["retired_date"].notna()
    bat["initial_soh_clean"] = bat["initial_soh_pct"].clip(upper=100.0)
    bat["current_soh_clean"] = bat["current_soh_pct"].clip(upper=100.0)
    bat["soh_loss_pct"] = bat["initial_soh_clean"] - bat["current_soh_clean"]
    bat["is_defective_lot"] = bat["manufacturing_lot"].isin(DEFECTIVE_LOTS)
    bat["lot_group"] = np.where(
        bat["is_defective_lot"],
        "Kyron (KY-2407/08/09)",
        bat["supplier"] + " (Normal)",
    )

    # 1A. Supplier x pack_type summary (stratified + overall)
    sup_pack = (
        bat.groupby(["pack_type", "supplier", "lot_group"], observed=True)
        .agg(
            packs=("battery_id", "count"),
            n_lots=("manufacturing_lot", "nunique"),
            avg_initial_soh=("initial_soh_clean", "mean"),
            avg_current_soh=("current_soh_clean", "mean"),
            avg_soh_loss=("soh_loss_pct", "mean"),
            median_soh_loss=("soh_loss_pct", "median"),
            retired_packs=("is_retired", "sum"),
            retired_pct=("is_retired", lambda s: s.mean() * 100),
            total_cost_cr=("purchase_cost_inr", lambda s: s.sum() / 1e7),
            retired_cost_cr=("purchase_cost_inr", lambda s: s[bat.loc[s.index, "is_retired"]].sum() / 1e7),
        )
        .reset_index()
        .sort_values(["pack_type", "avg_soh_loss"], ascending=[True, False])
    )
    sup_pack.to_csv(OUT_DIR / "battery_supplier_summary.csv", index=False)

    # Overall supplier rollup (for comparison with stratified view)
    sup_overall = (
        bat.groupby("supplier", observed=True)
        .agg(
            packs=("battery_id", "count"),
            n_lots=("manufacturing_lot", "nunique"),
            avg_current_soh=("current_soh_clean", "mean"),
            avg_soh_loss=("soh_loss_pct", "mean"),
            retired_packs=("is_retired", "sum"),
            retired_pct=("is_retired", lambda s: s.mean() * 100),
            total_cost_cr=("purchase_cost_inr", lambda s: s.sum() / 1e7),
            retired_cost_cr=("purchase_cost_inr", lambda s: s[bat.loc[s.index, "is_retired"]].sum() / 1e7),
        )
        .reset_index()
        .sort_values("avg_soh_loss", ascending=False)
    )

    # 1B. Lot-level summary (all 55 manufacturing lots)
    lot_summary = (
        bat.groupby(["supplier", "manufacturing_lot", "is_defective_lot"], observed=True)
        .agg(
            packs=("battery_id", "count"),
            packs_2w=("pack_type", lambda s: (s == "2W_2.1kWh").sum()),
            packs_3w=("pack_type", lambda s: (s == "3W_4.8kWh").sum()),
            min_mfg_date=("manufacture_date", "min"),
            max_mfg_date=("manufacture_date", "max"),
            avg_initial_soh=("initial_soh_clean", "mean"),
            avg_current_soh=("current_soh_clean", "mean"),
            avg_soh_loss=("soh_loss_pct", "mean"),
            min_current_soh=("current_soh_clean", "min"),
            max_current_soh=("current_soh_clean", "max"),
            retired_packs=("is_retired", "sum"),
            retired_pct=("is_retired", lambda s: s.mean() * 100),
            total_cost_cr=("purchase_cost_inr", lambda s: s.sum() / 1e7),
            retired_cost_cr=("purchase_cost_inr", lambda s: s[bat.loc[s.index, "is_retired"]].sum() / 1e7),
        )
        .reset_index()
        .sort_values("avg_soh_loss", ascending=False)
    )
    lot_summary.to_csv(OUT_DIR / "battery_lot_summary.csv", index=False)

    # Check BMS firmware invariance within defective lots
    bms_check = (
        bat[bat["is_defective_lot"]]
        .groupby("bms_firmware", observed=True)
        .agg(packs=("battery_id", "count"), avg_soh_loss=("soh_loss_pct", "mean"))
        .to_dict(orient="index")
    )

    # 1C. Load active completed swaps & join battery_in_id (the pack returning from the trip!)
    print("Loading swap_events_clean.parquet (battery + range columns) ...")
    se_cols = [
        "event_date", "year_month", "city", "vehicle_class",
        "battery_in_id", "battery_out_id", "soc_in_pct", "soc_out_pct_clean",
        "soh_in_pct_clean", "soh_out_pct_clean", "km_clean",
        "is_completed", "is_test_station", "is_near_dup_offline",
    ]
    se = pd.read_parquet(CLEAN_DIR / "swap_events_clean.parquet", columns=se_cols)
    active = se[
        (~se["is_test_station"])
        & (~se["is_near_dup_offline"])
        & (se["is_completed"])
    ].copy()
    del se

    bat_join = bat[["battery_id", "supplier", "manufacturing_lot", "pack_type", "lot_group", "is_defective_lot"]].rename(
        columns={"battery_id": "battery_in_id"}
    )
    active = active.merge(bat_join, on="battery_in_id", how="left")

    # Monthly 2W SoH trajectory by lot group
    a2w = active[active["pack_type"] == "2W_2.1kWh"].copy()
    soh_monthly_2w = (
        a2w.groupby(["year_month", "lot_group"], observed=True)["soh_in_pct_clean"]
        .agg(["count", "mean", "median"])
        .reset_index()
    )
    soh_monthly_2w.to_csv(OUT_DIR / "soh_monthly_trajectory_2w.csv", index=False)

    # Degradation rate comparison (Sep 2024 -> Jun 2025 common calendar window)
    piv_2w = soh_monthly_2w.pivot(index="year_month", columns="lot_group", values="mean")
    deg_kyron = float(piv_2w.loc["2024-09", "Kyron (KY-2407/08/09)"] - piv_2w.loc["2025-06", "Kyron (KY-2407/08/09)"])
    deg_cellora = float(piv_2w.loc["2024-09", "Cellora (Normal)"] - piv_2w.loc["2025-06", "Cellora (Normal)"])
    deg_amptek = float(piv_2w.loc["2024-09", "Amptek (Normal)"] - piv_2w.loc["2025-06", "Amptek (Normal)"])

    # Range (km_clean) vs SoH (soh_in_pct_clean) by vehicle class
    range_rows = []
    reg_stats = {}
    bins_2w = [50, 60, 65, 70, 75, 80, 85, 90, 95, 100.1]
    labels_2w = ["50–60%", "60–65%", "65–70%", "70–75%", "75–80%", "80–85%", "85–90%", "90–95%", "95–100%"]
    bins_3w = [65, 75, 80, 85, 90, 95, 100.1]
    labels_3w = ["65–75%", "75–80%", "80–85%", "85–90%", "90–95%", "95–100%"]

    for vc, pk, bins, labels in [
        ("2W", "2W_2.1kWh", bins_2w, labels_2w),
        ("3W", "3W_4.8kWh", bins_3w, labels_3w),
    ]:
        sub = active[(active["pack_type"] == pk) & active["km_clean"].notna()].copy()
        lr = stats.linregress(sub["soh_in_pct_clean"], sub["km_clean"])
        r_out = float(sub["km_clean"].corr(sub["soh_out_pct_clean"]))
        reg_stats[vc] = {
            "n_swaps": int(len(sub)),
            "pearson_r_soh_in": round(float(lr.rvalue), 4),
            "pearson_r_soh_out": round(r_out, 4),
            "r_squared": round(float(lr.rvalue ** 2), 4),
            "slope_km_per_1pp_soh": round(float(lr.slope), 4),
            "km_lost_per_10pp_soh": round(float(lr.slope * 10), 2),
            "intercept": round(float(lr.intercept), 2),
            "p_value": float(lr.pvalue),
        }
        sub["soh_bin"] = pd.cut(sub["soh_in_pct_clean"], bins=bins, labels=labels, right=False)
        grp = (
            sub.groupby("soh_bin", observed=True)["km_clean"]
            .agg(
                swaps="count",
                mean_km="mean",
                median_km="median",
                q25_km=lambda s: s.quantile(0.25),
                q75_km=lambda s: s.quantile(0.75),
            )
            .reset_index()
        )
        grp["mean_soh"] = (
            sub.groupby("soh_bin", observed=True)["soh_in_pct_clean"].mean().values
        )
        grp["pack_type"] = pk
        range_rows.append(grp)

    soh_range_df = pd.concat(range_rows, ignore_index=True)
    soh_range_df.to_csv(OUT_DIR / "soh_vs_range_bins.csv", index=False)

    # 2W range by lot group
    a2w_km = a2w[a2w["km_clean"].notna()].copy()
    range_by_lot_2w = (
        a2w_km.groupby("lot_group", observed=True)
        .agg(
            swaps=("km_clean", "count"),
            mean_soh=("soh_in_pct_clean", "mean"),
            mean_km=("km_clean", "mean"),
            median_km=("km_clean", "median"),
            pct_lt45=("km_clean", lambda s: (s < 45).mean() * 100),
            pct_lt55=("km_clean", lambda s: (s < 55).mean() * 100),
        )
        .reset_index()
    )

    # -----------------------------------------------------------------------
    # FIGURE 1: Supplier Comparison (Stratified) + All 55 Lots Outlier Plot
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1.0, 1.25]})

    # Left: Mean SoH loss by lot_group, split by 2W vs 3W
    ax = axes[0]
    order_lg = ["Kyron (KY-2407/08/09)", "Cellora (Normal)", "Amptek (Normal)", "Kyron (Normal)"]
    bar_df = sup_pack.copy()
    bar_df["pack_label"] = bar_df["pack_type"].map({"2W_2.1kWh": "2W (2.1 kWh)", "3W_4.8kWh": "3W (4.8 kWh)"})
    sns.barplot(
        data=bar_df, x="pack_label", y="avg_soh_loss", hue="lot_group",
        hue_order=order_lg, palette=LOT_COLORS, ax=ax, edgecolor="white", linewidth=0.8,
    )
    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f%%", fontsize=9, fontweight="bold", padding=3)
    ax.set_title("A. Avg SoH Loss by Supplier & Pack Type", fontsize=12.5, fontweight="bold", pad=10)
    ax.set_xlabel("")
    ax.set_ylabel("Mean SoH Loss (Initial − Current, pp)")
    ax.set_ylim(0, 48)
    ax.legend(title="Supplier / Lot Cohort", loc="upper right", bbox_to_anchor=(0.99, 0.99),
              frameon=True, facecolor="white", fontsize=8.3, title_fontsize=8.8)
    ax.annotate(
        "Normal Kyron 3W lots\nmatch Cellora & Amptek\n(12.7% loss, 0% retired)",
        xy=(1.3, 15.2), xytext=(0.76, 22.8),
        fontsize=8.1, color=PALETTE["slate"],
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#FFF9E6", edgecolor="#E9C46A"),
        arrowprops=dict(arrowstyle="->", color=PALETTE["slate"], lw=1.1),
    )

    # Right: All 55 manufacturing lots lollipop/dot plot
    ax = axes[1]
    ls = lot_summary.sort_values("avg_soh_loss", ascending=True).reset_index(drop=True)
    y_pos = np.arange(len(ls))
    colors = [
        PALETTE["red"] if d else (
            PALETTE["primary"] if s == "Cellora" else (PALETTE["teal"] if s == "Amptek" else PALETTE["amber"])
        )
        for s, d in zip(ls["supplier"], ls["is_defective_lot"])
    ]
    ax.hlines(y_pos, 0, ls["avg_soh_loss"], color=colors, alpha=0.55, linewidth=1.6)
    ax.scatter(ls["avg_soh_loss"], y_pos, color=colors, s=42, zorder=3)
    ax.axvline(19.0, color=PALETTE["slate"], linestyle="--", linewidth=1.1, alpha=0.7)
    ax.text(19.4, 8, "All 52 normal lots:\n12.6%–18.6% avg loss\n(0 retired)", fontsize=8.5, color=PALETTE["slate"])

    # Highlight the 3 bad Kyron lots with clean vertical spacing
    offsets = [-2.2, 0.0, 2.2]
    for offset, idx in zip(offsets, range(len(ls) - 3, len(ls))):
        row = ls.iloc[idx]
        ax.annotate(
            f"{row['manufacturing_lot']} ({row['avg_soh_loss']:.1f}%, {row['retired_pct']:.0f}% ret.)",
            xy=(row["avg_soh_loss"] + 0.3, idx),
            xytext=(row["avg_soh_loss"] + 1.5, idx + offset),
            va="center", fontsize=8.2, fontweight="bold", color=PALETTE["red"],
            arrowprops=dict(arrowstyle="-", color=PALETTE["red"], lw=0.8, alpha=0.65),
        )

    ax.set_yticks([])
    ax.set_xlim(0, 58)
    ax.set_ylim(-1.5, len(ls) + 2.5)
    ax.set_xlabel("Lot Mean SoH Loss (percentage points)")
    ax.set_ylabel("All 55 Manufacturing Lots (sorted)")
    ax.set_title("B. Every Manufacturing Lot: 3 Outliers Isolated", fontsize=12.5, fontweight="bold", pad=10)

    # Custom legend on panel B
    from matplotlib.lines import Line2D
    handles = [
        Line2D([0], [0], marker="o", color="w", label="Kyron (KY-2407/08/09)", markerfacecolor=PALETTE["red"], markersize=8),
        Line2D([0], [0], marker="o", color="w", label="Cellora (27 lots)", markerfacecolor=PALETTE["primary"], markersize=7),
        Line2D([0], [0], marker="o", color="w", label="Amptek (16 lots)", markerfacecolor=PALETTE["teal"], markersize=7),
        Line2D([0], [0], marker="o", color="w", label="Kyron Normal (9 lots)", markerfacecolor=PALETTE["amber"], markersize=7),
    ]
    ax.legend(handles=handles, loc="lower right", frameon=True, facecolor="white", fontsize=8.5)

    fig.suptitle(
        "Core Q4 — Battery Health Defect Is Isolated to 3 Kyron Lots (KY-2407, KY-2408, KY-2409)",
        fontsize=14, fontweight="bold", y=1.01,
    )
    plt.tight_layout()
    fig.savefig(FIG_DIR / "01_battery_supplier_and_lot_soh.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # -----------------------------------------------------------------------
    # FIGURE 2: Monthly SoH Degradation Curve + Retirement / Cost Impact
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.5), gridspec_kw={"width_ratios": [1.3, 1.0]})

    ax = axes[0]
    plot_m = soh_monthly_2w.copy()
    plot_m["month_dt"] = pd.to_datetime(plot_m["year_month"] + "-01")
    for lg in ["Cellora (Normal)", "Amptek (Normal)", "Kyron (KY-2407/08/09)"]:
        sub = plot_m[plot_m["lot_group"] == lg].sort_values("month_dt")
        lw = 3.0 if "Kyron" in lg else 2.2
        ls_style = "-" if "Kyron" in lg else ("--" if "Amptek" in lg else "-")
        ax.plot(sub["month_dt"], sub["mean"], marker="o", markersize=5,
                color=LOT_COLORS[lg], linewidth=lw, linestyle=ls_style, label=lg)

    ax.axhline(70, color=PALETTE["slate"], linestyle=":", linewidth=1.2, alpha=0.8)
    ax.text(pd.Timestamp("2024-01-15"), 70.9, "70% SoH End-of-Life Warning Zone", fontsize=8.5, color=PALETTE["slate"])
    ax.annotate(
        "Deployed Sep 2024\n(98.3% SoH)",
        xy=(pd.Timestamp("2024-09-01"), 98.26), xytext=(pd.Timestamp("2024-03-10"), 99.6),
        fontsize=8.3, color=PALETTE["red"],
        bbox=dict(boxstyle="round,pad=0.25", facecolor="#FDECEC", edgecolor=PALETTE["red"], alpha=0.9),
        arrowprops=dict(arrowstyle="->", color=PALETTE["red"], lw=1.1),
    )
    ax.annotate(
        "63.2% SoH by Jun 2025\n(−35.1 pp in 9 mo;\n3.2× faster than normal)",
        xy=(pd.Timestamp("2025-06-01"), 63.16), xytext=(pd.Timestamp("2024-09-15"), 61.5),
        fontsize=8.3, color=PALETTE["red"], fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#FDECEC", edgecolor=PALETTE["red"], alpha=0.9),
        arrowprops=dict(arrowstyle="->", color=PALETTE["red"], lw=1.2),
    )
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_ylim(58, 104)
    ax.set_ylabel("Mean Returning Pack SoH (%)")
    ax.set_title("A. 2W Monthly Battery Health Trajectory (3.20M Swaps)", fontsize=12, fontweight="bold", pad=10)
    ax.legend(loc="lower left", frameon=True, facecolor="white", fontsize=9)

    # Panel B: Retired packs & ₹ Cr exposure
    ax = axes[1]
    lot_cost = (
        bat.groupby("lot_group", observed=True)
        .agg(
            total_packs=("battery_id", "count"),
            retired_packs=("is_retired", "sum"),
            total_cost_cr=("purchase_cost_inr", lambda s: s.sum() / 1e7),
            retired_cost_cr=("purchase_cost_inr", lambda s: s[bat.loc[s.index, "is_retired"]].sum() / 1e7),
        )
        .reset_index()
        .reindex([0, 1, 3, 2])  # Cellora, Amptek, Kyron normal, Kyron bad
    )
    order_names = ["Cellora (Normal)", "Amptek (Normal)", "Kyron (Normal)", "Kyron (KY-2407/08/09)"]
    lot_cost = lot_cost.set_index("lot_group").loc[order_names].reset_index()
    y = np.arange(len(lot_cost))
    ax.barh(y, lot_cost["total_cost_cr"], color="#DCE3E8", height=0.58, label="Active / Remaining Value (₹ Cr)")
    ax.barh(y, lot_cost["retired_cost_cr"], color=PALETTE["red"], height=0.58, label="Retired End-of-Life Value (₹ Cr)")
    for i, r in lot_cost.iterrows():
        lbl = f"₹{r['total_cost_cr']:.2f} Cr ({int(r['total_packs']):,} packs)"
        if r["retired_packs"] > 0:
            lbl = f"₹{r['retired_cost_cr']:.2f} / ₹{r['total_cost_cr']:.2f} Cr\n({int(r['retired_packs']):,} retired = 100% of fleet EOL!)"
        ax.text(r["total_cost_cr"] + 0.25, i, lbl, va="center", fontsize=8.4,
                fontweight="bold" if r["retired_packs"] > 0 else "normal",
                color=PALETTE["red"] if r["retired_packs"] > 0 else PALETTE["slate"])
    ax.set_yticks(y)
    ax.set_yticklabels(["Cellora\n(Normal)", "Amptek\n(Normal)", "Kyron\n(Normal 3W)", "Kyron\n(KY-2407/08/09)"])
    ax.set_xlim(0, 21.5)
    ax.set_xlabel("Purchase Value (₹ Crore)")
    ax.set_title("B. Fleet Purchase Value vs End-of-Life Retirements", fontsize=12, fontweight="bold", pad=10)
    ax.legend(loc="center right", bbox_to_anchor=(0.99, 0.56), frameon=True, facecolor="white", fontsize=8.5)

    fig.suptitle(
        "Core Q4 — Defective Kyron Packs Crossed Normal Fleet Health in 3 Months & Caused 100% of Retirements",
        fontsize=13.5, fontweight="bold", y=1.02,
    )
    plt.tight_layout()
    fig.savefig(FIG_DIR / "02_soh_degradation_over_time.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # -----------------------------------------------------------------------
    # FIGURE 3: Impact of SoH on Delivered Range (km_clean)
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.5), gridspec_kw={"width_ratios": [1.3, 1.0]})

    ax = axes[0]
    for pk, label, color, marker in [
        ("2W_2.1kWh", f"2W (3.20M swaps, r = {reg_stats['2W']['pearson_r_soh_in']:.2f})", PALETTE["primary"], "o"),
        ("3W_4.8kWh", f"3W (371K swaps, r = {reg_stats['3W']['pearson_r_soh_in']:.2f})", PALETTE["teal"], "s"),
    ]:
        sub = soh_range_df[soh_range_df["pack_type"] == pk].sort_values("mean_soh")
        ax.plot(sub["mean_soh"], sub["mean_km"], marker=marker, markersize=6.5, linewidth=2.6, color=color, label=label)
        ax.fill_between(sub["mean_soh"], sub["q25_km"], sub["q75_km"], color=color, alpha=0.14)
        # Annotate endpoints
        first_r, last_r = sub.iloc[0], sub.iloc[-1]
        ax.text(first_r["mean_soh"] - 0.5, first_r["mean_km"] - 4.8, f"{first_r['mean_km']:.1f} km",
                color=color, fontsize=8.5, fontweight="bold", ha="center")
        ax.text(last_r["mean_soh"] - 0.6, last_r["mean_km"] + 2.8, f"{last_r['mean_km']:.1f} km",
                color=color, fontsize=8.5, fontweight="bold", ha="center")

    ax.set_xlabel("Returning Pack State of Health — SoH (%)")
    ax.set_ylabel("Delivered Range — km_clean (mean & IQR band)")
    ax.set_title("A. Delivered Range vs Battery Health (SoH)", fontsize=12, fontweight="bold", pad=10)
    ax.set_xlim(56, 100.5)
    ax.set_ylim(22, 112)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(loc="upper left", frameon=True, facecolor="white", fontsize=9)
    ax.text(
        0.97, 0.06,
        f"Linear slope (OLS):\n• 2W: −{reg_stats['2W']['km_lost_per_10pp_soh']:.1f} km per 10 pp SoH drop\n"
        f"• 3W: −{reg_stats['3W']['km_lost_per_10pp_soh']:.1f} km per 10 pp SoH drop",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=8.7,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F4F7FA", edgecolor="#B0BEC5"),
    )

    # Panel B: 2W Low-range trip share by lot group
    ax = axes[1]
    rbl = range_by_lot_2w.set_index("lot_group").loc[
        ["Cellora (Normal)", "Amptek (Normal)", "Kyron (KY-2407/08/09)"]
    ].reset_index()
    x = np.arange(len(rbl))
    w = 0.36
    b1 = ax.bar(x - w/2, rbl["pct_lt55"], width=w, color=PALETTE["amber"], edgecolor="white", label="% Swaps < 55 km")
    b2 = ax.bar(x + w/2, rbl["pct_lt45"], width=w, color=PALETTE["red"], edgecolor="white", label="% Swaps < 45 km (Severe)")
    ax.bar_label(b1, fmt="%.1f%%", fontsize=9, fontweight="bold", padding=3)
    ax.bar_label(b2, fmt="%.1f%%", fontsize=9, fontweight="bold", padding=3)
    ax.set_xticks(x)
    ax.set_xticklabels([
        f"Cellora\n(avg {rbl.loc[0,'mean_km']:.1f} km)",
        f"Amptek\n(avg {rbl.loc[1,'mean_km']:.1f} km)",
        f"Kyron Bad Lots\n(avg {rbl.loc[2,'mean_km']:.1f} km)",
    ], fontsize=9.5)
    ax.set_ylim(0, 90)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_ylabel("Share of Completed 2W Swaps (%)")
    ax.set_title("B. 2W Short-Range Risk: Bad Lots vs Normal", fontsize=12, fontweight="bold", pad=10)
    ax.legend(loc="upper left", frameon=True, facecolor="white", fontsize=9)

    fig.suptitle(
        "Core Q4 — Lower Battery Health Cuts 2W Range Nearly in Half (67.3 km → 34.9 km)",
        fontsize=13.5, fontweight="bold", y=1.02,
    )
    plt.tight_layout()
    fig.savefig(FIG_DIR / "03_soh_vs_range_impact.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    print("Battery supplier & lot analysis complete.")
    return {
        "supplier_overall": sup_overall.to_dict(orient="records"),
        "supplier_by_pack_type": sup_pack.to_dict(orient="records"),
        "defective_lots": DEFECTIVE_LOTS,
        "defective_lot_total_packs": int(bat["is_defective_lot"].sum()),
        "defective_lot_retired_packs": int(bat.loc[bat["is_defective_lot"], "is_retired"].sum()),
        "fleet_total_retired_packs": int(bat["is_retired"].sum()),
        "defective_lot_cost_cr": round(float(bat.loc[bat["is_defective_lot"], "purchase_cost_inr"].sum() / 1e7), 2),
        "defective_lot_retired_cost_cr": round(float(bat.loc[bat["is_defective_lot"] & bat["is_retired"], "purchase_cost_inr"].sum() / 1e7), 2),
        "bms_firmware_check_defective_lots": bms_check,
        "degradation_sep24_jun25_2w": {
            "kyron_bad_pp": round(deg_kyron, 2),
            "cellora_pp": round(deg_cellora, 2),
            "amptek_pp": round(deg_amptek, 2),
            "speed_multiplier_vs_normal": round(deg_kyron / ((deg_cellora + deg_amptek) / 2), 2),
            "kyron_sep24_soh": round(float(piv_2w.loc["2024-09", "Kyron (KY-2407/08/09)"]), 2),
            "kyron_jun25_soh": round(float(piv_2w.loc["2025-06", "Kyron (KY-2407/08/09)"]), 2),
            "normal_jun25_soh": round(float((piv_2w.loc["2025-06", "Cellora (Normal)"] + piv_2w.loc["2025-06", "Amptek (Normal)"]) / 2), 2),
        },
        "range_regression": reg_stats,
        "range_by_lot_2w": range_by_lot_2w.to_dict(orient="records"),
    }, bat, active


# ---------------------------------------------------------------------------
# TASK 2: Support Tickets Comment Audit (English + Hinglish vs Category)
# ---------------------------------------------------------------------------
def run_ticket_audit(bat: pd.DataFrame, active_swaps: pd.DataFrame):
    print("\n=== TASK 2: Support Tickets English + Hinglish vs Category Audit ===")
    tkt = pd.read_csv(ROOT / "support_tickets.csv")
    tkt["created_ts"] = pd.to_datetime(tkt["created_ts"])
    tkt["year_month"] = tkt["created_ts"].dt.to_period("M").astype(str)
    tkt["is_test_station"] = tkt["station_id"].str.startswith("STN-TST", na=False)
    tkt["language"] = tkt["rider_comment"].apply(detect_language)
    tkt["has_typo"] = tkt["rider_comment"].apply(has_typo)
    tkt["comment_intent"] = tkt["rider_comment"].apply(classify_comment_intent)
    tkt["blames_bike_in_low_range"] = tkt["rider_comment"].str.startswith("scooter dying at", na=False)

    # Save full unique comment mapping audit table (89 unique strings)
    cmap = (
        tkt.groupby(["category", "comment_intent", "language", "has_typo", "rider_comment"])
        .size()
        .reset_index(name="ticket_count")
        .sort_values(["category", "ticket_count"], ascending=[True, False])
    )
    cmap.to_csv(OUT_DIR / "support_ticket_comment_mapping.csv", index=False)

    # Cross-tab confusion matrix: agent category vs text intent
    ct_intent = pd.crosstab(tkt["category"], tkt["comment_intent"], margins=True)
    ct_intent.to_csv(OUT_DIR / "support_ticket_category_audit.csv")

    # Sanity metrics
    specific_cats = ["app_issue", "billing_dispute", "long_queue", "low_range", "no_battery_available"]
    spec_df = tkt[tkt["category"].isin(specific_cats)]
    exact_match_specific = int((spec_df["category"] == spec_df["comment_intent"]).sum())
    other_df = tkt[tkt["category"] == "other"]
    other_vague_pct = float((other_df["comment_intent"] == "vague_vehicle_weak").mean() * 100)
    bike_blame_df = tkt[tkt["blames_bike_in_low_range"]].copy()
    bike_blame_df["km_mentioned"] = bike_blame_df["rider_comment"].str.extract(r"at (-?\d+) km").astype(float)
    leaked_outliers = bike_blame_df[(bike_blame_df["km_mentioned"] < 0) | (bike_blame_df["km_mentioned"] > 100)]["rider_comment"].value_counts().to_dict()

    # Check if tickets link to defective Kyron 2W packs (same window: Sep 2024 – Jun 2025)
    tkt_active = tkt[~tkt["is_test_station"]].merge(
        bat[["battery_id", "pack_type", "supplier", "is_defective_lot"]],
        on="battery_id",
        how="left",
    )
    sw_2w_win = active_swaps[
        (active_swaps["pack_type"] == "2W_2.1kWh")
        & (active_swaps["event_date"] >= "2024-09-01")
        & (active_swaps["event_date"] <= "2025-06-30")
    ]
    swaps_by_grp = sw_2w_win.groupby("is_defective_lot").size()

    tk_2w_win = tkt_active[
        (tkt_active["pack_type"] == "2W_2.1kWh")
        & (tkt_active["created_ts"] >= "2024-09-01")
        & (tkt_active["created_ts"] <= "2025-06-30")
    ]
    ct_ky = pd.crosstab(tk_2w_win["category"], tk_2w_win["is_defective_lot"])
    rate_ky = ct_ky.div(swaps_by_grp, axis=1) * 10000
    ky_rates = pd.DataFrame({
        "category": ct_ky.index,
        "tickets_normal_2w": ct_ky[False].values,
        "tickets_kyron_bad_2w": ct_ky[True].values,
        "rate_per10k_normal_2w": rate_ky[False].round(2).values,
        "rate_per10k_kyron_bad_2w": rate_ky[True].round(2).values,
        "ratio_kyron_vs_normal": (rate_ky[True] / rate_ky[False]).round(2).values,
    }).sort_values("rate_per10k_kyron_bad_2w", ascending=False)
    ky_rates.to_csv(OUT_DIR / "support_ticket_kyron_rates.csv", index=False)

    # Monthly 2W ticket volume for trend panel
    tk_2w_all = tkt_active[
        (tkt_active["pack_type"] == "2W_2.1kWh")
        & (tkt_active["year_month"] >= "2024-01")
        & (tkt_active["year_month"] <= "2025-06")
    ]
    monthly_tk = (
        tk_2w_all.groupby(["year_month", "category"], observed=True)
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )

    # -----------------------------------------------------------------------
    # FIGURE 4: Language Mix + Agent Category vs Text Intent Audit Heatmap
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(15, 5.8), gridspec_kw={"width_ratios": [1.0, 1.25]})

    ax = axes[0]
    cat_lang = pd.crosstab(tkt["category"], tkt["language"])
    cat_lang["total"] = cat_lang.sum(axis=1)
    cat_lang = cat_lang.sort_values("total", ascending=True)
    y = np.arange(len(cat_lang))
    ax.barh(y, cat_lang.get("Hinglish", 0), color=PALETTE["accent"], height=0.62, label="Hinglish")
    ax.barh(y, cat_lang.get("English", 0), left=cat_lang.get("Hinglish", 0), color=PALETTE["primary"], height=0.62, label="English")
    for i, (_, row) in enumerate(cat_lang.iterrows()):
        pct = row["total"] / len(tkt) * 100
        ax.text(row["total"] + 180, i, f"{int(row['total']):,} ({pct:.1f}%)", va="center", fontsize=8.8, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels([c.replace("_", " ").title() for c in cat_lang.index], fontsize=9.5)
    ax.set_xlim(0, 16800)
    ax.set_xlabel("Number of Support Tickets (Total = 44,000)")
    ax.set_title("A. Agent Categories by Comment Language", fontsize=12, fontweight="bold", pad=10)
    ax.legend(loc="lower right", frameon=True, facecolor="white", fontsize=8.8)
    ax.text(
        0.98, 0.36,
        f"Overall split:\n• Hinglish: {int((tkt['language']=='Hinglish').sum()):,} ({(tkt['language']=='Hinglish').mean()*100:.1f}%)\n"
        f"• English: {int((tkt['language']=='English').sum()):,} ({(tkt['language']=='English').mean()*100:.1f}%)\n"
        f"• Typos: {int(tkt['has_typo'].sum()):,} ({tkt['has_typo'].mean()*100:.1f}%)\n"
        f"  (staion / battry / rnage)",
        transform=ax.transAxes, ha="right", va="center", fontsize=8.0,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F4F7FA", edgecolor="#B0BEC5"),
    )

    # Panel B: Confusion Matrix Heatmap (Agent Category vs Text Intent)
    ax = axes[1]
    row_order = ["app_issue", "billing_dispute", "long_queue", "low_range", "no_battery_available", "other"]
    col_order = ["app_issue", "billing_dispute", "long_queue", "low_range", "no_battery_available", "vague_vehicle_weak"]
    cm = pd.crosstab(tkt["category"], tkt["comment_intent"]).reindex(index=row_order, columns=col_order, fill_value=0)
    sns.heatmap(
        cm, annot=True, fmt=",d", cmap="YlGnBu", cbar=False, linewidths=0.8,
        xticklabels=[c.replace("_", "\n") for c in col_order],
        yticklabels=[r.replace("_", " ").title() for r in row_order],
        annot_kws={"fontsize": 9.5, "fontweight": "bold"},
        ax=ax,
    )
    # Draw highlight box around "other" -> "vague_vehicle_weak"
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((5, 5), 1, 1, fill=False, edgecolor=PALETTE["red"], linewidth=3.2))
    ax.set_xlabel("Independent Text-Derived Intent (EN + Hinglish + Typo-Fixed)")
    ax.set_ylabel("Agent-Assigned Category")
    ax.set_title("B. Agent Category vs Comment Intent Audit", fontsize=12, fontweight="bold", pad=10)

    fig.suptitle(
        "Optional Task — Specific Categories Match 100%, But 9,484 (21.6%) Vague Complaints Sit in 'Other'",
        fontsize=13.5, fontweight="bold", y=1.02,
    )
    plt.tight_layout()
    fig.savefig(FIG_DIR / "04_support_tickets_comment_audit.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # -----------------------------------------------------------------------
    # FIGURE 5: Monthly Surge of 'Other' & 'Low Range' + Kyron Rate Comparison
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.2, 1.0]})

    ax = axes[0]
    m_dt = pd.to_datetime(monthly_tk["year_month"] + "-01")
    ax.plot(m_dt, monthly_tk["other"], marker="o", linewidth=2.6, color=PALETTE["red"], label="other ('scooter weak / bike problem')")
    ax.plot(m_dt, monthly_tk["low_range"], marker="s", linewidth=2.4, color=PALETTE["primary"], label="low_range (explicit range drop)")
    ax.plot(m_dt, monthly_tk["billing_dispute"], marker="^", linewidth=1.8, linestyle="--", color=PALETTE["slate"], alpha=0.8, label="billing_dispute (control)")
    ax.axvspan(pd.Timestamp("2024-09-01"), pd.Timestamp("2025-06-30"), color=PALETTE["red"], alpha=0.07, label="KY-2407/08/09 active window")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.set_ylabel("Monthly 2W Battery-Linked Tickets")
    ax.set_title("A. 'Other' & 'Low Range' Surged Together After Sep 2024", fontsize=11.8, fontweight="bold", pad=10)
    ax.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.4)

    ax = axes[1]
    kr = ky_rates.sort_values("rate_per10k_kyron_bad_2w", ascending=True).reset_index(drop=True)
    y = np.arange(len(kr))
    h = 0.37
    b1 = ax.barh(y - h/2, kr["rate_per10k_normal_2w"], height=h, color=PALETTE["primary"], label="Normal 2W Packs (Cellora/Amptek)")
    b2 = ax.barh(y + h/2, kr["rate_per10k_kyron_bad_2w"], height=h, color=PALETTE["red"], label="Defective Kyron (KY-2407/08/09)")
    for i, r in kr.iterrows():
        ax.text(r["rate_per10k_kyron_bad_2w"] + 0.5, i + h/2, f"{r['rate_per10k_kyron_bad_2w']:.1f} ({r['ratio_kyron_vs_normal']:.2f}×)",
                va="center", fontsize=8.2, fontweight="bold", color=PALETTE["red"])
        ax.text(r["rate_per10k_normal_2w"] + 0.5, i - h/2, f"{r['rate_per10k_normal_2w']:.1f}",
                va="center", fontsize=8.0, color=PALETTE["primary"])
    ax.set_yticks(y)
    ax.set_yticklabels([c.replace("_", " ").title() for c in kr["category"]], fontsize=9.2)
    ax.set_xlim(0, 41)
    ax.set_xlabel("Tickets per 10,000 Swaps (Same Window: Sep 2024 – Jun 2025)")
    ax.set_title("B. Exposure-Normalized 2W Ticket Rate", fontsize=11.8, fontweight="bold", pad=10)
    ax.legend(loc="lower right", frameon=True, facecolor="white", fontsize=8.4)

    fig.suptitle(
        "Optional Task — 'Other' Tracks 'Low Range' & Hits 30.5 Tickets / 10k Swaps on Bad Kyron Packs",
        fontsize=13.2, fontweight="bold", y=1.02,
    )
    plt.tight_layout()
    fig.savefig(FIG_DIR / "05_support_tickets_defective_kyron_link.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    print("Support ticket audit complete.")
    return {
        "total_tickets": int(len(tkt)),
        "unique_comments": int(tkt["rider_comment"].nunique()),
        "language_counts": tkt["language"].value_counts().to_dict(),
        "language_pct": (tkt["language"].value_counts(normalize=True) * 100).round(2).to_dict(),
        "typo_count": int(tkt["has_typo"].sum()),
        "typo_pct": round(float(tkt["has_typo"].mean() * 100), 2),
        "specific_categories_rows": int(len(spec_df)),
        "specific_categories_exact_match": exact_match_specific,
        "specific_categories_accuracy_pct": round(exact_match_specific / len(spec_df) * 100, 2),
        "other_count": int(len(other_df)),
        "other_pct": round(float(len(other_df) / len(tkt) * 100), 2),
        "other_all_vague_vehicle_pct": round(other_vague_pct, 2),
        "bike_blame_in_low_range_count": int(len(bike_blame_df)),
        "bike_blame_pct_of_low_range": round(float(len(bike_blame_df) / len(tkt[tkt["category"] == "low_range"]) * 100), 2),
        "bike_blame_leaked_outliers": leaked_outliers,
        "kyron_2w_same_window_rates_per_10k_swaps": ky_rates.to_dict(orient="records"),
    }


def write_markdown_summary(bat_m: dict, tkt_m: dict):
    deg = bat_m["degradation_sep24_jun25_2w"]
    r2w = bat_m["range_regression"]["2W"]
    r3w = bat_m["range_regression"]["3W"]
    md = f"""# VoltVision Part 2 — Palak's Analysis Summary

Script: [05_battery_and_tickets.py](../../src/05_battery_and_tickets.py)  
Charts: `outputs/part2/figures/`

---

## Task 1 (Core Q4): Battery Supplier, Manufacturing Lots & Range Impact

### 1. Kaunse supplier ki battery health (`SoH`) sabse zyada kharab hui?
- Overall fleet level par **Kyron** ki battery health sabse zyada kharab hui (**avg SoH loss: 35.46 pp**, avg current SoH: **63.75%**) compared to **Cellora** (18.25 pp loss, 80.93% SoH) and **Amptek** (18.19 pp loss, 81.01% SoH).
- **Important nuance (pack-type stratification):** Kyron ke sirf **3 defective lots** kharab hain! Kyron ke **9 normal 3W lots (`KY-2410` – `KY-2418`)** bilkul Cellora aur Amptek jaise perform karte hain (**12.71 pp loss**, **86.56% SoH**, **0% retired**).

| Pack Type | Supplier / Lot Cohort | Packs | Lots | Avg Current SoH | Avg SoH Loss | Retired (`end_of_life`) | Purchase Value |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `2W_2.1kWh` | **Kyron (`KY-2407/08/09`)** | **1,385** | **3** | **60.53%** | **38.67 pp** | **1,385 (100.0%)** | **₹4.43 Cr** |
| `2W_2.1kWh` | Cellora (Normal) | 3,035 | 27 | 79.97% | 19.21 pp | 0 (0.0%) | ₹9.71 Cr |
| `2W_2.1kWh` | Amptek (Normal) | 1,098 | 16 | 79.96% | 19.24 pp | 0 (0.0%) | ₹3.51 Cr |
| `3W_4.8kWh` | **Kyron (`KY-2407/08/09`)** | **76** | **3** | **69.22%** | **29.99 pp** | **53 (69.7%)** | **₹0.52 Cr** |
| `3W_4.8kWh` | Kyron (Normal `KY-2410–18`) | 177 | 9 | 86.56% | 12.71 pp | 0 (0.0%) | ₹1.20 Cr |
| `3W_4.8kWh` | Cellora (Normal) | 520 | 27 | 86.52% | 12.67 pp | 0 (0.0%) | ₹3.53 Cr |
| `3W_4.8kWh` | Amptek (Normal) | 209 | 16 | 86.51% | 12.69 pp | 0 (0.0%) | ₹1.42 Cr |

### 2. Kaunse manufacturing lot me problem hai?
- Exactly **3 manufacturing lots** are defective: **`KY-2407`**, **`KY-2408`**, **`KY-2409`** (1,461 total packs: 1,385 2W + 76 3W).
- **100% of all fleet retirements** (`1,438 / 1,438` packs) come from these 3 lots (**0 retirements** across all other 52 lots).
- Financial exposure: **₹{bat_m['defective_lot_cost_cr']:.2f} Cr** total purchase cost (**₹{bat_m['defective_lot_retired_cost_cr']:.2f} Cr** already retired `end_of_life`).
- Same degradation across all 3 BMS firmware versions (`BMS-4.0`, `BMS-4.1`, `BMS-4.2`: ~38.2 pp loss each) → **cell/manufacturing-lot defect, NOT a BMS firmware bug**.
- On live swaps (`Sep 2024 – Jun 2025`, 2W), `KY-2407/08/09` dropped from **{deg['kyron_sep24_soh']:.1f}% → {deg['kyron_jun25_soh']:.1f}%** (−{deg['kyron_bad_pp']:.1f} pp in 9 months — **{deg['speed_multiplier_vs_normal']:.2f}× faster** than Cellora/Amptek at ~{deg['cellora_pp']:.1f} pp).

### 3. Battery health kam hone se range (`km_clean`) pe kya asar padta hai?
- Strong positive relationship with returning pack SoH (`soh_in_pct_clean`):
  - **2W (`{r2w['n_swaps']:,}` swaps):** Pearson **`r = {r2w['pearson_r_soh_in']:.3f}`**, OLS slope = **−{r2w['km_lost_per_10pp_soh']:.1f} km per 10 pp drop in SoH**.
    - `95–100%` SoH → **67.3 km** avg range vs `50–60%` SoH → **34.9 km** avg range (**−48.2%**!).
    - Bad Kyron 2W swaps average **48.6 km** vs **60.9 km** for Cellora/Amptek (**37.6%** deliver `< 45 km` vs **3.9%** normal — **9.5× higher**).
  - **3W (`{r3w['n_swaps']:,}` swaps):** Pearson **`r = {r3w['pearson_r_soh_in']:.3f}`**, OLS slope = **−{r3w['km_lost_per_10pp_soh']:.1f} km per 10 pp drop in SoH**.

---

## Task 2 (Optional): Support Tickets (`rider_comment` EN + Hinglish vs `category`)

- Audited all **{tkt_m['total_tickets']:,}** tickets (**{tkt_m['unique_comments']}** unique comment strings).
- Language mix: **Hinglish {tkt_m['language_pct'].get('Hinglish', 0):.1f}%** (`{tkt_m['language_counts'].get('Hinglish', 0):,}`), **English {tkt_m['language_pct'].get('English', 0):.1f}%** (`{tkt_m['language_counts'].get('English', 0):,}`), with **{tkt_m['typo_count']:,} typos ({tkt_m['typo_pct']:.1f}%)** (`staion`, `battry`, `rnage`).
- **Kya agents ne galat category daali hai?**
  - **5 specific categories (`app_issue`, `billing_dispute`, `long_queue`, `low_range`, `no_battery_available`):** **100.0% match** (`{tkt_m['specific_categories_exact_match']:,} / {tkt_m['specific_categories_rows']:,}`) — no cross-category mislabeling between these five.
  - **ASLI PROBLEM — `other` bucket (`{tkt_m['other_count']:,}` tickets = `{tkt_m['other_pct']:.1f}%` of all tickets!):** 100% of `other` tickets are vague vehicle/battery-performance complaints:
    - `general issue with the vehicle performance` (3,274)
    - `bike problem lag raha hai overall` (3,153)
    - `scooter weak lag raha hai aajkal` (3,057)
  - **`low_range` rider misattribution:** `{tkt_m['bike_blame_in_low_range_count']:,}` tickets (`{tkt_m['bike_blame_pct_of_low_range']:.1f}%` of `low_range`) read `"scooter dying at XX km, bike problem?"` — riders blame the bike instead of a degraded battery (and even contain 2 leaked raw sensor outliers: `-10 km` and `105 km`).
  - **Kyron link (same window: Sep 2024 – Jun 2025, 2W):** `other` tickets surged alongside `low_range` after Sep 2024. On defective Kyron packs, `other` reaches **30.49 tickets / 10k swaps** vs **22.53** on normal 2W packs (**1.35×**), right alongside `low_range` (**21.89 vs 15.87**, **1.38×**). *(Note: `app_issue`, `long_queue`, and `no_battery_available` are also ~1.26–1.36× higher on Kyron bad lots in this pooled window, reflecting later-period ramp; exact causal attribution should control for month/city.)*

### Recommendation
1. **Warranty claim & quarantine:** File supplier warranty recovery with **Kyron specifically for `KY-2407`, `KY-2408`, `KY-2409`** (₹4.95 Cr exposure) while retaining Kyron's healthy 3W supply line (`KY-2410–18`).
2. **Pre-emptive retirement / BMS floor:** Quarantine 2W packs below **70% SoH** (where average range drops below ~41 km and delivery riders complain heavily).
3. **Support ticket taxonomy:** Add a `"suspected_battery_health"` tag / auto-flag vague `"scooter weak / bike problem"` comments linked to low-SoH `battery_id`s instead of burying 21.6% of all tickets in `other`.

---

## Generated Figures
1. `outputs/part2/figures/01_battery_supplier_and_lot_soh.png`
2. `outputs/part2/figures/02_soh_degradation_over_time.png`
3. `outputs/part2/figures/03_soh_vs_range_impact.png`
4. `outputs/part2/figures/04_support_tickets_comment_audit.png`
5. `outputs/part2/figures/05_support_tickets_defective_kyron_link.png`
"""
    (OUT_DIR / "PALAK_PART2_SUMMARY.md").write_text(md, encoding="utf-8")


def main():
    bat_metrics, bat, active_swaps = run_battery_analysis()
    tkt_metrics = run_ticket_audit(bat, active_swaps)

    all_metrics = {"task1_core_q4_batteries": bat_metrics, "task2_optional_tickets": tkt_metrics}
    (OUT_DIR / "part2_palak_metrics.json").write_text(json.dumps(all_metrics, indent=2), encoding="utf-8")
    write_markdown_summary(bat_metrics, tkt_metrics)

    print("\n=== ALL DONE ===")
    print(f"Summary saved to: {OUT_DIR / 'PALAK_PART2_SUMMARY.md'}")
    print(f"Metrics saved to: {OUT_DIR / 'part2_palak_metrics.json'}")
    print(f"Figures saved to: {FIG_DIR}")


if __name__ == "__main__":
    main()
