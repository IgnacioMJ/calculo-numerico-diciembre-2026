# Simulador de Métodos Numéricos

Simulador web de métodos numéricos aplicados a Ingeniería en Sistemas. Todo se calcula en el navegador con Python (Pyodide, en un worker) y cada resultado muestra sus entradas exactas, la fórmula con su fuente, la tabla completa de iteraciones, el motivo de corte y las advertencias.

El sitio tiene las cinco unidades: cinco problemas de infraestructura, redes y monitoreo, resueltos con los métodos de la materia. Cambiás los datos y ves cada iteración en la tabla y en un gráfico animado, paso a paso.

| Unidad (página) | Problema de Sistemas | Métodos |
|---|---|---|
| Ecuaciones no lineales (`enl.html`) | **¿Cuándo el tráfico supera la capacidad?** El día y la hora en que la demanda de un servicio web alcanza la capacidad de sus servidores. | Bisección, regula falsi, secante, Newton-Raphson y punto fijo. |
| Sistemas de ecuaciones lineales (`sel.html`) | **Flujo de peticiones en una red de servidores.** Cuántas peticiones por segundo procesa cada nodo del sistema de inscripción a materias en el pico, y cuál se satura primero. | Eliminación gaussiana con pivoteo parcial, Jacobi, Gauss-Seidel y SOR. |
| Interpolación y aproximación de funciones (`interpolacion.html`) | **Huecos en el monitoreo y tendencia del tráfico.** Las muestras de CPU que se perdieron en un reinicio, y cuándo el tráfico del enlace a internet obliga a ampliarlo. | Polinomios de Lagrange y de Newton (diferencias divididas), y mínimos cuadrados lineal, polinomial, exponencial y potencial. |
| Diferenciación e integración numérica (`dif_int.html`) | **Tasa desde un contador y volumen transferido.** La tasa de una copia de respaldo desde el contador de bytes del servidor (derivada), y el volumen que transfiere cada noche desde su velocidad (integral). | Fórmulas de 2, 3 y 5 puntos para la derivada primera y la fórmula de la derivada segunda (una derivada de orden superior); las fórmulas cerradas del trapecio (n = 1) y de Simpson 1/3 (n = 2), simples o compuestas, para la integral. |
| Ecuaciones diferenciales ordinarias (`edo.html`) | **Temperatura de un servidor y propagación de un gusano.** Cuándo un servidor sin refrigeración llega a su temperatura de apagado, y cuánto tiempo hay, desde que se lo detecta, para frenar un gusano en la red. | Euler, Euler mejorado y Runge-Kutta de cuarto orden (RK4). |

## Estructura

| Carpeta o archivo | Qué tiene |
|---|---|
| `index.html` | El inicio, con el índice de las cinco unidades |
| `enl.html`, `sel.html`, `interpolacion.html`, `dif_int.html`, `edo.html` | Las páginas de las unidades: el problema, las fórmulas, el formulario con el ejemplo, el resultado, la tabla y el gráfico paso a paso |
| `py/motor/` | Motor numérico en Python puro (corre igual en el navegador y en la PC) |
| `py/ui/` | La capa entre las páginas y el motor: lee los datos del formulario como textos, corre el método de cada unidad (`unidad_*.py`) y arma la respuesta (problemas, resultado, tabla y gráfico) |
| `css/`, `js/` | Interfaz (JavaScript solo dibuja; nunca calcula ni pasa números a texto). `js/unidad.js` es el controlador común de las páginas de las unidades, y `js/motor.js` habla con el worker |
| `tests/` | Pruebas con pytest, casos del motor (`casos/`), referencias de las planillas (`referencias/`), la página de prueba del navegador (`navegador/`) y las pruebas de punta a punta (`e2e/`) |
| `ejemplos/` | Escenarios de ejemplo del hilo conductor, como proyectos `.json` del sitio |
| `herramientas/` | Extractor de referencias, armado de `_site/`, de la página de prueba y de los ejemplos (`armar_ejemplos.py`) |
| `.github/workflows/ci.yml` | La integración continua (ver más abajo) |

## Ver el sitio en la PC

Con el entorno virtual `.venv` y `npm ci --ignore-scripts` hecho (el armado copia Pyodide y MathJax de `node_modules/`), desde la raíz del repositorio:

1. Armar `_site/`, el sitio con el paquete del motor:

   ```powershell
   .venv\Scripts\python.exe -I -X utf8 herramientas\armar_sitio.py
   ```

2. Servirlo en la PC (queda corriendo hasta Ctrl+C):

   ```powershell
   .venv\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 --directory _site
   ```

3. Abrir http://127.0.0.1:8765/ en el navegador.

No lo abras con doble clic en `index.html` (como archivo, `file://`): en Chromium, la base de Chrome y Edge, las páginas no cargan sus módulos de JavaScript y el motor, que corre en un worker, no arranca. Servido por http, como en el paso 2, anda en Chromium y en Firefox.

## Pruebas en la PC

Con el entorno virtual `.venv` (dependencias de `requirements-pc.txt`, instaladas con hashes):

```
.venv\Scripts\python.exe -I -X utf8 -m pytest -q tests/ -p no:cacheprovider
```

### Pruebas en el navegador

Con `npm ci --ignore-scripts` hecho y los navegadores de Playwright (Chromium y Firefox) en `.navegadores-playwright/`, en la raíz del repositorio. Para instalar ahí los de la versión fijada de Playwright (se descargan de su servidor):

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.navegadores-playwright"; npx playwright install chromium firefox
```

Las pruebas usan esa carpeta si la variable `PLAYWRIGHT_BROWSERS_PATH` no está fijada; para usar otra (por ejemplo, desde un worktree), fijala antes de correrlas, con la ruta de la carpeta de los navegadores:

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path <carpeta_de_los_navegadores>).Path
```

Se corren sobre el sitio armado (`_site/`, paso 1 de la sección anterior):

```
node tests/e2e/unidades.mjs --carpeta _site --navegadores chromium,firefox
node tests/e2e/carga.mjs --carpeta _site --navegadores chromium,firefox
node tests/e2e/axe.mjs --carpeta _site --paginas index.html,enl.html,sel.html,interpolacion.html,dif_int.html,edo.html,carga.html
```

- `unidades.mjs` abre el inicio y cada unidad: el ejemplo se calcula solo, con resultado, tabla y gráfico; un dato no válido marca su campo; "Volver al ejemplo" y el cambio de método vuelven a calcular; el foco del teclado queda en "Calcular"; sin errores en la consola ni pedidos a otro servidor.
- `axe.mjs` revisa la accesibilidad (WCAG 2.0, 2.1 y 2.2, A y AA) en Chromium y Firefox, en tema claro y oscuro, con cada página quieta; también falla con errores de la página, archivos que faltan o violaciones de la política de seguridad de contenido.

### Prueba de entornos en el navegador

Con `npm ci --ignore-scripts` hecho:

```
python -I -X utf8 herramientas/armar_prueba_navegador.py <carpeta_temporal>
node tests/navegador/correr_entornos.mjs --carpeta <carpeta_temporal> --salida <informes> --prueba casos
python -I -X utf8 tests/navegador/referencia_cpython.py <referencia.json> 5000 10 10000
python -I -X utf8 tests/navegador/comparar_entornos.py <referencia.json> <informes> <resumen.json> <resumen.md>
```

Sin `--entornos` ni `--modos`, corre las 8 combinaciones (MicroPython y Pyodide, Chromium y Firefox, con worker y sin worker). El sitio usa Pyodide en un worker: para probar solo ese, `--entornos py --modos worker`.

La referencia que vale es la de CPython en el contenedor Linux fijado (ver `.github/workflows/ci.yml`): en Windows, `**` y las funciones de `math` pueden dar otros bits. En la PC se corre con Docker Desktop encendido, con la misma imagen que el `ci.yml` y el repositorio montado como solo lectura:

```
docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -v "<repositorio>:/repo:ro" -v "<carpeta_de_salida>:/salida" -w /repo python:3.14-slim@sha256:38252129834048ebaf378a26f982717f92dc6328708291e8638eb3d9c5940e58 sh -c "python -m pip install --require-hashes --only-binary :all: -r requirements.txt && python -I -X utf8 -m pytest -q tests/ -p no:cacheprovider && python -I -X utf8 tests/navegador/referencia_cpython.py /salida/resultados_cpython.json 5000 10 10000"
```

En el contenedor, la prueba de datos personales se omite porque la imagen no trae git; esa revisión vale la de la PC.

## Integración continua

`.github/workflows/ci.yml` corre en cada push a `main`, en cada pull request y a mano:

- **referencia:** pytest y la referencia de CPython, en el contenedor Linux fijado por digest;
- **navegador:** el contrato entre la página y el worker, las pruebas del motor en Chromium y Firefox comparadas con esa referencia, las mediciones del worker, y el armado de `_site/` con axe y pruebas de punta a punta sobre él;
- **publicar:** solo con una etiqueta `v*` o a mano, y solo si los dos anteriores pasaron, publica en GitHub Pages el mismo `_site/` que se revisó.

`unidades.mjs` no corre en la CI: se corre en la PC (sección anterior).

## Privacidad

Las planillas y el material del curso nunca entran al repositorio (`.gitignore`). Lo que se basa en ellos queda en `privado/`, solo en la PC, y las pruebas que lo usan se saltean si la carpeta no está.
