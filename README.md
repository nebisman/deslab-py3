# DESlab para Python 3

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/nebisman/deslab-py3/blob/main/notebooks/DESlab_Colab.ipynb)

**Notebook de la clase:** [notebooks/DESlab_Colab_class.ipynb](notebooks/DESlab_Colab_class.ipynb)
[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/nebisman/deslab-py3/blob/main/notebooks/DESlab_Colab_class.ipynb)

**Control supervisorio (dos máquinas y un buffer):** [notebooks/DESlab_Colab_supervisorio.ipynb](notebooks/DESlab_Colab_supervisorio.ipynb)
[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/nebisman/deslab-py3/blob/main/notebooks/DESlab_Colab_supervisorio.ipynb)

**Supremica y DESlab:** [notebooks/DESlab_supremica.ipynb](notebooks/DESlab_supremica.ipynb)
[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/nebisman/deslab-py3/blob/main/notebooks/DESlab_supremica.ipynb)

**Del modelo al PLC:** [Pequeña factoría sin fallas](notebooks/pequena_factoria_sin_fallas.ipynb).
El notebook explica los supuestos, la síntesis y verificación del supervisor, el mapa de
entradas/salidas, el rearme de los comandos y todos los parámetros del generador OpenPLC.
Guarda el archivo ST y las versiones del entorno para conservar los resultados.

DESlab es una herramienta para el análisis y la síntesis de sistemas a eventos discretos (DES)
modelados como autómatas, escrita originalmente en Python 2.
Esta versión conserva la misma API (`fsa`, `syms`, `draw`, `&`, `//`, `+`, `*`, `~`, `-`, `/`,
`observer`, `diagnoser`, ...) y funciona con Python 3 y las versiones actuales de
[networkx](https://networkx.org) y [graphviz](https://graphviz.readthedocs.io).

El cambio principal es el dibujo: **`draw(G1, G2, ...)` muestra cada autómata directamente en el
notebook** (Jupyter o Google Colab) como una imagen SVG, en lugar de compilar un PDF con LaTeX y
abrir un visor. La salida en LaTeX/TikZ sigue disponible como opción (`drawlatex`, `automaton2tikz`).

## Uso en Google Colab (sin instalar nada en su computador)

**Opción 1: abrir el notebook de ejemplo.**

1. Haga clic en el botón **Abrir en Colab** de arriba (o abra
   <https://colab.research.google.com/github/nebisman/deslab-py3/blob/main/notebooks/DESlab_Colab.ipynb>).
2. Ejecute la primera celda, *Instalación de DESlab desde GitHub*. Instala el paquete con
   `%pip install git+https://github.com/nebisman/deslab-py3.git`. Si Colab advierte que el notebook
   no fue creado por Google, elija *Ejecutar de todos modos*.
3. Ejecute las demás celdas en orden (*Entorno de ejecución → Ejecutar todas*).
4. Para conservar sus cambios use *Archivo → Guardar una copia en Drive*.

El notebook de la clase, con los mismos ejemplos más el algoritmo de verificación de
diagnosticabilidad de Moreira, está en
<https://colab.research.google.com/github/nebisman/deslab-py3/blob/main/notebooks/DESlab_Colab_class.ipynb>.

También puede abrirlo desde Colab con *Archivo → Abrir cuaderno → GitHub*, escribiendo
`nebisman/deslab-py3` y eligiendo `notebooks/DESlab_Colab.ipynb`.

**Opción 2: en un notebook nuevo de Colab**, escriba en la primera celda:

```python
%pip install -q git+https://github.com/nebisman/deslab-py3.git
from deslab import *
```

Colab ya trae `networkx`, `graphviz` y los programas de Graphviz. Cada vez que se reinicia el entorno
de ejecución de Colab hay que volver a ejecutar la celda de instalación.

## Instalación en su computador

Requisitos: Python ≥ 3.9, `networkx` ≥ 2.6, `graphviz` ≥ 0.20 (paquete de Python) y los programas
de [Graphviz](https://graphviz.org/download/) (`dot`). En Ubuntu: `sudo apt install graphviz`;
en macOS: `brew install graphviz`; en Windows: instalador de graphviz.org.

```bash
pip install git+https://github.com/nebisman/deslab-py3.git
```

o, para modificar el código:

```bash
git clone https://github.com/nebisman/deslab-py3.git
cd deslab-py3
pip install -e .
```

Para dibujar inline use Jupyter (`pip install notebook` o JupyterLab) o VS Code con notebooks.

## Uso

```python
from deslab import *

syms('q1 q2 q3 a1 b1 e')
table = [(a1, '\\alpha_1'), (b1, '\\beta_1'), (q1, 'q_1'), (q2, 'q_2'), (q3, 'q_3')]
X = [q1, q2, q3]
Sigma = [a1, b1, e]
X0 = [q1]
Xm = [q1, q3]
T = [(q1, b1, q2), (q2, b1, q3), (q2, e, q3), (q3, a1, q1), (q2, a1, q2)]
G1 = fsa(X, Sigma, T, X0, Xm, table, Sigobs=[a1, b1], Sigcon=Sigma,
         name='$G_1$ -- example 1')

draw(G1, observer(G1), ~G1)      # tres figuras inline en el notebook
G1                               # en la última línea de una celda también se dibuja
```

Dé siempre `Sigcon`, los eventos controlables, en la definición de cada autómata. Si se omite,
DESlab considera controlables todos los eventos, y la composición paralela hereda esa
clasificación. `Sigcon=[]` también se toma como omitido; para un autómata sin eventos
controlables use `Sigcon=set()`.

## Modelos de Supremica

`supremica_to_deslab`, del toolbox [`deslab/toolboxes/supremica.py`](deslab/toolboxes/supremica.py),
convierte un archivo de [Supremica](https://supremica.org) en autómatas de DESlab:

```python
from deslab import *

G_list, SPEC_list, SUP_list = supremica_to_deslab('Maquina_simple_2025.wmod')
M1, M2 = G_list[:2]          # componentes PLANT
E12, = SPEC_list             # componentes SPEC
SUP, = SUP_list              # componentes SUPERVISOR
K = supcontrollable(M1 // M2 // E12, M1 // M2)
print(are_isomorphic(K, SUP))   # True
```

Lee módulos `.wmod`, los que guarda el IDE de Supremica, y archivos `.wdes`, como el supervisor que
calcula `wcheck -synth -o`. Cada lista conserva el orden del archivo. La conversión sigue al
compilador de Supremica:

- los autómatas, sus estados y sus eventos conservan sus nombres, y los dibujos los muestran como
  Supremica, sin interpretar `_` o `^` como LaTeX;
- los eventos de un autómata son los de sus arcos y sus eventos bloqueados;
- `Sigcon` son los eventos `CONTROLLABLE` y `Sigobs` los que no se declaran `Observable="false"`;
- los estados marcados son los que tienen `:accepting`. Si ningún estado lo tiene, todos son marcados.

DESlab no tiene estados prohibidos: los estados con `:forbidden` se conservan como estados comunes,
con una advertencia, y `forbidden='remove'` los elimina con sus transiciones. Los componentes
`PROPERTY` se omiten. Si Supremica rechaza el archivo, la conversión no se detiene: un arco sin eventos se omite y
un componente sin estado inicial da el autómata vacío, ambos con una advertencia
(`SupremicaWarning`). Los autómatas extendidos (variables, guardas y acciones), los bloques
`foreach`, los nodos de grupo y las instancias de módulos no se convierten.
`deslab_to_supremica` hace lo contrario: escribe plantas, especificaciones y supervisores de DESlab
como un módulo que se abre en Supremica.

```python
deslab_to_supremica([M1, M2], [E12], [K], 'dos_maquinas.wmod')
```

Los estados de una composición, que en DESlab son tuplas como `('D1', 'D1', 'B0')`, se escriben como
los nombra Supremica, `D1.D1.B0`, y los nombres en LaTeX de los autómatas pasan a texto. Supremica
declara una sola vez si cada evento es controlable: el módulo usa la clasificación de las plantas,
la misma que usa `supcontrollable(H, G)`, y advierte si los autómatas no coinciden. El módulo trae la
posición de los estados y de las transiciones, calculada con graphviz, para que el editor de
Supremica lo muestre ordenado. Un autómata sin estados marcados, con varios estados iniciales o vacío
se escribe de modo que Supremica lo interprete igual que DESlab. Los autómatas con transiciones
épsilon no se pueden escribir, porque Supremica no las tiene.

La ayuda completa está en `help(supremica_to_deslab)` y `help(deslab_to_supremica)`. El notebook
[DESlab_supremica.ipynb](notebooks/DESlab_supremica.ipynb) convierte los modelos de
[`tests/data/supremica`](tests/data/supremica), sintetiza sus supervisores en DESlab y los compara
con los de Supremica, y escribe un modelo de DESlab como módulo de Supremica. La prueba
[`tests/test_supremica.py`](tests/test_supremica.py) compara la conversión de esos modelos con los
autómatas que compila Supremica y el supervisor que calcula DESlab con el que sintetiza Supremica;
comprueba que los módulos que escribe DESlab se leen de nuevo iguales, que Supremica los compila
como los autómatas de DESlab y que sintetiza con ellos el mismo supervisor; y ejecuta el notebook.

## Generación de Structured Text para OpenPLC

El generador está integrado en DESlab y no requiere TCT ni el proyecto `deslab-st`:

```python
from deslab import generate_ST_OPENPLC

# S y G son autómatas DESlab; actuators asocia eventos con señales del PLC.
st = generate_ST_OPENPLC([S], plants=[G], actuators=actuators,
                         namest="controlador", output_dir="ST_Generated")
```

Devuelve el texto ST y escribe `ST_Generated/controlador.st`. Con varios supervisores,
se requiere una planta por supervisor en el mismo orden. Los autómatas auxiliares, que tienen
su propio estado pero no se sintetizan, se pasan en `Isolated`, y las parejas que convierten una
petición interna en una orden, cuando hacen falta, en `event_pairs`. El programa lleva comentarios
en inglés: al comienzo, lo que hace cada scan y qué supervisor, autómata auxiliar o coordinador
es cada `state[k]`; en cada variable, qué guarda y a qué eventos corresponde; antes del código de
cada autómata, su nombre; y al final de cada transición y de cada orden, su evento. Con
`comments=False` sale sin comentarios. Durante el primer segundo después de arrancar el PLC, el
programa solo actualiza los detectores de flanco: las entradas de los dispositivos esclavos Modbus
valen 0 hasta la primera consulta, y un sensor que vale 1 en reposo daría un flanco de subida
falso. La función y sus ayudantes
privados están en [`deslab/toolboxes/codegen.py`](deslab/toolboxes/codegen.py), sin dependencias adicionales.
Su docstring documenta la API; el [notebook completo](notebooks/pequena_factoria_sin_fallas.ipynb)
presenta un caso ejecutable con señales y auxiliares de rearme.

La carpeta [`notebooks/factory_io`](notebooks/factory_io) reúne otros notebooks
que generan programas ST y, en `Factory scenes`, las escenas de Factory I/O de la pequeña fábrica,
la línea de transferencia y la línea de ensamble:

- [Pequeña fábrica con un supervisor](notebooks/factory_io/LCS_pequena_factoria_st.ipynb):
  el caso de introducción. Explica cómo se definen el contrato con las máquinas, el diccionario
  `actuators` y los autómatas de rearme, revisa el programa línea por línea contra el supervisor
  y sigue su ejecución scan por scan.
- [Pequeña fábrica con un supervisor monolítico](notebooks/factory_io/LCS_monolithic_control_small_factory_openplc.ipynb):
  un solo supervisor para las máquinas y la cinta de alimentación, con los modelos de
  `Small_factory.py` (TCT_Proyect) y tres cambios:
  el pulsador de arranque es un componente de la planta, en lugar de autolazos de `start`; una
  sola especificación, `REQ_start`, pide esperarlo antes de cualquier orden; y el supervisor da
  directamente las órdenes `M1-ON` y `M2-ON`, sin peticiones ni parejas. Explica qué cambia en el
  programa del PLC.
- [Pequeña fábrica con un supervisor para las máquinas y otro para la alimentación](notebooks/factory_io/LCS_modular_by_device_small_factory_openplc.ipynb):
  la versión modular del monolítico, con los mismos eventos, planta y especificaciones. Divide
  `REQ_start` por equipo para que los dos supervisores no compartan órdenes; cada uno da las suyas
  directamente, sin parejas. Comprueba que juntos son iguales al supervisor monolítico y explica
  qué cambia en el PLC.
- [Pequeña fábrica con control modular local](notebooks/factory_io/LCS_local_modular_control_small_factory_openplc.ipynb):
  los modelos del monolítico con dos supervisores, cada uno con su planta local: uno para
  `REQ_Buffer` y `REQ_repair` y otro para `REQ_start`. Comprueba que son no conflictivos y que
  juntos son iguales al supervisor monolítico. Como los dos comparten las órdenes de arranque, las
  dan con las peticiones $e_1$ y $e_2$ y las parejas, y el notebook explica cómo el programa
  combina las peticiones compartidas.
- [Línea de transferencia](notebooks/factory_io/LCS_modular_control_transfer_line_openplc.ipynb):
  la versión DESlab de `Transfer_line.py`, con cuatro supervisores locales y dos supervisores de
  la línea que son conflictivos; el generador detecta el conflicto y agrega el coordinador.
- [Línea de ensamble](notebooks/factory_io/LCS_assembly_line_openplc.ipynb): la versión DESlab
  de `Assembly_line.py`, con cinco supervisores locales.

Los notebooks de la línea de transferencia y la línea de ensamble definen sus modelos con `fsa` y
solo con los autolazos necesarios, y generan un programa idéntico, byte por byte, al que genera TCT
con el script correspondiente de TCT_Proyect (copiados en la misma carpeta), salvo los comentarios
y el nombre del programa: DESlab lo llama `supcon` y TCT `tesis0`. Los programas para las escenas, incluidos los del supervisor monolítico y de sus
dos versiones modulares, están en
[`notebooks/factory_io/ST_generated`](notebooks/factory_io/ST_generated). La prueba
[`tests/test_openplc_notebooks.py`](tests/test_openplc_notebooks.py) ejecuta las celdas de los
notebooks, simula scan por scan el programa de la pequeña fábrica con un supervisor, compara los
de TCT, sin comentarios y con el nombre `tesis0`, con la huella SHA-256 de los programas de TCT y comprueba que los archivos de
`ST_generated` son los que generan los notebooks.

Las salidas conservan su valor hasta que otra acción las cambie. El ejemplo explicita
el protocolo de arranque, fin y rearme, así como el supuesto de eventos en scans distintos.
El programa configura una tarea de 20 ms e incluye un bloque aleatorio específico de
OpenPLC. Generar el archivo no sustituye su compilación y prueba con el runtime y las
direcciones de E/S elegidas. La coordinación entre pares tampoco sustituye el análisis
de no bloqueo global cuando hay más de dos supervisores.

Para ejecutar las pruebas del módulo y del resto de DESlab:

```bash
python -m pip install -e ".[test,plot]"
python -m pytest tests
```



## Licencia

DESlab se distribuye bajo la licencia MIT. Vea el archivo [LICENSE](LICENSE).
