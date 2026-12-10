#!/usr/bin/env python3
"""Pruebas sin red del parser de publicación por Telegram.

Verifica que la lógica de decisión vive en la capa 3: vocabulario cerrado,
chat autorizado, token con caducidad y argv que nunca sale del publicador
oficial. No llama a Telegram ni a GitHub.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import telegram_publicar as T  # noqa: E402

CONFIG = {
    "configuration": {
        "security": {"allowed_chat_ids": [8671067338]},
        "telegram": {"confirm_window_seconds": 900},
    }
}
SECRETO = "secreto-de-prueba"
AHORA = 1_800_000_000.0


def test_chat_autorizado():
    assert T._chat_autorizado(8671067338, CONFIG) is True
    assert T._chat_autorizado(1315284048, CONFIG) is False
    assert T._chat_autorizado(8671067338, {"configuration": {}}) is False


def test_publicar_solo_prepara():
    orden = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "preparar"
    assert orden.curso == "s02"
    assert orden.web_dir.endswith("SEMANA_02")
    assert orden.repo == "cero97-ctrl/cuestionarios-ciberseguridad-s02"
    assert len(orden.token) == 16


def test_publicar_s03_prepara_y_apunta_a_su_propio_repo():
    """s03 es un curso más del vocabulario cerrado, con su repo de Pages."""
    orden = T.preparar(8671067338, "/publicar s03", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "preparar"
    assert orden.curso == "s03"
    assert orden.web_dir.endswith("SEMANA_03")
    assert orden.repo == "cero97-ctrl/cuestionarios-ciberseguridad-s03"
    assert len(orden.token) == 16
    assert "--dry-run" in T.comando_publicar(orden)
    assert "--push" not in T.comando_publicar(orden)


def test_token_de_s03_no_confirma_s02():
    """El curso entra en el HMAC: un token nunca cruza de semana."""
    de_s03 = T.preparar(8671067338, "/publicar s03", CONFIG, SECRETO, AHORA)
    de_s02 = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    assert de_s03.token != de_s02.token

    cruzada = T.preparar(
        8671067338, f"/confirmar s02 {de_s03.token}", CONFIG, SECRETO, AHORA
    )
    assert cruzada.codigo == 2
    assert cruzada.accion == ""
    correcta = T.preparar(
        8671067338, f"/confirmar s03 {de_s03.token}", CONFIG, SECRETO, AHORA
    )
    assert correcta.codigo == 0
    assert correcta.repo.endswith("-s03")


def test_ocultar_s03_nunca_hace_push():
    orden = T.preparar(8671067338, "/ocultar s03", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.curso == "s03"
    argv = T.comando_publicar(orden)
    assert "--visibilidad" in argv and "private" in argv
    assert "--push" not in argv and "--dry-run" not in argv


def test_argv_no_es_shell_y_solo_pide_dry_run():
    orden = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    argv = T.comando_publicar(orden)
    assert argv[0].endswith("python") or "python" in argv[0]
    assert str(T.FLUJO_PUBLICAR) in argv
    assert "--dry-run" in argv
    assert "--push" not in argv
    assert "--visibilidad" not in argv
    assert "--web-dir" in argv and orden.web_dir in argv
    assert ";" not in " ".join(argv)


def test_confirmar_con_token_valido():
    preparada = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    orden = T.preparar(
        8671067338, f"/confirmar s02 {preparada.token}", CONFIG, SECRETO, AHORA + 60
    )
    assert orden.codigo == 0
    assert orden.accion == "confirmar"
    argv = T.comando_publicar(orden)
    assert "--push" in argv
    assert "--visibilidad" in argv and "public" in argv
    assert "--dry-run" not in argv


def test_ocultar_valida_y_nunca_hace_push():
    """Regresión crítica: ocultar cambia visibilidad, no sube contenido."""
    orden = T.preparar(8671067338, "/ocultar s02", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "ocultar"
    assert orden.curso == "s02"
    assert orden.repo == "cero97-ctrl/cuestionarios-ciberseguridad-s02"
    assert orden.token == ""  # no hay token: no hay dry-run que confirmar

    argv = T.comando_publicar(orden)
    assert str(T.FLUJO_PUBLICAR) in argv
    assert "--visibilidad" in argv and "private" in argv
    assert "--push" not in argv
    assert "--dry-run" not in argv
    assert ";" not in " ".join(argv)


def test_ocultar_rechaza_argumentos_extra_y_chat_no_autorizado():
    for texto in ("/ocultar", "/ocultar s02 extra", "/ocultar s01", "/ocultar ../secreto"):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto
        assert orden.accion == ""
    ajena = T.preparar(999, "/ocultar s02", CONFIG, SECRETO, AHORA)
    assert ajena.codigo == 3
    assert ajena.accion == ""


def test_despachar_ocultar_no_llama_al_publicador_con_push():
    """Ni una orden válida de ocultar puede terminar en push."""
    vistos = []

    def falso(orden):
        argv = T.comando_publicar(orden)
        vistos.append(argv)
        return {"code": 0, "visibilidad": "private", "publicado": False}

    orden, resultado = T.despachar(
        8671067338, "/ocultar s02", CONFIG, SECRETO, AHORA, ejecutar=falso
    )
    assert orden.accion == "ocultar"
    assert resultado["code"] == 0
    assert len(vistos) == 1
    assert "--push" not in vistos[0]
    assert "private" in vistos[0]


def test_token_valido_en_segundo_no_multiplo_de_30():
    """Regresión: el nonce se genera en un segundo arbitrario, no en saltos de 30."""
    preparada = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    for delta in (1, 7, 29, 31, 719, 899, 900):
        orden = T.preparar(
            8671067338,
            f"/confirmar s02 {preparada.token}",
            CONFIG,
            SECRETO,
            AHORA + delta,
        )
        assert orden.codigo == 0, f"rechazado con delta={delta}"
        assert orden.accion == "confirmar"


def test_token_caducado_se_rechaza():
    preparada = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    vencida = T.preparar(
        8671067338,
        f"/confirmar s02 {preparada.token}",
        CONFIG,
        SECRETO,
        AHORA + 901,
    )
    assert vencida.codigo == 2
    assert "caducado" in vencida.motivo or "token" in vencida.motivo


def test_token_de_otro_chat_no_vale():
    preparada = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    ajena = T.preparar(
        999, f"/confirmar s02 {preparada.token}", CONFIG, SECRETO, AHORA
    )
    assert ajena.codigo == 3  # ni siquiera se parsea: chat no autorizado


def test_texto_libre_se_rechaza():
    for texto in ("publica el cuestionario", "/publica s02", "/publicar", "/publicar s02 extra"):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto
        assert orden.accion == ""


def test_curso_desconocido_y_ruta_inyectada_se_rechazan():
    for texto in (
        "/publicar s01",
        "/publicar s04",
        "/publicar ../secreto",
        "/publicar /etc/passwd",
    ):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto
        assert "no permitido" in orden.motivo


def test_directiva_produce_el_vocabulario_real():
    """La directiva ES el vocabulario: el parser debe aceptarla tal cual está.

    Antes este test cruzaba YAML↔`T.CURSOS` (una copia en Python que un test
    verificaba). Desde v3.5.0 no hay copia: se verifica que las directivas
    reales producen el mapa que el gateway usará.
    """
    voc = T.cargar_vocabulario(forzar=True)
    assert voc["error"] == "", voc["error"]
    assert set(voc["cursos"]) == {"s02", "s03", "lab2_s02"}
    assert voc["cursos"]["lab2_s02"]["repo"] == "cero97-ctrl/cuestionarios-lab2-s02"
    assert voc["cursos"]["lab2_s02"]["web_dir"].endswith("SEMANA_02")
    assert voc["cursos"]["s02"]["etiqueta"]
    assert set(voc["repos"]) == {"electronica"}
    assert voc["repos"]["electronica"]["repo"] == "cero97-ctrl/ELECTRONICA"


def test_resumen_no_filtra_rutas_privadas_ni_clave():
    orden = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    mensaje = T.resumen_telegram(
        orden, {"code": 0, "archivos": [{"archivo": "rol_rojo_alumno.html"}]}
    )
    assert "rol_rojo_alumno.html" in mensaje
    assert "fuentes" not in mensaje
    assert "const CLAVE" not in mensaje
    assert orden.token in mensaje


def test_resumen_de_fallo_no_dice_publicado():
    orden = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    mensaje = T.resumen_telegram(orden, {"code": 3, "message": "fuga detectada"})
    assert mensaje.startswith("❌")
    assert "Publicado" not in mensaje


def test_offset_persistido_sobrevive_a_reinicio(tmp_path=None):
    """Un reinicio no debe reprocesar un /confirmar viejo."""
    import tempfile

    with tempfile.TemporaryDirectory() as temporal:
        ruta = Path(temporal) / "offset.txt"
        import telegram_api

        anterior = telegram_api.OFFSET_PATH
        try:
            telegram_api.OFFSET_PATH = ruta
            assert telegram_api.leer_offset() is None
            telegram_api.guardar_offset(4321)
            assert telegram_api.leer_offset() == 4321
            # Simula un nuevo proceso: nueva lectura desde disco.
            assert telegram_api.leer_offset() == 4321
        finally:
            telegram_api.OFFSET_PATH = anterior


def test_despachar_valida_y_ejecuta_en_un_punto():
    """El gateway sólo llama a despachar: valida antes de ejecutar."""
    vistos = []

    def falso(orden):
        vistos.append(orden)
        return {"code": 0, "archivos": [{"archivo": "rol_rojo_alumno.html"}]}

    orden, resultado = T.despachar(
        8671067338, "/publicar s02", CONFIG, SECRETO, AHORA, ejecutar=falso
    )
    assert orden.accion == "preparar"
    assert vistos == [orden]
    assert resultado["code"] == 0

    rechazada, resultado = T.despachar(
        8671067338, "/publicar s01", CONFIG, SECRETO, AHORA, ejecutar=falso
    )
    assert rechazada.codigo == 2
    assert resultado["code"] == 2
    assert len(vistos) == 1  # una orden inválida NUNCA ejecuta


def test_puente_reenvia_comando_fijo_con_idempotencia():
    """Compatibilidad con el puente v2 (el gateway ya no lo usa)."""
    capturado = {}

    def falso(session_id, payload):
        capturado.update(session_id=session_id, payload=payload)
        return {"code": 0, "status": "ok"}

    resultado = T.reenviar_a_sesion(
        "/publicar s02", "ses_ABC123", "98765", enviar=falso
    )
    assert resultado["code"] == 0
    assert capturado["session_id"] == "ses_ABC123"
    assert capturado["payload"]["text"] == "/publicar s02"
    assert capturado["payload"]["id"] == "msg_telegram_98765"
    assert capturado["payload"]["delivery"] == "queue"


def test_puente_reenvia_s03_tambien():
    """El puente legado usa el mismo vocabulario que el modo directo."""
    capturado = {}

    def falso(session_id, payload):
        capturado.update(payload=payload)
        return {"code": 0, "status": "ok"}

    assert T.reenviar_a_sesion(
        "/publicar s03", "ses_ABC123", "1", enviar=falso
    )["code"] == 0
    assert capturado["payload"]["text"] == "/publicar s03"
    assert T.reenviar_a_sesion(
        "/publicar s04", "ses_ABC123", "1", enviar=falso
    )["code"] == 2


def test_puente_rechaza_texto_libre_y_sesion_invalida():
    captured = []

    def falso(session_id, payload):
        captured.append((session_id, payload))
        return {"code": 0}

    assert T.reenviar_a_sesion(
        "publica el cuestionario", "ses_ABC123", "1", enviar=falso
    )["code"] == 2
    assert T.reenviar_a_sesion(
        "/publicar /etc/passwd", "ses_ABC123", "1", enviar=falso
    )["code"] == 2
    assert T.reenviar_a_sesion(
        "/publicar s02", "../ses_ABC123", "1", enviar=falso
    )["code"] == 2
    assert captured == []  # nada se envió a la sesión


def test_puente_construye_argv_sin_shell_y_parses_respuesta():
    with tempfile.TemporaryDirectory() as tmp:
        captura = Path(tmp) / "argv.json"
        falso = Path(tmp) / "opencode-falso"
        falso.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$CAPTURA"\n'
            'printf \'{"ok":true}\'\n',
            encoding="utf-8",
        )
        falso.chmod(0o755)
        anterior = os.environ.get("CAPTURA")
        os.environ["CAPTURA"] = str(captura)
        try:
            resultado = T.reenviar_a_sesion(
                "/publicar s02",
                "ses_ABC123",
                "42",
                binario=str(falso),
                timeout=10,
            )
        finally:
            if anterior is None:
                os.environ.pop("CAPTURA", None)
            else:
                os.environ["CAPTURA"] = anterior
        assert resultado["code"] == 0
        assert resultado["session_id"] == "ses_ABC123"
        argv = captura.read_text(encoding="utf-8").splitlines()
        assert argv[0] == "api" and argv[1] == "post"
        assert argv[2] == "/api/session/ses_ABC123/prompt"
        payload = json.loads(argv[4])
        assert payload["id"] == "msg_telegram_42"
        assert payload["delivery"] == "queue"
        assert payload["text"] == "/publicar s02"


def test_mensaje_puente_entrega_token_sin_afirmar_publicacion():
    """Compatibilidad con el puente v2 (el gateway ya no lo usa)."""
    orden = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    mensaje = T.mensaje_puente(orden, {"code": 0})
    assert "Orden enviada a tu sesión" in mensaje
    assert orden.token in mensaje
    assert "Publicado" not in mensaje
    assert "const CLAVE" not in mensaje


def test_resumen_de_publicacion_no_filtra_clave_ni_rutas():
    token = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA).token
    orden = T.preparar(
        8671067338,
        f"/confirmar s02 {token}",
        CONFIG,
        SECRETO,
        AHORA,
    )
    mensaje = T.resumen_telegram(
        orden,
        {
            "code": 0,
            "visibilidad": "public",
            "url": "https://cero97-ctrl.github.io/cuestionarios-ciberseguridad-s02/",
        },
    )
    assert "Publicado" in mensaje
    assert "public" in mensaje
    assert "https://" in mensaje
    assert "fuentes" not in mensaje
    assert "const CLAVE" not in mensaje


def test_resumen_de_ocultar_no_dice_publicado_ni_filtra_rutas():
    orden = T.preparar(8671067338, "/ocultar s02", CONFIG, SECRETO, AHORA)
    mensaje = T.resumen_telegram(
        orden, {"code": 0, "visibilidad": "private", "publicado": False}
    )
    assert "Oculto" in mensaje
    assert "404" in mensaje
    assert "Publicado" not in mensaje
    assert "fuentes" not in mensaje
    assert "const CLAVE" not in mensaje


def _importar_gateway():
    import importlib

    raiz = str(Path(__file__).resolve().parent.parent)
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    return importlib.import_module("flujo_telegram")


def test_gateway_ejecuta_directamente_y_no_usa_el_puente():
    """Regresión v3: modo directo, sin reenviar a ninguna sesión."""
    G = _importar_gateway()
    assert not hasattr(G, "reenviar_a_sesion")  # el gateway no importa el puente

    enviados = []
    despachos = []
    originales = (G.send_message, G.despachar)

    G.send_message = lambda chat, texto, **kw: enviados.append((chat, texto, kw))
    G.despachar = lambda chat, texto, config, secreto: (
        despachos.append((chat, texto, secreto))
        or (
            T.preparar(chat, texto, config, secreto, AHORA),
            {"code": 0, "archivos": [{"archivo": "rol_rojo_alumno.html"}]},
        )
    )
    try:
        G.process_message(
            {"chat": {"id": 8671067338, "username": "u"}, "text": "/publicar s02"},
            CONFIG,
            idempotencia="123",
        )
    finally:
        G.send_message, G.despachar = originales

    assert len(despachos) == 1
    assert despachos[0][0] == 8671067338
    assert despachos[0][1] == "/publicar s02"
    assert despachos[0][2]  # secreto derivado del .env
    assert len(enviados) == 1
    assert "Dry-run listo" in enviados[0][1]
    assert "rol_rojo_alumno.html" in enviados[0][1]
    assert enviados[0][2] == {"parse_mode": None}
    assert "sesión" not in enviados[0][1].lower()


def test_gateway_no_exige_session_id():
    """El fallo v2 «Falta OPENCODE_SESSION_ID» ya no puede ocurrir."""
    G = _importar_gateway()

    secreto_gateway = os.getenv("TELEGRAM_PUBLISH_SECRET") or os.getenv("TELEGRAM_BOT_TOKEN") or ""
    token = T.preparar(8671067338, "/publicar s02", CONFIG, secreto_gateway, AHORA).token
    texto = f"/confirmar s02 {token}"
    enviados = []
    llamados = []
    originales = (G.send_message, G.despachar)
    anterior = os.environ.pop("OPENCODE_SESSION_ID", None)

    G.send_message = lambda chat, mensaje, **kw: enviados.append((chat, mensaje))
    G.despachar = lambda chat, recibido, config, secreto: (
        llamados.append((chat, recibido))
        or (
            T.preparar(chat, recibido, config, secreto, AHORA),
            {"code": 0, "visibilidad": "public", "url": "https://ejemplo.invalid/"},
        )
    )
    try:
        G.process_message(
            {"chat": {"id": 8671067338, "username": "u"}, "text": texto},
            CONFIG,
        )
    finally:
        G.send_message, G.despachar = originales
        if anterior is not None:
            os.environ["OPENCODE_SESSION_ID"] = anterior

    assert llamados == [(8671067338, texto)]
    assert len(enviados) == 1
    assert "OPENCODE_SESSION_ID" not in enviados[0][1]
    assert "Publicado" in enviados[0][1]


def test_gateway_despacha_ocultar():
    """El gateway reconoce /ocultar y envía el resumen al chat autorizado."""
    G = _importar_gateway()

    enviados = []
    despachos = []
    originales = (G.send_message, G.despachar)

    G.send_message = lambda chat, texto, **kw: enviados.append((chat, texto, kw))
    G.despachar = lambda chat, texto, config, secreto: (
        despachos.append((chat, texto))
        or (
            T.preparar(chat, texto, config, secreto, AHORA),
            {"code": 0, "visibilidad": "private", "publicado": False},
        )
    )
    try:
        G.process_message(
            {"chat": {"id": 8671067338, "username": "u"}, "text": "/ocultar s02"},
            CONFIG,
            idempotencia="999",
        )
    finally:
        G.send_message, G.despachar = originales

    assert despachos == [(8671067338, "/ocultar s02")]
    assert len(enviados) == 1
    assert "Oculto" in enviados[0][1]
    assert "404" in enviados[0][1]
    assert enviados[0][2] == {"parse_mode": None}


def test_repo_publicar_emite_token_y_no_sube_nada():
    """`/publicar electronica` es un dry-run: ni push ni cambio de visibilidad."""
    orden = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "preparar"
    assert orden.objeto == "repo"
    assert orden.curso == "electronica"
    assert orden.repo == "cero97-ctrl/ELECTRONICA"
    assert orden.web_dir == ""
    assert len(orden.token) == 16

    argv = T.comando_visibilidad(orden)
    assert str(T.FLUJO_VISIBILIDAD) in argv
    assert argv[argv.index("--accion") + 1] == "preparar"
    assert argv[argv.index("--repo") + 1] == "cero97-ctrl/ELECTRONICA"
    assert "--push" not in argv and "--dry-run" not in argv
    assert ";" not in " ".join(argv)


def test_repo_confirmar_cambia_a_publicar():
    preparada = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    orden = T.preparar(
        8671067338,
        f"/confirmar electronica {preparada.token}",
        CONFIG,
        SECRETO,
        AHORA + 60,
    )
    assert orden.codigo == 0
    assert orden.accion == "confirmar"
    argv = T.comando_visibilidad(orden)
    assert argv[argv.index("--accion") + 1] == "publicar"


def test_repo_ocultar_es_un_paso_y_pide_private():
    orden = T.preparar(8671067338, "/ocultar electronica", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "ocultar"
    assert orden.token == ""  # sin token: no hay payload que revisar
    argv = T.comando_visibilidad(orden)
    assert argv[argv.index("--accion") + 1] == "ocultar"
    assert "private" not in argv  # la dirección la fija la acción, no el argv


def test_repo_estado_es_solo_lectura():
    orden = T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "estado"
    argv = T.comando_visibilidad(orden)
    assert argv[argv.index("--accion") + 1] == "estado"
    assert "--push" not in argv


def test_estado_no_aplica_a_los_cuestionarios():
    orden = T.preparar(8671067338, "/estado s02", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 2
    assert "publicar s02" in orden.motivo


def test_token_de_repo_no_confirma_un_curso():
    """La clave entra en el HMAC: el vocabulario no se cruza."""
    de_repo = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    de_s02 = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA)
    assert de_repo.token != de_s02.token

    cruzada = T.preparar(
        8671067338, f"/confirmar s02 {de_repo.token}", CONFIG, SECRETO, AHORA
    )
    assert cruzada.codigo == 2
    correcta = T.preparar(
        8671067338, f"/confirmar electronica {de_repo.token}", CONFIG, SECRETO, AHORA
    )
    assert correcta.codigo == 0


def test_repo_literal_escrito_en_el_mensaje_se_rechaza():
    for texto in (
        "/ocultar cero97-ctrl/ELECTRONICA",
        "/publicar cero97-ctrl/otro",
        "/estado github.com",
        "/confirmar cero97-ctrl/ELECTRONICA abcdef0123456789",
    ):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto
        assert orden.accion == "", texto


def test_repo_argumentos_de_mas_se_rechazan():
    for texto in ("/ocultar electronica ya", "/estado electronica todo", "/publicar electronica ahora"):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto


def test_confirmar_repo_sin_token_se_rechaza():
    orden = T.preparar(8671067338, "/confirmar electronica", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 2
    assert "token" in orden.motivo


def test_resumen_repo_dry_run_da_el_comando_de_confirmar():
    orden = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden,
        {
            "code": 0,
            "visibilidad_actual": "private",
            "cambios": True,
            "barrera": {"permitido": True, "resumen": "sin hallazgos", "avisos": []},
        },
    )
    assert "Dry-run listo" in texto
    assert f"/confirmar electronica {orden.token}" in texto
    assert "private" in texto


def test_resumen_repo_bloqueado_no_ofrece_token():
    orden = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden,
        {
            "code": 4,
            "barrera": {
                "permitido": False,
                "motivos": ["1 secreto(s) en ficheros trackeados (config.py:3)"],
            },
        },
    )
    assert "Bloqueado" in texto
    assert "config.py:3" in texto
    assert orden.token not in texto
    assert "confirmar" not in texto.lower()


def test_resumen_repo_ya_publico_no_ofrece_token():
    orden = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden, {"code": 0, "visibilidad_actual": "public", "cambios": False}
    )
    assert "nada que hacer" in texto
    assert orden.token not in texto


def test_resumen_repo_ya_publico_muestra_la_exposicion():
    """Si ya es público, el dry-run igualmente enseña qué hay expuesto."""
    orden = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden,
        {
            "code": 0,
            "visibilidad_actual": "public",
            "cambios": False,
            "barrera": {
                "permitido": True,
                "motivos": [],
                "avisos": ["3 nombre(s) sensible(s) estuvieron en el histórico (.env)"],
            },
        },
    )
    assert "nada que hacer" in texto
    assert "Exposición actual" in texto
    assert ".env" in texto
    assert orden.token not in texto


def test_resumen_repo_estado_no_filtra_rutas():
    orden = T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden,
        {"code": 0, "visibilidad": "private", "ultimo_push": "2026-12-02T10:00:00Z"},
    )
    assert "private" in texto
    assert "2026-12-02T10:00:00Z" in texto
    assert "/home/" not in texto


def test_estado_durante_la_ventana_dice_cuanto_queda():
    """`/estado` es la pregunta «¿cuánto queda?» mientras el repo está oculto."""
    orden = T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden,
        {
            "code": 0,
            "visibilidad": "private",
            "ventana": {"clave": "electronica", "minutos": 60, "restante": 42},
        },
    )
    assert "quedan 42 min" in texto
    assert "private" in texto


def test_estado_con_la_ventana_cumplida_manda_a_publicar():
    """Si ya venció y sigue anotada, lo útil es qué escribir, no cuánto falta."""
    orden = T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(
        orden,
        {"code": 0, "visibilidad": "private", "ventana": {"restante": 0}},
    )
    assert "Ventana cumplida" in texto
    assert "/publicar electronica" in texto
    assert "quedan" not in texto


def test_estado_sin_ventana_no_habla_de_recordatorios():
    orden = T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(orden, {"code": 0, "visibilidad": "public"})
    assert "Recordatorio" not in texto
    assert "Ventana" not in texto


def test_ejecutar_orden_estado_adjunta_la_ventana_anotada():
    """El cableado: `/estado` lee la ventana y calcula el restante en capa 3."""
    import ventana_visibilidad as W

    original_ejecutar, original_ruta = T._ejecutar, W.RUTA_POR_DEFECTO
    with tempfile.TemporaryDirectory() as tmp:
        W.RUTA_POR_DEFECTO = Path(tmp) / "ventanas.json"
        try:
            T._ejecutar = lambda argv, orden, timeout: {
                "code": 0,
                "visibilidad": "private",
                "ultimo_push": "2026-12-02T10:00:00Z",
            }
            import time as _time

            W.registrar(
                clave="electronica",
                repo="cero97-ctrl/ELECTRONICA",
                etiqueta="E",
                chat_id=8671067338,
                minutos=30,
                ahora=_time.time(),
            )
            orden = T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA)
            resultado = T.ejecutar_orden(orden)
            ventana = resultado["ventana"]
            assert ventana["clave"] == "electronica"
            assert 28 <= ventana["restante"] <= 30

            # Sin ventana anotada no se inventa un recordatorio.
            W.descartar("electronica")
            assert "ventana" not in T.ejecutar_orden(orden)
        finally:
            T._ejecutar, W.RUTA_POR_DEFECTO = original_ejecutar, original_ruta


def test_los_mensajes_de_repo_no_llevan_marcas_de_markdown():
    """El gateway los envía con `parse_mode=None`: los asteriscos se verían."""
    casos = [
        T.preparar(8671067338, "/estado electronica", CONFIG, SECRETO, AHORA),
        T.preparar(8671067338, "/ocultar electronica 60", CONFIG, SECRETO, AHORA),
        T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA),
        T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA),
    ]
    resultados = [
        {"code": 0, "visibilidad": "private", "ventana": {"restante": 10}},
        {"code": 0, "ventana": {"vence": AHORA + 3600}},
        {"code": 0, "barrera": {"permitido": True, "avisos": ["x"]}, "visibilidad_actual": "private"},
        {"code": 0, "archivos": [{"archivo": "rol_rojo_alumno.html"}]},
    ]
    for orden, resultado in zip(casos, resultados):
        texto = T.resumen_telegram(orden, resultado)
        assert "*" not in texto, texto
        assert "`" not in texto, texto


def test_vocabulario_real_declara_los_repos():
    """Decisión del usuario (2026-12-02): un solo repositorio con interruptor.

    Ya no se compara contra una constante: la directiva es la fuente y se
    verifica que el parser la acepta y produce ese repo.
    """
    voc = T.cargar_vocabulario()
    declarados = {str(item["repo"]).strip().lower() for item in voc["repos"].values()}
    assert declarados == {"cero97-ctrl/electronica"}


def test_resumen_repo_confirmar_idempotente():
    preparada = T.preparar(8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA)
    orden = T.preparar(
        8671067338,
        f"/confirmar electronica {preparada.token}",
        CONFIG,
        SECRETO,
        AHORA,
    )
    texto = T.resumen_telegram(orden, {"code": 0, "cambios": False})
    assert "ya estaba público" in texto
    assert "URL" not in texto


def test_repo_ocultar_con_minutos_programa_ventana():
    """`/ocultar electronica 60` es el mismo paso + una ventana con recordatorio."""
    orden = T.preparar(8671067338, "/ocultar electronica 60", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.accion == "ocultar"
    assert orden.minutos == 60
    assert orden.chat_id == 8671067338  # el aviso vuelve al chat que lo pidió
    assert orden.token == ""
    # El argv no cambia: la ventana es estado local, no un parámetro de GitHub.
    argv = T.comando_visibilidad(orden)
    assert argv[argv.index("--accion") + 1] == "ocultar"


def test_ocultar_sin_minutos_no_abre_ventana():
    orden = T.preparar(8671067338, "/ocultar electronica", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 0
    assert orden.minutos == 0


def test_minutos_invalidos_en_ocultar_se_rechazan():
    for texto in (
        "/ocultar electronica 0",
        "/ocultar electronica -5",
        "/ocultar electronica +5",
        "/ocultar electronica abc",
        "/ocultar electronica 5.5",
        "/ocultar electronica 1441",
        "/ocultar electronica 60 90",
    ):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto
        assert orden.accion == "", texto
        assert orden.motivo, texto  # siempre dice qué corregir


def test_ventana_solo_aplica_a_repositorios():
    """Un recordatorio para un cuestionario no existe: se dice, no se ignora."""
    orden = T.preparar(8671067338, "/ocultar s02 60", CONFIG, SECRETO, AHORA)
    assert orden.codigo == 2
    assert "electronica" in orden.motivo
    assert "un solo paso" in orden.motivo


def test_solo_ocultar_acepta_minutos():
    for texto in ("/publicar electronica 60", "/estado electronica 60"):
        orden = T.preparar(8671067338, texto, CONFIG, SECRETO, AHORA)
        assert orden.codigo == 2, texto


def test_resumen_ocultar_anuncia_el_recordatorio():
    orden = T.preparar(8671067338, "/ocultar electronica 60", CONFIG, SECRETO, AHORA)
    resultado = {
        "code": 0,
        "visibilidad": "private",
        "cambios": True,
        "ventana": {"clave": "electronica", "minutos": 60, "vence": AHORA + 3600},
    }
    texto = T.resumen_telegram(orden, resultado)
    assert "Oculto" in texto
    assert "Recordatorio programado" in texto
    assert "60 min" in texto
    assert "2027" in texto  # AHORA cae en 2027: la hora de vencimiento se muestra
    assert "<token>" not in texto  # el token se pide, no se adelanta


def test_resumen_ocultar_avisa_si_no_pudo_programar():
    """No prometer un aviso que no existe: el repo quedaría privado en silencio."""
    orden = T.preparar(8671067338, "/ocultar electronica 60", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(orden, {"code": 0, "ventana": None})
    assert "No pude guardar el recordatorio" in texto
    assert "/publicar electronica" in texto
    assert "programado" not in texto


def test_resumen_ocultar_sin_minutos_no_habla_de_recordatorios():
    orden = T.preparar(8671067338, "/ocultar electronica", CONFIG, SECRETO, AHORA)
    texto = T.resumen_telegram(orden, {"code": 0})
    assert "Oculto" in texto
    assert "Recordatorio" not in texto
    assert "No pude guardar" not in texto


def test_despachar_con_executor_falso_no_abre_ventanas():
    """La ventana se escribe en `ejecutar_orden`; un executor inyectado no toca disco."""
    orden, resultado = T.despachar(
        8671067338,
        "/ocultar electronica 60",
        CONFIG,
        SECRETO,
        ahora=AHORA,
        ejecutar=lambda o: {"code": 0, "visibilidad": "private"},
    )
    assert orden.accion == "ocultar"
    assert resultado["code"] == 0
    assert "ventana" not in resultado


def test_ejecutar_orden_abre_y_cancela_la_ventana():
    """El cableado real: ocultar con minutos abre la ventana; publicar la cierra.

    Se sustituye `_ejecutar` (el subproceso) y la ruta del estado, así que no hay
    red ni se toca `.tmp/`: lo que se prueba es el punto de unión, que es donde
    un cambio futuro podría dejar la ventana abierta o huérfana.
    """
    import ventana_visibilidad as W

    original_ejecutar, original_ruta = T._ejecutar, W.RUTA_POR_DEFECTO
    with tempfile.TemporaryDirectory() as tmp:
        W.RUTA_POR_DEFECTO = Path(tmp) / "ventanas.json"
        try:
            T._ejecutar = lambda argv, orden, timeout: {
                "code": 0,
                "visibilidad": "private",
                "cambios": True,
            }
            orden = T.preparar(
                8671067338, "/ocultar electronica 60", CONFIG, SECRETO, AHORA
            )
            resultado = T.ejecutar_orden(orden)
            ventana = resultado["ventana"]
            assert ventana["clave"] == "electronica"
            assert ventana["chat_id"] == 8671067338
            assert ventana["minutos"] == 60
            assert ventana["vence"] - ventana["oculta_en"] == 3600
            assert "electronica" in W.cargar()["ventanas"]

            # Un /confirmar que deja el repo público ya no necesita recordatorio.
            T._ejecutar = lambda argv, orden, timeout: {"code": 0, "visibilidad": "public"}
            token = T.preparar(
                8671067338, "/publicar electronica", CONFIG, SECRETO, AHORA
            ).token
            confirmar = T.preparar(
                8671067338, f"/confirmar electronica {token}", CONFIG, SECRETO, AHORA
            )
            T.ejecutar_orden(confirmar)
            assert W.cargar()["ventanas"] == {}
        finally:
            T._ejecutar, W.RUTA_POR_DEFECTO = original_ejecutar, original_ruta


def test_ejecutar_orden_no_abre_ventana_si_falla_el_ocultado():
    """Primero el cambio, después el recordatorio: si falla, no se promete nada."""
    import ventana_visibilidad as W

    original_ejecutar, original_ruta = T._ejecutar, W.RUTA_POR_DEFECTO
    with tempfile.TemporaryDirectory() as tmp:
        W.RUTA_POR_DEFECTO = Path(tmp) / "ventanas.json"
        try:
            T._ejecutar = lambda argv, orden, timeout: {
                "code": 5,
                "message": "el repo sigue en public",
            }
            orden = T.preparar(
                8671067338, "/ocultar electronica 60", CONFIG, SECRETO, AHORA
            )
            resultado = T.ejecutar_orden(orden)
            assert resultado["code"] == 5
            assert "ventana" not in resultado
            assert W.cargar()["ventanas"] == {}
        finally:
            T._ejecutar, W.RUTA_POR_DEFECTO = original_ejecutar, original_ruta


def test_gateway_avisa_la_ventana_vencida():
    """El bucle de polling manda el recordatorio cuando el plazo se cumple."""
    G = _importar_gateway()
    W = G.ventana_visibilidad

    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        W.registrar(
            clave="electronica",
            repo="cero97-ctrl/ELECTRONICA",
            etiqueta="Repositorio ELECTRONICA (workspace)",
            chat_id=8671067338,
            minutos=60,
            ahora=AHORA,
            ruta=ruta,
        )
        enviados = []
        enviar = lambda chat, texto, **kw: enviados.append((chat, texto, kw))
        privado = lambda repo: {"visibilidad": "private"}

        # Antes del plazo: silencio, y la ventana sigue anotada.
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 3599, enviar=enviar, ruta=ruta, consultar=privado
        ) == 0
        assert enviados == []
        assert "electronica" in W.cargar(ruta)["ventanas"]

        # Al cumplirse: un aviso al chat que lo pidió y la ventana se descarta.
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 3600, enviar=enviar, ruta=ruta, consultar=privado
        ) == 1
        assert len(enviados) == 1
        chat, texto, kw = enviados[0]
        assert chat == 8671067338
        assert "/publicar electronica" in texto
        assert "<token>" in texto
        assert kw == {"parse_mode": None}
        assert W.cargar(ruta)["ventanas"] == {}

        # Un segundo ciclo no repite el aviso.
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 4000, enviar=enviar, ruta=ruta, consultar=privado
        ) == 0
        assert len(enviados) == 1


def test_gateway_reintenta_si_el_envio_falla():
    """Un fallo de red no puede perder el recordatorio: la ventana se queda."""
    G = _importar_gateway()
    W = G.ventana_visibilidad

    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        W.registrar("electronica", "o/r", "E", 42, 10, AHORA, ruta=ruta)

        def romper(*a, **k):
            raise RuntimeError("sin red")

        privado = lambda repo: {"visibilidad": "private"}
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 600, enviar=romper, ruta=ruta, consultar=privado
        ) == 0
        assert "electronica" in W.cargar(ruta)["ventanas"]

        enviados = []
        enviar = lambda chat, texto, **kw: enviados.append(chat)
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 601, enviar=enviar, ruta=ruta, consultar=privado
        ) == 1
        assert enviados == [42]
        assert W.cargar(ruta)["ventanas"] == {}


def test_gateway_con_estado_ilegible_no_revienta():
    G = _importar_gateway()
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        ruta.write_text("{roto", encoding="utf-8")
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA,
            enviar=lambda *a, **k: None,
            ruta=ruta,
            consultar=lambda repo: {"visibilidad": "private"},
        ) == 0


def test_gateway_descarta_la_ventana_si_ya_es_publico():
    """Publicado a mano desde la web (fuera del bot): el aviso sobra."""
    G = _importar_gateway()
    W = G.ventana_visibilidad

    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        W.registrar("electronica", "o/r", "E", 42, 10, AHORA, ruta=ruta)
        enviados = []
        enviar = lambda chat, texto, **kw: enviados.append(chat)
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 600,
            enviar=enviar,
            ruta=ruta,
            consultar=lambda repo: {"visibilidad": "public"},
        ) == 0
        assert enviados == []
        assert W.cargar(ruta)["ventanas"] == {}


def test_gateway_avisa_aunque_no_pueda_leer_la_visibilidad():
    """No poder verificar no puede convertirse en silencio sobre un repo oculto."""
    G = _importar_gateway()
    W = G.ventana_visibilidad

    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        W.registrar("electronica", "o/r", "E", 42, 10, AHORA, ruta=ruta)

        def sin_red(repo):
            raise RuntimeError("gh sin sesión")

        enviados = []
        enviar = lambda chat, texto, **kw: enviados.append(chat)
        assert G.avisar_ventanas_vencidas(
            ahora=AHORA + 600, enviar=enviar, ruta=ruta, consultar=sin_red
        ) == 1
        assert enviados == [42]
        assert W.cargar(ruta)["ventanas"] == {}


def test_gateway_despacha_estado():
    """El gateway reconoce /estado (solo lectura) y responde al chat autorizado."""
    G = _importar_gateway()

    enviados = []
    despachos = []
    originales = (G.send_message, G.despachar)

    G.send_message = lambda chat, texto, **kw: enviados.append((chat, texto, kw))
    G.despachar = lambda chat, texto, config, secreto: (
        despachos.append((chat, texto))
        or (
            T.preparar(chat, texto, config, secreto, AHORA),
            {"code": 0, "visibilidad": "private", "ultimo_push": "2026-12-02T10:00:00Z"},
        )
    )
    try:
        G.process_message(
            {"chat": {"id": 8671067338, "username": "u"}, "text": "/estado electronica"},
            CONFIG,
            idempotencia="1000",
        )
    finally:
        G.send_message, G.despachar = originales

    assert despachos == [(8671067338, "/estado electronica")]
    assert len(enviados) == 1
    assert "private" in enviados[0][1]
    assert enviados[0][2] == {"parse_mode": None}


# ── cierre automático: el gancho del gateway ────────────────────────────────
def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def test_chat_id_operador():
    """El destinatario de los avisos automáticos sale de la lista blanca."""
    G = _importar_gateway()
    assert G.chat_id_operador(CONFIG) == 8671067338
    assert G.chat_id_operador({}) == 0
    assert G.chat_id_operador({"configuration": {"security": {"allowed_chat_ids": []}}}) == 0
    # Un ID escrito como string en el YAML sigue llegando como int.
    assert G.chat_id_operador(
        {"configuration": {"security": {"allowed_chat_ids": ["7"]}}}
    ) == 7


def test_gateway_ocultar_repo_usa_el_camino_del_comando():
    """El cierre automático pasa por la MISMA primitiva que /ocultar electronica."""
    G = _importar_gateway()
    capturadas = []
    original = G.ejecutar_orden
    G.ejecutar_orden = lambda orden: capturadas.append(orden) or {"code": 0}
    try:
        resultado = G._ocultar_repo(
            {
                "clave": "electronica",
                "repo": "cero97-ctrl/ELECTRONICA",
                "etiqueta": "Repositorio ELECTRONICA (workspace)",
            }
        )
    finally:
        G.ejecutar_orden = original
    assert resultado == {"code": 0}
    assert len(capturadas) == 1
    orden = capturadas[0]
    assert orden.accion == "ocultar" and orden.objeto == "repo"
    assert orden.curso == "electronica"
    assert orden.repo == "cero97-ctrl/ELECTRONICA"
    # El argv resultante es idéntico al del comando manual: una sola ruta a GitHub.
    argv = T.comando_visibilidad(orden)
    assert argv[argv.index("--accion") + 1] == "ocultar"
    assert argv[argv.index("--repo") + 1] == "cero97-ctrl/ELECTRONICA"


def test_gateway_oculta_programadas_al_llegar_la_hora():
    """El bucle cierra el repo cuando la ventana del examen ya está encima."""
    G = _importar_gateway()
    W = G.ventana_visibilidad

    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        inicio, fin = AHORA + 3600, AHORA + 3600 + 65 * 60
        programada, motivo = W.programar_en_disco(
            "electronica", "cero97-ctrl/ELECTRONICA",
            "Repositorio ELECTRONICA (workspace)",
            _iso(inicio), _iso(fin), ahora=AHORA, ruta=ruta,
        )
        assert motivo == "" and programada is not None
        ocultar_en = programada["ocultar_en"]

        ocultadas, enviados = [], []
        ocultar = lambda p: ocultadas.append(p["repo"]) or {"code": 0}
        enviar = lambda chat, texto, **kw: enviados.append((chat, texto, kw))
        publico = lambda repo: {"visibilidad": "public"}

        # Antes de la hora: silencio y la programación intacta.
        resumen = G.ocultar_programadas(
            ahora=ocultar_en - 1, enviar=enviar, ruta=ruta,
            consultar=publico, ocultar=ocultar, chat_id=42,
        )
        assert resumen["ocultados"] == 0 and ocultadas == [] and enviados == []
        assert W.programada_de(W.cargar(ruta), "electronica") is not None

        # En la hora exacta: cierra, confirma al operador y arma el recordatorio.
        resumen = G.ocultar_programadas(
            ahora=ocultar_en, enviar=enviar, ruta=ruta,
            consultar=publico, ocultar=ocultar, chat_id=42,
        )
        assert resumen["ocultados"] == 1
        assert ocultadas == ["cero97-ctrl/ELECTRONICA"]
        assert len(enviados) == 1
        chat, texto, kw = enviados[0]
        assert chat == 42 and kw == {"parse_mode": None}
        assert "Oculté automáticamente" in texto
        assert "/publicar electronica" in texto
        v = W.ventana_de(W.cargar(ruta), "electronica")
        assert v is not None and v["vence"] == fin, "el recordatorio debe vencer al fin"
        assert W.programada_de(W.cargar(ruta), "electronica") is None

        # Y el recordatorio de re-publicar sale por el camino ya probado
        # (con el repo aún privado: si estuviera público, el aviso se descarta).
        privado = lambda repo: {"visibilidad": "private"}
        assert G.avisar_ventanas_vencidas(
            ahora=fin, enviar=enviar, ruta=ruta, consultar=privado
        ) == 1
        assert "Ventana cumplida" in enviados[-1][1]


def test_gateway_programadas_con_estado_ilegible_no_revienta():
    """Un JSON a medias no puede apagar el bucle de ocultación automática."""
    G = _importar_gateway()
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ventanas.json"
        ruta.write_text("{roto", encoding="utf-8")
        resumen = G.ocultar_programadas(
            ahora=AHORA,
            enviar=lambda *a, **k: None,
            ruta=ruta,
            consultar=lambda repo: {"visibilidad": "public"},
            ocultar=lambda p: {"code": 0},
            chat_id=42,
        )
        assert resumen["ocultados"] == 0
        assert resumen["problema"], "el estado ilegible debe declararse, no callarse"


# --- v3.5.0: vocabulario y config en caliente (la directiva es la fuente) ----


def _voc_demo():
    """Cursos/repos mínimos para pruebas herméticas de las directivas temp."""
    return {
        "demo": {"web_dir": "cursos/D/evaluaciones/web/SEMANA_01", "repo": "org/demo", "label": "Demo"},
        "demo_s2": {"web_dir": "cursos/D/evaluaciones/web/SEMANA_02", "repo": "org/demo2", "label": "Demo S2"},
    }


def _escribir_directivas(tmp, cursos_raw, repos_raw):
    """Escribe un par de directivas temporales y devuelve sus rutas."""
    import yaml

    ruta_c = Path(tmp) / "cuestionario.yaml"
    ruta_r = Path(tmp) / "repos.yaml"
    ruta_c.write_text(yaml.safe_dump({"allowed_courses": cursos_raw}), encoding="utf-8")
    ruta_r.write_text(yaml.safe_dump({"repositorios": repos_raw}), encoding="utf-8")
    return (ruta_c, ruta_r)


def test_vocabulario_se_relee_al_cambiar_la_directiva():
    """Añadir un curso al YAML surte efecto sin reiniciar: la caché es por mtime."""
    with tempfile.TemporaryDirectory() as tmp:
        original = dict(T._CACHE)
        try:
            rutas = _escribir_directivas(
                tmp,
                {"demo": _voc_demo()["demo"]},
                {"mirepo": {"repo": "org/mirepo", "etiqueta": "Mi repo"}},
            )
            voc = T.cargar_vocabulario(rutas=rutas)
            assert voc["error"] == ""
            assert set(voc["cursos"]) == {"demo"}
            # Segunda semana añadida al YAML: la huella (mtime/tamaño) cambió.
            rutas = _escribir_directivas(
                tmp, _voc_demo(), {"mirepo": {"repo": "org/mirepo", "etiqueta": "Mi repo"}}
            )
            voc2 = T.cargar_vocabulario(rutas=rutas)
            assert set(voc2["cursos"]) == {"demo", "demo_s2"}
            orden = T.preparar(8671067338, "/publicar demo_s2", CONFIG, SECRETO, AHORA, vocabulario=voc2)
            assert orden.codigo == 0
            assert orden.repo == "org/demo2"
            assert orden.etiqueta == "Demo S2"
        finally:
            T._CACHE.clear()
            T._CACHE.update(original)


def test_directiva_rota_conserva_la_ultima_buena_y_avisa():
    """Un YAML guardado a medias no deja mudo al bot: última buena + aviso."""
    with tempfile.TemporaryDirectory() as tmp:
        original = dict(T._CACHE)
        try:
            rutas = _escribir_directivas(
                tmp,
                {"demo": _voc_demo()["demo"]},
                {"mirepo": {"repo": "org/mirepo", "etiqueta": "Mi repo"}},
            )
            T.cargar_vocabulario(rutas=rutas)
            # YAML roto (guardado a mitad):
            Path(rutas[0]).write_text("allowed_courses: [rotisimo", encoding="utf-8")
            voc = T.cargar_vocabulario(rutas=rutas)
            assert set(voc["cursos"]) == {"demo"}, "la última versión buena sigue viva"
            assert voc["error"], "el motivo se declara, no se calla"
            orden = T.preparar(8671067338, "/publicar demo", CONFIG, SECRETO, AHORA, vocabulario=voc)
            assert orden.codigo == 0
            assert orden.aviso, "el operador debe saber que se usó la última buena"
            assert orden.aviso in T.resumen_telegram(orden, {"code": 0, "archivos": []})
            # Reparado (contenido distinto → otra huella): el aviso desaparece.
            arreglado = {"demo": dict(_voc_demo()["demo"], label="Demo (arreglado)")}
            rutas = _escribir_directivas(
                tmp, arreglado, {"mirepo": {"repo": "org/mirepo", "etiqueta": "Mi repo"}}
            )
            voc2 = T.cargar_vocabulario(rutas=rutas)
            assert voc2["error"] == ""
            orden2 = T.preparar(8671067338, "/publicar demo", CONFIG, SECRETO, AHORA, vocabulario=voc2)
            assert orden2.aviso == ""
        finally:
            T._CACHE.clear()
            T._CACHE.update(original)


def test_sin_version_buena_el_parser_rechaza_con_codigo_5():
    """Sin ninguna versión buena del vocabulario no se acepta nada (falla cerrado)."""
    original = dict(T._CACHE)
    T._CACHE.clear()
    T._CACHE.update({"huella": None, "vocabulario": T._VACIO})
    try:
        voc = T.cargar_vocabulario(rutas=("/no/existe.yaml", "/no/existe_tampoco.yaml"))
        assert voc["error"]
        assert not voc["cursos"] and not voc["repos"]
        orden = T.preparar(8671067338, "/publicar s02", CONFIG, SECRETO, AHORA, vocabulario=voc)
        assert orden.codigo == 5
        assert "no se pudo leer" in orden.motivo
    finally:
        T._CACHE.clear()
        T._CACHE.update(original)


def test_validadores_rechazan_formas_invalidas():
    """La forma se valida en cada carga: clave, repo, web_dir y colisiones."""

    def falla(fn, *args):
        try:
            fn(*args)
        except T.VocabularioError:
            return True
        return False

    assert falla(T.validar_cursos, None)  # sin allowed_courses
    assert falla(T.validar_cursos, {})  # vacío
    assert falla(T.validar_cursos, {"Demo": {"web_dir": "d", "repo": "o/d"}})  # clave mayúscula
    assert falla(T.validar_cursos, {"demo": {"repo": "o/d"}})  # sin web_dir
    assert falla(T.validar_cursos, {"demo": {"web_dir": "/etc", "repo": "o/d"}})  # absoluto
    assert falla(T.validar_cursos, {"demo": {"web_dir": "../x", "repo": "o/d"}})  # con ..
    assert falla(T.validar_cursos, {"demo": {"web_dir": "d", "repo": "sin-barra"}})
    assert falla(T.validar_repositorios, None)
    # Una forma correcta sí pasa y normaliza la etiqueta ausente a la clave.
    assert T.validar_repositorios({"electronica": {"repo": "o/e"}})["electronica"]["etiqueta"] == "electronica"
    # Colisión de claves entre las dos listas: un mensaje no sabría a cuál refersirse.
    try:
        T.vocabulario_de(
            {"allowed_courses": {"x": {"web_dir": "d", "repo": "o/x"}}},
            {"repositorios": {"x": {"repo": "o/x", "etiqueta": "x"}}},
        )
        colision = False
    except T.VocabularioError:
        colision = True
    assert colision


def test_config_gateway_se_relee_sin_reinicio():
    """`allowed_chat_ids` en caliente: cambiar el YAML no exige reiniciar."""
    G = _importar_gateway()
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "gateway.yaml"
        original = dict(G._CACHE_CONFIG)
        try:
            ruta.write_text(
                "configuration:\n  security:\n    allowed_chat_ids: [111]\n", encoding="utf-8"
            )
            cfg = G.load_config(str(ruta))
            assert G.chat_id_operador(cfg) == 111
            assert G.config_error() == ""
            # Otro celular: la lista cambia y se relee (tamaño distinto → huella).
            ruta.write_text(
                "configuration:\n  security:\n    allowed_chat_ids: [22222]\n", encoding="utf-8"
            )
            cfg2 = G.load_config(str(ruta))
            assert G.chat_id_operador(cfg2) == 22222
            # YAML roto a mitad: conserva la última buena y explica el motivo.
            ruta.write_text("configuration: [roto", encoding="utf-8")
            cfg3 = G.load_config(str(ruta))
            assert G.chat_id_operador(cfg3) == 22222
            assert G.config_error()
            # Recuperado: el error se limpia.
            ruta.write_text(
                "configuration:\n  security:\n    allowed_chat_ids: [333]\n", encoding="utf-8"
            )
            cfg4 = G.load_config(str(ruta))
            assert G.chat_id_operador(cfg4) == 333
            assert G.config_error() == ""
            # Sin versión buena la primera lectura sigue fallando ruidosamente.
            G._CACHE_CONFIG.clear()
            G._CACHE_CONFIG.update({"huella": None, "config": None, "error": ""})
            try:
                G.load_config(str(Path(tmp) / "no_existe.yaml"))
                assert False, "debe lanzar sin versión buena"
            except OSError:
                pass
        finally:
            G._CACHE_CONFIG.clear()
            G._CACHE_CONFIG.update(original)


def main() -> int:
    pruebas = [obj for nombre, obj in sorted(globals().items()) if nombre.startswith("test_")]
    fallos = 0
    for prueba in pruebas:
        try:
            prueba()
        except AssertionError as exc:
            fallos += 1
            print(f"FALLO {prueba.__name__}: {exc}")
        else:
            print(f"ok    {prueba.__name__}")
    print(f"\n{len(pruebas) - fallos}/{len(pruebas)} pruebas OK")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
