# 2026-12-24 — tenstorrent_documentos_y_comparativa_3_capas

## Tema
Documentos sobre Tenstorrent: resumen de su arquitectura y comparativa con la
arquitectura de 3 capas de ELECTRONICA.

## Contexto
- El usuario preguntó primero por «Testorrent» (nombre equivocado) y luego
  corrigió a **Tenstorrent**, empresa de aceleradores de IA, núcleos Tensix,
  NoC/SRAM explícitas, pila open source (TT-Metalium, TT-NN, TT-Forge/TT-MLIR)
  e IP RISC-V Ascalon.
- La etiqueta «Arquitecto del Cómputo Determinista por Software» no se pudo
  verificar en línea: la búsqueda web devolvió HTTP 503 y tenstorrent.com
  respondió HTTP 429. Se documenta como lectura atribuida, no como lema oficial
  confirmado.
- El usuario pidió ejecutar los dos pasos propuestos y guardar cada uno como
  `.tex` + `.pdf` en `docs/`.

## Decisiones (usuario)
1. Ejecutar primero el contraste Tenstorrent vs. arquitectura de 3 capas y
   guardarlo como documento `.tex` + `.pdf` en `docs/`.
2. Ejecutar después el resumen de Tenstorrent y guardarlo también como `.tex` +
   `.pdf` en `docs/`.

## Actividades
- Creada la carpeta `docs/TENSTORRENT/`.
- Creado el generador determinista `execution/generar_doc_tenstorrent.py`, que
  importa `PREAMBULO_INFOGRAFIA` de `execution/estilo_infografia.py` (sin
  duplicar el preámbulo) y compila cada documento aislado en
  `.tmp/latex_build/<job>/` con `execution/compile_latex.py`.
- Generados los cuatro archivos:
  - `docs/TENSTORRENT/tenstorrent_determinismo_vs_electronica.{tex,pdf}` (4 págs.)
  - `docs/TENSTORRENT/tenstorrent_resumen_arquitectura.{tex,pdf}` (5 págs.)
- Verificación: 0 errores `!` en el `.log`, 0 `Overfull \hbox`, 0 solapes
  (`execution/verificar_pdf.py` → `status: ok` en ambos PDF) y sin hallazgos en
  `execution/verificar_texto.py`.

## Pendientes
- Contrastar en línea las especificaciones exactas de las generaciones
  (Grayskull, Wormhole, Blackhole) y el lema citado cuando los servicios web
  estén disponibles; los documentos ya incluyen una nota de fuentes y vigencia.
