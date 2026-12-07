#!/usr/bin/env python3
"""Capa 3: ventana de ocultación de un repo, con recordatorio de re-publicación.

Dos caminos, el mismo estado
----------------------------
1. Manual: `/ocultar electronica 60` oculta el repo (un paso, como siempre) y
   anota una ventana de 60 minutos.
2. Automático: el despliegue del Worker del cuestionario ya conoce la ventana
   del examen (`VENTANA_INICIO`/`VENTANA_FIN`, que son la única fuente de
   verdad). `programar()` la anota y `ocultar_si_toca()` oculta el repo
   `MARGEN_ANTES` minutos antes del inicio, sin que nadie mande un comando.

En ambos casos el bucle de *long polling* consulta `vencidas()` en cada ciclo y,
cuando el plazo vence, manda el recordatorio de re-publicar al mismo chat.

Simetría de los fallos (la razón de que sólo se automatice el cierre)
--------------------------------------------------------------------
Ocultar de más falla cerrado: el peor caso es que el material no esté visible
unos minutos. Publicar de más falla abierto: el peor caso es que el examen se
lea antes de tiempo. Por eso el automatismo sólo oculta; volver a público
sigue exigiendo `/publicar` + `/confirmar`.

Reloj de confianza (por qué el cierre puede esperar)
----------------------------------------------------
El cierre automático compara `ocultar_en` con `ahora`, y `ahora` es
`time.time()`: la hora del equipo. El 2026-12-07 S03 se cerró antes de tiempo
porque el RTC venía en hora local y 1h53m adelantado, así que al arrancar el
reloj del sistema nació 5h53m en el futuro y el primer ciclo del gateway ya
creyó que la hora había llegado. Los datos eran correctos; lo que falló fue
confiar en el reloj sin preguntar si estaba sincronizado.

`ocultar_si_toca` recibe `reloj_fiable` (en producción
`execution/reloj_sistema.py::reloj_fiable`, que consulta `NTPSynchronized`). Con
un reloj no confirmado:

  - el cierre **no** se ejecuta todavía: se anota `aplazado_desde` en la
    programada y se avisa UNA vez (no en cada ciclo de 30 s);
  - pasada `TOLERANCIA_RELOJ` (15 min) se ejecuta igual y se dice por qué. La
    asimetría manda: dejar el examen público por un reloj que nunca sincroniza
    es peor que cerrar temprano, que se deshace con `/publicar`;
  - una programada que *parece* caducada NO se borra (un reloj adelantado
    convierte «la ventana ya cerró» en una mentira) y se queda pendiente, con
    aviso, hasta que el reloj se pueda confirmar.

Sin sonda inyectada se asume reloj fiable, que es el comportamiento histórico y
el de las pruebas que no la pasan.

Por qué el recordatorio no lleva token
--------------------------------------
El token de `/confirmar` es un HMAC de `chat|clave|nonce` con una ventana de 900 s:
uno emitido al ocultar habría caducado mucho antes de que termine la ventana de
60 minutos. Además, el token autoriza un cambio a público *medido en ese momento*;
adelantarlo sería autorizar una barrera que nadie corrió. Por eso el recordatorio
sólo recuerda que hay que escribir `/publicar electronica`.

Estado
------
`.tmp/visibilidad_ventanas.json`, una vista derivada y borrable (el nombre no
empieza por `run_state_`, así que `estado_sesion.py` no la confunde con una vista
de corrida ni la purga):

    {"ventanas": {"electronica": {"clave": ..., "repo": ..., "etiqueta": ...,
                                  "chat_id": ..., "minutos": 60,
                                  "oculta_en": <epoch>, "vence": <epoch>}},
     "programadas": {"electronica": {"clave": ..., "repo": ..., "inicio": <epoch>,
                                     "fin": <epoch>, "ocultar_en": <epoch>,
                                     "intentos": 0, "env": "s2_azul"}}}

`ventanas` son recordatorios ya abiertos; `programadas` son ocultaciones que
aún no han ocurrido. Al ocultar, la programada se consume y se convierte en una
ventana normal, así que el recordatorio, los minutos restantes de `/estado` y la
cancelación al re-publicar siguen viviendo en un solo sitio.

La escritura es la de `run_state.escribir_vista` (temporal + fsync + rename), no
una segunda implementación del mismo baile.

Funciones puras: `minutos_de`, `crear`, `anotar`, `quitar`, `vencidas`,
`debe_cancelar`, `mensaje_recordatorio`, `instante_de`, `programar`,
`anotar_programada`, `quitar_programada`, `programada_de`, `debidas`,
`caducadas`, `aplazar_cierre`, `aplazar_caducada`. Con efectos: `cargar`,
`guardar`, `registrar`, `descartar`, `programar_en_disco`,
`descartar_programada` y `ocultar_si_toca` (este último sólo a través de los
callables que recibe: no importa ni red ni subprocesos).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

EXECUTION_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EXECUTION_DIR))

from run_state import escribir_vista  # noqa: E402

RAIZ = EXECUTION_DIR.parent
RUTA_POR_DEFECTO = RAIZ / ".tmp" / "visibilidad_ventanas.json"

#: Límites de la ventana. Uno como mínimo: un 0 sería un recordatorio que vence
#: antes de que el mensaje de confirmación llegue al chat. 1440 (24 h) es el
#: techo razonable para una jornada de exámenes; por encima, el operador está
#: usando el interruptor como modo permanente y eso es otra conversación.
MIN_MINUTOS = 1
MAX_MINUTOS = 1440

#: Minutos con que se oculta ANTES del inicio declarado del examen. El repo debe
#: estar privado cuando el primer alumno abra el enlace; 10 min cubren un
#: despliegue tardío y el desfase de reloj sin dejar el material oculto mucho
#: antes de una clase que puede retrasarse.
MARGEN_ANTES = 10

#: Reintentos del ocultamiento automático antes de rendirse y avisar en voz
#: alta. Mismo presupuesto que el resto del framework (máx 3): insistir para
#: siempre convertiría un fallo de `gh` en un mensaje cada 30 segundos.
MAX_INTENTOS = 3

#: Hueco máximo entre el fin de una ocultación programada y el inicio de la
#: siguiente para considerarlas la MISMA sesión de exámenes y fusionarlas en la
#: envolvente (los grupos rojo/azul/púrpura/legal se despliegan escalonados,
#: con minutos de diferencia). Por encima, son jornadas distintas y la nueva
#: SUSTITUYE a la anterior: fusionarlas dejaría el repo privado de un día para
#: otro, que es el modo permanente que el interruptor existe para evitar.
FUSION_MISMA_SESION = 2 * 3600

#: Cuánto se espera a que NTP confirme el reloj antes de cerrar igual. 15 min
#: cubren de sobra la corrección que sigue a un arranque (el fallo de S03 se
#: corrigió en segundos) y, si nunca llega, se cierra de todos modos: el fallo
#: abierto (examen público) es el caro. Se mide en segundos del reloj del
#: equipo, que es el único que hay; con un desfase constante la diferencia
#: transcurrida sigue siendo correcta.
TOLERANCIA_RELOJ = 15 * 60

#: Las horas se muestran en hora de Caracas (UTC−4, sin horario de verano) y no
#: en UTC: el operador lee los avisos desde el celular y escribe las horas del
#: aula. Un «13:45 UTC» le obliga a hacer la resta mentalmente a las 6 de la
#: mañana, y una hora mal restada en la puerta de un examen es un problema real.
ZONA_LOCAL = timezone(timedelta(hours=-4))


def minutos_de(texto: str) -> tuple[int | None, str]:
    """Interpreta el argumento de minutos. Devuelve `(minutos, motivo)`.

    Sólo dígitos ASCII: `int()` acepta `" 60"`, `"+60"`, `"6_0"` y `"60\\n"`, y
    un parser de comandos no debe ser más permisivo que el vocabulario que
    declara. Un `motivo` no vacío significa rechazo (y `minutos` es `None`).
    """
    crudo = (texto or "").strip()
    if not crudo.isascii() or not crudo.isdigit():
        return None, (
            f"minutos inválidos: {texto!r}; escribe un entero entre "
            f"{MIN_MINUTOS} y {MAX_MINUTOS}"
        )
    minutos = int(crudo)
    if not MIN_MINUTOS <= minutos <= MAX_MINUTOS:
        return None, (
            f"minutos fuera de rango: {minutos}; usa entre {MIN_MINUTOS} "
            f"y {MAX_MINUTOS}"
        )
    return minutos, ""


def crear(
    clave: str,
    repo: str,
    etiqueta: str,
    chat_id: int,
    minutos: int,
    ahora: float,
    *,
    vence: float | None = None,
) -> dict:
    """Ventana nueva. El vencimiento es una función de `ahora`, no del reloj.

    `vence` explícito lo usa el ocultamiento automático: ahí el plazo no es «60
    minutos desde ahora» sino el fin declarado de la ventana del examen, que ya
    se conoce. `minutos` sigue siendo el número que sale en el recordatorio.
    """
    if not MIN_MINUTOS <= int(minutos) <= MAX_MINUTOS:
        raise ValueError(f"minutos fuera de rango: {minutos}")
    oculta_en = float(ahora)
    limite = oculta_en + int(minutos) * 60 if vence is None else float(vence)
    if limite <= oculta_en:
        raise ValueError(
            f"el vencimiento ({limite}) no es posterior al ocultamiento ({oculta_en})"
        )
    return {
        "clave": clave,
        "repo": repo,
        "etiqueta": etiqueta,
        "chat_id": int(chat_id),
        "minutos": int(minutos),
        "oculta_en": oculta_en,
        "vence": limite,
    }


def instante_de(texto: str) -> tuple[float | None, str]:
    """ISO 8601 → epoch. Devuelve `(epoch, motivo)`; motivo no vacío = rechazo.

    Exige zona horaria. Una fecha sin zona (`2026-12-07T09:45:00`) es ambigua:
    el Worker la interpreta en la zona del proceso de Cloudflare y aquí en la
    del equipo, así que el repo se ocultaría a una hora y el examen empezaría a
    otra. Rechazarla es la única respuesta honesta.
    """
    crudo = (texto or "").strip()
    if not crudo:
        return None, "falta la fecha (ISO 8601, p. ej. 2026-12-07T13:45:00Z)"
    normalizado = crudo[:-1] + "+00:00" if crudo[-1] in "Zz" else crudo
    try:
        momento = datetime.fromisoformat(normalizado)
    except ValueError:
        return None, f"fecha inválida: {crudo!r}; usa ISO 8601 con zona (…Z)"
    if momento.tzinfo is None:
        return None, (
            f"la fecha {crudo!r} no declara zona horaria; sin ella, la hora del "
            "ocultamiento y la del examen no tienen por qué coincidir"
        )
    if momento.year < 2000:
        return None, f"fecha fuera de rango: {crudo!r}"
    return momento.timestamp(), ""


def programar(
    clave: str,
    repo: str,
    etiqueta: str,
    inicio: str,
    fin: str,
    *,
    ahora: float,
    margen: int = MARGEN_ANTES,
    env: str = "",
) -> tuple[dict | None, str]:
    """Ocultación programada a partir de la ventana del examen. No toca disco.

    `ocultar_en = inicio − margen`. No se recorta a `ahora` cuando el inicio ya
    pasó: la entrada se queda vencida y `ocultar_si_toca()` la ejecuta de
    inmediato. Así un equipo apagado a la hora del cierre produce un retraso de
    minutos (al arrancar), no un hueco de horas.
    """
    ini, motivo = instante_de(inicio)
    if ini is None:
        return None, motivo
    fm, motivo = instante_de(fin)
    if fm is None:
        return None, motivo
    if fm <= ini:
        return None, f"el fin ({fin}) no es posterior al inicio ({inicio})"
    if fm <= float(ahora):
        return None, f"la ventana ya terminó (fin {fin}); no hay nada que ocultar"
    return (
        {
            "clave": clave,
            "repo": repo,
            "etiqueta": etiqueta,
            "env": env,
            "inicio": ini,
            "fin": fm,
            "ocultar_en": ini - int(margen) * 60,
            "intentos": 0,
        },
        "",
    )


def _solo_ventanas(estado: dict) -> dict[str, dict]:
    ventanas = (estado or {}).get("ventanas")
    return ventanas if isinstance(ventanas, dict) else {}


def anotar(estado: dict, ventana: dict) -> dict:
    """Devuelve un estado NUEVO con la ventana de esa clave (reemplaza la previa).

    Puro: no muta el argumento. Un `/ocultar electronica 90` sobre una ventana de
    60 pendiente la sustituye; quedarse con la más corta avisaría demasiado
    pronto y quedarse con la más larga perdería el cierre que el usuario pidió.
    """
    nuevo = dict(estado or {})
    ventanas = dict(_solo_ventanas(estado))
    ventanas[str(ventana["clave"])] = dict(ventana)
    nuevo["ventanas"] = ventanas
    nuevo.pop("_problema", None)
    return nuevo


def quitar(estado: dict, clave: str) -> dict:
    """Devuelve un estado NUEVO sin la ventana de esa clave. Puro."""
    nuevo = dict(estado or {})
    ventanas = dict(_solo_ventanas(estado))
    ventanas.pop(str(clave), None)
    nuevo["ventanas"] = ventanas
    return nuevo


def vencidas(estado: dict, ahora: float) -> list[dict]:
    """Ventanas cuyo plazo ya se cumplió, ordenadas por vencimiento y clave.

    El borde es `vence <= ahora`: a la hora exacta el plazo está cumplido. El
    orden es estable (no depende del orden de inserción del dict) para que dos
    vencidas a la vez salgan siempre en el mismo orden.
    """
    lista = [
        dict(ventana)
        for ventana in _solo_ventanas(estado).values()
        if isinstance(ventana, dict) and float(ventana.get("vence", 0)) <= float(ahora)
    ]
    lista.sort(key=lambda v: (float(v.get("vence", 0)), str(v.get("clave", ""))))
    return lista


def ventana_de(estado: dict, clave: str) -> dict | None:
    """La ventana anotada para esa clave, o `None`. Puro.

    Devuelve una copia: quien la formatee puede añadirle campos derivados (por
    ejemplo los minutos restantes) sin tocar el estado en memoria.
    """
    ventana = _solo_ventanas(estado).get(str(clave))
    return dict(ventana) if isinstance(ventana, dict) else None


# ── Ocultaciones programadas ────────────────────────────────────────────────
def _solo_programadas(estado: dict) -> dict[str, dict]:
    programadas = (estado or {}).get("programadas")
    return programadas if isinstance(programadas, dict) else {}


def _poner_programada(estado: dict, programada: dict) -> dict:
    """Estado NUEVO con esa programada tal cual (sin fusionar). Puro."""
    nuevo = dict(estado or {})
    programadas = dict(_solo_programadas(estado))
    programadas[str(programada["clave"])] = dict(programada)
    nuevo["programadas"] = programadas
    nuevo.pop("_problema", None)
    return nuevo


def anotar_programada(estado: dict, programada: dict, ahora: float) -> dict:
    """Estado NUEVO con la programada, fusionando con la previa si es la misma sesión.

    Desplegar los cuatro grupos de un mismo examen produce cuatro ventanas casi
    iguales: quedarse con la última dejaría fuera al grupo que empieza antes. Se
    toma la envolvente (`min(inicio)`, `max(fin)`), que es justo lo que necesita
    el repo, que es uno solo para todos los grupos.

    Dos casos NO se fusionan, porque fusionar alargaría la clausura sin motivo:
      - una programada ya consumida o vencida (`fin <= ahora`): la nueva es la
        única vigente;
      - otra a más de `FUSION_MISMA_SESION` (otra jornada): la nueva SUSTITUYE a
        la anterior. Es un fail-open raro (desplegar dos exámenes futuros a la
        vez pierde la clausura del primero), pero es la intención explícita del
        operador al redesplegar, y `programar_en_disco` lo avisa.
    """
    anterior = _solo_programadas(estado).get(str(programada["clave"]))
    if not isinstance(anterior, dict):
        return _poner_programada(estado, programada)
    try:
        fin_previo = float(anterior.get("fin", 0))
    except (TypeError, ValueError):
        return _poner_programada(estado, programada)
    if fin_previo <= float(ahora):
        return _poner_programada(estado, programada)
    if float(programada["inicio"]) - fin_previo > FUSION_MISMA_SESION:
        return _poner_programada(estado, programada)
    fusionada = dict(programada)
    fusionada["inicio"] = min(float(anterior.get("inicio", 0)), float(programada["inicio"]))
    fusionada["fin"] = max(fin_previo, float(programada["fin"]))
    fusionada["ocultar_en"] = min(
        float(anterior.get("ocultar_en", 0)), float(programada["ocultar_en"])
    )
    fusionada["intentos"] = 0
    return _poner_programada(estado, fusionada)


def sustituye_pendiente(estado: dict, programada: dict, ahora: float) -> bool:
    """True si anotar `programada` DESCARTA una previa aún vigente (fail-open).

    Sólo es cierto cuando hay una programada sin consumir de una jornada
    distinta: la nueva la reemplaza y el examen anterior se quedaría sin
    clausura automática. El despliegue lo usa para avisar al operador en vez de
    perder la ventana en silencio.
    """
    anterior = _solo_programadas(estado).get(str(programada["clave"]))
    if not isinstance(anterior, dict):
        return False
    try:
        fin_previo = float(anterior.get("fin", 0))
    except (TypeError, ValueError):
        return False
    if fin_previo <= float(ahora):
        return False  # ya consumida/vencida: no se pierde nada vigente
    return float(programada["inicio"]) - fin_previo > FUSION_MISMA_SESION


def quitar_programada(estado: dict, clave: str) -> dict:
    """Estado NUEVO sin la programada de esa clave. Puro."""
    nuevo = dict(estado or {})
    programadas = dict(_solo_programadas(estado))
    programadas.pop(str(clave), None)
    nuevo["programadas"] = programadas
    return nuevo


def programada_de(estado: dict, clave: str) -> dict | None:
    """La ocultación pendiente para esa clave, o `None`. Puro (devuelve copia)."""
    programada = _solo_programadas(estado).get(str(clave))
    return dict(programada) if isinstance(programada, dict) else None


def debidas(estado: dict, ahora: float) -> list[dict]:
    """Ocultaciones que ya toca ejecutar, ordenadas por hora y clave.

    El borde es `ocultar_en <= ahora`. Se excluyen las que ya cerraron
    (`fin <= ahora`): si el equipo estuvo apagado toda la prueba, ocultar el
    repo a toro pasado no protege nada y sí desconcierta.
    """
    lista = []
    for programada in _solo_programadas(estado).values():
        if not isinstance(programada, dict):
            continue
        try:
            ocultar_en = float(programada.get("ocultar_en", 0))
            fin = float(programada.get("fin", 0))
        except (TypeError, ValueError):
            continue
        if ocultar_en <= float(ahora) < fin:
            lista.append(dict(programada))
    lista.sort(key=lambda p: (float(p.get("ocultar_en", 0)), str(p.get("clave", ""))))
    return lista


def caducadas(estado: dict, ahora: float) -> list[dict]:
    """Ocultaciones cuya ventana cerró sin haberse ejecutado. Puro.

    Existen para poder avisar de ellas una vez y borrarlas: una programada que
    se queda para siempre en el estado no oculta nada y hace creer que sí.
    """
    lista = []
    for programada in _solo_programadas(estado).values():
        if not isinstance(programada, dict):
            continue
        try:
            fin = float(programada.get("fin", 0))
        except (TypeError, ValueError):
            continue
        if fin <= float(ahora):
            lista.append(dict(programada))
    lista.sort(key=lambda p: (float(p.get("fin", 0)), str(p.get("clave", ""))))
    return lista


def _epoch(valor) -> float | None:
    """Un epoch guardado en el estado, o `None` si no es un número usable. Puro."""
    if valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def aplazar_cierre(
    programada: dict, ahora: float, *, fiable: bool, motivo: str = ""
) -> tuple[dict | None, str]:
    """Decide si el cierre automático espera a que el reloj sea de fiar. Puro.

    Devuelve `(programada_actualizada, aviso)` con tres desenlaces:

      - `(None, "")`     → el reloj es de fiar (o la espera se agotó): ejecuta ya;
      - `(nueva, aviso)` → aplázalo. `nueva` lleva `aplazado_desde` (ancla del
        plazo) y `aplazamientos` (telemetría); `aviso` NO es vacío sólo la
        primera vez, porque el bucle pasa cada ~30 s y avisar en cada pasada
        convertiría un reloj desincronizado en una tormenta de mensajes;
      - `(None, aviso)`  → se agotó `TOLERANCIA_RELOJ`: ejecuta igual y di por
        qué. El fallo abierto (examen público) es el caro.

    Un reloj que se corrige HACIA ATRÁS (NTP devuelve la hora al pasado) deja un
    `ahora - aplazado_desde` negativo: se reancla el plazo en vez de esperar
    para siempre, porque el ancla pertenecía a la escala de tiempo anterior.
    """
    if fiable:
        return None, ""
    desde = _epoch(programada.get("aplazado_desde"))
    if desde is None:
        nueva = dict(programada, aplazado_desde=float(ahora), aplazamientos=1)
        return nueva, mensaje_reloj_aplazado(programada, motivo)
    transcurrido = float(ahora) - desde
    if transcurrido < 0:
        return dict(programada, aplazado_desde=float(ahora)), ""
    if transcurrido < TOLERANCIA_RELOJ:
        intentos = int(programada.get("aplazamientos", 0)) + 1
        return dict(programada, aplazamientos=intentos), ""
    return None, mensaje_reloj_rendido(programada, motivo)


def aplazar_caducada(
    programada: dict, ahora: float, *, fiable: bool, motivo: str = ""
) -> tuple[dict | None, str]:
    """Con un reloj dudoso, «la ventana ya cerró» no es un dato. Puro.

    Devuelve `(programada_actualizada, aviso)`:

      - `(None, "")`     → reloj de fiar: dala por caducada (aviso y borrado);
      - `(nueva, aviso)` → consérvala. Un reloj adelantado hace que `fin <= ahora`
        sea cierto mucho antes de la hora real; borrar la programada ahí la
        pierde para siempre y deja el examen público sin que nadie lo note.

    Aquí NO hay tolerancia: conservar no hace daño (sólo ocupa una entrada en el
    estado y lo dice `/estado`), mientras que borrar sí es irreversible.
    """
    if fiable:
        return None, ""
    if _epoch(programada.get("aplazado_desde")) is not None:
        return dict(programada), ""
    return (
        dict(programada, aplazado_desde=float(ahora), aplazamientos=1),
        mensaje_caducada_dudosa(programada, motivo),
    )


def minutos_restantes(ventana: dict, ahora: float) -> int:
    """Minutos que faltan, redondeando hacia arriba. 0 si ya venció. Puro.

    `ceil` y no `floor` a propósito: con 30 s por delante decir «queda 1 min» es
    cierto y decir «queda 0 min» suena a que ya venció. Al revés que `vencidas`,
    aquí no hay borde ambiguo: si queda algo, queda.
    """
    faltan = float(ventana.get("vence", 0)) - float(ahora)
    if faltan <= 0:
        return 0
    return int(-(-faltan // 60))


def debe_cancelar(accion: str, resultado: dict) -> bool:
    """True si la orden deja el repo público: la ventana ya no tiene sentido.

    Sin esto, re-publicar a mano antes del plazo produciría un recordatorio
    falso («sigue privado») cinco minutos después de haberlo publicado.
    """
    return (
        accion == "confirmar"
        and int(resultado.get("code", 1)) == 0
        and resultado.get("visibilidad") == "public"
    )


def instante(epoch: float) -> str:
    """Hora legible en hora de Caracas (UTC−4), sin adornos de markdown."""
    momento = datetime.fromtimestamp(float(epoch), tz=ZONA_LOCAL)
    return momento.strftime("%Y-%m-%d %H:%M (hora de Caracas)")


def mensaje_recordatorio(ventana: dict) -> str:
    """Texto del aviso. Sin token y sin rutas: sólo qué hacer a continuación.

    Sin marcas de markdown a propósito: el gateway envía estos mensajes con
    `parse_mode=None`, así que los asteriscos se verían literales.
    """
    clave = ventana.get("clave", "?")
    etiqueta = ventana.get("etiqueta") or ventana.get("repo", "?")
    minutos = ventana.get("minutos", "?")
    return (
        f"⏰ Ventana cumplida — {etiqueta}\n"
        f"Se ocultó hace {minutos} min y el plazo venció a las "
        f"{instante(ventana.get('vence', 0))}.\n"
        "Sigue en private: la URL responde 404.\n"
        f"Para volver a público: /publicar {clave} y después "
        f"/confirmar {clave} <token>."
    )


def mensaje_ocultado(programada: dict, ventana: dict | None, ahora: float) -> str:
    """Confirmación del cierre automático: qué se ocultó, hasta cuándo y qué sigue.

    El aviso es obligatorio, no cortesía: el operador no está mirando la
    pantalla y un automatismo silencioso que falla (o que acierta) deja el repo
    en un estado que nadie conoce.
    """
    clave = programada.get("clave", "?")
    etiqueta = programada.get("etiqueta") or programada.get("repo", "?")
    desde = (
        "ahora (la hora de ocultar ya había pasado)"
        if float(programada.get("ocultar_en", 0)) < float(ahora)
        else f"a las {instante(programada.get('ocultar_en', 0))}"
    )
    lineas = [
        f"🔒 Oculté automáticamente — {etiqueta}",
        f"Ventana del examen: {instante(programada.get('inicio', 0))} → "
        f"{instante(programada.get('fin', 0))}",
        f"Repo en private desde {desde}.",
    ]
    if isinstance(ventana, dict):
        lineas.append(
            f"⏰ Recordatorio de re-publicar a las {instante(ventana.get('vence', 0))}."
        )
    else:
        lineas.append(
            "⚠️ No pude guardar el recordatorio de re-publicar: acuérdate de "
            f"/publicar {clave} al terminar."
        )
    lineas.append(f"Para volver a público: /publicar {clave}")
    return "\n".join(lineas)


def mensaje_programada(programada: dict) -> str:
    """Una línea para `/estado`: cuándo se ocultará solo y hasta cuándo."""
    return (
        f"Ocultación automática: {instante(programada.get('ocultar_en', 0))}, "
        f"ventana hasta las {instante(programada.get('fin', 0))}"
    )


def mensaje_caducada(programada: dict) -> str:
    """La ventana cerró sin que el repo llegara a ocultarse. Se dice, no se calla."""
    clave = programada.get("clave", "?")
    etiqueta = programada.get("etiqueta") or programada.get("repo", "?")
    return (
        f"⚠️ No llegué a ocultar — {etiqueta}\n"
        f"La ventana cerró a las {instante(programada.get('fin', 0))} y el repo "
        "siguió público todo el tiempo.\n"
        "Revisa si el equipo estaba encendido; la ocultación automática no se "
        f"repite. Para el próximo examen basta con redesplegar el Worker "
        "o usar /ocultar " + str(clave) + "."
    )


def mensaje_fallo(programada: dict, resultado: dict, intentos: int) -> str:
    """Fallo del ocultamiento. Si es el último intento, lo dice con todas las letras."""
    clave = programada.get("clave", "?")
    etiqueta = programada.get("etiqueta") or programada.get("repo", "?")
    motivo = resultado.get("message") or f"código {resultado.get('code', '?')}"
    if intentos < MAX_INTENTOS:
        return (
            f"⚠️ No pude ocultar {etiqueta} (intento {intentos} de "
            f"{MAX_INTENTOS}): {motivo}. Reintento en el próximo ciclo."
        )
    return (
        f"❌ No pude ocultar {etiqueta} tras {intentos} intentos: {motivo}\n"
        f"EL REPO SIGUE EN PUBLIC. Ocúltalo a mano: /ocultar {clave}"
    )


def _motivo_reloj(motivo: str) -> str:
    """El motivo, o una frase neutra si la sonda no dio ninguno."""
    return (motivo or "").strip() or "el reloj del sistema no está confirmado"


def mensaje_reloj_aplazado(programada: dict, motivo: str) -> str:
    """Primer aplazamiento: qué pasó, cuánto se espera y qué se hará después.

    Texto plano (el gateway envía con `parse_mode=None`) y con horas en zona de
    Caracas, como el resto de avisos del interruptor.
    """
    clave = programada.get("clave", "?")
    etiqueta = programada.get("etiqueta") or programada.get("repo", "?")
    return (
        f"⏱ No oculté todavía — {etiqueta}\n"
        f"El reloj de este equipo no está confirmado: {_motivo_reloj(motivo)}.\n"
        "Con un reloj adelantado el cierre puede dispararse antes de tiempo. "
        f"Espero a que NTP lo sincronice, hasta {TOLERANCIA_RELOJ // 60} min.\n"
        f"Ventana declarada: {instante(programada.get('inicio', 0))} → "
        f"{instante(programada.get('fin', 0))}.\n"
        f"Si el repo sigue público cuando empiece el examen, ocúltalo tú: "
        f"/ocultar {clave}."
    )


def mensaje_reloj_rendido(programada: dict, motivo: str) -> str:
    """Se agotó la espera: se cierra igual y se dice por qué (no es silencio)."""
    clave = programada.get("clave", "?")
    etiqueta = programada.get("etiqueta") or programada.get("repo", "?")
    return (
        f"⚠️ Reloj sin sincronizar tras {TOLERANCIA_RELOJ // 60} min "
        f"({_motivo_reloj(motivo)}): oculto {etiqueta} de todos modos.\n"
        "Dejar el examen público es peor que cerrar antes de tiempo, pero si el "
        "equipo va adelantado este cierre puede ser prematuro: comprueba "
        f"/estado {clave} y, si aún no toca, /publicar {clave}."
    )


def mensaje_caducada_dudosa(programada: dict, motivo: str) -> str:
    """No se borra una programada «caducada» cuando el reloj no es de fiar."""
    clave = programada.get("clave", "?")
    etiqueta = programada.get("etiqueta") or programada.get("repo", "?")
    return (
        f"⚠️ No doy por cerrada la ventana de {etiqueta}: el reloj no está "
        f"confirmado ({_motivo_reloj(motivo)}) y «ya pasó» puede ser un desfase.\n"
        f"La dejo pendiente: si NTP sincroniza, se ocultará sola. "
        f"Mira /estado {clave} antes de darla por perdida."
    )


def cargar(ruta: Path | None = None) -> dict:
    """Lee el estado. Un fichero ausente o roto NO tumba el gateway.

    Un estado corrupto devuelve `{"ventanas": {}, "programadas": {}, "_problema":
    "..."}`: se pierden el recordatorio y la ocultación programada (y se dice),
    pero el servicio sigue atendiendo comandos. Lo contrario —reventar el bucle
    de polling por un JSON a medias— dejaría el bot sordo justo cuando hay un
    repo oculto esperando volver a público.
    """
    vacio = {"ventanas": {}, "programadas": {}}
    destino = Path(ruta) if ruta is not None else RUTA_POR_DEFECTO
    try:
        datos = json.loads(destino.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return vacio
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {**vacio, "_problema": f"estado ilegible ({exc})"}
    if not isinstance(datos, dict):
        return {**vacio, "_problema": "el estado no es un objeto JSON"}
    if not isinstance(datos.get("ventanas", {}), dict):
        return {**vacio, "_problema": "'ventanas' no es un objeto"}
    if not isinstance(datos.get("programadas", {}), dict):
        return {**vacio, "_problema": "'programadas' no es un objeto"}
    datos.setdefault("ventanas", {})
    datos.setdefault("programadas", {})
    return datos


def guardar(estado: dict, ruta: Path | None = None) -> bool:
    """Escribe el estado de forma atómica. Devuelve si lo consiguió."""
    destino = Path(ruta) if ruta is not None else RUTA_POR_DEFECTO
    limpio = {k: v for k, v in (estado or {}).items() if k != "_problema"}
    limpio.setdefault("ventanas", {})
    limpio.setdefault("programadas", {})
    return escribir_vista(destino, limpio)


def registrar(
    clave: str,
    repo: str,
    etiqueta: str,
    chat_id: int,
    minutos: int,
    ahora: float,
    ruta: Path | None = None,
    *,
    vence: float | None = None,
) -> dict | None:
    """Anota la ventana y la persiste. `None` si no se pudo guardar.

    Devolver `None` importa: quien llama debe decir «no pude programar el
    recordatorio», no callarse. Un aviso que se cree programado y no existe es
    peor que no ofrecerlo.
    """
    ventana = crear(clave, repo, etiqueta, chat_id, minutos, ahora, vence=vence)
    estado = anotar(cargar(ruta), ventana)
    if not guardar(estado, ruta):
        return None
    return ventana


def programar_en_disco(
    clave: str,
    repo: str,
    etiqueta: str,
    inicio: str,
    fin: str,
    *,
    ahora: float,
    margen: int = MARGEN_ANTES,
    env: str = "",
    ruta: Path | None = None,
) -> tuple[dict | None, str]:
    """`programar()` + persistencia. Devuelve `(programada, motivo)`.

    `programada` es la que quedó GUARDADA (la envolvente si se fusionó con una
    previa de la misma sesión), con un campo extra `sustituyo_pendiente` que
    dice si al anotarla se descartó una clausura aún vigente de otra jornada
    (fail-open raro que el despliegue debe avisar). Un `motivo` no vacío
    significa que NO quedó nada programado, y quien llama tiene que decirlo: es
    lo que impide creer que el examen se ocultará solo cuando nadie lo hará.
    """
    programada, motivo = programar(
        clave, repo, etiqueta, inicio, fin, ahora=ahora, margen=margen, env=env
    )
    if programada is None:
        return None, motivo
    previo = cargar(ruta)
    sustituyo = sustituye_pendiente(previo, programada, ahora)
    estado = anotar_programada(previo, programada, ahora)
    if not guardar(estado, ruta):
        return None, "no pude guardar la programación en el estado (disco)"
    guardada = programada_de(estado, clave) or programada
    guardada["sustituyo_pendiente"] = sustituyo
    return guardada, ""


def descartar_programada(clave: str, ruta: Path | None = None) -> bool:
    """Quita la programada de esa clave. Idempotente."""
    estado = cargar(ruta)
    if str(clave) not in _solo_programadas(estado):
        return True
    return guardar(quitar_programada(estado, clave), ruta)


def _ventana_del_cierre(programada: dict, ahora: float, chat_id: int) -> dict | None:
    """Recordatorio de re-publicar a la hora de cierre, o `None` si no aplica."""
    fin = float(programada.get("fin", 0))
    faltan = fin - float(ahora)
    # Fuera del rango que `crear` admite: la ventana ya cerró o dura más de un
    # día (otra conversación, y `crear` la rechazaría).
    if faltan < MIN_MINUTOS * 60 or faltan > MAX_MINUTOS * 60:
        return None
    return crear(
        clave=str(programada["clave"]),
        repo=str(programada["repo"]),
        etiqueta=str(programada.get("etiqueta", "")),
        chat_id=chat_id,
        minutos=int(-(-faltan // 60)),
        ahora=ahora,
        vence=fin,
    )


def _leer_reloj(reloj_fiable) -> tuple[bool, str]:
    """Interpreta la sonda del reloj. Sin sonda, se asume fiable (histórico).

    Una sonda que lanza se trata como «no confirmado» en vez de propagarse: el
    cierre automático es la última red de un examen y no puede caerse porque
    `timedatectl` no esté instalado.
    """
    if reloj_fiable is None:
        return True, ""
    try:
        resultado = reloj_fiable()
    except Exception as exc:  # noqa: BLE001 — una sonda rota no tumba el bucle
        return False, f"la sonda del reloj lanzó: {exc}"
    if isinstance(resultado, tuple) and len(resultado) == 2:
        return bool(resultado[0]), str(resultado[1] or "")
    return bool(resultado), ""


def ocultar_si_toca(
    ahora: float,
    *,
    ocultar,
    consultar,
    avisar,
    chat_id: int,
    ruta: Path | None = None,
    reloj_fiable=None,
) -> dict:
    """Ejecuta las ocultaciones vencidas y avisa de cada una. Efectos inyectados.

    `ocultar(programada) -> dict` debe devolver `{"code": 0, ...}` en éxito y usar
    `programada["repo"]`. `consultar(repo) -> {"visibilidad": ...}` evita ocultar
    lo que ya está privado (y abre igualmente el recordatorio). `avisar(chat_id,
    texto, parse_mode=None)` es el envío; se llama siempre, también al fallar,
    porque el fallo silencioso es el que deja el repo público sin que nadie lo
    sepa.

    `reloj_fiable() -> (bool, motivo)` es la sonda del reloj (en producción
    `execution/reloj_sistema.py::reloj_fiable`). Sin ella se asume fiable, que es
    el comportamiento de siempre; con ella, un reloj no confirmado aplaza el
    cierre (`aplazar_cierre`) y conserva las programadas que sólo *parecen*
    caducadas (`aplazar_caducada`), porque un reloj adelantado hace que «ya
    pasó» sea mentira.

    Idempotente entre ciclos: la programada se consume al ejecutarse (se
    convierte en una ventana normal) y se borra. Si persistir falla, el
    siguiente ciclo la repite; el coste es un aviso duplicado, no un repo
    expuesto.
    """
    estado = cargar(ruta)
    fiable, motivo_reloj = _leer_reloj(reloj_fiable)
    resumen = {
        "problema": estado.get("_problema", ""),
        "ocultados": 0,
        "fallos": 0,
        "caducadas": 0,
        "aplazadas": 0,
        "reloj_fiable": fiable,
        "motivo_reloj": motivo_reloj,
    }

    for programada in caducadas(estado, ahora):
        aplazada, aviso = aplazar_caducada(
            programada, ahora, fiable=fiable, motivo=motivo_reloj
        )
        if aviso:
            _avisar(avisar, chat_id, aviso)
        if aplazada is not None:
            estado = _poner_programada(estado, aplazada)
            resumen["aplazadas"] += 1
            continue
        _avisar(avisar, chat_id, mensaje_caducada(programada))
        estado = quitar_programada(estado, programada.get("clave"))
        resumen["caducadas"] += 1
    if resumen["caducadas"] or resumen["aplazadas"]:
        guardar(estado, ruta)

    for programada in debidas(estado, ahora):
        aplazada, aviso = aplazar_cierre(
            programada, ahora, fiable=fiable, motivo=motivo_reloj
        )
        if aviso:
            _avisar(avisar, chat_id, aviso)
        if aplazada is not None:
            estado = _poner_programada(estado, aplazada)
            resumen["aplazadas"] += 1
            guardar(estado, ruta)
            continue
        resultado = _ejecutar_ocultar(programada, consultar, ocultar)
        if int(resultado.get("code", 1)) != 0:
            intentos = int(programada.get("intentos", 0)) + 1
            if intentos >= MAX_INTENTOS:
                estado = quitar_programada(estado, programada.get("clave"))
                resumen["fallos"] += 1
            else:
                estado = _poner_programada(estado, dict(programada, intentos=intentos))
            guardar(estado, ruta)
            _avisar(avisar, chat_id, mensaje_fallo(programada, resultado, intentos))
            continue

        ventana = _ventana_del_cierre(programada, ahora, chat_id)
        estado = quitar_programada(estado, programada.get("clave"))
        if ventana is not None:
            estado = anotar(estado, ventana)
        guardar(estado, ruta)
        _avisar(avisar, chat_id, mensaje_ocultado(programada, ventana, ahora))
        resumen["ocultados"] += 1

    return resumen


def _ejecutar_ocultar(programada: dict, consultar, ocultar) -> dict:
    """Oculta el repo salvo que ya esté privado. Un fallo de lectura no salta la ocultación.

    Una excepción del ocultador se convierte en resultado de fallo: si se
    propagara, `intentos` no crecería jamás y el reintento sería infinito y
    sin avisos, que es justo lo que MAX_INTENTOS existe para acotar.
    """
    repo = str(programada.get("repo", ""))
    try:
        actual = consultar(repo) if consultar else None
    except Exception:  # noqa: BLE001 — no poder leer no es excusa para no ocultar
        actual = None
    if isinstance(actual, dict) and actual.get("visibilidad") == "private":
        return {"code": 0, "visibilidad": "private", "ya_estaba": True}
    try:
        resultado = ocultar(programada)
    except Exception as exc:  # noqa: BLE001 — acotar el reintento, no propagar
        return {"code": 4, "message": f"el ocultador lanzó: {exc}"}
    return resultado if isinstance(resultado, dict) else {"code": 0}



def _avisar(avisar, chat_id: int, texto: str) -> None:
    """Envía sin propagar el fallo: el ocultamiento ya ocurrió y es lo que importa."""
    try:
        avisar(chat_id, texto, parse_mode=None)
    except Exception:  # noqa: BLE001 — un aviso perdido no deshace el cierre
        pass


def descartar(clave: str, ruta: Path | None = None) -> bool:
    """Quita la ventana de esa clave. Idempotente: no falla si no existía."""
    estado = cargar(ruta)
    if str(clave) not in _solo_ventanas(estado):
        return True
    return guardar(quitar(estado, clave), ruta)
