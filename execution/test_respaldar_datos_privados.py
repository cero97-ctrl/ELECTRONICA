#!/usr/bin/env python3
"""Pruebas del respaldo cifrado de datos privados de cursos.

Sin red y sin datos reales de estudiantes: todo se construye en un temporal.
Fija el contrato que hace utilizable el respaldo:

- solo entran archivos no versionados bajo `cursos/` (ignorados + untracked);
- nunca entran archivos rastreados, symlinks ni nada fuera de `cursos/`;
- el destino no puede caer dentro del repo, de ~/MEGA ni de la passphrase;
- la passphrase debe ser un archivo 0600/0400 fuera de esas rutas;
- el tar plano es determinista y lleva `MANIFEST.json` con hashes;
- el cifrado AES-256 descifra con la passphrase correcta y falla con otra;
- `--dry-run` no escribe ni lista rutas; `--check` detecta faltante o alterado;
- exportar sin `--forzar` sobre un respaldo existente devuelve 3 y preserva
  archivos ajenos en el destino.

Ejecutar: python3 execution/test_respaldar_datos_privados.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
FALLOS: list[str] = []
PRUEBAS = 0
SECRETO_PLAINTEXT = "ALUMNO-PRUEBA-V-12345678-NOTA-9.5-DATO-PRIVADO"
PASSPHRASE = "frase-de-prueba-solo-para-fixture-0123456789"


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if condicion:
        print(f"  ok   {nombre}")
    else:
        print(f"  FALLA {nombre}" + (f" -- {detalle}" if detalle else ""))
        FALLOS.append(nombre)


def _cargar(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


F = _cargar("respaldar_datos_privados_bajo_test", RAIZ / "execution/respaldar_datos_privados.py")


def _modo(ruta: Path) -> int:
    return stat.S_IMODE(os.stat(ruta).st_mode)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )


def _fixture_repo(base: Path) -> tuple[Path, dict[str, Path]]:
    repo = base / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "prueba@example.invalid")
    _git(repo, "config", "user.name", "Prueba")
    (repo / ".gitignore").write_text(
        "cursos/CURSO_A/evaluaciones/resultados/\n"
        "cursos/CURSO_A/evaluaciones/banco_preguntas.yaml\n"
        "cursos/CURSO_A/evaluaciones/alumnos_*.csv\n",
        encoding="utf-8",
    )
    curso = repo / "cursos/CURSO_A"
    resultados = curso / "evaluaciones/resultados/SEMANA_01"
    resultados.mkdir(parents=True)
    (curso / "curso.yaml").write_text("nombre: Curso A\n", encoding="utf-8")
    banco = curso / "evaluaciones/banco_preguntas.yaml"
    banco.write_text("- pregunta: " + SECRETO_PLAINTEXT + "\n", encoding="utf-8")
    acta = resultados / "acta.csv"
    acta.write_text("cedula,nota\nV-00000000,10\n", encoding="utf-8")
    alumnos = curso / "evaluaciones/alumnos_azul.csv"
    alumnos.write_text("cedula,nombre\nV-00000000,Prueba\n", encoding="utf-8")
    web = curso / "evaluaciones/web"
    web.mkdir(parents=True)
    html = web / "index.html"
    html.write_text("<html>material local</html>\n", encoding="utf-8")
    fuera = base / "fuera_de_cursos.txt"
    fuera.write_text("no debe entrar\n", encoding="utf-8")
    enlace = resultados / "enlace_fuera"
    enlace.symlink_to(fuera)
    _git(repo, "add", ".gitignore", "cursos/CURSO_A/curso.yaml")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo, {
        "tracked": curso / "curso.yaml",
        "banco": banco,
        "acta": acta,
        "alumnos": alumnos,
        "html": html,
        "enlace": enlace,
        "fuera": fuera,
    }


def _pass_file(base: Path, nombre: str = "pass.txt", contenido: str = PASSPHRASE) -> Path:
    ruta = base / nombre
    ruta.write_text(contenido + "\n", encoding="utf-8")
    ruta.chmod(0o600)
    return ruta


def _correr_main(argv: list[str]) -> tuple[int, str, str]:
    salida, error = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "argv", ["respaldar_datos_privados.py", *argv]):
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(error):
            codigo = F.main()
    return codigo, salida.getvalue(), error.getvalue()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="test_respaldo_privado_") as crudo:
        base = Path(crudo)
        repo, rutas = _fixture_repo(base)
        home = base / "home"
        (home / "MEGA").mkdir(parents=True)
        pass_file = _pass_file(base)
        gnupg = base / "gnupg"
        gnupg.mkdir(mode=0o700)

        anterior_gnupg = os.environ.get("GNUPGHOME")
        os.environ["GNUPGHOME"] = str(gnupg)
        try:
            print("recolección de no versionados")

            entradas, avisos, problemas = F.recolectar_privados(repo)
            nombres = {e["archivo"] for e in entradas}
            comprobar("recolecta sin problemas el repo fixture", not problemas, str(problemas))
            comprobar(
                "incluye ignorados (banco, acta, alumnos)",
                {
                    "cursos/CURSO_A/evaluaciones/banco_preguntas.yaml",
                    "cursos/CURSO_A/evaluaciones/resultados/SEMANA_01/acta.csv",
                    "cursos/CURSO_A/evaluaciones/alumnos_azul.csv",
                }
                <= nombres,
                str(sorted(nombres)),
            )
            comprobar(
                "incluye untracked no ignorado de cursos (web)",
                "cursos/CURSO_A/evaluaciones/web/index.html" in nombres,
                str(sorted(nombres)),
            )
            comprobar(
                "excluye archivos rastreados",
                "cursos/CURSO_A/curso.yaml" not in nombres,
                str(sorted(nombres)),
            )
            comprobar(
                "excluye lo que está fuera de cursos/",
                not any("fuera_de_cursos" in n for n in nombres),
                str(sorted(nombres)),
            )
            comprobar(
                "omite symlink con aviso",
                any("enlace_fuera" in a for a in avisos)
                and "cursos/CURSO_A/evaluaciones/resultados/SEMANA_01/enlace_fuera"
                not in nombres,
                f"avisos={avisos}",
            )
            comprobar(
                "cada entrada tiene tamaño y sha256",
                all(e["bytes"] == len(e["datos"]) and len(e["sha256"]) == 64 for e in entradas),
            )
            comprobar(
                "entradas ordenadas por ruta",
                [e["archivo"] for e in entradas] == sorted(nombres),
            )

            vacio = base / "repo_vacio"
            vacio.mkdir()
            _git(vacio, "init", "-q")
            (vacio / "cursos").mkdir()
            _, _, probs_vacio = F.recolectar_privados(vacio)
            comprobar(
                "repo sin privados es error de validación",
                any("no hay archivos" in p for p in probs_vacio),
                str(probs_vacio),
            )
            no_git = base / "no_git"
            (no_git / "cursos").mkdir(parents=True)
            _, _, probs_no_git = F.recolectar_privados(no_git)
            comprobar(
                "directorio con cursos/ que no es repo git se rechaza",
                any("árbol de trabajo git" in p for p in probs_no_git),
                str(probs_no_git),
            )

            print("validación de destino y passphrase")
            dest_ok, probs = F.validar_destino(
                base / "RESPALDO_PRIVADO_ELECTRONICA",
                repo=repo,
                home=home,
                passphrase_file=pass_file,
            )
            comprobar("destino fuera de repo/MEGA se acepta", not probs, str(probs))
            comprobar(
                "destino se devuelve resuelto",
                dest_ok == (base / "RESPALDO_PRIVADO_ELECTRONICA").resolve(),
            )
            for etiqueta, ruta in (
                ("dentro del repo", repo / "x"),
                ("raíz del repo", repo),
                ("dentro de ~/MEGA", home / "MEGA" / "x"),
                ("~MEGA exacto", home / "MEGA"),
                ("el propio home", home),
                ("raíz del sistema", Path("/")),
            ):
                _, probs = F.validar_destino(ruta, repo=repo, home=home)
                comprobar(f"destino {etiqueta} se rechaza", bool(probs), str(probs))
            enlace_mega = base / "enlace_mega"
            enlace_mega.symlink_to(home / "MEGA")
            _, probs = F.validar_destino(
                enlace_mega / "respaldo", repo=repo, home=home
            )
            comprobar(
                "symlink que resuelve a ~/MEGA se rechaza",
                any("MEGA" in p for p in probs),
                str(probs),
            )
            _, probs = F.validar_destino(
                base / "respaldo_con_pass",
                repo=repo,
                home=home,
                passphrase_file=base / "respaldo_con_pass" / "pass.txt",
            )
            comprobar(
                "passphrase dentro del destino se rechaza",
                any("dentro del destino" in p for p in probs),
                str(probs),
            )

            _, probs = F.validar_passphrase(pass_file, repo=repo, home=home)
            comprobar("passphrase 0600 fuera de prohibidos se acepta", not probs, str(probs))
            _, probs = F.validar_passphrase(base / "no_existe.pass", repo=repo, home=home)
            comprobar("passphrase inexistente se rechaza", any("no existe" in p for p in probs))
            pass_vacia = _pass_file(base, "vacia.pass", contenido="   ")
            _, probs = F.validar_passphrase(pass_vacia, repo=repo, home=home)
            comprobar("passphrase vacía se rechaza", any("vacío" in p for p in probs))
            pass_abierta = _pass_file(base, "abierta.pass")
            pass_abierta.chmod(0o644)
            _, probs = F.validar_passphrase(pass_abierta, repo=repo, home=home)
            comprobar(
                "passphrase con permisos amplios se rechaza",
                any("permisos inseguros" in p for p in probs),
                str(probs),
            )
            pass_repo = repo / "pass.txt"
            pass_repo.write_text("x\n", encoding="utf-8")
            pass_repo.chmod(0o600)
            _, probs = F.validar_passphrase(pass_repo, repo=repo, home=home)
            comprobar(
                "passphrase dentro del repo se rechaza",
                any("repositorio" in p for p in probs),
                str(probs),
            )
            pass_mega = home / "MEGA" / "pass.txt"
            pass_mega.write_text("x\n", encoding="utf-8")
            pass_mega.chmod(0o600)
            _, probs = F.validar_passphrase(pass_mega, repo=repo, home=home)
            comprobar(
                "passphrase dentro de ~/MEGA se rechaza",
                any("MEGA" in p for p in probs),
                str(probs),
            )
            enlace_pass = base / "enlace.pass"
            enlace_pass.symlink_to(pass_file)
            _, probs = F.validar_passphrase(enlace_pass, repo=repo, home=home)
            comprobar(
                "passphrase symlink se rechaza",
                any("symlink" in p for p in probs),
                str(probs),
            )

            print("paquete plano determinista y manifiesto")
            paquete_a, manifiesto = F.construir_paquete_plano(entradas)
            paquete_b, _ = F.construir_paquete_plano(list(reversed(entradas)))
            comprobar("mismo contenido -> mismo tar.gz", paquete_a == paquete_b)
            comprobar(
                "manifiesto cuenta archivos y bytes",
                manifiesto["total_archivos"] == len(entradas)
                and manifiesto["total_bytes"] == sum(e["bytes"] for e in entradas),
            )
            comprobar(
                "manifiesto no contiene contenido de los archivos",
                SECRETO_PLAINTEXT not in json.dumps(manifiesto, ensure_ascii=False),
            )
            with tarfile.open(fileobj=BytesIO(paquete_a), mode="r:gz") as tf:
                miembros = [m for m in tf.getmembers() if m.isfile()]
                por_nombre = {m.name: m for m in miembros}
                contenido_manifiesto = tf.extractfile("MANIFEST.json").read()
                comprobar(
                    "tar contiene MANIFEST.json y todos los archivos",
                    len(miembros) == len(entradas) + 1
                    and all(e["archivo"] in por_nombre for e in entradas),
                )
                comprobar(
                    "archivos 0600 y directorios 0700, mtime=0, uid/gid=0",
                    all(
                        m.mtime == 0
                        and m.uid == 0
                        and m.gid == 0
                        and (
                            (m.isfile() and m.mode == 0o600)
                            or (m.isdir() and m.mode == 0o700)
                        )
                        for m in tf.getmembers()
                    ),
                )
                comprobar(
                    "MANIFEST.json parseable y con campos esperados",
                    json.loads(contenido_manifiesto)["herramienta"]
                    == "execution/respaldar_datos_privados.py",
                )
            resumen = F.resumen_por_curso(entradas)
            comprobar(
                "resumen por curso agrega todos los archivos",
                sum(g["archivos"] for g in resumen) == len(entradas)
                and sum(g["bytes"] for g in resumen)
                == sum(e["bytes"] for e in entradas),
            )

            print("cifrado y descifrado GPG")
            datos_plano = b"datos privados de prueba\n" + SECRETO_PLAINTEXT.encode()
            cifrado_1 = F.cifrar_gpg(datos_plano, pass_file, gnupghome=gnupg)
            cifrado_2 = F.cifrar_gpg(datos_plano, pass_file, gnupghome=gnupg)
            comprobar("el cifrado no es el texto plano", cifrado_1 != datos_plano)
            comprobar("el cifrado usa sal/IV aleatorios", cifrado_1 != cifrado_2)
            comprobar(
                "el texto plano no aparece en el cifrado",
                SECRETO_PLAINTEXT.encode() not in cifrado_1,
            )
            comprobar(
                "descifrar con la passphrase correcta devuelve el original",
                F.descifrar_gpg(cifrado_1, pass_file, gnupghome=gnupg) == datos_plano,
            )
            otra_pass = _pass_file(base, "otra.pass", contenido="otra-passphrase-distinta-9876543210")
            try:
                F.descifrar_gpg(cifrado_1, otra_pass, gnupghome=gnupg)
                fallo = False
            except ValueError:
                fallo = True
            comprobar("descifrar con passphrase incorrecta falla", fallo)
            alterado = cifrado_1[:-1] + bytes([cifrado_1[-1] ^ 0xFF])
            try:
                F.descifrar_gpg(alterado, pass_file, gnupghome=gnupg)
                fallo = False
            except ValueError:
                fallo = True
            comprobar("cifrado alterado no descifra", fallo)

            print("dry-run, exportación, permisos y check")
            destino = base / "RESPALDO_PRIVADO_ELECTRONICA"
            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--dry-run",
                    "--json",
                ]
            )
            datos = json.loads(salida)
            comprobar("dry-run devuelve código 0", codigo == 0, error)
            comprobar(
                "dry-run reporta archivos y bytes",
                datos["dry_run"] is True
                and datos["total_archivos"] == len(entradas)
                and datos["total_bytes"] == sum(e["bytes"] for e in entradas),
            )
            comprobar("dry-run no crea el destino", not destino.exists())
            comprobar(
                "dry-run no lista rutas ni contenido privado",
                "banco_preguntas" not in salida
                and "acta.csv" not in salida
                and SECRETO_PLAINTEXT not in salida,
            )

            destino.mkdir(mode=0o700)
            ajeno = destino / "nota_ajena.txt"
            ajeno.write_text("no tocar\n", encoding="utf-8")
            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--json",
                ]
            )
            datos = json.loads(salida)
            comprobar("exportación real devuelve código 0", codigo == 0, error)
            comprobar(
                "informa archivos, bytes y verificación",
                datos["verificado"] is True
                and datos["total_archivos"] == len(entradas)
                and datos["total_bytes"] == sum(e["bytes"] for e in entradas),
            )
            for nombre in F.ARTEFACTOS:
                ruta = destino / nombre
                comprobar(
                    f"artefacto {nombre} existe con modo 0600",
                    ruta.is_file() and _modo(ruta) == 0o600,
                )
            comprobar(
                "carpeta destino queda en 0700",
                _modo(destino) == 0o700,
                oct(_modo(destino)),
            )
            comprobar("archivo ajeno se preserva", ajeno.read_text() == "no tocar\n")
            paquete = destino / F.NOMBRE_PAQUETE
            bytes_paquete = paquete.read_bytes()
            comprobar(
                "el paquete en disco es el cifrado reportado",
                F.sha256_datos(bytes_paquete) == datos["paquete_sha256"],
            )
            comprobar(
                "el paquete cifrado no contiene el texto plano",
                SECRETO_PLAINTEXT.encode() not in bytes_paquete,
            )
            sumas = (destino / F.NOMBRE_SUMAS).read_text().strip()
            comprobar(
                "SHA256SUMS cubre el paquete cifrado",
                sumas == f"{F.sha256_datos(bytes_paquete)}  {F.NOMBRE_PAQUETE}",
            )
            comprobar(
                "no se expone MANIFEST.json fuera del cifrado",
                not (destino / "MANIFEST.json").exists(),
            )

            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--check",
                    "--json",
                ]
            )
            comprobar("--check sobre respaldo íntegro devuelve 0", codigo == 0, error)
            comprobar(
                "--check descifra y valida los archivos",
                json.loads(salida).get("verificado") is True,
            )

            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--json",
                ]
            )
            comprobar("exportar sin --forzar sobre respaldo existente da 3", codigo == 3, error)

            paquete.write_bytes(bytes_paquete + b"x")
            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--check",
                    "--json",
                ]
            )
            comprobar("--check detecta paquete alterado y da 3", codigo == 3, error)
            paquete.write_bytes(bytes_paquete)

            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(otra_pass),
                    "--check",
                    "--json",
                ]
            )
            comprobar("--check con passphrase incorrecta da 3", codigo == 3, error)

            codigo, salida, error = _correr_main(
                [
                    "--destino", str(destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--forzar",
                    "--json",
                ]
            )
            comprobar("exportar con --forzar devuelve 0", codigo == 0, error)
            comprobar("--forzar preserva archivo ajeno", ajeno.read_text() == "no tocar\n")

            print("capa 2: flujo_respaldar_datos_privados.py")
            otro_destino = base / "RESPALDO_FLUJO"
            env = os.environ.copy()
            env["GNUPGHOME"] = str(gnupg)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(RAIZ / "flujo_respaldar_datos_privados.py"),
                    "--destino", str(otro_destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--no-alert",
                    "--json",
                ],
                cwd=RAIZ,
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
            )
            comprobar("el flujo exporta con código 0", proc.returncode == 0, proc.stderr)
            try:
                datos_flujo = json.loads(proc.stdout)
            except json.JSONDecodeError:
                datos_flujo = {}
            comprobar(
                "el flujo reporta verificación y no filtra contenido",
                datos_flujo.get("verificado") is True
                and SECRETO_PLAINTEXT not in proc.stdout
                and "banco_preguntas" not in proc.stdout,
            )
            proc_check = subprocess.run(
                [
                    sys.executable,
                    str(RAIZ / "flujo_respaldar_datos_privados.py"),
                    "--destino", str(otro_destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--check",
                    "--no-alert",
                    "--json",
                ],
                cwd=RAIZ,
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
            )
            comprobar("el flujo --check devuelve 0", proc_check.returncode == 0, proc_check.stderr)
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    str(RAIZ / "flujo_respaldar_datos_privados.py"),
                    "--destino", str(otro_destino),
                    "--repo", str(repo),
                    "--passphrase-file", str(pass_file),
                    "--check",
                    "--forzar",
                    "--no-alert",
                ],
                cwd=RAIZ,
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
            )
            comprobar(
                "el flujo rechaza --forzar con --check (código 3)",
                proc_bad.returncode == 3,
                proc_bad.stderr,
            )
        finally:
            if anterior_gnupg is None:
                os.environ.pop("GNUPGHOME", None)
            else:
                os.environ["GNUPGHOME"] = anterior_gnupg

    print()
    if FALLOS:
        print(f"FALLOS: {len(FALLOS)} de {PRUEBAS} aserciones")
        for fallo in FALLOS:
            print(f"  - {fallo}")
        return 1
    print(f"OK: {PRUEBAS} aserciones, 0 fallos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
