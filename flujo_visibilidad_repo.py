#!/usr/bin/env python3
"""Capa 2: interruptor de visibilidad de repositorios (público ↔ privado).

Se acciona desde Telegram (`/ocultar electronica`, `/publicar electronica` +
`/confirmar`) o a mano por CLI. No decide nada por sí mismo: lee el registro de
la directiva, mide el estado (secretos, cédulas, histórico), delega el veredicto
en `execution/visibilidad_repo.py` (función pura) y el cambio en
`execution/publicar_github.py` (la mecánica de GitHub ya probada).

Asimetría deliberada:
  - `ocultar` es un solo paso: no sube contenido y se verifica después.
  - `publicar` exige barrera: si `evaluar_barrera()` no lo permite, NO se llama
    a GitHub. La barrera se repite al confirmar, porque entre el dry-run y el
    `/confirmar` pueden haber commiteado un secreto.

Códigos de salida: 0 ok · 2 uso inválido · 3 directiva/repo no permitido ·
4 barrera bloquea · 5 fallo de GitHub.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "execution"))

import publicar_github as P  # noqa: E402
import visibilidad_repo as V  # noqa: E402
from auditar_repo import comprobar_secretos  # noqa: E402

DIRECTIVA_POR_DEFECTO = Path("directives/visibilidad_repo_telegram.yaml")

# Patrón POSIX para `git grep -E`: sin `\\b`, que las regex de git no soportan.
PATRON_CEDULA_GREP = "V-[0-9]{7,9}"


def validar_directiva(directiva: dict) -> list[str]:
    """Problemas de la capa 1; lista vacía si es utilizable."""
    problemas: list[str] = []
    repos = (directiva or {}).get("repositorios")
    if not isinstance(repos, dict) or not repos:
        return ["falta 'repositorios' o está vacío"]
    for clave, datos in repos.items():
        if not isinstance(datos, dict):
            problemas.append(f"repositorio {clave!r} no es un mapa")
            continue
        repo = datos.get("repo")
        if not isinstance(repo, str) or repo.count("/") != 1 or repo.startswith("/"):
            problemas.append(f"repositorio {clave!r}: 'repo' debe ser owner/nombre")
        if not str(datos.get("etiqueta") or "").strip():
            problemas.append(f"repositorio {clave!r}: falta 'etiqueta'")
    defecto = directiva.get("repositorio_defecto")
    if defecto is not None and defecto not in repos:
        problemas.append(f"repositorio_defecto {defecto!r} no está en 'repositorios'")
    return problemas


def leer_directiva(ruta: Path) -> dict:
    """Carga y valida la directiva; falla ruidosamente si no sirve."""
    import yaml

    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    problemas = validar_directiva(datos)
    if problemas:
        raise ValueError("; ".join(problemas))
    return datos


def repo_permitido(repo: str, directiva: dict) -> bool:
    """Un solo lugar decide qué repositorios pueden cambiar de visibilidad."""
    if not repo or "/" not in repo:
        return False
    buscado = repo.strip().lower()
    return any(
        str(datos.get("repo", "")).strip().lower() == buscado
        for datos in (directiva.get("repositorios") or {}).values()
    )


def medir_cedulas(raiz: Path) -> tuple[list[str], str | None]:
    """Rutas trackeadas con patrón de cédula y, si falló, el motivo.

    `git grep` sale con 1 cuando no hay coincidencias: eso es el caso normal y
    no es un error. Cualquier otro código sí lo es y se reporta como aviso.
    """
    proc = P.ejecutar(["git", "grep", "-lE", PATRON_CEDULA_GREP], cwd=raiz)
    if proc.returncode == 1:
        return [], None
    if proc.returncode != 0:
        return [], (proc.stderr or proc.stdout or "git grep falló")[-200:]
    return V.contar_cedulas(proc.stdout), None


def medir_historico(raiz: Path) -> tuple[list[str], str | None]:
    """Nombres sensibles que alguna vez se añadieron al histórico."""
    proc = P.ejecutar(
        ["git", "log", "--all", "--diff-filter=A", "--name-only", "--pretty=format:"],
        cwd=raiz,
    )
    if proc.returncode != 0:
        return [], (proc.stderr or proc.stdout or "git log falló")[-200:]
    return V.filtrar_historico((proc.stdout or "").splitlines()), None


def correr_barrera(raiz: Path) -> dict:
    """Mide y decide. Fail-closed: si algo no se pudo medir, se dice."""
    secretos = comprobar_secretos(raiz)
    cedulas, error_cedulas = medir_cedulas(raiz)
    historico, error_historico = medir_historico(raiz)
    barrera = V.evaluar_barrera(secretos, cedulas, historico)
    if error_cedulas:
        barrera["avisos"].append(f"no se pudo medir cédulas: {error_cedulas}")
    if error_historico:
        barrera["avisos"].append(f"no se pudo medir el histórico: {error_historico}")
    return barrera


def accion_estado(repo: str) -> dict:
    estado = P.estado_repo(repo)
    if estado is None:
        return {
            "status": "error",
            "code": 5,
            "repo": repo,
            "message": "no se pudo leer el repositorio (gh sin sesión o sin permiso)",
        }
    return {"status": "ok", "code": 0, "repo": repo, **estado}


def accion_preparar(repo: str, raiz: Path) -> dict:
    """Dry-run: no cambia nada. Si ya es público, no hay nada que preparar."""
    estado = P.estado_repo(repo)
    if estado is None:
        return {
            "status": "error",
            "code": 5,
            "repo": repo,
            "message": "no se pudo leer el repositorio (gh sin sesión o sin permiso)",
        }
    if estado["visibilidad"] == "public":
        # Ya es público: no hay nada que cambiar, pero el dry-run es también la
        # orden con la que se pide «¿es seguro que esto esté público?». Se mide
        # igual y se devuelve como aviso, sin bloquear una acción que no existe.
        return {
            "status": "ok",
            "code": 0,
            "repo": repo,
            "visibilidad_actual": "public",
            "cambios": False,
            "barrera": correr_barrera(raiz),
            "mensaje": "ya está público; no hay nada que cambiar",
        }
    barrera = correr_barrera(raiz)
    return {
        "status": "ok" if barrera["permitido"] else "error",
        "code": 0 if barrera["permitido"] else 4,
        "repo": repo,
        "visibilidad_actual": estado["visibilidad"],
        "cambios": True,
        "barrera": barrera,
        **({} if barrera["permitido"] else {"message": barrera["motivos"][0]}),
    }


def accion_publicar(repo: str, raiz: Path) -> dict:
    """Vuelve a medir (el estado pudo cambiar) y sólo entonces cambia a público."""
    actual = P.visibilidad_actual(repo)
    if actual is None:
        return {
            "status": "error",
            "code": 5,
            "repo": repo,
            "message": "no se pudo leer el repositorio (gh sin sesión o sin permiso)",
        }
    if actual == "public":
        # Entre el dry-run y la confirmación pudo publicarse a mano. Evitar un
        # PATCH redundante es barato y deja el mensaje coherente.
        return {
            "status": "ok",
            "code": 0,
            "repo": repo,
            "visibilidad": "public",
            "cambios": False,
            "mensaje": "ya estaba público; no hubo que cambiar nada",
        }
    barrera = correr_barrera(raiz)
    if not barrera["permitido"]:
        return {
            "status": "error",
            "code": 4,
            "repo": repo,
            "barrera": barrera,
            "message": barrera["motivos"][0],
        }
    fallo = P.cambiar_visibilidad(repo, "public")
    if fallo:
        return {"status": "error", "code": 5, "repo": repo, "message": fallo}
    estado = P.estado_repo(repo) or {}
    return {
        "status": "ok",
        "code": 0,
        "repo": repo,
        "visibilidad": estado.get("visibilidad", "public"),
        "ultimo_push": estado.get("ultimo_push"),
        "barrera": barrera,
    }


def accion_ocultar(repo: str) -> dict:
    """Un solo paso. Idempotente: si ya está privado, no llama a la API."""
    actual = P.visibilidad_actual(repo)
    if actual is None:
        return {
            "status": "error",
            "code": 5,
            "repo": repo,
            "message": "no se pudo leer el repositorio (gh sin sesión o sin permiso)",
        }
    if actual == "private":
        return {
            "status": "ok",
            "code": 0,
            "repo": repo,
            "visibilidad": "private",
            "cambios": False,
            "mensaje": "ya está privado; no hay nada que cambiar",
        }
    fallo = P.cambiar_visibilidad(repo, "private")
    if fallo:
        return {"status": "error", "code": 5, "repo": repo, "message": fallo}
    return {
        "status": "ok",
        "code": 0,
        "repo": repo,
        "visibilidad": P.visibilidad_actual(repo),
        "cambios": True,
    }


def comprobar_configuracion(directiva: dict) -> dict:
    """`--check`: la directiva debe ser interpretable por el parser de la capa 3.

    Desde v3.5.0 el vocabulario NO tiene copia en el código: la directiva es la
    única fuente y `telegram_publicar` la lee en cada orden. Por eso ya no hay
    divergencia YAML↔código que comprobar; lo que se verifica es que lo declarado
    en `repositorios` pase la validación que el gateway aplicará de verdad
    (`validar_repositorios`), y que `gh` esté disponible.
    """
    from telegram_publicar import VocabularioError, validar_repositorios

    problemas = validar_directiva(directiva)
    try:
        validar_repositorios(directiva.get("repositorios"))
    except VocabularioError as exc:
        problemas.append(f"repositorios no interpretables por la capa 3: {exc}")
    import shutil

    if shutil.which("gh") is None:
        problemas.append("gh no está en PATH")
    return {
        "status": "ok" if not problemas else "error",
        "code": 0 if not problemas else 3,
        # Se reportan los valores tal cual están en el YAML, no la forma
        # normalizada que se usa para comparar: `cero97-ctrl/ELECTRONICA` y
        # `cero97-ctrl/electronica` son el mismo repo, pero solo el primero es
        # el nombre real.
        "repositorios": sorted(
            str(datos.get("repo", "")).strip()
            for datos in (directiva.get("repositorios") or {}).values()
        ),
        "problemas": problemas,
    }


def resolver_repo(pedido: str | None, directiva: dict) -> str:
    """Repo pedido, o el defecto de la directiva. Nunca inventa un owner/repo."""
    if pedido:
        return pedido
    defecto = directiva.get("repositorio_defecto")
    if defecto and defecto in (directiva.get("repositorios") or {}):
        return directiva["repositorios"][defecto]["repo"]
    return next(iter(directiva["repositorios"].values()))["repo"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--accion", choices=("estado", "preparar", "publicar", "ocultar"))
    parser.add_argument("--repo", help="owner/nombre; debe estar en la directiva")
    parser.add_argument("--directiva", default=str(DIRECTIVA_POR_DEFECTO))
    parser.add_argument("--json", action="store_true", help="salida JSON (siempre lo es)")
    parser.add_argument("--no-alert", action="store_true", help="no emitir alerta sonora")
    parser.add_argument("--check", action="store_true", help="validar configuración y salir")
    args = parser.parse_args(argv)

    ruta = Path(args.directiva)
    if not ruta.is_absolute():
        ruta = RAIZ / ruta
    try:
        directiva = leer_directiva(ruta)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "code": 3, "message": str(exc)}, ensure_ascii=False))
        return 3

    if args.check:
        salida = comprobar_configuracion(directiva)
        print(json.dumps(salida, ensure_ascii=False))
        return int(salida["code"])

    if not args.accion:
        print(
            json.dumps(
                {"status": "error", "code": 2, "message": "falta --accion"},
                ensure_ascii=False,
            )
        )
        return 2

    repo = resolver_repo(args.repo, directiva)
    if not repo_permitido(repo, directiva):
        print(
            json.dumps(
                {
                    "status": "error",
                    "code": 3,
                    "message": f"repositorio {repo!r} no permitido por la directiva",
                },
                ensure_ascii=False,
            )
        )
        return 3

    if args.accion == "estado":
        salida = accion_estado(repo)
    elif args.accion == "preparar":
        salida = accion_preparar(repo, RAIZ)
    elif args.accion == "publicar":
        salida = accion_publicar(repo, RAIZ)
    else:
        salida = accion_ocultar(repo)

    salida.setdefault("accion", args.accion)
    print(json.dumps(salida, ensure_ascii=False))

    code = int(salida.get("code", 1))
    if code == 0 and not args.no_alert:
        import subprocess

        subprocess.run(
            [sys.executable, str(RAIZ / "execution" / "alert_user.py"), "success"],
            capture_output=True,
            check=False,
        )
    return code


if __name__ == "__main__":
    sys.exit(main())
