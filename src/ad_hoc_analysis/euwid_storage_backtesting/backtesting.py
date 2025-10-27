"""
Backtesting engine for storage strategies.

Simulates storage decisions month-by-month with proper handling of:
- No look-ahead bias
- Storage costs
- Processing costs
- Inventory tracking
"""

import pandas as pd
import numpy as np
from typing import Dict, List, TYPE_CHECKING
from dataclasses import dataclass

if TYPE_CHECKING:
    from strategies import StorageStrategy


@dataclass
class Trade:
    """Represents a single storage cycle (store + sell)."""
    store_date: pd.Timestamp
    sell_date: pd.Timestamp
    store_price: float  # EUR/t
    sell_price: float   # EUR/t
    volume: float       # tonnes
    holding_months: int
    storage_cost: float  # NOK total
    processing_cost: float  # NOK total
    gross_profit: float  # NOK (price difference in NOK)
    net_profit: float   # NOK (after all costs)


@dataclass
class BacktestResults:
    """Results from a backtest run."""
    strategy_name: str
    trades: List[Trade]
    decisions_df: pd.DataFrame  # Full timeline with decisions
    total_profit: float
    total_trades: int
    win_rate: float
    avg_profit_per_trade: float
    total_volume_stored: float
    total_storage_cost: float
    total_processing_cost: float
    sharpe_ratio: float
    max_drawdown: float


def run_backtest(
    strategy: "StorageStrategy",
    data: pd.DataFrame,
    storage_cost_per_tonne_per_month: float = 50.0,
    eur_to_nok: float = 11.5,
    volume_per_action: float = 100.0,
    max_holding_months: int = 12
) -> BacktestResults:
    """
    Run backtest for a given strategy.
    
    Calculates profit from storage as:
    - Revenue from selling later vs immediately
    - Minus storage costs
    - Processing costs are operational and occur regardless
    
    Args:
        strategy: Storage strategy to test
        data: DataFrame with De-ink, Mix, OCC prices (EUR/t)
        storage_cost_per_tonne_per_month: Storage cost in NOK/t/month
        eur_to_nok: EUR to NOK exchange rate
        volume_per_action: Tonnes to store/sell per action
        max_holding_months: Maximum months to hold before forced sale
        
    Returns:
        BacktestResults object with all metrics
    """
    # Initialize tracking variables
    inventory = 0.0
    inventory_price = 0.0  # Average price paid for inventory
    inventory_date = None
    
    trades: List[Trade] = []
    decisions: List[Dict] = []
    
    # Walk through data month by month
    for i in range(len(data)):
        current_date = data.index[i]
        current_price = data.iloc[i]['De-ink']  # EUR/t
        
        # Historical data: everything before current month
        if i == 0:
            # No historical data available, create empty DataFrame with same columns
            historical_data = pd.DataFrame(columns=data.columns)
        else:
            historical_data = data.iloc[:i]
        
        # Make decision
        decision = strategy.decide(
            current_date=current_date,
            historical_data=historical_data,
            current_price=current_price,
            inventory=inventory
        )
        
        # Execute decision
        if decision == "store":
            # Add to inventory
            inventory += volume_per_action
            if inventory == volume_per_action:
                inventory_price = current_price
                inventory_date = current_date
            else:
                # Weighted average price
                inventory_price = (
                    (inventory_price * (inventory - volume_per_action) + 
                     current_price * volume_per_action) / inventory
                )
            
        elif decision == "sell" and inventory > 0:
            # Sell from inventory
            volume_sold = min(volume_per_action, inventory)
            holding_months = (current_date.year - inventory_date.year) * 12 + \
                           (current_date.month - inventory_date.month)
            
            # Calculate costs and profit
            # Profit = price appreciation - storage costs
            # Processing costs are operational and occur regardless of storage decision
            storage_cost = volume_sold * storage_cost_per_tonne_per_month * holding_months
            processing_cost = 0.0  # Not included - operational cost regardless of storage
            gross_profit = (current_price - inventory_price) * volume_sold * eur_to_nok
            net_profit = gross_profit - storage_cost
            
            # Record trade
            trade = Trade(
                store_date=inventory_date,
                sell_date=current_date,
                store_price=inventory_price,
                sell_price=current_price,
                volume=volume_sold,
                holding_months=holding_months,
                storage_cost=storage_cost,
                processing_cost=processing_cost,
                gross_profit=gross_profit,
                net_profit=net_profit
            )
            trades.append(trade)
            
            # Update inventory
            inventory -= volume_sold
            if inventory == 0:
                inventory_price = 0.0
                inventory_date = None
        
        # Force sell if holding too long
        if inventory > 0 and inventory_date is not None:
            holding_months = (current_date.year - inventory_date.year) * 12 + \
                           (current_date.month - inventory_date.month)
            
            if holding_months >= max_holding_months:
                volume_sold = inventory
                storage_cost = volume_sold * storage_cost_per_tonne_per_month * holding_months
                processing_cost = 0.0  # Not included - operational cost regardless
                gross_profit = (current_price - inventory_price) * volume_sold * eur_to_nok
                net_profit = gross_profit - storage_cost
                
                trade = Trade(
                    store_date=inventory_date,
                    sell_date=current_date,
                    store_price=inventory_price,
                    sell_price=current_price,
                    volume=volume_sold,
                    holding_months=holding_months,
                    storage_cost=storage_cost,
                    processing_cost=processing_cost,
                    gross_profit=gross_profit,
                    net_profit=net_profit
                )
                trades.append(trade)
                
                inventory = 0.0
                inventory_price = 0.0
                inventory_date = None
                decision = "forced_sell"
        
        # Record decision
        decisions.append({
            'date': current_date,
            'decision': decision,
            'deink_price': current_price,
            'inventory': inventory,
            'inventory_price': inventory_price
        })
    
    # Create decisions DataFrame
    decisions_df = pd.DataFrame(decisions)
    decisions_df.set_index('date', inplace=True)
    
    # Calculate metrics
    total_profit = sum(t.net_profit for t in trades)
    total_trades = len(trades)
    win_rate = sum(1 for t in trades if t.net_profit > 0) / total_trades if total_trades > 0 else 0
    avg_profit_per_trade = total_profit / total_trades if total_trades > 0 else 0
    total_volume_stored = sum(t.volume for t in trades)
    total_storage_cost = sum(t.storage_cost for t in trades)
    total_processing_cost = sum(t.processing_cost for t in trades)
    
    # Calculate Sharpe ratio (risk-adjusted return)
    if trades:
        returns = [t.net_profit for t in trades]
        sharpe_ratio = (np.mean(returns) / np.std(returns)) if np.std(returns) > 0 else 0
    else:
        sharpe_ratio = 0
    
    # Calculate maximum drawdown
    if trades:
        cumulative = np.cumsum([t.net_profit for t in trades])
        running_max = np.maximum.accumulate(cumulative)
        drawdown = running_max - cumulative
        max_drawdown = np.max(drawdown) if len(drawdown) > 0 else 0
    else:
        max_drawdown = 0
    
    return BacktestResults(
        strategy_name=strategy.name,
        trades=trades,
        decisions_df=decisions_df,
        total_profit=total_profit,
        total_trades=total_trades,
        win_rate=win_rate,
        avg_profit_per_trade=avg_profit_per_trade,
        total_volume_stored=total_volume_stored,
        total_storage_cost=total_storage_cost,
        total_processing_cost=total_processing_cost,
        sharpe_ratio=sharpe_ratio,
        max_drawdown=max_drawdown
    )


def run_multiple_backtests(
    strategies: List["StorageStrategy"],
    data: pd.DataFrame,
    storage_cost_per_tonne_per_month: float = 50.0,
    **kwargs
) -> List[BacktestResults]:
    """
    Run backtests for multiple strategies.
    
    Args:
        strategies: List of strategies to test
        data: Price data
        storage_cost_per_tonne_per_month: Storage cost in NOK/t/month
        **kwargs: Additional arguments passed to run_backtest
        
    Returns:
        List of BacktestResults
    """
    results = []
    for strategy in strategies:
        result = run_backtest(
            strategy=strategy,
            data=data,
            storage_cost_per_tonne_per_month=storage_cost_per_tonne_per_month,
            **kwargs
        )
        results.append(result)
    
    return results


def compare_results(results: List[BacktestResults]) -> pd.DataFrame:
    """
    Create comparison table of backtest results.
    
    Args:
        results: List of BacktestResults
        
    Returns:
        DataFrame with strategy comparison
    """
    comparison = []
    
    for result in results:
        comparison.append({
            'Strategy': result.strategy_name,
            'Total Profit (NOK)': result.total_profit,
            'Trades': result.total_trades,
            'Win Rate (%)': result.win_rate * 100,
            'Avg Profit/Trade (NOK)': result.avg_profit_per_trade,
            'Total Volume (t)': result.total_volume_stored,
            'Total Storage Cost (NOK)': result.total_storage_cost,
            'Sharpe Ratio': result.sharpe_ratio,
            'Max Drawdown (NOK)': result.max_drawdown
        })
    
    df = pd.DataFrame(comparison)
    df = df.sort_values('Total Profit (NOK)', ascending=False)
    
    return df

