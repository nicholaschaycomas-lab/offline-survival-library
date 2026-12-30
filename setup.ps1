# Sets up the programs the library needs: Python, Ollama and its two AI models, and the Kiwix reader.
# It does not download the books; _library\get-libraries.ps1 does that.
#
#   setup.ps1                 online: download, install, and keep the installers in Recovery Kit
#   setup.ps1 -NoAI           search and Kiwix only, no Ollama and no AI models
#   setup.ps1 -ModelsHere     keep the AI models inside this folder, so that a copy of it holds everything.
#                             This changes where Ollama looks for ALL its models (the OLLAMA_MODELS setting).
#   setup.ps1 -Offline        with no internet, from what an earlier run kept in Recovery Kit
#
# Safe to run more than once: it skips what already works. It deletes nothing except its own failed downloads.
param([switch]$NoAI, [switch]$ModelsHere, [switch]$Offline)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$root = $PSScriptRoot
$kit = Join-Path $root 'Recovery Kit'
$ai = Join-Path $root '_ai'
$venv = Join-Path $ai '.venv'
$vpy = Join-Path $venv 'Scripts\python.exe'
$packages = Join-Path $kit 'packages'
$requirements = Join-Path $ai 'requirements.txt'
$ownModels = Join-Path $ai 'ollama-models'
$PythonUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
$PythonFile = 'python-3.12.10-amd64.exe'
$OllamaUrl = 'https://ollama.com/download/OllamaSetup.exe'
$KiwixUrl = 'https://download.kiwix.org/release/kiwix-desktop/'
$Models = 'qwen3.5:4b', 'gemma4:e2b-it-qat'

function Say($t) { Write-Host ''; Write-Host $t -ForegroundColor Cyan }

function Get-Installer($url, $file, $signer) {
  # Downloads an installer into Recovery Kit unless it is there, and checks who signed it before it is ever run.
  $path = Join-Path $kit $file
  if (-not (Test-Path -LiteralPath $path)) {
    if ($Offline) { throw "$file is not in the Recovery Kit folder, so this cannot be done offline." }
    Write-Host "Downloading $file from $url"
    & curl.exe -L --fail --retry 5 -C - -o "$path.part" $url
    if ($LASTEXITCODE -ne 0) { throw "$file did not download. Run this again to resume." }
    Rename-Item -LiteralPath "$path.part" -NewName $file
  }
  $s = Get-AuthenticodeSignature -LiteralPath $path
  if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notlike "*$signer*") {
    throw "$file is not signed by $signer ($($s.Status)). It was not run. Delete it from Recovery Kit and run this again."
  }
  return $path
}

New-Item -ItemType Directory -Force -Path $kit, $packages | Out-Null

Say 'Python 3.12'
$own = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$py = $own
if (-not (Test-Path $py) -and (Get-Command py.exe -ErrorAction SilentlyContinue)) {
  foreach ($line in (& py.exe -0p)) { if ($line -match '3\.12' -and $line -match '([A-Za-z]:\\.+python\.exe)') { $py = $Matches[1]; break } }
}
if (Test-Path $py) { Write-Host "Already installed: $py" }
else {
  $installer = Get-Installer $PythonUrl $PythonFile 'Python Software Foundation'
  Write-Host 'Installing Python for this Windows user...'
  Start-Process $installer -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=0', 'Include_test=0' -Wait
  $py = $own
  if (-not (Test-Path $py)) { throw "Python did not install. Double-click $installer, install it by hand, then run this again." }
}
if (-not $Offline) { [void](Get-Installer $PythonUrl $PythonFile 'Python Software Foundation') }   # kept for a rebuild without internet

Say 'The Python packages'
$test = "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ('pydantic_ai', 'openai', 'lxml', 'zstandard', 'pymupdf')))"
$works = $false
if (Test-Path $vpy) { try { & $vpy -c $test; $works = $LASTEXITCODE -eq 0 } catch { } }
if ($works) { Write-Host 'Already set up.' }
else {
  if (-not $Offline) {
    & $py -m pip download --disable-pip-version-check -q --only-binary=:all: -d $packages -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'The packages did not download. Check the internet connection and run this again.' }
  }
  if (Test-Path $venv) {
    $old = ".venv-old-$(Get-Date -Format yyyyMMdd-HHmmss)"
    Rename-Item -LiteralPath $venv -NewName $old
    Write-Host "The earlier setup did not work on this computer. It was renamed to $old."
  }
  & $py -m venv $venv
  & $vpy -m pip install --disable-pip-version-check -q --no-index --find-links $packages -r $requirements
  if ($LASTEXITCODE -ne 0) { throw 'The packages did not install.' }
  & $vpy -c $test
  if ($LASTEXITCODE -ne 0) { throw 'The packages installed but do not load.' }
  Write-Host 'Done.'
}

if (-not $NoAI) {
  Say 'Ollama (runs the AI)'
  $ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
  if (-not (Test-Path $ollama)) {
    $found = Get-Command ollama.exe -ErrorAction SilentlyContinue
    if ($found) { $ollama = $found.Source }
  }
  if (Test-Path $ollama) { Write-Host "Already installed: $ollama" }
  else {
    $installer = Get-Installer $OllamaUrl 'OllamaSetup.exe' 'Ollama'
    Write-Host 'Installing Ollama. This takes a few minutes...'
    Start-Process $installer -ArgumentList '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES' -Wait
    if (-not (Test-Path $ollama)) { throw "Ollama did not install. Double-click $installer, install it by hand, then run this again." }
  }
  if (-not $Offline) { [void](Get-Installer $OllamaUrl 'OllamaSetup.exe' 'Ollama') }

  if ($ModelsHere -or ($Offline -and (Test-Path $ownModels))) {
    New-Item -ItemType Directory -Force -Path $ownModels | Out-Null
    if ([Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User') -ne $ownModels) {
      [Environment]::SetEnvironmentVariable('OLLAMA_MODELS', $ownModels, 'User')
      Write-Host "Ollama now keeps its models in $ownModels. If the Ollama app has its own model location set, change it there too."
      Get-Process 'ollama*' -ErrorAction SilentlyContinue | Stop-Process -Force   # it reads the setting only when it starts
      Start-Sleep 2
    }
    $env:OLLAMA_MODELS = $ownModels
  }
  $names = $null
  for ($i = 0; $i -lt 15 -and $null -eq $names; $i++) {
    try { $names = @((Invoke-RestMethod http://127.0.0.1:11434/api/tags -TimeoutSec 5).models | ForEach-Object { $_.name }) }
    catch {
      if ($i -eq 0) { Start-Process $ollama -ArgumentList 'serve' -WindowStyle Hidden }
      Start-Sleep 2
    }
  }
  if ($null -eq $names) { throw 'Ollama did not start. Open the Ollama app from the Start menu, then run this again.' }
  foreach ($m in $Models) {
    if ($names -contains $m) { Write-Host "Model $m is ready." }
    elseif ($Offline) { Write-Warning "The AI model $m is not on this computer, and getting it needs the internet." }
    else {
      Write-Host "Downloading the AI model $m (3 to 5 GB)..."
      & $ollama pull $m
      if ($LASTEXITCODE -ne 0) { throw "The model $m did not download. Run this again to resume." }
    }
  }
}

Say 'Kiwix (opens the books with their pictures)'
$kiwix = Join-Path $root 'Kiwix'
if (Get-ChildItem -LiteralPath $kiwix -Recurse -Filter 'kiwix-desktop.exe' -ErrorAction SilentlyContinue) { Write-Host 'Already here.' }
elseif ($Offline) { Write-Warning 'Kiwix is not in this folder. The PDF files and the searches work without it.' }
else {
  $page = (Invoke-WebRequest -Uri $KiwixUrl -UseBasicParsing -TimeoutSec 120).Content
  $zip = [regex]::Matches($page, 'href="(kiwix-desktop_windows_x64_(\d+)\.(\d+)\.(\d+)(?:-(\d+))?\.zip)"') |
    Sort-Object { [version]('{0}.{1}.{2}.{3}' -f $_.Groups[2].Value, $_.Groups[3].Value, $_.Groups[4].Value, ('0' + $_.Groups[5].Value)) } |
    Select-Object -Last 1 | ForEach-Object { $_.Groups[1].Value }
  if (-not $zip) { throw "No Windows version of Kiwix was found at $KiwixUrl" }
  $path = Join-Path $kit $zip
  Write-Host "Downloading $zip"
  & curl.exe -L --fail --retry 5 -o $path "$KiwixUrl$zip"
  if ($LASTEXITCODE -ne 0) { throw 'Kiwix did not download. Run this again.' }
  $want = ((& curl.exe -sL --fail "$KiwixUrl$zip.md5") -split '\s+')[0]
  if ($want -match '^[0-9a-fA-F]{32}$' -and (Get-FileHash -LiteralPath $path -Algorithm MD5).Hash -ne $want) {
    Remove-Item -LiteralPath $path -Force
    throw 'The Kiwix download was damaged and was deleted. Run this again.'
  }
  Expand-Archive -LiteralPath $path -DestinationPath $kiwix
}

Say 'The guide and the checked answers'
& $vpy -X utf8 (Join-Path $root '_library\make_pages.py')
& $vpy -X utf8 (Join-Path $root '_library\build_contradictions.py')

Write-Host ''
Write-Host 'The programs are ready.' -ForegroundColor Green
if (-not $Offline) { Write-Host 'Next: get the books. See docs\SETUP.md, step 3.' }
exit 0
