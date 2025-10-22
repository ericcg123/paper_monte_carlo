"""
Temporary script to rebuild the notebook with correct cell order.
This will be deleted after use.
"""
import json
from pathlib import Path

# Read the template structure
cells = [
    {
        "cell_type": "markdown",
        "metadata": {},
        "source": [
            "# Figurer for Rapport - Papirsortering Monte Carlo\n",
            "\n",
            "Dette notatet genererer publikasjonsklare figurer på norsk for bruk i rapporter.\n",
            "Figurene kan eksporteres som SVG-filer for høy kvalitet i dokumenter."
        ]
    },
    {
        "cell_type": "markdown",
        "metadata": {},
        "source": ["## Oppsett og Importering"]
    },
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [
            "# Standard imports\n",
            "import sys\n",
            "import os\n",
            "import numpy as np\n",
            "import pandas as pd\n",
            "from pathlib import Path\n",
            "\n",
            "# Plotly imports\n",
            "import plotly.graph_objects as go\n",
            "import plotly.express as px\n",
            "from plotly.subplots import make_subplots\n",
            "import plotly.io as pio\n",
            "\n",
            "# Enable tqdm notebook widgets\n",
            "from tqdm.notebook import tqdm\n",
            "\n",
            "# Add parent directory to path for imports\n",
            "sys.path.append('..')\n",
            "\n",
            "# Import analysis functions\n",
            "from analysis import (\n",
            "    print_header, print_section,\n",
            "    analyze_financial_metrics, analyze_suppliers, analyze_cash_flows_over_time,\n",
            "    analyze_input_distributions, analyze_capacity_constraints, analyze_temporal_variables\n",
            ")\n",
            "\n",
            "# Import simulation modules\n",
            "from paper_sorting_sim.io import load_scenario\n",
            "from paper_sorting_sim.montecarlo import run_monte_carlo\n",
            "\n",
            "# Custom color palette\n",
            "custom_palette = [\n",
            "    \"#E9993E\",  # Butterscotch\n",
            "    \"#ECEDED\",  # Anti-flash white\n",
            "    \"#FFFFFF\",  # White\n",
            "    \"#E10025\",  # Red\n",
            "    \"#384044\",  # Outer space\n",
            "    \"#3C4453\",  # Charcoal\n",
            "    \"#7F8284\"   # Gray\n",
            "]\n",
            "\n",
            "# Set Plotly template\n",
            "pio.templates[\"custom\"] = go.layout.Template(\n",
            "    layout=go.Layout(\n",
            "        colorway=custom_palette,\n",
            "        font=dict(family=\"Arial, sans-serif\", size=12),\n",
            "        title=dict(font=dict(size=16, color=custom_palette[4])),\n",
            "        paper_bgcolor=\"white\",\n",
            "        plot_bgcolor=\"white\"\n",
            "    )\n",
            ")\n",
            "pio.templates.default = \"custom\"\n",
            "\n",
            "print(\"✅ Alle importeringer vellykkede!\")\n",
            "print(f\"🎨 Tilpasset fargepalett lastet: {len(custom_palette)} farger\")\n",
            "print(\"📊 Plotly mal konfigurert\")"
        ]
    }
]

# Create minimal notebook structure
notebook = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3"
        },
        "language_info": {
            "name": "python",
            "version": "3.11.0"
        }
    },
    "nbformat": 4,
    "nbformat_minor": 4
}

# Write to file
output_path = Path("report_plots_norwegian.ipynb")
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(notebook, f, indent=1, ensure_ascii=False)

print(f"Created notebook with {len(cells)} cells")

