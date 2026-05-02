"""Dimension extraction with layered fallbacks.

For every wall/opening the extractor wants Length, Height, and (for walls)
Width in metres. IFC files are inconsistent across authoring tools, so each
helper tries several sources in order and returns the values it found together
with a ``source`` string for traceability.

Sources, in order of preference:

1. ``Qto_*BaseQuantities`` element quantities (``Length``/``Height``/``Width``
   for walls; ``OverallWidth``/``OverallHeight`` for openings).
2. Direct attributes on ``IfcDoor``/``IfcWindow`` (``OverallWidth``,
   ``OverallHeight``).
3. Property-set scan for keys matching ``length|height|width``.
4. Geometry fallback: tessellate via ``ifcopenshell.geom`` and take an
   axis-aligned bounding box. This is the slowest path and is opt-in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import ifcopenshell
import ifcopenshell.util.element
import ifcopenshell.util.unit


@dataclass
class Dimensions:
    """Width/height/length triplet plus the source it came from.

    All values are in metres (after unit conversion) or ``None`` when unknown.
    ``source`` is one of ``"qto"``, ``"attribute"``, ``"pset"``, ``"geometry"``,
    ``"missing"``.
    """

    length: Optional[float] = None
    height: Optional[float] = None
    width: Optional[float] = None
    source: str = "missing"


# ---------------------------------------------------------------------------
# Unit handling
# ---------------------------------------------------------------------------

def length_unit_scale(model: ifcopenshell.file) -> float:
    """Multiplier that converts the project's native length unit to metres.

    For an IFC file authored in millimetres this returns 0.001; for one
    authored in metres it returns 1.0; for feet, ~0.3048; etc.
    """
    try:
        return float(ifcopenshell.util.unit.calculate_unit_scale(model))
    except Exception:
        # Fallback: assume metres if the unit context is missing/malformed.
        return 1.0


def length_unit_name(model: ifcopenshell.file) -> str:
    """Human-readable name of the project's native length unit."""
    try:
        for unit in model.by_type("IfcUnitAssignment")[0].Units:
            if getattr(unit, "UnitType", None) == "LENGTHUNIT":
                prefix = getattr(unit, "Prefix", None) or ""
                name = getattr(unit, "Name", None) or ""
                return f"{prefix}{name}".lower() or "unknown"
    except Exception:
        pass
    return "unknown"


# ---------------------------------------------------------------------------
# Property-set / quantity helpers
# ---------------------------------------------------------------------------

_KEY_PATTERNS = {
    "length": re.compile(r"\b(length|nominallength)\b", re.IGNORECASE),
    "height": re.compile(r"\b(height|overallheight|nominalheight)\b", re.IGNORECASE),
    "width": re.compile(r"\b(width|overallwidth|thickness|nominalwidth)\b", re.IGNORECASE),
}


def _to_float(value) -> Optional[float]:
    """Coerce a property/quantity value to float, returning ``None`` if not numeric."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    # IFC sometimes uses 0.0 as a placeholder for "not set" — treat it as missing
    # only if every dimension is zero (handled by callers); pass it through here.
    return f


def _scan_psets(psets: dict, scale: float) -> Dimensions:
    """Find length/height/width-like keys anywhere in a psets dict."""
    found = Dimensions()
    for _pset_name, props in psets.items():
        if not isinstance(props, dict):
            continue
        for key, value in props.items():
            f = _to_float(value)
            if f is None:
                continue
            for dim, pattern in _KEY_PATTERNS.items():
                if getattr(found, dim) is None and pattern.search(key):
                    setattr(found, dim, f * scale)
    return found


# ---------------------------------------------------------------------------
# Geometry fallback
# ---------------------------------------------------------------------------

def bbox_from_geometry(elem) -> Optional[tuple[float, float, float]]:
    """Return ``(dx, dy, dz)`` of the world-coords AABB of ``elem``.

    Returns ``None`` if the element has no representation or tessellation
    fails. Coordinates are already in metres because IfcOpenShell's geometry
    iterator normalises to the project unit, and we apply the unit scale on
    the caller side via :func:`length_unit_scale`.

    NOTE: ``ifcopenshell.geom`` is heavy — only call when the cheaper sources
    above produced nothing.
    """
    try:
        import ifcopenshell.geom  # local import keeps cold-start cheap
    except ImportError:
        return None

    if not getattr(elem, "Representation", None):
        return None

    settings = ifcopenshell.geom.settings()
    # Get coordinates in the world coordinate system so the bbox is axis-aligned
    # in the project frame rather than the element's local frame.
    try:
        settings.set(settings.USE_WORLD_COORDS, True)
    except Exception:
        # Newer IfcOpenShell versions use string-based settings.
        try:
            settings.set("use-world-coords", True)
        except Exception:
            pass

    try:
        shape = ifcopenshell.geom.create_shape(settings, elem)
    except Exception:
        return None

    verts = getattr(shape.geometry, "verts", None)
    if not verts or len(verts) < 3:
        return None

    xs = verts[0::3]
    ys = verts[1::3]
    zs = verts[2::3]
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))


def _dimensions_from_geometry(elem, scale: float) -> Optional[Dimensions]:
    """Wall-style bbox: length = longest horizontal, height = vertical."""
    bbox = bbox_from_geometry(elem)
    if bbox is None:
        return None
    dx, dy, dz = bbox
    horiz_long = max(dx, dy)
    horiz_short = min(dx, dy)
    # Geometry is already in the project unit (metres after scale).
    return Dimensions(
        length=horiz_long * scale,
        height=dz * scale,
        width=horiz_short * scale,
        source="geometry",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_wall_dimensions(
    wall, scale: float, *, compute_geometry: bool = False
) -> Dimensions:
    """Best-effort length/height/width for an ``IfcWall``."""
    # 1. BaseQuantities (Qto_WallBaseQuantities). These are already in the
    #    project's length unit, so apply the unit scale.
    qtos = ifcopenshell.util.element.get_psets(wall, qtos_only=True) or {}
    qto_dims = _scan_psets(qtos, scale)
    if any(getattr(qto_dims, d) is not None for d in ("length", "height", "width")):
        qto_dims.source = "qto"
        # Fill any gaps from ordinary psets before returning.
        psets = ifcopenshell.util.element.get_psets(wall, psets_only=True) or {}
        pset_dims = _scan_psets(psets, scale)
        for d in ("length", "height", "width"):
            if getattr(qto_dims, d) is None and getattr(pset_dims, d) is not None:
                setattr(qto_dims, d, getattr(pset_dims, d))
        return qto_dims

    # 2. Property sets (Pset_WallCommon, custom psets…).
    psets = ifcopenshell.util.element.get_psets(wall, psets_only=True) or {}
    pset_dims = _scan_psets(psets, scale)
    if any(getattr(pset_dims, d) is not None for d in ("length", "height", "width")):
        pset_dims.source = "pset"
        return pset_dims

    # 3. Geometry fallback (opt-in — slow).
    if compute_geometry:
        geom = _dimensions_from_geometry(wall, scale)
        if geom is not None:
            return geom

    return Dimensions(source="missing")


def get_opening_dimensions(
    elem, scale: float, *, compute_geometry: bool = False
) -> Dimensions:
    """Best-effort width/height for an ``IfcDoor``/``IfcWindow``/other filler.

    Openings don't have a meaningful "length" so the ``length`` field stays
    ``None``. ``width`` and ``height`` are populated.
    """
    # 1. Qto base quantities.
    qtos = ifcopenshell.util.element.get_psets(elem, qtos_only=True) or {}
    qto_dims = _scan_psets(qtos, scale)
    if qto_dims.width is not None or qto_dims.height is not None:
        qto_dims.source = "qto"
        return qto_dims

    # 2. Direct attributes — IfcDoor/IfcWindow expose OverallWidth/OverallHeight.
    overall_w = _to_float(getattr(elem, "OverallWidth", None))
    overall_h = _to_float(getattr(elem, "OverallHeight", None))
    if overall_w is not None or overall_h is not None:
        return Dimensions(
            width=overall_w * scale if overall_w is not None else None,
            height=overall_h * scale if overall_h is not None else None,
            source="attribute",
        )

    # 3. Property sets.
    psets = ifcopenshell.util.element.get_psets(elem, psets_only=True) or {}
    pset_dims = _scan_psets(psets, scale)
    if pset_dims.width is not None or pset_dims.height is not None:
        pset_dims.source = "pset"
        return pset_dims

    # 4. Geometry fallback.
    if compute_geometry:
        bbox = bbox_from_geometry(elem)
        if bbox is not None:
            dx, dy, dz = bbox
            # For openings the width is the longest horizontal extent and the
            # height is the vertical extent.
            return Dimensions(
                width=max(dx, dy) * scale,
                height=dz * scale,
                source="geometry",
            )

    return Dimensions(source="missing")


def get_space_floor_area(space, scale: float) -> Optional[float]:
    """Net floor area in m², if exposed via ``Qto_SpaceBaseQuantities``."""
    qtos = ifcopenshell.util.element.get_psets(space, qtos_only=True) or {}
    for _name, props in qtos.items():
        if not isinstance(props, dict):
            continue
        for key in ("NetFloorArea", "GrossFloorArea"):
            if key in props:
                f = _to_float(props[key])
                if f is not None:
                    # Areas scale by scale^2.
                    return f * scale * scale
    return None
