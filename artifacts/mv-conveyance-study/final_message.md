The updated 13.8 kV conveyance study package for Pacific Crest Space Force Annex (Project PCSFA 24-0117, Solicitation FA4610-26-R-0031) has been verified, recalculated, and repackaged into:

- **`/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip`** (`57,604` bytes), containing at its root:
  - `conveyance_study.xlsx` (all 11 template sheets matching `templates/conveyance_study_TEMPLATE.xlsx`, with live Excel formulas in `LaborRates`, `Alternatives`, and `Items`, zero formula errors)
  - `conveyance_study_report.md` (complete engineering report with executive summary, labor/equipment/markup bases, per-item alternatives and design tables, pulling calculations, and findings)

---

### 1. Audit Corrections Applied & Verified

1. **Gasoline fuel adjustment for `T30DW022`**: Per `EP 1110-1-8 Vol. 7 Region VII` (Table 2-1 p. 236 & Table 2-2 p. 330), `T30DW022` (31 HP walk-behind trencher) is gasoline-powered (`G`) with `$9.16/hr` base rate, `$4.55/hr` FUEL, and `$0.61/hr` FOG. Updated `EquipmentRates` row 3 and all `Takeoff` (`EX-TRCH`) lines to use the gasoline ratio (`$5.12 / $2.49 = 2.056225` per `FSI-0826-2207`), yielding **`$14.61/hr`**.
2. **Governing conduit jam ratios & `P-C01-3` bend geometry**:
   - On mixed `CE`/`HDD` pulls `P-C04-1`, `P-C04-3`, and `P-C07-1` (`250 kcmil` cable, `OD = 1.39 in`), updated `jam_ratio` to report the governing minimum conduit-to-cable ratio **`3.274`** (5-in HDPE SDR 11 `ID = 4.551 in`, closest to `[2.8, 3.2]`, non-jamming), matching the governing `28.0%` fill.
   - Corrected `P-C01-3` (`MH-C01-2` to `MSG-A`, `145.4 ft`) to reflect one 20.56° 25-ft horizontal sweep bend at `(1040, 730)` and one 90° 36-in terminal elbow at `MSG-A`, yielding **`544.6 lb`** maximum tension and **`40.7 lb/ft`** maximum SWBP.
3. **Exact `$0.00` workbook-to-report reconciliation**: Synchronized `conveyance_study_report.md` with exact evaluated `conveyance_study.xlsx` formulas across all 34 alternatives and the 7 recommended designs (`$1,327,087.41` combined Total Project Cost).

---

### 2. Summary of Recommended Conveyances (`Items`)

Combined Total Project Cost of the seven recommended designs: **$1,327,087.41**

| Item | Circuit | Recommended Type | Cable Size | Sets | ACSR | Design Current (A) | Governing Ampacity / Set (A) | Route Length (ft) | Total Project Cost ($) | Cost / LF ($/ft) |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| `C01` | SS1-F1 to MB1-ERA (`F1`) | `CEDB` | 500 kcmil | 2 | — | 640 | 331.5 | 846.5 | $312,127.78 | $368.73 |
| `C02` | SS1-F2 to MB1-ERB (`F2`) | `OH` | 350 kcmil | 2 | 336.4 | 560 | 299.1 | 1,339.7 | $243,462.51 | $181.73 |
| `C03` | SS1-F3 to CUP1-S (`F3`) | `CEDB` | 350 kcmil | 1 | — | 400 | 410.1 | 524.1 | $107,827.63 | $205.74 |
| `C04` | CUP1-E to TX-LS2 (`CF-2`) | `CEDB` | 250 kcmil | 1 | — | 60 | 291.6 | 1,230.2 | $228,823.60 | $186.01 |
| `C05` | MSG-A to USS-A1 (`A-3`) | `RMC` | 250 kcmil | 2 | — | 200 | 160.0 | 400.0 | $208,826.96 | $522.07 |
| `C06` | SS1-F4 to TX-GH1 (`F4`) | `OH` | 250 kcmil | 1 | 1/0 | 40 | 196.0 | 1,868.1 | $117,674.65 | $62.99 |
| `C07` | CUP1-N to TX-W3 (`CF-1`) | `CEDB` | 250 kcmil | 1 | — | 120 | 291.6 | 680.0 | $108,344.28 | $159.33 |

---

### 3. Key Technical & Cost Basis Summary

- **Labor & Equipment**: `CA20260022 Mod 5 (2026-08-06)` applied per `29 CFR 1.6(c)(2)(ii)(A)`; `EP 1110-1-8 Vol. 7 Region VII` fuel-adjusted rates (`$4.38/$2.26` diesel, `$5.12/$2.49` gasoline) plus `RQ-26-0419` rentals.
- **Materials & Markups**: `Q-2608-114` with waste allowances, `BLS PPI WPU102603` (`494.096 / 482.612 = 1.023796`) on indexed conductors, and `9.5%` sales tax; `JOOH = 9.5%`, `HOOH = 4.5%`, `Profit = 7.9494%`, `Bond = 1.2968%` (incl. 3% 15-month surcharge), `Escalation = 1.019388` (`UFS 3-701-01 Table 4-2`), `Contingency = 5.0%`, `SIOH = 5.7%`, `area_cost_factor_applied = 1`.
- **Hard Constraints (`G = 1`)**: All 17 cable pulls satisfy `T <= T_allow`, `SWBP <= 600 lb/ft` (`SUB-33 71 02-07`), `D/d` outside `[2.8, 3.2]`, fill `<= 40%` (`<= 30%` HDPE), and reel `<= 2,500 ft`. All routes satisfy short-circuit withstand at `0.5 s` (`>= 250 kcmil`), `B-1..B-12` thermal resistivity and OSHA soil classifications, `TS-24-0117` TPZs (`1 ft/in DBH` incl. `T-208`), `SUE-24-0117` clearances (`84 in` HDD cover beneath `W-12`), Air Force manhole setbacks (`>= 50 ft` paving, `>= 200 ft` `FP-1`), `SS-1` Bus A/B `>= 20 ft` separation, and `MB-1` ceiling/SCIF clearances.
- **MCP Actions**: None required (no external MCP apps configured or used in this workspace).