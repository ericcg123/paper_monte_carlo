"""
Plotly visualization functions for backtesting results.

All plots are created with Plotly and can be exported as SVG files.
Norwegian labels are used throughout for report generation.
"""

import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from typing import List, Optional, Dict
from pathlib import Path
from backtesting import BacktestResults


def save_plotly_svg(fig: go.Figure, filename: str, output_dir: Path):
    """
    Save Plotly figure as SVG file.
    
    Args:
        fig: Plotly figure object
        filename: Output filename (with .svg extension)
        output_dir: Directory to save the file
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True, parents=True)
    filepath = output_dir / filename
    
    # Simple SVG export (matches working report_plots approach)
    fig.write_image(str(filepath), format="svg")
    print(f"Lagret: {filepath}")


def plot_price_overview(
    data: pd.DataFrame,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Plot overview of EUWID prices over time.
    
    Args:
        data: DataFrame with De-ink, Mix, OCC prices
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    # Convert dates to strings for SVG compatibility
    date_strings = [d.strftime('%Y-%m') for d in data.index]
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=date_strings,
        y=data['De-ink'],
        mode='lines',
        name='De-ink',
        line=dict(color='#2E86AB', width=2)
    ))
    
    fig.add_trace(go.Scatter(
        x=date_strings,
        y=data['Mix'],
        mode='lines',
        name='Mix',
        line=dict(color='#A23B72', width=2)
    ))
    
    fig.add_trace(go.Scatter(
        x=date_strings,
        y=data['OCC'],
        mode='lines',
        name='OCC',
        line=dict(color='#F18F01', width=2)
    ))
    
    # Set up x-axis ticks
    nticks = len(date_strings)
    tick_indices = list(range(0, nticks, 6))
    tick_vals = [date_strings[i] for i in tick_indices]
    
    fig.update_layout(
        title='EUWID Priser Over Tid',
        xaxis_title='Dato',
        yaxis_title='Pris (EUR/tonn)',
        hovermode='x unified',
        template='plotly_white',
        height=500,
        legend=dict(yanchor="top", y=0.99, xanchor="right", x=0.99),
        font=dict(size=12),
        xaxis=dict(
            tickmode='array',
            tickvals=tick_vals,
            tickangle=-45
        )
    )
    
    if output_dir:
        save_plotly_svg(fig, 'prisoversikt.svg', output_dir)
    
    return fig


def plot_price_with_trade_signals(
    data: pd.DataFrame,
    result: BacktestResults,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Plot price timeline with storage and selling signals (standalone).
    
    Args:
        data: Price data
        result: Backtest results with trades
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    # Convert dates to strings for SVG compatibility (year-month for positioning)
    date_strings = [d.strftime('%Y-%m') for d in data.index]
    
    fig = go.Figure()
    
    # Price line
    fig.add_trace(go.Scatter(
        x=date_strings,
        y=data['De-ink'],
        mode='lines',
        name='De-ink pris',
        line=dict(color='#2E86AB', width=2.5),
        showlegend=True
    ))
    
    # Storage points (green up arrows)
    store_dates = [trade.store_date.strftime('%Y-%m') for trade in result.trades]
    store_prices = [trade.store_price for trade in result.trades]
    
    fig.add_trace(go.Scatter(
        x=store_dates,
        y=store_prices,
        mode='markers',
        name='Lagre',
        marker=dict(
            symbol='triangle-up',
            size=18,
            color='#06A77D',
            line=dict(width=2, color='white')
        ),
        showlegend=True
    ))
    
    # Sell points (red down arrows)
    sell_dates = [trade.sell_date.strftime('%Y-%m') for trade in result.trades]
    sell_prices = [trade.sell_price for trade in result.trades]
    
    fig.add_trace(go.Scatter(
        x=sell_dates,
        y=sell_prices,
        mode='markers',
        name='Selg',
        marker=dict(
            symbol='triangle-down',
            size=18,
            color='#D62828',
            line=dict(width=2, color='white')
        ),
        showlegend=True
    ))
    
    # Set up x-axis ticks - show only years
    # Find unique years and their first occurrence
    years_seen = {}
    for i, date_str in enumerate(date_strings):
        year = date_str[:4]  # Extract year
        if year not in years_seen:
            years_seen[year] = date_str
    
    tick_vals = list(years_seen.values())
    tick_text = list(years_seen.keys())
    
    fig.update_layout(
        title=f'Priser med Lagrings- og Salgspunkter<br><sub>{result.strategy_name}</sub>',
        xaxis_title='År',
        yaxis_title='Pris (EUR/tonn)',
        hovermode='x unified',
        template='plotly_white',
        height=500,
        font=dict(size=12),
        xaxis=dict(
            tickmode='array',
            tickvals=tick_vals,
            ticktext=tick_text,
            tickangle=0
        ),
        legend=dict(yanchor="top", y=0.99, xanchor="right", x=0.99)
    )
    
    if output_dir:
        safe_name = result.strategy_name.replace('/', '_').replace(' ', '_').replace('(', '').replace(')', '')
        save_plotly_svg(fig, f'priser_med_signaler_{safe_name}.svg', output_dir)
    
    return fig


def plot_inventory_over_time(
    result: BacktestResults,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Plot inventory levels over time (standalone).
    
    Args:
        result: Backtest results with inventory data
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    # Convert dates to strings
    inventory_dates = [d.strftime('%Y-%m') for d in result.decisions_df.index]
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=inventory_dates,
        y=result.decisions_df['inventory'],
        mode='lines',
        name='Lagerbeholdning',
        fill='tozeroy',
        line=dict(color='#7209B7', width=2.5),
        fillcolor='rgba(114, 9, 183, 0.2)',
        showlegend=False
    ))
    
    # Set up x-axis ticks - show only years
    years_seen = {}
    for i, date_str in enumerate(inventory_dates):
        year = date_str[:4]
        if year not in years_seen:
            years_seen[year] = date_str
    
    tick_vals = list(years_seen.values())
    tick_text = list(years_seen.keys())
    
    fig.update_layout(
        title=f'Lagerbeholdning Over Tid<br><sub>{result.strategy_name}</sub>',
        xaxis_title='År',
        yaxis_title='Tonn',
        hovermode='x unified',
        template='plotly_white',
        height=400,
        font=dict(size=12),
        xaxis=dict(
            tickmode='array',
            tickvals=tick_vals,
            ticktext=tick_text,
            tickangle=0
        )
    )
    
    if output_dir:
        safe_name = result.strategy_name.replace('/', '_').replace(' ', '_').replace('(', '').replace(')', '')
        save_plotly_svg(fig, f'lagerbeholdning_{safe_name}.svg', output_dir)
    
    return fig


def plot_price_with_trades(
    data: pd.DataFrame,
    result: BacktestResults,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Plot price timeline with storage and selling signals.
    
    Args:
        data: Price data
        result: Backtest results with trades
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure with subplots
    """
    fig = make_subplots(
        rows=2, cols=1,
        row_heights=[0.7, 0.3],
        subplot_titles=('Priser med Lagrings- og Salgspunkter', 'Lagerbeholdning Over Tid'),
        vertical_spacing=0.1
    )
    
    # Convert dates to strings for better SVG compatibility
    date_strings = [d.strftime('%Y-%m') for d in data.index]
    
    # Price line
    fig.add_trace(go.Scatter(
        x=date_strings,
        y=data['De-ink'],
        mode='lines',
        name='De-ink pris',
        line=dict(color='#2E86AB', width=2.5),
        showlegend=True
    ), row=1, col=1)
    
    # Storage points (green up arrows)
    store_dates = [trade.store_date.strftime('%Y-%m') for trade in result.trades]
    store_prices = [trade.store_price for trade in result.trades]
    
    fig.add_trace(go.Scatter(
        x=store_dates,
        y=store_prices,
        mode='markers',
        name='Lagre',
        marker=dict(
            symbol='triangle-up',
            size=18,
            color='#06A77D',
            line=dict(width=2, color='white')
        ),
        showlegend=True
    ), row=1, col=1)
    
    # Sell points (red down arrows)
    sell_dates = [trade.sell_date.strftime('%Y-%m') for trade in result.trades]
    sell_prices = [trade.sell_price for trade in result.trades]
    
    fig.add_trace(go.Scatter(
        x=sell_dates,
        y=sell_prices,
        mode='markers',
        name='Selg',
        marker=dict(
            symbol='triangle-down',
            size=18,
            color='#D62828',
            line=dict(width=2, color='white')
        ),
        showlegend=True
    ), row=1, col=1)
    
    # Inventory over time
    inventory_dates = [d.strftime('%Y-%m') for d in result.decisions_df.index]
    fig.add_trace(go.Scatter(
        x=inventory_dates,
        y=result.decisions_df['inventory'],
        mode='lines',
        name='Lager',
        fill='tozeroy',
        line=dict(color='#7209B7', width=2.5),
        fillcolor='rgba(114, 9, 183, 0.2)',
        showlegend=False
    ), row=2, col=1)
    
    # Set up x-axes - use every 6th tick for readability
    nticks = len(date_strings)
    tick_indices = list(range(0, nticks, 6))
    tick_vals = [date_strings[i] for i in tick_indices]
    
    fig.update_xaxes(
        title_text='Dato',
        tickmode='array',
        tickvals=tick_vals,
        tickangle=-45,
        row=1, col=1
    )
    
    fig.update_xaxes(
        title_text='Dato',
        tickmode='array',
        tickvals=tick_vals,
        tickangle=-45,
        row=2, col=1
    )
    
    fig.update_yaxes(title_text='Pris (EUR/tonn)', row=1, col=1)
    fig.update_yaxes(title_text='Tonn', row=2, col=1)
    
    fig.update_layout(
        height=800,
        hovermode='x unified',
        template='plotly_white',
        title_text=f'Lagringsstrategi: {result.strategy_name}',
        title_font_size=16,
        font=dict(size=12)
    )
    
    if output_dir:
        safe_name = result.strategy_name.replace('/', '_').replace(' ', '_').replace('(', '').replace(')', '')
        save_plotly_svg(fig, f'prisutvikling_{safe_name}.svg', output_dir)
    
    return fig


def plot_profitability_by_cost(
    scenarios_df: pd.DataFrame,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Plot profitability curves for different storage scenarios.
    
    Args:
        scenarios_df: DataFrame with columns including 'Months Stored', 'Storage Cost (NOK/t/mo)', 
                     'Annualized Profit (NOK/year)', 'Strategy'
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    fig = go.Figure()
    
    # Get unique scenarios
    for months in sorted(scenarios_df['Months Stored'].unique()):
        scenario_data = scenarios_df[scenarios_df['Months Stored'] == months]
        strategy_name = scenario_data.iloc[0]['Strategy']
        
        fig.add_trace(go.Scatter(
            x=scenario_data['Storage Cost (NOK/t/mo)'],
            y=scenario_data['Annualized Profit (NOK/year)'] / 1000,  # In thousands
            mode='lines+markers',
            name=f'{months} md: {strategy_name}',
            line=dict(width=3),
            marker=dict(size=8)
        ))
    
    # Add breakeven line
    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="red",
        annotation_text="Breakeven",
        annotation_position="right"
    )
    
    fig.update_layout(
        title='Lønnsomhet vs Lagringskostnad',
        xaxis_title='Lagringskostnad (NOK/tonn/måned)',
        yaxis_title='Årlig Profitt (1000 NOK/år)',
        hovermode='x unified',
        template='plotly_white',
        height=600,
        legend=dict(yanchor="top", y=0.99, xanchor="right", x=0.99)
    )
    
    if output_dir:
        save_plotly_svg(fig, 'loennsomhet_vs_lagringskostnad.svg', output_dir)
    
    return fig


def plot_breakeven_comparison(
    breakeven_df: pd.DataFrame,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Compare breakeven costs across scenarios.
    
    Args:
        breakeven_df: DataFrame with breakeven analysis results
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    fig = go.Figure()
    
    fig.add_trace(go.Bar(
        x=breakeven_df['Scenario'],
        y=breakeven_df['Breakeven Cost (NOK/t/mo)'],
        text=breakeven_df['Breakeven Cost (NOK/t/mo)'].round(1),
        textposition='outside',
        marker=dict(
            color=breakeven_df['Breakeven Cost (NOK/t/mo)'],
            colorscale='RdYlGn',
            showscale=True,
            colorbar=dict(title='NOK/t/md')
        )
    ))
    
    fig.update_layout(
        title='Breakeven Lagringskostnader per Scenario',
        xaxis_title='Scenario',
        yaxis_title='Breakeven Kostnad (NOK/tonn/måned)',
        template='plotly_white',
        height=500,
        showlegend=False
    )
    
    if output_dir:
        save_plotly_svg(fig, 'breakeven_sammenligning.svg', output_dir)
    
    return fig


def plot_space_requirements(
    breakeven_df: pd.DataFrame,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Visualize space requirements for each scenario.
    
    Args:
        breakeven_df: DataFrame with space calculations
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure with subplots
    """
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=(
            'Gulvareal Behov (m²)',
            'Antall Baller',
            'Maksimal Lagerbeholdning (tonn)',
            'Årlig Profitt-potensial (1000 NOK/år)'
        ),
        specs=[[{'type': 'bar'}, {'type': 'bar'}],
               [{'type': 'bar'}, {'type': 'bar'}]]
    )
    
    scenarios = breakeven_df['Scenario']
    
    # Floor space
    fig.add_trace(go.Bar(
        x=scenarios,
        y=breakeven_df['Floor Space (m2)'],
        marker_color='#2E86AB',
        text=breakeven_df['Floor Space (m2)'].round(0),
        textposition='outside',
        showlegend=False
    ), row=1, col=1)
    
    # Number of bales
    fig.add_trace(go.Bar(
        x=scenarios,
        y=breakeven_df['Num Bales'],
        marker_color='#F18F01',
        text=breakeven_df['Num Bales'].round(0),
        textposition='outside',
        showlegend=False
    ), row=1, col=2)
    
    # Max inventory
    fig.add_trace(go.Bar(
        x=scenarios,
        y=breakeven_df['Max Inventory (t)'],
        marker_color='#7209B7',
        text=breakeven_df['Max Inventory (t)'].round(0),
        textposition='outside',
        showlegend=False
    ), row=2, col=1)
    
    # Annual profit
    fig.add_trace(go.Bar(
        x=scenarios,
        y=breakeven_df['Annualized Max Profit (NOK/yr)'] / 1000,
        marker_color='#06A77D',
        text=(breakeven_df['Annualized Max Profit (NOK/yr)'] / 1000).round(0),
        textposition='outside',
        showlegend=False
    ), row=2, col=2)
    
    fig.update_yaxes(title_text='m²', row=1, col=1)
    fig.update_yaxes(title_text='Antall', row=1, col=2)
    fig.update_yaxes(title_text='Tonn', row=2, col=1)
    fig.update_yaxes(title_text='1000 NOK/år', row=2, col=2)
    
    fig.update_layout(
        title_text='Plassbehov og Profitt-potensial',
        title_font_size=16,
        height=800,
        template='plotly_white',
        showlegend=False
    )
    
    if output_dir:
        save_plotly_svg(fig, 'plassbeho_og_profitt.svg', output_dir)
    
    return fig


def plot_trade_analysis(
    result: BacktestResults,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Scatter plot of all trades: holding period vs profit.
    
    Args:
        result: Backtest results with trades
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    if not result.trades:
        return go.Figure()
    
    holding_months = [t.holding_months for t in result.trades]
    profits = [t.net_profit for t in result.trades]
    volumes = [t.volume for t in result.trades]
    
    colors = ['green' if p > 0 else 'red' for p in profits]
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=holding_months,
        y=profits,
        mode='markers',
        marker=dict(
            size=[max(8, v/20) for v in volumes],  # Min size 8, scaled by volume
            color=colors,
            opacity=0.7,
            line=dict(width=2, color='white')
        ),
        text=[f'Volum: {v:.0f}t<br>Profitt: {p:,.0f} NOK<br>Holdt: {h:.1f} md' 
              for v, p, h in zip(volumes, profits, holding_months)],
        hoverinfo='text',
        showlegend=False
    ))
    
    # Add breakeven line
    fig.add_hline(y=0, line_dash="dash", line_color="gray", line_width=2)
    
    fig.update_layout(
        title=f'Handelsanalyse: {result.strategy_name}',
        xaxis_title='Lagringstid (måneder)',
        yaxis_title='Netto Profitt (NOK)',
        template='plotly_white',
        height=500,
        hovermode='closest',
        font=dict(size=12)
    )
    
    if output_dir:
        safe_name = result.strategy_name.replace('/', '_').replace(' ', '_').replace('(', '').replace(')', '')
        save_plotly_svg(fig, f'handelsanalyse_{safe_name}.svg', output_dir)
    
    return fig


def plot_seasonal_patterns(
    data: pd.DataFrame,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Box plot showing price distribution by month.
    
    Args:
        data: Price data with DateTimeIndex
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    # Extract month from index
    monthly_data = data.copy()
    monthly_data['Month'] = monthly_data.index.month
    
    # Norwegian month names
    month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'Mai', 'Jun', 
                   'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Des']
    
    fig = go.Figure()
    
    for month in range(1, 13):
        month_data = monthly_data[monthly_data['Month'] == month]['De-ink']
        
        fig.add_trace(go.Box(
            y=month_data,
            name=month_names[month-1],
            marker_color='#2E86AB',
            boxmean='sd'
        ))
    
    fig.update_layout(
        title='Sesongmønster: De-ink Priser per Måned',
        xaxis_title='Måned',
        yaxis_title='De-ink Pris (EUR/tonn)',
        template='plotly_white',
        height=500,
        showlegend=False,
        font=dict(size=12)
    )
    
    if output_dir:
        save_plotly_svg(fig, 'sesongmoenster.svg', output_dir)
    
    return fig


def plot_cumulative_profit(
    result: BacktestResults,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Plot cumulative profit over time (gross profit from price appreciation only).
    
    Shows the value created by storing at lower prices and selling at higher prices,
    without deducting storage costs. This shows the pure benefit of the timing strategy.
    
    Args:
        result: Backtest results with trades
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    if not result.trades:
        return go.Figure()
    
    dates = [t.sell_date.strftime('%Y-%m') for t in result.trades]
    cumulative_profits = np.cumsum([t.gross_profit for t in result.trades])
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=dates,
        y=cumulative_profits,
        mode='lines+markers',
        name='Kumulativ profitt',
        line=dict(color='#06A77D', width=3),
        marker=dict(size=8),
        fill='tozeroy',
        fillcolor='rgba(6, 167, 125, 0.2)'
    ))
    
    fig.update_layout(
        title=f'Kumulativ Profitt Over Tid: {result.strategy_name}<br><sub>Brutto profitt fra prisforskjell (uten lagringskostnader)</sub>',
        xaxis_title='Dato',
        yaxis_title='Kumulativ Brutto Profitt (NOK)',
        template='plotly_white',
        height=500,
        hovermode='x',
        font=dict(size=12),
        xaxis=dict(
            tickangle=-45
        )
    )
    
    if output_dir:
        safe_name = result.strategy_name.replace('/', '_').replace(' ', '_').replace('(', '').replace(')', '')
        save_plotly_svg(fig, f'kumulativ_profitt_{safe_name}.svg', output_dir)
    
    return fig


def plot_investment_analysis(
    breakeven_df: pd.DataFrame,
    payback_years: int = 5,
    output_dir: Optional[Path] = None
) -> go.Figure:
    """
    Visualize investment requirements and returns.
    
    Args:
        breakeven_df: DataFrame with breakeven calculations
        payback_years: Payback period assumption
        output_dir: Optional directory to save SVG
        
    Returns:
        Plotly figure
    """
    # Calculate investment budgets
    max_investments = (breakeven_df['Breakeven Cost (NOK/t/mo)'] * 
                      breakeven_df['Max Inventory (t)'] * 12 * payback_years)
    
    fig = go.Figure()
    
    # Investment bars
    fig.add_trace(go.Bar(
        name='Maks Investering',
        x=breakeven_df['Scenario'],
        y=max_investments / 1000,  # In thousands
        marker_color='#7209B7',
        text=(max_investments / 1000).round(0),
        textposition='outside'
    ))
    
    # Annual profit bars
    fig.add_trace(go.Bar(
        name='Årlig Profitt',
        x=breakeven_df['Scenario'],
        y=breakeven_df['Annualized Max Profit (NOK/yr)'] / 1000,  # In thousands
        marker_color='#06A77D',
        text=(breakeven_df['Annualized Max Profit (NOK/yr)'] / 1000).round(0),
        textposition='outside'
    ))
    
    fig.update_layout(
        title=f'Investeringskrav og Avkastning ({payback_years}-års tilbakebetalingstid)',
        xaxis_title='Scenario',
        yaxis_title='1000 NOK',
        barmode='group',
        template='plotly_white',
        height=600,
        legend=dict(yanchor="top", y=0.99, xanchor="right", x=0.99)
    )
    
    if output_dir:
        save_plotly_svg(fig, 'investeringsanalyse.svg', output_dir)
    
    return fig

