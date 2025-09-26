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
