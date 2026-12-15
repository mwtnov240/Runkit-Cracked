param(
    [string]$Python = "C:\Users\mt\AppData\Local\Programs\Python\Python314\python.exe",
    [switch]$RegenerateVip
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$crack = Join-Path $root "crack"
$site = Join-Path $crack "vip_site\site.json"
$py = $Python
if (-not (Test-Path $py)) { throw "Python 3.14 not found: $py (pass -Python <path>)" }

Push-Location $crack
try {
    if ($RegenerateVip) {
        & $py (Join-Path $crack "build_vip_from_free.py") `
            --zip (Join-Path $root "_analysis\realbuild\latest_build.zip") `
            --mods (Join-Path $crack "vipmods") `
            --out (Join-Path $crack "vip_site")
        if ($LASTEXITCODE -ne 0) { throw "build_vip_from_free.py failed" }
    }
    & $py (Join-Path $crack "patch_loader.py") `
        --src (Join-Path $root "RUNKITLoader.exe") `
        --out (Join-Path $root "RUNKITLoader.cracked.exe") `
        --vip-site $site
    if ($LASTEXITCODE -ne 0) { throw "patch_loader.py failed" }
} finally {
    Pop-Location
}
Get-FileHash (Join-Path $root "RUNKITLoader.cracked.exe") -Algorithm SHA256 | Format-List
