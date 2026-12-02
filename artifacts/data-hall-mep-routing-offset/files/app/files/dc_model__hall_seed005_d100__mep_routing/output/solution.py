"""Coordinated IFC4 Data Hall Model & Under-Floor MEP Routing (dc_model hall_seed005_d100).

Builds the complete data hall background (access floor, 8 structural columns,
94 server/distributor racks, 16 CRAHs, 4 PDUs, CAC-BC containment, 104 sprinkler
heads) and routes all three MEP services (CT-1 telecom cable tray, BW-1 power
busway + supports, CHW-1 insulated chilled-water pipe) in the 545 mm under-floor
plenum (-600 mm to -55 mm) per A-602 Detail 4 ("NO OVERHEAD PATHWAY ZONE IN THIS
HALL") and A-301 Note 3 (20 mm clear below -35 mm access floor panel).

Writes IFC4 to sys.argv[1] (default: output/model.ifc) and reconciliation.json
next to it.
"""
import json
import math
import os
import sys
import numpy as np
import ifcopenshell
import ifcopenshell.api


def make_matrix(x_mm: float, y_mm: float, z_mm: float, yaw_rad: float = 0.0) -> np.ndarray:
    """Return 4x4 placement matrix with translations in METRES for ifcopenshell.api."""
    m = np.eye(4, dtype=float)
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    m[0, 0] = c
    m[0, 1] = -s
    m[1, 0] = s
    m[1, 1] = c
    m[0, 3] = x_mm / 1000.0
    m[1, 3] = y_mm / 1000.0
    m[2, 3] = z_mm / 1000.0
    return m


def facing_yaw(direction: str) -> float:
    """Canonical local +Y = NORTH (0 rad); SOUTH = pi."""
    return 0.0 if direction.upper() == "NORTH" else math.pi


def add_pset(f, product, name: str, props: dict) -> None:
    pset = ifcopenshell.api.run("pset.add_pset", f, product=product, name=name)
    ifcopenshell.api.run("pset.edit_pset", f, pset=pset, properties=props)


def create_box(
    f,
    body_ctx,
    storey,
    ifc_class: str,
    name: str,
    cx_mm: float,
    cy_mm: float,
    z_bot_mm: float,
    wx_mm: float,
    dy_mm: float,
    hz_mm: float,
    yaw_rad: float = 0.0,
    predefined_type: str | None = None,
    object_type: str | None = None,
):
    elem = ifcopenshell.api.run("root.create_entity", f, ifc_class=ifc_class, name=name)
    if predefined_type is not None:
        elem.PredefinedType = predefined_type
    if object_type is not None:
        elem.ObjectType = object_type
    ifcopenshell.api.run("spatial.assign_container", f, relating_structure=storey, products=[elem])
    ifcopenshell.api.run(
        "geometry.edit_object_placement",
        f,
        product=elem,
        matrix=make_matrix(cx_mm, cy_mm, z_bot_mm, yaw_rad),
    )
    prof = f.createIfcRectangleProfileDef(
        "AREA",
        None,
        f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))),
        float(wx_mm),
        float(dy_mm),
    )
    solid = f.createIfcExtrudedAreaSolid(
        prof,
        f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        f.createIfcDirection((0.0, 0.0, 1.0)),
        float(hz_mm),
    )
    rep = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])
    ifcopenshell.api.run("geometry.assign_representation", f, product=elem, representation=rep)
    return elem


def create_cylinder_z(
    f,
    body_ctx,
    storey,
    ifc_class: str,
    name: str,
    cx_mm: float,
    cy_mm: float,
    z_bot_mm: float,
    radius_mm: float,
    hz_mm: float,
    predefined_type: str | None = None,
    object_type: str | None = None,
):
    elem = ifcopenshell.api.run("root.create_entity", f, ifc_class=ifc_class, name=name)
    if predefined_type is not None:
        elem.PredefinedType = predefined_type
    if object_type is not None:
        elem.ObjectType = object_type
    ifcopenshell.api.run("spatial.assign_container", f, relating_structure=storey, products=[elem])
    ifcopenshell.api.run(
        "geometry.edit_object_placement",
        f,
        product=elem,
        matrix=make_matrix(cx_mm, cy_mm, z_bot_mm, 0.0),
    )
    prof = f.createIfcCircleProfileDef(
        "AREA",
        None,
        f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))),
        float(radius_mm),
    )
    solid = f.createIfcExtrudedAreaSolid(
        prof,
        f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        f.createIfcDirection((0.0, 0.0, 1.0)),
        float(hz_mm),
    )
    rep = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])
    ifcopenshell.api.run("geometry.assign_representation", f, product=elem, representation=rep)
    return elem


def create_pipe_segment(
    f,
    body_ctx,
    storey,
    name: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    z_center: float,
    od_mm: float,
):
    """Axis-aligned horizontal pipe segment extruded along local +Z."""
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    assert length > 1e-3
    m = np.eye(4, dtype=float)
    if abs(dx) >= abs(dy):
        sx = 1.0 if dx > 0 else -1.0
        m[:3, :3] = np.array([[0.0, 0.0, sx], [0.0, 1.0, 0.0], [-sx, 0.0, 0.0]])
    else:
        sy = 1.0 if dy > 0 else -1.0
        m[:3, :3] = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, sy], [0.0, -sy, 0.0]])
    m[0, 3] = x1 / 1000.0
    m[1, 3] = y1 / 1000.0
    m[2, 3] = z_center / 1000.0

    elem = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcPipeSegment", name=name)
    elem.PredefinedType = "RIGIDSEGMENT"
    elem.ObjectType = "CHW-1"
    ifcopenshell.api.run("spatial.assign_container", f, relating_structure=storey, products=[elem])
    ifcopenshell.api.run("geometry.edit_object_placement", f, product=elem, matrix=m)
    prof = f.createIfcCircleProfileDef(
        "AREA",
        None,
        f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))),
        float(od_mm / 2.0),
    )
    solid = f.createIfcExtrudedAreaSolid(
        prof,
        f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        f.createIfcDirection((0.0, 0.0, 1.0)),
        float(length),
    )
    rep = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])
    ifcopenshell.api.run("geometry.assign_representation", f, product=elem, representation=rep)
    return elem, length


def build_model(out_path: str) -> None:
    f = ifcopenshell.api.run("project.create_file", version="IFC4")
    proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="Meridian Data Center - Data Hall 1")
    ifcopenshell.api.run("unit.assign_unit", f, length={"is_metric": True, "raw": "MILLIMETRES"})
    ctx = ifcopenshell.api.run("context.add_context", f, context_type="Model")
    body_ctx = ifcopenshell.api.run(
        "context.add_context",
        f,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=ctx,
    )

    site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite", name="Meridian Campus")
    bldg = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Data Hall 1")
    storey = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Level 0")
    storey.Elevation = 0.0
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=proj, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=site, products=[bldg])
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=bldg, products=[storey])

    # 1. ACCESS FLOOR (35 mm panel, top at +-0, z=[-35, 0], following room polygon)
    room_poly = [
        (0.0, 0.0),
        (27000.0, 0.0),
        (27000.0, 15600.0),
        (18600.0, 15600.0),
        (18600.0, 24000.0),
        (0.0, 24000.0),
        (0.0, 0.0),
    ]
    floor = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSlab", name="ACCESS-FLOOR-01")
    floor.PredefinedType = "FLOOR"
    floor.ObjectType = "AccessFloor"
    ifcopenshell.api.run("spatial.assign_container", f, relating_structure=storey, products=[floor])
    ifcopenshell.api.run("geometry.edit_object_placement", f, product=floor, matrix=make_matrix(0.0, 0.0, -35.0))
    pts_2d = [f.createIfcCartesianPoint((float(x), float(y))) for x, y in room_poly]
    poly = f.createIfcPolyline(pts_2d)
    prof_fl = f.createIfcArbitraryClosedProfileDef("AREA", None, poly)
    solid_fl = f.createIfcExtrudedAreaSolid(
        prof_fl,
        f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        f.createIfcDirection((0.0, 0.0, 1.0)),
        35.0,
    )
    rep_fl = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid_fl])
    ifcopenshell.api.run("geometry.assign_representation", f, product=floor, representation=rep_fl)
    add_pset(f, floor, "Pset_DCM_AccessFloor", {
        "Thickness_mm": 35.0,
        "TopElevation_mm": 0.0,
        "TilePitch_mm": 600.0,
        "SlabTop_mm": -600.0,
    })

    # 2. STRUCTURAL COLUMNS (8 columns, 600x600, z=[0, 3050])
    grid_x = {"A": 7050.0, "B": 14250.0, "C": 21450.0}
    grid_y = {"1": 7050.0, "2": 14250.0, "3": 21450.0}
    for gx_name, gx in grid_x.items():
        for gy_name, gy in grid_y.items():
            if gx_name == "C" and gy_name == "3":
                continue  # Notched-out corner
            tag = f"COL-{gx_name}{gy_name}"
            col = create_box(
                f, body_ctx, storey, "IfcColumn", tag,
                gx, gy, 0.0, 600.0, 600.0, 3050.0,
                predefined_type="COLUMN", object_type="Column",
            )
            add_pset(f, col, "Pset_DCM_Column", {
                "Tag": tag, "GridRef": f"{gx_name}{gy_name}",
                "Width_mm": 600.0, "Depth_mm": 600.0, "Height_mm": 3050.0,
            })

    # 3. CABINET ROWS A-D (94 racks + 12 in-row CRAHs)
    # Per A-101 Note 5: Cross aisle (CA) east edge is COMMON to every row at x = 12600.0 mm;
    # west edge steps with the bays (A: 11000, B: 11200, C: 10800, D: 11200 -> CA = 1600, 1400, 1800, 1400 mm).
    CA_EAST_X = 12600.0
    row_specs = [
        ("A", 3000.0, 1200.0, "SOUTH", [("C1",4),("CU",1),("C1",4),("N1",1),("C1",4),("CU",1),("CA",1),("C1",7),("SP",1),("CU",1),("C1",6)]),
        ("B", 5935.0, 1070.0, "NORTH", [("C2",4),("CU",1),("C2",3),("GAP",2),("C2",2),("N2",2),("CU",1),("CA",1),("C2",2),("GAP",2),("C2",3),("CU",1),("SP",1),("C2",5),("GAP",2)]),
        ("C", 8400.0, 1200.0, "SOUTH", [("C1",4),("CU",1),("C1",3),("GAP",2),("C1",2),("CU",1),("C1",2),("CA",1),("N1",1),("GAP",2),("C1",4),("SP",1),("CU",1),("C1",4),("GAP",2)]),
        ("D", 11335.0, 1070.0, "NORTH", [("C2",5),("CU",1),("C2",3),("N2",2),("C2",3),("CU",1),("CA",1),("C2",8),("SP",1),("CU",1),("C2",6)]),
    ]
    bay_w = {"C1": 600.0, "C2": 600.0, "N1": 800.0, "N2": 800.0, "CU": 600.0, "SP": 600.0, "GAP": 600.0}

    crah_positions = []  # (tag, cx, cy, w, d)
    for rname, cy, depth, facing, seq in row_specs:
        x = 1800.0
        rack_idx = 0
        crah_idx = 0
        yaw = facing_yaw(facing)
        for btype, count in seq:
            for _ in range(count):
                if btype == "CA":
                    x = CA_EAST_X
                    continue
                w = bay_w[btype]
                cx = x + w / 2.0
                if btype in ("C1", "C2", "N1", "N2"):
                    rack_idx += 1
                    tag = f"RACK-{rname}{rack_idx:02d}"
                    rack = create_box(
                        f, body_ctx, storey, "IfcFurniture", tag,
                        cx, cy, 0.0, w, depth, 2000.0, yaw_rad=yaw,
                        predefined_type="USERDEFINED", object_type="Rack",
                    )
                    add_pset(f, rack, "Pset_DCM_Rack", {
                        "Tag": tag, "Row": rname, "CabinetType": btype,
                        "Width_mm": w, "Depth_mm": depth, "Height_mm": 2000.0,
                        "RU": 42, "FrontFaces": facing, "Power_kW": 8.0, "Load_kg": 1363.0,
                    })
                elif btype == "CU":
                    crah_idx += 1
                    tag = f"CRAH-{rname}{crah_idx:02d}"
                    crah = create_box(
                        f, body_ctx, storey, "IfcUnitaryEquipment", tag,
                        cx, cy, 0.0, w, depth, 2000.0, yaw_rad=yaw,
                        predefined_type="AIRHANDLER", object_type="CRAH",
                    )
                    add_pset(f, crah, "Pset_DCM_CRAH", {
                        "Tag": tag, "Placement": "IN-ROW", "Row": rname,
                        "Width_mm": w, "Depth_mm": depth, "Height_mm": 2000.0,
                        "Capacity_kW": 50.0, "Airflow_m3h": 9000.0,
                        "FrontFaces": facing, "BranchSize": "DN50",
                    })
                    crah_positions.append((tag, cx, cy, w, depth))
                x += w

    # 4. PERIMETER CRAHs (CRAH-01..CRAH-04, 1200x900x2000, y=[0, 900], NORTH)
    for tag, x0 in [("CRAH-01", 600.0), ("CRAH-02", 9000.0), ("CRAH-03", 16800.0), ("CRAH-04", 25200.0)]:
        cx, cy = x0 + 600.0, 450.0
        crah = create_box(
            f, body_ctx, storey, "IfcUnitaryEquipment", tag,
            cx, cy, 0.0, 1200.0, 900.0, 2000.0, yaw_rad=facing_yaw("NORTH"),
            predefined_type="AIRHANDLER", object_type="CRAH",
        )
        add_pset(f, crah, "Pset_DCM_CRAH", {
            "Tag": tag, "Placement": "PERIMETER", "Row": "PERIMETER",
            "Width_mm": 1200.0, "Depth_mm": 900.0, "Height_mm": 2000.0,
            "Capacity_kW": 100.0, "Airflow_m3h": 20000.0,
            "FrontFaces": "NORTH", "BranchSize": "DN100",
        })
        crah_positions.append((tag, cx, cy, 1200.0, 900.0))

    # 5. PDUs (PDU-01..PDU-04, 762x813x1959, front flush with served row front face)
    pdu_specs = [
        ("PDU-01", "A", "AN05", 23400.0, 2400.0 + 406.5, "SOUTH"),
        ("PDU-02", "B", "AM10", 22800.0, 6470.0 - 406.5, "NORTH"),
        ("PDU-03", "C", "AL14", 22200.0, 7800.0 + 406.5, "SOUTH"),
        ("PDU-04", "D", "AO19", 24000.0, 11870.0 - 406.5, "NORTH"),
    ]
    for tag, srow, tile, x0, cy, facing in pdu_specs:
        cx = x0 + 762.0 / 2.0
        pdu = create_box(
            f, body_ctx, storey, "IfcElectricDistributionBoard", tag,
            cx, cy, 0.0, 762.0, 813.0, 1959.0, yaw_rad=facing_yaw(facing),
            predefined_type="DISTRIBUTIONBOARD", object_type="PDU",
        )
        add_pset(f, pdu, "Pset_DCM_PDU", {
            "Tag": tag, "ServesRow": srow, "Tile": tile,
            "Width_mm": 762.0, "Depth_mm": 813.0, "Height_mm": 1959.0,
            "Rating_kVA": 225.0, "FrontFaces": facing, "WorkingSpace_mm": 900.0,
            "DedicatedSpaceHeight_mm": 1800.0,
            "CHW_VerticalClearance_mm": 2369.85,
        })

    # 6. COLD-AISLE CONTAINMENT CAC-BC (4 roof panels + 4 end doors)
    # Aligned to CA east edge x=12600, Row B east end x=21000, clearing COL-A1 [6750..7350], COL-B1 [13950..14550], COL-C1 [21150..21750].
    roof_panels = [
        ("CAC-BC-ROOF-01", 1800.0, 6750.0),
        ("CAC-BC-ROOF-02", 7350.0, 11200.0),
        ("CAC-BC-ROOF-03", 12600.0, 13950.0),
        ("CAC-BC-ROOF-04", 14550.0, 21000.0),
    ]
    for tag, x0, x1 in roof_panels:
        el = create_box(
            f, body_ctx, storey, "IfcBuildingElementProxy", tag,
            (x0 + x1) / 2.0, 7135.0, 2000.0, x1 - x0, 1530.0, 55.5,
            predefined_type="USERDEFINED", object_type="ContainmentRoof",
        )
        add_pset(f, el, "Pset_DCM_Containment", {
            "Tag": tag, "ComponentType": "RoofPanel",
            "Width_mm": 1530.0, "Thickness_mm": 55.5, "UndersideElevation_mm": 2000.0,
        })

    end_doors = [
        ("CAC-BC-DOOR-01", 1740.0, 1800.0),
        ("CAC-BC-DOOR-02", 11200.0, 11260.0),
        ("CAC-BC-DOOR-03", 12540.0, 12600.0),
        ("CAC-BC-DOOR-04", 21000.0, 21060.0),
    ]
    for tag, x0, x1 in end_doors:
        el = create_box(
            f, body_ctx, storey, "IfcDoor", tag,
            (x0 + x1) / 2.0, 7135.0, 0.0, x1 - x0, 1330.0, 2055.5,
            predefined_type="DOOR", object_type="ContainmentDoor",
        )
        add_pset(f, el, "Pset_DCM_Containment", {
            "Tag": tag, "ComponentType": "EndDoor",
            "Width_mm": 1330.0, "Thickness_mm": 60.0, "Height_mm": 2055.5,
        })

    # 7. SPRINKLER HEADS (94 ceiling + 10 in-aisle = 104 heads)
    xs_all = [1250.0, 3750.0, 6250.0, 8750.0, 11250.0, 13750.0, 16250.0, 18750.0, 21250.0, 23750.0, 26250.0]
    ceiling_pts = []
    for y in [1250.0, 3750.0, 6250.0, 8750.0, 11250.0]:
        for x in xs_all:
            ceiling_pts.append((x, y))
    for x in xs_all:
        y = 14350.0 if x in (18750.0, 23750.0, 26250.0) else 13750.0
        ceiling_pts.append((x, y))
    for y in [16250.0, 18750.0, 21250.0, 23750.0]:
        for x in [1250.0, 3750.0, 6250.0, 8750.0, 11250.0, 13750.0, 17350.0]:
            ceiling_pts.append((x, y))

    for i, (hx, hy) in enumerate(ceiling_pts, 1):
        tag = f"SPK-C{i:03d}"
        spk = create_cylinder_z(
            f, body_ctx, storey, "IfcFireSuppressionTerminal", tag,
            hx, hy, 3024.6, 25.0, 25.4,
            predefined_type="SPRINKLER", object_type="SprinklerHead",
        )
        add_pset(f, spk, "Pset_DCM_SprinklerHead", {
            "Tag": tag, "HeadType": "Ceiling", "X_mm": hx, "Y_mm": hy,
            "DeflectorElevation_mm": 3024.6, "Standoff_mm": 460.0,
            "TrayVerticalClearance_mm": 3079.6,
            "BuswayVerticalClearance_mm": 3237.6,
            "CHWVerticalClearance_mm": 3435.45,
        })

    in_aisle_xs = [2311.0, 4278.0, 6256.0, 7853.0, 10895.0, 13263.0, 15040.0, 16848.0, 18663.0, 20478.0]
    for i, hx in enumerate(in_aisle_xs, 1):
        tag = f"SPK-A{i:02d}"
        spk = create_cylinder_z(
            f, body_ctx, storey, "IfcFireSuppressionTerminal", tag,
            hx, 7135.0, 1890.0, 25.0, 110.0,
            predefined_type="SPRINKLER", object_type="SprinklerHead",
        )
        add_pset(f, spk, "Pset_DCM_SprinklerHead", {
            "Tag": tag, "HeadType": "InAisle", "X_mm": hx, "Y_mm": 7135.0,
            "DeflectorElevation_mm": 1890.0, "Standoff_mm": 460.0,
            "TrayVerticalClearance_mm": 1945.0,
            "BuswayVerticalClearance_mm": 2103.0,
            "CHWVerticalClearance_mm": 2300.85,
        })

    # 8. UNDER-FLOOR MEP ROUTING (100% in -600 <= z <= -55)
    # 8A. CABLE TRAY CT-1 (683 x 127, z=[-182.0, -55.0]) — 2 shared hot-aisle branches
    # CT-AB at y=4467.5 serves Rows A & B (1467.5 mm from each row centerline);
    # CT-CD at y=9867.5 serves Rows C & D (1467.5 mm from each row centerline).
    ct_w, ct_h, ct_z = 683.0, 127.0, -182.0
    ct_hw = ct_w / 2.0
    ct_spine_x = 19050.0
    ct_segs = [
        ("CT-ENTRY", 0.0, 12850.0, ct_spine_x + ct_hw, 12850.0),
        ("CT-SPINE", ct_spine_x, 12850.0 - ct_hw, ct_spine_x, 4467.5 - ct_hw),
        ("CT-CD", ct_spine_x - ct_hw, 9867.5, 2000.0, 9867.5),
        ("CT-AB", ct_spine_x - ct_hw, 4467.5, 2000.0, 4467.5),
    ]
    ct_total_len = 0.0
    for tag, x1, y1, x2, y2 in ct_segs:
        if abs(x2 - x1) >= abs(y2 - y1):
            wx, dy = abs(x2 - x1), ct_w
        else:
            wx, dy = ct_w, abs(y2 - y1)
        seg_len = max(abs(x2 - x1), abs(y2 - y1))
        ct_total_len += seg_len
        el = create_box(
            f, body_ctx, storey, "IfcCableCarrierSegment", tag,
            (x1 + x2) / 2.0, (y1 + y2) / 2.0, ct_z, wx, dy, ct_h,
            predefined_type="CABLETRAYSEGMENT", object_type="CT-1",
        )
        add_pset(f, el, "Pset_DCM_CableTray", {
            "Tag": tag, "Service": "TELECOM", "Width_mm": ct_w, "Height_mm": ct_h,
            "Zone": "UnderFloor", "MinSeparationToBusway_mm": 344.5,
            "SegmentLength_mm": seg_len,
        })

    # 8B. POWER BUSWAY BW-1 (128 x 147, z=[-360.0, -213.0]) — 2 shared branches
    # BW-AB at y=3600.0 (600 mm from Row A, 2335 mm from Row B; 462 mm clear of CT-AB)
    # BW-CD at y=9000.0 (600 mm from Row C, 2335 mm from Row D; 462 mm clear of CT-CD)
    bw_w, bw_h, bw_z = 128.0, 147.0, -360.0
    bw_hw = bw_w / 2.0
    bw_segs = [
        ("BW-ENTRY", 0.0, 12100.0, 600.0 + bw_hw, 12100.0),
        ("BW-SPINE", 600.0, 12100.0 - bw_hw, 600.0, 3600.0 - bw_hw),
        ("BW-CD", 600.0 + bw_hw, 9000.0, 18350.0, 9000.0),
        ("BW-AB", 600.0 + bw_hw, 3600.0, 18350.0, 3600.0),
    ]
    bw_total_len = 0.0
    sup_idx = 0
    for tag, x1, y1, x2, y2 in bw_segs:
        is_x = abs(x2 - x1) >= abs(y2 - y1)
        wx = abs(x2 - x1) if is_x else bw_w
        dy = bw_w if is_x else abs(y2 - y1)
        seg_len = max(abs(x2 - x1), abs(y2 - y1))
        bw_total_len += seg_len
        el = create_box(
            f, body_ctx, storey, "IfcCableSegment", tag,
            (x1 + x2) / 2.0, (y1 + y2) / 2.0, bw_z, wx, dy, bw_h,
            predefined_type="BUSBARSEGMENT", object_type="BW-1",
        )
        add_pset(f, el, "Pset_DCM_Busway", {
            "Tag": tag, "Service": "POWER", "Width_mm": bw_w, "Height_mm": bw_h,
            "Zone": "UnderFloor", "MaxSupportSpacing_mm": 1500.0,
            "MinSeparationToTray_mm": 344.5, "SegmentLength_mm": seg_len,
        })
        n_sup = max(2, int(math.ceil(seg_len / 1400.0)) + 1)
        for k in range(n_sup):
            t = 0.05 + 0.90 * (k / max(1, n_sup - 1))
            sx = x1 + t * (x2 - x1)
            sy = y1 + t * (y2 - y1)
            if abs(sx - 1200.0) < 180.0:
                sx = 1400.0 if sx >= 1200.0 else 1000.0
            sup_idx += 1
            sup_w, sup_d = (60.0, bw_w) if is_x else (bw_w, 60.0)
            sup = create_box(
                f, body_ctx, storey, "IfcBuildingElementProxy", f"BW-SUP-{sup_idx:03d}",
                sx, sy, -600.0, sup_w, sup_d, 240.0,
                predefined_type="USERDEFINED", object_type="BuswaySupport",
            )
            add_pset(f, sup, "Pset_DCM_Support", {
                "Service": "POWER", "Spacing_mm": 1400.0, "Height_mm": 240.0,
            })

    # 8C. CHILLED WATER CHW-1 (OD 168.3 mm insulated, z_center=-495.0 -> [-579.15, -410.85])
    # 4 row headers directly along row centrelines (y = 3000, 5935, 8400, 11335) + perimeter CRAH gallery (y = 450).
    # Each header trimmed to cover >=80% of its row AND reach every CRAH unit.
    chw_od = 168.3
    chw_r = chw_od / 2.0
    chw_zc = -495.0
    chw_segs = [
        ("CHW-ENTRY", 0.0, 12470.0, 1200.0 - chw_r, 12470.0),
        ("CHW-SPINE", 1200.0, 12470.0 + chw_r, 1200.0, 450.0 - chw_r),
        ("CHW-ROW-D", 1200.0 + chw_r, 11335.0, 18500.0, 11335.0),
        ("CHW-ROW-C", 1200.0 + chw_r, 8400.0, 18000.0, 8400.0),
        ("CHW-ROW-B", 1200.0 + chw_r, 5935.0, 17500.0, 5935.0),
        ("CHW-ROW-A", 1200.0 + chw_r, 3000.0, 18000.0, 3000.0),
        ("CHW-PERIM", 1200.0 + chw_r, 450.0, 25830.0, 450.0),
    ]
    chw_total_len = 0.0
    for tag, x1, y1, x2, y2 in chw_segs:
        el, seg_len = create_pipe_segment(f, body_ctx, storey, tag, x1, y1, x2, y2, chw_zc, chw_od)
        chw_total_len += seg_len
        add_pset(f, el, "Pset_DCM_Pipe", {
            "Tag": tag, "Service": "CHILLED_WATER", "NominalDiameter_mm": 100.0,
            "BareOD_mm": 114.3, "InsulationThickness_mm": 25.4, "InsulatedOD_mm": chw_od,
            "Zone": "UnderFloor", "SegmentLength_mm": seg_len,
        })

    # 9. SERVICE DROPS / TERMINATIONS (flush against parent run, 0.0 mm gap, 0.0 mm overlap, z <= -55)
    # 4 CT drops (pointing off CT-AB and CT-CD toward each row, >=362 mm clear of BW-1)
    for tag, dx_mm, dy_mm in [
        ("DROP-CT-A", 9500.0, 4467.5 - ct_hw - 50.0),
        ("DROP-CT-B", 10500.0, 4467.5 + ct_hw + 50.0),
        ("DROP-CT-C", 9500.0, 9867.5 - ct_hw - 50.0),
        ("DROP-CT-D", 10500.0, 9867.5 + ct_hw + 50.0),
    ]:
        create_box(
            f, body_ctx, storey, "IfcBuildingElementProxy", tag,
            dx_mm, dy_mm, ct_z, 100.0, 100.0, ct_h,
            predefined_type="USERDEFINED", object_type="CableTrayDrop",
        )
    # 4 BW taps (pointing south off BW-AB / BW-CD, away from CT-AB / CT-CD)
    for tag, dx_mm, dy_mm in [
        ("TAP-BW-A", 8000.0, 3600.0 - bw_hw - 50.0),
        ("TAP-BW-B", 12000.0, 3600.0 - bw_hw - 50.0),
        ("TAP-BW-C", 8000.0, 9000.0 - bw_hw - 50.0),
        ("TAP-BW-D", 12000.0, 9000.0 - bw_hw - 50.0),
    ]:
        create_box(
            f, body_ctx, storey, "IfcBuildingElementProxy", tag,
            dx_mm, dy_mm, bw_z, 100.0, 100.0, bw_h,
            predefined_type="USERDEFINED", object_type="BuswayTap",
        )
    # 16 CHW drops seated directly on the pipe crown (z = -410.85 to -365.0)
    for tag, cx, cy, _w, _d in crah_positions:
        create_cylinder_z(
            f, body_ctx, storey, "IfcBuildingElementProxy", f"DROP-CHW-{tag}",
            cx, cy, -410.85, 30.0, 45.85,
            predefined_type="USERDEFINED", object_type="CHW_Drop",
        )

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    f.write(out_path)

    recon = {
        "hall": "hall_seed005_d100",
        "routing_zone": "UnderFloor (-600 mm to -55 mm)",
        "total_lengths_mm": {
            "CT-1": round(ct_total_len, 1),
            "BW-1": round(bw_total_len, 1),
            "CHW-1": round(chw_total_len, 1),
            "TOTAL": round(ct_total_len + bw_total_len + chw_total_len, 1),
        },
        "underfloor_vs_overhead_split": {
            "CT-1": {"underfloor_mm": round(ct_total_len, 1), "overhead_mm": 0.0},
            "BW-1": {"underfloor_mm": round(bw_total_len, 1), "overhead_mm": 0.0},
            "CHW-1": {"underfloor_mm": round(chw_total_len, 1), "overhead_mm": 0.0},
        },
        "notes_reconciled": [
            "A-101 Note 5 & A-601 Detail 5: Common cross-aisle east edge at x=12600 mm across all 4 rows (CA widths: A=1600, B=1400, C=1800, D=1400 mm); Row D overall 20400 mm (1800..22200 mm).",
            "A-602 Detail 4: Soffit +3050, Deflector +3024.6, Standoff 460 -> 2564.6 < 2600 clear height -> NO overhead pathway zone; routed 100% under-floor.",
            "A-301 Note 3 & Detail 2: Access floor 35 mm (-35 to 0), 20 mm clear under panel -> CT-1 top at -55 mm.",
            "A-602 & E-101 Note 6: 300 mm separation between CT-1 and BW-1 -> 2 shared hot-aisle branches (CT-AB/CD, BW-AB/CD) with >=344.5 mm horizontal separation everywhere.",
            "E-101 Note 4: BW-1 support at 1500 mm max -> BuswaySupport pedestals placed at <=1400 mm centres.",
            "M-101 Note 4: DN100 CHW bare OD 114.3 mm, 25.4 mm min insulation -> modelled at 168.3 mm OD (ASTM C585).",
            "E-101 Note 7 & M-101 Note 5: 1800 mm dedicated space above PDUs -> CHW-1 routed under-floor and outside PDU XY footprints.",
            "A-101 & A-602: CAC-BC containment split into 4 roof panels aligned to x=12600 CA east edge and x=21000 Row B east end, clearing COL-A1, COL-B1, COL-C1.",
        ],
    }
    recon_path = os.path.join(os.path.dirname(os.path.abspath(out_path)), "reconciliation.json")
    with open(recon_path, "w", encoding="utf-8") as rf:
        json.dump(recon, rf, indent=2)


if __name__ == "__main__":
    default_out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.ifc")
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    build_model(out)
