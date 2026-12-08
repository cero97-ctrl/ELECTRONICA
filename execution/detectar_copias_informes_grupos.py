#!/usr/bin/env python3
r"""
detectar_copias_informes_grupos.py — Capa 3: huellas literales en justificaciones.

Pregunta acotada: ¿aparece un bloque largo y continuo de la justificación en
`semana_02/**` de los repos de los grupos, fijados por SHA el día del quiz?
No pregunta si la respuesta es correcta y NO decide autoría: emite señales
(`sin huella` / `indeterminada` / `huella literal fuerte`) y deja el veredicto
docente en blanco.

Reutiliza, sin duplicarlas:
  - `tabla_justificaciones` (módulo congelado, era `comparar_justificaciones`
    antes de `54bd9a2`): descubrimiento de fuentes, clave, entregas, exclusión
    de mal dirigidas, armado de filas y escape de celdas.
  - `evaluar_informes_grupos`: envoltura `gh` autenticada y límite de tamaño.

El núcleo (normalizar → shinglas → spans → clasificar) es puro y lo prueba
`execution/test_detectar_copias_informes_grupos.py` sin red. Sin LLM: 0 créditos.

Códigos: 0 ok · 1 E/S · 3 fuente/ruta inválida · 4 red/corpus ·
5 entregas descartadas (se informan) · 6 verificación interna fallida.
"""

from __future__ import annotations

import argparse
import base64
import fnmatch
import json
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "execution"))

import tabla_justificaciones as C  # noqa: E402  (filas y barrera de privacidad; módulo congelado, ver su docstring)
import evaluar_informes_grupos as E  # noqa: E402  (gh y límite de archivo)

EXIT_OK = 0
EXIT_IO = 1
EXIT_DATOS = 3
EXIT_RED = 4
EXIT_INVALIDOS = 5
EXIT_VERIFICACION = 6

SEMANA_POR_DEFECTO = "SEMANA_02"
SPAN_FUERTE = 30
MIN_SPANS_FUERTES = 2
INTENTOS_RED = 3
LIMITE_BYTES = E.MAX_BYTES_ARCHIVO + 1


class DeteccionError(Exception):
    def __init__(self, mensaje: str, code: int = EXIT_DATOS):
        super().__init__(mensaje)
        self.code = code


# --------------------------------------------------------------------------- #
# Núcleo puro: mismo input → mismos spans. Sin red, sin fecha, sin LLM.
# --------------------------------------------------------------------------- #
def normalizar(texto: Any) -> str:
    """Minúsculas ASCII sin tildes; solo letras y dígitos separados por espacio."""
    crudo = unicodedata.normalize("NFKD", "" if texto is None else str(texto))
    ascii_crudo = crudo.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", ascii_crudo).strip()


def palabras(texto: Any) -> list[str]:
    return normalizar(texto).split()


def shinglas(tokens: list[str], n: int) -> list[tuple[str, ...]]:
    if n < 1:
        raise DeteccionError(f"n de shinglas inválido: {n}")
    if len(tokens) < n:
        return []
    return [tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]


def indice_corpus(documentos: list[dict], n: int) -> dict[tuple[str, ...], list[tuple[int, int]]]:
    """shingla → [(índice del documento, posición)]. Documentos ordenados por ruta."""
    indice: dict[tuple[str, ...], list[tuple[int, int]]] = {}
    for indice_doc, doc in enumerate(sorted(documentos, key=lambda d: d["ruta"])):
        tokens = palabras(doc["texto"])
        for pos, shingla in enumerate(shinglas(tokens, n)):
            indice.setdefault(shingla, []).append((indice_doc, pos))
    return indice


def _runs_consecutivos(indices: list[int]) -> list[list[int]]:
    """Parte una lista ordenada de posiciones en corridas de consecutivos."""
    if not indices:
        return []
    corridas: list[list[int]] = [[indices[0]]]
    for anterior, actual in zip(indices, indices[1:]):
        if actual == anterior + 1:
            corridas[-1].append(actual)
        else:
            corridas.append([actual])
    return corridas


def seleccionar_spans(spans: list[dict]) -> list[dict]:
    """Elimina spans solapados: gana el más largo; desempata por ruta y posición."""
    elegidos: list[dict] = []
    for span in sorted(spans, key=lambda s: (-s["longitud"], s["ruta"], s["inicio"])):
        fin = span["inicio"] + span["longitud"]
        if any(span["inicio"] < e["inicio"] + e["longitud"] and e["inicio"] < fin
               for e in elegidos):
            continue
        elegidos.append(span)
    return elegidos


def buscar_spans(texto: str, indice: dict, documentos: list[dict], n: int,
                 excluir_rutas: tuple[str, ...] = ()) -> tuple[list[dict], int]:
    """Spans maximales por diagonal (misma distancia justificación ↔ corpus).

    `indice_corpus` enumera los documentos ORDENADOS por ruta: esa misma
    ordenación se aplica aquí para que el índice del documento y el objeto
    `documentos[indice_doc]` sean el mismo. El fragmento del corpus se reconstruye
    desde el documento, no desde la justificación (el texto del alumno no es la
    referencia).
    """
    tokens = palabras(texto)
    if len(tokens) < n:
        return [], len(tokens)
    ordenados = sorted(documentos, key=lambda d: d["ruta"])
    tokens_por_doc = {i: palabras(d["texto"]) for i, d in enumerate(ordenados)}
    permitidos = {i for i, d in enumerate(ordenados) if d["ruta"] not in excluir_rutas}
    grupos: dict[tuple[int, int], list[int]] = {}
    for i, shingla in enumerate(shinglas(tokens, n)):
        for indice_doc, pos in indice.get(shingla, ()):
            if indice_doc in permitidos:
                grupos.setdefault((indice_doc, pos - i), []).append(i)
    spans: list[dict] = []
    for (indice_doc, diagonal), posiciones in sorted(grupos.items()):
        for corrida in _runs_consecutivos(sorted(set(posiciones))):
            inicio = corrida[0]
            longitud = len(corrida) + n - 1
            doc = ordenados[indice_doc]
            inicio_corpus = diagonal + inicio
            corpus = tokens_por_doc[indice_doc]
            spans.append({
                "ruta": doc["ruta"],
                "repo": doc["repo"],
                "grupo": doc["grupo"],
                "inicio": inicio,
                "longitud": longitud,
                "span": " ".join(tokens[inicio:inicio + longitud]),
                "span_corpus": " ".join(corpus[inicio_corpus:inicio_corpus + longitud]),
            })
    return seleccionar_spans(spans), len(tokens)


def containment(longitud_span: int, total_palabras: int) -> float:
    """Porcentaje de la justificación cubierto por el mejor span."""
    if total_palabras <= 0:
        return 0.0
    return round(min(100.0, 100.0 * longitud_span / total_palabras), 1)


def clasificar(spans: list[dict], total_palabras: int, n: int,
               umbral_fuerte: int = SPAN_FUERTE,
               min_spans: int = MIN_SPANS_FUERTES) -> dict:
    """Regla conservadora: dos spans, o uno muy largo, para `fuerte`."""
    utiles = [s for s in spans if s["longitud"] >= n]
    if not utiles:
        return {
            "senal": "sin huella", "mejor": None, "cobertura_pct": 0.0,
            "coincidencias": 0, "total_palabras": total_palabras,
        }
    mejor = max(utiles, key=lambda s: (s["longitud"], s["ruta"], -s["inicio"]))
    fuerte = any(s["longitud"] >= umbral_fuerte for s in utiles) or len(utiles) >= min_spans
    return {
        "senal": "huella literal fuerte" if fuerte else "indeterminada",
        "mejor": mejor,
        "cobertura_pct": containment(mejor["longitud"], total_palabras),
        "coincidencias": len(utiles),
        "total_palabras": total_palabras,
    }


def analizar(filas: list[dict], documentos: list[dict], n: int,
             umbral_fuerte: int = SPAN_FUERTE,
             min_spans: int = MIN_SPANS_FUERTES) -> list[dict]:
    """Una fila de señal por (cuestionario, estudiante, pregunta)."""
    indice = indice_corpus(documentos, n)
    salida: list[dict] = []
    for fila in filas:
        clasificacion: dict
        texto = fila.get("justificacion") or ""
        if not texto.strip():
            clasificacion = {
                "senal": "sin texto", "mejor": None, "cobertura_pct": 0.0,
                "coincidencias": 0, "total_palabras": 0,
            }
        else:
            spans, total = buscar_spans(texto, indice, documentos, n)
            clasificacion = clasificar(spans, total, n, umbral_fuerte, min_spans)
        mejor = clasificacion["mejor"] or {}
        salida.append({
            "cuestionario": fila["cuestionario"],
            "titulo": fila["titulo"],
            "grupo": fila["grupo"],
            "cedula": fila["cedula"],
            "nombre": fila["nombre"],
            "pregunta": fila["pregunta"],
            "estado": fila["estado"],
            "senal": clasificacion["senal"],
            "repo": mejor.get("repo", ""),
            "ruta": mejor.get("ruta", ""),
            "palabras_span": mejor.get("longitud", 0),
            "cobertura_pct": clasificacion["cobertura_pct"],
            "coincidencias": clasificacion["coincidencias"],
            "span": mejor.get("span", ""),
            "span_corpus": mejor.get("span_corpus", ""),
            "veredicto": "",
        })
    return salida


# --------------------------------------------------------------------------- #
# Entrada: corpus declarado y descarga fijada por SHA
# --------------------------------------------------------------------------- #
def cargar_corpus(ruta: Path) -> dict:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DeteccionError(f"no se pudo leer el corpus {ruta}: {exc}", EXIT_DATOS) from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("repos"), list):
        raise DeteccionError("corpus: falta `repos` (lista)")
    if not isinstance(datos.get("prefijo"), str) or not datos["prefijo"].endswith("/"):
        raise DeteccionError("corpus: `prefijo` debe terminar en /")
    for entrada in datos["repos"]:
        if not all(isinstance(entrada.get(k), (str, int)) and str(entrada.get(k)).strip()
                   for k in ("grupo", "repo", "sha")):
            raise DeteccionError("corpus: cada repo necesita grupo, repo y sha")
    if not isinstance(datos.get("excluir_nombres", []), list):
        raise DeteccionError("corpus: `excluir_nombres` debe ser lista")
    return datos


def _excluida(ruta: str, patrones: list[str]) -> bool:
    nombre = ruta.rsplit("/", 1)[-1].lower()
    return any(fnmatch.fnmatch(nombre, p.lower()) for p in patrones)


def _gh_reintentos(*argumentos: str) -> str:
    ultimo: Exception | None = None
    for _ in range(INTENTOS_RED):
        try:
            return E._gh(*argumentos)
        except RuntimeError as exc:
            ultimo = exc
    raise DeteccionError(f"gh agotó {INTENTOS_RED} intentos: {ultimo}", EXIT_RED)


def descargar_corpus(corpus: dict, destino: Path) -> list[dict]:
    """Baja solo `prefijo/**`, en caché por SHA. Nunca lee secretos."""
    prefijo = corpus["prefijo"]
    excluir = list(corpus.get("excluir_nombres") or [])
    documentos: list[dict] = []
    for entrada in sorted(corpus["repos"], key=lambda r: int(r["grupo"])):
        grupo = int(entrada["grupo"])
        repo = str(entrada["repo"])
        sha = str(entrada["sha"])
        carpeta = destino / f"grupo_{grupo:02d}" / sha[:12]
        indice_path = carpeta / "_indice.json"
        archivos: dict[str, bytes] = {}
        if indice_path.is_file():
            guardado = json.loads(indice_path.read_text(encoding="utf-8"))
            if guardado.get("sha") == sha and guardado.get("repo") == repo:
                archivos = {
                    r: (carpeta / r).read_bytes()
                    for r in guardado.get("rutas", [])
                    if (carpeta / r).is_file()
                }
        if not archivos:
            carpeta.mkdir(parents=True, exist_ok=True)
            salida = _gh_reintentos(
                f"repos/{repo}/git/trees/{sha}?recursive=1",
                "--jq", '.tree[] | select(.type=="blob") | [.path,.size] | @tsv',
            )
            rutas: list[str] = []
            for linea in salida.splitlines():
                partes = linea.split("\t")
                if len(partes) != 2 or not partes[0].startswith(prefijo):
                    continue
                if _excluida(partes[0], excluir):
                    continue
                try:
                    if int(partes[1]) > LIMITE_BYTES:
                        continue
                except ValueError:
                    continue
                rutas.append(partes[0])
            for ruta in sorted(rutas):
                codificado = urllib.parse.quote(ruta, safe="/")
                contenido = _gh_reintentos(
                    f"repos/{repo}/contents/{codificado}?ref={sha}", "--jq", ".content"
                )
                try:
                    crudo = base64.b64decode("".join(contenido.split()))
                except (ValueError, TypeError) as exc:
                    raise DeteccionError(
                        f"base64 inválido en {repo}:{ruta}: {exc}", EXIT_RED
                    ) from exc
                if b"\x00" in crudo:
                    continue
                destino_archivo = carpeta / ruta
                destino_archivo.parent.mkdir(parents=True, exist_ok=True)
                destino_archivo.write_bytes(crudo)
                archivos[ruta] = crudo
            indice_path.write_text(
                json.dumps({"sha": sha, "repo": repo, "prefijo": prefijo,
                            "rutas": sorted(archivos)}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        for ruta in sorted(archivos):
            texto = archivos[ruta].decode("utf-8", errors="ignore")
            if not texto.strip():
                continue
            documentos.append({"grupo": grupo, "repo": repo, "ruta": ruta, "texto": texto})
    return documentos


# --------------------------------------------------------------------------- #
# Filas: reutiliza las reglas ya existentes de `comparar_justificaciones`
# --------------------------------------------------------------------------- #
def descubrir_fuentes(fuentes: list[str], semana: str) -> list[Path]:
    if fuentes:
        return [Path(f).resolve() for f in fuentes]
    patron = C.patron_fuentes(semana)
    carpeta = RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web" / semana / "fuentes"
    return sorted(p for p in carpeta.glob(patron) if p.is_file())


def preparar_filas(fuentes: list[Path], *, repo: str, rama: str,
                   token: str | None, local: Path | None,
                   mal_dirigidas: list[dict]) -> tuple[list[dict], list[dict], list[str], list[dict], int]:
    cuestionarios = [C.cargar_cuestionario(f) for f in fuentes]
    descartados: list[str] = []
    fuera: list[dict] = []
    for cuestionario in cuestionarios:
        registros, fallos, mal = C.cargar_entregas(
            cuestionario, repo=repo, rama=rama, token=token, local=local,
            mal_dirigidas=mal_dirigidas,
        )
        descartados += fallos
        fuera += mal
    filas = C.armar_filas(cuestionarios)
    entregas = sum(len(c["registros"]) for c in cuestionarios)
    return filas, cuestionarios, descartados, fuera, entregas


# --------------------------------------------------------------------------- #
# Salida privada
# --------------------------------------------------------------------------- #
def markdown_informe(filas: list[dict], meta: dict) -> str:
    conteos: dict[str, int] = {}
    for fila in filas:
        conteos[fila["senal"]] = conteos.get(fila["senal"], 0) + 1
    resumen = " · ".join(f"{k}: {conteos[k]}" for k in sorted(conteos))
    corpora = ", ".join(
        f"G{r['grupo']} `{r['repo']}`@{str(r['sha'])[:12]}"
        for r in meta["corpus"]["repos"]
    )
    lineas = [
        "# Huellas literales de informes en justificaciones — uso docente, privado",
        "",
        "> NO decide autoría, NO califica y NO publica. Es una pista para revisión manual.",
        f"> filas: {len(filas)}",
        f"> entregas: {meta['entregas']} · mal dirigidas: {len(meta['mal_dirigidas'])} "
        f"· descartadas: {len(meta['descartados'])}",
        f"> señales: {resumen}",
        f"> corpus: {meta['corpus']['prefijo']} · {corpora} · "
        f"documentos leídos: {meta['documentos']}",
        f"> regla: {meta['n']} palabras consecutivas; fuerte = "
        f"{meta['umbral_fuerte']} palabras o {meta['min_spans']} spans distintos.",
        "> límite: detecta COPIA LITERAL, no paráfrasis. `sin huella` no prueba "
        "que la justificación sea propia. El veredicto lo escribe el profesor.",
        "",
        "| Estudiante | Cédula | P | Estado | Señal | Repo / ruta | Palabras | % | Span (normalizado) | Veredicto docente |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for fila in filas:
        origen = f"{fila['repo']} / {fila['ruta']}" if fila["ruta"] else "—"
        lineas.append(
            "| " + " | ".join([
                C.celda_md(fila["nombre"]),
                C.celda_md(fila["cedula"]),
                str(fila["pregunta"]),
                fila["estado"],
                fila["senal"],
                C.celda_md(origen),
                str(fila["palabras_span"]),
                str(fila["cobertura_pct"]),
                C.celda_md(fila["span"]) or "—",
                "",
            ]) + " |"
        )
    lineas.append("")
    return "\n".join(lineas)


def escribir_salidas(filas: list[dict], meta: dict, ruta_md: Path,
                     ruta_json: Path) -> dict:
    C.validar_salidas([ruta_md, ruta_json])
    ruta_md.parent.mkdir(parents=True, exist_ok=True)
    md = markdown_informe(filas, meta)
    ruta_md.write_text(md, encoding="utf-8")
    payload = {
        "filas": filas,
        "meta": meta,
    }
    ruta_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {"md": str(ruta_md), "json": str(ruta_json), "filas": len(filas)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fuente", action="append", default=[], help="Markdown (repetible).")
    parser.add_argument("--semana", default=SEMANA_POR_DEFECTO, help="SEMANA_NN.")
    parser.add_argument("--corpus", default=None, help="JSON declarado del corpus.")
    parser.add_argument("--repo", default=None, help="Repo privado de resultados.")
    parser.add_argument("--rama", default="main", help="Rama del repo de resultados.")
    parser.add_argument("--local", default=None, help="Lee JSON locales en vez de la API.")
    parser.add_argument("--token-env", default=None, help="Variable del token de lectura.")
    parser.add_argument("--mal-dirigidas", default=None, help="JSON de exclusiones.")
    parser.add_argument("--n", type=int, default=15, help="Palabras por shingla.")
    parser.add_argument("--umbral-fuerte", type=int, default=SPAN_FUERTE)
    parser.add_argument("--min-spans", type=int, default=MIN_SPANS_FUERTES)
    parser.add_argument("--salida", default=None, help="Prefijo de salida sin extensión.")
    parser.add_argument("--check", action="store_true", help="Sólo valida entradas.")
    parser.add_argument("--json", action="store_true", help="Salida JSON por stdout.")
    args = parser.parse_args()

    def terminar(resultado: dict, code: int) -> int:
        if args.json:
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            print(f"[{resultado['status']}] {resultado.get('message', '')}".strip())
            for clave in ("filas", "md", "json"):
                if resultado.get(clave) is not None:
                    print(f"  {clave}: {resultado[clave]}")
        return code

    fuentes = descubrir_fuentes(args.fuente, args.semana)
    if not fuentes:
        return terminar({"status": "error", "code": EXIT_DATOS,
                         "message": "no hay fuentes del cuestionario"}, EXIT_DATOS)
    ruta_corpus = (Path(args.corpus).resolve() if args.corpus else
                   RAIZ / f".tmp/detectar_copias_informes_grupos/corpus.json")
    try:
        corpus = cargar_corpus(ruta_corpus)
        if args.n < 2 or args.umbral_fuerte < args.n or args.min_spans < 1:
            raise DeteccionError("umbrales incoherentes: n >= 2, fuerte >= n, min_spans >= 1")
        cuestionarios_check = [C.cargar_cuestionario(f) for f in fuentes]
        reglas = C.leer_mal_dirigidas(
            C.ruta_mal_dirigidas(
                fuentes, Path(args.mal_dirigidas).resolve() if args.mal_dirigidas else None
            )
        )
    except (C.ComparacionError, DeteccionError) as exc:
        code = getattr(exc, "code", EXIT_DATOS)
        return terminar({"status": "error", "code": code, "message": str(exc)}, code)

    if args.check:
        return terminar({
            "status": "ok", "code": EXIT_OK, "check": True,
            "fuentes": [f.name for f in fuentes],
            "cuestionarios": [c["id"] for c in cuestionarios_check],
            "corpus": {
                "prefijo": corpus["prefijo"],
                "repos": [{"grupo": r["grupo"], "sha": str(r["sha"])[:12]}
                          for r in corpus["repos"]],
            },
            "exclusiones": len(reglas),
        }, EXIT_OK)

    base = fuentes[0].parent.parent / "revision" / "detectar_copias_informes_grupos"
    prefijo_salida = Path(args.salida).resolve() if args.salida else base
    ruta_md = prefijo_salida.with_suffix(".md")
    ruta_json = prefijo_salida.with_suffix(".json")

    local = Path(args.local).resolve() if args.local else None
    if local is not None and not local.is_dir():
        return terminar({"status": "error", "code": EXIT_DATOS,
                         "message": f"no existe {local}"}, EXIT_DATOS)
    repo = args.repo or C.D._repo_por_defecto()
    token = None
    if local is None:
        variable = C.D._variable_token(repo, args.token_env)
        token = C.D._token(variable) or C.D._token("GITHUB_TOKEN")
        if not token:
            return terminar({"status": "error", "code": EXIT_RED,
                             "message": f"sin token de lectura: {variable}"}, EXIT_RED)

    try:
        documentos = descargar_corpus(
            corpus, RAIZ / ".tmp/detectar_copias_informes_grupos/snapshots"
        )
        if not documentos:
            raise DeteccionError("el corpus declarado no aportó ningún documento", EXIT_RED)
        filas, _, descartados, mal, entregas = preparar_filas(
            fuentes, repo=repo or "", rama=args.rama, token=token, local=local,
            mal_dirigidas=reglas,
        )
    except DeteccionError as exc:
        return terminar({"status": "error", "code": exc.code, "message": str(exc)}, exc.code)
    except (C.ComparacionError, OSError, ValueError) as exc:
        return terminar({"status": "error", "code": EXIT_DATOS,
                         "message": str(exc)}, EXIT_DATOS)

    resultados = analizar(filas, documentos, args.n, args.umbral_fuerte, args.min_spans)
    meta = {
        "semana": args.semana,
        "n": args.n,
        "umbral_fuerte": args.umbral_fuerte,
        "min_spans": args.min_spans,
        "corpus": corpus,
        "documentos": len(documentos),
        "archivos_por_grupo": {
            str(g): sum(1 for d in documentos if d["grupo"] == g)
            for g in sorted({d["grupo"] for d in documentos})
        },
        "fuentes": [f.name for f in fuentes],
        "entregas": entregas,
        "descartados": descartados,
        "mal_dirigidas": mal,
        "limite": ("Detecta copia literal, no paráfrasis; sin huella no prueba "
                   "autoría propia; no califica ni publica."),
    }
    try:
        escritas = escribir_salidas(resultados, meta, ruta_md, ruta_json)
    except (C.ComparacionError, OSError) as exc:
        return terminar({"status": "error", "code": EXIT_DATOS, "message": str(exc)}, EXIT_DATOS)
    escritas.update({
        "status": "ok", "code": EXIT_INVALIDOS if descartados else EXIT_OK,
        "entregas": entregas, "descartados": descartados,
        "mal_dirigidas": len(mal), "documentos": len(documentos),
    })
    return terminar(escritas, EXIT_INVALIDOS if descartados else EXIT_OK)


if __name__ == "__main__":
    raise SystemExit(main())
