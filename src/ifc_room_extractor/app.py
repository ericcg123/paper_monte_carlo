"""Streamlit UI for the IFC room/wall/opening extractor.

Run with::

    streamlit run src/ifc_room_extractor/app.py

The user uploads an IFC file, optionally enables the geometry fallback for
missing dimensions, clicks **Process file**, previews the four output sheets,
and downloads the Excel workbook.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import streamlit as st

# Allow running both as ``streamlit run app.py`` from the project folder and
# as a module from the repo root, by adding the project folder to sys.path.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

import ifcopenshell  # noqa: E402  (after sys.path tweak)

from ifc_extractor.excel import build_workbook, preview_dataframes  # noqa: E402
from ifc_extractor.extract import extract_model  # noqa: E402


st.set_page_config(
    page_title="IFC Room Extractor",
    page_icon="🏗️",
    layout="wide",
)

st.title("🏗️ IFC Room Extractor")
st.write(
    "Upload an IFC file (Ifc2x3 or Ifc4) to extract every room, the walls "
    "bounding it, and the openings (doors/windows) inside those walls. "
    "Download the result as a multi-sheet Excel workbook."
)

with st.sidebar:
    st.header("Options")
    compute_geometry = st.toggle(
        "Compute missing dimensions from geometry",
        value=False,
        help=(
            "If a wall or opening has no quantities/property sets, fall back "
            "to an axis-aligned bounding box from tessellated geometry. "
            "Slower — only enable for files with sparse quantity data."
        ),
    )
    st.caption(
        "All numeric values in the workbook are converted to **metres** "
        "regardless of the file's native unit."
    )

uploaded = st.file_uploader(
    "IFC file", type=["ifc"], accept_multiple_files=False
)

if uploaded is None:
    st.info("👆 Upload an `.ifc` file to begin.")
    st.stop()

st.write(f"**File:** `{uploaded.name}` ({uploaded.size / 1_048_576:.1f} MB)")

if not st.button("Process file", type="primary"):
    st.stop()

# ifcopenshell.open() needs a real path on disk.
with tempfile.NamedTemporaryFile(suffix=".ifc", delete=False) as tmp:
    tmp.write(uploaded.getvalue())
    tmp_path = tmp.name

try:
    with st.spinner("Parsing IFC file…"):
        try:
            model = ifcopenshell.open(tmp_path)
        except Exception as exc:
            st.error(f"Failed to parse IFC file: {exc}")
            st.stop()

    st.success(f"Parsed {model.schema} file with {len(model)} entities.")

    progress_bar = st.progress(0.0, text="Extracting spaces…")

    def _on_progress(current: int, total: int) -> None:
        if total > 0:
            progress_bar.progress(
                current / total, text=f"Processing space {current}/{total}"
            )

    with st.spinner("Extracting rooms, walls, and openings…"):
        result = extract_model(
            model,
            compute_geometry=compute_geometry,
            progress=_on_progress,
        )
    progress_bar.empty()

    # --- Summary metrics ----------------------------------------------------
    cols = st.columns(4)
    cols[0].metric("Rooms", result.total_spaces)
    cols[1].metric("Walls", result.total_walls)
    cols[2].metric("Doors", result.total_doors)
    cols[3].metric("Windows", result.total_windows)

    if result.warnings:
        with st.expander(f"⚠️ {len(result.warnings)} warning(s)", expanded=False):
            for warning in result.warnings:
                st.warning(warning)

    # --- Sheet previews -----------------------------------------------------
    previews = preview_dataframes(result)
    tabs = st.tabs(list(previews.keys()))
    for tab, (sheet_name, df) in zip(tabs, previews.items()):
        with tab:
            st.caption(f"{len(df)} row(s)")
            st.dataframe(df, use_container_width=True, hide_index=True)

    # --- Download button ----------------------------------------------------
    workbook_bytes = build_workbook(result)
    download_name = Path(uploaded.name).stem + "_rooms.xlsx"
    st.download_button(
        label="⬇️ Download Excel workbook",
        data=workbook_bytes,
        file_name=download_name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

finally:
    # Clean up the tempfile regardless of success/failure.
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
