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
  - cierre automático: una fecha sin zona se rechaza (ambigüedad de 4 h), el
    despliegue de varios grupos se fusiona en la envolvente, ocultar se ejecuta
    en el borde exacto, un fallo reintenta hasta 3 veces y se rinde avisando
    con todas las letras, y una ventana que cerró sin ocultarse caduca en vez de
    quedarse escondida en el estado
  - guardián del reloj: con un reloj no confirmado el cierre se aplaza (aviso
    único, ancla persistida), se rinde y ejecuta igual tras TOLERANCIA_RELOJ,
    una «caducada» no se borra (un reloj adelantado la falsifica), un salto
    atrás de NTP reancla en vez de esperar para siempre, una sonda que lanza no
    tumba el bucle, y sin sonda el comportamiento es el histórico
"""

from __future__ import annotations

import datetime as dt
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
    ok("Caracas" in texto, "la hora debe ir en la zona del operador, no en UTC")
    ok("UTC" not in texto, "el operador lee desde el celular: nada de UTC")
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
VACIO = {"ventanas": {}, "programadas": {}}


def test_cargar_fichero_ausente():
    with tempfile.TemporaryDirectory() as tmp:
        ok(W.cargar(Path(tmp) / "no-existe.json") == VACIO, "ausente no es vacío")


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
        for contenido in ("[]", '"texto"', '{"ventanas": 3}', '{"programadas": 3}'):
            ruta.write_text(contenido, encoding="utf-8")
            estado = W.cargar(ruta)
            ok(estado["ventanas"] == {}, f"{contenido} debería dar ventanas vacías")
            ok(estado["programadas"] == {}, f"{contenido} debería dar programadas vacías")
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


# ── cierre automático: instante_de / programar ──────────────────────────────
def programada(clave="electronica", inicio="2026-12-07T13:45:00Z",
               fin="2026-12-07T14:50:00Z", ahora=1_765_000_000.0, env=""):
    datos, motivo = W.programar(
        clave, "cero97-ctrl/ELECTRONICA",
        "Repositorio ELECTRONICA (workspace)", inicio, fin, ahora=ahora, env=env,
    )
    assert motivo == "", motivo
    return datos


def test_instante_de_acepta_zona():
    esperado = dt.datetime(2026, 12, 7, 13, 45, tzinfo=dt.timezone.utc).timestamp()
    epoch, motivo = W.instante_de("2026-12-07T13:45:00Z")
    ok(motivo == "" and epoch == esperado, f"Z debe parsear: {epoch} != {esperado}")
    # La misma hora con offset explícito es el mismo instante.
    epoch2, _ = W.instante_de("2026-12-07T09:45:00-04:00")
    ok(epoch == epoch2, "Z y -04:00 equivalentes deben dar el mismo epoch")
    ok(W.instante_de("2026-12-07T13:45:00z")[0] == epoch, "z minúscula también")


def test_instante_de_rechaza_sin_zona():
    # El Worker interpreta la fecha en su zona y el equipo en la suya: sin zona
    # declarada, la hora de ocultar y la del examen no tienen por qué coincidir.
    for texto in ("2026-12-07T09:45:00", "2026-12-07 09:45", "hoy a las 9"):
        epoch, motivo = W.instante_de(texto)
        ok(epoch is None, f"{texto!r} no debería parsear")
        ok(motivo, f"{texto!r} rechazado sin motivo")


def test_instante_de_rechaza_basura():
    for texto in ("", "   ", "2026-13-45T99:99:99Z", "1999-01-01T00:00:00Z"):
        epoch, motivo = W.instante_de(texto)
        ok(epoch is None and motivo, f"{texto!r} debe rechazarse con motivo")


def test_programar_calcula_el_margen():
    p = programada()
    inicio, _ = W.instante_de("2026-12-07T13:45:00Z")
    fin, _ = W.instante_de("2026-12-07T14:50:00Z")
    ok(p["ocultar_en"] == inicio - W.MARGEN_ANTES * 60, "el margen no se restó del inicio")
    ok(p["inicio"] == inicio and p["fin"] == fin, "la ventana debe quedar íntegra")
    ok(p["intentos"] == 0, "debe empezar sin intentos consumidos")


def test_programar_rechaza_ventanas_rotas():
    # fin <= inicio: el Worker dejaría la entrega cerrada todo el tiempo.
    datos, motivo = W.programar(
        "electronica", "o/r", "E", "2026-12-07T14:50:00Z", "2026-12-07T13:45:00Z",
        ahora=1_765_000_000.0,
    )
    ok(datos is None and "posterior" in motivo, f"fin<inicio debe rechazarse: {motivo}")
    # Ventana ya terminada: ocultar a toro pasado no protege nada.
    datos, motivo = W.programar(
        "electronica", "o/r", "E", "2020-01-01T00:00:00Z", "2020-01-01T01:00:00Z",
        ahora=1_765_000_000.0,
    )
    ok(datos is None and "terminó" in motivo, f"ventana vieja debe rechazarse: {motivo}")


# ── anotar_programada: la envolvente de varios grupos ───────────────────────
def test_anotar_programada_fusiona_la_envolvente():
    # Cuatro grupos = cuatro despliegues con ventanas casi iguales. Quedarse
    # con la última dejaría fuera al grupo que empieza antes: se fusiona.
    temprano = programada(inicio="2026-12-07T13:45:00Z", fin="2026-12-07T14:50:00Z", env="base")
    tarde = programada(inicio="2026-12-07T14:00:00Z", fin="2026-12-07T15:05:00Z", env="azul")
    ini_t, _ = W.instante_de("2026-12-07T13:45:00Z")
    fin_t, _ = W.instante_de("2026-12-07T15:05:00Z")
    estado = W.anotar_programada({"ventanas": {}, "programadas": {}}, temprano, 1_765_000_000.0)
    estado = W.anotar_programada(estado, tarde, 1_765_000_000.0)
    ok(len(estado["programadas"]) == 1, "debe quedar UNA programada por clave")
    fusionada = estado["programadas"]["electronica"]
    ok(fusionada["inicio"] == ini_t, "el inicio debe ser el mínimo")
    ok(fusionada["fin"] == fin_t, "el fin debe ser el máximo")
    ok(fusionada["ocultar_en"] == ini_t - W.MARGEN_ANTES * 60, "ocultar_en sigue al mínimo")
    ok(fusionada["intentos"] == 0, "la fusión reinicia los intentos")


def test_anotar_programada_no_fusiona_otros_dias():
    hoy = programada()
    manana = programada(inicio="2026-12-08T13:45:00Z", fin="2026-12-08T14:50:00Z")
    estado = W.anotar_programada(VACIO, hoy, 1_765_000_000.0)
    estado = W.anotar_programada(estado, manana, 1_765_000_000.0)
    # Fusionar alargaría la clausura un día entero sin motivo: la nueva gana.
    ok(estado["programadas"]["electronica"]["fin"] == manana["fin"], "otra jornada sustituye")


def test_anotar_programada_no_fusiona_ventana_cerrada():
    # La previa ya cerró (fin <= ahora): no se alarga, la nueva la sustituye.
    # `ahora` va justo después del fin de la vieja y antes del inicio de la nueva.
    ahora = dt.datetime(2026, 12, 6, 15, 0, tzinfo=dt.timezone.utc).timestamp()
    vieja_ini = dt.datetime(2026, 12, 6, 13, 45, tzinfo=dt.timezone.utc).timestamp()
    vieja_fin = dt.datetime(2026, 12, 6, 14, 50, tzinfo=dt.timezone.utc).timestamp()
    vieja = dict(programada(), inicio=vieja_ini, fin=vieja_fin, ocultar_en=vieja_ini - 600)
    nueva = programada(inicio="2026-12-07T13:45:00Z", fin="2026-12-07T14:50:00Z", ahora=ahora)
    ok(nueva["fin"] > ahora, "la nueva debe seguir vigente para que el test tenga sentido")
    estado = W.anotar_programada(VACIO, vieja, ahora)
    estado = W.anotar_programada(estado, nueva, ahora)
    ok(estado["programadas"]["electronica"]["inicio"] == nueva["inicio"],
       "una ventana cerrada no debe fusionarse con la nueva")


# ── debidas / caducadas: los bordes del disparo ─────────────────────────────
def estado_con(p):
    return {"ventanas": {}, "programadas": {p["clave"]: p}}


def test_debidas_respeta_el_borde():
    p = programada()
    estado = estado_con(p)
    ok(W.debidas(estado, p["ocultar_en"] - 0.1) == [], "disparó antes de tiempo")
    ok(len(W.debidas(estado, p["ocultar_en"])) == 1, "en el borde exacto debe disparar")
    ok(len(W.debidas(estado, p["fin"] - 1)) == 1, "toda la ventana abierta es debida")
    ok(W.debidas(estado, p["fin"]) == [], "tras el cierre ya no: es caducada")


def test_debidas_ignora_entradas_rotas_y_ordena():
    roto = {"ventanas": {}, "programadas": {
        "x": "no soy un dict", "y": {"ocultar_en": "abc"},
        "alfa": {"clave": "alfa", "ocultar_en": 200.0, "fin": 900.0},
        "beta": {"clave": "beta", "ocultar_en": 100.0, "fin": 900.0},
    }}
    claves = [d["clave"] for d in W.debidas(roto, 500.0)]
    ok(claves == ["beta", "alfa"], f"debe ordenar por ocultar_en y clave: {claves}")
    ok(W.debidas(VACIO, 0) == [] and W.debidas({}, 0) == [], "vacíos sin error")


def test_caducadas():
    p = programada()
    estado = estado_con(p)
    ok(W.caducadas(estado, p["fin"] - 1) == [], "antes del cierre no está caducada")
    ok(len(W.caducadas(estado, p["fin"])) == 1, "en el borde ya caducó")
    ok(W.caducadas(VACIO, 0) == [], "vacío sin error")


# ── ocultar_si_toca: la máquina completa, con efectos inyectados ────────────
class Registro:
    """Captura los efectos para verificarlos sin red ni subprocesos."""

    def __init__(self, resultado=None, visibilidad="public"):
        self.ocultar_llamadas = []
        self.avisos = []
        self.resultado = resultado if resultado is not None else {"code": 0}
        self.visibilidad = visibilidad

    def ocultar(self, p):
        self.ocultar_llamadas.append(dict(p))
        return dict(self.resultado)

    def consultar(self, repo):
        return {"visibilidad": self.visibilidad}

    def avisar(self, chat_id, texto, parse_mode=None):
        ok(parse_mode is None, "los avisos van en texto plano")
        self.avisos.append(texto)


def test_ocultar_si_toca_flujo_completo():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro()
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen["ocultados"] == 1, f"debe ocultar una: {resumen}")
        ok(len(r.ocultar_llamadas) == 1, "el ocultador debe llamarse exactamente una vez")
        ok(r.ocultar_llamadas[0]["repo"] == "cero97-ctrl/ELECTRONICA", "repo recibido")
        estado = W.cargar(ruta)
        ok(estado["programadas"] == {}, "la programada debe consumirse")
        # Se convierte en una ventana normal: el recordatorio de re-publicar
        # sale por el mismo camino que el del /ocultar manual.
        v = W.ventana_de(estado, "electronica")
        ok(v is not None and v["vence"] == p["fin"], "el recordatorio debe vencer al fin")
        ok(v["chat_id"] == 42, "el aviso debe ir al chat del operador")
        ok(len(r.avisos) == 1 and "Oculté automáticamente" in r.avisos[0], "debe confirmar")
        ok("/publicar electronica" in r.avisos[0], "la confirmación dice cómo reabrir")
        ok("*" not in r.avisos[0] and "`" not in r.avisos[0], "sin markdown")
        # Idempotencia: un segundo ciclo con el estado ya consumido no hace nada.
        r2 = Registro()
        resumen2 = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r2.ocultar, consultar=r2.consultar,
            avisar=r2.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen2["ocultados"] == 0 and r2.ocultar_llamadas == [],
           "un segundo ciclo no puede volver a ocultar")


def test_ocultar_si_toca_repo_ya_privado():
    # Alguien lo ocultó a mano antes: no se llama al ocultador, pero el
    # recordatorio de re-publicar SÍ se arma (el repo está privado y hay que
    # avisar al final de la prueba igual).
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro(visibilidad="private")
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen["ocultados"] == 1, "ya privado cuenta como ocultado")
        ok(r.ocultar_llamadas == [], "no debe llamar al ocultador si ya es privado")
        ok(W.ventana_de(W.cargar(ruta), "electronica") is not None,
           "el recordatorio debe armarse aunque ya estuviera privado")


def test_ocultar_si_toca_reintenta_y_se_rinde():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro(resultado={"code": 4, "message": "gh devolvió 401"})
        for intento in range(1, W.MAX_INTENTOS + 1):
            resumen = W.ocultar_si_toca(
                p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
                avisar=r.avisar, chat_id=42, ruta=ruta,
            )
            if intento < W.MAX_INTENTOS:
                ok(resumen["fallos"] == 0, f"intento {intento}: aún no debe rendirse")
                ok(f"intento {intento} de {W.MAX_INTENTOS}" in r.avisos[-1],
                   "el aviso debe decir en qué intento va")
                guardada = W.programada_de(W.cargar(ruta), "electronica")
                ok(guardada is not None and guardada["intentos"] == intento,
                   "el contador de intentos debe persistir entre ciclos")
        ok(resumen["fallos"] == 1, "al tercer fallo debe rendirse")
        ok(W.programada_de(W.cargar(ruta), "electronica") is None,
           "rendida: la programada debe borrarse (si no, avisa cada 30 s para siempre)")
        ok("SIGUE EN PUBLIC" in r.avisos[-1], "el último aviso debe gritar")
        ok("/ocultar electronica" in r.avisos[-1], "y dar la salida manual")
        ok(len(r.ocultar_llamadas) == W.MAX_INTENTOS, "presupuesto de reintentos: máx 3")


def test_ocultar_si_toca_caducada_avisa_y_borra():
    # El equipo estuvo apagado toda la prueba: no oculta a toro pasado, pero
    # TAMPOCO se calla — el operador tiene que saber que el repo estuvo público.
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro()
        resumen = W.ocultar_si_toca(
            p["fin"] + 1, ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen["caducadas"] == 1 and resumen["ocultados"] == 0, f"{resumen}")
        ok(r.ocultar_llamadas == [], "una ventana cerrada no se oculta a toro pasado")
        ok(len(r.avisos) == 1 and "No llegué a ocultar" in r.avisos[0], "debe avisar")
        ok(W.cargar(ruta)["programadas"] == {}, "y borrarla del estado")


def test_ocultar_si_toca_ventana_sin_recordatorio_posible():
    # Una ventana más larga que MAX_MINUTOS: se oculta igual, pero no se puede
    # armar el recordatorio (crear() lo rechazaría) y el aviso LO DICE en vez de
    # prometer algo que no existe.
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada(inicio="2026-12-07T13:45:00Z", fin="2026-12-09T14:50:00Z")
        W.guardar(estado_con(p), ruta)
        r = Registro()
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen["ocultados"] == 1, "ocultar no depende del recordatorio")
        ok(W.ventana_de(W.cargar(ruta), "electronica") is None, "sin ventana: no cabía")
        ok("No pude guardar el recordatorio" in r.avisos[0],
           "debe confesar que no habrá aviso, no prometerlo")


def test_ocultar_si_toca_avisar_que_revienta_no_rompe_nada():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)

        def avisar_malo(chat_id, texto, parse_mode=None):
            raise RuntimeError("Telegram caído")

        r = Registro()
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=avisar_malo, chat_id=42, ruta=ruta,
        )
        # El ocultamiento YA ocurrió y se persistió: perder el aviso no lo deshace.
        ok(resumen["ocultados"] == 1, "el cierre vale aunque el aviso falle")
        ok(W.ventana_de(W.cargar(ruta), "electronica") is not None, "el estado se guardó")


def test_consultar_que_revienta_no_impide_ocultar():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro()

        def consultar_malo(repo):
            raise RuntimeError("sin red")

        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=consultar_malo,
            avisar=r.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen["ocultados"] == 1, "no poder LEER no es excusa para no ocultar")
        ok(len(r.ocultar_llamadas) == 1, "debe llamar al ocultador de todos modos")


def test_ocultador_que_revienta_cuenta_como_fallo():
    # Si la excepción se propagara, `intentos` no crecería jamás: reintento
    # infinito y sin avisos. Debe tratarse como fallo y agotar el presupuesto.
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        avisos = []

        def ocultar_roto(programada):
            raise RuntimeError("gh reventó")

        for intento in range(1, W.MAX_INTENTOS + 1):
            resumen = W.ocultar_si_toca(
                p["ocultar_en"], ocultar=ocultar_roto,
                consultar=lambda repo: {"visibilidad": "public"},
                avisar=lambda c, t, **k: avisos.append(t), chat_id=42, ruta=ruta,
            )
            ok(resumen["ocultados"] == 0, "un ocultador roto no puede contar como éxito")
        ok(resumen["fallos"] == 1, "debe rendirse tras MAX_INTENTOS excepciones")
        ok(W.programada_de(W.cargar(ruta), "electronica") is None,
           "la programada debe borrarse al rendirse")
        ok("gh reventó" in avisos[-1] and "SIGUE EN PUBLIC" in avisos[-1],
           f"el último aviso debe decir la causa y gritar: {avisos[-1]}")
        ok(len(avisos) == W.MAX_INTENTOS, "un aviso por intento, ni más ni menos")



# ── crear con vence explícito (lo usa el cierre automático) ─────────────────
def test_crear_con_vence_explicito():
    v = W.crear("electronica", "o/r", "E", 42, 61, 1000.0, vence=4660.0)
    ok(v["vence"] == 4660.0, "el vence explícito manda sobre ahora+minutos")
    ok(v["minutos"] == 61, "minutos sigue siendo lo que dice el recordatorio")
    for vence in (1000.0, 999.0):
        try:
            W.crear("k", "o/r", "E", 1, 10, 1000.0, vence=vence)
        except ValueError:
            ok(True, "vence no posterior debe rechazarse")
        else:
            ok(False, f"crear aceptó vence={vence} <= oculta_en")


# ── mensajes nuevos: sin markdown y con la salida ───────────────────────────
def test_mensajes_del_cierre_automatico():
    p = programada()
    v = W.crear("electronica", "o/r", "E", 42, 61, p["ocultar_en"], vence=p["fin"])
    for texto in (
        W.mensaje_ocultado(p, v, p["ocultar_en"]),
        W.mensaje_caducada(p),
        W.mensaje_fallo(p, {"code": 4, "message": "x"}, W.MAX_INTENTOS),
        W.mensaje_fallo(p, {"code": 4, "message": "x"}, 1),
        W.mensaje_programada(p),
    ):
        ok("*" not in texto and "`" not in texto, f"sin markdown: {texto[:40]}")
        ok("UTC" not in texto, f"nada de UTC: {texto[:40]}")
    ok("Recordatorio de re-publicar" in W.mensaje_ocultado(p, v, p["ocultar_en"]),
       "la confirmación promete el recordatorio sólo si existe")
    ok("ahora" in W.mensaje_ocultado(p, v, p["fin"] - 1),
       "si dispara tarde (equipo recién encendido), debe decirlo")


# ── programar_en_disco: ida y vuelta con fusión ─────────────────────────────
def test_programar_en_disco_ida_y_vuelta():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p1, motivo = W.programar_en_disco(
            "electronica", "o/r", "E", "2026-12-07T13:45:00Z", "2026-12-07T14:50:00Z",
            ahora=1_765_000_000.0, env="base", ruta=ruta,
        )
        ok(motivo == "" and p1 is not None, f"programar falló: {motivo}")
        ok(W.programada_de(W.cargar(ruta), "electronica")["env"] == "base", "persistió")
        # Segundo despliegue (otro grupo) → envolvente en disco.
        p2, _ = W.programar_en_disco(
            "electronica", "o/r", "E", "2026-12-07T14:00:00Z", "2026-12-07T15:05:00Z",
            ahora=1_765_000_000.0, env="azul", ruta=ruta,
        )
        guardada = W.programada_de(W.cargar(ruta), "electronica")
        ok(guardada["fin"] == p2["fin"] and guardada["inicio"] == p1["inicio"],
           "en disco debe quedar la envolvente")
        # Fechas inválidas: nada se guarda y el motivo viaja al llamador.
        nada, motivo = W.programar_en_disco(
            "electronica", "o/r", "E", "mañana", "2026-12-07T15:05:00Z",
            ahora=1_765_000_000.0, ruta=ruta,
        )
        ok(nada is None and motivo, "una fecha inválida debe rechazar con motivo")
        ok(W.programada_de(W.cargar(ruta), "electronica")["fin"] == p2["fin"],
           "el rechazo no debe tocar lo ya programado")
        ok(W.descartar_programada("electronica", ruta) is True, "descartar falló")
        ok(W.programada_de(W.cargar(ruta), "electronica") is None, "no se descartó")
        ok(W.descartar_programada("electronica", ruta) is True, "descartar es idempotente")


def test_estado_viejo_sin_programadas_sigue_funcionando():
    # Un fichero escrito por la versión anterior no tiene la clave "programadas":
    # cargar() debe aceptarlo (migración implícita) y no tirar las ventanas.
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        ruta.write_text(json.dumps({"ventanas": {"electronica": {"clave": "electronica",
                                                                "vence": 5}}}),
                        encoding="utf-8")
        estado = W.cargar(ruta)
        ok(not estado.get("_problema"), "un estado viejo no es un estado corrupto")
        ok(estado["programadas"] == {}, "debe aparecer vacío, no ausente")
        ok(estado["ventanas"]["electronica"]["vence"] == 5, "las ventanas sobreviven")


# ── sustituye_pendiente: el detector del fail-open ──────────────────────────
def test_sustituye_pendiente():
    ahora = 1_765_000_000.0
    # Sin previa: no sustituye nada.
    ok(not W.sustituye_pendiente(VACIO, programada(), ahora), "sin previa no hay fail-open")
    # Previa de la misma sesión (solapada): se fusiona, NO sustituye.
    previa = programada(inicio="2026-12-07T13:45:00Z", fin="2026-12-07T14:50:00Z")
    misma = programada(inicio="2026-12-07T14:00:00Z", fin="2026-12-07T15:05:00Z")
    estado = W.anotar_programada(VACIO, previa, ahora)
    ok(not W.sustituye_pendiente(estado, misma, ahora), "misma sesión fusiona, no sustituye")
    # Previa de otra jornada (> tolerancia): la nueva la descarta → fail-open.
    otra = programada(inicio="2026-12-09T13:45:00Z", fin="2026-12-09T14:50:00Z")
    ok(W.sustituye_pendiente(estado, otra, ahora), "otra jornada sí sustituye (hay que avisar)")
    # Previa ya consumida (fin <= ahora): no está vigente, no se pierde nada.
    ahora_tarde = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc).timestamp()
    ok(not W.sustituye_pendiente(estado, otra, ahora_tarde),
       "una previa ya vencida no cuenta como pendiente")


def test_fusion_en_el_borde_de_la_tolerancia():
    ahora = 1_765_000_000.0
    fin_previa = "2026-12-07T14:00:00Z"
    previa = programada(inicio="2026-12-07T13:00:00Z", fin=fin_previa)
    estado = W.anotar_programada(VACIO, previa, ahora)
    # Justo en la tolerancia (2 h de hueco) todavía fusiona; un segundo más, no.
    dentro = dt.datetime(2026, 12, 7, 16, 0, tzinfo=dt.timezone.utc).isoformat().replace("+00:00", "Z")
    fuera = dt.datetime(2026, 12, 7, 16, 1, tzinfo=dt.timezone.utc).isoformat().replace("+00:00", "Z")
    p_dentro = programada(inicio=dentro, fin="2026-12-07T17:00:00Z")
    p_fuera = programada(inicio=fuera, fin="2026-12-07T17:01:00Z")
    ok(W.anotar_programada(estado, p_dentro, ahora)["programadas"]["electronica"]["inicio"]
       == previa["inicio"], "en la tolerancia debe fusionar (inicio = el de la previa)")
    ok(W.anotar_programada(estado, p_fuera, ahora)["programadas"]["electronica"]["inicio"]
       == p_fuera["inicio"], "pasada la tolerancia debe sustituir (inicio = el de la nueva)")


# ── guardián del reloj: aplazar_cierre / aplazar_caducada (puras) ───────────
RELOJ_MALO = lambda: (False, "el reloj del sistema no está sincronizado")  # noqa: E731
RELOJ_BUENO = lambda: (True, "")  # noqa: E731


def test_aplazar_cierre_con_reloj_fiable_no_aplaza():
    p = programada()
    nueva, aviso = W.aplazar_cierre(p, p["ocultar_en"], fiable=True, motivo="")
    ok(nueva is None, "con reloj fiable se ejecuta ya")
    ok(aviso == "", "sin aviso")


def test_aplazar_cierre_primer_aplazamiento_ancla_y_avisa():
    p = programada()
    nueva, aviso = W.aplazar_cierre(p, p["ocultar_en"], fiable=False, motivo="NTP sin confirmar")
    ok(nueva is not None, "con reloj dudoso se aplaza")
    ok(nueva["aplazado_desde"] == p["ocultar_en"], "el ancla es el ahora de la primera pasada")
    ok(nueva["aplazamientos"] == 1, "primer aplazamiento")
    ok(aviso, "la primera vez se avisa (nunca silencio)")
    ok("/ocultar electronica" in aviso, "el aviso da la salida manual")
    ok("aplazado_desde" not in p, "no muta la programada recibida")


def test_aplazar_cierre_dentro_de_la_tolerancia_es_silencioso():
    p = programada()
    anclada, _ = W.aplazar_cierre(p, p["ocultar_en"], fiable=False, motivo="x")
    ahora2 = p["ocultar_en"] + 60
    nueva, aviso = W.aplazar_cierre(anclada, ahora2, fiable=False, motivo="x")
    ok(nueva is not None, "sigue aplazada")
    ok(nueva["aplazamientos"] == 2, "el contador crece")
    ok(nueva["aplazado_desde"] == anclada["aplazado_desde"], "el ancla no se mueve")
    ok(aviso == "", "el bucle pasa cada 30 s: sin aviso no hay tormenta de mensajes")


def test_aplazar_cierre_borde_de_la_tolerancia():
    p = programada()
    anclada, _ = W.aplazar_cierre(p, p["ocultar_en"], fiable=False, motivo="x")
    # Un segundo antes de la tolerancia sigue aplazada; en el borde, se rinde.
    antes, aviso = W.aplazar_cierre(
        anclada, anclada["aplazado_desde"] + W.TOLERANCIA_RELOJ - 1, fiable=False, motivo="x")
    ok(antes is not None and aviso == "", "antes del borde sigue esperando en silencio")
    rendida, aviso2 = W.aplazar_cierre(
        anclada, anclada["aplazado_desde"] + W.TOLERANCIA_RELOJ, fiable=False, motivo="x")
    ok(rendida is None, "al agotarse la tolerancia se ejecuta igual (fallar abierto es lo caro)")
    ok(aviso2 and "de todos modos" in aviso2, "y se dice por qué, no en silencio")
    ok("/publicar electronica" in aviso2, "el aviso de rendición da la salida si fue prematuro")


def test_aplazar_cierre_reancla_si_el_reloj_salta_atras():
    # NTP corrige hacia el pasado: el ancla era de la escala anterior y
    # `ahora - desde` daría negativo; sin reanclar se esperaría para siempre.
    p = programada()
    anclada, _ = W.aplazar_cierre(p, p["ocultar_en"], fiable=False, motivo="x")
    nueva, aviso = W.aplazar_cierre(
        anclada, anclada["aplazado_desde"] - 500, fiable=False, motivo="x")
    ok(nueva is not None, "con salto atrás sigue aplazada (no ejecuta)")
    ok(nueva["aplazado_desde"] == anclada["aplazado_desde"] - 500, "reancla en el nuevo ahora")
    ok(aviso == "", "sin aviso nuevo")


def test_aplazar_cierre_ignora_ancla_corrupta():
    p = dict(programada(), aplazado_desde="no soy un número")
    nueva, aviso = W.aplazar_cierre(p, 1_765_000_000.0, fiable=False, motivo="x")
    ok(nueva is not None and nueva["aplazado_desde"] == 1_765_000_000.0,
       "un ancla ilegible se re-escribe, no revienta")
    ok(aviso, "cuenta como primer aplazamiento y avisa")


def test_aplazar_caducada_con_reloj_fiable_no_aplaza():
    p = programada()
    nueva, aviso = W.aplazar_caducada(p, p["fin"] + 1, fiable=True, motivo="")
    ok(nueva is None and aviso == "", "reloj fiable: caducada se avisa y se borra como siempre")


def test_aplazar_caducada_conserva_con_reloj_dudoso():
    # Con el reloj adelantado, «fin <= ahora» puede ser mentira: borrar la
    # programada dejaría el examen público sin cierre y sin rastro.
    p = programada()
    nueva, aviso = W.aplazar_caducada(p, p["fin"] + 1, fiable=False, motivo="NTP sin confirmar")
    ok(nueva is not None, "se conserva")
    ok(aviso and "No doy por cerrada" in aviso, "y se dice una vez")
    ok("/estado electronica" in aviso, "el aviso indica cómo verificar")
    nueva2, aviso2 = W.aplazar_caducada(nueva, p["fin"] + 2, fiable=False, motivo="x")
    ok(nueva2 is not None and aviso2 == "", "los ciclos siguientes son silenciosos")


# ── mensajes del guardián: texto plano, sin markdown ────────────────────────
def test_mensajes_del_guardian():
    p = programada()
    for texto in (
        W.mensaje_reloj_aplazado(p, "NTP sin confirmar"),
        W.mensaje_reloj_rendido(p, "NTP sin confirmar"),
        W.mensaje_caducada_dudosa(p, "NTP sin confirmar"),
        W.mensaje_reloj_aplazado(p, ""),
    ):
        ok("*" not in texto and "`" not in texto, f"texto plano: {texto!r}")
        ok("hora de Caracas" in texto or "/" in texto, "orienta al operador")
    ok("no está confirmado" in W.mensaje_reloj_aplazado(p, ""),
       "motivo vacío usa la frase neutra, no una cadena vacía")


# ── ocultar_si_toca con la sonda inyectada ──────────────────────────────────
def test_ocultar_aplaza_con_reloj_dudoso_y_ejecuta_al_confirmarse():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro()
        # Ciclo 1: reloj no confirmado → no oculta, aplaza y avisa una vez.
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta, reloj_fiable=RELOJ_MALO,
        )
        ok(resumen["reloj_fiable"] is False and resumen["motivo_reloj"],
           "el resumen reporta el estado del reloj")
        ok(resumen["aplazadas"] == 1 and resumen["ocultados"] == 0, f"aplazada: {resumen}")
        ok(r.ocultar_llamadas == [], "no se toca la API con el reloj dudoso")
        ok(len(r.avisos) == 1 and "No oculté todavía" in r.avisos[0], "avisa la primera vez")
        guardada = W.programada_de(W.cargar(ruta), "electronica")
        ok(guardada["aplazado_desde"] == p["ocultar_en"], "el aplazamiento se persiste")
        # Ciclo 2: sigue dudoso → silencio (cada 30 s sería spam).
        r2 = Registro()
        resumen2 = W.ocultar_si_toca(
            p["ocultar_en"] + 30, ocultar=r2.ocultar, consultar=r2.consultar,
            avisar=r2.avisar, chat_id=42, ruta=ruta, reloj_fiable=RELOJ_MALO,
        )
        ok(resumen2["aplazadas"] == 1 and r2.avisos == [], "segundo ciclo sin aviso")
        # Ciclo 3: NTP confirmó → ejecuta el cierre normalmente.
        r3 = Registro()
        resumen3 = W.ocultar_si_toca(
            p["ocultar_en"] + 60, ocultar=r3.ocultar, consultar=r3.consultar,
            avisar=r3.avisar, chat_id=42, ruta=ruta, reloj_fiable=RELOJ_BUENO,
        )
        ok(resumen3["ocultados"] == 1 and len(r3.ocultar_llamadas) == 1,
           "al confirmarse el reloj, el cierre ocurre")
        ok("Oculté automáticamente" in r3.avisos[0], "con su confirmación")


def test_ocultar_se_rinde_tras_la_tolerancia_aunque_el_reloj_siga_dudoso():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        # Ancla vieja: como si lleváramos TOLERANCIA_RELOJ esperando.
        r0 = Registro()
        W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r0.ocultar, consultar=r0.consultar,
            avisar=r0.avisar, chat_id=42, ruta=ruta, reloj_fiable=RELOJ_MALO,
        )
        r = Registro()
        resumen = W.ocultar_si_toca(
            p["ocultar_en"] + W.TOLERANCIA_RELOJ, ocultar=r.ocultar,
            consultar=r.consultar, avisar=r.avisar, chat_id=42, ruta=ruta,
            reloj_fiable=RELOJ_MALO,
        )
        ok(resumen["ocultados"] == 1, "tras la tolerancia se cierra igual")
        ok(len(r.ocultar_llamadas) == 1, "la API se llama")
        ok(any("de todos modos" in a for a in r.avisos), "y se dice que el reloj seguía dudoso")
        ok(any("Oculté automáticamente" in a for a in r.avisos), "más la confirmación normal")


def test_caducada_no_se_borra_con_reloj_dudoso_y_si_con_fiable():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        despues = p["fin"] + 60
        r = Registro()
        resumen = W.ocultar_si_toca(
            despues, ocultar=r.ocultar, consultar=r.consultar, avisar=r.avisar,
            chat_id=42, ruta=ruta, reloj_fiable=RELOJ_MALO,
        )
        ok(resumen["caducadas"] == 0 and resumen["aplazadas"] == 1,
           "con reloj dudoso la 'caducada' se conserva")
        ok(W.programada_de(W.cargar(ruta), "electronica") is not None,
           "sigue en el estado: borrarla perdería el cierre")
        ok(len(r.avisos) == 1 and "No doy por cerrada" in r.avisos[0], "aviso único")
        # Con el reloj confirmado, la caducidad ya es un dato y se procesa.
        r2 = Registro()
        resumen2 = W.ocultar_si_toca(
            despues + 30, ocultar=r2.ocultar, consultar=r2.consultar,
            avisar=r2.avisar, chat_id=42, ruta=ruta, reloj_fiable=RELOJ_BUENO,
        )
        ok(resumen2["caducadas"] == 1, "reloj fiable: caduca de verdad")
        ok(W.programada_de(W.cargar(ruta), "electronica") is None, "y se borra")
        ok("No llegué a ocultar" in r2.avisos[0], "con el aviso de siempre")


def test_sonda_que_lanza_o_devuelve_bool_se_interpreta():
    # La sonda es un callable externo: puede lanzar o devolver un bool pelado.
    # Lanzar se trata como «no fiable» (defensivo); un bool suelto se acepta.
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)

        def lanzadora():
            raise OSError("timedatectl reventó")

        r = Registro()
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta, reloj_fiable=lanzadora,
        )
        ok(resumen["reloj_fiable"] is False and "lanzó" in resumen["motivo_reloj"],
           "una sonda rota no tumba el bucle ni cuenta como fiable")
        ok(resumen["aplazadas"] == 1 and r.ocultar_llamadas == [], "aplaza igual")
        # Bool pelado True → comportamiento histórico.
        r2 = Registro()
        resumen2 = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r2.ocultar, consultar=r2.consultar,
            avisar=r2.avisar, chat_id=42, ruta=ruta, reloj_fiable=lambda: True,
        )
        ok(resumen2["reloj_fiable"] is True and resumen2["ocultados"] == 1,
           "un bool suelto True vale como fiable")


def test_sin_sonda_el_comportamiento_es_el_historico():
    # Sin reloj_fiable (None) todo sigue igual que antes del guardián: se asume
    # fiable. Es lo que garantiza que los tests anteriores no cambien.
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "estado.json"
        p = programada()
        W.guardar(estado_con(p), ruta)
        r = Registro()
        resumen = W.ocultar_si_toca(
            p["ocultar_en"], ocultar=r.ocultar, consultar=r.consultar,
            avisar=r.avisar, chat_id=42, ruta=ruta,
        )
        ok(resumen["reloj_fiable"] is True, "sin sonda se asume fiable")
        ok(resumen["motivo_reloj"] == "", "sin motivo")
        ok(resumen["ocultados"] == 1 and resumen["aplazadas"] == 0, "y se ejecuta")


def main():
    pruebas = [valor for nombre, valor in sorted(globals().items()) if nombre.startswith("test_")]
    for prueba in pruebas:
        prueba()
    print(f"OK: {ASERCIONES} aserciones, {len(pruebas)} pruebas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
