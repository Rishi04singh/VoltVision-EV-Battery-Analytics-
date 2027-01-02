"""Generates notebooks/02_part2_core_questions.ipynb using nbformat."""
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
        "# VoltVision — Part 2: Core Questions 2–6 Deep-Dive\n\n"
        "Builds directly on Part 1 (`data_clean/*.parquet`) and integrates **Palak's Core Q4 & Support Ticket Audit** (`outputs/part2/PALAK_PART2_SUMMARY.md`).\n\n"
        "- **Core Q2:** Service Failures & Customer Experience\n"
        "- **Core Q3:** Station & Geographic Patterns\n"
        "- **Core Q4:** Battery & Equipment Performance *(Palak's PR #1)*\n"
        "- **Core Q5:** Pricing Pilot & Fleet Partner True Economics\n"
        "- **Core Q6:** Root-Cause Analysis of New-Rider Retention"
    ),
    nbf.v4.new_code_cell(
        "from pathlib import Path\n"
        "import json\n"
        "import pandas as pd\n"
        "from IPython.display import Image, display\n\n"
        "ROOT = Path('..').resolve() if Path('../outputs').exists() else Path('.').resolve()\n"
        "OUT = ROOT / 'outputs' / 'part2'\n"
        "FIG = OUT / 'figures'\n"
        "print('Loaded Part 2 outputs from:', OUT)"
    ),
    nbf.v4.new_markdown_cell("## Core Q2 & Q3 — Service Failures, Equipment & Thermal Bottleneck"),
    nbf.v4.new_code_cell(
        "display(pd.read_csv(OUT / 'q3_by_charger_generation.csv'))\n"
        "display(pd.read_csv(OUT / 'q3_cabinet_temp_vs_charge_time.csv'))\n"
        "for fn in ['06_q2_failures_hour_season_vehicle.png', '07_q2_station_failure_concentration.png', '08_q3_charger_gen_and_waves.png', '09_q3_temp_turnaround_and_host.png']:\n"
        "    display(Image(filename=str(FIG / fn)))"
    ),
    nbf.v4.new_markdown_cell("## Core Q4 — Battery Supplier & Support Tickets *(Palak's PR #1)*"),
    nbf.v4.new_code_cell(
        "display(pd.read_csv(OUT / 'battery_supplier_summary.csv'))\n"
        "for fn in ['01_battery_supplier_and_lot_soh.png', '03_soh_vs_range_impact.png', '05_support_tickets_defective_kyron_link.png']:\n"
        "    display(Image(filename=str(FIG / fn)))"
    ),
    nbf.v4.new_markdown_cell("## Core Q5 — Peak/Off-Peak Pilot DiD & Fleet Partner Economics"),
    nbf.v4.new_code_cell(
        "display(pd.read_csv(OUT / 'q5_zipdrop_amendment_impact.csv'))\n"
        "display(pd.read_csv(OUT / 'q5_fleet_partner_economics.csv')[['partner_name', 'partner_segment', 'completed_swaps', 'rev_cr', 'avg_net_rev', 'avg_true_cm', 'total_cm_cr']])\n"
        "for fn in ['10_q5_pricing_pilot_did.png', '11_q5_fleet_partner_margins.png']:\n"
        "    display(Image(filename=str(FIG / fn)))"
    ),
    nbf.v4.new_markdown_cell("## Core Q6 — New-Rider Retention Cohorts & Churn Drivers"),
    nbf.v4.new_code_cell(
        "display(pd.read_csv(OUT / 'q6_early_failure_dose_response.csv'))\n"
        "display(pd.read_csv(OUT / 'q6_retention_driver_deltas.csv'))\n"
        "for fn in ['12_q6_retention_cohorts_and_drivers.png', '13_q6_early_failure_dose_response.png']:\n"
        "    display(Image(filename=str(FIG / fn)))"
    ),
]

nb.cells = cells
out_path = NB_DIR / "02_part2_core_questions.ipynb"
with open(out_path, "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print(f"Wrote notebook: {out_path}")
