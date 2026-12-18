#!/usr/bin/env python3
"""Pruebas del exportador de credenciales y configuración del entorno.

Sin red y sin secretos reales: todo se construye en un home temporal. Fija el
contrato que hace utilizable el respaldo:

- el destino no puede caer dentro del repositorio, de ~/MEGA ni de las fuentes;
- se excluyen derivados (`node_modules`, `.git`, `.venv`, ...) y symlinks;
- un archivo crítico faltante es error, no omisión silenciosa;
- el paquete es determinista y los permisos quedan 0700/0600;
- `--dry-run` no escribe y no filtra contenidos;
- `--check` detecta ausente o alterado y devuelve 3, jamás 0.

Ejecutar: python3 execution/test_exportar_entorno.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
FALLOS: list[str] = []
PRUEBAS = 0
SECRETO = "sk-or-PRUEBA-SECRETA-NO-DEBE-SALIR-jamas-1234567890"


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


F = _cargar("exportar_entorno_bajo_test", RAIZ / "execution/exportar_entorno.py")


def _fixture(base: Path) -> tuple[Path, Path]:
    """Home y .env temporales con todas las fuentes críticas y ruido a excluir."""
    home = base / "home"
    repo = base / "repo"
    (home / ".config/opencode/skills/demo").mkdir(parents=True)
    (home / ".config/opencode/node_modules/pkg").mkdir(parents=True)
    (home / ".config/opencode/.git").mkdir(parents=True)
    (home / ".config/opencode/skills/demo/SKILL.md").write_text("# skill demo\n")
    (home / ".config/opencode/cli.json").write_text('{"x":1}\n')
    (home / ".config/opencode/service.json").write_text('{"password":"' + SECRETO + '"}\n')
    (home / ".config/opencode/node_modules/pkg/index.js").write_text("basura\n")
    (home / ".config/opencode/.git/config").write_text("[core]\n")
    (home / ".local/share/opencode").mkdir(parents=True)
    (home / ".local/share/opencode/auth.json").write_text(
        '{"openrouter":{"type":"api","key":"' + SECRETO + '"}}\n'
    )
    (home / ".config/gh").mkdir(parents=True)
    (home / ".config/gh/hosts.yml").write_text("github.com:\n  oauth_token: " + SECRETO + "\n")
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh/id_ed25519").write_text("clave-privada-de-prueba\n")
    (home / ".ssh/id_ed25519.pub").write_text("ssh-ed25519 AAAA prueba\n")
    (home / ".ssh/known_hosts").write_text("github.com ssh-ed25519 AAAA\n")
    (home / ".claude/skills/global").mkdir(parents=True)
    (home / ".claude/skills/global/SKILL.md").write_text("# skill global\n")
    repo.mkdir(parents=True)
    env_file = repo / ".env"
    env_file.write_text("OPENROUTER_API_KEY=" + SECRETO + "\nGOOGLE_API_KEY=otra\n")
    return home, env_file


def _correr(argv: list[str]) -> tuple[int, str, str]:
    salida, error = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "argv", ["exportar_entorno.py", *argv]):
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(error):
            codigo = F.main()
    return codigo, salida.getvalue(), error.getvalue()


def _modo(ruta: Path) -> int:
    return stat.S_IMODE(os.stat(ruta).st_mode)


def _subproceso(script: str, argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(RAIZ / script), *argv],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        timeout=180,
    )


def main() -> int:
    # El destino no puede caer dentro del repo, y el repo contiene .tmp/: el
    # fixture debe vivir en el directorio temporal del sistema (fuera de ambos).
    with tempfile.TemporaryDirectory(prefix="test_exportar_entorno_") as crudo:
        base = Path(crudo)
        home, env_file = _fixture(base)

        print("validación de destino")
        repo_falso = base / "repo"
        ok_dest, probs = F.validar_destino(
            base / "RESPALDO_OPENCODE", repo=repo_falso, home=home
        )
        comprobar("un destino fuera de repo/MEGA/fuentes se acepta", not probs, str(probs))
        comprobar("el destino se resuelve como ruta", ok_dest == (base / "RESPALDO_OPENCODE").resolve())
        _, probs = F.validar_destino(RAIZ / "x", repo=RAIZ, home=home)
        comprobar("dentro del repo se rechaza", any("repositorio" in p for p in probs), str(probs))
        _, probs = F.validar_destino(RAIZ, repo=RAIZ, home=home)
        comprobar("la raíz del repo se rechaza", any("repositorio" in p for p in probs), str(probs))
        _, probs = F.validar_destino(home / "MEGA" / "x", repo=repo_falso, home=home)
        comprobar("dentro de ~/MEGA se rechaza", any("MEGA" in p for p in probs), str(probs))
        _, probs = F.validar_destino(home / "MEGA", repo=repo_falso, home=home)
        comprobar("~/MEGA exacto se rechaza", any("MEGA" in p for p in probs), str(probs))
        _, probs = F.validar_destino(home / ".ssh" / "respaldo", repo=repo_falso, home=home)
        comprobar("dentro de ~/.ssh se rechaza", any(".ssh" in p for p in probs), str(probs))
        _, probs = F.validar_destino(home, repo=repo_falso, home=home)
        comprobar("el propio home se rechaza", any("carpeta personal" in p for p in probs), str(probs))
        _, probs = F.validar_destino("/", repo=repo_falso, home=home)
        comprobar("la raíz del sistema se rechaza", any("raíz" in p for p in probs), str(probs))
        (home / "MEGA").mkdir(parents=True)
        enlace = base / "enlace_a_mega"
        enlace.symlink_to(home / "MEGA")
        _, probs = F.validar_destino(enlace / "respaldo", repo=repo_falso, home=home)
        comprobar(
            "un symlink que resuelve a ~/MEGA se rechaza",
            any("MEGA" in p for p in probs),
            str(probs),
        )

        print("recolección y exclusiones")
        entradas, avisos, problemas = F.recolectar(home, env_file)
        nombres = {e["archivo"] for e in entradas}
        comprobar("recolecta sin problemas con fuentes completas", not problemas, str(problemas))
        for esperado in (
            "home/.config/opencode/cli.json",
            "home/.config/opencode/skills/demo/SKILL.md",
            "home/.local/share/opencode/auth.json",
            "home/.config/gh/hosts.yml",
            "home/.ssh/id_ed25519",
            "home/.claude/skills/global/SKILL.md",
            "repo/.env",
        ):
            comprobar(f"incluye {esperado}", esperado in nombres)
        comprobar(
            "excluye node_modules",
            not any("node_modules" in n for n in nombres),
            str(sorted(nombres)),
        )
        comprobar(
            "excluye .git",
            not any("/.git/" in n for n in nombres),
            str(sorted(nombres)),
        )
        comprobar(
            "~/.agents/skills ausente es aviso, no error",
            any(".agents/skills" in a for a in avisos) and not problemas,
            str(avisos),
        )
        comprobar(
            "las entradas se ordenan por ruta interna",
            [e["archivo"] for e in entradas] == sorted(nombres),
        )
        comprobar(
            "cada entrada tiene sha256 de 64 hex",
            all(len(e["sha256"]) == 64 for e in entradas),
        )

        (home / ".ssh/enlace_fuera").symlink_to(base / "repo/.env")
        entradas2, avisos2, problemas2 = F.recolectar(home, env_file)
        comprobar(
            "un symlink dentro de una fuente se omite con aviso",
            any("enlace_fuera" in a for a in avisos2)
            and not any("enlace_fuera" in e["archivo"] for e in entradas2)
            and not problemas2,
            f"avisos={avisos2} problemas={problemas2}",
        )
        (home / ".ssh/enlace_fuera").unlink()

        faltante = base / "home_sin_gh"
        (faltante / ".config/opencode").mkdir(parents=True)
        (faltante / ".ssh").mkdir(parents=True)
        (faltante / ".claude/skills").mkdir(parents=True)
        (faltante / ".local/share/opencode").mkdir(parents=True)
        (faltante / ".local/share/opencode/auth.json").write_text("{}")
        _, _, problemas = F.recolectar(faltante, env_file)
        comprobar(
            "un archivo crítico faltante es problema de validación",
            any("hosts.yml" in p for p in problemas),
            str(problemas),
        )
        _, _, problemas = F.recolectar(home, base / "repo" / "no_existe.env")
        comprobar(
            "un .env inexistente es problema de validación",
            any("no_existe.env" in p for p in problemas),
            str(problemas),
        )

        print("paquete determinista y manifiesto")
        paquete_a = F.construir_paquete(entradas)
        paquete_b = F.construir_paquete(list(reversed(entradas)))
        comprobar(
            "mismo contenido en otro orden produce los mismos bytes",
            paquete_a == paquete_b,
        )
        with tarfile.open(fileobj=io.BytesIO(paquete_a), mode="r:gz") as tf:
            miembros = [m for m in tf.getmembers() if m.isfile()]
            todos = tf.getmembers()
        comprobar(
            "el tar tiene exactamente los archivos recolectados",
            {m.name for m in miembros} == nombres,
        )
        comprobar(
            "todos los archivos del tar llevan modo 0600",
            all(m.mode == 0o600 for m in miembros),
        )
        comprobar(
            "todos los directorios del tar llevan modo 0700",
            all(m.mode == 0o700 for m in todos if m.isdir()),
        )
        comprobar(
            "mtime y uid/gid son 0 (reproducible)",
            all(m.mtime == 0 and m.uid == 0 and m.gid == 0 for m in todos),
        )
        manifiesto = F.construir_manifiesto(entradas, paquete_a)
        texto_manifiesto = json.dumps(manifiesto, ensure_ascii=False)
        comprobar(
            "el manifiesto no contiene el valor del secreto",
            SECRETO not in texto_manifiesto,
        )
        comprobar(
            "el manifiesto lista todos los archivos y totales",
            manifiesto["total_archivos"] == len(entradas)
            and len(manifiesto["archivos"]) == len(entradas)
            and manifiesto["total_bytes"] == sum(e["bytes"] for e in entradas),
        )
        comprobar(
            "el manifiesto trae tamaño y sha256 del paquete",
            manifiesto["paquete_bytes"] == len(paquete_a)
            and manifiesto["paquete_sha256"] == F.sha256_datos(paquete_a),
        )

        print("exportación, dry-run, permisos y check")
        destino = base / "RESPALDO_OPENCODE"
        codigo, salida, error = _correr(
            ["--destino", str(destino), "--home", str(home), "--env", str(env_file),
             "--dry-run", "--json"]
        )
        datos = json.loads(salida)
        comprobar("dry-run devuelve código 0", codigo == 0, error)
        comprobar("dry-run no crea el destino", not destino.exists())
        comprobar("dry-run no imprime el secreto", SECRETO not in salida and SECRETO not in error)
        comprobar(
            "dry-run lista solo nombres y tamaños",
            datos["total_archivos"] == len(entradas)
            and all(set(e) == {"archivo", "bytes"} for e in datos["entradas"]),
        )

        codigo, salida, error = _correr(
            ["--destino", str(destino), "--home", str(home), "--env", str(env_file), "--json"]
        )
        datos = json.loads(salida)
        comprobar("exportación devuelve código 0", codigo == 0, error)
        comprobar("exportación verifica y reporta ok", datos.get("verificado") is True)
        comprobar("la carpeta destino queda en 0700", _modo(destino) == 0o700)
        for nombre in F.ARTEFACTOS:
            ruta = destino / nombre
            comprobar(f"existe {nombre} con modo 0600", ruta.is_file() and _modo(ruta) == 0o600)
        comprobar(
            "la salida de exportación no imprime el secreto",
            SECRETO not in salida and SECRETO not in error,
        )

        # El manifiesto no debe filtrar contenido; el tar sí contiene los datos,
        # pero el chequeo se hace sin descomprimir ni imprimir nada.
        manifiesto_disco = json.loads((destino / "MANIFEST.json").read_text(encoding="utf-8"))
        comprobar(
            "MANIFEST.json en disco coincide con el hash real del paquete",
            manifiesto_disco["paquete_sha256"]
            == F.sha256_archivo(destino / "opencode_credenciales.tar.gz"),
        )
        sumas = (destino / "SHA256SUMS").read_text(encoding="utf-8")
        comprobar(
            "SHA256SUMS cubre paquete y manifiesto",
            "opencode_credenciales.tar.gz" in sumas and "MANIFEST.json" in sumas,
        )
        comprobar(
            "SHA256SUMS no menciona el secreto",
            SECRETO not in sumas,
        )

        paquete_sha = manifiesto_disco["paquete_sha256"]
        codigo, salida, _ = _correr(["--destino", str(destino), "--check", "--json"])
        comprobar("check de un respaldo sano devuelve 0", codigo == 0 and json.loads(salida)["verificado"])

        codigo, salida, error = _correr(
            ["--destino", str(destino), "--home", str(home), "--env", str(env_file), "--json"]
        )
        comprobar(
            "re-exportar sin --forzar se rechaza con código 3",
            codigo == 3,
            f"code={codigo} {error}",
        )
        (destino / "ajeno.txt").write_text("no tocar\n")
        codigo, salida, error = _correr(
            ["--destino", str(destino), "--home", str(home), "--env", str(env_file),
             "--forzar", "--json"]
        )
        datos = json.loads(salida)
        comprobar("re-exportar con --forzar devuelve 0", codigo == 0, error)
        comprobar(
            "re-exportar sin cambios reproduce el mismo hash del paquete",
            datos.get("paquete_sha256") == paquete_sha,
            f"{datos.get('paquete_sha256')} != {paquete_sha}",
        )
        comprobar(
            "--forzar no toca archivos ajenos del destino",
            (destino / "ajeno.txt").read_text(encoding="utf-8") == "no tocar\n",
        )
        comprobar(
            "--forzar avisa de los archivos ajenos",
            any("ajeno.txt" in a for a in datos.get("avisos", [])),
            str(datos.get("avisos")),
        )

        print("check detecta ausencia o alteración (nunca 0)")
        ruta_paquete = destino / "opencode_credenciales.tar.gz"
        original = ruta_paquete.read_bytes()
        ruta_paquete.write_bytes(original + b"x")
        os.chmod(ruta_paquete, 0o600)
        codigo, _, _ = _correr(["--destino", str(destino), "--check", "--json"])
        comprobar("paquete alterado -> código 3", codigo == 3, f"code={codigo}")
        ruta_paquete.write_bytes(original)
        os.chmod(ruta_paquete, 0o600)

        (destino / "README_RESTAURACION.md").unlink()
        codigo, _, _ = _correr(["--destino", str(destino), "--check", "--json"])
        comprobar("artefacto faltante -> código 3", codigo == 3, f"code={codigo}")
        codigo, _, _ = _correr(
            ["--destino", str(destino), "--home", str(home), "--env", str(env_file), "--forzar", "--json"]
        )
        comprobar("re-exportar restaura el artefacto faltante", codigo == 0)

        ruta_manifiesto = destino / "MANIFEST.json"
        manifiesto_original = ruta_manifiesto.read_bytes()
        alterado = json.loads(manifiesto_original.decode("utf-8"))
        alterado["paquete_sha256"] = "0" * 64
        ruta_manifiesto.write_text(json.dumps(alterado), encoding="utf-8")
        os.chmod(ruta_manifiesto, 0o600)
        codigo, _, _ = _correr(["--destino", str(destino), "--check", "--json"])
        comprobar("manifiesto con hash alterado -> código 3", codigo == 3, f"code={codigo}")

        ruta_manifiesto.write_bytes(manifiesto_original)
        os.chmod(ruta_manifiesto, 0o600)
        ruta_sumas = destino / "SHA256SUMS"
        sumas_original = ruta_sumas.read_bytes()
        ruta_sumas.write_text(
            "\n".join(
                l for l in sumas_original.decode("utf-8").splitlines() if "MANIFEST.json" not in l
            ) + "\n",
            encoding="utf-8",
        )
        os.chmod(ruta_sumas, 0o600)
        codigo, _, _ = _correr(["--destino", str(destino), "--check", "--json"])
        comprobar("SHA256SUMS sin cubrir el manifiesto -> código 3", codigo == 3, f"code={codigo}")
        ruta_sumas.write_bytes(sumas_original)
        os.chmod(ruta_sumas, 0o600)

        ruta_manifiesto.write_text("{no es json", encoding="utf-8")
        os.chmod(ruta_manifiesto, 0o600)
        codigo, _, _ = _correr(["--destino", str(destino), "--check", "--json"])
        comprobar("MANIFEST.json ilegible -> código 3", codigo == 3, f"code={codigo}")
        ruta_manifiesto.write_bytes(manifiesto_original)
        os.chmod(ruta_manifiesto, 0o600)

        print("rechazos de main()")
        codigo, _, _ = _correr(
            ["--destino", str(RAIZ / ".tmp" / "respaldo_prohibido_test"),
             "--home", str(home), "--env", str(env_file), "--json"]
        )
        comprobar("destino dentro del repo -> código 3", codigo == 3, f"code={codigo}")
        comprobar(
            "el destino prohibido no se crea",
            not (RAIZ / ".tmp" / "respaldo_prohibido_test").exists(),
        )
        codigo, _, _ = _correr(
            ["--destino", str(base / "otro"), "--home", str(home),
             "--env", str(base / "no_existe.env"), "--json"]
        )
        comprobar(".env faltante -> código 3", codigo == 3, f"code={codigo}")
        codigo, _, _ = _correr(
            ["--destino", str(base / "no_existe_respaldo"), "--check", "--json"]
        )
        comprobar("check sobre carpeta inexistente -> código 3", codigo == 3, f"code={codigo}")

        print("orquestador (capa 2) de punta a punta")
        dest_orq = base / "RESPALDO_ORQ"
        proc = _subproceso(
            "flujo_exportar_entorno.py",
            ["--destino", str(dest_orq), "--home", str(home), "--env", str(env_file),
             "--dry-run", "--json", "--no-alert"],
        )
        comprobar("orquestador dry-run sale 0", proc.returncode == 0, proc.stderr[-400:])
        comprobar("orquestador dry-run no crea destino", not dest_orq.exists())
        datos = json.loads(proc.stdout)
        comprobar("orquestador dry-run marca dry_run", datos.get("dry_run") is True)
        comprobar("orquestador dry-run no filtra secretos", SECRETO not in proc.stdout)

        proc = _subproceso(
            "flujo_exportar_entorno.py",
            ["--destino", str(dest_orq), "--home", str(home), "--env", str(env_file),
             "--json", "--no-alert"],
        )
        comprobar("orquestador exporta y sale 0", proc.returncode == 0, proc.stderr[-400:])
        comprobar(
            "orquestador deja los cuatro artefactos en 0600",
            all((dest_orq / n).is_file() and _modo(dest_orq / n) == 0o600 for n in F.ARTEFACTOS),
        )
        comprobar("orquestador deja la carpeta en 0700", _modo(dest_orq) == 0o700)

        proc = _subproceso(
            "flujo_exportar_entorno.py",
            ["--destino", str(dest_orq), "--check", "--json", "--no-alert"],
        )
        comprobar("orquestador check sale 0", proc.returncode == 0, proc.stderr[-400:])

        proc = _subproceso(
            "flujo_exportar_entorno.py",
            ["--destino", str(dest_orq), "--home", str(home), "--env", str(env_file),
             "--dry-run", "--forzar", "--no-alert"],
        )
        comprobar(
            "--forzar con --dry-run se rechaza con código 3",
            proc.returncode == 3,
            f"code={proc.returncode}",
        )
        proc = _subproceso(
            "flujo_exportar_entorno.py",
            ["--destino", str(dest_orq), "--check", "--home", str(home), "--env", str(env_file),
             "--no-alert"],
        )
        comprobar("check del orquestador tras exportar sale 0", proc.returncode == 0)

        # Alterar un artefacto debe hacer caer el check del orquestador con 3.
        p = dest_orq / "opencode_credenciales.tar.gz"
        p.write_bytes(p.read_bytes() + b"alterado")
        os.chmod(p, 0o600)
        proc = _subproceso(
            "flujo_exportar_entorno.py",
            ["--destino", str(dest_orq), "--check", "--no-alert"],
        )
        comprobar(
            "orquestador propaga check fallido con código 3",
            proc.returncode == 3,
            f"code={proc.returncode}",
        )

    print(f"\n{PRUEBAS} pruebas, {len(FALLOS)} fallos")
    if FALLOS:
        print("fallos: " + ", ".join(FALLOS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
