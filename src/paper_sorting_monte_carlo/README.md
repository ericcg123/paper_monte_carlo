# Paper Sorting Monte Carlo Simulation

A comprehensive Monte Carlo simulation framework for evaluating investment scenarios in paper sorting facilities.

## 🎯 Overview

This project models the financial performance of paper sorting facilities under uncertainty, using advanced stochastic modeling for pricing, yields, and operational parameters.

## 🔧 Key Features

- **Dynamic Multi-Supplier Modeling**: Automatically detects suppliers from scenario files 
- **Two-Level Stochastic Pricing**: Combines yearly market cycles with monthly seasonal patterns
- **Physically Consistent Yields**: Dirichlet distribution ensures yields sum to exactly 100%
- **Hierarchical Cash Flow Modeling**: Three-tier architecture (Financial → Operational → Micro)
- **Currency Risk Modeling**: EUR/NOK exchange rate fluctuations
- **Volume Trend Modeling**: Support for growing or declining volumes over time via `volume_growth_rate`
- **Dynamic Supplier Pricing**: Upstream prices vary monthly with market conditions (EUWID index)
- **Robust Terminal Value**: Multi-year averaging reduces sensitivity to single-year volatility
- **Smart IRR Calculation**: Only calculated for investment scenarios (capex ≥ 100k NOK)
- **Comprehensive Analysis**: NPV, IRR, probability distributions, and supplier breakdowns
- **YAML Configuration**: Scenario-based inputs with Pydantic validation

## 🏗️ Architecture

### **Core Components**
- **Monte Carlo Engine**: Orchestrates simulation with proper temporal handling
- **Sampling Engine**: Handles deterministic, stochastic, temporal, and composite variables
- **Cash Flow Hierarchy**: Modular financial modeling
- **Analysis Layer**: Interactive exploration and visualization

### **Two-Level Pricing Model**
- **Yearly Cycles**: Lognormal distribution for long-term market trends
- **Monthly Seasonality**: Beta-PERT distributions for seasonal patterns
- **Formula**: `price = yearly_cycle × monthly_seasonal_index`
- **Applied to**: De-ink, OCC, and Mix prices (EUR-denominated)

## 📊 Business Model

### **Upstream Supplier Network**
- **Dynamic Supplier Detection**: Automatically detects all suppliers from scenario YAML files
  - Looks for variables ending in `_volume` and matching `_price`
  - No code changes needed to add/remove suppliers between scenarios
- **Flexible Supplier Count**: Different scenarios can have different numbers of suppliers
  - **Status Quo Example**: 4 suppliers (~13,750 t/yr total)
  - **New Facility Example**: 5 suppliers (adds IVAR for increased volume)
- **Volume Variability**: Typically 5% normal distribution per supplier
- **Pricing Mechanisms**: 
  - **Dynamic pricing**: Varies monthly with EUWID index (mix_price × exchange_rate - supplier_deduction)
    - **Per-supplier deductions**: Each supplier can negotiate custom deduction rates
    - Example: `bir_ressurs_price_deduction: 440` (high deduction = low cost to you)
    - Example: `ivar_price_deduction: 200` (low deduction = high cost to you)
    - Falls back to global `baling_cost_for_pricing` if not specified
  - **Fixed pricing**: Deterministic contract prices (e.g., 200 NOK/t)
  - **Note**: Negative prices possible (tipping fees during low market conditions)

### **Input Processing**
- Mixed waste paper from multiple suppliers (volume varies by scenario)
- **Volume Trends**: Support for growing or declining volumes
  - Parameter: `volume_growth_rate` (annual growth/decline in incoming tonnage)
  - Example: -4% annual decline in status quo scenario
  - Automatically affects both revenue and variable opex
- Sorting into high-value fractions using **Dirichlet distribution** (ensures 100% total):
  - **De-ink**: 34-43% yield (varies by facility), EUR pricing (two-level stochastic)
  - **OCC**: 11% yield, EUR pricing (two-level stochastic)
  - **Beverage cartons**: 3% yield, NOK pricing (stable)
  - **Mix**: Residual (automatically calculated to reach 100%)

### **Cost Structure**

The cost model separates variable costs (material) from fixed operational expenses:

#### **Variable Costs** (scale with volume)
- **Material costs**: Volume-weighted supplier pricing for waste paper
  - Can be negative (tipping fees) during low market conditions
  - Automatically scales with volume growth trends
  - **Typical**: Varies with market conditions and supplier mix

#### **Fixed Operational Expenses** (itemized, NOK/year)
All processing costs are included in fixed opex - they do NOT scale per tonne:
- **Energy**: 800,000 (electricity for sorting and baling equipment)
- **Service & Maintenance**: 800,000 (equipment service, repairs, upkeep)
- **Fuel**: 250,000 (diesel for vehicles and equipment operation)
- **Baling Wire**: 600,000 (wire/string materials for baling operations)
- **Insurance**: 500,000 (facility and equipment insurance)
- **Total Fixed Opex**: 2,950,000 NOK/year

#### **Labor Costs** (shift-based structure)
- **3 workers per shift** (configurable for multi-shift operations)
- **Base annual wage**: 550,000 NOK/worker + 35% social costs
- **Saturday overflow work**: 2 workers when capacity constraints bind
- **Overtime premium**: 100% (double pay for Saturday work)
- **Workers paid during downtime** (can't be sent home during equipment failures)
- **Typical annual**: ~2,200,000 NOK (single shift)

#### **Supplier Pricing Parameters**
- **baling_cost_for_pricing**: 440 NOK/t (global default deduction)
  - Used ONLY in supplier price negotiations - NOT an actual P&L cost
  - Fallback value when supplier-specific deduction not defined
  - Actual processing costs are covered by fixed opex above
- **Per-supplier price deductions**: Flexible negotiation terms per supplier
  - Format: `{supplier}_price_deduction` (e.g., `bir_ressurs_price_deduction`)
  - Formula: `supplier_price = (mix_price_eur × exchange_rate) - supplier_deduction`
  - Enables different pricing terms for each supplier
  - Example use case: IVAR charges more (lower deduction) than Bir Ressurs

#### **Operational Constraints**
- **Sorting capacity**: 8-15 tonnes/hour (when actively sorting)
- **Effective sorting efficiency**: 75% (6 effective hours per 8-hour shift)
  - Time spent handling sorted material reduces active sorting time
  - Labor costs incurred for full 8-hour shifts
- **Unforeseen downtime**: 2-25% (equipment failures, maintenance)
- **Capacity management**: Base weekday capacity + Saturday overflow work (if enabled)
  - Overflow material bypasses sorting, sold directly as mix
  - Saturday shifts (1-4 per month) add processing capacity when overflow detected

#### **Financial Parameters**
- **Corporate tax**: 22% on EBIT with depreciation tax shield (20% declining balance)
- **Volume trends**: Automatically affect material costs (not fixed opex)

## 🚀 Quick Start

### **Setup**
```bash
# Install dependencies
uv sync

# Activate environment
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate    # Windows
```

### **Run Analysis**
```bash
# Start Jupyter notebook
jupyter notebook notebooks/01_complete_analysis.ipynb
```

### **Run Tests**
```bash
pytest tests/
```

## 📁 Project Structure

```
paper_sorting_monte_carlo/
├── README.md                    # This file
├── pyproject.toml              # Dependencies
├── notebooks/
│   └── 01_complete_analysis.ipynb  # Main analysis notebook
├── scenarios/
│   ├── base_case.yaml         # Base scenario
│   ├── optimistic.yaml         # Optimistic scenario
│   ├── pessimistic.yaml       # Pessimistic scenario
│   └── status_quo.yaml        # Status quo scenario
├── paper_sorting_sim/         # Core Python package
│   ├── models.py              # Pydantic models
│   ├── sampling.py            # Variable sampling
│   ├── montecarlo.py          # Monte Carlo engine
│   ├── financials.py           # NPV/IRR utilities
│   ├── io.py                  # YAML loading
│   └── cashflows/             # Cash flow models
│       ├── financial.py       # Financial level
│       ├── operational.py    # Operational level
│       └── micro.py          # Micro level
└── tests/                     # Unit tests
    ├── test_sampling.py
    ├── test_financials.py
    └── test_montecarlo.py
```

## 🔬 Usage Examples

### **Basic Simulation**
```python
from paper_sorting_sim.io import load_scenario
from paper_sorting_sim.montecarlo import run_monte_carlo

# Load scenario
scenario = load_scenario('scenarios/base_case.yaml')

# Run simulation
results = run_monte_carlo(scenario, n_iterations=1000)

# Analyze results
print(f"NPV: {results['npv'].mean():.0f} NOK")
print(f"IRR: {results['irr'].mean():.1f}%")
```

### **Custom Scenario**
```python
# Create custom scenario
scenario = Scenario(
    years=10,
    variables={
        'deink_price': Variable(
            kind='stochastic',
            composite=True,
            formula='cycle * season_index',
            components={
                'cycle': Component(
                    distribution='lognormal',
                    mean=120,
                    std=20
                ),
                'season_index': Component(
                    distribution='beta_pert',
                    monthly_params={
                        0: {'low': 0.8, 'mode': 1.0, 'high': 1.2}
                    }
                )
            }
        )
    }
)
```

## 📈 Analysis Features

### **Financial Metrics**
- **NPV distribution** with confidence intervals and terminal value breakdown
- **IRR analysis**: Only calculated for investment scenarios (capex ≥ 100k NOK)
  - Baseline operations (status quo) show "Not applicable" instead of misleading IRR
- **Terminal value**: Multi-year average FCF (last 2-3 years) reduces volatility
- **Payback time** estimation
- **Income statement** generation with depreciation and tax shields

### **Visualizations**
- Price distribution histograms
- Temporal variable analysis
- Revenue and cost breakdowns
- **Fixed opex breakdown** (itemized cost sanity check)
- **Labor cost analysis** (workforce structure, shift patterns, overtime impact)
- Free cash flow analysis
- Supplier volume and price analysis
- Volume vs capacity constraint plots

### **Scenario Comparison**
- Base case vs optimistic vs pessimistic
- Sensitivity analysis
- Risk assessment

## 🧪 Testing

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_sampling.py

# Run with coverage
pytest --cov=paper_sorting_sim
```

## 📚 Documentation

- **README.md**: This file - project overview and usage
- **Code Documentation**: Inline docstrings and type hints
- **Notebooks**: Interactive examples and analysis
- **Scenarios**: YAML configuration examples

## 🔧 Development

### **Adding New Variables**
1. Add to YAML scenario with proper unit documentation
2. Update cash flow functions to use new variable
3. No changes needed to Monte Carlo engine

### **Adding New Suppliers**
1. Add supplier volume and price variables to YAML scenario
2. For dynamic pricing suppliers:
   - Set price to `-1` in YAML (signals dynamic calculation)
   - Add `{supplier}_price_deduction` parameter (optional, uses global fallback if omitted)
3. For fixed pricing suppliers:
   - Set price to desired NOK/tonne value
4. Supplier automatically detected by Monte Carlo engine - no code changes needed
5. Supplier analysis automatically appears in notebooks

### **Adding New Distributions**
1. Add function in `sampling.py`
2. Add mapping in `DISTRIBUTIONS` dictionary
3. Immediately available in all scenarios

### **Adding New Analysis**
1. Extend `analyze_monte_carlo()` function in notebooks
2. Results structure provides all sampled inputs and outputs

## 📊 Performance

- **Scalability**: Linear with iterations and time horizon
- **Memory**: Stores all iteration results for post-analysis
- **Typical Runtime**: ~1000 iterations in seconds, ~100k iterations in minutes
- **Bottlenecks**: IRR calculation for complex cash flow patterns

## 🎯 Use Cases

- **Investment Analysis**: Evaluate paper sorting facility investments
- **Risk Assessment**: Understand financial risk under uncertainty
- **Scenario Planning**: Compare different business scenarios
- **Sensitivity Analysis**: Identify key drivers of financial performance

---

**Note**: This project is part of the BIRBedrift monorepo. See the root README for development guidelines and workflow.
