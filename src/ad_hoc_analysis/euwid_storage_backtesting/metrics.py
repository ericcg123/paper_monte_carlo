"""
Performance metrics and breakeven analysis.

Calculate key performance indicators and determine breakeven storage costs.
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from backtesting import BacktestResults
    from strategies import StorageStrategy


def calculate_breakeven_storage_cost(
    strategy: "StorageStrategy",
    data: pd.DataFrame,
    eur_to_nok: float = 11.5,
    volume_per_action: float = 100.0,
    max_holding_months: int = 12,
    search_range: Tuple[float, float] = (0, 500),
    tolerance: float = 1.0
) -> float:
    """
    Find the maximum storage cost where the strategy breaks even.
    
    Uses binary search to find the storage cost that results in ~0 profit.
    
    Args:
        strategy: Storage strategy to test
        data: Price data
        eur_to_nok: EUR to NOK exchange rate
        volume_per_action: Tonnes per action
        max_holding_months: Maximum holding period
        search_range: (min, max) storage cost range to search (NOK/t/month)
        tolerance: Acceptable deviation from zero profit (NOK)
        
    Returns:
        Breakeven storage cost in NOK/t/month
    """
    from backtesting import run_backtest
    
    low, high = search_range
    
    # First check if strategy is profitable even at high cost
    result_high = run_backtest(
        strategy=strategy,
        data=data,
        storage_cost_per_tonne_per_month=high,
        eur_to_nok=eur_to_nok,
        volume_per_action=volume_per_action,
        max_holding_months=max_holding_months
    )
    
    if result_high.total_profit > 0:
        # Still profitable at max cost
        return high
    
    # Check if unprofitable even at zero cost
    result_low = run_backtest(
        strategy=strategy,
        data=data,
        storage_cost_per_tonne_per_month=low,
        eur_to_nok=eur_to_nok,
        volume_per_action=volume_per_action,
        max_holding_months=max_holding_months
    )
    
    if result_low.total_profit < 0:
        # Not profitable even at zero storage cost
        return 0.0
    
    # Binary search for breakeven
    while high - low > 0.1:  # 0.1 NOK precision
        mid = (low + high) / 2
        
        result = run_backtest(
            strategy=strategy,
            data=data,
            storage_cost_per_tonne_per_month=mid,
            eur_to_nok=eur_to_nok,
            volume_per_action=volume_per_action,
            max_holding_months=max_holding_months
        )
        
        if abs(result.total_profit) < tolerance:
            return mid
        elif result.total_profit > 0:
            low = mid
        else:
            high = mid
    
    return (low + high) / 2


def calculate_profit_vs_storage_cost(
    strategy: "StorageStrategy",
    data: pd.DataFrame,
    storage_costs: List[float],
    **kwargs
) -> pd.DataFrame:
    """
    Calculate profit for a range of storage costs.
    
    Args:
        strategy: Storage strategy to test
        data: Price data
        storage_costs: List of storage costs to test (NOK/t/month)
        **kwargs: Additional arguments for run_backtest
        
    Returns:
        DataFrame with storage costs and corresponding profits
    """
    from backtesting import run_backtest
    
    results = []
    
    for cost in storage_costs:
        result = run_backtest(
            strategy=strategy,
            data=data,
            storage_cost_per_tonne_per_month=cost,
            **kwargs
        )
        
        results.append({
            'storage_cost': cost,
            'total_profit': result.total_profit,
            'avg_profit_per_trade': result.avg_profit_per_trade,
            'total_trades': result.total_trades,
            'win_rate': result.win_rate
        })
    
    return pd.DataFrame(results)


def calculate_all_breakevens(
    strategies: List["StorageStrategy"],
    data: pd.DataFrame,
    **kwargs
) -> pd.DataFrame:
    """
    Calculate breakeven storage costs for multiple strategies.
    
    Args:
        strategies: List of strategies to test
        data: Price data
        **kwargs: Additional arguments for calculate_breakeven_storage_cost
        
    Returns:
        DataFrame with strategy names and breakeven costs
    """
    from backtesting import run_backtest
    
    breakevens = []
    
    for strategy in strategies:
        print(f"Calculating breakeven for: {strategy.name}")
        breakeven = calculate_breakeven_storage_cost(
            strategy=strategy,
            data=data,
            **kwargs
        )
        
        # Also get profit at zero storage cost
        result_zero = run_backtest(
            strategy=strategy,
            data=data,
            storage_cost_per_tonne_per_month=0.0,
            eur_to_nok=kwargs.get('eur_to_nok', 11.5),
            volume_per_action=kwargs.get('volume_per_action', 100.0),
            max_holding_months=kwargs.get('max_holding_months', 12)
        )
        
        breakevens.append({
            'Strategy': strategy.name,
            'Breakeven Storage Cost (NOK/t/month)': breakeven,
            'Max Profit (at 0 storage cost)': result_zero.total_profit,
            'Trades': result_zero.total_trades,
            'Win Rate (%)': result_zero.win_rate * 100
        })
    
    df = pd.DataFrame(breakevens)
    df = df.sort_values('Breakeven Storage Cost (NOK/t/month)', ascending=False)
    
    return df


def calculate_roi(
    result: "BacktestResults",
    initial_investment: float
) -> float:
    """
    Calculate return on investment.
    
    Args:
        result: Backtest results
        initial_investment: Initial capital invested (NOK)
        
    Returns:
        ROI as a percentage
    """
    if initial_investment == 0:
        return 0.0
    
    return (result.total_profit / initial_investment) * 100


def calculate_annualized_return(
    result: "BacktestResults",
    data: pd.DataFrame
) -> float:
    """
    Calculate annualized return.
    
    Args:
        result: Backtest results
        data: Price data (to determine time period)
        
    Returns:
        Annualized return as percentage
    """
    if len(data) == 0:
        return 0.0
    
    years = len(data) / 12
    
    if years == 0 or result.total_profit == 0:
        return 0.0
    
    # Annualized return (simple)
    return (result.total_profit / years)


def generate_performance_report(
    results: List["BacktestResults"],
    data: pd.DataFrame
) -> Dict:
    """
    Generate comprehensive performance report.
    
    Args:
        results: List of backtest results
        data: Price data
        
    Returns:
        Dictionary with various metrics and rankings
    """
    report = {
        'summary': [],
        'top_by_profit': [],
        'top_by_sharpe': [],
        'top_by_win_rate': []
    }
    
    for result in results:
        summary = {
            'strategy': result.strategy_name,
            'total_profit': result.total_profit,
            'trades': result.total_trades,
            'win_rate': result.win_rate,
            'sharpe_ratio': result.sharpe_ratio,
            'max_drawdown': result.max_drawdown,
            'avg_profit_per_trade': result.avg_profit_per_trade
        }
        report['summary'].append(summary)
    
    # Sort by different metrics
    summary_df = pd.DataFrame(report['summary'])
    
    report['top_by_profit'] = summary_df.nlargest(5, 'total_profit').to_dict('records')
    report['top_by_sharpe'] = summary_df.nlargest(5, 'sharpe_ratio').to_dict('records')
    report['top_by_win_rate'] = summary_df.nlargest(5, 'win_rate').to_dict('records')
    
    return report

