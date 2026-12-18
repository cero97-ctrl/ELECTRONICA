#!/usr/bin/env python3
"""respaldar_datos_privados.py — Capa 3: empaqueta y cifra los datos privados
de los cursos de ELECTRONICA que GitHub no puede restaurar.

Qué respalda (ver directives/respaldar_datos_privados.yaml):
- Todo archivo bajo `cursos/` que no esté versionado en git: ignorados
  (bancos de preguntas, resultados, actas, notas definitivas, justificaciones,
  nóminas, PDFs privados) y no rastreados (p. ej. material web local).
- No respalda archivos trackeados (vuelven con `git clone`), ni .venv, .tmp,
  chroma_db, node_modules, Proyectos ni dependencias regenerables.

Seguridad:
- El tar.gz plano es determinista (orden alfabético, mtime=0, uid/gid=0,
  archivos 0600, directorios 0700) e incluye MANIFEST.json.
- Se cifra con GPG simétrico AES-256 usando una passphrase leída desde un
  archivo 0600 fuera del repo, de ~/MEGA y del destino. El cifrado en sí no es
  determinista (GPG usa sal/IV aleatorios en cada ejecución): lo verificable
  es el tar plano descifrado contra su manifiesto.
- Nunca se imprime el contenido de los archivos ni la passphrase.

Uso:
    python3 execution/respaldar_datos_privados.py --destino /home/cero/RESPALDO_PRIVADO_ELECTRONICA --dry-run
    python3 execution/respaldar_datos_privados.py --destino /home/cero/RESPALDO_PRIVADO_ELECTRONICA
    python3 execution/respaldar_datos_privados.py --destino /home/cero/RESPALDO_PRIVADO_ELECTRONICA --check
    python3 execution/respaldar_datos_privados.py --destino /home/cero/RESPALDO_PRIVADO_ELECTRONICA --forzar

Códigos de salida: 0 ok · 1 E/S, GPG o espacio insuficiente · 2 uso inválido
(argparse) · 3 validación rechazada (destino/passphrase prohibidos, repo sin
archivos privados, respaldo existente sin --forzar, check fallido).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

EJECUCION = Path(__file__).resolve().parent
RAIZ = EJECUCION.parent
if str(EJECUCION) not in sys.path:
    sys.path.insert(0, str(EJECUCION))

from exportar_entorno import construir_paquete  # noqa: E402  (reutiliza el tar determinista)

EXIT_OK = 0
EXIT_IO = 1
EXIT_VALIDACION = 3

VERSION_MANIFIESTO = 1
NOMBRE_PAQUETE = "datos_privados_electronica.tar.gz.gpg"
NOMBRE_SUMAS = "SHA256SUMS"
NOMBRE_LEEME = "README_RESTAURACION.md"
NOMBRE_MANIFIESTO = "MANIFEST.json"
ARTEFACTOS = (NOMBRE_PAQUETE, NOMBRE_SUMAS, NOMBRE_LEEME)
PREFIJO = "cursos"
PASS_DEFAULT = Path.home() / ".respaldo_privado.pass"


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
    passphrase_file: str | Path | None = None,
) -> tuple[Path, list[str]]:
    """Resuelve el destino y rechaza rutas que expondrían datos privados."""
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
    if passphrase_file is not None:
        pass_real = Path(passphrase_file).expanduser().resolve()
        if _dentro_de(pass_real, dest):
            problemas.append(
                "el archivo de passphrase no puede estar dentro del destino del respaldo"
            )
        if pass_real == dest:
            problemas.append("el destino no puede ser el archivo de passphrase")
    return dest, problemas


def validar_passphrase(
    passphrase_file: str | Path,
    repo: Path = RAIZ,
    home: Path | None = None,
    destino: Path | None = None,
) -> tuple[Path, list[str]]:
    """Valida el archivo de passphrase sin leerlo en voz alta ni imprimirlo."""
    home_real = Path(home).expanduser().resolve() if home is not None else Path.home()
    repo_real = Path(repo).expanduser().resolve()
    mega = home_real / "MEGA"
    original = Path(passphrase_file).expanduser()
    problemas: list[str] = []
    if original.is_symlink():
        problemas.append("el archivo de passphrase no puede ser un symlink")
    try:
        ruta = original.resolve()
    except OSError as exc:
        return original, [f"no se pudo resolver el archivo de passphrase: {exc}"]
    if _dentro_de(ruta, repo_real):
        problemas.append("el archivo de passphrase no puede estar dentro del repositorio")
    if _dentro_de(ruta, mega):
        problemas.append("el archivo de passphrase no puede estar dentro de ~/MEGA")
    if destino is not None and _dentro_de(ruta, destino):
        problemas.append("el archivo de passphrase no puede estar dentro del respaldo")
    if not ruta.exists():
        problemas.append(f"no existe el archivo de passphrase: {ruta}")
        return ruta, problemas
    if not ruta.is_file():
        problemas.append(f"el archivo de passphrase no es un archivo regular: {ruta}")
        return ruta, problemas
    try:
        modo = stat.S_IMODE(ruta.stat().st_mode)
    except OSError as exc:
        problemas.append(f"no se pudieron leer los permisos de la passphrase: {exc}")
        return ruta, problemas
    if modo & 0o077:
        problemas.append(
            f"el archivo de passphrase tiene permisos inseguros ({oct(modo)}); "
            "se requiere 0600 o 0400"
        )
    try:
        contenido = ruta.read_text(encoding="utf-8")
    except OSError as exc:
        problemas.append(f"no se pudo leer el archivo de passphrase: {exc}")
        return ruta, problemas
    if not contenido.strip():
        problemas.append("el archivo de passphrase está vacío")
    return ruta, problemas


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        timeout=120,
    )


def recolectar_privados(repo: Path = RAIZ) -> tuple[list[dict], list[str], list[str]]:
    """Devuelve (entradas, avisos, problemas) de lo no versionado en cursos/.

    Usa git para clasificar: los archivos trackeados ya viven en GitHub y no
    se duplican. Incluye ignorados y no rastreados bajo `cursos/`.
    """
    repo_real = Path(repo).expanduser().resolve()
    entradas: list[dict] = []
    avisos: list[str] = []
    problemas: list[str] = []
    if not repo_real.is_dir():
        return entradas, avisos, [f"el repositorio indicado no es un directorio: {repo_real}"]
    cursos = repo_real / PREFIJO
    if not cursos.is_dir():
        return entradas, avisos, [f"no existe el directorio de cursos: {repo_real / PREFIJO}"]

    try:
        proc = _git(repo_real, "rev-parse", "--show-toplevel")
    except (OSError, subprocess.SubprocessError) as exc:
        return entradas, avisos, [f"no se pudo consultar git en el repositorio: {exc}"]
    if proc.returncode != 0:
        return entradas, avisos, [
            f"el repositorio no es un árbol de trabajo git: {repo_real}"
        ]
    toplevel = Path(proc.stdout.decode("utf-8", "replace").strip()).resolve()
    if toplevel != repo_real:
        return entradas, avisos, [
            f"el repositorio indicado no es la raíz del árbol git ({toplevel})"
        ]

    rutas: set[str] = set()
    for extra in (
        ("ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", PREFIJO),
        ("ls-files", "--others", "--exclude-standard", "-z", "--", PREFIJO),
    ):
        try:
            proc = _git(repo_real, *extra)
        except (OSError, subprocess.SubprocessError) as exc:
            problemas.append(f"no se pudo listar archivos con git: {exc}")
            return entradas, avisos, problemas
        if proc.returncode != 0:
            detalle = proc.stderr.decode("utf-8", "replace").strip()
            problemas.append(f"git ls-files falló: {detalle or proc.returncode}")
            return entradas, avisos, problemas
        for rel in proc.stdout.decode("utf-8", "replace").split("\0"):
            if rel:
                rutas.add(rel)

    vistos: set[str] = set()
    for rel in sorted(rutas):
        rel_posix = Path(rel).as_posix()
        partes = Path(rel_posix).parts
        if not rel_posix.startswith(PREFIJO + "/") or ".." in partes:
            avisos.append(f"ruta fuera de {PREFIJO}/ omitida: {rel}")
            continue
        ruta = repo_real / rel_posix
        if ruta.is_symlink():
            avisos.append(f"symlink omitido: {rel_posix}")
            continue
        if not ruta.is_file():
            avisos.append(f"no regular omitido: {rel_posix}")
            continue
        try:
            datos = ruta.read_bytes()
        except OSError as exc:
            problemas.append(f"no se pudo leer {rel_posix}: {exc}")
            continue
        if rel_posix in vistos:
            problemas.append(f"ruta repetida: {rel_posix}")
            continue
        vistos.add(rel_posix)
        entradas.append(
            {
                "archivo": rel_posix,
                "bytes": len(datos),
                "sha256": sha256_datos(datos),
                "datos": datos,
            }
        )

    entradas.sort(key=lambda e: e["archivo"])
    if not entradas and not problemas:
        problemas.append(
            f"no hay archivos no versionados bajo {PREFIJO}/ que respaldar"
        )
    return entradas, sorted(set(avisos)), problemas


def construir_manifiesto(entradas: list[dict]) -> dict:
    archivos = [
        {"archivo": e["archivo"], "bytes": e["bytes"], "sha256": e["sha256"]}
        for e in sorted(entradas, key=lambda e: e["archivo"])
    ]
    return {
        "version": VERSION_MANIFIESTO,
        "herramienta": "execution/respaldar_datos_privados.py",
        "origen": f"{PREFIJO}/ (archivos no versionados en git)",
        "total_archivos": len(archivos),
        "total_bytes": sum(a["bytes"] for a in archivos),
        "archivos": archivos,
    }


def resumen_por_curso(entradas: list[dict]) -> list[dict]:
    """Agrupa por curso sin exponer rutas ni nombres de archivos."""
    grupos: dict[str, dict] = {}
    for e in entradas:
        partes = e["archivo"].split("/")
        curso = "/".join(partes[:3]) if len(partes) >= 3 else PREFIJO
        grupo = grupos.setdefault(curso, {"curso": curso, "archivos": 0, "bytes": 0})
        grupo["archivos"] += 1
        grupo["bytes"] += int(e["bytes"])
    return [grupos[k] for k in sorted(grupos)]


def construir_paquete_plano(entradas: list[dict]) -> tuple[bytes, dict]:
    """tar.gz plano determinista con MANIFEST.json incluido."""
    manifiesto = construir_manifiesto(entradas)
    manifiesto_bytes = (
        json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    entradas_tar = list(entradas) + [
        {
            "archivo": NOMBRE_MANIFIESTO,
            "bytes": len(manifiesto_bytes),
            "sha256": sha256_datos(manifiesto_bytes),
            "datos": manifiesto_bytes,
        }
    ]
    return construir_paquete(entradas_tar), manifiesto


def _entorno_gpg(gnupghome: Path | None) -> dict:
    env = os.environ.copy()
    if gnupghome is not None:
        env["GNUPGHOME"] = str(gnupghome)
    return env


def cifrar_gpg(
    datos: bytes, passphrase_file: Path, gnupghome: Path | None = None
) -> bytes:
    cmd = [
        "gpg",
        "--batch",
        "--yes",
        "--quiet",
        "--pinentry-mode",
        "loopback",
        "--passphrase-file",
        str(passphrase_file),
        "--symmetric",
        "--cipher-algo",
        "AES256",
        "--s2k-mode",
        "3",
        "--s2k-digest-algo",
        "SHA512",
        "--s2k-count",
        "65011712",
        "--output",
        "-",
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=datos,
            capture_output=True,
            timeout=600,
            env=_entorno_gpg(gnupghome),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"no se pudo ejecutar gpg para cifrar: {exc}") from exc
    if proc.returncode != 0:
        detalle = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(
            "gpg falló al cifrar: " + (detalle[-1] if detalle else f"código {proc.returncode}")
        )
    return proc.stdout


def descifrar_gpg(
    datos: bytes, passphrase_file: Path, gnupghome: Path | None = None
) -> bytes:
    cmd = [
        "gpg",
        "--batch",
        "--quiet",
        "--pinentry-mode",
        "loopback",
        "--passphrase-file",
        str(passphrase_file),
        "--decrypt",
        "--output",
        "-",
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=datos,
            capture_output=True,
            timeout=600,
            env=_entorno_gpg(gnupghome),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"no se pudo ejecutar gpg para descifrar: {exc}") from exc
    if proc.returncode != 0:
        raise ValueError(
            "no se pudo descifrar el paquete (passphrase incorrecta o archivo alterado)"
        )
    return proc.stdout


def texto_leeme() -> str:
    return f"""# Respaldo cifrado de datos privados de cursos / ELECTRONICA

Contiene **datos académicos privados** (bancos de preguntas, actas, notas
definitivas, justificaciones, nóminas y material no versionado de `cursos/`),
cifrados con GPG simétrico AES-256. No incluye el código del repositorio (se
recupera con `git clone`), ni credenciales (están en su propio respaldo).

Mantén esta carpeta en `0700` y los archivos en `0600`. La passphrase vive
**fuera** de esta carpeta; si la pierdes, el respaldo es irrecuperable.

## Verificar antes de restaurar

```bash
sha256sum -c {NOMBRE_SUMAS}
python3 flujo_respaldar_datos_privados.py --check --destino "$PWD" \\
  --passphrase-file ~/.respaldo_privado.pass
```

`--check` descifra en memoria, comprueba `{NOMBRE_MANIFIESTO}` y cada archivo
contra su SHA-256. Devuelve `0` si todo coincide y `3` si algo falta, cambió o
la passphrase no descifra.

## Restaurar

```bash
TMP=$(mktemp -d)
gpg --batch --pinentry-mode loopback --passphrase-file ~/.respaldo_privado.pass \\
  --decrypt --output "$TMP/{NOMBRE_PAQUETE[:-4]}" {NOMBRE_PAQUETE}
tar -xzf "$TMP/{NOMBRE_PAQUETE[:-4]}" -C "$TMP"
cp -a "$TMP/{PREFIJO}/." /ruta/al/repo/ELECTRONICA/{PREFIJO}/
rm -rf "$TMP"
```

Reemplaza `~/.respaldo_privado.pass` por la ruta real de tu archivo de
passphrase. El `MANIFEST.json` queda dentro del tar para auditar archivos y
hashes sin exponer el listado fuera del cifrado.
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
    repo: Path,
    passphrase_file: Path,
    forzar: bool = False,
    dry_run: bool = False,
    gnupghome: Path | None = None,
) -> dict:
    if destino.exists() and not destino.is_dir():
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": [f"el destino existe y no es un directorio: {destino}"],
        }
    _, problemas_pass = validar_passphrase(
        passphrase_file, repo=repo, destino=destino
    )
    if problemas_pass:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": problemas_pass,
        }
    entradas, avisos, problemas = recolectar_privados(repo)
    if problemas:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": problemas,
            "avisos": avisos,
        }

    if dry_run:
        return {
            "status": "ok",
            "code": EXIT_OK,
            "dry_run": True,
            "destino": str(destino),
            "total_archivos": len(entradas),
            "total_bytes": sum(e["bytes"] for e in entradas),
            "por_curso": resumen_por_curso(entradas),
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
    necesario = total_entrada * 2 + 16 * 1024 * 1024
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

    try:
        plano, manifiesto = construir_paquete_plano(entradas)
        cifrado = cifrar_gpg(plano, passphrase_file, gnupghome=gnupghome)
    except (RuntimeError, OSError, ValueError) as exc:
        return {
            "status": "error",
            "code": EXIT_IO,
            "problemas": [str(exc)],
            "avisos": avisos + avisos_destino,
        }
    paquete_sha = sha256_datos(cifrado)
    sumas = f"{paquete_sha}  {NOMBRE_PAQUETE}\n".encode("utf-8")
    leeme = texto_leeme().encode("utf-8")

    try:
        destino.mkdir(parents=True, exist_ok=True)
        os.chmod(destino, 0o700)
        _escribir_atomico(destino / NOMBRE_PAQUETE, cifrado, 0o600)
        _escribir_atomico(destino / NOMBRE_SUMAS, sumas, 0o600)
        _escribir_atomico(destino / NOMBRE_LEEME, leeme, 0o600)
    except OSError as exc:
        return {
            "status": "error",
            "code": EXIT_IO,
            "problemas": [f"error de E/S al escribir el respaldo en {destino}: {exc}"],
            "avisos": avisos + avisos_destino,
        }

    verificacion = verificar(destino, passphrase_file, gnupghome=gnupghome)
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
        "paquete_bytes": len(cifrado),
        "paquete_sha256": paquete_sha,
        "sha256sums": str(destino / NOMBRE_SUMAS),
        "readme": str(destino / NOMBRE_LEEME),
        "forzado": bool(forzar and existentes),
        "verificado": True,
        "avisos": avisos + avisos_destino,
    }


def _verificar_tar(plano: bytes) -> dict:
    """Verifica el tar plano descifrado contra su MANIFEST.json interno."""
    problemas: list[str] = []
    esperado: dict[str, tuple[int, str]] = {}
    real: dict[str, tuple[int, str]] = {}
    manifiesto = None
    try:
        with tarfile.open(fileobj=BytesIO(plano), mode="r:gz") as tf:
            for miembro in tf.getmembers():
                if miembro.isdir():
                    if miembro.mode != 0o700:
                        problemas.append(
                            f"directorio con modo inesperado: {miembro.name}"
                        )
                    continue
                if not miembro.isfile():
                    problemas.append(f"miembro no regular en el paquete: {miembro.name}")
                    continue
                nombre = miembro.name
                if (
                    nombre.startswith("/")
                    or ".." in Path(nombre).parts
                    or not (
                        nombre == NOMBRE_MANIFIESTO
                        or nombre.startswith(PREFIJO + "/")
                    )
                ):
                    problemas.append(f"ruta inesperada dentro del paquete: {nombre}")
                    continue
                if miembro.mode != 0o600:
                    problemas.append(f"archivo con modo inesperado: {nombre}")
                if miembro.mtime != 0 or miembro.uid != 0 or miembro.gid != 0:
                    problemas.append(f"metadatos no deterministas en: {nombre}")
                extraido = tf.extractfile(miembro)
                datos = extraido.read() if extraido is not None else b""
                if len(datos) != miembro.size:
                    problemas.append(f"tamaño inconsistente dentro del paquete: {nombre}")
                    continue
                if nombre == NOMBRE_MANIFIESTO:
                    try:
                        manifiesto = json.loads(datos.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        problemas.append(f"{NOMBRE_MANIFIESTO} ilegible: {exc}")
                else:
                    real[nombre] = (miembro.size, sha256_datos(datos))
    except (tarfile.TarError, OSError, EOFError) as exc:
        return {"status": "error", "code": EXIT_VALIDACION, "problemas": [f"paquete ilegible: {exc}"]}

    if not isinstance(manifiesto, dict):
        problemas.append(f"falta o no es objeto {NOMBRE_MANIFIESTO}")
        return {"status": "error", "code": EXIT_VALIDACION, "problemas": problemas}
    for campo in ("version", "total_archivos", "total_bytes", "archivos"):
        if campo not in manifiesto:
            problemas.append(f"{NOMBRE_MANIFIESTO} no tiene el campo `{campo}`")
    archivos = manifiesto.get("archivos")
    if not isinstance(archivos, list) or not archivos:
        problemas.append(f"{NOMBRE_MANIFIESTO} no lista archivos")
        archivos = []
    for i, item in enumerate(archivos):
        if not isinstance(item, dict):
            problemas.append(f"{NOMBRE_MANIFIESTO} archivos[{i}] no es un objeto")
            continue
        nombre = item.get("archivo")
        tam = item.get("bytes")
        sha = item.get("sha256")
        if (
            not isinstance(nombre, str)
            or not nombre.startswith(PREFIJO + "/")
            or nombre.startswith("/")
            or ".." in Path(nombre).parts
        ):
            problemas.append(f"{NOMBRE_MANIFIESTO} archivos[{i}] tiene ruta inválida")
            continue
        if not isinstance(tam, int) or tam < 0:
            problemas.append(f"{NOMBRE_MANIFIESTO} archivos[{i}] tiene bytes inválidos")
            continue
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            problemas.append(f"{NOMBRE_MANIFIESTO} archivos[{i}] tiene sha256 inválido")
            continue
        if nombre in esperado:
            problemas.append(f"{NOMBRE_MANIFIESTO} duplica la entrada {nombre}")
            continue
        esperado[nombre] = (tam, sha)
    if manifiesto.get("total_archivos") != len(esperado):
        problemas.append("total_archivos no coincide con la lista de archivos")
    if manifiesto.get("total_bytes") != sum(t for t, _ in esperado.values()):
        problemas.append("total_bytes no coincide con la suma de tamaños")

    for nombre in sorted(set(esperado) - set(real)):
        problemas.append(f"falta en el paquete: {nombre}")
    for nombre in sorted(set(real) - set(esperado)):
        problemas.append(f"sobra en el paquete (no está en el manifiesto): {nombre}")
    for nombre in sorted(set(esperado) & set(real)):
        if esperado[nombre] != real[nombre]:
            problemas.append(f"archivo alterado dentro del paquete: {nombre}")

    if problemas:
        return {"status": "error", "code": EXIT_VALIDACION, "problemas": problemas}
    return {
        "status": "ok",
        "code": EXIT_OK,
        "total_archivos": len(esperado),
        "total_bytes": sum(t for t, _ in esperado.values()),
    }


def verificar(
    destino: Path,
    passphrase_file: Path,
    gnupghome: Path | None = None,
) -> dict:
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
            "problemas": ["faltan archivos del respaldo: " + ", ".join(faltan)],
        }
    ruta_manifiesto = destino / NOMBRE_PAQUETE
    try:
        lineas_sumas = (destino / NOMBRE_SUMAS).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": [f"no se pudo leer {NOMBRE_SUMAS}: {exc}"],
        }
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
    if NOMBRE_PAQUETE not in cubiertos:
        problemas.append(f"{NOMBRE_SUMAS} no cubre {NOMBRE_PAQUETE}")

    try:
        cifrado = ruta_manifiesto.read_bytes()
    except OSError as exc:
        problemas.append(f"no se pudo leer {NOMBRE_PAQUETE}: {exc}")
        return {
            "status": "error",
            "code": EXIT_IO,
            "destino": str(destino),
            "problemas": problemas,
        }
    try:
        plano = descifrar_gpg(cifrado, passphrase_file, gnupghome=gnupghome)
    except ValueError as exc:
        problemas.append(str(exc))
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": problemas,
        }
    resultado_tar = _verificar_tar(plano)
    if resultado_tar.get("status") != "ok":
        problemas.extend(resultado_tar.get("problemas", []))
        return {
            "status": "error",
            "code": EXIT_VALIDACION,
            "destino": str(destino),
            "problemas": problemas,
        }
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
        "total_archivos": resultado_tar["total_archivos"],
        "total_bytes": resultado_tar["total_bytes"],
        "paquete_sha256": sha256_datos(cifrado),
        "verificado": True,
    }


def _emitir(resultado: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return
    if resultado.get("status") == "ok":
        if resultado.get("dry_run"):
            for grupo in resultado.get("por_curso", []):
                print(
                    f"{grupo['archivos']:>6} archivos  {grupo['bytes']:>10} bytes  "
                    f"{grupo['curso']}"
                )
            print(
                f"simulación: {resultado['total_archivos']} archivos, "
                f"{resultado['total_bytes']} bytes -> {resultado['destino']} "
                "(no se escribió nada; no se listan rutas para no exponer datos)"
            )
        elif resultado.get("verificado"):
            if resultado.get("paquete"):
                print(
                    f"respaldo cifrado exportado y verificado: "
                    f"{resultado['total_archivos']} archivos, "
                    f"{resultado['total_bytes']} bytes -> {resultado['destino']}"
                )
                print(f"  paquete: {resultado['paquete_sha256']}  {NOMBRE_PAQUETE}")
            else:
                print(
                    f"respaldo cifrado verificado: {resultado['total_archivos']} "
                    f"archivos, {resultado['total_bytes']} bytes -> {resultado['destino']}"
                )
        for aviso in resultado.get("avisos", []):
            print(f"  aviso: {aviso}")
    else:
        for problema in resultado.get("problemas", []):
            print(f"error: {problema}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Respalda cifrados los datos privados de cursos (no versionados en git)."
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
        default=str(PASS_DEFAULT),
        help="Archivo 0600 con la passphrase de GPG (por defecto ~/.respaldo_privado.pass).",
    )
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument(
        "--dry-run",
        action="store_true",
        help="Lista los archivos que se respaldarían sin escribir nada.",
    )
    modo.add_argument(
        "--check",
        action="store_true",
        help="Verifica un respaldo existente descifrándolo en memoria.",
    )
    parser.add_argument(
        "--forzar",
        action="store_true",
        help="Reemplaza los artefactos de un respaldo existente en el destino.",
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args(argv)

    repo = Path(args.repo).expanduser()
    pass_file = Path(args.passphrase_file).expanduser()
    home = Path.home()
    destino, problemas = validar_destino(
        args.destino, repo=repo, home=home, passphrase_file=pass_file
    )
    if problemas:
        resultado = {"status": "error", "code": EXIT_VALIDACION, "problemas": problemas}
        _emitir(resultado, args.json)
        return EXIT_VALIDACION
    _, problemas_pass = validar_passphrase(
        pass_file, repo=repo, home=home, destino=destino
    )
    if problemas_pass:
        resultado = {
            "status": "error",
            "code": EXIT_VALIDACION,
            "problemas": problemas_pass,
        }
        _emitir(resultado, args.json)
        return EXIT_VALIDACION

    if args.check:
        resultado = verificar(destino, pass_file)
    else:
        resultado = exportar(
            destino, repo, pass_file, forzar=args.forzar, dry_run=args.dry_run
        )
    _emitir(resultado, args.json)
    return int(resultado.get("code", EXIT_IO))


if __name__ == "__main__":
    raise SystemExit(main())
