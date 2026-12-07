#!/usr/bin/env python3
"""Pruebas de `execution/reloj_sistema.py`: la sonda de reloj de confianza.

Sin red y sin subprocesos reales: `_ejecutar` se inyecta. Lo que se verifica es
la clasificación (los TRES estados: sincronizado / no sincronizado / no se pudo
preguntar), porque es la sonda la que decide si el cierre automático puede
dispararse. Un `no` leído como `yes` reintroduce el fallo de S03; un fallo del
subproceso que se propaga tumba el bucle del gateway.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reloj_sistema as R  # noqa: E402

ASERCIONES = 0


def ok(condicion, mensaje):
    global ASERCIONES
    ASERCIONES += 1
    if not condicion:
        raise AssertionError(mensaje)


# ── interpretar_salida: yes/no y nada más ───────────────────────────────────
def test_yes_en_mayusculas_y_con_salto():
    for salida in ("yes", "yes\n", "YES", " Yes "):
        valor, motivo = R.interpretar_salida(salida)
        ok(valor is True, f"{salida!r} debe ser True, dio {valor}")
        ok(motivo == "", f"{salida!r} no debería traer motivo: {motivo}")


def test_no_es_false_con_motivo():
    valor, motivo = R.interpretar_salida("no\n")
    ok(valor is False, "no -> False")
    ok(motivo, "un False sin motivo dejaría el aviso mudo")


def test_cualquier_otra_cosa_es_desconocido_no_yes():
    # El fallo caro es interpretar una respuesta inesperada como «fiable».
    for salida in ("maybe", "", "   ", "y", "n", "0", "1", "true", "NTPSynchronized=yes"):
        valor, motivo = R.interpretar_salida(salida)
        ok(valor is None, f"{salida!r} debe ser None (no se pudo preguntar)")
        ok(motivo, f"{salida!r} rechazado sin motivo")
    # Nota: la salida SIN --value (`NTPSynchronized=yes`) es None a propósito:
    # si el flag desaparece de systemd, hay que enterarse, no adivinar.


# ── estado_reloj: con el ejecutor inyectado ─────────────────────────────────
def test_estado_reloj_sincronizado():
    estado = R.estado_reloj(ejecutar=lambda cmd: (0, "yes\n"))
    ok(estado["sincronizado"] is True, f"debe ser True: {estado}")
    ok(estado["motivo"] == "", "sin motivo cuando hay confirmación")


def test_estado_reloj_no_sincronizado():
    estado = R.estado_reloj(ejecutar=lambda cmd: (0, "no"))
    ok(estado["sincronizado"] is False, "no -> False")
    ok(estado["motivo"], "debe explicar por qué no es de fiar")


def test_estado_reloj_comando_ausente():
    estado = R.estado_reloj(
        ejecutar=lambda cmd: (127, "timedatectl: orden no encontrada")
    )
    ok(estado["sincronizado"] is None, "sin comando -> desconocido, nunca fiable")
    ok("no pude consultar" in estado["motivo"], f"motivo legible: {estado['motivo']}")


def test_estado_reloj_salida_basura_con_codigo_cero():
    estado = R.estado_reloj(ejecutar=lambda cmd: (0, "sorpresa"))
    ok(estado["sincronizado"] is None, "salida inesperada -> desconocido")
    ok("inesperada" in estado["motivo"], "el motivo debe citar la salida")


def test_estado_reloj_sonda_que_lanza_no_propaga():
    def lanzador(cmd):
        raise RuntimeError("boom")

    estado = R.estado_reloj(ejecutar=lanzador)
    ok(estado["sincronizado"] is None, "una sonda que lanza es 'desconocido'")
    ok("lanzó" in estado["motivo"], f"motivo: {estado['motivo']}")


def test_el_comando_es_la_propiedad_correcta():
    ok("timedatectl" in R.COMANDO, "debe consultar timedatectl")
    ok("NTPSynchronized" in R.COMANDO, "la propiedad es NTPSynchronized")
    ok("--value" in R.COMANDO, "--value para obtener yes/no pelado")


# ── reloj_fiable: la forma que consume ventana_visibilidad ──────────────────
def test_reloj_fiable_true_solo_con_confirmacion():
    fiable, motivo = R.reloj_fiable(ejecutar=lambda cmd: (0, "yes"))
    ok(fiable is True and motivo == "", f"yes -> fiable: {(fiable, motivo)}")


def test_reloj_fiable_false_en_los_dos_casos_dudosos():
    fiable, motivo = R.reloj_fiable(ejecutar=lambda cmd: (0, "no"))
    ok(fiable is False and motivo, "no -> no fiable con motivo")
    fiable2, motivo2 = R.reloj_fiable(ejecutar=lambda cmd: (9, ""))
    ok(fiable2 is False and motivo2, "desconocido -> no fiable con motivo")


# ── main(): códigos de salida ────────────────────────────────────────────────
def test_main_codigos_de_salida():
    original = R._ejecutar
    try:
        R._ejecutar = lambda cmd: (0, "yes")
        ok(R.main(["--silencioso"]) == 0, "yes -> 0")
        R._ejecutar = lambda cmd: (0, "no")
        ok(R.main(["--silencioso"]) == 1, "no -> 1")
        R._ejecutar = lambda cmd: (127, "")
        ok(R.main(["--silencioso"]) == 2, "desconocido -> 2")
    finally:
        R._ejecutar = original


def main():
    pruebas = [valor for nombre, valor in sorted(globals().items()) if nombre.startswith("test_")]
    for prueba in pruebas:
        prueba()
    print(f"{ASERCIONES}/{ASERCIONES} aserciones OK")
    print("Sin fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
