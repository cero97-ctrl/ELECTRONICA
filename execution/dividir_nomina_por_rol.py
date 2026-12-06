#!/usr/bin/env python3
"""Capa 3: parte la nómina de un examen en una lista por rol (grupo).

Motivo: los cuatro Workers de un examen por roles se desplegaron con la MISMA
nómina, así que cualquier cédula podía entregar en cualquiera de los cuatro. El
«único intento» que garantiza el Worker es por cédula y por cuestionario, de modo
que cruzar de Worker devolvía otra calificación preliminar y permitía hasta
cuatro entregas por alumno eligiendo el cuestionario. En un examen cuyas claves
salieron concentradas en una letra, eso es la vía para sacar 10/10 sin estudiar.

Este script NO decide el reparto: lo recibe. Produce `alumnos_<rol>.csv` con las
MISMAS líneas de la nómina (cédula, apellidos, nombres) y solo los alumnos de ese
rol, para que `flujo_desplegar_worker_cuestionarios.py --nomina` reciba la lista
correcta y el acta de cada grupo se arme con sus propios inscritos.

Determinista: el mismo par (nómina, reparto) produce los mismos archivos byte a
byte y conserva el orden de la nómina. Una entrada incoherente no escribe nada
(todo o nada): cédula sin rol, rol desconocido, cédula repetida, cédula del
reparto que no está en la nómina o rol sin alumnos.

La regla de cédula es la de `execution/notas_definitivas.py` (la misma del Worker
y del acta); no se duplica aquí.

Uso:
    python3 execution/dividir_nomina_por_rol.py \\
        --nomina cursos/CYBERSEGURIDAD/evaluaciones/alumnos_cyberseguridad.csv \\
        --reparto cursos/CYBERSEGURIDAD/evaluaciones/alumnos_roles_s3.csv \\
        --dry-run --json

Sin `--dry-run` escribe `alumnos_<rol>.csv` junto a la nómina (o en
`--salida-dir`). Los nombres generados caen en `.gitignore`
(`cursos/*/evaluaciones/alumnos_*.csv`), así que no se publican.

Códigos de salida: 0 ok · 1 error de E/S · 3 entrada incoherente.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from execution.notas_definitivas import normalizar_cedula  # noqa: E402

ROLES_POR_DEFECTO = ("rojo", "azul", "purpura", "legal")
PLANTILLA = "alumnos_{rol}.csv"
# El acta (`leer_lista` de descargar_resultados.py) exige cabecera y columnas
# `cedula,nombre,grupo`; los `alumnos_<rol>.csv` del Worker son TSV sin cabecera
# y NO sirven como `--lista`. `--listas-dir` emite además `grupo_<N>.csv` con ese
# formato, donde N es la posición del rol en `--roles` (rojo=1, azul=2, …): el
# mismo mapa que usa el desplegar del Worker para el selector de grupo.
PLANTILLA_GRUPO = "grupo_{n}.csv"
CAMPOS_GRUPO = ("cedula", "nombre", "grupo")


def _campos(linea: str) -> list[str]:
    """Primera columna de una línea TSV/CSV/`;`, como lo lee el despliegue."""
    return re.split(r"[\t,;]", linea.strip())


def leer_nomina(ruta: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Devuelve `([(cédula, línea original)], avisos)` en el orden del archivo.

    Se ignoran las líneas sin cédula legible en la primera columna (encabezados,
    notas al pie). Una cédula repetida se conserva una sola vez —la primera— y se
    avisa, porque una nómina con dos líneas para el mismo alumno es un error de
    origen, no algo que deba pasar en silencio.
    """
    filas: list[tuple[str, str]] = []
    avisos: list[str] = []
    vistas: set[str] = set()
    for numero, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip():
            continue
        cedula = normalizar_cedula(_campos(linea)[0])
        if cedula is None:
            continue
        if cedula in vistas:
            avisos.append(f"nómina línea {numero}: cédula repetida {cedula} (se ignora)")
            continue
        vistas.add(cedula)
        filas.append((cedula, linea.rstrip()))
    if not filas:
        raise ValueError(
            "la nómina no tiene cédulas legibles en la primera columna "
            f"({ruta})"
        )
    return filas, avisos


def leer_reparto(
    ruta: Path, roles: tuple[str, ...] = ROLES_POR_DEFECTO
) -> tuple[list[tuple[int, str | None, str]], list[str]]:
    """Devuelve `([(línea, cédula normalizada o None, rol)], avisos)`.

    Una fila con la cédula ilegible y un rol válido en la segunda columna es un
    error del reparto y se conserva para que `dividir()` lo reporte; una fila con
    la cédula ilegible y un segundo campo que no es un rol (el encabezado
    `cedula,rol`) se ignora con aviso, porque un encabezado no es una asignación.
    """
    pares: list[tuple[int, str | None, str]] = []
    avisos: list[str] = []
    for numero, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip() or linea.lstrip().startswith("#"):
            continue
        campos = _campos(linea)
        if len(campos) < 2:
            avisos.append(f"reparto línea {numero}: faltan columnas (cedula,rol)")
            continue
        cedula = normalizar_cedula(campos[0])
        rol = campos[1].strip().lower()
        if cedula is None and rol not in roles:
            avisos.append(f"reparto línea {numero}: se ignora (parece encabezado)")
            continue
        pares.append((numero, cedula, rol))
    if not pares and not avisos:
        raise ValueError(f"el reparto no tiene filas (cedula,rol) ({ruta})")
    return pares, avisos


def dividir(
    nomina: list[tuple[str, str]],
    reparto: list[tuple[int, str | None, str]],
    roles: tuple[str, ...] = ROLES_POR_DEFECTO,
) -> dict:
    """Reparte la nómina por rol sin mutar las entradas.

    Devuelve `{"por_rol", "problemas", "total"}`. `por_rol` solo se llena cuando
    no hay problemas, y siempre en el orden de la nómina (no en el del reparto),
    que es lo que hace determinista la salida.
    """
    problemas: list[str] = []
    permitidos = set(roles)
    asignado: dict[str, str] = {}

    for numero, cedula, rol in reparto:
        if cedula is None:
            problemas.append(f"reparto línea {numero}: cédula ilegible")
            continue
        if rol not in permitidos:
            problemas.append(
                f"reparto línea {numero}: rol desconocido {rol!r} "
                f"(permitidos: {', '.join(roles)})"
            )
            continue
        if cedula in asignado:
            problemas.append(
                f"reparto línea {numero}: cédula repetida {cedula} "
                f"(ya asignada a {asignado[cedula]!r})"
            )
            continue
        asignado[cedula] = rol

    en_nomina = {cedula for cedula, _ in nomina}
    for cedula, rol in asignado.items():
        if cedula not in en_nomina:
            problemas.append(
                f"la cédula {cedula} (rol {rol!r}) del reparto no está en la nómina"
            )
    for cedula, _ in nomina:
        if cedula not in asignado:
            problemas.append(f"la cédula {cedula} de la nómina no tiene rol asignado")

    por_rol: dict[str, list[tuple[str, str]]] = {rol: [] for rol in roles}
    for cedula, linea in nomina:
        rol = asignado.get(cedula)
        if rol in por_rol:
            por_rol[rol].append((cedula, linea))
    for rol in roles:
        if not por_rol[rol]:
            problemas.append(f"el rol {rol!r} no tiene alumnos")

    if problemas:
        return {
            "por_rol": {rol: [] for rol in roles},
            "problemas": problemas,
            "total": len(nomina),
        }
    return {"por_rol": por_rol, "problemas": problemas, "total": len(nomina)}


def texto_lista(filas: list[tuple[str, str]]) -> str:
    """Serialización determinista: las líneas originales y un `\\n` final."""
    return "\n".join(linea for _, linea in filas) + "\n"


def escribir(
    por_rol: dict[str, list[tuple[str, str]]],
    salida_dir: Path,
    dry_run: bool = False,
) -> dict[str, dict]:
    """Escribe `alumnos_<rol>.csv`; devuelve `{rol: {archivo, n}}`."""
    escritos: dict[str, dict] = {}
    if not dry_run:
        salida_dir.mkdir(parents=True, exist_ok=True)
    for rol, filas in por_rol.items():
        ruta = salida_dir / PLANTILLA.format(rol=rol)
        if not dry_run:
            ruta.write_text(texto_lista(filas), encoding="utf-8")
        escritos[rol] = {"archivo": str(ruta), "n": len(filas)}
    return escritos


def nombre_de_linea(linea: str) -> str:
    """`cedula\\tapellidos\\tnombres` → «nombres apellidos», para el acta.

    La nómina oficial trae primero los apellidos; el acta y el Worker muestran
    el nombre de pila primero. Si la línea no tiene tres campos (nómina con otro
    formato), se usa lo que haya tras la cédula sin inventar nada.
    """
    campos = [c.strip() for c in re.split(r"[\t,;]", linea.strip())]
    partes = [c for c in campos[1:] if c]
    if len(partes) >= 2:
        return f"{partes[1]} {partes[0]}"
    return " ".join(partes)


def texto_grupo(filas: list[tuple[str, str]], grupo: int) -> str:
    """`cedula,nombre,grupo` con cabecera: el formato que `leer_lista` acepta.

    La cédula va normalizada (`V-…`) y el nombre de pila primero, para que el
    acta muestre lo mismo que el Worker. Determinista: mismo input → mismos
    bytes, en el orden de la nómina.
    """
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=list(CAMPOS_GRUPO), lineterminator="\n")
    escritor.writeheader()
    for cedula, linea in filas:
        escritor.writerow(
            {"cedula": cedula, "nombre": nombre_de_linea(linea), "grupo": grupo}
        )
    return salida.getvalue()


def escribir_listas_grupo(
    por_rol: dict[str, list[tuple[str, str]]],
    roles: tuple[str, ...],
    listas_dir: Path,
    dry_run: bool = False,
) -> dict[str, dict]:
    """Escribe `grupo_<N>.csv` (N = posición del rol en `roles`); devuelve el mapa."""
    escritos: dict[str, dict] = {}
    if not dry_run:
        listas_dir.mkdir(parents=True, exist_ok=True)
    for indice, rol in enumerate(roles, start=1):
        filas = por_rol.get(rol, [])
        ruta = listas_dir / PLANTILLA_GRUPO.format(n=indice)
        if not dry_run:
            ruta.write_text(texto_grupo(filas, indice), encoding="utf-8")
        escritos[rol] = {"grupo": indice, "archivo": str(ruta), "n": len(filas)}
    return escritos


def ejecutar(args: argparse.Namespace) -> tuple[int, dict]:
    """Corre el flujo y devuelve `(código, salida)`; no imprime."""
    roles = tuple(rol.strip().lower() for rol in args.roles.split(",") if rol.strip())
    if not roles:
        raise ValueError("--roles no puede quedar vacío")
    nomina, avisos_nomina = leer_nomina(Path(args.nomina))
    reparto, avisos_reparto = leer_reparto(Path(args.reparto), roles)

    resultado = dividir(nomina, reparto, roles)
    avisos = avisos_nomina + avisos_reparto
    problemas = resultado["problemas"]
    salida = {
        "status": "error" if problemas else ("dry-run" if args.dry_run else "ok"),
        "total": resultado["total"],
        "problemas": problemas,
        "avisos": avisos,
        "roles": {},
    }
    if problemas:
        return 3, salida

    salida_dir = Path(args.salida_dir) if args.salida_dir else Path(args.nomina).parent
    escritos = escribir(resultado["por_rol"], salida_dir, dry_run=args.dry_run)
    salida["roles"] = escritos
    if args.listas_dir:
        salida["listas_grupo"] = escribir_listas_grupo(
            resultado["por_rol"],
            roles,
            Path(args.listas_dir),
            dry_run=args.dry_run,
        )
    return 0, salida


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Divide la nómina de un examen en una lista por rol.",
    )
    parser.add_argument("--nomina", required=True, help="Nómina oficial (1.ª columna = cédula).")
    parser.add_argument("--reparto", required=True, help="CSV `cedula,rol` con el reparto.")
    parser.add_argument(
        "--salida-dir",
        default=None,
        help="Directorio de salida (por defecto, el de la nómina).",
    )
    parser.add_argument(
        "--listas-dir",
        default=None,
        help=(
            "Además de `alumnos_<rol>.csv`, escribe `grupo_<N>.csv` con cabecera "
            "`cedula,nombre,grupo` en este directorio: es el formato que el acta "
            "(`--lista` / `--listas-dir`) acepta. N = posición del rol en --roles."
        ),
    )
    parser.add_argument(
        "--roles",
        default=",".join(ROLES_POR_DEFECTO),
        help=f"Vocabulario cerrado de roles (por defecto: {','.join(ROLES_POR_DEFECTO)}).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Valida sin escribir.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args(argv)

    try:
        codigo, salida = ejecutar(args)
    except (OSError, ValueError) as exc:
        salida = {"status": "error", "message": str(exc), "problemas": [str(exc)]}
        if args.json:
            print(json.dumps(salida, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(salida, ensure_ascii=False, indent=2))
    elif codigo == 0:
        print(f"Nómina dividida: {salida['total']} alumnos")
        for rol, datos in salida["roles"].items():
            print(f"  {rol:<8} {datos['n']:>2}  {datos['archivo']}")
        for rol, datos in (salida.get("listas_grupo") or {}).items():
            print(f"  grupo {datos['grupo']}  {datos['n']:>2}  {datos['archivo']}")
        for aviso in salida["avisos"]:
            print(f"  aviso: {aviso}")
    else:
        print("error: la nómina no se dividió; no se escribió nada", file=sys.stderr)
        for problema in salida["problemas"]:
            print(f"  - {problema}", file=sys.stderr)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
