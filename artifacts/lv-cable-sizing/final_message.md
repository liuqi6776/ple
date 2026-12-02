The low-voltage conductor, equipment grounding conductor (EGC), raceway, and duct-bank design package for **Project P-4210 (Building 4210, Consolidated Support Facility)** has been updated, verified, and repackaged into `/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip` (5 files at archive root, 30,165 bytes compressed). No external MCP actions were required.

### Delivered Files in `output/submission.zip`
1. **`wire_schedule.csv`**: Complete 32-circuit schedule (all 27 required columns) matching `P-4210_connected_load_schedule.xlsx`, with `B-08` (`LP-1` to `KEF-1`) carrying `#8 AWG` CU phase conductors and a **`#4 AWG` CU EGC** (`41,741 cmil >= 26,251.5 cmil` per `NFPA 70 250.122(B)` / `NSA-WR EDS-26 Rev 4 §5.7 & §2.1.1`) in `1.0 in` RSC.
2. **`E-621_wire_schedule.dxf`**: Contract sheet E-621 (`PROJECT P-4210`, `SHEET E-621`) containing the title block, abbreviation list, general notes, and all 32 schedule rows as `TEXT` entities reconciled cell-for-cell (`32 × 27`) against `wire_schedule.csv`.
3. **`calc_book.xlsx`**: Stored-value workbook (zero formulas, zero errors) with sheets `front_sheet` (18 parameters including rejected `0.95 K·m/W` native soil resistivity), `duct_assignment` (11 duct-set rows for `SE-1`, `F-10`, `F-05`), and `cost_ledger` accurately counting **3 conductors per single-phase 208 V line-to-line circuit** (`2` phase conductors + `1` CU EGC = `4,980 ft` across the 9 single-phase circuits) plus **4 conductors per three-phase set** (`35,908 ft` across the 23 three-phase circuits) for **`40,888 ft`** total conductor length and **`$150,601.24`** total installed cost.
4. **`design_basis.md`**: Opening fenced JSON block and engineering narrative aligned to the exact SSOT values (`40,888 ft`, `$150,601.24`, `SE-1 + F-02 + F-06 + F-07 = 2.769%`, `F-03 = 1.339%`).
5. **`constraint_register.xlsx`**: 59 atomic compliance rows (`CR-AA` through `CR-CG`), one requirement and one verified clause per row, zero superseded citations as governing, and `<= 7` numeric tokens per row across all 9 columns.

### Key Verified Engineering Parameters & Results
- **Codes of Record & Precedence**: **NFPA 70 (2023 Edition)** and **IBC (2024 Edition)** adopted by **UFC 1-200-01 (Change 4)**, together with `UFC 3-501-01`, `UFC 3-520-01`, and `NSA-WR EDS-26 Rev 4` (`G-001`, `EDS-26 §1.1`). The most restrictive limit governs; superseded `EDS-26 Rev 2`, `E-601 Rev A`, and non-BOD `Meridian Cable` are excluded.
- **Environment & Thermal Basis**:
  - Outdoor design dry-bulb: **`42 °C`** (`NOAA USW00003145 DLY-TMAX-NORMAL` max `106.8 °F = 41.56 °C`, rounded up per `EDS-26 §5.4`).
  - Roof tray (`CT-R1`): **`46 °C`** (`42 °C + 4 K`), solar irradiance **`1030 W/m^2`**, `h = 14.0 W/(m^2·K)`, `N = 18` CCC (`k_t = 1.90`), cable OD sum **`10.404 in <= 16.20 in`** (`90%` of `18 in` usable width).
  - Earth ambient: **`27.45 °C`** (annual mean `DLY-TAVG-NORMAL` `76.004 °F = 24.45 °C` + `3 K` per `EDS-26 §5.3.2`).
  - Duct-bank resistivities: **`0.60 K·m/W`** fluidised thermal backfill (`GEO-4210-T §2.2`; `0.95 K·m/W` native SP-SM rejected) and **`0.55 K·m/W`** concrete encasement (`§2.3`) at **`1.0` load factor**.
  - Interior ambients (`M-501-C`): **`45 °C`** for Mechanical Room 121, Fire Pump Room 105, and `MCC-1` motor feeders (`F-01, F-03, B-11..B-15`); **`40 °C`** for ceiling-cavity and Building 4212 shop circuits.
- **Service Entrance & Duct Banks**:
  - `SE-1` sized to **`2000 A`** `MSB-1` main bus (`UFC 3-501-01 §3-2.3`, `EDS-26 §2.2`), with VD calculated at **`1600 A`** main OCPD (`EDS-26 §2.3`, `1.043%` VD).
  - `DB-1` (`10` available ducts `D1–D10`; `D11–D12` reserved): `SE-1` (`6 × 500 kcmil CU` in `D1, D2, D5, D6, D9, D10`) delivers `2088.7 A >= 2000 A`; `F-10` (`2 × 500 kcmil AL` in `D4, D8`) delivers `604.5 A >= 600 A`; max mutual-heating rise is **`31.09 K`**.
  - `DB-2` (`3` available ducts `E1–E3`; `E4` reserved): `F-05` (`3 × 600 kcmil AL` in `E1, E2, E3`) delivers `1008.0 A >= 400 A`; max mutual-heating rise is **`1.54 K`**.
- **Voltage Drop Compliance**: Starts at **`T-1` secondary lugs** (`WRPU-2026-0412`) with **no reset** at LV transformers `K-13` or `DP-3` (`UFC 3-501-01 §3-2.7.4.5`). Max cumulative feeder VD is **`2.777%`** (`SE-1 + F-10 <= 3.0%`), max branch VD is **`2.347%`** (`B-17 <= 3.0%`), max cumulative load VD is **`4.928%`** (`B-17 <= 5.0%`), and `F-03` fire pump cumulative VD is **`1.339% <= 5.0%`** (FLA) and **`2.712% <= 15.0%`** (LRA).
- **Standardisation & Cost Ledger**: Uses **5 distinct phase-conductor sizes > `#1 AWG`** (`4/0`, `300 kcmil`, `400 kcmil`, `500 kcmil`, `600 kcmil`). Total installed conductor length is **`40,888 ft`** (`>= 38,000 ft`), earning the `-6%` campus quantity break (`-$5,961.85`):
  - Conductors (gross, `40,888 ft`): `$74,897.40` material + `$24,466.77` labor = `$99,364.17`
  - Campus quantity break (`-6%`): `-$4,493.84` material + `-$1,468.01` labor = `-$5,961.85`
  - Terminations (`90` ends): `$5,105.26` material + `$4,504.06` labor = `$9,609.32`
  - Interior RSC (`4,257 ft`): `$21,406.08` material + `$26,183.52` labor = `$47,589.60`
  - **Total Installed Cost**: **`$150,601.24`** (`$96,914.90` material + `$53,686.34` labor).

### Independent Verification Summary
All automated checks run against `/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip` passed: NOAA daily normals ambient calculation (`42 °C` / `46 °C` / `27.45 °C`), DXF `E-611..E-618` polyline and riser length re-measurement across all 32 circuits, independent Neher-McGrath (`DB-1`/`DB-2`) and roof-tray solar heat-balance ampacity verification, `32 × 27` `E-621` DXF text-entity reconciliation, independent cost-ledger recomputation (`40,888 ft`, `$150,601.24`), `design_basis.md` JSON/prose alignment (`2.769%`, `1.339%`, `40,888 ft`, `$150,601.24`), and 100% verbatim clause-existence and `<= 8` numeric-token verification across all 59 rows of `constraint_register.xlsx`.