#Requires -RunAsAdministrator
# Instala o actualiza el servicio. Se ejecuta desde la carpeta creada por preparar.ps1.
$ErrorActionPreference = 'Stop'

$Nombre = 'ControlHorarioJuegos'
$Programa = "$env:ProgramFiles\$Nombre"
$Datos = "$env:ProgramData\$Nombre"
$Privado = "$Datos\privado"
$Config = "$Datos\config.yaml"
$Python = "$Programa\python\python.exe"

# Dueño: administradores. Control total para SYSTEM (SY) y administradores (BA).
# "P" descarta los permisos heredados. Usuarios (BU): solo lectura.
$SoloAdministradores = 'O:BAG:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)'
$LecturaParaTodos = "$SoloAdministradores(A;OICI;0x1200a9;;;BU)"

function Assert-CarpetaConfiable($Ruta) {
    # Una cuenta estándar puede crear carpetas en ProgramData: no se usa una ajena.
    if (-not (Test-Path $Ruta)) { return }
    $carpeta = Get-Item -Force $Ruta
    $dueno = $carpeta.GetAccessControl().GetOwner([Security.Principal.SecurityIdentifier]).Value
    $enlace = $carpeta.Attributes -band [IO.FileAttributes]::ReparsePoint
    if ($enlace -or $dueno -notin 'S-1-5-18', 'S-1-5-32-544') {
        throw "$Ruta ya existe y no la creó este instalador. Revísala y bórrala antes de seguir."
    }
}

function New-CarpetaProtegida($Ruta, $Permisos) {
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetSecurityDescriptorSddlForm($Permisos)
    if (Test-Path $Ruta) { [IO.Directory]::SetAccessControl($Ruta, $acl) }
    else { [IO.Directory]::CreateDirectory($Ruta, $acl) | Out-Null }
}

function Invoke-Sc {
    & "$env:SystemRoot\System32\sc.exe" @args | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "sc.exe $($args[0]) terminó con el código $LASTEXITCODE" }
}

if (-not (Test-Path "$PSScriptRoot\programa\python\python.exe")) {
    throw 'Ejecuta este instalador desde dist\ControlHorarioJuegos, creada por preparar.ps1.'
}
Assert-CarpetaConfiable $Programa
Assert-CarpetaConfiable $Datos

Write-Host "Se instalará el servicio visible '$Nombre' con inicio automático."
Write-Host "  Programa: $Programa"
Write-Host "  Datos:    $Datos"
if ((Read-Host 'Escribe SI para continuar') -ne 'SI') { Write-Host 'Cancelado.'; exit 1 }

$servicio = Get-Service $Nombre -ErrorAction SilentlyContinue
if ($servicio -and $servicio.Status -ne 'Stopped') {
    # No se usa Stop-Service: da error con la primera versión, que no avisaba al detenerse.
    $servicio.Stop()
    $servicio.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    Start-Sleep -Seconds 2  # Windows tarda un momento en soltar los archivos
}

# Programa: se reemplaza completo.
if (Test-Path $Programa) { Remove-Item -Recurse -Force $Programa }
New-CarpetaProtegida $Programa $LecturaParaTodos
Copy-Item -Recurse "$PSScriptRoot\programa\*" $Programa

# Datos: se conservan los que ya existan.
New-CarpetaProtegida $Datos $LecturaParaTodos
New-CarpetaProtegida $Privado $SoloAdministradores
if (-not (Test-Path $Config)) { Copy-Item "$PSScriptRoot\config.ejemplo.yaml" $Config }
& $Python -I -m control_horario.cli validar-config $Config
if ($LASTEXITCODE -ne 0) { throw "Corrige $Config y vuelve a ejecutar el instalador." }

if (-not (Test-Path "$Privado\contrasena.hash")) {
    Write-Host 'Define la contraseña para pausar el control (de 8 a 128 caracteres).'
    foreach ($intento in 1..3) {
        & $Python -I -m control_horario.cli definir-contrasena
        if ($LASTEXITCODE -eq 0) { break }
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Sin contraseña no se podrá pausar. El README explica cómo definirla.'
    }
}

if (-not $servicio) {
    New-Service -Name $Nombre -DisplayName 'Control de horario de juegos' -StartupType Automatic `
        -Description 'Control parental: avisa y cierra los juegos de la lista fuera del horario permitido.' `
        -BinaryPathName "`"$Python`" -I -m control_horario.adaptadores.servicio" | Out-Null
}
# Si falla, Windows lo reinicia a los 5, 30 y 60 segundos.
Invoke-Sc failure $Nombre reset= 86400 actions= restart/5000/restart/30000/restart/60000

Start-Service $Nombre
Start-Sleep -Seconds 3
if ((Get-Service $Nombre).Status -ne 'Running') {
    throw "El servicio no quedó en marcha. Revisa $Datos\control.log"
}
Write-Host 'Instalado y en marcha. La página local está en http://127.0.0.1:8765,'
Write-Host 'salvo que hayas cambiado puerto_web.'
