"""
Input/output helpers for scenarios.

- Loading scenarios from YAML or JSON into validated Pydantic objects.
- Future extensions may include exporting results back to YAML/JSON.
"""

import yaml
from .models import Scenario, Variable

def _load_variable(name: str, var_data: dict) -> Variable:
    """Load a variable, handling nested components recursively."""
    # Handle components if present
    components = None
    if "components" in var_data:
        components = {}
        for comp_name, comp_data in var_data["components"].items():
            components[comp_name] = _load_variable(f"{name}_{comp_name}", comp_data)
    
    # Create variable with components
    var_dict = var_data.copy()
    if components:
        var_dict["components"] = components
    
    return Variable(name=name, **var_dict)

def load_scenario(path: str) -> Scenario:
    """Load a scenario definition from YAML."""
    with open(path, "r") as f:
        data = yaml.safe_load(f)

    variables = {k: _load_variable(k, v) for k, v in data["variables"].items()}
    return Scenario(
        name=data["name"],
        years=data["years"],
        fidelity=data.get("fidelity", "yearly"),
        cashflow_model=data.get("cashflow_model", "yearly_free_cashflow"),
        variables=variables,
    )
