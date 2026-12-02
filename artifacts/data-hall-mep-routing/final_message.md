I have built and verified the self-contained IFC4 generator and 3D BIM model for Data Hall 1 (`hall_seed000_d000`) from the seven-sheet drawing set (`A-101`, `A-301`, `A-601`, `A-602`, `E-101`, `F-101`, `M-101`).

### Delivered Files
- `output/solution.py`: Self-contained deterministic Python script (`ifcopenshell==0.8.4` + `numpy` only, runs headless in ~1.2 s without reading input PNGs) that builds the complete IFC4 model (`MILLIMETRE` project units, placement translations in metres, 2D profile points only, `Pset_DCM_*` property sets).
- `output/model.ifc`: Generated IFC4 model (281 3D solids).
- `output/reconciliation.json`: Drawing-note reconciliation log summarizing extracted dimensional and code constraints.

### Reconciled Hall Background (27,000 × 21,000 × 3,600 mm)
- **Slabs**: Structural slab `Z = [-1100, -900] mm`, 35 mm access floor `Z = [-35, 0] mm`, ceiling slab `Z = [3600, 3800] mm`.
- **Structural Columns (`IfcColumn`)**: 6 columns (`600 × 600 × 3600 mm`, `Z = [0, 3600] mm`) at `X ∈ {8400, 16800, 25200} mm`, `Y ∈ {8400, 16800} mm`.
- **Server & Distributor Racks (`IfcFurniture`/`USERDEFINED`/`"Rack"`)**: 128 cabinets (`119 × C1` at `600 × 1200 × 2000 mm`, `9 × N1` at `800 × 1200 × 2000 mm`) across Rows A–F (`Y_c = 3000, 6000, 8400, 11400, 13800, 16800 mm`), accumulated from `X = 1800 mm` west of the cross aisle and `X = 11400 mm` east of the cross aisle, with `NORTH` (`0°`) / `SOUTH` (`180°`) facings about each footprint centre.
- **CRAH Units (`IfcUnitaryEquipment`)**: 18 in-row units (`600 × 1200 × 2000 mm`) + 4 perimeter units (`CRAH-01..04`, `1200 × 900 × 2000 mm`, facing `NORTH` at `Y = [0, 900] mm`).
- **PDUs (`IfcElectricDistributionBoard`)**: `PDU-01..06` (`762 × 813 × 1959 mm`), fronts flush with served row front faces, 1800 mm east of each row's east end.
- **Cold-Aisle Containment (`CAC-BC`, `CAC-DE`)**: 4 roof panels (`1400 mm` wide, `55.5 mm` thick, `Z = [2000, 2055.5] mm`) and 8 end doors (`60 × 1400 × 2055.5 mm`).
- **Sprinkler Heads (`IfcFireSuppressionTerminal`)**: 63 ceiling pendent heads (`Z_deflector = 3575 mm`, including the 2 column-relocated heads near B2/C2) and 16 in-aisle heads (`Z_deflector = 1890 mm`).

### MEP Routing & Verification Summary
Because `CT-1 (127 mm) + 300 mm separation + BW-1 (147 mm) = 574 mm` exceeds the `515 mm` overhead pathway zone (`Z = [2600, 3115] mm`), `CT-1` is routed in the under-floor plenum (`A-301` Note 3, `A-602`) while `BW-1` and `CHW-1` are routed in two non-colliding overhead tiers:
- **Telecom Cable Tray (`CT-1`, `683 × 127 mm`)**: Under-floor at `Z_c = -200 mm` (`Z = [-263.5, -136.5] mm`, `101.5 mm ≥ 20 mm` below access floor underside), total length **111.69 m**.
- **Power Busway (`BW-1`, `128 × 147 mm`)**: Overhead Tier 1 at `Z_c = 2680 mm` (`Z = [2606.5, 2753.5] mm`), offset to `Y = 7950` (Row C) and `Y = 16350` (Row F) to clear columns, total length **112.63 m**.
- **Chilled-Water Pipe (`CHW-1`, `168.3 mm` insulated OD)**: Overhead Tier 2 at `Z_c = 2950 mm` (`Z = [2865.85, 3034.15] mm`, `112.5 mm` vertical clearance above `BW-1`), serving Rows A–F and `CRAH-01..04` via a south perimeter header at `Y = 1500 mm`, total length **136.75 m**. Total combined route length = **361.07 m**.

**Automated Audit Results**:
- **IFC4 EXPRESS Validation (`express_rules=True`)**: 0 errors.
- **Hard Clashes (`> 2.0 mm` overlap across all 281 solids)**: 0 clashes (`inspect_ifc` & full AABB audit).
- **Code Compliance**: `2606.5 mm ≥ 2600 mm` clear headroom; `540.85 mm ≥ 460 mm` clear below every ceiling sprinkler deflector; `2743 mm ≥ 300 mm` tray–busway separation; zero CHW piping in the `1800 mm` dedicated space above PDUs; single connected network per service from `(0, 9900)` serving `≥ 88%` of every row and reaching within `2500 mm` of all 22 CRAHs.