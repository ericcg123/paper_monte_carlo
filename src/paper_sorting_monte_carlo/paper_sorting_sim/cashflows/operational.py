"""
Operational-level cash flow functions.

Aggregate operational drivers (tonnage, selling price, variable costs, etc.)
into monthly revenue and monthly opex. These sit between the micro-level
functions and the top-level financial free cash flow.
"""

def calculate_total_upstream_volume(params: dict) -> float:
    """Calculate total upstream volume from all suppliers dynamically.
    
    Automatically detects all supplier volume variables in params by looking for
    keys ending in '_volume' (excluding the aggregated 'upstream_volume').
    This allows scenarios to have different numbers of suppliers without code changes.
    
    Args:
        params: Dictionary containing individual supplier volume variables
        
    Returns:
        Total annual upstream volume in tonnes/year
    """
    # Dynamically find all supplier volume variables (any key ending in _volume except upstream_volume)
    supplier_volumes = [
        key for key in params.keys() 
        if key.endswith('_volume') and key != 'upstream_volume'
    ]
    
    # Sum all supplier volumes, defaulting to 0 if variable doesn't exist
    total_volume = sum(params.get(volume_var, 0) for volume_var in supplier_volumes)
    
    return total_volume

def calculate_weighted_upstream_price(params: dict) -> float:
    """Calculate volume-weighted average upstream price from all suppliers dynamically.
    
    Automatically detects all supplier volume/price pairs in params. This allows
    scenarios to have different suppliers without code changes.
    
    Note: Prices can be negative (tipping fees) when material disposal costs
    exceed market value. This is realistic during low market conditions.
    
    Args:
        params: Dictionary containing supplier volume and price variables
        
    Returns:
        Volume-weighted average price in NOK/tonne
    """
    from .micro import baling_cost_per_tonne
    
    # Dynamically find all supplier volume variables
    supplier_volume_vars = [
        key for key in params.keys() 
        if key.endswith('_volume') and key != 'upstream_volume'
    ]
    
    # Build supplier list dynamically
    suppliers = []
    for volume_var in supplier_volume_vars:
        # Get corresponding price variable
        price_var = volume_var.replace('_volume', '_price')
        
        # Determine pricing type based on price value (placeholder -1 indicates dynamic)
        if price_var in params and params.get(price_var, 0) <= 0:
            pricing_type = "dynamic"
        else:
            pricing_type = "fixed"
        
        suppliers.append((volume_var, price_var, pricing_type))
    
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
        2. Apply volume growth trend (e.g., declining volumes in status quo)
        3. Calculate monthly sorting capacity
        4. Split incoming volume into sorted and overflow
        5. Apply yields to sorted volume for high-value fractions
        6. All overflow goes to mix (lowest value)
        7. Calculate revenue from all fractions
        
    Note on revenue_growth parameter:
        Despite the name, this parameter models VOLUME GROWTH (more/less paper processed),
        not price inflation. It applies a trend to the upstream volume over time:
        volume_year_n = base_volume * (1 + revenue_growth)^n
        
        Example: revenue_growth = -0.04 means 4% annual volume decline (status quo scenario)
        
        Price changes are modeled separately through temporal price variables (deink_price, occ_price, mix_price).
    """
    # Note: upstream aggregates should already be populated by Monte Carlo engine
    # params = populate_upstream_aggregates(params)  # Commented out to avoid double-calculation
    
    # Convert period to year for volume growth trend
    year = period // 12
    
    # Base annual volume from suppliers
    annual_volume_base = params["upstream_volume"]  # tonnes/year at year 0
    
    # Apply volume growth trend (can be positive growth or negative decline)
    volume_growth_rate = params.get("revenue_growth", 0.0)
    volume_growth_factor = (1 + volume_growth_rate) ** year
    annual_volume = annual_volume_base * volume_growth_factor
    
    # Monthly incoming volume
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
    # Note: Volume growth is already applied above, so no need to apply it again here
    total_revenue = deink_revenue + occ_revenue + beverage_revenue + mix_revenue
    
    return total_revenue

def monthly_opex(params: dict, period: int) -> float:
    """Calculate total monthly operating expenses in NOK.
    
    Total opex = Material costs + Processing costs + Fixed opex (itemized) + Labor costs
    - Material costs: Upstream waste paper costs (aggregated from suppliers)
    - Processing costs: Sorting + Baling costs (varies with volume)
    - Fixed opex: Sum of itemized annual costs (energy, service, fuel, wire, insurance)
    - Labor costs: Shift-based wages with overflow-driven Saturday work

    Args:
        params: Dictionary with supplier volumes/prices, itemized fixed opex variables (NOK/year)
        period: Month index (0-based, where 0 = first operational month)

    Returns:
        Total monthly operating expenses in NOK
    """
    from .micro import labor_cost_monthly
    
    # Note: upstream aggregates should already be populated by Monte Carlo engine
    # params = populate_upstream_aggregates(params)  # Commented out to avoid double-calculation
    
    # Calculate monthly variable opex using detailed cost structure
    monthly_variable_opex = monthly_variable_opex_detailed(params, period)
    
    # Fixed opex: Sum of itemized annual costs, converted to monthly
    # Itemized categories: energy, service & maintenance, fuel, baling wire, insurance
    annual_fixed_costs = (
        params.get("energy_cost_annual", 0) +
        params.get("service_maintenance_cost_annual", 0) +
        params.get("fuel_cost_annual", 0) +
        params.get("baling_wire_cost_annual", 0) +
        params.get("insurance_cost_annual", 0)
    )
    monthly_fixed_opex = annual_fixed_costs / 12
    
    # Labor costs: Shift-based with overflow-driven Saturday work
    labor_costs = labor_cost_monthly(params, period)
    
    return monthly_variable_opex + monthly_fixed_opex + labor_costs

def monthly_variable_opex_detailed(params: dict, period: int) -> float:
    """Calculate detailed monthly variable operating expenses with capacity constraints in NOK.
    
    Breaks down variable costs into:
    - Upstream material costs (applies to all incoming volume)
    - Sorting costs (applies to sorted volume only)
    - Baling costs (applies to all processed volume - sorted + overflow)
    
    Note: Variable opex scales with volume, so volume growth trends are automatically
    reflected in opex calculations.

    Args:
        params: Dictionary with upstream parameters, volumes, and capacity constraints
        period: Month index (0-based, where 0 = first operational month)

    Returns:
        Total monthly variable opex in NOK
    """
    from .micro import sorting_cost_per_tonne, baling_cost_per_tonne
    
    # Convert period to year for volume growth trend
    year = period // 12
    
    # Apply volume growth trend to incoming volume (same as in revenue calculation)
    volume_growth_rate = params.get("revenue_growth", 0.0)
    volume_growth_factor = (1 + volume_growth_rate) ** year
    annual_volume = params["upstream_volume"] * volume_growth_factor
    
    # Monthly incoming volume (tonnes/month)
    monthly_incoming = annual_volume / 12
    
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
