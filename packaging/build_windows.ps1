# Fabrique AAD2027 pour Windows (64 bits), dans dist\ :
#   AAD2027-<version>-windows-x64-setup.exe   installateur (menu Démarrer, fichiers .AAD)
#   AAD2027-<version>-windows-x64.zip         version portable (dézipper et lancer)
#
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
#
# L'installateur demande Inno Setup 6 (https://jrsoftware.org/isdl.php) ;
# sans lui, seule la version portable est fabriquée.
$ErrorActionPreference = "Stop"
# sur GitHub, chaque erreur devient une annotation lisible dans le résumé
function Fail($msg) {
    if ($env:GITHUB_ACTIONS) { Write-Host "::error title=Construction Windows::$msg" }
    throw $msg
}
trap {
    if ($env:GITHUB_ACTIONS) {
        $m = ($_ | Out-String) -replace "`r", "" -replace "`n", "%0A"
        Write-Host "::error title=Construction Windows::$m"
    }
    break
}
Set-Location (Join-Path $PSScriptRoot "..")
$Root = Get-Location
$Python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$Version = (Select-String -Path "assistant_artistique\__init__.py" -Pattern '__version__ = "(.+?)"').Matches[0].Groups[1].Value

Write-Host "==> Environnement Python isolé (.venv-build)"
& $Python -m venv .venv-build
$Py = Join-Path $Root ".venv-build\Scripts\python.exe"
& $Py -m pip install --upgrade pip wheel | Out-Null
& $Py -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Installation des modules impossible" }

Write-Host "==> Modèle de détourage IA (43 Mo, embarqué)"
$Model = "models\silueta.onnx"
if (-not (Test-Path $Model) -or (Get-Item $Model).Length -eq 0) {
    New-Item -ItemType Directory -Force models | Out-Null
    try {
        Invoke-WebRequest -UseBasicParsing -OutFile $Model `
            "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx"
    } catch {
        Write-Host "(téléchargement impossible : le modèle sera proposé au premier détourage)"
        Remove-Item -ErrorAction SilentlyContinue $Model
    }
}

Write-Host "==> Construction"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue build, dist
& $Py -m PyInstaller --noconfirm --clean packaging\AAD2027.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué" }
$Exe = "dist\AAD2027\AAD2027.exe"
if (-not (Test-Path $Exe)) { throw "Échec : $Exe introuvable" }

Write-Host "==> Test de l'application construite"
$env:QT_QPA_PLATFORM = "offscreen"
$env:AAD2027_LOG = Join-Path $Root "dist\selftest.log"
$p = Start-Process -FilePath $Exe -ArgumentList "--selftest" -PassThru -NoNewWindow
$null = $p.Handle                     # sans cela, ExitCode reste vide (défaut connu de PowerShell)
if (-not $p.WaitForExit(600000)) {          # 10 min au plus
    Stop-Process -Id $p.Id -Force
    $tail = if (Test-Path "dist\selftest.log") { (Get-Content "dist\selftest.log" | Select-Object -Last 25) -join "%0A" } else { "(pas de journal)" }
    Fail "Le test de l'application ne s'est pas terminé en 10 minutes :%0A$tail"
}
Remove-Item Env:\QT_QPA_PLATFORM, Env:\AAD2027_LOG
$LogText = if (Test-Path "dist\selftest.log") { Get-Content -Raw "dist\selftest.log" } else { "" }
Remove-Item -ErrorAction SilentlyContinue "dist\selftest.log"
Write-Host $LogText
if ($p.ExitCode -ne 0) {
    $tail = ($LogText -split "`n" | Select-Object -Last 25) -join "%0A"
    Fail "Le test de l'application a échoué (code $($p.ExitCode)) :%0A$tail"
}

Write-Host "==> Version portable (zip)"
$Zip = "dist\AAD2027-$Version-windows-x64.zip"
Compress-Archive -Path "dist\AAD2027" -DestinationPath $Zip -Force

Write-Host "==> Installateur"
$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) {
    & $Iscc "/DAppVersion=$Version" "/DRoot=$Root" "packaging\windows\AAD2027.iss"
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué" }
} else {
    Write-Host "(Inno Setup absent : pas d'installateur, seulement le zip portable)"
}

Write-Host ""
Write-Host "Terminé :"
Get-ChildItem dist -File | ForEach-Object { Write-Host "  $($_.FullName)" }
