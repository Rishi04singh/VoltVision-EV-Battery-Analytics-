# VoltVision Hackathon — Part 2 Summary (Core Questions 2–6)

Combines **Rishi's Core Q2, Q3, Q5, Q6** analyses with **Palak's Core Q4 & Support Ticket Audit** ([PALAK_PART2_SUMMARY.md](file:///e:/gradient_learning_project_Future-GEN/outputs/part2/PALAK_PART2_SUMMARY.md)).

---

## Core Q2 — Service Failures & Customer Experience
- **Highly concentrated (Pareto):** Across 150 active stations, the **top 10% (15 stations) generate 24.14%** of all failures, and the **top 20% (30 stations) generate 41.82%**.
- **Worst 12 stations = 100% Gen1 in Delhi NCR & Jaipur:** Every single one of the top 12 highest-failure stations (`8.6%–9.1%` fail rate) runs **Gen1** chargers in **Delhi NCR** or **Jaipur**.
- **Heat-alert thermal collapse:** On heat-alert days, failure rate jumps **2.7×** — from **5.51%** (`3.16%` stockout, `1.62%` abandon) to **14.93%** (`9.59%` stockout, `4.61%` abandon). Daily max temps `>38°C` push failure rates from **4.4% → 14.5%–15.0%**.
- **Vehicle class gap:** **3W** riders face roughly **2×+ higher failure rates than 2W** across every season (peaking at **~12.6% in Summer**).
- **Peak hour:** Failure rate peaks at **21:00 IST (`6.65%`)**, driven by evening stockouts.

## Core Q3 — Station & Geographic Patterns
- **Thermal charging bottleneck (`station_hourly_status`):** When internal cabinet temperature exceeds **45°C**, average charge duration spikes from **~70–74 min → 117.9 min (+60% slower turnaround)**, starving stockouts during peak heat.
- **Charger generation gap:**
  - **Gen1 (51 stations):** **7.23%** fail rate, **91.8 min** avg charge turnaround
  - **Gen2 (62 stations):** **4.85%** fail rate, **64.3 min** avg charge turnaround
  - **Gen3 (37 stations):** **4.84%** fail rate, **42.2 min** avg charge turnaround (**2.2× faster than Gen1**)
- **Expansion waves:** Newer stations (`Wave1_2024H2`: **4.88% fail**, `Wave2_2025H1`: **4.99% fail**) carry far less demand (`16,698` / `8,166` attempts/station) than overloaded `Launch` stations (**6.24% fail**, `34,090` attempts/station).
- **Location profile:** `market` (**6.2%**), `commercial_hub` (**6.2%**), and `transit_hub` (**6.0%**) see the highest failures vs. `highway_fuel_pump` (**5.1%**) and `tech_park` (**5.2%**).

## Core Q4 — Battery & Equipment Performance *(Palak's PR #1)*
- **3 defective Kyron lots (`KY-2407`, `KY-2408`, `KY-2409`):** `1,461` packs (`1,385` 2W + `76` 3W) account for **100% of all fleet retirements (`1,438 / 1,438`)** and **₹4.95 Cr** purchase value — degrading **3.19× faster** than Cellora/Amptek. Kyron's healthy 3W lots (`KY-2410–18`) perform normally (`0%` retired).
- **Range impact:** 2W range drops **−9.5 km per 10 pp SoH loss** (`r = 0.707`). Bad Kyron swaps deliver **< 45 km 9.5× more often** (`37.6%` vs `3.9%`).
- **Support tickets:** `other` (`9,484` = `21.6%` of tickets) is 100% vague `"scooter weak / bike problem"` complaints surging alongside `low_range` on defective Kyron packs.

## Core Q5 — Pricing & Fleet Partner Economics
- **Peak/Off-Peak Pilot (`Bengaluru` & `Pune`, Oct 1, 2024 – Jun 30, 2025; peak hrs 12–13, 19–22):**
  - **DiD peak-hour demand shift:** **−3.09 pp** (genuinely shifts swaps off-peak!)
  - **DiD true contribution margin lift:** **+₹8.43 / swap**
- **True Contribution Margin (after grid energy, cohort battery wear & allocated station rent/maintenance):**
  - **FP-03 ZipDrop is VoltRelay's ONLY loss-making partner!** Despite being **#2 in fleet revenue (`₹2.86 Cr`)**, its **Nov 1, 2024 amendment (12% → 28% discount, no peak surcharge)** flipped unit margin from **+₹1.91/swap (`+₹0.04 Cr`) → −₹5.57/swap (`−₹0.19 Cr` net loss)**!
  - Overall 18-month ZipDrop true margin: **−₹0.15 Cr (`−₹2.67/swap`)**.
  - Top value segments: **Independent Riders** (`₹8.31 Cr` rev, **`+₹1.68 Cr`** margin, `+₹13.81/swap`), **FeastFly** (`₹3.20 Cr` rev, **`+₹0.40 Cr`** margin, `+₹7.74/swap`), **QuickCart** (`₹0.79 Cr` rev, **`+₹0.11 Cr`** margin, `+₹8.24/swap`).

## Core Q6 — Root Cause Analysis of New-Rider Retention
- Across **11,794 mature riders** (≥90d observable, ≥1 early attempt), overall 90-day retention is **76.78%**.
- **Primary driver — early repeated service failures (Days 0–14 threshold effect):**
  - **0 failures:** `86.9%` (30d) / `77.2%` (90d)
  - **1 failure:** `87.7%` (30d) / `78.1%` (90d) *(riders forgive 1 hiccup)*
  - **2+ failures:** drops sharply to **`80.6%` (2) / `78.6%` (3) / `75.4%` (4+)** at 30 days, and **`73.1%` overall at 90 days (`−4.5 pp` vs <2 failures)**!
- **Queue abandonment (`−2.8 pp` at 90d)** and **stockouts (`−1.5 pp` at 90d)** compound early churn.
- **Secondary / segment factor — 3W riders:** **72.92%** 90-day retention (**9.84% early failure rate**) vs. **2W at 77.43%** (**4.79%** early failure rate).
- **Plan type:** `prepaid_pack` (`78.73%`) and `pay_as_you_go` (`78.32%`) retain better than `partner_billed` (`75.73%`).

## Generated Figures (Part 2)
- `01`–`05`: Palak's Core Q4 & Support Ticket Audit
- `06_q2_failures_hour_season_vehicle.png`
- `07_q2_station_failure_concentration.png`
- `08_q3_charger_gen_and_waves.png`
- `09_q3_temp_turnaround_and_host.png`
- `10_q5_pricing_pilot_did.png`
- `11_q5_fleet_partner_margins.png`
- `12_q6_retention_cohorts_and_drivers.png`
- `13_q6_early_failure_dose_response.png`
