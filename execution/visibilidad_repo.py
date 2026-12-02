#!/usr/bin/env python3
"""Capa 3 (pura): decide si un repositorio puede pasar a público.

No hace red ni toca git: recibe lo ya medido y aplica una regla fija. La
medición vive en `flujo_visibilidad_repo.py`; aquí solo hay decisión, para que
el veredicto sea verificable sin GitHub y para que el mismo estado produzca
siempre la misma respuesta.

Regla (acordada con el usuario, 2026-12-02):

  - **Bloquea** si la comprobación de secretos dice `fallo` (hay un secreto en
    un fichero trackeado: ya está publicado y hay que rotarlo) o
    `no_verificado` (no se pudo medir; un verde sin medición es peor que un
    rojo). También bloquea si no llega medición alguna (`secretos` vacío).
  - **Avisa**, sin bloquear, por secretos latentes (sin trackear), por patrones
    de cédula en ficheros trackeados y por nombres sensibles que existieron en
    el histórico. Los dos últimos no se arreglan aquí: quitar exposición pasada
    exige reescritura de historia, que es una decisión aparte.

Nunca se devuelve el valor de un secreto, ni siquiera ofuscado: para decidir
basta la ruta y la línea, y lo que no se copia no se filtra.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Iterable
from pathlib import PurePosixPath

# Nombres que no deberían estar nunca en un repositorio público. El histórico se
# revisa por NOMBRE, no por contenido: buscar contenido en toda la historia
# obliga a recorrer cada blob y eso no cabe en un comando de Telegram.
PATRONES_SENSIBLES: tuple[str, ...] = (
    ".env",
    ".env.*",
    "secretos.txt",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*nomina*",
    "*cédula*",
    "*cedula*",
)

# Los fixtures de test usan cédulas ficticias (V-12345678, V-11111111). Contarlas
# haría que el aviso saltara siempre y dejaría de significar algo.
PREFIJOS_FIXTURE: tuple[str, ...] = ("execution/test_", "execution/tests/")

MAX_RUTAS_EN_MENSAJE = 3


def es_fixture(ruta: str) -> bool:
    """True para los ficheros de prueba, que usan datos inventados."""
    return any(ruta.startswith(prefijo) for prefijo in PREFIJOS_FIXTURE)


def es_ruta_sensible(ruta: str) -> bool:
    """True si el NOMBRE del fichero coincide con un patrón sensible."""
    nombre = PurePosixPath(ruta.replace("\\", "/")).name.lower()
    return any(fnmatch.fnmatch(nombre, patron) for patron in PATRONES_SENSIBLES)


def filtrar_historico(rutas: Iterable[str]) -> list[str]:
    """Rutas sensibles del histórico, sin duplicados y en orden estable."""
    limpias = {ruta.strip() for ruta in rutas if ruta and ruta.strip()}
    return sorted(ruta for ruta in limpias if es_ruta_sensible(ruta))


def contar_cedulas(salida_git_grep: str) -> list[str]:
    """Rutas que devolvió `git grep -l` con patrón de cédula, sin fixtures.

    `git grep` sale con código 1 cuando no hay coincidencias; el llamador pasa
    la salida vacía y aquí se devuelve una lista vacía, que es el caso normal.
    """
    rutas = {linea.strip() for linea in (salida_git_grep or "").splitlines() if linea.strip()}
    return sorted(ruta for ruta in rutas if not es_fixture(ruta))


def _muestra(rutas: list[str]) -> str:
    vistas = ", ".join(rutas[:MAX_RUTAS_EN_MENSAJE])
    resto = len(rutas) - MAX_RUTAS_EN_MENSAJE
    return f"{vistas} y {resto} más" if resto > 0 else vistas


def evaluar_barrera(
    secretos: dict | None,
    cedulas: Iterable[str] | None,
    historico: Iterable[str] | None,
) -> dict:
    """Veredicto determinista: `permitido`, `motivos` (bloquean) y `avisos`.

    `secretos` es el dict de `auditar_repo.comprobar_secretos()`; `cedulas` y
    `historico` son listas de rutas ya filtradas por el llamador.
    """
    motivos: list[str] = []
    avisos: list[str] = []

    estado = (secretos or {}).get("estado", "no_verificado")
    evidencia = (secretos or {}).get("evidencia") or {}
    publicados = evidencia.get("secretos_publicados") or []
    latentes = evidencia.get("secretos_latentes") or []

    if estado == "fallo":
        sitios = ", ".join(
            f"{h.get('fichero', '?')}:{h.get('linea', '?')}" for h in publicados[:MAX_RUTAS_EN_MENSAJE]
        )
        motivos.append(
            f"{len(publicados)} secreto(s) en ficheros trackeados ({sitios}); "
            "revoca y rota la credencial primero: borrar el fichero no la saca del histórico"
        )
    elif estado not in ("ok", "aviso"):
        # `no_verificado` y cualquier estado desconocido: fail-closed.
        motivo = (secretos or {}).get("resumen") or f"comprobación de secretos en estado {estado!r}"
        motivos.append(f"no se pudo verificar que el repo esté limpio: {motivo}")
    elif latentes:
        sitios = ", ".join(
            f"{h.get('fichero', '?')}" for h in latentes[:MAX_RUTAS_EN_MENSAJE]
        )
        avisos.append(
            f"{len(latentes)} secreto(s) latente(s) sin trackear ({sitios}): no se publican hoy, "
            "pero un 'git add .' los publicaría"
        )

    rutas_cedula = list(cedulas or [])
    if rutas_cedula:
        avisos.append(
            f"{len(rutas_cedula)} fichero(s) trackeados contienen patrones de cédula "
            f"({_muestra(rutas_cedula)}): son datos personales de estudiantes"
        )

    rutas_historico = list(historico or [])
    if rutas_historico:
        avisos.append(
            f"{len(rutas_historico)} nombre(s) sensible(s) estuvieron en el histórico "
            f"({_muestra(rutas_historico)}) y siguen visibles al publicar"
        )

    if motivos:
        resumen = motivos[0]
    elif avisos:
        resumen = "sin bloqueos; " + " | ".join(avisos)
    else:
        resumen = "sin hallazgos: no hay secretos publicados ni datos personales detectados"

    return {
        "permitido": not motivos,
        "motivos": motivos,
        "avisos": avisos,
        "resumen": resumen,
    }
