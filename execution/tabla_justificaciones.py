#!/usr/bin/env python3
r"""
tabla_justificaciones.py — MÓDULO CONGELADO (helpers compartidos de la tabla S02).

Historia: este archivo era `comparar_justificaciones.py` hasta el commit
`54bd9a2`, que lo reescribió por completo para la comparación cruzada entre
roles de S03 (API nueva: `cargar_rol`/`comparar`/`latex_informe`). Esa
reescritura eliminó los helpers de la tabla privada que todavía consumía
`detectar_copias_informes_grupos.py` (huellas literales de informes, S02), y lo
dejó roto con `AttributeError: module 'comparar_justificaciones' has no
attribute 'celda_md'`.

Se restaura aquí, congelado y renombrado, el módulo anterior a `54bd9a2`
(`git show 54bd9a2^:execution/comparar_justificaciones.py`) porque
`detectar_copias_informes_grupos.py` depende de sus símbolos públicos:
`armar_filas`, `cargar_cuestionario`, `cargar_entregas`, `celda_md`,
`ComparacionError`, `D`, `leer_mal_dirigidas`, `patron_fuentes`,
`ruta_mal_dirigidas`, `validar_salidas`.

NO es la comparación cruzada de S03: eso vive en `comparar_justificaciones.py`.
Este módulo es sólo la tabla privada de apoyo a la revisión docente de S02 y la
fuente de los helpers de exclusión de mal dirigidas. No añadir aquí lógica
nueva: si hace falta extenderlo, preferir `comparar_justificaciones.py` o un
módulo propio.

Propósito deliberadamente limitado: poner frente a frente, para CADA pregunta y
CADA estudiante, el texto que escribió el alumno y la explicación de referencia
que ya existe en el `*_original_con_respuestas.md`. La tabla **no decide** si la
justificación está bien o mal, **no calcula nota** y **no publica nada**: deja una
columna en blanco para que el profesor escriba su veredicto.

Reutiliza, sin duplicarlas, las reglas ya existentes:
  - `descargar_resultados`: descarga/lectura del repo privado, validación del
    archivo contra la clave vigente, detección de copias, orden y escape LaTeX.
  - `md_a_html`: lectura de la fuente, su clave y la lista de ítems exigidos.

La salida lleva nombres, cédulas y la clave, así que sólo se escribe en rutas
ignoradas por git (la misma barrera que el acta). Sin fechas ni "ahora": el mismo
contenido de entregas produce los mismos bytes.

Códigos: 0 ok · 1 E/S · 3 fuente/ruta inválida · 4 red/credenciales ·
5 hubo entregas archivadas inválidas (se omiten de la tabla y se informa).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import urllib.error
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "execution"))

import descargar_resultados as D  # noqa: E402  (barrera, validación y descarga)
import md_a_html as M  # noqa: E402  (única lectura de la fuente y su clave)

EXIT_OK = 0
EXIT_IO = 1
EXIT_DATOS = 3
EXIT_RED = 4
EXIT_INVALIDOS = 5

PREGUNTA_RE = re.compile(r"(?m)^## Pregunta (\d+)\s*$")
RESPUESTA_RE = re.compile(r"(?m)^\*\*(?:Respuesta|Answer):\*\*\s*(.*)$")
EXPLICACION_RE = re.compile(r"^\*\*(?:Explicación|Explanation):\*\*\s*$")
OPCION_EXP_RE = re.compile(r"^-\s*([A-E])\s*([✓✗])\s*(.*)$")
SEMANA_POR_DEFECTO = "SEMANA_02"


class ComparacionError(Exception):
    def __init__(self, mensaje: str, code: int = EXIT_DATOS):
        super().__init__(mensaje)
        self.code = code


def patron_fuentes(semana: str) -> str:
    """Patrón de los cuestionarios separados de una semana (`S02` → `S2`)."""
    coincide = re.fullmatch(r"SEMANA_(\d{2})", semana)
    if not coincide:
        raise ComparacionError(
            f"semana inválida: {semana!r}; use SEMANA_NN", EXIT_DATOS
        )
    return f"ROL_*_CUESTIONARIO_S{int(coincide.group(1))}.md"


def ruta_referencia(fuente: Path) -> Path:
    """Original con explicaciones; si no existe, el solucionario canónico.

    S02 conserva el respaldo `_original_con_respuestas.md`. S03 no lo tiene en
    `fuentes/`: el solucionario `_respuestas.md` es el mismo canónico con
    marcadores `Answer`/`Explanation` y contiene las mismas razones ✓/✗.
    """
    original = fuente.with_name(f"{fuente.stem}_original_con_respuestas.md")
    return original if original.is_file() else fuente.with_name(
        f"{fuente.stem}_respuestas.md"
    )


def ruta_mal_dirigidas(fuentes: list[Path], explicita: Path | None = None) -> Path | None:
    """Convención: `<SEMANA>/revision/mal_dirigidas.json`, junto a la tabla."""
    if explicita is not None:
        return explicita
    if not fuentes:
        return None
    return fuentes[0].parent.parent / "revision" / "mal_dirigidas.json"


def clave_registro(cuestionario: str, cedula: Any) -> str:
    """Clave estable `cuestionario:cedula` para la lista de exclusión."""
    return f"{cuestionario}:{str(cedula or '').strip().upper()}"


def leer_mal_dirigidas(ruta: Path | None) -> list[dict]:
    """Reglas de entregas mal dirigidas: dato explícito, no decisión del script.

    Es un archivo JSON local e ignorado por git (vive junto a la tabla privada).
    No existe → lista vacía, así que S03 no cambia. Existe y está mal formado →
    falla ruidosamente con código 3: una lista a medias excluiría alumnos en
    silencio, que es justo el error que esta barrera evita en el acta.
    """
    if ruta is None or not ruta.is_file():
        return []
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise ComparacionError(
            f"mal dirigidas: no se pudo leer {ruta}: {exc}", EXIT_DATOS
        ) from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("reglas"), list):
        raise ComparacionError("mal_dirigidas: falta `reglas` (lista)", EXIT_DATOS)
    reglas: list[dict] = []
    vistos: set[str] = set()
    for entrada in datos["reglas"]:
        if not isinstance(entrada, dict):
            raise ComparacionError(
                "mal_dirigidas: cada regla debe ser un objeto", EXIT_DATOS
            )
        cuestionario = str(entrada.get("cuestionario") or "").strip()
        cedula = str(entrada.get("cedula") or "").strip().upper()
        motivo = str(entrada.get("motivo") or "").strip()
        if not cuestionario or not cedula or not motivo:
            raise ComparacionError(
                "mal_dirigidas: cuestionario, cedula y motivo son obligatorios",
                EXIT_DATOS,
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


# --------------------------------------------------------------------------- #
# Funciones puras (sin red): las prueba execution/test_comparar_justificaciones.py
# --------------------------------------------------------------------------- #
def extraer_referencias(texto: str) -> dict[int, dict]:
    """Extrae `Respuesta` y las razones ✓/✗ de cada pregunta del original privado."""
    partes = PREGUNTA_RE.split(texto)
    if len(partes) < 3:
        raise ComparacionError("no hay preguntas `## Pregunta N` en el original")
    referencias: dict[int, dict] = {}
    for indice in range(1, len(partes), 2):
        numero = int(partes[indice])
        bloque = partes[indice + 1]
        respuesta = RESPUESTA_RE.search(bloque)
        if respuesta is None:
            raise ComparacionError(f"pregunta {numero}: falta `**Respuesta:**`")
        razones: list[dict] = []
        dentro = False
        for linea in bloque.splitlines():
            if EXPLICACION_RE.match(linea.strip()):
                dentro = True
                continue
            if not dentro:
                continue
            opcion = OPCION_EXP_RE.match(linea.strip())
            if opcion:
                razones.append(
                    {
                        "letra": opcion.group(1),
                        "correcta": opcion.group(2) == "✓",
                        "texto": opcion.group(3).strip(),
                    }
                )
            elif razones and not linea.strip():
                continue
        if not razones:
            raise ComparacionError(
                f"pregunta {numero}: falta la `**Explicación:**` con razones `- X ✓/✗`"
            )
        referencias[numero] = {
            "respuesta": respuesta.group(1).strip(),
            "razones": razones,
        }
    numeros = sorted(referencias)
    if numeros != list(range(1, len(numeros) + 1)):
        raise ComparacionError(f"numeración no consecutiva en el original: {numeros}")
    return referencias


def _plano(texto: Any) -> str:
    """Una sola línea, sin backticks: celdas de tabla deterministas."""
    return " ".join(("" if texto is None else str(texto)).replace("`", "").split())


def celda_md(texto: Any) -> str:
    return _plano(texto).replace("|", r"\|")


def unicode_a_texto(texto: str) -> str:
    """Normaliza lo que pdflatex no compone: invisibles y operadores unicode.

    Los estudiantes escriben en Markdown y sus justificaciones llegan con
    espacios de ancho cero (U+200B) y signos como `≥`. `inputenc utf8` no los
    conoce: pasarlos crudos al PDF produce `Unicode character ... not set up`.
    Se normalizan ANTES del escape de `descargar_resultados._tex`, de modo que
    el Markdown conserva el texto original y solo la tabla PDF se adapta.
    """
    for invisible in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u00a0"):
        texto = texto.replace(invisible, " " if invisible == "\u00a0" else "")
    for simbolo, equivalente in (
        ("≥", ">="), ("≤", "<="), ("≠", "!="), ("→", "->"), ("←", "<-"),
        ("–", "-"), ("—", "-"), ("…", "..."), ("“", '"'), ("”", '"'),
        ("‘", "'"), ("’", "'"),
    ):
        texto = texto.replace(simbolo, equivalente)
    return texto


def celda_tex(texto: Any) -> str:
    crudo = unicode_a_texto(_plano(texto))
    crudo = crudo.replace("✓", "(correcta)").replace("✗", "(descartada)")
    return D._tex(crudo)


def referencia_md(referencia: dict) -> str:
    razones = " · ".join(
        f"{r['letra']} {'✓' if r['correcta'] else '✗'} {r['texto']}"
        for r in referencia["razones"]
    )
    return f"Respuesta: {referencia['respuesta']} — {razones}"


def referencia_tex(referencia: dict) -> str:
    razones = r"\newline".join(
        f"\\textbf{{{r['letra']}}} "
        + (
            r"\textcolor{verdeSignal}{\faIcon{check}} "
            if r["correcta"]
            else r"\textcolor{rojoAlerta}{\faIcon{times}} "
        )
        + celda_tex(r["texto"])
        for r in referencia["razones"]
    )
    return r"\textbf{Respuesta:} " + celda_tex(referencia["respuesta"]) + r"\newline" + razones


def armar_filas(cuestionarios: list[dict]) -> list[dict]:
    """Una fila por (cuestionario, estudiante, pregunta exigida). Sin juicios."""
    filas: list[dict] = []
    for cuestionario in sorted(cuestionarios, key=lambda c: c["id"]):
        items = sorted(cuestionario["items"])
        referencias = cuestionario["referencias"]
        for numero in items:
            if numero not in referencias:
                raise ComparacionError(
                    f"{cuestionario['id']}: la pregunta {numero} no tiene explicación "
                    "de referencia; no se puede comparar a ciegas"
                )
        for registro in D.ordenar(cuestionario["registros"]):
            justificaciones = registro.get("justificaciones") or {}
            respuestas = cuestionario["respuestas_por_archivo"].get(
                registro["archivo"], {}
            )
            avisos = registro.get("avisos") or []
            for numero in items:
                texto = justificaciones.get(str(numero), "")
                estado = "ok" if texto else "sin texto"
                if any(
                    f"pregunta {numero}" in str(a) and "idéntica" in str(a)
                    for a in avisos
                ):
                    estado = "copiada"
                filas.append(
                    {
                        "cuestionario": cuestionario["id"],
                        "titulo": cuestionario["titulo"],
                        "grupo": registro["grupo"],
                        "cedula": registro["cedula"],
                        "nombre": registro["nombre"],
                        "pregunta": numero,
                        "respuesta": respuestas.get(str(numero), ""),
                        "justificacion": texto,
                        "referencia": referencias[numero],
                        "estado": estado,
                    }
                )
    return filas


def markdown_mal_dirigidas(mal: list[dict]) -> list[str]:
    """Aviso explícito de entregas excluidas por decisión docente."""
    if not mal:
        return []
    lineas = [
        "## Entregas mal dirigidas (excluidas de la comparación)",
        "",
        "> Decisión docente: no se compararon contra la clave del Worker que "
        "las recibió. Se listan para su reenvío o tratamiento manual.",
        "",
        "| Cuestionario usado | Cédula | Grupo real | Rol real | Motivo |",
        "|---|---|---|---|---|",
    ]
    for m in sorted(mal, key=lambda x: (x["cuestionario"], str(x["cedula"]))):
        lineas.append(
            "| "
            + " | ".join(
                [
                    celda_md(m["cuestionario"]),
                    celda_md(m["cedula"]),
                    str(m.get("grupo_real") or "—"),
                    celda_md(m.get("rol_real")) or "—",
                    celda_md(m["motivo"]),
                ]
            )
            + " |"
        )
    lineas.append("")
    return lineas


def markdown_tabla(
    filas: list[dict], cuestionarios: list[dict], mal_dirigidas: list[dict] | None = None
) -> str:
    mal = mal_dirigidas or []
    lineas = [
        "# Comparativa de justificaciones — uso docente, privado",
        "",
        "> No califica ni decide: muestra el texto del estudiante frente a la "
        "explicación de referencia. El veredicto lo escribe el profesor.",
        f"> filas: {len(filas)}",
        f"> mal dirigidas: {len(mal)}",
        "",
    ]
    for cuestionario in sorted(cuestionarios, key=lambda c: c["id"]):
        propias = [f for f in filas if f["cuestionario"] == cuestionario["id"]]
        lineas += [
            f"## {celda_md(cuestionario['titulo'])} — `{cuestionario['id']}`",
            "",
        ]
        if not propias:
            lineas += ["Sin entregas archivadas.", ""]
            continue
        lineas += [
            "| Estudiante | Cédula | P | Respuesta | Justificación del estudiante | Referencia (clave y porqué) | Estado | Veredicto docente |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for f in propias:
            lineas.append(
                "| "
                + " | ".join(
                    [
                        celda_md(f["nombre"]),
                        celda_md(f["cedula"]),
                        str(f["pregunta"]),
                        celda_md(f["respuesta"]) or "—",
                        celda_md(f["justificacion"]) or "—",
                        celda_md(referencia_md(f["referencia"])),
                        f["estado"],
                        "",
                    ]
                )
                + " |"
            )
        lineas.append("")
    lineas += markdown_mal_dirigidas(mal)
    return "\n".join(lineas).rstrip() + "\n"


def latex_mal_dirigidas(mal: list[dict]) -> str:
    if not mal:
        return ""
    filas_tex: list[str] = []
    for m in sorted(mal, key=lambda x: (x["cuestionario"], str(x["cedula"]))):
        filas_tex.append(
            " & ".join(
                [
                    celda_tex(m["cuestionario"]),
                    celda_tex(m["cedula"]),
                    str(m.get("grupo_real") or "--"),
                    celda_tex(m.get("rol_real")) or "--",
                    celda_tex(m["motivo"]),
                ]
            )
            + r" \\"
        )
    return (
        r"\section*{Entregas mal dirigidas (excluidas de la comparación)}"
        "\n"
        r"\begin{longtable}{@{}p{3.4cm} p{2.3cm} c p{2.0cm} p{6.0cm}@{}}"
        "\n\\toprule\n"
        r"\textbf{Cuestionario usado} & \textbf{Cédula} & \textbf{Grupo} "
        r"& \textbf{Rol real} & \textbf{Motivo} \\"
        "\n\\midrule\n\\endhead\n"
        + "\n".join(filas_tex)
        + "\n\\bottomrule\n\\end{longtable}\n"
    )


def latex_tabla(
    filas: list[dict], cuestionarios: list[dict], mal_dirigidas: list[dict] | None = None
) -> str:
    from execution.estilo_infografia import PREAMBULO_INFOGRAFIA

    secciones: list[str] = []
    for cuestionario in sorted(cuestionarios, key=lambda c: c["id"]):
        propias = [f for f in filas if f["cuestionario"] == cuestionario["id"]]
        filas_tex: list[str] = []
        for f in propias:
            celdas = [
                celda_tex(f["nombre"]),
                celda_tex(f["cedula"]),
                str(f["pregunta"]),
                celda_tex(f["respuesta"]) or "--",
                celda_tex(f["justificacion"]) or "--",
                referencia_tex(f["referencia"]),
                f["estado"],
                r"\underline{\hspace{0.9cm}}",
            ]
            filas_tex.append(" & ".join(celdas) + r" \\")
        tabla = "\n".join(filas_tex) if filas_tex else (
            r"\multicolumn{8}{c}{\textit{Sin entregas archivadas}} \\"
        )
        secciones.append(
            r"\section*{" + celda_tex(cuestionario["titulo"]) + "}"
            "\n"
            r"{\footnotesize \texttt{" + celda_tex(cuestionario["id"]) + r"}}"
            "\n"
            r"\begin{longtable}{@{}p{2.2cm} c c c p{4.6cm} p{4.7cm} c c@{}}"
            "\n\\toprule\n"
            r"\textbf{Estudiante} & \textbf{Cédula} & \textbf{P} & \textbf{R} "
            r"& \textbf{Justificación del estudiante} & \textbf{Referencia (clave y porqué)} "
            r"& \textbf{Edo} & \textbf{V} \\"
            "\n\\midrule\n\\endhead\n"
            + tabla
            + "\n\\bottomrule\n\\end{longtable}\n"
        )

    total = len(filas)
    return (
        PREAMBULO_INFOGRAFIA
        + r"""
\begin{document}
\bandaTitulo{COMPARATIVA DE JUSTIFICACIONES}{Uso docente privado · la tabla no califica}
\begin{tcolorbox}[cajaContenido, title={Cómo usar esta tabla}]
\textbf{E}: estudiante · \textbf{P}: pregunta · \textbf{R}: respuesta elegida ·
\textbf{Justificación}: texto enviado por el estudiante · \textbf{Referencia}:
respuesta correcta y explicación del original privado · \textbf{Edo}: estado formal
(ok / sin texto / copiada) · \textbf{V}: veredicto, en blanco para que lo escriba
el profesor. La fila \textit{copiada} se marca por similitud con otro estudiante;
no implica que la explicación sea correcta ni incorrecta.
\end{tcolorbox}

Filas: """
        + str(total)
        + r""" (estudiantes $\times$ preguntas exigidas). Mal dirigidas (excluidas
por decisión docente): """
        + str(len(mal_dirigidas or []))
        + r""". Fuente: entregas archivadas y originales con explicación, ambos
privados. Sin nota: la nota definitiva la fija el profesor tras leer cada par.

\small\setlength{\tabcolsep}{3pt}
"""
        + "\n".join(secciones)
        + latex_mal_dirigidas(mal_dirigidas or [])
        + r"""
\end{document}
"""
    )


# --------------------------------------------------------------------------- #
# Entrada y salida
# --------------------------------------------------------------------------- #
def cargar_cuestionario(fuente: Path) -> dict:
    try:
        datos = M.cargar_clave(
            fuente, fuente.with_name(f"{fuente.stem}_respuestas.md")
        )
    except (OSError, ValueError) as exc:
        raise ComparacionError(f"fuente inválida {fuente}: {exc}", EXIT_DATOS) from exc
    original = ruta_referencia(fuente)
    try:
        referencias = extraer_referencias(original.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ComparacionError(
            f"no se pudo leer la referencia con explicaciones {original}: {exc}", EXIT_IO
        ) from exc
    items = sorted(datos["justificacion_items"])
    if not items:
        raise ComparacionError(
            f"{fuente.name}: la fuente no declara `justificacion_items`"
        )
    if sorted(referencias) != items:
        raise ComparacionError(
            f"{fuente.name}: los ítems exigidos {items} no coinciden con las "
            f"explicaciones {sorted(referencias)}"
        )
    return {
        "id": M._slug(fuente.stem),
        "titulo": str(datos["meta"].get("titulo") or fuente.stem),
        "clave": datos["clave"],
        "total": datos["n_preguntas"],
        "grupos": datos["grupos"] or 1,
        "min_justificacion": int(datos["meta"].get("min_justificacion") or 40),
        "items": items,
        "referencias": referencias,
        "referencia": original.name,
        "registros": [],
        "respuestas_por_archivo": {},
    }


def _rutas_locales(base: Path, cuestionario: str) -> list[tuple[str, Path]]:
    encontradas: list[tuple[str, Path]] = []
    for archivo in base.rglob("*.json"):
        relativa = archivo.relative_to(base).as_posix()
        normalizada = relativa if relativa.startswith("resultados/") else f"resultados/{relativa}"
        coincidencia = D.RUTA_ARCHIVO.match(normalizada)
        if coincidencia and coincidencia.group("cid") == cuestionario:
            encontradas.append((normalizada, archivo))
    return sorted(encontradas)


def cargar_entregas(
    cuestionario: dict, *, repo: str, rama: str, token: str | None, local: Path | None,
    mal_dirigidas: list[dict] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """Descarga (o lee en local) y valida las entregas de un cuestionario.

    Las entregas marcadas como mal dirigidas se excluyen ANTES de descargarlas:
    no se validan contra la clave del Worker que las recibió y se devuelven en
    una lista aparte, con su motivo. No cuentan como `descartados` (eso es un
    fallo de forma) ni como `ok` (no se compararon contra la clave correcta).
    """
    descartados: list[str] = []
    reglas = {
        clave_registro(r["cuestionario"], r["cedula"]): r
        for r in (mal_dirigidas or [])
        if r["cuestionario"] == cuestionario["id"]
    }
    fuera: list[dict] = []
    if local is not None:
        pares = _rutas_locales(local, cuestionario["id"])
    else:
        try:
            rutas = D.listar_rutas(repo, rama, token or "", cuestionario["id"])
        except urllib.error.HTTPError as exc:
            raise ComparacionError(
                f"{repo}@{rama}: HTTP {exc.code} ({exc.reason})", EXIT_RED
            ) from exc
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
            raise ComparacionError(f"no se pudo listar {repo}: {exc}", EXIT_RED) from exc
        pares = [(ruta, None) for ruta in rutas]

    for ruta, archivo_local in pares:
        coincide = D.RUTA_ARCHIVO.match(ruta)
        cedula = coincide.group("cedula") if coincide else ""
        regla = reglas.get(clave_registro(cuestionario["id"], cedula))
        if regla is not None:
            fuera.append(
                {
                    "cuestionario": cuestionario["id"],
                    "cedula": cedula,
                    "archivo": ruta,
                    "grupo_real": regla.get("grupo_real"),
                    "rol_real": regla.get("rol_real"),
                    "motivo": regla["motivo"],
                }
            )
            continue
        try:
            if archivo_local is not None:
                datos = json.loads(archivo_local.read_text(encoding="utf-8"))
            else:
                datos = D.descargar(repo, ruta, rama, token or "")
        except (OSError, ValueError, json.JSONDecodeError, urllib.error.HTTPError) as exc:
            descartados.append(f"{ruta}: {exc}")
            continue
        problemas, registro = D.validar_registro(
            datos,
            cuestionario=cuestionario["id"],
            total=cuestionario["total"],
            grupos=cuestionario["grupos"],
            clave=cuestionario["clave"],
            archivo=ruta,
            justificacion_items=cuestionario["items"],
            min_justificacion=cuestionario["min_justificacion"],
        )
        if registro is None:
            descartados.append(f"{ruta}: {'; '.join(problemas)}")
            continue
        cuestionario["registros"].append(registro)
        cuestionario["respuestas_por_archivo"][ruta] = (
            datos.get("respuestas") if isinstance(datos, dict) else {}
        )
    D.marcar_copias(
        cuestionario["registros"], cuestionario["items"]
    )
    return cuestionario["registros"], descartados, fuera


def validar_salidas(rutas: list[Path]) -> None:
    for ruta in rutas:
        if not D._git_ignorado(ruta):
            raise ComparacionError(
                f"{ruta} no está ignorada por git; la tabla lleva nombres, "
                "cédulas y la clave: elegir una ruta bajo evaluaciones/web/ o .tmp/",
                EXIT_DATOS,
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fuente", action="append", default=[], help="Markdown del cuestionario (repetible)."
    )
    parser.add_argument(
        "--semana", default=SEMANA_POR_DEFECTO,
        help="Carpeta SEMANA_NN bajo evaluaciones/web/ (default: SEMANA_02).",
    )
    parser.add_argument("--repo", default=None, help="owner/repo privado de resultados.")
    parser.add_argument("--rama", default="main", help="Rama del repo de resultados.")
    parser.add_argument(
        "--local", default=None, help="Lee JSON desde esta carpeta en vez de la API."
    )
    parser.add_argument("--token-env", default=None, help="Variable del token de lectura.")
    parser.add_argument(
        "--mal-dirigidas", default=None,
        help="JSON con entregas a excluir; por defecto <SEMANA>/revision/mal_dirigidas.json.",
    )
    parser.add_argument("--salida", default=None, help="Ruta del Markdown resultante.")
    parser.add_argument("--pdf", default=None, help="Ruta del PDF resultante.")
    parser.add_argument("--sin-pdf", action="store_true", help="Sólo Markdown.")
    parser.add_argument("--check", action="store_true", help="Valida fuentes sin leer entregas.")
    parser.add_argument("--json", action="store_true", help="Salida JSON por stdout.")
    args = parser.parse_args()

    def terminar(resultado: dict, code: int) -> int:
        if args.json:
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            print(f"[{resultado['status']}] {resultado.get('message', '')}".strip())
            for clave in ("filas", "entregas", "md", "pdf"):
                if resultado.get(clave) is not None:
                    print(f"  {clave}: {resultado[clave]}")
            for aviso in resultado.get("descartados", []):
                print(f"  ! {aviso}")
            mal = resultado.get("mal_dirigidas") or []
            if mal:
                print(f"  ! {len(mal)} entregas mal dirigidas (excluidas; ver tabla)")
        return code

    if args.fuente:
        fuentes = [Path(f).resolve() for f in args.fuente]
    else:
        try:
            patron = patron_fuentes(args.semana)
        except ComparacionError as exc:
            return terminar(
                {"status": "error", "code": exc.code, "message": str(exc)}, exc.code
            )
        carpeta = RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web" / args.semana / "fuentes"
        fuentes = sorted(p for p in carpeta.glob(patron) if p.is_file())
    if not fuentes:
        return terminar(
            {"status": "error", "code": EXIT_DATOS, "message": "no hay fuentes"},
            EXIT_DATOS,
        )

    try:
        cuestionarios = [cargar_cuestionario(f) for f in fuentes]
    except ComparacionError as exc:
        return terminar(
            {"status": "error", "code": exc.code, "message": str(exc)}, exc.code
        )
    if args.check:
        return terminar(
            {
                "status": "ok",
                "code": EXIT_OK,
                "check": True,
                "fuentes": len(fuentes),
                "cuestionarios": [
                    {
                        "id": c["id"],
                        "items": c["items"],
                        "referencia": c["referencia"],
                    }
                    for c in cuestionarios
                ],
            },
            EXIT_OK,
        )

    base_salida = fuentes[0].parent.parent / "revision" / "comparativa_justificaciones"
    ruta_md = Path(args.salida).resolve() if args.salida else base_salida.with_suffix(".md")
    ruta_pdf = Path(args.pdf).resolve() if args.pdf else base_salida.with_suffix(".pdf")
    try:
        validar_salidas([ruta_md] + ([] if args.sin_pdf else [ruta_pdf]))
    except ComparacionError as exc:
        return terminar(
            {"status": "error", "code": exc.code, "message": str(exc)}, exc.code
        )

    local = Path(args.local).resolve() if args.local else None
    if local is not None and not local.is_dir():
        return terminar(
            {"status": "error", "code": EXIT_DATOS, "message": f"no existe {local}"},
            EXIT_DATOS,
        )
    repo = args.repo or D._repo_por_defecto()
    token = None
    if local is None:
        if not repo:
            return terminar(
                {
                    "status": "error",
                    "code": EXIT_DATOS,
                    "message": "sin repo de resultados: pasar --repo o --local",
                },
                EXIT_DATOS,
            )
        variable = D._variable_token(repo, args.token_env)
        token = D._token(variable) or D._token("GITHUB_TOKEN")
        if not token:
            return terminar(
                {
                    "status": "error",
                    "code": EXIT_RED,
                    "message": f"sin token de lectura: añadir {variable} a .env",
                },
                EXIT_RED,
            )

    try:
        reglas_mal = leer_mal_dirigidas(
            ruta_mal_dirigidas(
                fuentes,
                Path(args.mal_dirigidas).resolve() if args.mal_dirigidas else None,
            )
        )
    except ComparacionError as exc:
        return terminar({"status": "error", "code": exc.code, "message": str(exc)}, exc.code)

    descartados: list[str] = []
    mal_encontradas: list[dict] = []
    entregas = 0
    for cuestionario in cuestionarios:
        try:
            registros, fallos, fuera = cargar_entregas(
                cuestionario, repo=repo or "", rama=args.rama, token=token, local=local,
                mal_dirigidas=reglas_mal,
            )
        except ComparacionError as exc:
            return terminar(
                {"status": "error", "code": exc.code, "message": str(exc)}, exc.code
            )
        entregas += len(registros)
        descartados += fallos
        mal_encontradas += fuera

    filas = armar_filas(cuestionarios)
    markdown = markdown_tabla(filas, cuestionarios, mal_encontradas)
    try:
        D._escribir(ruta_md, markdown)
    except OSError as exc:
        return terminar(
            {"status": "error", "code": EXIT_IO, "message": f"no se pudo escribir: {exc}"},
            EXIT_IO,
        )
    ruta_pdf_escrita = None
    if not args.sin_pdf:
        trabajo = "comparativa_justificaciones"
        with contextlib.redirect_stdout(sys.stderr):
            ok, error = D._compilar_pdf(
                latex_tabla(filas, cuestionarios, mal_encontradas), ruta_pdf, trabajo
            )
        if not ok:
            return terminar(
                {
                    "status": "error",
                    "code": EXIT_IO,
                    "message": f"falló el PDF: {error}",
                    "md": str(ruta_md),
                    "filas": len(filas),
                },
                EXIT_IO,
            )
        ruta_pdf_escrita = str(ruta_pdf)

    codigo = EXIT_INVALIDOS if descartados else EXIT_OK
    resultado = {
        "status": "ok" if codigo == EXIT_OK else "con_descartados",
        "code": codigo,
        "filas": len(filas),
        "entregas": entregas,
        "cuestionarios": [c["id"] for c in cuestionarios],
        "descartados": descartados,
        "mal_dirigidas": mal_encontradas,
        "md": str(ruta_md),
        "pdf": ruta_pdf_escrita,
    }
    if not filas:
        resultado["avisos"] = ["no hay entregas archivadas: la tabla está vacía"]
    return terminar(resultado, codigo)


if __name__ == "__main__":
    raise SystemExit(main())
