# Control de horario de juegos

Control parental para Windows. Avisa cuando se acerca la hora límite y cierra los programas de
una lista durante la noche. Es un servicio visible: aparece en `services.msc` como **Control
de horario de juegos**.

- [Qué hace](#qué-hace)
- [Requisitos](#requisitos)
- [Instalación](#instalación)
- [Modificación de parámetros](#modificación-de-parámetros)
- [Desinstalación](#desinstalación)
- [Si algo no funciona](#si-algo-no-funciona)

## Qué hace

Horario inicial, que se puede cambiar:

| Noche que empieza | Programas cerrados |
|---|---|
| Domingo a jueves | 22:00 a 06:00 |
| Viernes y sábado | 23:30 a 07:00 |

- **Avisos:** 30, 10 y 2 minutos antes, si hay un programa de la lista abierto.
- **Cierre:** al llegar la hora, cierra el programa. **Se pierde lo que no se haya guardado**,
  y algunos juegos penalizan abandonar una partida.
- **Página local:** <http://127.0.0.1:8765>, solo desde la misma PC.

| En la página | Contraseña | Efecto |
|---|---|---|
| Prórroga | No | 15 minutos más, una vez por noche, desde 30 minutos antes del límite |
| Pausa | Sí | No cierra nada durante 30 minutos, 1 hora o toda la noche. Termina si se reinicia la PC |
| Ajustes | Sí | Cambia las horas y la lista de programas |

Solo registra cierres, prórrogas, pausas y errores. No guarda capturas, teclas ni navegación,
y no lee la memoria de los juegos.

## Requisitos

En la PC donde se instala:

- Windows 10 u 11 de 64 bits.
- Una cuenta de administrador para instalar y desinstalar.
- Que el menor use una cuenta **estándar**. Con una de administrador podría desactivarlo.
- No hace falta instalar Python: el paquete incluye el suyo.

Para preparar el paquete, en la PC de desarrollo:

- Python 3.12 de 64 bits.
- Conexión a Internet.

## Instalación

### 1. Preparar el paquete

En PowerShell, sin administrador, dentro de la carpeta del proyecto. Solo la primera vez, crea
el entorno:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" setuptools
```

Después, prepara el paquete:

```powershell
powershell -ExecutionPolicy Bypass -File .\instalador\preparar.ps1
```

El resultado queda en `dist\ControlHorarioJuegos`. Para instalarlo en otra PC, copia allí esa
carpeta, por ejemplo con un USB.

### 2. Instalar

1. Abre PowerShell **como administrador** en la carpeta `ControlHorarioJuegos`.
2. Ejecuta:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

3. Escribe `SI` para confirmar.
4. Escribe dos veces la contraseña, de 8 a 128 caracteres. No se ve nada mientras escribes.
5. Espera el mensaje `Instalado y en marcha`.

### 3. Comprobar

Abre <http://127.0.0.1:8765>. Debe mostrar las horas en que se cierran los programas.

### Actualizar a una versión nueva

Repite los pasos 1 y 2. Se conservan los ajustes y la contraseña.

## Modificación de parámetros

### Horas y programas, desde la página

1. Abre <http://127.0.0.1:8765/ajustes>.
2. Cambia las horas o la lista, con un programa por línea.
3. Escribe la contraseña y pulsa **Guardar cambios**.

Se aplica en unos segundos, sin reiniciar. Si hay un error, la página lo explica y no guarda
nada. Si ya es hora restringida, los programas de la lista que estén abiertos se cerrarán.

**Horas**

- El rango debe cruzar la medianoche. Para empezar a las 00:00, usa `23:59`.
- El día es el de la noche en que empieza: el sábado a las 00:30 rige el horario del viernes.

**Programas**

- Escribe el nombre exacto del ejecutable. Para verlo, abre el programa y mira en
  **Administrador de tareas > Detalles**.
- Algunos juegos usan un programa para el menú y otro para la partida. En League of Legends,
  añade también `LeagueClient.exe` y `LeagueClientUx.exe`: así se avisa y se cierra antes de
  entrar en una partida nueva.
- No se aceptan programas esenciales de Windows, como `explorer.exe`.

### Contraseña

En PowerShell **como administrador**. Sirve también si la olvidaste y no hace falta reiniciar:

```powershell
& "C:\Program Files\ControlHorarioJuegos\python\python.exe" -I -m control_horario.cli definir-contrasena
```

### Otros parámetros, desde el archivo

| Parámetro | Qué es | Valor inicial |
|---|---|---|
| `avisos_min` | Minutos de antelación de cada aviso | `[30, 10, 2]` |
| `prorroga_min` | Minutos de la prórroga | `15` |
| `intervalo_seg` | Segundos entre revisiones, de 1 a 60 | `20` |
| `puerto_web` | Puerto de la página local | `8765` |
| `zona_horaria` | Zona horaria, aunque se cambie la de Windows | `America/Lima` |

1. En PowerShell **como administrador**, abre el archivo, haz el cambio y guarda:

   ```powershell
   notepad C:\ProgramData\ControlHorarioJuegos\config.yaml
   ```

2. Compruébalo:

   ```powershell
   & "C:\Program Files\ControlHorarioJuegos\python\python.exe" -I -m control_horario.cli validar-config
   ```

3. Solo si dice `Configuración correcta.`, aplícalo. Con un error, el servicio no arrancaría:

   ```powershell
   Restart-Service ControlHorarioJuegos
   ```

## Desinstalación

1. Abre PowerShell **como administrador** y ejecuta:

   ```powershell
   powershell -ExecutionPolicy Bypass -File "C:\Program Files\ControlHorarioJuegos\desinstalar.ps1"
   ```

2. Escribe `SI` para confirmar y espera el mensaje `Desinstalado.`

Quita el servicio, el programa, los ajustes, la contraseña y el registro. Para conservar los
ajustes, la contraseña y el registro, añade `-ConservarDatos` al final del comando.

## Si algo no funciona

Para ver el registro:

```powershell
Get-Content C:\ProgramData\ControlHorarioJuegos\control.log -Tail 20 -Encoding utf8
```

| Problema | Qué hacer |
|---|---|
| La página no abre | Mira en `services.msc` si el servicio está "En ejecución". Si lo está, revisa el registro: otro programa puede usar el puerto |
| El servicio no arranca | Ejecuta `validar-config`, corrige `config.yaml` y usa `Start-Service ControlHorarioJuegos` |
| Un programa no se cierra | Comprueba su nombre exacto en Ajustes. Si es correcto, el registro indica el motivo |
| "Demasiados intentos" | Espera 5 minutos |
| "El formulario venció" | Vuelve a abrir la página |

## Límites conocidos

- Solo reconoce los programas por el nombre de su ejecutable.
- Los mensajes podrían no verse sobre un juego en pantalla completa exclusiva.
- Un administrador puede detenerlo o desinstalarlo en cualquier momento.
