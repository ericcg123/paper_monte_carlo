"""
Autentiseringsmodul for Paper Sorting Monte Carlo frontend.

Enkel brukernavn/passord-autentisering via Streamlit secrets.
"""

import streamlit as st


def check_authentication():
    """
    Sjekk om bruker er autentisert.
    
    Viser login-skjema hvis ikke autentisert.
    Returnerer True hvis autentisert, False ellers.
    """
    # Sjekk om bruker allerede er autentisert
    if st.session_state.get('authenticated', False):
        return True
    
    # Vis login-skjema
    st.title("🔒 Innlogging")
    st.write("Vennligst logg inn for å få tilgang til simuleringen.")
    
    with st.form("login_form"):
        username = st.text_input("Brukernavn")
        password = st.text_input("Passord", type="password")
        submit = st.form_submit_button("Logg inn")
        
        if submit:
            # Valider mot secrets
            try:
                if (username == st.secrets["auth"]["username"] and 
                    password == st.secrets["auth"]["password"]):
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("❌ Feil brukernavn eller passord")
            except KeyError:
                st.error("⚠️ Autentisering er ikke konfigurert. Sjekk secrets.toml.")
    
    return False


def logout():
    """Logg ut bruker."""
    st.session_state.authenticated = False
    st.rerun()

