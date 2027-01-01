# VoltVision Part 2 — Palak's Analysis Summary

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
- Financial exposure: **₹4.95 Cr** total purchase cost (**₹4.79 Cr** already retired `end_of_life`).
- Same degradation across all 3 BMS firmware versions (`BMS-4.0`, `BMS-4.1`, `BMS-4.2`: ~38.2 pp loss each) → **cell/manufacturing-lot defect, NOT a BMS firmware bug**.
- On live swaps (`Sep 2024 – Jun 2025`, 2W), `KY-2407/08/09` dropped from **98.3% → 63.2%** (−35.1 pp in 9 months — **3.19× faster** than Cellora/Amptek at ~11.0 pp).

### 3. Battery health kam hone se range (`km_clean`) pe kya asar padta hai?
- Strong positive relationship with returning pack SoH (`soh_in_pct_clean`):
  - **2W (`3,200,528` swaps):** Pearson **`r = 0.707`**, OLS slope = **−9.5 km per 10 pp drop in SoH**.
    - `95–100%` SoH → **67.3 km** avg range vs `50–60%` SoH → **34.9 km** avg range (**−48.2%**!).
    - Bad Kyron 2W swaps average **48.6 km** vs **60.9 km** for Cellora/Amptek (**37.6%** deliver `< 45 km` vs **3.9%** normal — **9.5× higher**).
  - **3W (`370,746` swaps):** Pearson **`r = 0.506`**, OLS slope = **−12.1 km per 10 pp drop in SoH**.

---

## Task 2 (Optional): Support Tickets (`rider_comment` EN + Hinglish vs `category`)

- Audited all **44,000** tickets (**89** unique comment strings).
- Language mix: **Hinglish 56.4%** (`24,817`), **English 43.6%** (`19,183`), with **4,512 typos (10.2%)** (`staion`, `battry`, `rnage`).
- **Kya agents ne galat category daali hai?**
  - **5 specific categories (`app_issue`, `billing_dispute`, `long_queue`, `low_range`, `no_battery_available`):** **100.0% match** (`34,516 / 34,516`) — no cross-category mislabeling between these five.
  - **ASLI PROBLEM — `other` bucket (`9,484` tickets = `21.6%` of all tickets!):** 100% of `other` tickets are vague vehicle/battery-performance complaints:
    - `general issue with the vehicle performance` (3,274)
    - `bike problem lag raha hai overall` (3,153)
    - `scooter weak lag raha hai aajkal` (3,057)
  - **`low_range` rider misattribution:** `1,365` tickets (`20.6%` of `low_range`) read `"scooter dying at XX km, bike problem?"` — riders blame the bike instead of a degraded battery (and even contain 2 leaked raw sensor outliers: `-10 km` and `105 km`).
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
