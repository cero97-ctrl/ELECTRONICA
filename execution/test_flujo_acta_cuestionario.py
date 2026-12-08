#!/usr/bin/env python3
"""Pruebas del reenvío de argumentos en `flujo_acta_cuestionario.py --consolidar`.

Lo que este test protege, y por qué importa:

  **Un flag que la capa 2 no reenvía es un flag que no existe.** El consolidador
  (`execution/acta_semana.py`) acepta `--actas-dir` desde siempre, pero el flujo
  no lo reenviaba: la única carpeta consolidable era la raíz de `resultados/`,
  donde las actas de TODAS las semanas comparten glob `acta_*.csv`. Como el
  consolidado rechaza cédulas repetidas y los mismos 11 alumnos rinden cada
  semana, consolidar S03 con las actas de S01 todavía en la raíz falla con
  código 3 aunque todos hayan entregado bien. La convención desde S03 es una
  carpeta por semana (`SEMANA_NN/actas_grupo/`), y este test fija que el flujo
  la puede apuntar.

Sin red y sin pdflatex: `subprocess.run` se sustituye por un fake que captura el
comando y devuelve un JSON de capa 3 ya verificado contra archivos de pega.

Ejecutar: python3 execution/test_flujo_acta_cuestionario.py
Salida: 0 si todas las aserciones pasan, 1 si alguna falla.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "flujo_acta_cuestionario.py"
FALLOS: list[str] = []
PRUEBAS = 0


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if condicion:
        print(f"  ok   {nombre}")
    else:
        print(f"  FALLA {nombre}" + (f" -- {detalle}" if detalle else ""))
        FALLOS.append(nombre)


def _cargar():
    spec = importlib.util.spec_from_file_location("acta_flujo_bajo_test", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["acta_flujo_bajo_test"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


class _Completado:
    def __init__(self, stdout: str, returncode: int = 0):
        self.stdout = stdout
        self.stderr = ""
        self.returncode = returncode


class _SubprocessFake:
    """Sustituye al módulo `subprocess` del flujo: captura cmd y devuelve fijo."""

    SubprocessError = subprocess.SubprocessError

    def __init__(self, respuesta: _Completado):
        self.respuesta = respuesta
        self.cmds: list[list[str]] = []

    def run(self, cmd, **kwargs):  # noqa: ANN001 - firma compatible a propósito
        self.cmds.append(list(cmd))
        return self.respuesta


def _artefactos(tmp: Path) -> dict:
    """JSON de capa 3 que pasa la verificación del flujo, con archivos reales."""
    tex = tmp / "acta_semana_03.tex"
    pdf = tmp / "acta_semana_03.pdf"
    tex.write_text("% acta de pega\n" + ("% relleno\n" * 60) + "\\end{document}\n",
                   encoding="utf-8")
    pdf.write_bytes(b"%PDF-1.4\n" + b"0" * 3000)
    return {
        "status": "ok",
        "code": 0,
        "semana": 3,
        "acta_tex": str(tex),
        "acta_pdf": str(pdf),
        "entregas": 9,
        "sin_entrega_calificados": 0,
        "notas_finales": None,
        "promedio_final": None,
        "por_grupo": {"1": 2, "2": 3},
        "faltantes": [],
        "faltantes_sin_calificar": [],
        "a_revisar": 0,
        "overfull": 0,
    }


def _correr_consolidar(mod, fake, argv: list[str]) -> tuple[int, dict]:
    viejo_subprocess = mod.subprocess
    viejo_argv = sys.argv
    mod.subprocess = fake
    sys.argv = ["flujo_acta_cuestionario.py", *argv]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            codigo = mod.main()
    finally:
        mod.subprocess = viejo_subprocess
        sys.argv = viejo_argv
    try:
        datos = json.loads(buf.getvalue())
    except ValueError:
        datos = {"salida": buf.getvalue()}
    return codigo, datos


def main() -> int:
    print("test_flujo_acta_cuestionario (reenvío de flags al consolidador)")
    mod = _cargar()

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        resultado = _artefactos(tmp_path)
        respuesta = _Completado(json.dumps(resultado, ensure_ascii=False))

        print("\n-- --actas-dir se reenvía")
        fake = _SubprocessFake(respuesta)
        codigo, datos = _correr_consolidar(
            mod,
            fake,
            ["--consolidar", "--semana", "3", "--actas-dir", str(tmp_path / "actas"), "--json"],
        )
        comprobar("sale 0", codigo == 0, str(codigo))
        comprobar("llamó al consolidador una vez", len(fake.cmds) == 1, str(fake.cmds))
        cmd = fake.cmds[0] if fake.cmds else []
        comprobar(
            "--actas-dir llega al consolidador",
            "--actas-dir" in cmd and str(tmp_path / "actas") in cmd,
            " ".join(cmd),
        )
        comprobar("status ok", datos.get("status") == "ok", str(datos.get("status")))

        print("\n-- sin --actas-dir no se inventa la bandera")
        fake = _SubprocessFake(respuesta)
        codigo, _ = _correr_consolidar(mod, fake, ["--consolidar", "--semana", "3", "--json"])
        cmd = fake.cmds[0] if fake.cmds else []
        comprobar("sale 0", codigo == 0, str(codigo))
        comprobar(
            "el consolidador usa su carpeta por defecto",
            "--actas-dir" not in cmd,
            " ".join(cmd),
        )

        print("\n-- resto de flags del consolidado")
        listas = tmp_path / "listas"
        listas.mkdir()
        for n in (1, 2):
            (listas / f"grupo_{n}.csv").write_text("cedula,nombre,grupo\n", encoding="utf-8")
        (listas / "otro.csv").write_text("x\n", encoding="utf-8")
        fake = _SubprocessFake(respuesta)
        codigo, _ = _correr_consolidar(
            mod,
            fake,
            [
                "--consolidar", "--semana", "3",
                "--listas-dir", str(listas),
                "--salida-dir", str(tmp_path / "salida"),
                "--curso", "CYBERSEGURIDAD",
                "--json",
            ],
        )
        cmd = fake.cmds[0] if fake.cmds else []
        comprobar("sale 0", codigo == 0, str(codigo))
        comprobar(
            "cada grupo_*.csv se pasa como --lista (y solo esos)",
            cmd.count("--lista") == 2
            and str(listas / "grupo_1.csv") in cmd
            and str(listas / "otro.csv") not in cmd,
            " ".join(cmd),
        )
        comprobar(
            "--salida-dir se reenvía como --salida",
            "--salida" in cmd and str(tmp_path / "salida") in cmd,
            " ".join(cmd),
        )
        comprobar("--curso se reenvía", "CYBERSEGURIDAD" in cmd, " ".join(cmd))

        print("\n-- --mal-dirigidas se reenvía al consolidador")
        reglas = tmp_path / "mal_dirigidas.json"
        reglas.write_text('{"reglas": []}\n', encoding="utf-8")
        fake = _SubprocessFake(respuesta)
        codigo, _ = _correr_consolidar(
            mod,
            fake,
            ["--consolidar", "--semana", "2", "--mal-dirigidas", str(reglas), "--json"],
        )
        cmd = fake.cmds[0] if fake.cmds else []
        comprobar("sale 0", codigo == 0, str(codigo))
        comprobar(
            "--mal-dirigidas llega al consolidador",
            "--mal-dirigidas" in cmd and str(reglas) in cmd,
            " ".join(cmd),
        )

        print("\n-- sin --mal-dirigidas no se inventa la bandera (consolidado)")
        fake = _SubprocessFake(respuesta)
        codigo, _ = _correr_consolidar(mod, fake, ["--consolidar", "--semana", "2", "--json"])
        cmd = fake.cmds[0] if fake.cmds else []
        comprobar("sale 0", codigo == 0, str(codigo))
        comprobar(
            "el consolidador descubre las reglas por convención",
            "--mal-dirigidas" not in cmd,
            " ".join(cmd),
        )

        print("\n-- uso incorrecto (sin subprocess de por medio)")
        fake = _SubprocessFake(respuesta)
        codigo, _ = _correr_consolidar(mod, fake, ["--consolidar", "--json"])
        comprobar("--consolidar sin --semana sale 3", codigo == 3, str(codigo))
        comprobar("no llegó a ejecutar nada", fake.cmds == [], str(fake.cmds))

        fake = _SubprocessFake(respuesta)
        vacias = tmp_path / "listas_vacias"
        vacias.mkdir()
        codigo, _ = _correr_consolidar(
            mod, fake,
            ["--consolidar", "--semana", "3", "--listas-dir", str(vacias), "--json"],
        )
        comprobar("--listas-dir sin grupo_*.csv sale 3", codigo == 3, str(codigo))
        comprobar("tampoco ejecutó el consolidador", fake.cmds == [], str(fake.cmds))

        print("\n-- verificación del flujo sobre lo que la capa 3 dice")
        coherente = dict(resultado, entregas=5)  # tex/pdf válidos: nada que objetar
        fake = _SubprocessFake(_Completado(json.dumps(coherente, ensure_ascii=False)))
        codigo, datos = _correr_consolidar(
            mod, fake, ["--consolidar", "--semana", "3", "--json"]
        )
        comprobar(
            "JSON coherente con artefactos válidos sale 0",
            codigo == 0,
            str(codigo),
        )
        sin_tex = dict(resultado, acta_tex=str(tmp_path / "no-existe.tex"))
        fake = _SubprocessFake(_Completado(json.dumps(sin_tex, ensure_ascii=False)))
        codigo, datos = _correr_consolidar(
            mod, fake, ["--consolidar", "--semana", "3", "--json"]
        )
        comprobar("capa 3 que miente sobre el .tex sale 1", codigo == 1, str(codigo))
        comprobar(
            "el problema se reporta",
            any("no existe" in p for p in datos.get("problemas_verificacion", [])),
            str(datos.get("problemas_verificacion")),
        )

    print()
    if FALLOS:
        print(f"{len(FALLOS)} FALLOS de {PRUEBAS} aserciones")
        for fallo in FALLOS:
            print(f"  - {fallo}")
        return 1
    print(f"{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
