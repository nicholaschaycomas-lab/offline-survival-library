# Downloads the PDF books listed in sources\pdfs.csv from their publishers, straight into their folders.
# Files already there are skipped, so it is safe to run again.
# The PDFs are for your own personal use. Some may not be passed on: see license_or_use in pdfs.csv.
param([string]$Dest = (Split-Path $PSScriptRoot -Parent), [string]$List = (Join-Path $PSScriptRoot 'sources\pdfs.csv'))
$ErrorActionPreference = 'Continue'
$ok = 0; $have = 0; $failed = @()
foreach ($r in Import-Csv $List) {
  $dir = Join-Path $Dest ($r.folder -replace '/', '\')
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $out = Join-Path $dir $r.file; $temp = "$out.tmp"
  if (Test-Path -LiteralPath $out) { $have++; continue }
  Write-Host $r.file
  & curl.exe -sSL --fail --retry 3 --connect-timeout 30 --max-time 900 -A 'Mozilla/5.0' -o $temp $r.url
  $isPdf = $false
  if (Test-Path -LiteralPath $temp) {
    $fs = [IO.File]::OpenRead($temp); $b = New-Object byte[] 4; [void]$fs.Read($b, 0, 4); $fs.Close()
    $isPdf = [Text.Encoding]::ASCII.GetString($b) -eq '%PDF'
  }
  if ($isPdf) { Rename-Item -LiteralPath $temp -NewName $r.file; $ok++ }
  else { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force }; $failed += $r }
}
Write-Host "Downloaded $ok, already had $have, failed $($failed.Count)."
if ($failed) {
  Write-Host 'Run this again for the ones that failed. If one keeps failing, open its link in a web browser and save it under this name:'
  $failed | ForEach-Object { Write-Host "  $($_.folder)\$($_.file)"; Write-Host "      $($_.url)" }
  exit 1
}
exit 0
