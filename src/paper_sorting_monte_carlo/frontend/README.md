# Paper Sorting Monte Carlo - Frontend

Norsk web-grensesnitt for Monte Carlo-simuleringer av papirsorteringsanlegg.

## 📋 Oversikt

Dette er et Streamlit-basert frontend som gir en brukervennlig web-app for å:
- Konfigurere simuleringsparametere
- Kjøre Monte Carlo-simuleringer
- Visualisere og analysere resultater
- Laste ned data og rapporter

## 🚀 Komme i gang

### Forutsetninger

- Python 3.10 eller nyere
- pip (Python package manager)

### Installasjon

#### Metode 1: PowerShell-script med uv (anbefalt)

```powershell
cd src/paper_sorting_monte_carlo/frontend
.\start_app.ps1
```

Scriptet vil automatisk:
1. Sjekke at du er i riktig mappe
2. Opprette `secrets.toml` hvis den ikke finnes
3. Synkronisere avhengigheter med `uv` (bruker prosjektets `pyproject.toml`)
4. Starte Streamlit-appen med `uv run`

#### Metode 2: Manuell med uv

```bash
cd src/paper_sorting_monte_carlo

# Synkroniser avhengigheter (hvis ikke allerede gjort)
uv sync

# Opprett secrets.toml
cd frontend
cp .streamlit/secrets.toml.example .streamlit/secrets.toml

# Rediger secrets.toml med dine verdier (valgfritt - standardverdier fungerer)
# Standard brukernavn: stakeholder
# Standard passord: paper2025

# Start appen med uv
cd ..
uv run streamlit run frontend/app.py
```

#### Metode 3: Manuell med pip (fallback)

```bash
cd src/paper_sorting_monte_carlo/frontend

# Installer avhengigheter
pip install -r requirements.txt

# Opprett secrets.toml
cp .streamlit/secrets.toml.example .streamlit/secrets.toml

# Start appen
streamlit run app.py
```

Appen vil åpne automatisk i nettleseren din på `http://localhost:8501`

## 🔐 Autentisering

Appen krever innlogging med brukernavn og passord.

**Standard innloggingsdetaljer:**
- Brukernavn: `stakeholder`
- Passord: `paper2025`

For å endre disse:
1. Rediger `frontend/.streamlit/secrets.toml`
2. Endre verdiene under `[auth]`-seksjonen
3. **VIKTIG:** Ikke commit `secrets.toml` til git (den er allerede i `.gitignore`)

## 📖 Brukerveiledning

### 1. Konfigurasjon

**Velg scenario:**
- Velg et forhåndsdefinert scenario fra dropdown-menyen
- Tilgjengelige scenarier: Status Quo, New Facility, Baling Only, etc.

**Juster parametere:**
Parametere er organisert i 8 seksjoner:
1. **Finansielle Parametere**: Diskonteringsrente, CAPEX, volumvekst
2. **Faste Driftskostnader**: Service, drivstoff, balletråd, forsikring, admin
3. **Lønnskostnader**: Bemanning, lønninger, sosiale kostnader
4. **Leverandører**: Volum, prismekanismer, prisfratrekk per leverandør
   - **Dynamisk prising**: Beregnes som `(mix_price × EUR/NOK) - fratrekk`
   - **Fast prising**: Angir direkte pris i NOK/tonn
   - **Fratrekk-logikk**: Høyere fratrekk = lavere kostnad for deg (leverandør betaler mer for prosessering)
   - **Eksempel**: 45 EUR/t × 11.5 NOK/EUR - 440 NOK fratrekk = 77.5 NOK/t du betaler
5. **Prosessutbytter**: Deink, OCC, drikkekarton (mix beregnes automatisk)
6. **Operasjonelle Begrensninger**: Kapasitet, arbeidsdager, effektivitet, nedetid
7. **Terminalverdi**: Levetid, vekstrate
8. **Lagring**: Kapasitet, kostnader

**Kjør simulering:**
- Velg antall iterasjoner (standard: 1000)
- Sett valgfritt seed for reproduserbare resultater
- Klikk "Kjør Simulering"
- Vent mens simuleringen kjører (15-60 sekunder for 1000 iterasjoner)

### 2. Resultater

**Nøkkeltall:**
- Gjennomsnitt NPV
- Sannsynlighet for positiv NPV
- Gjennomsnitt IRR
- Median NPV

**Detaljerte analyser:**
- **Finansielle Metrikker**: NPV/IRR-fordelinger, percentiler, sannsynlighetstabeller
- **Kontantstrøm**: Månedlige kontantstrømmer med konfidensbånd
- **Sensitivitet**: Tornado-diagram for topp 10 drivere av NPV
- **Leverandører**: Volum- og prisfordelinger
- **Operasjonelle Metrikker**: Utbytter, kapasitetsutnyttelse
- **Last ned**: CSV, JSON (parametere og metadata)

### 3. Dokumentasjon

Se Dokumentasjonsfanen i appen for:
- Detaljert brukerveiledning
- Parameterbeskrivelser
- Metodikk
- Kontaktinformasjon

## 🛠️ Teknisk Informasjon

### Mappestruktur

```
src/paper_sorting_monte_carlo/
├── frontend/                     # Frontend-applikasjon (denne mappen)
│   ├── app.py                   # Hovedapplikasjon (~1200 linjer)
│   ├── auth.py                  # Autentiseringsmodul
│   ├── requirements.txt         # Python-avhengigheter
│   ├── start_app.ps1            # PowerShell oppstartsscript
│   ├── README.md                # Denne filen
│   └── .streamlit/
│       ├── config.toml          # Streamlit-konfigurasjon (tema, server)
│       ├── secrets.toml         # Autentisering (ikke i git)
│       └── secrets.toml.example # Mal for secrets
├── paper_sorting_sim/           # Simuleringskode (sibling-pakke)
├── scenarios/                   # YAML-scenariofiler
└── ...
```

### Avhengigheter

Frontend bruker samme avhengigheter som hovedprosjektet (definert i `../pyproject.toml`):

- `streamlit>=1.28.0` - Web-app framework
- `numpy>=1.24.0` - Numeriske beregninger
- `pandas>=2.0.0` - Data-analyse
- `plotly>=5.17.0` - Interaktive visualiseringer
- `scipy>=1.11.0` - Vitenskapelige beregninger
- `pyyaml>=6.0` - YAML-parsing
- `pydantic>=2.0.0` - Data-validering
- `tqdm>=4.67.1` - Fremdriftsvisning

**Lokalt:** Bruk `uv sync` fra `src/paper_sorting_monte_carlo/` for å installere alt.  
**Streamlit Cloud:** Bruker `requirements.txt` for deployment (standard pip-format).

### State Management

Appen bruker Streamlit Session State for å håndtere:
- **current_params**: Nåværende UI-verdier
- **last_run_params**: Parametere fra forrige kjøring
- **results_df**: Simuleringsresultater (DataFrame)
- **results_list**: Rådata fra simulering
- **scenario_metadata**: Navn, iterasjoner, tidsstempel
- **authenticated**: Autentiseringsstatus

**Viktig:** Simuleringen kjører kun når "Kjør Simulering"-knappen klikkes, ikke ved hver parameterendring.

## 🎨 Tilpasning

### Fargetema

Rediger `frontend/.streamlit/config.toml` for å endre farger:

```toml
[theme]
primaryColor = "#E10025"        # Hovedfarge (knapper, accenter)
backgroundColor = "#FFFFFF"      # Bakgrunnsfarge
secondaryBackgroundColor = "#ECEDED"  # Sekundær bakgrunn
textColor = "#384044"           # Tekstfarge
```

### Konfigurasjon

Andre innstillinger i `config.toml`:
- `maxUploadSize`: Maksimal filstørrelse for opplasting (MB)
- `enableXsrfProtection`: Sikkerhet mot CSRF-angrep
- `gatherUsageStats`: Deaktiver Streamlit telemetri

## 🐛 Feilsøking

### "ModuleNotFoundError: No module named 'paper_sorting_sim'"

**Problem:** Python finner ikke simuleringskoden.

**Løsning:**
- Sjekk at du kjører appen fra `src/paper_sorting_monte_carlo/frontend/`-mappen
- Sjekk at `paper_sorting_sim/` eksisterer som sibling-mappe
- Appen legger automatisk til parent directory i Python-path

### "KeyError: 'auth'" eller autentisering feiler

**Problem:** `secrets.toml` mangler eller er feil formatert.

**Løsning:**
```bash
cd frontend
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```
Sjekk at `secrets.toml` har riktig format:
```toml
[auth]
username = "stakeholder"
password = "paper2025"
```

### Simulering tar veldig lang tid

**Problem:** For mange iterasjoner eller treg maskin.

**Løsning:**
- Reduser antall iterasjoner til 1000-1500 for rask testing
- For produksjonsresultater, bruk 2000-3000 iterasjoner
- Over 3000 iterasjoner er sjelden nødvendig

### Port 8501 er allerede i bruk

**Problem:** En annen Streamlit-app kjører allerede.

**Løsning:**
```bash
# Spesifiser en annen port
streamlit run app.py --server.port 8502
```

## 📝 Utvikling

### Kjøre i utviklingsmodus

```bash
cd frontend

# Med auto-reload ved filendringer (standard i Streamlit)
streamlit run app.py

# Med debugging
streamlit run app.py --logger.level=debug
```

### Linting og formatering

```bash
# Fra rot-mappen
cd src/paper_sorting_monte_carlo

# Kjør linting
ruff check frontend/

# Kjør formatering
black frontend/
```

## 📊 Ytelse

**Typiske kjøretider på standard laptop:**
- 500 iterasjoner: ~15 sekunder
- 1000 iterasjoner: ~25 sekunder
- 2000 iterasjoner: ~45 sekunder
- 5000 iterasjoner: ~2 minutter

**Tips for bedre ytelse:**
- Bruk 1000 iterasjoner for exploratory analysis
- Bruk 2000+ iterasjoner for finale rapporter
- Resultater caches i session state (ingen re-kjøring ved tab-bytte)

## 🔒 Sikkerhet

- **Autentisering**: Enkel brukernavn/passord (egnet for interne verktøy)
- **Secrets**: Lagres i `secrets.toml` (ikke commitet til git)
- **XSRF-beskyttelse**: Aktivert i Streamlit-konfigurasjon
- **Datalagring**: Kun i session state (ikke persistent mellom sesjoner)

**OBS:** Dette er et internt verktøy. For ekstern eksponering, vurder:
- Sterkere autentisering (OAuth, SAML)
- HTTPS/TLS
- Rate limiting
- Audit logging

## 📄 Lisens

Se hovedprosjektets lisens.

## 🤝 Bidrag

For endringer i frontend:
1. Opprett feature branch fra `main`
2. Gjør endringer
3. Test lokalt
4. Commit med conventional commits format
5. Opprett PR til `dev`

Eksempel:
```bash
git checkout -b feature/paper-sorting-monte-carlo/add-export-pdf
# Gjør endringer
git add .
git commit -m "feat(paper-sorting-monte-carlo): add PDF export functionality"
git push origin feature/paper-sorting-monte-carlo/add-export-pdf
```

## 📞 Support

For hjelp eller spørsmål:
- Se dokumentasjonsfanen i appen
- Kontakt prosjektteamet
- Opprett issue i GitHub-repositoriet

