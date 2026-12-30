# Downloads the library books (.zim files) listed in sources\libraries.csv from download.kiwix.org.
#
#   get-libraries.ps1 -List                   show what would be downloaded, and the sizes
#   get-libraries.ps1 -Set essential          about 15 GB: medicine, water, food, farming, repair
#   get-libraries.ps1 -Set standard           about 58 GB: the above plus textbooks, Army manuals, iFixit and more
#   get-libraries.ps1 -Set full               about 518 GB: the above plus Wikipedia, Survivor Library and Project Gutenberg
#   get-libraries.ps1 -Only wikipedia         one book, by any part of its name
#
# - It gets the newest edition of each book, in the order of the list.
# - A book you already have is skipped, so it is safe to run again.
# - A download that stops part way resumes where it left off, now or next time.
# - It skips any book that would leave the drive with under 20 GB free.
param(
  [ValidateSet('essential', 'standard', 'full')][string]$Set = 'essential',
  [string]$Only = '',
  [switch]$List,
  [string]$Dest = (Split-Path $PSScriptRoot -Parent),
  [string]$Base = 'https://download.kiwix.org/zim'
)
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$KeepFreeGB = 20
$log = Join-Path $PSScriptRoot 'download.log'
if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) { Write-Error 'curl.exe is missing. It comes with Windows 10 and 11; please update Windows.'; exit 1 }

function Say($t) { Write-Host $t; "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $t" | Out-File -LiteralPath $log -Append -Encoding utf8 }
function FreeGB { [IO.DriveInfo]::new([IO.Path]::GetPathRoot((Resolve-Path -LiteralPath $Dest).Path)).AvailableFreeSpace / 1GB }
function SizeOf($p) { if (Test-Path -LiteralPath $p) { (Get-Item -LiteralPath $p).Length } else { 0 } }

$rank = @{ essential = 0; standard = 1; full = 2 }
$rows = @(Import-Csv (Join-Path $PSScriptRoot 'sources\libraries.csv') | Where-Object {
  if ($Only) { $_.prefix -like "*$Only*" } else { $rank[$_.set] -le $rank[$Set] } })
if (-not $rows) { Write-Error "Nothing in libraries.csv matches '$Only'."; exit 1 }

if ($List) {
  $rows | Format-Table @{ n = 'Book'; e = { $_.prefix } }, @{ n = 'GB'; e = { $_.approx_gb }; a = 'right' }, @{ n = 'What it is'; e = { $_.what_it_is } } -AutoSize | Out-String -Width 170 | Write-Host
  $books = ($rows | Measure-Object approx_gb -Sum).Sum; $index = ($rows | Measure-Object index_gb -Sum).Sum
  Write-Host ("{0} books, about {1:N0} GB, plus about {2:N0} GB for the search index. This drive has {3:N0} GB free." -f $rows.Count, $books, $index, (FreeGB))
  exit 0
}

$ok = 0; $have = 0; $failed = @(); $listings = @{}; $n = 0
foreach ($r in $rows) {
  $n++
  $pattern = '^' + [regex]::Escape($r.prefix) + '_(\d{4}-\d{2}[a-z]?)\.zim$'
  if (Get-ChildItem -LiteralPath $Dest -Recurse -File -Filter "$($r.prefix)_*.zim" -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $pattern }) { $have++; continue }

  # The newest edition
  if (-not $listings.ContainsKey($r.kiwix_folder)) {
    try { $listings[$r.kiwix_folder] = (Invoke-WebRequest -Uri "$Base/$($r.kiwix_folder)/" -UseBasicParsing -TimeoutSec 120).Content }
    catch { Say "Could not read the list of books at $Base/$($r.kiwix_folder)/: $($_.Exception.Message)"; $listings[$r.kiwix_folder] = '' }
  }
  $names = @([regex]::Matches($listings[$r.kiwix_folder], 'href="([^"/?]+\.zim)"') | ForEach-Object { $_.Groups[1].Value } | Where-Object { $_ -match $pattern } | Sort-Object -Unique)
  if (-not $names) { Say "NOT FOUND  $($r.prefix)"; $failed += "$($r.prefix) (not found on the server)"; continue }
  $file = $names[-1]
  $url = "$Base/$($r.kiwix_folder)/$file"
  $part = Join-Path $Dest "$file.part"

  # Its exact size, and whether there is room
  $size = 0
  for ($i = 0; $i -lt 3 -and $size -lt 1; $i++) {
    $m = & curl.exe -sIL --fail --max-time 60 $url | Select-String '^content-length:\s*(\d+)' | Select-Object -Last 1
    if ($m) { $size = [int64]$m.Matches[0].Groups[1].Value } else { Start-Sleep 5 }
  }
  if ($size -lt 1) { Say "NO ANSWER  $file"; $failed += "$file (the server did not answer)"; continue }
  if ((FreeGB) - ($size - (SizeOf $part)) / 1GB -lt $KeepFreeGB) {
    Say "NO ROOM  $file needs $([math]::Round($size / 1GB, 1)) GB and would leave under $KeepFreeGB GB free"; $failed += "$file (not enough room)"; continue
  }

  Say "[$n/$($rows.Count)] $file, $([math]::Round($size / 1GB, 2)) GB: $($r.what_it_is)"
  # Keep going while it makes progress; give up after ten tries in a row that add nothing
  $stuck = 0
  while ((SizeOf $part) -lt $size -and $stuck -lt 10) {
    $before = SizeOf $part
    & curl.exe -L --fail --connect-timeout 30 --speed-limit 1000 --speed-time 60 -C - -o $part $url
    if ((SizeOf $part) -gt $before) { $stuck = 0 } else { $stuck++ }
    if ((SizeOf $part) -lt $size) { Start-Sleep ([math]::Min(60, 5 + 10 * $stuck)) }
  }
  if ((SizeOf $part) -lt $size) { Say "STOPPED  $file. Run this again to resume."; $failed += "$file (stopped; run again to resume)"; continue }

  # A real .zim file starts with the bytes 5A 49 4D 04, and the server lists a checksum for most
  $fs = [IO.File]::OpenRead($part); $b = New-Object byte[] 4; [void]$fs.Read($b, 0, 4); $fs.Close()
  $bad = if ([BitConverter]::ToString($b) -ne '5A-49-4D-04') { 'it is not a .zim file' } elseif ((SizeOf $part) -ne $size) { 'it is the wrong size' }
  if (-not $bad) {
    $want = (& curl.exe -sL --fail --max-time 60 "$url.sha256" | Select-Object -First 1) -split '\s+' | Select-Object -First 1
    if ($want -match '^[0-9a-fA-F]{64}$') {
      Write-Host '  Checking the file for damage...'
      if ((Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -ne $want) { $bad = 'its checksum does not match' }
    }
  }
  if ($bad) {
    Remove-Item -LiteralPath $part -Force   # only the damaged download this script just made
    Say "DAMAGED  ${file}: $bad. Deleted the download; run this again."; $failed += "$file ($bad)"; continue
  }
  Rename-Item -LiteralPath $part -NewName $file
  $ok++; Say "OK  $file"
}
Say "Downloaded $ok, already had $have, problems $($failed.Count)."
$failed | ForEach-Object { Write-Host "  $_" }
if ($failed) { exit 1 }
exit 0
