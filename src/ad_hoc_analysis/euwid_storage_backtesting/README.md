# De-ink Storage Strategy Backtesting

Analyzes the profitability of storing de-ink paper fraction to exploit seasonal price variations using historical EUWID price data (2017-2025).

## Overview

This project provides a backtesting framework to evaluate storage strategies for de-ink, the most valuable sorted paper fraction. The goal is to identify optimal strategies and breakeven storage costs by:

1. **Accumulating** de-ink inventory during statistically low-price months (winter)
2. **Releasing** inventory gradually during high-price months (summer/fall)
3. **Calculating** profitability accounting for storage costs and physical space requirements

## Key Findings

Based on analysis of production scenario (13,000 tonnes mix/year → 4,420 tonnes de-ink/year):

### Best Strategy: Store Dec-Mar (4 months)
- **Profit potential:** 54,000 NOK/year (at zero storage cost)
- **Breakeven storage cost:** 16.7 NOK/t/month
- **Storage requirements:** 1,473 tonnes max inventory (1,842 bales, 684 m²)
- **Investment budget:** ~1.5 million NOK (5-year payback)

### Viability
✅ **Viable if:**
- On-site space available (no rental costs)
- Simple weather-protected storage (pole barn, tarps)
- Achievable cost: 10-20 NOK/t/month

❌ **Not viable if:**
- Must rent standard warehouse (80-135 NOK/t/month)
- Costs exceed breakeven by 5-8x

## Project Structure

```
euwid_storage_backtesting/
├── data/
│   └── 2025-09-15 EUWID.csv       # Historical price data
├── output/                         # Generated SVG plots (gitignored)
├── data_loader.py                  # Data loading and preprocessing
├── strategies.py                   # Gradual accumulation strategy
├── backtesting.py                  # Simulation engine
├── metrics.py                      # Performance metrics and breakeven
├── space_calculator.py             # Physical space calculations
├── visualization.py                # Plotly plotting functions (Norwegian labels)
├── analyse.ipynb                   # Main analysis notebook (Norwegian)
├── pyproject.toml                  # UV dependencies
└── README.md                       # This file
```

## Quick Start

### 1. Install Dependencies

Using UV (recommended):
```bash
uv sync
```

Or using pip:
```bash
pip install -r requirements.txt  # (generate from pyproject.toml if needed)
```

Dependencies:
- pandas >= 2.0.0
- numpy >= 1.24.0
- plotly >= 5.18.0
- kaleido >= 0.2.1 (for SVG export)
- jupyter >= 1.0.0

### 2. Run Analysis

Open and run the notebook:
```bash
jupyter notebook analyse.ipynb
```

The notebook includes:
1. **Configuration:** Set production volumes, EUR/NOK rate, bale specifications
2. **Data overview:** EUWID prices and seasonal patterns
3. **Strategy simulation:** Backtest gradual accumulation strategies
4. **Profitability analysis:** Profit vs storage cost curves
5. **Breakeven analysis:** Identify maximum viable storage costs
6. **Space requirements:** Calculate bales, floor space, investment budgets
7. **Conclusions:** Recommendations based on findings

### 3. Output

All plots are automatically saved to `output/` as SVG files for report inclusion.

## Configuration

Key parameters (editable at notebook start):

```python
# Production volumes
MIX_TONN_PER_AAR = 13_000           # Annual mix input
DEINK_UTBYTTEPROSENT = 0.34         # De-ink extraction rate

# Economic parameters
EUR_TIL_NOK = 11.5                  # Exchange rate
MAKS_LAGRINGSTID_MAANEDER = 12      # Max holding period

# Physical specifications
BALLE_VEKT_TONN = 0.8               # Bale weight (tonnes)
BALLE_VOLUM_M3 = 1.3                # Bale volume (m³)
```

## Methodology

### Backtesting Approach
- **Walk-forward testing:** No look-ahead bias, uses only historical data
- **Monthly resolution:** Matches EUWID data frequency
- **Profit calculation:** `(sell_price - store_price) * EUR_NOK - storage_costs`
- **Processing costs excluded:** Operational costs occur regardless of storage

### Strategy: Gradual Accumulation
1. **Accumulate phase:** Store production during specified months (e.g., Dec-Mar)
2. **Release phase:** Gradually sell inventory over extended period (e.g., Apr-Oct)
3. **Inventory limits:** Constrained by months of production (e.g., 4 months = 1,473 tonnes)

## Data

**Source:** EUWID price index for paper fractions

**Period:** June 2017 - August 2025 (99 months)

**Fractions:**
- **Mix:** Upstream mixed paper price
- **De-ink:** Downstream de-ink price (target for storage)
- **OCC:** Downstream OCC price (reference)

**Format:** European CSV (semicolon separator, comma decimal)

## Integration with Monte Carlo

This backtesting framework informs the main paper sorting Monte Carlo simulation by:
- Providing historical price distributions for de-ink
- Identifying viable storage cost parameters
- Quantifying storage profitability for scenario inclusion

Results can be integrated into YAML scenario files in `src/paper_sorting_monte_carlo/scenarios/`.

## License

Internal BIR Bedrift analysis project.

## Contact

For questions about this analysis, refer to the paper sorting Monte Carlo project documentation or contact the project team.
