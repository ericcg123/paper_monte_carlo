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
        st.session_state.loaded_scenario = None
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
    supplier_names = ["bir_ressurs", "oyvar", "bir_bedrift", "bir_voss_hardanger"]
    
    for supplier_name in supplier_names:
        volume_key = f"{supplier_name}_volume"
        price_key = f"{supplier_name}_price"
        
        if volume_key in scenario.variables and price_key in scenario.variables:
            volume_var = scenario.variables[volume_key]
            price_var = scenario.variables[price_key]
            
            suppliers.append({
                "name": supplier_name.replace("_", " ").title(),
                "volume": extract_param_value(volume_var),
                "price_mechanism": "dynamic" if price_var.value == -1 else "fixed",
                "price": price_var.value if price_var.value != -1 else 0
            })
    
    st.session_state.current_params = params
    st.session_state.suppliers = suppliers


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
            if st.session_state.loaded_scenario != selected_scenario:
                st.session_state.loaded_scenario = selected_scenario
                scenario = load_scenario_cached(scenario_path)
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
            value=42,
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
            if st.session_state.loaded_scenario:
                scenario_path = scenarios[st.session_state.loaded_scenario]
                scenario = load_scenario_cached(scenario_path)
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
                max_value=50_000_000.0,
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
        st.write("**Balleringskostnad for prising**")
        baling_cost = st.number_input(
            "Balleringskostnad (NOK/tonn)",
            min_value=0.0,
            max_value=1000.0,
            value=st.session_state.current_params.get("baling_cost_for_pricing", 440.0),
            step=10.0,
            help="Brukes kun i leverandørprisforhandlinger (ikke faktisk P&L-kostnad)"
        )
        st.session_state.current_params["baling_cost_for_pricing"] = baling_cost
        
        st.divider()
        
        # Vis leverandører
        for i, supplier in enumerate(st.session_state.suppliers):
            st.write(f"**Leverandør {i+1}: {supplier['name']}**")
            col1, col2, col3, col4 = st.columns([2, 2, 2, 1])
            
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
                        value=supplier['price'],
                        step=10.0,
                        key=f"supplier_price_{i}"
                    )
                else:
                    st.info("Beregnes: mix_price × EUR/NOK - 350")
                    supplier['price'] = -1
            
            with col4:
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
                "price": 200.0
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
        "Sensitivitet",
        "Leverandører",
        "Operasjonelle Metrikker",
        "Last ned"
    ])
    
    with tabs[0]:
        render_financial_metrics(df)
    
    with tabs[1]:
        render_cashflow_analysis(df)
    
    with tabs[2]:
        render_sensitivity_analysis(df)
    
    with tabs[3]:
        render_supplier_analysis(df)
    
    with tabs[4]:
        render_operational_metrics(df)
    
    with tabs[5]:
        render_download_section(df)


def render_key_metrics(df: pd.DataFrame):
    """Render nøkkeltall-kort."""
    st.subheader("Nøkkeltall")
    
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
        irr_valid = df['irr'].dropna()
        if len(irr_valid) > 0:
            mean_irr = irr_valid.mean() * 100
            st.metric(
                "Gjennomsnitt IRR",
                f"{mean_irr:.1f}%"
            )
        else:
            st.metric("Gjennomsnitt IRR", "N/A")
    
    with col4:
        median_npv = df['npv'].median()
        st.metric(
            "Median NPV",
            f"{format_number(median_npv)} NOK"
        )


def render_financial_metrics(df: pd.DataFrame):
    """Render finansielle metrikker."""
    st.subheader("Finansielle Metrikker")
    
    # NPV-fordeling
    fig = go.Figure()
    
    fig.add_trace(go.Histogram(
        x=df['npv'],
        name='NPV',
        nbinsx=50,
        marker_color=COLORS['primary']
    ))
    
    # Legg til vertikale linjer for percentiler
    p25 = df['npv'].quantile(0.25)
    p50 = df['npv'].quantile(0.50)
    p75 = df['npv'].quantile(0.75)
    
    fig.add_vline(x=p25, line_dash="dash", line_color="gray", annotation_text="P25")
    fig.add_vline(x=p50, line_dash="dash", line_color="black", annotation_text="Median")
    fig.add_vline(x=p75, line_dash="dash", line_color="gray", annotation_text="P75")
    fig.add_vline(x=0, line_dash="solid", line_color="red", annotation_text="NPV=0")
    
    fig.update_layout(
        title="NPV-fordeling",
        xaxis_title="NPV (NOK)",
        yaxis_title="Frekvens",
        height=400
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


def render_cashflow_analysis(df: pd.DataFrame):
    """Render kontantstrøm-analyse."""
    st.subheader("Kontantstrøm-analyse")
    
    if 'monthly_cashflows' not in df.columns or df['monthly_cashflows'].iloc[0] is None:
        st.warning("Kontantstrøm-data ikke tilgjengelig")
        return
    
    # Hent månedlige kontantstrømmer
    cashflows_matrix = np.array([row for row in df['monthly_cashflows'].values])
    
    # Beregn statistikk
    mean_cf = cashflows_matrix.mean(axis=0)
    p25_cf = np.percentile(cashflows_matrix, 25, axis=0)
    p75_cf = np.percentile(cashflows_matrix, 75, axis=0)
    
    months = list(range(len(mean_cf)))
    
    # Plot
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=months,
        y=p75_cf,
        fill=None,
        mode='lines',
        line_color='lightgray',
        name='P75',
        showlegend=False
    ))
    
    fig.add_trace(go.Scatter(
        x=months,
        y=p25_cf,
        fill='tonexty',
        mode='lines',
        line_color='lightgray',
        name='P25-P75 range',
        fillcolor='rgba(128, 128, 128, 0.2)'
    ))
    
    fig.add_trace(go.Scatter(
        x=months,
        y=mean_cf,
        mode='lines',
        line_color=COLORS['primary'],
        line_width=2,
        name='Gjennomsnitt'
    ))
    
    fig.update_layout(
        title="Månedlig Kontantstrøm",
        xaxis_title="Måned",
        yaxis_title="Kontantstrøm (NOK)",
        height=400
    )
    
    st.plotly_chart(fig, use_container_width=True)


def render_sensitivity_analysis(df: pd.DataFrame):
    """Render sensitivitetsanalyse."""
    st.subheader("Sensitivitetsanalyse")
    
    # Velg numeriske kolonner (unntatt NPV/IRR)
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    exclude_cols = ['npv', 'irr', 'detailed_npv', 'terminal_value', 'capex']
    input_cols = [col for col in numeric_cols if col not in exclude_cols and not col.startswith('monthly_')]
    
    if len(input_cols) < 5:
        st.warning("Ikke nok input-variabler for sensitivitetsanalyse")
        return
    
    # Beregn korrelasjoner
    correlations = []
    for col in input_cols:
        if df[col].std() > 0:  # Unngå konstante variabler
            corr = df[col].corr(df['npv'])
            correlations.append({
                'variable': col,
                'correlation': abs(corr)
            })
    
    # Sorter etter korrelasjon
    correlations = sorted(correlations, key=lambda x: x['correlation'], reverse=True)[:10]
    
    # Tornado diagram
    fig = go.Figure()
    
    variables = [c['variable'] for c in correlations]
    corr_values = [c['correlation'] for c in correlations]
    
    fig.add_trace(go.Bar(
        y=variables,
        x=corr_values,
        orientation='h',
        marker_color=COLORS['primary']
    ))
    
    fig.update_layout(
        title="Topp 10 Drivere av NPV (Korrelasjon)",
        xaxis_title="Absolutt Korrelasjon",
        yaxis_title="Variabel",
        height=400
    )
    
    st.plotly_chart(fig, use_container_width=True)


def render_supplier_analysis(df: pd.DataFrame):
    """Render leverandøranalyse."""
    st.subheader("Leverandøranalyse")
    
    # Finn leverandør-kolonner
    supplier_vol_cols = [col for col in df.columns if '_volume' in col and 'bir' in col.lower()]
    supplier_price_cols = [col for col in df.columns if '_price' in col and 'bir' in col.lower()]
    
    if not supplier_vol_cols:
        st.warning("Ingen leverandørdata tilgjengelig")
        return
    
    # Volumfordeling
    col1, col2 = st.columns(2)
    
    with col1:
        st.write("**Gjennomsnittlig Volum per Leverandør**")
        vol_data = []
        for col in supplier_vol_cols:
            name = col.replace('_volume', '').replace('_', ' ').title()
            vol_data.append({
                'Leverandør': name,
                'Volum (tonn/år)': df[col].mean()
            })
        
        vol_df = pd.DataFrame(vol_data)
        st.dataframe(vol_df, hide_index=True)
    
    with col2:
        st.write("**Gjennomsnittlig Pris per Leverandør**")
        price_data = []
        for col in supplier_price_cols:
            name = col.replace('_price', '').replace('_', ' ').title()
            if col in df.columns:
                price_data.append({
                    'Leverandør': name,
                    'Pris (NOK/tonn)': df[col].mean()
                })
        
        price_df = pd.DataFrame(price_data)
        st.dataframe(price_df, hide_index=True)


def render_operational_metrics(df: pd.DataFrame):
    """Render operasjonelle metrikker."""
    st.subheader("Operasjonelle Metrikker")
    
    col1, col2 = st.columns(2)
    
    with col1:
        if 'deink_yield' in df.columns:
            st.write("**Prosessutbytter (gjennomsnitt)**")
            yields_df = pd.DataFrame({
                "Fraksjon": ["Deink", "OCC", "Drikkekarton"],
                "Utbytte (%)": [
                    f"{df['deink_yield'].mean() * 100:.1f}%",
                    f"{df['occ_yield'].mean() * 100:.1f}%",
                    f"{df['beverage_carton_yield'].mean() * 100:.1f}%"
                ]
            })
            st.dataframe(yields_df, hide_index=True)
    
    with col2:
        if 'sorting_capacity_tonnes_per_hour' in df.columns:
            st.write("**Kapasitet**")
            capacity_df = pd.DataFrame({
                "Metrikk": ["Sorteringskapasitet", "Effektivitet", "Nedetid"],
                "Verdi": [
                    f"{df['sorting_capacity_tonnes_per_hour'].mean():.1f} tonn/time",
                    f"{df.get('effective_sorting_efficiency', pd.Series([0.75])).mean() * 100:.0f}%",
                    f"{df.get('unforeseen_downtime_percentage', pd.Series([0.15])).mean() * 100:.0f}%"
                ]
            })
            st.dataframe(capacity_df, hide_index=True)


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
    - NPV > 0 Sannsynlighet: Sannsynlighet for positiv NPV
    - Gjennomsnitt IRR: Intern rente (hvis relevant)
    
    **Finansielle Metrikker:**
    - NPV-fordeling med percentiler
    - Sannsynlighetstabeller for ulike terskler
    
    **Kontantstrøm:**
    - Månedlige kontantstrømmer med konfidensbånd
    - Visualisering av usikkerhet over tid
    
    **Sensitivitet:**
    - Identifiser hvilke parametere som påvirker NPV mest
    - Tornado-diagram viser topp 10 drivere
    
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
    - Netto nåverdi av fremtidige kontantstrømmer
    - Diskontert med kapitalkostnaden
    - Inkluderer terminalverdi for verdi etter detaljert periode
    
    **IRR-beregning:**
    - Intern rente som gir NPV = 0
    - Kun beregnet for prosjekter med betydelig investering (>100k NOK)
    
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

