from pathlib import Path

import pytest

from control_horario import cli, rutas
from control_horario.adaptadores.contrasena import ContrasenaError, guardar, verificar

FICTICIA = "ficticia-para-pruebas-ñ"


def test_guarda_solo_el_hash(tmp_path: Path) -> None:
    ruta = tmp_path / "contrasena.hash"
    guardar(ruta, FICTICIA)
    texto = ruta.read_text(encoding="ascii")
    assert texto.startswith("$argon2id$") and "ficticia" not in texto
    assert verificar(ruta, FICTICIA)
    assert not verificar(ruta, FICTICIA + "x")
    assert not verificar(ruta, "")
    assert [p.name for p in tmp_path.iterdir()] == ["contrasena.hash"]


@pytest.mark.parametrize("contrasena", ["", "corta12", "x" * 129])
def test_rechaza_largos_invalidos(tmp_path: Path, contrasena: str) -> None:
    with pytest.raises(ContrasenaError, match="entre 8 y 128"):
        guardar(tmp_path / "contrasena.hash", contrasena)


def test_hash_ausente_o_danado(tmp_path: Path) -> None:
    ruta = tmp_path / "contrasena.hash"
    with pytest.raises(ContrasenaError, match="no se ha definido"):
        verificar(ruta, FICTICIA)
    ruta.write_text("no es un hash", encoding="ascii")
    with pytest.raises(ContrasenaError, match="no se pudo leer"):
        verificar(ruta, FICTICIA)


@pytest.mark.parametrize(
    ("admin", "respuestas", "codigo", "salida"),
    [
        (True, [FICTICIA, FICTICIA], 0, "guardada"),
        (True, [FICTICIA, "otra distinta"], 1, "no coinciden"),
        (True, ["corta", "corta"], 1, "entre 8 y 128"),
        (False, [], 1, "administrador"),
    ],
)
def test_comando(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    admin: bool,
    respuestas: list[str],
    codigo: int,
    salida: str,
) -> None:
    pendientes = iter(respuestas)
    monkeypatch.setattr(rutas, "DATOS", tmp_path)
    monkeypatch.setattr(rutas, "HASH", tmp_path / "contrasena.hash")
    monkeypatch.setattr(cli.shell, "IsUserAnAdmin", lambda: admin)
    monkeypatch.setattr(cli, "getpass", lambda _: next(pendientes))
    assert cli.main(["definir-contrasena"]) == codigo
    texto = capsys.readouterr().out
    assert salida in texto and FICTICIA not in texto
    assert rutas.HASH.exists() == (codigo == 0)
