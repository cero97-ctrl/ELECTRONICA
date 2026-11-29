# Paquete del estudiante — Semana 03

**Ciberseguridad Aplicada · Fase 1 · Marco legal, ético y normativo**

Material listo para entregar a los cuatro grupos. Los PDF `01` a `07` se generan
desde `cursos/CYBERSEGURIDAD/curso.yaml` y son copias byte-idénticas de los
artefactos canónicos: **no se editan a mano**. El aviso `00` es un borrador
puntual, no aprobado ni enviado.

## Contenido

| Archivo | Para qué sirve |
| --- | --- |
| `00_mensaje_whatsapp_semana_03_BORRADOR.pdf` | Borrador del aviso para el grupo. **Pendiente de aprobación: no enviar.** |
| `01_instrucciones_semana_03.pdf` | Instrucciones paso a paso, rol de cada grupo, qué se entrega y cómo se corrige. |
| `02_practica_03.pdf` | Enunciado de la práctica «Carta de autorización y análisis de caso». |
| `03_rol_rojo_grupo_1.pdf` | Ejemplo del rol Rojo: alcance, activos y reglas de enfrentamiento. |
| `04_rol_azul_grupo_2.pdf` | Ejemplo del rol Azul: autorización con límites verificables. |
| `05_rol_purpura_grupo_3.pdf` | Ejemplo del rol Púrpura: trazabilidad de la prueba y aviso de hallazgos. |
| `06_legal_reporte_grupo_4.pdf` | Ejemplo del rol Legal y reporte: tipificación, admisibilidad y código de ética. |
| `07_guia_teorica_03.pdf` | Guía de estudio de los seis temas de la semana (tipificación, autorización, reglas de enfrentamiento, marcos, OWASP y custodia). |

El borrador `00_mensaje_whatsapp_semana_03_BORRADOR.{tex,pdf}` es el único
archivo de la carpeta que no se deriva de `curso.yaml`. Se materializó con el
mismo preámbulo infográfico del paquete de la semana 02; el texto está marcado
como no aprobado dentro del propio PDF.

Los cuatro ejemplos son **modelos de trabajo**, no la entrega: cambian el énfasis
según el rol, pero todos los grupos resuelven la misma práctica en su propio
repositorio y laboratorio.

## Antes de empezar

1. Comprobar que el repositorio privado del grupo tiene la carpeta `semana_03/`.
2. Leer la retroalimentación de la semana 02 y corregir lo pendiente.
3. Tener la plantilla de autorización y la normativa en PDF a mano.
4. Confirmar que el objetivo del laboratorio y la ventana de pruebas están
   definidos **antes** de la primera conexión.

## Entrega y corte

- **Corte:** domingo 23:59 de la semana correspondiente. Lo que se suba después
  no se corrige.
- **Commit:** uno por entrega, con mensaje `semana 03: <entregable>`.
- **Entregable:** autorización firmada, análisis del caso y código de ética
  firmado **por cada estudiante**.

Estructura obligatoria dentro del repositorio del grupo:

```
README.md                 integrantes, roles y tabla de semanas entregadas
semana_03/informe.md      o informe.pdf con el entregable
semana_03/scripts/        código con type hints y docstrings
semana_03/evidencia/      salidas reales, capturas y hashes anonimizados
semana_03/README.md       resumen de lo hecho y de lo que no se pudo verificar
```

## Reglas que se verifican al corregir

La práctica suma 10 puntos según los cinco criterios del descriptor:

| Criterio | Peso |
| --- | ---: |
| Alcance explícito con inclusiones y exclusiones | 3.0 |
| Reglas de enfrentamiento operativas | 2.5 |
| Tipificación correcta de las conductas del caso | 2.0 |
| Juicio fundamentado sobre admisibilidad de la evidencia | 1.5 |
| Código de ética firmado individualmente | 1.0 |

Reglas de privacidad y trazabilidad que se comprueban igual que en semanas
anteriores:

- Nada de secretos, tokens ni contraseñas en el repositorio: las claves van en
  `.env` ignorado.
- Nada de imágenes de disco, muestras de malware ni binarios: solo hashes y enlaces.
- Evidencia anonimizada: sin datos personales de terceros ni credenciales reales.
- La carta firmada lleva su hash calculado sobre la versión aprobada; un cambio
  posterior exige una autorización nueva.
- Cada hallazgo lleva su salida cruda o su hash, que permiten reproducirlo.
- La práctica cuenta como entregada solo si está en el repositorio antes del corte.

## Cuestionario web de la semana 03 (después)

El cuestionario **no está incluido en este paquete**. Se elaborará aparte y,
cuando esté listo, se generará con `flujo_evaluacion_web.py` en
`cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03/` con sufijo `_S3`, con su
propio repositorio y sus Workers. Solo se publicarán variantes `*_alumno.html`:
nunca la clave, la variante docente, nombres, cédulas ni notas. La publicación
requiere doble confirmación por Telegram (`/publicar` → `/confirmar <token>`);
`/ocultar` es de un paso.

## Regeneración

Desde la raíz del repo:

```bash
python3 flujo_instrucciones_semana.py --curso cursos/CYBERSEGURIDAD/curso.yaml --semana 3
for g in 1 2 3 4; do \
  python3 flujo_instrucciones_semana.py --curso cursos/CYBERSEGURIDAD/curso.yaml --semana 3 --grupo $g; \
done
python3 flujo_disenar_curso.py --curso cursos/CYBERSEGURIDAD/curso.yaml --solo practicas
python3 flujo_guia_teorica.py --curso cursos/CYBERSEGURIDAD/curso.yaml --semana 3
```

Después se copian los PDF a esta carpeta. Los siete PDF y sus `.tex` se
verificaron con `execution/verificar_pdf.py` (0 líneas `!`, 0 `Overfull \hbox`)
y con una segunda corrida aislada: 14/14 hashes SHA-256 idénticos.

## Alcance de esta preparación

No se modificaron los artefactos de las semanas 01 y 02 (línea base de 34
archivos comparada antes y después). No se generaron infografías `SEM_3` ni
evaluaciones teóricas por grupo. Todo quedó en el árbol de trabajo sin commit,
a la espera de revisión.
