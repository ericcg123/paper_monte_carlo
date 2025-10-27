"""
Storage strategy implementations.

All strategies must respect the constraint that only data up to the current
month is available for decision-making (no look-ahead bias).
"""

from abc import ABC, abstractmethod
import pandas as pd
import numpy as np
from typing import Literal, List


class StorageStrategy(ABC):
    """Base class for storage strategies."""
    
    def __init__(self, name: str):
        self.name = name
        
    @abstractmethod
    def decide(
        self,
        current_date: pd.Timestamp,
        historical_data: pd.DataFrame,
        current_price: float,
        inventory: float
    ) -> Literal["store", "sell", "hold"]:
        """
        Make storage decision for current month.
        
        Args:
            current_date: Current month timestamp
            historical_data: All data up to (but not including) current month
            current_price: Current month's de-ink price (EUR/t)
            inventory: Current inventory level (tonnes)
            
        Returns:
            "store": Add to inventory
            "sell": Sell from inventory
            "hold": Do nothing
        """
        pass


class GradualAccumulationStrategy(StorageStrategy):
    """
    Gradual accumulation and release strategy.
    
    Accumulate inventory during specified months (typically low-price months),
    then gradually release during a specified release period as prices improve.
    More capital-efficient than holding to peak.
    """
    
    def __init__(
        self,
        accumulation_months: List[int],
        release_start_month: int,
        release_end_month: int,
        max_inventory_months: float = 3.0,
        monthly_production: float = 100.0
    ):
        """
        Args:
            accumulation_months: Months to accumulate (e.g., [1, 2, 3] for Jan-Mar)
            release_start_month: When to start selling (e.g., 4 for April)
            release_end_month: When to finish selling (e.g., 9 for September)
            max_inventory_months: Maximum months of production to hold
            monthly_production: Monthly production volume in tonnes (default: 100.0)
        """
        name = (f"Lagre {accumulation_months}, "
                f"Selg {release_start_month}-{release_end_month}")
        super().__init__(name)
        
        self.accumulation_months = accumulation_months
        self.release_start_month = release_start_month
        self.release_end_month = release_end_month
        self.max_inventory_months = max_inventory_months
        self.monthly_production = monthly_production
        
    def decide(
        self,
        current_date: pd.Timestamp,
        historical_data: pd.DataFrame,
        current_price: float,
        inventory: float
    ) -> Literal["store", "sell", "hold"]:
        month = current_date.month
        
        # Phase 1: Accumulation period
        if month in self.accumulation_months:
            # Check if we've reached max inventory
            if inventory < self.max_inventory_months * self.monthly_production:
                return "store"
            else:
                return "hold"  # At capacity
        
        # Phase 2: Release period
        elif self.release_start_month <= month <= self.release_end_month:
            if inventory > 0:
                return "sell"
            else:
                return "hold"
        
        # Phase 3: Outside both periods
        else:
            # If we have inventory outside release period, sell it
            if inventory > 0:
                return "sell"
            else:
                return "hold"


def create_strategy(
    accumulation_months: List[int],
    release_start_month: int,
    release_end_month: int,
    monthly_production: float = 100.0
) -> GradualAccumulationStrategy:
    """
    Factory function to create a gradual accumulation strategy.
    
    Args:
        accumulation_months: Months to accumulate inventory (1-12)
        release_start_month: First month to start selling
        release_end_month: Last month of selling period
        monthly_production: Monthly production volume (tonnes)
        
    Returns:
        Configured GradualAccumulationStrategy
    """
    max_inventory_months = len(accumulation_months)
    
    return GradualAccumulationStrategy(
        accumulation_months=accumulation_months,
        release_start_month=release_start_month,
        release_end_month=release_end_month,
        max_inventory_months=max_inventory_months,
        monthly_production=monthly_production
    )

