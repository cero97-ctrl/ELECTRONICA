#!/usr/bin/env python3
"""Pruebas de `execution/ventana_visibilidad.py`: ventana de ocultación.

Todo se verifica sin red y sin esperar: el reloj es un parámetro (`ahora`) y el
estado vive en un fichero temporal del propio test. Se comprueba lo que puede
fallar de verdad en producción:

  - que un minuto mal escrito se rechace en vez de interpretarse
  - que el vencimiento sea una función de `ahora` y no del reloj del sistema
  - que el borde (`vence <= ahora`) avise a la hora exacta, no un segundo tarde
  - que anotar/quitar no muten el estado recibido (dos llamadas no se pisan)
  - que un estado corrupto no tumbe el gateway
  - que el aviso no lleve token y sí lleve cómo volver a publicar
  - que re-publicar cancele la ventana (si no, el aviso mentiría)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ventana_visibilidad as W  # noqa: E402

ASERCIONES = 0


def ok(condicion, mensaje):
    global ASERCIONES
    ASERCIONES += 1
    if not condicion:
        raise AssertionError(mensaje)


# ── minutos_de: el parser no puede ser más permisivo que el vocabulario ──────
def test_minutos_validos():
    for texto, esperado in (("60", 60), ("1", 1), ("1440", 1440), (" 015 ", 15)):
        minutos, motivo = W.minutos_de(texto)
        ok(motivo == "", f"{texto!r} debería ser válido: {motivo}")
        ok(minutos == esperado, f"{texto!r} -> {minutos}, esperaba {esperado}")


def test_minutos_invalidos():
    # `int()` aceptaría `"+5"`, `"6_0"` y `"0x3c"`; el parser no, y esa
    # diferencia es el test. Los espacios de los extremos sí se toleran (el
    # token ya viene de un `split()`, así que no es relajación real).
    for texto in ("", " ", "0", "-5", "+5", "5.0", "6_0", "0x3c",
                  "abc", "1e3", "10 min", "٦٠"):
        minutos, motivo = W.minutos_de(texto)
        ok(minutos is None, f"{texto!r} no debería parsear como minutos")
        ok(motivo, f"{texto!r} rechazado sin motivo: el usuario no sabría qué corregir")


def test_minutos_fuera_de_rango():
    for texto in ("0", "1441", "99999"):
        minutos, motivo = W.minutos_de(texto)
        ok(minutos is None, f"{texto} debería estar fuera de rango")
        ok("rango" in motivo, f"{texto} debería decir que está fuera de rango: {motivo}")


# ── crear / anotar / quitar: funciones puras ────────────────────────────────
def ventana(minutos=60, ahora=1_000_000.0, clave="electronica"):
    return W.crear(
        clave=clave,
        repo="cero97-ctrl/ELECTRONICA",
        etiqueta="Repositorio ELECTRONICA (workspace)",
        chat_id=8671067338,
        minutos=minutos,
        ahora=ahora,
    )


def test_crear_calcula_el_vencimiento():
    v = ventana(minutos=60, ahora=1000.0)
    ok(v["vence"] == 1000.0 + 3600, f"vence={v['vence']}")
    ok(v["oculta_en"] == 1000.0, "oculta_en debe ser el instante recibido")
    ok(v["minutos"] == 60 and v["chat_id"] == 8671067338, "campos copiados")
    ok(v["clave"] == "electronica" and v["repo"].endswith("ELECTRONICA"), "identidad")


def test_crear_rechaza_minutos_imposibles():
    for minutos in (0, -1, W.MAX_MINUTOS + 1):
        try:
            ventana(minutos=minutos)
        except ValueError:
            ok(True, "ok")
        else:
            ok(False, f"crear() aceptó minutos={minutos}")


def test_anotar_no_muta_el_original():
    base = {"ventanas": {}}
    nuevo = W.anotar(base, ventana())
    ok(base == {"ventanas": {}}, f"el estado original cambió: {base}")
    ok("electronica" in nuevo["ventanas"], "la ventana nueva no se anotó")


def test_anotar_reemplaza_la_ventana_previa():
    primero = W.anotar({"ventanas": {}}, ventana(minutos=60, ahora=1000.0))
    segundo = W.anotar(primero, ventana(minutos=90, ahora=1000.0))
    ok(len(segundo["ventanas"]) == 1, "quedaron dos ventanas para la misma clave")
    ok(segundo["ventanas"]["electronica"]["minutos"] == 90, "no se reemplazó")
    # Y el primero sigue intacto: son estados independientes.
    ok(primero["ventanas"]["electronica"]["minutos"] == 60, "se mutó el estado previo")


def test_quitar_no_muta_y_es_idempotente():
    estado = W.anotar({"ventanas": {}}, ventana())
    vacio = W.quitar(estado, "electronica")
    ok(estado["ventanas"], "quitar() mutó el estado original")
    ok(vacio["ventanas"] == {}, "no se quitó la ventana")
    ok(W.quitar(vacio, "electronica")["ventanas"] == {}, "quitar dos veces falló")


def test_anotar_limpia_el_aviso_de_estado_ilegible():
    estado = {"ventanas": {}, "_problema": "estado ilegible"}
    ok("_problema" not in W.anotar(estado, ventana()), "sobrevive un _problema viejo")


# ── vencidas: el borde y el orden ───────────────────────────────────────────
def test_vencidas_respeta_el_borde():
    v = ventana(minutos=60, ahora=1000.0)  # vence en 4600
    estado = W.anotar({"ventanas": {}}, v)
    ok(W.vencidas(estado, 4599.9) == [], "avisó antes de tiempo")
    ok(len(W.vencidas(estado, 4600.0)) == 1, "a la hora exacta debe avisar")
    ok(len(W.vencidas(estado, 5000.0)) == 1, "después del plazo debe avisar")


def test_vencidas_ordena_por_vencimiento_y_clave():
    estado = W.anotar({"ventanas": {}}, ventana(clave="zeta", ahora=1000.0))
    estado = W.anotar(estado, ventana(clave="alfa", ahora=1000.0))
    estado = W.anotar(estado, ventana(clave="beta", ahora=500.0))
    claves = [v["clave"] for v in W.vencidas(estado, 10_000.0)]
    ok(claves == ["beta", "alfa", "zeta"], f"orden inestable: {claves}")


def test_vencidas_ignora_entradas_rotas():
    estado = {"ventanas": {"electronica": "no soy un dict", "ok": {"vence": 1}}}
    lista = W.vencidas(estado, 10.0)
    ok([v["clave"] if "clave" in v else "ok" for v in lista] == ["ok"], f"{lista}")


def test_vencidas_con_estado_vacio():
    ok(W.vencidas({}, 0) == [], "un estado vacío no puede tener vencidas")
    ok(W.vencidas({"ventanas": None}, 0) == [], "'ventanas' nulo se trata como vacío")


# ── debe_cancelar: re-publicar cancela la ventana ───────────────────────────
# ── ventana_de / minutos_restantes: lo que lee `/estado` ────────────────────
def test_ventana_de_devuelve_copia_o_none():
    estado = W.anotar({"ventanas": {}}, ventana())
    copia = W.ventana_de(estado, "electronica")
    assert copia["minutos"] == 60
    copia["minutos"] = 999  # mutar la copia no puede tocar el estado
    ok(estado["ventanas"]["electronica"]["minutos"] == 60, "ventana_de no copió")
    ok(W.ventana_de(estado, "no-existe") is None, "una clave ausente debe dar None")
    ok(W.ventana_de({"ventanas": {"x": "texto"}}, "x") is None, "lo no-dict es None")


def test_minutos_restantes_redondea_hacia_arriba():
    v = ventana(minutos=60, ahora=1000.0)  # vence en 4600
    ok(W.minutos_restantes(v, 1000.0) == 60, "recién abierta: 60 min")
    ok(W.minutos_restantes(v, 4570.0) == 1, "30 s restantes se dicen como 1 min")
    ok(W.minutos_restantes(v, 4539.0) == 2, "61 s restantes son 2 min")
    ok(W.minutos_restantes(v, 4600.0) == 0, "en el borde ya no queda nada")
    ok(W.minutos_restantes(v, 9999.0) == 0, "vencida no resta negativo")
    ok(W.minutos_restantes({}, 5.0) == 0, "sin `vence` no hay nada que restar")


def test_debe_cancelar():
    ok(W.debe_cancelar("confirmar", {"code": 0, "visibilidad": "public"}), "debería cancelar")
    ok(
        W.debe_cancelar("confirmar", {"code": 0, "visibilidad": "public", "cambios": False}),
        "ya público también cancela (no queda nada que avisar)",
    )
    ok(not W.debe_cancelar("confirmar", {"code": 5, "visibilidad": "public"}),
       "un fallo con visibilidad leída no es un cambio")
    ok(not W.debe_cancelar("confirmar", {"code": 0, "visibilidad": "private"}),
       "seguir privado no cancela nada")
    ok(not W.debe_cancelar("ocultar", {"code": 0, "visibilidad": "public"}),
       "ocultar no cancela")
    ok(not W.debe_cancelar("preparar", {"code": 0}), "el dry-run no toca la ventana")


# ── mensaje_recordatorio: sin token, con la salida ─────────────────────────
def test_mensaje_recordatorio():
    texto = W.mensaje_recordatorio(ventana(minutos=60, ahora=1000.0))
    ok("60 min" in texto, "no dice cuánto duró la ventana")
    ok("2026" not in texto or "UTC" in texto, "la fecha debe ir en UTC")
    ok("/publicar electronica" in texto, "no dice cómo volver a público")
    ok("/confirmar electronica <token>" in texto, "no menciona la confirmación")
    # La clave del diseño: el aviso no puede traer un token ya caducado.
    ok("<token>" in texto, "debe pedir el token, no traerlo")
    ok("404" in texto, "debe decir que sigue privado")
    ok("*" not in texto, "sin markdown: el gateway envía con parse_mode=None")


def test_mensaje_usa_etiqueta_o_repo():
    sin_etiqueta = {"clave": "x", "repo": "owner/repo", "minutos": 5, "vence": 0}
    ok("owner/repo" in W.mensaje_recordatorio(sin_etiqueta), "sin etiqueta debe caer al repo")


# ── persistencia: tolerante a fichero ausente y a JSON roto ────────────────
def test_cargar_fichero_ausente():
    with tempfile.TemporaryDirectory() as tmp:
        ok(W.cargar(Path(tmp) / "no-existe.json") == {"ventanas": {}}, "ausente no es vacío")


def test_cargar_json_corrupto_no_revienta():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        ruta.write_text('{"ventanas": {"a": ', encoding="utf-8")
        estado = W.cargar(ruta)
        ok(estado["ventanas"] == {}, "un JSON roto debe dar estado vacío")
        ok(estado.get("_problema"), "debe declarar el problema, no callarlo")


def test_cargar_formas_invalidas():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        for contenido in ("[]", '"texto"', '{"ventanas": 3}'):
            ruta.write_text(contenido, encoding="utf-8")
            estado = W.cargar(ruta)
            ok(estado["ventanas"] == {}, f"{contenido} debería dar ventanas vacías")
            ok(estado.get("_problema"), f"{contenido} debería declarar el problema")


def test_registrar_y_deshacer_ida_y_vuelta():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        v = W.registrar(
            clave="electronica",
            repo="cero97-ctrl/ELECTRONICA",
            etiqueta="Repositorio ELECTRONICA (workspace)",
            chat_id=42,
            minutos=60,
            ahora=1000.0,
            ruta=ruta,
        )
        ok(isinstance(v, dict) and v["vence"] == 4600.0, f"registrar devolvió {v}")
        releido = W.cargar(ruta)
        ok(releido["ventanas"]["electronica"]["chat_id"] == 42, "no persistió el chat")
        ok("_problema" not in json.loads(ruta.read_text(encoding="utf-8")),
           "el _problema no debe escribirse en disco")
        ok(W.descartar("electronica", ruta) is True, "descartar falló")
        ok(W.cargar(ruta)["ventanas"] == {}, "la ventana sobrevivió al descarte")
        ok(W.descartar("electronica", ruta) is True, "descartar dos veces debe ser idempotente")


def test_registrar_no_pisa_otras_claves():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        for clave in ("alfa", "beta"):
            W.registrar(clave, "o/r", "E", 1, 10, 1000.0, ruta=ruta)
        ok(set(W.cargar(ruta)["ventanas"]) == {"alfa", "beta"}, "se perdió una ventana")
        W.descartar("alfa", ruta)
        ok(set(W.cargar(ruta)["ventanas"]) == {"beta"}, "descartar borró de más")


def test_guardar_no_deja_temporales():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        ok(W.guardar(W.anotar({"ventanas": {}}, ventana()), ruta), "guardar falló")
        restos = [p.name for p in Path(tmp).iterdir() if p.name != "estado.json"]
        ok(restos == [], f"quedaron temporales: {restos}")


def test_guardar_en_ruta_imposible_devuelve_false():
    # Una ruta cuyo padre es un fichero: escribir no puede funcionar, pero
    # tampoco puede lanzar (el gateway seguiría vivo con el repo oculto).
    with tempfile.TemporaryDirectory() as tmp:
        padre = Path(tmp) / "soy-un-fichero"
        padre.write_text("x", encoding="utf-8")
        ok(W.guardar({"ventanas": {}}, padre / "hijo.json") is False, "debió devolver False")
        ok(
            W.registrar("k", "o/r", "E", 1, 10, 0.0, ruta=padre / "hijo.json") is None,
            "registrar debe devolver None si no pudo persistir",
        )


def main():
    pruebas = [valor for nombre, valor in sorted(globals().items()) if nombre.startswith("test_")]
    for prueba in pruebas:
        prueba()
    print(f"OK: {ASERCIONES} aserciones, {len(pruebas)} pruebas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
