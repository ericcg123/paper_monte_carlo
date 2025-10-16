# PowerShell script for å starte Streamlit-applikasjonen
# Kjør fra frontend/ mappen: .\start_app.ps1

# Sjekk om vi er i riktig mappe
if (!(Test-Path "app.py")) {
    Write-Host "Feil: Må kjøres fra frontend/ mappen" -ForegroundColor Red
    Write-Host "Kjør: cd frontend && .\start_app.ps1" -ForegroundColor Yellow
    exit 1
}

Write-Host "╔════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║   Paper Sorting Monte Carlo - Streamlit Frontend          ║" -ForegroundColor Cyan
Write-Host "╚════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""

# Sjekk om secrets.toml eksisterer
if (!(Test-Path ".streamlit/secrets.toml")) {
    Write-Host "⚠️  secrets.toml finnes ikke" -ForegroundColor Yellow
    Write-Host "Oppretter secrets.toml fra eksempel..." -ForegroundColor Yellow
    Copy-Item ".streamlit/secrets.toml.example" ".streamlit/secrets.toml"
    Write-Host "✅ secrets.toml opprettet" -ForegroundColor Green
    Write-Host ""
    Write-Host "⚠️  VIKTIG: Rediger .streamlit/secrets.toml med dine verdier før fortsettelse!" -ForegroundColor Yellow
    Write-Host "Standard brukernavn: stakeholder" -ForegroundColor Gray
    Write-Host "Standard passord: paper2025" -ForegroundColor Gray
    Write-Host ""
    Write-Host "Trykk Enter når du er klar..." -ForegroundColor Cyan
    Read-Host
}

# Sjekk om uv er installert
$uvInstalled = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvInstalled) {
    Write-Host "⚠️  uv ikke funnet, installerer..." -ForegroundColor Yellow
    pip install uv --quiet
}

# Synkroniser avhengigheter med uv (bruker parent prosjektets pyproject.toml og uv.lock)
Write-Host "📦 Synkroniserer avhengigheter med uv..." -ForegroundColor Cyan
cd ..
uv sync --quiet
cd frontend

if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Feil ved synkronisering av avhengigheter" -ForegroundColor Red
    Write-Host "Prøver med pip som fallback..." -ForegroundColor Yellow
    pip install -r requirements.txt --quiet
}

Write-Host "✅ Avhengigheter installert" -ForegroundColor Green
Write-Host ""

# Start Streamlit med uv
Write-Host "🚀 Starter Streamlit app..." -ForegroundColor Green
Write-Host "Appen vil åpne i nettleseren din" -ForegroundColor Green
Write-Host "Trykk Ctrl+C for å stoppe serveren" -ForegroundColor Gray
Write-Host ""

cd ..
uv run streamlit run frontend/app.py

