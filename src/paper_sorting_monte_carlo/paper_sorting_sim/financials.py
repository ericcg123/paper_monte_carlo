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
    from scipy.optimize import newton
    
    def npv_at_rate(rate):
        return npv(rate, cashflows)
    
    def npv_derivative(rate):
        """Derivative of NPV with respect to discount rate."""
        years = np.arange(len(cashflows))
        return float(-np.sum(years * cashflows / (1 + rate) ** (years + 1)))
    
    try:
        # Use Newton's method with derivative for more robust convergence
        # Try multiple starting points to avoid local minima
        best_result = None
        best_npv = float('inf')
        
        # Try different initial guesses
        for initial_guess in [0.01, 0.05, 0.1, 0.2, -0.5]:
            try:
                result = float(newton(npv_at_rate, initial_guess, fprime=npv_derivative, maxiter=100, tol=1e-6))
                
                # Verify this is actually a root (NPV close to zero)
                npv_check = abs(npv_at_rate(result))
                if npv_check < best_npv:
                    best_result = result
                    best_npv = npv_check
            except:
                continue
        
        if best_result is None or best_npv > 1.0:  # NPV should be very close to 0
            return float('nan')
        
        result = best_result
        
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
