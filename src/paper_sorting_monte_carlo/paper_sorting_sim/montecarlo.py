"""
Monte Carlo simulation engine.

The main driver function orchestrates:
- Sampling all input variables.
- Calling the monthly cash flow model.
- Calculating financial metrics (NPV, IRR).
- Returning results in a structured form.
"""

import numpy as np
from typing import Optional
from .models import Scenario
from .sampling import sample_variable
from .financials import npv, irr
from .cashflows.financial import calculate_terminal_value
from .cashflows import financial

try:
    # Try to import notebook version first (for Jupyter)
    from tqdm.notebook import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    try:
        # Fall back to regular tqdm (for terminal)
        from tqdm import tqdm
        TQDM_AVAILABLE = True
    except ImportError:
        TQDM_AVAILABLE = False

def run_monte_carlo(scenario: Scenario, n_iter: int = 1000, seed: Optional[int] = None, show_progress: bool = True) -> list[dict]:
    """Run Monte Carlo simulation with monthly temporal price sampling.

    Args:
        scenario: The scenario definition with variables and cash flow model
        n_iter: Number of iterations to run
        seed: Optional random seed for reproducibility
        show_progress: Whether to display progress bar with time estimation (default: True)

    Returns:
        List of dictionaries with NPV (NOK), IRR (annual rate), and input variables
        
    Note:
        - All cash flows calculated monthly, then NPV/IRR converted to annual basis
        - NPV in plain NOK (not thousands or millions)
        - IRR as annual rate (e.g., 0.15 = 15% per year)
        - Temporal variables (prices) sampled for each month
        - Progress bar requires tqdm package (pip install tqdm)
    """
    if seed is not None:
        np.random.seed(seed)

    total_periods = scenario.years * 12
    results = []
    
    # Setup progress bar if available and requested
    if show_progress and TQDM_AVAILABLE:
        iterator = tqdm(range(n_iter), 
                       desc=f"Running {scenario.name}", 
                       unit="iteration",
                       ncols=100,
                       bar_format='{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]')
    else:
        iterator = range(n_iter)
    
    for _ in iterator:
        # Sample non-temporal variables once per iteration
        base_params = {}
        
        # Check if we have yield variables that should be sampled jointly with Dirichlet
        yield_vars = ['deink_yield', 'occ_yield', 'beverage_carton_yield']
        has_all_yields = all(var_name in scenario.variables for var_name in yield_vars)
        
        for name, var in scenario.variables.items():
            if not var.temporal and not var.composite:
                # Skip individual yield sampling if we're using Dirichlet
                if has_all_yields and name in yield_vars:
                    continue
                base_params[name] = sample_variable(var)
        
        # Sample yields jointly using Dirichlet distribution if all yield variables are present
        if has_all_yields:
            from .sampling import sample_dirichlet_yields
            
            # Get mean values from the variable definitions
            deink_var = scenario.variables['deink_yield']
            occ_var = scenario.variables['occ_yield']
            beverage_var = scenario.variables['beverage_carton_yield']
            
            # Check if all yields are deterministic (e.g., baling-only with no sorting)
            all_deterministic = (
                deink_var.kind == 'deterministic' and 
                occ_var.kind == 'deterministic' and 
                beverage_var.kind == 'deterministic'
            )
            
            if all_deterministic:
                # Use exact deterministic values (bypass Dirichlet sampling)
                base_params['deink_yield'] = deink_var.value
                base_params['occ_yield'] = occ_var.value
                base_params['beverage_carton_yield'] = beverage_var.value
            else:
                # Extract means from the variable definitions (handle both stochastic and deterministic)
                # For deterministic variables, use the 'value' field; for stochastic, use 'loc' from params
                if deink_var.kind == 'deterministic':
                    deink_mean = deink_var.value
                else:
                    deink_mean = deink_var.params.get('loc', 0.34)
                
                if occ_var.kind == 'deterministic':
                    occ_mean = occ_var.value
                else:
                    occ_mean = occ_var.params.get('loc', 0.11)
                
                if beverage_var.kind == 'deterministic':
                    beverage_mean = beverage_var.value
                else:
                    beverage_mean = beverage_var.params.get('loc', 0.03)
                
                # Sample yields jointly (ensures they sum to 1.0)
                deink_yield, occ_yield, beverage_yield, mix_yield = sample_dirichlet_yields(
                    deink_mean, occ_mean, beverage_mean, concentration=500.0
                )
                
                # Store sampled yields in base_params
                base_params['deink_yield'] = deink_yield
                base_params['occ_yield'] = occ_yield
                base_params['beverage_carton_yield'] = beverage_yield
                # Note: mix_yield is calculated in operational.py, but we could store it for reference
        
        # Calculate supplier prices after sampling base variables
        from .cashflows.operational import calculate_supplier_prices
        base_params = calculate_supplier_prices(base_params)
        
        # Sample yearly cycles for composite variables at the start of each year
        yearly_cycles = {}
        for year in range(scenario.years):
            for name, var in scenario.variables.items():
                if var.composite and var.components:
                    cycle_var = var.components.get("cycle")
                    if cycle_var and cycle_var.temporal == "yearly":
                        # Sample cycle value for this year
                        cycle_key = f"{name}_year_{year}"
                        yearly_cycles[cycle_key] = sample_variable(cycle_var)
        
        # Generate monthly cash flows with temporal price sampling
        cashflows_list = []
        revenue_list = []  # Store monthly revenues for time series analysis
        opex_list = []     # Store monthly opex for time series analysis
        terminal_fcf_values = []  # Store final years FCF for terminal value calculation
        
        # Initialize storage tracking for deink fraction
        deink_inventory = 0.0  # Current inventory in tonnes
        storage_decisions = []  # Track storage stats per period
        
        # Calculate terminal value from ALL operational years (excluding capex period)
        # This avoids: (1) capex distortion, (2) end-of-period artifacts (forced inventory sales)
        # Strategy: Average FCF from month 1 (first operational month) through end of simulation
        terminal_start_period = 1  # Start from first operational month (month 0 is capex)
        terminal_end_period = scenario.years * 12  # Last month of simulation
        
        for period in range(total_periods):
            if period == 0:
                # Capex period
                cashflows_list.append(-base_params["capex"])
            else:
                # Sample temporal variables for this specific month
                period_params = base_params.copy()
                
                # Determine current year for yearly cycles
                current_year = (period - 1) // 12
                current_yearly_cycles = {}
                
                for name, var in scenario.variables.items():
                    if var.temporal or var.composite:
                        if var.composite:
                            # For composite variables, use yearly cycle + monthly season
                            cycle_key = f"{name}_year_{current_year}"
                            if cycle_key in yearly_cycles:
                                current_yearly_cycles[name] = yearly_cycles[cycle_key]
                            period_params[name] = sample_variable(var, period-1, current_yearly_cycles)
                        else:
                            # Regular temporal variables (monthly)
                            period_params[name] = sample_variable(var, period-1)
                
                # Calculate supplier prices with current period's temporal variables (mix_price, exchange_rate)
                # This ensures supplier prices vary monthly with market conditions
                from .cashflows.operational import calculate_supplier_prices, populate_upstream_aggregates, monthly_revenue, monthly_opex
                period_params = calculate_supplier_prices(period_params)
                
                # Ensure supplier aggregation is calculated for this period
                period_params = populate_upstream_aggregates(period_params)
                
                # Get deink yearly cycle for storage decision (if available)
                deink_cycle_key = f"deink_price_year_{current_year}"
                deink_yearly_cycle = yearly_cycles.get(deink_cycle_key, None)
                
                # Calculate cash flow components for this period
                revenue, new_inventory, storage_stats = monthly_revenue(
                    period_params, period, deink_inventory, 
                    scenario, deink_yearly_cycle, total_periods
                )
                deink_inventory = new_inventory
                storage_decisions.append(storage_stats)
                
                opex = monthly_opex(period_params, period)
                cf = financial.free_cashflow(period_params, period, revenue, opex)
                
                # Store all components
                cashflows_list.append(cf)
                revenue_list.append(revenue)
                opex_list.append(opex)
                
                # Collect final years FCF values for terminal value calculation (multi-year average)
                if terminal_start_period <= period <= terminal_end_period:
                    terminal_fcf_values.append(cf)
        
        # Calculate terminal value based on multi-year average FCF (reduces single-year volatility)
        if terminal_fcf_values:
            terminal_avg_fcf = sum(terminal_fcf_values) / len(terminal_fcf_values)
            terminal_value = calculate_terminal_value(terminal_avg_fcf, base_params, scenario.years)
        else:
            terminal_avg_fcf = 0.0
            terminal_value = 0.0
        
        # Calculate financial metrics including terminal value
        monthly_discount_rate = (1 + base_params["discount_rate"]) ** (1/12) - 1
        detailed_npv = npv(monthly_discount_rate, cashflows_list)
        total_npv = detailed_npv + terminal_value
        
        # Only calculate IRR if there's a meaningful investment (capex >= 100k NOK)
        CAPEX_THRESHOLD = 100000  # 100k NOK minimum to calculate IRR
        if base_params["capex"] >= CAPEX_THRESHOLD:
            monthly_irr = irr(cashflows_list)
            irr_val = (1 + monthly_irr) ** 12 - 1 if not np.isnan(monthly_irr) else np.nan
        else:
            # No meaningful investment, IRR is not applicable
            irr_val = np.nan
        
        # Calculate final aggregated parameters for results
        # Use the last period's parameters which have temporal variables sampled
        from .cashflows.operational import calculate_supplier_prices, populate_upstream_aggregates
        
        # Sample temporal variables for the final period to get representative prices
        final_period_params = base_params.copy()
        current_year = (total_periods - 1) // 12
        current_yearly_cycles = {}
        
        for name, var in scenario.variables.items():
            if var.temporal or var.composite:
                if var.composite:
                    cycle_key = f"{name}_year_{current_year}"
                    if cycle_key in yearly_cycles:
                        current_yearly_cycles[name] = yearly_cycles[cycle_key]
                    final_period_params[name] = sample_variable(var, total_periods-1, current_yearly_cycles)
                else:
                    final_period_params[name] = sample_variable(var, total_periods-1)
        
        # Now calculate supplier prices with temporal variables available
        final_params = calculate_supplier_prices(final_period_params)
        final_params = populate_upstream_aggregates(final_params)
        
        # Fix energy_cost_annual: store the true annual cost (cycle value), not monthly-annualized rate
        # The cycle value represents the true annual energy cost with yearly price variation
        if 'energy_cost_annual' in scenario.variables:
            energy_var = scenario.variables['energy_cost_annual']
            if energy_var.composite and 'cycle' in energy_var.components:
                # Get the yearly cycle value for the current year
                energy_cycle_key = f"energy_cost_annual_year_{current_year}"
                if energy_cycle_key in yearly_cycles:
                    final_params['energy_cost_annual'] = yearly_cycles[energy_cycle_key]
        
        # Store results with base parameters and cash flow time series
        result_dict = {
            "scenario": scenario.name,
            "npv": total_npv,  # NPV including terminal value
            "detailed_npv": detailed_npv,  # NPV of detailed period only
            "terminal_value": terminal_value,  # Terminal value component
            "terminal_avg_fcf": terminal_avg_fcf,  # Average FCF used for terminal value
            "irr": irr_val,  # IRR (NaN if capex < threshold)
            "capex": base_params["capex"],  # Store capex for reference
            "monthly_cashflows": cashflows_list,  # Store monthly cash flows for time series analysis
            "monthly_revenues": revenue_list,     # Store monthly revenues for time series analysis
            "monthly_opex": opex_list,           # Store monthly opex for time series analysis
            "storage_decisions": storage_decisions,  # Store storage decision stats per period
            **final_params  # Include aggregated upstream values in results
        }
        
        results.append(result_dict)
    
    return results
