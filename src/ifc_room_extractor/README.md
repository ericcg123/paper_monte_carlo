# IFC Room Extractor

A Streamlit web app that ingests an IFC file (`Ifc2x3` or `Ifc4`) and produces
a structured Excel workbook describing every room (`IfcSpace`), the walls
bounding it, and the openings (doors/windows) within those walls — including
dimensions for both walls and openings.

## Quick start

```bash
pip install -r src/ifc_room_extractor/requirements.txt
streamlit run src/ifc_room_extractor/app.py
```

Then open the URL Streamlit prints (usually <http://localhost:8501>), upload an
`.ifc` file, click **Process file**, and download the resulting `.xlsx`.

## Output

The generated workbook contains four sheets:

| Sheet     | Granularity            | Key columns                                                                      |
| --------- | ---------------------- | -------------------------------------------------------------------------------- |
| Rooms     | one row per `IfcSpace` | GlobalId, Name, LongName, Number, Storey, NetFloorArea [m²], BoundingWallCount   |
| Walls     | one row per Room×Wall  | Room, Wall GlobalId/Name, Length/Height/Width [m], dimension_source, OpeningCount |
| Openings  | one row per opening    | Room, Wall, Type (Door/Window/Other), Width/Height [m], dimension_source         |
| Summary   | file-level metadata    | Schema, AuthoringTool, ProjectName, LengthUnit, counts, warnings                 |

A wall that bounds two rooms appears in two `Walls` rows (one per room) — this
is intentional so each room's bounding-wall list is self-contained.

## Strategy

IFC files are notoriously inconsistent across authoring tools, so the extractor
uses a layered approach with explicit fallbacks.

### Linking `IfcSpace` → bounding walls
Primary mechanism: **`IfcRelSpaceBoundary`** via the inverse attribute
`IfcSpace.BoundedBy`. Boundaries with `RelatedBuildingElement` typed as
`IfcWall` (which also covers `IfcWallStandardCase`) are kept; virtual
boundaries (`PhysicalOrVirtualBoundary == "VIRTUAL"`) are skipped, and walls
appearing in multiple 2nd-level boundaries are de-duplicated per space.

If a file has no `IfcRelSpaceBoundary` data at all, the app surfaces a warning
on the **Summary** sheet (re-export with space boundaries enabled) rather than
attempting heuristic geometric matching, which is brittle and slow.

### Linking wall → openings
Canonical IFC chain via inverse attributes:

```
IfcWall.HasOpenings  →  IfcRelVoidsElement.RelatedOpeningElement
                    →  IfcOpeningElement.HasFillings
                    →  IfcRelFillsElement.RelatedBuildingElement  (IfcDoor | IfcWindow)
```

### Dimension extraction (fallbacks, in order)
1. `Qto_*BaseQuantities` (`Length`/`Height`/`Width` for walls;
   `OverallWidth`/`OverallHeight` for openings) via
   `ifcopenshell.util.element.get_psets(elem, qtos_only=True)`.
2. Direct attributes on `IfcDoor`/`IfcWindow`: `OverallWidth`, `OverallHeight`.
3. Property-set scan for keys matching `length|height|width` (case-insensitive).
4. **Geometry fallback** (UI toggle): tessellate via `ifcopenshell.geom`,
   compute axis-aligned bounding box, and derive `length = max(Δx, Δy)`,
   `height = Δz`, `width = min(Δx, Δy)`.

The dimension source used for each row is recorded in the
`dimension_source` column for traceability.

### Units
The project's length unit is read via
`ifcopenshell.util.unit.calculate_unit_scale(model)` and **all numeric outputs
are converted to metres** regardless of the file's native unit (mm, ft, …).
The native unit is reported on the Summary sheet.
