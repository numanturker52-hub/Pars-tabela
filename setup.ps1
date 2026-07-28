# PC Agent — tek seferlik kurulum
# Yonetici olarak calistirmaniz gerekmez (startup task haric opsiyonel).

$ErrorActionPreference = "Stop"
$AgentRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $AgentRoot

Write-Host "=== PC Agent Kurulum ===" -ForegroundColor Cyan
Write-Host "Dizin: $AgentRoot"

# 1) Python bagimliliklari
Write-Host "`n[1/5] Python paketleri..." -ForegroundColor Yellow
python -m pip install -q -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip kurulumu basarisiz" }

# 2) SQL veritabani baslat
Write-Host "[2/5] SQL veritabani..." -ForegroundColor Yellow
python -c @"
from agent.config import load_config
from agent.db.database import Database
c = load_config()
db = Database(c['database'])
db.set_pref('installed_at', __import__('datetime').datetime.now().isoformat())
print('DB hazir:', c['database'])
"@

# 3) Ollama kontrol / kurulum
Write-Host "[3/5] Ollama kontrol..." -ForegroundColor Yellow
$ollamaExe = $null
$candidates = @(
    "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe",
    "$env:ProgramFiles\Ollama\ollama.exe"
)
foreach ($p in $candidates) {
    if (Test-Path $p) { $ollamaExe = $p; break }
}
if (-not $ollamaExe) {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { $ollamaExe = $cmd.Source }
}

if (-not $ollamaExe) {
    Write-Host "  Ollama bulunamadi — winget ile kuruluyor (birkaç dakika surebilir)..." -ForegroundColor DarkYellow
    winget install Ollama.Ollama --accept-package-agreements --accept-source-agreements --silent 2>$null
    Start-Sleep -Seconds 5
    foreach ($p in $candidates) {
        if (Test-Path $p) { $ollamaExe = $p; break }
    }
}

if ($ollamaExe) {
    Write-Host "  Ollama: $ollamaExe" -ForegroundColor Green
    # Servisin ayaga kalkmasini bekle
    $ok = $false
    for ($i = 0; $i -lt 12; $i++) {
        try {
            Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2 | Out-Null
            $ok = $true
            break
        } catch { Start-Sleep -Seconds 3 }
    }
    if ($ok) {
        Write-Host "  Ollama servisi calisiyor." -ForegroundColor Green
        Write-Host "  Model indiriliyor: llama3.2:3b ..." -ForegroundColor Yellow
        & $ollamaExe pull llama3.2:3b
    } else {
        Write-Host "  Ollama kurulu ama servis henuz hazir degil. Bilgisayari yeniden baslatin veya 'ollama serve' calistirin." -ForegroundColor DarkYellow
    }
} else {
    Write-Host "  Ollama kurulamadi. Acik komutlar yine calisir. Sonra: https://ollama.com" -ForegroundColor DarkYellow
}

# 4) Windows baslangic gorevi (zamanlayici)
Write-Host "[4/5] Windows baslangic gorevi..." -ForegroundColor Yellow
$pythonw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $pythonw) { $pythonw = (Get-Command python).Source }

$taskName = "PCAgentDaemon"
$existing = schtasks /Query /TN $taskName 2>$null
if ($LASTEXITCODE -eq 0) {
    schtasks /Delete /TN $taskName /F | Out-Null
}

$tr = "`"$pythonw`" `"$AgentRoot\agent.py`" --daemon"
schtasks /Create /TN $taskName /TR $tr /SC ONLOGON /RL LIMITED /F | Out-Null
Write-Host "  Gorev olusturuldu: $taskName (oturum acilinca)" -ForegroundColor Green

# 5) Kisayollar
Write-Host "[5/5] Kisayollar..." -ForegroundColor Yellow
$desktop = [Environment]::GetFolderPath("Desktop")
$WshShell = New-Object -ComObject WScript.Shell

$lnk1 = $WshShell.CreateShortcut("$desktop\PC Agent.lnk")
$lnk1.TargetPath = (Get-Command python).Source
$lnk1.Arguments = "`"$AgentRoot\agent.py`""
$lnk1.WorkingDirectory = $AgentRoot
$lnk1.Description = "PC Agent — talimat modu"
$lnk1.Save()

$lnk2 = $WshShell.CreateShortcut("$desktop\PC Agent Zamanlayici.lnk")
$lnk2.TargetPath = "$AgentRoot\daemon.bat"
$lnk2.WorkingDirectory = $AgentRoot
$lnk2.Description = "PC Agent — zamanlanmis gorevler"
$lnk2.Save()

Write-Host "`n=== Kurulum tamam ===" -ForegroundColor Green
Write-Host "Masaustu: PC Agent.lnk | PC Agent Zamanlayici.lnk"
Write-Host "Veritabani: $AgentRoot\agent.db"
Write-Host "Log: $AgentRoot\agent.log"
Write-Host "`nHizli test:"
Write-Host "  python agent.py help"
Write-Host "  python agent.py `"listele E:\Agent`""
