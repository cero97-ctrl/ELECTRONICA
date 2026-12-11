#!/usr/bin/env python3
r"""
descargar_resultados.py — Descarga las entregas del repo privado y arma el acta (Layer 3).

Contrato:
  - Entrada: el repositorio donde el Worker archiva las entregas
    (`resultados/<cuestionario>/grupo_<NN>/<cedula>.json`) y la fuente del
    cuestionario, de la que salen la clave vigente y el número de grupos.
  - Salida: un acta CSV (+ PDF opcional) con una fila por estudiante: grupo,
    cédula, nombre, aciertos, nota archivada, nota recalculada con la clave
    vigente, fecha de envío y avisos.
  - La nota archivada NO se toma como verdad: se recalcula con la clave local y
    se compara. Si difieren (porque la clave cambió después del envío, o porque
    alguien editó el JSON a mano) la fila sale marcada `revisar`.
  - Con `--lista` (CSV o YAML con nombre/cédula/grupo) se informa de quién no
    entregó. Sin lista no se puede juzgar la cobertura y el acta lo dice.
  - Con `--calificaciones` (mismo YAML que el consolidado semanal) las ausencias
    verificadas se incorporan como filas con 0 por decisión docente. La cobertura
    se mide antes: el descriptor no puede inventar ausentes ni calificar a quien
    sí entregó.
  - Determinismo: mismo contenido del repo → mismos bytes. No hay "ahora": la
    fecha del acta es la del último envío (o `--fecha`).

Privacidad:
  - El acta contiene nombres y cédulas, así que solo se escribe en rutas que git
    ignore (se comprueba con `git check-ignore` antes de escribir).

Uso:
    python3 execution/descargar_resultados.py \\
        --fuente cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_01/fuentes/ROL_ROJO_Cuestionario.md
    python3 execution/descargar_resultados.py --fuente <md> --lista estudiantes.csv --json

Códigos de salida:
    0 -> acta generada
    1 -> error de E/S al leer o escribir
    3 -> fuente/clave inválida, uso incorrecto o ruta de salida no ignorada
    4 -> red o credenciales (token ausente, 401/403/404, repo inexistente)
    5 -> hay entregas archivadas inválidas (el acta sale con avisos)
"""

from __future__ import annotations

import argparse
import base64
import binascii
import contextlib
import csv
import difflib
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "execution"))

import md_a_html  # noqa: E402  (capa 3: formato del cuestionario y su clave)
import token_resultados  # noqa: E402  (capa 3: nombre del token por repo, compartido con el despliegue)
import exclusiones_entregas  # noqa: E402  (capa 3: mal dirigidas, dato compartido)
import barajar_cuestionario  # noqa: E402  (capa 3: _clave_degenerada, constancia todo-A)
import latex_unicode  # noqa: E402  (capa 3: Unicode -> LaTeX, definición única)
from execution.notas_definitivas import (  # noqa: E402
    COLUMNAS as COLUMNAS_DEFINITIVAS,
    cedulas_de_acta,
    cuestionario_de_acta,
    formatear_nota,
    fusionar,
    leer_ledger,
    normalizar_cedula,
)

API = "https://api.github.com"
API_VERSION = "2022-11-28"
# api.github.com no bloquea el UA de urllib, pero Cloudflare sí bloquea el de
# urllib en workers.dev; se usa UA de navegador en ambos por consistencia.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
LETRAS_VALIDAS = ("A", "B", "C", "D", "E")

#: Nombre IMPRESO de la columna `pegas` en las actas (por rol y semanal) y en
#: el informe de comparación cruzada. El campo interno (CSV, JSON archivado,
#: secretos del Worker) se sigue llamando `pegas`: lo único que cambia es la
#: etiqueta que lee el humano. Decisión del usuario 2026-12-07: los estudiantes
#: entienden «copy+paste» mejor que el nombre interno. Fuente única: la leen
#: `latex_acta` (actas por rol), `acta_semana` (semanal, que reusa `latex_acta`)
#: y `comparar_justificaciones.latex_informe`, así los tres documentos no
#: pueden divergir de nombre.
ETIQUETA_PEGAS = "copy+paste"
# Un ausente calificado por decisión docente NO es una fila a revisar: su 0 está
# explicado en la caja de cobertura. Confundir ambos estados llenaba de avisos
# falsos el acta y hacía creer que faltaba corregir algo.
ESTADO_OK = "ok"
ESTADO_SIN_ENTREGA = "sin_entrega"
RUTA_ARCHIVO = re.compile(
    r"^resultados/(?P<cid>[a-z0-9_]{3,60})/grupo_(?P<grupo>\d{2})/"
    r"(?P<cedula>[VEJ]-\d{5,9})\.json$"
)
CABECERA_CSV = [
    "grupo",
    "cedula",
    "nombre",
    "aciertos",
    "total",
    "nota",
    "nota_recalculada",
    "nota_definitiva",
    "observaciones",
    "enviado_en",
    "estado",
    "archivo",
    "avisos",
    "justificaciones",
    "duracion_s",
    "pegas",
]

EXIT_OK = 0
EXIT_IO = 1
EXIT_DATOS = 3
EXIT_RED = 4
EXIT_INVALIDOS = 5


# --------------------------------------------------------------------------- #
# Funciones puras (sin red): las prueba execution/test_descargar_resultados.py
# --------------------------------------------------------------------------- #
def _es_nombre(texto: str) -> bool:
    """Equivalente de `/^[\\p{L}\\p{M} .'-]+$/u`: letras, marcas, espacio, . ' -."""
    for ch in texto:
        if ch in " .'-":
            continue
        if unicodedata.category(ch)[0] not in ("L", "M"):
            return False
    return True


def normalizar_nombre(valor: Any) -> str | None:
    if not isinstance(valor, str):
        return None
    texto = " ".join(valor.split())
    if not (3 <= len(texto) <= 80) or not _es_nombre(texto):
        return None
    return texto


def normalizar_grupo(valor: Any, grupos: int) -> int | None:
    if isinstance(valor, bool):
        return None
    numero = valor if isinstance(valor, int) else _entero(valor)
    if numero is None or not 1 <= numero <= grupos:
        return None
    return numero


def _entero(valor: Any) -> int | None:
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        return None
    return numero


def _numero(valor: Any) -> float | None:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def normalizar_respuestas(valor: Any, total: int) -> dict[str, str] | None:
    """Respuestas completas 1..total con letras válidas, o None."""
    if not isinstance(valor, dict):
        return None
    respuestas: dict[str, str] = {}
    for numero in range(1, total + 1):
        letra = valor.get(str(numero))
        if not isinstance(letra, str) or letra not in LETRAS_VALIDAS:
            return None
        respuestas[str(numero)] = letra
    for clave in valor:
        numero = _entero(clave)
        if numero is None or not 1 <= numero <= total:
            return None
    return respuestas


def recalcular(respuestas: dict[str, str], clave: dict[int, str]) -> tuple[int, int, float]:
    """(aciertos, total, nota) con la misma fórmula que `calificar` del Worker."""
    total = len(clave)
    if total == 0:
        return 0, 0, 0.0
    aciertos = sum(1 for n in clave if respuestas.get(str(n)) == clave[n])
    return aciertos, total, round(10 * aciertos * 100 / total) / 100


def letra_dominante(clave: dict[int, str]) -> str | None:
    """Letra que más se repite en la clave; desempate determinista por orden.

    Se usa para la constancia de clave degenerada (p. ej. todo-A en S02): si una
    letra concentra más de la mitad de las respuestas, marcar a quien la eligió
    en TODAS las preguntas avisa de que esa nota no distingue acierto de azar.
    """
    if not clave:
        return None
    cuenta: dict[str, int] = {}
    for letra in clave.values():
        cuenta[letra] = cuenta.get(letra, 0) + 1
    return sorted(cuenta.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def normalizar_justificaciones(
    valor: Any, items: tuple[int, ...] | list[int], minimo: int = 40
) -> tuple[dict[str, str], list[str]]:
    """Valida las justificaciones exigidas y devuelve `{n: texto}` limpio."""
    if not items:
        return {}, []
    if not isinstance(valor, dict):
        return {}, [f"faltan las justificaciones exigidas ({len(items)} preguntas)"]
    problemas: list[str] = []
    salida: dict[str, str] = {}
    for n in items:
        texto = valor.get(str(n))
        if not isinstance(texto, str) or not texto.strip():
            problemas.append(f"falta la justificación de la pregunta {n}")
            continue
        limpio = " ".join(texto.split())
        if len(limpio) < minimo:
            problemas.append(
                f"la justificación de la pregunta {n} tiene {len(limpio)} caracteres "
                f"(mínimo {minimo})"
            )
            continue
        salida[str(n)] = limpio
    return salida, problemas


def marcar_copias(
    registros: list[dict],
    items: tuple[int, ...] | list[int],
    umbral: float = 0.85,
    evidencia: tuple[int, ...] | list[int] = (),
) -> int:
    """Marca pares de justificaciones casi idénticas entre alumnos distintos.

    Compara por pregunta con `difflib`; un par con similitud >= `umbral` pasa
    ambas filas a `revisar`. Devuelve cuántos pares se detectaron.

    `evidencia` son los ítems cuya justificación es un artefacto literal que se
    pide pegar (el árbol del repositorio, una línea de `grep`). Compañeros del
    mismo grupo entregan el mismo artefacto sin haber copiado, así que esos
    ítems quedan fuera de la comparación.
    """
    exentos = {int(n) for n in evidencia}
    pares = 0
    for n in items:
        if n in exentos:
            continue
        clave = str(n)
        textos = [
            (r, r.get("justificaciones", {}).get(clave, ""))
            for r in registros
            if len(r.get("justificaciones", {}).get(clave, "")) >= 40
        ]
        for i in range(len(textos)):
            for j in range(i + 1, len(textos)):
                ra, ta = textos[i]
                rb, tb = textos[j]
                if ta == tb or difflib.SequenceMatcher(None, ta, tb).ratio() >= umbral:
                    pares += 1
                    for propio, ajeno in ((ra, rb), (rb, ra)):
                        propio["estado"] = "revisar"
                        propio["justif_estado"] = "copiada"
                        propio["avisos"].append(
                            f"la justificación de la pregunta {n} es casi idéntica "
                            f"a la de {ajeno['cedula']}"
                        )
    return pares


def validar_registro(
    datos: Any,
    *,
    cuestionario: str,
    total: int,
    grupos: int,
    clave: dict[int, str],
    archivo: str,
    justificacion_items: tuple[int, ...] | list[int] = (),
    min_justificacion: int = 40,
) -> tuple[list[str], dict | None]:
    """Valida un JSON archivado contra el contrato del Worker y la clave vigente."""
    if not isinstance(datos, dict):
        return ["el archivo no contiene un objeto JSON"], None

    problemas: list[str] = []
    if datos.get("cuestionario") != cuestionario:
        problemas.append(f"cuestionario inesperado: {datos.get('cuestionario')!r}")

    nombre = normalizar_nombre(datos.get("nombre"))
    if nombre is None:
        problemas.append("nombre inválido")

    cedula = normalizar_cedula(datos.get("cedula"))
    if cedula is None:
        problemas.append("cédula inválida")

    grupo = normalizar_grupo(datos.get("grupo"), grupos)
    if grupo is None:
        problemas.append(f"grupo fuera de 1..{grupos}")

    respuestas = normalizar_respuestas(datos.get("respuestas"), total)
    if respuestas is None:
        problemas.append(f"respuestas incompletas o fuera de 1..{total}")

    justificaciones, problemas_justif = normalizar_justificaciones(
        datos.get("justificaciones"), justificacion_items, min_justificacion
    )
    if not justificacion_items:
        justif_estado = "n/a"
    elif problemas_justif:
        justif_estado = "falta"
    else:
        justif_estado = "ok"

    duracion_s = _entero(datos.get("duracion_s"))
    pegas = _entero(datos.get("pegas"))

    # Coherencia con la ruta: el archivo vive en grupo_<NN>/<cedula>.json
    m = RUTA_ARCHIVO.match(archivo)
    if m is None:
        problemas.append(f"la ruta no sigue el patrón del Worker: {archivo}")
    else:
        if cedula is not None and m.group("cedula") != cedula:
            problemas.append(
                f"la cédula del archivo ({m.group('cedula')}) no es la del contenido ({cedula})"
            )
        if grupo is not None and int(m.group("grupo")) != grupo:
            problemas.append(
                f"el grupo del archivo ({int(m.group('grupo'))}) no es el del contenido ({grupo})"
            )

    if problemas:
        return problemas, None

    # Una justificación ausente o corta no anula la entrega: la nota es válida y
    # la fila se marca `revisar`. Solo un defecto del archivo (grupo, cédula,
    # respuestas, nota incoherente) impide publicar la fila.
    problemas.extend(problemas_justif)

    aciertos, total_clave, nota = recalcular(respuestas, clave)
    nota_archivada = _numero(datos.get("nota"))
    if nota_archivada is None:
        problemas.append("falta `nota` o no es numérica")
    elif abs(nota_archivada - nota) > 0.005:
        problemas.append(
            f"la nota archivada ({nota_archivada:g}) no coincide con la recalculada "
            f"con la clave vigente ({nota:g})"
        )
    aciertos_archivados = _entero(datos.get("aciertos"))
    if aciertos_archivados is None:
        problemas.append("falta `aciertos` o no es numérico")
    elif aciertos_archivados != aciertos:
        problemas.append(
            f"`aciertos` archivado ({aciertos_archivados}) != recalculado ({aciertos})"
        )
    enviado_en = datos.get("enviado_en")
    if not isinstance(enviado_en, str) or not enviado_en:
        problemas.append("falta `enviado_en`")
        enviado_en = ""

    registro = {
        "grupo": grupo,
        "cedula": cedula,
        "nombre": nombre,
        "aciertos": aciertos,
        "total": total_clave,
        "nota": nota_archivada if nota_archivada is not None else nota,
        "nota_recalculada": nota,
        "respuestas": respuestas,
        "enviado_en": enviado_en,
        "archivo": archivo,
        "avisos": list(problemas),
        "estado": "revisar" if problemas else "ok",
        "justificaciones": justificaciones,
        "justif_estado": justif_estado,
        "duracion_s": duracion_s,
        "pegas": pegas,
    }
    return problemas, registro


def ordenar(registros: list[dict]) -> list[dict]:
    """Orden determinista: grupo, nota recalculada descendente, cédula."""
    return sorted(
        registros,
        key=lambda r: (r["grupo"], -r["nota_recalculada"], r["cedula"]),
    )


def texto_avisos(avisos: object) -> str:
    """Aplana avisos que pueden venir como lista (Worker) o texto (decisión)."""
    if avisos is None:
        return ""
    if isinstance(avisos, str):
        return avisos.strip()
    return "; ".join(str(a).strip() for a in avisos if str(a).strip())


def csv_texto(registros: list[dict]) -> str:
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=CABECERA_CSV, lineterminator="\n")
    escritor.writeheader()
    for r in registros:
        escritor.writerow(
            {
                "grupo": r["grupo"],
                "cedula": r["cedula"],
                "nombre": r["nombre"],
                "aciertos": r["aciertos"],
                "total": r["total"],
                # Un ausente calificado por decisión docente no tiene nota
                # archivada ni JSON: esas dos celdas van vacías, no se rellenan
                # con la nota decidida (esa vive en `nota_recalculada`).
                "nota": (
                    "" if r.get("nota") in (None, "")
                    else f"{float(r['nota']):.2f}"
                ),
                "nota_recalculada": f"{float(r['nota_recalculada']):.2f}",
                "nota_definitiva": r.get("nota_definitiva", ""),
                "observaciones": r.get("observaciones", ""),
                "enviado_en": r["enviado_en"],
                "estado": r["estado"],
                "archivo": r.get("archivo", ""),
                "avisos": texto_avisos(r.get("avisos")),
                "justificaciones": r.get("justif_estado", "n/a"),
                "duracion_s": "" if r.get("duracion_s") is None else r["duracion_s"],
                "pegas": "" if r.get("pegas") is None else r["pegas"],
            }
        )
    return salida.getvalue()


def leer_lista(ruta: Path) -> tuple[list[dict], list[str]]:
    """Lee la nómina (CSV con cabecera o YAML) y devuelve filas normalizadas."""
    texto = ruta.read_text(encoding="utf-8")
    crudas: list[dict] = []
    if ruta.suffix.lower() in (".yaml", ".yml"):
        import yaml  # importación perezosa: solo hace falta con --lista YAML

        datos = yaml.safe_load(texto)
        if isinstance(datos, dict):
            datos = datos.get("estudiantes") or datos.get("lista") or []
        if not isinstance(datos, list):
            return [], ["la lista YAML no es una lista de estudiantes"]
        crudas = [d for d in datos if isinstance(d, dict)]
    else:
        lineas = [linea for linea in texto.splitlines() if linea.strip()]
        if not lineas:
            return [], ["el CSV de la lista está vacío"]
        claves_primera = {
            k.strip().strip('"').lower()
            for k in re.split(r"[,\t;]", lineas[0])
            if k.strip()
        }
        if claves_primera & {"cedula", "cédula", "ci"}:
            lector = csv.DictReader(io.StringIO(texto))
            if lector.fieldnames is None:
                return [], ["el CSV de la lista está vacío"]
            crudas = [dict(f) for f in lector]
        else:
            # Export real del sistema universitario SIN cabecera
            # (`24535276 GARCIA GARCIA, LUIS RAFAEL`): cédula separada por
            # espacio del nombre. Primer token = cédula, resto = nombre;
            # mismo criterio que `_leer_nomina` del flujo de despliegue.
            # Sin esto el DictReader tomaba el PRIMER ESTUDIANTE como
            # cabecera y toda la nómina se rechazaba (actas de Lab I/II,
            # 2026-12-11).
            crudas = []
            for linea in lineas:
                partes = linea.split(None, 1)
                crudas.append(
                    {
                        "cedula": re.split(r"[\t,;]", partes[0])[0],
                        "nombre": partes[1] if len(partes) > 1 else "",
                    }
                )

    filas: list[dict] = []
    problemas: list[str] = []
    for i, fila in enumerate(crudas, start=2):
        claves = {k.strip().lower(): v for k, v in fila.items() if isinstance(k, str)}
        cedula = normalizar_cedula(
            claves.get("cedula") or claves.get("cédula") or claves.get("ci")
        )
        nombre = normalizar_nombre(claves.get("nombre") or "")
        grupo = _entero(claves.get("grupo"))
        if cedula is None:
            problemas.append(f"fila {i}: sin cédula válida")
            continue
        filas.append({"cedula": cedula, "nombre": nombre or "", "grupo": grupo})
    return filas, problemas


def comparar(lista: list[dict], registros: list[dict]) -> dict:
    """Diferencia entre la nómina y las entregas recibidas."""
    esperados = {f["cedula"]: f for f in lista}
    recibidos = {r["cedula"]: r for r in registros}
    faltantes = sorted(set(esperados) - set(recibidos))
    sobrantes = sorted(set(recibidos) - set(esperados))
    grupo_distinto = sorted(
        c
        for c in set(esperados) & set(recibidos)
        if esperados[c].get("grupo") is not None
        and esperados[c]["grupo"] != recibidos[c]["grupo"]
    )
    return {
        "esperados": len(esperados),
        "recibidos": len(recibidos),
        "faltantes": [
            {"cedula": c, "nombre": esperados[c]["nombre"], "grupo": esperados[c].get("grupo")}
            for c in faltantes
        ],
        "sobrantes": [
            {"cedula": c, "nombre": recibidos[c]["nombre"], "grupo": recibidos[c]["grupo"]}
            for c in sobrantes
        ],
        "grupo_distinto": grupo_distinto,
    }


def aplicar_calificaciones(
    registros: list[dict], cobertura: dict | None, ruta: Path
) -> tuple[list[dict], dict]:
    """Incorpora al acta las ausencias calificadas por decisión docente.

    La cobertura se mide ANTES: el descriptor solo puede dar 0 a quien figure
    como faltante en la nómina y no haya entregado. Sin nómina no hay ausentes
    verificables, así que se rechaza en vez de suponer quién faltó. La validación
    del descriptor vive en `calificaciones_inasistencia.py`; aquí no se duplica.
    """
    from execution.calificaciones_inasistencia import incorporar  # importación perezosa: ese módulo importa de aquí

    if cobertura is None:
        raise ValueError(
            "para calificar ausencias hace falta --lista: sin nómina no se puede "
            "verificar quién faltó"
        )
    return incorporar(registros, cobertura["faltantes"], Path(ruta))


def es_sin_entrega(registro: dict) -> bool:
    """Una fila calificada por inasistencia no cuenta como entrega."""
    return registro.get("estado") == ESTADO_SIN_ENTREGA


def resumen(registros: list[dict]) -> dict:
    """Resume entregas y calificaciones finales sin confundirlas.

    `entregas` cuenta solo lo que el Worker archivó. `notas_finales` cuenta
    también las ausencias calificadas por decisión docente, que es lo que el
    profesor publica. Conservar `promedio` como promedio de entregas mantiene
    el contrato histórico de esta función; `promedio_final` es el que va al acta
    cuando hay ceros por inasistencia.
    """
    entregas = [r for r in registros if not es_sin_entrega(r)]
    calificados = [r for r in registros if es_sin_entrega(r)]
    notas = [float(r["nota_recalculada"]) for r in entregas]
    notas_finales = [float(r["nota_recalculada"]) for r in registros]
    notas_definitivas = [
        float(r["nota_definitiva"])
        for r in registros
        if r.get("nota_definitiva") not in (None, "")
    ]
    por_grupo: dict[int, int] = {}
    for r in registros:
        por_grupo[r["grupo"]] = por_grupo.get(r["grupo"], 0) + 1
    return {
        "entregas": len(entregas),
        "sin_entrega_calificados": len(calificados),
        "notas_finales": len(registros),
        "definitivas": len(notas_definitivas),
        "promedio": round(sum(notas) / len(notas), 2) if notas else None,
        "promedio_final": round(sum(notas_finales) / len(notas_finales), 2)
        if notas_finales else None,
        "promedio_definitivo": round(sum(notas_definitivas) / len(notas_definitivas), 2)
        if notas_definitivas else None,
        "mejor": max(notas) if notas else None,
        "peor": min(notas) if notas else None,
        # Con ceros por inasistencia el acta publica las notas FINALES: un
        # «Peor: 7.00» junto a una fila con 0 es información engañosa.
        "mejor_final": max(notas_finales) if notas_finales else None,
        "peor_final": min(notas_finales) if notas_finales else None,
        "por_grupo": {g: por_grupo[g] for g in sorted(por_grupo)},
        "ultimo_envio": max((r["enviado_en"] for r in entregas), default=None),
        "a_revisar": sum(1 for r in entregas if r["estado"] != ESTADO_OK),
    }


# --------------------------------------------------------------------------- #
# Red
# --------------------------------------------------------------------------- #
def _variable_token(repo: str, explicita: str | None = None) -> str:
    """Variable de `.env` con el token de lectura para `repo`.

    `--token-env` manda. Si no se pasa, el nombre sale del sufijo del repo
    (`...-lab2` → `GITHUB_TOKEN_RESULTADOS_LAB2`) con la misma regla que usa el
    despliegue del Worker (`execution/token_resultados.py`); sin sufijo, el
    genérico. Así el mismo curso no despliega con un token y lee con otro.
    """
    if explicita:
        return explicita
    return token_resultados.variable(token_resultados.sufijo_de_repo(repo))


def _token(nombre_env: str) -> str | None:
    valor = os.environ.get(nombre_env, "").strip()
    if valor:
        return valor
    ruta = RAIZ / ".env"
    if ruta.is_file():
        for linea in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
            linea = linea.strip()
            if linea.startswith(f"{nombre_env}="):
                candidato = linea.split("=", 1)[1].strip().strip('"').strip("'")
                if candidato:
                    return candidato
    return None


def _get(url: str, token: str, timeout: int = 40) -> bytes:
    peticion = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": API_VERSION,
        },
    )
    with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
        return respuesta.read()


def listar_rutas(repo: str, rama: str, token: str, cuestionario: str) -> list[str]:
    url = f"{API}/repos/{repo}/git/trees/{urllib.parse.quote(rama)}?recursive=1"
    datos = json.loads(_get(url, token).decode("utf-8"))
    if datos.get("truncated"):
        raise ValueError("el árbol del repo llegó truncado; el acta estaría incompleta")
    prefijo = f"resultados/{cuestionario}/"
    rutas = [
        item["path"]
        for item in datos.get("tree", [])
        if item.get("type") == "blob" and str(item.get("path", "")).startswith(prefijo)
    ]
    return sorted(rutas)


def descargar(repo: str, ruta: str, rama: str, token: str) -> Any:
    url = (
        f"{API}/repos/{repo}/contents/{urllib.parse.quote(ruta)}"
        f"?ref={urllib.parse.quote(rama)}"
    )
    datos = json.loads(_get(url, token).decode("utf-8"))
    contenido = datos.get("content")
    if not isinstance(contenido, str):
        raise ValueError(f"{ruta}: la respuesta no trae `content`")
    try:
        crudo = base64.b64decode(contenido).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError(f"{ruta}: contenido ilegible ({exc})") from exc
    return json.loads(crudo)


# --------------------------------------------------------------------------- #
# Salida
# --------------------------------------------------------------------------- #
def _tex(texto: Any) -> str:
    crudo = "" if texto is None else str(texto)
    for a, b in (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ):
        crudo = crudo.replace(a, b)
    # Unicode que pdflatex no compone (≥, Ω, ·...) DESPUÉS del escape: los
    # reemplazos ya son LaTeX legítimo y no deben volver a escaparse. La
    # definición vive una sola vez en `latex_unicode.py`. Sin esto, una
    # justificación escrita por el alumno con "≥" aborta el PDF (trampa 21 de
    # `.agent/latex.md`), como ocurrió con la Púrpura de S02.
    for crudo_unicode, latex in latex_unicode.UNICODE:
        crudo = crudo.replace(crudo_unicode, latex)
    return crudo


#: Longitud a partir de la cual un token sin espacios recibe puntos de corte.
#: Un hash de 64 hex caracteres mide ~360 pt a 11 pt y no cabe en la columna:
#: sin cortes, la justificación de un alumno produce un `Overfull \hbox` de
#: ~79 pt que la convención del repo rechaza (trampa 11 de `.agent/latex.md`).
LIMITE_TOKEN = 28


def _tex_partible(texto: Any) -> str:
    """Como `_tex`, pero permite cortar tokens sin espacios muy largos.

    Los hashes, rutas y URLs que un alumno pega en una justificación no tienen
    puntos de ruptura y LaTeX no puede partirlos: la línea se sale del margen.
    Se insertan `\\allowbreak{}` cada `LIMITE_TOKEN` caracteres SOLO dentro de un
    token que ya excede ese largo, así que la prosa normal no cambia. El marcador
    es NUL, que ningún escape toca, y se sustituye por la macro al final: si se
    insertara antes del escape, se convertiría en texto literal.
    """
    crudo = "" if texto is None else str(texto)
    piezas: list[str] = []
    for token in re.split(r"(\s+)", crudo):
        if len(token) > LIMITE_TOKEN and not token.isspace():
            token = "\x00".join(
                token[i : i + LIMITE_TOKEN] for i in range(0, len(token), LIMITE_TOKEN)
            )
        piezas.append(token)
    return _tex("".join(piezas)).replace("\x00", r"\allowbreak{}")


def _icono_justificacion(registro: dict) -> str:
    estado = registro.get("justif_estado", "n/a")
    if estado == "ok":
        return r"\textcolor{verdeSignal}{\faIcon{check}}"
    if estado == "falta":
        return r"\textcolor{rojoAlerta}{\faIcon{times}}"
    if estado == "copiada":
        return r"\textcolor{naranjaVivo}{\faIcon{clone}}"
    return "--"


def _nota_definitiva_tex(registro: dict) -> str:
    """La nota decidida por el docente, o `--` si aún no la registró."""
    valor = registro.get("nota_definitiva")
    if valor in (None, ""):
        return "--"
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return _tex(str(valor))
    return r"\textbf{" + f"{numero:.2f}" + "}"


def _duracion_tex(registro: dict) -> str:
    """`duracion_s` como `Xm YYs`, o `--` si el Worker no la reportó.

    Es la duración que declara la página (inicio -> entrega); un valor fuera de
    0..7200 lo rechaza el Worker antes de archivar, así que aquí solo se
    distingue «hay dato» de «no hay dato».
    """
    valor = registro.get("duracion_s")
    if valor in (None, ""):
        return "--"
    try:
        segundos = int(valor)
    except (TypeError, ValueError):
        return "--"
    if segundos < 0:
        return "--"
    return f"{segundos // 60}m{segundos % 60:02d}s"


def _pegas_tex(registro: dict) -> str:
    """Eventos de pegado que contó la página; `0` si no reportó nada.

    No es una sanción: se imprime para que el docente sepa qué contexto tenía
    cuando leyó las justificaciones, no para restar nota.
    """
    valor = registro.get("pegas")
    try:
        return str(int(valor or 0))
    except (TypeError, ValueError):
        return "0"


def latex_acta(
    registros: list[dict],
    *,
    titulo: str,
    curso: str,
    cuestionario: str,
    fecha: str,
    grupos: int,
    cobertura: dict | None,
    excluidas: list[dict] | None = None,
    clave_concentrada: bool = False,
    letra_dominante_clave: str | None = None,
) -> str:
    from execution.estilo_infografia import PREAMBULO_INFOGRAFIA

    datos = resumen(registros)
    filas = []
    for r in registros:
        if r["estado"] == ESTADO_OK:
            estado = r"\textcolor{verdeSignal}{\faIcon{check}}"
        elif es_sin_entrega(r):
            estado = r"\textcolor{azulNoche}{\faIcon{times}}"
        else:
            estado = r"\textcolor{rojoAlerta}{\faIcon{exclamation-triangle}}"
        filas.append(
            " & ".join(
                [
                    str(r["grupo"]),
                    _tex(r["cedula"]),
                    _tex(r["nombre"]),
                    f"{r['aciertos']}/{r['total']}",
                    f"{float(r['nota_recalculada']):.2f}"
                    + (
                        r"\,\textdagger"
                        if (clave_concentrada and r.get("todo_dominante"))
                        else ""
                    ),
                    _nota_definitiva_tex(r),
                    _pegas_tex(r),
                    _duracion_tex(r),
                    _icono_justificacion(r),
                    estado,
                ]
            )
            + r" \\"
        )
    tabla = "\n".join(filas) if filas else r"\multicolumn{10}{c}{\textit{Sin entregas}} \\"

    calificados = [r for r in registros if es_sin_entrega(r)]
    cobertura_tex = ""
    if cobertura is None:
        cobertura_tex = (
            r"\begin{tcolorbox}[cajaContenido, title={Cobertura no verificable}]"
            "\nNo se pasó una nómina (\\texttt{--lista}), así que este acta lista "
            "solo a quien envió: no dice quién falta.\n\\end{tcolorbox}"
        )
    else:
        faltan = cobertura["faltantes"]
        cedulas_calificadas = {normalizar_cedula(r["cedula"]) for r in calificados}
        sin_calificar = [f for f in faltan
                         if normalizar_cedula(f["cedula"]) not in cedulas_calificadas]
        def item_calificado(r: dict) -> str:
            motivo = r.get("avisos") or "sin motivo registrado"
            if isinstance(motivo, list):
                motivo = "; ".join(str(m) for m in motivo if str(m).strip())
            return (
                f"\\item {_tex(r['nombre']) or '(sin nombre)'} --- "
                f"\\texttt{{{_tex(r['cedula'])}}}"
                + (f", grupo {r['grupo']}" if r.get("grupo") else "")
                + ": " + _tex(motivo)
            )

        if faltan and not sin_calificar:
            avisos = "\n".join(item_calificado(r) for r in calificados)
            cobertura_tex = (
                r"\begin{tcolorbox}[cajaContenido, title={Cobertura cerrada}]"
                f"\n{datos['entregas']} entregas + {len(calificados)} calificados con 0 "
                f"· cobertura {datos['notas_finales']}/{cobertura['esperados']}.\n"
                f"\\begin{{itemize}}\n{avisos}\n\\end{{itemize}}\n"
                "\\end{tcolorbox}"
            )
        elif faltan:
            items = "\n".join(
                f"\\item {_tex(f['nombre']) or '(sin nombre)'} --- \\texttt{{{_tex(f['cedula'])}}}"
                + (f", grupo {f['grupo']}" if f.get("grupo") else "")
                + (
                    f" --- \\textit{{{_tex(f['anotacion'])}}}"
                    if f.get("anotacion")
                    else ""
                )
                for f in sin_calificar
            )
            cerrado = ""
            if calificados:
                cerrado = (
                    f"\n{len(calificados)} ya fueron calificados con 0 por decisión docente:\n"
                    "\\begin{itemize}\n"
                    + "\n".join(item_calificado(r) for r in calificados)
                    + "\n\\end{itemize}"
                )
            cobertura_tex = (
                r"\begin{tcolorbox}[cajaContenido, title={Sin entrega}]"
                f"\n{len(sin_calificar)} de {cobertura['esperados']} en la nómina sin "
                f"calificar:\n\\begin{{itemize}}\n{items}\n\\end{{itemize}}"
                + cerrado + "\n\\end{tcolorbox}"
            )
        else:
            cobertura_tex = (
                r"\begin{tcolorbox}[cajaContenido, title={Cobertura completa}]"
                f"\nEntregaron los {cobertura['esperados']} de la nómina.\n\\end{{tcolorbox}}"
            )

    revisables = [r for r in registros
                  if r.get("estado") != ESTADO_OK and not es_sin_entrega(r)]
    remision_tex = (
        r" El motivo de cada una está en la caja «A revisar a mano»."
        if revisables
        else ""
    )
    revision_tex = ""
    if revisables:
        motivos_tex = []
        for r in revisables:
            avisos = r.get("avisos") or []
            if isinstance(avisos, str):
                avisos = [a.strip() for a in avisos.split(";") if a.strip()]
            motivos = [a for a in avisos if a]
            if not motivos:
                justif = r.get("justif_estado")
                if justif == "copiada":
                    motivos = ["justificación marcada como copiada"]
                elif justif == "falta":
                    motivos = ["justificación incompleta"]
                else:
                    motivos = ["la nota o los aciertos no cuadran con la clave vigente"]
            motivos_tex.append(
                "\\item \\texttt{" + _tex(r["cedula"]) + "} "
                + _tex(r.get("nombre") or "(sin nombre)") + ": "
                + _tex("; ".join(motivos))
            )
        revision_tex = (
            "\n\n"
            r"\begin{tcolorbox}[cajaContenido, title={A revisar a mano}]"
            f"\n{len(revisables)} fila(s) no publicables tal cual:\n"
            "\\begin{itemize}\n" + "\n".join(motivos_tex) + "\n\\end{itemize}\n\\end{tcolorbox}"
        )

    # Caja de entregas mal dirigidas (excluidas del acta y de la cobertura).
    excluidas_tex = ""
    if excluidas:
        items_excl = "\n".join(
            f"\\item {_tex(e.get('nombre') or '(sin nombre)')} --- "
            f"\\texttt{{{_tex(e.get('cedula') or '')}}}"
            + (
                f", archivada en grupo {e['grupo_archivado']}"
                if e.get("grupo_archivado")
                else ""
            )
            + (
                f", pertenece a {_tex(e['rol_real'])}/G{e['grupo_real']}"
                if e.get("rol_real") and e.get("grupo_real")
                else ""
            )
            + f": {_tex(e.get('motivo') or '')}"
            for e in excluidas
        )
        excluidas_tex = (
            "\n\n"
            r"\begin{tcolorbox}[cajaContenido, title={Entregas mal dirigidas (excluidas)}]"
            f"\n{len(excluidas)} entrega(s) archivadas en este Worker pero que pertenecen "
            "a otro grupo. NO se comparan contra esta clave y no cuentan en la cobertura; "
            "se listan para reenvío o tratamiento manual:\n"
            f"\\begin{{itemize}}\n{items_excl}\n\\end{{itemize}}\n\\end{{tcolorbox}}"
        )

    # Aviso de clave degenerada: no cambia nota ni estado, solo contexto. Las
    # filas marcadas con \textdagger{} respondieron la letra dominante en todas
    # las preguntas, así que con esta clave un acierto total no distingue saber
    # de responder al azar.
    concentrada_tex = ""
    if clave_concentrada and letra_dominante_clave:
        concentrada_tex = (
            "\n\n"
            r"\begin{tcolorbox}[cajaContenido, title={Clave degenerada (aviso)}]"
            "\nLa clave vigente concentra más de la mitad de las respuestas en la letra "
            f"\\textbf{{{_tex(letra_dominante_clave)}}}. Las filas marcadas con "
            r"\textdagger{} respondieron esa letra en TODAS las preguntas: con esta "
            "clave, un acierto total no distingue saber de responder al azar. No cambia "
            "la nota ni el estado; es contexto para la lectura del docente.\n"
            "\\end{tcolorbox}"
        )

    promedio = "--" if datos["promedio"] is None else f"{datos['promedio']:.2f}"
    promedio_final = (
        "--" if datos["promedio_final"] is None else f"{datos['promedio_final']:.2f}"
    )
    clave_mejor = "mejor_final" if calificados else "mejor"
    clave_peor = "peor_final" if calificados else "peor"
    etiqueta_mejor = "Mejor final" if calificados else "Mejor"
    etiqueta_peor = "Peor final" if calificados else "Peor"
    mejor = "--" if datos[clave_mejor] is None else f"{datos[clave_mejor]:.2f}"
    peor = "--" if datos[clave_peor] is None else f"{datos[clave_peor]:.2f}"
    resumen_extra = (
        r""" ~$\cdot$~ \textbf{Calificados con 0:} """
        + str(datos["sin_entrega_calificados"])
        + r""" ~$\cdot$~ \textbf{Calificaciones finales:} """
        + str(datos["notas_finales"])
        + r""" ~$\cdot$~ \textbf{Promedio final:} """
        + promedio_final
        if calificados else ""
    )
    definitivas_extra = (
        r""" ~$\cdot$~ \textbf{Definitivas:} """
        + str(datos["definitivas"])
        + (
            r""" ~$\cdot$~ \textbf{Promedio definitivo:} """
            + f"{datos['promedio_definitivo']:.2f}"
            if datos["promedio_definitivo"] is not None
            else ""
        )
        if datos["definitivas"]
        else ""
    )
    sin_entrega_tex = (
        r" Las filas marcadas con \textcolor{azulNoche}{\faIcon{times}} "
        r"corresponden a quienes no entregaron y fueron calificados con 0 por "
        r"decisión docente; el motivo está en la caja de cobertura."
        if calificados else ""
    )

    return (
        PREAMBULO_INFOGRAFIA
        + r"""
\begin{document}
\bandaTitulo{ACTA DE CUESTIONARIO}{"""
        + _tex(titulo)
        + r"""}
\begin{center}
\small """
        + _tex(curso)
        + r""" ~$\cdot$~ \texttt{"""
        + _tex(cuestionario)
        + r"""} ~$\cdot$~ último envío: """
        + _tex(fecha or "--")
        + r"""
\end{center}

\begin{tcolorbox}[tarjetaDato, title={Resumen}]
\textbf{Entregas:} """
        + str(datos["entregas"])
        + r""" ~$\cdot$~ \textbf{Promedio:} """
        + promedio
        + resumen_extra
        + definitivas_extra
        + r""" ~$\cdot$~ \textbf{"""
        + etiqueta_mejor
        + r""":} """
        + mejor
        + r""" ~$\cdot$~ \textbf{"""
        + etiqueta_peor
        + r""":} """
        + peor
        + r""" ~$\cdot$~ \textbf{A revisar:} """
        + str(datos["a_revisar"])
        + r"""
\end{tcolorbox}

"""
        + cobertura_tex
        + excluidas_tex
        + concentrada_tex
        + revision_tex
        + r"""

\section*{Resultados por grupo}
\begin{longtable}{@{}c l p{2.9cm} r r r r r c c@{}}
\toprule
\textbf{G} & \textbf{Cédula} & \textbf{Nombre} & \textbf{Aciertos} & \textbf{Prelim.} & \textbf{Final} & \textbf{"""
        + ETIQUETA_PEGAS
        + r"""} & \textbf{Dur.} & \textbf{J} & \textbf{Estado} \\
\midrule
\endhead
"""
        + tabla
        + r"""
\bottomrule
\end{longtable}

\smallskip
{\footnotesize \textbf{Prelim.} es la nota recalculada con la clave vigente
($10\cdot\text{aciertos}/\text{preguntas}$): la que el alumno vio al entregar.
\textbf{Final} es la nota que el docente registra tras leer las justificaciones
(\texttt{--} mientras no la haya decidido). \textbf{"""
        + ETIQUETA_PEGAS
        + r"""} son los eventos de
pegado que contó la página en los campos de justificación y \textbf{Dur.} la
duración que declaró (inicio a entrega): ninguno de los dos es una sanción ni
prueba de copia, se imprimen como contexto de la lectura. Las filas marcadas con
\textcolor{rojoAlerta}{\faIcon{exclamation-triangle}} \textbf{no son publicables
tal cual}: la nota o los \texttt{aciertos} no cuadran con la clave vigente, o la
justificación está incompleta o coincide con la de otro alumno."""
        + remision_tex
        + sin_entrega_tex
        + r""" Grupos declarados: """
        + str(grupos)
        + r""".}

\end{document}
"""
    )


def latex_justificaciones(
    registros: list[dict],
    preguntas: list[dict],
    *,
    titulo: str,
    curso: str,
    cuestionario: str,
    fecha: str,
    items: tuple[int, ...] | list[int],
) -> str:
    """Documento para que el docente lea las justificaciones y decida la nota.

    Los enunciados y opciones se imprimen **una sola vez**; por estudiante va
    solo la opción elegida y su justificación. Repetir el enunciado en cada
    bloque multiplicaría el PDF por el número de alumnos sin aportar nada.
    """
    from execution.estilo_infografia import PREAMBULO_INFOGRAFIA

    numeros = sorted({int(n) for n in items})
    por_numero = {int(p.get("numero", 0)): p for p in preguntas}

    enunciados_tex: list[str] = []
    for numero in numeros:
        pregunta = por_numero.get(numero)
        if not pregunta:
            enunciados_tex.append(
                f"\\subsection*{{Pregunta {numero}}}\n"
                r"\textit{[El enunciado no está en la fuente actual.]}"
            )
            continue
        opciones = "\n".join(
            f"\\item \\textbf{{{_tex(str(o.get('letra', '')))})}} {_tex(str(o.get('texto', '')))}"
            for o in pregunta.get("opciones", [])
        )
        bloque = (
            f"\\subsection*{{Pregunta {numero}}}\n"
            + _tex(str(pregunta.get("enunciado", "")))
        )
        if opciones:
            bloque += "\n\\begin{itemize}\n" + opciones + "\n\\end{itemize}"
        enunciados_tex.append(bloque)

    bloques: list[str] = []
    for registro in registros:
        sin_entrega = es_sin_entrega(registro)
        cabecera = (
            f"\\subsection*{{{_tex(registro.get('nombre') or '(sin nombre)')} --- "
            f"\\texttt{{{_tex(registro['cedula'])}}} "
            f"(grupo {registro.get('grupo') or '--'})}}\n"
            f"Preliminar: \\textbf{{{float(registro['nota_recalculada']):.2f}/10}} "
            f"({registro.get('aciertos', 0)}/{registro.get('total', 0)} correctas). "
            f"Definitiva: {_nota_definitiva_tex(registro)}."
        )
        if sin_entrega:
            bloques.append(
                cabecera
                + "\n\n"
                + r"\textit{Sin entrega: no hay respuestas ni justificaciones que revisar.}"
            )
            continue
        cuerpo: list[str] = []
        respuestas = registro.get("respuestas") or {}
        justificaciones = registro.get("justificaciones") or {}
        for numero in numeros:
            elegida = str(respuestas.get(str(numero), "") or "--")
            texto = str(justificaciones.get(str(numero), "") or "").strip()
            contenido = _tex_partible(texto) if texto else r"\textit{[sin justificación]}"
            cuerpo.append(
                f"\\item[Pregunta {numero} --- elegiste {_tex(elegida)}.] {contenido}"
            )
        if cuerpo:
            bloques.append(
                cabecera
                + "\n\\begin{description}\n"
                + "\n".join(cuerpo)
                + "\n\\end{description}"
            )
        else:
            bloques.append(cabecera + "\n\n" + r"\textit{Sin justificaciones exigidas.}")

    if not numeros:
        aviso = (
            r"\begin{tcolorbox}[cajaContenido, title={Sin justificaciones}]"
            "\nEste cuestionario no declara preguntas que exijan justificación: "
            "no hay nada que revisar antes de la nota definitiva.\n\\end{tcolorbox}"
        )
    else:
        aviso = (
            r"\begin{tcolorbox}[cajaContenido, title={Cómo leer este documento}]"
            "\nLa \\textbf{nota preliminar} sale de los aciertos y es la que el "
            "alumno vio al entregar. La \\textbf{definitiva} la decides tú tras "
            "leer estas justificaciones; se registra con "
            r"\texttt{flujo\_registrar\_nota\_definitiva.py} y el acta la muestra "
            "en la columna \\textbf{Final}. El texto está tal como lo escribió el "
            "alumno (solo se escaparon los caracteres de LaTeX).\n\\end{tcolorbox}"
        )

    return (
        PREAMBULO_INFOGRAFIA
        + r"""
\begin{document}
\bandaTitulo{JUSTIFICACIONES}{"""
        + _tex(titulo)
        + r"""}
\begin{center}
\small """
        + _tex(curso)
        + r""" ~$\cdot$~ \texttt{"""
        + _tex(cuestionario)
        + r"""} ~$\cdot$~ último envío: """
        + _tex(fecha or "--")
        + r"""
\end{center}

"""
        + aviso
        + r"""

\section*{Enunciados y opciones}
"""
        + ("\n".join(enunciados_tex) if enunciados_tex else r"\textit{Sin preguntas.}")
        + r"""

\section*{Justificaciones por estudiante}
"""
        + ("\n\n".join(bloques) if bloques else r"\textit{Sin entregas.}")
        + r"""

\end{document}
"""
    )


def _git_ignorado(ruta: Path) -> bool:
    proc = subprocess.run(
        ["git", "check-ignore", "-q", str(ruta)],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode == 0


def _escribir(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")


def _compilar_pdf(latex: str, destino: Path, trabajo: str) -> tuple[bool, str]:
    from execution.compile_latex import compile_latex_code

    salida = RAIZ / ".tmp" / "latex_build" / trabajo
    # compile_latex_code imprime progreso por stdout; se desvía a stderr para que
    # `--json` siga emitiendo un único JSON parseable por stdout.
    with contextlib.redirect_stdout(sys.stderr):
        resultado = compile_latex_code(
            latex, job_name=trabajo, output_dir=str(salida), clean=False
        )
    generado = salida / f"{trabajo}.pdf"
    if not resultado.get("success") or not generado.is_file():
        return False, str(resultado.get("error") or "pdflatex no produjo el PDF")
    log = (salida / f"{trabajo}.log").read_text(encoding="utf-8", errors="ignore")
    errores = re.findall(r"^! (.+)$", log, re.M)
    if errores:
        return False, "; ".join(errores[:3])
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(generado.read_bytes())
    return True, ""


def _quitar_comentarios(texto: str) -> str:
    """Quita comentarios `//` de un JSONC respetando las cadenas.

    Un `re.sub(r"//.*$", "")` a secas se come las URLs (`https://...`) y deja el
    archivo ilegible: hay que saber si el `//` está dentro de una cadena.
    """
    salida: list[str] = []
    en_cadena = False
    escape = False
    i = 0
    largo = len(texto)
    while i < largo:
        ch = texto[i]
        if en_cadena:
            salida.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                en_cadena = False
            i += 1
            continue
        if ch == '"':
            en_cadena = True
            salida.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < largo and texto[i + 1] == "/":
            while i < largo and texto[i] != "\n":
                i += 1
            continue
        salida.append(ch)
        i += 1
    return "".join(salida)


def _quitar_comentarios(texto: str) -> str:
    """Quita comentarios `//` de un JSONC sin tocar los que van dentro de cadenas.

    Un `re.sub(r"//.*$", ...)` a secas se come las URLs (`"https://..."`) y deja
    el archivo ilegible; por eso se recorre caracter a caracter.
    """
    salida: list[str] = []
    en_cadena = False
    escape = False
    i = 0
    largo = len(texto)
    while i < largo:
        ch = texto[i]
        if en_cadena:
            salida.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                en_cadena = False
            i += 1
            continue
        if ch == '"':
            en_cadena = True
            salida.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < largo and texto[i + 1] == "/":
            while i < largo and texto[i] != "\n":
                i += 1
            continue
        salida.append(ch)
        i += 1
    return "".join(salida)


def _repo_por_defecto() -> str | None:
    config = RAIZ / "Proyectos" / "cuestionarios-worker" / "wrangler.jsonc"
    if not config.is_file():
        return None
    try:
        datos = json.loads(_quitar_comentarios(config.read_text(encoding="utf-8")))
    except json.JSONDecodeError:
        return None
    repo = datos.get("vars", {}).get("REPO_RESULTADOS")
    return repo if isinstance(repo, str) and repo else None


def _resultado(status: str, code: int, **extra) -> dict:
    return {"status": status, "code": code, **extra}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Descarga las entregas del repo privado y genera el acta."
    )
    parser.add_argument("--fuente", required=True, help="Markdown del cuestionario.")
    parser.add_argument(
        "--respuestas",
        default=None,
        help="Archivo de respuestas (por defecto, <fuente>_respuestas.md si existe).",
    )
    parser.add_argument("--repo", default=None, help="owner/repo privado de resultados.")
    parser.add_argument("--rama", default="main", help="Rama del repo (main).")
    parser.add_argument("--cuestionario", default=None, help="Id del cuestionario (slug de la fuente).")
    parser.add_argument("--lista", default=None, help="Nómina CSV/YAML para detectar faltantes.")
    parser.add_argument(
        "--mal-dirigidas",
        default=None,
        metavar="JSON",
        help=(
            "Reglas de entregas mal dirigidas (JSON). Por defecto, "
            "<fuente>.parent.parent/revision/mal_dirigidas.json si existe. Las "
            "entregas archivadas en este Worker pero que pertenecen a otro grupo "
            "se excluyen del acta y de la cobertura, y se listan aparte con su "
            "motivo. Archivo roto = fallo (código 3), nunca exclusión a medias."
        ),
    )
    parser.add_argument(
        "--calificaciones",
        default=None,
        metavar="YAML",
        help=(
            "Descriptor de ausencias calificadas por decisión docente. Exige "
            "--lista: solo puede dar 0 a quien figure como faltante y no haya "
            "entregado. Mismo esquema que el consolidado semanal."
        ),
    )
    parser.add_argument("--salida", default=None, help="Ruta del acta CSV.")
    parser.add_argument("--pdf", default=None, help="Ruta del acta PDF.")
    parser.add_argument("--sin-pdf", action="store_true", help="No generar el PDF.")
    parser.add_argument(
        "--definitivas",
        default=None,
        help=(
            "Libro de notas definitivas (CSV). Por defecto, "
            "notas_definitivas_<cuestionario>.csv junto al acta; si no existe, "
            "el acta sale sin columna Final rellenada."
        ),
    )
    parser.add_argument(
        "--justificaciones",
        default=None,
        help=(
            "Ruta del PDF de justificaciones para el docente. Por defecto, "
            "justificaciones_<cuestionario>.pdf junto al acta."
        ),
    )
    parser.add_argument(
        "--sin-justificaciones",
        action="store_true",
        help="No generar el PDF de justificaciones (solo el acta).",
    )
    parser.add_argument("--fecha", default=None, help="Fecha del acta (por defecto, el último envío).")
    parser.add_argument(
        "--token-env",
        default=None,
        help=(
            "Variable de entorno/.env con el token de lectura. Por defecto se "
            "deriva del repo: `...-lab2` → GITHUB_TOKEN_RESULTADOS_LAB2, el repo "
            "base → GITHUB_TOKEN_RESULTADOS."
        ),
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args()

    def terminar(resultado: dict, code: int) -> int:
        if args.json:
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            estado = resultado.get("status")
            mensaje = resultado.get("message") or ""
            print(f"[{estado}] {mensaje}" if mensaje else f"[{estado}]")
            for clave in ("acta_csv", "acta_pdf", "entregas", "promedio", "a_revisar"):
                if resultado.get(clave) is not None:
                    print(f"  {clave}: {resultado[clave]}")
            for aviso in resultado.get("avisos", []) or []:
                print(f"  ! {aviso}")
        return code

    fuente = Path(args.fuente).resolve()
    respuestas = (
        Path(args.respuestas).resolve()
        if args.respuestas
        else fuente.with_name(fuente.stem + "_respuestas.md")
    )
    try:
        datos_fuente = md_a_html.cargar_clave(fuente, respuestas if respuestas.is_file() else None)
    except (OSError, ValueError) as exc:
        return terminar(_resultado("error", EXIT_DATOS, message=str(exc)), EXIT_DATOS)

    clave = datos_fuente["clave"]
    if not clave:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message="la fuente no tiene clave: sin ella no se puede recalcular la nota",
            ),
            EXIT_DATOS,
        )
    total = datos_fuente["n_preguntas"]
    grupos = datos_fuente["grupos"] or 1
    meta = datos_fuente["meta"]
    cuestionario = args.cuestionario or md_a_html._slug(fuente.stem)
    curso = str(meta.get("curso") or "CURSO")
    titulo = str(meta.get("titulo") or cuestionario)

    # --- exclusiones (mal dirigidas): dato explícito, falla rápido si está roto ---
    try:
        ruta_mal_dirigidas = exclusiones_entregas.ruta_mal_dirigidas(
            [fuente],
            Path(args.mal_dirigidas).resolve() if args.mal_dirigidas else None,
        )
        reglas_mal_dirigidas = exclusiones_entregas.leer_mal_dirigidas(ruta_mal_dirigidas)
    except exclusiones_entregas.ExclusionError as exc:
        return terminar(_resultado("error", EXIT_DATOS, message=str(exc)), EXIT_DATOS)

    repo = args.repo or _repo_por_defecto()
    if not repo:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=(
                    "no se pudo determinar el repo de resultados: pasar --repo o "
                    "definir vars.REPO_RESULTADOS en Proyectos/cuestionarios-worker/wrangler.jsonc"
                ),
            ),
            EXIT_DATOS,
        )

    variable = _variable_token(repo, args.token_env)
    token = _token(variable) or _token("GITHUB_TOKEN")
    if not token:
        return terminar(
            _resultado(
                "error",
                EXIT_RED,
                message=(
                    f"sin token de lectura: añadir {variable}=<PAT> a .env "
                    "(Contents: Read and write sobre el repo de resultados)"
                ),
            ),
            EXIT_RED,
        )

    salida_csv = (
        Path(args.salida).resolve()
        if args.salida
        else RAIZ
        / "cursos"
        / curso
        / "evaluaciones"
        / "resultados"
        / f"acta_{cuestionario}.csv"
    )
    salida_pdf = (
        Path(args.pdf).resolve()
        if args.pdf
        else salida_csv.with_suffix(".pdf")
    )
    salida_definitivas = (
        Path(args.definitivas).resolve()
        if args.definitivas
        else salida_csv.with_name(f"notas_definitivas_{cuestionario}.csv")
    )
    salida_justificaciones = (
        Path(args.justificaciones).resolve()
        if args.justificaciones
        else salida_csv.with_name(f"justificaciones_{cuestionario}.pdf")
    )
    # El acta, el libro de notas y el PDF de justificaciones llevan nombres y
    # cédulas: los cuatro deben caer en una ruta ignorada por git.
    rutas_sensibles = [salida_csv, salida_definitivas]
    if not args.sin_pdf:
        rutas_sensibles.append(salida_pdf)
    if not args.sin_justificaciones:
        rutas_sensibles.append(salida_justificaciones)
    for ruta in rutas_sensibles:
        if not _git_ignorado(ruta):
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=(
                        f"{ruta} no está ignorada por git y el acta lleva nombres y "
                        "cédulas: elegir una ruta dentro de "
                        "cursos/<CURSO>/evaluaciones/resultados/ o de .tmp/"
                    ),
                ),
                EXIT_DATOS,
            )

    try:
        rutas = listar_rutas(repo, args.rama, token, cuestionario)
    except urllib.error.HTTPError as exc:
        detalle = {
            401: "token inválido",
            403: "sin permiso sobre el repo",
            404: "repo o rama inexistente",
        }.get(exc.code, str(exc.reason))
        return terminar(
            _resultado_red(f"{repo}@{args.rama}: HTTP {exc.code} ({detalle})"), EXIT_RED
        )
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        return terminar(
            _resultado_red(f"no se pudo listar {repo}: {exc}"), EXIT_RED
        )

    registros: list[dict] = []
    invalidos: list[dict] = []
    for ruta in rutas:
        try:
            contenido = descargar(repo, ruta, args.rama, token)
        except (urllib.error.HTTPError, urllib.error.URLError, OSError, ValueError,
                json.JSONDecodeError) as exc:
            invalidos.append({"archivo": ruta, "avisos": [f"no se pudo descargar: {exc}"]})
            continue
        problemas, registro = validar_registro(
            contenido,
            cuestionario=cuestionario,
            total=total,
            grupos=grupos,
            clave=clave,
            archivo=ruta,
            justificacion_items=datos_fuente["justificacion_items"],
            min_justificacion=int(datos_fuente["meta"].get("min_justificacion") or 40),
        )
        if registro is None:
            invalidos.append({"archivo": ruta, "avisos": problemas})
            continue
        registros.append(registro)

    # Excluir las mal dirigidas ANTES de las copias y la cobertura: respondieron
    # otro examen, así que no deben influir en la detección de copias del grupo
    # ni contar como entrega propia. Es un dato (el JSON de reglas), no una
    # decisión del script.
    excluidos: list[dict] = []
    if reglas_mal_dirigidas:
        registros, excluidos = exclusiones_entregas.filtrar(
            registros, reglas_mal_dirigidas, cuestionario
        )

    copias = marcar_copias(
        registros,
        datos_fuente["justificacion_items"],
        evidencia=datos_fuente.get("justificacion_evidencia", ()),
    )
    registros = ordenar(registros)
    avisos: list[str] = []
    for r in registros:
        avisos.extend(f"{r['archivo']}: {a}" for a in r["avisos"])
    for item in invalidos:
        avisos.extend(f"{item['archivo']}: {a}" for a in item["avisos"])
    if excluidos:
        avisos.append(
            f"{len(excluidos)} entrega(s) mal dirigidas excluidas del acta "
            f"(archivadas en este Worker pero de otro grupo)"
        )
        cedulas_excluidas = {e["cedula"] for e in excluidos}
        for regla in exclusiones_entregas.reglas_para(
            reglas_mal_dirigidas, cuestionario
        ).values():
            if regla["cedula"] not in cedulas_excluidas:
                avisos.append(
                    f"la regla de mal dirigida de {regla['cedula']} no casó con "
                    f"ninguna entrega archivada en {cuestionario} (regla obsoleta "
                    f"o ese alumno no llegó a enviar)"
                )

    cobertura = None
    if args.lista:
        ruta_lista = Path(args.lista).resolve()
        if not ruta_lista.is_file():
            return terminar(
                _resultado("error", EXIT_IO, message=f"no existe la nómina: {ruta_lista}"),
                EXIT_IO,
            )
        try:
            nomina, problemas_lista = leer_lista(ruta_lista)
        except (OSError, ValueError) as exc:
            return terminar(
                _resultado("error", EXIT_IO, message=f"nómina ilegible: {exc}"), EXIT_IO
            )
        avisos.extend(problemas_lista)
        cobertura = comparar(nomina, registros)
        if cobertura["faltantes"]:
            avisos.append(
                f"{len(cobertura['faltantes'])} estudiante(s) de la nómina sin entrega"
            )
        if cobertura["sobrantes"]:
            avisos.append(
                f"{len(cobertura['sobrantes'])} entrega(s) de cédulas que no están en la nómina"
            )
        if cobertura["grupo_distinto"]:
            avisos.append(
                f"grupo declarado en la nómina distinto del envío: {cobertura['grupo_distinto']}"
            )
    else:
        avisos.append(
            "sin --lista no se puede saber quién falta: el acta solo incluye a quien envió"
        )

    decision = None
    if args.calificaciones:
        try:
            registros, decision = aplicar_calificaciones(
                registros, cobertura, Path(args.calificaciones).resolve()
            )
        except ValueError as exc:
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=f"descriptor de inasistencias inválido: {exc}",
                ),
                EXIT_DATOS,
            )
        avisos.append(
            f"{decision['ruta']}: {len(decision['calificados'])} ausencia(s) calificada(s) "
            f"por decisión docente ({decision['fecha_decision']})"
        )

    # El libro de notas definitivas es la fuente de verdad de la decisión
    # docente: se lee y se fusiona sobre las filas del acta. Sin libro, el acta
    # sale con la columna Final vacía, que es el estado correcto antes de
    # corregir. Un libro ilegible NO se ignora en silencio.
    ledger: dict[str, dict] = {}
    if salida_definitivas.is_file():
        try:
            ledger, problemas_ledger = leer_ledger(
                salida_definitivas.read_text(encoding="utf-8")
            )
        except OSError as exc:
            return terminar(
                _resultado(
                    "error",
                    EXIT_IO,
                    message=f"no se pudo leer el libro de notas {salida_definitivas}: {exc}",
                ),
                EXIT_IO,
            )
        avisos.extend(f"{salida_definitivas.name}: {p}" for p in problemas_ledger)
    registros, avisos_fusion = fusionar(registros, ledger)
    avisos.extend(avisos_fusion)

    datos_resumen = resumen(registros)
    fecha = args.fecha or datos_resumen["ultimo_envio"] or ""

    # Constancia de clave degenerada (p. ej. todo-A en S02): si la clave vigente
    # concentra más de la mitad en una letra, marcar a quien la eligió en TODAS
    # las preguntas. NO cambia el estado ni la nota: solo añade un aviso y un
    # \textdagger{} en la fila para que el docente sepa que ese acierto total no
    # distingue saber de azar. La marca es en memoria; el CSV no lleva columna
    # nueva (su esquema es fijo y lo verifica el consolidado semanal).
    clave_concentrada = barajar_cuestionario._clave_degenerada(clave)
    letra_dom = letra_dominante(clave) if clave_concentrada else None
    if letra_dom:
        for r in registros:
            resp = r.get("respuestas") or {}
            r["todo_dominante"] = bool(resp) and all(v == letra_dom for v in resp.values())

    try:
        _escribir(salida_csv, csv_texto(registros))
    except OSError as exc:
        return terminar(
            _resultado("error", EXIT_IO, message=f"no se pudo escribir el acta: {exc}"),
            EXIT_IO,
        )

    pdf_ok, pdf_error = True, ""
    if not args.sin_pdf:
        latex = latex_acta(
            registros,
            titulo=titulo,
            curso=curso,
            cuestionario=cuestionario,
            fecha=fecha,
            grupos=grupos,
            cobertura=cobertura,
            excluidas=excluidos,
            clave_concentrada=clave_concentrada,
            letra_dominante_clave=letra_dom,
        )
        pdf_ok, pdf_error = _compilar_pdf(
            latex, salida_pdf, f"acta_{cuestionario}"
        )
        if not pdf_ok:
            avisos.append(f"el PDF no se generó: {pdf_error}")

    justificaciones_ok = None
    if not args.sin_justificaciones:
        latex_just = latex_justificaciones(
            registros,
            datos_fuente["preguntas"],
            titulo=titulo,
            curso=curso,
            cuestionario=cuestionario,
            fecha=fecha,
            items=datos_fuente["justificacion_items"],
        )
        justificaciones_ok, error_just = _compilar_pdf(
            latex_just, salida_justificaciones, f"justificaciones_{cuestionario}"
        )
        if not justificaciones_ok:
            avisos.append(f"el PDF de justificaciones no se generó: {error_just}")

    resultado = {
        "status": "error" if (invalidos or datos_resumen["a_revisar"]) else "ok",
        "code": EXIT_INVALIDOS if (invalidos or datos_resumen["a_revisar"]) else EXIT_OK,
        "repo": repo,
        "rama": args.rama,
        "cuestionario": cuestionario,
        "preguntas": total,
        "grupos": grupos,
        "acta_csv": str(salida_csv),
        "acta_pdf": None if args.sin_pdf else (str(salida_pdf) if pdf_ok else None),
        "libro_definitivas": str(salida_definitivas),
        "definitivas_registradas": len(ledger),
        "justificaciones_pdf": (
            None
            if args.sin_justificaciones
            else (str(salida_justificaciones) if justificaciones_ok else None)
        ),
        "entregas": datos_resumen["entregas"],
        "excluidas": len(excluidos),
        "excluidas_detalle": [
            {
                "cedula": e.get("cedula"),
                "nombre": e.get("nombre"),
                "grupo_real": e.get("grupo_real"),
                "rol_real": e.get("rol_real"),
            }
            for e in excluidos
        ],
        "sin_entrega_calificados": datos_resumen["sin_entrega_calificados"],
        "promedio": datos_resumen["promedio"],
        "promedio_final": datos_resumen["promedio_final"],
        "a_revisar": datos_resumen["a_revisar"],
        "resumen": datos_resumen,
        "cobertura": cobertura,
        "descriptor_calificaciones": decision["ruta"] if decision else None,
        "avisos": avisos,
    }
    if not args.json:
        print(f"Acta de {cuestionario}: {datos_resumen['entregas']} entrega(s)")
        if registros:
            ancho = max(len(r["nombre"]) for r in registros)
            for r in registros:
                marca = " " if r["estado"] == "ok" else "!"
                print(
                    f"  {marca} G{r['grupo']} {r['cedula']:<10} "
                    f"{r['nombre']:<{ancho}} {r['aciertos']:>2}/{r['total']:<2} "
                    f"{float(r['nota_recalculada']):>5.2f}"
                )
        print(f"  CSV: {salida_csv}")
        if not args.sin_pdf and pdf_ok:
            print(f"  PDF: {salida_pdf}")
        if not args.sin_justificaciones and justificaciones_ok:
            print(f"  Justificaciones: {salida_justificaciones}")
        if ledger:
            print(f"  Notas definitivas: {len(ledger)} en {salida_definitivas}")
        for aviso in avisos:
            print(f"  ! {aviso}")
        return resultado["code"]

    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return resultado["code"]


def _resultado_red(mensaje: str) -> dict:
    return _resultado("error", EXIT_RED, message=mensaje)


if __name__ == "__main__":
    sys.exit(main())
