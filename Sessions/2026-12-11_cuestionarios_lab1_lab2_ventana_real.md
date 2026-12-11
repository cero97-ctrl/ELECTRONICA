# 2026-12-11 — cuestionarios_lab1_lab2_ventana_real

## Tema
Ventana REAL de los cuestionarios de Laboratorio I (SEMANA_05) y Laboratorio II
(SEMANA_02): hoy 2026-12-11, **08:00–09:00 VET** (`12:00Z–13:00Z`), 60 minutos.

## Contexto
- Las ventanas de ayer eran de prueba (Lab II 08:00–09:00 del 10-dic; Lab I
  13:00–14:00 del 10-dic) y ya vencieron: `/salud` de ambos daba «ya terminó».
- La máquina se reinició de nuevo esta madrugada 04:44 (la anterior: ayer
  11:36). El gateway arrancó solo, reanudó desde el offset persistido
  `617387245` y polléa sano; NTP sincronizado (`NTPSynchronized=yes`), que es
  lo que el guardián del cierre automático exige a las 07:50.
- Nóminas sin cambios desde ayer: Lab I 2 estudiantes (mtime 10-dic 12:23),
  Lab II 3 (mtime 09-dic; idéntica en la ruta raíz y en `SEMANA_02/fuentes/`).
  Los `/salud` confirman inscritas 2 y 3 — coinciden.
- Los dos repos de Pages estaban PRIVATE (404) y las claves de Telegram
  `lab1_s05` / `lab2_s02` vivas desde ayer.

## Decisiones (usuario)
1. Examen de **ambos cursos hoy a las 08:00 VET**, duración **60 minutos**.
2. Preparativos ejecutados según el procedimiento documentado en la bitácora
   del 10-dic (despliegue con `--inicio/--fin` + `--auto-ocultar`; el flip de
   las páginas a las 08:00, no antes — decisión del 2026-11-20).
3. **(05:1x) El flip a PUBLIC de las dos páginas lo hará el usuario desde
   Telegram a las 08:00** (`/publicar lab1_s05` + `/confirmar`, y lo mismo con
   `lab2_s02`) — mantiene la revisión humana del dry-run; no se usa
   automatización.
4. **(05:1x) La nómina está completa**: Lab I 2 estudiantes, Lab II 3; no
   hay cambios que aplicar a los secretos `CEDULAS`.

## Actividades
- **Preflight (05:00 VET)**: NTP ok · gateway activo (PID 859, NRestarts=0,
  offset reanudado) · nóminas 2/3 coincidiendo con `/salud` · repos PRIVATE.
- **Despliegue Lab I** (`env lab1_s5`): `status ok`, ventana
  `2026-12-11T12:00:00Z→13:00:00Z`, nómina 2, `auto_ocultar` **programada y
  guardada** (`ocultar_en 1796989800` = 07:50 VET, `sustituyo_pendiente
  False`).
- **Despliegue Lab II** (`env lab2_s2`): `status ok`, misma ventana, nómina 3,
  misma programación de ocultación (envolvente idéntica, no sobrescrita).
- **Verificación**: `/salud` de ambos → `abierta:false, motivo «todavía no
  empieza», inscritas 2 y 3`. Sonda `verificar_ventana_examen.py` de ambos →
  veredicto «ventana CERRADA» (correcto antes de la apertura), despliegues
  coinciden (sin código 4) y nómina aplicada (2/2, 3/3).

## Pendientes
- **07:50 VET**: el gateway oculta `electronica` solo (programada guardada;
  el guardián del reloj volverá a consultar NTP en el momento).
- **08:00 VET**: flip a PUBLIC de `cuestionarios-lab1-s05` y
  `cuestionarios-lab2-s02` — **lo hará el usuario desde Telegram** (decisión
  3). Al avisar el usuario, verificar journal + `gh` + HTTP de los dos repos.
- **Tras el examen (>09:00 VET)**: re-publicar `electronica`
  (`/publicar electronica` + `/confirmar` — la reapertura nunca se
  automatiza) y actas de ambos cursos cuando el usuario lo pida.
- Candidatos heredados (no bloquean): estudio de secretos en el journal
  (las líneas de error de red siguen escribiéndolo: 2 más anoche 21:24 y 2 a
  las 04:44); `/confirmar`-fija-ventana.
