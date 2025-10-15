"""
Operational-level cash flow functions.

Aggregate operational drivers (tonnage, selling price, variable costs, etc.)
into monthly revenue and monthly opex. These sit between the micro-level
functions and the top-level financial free cash flow.
"""

def calculate_mean_future_deink_price(scenario, yearly_cycle_value, 
                                      current_period, total_periods, 
                                      exchange_rate):
    """Calculate expected deink price for NEXT month (1-month horizon).
    
    Uses next month's seasonal mode (historical average pattern) to guide
    storage decisions. Simple market logic: "Should I sell now or wait one month?"
    
    Rationale:
    - Storage is SHORT-TERM arbitrage (hold 1-2 months max)
    - Compare current sampled price vs next month's typical price
    - Based on 12 fixed historical monthly averages (seasonal pattern)
    - Lagre if current < next_month_avg (price expected to rise)
    - Selge if current >= next_month_avg (take profit now)
    
    Example:
    - Januar: current=1900, next_avg=2100 → LAGRE
    - Februar: current=2000, next_avg=2200 → LAGRE (delvis)
    - Mars: current=2300, next_avg=2000 → SELGE (tøm lager)
    
    Args:
        scenario: Scenario object with deink_price variable definition
        yearly_cycle_value: The yearly cycle value for this iteration (stochastic)
        current_period: Current month (0-based, operational periods)
        total_periods: Total simulation periods
        exchange_rate: EUR/NOK exchange rate
        
    Returns:
        float: Expected deink price for NEXT month (NOK/tonne)
        
    Note:
        - Returns 0 if at final period (no next month)
        - Uses mode from seasonal schedule (deterministic pattern)
        - Combines with yearly cycle: next_price = cycle × next_month_mode × exchange_rate
        - 1-MONTH HORIZON for optimal short-term storage decisions
    """
    # If we're at or past the last period, no future months exist
    if current_period >= total_periods - 1:
        return 0.0
    
    # Get deink_price variable from scenario
    if 'deink_price' not in scenario.variables:
        return 0.0
    
    deink_price_var = scenario.variables['deink_price']
    
    # Extract season_index component
    if not deink_price_var.composite or not deink_price_var.components:
        return 0.0
    
    season_index_var = deink_price_var.components.get('season_index')
    if not season_index_var or not season_index_var.schedule:
        return 0.0
    
    # CRITICAL FIX: Look ahead only 1 month (next month's historical average)
    # Strategy: Compare current price to NEXT month's seasonal pattern
    # Simple market logic: "Should I sell now or wait until next month?"
    # 
    # Previous bugs:
    # - v1: Looked at ALL remaining periods (10 years!) → stored forever
    # - v2: Looked at 6 months average → still too long, over-smoothed
    # 
    # Optimal: Compare with next month only
    # - Lagre hvis current < next_month_avg (kort holding)
    # - Selge hvis current >= next_month_avg (take profit)
    
    next_period = current_period + 1
    if next_period >= total_periods:
        return 0.0  # No future period to compare
    
    # Get next month's seasonal mode (historical average pattern)
    next_month = next_period % 12
    if next_month not in season_index_var.schedule:
        return 0.0
    
    next_month_params = season_index_var.schedule[next_month]
    next_month_seasonal_index = next_month_params.get('mode', 1.0)
    
    # Combine with yearly cycle and exchange rate
    # Uses current iteration's yearly cycle with next month's seasonal pattern
    next_month_expected_price = yearly_cycle_value * next_month_seasonal_index * exchange_rate
    
    return next_month_expected_price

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
    
    Note: Dynamic supplier prices should already be calculated by calculate_supplier_prices()
    before calling this function.
    
    Args:
        params: Dictionary containing supplier volume and price variables
        
    Returns:
        Volume-weighted average price in NOK/tonne
    """
    # Dynamically find all supplier volume variables
    supplier_volume_vars = [
        key for key in params.keys() 
        if key.endswith('_volume') and key != 'upstream_volume'
    ]
    
    total_cost = 0.0
    total_volume = 0.0
    
    for volume_var in supplier_volume_vars:
        volume = params.get(volume_var, 0)
        if volume <= 0:
            continue
            
        # Get corresponding price variable
        price_var = volume_var.replace('_volume', '_price')
        price = params.get(price_var, 200)  # Default to 200 NOK if not found
        
        total_cost += volume * price
        total_volume += volume
    
    # If no supplier data found, return 0 (should not happen in properly configured scenarios)
    if total_volume == 0:
        return 0.0
    
    return total_cost / total_volume

def calculate_supplier_prices(params: dict) -> dict:
    """Calculate dynamic supplier prices based on market conditions.
    
    Dynamically calculates prices for suppliers with market-based pricing.
    Always recalculates to ensure sensitivity to baling_cost_for_pricing changes.
    
    Args:
        params: Dictionary of simulation parameters
        
    Returns:
        Updated params dictionary with calculated supplier prices
    """
    # Create a copy to avoid modifying the original
    updated_params = params.copy()
    
    # Calculate dynamic prices for suppliers with market-based pricing
    if "mix_price" in params and "eur_nok_exchange_rate" in params:
        # Dynamic price = mix_price * eur_nok_exchange_rate - baling_cost_for_pricing
        # Note: baling_cost_for_pricing is a negotiation parameter, NOT an actual P&L cost
        mix_price_eur = params["mix_price"]
        exchange_rate = params["eur_nok_exchange_rate"]
        baling_cost_for_pricing = params.get("baling_cost_for_pricing", 350)
        
        dynamic_price = (mix_price_eur * exchange_rate) - baling_cost_for_pricing
        
        # List of known suppliers with dynamic pricing
        # Note: We check if the supplier exists in the scenario (volume > 0 or price defined)
        dynamic_suppliers = ["bir_ressurs", "oyvar", "ivar"]
        
        for supplier in dynamic_suppliers:
            volume_key = f"{supplier}_volume"
            price_key = f"{supplier}_price"
            
            # Only update if supplier exists in this scenario
            if volume_key in params or price_key in params:
                updated_params[price_key] = dynamic_price
    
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

def monthly_revenue(params: dict, period: int, deink_inventory: float = 0.0,
                   scenario = None, deink_yearly_cycle: float = None,
                   total_periods: int = None) -> tuple:
    """Calculate monthly revenue from sorted paper fractions with capacity constraints and storage in NOK.

    Args:
        params: Dictionary with supplier volumes/prices, yields (%), 
               downstream prices (EUR/tonne for deink/occ/mix, NOK/tonne for beverage carton),
               eur_nok_exchange_rate (NOK per EUR), and capacity parameters
        period: Month index (0-based, where 0 = first operational month)
        deink_inventory: Current deink inventory in tonnes (default: 0.0)
        scenario: Scenario object for calculating expected future prices (optional)
        deink_yearly_cycle: Yearly cycle value for deink price (optional)
        total_periods: Total simulation periods (optional)

    Returns:
        Tuple of (revenue, new_inventory, storage_stats):
        - revenue: Monthly revenue in NOK from all paper fractions
        - new_inventory: Updated deink inventory in tonnes
        - storage_stats: Dict with storage decision information
        
    Logic:
        1. Aggregate supplier data to get total upstream volume
        2. Apply volume growth trend (e.g., declining volumes in status quo)
        3. Calculate monthly sorting capacity
        4. Split incoming volume into sorted and overflow
        5. Apply yields to sorted volume for high-value fractions
        6. All overflow goes to mix (lowest value)
        7. Calculate revenue from all fractions
        
    Note on volume_growth_rate parameter:
        This parameter models volume trends (increase/decrease in paper processed over time).
        It applies a growth/decline factor to the upstream volume:
        volume_year_n = base_volume * (1 + volume_growth_rate)^n
        
        Example: volume_growth_rate = -0.04 means 4% annual volume decline
        
        Price changes are modeled separately through temporal price variables (deink_price, occ_price, mix_price).
    """
    # Note: upstream aggregates should already be populated by Monte Carlo engine
    # params = populate_upstream_aggregates(params)  # Commented out to avoid double-calculation
    
    # Convert period to year for volume growth trend
    year = period // 12
    
    # Base annual volume from suppliers
    annual_volume_base = params["upstream_volume"]  # tonnes/year at year 0
    
    # Apply volume growth trend (can be positive growth or negative decline)
    volume_growth_rate = params.get("volume_growth_rate", 0.0)
    volume_growth_factor = (1 + volume_growth_rate) ** year
    annual_volume = annual_volume_base * volume_growth_factor
    
    # Monthly incoming volume
    monthly_incoming = annual_volume / 12  # tonnes/month
    
    # Calculate base weekday sorting capacity
    base_capacity = calculate_monthly_sorting_capacity(params)
    
    # Check for overflow and add Saturday capacity if needed
    saturday_enabled = params.get("enable_saturday_overflow_work", 0)
    if saturday_enabled and monthly_incoming > base_capacity:
        # Overflow detected - add Saturday capacity
        saturday_capacity = calculate_saturday_capacity(params)
        total_capacity = base_capacity + saturday_capacity
    else:
        # No overflow or Saturday work disabled
        total_capacity = base_capacity
    
    # Split volume by final capacity (including Saturday if triggered)
    sorted_volume, overflow_volume = split_volume_by_capacity(monthly_incoming, total_capacity)
    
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
    
    # =============================================================================
    # STORAGE LOGIC FOR DEINK FRACTION
    # =============================================================================
    storage_capacity = params.get("storage_capacity_tonnes", 0)
    storage_cost_per_tonne = params.get("storage_cost_per_tonne_per_month", 0)
    current_deink_price = params["deink_price"] * exchange_rate
    
    # Initialize storage stats
    storage_stats = {
        "deink_stored_tonnes": 0.0,
        "deink_sold_tonnes": 0.0,
        "storage_cost_incurred": 0.0,
        "storage_decision": "sell",
        "price_differential": 0.0,
        "current_deink_price": current_deink_price,
        "mean_future_deink_price": 0.0,
    }
    
    # Storage logic only applies if capacity > 0 and we have the required context
    if storage_capacity > 0 and scenario is not None and deink_yearly_cycle is not None and total_periods is not None:
        # Calculate mean expected future price
        mean_future_price = calculate_mean_future_deink_price(
            scenario, deink_yearly_cycle, period, total_periods, exchange_rate
        )
        
        storage_stats["mean_future_deink_price"] = mean_future_price
        storage_stats["price_differential"] = mean_future_price - current_deink_price
        
        # Determine if we're in the final period (must sell everything)
        is_final_period = (period >= total_periods - 1)
        
        # Storage decision logic
        if is_final_period:
            # Final period: force-sell all inventory + current production
            deink_sold = deink_volume + deink_inventory
            deink_revenue = deink_sold * current_deink_price
            new_inventory = 0.0
            storage_stats["storage_decision"] = "force_sell_final"
            storage_stats["deink_sold_tonnes"] = deink_sold
        else:
            # Check if we should store based on price expectations
            should_store = (current_deink_price < mean_future_price) and (deink_inventory < storage_capacity)
            
            if should_store:
                # STORE: Add current production to inventory
                space_available = storage_capacity - deink_inventory
                amount_to_store = min(deink_volume, space_available)
                amount_to_sell = deink_volume - amount_to_store
                
                new_inventory = deink_inventory + amount_to_store
                deink_revenue = amount_to_sell * current_deink_price
                
                storage_stats["storage_decision"] = "store"
                storage_stats["deink_stored_tonnes"] = amount_to_store
                storage_stats["deink_sold_tonnes"] = amount_to_sell
            else:
                # SELL: Sell current production + stored inventory
                deink_sold = deink_volume + deink_inventory
                deink_revenue = deink_sold * current_deink_price
                new_inventory = 0.0
                
                storage_stats["storage_decision"] = "sell"
                storage_stats["deink_sold_tonnes"] = deink_sold
        
        # Apply storage costs to any inventory held at end of period
        storage_cost = new_inventory * storage_cost_per_tonne
        storage_stats["storage_cost_incurred"] = storage_cost
    else:
        # Storage disabled or missing context - sell everything normally
        deink_revenue = deink_volume * current_deink_price
        new_inventory = deink_inventory  # Carry forward (shouldn't have any if disabled)
        storage_stats["deink_sold_tonnes"] = deink_volume
    
    # =============================================================================
    # OTHER FRACTIONS (no storage)
    # =============================================================================
    occ_revenue = occ_volume * (params["occ_price"] * exchange_rate)
    beverage_revenue = beverage_volume * params["beverage_carton_price"]
    
    # Mix revenue (from both sorted residual and overflow)
    mix_revenue = total_mix_volume * (params["mix_price"] * exchange_rate)
    
    # Total revenue from all fractions (deink revenue includes storage logic)
    # Note: Volume growth is already applied above, so no need to apply it again here
    total_revenue = deink_revenue + occ_revenue + beverage_revenue + mix_revenue
    
    # Subtract storage costs from total revenue
    total_revenue -= storage_stats["storage_cost_incurred"]
    
    return total_revenue, new_inventory, storage_stats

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
    # Itemized categories: energy, service & maintenance, fuel, baling wire, insurance, administrative
    annual_fixed_costs = (
        params.get("energy_cost_annual", 0) +
        params.get("service_maintenance_cost_annual", 0) +
        params.get("fuel_cost_annual", 0) +
        params.get("baling_wire_cost_annual", 0) +
        params.get("insurance_cost_annual", 0) +
        params.get("administrative_cost_annual", 0)
    )
    monthly_fixed_opex = annual_fixed_costs / 12
    
    # Labor costs: Shift-based with overflow-driven Saturday work
    labor_costs = labor_cost_monthly(params, period)
    
    return monthly_variable_opex + monthly_fixed_opex + labor_costs

def monthly_variable_opex_detailed(params: dict, period: int) -> float:
    """Calculate monthly variable operating expenses (material costs only) in NOK.
    
    Variable costs that scale with volume:
    - Upstream material costs (what we pay suppliers for waste paper)
    
    Note: Processing costs (sorting, baling) are covered by fixed opex parameters:
    - Energy: Powers sorting and baling equipment
    - Labor: Workers who operate the facility
    - Baling wire: Materials for baling operations
    - Fuel: Equipment operation
    - Service & Maintenance: Equipment upkeep
    
    Volume growth trends are automatically reflected in material costs.

    Args:
        params: Dictionary with upstream parameters and volume data
        period: Month index (0-based, where 0 = first operational month)

    Returns:
        Total monthly variable opex in NOK (material costs only)
    """
    # Convert period to year for volume growth trend
    year = period // 12
    
    # Apply volume growth trend to incoming volume (same as in revenue calculation)
    volume_growth_rate = params.get("volume_growth_rate", 0.0)
    volume_growth_factor = (1 + volume_growth_rate) ** year
    annual_volume = params["upstream_volume"] * volume_growth_factor
    
    # Monthly incoming volume (tonnes/month)
    monthly_incoming = annual_volume / 12
    
    # Material costs: Upstream waste paper cost (applies to all incoming volume)
    # This is the only true variable cost - what we pay suppliers
    upstream_material_cost = params["upstream_price"] * monthly_incoming
    
    return upstream_material_cost


def calculate_saturday_capacity(params: dict) -> float:
    """Calculate additional monthly capacity from Saturday overflow work.
    
    Args:
        params: Dictionary with capacity and Saturday work parameters
    
    Returns:
        Additional monthly capacity in tonnes from Saturday shifts
        
    Logic:
        Saturday capacity = throughput × 8 hours × frequency × uptime × sorting efficiency
        where frequency is the number of Saturdays worked per month when overflow occurs
    """
    tonnes_per_hour = params["sorting_capacity_tonnes_per_hour"]
    downtime_pct = params["unforeseen_downtime_percentage"]
    saturday_frequency = params.get("saturday_work_frequency_when_overflow", 2)
    sorting_efficiency = params.get("effective_sorting_efficiency", 1.0)
    
    STANDARD_SHIFT_HOURS = 8.0
    effective_uptime = 1 - downtime_pct
    
    # Saturday capacity: 8 hours per Saturday × frequency × throughput × uptime × efficiency
    # Efficiency accounts for time spent handling sorted material (6 effective hours per 8-hour shift)
    monthly_saturday_capacity = (
        tonnes_per_hour * 
        STANDARD_SHIFT_HOURS * 
        saturday_frequency * 
        effective_uptime * 
        sorting_efficiency
    )
    
    return monthly_saturday_capacity


def calculate_monthly_sorting_capacity(params: dict) -> float:
    """Calculate base monthly sorting capacity from weekday operations.
    
    This calculates the capacity available from regular weekday operations only.
    Saturday overflow capacity is calculated separately and added when needed.
    
    Args:
        params: Dictionary with sorting_capacity_tonnes_per_hour, working_days_per_year,
                unforeseen_downtime_percentage, and shift staffing parameters
    
    Returns:
        Base monthly sorting capacity in tonnes from weekday operations
        
    Logic:
        1. Count active shifts (shifts with workers > 0)
        2. Calculate daily operating hours: 8 hours × active_shifts
        3. Calculate annual capacity: throughput × hours × days × uptime
        4. Convert to monthly capacity
        
    Note:
        - If no shifts are staffed, capacity = 0
        - Each shift is a standard 8-hour shift
        - Adding shifts increases daily operating hours proportionally
        - Unforeseen downtime reduces equipment availability
    """
    tonnes_per_hour = params["sorting_capacity_tonnes_per_hour"]
    days_per_year = params["working_days_per_year"]
    downtime_pct = params["unforeseen_downtime_percentage"]
    sorting_efficiency = params.get("effective_sorting_efficiency", 1.0)
    
    # Count active shifts (shifts with at least one worker)
    shift_1_workers = params.get("shift_1_workers", 0)
    shift_2_workers = params.get("shift_2_workers", 0)
    shift_3_workers = params.get("shift_3_workers", 0)
    
    num_active_shifts = sum([
        1 if shift_1_workers > 0 else 0,
        1 if shift_2_workers > 0 else 0,
        1 if shift_3_workers > 0 else 0
    ])
    
    # If no shifts are staffed, capacity is zero
    if num_active_shifts == 0:
        return 0.0
    
    # Calculate daily operating hours based on active shifts
    # Each shift is a standard 8-hour shift
    # When you activate shift 2, you add 8 hours; shift 3 adds another 8 hours
    STANDARD_SHIFT_HOURS = 8.0
    daily_operating_hours = STANDARD_SHIFT_HOURS * num_active_shifts
    
    # Calculate annual operating hours with staffing
    annual_operating_hours = daily_operating_hours * days_per_year
    
    # Equipment capacity: tonnes/hour × operating hours × uptime × sorting efficiency
    # Sorting efficiency accounts for time spent handling sorted material:
    # - 0.75 = 6 effective sorting hours per 8-hour shift (2 hours handling material)
    # All variability in capacity now comes from:
    # - tonnes_per_hour (equipment throughput varies)
    # - days_per_year (operational days varies)  
    # - downtime_pct (equipment availability varies)
    # - sorting_efficiency (operational time allocation)
    effective_uptime = 1 - downtime_pct
    annual_equipment_capacity = (
        tonnes_per_hour * 
        annual_operating_hours * 
        effective_uptime * 
        sorting_efficiency
    )
    
    # Convert to monthly capacity
    monthly_capacity = annual_equipment_capacity / 12
    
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
