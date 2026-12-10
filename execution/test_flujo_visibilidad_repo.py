#!/usr/bin/env python3
"""Pruebas sin red de la capa 2 del interruptor de visibilidad.

Cubre lo que puede romperse sin tocar GitHub: validación de la directiva,
resolución del repositorio, la lista blanca de destinos y que la capa 1 (YAML)
sea interpretable por el parser de la capa 3 —desde v1.4.0 de la directiva el
vocabulario ya NO tiene copia en Python, así que no hay divergencia posible;
lo que se verifica es que `--check` cace una directiva que el parser rechazaría.
No se ejecuta ninguna acción.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "execution"))

import flujo_visibilidad_repo as F  # noqa: E402
import telegram_publicar as T  # noqa: E402

_ASERCIONES = 0
DIRECTIVA = RAIZ / "directives" / "visibilidad_repo_telegram.yaml"


def comprobar(descripcion: str, condicion: bool) -> None:
    global _ASERCIONES
    _ASERCIONES += 1
    if not condicion:
        raise AssertionError(descripcion)


def _directiva(**extra) -> dict:
    base = {
        "repositorios": {
            "electronica": {
                "repo": "cero97-ctrl/ELECTRONICA",
                "etiqueta": "Repositorio ELECTRONICA (workspace)",
            }
        },
        "repositorio_defecto": "electronica",
    }
    base.update(extra)
    return base


def test_directiva_real_es_valida() -> None:
    datos = F.leer_directiva(DIRECTIVA)
    comprobar("sin problemas", F.validar_directiva(datos) == [])
    comprobar("declara electronica", "electronica" in datos["repositorios"])


def test_validar_directiva_detecta_defectos() -> None:
    casos = [
        ({}, "sin repositorios"),
        ({"repositorios": {}}, "repositorios vacío"),
        ({"repositorios": {"x": "no-es-un-mapa"}}, "no es un mapa"),
        ({"repositorios": {"x": {"etiqueta": "algo"}}}, "sin repo"),
        (
            {"repositorios": {"x": {"repo": "sin-barra", "etiqueta": "algo"}}},
            "repo no es owner/nombre",
        ),
        (
            {"repositorios": {"x": {"repo": "a/b/c", "etiqueta": "algo"}}},
            "repo con dos barras",
        ),
        (
            {"repositorios": {"x": {"repo": "/nombre", "etiqueta": "algo"}}},
            "repo sin owner",
        ),
        (
            {"repositorios": {"x": {"repo": "a/b"}}},
            "sin etiqueta",
        ),
        (
            {"repositorios": {"x": {"repo": "a/b", "etiqueta": "  "}}},
            "etiqueta en blanco",
        ),
        (_directiva(repositorio_defecto="otro"), "defecto inexistente"),
    ]
    for datos, motivo in casos:
        comprobar(motivo, F.validar_directiva(datos) != [])


def test_repo_permitido() -> None:
    directiva = _directiva()
    comprobar("exacto", F.repo_permitido("cero97-ctrl/ELECTRONICA", directiva))
    comprobar("case-insensitive", F.repo_permitido("CERO97-CTRL/electronica", directiva))
    comprobar("espacios", F.repo_permitido("  cero97-ctrl/ELECTRONICA  ", directiva))
    comprobar("otro repo", not F.repo_permitido("cero97-ctrl/otro", directiva))
    comprobar("vacío", not F.repo_permitido("", directiva))
    comprobar("sin owner", not F.repo_permitido("ELECTRONICA", directiva))
    comprobar("None", not F.repo_permitido(None, directiva))  # type: ignore[arg-type]
    comprobar(
        "nunca por prefijo",
        not F.repo_permitido("cero97-ctrl/ELECTRONICA-otro", directiva),
    )


def test_resolver_repo_no_inventa() -> None:
    directiva = _directiva()
    comprobar(
        "pedido manda",
        F.resolver_repo("cero97-ctrl/otro", directiva) == "cero97-ctrl/otro",
    )
    comprobar(
        "defecto",
        F.resolver_repo(None, directiva) == "cero97-ctrl/ELECTRONICA",
    )
    sin_defecto = _directiva(repositorio_defecto=None)
    comprobar(
        "sin defecto usa el primero",
        F.resolver_repo(None, sin_defecto) == "cero97-ctrl/ELECTRONICA",
    )


def test_configuracion_en_verde_con_el_repo_real() -> None:
    salida = F.comprobar_configuracion(F.leer_directiva(DIRECTIVA))
    comprobar("status", salida["status"] == "ok")
    comprobar("code", salida["code"] == 0)
    comprobar("reporta el nombre real", salida["repositorios"] == ["cero97-ctrl/ELECTRONICA"])
    comprobar("sin problemas", salida["problemas"] == [])


def test_configuracion_detecta_repositorios_ininterpretables() -> None:
    """`--check` debe fallar si el YAML no pasa la validación del parser.

    Antes se inyectaba un repo en `T.REPOS` para provocar divergencia YAML↔código.
    Desde que la directiva es la fuente única ya no puede haber divergencia; el
    fallo que sí existe es una directiva que `validar_directiva` aprueba pero el
    parser de la capa 3 rechazaría (aquí, una clave en mayúsculas).
    """
    mala = _directiva(
        repositorios={
            "Electronica": {
                "repo": "cero97-ctrl/ELECTRONICA",
                "etiqueta": "Repositorio ELECTRONICA (workspace)",
            }
        },
        repositorio_defecto="Electronica",
    )
    comprobar(
        "validar_directiva sola NO la caza (no mira el formato de la clave)",
        F.validar_directiva(mala) == [],
    )
    salida = F.comprobar_configuracion(mala)
    comprobar("status error", salida["status"] == "error")
    comprobar("code 3", salida["code"] == 3)
    comprobar(
        "nombra el problema de la capa 3",
        any("capa 3" in problema for problema in salida["problemas"]),
    )


def test_directiva_real_solo_declara_electronica() -> None:
    """Decisión del usuario (2026-12-02): un solo repositorio."""
    datos = F.leer_directiva(DIRECTIVA)
    comprobar("una clave", list(datos["repositorios"]) == ["electronica"])
    comprobar(
        "y el parser de la capa 3 lo acepta tal cual",
        set(T.cargar_vocabulario()["repos"]) == {"electronica"},
    )


def main() -> int:
    pruebas = [obj for nombre, obj in sorted(globals().items()) if nombre.startswith("test_")]
    fallos = 0
    for prueba in pruebas:
        try:
            prueba()
        except AssertionError as exc:
            fallos += 1
            print(f"FALLO {prueba.__name__}: {exc}")
    print(f"\n{'OK' if not fallos else 'FALLOS'}: {_ASERCIONES} aserciones")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
