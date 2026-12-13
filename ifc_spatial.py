# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0.
"""Shared IFC geometry probe for the two independent task-container entry points."""

# The worker runs outside the harness installation, so the script is embedded.
SPATIAL_CHECKS = r'''
import math

_IFC_SKIP = {"IfcSite", "IfcBuilding", "IfcBuildingStorey", "IfcSpace",
             "IfcOpeningElement", "IfcGrid", "IfcDistributionPort", "IfcAnnotation"}
_IFC_ROUTES = {"IfcPipeSegment", "IfcDuctSegment", "IfcCableCarrierSegment", "IfcCableSegment",
               "IfcPipeFitting", "IfcDuctFitting", "IfcCableCarrierFitting", "IfcCableFitting",
               "IfcDistributionFlowElement", "IfcFlowSegment", "IfcFlowFitting", "IfcFlowTerminal",
               "IfcFlowController", "IfcEnergyConversionDevice", "IfcFlowMovingDevice",
               "IfcFlowStorageDevice", "IfcDistributionElement"}
_IFC_FIXED = {"IfcColumn", "IfcBeam", "IfcWall", "IfcWallStandardCase", "IfcSlab",
              "IfcFooting", "IfcRoof", "IfcMember", "IfcPlate", "IfcStair", "IfcCovering",
              "IfcDoor", "IfcWindow", "IfcFurniture", "IfcUnitaryEquipment",
              "IfcElectricDistributionBoard", "IfcFireSuppressionTerminal",
              "IfcBuildingElementProxy"}

def _ifc_service(elem, cls):
    # Explicit IFC system membership takes priority. Otherwise separate route
    # families so a nearby duct cannot connect two disconnected pipe runs.
    systems = set()
    for rel in getattr(elem, "HasAssignments", ()) or ():
        group = getattr(rel, "RelatingGroup", None)
        if group and group.is_a() in ("IfcSystem", "IfcDistributionSystem", "IfcBuildingSystem"):
            systems.add(str(getattr(group, "Name", None) or group.GlobalId))
    return " + ".join(sorted(systems)) or cls.removesuffix("Segment").removesuffix("Fitting")

def _ifc_is_box(points, tris, bounds):
    # Certify the boundary of an axis-aligned cuboid. Having all eight corners
    # alone would also accept an open box or a nonconvex object with a cutout.
    if len(tris) != 12 or min(bounds[i+3]-bounds[i] for i in range(3)) < 1e-8:
        return False
    corners = []
    for pt in points:
        bits = 0
        for k, coord in enumerate(pt):
            if abs(coord-bounds[k+3]) < 1e-8:
                bits |= 1 << k
            elif abs(coord-bounds[k]) >= 1e-8:
                return False
        corners.append(bits)
    sides = {}
    for tri in tris:
        vertices = {corners[i] for i in tri}
        if len(vertices) != 3:
            return False
        for bit in (1, 2, 4):
            plane = {v & bit for v in vertices}
            if len(plane) == 1:
                sides.setdefault((bit, plane.pop()), []).append(vertices)
                break
        else:
            return False
    for (bit, _), pair in sides.items():
        if len(pair) != 2 or len(pair[0] | pair[1]) != 4:
            return False
        a, b = pair[0] & pair[1]
        if (a ^ b) != (7 ^ bit):  # triangles must share the face diagonal
            return False
    return len(sides) == 6

def _ifc_normals(points, tris):
    # A separating projection proves a false AABB intersection. Failing to
    # find one never proves a collision on arbitrary triangulated geometry.
    axes = {}
    for i, j, k in tris[:256]:
        a, b, c = points[i], points[j], points[k]
        x, y, z = (b[d]-a[d] for d in range(3))
        u, v, w = (c[d]-a[d] for d in range(3))
        n = (y*w-z*v, z*u-x*w, x*v-y*u)
        norm = math.hypot(*n)
        if norm > 1e-12:
            unit = tuple(t/norm for t in n)
            axes[tuple(round(t, 6) for t in unit)] = unit
        if len(axes) >= 24:
            break
    return tuple(axes.values())

def _ifc_convex_planes(points, tris):
    # A bounded proof for closed convex triangulations, e.g. swept round pipes.
    # Require paired edges and a supporting plane for every triangle. Open,
    # multi-shell, concave or excessively dense meshes remain candidates only.
    if len(tris) > 512 or len(points) > 320:
        return ()
    vertices = list(dict.fromkeys(points))
    if len(vertices) < 4 or len(tris) != 2 * len(vertices) - 4:
        return ()
    ids = {v: i for i, v in enumerate(vertices)}
    edges, planes = {}, []
    center = tuple(sum(axis)/len(vertices) for axis in zip(*vertices))
    for i,j,k in tris:
        a,b,c = points[i],points[j],points[k]
        for p,q in ((a,b),(b,c),(c,a)):
            key = tuple(sorted((ids[p],ids[q])))
            edges[key] = edges.get(key, 0) + 1
        x,y,z = (b[d]-a[d] for d in range(3))
        u,v,w = (c[d]-a[d] for d in range(3))
        normal = (y*w-z*v, z*u-x*w, x*v-y*u)
        scale = math.hypot(*normal)
        if scale < 1e-14:
            return ()
        if sum(normal[d]*(center[d]-a[d]) for d in range(3)) > 0:
            scale = -scale
        nx,ny,nz = (t/scale for t in normal)
        bound = nx*a[0]+ny*a[1]+nz*a[2]
        if any(nx*vx+ny*vy+nz*vz > bound+1e-8 for vx,vy,vz in vertices):
            return ()
        planes.append((nx,ny,nz,bound))
    if any(n != 2 for n in edges.values()):
        return ()
    return tuple(planes)


def _ifc_overlap_witness(mesh, point, radius):
    # The common AABB midpoint is already inside each cuboid by at least
    # radius. For other meshes certify a ball inside every face half-space.
    if mesh[2]:
        return True
    planes = mesh[3]
    x,y,z = point
    return bool(planes) and all(
        bound - (nx*x+ny*y+nz*z) > radius+1e-8 for nx,ny,nz,bound in planes)


def _ifc_separated(left, right, margin):
    for x, y, z in left[1] + right[1]:
        a = [x*i + y*j + z*k for i, j, k in left[0]]
        b = [x*i + y*j + z*k for i, j, k in right[0]]
        if max(min(a)-max(b), min(b)-max(a)) > margin + 1e-9:
            return True
    return False

def _ifc_topology(groups, adjacency, labels):
    def components(indices):
        todo = set(indices)
        count = 0
        while todo:
            count += 1
            stack = [todo.pop()]
            while stack:
                reached = adjacency[stack.pop()] & todo
                todo.difference_update(reached)
                stack.extend(reached)
        return count
    degs = [len(s) for s in adjacency.values()]
    return {
        "mep_elements": len(degs), "connected_components": components(adjacency),
        "deg0_isolated": degs.count(0), "deg1_terminal": degs.count(1),
        "deg2_run": degs.count(2), "deg3plus_branch": sum(d >= 3 for d in degs),
        "floating_segments": [labels[i] for i, s in adjacency.items() if not s][:12],
        "service_components": {name: components(ids) for name, ids in sorted(groups.items())},
        "method": "same-system or family AABB proximity within 45 mm; diagnostic only, no port or demand verification",
    }

def _spatial_scan(model, settings, shape_fn, tolerance_mm=2.0, clearance_mm=0.0):
    if not all(math.isfinite(v) and v >= 0 for v in (tolerance_mm, clearance_mm)):
        raise ValueError("invalid tolerance or clearance")
    tol, margin = tolerance_mm / 1000., clearance_mm / 1000.
    counts, subtypes, bands, groups, adjacency = {}, {}, {}, {}, {}
    boxes, labels, service, meshes, problems = [], [], [], [], []
    omitted = 0
    for elem in model.by_type("IfcProduct"):
        cls = elem.is_a()
        if cls in _IFC_SKIP:
            continue
        counts[cls] = counts.get(cls, 0) + 1
        pt = str(getattr(elem, "PredefinedType", None) or "").strip()
        if pt:
            key = f"{cls}[{pt}]"
            subtypes[key] = subtypes.get(key, 0) + 1
        nm = str(getattr(elem,"Name",None) or getattr(elem,"Tag",None) or getattr(elem,"GlobalId","?"))[:48]
        label = f"{cls}({nm})"
        if not getattr(elem, "Representation", None):
            if cls in _IFC_ROUTES or cls in _IFC_FIXED:
                problems.append(label + " missing shape")
            continue
        if len(boxes) >= 800:
            omitted += 1
            continue
        try:
            shape = shape_fn(settings, elem)
            vs = shape.geometry.verts
            fs = getattr(shape.geometry, "faces", None)
            if len(vs) < 9 or len(vs) % 3 or not all(math.isfinite(v) for v in vs):
                raise ValueError("invalid vertices")
            points = list(zip(vs[::3], vs[1::3], vs[2::3]))
            bounds = tuple(fn(axis) for fn in (min, max) for axis in zip(*points))
            if fs is None or len(fs) < 3 or len(fs) % 3 or min(fs) < 0 or max(fs) >= len(points):
                raise ValueError("invalid faces")
            tris = list(zip(fs[::3], fs[1::3], fs[2::3]))
            cuboid = _ifc_is_box(points, tris, bounds)
            mesh = (points, () if cuboid else _ifc_normals(points, tris), cuboid,
                    () if cuboid else _ifc_convex_planes(points, tris))
            group = "mep" if cls in _IFC_ROUTES else "struct"
            family = _ifc_service(elem, cls) if group == "mep" else ""
        except Exception as exc:
            problems.append(f"{label} {str(exc)[:70]}")
            continue
        if family:
            groups.setdefault(family, []).append(len(boxes))
            adjacency[len(boxes)] = set()
        boxes.append((cls, nm, group, bounds))
        meshes.append(mesh)
        service.append(family)
        labels.append(label)
        low, high = bands.get(cls, (bounds[2], bounds[5]))
        bands[cls] = [min(low, bounds[2]), max(high, bounds[5])]
    if omitted:
        problems.append(f"geometry limit: {omitted} products omitted")
    if not boxes:
        problems.append("no geometries checked")
    pairs, potential = [], []
    filtered = hard = near = uncertain = 0
    for i, (c1, _, _, a) in enumerate(boxes):
        for j in range(i+1, len(boxes)):
            if not (service[i] or service[j]):
                continue
            c2, _, _, b = boxes[j]
            overlap = [min(a[k+3], b[k+3])-max(a[k], b[k]) for k in range(3)]
            exact = meshes[i][2] and meshes[j][2]
            gap = math.hypot(*(max(0., -d) for d in overlap))
            if service[i] and service[i] == service[j] and gap <= .045 + 1e-9:
                if exact or not _ifc_separated(meshes[i], meshes[j], .045):
                    adjacency[i].add(j)
                    adjacency[j].add(i)
            hit = min(overlap) > tol + 1e-9
            # Same-class flush joints are allowed; retain the vertical-tier
            # clearance probe when their plan footprints overlap substantially.
            check_gap = margin > 0 and gap < margin - 1e-9 and (
                c1 != c2 or (min(overlap[:2]) > .05 and overlap[2] <= tol + 1e-9))
            if not (hit or check_gap):
                continue
            if not exact and _ifc_separated(meshes[i], meshes[j], 0. if hit else margin):
                filtered += 1
                continue
            center = tuple((max(a[k],b[k])+min(a[k+3],b[k+3]))/2 for k in range(3))
            proof = "box" if exact else "candidate"
            if (hit and not exact
                    and _ifc_overlap_witness(meshes[i], center, tol/2)
                    and _ifc_overlap_witness(meshes[j], center, tol/2)):
                exact = True
                proof = "interior ball in both convex meshes"
            if exact:
                hard += int(hit)
                near += int(not hit)
            else:
                uncertain += 1
            dest = pairs if exact else potential
            if len(dest) < (40 if exact else 10):
                dest.append({
                    "a": labels[i], "b": labels[j], "kind": "overlap" if hit else "clearance",
                    "overlap_m": [round(x, 6) for x in overlap],
                    "xyz_m": [round(t, 5) for t in center], "proof": proof,
                    "z_m": [round(max(a[2],b[2]), 4), round(min(a[5],b[5]), 4)],
                })
    if uncertain:
        problems.append(f"{uncertain} potential non-box contacts need solid verification")
    return {
        "boxes": boxes, "schema": model.schema, "counts": counts, "subtypes": subtypes,
        "geom_checked": len(boxes), "z_bands_m": bands, "clash_count": hard+near,
        "hard_clash_count": hard, "clearance_count": near,
        "clashes": pairs, "aabb_false_clashes_filtered": filtered,
        "potential_count": uncertain, "potential": potential,
        "incomplete": problems[:8], "mep_topology": _ifc_topology(groups, adjacency, labels),
    }

class _IfcParseError(Exception):
    pass

def _ifc_scan_file(path, tolerance_mm=2., clearance_mm=0.):
    import ifcopenshell
    import ifcopenshell.geom
    try:
        model = ifcopenshell.open(path)
    except (RuntimeError, ValueError, TypeError) as exc:
        raise _IfcParseError(str(exc)) from exc
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    return _spatial_scan(model, settings, ifcopenshell.geom.create_shape, tolerance_mm, clearance_mm)

def _ifc_describe(pair):
    return f"{pair['a']} x {pair['b']} {pair['proof']} AABB overlap={pair['overlap_m']}m near XYZ={pair['xyz_m']}m"

def _check_ifc_geometry(ifc_path, tolerance_mm=2.0):
    try:
        data = _ifc_scan_file(ifc_path, tolerance_mm)
    except _IfcParseError as exc:
        return "invalid IFC", [f"IFCOPENSHELL PARSE ERROR in {ifc_path}: {str(exc)[:200]}"]
    except Exception as exc:
        return f"INCOMPLETE: IFC parse/geometry unavailable: {str(exc)[:200]}", []
    boxes = data["boxes"]
    issues = []
    note = (f"schema={data['schema']}, geom_checked={len(boxes)}, "
            f"verified MEP clashes={data['hard_clash_count']} (>{tolerance_mm:g} mm), "
            f"proximity components (diagnostic)={str(data['mep_topology']['service_components'])[:250]}")
    if boxes:
        span = [max(b[3][i+3] for b in boxes)-min(b[3][i] for b in boxes) for i in range(3)]
        note += f", span={[round(v,3) for v in span]}m"
        if max(span) < .5 or max(span) > 50000.:
            note += " (verify model size and length units)"
    if data["incomplete"]:
        note = "INCOMPLETE: " + "; ".join(data["incomplete"]) + ". " + note
        if data["potential"]:
            note += " | Check manually: " + "; ".join(map(_ifc_describe, data["potential"][:3]))
    if data["hard_clash_count"]:
        issues.append(f"3D IFC HARD CLASHES DETECTED in {ifc_path} ({data['hard_clash_count']}): "
                      + "; ".join(map(_ifc_describe, data["clashes"][:8])))
    return note, issues
'''
