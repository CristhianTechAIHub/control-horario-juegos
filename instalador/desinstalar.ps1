#Requires -RunAsAdministrator
# Quita el servicio, el programa y los datos: configuración, contraseña y log.
param([switch]$ConservarDatos)
$ErrorActionPreference = 'Stop'

$Nombre = 'ControlHorarioJuegos'
$Carpetas = @("$env:ProgramFiles\$Nombre")
if (-not $ConservarDatos) { $Carpetas += "$env:ProgramData\$Nombre" }

Write-Host "Se quitará el servicio '$Nombre' y se borrará:"
$Carpetas | ForEach-Object { Write-Host "  $_" }
if ((Read-Host 'Escribe SI para continuar') -ne 'SI') { Write-Host 'Cancelado.'; exit 1 }

$servicio = Get-Service $Nombre -ErrorAction SilentlyContinue
if ($servicio) {
    if ($servicio.Status -ne 'Stopped') {
        Stop-Service $Nombre
        $servicio.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    }
    & "$env:SystemRoot\System32\sc.exe" delete $Nombre | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "No se pudo quitar el servicio (código $LASTEXITCODE)." }
}

Set-Location $env:SystemRoot  # para no bloquear la carpeta que se va a borrar
Start-Sleep -Seconds 2        # Windows tarda un momento en soltar los archivos
foreach ($carpeta in $Carpetas) {
    if (-not (Test-Path $carpeta)) { continue }
    if ((Get-Item -Force $carpeta).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "$carpeta es un enlace a otra carpeta. Revísalo a mano; no se borró."
    }
    Remove-Item -Recurse -Force $carpeta
}
Write-Host 'Desinstalado.'
