"""Dimensions, surface area, volume and mesh validation.

Photos carry no absolute scale. Until the user calibrates with one known
real-world measurement the numbers are *relative* (model units) and are labelled
as uncalibrated everywhere. Volume is only reported as reliable for a watertight
mesh; otherwise a voxel-based approximation is returned and flagged.
"""
from __future__ import annotations

import logging

import numpy as np
import trimesh

log = logging.getLogger("studio.measure")

AXES = {"width": 0, "height": 1, "depth": 2}  # glTF convention: X width, Y up, Z depth
UNIT_TO_M = {"mm": 0.001, "cm": 0.01, "m": 1.0}

# Typical heights used ONLY to give the exported file a plausible size when the
# user has not calibrated (clearly flagged as an estimate in UI and file metadata).
TYPICAL_HEIGHT_M = {"sofa": 0.85, "armchair": 0.9, "chair": 0.85, "table": 0.75, "bed": 1.0, "wardrobe": 2.0,
                    "cabinet": 0.9, "kitchen": 0.9, "dresser": 0.9, "shelf": 1.8, "tv_stand": 0.5, "office": 1.0}


def validate(mesh: trimesh.Trimesh) -> dict:
    edges_unique_count = len(mesh.edges_unique)
    try:
        bodies = mesh.body_count
    except Exception:
        bodies = None
    report = {
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "is_volume": bool(mesh.is_volume),
        "bodies": bodies,
        "euler_number": int(mesh.euler_number),
        "edges": edges_unique_count,
        "degenerate_faces": int((mesh.area_faces < 1e-12).sum()),
    }
    return report


def repair_for_volume(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Try to make the mesh watertight without changing its visible shape."""
    m = mesh.copy()
    m.merge_vertices()
    m.update_faces(m.nondegenerate_faces())
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(m)
    if not m.is_watertight:
        trimesh.repair.fill_holes(m)
    if not m.is_watertight:
        try:
            import pymeshlab
            ms = pymeshlab.MeshSet()
            ms.add_mesh(pymeshlab.Mesh(m.vertices, m.faces))
            ms.meshing_repair_non_manifold_edges()
            ms.meshing_close_holes(maxholesize=1000)
            cm = ms.current_mesh()
            m2 = trimesh.Trimesh(cm.vertex_matrix(), cm.face_matrix(), process=True)
            trimesh.repair.fix_normals(m2)
            if m2.is_watertight:
                m = m2
        except Exception as e:
            log.warning("pymeshlab repair failed: %s", e)
    return m


def voxel_volume(mesh: trimesh.Trimesh, pitch_frac: float = 1 / 200) -> float:
    pitch = float(mesh.extents.max()) * pitch_frac
    vox = mesh.voxelized(pitch).fill()
    return float(vox.filled_count) * pitch ** 3


def calibrate_box(mesh: trimesh.Trimesh, size: dict, unit: str = "cm") -> list[float]:
    """Per-axis metres-per-model-unit so that the bounding box is exactly width x height x depth.

    Image-to-3D models get proportions wrong by 5-10 %; with all three real sizes known
    each axis is fitted on its own, so the size shown in AR is the real one.
    """
    ext = mesh.extents
    scale = []
    for axis, i in AXES.items():
        value = float(size[axis])
        if value <= 0:
            raise ValueError(f"{axis} must be positive")
        scale.append(value * UNIT_TO_M[unit] / float(ext[i]))
    return scale


def measure(mesh: trimesh.Trimesh, scale_m_per_unit: float | list[float] | None) -> dict:
    """All measurements. `scale_m_per_unit` None => uncalibrated (model units)."""
    ext = mesh.extents
    bounds = mesh.bounds
    raw = {
        "width": float(ext[0]), "height": float(ext[1]), "depth": float(ext[2]),
        "surface_area": float(mesh.area),
    }
    val = validate(mesh)
    vol_method = None
    volume_units = None
    if mesh.is_watertight and mesh.is_volume:
        volume_units = abs(float(mesh.volume))
        vol_method = "exact (watertight mesh)"
    else:
        repaired = repair_for_volume(mesh)
        if repaired.is_watertight:
            volume_units = abs(float(repaired.volume))
            vol_method = "exact after automatic hole closing"
        else:
            try:
                volume_units = voxel_volume(mesh)
                vol_method = "APPROXIMATE (voxel fill - mesh is not watertight)"
            except Exception as e:
                log.warning("voxel volume failed: %s", e)
    calibrated = scale_m_per_unit is not None
    s = scale_m_per_unit or 1.0
    area_units, box_ratio = raw["surface_area"], None
    if isinstance(s, (list, tuple)):   # per-axis fit: measure a scaled copy
        scaled = mesh.copy()
        scaled.apply_scale(s)
        box_ratio = float(np.prod(s))
        sx, sy, sz = s
        out_area = float(scaled.area)
    else:
        sx = sy = sz = s
        out_area = area_units * s * s
    out = {
        "calibrated": calibrated,
        "scale_m_per_unit": scale_m_per_unit,
        "units": "m" if calibrated else "model units",
        "width": raw["width"] * sx, "height": raw["height"] * sy, "depth": raw["depth"] * sz,
        "bbox_min": (bounds[0] * np.array([sx, sy, sz])).tolist(), "bbox_max": (bounds[1] * np.array([sx, sy, sz])).tolist(),
        "surface_area": out_area,
        "volume": volume_units * (box_ratio if box_ratio is not None else s ** 3) if volume_units is not None else None,
        "volume_method": vol_method,
        "volume_reliable": vol_method is not None and not vol_method.startswith("APPROX"),
        "proportions": {"w_h": raw["width"] / raw["height"], "d_h": raw["depth"] / raw["height"]},
        "validation": val,
        "raw_units": raw,
    }
    if calibrated:
        out["display"] = {
            u: {"width": out["width"] / f, "height": out["height"] / f, "depth": out["depth"] / f,
                "surface_area": out["surface_area"] / f ** 2,
                "volume": out["volume"] / f ** 3 if out["volume"] is not None else None}
            for u, f in UNIT_TO_M.items()}
    return out


def calibrate(mesh: trimesh.Trimesh, axis: str, value: float, unit: str) -> float:
    """Return metres-per-model-unit so that `axis` measures `value` `unit`."""
    if axis not in AXES:
        raise ValueError(f"axis must be one of {list(AXES)}")
    if value <= 0:
        raise ValueError("value must be positive")
    extent = float(mesh.extents[AXES[axis]])
    return value * UNIT_TO_M[unit] / extent


def estimated_scale(mesh: trimesh.Trimesh, category: str | None) -> float:
    h = TYPICAL_HEIGHT_M.get(category or "", 1.0)
    return h / float(mesh.extents[1])


def normalize_pose(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Centre on X/Z, put the lowest point on the floor (Y=0). Orientation unchanged."""
    m = mesh.copy()
    b = m.bounds
    m.apply_translation([-(b[0][0] + b[1][0]) / 2, -b[0][1], -(b[0][2] + b[1][2]) / 2])
    return m
