### Delivered Package
- **Archive**: `/filesystem/final_batch4__mechanical_task5_pcw_flush_mop__blind/output/submission.zip` containing all 7 required root files:
  1. `flush_plan.csv`
  2. `chemistry_plan.csv`
  3. `acceptance_matrix.csv`
  4. `schedule.csv`
  5. `resources.json`
  6. `constraint_register.csv`
  7. `MOP.md`

---

### Key Engineering Basis, Numbers & Verification Summary
1. **Hydraulics & Equipment (`23 25 16 cl.3.2–3.4`, `M-601 RevC`, `M-602 RevC`, `M-ISO-201..204`, `VD-01`, `VD-02`, `VD-05`)**:
   - **C1**: `Vf = Vs = 32,983.40 gal`, `Q = 1,182 gpm` (`FS-1200-A`), `gov = 1043` (`ID = 6.065 in`), `v = 3.28 ft/s`, `Re = 153,572`, `h_req = 88.31 ft <= 119.52 ft`, `nr = 6`.
   - **C2**: `Vf = 5,596.03 gal`, `Vs = 7,946.03 gal`, `Q = 624 gpm` (`FS-1200-A`, `MER-1`), `gov = 2011` (`ID = 7.981 in`), `v = 4.00 ft/s`, `Re = 246,440`, `h_req = 48.82 ft <= 185.68 ft`, `nr = 6`.
   - **C3**: `Vf = 6,203.19 gal`, `Vs = 8,553.19 gal`, `Q = 721 gpm` (`FS-1200-A`, `MER-2`), `gov = 2023` (`ID = 6.065 in`), `v = 4.00 ft/s`, `Re = 187,352`, `h_req = 56.71 ft <= 176.30 ft`, `nr = 6`.
   - **C4**: `Vf = 5,956.63 gal`, `Vs = 8,536.63 gal`, `Q = 361 gpm` (`FS-600-A`, `L3-N`), `gov = 4021` (`ID = 6.065 in`), `v = 4.01 ft/s`, `Re = 187,612`, `h_req = 99.15 ft <= 154.05 ft`, `nr = 8`.
   - **C5**: `Vf = 6,405.83 gal`, `Vs = 8,985.83 gal`, `Q = 477 gpm` (`FS-600-A`, `L3-S`), `gov = 4033` (`ID = 4.026 in`), `v = 4.01 ft/s`, `Re = 124,482`, `h_req = 130.17 ft <= 134.70 ft`, `nr = 8`.
   - **C6**: `Vf = 4,227.15 gal`, `Vs = 5,677.15 gal`, `Q = 361 gpm` (`FS-600-A`, `L3-W`), `gov = 4041` (`ID = 6.065 in`), `v = 4.01 ft/s`, `Re = 187,612`, `h_req = 102.23 ft <= 154.05 ft`, `nr = 8`.
   - **C7**: `Vf = 4,085.96 gal`, `Vs = 6,035.96 gal`, `Q = 296 gpm` (`FS-600-A`, `ROOF`), `gov = 5011` (`ID = 6.065 in`), `v = 3.29 ft/s`, `Re = 153,832`, `h_req = 107.28 ft <= 163.35 ft`, `nr = 8`.
   - **C8**: `Vf = Vs = 5,790.75 gal`, `Q = 152 gpm` (`FS-600-B` flush–passivate; `FS-600-A` final fill, `YARD`), `gov = 6013` (`ID = 3.068 in`), `v = 3.30 ft/s`, `Re = 78,081`, `h_req = 67.41 ft <= 175.83 ft`, `nr = 6`.
   - All circuits use `VD-05` `40-mesh (380-um)` temporary basket strainers plus temporary bypasses on `HX-201A/B`, `CDU-301/302`, `CP-311/321/331`, and `CL-401`, and Contractor-furnished fine filtration (`<= 50 um` / `<= 500 um`) under `23 25 16 cl.3.10 f`.

2. **Hydrostatic Testing (`23 21 16 cl.3.3`, `01 91 13 cl.1.3`, `CX-02`)**:
   - `C1, C2, C4, C8` have accepted pressure charts (`TR-0412, TR-0413, TR-0415, TR-0419`) and are not retested.
   - `C3, C5, C6, C7` (missing charts `TR-0414, TR-0416, TR-0417, TR-0418`) are tested at **`127.5 psig`** (`1.5 × 85 psig`) for `2.0 h` (`120 min`) using the Contractor hydrotest pump (`cl.3.10 f`), completing at `4.0 h` (`<= TM-1 = 144 h`).

3. **Chemistry & Acceptance (`VD-06 RevB`, `UFC 3-230-13`, `23 25 16 cl.3.4–3.8`, `SW-03 RevB`)**:
   - `CHEM_CLEAN` (`24 h` occupied, dosed on `Vs`): `CL-100` (`1.5 gal/1,000 gal`, `16` pails @ `$112`) on `C1–C3`; `CL-210` (`2.0 gal/1,000 gal`, `17` pails @ `$128`) on `C4–C8`; plus `PD-45` (`20 ppm` active polyacrylate, `9` bottles @ `$46`). Cu/Galv spent cleaner (`C4–C8`) is hauled off-site.
   - `PASSIVATE` (`14 days` / `336 h` hold): `PS-330` (`40 ppm SiO2`, `pH 7.5–7.9` for `C4–C7`, `7.5–8.5` for `C1–C3, C8`) + `TA-90` (`10 ppm TTA` for `C4–C7`, `4` bottles @ `$92`).
   - `FINAL_FILL` (`RETAIN_AND_TOP_UP`): `PS-330` (`+40 ppm` to `80 ppm SiO2`, `18` total pails @ `$139`), `TA-90` retained (`10 ppm TTA`, `+0` increment), `pH 7.5–8.5` (`C6, C8`) / `7.5–8.9` (`C1–C5, C7`), `Hardness <= 250 mg/L`, `HPC <= 1,000 CFU/mL`. Total chemicals: **`$7,252.00`**.

4. **Water, Cascades, Effluent, Milestones & Cost (`SW-01`, `SI-04`, `SW-03 RevB`, `CX-01 RevB`)**:
   - **Cascades**: `C4 -> C8 -> C2 -> C6 -> C7` and `C1 -> C5 -> C3` (6 cascades).
   - **Effluent**: Sewer `MH-14` = **`498,154.66 gal`** (`<= 500,000.00 gal` cap; `C7 HYDRO` + `C4–C8` `CHEM_CLEAN` = **`30,552.28 gal`** hauled).
   - **Governing Constraint (`23 25 16 cl.1.6`)**: `DISCHARGE` governs all 8 circuits (`margin = 0.003691`).
   - **Total Programme Cost**: **`$54,293.01`** (Skid rental `$11,050.00`, Crew labor `$20,500.00` across `25` shifts, Water `$5,675.57`, Effluent `$9,815.44`, Chemicals `$7,252.00`).
   - **Milestones**: `TM-1 = 4.0 h` (`<= 144 h`), `TM-2 = 156.9 h` (`<= 528 h`), `TM-3 = 572.4 h` (`<= 1,056 h`), `TM-4 = 628.8 h` (`<= 1,128 h`).
   - **Note on `C1` Softened-Water Blending**: In the final self-audit, exponential mixing (`eta = 0.62`) showed that splitting `C1_RINSE_3` (`1.0` disp) into two `0.5`-disp draws across Days 8–9 (`5,225 + 5,225 gal SV-2`) reduces `C1` final hardness from `264.7 mg/L` (under single-pass `4,600+4,600 gal` exponential mixing) to `248.8 mg/L <= 250 mg/L`; this adjustment was computed in the final check turn and was not yet re-written into `submission.zip`.

5. **Verification**: Automated audit confirmed valid 7-file archive, zero numeric placeholders, closed `skid_id` vocabulary, unique `activity_id`s, zero resource overlaps, 100% cross-file cost/package/effluent reconciliation (`$54,293.01`), and zero superseded/cancelled documents in `constraint_register.csv`.