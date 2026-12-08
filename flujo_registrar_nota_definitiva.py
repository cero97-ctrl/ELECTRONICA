#!/usr/bin/env python3
"""flujo_registrar_nota_definitiva.py — Capa 2: registra y verifica la nota final.

SOP: directives/registrar_nota_definitiva.yaml
Capa 3: execution/registrar_nota_definitiva.py (libro) y
        execution/descargar_resultados.py (acta, vía flujo_acta_cuestionario.py)

La nota **preliminar** la calcula el Worker; la **definitiva** la decide el
docente tras leer `justificaciones_<cuestionario>.pdf`. Este flujo no decide
ninguna nota: transporta la decisión al libro y comprueba que el acta la
muestre. Dos invariantes, porque una nota que se registra y no aparece en el
acta es indistinguible de una nota perdida:

1. El libro contiene la nota con el valor exacto que se pidió.
2. Si se regenera el acta, cada fila afectada lleva esa misma nota en
   `nota_definitiva`.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EJECUCION = RAIZ / "execution"
PYTHON = sys.executable
REGISTRADOR = EJECUCION / "registrar_nota_definitiva.py"
ACTA = RAIZ / "flujo_acta_cuestionario.py"
ALERTA = EJECUCION / "alert_user.py"

sys.path.insert(0, str(RAIZ))

from execution.notas_definitivas import (  # noqa: E402
    formatear_nota,
    leer_ledger,
    normalizar_cedula,
)

DIAGNOSTICO = {
    0: "nota registrada y verificada",
    1: "error de E/S o verificación fallida",
    3: "datos inválidos (cédula fuera del acta, nota fuera de 0..10, lote parcial)",
}


def _correr(cmd: list[str], timeout: int) -> dict:
    try:
        proc = subprocess.run(
            cmd, cwd=RAIZ, capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "code": 1, "message": f"no se pudo ejecutar: {exc}"}
    try:
        datos = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {
            "status": "error",
            "code": proc.returncode or 1,
            "message": (proc.stdout or proc.stderr or "sin salida")[-800:],
        }
    datos.setdefault("code", proc.returncode)
    return datos


def _verificar_libro(datos: dict, *, dry_run: bool = False) -> list[str]:
    """La nota que dice haber escrito debe estar en el libro, con ese valor.

    En `--dry-run` no se escribe nada, así que no hay artefacto que verificar y
    comparar contra el libro anterior daría un fallo falso por cada nota nueva
    (el libro legítimamente aún no la tiene). Lo que sí se conserva es la
    legibilidad: un libro corrupto se reporta igual, porque un dry-run sobre un
    libro roto debe avisar antes de que alguien escriba encima.
    """
    if datos.get("status") != "ok":
        return []
    ruta = datos.get("libro")
    if not ruta:
        return ["la capa 3 no reportó `libro`"]
    libro = Path(ruta)
    if not libro.is_file():
        # Un dry-run no crea el libro: su ausencia es el estado esperado, no una
        # pérdida. Solo es un problema cuando se pidió escribir de verdad.
        return [] if dry_run else [f"el libro de notas no existe: {libro}"]
    ledger, problemas = leer_ledger(libro.read_text(encoding="utf-8"))
    if problemas:
        return [f"libro ilegible tras escribir: {p}" for p in problemas]
    if dry_run:
        return []

    problemas_verificacion: list[str] = []
    for fila in datos.get("aplicadas", []) or []:
        cedula = normalizar_cedula(fila.get("cedula"))
        esperada = round(float(fila.get("nota")), 2)
        guardada = ledger.get(cedula or "")
        if guardada is None:
            problemas_verificacion.append(f"{cedula} no quedó en el libro")
        elif round(float(guardada["nota"]), 2) != esperada:
            problemas_verificacion.append(
                f"{cedula}: el libro dice {formatear_nota(guardada['nota'])} y se "
                f"pidió {formatear_nota(esperada)}"
            )
    for cedula in datos.get("eliminadas", []) or []:
        if normalizar_cedula(cedula) in ledger:
            problemas_verificacion.append(f"{cedula} sigue en el libro tras borrarse")
    return problemas_verificacion


def _notas_en_acta(ruta: Path) -> dict[str, str]:
    """Cédula -> `nota_definitiva` tal como la muestra el acta."""
    with ruta.open(encoding="utf-8", newline="") as manejador:
        lector = csv.DictReader(manejador)
        return {
            normalizar_cedula((fila.get("cedula") or "").strip()) or "": (
                fila.get("nota_definitiva") or ""
            ).strip()
            for fila in lector
        }


def _verificar_acta(datos: dict, ruta_acta: Path) -> list[str]:
    """Cada nota aplicada debe aparecer en el acta regenerada."""
    if not ruta_acta.is_file():
        return [f"el acta no existe: {ruta_acta}"]
    en_acta = _notas_en_acta(ruta_acta)
    problemas: list[str] = []
    for fila in datos.get("aplicadas", []) or []:
        cedula = normalizar_cedula(fila.get("cedula"))
        esperada = formatear_nota(round(float(fila.get("nota")), 2))
        if cedula not in en_acta:
            problemas.append(f"{cedula} no está en el acta regenerada")
        elif en_acta[cedula] != esperada:
            problemas.append(
                f"{cedula}: el acta muestra {en_acta[cedula] or '(vacío)'} y se "
                f"registró {esperada}"
            )
    return problemas


def _avisar() -> None:
    try:
        subprocess.run(
            [PYTHON, str(ALERTA), "success"], cwd=RAIZ, capture_output=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _emitir(datos: dict, args: argparse.Namespace) -> None:
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
        return
    mensaje = datos.get("message")
    if datos.get("status") != "ok":
        if mensaje:
            print(f"error: {mensaje}", file=sys.stderr)
        for problema in datos.get("avisos", []) or []:
            print(f"  - {problema}", file=sys.stderr)
        for problema in datos.get("problemas_verificacion", []) or []:
            print(f"  - {problema}", file=sys.stderr)
        return
    print(mensaje or "ok")
    print(f"  libro: {datos.get('libro')}")
    if datos.get("acta"):
        print(f"  acta: {datos.get('acta')}")
    for fila in datos.get("aplicadas", []) or []:
        print(f"  + {fila['cedula']}: {formatear_nota(fila['nota'])}")
    for cedula in datos.get("eliminadas", []) or []:
        print(f"  - {cedula}")
    if datos.get("acta_regenerada"):
        print(f"  acta regenerada: {datos['acta_regenerada']}")
    for aviso in datos.get("avisos", []) or []:
        print(f"  aviso: {aviso}")


def _comando_acta(args, ruta_acta: Path) -> list[str]:
    """argv que regenera el acta desde la fuente (función pura, testeable).

    Todo flag que cambia el CONTENIDO del acta tiene que reenviarse: si el acta
    se generó con `--mal-dirigidas` y la regeneración lo omite, las entregas
    mal dirigidas vuelven como entregas propias y el acta que se verifica deja
    de ser la que el docente revisó. Lo mismo con `--calificaciones`: los ceros
    por inasistencia desaparecerían y su nota se leería como perdida.
    (`--token-env` no va: es credencial, no contenido.)
    """
    cmd = [
        PYTHON,
        str(ACTA),
        "--fuente",
        args.fuente,
        "--salida",
        str(ruta_acta),
        "--json",
        "--no-alert",
    ]
    for flag, valor in (
        ("--respuestas", args.respuestas),
        ("--repo", args.repo),
        ("--rama", args.rama),
        ("--cuestionario", args.cuestionario),
        ("--lista", args.lista),
        ("--calificaciones", args.calificaciones),
        ("--mal-dirigidas", args.mal_dirigidas),
    ):
        if valor:
            cmd.extend([flag, valor])
    if args.sin_pdf:
        cmd.append("--sin-pdf")
    return cmd


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Registra la nota definitiva de un alumno y verifica el acta."
    )
    parser.add_argument("--libro", default=None, help="Libro de notas definitivas (CSV).")
    parser.add_argument("--acta", default=None, help="Acta CSV contra la que se valida la cédula.")
    parser.add_argument("--cedula", default=None, help="Cédula del alumno (una nota).")
    parser.add_argument("--nota", default=None, help="Nota definitiva 0..10 (coma o punto).")
    parser.add_argument("--observaciones", default="", help="Observación para el acta.")
    parser.add_argument("--notas", default=None, help="CSV `cedula,nota[,observaciones]` (lote).")
    parser.add_argument("--borrar", action="store_true", help="Elimina la nota de --cedula.")
    parser.add_argument("--dry-run", action="store_true", help="Valida sin escribir.")
    parser.add_argument(
        "--regenerar",
        action="store_true",
        help="Tras registrar, regenera el acta (exige --fuente) y comprueba la nota.",
    )
    parser.add_argument("--fuente", default=None, help="Markdown del cuestionario (con --regenerar).")
    parser.add_argument("--respuestas", default=None, help="Archivo de respuestas (auto por defecto).")
    parser.add_argument("--repo", default=None, help="owner/repo privado de resultados.")
    parser.add_argument("--rama", default="main", help="Rama del repo de resultados.")
    parser.add_argument("--cuestionario", default=None, help="Id del cuestionario.")
    parser.add_argument("--lista", default=None, help="Nómina para reportar faltantes.")
    parser.add_argument("--calificaciones", default=None, help="Descriptor de inasistencias.")
    parser.add_argument(
        "--mal-dirigidas",
        default=None,
        metavar="JSON",
        help=(
            "Reglas de entregas mal dirigidas, las mismas con que se generó el acta. "
            "Sin esto la regeneración devuelve al acta entregas de otro grupo y el "
            "acta verificada no es la que se revisó."
        ),
    )
    parser.add_argument("--sin-pdf", action="store_true", help="No regenerar el PDF del acta.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    parser.add_argument("--no-alert", action="store_true", help="No emitir alerta.")
    args = parser.parse_args()

    if args.regenerar and not args.fuente:
        datos = {
            "status": "error",
            "code": 3,
            "message": "--regenerar exige --fuente (el markdown del cuestionario)",
        }
        _emitir(datos, args)
        return 3

    cmd = [PYTHON, str(REGISTRADOR), "--json"]
    for flag, valor in (
        ("--libro", args.libro),
        ("--acta", args.acta),
        ("--cedula", args.cedula),
        ("--nota", args.nota),
        ("--observaciones", args.observaciones),
        ("--notas", args.notas),
    ):
        if valor is not None:
            cmd.extend([flag, valor])
    if args.borrar:
        cmd.append("--borrar")
    if args.dry_run:
        cmd.append("--dry-run")

    datos = _correr(cmd, timeout=300)
    problemas = _verificar_libro(datos, dry_run=args.dry_run)

    if datos.get("status") == "ok" and args.regenerar and not args.dry_run:
        ruta_libro = Path(str(datos.get("libro") or ""))
        nombre = ruta_libro.name
        prefijo, sufijo = "notas_definitivas_", ".csv"
        if not (nombre.startswith(prefijo) and nombre.endswith(sufijo)):
            problemas.append(
                "no se puede deducir el acta del nombre del libro: regenerar a mano "
                "con flujo_acta_cuestionario.py"
            )
        else:
            cuestionario = nombre[len(prefijo) : -len(sufijo)]
            ruta_acta = ruta_libro.with_name(f"acta_{cuestionario}.csv")
            cmd_acta = _comando_acta(args, ruta_acta)
            acta_datos = _correr(cmd_acta, timeout=900)
            datos["acta_regenerada"] = acta_datos.get("acta_csv")
            if acta_datos.get("status") != "ok":
                problemas.append(
                    "el acta no se regeneró: "
                    + str(acta_datos.get("message") or acta_datos.get("problemas") or "")
                )
            else:
                problemas.extend(_verificar_acta(datos, ruta_acta))

    if datos.get("status") != "ok" or problemas:
        codigo = 1 if problemas and datos.get("status") == "ok" else int(datos.get("code") or 1)
        datos = dict(datos, status="error", code=codigo)
        if problemas:
            datos["problemas_verificacion"] = problemas
        datos["diagnostico"] = DIAGNOSTICO.get(codigo, "desconocido")
        _emitir(datos, args)
        return codigo

    datos["diagnostico"] = DIAGNOSTICO.get(0)
    _emitir(datos, args)
    if not args.no_alert:
        _avisar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
