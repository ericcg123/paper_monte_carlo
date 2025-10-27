"""
Data loading and preprocessing for EUWID price data.

Handles European CSV format (semicolon separators, comma decimals) and
converts to clean pandas DataFrames with proper date indexing.
"""

import pandas as pd
from pathlib import Path
from typing import Tuple


def load_euwid_data(filepath: str | Path) -> pd.DataFrame:
    """
    Load EUWID price data from CSV file.
    
    Args:
        filepath: Path to the EUWID CSV file
        
    Returns:
        DataFrame with columns: fraction, year, month, price, date (index)
    """
    # Read CSV with European format
    df = pd.read_csv(
        filepath,
        sep=';',
        decimal=',',
        encoding='utf-8'
    )
    
    # Rename columns for consistency
    df.columns = ['fraction_code', 'fraction_name', 'year', 'month', 'price']
    
    # Create date column for indexing
    df['date'] = pd.to_datetime(
        df['year'].astype(str) + '-' + df['month'].astype(str).str.zfill(2) + '-01'
    )
    
    # Clean fraction names
    df['fraction'] = df['fraction_name'].str.strip()
    
    return df


def pivot_fractions(df: pd.DataFrame) -> pd.DataFrame:
    """
    Pivot data so each fraction is a column.
    
    Args:
        df: Raw EUWID data
        
    Returns:
        DataFrame with date index and columns for each fraction
    """
    pivoted = df.pivot(
        index='date',
        columns='fraction',
        values='price'
    )
    
    # Sort by date
    pivoted = pivoted.sort_index()
    
    return pivoted


def calculate_margin(
    df: pd.DataFrame,
    eur_to_nok: float = 11.5
) -> pd.DataFrame:
    """
    Calculate the de-ink price differential for storage analysis.
    
    This represents the base value of de-ink (not accounting for storage costs).
    Processing costs are operational and occur regardless of storage decisions.
    
    Args:
        df: DataFrame with De-ink and Mix columns (in EUR/t)
        eur_to_nok: EUR to NOK exchange rate
        
    Returns:
        DataFrame with original columns plus 'deink_value_nok' and 'spread' columns
    """
    df = df.copy()
    
    # Calculate de-ink value in NOK/t
    df['deink_value_nok'] = df['De-ink'] * eur_to_nok
    
    # Calculate the spread (de-ink minus mix) for reference
    df['spread'] = (df['De-ink'] - df['Mix']) * eur_to_nok
    
    return df


def prepare_data(
    filepath: str | Path,
    eur_to_nok: float = 11.5
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Load and prepare EUWID data for analysis.
    
    Args:
        filepath: Path to EUWID CSV file
        eur_to_nok: EUR to NOK exchange rate
        
    Returns:
        Tuple of (raw_data, pivoted_with_values)
    """
    # Load raw data
    raw_df = load_euwid_data(filepath)
    
    # Pivot to wide format
    pivoted_df = pivot_fractions(raw_df)
    
    # Calculate de-ink values and spreads
    enriched_df = calculate_margin(pivoted_df, eur_to_nok)
    
    return raw_df, enriched_df

