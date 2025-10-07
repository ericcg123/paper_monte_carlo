"""
Micro-level driver functions.

These are the lowest-level functions that calculate specific cost drivers
for the paper sorting facility operations. They provide granular cost
components that can be aggregated at the operational level.
"""

def sorting_cost_per_tonne(params: dict, period: int) -> float:
    """Calculate sorting cost per tonne of processed material.

    This cost applies only to material that goes through the sorting process
    (within facility capacity). Includes labor, energy, and equipment costs
    for the sorting operation.

    Args:
        params: Dictionary of model parameters.
        period: Time period index (for future micro-driver complexity).

    Returns:
        Sorting cost per tonne (NOK/tonne) - deterministic placeholder.
    """
    return 200.0  # NOK per tonne sorted

def baling_cost_per_tonne(params: dict, period: int) -> float:
    """Calculate baling cost per tonne of all processed material.

    This cost applies to all processed volume (both sorted fractions and
    overflow mix) as everything needs to be baled for transport/storage.
    Includes baling equipment, wire, labor, and handling costs.

    Args:
        params: Dictionary of model parameters.
        period: Time period index (for future micro-driver complexity).

    Returns:
        Baling cost per tonne (NOK/tonne) - deterministic placeholder.
    """
    return 350.0  # NOK per tonne processed

def maintenance_cost_per_year(params: dict) -> float:
    """Legacy placeholder for maintenance cost calculation."""
    return 500000.0

def labor_cost_monthly(params: dict, period: int) -> float:
    """Calculate monthly labor costs based on shift structure and operational needs.
    
    Key features:
    - Workers are paid during downtime (can't be sent home)
    - Saturday work triggered by overflow (if enabled)
    - Supports multi-shift operations
    
    Args:
        params: Dictionary with shift parameters and operational data
        period: Time period index
        
    Returns:
        Total monthly labor cost in NOK
    """
    # Shift worker counts
    shift_1_workers = params.get("shift_1_workers", 0)
    shift_2_workers = params.get("shift_2_workers", 0)
    shift_3_workers = params.get("shift_3_workers", 0)
    
    # Total weekday workers across all shifts
    total_weekday_workers = shift_1_workers + shift_2_workers + shift_3_workers
    
    # Compensation parameters
    annual_wage = params.get("annual_wage_per_worker", 550000)
    social_rate = params.get("social_cost_rate", 0.35)
    saturday_premium = params.get("saturday_overtime_premium_rate", 1.0)
    
    # Total annual compensation per worker (base + social costs)
    total_annual_compensation = annual_wage * (1 + social_rate)
    
    # === BASE LABOR COST (Weekday operations) ===
    # Workers are paid regardless of downtime - can't send them home during equipment failures
    monthly_base_labor = (total_annual_compensation * total_weekday_workers) / 12
    
    # === SATURDAY WORK (Overflow-driven, if enabled) ===
    saturday_cost = 0.0
    
    # Check if Saturday overflow work is enabled for this scenario
    saturday_enabled = params.get("enable_saturday_overflow_work", 0)
    saturday_workers = params.get("saturday_shift_workers", 0)
    
    if saturday_enabled and saturday_workers > 0:
        # Check if there's overflow this month
        annual_volume = params.get("upstream_volume", 0)
        
        # Apply volume growth trend to get current period's volume
        year = (period - 1) // 12 if period > 0 else 0
        volume_growth_rate = params.get("revenue_growth", 0.0)
        volume_growth_factor = (1 + volume_growth_rate) ** year
        current_annual_volume = annual_volume * volume_growth_factor
        
        monthly_incoming = current_annual_volume / 12
        
        # Get monthly sorting capacity
        from .operational import calculate_monthly_sorting_capacity
        sorting_capacity = calculate_monthly_sorting_capacity(params)
        
        # Check if we have overflow (incoming > capacity)
        has_overflow = monthly_incoming > sorting_capacity
        
        if has_overflow:
            # Saturday work frequency when overflow occurs
            saturday_frequency = params.get("saturday_work_frequency_when_overflow", 2)
            
            # Working parameters
            working_days = params.get("working_days_per_year", 240)
            hours_per_day = params.get("working_hours_per_day", 8)
            
            # Calculate hourly rate
            annual_hours = working_days * hours_per_day
            hourly_rate = annual_wage / annual_hours
            
            # Saturday rate (base + premium, e.g., double pay)
            saturday_hourly_rate = hourly_rate * (1 + saturday_premium)
            
            # Monthly Saturday cost
            saturday_cost = (
                saturday_hourly_rate * 
                hours_per_day * 
                saturday_frequency * 
                saturday_workers
            )
            
            # Apply social costs
            saturday_cost = saturday_cost * (1 + social_rate)
    
    # === TOTAL MONTHLY LABOR COST ===
    total_monthly_labor = monthly_base_labor + saturday_cost
    
    return total_monthly_labor