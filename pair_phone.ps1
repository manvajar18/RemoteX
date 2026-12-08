# Makes a pairing code and shows it in a popup. Run on the laptop only.
Add-Type -AssemblyName System.Windows.Forms
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Show-Box($text, $icon) {
    [System.Windows.Forms.MessageBox]::Show($text, "RemoteX", "OK", $icon) | Out-Null
}

try {
    $line = Get-Content (Join-Path $root ".env") |
        Where-Object { $_ -like 'REMOTEX_ACCESS_TOKEN=*' } | Select-Object -First 1
    if (-not $line) { throw ".env has no REMOTEX_ACCESS_TOKEN line." }
    $token = ($line -split '=', 2)[1].Trim()

    $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/pairing/code" `
        -Headers @{ Authorization = "Bearer $token" } -TimeoutSec 5
}
catch {
    Show-Box ("Could not create a pairing code.`n`n" + $_.Exception.Message +
        "`n`nIs the RemoteX server running?`nStart it with:`nStart-ScheduledTask -TaskName 'RemoteX Backend'") "Error"
    exit 1
}

# Find the HTTPS address that Tailscale publishes
$address = "(run: tailscale serve status)"
try {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    $exe = if ($cmd) { $cmd.Source } else { "C:\Program Files\Tailscale\tailscale.exe" }
    $status = & $exe serve status 2>&1 | Out-String
    $m = [regex]::Match($status, 'https://[A-Za-z0-9.-]+\.ts\.net(:\d+)?')
    if ($m.Success) { $address = $m.Value }
}
catch { }

Set-Clipboard -Value $r.code
Write-Host "Pairing code: $($r.code)   Server: $address"
Show-Box ("Server:   $address`nPairing code:   $($r.code)`n`nEnter both in the RemoteX app within 5 minutes.`n" +
    "The code works once, and is copied to your clipboard.") "Information"