The coordinated IFC4 data hall model and under-floor MEP routing for **`hall_seed005_d100`** have been regenerated, optimized, and independently verified across all schema, clash, connectivity, clearance, and code-compliance gates.

### Delivered Files
- `output/solution.py` — Self-contained deterministic Python script (`ifcopenshell==0.8.4` + `numpy` only; runs headless in `1.29 s` with no PNG reads at runtime; writes IFC4 to `sys.argv[1]`, defaulting to `output/model.ifc`).
- `output/model.ifc` — Generated IFC4 model (`430,202 B`, `312` geometric solids, millimetre project units, placement translations in metres, 2D profile points only, `Pset_DCM_*` property sets).
- `output/reconciliation.json` — Drawing-note reconciliation log and under-floor/overhead length split.

### Key Engineering & Routing Design
1. **Vertical Zone Reconciliation (`A-602 Detail 4`, `A-301 Note 3`)**:
   - Ceiling soffit `+3050 mm`, ceiling sprinkler deflectors `+3024.6 mm`, sprinkler standoff `460 mm` $\rightarrow$ `2564.6 mm < 2600 mm` minimum clear height (**no overhead pathway zone exists**).
   - All three MEP services are routed **100% in the `545 mm` under-floor plenum** (`-600 mm` structural slab top to `-55 mm` max tray top, preserving `20.0 mm` clear below the `35 mm` access floor panel at `-35..0 mm` per ANSI/TIA-942-B 8.6.2).
2. **Hall Background Reconstruction (`A-101 Note 5`, `A-601`, `A-602`, `F-101`, `M-101`, `E-101`)**:
   - **Access floor**: `1` `IfcSlab` (`FLOOR`, `z = [-35.0, 0.0] mm`) matching the notched `27,000 × 24,000 mm` hall outline (`8400 × 8400 mm` NE cutout).
   - **Structural columns**: `8` `IfcColumn` (`COLUMN`, `600 × 600 mm`, `z = [0, 3050] mm`) on structural grid `A/B/C = 7050/14250/21450 mm`, `1/2/3 = 7050/14250/21450 mm` (excluding `(C, 3)` in the cutout).
   - **Cabinets & Cross-Aisle (`CA`) Alignment**: `94` `IfcFurniture` (`USERDEFINED` / `"Rack"`, `z = [0, 2000] mm`) with the common cross-aisle east edge fixed at **`x = 12,600 mm`** across all four rows (`CA` widths: `A = 1600`, `B = 1400`, `C = 1800`, `D = 1400 mm`), yielding exact drawing spans (`A: 1800..21600`, `B: 1800..21000`, `C: 1800..20600`, `D: 1800..22200 mm` = `20400 mm` overall) and exact `LAST TILE` SW corners (`AJ05, AI10, AH14, AK19`).
   - **CRAHs & PDUs**: `16` `IfcUnitaryEquipment` (`AIRHANDLER` / `"CRAH"`: `12` in-row + `4` perimeter at `B01, P01, AC01, AQ01`) and `4` `IfcElectricDistributionBoard` (`DISTRIBUTIONBOARD` / `"PDU"`, `762 × 813 × 1959 mm`, front flush with served rows).
   - **Containment (`CAC-BC`)**: `4` `IfcBuildingElementProxy` (`ContainmentRoof`, `1530 mm` wide, `z = [2000, 2055.5] mm`, spans `[1800..6750]`, `[7350..11200]`, `[12600..13950]`, `[14550..21000]` clearing `COL-A1`, `COL-B1`, `COL-C1`) and `4` `IfcDoor` (`ContainmentDoor`, `60 × 1330 × 2055.5 mm`, at `[1740..1800]`, `[11200..11260]`, `[12540..12600]`, `[21000..21060]`).
   - **Sprinklers**: `104` `IfcFireSuppressionTerminal` (`SPRINKLER`: `94` ceiling at `z = [3024.6, 3050.0] mm`, `10` in-aisle at `z = [1890.0, 2000.0] mm`).
3. **Optimized Under-Floor MEP Routing (`210,440.4 mm` total, `-25.6%` vs `282,966.9 mm`)**:
   - **Telecom Cable Tray (`CT-1`, `683 × 127 mm`)**: `4` `IfcCableCarrierSegment` (`CABLETRAYSEGMENT`) at `z = [-182.0, -55.0] mm`, using 2 shared hot-aisle branches (`CT-AB` at `y = 4467.5 mm`, `CT-CD` at `y = 9867.5 mm`, `1467.5 mm` from each row centreline) from East spine `x = 19,050 mm`; total length **`61,191.0 mm`** (`100%` under-floor).
   - **Power Busway (`BW-1`, `128 × 147 mm`)**: `4` `IfcCableSegment` (`BUSBARSEGMENT`) at `z = [-360.0, -213.0] mm`, using 2 shared branches (`BW-AB` at `y = 3600.0 mm`, `BW-CD` at `y = 9000.0 mm`, `600 mm` / `2335 mm <= 2500 mm` from row centrelines) from West spine `x = 600 mm`; total length **`44,536.0 mm`** (`100%` under-floor). Supported by `38` `BuswaySupport` pedestals (`z = [-600.0, -360.0] mm`) at `<= 1400 mm` centres (`<= 1500 mm` max).
   - **Chilled Water (`CHW-1`, `168.3 mm` insulated OD)**: `7` `IfcPipeSegment` (`RIGIDSEGMENT`) at `z = [-579.15, -410.85] mm` (`z_center = -495.0 mm`), running directly along all 4 row centrelines (`y = 3000, 5935, 8400, 11335 mm`) plus the perimeter CRAH gallery (`y = 450 mm` out to `x = 25,830 mm`); total length **`104,713.4 mm`** (`100%` under-floor).
   - **Service Drops / Terminations**: `24` `IfcBuildingElementProxy` elements (`4` `CableTrayDrop`, `4` `BuswayTap`, `16` `CHW_Drop` seated directly on the `CHW-1` pipe crown at `z = [-410.85, -365.0] mm`).

### Verification Summary
- **Schema Gate**: `ifcopenshell.validate.validate(..., express_rules=True)` passed with **0 errors/warnings**.
- **Clash Gate**: Both `inspect_ifc` and an all-pairs `ifcopenshell.geom` 3D AABB check across all `312` solids found **0 hard clashes (`> 2.0 mm` overlap)**.
- **Connectivity & Physical Contact**: `CT-1` (`4/4`), `BW-1` (`4/4`), and `CHW-1` (`7/7`) each form single connected networks (`entry_dist_xy`: `38.5 mm` CT-1, `306.0 mm` BW-1, `0.0 mm` CHW-1). Max gap from `CableTrayDrop`, `BuswayTap`, and `BuswaySupport` to parent runs is **`0.000 mm`**; max lateral offset of all `16` `CHW_Drop`s from pipe crowns is **`0.247 mm`**.
- **Coverage & Compliance**:
  - Strict X row coverage (`centerline <= 2500 mm`): `CT-1` (`84.4%–92.5%`), `BW-1` (`81.1%–88.0%`), `CHW-1` (`81.8%–86.2%`) — all `>= 80%`.
  - Max `CHW-1` distance to any of the `16` CRAHs: **`0.00 mm`** (`<= 2500 mm`).
  - Minimum `CT-1` (+drops) to `BW-1` (+taps) separation on `>= 1` axis across all pairs: **`344.50 mm`** (`>= 300 mm`).
  - Clear height `[0, 2600] mm` has `0` MEP obstructions; `0` sprinkler standoff/NFPA 13 violations; `0` CHW piping in the `1800 mm` dedicated space above PDUs (`2369.85 mm` vertical clearance below PDU tops).