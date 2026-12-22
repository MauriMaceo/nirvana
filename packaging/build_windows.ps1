#//Build local de Nirvana para Windows: onedir + instalador Inno Setup//
param([switch]$RequireInno)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Dist = Join-Path $Root "dist\windows"

#//Regenera iconos antes de congelar: el exe y el instalador usan nirvana.ico//
& $Py (Join-Path $Root "packaging\icons\build.py")
if ($LASTEXITCODE -ne 0) { exit 1 }

& $Py -m PyInstaller --noconfirm --clean `
  --distpath $Dist --workpath (Join-Path $Root "build_pyinstaller\windows") `
  (Join-Path $Root "packaging\win\nirvana.spec")
if ($LASTEXITCODE -ne 0) { exit 1 }

#//La copia raiz de onnxruntime.dll NO se retira aqui: validar antes en T10//
Write-Host "onedir listo en $Dist\Nirvana"

#//Inno Setup: compila el instalador solo si ISCC esta disponible//
$IscCandidates = @(
  (Get-Command "ISCC.exe" -ErrorAction SilentlyContinue).Source,
  (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
  (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
) | Where-Object { $_ }
$Isc = $IscCandidates | Select-Object -First 1
if (-not $Isc) {
  if ($RequireInno) {
    Write-Error "Inno Setup requerido (-RequireInno) y no encontrado: instala Inno Setup 6 con ISCC.exe en el PATH."
    exit 1
  }
  Write-Warning "Inno Setup no encontrado: instala Inno Setup 6 o anade ISCC.exe al PATH. Esta pasada termina sin generar el instalador."
  exit 0
}

#//Version leida de pyproject.toml e inyectada en el .iss como /DAppVersion//
$PyProject = Get-Content (Join-Path $Root "pyproject.toml") -Raw
if ($PyProject -match 'version\s*=\s*"([^"]+)"') {
  $Version = $Matches[1]
} else {
  $Version = "0.1.0"
}
& $Isc "/DAppVersion=$Version" (Join-Path $Root "packaging\win\nirvana.iss")
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "instalador listo en $Dist"
