# Download an Ollama library model in 16 MB pieces with curl and install it exactly like `ollama pull`.
# Use this on networks that cut off `ollama pull` for large files (it fails with "EOF").
# Example:  powershell -ExecutionPolicy Bypass -File scripts\fetch-ollama-model.ps1 -Name qwen2.5 -Tag 7b
param([string]$Name = "qwen2.5", [string]$Tag = "7b", [int]$ChunkMB = 16)
$ErrorActionPreference = "Stop"
$models = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { "$env:USERPROFILE\.ollama\models" }
$work = Join-Path $env:TEMP "leadora-model-dl"
New-Item -ItemType Directory -Force $work, "$models\blobs" | Out-Null

$manifest = curl.exe -sS --retry 5 -H "Accept: application/vnd.docker.distribution.manifest.v2+json" "https://registry.ollama.ai/v2/library/$Name/manifests/$Tag"
$m = $manifest | ConvertFrom-Json
$layers = @($m.config) + @($m.layers)

foreach ($layer in $layers) {
    $d = $layer.digest; $hex = $d.Substring(7); $size = [int64]$layer.size
    $final = "$models\blobs\sha256-$hex"
    if (Test-Path $final) { "have $hex"; continue }
    $tmp = "$work\$hex"; $part = "$work\part.bin"
    if (-not (Test-Path $tmp)) { New-Item -ItemType File $tmp | Out-Null }
    # Resolve the signed storage URL once (valid 24 h), then fetch byte ranges. Re-running the script resumes.
    $url = curl.exe -sS -o NUL -w "%{redirect_url}" "https://registry.ollama.ai/v2/library/$Name/blobs/$d"
    if (-not $url) { $url = "https://registry.ollama.ai/v2/library/$Name/blobs/$d" }
    while ((Get-Item $tmp).Length -lt $size) {
        $start = (Get-Item $tmp).Length
        $end = [Math]::Min($start + $ChunkMB * 1MB, $size) - 1
        $ok = $false
        for ($i = 1; $i -le 30; $i++) {
            curl.exe -sS -L -r "$start-$end" --max-time 120 -o $part $url
            if ($LASTEXITCODE -eq 0 -and (Get-Item $part).Length -eq ($end - $start + 1)) { $ok = $true; break }
            "range $start-$end failed (exit $LASTEXITCODE), retry $i"; Start-Sleep 3
        }
        if (-not $ok) { throw "Giving up at byte $start. Run the script again to resume." }
        $fs = [IO.File]::Open($tmp, 'Append'); $bytes = [IO.File]::ReadAllBytes($part); $fs.Write($bytes, 0, $bytes.Length); $fs.Close()
        "{0:N0} / {1:N0} MB" -f (($end + 1) / 1MB), ($size / 1MB)
    }
    $got = (Get-FileHash $tmp -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $hex) { Remove-Item $tmp; throw "SHA-256 mismatch for $hex; the piece was removed, run again." }
    Get-ChildItem "$models\blobs" -Filter "sha256-$hex-partial*" -ErrorAction SilentlyContinue | Remove-Item -Force
    Move-Item $tmp $final
    "ok $hex"
}
$mdir = "$models\manifests\registry.ollama.ai\library\$Name"
New-Item -ItemType Directory -Force $mdir | Out-Null
[IO.File]::WriteAllText("$mdir\$Tag", ($manifest -join "`n"))
"installed $Name`:$Tag  (check with: ollama list)"
