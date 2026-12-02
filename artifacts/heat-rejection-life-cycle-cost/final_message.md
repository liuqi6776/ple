The 95% construction document condenser water heat rejection package for the **Papago Federal Center** (Phoenix, Arizona) has been completed, verified, and packaged to:

- `/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/output/submission.zip` (101,884 bytes; 8 root files)
  - `CT_SCHEDULE_CUP.dxf`, `CT_SCHEDULE_ANNEX.dxf`, `CT_SCHEDULE_LAB.dxf` (layers `M-CTWR-SCHD`, `M-CTWR-PLAN`, `G-TBLK` in `M-401 Rev C` feet coordinates)
  - `CT_CALC_CUP.xlsx`, `CT_CALC_ANNEX.xlsx`, `CT_CALC_LAB.xlsx` (5 sheets each: `DesignPoint`, `OffDesign` [180 scenario bins, 8,760.0 hr/yr], `WaterBalance`, `Energy`, `LifeCycleCost`)
  - `constraint_register.csv` (62 atomic requirement rows across all adopted governing documents; zero superseded or cancelled documents cited as authority)
  - `design_basis.md` (complete basis, conflict resolutions, governing constraint declarations, and engineering margins)

### Climatic, Property, and Water Basis
- **Governing POR:** Phoenix Sky Harbor Intl Airport NCEI LCD (`2022–2024`, `FM-15` and `FM-16` observations only; mean station pressure `28.7221 inHg` = `97,264.1 Pa`).
- **Design Outdoor Wet Bulb:** `1.0%` annual WB (`75.0 °F`) + `5.0 °F` (`UFC 3-410-01 § 2-4.2.4`) = **`80.0 °F`**.
- **Failure-Case / Redundancy Wet Bulb:** `0.4%` annual WB (`76.0 °F`) + `5.0 °F` (`GSA PBS-P100 § 5.1.3`, `RFI-031 Q1`) = **`81.0 °F`**.
- **Freeze Protection Determination (`DC-02 § 5.4`):** `99.6%` annual DB = **`41.0 °F`** (`> 32.0 °F`) -> basin heaters and heat-traced makeup piping not required (`BASINHEATER = NO`).
- **Evaporation Formulation (`DC-02 § 7`):** **`SATURATED-EXIT`** (EnergyPlus moist-air enthalpy/humidity rise with `DC-02` water density equation), applied identically in `CT_SCHEDULE_P.dxf`, `CT_CALC_P.xlsx`, and `EC-01` LCC water costing.
- **Makeup Water Chemistry (`WQP_USGS-332255112182101`, `2022-07-26`):** Ca `109 mg/L` (`272.17 ppm CaCO3`), TDS `1,720 mg/L`, Silica `16.0 mg/L`, circulating M-alkalinity held at `120 ppm CaCO3` (`WT-01 § 3`), limiting PSI `>= 5.60` at design CWR (`UFM 3-230-13 Appendix A`) and silica `<= 150 ppm` (`COC <= 9.375`).

### Selected Plant Designs & Hard-Constraint Verification
All three plants use `SS-304` basins/casings (`25-yr` life, complying with `GSA PBS-P100 § 5.3.3.11`), `DE-2` drift eliminators (`0.002%`, complying with `23 65 00 § 2.3`), `20 hp` 6-pole TEFC Premium inverter-duty motors (`91.7%` efficiency per `10 CFR 431.25 Table 5`, `0.97` VFD efficiency), `4.0 ft` clear basin height (`PBS-P100 § 5.3.2.3`), `BLOWDOWNCTRL = YES`, and `EQUALIZING = YES`:

| Parameter | CUP | ANNEX | LAB |
|---|---|---|---|
| **Cell Selection** | `4 x CTX-0600-S` | `4 x CTX-0600-S` | `3 x CTX-0900-H` |
| **Design CW Flow (`GPMTOTAL`)** | `1,800.0 gpm` (`450/cell`) | `1,800.0 gpm` (`450/cell`) | `2,025.0 gpm` (`675/cell`) |
| **Reset Schedule (`CWSMIN` / `CWSOFFSET`)** | `64.0 °F` / `+11.5 °F` | `79.5 °F` / `+11.5 °F` | `57.5 °F` / `+8.5 °F` |
| **Design `CWS` Achieved / Scheduled** | `85.36 °F` / `86.00 °F` | `85.69 °F` / `86.20 °F` | `85.99 °F` / `86.50 °F` |
| **Design `Range` / `CWR` Achieved** | `11.79 °F` / `97.15 °F` | `12.74 °F` / `98.43 °F` | `13.71 °F` / `99.70 °F` |
| **Redundancy (`81 °F` WB, N-1 cells)** | `CWS 87.34 °F`, `935.7 t >= 820 t` | `CWS 87.64 °F`, `963.1 t >= 880 t` | `CWS 90.06 °F`, `1326.8 t >= 1070 t` |
| **`COC` / `MaxAllowableCOC` (`PSI`)** | `4.14` / `4.142` (`5.600`) | `4.00` / `4.001` (`5.600`) | `3.87` / `3.879` (`5.602`) |
| **Annual Makeup / Limit (`kgal`)** | `9,615.7` / `10,300` | `12,577.8` / `12,600` (`PW-LTR-019`) | `16,978.6` / `17,400` |
| **Peak Day Makeup / Blowdown (`gal`)** | `48,476` / `11,697` | `52,188` / `13,035` | `66,650` / `17,210` |
| **Peak Coincident Demand / MCC Limit (`kW`)** | `515.07` / `528.00` | `570.73` / `590.00` | `633.12` / `641.14` (`RFI-034`) |
| **Annual Plant Energy (`kWh`)** | `2,331,180` | `3,581,226` | `3,572,115` |
| **Roof Load (`psf`) / Zone Limit (`psf`)** | `117.0` / `126 & 120` | `117.0` / `128 & 124` | `124.0` / `126` |
| **Min OAI Separation (`>= 25 ft`)** | `>= 36.0 ft` | `>= 36.0 ft` | `>= 46.0 ft` |
| **Investment (`USD`)** | `$786,200.00` | `$786,200.00` | `$851,880.00` |
| **Design LCC (`USD`, 26-yr Study)** | `$5,645,710.03` | `$7,639,730.61` | `$7,767,640.05` |
| **Basic Design LCC (`USD`)** | `$5,891,517.17` | `$7,900,808.07` | `$8,064,175.88` |
| **Life-Cycle Net Savings (`USD`)** | **`$245,807.14`** | **`$261,077.45`** | **`$296,535.83`** |
| **Governing Constraint (Margin)** | `electrical capacity` (`0.02450`) | `water allocation` (`0.00176`) | `electrical capacity` (`0.01250`) |

### Documented Conflict Resolutions
1. `CONFLICT 1: ADOPTED UFC 3-410-01 Change 1 Paragraph 2-4.2.4 | SET ASIDE GSA PBS-P100 Paragraph 5.1.3`
2. `CONFLICT 2: ADOPTED UFM 3-230-13 (2026) Chapter 5 and Appendix A | SET ASIDE UFC 3-230-13 (2023) Cancelled`
3. `CONFLICT 3: ADOPTED M-401 Revision C | SET ASIDE M-401 Revision B`