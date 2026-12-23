#Requires -Version 5.1
# Panel con dos botones para levantar y bajar el servicio Balancea.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$pidFile = Join-Path $root "instance\service.pid"
$logFile = Join-Path $root "instance\service.log"
$url = "http://127.0.0.1:5000"

function Get-ServicePid {
    if (-not (Test-Path $pidFile)) { return $null }
    $id = [int](Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) { return $id }
    Remove-Item $pidFile -ErrorAction SilentlyContinue
    return $null
}

function Test-PortOpen {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect("127.0.0.1", 5000)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Start-App {
    if (Get-ServicePid) { return "El servicio ya esta levantado." }
    if (Test-PortOpen) { return "El puerto 5000 ya esta en uso por otro proceso." }
    if (-not (Test-Path $python)) {
        Push-Location $root
        try {
            py -3 -m venv .venv
            & $python -m pip install -r requirements.txt | Out-Null
        } finally {
            Pop-Location
        }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $pidFile) | Out-Null
    $proc = Start-Process -FilePath $python -ArgumentList "app.py" -WorkingDirectory $root `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $logFile -RedirectStandardError "$logFile.err"
    $proc.Id | Set-Content $pidFile
    return "Servicio levantado en $url (PID $($proc.Id))."
}

function Stop-ServiceApp {
    $id = Get-ServicePid
    if (-not $id) { return "El servicio no esta levantado." }
    # /T incluye el proceso hijo que crea el reloader de Flask en modo debug.
    & taskkill.exe /PID $id /T /F | Out-Null
    Remove-Item $pidFile -ErrorAction SilentlyContinue
    return "Servicio detenido."
}

function Update-Status {
    if (Get-ServicePid) {
        $status.Text = "Estado: EN EJECUCION  ($url)"
        $status.ForeColor = [System.Drawing.Color]::DarkGreen
    } else {
        $status.Text = "Estado: DETENIDO"
        $status.ForeColor = [System.Drawing.Color]::DarkRed
    }
}

$form = New-Object System.Windows.Forms.Form
$form.Text = "Balancea - Servicio"
$form.Size = New-Object System.Drawing.Size(380, 190)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false

$status = New-Object System.Windows.Forms.Label
$status.Location = New-Object System.Drawing.Point(20, 15)
$status.Size = New-Object System.Drawing.Size(330, 24)
$status.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)

$btnStart = New-Object System.Windows.Forms.Button
$btnStart.Text = "Levantar servicio"
$btnStart.Location = New-Object System.Drawing.Point(20, 55)
$btnStart.Size = New-Object System.Drawing.Size(160, 45)
$btnStart.BackColor = [System.Drawing.Color]::MediumSeaGreen

$btnStop = New-Object System.Windows.Forms.Button
$btnStop.Text = "Bajar servicio"
$btnStop.Location = New-Object System.Drawing.Point(190, 55)
$btnStop.Size = New-Object System.Drawing.Size(160, 45)
$btnStop.BackColor = [System.Drawing.Color]::IndianRed

$message = New-Object System.Windows.Forms.Label
$message.Location = New-Object System.Drawing.Point(20, 115)
$message.Size = New-Object System.Drawing.Size(330, 36)

$btnStart.Add_Click({
    $btnStart.Enabled = $false
    $message.Text = "Iniciando..."
    $form.Refresh()
    $message.Text = Start-App
    $btnStart.Enabled = $true
    Update-Status
})
$btnStop.Add_Click({
    $message.Text = Stop-ServiceApp
    Update-Status
})

$form.Controls.AddRange(@($status, $btnStart, $btnStop, $message))
Update-Status
[void]$form.ShowDialog()
