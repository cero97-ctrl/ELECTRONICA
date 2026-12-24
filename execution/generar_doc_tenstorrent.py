#!/usr/bin/env python3
r"""
generar_doc_tenstorrent.py — Genera dos documentos infográficos sobre Tenstorrent
en docs/TENSTORRENT/ (Layer 3: Execution).

1. tenstorrent_determinismo_vs_electronica.tex/.pdf
   Contraste entre la propuesta de cómputo determinista de Tenstorrent (Tensix,
   SRAM explícita, NoC, TT-Metalium/TT-NN/TT-Forge) y la arquitectura de 3 capas
   de ELECTRONICA (directivas -> orquestación -> execution determinista).

2. tenstorrent_resumen_arquitectura.tex/.pdf
   Resumen de Tenstorrent: empresa, arquitectura Tensix, generaciones, IP RISC-V
   Ascalon, pila open source y modelo de programación.

Determinista y 0 créditos: importa PREAMBULO_INFOGRAFIA de estilo_infografia.py
(no duplica el preámbulo) y compila cada documento aislado en .tmp/latex_build/
para no borrar nada del directorio de entregables. Revisa que el .log tenga 0
líneas '!'.

Uso:
    python3 execution/generar_doc_tenstorrent.py [--solo comparativa|resumen]
                                                 [--no-compile]

Salida:
    docs/TENSTORRENT/tenstorrent_determinismo_vs_electronica.{tex,pdf}
    docs/TENSTORRENT/tenstorrent_resumen_arquitectura.{tex,pdf}
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from execution.estilo_infografia import PREAMBULO_INFOGRAFIA  # noqa: E402
from execution.compile_latex import compile_latex_code  # noqa: E402

FECHA = date.today().strftime("%d/%m/%Y")
OUT_DIR = ROOT / "docs" / "TENSTORRENT"
BUILD_DIR = ROOT / ".tmp" / "latex_build"

# ─────────────────────────────────────────────────────────────────────────────
# Documento 1 — Tenstorrent vs. arquitectura de 3 capas de ELECTRONICA
# ─────────────────────────────────────────────────────────────────────────────

CUERPO_COMPARATIVA = r"""
\fancyhead[L]{\small\color{azulNoche}\textbf{ELECTRÓNICA} --- Tenstorrent y ELECTRONICA}
\fancyhead[R]{\small\color{grisTexto}@@FECHA@@}
\renewcommand{\headrulewidth}{0pt}

\begin{document}

\renewcommand{\iconoBanda}{shield-alt}
\bandaTitulo[fondoOscuro]{Tenstorrent y ELECTRONICA: dos formas de cómputo determinista}{Del silicio con SRAM y NoC explícitas a la orquestación en tres capas: qué se parecen y qué no}

\begin{tcolorbox}[cajaTitulo, title=Resumen ejecutivo]
\textbf{Tenstorrent} es una empresa canadiense de semiconductores para IA que
diseña aceleradores con núcleos \textbf{Tensix}, memoria \textbf{SRAM} gestionada
por software y una red de interconexión (\textbf{NoC}) con rutas explícitas. Su
apuesta es que el software mande sobre el movimiento de datos y el tiempo de
ejecución, en lugar de esconderlos tras cachés y planificadores opacos.

\textbf{ELECTRONICA} no fabrica silicio: es un espacio de trabajo de IA y
automatización. Su determinismo no está en el hardware sino en el flujo de
decisión: directivas YAML (capa 1), orquestación delgada (capa 2) y scripts
deterministas (capa 3). El LLM es un orquestador probabilístico acotado por
validadores; la lógica de negocio vive en funciones puras y scripts repetibles.

La coincidencia es de \emph{principio}: ambas arquitecturas sacan la decisión del
lugar opaco y la ponen en reglas explícitas. La diferencia es de \emph{dominio}:
Tenstorrent persigue determinismo de datos y tiempos en silicio; ELECTRONICA
persigue determinismo de resultado y trazabilidad en software.
\end{tcolorbox}

\section{\iconotexto{question-circle}{La tesis en una frase}}

\begin{cajaConcepto}
\textbf{Tenstorrent hace determinista el movimiento de los datos;} ELECTRONICA
hace determinista la cadena de decisión y ejecución, y encierra al LLM en una
capa delgada que no decide reglas de negocio.
\end{cajaConcepto}

\section{\iconotexto{microchip}{Cómputo determinista por software en Tenstorrent}}

Tenstorrent nació en Toronto en 2016 (cofundadores: Ljubisa Bajic, Milos
Trajkovic e Ivan Hamer). Desde 2023 su CEO es \textbf{Jim Keller}, arquitecto de
chips conocido por su trabajo en AMD, Apple y Tesla. La empresa diseña
aceleradores de IA y licencia núcleos RISC-V; su pila de software es open source.

La etiqueta \emph{<<Arquitecto del Cómputo Determinista por Software>>} se usa en
este documento como lectura de su propuesta, no como lema oficial verificado
(véase la nota de fuentes al final). Lo que sí es verificable en su diseño
público son estos rasgos:

\begin{itemize}
  \item \textbf{Tensix core:} núcleo con varios RISC-V pequeños de control
        (\emph{baby RISC-V}), un motor matemático orientado a matrices y tensores,
        y \textbf{SRAM local} dimensionada para operar sobre \emph{tiles}.
  \item \textbf{SRAM explícita, sin jerarquía de caché oculta:} el programa
        decide qué datos residen en qué SRAM y cuándo se mueven. No hay una
        caché que decida por su cuenta ni un planificador hardware que reordene
        el trabajo a espaldas del software.
  \item \textbf{NoC (Network-on-Chip):} los paquetes viajan por una red en malla
        con rutas, multidifusión y sincronización configuradas explícitamente.
        El movimiento de datos forma parte del programa.
  \item \textbf{Modelo de flujo de datos:} el programador describe operaciones y
        transferencias; el compilador y las bibliotecas las asignan a los
        núcleos y a la red de forma predecible.
  \item \textbf{Pila de software abierta:} \textbf{TT-Metalium} (nivel bajo de
        kernels), \textbf{TT-NN} (operadores de redes neuronales) y
        \textbf{TT-Forge/TT-MLIR} (compilador basado en MLIR), con RISC-V como
        ISA abierta.
\end{itemize}

\begin{cajaConcepto}
En Tenstorrent el programa no reza para que el hardware acierte: le dice
dónde va cada dato, por qué camino viaja y qué núcleo lo procesa.
\end{cajaConcepto}

\section{\iconotexto{layer-group}{Los tres pilares del determinismo en ELECTRONICA}}

\begin{center}
\small
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{0.18\linewidth} >{\raggedright\arraybackslash}p{0.30\linewidth} X}
\toprule
\textbf{Capa} & \textbf{Dónde vive} & \textbf{Papel determinista} \\
\midrule
\textbf{1. Directivas} & \path{directives/*.yaml} &
SOP en lenguaje natural: objetivo, entradas, pasos, salidas y casos límite. Es
el contrato de \emph{qué} hacer. \\
\textbf{2. Orquestación} & \path{flujo_*.py}, \path{mcp_*_server.py} &
Enruta, valida entradas y salidas, encadena pasos y guarda estado. Es delgada
a propósito: no inventa lógica de negocio. \\
\textbf{3. Ejecución} & \path{execution/*.py} &
Scripts con una responsabilidad, argumentos por CLI, salida JSON, códigos de
salida y funciones puras: \emph{cómo} se hace. \\
\bottomrule
\end{tabularx}
\end{center}

Mecanismos concretos que sostienen el determinismo en el repo:

\begin{itemize}
  \item \textbf{Enrutador puro:} \path{execution/enrutador.py} decide
        tier y modelo con una función pura del descriptor
        (\texttt{--task}, tokens medidos, criticidad, visión). El mismo
        descriptor produce siempre la misma decisión; no se elige el modelo
        ``a ojo'' en el chat.
  \item \textbf{Álgebra de veredictos:} \path{execution/veredicto_algebra.py}
        define que gana el peor estado, nunca un promedio, y la comparten las
        dos auditorías. Un único lugar de verdad evita que dos criterios
        diverjan en silencio.
  \item \textbf{Validación antes de actuar:} los scripts fallan ruidosamente con
        códigos de salida categorizados; los flujos validan sus propias salidas
        y tienen presupuesto de reintentos máximo de 3.
  \item \textbf{Trazabilidad append-only:} los registros
        \path{session_log_*.jsonl} son la fuente de verdad; los
        \path{run_state*.json} son vistas derivadas revisables y purgables.
  \item \textbf{Retry budget acotado:} ante fallo de servicio hay fallback
        cost-aware, pero nunca reintentos infinitos.
\end{itemize}

\begin{cajaConcepto}
En ELECTRONICA el LLM decide poco y escribe casi nada: la decisión vive en una
función pura y la ejecución en un script repetible.
\end{cajaConcepto}

\section{\iconotexto{balance-scale}{Tabla comparativa}}

\begin{center}
\footnotesize
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{0.17\linewidth} X X}
\toprule
\textbf{Dimensión} & \textbf{Tenstorrent} & \textbf{ELECTRONICA} \\
\midrule
\textbf{Naturaleza} & Hardware y compilador: silicio para IA y pila de software &
Marco de orquestación y scripts: directivas, flujos y ejecución en Python \\
\textbf{Unidad de trabajo} & Núcleo Tensix y rejilla de núcleos sobre una NoC &
Script determinista de \path{execution/} invocado por un flujo \\
\textbf{Fuente de determinismo} & SRAM y rutas NoC gestionadas explícitamente;
flujo de datos predecible &
Funciones puras, validación de entradas/salidas, enrutador puro y reglas en
código \\
\textbf{Papel del software} & TT-Metalium (kernels), TT-NN (operadores),
TT-Forge/TT-MLIR (compilador) &
Directivas YAML (SOP), orquestación delgada y scripts CLI \\
\textbf{Interfaz} & Kernels, grafos compilados y operaciones sobre tensores &
Argumentos CLI $\rightarrow$ salida JSON y código de salida \\
\textbf{Papel de la IA} & La IA es la carga que se ejecuta en el acelerador &
El LLM es el orquestador probabilístico; la lógica de negocio se saca de los
prompts \\
\textbf{Contención de fallos} & Planificación explícita de recursos y rutas;
el software controla la colocación de datos &
Validadores deterministas que vetarían al LLM; veredicto = peor estado;
\texttt{no\_verificado} nunca da verde \\
\textbf{Observabilidad} & Perfiles, visualizadores y tiempo de ejecución
medible &
Logs append-only, auditorías de repo y sistema, telemetría en
\path{.tmp/routing_log.jsonl} \\
\textbf{Apertura} & ISA RISC-V y pila de software open source &
Directivas, scripts, tests y reglas deterministas públicas en el repo \\
\textbf{Límite} & El host, la memoria externa y la escala multi-chip siguen
introduciendo variabilidad &
Los scripts son deterministas, pero el LLM que los orquesta no lo es: se acota,
no se hace determinista \\
\bottomrule
\end{tabularx}
\end{center}

\section{\iconotexto{lightbulb}{Lecciones transferibles}}

\begin{enumerate}
  \item \textbf{El determinismo se diseña, no se parchea.} Tenstorrent no
        promete que el hardware será fiable por suerte: elimina la caché oculta
        y hace que software y compilador manden. En ELECTRONICA, si una regla
        importa, vive en una directiva y en código, no en la esperanza de que el
        LLM obedezca.
  \item \textbf{Capa inteligente delgada, motor determinista grueso.} En un
        chip, la inteligencia está en cómo se colocan los datos; en el repo, en
        cómo se enrutan y validan las tareas. En ambos casos la parte
        ``creativa'' es pequeña y está rodeada de contrato.
  \item \textbf{Interfaz explícita y verificable.} Un kernel declara sus
        operaciones y transferencias; un script declara su CLI, su JSON y su
        código de salida. Lo que no tiene contrato no se puede comprobar.
  \item \textbf{Trazabilidad como parte del diseño.} Sin observabilidad, el
        determinismo es una afirmación sin evidencia. Los logs append-only y las
        auditorías cumplen el papel del perfilador y el visualizador.
  \item \textbf{Cuidado con la analogía.} Tenstorrent hace predecible el
        \emph{movimiento de datos y el tiempo}; ELECTRONICA hace predecible el
        \emph{resultado de scripts}. Un modelo de lenguaje no se vuelve
        determinista por ponerlo en una arquitectura: se lo aísla en una capa que
        no decide reglas.
\end{enumerate}

\section{\iconotexto{flag-checkered}{Conclusión}}

\begin{cajaConcepto}
Tenstorrent y ELECTRONICA llegan al mismo reflejo desde extremos opuestos: si
algo importa, que sea explícito, medible y repetible. Tenstorrent lo baja al
silicio con SRAM y NoC bajo control del software; ELECTRONICA lo baja al flujo
con directivas, orquestación delgada y ejecución determinista. La diferencia es
de dominio, no de filosofía: en un caso se controla el dato, en el otro se
controla la decisión.
\end{cajaConcepto}

\section{\iconotexto{info-circle}{Nota de fuentes y vigencia}}

\begin{cajaRecuerda}
Documento elaborado el @@FECHA@@ a partir de conocimiento general sobre
Tenstorrent. En la sesión de redacción la búsqueda web devolvió HTTP 503 y el
sitio oficial respondió HTTP 429, así que no se pudo verificar en línea el lema
citado ni las especificaciones exactas de cada tarjeta. Para cifras de producto
(número de núcleos, memoria, interfaces) debe consultarse la documentación
oficial del fabricante. La expresión ``Arquitecto del Cómputo Determinista por
Software'' se atribuye como lectura divulgada en español, no como cita textual
confirmada del fabricante.
\end{cajaRecuerda}

\subsection{Referencias recomendadas}
\begin{itemize}
  \item Sitio oficial de Tenstorrent: \url{https://tenstorrent.com}
  \item Documentación y código de TT-Metalium / TT-NN:
        \url{https://github.com/tenstorrent/tt-metal}
  \item Compilador TT-MLIR: \url{https://github.com/tenstorrent/tt-mlir}
  \item Compilador TT-Forge: \url{https://github.com/tenstorrent/tt-forge}
\end{itemize}

\end{document}
"""

# ─────────────────────────────────────────────────────────────────────────────
# Documento 2 — Resumen de Tenstorrent (empresa, hardware, software)
# ─────────────────────────────────────────────────────────────────────────────

CUERPO_RESUMEN = r"""
\fancyhead[L]{\small\color{azulNoche}\textbf{ELECTRÓNICA} --- Tenstorrent: arquitectura y software}
\fancyhead[R]{\small\color{grisTexto}@@FECHA@@}
\renewcommand{\headrulewidth}{0pt}

\begin{document}

\renewcommand{\iconoBanda}{microchip}
\bandaTitulo[fondoOscuro]{Tenstorrent: arquitectura, hardware y software para IA}{Núcleos Tensix, interconexión NoC explícita y pila open source TT-Metalium, TT-NN y TT-Forge}

\begin{tcolorbox}[cajaTitulo, title=Resumen ejecutivo]
\textbf{Tenstorrent} es una empresa canadiense fundada en 2016 en Toronto que
diseña aceleradores de IA, núcleos RISC-V y su pila de software. Su propuesta
técnica se apoya en núcleos \textbf{Tensix} con \textbf{SRAM local explícita} y
una red de interconexión (\textbf{NoC}) cuyas rutas y transferencias forman parte
del programa, en vez de relegarlas a cachés y planificadores ocultos.

Su pila de software es \textbf{open source}: \textbf{TT-Metalium} para kernels de
bajo nivel, \textbf{TT-NN} para operadores de redes neuronales y
\textbf{TT-Forge/TT-MLIR} como compilador basado en MLIR. La empresa también
licencia IP de CPU RISC-V (familia \textbf{Ascalon}). Desde 2023 su CEO es
\textbf{Jim Keller}.
\end{tcolorbox}

\section{\iconotexto{building}{Empresa y contexto}}

\begin{center}
\small
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{0.22\linewidth} X}
\toprule
\textbf{Aspecto} & \textbf{Detalle} \\
\midrule
\textbf{Fundación} & 2016, Toronto (Canadá) \\
\textbf{Cofundadores} & Ljubisa Bajic, Milos Trajkovic e Ivan Hamer \\
\textbf{Dirección} & Jim Keller es CEO desde 2023; arquitecto de chips con
trayectoria en AMD, Apple y Tesla \\
\textbf{Enfoque} & Aceleradores de IA para inferencia y entrenamiento, IP de
CPU RISC-V y pila de software abierta \\
\textbf{Diferencial} & Control explícito del movimiento de datos (SRAM y NoC) e
ISA abierta RISC-V frente a alternativas propietarias \\
\bottomrule
\end{tabularx}
\end{center}

La empresa vende tanto tarjetas y sistemas para desarrollo y producción como
licencias de sus núcleos RISC-V a terceros que fabrican sus propios chips.

\section{\iconotexto{microchip}{Arquitectura Tensix}}

\subsection{El núcleo Tensix}

Cada núcleo \textbf{Tensix} integra varios bloques que trabajan juntos:

\begin{itemize}
  \item \textbf{Núcleos RISC-V de control} (conocidos en la documentación como
        \emph{baby RISC-V}): ejecutan el código de control, preparan operandos,
        lanzan operaciones y gestionan la sincronización.
  \item \textbf{Motor matemático orientado a matrices y tensores}: realiza las
        operaciones intensivas (multiplicaciones matriciales, operaciones
        vectoriales y funciones de activación) sobre \emph{tiles} de datos.
  \item \textbf{SRAM local}: memoria de trabajo de baja latencia que el programa
        gestiona de forma explícita. Los datos se traen a la SRAM, se procesan y
        se devuelven según un plan de movimiento decidido por software.
  \item \textbf{Motor de movimiento de datos}: traslada bloques entre la SRAM
        local, la memoria externa y otros núcleos a través de la NoC.
\end{itemize}

\begin{cajaConcepto}
La idea central de Tensix es que \textbf{la memoria y la comunicación son parte
del programa}. En lugar de una caché que decida qué conservar, el software
declara qué dato vive en qué SRAM y qué ruta toma por la NoC.
\end{cajaConcepto}

\subsection{Red de interconexión (NoC) y escalado}

\begin{itemize}
  \item Los núcleos se comunican por una \textbf{red en malla} integrada en el
        chip, con encaminamiento configurable y operaciones de \textbf{multidifusión}
        (un mismo dato puede llegar a varios núcleos).
  \item Las transferencias y los búferes circulares se planifican desde el
        software, lo que favorece un comportamiento predecible y medible.
  \item En generaciones con \textbf{Ethernet integrado} (Wormhole y posteriores),
        varios chips pueden conectarse directamente para escalar el cómputo sin
        depender solo de los enlaces del host.
\end{itemize}

\section{\iconotexto{layer-group}{Generaciones de aceleradores}}

\begin{center}
\small
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{0.17\linewidth} >{\raggedright\arraybackslash}p{0.24\linewidth} X}
\toprule
\textbf{Generación} & \textbf{Posición} & \textbf{Rasgos distintivos} \\
\midrule
\textbf{Grayskull} & Primera generación & Plataforma inicial de desarrollo con
núcleos Tensix y SRAM explícita; sirvió para madurar la pila de software. \\
\textbf{Wormhole} & Segunda generación & Añade conectividad \textbf{Ethernet}
integrada para escalar entre chips; orientada a inferencia y a sistemas
multi-chip. \\
\textbf{Blackhole} & Tercera generación & Mayor densidad de núcleos Tensix,
memoria externa de mayor capacidad y ancho de banda, y conectividad para
escalado. \\
\bottomrule
\end{tabularx}
\end{center}

\begin{cajaRecuerda}
Las cifras concretas (cantidad de núcleos, capacidad y tipo de memoria, número
de puertos Ethernet y variantes de tarjeta) cambian entre modelos y revisiones.
Para un dato de compra o diseño hay que consultar la ficha oficial del producto.
\end{cajaRecuerda}

\subsection{IP de CPU RISC-V: Ascalon}

Tenstorrent también diseña núcleos de CPU RISC-V de alto rendimiento para
licenciar. La familia \textbf{Ascalon} es su propuesta de núcleo de aplicación
(orientado a sistemas operativos y cargas generales), en contraste con los
pequeños RISC-V de control dentro de Tensix. La apuesta por RISC-V es
transversal: evita ataduras a una ISA propietaria y permite a terceros integrar
CPU y aceleradores en un mismo sistema.

\section{\iconotexto{code}{Pila de software}}

\begin{center}
\small
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{0.20\linewidth} >{\raggedright\arraybackslash}p{0.20\linewidth} X}
\toprule
\textbf{Componente} & \textbf{Nivel} & \textbf{Qué aporta} \\
\midrule
\textbf{TT-Metalium} & Bajo nivel (C++) & API de kernels para programar
directamente los núcleos Tensix, la SRAM y la NoC; control explícito de búferes
y transferencias. \\
\textbf{TT-NN} & Alto nivel & Biblioteca de operadores de redes neuronales
(C++ y Python) que se ejecuta sobre los aceleradores; cubre desde operaciones
básicas hasta bloques de transformadores. \\
\textbf{TT-Forge / TT-MLIR} & Compilador & Pila basada en \textbf{MLIR} que
compila grafos de cómputo hacia el hardware Tensix; TT-Forge integra la
experiencia con marcos como PyTorch. \\
\textbf{Herramientas} & Soporte & Utilidades de gestión, sondeo y flasheo de
dispositivos, topologías multi-chip y visualización de ejecuciones, publicadas
como código abierto. \\
\bottomrule
\end{tabularx}
\end{center}

Gran parte de esta pila está disponible en GitHub bajo el proyecto
\path{tenstorrent}. Una pila anterior, \textbf{TT-BUDA}, quedó en desuso a medida
que TT-Metalium/TT-NN/TT-MLIR se consolidaron como el camino recomendado.

\section{\iconotexto{exchange-alt}{Modelo de programación conceptual}}

El flujo típico de una aplicación tiene tres niveles: el host prepara los datos
y lanza el trabajo; la pila de compilación o TT-NN traduce las operaciones a
kernels de Tensix; el dispositivo mueve los datos por la NoC y los procesa.

\begin{lstlisting}[language=Python]
# Esquema conceptual; no es una API literal de Tenstorrent
datos = mover_a_sram(entrada)          # el software decide la colocacion
parcial = tensix_matmul(datos, pesos)  # motor matematico del nucleo Tensix
resultado = mover_a_host(parcial)      # la ruta por la NoC esta planificada
\end{lstlisting}

\begin{cajaEjemplo}
Dos formas de trabajar:
\begin{itemize}
  \item \textbf{TT-Metalium:} escribir kernels propios y controlar a mano cada
        búfer, cada sincronización y cada transferencia. Máximo control y máxima
        responsabilidad sobre el rendimiento.
  \item \textbf{TT-NN / TT-Forge:} partir de operadores o de un modelo de
        PyTorch y dejar que la pila compile y coloque el trabajo en los núcleos.
        Más productividad, con menos control fino sobre cada ruta.
\end{itemize}
\end{cajaEjemplo}

\section{\iconotexto{lightbulb}{Por qué importa}}

\begin{itemize}
  \item \textbf{Determinismo y previsibilidad:} al no haber caché oculta ni
        planificación hardware opaca, el comportamiento depende del plan de
        software; esto facilita medir, reproducir y depurar.
  \item \textbf{Alternativa abierta:} ISA RISC-V y pila de software open source
        reducen la dependencia de un único proveedor y permiten inspeccionar el
        stack completo.
  \item \textbf{Eficiencia para IA:} los motores matriciales y la NoC están
        pensados para cargas de inferencia y entrenamiento de modelos, con
        escalado multi-chip por Ethernet.
  \item \textbf{Matiz:} el determinismo es un objetivo de diseño, no una garantía
        absoluta: el host, la memoria externa, el escalado multi-chip y las
        condiciones de operación introducen variabilidad que el software debe
        gestionar.
\end{itemize}

\section{\iconotexto{book}{Glosario}}

\begin{center}
\small
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{0.20\linewidth} X}
\toprule
\textbf{Término} & \textbf{Significado} \\
\midrule
\textbf{Tensix} & Núcleo de cómputo de Tenstorrent con RISC-V de control, motor
matemático y SRAM local. \\
\textbf{NoC} & \emph{Network-on-Chip}: red interna que conecta núcleos y
memorias con rutas explicitables. \\
\textbf{SRAM} & Memoria estática local de baja latencia; en Tensix la gestiona
el software. \\
\textbf{Tile} & Bloque de datos (por ejemplo, una submatriz) que se mueve y se
procesa como unidad. \\
\textbf{TT-Metalium} & API de bajo nivel para kernels sobre Tensix. \\
\textbf{TT-NN} & Biblioteca de operadores de redes neuronales para Tenstorrent. \\
\textbf{TT-Forge / TT-MLIR} & Compilador basado en MLIR para bajar grafos al
hardware. \\
\textbf{RISC-V} & Conjunto de instrucciones abierto usado en los núcleos de
control y en la IP Ascalon. \\
\textbf{Ascalon} & Familia de núcleos de CPU RISC-V de alto rendimiento de
Tenstorrent. \\
\bottomrule
\end{tabularx}
\end{center}

\section{\iconotexto{info-circle}{Nota de fuentes y vigencia}}

\begin{cajaRecuerda}
Documento elaborado el @@FECHA@@ a partir de conocimiento general sobre
Tenstorrent. Durante la sesión de redacción la búsqueda web respondió HTTP 503 y
el sitio oficial HTTP 429, por lo que no se pudo contrastar en línea esta
versión. Los nombres de generaciones y componentes corresponden a la información
pública conocida; las especificaciones numéricas deben verificarse en la
documentación oficial antes de usarse en una decisión técnica o de compra.
\end{cajaRecuerda}

\subsection{Referencias recomendadas}
\begin{itemize}
  \item Sitio oficial: \url{https://tenstorrent.com}
  \item TT-Metalium y TT-NN: \url{https://github.com/tenstorrent/tt-metal}
  \item TT-MLIR: \url{https://github.com/tenstorrent/tt-mlir}
  \item TT-Forge: \url{https://github.com/tenstorrent/tt-forge}
\end{itemize}

\end{document}
"""

DOCUMENTOS = {
    "comparativa": {
        "job": "tenstorrent_determinismo_vs_electronica",
        "cuerpo": CUERPO_COMPARATIVA,
    },
    "resumen": {
        "job": "tenstorrent_resumen_arquitectura",
        "cuerpo": CUERPO_RESUMEN,
    },
}


def generar_tex(cuerpo: str) -> str:
    """Concatena el preámbulo infográfico compartido con el cuerpo del documento."""
    return PREAMBULO_INFOGRAFIA + cuerpo.replace("@@FECHA@@", FECHA)


def compilar(job: str, latex: str, out_dir: Path) -> tuple[bool, str]:
    """Escribe el .tex, compila aislado en .tmp/latex_build y copia el PDF si limpio."""
    tex_path = out_dir / f"{job}.tex"
    tex_path.write_text(latex, encoding="utf-8")
    print(f".tex generado en: {tex_path}")

    build = BUILD_DIR / job
    if build.exists():
        shutil.rmtree(build)
    build.mkdir(parents=True, exist_ok=True)

    res = compile_latex_code(latex, job_name=job, output_dir=str(build), clean=False)
    log_path = build / f"{job}.log"
    log_text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else ""
    errores = re.findall(r"^! (.+)$", log_text, re.M)
    overfull = len(re.findall(r"Overfull \\hbox", log_text))

    if not res.get("success") or errores:
        print(f"ERROR compilando {job}: {res.get('error', '')}", file=sys.stderr)
        for e in errores[:10]:
            print(f"  ! {e}", file=sys.stderr)
        print(res.get("log", "")[-1200:], file=sys.stderr)
        return False, f"{job}: {len(errores)} errores"

    pdf_build = build / f"{job}.pdf"
    pdf_dest = out_dir / f"{job}.pdf"
    shutil.copy2(pdf_build, pdf_dest)
    print(f"PDF generado en: {pdf_dest} (overfull: {overfull})")
    return True, f"{job}: ok, overfull={overfull}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solo", choices=sorted(DOCUMENTOS), default=None,
                        help="Generar solo un documento.")
    parser.add_argument("--no-compile", action="store_true",
                        help="Solo escribir los .tex, sin compilar PDF.")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    claves = [args.solo] if args.solo else ["comparativa", "resumen"]

    fallos = []
    for clave in claves:
        doc = DOCUMENTOS[clave]
        latex = generar_tex(doc["cuerpo"])
        if args.no_compile:
            tex_path = OUT_DIR / f"{doc['job']}.tex"
            tex_path.write_text(latex, encoding="utf-8")
            print(f".tex generado en: {tex_path}")
            continue
        ok, msg = compilar(doc["job"], latex, OUT_DIR)
        print(msg)
        if not ok:
            fallos.append(msg)

    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
