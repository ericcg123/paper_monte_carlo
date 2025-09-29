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

def run_monte_carlo(scenario: Scenario, n_iter: int = 1000, seed: Optional[int] = None) -> list[dict]:
    """Run Monte Carlo simulation with monthly temporal price sampling.

    Args:
        scenario: The scenario definition with variables and cash flow model
        n_iter: Number of iterations to run
        seed: Optional random seed for reproducibility

    Returns:
        List of dictionaries with NPV (NOK), IRR (annual rate), and input variables
        
    Note:
        - All cash flows calculated monthly, then NPV/IRR converted to annual basis
        - NPV in plain NOK (not thousands or millions)
        - IRR as annual rate (e.g., 0.15 = 15% per year)
        - Temporal variables (prices) sampled for each month
    """
    if seed is not None:
        np.random.seed(seed)

    total_periods = scenario.years * 12
    results = []
    
    for _ in range(n_iter):
        # Sample non-temporal variables once per iteration
        base_params = {}
        for name, var in scenario.variables.items():
            if not var.temporal and not var.composite:
                base_params[name] = sample_variable(var)
        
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
        final_year_fcf_values = []  # Store final year FCF for terminal value calculation
        
        # Calculate the range for the final year of detailed modeling
        final_year_start = (scenario.years - 1) * 12 + 1  # First month of final year
        final_year_end = scenario.years * 12  # Last month of final year
        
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
                
                # Ensure supplier aggregation is calculated for this period
                from .cashflows.operational import populate_upstream_aggregates, monthly_revenue, monthly_opex
                period_params = populate_upstream_aggregates(period_params)
                
                # Calculate cash flow components for this period
                revenue = monthly_revenue(period_params, period)
                opex = monthly_opex(period_params, period)
                cf = financial.free_cashflow(period_params, period)
                
                # Store all components
                cashflows_list.append(cf)
                revenue_list.append(revenue)
                opex_list.append(opex)
                
                # Collect final year FCF values for terminal value calculation
                if final_year_start <= period <= final_year_end:
                    final_year_fcf_values.append(cf)
        
        # Calculate terminal value based on final year average FCF
        if final_year_fcf_values:
            final_year_avg_fcf = sum(final_year_fcf_values) / len(final_year_fcf_values)
            terminal_value = calculate_terminal_value(final_year_avg_fcf, base_params, scenario.years)
        else:
            terminal_value = 0.0
        
        # Calculate financial metrics including terminal value
        monthly_discount_rate = (1 + base_params["discount_rate"]) ** (1/12) - 1
        detailed_npv = npv(monthly_discount_rate, cashflows_list)
        total_npv = detailed_npv + terminal_value
        
        monthly_irr = irr(cashflows_list)
        irr_val = (1 + monthly_irr) ** 12 - 1 if not np.isnan(monthly_irr) else np.nan
        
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
        
        # Store results with base parameters and cash flow time series
        result_dict = {
            "scenario": scenario.name,
            "npv": total_npv,  # NPV including terminal value
            "detailed_npv": detailed_npv,  # NPV of detailed period only
            "terminal_value": terminal_value,  # Terminal value component
            "final_year_avg_fcf": final_year_avg_fcf if final_year_fcf_values else 0.0,
            "irr": irr_val,
            "monthly_cashflows": cashflows_list,  # Store monthly cash flows for time series analysis
            "monthly_revenues": revenue_list,     # Store monthly revenues for time series analysis
            "monthly_opex": opex_list,           # Store monthly opex for time series analysis
            **final_params  # Include aggregated upstream values in results
        }
        
        results.append(result_dict)
    
    return results
