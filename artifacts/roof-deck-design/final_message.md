The roof deck design package for **DC-2 Helena Data Centre — Building A (Project No. DC2-2026-014)** has been completed and packaged into `/filesystem/final_batch4__structural_task7_roof_deck_design__blind/output/submission.zip` containing at its root:

1. **`deck_design.xlsx`** (`Zones`, `DesignBasis`, `Drifts`, `CalcSummary`, `Diaphragm`, `BOM`)
2. **`roof_deck_plan.dxf`** (in feet, grid coordinates with origin at `1-A`, layers `S-DECK-ZONE`, `S-DECK-TEXT`, `S-FRAMING`, `S-OPENING`, `S-GRID`)
3. **`constraint_register.xlsx`** (`Register` sheet, 131 verified atomic rows across all governing standards and project documents, zero superseded citations, zero rows > 8 numeric tokens)
4. **`design_basis.md`** (technical basis narrative covering document precedence, snow/seismic bases, semi-rigid diaphragm analysis, and cost-optimized zoning)

---

### Authoritative Document Precedence & Conflict Resolution

- **Geometry of Record:** Per Transmittal `T-118`, `DC2-A-STR_Roof_Structure_Model_RevC.ifc`, `A-201 Rev C`, `M-401 Rev C`, `S-101 Rev 3`, and `S-501 Rev 2` govern (`A-201 Rev B` is superseded, relocating `SCR-N` north to centerline `y = 164 ft` and `SCR-E` to `y = 24..144 ft` at `x = 216 ft`). `DC1-RTU-11` and `DC1-EF-3` on `Rooftop_Equipment_Schedule.xlsx` belong to adjacent Building B (`DC-1`) and are excluded. Framed openings `RO-1` (`[96,108]×[48,60]`), `RO-2` (`[132,144]×[120,132]`), and `RO-3` (`[180,210]×[60,80]`) exclude all touched 6 ft × 6 ft cells (`RO-3` voids `[180,210]×[60,84]`), leaving `1,172` decked cells (**42,192 sf**).
- **Criteria & Loads:** `EOR-DC-RD-01 Rev 2` governs (`Rev 1` withdrawn), incorporating `UFC 3-301-01` Table E-1 Item 51 (`Lr = 20.0 psf` unreduced for `At = 18 sf`), Risk Category III across all load cases (`Is = 1.10`, `Ie = 1.25`), and thermal exclusion by AHJ agreement (`OBD-DC2-A` Sec. 9). `SNOW-2026-014 Rev 0` gives `pg = 63 psf` (RC II basis; Canyon Ferry Dam raw records are supporting data only). `USGS ASCE 7-22 Design Maps (RC III, Site Class D)` govern (`SDS = 0.44`, `SD1 = 0.24`, SDC D; 2019 ASCE 7-16 RC II Site Class C map is superseded).
- **Procurement:** `OBD-DC2-A` Section 5 limits lead time to `<= 9 weeks`. Per `Deck_Stock_Availability_2026-07.xlsx`, **16 gage** (`14 weeks`) is unavailable; only **18, 20, and 22 gage** (`<= 7 weeks`) are eligible.

---

### Design Basis & Key Engineering Results

| Parameter / Check | Value / Result | Governing Criterion / Limit |
|---|---|---|
| Flat roof snow (`pf`) / density (`gamma`) / `hb` | `43.66 psf` / `22.19 pcf` / `1.968 ft` | `EOR-DC-RD-01 Rev 2` Cl. 5.1–5.3 (`pg=63`, `Ce=0.90`, `Ct=1.0`, `Is=1.10`) |
| Key drifts (`Drifts` sheet) | `MEP-PH-1 W`: `104.28 psf` (`60.0 -> 41.20 ft`); `SCR-N S`: `89.46 psf` (`163.67 -> 147.54 ft`); `PARAPET N`: `34.01 psf` (`179.33 -> 167.07 ft`); `RTU-1 E`: `98.17 psf` (`36.0 -> 53.70 ft`) | `EOR-DC-RD-01 Rev 2` Cl. 5.4–5.5 (windward `0.75 hd` / leeward `hd`, 4 wind directions) |
| Wind uplift (`S09`) | `qh = 29.93 psf`, `a = 12.8 ft`; Zone 3 `-101.2 psf`, Zone 2 `-74.2 psf`, Zone 1 `-47.3 psf`, Zone 1' `-32.3 psf` | `EOR-DC-RD-01 Rev 2` Cl. 6.1–6.2; `0.50 Pnov + 0.9(4.5 + w_deck)` |
| Seismic force (`Fpx`) | `w_seismic = 26.73 psf` (`18.0 + 0.20*43.66`), `Cs = 0.1692`, `Fpx = 195.43 kip` (gross `43,200 sf`; net `190.87–191.41 kip`) | `EOR-DC-RD-01 Rev 2` Cl. 7.1–7.2; `LAT-2026-003 Rev 1` Sec. 5 |
| Diaphragm lateral (`S05–S08, S10`) | Max shear = `954.8 plf` (`S08`, cap `1,039.5 plf`); max relative deflection = `1.392 in` (`<= 1.60 in`); max chord = `30.57 kip` (`<= 38.0 kip`); max amplified collector `S10` = `56.73 kip` (`<= 58.0 kip`); `Delta_MDD / Delta_ADVE <= 1.17 <= 2.0` (**semi-rigid**); regularization spring `< 0.04%` (`< 2%`) | `EOR-DC-RD-01 Rev 2` Cl. 9.2–9.3; `LAT-2026-003 Rev 1` Table 6-1 & Sec. 6–8 |

---

### Cost-Optimized Zoning Summary (NORDECK B-36)

- **`Z1`** (2 rects: `[0,18]×[0,180]`, `[210,240]×[0,180]` — **8,640 sf**): **18 ga, `36/9`, `SCREW-10`, `ns = 4`** (`G' = 37.8 kip/in`, `phi*Sn = 1,039.5 plf`, uplift `126.05 psf`, gravity cap `176.2 psf`). Governing: `S08` (`954.8 / 1,039.5 plf`).
- **`Z2`** (4 rects: `[18,210]×[0,24]`, `[18,210]×[168,180]`, `[66,180]×[60,120]`, `[18,42]×[60,120]` — **13,248 sf**): **22 ga, `36/9`, `BP`, `ns = 4`** (`G' = 17.6 kip/in`, `phi*Sn = 521.5 plf`, uplift `79.99 psf`, gravity cap `106.0 psf`). Balances south stiffness so `BF-X1` collector stays `<= 58.0 kip` while achieving lowest material/sidelap cost. Governing: `S04` (`103.51 / 106.0 psf`).
- **`Z3`** (8 rects covering all remaining drift and opening-edge regions — **20,304 sf**): **18 ga, `36/7`, `SCREW-10`, `ns = 3`** (`G' = 26.8 kip/in`, `phi*Sn = 742.7 plf`, uplift `99.44 psf`, gravity cap `176.2 psf`). Governing: `S02` (`160.94 / 176.2 psf`).
- **Constructability & BOM:** **2 gages** (`18`, `22` `<= 2`), **3 attachment patterns** (`<= 3`), **3 zones** (`<= 12`), **14 rectangles** (`<= 14`, all `>= 18 ft` wide in x for 3-span continuity, all boundary/opening zones `>= 36/7` and `ns >= 3`). BOM: `deck area 18 gage = 27,000 sf`, `deck area 22 gage = 15,192 sf`, `support fasteners = 19,056 ea`, `sidelap connectors = 8,356 ea`. **Total Installed Cost = $218,348.52** (`$165,675.60` deck + `$25,725.60` support fasteners + `$7,707.32` sidelaps + `$19,240.00` indirects).

All checks across scenarios `S01–S10`, spreadsheet formula/error audits, DXF layer/geometry rendering, and constraint register hygiene passed with zero discrepancies.