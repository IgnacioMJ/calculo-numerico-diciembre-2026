# test_casos_de_control.py — Casos de control del motor, comparados con
# fuentes independientes (la planilla de bisección, Fraction, la derivada
# analítica).
#
# Qué verifica: que cada valor de control sea el que da el motor. Con
# funciones inexactas (exp, sen, ln, cos), los entornos pueden diferir en
# 1 ulp por función: en esos casos se controla solo lo que no cambia con eso,
# porque la CI corre en Linux y algunos valores esperados salieron de
# Windows. Donde hay una fuente independiente, la prueba también la
# controla: la celda D7 de la planilla de bisección (leída de
# tests/referencias/metodo_de_biseccion.json), Fraction y la derivada
# analítica.

import json
import math
import os
from fractions import Fraction

from motor import derivada_num, expresiones, numeros, polinomios
from motor import resultado as r
from motor.ieee754 import double_de_hex

# Raíz del repositorio: la carpeta padre de tests/.
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def evaluar(texto, x_texto):
    """Analiza la expresión con coma decimal, lee x con la gramática estricta
    y devuelve la Evaluacion y la Expresion."""
    expresion, error = expresiones.analizar(texto, ',', ('x',))
    assert error is None
    x = numeros.leer_numero(x_texto, ',').valor
    return expresiones.evaluar(expresion, {'x': x}), expresion


def textos(valor):
    """El valor con 17 cifras (exportación) y con 15 (lo que muestra Excel)."""
    return numeros.texto_17(valor), numeros.texto_15(valor)


def mismo_texto_15_con_margen(valor, margen, esperado):
    """True si el valor y sus vecinos a ± margen dan el mismo texto de 15
    cifras que el esperado: así ese texto no depende de 1 ulp de diferencia
    entre entornos (el margen es de unos ulp del mayor intermedio)."""
    return {numeros.texto_15(valor - margen), numeros.texto_15(valor),
            numeros.texto_15(valor + margen)} == {esperado}


def celda_de_biseccion(fila, columna):
    """La celda (fila, columna) de la hoja de la planilla de bisección, como
    la dejó el extractor: (double, fórmula o None)."""
    ruta = os.path.join(RAIZ, 'tests', 'referencias', 'metodo_de_biseccion.json')
    with open(ruta, encoding='utf-8') as archivo:
        hoja = json.load(archivo)['hojas'][0]
    for f in hoja['filas']:
        if f['fila'] == fila:
            celda = f['celdas'][columna]
            return double_de_hex(celda['bits']), celda.get('formula')
    raise AssertionError(f'no está la fila {fila}')


def test_caso_1_planilla_de_biseccion():
    """x^3-2 en 1,25 da −0,046875, el valor de la celda D7 de la planilla de
    bisección (D4 = 1,25 y D7 = D4^3-2), leída de su referencia extraída."""
    evaluacion, _ = evaluar('x^3-2', '1,25')
    d4, _ = celda_de_biseccion(4, 'D')
    d7, formula = celda_de_biseccion(7, 'D')
    assert d4 == 1.25 and formula == 'D4^3-2'
    assert evaluacion.valor == d7
    assert numeros.texto_17(evaluacion.valor) == '-0.046875'


def test_caso_2_exponencial():
    """exp(-x)-x en 0,25: el texto de 15 cifras, que no cambia con 3 ulp del
    mayor intermedio (exp(−0,25) ≈ 0,78)."""
    evaluacion, _ = evaluar('exp(-x)-x', '0,25')
    margen = 3 * math.ulp(evaluacion.maximo_intermedios)
    assert mismo_texto_15_con_margen(evaluacion.valor, margen, '0.528800783071405')


def test_caso_3_seno_logaritmo_y_raiz():
    """sen(x)+ln(x)+raiz(x) en 2: el texto de 15 cifras, que no cambia con
    3 ulp del mayor intermedio (la suma, ≈ 3)."""
    evaluacion, _ = evaluar('sen(x)+ln(x)+raiz(x)', '2')
    margen = 3 * math.ulp(evaluacion.maximo_intermedios)
    assert mismo_texto_15_con_margen(evaluacion.valor, margen, '3.01665816975872')


def test_caso_4_precedencia():
    """-x^2 en 3 da −9, interpretado −(x²); 2^3^2 da 512, interpretado 2^(3^2)."""
    evaluacion, expresion = evaluar('-x^2', '3')
    assert evaluacion.valor == -9.0
    assert expresion.interpretada == '-(x^2)'
    evaluacion, expresion = evaluar('2^3^2', '0')
    assert evaluacion.valor == 512.0
    assert expresion.interpretada == '2^(3^2)'


def test_caso_5_forma_anidada():
    """P(x) = 2x⁴ − 3x² + 3x − 4 en 0,7 y en −2, valor y derivada. En −2 el
    resultado es exacto y se controla con Fraction."""
    coeficientes = [2.0, 0.0, -3.0, 3.0, -4.0]
    p, dp = polinomios.horner_con_derivada(coeficientes, numeros.leer_numero('0,7', ',').valor)
    assert textos(p) == ('-2.8898000000000001', '-2.8898')
    assert textos(dp) == ('1.5439999999999998', '1.544')
    p, dp = polinomios.horner_con_derivada(coeficientes, -2.0)
    t = Fraction(-2)
    assert p == 2 * t ** 4 - 3 * t ** 2 + 3 * t - 4 == 10
    assert dp == 8 * t ** 3 - 6 * t + 3 == -49


def test_caso_6_derivada_de_control():
    """Derivada numérica de sen(x) en 1: el h (exacto en todo entorno) y que
    difiera de cos(1), la derivada analítica, en
    menos de 10⁻¹⁰. Eso vale en cualquier entorno: 1 ulp del seno en x ± h,
    dividido por 2h, mueve el resultado a lo sumo unos 1,6·10⁻¹¹. El valor
    calculado en Windows (0,540302305865546) tiene que estar a menos de
    2·10⁻¹¹ del de este entorno. El chequeo acepta cos(x) y avisa con -cos(x)."""
    expresion, _ = expresiones.analizar('sen(x)', ',', ('x',))
    derivada = derivada_num.derivada_centrada(expresion, 1.0)
    assert numeros.texto_17(derivada.h) == '6.9317649567876464e-06'
    assert abs(derivada.valor - math.cos(1.0)) < 1e-10
    valor_de_la_lista = numeros.leer_numero('0.540302305865546', '.').valor
    assert abs(derivada.valor - valor_de_la_lista) < 2e-11
    assert not derivada_num.derivada_no_coincide(math.cos(1.0), derivada.valor)
    assert derivada_num.derivada_no_coincide(-math.cos(1.0), derivada.valor)


def test_caso_7_errores_de_dominio():
    """ln(x) en −1 está fuera del dominio, exp(x) en 710 desborda y x^x en 0
    da 1 con el aviso de 0^0."""
    evaluacion, _ = evaluar('ln(x)', '-1')
    assert evaluacion.valor is None and evaluacion.motivo == r.FUERA_DEL_DOMINIO
    evaluacion, _ = evaluar('exp(x)', '710')
    assert evaluacion.valor is None and evaluacion.motivo == r.DESBORDAMIENTO
    evaluacion, _ = evaluar('x^x', '0')
    assert evaluacion.valor == 1.0
    assert [aviso.codigo for aviso in evaluacion.advertencias] == [r.CERO_A_LA_CERO]


def test_caso_8_cifras_que_excel_no_guarda():
    """0,12345678901234567 se lee como el double más cercano, que con 17
    cifras es 0,12345678901234566 (controlado con Fraction)."""
    lectura = numeros.leer_numero('0,12345678901234567', ',')
    assert lectura.error is None
    assert numeros.texto_17(lectura.valor) == '0.12345678901234566'
    exacto = Fraction(12345678901234567, 10 ** 17)
    vecinos = [math.nextafter(lectura.valor, -1.0), math.nextafter(lectura.valor, 1.0)]
    for vecino in vecinos:
        assert abs(Fraction(lectura.valor) - exacto) < abs(Fraction(vecino) - exacto)
