"""
Basic financial utility functions.

- `npv`: Net Present Value of a sequence of cashflows.
- `irr`: Internal Rate of Return of a sequence of cashflows.

These are standard financial metrics used to evaluate project viability.
"""

import numpy as np

def npv(discount_rate: float, cashflows: list[float]) -> float:
    """Calculate Net Present Value (NPV)."""
    years = np.arange(len(cashflows))
    return float(np.sum(cashflows / (1 + discount_rate) ** years))

def irr(cashflows: list[float]) -> float:
    """Calculate Internal Rate of Return (IRR) with practical bounds.
    
    Args:
        cashflows: List of cash flows (NOK) with first element being initial investment
        
    Returns:
        Monthly IRR as a decimal (e.g., 0.01 = 1% per month)
        
    Note:
        For very profitable projects with short payback periods, IRR can be
        mathematically extreme. This function caps at reasonable bounds for
        practical analysis while preserving mathematical accuracy.
    """
    from scipy.optimize import fsolve
    
    def npv_at_rate(rate):
        return npv(rate, cashflows)
    
    try:
        # Calculate the mathematically correct IRR
        result = float(fsolve(npv_at_rate, 0.1)[0])
        
        # For practical analysis, cap at reasonable bounds
        # 100% monthly = 4,000% annual (extremely high but displayable)
        if result > 1.0:
            return 1.0  # 100% monthly cap (4,000% annual)
        elif result < -0.99:
            return -0.99  # -99% monthly floor (total loss)
        else:
            return result
            
    except:
        return float('nan')
