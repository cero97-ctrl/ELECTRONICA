#!/usr/bin/env python3
"""Capa 2: compara las justificaciones de varios cuestionarios entre sí.

Orquesta `execution/comparar_justificaciones.py`. Aquí no se decide nada sobre
las notas ni se marca a nadie: la capa 3 mide similitud de texto y emite JSON,
CSV y PDF; este flujo resuelve rutas, encadena el script, **verifica** que los
tres artefactos existen y que lo que la capa 3 dice haber encontrado está en el
CSV, y deja trazabilidad.

El informe lleva nombres y cédulas, así que la capa 3 solo escribe en rutas que
git ignora; este flujo comprueba además que el conteo de filas del CSV coincide
con los pares reportados (un informe que dice «3 pares» y trae 0 filas es peor
que no tenerlo).

Uso:
    python3 flujo_comparar_justificaciones.py --fuente A.md --fuente B.md ...
    python3 flujo_comparar_justificaciones.py --fuente ... --solo-entre-grupos
    python3 flujo_comparar_justificaciones.py --fuente ... --check

Códigos de salida: 0 sin pares · 1 E/S o verificación fallida · 3 fuente/clave
inválida o uso incorrecto · 4 red/credenciales · 5 hay pares por encima del
umbral (revisar a mano; no es un error del flujo).
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EJECUCION = RAIZ / "execution"
PYTHON = sys.executable
COMPARADOR = EJECUCION / "comparar_justificaciones.py"
SESION_LOG = EJECUCION / "sesion_log.py"
ALERTAR = EJECUCION / "alert_user.py"

DIAGNOSTICO = {
    0: "sin pares por encima del umbral",
    1: "error de E/S o verificación fallida",
    3: "fuente/clave inválida o uso incorrecto",
    4: "red o credenciales (token ausente, 401/403/404)",
    5: "hay pares por encima del umbral: revisar a mano",
}

sys.path.insert(0, str(EJECUCION))
import run_state  # noqa: E402  (capa 3: vista por corrida)


def _trazar(run_id: str, tipo: str, datos: dict) -> bool:
    try:
        proc = subprocess.run(
            [
                PYTHON,
                str(SESION_LOG),
                "add",
                "--run",
                run_id,
                "--tipo",
                tipo,
                "--datos",
                json.dumps(datos, ensure_ascii=False),
            ],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def _comparar(args: argparse.Namespace) -> dict:
    cmd = [PYTHON, str(COMPARADOR), "--json", "--umbral", str(args.umbral)]
    for fuente in args.fuente:
        cmd.extend(["--fuente", fuente])
    for respuestas in args.respuestas or []:
        cmd.extend(["--respuestas", respuestas])
    for flag, valor in (
        ("--repo", args.repo),
        ("--rama", args.rama),
        ("--token-env", args.token_env),
        ("--salida-dir", args.salida_dir),
        ("--nombre", args.nombre),
        ("--fecha", args.fecha),
    ):
        if valor:
            cmd.extend([flag, valor])
    cmd.extend(["--min-caracteres", str(args.min_caracteres)])
    cmd.extend(["--max-pares-pdf", str(args.max_pares_pdf)])
    cmd.extend(["--mostrar-cercanos", str(args.mostrar_cercanos)])
    if args.solo_entre_grupos:
        cmd.append("--solo-entre-grupos")
    if args.sin_pdf:
        cmd.append("--sin-pdf")
    if args.check:
        cmd.append("--check")
    try:
        proc = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "code": 1, "message": f"no se pudo ejecutar: {exc}"}
    try:
        datos = json.loads(proc.stdout)
    except json.JSONDecodeError:
        datos = {
            "status": "error",
            "code": proc.returncode or 1,
            "message": (proc.stdout or proc.stderr or "sin salida")[-800:],
        }
    datos.setdefault("code", proc.returncode)
    return datos


def _verificar(resultado: dict, sin_pdf: bool, check: bool) -> list[str]:
    """Comprueba que lo que la capa 3 dice haber medido está donde dice."""
    problemas: list[str] = []
    if check:
        roles = resultado.get("roles")
        if not isinstance(roles, list) or not roles:
            problemas.append("--check no reportó roles: no se validó ninguna fuente")
        return problemas

    pares = resultado.get("pares")
    comparaciones = resultado.get("comparaciones")
    unidades = resultado.get("unidades")
    if not isinstance(pares, int) or not isinstance(comparaciones, int):
        problemas.append("la capa 3 no reportó `pares` y `comparaciones`")
        pares = None
    if not isinstance(unidades, int) or unidades < 1:
        problemas.append("la capa 3 no reportó justificaciones comparadas (`unidades`)")
    elif isinstance(comparaciones, int):
        if comparaciones < 1 and unidades > 1:
            problemas.append(
                f"se compararon {unidades} justificaciones pero 0 comparaciones: "
                "revisar los filtros (¿--solo-entre-grupos con un solo cuestionario?)"
            )
        if isinstance(pares, int) and pares > comparaciones:
            problemas.append(
                f"pares={pares} no puede superar comparaciones={comparaciones}"
            )

    ruta_csv = resultado.get("csv")
    if not ruta_csv:
        problemas.append("la capa 3 no reportó `csv`")
    else:
        csv_path = Path(ruta_csv)
        if not csv_path.is_file():
            problemas.append(f"el CSV no existe: {csv_path}")
        else:
            try:
                with csv_path.open(newline="", encoding="utf-8") as fh:
                    filas = list(csv.DictReader(fh))
            except (OSError, csv.Error) as exc:
                problemas.append(f"el CSV no se pudo leer: {exc}")
            else:
                if isinstance(pares, int) and len(filas) != pares:
                    problemas.append(
                        f"el CSV tiene {len(filas)} fila(s) y la capa 3 "
                        f"reportó {pares} par(es)"
                    )

    ruta_tex = resultado.get("tex")
    if not ruta_tex:
        problemas.append("la capa 3 no reportó `tex`")
    else:
        tex_path = Path(ruta_tex)
        if not tex_path.is_file() or tex_path.stat().st_size < 512:
            problemas.append(f"el .tex no existe o está vacío: {tex_path}")
        elif "\\end{document}" not in tex_path.read_text(
            encoding="utf-8", errors="ignore"
        ):
            problemas.append(f"el .tex está truncado (sin \\end{{document}}): {tex_path}")

    if not sin_pdf:
        ruta_pdf = resultado.get("pdf")
        if not ruta_pdf:
            problemas.append("se pidió PDF y la capa 3 no reportó `pdf`")
        elif not Path(ruta_pdf).is_file():
            problemas.append(f"el PDF no existe: {ruta_pdf}")
        elif Path(ruta_pdf).stat().st_size < 2048:
            problemas.append(f"el PDF es sospechosamente pequeño: {ruta_pdf}")
        if resultado.get("pdf_ok") is False:
            problemas.append("la capa 3 reportó que el PDF no compiló")

    return problemas


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Compara las justificaciones de varios cuestionarios (p. ej. los roles "
            "de una semana) y emite JSON, CSV y PDF para que el docente decida."
        )
    )
    parser.add_argument(
        "--fuente",
        action="append",
        required=True,
        help="Markdown de un cuestionario. Repetir una vez por rol.",
    )
    parser.add_argument(
        "--respuestas",
        action="append",
        default=[],
        help="Archivo de respuestas de la fuente correspondiente (se empareja por orden).",
    )
    parser.add_argument("--repo", default=None, help="owner/repo privado de resultados.")
    parser.add_argument("--rama", default="main", help="Rama del repo.")
    parser.add_argument("--token-env", default=None, help="Variable con el token de lectura.")
    parser.add_argument("--umbral", type=float, default=0.85, help="Similitud mínima (0,1].")
    parser.add_argument(
        "--min-caracteres", type=int, default=40, help="Longitud mínima comparada."
    )
    parser.add_argument(
        "--solo-entre-grupos",
        action="store_true",
        help="Ignora los pares dentro del mismo cuestionario (ya los ve el acta).",
    )
    parser.add_argument(
        "--mostrar-cercanos", type=int, default=5, help="Pares de calibración (0 = ninguno)."
    )
    parser.add_argument(
        "--max-pares-pdf", type=int, default=40, help="Máximo de bloques en el PDF."
    )
    parser.add_argument("--salida-dir", default=None, help="Carpeta de salida.")
    parser.add_argument("--nombre", default="comparacion_cruzada", help="Nombre base.")
    parser.add_argument("--fecha", default=None, help="Fecha del informe (por defecto, hoy).")
    parser.add_argument("--sin-pdf", action="store_true", help="No generar el PDF.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Valida fuentes y umbrales sin descargar nada ni llamar a la API.",
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    parser.add_argument("--no-alert", action="store_true", help="Sin alerta audible.")
    args = parser.parse_args()

    run_id = run_state.run_id_de_la_corrida("comparar-justificaciones")
    ruta_estado = run_state.ruta_vista(run_id)
    _trazar(
        run_id,
        "flujo/inicio",
        {
            "fuentes": args.fuente,
            "umbral": args.umbral,
            "solo_entre_grupos": args.solo_entre_grupos,
            "check": args.check,
        },
    )

    resultado = _comparar(args)
    codigo = int(resultado.get("code", 1))
    problemas_verificacion: list[str] = []
    if codigo in (0, 5):
        problemas_verificacion = _verificar(resultado, args.sin_pdf, args.check)
        if problemas_verificacion:
            codigo = 1
            resultado["status"] = "error"
            resultado["message"] = "; ".join(problemas_verificacion)

    estado = "ok" if codigo == 0 else ("aviso" if codigo == 5 else "error")

    if ruta_estado is not None:
        run_state.escribir_vista(
            ruta_estado,
            {
                "run_id": run_id,
                "current_step": 1,
                "status": estado,
                "exit_code": codigo,
                "pares": resultado.get("pares"),
                "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            },
        )

    _trazar(
        run_id,
        "flujo/fin",
        {
            "status": estado,
            "exit_code": codigo,
            "pares": resultado.get("pares"),
            "comparaciones": resultado.get("comparaciones"),
            "unidades": resultado.get("unidades"),
            "verificacion": problemas_verificacion,
        },
    )
    if ruta_estado is not None:
        run_state.retirar_vista(ruta_estado)

    if args.json:
        if problemas_verificacion:
            resultado["problemas_verificacion"] = problemas_verificacion
        resultado["diagnostico"] = DIAGNOSTICO.get(codigo, "desconocido")
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    elif codigo in (0, 5):
        print(
            f"Comparación cruzada — {resultado.get('unidades')} justificación(es) "
            f"de {resultado.get('entregas')} entrega(s), "
            f"{resultado.get('comparaciones')} comparación(es)"
        )
        print(f"  pares >= {resultado.get('umbral')}: {resultado.get('pares')}")
        print(f"  CSV: {resultado.get('csv')}")
        if resultado.get("pdf"):
            print(f"  PDF: {resultado.get('pdf')}")
        for par in resultado.get("por_estudiante", []) or []:
            a, b = par["estudiantes"]
            print(
                f"    {par['ratio_maximo']:.3f} {par['ambito']}: "
                f"{a['rol']} {a['cedula']} <-> {b['rol']} {b['cedula']} "
                f"({len(par['items'])} par(es) de ítem)"
            )
        if codigo == 5:
            print(
                "  AVISO: hay prosa compartida; leerla antes de fijar la nota "
                "definitiva. No es prueba de copia."
            )
    else:
        print(
            f"FALLA ({codigo}): {resultado.get('message', DIAGNOSTICO.get(codigo, 'error'))}",
            file=sys.stderr,
        )
        for problema in problemas_verificacion:
            print(f"  - {problema}", file=sys.stderr)
        for aviso in resultado.get("avisos", []) or []:
            print(f"  ! {aviso}", file=sys.stderr)

    if codigo in (0, 5) and not args.no_alert:
        try:
            subprocess.run(
                [
                    PYTHON,
                    str(ALERTAR),
                    "success" if codigo == 0 else "waiting",
                    "--message",
                    (
                        "Comparación cruzada sin pares"
                        if codigo == 0
                        else f"{resultado.get('pares')} par(es) a revisar"
                    ),
                ],
                cwd=RAIZ,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    return codigo


if __name__ == "__main__":
    sys.exit(main())
