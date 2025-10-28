# Notebooks

This directory contains Jupyter notebooks for analyzing Monte Carlo simulation results.

## Notebooks

### `interactive_plotly_analysis.ipynb`
The main interactive analysis notebook for exploring simulation results. Contains comprehensive visualizations and detailed analysis of all scenarios.

**Use for:**
- Interactive data exploration
- Detailed analysis of simulation results
- Ad-hoc investigations

### `report_plots.ipynb`
A focused notebook for generating publication-quality plots in Norwegian for reports and presentations.

**Use for:**
- Generating figures for reports
- Exporting plots as high-quality SVG files
- Creating Norwegian-language visualizations

**Features:**
- 🇳🇴 Norwegian labels and annotations
- 📁 Automatic export to SVG format
- 🎨 Consistent styling with project color palette

**Generated Figures:**
1. Sesongmønstre i Temporale Variabler (Seasonal Patterns in Temporal Variables)
   - Excludes energy cost to focus on price variables
   - Shows monthly patterns for Deink, OCC, and Mix prices
   - Includes peak and trough annotations

**Output:**
Figures are automatically saved to `output/` subdirectory in SVG format.

## Setup

Ensure you have all dependencies installed, including `kaleido` for SVG export:

```bash
cd src/paper_sorting_monte_carlo
uv pip install -e .
```

## Usage

### For Interactive Analysis:
```bash
jupyter notebook interactive_plotly_analysis.ipynb
```

### For Report Figures:
1. Open `report_plots.ipynb`
2. Configure the scenario in the configuration cell (default: `new_facility_increased_volume.yaml`)
3. Run all cells
4. Find exported SVG files in `output/` subdirectory

### Changing Scenarios:
Edit the `SCENARIO_NAME` variable in the configuration cell:
- `'status_quo'` - Current operations
- `'new_facility_increased_volume'` - New facility with volume growth
- `'new_facility_same_volume'` - New facility without volume growth
- `'baling_only'` - Baling operations only

## File Naming Convention

Exported figures follow this pattern:
```
{scenario_name}_{plot_type}.svg
```

Example: `status_quo_nnv_fordeling.svg`

