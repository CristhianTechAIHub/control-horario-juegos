# Control de horario de juegos

Control parental visible para Windows. El menor usa una cuenta estándar y sabe que está
instalado, qué programas cierra y a qué hora. Los adultos responsables usan la cuenta de
administrador.

## Comandos

Desde esta carpeta, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"   # preparar el entorno
.\.venv\Scripts\python.exe -m pytest                    # ejecutar las pruebas
```

## Forma de trabajo

- Desarrollar solo el hito en curso. Al terminarlo: ejecutar las pruebas, hacer el
  commit, resumir el resultado y esperar confirmación.
- Pedir confirmación antes de instalar el servicio, cambiar permisos o ejecutar algo
  como administrador.
- Usar tipos y funciones pequeñas. Código, mensajes y documentación en español.
- Nunca pedir la contraseña en el chat ni escribirla en código, logs o repositorio.

## Hitos

1. Lógica de horarios y configuración, con pruebas. **(hecho)**
2. Detección y cierre de procesos, probando con un proceso ficticio lanzado por la prueba. **(hecho)**
3. Avisos, prórroga, mensaje y log. **(hecho)**
4. Página local y pausa con contraseña. **(hecho)**
5. Servicio, instalador, permisos, desinstalador y README. **(escrito; falta probarlo como
   administrador)**

## Límites que no se negocian

- Servicio visible, con nombre y descripción claros. Nada de ocultarlo, ofuscarlo ni
  hacerlo pasar por un proceso de Windows.
- Sin procesos que se vigilen entre sí y sin desactivar el antivirus.
- Sin inyectar código ni leer la memoria de los juegos (anti-cheat). Si Vanguard impide
  cerrar VALORANT, se registra el error y no se intenta evadir.
- Registrar solo cierres, prórrogas, pausas y errores. Sin capturas, teclas ni navegación.
- Desinstalador completo para el administrador.

## Arquitectura

- Python 3.12, psutil, pywin32, Flask con waitress, argon2-cffi, PyYAML, tzdata y pytest.
  Cada dependencia se añade en el hito que la usa.
- `src/control_horario/logica/`: lógica pura. Recibe la hora como parámetro y no importa
  nada de Windows; una prueba lo comprueba.
- `src/control_horario/config.py`: lectura y validación del YAML.
- Los adaptadores (procesos, mensajes, web, servicio) van fuera de `logica/`.
- `src/control_horario/adaptadores/procesos.py`: busca por nombre exacto, sin distinguir
  mayúsculas, y cierra. No usar `cmdline()` ni `environ()` de psutil: leen memoria del
  proceso.
- `src/control_horario/bucle.py`: `Control` une lógica y adaptadores, que recibe ya
  construidos para poder probarlo con dobles. Cerrar va siempre antes que mostrar el mensaje,
  y un fallo al mostrarlo no detiene el bucle.
- `estado.json` guarda solo la última noche con prórroga. Primero se escribe y luego se
  concede. Si está dañado se registra y se ignora: como la prórroga cuenta desde el límite
  original, repetirla no da más tiempo.
- El log usa la zona del YAML y rota al llegar a 1 MB (3 copias).
- Servicio con inicio automático y recuperación ante fallos. Mensajes con WTSSendMessage
  en la sesión activa, sin bloquear el bucle.
- Web solo en 127.0.0.1, con CSRF, validación del encabezado Host y límite de intentos.
- El puerto (`puerto_web`, 8765) se abre con `SO_EXCLUSIVEADDRUSE`: waitress usa
  `SO_REUSEADDR`, que en Windows dejaría a otro programa suplantar la página.
- 5 contraseñas incorrectas bloquean la pausa 5 min. El límite es global, porque todas las
  peticiones llegan de 127.0.0.1.
- `Referrer-Policy` debe ser `same-origin`: con `no-referrer` el navegador envía
  `Origin: null` y la comprobación de origen rechazaría los formularios.
- Contraseña como hash Argon2, definida con un comando interactivo de administrador (getpass).
- `src/control_horario/principal.py`: arranca todo sin depender del servicio, para probarlo.
  Si la web falla, los cierres siguen y la web se reintenta cada minuto.
- `adaptadores/servicio.py`: lo ejecuta `python.exe` directamente. No usar el `python.exe` de
  un venv: es un lanzador que crea otro proceso, y el que Windows inicia debe ser el servicio.
- Configuración inválida: el servicio termina con error y Windows no lo reinicia. Fallo
  inesperado: el proceso sale sin avisar a Windows, que lo reinicia a los 5, 30 y 60 s.
- Programa en `C:\Program Files\ControlHorarioJuegos`, con el Python embebido oficial
  (SHA-256 fijo) y versiones fijas en `instalador/requisitos.txt`. No se usa PyInstaller, por
  los falsos positivos del antivirus.
- El Python instalado se ejecuta siempre con `-I`: sin él cargaría también los paquetes de
  `AppData\Roaming` del usuario.
- Datos en `C:\ProgramData\ControlHorarioJuegos`. Solo administradores y SYSTEM pueden
  modificarlos. La cuenta estándar puede leer la configuración y el log, pero no la carpeta
  `privado`, donde está el hash: el permiso va en la carpeta porque el archivo se reemplaza
  al cambiar la contraseña.
- `instalador/preparar.ps1` no necesita administrador; `instalar.ps1` y `desinstalar.ps1` sí.
  Los `.ps1` se guardan en UTF-8 con BOM, que PowerShell 5.1 necesita para las tildes.

## Comportamiento

- Cada 20 s se revisa la hora y si hay algún juego de la lista abierto.
- El día corresponde al INICIO del rango: el sábado a las 00:30 rige el viernes.
- El inicio está incluido y el fin no: a las 22:00 se restringe; a las 06:00 se permite.
- Zona fija en el YAML (`America/Lima`) y cálculo desde UTC, porque una cuenta estándar
  puede cambiar la zona horaria de Windows.
- Avisos 30, 10 y 2 min antes, una vez cada uno y solo con un juego abierto. Si abre el
  juego tarde, ve un solo aviso con los minutos reales. Los avisos dados viven en memoria:
  reiniciar la PC puede repetir el último.
- Dentro del rango se cierra el juego y se muestra: "Ya son más de las {hora}, ve a
  descansar". `{hora}` es el límite vigente, con la prórroga incluida.
- Prórroga: una de 15 min por noche, sin contraseña, desde 30 min antes. Cuenta desde el
  límite original (22:00 pasa a 22:15 aunque se pida a las 22:05) y después de esa hora ya
  no se puede pedir. Se guarda en disco. Los avisos se recalculan para el nuevo límite.
- Pausa: con contraseña, de 30 min, 1 h o toda la noche. Solo en memoria; vence al terminar
  el rango o al reiniciar el servicio. Nunca detiene el servicio. Si vence dentro del rango,
  se avisa 10 y 2 min antes. Una pausa nueva reemplaza a la anterior.
- Ajustes: la página cambia horas y programas con la misma contraseña que la pausa. Valida,
  guarda el YAML y lo aplica sin reiniciar; si algo falla, no cambia nada. Los demás valores
  solo se editan en el archivo.
- No se aceptan programas esenciales de Windows en la lista, y el control nunca se cierra a sí
  mismo aunque se añada `python.exe`.
- El rango no puede empezar a las 00:00, porque debe cruzar la medianoche: se usa 23:59.
- El YAML se lee al arrancar. Si es inválido, el servicio no arranca y registra el motivo.
