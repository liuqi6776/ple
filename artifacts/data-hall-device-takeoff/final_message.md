The electrical device takeoff and priced bill of materials for **Meridian Data Center — Phase 1, Data Hall 1** has been completed and delivered to:

- `/filesystem/final_batch4__electrical_task17_ec_0205_d100__blind/output/submission.zip` (`10,893` bytes), containing:
  - `takeoff.csv` (17 legend type marks: 15 active, `R8 = 0`, `F6 = 0`; **242 total scheduled devices**)
  - `locations.csv` (exact per-sheet, per-type-mark, per-grid-bay, per-condition breakdown)
  - `bom.csv` (83 attribution rows + 17 `(PURCHASE)`/`(STOCK)` rows)
  - `register.csv` (all 23 clauses `E-01` through `E-22` including `E-04b`)
  - `basis.md` (counting conventions, governing issues/addenda, unresolved symbols, condition split, assemblies, spare-stock/carton method, and totals)

### Key Engineering Findings & Verification Summary
1. **Governing Issues & Addenda (`E-07`, `C6`)**:
   - Drawing sheets `Rev 2` (`2026-07-27`) govern over `Rev 1` (`2026-07-24`), establishing **28 CRAH units** (`4` perimeter + `24` in-row on `A-101`, `A-102`, `M-101`, `E-211`) over the stale `12` in-row text on `A-601`.
   - `ADD-02` (`2026-08-07`) postdates `Rev 2` and governs grid bay `A1` on `E-201`: **4 `R1` duplex receptacles** serving Data Hall 1 cabinet positions inside the Rev 2 cloud are deleted, and **2 `R2` quadraplex receptacles** are added at the 1st and 2nd deleted positions from the south (both `DRY-MASONRY`, nearest South Wall `P2`).
2. **Match Lines, Enlarged Plans & Keyed Notes (`E-05`, `E-06`, `E-08`)**:
   - Match Line A (`X = 14,400 mm`) and Match Line B (`Y = 14,400 mm`) deduplicate `E-201`–`E-204`.
   - Enlarged plans `E-231`–`E-233` contribute `68` drawn scheduled devices.
   - Undrawn keyed-note devices (`46` total): `<1>` `8 F1` (`DRY-MASONRY` on North/South `P2` walls), `<2>` `28 R5` (`DRY-STUD`, 1 per CRAH unit), `<3>` `6 R7` (`ACCESS-FLOOR`, 1 per PDU), `<4>` `4 F1` (`2 RATED-2HR` at `D-01`/`D-02`, `2 DRY-STUD` at `D-04`/`D-05`; `D-03` excluded as `EGRESS = NO`).
3. **Unresolved Symbols (`E-04`, `E-04b`)**:
   - Two instances of a square-with-diamond-inside symbol not in `E-001` were identified on `E-232` (`A4`) and `E-233` (`C4`), carried at `0` quantity, and documented in `basis.md`.
4. **Pricing & Compliance (`E-11`–`E-21`)**:
   - **Basket Total (Sum of Attribution Rows)**: **`$17,933.05`**
   - **Purchase Total (5% Spare Stock + Whole-Carton Rounding)**: **`$21,116.30`**
   - All `DAMP` receptacles and `R5`s carry `DEV-GFCI-20` with the missing extra-duty while-in-use hood & gasketed plate noted in `basis.md`; all `29` `RATED-2HR` boxes carry `ACC-FIRESTOP-PAD` with `> 800 mm` opposite-face separation on `P3`; all `6` `R4` (`IG`) devices carry `ACC-IG-CONDUCTOR`; all `4` `R6` (`EMERGENCY`) devices carry dedicated boxes.