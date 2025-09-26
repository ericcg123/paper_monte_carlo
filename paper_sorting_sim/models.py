"""
Pydantic data models for scenarios and variables.

- `Variable`: describes a single input to the simulation. Can be deterministic
  (fixed value) or stochastic (randomly sampled from a probability distribution).
  Optionally, a variable can be temporal, meaning it has different distributions
  or values at different time periods (e.g., electricity prices each month).

- `Scenario`: describes a full simulation setup, including a name, time horizon
  (years), the chosen cash flow model, and all associated variables. This is the
  central container passed into the Monte Carlo engine. All simulations run at
  monthly resolution.
"""

from pydantic import BaseModel
from typing import Dict, Optional, Union

class Variable(BaseModel):
    """Input variable for the simulation.

    Attributes:
        name: Name of the variable (e.g. "capex", "electricity_price").
        kind: Either "deterministic" or "stochastic".
        distribution: Name of the probability distribution to sample from
            (e.g. "normal", "uniform"). None if deterministic.
        params: Parameters for the distribution (e.g. {"mean": 100, "std": 10}).
        value: Fixed value if deterministic.
        temporal: If True, the variable can change distribution over time.
            For composite variables, can be "yearly" for yearly cycles.
        schedule: Optional mapping of time periods (int) to distribution
            definitions. Used for temporal variables.
        composite: If True, this variable is computed from components.
        components: Dictionary of component variables for composite variables.
        formula: Formula for combining components (e.g., "cycle * season_index").
    """
    name: str
    kind: str
    distribution: Optional[str] = None
    params: Dict[str, float] = {}
    value: Optional[float] = None
    temporal: Union[bool, str] = False
    schedule: Optional[Dict[int, Dict]] = None
    composite: bool = False
    components: Optional[Dict[str, 'Variable']] = None
    formula: Optional[str] = None

class Scenario(BaseModel):
    """Full scenario definition for a simulation.

    Attributes:
        name: Human-readable scenario name (e.g. "Base Case").
        years: Number of years to simulate (converted to months internally).
        cashflow_model: Name of the cash flow function to use.
        variables: Dictionary of variable names to Variable objects.
    """
    name: str
    years: int
    cashflow_model: str
    variables: Dict[str, Variable]
