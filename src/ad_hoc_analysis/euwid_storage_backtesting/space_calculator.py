"""
Physical space calculations for de-ink storage.

Converts storage volumes (tonnes) into physical space requirements
(bales, cubic meters, floor space) and estimates facility costs.
"""

from typing import Dict


def calculate_space_requirements(
    tonnes: float,
    bale_weight_tonnes: float = 0.8,
    bale_volume_m3: float = 1.3,
    utilization_factor: float = 0.70,
    stacking_height_m: float = 5.0
) -> Dict[str, float]:
    """
    Calculate physical space requirements for storing de-ink.
    
    Args:
        tonnes: Number of tonnes to store
        bale_weight_tonnes: Weight per bale (default: 0.8t)
        bale_volume_m3: Volume per bale (default: 1.3m³)
        utilization_factor: Warehouse utilization (default: 0.70 = 70%)
                           Accounts for aisles, loading areas, maneuverability
        stacking_height_m: Stacking height (default: 5.0m)
        
    Returns:
        Dictionary with:
        - tonnes: Input tonnes
        - num_bales: Number of bales
        - bale_volume_m3: Volume of just the bales
        - warehouse_space_m3: Total warehouse volume needed
        - floor_space_m2: Floor space needed
        - cubic_meters_per_tonne: Conversion factor
    """
    num_bales = tonnes / bale_weight_tonnes
    bale_volume = tonnes * (bale_volume_m3 / bale_weight_tonnes)
    warehouse_space = bale_volume / utilization_factor
    floor_space = warehouse_space / stacking_height_m
    
    return {
        'tonnes': tonnes,
        'num_bales': num_bales,
        'bale_volume_m3': bale_volume,
        'warehouse_space_m3': warehouse_space,
        'floor_space_m2': floor_space,
        'stacking_height_m': stacking_height_m,
        'cubic_meters_per_tonne': bale_volume_m3 / bale_weight_tonnes
    }


def estimate_facility_costs(
    floor_space_m2: float,
    cost_scenarios: Dict[str, float] = None
) -> Dict[str, Dict[str, float]]:
    """
    Estimate monthly facility costs based on floor space.
    
    Args:
        floor_space_m2: Required floor space in square meters
        cost_scenarios: Dict of scenario_name -> cost_per_m2_per_month
                       If None, uses Norwegian warehouse cost estimates
                       
    Returns:
        Dictionary with cost estimates for each scenario
    """
    if cost_scenarios is None:
        # Norwegian warehouse rental estimates (NOK/m²/month)
        cost_scenarios = {
            'budget_warehouse': 150,      # Basic unheated warehouse, rural
            'standard_warehouse': 250,     # Standard warehouse, good location
            'premium_warehouse': 400,      # Premium, climate controlled
            'on_site_storage': 100,        # On-site (amortized build cost)
        }
    
    estimates = {}
    for scenario_name, cost_per_m2 in cost_scenarios.items():
        monthly_cost = floor_space_m2 * cost_per_m2
        estimates[scenario_name] = {
            'cost_per_m2_month': cost_per_m2,
            'monthly_facility_cost_nok': monthly_cost,
            'annual_facility_cost_nok': monthly_cost * 12
        }
    
    return estimates


def calculate_cost_per_tonne(
    tonnes: float,
    monthly_facility_cost_nok: float
) -> float:
    """
    Calculate storage cost per tonne per month from facility cost.
    
    Args:
        tonnes: Number of tonnes stored
        monthly_facility_cost_nok: Total monthly facility cost
        
    Returns:
        Cost per tonne per month (NOK/t/month)
    """
    if tonnes == 0:
        return 0
    return monthly_facility_cost_nok / tonnes


def calculate_investment_budget(
    breakeven_cost_per_tonne: float,
    max_inventory_tonnes: float,
    payback_years: int = 5
) -> Dict[str, float]:
    """
    Calculate maximum facility investment based on breakeven cost.
    
    Args:
        breakeven_cost_per_tonne: Maximum viable storage cost (NOK/t/month)
        max_inventory_tonnes: Maximum inventory level (tonnes)
        payback_years: Target payback period (years)
        
    Returns:
        Dictionary with investment calculations
    """
    monthly_budget = breakeven_cost_per_tonne * max_inventory_tonnes
    annual_budget = monthly_budget * 12
    max_investment = annual_budget * payback_years
    
    return {
        'monthly_budget_nok': monthly_budget,
        'annual_budget_nok': annual_budget,
        'max_investment_nok': max_investment,
        'payback_years': payback_years
    }

