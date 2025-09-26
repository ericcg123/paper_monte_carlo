# Paper Sorting Monte Carlo Simulation

A comprehensive Monte Carlo simulation framework for evaluating investment scenarios in paper sorting facilities.

## 🎯 Overview

This project models the financial performance of paper sorting facilities under uncertainty, using advanced stochastic modeling for pricing, yields, and operational parameters.

## 🔧 Key Features

- **Two-Level Stochastic Pricing**: Combines yearly market cycles with monthly seasonal patterns
- **Hierarchical Cash Flow Modeling**: Three-tier architecture (Financial → Operational → Micro)
- **Currency Risk Modeling**: EUR/NOK exchange rate fluctuations
- **Comprehensive Analysis**: NPV, IRR, probability distributions, and income statements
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

### **Input Processing**
- Mixed waste paper: 300 NOK/tonne
- Sorting into high-value fractions:
  - **De-ink**: 35% yield, EUR pricing (two-level stochastic)
  - **OCC**: 40% yield, EUR pricing (two-level stochastic)
  - **Beverage cartons**: 15% yield, NOK pricing (stable)
  - **Mix**: 10% yield, EUR pricing (two-level stochastic)

### **Cost Structure**
- Material costs: Upstream pricing
- Processing costs: Sorting (200 NOK/t) + Baling (350 NOK/t)
- Fixed operational expenses
- Corporate tax: 22% on EBIT with depreciation tax shield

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
- NPV distribution with confidence intervals
- IRR analysis and probability calculations
- Payback time estimation
- Income statement generation

### **Visualizations**
- Price distribution histograms
- Temporal variable analysis
- Revenue and cost breakdowns
- Free cash flow analysis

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
