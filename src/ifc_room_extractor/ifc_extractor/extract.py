"""IFC traversal: ``IfcSpace`` → bounding ``IfcWall`` → opening fillers.

The relational chain followed here is the canonical IFC one and works on both
``Ifc2x3`` and ``Ifc4``:

* ``IfcSpace.BoundedBy`` (inverse of ``IfcRelSpaceBoundary``)
  → boundary's ``RelatedBuildingElement`` (the wall)
* ``IfcWall.HasOpenings`` → ``IfcRelVoidsElement.RelatedOpeningElement``
  → ``IfcOpeningElement.HasFillings``
  → ``IfcRelFillsElement.RelatedBuildingElement`` (door / window)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

import ifcopenshell
import ifcopenshell.util.element

from .dimensions import (
    Dimensions,
    get_opening_dimensions,
    get_space_floor_area,
    get_wall_dimensions,
    length_unit_name,
    length_unit_scale,
)


# ---------------------------------------------------------------------------
# Result records
# ---------------------------------------------------------------------------

@dataclass
class OpeningRecord:
    room_global_id: str
    room_name: str
    wall_global_id: str
    wall_name: str
    type: str  # "Door" | "Window" | "Other"
    global_id: str
    name: str
    dimensions: Dimensions


@dataclass
class WallRecord:
    room_global_id: str
    room_name: str
    global_id: str
    name: str
    dimensions: Dimensions
    opening_count: int = 0


@dataclass
class RoomRecord:
    global_id: str
    name: str
    long_name: str
    number: str
    storey: str
    net_floor_area: Optional[float]
    bounding_wall_count: int = 0


@dataclass
class ExtractionResult:
    schema: str
    authoring_tool: str
    project_name: str
    length_unit: str
    rooms: list[RoomRecord] = field(default_factory=list)
    walls: list[WallRecord] = field(default_factory=list)
    openings: list[OpeningRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # Totals for the Summary sheet.
    total_spaces: int = 0
    total_walls: int = 0
    total_doors: int = 0
    total_windows: int = 0
    spaces_without_boundaries: int = 0


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _safe(value, default: str = "") -> str:
    """Coerce an optional IFC string-ish attribute to a non-None string."""
    return "" if value is None else str(value)


def _classify_opening(elem) -> str:
    if elem.is_a("IfcDoor"):
        return "Door"
    if elem.is_a("IfcWindow"):
        return "Window"
    return "Other"


def _storey_of(space) -> str:
    """Return the name of the ``IfcBuildingStorey`` decomposing ``space``."""
    for rel in getattr(space, "Decomposes", None) or []:
        parent = getattr(rel, "RelatingObject", None)
        if parent is not None and parent.is_a("IfcBuildingStorey"):
            return _safe(parent.Name) or _safe(parent.LongName)
    return ""


def _project_name(model: ifcopenshell.file) -> str:
    projects = model.by_type("IfcProject")
    if not projects:
        return ""
    return _safe(projects[0].Name) or _safe(projects[0].LongName)


def _authoring_tool(model: ifcopenshell.file) -> str:
    """Best-effort extraction of the originating application name."""
    try:
        for app in model.by_type("IfcApplication"):
            name = _safe(app.ApplicationFullName) or _safe(app.ApplicationIdentifier)
            version = _safe(app.Version)
            return f"{name} {version}".strip()
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def extract_model(
    model: ifcopenshell.file,
    *,
    compute_geometry: bool = False,
    progress: Optional[Callable[[int, int], None]] = None,
) -> ExtractionResult:
    """Walk the model and produce an :class:`ExtractionResult`.

    Parameters
    ----------
    model:
        Parsed IFC file from ``ifcopenshell.open()``.
    compute_geometry:
        If True, fall back to bounding-box geometry when quantities and
        property sets don't provide a dimension. Slow.
    progress:
        Optional ``(current, total)`` callback invoked once per processed
        space — useful for driving a Streamlit progress bar.
    """
    scale = length_unit_scale(model)
    result = ExtractionResult(
        schema=getattr(model, "schema", "unknown"),
        authoring_tool=_authoring_tool(model),
        project_name=_project_name(model),
        length_unit=length_unit_name(model),
    )

    spaces = model.by_type("IfcSpace")
    result.total_spaces = len(spaces)
    result.total_walls = len(model.by_type("IfcWall"))
    result.total_doors = len(model.by_type("IfcDoor"))
    result.total_windows = len(model.by_type("IfcWindow"))

    # Cache wall dimensions so a wall bounding multiple rooms is only measured
    # once (matters when the geometry fallback is enabled).
    wall_dim_cache: dict[int, Dimensions] = {}

    def wall_dims(wall) -> Dimensions:
        key = wall.id()
        if key not in wall_dim_cache:
            wall_dim_cache[key] = get_wall_dimensions(
                wall, scale, compute_geometry=compute_geometry
            )
        return wall_dim_cache[key]

    total = len(spaces)
    for idx, space in enumerate(spaces, start=1):
        try:
            _process_space(
                space, result, wall_dims, scale, compute_geometry=compute_geometry
            )
        except Exception as exc:  # pragma: no cover - defensive
            result.warnings.append(
                f"Space {_safe(getattr(space, 'GlobalId', ''))}: {exc!r}"
            )
        if progress is not None:
            progress(idx, total)

    if result.spaces_without_boundaries:
        result.warnings.append(
            f"{result.spaces_without_boundaries} space(s) have no IfcRelSpaceBoundary "
            "data — re-export the IFC with 1st/2nd-level space boundaries enabled."
        )

    return result


def _process_space(
    space,
    result: ExtractionResult,
    wall_dims: Callable[[object], Dimensions],
    scale: float,
    *,
    compute_geometry: bool,
) -> None:
    room = RoomRecord(
        global_id=_safe(space.GlobalId),
        name=_safe(space.Name),
        long_name=_safe(getattr(space, "LongName", "")),
        number=_safe(getattr(space, "Name", "")),  # often the room number
        storey=_storey_of(space),
        net_floor_area=get_space_floor_area(space, scale),
    )

    boundaries = getattr(space, "BoundedBy", None) or []
    if not boundaries:
        result.spaces_without_boundaries += 1
        result.rooms.append(room)
        return

    # De-dup walls per room: a single physical wall can appear in multiple
    # 2nd-level boundary relationships when it touches the space along
    # several segments.
    seen_walls: set[int] = set()

    for boundary in boundaries:
        # Skip virtual boundaries — they describe air gaps, not walls.
        if (
            getattr(boundary, "PhysicalOrVirtualBoundary", "PHYSICAL") == "VIRTUAL"
        ):
            continue
        elem = getattr(boundary, "RelatedBuildingElement", None)
        if elem is None or not elem.is_a("IfcWall"):
            continue
        if elem.id() in seen_walls:
            continue
        seen_walls.add(elem.id())

        wall_record = WallRecord(
            room_global_id=room.global_id,
            room_name=room.name,
            global_id=_safe(elem.GlobalId),
            name=_safe(elem.Name),
            dimensions=wall_dims(elem),
        )

        opening_records = list(
            _iter_openings(
                room=room,
                wall=elem,
                scale=scale,
                compute_geometry=compute_geometry,
            )
        )
        wall_record.opening_count = len(opening_records)
        result.walls.append(wall_record)
        result.openings.extend(opening_records)

    room.bounding_wall_count = len(seen_walls)
    result.rooms.append(room)


def _iter_openings(
    *, room: RoomRecord, wall, scale: float, compute_geometry: bool
) -> Iterable[OpeningRecord]:
    """Yield one :class:`OpeningRecord` per filler (door/window) in ``wall``."""
    for rel_voids in getattr(wall, "HasOpenings", None) or []:
        opening = getattr(rel_voids, "RelatedOpeningElement", None)
        if opening is None:
            continue
        fillings = getattr(opening, "HasFillings", None) or []
        if not fillings:
            # Pure void with no door/window — represent the opening itself so
            # the user still sees there's a hole in the wall.
            yield OpeningRecord(
                room_global_id=room.global_id,
                room_name=room.name,
                wall_global_id=_safe(wall.GlobalId),
                wall_name=_safe(wall.Name),
                type="Other",
                global_id=_safe(opening.GlobalId),
                name=_safe(opening.Name),
                dimensions=get_opening_dimensions(
                    opening, scale, compute_geometry=compute_geometry
                ),
            )
            continue
        for rel_fills in fillings:
            filler = getattr(rel_fills, "RelatedBuildingElement", None)
            if filler is None:
                continue
            yield OpeningRecord(
                room_global_id=room.global_id,
                room_name=room.name,
                wall_global_id=_safe(wall.GlobalId),
                wall_name=_safe(wall.Name),
                type=_classify_opening(filler),
                global_id=_safe(filler.GlobalId),
                name=_safe(filler.Name),
                dimensions=get_opening_dimensions(
                    filler, scale, compute_geometry=compute_geometry
                ),
            )
