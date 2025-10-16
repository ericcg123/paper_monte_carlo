"""
Financial-level cash flow calculations.

Monthly cash flow functions that compute free cash flow from aggregated revenues
and operating costs. These functions call into lower-level operational
and micro-driver functions.
"""

from .operational import monthly_revenue, monthly_opex

def monthly_depreciation(capex: float, depreciation_rate: float, operational_year: int) -> float:
    """Calculate monthly depreciation expense using declining balance method.
    
    Args:
        capex: Initial capital expenditure in NOK
        depreciation_rate: Annual depreciation rate (e.g., 0.20 for 20%)
        operational_year: Operational year (0 = first year after capex, 1 = second year, etc.)
    
    Returns:
        Monthly depreciation expense in NOK
    """
    if operational_year < 0:
        return 0  # No depreciation before operations start
    
    # Calculate book value at start of year using declining balance
    book_value_start = capex * (1 - depreciation_rate) ** operational_year
    
    # Annual depreciation = book value × depreciation rate
    annual_depreciation = book_value_start * depreciation_rate
    
    # Convert to monthly
    return annual_depreciation / 12

def free_cashflow(params: dict, period: int, revenue: float = None, opex: float = None) -> float:
    """Compute free cash flow using proper EBITDA → EBIT → Tax → FCF sequence.

    Args:
        params: Dictionary with capex (NOK), depreciation_rate, tax_rate, plus operational parameters
        period: Month index (0 = capex month, 1+ = operational months)
        revenue: Pre-calculated monthly revenue (optional, will calculate if not provided)
        opex: Pre-calculated monthly opex (optional, will calculate if not provided)

    Returns:
        Free cash flow for the given month in NOK

    Logic:
    - Period 0: Capex outflow
    - Period 1+: EBITDA - Tax on (EBITDA - Depreciation) = After-tax operating cash flow
    
    Calculation sequence:
    1. EBITDA = Revenue - Opex
    2. EBIT = EBITDA - Depreciation (for tax calculation)
    3. Tax = EBIT × Tax Rate (cash outflow)
    4. After-tax Operating CF = EBITDA - Tax
    5. Free Cash Flow = After-tax Operating CF (depreciation already added back)
    """
    if period == 0:
        return -params["capex"]

    # Step 1: Calculate EBITDA (Earnings Before Interest, Tax, Depreciation, Amortization)
    # Use provided revenue/opex if available, otherwise calculate (for backward compatibility)
    if revenue is None or opex is None:
        # Note: monthly_revenue now returns tuple (revenue, inventory, stats)
        revenue_result = monthly_revenue(params, period)
        if isinstance(revenue_result, tuple):
            revenue = revenue_result[0]
        else:
            revenue = revenue_result
        opex = monthly_opex(params, period)
    
    ebitda = revenue - opex

    # Step 2: Calculate depreciation expense for tax purposes
    operational_year = (period - 1) // 12
    depreciation_expense = monthly_depreciation(
        params["capex"], 
        params["depreciation_rate"], 
        operational_year
    )

    # Step 3: Calculate EBIT (Earnings Before Interest and Tax)
    ebit = ebitda - depreciation_expense

    # Step 4: Calculate tax on EBIT (cash outflow)
    tax_payment = max(0, ebit * params["tax_rate"])  # No tax refund if EBIT is negative

    # Step 5: Calculate after-tax operating cash flow
    # EBITDA - Tax = Operating cash flow after tax
    # (Depreciation is non-cash, so we don't subtract it from cash flow)
    after_tax_operating_cf = ebitda - tax_payment

    return after_tax_operating_cf


def calculate_terminal_value(terminal_avg_fcf: float, params: dict, detailed_years: int) -> float:
    """Calculate terminal value for remaining asset life beyond detailed modeling period.
    
    Uses the average FCF from ALL operational years (excluding capex period) as a proxy 
    for cash flows in the terminal period, with optional growth factor applied. 
    This approach:
    - Avoids capex distortion (period 0)
    - Avoids end-of-period artifacts (e.g., forced inventory liquidation)
    - Provides stable estimate of "normal operations" FCF
    
    Args:
        terminal_avg_fcf: Average monthly FCF from all operational periods (NOK/month)
        params: Dictionary with discount_rate, asset_life_years, and terminal_growth_rate
        detailed_years: Number of years in detailed modeling period (from scenario.years)
    
    Returns:
        Present value of terminal cash flows (NOK)
        
    Logic:
        1. Calculate remaining years beyond detailed modeling
        2. Apply growth factor to terminal FCF for each future year
        3. Discount each year's cash flows back to present value
        4. Sum all terminal period cash flows
        
    Note:
        If asset_life_years <= detailed_years, returns 0 (no terminal period)
    """
    # Extract parameters
    discount_rate = params["discount_rate"]  # Annual rate
    asset_life_years = int(params["asset_life_years"])
    terminal_growth = params["terminal_growth_rate"]  # Annual growth rate
    
    # Calculate remaining years for terminal value
    terminal_years = asset_life_years - detailed_years
    if terminal_years <= 0:
        return 0.0  # No terminal period
    
    # Convert to monthly discount rate
    monthly_discount_rate = (1 + discount_rate) ** (1/12) - 1
    
    terminal_value = 0.0
    
    # Calculate terminal cash flows for each year in terminal period
    for terminal_year in range(terminal_years):
        # Apply growth to terminal FCF
        annual_growth_factor = (1 + terminal_growth) ** (terminal_year + 1)
        terminal_monthly_fcf = terminal_avg_fcf * annual_growth_factor
        
        # Add 12 months of cash flows for this terminal year
        for month in range(12):
            # Calculate period from start of simulation
            # Detailed period: periods 0 through (detailed_years * 12)
            # Terminal period starts at (detailed_years * 12) + 1
            # Add +1 to ensure terminal period starts AFTER the last detailed period
            period = (detailed_years * 12) + (terminal_year * 12) + month + 1
            
            # Discount factor from period 0
            discount_factor = (1 + monthly_discount_rate) ** (-period)
            
            # Add discounted cash flow
            terminal_value += terminal_monthly_fcf * discount_factor
    
    return terminal_value
