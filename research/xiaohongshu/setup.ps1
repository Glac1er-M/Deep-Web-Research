param([switch]$Rebuild, [string]$Python = "python")
$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT" -or -not [Environment]::Is64BitOperatingSystem) {
    throw "The live Xiaohongshu reader requires Windows x64."
}
$base = Join-Path $env:LOCALAPPDATA 'JobFinderXHS'
$worker = Join-Path $base 'xhs-skill-reader.exe'
if (-not (Test-Path -LiteralPath "$env:ProgramFiles\Google\Chrome\Application\chrome.exe")) {
    throw "Install 64-bit Google Chrome under Program Files before setup."
}
& $Python -B -c "import sys; sys.exit(sys.version_info < (3, 12))"
if ($LASTEXITCODE) { throw "Python 3.12 or later is required." }
if ($Rebuild -or -not (Test-Path -LiteralPath $worker)) {
    & $Python -X utf8 -B "$PSScriptRoot\build_reader.py"
    if ($LASTEXITCODE) { throw "Reader build failed." }
}
Write-Output "Ready. From the repository root run: python -X utf8 -B -m research.xiaohongshu.reader status"
