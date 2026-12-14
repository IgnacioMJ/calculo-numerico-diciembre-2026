# test_enl.py — Pruebas de motor/enl.py: regula falsi, punto fijo,
# Newton-Raphson y secante (Unidad 2).
#
# Qué verifica:
#   - cada método contra las planillas de referencia, fila por fila (los x,
#     las f, el error y la Observación SIGO/FIN), con el corte en la misma
#     iteración:
#       · 10_09 (tests/referencias/10_09.json): hojas "Regula Falsi",
#         "EJERCICIO N°5" (los dos bloques de regula falsi), "EJERCICIO N°6B"
#         (regula falsi, secante y Newton) y "Práctica 28-04" (Newton y los
#         dos puntos fijos, el que converge y el que oscila);
#       · la planilla privada A (privado/referencias/privada_a.json, que git
#         ignora): hoja 1 (Newton) y hoja 3 (punto fijo con sus tres x₀), y
#         la planilla privada C (privada_c.json): hojas 1 (regula falsi), 2
#         (Newton) y 3 (Newton con una raíz doble). Las funciones se leen de
#         las fórmulas de la planilla en el momento de la prueba
#         (EXCEL_A_EXPRESION), así su contenido no queda escrito en el
#         repositorio; sin esa carpeta (la CI), estas pruebas se omiten;
#   - cada método contra una solución analítica o una implementación
#     independiente: √3, ∛25 y 12^(1/5) (math y NumPy, si está instalado),
#     el número de Dottie (cos x = x) y el cruce del problema A,
#     calculados con decimal a 60 cifras, con un seno y un coseno propios
#     (series de Taylor);
#   - los ejemplos de punto fijo de la diapositiva: √(2x + 3) converge a 3,
#     3/(x − 2) converge a −1 y (x² − 3)/2 diverge (termina desbordando);
#   - el problema A con los valores esperados (motivo, iteración del corte
#     y raíz);
#   - los casos que tienen que fallar, con el motivo correcto: parámetros
#     fuera de rango (no se calcula nada), sin cambio de signo, raíz exacta en
#     el punto de partida (y los dos extremos raíz), fuera del dominio (en un
#     extremo, en x₀, en un x calculado y en la derivada), divisor cero (al
#     empezar y a mitad de camino), desbordamiento de los intermedios y de g,
#     y máximo de iteraciones (punto fijo que oscila y Newton que diverge).
#     Como en las planillas, FIN es solo la fila donde se cumple el criterio
#     o se llega a la raíz exacta: en el máximo y en los cortes por un
#     problema, la última fila queda SIGO;
#   - el criterio "<" frente a "≤" con un error exactamente igual al EMA, y
#     los pasos (hechos, total) del generador;
#   - la operación 'enl' por el despachador (ui/unidad_enl.py): el ejemplo
#     de la página con cada método cumple el contrato y da el resultado
#     esperado; un dato no válido da el problema en su campo;
#     un método que se detiene muestra el destacado de error; en el máximo,
#     el destacado avisa y el último paso lo dice (sin FIN);
#   - la decisión, con casos que la ponen a prueba y no solo con el
#     ejemplo: sale solo si el
#     método convergió, f es la del problema (D − C, con esta capacidad u
#     otra), x* cae en la semana a menos de un minuto de la raíz, f pasa de
#     negativa a positiva en x* ± δ y es el primer cruce desde el lunes a
#     las 0:00 (también con C cerca de un pico, donde f es positiva menos de
#     una hora).
# Tolerancias: los x y las f se comparan con las planillas dentro de 8·u
# (u = 2⁻⁵³) relativo a la escala de la hoja, porque la hoja 6B asocia la
# fórmula de otra forma (f(b)·((b − a)/(f(b) − f(a)))), POWER de Excel puede
# diferir en el último bit de ** y el punto fijo que oscila acumula
# diferencias en 40 iteraciones (medido en Windows: pocos ulp). Los rótulos y
# la iteración del corte se comparan exactos.

import asyncio
import decimal
import json
import math
import os
import re
import struct
from fractions import Fraction

import pytest

from motor import enl, expresiones
from motor import iterativo as it
from motor import resultado as r
from ui import contrato, despachador, operaciones, unidad_enl, vista  # noqa: F401 (registra las operaciones)

# Raíz del repositorio (la carpeta padre de tests/).
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# u = 2⁻⁵³, la unidad de redondeo de la doble precisión.
U = Fraction(1, 2 ** 53)


# ---------------------------------------------------------------------------
# Ayudantes
# ---------------------------------------------------------------------------

def analizar(texto):
    """Analiza una expresión con punto decimal y la variable x."""
    expresion, error = expresiones.analizar(texto, '.', ('x',))
    assert error is None, (texto, error.datos)
    return expresion


def correr(generador):
    """Recorre el generador de un método como el despachador: devuelve el
    Resultado (el valor del return) y la lista de pasos (hechos, total)."""
    pasos = []
    while True:
        try:
            pasos.append(next(generador))
        except StopIteration as fin:
            return fin.value, pasos


def buscar_privado(nombre):
    """Ruta de privado/referencias/<nombre> en esta carpeta o en alguna de
    arriba (un worktree de git puede estar dentro del repositorio principal,
    y privado/ está solo en el principal), o None."""
    carpeta = RAIZ
    while True:
        ruta = os.path.join(carpeta, 'privado', 'referencias', nombre)
        if os.path.isfile(ruta):
            return ruta
        arriba = os.path.dirname(carpeta)
        if arriba == carpeta:
            return None
        carpeta = arriba


class Hoja:
    """Una hoja de un JSON de referencias (herramientas/extraer_referencias.py):
    celda → número (bits en hexadecimal), rótulo SIGO/FIN o fórmula."""

    def __init__(self, ruta, nombre):
        with open(ruta, encoding='utf-8') as archivo:
            datos = json.load(archivo)
        hojas = [h for h in datos['hojas'] if h['nombre'].strip() == nombre]
        assert len(hojas) == 1, nombre
        self.celdas = {}
        for fila in hojas[0]['filas']:
            for celda in fila['celdas'].values():
                self.celdas[celda['ref']] = celda

    def valor(self, ref):
        """El double de la celda (desde su patrón de 64 bits)."""
        celda = self.celdas[ref]
        assert celda['tipo'] == 'numero', ref
        return struct.unpack('>d', bytes.fromhex(celda['bits']))[0]

    def formula(self, ref):
        """La fórmula de la celda, tal como la guarda el extractor."""
        return self.celdas[ref]['formula']


def cerca(sitio, planilla, escala):
    """|sitio − planilla| ≤ 8·u·máx(|planilla|, escala), con fracciones
    exactas. La escala cubre las f cerca de la raíz, que son restas de
    términos del tamaño de la escala."""
    tope = 8 * U * max(abs(Fraction(planilla)), Fraction(escala))
    return abs(Fraction(sitio) - Fraction(planilla)) <= tope


def comparar_tabla(resultado, hoja, filas, columnas, escala):
    """Compara la tabla del método con la hoja: la fila k del método (desde
    0) con la fila filas[k] de la hoja, en las columnas dadas como pares
    (índice en la fila del método, letra de la columna de la hoja). Una celda
    que la hoja no tiene tiene que estar vacía (None) en el sitio: es el
    error de la iteración 1; su rótulo tampoco está en la hoja (no hay error
    que comparar), y el sitio dice SIGO. Un rótulo excluido de la hoja no
    se compara. Devuelve cuántas celdas numéricas dieron los
    mismos bits."""
    iguales = 0
    assert len(resultado.filas) >= len(filas)
    for k, fila_hoja in enumerate(filas):
        fila = resultado.filas[k]
        for indice, letra in columnas:
            ref = letra + str(fila_hoja)
            celda = hoja.celdas.get(ref)
            if celda is None and indice == len(fila) - 1:
                assert fila[indice] == it.SIGO, ref
            elif celda is None:
                assert fila[indice] is None, ref
            elif celda['tipo'] == 'rotulo':
                if 'excluida' not in celda:
                    assert fila[indice] == celda['rotulo'], ref
            else:
                esperado = hoja.valor(ref)
                assert cerca(fila[indice], esperado, escala), (ref, fila[indice], esperado)
                iguales += fila[indice] == esperado
    return iguales


def _celda(ref):
    """Expresión regular de una celda (A1, $A$1, $A1 o A$1), sin tomar otra
    que empiece igual (A10) ni el final de otra (BA1)."""
    return r'(?<![A-Z$])\$?' + ref[0] + r'\$?' + ref[1:] + r'(?![0-9])'


def excel_a_expresion(formula, celda, parametros=None):
    """Traduce una fórmula de Excel de una sola celda variable a la sintaxis
    del intérprete: la celda pasa a ser x, cada celda de parametros (ref →
    float) pasa a su valor entre paréntesis (con repr, ida y vuelta exacta),
    PI() a pi y SIN, COS, EXP, LN y SQRT a sus nombres en minúscula. Alcanza
    para las fórmulas de las planillas privadas A y C (no tienen un signo menos
    delante de una potencia, que Excel agrupa distinto); la comparación de
    la columna f(x₀) con la planilla controla que la traducción sea la misma
    función."""
    texto = formula
    for ref, valor in (parametros or {}).items():
        texto = re.sub(_celda(ref), '(' + repr(valor) + ')', texto)
    texto = re.sub(_celda(celda), 'x', texto)
    for excel, sitio in [('PI()', 'pi'), ('SIN(', 'sin('), ('COS(', 'cos('), ('EXP(', 'exp('),
                         ('LN(', 'ln('), ('SQRT(', 'sqrt(')]:
        texto = texto.replace(excel, sitio)
    return texto.strip(' ')


# Seno, coseno y π con decimal (implementación independiente del motor y de
# math: series de Taylor con el argumento reducido a [−π, π]).
PI_DECIMAL = decimal.Decimal('3.14159265358979323846264338327950288419716939937510582097494459')


def _reducir(z):
    """z − 2π·k, con k el entero más cercano a z/(2π)."""
    dos_pi = 2 * PI_DECIMAL
    return z - dos_pi * (z / dos_pi).to_integral_value()


def sen_decimal(z):
    """sen z con la serie Σ (−1)ᵏ z²ᵏ⁺¹/(2k + 1)! en el contexto actual."""
    z = _reducir(z)
    termino = z
    total = z
    k = 1
    while abs(termino) > decimal.Decimal(10) ** -70:
        termino = -termino * z * z / ((2 * k) * (2 * k + 1))
        total += termino
        k += 1
    return total


def cos_decimal(z):
    """cos z con la serie Σ (−1)ᵏ z²ᵏ/(2k)! en el contexto actual."""
    z = _reducir(z)
    termino = decimal.Decimal(1)
    total = termino
    k = 1
    while abs(termino) > decimal.Decimal(10) ** -70:
        termino = -termino * z * z / ((2 * k - 1) * (2 * k))
        total += termino
        k += 1
    return total


def newton_decimal(f, df, x0):
    """Raíz por Newton con decimal a 60 cifras, hasta que el paso sea menor
    que 10⁻⁵⁰ (referencia independiente: otra aritmética y otro seno)."""
    with decimal.localcontext() as contexto:
        contexto.prec = 60
        x = decimal.Decimal(x0)
        for _ in range(200):
            nuevo = x - f(x) / df(x)
            if abs(nuevo - x) < decimal.Decimal(10) ** -50:
                return nuevo
            x = nuevo
    raise AssertionError('Newton en decimal no convergió')


# ---------------------------------------------------------------------------
# Problema A (valores ilustrativos)
# ---------------------------------------------------------------------------
# D(x) = 800 + 5x + 250·sen(2π/24·(x − 9)) peticiones por segundo, con x en
# horas desde el lunes a las 0:00, y capacidad C = 1200 peticiones por
# segundo. Se busca el primer cruce D(x) = C: el martes cerca de las 13:00.
F_A = '800 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200'
DF_A = '5 + 250*(2*pi/24)*cos(2*pi/24*(x - 9))'
G_A = 'x - (800 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200)/40'
EMA_A = 1e-5


def raiz_problema_a():
    """El cruce del problema A con decimal (Newton desde 36 h, 60 cifras)."""
    w = PI_DECIMAL / 12

    def f(t):
        return 800 + 5 * t + 250 * sen_decimal(w * (t - 9)) - 1200

    def df(t):
        return 5 + 250 * w * cos_decimal(w * (t - 9))

    return newton_decimal(f, df, 36)


def distancia(x, raiz):
    """|x − raíz| como float (raiz es un Decimal)."""
    return float(abs(decimal.Decimal(x) - raiz))


def test_problema_a_regula_falsi():
    """Regula falsi en [33, 39] (martes de 9:00 a 15:00): convergió en la
    iteración 14 en x = 36,960380388185555, a menos del EMA del cruce de
    referencia. El extremo a queda fijo en
    33 en todas las iteraciones, por eso tarda más que la secante."""
    resultado, _ = correr(enl.regula_falsi(analizar(F_A), 33.0, 39.0, EMA_A, 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 14
    assert [fila[1] for fila in resultado.filas] == [33.0] * 14
    assert distancia(resultado.verificaciones['raiz'], raiz_problema_a()) < EMA_A
    assert abs(resultado.verificaciones['raiz'] - 36.960380388185555) <= 1e-12


def test_problema_a_secante():
    """Secante desde 33 y 39: convergió en la iteración 8, a menos de 10⁻¹²
    h del cruce de referencia."""
    resultado, _ = correr(enl.secante(analizar(F_A), 33.0, 39.0, EMA_A, 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 8
    assert distancia(resultado.verificaciones['raiz'], raiz_problema_a()) < 1e-12


def test_problema_a_newton():
    """Newton desde 36 h (martes 12:00): convergió en la iteración 4, a
    menos de 10⁻¹² h del cruce. Desde 39 h, cerca del pico de la tarde, f'
    vale casi 5 y el primer paso salta a 30 h (6:00); vuelve y converge en
    la iteración 7."""
    raiz = raiz_problema_a()
    resultado, _ = correr(enl.newton_raphson(analizar(F_A), analizar(DF_A), 36.0, EMA_A, 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 4
    assert distancia(resultado.verificaciones['raiz'], raiz) < 1e-12
    resultado, _ = correr(enl.newton_raphson(analizar(F_A), analizar(DF_A), 39.0, EMA_A, 40, '<'))
    assert abs(resultado.filas[0][4] - 30.0) < 1e-9
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 7
    assert distancia(resultado.verificaciones['raiz'], raiz) < 1e-12


def test_problema_a_punto_fijo():
    """Punto fijo con g(x) = x − f(x)/40 desde 33 h: convergió en la
    iteración 8, a menos del EMA del cruce. Con esa g, g'(x) = 1 − f'(x)/40
    está entre −0,77 y 0,88 en [33, 39] (|g'| < 1)."""
    resultado, _ = correr(enl.punto_fijo(analizar(G_A), 33.0, EMA_A, 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 8
    assert distancia(resultado.verificaciones['raiz'], raiz_problema_a()) < EMA_A


def test_problema_a_cruce_de_referencia():
    """El cruce de referencia es el martes a las 12:57:37 (36,9603… h): lo
    que dice el enunciado del problema."""
    raiz = raiz_problema_a()
    assert abs(raiz - decimal.Decimal('36.96037827659')) < decimal.Decimal('1e-11')
    minutos = (raiz - 36) * 60
    assert 57 < minutos < 58


# ---------------------------------------------------------------------------
# Planillas: 10_09
# ---------------------------------------------------------------------------

REF_10_09 = os.path.join(RAIZ, 'tests', 'referencias', '10_09.json')


def test_regula_falsi_hoja_regula_falsi():
    """10_09, hoja "Regula Falsi": √x − cos x en [0, 1] con EMA = 10⁻⁴ (J5).
    Filas 8 a 13 (B iteración, C a, D b, E x, F f(a), G f(b), H f(x), I
    f(a)·f(x), J error, K observación): mismo x, mismas f y FIN en la fila
    13 (iteración 6)."""
    hoja = Hoja(REF_10_09, 'Regula Falsi')
    resultado, _ = correr(enl.regula_falsi(analizar('sqrt(x) - cos(x)'), 0.0, 1.0, hoja.valor('J5'), 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 6
    columnas = [(0, 'B'), (1, 'C'), (2, 'D'), (3, 'E'), (4, 'F'), (5, 'G'), (6, 'H'), (7, 'I'), (8, 'J'), (9, 'K')]
    comparar_tabla(resultado, hoja, range(8, 14), columnas, 1.0)
    assert resultado.verificaciones['raiz'] == pytest.approx(hoja.valor('E13'), rel=1e-15)


@pytest.mark.parametrize('expresion, a, b, filas, iteracion, escala', [
    ('x^2 - 3', 1.0, 2.0, range(7, 12), 5, 3.0),       # filas 7 a 11 (N a W)
    ('x^3 - 25', 2.0, 3.0, range(23, 27), 4, 25.0),    # filas 23 a 26
])
def test_regula_falsi_ejercicio_5(expresion, a, b, filas, iteracion, escala):
    """10_09, hoja "EJERCICIO N°5", bloques de regula falsi (columnas N a W)
    con EMA = 10⁻⁴ (K3): x² − 3 en [1, 2] corta en la iteración 5 y x³ − 25
    en [2, 3] en la 4, como la planilla (FIN en W11 y W26)."""
    hoja = Hoja(REF_10_09, 'EJERCICIO N°5')
    resultado, _ = correr(enl.regula_falsi(analizar(expresion), a, b, hoja.valor('K3'), 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == iteracion
    columnas = [(0, 'N'), (1, 'O'), (2, 'P'), (3, 'Q'), (4, 'R'), (5, 'S'), (6, 'T'), (7, 'U'), (8, 'V'), (9, 'W')]
    comparar_tabla(resultado, hoja, filas, columnas, escala)


def test_ejercicio_6b():
    """10_09, hoja "EJERCICIO N°6B": (x − 2)² − ln x con EMA = 10⁻⁵ (L9).
      - regula falsi en [1, 2], filas 15 a 23 (la hoja ordena a, b, f(a),
        f(b), x, f(x)): FIN en la iteración 9, como K23;
      - secante desde 1 y 2, filas 30 a 36: con el EMA de L9 corta en la
        iteración 7 (los rótulos de la hoja comparan contra una celda vacía y
        quedan excluidos);
      - Newton desde 1 con f'(x) = (2x² − 4x − 1)/x, filas 43 a 46: corta en
        la iteración 4 (rótulos excluidos por lo mismo).
    La hoja asocia las fórmulas como b − f(b)·((b − a)/(f(b) − f(a))): por
    eso los x de la regula falsi y de la secante pueden diferir en 1 ulp."""
    hoja = Hoja(REF_10_09, 'EJERCICIO N°6B')
    ema = hoja.valor('L9')
    f = analizar('(x - 2)^2 - ln(x)')
    resultado, _ = correr(enl.regula_falsi(f, 1.0, 2.0, ema, 40, '<'))
    assert resultado.motivo_corte.datos['iteracion'] == 9
    comparar_tabla(resultado, hoja, range(15, 24),
                   [(0, 'B'), (1, 'C'), (2, 'D'), (4, 'E'), (5, 'F'), (3, 'G'), (6, 'H'), (7, 'I'), (8, 'J'),
                    (9, 'K')], 1.0)
    resultado, _ = correr(enl.secante(f, 1.0, 2.0, ema, 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 7
    comparar_tabla(resultado, hoja, range(30, 37),
                   [(0, 'B'), (1, 'C'), (2, 'D'), (3, 'E'), (4, 'F'), (5, 'G'), (6, 'H'), (7, 'I')], 1.0)
    resultado, _ = correr(enl.newton_raphson(f, analizar('(2*x^2 - 4*x - 1)/x'), 1.0, ema, 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 4
    comparar_tabla(resultado, hoja, range(43, 47),
                   [(0, 'B'), (1, 'C'), (2, 'D'), (3, 'E'), (4, 'F'), (5, 'G'), (6, 'H')], 1.0)


def test_practica_28_04_newton():
    """10_09, hoja "Práctica 28-04", Newton desde x₀ = 1,1 con EMA = 10⁻⁵
    (G14) y corte con ≤. La hoja pone x₀ en la fila 16, así que su fila nª
    es la iteración nª − 1 del sitio: x₀, f(x₀) y f'(x₀) de la iteración k
    están en la fila 15 + k, el x nuevo en C(16 + k), el error en F(16 + k)
    (desde k = 2) y el rótulo en G(16 + k). Corta en la iteración 7 (G23)
    con x₇ = 1,8293836019338492 (C23)."""
    hoja = Hoja(REF_10_09, 'Práctica 28-04')
    resultado, _ = correr(enl.newton_raphson(analizar('exp(x) + 2^(-x) + 2*cos(x) - 6'),
                                             analizar('exp(x) - 2*sin(x) - 2^(-x)*ln(2)'),
                                             1.1, hoja.valor('G14'), 40, '≤'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == 7
    for k in range(1, 8):
        fila = resultado.filas[k - 1]
        for indice, letra, fila_hoja in [(1, 'C', 15 + k), (2, 'D', 15 + k), (3, 'E', 15 + k), (4, 'C', 16 + k)]:
            assert cerca(fila[indice], hoja.valor(letra + str(fila_hoja)), 6.0), (k, letra)
        if k >= 2:
            assert cerca(fila[5], hoja.valor('F' + str(16 + k)), 1.0)
        assert fila[6] == hoja.celdas['G' + str(16 + k)]['rotulo']
    assert cerca(resultado.verificaciones['raiz'], hoja.valor('C23'), 1.0)


def test_practica_28_04_punto_fijo_que_converge():
    """10_09, hoja "Práctica 28-04", G₁(x) = (3 + x − 2x²)^(1/4) desde 1: los
    9 x de la hoja (C42 a C50, la fila 41 es x₀) coinciden con los de las
    iteraciones 1 a 9."""
    hoja = Hoja(REF_10_09, 'Práctica 28-04')
    resultado, _ = correr(enl.punto_fijo(analizar('(3 + x - 2*x^2)^(1/4)'), 1.0, hoja.valor('G14'), 40, '≤'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    for k in range(1, 10):
        assert cerca(resultado.filas[k - 1][2], hoja.valor('C' + str(41 + k)), 1.0), k


def test_practica_28_04_punto_fijo_que_oscila():
    """10_09, hoja "Práctica 28-04", G₂(x) = √((x + 3 − x⁴)/2) desde 1 no
    converge: oscila hacia un ciclo de período 2. Con el máximo
    de 40 termina por "máximo de iteraciones alcanzado sin converger", con
    x₄₀ = 0,93417… y diferencia 0,32500; los 32 x de la hoja (C54
    a C85) coinciden con los de las iteraciones 1 a 32."""
    hoja = Hoja(REF_10_09, 'Práctica 28-04')
    resultado, _ = correr(enl.punto_fijo(analizar('sqrt((x + 3 - x^4)/2)'), 1.0, hoja.valor('G14'), 40, '≤'))
    assert resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    assert resultado.motivo_corte.datos['iteracion'] == 40
    # Sin converger, ninguna fila dice FIN (en la hoja, FIN es solo el criterio cumplido).
    assert len(resultado.filas) == 40 and [fila[-1] for fila in resultado.filas] == [it.SIGO] * 40
    assert abs(resultado.filas[-1][2] - 0.93417) < 1e-5
    assert abs(resultado.filas[-1][3] - 0.32500) < 1e-5
    for k in range(1, 33):
        assert cerca(resultado.filas[k - 1][2], hoja.valor('C' + str(53 + k)), 1.0), k


# ---------------------------------------------------------------------------
# Planillas: planilla privada A (privado/, solo en la PC)
# ---------------------------------------------------------------------------

REF_PRIVADA_A = buscar_privado('privada_a.json')
sin_privada_a = pytest.mark.skipif(REF_PRIVADA_A is None, reason='sin privado/referencias/privada_a.json (CI)')


def filas_hasta_el_fin(hoja, columna, desde):
    """Las filas de un bloque de la hoja, desde 'desde' hasta la primera que
    dice FIN en la columna de la observación (inclusive). Así la cantidad
    de iteraciones de una planilla privada se lee de ella y no se escribe
    en la prueba."""
    fila = desde
    while True:
        celda = hoja.celdas.get(columna + str(fila))
        if celda is not None and celda['tipo'] == 'rotulo' and celda['rotulo'] == it.FIN:
            return range(desde, fila + 1)
        assert fila - desde < 100000, 'la hoja no tiene FIN en la columna ' + columna
        fila += 1


@sin_privada_a
def test_privada_a_hoja_1_newton():
    """Planilla privada A, hoja 1, bloque de Newton (desde la fila 3: A
    iteración, B x₀, C f(x₀), D f'(x₀), E x, F error, G observación), con f
    y f' leídas de C3 y D3, x₀ de B3 y el EMA de I2: FIN en la misma
    iteración que la hoja, y la raíz es la x de esa fila."""
    hoja = Hoja(REF_PRIVADA_A, 'hoja 1')
    filas = filas_hasta_el_fin(hoja, 'G', 3)
    f = analizar(excel_a_expresion(hoja.formula('C3'), 'B3'))
    df = analizar(excel_a_expresion(hoja.formula('D3'), 'B3'))
    resultado, _ = correr(enl.newton_raphson(f, df, hoja.valor('B3'), hoja.valor('I2'), 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == len(filas)
    comparar_tabla(resultado, hoja, filas,
                   [(0, 'A'), (1, 'B'), (2, 'C'), (3, 'D'), (4, 'E'), (5, 'F'), (6, 'G')], 1.0)
    assert cerca(resultado.verificaciones['raiz'], hoja.valor('E' + str(filas[-1])), 1.0)


@sin_privada_a
@pytest.mark.parametrize('inicio, ema', [('B3', 'G2'), ('B10', 'G9'), ('B18', 'G17')])
def test_privada_a_hoja_3_punto_fijo(inicio, ema):
    """Planilla privada A, hoja 3, los tres bloques de punto fijo (A
    iteración, B x₀, C x = g(x₀), D error, E observación), con g leída de la
    fórmula de la columna C, x₀ de la columna B y el EMA de la columna G de
    cada bloque: mismos x y FIN en la misma iteración que la hoja."""
    hoja = Hoja(REF_PRIVADA_A, 'hoja 3')
    fila_inicio = inicio[1:]
    filas = filas_hasta_el_fin(hoja, 'E', int(fila_inicio))
    g = analizar(excel_a_expresion(hoja.formula('C' + fila_inicio), 'B' + fila_inicio))
    resultado, _ = correr(enl.punto_fijo(g, hoja.valor(inicio), hoja.valor(ema), 40, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == len(filas)
    comparar_tabla(resultado, hoja, filas, [(0, 'A'), (1, 'B'), (2, 'C'), (3, 'D'), (4, 'E')], 1.0)


def test_traduccion_de_formulas_de_excel():
    """La traducción de las fórmulas de Excel (para las pruebas de las
    planillas privadas): la celda pasa a x (también con $ y sin tocar otras celdas
    que empiezan igual) y las funciones pasan a minúscula."""
    assert excel_a_expresion('(1/3)+B3*SIN(B3)-COS(3*$B$3)', 'B3') == '(1/3)+x*sin(x)-cos(3*x)'
    assert excel_a_expresion('((PI())/6)+B10+B1', 'B1') == '((pi)/6)+B10+x'
    assert excel_a_expresion('(1/($K$2^2))+M20*$K$3', 'M20', {'K2': 225.0, 'K3': 6e-07}) == '(1/((225.0)^2))+x*(6e-07)'


# ---------------------------------------------------------------------------
# Planillas: planilla privada C (privado/, solo en la PC)
# ---------------------------------------------------------------------------

REF_PRIVADA_C = buscar_privado('privada_c.json')
sin_privada_c = pytest.mark.skipif(REF_PRIVADA_C is None, reason='sin privado/referencias/privada_c.json (CI)')


@sin_privada_c
def test_privada_c_hoja_1_regula_falsi():
    """Planilla privada C, hoja 1, bloque de regula falsi (L iteración, M a,
    N b, O f(a), P f(b), Q x, R f(x), S f(x)·f(a), T error, U rótulo; desde
    la fila 20), con f leída de O20 y sus parámetros de K2, K3 y K4, [a, b]
    de M20 y N20 y el EMA de K1: el extremo a queda fijo y converge muy
    despacio, en la misma iteración que la hoja, celda por celda. La hoja
    asocia la fórmula como 6B (b − f(b)·((b − a)/(f(b) − f(a)))), así que
    algunas celdas difieren en el último bit (dentro de 8·u)."""
    hoja = Hoja(REF_PRIVADA_C, 'hoja 1')
    filas = filas_hasta_el_fin(hoja, 'U', 20)
    parametros = {ref: hoja.valor(ref) for ref in ('K2', 'K3', 'K4')}
    f = analizar(excel_a_expresion(hoja.formula('O20'), 'M20', parametros))
    resultado, _ = correr(enl.regula_falsi(f, hoja.valor('M20'), hoja.valor('N20'), hoja.valor('K1'),
                                           len(filas) + 10, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.CONVERGIO, 'ENL')
    assert resultado.motivo_corte.datos['iteracion'] == len(filas)
    assert all(fila[1] == hoja.valor('M20') for fila in resultado.filas)
    comparar_tabla(resultado, hoja, filas,
                   [(0, 'L'), (1, 'M'), (2, 'N'), (3, 'Q'), (4, 'O'), (5, 'P'), (6, 'R'), (7, 'S'), (8, 'T'),
                    (9, 'U')], 1.0)


@sin_privada_c
def test_privada_c_hoja_2_newton():
    """Planilla privada C, hoja 2 (A iteración, B x₀, C f(x₀), D f'(x₀), E
    x, F error, G rótulo; desde la fila 18), con f y f' leídas de C18 y D18
    (el parámetro de B14), x₀ de B18 y el EMA de B13: FIN en la misma
    iteración que la hoja. La escala es el tamaño de los términos de f
    (B14⁴): cerca de la raíz f es una resta casi nula, que Excel muestra
    como 0 y Python como un resto de redondeo (dentro de 8·u·B14⁴)."""
    hoja = Hoja(REF_PRIVADA_C, 'hoja 2')
    filas = filas_hasta_el_fin(hoja, 'G', 18)
    parametros = {'B14': hoja.valor('B14')}
    f = analizar(excel_a_expresion(hoja.formula('C18'), 'B18', parametros))
    df = analizar(excel_a_expresion(hoja.formula('D18'), 'B18', parametros))
    resultado, _ = correr(enl.newton_raphson(f, df, hoja.valor('B18'), hoja.valor('B13'), 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.CONVERGIO, 'ENL')
    assert resultado.motivo_corte.datos['iteracion'] == len(filas)
    comparar_tabla(resultado, hoja, filas,
                   [(0, 'A'), (1, 'B'), (2, 'C'), (3, 'D'), (4, 'E'), (5, 'F'), (6, 'G')],
                   hoja.valor('B14') ** 4)


@sin_privada_c
def test_privada_c_hoja_3_newton_raiz_doble():
    """Planilla privada C, hoja 3, bloque de Newton (A a G, desde la fila 3;
    Newton modificado no se prueba acá), con f y f' de C3 y
    D3, x₀ de B3 y el EMA de I3. La raíz es doble: f y f' tienden a 0 y la
    convergencia es lineal (cada error, la mitad del anterior). Medido:
      - con el x₀ de cada fila de la hoja, f y f' del sitio dan lo mismo que
        la hoja dentro de 1·u, y x₀ − f/f' da la x de la hoja bit a bit
        (la misma fórmula, en el mismo orden);
      - la trayectoria del sitio se separa de la de la hoja en las últimas
        filas, porque una diferencia de un bit en f (el SIN y el COS de
        Excel y de Python no siempre redondean igual) se divide por f'(x₀),
        que se hace chica. La cota es 16·u/|f'(x₀)| en cada fila;
      - el corte es el mismo: FIN en la misma iteración que la hoja."""
    hoja = Hoja(REF_PRIVADA_C, 'hoja 3')
    filas = filas_hasta_el_fin(hoja, 'G', 3)
    f = analizar(excel_a_expresion(hoja.formula('C3'), 'B3'))
    df = analizar(excel_a_expresion(hoja.formula('D3'), 'B3'))
    resultado, _ = correr(enl.newton_raphson(f, df, hoja.valor('B3'), hoja.valor('I3'), 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.CONVERGIO, 'ENL')
    assert resultado.motivo_corte.datos['iteracion'] == len(filas)
    for k, numero in enumerate(filas):
        fila = str(numero)
        x0 = hoja.valor('B' + fila)
        f0 = hoja.valor('C' + fila)
        d0 = hoja.valor('D' + fila)
        assert cerca(expresiones.evaluar(f, {'x': x0}).valor, f0, 1.0), fila
        assert cerca(expresiones.evaluar(df, {'x': x0}).valor, d0, 1.0), fila
        assert x0 - f0 / d0 == hoja.valor('E' + fila), fila
        assert abs(resultado.filas[k][4] - hoja.valor('E' + fila)) <= 16 * U / abs(d0), fila
        rotulo = hoja.celdas.get('G' + fila)
        assert resultado.filas[k][6] == (it.SIGO if rotulo is None else rotulo['rotulo']), fila


# ---------------------------------------------------------------------------
# Soluciones analíticas e implementaciones independientes
# ---------------------------------------------------------------------------

def test_regula_falsi_raiz_de_3():
    """Regula falsi de x² − 3 en [1, 2] con EMA = 10⁻¹² termina a menos de
    10⁻¹² de √3 (math.sqrt, que IEEE 754 obliga a redondear correctamente)."""
    resultado, _ = correr(enl.regula_falsi(analizar('x^2 - 3'), 1.0, 2.0, 1e-12, 100, '<'))
    assert resultado.motivo_corte.codigo in (r.CONVERGIO, r.RAIZ_EXACTA)
    assert abs(resultado.verificaciones['raiz'] - math.sqrt(3.0)) < 1e-12


def test_newton_raiz_quinta_de_12():
    """Newton de x⁵ − 12 desde 2 con EMA = 10⁻¹²: 12^(1/5) calculada con
    decimal a 50 cifras, a menos de 4 ulp."""
    resultado, _ = correr(enl.newton_raphson(analizar('x^5 - 12'), analizar('5*x^4'), 2.0, 1e-12, 40, '<'))
    assert resultado.motivo_corte.codigo in (r.CONVERGIO, r.RAIZ_EXACTA)
    with decimal.localcontext() as contexto:
        contexto.prec = 50
        exacta = decimal.Decimal(12) ** (decimal.Decimal(1) / decimal.Decimal(5))
    assert distancia(resultado.verificaciones['raiz'], exacta) <= 4 * math.ulp(1.64)


def test_secante_raiz_cubica_de_25():
    """Secante de x³ − 25 desde 2 y 3 con EMA = 10⁻¹²: ∛25 calculada con
    decimal a 50 cifras, a menos de 4 ulp."""
    resultado, _ = correr(enl.secante(analizar('x^3 - 25'), 2.0, 3.0, 1e-12, 40, '<'))
    assert resultado.motivo_corte.codigo in (r.CONVERGIO, r.RAIZ_EXACTA)
    with decimal.localcontext() as contexto:
        contexto.prec = 50
        exacta = decimal.Decimal(25) ** (decimal.Decimal(1) / decimal.Decimal(3))
    assert distancia(resultado.verificaciones['raiz'], exacta) <= 4 * math.ulp(2.9)


def test_numero_de_dottie():
    """cos x = x: punto fijo con g(x) = cos x desde 1 (|g'| ≈ 0,67 cerca de
    la raíz: converge lento) y secante de cos x − x desde 0 y 1, contra la
    raíz con decimal (Newton con el coseno propio, 60 cifras). El punto fijo
    con EMA = 10⁻¹⁰ queda a menos de 10⁻⁹ (con k ≈ 0,67, el error es a lo
    sumo k/(1 − k) ≈ 2 veces la última diferencia)."""
    dottie = newton_decimal(lambda t: cos_decimal(t) - t, lambda t: -sen_decimal(t) - 1, 1)
    resultado, _ = correr(enl.punto_fijo(analizar('cos(x)'), 1.0, 1e-10, 200, '<'))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert distancia(resultado.verificaciones['raiz'], dottie) < 1e-9
    resultado, _ = correr(enl.secante(analizar('cos(x) - x'), 0.0, 1.0, 1e-10, 40, '<'))
    assert resultado.motivo_corte.codigo in (r.CONVERGIO, r.RAIZ_EXACTA)
    assert distancia(resultado.verificaciones['raiz'], dottie) < 1e-14


def test_contra_numpy():
    """Las raíces de x² − 3, x³ − 25 y x⁵ − 12 con numpy.roots (autovalores
    de la matriz compañera: otro algoritmo) coinciden con regula falsi,
    secante y Newton a 10⁻¹². NumPy se usa solo en las pruebas; si no
    está instalado, la prueba se omite."""
    numpy = pytest.importorskip('numpy')
    casos = [
        (enl.regula_falsi(analizar('x^2 - 3'), 1.0, 2.0, 1e-13, 100, '<'), [1, 0, -3]),
        (enl.secante(analizar('x^3 - 25'), 2.0, 3.0, 1e-13, 40, '<'), [1, 0, 0, -25]),
        (enl.newton_raphson(analizar('x^5 - 12'), analizar('5*x^4'), 2.0, 1e-13, 40, '<'), [1, 0, 0, 0, 0, -12]),
    ]
    for generador, coeficientes in casos:
        resultado, _ = correr(generador)
        raices = numpy.roots(coeficientes)
        reales = [z.real for z in raices if abs(z.imag) < 1e-9 and z.real > 0]
        assert len(reales) == 1
        assert abs(resultado.verificaciones['raiz'] - reales[0]) < 1e-12


def test_punto_fijo_ejemplos_de_la_diapositiva():
    """Diapositiva de punto fijo, con f(x) = x² − 2x − 3 (raíces 3 y −1) y
    x₀ = 4:
      - g₁(x) = √(2x + 3): 3,31662; 3,10375; 3,03439; 3,01144; 3,00381 (los
        valores de la diapositiva, a 5 decimales) y converge a 3;
      - g₂(x) = 3/(x − 2): 1,5; −6; −0,375; −1,263158; … converge a −1;
      - g₃(x) = (x² − 3)/2: 6,5; 19,625; 191,070; 18252,43; 166575638… diverge:
        x² desborda en la iteración 11 ("desbordamiento o resultado no
        numérico" del intérprete, con las 10 filas anteriores)."""
    resultado, _ = correr(enl.punto_fijo(analizar('sqrt(2*x + 3)'), 4.0, 1e-10, 100, '<'))
    for k, esperado in enumerate([3.31662, 3.10375, 3.03439, 3.01144, 3.00381]):
        assert abs(resultado.filas[k][2] - esperado) < 5e-6
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert abs(resultado.verificaciones['raiz'] - 3.0) < 1e-9
    resultado, _ = correr(enl.punto_fijo(analizar('3/(x - 2)'), 4.0, 1e-10, 100, '<'))
    for k, esperado in enumerate([1.5, -6.0, -0.375, -1.263158]):
        assert abs(resultado.filas[k][2] - esperado) < 5e-7
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert abs(resultado.verificaciones['raiz'] + 1.0) < 1e-9
    resultado, _ = correr(enl.punto_fijo(analizar('(x^2 - 3)/2'), 4.0, 1e-10, 40, '<'))
    assert resultado.motivo_corte.codigo == r.DESBORDAMIENTO
    assert resultado.motivo_corte.variante == r.VARIANTE_INTERPRETE
    assert resultado.verificaciones['iteracion_del_corte'] == 11
    assert len(resultado.filas) == 10
    assert abs(resultado.filas[4][2] - 166575638.0) < 1.0


# ---------------------------------------------------------------------------
# Estructura de la tabla y del generador
# ---------------------------------------------------------------------------

def test_columnas_y_error_de_la_tabla():
    """Las columnas son las de las planillas; el error de la iteración 1
    queda vacío y desde la 2 es |xₖ − xₖ₋₁|; la Observación es SIGO
    salvo en la última fila, que dice FIN."""
    f = analizar('x^2 - 3')
    casos = [
        (enl.regula_falsi(f, 1.0, 2.0, 1e-6, 40, '<'), enl.COLUMNAS_REGULA_FALSI, 3, 8),
        (enl.punto_fijo(analizar('x - (x^2 - 3)/4'), 1.0, 1e-6, 40, '<'), enl.COLUMNAS_PUNTO_FIJO, 2, 3),
        (enl.newton_raphson(f, analizar('2*x'), 1.0, 1e-6, 40, '<'), enl.COLUMNAS_NEWTON, 4, 5),
        (enl.secante(f, 1.0, 2.0, 1e-6, 40, '<'), enl.COLUMNAS_SECANTE, 5, 6),
    ]
    for generador, columnas, columna_x, columna_error in casos:
        resultado, _ = correr(generador)
        assert resultado.columnas == columnas
        assert resultado.columnas[0] == 'Iteración' and resultado.columnas[-2:] == ['Error', 'Observación']
        assert resultado.filas[0][columna_error] is None
        for k in range(1, len(resultado.filas)):
            diferencia = abs(resultado.filas[k][columna_x] - resultado.filas[k - 1][columna_x])
            assert resultado.filas[k][columna_error] == diferencia
        assert [fila[-1] for fila in resultado.filas] == [it.SIGO] * (len(resultado.filas) - 1) + [it.FIN]
        assert [fila[0] for fila in resultado.filas] == list(range(1, len(resultado.filas) + 1))


def test_pasos_del_generador():
    """Cada iteración entrega un paso (k, máximo) antes de calcular, como la
    bisección de la base: con 8 iteraciones y máximo 40, (1, 40) … (8, 40)."""
    resultado, pasos = correr(enl.regula_falsi(analizar('x^2 - 3'), 1.0, 2.0, 1e-6, 40, '<'))
    assert pasos == [(k, 40) for k in range(1, len(resultado.filas) + 1)]
    assert resultado.parametros == {'ema': 1e-6, 'maximo': 40, 'comparacion': '<'}


def test_menor_frente_a_menor_o_igual():
    """g(x) = x/2 desde 1 (todo exacto en binario): las diferencias son
    0,25 (iteración 2), 0,125 (3) y 0,0625 (4). Con EMA = 0,125, "≤" corta
    en la 3 y "<" en la 4."""
    g = analizar('x/2')
    resultado, _ = correr(enl.punto_fijo(g, 1.0, 0.125, 40, '≤'))
    assert resultado.motivo_corte.datos['iteracion'] == 3
    resultado, _ = correr(enl.punto_fijo(g, 1.0, 0.125, 40, '<'))
    assert resultado.motivo_corte.datos['iteracion'] == 4


# ---------------------------------------------------------------------------
# Casos que tienen que fallar, con el motivo correcto
# ---------------------------------------------------------------------------

def todos_los_metodos(ema, maximo, comparacion):
    """Un generador de cada método con datos válidos salvo el criterio."""
    f = analizar('x^2 - 3')
    return [
        enl.regula_falsi(f, 1.0, 2.0, ema, maximo, comparacion),
        enl.punto_fijo(analizar('x - (x^2 - 3)/4'), 1.0, ema, maximo, comparacion),
        enl.newton_raphson(f, analizar('2*x'), 1.0, ema, maximo, comparacion),
        enl.secante(f, 1.0, 2.0, ema, maximo, comparacion),
    ]


@pytest.mark.parametrize('ema, maximo, campo, causa', [
    (0.0, 40, 'ema', it.CAUSA_EMA),
    (-1e-5, 40, 'ema', it.CAUSA_EMA),
    (1e-5, 0, 'maximo', it.CAUSA_MAXIMO),
    (1e-5, 100001, 'maximo', it.CAUSA_MAXIMO),
])
def test_parametros_fuera_de_rango(ema, maximo, campo, causa):
    """EMA ≤ 0 o máximo fuera de 1 … 100.000: "parámetro fuera de rango"
    (variante ENL) con el campo del formulario, sin pasos, sin filas y sin
    motivo de corte (no se calcula con datos inválidos)."""
    for generador in todos_los_metodos(ema, maximo, '<'):
        resultado, pasos = correr(generador)
        problema = resultado.error_validacion
        assert problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, 'ENL')
        assert problema.datos['campo'] == campo and problema.datos['causa'] == causa
        assert pasos == [] and resultado.filas == [] and resultado.motivo_corte is None


def test_comparacion_no_valida():
    """Una comparación que no es '<' ni '≤' es un error de la página: sube
    como ValueError ("error interno" para el despachador)."""
    for generador in todos_los_metodos(1e-5, 40, '='):
        with pytest.raises(ValueError):
            correr(generador)


def test_codigos_del_registro():
    """Todo motivo, error y advertencia que usa enl.py está en el registro
    de motor/resultado.py con su fase (la 2, salvo los del intérprete)."""
    claves = {item.clave() for item in r.REGISTRO}
    for clave in [(r.MOTIVO_CORTE, r.DIVISOR_CERO, enl.DIVISOR_NEWTON),
                  (r.MOTIVO_CORTE, r.DIVISOR_CERO, enl.DIVISOR_SECANTE),
                  (r.MOTIVO_CORTE, r.DESBORDAMIENTO, enl.VARIANTE_INTERMEDIOS),
                  (r.MOTIVO_CORTE, r.CONVERGIO, enl.VARIANTE),
                  (r.MOTIVO_CORTE, r.MAXIMO_ITERACIONES, enl.VARIANTE),
                  (r.MOTIVO_CORTE, r.RAIZ_EXACTA, ''),
                  (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, enl.VARIANTE),
                  (r.ERROR_VALIDACION, r.SIN_CAMBIO_DE_SIGNO, ''),
                  (r.ADVERTENCIA, r.DOS_EXTREMOS_RAIZ, '')]:
        assert clave in claves, clave


def test_regula_falsi_intervalo_vacio():
    """a ≥ b: "parámetro fuera de rango", marcado en el campo b."""
    for a, b in [(2.0, 1.0), (1.0, 1.0)]:
        resultado, pasos = correr(enl.regula_falsi(analizar('x^2 - 3'), a, b, 1e-5, 40, '<'))
        assert resultado.error_validacion.datos['causa'] == it.CAUSA_INTERVALO
        assert resultado.error_validacion.datos['campo'] == 'b'
        assert pasos == []


def test_regula_falsi_sin_cambio_de_signo():
    """x² + 1 en [−1, 1]: f(a) = f(b) = 2, sin cambio de signo (Bolzano):
    error de validación, sin iterar."""
    resultado, pasos = correr(enl.regula_falsi(analizar('x^2 + 1'), -1.0, 1.0, 1e-5, 40, '<'))
    assert resultado.error_validacion.codigo == r.SIN_CAMBIO_DE_SIGNO
    assert resultado.error_validacion.datos['fa'] == 2.0 and resultado.error_validacion.datos['fb'] == 2.0
    assert pasos == [] and resultado.filas == []


def test_raiz_exacta_en_el_punto_de_partida():
    """f vale 0 en el punto de partida: "raíz exacta" sin iterar, antes
    de revisar el cambio de signo o el divisor. Si son los dos puntos, se
    informa el primero y se avisa por el segundo."""
    resultado, pasos = correr(enl.regula_falsi(analizar('x - 1'), 1.0, 2.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.codigo == r.RAIZ_EXACTA and resultado.motivo_corte.datos['en'] == 'a'
    assert resultado.verificaciones['raiz'] == 1.0 and pasos == []
    resultado, _ = correr(enl.regula_falsi(analizar('x*(x - 1)'), 0.0, 1.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.datos['en'] == 'a' and resultado.verificaciones['raiz'] == 0.0
    assert [a.codigo for a in resultado.advertencias] == [r.DOS_EXTREMOS_RAIZ]
    resultado, _ = correr(enl.secante(analizar('x*(x - 1)'), 0.0, 1.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.datos['en'] == 'x₀' and resultado.verificaciones['raiz'] == 0.0
    assert [a.codigo for a in resultado.advertencias] == [r.DOS_EXTREMOS_RAIZ]
    resultado, _ = correr(enl.secante(analizar('x - 2'), 0.0, 2.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.datos['en'] == 'x₁' and resultado.verificaciones['raiz'] == 2.0
    # Newton con f(x₀) = 0 y f'(x₀) = 0: la raíz exacta va antes que el divisor.
    resultado, _ = correr(enl.newton_raphson(analizar('x^2'), analizar('2*x'), 0.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.codigo == r.RAIZ_EXACTA and resultado.motivo_corte.datos['en'] == 'x₀'


def test_raiz_exacta_en_una_iteracion():
    """f(x) == 0 en un x calculado: "raíz exacta" en esa iteración, con FIN.
    Funciones lineales, donde el primer paso cae justo en la raíz (todo
    exacto en binario); en punto fijo, g(x₀) == x₀, y el aviso de 0⁰
    del intérprete llega a las advertencias."""
    resultado, _ = correr(enl.regula_falsi(analizar('x - 1'), 0.0, 3.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.codigo == r.RAIZ_EXACTA
    assert resultado.motivo_corte.datos == {'en': 'x', 'iteracion': 1}
    assert resultado.verificaciones['raiz'] == 1.0 and resultado.filas[-1][-1] == it.FIN
    resultado, _ = correr(enl.newton_raphson(analizar('x - 2'), analizar('1'), 5.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.datos == {'en': 'x', 'iteracion': 1}
    assert resultado.verificaciones['raiz'] == 2.0
    resultado, _ = correr(enl.secante(analizar('2*x - 6'), 0.0, 1.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.datos == {'en': 'x', 'iteracion': 1}
    assert resultado.verificaciones['raiz'] == 3.0
    resultado, _ = correr(enl.punto_fijo(analizar('x^0 - 1 + x/2'), 0.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.datos == {'en': 'x', 'iteracion': 1}
    assert resultado.verificaciones['raiz'] == 0.0
    assert [a.codigo for a in resultado.advertencias] == [r.CERO_A_LA_CERO]


def test_fuera_del_dominio():
    """f no definida: "fuera del dominio" del intérprete, con dónde fue
    (punto_del_corte, x_del_corte e iteracion_del_corte, 0 antes de iterar):
      - regula falsi de 1/(x − 1) en [1, 2]: en el extremo a, sin iterar;
      - Newton de (x − 3)^0,5 desde 1: base negativa con exponente no entero
        en x₀;
      - Newton de ln x desde 3: x₁ = 3 − 3·ln 3 < 0 y ln no está definido;
        la fila 1 queda con SIGO (FIN es solo el criterio o la raíz exacta);
      - Newton de √x − 0,5 desde 1: x₁ = 0 exacto y f'(0) = 0,5/√0 divide
        por 0: es en la derivada (2.4, paso 5);
      - punto fijo de √(x − 5) desde 1: g no está definida en x₀;
      - regula falsi de 1/(x − 1) en [0; 2,5]: con la fórmula de la
        diapositiva pasa por 1,5 y 0,5 y cae justo en x = 1 (con esta forma
        de la fórmula)."""
    casos = [
        (enl.regula_falsi(analizar('1/(x - 1)'), 1.0, 2.0, 1e-5, 40, '<'), 'a', 1.0, 0, 0),
        (enl.newton_raphson(analizar('(x - 3)^0.5'), analizar('0.5*(x - 3)^(-0.5)'), 1.0, 1e-5, 40, '<'),
         'x₀', 1.0, 0, 0),
        (enl.newton_raphson(analizar('ln(x)'), analizar('1/x'), 3.0, 1e-5, 40, '<'),
         'x', 3.0 - 3.0 * math.log(3.0), 1, 1),
        (enl.newton_raphson(analizar('sqrt(x) - 0.5'), analizar('0.5/sqrt(x)'), 1.0, 1e-5, 40, '<'),
         "f'(x)", 0.0, 1, 1),
        (enl.punto_fijo(analizar('sqrt(x - 5)'), 1.0, 1e-5, 40, '<'), 'x₀', 1.0, 1, 0),
        (enl.regula_falsi(analizar('1/(x - 1)'), 0.0, 2.5, 1e-5, 40, '<'), 'x', 1.0, 3, 2),
    ]
    for generador, punto, x, iteracion, filas in casos:
        resultado, _ = correr(generador)
        assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO, punto
        assert resultado.motivo_corte.variante == r.VARIANTE_INTERPRETE
        assert resultado.verificaciones['punto_del_corte'] == punto
        assert abs(resultado.verificaciones['x_del_corte'] - x) <= 1e-15
        assert resultado.verificaciones['iteracion_del_corte'] == iteracion
        assert len(resultado.filas) == filas
        assert 'raiz' not in resultado.verificaciones
        # Ninguna fila dice FIN: el método se detuvo sin cumplir el criterio.
        assert [fila[-1] for fila in resultado.filas] == [it.SIGO] * filas
    # En la regula falsi de 1/(x − 1), los x de las iteraciones 1 y 2.
    resultado, _ = correr(enl.regula_falsi(analizar('1/(x - 1)'), 0.0, 2.5, 1e-5, 40, '<'))
    assert [fila[3] for fila in resultado.filas] == [1.5, 0.5]


def test_divisor_cero():
    """Divisor exactamente 0:
      - Newton de x² − 1 desde 0: f'(x₀) = 0, sin iterar;
      - Newton de x² − 4x + 5 (sin raíces reales) desde 3: x₁ = 2 y
        f'(2) = 0, después de la fila 1 (que queda con SIGO);
      - secante de x² − 4 desde −1 y 1: f(x₁) = f(x₀), sin iterar;
      - secante de x² desde 1 y −2: x₂ = 2 y f(2) = f(−2) = 4."""
    resultado, pasos = correr(enl.newton_raphson(analizar('x^2 - 1'), analizar('2*x'), 0.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.DIVISOR_CERO, "f'(x) = 0")
    assert resultado.motivo_corte.datos['iteracion'] == 0 and pasos == []
    resultado, _ = correr(enl.newton_raphson(analizar('x^2 - 4*x + 5'), analizar('2*x - 4'), 3.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.DIVISOR_CERO, "f'(x) = 0")
    assert resultado.motivo_corte.datos == {'iteracion': 1, 'x': 2.0}
    assert len(resultado.filas) == 1 and resultado.filas[0][-1] == it.SIGO
    resultado, pasos = correr(enl.secante(analizar('x^2 - 4'), -1.0, 1.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.DIVISOR_CERO, 'f(x₁) = f(x₀)')
    assert resultado.motivo_corte.datos['iteracion'] == 0 and pasos == []
    resultado, _ = correr(enl.secante(analizar('x^2'), 1.0, -2.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.DIVISOR_CERO, 'f(x₁) = f(x₀)')
    assert resultado.motivo_corte.datos == {'iteracion': 1, 'x0': -2.0, 'x1': 2.0}
    assert resultado.filas[0][5] == 2.0 and resultado.filas[0][-1] == it.SIGO


def test_desbordamiento_de_los_intermedios():
    """Un intermedio de la fórmula que no es finito corta con
    "desbordamiento o resultado no numérico" (variante "intermedios de
    ENL"):
      - regula falsi de 10³⁰⁸·x en [−0,9; 0,9]: f(b) − f(a) = 1,8·10³⁰⁸ da
        infinito (sin el control, la regula falsi
        repetiría x = b y diría "convergió" lejos de la raíz);
      - secante de 10³⁰⁸·x desde −0,9 y 0,9: f(x₁) − f(x₀), lo mismo;
      - Newton de x desde 10¹⁰ con una f' escrita de 10⁻³⁰⁰: el cociente
        f/f' = 10³¹⁰ desborda."""
    casos = [
        enl.regula_falsi(analizar('1e308*x'), -0.9, 0.9, 1e-5, 40, '<'),
        enl.secante(analizar('1e308*x'), -0.9, 0.9, 1e-5, 40, '<'),
        enl.newton_raphson(analizar('x'), analizar('1e-300'), 1e10, 1e-5, 40, '<'),
    ]
    for generador in casos:
        resultado, _ = correr(generador)
        assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.DESBORDAMIENTO, 'intermedios de ENL')
        assert resultado.motivo_corte.datos['iteracion'] == 1
        assert resultado.filas == [] and 'raiz' not in resultado.verificaciones


def test_maximo_de_iteraciones():
    """Sin converger en el máximo: "máximo de iteraciones alcanzado sin
    converger" (variante ENL), con la última aproximación como raíz y SIGO
    en todas las filas (en las planillas, FIN es solo el criterio cumplido):
      - Newton de ∛x desde 1: cada paso da x − 3x = −2x, así que diverge
        (|x| se duplica); con máximo 40, termina en la 40;
      - regula falsi de x² − 3 en [1, 2] con máximo 3 (todavía lejos)."""
    resultado, _ = correr(enl.newton_raphson(analizar('raiz3(x)'), analizar('1/(3*raiz3(x)^2)'),
                                             1.0, 1e-5, 40, '<'))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.MAXIMO_ITERACIONES, 'ENL')
    assert resultado.motivo_corte.datos['iteracion'] == 40 and len(resultado.filas) == 40
    assert resultado.filas[0][4] == -2.0
    assert abs(resultado.verificaciones['raiz']) > 1e11
    assert [fila[-1] for fila in resultado.filas] == [it.SIGO] * 40
    resultado, pasos = correr(enl.regula_falsi(analizar('x^2 - 3'), 1.0, 2.0, 1e-12, 3, '<'))
    assert resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    assert len(resultado.filas) == 3 and pasos == [(1, 3), (2, 3), (3, 3)]
    assert resultado.verificaciones['raiz'] == resultado.filas[-1][3]
    assert [fila[-1] for fila in resultado.filas] == [it.SIGO] * 3
    # Secante y punto fijo, cortados en 2 (error todavía mayor que el EMA).
    resultado, _ = correr(enl.secante(analizar('x^2 - 3'), 1.0, 2.0, 1e-12, 2, '<'))
    assert resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    assert [fila[-1] for fila in resultado.filas] == [it.SIGO] * 2
    resultado, _ = correr(enl.punto_fijo(analizar('x - (x^2 - 3)/4'), 1.0, 1e-12, 2, '<'))
    assert resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    assert [fila[-1] for fila in resultado.filas] == [it.SIGO] * 2


# ---------------------------------------------------------------------------
# La operación 'enl' por el despachador (ui/unidad_enl.py)
# ---------------------------------------------------------------------------

# El ejemplo de enl.html (los value de sus campos), con el separador coma.
EJEMPLO_PAGINA = {'separador': ',', 'metodo': 'biseccion',
                  'f': '800 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200',
                  'a': '33', 'b': '39',
                  'g': 'x - (800 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200)/40',
                  'x0': '36', 'x1': '39',
                  'df': '5 + 250*(2*pi/24)*cos(2*pi/24*(x - 9))',
                  'ema': '0,00001', 'maximo': '40', 'comparacion': '<'}


def _respuesta(datos):
    """La respuesta de la operación 'enl' para esos textos del formulario."""
    operacion = despachador.OPERACIONES['enl']
    objeto = asyncio.run(operacion.calcular(datos, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, datos)


@pytest.mark.parametrize('metodo, columnas, filas, valor', [
    ('regula_falsi', enl.COLUMNAS_REGULA_FALSI, 14, '36,960380388185555'),
    ('punto_fijo', enl.COLUMNAS_PUNTO_FIJO, 6, '36,96037830211664'),
    ('newton_raphson', enl.COLUMNAS_NEWTON, 4, '36,96037827659374'),
    ('secante', enl.COLUMNAS_SECANTE, 7, '36,96037827659419'),
])
def test_el_ejemplo_de_la_pagina_con_cada_metodo(metodo, columnas, filas, valor):
    """El ejemplo de enl.html (x₀ = 36, el martes a las 12:00, y x₁ = 39)
    con cada método de motor/enl.py: cumple el contrato, sin problemas,
    converge con el valor esperado, un paso por fila con
    sus formas, y la decisión dice el día y la hora."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo=metodo))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == []
    assert respuesta['destacado']['estado'] == vista.OK
    assert respuesta['destacado']['titulo'] == TITULOS[metodo]
    assert respuesta['destacado']['valor'] == valor
    tabla = respuesta['tabla']
    assert tabla['columnas'] == columnas and len(tabla['filas']) == filas
    assert [fila[-1] for fila in tabla['filas']] == ['SIGO'] * (filas - 1) + ['FIN']
    assert [p['fila'] for p in respuesta['pasos']] == [str(i) for i in range(filas)]
    assert len(respuesta['geometria']['grafico']['pasos']) == filas
    assert 'el martes a las 12:57' in respuesta['decision'] and DECIDE in respuesta['decision']


def test_el_ejemplo_de_la_pagina_con_la_biseccion():
    """La bisección de la base con el mismo ejemplo: 20 iteraciones."""
    respuesta = _respuesta(EJEMPLO_PAGINA)
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == []
    assert respuesta['destacado']['valor'] == '36,96038246154785'
    assert len(respuesta['tabla']['filas']) == 20
    assert 'el martes a las 12:57' in respuesta['decision']


def test_cada_metodo_lee_solo_sus_campos():
    """Un campo de otro método (oculto en la página) no da problemas, y uno
    del método sí, marcado en su campo."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='punto_fijo', df='?', a='uno', x1='dos'))
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.OK
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='newton_raphson', g='2x', a='uno', x1='dos'))
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.OK
    casos = [
        ('punto_fijo', {'f': '2x'}, [('f', r.EXPRESION_NO_VALIDA)]),
        ('punto_fijo', {'g': '2x'}, [('g', r.EXPRESION_NO_VALIDA)]),
        ('punto_fijo', {'x0': 'uno'}, [('x0', r.NUMERO_NO_VALIDO)]),
        ('newton_raphson', {'df': 'cos('}, [('df', r.EXPRESION_NO_VALIDA)]),
        ('secante', {'x1': '3,9,1'}, [('x1', r.NUMERO_NO_VALIDO)]),
        ('regula_falsi', {'a': 'uno', 'maximo': '4e1'}, [('a', r.NUMERO_NO_VALIDO), ('maximo', r.NUMERO_NO_VALIDO)]),
        ('regula_falsi', {'b': '34'}, [('b', r.SIN_CAMBIO_DE_SIGNO)]),
        ('regula_falsi', {'b': '30'}, [('b', r.FUERA_DE_RANGO)]),
        ('secante', {'ema': '0'}, [('ema', r.FUERA_DE_RANGO)]),
    ]
    for metodo, cambios, esperados in casos:
        datos = dict(EJEMPLO_PAGINA, metodo=metodo)
        datos.update(cambios)
        respuesta = _respuesta(datos)
        assert [(p['campo'], p['codigo']) for p in respuesta['problemas']] == esperados, (metodo, cambios)
        assert respuesta['destacado'] is None and respuesta['tabla']['filas'] == []


def test_un_metodo_que_se_detiene_lo_explica():
    """Divisor cero, fuera del dominio y desbordamiento: el problema del
    motivo en la lista, el destacado en estado de error con el punto y la
    iteración, y la tabla hasta donde llegó."""
    # Newton de x² − 4x + 5 desde 3: x₁ = 2, donde f'(2) = 0 (iteración 1).
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='newton_raphson', f='x^2 - 4*x + 5', df='2*x - 4', x0='3'))
    assert contrato.revisar_valores(respuesta, True) is None
    assert [p['codigo'] for p in respuesta['problemas']] == [r.DIVISOR_CERO]
    assert respuesta['destacado']['estado'] == vista.ERROR
    assert respuesta['destacado']['detalle'].startswith("f'(x) = 0 en x = 2,0 (en la iteración 1)")
    # La fila 1 no cumplió el criterio: queda SIGO, y el paso dice que ahí se detuvo.
    assert respuesta['tabla']['filas'][-1][-1] == 'SIGO'
    assert respuesta['pasos'][-1]['texto'].endswith('Después de esta fila el método se detuvo: el destacado dice '
                                                    'por qué.')
    # Secante de x² desde 1 y −2: f(x₀) = f(x₁) con x₀ = −2 y x₁ = 2, con su texto del catálogo.
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='secante', f='x^2', x0='1', x1='-2'))
    assert respuesta['problemas'][0]['mensaje'] == ('Divisor cero: f(x₀) = f(x₁) con x₀ = -2,0 y x₁ = 2,0 '
                                                    '(en la iteración 1), así que la secante no corta el eje.')
    assert respuesta['destacado']['estado'] == vista.ERROR
    # Newton de ln x desde 3: x₁ < 0, fuera del dominio de ln en la iteración 1.
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='newton_raphson', f='ln(x)', df='1/x', x0='3'))
    assert [p['codigo'] for p in respuesta['problemas']] == [r.FUERA_DEL_DOMINIO]
    assert respuesta['destacado']['detalle'].startswith('No se pudo evaluar f en x = ')
    assert '(en la iteración 1)' in respuesta['destacado']['detalle']
    # Punto fijo de √(x − 5) desde 1: g no está definida en x₀, antes de la primera fila.
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='punto_fijo', g='raiz(x - 5)', x0='1'))
    assert respuesta['destacado']['detalle'].startswith('No se pudo evaluar g en x₀ = 1,0 (en la iteración 1)')
    assert respuesta['tabla']['filas'] == []
    # Regula falsi de 10³⁰⁸·x: f(b) − f(a) desborda en la iteración 1.
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='regula_falsi', f='1e308*x', a='-0,9', b='0,9'))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'][0]['mensaje'] == ('Desbordamiento o resultado no numérico: en la iteración 1 '
                                                    'un cálculo intermedio dio un valor no finito.')
    assert respuesta['destacado']['estado'] == vista.ERROR


def test_maximo_alcanzado_y_punto_fijo_que_no_converge():
    """Despejar x del término 5x (|g'(p)| ≈ 6,7) no converge: máximo de
    iteraciones, con el destacado en aviso y la telaraña de los 40 pasos.
    Ninguna fila dice FIN, y el último paso dice que se llegó al máximo."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo='punto_fijo', g='(1200 - 800 - 250*sen(2*pi/24*(x - 9)))/5',
                                x0='33'))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert len(respuesta['tabla']['filas']) == 40 and len(respuesta['pasos']) == 40
    assert [fila[-1] for fila in respuesta['tabla']['filas']] == ['SIGO'] * 40
    ultimo = respuesta['pasos'][-1]['texto']
    assert ultimo.endswith('. Es la última iteración: se llegó al máximo sin cumplir el criterio, así que la fila '
                           'queda SIGO.')
    assert 'Después x₀ = x.' not in ultimo and respuesta['pasos'][0]['texto'].endswith('. Después x₀ = x.')


@pytest.mark.parametrize('metodo, cambios', [
    # g = x − f/5 (h = −1/5, PF pp. 29-30): |g'| pasa de 1 y no converge.
    ('punto_fijo', {'g': 'x - (800 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200)/5'}),
    ('regula_falsi', {'maximo': '3'}),
    ('secante', {'maximo': '2'}),
    ('newton_raphson', {'maximo': '2'}),
])
def test_el_maximo_sin_converger_queda_sigo(metodo, cambios):
    """Al llegar al máximo sin cumplir el criterio, la última fila queda
    SIGO (con el error todavía mayor que el EMA), el destacado avisa y el
    último paso lo dice, sin FIN y sin pasar a otra iteración."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo=metodo, **cambios))
    assert contrato.revisar_valores(respuesta, True) is None
    filas = respuesta['tabla']['filas']
    assert [fila[-1] for fila in filas] == ['SIGO'] * len(filas)
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['destacado']['detalle'].startswith('Se alcanzó el máximo de iteraciones (' + filas[-1][0] + ')')
    ultimo = respuesta['pasos'][-1]['texto']
    assert ultimo.endswith('se llegó al máximo sin cumplir el criterio, así que la fila queda SIGO.')
    for siguiente in ('FIN', '→', 'pasa a ser', 'Después x₀'):
        assert siguiente not in ultimo, siguiente


DECIDE = 'hay que sumar un servidor'

# El título del destacado: punto fijo busca un p con g(p) = p (PF, p. 1).
TITULOS = {'biseccion': 'Raíz aproximada x*', 'regula_falsi': 'Raíz aproximada x*',
           'punto_fijo': 'Punto fijo aproximado x*', 'newton_raphson': 'Raíz aproximada x*',
           'secante': 'Raíz aproximada x*'}


# La demanda del problema y f = D − C con otra capacidad.
DEMANDA = '800 + 5*x + 250*sen(2*pi/24*(x - 9))'
# El pico del martes (a las 15:17): con esta C, f toca 0 sin cambiar de signo (raíz doble).
F_RAIZ_DOBLE = DEMANDA + ' - 1245,7298679373762'
# f del ejemplo entre paréntesis, para armar g = x − f/h (PF, pp. 29-30).
F_ENTRE_PARENTESIS = '(' + DEMANDA + ' - 1200)'


@pytest.mark.parametrize('cambios, motivo', [
    # La g que no sirve (|g'| hasta 13): máximo de iteraciones.
    ({'metodo': 'punto_fijo', 'g': '(1200 - 800 - 250*sen(2*pi/24*(x - 9)))/5'}, 'el método no convergió'),
    # Bisección cortada en 5 iteraciones (x = 36,9375, f = −0,88).
    ({'metodo': 'biseccion', 'maximo': '5'}, 'el método no convergió'),
    # El cruce hacia abajo del martes a la tarde (41,6625 h, f' ≈ −37).
    ({'metodo': 'newton_raphson', 'x0': '42'}, 'la demanda baja de la capacidad'),
    ({'metodo': 'regula_falsi', 'a': '40', 'b': '45'}, 'la demanda baja de la capacidad'),
    ({'metodo': 'secante', 'x0': '40', 'x1': '45'}, 'la demanda baja de la capacidad'),
    # Una g cuyo punto fijo (34) no es raíz de f: f(34) ≈ −165, sin cambio de signo.
    ({'metodo': 'punto_fijo', 'g': '0,5*x + 17'}, 'el mismo signo a los dos lados'),
    # El cruce del miércoles a las 10:40 (58,68 h), con el del martes antes.
    ({'metodo': 'biseccion', 'a': '0', 'b': '60'}, 'no es el primer cruce'),
    ({'metodo': 'biseccion', 'a': '33', 'b': '60'}, 'no es el primer cruce'),
    ({'metodo': 'biseccion', 'a': '0', 'b': '168'}, 'no es el primer cruce'),
    ({'metodo': 'regula_falsi', 'a': '0', 'b': '60'}, 'no es el primer cruce'),
    ({'metodo': 'secante', 'x0': '50', 'x1': '60'}, 'no es el primer cruce'),
    # Con C = 600 la demanda ya la supera el lunes a las 0:00; el cruce hacia
    # arriba entre las 2 y las 10 no es el primero.
    ({'metodo': 'biseccion', 'f': DEMANDA + ' - 600', 'a': '2', 'b': '10'}, 'ya el lunes a las 0:00'),
    # Otra f (las de los TP, una raíz negativa, un polo).
    ({'metodo': 'regula_falsi', 'f': 'x - 33'}, 'la f del problema'),
    ({'metodo': 'biseccion', 'f': 'raiz(x) - cos(x)', 'a': '0', 'b': '1', 'ema': '0,0001'}, 'la f del problema'),
    ({'metodo': 'secante', 'f': 'x + 5', 'x0': '-1', 'x1': '0'}, 'la f del problema'),
    ({'metodo': 'newton_raphson', 'f': 'tan(x)', 'df': '1/cos(x)^2', 'x0': '1,5'}, 'la f del problema'),
    ({'metodo': 'biseccion', 'f': '1/(x - 36,1)'}, 'la f del problema'),
    # D − C con otro coeficiente ya no es la del problema.
    ({'metodo': 'biseccion', 'f': '800 + 6*x + 250*sen(2*pi/24*(x - 9)) - 1200'}, 'la f del problema'),
    # La f se reconoce por lo que vale, así
    # que x² − 2 y la raíz doble (x − 40)² siguen sin ser D − C.
    ({'metodo': 'biseccion', 'f': 'x^2 - 2', 'a': '0', 'b': '2'}, 'la f del problema'),
    ({'metodo': 'newton_raphson', 'f': '(x - 40)^2', 'df': '2*(x - 40)', 'x0': '41'}, 'la f del problema'),
    # La raíz doble, llegando por los dos lados.
    ({'metodo': 'newton_raphson', 'f': F_RAIZ_DOBLE, 'x0': '38'}, 'el mismo signo a los dos lados'),
    ({'metodo': 'newton_raphson', 'f': F_RAIZ_DOBLE, 'x0': '41'}, 'el mismo signo a los dos lados'),
    ({'metodo': 'secante', 'f': F_RAIZ_DOBLE, 'x0': '38', 'x1': '38,5'}, 'el mismo signo a los dos lados'),
    # Con EMA = 10, x* = 37,5 "converge" en la iteración 2, 33 min tarde.
    ({'metodo': 'biseccion', 'ema': '10'}, 'la hora al minuto'),
    # Con C = 2500, el cruce cae fuera de la semana (300,48 h).
    ({'metodo': 'secante', 'f': DEMANDA + ' - 2500', 'x0': '280', 'x1': '300'}, 'fuera de la semana'),
])
def test_la_decision_solo_si_el_resultado_la_respalda(cambios, motivo):
    """La decisión ("antes de esa hora hay que sumar un servidor") sale solo
    si el método convergió, f es la del problema (D − C), x* cae en la
    semana a menos de un minuto de la raíz, f pasa de negativa a positiva en
    x* ± δ y es el primer cruce desde el lunes a las 0:00. Si no, un texto
    que dice por qué no se decide, y el destacado sigue mostrando el x* al
    que llegó. Se prueba con varios casos, no solo con el ejemplo."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, **cambios))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['destacado']['titulo'] == TITULOS[cambios['metodo']]
    assert DECIDE not in respuesta['decision'] and motivo in respuesta['decision']
    assert respuesta['decision'].startswith('No se decide')


@pytest.mark.parametrize('cambios, valor, cuando', [
    # C = 1500 (el quinto servidor): el viernes a las 11:41 (t = 107,684 h).
    ({'metodo': 'secante', 'f': DEMANDA + ' - 1500', 'x0': '100', 'x1': '110'}, '107,6842858385',
     'el viernes a las 11:41'),
    ({'metodo': 'biseccion', 'f': DEMANDA + ' - 1500', 'a': '100', 'b': '110'}, '107,684', 'el viernes a las 11:41'),
    # g = x − f/766 converge despacio (g' ≈ 0,95) a 1,9·10⁻⁴ h de la
    # raíz, y f cambia de signo ahí: es raíz.
    ({'metodo': 'punto_fijo', 'g': 'x - ' + F_ENTRE_PARENTESIS + '/766', 'maximo': '1000'}, '36,96019',
     'el martes a las 12:57'),
    # g = x − f/20 (g' ≈ −0,92, oscila hacia la raíz).
    ({'metodo': 'punto_fijo', 'g': 'x - ' + F_ENTRE_PARENTESIS + '/20', 'maximo': '1000'}, '36,9603',
     'el martes a las 12:57'),
    # La f del ejemplo, con otros espacios y paréntesis de más.
    ({'metodo': 'biseccion', 'f': '(800+5*x+250*sen(2*pi/24*(x-9)))-1200'}, '36,96038246154785',
     'el martes a las 12:57'),
    # La f del ejemplo escrita de otra forma
    # que vale lo mismo, con sin (como en Scilab), 800,0, los términos en
    # otro orden o π/12 en lugar de 2π/24. La raíz es la misma.
    ({'metodo': 'biseccion', 'f': '800 + 5*x + 250*sin(2*pi/24*(x - 9)) - 1200'}, '36,96038246154785',
     'el martes a las 12:57'),
    ({'metodo': 'biseccion', 'f': '800,0 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200'}, '36,96038246154785',
     'el martes a las 12:57'),
    ({'metodo': 'biseccion', 'f': '5*x + 800 + 250*sen(2*pi/24*(x - 9)) - 1200'}, '36,96038246154785',
     'el martes a las 12:57'),
    ({'metodo': 'biseccion', 'f': '800 + 5*x + 250*sen(pi/12*(x - 9)) - 1200'}, '36,96038246154785',
     'el martes a las 12:57'),
    # C = 1500 escrita de otra forma: decide con C = 1500.
    ({'metodo': 'secante', 'f': '5*x + 800 + 250*sin(pi/12*(x - 9)) - 1500', 'x0': '100', 'x1': '110'},
     '107,6842858385', 'el viernes a las 11:41'),
])
def test_la_decision_con_otros_datos_del_problema(cambios, valor, cuando):
    """Con la f del problema, otra capacidad, otro intervalo u otra g de la
    familia x + h·f, la decisión sale con el día y la hora del cruce."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, **cambios))
    assert respuesta['destacado']['valor'].startswith(valor)
    assert cuando in respuesta['decision'] and DECIDE in respuesta['decision']


def test_la_f_del_problema():
    """_capacidad: C si f es D(x) − C, reconocida por lo que vale en la
    semana y no por cómo se escribió; None
    con cualquier otra f o con C ≤ 0."""
    def capacidad(texto):
        return unidad_enl._capacidad(expresiones.analizar(texto, ',', ('x',))[0])
    assert capacidad(EJEMPLO_PAGINA['f']) == 1200.0
    assert capacidad(DEMANDA + ' - 1500') == 1500.0
    assert capacidad(F_RAIZ_DOBLE) == 1245.7298679373762
    assert capacidad('( 800+5*x + 250*sen(2*pi/24*(x - 9)) ) - 1200') == 1200.0
    # Escrituras que valen lo mismo que D − 1200 en toda la semana. Las dos
    # últimas difieren de D − 1200 en unos pocos ulp: la tolerancia las acepta.
    for igual in ('800 + 5*x + 250*sin(2*pi/24*(x - 9)) - 1200',
                  '800,0 + 5*x + 250*sen(2*pi/24*(x - 9)) - 1200',
                  '5*x + 800 + 250*sen(2*pi/24*(x - 9)) - 1200',
                  '800 + 5*x + 250*sen(pi/12*(x - 9)) - 1200',
                  '-400 + 5*x + 250*sen(2*pi/24*(x - 9))',
                  '5*(x + 160) + 250*sen(2*pi/24*(x - 9)) - 1200',
                  DEMANDA + ' - 2*600',
                  '800 + 5*x + 250*sen(pi*(x - 9)/12) - 1200',
                  '800 + 5*x + 250*sen(pi/12*x - 3*pi/4) - 1200'):
        assert abs(capacidad(igual) - 1200.0) <= 1e-12 * 1200.0, igual
    assert capacidad('5*x + 800 + 250*sin(pi/12*(x - 9)) - 1500') == 1500.0
    # Otras f: no son D − C, o C ≤ 0 (D sola, D + 1200). D − 1200 + sen(2πx)
    # vale D − 1200 en cada hora y cada media hora: las muestras no caen ahí.
    # D − 1200 + 10⁻¹⁰·x difiere de una constante en 1,7·10⁻⁸ en la semana,
    # más que la tolerancia (10⁻¹² de unas 1800 peticiones/s).
    for otra in ('raiz(x) - cos(x)', 'x - 33', 'x^2 - 2', '(x - 40)^2', DEMANDA, DEMANDA + ' - 1200 + x',
                 DEMANDA + ' + 1200', '800 + 5*x + 250*cos(2*pi/24*(x - 9)) - 1200',
                 '2*(' + DEMANDA + ' - 1200)', DEMANDA + ' - 1200 + sen(2*pi*x)',
                 DEMANDA + ' - 1200 + 0,0000000001*x', 'raiz(x - 1) + ' + DEMANDA + ' - 1200',
                 '1/(x - 36,1)'):
        assert capacidad(otra) is None, otra


def test_el_primer_cruce_no_se_saltea():
    """_supera_antes: con el ejemplo, f < 0 hasta el cruce del martes (36,96 h)
    y no después. Con C 0,1 por debajo del pico del martes, f es positiva
    menos de un cuarto de hora (de 39,22 a 39,36 h): f(39) y f(40) son
    negativas, así que mirar f cada hora no lo vería; la cota de la
    pendiente sí."""
    def f_de(texto):
        return expresiones.analizar(texto, ',', ('x',))[0]
    ejemplo = f_de(EJEMPLO_PAGINA['f'])
    assert unidad_enl._supera_antes(ejemplo, 36.96) is None
    assert unidad_enl._supera_antes(ejemplo, 58.0) == 37.0
    casi_pico = f_de(DEMANDA + ' - 1245,6298679373762')
    assert unidad_enl._valor_de_f(casi_pico, 39.0) < 0.0 and unidad_enl._valor_de_f(casi_pico, 40.0) < 0.0
    t = unidad_enl._supera_antes(casi_pico, 50.0)
    assert t is not None and 39.2 < t < 39.4


def test_dia_y_hora_de_la_decision():
    """x en horas desde el lunes a las 0:00 como día y hora, con los minutos
    sin redondear hacia arriba; fuera de la primera semana, nada."""
    assert unidad_enl._dia_y_hora(36.96037827659402) == 'el martes a las 12:57'
    assert unidad_enl._dia_y_hora(0.0) == 'el lunes a las 0:00'
    assert unidad_enl._dia_y_hora(167.9999) == 'el domingo a las 23:59'
    assert unidad_enl._dia_y_hora(9.05) == 'el lunes a las 9:03'
    assert unidad_enl._dia_y_hora(-0.5) == '' and unidad_enl._dia_y_hora(168.0) == ''


@pytest.mark.parametrize('metodo', ['newton_raphson', 'punto_fijo'])
def test_newton_y_punto_fijo_anuncian_el_x0_siguiente(metodo):
    """Como la secante ('Después x₀ = x₁ y x₁ = x.'), cada paso de Newton y
    de punto fijo dice que x pasa a ser el x₀ siguiente, salvo el último."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo=metodo))
    textos = [paso['texto'] for paso in respuesta['pasos']]
    for texto in textos[:-1]:
        assert texto.endswith('. Después x₀ = x.'), texto
    assert 'Después x₀' not in textos[-1]


@pytest.mark.parametrize('metodo', ['punto_fijo', 'newton_raphson', 'secante'])
def test_el_resumen_del_grafico_no_muestra_los_extremos_con_16_cifras(metodo):
    """Los extremos del dibujo van redondeados a 4 cifras en el resumen: son
    bordes del gráfico, no resultados (antes: 'entre 35,9231697378725 y …')."""
    respuesta = _respuesta(dict(EJEMPLO_PAGINA, metodo=metodo))
    resumen = respuesta['grafico']['resumen']
    entre = resumen.split(' entre ', 1)[1].split(';', 1)[0]
    desde, hasta = entre.split(' y ')
    for extremo in (desde, hasta):
        cifras = [c for c in extremo if c.isdigit()]
        assert len(cifras) <= 4, resumen
