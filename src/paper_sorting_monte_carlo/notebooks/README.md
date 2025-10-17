# Notebooks

This directory contains Jupyter notebooks for analyzing Monte Carlo simulation results.

## Notebooks

### `interactive_plotly_analysis.ipynb`
The main interactive analysis notebook for exploring simulation results. Contains comprehensive visualizations and detailed analysis of all scenarios.

**Use for:**
- Interactive data exploration
- Detailed analysis of simulation results
- Ad-hoc investigations

### `report_plots_norwegian.ipynb`
A focused notebook for generating publication-quality plots in Norwegian for reports and presentations.

**Use for:**
- Generating figures for reports
- Exporting plots as high-quality SVG files
- Creating Norwegian-language visualizations

**Features:**
- 🇳🇴 Norwegian labels and annotations
- 📊 ~100 bins for smooth histograms
- 📁 Automatic export to SVG format
- 🎨 Consistent styling with project color palette

**Generated Figures:**
1. NNV (NPV) Distribution
2. Free Cash Flow Over Time
3. EBITDA Over Time
4. Supplier Volume Distribution
5. Total Volume Distribution
6. Revenue and Operating Expenses Over Time

**Output:**
Figures are automatically saved to `~/Downloads/paper_sorting_figures/` in SVG format (outside the repository).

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
1. Open `report_plots_norwegian.ipynb`
2. Configure the scenario in the configuration cell (optional: customize `OUTPUT_DIR` path)
3. Run all cells
4. Find exported SVG files in your Downloads folder: `~/Downloads/paper_sorting_figures/`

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

