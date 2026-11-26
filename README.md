# CampusFest 2025 (Bengaluru) — Growth Strategy & AI Growth Center

**Author:** M. Suneha Raj  
**Roll Number:** `22EE38021`  
**Program:** Dual Degree, Electrical Engineering (Signal Processing & Machine Learning), IIT Kharagpur  
**Track Selected:** Challenge A — Attendee Growth (Tier 1 City: **Bengaluru**)  

---

## 1. Repository & Deliverables Map

| Deliverable | Path | Purpose |
| :--- | :--- | :--- |
| **Part 1: 3-Slide Growth Strategy PDF** | [`deliverables/CampusFest_Bengaluru_Growth_Strategy_Suneha_Raj.pdf`](deliverables/CampusFest_Bengaluru_Growth_Strategy_Suneha_Raj.pdf) | Exactly 3 slides covering Targets & Funnel Math, 5 Ranked Bets & Tradeoffs, and Experimentation Thresholds + Copilot Loop. |
| **Part 2: Working Growth Center (FastAPI + SQLite + AI Copilot)** | [`backend/main.py`](backend/main.py), [`frontend/`](frontend/) | Live analytics dashboard, point-in-time snapshot scrubber, ML propensity scoring, counterfactual simulator, persistent campaign/task CRUD, and embedded AI Copilot. |
| **Reproducible EDA & ML Pipeline** | [`analysis/run_eda_and_ml.py`](analysis/run_eda_and_ml.py) | Deterministic audit, data hygiene checks, and leakage-free Logistic Regression / HistGradientBoosting propensity evaluation ([`analysis/verified_metrics.json`](analysis/verified_metrics.json)). |
| **Source Datasets (Untouched Baseline)** | [`data/Attendee Dataset.xlsx`](data/Attendee%20Dataset.xlsx), [`data/Sponsor Dataset.xlsx`](data/Sponsor%20Dataset.xlsx) | Original workbooks preserved intact; automatically ingested into SQLite on boot and restorable anytime via **Reset to Original Data**. |
| **Automated Test Suite** | [`tests/test_growth_center.py`](tests/test_growth_center.py) | Verifies deduplication, zero-leakage snapshots, persistent DB mutations, and AI Copilot schema-boundary/follow-up/action workflows. |

---

## 2. How to Use the Provided Datasets (`Attendee Dataset.xlsx` & `Sponsor Dataset.xlsx`)

Both Excel workbooks live inside `data/` and are **parsed directly on startup** by [`backend/db.py`](backend/db.py) into `data/growth_center.db` (SQLite). You do **not** need manual CSV exports—and the original workbooks are never overwritten, keeping the ground truth intact for evaluation and chatbot testing.

### Critical Data Hygiene & Schema Rules Implemented
Following each workbook's `Read me` and `Field guide` sheets strictly:
1. **Import-Retry Deduplication:** Deduplicates by stable primary keys (`activity_id`, `history_id`, `event_id`, `interaction_id`). Removed **2** duplicate rows in `Daily Marketing`, **4** in `Registration History`, and **20** in `Check-ins`.
2. **Population Filtering (`external` Only):** Excludes **60** non-external identities (`40 internal`, `10 staff`, `10 test`) from external targets (`3,625` external identified out of `3,685` total people).
3. **Strict Attendance Verification:** Counts a visitor only when `result == 'admitted' AND verification == 'verified' AND person_type == 'external'` (`2,050` unique verified visitors). Exposes **50 `denied`** check-ins (Apr 12 10:05 scanner glitch on `C01`, all later admitted) and **30 `pending/unverified`** check-ins (Apr 13 16:20 scanner timeout on `C01`, all confirmed registrants never re-scanned).
4. **Net Spend Ledger & Vendor Credits:** Sums `marketing_spend_inr` net of **4** negative vendor credit entries totaling `-INR 6,500` (including post-event credits on Apr 16 `-2,000` on `C03` and Apr 18 `-500` on `C05`), yielding exact net spend of **INR 2,74,000** vs the **INR 3,00,000** revised cap.
5. **Point-in-Time Snapshot Discipline (`Asia/Kolkata`):** When selecting an earlier `as_of_date` (e.g., `2025-03-15` in the dashboard scrubber), `backend/analytics.py` takes only records `<= cutoff 23:59:59+05:30` and computes the latest eligible state version per `registration_id` (`2,393` identified, `1,562` registered, `0` visitors as of Mar 15)—guaranteeing **zero future-outcome leakage**.
6. **Cross-Dataset Sponsor Activations:** Reads `Sponsor activations` from `Sponsor Dataset.xlsx` (`Beardo` → `C03` on Mar 10, `Maple Devices` → `C07` on Mar 02, `Mosaic Mobility` → `C04` on Apr 03) as observational context while explicitly warning against causal claims.

---

## 3. Research, Assumptions & Detailed Calculations

### Tier 1 City Justification: Bengaluru
- **Addressable Student Market:** ~3.5 Lakh UG/PG students across 120+ campuses (`35` core fest colleges ≈ **~65K Tier-1 club/peer SAM** + **~25K Tier-2 organic/community SAM**).
- **Behavioral Insight Grounded in Data:** Bengaluru weekend commute friction strongly penalizes solo cold acquisition (`C02 Paid Social` has `58.6%` Confirmed→Visitor show-up) while rewarding peer/club cohorts (`C04 College Partnerships` hits **`91.7%`**, Standardized Odds Ratio **`2.44x`** in Logistic Regression).

### Historical Baseline vs. Base Case vs. Stretch Target

| Metric / Stage | Historical 2025 (Actual) | Revised Plan Goal | Realistic Base Case | Ambitious Stretch Target |
| :--- | :---: | :---: | :---: | :---: |
| **Marketing Spend / Cap** | INR 2,74,000 (INR 26k unspent) | INR 3,00,000 | INR 3,00,000 | INR 3,00,000 |
| **Identified External (`camp + walk-in`)** | 3,625 (`3,500 + 125`) | 3,600 | 4,150 (`3,990 + 160`) | 4,850 (`4,615 + 235`) |
| **Completed External Registrations** | 2,800 (`80.0%`) | 3,200 (`-400 gap`) | 3,520 (`84.8%`) | 4,180 (`86.2%`) |
| **Confirmed Registrations** | 2,500 (`183 canc / 88 wait / 29 intr`) | — | 3,220 (`91.5%`) | 3,900 (`93.3%`) |
| **Unique Verified Visitors** | **2,050** (`D1: 1,430 / D2: 1,345 / Both: 725`) | **2,200** (`-150 gap`) | **2,780** (`+35.6%`) | **3,350** (`+63.4%`) |
| **Peak-Day Venue Load (`2,500/day` cap)** | 1,430 (`57.2%`) | — | ~1,940 (`77.6%`) | ~2,337 (`93.5%`, safe buffer) |
| **Blended Cost per Visitor (CPV)** | **INR 133.66** | — | **INR 107.91** | **INR 89.55** (`-33.0%`) |

### Key Analytical & ML Findings
- **Channel ROI Misallocation:** `C02 Paid Social` (INR 93,000; `340` vis; CPV **INR 273.53**; `117` opt-outs) and `C03 Creator Partners` (INR 59,000; `175` vis; CPV **INR 337.14**) consumed **55.5% of spend** (INR 1,52,000) for only **26.8% of campaign visitors** (`515 / 1,925`). Meanwhile `C05` (INR 69.09), `C06` (INR 71.79), `C04` (INR 80.52), `C07` (INR 96.97), and `C01` (INR 107.69) delivered **73.2% of campaign visitors** (`1,410`) on 44.5% of spend.
- **Counterfactual Elasticity Model:** Scaling channel budgets uses power-law diminishing returns $V(B) = V_0 \cdot (B / B_0)^{0.85}$ above baseline spend, constrained by Bengaluru's 2-day sustainable unique capacity ($\lfloor 2500 / 0.6976 \rfloor = 3,583$ unique visitors based on the `1,430 / 2,050` historical peak-day share).
- **Leakage-Free ML Propensity Models (`scikit-learn`):**
  - *Registration Propensity* (strictly pre-reg features, `n=3,500`): Logistic Regression **Chronological Test AUC = 0.829** (`5-Fold OOF AUC = 0.843`); HistGradientBoosting `5-Fold AUC = 0.851`.
  - *Confirmed Show-Up Propensity* (`n=2,500`): Logistic Regression **Chronological Test AUC = 0.6904** (`5-Fold OOF AUC = 0.6883`, 95% CI `[0.665, 0.714]`, Brier `0.1407`), outperforming HistGradientBoosting (`0.6517` ChronTest) in temporal stability.
  - *Early-Bird Decay & Intent Signals:* Confirmed registrants acquired `46+ days` early (`n=890`) show up at **72.9%** vs **81.0%** for `0–7d` (`-8.1 pp` decay). Downloading the brochure boosts `C03` show-up by **+9.3 pp** (`66.3%` vs `57.0%`).

---

## 4. Prioritization Framework (Weighted ICE)

$$\text{Weighted ICE} = 0.40 \times \text{Impact} + 0.35 \times \text{Confidence} + 0.25 \times \text{Ease}$$

| Rank | Strategy | Bet Decision | I | C | E | Score | Budget (INR) | Est. Visitors |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **S1:** Squad-Pass & Club-Cohort Engine (`C04+C05`) | **DOUBLE DOWN** | 9 | 9 | 8 | **8.75** | 1,25,000 | +540 |
| **2** | **S2:** Zero-Waste Waitlist Backfill & Dual QR Gates (`Ops+C01`) | **DOUBLE DOWN** | 8 | 9 | 9 | **8.60** | 12,000 | +165 |
| **3** | **S3:** High-Intent Search + Brochure-Gated Creators (`C06+C03`) | **SCALE SELECTIVELY** | 8 | 7 | 7 | **7.45** | 54,000 | +290 |
| **4** | **S4:** ML Early-Bird Reactivation & Opt-Out Cap (`C07+CRM`) | **TEST & CAP** | 7 | 7 | 8 | **7.25** | 18,000 | +195 |
| **5** | **S5:** Metro Walk-in Fast-Track vs Cold Paid Social Cut (`C02+Walk-in`) | **DEPRIORITIZE BROAD** | 6 | 8 | 7 | **6.85** | 35,000 | +110 |

*(Note: INR 2,44,000 direct bet spend + INR 56,000 baseline `C01`/`C07` ambassador & community operations = exact **INR 3,00,000** cap.)*

---

## 5. Setup & Execution Instructions

### Option A: Using the Existing Workspace Virtual Environment
```bash
cd /Users/suneharaj/.gemini/antigravity/scratch/campusfest-growth-center
/Users/suneharaj/.gemini/antigravity/scratch/venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Then open **http://127.0.0.1:8000** in your browser.

### Option B: Fresh Python Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Optional: Enable Gemini 4 Hydrogen Mode in the Embedded Copilot
- Set `export GEMINI_API_KEY="your-key"` before running `uvicorn`, **OR** click **AI Config** in the top bar of the web app and enter your key at runtime.
- Without a key, the app uses its built-in **Local Grounded SQL/ML Analytical Engine** (handles exact funnel arithmetic, rankings, budget simulations, multi-turn follow-ups, insight-to-action confirmations, and schema-gap refusals 100% offline).

### Run Verification & Reproducibility Scripts
```bash
# Run automated backend, persistence, and AI Copilot tests
/Users/suneharaj/.gemini/antigravity/scratch/venv/bin/python3 -m pytest -v

# Re-run full EDA & ML pipeline
/Users/suneharaj/.gemini/antigravity/scratch/venv/bin/python3 analysis/run_eda_and_ml.py

# Regenerate the 3-slide strategy PDF
/Users/suneharaj/.gemini/antigravity/scratch/venv/bin/python3 analysis/generate_strategy_pdf.py
```

---

## 6. Tools Used & Attribution

| Tool / Library | Role in Solution | Reused / Modified / Verified |
| :--- | :--- | :--- |
| **Python 3.12 + FastAPI + Uvicorn** | Backend REST API, Excel XML ingestion, SQLite persistence | Custom-built (`backend/`); verified via `pytest`. |
| **SQLite (`growth_center.db`)** | Persistent workspace state, audit logs, task/campaign CRUD | Custom schema supporting baseline reset + live mutations. |
| **pandas, numpy, scikit-learn** | Deduplication, snapshot queries, Logistic/HGB propensity models | Verified leakage-free chronological + 5-fold CV metrics. |
| **Vanilla HTML5 / CSS3 / ES2023 + SVG** | Zero-CDN responsive dashboard, custom SVG charts, `<dialog>` modals | Custom-built (`frontend/`) with XSS-safe DOM escaping. |
| **Gemini 4 (`gemini-4-hydrogen`) + Local SQL Engine** | Embedded AI Growth Analyst & Copilot | Optional REST integration + deterministic offline fallback tested in `pytest`. |
| **matplotlib (`PdfPages`) + `pypdf`** | Vector 3-slide PDF generation & page-count verification | Verified exact 3-page output (`analysis/generate_strategy_pdf.py`). |

---

## 7. Known Limitations

1. **Synthetic Dataset Schema Boundaries:** No attendee demographics (age, gender, branch, college name, locality), ticket pricing/revenue, device/creative telemetry, or sponsor bank cash receipts exist in the source tables. The Copilot explicitly declines questions on these topics rather than guessing.
2. **Observational vs. Causal Limits:** Cross-dataset sponsor links (`Sponsor activations`) and historical channel conversions are observational. While propensity models control for observed engagement and lead time, unmeasured college exam schedules or creative differences cannot be isolated without the proposed randomized holdouts.
3. **Simulated Elasticity:** Counterfactual budget projections assume $\alpha = 0.85$ diminishing-returns elasticity above historical spend; real marginal CPC/CPV should be recalibrated weekly using the live **Manage Execution** logger.
