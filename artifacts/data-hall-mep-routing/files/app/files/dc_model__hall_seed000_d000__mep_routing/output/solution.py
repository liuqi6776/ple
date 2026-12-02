"""Self-contained IFC4 generator for Data Hall 1 (dc_model hall_seed000_d000).

Builds the architectural/structural/MEP background from the 7-sheet drawing set
(A-101, A-301, A-601, A-602, E-101, F-101, M-101) and routes CT-1, BW-1, CHW-1
clash-free and code-compliant.

Usage:
    python3 output/solution.py [output_ifc_path]
"""
import json
import math
import os
import sys
import numpy as np
import ifcopenshell
import ifcopenshell.api
import ifcopenshell.validate

OUT_PATH = (
    sys.argv[1]
    if len(sys.argv) > 1
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.ifc")
)

# ---------------------------------------------------------------------------
# 1. AUTHORITATIVE DRAWING LITERALS (mm)
# ---------------------------------------------------------------------------
ROOM_W = 27000.0
ROOM_D = 21000.0
CEILING_SOFFIT_Z = 3600.0
ACCESS_FLOOR_THK = 35.0
STRUCT_SLAB_TOP_Z = -900.0

# Structural columns: 600 x 600 mm, Z = [0, 3600]
COL_SIZE = 600.0
COL_GRIDS_X = [("A", 8400.0), ("B", 16800.0), ("C", 25200.0)]
COL_GRIDS_Y = [("1", 8400.0), ("2", 16800.0)]

# Cabinet rows: (row_letter, y_center, front_faces, west_bays, east_bays)
# West end starts at x = 1800.0 (Tile D); East end after Cross Aisle starts at x = 11400.0
ROW_SPECS = [
    ("A", 3000.0, "SOUTH",
     [("C1", 4), ("CU", 1), ("C1", 3), ("N1", 1), ("C1", 3), ("CU", 1)],
     [("C1", 6), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("B", 6000.0, "NORTH",
     [("C1", 4), ("CU", 1), ("C1", 5), ("N1", 2), ("CU", 1)],
     [("C1", 7), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("C", 8400.0, "SOUTH",
     [("C1", 3), ("CU", 1), ("C1", 6), ("GAP600", 2), ("CU", 1)],
     [("N1", 1), ("C1", 4), ("CU", 1), ("SP", 1), ("C1", 1), ("GAP600", 2), ("C1", 3)]),
    ("D", 11400.0, "NORTH",
     [("C1", 4), ("CU", 1), ("C1", 3), ("N1", 2), ("C1", 2), ("CU", 1)],
     [("C1", 7), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("E", 13800.0, "SOUTH",
     [("C1", 4), ("CU", 1), ("C1", 5), ("N1", 1), ("C1", 1), ("CU", 1)],
     [("C1", 6), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("F", 16800.0, "NORTH",
     [("C1", 4), ("CU", 1), ("C1", 5), ("GAP600", 2), ("CU", 1)],
     [("N1", 2), ("C1", 5), ("SP", 1), ("GAP600", 1), ("CU", 1), ("C1", 4)]),
]

BAY_WIDTHS = {"C1": 600.0, "N1": 800.0, "CU": 600.0, "SP": 600.0, "GAP600": 600.0}
CAB_DEPTH = 1200.0
CAB_HEIGHT = 2000.0

# Perimeter CRAHs: 1200 x 900 x 2000, facing NORTH, y in [0, 900]
PERIM_CRAHS = [
    ("CRAH-01", 600.0),
    ("CRAH-02", 9000.0),
    ("CRAH-03", 16800.0),
    ("CRAH-04", 25200.0),
]

# PDUs: 762 x 813 x 1959, front flush with served row front face, x = row_east + 1800
PDU_W = 762.0
PDU_D = 813.0
PDU_H = 1959.0
PDU_SPECS = [
    ("PDU-01", "A", 21000.0, 2400.0, "SOUTH"),
    ("PDU-02", "B", 21600.0, 6600.0 - PDU_D, "NORTH"),
    ("PDU-03", "C", 21200.0, 7800.0, "SOUTH"),
    ("PDU-04", "D", 21600.0, 12000.0 - PDU_D, "NORTH"),
    ("PDU-05", "E", 21000.0, 13200.0, "SOUTH"),
    ("PDU-06", "F", 22000.0, 17400.0 - PDU_D, "NORTH"),
]

# Cold-aisle containment: CAC-BC (y_c=7200) & CAC-DE (y_c=12600)
CAC_ROOF_W = 1400.0
CAC_ROOF_THK = 55.5
CAC_ROOF_BOT_Z = 2000.0
CAC_DOOR_THK = 60.0
CAC_DOOR_H = 2055.5
CAC_AISLES = [
    ("CAC-BC", 7200.0),
    ("CAC-DE", 12600.0),
]
CAC_SPANS_X = [(1800.0, 10200.0), (11400.0, 19800.0)]
CAC_DOOR_XS = [1740.0, 10200.0, 11340.0, 19800.0]

# Sprinkler heads
CEILING_DEFLECTOR_Z = 3575.0
IN_AISLE_DEFLECTOR_Z = 1890.0
SPRINKLER_XS = [1500.0 + 3000.0 * i for i in range(9)]
SPRINKLER_YS = [1500.0 + 3000.0 * j for j in range(7)]
IN_AISLE_HEAD_XS = [
    2300.0, 2300.0 + 7400.0 / 3.0, 2300.0 + 14800.0 / 3.0, 9700.0,
    11900.0, 11900.0 + 7400.0 / 3.0, 11900.0 + 14800.0 / 3.0, 19300.0,
]

# Service entry: (0, 9900)
ENTRY_X = 0.0
ENTRY_Y = 9900.0

# Pathway section dimensions (mm)
CT_W, CT_H = 683.0, 127.0
BW_W, BW_H = 128.0, 147.0
CHW_OD = 168.3  # DN100 insulated OD per M-101 Note 4

# ---------------------------------------------------------------------------
# 2. IFC HELPERS
# ---------------------------------------------------------------------------
def make_rect_extrusion(model, body_ctx, w, d, h):
    """2D rectangle profile centered at (0,0) extruded +Z by h (mm)."""
    pts_2d = [(-w / 2.0, -d / 2.0), (w / 2.0, -d / 2.0), (w / 2.0, d / 2.0), (-w / 2.0, d / 2.0), (-w / 2.0, -d / 2.0)]
    ifc_pts = [model.createIfcCartesianPoint((float(x), float(y))) for x, y in pts_2d]
    poly = model.createIfcPolyline(ifc_pts)
    profile = model.createIfcArbitraryClosedProfileDef("AREA", None, poly)
    pos = model.createIfcAxis2Placement3D(
        model.createIfcCartesianPoint((0.0, 0.0, 0.0)),
        model.createIfcDirection((0.0, 0.0, 1.0)),
        model.createIfcDirection((1.0, 0.0, 0.0)),
    )
    solid = model.createIfcExtrudedAreaSolid(
        profile, pos, model.createIfcDirection((0.0, 0.0, 1.0)), float(h)
    )
    rep = model.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])
    return model.createIfcProductDefinitionShape(None, None, [rep])


def make_circle_extrusion(model, body_ctx, radius, length):
    """2D circle profile centered at (0,0) extruded +Z by length (mm)."""
    pos2d = model.createIfcAxis2Placement2D(
        model.createIfcCartesianPoint((0.0, 0.0)),
        model.createIfcDirection((1.0, 0.0)),
    )
    profile = model.createIfcCircleProfileDef("AREA", None, pos2d, float(radius))
    pos3d = model.createIfcAxis2Placement3D(
        model.createIfcCartesianPoint((0.0, 0.0, 0.0)),
        model.createIfcDirection((0.0, 0.0, 1.0)),
        model.createIfcDirection((1.0, 0.0, 0.0)),
    )
    solid = model.createIfcExtrudedAreaSolid(
        profile, pos3d, model.createIfcDirection((0.0, 0.0, 1.0)), float(length)
    )
    rep = model.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])
    return model.createIfcProductDefinitionShape(None, None, [rep])


def place_entity(model, product, cx_mm, cy_mm, z_mm, rot_z_deg=0.0):
    """Place product using 4x4 matrix with translations in METRES."""
    th = math.radians(rot_z_deg)
    c, s = math.cos(th), math.sin(th)
    mat = np.array([
        [c, -s, 0.0, cx_mm / 1000.0],
        [s,  c, 0.0, cy_mm / 1000.0],
        [0.0, 0.0, 1.0, z_mm / 1000.0],
        [0.0, 0.0, 0.0, 1.0],
    ], dtype=float)
    ifcopenshell.api.run("geometry.edit_object_placement", model, product=product, matrix=mat)


def add_pset(model, product, pset_name, props):
    pset = ifcopenshell.api.run("pset.add_pset", model, product=product, name=pset_name)
    ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties=props)


def facing_to_rot_z(facing):
    # Local +Y is front: NORTH = 0 deg, SOUTH = 180 deg
    return 0.0 if facing == "NORTH" else 180.0


def add_axis_segment(model, storey, body_ctx, ifc_class, predefined_type, obj_type, name,
                     p1, p2, w_mm, h_mm, is_round=False, pset_name=None, pset_props=None):
    """Create an axis-aligned straight MEP segment from p1 to p2 (mm)."""
    x1, y1, z1 = p1
    x2, y2, z2 = p2
    dx, dy, dz = x2 - x1, y2 - y1, z2 - z1
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    assert length > 1e-3, f"Zero-length segment {name}"

    el = ifcopenshell.api.run(
        "root.create_entity", model,
        ifc_class=ifc_class, predefined_type=predefined_type, name=name
    )
    el.ObjectType = obj_type
    ifcopenshell.api.run("spatial.assign_container", model, products=[el], relating_structure=storey)

    if is_round:
        el.Representation = make_circle_extrusion(model, body_ctx, w_mm / 2.0, length)
    else:
        el.Representation = make_rect_extrusion(model, body_ctx, w_mm, h_mm, length)

    # Orient local +Z along segment direction (dx, dy, dz)/length
    uz = np.array([dx, dy, dz], dtype=float) / length
    if abs(uz[2]) < 0.99:
        # Horizontal segment: local Y = world +Z (height), local X = uy x uz
        uy = np.array([0.0, 0.0, 1.0])
        ux = np.cross(uy, uz)
        ux /= np.linalg.norm(ux)
    else:
        ux = np.array([1.0, 0.0, 0.0])
        uy = np.cross(uz, ux)
        uy /= np.linalg.norm(uy)

    mat = np.eye(4)
    mat[:3, 0] = ux
    mat[:3, 1] = uy
    mat[:3, 2] = uz
    mat[:3, 3] = [x1 / 1000.0, y1 / 1000.0, z1 / 1000.0]
    ifcopenshell.api.run("geometry.edit_object_placement", model, product=el, matrix=mat)

    if pset_name and pset_props:
        add_pset(model, el, pset_name, pset_props)
    return el, length


# ---------------------------------------------------------------------------
# 3. BUILD MODEL
# ---------------------------------------------------------------------------
def build_model():
    model = ifcopenshell.api.run("project.create_file", version="IFC4")
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject", name="Meridian Data Center - Data Hall 1")
    project.LongName = "MDC-2026-014"
    ifcopenshell.api.run("unit.assign_unit", model, length={"is_metric": True, "raw": "MILLIMETRE"})

    ctx = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    body_ctx = ifcopenshell.api.run(
        "context.add_context", model,
        context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx
    )

    site = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSite", name="Meridian Data Center")
    bldg = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuilding", name="Phase 1")
    storey = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuildingStorey", name="Data Hall 1")
    storey.Elevation = 0.0

    ifcopenshell.api.run("aggregate.assign_object", model, products=[site], relating_object=project)
    ifcopenshell.api.run("aggregate.assign_object", model, products=[bldg], relating_object=site)
    ifcopenshell.api.run("aggregate.assign_object", model, products=[storey], relating_object=bldg)

    # --- Slabs ---
    for s_name, s_type, s_obj, z0, thk in [
        ("StructuralSlab", "BASESLAB", "StructuralSlab", -1100.0, 200.0),
        ("AccessFloor", "FLOOR", "AccessFloor", -35.0, 35.0),
        ("CeilingSlab", "ROOF", "CeilingSlab", 3600.0, 200.0),
    ]:
        slab = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSlab", predefined_type=s_type, name=s_name)
        slab.ObjectType = s_obj
        ifcopenshell.api.run("spatial.assign_container", model, products=[slab], relating_structure=storey)
        slab.Representation = make_rect_extrusion(model, body_ctx, ROOM_W, ROOM_D, thk)
        place_entity(model, slab, ROOM_W / 2.0, ROOM_D / 2.0, z0, 0.0)

    # --- Structural Columns ---
    for gx_name, gx in COL_GRIDS_X:
        for gy_name, gy in COL_GRIDS_Y:
            col = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcColumn", predefined_type="COLUMN", name=f"COL-{gx_name}{gy_name}")
            col.ObjectType = "StructuralColumn"
            ifcopenshell.api.run("spatial.assign_container", model, products=[col], relating_structure=storey)
            col.Representation = make_rect_extrusion(model, body_ctx, COL_SIZE, COL_SIZE, CEILING_SOFFIT_Z)
            place_entity(model, col, gx, gy, 0.0, 0.0)
            add_pset(model, col, "Pset_DCM_Column", {
                "GridRef": f"{gx_name}{gy_name}", "Width_mm": COL_SIZE, "Depth_mm": COL_SIZE, "Height_mm": CEILING_SOFFIT_Z
            })

    # --- Racks & In-Row CRAHs ---
    row_extents = {}
    for row_letter, yc, facing, west_bays, east_bays in ROW_SPECS:
        rot = facing_to_rot_z(facing)
        rack_idx = 1
        crah_idx = 1
        x_min_row = 1800.0
        x_max_row = 1800.0

        for x_start, bays in [(1800.0, west_bays), (11400.0, east_bays)]:
            x = x_start
            for btype, count in bays:
                bw = BAY_WIDTHS[btype]
                for _ in range(count):
                    cx = x + bw / 2.0
                    if btype in ("C1", "N1"):
                        tag = f"RACK-{row_letter}{rack_idx:02d}"
                        rack_idx += 1
                        rk = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcFurniture", predefined_type="USERDEFINED", name=tag)
                        rk.ObjectType = "Rack"
                        ifcopenshell.api.run("spatial.assign_container", model, products=[rk], relating_structure=storey)
                        rk.Representation = make_rect_extrusion(model, body_ctx, bw, CAB_DEPTH, CAB_HEIGHT)
                        place_entity(model, rk, cx, yc, 0.0, rot)
                        add_pset(model, rk, "Pset_DCM_Rack", {
                            "Tag": tag, "Row": row_letter, "CabinetType": btype,
                            "Width_mm": bw, "Depth_mm": CAB_DEPTH, "Height_mm": CAB_HEIGHT,
                            "RU": 42, "Power_kW": 8.0, "Load_kg": 1363.0, "FrontFaces": facing,
                        })
                    elif btype == "CU":
                        tag = f"CRAH-{row_letter}{crah_idx:02d}"
                        crah_idx += 1
                        cu = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcUnitaryEquipment", predefined_type="AIRHANDLER", name=tag)
                        cu.ObjectType = "CRAH"
                        ifcopenshell.api.run("spatial.assign_container", model, products=[cu], relating_structure=storey)
                        cu.Representation = make_rect_extrusion(model, body_ctx, bw, CAB_DEPTH, CAB_HEIGHT)
                        place_entity(model, cu, cx, yc, 0.0, rot)
                        add_pset(model, cu, "Pset_DCM_CRAH", {
                            "Tag": tag, "Placement": "IN-ROW", "Capacity_kW": 50.0,
                            "Airflow_m3h": 9000.0, "FrontFaces": facing, "Service": "CHILLED WATER, DN50",
                        })
                    x += bw
            x_max_row = max(x_max_row, x)
        row_extents[row_letter] = (x_min_row, x_max_row, yc)

    # --- Perimeter CRAHs ---
    for tag, x0 in PERIM_CRAHS:
        cu = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcUnitaryEquipment", predefined_type="AIRHANDLER", name=tag)
        cu.ObjectType = "CRAH"
        ifcopenshell.api.run("spatial.assign_container", model, products=[cu], relating_structure=storey)
        cu.Representation = make_rect_extrusion(model, body_ctx, 1200.0, 900.0, 2000.0)
        place_entity(model, cu, x0 + 600.0, 450.0, 0.0, 0.0)
        add_pset(model, cu, "Pset_DCM_CRAH", {
            "Tag": tag, "Placement": "PERIMETER", "Capacity_kW": 100.0,
            "Airflow_m3h": 20000.0, "FrontFaces": "NORTH", "Service": "CHILLED WATER, DN100",
        })

    # --- PDUs ---
    for tag, srow, x0, y0, facing in PDU_SPECS:
        pdu = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcElectricDistributionBoard", predefined_type="DISTRIBUTIONBOARD", name=tag)
        pdu.ObjectType = "PDU"
        ifcopenshell.api.run("spatial.assign_container", model, products=[pdu], relating_structure=storey)
        pdu.Representation = make_rect_extrusion(model, body_ctx, PDU_W, PDU_D, PDU_H)
        place_entity(model, pdu, x0 + PDU_W / 2.0, y0 + PDU_D / 2.0, 0.0, facing_to_rot_z(facing))
        add_pset(model, pdu, "Pset_DCM_PDU", {
            "Tag": tag, "ServesRow": srow, "Rating_kVA": 225.0,
            "FrontFaces": facing, "WorkingSpace_mm": 900.0, "DedicatedSpaceHeight_mm": 1800.0,
        })

    # --- Cold-Aisle Containment (Roofs + End Doors) ---
    for cac_tag, yc in CAC_AISLES:
        for idx, (x0, x1) in enumerate(CAC_SPANS_X, 1):
            rf = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcCovering", predefined_type="CEILING", name=f"{cac_tag}-ROOF-{idx}")
            rf.ObjectType = "ContainmentRoof"
            ifcopenshell.api.run("spatial.assign_container", model, products=[rf], relating_structure=storey)
            rf.Representation = make_rect_extrusion(model, body_ctx, x1 - x0, CAC_ROOF_W, CAC_ROOF_THK)
            place_entity(model, rf, (x0 + x1) / 2.0, yc, CAC_ROOF_BOT_Z, 0.0)
            add_pset(model, rf, "Pset_DCM_Containment", {"Tag": cac_tag, "Component": "Roof"})

        for idx, dx0 in enumerate(CAC_DOOR_XS, 1):
            dr = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcDoor", predefined_type="DOOR", name=f"{cac_tag}-DOOR-{idx}")
            dr.ObjectType = "ContainmentDoor"
            ifcopenshell.api.run("spatial.assign_container", model, products=[dr], relating_structure=storey)
            dr.Representation = make_rect_extrusion(model, body_ctx, CAC_DOOR_THK, CAC_ROOF_W, CAC_DOOR_H)
            place_entity(model, dr, dx0 + CAC_DOOR_THK / 2.0, yc, 0.0, 0.0)
            add_pset(model, dr, "Pset_DCM_Containment", {"Tag": cac_tag, "Component": "EndDoor"})

    # --- Sprinkler Heads (63 Ceiling + 16 In-Aisle) ---
    sp_idx = 1
    for sy in SPRINKLER_YS:
        for sx in SPRINKLER_XS:
            ax, ay = sx, sy
            if abs(sx - 16500.0) < 1.0 and abs(sy - 16500.0) < 1.0:
                ax, ay = 16420.0, 16420.0
            elif abs(sx - 25500.0) < 1.0 and abs(sy - 16500.0) < 1.0:
                ax, ay = 25500.0, 16400.0
            sp = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcFireSuppressionTerminal", predefined_type="SPRINKLER", name=f"SP-CEIL-{sp_idx:02d}")
            sp.ObjectType = "SprinklerHead"
            ifcopenshell.api.run("spatial.assign_container", model, products=[sp], relating_structure=storey)
            sp.Representation = make_circle_extrusion(model, body_ctx, 40.0, CEILING_SOFFIT_Z - CEILING_DEFLECTOR_Z)
            place_entity(model, sp, ax, ay, CEILING_DEFLECTOR_Z, 0.0)
            add_pset(model, sp, "Pset_DCM_Sprinkler", {
                "Tag": f"SP-CEIL-{sp_idx:02d}", "MountType": "CEILING",
                "DeflectorElevation_mm": CEILING_DEFLECTOR_Z, "Standoff_mm": 460.0,
            })
            sp_idx += 1

    ia_idx = 1
    for cac_tag, yc in CAC_AISLES:
        for hx in IN_AISLE_HEAD_XS:
            sp = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcFireSuppressionTerminal", predefined_type="SPRINKLER", name=f"SP-AISLE-{ia_idx:02d}")
            sp.ObjectType = "SprinklerHead"
            ifcopenshell.api.run("spatial.assign_container", model, products=[sp], relating_structure=storey)
            sp.Representation = make_circle_extrusion(model, body_ctx, 35.0, CAC_ROOF_BOT_Z - IN_AISLE_DEFLECTOR_Z)
            place_entity(model, sp, hx, yc, IN_AISLE_DEFLECTOR_Z, 0.0)
            add_pset(model, sp, "Pset_DCM_Sprinkler", {
                "Tag": f"SP-AISLE-{ia_idx:02d}", "MountType": "IN-AISLE",
                "DeflectorElevation_mm": IN_AISLE_DEFLECTOR_Z, "Standoff_mm": 460.0,
            })
            ia_idx += 1

    # -----------------------------------------------------------------------
    # 4. MEP ROUTING (CT-1 under-floor, BW-1 overhead tier 1, CHW-1 overhead tier 2)
    # -----------------------------------------------------------------------
    # 4a. Telecom Cable Tray (CT-1) at Z_center = -200.0 (under-floor plenum [-263.5, -136.5])
    ct_z = -200.0
    ct_half = CT_W / 2.0
    ct_segs = [
        ((ENTRY_X, ENTRY_Y, ct_z), (1200.0 - ct_half, ENTRY_Y, ct_z)),
        ((1200.0, 3000.0 - ct_half, ct_z), (1200.0, 16800.0 + ct_half, ct_z)),
    ]
    for r_let in ["A", "B", "C", "D", "E", "F"]:
        _, x_max, yc = row_extents[r_let]
        ct_segs.append(((1200.0 + ct_half, yc, ct_z), (x_max - 2000.0, yc, ct_z)))

    for i, (p1, p2) in enumerate(ct_segs, 1):
        add_axis_segment(
            model, storey, body_ctx,
            "IfcCableCarrierSegment", "CABLETRAYSEGMENT", "CableTray", f"CT-1-{i:02d}",
            p1, p2, CT_W, CT_H, is_round=False,
            pset_name="Pset_DCM_RouteSegment",
            pset_props={"Service": "TELECOM", "Tag": "CT-1", "Zone": "UNDERFLOOR", "Elevation_mm": ct_z},
        )

    # 4b. Power Busway (BW-1) at Z_center = 2680.0 (overhead [2606.5, 2753.5])
    bw_z = 2680.0
    bw_half = BW_W / 2.0
    bw_ys = {"A": 3000.0, "B": 6000.0, "C": 7950.0, "D": 11400.0, "E": 13800.0, "F": 16350.0}
    bw_segs = [
        ((ENTRY_X, ENTRY_Y, bw_z), (1200.0 - bw_half, ENTRY_Y, bw_z)),
        ((1200.0, 3000.0 - bw_half, bw_z), (1200.0, 16350.0 + bw_half, bw_z)),
    ]
    for r_let in ["A", "B", "C", "D", "E", "F"]:
        _, x_max, _ = row_extents[r_let]
        bw_segs.append(((1200.0 + bw_half, bw_ys[r_let], bw_z), (x_max - 2000.0, bw_ys[r_let], bw_z)))

    for i, (p1, p2) in enumerate(bw_segs, 1):
        add_axis_segment(
            model, storey, body_ctx,
            "IfcCableSegment", "BUSBARSEGMENT", "Busway", f"BW-1-{i:02d}",
            p1, p2, BW_W, BW_H, is_round=False,
            pset_name="Pset_DCM_RouteSegment",
            pset_props={"Service": "POWER", "Tag": "BW-1", "Zone": "OVERHEAD", "Elevation_mm": bw_z},
        )

    # 4c. Chilled-Water Pipe (CHW-1) at Z_center = 2950.0 (overhead [2865.85, 3034.15])
    chw_z = 2950.0
    chw_half = CHW_OD / 2.0
    chw_segs = [
        ((ENTRY_X, ENTRY_Y, chw_z), (1200.0 - chw_half, ENTRY_Y, chw_z)),
        ((1200.0, 1500.0 - chw_half, chw_z), (1200.0, 16350.0 + chw_half, chw_z)),
        ((1200.0 + chw_half, 1500.0, chw_z), (24000.0, 1500.0, chw_z)),  # Perimeter CRAH-01..04 header
    ]
    for r_let in ["A", "B", "C", "D", "E", "F"]:
        _, x_max, _ = row_extents[r_let]
        chw_segs.append(((1200.0 + chw_half, bw_ys[r_let], chw_z), (x_max - 2000.0, bw_ys[r_let], chw_z)))

    for i, (p1, p2) in enumerate(chw_segs, 1):
        add_axis_segment(
            model, storey, body_ctx,
            "IfcPipeSegment", "RIGIDSEGMENT", "CHWPipe", f"CHW-1-{i:02d}",
            p1, p2, CHW_OD, CHW_OD, is_round=True,
            pset_name="Pset_DCM_RouteSegment",
            pset_props={
                "Service": "CHILLED_WATER", "Tag": "CHW-1", "Zone": "OVERHEAD",
                "Elevation_mm": chw_z, "BareOD_mm": 114.3, "InsulatedOD_mm": CHW_OD,
            },
        )

    os.makedirs(os.path.dirname(os.path.abspath(OUT_PATH)), exist_ok=True)
    model.write(OUT_PATH)

    # Optional drawing-note reconciliation log
    rec_path = os.path.join(os.path.dirname(os.path.abspath(OUT_PATH)), "reconciliation.json")
    rec = {
        "project": "MDC-2026-014",
        "sheets_reconciled": ["A-101", "A-301", "A-601", "A-602", "E-101", "F-101", "M-101"],
        "notes": {
            "room_mm": [ROOM_W, ROOM_D, CEILING_SOFFIT_Z],
            "access_floor_mm": [-35.0, 0.0],
            "underfloor_zone_mm": [-900.0, -55.0],
            "clear_height_mm": [0.0, 2600.0],
            "overhead_zone_mm": [2600.0, 3115.0],
            "sprinkler_deflector_ceiling_mm": CEILING_DEFLECTOR_Z,
            "sprinkler_standoff_mm": 460.0,
            "tray_busway_min_separation_mm": 300.0,
            "chw_insulated_od_mm": CHW_OD,
            "pdu_dedicated_space_above_top_mm": 1800.0,
        },
        "routing_summary": {
            "CT-1_zone": "UNDERFLOOR (Z=-200 mm)",
            "BW-1_zone": "OVERHEAD (Z=2680 mm)",
            "CHW-1_zone": "OVERHEAD (Z=2950 mm)",
        },
    }
    with open(rec_path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2)


if __name__ == "__main__":
    build_model()
