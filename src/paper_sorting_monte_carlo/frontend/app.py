"""
Paper Sorting Monte Carlo - Streamlit Frontend

Norsk web-grensesnitt for Monte Carlo-simuleringer av papirsorteringsanlegg.
"""

import sys
from pathlib import Path
import json
from datetime import datetime
from typing import Dict, Any, Optional

# Legg til parent directory (paper_sorting_monte_carlo) til Python-path
# Bruk resolve() for å få absolutt path som fungerer med Streamlit
parent_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(parent_dir))

import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

# Import simuleringskode (fra sibling-pakke)
from paper_sorting_sim.io import load_scenario
from paper_sorting_sim.montecarlo import run_monte_carlo
from paper_sorting_sim.models import Scenario

# Import analysefunksjoner
from analysis import (
    analyze_financial_metrics,
    analyze_suppliers,
    analyze_cash_flows_over_time,
    analyze_capacity_constraints
)

# Import autentisering
from auth import check_authentication, logout


# ============================================================================
# KONFIGURASJON
# ============================================================================

st.set_page_config(
    page_title="Paper Sorting Monte Carlo",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Tilpasset fargeskala
COLORS = {
    "primary": "#E10025",
    "secondary": "#384044",
    "background": "#FFFFFF",
    "accent": "#E9993E",
    "success": "#28A745",  # Grønn for positiv korrelasjon
    "danger": "#DC3545",   # Rød for negativ korrelasjon
}


# ============================================================================
# SESSION STATE INITIALISERING
# ============================================================================

def init_session_state():
    """Initialiser session state hvis ikke allerede gjort."""
    if 'initialized' not in st.session_state:
        st.session_state.initialized = True
        st.session_state.authenticated = False
        st.session_state.current_params = {}
        st.session_state.last_run_params = {}
        st.session_state.results_df = None
        st.session_state.results_list = None
        st.session_state.scenario_metadata = {}
        st.session_state.loaded_scenario_name = None
        st.session_state.loaded_scenario = None  # Scenario-objektet
        st.session_state.suppliers = []


# ============================================================================
# HJELPEFUNKSJONER
# ============================================================================

@st.cache_data
def load_scenario_cached(scenario_path: str) -> Scenario:
    """Last scenario fra YAML-fil med caching."""
    return load_scenario(scenario_path)


def get_available_scenarios() -> Dict[str, str]:
    """Hent tilgjengelige scenario-filer."""
    scenarios_dir = Path(__file__).parent.parent / "scenarios"
    scenarios = {}
    
    for yaml_file in scenarios_dir.glob("*.yaml"):
        scenarios[yaml_file.stem] = str(yaml_file)
    
    return scenarios


def extract_param_value(variable) -> float:
    """Ekstraher verdi fra Variable-objekt."""
    if variable.kind == "deterministic":
        return variable.value
    elif variable.kind == "stochastic":
        if "loc" in variable.params:
            return variable.params["loc"]
        elif "low" in variable.params and "high" in variable.params:
            low = variable.params["low"]
            high = variable.params["high"]
            mode = variable.params.get("mode", (low + high) / 2)
            return mode
        else:
            return 0.0
    return 0.0


def load_scenario_to_params(scenario: Scenario):
    """Last scenario-parametere til current_params."""
    params = {}
    
    # Last alle enkle parametere
    for name, var in scenario.variables.items():
        if not var.composite and not var.temporal:
            params[name] = extract_param_value(var)
    
    # Last leverandører
    suppliers = []
    supplier_names = ["bir_ressurs", "oyvar", "bir_bedrift", "bir_voss_hardanger", "ivar"]
    
    for supplier_name in supplier_names:
        volume_key = f"{supplier_name}_volume"
        price_key = f"{supplier_name}_price"
        deduction_key = f"{supplier_name}_price_deduction"
        
        if volume_key in scenario.variables and price_key in scenario.variables:
            volume_var = scenario.variables[volume_key]
            price_var = scenario.variables[price_key]
            
            # Check for supplier-specific deduction, fallback to global
            deduction = 440.0  # Default fallback
            if deduction_key in scenario.variables:
                deduction = extract_param_value(scenario.variables[deduction_key])
            elif "baling_cost_for_pricing" in scenario.variables:
                deduction = extract_param_value(scenario.variables["baling_cost_for_pricing"])
            
            suppliers.append({
                "name": supplier_name.replace("_", " ").title(),
                "volume": extract_param_value(volume_var),
                "price_mechanism": "dynamic" if price_var.value == -1 else "fixed",
                "price": price_var.value if price_var.value != -1 else 0,
                "deduction": deduction
            })
    
    st.session_state.current_params = params
    st.session_state.suppliers = suppliers


def apply_params_to_scenario(scenario: Scenario, params: dict):
    """Anvend parametere fra UI til scenario-objektet."""
    # Oppdater alle enkle parametere
    for param_name, param_value in params.items():
        if param_name in scenario.variables:
            var = scenario.variables[param_name]
            
            # Oppdater basert på variabeltype
            if var.kind == "deterministic":
                # Deterministisk: oppdater value direkte
                var.value = param_value
            elif var.kind == "stochastic":
                # Stokastisk: oppdater loc/mu parameter (forventet verdi)
                if "loc" in var.params:
                    var.params["loc"] = param_value
                elif "mu" in var.params:
                    var.params["mu"] = param_value
                elif "low" in var.params and "high" in var.params:
                    # For uniform/triangular: oppdater mode hvis den finnes
                    if "mode" in var.params:
                        var.params["mode"] = param_value
                    else:
                        # Ellers juster low/high rundt ny verdi
                        old_mid = (var.params["low"] + var.params["high"]) / 2
                        diff_low = old_mid - var.params["low"]
                        diff_high = var.params["high"] - old_mid
                        var.params["low"] = param_value - diff_low
                        var.params["high"] = param_value + diff_high
    
    # Oppdater leverandører
    if "suppliers" in st.session_state:
        for supplier in st.session_state.suppliers:
            supplier_key = supplier["name"].lower().replace(" ", "_")
            volume_key = f"{supplier_key}_volume"
            price_key = f"{supplier_key}_price"
            deduction_key = f"{supplier_key}_price_deduction"
            
            # Oppdater volum
            if volume_key in scenario.variables:
                var = scenario.variables[volume_key]
                if var.kind == "deterministic":
                    var.value = supplier["volume"]
                elif var.kind == "stochastic":
                    if "loc" in var.params:
                        var.params["loc"] = supplier["volume"]
                    elif "mu" in var.params:
                        var.params["mu"] = supplier["volume"]
            
            # Oppdater pris
            if price_key in scenario.variables:
                var = scenario.variables[price_key]
                if supplier["price_mechanism"] == "dynamic":
                    var.value = -1  # Dynamisk prising
                else:
                    var.value = supplier["price"]  # Fast pris
            
            # Oppdater prisdeduction for dynamisk prising
            if supplier["price_mechanism"] == "dynamic" and deduction_key in scenario.variables:
                var = scenario.variables[deduction_key]
                if var.kind == "deterministic":
                    var.value = supplier.get("deduction", 440.0)
                elif var.kind == "stochastic":
                    if "loc" in var.params:
                        var.params["loc"] = supplier.get("deduction", 440.0)


def params_changed() -> bool:
    """Sjekk om parametere har endret seg siden forrige kjøring."""
    if not st.session_state.last_run_params:
        return False
    
    return st.session_state.current_params != st.session_state.last_run_params


def format_number(num: float, decimals: int = 0) -> str:
    """Formater tall med tusen-separator."""
    if pd.isna(num):
        return "N/A"
    return f"{num:,.{decimals}f}".replace(",", " ").replace(".", ",")


# ============================================================================
# KONFIGURASJONSFANE
# ============================================================================

def render_configuration_tab():
    """Render konfigurasjonsfanen med alle parameter-seksjoner."""
    st.header("⚙️ Konfigurasjon")
    
    # Kontrollpanel
    st.subheader("Kontrollpanel")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        # Scenario-valg
        scenarios = get_available_scenarios()
        scenario_names = list(scenarios.keys())
        selected_scenario = st.selectbox(
            "Velg scenario",
            scenario_names,
            index=0 if scenario_names else None
        )
        
        if selected_scenario:
            scenario_path = scenarios[selected_scenario]
            
            # Last scenario ved endring
            if st.session_state.get('loaded_scenario_name') != selected_scenario:
                scenario = load_scenario_cached(scenario_path)
                st.session_state.loaded_scenario_name = selected_scenario
                st.session_state.loaded_scenario = scenario  # Lagre scenario-objektet
                load_scenario_to_params(scenario)
    
    with col2:
        iterations = st.slider(
            "Antall iterasjoner",
            min_value=500,
            max_value=5000,
            value=1000,
            step=100,
            help="Flere iterasjoner gir mer presise resultater, men tar lengre tid"
        )
        
        if iterations > 2000:
            st.info("⏱️ >2000 iterasjoner kan ta 1-2 minutter")
    
    with col3:
        seed = st.number_input(
            "Tilfeldig seed (valgfritt)",
            min_value=0,
            max_value=99999,
            value=4,
            help="Bruk samme seed for reproduserbare resultater"
        )
    
    # Parameter-endring indikator
    if params_changed():
        st.warning("⚠️ Parametere har endret seg siden forrige kjøring")
    
    st.divider()
    
    # Parameter-seksjoner
    render_financial_parameters()
    render_operating_costs()
    render_labor_costs()
    render_suppliers()
    render_processing_yields()
    render_operational_constraints()
    render_terminal_value()
    render_storage_parameters()
    
    # Kjør simulering-knapp
    st.divider()
    
    col1, col2, col3 = st.columns([1, 1, 2])
    
    with col1:
        run_button = st.button(
            "🚀 Kjør Simulering",
            type="primary",
            use_container_width=True
        )
    
    with col2:
        if st.button("↺ Nullstill til scenario", use_container_width=True):
            if st.session_state.loaded_scenario_name:
                scenario_path = scenarios[st.session_state.loaded_scenario_name]
                scenario = load_scenario_cached(scenario_path)
                st.session_state.loaded_scenario = scenario  # Oppdater scenario-objektet
                load_scenario_to_params(scenario)
                st.rerun()
    
    # Kjør simulering
    if run_button:
        run_simulation(iterations, seed, scenario_path)


def render_financial_parameters():
    """Render finansielle parametere."""
    with st.expander("💰 Finansielle Parametere", expanded=False):
        col1, col2, col3 = st.columns(3)
        
        with col1:
            discount_rate = st.number_input(
                "Diskonteringsrente (%)",
                min_value=0.0,
                max_value=20.0,
                value=st.session_state.current_params.get("discount_rate", 0.09) * 100,
                step=0.5,
                help="Årlig diskonteringsrente for NPV-beregning"
            )
            st.session_state.current_params["discount_rate"] = discount_rate / 100
        
        with col2:
            capex = st.number_input(
                "Kapitalinvestering (NOK)",
                min_value=0.0,
                max_value=100_000_000.0,
                value=st.session_state.current_params.get("capex", 3_000_000.0),
                step=100_000.0,
                help="Total initial kapitalinvestering"
            )
            st.session_state.current_params["capex"] = capex
        
        with col3:
            volume_growth = st.number_input(
                "Volumvekst (% per år)",
                min_value=-10.0,
                max_value=20.0,
                value=st.session_state.current_params.get("volume_growth_rate", 0.0) * 100,
                step=0.5,
                help="Årlig vekstrate i innkommende volum"
            )
            st.session_state.current_params["volume_growth_rate"] = volume_growth / 100


def render_operating_costs():
    """Render faste driftskostnader."""
    with st.expander("🏭 Faste Driftskostnader", expanded=False):
        col1, col2 = st.columns(2)
        
        with col1:
            service_cost = st.number_input(
                "Service og vedlikehold (NOK/år)",
                min_value=0.0,
                max_value=5_000_000.0,
                value=st.session_state.current_params.get("service_maintenance_cost_annual", 1_200_000.0),
                step=50_000.0
            )
            st.session_state.current_params["service_maintenance_cost_annual"] = service_cost
            
            fuel_cost = st.number_input(
                "Drivstoffkostnader (NOK/år)",
                min_value=0.0,
                max_value=1_000_000.0,
                value=st.session_state.current_params.get("fuel_cost_annual", 250_000.0),
                step=10_000.0
            )
            st.session_state.current_params["fuel_cost_annual"] = fuel_cost
            
            baling_wire_cost = st.number_input(
                "Balletråd (NOK/år)",
                min_value=0.0,
                max_value=2_000_000.0,
                value=st.session_state.current_params.get("baling_wire_cost_annual", 600_000.0),
                step=25_000.0
            )
            st.session_state.current_params["baling_wire_cost_annual"] = baling_wire_cost
        
        with col2:
            insurance_cost = st.number_input(
                "Forsikring (NOK/år)",
                min_value=0.0,
                max_value=3_000_000.0,
                value=st.session_state.current_params.get("insurance_cost_annual", 1_000_000.0),
                step=50_000.0
            )
            st.session_state.current_params["insurance_cost_annual"] = insurance_cost
            
            admin_cost = st.number_input(
                "Administrative kostnader (NOK/år)",
                min_value=0.0,
                max_value=2_000_000.0,
                value=st.session_state.current_params.get("administrative_cost_annual", 500_000.0),
                step=25_000.0
            )
            st.session_state.current_params["administrative_cost_annual"] = admin_cost


def render_labor_costs():
    """Render lønnskostnader."""
    with st.expander("👥 Lønnskostnader", expanded=False):
        st.write("**Antall ansatte per skift**")
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            shift1 = st.number_input(
                "Skift 1",
                min_value=0,
                max_value=20,
                value=int(st.session_state.current_params.get("shift_1_workers", 3)),
                step=1
            )
            st.session_state.current_params["shift_1_workers"] = shift1
        
        with col2:
            shift2 = st.number_input(
                "Skift 2",
                min_value=0,
                max_value=20,
                value=int(st.session_state.current_params.get("shift_2_workers", 2)),
                step=1
            )
            st.session_state.current_params["shift_2_workers"] = shift2
        
        with col3:
            shift3 = st.number_input(
                "Skift 3",
                min_value=0,
                max_value=20,
                value=int(st.session_state.current_params.get("shift_3_workers", 0)),
                step=1
            )
            st.session_state.current_params["shift_3_workers"] = shift3
        
        st.write("**Lørdagsarbeid**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            saturday_enabled = st.checkbox(
                "Aktiver lørdagsarbeid ved overflow",
                value=st.session_state.current_params.get("enable_saturday_overflow_work", 1) == 1
            )
            st.session_state.current_params["enable_saturday_overflow_work"] = 1 if saturday_enabled else 0
        
        with col2:
            saturday_workers = st.number_input(
                "Antall ansatte, lørdag",
                min_value=0,
                max_value=10,
                value=int(st.session_state.current_params.get("saturday_shift_workers", 0)),
                step=1,
                disabled=not saturday_enabled
            )
            st.session_state.current_params["saturday_shift_workers"] = saturday_workers
        
        with col3:
            saturday_freq = st.number_input(
                "Lørdager/måned ved overflow",
                min_value=0,
                max_value=4,
                value=int(st.session_state.current_params.get("saturday_work_frequency_when_overflow", 2)),
                step=1,
                disabled=not saturday_enabled
            )
            st.session_state.current_params["saturday_work_frequency_when_overflow"] = saturday_freq
        
        st.write("**Lønnskostnader**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            wage = st.number_input(
                "Årslønn per ansatt (NOK)",
                min_value=300_000.0,
                max_value=1_000_000.0,
                value=st.session_state.current_params.get("annual_wage_per_worker", 550_000.0),
                step=10_000.0
            )
            st.session_state.current_params["annual_wage_per_worker"] = wage
        
        with col2:
            social_cost = st.number_input(
                "Sosiale kostnader (% av lønn)",
                min_value=0.0,
                max_value=100.0,
                value=st.session_state.current_params.get("social_cost_rate", 0.35) * 100,
                step=1.0
            )
            st.session_state.current_params["social_cost_rate"] = social_cost / 100
        
        with col3:
            saturday_premium = st.number_input(
                "Lørdagstillegg (%)",
                min_value=0.0,
                max_value=200.0,
                value=st.session_state.current_params.get("saturday_overtime_premium_rate", 1.0) * 100,
                step=10.0
            )
            st.session_state.current_params["saturday_overtime_premium_rate"] = saturday_premium / 100


def render_suppliers():
    """Render leverandør-konfigurasjon."""
    with st.expander("🚚 Leverandører", expanded=False):
        st.info("💡 **Prisfratrekk per leverandør**: Høyere fratrekk = lavere kostnad for deg (leverandør betaler mer for prosessering)")
        
        # Vis leverandører
        for i, supplier in enumerate(st.session_state.suppliers):
            st.write(f"**Leverandør {i+1}: {supplier['name']}**")
            col1, col2, col3, col4, col5 = st.columns([2, 2, 2, 2, 1])
            
            with col1:
                supplier['volume'] = st.number_input(
                    "Volum (tonn/år)",
                    min_value=0.0,
                    max_value=50_000.0,
                    value=supplier['volume'],
                    step=100.0,
                    key=f"supplier_volume_{i}"
                )
            
            with col2:
                supplier['price_mechanism'] = st.selectbox(
                    "Prismekanisme",
                    ["dynamic", "fixed"],
                    index=0 if supplier['price_mechanism'] == "dynamic" else 1,
                    format_func=lambda x: "Dynamisk" if x == "dynamic" else "Fast",
                    key=f"supplier_mechanism_{i}"
                )
            
            with col3:
                if supplier['price_mechanism'] == "fixed":
                    supplier['price'] = st.number_input(
                        "Pris (NOK/tonn)",
                        min_value=-1000.0,
                        max_value=2000.0,
                        value=float(supplier['price']),
                        step=10.0,
                        key=f"supplier_price_{i}"
                    )
                else:
                    # Show fratrekk field for dynamic pricing
                    supplier['deduction'] = st.number_input(
                        "Fratrekk (NOK/tonn)",
                        min_value=0.0,
                        max_value=1000.0,
                        value=float(supplier.get('deduction', 440.0)),
                        step=10.0,
                        key=f"supplier_deduction_{i}",
                        help="Høyere fratrekk = lavere pris du betaler"
                    )
                    supplier['price'] = -1
            
            with col4:
                if supplier['price_mechanism'] == "dynamic":
                    # Show calculated price range info
                    example_market = 45.0  # EUR/t
                    example_exr = 11.5  # NOK/EUR
                    example_price = (example_market * example_exr) - supplier.get('deduction', 440.0)
                    st.caption(f"Eks: {example_market}EUR × {example_exr} - {supplier.get('deduction', 440.0):.0f} = {example_price:.0f} NOK/t")
                else:
                    st.caption("")  # Empty for alignment
            
            with col5:
                if st.button("🗑️", key=f"remove_supplier_{i}"):
                    st.session_state.suppliers.pop(i)
                    st.rerun()
            
            st.divider()
        
        # Legg til ny leverandør
        if st.button("➕ Legg til leverandør"):
            st.session_state.suppliers.append({
                "name": f"Ny Leverandør {len(st.session_state.suppliers) + 1}",
                "volume": 1000.0,
                "price_mechanism": "fixed",
                "price": 200.0,
                "deduction": 440.0
            })
            st.rerun()


def render_processing_yields():
    """Render prosessutbytter."""
    with st.expander("♻️ Prosessutbytter", expanded=False):
        col1, col2, col3 = st.columns(3)
        
        with col1:
            deink_yield = st.number_input(
                "Deink-utbytte (%)",
                min_value=0.0,
                max_value=100.0,
                value=st.session_state.current_params.get("deink_yield", 0.34) * 100,
                step=1.0
            )
            st.session_state.current_params["deink_yield"] = deink_yield / 100
        
        with col2:
            occ_yield = st.number_input(
                "OCC-utbytte (%)",
                min_value=0.0,
                max_value=100.0,
                value=st.session_state.current_params.get("occ_yield", 0.11) * 100,
                step=1.0
            )
            st.session_state.current_params["occ_yield"] = occ_yield / 100
        
        with col3:
            beverage_yield = st.number_input(
                "Drikkekarton-utbytte (%)",
                min_value=0.0,
                max_value=100.0,
                value=st.session_state.current_params.get("beverage_carton_yield", 0.03) * 100,
                step=1.0
            )
            st.session_state.current_params["beverage_carton_yield"] = beverage_yield / 100
        
        # Beregn mix-utbytte
        total_yield = deink_yield + occ_yield + beverage_yield
        mix_yield = 100 - total_yield
        
        if total_yield > 100:
            st.error(f"⚠️ Total utbytte kan ikke overstige 100% (nå: {total_yield:.1f}%)")
        else:
            st.info(f"📊 Beregnet mix-utbytte: {mix_yield:.1f}%")


def render_operational_constraints():
    """Render operasjonelle begrensninger."""
    with st.expander("⚙️ Operasjonelle Begrensninger", expanded=False):
        col1, col2 = st.columns(2)
        
        with col1:
            sorting_capacity = st.number_input(
                "Sorteringskapasitet (tonn/time)",
                min_value=1.0,
                max_value=20.0,
                value=st.session_state.current_params.get("sorting_capacity_tonnes_per_hour", 7.0),
                step=0.5
            )
            st.session_state.current_params["sorting_capacity_tonnes_per_hour"] = sorting_capacity
            
            working_days = st.number_input(
                "Arbeidsdager per år",
                min_value=200,
                max_value=300,
                value=int(st.session_state.current_params.get("working_days_per_year", 240)),
                step=5
            )
            st.session_state.current_params["working_days_per_year"] = working_days
        
        with col2:
            efficiency = st.number_input(
                "Effektiv sorteringseffektivitet (%)",
                min_value=0.0,
                max_value=100.0,
                value=st.session_state.current_params.get("effective_sorting_efficiency", 0.75) * 100,
                step=5.0,
                help="6 effektive timer per 8-timers skift"
            )
            st.session_state.current_params["effective_sorting_efficiency"] = efficiency / 100
            
            downtime = st.number_input(
                "Uforutsett nedetid (%)",
                min_value=0.0,
                max_value=50.0,
                value=st.session_state.current_params.get("unforeseen_downtime_percentage", 0.15) * 100,
                step=1.0
            )
            st.session_state.current_params["unforeseen_downtime_percentage"] = downtime / 100


def render_terminal_value():
    """Render terminalverdi-parametere."""
    with st.expander("📈 Terminalverdi", expanded=False):
        col1, col2 = st.columns(2)
        
        with col1:
            asset_life = st.number_input(
                "Levetid for anlegg (år)",
                min_value=5,
                max_value=30,
                value=int(st.session_state.current_params.get("asset_life_years", 8)),
                step=1
            )
            st.session_state.current_params["asset_life_years"] = asset_life
        
        with col2:
            terminal_growth = st.number_input(
                "Vekstrate for terminalperiode (%)",
                min_value=-10.0,
                max_value=10.0,
                value=st.session_state.current_params.get("terminal_growth_rate", 0.0) * 100,
                step=0.5
            )
            st.session_state.current_params["terminal_growth_rate"] = terminal_growth / 100


def render_storage_parameters():
    """Render lagringsparametere."""
    with st.expander("📦 Lagring", expanded=False):
        col1, col2 = st.columns(2)
        
        with col1:
            storage_capacity = st.number_input(
                "Lagringskapasitet (tonn)",
                min_value=0.0,
                max_value=5000.0,
                value=st.session_state.current_params.get("storage_capacity_tonnes", 0.0),
                step=100.0,
                help="0 = lagring deaktivert"
            )
            st.session_state.current_params["storage_capacity_tonnes"] = storage_capacity
        
        with col2:
            storage_cost = st.number_input(
                "Lagringskostnad (NOK/tonn/måned)",
                min_value=0.0,
                max_value=200.0,
                value=st.session_state.current_params.get("storage_cost_per_tonne_per_month", 50.0),
                step=5.0
            )
            st.session_state.current_params["storage_cost_per_tonne_per_month"] = storage_cost
        
        if storage_capacity == 0:
            st.info("ℹ️ Lagring er deaktivert (kapasitet = 0)")


def run_simulation(iterations: int, seed: int, scenario_path: str):
    """Kjør Monte Carlo-simulering."""
    try:
        # Last scenario
        scenario = load_scenario_cached(scenario_path)
        
        # VIKTIG: Oppdater scenario med parametere fra UI
        apply_params_to_scenario(scenario, st.session_state.current_params)
        
        # Kjør simulering med progress bar
        with st.spinner(f"Kjører {iterations} iterasjoner..."):
            progress_bar = st.progress(0)
            
            # Kjør simulering (med progress bar fra tqdm)
            results = run_monte_carlo(
                scenario,
                n_iter=iterations,
                seed=seed,
                show_progress=False  # Vi bruker Streamlit progress bar
            )
            
            progress_bar.progress(100)
        
        # Lagre resultater
        st.session_state.results_list = results
        st.session_state.results_df = pd.DataFrame(results)
        st.session_state.last_run_params = st.session_state.current_params.copy()
        st.session_state.scenario_metadata = {
            "name": scenario.name,
            "iterations": iterations,
            "seed": seed,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        st.success(f"✅ Simulering fullført! {len(results)} iterasjoner kjørt.")
        st.balloons()
        
    except Exception as e:
        st.error(f"❌ Feil under simulering: {str(e)}")
        st.exception(e)


# ============================================================================
# RESULTATFANE
# ============================================================================

def render_results_tab():
    """Render resultatfanen."""
    st.header("📊 Resultater")
    
    if st.session_state.results_df is None:
        st.info("ℹ️ Ingen resultater ennå. Kjør en simulering først.")
        return
    
    df = st.session_state.results_df
    metadata = st.session_state.scenario_metadata
    
    # Vis metadata
    st.write(f"**Scenario:** {metadata.get('name', 'N/A')}")
    st.write(f"**Iterasjoner:** {metadata.get('iterations', 'N/A'):,}")
    st.write(f"**Kjørt:** {metadata.get('timestamp', 'N/A')}")
    
    st.divider()
    
    # Nøkkeltall
    render_key_metrics(df)
    
    st.divider()
    
    # Detaljerte seksjoner  
    tabs = st.tabs([
        "Finansielle Metrikker",
        "Kontantstrøm",
        "Økonomi",
        "Sensitivitet",
        "Leverandører",
        "Produksjon",
        "Kapasitetsutnyttelse",
        # "Lagerstatus",  # KOMMER SENERE
        "Input-variabler",
        "Last ned"
    ])
    
    with tabs[0]:
        render_financial_metrics(df)
    
    with tabs[1]:
        render_cashflow_analysis(df)
    
    with tabs[2]:
        render_economic_statement(df)
    
    with tabs[3]:
        render_sensitivity_analysis(df)
    
    with tabs[4]:
        render_supplier_analysis(df)
    
    with tabs[5]:
        render_operational_metrics(df)
    
    with tabs[6]:
        render_capacity_analysis(df)
    
    # with tabs[7]:  # LAGER - KOMMER SENERE
    #     render_storage_analysis(df)
    
    with tabs[7]:  # Flyttet fra tabs[8]
        render_input_variables(df, st.session_state.get('loaded_scenario'))
    
    with tabs[8]:  # Flyttet fra tabs[9]
        render_download_section(df)


def calculate_payback_time(monthly_cashflows: list) -> float:
    """
    Beregn tilbakebetalingstid fra månedlige kontantstrømmer.
    
    Args:
        monthly_cashflows: Liste over månedlige kontantstrømmer (inkl. negativ capex i periode 0)
        
    Returns:
        Antall måneder til tilbakebetaling, eller NaN hvis aldri tilbakebetalt
    """
    if not monthly_cashflows:
        return np.nan
    
    cumulative = np.cumsum(monthly_cashflows)
    
    # Finn første periode hvor kumulativ cashflow blir positiv
    positive_periods = np.where(cumulative > 0)[0]
    
    if len(positive_periods) == 0:
        return np.nan  # Aldri tilbakebetalt
    
    return float(positive_periods[0])


def render_key_metrics(df: pd.DataFrame):
    """Render nøkkeltall-kort."""
    # Sjekk om dette er en cached/tidligere kjøring
    is_cached = st.session_state.current_params != st.session_state.last_run_params
    cache_indicator = " (siste kjøring)" if is_cached else ""
    
    st.subheader(f"Nøkkeltall{cache_indicator}")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        mean_npv = df['npv'].mean()
        st.metric(
            "Gjennomsnitt NPV",
            f"{format_number(mean_npv)} NOK"
        )
    
    with col2:
        npv_positive_prob = (df['npv'] > 0).mean() * 100
        st.metric(
            "NPV > 0 Sannsynlighet",
            f"{npv_positive_prob:.1f}%"
        )
    
    with col3:
        median_npv = df['npv'].median()
        st.metric(
            "Median NPV",
            f"{format_number(median_npv)} NOK"
        )
    
    with col4:
        # Beregn payback time for alle iterasjoner
        if 'monthly_cashflows' in df.columns:
            payback_times = df['monthly_cashflows'].apply(calculate_payback_time)
            
            # Fjern NaN (iterasjoner som aldri tilbakebetaler)
            valid_payback = payback_times.dropna()
            
            if len(valid_payback) > 0:
                median_payback = valid_payback.median()
                pct_with_payback = (len(valid_payback) / len(payback_times)) * 100
                
                st.metric(
                    "Median Tilbakebetalingstid",
                    f"{median_payback:.1f} mnd",
                    delta=f"{pct_with_payback:.0f}% betaler tilbake"
                )
            else:
                st.metric(
                    "Median Tilbakebetalingstid",
                    "Ingen",
                    delta="0% betaler tilbake"
                )
        else:
            st.metric(
                "Median Tilbakebetalingstid",
                "N/A",
                delta="Data ikke tilgjengelig"
            )


def render_financial_metrics(df: pd.DataFrame):
    """Render finansielle metrikker."""
    st.subheader("Finansielle Metrikker")
    
    # Lag subplots: NPV Distribution og NPV vs Terminal Value
    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("NPV-fordeling", "NPV vs Terminalverdi")
    )
    
    # NPV-fordeling
    fig.add_trace(
        go.Histogram(
            x=df['npv'],
            name='NPV',
            nbinsx=50,
            marker_color=COLORS['primary'],
            opacity=0.7,
            hovertemplate="NPV: %{x:,.0f} NOK<br>Frekvens: %{y}<extra></extra>"
        ),
        row=1, col=1
    )
    
    # Legg til vertikale linjer for percentiler (NPV)
    p25 = df['npv'].quantile(0.25)
    p50 = df['npv'].quantile(0.50)
    p75 = df['npv'].quantile(0.75)
    npv_mean = df['npv'].mean()
    
    fig.add_vline(x=npv_mean, line_dash="dash", line_color=COLORS['secondary'], 
                  annotation_text=f"μ={format_number(npv_mean)}", row=1, col=1)
    fig.add_vline(x=0, line_dash="solid", line_color="red", annotation_text="NPV=0", row=1, col=1)
    
    # NPV vs Terminal Value scatter
    if 'terminal_value' in df.columns:
        # Fjern NaN og inf verdier for plotting
        mask = np.isfinite(df['terminal_value']) & np.isfinite(df['npv'])
        df_clean = df[mask]
        
        if len(df_clean) > 0:
            fig.add_trace(
                go.Scatter(
                    x=df_clean['terminal_value'],
                    y=df_clean['npv'],
                    mode='markers',
                    marker=dict(
                        size=4,
                        color=df_clean['npv'],
                        colorscale='RdYlGn',
                        showscale=True,
                        colorbar=dict(title="NPV", x=1.15),
                        opacity=0.6
                    ),
                    hovertemplate="Terminalverdi: %{x:,.0f}<br>NPV: %{y:,.0f}<extra></extra>",
                    name='NPV vs TV'
                ),
                row=1, col=2
            )
            
            # Legg til trendlinje (med error handling)
            try:
                if len(df_clean) > 10:  # Trenger nok datapunkter
                    z = np.polyfit(df_clean['terminal_value'], df_clean['npv'], 1)
                    p = np.poly1d(z)
                    x_trend = np.linspace(df_clean['terminal_value'].min(), 
                                         df_clean['terminal_value'].max(), 100)
                    
                    fig.add_trace(
                        go.Scatter(
                            x=x_trend,
                            y=p(x_trend),
                            mode='lines',
                            line=dict(color='red', dash='dash'),
                            name='Trend',
                            hoverinfo='skip'
                        ),
                        row=1, col=2
                    )
            except (np.linalg.LinAlgError, ValueError):
                # Hvis trendlinje feiler, fortsett uten den
                pass
    
    fig.update_xaxes(title_text="NPV (NOK)", row=1, col=1)
    fig.update_yaxes(title_text="Frekvens", row=1, col=1)
    fig.update_xaxes(title_text="Terminalverdi (NOK)", row=1, col=2)
    fig.update_yaxes(title_text="NPV (NOK)", row=1, col=2)
    
    fig.update_layout(
        height=500,
        showlegend=False
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Statistikk
    col1, col2 = st.columns(2)
    
    with col1:
        st.write("**NPV Statistikk**")
        stats_df = pd.DataFrame({
            "Metrikk": ["Gjennomsnitt", "Median", "Std. avvik", "P25", "P75", "Min", "Max"],
            "Verdi (NOK)": [
                format_number(df['npv'].mean()),
                format_number(df['npv'].median()),
                format_number(df['npv'].std()),
                format_number(p25),
                format_number(p75),
                format_number(df['npv'].min()),
                format_number(df['npv'].max())
            ]
        })
        st.dataframe(stats_df, hide_index=True)
    
    with col2:
        st.write("**Sannsynligheter**")
        prob_df = pd.DataFrame({
            "Terskel": ["NPV > 0", "NPV > 1M", "NPV > 5M", "NPV > 10M"],
            "Sannsynlighet": [
                f"{(df['npv'] > 0).mean() * 100:.1f}%",
                f"{(df['npv'] > 1_000_000).mean() * 100:.1f}%",
                f"{(df['npv'] > 5_000_000).mean() * 100:.1f}%",
                f"{(df['npv'] > 10_000_000).mean() * 100:.1f}%"
            ]
        })
        st.dataframe(prob_df, hide_index=True)
    
    # Payback Time Analysis
    st.divider()
    st.write("### 📅 Tilbakebetalingstid")
    
    if 'monthly_cashflows' in df.columns:
        payback_times = df['monthly_cashflows'].apply(calculate_payback_time)
        valid_payback = payback_times.dropna()
        
        if len(valid_payback) > 0:
            # Konverter til år for bedre lesbarhet
            payback_years = valid_payback / 12
            
            fig_payback = go.Figure()
            
            fig_payback.add_trace(go.Histogram(
                x=payback_years,
                nbinsx=30,
                marker_color=COLORS['accent'],
                opacity=0.7,
                hovertemplate="Tilbakebetalingstid: %{x:.1f} år<br>Frekvens: %{y}<extra></extra>"
            ))
            
            # Legg til median-linje
            median_years = payback_years.median()
            fig_payback.add_vline(
                x=median_years,
                line_dash="dash",
                line_color=COLORS['success'],
                annotation_text=f"Median: {median_years:.1f} år"
            )
            
            fig_payback.update_layout(
                title="Fordeling av Tilbakebetalingstid",
                xaxis_title="Tilbakebetalingstid (år)",
                yaxis_title="Frekvens",
                height=400,
                showlegend=False
            )
            
            st.plotly_chart(fig_payback, use_container_width=True)
            
            # Payback statistikk
            col1, col2, col3 = st.columns(3)
            
            with col1:
                pct_payback = (len(valid_payback) / len(payback_times)) * 100
                st.metric(
                    "Iterasjoner med Tilbakebetaling",
                    f"{pct_payback:.1f}%",
                    delta=f"{len(valid_payback):,} av {len(payback_times):,}"
                )
            
            with col2:
                st.metric(
                    "Median Tilbakebetalingstid",
                    f"{median_years:.1f} år",
                    delta=f"{valid_payback.median():.0f} måneder"
                )
            
            with col3:
                mean_years = payback_years.mean()
                st.metric(
                    "Gjennomsnittlig Tilbakebetalingstid",
                    f"{mean_years:.1f} år",
                    delta=f"Std: {payback_years.std():.1f} år"
                )
            
            # Detailed statistics table
            st.write("**Detaljert Statistikk**")
            payback_stats_df = pd.DataFrame({
                "Metrikk": ["Gjennomsnitt", "Median", "Std. avvik", "Min", "Max", "P25", "P75"],
                "År": [
                    f"{payback_years.mean():.2f}",
                    f"{payback_years.median():.2f}",
                    f"{payback_years.std():.2f}",
                    f"{payback_years.min():.2f}",
                    f"{payback_years.max():.2f}",
                    f"{payback_years.quantile(0.25):.2f}",
                    f"{payback_years.quantile(0.75):.2f}"
                ],
                "Måneder": [
                    f"{valid_payback.mean():.0f}",
                    f"{valid_payback.median():.0f}",
                    f"{valid_payback.std():.0f}",
                    f"{valid_payback.min():.0f}",
                    f"{valid_payback.max():.0f}",
                    f"{valid_payback.quantile(0.25):.0f}",
                    f"{valid_payback.quantile(0.75):.0f}"
                ]
            })
            st.dataframe(payback_stats_df, hide_index=True, use_container_width=True)
        else:
            st.warning("⚠️ Ingen iterasjoner har positiv tilbakebetaling innenfor simuleringsperioden.")
            st.info("Dette betyr at prosjektet ikke genererer nok positive kontantstrømmer til å dekke initial investering.")
    else:
        st.info("Kontantstrøm-data ikke tilgjengelig for tilbakebetalingsanalyse.")


def render_cashflow_analysis(df: pd.DataFrame):
    """Render kontantstrøm-analyse med 4 subplots."""
    st.subheader("Kontantstrøm-analyse")
    
    if 'monthly_cashflows' not in df.columns or df['monthly_cashflows'].iloc[0] is None:
        st.warning("Kontantstrøm-data ikke tilgjengelig")
        return
    
    try:
        # Hent månedlige data
        cashflows_matrix = np.array([row for row in df['monthly_cashflows'].values])
        
        # Beregn statistikk
        mean_cf = cashflows_matrix.mean(axis=0)
        p25_cf = np.percentile(cashflows_matrix, 25, axis=0)
        p75_cf = np.percentile(cashflows_matrix, 75, axis=0)
        
        months = list(range(len(mean_cf)))
        
        # Kumulativ kontantstrøm
        cumulative_cf = np.cumsum(cashflows_matrix, axis=1)
        mean_cumulative = cumulative_cf.mean(axis=0)
        p25_cumulative = np.percentile(cumulative_cf, 25, axis=0)
        p75_cumulative = np.percentile(cumulative_cf, 75, axis=0)
        
        # Hent revenue og opex hvis tilgjengelig
        has_revenue = 'monthly_revenues' in df.columns and df['monthly_revenues'].iloc[0] is not None
        has_opex = 'monthly_opex' in df.columns and df['monthly_opex'].iloc[0] is not None
        
        if has_revenue and has_opex:
            revenue_matrix = np.array([row for row in df['monthly_revenues'].values])
            opex_matrix = np.array([row for row in df['monthly_opex'].values])
            mean_revenue = revenue_matrix.mean(axis=0)
            mean_opex = opex_matrix.mean(axis=0)
            ebitda_matrix = revenue_matrix + opex_matrix  # opex er negativ
            mean_ebitda = ebitda_matrix.mean(axis=0)
            p25_ebitda = np.percentile(ebitda_matrix, 25, axis=0)
            p75_ebitda = np.percentile(ebitda_matrix, 75, axis=0)
        else:
            has_revenue = False
            has_opex = False
        
        # Lag 4 subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=("Fri Kontantstrøm Over Tid", "EBITDA Over Tid",
                            "Inntekt vs OpEx", "Kumulativ Kontantstrøm"),
            vertical_spacing=0.12
        )
        
        # 1. Free Cash Flow
        fig.add_trace(go.Scatter(
            x=months, y=p75_cf, fill=None, mode='lines',
            line_color='lightgray', showlegend=False, name='P75'
        ), row=1, col=1)
        
        fig.add_trace(go.Scatter(
            x=months, y=p25_cf, fill='tonexty', mode='lines',
            line_color='lightgray', name='P25-P75', 
            fillcolor='rgba(128, 128, 128, 0.2)'
        ), row=1, col=1)
        
        fig.add_trace(go.Scatter(
            x=months, y=mean_cf, mode='lines',
            line=dict(color=COLORS['primary'], width=2), name='Gjennomsnitt FCF'
        ), row=1, col=1)
        
        fig.add_hline(y=0, line_dash="dash", line_color="red", row=1, col=1)
        
        # 2. EBITDA Over Time (hvis tilgjengelig)
        if has_revenue and has_opex:
            fig.add_trace(go.Scatter(
                x=months, y=p75_ebitda, fill=None, mode='lines',
                line_color='lightblue', showlegend=False
            ), row=1, col=2)
            
            fig.add_trace(go.Scatter(
                x=months, y=p25_ebitda, fill='tonexty', mode='lines',
                line_color='lightblue', name='P25-P75 EBITDA',
                fillcolor='rgba(173, 216, 230, 0.2)'
            ), row=1, col=2)
            
            fig.add_trace(go.Scatter(
                x=months, y=mean_ebitda, mode='lines',
                line=dict(color='blue', width=2), name='Gjennomsnitt EBITDA'
            ), row=1, col=2)
            
            fig.add_hline(y=0, line_dash="dash", line_color="red", row=1, col=2)
        else:
            fig.add_annotation(
                text="EBITDA-data ikke tilgjengelig",
                xref="x2", yref="y2", x=0.5, y=0.5,
                showarrow=False, row=1, col=2
            )
        
        # 3. Revenue vs OpEx
        if has_revenue and has_opex:
            fig.add_trace(go.Scatter(
                x=months, y=mean_revenue, mode='lines',
                line=dict(color='green', width=2), name='Inntekt'
            ), row=2, col=1)
            
            fig.add_trace(go.Scatter(
                x=months, y=mean_opex, mode='lines',
                line=dict(color='orange', width=2), name='OpEx'
            ), row=2, col=1)
            
            fig.add_hline(y=0, line_dash="dash", line_color="gray", row=2, col=1)
        else:
            fig.add_annotation(
                text="Inntekt/OpEx-data ikke tilgjengelig",
                xref="x3", yref="y3", x=0.5, y=0.5,
                showarrow=False, row=2, col=1
            )
        
        # 4. Cumulative Cash Flow
        fig.add_trace(go.Scatter(
            x=months, y=p75_cumulative, fill=None, mode='lines',
            line_color='lightgray', showlegend=False
        ), row=2, col=2)
        
        fig.add_trace(go.Scatter(
            x=months, y=p25_cumulative, fill='tonexty', mode='lines',
            line_color='lightgray', name='P25-P75 Kumulativ',
            fillcolor='rgba(128, 128, 128, 0.2)'
        ), row=2, col=2)
        
        fig.add_trace(go.Scatter(
            x=months, y=mean_cumulative, mode='lines',
            line=dict(color=COLORS['accent'], width=2), name='Kumulativ FCF'
        ), row=2, col=2)
        
        fig.add_hline(y=0, line_dash="dash", line_color="red", row=2, col=2)
        
        # Oppdater akser
        fig.update_xaxes(title_text="Måned", row=1, col=1)
        fig.update_xaxes(title_text="Måned", row=1, col=2)
        fig.update_xaxes(title_text="Måned", row=2, col=1)
        fig.update_xaxes(title_text="Måned", row=2, col=2)
        
        fig.update_yaxes(title_text="FCF (NOK)", row=1, col=1)
        fig.update_yaxes(title_text="EBITDA (NOK)", row=1, col=2)
        fig.update_yaxes(title_text="NOK", row=2, col=1)
        fig.update_yaxes(title_text="Kumulativ FCF (NOK)", row=2, col=2)
        
        fig.update_layout(
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5)
        )
        
        st.plotly_chart(fig, use_container_width=True)
    
    except Exception as e:
        st.error(f"Feil ved generering av kontantstrøm-plot: {str(e)}")
        st.write("Dette kan skyldes manglende eller ugyldige data i simuleringen.")


def render_economic_statement(df: pd.DataFrame):
    """Render økonomisk regnskapsoppstilling med inntekts- og kostnadsanalyse."""
    st.subheader("Økonomisk Regnskapsoppstilling")
    
    st.write("""
    Gjennomsnittlig årlig resultatregnskap basert på Monte Carlo-simuleringen.
    Alle tall er i NOK per år.
    """)
    
    try:
        # Hent månedlige data
        if 'monthly_revenues' not in df.columns or 'monthly_opex' not in df.columns:
            st.warning("Inntekts- og kostnadsdata ikke tilgjengelig")
            return
        
        revenue_matrix = np.array([row for row in df['monthly_revenues'].values])
        opex_matrix = np.array([row for row in df['monthly_opex'].values])
        
        # Beregn årlige tall (gjennomsnitt av 12 måneder * 12)
        annual_revenue_mean = revenue_matrix.mean() * 12
        annual_opex_mean = opex_matrix.mean() * 12
        annual_ebitda_mean = annual_revenue_mean + annual_opex_mean  # opex er negativ
        
        # Beregn standardavvik
        annual_revenue_std = revenue_matrix.std() * np.sqrt(12)
        annual_opex_std = opex_matrix.std() * np.sqrt(12)
        
        # Beregn detaljert kostnadsnedbrytning (gjennomsnitt fra dataframe)
        # Få hente EUR/NOK kurs
        exchange_rate = df.get('eur_nok_exchange_rate', pd.Series([11.5] * len(df))).mean()
        
        # Materialekostnader (upstream waste paper) - beregn fra leverandørvolumer
        # Dette er volumkjøp, ikke variable costs
        supplier_vol_cols = [col for col in df.columns if col.endswith('_volume') and 'upstream_volume' not in col]
        material_cost_mean = 0
        for vol_col in supplier_vol_cols:
            price_col = vol_col.replace('_volume', '_price')
            if price_col in df.columns:
                # Årlig kostnad = årlig volum × pris
                annual_cost = (df[vol_col] * df[price_col]).mean()
                material_cost_mean += annual_cost
        
        # Fixed costs
        energy_cost = df.get('energy_cost_annual', pd.Series([0] * len(df))).mean()
        service_cost = df.get('service_maintenance_cost_annual', pd.Series([0] * len(df))).mean()
        fuel_cost = df.get('fuel_cost_annual', pd.Series([0] * len(df))).mean()
        wire_cost = df.get('baling_wire_cost_annual', pd.Series([0] * len(df))).mean()
        insurance_cost = df.get('insurance_cost_annual', pd.Series([0] * len(df))).mean()
        admin_cost = df.get('administrative_cost_annual', pd.Series([0] * len(df))).mean()
        
        # Labor costs (beregn fra shifts)
        shift_1_workers = df.get('shift_1_workers', pd.Series([0] * len(df))).mean()
        shift_2_workers = df.get('shift_2_workers', pd.Series([0] * len(df))).mean()
        shift_3_workers = df.get('shift_3_workers', pd.Series([0] * len(df))).mean()
        annual_wage = df.get('annual_wage_per_worker', pd.Series([0] * len(df))).mean()
        social_cost_rate = df.get('social_cost_rate', pd.Series([0] * len(df))).mean()
        
        total_workers = shift_1_workers + shift_2_workers + shift_3_workers
        labor_cost = total_workers * annual_wage * (1 + social_cost_rate)
        
        # Beregn inntekter per fraksjon fra revenue matrix
        # Disse må beregnes fra faktiske monthly data siden det er det vi har
        # For nå, bruk total_revenue som proxy for å beregne breakdown
        
        # Prøv å få fraksjonsverdier fra df hvis tilgjengelig
        deink_price_eur = df.get('deink_price', pd.Series([0] * len(df))).mean()
        occ_price_eur = df.get('occ_price', pd.Series([0] * len(df))).mean()
        carton_price = df.get('beverage_carton_price', pd.Series([0] * len(df))).mean()
        mix_price_eur = df.get('mix_price', pd.Series([0] * len(df))).mean() if 'mix_price' in df.columns else 0
        
        # Konverter til NOK
        deink_price_nok = deink_price_eur * exchange_rate
        occ_price_nok = occ_price_eur * exchange_rate
        mix_price_nok = mix_price_eur * exchange_rate
        
        # Beregn volumestimat fra yields og upstream volume
        upstream_vol = df.get('upstream_volume', pd.Series([0] * len(df))).mean()
        deink_yield = df.get('deink_yield', pd.Series([0.7] * len(df))).mean()
        occ_yield = df.get('occ_yield', pd.Series([0.15] * len(df))).mean()
        carton_yield = df.get('beverage_carton_yield', pd.Series([0.03] * len(df))).mean()
        
        deink_volume = upstream_vol * deink_yield
        occ_volume = upstream_vol * occ_yield
        carton_volume = upstream_vol * carton_yield
        mix_volume = upstream_vol * (1 - deink_yield - occ_yield - carton_yield)
        
        # Beregn inntekter
        deink_revenue = deink_volume * deink_price_nok
        occ_revenue = occ_volume * occ_price_nok
        carton_revenue = carton_volume * carton_price
        mix_revenue = mix_volume * mix_price_nok if mix_price_nok > 0 else 0
        
        # === REGNSKAPSOPPSTILLING ===
        st.write("### 📊 Resultatregnskap (Gjennomsnitt per år)")
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            # Revenue section
            st.markdown("**INNTEKTER**")
            st.write(f"  Deink-salg: {deink_revenue:>20,.0f} NOK")
            st.write(f"  OCC-salg: {occ_revenue:>20,.0f} NOK")
            st.write(f"  Drikkekartong-salg: {carton_revenue:>20,.0f} NOK")
            if mix_revenue > 0:
                st.write(f"  Mix-salg: {mix_revenue:>20,.0f} NOK")
            st.markdown(f"**Sum Inntekter: {annual_revenue_mean:>20,.0f} NOK**")
            
            st.markdown("---")
            
            # Cost section
            st.markdown("**KOSTNADER**")
            st.write(f"  Materialekostnader: {material_cost_mean:>20,.0f} NOK")
            st.write(f"  Lønnskostnader: {labor_cost:>20,.0f} NOK")
            st.write(f"  Energikostnader: {energy_cost:>20,.0f} NOK")
            st.write(f"  Service og vedlikehold: {service_cost:>20,.0f} NOK")
            st.write(f"  Drivstoff: {fuel_cost:>20,.0f} NOK")
            st.write(f"  Balletråd: {wire_cost:>20,.0f} NOK")
            st.write(f"  Forsikring: {insurance_cost:>20,.0f} NOK")
            st.write(f"  Administrasjon: {admin_cost:>20,.0f} NOK")
            
            # Beregn sum fra listede poster
            total_costs = (material_cost_mean + labor_cost + energy_cost + service_cost + 
                          fuel_cost + wire_cost + insurance_cost + admin_cost)
            st.markdown(f"**Sum Kostnader: {total_costs:>20,.0f} NOK**")
            
            st.markdown("---")
            
            # Beregn EBITDA fra inntekter - kostnader
            ebitda_calculated = annual_revenue_mean - total_costs
            st.markdown(f"### **EBITDA: {ebitda_calculated:>20,.0f} NOK**")
            
            # Margin
            margin = (ebitda_calculated / annual_revenue_mean * 100) if annual_revenue_mean != 0 else 0
            st.write(f"**EBITDA-margin: {margin:.1f}%**")
        
        with col2:
            # Key metrics cards
            st.metric("Årlig Inntekt", f"{annual_revenue_mean:,.0f} NOK",
                     delta=f"± {annual_revenue_std:,.0f} NOK")
            st.metric("Årlige Kostnader", f"{total_costs:,.0f} NOK")
            st.metric("EBITDA-margin", f"{margin:.1f}%")
        
        st.divider()
        
        # === PLOTS ===
        st.write("### 📈 Økonomisk Analyse")
        
        # To enkle, separate plots
        col1, col2 = st.columns(2)
        
        with col1:
            # Inntektsfordeling
            revenue_labels = ['Deink', 'OCC', 'Drikkekartong']
            revenue_values = [deink_revenue, occ_revenue, carton_revenue]
            revenue_colors = [COLORS['primary'], COLORS['secondary'], COLORS['accent']]
            if mix_revenue > 0:
                revenue_labels.append('Mix')
                revenue_values.append(mix_revenue)
                revenue_colors.append(COLORS['success'])
            
            fig_revenue = go.Figure(data=[go.Pie(
                labels=revenue_labels,
                values=revenue_values,
                marker=dict(colors=revenue_colors),
                hole=0.3,
                hovertemplate="<b>%{label}</b><br>%{value:,.0f} NOK<br>%{percent}<extra></extra>"
            )])
            
            fig_revenue.update_layout(
                title="Inntektsfordeling",
                height=400,
                showlegend=True
            )
            
            st.plotly_chart(fig_revenue, use_container_width=True)
        
        with col2:
            # Kostnadsfordeling
            cost_labels = ['Materialer', 'Lønn', 'Energi', 'Service', 'Drivstoff', 
                          'Balletråd', 'Forsikring', 'Admin']
            cost_values = [material_cost_mean, labor_cost, energy_cost, service_cost,
                          fuel_cost, wire_cost, insurance_cost, admin_cost]
            cost_colors = px.colors.qualitative.Set3[:len(cost_labels)]
            
            fig_cost = go.Figure(data=[go.Pie(
                labels=cost_labels,
                values=cost_values,
                marker=dict(colors=cost_colors),
                hole=0.3,
                hovertemplate="<b>%{label}</b><br>%{value:,.0f} NOK<br>%{percent}<extra></extra>"
            )])
            
            fig_cost.update_layout(
                title="Kostnadsfordeling",
                height=400,
                showlegend=True
            )
            
            st.plotly_chart(fig_cost, use_container_width=True)
        
    except Exception as e:
        st.error(f"Feil ved generering av økonomisk analyse: {str(e)}")
        st.write("Dette kan skyldes manglende eller ugyldige data i simuleringen.")


def render_sensitivity_analysis(df: pd.DataFrame):
    """Render sensitivitetsanalyse."""
    st.subheader("Sensitivitetsanalyse")
    
    st.write("""
    **Hva viser denne analysen?**
    
    Sensitivitetsanalysen identifiserer hvilke input-variabler som har størst innvirkning på NPV.
    Jo høyere korrelasjon, desto viktigere er variabelen for lønnsomheten. Dette hjelper med å:
    
    - Fokusere på de viktigste faktorene
    - Identifisere hvor bedre data eller kontroll er mest verdifullt
    - Forstå hvilke risikoer som betyr mest
    
    **Tolkning:**
    - Høy korrelasjon (>0.5): Svært viktig driver av NPV
    - Middels korrelasjon (0.2-0.5): Moderat påvirkning
    - Lav korrelasjon (<0.2): Begrenset direkte påvirkning
    """)
    
    # Velg numeriske kolonner (unntatt NPV/IRR)
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    exclude_cols = ['npv', 'irr', 'detailed_npv', 'terminal_value', 'capex']
    input_cols = [col for col in numeric_cols if col not in exclude_cols and not col.startswith('monthly_')]
    
    if len(input_cols) < 5:
        st.warning("Ikke nok input-variabler for sensitivitetsanalyse")
        return
    
    # Beregn korrelasjoner
    correlations = []
    correlations_signed = []
    for col in input_cols:
        if df[col].std() > 0:  # Unngå konstante variabler
            corr = df[col].corr(df['npv'])
            if pd.notna(corr):
                correlations.append({
                    'variable': col,
                    'correlation': abs(corr),
                    'signed_correlation': corr
                })
                correlations_signed.append({
                    'variable': col,
                    'correlation': corr
                })
    
    if not correlations:
        st.warning("Kunne ikke beregne korrelasjoner")
        return
    
    # Sorter etter absolutt korrelasjon
    correlations = sorted(correlations, key=lambda x: x['correlation'], reverse=True)[:10]
    
    # Tornado diagram
    fig = go.Figure()
    
    variables = [c['variable'].replace('_', ' ').title() for c in correlations]
    corr_values = [c['correlation'] for c in correlations]
    signed_corr = [c['signed_correlation'] for c in correlations]
    
    # Farger basert på retning (positiv/negativ korrelasjon)
    colors = [COLORS['success'] if c > 0 else COLORS['danger'] for c in signed_corr]
    
    fig.add_trace(go.Bar(
        y=variables,
        x=corr_values,
        orientation='h',
        marker_color=colors,
        text=[f"{c:+.3f}" for c in signed_corr],
        textposition='outside',
        hovertemplate="<b>%{y}</b><br>Korrelasjon: %{text}<br>Absolutt: %{x:.3f}<extra></extra>"
    ))
    
    fig.update_layout(
        title="Topp 10 Drivere av NPV (absolutt korrelasjon)",
        xaxis_title="Absolutt Korrelasjon med NPV",
        yaxis_title="Variabel",
        height=500,
        xaxis=dict(range=[0, 1])
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Tabell med korrelasjoner
    st.write("**Detaljert Korrelasjonstabell**")
    
    corr_table = pd.DataFrame({
        'Variabel': [c['variable'].replace('_', ' ').title() for c in correlations],
        'Korrelasjon': [f"{c['signed_correlation']:+.3f}" for c in correlations],
        'Absolutt': [f"{c['correlation']:.3f}" for c in correlations],
        'Retning': ['Positiv (øker NPV)' if c['signed_correlation'] > 0 else 'Negativ (reduserer NPV)' 
                    for c in correlations]
    })
    
    st.dataframe(corr_table, hide_index=True, use_container_width=True)


def render_supplier_analysis(df: pd.DataFrame):
    """Render leverandøranalyse med pie chart og tabeller."""
    st.subheader("Leverandøranalyse")
    
    # Finn alle leverandør-kolonner (ikke bare 'bir')
    supplier_vol_cols = [col for col in df.columns if col.endswith('_volume') and col != 'upstream_volume']
    supplier_price_cols = [col for col in df.columns if col.endswith('_price') and not col.startswith('upstream')]
    
    if not supplier_vol_cols:
        st.warning("Ingen leverandørdata tilgjengelig")
        return
    
    # Lag subplot med pie chart og tabeller
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Volumfordeling per Leverandør", "Volumvariabilitet",
                        "Prisvariabilitet", "Total Volumfordeling"),
        specs=[[{"type": "domain"}, {"type": "xy"}],
               [{"type": "xy"}, {"type": "xy"}]]
    )
    
    # Data for plots
    supplier_names = []
    supplier_volumes = []
    supplier_vol_std = []
    supplier_prices = []
    supplier_price_std = []
    
    for col in supplier_vol_cols:
        name = col.replace('_volume', '').replace('_', ' ').title()
        supplier_names.append(name)
        supplier_volumes.append(df[col].mean())
        supplier_vol_std.append(df[col].std())
        
        # Finn tilhørende pris
        price_col = col.replace('_volume', '_price')
        if price_col in df.columns:
            supplier_prices.append(df[price_col].mean())
            supplier_price_std.append(df[price_col].std())
        else:
            supplier_prices.append(0)
            supplier_price_std.append(0)
    
    # 1. Pie chart - Volumfordeling
    fig.add_trace(go.Pie(
        labels=supplier_names,
        values=supplier_volumes,
        hole=0.3,
        hovertemplate="<b>%{label}</b><br>Volum: %{value:,.0f} tonn/år<br>Andel: %{percent}<extra></extra>"
    ), row=1, col=1)
    
    # 2. Box plot - Volumvariabilitet
    for i, col in enumerate(supplier_vol_cols):
        name = col.replace('_volume', '').replace('_', ' ').title()
        fig.add_trace(go.Box(
            y=df[col],
            name=name,
            marker_color=COLORS['primary'],
            boxmean='sd',
            hovertemplate=f"<b>{name}</b><br>Volum: %{{y:,.0f}} tonn/år<extra></extra>",
            showlegend=False
        ), row=1, col=2)
    fig.update_xaxes(ticktext=supplier_names, tickvals=list(range(len(supplier_names))), row=1, col=2)
    fig.update_yaxes(title_text="Volum (tonn/år)", row=1, col=2)
    
    # 3. Box plot - Prisvariabilitet
    for i, col in enumerate(supplier_vol_cols):
        name = col.replace('_volume', '').replace('_', ' ').title()
        price_col = col.replace('_volume', '_price')
        if price_col in df.columns:
            fig.add_trace(go.Box(
                y=df[price_col],
                name=name,
                marker_color=COLORS['accent'],
                boxmean='sd',
                hovertemplate=f"<b>{name}</b><br>Pris: %{{y:,.0f}} NOK/tonn<extra></extra>",
                showlegend=False
            ), row=2, col=1)
    fig.update_xaxes(ticktext=supplier_names, tickvals=list(range(len(supplier_names))), row=2, col=1)
    fig.update_yaxes(title_text="Pris (NOK/tonn)", row=2, col=1)
    
    # 4. Histogram - Total volumfordeling
    total_upstream = df.get('upstream_volume', pd.Series([sum(supplier_volumes)] * len(df)))
    fig.add_trace(go.Histogram(
        x=total_upstream,
        nbinsx=30,
        marker_color=COLORS['secondary'],
        hovertemplate="Total volum: %{x:,.0f} tonn<br>Frekvens: %{y}<extra></extra>"
    ), row=2, col=2)
    fig.update_xaxes(title_text="Total volum (tonn/år)", row=2, col=2)
    fig.update_yaxes(title_text="Frekvens", row=2, col=2)
    
    fig.update_layout(
        height=800,
        showlegend=False
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Tabeller under plottet
    st.write("**Detaljert Leverandøroversikt**")
    col1, col2 = st.columns(2)
    
    with col1:
        st.write("**Volum**")
        vol_df = pd.DataFrame({
            'Leverandør': supplier_names,
            'Gjennomsnitt (tonn/år)': [f"{v:,.0f}" for v in supplier_volumes],
            'Std.avvik': [f"{s:,.0f}" for s in supplier_vol_std],
            'Andel': [f"{v/sum(supplier_volumes)*100:.1f}%" for v in supplier_volumes]
        })
        st.dataframe(vol_df, hide_index=True, use_container_width=True)
    
    with col2:
        st.write("**Priser**")
        price_df = pd.DataFrame({
            'Leverandør': supplier_names,
            'Gjennomsnitt (NOK/tonn)': [f"{p:,.0f}" for p in supplier_prices],
            'Std.avvik': [f"{s:,.0f}" for s in supplier_price_std]
        })
        st.dataframe(price_df, hide_index=True, use_container_width=True)


def render_operational_metrics(df: pd.DataFrame):
    """Render produksjonsmetrikker: volum og yields."""
    st.subheader("Produksjonsanalyse")
    
    st.write("""
    Analyse av produksjonsvolumer og prosessutbytter på tvers av alle Monte Carlo-iterasjoner.
    """)
    
    # Sjekk hvilke data som er tilgjengelig
    has_yields = all(col in df.columns for col in ['deink_yield', 'occ_yield', 'beverage_carton_yield'])
    has_volumes = 'upstream_volume' in df.columns
    
    if not (has_yields and has_volumes):
        st.warning("Produksjonsdata ikke tilgjengelig")
        return
    
    # === NØKKELTALL ===
    st.write("### 📊 Nøkkeltall")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        total_input = df['upstream_volume'].mean()
        st.metric("Gjennomsnittlig Innmating", f"{total_input:,.0f} tonn/år",
                 delta=f"± {df['upstream_volume'].std():,.0f} tonn")
    
    with col2:
        deink_yield_avg = df['deink_yield'].mean()
        st.metric("Deink Utbytte", f"{deink_yield_avg * 100:.1f}%",
                 delta=f"± {df['deink_yield'].std() * 100:.1f}%")
    
    with col3:
        occ_yield_avg = df['occ_yield'].mean()
        st.metric("OCC Utbytte", f"{occ_yield_avg * 100:.1f}%",
                 delta=f"± {df['occ_yield'].std() * 100:.1f}%")
    
    with col4:
        bc_yield_avg = df['beverage_carton_yield'].mean()
        st.metric("Drikkekartong Utbytte", f"{bc_yield_avg * 100:.1f}%",
                 delta=f"± {df['beverage_carton_yield'].std() * 100:.1f}%")
    
    st.divider()
    
    # === PRODUKSJONSVOLUM ===
    st.write("### 📦 Produksjonsvolum per Fraksjon")
    
    # Beregn volum per fraksjon for alle iterasjoner
    deink_vol = df['upstream_volume'] * df['deink_yield']
    occ_vol = df['upstream_volume'] * df['occ_yield']
    bc_vol = df['upstream_volume'] * df['beverage_carton_yield']
    
    # Beregn mix som residual
    mix_yield = 1 - (df['deink_yield'] + df['occ_yield'] + df['beverage_carton_yield'])
    mix_vol = df['upstream_volume'] * mix_yield
    
    # Lag 2×2 subplot grid
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=(
            "Produksjonsvolum per Fraksjon (Box Plot)",
            "Prosessutbytter (Box Plot)",
            "Total Innmating (Histogram)",
            "Volumfordeling (Gjennomsnitt)"
        ),
        specs=[[{"type": "xy"}, {"type": "xy"}],
               [{"type": "xy"}, {"type": "domain"}]]
    )
    
    # Plot 1: Volumfordeling box plot
    fractions = ['Deink', 'OCC', 'Drikkekartong', 'Mix']
    volumes = [deink_vol, occ_vol, bc_vol, mix_vol]
    colors = [COLORS['primary'], COLORS['secondary'], COLORS['accent'], '#7F8284']
    
    for i, (fraction, vol, color) in enumerate(zip(fractions, volumes, colors)):
        fig.add_trace(go.Box(
            y=vol,
            name=fraction,
            marker_color=color,
            boxmean='sd',
            hovertemplate=f"<b>{fraction}</b><br>Volum: %{{y:,.0f}} tonn/år<extra></extra>",
            showlegend=False
        ), row=1, col=1)
    
    fig.update_yaxes(title_text="Volum (tonn/år)", row=1, col=1)
    
    # Plot 2: Prosessutbytter box plot
    yields = [df['deink_yield'] * 100, df['occ_yield'] * 100, df['beverage_carton_yield'] * 100, mix_yield * 100]
    
    for i, (fraction, yld, color) in enumerate(zip(fractions, yields, colors)):
        fig.add_trace(go.Box(
            y=yld,
            name=fraction,
            marker_color=color,
            boxmean='sd',
            hovertemplate=f"<b>{fraction}</b><br>Utbytte: %{{y:.1f}}%<extra></extra>",
            showlegend=False
        ), row=1, col=2)
    
    fig.update_yaxes(title_text="Utbytte (%)", row=1, col=2)
    
    # Plot 3: Total innmating histogram
    fig.add_trace(go.Histogram(
        x=df['upstream_volume'],
        nbinsx=30,
        marker_color=COLORS['primary'],
        opacity=0.7,
        showlegend=False,
        hovertemplate="Innmating: %{x:,.0f} tonn/år<br>Frekvens: %{y}<extra></extra>"
    ), row=2, col=1)
    
    fig.add_vline(
        x=df['upstream_volume'].mean(),
        line_dash="dash",
        line_color=COLORS['success'],
        annotation_text=f"μ={df['upstream_volume'].mean():,.0f} tonn",
        row=2, col=1
    )
    
    fig.update_xaxes(title_text="Total Innmating (tonn/år)", row=2, col=1)
    fig.update_yaxes(title_text="Frekvens", row=2, col=1)
    
    # Plot 4: Volumfordeling pie chart (gjennomsnitt)
    volumes_avg = [vol.mean() for vol in volumes]
    
    fig.add_trace(go.Pie(
        labels=fractions,
        values=volumes_avg,
        marker=dict(colors=colors),
        hole=0.3,
        hovertemplate="<b>%{label}</b><br>%{value:,.0f} tonn/år<br>%{percent}<extra></extra>"
    ), row=2, col=2)
    
    fig.update_layout(
        height=800,
        showlegend=False
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # === DETALJERT STATISTIKK ===
    st.write("### 📋 Detaljert Statistikk")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.write("**Produksjonsvolum (tonn/år)**")
        vol_stats = pd.DataFrame({
            "Fraksjon": fractions,
            "Gjennomsnitt": [f"{vol.mean():,.0f}" for vol in volumes],
            "Median": [f"{vol.median():,.0f}" for vol in volumes],
            "Std.avvik": [f"{vol.std():,.0f}" for vol in volumes],
            "Min": [f"{vol.min():,.0f}" for vol in volumes],
            "Max": [f"{vol.max():,.0f}" for vol in volumes]
        })
        st.dataframe(vol_stats, hide_index=True, use_container_width=True)
    
    with col2:
        st.write("**Prosessutbytter (%)**")
        yield_stats = pd.DataFrame({
            "Fraksjon": fractions,
            "Gjennomsnitt": [f"{yld.mean():.2f}%" for yld in yields],
            "Median": [f"{yld.median():.2f}%" for yld in yields],
            "Std.avvik": [f"{yld.std():.2f}%" for yld in yields],
            "Min": [f"{yld.min():.2f}%" for yld in yields],
            "Max": [f"{yld.max():.2f}%" for yld in yields]
        })
        st.dataframe(yield_stats, hide_index=True, use_container_width=True)


def render_capacity_analysis(df: pd.DataFrame):
    """Render kapasitetsutnyttelse-analyse."""
    st.subheader("Kapasitetsutnyttelse")
    
    # Sjekk tilgjengelige data
    required_cols = ['upstream_volume', 'sorting_capacity_tonnes_per_hour', 
                     'working_days_per_year', 'unforeseen_downtime_percentage']
    
    if not all(col in df.columns for col in required_cols):
        st.warning("Kapasitetsdata ikke fullstendig tilgjengelig")
        return
    
    # Beregn kapasitetsutnyttelse
    # Antall aktive skift
    num_shifts = 0
    for shift in ['shift_1_workers', 'shift_2_workers', 'shift_3_workers']:
        if shift in df.columns:
            num_shifts += (df[shift].mean() > 0)
    
    if num_shifts == 0:
        num_shifts = 1  # Default
    
    SHIFT_HOURS = 8.0
    hours_per_day = SHIFT_HOURS * num_shifts
    
    # Effektiv årlig kapasitet
    annual_capacity = (
        df['sorting_capacity_tonnes_per_hour'] * 
        hours_per_day * 
        df['working_days_per_year'] * 
        (1 - df['unforeseen_downtime_percentage'])
    )
    
    # Kapasitetsutnyttelse
    capacity_utilization = df['upstream_volume'] / annual_capacity
    capacity_binds = capacity_utilization >= 1.0
    
    # Månedlig kapasitet
    monthly_capacity = annual_capacity / 12
    monthly_volume = df['upstream_volume'] / 12
    
    # Lag 4 subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Kapasitetsutnyttelse Fordeling", "Volum vs Kapasitet",
                        "Nedetid Påvirkning", "Binding Sannsynlighet"),
        specs=[[{"type": "xy"}, {"type": "xy"}],
               [{"type": "xy"}, {"type": "xy"}]]
    )
    
    # 1. Kapasitetsutnyttelse histogram
    fig.add_trace(
        go.Histogram(
            x=capacity_utilization * 100,
            nbinsx=40,
            marker_color=COLORS['primary'],
            opacity=0.7,
            hovertemplate="Utnyttelse: %{x:.1f}%<br>Frekvens: %{y}<extra></extra>"
        ),
        row=1, col=1
    )
    
    # Legg til 100% linje
    fig.add_vline(x=100, line_dash="dash", line_color="red",
                  annotation_text="100% Kapasitet", row=1, col=1)
    fig.add_vline(x=capacity_utilization.mean() * 100, line_dash="dot",
                  line_color=COLORS['secondary'],
                  annotation_text=f"μ={capacity_utilization.mean()*100:.1f}%",
                  row=1, col=1)
    
    fig.update_xaxes(title_text="Kapasitetsutnyttelse (%)", row=1, col=1)
    fig.update_yaxes(title_text="Frekvens", row=1, col=1)
    
    # 2. Volum vs Kapasitet scatter
    colors_scatter = [COLORS['danger'] if bind else COLORS['primary'] 
                      for bind in capacity_binds]
    
    fig.add_trace(
        go.Scatter(
            x=monthly_volume,
            y=monthly_capacity,
            mode='markers',
            marker=dict(
                color=colors_scatter,
                size=5,
                opacity=0.5
            ),
            hovertemplate="Volum: %{x:,.0f} t/mnd<br>Kapasitet: %{y:,.0f} t/mnd<extra></extra>",
            showlegend=False
        ),
        row=1, col=2
    )
    
    # Diagonal linje (volum = kapasitet)
    max_val = max(monthly_volume.max(), monthly_capacity.max())
    fig.add_trace(
        go.Scatter(
            x=[0, max_val],
            y=[0, max_val],
            mode='lines',
            line=dict(color='black', dash='dash'),
            showlegend=False,
            hoverinfo='skip'
        ),
        row=1, col=2
    )
    
    fig.update_xaxes(title_text="Innkommende Volum (t/mnd)", row=1, col=2)
    fig.update_yaxes(title_text="Sorteringskapasitet (t/mnd)", row=1, col=2)
    
    # 3. Nedetid påvirkning
    fig.add_trace(
        go.Scatter(
            x=df['unforeseen_downtime_percentage'] * 100,
            y=capacity_utilization * 100,
            mode='markers',
            marker=dict(color=COLORS['accent'], size=5, opacity=0.5),
            hovertemplate="Nedetid: %{x:.1f}%<br>Utnyttelse: %{y:.1f}%<extra></extra>",
            showlegend=False
        ),
        row=2, col=1
    )
    
    fig.update_xaxes(title_text="Uforutsett Nedetid (%)", row=2, col=1)
    fig.update_yaxes(title_text="Kapasitetsutnyttelse (%)", row=2, col=1)
    
    # 4. Binding sannsynlighet per volum-bin
    try:
        # Lag bins
        n_bins = 10
        volume_bins = pd.cut(df['upstream_volume'], bins=n_bins)
        binding_by_bin = df.groupby(volume_bins, observed=False).apply(
            lambda x: capacity_binds[x.index].mean() * 100
        )
        
        # Hent midtpunkter
        bin_midpoints = [interval.mid for interval in binding_by_bin.index 
                        if pd.notna(interval.mid)]
        binding_probs = [prob for interval, prob in zip(binding_by_bin.index, binding_by_bin.values)
                        if pd.notna(interval.mid)]
        
        fig.add_trace(
            go.Scatter(
                x=bin_midpoints,
                y=binding_probs,
                mode='lines+markers',
                line=dict(color=COLORS['danger'], width=3),
                marker=dict(size=8),
                hovertemplate="Volum: %{x:,.0f} t/år<br>Binding: %{y:.1f}%<extra></extra>",
                showlegend=False
            ),
            row=2, col=2
        )
        
        fig.update_xaxes(title_text="Innkommende Volum (t/år)", row=2, col=2)
        fig.update_yaxes(title_text="Binding Sannsynlighet (%)", row=2, col=2)
    except Exception as e:
        fig.add_annotation(
            x=0.5, y=0.5,
            xref="x4 domain", yref="y4 domain",
            text=f"Kunne ikke beregne binding<br>(for lite variasjon)",
            showarrow=False,
            row=2, col=2
        )
    
    fig.update_layout(
        height=800,
        showlegend=False
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Statistikk
    st.write("**Kapasitetsmetrikker**")
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("Gj.snitt Utnyttelse", f"{capacity_utilization.mean()*100:.1f}%")
        st.metric("Binding Sannsynlighet", f"{capacity_binds.mean()*100:.1f}%")
    
    with col2:
        st.metric("Gj.snitt Nedetid", f"{df['unforeseen_downtime_percentage'].mean()*100:.1f}%")
        st.metric("Gj.snitt Årlig Kapasitet", f"{annual_capacity.mean():,.0f} t/år")
    
    with col3:
        st.metric("Min Utnyttelse", f"{capacity_utilization.min()*100:.1f}%")
        st.metric("Max Utnyttelse", f"{capacity_utilization.max()*100:.1f}%")


def render_storage_analysis(df: pd.DataFrame):
    """Render lagerstatus-analyse."""
    st.subheader("Lagerstatus")
    
    st.write("""
    **Lagerlogikk:** Sammenligner dagens observerte pris mot historisk gjennomsnitt for neste måned.
    
    **Beslutning:**
    - Dagens pris < Historisk gjennomsnitt neste måned → **LAGRE**
    - Dagens pris ≥ Historisk gjennomsnitt neste måned → **SELGE**
    - Siste periode → **TVANGSSELG** (tøm lager)
    """)
    
    # Sjekk om lagerdata finnes
    has_storage = 'storage_decisions' in df.columns and df['storage_decisions'].iloc[0] is not None
    
    if not has_storage:
        st.info("💡 Lagring er ikke aktivert for dette scenarioet (kapasitet = 0)")
        st.write("For å aktivere lagring, sett `storage_capacity_tonnes` > 0 i konfigurasjonen.")
        return
    
    try:
        # Ekstraher storage data fra results
        storage_data = []
        for idx, row in df.iterrows():
            storage_decisions = row['storage_decisions']
            for period_idx, stats in enumerate(storage_decisions):
                storage_data.append({
                    'iteration': idx,
                    'period': period_idx + 1,
                    'month': (period_idx % 12) + 1,
                    **stats
                })
        
        storage_df = pd.DataFrame(storage_data)
        
        # Beregn inventory fra storage beslutninger
        inventory_by_iter = {}
        for iteration in range(len(df)):
            inventory = 0.0
            inventory_list = []
            for period in range(len(df['storage_decisions'].iloc[iteration])):
                stats = df['storage_decisions'].iloc[iteration][period]
                if stats['storage_decision'] in ['store']:
                    inventory += stats['deink_stored_tonnes']
                elif stats['storage_decision'] in ['sell', 'force_sell_final']:
                    inventory = 0.0
                inventory_list.append(inventory)
            inventory_by_iter[iteration] = inventory_list
        
        capacity = df['storage_capacity_tonnes'].iloc[0]
        storage_cost = df['storage_cost_per_tonne_per_month'].iloc[0]
        
        st.write(f"✅ **Lagerdata:** {len(df)} iterasjoner, {len(df['storage_decisions'].iloc[0])} perioder")
        st.write(f"📦 **Kapasitet:** {capacity:.0f} tonn | **Kostnad:** {storage_cost:.2f} NOK/tonn/måned")
        
        # DIAGNOSTIC: Show storage economics
        st.write("### 💰 Lagerøkonomi")
        
        # Beregn per-iterasjon gjennomsnitt
        n_iters = len(df)
        n_periods = len(df['storage_decisions'].iloc[0])
        
        # Total storage costs (sum over all iterations and periods)
        total_storage_costs = storage_df['storage_cost_incurred'].sum()
        avg_cost_per_iter = total_storage_costs / n_iters
        avg_cost_per_period = storage_df['storage_cost_incurred'].mean()
        
        # Vis nøkkeltall (per iterasjon)
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric(
                "Gj.snitt Lagerkostnad per Iterasjon", 
                f"{avg_cost_per_iter:,.0f} NOK",
                delta="Over hele simuleringsperioden"
            )
        with col2:
            st.metric(
                "Gj.snitt Kostnad per Måned", 
                f"{avg_cost_per_period:,.0f} NOK",
                delta=f"Totalt {n_periods} måneder"
            )
        with col3:
            pct_with_storage = (storage_df['deink_stored_tonnes'] > 0).sum() / len(storage_df) * 100
            st.metric(
                "Måneder med Lagring", 
                f"{pct_with_storage:.1f}%",
                delta=f"{(storage_df['deink_stored_tonnes'] > 0).sum():,} av {len(storage_df):,}"
            )
        
        st.caption("💡 **Netto effekt på lønnsomhet:** Sammenlign NPV med/uten lager i 'Finansielle Metrikker'-fanen.")
        
        # PLOT: Akkumulerte kostnader og lagerbeholdning over tid
        st.write("**Lagerøkonomi Over Tid:**")
        
        # Per iterasjon: akkumuler storage_cost_incurred
        cumulative_costs_per_iter = {}
        
        for iter_idx in range(n_iters):
            costs = [df['storage_decisions'].iloc[iter_idx][p]['storage_cost_incurred'] for p in range(n_periods)]
            cumulative_costs_per_iter[iter_idx] = np.cumsum(costs)
        
        # Gjennomsnitt og percentiler
        months_range = list(range(n_periods))
        
        # Kostnader
        cost_mean = [np.mean([cumulative_costs_per_iter[i][p] for i in range(n_iters)]) for p in months_range]
        cost_p10 = [np.percentile([cumulative_costs_per_iter[i][p] for i in range(n_iters)], 10) for p in months_range]
        cost_p90 = [np.percentile([cumulative_costs_per_iter[i][p] for i in range(n_iters)], 90) for p in months_range]
        
        # Lagerbeholdning
        stock_mean = [np.mean([inventory_by_iter[i][p] for i in range(n_iters)]) for p in months_range]
        
        # Lag 2-panel figure
        fig = make_subplots(
            rows=1, cols=2,
            subplot_titles=("Akkumulerte Lagerkostnader", "Gjennomsnittlig Lagerbeholdning"),
            specs=[[{"type": "xy"}, {"type": "xy"}]]
        )
        
        # Plot 1: Akkumulerte kostnader med konfidensbånd
        fig.add_trace(go.Scatter(
            x=months_range, y=cost_p90, mode='lines',
            line=dict(width=0), showlegend=False, hoverinfo='skip'
        ), row=1, col=1)
        
        fig.add_trace(go.Scatter(
            x=months_range, y=cost_p10, mode='lines',
            fill='tonexty', fillcolor='rgba(220, 53, 69, 0.2)',
            line=dict(width=0), showlegend=False
        ), row=1, col=1)
        
        fig.add_trace(go.Scatter(
            x=months_range, y=cost_mean, mode='lines',
            line=dict(color=COLORS['danger'], width=2),
            name='Gjennomsnitt', 
            hovertemplate='<b>Måned %{x}</b><br>Akkumulert kostnad: %{y:,.0f} NOK<extra></extra>'
        ), row=1, col=1)
        
        # Plot 2: Lagerbeholdning
        fig.add_trace(go.Scatter(
            x=months_range, y=stock_mean, mode='lines',
            line=dict(color=COLORS['accent'], width=2),
            fill='tozeroy', fillcolor='rgba(233, 153, 62, 0.2)',
            name='Lagerbeholdning', 
            hovertemplate='<b>Måned %{x}</b><br>Lagerbeholdning: %{y:.1f} tonn<extra></extra>'
        ), row=1, col=2)
        
        fig.add_hline(y=capacity, line_dash="dash", line_color='red',
                     annotation_text=f"Kapasitet: {capacity:.0f} tonn",
                     row=1, col=2)
        
        fig.update_xaxes(title_text="Måned", row=1, col=1)
        fig.update_xaxes(title_text="Måned", row=1, col=2)
        fig.update_yaxes(title_text="Akkumulert Kostnad (NOK)", row=1, col=1)
        fig.update_yaxes(title_text="Lagerbeholdning (tonn)", row=1, col=2)
        
        fig.update_layout(height=400, showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
        
        st.warning("""
        ⚠️ **Viktig om lagerøkonomi:**
        
        Plottet over viser **kun lagringskostnader** (direkte kostnader for å holde lager).
        
        **Den faktiske lønnsomheten av lagring** inkluderer også:
        - ✅ Prisgevinst fra å selge på gunstige tidspunkter
        - ❌ Revenue-timing effekt (utsatt inntekt = lavere nåverdi)
        - ❌ OpEx som fortsetter mens vi lagrer
        - ❌ Diskonteringseffekt på fremtidig cashflow
        
        **For å vurdere total lagereffekt:** Sammenlign NPV med vs. uten lager i 'Finansielle Metrikker'-fanen.
        """)
        
        st.divider()
        
        # BESLUTNINGSSTATISTIKK (kompakt)
        st.write("**Beslutningsfordeling:**")
        total_decisions = len(storage_df)
        store_count = (storage_df['storage_decision'] == 'store').sum()
        sell_count = (storage_df['storage_decision'] == 'sell').sum()
        force_sell_count = (storage_df['storage_decision'] == 'force_sell_final').sum()
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("LAGRE", f"{store_count:,}", delta=f"{store_count/total_decisions*100:.1f}%")
        with col2:
            st.metric("SELGE", f"{sell_count:,}", delta=f"{sell_count/total_decisions*100:.1f}%")
        with col3:
            st.metric("TVANGSSELG", f"{force_sell_count:,}", delta=f"{force_sell_count/total_decisions*100:.1f}%")
        
        # PRISANALYSE PER BESLUTNINGSTYPE
        if 'price_differential' in storage_df.columns and 'current_deink_price' in storage_df.columns:
            st.write(f"\n**Prisanalyse per beslutningstype:**")
            
            decision_price_analysis = storage_df.groupby('storage_decision').agg({
                'current_deink_price': 'mean',
                'mean_future_deink_price': 'mean',
                'price_differential': 'mean'
            }).round(0)
            
            st.dataframe(
                decision_price_analysis.rename(columns={
                    'current_deink_price': 'Gj.snitt Nåværende Pris (NOK/tonn)',
                    'mean_future_deink_price': 'Gj.snitt Forventet Neste Måned (NOK/tonn)',
                    'price_differential': 'Gj.snitt Differanse (NOK/tonn)'
                }),
                use_container_width=True
            )
            
            st.caption("⚠️ Viktig: Sjekk at LAGRE-beslutninger har positiv differanse, og SELGE har negativ/lav differanse")
        
        st.divider()
        
        # Lag 3 subplots (fjernet duplikat lagerbeholdning)
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=("Lagerbeslutninger per Måned", "Kapasitetsutnyttelse Over Tid",
                            "Prisforskjeller per Måned", ""),
            specs=[[{"type": "xy"}, {"type": "xy"}],
                   [{"type": "xy"}, None]]
        )
        
        periods = list(range(len(inventory_by_iter[0])))
        
        # 1. Lagerbeslutninger per måned (stacked bar)
        decision_counts = storage_df.groupby(['month', 'storage_decision']).size().unstack(fill_value=0)
        decision_pct = decision_counts.div(decision_counts.sum(axis=1), axis=0) * 100
        
        months = ['Jan', 'Feb', 'Mar', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Des']
        
        for decision in ['store', 'sell', 'force_sell_final']:
            if decision in decision_pct.columns:
                fig.add_trace(go.Bar(
                    x=list(range(1, 13)),
                    y=decision_pct[decision] if decision in decision_pct.columns else [0]*12,
                    name=decision.replace('_', ' ').title(),
                    showlegend=False,
                    hovertemplate=f"{decision.title()}<br>Måned: %{{x}}<br>Andel: %{{y:.1f}}%<extra></extra>"
                ), row=1, col=1)
        
        fig.update_xaxes(ticktext=months, tickvals=list(range(1, 13)), row=1, col=1)
        fig.update_yaxes(title_text="Andel (%)", row=1, col=1)
        fig.update_layout(barmode='stack')
        
        # 2. Kapasitetsutnyttelse over tid
        if capacity > 0:
            utilization_mean = [(np.mean([inventory_by_iter[i][p] for i in inventory_by_iter.keys()]) / capacity * 100) for p in periods]
            utilization_max = [max([inventory_by_iter[i][p] for i in inventory_by_iter.keys()]) / capacity * 100 for p in periods]
            
            fig.add_trace(go.Scatter(
                x=periods, y=utilization_mean, mode='lines',
                line=dict(color=COLORS['primary'], width=3), name='Gj.snitt',
                showlegend=False, hovertemplate="Måned: %{x}<br>Utnyttelse: %{y:.1f}%<extra></extra>"
            ), row=1, col=2)
            
            fig.add_trace(go.Scatter(
                x=periods, y=utilization_max, mode='lines',
                line=dict(color=COLORS['danger'], width=2, dash='dot'), name='Maks',
                showlegend=False, hovertemplate="Måned: %{x}<br>Maks: %{y:.1f}%<extra></extra>"
            ), row=1, col=2)
            
            fig.add_hline(y=100, line_dash="dash", line_color='gray',
                         annotation_text="Full kapasitet", row=1, col=2)
        
        fig.update_xaxes(title_text="Måned", row=1, col=2)
        fig.update_yaxes(title_text="Utnyttelse (%)", row=1, col=2)
        
        # 3. Prisforskjeller per måned (current vs expected next month)
        # Gruppér etter måned og beregn gjennomsnitt
        monthly_prices = storage_df.groupby('month').agg({
            'current_deink_price': 'mean',
            'mean_future_deink_price': 'mean',
            'price_differential': 'mean'
        }).reset_index()
        
        months_abbr = ['Jan', 'Feb', 'Mar', 'Apr', 'Mai', 'Jun', 
                      'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Des']
        
        # Current price
        fig.add_trace(go.Scatter(
            x=list(range(1, 13)),
            y=monthly_prices['current_deink_price'],
            mode='lines+markers',
            name='Nåværende pris',
            line=dict(color=COLORS['primary'], width=3),
            marker=dict(size=8),
            hovertemplate="Måned: %{x}<br>Nåværende: %{y:,.0f} NOK/tonn<extra></extra>",
            showlegend=False
        ), row=2, col=1)
        
        # Expected next month price
        fig.add_trace(go.Scatter(
            x=list(range(1, 13)),
            y=monthly_prices['mean_future_deink_price'],
            mode='lines+markers',
            name='Forventet neste måned',
            line=dict(color=COLORS['accent'], width=3, dash='dash'),
            marker=dict(size=8),
            hovertemplate="Måned: %{x}<br>Forventet neste: %{y:,.0f} NOK/tonn<extra></extra>",
            showlegend=False
        ), row=2, col=1)
        
        fig.update_xaxes(
            ticktext=months_abbr,
            tickvals=list(range(1, 13)),
            title_text="Måned",
            row=2, col=1
        )
        fig.update_yaxes(title_text="Pris (NOK/tonn)", row=2, col=1)
        
        fig.update_layout(
            height=800,
            showlegend=False
        )
        
        st.plotly_chart(fig, use_container_width=True)
        
        # Show underlying seasonal pattern (mode values from YAML)
        st.write("### 📊 Historisk Sesonmønster")
        st.write("""
        Historiske gjennomsnittspriser per måned (brukes som referanse for lagringsbeslutninger).
        """)
        
        # Extract seasonal pattern directly from scenario if available
        scenario = st.session_state.get('loaded_scenario')
        if scenario and 'deink_price' in scenario.variables:
            deink_var = scenario.variables['deink_price']
            if deink_var.composite and 'season_index' in deink_var.components:
                season_var = deink_var.components['season_index']
                if season_var.schedule:
                    # Extract modes
                    seasonal_modes = [season_var.schedule[m]['mode'] for m in range(12)]
                    
                    # Convert to NOK prices using typical yearly cycle and EUR/NOK
                    # Get yearly cycle expected value (exp(mu) for lognormal)
                    cycle_var = deink_var.components['cycle']
                    if cycle_var.distribution == 'lognormal' and 'mu' in cycle_var.params:
                        typical_yearly_eur = np.exp(cycle_var.params['mu'])  # EUR/tonne
                    else:
                        typical_yearly_eur = 100  # Fallback
                    
                    # Get typical EUR/NOK rate (loc for student's t)
                    typical_eur_nok = 11.5  # Default
                    if 'eur_nok_exchange_rate' in scenario.variables:
                        eur_nok_var = scenario.variables['eur_nok_exchange_rate']
                        if 'loc' in eur_nok_var.params:
                            typical_eur_nok = eur_nok_var.params['loc']
                    
                    # Calculate typical NOK prices per month
                    seasonal_nok = [typical_yearly_eur * mode * typical_eur_nok for mode in seasonal_modes]
                    mean_nok = np.mean(seasonal_nok)
                    
                    fig_seasonal = go.Figure()
                    fig_seasonal.add_trace(go.Bar(
                        x=months_abbr,
                        y=seasonal_nok,
                        marker_color=[COLORS['danger'] if p < mean_nok else COLORS['success'] for p in seasonal_nok],
                        text=[f"{p:,.0f}" for p in seasonal_nok],
                        textposition='outside',
                        hovertemplate="<b>%{x}</b><br>Typisk pris: %{y:,.0f} NOK/tonn<extra></extra>"
                    ))
                    
                    fig_seasonal.add_hline(y=mean_nok, line_dash="dash", line_color='gray',
                                          annotation_text=f"Årsmiddel: {mean_nok:,.0f} NOK")
                    
                    fig_seasonal.update_layout(
                        title="Typisk Sesonmønster i NOK (historisk gjennomsnitt)",
                        xaxis_title="Måned",
                        yaxis_title="Forventet Pris (NOK/tonn)",
                        height=400,
                        showlegend=False
                    )
                    
                    st.plotly_chart(fig_seasonal, use_container_width=True)
                    
                    # Calculate statistics for use in warning message
                    seasonal_range_pct = (max(seasonal_modes) - min(seasonal_modes)) / min(seasonal_modes) * 100
                    yearly_cv = 0.0
                    if deink_var.components and 'cycle' in deink_var.components:
                        cycle_var = deink_var.components['cycle']
                        if cycle_var.distribution == 'lognormal' and 'sigma' in cycle_var.params:
                            yearly_cv = cycle_var.params['sigma'] * 100
                    
                    # Show statistics
                    min_price = min(seasonal_nok)
                    max_price = max(seasonal_nok)
                    min_month = months_abbr[seasonal_nok.index(min_price)]
                    max_month = months_abbr[seasonal_nok.index(max_price)]
                    
                    col1, col2, col3, col4 = st.columns(4)
                    with col1:
                        st.metric("Min (laveste)", f"{min_price:,.0f} NOK", 
                                 delta=min_month)
                    with col2:
                        st.metric("Max (høyeste)", f"{max_price:,.0f} NOK",
                                 delta=max_month)
                    with col3:
                        st.metric("Sesongvariasjon (range)", f"{seasonal_range_pct:.1f}%")
                    
                    with col4:
                        if yearly_cv > 0:
                            st.metric("Årlig volatilitet (sigma)", f"{yearly_cv:.1f}%")
                    
                    st.info(f"""
                    **Sesongvariasjon:** {seasonal_range_pct:.1f}% (range fra laveste til høyeste måned)  
                    **Årlig volatilitet:** {yearly_cv:.1f}% (sigma fra lognormal fordeling)
                    
                    Lagerlogikken sammenligner dagens pris mot historisk gjennomsnitt for neste måned.
                    """)
        else:
            st.info("Ingen sesonmønster tilgjengelig (krever composite deink_price variabel)")
        
        st.info("""
        **💡 Vurdering:** For å se om lagring er lønnsomt, sammenlign NPV med/uten lager i "Finansielle Metrikker"-fanen.
        """)
        
    except Exception as e:
        st.error(f"Feil ved generering av lageranalyse: {str(e)}")
        st.write("Dette kan skyldes manglende eller ugyldig lagerdata i simuleringen.")


def render_input_variables(df: pd.DataFrame, scenario: dict = None):
    """Render input-variabler analyse (priser, temporal, distributions)."""
    st.subheader("Input-variabler")
    
    st.write("""
    Denne fanen viser fordelingene til de viktigste input-variablene i simuleringen.
    Dette hjelper å forstå usikkerheten i inndataene og hvordan de påvirker resultatene.
    """)
    
    # Velg nøkkelvariabler for plotting
    key_variables = [
        'eur_nok_exchange_rate',
        'deink_yield', 'occ_yield', 'beverage_carton_yield',
        'deink_price', 'occ_price', 'beverage_carton_price', 'mix_price',
        'sorting_capacity_tonnes_per_hour',
        'working_days_per_year',
        'unforeseen_downtime_percentage'
    ]
    
    # Legg til leverandørvariabler
    supplier_vars = [col for col in df.columns if col.endswith('_volume') or col.endswith('_price')]
    key_variables.extend(supplier_vars[:8])  # Begrens antall
    
    # Filtrer til tilgjengelige variabler
    available_vars = [var for var in key_variables if var in df.columns]
    
    if not available_vars:
        st.warning("Ingen input-variabler funnet i resultatene")
        return
    
    # Lag grid av histogrammer
    n_vars = len(available_vars)
    cols_per_row = 3
    rows = (n_vars + cols_per_row - 1) // cols_per_row
    
    fig = make_subplots(
        rows=rows, cols=cols_per_row,
        subplot_titles=[var.replace('_', ' ').title() for var in available_vars],
        vertical_spacing=0.12,
        horizontal_spacing=0.10
    )
    
    for i, var in enumerate(available_vars):
        row = i // cols_per_row + 1
        col = i % cols_per_row + 1
        
        # Histogram
        fig.add_trace(
            go.Histogram(
                x=df[var],
                nbinsx=50,
                marker_color=COLORS['primary'],
                opacity=0.7,
                showlegend=False,
                hovertemplate=f"{var}<br>Verdi: %{{x:.2f}}<br>Antall: %{{y}}<extra></extra>"
            ),
            row=row, col=col
        )
        
        # Legg til mean linje
        mean_val = df[var].mean()
        subplot_ref = f"y{i+1}" if i > 0 else "y"
        
        fig.add_shape(
            type="line",
            x0=mean_val, x1=mean_val,
            y0=0, y1=1,
            yref=f"{subplot_ref} domain",
            line=dict(color=COLORS['secondary'], dash="dash", width=2),
            row=row, col=col
        )
        
        # Annotasjon med mean og std
        std_val = df[var].std()
        fig.add_annotation(
            x=0.95, y=0.95,
            xref=f"x{i+1} domain" if i > 0 else "x domain",
            yref=f"{subplot_ref} domain",
            text=f"μ={mean_val:.2f}<br>σ={std_val:.2f}",
            showarrow=False,
            bgcolor="white",
            bordercolor=COLORS['secondary'],
            borderwidth=1,
            font=dict(size=9),
            align="left",
            row=row, col=col
        )
    
    fig.update_layout(
        height=300 * rows,
        title_text=f"Fordelinger for {len(available_vars)} Input-variabler",
        title_x=0.5,
        showlegend=False
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Temporal analyse (hvis tilgjengelig)
    st.write("---")
    st.write("**Sesongvariasjon i Priser og Kostnader**")
    
    # Identifiser temporal variabler (de som har _monthly suffix eller er kjent temporal)
    temporal_vars = {}
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Des']
    
    # Søk etter temporal variabler
    for col in df.columns:
        if '_monthly_' in col or col in ['energy_cost_annual', 'deink_price', 'occ_price', 'mix_price']:
            # Hvis variabelen varierer betydelig, kan den være temporal
            if df[col].std() / df[col].mean() > 0.05:  # Mer enn 5% variasjon
                # For priser, beregn månedlig gjennomsnitt hvis vi har data
                if col in ['deink_price', 'occ_price', 'mix_price', 'energy_cost_annual']:
                    # For enkelhets skyld, bruk data fra simuleringen
                    # Dette er en forenklet versjon - i virkeligheten ville vi trenge
                    # detaljerte månedlige data fra simuleringen
                    pass
    
    # Hardkodet temporal data for de kjente variablene (basert på scenario-konfigurasjon)
    # Dette er seasonale multiplikatorer som brukes i simuleringen
    if 'energy_cost_annual' in df.columns:
        energy_seasonal = [1.307, 1.105, 1.112, 1.015, 0.853, 0.830, 0.686, 0.654, 0.716, 0.940, 1.220, 1.559]
        energy_mean = df['energy_cost_annual'].mean() / 12
        temporal_vars['Energikostnad'] = {
            'means': [energy_mean * s for s in energy_seasonal],
            'stds': [df['energy_cost_annual'].std() / 12 * 0.1] * 12  # Estimert std
        }
    
    if 'deink_price' in df.columns:
        # Deink har sesongvariasjon (høyere på høsten)
        deink_seasonal = [0.89, 0.87, 0.83, 0.91, 0.95, 1.02, 1.05, 1.08, 1.12, 1.09, 1.01, 0.93]
        deink_mean = df['deink_price'].mean()
        exchange_rate = df.get('eur_nok_exchange_rate', pd.Series([11.5] * len(df))).mean()
        temporal_vars['Deink-pris'] = {
            'means': [deink_mean * exchange_rate * s for s in deink_seasonal],
            'stds': [df['deink_price'].std() * exchange_rate * 0.15] * 12
        }
    
    if 'occ_price' in df.columns:
        # OCC har sesongvariasjon (høyere om sommeren)
        occ_seasonal = [0.85, 0.88, 0.92, 1.01, 1.08, 1.15, 1.12, 1.07, 1.03, 0.95, 0.87, 0.79]
        occ_mean = df['occ_price'].mean()
        exchange_rate = df.get('eur_nok_exchange_rate', pd.Series([11.5] * len(df))).mean()
        temporal_vars['OCC-pris'] = {
            'means': [occ_mean * exchange_rate * s for s in occ_seasonal],
            'stds': [df['occ_price'].std() * exchange_rate * 0.15] * 12
        }
    
    if 'mix_price' in df.columns:
        # Mix har sesongvariasjon (følger samme mønster som OCC)
        mix_seasonal = [0.87, 0.90, 0.93, 1.00, 1.06, 1.12, 1.10, 1.06, 1.02, 0.96, 0.89, 0.82]
        mix_mean = df['mix_price'].mean()
        exchange_rate = df.get('eur_nok_exchange_rate', pd.Series([11.5] * len(df))).mean()
        temporal_vars['Mix-pris'] = {
            'means': [mix_mean * exchange_rate * s for s in mix_seasonal],
            'stds': [df['mix_price'].std() * exchange_rate * 0.15] * 12
        }
    
    if len(temporal_vars) > 0:
        # Lag subplot layout
        n_vars = len(temporal_vars)
        cols = min(3, n_vars)
        rows = (n_vars + cols - 1) // cols
        
        fig_temporal = make_subplots(
            rows=rows, cols=cols,
            subplot_titles=list(temporal_vars.keys()),
            vertical_spacing=0.15,
            horizontal_spacing=0.1
        )
        
        for i, (var_name, data) in enumerate(temporal_vars.items()):
            row = i // cols + 1
            col = i % cols + 1
            
            means = data['means']
            stds = data['stds']
            
            # Uncertainty band
            upper_bound = [m + s for m, s in zip(means, stds)]
            lower_bound = [m - s for m, s in zip(means, stds)]
            
            # Upper bound (invisible)
            fig_temporal.add_trace(
                go.Scatter(
                    x=months, y=upper_bound, mode='lines',
                    line=dict(width=0), showlegend=False, hoverinfo='skip'
                ),
                row=row, col=col
            )
            
            # Lower bound with fill
            fig_temporal.add_trace(
                go.Scatter(
                    x=months, y=lower_bound, mode='lines',
                    line=dict(width=0), fill='tonexty',
                    fillcolor="rgba(127, 130, 132, 0.2)",
                    name=f'{var_name} ± 1σ', showlegend=False,
                    hovertemplate=f"{var_name}<br>Måned: %{{x}}<br>Område: %{{y:,.1f}} ± std<extra></extra>"
                ),
                row=row, col=col
            )
            
            # Mean line
            fig_temporal.add_trace(
                go.Scatter(
                    x=months, y=means, mode='lines+markers',
                    line=dict(color=COLORS['primary'], width=3),
                    marker=dict(size=8), name=f'{var_name} Gjennomsnitt',
                    showlegend=False,
                    hovertemplate=f"{var_name}<br>Måned: %{{x}}<br>Verdi: %{{y:,.1f}}<extra></extra>"
                ),
                row=row, col=col
            )
            
            # Peak and trough annotations
            peak_idx = means.index(max(means))
            trough_idx = means.index(min(means))
            
            fig_temporal.add_annotation(
                x=months[peak_idx], y=means[peak_idx],
                text=f"Topp<br>{max(means):.0f}",
                showarrow=True, arrowhead=2, arrowcolor=COLORS['success'],
                bgcolor="white", bordercolor=COLORS['success'], borderwidth=1,
                row=row, col=col
            )
            
            fig_temporal.add_annotation(
                x=months[trough_idx], y=means[trough_idx],
                text=f"Bunn<br>{min(means):.0f}",
                showarrow=True, arrowhead=2, arrowcolor=COLORS['danger'],
                bgcolor="white", bordercolor=COLORS['danger'], borderwidth=1,
                row=row, col=col
            )
        
        fig_temporal.update_layout(
            height=400 * rows,
            title_text="Sesongmønstre i Tidsvarierende Variabler",
            title_x=0.5,
            showlegend=False
        )
        
        fig_temporal.update_xaxes(tickangle=45)
        
        st.plotly_chart(fig_temporal, use_container_width=True)
        
        # Oppsummering
        st.write("**Sesongoppsummering:**")
        for var_name, data in temporal_vars.items():
            means = data['means']
            peak_month = months[means.index(max(means))]
            trough_month = months[means.index(min(means))]
            seasonality = (max(means) - min(means)) / np.mean(means) * 100
            
            st.write(f"- **{var_name}**: Topp i {peak_month} ({max(means):.0f}), Bunn i {trough_month} ({min(means):.0f}), Sesongvariasjon: {seasonality:.1f}%")
    else:
        st.info("Ingen tidsvarierende data tilgjengelig i simuleringen")
    
    # Prissammendrag
    st.write("---")
    st.write("**Prissammendrag (Nedstrøms)**")
    
    price_cols = {
        'deink_price': 'Deink',
        'occ_price': 'OCC',
        'beverage_carton_price': 'Drikkekartong',
        'mix_price': 'Mix'
    }
    
    available_prices = {label: col for label, col in [
        ('Deink', 'deink_price'),
        ('OCC', 'occ_price'),
        ('Drikkekartong', 'beverage_carton_price'),
        ('Mix', 'mix_price')
    ] if col in df.columns}
    
    if available_prices:
        # Konverter EUR til NOK for deink, OCC, mix
        exchange_rate = df.get('eur_nok_exchange_rate', pd.Series([11.5] * len(df))).mean()
        
        price_data = []
        for label, col in available_prices.items():
            if col in ['deink_price', 'occ_price', 'mix_price']:
                # EUR → NOK
                values = df[col] * exchange_rate
                currency = "NOK/tonn (konvertert fra EUR)"
            else:
                values = df[col]
                currency = "NOK/tonn"
            
            price_data.append({
                'Produkt': label,
                'Gj.snitt': f"{values.mean():,.0f}",
                'Std.avvik': f"{values.std():,.0f}",
                'Min': f"{values.min():,.0f}",
                'Max': f"{values.max():,.0f}",
                'Enhet': currency
            })
        
        price_df = pd.DataFrame(price_data)
        st.dataframe(price_df, hide_index=True, use_container_width=True)
    else:
        st.info("Ingen prisdata tilgjengelig")


def render_download_section(df: pd.DataFrame):
    """Render nedlastingsseksjon."""
    st.subheader("Last ned Resultater")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        # CSV-eksport
        csv = df.to_csv(index=False)
        st.download_button(
            label="📥 Last ned CSV",
            data=csv,
            file_name=f"monte_carlo_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv"
        )
    
    with col2:
        # Parameter-eksport
        params_json = json.dumps(st.session_state.last_run_params, indent=2)
        st.download_button(
            label="📥 Last ned Parametere (JSON)",
            data=params_json,
            file_name=f"parameters_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            mime="application/json"
        )
    
    with col3:
        # Metadata-eksport
        metadata_json = json.dumps(st.session_state.scenario_metadata, indent=2)
        st.download_button(
            label="📥 Last ned Metadata",
            data=metadata_json,
            file_name=f"metadata_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            mime="application/json"
        )


# ============================================================================
# DOKUMENTASJONSFANE
# ============================================================================

def render_documentation_tab():
    """Render dokumentasjonsfanen."""
    st.header("📖 Dokumentasjon")
    
    st.markdown("""
    ## Slik bruker du appen
    
    ### 1. Konfigurasjon
    
    **Velg scenario:**
    - Velg et forhåndsdefinert scenario fra dropdown-menyen
    - Scenarioet lastes automatisk med standardverdier
    
    **Juster parametere:**
    - Utvid relevante seksjoner ved å klikke på dem
    - Endre verdier etter behov
    - Parametere oppdateres automatisk
    
    **Kjør simulering:**
    - Velg antall iterasjoner (anbefalt: 1000 for rask analyse, 2000+ for presise resultater)
    - Sett valgfritt seed for reproduserbare resultater
    - Klikk "Kjør Simulering"
    - Vent mens simuleringen kjører (1-2 minutter for >2000 iterasjoner)
    
    ### 2. Resultater
    
    **Nøkkeltall:**
    - Gjennomsnitt NPV: Forventet netto nåverdi
    - Median NPV: Midtverdien av NPV-fordelingen
    - NPV > 0 Sannsynlighet: Sannsynlighet for positiv NPV
    
    **Finansielle Metrikker:**
    - NPV-fordeling med percentiler og statistikk
    - Sannsynlighetstabeller for ulike terskler
    - NPV vs Terminalverdi visualisering
    
    **Kontantstrøm:**
    - Månedlige kontantstrømmer med konfidensbånd (P25-P75)
    - EBITDA-utvikling over tid
    - Inntekt vs OpEx sammenligning
    - Kumulativ kontantstrøm-utvikling
    
    **Sensitivitet:**
    - Identifiser hvilke parametere som påvirker NPV mest
    - Tornado-diagram med farger for positiv/negativ påvirkning
    - Korrelasjonstabell med detaljert tolkning
    
    **Leverandører:**
    - Volumfordeling og variabilitet per leverandør
    - Prissammenligning og usikkerhet
    - Total volumfordeling
    
    **Produksjon:**
    - Produksjonsvolum per fraksjon (box plots)
    - Prosessutbytter (box plots)
    - Total innmating (histogram)
    - Volumfordeling (pie chart)
    - Detaljert statistikk for volum og yields
    
    **Kapasitetsutnyttelse:**
    - Kapasitetsutnyttelse-fordeling
    - Volum vs kapasitet analyse
    - Nedetid-påvirkning
    - Binding sannsynlighet
    
    **Lagerstatus:**
    - Lagringsstatus (hvis aktivert)
    - Lagringskapasitet og utnyttelse
    
    **Input-variabler:**
    - Fordelinger for alle nøkkel-input
    - Tidsvarierende variabler (månedlig)
    - Prissammendrag med valutakonvertering
    
    ### 3. Parameterbeskrivelser
    
    #### Finansielle Parametere
    - **Diskonteringsrente**: Årlig avkastningskrav for NPV-beregning
    - **Kapitalinvestering**: Total initial investering (CAPEX)
    - **Volumvekst**: Forventet årlig vekst i innkommende volum
    
    #### Driftskostnader
    - **Service og vedlikehold**: Årlige kostnader for vedlikehold av utstyr
    - **Drivstoff**: Diesel for maskiner og kjøretøy
    - **Balletråd**: Forbruksmateriell for baling
    - **Forsikring**: Forsikring av anlegg og utstyr
    - **Administrative kostnader**: Kontorhold, IT, ledelse
    
    #### Lønnskostnader
    - **Antall ansatte per skift**: Bemanningsbehov
    - **Lørdagsarbeid**: Ekstrakapasitet ved overflow
    - **Årslønn**: Gjennomsnittlig lønn per ansatt
    - **Sosiale kostnader**: Arbeidsgiveravgift, pensjonsordninger (typisk 35%)
    
    #### Leverandører
    - **Dynamisk prising**: Basert på markedspris (mix_price × EUR/NOK - balleringskostnad)
    - **Fast prising**: Avtalt fast pris per tonn
    - **Balleringskostnad for prising**: Prisreduksjon leverandører gir for vår prosessering
    
    #### Prosessutbytter
    - **Deink**: Papir egnet for avblekking (høyeste verdi)
    - **OCC**: Bølgepapp (middels verdi)
    - **Drikkekarton**: Drikkekartonger (fast pris)
    - **Mix**: Resterende (laveste verdi, beregnes automatisk)
    
    #### Operasjonelle Begrensninger
    - **Sorteringskapasitet**: Maksimal gjennomstrømning per time
    - **Arbeidsdager**: Planlagte arbeidsdager per år
    - **Effektivitet**: Andel av skifttid som er produktiv sortering
    - **Nedetid**: Uplanlagte stopp (vedlikehold, feil)
    
    #### Terminalverdi
    - **Levetid**: Total levetid for anlegget
    - **Vekstrate**: Forventet vekst i evig tid etter detaljert periode
    
    #### Lagring
    - **Kapasitet**: Maksimal lagringsstørrelse (0 = ingen lagring)
    - **Kostnad**: Månedlig lagringskostnad per tonn
    
    ### 4. Metodikk
    
    **Monte Carlo-simulering:**
    - Samplar tilfeldige verdier fra sannsynlighetsfordelinger
    - Kjører tusenvis av scenarier for å fange opp usikkerhet
    - Gir statistisk robuste estimater av forventet utfall og risiko
    
    **NPV-beregning:**
    - Netto nåverdi av alle fremtidige kontantstrømmer
    - Diskontert med kapitalkostnaden (diskonteringsrente)
    - Inkluderer terminalverdi for verdi etter detaljert periode
    - Justert for initial CAPEX-investering
    
    ### 5. Kontakt
    
    For spørsmål om simuleringsmodellen eller data:
    - Kontakt prosjektteamet
    - Se dokumentasjon i GitHub-repositoriet
    
    ---
    
    **Versjon:** 1.0  
    **Sist oppdatert:** Oktober 2025
    """)


# ============================================================================
# HOVEDAPP
# ============================================================================

def main():
    """Hovedapplikasjon."""
    # Initialiser session state
    init_session_state()
    
    # Sjekk autentisering
    if not check_authentication():
        return
    
    # Sidebar
    with st.sidebar:
        st.title("📊 Paper Sorting Monte Carlo")
        st.write("**Monte Carlo-simulering for papirsorteringsanlegg**")
        st.divider()
        
        st.write("**Innlogget**")
        if st.button("🚪 Logg ut"):
            logout()
        
        st.divider()
        
        st.write("**Om**")
        st.write("Versjon 1.0")
        st.write("Oktober 2025")
    
    # Hovedinnhold
    st.title("📊 Paper Sorting Monte Carlo")
    st.write("Monte Carlo-simulering for beslutningsstøtte ved papirsorteringsanlegg")
    
    # Faner
    tabs = st.tabs(["⚙️ Konfigurasjon", "📊 Resultater", "📖 Dokumentasjon"])
    
    with tabs[0]:
        render_configuration_tab()
    
    with tabs[1]:
        render_results_tab()
    
    with tabs[2]:
        render_documentation_tab()


if __name__ == "__main__":
    main()

