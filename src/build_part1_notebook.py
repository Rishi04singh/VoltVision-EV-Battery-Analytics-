"""Generates notebooks/01_data_audit_cleaning_and_eda.ipynb using nbformat."""
from pathlib import Path
import nbformat as nbf

NB_DIR = Path(__file__).resolve().parent.parent / "notebooks"
NB_DIR.mkdir(parents=True, exist_ok=True)

nb = nbf.v4.new_notebook()
nb.metadata = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.9"},
}

cells = [
    nbf.v4.new_markdown_cell(
        "# VoltRelay Energy — Hackathon Part 1: Data Audit, Cleaning & Network Overview\n\n"
        "**Scope (Part 1 of 3):**\n"
        "1. Audit all 8 dataset tables (shapes, missingness, keys, date ranges).\n"
        "2. Verify and fix all 9 documented data quality issues transparently.\n"
        "3. Load the clean Parquet tables produced by `src/02_clean_and_prepare.py`.\n"
        "4. Answer **Core Question 1**: *Network Performance Over Time* (completed swaps, revenue, failure rates, and estimated contribution margin per swap).\n\n"
        "> **Colab tip:** If running in Google Colab, first run `src/02_clean_and_prepare.py` (or upload the `data_clean/` folder to Drive)."
    ),
    nbf.v4.new_code_cell(
        "from pathlib import Path\n"
        "import json\n"
        "import pandas as pd\n"
        "import numpy as np\n"
        "import matplotlib.pyplot as plt\n"
        "import matplotlib.ticker as mtick\n"
        "import seaborn as sns\n\n"
        "sns.set_theme(style='whitegrid', context='notebook', font_scale=1.05)\n"
        "ROOT = Path('..').resolve() if Path('../data_clean').exists() else Path('.').resolve()\n"
        "CLEAN_DIR = ROOT / 'data_clean'\n"
        "OUT_DIR = ROOT / 'outputs' / 'part1'\n"
        "print('Project root:', ROOT)"
    ),
    nbf.v4.new_markdown_cell("## 1. Data Quality Cleaning Audit Log"),
    nbf.v4.new_code_cell(
        "with open(OUT_DIR / 'cleaning_report.json') as f:\n"
        "    cleaning_report = json.load(f)\n\n"
        "print(f\"Raw swap_events:   {cleaning_report['swap_events_raw_rows']:,}\")\n"
        "print(f\"Active clean rows: {cleaning_report['swap_events_clean_rows_excl_test_and_dups']:,}\")\n"
        "pd.DataFrame(cleaning_report['steps'])"
    ),
    nbf.v4.new_markdown_cell(
        "## 2. Verify Firmware `v3.2.0` Timezone Correction (+5h30m IST)\n"
        "Between **March 10, 2025** and **April 14, 2025**, 60 stations running firmware `v3.2.0` logged `event_ts` ~5h30m early (139,490 rows). "
        "Below we verify that adding `+5h30m` aligns the hourly swap profile directly with unaffected stations."
    ),
    nbf.v4.new_code_cell(
        "tz_check = pd.read_csv(OUT_DIR / 'firmware_tz_verification.csv', index_col=0)\n"
        "fig, ax = plt.subplots(figsize=(10, 5))\n"
        "h = tz_check.index\n"
        "ax.plot(h, tz_check['hour_v320_raw'] / tz_check['hour_v320_raw'].sum() * 100, 'o--', color='#C1121F', label='v3.2.0 RAW (-5h30m)')\n"
        "ax.plot(h, tz_check['hour_v320_fixed'] / tz_check['hour_v320_fixed'].sum() * 100, 's-', color='#2A9D8F', label='v3.2.0 CORRECTED (+5h30m IST)')\n"
        "ax.plot(h, tz_check['hour_other_fw'] / tz_check['hour_other_fw'].sum() * 100, '^:', color='#1B4965', label='Other firmware (control)')\n"
        "ax.set_title('Firmware v3.2.0 Timezone Bug Fix Verification (Mar 10 – Apr 14, 2025)', fontweight='bold')\n"
        "ax.set_xlabel('Hour of Day (0–23)')\n"
        "ax.set_ylabel('Share of Daily Attempts (%)')\n"
        "ax.set_xticks(range(0, 24, 2))\n"
        "ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))\n"
        "ax.legend()\n"
        "plt.tight_layout()\n"
        "plt.show()"
    ),
    nbf.v4.new_markdown_cell(
        "## 3. Core Question 1: Network Performance Over Time\n"
        "Load the precomputed monthly KPI table (excluding `STN-TST*` test stations and `offline_batch` near-duplicates) and inspect the divergence between volume/revenue growth and service failures."
    ),
    nbf.v4.new_code_cell(
        "monthly = pd.read_csv(OUT_DIR / 'monthly_network_kpis.csv')\n"
        "monthly[['year_month', 'active_stations', 'completed_swaps', 'revenue_cr', 'failure_rate_pct', 'stockout_rate_pct', 'abandon_rate_pct', 'avg_contribution_margin_inr']]"
    ),
    nbf.v4.new_code_cell(
        "x = np.arange(len(monthly))\n"
        "short_labels = [l[2:] for l in monthly['year_month']]\n"
        "fig, axes = plt.subplots(2, 2, figsize=(14, 9), sharex=True)\n"
        "fig.suptitle('VoltRelay Network Performance Over Time (Jan 2024 – Jun 2025)', fontsize=15, fontweight='bold')\n\n"
        "axes[0, 0].bar(x, monthly['completed_swaps'] / 1000, color='#1B4965', alpha=0.88)\n"
        "axes[0, 0].set_title('Completed Swaps (Thousands)', fontweight='bold')\n"
        "axes[0, 1].plot(x, monthly['revenue_cr'], 'o-', color='#2A9D8F', linewidth=2.5)\n"
        "axes[0, 1].set_title('Monthly Gross Revenue (INR Crore)', fontweight='bold')\n"
        "axes[1, 0].plot(x, monthly['failure_rate_pct'], 'o-', color='#C1121F', label='Total Non-Completed')\n"
        "axes[1, 0].plot(x, monthly['stockout_rate_pct'], 's--', color='#E07A5F', label='No Charged Battery')\n"
        "axes[1, 0].plot(x, monthly['abandon_rate_pct'], '^:', color='#E9C46A', label='Abandoned Queue')\n"
        "axes[1, 0].set_title('Service Failure & Abandonment Rate (%)', fontweight='bold')\n"
        "axes[1, 0].legend(fontsize=9)\n"
        "axes[1, 1].plot(x, monthly['avg_contribution_margin_inr'], 'o-', color='#E07A5F', linewidth=2.5)\n"
        "axes[1, 1].set_title('Est. Contribution Margin per Swap (INR)', fontweight='bold')\n\n"
        "for ax in axes[1, :]:\n"
        "    ax.set_xticks(x)\n"
        "    ax.set_xticklabels(short_labels, rotation=45, ha='right')\n"
        "plt.tight_layout(rect=[0, 0, 1, 0.95])\n"
        "plt.show()"
    ),
    nbf.v4.new_markdown_cell("## 4. City Summary & Next Steps for Part 2"),
    nbf.v4.new_code_cell(
        "city_kpi = pd.read_csv(OUT_DIR / 'city_summary_kpis.csv')\n"
        "city_kpi"
    ),
    nbf.v4.new_markdown_cell(
        "### Key Part 1 Findings\n"
        "- **Volume & revenue nearly tripled:** Completed swaps grew **+192.9%** (`103,488` → `303,088`/month) and revenue grew **+217.6%** (`₹0.62 Cr` → `₹1.97 Cr`/month) as active stations expanded from `90` to `149`.\n"
        "- **Severe seasonal service failures:** Total non-completed swap rate spiked to **12.39% in May 2024** and **9.97% in May 2025** (vs. ~4.3% in cool months), driven primarily by `failed_no_charged_battery` and `abandoned_queue`.\n"
        "- **Hot-city concentration:** Jaipur (**7.8%**), Delhi NCR (**7.4%**), and Hyderabad (**6.7%**) suffer much higher failure rates than Mumbai (**4.4%**), Bengaluru (**4.6%**), and Pune (**5.0%**).\n"
        "- **Early unit-economics clue:** The initial direct-cost proxy rises after the **July 2024** base price increase (`₹59.81` → `₹65.05`/swap), then dips in **November 2024** (`₹66.26` → `₹64.61`/swap) — the exact month **FP-03 ZipDrop's** discount was renegotiated from **12% → 28%**. Part 2 will add fixed station rent/maintenance and true battery cohort wear costs.\n\n"
        "### Ready for Part 2\n"
        "All 8 cleaned Parquet files are saved in `data_clean/` for instant loading in Core Questions 2–6."
    ),
]

nb.cells = cells
out_path = NB_DIR / "01_data_audit_cleaning_and_eda.ipynb"
with open(out_path, "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print(f"Wrote notebook: {out_path}")
