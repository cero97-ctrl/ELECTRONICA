#!/usr/bin/env python3
r"""
exclusiones_entregas.py — Capa 3: entregas mal dirigidas como DATO compartido.

Una entrega «mal dirigida» es un JSON que el Worker archivó bajo un cuestionario
distinto del que corresponde al grupo del alumno. Caso real (S02, 2026-11-30):
el grupo 2 (Azul) entregó con el enlace/clave del rol Legal, así que sus tres
JSON quedaron en `resultados/rol_legal_cuestionario_s2/grupo_02/`. Decisión
docente: NO se comparan contra la clave del Worker que las recibió; se listan
aparte para reenvío o tratamiento manual, y no cuentan en la cobertura.

Este módulo es la ÚNICA implementación de:
  - la convención de ruta del archivo de reglas
    (`<semana>/revision/mal_dirigidas.json`, junto a las fuentes),
  - la lectura y validación de ese archivo (roto = fallo ruidoso con código 3,
    NUNCA una exclusión a medias que dejaría alumnos fuera en silencio),
  - la clave estable `cuestionario:cedula` con la que una regla se empareja con
    una entrega (cédula normalizada con la MISMA regla que el Worker),
  - el filtrado de registros ya validados.

Lo consumen `descargar_resultados.py` (acta por rol) y, por re-exportación,
`tabla_justificaciones.py` (tabla privada S02 + `detectar_copias_informes_grupos`).
La comparación cruzada (`comparar_justificaciones.py`) NO filtra: decisión del
usuario 2026-12-08 — las mal dirigidas se quedan dentro porque ese informe no
califica ni imprime nota, solo compara texto, y sacarlas borraría del único
análisis cruzado a esos alumnos.

Sin red, sin LLM, determinista: mismo archivo de reglas → mismas exclusiones.

Códigos: 0 ok · 3 dato inválido (JSON roto, regla incompleta, ruta ilegible).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from execution.notas_definitivas import normalizar_cedula

EXIT_OK = 0
EXIT_DATOS = 3

#: Nombre convencional del archivo de reglas, dentro de `revision/` de la semana.
NOMBRE_ARCHIVO = "mal_dirigidas.json"


class ExclusionError(Exception):
    """Dato de exclusiones inválido; lleva el código de salida en `.code`."""

    def __init__(self, mensaje: str, code: int = EXIT_DATOS):
        super().__init__(mensaje)
        self.code = code


def _normalizar_cedula(valor: Any) -> str:
    """Cédula normalizada (`V-12345678`); si no es normalizable, mayúsculas."""
    if isinstance(valor, str):
        norma = normalizar_cedula(valor)
        if norma is not None:
            return norma
    return str(valor or "").strip().upper()


def ruta_mal_dirigidas(
    fuentes: list[Path] | list[str] | None,
    explicita: Path | str | None = None,
) -> Path | None:
    """Convención: `<fuente>.parent.parent/revision/mal_dirigidas.json`.

    `explicita` gana si se pasa. Sin fuentes y sin explícita → None (el llamador
    decide; `leer_mal_dirigidas(None)` devuelve lista vacía).
    """
    if explicita is not None:
        return Path(explicita)
    if not fuentes:
        return None
    primera = Path(fuentes[0])
    return primera.parent.parent / "revision" / NOMBRE_ARCHIVO


def ruta_por_semana(raiz: Path | str, curso: str, semana: int) -> Path:
    """Ruta canónica de las reglas de una semana: la que usa el acta semanal.

    `cursos/<curso>/evaluaciones/web/SEMANA_NN/revision/mal_dirigidas.json`.
    Es la misma convención que `ruta_mal_dirigidas` vista desde la semana (y no
    desde una fuente concreta), para que el consolidado semanal halle el archivo
    aunque no reciba ninguna fuente.
    """
    numero = f"{int(semana):02d}"
    return (
        Path(raiz)
        / "cursos"
        / curso
        / "evaluaciones"
        / "web"
        / f"SEMANA_{numero}"
        / "revision"
        / NOMBRE_ARCHIVO
    )


def clave_registro(cuestionario: str, cedula: Any) -> str:
    """Clave estable `cuestionario:cedula` con la cédula normalizada.

    Normalizar AMBOS lados (regla y entrega) con la misma regla que el Worker es
    lo que hace que una regla escrita como `V-31825862` case con la entrega
    archivada en `.../V-31825862.json` aunque el JSON interno trajera la cédula
    con puntos, espacios o en minúscula.
    """
    return f"{cuestionario}:{_normalizar_cedula(cedula)}"


def leer_mal_dirigidas(ruta: Path | str | None) -> list[dict]:
    """Reglas de entregas mal dirigidas: dato explícito, no decisión del script.

    No existe la ruta (o es None) → lista vacía: así S03 y cualquier semana sin
    el archivo queda intacta. Existe y está mal formado → ExclusionError(3):
    una lista a medias excluiría alumnos en silencio, que es justo el error que
    esta barrera evita. Reglas duplicadas (misma `cuestionario:cedula`) se
    colapsan a la primera.
    """
    if ruta is None:
        return []
    ruta = Path(ruta)
    if not ruta.is_file():
        return []
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise ExclusionError(f"mal dirigidas: no se pudo leer {ruta}: {exc}") from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("reglas"), list):
        raise ExclusionError("mal_dirigidas: falta `reglas` (lista)")
    reglas: list[dict] = []
    vistos: set[str] = set()
    for entrada in datos["reglas"]:
        if not isinstance(entrada, dict):
            raise ExclusionError("mal_dirigidas: cada regla debe ser un objeto")
        cuestionario = str(entrada.get("cuestionario") or "").strip()
        cedula = _normalizar_cedula(entrada.get("cedula"))
        motivo = str(entrada.get("motivo") or "").strip()
        if not cuestionario or not cedula or not motivo:
            raise ExclusionError(
                "mal_dirigidas: cuestionario, cedula y motivo son obligatorios"
            )
        clave = clave_registro(cuestionario, cedula)
        if clave in vistos:
            continue
        vistos.add(clave)
        reglas.append(
            {
                "cuestionario": cuestionario,
                "cedula": cedula,
                "grupo_real": entrada.get("grupo_real"),
                "rol_real": str(entrada.get("rol_real") or "").strip(),
                "motivo": motivo,
            }
        )
    return sorted(reglas, key=lambda r: (r["cuestionario"], r["cedula"]))


def reglas_para(reglas: list[dict], cuestionario: str) -> dict[str, dict]:
    """Índice `clave_registro -> regla` de las reglas de UN cuestionario."""
    return {
        clave_registro(r["cuestionario"], r["cedula"]): r
        for r in reglas
        if r.get("cuestionario") == cuestionario
    }


def filtrar(
    registros: list[dict], reglas: list[dict], cuestionario: str
) -> tuple[list[dict], list[dict]]:
    """Separa registros YA validados en (válidos, excluidos).

    `registros` son dicts con `cedula` normalizada (salida de `validar_registro`).
    Un registro cuya `cuestionario:cedula` casa con una regla del cuestionario se
    excluye: NO entra al acta ni a la cobertura, y se devuelve aparte con el
    motivo y el grupo/rol real para imprimirlo en una caja. El excluido conserva
    el nombre y el grupo donde quedó archivado, que es lo que el docente necesita
    para reenviarlo.
    """
    indice = reglas_para(reglas, cuestionario)
    validos: list[dict] = []
    excluidos: list[dict] = []
    for registro in registros:
        regla = indice.get(clave_registro(cuestionario, registro.get("cedula")))
        if regla is not None:
            excluidos.append(
                {
                    "cuestionario": cuestionario,
                    "cedula": registro.get("cedula"),
                    "nombre": registro.get("nombre"),
                    "archivo": registro.get("archivo"),
                    "grupo_archivado": registro.get("grupo"),
                    "grupo_real": regla.get("grupo_real"),
                    "rol_real": regla.get("rol_real"),
                    "motivo": regla.get("motivo"),
                }
            )
        else:
            validos.append(registro)
    return validos, excluidos


def cedulas_mal_dirigidas(reglas: list[dict]) -> dict[str, dict]:
    """Mapa `cedula normalizada -> regla`, para anotar faltantes en el semanal.

    El acta semanal no ve los JSON archivados (consolida CSV por rol), así que no
    puede «excluir» nada: lo que hace es anotar a quien figura como sin-entrega
    pero cuya cédula está mal dirigida, para explicar por qué aparece así.
    """
    mapa: dict[str, dict] = {}
    for regla in reglas:
        mapa.setdefault(_normalizar_cedula(regla.get("cedula")), regla)
    return mapa
