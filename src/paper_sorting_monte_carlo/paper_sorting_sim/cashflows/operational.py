"""
Operational-level cash flow functions.

Aggregate operational drivers (tonnage, selling price, variable costs, etc.)
into monthly revenue and monthly opex. These sit between the micro-level
functions and the top-level financial free cash flow.
"""

def calculate_total_upstream_volume(params: dict) -> float:
    """Calculate total upstream volume from all suppliers.
    
    Args:
        params: Dictionary containing individual supplier volume variables
        
    Returns:
        Total annual upstream volume in tonnes/year
    """
    # List of supplier volume variables
    supplier_volumes = [
        "bir_ressurs_volume",
        "oyvar_volume", 
        "bir_bedrift_volume",
        "bir_voss_hardanger_volume",
        "regional_collectors_volume"
    ]
    
    # Sum all supplier volumes, defaulting to 0 if variable doesn't exist
    total_volume = sum(params.get(volume_var, 0) for volume_var in supplier_volumes)
    
    return total_volume

def calculate_weighted_upstream_price(params: dict) -> float:
    """Calculate volume-weighted average upstream price from all suppliers.
    
    Args:
        params: Dictionary containing supplier volume and price variables
        
    Returns:
        Volume-weighted average price in NOK/tonne
    """
    from .micro import baling_cost_per_tonne
    
    # Supplier definitions: (volume_var, price_var, pricing_type)
    suppliers = [
        ("bir_ressurs_volume", "bir_ressurs_price", "dynamic"),  # mix_price - baling_cost
        ("oyvar_volume", "oyvar_price", "dynamic"),  # mix_price - baling_cost  
        ("bir_bedrift_volume", "bir_bedrift_price", "fixed"),  # 200 NOK
        ("bir_voss_hardanger_volume", "bir_voss_hardanger_price", "fixed"),  # 200 NOK
        ("regional_collectors_volume", "regional_collectors_price", "fixed")  # 350 NOK
    ]
    
    total_cost = 0.0
    total_volume = 0.0
    
    for volume_var, price_var, pricing_type in suppliers:
        volume = params.get(volume_var, 0)
        if volume <= 0:
            continue
            
        if pricing_type == "dynamic":
            # Calculate dynamic price: mix_price * eur_nok_exchange_rate - baling_cost
            mix_price_eur = params.get("mix_price", 0)
            exchange_rate = params.get("eur_nok_exchange_rate", 11.5)
            baling_cost = baling_cost_per_tonne(params, 0)  # Use period 0 as default
            price = (mix_price_eur * exchange_rate) - baling_cost
        else:
            # Use fixed price from params
            price = params.get(price_var, 200)  # Default to 200 NOK if not found
        
        total_cost += volume * price
        total_volume += volume
    
    # If no supplier data found, return 0 (should not happen in properly configured scenarios)
    if total_volume == 0:
        return 0.0
    
    return total_cost / total_volume

def calculate_supplier_prices(params: dict) -> dict:
    """Calculate dynamic supplier prices based on market conditions.
    
    Updates supplier price variables that depend on other market variables.
    This should be called after all base variables are sampled.
    
    Args:
        params: Dictionary of simulation parameters
        
    Returns:
        Updated params dictionary with calculated supplier prices
    """
    from .micro import baling_cost_per_tonne
    
    # Create a copy to avoid modifying the original
    updated_params = params.copy()
    
    # Calculate dynamic prices for Bir Ressurs and Øyvar
    if "mix_price" in params and "eur_nok_exchange_rate" in params:
        # Dynamic price = mix_price * eur_nok_exchange_rate - baling_cost
        mix_price_eur = params["mix_price"]
        exchange_rate = params["eur_nok_exchange_rate"]
        baling_cost = baling_cost_per_tonne(params, 0)  # Use period 0 as default
        
        dynamic_price = (mix_price_eur * exchange_rate) - baling_cost
        
        # Update placeholder prices with calculated values
        if params.get("bir_ressurs_price", 0) <= 0:
            updated_params["bir_ressurs_price"] = dynamic_price
        if params.get("oyvar_price", 0) <= 0:
            updated_params["oyvar_price"] = dynamic_price
    
    return updated_params

def populate_upstream_aggregates(params: dict) -> dict:
    """Calculate aggregated upstream_volume and upstream_price from supplier data.
    
    Args:
        params: Dictionary of simulation parameters
        
    Returns:
        Updated params dictionary with upstream_volume and upstream_price
    """
    # First calculate supplier prices
    params = calculate_supplier_prices(params)
    
    # Create a copy to avoid modifying the original
    updated_params = params.copy()
    
    # Calculate and set aggregated values
    updated_params["upstream_volume"] = calculate_total_upstream_volume(params)
    updated_params["upstream_price"] = calculate_weighted_upstream_price(params)
    
    return updated_params

def monthly_revenue(params: dict, period: int) -> float:
    """Calculate monthly revenue from sorted paper fractions with capacity constraints in NOK.

    Args:
        params: Dictionary with supplier volumes/prices, yields (%), 
               downstream prices (EUR/tonne for deink/occ/mix, NOK/tonne for beverage carton),
               eur_nok_exchange_rate (NOK per EUR), and capacity parameters
        period: Month index (0-based, where 0 = first operational month)

    Returns:
        Monthly revenue in NOK from all paper fractions (EUR prices converted to NOK)
        
    Logic:
        1. Aggregate supplier data to get total upstream volume
        2. Calculate monthly sorting capacity
        3. Split incoming volume into sorted and overflow
        4. Apply yields to sorted volume for high-value fractions
        5. All overflow goes to mix (lowest value)
        6. Calculate revenue from all fractions
    """
    # Note: upstream aggregates should already be populated by Monte Carlo engine
    # params = populate_upstream_aggregates(params)  # Commented out to avoid double-calculation
    
    # Convert period to year for growth calculation
    year = period // 12
    
    # Monthly incoming volume
    annual_volume = params["upstream_volume"]  # tonnes/year
    monthly_incoming = annual_volume / 12  # tonnes/month
    
    # Calculate sorting capacity and split volume
    sorting_capacity = calculate_monthly_sorting_capacity(params)
    sorted_volume, overflow_volume = split_volume_by_capacity(monthly_incoming, sorting_capacity)
    
    # Calculate output volumes for each fraction from SORTED volume only
    deink_volume = sorted_volume * params["deink_yield"]
    occ_volume = sorted_volume * params["occ_yield"] 
    beverage_volume = sorted_volume * params["beverage_carton_yield"]
    
    # Mix from sorted volume (residual after other fractions)
    sorted_mix_volume = sorted_volume * (
        1 - params["deink_yield"] - params["occ_yield"] - params["beverage_carton_yield"]
    )
    
    # Total mix = sorted mix + all overflow (overflow goes directly to mix)
    total_mix_volume = sorted_mix_volume + overflow_volume
    
    # Calculate revenue for each fraction (convert EUR prices to NOK)
    exchange_rate = params["eur_nok_exchange_rate"]  # NOK per EUR
    
    # High-value fractions (only from sorted volume)
    deink_revenue = deink_volume * (params["deink_price"] * exchange_rate)
    occ_revenue = occ_volume * (params["occ_price"] * exchange_rate)
    beverage_revenue = beverage_volume * params["beverage_carton_price"]
    
    # Mix revenue (from both sorted residual and overflow)
    mix_revenue = total_mix_volume * (params["mix_price"] * exchange_rate)
    
    # Total revenue from all fractions
    total_revenue = deink_revenue + occ_revenue + beverage_revenue + mix_revenue
    
    # Apply annual growth
    growth_factor = (1 + params["revenue_growth"]) ** year
    
    return total_revenue * growth_factor

def monthly_opex(params: dict, period: int) -> float:
    """Calculate total monthly operating expenses in NOK.
    
    Total opex = Material costs + Processing costs + Fixed opex
    - Material costs: Upstream waste paper costs (aggregated from suppliers)
    - Processing costs: Sorting + Baling costs (varies with volume)
    - Fixed opex: Monthly fixed operating costs (utilities, admin, etc.)

    Args:
        params: Dictionary with supplier volumes/prices, fixed_opex (NOK/year)
        period: Month index (0-based, where 0 = first operational month)

    Returns:
        Total monthly operating expenses in NOK
    """
    # Note: upstream aggregates should already be populated by Monte Carlo engine
    # params = populate_upstream_aggregates(params)  # Commented out to avoid double-calculation
    
    # Calculate monthly variable opex using detailed cost structure
    monthly_variable_opex = monthly_variable_opex_detailed(params, period)
    
    # Fixed opex: Monthly fixed operating costs
    # Fixed costs like utilities, labor, maintenance (independent of volume)
    # Note: fixed_opex in YAML is annual, so convert to monthly
    monthly_fixed_opex = params["fixed_opex"] / 12
    
    return monthly_variable_opex + monthly_fixed_opex

def monthly_variable_opex_detailed(params: dict, period: int) -> float:
    """Calculate detailed monthly variable operating expenses with capacity constraints in NOK.
    
    Breaks down variable costs into:
    - Upstream material costs (applies to all incoming volume)
    - Sorting costs (applies to sorted volume only)
    - Baling costs (applies to all processed volume - sorted + overflow)

    Args:
        params: Dictionary with upstream parameters, volumes, and capacity constraints
        period: Month index (0-based, where 0 = first operational month)

    Returns:
        Total monthly variable opex in NOK
    """
    from .micro import sorting_cost_per_tonne, baling_cost_per_tonne
    
    # Monthly incoming volume (tonnes/month)
    monthly_incoming = params["upstream_volume"] / 12
    
    # Material costs: Upstream waste paper cost (applies to all incoming volume)
    upstream_material_cost = params["upstream_price"] * monthly_incoming
    
    # Calculate capacity constraint and volume split
    sorting_capacity = calculate_monthly_sorting_capacity(params)
    sorted_volume, overflow_volume = split_volume_by_capacity(monthly_incoming, sorting_capacity)
    
    # Processing costs with capacity constraints
    # Sorting costs: Only applies to volume that goes through sorting
    sorting_costs = sorted_volume * sorting_cost_per_tonne(params, period)
    
    # Baling costs: Applies to all processed volume (sorted + overflow)
    total_processed_volume = sorted_volume + overflow_volume  # Should equal monthly_incoming
    baling_costs = total_processed_volume * baling_cost_per_tonne(params, period)
    
    return upstream_material_cost + sorting_costs + baling_costs


def calculate_monthly_sorting_capacity(params: dict) -> float:
    """Calculate maximum monthly sorting capacity in tonnes, accounting for unforeseen downtime.
    
    Args:
        params: Dictionary with sorting_capacity_tonnes_per_hour, working_days_per_year,
                working_hours_per_day, and unforeseen_downtime_percentage
    
    Returns:
        Maximum monthly sorting capacity in tonnes (after downtime reduction)
        
    Logic:
        1. Calculate theoretical capacity: tonnes/hour × hours/day × days/year
        2. Apply downtime reduction: capacity × (1 - downtime_percentage)
        3. Convert to monthly: annual_effective_capacity / 12
        
    Note:
        Unforeseen downtime reduces available operating time due to:
        - Equipment breakdowns
        - Maintenance issues  
        - Supply chain disruptions
        - Quality control stops
    """
    tonnes_per_hour = params["sorting_capacity_tonnes_per_hour"]
    hours_per_day = params["working_hours_per_day"]
    days_per_year = params["working_days_per_year"]
    downtime_pct = params["unforeseen_downtime_percentage"]
    
    # Calculate theoretical annual capacity
    theoretical_annual_capacity = tonnes_per_hour * hours_per_day * days_per_year
    
    # Apply downtime reduction (effective uptime = 1 - downtime)
    effective_uptime = 1 - downtime_pct
    annual_effective_capacity = theoretical_annual_capacity * effective_uptime
    
    # Convert to monthly capacity
    monthly_capacity = annual_effective_capacity / 12
    
    return monthly_capacity


def split_volume_by_capacity(incoming_volume: float, sorting_capacity: float) -> tuple[float, float]:
    """Split incoming volume into sorted and overflow portions based on capacity.
    
    Args:
        incoming_volume: Monthly incoming volume in tonnes
        sorting_capacity: Monthly sorting capacity in tonnes
    
    Returns:
        Tuple of (sorted_volume, overflow_volume) in tonnes
        
    Logic:
        - If incoming ≤ capacity: all volume is sorted, no overflow
        - If incoming > capacity: capacity is sorted, remainder is overflow
    """
    if incoming_volume <= sorting_capacity:
        # All volume can be sorted
        sorted_volume = incoming_volume
        overflow_volume = 0.0
    else:
        # Capacity constraint binds
        sorted_volume = sorting_capacity
        overflow_volume = incoming_volume - sorting_capacity
    
    return sorted_volume, overflow_volume
