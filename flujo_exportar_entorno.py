#!/usr/bin/env python3
"""flujo_exportar_entorno.py — Capa 2: respalda credenciales y configuración
críticas del entorno de trabajo para la mudanza de ELECTRONICA.

SOP: directives/exportar_entorno.yaml
Capa 3: execution/exportar_entorno.py

No decide qué archivos son críticos ni cómo se empaquetan: eso vive en la capa
3. Aquí se validan las entradas, se invoca la exportación (o el dry-run o el
check), se verifica de forma independiente lo que la capa 3 dice haber dejado
en disco y se emite la alerta audible.

El respaldo lleva secretos en claro por decisión del operador (2026-12-18): el
flujo nunca imprime contenidos, solo rutas, tamaños y hashes.

Uso:
    python3 flujo_exportar_entorno.py --destino /ruta/respaldo --dry-run
    python3 flujo_exportar_entorno.py --destino /ruta/respaldo
    python3 flujo_exportar_entorno.py --destino /ruta/respaldo --check

Códigos: 0 ok · 1 E/S o verificación fallida · 2 uso inválido · 3 validación
rechazada (destino prohibido, fuente faltante, respaldo existente sin --forzar,
check fallido).
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EJECUCION = RAIZ / "execution"
PYTHON = sys.executable
EXPORTADOR = EJECUCION / "exportar_entorno.py"
ALERTA = EJECUCION / "alert_user.py"

ARTEFACTOS = (
    "opencode_credenciales.tar.gz",
    "MANIFEST.json",
    "SHA256SUMS",
    "README_RESTAURACION.md",
)

DIAGNOSTICO = {
    0: "respaldo exportado y verificado (o dry-run/check correcto)",
    1: "error de E/S, espacio insuficiente o verificación posterior fallida",
    2: "uso incorrecto (argumentos inválidos)",
    3: "validación rechazada (destino prohibido, fuente faltante, respaldo existente sin --forzar, check fallido)",
}


def _error(codigo: int, problemas: list[str], args: argparse.Namespace, extra: dict | None = None) -> int:
    datos = {"status": "error", "code": codigo, "problemas": problemas}
    if extra:
        datos.update(extra)
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        for problema in problemas:
            print(f"error: {problema}", file=sys.stderr)
    return codigo


def _correr_exportador(args: argparse.Namespace, argv_extra: list[str] | None = None) -> dict:
    cmd = [PYTHON, str(EXPORTADOR), "--destino", args.destino]
    if args.home:
        cmd.extend(["--home", args.home])
    if args.env:
        cmd.extend(["--env", args.env])
    if args.dry_run:
        cmd.append("--dry-run")
    if args.check:
        cmd.append("--check")
    if args.forzar:
        cmd.append("--forzar")
    if argv_extra:
        cmd.extend(argv_extra)
    cmd.append("--json")
    try:
        proc = subprocess.run(
            cmd, cwd=RAIZ, capture_output=True, text=True, timeout=600
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "status": "error",
            "code": 1,
            "problemas": [f"no se pudo ejecutar la capa 3: {exc}"],
        }
    try:
        datos = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {
            "status": "error",
            "code": proc.returncode if proc.returncode != 0 else 1,
            "problemas": [
                "la capa 3 no devolvió JSON: "
                + ((proc.stdout or "") + (proc.stderr or "") or "sin salida")[-800:]
            ],
        }
    if not isinstance(datos, dict):
        return {
            "status": "error",
            "code": 1,
            "problemas": ["la capa 3 devolvió un JSON que no es un objeto"],
        }
    datos.setdefault("code", proc.returncode)
    return datos


def _modo(ruta: Path) -> int:
    return stat.S_IMODE(os.stat(ruta).st_mode)


def _verificar_salida(datos: dict) -> list[str]:
    """Comprueba de forma independiente lo que la capa 3 dice haber escrito.

    No confía solo en el `verificado: true` de la capa 3: exige los cuatro
    artefactos con modo 0600, la carpeta en 0700, el manifiesto coherente con
    el paquete real y una segunda pasada de `--check` en verde.
    """
    problemas: list[str] = []
    ruta_dest = datos.get("destino")
    if not ruta_dest:
        return ["la capa 3 no reportó `destino`"]
    destino = Path(ruta_dest)
    if not destino.is_dir():
        return [f"el destino no existe o no es un directorio: {destino}"]
    if _modo(destino) != 0o700:
        problemas.append(
            f"la carpeta destino tiene modo {oct(_modo(destino))}; se esperaba 0o700"
        )
    for nombre in ARTEFACTOS:
        ruta = destino / nombre
        if not ruta.is_file():
            problemas.append(f"falta el artefacto: {nombre}")
            continue
        modo = _modo(ruta)
        if modo != 0o600:
            problemas.append(
                f"{nombre} tiene modo {oct(modo)}; se esperaba 0o600"
            )
    try:
        manifiesto = json.loads((destino / "MANIFEST.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        problemas.append(f"MANIFEST.json ilegible: {exc}")
        manifiesto = None
    if isinstance(manifiesto, dict):
        paquete = destino / "opencode_credenciales.tar.gz"
        if paquete.is_file():
            tam_real = paquete.stat().st_size
            if manifiesto.get("paquete_bytes") != tam_real:
                problemas.append(
                    f"MANIFEST.json declara paquete_bytes={manifiesto.get('paquete_bytes')} "
                    f"y el paquete pesa {tam_real}"
                )
        for campo in ("paquete", "paquete_bytes", "paquete_sha256", "archivos"):
            if campo not in manifiesto:
                problemas.append(f"MANIFEST.json no tiene el campo `{campo}`")
        if manifiesto.get("total_archivos") != len(manifiesto.get("archivos", [])):
            problemas.append("total_archivos no coincide con la lista de archivos")
    elif manifiesto is not None:
        problemas.append("MANIFEST.json no es un objeto JSON")

    if not problemas:
        datos_check = _correr_exportador(
            argparse.Namespace(
                destino=str(destino),
                home=datos.get("home"),
                env=None,
                dry_run=False,
                check=True,
                forzar=False,
                json=False,
            )
        )
        if datos_check.get("status") != "ok":
            problemas.extend(
                "check independiente: " + p
                for p in datos_check.get("problemas", ["falló sin detalle"])
            )
    return problemas


def _avisar() -> None:
    try:
        subprocess.run(
            [PYTHON, str(ALERTA), "success"],
            cwd=RAIZ,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _imprimir_humano(datos: dict) -> None:
    if datos.get("dry_run"):
        for e in datos.get("entradas", []):
            print(f"{e['bytes']:>10}  {e['archivo']}")
        print(
            f"simulación: {datos['total_archivos']} archivos, "
            f"{datos['total_bytes']} bytes -> {datos['destino']} "
            "(no se escribió nada)"
        )
    elif datos.get("verificado"):
        if datos.get("paquete"):
            print(
                f"respaldo exportado y verificado: {datos['total_archivos']} "
                f"archivos, {datos['total_bytes']} bytes -> {datos['destino']}"
            )
            print(f"  paquete: {datos['paquete_sha256']}  opencode_credenciales.tar.gz")
        else:
            print(
                f"respaldo verificado: {datos['total_archivos']} archivos, "
                f"{datos['total_bytes']} bytes -> {datos['destino']}"
            )
    for aviso in datos.get("avisos", []):
        print(f"  aviso: {aviso}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Respalda credenciales y configuración crítica del entorno."
    )
    parser.add_argument(
        "--destino",
        required=True,
        help="Carpeta del respaldo (fuera del repo y de ~/MEGA).",
    )
    parser.add_argument(
        "--home",
        default=None,
        help="Home del que leer las fuentes (por defecto, el actual).",
    )
    parser.add_argument(
        "--env",
        default=None,
        help="Ruta del .env del repositorio (por defecto, el de este repo).",
    )
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument(
        "--dry-run",
        action="store_true",
        help="Lista los archivos que se empaquetarían sin escribir nada.",
    )
    modo.add_argument(
        "--check",
        action="store_true",
        help="Verifica un respaldo existente contra su manifiesto.",
    )
    parser.add_argument(
        "--forzar",
        action="store_true",
        help="Reemplaza los artefactos de un respaldo existente en el destino.",
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    parser.add_argument(
        "--no-alert",
        action="store_true",
        help="No emitir la alerta audible de éxito.",
    )
    args = parser.parse_args()

    # Validación previa barata: existencia de las fuentes que el usuario pudo
    # haber cambiado de sitio. La validación de destino y symlinks vive en la
    # capa 3 (fuente única de esa regla).
    if args.forzar and (args.dry_run or args.check):
        return _error(
            3, ["--forzar solo tiene sentido al exportar; no se combina con --dry-run ni --check"], args
        )
    if args.home and not Path(args.home).expanduser().is_dir():
        return _error(3, [f"el home indicado no es un directorio: {args.home}"], args)
    if args.check and not Path(args.destino).expanduser().is_dir():
        return _error(3, [f"el respaldo a verificar no existe: {args.destino}"], args)

    datos = _correr_exportador(args)
    if datos.get("status") != "ok":
        codigo = int(datos.get("code") or 3)
        if codigo not in (1, 3):
            codigo = 3
        problemas = list(datos.get("problemas") or [])
        if not problemas:
            problemas = [datos.get("message") or "la capa 3 falló sin detalle"]
        return _error(codigo, problemas, args, extra={
            k: v for k, v in datos.items() if k in ("avisos", "destino")
        })

    if not args.dry_run and not args.check:
        problemas = _verificar_salida(datos)
        if problemas:
            return _error(1, problemas, args, extra={"destino": datos.get("destino")})
        if not datos.get("verificado"):
            return _error(
                1,
                ["la capa 3 reportó ok pero no marcó el respaldo como verificado"],
                args,
            )

    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        _imprimir_humano(datos)

    if not args.no_alert and not args.dry_run:
        _avisar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
