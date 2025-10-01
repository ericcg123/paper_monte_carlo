"""
Sampling utilities for variables.

- `DISTRIBUTIONS`: maps string keys (e.g. "normal", "uniform") to
  numpy/scipy random sampling functions.

- `sample_variable`: given a Variable, returns a sampled value.
  Handles three cases:
    1. Deterministic variables → returns the fixed value.
    2. Stochastic variables → samples once from the configured distribution.
    3. Temporal stochastic variables → samples using the distribution defined
       for the specific time period.
"""

import numpy as np
from scipy.stats import beta, t
from typing import Optional
from .models import Variable

def beta_pert(low: float, mode: float, high: float) -> float:
    """Sample from Beta PERT distribution.
    
    Args:
        low: Minimum value
        mode: Most likely value  
        high: Maximum value
        
    Returns:
        Sampled value from Beta PERT distribution
    """
    # Convert to beta distribution parameters
    alpha = 1 + 4 * (mode - low) / (high - low)
    beta_param = 1 + 4 * (high - mode) / (high - low)
    
    # Sample from beta(0,1) then scale to (low, high)
    beta_sample = beta.rvs(alpha, beta_param)
    return low + beta_sample * (high - low)

def students_t(df: float, loc: float, scale: float) -> float:
    """Sample from Student's t-distribution.
    
    Args:
        df: Degrees of freedom (controls tail heaviness)
        loc: Location parameter (mean)
        scale: Scale parameter (similar to standard deviation)
        
    Returns:
        Sampled value from Student's t-distribution
    """
    return t.rvs(df=df, loc=loc, scale=scale)

def triangular(low: float, mode: float, high: float) -> float:
    """Sample from triangular distribution.
    
    Args:
        low: Minimum value (left endpoint)
        mode: Most likely value (peak of triangle)
        high: Maximum value (right endpoint)
        
    Returns:
        Sampled value from triangular distribution
        
    Note:
        Perfect for modeling downtime where you know:
        - Best case scenario (low)
        - Most likely scenario (mode) 
        - Worst case scenario (high)
    """
    return np.random.triangular(low, mode, high)

def lognormal(mu: float, sigma: float) -> float:
    """Sample from lognormal distribution.
    
    Args:
        mu: Mean of the underlying normal distribution (log-scale)
        sigma: Standard deviation of the underlying normal distribution (log-scale)
        
    Returns:
        Sampled value from lognormal distribution
        
    Note:
        Used for modeling yearly price cycles with multiplicative effects.
        Parameters are on log-scale: exp(mu + sigma * Z) where Z ~ N(0,1)
    """
    return np.random.lognormal(mu, sigma)

def sample_dirichlet_yields(deink_mean: float, occ_mean: float, beverage_mean: float, 
                           concentration: float = 500.0) -> tuple[float, float, float, float]:
    """Sample paper sorting yields using Dirichlet distribution to ensure they sum to 1.0.
    
    The Dirichlet distribution ensures that all yields are positive and sum to exactly 1.0,
    which is physically realistic (100% of input material is accounted for).
    
    Args:
        deink_mean: Target mean for de-ink yield (e.g., 0.34 for 34%)
        occ_mean: Target mean for OCC yield (e.g., 0.11 for 11%)
        beverage_mean: Target mean for beverage carton yield (e.g., 0.03 for 3%)
        concentration: Concentration parameter controlling variability (higher = less variable)
                      Default 500.0 gives std ~0.01-0.02, similar to original normal distributions
    
    Returns:
        Tuple of (deink_yield, occ_yield, beverage_yield, mix_yield) that sum to 1.0
        
    Note:
        Mix yield is the residual: 1 - (deink + occ + beverage)
        
    Example:
        With status quo parameters (0.34, 0.11, 0.03) and concentration=500:
        - Mean yields: deink=34%, occ=11%, beverage=3%, mix=52%
        - Std devs: ~0.01-0.02 for each yield (similar to original)
    """
    # Calculate mix mean as residual
    mix_mean = 1.0 - deink_mean - occ_mean - beverage_mean
    
    # Ensure mix_mean is positive
    if mix_mean < 0:
        # If specified means sum to >1, normalize them down
        total = deink_mean + occ_mean + beverage_mean
        deink_mean = deink_mean / total * 0.95  # Use 95% to leave room for mix
        occ_mean = occ_mean / total * 0.95
        beverage_mean = beverage_mean / total * 0.95
        mix_mean = 1.0 - deink_mean - occ_mean - beverage_mean
    
    # Convert means to Dirichlet alpha parameters
    # alpha_i = mean_i * concentration
    alphas = np.array([
        deink_mean * concentration,
        occ_mean * concentration,
        beverage_mean * concentration,
        mix_mean * concentration
    ])
    
    # Sample from Dirichlet distribution
    yields = np.random.dirichlet(alphas)
    
    return tuple(yields)  # Returns (deink, occ, beverage, mix)

# Map distribution names to sampling functions
DISTRIBUTIONS = {
    "normal": np.random.normal,
    "uniform": np.random.uniform,
    "beta_pert": beta_pert,
    "students_t": students_t,
    "triangular": triangular,
    "lognormal": lognormal,
}

def sample_variable(var: Variable, period: Optional[int] = None, yearly_cycles: Optional[dict] = None):
    """Sample a value for a given variable, with monthly and yearly temporal support.
    
    Args:
        var: Variable object to sample from
        period: Optional period index for temporal variables (0-based operational periods)
        yearly_cycles: Optional dict of yearly cycle values for composite variables
    
    Returns:
        Sampled value according to variable's distribution and temporal settings
    """
    
    if var.kind == "deterministic":
        return var.value
    
    elif var.kind == "stochastic":
        # Handle composite variables (two-level pricing model)
        if var.composite and var.components:
            if not var.formula or var.formula != "cycle * season_index":
                raise ValueError(f"Unsupported composite formula: {var.formula}")
            
            # Sample cycle component (yearly)
            cycle_var = var.components.get("cycle")
            if not cycle_var:
                raise ValueError("Composite variable missing 'cycle' component")
            
            if yearly_cycles and var.name in yearly_cycles:
                # Use pre-sampled yearly cycle
                cycle_value = yearly_cycles[var.name]
            else:
                # Sample new cycle value
                cycle_value = sample_variable(cycle_var, period)
            
            # Sample season_index component (monthly)
            season_var = var.components.get("season_index")
            if not season_var:
                raise ValueError("Composite variable missing 'season_index' component")
            
            season_value = sample_variable(season_var, period)
            
            # Apply formula: price = cycle * season_index
            return cycle_value * season_value
        
        # Handle regular temporal variables
        elif var.temporal and period is not None:
            if var.temporal == "yearly":
                # Yearly temporal: only sample at start of each year
                # This is handled by the Monte Carlo engine
                if var.distribution not in DISTRIBUTIONS:
                    raise ValueError(f"Unknown distribution: {var.distribution}")
                return DISTRIBUTIONS[var.distribution](**var.params)
            else:
                # Monthly temporal: use month-specific parameters
                month = period % 12  # Convert period to month (0-11)
                
                if var.schedule and month in var.schedule:
                    month_params = var.schedule[month]
                    return DISTRIBUTIONS[var.distribution](**month_params)
                else:
                    # Fallback to base parameters if schedule not available
                    return DISTRIBUTIONS[var.distribution](**var.params)
        else:
            # Non-temporal stochastic variable
            if var.distribution not in DISTRIBUTIONS:
                raise ValueError(f"Unknown distribution: {var.distribution}")
            return DISTRIBUTIONS[var.distribution](**var.params)
    
    else:
        raise ValueError(f"Unknown variable kind: {var.kind}")

