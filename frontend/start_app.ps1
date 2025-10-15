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

# Installer avhengigheter
Write-Host "📦 Installerer avhengigheter..." -ForegroundColor Cyan
pip install -r requirements.txt --quiet

if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Feil ved installasjon av avhengigheter" -ForegroundColor Red
    exit 1
}

Write-Host "✅ Avhengigheter installert" -ForegroundColor Green
Write-Host ""

# Start Streamlit
Write-Host "🚀 Starter Streamlit app..." -ForegroundColor Green
Write-Host "Appen vil åpne i nettleseren din" -ForegroundColor Green
Write-Host "Trykk Ctrl+C for å stoppe serveren" -ForegroundColor Gray
Write-Host ""

streamlit run app.py

