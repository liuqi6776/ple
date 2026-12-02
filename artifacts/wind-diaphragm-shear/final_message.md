The complete Building A2 wind MWFRS lateral design submittal has been packaged and verified at:

- `/filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind/output/submission.zip`

### Contents of `output/submission.zip` (5 required files, zero extraneous files)
1. **`lateral_schedule.xlsx`** — All 9 template worksheets (`DeckZones`, `ChordSchedule`, `Piers`, `ShearWalls`, `Diaphragm`, `Chords`, `Drift`, `Convergence`, `Cost`) populated completely from a single-source-of-truth `DIAPH-MT 1.0` run (`L2`, $H = 5.0\text{ ft}$), zero Excel formula errors, and exact penny reconciliation (`$214,063.73`).
2. **`diaphragm_plan.dxf`** — Built from `templates/diaphragm_plan_template.dxf` on the building grid in feet (`(0,0)` at SW corner, $X^+$ east, $Y^+$ north), containing all 7 required layers (`S-DIAP-SHEAR`, `S-DIAP-ZONE`, `S-WALL-REAC`, `S-CHRD`, `S-COLL`, `S-ANNO-TEXT`, `S-GRID`), explicitly labeled `TRANSVERSE` (`W01`) and `LONGITUDINAL` (`W07`) plan views, and stating on its face that all reported loads, unit shears, reactions, and chord forces are **Allowable Stress Design (ASD, $0.6W$)**.
3. **`constraint_register.xlsx`** — `Register` sheet with 118 atomic, strictly verified rows across the governing issued documents (`NDDC-AHJ-014`, `TS-2026-02`, `ALTA-2025-77`, `SR-2026-118`, `NDDC-A2_Federated_Model_2026.ifc`, `WT-2026-07`, `EOR-NDDC-A2-S01`, `OBD-NDDC-A2`, `Spec 01 33 00`, `S-201`, `SJ-201`, `A-101`, `A-301`, `PC-S02`, `CDS-B36`, `KRS-CH`, `KRS-CN`, `UFC 3-301-01`, `29 CFR 1926.704`, `29 CFR 1926.757`), zero superseded or other-building citations, 1 document and 1 clause per row, and $\le 8$ numeric tokens per row.
4. **`calculations.pdf`** — 7-page $8.5 \times 11\text{ in}$ portrait calculation package covering design basis, velocity pressures and parapet cantilever lever transfer, `VE-1` verification and mesh convergence, 2D shear contour plots, all 12 wind scenarios (`W01`–`W12`), deck zone checks, station shears, chord/collector checks, precast panel stability/connections, deflection/drift checks, and installed cost summary.
5. **`design_basis.md`** — Includes both required Markdown tables (`item | value | source` and `line | governing scenario`) and complete prose documentation of every resolved document conflict.

---

### Key Engineering Findings, Parameters & Verification Summary (ASD)

#### 1. Governing Wind & As-Built Parameters
- **Code & Wind Basis**: 2021 IBC / ASCE 7-16, Risk Category III (`NDDC-AHJ-014`, `UFC 3-301-01` Table 2-2), Exposure C, $V = 115\text{ mph}$, $K_d = 0.85$, $K_{zt} = 1.19$ (`TS-2026-02`), $z_g = 3940.0\text{ ft}$ (`ALTA-2025-77` FF-A2), $K_e = \exp(-0.0000362 \times 3940.0) = 0.867077$.
- **Velocity Pressures**: $h = 28.00\text{ ft} \implies q_h = 28.7458\text{ psf}$; typical parapet top $31.00\text{ ft} \implies q_p(31) = 29.3684\text{ psf}$; north mechanical screen wall (`N108`–`N111`, $x = 96$ to $168\text{ ft}$) top $36.00\text{ ft} \implies q_p(36) = 30.3076\text{ psf}$.
- **As-Built Geometry & Pier Take-Off**: 63 precast wall panels (`NDDC-A2_Federated_Model_2026.ifc`, `SR-2026-118`, `Roof_Line_Scan_2026-08-14.ply`); field-cut opening `S14-O1` ($8.0\text{ ft} \times 12.0\text{ ft}$ at $x = 194.5\text{–}202.5\text{ ft}$) yields active pier `S14-1` ($2.50\text{ ft}$, $k = 7.72\text{ kip/in}$) while the $1.50\text{ ft}$ right leg ($< 2.0\text{ ft}$) is neglected per Criteria 5.4, giving **73 active piers**. Net roof area is $39,600\text{ sf}$ after subtracting the NE generator yard notch ($[180,240]\times[140,180]$) and mechanical well ($[100,140]\times[100,130]$).
- **Document Conflicts Resolved**: Superseded 2024 `PC-S01` (`31 ft` screen wall and missing `S14` opening) overridden by 2026 IFC & `SR-2026-118`; 2024 `EOR Rev 0` / pre-app memo (`V=105`, RC II, $K_{zt}=1.0$, $K_e=1.0$) overridden by `NDDC-AHJ-014`, `TS-2026-02`, `ALTA-2025-77`, and `EOR Rev 2`; `A-101 Rev A` overridden by `Rev C` & `S-201 Rev C`; `PC-S02 Rev 1` overridden by `Rev 2` + IFC; `HallB_Lateral_Study_2023.pdf` excluded (Building A1).

#### 2. `DIAPH-MT 1.0` Verification & Mesh Convergence
- **VE-1 Verification**: $240/273$ elements/nodes (exact), reactions $10.000/10.000\text{ kips}$ (target $10.00$), max unit shear $185.23\text{ plf}$ (target $185.2$), max chord force $2.571\text{ kips}$ (target $2.57$), max $Y$ displacement $0.16690\text{ in}$ (target $0.1669$).
- **Building A2 Convergence (`W01`, Wall `W` reaction)**: `L1` ($10\text{ ft}$, 396 elems) $= 45.733\text{ kips}$; `L2` ($5\text{ ft}$, 1,584 elems) $= 45.924\text{ kips}$; `L3` ($2.5\text{ ft}$, 6,336 elems) $= 46.022\text{ kips}$ — relative change `L2` to `L3` is **$0.213\% \le 5.0\%$** (PASS).

#### 3. Design & Hard-Constraint (`G = 1`) Verification Summary
- **Roof Deck (`CDS-B36`, $\Omega_d = 2.35$)**: 3 distinct 22-gauge deck types ($\le 4$ limit per `OBD 4.6`): `D22-36/4-2` ($15,000\text{ sf}$, `Z11, Z21, Z22, Z23, Z43`; `Z22` uses $G' = 17.8 \times 1.15 = 20.47\text{ kip/in}$ for 4 ft span with unadjusted capacity $417.02\text{ plf}$), `D22-36/7-2` ($7,200\text{ sf}$, `Z12, Z31`, cap $685.11\text{ plf}$), and `D22-36/7-4` ($17,400\text{ sf}$, `Z13, Z32, Z33, Z41, Z42`, cap $842.55\text{ plf}$). Max zone shear utilization is **$0.911$** (`Z43`, $379.7 \le 417.02\text{ plf}$).
- **Chords & Collectors (`KRS-CH`, A572 Gr 50)**: `PL12x1` on `C-E2` (max $T = 24.17\text{ k} \le 360.0\text{ k}$, max $C = 23.73\text{ k} \le 216.0\text{ k}$) to distribute re-entrant corner shear across `E201`–`E204`; `PL3x3/8` on all other 11 chord/collector lines (max $T = 9.56\text{ k} \le 33.8\text{ k}$, max $C = 9.63\text{ k} \le 20.3\text{ k}$ on `K-E2`).
- **Precast Connections (`KRS-CN`)**:
  - `B1` base shear: max demand on `E201` $= \mathbf{13.55\text{ kips} \le 14.00\text{ kips}}$ ($1.40\text{ kip/ft} \times 10\text{ ft}$), all 63 panels PASS.
  - `E1` embeds: **139 total** ($4.20\text{ kips}$ ASD/ea, max $8\text{ ft}$ o.c., min 2/panel).
  - `T1` base tie-downs ($0.6D + 0.6W$ overturning): **12 panels** (`N101, N112, W13, W14, W15, N201, N202, N204, E201, E202, E203, E204`).
- **Deflections & Drift**: Max relative diaphragm deflection is **$0.3202\text{ in}$ ($X$, `W06`)** and **$0.5391\text{ in}$ ($Y$, `W01`)** $\le 0.55\text{ in}$ (`OBD 4.4`); max pier drift is $\le 0.047\text{ in} \ll h/400 = 0.84\text{ in}$.
- **Installed Cost**: **$214,063.73** (Deck `$140,544.00` + Chords/Collectors `$18,404.73` + `E1` Embeds `$25,715.00` + `T1` Tie-downs `$29,400.00`), **$95,936.27$ below** the `$310,000.00` cap (`OBD 4.7`).