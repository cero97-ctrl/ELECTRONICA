#!/usr/bin/env python3
"""Registra la nota definitiva de un alumno en el libro de notas (capa 3).

La nota **preliminar** la calcula el Worker con los aciertos; la **definitiva**
la decide el docente tras leer `justificaciones_<cuestionario>.pdf`. Este script
es la única puerta de escritura del libro `notas_definitivas_<cuestionario>.csv`
y el acta lo fusiona al generarse, así que registrar una nota no exige volver a
descargar las entregas.

Tres barreras, en este orden:

1. **La cédula debe estar en el acta.** Sin esa comprobación, un dedazo crea un
   alumno fantasma con nota y el acta lo reporta como «libro con cédulas que no
   están en el acta» — un aviso fácil de ignorar.
2. **La nota debe ser 0..10**, con coma o punto, y se guarda con dos decimales.
3. **Todo o nada:** un lote con una fila inválida no escribe ninguna. Un
   registro a medias deja al docente sin saber qué se guardó.

El libro lleva cédulas y notas: solo se escribe en rutas ignoradas por git.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from execution.notas_definitivas import (  # noqa: E402
    MAX_OBSERVACION,
    aplicar_notas,
    cedulas_de_acta,
    cuestionario_de_acta,
    formatear_nota,
    leer_ledger,
    leer_notas,
    normalizar_cedula,
    texto_ledger,
)

EXIT_OK = 0
EXIT_IO = 1
EXIT_DATOS = 3


def _resultado(status: str, code: int, **extra) -> dict:
    return {"status": status, "code": code, **extra}


def _git_ignorado(ruta: Path) -> bool:
    proc = subprocess.run(
        ["git", "check-ignore", "-q", str(ruta)],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode == 0


def _escribir_atomico(ruta: Path, contenido: str) -> None:
    """Escribe con reemplazo atómico: un corte no deja el libro a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporal = tempfile.mkstemp(
        dir=str(ruta.parent), prefix=f".{ruta.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as manejador:
            manejador.write(contenido)
        os.replace(temporal, ruta)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporal)
        raise


def _inferir(ruta_libro: Path | None, ruta_acta: Path | None) -> tuple[Path, Path] | None:
    """Completa la ruta que falte a partir del nombre de la otra.

    `notas_definitivas_s03.csv` ↔ `acta_s03.csv` viven en la misma carpeta. Sin
    ese emparejamiento, el docente tendría que teclear dos rutas largas y un
    error de dedo escribiría el libro en otro sitio.
    """
    if ruta_libro is None and ruta_acta is None:
        return None
    if ruta_libro is not None and ruta_acta is not None:
        return ruta_libro, ruta_acta
    if ruta_acta is not None:
        nombre = ruta_acta.name
        if not (nombre.startswith("acta_") and nombre.endswith(".csv")):
            return None
        cuestionario = nombre[len("acta_") : -len(".csv")]
        return ruta_acta.with_name(f"notas_definitivas_{cuestionario}.csv"), ruta_acta
    # Solo libro: se deduce el acta del mismo cuestionario, si existe.
    nombre = ruta_libro.name
    prefijo, sufijo = "notas_definitivas_", ".csv"
    if not (nombre.startswith(prefijo) and nombre.endswith(sufijo)):
        return None
    cuestionario = nombre[len(prefijo) : -len(sufijo)]
    return ruta_libro, ruta_libro.with_name(f"acta_{cuestionario}.csv")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Registra la nota definitiva de un alumno en el libro de notas."
    )
    parser.add_argument(
        "--libro",
        default=None,
        help=(
            "Libro de notas definitivas (CSV). Si se omite, se deduce de --acta "
            "(notas_definitivas_<cuestionario>.csv junto al acta)."
        ),
    )
    parser.add_argument(
        "--acta",
        default=None,
        help=(
            "Acta CSV contra la que se validan las cédulas. Si se omite, se deduce "
            "del nombre del libro (acta_<cuestionario>.csv junto al libro)."
        ),
    )
    parser.add_argument("--cedula", default=None, help="Cédula del alumno (una nota).")
    parser.add_argument(
        "--nota",
        default=None,
        help="Nota definitiva 0..10 (acepta coma o punto).",
    )
    parser.add_argument(
        "--observaciones",
        default="",
        help=f"Observación libre para el acta (máx. {MAX_OBSERVACION} caracteres).",
    )
    parser.add_argument(
        "--notas",
        default=None,
        help=(
            "CSV con `cedula,nota[,observaciones]` para registrar un lote. "
            "Excluyente con --cedula/--nota."
        ),
    )
    parser.add_argument(
        "--borrar",
        action="store_true",
        help="Elimina la nota definitiva de --cedula (el alumno vuelve a `--`).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Valida y muestra el resultado sin escribir el libro.",
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args()

    def terminar(resultado: dict, code: int) -> int:
        if args.json:
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            mensaje = resultado.get("message") or ""
            print(f"[{resultado.get('status')}] {mensaje}" if mensaje else f"[{resultado.get('status')}]")
            for clave in ("libro", "acta", "registradas", "borradas", "dry_run"):
                if resultado.get(clave) is not None:
                    print(f"  {clave}: {resultado[clave]}")
            for fila in resultado.get("aplicadas", []) or []:
                print(f"  + {fila['cedula']}: {formatear_nota(fila['nota'])}")
            for fila in resultado.get("eliminadas", []) or []:
                print(f"  - {fila}")
            for aviso in resultado.get("avisos", []) or []:
                print(f"  ! {aviso}")
        return code

    ruta_libro = Path(args.libro).resolve() if args.libro else None
    ruta_acta = Path(args.acta).resolve() if args.acta else None
    par = _inferir(ruta_libro, ruta_acta)
    if par is None:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=(
                    "no se pudo deducir la ruta del libro o del acta: pasar --libro "
                    "y/o --acta (nombres esperados: notas_definitivas_<cid>.csv y "
                    "acta_<cid>.csv)"
                ),
            ),
            EXIT_DATOS,
        )
    ruta_libro, ruta_acta = par

    for ruta in (ruta_libro, ruta_acta):
        if not _git_ignorado(ruta):
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=(
                        f"{ruta} no está ignorada por git y lleva cédulas y notas: "
                        "elegir una ruta dentro de "
                        "cursos/<CURSO>/evaluaciones/resultados/ o de .tmp/"
                    ),
                ),
                EXIT_DATOS,
            )

    if not ruta_acta.is_file():
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=(
                    f"no existe el acta {ruta_acta}: generarla antes con "
                    "flujo_acta_cuestionario.py (sin acta no se puede validar la cédula)"
                ),
            ),
            EXIT_DATOS,
        )
    try:
        texto_acta = ruta_acta.read_text(encoding="utf-8")
    except OSError as exc:
        return terminar(
            _resultado("error", EXIT_IO, message=f"acta ilegible: {exc}"), EXIT_IO
        )
    cedulas = cedulas_de_acta(texto_acta)
    if not cedulas:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=f"el acta {ruta_acta} no tiene cédulas válidas en la columna `cedula`",
            ),
            EXIT_DATOS,
        )

    texto_libro = ""
    if ruta_libro.is_file():
        try:
            texto_libro = ruta_libro.read_text(encoding="utf-8")
        except OSError as exc:
            return terminar(
                _resultado("error", EXIT_IO, message=f"libro ilegible: {exc}"), EXIT_IO
            )
    ledger, problemas_ledger = leer_ledger(texto_libro)
    avisos = list(problemas_ledger)
    if problemas_ledger:
        # Un libro corrupto no se «arregla» escribiendo encima: se detiene.
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=(
                    f"el libro {ruta_libro.name} tiene líneas inválidas; corregirlas "
                    "a mano antes de registrar (no se sobrescribe a ciegas)"
                ),
                avisos=avisos,
            ),
            EXIT_DATOS,
        )

    cuestionario = cuestionario_de_acta(texto_acta)
    if cuestionario is None:
        avisos.append(
            "no se pudo deducir el cuestionario de la columna `archivo` del acta; "
            "se registra igual"
        )

    # ---------------------------------------------------------------- borrar
    if args.borrar:
        if args.notas or args.nota is not None:
            return terminar(
                _resultado(
                    "error", EXIT_DATOS, message="--borrar no se combina con --nota/--notas"
                ),
                EXIT_DATOS,
            )
        cedula = normalizar_cedula(args.cedula or "")
        if cedula is None:
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=f"cédula inválida: {args.cedula!r}",
                ),
                EXIT_DATOS,
            )
        if cedula not in ledger:
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=f"{cedula} no tiene nota definitiva registrada",
                ),
                EXIT_DATOS,
            )
        nuevo = {c: dict(f) for c, f in ledger.items() if c != cedula}
        contenido = texto_ledger(nuevo)
        if not args.dry_run:
            try:
                _escribir_atomico(ruta_libro, contenido)
            except OSError as exc:
                return terminar(
                    _resultado("error", EXIT_IO, message=f"no se pudo escribir el libro: {exc}"),
                    EXIT_IO,
                )
        return terminar(
            _resultado(
                "ok",
                EXIT_OK,
                message=f"nota de {cedula} eliminada" + (" (dry-run)" if args.dry_run else ""),
                libro=str(ruta_libro),
                acta=str(ruta_acta),
                cuestionario=cuestionario,
                eliminadas=[cedula],
                registradas=len(nuevo),
                dry_run=bool(args.dry_run),
                avisos=avisos,
            ),
            EXIT_OK,
        )

    # --------------------------------------------------------------- registrar
    if args.notas:
        if args.cedula or args.nota is not None:
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message="--notas es excluyente con --cedula/--nota",
                ),
                EXIT_DATOS,
            )
        ruta_notas = Path(args.notas).resolve()
        if not ruta_notas.is_file():
            return terminar(
                _resultado("error", EXIT_IO, message=f"no existe {ruta_notas}"),
                EXIT_IO,
            )
        try:
            notas, problemas_notas = leer_notas(ruta_notas.read_text(encoding="utf-8"))
        except OSError as exc:
            return terminar(
                _resultado("error", EXIT_IO, message=f"lote ilegible: {exc}"), EXIT_IO
            )
        if problemas_notas:
            return terminar(
                _resultado("error", EXIT_DATOS, message="lote inválido", avisos=problemas_notas),
                EXIT_DATOS,
            )
        if not notas:
            return terminar(
                _resultado("error", EXIT_DATOS, message=f"{ruta_notas} no tiene filas"),
                EXIT_DATOS,
            )
    else:
        if args.cedula is None or args.nota is None:
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message="faltan --cedula y --nota (o usar --notas <csv>)",
                ),
                EXIT_DATOS,
            )
        notas = [
            {
                "cedula": args.cedula,
                "nota": args.nota,
                "observaciones": args.observaciones,
            }
        ]

    nuevo, aplicadas, problemas = aplicar_notas(
        ledger, notas, cedulas_validas=cedulas
    )
    if problemas:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message="no se registró ninguna nota (todo o nada)",
                avisos=problemas,
            ),
            EXIT_DATOS,
        )

    contenido = texto_ledger(nuevo)
    if not args.dry_run:
        try:
            _escribir_atomico(ruta_libro, contenido)
        except OSError as exc:
            return terminar(
                _resultado("error", EXIT_IO, message=f"no se pudo escribir el libro: {exc}"),
                EXIT_IO,
            )

    return terminar(
        _resultado(
            "ok",
            EXIT_OK,
            message=(
                f"{len(aplicadas)} nota(s) registrada(s)"
                + (" (dry-run: no se escribió nada)" if args.dry_run else "")
            ),
            libro=str(ruta_libro),
            acta=str(ruta_acta),
            cuestionario=cuestionario,
            aplicadas=aplicadas,
            registradas=len(nuevo),
            dry_run=bool(args.dry_run),
            avisos=avisos,
        ),
        EXIT_OK,
    )


if __name__ == "__main__":
    sys.exit(main())
