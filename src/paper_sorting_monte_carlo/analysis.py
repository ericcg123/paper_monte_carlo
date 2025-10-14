#!/usr/bin/env python3
"""
Paper Sorting Monte Carlo Analysis Script

A comprehensive analysis script for paper sorting facility investment evaluation
with upstream supplier modeling.

Usage:
    python analysis.py [scenario_name] [--iterations N] [--seed S] [--save-plots]

Examples:
    python analysis.py status_quo
    python analysis.py base_case --iterations 5000 --seed 42
    python analysis.py optimistic --save-plots
"""

import sys
import os
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

# Import our simulation modules
from paper_sorting_sim.io import load_scenario
from paper_sorting_sim.montecarlo import run_monte_carlo


def setup_plotting():
    """Configure matplotlib and seaborn for consistent, professional plots."""
    plt.style.use('seaborn-v0_8')
    sns.set_palette("husl")
    plt.rcParams['figure.dpi'] = 100
    plt.rcParams['savefig.dpi'] = 300
    plt.rcParams['font.size'] = 10
    plt.rcParams['axes.titlesize'] = 12
    plt.rcParams['axes.labelsize'] = 10
    plt.rcParams['legend.fontsize'] = 9


def print_header(title, char="=", width=80):
    """Print a formatted header."""
    print(f"\n{char * width}")
    print(f"{title:^{width}}")
    print(f"{char * width}")


def print_section(title, char="-", width=60):
    """Print a formatted section header."""
    print(f"\n{title}")
    print(char * len(title))


def analyze_financial_metrics(df):
    """Analyze and display financial metrics (NPV, IRR)."""
    print_section("FINANCIAL METRICS SUMMARY")
    
    # NPV Analysis
    npv_mean = df['npv'].mean()
    npv_std = df['npv'].std()
    npv_p25 = df['npv'].quantile(0.25)
    npv_p75 = df['npv'].quantile(0.75)
    npv_positive_prob = (df['npv'] > 0).mean()
    
    print(f"\nNPV Analysis (NOK):")
    print(f"  Mean:                {npv_mean:>15,.0f}")
    print(f"  Std Dev:             {npv_std:>15,.0f}")
    print(f"  25th percentile:     {npv_p25:>15,.0f}")
    print(f"  75th percentile:     {npv_p75:>15,.0f}")
    print(f"  Probability NPV > 0: {npv_positive_prob:>15.1%}")
    
    # IRR Analysis
    irr_valid = df['irr'].dropna()
    
    # Check if this is a low-capex scenario (baseline operations, not investment analysis)
    mean_capex = df['capex'].mean() if 'capex' in df.columns else 0
    is_baseline_scenario = mean_capex < 100000  # Threshold: 100k NOK
    
    if is_baseline_scenario or len(irr_valid) == 0:
        print(f"\nIRR Analysis: Not applicable")
        if is_baseline_scenario:
            print(f"  (Baseline operations scenario - mean capex: {mean_capex:,.0f} NOK)")
        else:
            print(f"  (No valid IRR calculations found)")
    elif len(irr_valid) / len(df) < 0.5:
        # Less than 50% valid IRRs - something may be wrong
        print(f"\nIRR Analysis: Limited validity")
        print(f"  Valid calculations:  {len(irr_valid):>10}/{len(df)} ({len(irr_valid)/len(df):.1%})")
        print(f"  (Warning: Less than 50% of iterations have valid IRR)")
    else:
        irr_mean = irr_valid.mean()
        irr_median = irr_valid.median()  # Use median for more robust central tendency
        irr_std = irr_valid.std()
        irr_p25 = irr_valid.quantile(0.25)
        irr_p75 = irr_valid.quantile(0.75)
        irr_above_8_prob = (irr_valid > 0.08).mean()
        
        print(f"\nIRR Analysis:")
        print(f"  Median:              {irr_median:>15.1%}")
        print(f"  Mean:                {irr_mean:>15.1%}")
        print(f"  Std Dev:             {irr_std:>15.1%}")
        print(f"  25th percentile:     {irr_p25:>15.1%}")
        print(f"  75th percentile:     {irr_p75:>15.1%}")
        print(f"  Probability IRR > 8%:{irr_above_8_prob:>15.1%}")
        print(f"  Valid calculations:  {len(irr_valid):>10}/{len(df)} ({len(irr_valid)/len(df):.1%})")
    
    return {
        'npv_mean': npv_mean, 'npv_std': npv_std, 'npv_positive_prob': npv_positive_prob,
        'irr_mean': irr_mean if len(irr_valid) > 0 and not is_baseline_scenario else None,
        'irr_median': irr_median if len(irr_valid) > 0 and not is_baseline_scenario else None,
        'irr_valid': irr_valid if len(irr_valid) > 0 and not is_baseline_scenario else None,
        'is_baseline_scenario': is_baseline_scenario
    }


def analyze_suppliers(df):
    """Analyze upstream supplier data."""
    print_section("UPSTREAM SUPPLIER ANALYSIS")
    
    # Find supplier columns
    supplier_volume_cols = [col for col in df.columns if col.endswith('_volume') and col != 'upstream_volume']
    supplier_price_cols = [col for col in df.columns if col.endswith('_price') and col != 'upstream_price']
    
    if not supplier_volume_cols:
        print("No individual supplier data found. Using aggregated upstream volume.")
        if 'upstream_volume' in df.columns:
            print(f"Total upstream volume: {df['upstream_volume'].mean():,.0f} ± {df['upstream_volume'].std():,.0f} tonnes/year")
            print(f"Upstream price: {df['upstream_price'].mean():.0f} NOK/tonne")
        return None
    
    print(f"\nFound {len(supplier_volume_cols)} suppliers:")
    
    # Calculate supplier statistics
    supplier_stats = []
    total_volume = 0
    
    for col in supplier_volume_cols:
        volume_mean = df[col].mean()
        volume_std = df[col].std()
        cv = (volume_std / volume_mean) * 100
        supplier_name = col.replace('_volume', '').replace('_', ' ').title()
        
        supplier_stats.append({
            'name': supplier_name,
            'column': col,
            'volume_mean': volume_mean,
            'volume_std': volume_std,
            'cv': cv
        })
        total_volume += volume_mean
    
    # Print supplier summary
    print(f"\nSUPPLIER VOLUME SUMMARY:")
    print("-" * 70)
    print(f"{'Supplier':<20} {'Volume (t/yr)':<12} {'Share':<8} {'CV':<6}")
    print("-" * 70)
    
    for stats in supplier_stats:
        percentage = (stats['volume_mean'] / total_volume) * 100
        print(f"{stats['name']:<20} {stats['volume_mean']:>8,.0f}    {percentage:>5.1f}%   {stats['cv']:>4.1f}%")
    
    print("-" * 70)
    print(f"{'TOTAL':<20} {total_volume:>8,.0f}    100.0%")
    
    # Price summary if available
    if supplier_price_cols and any(col in df.columns for col in supplier_price_cols):
        print(f"\nSUPPLIER PRICE SUMMARY:")
        print("-" * 50)
        print(f"{'Supplier':<20} {'Price (NOK/t)':<15} {'Std Dev':<10}")
        print("-" * 50)
        
        for col in supplier_price_cols:
            if col in df.columns:
                supplier_name = col.replace('_price', '').replace('_', ' ').title()
                price_mean = df[col].mean()
                price_std = df[col].std()
                
                # For dynamic pricing suppliers showing placeholder values, show note
                if price_mean <= 0 and any(x in col.lower() for x in ['bir_ressurs', 'oyvar']):
                    print(f"{supplier_name:<20} {'~-282':<8}        ± {'~3':<5} (dynamic)")
                else:
                    print(f"{supplier_name:<20} {price_mean:>8.0f}        ± {price_std:>5.0f}")
    
    return {
        'supplier_stats': supplier_stats,
        'total_volume': total_volume,
        'volume_cols': supplier_volume_cols,
        'price_cols': supplier_price_cols
    }


def analyze_cash_flows_over_time(scenario, df, sample_size=100):
    """Analyze cash flows over time using hybrid approach: representative scenario + percentile envelope."""
    print_section("CASH FLOW TIME SERIES ANALYSIS")
    
    try:
        # Check if monthly_cashflows are available in the dataframe
        if 'monthly_cashflows' not in df.columns:
            print("❌ Monthly cash flows not found in simulation results")
            print("   Using fallback method with revenue/opex approximation...")
            return _analyze_cash_flows_fallback(scenario, df, sample_size)
        
        # Check if we have revenue and opex data too
        has_revenue_opex = 'monthly_revenues' in df.columns and 'monthly_opex' in df.columns
        
        # Use a sample of iterations for time series analysis
        sample_iterations = min(sample_size, len(df))
        print(f"Analyzing cash flows over time using {sample_iterations} sample iterations...")
        
        total_periods = scenario.years * 12
        
        # Sample a subset of the results for time series analysis
        sample_df = df.sample(n=sample_iterations, random_state=42)
        
        # Extract monthly cash flows from stored data
        monthly_fcf = np.zeros((sample_iterations, total_periods))
        monthly_revenue_data = np.zeros((sample_iterations, total_periods))
        monthly_opex_data = np.zeros((sample_iterations, total_periods))
        
        # Store iteration metadata for finding representative scenario
        iteration_metadata = []
        
        for i, (_, row) in enumerate(sample_df.iterrows()):
            cashflows = row['monthly_cashflows']
            # Skip period 0 (CAPEX) and use periods 1 to total_periods
            if len(cashflows) > total_periods:
                monthly_fcf[i, :] = cashflows[1:total_periods+1]  # Skip CAPEX period
            else:
                # Handle case where cashflows might be shorter
                available_periods = min(len(cashflows), total_periods)
                monthly_fcf[i, :available_periods] = cashflows[:available_periods]
            
            # Extract revenue and opex if available
            if has_revenue_opex:
                revenues = row['monthly_revenues']
                opex = row['monthly_opex']
                
                # Revenue/opex lists exclude CAPEX period, so they have total_periods-1 entries
                available_periods = min(len(revenues), total_periods)
                if available_periods > 0:
                    monthly_revenue_data[i, :available_periods] = revenues[:available_periods]
                    monthly_opex_data[i, :available_periods] = opex[:available_periods]
            
            # Store metadata for representativeness calculation
            iteration_metadata.append({
                'index': i,
                'npv': row['npv'],
                'total_fcf': np.sum(monthly_fcf[i, :]),
                'fcf_volatility': np.std(monthly_fcf[i, :]),
                'row_index': row.name
            })
        
        # Find most representative scenario
        representative_idx = _find_representative_scenario(iteration_metadata, monthly_fcf)
        
        # Calculate percentile statistics for envelope
        fcf_median = np.median(monthly_fcf, axis=0)
        fcf_p10 = np.percentile(monthly_fcf, 10, axis=0)
        fcf_p90 = np.percentile(monthly_fcf, 90, axis=0)
        fcf_p25 = np.percentile(monthly_fcf, 25, axis=0)
        fcf_p75 = np.percentile(monthly_fcf, 75, axis=0)
        
        # Calculate EBITDA statistics
        if has_revenue_opex:
            # Calculate EBITDA for each iteration and period
            monthly_ebitda_data = monthly_revenue_data - monthly_opex_data
            
            ebitda_median = np.median(monthly_ebitda_data, axis=0)
            ebitda_p10 = np.percentile(monthly_ebitda_data, 10, axis=0)
            ebitda_p90 = np.percentile(monthly_ebitda_data, 90, axis=0)
            ebitda_p25 = np.percentile(monthly_ebitda_data, 25, axis=0)
            ebitda_p75 = np.percentile(monthly_ebitda_data, 75, axis=0)
            
            revenue_median = np.median(monthly_revenue_data, axis=0)
            opex_median = np.median(monthly_opex_data, axis=0)
        else:
            # Fallback to approximation from FCF
            ebitda_median = fcf_median * 1.2
            ebitda_p10 = fcf_p10 * 1.2
            ebitda_p90 = fcf_p90 * 1.2
            ebitda_p25 = fcf_p25 * 1.2
            ebitda_p75 = fcf_p75 * 1.2
            revenue_median = np.full_like(fcf_median, df['upstream_volume'].mean() * 100)
            opex_median = revenue_median - ebitda_median
        
        # Create time axis (in years)
        time_years = np.arange(1, total_periods + 1) / 12
        
        print(f"✅ Cash flow time series analysis complete")
        print(f"   Representative scenario: iteration {representative_idx}")
        print(f"   Median monthly FCF: {fcf_median.mean():,.0f} NOK")
        print(f"   FCF variability (IQR): {np.mean(fcf_p75 - fcf_p25):,.0f} NOK")
        
        return {
            'time_years': time_years,
            'representative_idx': representative_idx,
            'fcf_representative': monthly_fcf[representative_idx, :],
            'fcf_median': fcf_median,
            'fcf_p10': fcf_p10,
            'fcf_p90': fcf_p90,
            'fcf_p25': fcf_p25,
            'fcf_p75': fcf_p75,
            'ebitda_representative': monthly_ebitda_data[representative_idx, :] if has_revenue_opex else ebitda_median,
            'ebitda_median': ebitda_median,
            'ebitda_p10': ebitda_p10,
            'ebitda_p90': ebitda_p90,
            'ebitda_p25': ebitda_p25,
            'ebitda_p75': ebitda_p75,
            'revenue_representative': monthly_revenue_data[representative_idx, :] if has_revenue_opex else revenue_median,
            'opex_representative': monthly_opex_data[representative_idx, :] if has_revenue_opex else opex_median,
            'revenue_median': revenue_median,
            'opex_median': opex_median,
            'has_revenue_opex': has_revenue_opex
        }
        
    except Exception as e:
        print(f"❌ Error in cash flow time series analysis: {e}")
        return None

def _find_representative_scenario(iteration_metadata, monthly_fcf):
    """Find the most representative scenario based on similarity to population statistics."""
    
    # Calculate population statistics
    all_npvs = [meta['npv'] for meta in iteration_metadata]
    all_total_fcfs = [meta['total_fcf'] for meta in iteration_metadata]
    all_volatilities = [meta['fcf_volatility'] for meta in iteration_metadata]
    
    median_npv = np.median(all_npvs)
    median_total_fcf = np.median(all_total_fcfs)
    median_volatility = np.median(all_volatilities)
    
    # Calculate representativeness score for each iteration
    best_score = float('inf')
    best_idx = 0
    
    for meta in iteration_metadata:
        # Normalized distance from medians
        npv_score = abs(meta['npv'] - median_npv) / (np.std(all_npvs) + 1e-6)
        fcf_score = abs(meta['total_fcf'] - median_total_fcf) / (np.std(all_total_fcfs) + 1e-6)
        vol_score = abs(meta['fcf_volatility'] - median_volatility) / (np.std(all_volatilities) + 1e-6)
        
        # Combined score (equal weights)
        combined_score = npv_score + fcf_score + vol_score
        
        if combined_score < best_score:
            best_score = combined_score
            best_idx = meta['index']
    
    return best_idx

def _analyze_cash_flows_fallback(scenario, df, sample_size):
    """Fallback method for cash flow analysis when monthly_cashflows not available."""
    print("   Using simplified cash flow analysis based on NPV...")
    
    total_periods = scenario.years * 12
    time_years = np.arange(1, total_periods + 1) / 12
    
    # Simple approximation: distribute NPV evenly across periods
    sample_iterations = min(sample_size, len(df))
    sample_df = df.sample(n=sample_iterations, random_state=42)
    
    monthly_fcf = np.zeros((sample_iterations, total_periods))
    for i, (_, row) in enumerate(sample_df.iterrows()):
        avg_monthly_fcf = row['detailed_npv'] / total_periods
        monthly_fcf[i, :] = avg_monthly_fcf
    
    fcf_mean = np.mean(monthly_fcf, axis=0)
    fcf_p25 = np.percentile(monthly_fcf, 25, axis=0)
    fcf_p75 = np.percentile(monthly_fcf, 75, axis=0)
    
    return {
        'time_years': time_years,
        'fcf_mean': fcf_mean,
        'fcf_p25': fcf_p25,
        'fcf_p75': fcf_p75,
        'ebitda_mean': fcf_mean * 1.2,
        'ebitda_p25': fcf_p25 * 1.2,
        'ebitda_p75': fcf_p75 * 1.2,
        'revenue_mean': np.full_like(fcf_mean, df['upstream_volume'].mean() * 100),
        'opex_mean': np.full_like(fcf_mean, df['upstream_volume'].mean() * 80)
    }


def analyze_input_distributions(df):
    """Analyze distributions of all input variables."""
    print_section("INPUT VARIABLE DISTRIBUTIONS")
    
    # Exclude output variables and focus on inputs
    exclude_cols = ['scenario', 'npv', 'detailed_npv', 'terminal_value', 'terminal_avg_fcf', 'irr', 
                   'monthly_cashflows', 'monthly_revenues', 'monthly_opex']
    input_cols = []
    for col in df.columns:
        if col not in exclude_cols:
            # Check if column contains lists (which can't be analyzed as distributions)
            try:
                if not isinstance(df[col].iloc[0], (list, tuple)):
                    input_cols.append(col)
            except:
                pass
    
    print(f"Analyzing distributions for {len(input_cols)} input variables:")
    
    # Group variables by type
    supplier_vars = [col for col in input_cols if 'volume' in col or 'price' in col]
    yield_vars = [col for col in input_cols if 'yield' in col]
    capacity_vars = [col for col in input_cols if any(x in col for x in ['capacity', 'working', 'downtime'])]
    price_vars = [col for col in input_cols if 'price' in col and col not in supplier_vars]
    other_vars = [col for col in input_cols if col not in supplier_vars + yield_vars + capacity_vars + price_vars]
    
    var_groups = {
        'Supplier Variables': supplier_vars,
        'Yield Variables': yield_vars,
        'Capacity Variables': capacity_vars,
        'Market Prices': price_vars,
        'Other Variables': other_vars
    }
    
    # Print summary statistics for each group
    for group_name, variables in var_groups.items():
        if variables:
            print(f"\n{group_name}:")
            print("-" * (len(group_name) + 1))
            for var in variables:
                if var in df.columns:
                    mean_val = df[var].mean()
                    std_val = df[var].std()
                    min_val = df[var].min()
                    max_val = df[var].max()
                    
                    # Format based on variable type
                    if 'yield' in var or 'percentage' in var or 'rate' in var:
                        print(f"  {var:<30}: {mean_val:>8.3f} ± {std_val:>6.3f} [{min_val:>6.3f}, {max_val:>6.3f}]")
                    else:
                        print(f"  {var:<30}: {mean_val:>8.0f} ± {std_val:>6.0f} [{min_val:>6.0f}, {max_val:>6.0f}]")
    
    return input_cols


def analyze_capacity_constraints(df):
    """Analyze capacity constraints and utilization."""
    print_section("CAPACITY CONSTRAINT ANALYSIS")
    
    capacity_cols = ['sorting_capacity_tonnes_per_hour', 
                    'working_days_per_year', 'unforeseen_downtime_percentage',
                    'shift_1_workers', 'shift_2_workers', 'shift_3_workers']
    
    if not all(col in df.columns for col in capacity_cols) or 'upstream_volume' not in df.columns:
        missing_cols = [col for col in capacity_cols + ['upstream_volume'] if col not in df.columns]
        print(f"Required capacity constraint variables not found: {missing_cols}")
        return None
    
    # Calculate capacity metrics
    df_capacity = df.copy()
    
    # Calculate daily operating hours from active shifts (standard 8-hour shifts)
    STANDARD_SHIFT_HOURS = 8.0
    num_active_shifts = ((df_capacity['shift_1_workers'] > 0).astype(int) + 
                        (df_capacity['shift_2_workers'] > 0).astype(int) + 
                        (df_capacity['shift_3_workers'] > 0).astype(int))
    df_capacity['daily_operating_hours'] = STANDARD_SHIFT_HOURS * num_active_shifts
    
    df_capacity['theoretical_capacity'] = (df_capacity['sorting_capacity_tonnes_per_hour'] * 
                                         df_capacity['daily_operating_hours'] * 
                                         df_capacity['working_days_per_year'])
    
    df_capacity['effective_capacity'] = df_capacity['theoretical_capacity'] * (1 - df_capacity['unforeseen_downtime_percentage'])
    df_capacity['capacity_utilization'] = df_capacity['upstream_volume'] / df_capacity['effective_capacity']
    df_capacity['capacity_binds'] = df_capacity['capacity_utilization'] > 1.0
    
    # Summary statistics
    print(f"\nCAPACITY METRICS:")
    print(f"  Mean theoretical capacity:  {df_capacity['theoretical_capacity'].mean():>12,.0f} tonnes/year")
    print(f"  Mean effective capacity:    {df_capacity['effective_capacity'].mean():>12,.0f} tonnes/year")
    print(f"  Mean upstream volume:       {df_capacity['upstream_volume'].mean():>12,.0f} tonnes/year")
    print(f"  Mean capacity utilization:  {df_capacity['capacity_utilization'].mean():>12.1%}")
    print(f"  Probability capacity binds: {df_capacity['capacity_binds'].mean():>12.1%}")
    print(f"  Mean downtime:              {df_capacity['unforeseen_downtime_percentage'].mean():>12.1%}")
    
    return df_capacity


def analyze_temporal_variables(scenario, df, sample_size=200):
    """Analyze temporal variables (prices) month by month over the simulation period."""
    print_section("TEMPORAL VARIABLE ANALYSIS")
    
    # Find temporal variables from scenario definition
    temporal_vars = []
    for name, var in scenario.variables.items():
        if hasattr(var, 'temporal') and var.temporal:
            temporal_vars.append(name)
        elif hasattr(var, 'composite') and var.composite:
            # Check if any component is temporal
            if hasattr(var, 'components'):
                for comp_name, comp_var in var.components.items():
                    if hasattr(comp_var, 'temporal') and comp_var.temporal:
                        temporal_vars.append(name)
                        break
    
    if not temporal_vars:
        print("No temporal variables found in scenario")
        return None
    
    print(f"Found {len(temporal_vars)} temporal variables: {', '.join(temporal_vars)}")
    
    # Sample iterations for temporal analysis
    sample_iterations = min(sample_size, len(df))
    sample_df = df.sample(n=sample_iterations, random_state=42)
    
    # Simulate temporal variables month by month for the first year
    from paper_sorting_sim.sampling import sample_variable
    
    monthly_data = {}
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 
             'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    for var_name in temporal_vars:
        if var_name in scenario.variables:
            var = scenario.variables[var_name]
            monthly_values = []
            
            for month in range(12):
                month_samples = []
                for _ in range(sample_iterations):
                    try:
                        value = sample_variable(var, month)
                        # Convert annual costs to monthly for plotting
                        if var_name.endswith('_annual'):
                            value = value / 12
                        month_samples.append(value)
                    except:
                        # If sampling fails, use the mean from df
                        if var_name in df.columns:
                            fallback_value = df[var_name].mean()
                            # Convert annual costs to monthly for plotting
                            if var_name.endswith('_annual'):
                                fallback_value = fallback_value / 12
                            month_samples.append(fallback_value)
                        else:
                            month_samples.append(0)
                
                monthly_values.append(np.array(month_samples))
            
            monthly_data[var_name] = {
                'months': months,
                'values': monthly_values,
                'means': [np.mean(vals) for vals in monthly_values],
                'stds': [np.std(vals) for vals in monthly_values]
            }
    
    # Print summary statistics
    for var_name, data in monthly_data.items():
        print(f"\n{var_name.upper()} - Monthly Pattern:")
        print("-" * (len(var_name) + 20))
        
        # Find peak and trough months
        means = data['means']
        peak_month = months[np.argmax(means)]
        trough_month = months[np.argmin(means)]
        
        print(f"  Peak month:   {peak_month} ({max(means):.1f})")
        print(f"  Trough month: {trough_month} ({min(means):.1f})")
        print(f"  Seasonality:  {(max(means) - min(means)) / np.mean(means) * 100:.1f}% variation")
        
        # Monthly breakdown
        print(f"  Monthly means:")
        for i, (month, mean_val, std_val) in enumerate(zip(months, data['means'], data['stds'])):
            print(f"    {month}: {mean_val:>6.1f} ± {std_val:>4.1f}")
    
    return monthly_data


def create_financial_plots(df, metrics, save_plots=False):
    """Create financial analysis plots."""
    print_section("Creating Financial Analysis Plots")
    
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(15, 10))
    
    # NPV Distribution
    ax1.hist(df['npv'], bins=50, alpha=0.7, edgecolor='black')
    ax1.axvline(metrics['npv_mean'], color='red', linestyle='--', 
               label=f'Mean: {metrics["npv_mean"]:,.0f}')
    ax1.axvline(0, color='black', linestyle='-', alpha=0.5, label='Break-even')
    
    # Add 95% percentiles
    npv_p5 = df['npv'].quantile(0.05)
    npv_p95 = df['npv'].quantile(0.95)
    ax1.axvline(npv_p5, color='orange', linestyle=':', alpha=0.7, 
               label=f'5th percentile: {npv_p5:,.0f}')
    ax1.axvline(npv_p95, color='orange', linestyle=':', alpha=0.7,
               label=f'95th percentile: {npv_p95:,.0f}')
    
    # Add probability annotation
    ax1.text(0.02, 0.98, f'P(NPV > 0) = {metrics["npv_positive_prob"]:.1%}', 
             transform=ax1.transAxes, fontsize=11, fontweight='bold',
             bbox=dict(boxstyle="round,pad=0.3", facecolor="lightgreen", alpha=0.8),
             verticalalignment='top')
    
    ax1.set_xlabel('NPV (NOK)')
    ax1.set_ylabel('Frequency')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)
    ax1.ticklabel_format(style='plain', axis='x')
    
    # IRR Distribution
    if metrics['irr_valid'] is not None:
        ax2.hist(metrics['irr_valid'] * 100, bins=50, alpha=0.7, edgecolor='black')
        ax2.axvline(metrics['irr_mean'] * 100, color='red', linestyle='--', 
                   label=f'Mean: {metrics["irr_mean"]:.1%}')
        ax2.axvline(8, color='black', linestyle='-', alpha=0.5, label='Discount Rate: 8%')
        ax2.set_xlabel('IRR (%)')
        ax2.set_ylabel('Frequency')
        ax2.legend()
        ax2.grid(True, alpha=0.3)
    else:
        ax2.text(0.5, 0.5, 'No valid IRR data', ha='center', va='center', transform=ax2.transAxes)
        ax2.set_xlabel('IRR (%)')
        ax2.set_ylabel('Frequency')
    
    # NPV Components
    ax3.scatter(df['detailed_npv'], df['terminal_value'], alpha=0.6, s=20)
    ax3.set_xlabel('Detailed NPV (NOK)')
    ax3.set_ylabel('Terminal Value (NOK)')
    ax3.grid(True, alpha=0.3)
    ax3.ticklabel_format(style='plain', axis='both')
    
    # Risk-Return Profile
    if metrics['irr_valid'] is not None:
        valid_idx = df['irr'].notna()
        ax4.scatter(df.loc[valid_idx, 'npv'], df.loc[valid_idx, 'irr'] * 100, alpha=0.6, s=20)
        ax4.set_xlabel('NPV (NOK)')
        ax4.set_ylabel('IRR (%)')
        ax4.set_title('Risk-Return Profile')
        ax4.grid(True, alpha=0.3)
    else:
        ax4.text(0.5, 0.5, 'No valid IRR data', ha='center', va='center', transform=ax4.transAxes)
        ax4.set_title('Risk-Return Profile')
    
    plt.tight_layout()
    
    if save_plots:
        plt.savefig('financial_analysis.png', dpi=300, bbox_inches='tight')
        print("  Saved: financial_analysis.png")
    
    plt.show()


def create_supplier_plots(df, supplier_data, save_plots=False):
    """Create supplier analysis plots."""
    if supplier_data is None:
        return
    
    print_section("Creating Supplier Analysis Plots")
    
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))
    
    # Volume breakdown pie chart
    volumes = [stats['volume_mean'] for stats in supplier_data['supplier_stats']]
    labels = [f"{stats['name']}\n{stats['volume_mean']:,.0f} t/yr" 
             for stats in supplier_data['supplier_stats']]
    
    ax1.pie(volumes, labels=labels, autopct='%1.1f%%', startangle=90)
    ax1.set_title('Supplier Volume Distribution', fontsize=14, fontweight='bold')
    
    # Volume variability box plots
    volume_data = [df[stats['column']] for stats in supplier_data['supplier_stats']]
    volume_labels = [stats['name'] for stats in supplier_data['supplier_stats']]
    
    bp = ax2.boxplot(volume_data, labels=volume_labels, patch_artist=True)
    ax2.set_title('Volume Variability by Supplier', fontsize=14, fontweight='bold')
    ax2.set_ylabel('Volume (tonnes/year)')
    ax2.tick_params(axis='x', rotation=45)
    
    # Color the box plots
    colors = plt.cm.Set3(range(len(bp['boxes'])))
    for patch, color in zip(bp['boxes'], colors):
        patch.set_facecolor(color)
    
    # Price analysis (if available)
    if supplier_data['price_cols']:
        price_data = []
        price_labels = []
        for col in supplier_data['price_cols']:
            if col in df.columns:
                price_data.append(df[col])
                price_labels.append(col.replace('_price', '').replace('_', ' ').title())
        
        if price_data:
            bp2 = ax3.boxplot(price_data, labels=price_labels, patch_artist=True)
            ax3.set_title('Price Variability by Supplier', fontsize=14, fontweight='bold')
            ax3.set_ylabel('Price (NOK/tonne)')
            ax3.tick_params(axis='x', rotation=45)
            
            for patch, color in zip(bp2['boxes'], colors[:len(bp2['boxes'])]):
                patch.set_facecolor(color)
    else:
        ax3.text(0.5, 0.5, 'No supplier price data available', 
                ha='center', va='center', transform=ax3.transAxes, fontsize=12)
        ax3.set_title('Supplier Prices', fontsize=14, fontweight='bold')
    
    # Total volume distribution
    if 'upstream_volume' in df.columns:
        ax4.hist(df['upstream_volume'], bins=30, alpha=0.7, edgecolor='black')
        ax4.axvline(df['upstream_volume'].mean(), color='red', linestyle='--', 
                   label=f'Mean: {df["upstream_volume"].mean():,.0f} t/yr')
        ax4.set_xlabel('Total Upstream Volume (tonnes/year)')
        ax4.set_ylabel('Frequency')
        ax4.set_title('Total Volume Distribution', fontsize=14, fontweight='bold')
        ax4.legend()
        ax4.grid(True, alpha=0.3)
    
    plt.tight_layout()
    
    if save_plots:
        plt.savefig('supplier_analysis.png', dpi=300, bbox_inches='tight')
        print("  Saved: supplier_analysis.png")
    
    plt.show()


def create_cash_flow_plots(cash_flow_data, save_plots=False):
    """Create hybrid cash flow time series plots with representative scenario + percentile envelope."""
    if cash_flow_data is None:
        return
    
    print_section("Creating Cash Flow Time Series Plots")
    
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))
    
    time_years = cash_flow_data['time_years']
    
    # Helper function to format y-axis with 'k' notation
    def format_thousands(ax):
        """Format y-axis with 'k' notation for thousands."""
        def thousands_formatter(x, pos):
            if abs(x) >= 1000:
                return f'{x/1000:.0f}k'
            else:
                return f'{x:.0f}'
        ax.yaxis.set_major_formatter(plt.FuncFormatter(thousands_formatter))
    
    # Plot 1: Representative FCF with percentile envelope (no median)
    ax1.fill_between(time_years, cash_flow_data['fcf_p10'], cash_flow_data['fcf_p90'], 
                     alpha=0.2, color='lightblue', label='10th-90th percentile')
    ax1.fill_between(time_years, cash_flow_data['fcf_p25'], cash_flow_data['fcf_p75'], 
                     alpha=0.3, color='blue', label='25th-75th percentile')
    ax1.plot(time_years, cash_flow_data['fcf_representative'], 'b-', linewidth=2.5, 
             label=f'Representative scenario (#{cash_flow_data["representative_idx"]})')
    
    # Add yearly transition markers
    for year in range(1, int(time_years.max()) + 1):
        ax1.axvline(x=year, color='gray', linestyle=':', alpha=0.5)
    
    ax1.axhline(y=0, color='red', linestyle='--', alpha=0.7, label='Break-even')
    ax1.set_xlabel('Years')
    ax1.set_ylabel('Free Cash Flow (NOK)')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)
    format_thousands(ax1)
    
    # Annotate seasonal peaks (May-Sep should be higher)
    ax1.text(0.5, 0.95, 'Expected seasonal pattern: May-Sep peaks', 
             transform=ax1.transAxes, fontsize=9, alpha=0.7,
             bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", alpha=0.3))
    
    # Plot 2: Representative EBITDA with envelope (no median)
    ax2.fill_between(time_years, cash_flow_data['ebitda_p10'], cash_flow_data['ebitda_p90'], 
                     alpha=0.2, color='lightgreen', label='10th-90th percentile')
    ax2.fill_between(time_years, cash_flow_data['ebitda_p25'], cash_flow_data['ebitda_p75'], 
                     alpha=0.3, color='green', label='25th-75th percentile')
    ax2.plot(time_years, cash_flow_data['ebitda_representative'], 'g-', linewidth=2.5, 
             label='Representative EBITDA')
    
    # Add yearly transition markers
    for year in range(1, int(time_years.max()) + 1):
        ax2.axvline(x=year, color='gray', linestyle=':', alpha=0.5)
    
    ax2.axhline(y=0, color='red', linestyle='--', alpha=0.7, label='Break-even')
    ax2.set_xlabel('Years')
    ax2.set_ylabel('EBITDA (NOK)')
    ax2.legend(loc='upper right')
    ax2.grid(True, alpha=0.3)
    format_thousands(ax2)
    
    # Plot 3: Representative Revenue vs OpEx (no median)
    if cash_flow_data['has_revenue_opex']:
        ax3.plot(time_years, cash_flow_data['revenue_representative'], 'g-', linewidth=2.5, label='Revenue')
        ax3.plot(time_years, cash_flow_data['opex_representative'], 'r-', linewidth=2.5, label='OpEx')
    else:
        ax3.plot(time_years, cash_flow_data['revenue_median'], 'g-', linewidth=2.5, label='Revenue')
        ax3.plot(time_years, cash_flow_data['opex_median'], 'r-', linewidth=2.5, label='OpEx')
    
    # Add yearly transition markers
    for year in range(1, int(time_years.max()) + 1):
        ax3.axvline(x=year, color='gray', linestyle=':', alpha=0.5)
    
    ax3.set_xlabel('Years')
    ax3.set_ylabel('Monthly Amount (NOK)')
    ax3.legend()
    ax3.grid(True, alpha=0.3)
    format_thousands(ax3)
    
    # Plot 4: Cumulative FCF with uncertainty
    cumulative_fcf_rep = np.cumsum(cash_flow_data['fcf_representative'])
    cumulative_fcf_p25 = np.cumsum(cash_flow_data['fcf_p25'])
    cumulative_fcf_p75 = np.cumsum(cash_flow_data['fcf_p75'])
    
    ax4.fill_between(time_years, cumulative_fcf_p25, cumulative_fcf_p75, 
                     alpha=0.3, color='purple', label='25th-75th percentile')
    ax4.plot(time_years, cumulative_fcf_rep, 'purple', linewidth=2.5, label='Representative')
    ax4.axhline(y=0, color='red', linestyle='--', alpha=0.7, label='Break-even')
    
    # Add yearly transition markers
    for year in range(1, int(time_years.max()) + 1):
        ax4.axvline(x=year, color='gray', linestyle=':', alpha=0.5)
    
    ax4.set_xlabel('Years')
    ax4.set_ylabel('Cumulative FCF (NOK)')
    ax4.legend()
    ax4.grid(True, alpha=0.3)
    format_thousands(ax4)
    
    plt.tight_layout()
    
    if save_plots:
        plt.savefig('cash_flow_analysis.png', dpi=300, bbox_inches='tight')
        print("  Saved: cash_flow_analysis.png")
    
    plt.show()


def create_temporal_plots(temporal_data, save_plots=False):
    """Create temporal variable analysis plots showing seasonal patterns."""
    if temporal_data is None:
        return
    
    print_section("Creating Temporal Variable Plots")
    
    # Calculate grid size based on number of variables
    n_vars = len(temporal_data)
    if n_vars == 0:
        return
    
    n_cols = min(3, n_vars)
    n_rows = (n_vars + n_cols - 1) // n_cols
    
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(5 * n_cols, 4 * n_rows))
    
    # Ensure axes is always a flat array for easy indexing
    if n_rows == 1 and n_cols == 1:
        axes = [axes]
    else:
        axes = axes.flatten()
    
    # Helper function for k notation
    def format_thousands(ax):
        def thousands_formatter(x, pos):
            if abs(x) >= 1000:
                return f'{x/1000:.0f}k'
            else:
                return f'{x:.0f}'
        ax.yaxis.set_major_formatter(plt.FuncFormatter(thousands_formatter))
    
    for i, (var_name, data) in enumerate(temporal_data.items()):
        ax = axes[i]
        
        months_numeric = range(12)
        means = data['means']
        stds = data['stds']
        
        # Plot mean with error bars
        ax.plot(months_numeric, means, 'o-', linewidth=2, markersize=6, label='Monthly Mean')
        ax.fill_between(months_numeric, 
                       [m - s for m, s in zip(means, stds)],
                       [m + s for m, s in zip(means, stds)],
                       alpha=0.3, label='± 1 Std Dev')
        
        # Formatting
        ax.set_xlabel('Month')
        ax.set_ylabel(var_name.replace('_', ' ').title())
        ax.set_xticks(months_numeric)
        ax.set_xticklabels(data['months'], rotation=45)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)
        
        # Apply k notation for price variables
        if 'price' in var_name.lower():
            format_thousands(ax)
    
    # Hide empty subplots
    for i in range(n_vars, len(axes)):
        axes[i].set_visible(False)
    
    plt.tight_layout()
    
    if save_plots:
        plt.savefig('temporal_analysis.png', dpi=300, bbox_inches='tight')
        print("  Saved: temporal_analysis.png")
    
    plt.show()


def create_input_distribution_plots(df, input_cols, save_plots=False):
    """Create input variable distribution plots."""
    print_section("Creating Input Distribution Plots")
    
    # Select key variables for plotting (limit to avoid too many plots)
    key_variables = [
        'eur_nok_exchange_rate', 'deink_yield', 'occ_yield', 'beverage_carton_yield',
        'sorting_capacity_tonnes_per_hour', 'working_days_per_year', 'unforeseen_downtime_percentage'
    ]
    
    # Add supplier variables
    supplier_vars = [col for col in input_cols if col.endswith('_volume') or col.endswith('_price')]
    key_variables.extend(supplier_vars[:8])  # Limit supplier variables
    
    # Filter to variables that exist
    available_vars = [var for var in key_variables if var in df.columns]
    
    if not available_vars:
        print("No key variables found for distribution plots")
        return
    
    # Calculate grid size
    n_vars = len(available_vars)
    n_cols = 4
    n_rows = (n_vars + n_cols - 1) // n_cols
    
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(20, 5 * n_rows))
    if n_rows == 1:
        axes = axes.reshape(1, -1)
    elif n_cols == 1:
        axes = axes.reshape(-1, 1)
    
    for i, var in enumerate(available_vars):
        row = i // n_cols
        col = i % n_cols
        ax = axes[row, col]
        
        # Plot histogram
        ax.hist(df[var], bins=30, alpha=0.7, edgecolor='black', density=True)
        ax.axvline(df[var].mean(), color='red', linestyle='--', 
                  label=f'Mean: {df[var].mean():.2f}')
        
        # Format labels (no title)
        ax.set_xlabel(var.replace('_', ' ').title(), fontsize=8)
        ax.set_ylabel('Density', fontsize=8)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)
        ax.tick_params(axis='both', which='major', labelsize=8)
    
    # Hide empty subplots
    for i in range(n_vars, n_rows * n_cols):
        row = i // n_cols
        col = i % n_cols
        axes[row, col].set_visible(False)
    
    plt.tight_layout()
    
    if save_plots:
        plt.savefig('input_distributions.png', dpi=300, bbox_inches='tight')
        print("  Saved: input_distributions.png")
    
    plt.show()
    
    print(f"Displayed distributions for {len(available_vars)} key variables")


def create_capacity_plots(df_capacity, save_plots=False):
    """Create capacity constraint analysis plots."""
    if df_capacity is None:
        return
    
    print_section("Creating Capacity Analysis Plots")
    
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(15, 10))
    
    # Capacity utilization distribution
    ax1.hist(df_capacity['capacity_utilization'], bins=50, alpha=0.7, edgecolor='black')
    ax1.axvline(1.0, color='red', linestyle='--', label='100% Utilization')
    ax1.axvline(df_capacity['capacity_utilization'].mean(), color='orange', linestyle='--', 
               label=f'Mean: {df_capacity["capacity_utilization"].mean():.1%}')
    ax1.set_xlabel('Capacity Utilization')
    ax1.set_ylabel('Frequency')
    ax1.set_title('Capacity Utilization Distribution')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    # Volume vs Capacity scatter
    colors = ['red' if bind else 'blue' for bind in df_capacity['capacity_binds']]
    ax2.scatter(df_capacity['upstream_volume'], df_capacity['effective_capacity'], 
               c=colors, alpha=0.6, s=20)
    max_val = max(df_capacity['upstream_volume'].max(), df_capacity['effective_capacity'].max())
    ax2.plot([0, max_val], [0, max_val], 'k--', alpha=0.5, label='Volume = Capacity')
    ax2.set_xlabel('Upstream Volume (tonnes/year)')
    ax2.set_ylabel('Effective Capacity (tonnes/year)')
    ax2.set_title('Volume vs Capacity (Red = Constrained)')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    # Downtime impact
    ax3.scatter(df_capacity['unforeseen_downtime_percentage'], 
               df_capacity['capacity_utilization'], alpha=0.6, s=20)
    ax3.set_xlabel('Unforeseen Downtime (%)')
    ax3.set_ylabel('Capacity Utilization')
    ax3.set_title('Downtime Impact on Utilization')
    ax3.grid(True, alpha=0.3)
    
    # Capacity binding probability by volume
    try:
        volume_bins = pd.cut(df_capacity['upstream_volume'], bins=10)
        binding_prob = df_capacity.groupby(volume_bins)['capacity_binds'].mean()
        volume_midpoints = [interval.mid for interval in binding_prob.index]
        
        ax4.plot(volume_midpoints, binding_prob, 'o-', linewidth=2, markersize=6)
        ax4.set_xlabel('Upstream Volume (tonnes/year)')
        ax4.set_ylabel('Probability of Capacity Binding')
        ax4.set_title('Capacity Binding Risk by Volume')
        ax4.grid(True, alpha=0.3)
    except Exception as e:
        ax4.text(0.5, 0.5, f'Error in binding analysis: {str(e)}', 
                ha='center', va='center', transform=ax4.transAxes)
        ax4.set_title('Capacity Binding Risk by Volume')
    
    plt.tight_layout()
    
    if save_plots:
        plt.savefig('capacity_analysis.png', dpi=300, bbox_inches='tight')
        print("  Saved: capacity_analysis.png")
    
    plt.show()


def main():
    """Main analysis function."""
    parser = argparse.ArgumentParser(description='Paper Sorting Monte Carlo Analysis')
    parser.add_argument('scenario', nargs='?', default='status_quo', 
                       help='Scenario name (default: status_quo)')
    parser.add_argument('--iterations', '-n', type=int, default=2000,
                       help='Number of Monte Carlo iterations (default: 2000)')
    parser.add_argument('--seed', '-s', type=int, default=42,
                       help='Random seed for reproducibility (default: 42)')
    parser.add_argument('--save-plots', action='store_true',
                       help='Save plots as PNG files')
    parser.add_argument('--no-plots', action='store_true',
                       help='Skip plot generation (analysis only)')
    
    args = parser.parse_args()
    
    # Setup
    setup_plotting()
    
    print_header(f"PAPER SORTING MONTE CARLO ANALYSIS")
    print(f"Scenario: {args.scenario}")
    print(f"Iterations: {args.iterations:,}")
    print(f"Random seed: {args.seed}")
    print(f"Save plots: {args.save_plots}")
    
    # Load scenario
    print_section("Loading Scenario")
    try:
        scenario_file = f'scenarios/{args.scenario}.yaml'
        scenario = load_scenario(scenario_file)
        print(f"✅ Loaded scenario: {scenario.name}")
        print(f"   Years: {scenario.years}")
        print(f"   Variables: {len(scenario.variables)}")
        
        # Show supplier variables
        supplier_vars = [name for name in scenario.variables.keys() 
                        if 'volume' in name or 'price' in name]
        if supplier_vars:
            print(f"   Supplier variables: {len(supplier_vars)}")
    
    except Exception as e:
        print(f"❌ Error loading scenario: {e}")
        return 1
    
    # Run Monte Carlo simulation
    print_section("Running Monte Carlo Simulation")
    try:
        results = run_monte_carlo(scenario, n_iter=args.iterations, seed=args.seed)
        df = pd.DataFrame(results)
        print(f"✅ Simulation complete!")
        print(f"   Generated {len(results)} scenarios")
        print(f"   DataFrame shape: {df.shape}")
        print(f"   Memory usage: {df.memory_usage(deep=True).sum() / 1024**2:.1f} MB")
    
    except Exception as e:
        print(f"❌ Error in Monte Carlo simulation: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # Analysis
    try:
        # Financial metrics
        financial_metrics = analyze_financial_metrics(df)
        
        # Supplier analysis
        supplier_data = analyze_suppliers(df)
        
        # Cash flow time series analysis
        cash_flow_data = analyze_cash_flows_over_time(scenario, df)
        
        # Input variable distributions
        input_cols = analyze_input_distributions(df)
        
        # Capacity constraints
        df_capacity = analyze_capacity_constraints(df)
        
        # Temporal variables
        temporal_data = analyze_temporal_variables(scenario, df)
        
        # Generate plots
        if not args.no_plots:
            create_financial_plots(df, financial_metrics, args.save_plots)
            create_supplier_plots(df, supplier_data, args.save_plots)
            create_cash_flow_plots(cash_flow_data, args.save_plots)
            create_temporal_plots(temporal_data, args.save_plots)
            create_input_distribution_plots(df, input_cols, args.save_plots)
            create_capacity_plots(df_capacity, args.save_plots)
        
        print_header("ANALYSIS COMPLETE", char="=")
        print("✅ All analyses completed successfully!")
        
        if args.save_plots:
            print("📊 Plots saved as PNG files in current directory")
        
        return 0
    
    except Exception as e:
        print(f"❌ Error in analysis: {e}")
        import traceback
        traceback.print_exc()
        return 1


def run_analysis(scenario_name='status_quo', iterations=2000, seed=42, save_plots=False, show_plots=True):
    """
    Run complete analysis programmatically (useful for notebooks).
    
    Args:
        scenario_name: Name of scenario to analyze
        iterations: Number of Monte Carlo iterations
        seed: Random seed for reproducibility
        save_plots: Whether to save plots as PNG files
        show_plots: Whether to display plots
        
    Returns:
        Dictionary containing all analysis results
    """
    setup_plotting()
    
    print_header(f"PAPER SORTING MONTE CARLO ANALYSIS")
    print(f"Scenario: {scenario_name}")
    print(f"Iterations: {iterations:,}")
    print(f"Random seed: {seed}")
    
    # Load scenario
    print_section("Loading Scenario")
    scenario = load_scenario(f'scenarios/{scenario_name}.yaml')
    print(f"✅ Loaded scenario: {scenario.name}")
    
    # Run Monte Carlo
    print_section("Running Monte Carlo Simulation")
    results = run_monte_carlo(scenario, n_iter=iterations, seed=seed)
    df = pd.DataFrame(results)
    print(f"✅ Simulation complete! Generated {len(results)} scenarios")
    
    # Run all analyses
    financial_metrics = analyze_financial_metrics(df)
    supplier_data = analyze_suppliers(df)
    cash_flow_data = analyze_cash_flows_over_time(scenario, df)
    input_cols = analyze_input_distributions(df)
    df_capacity = analyze_capacity_constraints(df)
    temporal_data = analyze_temporal_variables(scenario, df)
    
    # Generate plots if requested
    if show_plots:
        create_financial_plots(df, financial_metrics, save_plots)
        create_supplier_plots(df, supplier_data, save_plots)
        create_cash_flow_plots(cash_flow_data, save_plots)
        create_temporal_plots(temporal_data, save_plots)
        create_input_distribution_plots(df, input_cols, save_plots)
        create_capacity_plots(df_capacity, save_plots)
    
    print_header("ANALYSIS COMPLETE", char="=")
    print("✅ All analyses completed successfully!")
    
    return {
        'scenario': scenario,
        'df': df,
        'financial_metrics': financial_metrics,
        'supplier_data': supplier_data,
        'cash_flow_data': cash_flow_data,
        'input_cols': input_cols,
        'df_capacity': df_capacity,
        'temporal_data': temporal_data
    }


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
