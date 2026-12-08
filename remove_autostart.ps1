Stop-ScheduledTask -TaskName "RemoteX Backend" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "RemoteX Backend" -Confirm:$false
Write-Host "Auto start removed."