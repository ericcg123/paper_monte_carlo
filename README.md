# Paper Sorting Simulation

This project provides a Monte Carlo simulation framework for evaluating investment scenarios for a paper sorting facility.

The goal is to explore different courses of action (e.g., keeping the existing plant, rebuilding, or switching feedstock) under uncertainty.
The framework models NPV and IRR across thousands of random simulations, based on both deterministic and stochastic input variables.

## 🔧 Key Features

- **Scenario-based inputs**: Defined in YAML files, validated with Pydantic models.
- **Stochastic variables**: Support for different probability distributions (normal, uniform, beta PERT, Student's t), including temporal variables with monthly seasonality and composite variables with two-level pricing models (yearly cycles + monthly seasonal indices).
- **Currency modeling**: EUR/NOK exchange rate risk for European market sales.
- **Detailed cost structure**: Separates material costs, sorting costs, baling costs, and fixed opex.
- **Hierarchical cash flow models**:
  - **Micro level**: fine-grained cost drivers (sorting cost per tonne, baling cost per tonne).
  - **Operational level**: monthly revenues (yield-based fractions) and detailed operating costs.
  - **Financial level**: proper EBITDA → EBIT → Tax → Free Cash Flow sequence with depreciation.
- **Monte Carlo engine**: Samples variables, runs cash flow models, aggregates results.
- **Exploration notebooks**: Designed for iterative analysis, visualization, and comparison of scenarios.

## 📁 Project Structure

```
paper_sorting_sim/
│
├── notebooks/            # Jupyter notebooks for exploration & visualization
├── scenarios/            # Scenario definitions in YAML (base, optimistic, pessimistic)
├── paper_sorting_sim/    # Core package
│   ├── models.py         # Pydantic models for Variable and Scenario
│   ├── sampling.py       # Distribution mapping and variable sampling logic
│   ├── financials.py     # NPV and IRR utilities
│   ├── montecarlo.py     # Monte Carlo simulation engine
│   ├── io.py             # YAML/JSON scenario loading
│   └── cashflows/        # Hierarchical cash flow models
│       ├── micro.py        # Micro-level drivers (sorting costs, baling costs)
│       ├── operational.py  # Yield-based revenues and detailed opex breakdown
│       └── financial.py    # EBITDA → Tax → Free cash flow with depreciation
├── tests/                # Unit tests for sampling, financials, and simulation
├── pyproject.toml        # Environment setup (uv, Poetry-compatible)
└── README.md
```

## 🏗️ Technical Architecture

### Overview

This Monte Carlo simulation framework evaluates investment scenarios for paper sorting facilities by modeling cash flows under uncertainty. The system operates on **monthly resolution** internally while presenting results on an **annual basis** for decision-making.

### Core Design Principles

1. **Hierarchical Cash Flow Modeling**: Three-tier architecture (Financial → Operational → Micro)
2. **Monthly Granularity**: Captures seasonality and detailed temporal patterns
3. **Stochastic Modeling**: Supports both deterministic and probabilistic input variables
4. **Unit Consistency**: All NOK values in plain numbers, proper rate conversions
5. **Scenario-Based**: YAML-defined scenarios with Pydantic validation

### Data Flow Architecture

```
YAML Scenario → Pydantic Models → Monte Carlo Engine → Cash Flow Hierarchy → Financial Metrics
     ↓              ↓                    ↓                     ↓                  ↓
Input Variables  Validation        Variable Sampling    Monthly Cash Flows    NPV/IRR Results
```

### Component Architecture

#### 1. **Input Layer** (`scenarios/`, `io.py`, `models.py`)
- **Purpose**: Define and validate simulation scenarios
- **Key Components**:
  - `Scenario`: Container for all simulation parameters (years, variables, cash flow model)
  - `Variable`: Defines input parameters (deterministic/stochastic, units, distributions)
  - YAML scenarios with explicit unit documentation
- **Units**: All variables clearly documented (NOK, NOK/tonne, tonnes/year, annual rates)

#### 2. **Sampling Engine** (`sampling.py`)
- **Purpose**: Convert variable definitions into sampled values for each Monte Carlo iteration
- **Key Function**: `sample_variable()` handles deterministic, stochastic, temporal, and composite variables
- **Distributions**: Normal, uniform, beta PERT (for prices), Student's t (for exchange rates)
- **Temporal Support**: Monthly price schedules with different distribution parameters for each month
- **Composite Variables**: Two-level stochastic pricing model combining yearly cycles (lognormal) with monthly seasonal indices (beta PERT)

#### 3. **Cash Flow Hierarchy** (`cashflows/`)
Three-tier hierarchical structure for maintainable and extensible cash flow modeling:

**Financial Level** (`financial.py`):
- Proper EBITDA → EBIT → Tax → Free Cash Flow calculation
- Corporate tax on operational income with depreciation tax shield
- Handles capex (period 0) vs operational periods (1+)
- Declining balance depreciation method

**Operational Level** (`operational.py`):
- `monthly_revenue()`: Yield-based revenue from sorted paper fractions (deink, OCC, beverage carton, mix)
- Currency conversion: EUR prices → NOK revenue using exchange rates
- `monthly_opex()`: Material costs + sorting costs + baling costs + fixed opex
- Detailed cost breakdown with volume-dependent processing costs

**Micro Level** (`micro.py`):
- `sorting_cost_per_tonne()`: 200 NOK/tonne (applies to sortable volume)
- `baling_cost_per_tonne()`: 350 NOK/tonne (applies to all processed volume)
- Deterministic cost functions (placeholders for future micro-drivers)

#### 4. **Monte Carlo Engine** (`montecarlo.py`)
- **Purpose**: Orchestrate the entire simulation process
- **Key Process**:
  1. Sample non-temporal variables once per iteration
  2. Sample temporal and composite variables (prices) for each operational month
  3. Generate monthly cash flows with proper tax calculation
  4. Calculate NPV (with proper monthly discount rate conversion)
  5. Calculate IRR (convert monthly result to annual, with bounds checking)
  6. Return results with sampled inputs and calculated outputs
- **Temporal Handling**: Prices vary monthly via temporal or composite variables, other variables constant per iteration
- **Rate Conversions**: 
  - Annual → Monthly: `(1 + annual_rate)^(1/12) - 1`
  - Monthly → Annual: `(1 + monthly_rate)^12 - 1`

#### 5. **Financial Utilities** (`financials.py`)
- **NPV**: Standard net present value calculation with monthly cash flows
- **IRR**: Internal rate of return using scipy root-finding (handles edge cases)

#### 6. **Analysis Layer** (`notebooks/`)
- **Purpose**: Interactive exploration and visualization
- **Key Features**:
  - NPV distribution plot with 95% confidence intervals
  - IRR summary statistics (plot removed due to extreme values)
  - Probability calculations (e.g., P(NPV > 0))
  - Payback time estimation
  - Seasonal price distribution analysis for temporal and composite variables
  - Clean visualizations without scientific notation, proper unit labeling (EUR/tonne vs NOK/tonne)

### Key Technical Decisions

#### **Monthly Resolution with Annual Presentation**
- **Why**: Captures seasonal patterns while presenting familiar annual metrics
- **Implementation**: All calculations monthly, results converted to annual basis
- **Rate Handling**: Proper compound rate conversions (not simple division/multiplication)

#### **Hierarchical Cash Flow Design**
- **Why**: Separation of concerns, extensibility, maintainability
- **Structure**: Financial calls Operational calls Micro
- **Benefit**: Easy to modify specific cost components without affecting entire system

#### **Unit Consistency Strategy**
- **Approach**: Explicit unit documentation in YAML comments and function docstrings
- **Standards**: Plain NOK numbers, EUR/tonne for European market prices, NOK/tonne for Norwegian prices, tonnes/year for volumes
- **Currency Handling**: EUR prices converted to NOK using stochastic exchange rates
- **Validation**: Clear parameter documentation prevents unit mix-ups

#### **Two-Level Stochastic Pricing Model**
- **Purpose**: Model realistic price volatility with both yearly trends and monthly seasonality
- **Structure**: `composite` variables with `cycle` (yearly) and `season_index` (monthly) components
- **Formula**: `price = yearly_cycle * monthly_seasonal_index`
- **Implementation**: 
  - Yearly cycle: Lognormal distribution (captures long-term price trends)
  - Monthly indices: Beta-PERT distributions (captures seasonal patterns within the year)
  - Applied to: De-ink, OCC, and Mix prices (EUR-denominated paper fractions)
- **Benefits**: More realistic price modeling than simple temporal variables, capturing both market cycles and seasonal demand patterns

#### **Pydantic Validation**
- **Purpose**: Ensure scenario integrity and catch configuration errors early
- **Benefits**: Type safety, automatic validation, clear error messages

#### **Paper Sorting Business Model**
- **Input**: Mixed waste paper purchased at low cost (300 NOK/tonne)
- **Processing**: Sorting into high-value fractions with specific yields:
  - De-ink: 35% yield, sold in EUR (two-level stochastic pricing: yearly cycles + monthly seasonality)
  - OCC (cardboard): 40% yield, sold in EUR (two-level stochastic pricing: yearly cycles + monthly seasonality)  
  - Beverage cartons: 15% yield, sold in NOK (stable premium pricing)
  - Mix (residual): 10% yield, sold in EUR (two-level stochastic pricing: yearly cycles + monthly seasonality)
- **Costs**: Material + Sorting (200 NOK/tonne) + Baling (350 NOK/tonne) + Fixed opex
- **Currency Risk**: EUR sales subject to EUR/NOK exchange rate fluctuations
- **Tax Treatment**: Corporate tax (22%) on EBIT with depreciation tax shield

### Extending the System

#### **Adding New Variables**
1. Add to YAML scenario with proper unit documentation
2. Update cash flow functions to use new variable
3. No changes needed to Monte Carlo engine or models

#### **Adding New Cash Flow Models**
1. Create new function in appropriate hierarchy level
2. Reference in scenario `cashflow_model` field
3. System automatically uses new model

#### **Adding New Distributions**
1. Add function in `sampling.py` (e.g., `beta_pert()`, `students_t()`)
2. Add mapping in `DISTRIBUTIONS` dictionary
3. Immediately available in all scenarios with temporal and composite variable support

#### **Adding New Analysis**
1. Extend `analyze_monte_carlo()` function in notebooks
2. Results structure provides all sampled inputs and calculated outputs

### Performance Characteristics

- **Scalability**: Linear with iterations and time horizon
- **Memory**: Stores all iteration results for post-analysis
- **Typical Runtime**: ~1000 iterations in seconds, ~100k iterations in minutes
- **Bottlenecks**: IRR calculation (scipy root-finding) for complex cash flow patterns

### Error Handling

- **Input Validation**: Pydantic models catch configuration errors
- **Mathematical Edge Cases**: IRR returns NaN for invalid cash flow patterns
- **Unit Mismatches**: Prevented by explicit documentation and validation
- **Missing Variables**: Clear error messages from dictionary access

This architecture provides a robust, extensible foundation for paper sorting facility investment analysis while maintaining simplicity and clear separation of concerns.

## Setup

### First-time Setup

```bash
# Create virtual environment
uv venv .venv

# Activate environment
source .venv/bin/activate   # Linux/Mac
.venv\Scripts\activate      # Windows

# Install dependencies
uv sync

# Add kernel for Jupyter notebooks (one-time setup)
python -m ipykernel install --user --name=paper-sorting-sim
```

### Daily Usage

```bash
# Activate environment
source .venv/bin/activate   # Linux/Mac
.venv\Scripts\activate      # Windows

# Run tests
pytest tests/

# Start Jupyter (select 'paper-sorting-sim' kernel)
jupyter notebook
```
