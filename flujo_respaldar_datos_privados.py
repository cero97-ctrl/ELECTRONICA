#!/usr/bin/env python3
"""flujo_respaldar_datos_privados.py — Capa 2: respalda cifrados los datos
académicos privados de los cursos de ELECTRONICA que GitHub no restaura.

SOP: directives/respaldar_datos_privados.yaml
Capa 3: execution/respaldar_datos_privados.py

No decide qué archivos son privados ni cómo se cifran: eso vive en la capa 3.
Aquí se validan las entradas, se invoca la exportación (o el dry-run o el
check), se verifica de forma independiente lo que la capa 3 dice haber dejado
en disco y se emite la alerta audible.

La passphrase se lee de un archivo 0600 fuera del repo, de ~/MEGA y del
destino; el flujo nunca imprime su contenido ni datos de estudiantes.

Uso:
    python3 flujo_respaldar_datos_privados.py --destino /ruta/respaldo --dry-run
    python3 flujo_respaldar_datos_privados.py --destino /ruta/respaldo
    python3 flujo_respaldar_datos_privados.py --destino /ruta/respaldo --check

Códigos: 0 ok · 1 E/S o verificación fallida · 2 uso inválido · 3 validación
rechazada (destino prohibido, passphrase inválida, respaldo existente sin
--forzar, check fallido).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EJECUCION = RAIZ / "execution"
PYTHON = sys.executable
RESPALDADOR = EJECUCION / "respaldar_datos_privados.py"
ALERTA = EJECUCION / "alert_user.py"

ARTEFACTOS = (
    "datos_privados_electronica.tar.gz.gpg",
    "SHA256SUMS",
    "README_RESTAURACION.md",
)
NOMBRE_PAQUETE = ARTEFACTOS[0]


def _error(
    codigo: int,
    problemas: list[str],
    args: argparse.Namespace,
    extra: dict | None = None,
) -> int:
    datos = {"status": "error", "code": codigo, "problemas": problemas}
    if extra:
        datos.update(extra)
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        for problema in problemas:
            print(f"error: {problema}", file=sys.stderr)
    return codigo


def _correr_respaldador(args: argparse.Namespace) -> dict:
    cmd = [
        PYTHON,
        str(RESPALDADOR),
        "--destino",
        args.destino,
        "--repo",
        args.repo,
        "--passphrase-file",
        args.passphrase_file,
    ]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.check:
        cmd.append("--check")
    if args.forzar:
        cmd.append("--forzar")
    cmd.append("--json")
    try:
        proc = subprocess.run(
            cmd, cwd=RAIZ, capture_output=True, text=True, timeout=1800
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


def _sha256(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _verificar_salida(datos: dict, args: argparse.Namespace) -> list[str]:
    """Comprueba de forma independiente lo que la capa 3 dice haber escrito.

    Exige carpeta 0700, tres artefactos 0600, SHA256SUMS que cubra el paquete
    cifrado y coincida con los bytes en disco, y una segunda pasada de `--check`
    que descifra en memoria y valida todos los miembros contra el manifiesto.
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
            problemas.append(f"{nombre} tiene modo {oct(modo)}; se esperaba 0o600")

    sumas = destino / "SHA256SUMS"
    paquete = destino / NOMBRE_PAQUETE
    if sumas.is_file() and paquete.is_file():
        try:
            lineas = sumas.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            problemas.append(f"no se pudo leer SHA256SUMS: {exc}")
            lineas = []
        cubierto = False
        for i, linea in enumerate(lineas, start=1):
            if not linea.strip():
                continue
            partes = linea.split("  ", 1)
            if len(partes) != 2:
                problemas.append(f"SHA256SUMS línea {i} mal formada")
                continue
            sha, nombre = partes
            if not re.fullmatch(r"[0-9a-f]{64}", sha):
                problemas.append(f"SHA256SUMS línea {i} tiene hash inválido")
                continue
            if nombre == NOMBRE_PAQUETE:
                cubierto = True
                try:
                    real = _sha256(paquete)
                except OSError as exc:
                    problemas.append(f"no se pudo leer el paquete cifrado: {exc}")
                    continue
                if real != sha:
                    problemas.append("SHA256SUMS no coincide con el paquete cifrado")
        if not cubierto:
            problemas.append(f"SHA256SUMS no cubre {NOMBRE_PAQUETE}")

    if not problemas:
        datos_check = _correr_respaldador(
            argparse.Namespace(
                destino=str(destino),
                repo=args.repo,
                passphrase_file=args.passphrase_file,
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
        for grupo in datos.get("por_curso", []):
            print(
                f"{grupo['archivos']:>6} archivos  {grupo['bytes']:>10} bytes  "
                f"{grupo['curso']}"
            )
        print(
            f"simulación: {datos['total_archivos']} archivos, "
            f"{datos['total_bytes']} bytes -> {datos['destino']} "
            "(no se escribió nada; no se listan rutas para no exponer datos)"
        )
    elif datos.get("verificado"):
        if datos.get("paquete"):
            print(
                f"respaldo cifrado exportado y verificado: "
                f"{datos['total_archivos']} archivos, "
                f"{datos['total_bytes']} bytes -> {datos['destino']}"
            )
            print(f"  paquete: {datos['paquete_sha256']}  {NOMBRE_PAQUETE}")
        else:
            print(
                f"respaldo cifrado verificado: {datos['total_archivos']} "
                f"archivos, {datos['total_bytes']} bytes -> {datos['destino']}"
            )
    for aviso in datos.get("avisos", []):
        print(f"  aviso: {aviso}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Respalda cifrados los datos privados de cursos (no versionados)."
    )
    parser.add_argument(
        "--destino",
        required=True,
        help="Carpeta del respaldo cifrado (fuera del repo, de ~/MEGA y de la passphrase).",
    )
    parser.add_argument(
        "--repo",
        default=str(RAIZ),
        help="Raíz del repositorio ELECTRONICA (por defecto, este repo).",
    )
    parser.add_argument(
        "--passphrase-file",
        default=str(Path.home() / ".respaldo_privado.pass"),
        help="Archivo 0600 con la passphrase de GPG (por defecto ~/.respaldo_privado.pass).",
    )
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument(
        "--dry-run",
        action="store_true",
        help="Resume los archivos que se respaldarían sin escribir ni cifrar.",
    )
    modo.add_argument(
        "--check",
        action="store_true",
        help="Verifica un respaldo cifrado existente descifrándolo en memoria.",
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

    if args.forzar and (args.dry_run or args.check):
        return _error(
            3,
            ["--forzar solo tiene sentido al exportar; no se combina con --dry-run ni --check"],
            args,
        )
    if not Path(args.repo).expanduser().is_dir():
        return _error(3, [f"el repositorio indicado no es un directorio: {args.repo}"], args)
    if args.check and not Path(args.destino).expanduser().is_dir():
        return _error(3, [f"el respaldo a verificar no existe: {args.destino}"], args)

    datos = _correr_respaldador(args)
    if datos.get("status") != "ok":
        codigo = int(datos.get("code") or 3)
        if codigo not in (1, 3):
            codigo = 3
        problemas = list(datos.get("problemas") or [])
        if not problemas:
            problemas = [datos.get("message") or "la capa 3 falló sin detalle"]
        return _error(
            codigo,
            problemas,
            args,
            extra={
                k: v for k, v in datos.items() if k in ("avisos", "destino")
            },
        )

    if not args.dry_run and not args.check:
        problemas = _verificar_salida(datos, args)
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
