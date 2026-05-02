"""Convert an :class:`ExtractionResult` into a multi-sheet Excel workbook.

Four sheets are emitted:

* **Rooms** — one row per ``IfcSpace``.
* **Walls** — one row per (room, wall) pair (so a wall bounding two rooms
  appears twice — intentional, keeps each room's wall list self-contained).
* **Openings** — one row per door/window/void filler.
* **Summary** — file-level metadata + warnings.
"""

from __future__ import annotations

from io import BytesIO

import pandas as pd

from .extract import ExtractionResult


def _rooms_df(result: ExtractionResult) -> pd.DataFrame:
    rows = [
        {
            "RoomGlobalId": r.global_id,
            "Name": r.name,
            "LongName": r.long_name,
            "Number": r.number,
            "Storey": r.storey,
            "NetFloorArea [m2]": r.net_floor_area,
            "BoundingWallCount": r.bounding_wall_count,
        }
        for r in result.rooms
    ]
    return pd.DataFrame(rows)


def _walls_df(result: ExtractionResult) -> pd.DataFrame:
    rows = [
        {
            "RoomGlobalId": w.room_global_id,
            "RoomName": w.room_name,
            "WallGlobalId": w.global_id,
            "WallName": w.name,
            "Length [m]": w.dimensions.length,
            "Height [m]": w.dimensions.height,
            "Width [m]": w.dimensions.width,
            "DimensionSource": w.dimensions.source,
            "OpeningCount": w.opening_count,
        }
        for w in result.walls
    ]
    return pd.DataFrame(rows)


def _openings_df(result: ExtractionResult) -> pd.DataFrame:
    rows = [
        {
            "RoomGlobalId": o.room_global_id,
            "RoomName": o.room_name,
            "WallGlobalId": o.wall_global_id,
            "WallName": o.wall_name,
            "Type": o.type,
            "OpeningGlobalId": o.global_id,
            "OpeningName": o.name,
            "Width [m]": o.dimensions.width,
            "Height [m]": o.dimensions.height,
            "DimensionSource": o.dimensions.source,
        }
        for o in result.openings
    ]
    return pd.DataFrame(rows)


def _summary_df(result: ExtractionResult) -> pd.DataFrame:
    metadata = [
        ("Schema", result.schema),
        ("AuthoringTool", result.authoring_tool),
        ("ProjectName", result.project_name),
        ("LengthUnit (native)", result.length_unit),
        ("Spaces (total)", result.total_spaces),
        ("Walls (total)", result.total_walls),
        ("Doors (total)", result.total_doors),
        ("Windows (total)", result.total_windows),
        ("Spaces without boundaries", result.spaces_without_boundaries),
        ("Walls extracted (room x wall rows)", len(result.walls)),
        ("Openings extracted", len(result.openings)),
    ]
    rows = [{"Metric": k, "Value": v} for k, v in metadata]
    for warning in result.warnings:
        rows.append({"Metric": "Warning", "Value": warning})
    return pd.DataFrame(rows)


def build_workbook(result: ExtractionResult) -> bytes:
    """Render the four sheets into an in-memory ``.xlsx`` and return its bytes."""
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        _rooms_df(result).to_excel(writer, sheet_name="Rooms", index=False)
        _walls_df(result).to_excel(writer, sheet_name="Walls", index=False)
        _openings_df(result).to_excel(writer, sheet_name="Openings", index=False)
        _summary_df(result).to_excel(writer, sheet_name="Summary", index=False)
    return buffer.getvalue()


def preview_dataframes(result: ExtractionResult) -> dict[str, pd.DataFrame]:
    """Convenience for the Streamlit UI — returns the four DataFrames keyed by sheet."""
    return {
        "Rooms": _rooms_df(result),
        "Walls": _walls_df(result),
        "Openings": _openings_df(result),
        "Summary": _summary_df(result),
    }
