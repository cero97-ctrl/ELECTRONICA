#!/usr/bin/env python3
"""Capa 3: baraja las opciones de un cuestionario de forma determinista.

Motivo: dos de los cuatro cuestionarios salieron con la clave degenerada (Legal
`A A A A A A A A A A`, Púrpura `A B A A A A A A A A`). Un alumno que marque
siempre «A» saca 10/10 sin leer el examen, y ninguna validación lo detecta
porque la clave es formalmente válida. Barajar reparte la respuesta correcta
entre las cuatro letras sin cambiar ni una sola pregunta.

Determinista: la permutación de cada pregunta sale de
`random.Random(f"{semilla}:{numero}")`, con la semilla por defecto tomada del
nombre del archivo. El mismo archivo y la misma semilla producen siempre el
mismo resultado; no es una decisión del orquestador.

No reescribe el examen desde cero (eso perdería los `**Explanation:**`): opera
sobre las líneas del canónico y remapea también la letra de cada viñeta
`- A ✓` / `- B ✗`, porque si no, la variante docente explicaría la opción
equivocada. Se valida antes de escribir:

  - el conjunto de textos de opción de cada pregunta no cambia;
  - el texto de la respuesta correcta no cambia;
  - cada viñeta de explicación sigue apuntando al texto que explicaba.

Uso:
    python3 execution/barajar_cuestionario.py --canonico X_respuestas.md --dry-run --json
    python3 execution/barajar_cuestionario.py --canonico X_respuestas.md --forzar
    python3 execution/barajar_cuestionario.py --canonico X.md --semilla otra --salida Y.md
    python3 execution/barajar_cuestionario.py --canonico X_respuestas.md --fuente X.md \
        --max-repeticiones 3

`--fuente` baraja la fuente (alumno) con la MISMA permutación y conserva su
front matter byte a byte. Es obligatorio en la práctica: `md_a_html._cruzar()`
compara las opciones como pares `(letra, texto)` en orden, así que mover solo
uno de los dos archivos deja la clave apuntando a otra opción. `--max-repeticiones`
busca la primera semilla (`X`, `X#2`, `X#3`…) que no concentre la respuesta
correcta en una letra; sin él se usa la semilla base tal cual.

Códigos de salida: 0 ok · 1 error de E/S · 3 canónico inválido o pareja
desalineada.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

EJECUCION = Path(__file__).resolve().parent
sys.path.insert(0, str(EJECUCION))
import md_a_html  # noqa: E402  (capa 3: el parser es la única definición del formato)

BLOQUE = re.compile(r"(?im)^##\s+(?:Question|Pregunta)\s+(\d+)\s*$")
VINETA = re.compile(r"^-\s+([A-Z])\s+([✓✗])")
LETRAS = "ABCDEFGH"


def _permutacion(semilla: str, numero: int, n: int) -> list[int]:
    """Permutación determinista de `n` posiciones para la pregunta `numero`."""
    rng = random.Random(f"{semilla}:{numero}")
    perm = list(range(n))
    rng.shuffle(perm)
    return perm


def _clave_degenerada(clave: dict[int, str]) -> bool:
    """True si una letra concentra más de la mitad de las respuestas."""
    if not clave:
        return False
    cuenta: dict[str, int] = {}
    for letra in clave.values():
        cuenta[letra] = cuenta.get(letra, 0) + 1
    return max(cuenta.values()) * 2 > len(clave)


def _planificar(texto: str, semilla: str) -> list[dict]:
    """Plan por pregunta: opciones, respuesta correcta y permutación.

    Es la única definición de «qué se mueve adónde». `barajar` y
    `barajar_fuente` lo consumen para que la fuente y el archivo de respuestas
    no puedan recibir permutaciones distintas: si divergieran, la clave
    apuntaría a otra opción y el Worker calificaría al revés.
    """
    lineas = texto.splitlines()
    cabeceras = [(i, int(m.group(1))) for i, l in enumerate(lineas) if (m := BLOQUE.match(l))]
    if not cabeceras:
        raise ValueError("el canónico no tiene preguntas `## Question N` / `## Pregunta N`")

    original = md_a_html._parsear_respuestas(texto)
    if not original:
        raise ValueError("no se pudo parsear ninguna pregunta del canónico")

    plan: list[dict] = []
    for pos, (inicio, numero) in enumerate(cabeceras):
        fin = cabeceras[pos + 1][0] if pos + 1 < len(cabeceras) else len(lineas)
        opciones = []
        respuesta_idx = None
        respuesta_letra = None
        for i in range(inicio + 1, fin):
            if respuesta_idx is None:
                m = md_a_html.OPCION.match(lineas[i])
                if m:
                    opciones.append((i, m.group(1).upper(), m.group(2).strip()))
                    continue
                m = md_a_html.RESPUESTA.match(lineas[i])
                if m:
                    respuesta_idx = i
                    respuesta_letra = m.group(1).upper()
                    continue
        if len(opciones) < 2:
            raise ValueError(f"pregunta {numero}: menos de dos opciones")
        if respuesta_idx is None or respuesta_letra is None:
            raise ValueError(f"pregunta {numero}: no trae `**Answer:**`")

        letras = [o[1] for o in opciones]
        if respuesta_letra not in letras:
            raise ValueError(
                f"pregunta {numero}: la respuesta {respuesta_letra} no es una opción"
            )
        plan.append(
            {
                "numero": numero,
                "opciones": opciones,
                "letras": letras,
                "textos": [o[2] for o in opciones],
                "respuesta_idx": respuesta_idx,
                "respuesta_letra": respuesta_letra,
                "perm": _permutacion(semilla, numero, len(opciones)),
                "fin": fin,
            }
        )
    return plan


def _aplicar(lineas: list[str], plan: list[dict]) -> int:
    """Aplica el plan in-place sobre las líneas del canónico; devuelve cuántas."""
    for p in plan:
        opciones = p["opciones"]
        textos = p["textos"]
        letras = p["letras"]
        perm = p["perm"]
        nuevas_letras = list(LETRAS[: len(opciones)])

        for j, (indice, _, _) in enumerate(opciones):
            lineas[indice] = f"- {nuevas_letras[j]}. {textos[perm[j]]}"
        i_ans = letras.index(p["respuesta_letra"])
        nueva_ans = nuevas_letras[perm.index(i_ans)]
        lineas[p["respuesta_idx"]] = f"**Answer:** {nueva_ans}. {textos[i_ans]}"

        for i in range(p["respuesta_idx"] + 1, p["fin"]):
            m = VINETA.match(lineas[i])
            if not m or m.group(1) not in letras:
                continue
            i_vineta = letras.index(m.group(1))
            nueva = nuevas_letras[perm.index(i_vineta)]
            lineas[i] = f"- {nueva} {m.group(2)}" + lineas[i][m.end():]
    return len(plan)


def barajar(texto: str, semilla: str) -> tuple[str, dict]:
    """Devuelve `(texto_barajado, informe)`; no escribe en disco."""
    lineas = texto.splitlines()
    plan = _planificar(texto, semilla)
    original = md_a_html._parsear_respuestas(texto)
    cambios = _aplicar(lineas, plan)

    barajado = "\n".join(lineas)
    if texto.endswith("\n"):
        barajado += "\n"

    _verificar(original, barajado, semilla)
    return barajado, {
        "preguntas_barajadas": cambios,
        "semilla": semilla,
        "clave_antes": _clave(original),
        "clave_despues": _clave(md_a_html._parsear_respuestas(barajado)),
    }


def _clave(preguntas: list[dict]) -> dict[int, str]:
    return {p["numero"]: p["respuesta"] for p in preguntas if p.get("respuesta")}


def _verificar(original: list[dict], barajado: str, semilla: str) -> None:
    """El barajado no puede cambiar preguntas: solo el orden de sus opciones."""
    nuevo = md_a_html._parsear_respuestas(barajado)
    if len(nuevo) != len(original):
        raise ValueError(
            f"el barajado cambió el número de preguntas: {len(original)} -> {len(nuevo)}"
        )
    for antes, despues in zip(original, nuevo):
        numero = antes["numero"]
        if antes["numero"] != despues["numero"]:
            raise ValueError(f"se perdió la numeración: {antes['numero']} -> {despues['numero']}")
        if md_a_html._normalizar_texto(antes["enunciado"]) != md_a_html._normalizar_texto(
            despues["enunciado"]
        ):
            raise ValueError(f"pregunta {numero}: el enunciado cambió al barajar")
        if sorted(md_a_html._normalizar_texto(o["texto"]) for o in antes["opciones"]) != sorted(
            md_a_html._normalizar_texto(o["texto"]) for o in despues["opciones"]
        ):
            raise ValueError(f"pregunta {numero}: el conjunto de opciones cambió")
        texto_antes = next(
            (o["texto"] for o in antes["opciones"] if o["letra"] == antes["respuesta"]), None
        )
        texto_despues = next(
            (o["texto"] for o in despues["opciones"] if o["letra"] == despues["respuesta"]), None
        )
        if texto_antes != texto_despues:
            raise ValueError(
                f"pregunta {numero}: la respuesta correcta apunta a otro texto "
                f"({texto_antes!r} -> {texto_despues!r})"
            )
        if md_a_html._normalizar_texto(antes.get("justificacion", "")) != md_a_html._normalizar_texto(
            despues.get("justificacion", "")
        ):
            raise ValueError(f"pregunta {numero}: la justificación cambió al barajar")


def barajar_fuente(texto_fuente: str, plan: list[dict]) -> tuple[str, dict]:
    """Aplica a la fuente la MISMA permutación que al canónico.

    Existe porque `md_a_html._cruzar()` compara las opciones como pares
    `(letra, texto)` **en orden**: barajar solo el archivo de respuestas deja la
    clave apuntando a otra opción y el Worker califica al revés. La fuente se
    escribe en su sitio y conserva su front matter byte a byte (trae `aviso`,
    `grupo`, `semana`, `presentacion` y `entrega_url`, que `dividir` no repone).
    """
    lineas = texto_fuente.splitlines()
    cabeceras = [(i, int(m.group(1))) for i, l in enumerate(lineas) if (m := BLOQUE.match(l))]
    if [n for _, n in cabeceras] != [p["numero"] for p in plan]:
        raise ValueError(
            "la fuente y el canónico no tienen las mismas preguntas: "
            f"{[n for _, n in cabeceras]} != {[p['numero'] for p in plan]}"
        )
    if md_a_html.MARCA_RESPUESTAS.search(texto_fuente):
        raise ValueError(
            "la fuente trae `**Answer:**`: es un archivo de respuestas, no la fuente"
        )

    for pos, (inicio, numero) in enumerate(cabeceras):
        fin = cabeceras[pos + 1][0] if pos + 1 < len(cabeceras) else len(lineas)
        p = plan[pos]
        opciones = []
        for i in range(inicio + 1, fin):
            m = md_a_html.OPCION.match(lineas[i])
            if m:
                opciones.append((i, m.group(1).upper(), m.group(2).strip()))
        if len(opciones) != len(p["opciones"]):
            raise ValueError(
                f"pregunta {numero}: la fuente tiene {len(opciones)} opciones y el "
                f"canónico {len(p['opciones'])}; están desalineados"
            )
        for (_, letra, texto), (_, letra_c, texto_c) in zip(opciones, p["opciones"]):
            if letra != letra_c or texto != texto_c:
                raise ValueError(
                    f"pregunta {numero}: la fuente y el canónico no coinciden "
                    f"({letra}. {texto!r} != {letra_c}. {texto_c!r}); barajar solo "
                    "uno de los dos dejaría la clave apuntando a otra opción"
                )
        for j, (indice, _, _) in enumerate(opciones):
            lineas[indice] = f"- {LETRAS[j]}. {p['textos'][p['perm'][j]]}"

    barajada = "\n".join(lineas)
    if texto_fuente.endswith("\n"):
        barajada += "\n"
    return barajada, {"preguntas_barajadas": len(plan)}


def _verificar_par(fuente: str, canonico: str) -> dict:
    """La pareja que se va a escribir tiene que cargar como un cuestionario.

    No basta con que `barajar` valide cada archivo por separado: el error caro
    es que la fuente y las respuestas queden desalineadas. `_cruzar` es la
    misma barrera que usa el despliegue del Worker, así que si pasa aquí no hay
    una segunda definición de «coinciden».
    """
    preguntas = md_a_html._parsear_cuestionario(fuente)
    respuestas = md_a_html._parsear_respuestas(canonico)
    problemas, clave = md_a_html._cruzar(preguntas, respuestas)
    if problemas:
        raise ValueError("la pareja barajada no se puede cargar: " + "; ".join(problemas))
    return clave


def _con_repeticiones(
    texto: str, semilla: str, maximo: int, intentos: int = 50
) -> tuple[str, dict, str, int]:
    """Busca, de forma determinista, una semilla que reparta la clave.

    `maximo` es el número de preguntas que pueden compartir la letra más
    repetida. Con 10 preguntas y 4 letras el reparto más plano posible es
    3-3-2-2, así que `maximo=3` es «lo más repartido que permite el examen».
    La escalada es `semilla`, `semilla#2`, `semilla#3`… y la semilla elegida se
    devuelve para registrarla: el mismo canónico y la misma semilla dan siempre
    el mismo texto.
    """
    if maximo < 1:
        raise ValueError("`maximo` debe ser al menos 1")
    for intento in range(1, intentos + 1):
        actual = semilla if intento == 1 else f"{semilla}#{intento}"
        barajado, informe = barajar(texto, actual)
        cuenta: dict[str, int] = {}
        for letra in informe["clave_despues"].values():
            cuenta[letra] = cuenta.get(letra, 0) + 1
        if max(cuenta.values()) <= maximo:
            return barajado, informe, actual, intento
    raise ValueError(
        f"ninguna de {intentos} semillas reparte la clave con <= {maximo} "
        f"repeticiones de una letra (semilla base {semilla!r})"
    )


def _cargar_en_temporal(fuente: str, respuestas: str) -> dict:
    """Carga la pareja con `md_a_html.cargar_clave` sin tocar los originales."""
    import tempfile

    tmp = Path(__file__).resolve().parent.parent / ".tmp"
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp, prefix="barajar_") as carpeta:
        ruta_f = Path(carpeta) / "fuente.md"
        ruta_r = Path(carpeta) / "respuestas.md"
        ruta_f.write_text(fuente, encoding="utf-8")
        ruta_r.write_text(respuestas, encoding="utf-8")
        return md_a_html.cargar_clave(ruta_f, ruta_r)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Baraja opciones de un cuestionario canónico de forma determinista."
    )
    parser.add_argument("--canonico", required=True, help="Markdown con `**Answer:**`.")
    parser.add_argument(
        "--fuente",
        default=None,
        help=(
            "Fuente (alumno) hermana, se baraja con la MISMA permutación. Sin "
            "esta opción solo se mueve el canónico y la pareja queda desalineada."
        ),
    )
    parser.add_argument("--salida", default=None, help="Destino del canónico (por defecto, in-place).")
    parser.add_argument("--semilla", default=None, help="Semilla (por defecto, el nombre del archivo).")
    parser.add_argument(
        "--max-repeticiones",
        type=int,
        default=None,
        metavar="N",
        help=(
            "Nº máximo de preguntas que pueden compartir la letra más repetida. "
            "Si la semilla base no lo cumple, prueba `semilla#2`, `#3`… (máx 50)."
        ),
    )
    parser.add_argument("--forzar", action="store_true", help="Sobrescribe la salida existente.")
    parser.add_argument("--dry-run", action="store_true", help="Valida sin escribir.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args()

    ruta = Path(args.canonico).resolve()
    destino = Path(args.salida).resolve() if args.salida else ruta
    ruta_fuente = Path(args.fuente).resolve() if args.fuente else None
    semilla = args.semilla or ruta.stem

    try:
        texto = ruta.read_text(encoding="utf-8")
        fuente_texto = ruta_fuente.read_text(encoding="utf-8") if ruta_fuente else None
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        if args.max_repeticiones is None:
            barajado, informe = barajar(texto, semilla)
            semilla_usada, intentos = semilla, 1
        else:
            barajado, informe, semilla_usada, intentos = _con_repeticiones(
                texto, semilla, args.max_repeticiones
            )
        fuente_barajada = None
        clave_cargada = None
        if fuente_texto is not None:
            plan = _planificar(texto, semilla_usada)
            fuente_barajada, _ = barajar_fuente(fuente_texto, plan)
            clave_cargada = _verificar_par(fuente_barajada, barajado)
            _cargar_en_temporal(fuente_barajada, barajado)
            if clave_cargada != informe["clave_despues"]:
                raise ValueError(
                    "la clave que carga la pareja no es la que produjo el barajado: "
                    f"{clave_cargada} != {informe['clave_despues']}"
                )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    if destino != ruta and destino.exists() and not args.forzar:
        print(f"error: {destino} existe; usar --forzar", file=sys.stderr)
        return 3

    if not args.dry_run:
        try:
            destino.write_text(barajado, encoding="utf-8")
            if ruta_fuente is not None and fuente_barajada is not None:
                ruta_fuente.write_text(fuente_barajada, encoding="utf-8")
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    resumen = {
        "canonico": str(ruta),
        "fuente": str(ruta_fuente) if ruta_fuente else None,
        "salida": str(destino),
        "dry_run": args.dry_run,
        **informe,
        "semilla_usada": semilla_usada,
        "intentos_semilla": intentos,
        "clave_antes_degenerada": _clave_degenerada(informe["clave_antes"]),
        "clave_despues_degenerada": _clave_degenerada(informe["clave_despues"]),
        "clave_cargada": " ".join(clave_cargada[n] for n in sorted(clave_cargada))
        if clave_cargada
        else None,
    }
    if args.json:
        print(json.dumps(resumen, ensure_ascii=False, indent=2))
    else:
        antes = " ".join(informe["clave_antes"].values())
        despues = " ".join(informe["clave_despues"].values())
        print(f"semilla: {semilla_usada} ({intentos} intento(s))")
        print(f"clave antes:   {antes}")
        print(f"clave después: {despues}")
        if ruta_fuente is not None:
            print(f"fuente:     {ruta_fuente} (misma permutación, verificada)")
        if resumen["clave_despues_degenerada"]:
            print("aviso: la clave sigue concentrada; probar otra semilla", file=sys.stderr)
        print(("(dry-run) " if args.dry_run else "") + f"escrito: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
