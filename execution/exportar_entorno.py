#!/usr/bin/env python3
"""exportar_entorno.py — Capa 3: empaqueta las credenciales y la configuración
críticas del entorno para la mudanza de ELECTRONICA.

Qué respalda (conjunto crítico, ver directives/exportar_entorno.yaml):
- ~/.config/opencode/            (sin node_modules: derivado y reconstruible)
- ~/.local/share/opencode/auth.json
- ~/.config/gh/hosts.yml
- ~/.ssh/
- ~/.claude/skills/
- ~/.agents/skills/              (opcional: se omite con aviso si no existe)
- <repo>/.env                    (claves de los scripts de execution/)

Qué NO respalda: .venv/, .tmp/, chroma_db/, opencode.db (historial de 1,5 GB;
no es credencial), node_modules/ ni symlinks.

Decisión del operador (2026-12-18): SIN cifrado, en una carpeta fuera del repo
y fuera de ~/MEGA: /home/cero/RESPALDO_OPENCODE. El script igualmente rechaza
cualquier destino dentro del repo, dentro de ~/MEGA o dentro de las fuentes.

El paquete es determinista: mismo contenido de entrada -> mismos bytes del
tar.gz, del manifiesto y de SHA256SUMS (mtime=0, uid/gid=0, orden alfabético,
modo 0600 en archivos y 0700 en directorios). Nunca imprime valores secretos.

Uso:
    python3 execution/exportar_entorno.py --destino /home/cero/RESPALDO_OPENCODE --dry-run
    python3 execution/exportar_entorno.py --destino /home/cero/RESPALDO_OPENCODE
    python3 execution/exportar_entorno.py --destino /home/cero/RESPALDO_OPENCODE --check
    python3 execution/exportar_entorno.py --destino /home/cero/RESPALDO_OPENCODE --forzar

Códigos de salida: 0 ok · 1 E/S o espacio insuficiente · 2 uso inválido
(argparse) · 3 validación rechazada (destino prohibido, origen crítico
faltante, respaldo existente sin --forzar, --check con faltante o alterado).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

EJECUCION = Path(__file__).resolve().parent
RAIZ = EJECUCION.parent

EXIT_OK = 0
EXIT_IO = 1
EXIT_VALIDACION = 3

VERSION_MANIFIESTO = 1
NOMBRE_PAQUETE = "opencode_credenciales.tar.gz"
NOMBRE_MANIFIESTO = "MANIFEST.json"
NOMBRE_SUMAS = "SHA256SUMS"
NOMBRE_LEEME = "README_RESTAURACION.md"
ARTEFACTOS = (NOMBRE_PAQUETE, NOMBRE_MANIFIESTO, NOMBRE_SUMAS, NOMBRE_LEEME)

#: Directorios que nunca entran al respaldo aunque aparezcan dentro de una
#: fuente crítica (son derivados o repositorios con historia).
EXCLUSIONES = frozenset(
    {"node_modules", ".git", ".venv", ".tmp", "chroma_db", "__pycache__"}
)

#: Archivos obligatorios relativos a $HOME -> ruta dentro del paquete.
ARCHIVOS_OBLIGATORIOS = (
    (".local/share/opencode/auth.json", "home/.local/share/opencode/auth.json"),
    (".config/gh/hosts.yml", "home/.config/gh/hosts.yml"),
)

#: Directorios: (relativo a $HOME, prefijo en el paquete, obligatorio).
DIRECTORIOS = (
    (".config/opencode", "home/.config/opencode", True),
    (".ssh", "home/.ssh", True),
    (".claude/skills", "home/.claude/skills", True),
    (".agents/skills", "home/.agents/skills", False),
)

#: Subrutas de las fuentes: el destino no puede caer dentro de ninguna.
SUBRUTAS_FUENTE = (
    ".config/opencode",
    ".local/share/opencode",
    ".config/gh",
    ".ssh",
    ".claude/skills",
    ".agents/skills",
)


def sha256_datos(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def sha256_archivo(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _dentro_de(hijo: Path, padre: Path) -> bool:
    return hijo == padre or padre in hijo.parents


def validar_destino(
    destino: str | Path,
    repo: Path = RAIZ,
    home: Path | None = None,
) -> tuple[Path, list[str]]:
    """Resuelve el destino y devuelve (ruta, problemas de validación).

    Resuelve symlinks antes de comprobar: un enlace que apunte a ~/MEGA o al
    repo se rechaza igual que la ruta literal.
    """
    home_real = Path(home).expanduser().resolve() if home is not None else Path.home()
    repo_real = Path(repo).expanduser().resolve()
    mega = home_real / "MEGA"
    try:
        dest = Path(destino).expanduser().resolve()
    except OSError as exc:
        return Path(destino).expanduser().absolute(), [
            f"no se pudo resolver el destino: {exc}"
        ]

    problemas: list[str] = []
    if _dentro_de(dest, repo_real):
        problemas.append(
            "el destino no puede estar dentro del repositorio ELECTRONICA "
            "(git lo publicaría)"
        )
    if _dentro_de(dest, mega):
        problemas.append(
            "el destino no puede estar dentro de ~/MEGA (lo sincroniza MEGA)"
        )
    if dest == home_real:
        problemas.append("el destino no puede ser la carpeta personal")
    if dest == Path("/"):
        problemas.append("el destino no puede ser la raíz del sistema")
    for rel in SUBRUTAS_FUENTE:
        if _dentro_de(dest, home_real / rel):
            problemas.append(
                f"el destino no puede estar dentro de la fuente crítica ~/{rel}"
            )
    return dest, problemas


def recolectar(
    home: Path, env_path: Path
) -> tuple[list[dict], list[str], list[str]]:
    """Lee las fuentes críticas y devuelve (entradas, avisos, problemas).

    Cada entrada lleva `archivo` (ruta dentro del tar), `bytes`, `sha256` y
    `datos` (bytes). Nunca se imprime el contenido.
    """
    entradas: list[dict] = []
    avisos: list[str] = []
    problemas: list[str] = []
    vistos: set[str] = set()

    def agregar(arcname: str, datos: bytes) -> None:
        if arcname in vistos:
            problemas.append(f"ruta repetida en el paquete: {arcname}")
            return
        vistos.add(arcname)
        entradas.append(
            {
                "archivo": arcname,
                "bytes": len(datos),
                "sha256": sha256_datos(datos),
                "datos": datos,
            }
        )

    for rel, arcname in ARCHIVOS_OBLIGATORIOS:
        ruta = home / rel
        if not ruta.exists():
            problemas.append(f"falta archivo crítico: ~/{rel}")
            continue
        if ruta.is_symlink():
            problemas.append(f"archivo crítico es un symlink (no se sigue): ~/{rel}")
            continue
        if not ruta.is_file():
            problemas.append(f"archivo crítico no es un archivo regular: ~/{rel}")
            continue
        try:
            agregar(arcname, ruta.read_bytes())
        except OSError as exc:
            problemas.append(f"no se pudo leer ~/{rel}: {exc}")

    if not env_path.exists():
        problemas.append(f"falta archivo crítico: {env_path}")
    elif env_path.is_symlink():
        problemas.append(f"archivo crítico es un symlink (no se sigue): {env_path}")
    elif not env_path.is_file():
        problemas.append(f"archivo crítico no es un archivo regular: {env_path}")
    else:
        try:
            agregar("repo/.env", env_path.read_bytes())
        except OSError as exc:
            problemas.append(f"no se pudo leer {env_path}: {exc}")

    for rel, _arcbase, obligatorio in DIRECTORIOS:
        base = home / rel
        if not base.exists():
            if obligatorio:
                problemas.append(f"falta directorio crítico: ~/{rel}")
            else:
                avisos.append(f"omitido (no existe): ~/{rel}")
            continue
        if base.is_symlink():
            problemas.append(f"directorio crítico es un symlink (no se sigue): ~/{rel}")
            continue
        if not base.is_dir():
            problemas.append(f"la fuente crítica no es un directorio: ~/{rel}")
            continue
        for root, dirs, files in os.walk(base, followlinks=False):
            root_path = Path(root)
            conservar: list[str] = []
            for d in sorted(dirs):
                if d in EXCLUSIONES:
                    continue
                dp = root_path / d
                if dp.is_symlink():
                    avisos.append(
                        f"symlink omitido: {dp.relative_to(home).as_posix()}"
                    )
                    continue
                conservar.append(d)
            dirs[:] = conservar
            for f in sorted(files):
                fp = root_path / f
                if fp.is_symlink():
                    avisos.append(f"symlink omitido: {fp.relative_to(home).as_posix()}")
                    continue
                if not fp.is_file():
                    avisos.append(
                        f"no regular omitido: {fp.relative_to(home).as_posix()}"
                    )
                    continue
                try:
                    datos = fp.read_bytes()
                except OSError as exc:
                    problemas.append(
                        f"no se pudo leer {fp.relative_to(home).as_posix()}: {exc}"
                    )
                    continue
                arcname = f"home/{fp.relative_to(home).as_posix()}"
                agregar(arcname, datos)

    entradas.sort(key=lambda e: e["archivo"])
    return entradas, sorted(set(avisos)), problemas


def construir_paquete(entradas: list[dict]) -> bytes:
    """tar.gz determinista: mismas entradas -> mismos bytes."""
    ficheros = sorted(entradas, key=lambda e: e["archivo"])
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tf:
        dirs: set[str] = set()
        for e in ficheros:
            partes = e["archivo"].split("/")[:-1]
            for i in range(1, len(partes) + 1):
                dirs.add("/".join(partes[:i]))
        for d in sorted(dirs):
            info = tarfile.TarInfo(name=d)
            info.type = tarfile.DIRTYPE
            info.mode = 0o700
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tf.addfile(info)
        for e in ficheros:
            datos = e["datos"]
            info = tarfile.TarInfo(name=e["archivo"])
            info.size = len(datos)
            info.mode = 0o600
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tf.addfile(info, io.BytesIO(datos))
    gz_buf = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=gz_buf, mtime=0, compresslevel=9
    ) as gz:
        gz.write(buf.getvalue())
    return gz_buf.getvalue()


def construir_manifiesto(entradas: list[dict], paquete: bytes) -> dict:
    archivos = [
        {"archivo": e["archivo"], "bytes": e["bytes"], "sha256": e["sha256"]}
        for e in sorted(entradas, key=lambda e: e["archivo"])
    ]
    return {
        "version": VERSION_MANIFIESTO,
        "herramienta": "execution/exportar_entorno.py",
        "paquete": NOMBRE_PAQUETE,
        "paquete_bytes": len(paquete),
        "paquete_sha256": sha256_datos(paquete),
        "total_archivos": len(archivos),
        "total_bytes": sum(a["bytes"] for a in archivos),
        "archivos": archivos,
    }


def texto_leeme() -> str:
    return f"""# Respaldo de credenciales y configuración de OpenCode / ELECTRONICA

Este directorio contiene **credenciales en texto claro** (decisión explícita del
operador, 2026-12-18, sin cifrado). Mantenlo con permisos `0700` en la carpeta y
`0600` en los archivos, muévelo a un disco externo cifrado cuando lo tengas y
bórralo de `~/` una vez verificado allí. Nunca lo subas al repositorio, a MEGA
ni a un chat.

## Contenido

- `{NOMBRE_PAQUETE}` — archivo tar.gz determinista con:
  - `home/.config/opencode/` (sin `node_modules/`)
  - `home/.local/share/opencode/auth.json`
  - `home/.config/gh/hosts.yml`
  - `home/.ssh/`
  - `home/.claude/skills/`
  - `home/.agents/skills/` (si existía)
  - `repo/.env` (el `.env` del repositorio ELECTRONICA)
- `{NOMBRE_MANIFIESTO}` — tamaño y SHA-256 de cada archivo empaquetado, más el
  hash y el tamaño del paquete.
- `{NOMBRE_SUMAS}` — hashes de `{NOMBRE_PAQUETE}` y `{NOMBRE_MANIFIESTO}` para
  `sha256sum -c`.
- `{NOMBRE_LEEME}` — este archivo.

No incluye `.venv/`, `.tmp/`, `chroma_db/`, `node_modules/` ni `opencode.db`
(historial de sesiones, 1,5 GB; no es credencial).

## Verificar antes de restaurar

```bash
cd /ruta/al/RESPALDO_OPENCODE
sha256sum -c {NOMBRE_SUMAS}
python3 flujo_exportar_entorno.py --check --destino "$PWD"
```

`--check` recalcula el hash del paquete y de cada miembro del tar contra
`{NOMBRE_MANIFIESTO}`. Devuelve `0` si todo coincide y `3` si falta o cambió
algo.

## Restaurar

```bash
TMP=$(mktemp -d)
tar -xzf {NOMBRE_PAQUETE} -C "$TMP"
install -d -m 700 ~/.config/opencode ~/.local/share/opencode ~/.config/gh ~/.ssh ~/.claude/skills
cp -a "$TMP/home/.config/opencode/." ~/.config/opencode/
cp -a "$TMP/home/.local/share/opencode/auth.json" ~/.local/share/opencode/auth.json
cp -a "$TMP/home/.config/gh/hosts.yml" ~/.config/gh/hosts.yml
cp -a "$TMP/home/.ssh/." ~/.ssh/
cp -a "$TMP/home/.claude/skills/." ~/.claude/skills/
cp -a "$TMP/repo/.env" /ruta/al/repo/ELECTRONICA/.env
chmod 600 ~/.local/share/opencode/auth.json ~/.config/gh/hosts.yml ~/.config/opencode/service.json ~/.ssh/id_ed25519 /ruta/al/repo/ELECTRONICA/.env
chmod 700 ~/.ssh ~/.config/opencode
rm -rf "$TMP"
```

- `~/.config/opencode/node_modules/` no viaja: si se quieren tipos en el editor,
  reinstalar con `npm install` dentro de `~/.config/opencode/` (opcional).
- Si `gh` falla con 401 tras arranque en frío, renovar con
  `gh auth login --hostname github.com --git-protocol ssh --with-token --insecure-storage`
  y comprobar que `~/.config/gh/hosts.yml` queda en `0600`.
- El `auth.json` incluye los proveedores del motor de OpenCode; el `.env` del
  repo es para los scripts de `execution/` (son claves distintas).
"""


def _escribir_atomico(ruta: Path, datos: bytes, modo: int = 0o600) -> None:
    fd, tmp_name = tempfile.mkstemp(
        dir=str(ruta.parent), prefix=f".{ruta.name}.", suffix=".tmp"
    )
    try:
        os.fchmod(fd, modo)
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_name, modo)
        os.replace(tmp_name, ruta)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _artefactos_existentes(dest: Path) -> list[str]:
    if not dest.is_dir():
        return []
    return [n for n in ARTEFACTOS if (dest / n).exists()]


def _siguiente_ancestro_existente(dest: Path) -> Path:
    actual = dest
    while not actual.exists() and actual != actual.parent:
        actual = actual.parent
    return actual


def exportar(
    destino: Path,
    home: Path,
    env_path: Path,
    forzar: bool = False,
    dry_run: bool = False,
) -> dict:
    if destino.exists() and not destino.is_dir():
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": [f"el destino existe y no es un directorio: {destino}"],
        }

    entradas, avisos, problemas = recolectar(home, env_path)
    if problemas:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": problemas,
        }

    if dry_run:
        return {
            "status": "ok",
            "code": EXIT_OK,
            "dry_run": True,
            "destino": str(destino),
            "total_archivos": len(entradas),
            "total_bytes": sum(e["bytes"] for e in entradas),
            "entradas": [
                {"archivo": e["archivo"], "bytes": e["bytes"]} for e in entradas
            ],
            "avisos": avisos,
        }

    existentes = _artefactos_existentes(destino)
    if existentes and not forzar:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": [
                "el destino ya contiene artefactos del respaldo ("
                + ", ".join(existentes)
                + "); usar --forzar para reemplazarlos"
            ],
            "avisos": avisos,
        }

    avisos_destino: list[str] = []
    if destino.is_dir():
        ajenos = sorted(
            p.name for p in destino.iterdir() if p.name not in ARTEFACTOS
        )
        if ajenos:
            avisos_destino.append(
                "el destino contiene archivos ajenos al respaldo (no se tocan): "
                + ", ".join(ajenos[:20])
                + (" ..." if len(ajenos) > 20 else "")
            )

    total_entrada = sum(e["bytes"] for e in entradas)
    necesario = total_entrada * 2 + 2 * 1024 * 1024
    ancestro = _siguiente_ancestro_existente(destino)
    try:
        libre = shutil.disk_usage(ancestro).free
    except OSError as exc:
        return {
            "status": "error",
            "code": EXIT_IO,
            "problemas": [f"no se pudo consultar espacio libre en {ancestro}: {exc}"],
            "avisos": avisos + avisos_destino,
        }
    if libre < necesario:
        return {
            "status": "error",
            "code": EXIT_IO,
            "problemas": [
                f"espacio libre insuficiente en {ancestro}: {libre} B libres, "
                f"se necesitan al menos {necesario} B"
            ],
            "avisos": avisos + avisos_destino,
        }

    paquete = construir_paquete(entradas)
    manifiesto = construir_manifiesto(entradas, paquete)
    manifiesto_bytes = (
        json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    sumas = (
        f"{sha256_datos(paquete)}  {NOMBRE_PAQUETE}\n"
        f"{sha256_datos(manifiesto_bytes)}  {NOMBRE_MANIFIESTO}\n"
    ).encode("utf-8")
    leeme = texto_leeme().encode("utf-8")

    try:
        destino.mkdir(parents=True, exist_ok=True)
        os.chmod(destino, 0o700)
        _escribir_atomico(destino / NOMBRE_PAQUETE, paquete, 0o600)
        _escribir_atomico(destino / NOMBRE_MANIFIESTO, manifiesto_bytes, 0o600)
        _escribir_atomico(destino / NOMBRE_SUMAS, sumas, 0o600)
        _escribir_atomico(destino / NOMBRE_LEEME, leeme, 0o600)
    except OSError as exc:
        return {
            "status": "error",
            "code": EXIT_IO,
            "problemas": [f"error de E/S al escribir el respaldo en {destino}: {exc}"],
            "avisos": avisos + avisos_destino,
        }

    verificacion = verificar(destino)
    if verificacion.get("status") != "ok":
        return {
            "status": "error",
            "code": EXIT_IO,
            "problemas": [
                "autoverificación posterior a la escritura falló: "
                + "; ".join(verificacion.get("problemas", []))
            ],
            "avisos": avisos + avisos_destino,
        }

    return {
        "status": "ok",
        "code": EXIT_OK,
        "destino": str(destino),
        "total_archivos": manifiesto["total_archivos"],
        "total_bytes": manifiesto["total_bytes"],
        "paquete": str(destino / NOMBRE_PAQUETE),
        "paquete_bytes": manifiesto["paquete_bytes"],
        "paquete_sha256": manifiesto["paquete_sha256"],
        "manifest": str(destino / NOMBRE_MANIFIESTO),
        "sha256sums": str(destino / NOMBRE_SUMAS),
        "readme": str(destino / NOMBRE_LEEME),
        "forzado": bool(forzar and existentes),
        "verificado": True,
        "avisos": avisos + avisos_destino,
    }


def verificar(destino: Path) -> dict:
    problemas: list[str] = []
    if not destino.is_dir():
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": [f"el respaldo no existe o no es un directorio: {destino}"],
        }

    faltan = [n for n in ARTEFACTOS if not (destino / n).is_file()]
    if faltan:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": [
                "faltan archivos del respaldo: " + ", ".join(faltan)
            ],
        }

    try:
        manifiesto = json.loads(
            (destino / NOMBRE_MANIFIESTO).read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": [f"MANIFEST.json ilegible: {exc}"],
        }

    if not isinstance(manifiesto, dict):
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": ["MANIFEST.json no es un objeto JSON"],
        }
    for campo in ("paquete", "paquete_bytes", "paquete_sha256", "archivos"):
        if campo not in manifiesto:
            problemas.append(f"MANIFEST.json no tiene el campo `{campo}`")
    archivos = manifiesto.get("archivos")
    if not isinstance(archivos, list) or not archivos:
        problemas.append("MANIFEST.json no lista archivos")
        archivos = []

    esperado: dict[str, tuple[int, str]] = {}
    for i, item in enumerate(archivos):
        if not isinstance(item, dict):
            problemas.append(f"MANIFEST.json archivos[{i}] no es un objeto")
            continue
        nombre = item.get("archivo")
        tam = item.get("bytes")
        sha = item.get("sha256")
        if (
            not isinstance(nombre, str)
            or not nombre
            or nombre.startswith("/")
            or ".." in Path(nombre).parts
        ):
            problemas.append(f"MANIFEST.json archivos[{i}] tiene ruta inválida")
            continue
        if not isinstance(tam, int) or tam < 0:
            problemas.append(f"MANIFEST.json archivos[{i}] tiene bytes inválidos")
            continue
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            problemas.append(f"MANIFEST.json archivos[{i}] tiene sha256 inválido")
            continue
        if nombre in esperado:
            problemas.append(f"MANIFEST.json duplica la entrada {nombre}")
            continue
        esperado[nombre] = (tam, sha)

    if manifiesto.get("paquete") != NOMBRE_PAQUETE:
        problemas.append(
            f"MANIFEST.json declara un paquete distinto de {NOMBRE_PAQUETE}"
        )

    ruta_paquete = destino / NOMBRE_PAQUETE
    try:
        tam_paquete = ruta_paquete.stat().st_size
        sha_paquete = sha256_archivo(ruta_paquete)
    except OSError as exc:
        problemas.append(f"no se pudo leer {NOMBRE_PAQUETE}: {exc}")
        tam_paquete, sha_paquete = -1, ""
    if manifiesto.get("paquete_bytes") != tam_paquete:
        problemas.append(
            "MANIFEST.json paquete_bytes no coincide con el paquete en disco"
        )
    if manifiesto.get("paquete_sha256") != sha_paquete:
        problemas.append(
            "MANIFEST.json paquete_sha256 no coincide con el paquete en disco"
        )

    try:
        lineas_sumas = (destino / NOMBRE_SUMAS).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        lineas_sumas = []
        problemas.append(f"no se pudo leer {NOMBRE_SUMAS}: {exc}")
    cubiertos: set[str] = set()
    for i, linea in enumerate(lineas_sumas, start=1):
        if not linea.strip():
            continue
        partes = linea.split("  ", 1)
        if len(partes) != 2:
            problemas.append(f"{NOMBRE_SUMAS} línea {i} mal formada")
            continue
        sha, nombre = partes
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            problemas.append(f"{NOMBRE_SUMAS} línea {i} tiene hash inválido")
            continue
        if "/" in nombre or nombre in ("", ".", ".."):
            problemas.append(f"{NOMBRE_SUMAS} línea {i} apunta fuera del respaldo")
            continue
        archivo = destino / nombre
        if not archivo.is_file():
            problemas.append(f"{NOMBRE_SUMAS} referencia un archivo ausente: {nombre}")
            continue
        try:
            if sha256_archivo(archivo) != sha:
                problemas.append(f"{NOMBRE_SUMAS}: hash no coincide para {nombre}")
        except OSError as exc:
            problemas.append(f"no se pudo verificar {nombre}: {exc}")
            continue
        cubiertos.add(nombre)
    for obligatorio in (NOMBRE_PAQUETE, NOMBRE_MANIFIESTO):
        if obligatorio not in cubiertos:
            problemas.append(f"{NOMBRE_SUMAS} no cubre {obligatorio}")

    real: dict[str, tuple[int, str]] = {}
    tar_ilegible = False
    try:
        with tarfile.open(ruta_paquete, "r:gz") as tf:
            for miembro in tf.getmembers():
                if miembro.isdir():
                    continue
                if not miembro.isfile():
                    problemas.append(
                        f"miembro no regular en el paquete: {miembro.name}"
                    )
                    continue
                nombre = miembro.name
                if nombre.startswith("/") or ".." in Path(nombre).parts:
                    problemas.append(f"ruta insegura dentro del paquete: {nombre}")
                    continue
                extraido = tf.extractfile(miembro)
                datos = extraido.read() if extraido is not None else b""
                if len(datos) != miembro.size:
                    problemas.append(
                        f"tamaño inconsistente dentro del paquete: {nombre}"
                    )
                    continue
                real[nombre] = (miembro.size, sha256_datos(datos))
    except (OSError, tarfile.TarError, EOFError) as exc:
        problemas.append(f"paquete ilegible: {exc}")
        tar_ilegible = True

    if not tar_ilegible:
        for nombre in sorted(set(esperado) - set(real)):
            problemas.append(f"falta en el paquete: {nombre}")
        for nombre in sorted(set(real) - set(esperado)):
            problemas.append(f"sobra en el paquete (no está en el manifiesto): {nombre}")
        for nombre in sorted(set(esperado) & set(real)):
            if esperado[nombre] != real[nombre]:
                problemas.append(f"archivo alterado dentro del paquete: {nombre}")

    if problemas:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": problemas,
        }
    return {
        "status": "ok",
        "code": EXIT_OK,
        "destino": str(destino),
        "total_archivos": len(esperado),
        "total_bytes": sum(t for t, _ in esperado.values()),
        "paquete_sha256": sha_paquete,
        "verificado": True,
    }


def _emitir(resultado: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return
    if resultado.get("status") == "ok":
        if resultado.get("dry_run"):
            for e in resultado.get("entradas", []):
                print(f"{e['bytes']:>10}  {e['archivo']}")
            print(
                f"simulación: {resultado['total_archivos']} archivos, "
                f"{resultado['total_bytes']} bytes -> {resultado['destino']} "
                "(no se escribió nada)"
            )
        elif resultado.get("verificado"):
            if resultado.get("paquete"):
                print(
                    f"respaldo exportado y verificado: {resultado['total_archivos']} "
                    f"archivos, {resultado['total_bytes']} bytes -> "
                    f"{resultado['destino']}"
                )
                print(f"  paquete: {resultado['paquete_sha256']}  {NOMBRE_PAQUETE}")
            else:
                print(
                    f"respaldo verificado: {resultado['total_archivos']} archivos, "
                    f"{resultado['total_bytes']} bytes -> {resultado['destino']}"
                )
        for aviso in resultado.get("avisos", []):
            print(f"  aviso: {aviso}")
    else:
        for problema in resultado.get("problemas", []):
            print(f"error: {problema}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Respalda las credenciales y configuración críticas del entorno."
    )
    parser.add_argument(
        "--destino",
        required=True,
        help="Carpeta del respaldo (fuera del repo y de ~/MEGA).",
    )
    parser.add_argument(
        "--home",
        default=str(Path.home()),
        help="Home del que leer las fuentes (por defecto, el actual).",
    )
    parser.add_argument(
        "--env",
        default=str(RAIZ / ".env"),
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
    args = parser.parse_args(argv)

    home = Path(args.home).expanduser()
    env_path = Path(args.env).expanduser()
    destino, problemas = validar_destino(args.destino, repo=RAIZ, home=home)
    if problemas:
        resultado = {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": problemas,
        }
        _emitir(resultado, args.json)
        return EXIT_VALIDACION

    if args.check:
        resultado = verificar(destino)
    else:
        resultado = exportar(
            destino, home, env_path, forzar=args.forzar, dry_run=args.dry_run
        )
    _emitir(resultado, args.json)
    return int(resultado.get("code", EXIT_IO))


if __name__ == "__main__":
    raise SystemExit(main())
