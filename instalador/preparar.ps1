# Reúne el programa en dist\ControlHorarioJuegos, listo para instalar o llevar en un USB.
# No necesita administrador y no cambia nada fuera de esta carpeta.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Version = '3.12.10'
$Sha256 = '4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3'
$Raiz = Split-Path $PSScriptRoot
$Python = "$Raiz\.venv\Scripts\python.exe"
$Zip = "$Raiz\dist\descargas\python-$Version-embed-amd64.zip"
$Salida = "$Raiz\dist\ControlHorarioJuegos"
$Programa = "$Salida\programa"
$Paquetes = "$Programa\python\Lib\site-packages"

function Invoke-Pip {
    & $Python -m pip @args --quiet --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { throw "pip terminó con el código $LASTEXITCODE" }
}

if (-not (Test-Path $Python)) { throw "Falta $Python. Prepara antes el entorno (ver README)." }
if (-not (Test-Path $Zip)) {
    New-Item -ItemType Directory -Force (Split-Path $Zip) | Out-Null
    $url = "https://www.python.org/ftp/python/$Version/$(Split-Path $Zip -Leaf)"
    Invoke-WebRequest -UseBasicParsing $url -OutFile $Zip
}
if ((Get-FileHash $Zip -Algorithm SHA256).Hash -ne $Sha256) {
    throw "El archivo $Zip no coincide con el SHA-256 esperado. Bórralo e inténtalo de nuevo."
}

if (Test-Path $Salida) { Remove-Item -Recurse -Force $Salida }
Expand-Archive $Zip "$Programa\python"
# "import site" activa Lib\site-packages, que pywin32 necesita para encontrar sus DLL.
Set-Content "$Programa\python\python312._pth" -Encoding ascii -Value @(
    'python312.zip', '.', 'Lib\site-packages', 'import site')

Invoke-Pip install --no-deps --only-binary ':all:' --target $Paquetes -r "$PSScriptRoot\requisitos.txt"
Invoke-Pip install --no-deps --no-build-isolation --target $Paquetes $Raiz
# Restos de la construcción del paquete.
foreach ($resto in "$Raiz\build", "$Raiz\src\control_horario_juegos.egg-info") {
    if (Test-Path $resto) { Remove-Item -Recurse -Force $resto }
}

Copy-Item "$PSScriptRoot\desinstalar.ps1", "$Raiz\README.md" $Programa
Copy-Item "$PSScriptRoot\instalar.ps1", "$Raiz\config\config.ejemplo.yaml" $Salida

& "$Programa\python\python.exe" -I -m control_horario.cli validar-config "$Salida\config.ejemplo.yaml"
if ($LASTEXITCODE -ne 0) { throw 'El programa preparado no funciona.' }
Write-Host "Listo: $Salida"
