#!/usr/bin/env python3
"""Lógica pura del libro de notas definitivas (sin red, sin I/O de proyecto).

La nota **preliminar** la calcula el Worker con los aciertos y vive en el acta.
La nota **definitiva** la decide el docente tras leer las justificaciones. Este
módulo es la única definición de ese segundo dato: el libro
`notas_definitivas_<cuestionario>.csv` es la fuente de verdad, y el acta lo
fusiona al generarse. Así, volver a descargar resultados no borra la decisión
docente.

Lo usan `execution/descargar_resultados.py` (fusiona) y
`execution/registrar_nota_definitiva.py` (registra), y lo prueban
`execution/test_notas_definitivas.py` sin tocar disco ni red.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from typing import Any, Iterable

# Misma regla que `normalizarCedula` del Worker y que el resto del acta: una
# sola definición en Python para que una nota no se pierda por `v 12.345.678`.
CEDULA_RE = re.compile(r"^([VEJ])?-?(\d{5,9})$")
RUTA_ARCHIVO = re.compile(r"resultados/(?P<cid>[a-z0-9_]{3,60})/grupo_(?P<grupo>\d{2})/")

COLUMNAS = ("cedula", "nota", "observaciones", "actualizado_en")
MAX_OBSERVACION = 500


def normalizar_cedula(valor: Any) -> str | None:
    """`v 12.345.678` -> `V-12345678`; cualquier otra cosa -> `None`."""
    if not isinstance(valor, str):
        return None
    texto = valor.strip().upper().replace(".", "").replace(" ", "")
    partes = CEDULA_RE.match(texto)
    if not partes:
        return None
    return (partes[1] or "V") + "-" + partes[2]


def normalizar_nota(valor: Any) -> float | None:
    """Nota en 0..10 con dos decimales; acepta coma o punto. `None` si no vale."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        numero = float(valor)
    elif isinstance(valor, str):
        texto = valor.strip().replace(",", ".")
        if not texto:
            return None
        try:
            numero = float(texto)
        except ValueError:
            return None
    else:
        return None
    if not (0.0 <= numero <= 10.0):
        return None
    return round(numero, 2)


def formatear_nota(valor: float) -> str:
    return f"{float(valor):.2f}"


def leer_ledger(texto: str) -> tuple[dict[str, dict], list[str]]:
    """Lee el libro de notas. Devuelve `(ledger, problemas)`.

    `ledger` va indexado por cédula normalizada. Una línea con cédula o nota
    inválida se reporta y se omite; nunca se inventa una nota. Una cédula
    repetida también es un problema: dos filas para el mismo alumno no tienen
    un ganador evidente.
    """
    ledger: dict[str, dict] = {}
    problemas: list[str] = []
    if not texto.strip():
        # Un libro que aún no existe es el estado normal antes de corregir; no
        # es un libro corrupto.
        return {}, []
    lector = csv.DictReader(io.StringIO(texto))
    campos = [c.strip() for c in (lector.fieldnames or []) if c is not None]
    if "cedula" not in campos or "nota" not in campos:
        return {}, ["el libro de notas no tiene las columnas `cedula` y `nota`"]
    for numero, fila in enumerate(lector, start=2):
        crudo_cedula = (fila.get("cedula") or "").strip()
        crudo_nota = (fila.get("nota") or "").strip()
        if not crudo_cedula and not crudo_nota:
            continue  # línea en blanco al final
        cedula = normalizar_cedula(crudo_cedula)
        if cedula is None:
            problemas.append(f"línea {numero}: cédula inválida {crudo_cedula!r}")
            continue
        nota = normalizar_nota(crudo_nota)
        if nota is None:
            problemas.append(f"línea {numero}: nota inválida {crudo_nota!r} para {cedula}")
            continue
        if cedula in ledger:
            problemas.append(f"línea {numero}: cédula repetida {cedula}")
            continue
        ledger[cedula] = {
            "cedula": cedula,
            "nota": nota,
            "observaciones": (fila.get("observaciones") or "").strip(),
            "actualizado_en": (fila.get("actualizado_en") or "").strip(),
        }
    return ledger, problemas


def texto_ledger(ledger: dict[str, dict]) -> str:
    """Serializa el libro con orden determinista (cédula ascendente)."""
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=COLUMNAS, lineterminator="\n")
    escritor.writeheader()
    for cedula in sorted(ledger):
        fila = ledger[cedula]
        escritor.writerow(
            {
                "cedula": cedula,
                "nota": formatear_nota(fila["nota"]),
                "observaciones": fila.get("observaciones", ""),
                "actualizado_en": fila.get("actualizado_en", ""),
            }
        )
    return salida.getvalue()


def leer_notas(texto: str) -> tuple[list[dict], list[str]]:
    """Lee un CSV de notas a registrar (`cedula,nota[,observaciones]`)."""
    notas: list[dict] = []
    problemas: list[str] = []
    lector = csv.DictReader(io.StringIO(texto))
    campos = [c.strip() for c in (lector.fieldnames or []) if c is not None]
    if "cedula" not in campos or "nota" not in campos:
        return [], ["el archivo de notas no tiene las columnas `cedula` y `nota`"]
    for numero, fila in enumerate(lector, start=2):
        crudo_cedula = (fila.get("cedula") or "").strip()
        crudo_nota = (fila.get("nota") or "").strip()
        if not crudo_cedula and not crudo_nota:
            continue
        notas.append(
            {
                "cedula": crudo_cedula,
                "nota": crudo_nota,
                "observaciones": (fila.get("observaciones") or "").strip(),
            }
        )
    return notas, problemas


def aplicar_notas(
    ledger: dict[str, dict],
    notas: Iterable[dict],
    *,
    cedulas_validas: set[str] | None = None,
    ahora: str | None = None,
) -> tuple[dict[str, dict], list[dict], list[str]]:
    """Valida TODAS las notas y solo entonces devuelve el libro nuevo.

    Es todo-o-nada a propósito: si una fila del lote es inválida, no se escribe
    ninguna. Un registro a medias dejaría al docente sin saber qué se guardó.

    `cedulas_validas` (las del acta) impide inventar una nota para una cédula
    que no existe. `ahora` se inyecta en las pruebas para que la salida sea
    reproducible.
    """
    aplicadas: list[dict] = []
    problemas: list[str] = []
    vistos: set[str] = set()
    for indice, nota in enumerate(notas, start=1):
        cedula = normalizar_cedula(str(nota.get("cedula") or ""))
        if cedula is None:
            problemas.append(f"fila {indice}: cédula inválida {nota.get('cedula')!r}")
            continue
        if cedula in vistos:
            problemas.append(f"fila {indice}: cédula repetida {cedula}")
            continue
        vistos.add(cedula)
        valor = normalizar_nota(nota.get("nota"))
        if valor is None:
            problemas.append(f"fila {indice}: nota inválida {nota.get('nota')!r} para {cedula}")
            continue
        if cedulas_validas is not None and cedula not in cedulas_validas:
            problemas.append(f"fila {indice}: {cedula} no está en el acta")
            continue
        observaciones = str(nota.get("observaciones") or "").strip()
        if len(observaciones) > MAX_OBSERVACION:
            problemas.append(
                f"fila {indice}: la observación de {cedula} supera "
                f"{MAX_OBSERVACION} caracteres"
            )
            continue
        aplicadas.append(
            {"cedula": cedula, "nota": valor, "observaciones": observaciones}
        )
    if problemas:
        return ledger, [], problemas

    momento = ahora or datetime.now(timezone.utc).isoformat(timespec="seconds")
    nuevo = {cedula: dict(fila) for cedula, fila in ledger.items()}
    for fila in aplicadas:
        nuevo[fila["cedula"]] = {
            "cedula": fila["cedula"],
            "nota": fila["nota"],
            "observaciones": fila["observaciones"],
            "actualizado_en": momento,
        }
    return nuevo, aplicadas, []


def cedulas_de_acta(texto: str) -> set[str]:
    """Cédulas normalizadas presentes en el acta (columna `cedula`)."""
    cedulas: set[str] = set()
    for fila in csv.DictReader(io.StringIO(texto)):
        cedula = normalizar_cedula((fila.get("cedula") or "").strip())
        if cedula is not None:
            cedulas.add(cedula)
    return cedulas


def cuestionario_de_acta(texto: str) -> str | None:
    """Deduce el id del cuestionario de la columna `archivo` del acta."""
    for fila in csv.DictReader(io.StringIO(texto)):
        m = RUTA_ARCHIVO.search(fila.get("archivo") or "")
        if m:
            return m.group("cid")
    return None


def fusionar(
    registros: list[dict], ledger: dict[str, dict]
) -> tuple[list[dict], list[str]]:
    """Copia el libro sobre las filas del acta. Devuelve `(registros, avisos)`.

    No muta la entrada: el acta se construye con filas nuevas para que una
    segunda fusión no acumule estado. Un libro con cédulas que no están en el
    acta se avisa: puede ser un acta de otra semana o una cédula mal escrita.
    """
    avisos: list[str] = []
    usadas: set[str] = set()
    salida: list[dict] = []
    for registro in registros:
        fila = dict(registro)
        cedula = normalizar_cedula(fila.get("cedula"))
        definitiva = ledger.get(cedula) if cedula else None
        if definitiva is None:
            fila["nota_definitiva"] = ""
            fila["observaciones"] = ""
        else:
            usadas.add(cedula)
            fila["nota_definitiva"] = formatear_nota(definitiva["nota"])
            fila["observaciones"] = definitiva.get("observaciones", "")
        salida.append(fila)
    sobrantes = sorted(set(ledger) - usadas)
    if sobrantes:
        avisos.append(
            "el libro de notas tiene cédulas que no están en el acta: "
            + ", ".join(sobrantes)
        )
    return salida, avisos
