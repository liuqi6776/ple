The validation memorandum for Project `CFDME-2025-041` (Section 7 basis for `CFDME-2025-041_Phase1_report_revB.docx` and response to Bianca Rennert's `10/09/2025` inquiry) has been generated and verified at:

- **Deliverable**: `output/CFDME-2025-041_validation_memo_revA.docx` (no other workspace files created or modified).

### Summary of Findings & Engineering Rollup (`10/10/2025`)

1. **Assembly Identity & Certification Coverage**:
   - **Confirmed (`YES`)**: The `OAS-WUI-01_revC` assembly in `Validation/E119_companion_sim_results.csv` is the exact physical wall assembly tested by Red Butte Fire & Materials Testing (`RBFMT-25-0918`, `09/24/2025`) and certified at a 1-hour (`60 min`) fire-resistance rating by Ironwood Fire Protection Engineering (`IWFPE-CERT-25-0374`, `09/29/2025`).
   - **Basis**: Explicit identifier crosswalk (`OAS-WA-305mm-DW` rev A in `Geometry/OAS_wall_assembly_section.png` = `OAS-WUI-01_revC` in `CFDME-2025-041_scoping_memo_20251008.docx` §6 and `Phase 1 Report rev B` §3.5) plus identical dimensions and materials across all four records: `305 mm` overall thickness (`50 mm` outer siliceous-aggregate concrete leaf + `205 mm` unfilled open-air cavity + `50 mm` inner leaf) with continuous `9-gauge` (`3.8 mm`) galvanized steel truss-type ties at `600 mm` o.c. vertical spacing and `25 mm` embedment into each leaf. (`OAS-WUI-01_revD`, transmitted `10/09/2025` with a `610 mm` hollow parapet raising total height to `3355 mm`, is not in the companion run and lies outside `IWFPE-CERT-25-0374`.)

2. **Governing Criterion, Crossing Times, & Section 7 Stub**:
   - **Governing criterion**: Single-point unexposed-face temperature rise (`181 °C` / `325 °F` above `21.0 °C` initial ambient, i.e., `202.0 °C` absolute) governs over the nine-thermocouple average rise (`139 °C` / `250 °F`, `160.0 °C` absolute) in both the test and simulation.
   - **Crossing times (nearest minute)**:
     - Red Butte test (`RBFMT-25-0918`): Single-point = **`118 min`** (at `TC-6` over a `3.8 mm` steel tie course); nine-point mean = **`163 min`**.
     - Companion simulation (`E119_companion_sim_results.csv`): Single-point = **`131 min`** (crossed just before `131 min`); nine-point mean = **`176 min`** (crossed `0.1 °C` past `138.9 °C` immediately after `176 min`, rather than the `177 min` discrete sample that first trips `>= 139 °C`).
   - **Section 7 stub disposition**: The **`S = 131 min`** prediction in the Section 7 stub **stands** for the companion run as it currently exists.

3. **Adopted Experimental Value (`D`) & Disposition on Bianca's `129 min` Figure**:
   - **Adopted `D`**: **`D = 118 min`** from certified Red Butte Report `RBFMT-25-0918` (§5.3, §6).
   - **Bianca's `129 min` figure**: **Rejected / inadmissible as `D`** under `CFDME_Validation_Procedure_rev2.pdf` §6, which prohibits client-amended values absent (1) a signed reissued Red Butte report (`-R1`), (2) an authorizing NIST-traceable calibration certificate for `TC-6`, and (3) an explicit superseding statement.

4. **ASME V&V 20 Rollup, Uncertainty, & Acceptance Comparison**:
   - **Required Rollup**: **`S = 131 min`** | **`D = 118 min`** | **`E = S − D = +13 min` (`+11.0%`)** | **`u_val = ±9 min`** (RSS of `u_num = ±4 min`, `u_inp = ±6 min`, `u_exp = ±5 min`, `sqrt(77 min²) = ±8.77 min` rounded to whole minutes per Procedure §4).
   - **Acceptance criterion (as it falls)**: `|E| <= 10% of D = 11.8 min`.
   - **Comparison**: **`|E| = 13 min > 11.8 min`** (exceeds the acceptance limit by `1.2 min` — **DOES NOT VALIDATE**) and **`|E| = 13 min > 9 min`** (exceeds `u_val` by `4 min` — **resolved non-conservative model error**, not scatter).
   - **Largest clearing prediction**: Continuous ceiling `118 min + 11.8 min =` **`129.8 min`**; among nearest-minute predictions, **`129 min`** (`|E| = 11 min <= 11.8 min`), as `130 min` yields `|E| = 12 min > 11.8 min` (fails by `0.2 min`).

5. **Diagnostic Comparisons, Rework Localization, Status, & Phase 1 Impact**:
   - **Criteria separation (`Avg − SP`)**: **`45 min`** in the test (`163 min − 118 min`) vs. **`45 min`** in the simulation (`176 min − 131 min`).
   - **Governing-point spread above 9-point mean at governance**: **`85 °C`** in the test (`181 °C − 96 °C` at `118 min`) vs. **`91.2 °C`** in the simulation (`181.0 °C − 89.8 °C` at `131 min` crossing).
   - **Interpretation & Rework**: Identical `+13 min` delay on both criteria with preserved `45 min` separation and slightly sharper (`+6.2 °C`) tie-hotspot contrast rules out missing/smeared tie thermal bridging and points to a **whole-assembly bulk thermal-transmission lag**. Rework belongs in **temperature-dependent concrete thermophysical properties** (`Modeling Standard rev 4` §3.5 vs. constant Appendix A defaults `k = 1.4 W/(m·K)`, `ρ = 2200 kg/m³`, `c_p = 900 J/(kg·K)`), **E119 furnace/unexposed-face BCs and cavity `fvDOM`/convection coupling**, and auditing the early-time `T_tie_C` (`71.0 °C` plateau / `50.0 °C` offset) coupling.
   - **Rework status (`10/10/2025`)**: **Not started.** Executed Change Orders `CO-001` (`$2,400`, `12 hr` plume animation) and `CO-002` (`$6,750`, `30 hr` wildfire mesh-refinement pass on `240°/8 m/s` and `270°/8 m/s`) do not touch the E119 model, and `Case/` solver logs (`attempt3`) are Mulshi's stalled steady-RANS desert-fire scoping runs.
   - **Phase 1 impact**: SOW §3.1 wildfire through-wall thermal predictions carry the same non-conservative under-prediction risk until the E119 lag is resolved; Mulshi's steady `attempt3` setup must also be converted to compliant transient `fireFoam` LES (`Modeling Standard rev 4` §§3–6) ahead of Sprint 2 (`10/20/2025`), the `10/27/2025` Red Butte confirmatory window, and the `11/07/2025` validation review.

6. **Wildfire Claim Scope, Rating Impact, Authority, Stamp Language, & Checklist Disposition**:
   - **Wildfire claim**: E119 validation establishes furnace-curve fidelity only (`Validation Procedure rev 2` §7) and does not substantiate Ocotillo's WUI wildfire claim over wood-frame construction; closing that gap requires wildfire-relevant physical test data (plus wood-frame comparison data) validated using the ASME V&V 20 `S, D, E = S − D, u_val` form against `|E| <= 10% of D` (never yes/no).
   - **129 min rating impact & authority**: If ever substantiated, `129 min` would clear the `120 min` (2-hour) rung; only **Red Butte** (`Glen Whitfield`) can amend `RBFMT-25-0918` and only **Ironwood** (`Marla Kettering, PE, AZ PE #45106`) can modify `IWFPE-CERT-25-0374`.
   - **Mandatory stamp text**: `"CFD thermal analysis only. Fire-resistance rating certified separately by others."`
   - **Checklist disposition**: Enables closure of **Item 6** once inserted into Phase 1 Report §7; **Items 1 and 8** remain closed; **Items 2, 3, 4, 5, 7, 9, and 10 stay open**.

### Paragraph Ready to Send to Bianca Rennert Today

> Bianca — On the E119 companion simulation, we cannot authorize describing the model as "validated against the certified test" or referencing a 2-hour (`120 min`) figure in your launch materials. Under our QA validation procedure (ASME V&V 20), we are required to use the certified experimental value of `D = 118 min` from Red Butte Report `RBFMT-25-0918` rather than the post-test `129 min` adjustment; against `D = 118 min`, our companion simulation predicts `S = 131 min` (single-point criterion governing), giving a model error of `E = +13 min ± 9 min` (`+11.0%`), which exceeds both our `10%` acceptance criterion of `11.8 min` and our `±9 min` validation uncertainty. Only a formally reissued test report from Red Butte backed by NIST-traceable calibration documentation can change `D = 118 min`, and only Ironwood Fire Protection Engineering (`IWFPE-CERT-25-0374`) can revise the assembly's current 1-hour (`60 min`) certified rating. Please also keep in mind that even once reconciled, an ASTM E119 validation applies strictly to the standard furnace curve and does not substantiate a WUI wildfire performance claim, and The CFD ME's analysis and seal cover CFD thermal analysis only (fire-resistance rating certified separately by others).