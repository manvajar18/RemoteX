# Starts the RemoteX backend and keeps it running. Started by Task Scheduler at sign-in.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$python = Join-Path $root "venv\Scripts\python.exe"
$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$out = Join-Path $logDir "server.out.log"
$err = Join-Path $logDir "server.err.log"

# keep the logs from growing forever
foreach ($f in @($out, $err)) {
    if ((Test-Path $f) -and ((Get-Item $f).Length -gt 5MB)) {
        Move-Item $f "$f.old" -Force
    }
}

# wait up to 2 minutes for the drive and Python to be ready after sign-in
$deadline = (Get-Date).AddSeconds(120)
while (-not (Test-Path $python) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
}

while ($true) {
    Add-Content -Path $out -Value ("[{0}] starting server" -f (Get-Date -Format s))
    $p = Start-Process -FilePath $python `
        -ArgumentList "-m uvicorn main:app --host 127.0.0.1 --port 8000" `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru -Wait `
        -RedirectStandardOutput $out -RedirectStandardError $err
    Add-Content -Path $out -Value ("[{0}] server stopped (exit code {1}), restarting in 5 s" -f (Get-Date -Format s), $p.ExitCode)
    Start-Sleep -Seconds 5
}