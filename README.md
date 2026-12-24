# Control de horario de juegos

Control parental para Windows. Avisa cuando se acerca la hora límite y cierra los juegos de
una lista durante la noche. Es un servicio visible: aparece en `services.msc` como **Control
de horario de juegos**.

## Qué hace

| Noche que empieza | Juegos cerrados |
|---|---|
| Domingo a jueves | 22:00 a 06:00 |
| Viernes y sábado | 23:30 a 07:00 |

- Si hay un juego abierto, avisa 30, 10 y 2 minutos antes.
- Al llegar la hora, cierra el juego. **Se pierde lo que no se haya guardado**, y algunos
  juegos penalizan abandonar una partida.
- **Prórroga:** 15 minutos más, una vez por noche y sin contraseña. Se pide en
  <http://127.0.0.1:8765> desde 30 minutos antes del límite.
- **Pausa:** en la misma página, con la contraseña, durante 30 minutos, 1 hora o toda la
  noche. También termina si se reinicia la PC.

Solo registra cierres, prórrogas, pausas y errores. No guarda capturas, teclas ni navegación,
y no lee la memoria de los juegos.

## Instalar

Requisitos: Windows de 64 bits, una cuenta de administrador y que el menor use una cuenta
**estándar**. Con una cuenta de administrador podría desactivar el control.

1. En la PC de desarrollo, abre PowerShell en la carpeta del proyecto. Si no existe `.venv`,
   créalo con Python 3.12:

   ```powershell
   & "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]" setuptools
   ```

2. Prepara el programa:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalador\preparar.ps1
   ```

3. Si vas a instalarlo en otra PC, copia allí la carpeta `dist\ControlHorarioJuegos`. No hace
   falta instalar Python.
4. En la PC de destino, abre PowerShell **como administrador** en `ControlHorarioJuegos`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

   Te pedirá confirmar y escribir la contraseña de la pausa.

Para actualizar, repite los pasos 2 a 4. Se conservan la configuración y la contraseña.

## Administrar

Estos comandos necesitan PowerShell **como administrador**.

**Cambiar horarios o juegos**

```powershell
notepad C:\ProgramData\ControlHorarioJuegos\config.yaml
& "C:\Program Files\ControlHorarioJuegos\python\python.exe" -I -m control_horario.cli validar-config
Restart-Service ControlHorarioJuegos
```

Reinicia el servicio solo si la comprobación dice "Configuración correcta". El nombre de cada
juego es el de su ejecutable, como aparece en la pestaña Detalles del Administrador de tareas.

**Cambiar la contraseña, también si la olvidaste** (no hace falta reiniciar)

```powershell
& "C:\Program Files\ControlHorarioJuegos\python\python.exe" -I -m control_horario.cli definir-contrasena
```

**Ver el registro**

```powershell
Get-Content C:\ProgramData\ControlHorarioJuegos\control.log -Tail 20 -Encoding utf8
```

## Desinstalar

En PowerShell **como administrador**:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Program Files\ControlHorarioJuegos\desinstalar.ps1"
```

Quita el servicio, el programa, la configuración, la contraseña y el registro. Añade
`-ConservarDatos` al final para guardar los tres últimos.

## Si algo no funciona

| Problema | Qué hacer |
|---|---|
| No se cierran los juegos | Comprueba que el servicio esté "En ejecución" en `services.msc` y revisa el registro |
| El servicio no arranca | Ejecuta `validar-config` |
| La página no abre | Revisa el registro: otro programa puede estar usando el puerto. Cambia `puerto_web` |
| "Demasiados intentos" | Espera 5 minutos |
| Un juego sigue abierto | El registro indica el motivo. Algunos anti-cheat pueden impedir el cierre |

## Límites conocidos

- Solo reconoce los juegos por el nombre de su ejecutable.
- Los mensajes podrían no verse sobre un juego en pantalla completa exclusiva.
- Un administrador puede detenerlo o desinstalarlo en cualquier momento.
