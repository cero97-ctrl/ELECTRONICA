#!/usr/bin/env python3
"""Pruebas de la verificación del libro en `flujo_registrar_nota_definitiva.py`.

Lo que este test protege, y por qué importa:

  **Un dry-run no puede exigir el artefacto que no escribe.** El flujo verifica
  que la nota esté en el libro después de registrarla, y lo hacía también con
  `--dry-run`: como el libro no se crea a propósito, una simulación perfecta
  terminaba con código 1 y un «el libro de notas no existe» que no era un
  defecto de los datos. Pasó de verdad al preparar las notas de S03.

Pero el arreglo tiene un borde que se prueba aquí: en dry-run el libro puede
**existir** y contener el estado ANTERIOR. Compararlo con lo que se pidió
reportaría como fallo cada nota nueva, así que la comparación se omite. Lo que
no se omite es la legibilidad: un libro corrupto se avisa igual, porque quien
simula también quiere saber que el libro está roto.

Sin red, sin pdflatex y sin escribir archivos reales: el libro se crea en un
directorio temporal.

Ejecutar: python3 execution/test_flujo_registrar_nota_definitiva.py
Salida: 0 si todas las aserciones pasan, 1 si alguna falla.
"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "flujo_registrar_nota_definitiva.py"
FALLOS: list[str] = []
PRUEBAS = 0


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if condicion:
        print(f"  ok   {nombre}")
    else:
        print(f"  FALLO {nombre}" + (f"  [{detalle}]" if detalle else ""))
        FALLOS.append(nombre)


def _cargar_flujo():
    spec = importlib.util.spec_from_file_location("flujo_registrar_nota_definitiva", SCRIPT)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


LIBRO_OK = (
    "cedula,nota,observaciones,actualizado_en\n"
    "V-11111111,10.00,ya registrada,2026-12-07T12:00:00Z\n"
)


def _datos(ruta_libro, *, cedula="V-22222222", nota=9.5, status="ok") -> dict:
    return {
        "status": status,
        "libro": str(ruta_libro),
        "aplicadas": [{"cedula": cedula, "nota": nota}],
    }


def test_libro_ausente(tmp: Path, F) -> None:
    print("\n-- Libro ausente")
    inexistente = tmp / "notas_definitivas_x.csv"
    comprobar(
        "dry-run sin libro previo no es un fallo",
        F._verificar_libro(_datos(inexistente), dry_run=True) == [],
    )
    problemas = F._verificar_libro(_datos(inexistente), dry_run=False)
    comprobar(
        "sin dry-run el libro ausente sí es un fallo",
        len(problemas) == 1 and "no existe" in problemas[0],
        str(problemas),
    )
    comprobar(
        "el fallo cita la ruta esperada",
        any(str(inexistente) in p for p in problemas),
        str(problemas),
    )


def test_libro_previo(tmp: Path, F) -> None:
    print("\n-- Libro previo (estado anterior, sin la nota nueva)")
    libro = tmp / "notas_definitivas_previo.csv"
    libro.write_text(LIBRO_OK, encoding="utf-8")
    comprobar(
        "dry-run sobre un libro previo no inventa un fallo",
        F._verificar_libro(_datos(libro), dry_run=True) == [],
    )
    problemas = F._verificar_libro(_datos(libro), dry_run=False)
    comprobar(
        "sin dry-run la nota nueva ausente se reporta",
        len(problemas) == 1 and "no quedó en el libro" in problemas[0],
        str(problemas),
    )


def test_valor_distinto(tmp: Path, F) -> None:
    print("\n-- Nota registrada con otro valor")
    libro = tmp / "notas_definitivas_distinto.csv"
    libro.write_text(LIBRO_OK, encoding="utf-8")
    comprobar(
        "dry-run no compara contra el estado anterior",
        F._verificar_libro(_datos(libro, cedula="V-11111111", nota=7.0), dry_run=True) == [],
    )
    problemas = F._verificar_libro(_datos(libro, cedula="V-11111111", nota=7.0), dry_run=False)
    comprobar(
        "sin dry-run el valor divergente se reporta",
        len(problemas) == 1 and "10.00" in problemas[0] and "7.00" in problemas[0],
        str(problemas),
    )
    comprobar(
        "sin dry-run el valor correcto pasa",
        F._verificar_libro(_datos(libro, cedula="V-11111111", nota=10.0), dry_run=False) == [],
    )


def test_libro_corrupto(tmp: Path, F) -> None:
    print("\n-- Libro corrupto: se avisa también en dry-run")
    libro = tmp / "notas_definitivas_roto.csv"
    libro.write_text("alumno,puntaje\nV-11111111,10\n", encoding="utf-8")
    problemas_dry = F._verificar_libro(_datos(libro), dry_run=True)
    comprobar(
        "dry-run reporta el libro ilegible",
        len(problemas_dry) == 1 and "ilegible" in problemas_dry[0],
        str(problemas_dry),
    )
    problemas = F._verificar_libro(_datos(libro), dry_run=False)
    comprobar(
        "sin dry-run también lo reporta",
        len(problemas) == 1 and "ilegible" in problemas[0],
        str(problemas),
    )


def test_comando_acta(tmp: Path, F) -> None:
    print("\n-- argv que regenera el acta")
    from types import SimpleNamespace

    ruta = tmp / "acta_rol_legal_cuestionario_s2.csv"
    completo = SimpleNamespace(
        fuente="fuente.md",
        respuestas="respuestas.md",
        repo="cero97-ctrl/cuestionarios-resultados",
        rama="main",
        cuestionario="rol_legal_cuestionario_s2",
        lista="grupo_4.csv",
        calificaciones="inasistencias.yaml",
        mal_dirigidas="mal_dirigidas.json",
        sin_pdf=False,
    )
    cmd = F._comando_acta(completo, ruta)
    for flag, valor in (
        ("--fuente", "fuente.md"),
        ("--respuestas", "respuestas.md"),
        ("--repo", "cero97-ctrl/cuestionarios-resultados"),
        ("--rama", "main"),
        ("--cuestionario", "rol_legal_cuestionario_s2"),
        ("--lista", "grupo_4.csv"),
        ("--calificaciones", "inasistencias.yaml"),
        ("--mal-dirigidas", "mal_dirigidas.json"),
    ):
        comprobar(
            f"reenvía {flag}",
            flag in cmd and cmd[cmd.index(flag) + 1] == valor,
            str(cmd),
        )
    comprobar("la salida apunta al acta que se verifica", str(ruta) in cmd, str(cmd))
    comprobar("no reenvía credenciales", "--token-env" not in cmd, str(cmd))

    minimo = SimpleNamespace(
        fuente="fuente.md",
        respuestas=None,
        repo=None,
        rama="main",
        cuestionario=None,
        lista=None,
        calificaciones=None,
        mal_dirigidas=None,
        sin_pdf=True,
    )
    cmd_min = F._comando_acta(minimo, ruta)
    comprobar(
        "sin valor no inventa el flag",
        "--mal-dirigidas" not in cmd_min and "--calificaciones" not in cmd_min,
        str(cmd_min),
    )
    comprobar("sin pdf lo dice", "--sin-pdf" in cmd_min, str(cmd_min))


def test_contrato(tmp: Path, F) -> None:
    print("\n-- Contrato de la verificación")
    comprobar(
        "un status de error no se re-verifica",
        F._verificar_libro(
            {"status": "error", "code": 3, "libro": str(tmp / "nada.csv")}, dry_run=False
        )
        == [],
    )
    comprobar(
        "sin la clave libro se avisa",
        F._verificar_libro({"status": "ok", "aplicadas": []}) == ["la capa 3 no reportó `libro`"],
    )
    borrado = {
        "status": "ok",
        "libro": str(tmp / "notas_definitivas_borrado.csv"),
        "aplicadas": [],
        "eliminadas": ["V-11111111"],
    }
    Path(borrado["libro"]).write_text(LIBRO_OK, encoding="utf-8")
    problemas = F._verificar_libro(borrado, dry_run=False)
    comprobar(
        "una cédula que sigue en el libro tras borrarse se reporta",
        len(problemas) == 1 and "sigue en el libro" in problemas[0],
        str(problemas),
    )


def main() -> int:
    print("Pruebas de flujo_registrar_nota_definitiva.py")
    F = _cargar_flujo()
    with tempfile.TemporaryDirectory() as temporal:
        tmp = Path(temporal)
        test_libro_ausente(tmp, F)
        test_libro_previo(tmp, F)
        test_valor_distinto(tmp, F)
        test_libro_corrupto(tmp, F)
        test_comando_acta(tmp, F)
        test_contrato(tmp, F)
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS:")
        for fallo in FALLOS:
            print(f"  - {fallo}")
        return 1
    print("Sin fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
