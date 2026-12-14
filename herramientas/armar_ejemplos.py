# armar_ejemplos.py — Arma los escenarios de ejemplo en ejemplos/, como
# proyectos .json del sitio.
#
# Uso: python -I -X utf8 herramientas/armar_ejemplos.py [carpeta]
#      (por defecto, ejemplos/ del repositorio)
#
# Qué hace:
#   - arma cada escenario del hilo conductor ("Operar y planificar la
#     capacidad de un servicio web") con las mismas
#     operaciones que usa la página: simular_carga para las series simuladas
#     y exportar_proyecto para escribir el archivo. Así cada ejemplo es un
#     proyecto que el sitio podría haber guardado, y abrirlo y volver a
#     guardarlo da el mismo archivo (tests/test_ejemplos.py);
#   - la serie fija (yₖ = 100 + 20·sen(2πk/96) + 0,3k redondeada a 6
#     decimales) se escribe como texto. sen puede diferir en 1 ulp entre
#     entornos, así que un yₖ muy cerca de un empate (…5 en el séptimo
#     decimal) podría redondear distinto en otro entorno: la herramienta
#     controla que cada yₖ quede lejos de un empate (más de MARGEN_EMPATE),
#     con fracciones exactas, y si no, se detiene;
#   - comprueba cada archivo antes de escribirlo: se abre sin errores, con
#     los controles esperados, y volver a guardarlo da el mismo texto.
# Escribe cada archivo en UTF-8, sin BOM y sin salto de línea al final:
# exactamente el texto de exportar_proyecto.
# Los ejemplos basados en los parciales quedan fuera del repositorio.

import asyncio
import math
import os
import sys
from fractions import Fraction

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'py'))

from motor import resultado as r  # noqa: E402
from ui import despachador, operaciones  # noqa: E402,F401 (operaciones registra las operaciones)

# Separador decimal con el que se guardan los ejemplos. Abiertos en una
# página con punto, se muestran con punto.
SEPARADOR = ','

# Distancia mínima de cada yₖ de la serie fija a un empate del redondeo a 6
# decimales. sen difiere a lo sumo en 1 ulp entre entornos (prueba de entornos), menos
# de 1,2·10⁻¹⁶ (|sen| ≤ 1). Después, cada operación puede redondear al double
# vecino: a lo sumo 1 ulp de 20·sen (3,6·10⁻¹⁵, |20·sen| ≤ 20), de
# 100 + 20·sen (1,4·10⁻¹⁴, menor que 128) y de la suma final (2,8·10⁻¹⁴,
# menor que 256). En total, menos de 5·10⁻¹⁴: 10⁻¹² deja un margen de 20
# veces.
MARGEN_EMPATE = Fraction(1, 10 ** 12)


def operar(nombre, pedido):
    """Corre una operación del worker (calcular y presentar), sin ceder."""
    operacion = despachador.OPERACIONES[nombre]
    objeto = asyncio.run(operacion.calcular(pedido, despachador.cesion_sin_ceder('ejemplos')))
    return operacion.presentar(objeto, pedido)


# ---------------------------------------------------------------------------
# La serie fija
# ---------------------------------------------------------------------------

def serie_fija():
    """[(t, y, distancia)] de la serie fija: t = 15k (en minutos) e
    yₖ = 100 + 20·sen(2πk/96) + 0,3k, con k = 0 … 96, como textos con el
    separador de los ejemplos (y con 6 decimales), y la distancia del yₖ
    calculado al empate más cercano del redondeo (una fracción exacta)."""
    salida = []
    for k in range(97):
        # El double, en el orden de la fórmula: (100 + 20·sen(2πk/96)) + 0,3k.
        angulo = 2 * math.pi * k / 96
        y = 100 + 20 * math.sin(angulo) + 0.3 * k
        # Su valor exacto (Fraction de un float es exacta), en millonésimas.
        millonesimas = Fraction(y) * 10 ** 6
        entera = math.floor(millonesimas)
        resto = millonesimas - entera
        # Distancia al empate (la mitad de una millonésima), en unidades de y.
        distancia = abs(resto - Fraction(1, 2)) / 10 ** 6
        # Redondeo al más cercano (lejos del empate, no hace falta elegir
        # cómo se rompe).
        n = entera + 1 if resto > Fraction(1, 2) else entera
        texto_y = str(n // 10 ** 6) + SEPARADOR + str(n % 10 ** 6).rjust(6, '0')
        salida.append((str(15 * k), texto_y, distancia))
    return salida


def columnas_serie_fija():
    """Las dos columnas del ejemplo de la serie fija (t en min, y en req/s),
    con su procedencia. Antes controla que ningún yₖ quede a MARGEN_EMPATE o
    menos de un empate del redondeo: si alguno queda, se detiene."""
    filas = serie_fija()
    for k, (_, _, distancia) in enumerate(filas):
        if distancia <= MARGEN_EMPATE:
            raise SystemExit('la serie fija queda cerca de un empate en k = ' + str(k))
    procedencia = {'ejemplo': 'serie fija de 4.4',
                   'formula': 'y = 100 + 20·sen(2πk/96) + 0,3k, redondeada a 6 decimales, con t = 15k'}
    return [
        {'nombre': 't', 'unidad': 'min', 'contador': False, 'celdas': [f[0] for f in filas],
         'origenes': ['importado'] * len(filas), 'procedencias': {'importado': procedencia}},
        {'nombre': 'y', 'unidad': 'req/s', 'contador': False, 'celdas': [f[1] for f in filas],
         'origenes': ['importado'] * len(filas), 'procedencias': {'importado': procedencia}},
    ]


# ---------------------------------------------------------------------------
# Las series simuladas
# ---------------------------------------------------------------------------

def columnas_simuladas(parametros, nombres):
    """Las columnas de la página después de simular, con los nombres y
    unidades de la lista ([(nombre, unidad o None para dejar la del
    simulador)]): la página deja cambiarlos, y la procedencia no cambia."""
    simulada = operar('simular_carga', {'separador': SEPARADOR, 'parametros': parametros})
    if simulada['columnas'] == []:
        raise SystemExit('la simulación no dio columnas: ' + repr(simulada['problemas']))
    columnas = []
    for c, (nombre, unidad) in zip(simulada['columnas'], nombres):
        columnas.append({'nombre': nombre, 'unidad': c['unidad'] if unidad is None else unidad,
                         'contador': c['contador'],
                         'celdas': c['valores'], 'origenes': c['origenes'], 'procedencias': c['procedencias']})
    return columnas


# Cada ejemplo: archivo, tipo de tabla, descripción, cómo se arman sus
# columnas y los controles que tiene que dar al abrirlo.
EJEMPLOS = [
    {
        'archivo': 'trafico-web.json',
        'tipo': 'serie temporal',
        'descripcion': ('Tráfico de un servicio web durante tres días, simulado: peticiones por segundo cada 5 '
                        'minutos (t en minutos desde el inicio), con una tendencia lineal, el ciclo diario (el '
                        'máximo a las 12:00), ruido gaussiano con semilla y un pico de 150 req/s durante una hora '
                        'el segundo día a las 18:00 (una promoción). Sirve para el tema Ecuaciones no lineales '
                        '(¿cuándo el tráfico supera la capacidad?) y para la tendencia del tema Interpolación y '
                        'aproximación de funciones.'),
        'columnas': lambda: columnas_simuladas({
            'puntos': '864', 't0': '0', 'paso': '5', 'unidad_t': 'min', 'unidad': 'req/s', 'base': '120',
            'tendencia': 'lineal', 'pendiente': '0,005', 'estacionalidad': True, 'amplitud': '60',
            'fase': '360', 'ruido': True, 'desvio': '8', 'semilla': '2026', 'contador': False,
            'picos': [{'inicio': '2520', 'duracion': '60', 'altura': '150'}], 'huecos': [], 'reinicios': [],
        }, [('t', None), ('peticiones', None)]),
        'controles': [],
    },
    {
        'archivo': 'cpu-con-hueco.json',
        'tipo': 'serie temporal',
        'descripcion': ('Uso de CPU de un servidor entre las 13:00 y las 15:00, una muestra cada 5 minutos (t en '
                        'minutos desde las 00:00), simulado. Se perdieron las mediciones entre las 14:00 y las '
                        '14:20: las celdas de las 14:05, 14:10 y 14:15 están vacías. Es el caso del tema '
                        'Interpolación y aproximación de funciones: estimarlas por interpolación.'),
        'columnas': lambda: columnas_simuladas({
            'puntos': '25', 't0': '780', 'paso': '5', 'unidad_t': 'min', 'unidad': '%', 'base': '35',
            'tendencia': 'ninguna', 'estacionalidad': True, 'amplitud': '10', 'fase': '540',
            'ruido': True, 'desvio': '1,5', 'semilla': '14', 'contador': False,
            'picos': [], 'huecos': [{'desde': '845', 'hasta': '855'}], 'reinicios': [],
        }, [('t', None), ('cpu', None)]),
        'controles': [r.CELDAS_VACIAS],
    },
    {
        'archivo': 'contador-con-reinicio.json',
        'tipo': 'serie temporal',
        'descripcion': ('Contador acumulado de peticiones de un servidor, una muestra cada 10 segundos durante una '
                        'hora, simulado con una tasa de unas 50 req/s y ruido (la columna "tasa" es la tasa con '
                        'la que se armó). El servidor se reinició en t = 2000 s: el contador vuelve a 0, y el '
                        'sitio lo informa como un posible reinicio. Es el caso del tema Diferenciación e '
                        'integración numérica: la tasa es la derivada del contador.'),
        'columnas': lambda: columnas_simuladas({
            'puntos': '361', 't0': '0', 'paso': '10', 'unidad_t': 's', 'unidad': 'req/s', 'base': '50',
            'tendencia': 'ninguna', 'estacionalidad': False, 'ruido': True, 'desvio': '3', 'semilla': '7',
            'contador': True, 'picos': [], 'huecos': [], 'reinicios': ['2000'],
        }, [('t', None), ('tasa', None), ('contador', 'peticiones')]),
        'controles': [r.REINICIO_CONTADOR],
    },
    {
        'archivo': 'serie-fija.json',
        'tipo': 'serie temporal',
        'descripcion': ('La serie fija del tema Interpolación y aproximación de funciones: '
                        'y = 100 + 20·sen(2πk/96) + 0,3k redondeada a 6 '
                        'decimales, con k = 0 … 96, una muestra cada 15 minutos durante un día (t = 15k, en '
                        'minutos). Es la que usan las pruebas del ajuste por mínimos cuadrados.'),
        'columnas': columnas_serie_fija,
        'controles': [],
    },
]


def armar(ejemplo):
    """El texto del proyecto de un ejemplo, comprobado."""
    columnas = ejemplo['columnas']()
    guardado = operar('exportar_proyecto', {'separador': SEPARADOR, 'tipo': ejemplo['tipo'],
                                            'descripcion': ejemplo['descripcion'], 'columnas': columnas})
    if guardado['problemas'] != []:
        raise SystemExit(ejemplo['archivo'] + ': no se pudo guardar: ' + repr(guardado['problemas']))
    texto = guardado['texto']
    # Abrirlo: sin errores y con los controles esperados.
    abierto = operar('abrir_proyecto', {'separador': SEPARADOR, 'texto': texto})
    codigos = [p['codigo'] for p in abierto['problemas']]
    if abierto['columnas'] == [] or codigos != ejemplo['controles']:
        raise SystemExit(ejemplo['archivo'] + ': al abrirlo dio ' + repr(codigos))
    # Volver a guardarlo da el mismo texto.
    de_nuevo = operar('exportar_proyecto', {
        'separador': SEPARADOR, 'tipo': abierto['tipo'], 'descripcion': abierto['descripcion'],
        'columnas': [{'nombre': c['nombre'], 'unidad': c['unidad'], 'contador': c['contador'],
                      'celdas': c['valores'], 'origenes': c['origenes'], 'procedencias': c['procedencias']}
                     for c in abierto['columnas']]})
    if de_nuevo['texto'] != texto:
        raise SystemExit(ejemplo['archivo'] + ': volver a guardarlo no da el mismo texto')
    return texto


def principal():
    """Arma cada ejemplo y lo escribe en la carpeta del argumento (por
    defecto, ejemplos/ del repositorio); muestra el tamaño de cada archivo y
    la menor distancia de la serie fija a un empate."""
    carpeta = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, 'ejemplos')
    os.makedirs(carpeta, exist_ok=True)
    for ejemplo in EJEMPLOS:
        texto = armar(ejemplo)
        with open(os.path.join(carpeta, ejemplo['archivo']), 'w', encoding='utf-8', newline='') as archivo:
            archivo.write(texto)
        print(ejemplo['archivo'] + ': ' + str(len(texto)) + ' caracteres')
    menor = min(d for _, _, d in serie_fija())
    print('serie fija: menor distancia a un empate ' + format(float(menor), '.3g'))


if __name__ == '__main__':
    principal()
