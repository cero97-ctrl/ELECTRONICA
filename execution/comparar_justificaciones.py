#!/usr/bin/env python3
"""Capa 3: compara las justificaciones de varios cuestionarios entre sí.

El acta individual ya compara las justificaciones **dentro** de su propia acta
(`descargar_resultados.marcar_copias`). Esta herramienta cubre el hueco que aquel
no puede ver: dos alumnos de **roles distintos** que escriben lo mismo.

Por qué el hueco importa: los roles de un cuestionario por equipos son exámenes
distintos. Medido sobre S03, los 40 enunciados (4 roles x 10) son disjuntos —
ningún par alcanza 0,60 de similitud—, así que una prosa idéntica entre roles
**no puede** venir de responder la misma pregunta. Eso hace la señal más fuerte
que la intramural, donde dos alumnos que contestan lo mismo convergen por razón
legítima.

Dos límites que el informe declara en voz alta y que esta herramienta no puede
resolver sola:

1. Copiar una definición del repositorio del curso es legítimo (el enunciado
   invita a apoyarse en él), y dos alumnos de roles distintos pueden citar la
   misma frase sin haberse copiado. Por eso esto es un **indicio**, no un
   veredicto: la herramienta no marca nada ni toca ninguna nota.
2. La comparación es de texto contra texto, **no** por número de pregunta. Entre
   roles, la pregunta 3 de un examen no es la pregunta 3 de otro.

No decide, no califica y no escribe en las actas: emite JSON, CSV y un PDF para
que el docente lea y decida.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import io
import json
import sys
import urllib.error
from datetime import date
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "execution"))

import descargar_resultados as dr  # noqa: E402  (contrato del JSON archivado)
import md_a_html  # noqa: E402  (lectura única de la fuente y su clave)

UMBRAL_POR_DEFECTO = 0.85
MIN_CARACTERES_POR_DEFECTO = 40
MAX_PARES_PDF_POR_DEFECTO = 40

EXIT_OK = 0
EXIT_IO = 1
EXIT_DATOS = 3
EXIT_RED = 4
EXIT_PARES = 5

# Caracteres que pdflatex compone con inputenc utf8 sin ayuda.
_ASCII_SEGURO = "áéíóúüñÁÉÍÓÚÜÑ¿¡ºªçÇ"

# Símbolos que un alumno puede escribir y pdflatex no compone: se traducen a su
# macro. Lo que no esté aquí se sustituye por `?` y se cuenta, para que el
# informe nunca falle por un carácter y tampoco lo pierda en silencio.
_MAPA_UNICODE = {
    "Ω": r"$\Omega$",
    "ω": r"$\omega$",
    "μ": r"$\mu$",
    "π": r"$\pi$",
    "λ": r"$\lambda$",
    "α": r"$\alpha$",
    "β": r"$\beta$",
    "γ": r"$\gamma$",
    "δ": r"$\delta$",
    "θ": r"$\theta$",
    "→": r"$\rightarrow$",
    "←": r"$\leftarrow$",
    "↔": r"$\leftrightarrow$",
    "≥": r"$\geq$",
    "≤": r"$\leq$",
    "≠": r"$\neq$",
    "≈": r"$\approx$",
    "±": r"$\pm$",
    "×": r"$\times$",
    "÷": r"$\div$",
    "·": r"$\cdot$",
    "–": "--",
    "—": "---",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "•": r"\textbullet{}",
    "…": r"\ldots{}",
    "°": r"\textdegree{}",
    "\u00a0": " ",
}


# --------------------------------------------------------------------------- #
# Texto
# --------------------------------------------------------------------------- #
def normalizar_texto(valor: Any) -> str:
    """Colapsa el espaciado, igual que el acta antes de comparar.

    Se reutiliza la misma regla que `marcar_copias` para que un par que aquel
    detector marcaría salga aquí con el mismo ratio: dos definiciones de
    «parecido» divergirían en silencio.
    """
    return " ".join(str(valor or "").split())


def _tex_seguro(texto: Any) -> tuple[str, int]:
    """Escapa para LaTeX y traduce los caracteres que pdflatex no compone.

    Devuelve `(latex, perdidos)`. `perdidos` cuenta los caracteres que hubo que
    sustituir por `?`: se reporta en el JSON para que no se pierda en silencio.
    """
    escapado = dr._tex(texto)
    salida: list[str] = []
    perdidos = 0
    for ch in escapado:
        if ord(ch) < 128 or ch in _ASCII_SEGURO:
            salida.append(ch)
        elif ch in _MAPA_UNICODE:
            salida.append(_MAPA_UNICODE[ch])
        else:
            perdidos += 1
            salida.append("?")
    return "".join(salida), perdidos


# --------------------------------------------------------------------------- #
# Comparación (funciones puras)
# --------------------------------------------------------------------------- #
def unidades_de(
    entregas: list[dict], min_caracteres: int = MIN_CARACTERES_POR_DEFECTO
) -> list[dict]:
    """Aplana las entregas en unidades comparables: una por justificación.

    Excluye los ítems declarados en `justificacion_evidencia` de cada rol: su
    justificación es un artefacto literal (el árbol del repositorio, una línea
    de `grep`) que compañeros entregan igual sin haber copiado. Los textos por
    debajo de `min_caracteres` tampoco entran: comparar dos frases cortas da
    ratios altos por azar.
    """
    unidades: list[dict] = []
    for entrega in entregas:
        exentos = {int(n) for n in (entrega.get("exentos") or ())}
        justificaciones = entrega.get("justificaciones") or {}
        for clave, texto in justificaciones.items():
            item = int(clave)
            if item in exentos:
                continue
            limpio = normalizar_texto(texto)
            if len(limpio) < min_caracteres:
                continue
            unidades.append(
                {
                    "clave": (entrega["cuestionario"], entrega["cedula"]),
                    "rol": entrega.get("rol") or entrega["cuestionario"],
                    "cuestionario": entrega["cuestionario"],
                    "grupo": entrega.get("grupo"),
                    "cedula": entrega["cedula"],
                    "nombre": entrega.get("nombre") or "",
                    "pegas": entrega.get("pegas"),
                    "duracion_s": entrega.get("duracion_s"),
                    "item": item,
                    "texto": limpio,
                    "enunciado": (entrega.get("enunciados") or {}).get(item, ""),
                }
            )
    return unidades


def comparar(
    entregas: list[dict],
    *,
    umbral: float = UMBRAL_POR_DEFECTO,
    min_caracteres: int = MIN_CARACTERES_POR_DEFECTO,
    solo_entre_grupos: bool = False,
    mostrar_cercanos: int = 5,
) -> dict:
    """Compara todas las justificaciones contra todas y devuelve los pares.

    Además de los pares que superan el umbral, devuelve los `mostrar_cercanos`
    más parecidos por debajo de él. No es adorno: un informe que solo dice «0
    pares» no distingue «nadie copió» de «el umbral está mal calibrado o la
    comparación no corrió». Ver el máximo real (p. ej. 0,50 sobre 0,85) es la
    prueba de que el instrumento midió.
    """
    unidades = unidades_de(entregas, min_caracteres)
    pares: list[dict] = []
    cercanos: list[dict] = []
    comparaciones = 0

    def orden(unidad: dict) -> tuple:
        """Orden canónico de una unidad: hace el informe reproducible.

        Sin esto, el par (A, B) y el par (B, A) saldrían etiquetados según el
        orden de los `--fuente`, y dos corridas con las fuentes en otro orden
        producirían JSON distinto para los mismos hechos.
        """
        return (unidad["cuestionario"], unidad["cedula"], unidad["item"])

    def entrada(a: dict, b: dict, ratio: float) -> dict:
        if orden(a) > orden(b):
            a, b = b, a
        return {
            "ratio": round(ratio, 4),
            "ambito": (
                "mismo_grupo"
                if a["cuestionario"] == b["cuestionario"]
                else "entre_grupos"
            ),
            "a": {k: v for k, v in a.items() if k != "clave"},
            "b": {k: v for k, v in b.items() if k != "clave"},
        }

    for i in range(len(unidades)):
        for j in range(i + 1, len(unidades)):
            a, b = unidades[i], unidades[j]
            if a["clave"] == b["clave"]:
                continue
            if solo_entre_grupos and a["cuestionario"] == b["cuestionario"]:
                continue
            comparaciones += 1
            ratio = difflib.SequenceMatcher(None, a["texto"], b["texto"]).ratio()
            if ratio >= umbral:
                pares.append(entrada(a, b, ratio))
                continue
            if mostrar_cercanos > 0 and (
                len(cercanos) < mostrar_cercanos or ratio > cercanos[-1]["ratio"]
            ):
                cercanos.append(entrada(a, b, ratio))
                cercanos.sort(key=lambda p: (-p["ratio"], p["a"]["cedula"], p["a"]["item"]))
                del cercanos[mostrar_cercanos:]

    pares.sort(
        key=lambda p: (
            -p["ratio"],
            p["a"]["cedula"],
            p["a"]["item"],
            p["b"]["cedula"],
            p["b"]["item"],
        )
    )

    return {
        "umbral": umbral,
        "min_caracteres": min_caracteres,
        "solo_entre_grupos": solo_entre_grupos,
        "unidades": len(unidades),
        "comparaciones": comparaciones,
        "pares": pares,
        "cercanos": cercanos,
        "por_estudiante": agrupar_por_estudiante(pares),
    }


def agrupar_por_estudiante(pares: list[dict]) -> list[dict]:
    """Resume los pares por pareja de alumnos (sin repetir al mismo par)."""
    agrupados: dict[tuple, dict] = {}
    for par in pares:
        a, b = par["a"], par["b"]
        clave_a = (a["cuestionario"], a["cedula"])
        clave_b = (b["cuestionario"], b["cedula"])
        ordenada = tuple(sorted([clave_a, clave_b]))
        entrada = agrupados.setdefault(
            ordenada,
            {
                "claves": ordenada,
                "ambito": par["ambito"],
                "ratio_maximo": par["ratio"],
                "items": [],
                "estudiantes": {},
            },
        )
        entrada["ratio_maximo"] = max(entrada["ratio_maximo"], par["ratio"])
        entrada["items"].append(
            {
                "item_a": a["item"],
                "item_b": b["item"],
                "ratio": par["ratio"],
                "cedula_a": a["cedula"],
                "cedula_b": b["cedula"],
            }
        )
        for unidad in (a, b):
            entrada["estudiantes"][unidad["cedula"]] = {
                "cedula": unidad["cedula"],
                "nombre": unidad["nombre"],
                "rol": unidad["rol"],
                "grupo": unidad["grupo"],
                "pegas": unidad["pegas"],
                "duracion_s": unidad["duracion_s"],
            }
    resumen = list(agrupados.values())
    for entrada in resumen:
        entrada["items"].sort(key=lambda i: (-i["ratio"], i["item_a"], i["item_b"]))
        entrada["estudiantes"] = sorted(
            entrada["estudiantes"].values(), key=lambda e: (e["rol"], e["cedula"])
        )
    resumen.sort(key=lambda e: (-e["ratio_maximo"], e["claves"]))
    return resumen


def csv_texto(pares: list[dict]) -> str:
    """CSV de los pares con el texto completo de ambas justificaciones."""
    buffer = io.StringIO()
    escritor = csv.writer(buffer, lineterminator="\n")
    escritor.writerow(
        [
            "ambito", "ratio",
            "rol_a", "grupo_a", "cedula_a", "nombre_a", "item_a", "texto_a",
            "rol_b", "grupo_b", "cedula_b", "nombre_b", "item_b", "texto_b",
        ]
    )
    for par in pares:
        a, b = par["a"], par["b"]
        escritor.writerow(
            [
                par["ambito"], f"{par['ratio']:.4f}",
                a["rol"], a["grupo"], a["cedula"], a["nombre"], a["item"], a["texto"],
                b["rol"], b["grupo"], b["cedula"], b["nombre"], b["item"], b["texto"],
            ]
        )
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# Informe LaTeX
# --------------------------------------------------------------------------- #
def _duracion(segundos: Any) -> str:
    try:
        total = int(segundos)
    except (TypeError, ValueError):
        return "--"
    if total <= 0:
        return "--"
    return f"{total // 60}:{total % 60:02d}"


def _tabla_cercanos(cercanos: list[dict], esc, umbral: float) -> str:
    """Tabla de calibración: lo más parecido que NO llegó al umbral."""
    if not cercanos:
        return r"\textit{Sin comparaciones.}"
    filas = []
    for par in cercanos:
        a, b = par["a"], par["b"]
        filas.append(
            " & ".join(
                [
                    f"{par['ratio'] * 100:.1f} \\%".replace(".", ","),
                    "entre grupos" if par["ambito"] == "entre_grupos" else "mismo grupo",
                    esc(a["rol"]) + " " + r"\texttt{" + esc(a["cedula"]) + "}"
                    + f" p{a['item']}",
                    esc(b["rol"]) + " " + r"\texttt{" + esc(b["cedula"]) + "}"
                    + f" p{b['item']}",
                    esc(a["texto"][:110]),
                ]
            )
            + r" \\"
        )
    return (
        r"\begin{center}\small"
        "\n"
        r"\begin{tabularx}{\linewidth}{r l l l X}"
        "\n"
        r"\toprule"
        "\n"
        r"Similitud & Ámbito & A & B & Extracto del texto de A \\"
        "\n"
        r"\midrule"
        "\n"
        + "\n".join(filas)
        + "\n"
        r"\bottomrule"
        "\n"
        r"\end{tabularx}"
        "\n"
        r"\end{center}"
        "\n"
        + r"\noindent\footnotesize Ninguno alcanza el umbral de "
        + f"{umbral:.2f}".replace(".", ",")
        + r". Sirven para ver cuánto margen hay: si el máximo está muy por debajo "
        "del umbral, no hay prosa compartida; si está pegado al umbral, conviene "
        "leerlo igual."
    )


def latex_informe(
    roles: list[dict],
    entregas: list[dict],
    resultado: dict,
    *,
    titulo: str,
    curso: str,
    fecha: str,
    max_pares: int = MAX_PARES_PDF_POR_DEFECTO,
) -> tuple[str, int]:
    """Documento para que el docente lea los pares y decida.

    Devuelve `(latex, caracteres_perdidos)`. El informe imprime **todas** las
    entregas comparadas y hasta `max_pares` bloques con el texto de cada lado;
    si hay más, lo dice y remite al CSV, que sí los lleva todos.
    """
    from execution.estilo_infografia import PREAMBULO_INFOGRAFIA

    perdidos = 0

    def esc(texto: Any) -> str:
        nonlocal perdidos
        latex, n = _tex_seguro(texto)
        perdidos += n
        return latex

    filas = []
    for entrega in sorted(
        entregas, key=lambda e: (e.get("rol") or "", e.get("grupo") or 0, e["cedula"])
    ):
        justificaciones = entrega.get("justificaciones") or {}
        filas.append(
            " & ".join(
                [
                    esc(entrega.get("rol") or entrega["cuestionario"]),
                    str(entrega.get("grupo") or "--"),
                    r"\texttt{" + esc(entrega["cedula"]) + "}",
                    esc(entrega.get("nombre") or "(sin nombre)"),
                    str(len(justificaciones)),
                    str(entrega.get("pegas") if entrega.get("pegas") is not None else "--"),
                    _duracion(entrega.get("duracion_s")),
                ]
            )
            + r" \\"
        )

    pares = resultado.get("pares") or []
    bloques: list[str] = []
    for par in pares[:max_pares]:
        a, b = par["a"], par["b"]
        ambito = (
            "mismo grupo"
            if par["ambito"] == "mismo_grupo"
            else r"\textbf{entre grupos distintos}"
        )
        bloques.append(
            r"\begin{tcolorbox}[cajaContenido, title={"
            + f"Similitud {par['ratio'] * 100:.1f} \\% --- {ambito}"
            + "}]\n"
            + r"\textbf{A:} "
            + esc(a["rol"])
            + f" (grupo {a['grupo'] or '--'}) --- "
            + r"\texttt{" + esc(a["cedula"]) + "} "
            + esc(a["nombre"])
            + f" --- pregunta {a['item']}\n\n"
            + r"\textit{"
            + esc((a.get("enunciado") or "(enunciado no disponible)")[:220])
            + r"}\n\n"
            + r"\begin{quote}\small "
            + esc(a["texto"])
            + r"\end{quote}"
            + r"\textbf{B:} "
            + esc(b["rol"])
            + f" (grupo {b['grupo'] or '--'}) --- "
            + r"\texttt{" + esc(b["cedula"]) + "} "
            + esc(b["nombre"])
            + f" --- pregunta {b['item']}\n\n"
            + r"\textit{"
            + esc((b.get("enunciado") or "(enunciado no disponible)")[:220])
            + r"}\n\n"
            + r"\begin{quote}\small "
            + esc(b["texto"])
            + r"\end{quote}"
            + r"\end{tcolorbox}"
        )

    if pares:
        intro = (
            r"\begin{tcolorbox}[cajaContenido, title={Pares por encima del umbral}]"
            f"\nSe encontraron \\textbf{{{len(pares)}}} par(es) de justificaciones con "
            f"similitud mayor o igual a \\textbf{{{resultado['umbral']:.2f}}} "
            f"sobre {resultado['comparaciones']} comparaciones entre "
            f"{resultado['unidades']} justificaciones."
            + (
                f" Se muestran los {max_pares} primeros; el CSV "
                r"\texttt{comparacion\_cruzada.csv} los lleva todos."
                if len(pares) > max_pares
                else ""
            )
            + "\n\\end{tcolorbox}"
        )
        cuerpo = intro + "\n\n" + "\n\n".join(bloques)
    else:
        cuerpo = (
            r"\begin{tcolorbox}[cajaContenido, title={Sin coincidencias}]"
            f"\nNinguna de las {resultado['comparaciones']} comparaciones entre "
            f"{resultado['unidades']} justificaciones alcanzó el umbral de "
            f"{resultado['umbral']:.2f}. No hay prosa compartida que revisar.\n"
            r"\end{tcolorbox}"
        )

    roles_tex = ", ".join(
        esc(r["etiqueta"])
        + rf" ({r['entregas']} "
        + ("entrega" if r["entregas"] == 1 else "entregas")
        + ")"
        for r in roles
    )

    latex = (
        PREAMBULO_INFOGRAFIA
        + r"""
\begin{document}
\bandaTitulo{COMPARACIÓN CRUZADA}{"""
        + esc(titulo)
        + r"""}
\begin{center}
\small """
        + esc(curso)
        + r""" ~$\cdot$~ """
        + esc(fecha)
        + r""" ~$\cdot$~ umbral """
        + f"{resultado['umbral']:.2f}"
        + r"""
\end{center}

\begin{tcolorbox}[cajaContenido, title={Qué mide y qué no mide este informe}]
Compara \textbf{cada justificación contra todas las demás} de los cuestionarios
listados ("""
        + roles_tex
        + r"""), sin alinear por número de pregunta: entre roles, la pregunta 3 de
un examen no es la pregunta 3 de otro. Una similitud alta
\textbf{entre grupos} es la señal más fuerte, porque los enunciados son
distintos y no hay una pregunta común que pueda explicar dos respuestas iguales.
No marca filas, no cambia notas y no sustituye la lectura: copiar una definición
del repositorio del curso es legítimo y puede producir coincidencias sin copia.
El veredicto es del docente.
\end{tcolorbox}

\section*{Entregas comparadas}
\begin{center}\small
% Rol y Nombre van en columnas `p{}` a propósito: con `l` su ancho lo fija la
% celda más larga del grupo ("Legal --- Reporte técnico", "Andirson Moise
% Caballero Barreto") y la tabla se sale del margen (Overfull \hbox de 20,75 pt
% medido en S02, trampa 11 de `.agent/latex.md`). Las columnas de `l`/`r` cortas
% no pueden desbordar. El `@{}` recorta el \tabcolsep de los bordes.
\begin{tabular}{@{}>{\raggedright\arraybackslash}p{3.1cm} l l >{\raggedright\arraybackslash}p{4.3cm} r r r@{}}
\toprule
Rol & Grupo & Cédula & Nombre & Justif. & """
        + dr.ETIQUETA_PEGAS
        + r""" & Duración \\
\midrule
"""
        + ("\n".join(filas) if filas else r"\multicolumn{7}{c}{Sin entregas} \\")
        + r"""
\bottomrule
\end{tabular}
\end{center}

\section*{Pares sospechosos}
"""
        + cuerpo
        + r"""

\section*{Los más parecidos por debajo del umbral}
"""
        + _tabla_cercanos(resultado.get("cercanos") or [], esc, resultado["umbral"])
        + r"""

\section*{Cómo se mide}
Se normaliza el espaciado y se compara con \texttt{difflib.SequenceMatcher}
(ratio de caracteres), la misma regla que usa el acta dentro de cada grupo. Se
descartan las justificaciones por debajo de """
        + str(resultado["min_caracteres"])
        + r""" caracteres y los ítems declarados como evidencia literal en la
fuente (\texttt{justificacion\_evidencia}). \textbf{"""
        + dr.ETIQUETA_PEGAS
        + r"""} es el número de
eventos de pegado que registra el HTML en los campos de justificación: no es
prueba de copia, pero ayuda a priorizar la lectura.

\end{document}
"""
    )
    return latex, perdidos


# --------------------------------------------------------------------------- #
# Entrada de datos
# --------------------------------------------------------------------------- #
def cargar_rol(fuente: Path, respuestas: Path | None = None) -> dict:
    """Lee una fuente y devuelve lo que la comparación necesita de ese rol."""
    ruta_respuestas = respuestas
    if ruta_respuestas is None:
        candidato = fuente.with_name(fuente.stem + "_respuestas.md")
        ruta_respuestas = candidato if candidato.is_file() else None
    datos = md_a_html.cargar_clave(fuente, ruta_respuestas)
    meta = datos["meta"]
    enunciados = {
        int(p["numero"]): normalizar_texto(p.get("enunciado", ""))
        for p in datos["preguntas"]
    }
    return {
        "fuente": str(fuente),
        "cuestionario": md_a_html._slug(fuente.stem),
        "etiqueta": str(meta.get("grupo") or meta.get("titulo") or fuente.stem),
        "curso": str(meta.get("curso") or "CURSO"),
        "titulo": str(meta.get("titulo") or fuente.stem),
        "semana": meta.get("semana"),
        "total": datos["n_preguntas"],
        "grupos": datos["grupos"] or 1,
        "clave": datos["clave"],
        "items": datos["justificacion_items"],
        "evidencia": datos["justificacion_evidencia"],
        "min_justificacion": int(meta.get("min_justificacion") or 40),
        "preguntas": datos["preguntas"],
        "enunciados": enunciados,
        "entregas": 0,
    }


def _salida_por_defecto(roles: list[dict]) -> Path:
    """Carpeta convencional de la semana, o `.tmp/` si la fuente no la declara."""
    primero = roles[0]
    semana = primero.get("semana")
    if semana is not None:
        try:
            return (
                RAIZ
                / "cursos"
                / primero["curso"]
                / "evaluaciones"
                / "resultados"
                / f"SEMANA_{int(semana):02d}"
            )
        except (TypeError, ValueError):
            pass
    return RAIZ / ".tmp" / "comparacion_cruzada"


def _recolectar(
    roles: list[dict], repo: str, rama: str, token: str
) -> tuple[list[dict], list[dict]]:
    """Descarga y valida las entregas de cada rol."""
    entregas: list[dict] = []
    invalidos: list[dict] = []
    for rol in roles:
        rutas = dr.listar_rutas(repo, rama, token, rol["cuestionario"])
        rol["rutas"] = len(rutas)
        for ruta in rutas:
            try:
                contenido = dr.descargar(repo, ruta, rama, token)
            except (
                urllib.error.HTTPError,
                urllib.error.URLError,
                OSError,
                ValueError,
                json.JSONDecodeError,
            ) as exc:
                invalidos.append({"archivo": ruta, "avisos": [f"no se pudo descargar: {exc}"]})
                continue
            problemas, registro = dr.validar_registro(
                contenido,
                cuestionario=rol["cuestionario"],
                total=rol["total"],
                grupos=rol["grupos"],
                clave=rol["clave"],
                archivo=ruta,
                justificacion_items=rol["items"],
                min_justificacion=rol["min_justificacion"],
            )
            if registro is None:
                invalidos.append({"archivo": ruta, "avisos": problemas})
                continue
            registro["rol"] = rol["etiqueta"]
            registro["cuestionario"] = rol["cuestionario"]
            registro["exentos"] = rol["evidencia"]
            registro["enunciados"] = rol["enunciados"]
            entregas.append(registro)
            rol["entregas"] += 1
    return entregas, invalidos


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _resultado(status: str, code: int, **extra: Any) -> dict:
    datos = {"status": status, "code": code}
    datos.update(extra)
    return datos


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Compara las justificaciones de varios cuestionarios entre sí "
            "(p. ej. los 4 roles de una semana) y emite JSON, CSV y PDF."
        )
    )
    parser.add_argument(
        "--fuente",
        action="append",
        required=True,
        help="Markdown de un cuestionario. Repetir una vez por rol.",
    )
    parser.add_argument(
        "--respuestas",
        action="append",
        default=[],
        help=(
            "Archivo de respuestas de la fuente correspondiente (se empareja por "
            "orden). Por defecto, el hermano `<fuente>_respuestas.md`."
        ),
    )
    parser.add_argument("--repo", default=None, help="owner/repo privado de resultados.")
    parser.add_argument("--rama", default="main", help="Rama del repo (main).")
    parser.add_argument(
        "--token-env",
        default=None,
        help="Variable con el token de lectura (por defecto, se deriva del repo).",
    )
    parser.add_argument(
        "--umbral",
        type=float,
        default=UMBRAL_POR_DEFECTO,
        help=f"Similitud mínima 0<u<=1 (por defecto {UMBRAL_POR_DEFECTO}).",
    )
    parser.add_argument(
        "--min-caracteres",
        type=int,
        default=MIN_CARACTERES_POR_DEFECTO,
        help=(
            "Longitud mínima de una justificación para compararla "
            f"(por defecto {MIN_CARACTERES_POR_DEFECTO})."
        ),
    )
    parser.add_argument(
        "--solo-entre-grupos",
        action="store_true",
        help="Ignora los pares dentro del mismo cuestionario (ya los ve el acta).",
    )
    parser.add_argument(
        "--mostrar-cercanos",
        type=int,
        default=5,
        help=(
            "Cuántos pares por debajo del umbral se reportan como calibración "
            "(0 = ninguno; por defecto 5)."
        ),
    )
    parser.add_argument(
        "--salida-dir",
        default=None,
        help=(
            "Carpeta de salida. Por defecto, `cursos/<CURSO>/evaluaciones/"
            "resultados/SEMANA_NN/` si la fuente declara la semana; si no, `.tmp/`."
        ),
    )
    parser.add_argument(
        "--nombre",
        default="comparacion_cruzada",
        help="Nombre base de los tres artefactos (por defecto comparacion_cruzada).",
    )
    parser.add_argument("--fecha", default=None, help="Fecha del informe (por defecto, hoy).")
    parser.add_argument(
        "--max-pares-pdf",
        type=int,
        default=MAX_PARES_PDF_POR_DEFECTO,
        help=f"Máximo de bloques en el PDF (el CSV los lleva todos; {MAX_PARES_PDF_POR_DEFECTO}).",
    )
    parser.add_argument("--sin-pdf", action="store_true", help="No generar el PDF.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Valida fuentes y umbrales sin descargar nada ni llamar a la API.",
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args()

    def terminar(datos: dict, code: int) -> int:
        if args.json:
            print(json.dumps(datos, ensure_ascii=False, indent=2))
        else:
            estado = datos.get("status")
            mensaje = datos.get("message") or ""
            print(f"[{estado}] {mensaje}" if mensaje else f"[{estado}]")
            for clave in ("pares", "comparaciones", "unidades", "csv", "pdf"):
                if datos.get(clave) is not None:
                    print(f"  {clave}: {datos[clave]}")
            for aviso in datos.get("avisos", []) or []:
                print(f"  ! {aviso}")
        return code

    # --- validación de entradas (sin red) ------------------------------------
    if not (0.0 < args.umbral <= 1.0):
        return terminar(
            _resultado("error", EXIT_DATOS, message="--umbral debe estar en (0, 1]"),
            EXIT_DATOS,
        )
    if args.min_caracteres < 1:
        return terminar(
            _resultado("error", EXIT_DATOS, message="--min-caracteres debe ser >= 1"),
            EXIT_DATOS,
        )
    if args.max_pares_pdf < 1:
        return terminar(
            _resultado("error", EXIT_DATOS, message="--max-pares-pdf debe ser >= 1"),
            EXIT_DATOS,
        )
    if args.mostrar_cercanos < 0:
        return terminar(
            _resultado("error", EXIT_DATOS, message="--mostrar-cercanos debe ser >= 0"),
            EXIT_DATOS,
        )
    if args.respuestas and len(args.respuestas) != len(args.fuente):
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=(
                    "--respuestas se empareja por orden con --fuente: hay "
                    f"{len(args.respuestas)} respuesta(s) y {len(args.fuente)} fuente(s)"
                ),
            ),
            EXIT_DATOS,
        )

    roles: list[dict] = []
    for indice, ruta in enumerate(args.fuente):
        fuente = Path(ruta).resolve()
        respuestas = (
            Path(args.respuestas[indice]).resolve() if args.respuestas else None
        )
        try:
            rol = cargar_rol(fuente, respuestas)
        except (OSError, ValueError) as exc:
            return terminar(
                _resultado("error", EXIT_DATOS, message=f"{fuente.name}: {exc}"),
                EXIT_DATOS,
            )
        if not rol["items"]:
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=(
                        f"{fuente.name} no declara `justificacion_items`: sin "
                        "justificaciones no hay nada que comparar"
                    ),
                ),
                EXIT_DATOS,
            )
        roles.append(rol)

    cuestionarios = [r["cuestionario"] for r in roles]
    if len(set(cuestionarios)) != len(cuestionarios):
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=f"hay cuestionarios repetidos en --fuente: {cuestionarios}",
            ),
            EXIT_DATOS,
        )

    if args.check:
        return terminar(
            _resultado(
                "ok",
                EXIT_OK,
                message="fuentes válidas; no se descargó nada (--check)",
                roles=[
                    {
                        "cuestionario": r["cuestionario"],
                        "etiqueta": r["etiqueta"],
                        "items": list(r["items"]),
                        "evidencia": list(r["evidencia"]),
                        "preguntas": r["total"],
                    }
                    for r in roles
                ],
            ),
            EXIT_OK,
        )

    # --- descarga ------------------------------------------------------------
    repo = args.repo or dr._repo_por_defecto()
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
    variable = dr._variable_token(repo, args.token_env)
    token = dr._token(variable) or dr._token("GITHUB_TOKEN")
    if not token:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message=(
                    f"sin token de lectura: añadir {variable}=<PAT> a .env "
                    "(Contents: Read and write sobre el repo de resultados)"
                ),
            ),
            EXIT_DATOS,
        )

    try:
        entregas, invalidos = _recolectar(roles, repo, args.rama, token)
    except urllib.error.HTTPError as exc:
        detalle = {401: "token inválido", 403: "sin permiso", 404: "repo o rama inexistente"}
        return terminar(
            _resultado(
                "error",
                EXIT_RED,
                message=f"{repo}@{args.rama}: HTTP {exc.code} "
                f"({detalle.get(exc.code, exc.reason)})",
            ),
            EXIT_RED,
        )
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        return terminar(
            _resultado("error", EXIT_RED, message=f"no se pudo leer {repo}: {exc}"),
            EXIT_RED,
        )

    avisos = [f"{i['archivo']}: {a}" for i in invalidos for a in i["avisos"]]
    if not entregas:
        return terminar(
            _resultado(
                "error",
                EXIT_DATOS,
                message="no hay entregas válidas que comparar",
                avisos=avisos,
            ),
            EXIT_DATOS,
        )

    resultado = comparar(
        entregas,
        umbral=args.umbral,
        min_caracteres=args.min_caracteres,
        solo_entre_grupos=args.solo_entre_grupos,
        mostrar_cercanos=args.mostrar_cercanos,
    )

    # --- salida --------------------------------------------------------------
    carpeta = Path(args.salida_dir).resolve() if args.salida_dir else _salida_por_defecto(roles)
    ruta_csv = carpeta / f"{args.nombre}.csv"
    ruta_tex = carpeta / f"{args.nombre}.tex"
    ruta_pdf = carpeta / f"{args.nombre}.pdf"
    rutas = [ruta_csv, ruta_tex] + ([] if args.sin_pdf else [ruta_pdf])
    for ruta in rutas:
        if not dr._git_ignorado(ruta):
            return terminar(
                _resultado(
                    "error",
                    EXIT_DATOS,
                    message=(
                        f"{ruta} no está ignorada por git y el informe lleva "
                        "nombres y cédulas: elegir una ruta dentro de "
                        "cursos/<CURSO>/evaluaciones/resultados/ o de .tmp/"
                    ),
                ),
                EXIT_DATOS,
            )

    curso = roles[0]["curso"]
    fecha = args.fecha or date.today().isoformat()
    entregas_ordenadas = sorted(
        entregas, key=lambda e: (e.get("rol") or "", e.get("grupo") or 0, e["cedula"])
    )
    latex, caracteres_perdidos = latex_informe(
        roles,
        entregas_ordenadas,
        resultado,
        titulo=f"Justificaciones entre {len(roles)} cuestionarios",
        curso=curso,
        fecha=fecha,
        max_pares=args.max_pares_pdf,
    )

    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta_csv.write_text(csv_texto(resultado["pares"]), encoding="utf-8")
        ruta_tex.write_text(latex, encoding="utf-8")
    except OSError as exc:
        return terminar(
            _resultado("error", EXIT_IO, message=f"no se pudo escribir: {exc}"),
            EXIT_IO,
        )

    pdf_ok: bool | None = None
    error_pdf = ""
    if not args.sin_pdf:
        pdf_ok, error_pdf = dr._compilar_pdf(latex, ruta_pdf, f"{args.nombre}_{fecha.replace('-', '')}")

    datos = _resultado(
        "pares" if resultado["pares"] else "ok",
        EXIT_PARES if resultado["pares"] else EXIT_OK,
        message=(
            f"{len(resultado['pares'])} par(es) con similitud >= {resultado['umbral']:.2f} "
            f"sobre {resultado['comparaciones']} comparaciones"
            if resultado["pares"]
            else f"sin pares con similitud >= {resultado['umbral']:.2f} "
            f"({resultado['comparaciones']} comparaciones)"
        ),
        umbral=resultado["umbral"],
        min_caracteres=resultado["min_caracteres"],
        solo_entre_grupos=resultado["solo_entre_grupos"],
        entregas=len(entregas),
        unidades=resultado["unidades"],
        comparaciones=resultado["comparaciones"],
        pares=len(resultado["pares"]),
        estudiantes_implicados=len(resultado["por_estudiante"]),
        por_estudiante=resultado["por_estudiante"],
        detalle=resultado["pares"],
        cercanos=resultado["cercanos"],
        roles=[
            {
                "cuestionario": r["cuestionario"],
                "etiqueta": r["etiqueta"],
                "entregas": r["entregas"],
                "rutas": r.get("rutas"),
            }
            for r in roles
        ],
        csv=str(ruta_csv),
        tex=str(ruta_tex),
        pdf=None if args.sin_pdf else str(ruta_pdf),
        pdf_ok=pdf_ok,
        caracteres_perdidos=caracteres_perdidos,
        avisos=avisos + ([f"PDF no generado: {error_pdf}"] if error_pdf else []),
    )
    if error_pdf:
        datos["code"] = EXIT_IO
        datos["status"] = "error"
    return terminar(datos, int(datos["code"]))


if __name__ == "__main__":
    sys.exit(main())
