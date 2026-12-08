#!/usr/bin/env python3
"""Pruebas de `execution/comparar_justificaciones.py` (capa 3 del cruce).

Fijan el contrato sin tocar la red: la comparación es de texto contra texto (no
por número de pregunta), nunca se compara a un alumno consigo mismo, los ítems
declarados como evidencia literal quedan fuera, el umbral es inclusivo, el orden
de salida es determinista, los caracteres que pdflatex no compone se traducen o
se cuentan (nunca se pierden en silencio) y el CSV cuadra con los pares
reportados.

Ejecutar: python3 execution/test_comparar_justificaciones.py
"""

from __future__ import annotations

import contextlib
import csv
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FALLOS: list[str] = []
PRUEBAS = 0


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if condicion:
        print(f"  ok   {nombre}")
    else:
        print(f"  FALLA {nombre}" + (f" -- {detalle}" if detalle else ""))
        FALLOS.append(nombre)


def cargar_modulo(ruta: Path, nombre: str):
    especificacion = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


comparar_mod = cargar_modulo(RAIZ / "execution" / "comparar_justificaciones.py", "comparar")
flujo_mod = cargar_modulo(RAIZ / "flujo_comparar_justificaciones.py", "flujo_comparar")

TEXTO = (
    "Elegí la opción A porque el procedimiento exige sellar el documento de "
    "autorización con su hash antes de ejecutar cualquier comando técnico."
)
OTRO = (
    "Considero que la respuesta correcta es A ya que el repositorio indica que "
    "la ventana del ataque debe registrarse y firmarse previo a la ejecución."
)


def entrega(
    *,
    cuestionario: str,
    cedula: str,
    rol: str,
    grupo: int,
    textos: dict[str, str],
    exentos=(),
    pegas: int = 0,
    duracion_s: int = 600,
    enunciados: dict[int, str] | None = None,
) -> dict:
    return {
        "cuestionario": cuestionario,
        "cedula": cedula,
        "rol": rol,
        "grupo": grupo,
        "nombre": f"Alumno {cedula}",
        "justificaciones": textos,
        "exentos": tuple(exentos),
        "pegas": pegas,
        "duracion_s": duracion_s,
        "enunciados": enunciados or {},
    }


# --------------------------------------------------------------------------- #
def test_normalizar_texto() -> None:
    print("\n[1] normalización")
    comprobar(
        "colapsa espacios y saltos de línea",
        comparar_mod.normalizar_texto("  hola \n\n  mundo\t ") == "hola mundo",
    )
    comprobar("None -> cadena vacía", comparar_mod.normalizar_texto(None) == "")
    comprobar(
        "no reordena ni cambia mayúsculas (misma regla que el acta)",
        comparar_mod.normalizar_texto("Alfa  Beta") == "Alfa Beta",
    )


def test_unidades() -> None:
    print("\n[2] aplanado de unidades")
    e1 = entrega(
        cuestionario="a",
        cedula="V-1",
        rol="Rojo",
        grupo=1,
        textos={"1": TEXTO, "2": "corta", "3": "x" * 60},
        exentos=(3,),
        enunciados={1: "Enunciado uno"},
    )
    unidades = comparar_mod.unidades_de([e1], min_caracteres=40)
    comprobar("solo entra la justificación válida", len(unidades) == 1, str(len(unidades)))
    comprobar("conserva el número de pregunta", unidades[0]["item"] == 1)
    comprobar("adjunta el enunciado", unidades[0]["enunciado"] == "Enunciado uno")
    comprobar("conserva la cédula", unidades[0]["cedula"] == "V-1")
    exentos = comparar_mod.unidades_de(
        [entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1,
                 textos={"3": "x" * 60}, exentos=(3,))],
        min_caracteres=40,
    )
    comprobar("el ítem de evidencia literal queda fuera", exentos == [])
    largo = comparar_mod.unidades_de(
        [entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1,
                 textos={"1": "y" * 39})],
        min_caracteres=40,
    )
    comprobar("39 caracteres < 40 quedan fuera", largo == [])


def test_cruce_y_ambito() -> None:
    print("\n[3] cruce y ámbito")
    a = entrega(cuestionario="cuestionario_rojo", cedula="V-1", rol="Rojo", grupo=1,
                textos={"1": TEXTO})
    b = entrega(cuestionario="cuestionario_azul", cedula="V-2", rol="Azul", grupo=2,
                textos={"7": TEXTO})
    resultado = comparar_mod.comparar([a, b])
    comprobar("detecta prosa idéntica entre roles", len(resultado["pares"]) == 1)
    par = resultado["pares"][0]
    comprobar("ratio 1.0", par["ratio"] == 1.0)
    comprobar("ámbito entre_grupos", par["ambito"] == "entre_grupos")
    comprobar("no alinea por número de pregunta (1 contra 7)",
              {par["a"]["item"], par["b"]["item"]} == {1, 7},
              str((par["a"]["item"], par["b"]["item"])))
    comprobar("cada lado pertenece a un rol distinto",
              par["a"]["rol"] != par["b"]["rol"])

    c = entrega(cuestionario="cuestionario_rojo", cedula="V-3", rol="Rojo", grupo=1,
                textos={"1": TEXTO})
    mismo = comparar_mod.comparar([a, c])
    comprobar("ámbito mismo_grupo dentro del mismo cuestionario",
              mismo["pares"][0]["ambito"] == "mismo_grupo")

    solo = comparar_mod.comparar([a, c], solo_entre_grupos=True)
    comprobar("--solo-entre-grupos ignora el par intramural", solo["pares"] == [])
    comprobar("--solo-entre-grupos tampoco lo cuenta como comparación",
              solo["comparaciones"] == 0)


def test_no_se_compara_consigo_mismo() -> None:
    print("\n[4] un alumno no se compara consigo mismo")
    a = entrega(cuestionario="c", cedula="V-1", rol="Rojo", grupo=1,
                textos={"1": TEXTO, "2": TEXTO})
    resultado = comparar_mod.comparar([a])
    comprobar("misma cédula: 0 pares", resultado["pares"] == [])
    comprobar("misma cédula: 0 comparaciones", resultado["comparaciones"] == 0)


def test_umbral() -> None:
    print("\n[5] umbral")
    a = entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1, textos={"1": TEXTO})
    b = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2, textos={"1": TEXTO})
    comprobar("inclusivo: ratio 1.0 con umbral 1.0 sí cuenta",
              len(comparar_mod.comparar([a, b], umbral=1.0)["pares"]) == 1)
    distinto = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2,
                       textos={"1": OTRO})
    resultado = comparar_mod.comparar([a, distinto], umbral=0.85)
    comprobar("textos distintos no alcanzan el umbral", resultado["pares"] == [])
    comprobar("pero sí quedan como cercanos (calibración)",
              len(resultado["cercanos"]) == 1)
    comprobar("los cercanos están por debajo del umbral",
              all(p["ratio"] < 0.85 for p in resultado["cercanos"]))
    sin_cercanos = comparar_mod.comparar([a, distinto], mostrar_cercanos=0)
    comprobar("--mostrar-cercanos 0 no reporta calibración",
              sin_cercanos["cercanos"] == [])


def test_cercanos_no_duplica_pares() -> None:
    print("\n[6] los cercanos no repiten un par ya marcado")
    a = entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1, textos={"1": TEXTO})
    b = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2, textos={"1": TEXTO})
    resultado = comparar_mod.comparar([a, b], umbral=0.85)
    comprobar("el par marcado no aparece en cercanos",
              all(p["ratio"] < 0.85 for p in resultado["cercanos"]))


def test_determinismo() -> None:
    print("\n[7] determinismo y orden")
    entregas = [
        entrega(cuestionario="a", cedula="V-3", rol="Rojo", grupo=1, textos={"1": TEXTO}),
        entrega(cuestionario="b", cedula="V-1", rol="Azul", grupo=2, textos={"1": TEXTO}),
        entrega(cuestionario="c", cedula="V-2", rol="Legal", grupo=4, textos={"1": TEXTO}),
    ]
    primera = comparar_mod.comparar(entregas, umbral=0.85)
    segunda = comparar_mod.comparar(list(reversed(entregas)), umbral=0.85)
    comprobar("mismo resultado con el mismo conjunto",
              json.dumps(primera, sort_keys=True) == json.dumps(segunda, sort_keys=True))
    cedulas = [(p["a"]["cedula"], p["b"]["cedula"]) for p in primera["pares"]]
    comprobar("orden estable por cédula con ratios iguales",
              cedulas == sorted(cedulas), str(cedulas))


def test_agrupar_por_estudiante() -> None:
    print("\n[8] resumen por pareja de alumnos")
    a = entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1,
                textos={"1": TEXTO, "2": TEXTO})
    b = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2,
                textos={"3": TEXTO, "4": TEXTO})
    resultado = comparar_mod.comparar([a, b], umbral=0.85)
    comprobar("4 pares de ítem", len(resultado["pares"]) == 4)
    comprobar("1 pareja de alumnos", len(resultado["por_estudiante"]) == 1)
    pareja = resultado["por_estudiante"][0]
    comprobar("ratio máximo 1.0", pareja["ratio_maximo"] == 1.0)
    comprobar("cuenta los 4 ítems", len(pareja["items"]) == 4)
    comprobar("guarda los dos alumnos", len(pareja["estudiantes"]) == 2)


def test_tex_seguro() -> None:
    print("\n[9] escapado de LaTeX")
    latex, perdidos = comparar_mod._tex_seguro("100% de Ω y ñandú")
    comprobar("escapa el tanto por ciento", r"100\% de" in latex, latex)
    comprobar("traduce Omega", r"$\Omega$" in latex, latex)
    comprobar("deja la eñe", "ñandú" in latex, latex)
    comprobar("no pierde nada conocido", perdidos == 0)
    _, perdidos = comparar_mod._tex_seguro("un copo de nieve ☃")
    comprobar("cuenta el carácter no representable", perdidos == 1)
    latex, _ = comparar_mod._tex_seguro("a_b & c")
    comprobar("escapa guion bajo y ampersand", r"a\_b \& c" in latex, latex)


def test_csv() -> None:
    print("\n[10] CSV")
    a = entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1, textos={"1": TEXTO})
    b = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2, textos={"1": TEXTO})
    resultado = comparar_mod.comparar([a, b], umbral=0.85)
    texto = comparar_mod.csv_texto(resultado["pares"])
    filas = list(csv.reader(io.StringIO(texto)))
    comprobar("cabecera + una fila", len(filas) == 2, str(len(filas)))
    comprobar("cabecera con el ámbito", filas[0][0] == "ambito")
    comprobar("la coma del texto sobrevive al CSV", filas[1][-1] == TEXTO)
    vacio = comparar_mod.csv_texto([])
    comprobar("sin pares: solo cabecera", len(list(csv.reader(io.StringIO(vacio)))) == 1)


def test_latex() -> None:
    print("\n[11] informe LaTeX")
    a = entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1, textos={"1": TEXTO})
    b = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2, textos={"1": TEXTO})
    roles = [
        {
            "etiqueta": "Rol Rojo",
            "entregas": 1,
            "cuestionario": "a",
            "curso": "CYBERSEGURIDAD",
        }
    ]
    resultado = comparar_mod.comparar([a, b], umbral=0.85)
    latex, perdidos = comparar_mod.latex_informe(
        roles,
        [a, b],
        resultado,
        titulo="Prueba",
        curso="CYBERSEGURIDAD",
        fecha="2026-12-07",
    )
    comprobar("documento completo", "\\end{document}" in latex)
    comprobar("banner de la casa", "COMPARACIÓN CRUZADA" in latex)
    comprobar("declara el ámbito fuerte", "entre grupos distintos" in latex)
    comprobar("incluye las dos justificaciones",
              latex.count("procedimiento exige sellar") == 2)
    comprobar("declara que no decide", "El veredicto es del docente" in latex)
    comprobar("sin caracteres perdidos", perdidos == 0)
    # El mismo nombre impreso que en las actas (constante compartida): dos
    # vocabularios para el mismo número es la divergencia silenciosa de siempre.
    comprobar("la columna de pegados usa el nombre compartido",
              comparar_mod.dr.ETIQUETA_PEGAS in latex
              and r"\textbf{Pegas}" not in latex)
    # S02: con `{llllrrr}` el ancho lo fijaba la celda más larga y la tabla se
    # salía del margen (Overfull de 20,75 pt). Rol y Nombre deben ser `p{}`.
    comprobar("la tabla de entregas no usa columnas de ancho libre para texto",
              r"\begin{tabular}{llllrrr}" not in latex
              and "p{3.1cm}" in latex
              and "p{4.3cm}" in latex,
              latex[latex.find("Entregas comparadas"):][:400])

    resultado_vacio = comparar_mod.comparar([a], umbral=0.85)
    latex_vacio, _ = comparar_mod.latex_informe(
        roles, [a], resultado_vacio, titulo="Prueba", curso="C", fecha="2026-12-07"
    )
    comprobar("sin pares lo dice", "Sin coincidencias" in latex_vacio)
    comprobar("sin pares no inventa bloques", "Similitud" not in latex_vacio)


def test_latex_recorta_pares() -> None:
    print("\n[12] el PDF se puede recortar")
    a = entrega(cuestionario="a", cedula="V-1", rol="Rojo", grupo=1,
                textos={"1": TEXTO, "2": TEXTO, "3": TEXTO})
    b = entrega(cuestionario="b", cedula="V-2", rol="Azul", grupo=2,
                textos={"1": TEXTO, "2": TEXTO, "3": TEXTO})
    roles = [{"etiqueta": "R", "entregas": 1, "cuestionario": "a", "curso": "C"}]
    resultado = comparar_mod.comparar([a, b], umbral=0.85)
    latex, _ = comparar_mod.latex_informe(
        roles, [a, b], resultado, titulo="T", curso="C", fecha="2026-12-07", max_pares=2
    )
    comprobar("3 pares medidos", len(resultado["pares"]) == 9, str(len(resultado["pares"])))
    comprobar("solo 2 bloques en el PDF", latex.count("Similitud 100") == 2)
    comprobar("avisa que hay más y remite al CSV", "los lleva todos" in latex)


def test_salida_por_defecto() -> None:
    print("\n[13] carpeta de salida convencional")
    ruta = comparar_mod._salida_por_defecto(
        [{"curso": "CYBERSEGURIDAD", "semana": 3}]
    )
    comprobar("usa la carpeta SEMANA_NN del curso",
              ruta == RAIZ / "cursos" / "CYBERSEGURIDAD" / "evaluaciones"
              / "resultados" / "SEMANA_03", str(ruta))
    ruta = comparar_mod._salida_por_defecto([{"curso": "X", "semana": None}])
    comprobar("sin semana cae en .tmp", ruta == RAIZ / ".tmp" / "comparacion_cruzada")


def test_check_cli() -> None:
    print("\n[14] CLI --check con las fuentes reales (sin red)")
    fuentes = sorted(
        (RAIZ / "cursos" / "CYBERSEGURIDAD" / "evaluaciones" / "web" / "SEMANA_03"
         / "fuentes").glob("ROL_*_CUESTIONARIO_S3.md")
    )
    fuentes = [f for f in fuentes if not f.stem.endswith("_respuestas")]
    comprobar("hay 4 fuentes de rol", len(fuentes) == 4, str(len(fuentes)))
    cmd = [sys.executable, str(RAIZ / "execution" / "comparar_justificaciones.py"),
           "--check", "--json"]
    for fuente in fuentes:
        cmd.extend(["--fuente", str(fuente)])
    proc = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=120)
    comprobar("--check devuelve 0", proc.returncode == 0, proc.stderr[-300:])
    datos = json.loads(proc.stdout)
    comprobar("reporta los 4 roles", len(datos["roles"]) == 4)
    comprobar("los 4 son cuestionarios distintos",
              len({r["cuestionario"] for r in datos["roles"]}) == 4)
    comprobar("cada rol exige las 10 justificaciones",
              all(len(r["items"]) == 10 for r in datos["roles"]))


def test_cli_validaciones() -> None:
    print("\n[15] CLI: entradas inválidas fallan antes de tocar la red")
    fuente = (RAIZ / "cursos" / "CYBERSEGURIDAD" / "evaluaciones" / "web"
              / "SEMANA_03" / "fuentes" / "ROL_ROJO_CUESTIONARIO_S3.md")

    def correr(*extra: str) -> subprocess.CompletedProcess:
        cmd = [sys.executable, str(RAIZ / "execution" / "comparar_justificaciones.py"),
               "--check", "--json", "--fuente", str(fuente), *extra]
        return subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=120)

    proc = correr("--umbral", "1.5")
    comprobar("umbral fuera de (0,1] -> 3", proc.returncode == 3, str(proc.returncode))
    proc = correr("--umbral", "0")
    comprobar("umbral 0 -> 3", proc.returncode == 3)
    proc = correr("--min-caracteres", "0")
    comprobar("min-caracteres 0 -> 3", proc.returncode == 3)
    proc = correr("--mostrar-cercanos", "-1")
    comprobar("mostrar-cercanos negativo -> 3", proc.returncode == 3)
    proc = correr("--respuestas", str(fuente))
    comprobar(
        "--respuestas sin pareja de --fuente -> 3",
        proc.returncode == 3,
        str(proc.returncode),
    )
    proc = correr()
    datos = json.loads(proc.stdout)
    comprobar("--check no descarga", "no se descargó nada" in datos.get("message", ""))


def test_verificacion_capa2() -> None:
    print("\n[16] capa 2: la verificación no se cree el resumen")
    problemas = flujo_mod._verificar({"pares": 0}, sin_pdf=True, check=False)
    comprobar("sin comparaciones reportadas, falla",
              any("comparaciones" in p for p in problemas), str(problemas))
    problemas = flujo_mod._verificar(
        {"pares": 0, "comparaciones": 0, "unidades": 5}, sin_pdf=True, check=False
    )
    comprobar("unidades sin comparaciones es incoherente",
              any("0 comparaciones" in p for p in problemas), str(problemas))
    problemas = flujo_mod._verificar(
        {"pares": 9, "comparaciones": 3, "unidades": 5}, sin_pdf=True, check=False
    )
    comprobar("más pares que comparaciones es imposible",
              any("no puede superar" in p for p in problemas), str(problemas))
    problemas = flujo_mod._verificar({"roles": []}, sin_pdf=True, check=True)
    comprobar("--check sin roles falla", any("no reportó roles" in p for p in problemas))
    comprobar(
        "los códigos de la capa 2 están documentados",
        set(flujo_mod.DIAGNOSTICO) == {0, 1, 3, 4, 5},
    )


def test_csv_cuadra() -> None:
    print("\n[17] la capa 2 exige que el CSV cuadre con los pares")
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        csv_path = base / "c.csv"
        tex_path = base / "c.tex"
        csv_path.write_text("ambito,ratio\n", encoding="utf-8")
        tex_path.write_text("x" * 600 + "\\end{document}", encoding="utf-8")
        resultado = {
            "pares": 2,
            "comparaciones": 10,
            "unidades": 5,
            "csv": str(csv_path),
            "tex": str(tex_path),
        }
        problemas = flujo_mod._verificar(resultado, sin_pdf=True, check=False)
        comprobar("CSV con menos filas que pares -> problema",
                  any("0 fila(s)" in p for p in problemas), str(problemas))
        csv_path.write_text("ambito,ratio\na,1\nb,1\n", encoding="utf-8")
        problemas = flujo_mod._verificar(resultado, sin_pdf=True, check=False)
        comprobar("CSV cuadrado -> sin problemas", problemas == [], str(problemas))
        tex_path.write_text("x" * 600, encoding="utf-8")
        problemas = flujo_mod._verificar(resultado, sin_pdf=True, check=False)
        comprobar("tex truncado -> problema", any("truncado" in p for p in problemas))


def main() -> int:
    print("Pruebas de execution/comparar_justificaciones.py")
    test_normalizar_texto()
    test_unidades()
    test_cruce_y_ambito()
    test_no_se_compara_consigo_mismo()
    test_umbral()
    test_cercanos_no_duplica_pares()
    test_determinismo()
    test_agrupar_por_estudiante()
    test_tex_seguro()
    test_csv()
    test_latex()
    test_latex_recorta_pares()
    test_salida_por_defecto()
    test_check_cli()
    test_cli_validaciones()
    test_verificacion_capa2()
    test_csv_cuadra()
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS:")
        for fallo in FALLOS:
            print(f"  - {fallo}")
        return 1
    print("Sin fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
