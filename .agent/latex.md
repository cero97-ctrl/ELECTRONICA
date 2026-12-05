# Registro de Errores de Compilación en LaTeX

Este archivo documenta errores de compilación comunes encontrados en el desarrollo de documentos de LaTeX en este espacio de trabajo, junto con sus respectivas soluciones para evitar regresiones.

---

## 1. Conflicto de Comillas Dobles con `spanish` de `babel` en `\texttt`

### Síntoma / Mensaje de Error
Al compilar el documento (por ejemplo, con `pdflatex` o `latexmk`), la compilación falla con el siguiente error al procesar texto que contiene comillas dobles (`"`) dentro de un bloque monoespaciado (`\texttt{...}`):

```text
! Bad character code (-1).
\es@chf ->\char \hyphenchar \font 
                                  
l.207 ...{<meta http-equiv="refresh" content="1">}
```

### Causa
El paquete `babel` cargado con la opción `spanish` (`\usepackage[spanish]{babel}`) activa de manera predeterminada atajos tipográficos (shorthands), haciendo que el carácter de comillas dobles (`"`) sea un carácter activo. Cuando se utiliza dentro de comandos de cambio de fuente como `\texttt` (especialmente si va seguido de ciertas letras como la `r` de `refresh`), la macro interna de Babel `\es@chf` no logra resolver el código de carácter adecuado de la tipografía y arroja un error de código de carácter inválido.

### Solución

#### Opción A: Desactivar los shorthands globalmente (Recomendada)
Si el documento está codificado en UTF-8 y se escriben caracteres con acento o la eñe (`ñ`, `á`, `ó`, etc.) directamente desde el teclado, no se necesitan los atajos tradicionales de Babel. Se pueden desactivar de manera segura agregando la opción `es-noshorthands` al paquete:

```latex
\usepackage[spanish,es-noshorthands]{babel}
```

#### Opción B: Desactivar y activar localmente
Si por algún motivo se requieren los shorthands en el resto del documento, se pueden desactivar únicamente alrededor de la instrucción conflictiva:

```latex
\shorthandoff{"}
\texttt{<meta http-equiv="refresh" content="1">}
\shorthandon{"}
```

---

## 2. Comando `\text{}` Indefinido por Falta del Paquete `amsmath`

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla con el siguiente error en las líneas donde se usa `\text{...}` dentro de un entorno matemático:

```text
! Undefined control sequence.
l.16 ...fluye por $R_2$ y $R_3$ será de $0\,\text
                                                  {A}$.
```

### Causa

El comando `\text{...}` es provisto por el paquete `amsmath`. Si este paquete no está incluido en el preámbulo del documento, LaTeX no reconoce `\text` y lanza un error de secuencia de control indefinida.

### Solución

Agregar `\usepackage{amsmath}` en el preámbulo del documento:

```latex
\usepackage{amsmath}
```

**Ejemplo de uso correcto** (para escribir texto o unidades dentro de modo matemático):

```latex
$0\,\text{A}$
$i_x = 0\,\text{A}$
```

> **Nota:** Alternativamente, el paquete `siunitx` ofrece el comando `\SI{0}{A}` para unidades físicas, que maneja automáticamente el espaciado y el formato.

---

## 3. Nodo `full diode bridge` Inexistente en Circuitikz

### Síntoma / Mensaje de Error

Al compilar con `pdflatex`, la compilación genera los siguientes errores encadenados:

```text
Package pgfkeys Error: I do not know the key '/tikz/full diode bridge'
  and I am going to ignore it. Perhaps you misspelled it.

Package PGF Math Error: Unknown function `left' (in 'left').
Package PGF Math Error: Unknown function `right' (in 'right').
Package PGF Math Error: Unknown function `top' (in 'top').
Package PGF Math Error: Unknown function `bottom' (in 'bottom').
```

### Causa

La clave `full diode bridge` no existe como tipo de nodo en circuitikz 1.6.6 (TeX Live 2023). Al no reconocer el nodo, los anchors asociados (`br.left`, `br.right`, `br.top`, `br.bottom`) tampoco se resuelven, generando los errores en cascada de `Unknown function`.

### Solución

Reemplazar el nodo inexistente por un puente rectificador dibujado manualmente con 4 diodos individuales usando coordenadas explícitas:

```latex
% Antes (incorrecto):
\node[full diode bridge, scale=1.2] (br) at (14.5,2) {};
\draw (13,4) -| (br.left);
\draw (13,0) -| (br.right);
\draw (br.top) |- (18.5,4);
\draw (br.bottom) |- (18.5,0);

% Después (correcto):
\coordinate (br-left) at (13.5,2);
\coordinate (br-right) at (15.5,2);
\coordinate (br-top) at (14.5,3.5);
\coordinate (br-bottom) at (14.5,0.5);

\draw (br-left) to[D, *-*] (br-top);
\draw (br-top) to[D, *-*] (br-right);
\draw (br-left) to[D, *-*, invert] (br-bottom);
\draw (br-bottom) to[D, *-*, invert] (br-right);

\draw (13,4) |- (br-left);
\draw (13,0) |- (br-right);
\draw (br-top) |- (18.5,4);
\draw (br-bottom) |- (18.5,0);
```

> **Archivos afectados:**
> - `docs/SMPS/SMPS_FUENTE_CONMUTADA_CIRCUITO_DE_ENTRADA.tex`
> - `docs/SMPS/SMPS_ESQUEMA_CIRCUITO_ENTRADA.tex`

---

## 4. Condensador Polar `pC` Deprecado en Circuitikz

### Síntoma / Mensaje de Error

```text
Package circuitikz Warning: polar capacitor has been deprecated;
  change to curved capacitor (see manual).
```

### Causa

El componente `pC` (polar capacitor) fue deprecado a partir de circuitikz ≥ 1.6. Aunque puede generar un PDF, el warning indica que podría eliminarse en versiones futuras.

### Solución

Reemplazar `pC` por `eC` (condensador electrolítico) o `cC` (curved capacitor):

```latex
% Antes (deprecado):
\draw (18.5,4) to[pC, l=$C_{bulk}$, *-*] (18.5,0);

% Después (correcto):
\draw (18.5,4) to[eC, l=$C_{bulk}$, *-*] (18.5,0);
```

> **Archivo afectado:** `docs/SMPS/SMPS_FUENTE_CONMUTADA_CIRCUITO_DE_ENTRADA.tex`

---

## 5. Referencia Adelantada a un Nodo/Coordenada TikZ No Definido Aún (Forward Reference)

### Síntoma / Mensaje de Error

Al compilar con `pdflatex`, la compilación falla con el siguiente error:

```text
Package pgf Error: No shape named `v_out_pos' is known.

See the pgf package documentation for explanation.
Type  H <return>  for immediate help.

l.453     }
```

### Causa

Dentro de un entorno `circuitikz` (o `tikzpicture`), TikZ procesa las instrucciones de dibujo de forma **secuencial**. Si se referencia un nodo o coordenada (por ejemplo, `(v_out_pos)`) en una instrucción `\draw` **antes** de que dicho nodo haya sido definido (mediante `coordinate (v_out_pos)` o `node (v_out_pos)` en una línea posterior), TikZ no puede resolver el nombre y lanza el error `No shape named '...' is known`.

En este caso concreto, la coordenada `v_out_pos` se definía en la línea 430:
```latex
\draw ... (20.5, 5.5) coordinate (v_out_pos);
```
pero se referenciaba **antes**, en la línea 319:
```latex
\draw (11.0, -7.1) -- (11.0, -5.0) -- (21.5, -5.0) |- (v_out_pos) node[circ] {};
```

### Solución

#### Opción A: Reemplazar la referencia por las coordenadas literales (Aplicada)
Sustituir el nombre del nodo por sus coordenadas numéricas explícitas:

```latex
% Antes (incorrecto — referencia adelantada):
\draw (11.0, -7.1) -- (11.0, -5.0) -- (21.5, -5.0) |- (v_out_pos) node[circ] {};

% Después (correcto):
\draw (11.0, -7.1) -- (11.0, -5.0) -- (21.5, -5.0) |- (20.5, 5.5) node[circ] {};
```

#### Opción B: Definir la coordenada al inicio del entorno
Mover la definición de la coordenada al principio del bloque `circuitikz`, antes de cualquier referencia:

```latex
\begin{circuitikz}[...]
    % Definir coordenadas reutilizables al inicio
    \coordinate (v_out_pos) at (20.5, 5.5);

    % ... resto del dibujo ...
    \draw (11.0, -7.1) -- ... |- (v_out_pos) node[circ] {};
\end{circuitikz}
```

> **Archivo afectado:** `docs/SMPS/SMPS_FUENTE_CONMUTADA.tex`

---

## 6. Estilo TikZ Personalizado No Definido (`tp`)

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación genera múltiples errores repetidos:

```text
! Package pgfkeys Error: I do not know the key '/tikz/tp' and I am going to
  ignore it. Perhaps you misspelled it.

See the pgfkeys package documentation for explanation.
Type  H <return>  for immediate help.
 ...

l.279     }
```

Latexmk puede además cachear el error y reportar en ejecuciones posteriores:

```text
Collected error summary (may duplicate other messages):
  pdflatex: gave an error in previous invocation of latexmk.
```

### Causa

Se utilizan nodos con un estilo personalizado (`tp`) para marcar puntos de prueba en un diagrama `circuitikz`, pero dicho estilo nunca fue definido con `\tikzset`. TikZ no reconoce la clave y lanza el error para cada nodo que la usa:

```latex
% Uso sin definición previa (incorrecto):
\node[tp, label={...}] at (8,6) {};  % TP1
\node[tp, label={...}] at (mosfet.S) {};  % TP2
% ... etc.
```

### Solución

Definir el estilo `tp` con `\tikzset` **antes** de utilizarlo, ya sea en el preámbulo del documento o al inicio del entorno `circuitikz`/`tikzpicture`:

```latex
% Dentro del entorno circuitikz, antes de los nodos que usen 'tp':
\tikzset{tp/.style={circle, fill=red, inner sep=1.5pt}}

% Ahora los nodos funcionan correctamente:
\node[tp, label={[label distance=-2pt]270:TP1}] at (8,6) {};
\node[tp, label={[label distance=-2pt]90:TP2}] at (mosfet.S) {};
```

> **Nota:** El estilo es personalizable. Se pueden ajustar `fill` (color), `inner sep` (tamaño) y `draw` (borde) según las necesidades del diagrama.

> **Archivo afectado:** `docs/SMPS/SMPS.tex`

---

## 7. Caracteres UTF-8 Inválidos Dentro de `lstlisting` (Paquete `listings`)

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla con múltiples errores repetidos en las líneas que contienen caracteres acentuados (á, é, í, ó, ú, ñ) dentro de un entorno `lstlisting`:

```text
LaTeX Error: Invalid UTF-8 byte sequence (�\expandafter).
...
l.178 // ================= DEFINICIÓN
                                       DE PINES =================

LaTeX Error: Invalid UTF-8 byte "93.
...
l.181 ...ENSADO = A1; // PB2 - Entrada Analógica
                                                  ADC (Sensado de voltaje)
```

### Causa

El paquete `listings` no soporta nativamente la codificación UTF-8 cuando se compila con `pdflatex`. Los caracteres multibyte del español (tildes, eñe, diéresis) dentro del contenido de un bloque `\begin{lstlisting}...\end{lstlisting}` no son interpretados correctamente por el motor de tipografía, que espera secuencias de un solo byte. Esto ocurre típicamente al incluir código fuente con comentarios en español.

### Solución

Agregar la opción `literate` en la definición del estilo de `listings` para mapear cada carácter UTF-8 problemático a su comando LaTeX equivalente:

```latex
\lstdefinestyle{mystyle}{
    % ... resto de opciones del estilo ...
    tabsize=2,
    literate=
      {á}{{\'a}}1 {é}{{\'e}}1 {í}{{\'i}}1 {ó}{{\'o}}1 {ú}{{\'u}}1
      {Á}{{\'A}}1 {É}{{\'E}}1 {Í}{{\'I}}1 {Ó}{{\'O}}1 {Ú}{{\'U}}1
      {ñ}{{\~n}}1 {Ñ}{{\~N}}1
}
```

Cada entrada `{<carácter>}{{<reemplazo LaTeX>}}<longitud>` le indica a `listings` que al encontrar ese byte UTF-8, lo sustituya por el comando LaTeX correspondiente. El número `1` al final indica que el carácter original ocupa 1 posición de ancho.

> **Nota:** Si el código fuente contiene otros caracteres especiales (ej. `ü`, `ö`), se deben agregar mapeos adicionales al bloque `literate` siguiendo el mismo patrón.

> **Archivo afectado:** `docs/PROTECTOR_120VAC/120VAC_mejorado.tex`

---

## 8. Signo `=` en Etiquetas de Circuitikz Rompe el Parser de Claves

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla con una cascada de errores al procesar un componente de circuitikz cuya etiqueta contiene el carácter `=` dentro de modo matemático:

```text
! Extra }, or forgotten $.
\pgf@let@token ...trut \pgf@circ@finallabels {#1}}

l.83               to[nos, l=$t=0$] (2,2)

! Package tikz Error: Giving up on this path. Did you forget a semicolon?.
l.83               to[nos, l=$t=0$] (2,2)
```

Los errores subsiguientes incluyen `Undefined control sequence`, `Missing number`, `Missing } inserted` y `Extra }, or forgotten \endgroup`, que son consecuencia del primer error no resuelto.

### Causa

Circuitikz utiliza el sistema de claves de PGF (`pgfkeys`) para procesar las opciones de componentes como `l=<valor>`. Cuando el valor de la etiqueta contiene un signo `=` (por ejemplo, `l=$t=0$`), el parser interpreta el segundo `=` como un separador clave-valor adicional, rompiendo el análisis sintáctico de la expresión completa y generando una cascada de errores.

### Solución

Envolver el valor completo de la etiqueta entre llaves `{...}` para proteger su contenido del parser de claves:

```latex
% Antes (incorrecto — el '=' interno confunde al parser):
\draw (0,0) to[nos, l=$t=0$] (2,2);

% Después (correcto — las llaves protegen el contenido):
\draw (0,0) to[nos, l={$t=0$}] (2,2);
```

> **Nota:** Esta misma protección con llaves aplica a **cualquier** opción de circuitikz o TikZ cuyo valor contenga caracteres especiales para `pgfkeys`, como `=` o `,`. Ejemplos comunes: `l={$v_{out} = 5\,\text{V}$}`, `v={$v_R = iR$}`.

> **Archivo afectado:** `cursos/INT_ELECTRONICA/ejercicios/03/problemario_sems_4_5.tex`

---

## 9. Formato de Número Inválido en `\SI{}` del Paquete `siunitx`

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla con el siguiente error y termina abruptamente:

```text
! Package siunitx Error: Invalid number '10^3'.

For immediate help type H <return>.

l.92 \[ \tau = R \cdot C = (\SI{10^3}{\ohm}
                                           ) \cdot ...

! Emergency stop.
!  ==> Fatal error occurred, no output PDF file produced!
```

### Causa

El paquete `siunitx` tiene su propio parser numérico que **no** reconoce la notación de potencia con `^` de LaTeX (por ejemplo, `10^3`). El parser espera números en formato estándar o en notación científica con `e` (por ejemplo, `1e3`). Al encontrar el carácter `^`, el parser no puede interpretar el número, emite un error y aborta la compilación con un `Emergency stop` porque la lectura del argumento queda incompleta (runaway argument).

### Solución

Usar la notación con `e` que `siunitx` sí reconoce, o escribir el número directamente:

```latex
% Antes (incorrecto — siunitx no acepta '^'):
\SI{10^3}{\ohm}

% Después (correcto — notación científica con 'e'):
\SI{1e3}{\ohm}

% Alternativa (correcto — valor numérico directo):
\SI{1000}{\ohm}
```

> **Nota:** La notación `e` de `siunitx` es equivalente a $\times 10^n$. Por ejemplo, `\SI{4.7e-6}{\farad}` produce "4.7 × 10⁻⁶ F". Si se necesita mostrar explícitamente la potencia de 10 como parte de una expresión matemática, se debe usar modo math puro fuera de `\SI`: `$10^3\,\si{\ohm}$`.

> **Archivo afectado:** `cursos/INT_ELECTRONICA/ejercicios/03/problemario_sems_4_5.tex`

---

## 10. Uso de `\\` Dentro de `\multicolumn` en un Entorno `tabular`

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla con una cascada de errores que comienza con:

```text
! Missing \endgroup inserted.
l.78 ...{imagen\_1.jpeg}\\\texttt{imagen\_2.jpeg}}
! Missing } inserted.
l.79 \end
! Missing \cr inserted.
l.79 \end
! Misplaced \cr.
l.79 \end
```

Latexmk puede además cachear el error y reportar en ejecuciones posteriores:

```text
Collected error summary (may duplicate other messages):
  pdflatex: gave an error in previous invocation of latexmk.
```

### Causa

En un entorno `tabular`, el comando `\\` tiene un significado especial: indica el fin de una fila de la tabla. Cuando se utiliza `\\` dentro de un `\multicolumn{...}{...}{...}` para intentar insertar un salto de línea dentro de una celda, LaTeX lo interpreta como un terminador de fila, rompiendo la estructura de la tabla y generando errores en cascada de `Missing \endgroup`, `Missing }` y `Misplaced \cr`.

En este caso, el script generador `execution/generar_informe_imagen.py` unía los nombres de archivos con `\\\\` (que produce `\\` en el LaTeX generado) dentro de un `\multicolumn`:

```python
# Código Python que generaba el error:
archivos_items = "\\\\".join(
    f"\\texttt{{{tex(Path(a).name)}}}" for a in archivos
)
# Producía: \texttt{imagen\_1.jpeg}\\\texttt{imagen\_2.jpeg}
# Dentro de: \multicolumn{3}{l}{...}
```

### Solución

#### Opción A: Separar con comas (Aplicada)

Unir los nombres de archivo con comas en lugar de `\\`:

```python
# Correcto:
archivos_items = ", ".join(
    f"\\texttt{{{tex(Path(a).name)}}}" for a in archivos
)
```

Produce:

```latex
\textbf{Archivos:} & \multicolumn{3}{l}{\texttt{imagen\_1.jpeg}, \texttt{imagen\_2.jpeg}} \\
```

#### Opción B: Usar `\newline` en lugar de `\\`

Si se necesita un archivo por línea dentro de la celda, usar `\newline` que funciona dentro de `\multicolumn`:

```latex
% Correcto con \newline:
\textbf{Archivos:} & \multicolumn{3}{l}{\texttt{imagen\_1.jpeg}\newline\texttt{imagen\_2.jpeg}} \\
```

#### Opción C: Usar una `tabularx` con `p{}`/`m{}` o un `\parbox`

Para listas más largas, envolver en un `\parbox` o usar columnas de ancho fijo:

```latex
\textbf{Archivos:} & \multicolumn{3}{l}{\parbox[t]{10cm}{%
  \texttt{imagen\_1.jpeg}\\
  \texttt{imagen\_2.jpeg}%
}} \\
```

> **Regla general:** Nunca usar `\\` directamente dentro de `\multicolumn` en un `tabular`. Usar `, `, `\newline`, o envolver en `\parbox`.

> **Archivo afectado:** `execution/generar_informe_imagen.py` (generador automático de informes LaTeX)

---

## 11. Líneas que Sobresalen del Margen Derecho por Rutas Windows Largas (`\textbackslash\{\}`)

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, el log reporta múltiples advertencias de `Overfull \hbox`:

```text
Overfull \hbox (63.15594pt too wide) in paragraph at lines 96--97
Overfull \hbox (11.99368pt too wide) in paragraph at lines 111--118
Overfull \hbox (127.7444pt too wide) in paragraph at lines 119--127
```

En el PDF resultante, las líneas afectadas sobresalen visiblemente por el margen derecho de la página.

### Causa

Las rutas de archivos Windows se escaparon usando secuencias `\textbackslash\{\}` para representar cada barra invertida. Por ejemplo:

```latex
C:\textbackslash\{\}Users\textbackslash\{\}E550\textbackslash\{\}Desktop\textbackslash\{\}CYBERSEGURIDAD\textbackslash\{\}venv\textbackslash\{\}Lib\textbackslash\{\}site-packages\textbackslash\{\}impacket\textbackslash\{\}spnego.py
```

Esta secuencia produce una cadena monolítica sin puntos de ruptura de línea. LaTeX no puede insertar saltos en ninguna posición dentro de la cadena, por lo que la línea completa se extiende más allá del margen cuando la ruta es suficientemente larga.

El problema se origina en la función `tex()` del script generador `execution/generar_informe_imagen.py`, que escapa la barra invertida `\` a `\textbackslash{}` y las llaves `{` `}` a `\{` `\}`, produciendo la combinación `\textbackslash\{\}` que es correcta semánticamente pero no permite ruptura.

### Solución

#### Opción A: Usar `\path{}` del paquete `url` (Aplicada)

El paquete `url` (incluido con `\usepackage{url}`) proporciona el comando `\path{}` que renderiza rutas de archivo en fuente monoespaciada y permite saltos de línea automáticos en los separadores (`\`, `/`, `.`):

```latex
% En el preámbulo:
\usepackage{url}

% En el cuerpo:
\path{C:\Users\E550\Desktop\CYBERSEGURIDAD\venv\Lib\site-packages\impacket\spnego.py}
```

> **Nota:** Dentro de `\path{}` no se necesita escapar las barras invertidas ni los guiones bajos — el comando los maneja literalmente, similar a `\verb`.

#### Opción B: Agregar `\sloppy` y `\emergencystretch` como medida general

Para dar más flexibilidad al algoritmo de ruptura de líneas en todo el documento:

```latex
% En el preámbulo:
\sloppy
\emergencystretch 3em
```

Esto permite que LaTeX acepte espacios inter-palabra más amplios antes de reportar un overfull, reduciendo los desbordes en párrafos con palabras largas o monoespaciadas. No es una solución específica para rutas, pero ayuda como complemento.

#### Opción C: Envolver en `\seqsplit{}` del paquete `seqsplit`

Para cadenas extremadamente largas sin espacios (como hashes o URLs):

```latex
\usepackage{seqsplit}
\texttt{\seqsplit{C:\textbackslash{}Users\textbackslash{}E550\textbackslash{}...}}
```

> **Regla general para rutas de archivo:** Usar siempre `\path{}` (del paquete `url`) para rutas Windows/Unix en lugar de escaparlas manualmente con `\textbackslash\{\}`. El comando `\path{}` es más legible en el fuente LaTeX y produce saltos de línea automáticos en el PDF.

> **Archivos afectados:**
> - `docs/IMAGENES/informe_imagen/informe_analisis_imagen_1_imagen_2.tex`
> - `execution/generar_informe_imagen.py` (origen del problema — función `tex()`)

---

## 12. `Bad math environment delimiter` por Escapes en f-strings de Python (`\[`)

### Síntoma / Mensaje de Error

Al compilar un documento LaTeX autogenerado por un script Python, la compilación falla repentinamente en líneas de texto o encabezados donde se esperaba un salto de línea con espaciado personalizado (ej. `\\[4pt]`). El error mostrado es:

```text
! LaTeX Error: Bad math environment delimiter.
l.68 ...large Examen de Razonamiento y Cálculo}\[
                                                  8pt]
```

Posteriormente pueden aparecer errores como `Command \end{equation*} invalid in math mode.` debido a que LaTeX cree que se inició un bloque matemático y nunca se cerró.

### Causa

El generador Python usa *f-strings* regulares (`f"..."`) en lugar de *raw f-strings* (`fr"..."`). 
Cuando se desea insertar un salto de línea LaTeX con tamaño (ej. `\\[4pt]`), en un f-string normal de Python las barras invertidas dobles `\\` se escapan y se evalúan como una sola barra `\`. 

Por lo tanto, la secuencia Python `\\[4pt]` se imprime en el archivo `.tex` generado como `\[4pt]`. 
En LaTeX, el comando `\[` es un delimitador de apertura para el entorno de ecuaciones matemáticas sin numeración (`displaymath`). LaTeX interpreta el `\[` como inicio de matemáticas y el `4pt]` como contenido literal de la ecuación, rompiendo la estructura de la página y el compilador.

### Solución

Al utilizar *f-strings* convencionales para generar código LaTeX, se deben agregar **cuatro** barras invertidas consecutivas para producir dos barras reales en el texto de salida.

```python
# Antes (incorrecto, genera `\[4pt]`):
head = f"""
\begin{{center}}
  {{\Large\bfseries\color{{azulTitulo}} ELECTRÓNICA}}\\[4pt]
\end{{center}}
"""

# Después (correcto, genera `\\[4pt]`):
head = f"""
\begin{{center}}
  {{\Large\bfseries\color{{azulTitulo}} ELECTRÓNICA}}\\\\[4pt]
\end{{center}}
"""
```

**Nota:** Si en su lugar usas cadenas raw (`r"..."` o `fr"..."`), no necesitas la doble escapada. `\\[4pt]` en una raw string producirá correctamente `\\[4pt]` en el archivo. Sin embargo, en plantillas grandes con múltiples comandos LaTeX (como `\begin`, `\fancyhead`, etc.), cambiar una cadena normal a raw de golpe puede romper todos los demás comandos donde solo pusiste `\\comando` creyendo que se requería escape.

> **Archivos afectados:**
> - `execution/generar_examen_latex.py` (Líneas donde se define el encabezado y pie de examen/solucionario).

---

## 13. Símbolos Matemáticos Incompatibles en Modo Texto (`\text{...}`)

### Síntoma / Mensaje de Error

Al compilar un documento que contiene notación matemática generada por un LLM, la compilación falla con cientos de errores en cascada indicando la falta de delimitadores matemáticos o llaves de cierre:

```text
! Missing } inserted.
<inserted text>
                }
l.182   \rule{0.6\linewidth}{0.4pt} \\[6pt]

! Missing $ inserted.
<inserted text>
                $
```

Estos errores a menudo apuntan erróneamente al final de un bloque, entorno o ecuación (ej. `\rule...`) en lugar de apuntar a la verdadera línea defectuosa donde inició el desajuste de entornos.

### Causa

El problema ocurre porque el código generado insertó macros que son estrictamente matemáticas (como `\Omega` o `\mu`) dentro del comando `\text{...}`, el cual obliga a LaTeX a procesar su contenido en modo texto. 

```latex
% Incorrecto (Provoca fallos en cascada "Missing $ inserted"):
La resistencia equivalente es $4.7\text{ k\Omega}$
El capacitor de entrada es $1\text{ \mu F}$
```

Cuando LaTeX encuentra `\Omega` en modo texto, intenta forzar la entrada a modo matemático automáticamente, insertando un símbolo `$` que desbalancea el entorno actual, desencadenando múltiples advertencias y deteniendo eventualmente la compilación.

### Solución

Los comandos matemáticos **deben** estar rodeados por el entorno matemático (`$`...`$`). Al utilizar `\text{...}` (proporcionado por `amsmath`), asegúrate de que el texto puro quede dentro y el comando matemático regrese al bloque matemático.

```latex
% Correcto (Cerrando \text{} antes del símbolo matemático):
La resistencia equivalente es $4.7\text{ k}\Omega$
El capacitor de entrada es $1\text{ }\mu\text{F}$
% o mejor aún:
El capacitor de entrada es $1\,\mu\text{F}$
```

**Estrategia automatizada:** En flujos donde el LLM pueda generar frecuentemente errores de sintaxis como `\text{ k\Omega}`, es recomendable aplicar una limpieza (sanitización) mediante expresiones regulares antes de mandar el archivo a compilar con `pdflatex`.

> **Implementada:** `execution/generar_examen_latex.py` ya aplica `_fix_text_math()` en la función `tex()` (rama matemática): extrae cualquier comando `\omega`, `\Omega`, `\mu`, etc. de dentro de `\text{}` mediante la regex `\\text\{([^}]*)\}` y lo reescribe como `\text{ k}\Omega`. Aplicar la misma sanitización a cualquier nuevo generador que inyecte texto LLM en modo matemático.

> **Archivos afectados (Históricamente):**
> - Archivos `.tex` generados automáticamente por el modelo `gemini-2.5-flash` y otros LLMs propensos a cometer descuidos con el anidamiento de `\text{}`.

---

## 14. Clave Desconocida en `tcolorbox` (`/tcb/fill`)

### Síntoma / Mensaje de Error

Al compilar un documento que utiliza el paquete `tcolorbox`, la compilación falla con el siguiente error:

```text
! Package pgfkeys Error: I do not know the key '/tcb/fill', to which you passed
 'primary', and I am going to ignore it. Perhaps you misspelled it.
```

### Causa

Se intentó utilizar la clave `fill` dentro de las opciones de un `tcolorbox` o en uno de sus estilos internos (como `boxed title style`). Aunque `fill` es válido en TikZ, las cajas principales y títulos de `tcolorbox` utilizan su propio motor de claves de color de fondo, el cual se define con `colback`.

### Solución

Reemplazar la clave `fill` por `colback` dentro de las opciones de `tcolorbox`.

```latex
% Antes (incorrecto - fill no es una clave de tcolorbox):
boxed title style={
    fill=primary,
    rounded corners,
    arc=2mm
}

% Después (correcto - usando colback):
boxed title style={
    colback=primary,
    rounded corners,
    arc=2mm
}
```

> **Nota:** La clave `fill` sí es válida cuando se usa en estilos puramente de TikZ dentro de `tcolorbox`, como por ejemplo en `interior style={fill=white}`.

---

## 15. Caracteres de Dibujo de Árbol (├ └) Dentro de `lstlisting` (Paquete `listings`)

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla con múltiples errores repetidos en las líneas que contienen caracteres de dibujo de árbol (├, └) dentro de un entorno `lstlisting`:

```text
LaTeX Error: Invalid UTF-8 byte sequence (�\lst@FillFixed@\lst@EC�).
...
LaTeX Error: Invalid UTF-8 byte "9C.
...
l.37 ├──
               .agent/           # Instrucciones del sistema para ...

LaTeX Error: Invalid UTF-8 byte "94.
...
l.44 └──
               requirements.txt  # Dependencias ...
```

### Causa

El paquete `listings` no soporta nativamente la codificación UTF-8 cuando se compila con `pdflatex`. Los caracteres multibyte de dibujo de árbol (├ U+251C, └ U+2514, ─ U+2500) utilizados para representar estructuras de directorios no son reconocidos por el motor de tipografía, que espera secuencias de un solo byte. El error se manifiesta en cada línea que contiene estos caracteres dentro de un bloque `lstlisting`.

Notar que existe una diferencia con el error #7: mientras que las tildes y eñes se pueden mapear con `literate`, los caracteres de dibujo de árbol no tienen equivalentes directos en LaTeX y mapearlos con `literate` sería poco práctico.

### Solución

Reemplazar los caracteres de dibujo de árbol (├, └, ─) por sus equivalentes ASCII dentro del bloque `lstlisting`:

```latex
% Antes (incorrecto — caracteres UTF-8 no soportados):
\begin{lstlisting}
proyecto/
├── src/
├── docs/
└── README.md
\end{lstlisting}

% Después (correcto — ASCII puro):
\begin{lstlisting}
proyecto/
|-- src/
|-- docs/
|-- README.md
\end{lstlisting}
```

Alternativamente, se puede usar el paquete `pmboxdraw` que añade soporte para caracteres de dibujo de caja en modo texto:

```latex
\usepackage{pmboxdraw}
```

Sin embargo, la opción más simple y portable es usar `|--` en lugar de los caracteres Unicode.

### Puntos Clave

- Usar `|--` en lugar de `├──` para ramas intermedias.
- Usar `|--` en lugar de `└──` para la última rama (o `\--` si se requiere diferenciación visual).
- Evitar siempre caracteres Unicode de dibujo de caja/línea dentro de `lstlisting` con `pdflatex`.
- Si se usa `xelatex` o `lualatex` en lugar de `pdflatex`, este problema no existe, ya que esos motores manejan UTF-8 nativamente.

> **Archivo afectado:** `docs/AGENTE_IA/manual_nuevo_proy.tex` (árbol de directorios en listing)

---

## 16. Error de `\noalign` (`Misplaced \noalign. \hline ->\noalign`) en tablas (`tabular`, `tabularx`)

### Síntoma / Mensaje de Error

Al compilar con `pdflatex` o `latexmk`, la compilación falla al procesar una tabla, reportando el siguiente error:

```text
! Misplaced \noalign.
\hline ->\noalign 
                  {\ifnum 0=`}\fi \let \hskip \vskip \let \vrule \hrule \let...
l.108 \end{tabularx}
```

### Causa

Este error ocurre cuando se coloca una línea horizontal (`\hline`) en una tabla sin haber cerrado previamente la fila actual. En LaTeX, `\hline` debe colocarse inmediatamente después de un salto de fila (`\\`). Si el contenido de la celda (ya sea texto, un entorno como `itemize`, o un comando de espaciado como `\vspace`) está seguido directamente por `\hline` sin el `\\` intermedio, LaTeX se confunde e intenta procesar la línea como parte del texto de la celda, arrojando un error interno de alineación (`\noalign`).

### Solución

Asegurarse de terminar el contenido de la fila con el comando `\\` antes de invocar `\hline`.

```latex
% Antes (incorrecto - falta \\ antes de \hline):
\end{itemize}
\vspace{10cm}
\hline

% Después (correcto - fila terminada explícitamente):
\end{itemize}
\vspace{10cm} \\
\hline
```

> **Regla general:** Nunca escribir `\hline` sin haber usado `\\` al final del texto/contenido que lo precede inmediatamente en una tabla.
> **Archivo afectado:** `GIDEAL/Planilla de actualizacion CIUDO con orcid.tex`

---

## 17. Un `.style` de `\tcbset` NO Es un Entorno: `\begin{cajaContenido}` Falla con `Environment undefined`

### Síntoma / Mensaje de Error

Al recompilar un documento infográfico, la compilación falla con dos errores encadenados:

```text
! LaTeX Error: Environment cajaContenido undefined.
! LaTeX Error: \begin{document} ended by \end{cajaContenido}.
l.548 \begin{cajaContenido}
```

El síntoma es engañoso en un aspecto concreto: **`-interaction=nonstopmode` no se detiene aquí.** Sigue, produce un PDF igual, y la "compilación" aparenta tener éxito salvo por esas dos líneas de error. Un flujo que solo comprueba "existe el PDF" (`compile_latex_code()` devuelve `success=True` si el fichero existe) **da por bueno un documento roto**.

### Causa

`cajaContenido` está declarada como **estilo** dentro de `\tcbset`, no como entorno:

```latex
\tcbset{
  cajaContenido/.style={ enhanced, breakable, arc=5pt, ... },  % ← es un ESTILO
  cajaFortaleza/.style={ ... },
}
```

Un `.style` se consume como **opción** de un `tcolorbox`, no como `\begin{...}`. Son dos cosas distintas:

| Declaración | Se usa como | Definido con |
|---|---|---|
| `cajaContenido/.style={...}` | `\begin{tcolorbox}[cajaContenido, title={...}]` | `\tcbset{...}` |
| `\newtcolorbox{cajaContenido}{...}` | `\begin{cajaContenido}` | `\newtcolorbox` |

Por eso el preámbulo canónico `execution/estilo_infografia.py` declara las dos familias: `\tcbset` para los **estilos** (`tarjetaDato`, `cajaContenido`, `cajaFortaleza`, `cajaMejora`, líneas 155-210) y `\newtcolorbox` para los **entornos** (`cajaRecuerda`, `cajaConcepto`, `cajaEjemplo`, `cajaEjercicio`, `cajaReto`, líneas 280-336).

### Solución (aplicada en `docs/COMPUTO_PARALELO/diseno_cluster.tex`)

Usar la forma que ya emplean los 10+ documentos restantes del repo:

```latex
% Antes (incorrecto — el .style no es un entorno):
\begin{cajaContenido}
  ...
\end{cajaContenido}

% Después (correcto — estilo como opción del tcolorbox):
\begin{tcolorbox}[cajaContenido]
  ...
\end{tcolorbox}
```

> **Regla general:** antes de escribir `\begin{algo}`, comprobar si `algo` está declarado como `.style=` dentro de `\tcbset` (→ usar `[algo]`) o como `\newtcolorbox` (→ usar `\begin{algo}`). `\newtcolorbox{nombre}{...}` **crea** el entorno; `nombre/.style={...}` **solo** crea estilo. Si el nombre existe como `.style` y aun así se usa como entorno, el error es exactamente este.
>
> Y al revés: si quieres un entorno nuevo, no añadas un `.style` al `\tcbset` y luego lo uses como `\begin{...}`; declara `\newtcolorbox`.

### Cómo se detecta: leer los errores del log, no solo la existencia del PDF

`compile_latex_code()` devuelve `success=True` si el PDF existe, y en `nonstopmode` el PDF existe aunque el documento esté roto. Para afirmar que algo "compila limpio" hay que **parsear el `.log` en busca de líneas `!`**, no confiar en el flag:

```python
log = open(os.path.join(out_dir, f"{job_name}.log"), encoding="utf-8", errors="ignore").read()
errores = re.findall(r"^! (.+)$", log, re.M)      # 0 es la condición de "limpio"
overfull  = len(re.findall(r"Overfull \\hbox", log))   # cosmético si > 0
```

`Overfull \hbox` (texto que se sale del margen) es cosmético; `!` (error) no lo es. `Underfull \hbox` también es cosmético.

### Trampa del propio `compile_latex.py`: compilar en el directorio del entregable borra ficheros

`clean_latex_aux_files(output_dir)` (línea 16) hace `os.walk` sobre **todo** el `output_dir` y **borra cada fichero cuya extensión no esté en su `KEEP_EXTENSIONS`**:

```python
KEEP_EXTENSIONS = [".tex", ".pdf", ".py", ".md", ".json", ".sh", ".png", ".jpg", ".jpeg", ".zip", ".ipynb", ".kicad_sch", ".txt"]
```

Solo se limpian `.aux`, `.log`, `.out`, `.toc`… **si el destino es `.tmp/latex_build/`**. Si se compila con `output_dir=docs/MANUAL/`, la misma función recorre el directorio de entregables y puede llevarse `.svg`, `.eps`, `.docx`, `.bmp` o cualquier otra extensión que no esté en esa lista. Por eso los documentos de `docs/` se compilan **aislados** en `.tmp/latex_build/<job>/` y luego se copia el PDF resultante encima:

```python
contenido = open(ruta_tex, encoding="utf-8").read()
res = compile_latex_code(contenido, job_name=job,
                         output_dir=f".tmp/latex_build/{job}", clean=False)
if not re.findall(r"^! (.+)$", log, re.M):
    shutil.copy2(pdf_generado, ruta_tex[:-4] + ".pdf")
```

### Interfaz real del script (no acepta rutas)

```text
usage: compile_latex.py [-h] [--test]
```

No existe `compile_latex.py <fichero.tex>`. El punto de entrada es la función pública, que se invoca por importación:

```python
import sys; sys.path.insert(0, "execution")
from compile_latex import compile_latex_code
res = compile_latex_code(contenido, job_name="mi_doc", output_dir=..., clean=False)
```

- `output_dir` por defecto: `.tmp/latex_build/`
- `clean=False` deja el `.log` para poder inspeccionarlo (imprescindible para el punto anterior)
- `--test` solo hace una compilación de prueba, no compila ficheros del repo
- El MCP `mcp_latex_server.py` es quien lo expone como herramienta

> **Archivos afectados:**
> - `docs/COMPUTO_PARALELO/diseno_cluster.tex` (líneas 548-550: `\begin{cajaContenido}` → `\begin{tcolorbox}[cajaContenido]`)
> - `execution/compile_latex.py` (`clean_latex_aux_files`, línea 16; `compile_latex_code`, línea 29)
> - `execution/estilo_infografia.py` (referencia: qué es `.style` y qué es `\newtcolorbox`)

---

## 18. `%` Sin Escapar en una Celda de Tabla: el Síntoma Aparece Dos Filas Más Abajo (`Misplaced \noalign`)

### Síntoma / Mensaje de Error

Al compilar, la tabla falla con una cascada que **no señala la celda culpable**:

```text
! Misplaced \noalign.
\midrule ->\noalign
l.430 \midrule
! Missing } inserted.
l.431 $
       I_1$ & $\ldots$ & $\ldots$ & $\ldots$ & mA \\
! Missing \cr inserted.
! Misplaced \cr.
```

y en casos peores `==> Fatal error occurred, no output PDF file produced!`.

### Causa

En una cabecera o celda se escribió un `%` literal:

```latex
\begin{tabular}{@{}ccccc@{}}
\toprule
Magnitud & Calculada & Medida & Desvío (%) & Unidad \\   % ← ese % comenta el resto
\midrule
```

`%` es el carácter de comentario de TeX: todo lo que sigue hasta el fin de línea
**desaparece**, incluido el `\\` que cerraba la fila. LaTeX llega entonces a
`\midrule` sin haber terminado la fila anterior y `\noalign` queda fuera de sitio.
El error se reporta en la línea del `\midrule` o del `\bottomrule`, no en la del
`%`, que es lo que hace caro el diagnóstico.

### Solución

Escapar siempre: `\%`.

```latex
Magnitud & Calculada & Medida & Desvío (\%) & Unidad \\
```

> **Regla general:** cualquier string que se inyecte en LaTeX **crudo** (celdas de
> tabla, `fundamento_tex`, `figura_tex`) debe llevar `%`, `&`, `#`, `_` y `$`
> deliberados y correctos; nadie los escapa por ti. En los campos que sí pasan por
> un escapador (`_t()`) el `%` se convierte solo.
>
> **Detección temprana:** `execution/generar_material_curso.py::_unicode_crudo`
> recorre las celdas y los campos `*_tex` durante la validación y rechaza con
> código 3 tanto un `%` sin escapar como un carácter Unicode que pdflatex no
> compone, así que este fallo ya no cuesta un ciclo de compilación.

> **Archivos afectados:**
> - `cursos/LABORATORIO_II_FISICA/curso.yaml` (`practica.tabla_datos.columnas`, `apendices[].tabla.filas`)
> - `execution/generar_material_curso.py` (`_tabla_columnas`: celdas crudas a propósito)

---

## 19. `\,` Seguido de `\%` en Modo Matemático con `babel` `spanish`: `! Incompatible glue units`

### Síntoma / Mensaje de Error

```text
! Incompatible glue units.
\es@sppercent ...\ifnum \gluestretchorder \lastskip =\z@ \unskip \fi \textorma...
l.384   u(V) = a\,\%
                    \cdot V + b\cdot \mathrm{d\acute{i}g}
I'm going to assume that 1mu=1pt when they're mixed.
```

### Causa

`babel` con `spanish` redefine `\%` (`\es@sppercent`) para añadir espaciado fino
antes del signo, e inspecciona `\lastskip` para decidir. Dentro de modo matemático,
`\,` pega **glue de tipo `mu`** (math unit), y el código de babel intenta operarlo
contra glue `pt`: unidades incompatibles.

### Solución

No mezclar `\,` con `\%` en modo matemático. Tres salidas, en orden de preferencia:

```latex
% A) Sacar el signo de porcentaje de la fórmula y explicarlo en prosa
u(V) = a \cdot V + b \cdot \mathrm{d\acute{i}g}   % con a en tanto por uno

% B) Usar espacio de texto en vez de \,
a\ \% \cdot V

% C) Poner el \% fuera del modo matemático
$a$~\% de la lectura
```

En **modo texto** `\%` no da este problema (el `\lastskip` es `pt`), de modo que
`0,5 \% más 2 dígitos` dentro de una celda es correcto.

> **Archivos afectados:**
> - `cursos/LABORATORIO_II_FISICA/curso.yaml` (`practica.fundamento_tex` de la semana 1)

---

## 20. `galvanometer` No Existe como Bipolo de circuitikz 1.6.x

### Síntoma / Mensaje de Error

```text
! Package pgfkeys Error: I do not know the key '/tikz/galvanometer' and I am going
to ignore it. Perhaps you misspelled it.
! Package pgfkeys Error: I do not know the key '/tikz/l', to which you passed '$G$'
```

El segundo error es en cascada: al ignorarse la clave desconocida, el resto de
opciones del `to[...]` se reinterpreta como claves sueltas.

### Causa

circuitikz tiene `ammeter`, `voltmeter`, `ohmmeter`, `sQmeter`… pero **no**
`galvanometer`. Es un nombre plausible que no existe en el paquete.

### Solución

Usar un instrumento existente y nombrar el papel en la etiqueta o en el pie de
figura:

```latex
% Antes (inexistente):
\draw (2,3) to[galvanometer, l=$G$] (2,0);
% Después:
\draw (2,3) to[ammeter, l=$G$] (2,0);
```

> **Punto clave:** ante `I do not know the key '/tikz/<algo>'`, el arreglo no es
> añadir paquetes: es comprobar el nombre del bipolo en el manual de circuitikz.
> Los nombres inventados por un LLM son la causa más frecuente de este error.

> **Archivos afectados:**
> - `cursos/LABORATORIO_II_FISICA/curso.yaml` (`practica.figura_tex` de la semana 2, puente de Wheatstone)

---

## 21. Unicode Literal en LaTeX **Crudo**: `Unicode character Ω (U+03A9) not set up for use with LaTeX`

### Síntoma / Mensaje de Error

```text
! LaTeX Error: Unicode character μ (U+03BC) not set up for use with LaTeX.
! LaTeX Error: Unicode character Ω (U+03A9) not set up for use with LaTeX.
```

Solo en algunos documentos del mismo lote: los que llevan esos caracteres en una
región cruda.

### Causa

`pdflatex` con `inputenc utf8` cubre latin-1 (acentos, eñe) pero **no** griegas ni
símbolos como `·` (U+00B7). En este repo hay dos caminos para el texto:

| Camino | Qué ocurre con `Ω` |
|---|---|
| Campo escapado (`_t()` en `generar_material_curso.py`) | El mapa `_UNICODE` lo traduce a `$\Omega$` y compila |
| LaTeX crudo (celdas de `tabla_datos`, `fundamento_tex`, `figura_tex`) | Pasa intacto a pdflatex y **revienta** |

La asimetría es la trampa: el mismo carácter funciona en una lista de `contenidos`
y falla en una celda de tabla.

### Solución

En regiones crudas, escribir la macro:

```latex
% Antes (crudo, falla):
- ['Caja de décadas', '0 a 9999 Ω', 'Pasos de 1 Ω']
- ['Electrolítico', '1 μF · 10 μF', 'Polarizado']
% Después:
- ['Caja de décadas', '0 a 9999 $\Omega$', 'Pasos de 1 $\Omega$']
- ['Electrolítico', '1 $\mu$F, 10 $\mu$F', 'Polarizado']
```

Para el punto medio, o se usa `$\cdot$` o se sustituye por coma (en una tabla de
valores la coma es tipográficamente mejor y evita doce cambios de modo matemático).

**Detección temprana:** `execution/generar_material_curso.py::_unicode_crudo`
recorre celdas y campos `*_tex` en la validación y devuelve código 3 con la macro
sugerida, en vez de descubrirlo tras una compilación completa. Cubre todo carácter
`ord(ch) > 127` salvo `_ASCII_SEGURO = "áéíóúüñÁÉÍÓÚÜÑ"`.

> **Archivos afectados:**
> - `cursos/LABORATORIO_II_FISICA/curso.yaml` (tablas de los apéndices 1, 2 y 3)
> - `execution/generar_material_curso.py` (`_unicode_crudo`, `_validar_tabla`, `validar`)
> - `execution/test_generar_material_curso.py` (`test_unicode_en_latex_crudo_falla`)

---

## 22. `Overfull \hbox` de una **celda**, no de la tabla: estrechar la columna lo empeora

### Síntoma / Mensaje de Error

```text
Overfull \hbox (4.61145pt too wide) in paragraph at lines 426--426
```

El aviso apunta a la línea del `\begin{tabular}` (o del `\toprule`), no a la celda que
se sale, y la tabla "parece" caber porque la suma de `anchos` está dentro del margen.

### Causa

En columnas `p{...}` el ancho lo fija el preámbulo, pero una **palabra** más larga que
la columna desborda igual y LaTeX lo reporta como `Overfull \hbox` de ese párrafo. Si
se reacciona estrechando más la tabla, el desbordamiento **crece** (`4,6 pt` → `7,5 pt`):
el diagnóstico correcto es que la columna es demasiado estrecha para su contenido, no
que la tabla sea ancha.

Caso real: `Comportamiento` en una columna `p{2.0cm}` y `Discriminante` (cabecera en
negrita) en `p{1.7cm}`.

### Solución

Anchar la columna del texto largo y compensar quitando ancho a las demás, manteniendo
la suma total. El overfull desaparece sin tocar el margen.

```yaml
# Antes: suma 13.8, pero "Comportamiento" no cabe en 2.0 cm
anchos: [3.4, 2.0, 2.8, 2.4, 3.2]
# Después: suma 12.8, la columna del texto largo pasa a 2.6 cm
anchos: [3.0, 2.6, 2.4, 2.1, 2.7]
```

### Cómo verificarlo (la trampa del `grep`)

`grep -c 'Overfull \\\\hbox' log` busca **dos** barras invertidas y devuelve `0`
siempre. Para contar de verdad:

```bash
grep -cF 'Overfull \hbox' .tmp/latex_build/<job>/<job>.log
```

O mejor, no parsear a mano: el campo `overfull` de `python3 execution/verificar_pdf.py
--pdf <pdf> --log <log>` es la fuente de verdad y además distingue errores (`!`),
overfull y solapes.

> **Archivos afectados:**
> - `cursos/CYBERSEGURIDAD/curso.yaml` (`semanas[7].ejemplos[3].tabla.anchos`, semana 8 grupo 4)
> - `cursos/CYBERSEGURIDAD/curso.yaml` (`semanas[8].ejemplos[3].tabla.anchos`, semana 9 grupo 4)

---

## 23. `itemize` Vacío en `nonstopmode`: `Something's wrong--perhaps a missing \item` y PDF Igual

### Síntoma / Mensaje de Error

```text
! LaTeX Error: Something's wrong--perhaps a missing \item.
l.361 \end{itemize}
```

Con `-interaction=nonstopmode` el PDF **se genera igual**, así que un flujo que solo
comprueba "existe el PDF" (`compile_latex_code()` devuelve `success=True`) lo da por
bueno. El único indicio es la línea `!` en el `.log`.

### Causa

Se emite `\begin{itemize}[...]` seguido inmediatamente de `\end{itemize}` cuando la
lista de entrada está vacía. Es el caso típico de una plantilla que pinta secciones
"de rol" para todas las variantes, pero una variante (aquí, el cierre individual
`grupo: 0`) no tiene rol: `rol.get("en_la_practica")` devuelve `[]`.

### Solución

No emitir la sección cuando no hay contenido, o sustituirla por un párrafo fijo:

```python
if es_cierre:
    partes.extend([
        _seccion_ejemplo("user-shield", "Trabajo individual"),
        _t("El cierre no reparte responsabilidad por roles: ..."),
    ])
else:
    partes.append(_lista([...]))   # solo si la lista no está vacía
```

Y verificar siempre el `.log`, no la existencia del PDF:

```python
errores = re.findall(r"^! (.+)$", open(log, encoding="utf-8", errors="ignore").read(), re.M)
```

> **Archivos afectados:**
> - `execution/generar_instrucciones_semana.py` (`tex_ejemplo_grupo`, rama `es_cierre`)
> - `cursos/CYBERSEGURIDAD/docs/cierre_10.tex`

---

## 24. Icono FontAwesome Ancho en `\bandaTitulo` → `Overfull \hbox` de ~3-7pt en la Banda de Portada

### Síntoma / Mensaje de Error

Al compilar un documento infográfico que usa `\bandaTitulo` con un icono de FontAwesome5 **más ancho que alto** (p. ej. `file-signature`, `balance-scale`), el log reporta un único overfull en la línea del `\bandaTitulo`:

```text
Overfull \hbox (6.79301pt too wide) in paragraph at lines 349--349
 [][]\U/fontawesomefree0/solid/n/30 8[]
```

El PDF se genera igual, pero el flujo de verificación (`execution/verificar_pdf.py` y la convención del paquete: 0 `Overfull \hbox`) lo rechaza.

### Causa

`\bandaTitulo` (definida en `execution/estilo_infografia.py`) coloca el icono en una minipage de `0.07\linewidth` (~30.7pt en a4paper con los márgenes del estilo) y lo renderiza a `\fontsize{30}{30}`. Un glyph de 30pt solo cabe si su relación ancho/alto es ≤ ~1.02. Los iconos FA5 con aspect ratio horizontal la exceden:

| Icono | Aspect ratio (w/h) | Ancho a 30pt | Overfull |
|---|---|---|---|
| `file-signature` | 1.125 | ~33.7pt | +3.0pt |
| `balance-scale` | 1.25 | ~37.5pt | +6.8pt |
| `stamp`, `gavel`, `user-shield` | 1.0 (cuadrados) | 30pt | 0 ✓ |

### Solución

Elegir para `\iconoBanda` **solo iconos cuadrados** de FontAwesome5 (los de bounding box 512×512: `stamp`, `gavel`, `user-shield`, `shield-alt`, `pen-nib`...). El mismo icono ancho SÍ puede usarse en `\iconotexto{}` de secciones (a `\LARGE` no desborda): el problema es exclusivo del tamaño 30pt de la banda.

```latex
% Antes (incorrecto — icono ancho a 30pt):
\renewcommand{\iconoBanda}{file-signature}

% Después (correcto — icono cuadrado):
\renewcommand{\iconoBanda}{stamp}
```

> **Diagnóstico rápido:** el overfull apunta a la línea del `\bandaTitulo` y el glyph en el mensaje es el del icono (`\U/fontawesomefree*/solid/n/30`). No buscar el culpable en las tablas ni en el cuerpo.

> **Archivos afectados:**
> - `cursos/CYBERSEGURIDAD/docs/PAQUETE_SEMANA_03/09_codigo_etica_curso.tex` (`\iconoBanda` = `stamp`)
> - `execution/estilo_infografia.py` (referencia: minipage `0.07\linewidth` + `\fontsize{30}{30}` en `\bandaTitulo`)
