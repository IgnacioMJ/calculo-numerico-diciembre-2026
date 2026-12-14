# test_dif_int.py — Pruebas de motor/dif_int.py (Unidad 5).
#
# Qué verifica:
#   - que los coeficientes y las cotas de error de cada fórmula de
#     derivación salgan de derivar el polinomio de Lagrange (diapositiva,
#     p. 10) y de su término de error, calculados acá con Fraction, y que
#     los pesos de las reglas simples salgan de integrar ese polinomio
#     (p. 6): una implementación independiente de las tablas del motor;
#   - el grado de exactitud (las fórmulas son exactas para los polinomios
#     de su grado) y el orden observado al dividir h por 2;
#   - las referencias de las planillas: TP6 (Ej1, Ej 2, Ej 3 y Ej 4 a–f,
#     tests/referencias/tp6.json) y las planillas privadas B (hoja 3) y C
#     (hoja 6), estas dos leídas de privado/, que git ignora: si no está,
#     esas pruebas se omiten; con los valores ya verificados;
#   - las reglas compuestas contra la misma cuenta hecha en fracciones
#     exactas, y los casos conocidos para el orden (4 y 16, y sus excepciones
#     16 y 64) y la curiosidad periódica;
#   - el problema de Sistemas de la unidad: los resultados esperados;
#   - los casos que tienen que fallar, cada uno con su motivo y con el campo
#     del formulario que lo causó;
#   - el trapecio, Simpson y la derivación por posición contra una
#     implementación independiente escrita acá en Python común, en 300
#     tablas al azar (bit a bit: las mismas operaciones en el mismo orden);
#   - la operación 'dif_int' por el despachador con el contrato: el ejemplo
#     de cada método de dif_int.html (leído de la página), los datos no
#     válidos marcados en su campo y los textos de los problemas.
# SciPy no está instalado en el entorno de las pruebas, así que la
# referencia independiente son las soluciones analíticas y las cuentas con
# Fraction y decimal.

import asyncio
import html
import json
import math
import os
import random
import re
import struct
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from motor import dif_int as di
from motor import expresiones
from motor import resultado as r
from motor.ieee754 import ErrorDeUso, distancia_ulp
from ui import catalogo, contrato, despachador, operaciones, unidad_dif_int, vista  # noqa: F401 (registra las operaciones)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TP6 = os.path.join(RAIZ, 'tests', 'referencias', 'tp6.json')


# ---------------------------------------------------------------------------
# Ayudantes
# ---------------------------------------------------------------------------

def correr(generador):
    """Recorre un método del motor (un generador) y devuelve su Resultado,
    controlando que cada entrega sea (hechos, total) con hechos creciente y
    hechos ≤ total."""
    anterior = 0
    while True:
        try:
            hechos, total = next(generador)
        except StopIteration as fin:
            return fin.value
        assert anterior < hechos <= total
        anterior = hechos


def analizar(texto, variables=('x',)):
    """Analiza una expresión con punto decimal."""
    expresion, problema = expresiones.analizar(texto, '.', variables)
    assert problema is None, texto
    return expresion


def celdas(ruta, hoja):
    """Celdas numéricas de una hoja de un archivo de referencias: ref → float
    (leído de su patrón de 64 bits)."""
    with open(ruta, encoding='utf-8') as archivo:
        contenido = json.load(archivo)
    for h in contenido['hojas']:
        if h['nombre'] == hoja:
            valores = {}
            for fila in h['filas']:
                for celda in fila['celdas'].values():
                    if celda.get('tipo') == 'numero':
                        valores[celda['ref']] = struct.unpack('>d', bytes.fromhex(celda['bits']))[0]
            return valores
    raise KeyError(hoja)


def carpeta_privada():
    """La carpeta privado/referencias: en la raíz del repositorio o, si estas
    pruebas corren en un worktree, en la del repositorio principal (el
    archivo .git del worktree dice dónde está). None si no existe (CI)."""
    candidatas = [os.path.join(RAIZ, 'privado', 'referencias')]
    marca = os.path.join(RAIZ, '.git')
    if os.path.isfile(marca):
        with open(marca, encoding='utf-8') as archivo:
            texto = archivo.read().strip()
        if texto.startswith('gitdir:'):
            # <principal>/.git/worktrees/<nombre> → <principal>
            gitdir = os.path.normpath(texto[len('gitdir:'):].strip())
            principal = os.path.dirname(os.path.dirname(os.path.dirname(gitdir)))
            candidatas.append(os.path.join(principal, 'privado', 'referencias'))
    for carpeta in candidatas:
        if os.path.isdir(carpeta):
            return carpeta
    return None


PRIVADA = carpeta_privada()
SIN_PRIVADA = pytest.mark.skipif(PRIVADA is None, reason='sin privado/referencias (CI)')


def columna(resultado, nombre):
    """Valores de una columna de la tabla del Resultado."""
    k = resultado.columnas.index(nombre)
    return [fila[k] for fila in resultado.filas]


def dentro_de_ulps(a, b, ulps):
    """True si a y b están a lo sumo a 'ulps' doubles de distancia."""
    return distancia_ulp(a, b) <= ulps


def completo(resultado):
    """Controla que el Resultado terminó con "cálculo completo"."""
    assert resultado.error_validacion is None, resultado.error_validacion.datos
    assert resultado.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert resultado.motivo_corte.variante == di.VARIANTE_COMPLETO


def error_de(resultado, codigo, variante=None):
    """Controla que el Resultado sea un error de validación con ese código
    (y variante, si se da), sin tabla. Devuelve los datos del Problema."""
    assert resultado.motivo_corte is None
    assert resultado.filas == []
    problema = resultado.error_validacion
    assert problema is not None and problema.codigo == codigo
    assert problema.lista == r.ERROR_VALIDACION
    if variante is not None:
        assert problema.variante == variante
    return problema.datos


# ---------------------------------------------------------------------------
# Las tablas del motor contra Lagrange (implementación independiente)
# ---------------------------------------------------------------------------

def _derivada_lagrange(nodos, k, orden):
    """Derivada de orden 1 o 2 en 0 de la base de Lagrange Lₖ con los nodos
    dados (enteros, h = 1), en fracciones exactas (diapositiva, p. 10).
    Lₖ(x) = Πᵢ≠ₖ (x − xᵢ)/(xₖ − xᵢ): se arman sus coeficientes."""
    coeficientes = [Fraction(1)]   # polinomio en potencias crecientes de x
    denominador = Fraction(1)
    for i, xi in enumerate(nodos):
        if i == k:
            continue
        # Multiplica por (x − xi).
        nuevo = [Fraction(0)] * (len(coeficientes) + 1)
        for grado, c in enumerate(coeficientes):
            nuevo[grado] -= c * xi
            nuevo[grado + 1] += c
        coeficientes = nuevo
        denominador *= nodos[k] - xi
    # Derivada en 0: coeficiente de x (orden 1) o 2·coeficiente de x² (orden 2).
    if orden == 1:
        return coeficientes[1] / denominador
    return 2 * coeficientes[2] / denominador


@pytest.mark.parametrize('formula', di.FORMULAS, ids=[f.codigo for f in di.FORMULAS])
def test_coeficientes_salen_de_lagrange(formula):
    """cⱼ/d (o cⱼ en la segunda) es la derivada en x₀ de la base de Lagrange
    del nodo x₀ + j·h, con h = 1: los coeficientes del motor salen de la
    fórmula de (n+1) puntos de la diapositiva (p. 10)."""
    orden = 2 if formula.segunda else 1
    for k, j in enumerate(formula.desplazamientos):
        esperado = _derivada_lagrange(formula.desplazamientos, k, orden)
        divisor = Fraction(1) if formula.segunda else Fraction(formula.divisor)
        assert Fraction(formula.coeficientes[k]) / divisor == esperado


@pytest.mark.parametrize('formula', di.FORMULAS, ids=[f.codigo for f in di.FORMULAS])
def test_cota_sale_del_termino_de_error(formula):
    """La fórmula aplicada a x^m (m = el orden de la derivada que acota M),
    con h = 1, difiere de la derivada exacta en 0 en (1/denominador)·m!, que
    es (|h|^p/denominador)·|f⁽ᵐ⁾| con f⁽ᵐ⁾ = m! constante: la cota de la
    diapositiva es exacta para ese polinomio. Y con x^(m−1) no hay error
    (grado de exactitud m − 1). En fracciones exactas."""
    m = formula.orden_m
    orden = 2 if formula.segunda else 1
    divisor = Fraction(1) if formula.segunda else Fraction(formula.divisor)
    for grado, error_esperado in [(m, Fraction(math.factorial(m)) / Fraction(formula.cota_denominador)),
                                  (m - 1, Fraction(0))]:
        aproximada = sum(Fraction(c) * Fraction(j) ** grado
                         for c, j in zip(formula.coeficientes, formula.desplazamientos)) / divisor
        # Derivada exacta en 0 de x^grado: 1 si grado = orden (y por 2 en la segunda), si no 0.
        exacta = Fraction(math.factorial(orden)) if grado == orden else Fraction(0)
        assert abs(aproximada - exacta) == error_esperado


def _peso_newton_cotes(n, k):
    """∫₀ⁿ Lₖ(x) dx con nodos 0, 1, …, n (h = 1), en fracciones (p. 6)."""
    coeficientes = [Fraction(1)]
    denominador = Fraction(1)
    for i in range(n + 1):
        if i == k:
            continue
        nuevo = [Fraction(0)] * (len(coeficientes) + 1)
        for grado, c in enumerate(coeficientes):
            nuevo[grado] -= c * i
            nuevo[grado + 1] += c
        coeficientes = nuevo
        denominador *= k - i
    return sum(c * Fraction(n) ** (g + 1) / (g + 1) for g, c in enumerate(coeficientes)) / denominador


@pytest.mark.parametrize('regla', di.REGLAS_SIMPLES)
def test_pesos_de_las_reglas_simples_salen_de_lagrange(regla):
    """factor·cᵢ (con h = 1) es la integral de la base de Lagrange: h/2·[1, 1],
    h/3·[1, 4, 1] y 3h/8·[1, 3, 3, 1] (diapositiva, pp. 22 y 23)."""
    n = di.N_SIMPLE[regla]
    numerador, denominador = di.FACTOR_SIMPLE[regla]
    for k in range(n + 1):
        peso = Fraction(numerador) / Fraction(denominador) * Fraction(di.COEFICIENTES_SIMPLES[regla][k])
        assert peso == _peso_newton_cotes(n, k)


# ---------------------------------------------------------------------------
# Derivación: grado de exactitud y orden observado
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('codigo, polinomio, derivada', [
    (di.FORMULA_2, '3*x - 1', '3'),
    (di.FORMULA_3_NO_CENTRADA, 'x*x - 3*x', '2*x - 3'),
    (di.FORMULA_3_CENTRADA, 'x*x - 3*x', '2*x - 3'),
    (di.FORMULA_5_NO_CENTRADA, 'x*x*x*x - 2*x*x*x + x', '4*x*x*x - 6*x*x + 1'),
    (di.FORMULA_5_CENTRADA, 'x*x*x*x - 2*x*x*x + x', '4*x*x*x - 6*x*x + 1'),
    (di.FORMULA_SEGUNDA, 'x*x*x + x*x', '6*x + 2'),
])
@pytest.mark.parametrize('h', [0.5, -0.5, 0.25])
def test_exactas_para_su_grado(codigo, polinomio, derivada, h):
    """Con un polinomio del grado de exactitud de la fórmula, en x0 = 1,5 y
    pasos que son potencias de 2 (todas las cuentas son exactas en
    binario), la aproximación es igual a la derivada exacta, con h > 0 y
    con h < 0."""
    resultado = correr(di.derivar_en_un_punto(codigo, 1.5, h, expresion=analizar(polinomio),
                                              exacta=analizar(derivada)))
    completo(resultado)
    assert resultado.verificaciones['aproximacion'] == resultado.verificaciones['exacta']
    assert resultado.verificaciones['error_absoluto'] == 0.0


@pytest.mark.parametrize('codigo, cociente', [
    (di.FORMULA_2, 2.0), (di.FORMULA_3_NO_CENTRADA, 4.0), (di.FORMULA_3_CENTRADA, 4.0),
    (di.FORMULA_5_NO_CENTRADA, 16.0), (di.FORMULA_5_CENTRADA, 16.0), (di.FORMULA_SEGUNDA, 4.0),
])
def test_orden_observado(codigo, cociente):
    """Con f = eˣ en 0,3 (todas sus derivadas son eˣ ≠ 0), dividir h por 2
    divide el error por ~2 (2 puntos, O(h)), ~4 (3 puntos y segunda, O(h²))
    o ~16 (5 puntos, O(h⁴)). Se pide el cociente dentro del 15 %."""
    errores = []
    for h in [0.1, 0.05]:
        resultado = correr(di.derivar_en_un_punto(codigo, 0.3, h, expresion=analizar('exp(x)'),
                                                  exacta=analizar('exp(x)')))
        completo(resultado)
        errores.append(resultado.verificaciones['error_absoluto'])
    assert abs(errores[0] / errores[1] / cociente - 1.0) < 0.15


def test_centradas_dan_lo_mismo_con_h_y_menos_h():
    """En las centradas y la segunda, h y −h dan la misma fórmula: los
    mismos bits."""
    for codigo in [di.FORMULA_3_CENTRADA, di.FORMULA_5_CENTRADA, di.FORMULA_SEGUNDA]:
        valores = []
        for h in [0.1, -0.1]:
            resultado = correr(di.derivar_en_un_punto(codigo, 0.7, h, expresion=analizar('sin(x)*exp(x)')))
            completo(resultado)
            valores.append(resultado.verificaciones['aproximacion'])
        assert valores[0] == valores[1]


def test_cota_cubre_el_error():
    """Con M la cota exacta de la derivada que pide cada fórmula (eˣ en
    [0, 1] tiene todas sus derivadas ≤ e), el error real no pasa la cota."""
    for formula in di.FORMULAS:
        h = 0.1 if not formula.centrada else 0.05
        x0 = 0.5
        resultado = correr(di.derivar_en_un_punto(formula.codigo, x0, h, expresion=analizar('exp(x)'),
                                                  exacta=analizar('exp(x)'), cota_m=math.e))
        completo(resultado)
        assert resultado.verificaciones['error_absoluto'] <= resultado.verificaciones['cota']


# ---------------------------------------------------------------------------
# Derivación: referencias del TP6
# ---------------------------------------------------------------------------

def test_tp6_ej1_dos_puntos_por_posicion():
    """TP6, hoja Ej1, la fórmula de 2 puntos por posición, bit a bit:
    Inciso A, C4:C6 (f, h = 0,1 de B1) y G4:G6 (g, h = 0,2 de F1); segundo
    bloque del Inciso B, D16:D18; y la cota (|h|/2)·M de F16:F18 con M de
    H15. El primer bloque del Inciso B (D10:E12 y M10:N12) está excluido.
    Las derivadas exactas cos x (C16:C18) y los errores
    E16:E18 dependen de cos, que no está obligado a redondear igual: se
    comparan a 1 ulp."""
    c = celdas(TP6, 'Ej1')
    x = [c['A4'], c['A5'], c['A6']]
    f = [c['B4'], c['B5'], c['B6']]
    resultado = correr(di.derivar_por_posicion(x, f, 2, h=c['B1'], exacta=analizar('cos(x)'), cota_m=c['H15']))
    completo(resultado)
    assert columna(resultado, di.COL_APROXIMADA) == [c['C4'], c['C5'], c['C6']]
    assert columna(resultado, di.COL_APROXIMADA) == [c['D16'], c['D17'], c['D18']]
    assert columna(resultado, di.COL_COTA) == [c['F16'], c['F17'], c['F18']]
    assert columna(resultado, di.COL_SENTIDO) == [di.SENTIDO_PROGRESIVA, di.SENTIDO_PROGRESIVA,
                                                 di.SENTIDO_REGRESIVA]
    for obtenido, esperado in zip(columna(resultado, di.COL_EXACTA), [c['C16'], c['C17'], c['C18']]):
        assert dentro_de_ulps(obtenido, esperado, 1)
    for obtenido, esperado in zip(columna(resultado, di.COL_ERROR_ABSOLUTO), [c['E16'], c['E17'], c['E18']]):
        assert abs(obtenido - esperado) <= 2.0 ** -52
    # g, con h = 0,2 (Inciso A, G4:G6).
    g = correr(di.derivar_por_posicion([c['E4'], c['E5'], c['E6']], [c['F4'], c['F5'], c['F6']], 2, h=c['F1']))
    completo(g)
    assert columna(g, di.COL_APROXIMADA) == [c['G4'], c['G5'], c['G6']]


def test_tp6_ej2_cinco_puntos_por_posicion():
    """TP6, hoja Ej 2: la de 5 puntos por posición (progresiva en las dos
    primeras filas, centrada en el medio y regresiva en las dos últimas),
    D6:D11 bit a bit con h = 0,1 (B3). La exacta tan²x + 1 (C6:C11) y los
    errores absoluto (F) y relativo (G, con signo en la planilla: se
    compara su valor absoluto) usan tan, que no está obligada a
    redondear igual: a pocos ulp."""
    c = celdas(TP6, 'Ej 2')
    x = [c['A' + str(k)] for k in range(6, 12)]
    f = [c['B' + str(k)] for k in range(6, 12)]
    resultado = correr(di.derivar_por_posicion(x, f, 5, h=c['B3'], exacta=analizar('tan(x)^2 + 1')))
    completo(resultado)
    assert columna(resultado, di.COL_APROXIMADA) == [c['D' + str(k)] for k in range(6, 12)]
    assert columna(resultado, di.COL_FORMULA) == [di.FORMULA_5_NO_CENTRADA] * 2 + [di.FORMULA_5_CENTRADA] * 2 + \
        [di.FORMULA_5_NO_CENTRADA] * 2
    assert columna(resultado, di.COL_SENTIDO)[4:] == [di.SENTIDO_REGRESIVA] * 2
    for k, fila in enumerate(range(6, 12)):
        assert dentro_de_ulps(columna(resultado, di.COL_EXACTA)[k], c['C' + str(fila)], 2)
        assert abs(columna(resultado, di.COL_ERROR_ABSOLUTO)[k] - c['F' + str(fila)]) <= 2.0 ** -50
        assert abs(columna(resultado, di.COL_ERROR_RELATIVO)[k] - abs(c['G' + str(fila)])) <= 2.0 ** -50
    # Las filas que usó cada fila (para el gráfico): la 2 usa de la 2 a la 6
    # y la 5 (regresiva), de la 1 a la 5.
    assert resultado.verificaciones['nodos_por_fila'][1] == [2, 3, 4, 5, 6]
    assert resultado.verificaciones['nodos_por_fila'][4] == [1, 2, 3, 4, 5]


def _tabla_ej3():
    """TP6, hoja Ej 3: x = 1,2; 1,29; 1,3; 1,31; 1,4 y sus f."""
    c = celdas(TP6, 'Ej 3')
    return c, [c['A' + str(k)] for k in range(4, 9)], [c['B' + str(k)] for k in range(4, 9)]


def test_tp6_ej3_centrada_en_un_punto():
    """TP6, hoja Ej 3: la centrada de 3 puntos en 1,3 da E10 =
    26,358999999999995 con h = 0,1 y E16 = 26,279999999999948 con h = 0,01
    (bit a bit). La exacta 3eˣ + sen x + 3x·eˣ (E22) y los errores
    I10 e I16 usan exp y sin: a pocos ulp."""
    c, x, f = _tabla_ej3()
    exacta = analizar('3*exp(x) + sin(x) + 3*x*exp(x)')
    for h, celda, celda_error in [(c['B10'], 'E10', 'I10'), (c['B16'], 'E16', 'I16')]:
        resultado = correr(di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 1.3, h, x=x, y=f, exacta=exacta))
        completo(resultado)
        assert resultado.verificaciones['aproximacion'] == c[celda]
        assert dentro_de_ulps(resultado.verificaciones['exacta'], c['E22'], 2)
        assert abs(resultado.verificaciones['error_absoluto'] - c[celda_error]) <= 2.0 ** -45
    assert c['E10'] == 26.358999999999995 and c['E16'] == 26.279999999999948


def test_tp6_ej3_extremo_derecho_con_h_negativo():
    """En el extremo derecho, 1,4, la no centrada de 3 puntos con
    h = −0,1 toma 1,4, 1,3 y 1,2 (1,4 − 0,1 = 1,2999999999999998, que la
    tolerancia encuentra como el 1,3 de la tabla) y da 30,022999999999982;
    la derivada exacta en 1,4 vale 30,182889491270114 (a pocos ulp)."""
    _, x, f = _tabla_ej3()
    resultado = correr(di.derivar_en_un_punto(di.FORMULA_3_NO_CENTRADA, 1.4, -0.1, x=x, y=f,
                                              exacta=analizar('3*exp(x) + sin(x) + 3*x*exp(x)')))
    completo(resultado)
    assert resultado.verificaciones['aproximacion'] == 30.022999999999982
    assert dentro_de_ulps(resultado.verificaciones['exacta'], 30.182889491270114, 4)
    # Filas en orden creciente de x: 1,2 (j = 2), 1,3 (j = 1) y 1,4 (j = 0).
    assert columna(resultado, di.COL_FILA) == [1, 3, 5]
    assert columna(resultado, di.COL_J) == [2, 1, 0]
    assert columna(resultado, di.COL_COEFICIENTE) == [-1.0, 4.0, -3.0]
    assert columna(resultado, di.COL_OBJETIVO)[1] == 1.2999999999999998


def test_por_posicion_igual_a_en_un_punto():
    """La fila del medio de la derivación por posición con 3 puntos es la
    centrada en ese punto con el mismo h (mismos bits)."""
    x = [0.0, 0.25, 0.5, 0.75, 1.0]
    f = [0.0, 0.31, 0.47, 0.52, 0.49]
    posicion = correr(di.derivar_por_posicion(x, f, 3))
    punto = correr(di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 0.5, 0.25, x=x, y=f))
    assert columna(posicion, di.COL_APROXIMADA)[2] == punto.verificaciones['aproximacion']
    # Y el h calculado de la tabla es (xₙ − x₀)/n.
    assert posicion.parametros['h'] == 0.25 and not posicion.parametros['h_escrita']


# ---------------------------------------------------------------------------
# Derivación: planilla privada B (referencias privadas)
# ---------------------------------------------------------------------------

@SIN_PRIVADA
def test_privada_b_hoja_3():
    """Planilla privada B, hoja 3, con la h de la planilla (B8): la no centrada de 5
    puntos en el primer nodo (C2), la centrada de 5 puntos (C4) y la derivada
    segunda (H4). La planilla multiplica por 1/(12h) y por 1/h² en lugar de
    dividir, lo que cambia el último bit: en C2, el motor (que divide)
    queda a exactamente 1 ulp de la planilla. Se comparan a 1 ulp, y C2 del
    motor, bit a bit con la división hecha acá aparte.
    Los valores salen del JSON privado: no se copian a este archivo."""
    c = celdas(os.path.join(PRIVADA, 'privada_b.json'), 'hoja 3')
    x = [c['A' + str(k)] for k in range(2, 7)]
    f = [c['B' + str(k)] for k in range(2, 7)]
    g = [c['G' + str(k)] for k in range(2, 7)]
    h = c['B8']
    casos = [(di.FORMULA_5_NO_CENTRADA, c['A2'], f, 'C2'), (di.FORMULA_5_CENTRADA, c['A4'], f, 'C4'),
             (di.FORMULA_SEGUNDA, c['F4'], g, 'H4')]
    for codigo, x0, valores, celda in casos:
        resultado = correr(di.derivar_en_un_punto(codigo, x0, h, x=x, y=valores))
        completo(resultado)
        assert dentro_de_ulps(resultado.verificaciones['aproximacion'], c[celda], 1), celda
    c2 = correr(di.derivar_en_un_punto(di.FORMULA_5_NO_CENTRADA, c['A2'], h, x=x, y=f))
    # La misma cuenta, de izquierda a derecha y dividiendo por 12h (diapositiva p. 20).
    a_mano = (-25.0 * f[0] + 48.0 * f[1] - 36.0 * f[2] + 16.0 * f[3] - 3.0 * f[4]) / (12.0 * h)
    assert c2.verificaciones['aproximacion'] == a_mano
    assert distancia_ulp(a_mano, c['C2']) == 1


def _formula_de_la_celda(ruta, hoja, ref):
    """El texto de la fórmula de una celda de un archivo de referencias."""
    with open(ruta, encoding='utf-8') as archivo:
        contenido = json.load(archivo)
    for h in contenido['hojas']:
        if h['nombre'] == hoja:
            for fila in h['filas']:
                for celda in fila['celdas'].values():
                    if celda['ref'] == ref:
                        return celda['formula']
    raise KeyError(ref)


@SIN_PRIVADA
def test_privada_c_hoja_6():
    """Planilla privada C, hoja 6: trapecio y Simpson compuestos con los n
    de la hoja (E16:E18) contra sus resultados (F16:F18 y H16:H18). La función sale de la fórmula de F8 y el
    intervalo de E8 y E12, leídos del JSON privado: no se copian a este
    archivo.
    Diferencias medidas: la planilla suma f₀ + 2f₁ + … + fₙ de izquierda a
    derecha, y no f(a) + 2Σ + f(b) como la p. 29, así que con los nodos
    acumulados de la planilla (P9 = P8 + $S$6) queda a lo sumo a 1 ulp; con
    los nodos de la diapositiva (xᵢ = a + i·h), además, los nodos interiores
    difieren en el último bit y queda a lo sumo a 4 ulp."""
    ruta = os.path.join(PRIVADA, 'privada_c.json')
    hoja = 'hoja 6'
    c = celdas(ruta, hoja)
    texto = _formula_de_la_celda(ruta, hoja, 'F8').replace('E8', 'x').replace('LN', 'ln')
    f = analizar(texto)
    for fila in [16, 17, 18]:
        n = int(c['E' + str(fila)])
        for regla, columna in [(di.REGLA_TRAPECIO_COMPUESTO, 'F'), (di.REGLA_SIMPSON_COMPUESTO, 'H')]:
            planilla = correr(di.integrar_expresion(regla, f, c['E8'], c['E12'], n, nodos=di.NODOS_PLANILLA))
            diapositiva = correr(di.integrar_expresion(regla, f, c['E8'], c['E12'], n))
            completo(planilla)
            esperado = c[columna + str(fila)]
            assert dentro_de_ulps(planilla.verificaciones['resultado'], esperado, 1), (regla, n)
            assert dentro_de_ulps(diapositiva.verificaciones['resultado'], esperado, 4), (regla, n)


# ---------------------------------------------------------------------------
# Derivación: casos que tienen que fallar
# ---------------------------------------------------------------------------

def test_tp6_ej3_h_sin_resolucion():
    """Con la tabla del TP6 Ej. 3, la centrada en 1,3 con
    h = 10⁻¹⁵ encontraría el 1,3 de la tabla para x + h y para x − h y daría
    0; con c = 10⁻³, h = 10⁻¹⁵ y 3·10⁻¹⁵ quedan fuera de rango, antes de
    buscar (nunca a la vez que "datos insuficientes")."""
    _, x, f = _tabla_ej3()
    for h in [1e-15, 3e-15, -1e-15]:
        resultado = correr(di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 1.3, h, x=x, y=f))
        datos_error = error_de(resultado, r.FUERA_DE_RANGO, di.VARIANTE_FUERA_DE_RANGO)
        assert datos_error['causa'] == di.CAUSA_H_SIN_RESOLUCION
        assert datos_error['maximo'] == 1.4


def test_marcas_unix_sin_resolucion():
    """Datos en t₀, t₀ + 4 µs, t₀ + 9 µs, t₀ + 1 y t₀ + 2, con
    t₀ = 1,7·10⁹ y f = 1000·(t − t₀). La de 2 puntos en t₀ con h = 3·10⁻⁶
    tomaría t₀ + 4 µs como t₀ + h y daría 1351,04: es fuera de rango (el
    menor |h| aceptado es unos 1,5 ms). Con h = 1 da 1000."""
    t0 = 1.7e9
    t = [t0, t0 + 4e-6, t0 + 9e-6, t0 + 1.0, t0 + 2.0]
    f = [1000.0 * (ti - t0) for ti in t]
    malo = correr(di.derivar_en_un_punto(di.FORMULA_2, t0, 3e-6, x=t, y=f))
    datos_error = error_de(malo, r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_H_SIN_RESOLUCION
    assert 1.5e-3 < datos_error['minimo'] < 1.52e-3
    bueno = correr(di.derivar_en_un_punto(di.FORMULA_2, t0, 1.0, x=t, y=f))
    completo(bueno)
    assert bueno.verificaciones['aproximacion'] == 1000.0


def test_h_cero_y_m_negativa():
    """h = 0 no define ninguna fórmula; M < 0 no es una cota."""
    _, x, f = _tabla_ej3()
    datos_error = error_de(correr(di.derivar_en_un_punto(di.FORMULA_2, 1.3, 0.0, x=x, y=f)), r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_H_CERO
    datos_error = error_de(correr(di.derivar_en_un_punto(di.FORMULA_2, 1.3, 0.1, x=x, y=f, cota_m=-1.0)),
                           r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_M_NEGATIVA


def test_punto_que_falta_es_datos_insuficientes():
    """La no centrada de 5 puntos en 1,2 con h = 0,1 pide 1,2 … 1,6, y la
    tabla del TP6 Ej. 3 termina en 1,4: faltan 1,5 y 1,6 (con los valores
    que se buscaron)."""
    _, x, f = _tabla_ej3()
    resultado = correr(di.derivar_en_un_punto(di.FORMULA_5_NO_CENTRADA, 1.2, 0.1, x=x, y=f))
    datos_error = error_de(resultado, r.DATOS_INSUFICIENTES, di.VARIANTE_DATOS)
    assert datos_error['cantidad'] == 2
    assert [round(v, 12) for v in datos_error['faltan']] == [1.5, 1.6]


def test_punto_ambiguo():
    """Si dos filas caen dentro de la tolerancia de x0 + j·h, es "punto
    ambiguo" con las dos filas: el sitio no elige."""
    x = [1.0, 1.1, 1.2, 1.2000000000000002, 1.3]
    f = [1.0, 2.0, 3.0, 3.5, 4.0]
    resultado = correr(di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 1.1, 0.1, x=x, y=f))
    datos_error = error_de(resultado, r.PUNTO_AMBIGUO)
    assert datos_error['filas'] == [3, 4]


def test_por_posicion_casos_que_fallan():
    """Celdas vacías, menos filas que las que pide la fórmula (con 5 puntos
    hacen falta 6), abscisas desordenadas o repetidas, h escrita ≤ 0, paso
    no constante (con la fila) y x sin resolución para el paso."""
    x = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    f = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    datos_error = error_de(correr(di.derivar_por_posicion(x, [1.0, None, 3.0, 4.0, 5.0, 6.0], 3)), r.CELDAS_VACIAS)
    assert datos_error['celdas'] == [[2, 2]]
    datos_error = error_de(correr(di.derivar_por_posicion(x[:5], f[:5], 5)), r.DATOS_INSUFICIENTES)
    assert datos_error['necesarias'] == 6 and datos_error['cantidad'] == 5
    error_de(correr(di.derivar_por_posicion(x[:2], f[:2], 3)), r.DATOS_INSUFICIENTES)
    datos_error = error_de(correr(di.derivar_por_posicion([0.0, 0.2, 0.1, 0.3], f[:4], 2)),
                           r.ABSCISAS_DESORDENADAS, di.VARIANTE_ORDEN)
    assert datos_error['filas'] == [2, 3]
    error_de(correr(di.derivar_por_posicion([0.0, 0.1, 0.1, 0.3], f[:4], 2)), r.ABSCISAS_DESORDENADAS)
    for h in [0.0, -0.1]:
        datos_error = error_de(correr(di.derivar_por_posicion(x, f, 3, h=h)), r.FUERA_DE_RANGO)
        assert datos_error['causa'] == di.CAUSA_H_NO_POSITIVO
    # Una x corrida: el paso de la fila 4 no es 0,1.
    datos_error = error_de(correr(di.derivar_por_posicion([0.0, 0.1, 0.2, 0.31, 0.4, 0.5], f, 3)),
                           r.PASO_NO_CONSTANTE)
    assert datos_error['causa'] == di.CAUSA_PASO_DISTINTO and datos_error['fila'] == 4
    # La h escrita no coincide con la de la tabla.
    datos_error = error_de(correr(di.derivar_por_posicion(x, f, 3, h=0.2)), r.PASO_NO_CONSTANTE)
    assert datos_error['fila'] == 2
    # Marcas Unix con paso de 1 µs: sin resolución.
    t0 = 1.7e9
    datos_error = error_de(correr(di.derivar_por_posicion([t0, t0 + 1e-6, t0 + 2e-6], f[:3], 2)),
                           r.PASO_NO_CONSTANTE)
    assert datos_error['causa'] == di.CAUSA_PASO_SIN_RESOLUCION


def test_paso_dentro_de_la_tolerancia():
    """1,3 + 0,1 no es el 1,4 tipeado, pero el paso de 0,1 se acepta: la
    tolerancia del paso cubre la representación de las x."""
    x = [1.2, 1.3, 1.4, 1.5]
    resultado = correr(di.derivar_por_posicion(x, [1.0, 2.0, 4.0, 8.0], 2, h=0.1))
    completo(resultado)


def test_reinicio_de_contador_se_avisa():
    """Un contador que baja (posible reinicio): se calcula igual y se
    avisa en qué fila, sin corregir nada."""
    t = [0.0, 60.0, 120.0, 180.0, 240.0]
    contador = [100.0, 400.0, 700.0, 50.0, 350.0]
    resultado = correr(di.derivar_por_posicion(t, contador, 2, contador=True, nombre='bytes'))
    completo(resultado)
    assert len(resultado.advertencias) == 1
    aviso = resultado.advertencias[0]
    assert aviso.codigo == r.REINICIO_CONTADOR and aviso.datos['filas'] == [4]
    # La tasa del tramo con el reinicio sale negativa: el aviso explica por qué.
    assert columna(resultado, di.COL_APROXIMADA)[2] == -650.0 / 60.0


def test_dominio_de_la_expresion_corta():
    """√x con nodos negativos: el intérprete corta con "fuera del dominio"
    (no se rellena nada)."""
    resultado = correr(di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 0.0, 0.1, expresion=analizar('sqrt(x)')))
    assert resultado.error_validacion is None
    assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO


def test_desborde_corta():
    """Valores enormes que hacen desbordar la suma de la fórmula cortan con
    "desbordamiento o resultado no numérico" (variante pedida para el
    registro)."""
    x = [0.0, 1.0, 2.0]
    f = [-1.7e308, 1.7e308, -1.7e308]
    resultado = correr(di.derivar_por_posicion(x, f, 3))
    assert resultado.motivo_corte.codigo == r.DESBORDAMIENTO
    assert resultado.motivo_corte.variante == di.VARIANTE_DESBORDAMIENTO


def test_errores_de_uso():
    """Lo que la página no puede mandar es un error de programación."""
    with pytest.raises(ErrorDeUso):
        correr(di.derivar_por_posicion([0.0, 1.0], [0.0, 1.0], 4))
    with pytest.raises(ErrorDeUso):
        correr(di.derivar_en_un_punto('otra', 0.0, 0.1, expresion=analizar('x')))
    with pytest.raises(ErrorDeUso):
        correr(di.derivar_en_un_punto(di.FORMULA_2, 0.0, 0.1, x=[0.0], y=[0.0], expresion=analizar('x')))
    with pytest.raises(ErrorDeUso):
        correr(di.integrar_expresion('Boole', analizar('x'), 0.0, 1.0, 4))


# ---------------------------------------------------------------------------
# Integración: referencias del TP6 Ej. 4
# ---------------------------------------------------------------------------

# Hojas del TP6 Ej. 4 con su integrando (como lo escribe la planilla).
HOJAS_EJ4 = [
    ('Ej 4 a', 'exp(3*x)*sin(2*x)'),
    ('Ej 4 b', 'x^2*ln(x)'),
    ('Ej 4 c', 'x^4'),
    ('Ej 4 d', 'x*sin(x)'),
    ('Ej 4 e', '(2*x)/(x^2 - 4)'),
    ('Ej 4 f', '2/(x^2 - 4)'),
]

# Bloques de las reglas cerradas: (regla, celda de n, primera fila de los
# nodos, celda del resultado). Las hojas tienen además Boole y las
# abiertas, que quedan para después.
BLOQUES_EJ4 = [
    (di.REGLA_TRAPECIO, 'B14', 16, 'F14'),
    (di.REGLA_SIMPSON, 'B20', 22, 'F20'),
    (di.REGLA_SIMPSON_38, 'B27', 29, 'F27'),
]


@pytest.mark.parametrize('hoja, integrando', HOJAS_EJ4)
def test_tp6_ej4_reglas_simples_con_los_datos(hoja, integrando):
    """TP6 Ej. 4 (hojas a–f): el trapecio (F14), Simpson 1/3 (F20) y
    Simpson 3/8 (F27), bit a bit, aplicados a los f(xᵢ) de la planilla
    (columna D) con h = (b − a)/n como B15, B21 y B28: la tabla lleva los
    nodos con xₙ = b (B8), así el h de la tabla es el de la planilla."""
    c = celdas(TP6, hoja)
    a, b = c['B7'], c['B8']
    for regla, celda_n, primera, celda_resultado in BLOQUES_EJ4:
        n = int(c[celda_n])
        nodos = [c['B' + str(primera + i)] for i in range(n)] + [b]
        fx = [c['D' + str(primera + i)] for i in range(n + 1)]
        resultado = correr(di.integrar_tabla(regla, nodos, fx))
        completo(resultado)
        assert resultado.parametros['h'] == (b - a) / n
        assert resultado.verificaciones['resultado'] == c[celda_resultado], (hoja, regla)
        # La regla simple es un solo tramo, con el mismo valor.
        assert resultado.verificaciones['tramos'] == [[0, n, c[celda_resultado], c[celda_resultado]]]


@pytest.mark.parametrize('hoja, integrando', HOJAS_EJ4)
def test_tp6_ej4_reglas_simples_con_la_expresion(hoja, integrando):
    """TP6 Ej. 4 con la expresión y los nodos acumulados del modo planilla
    (xᵢ₊₁ = xᵢ + h): los nodos (columna B) dan bit a bit, y los
    f(xᵢ) (columna D) y los resultados, que dependen de exp, sin, ln y de
    la potencia, a pocos ulp."""
    c = celdas(TP6, hoja)
    a, b = c['B7'], c['B8']
    for regla, celda_n, primera, celda_resultado in BLOQUES_EJ4:
        n = int(c[celda_n])
        resultado = correr(di.integrar_expresion(regla, analizar(integrando), a, b, n, nodos=di.NODOS_PLANILLA))
        completo(resultado)
        assert columna(resultado, di.COL_XI) == [c['B' + str(primera + i)] for i in range(n + 1)]
        for obtenido, esperado in zip(columna(resultado, di.COL_FXI), [c['D' + str(primera + i)]
                                                                       for i in range(n + 1)]):
            assert dentro_de_ulps(obtenido, esperado, 4), (hoja, regla)
        assert dentro_de_ulps(resultado.verificaciones['resultado'], c[celda_resultado], 8), (hoja, regla)


def test_tp6_ej4f_nodos_de_la_diapositiva():
    """En "Ej 4 f", Simpson 3/8 da F27 =
    −0,55053615196078431 con los nodos acumulados y −0,5505361519607844 con
    a + j·h. Y el error contra la integral exacta −½·ln 3 (se compara con el
    valor analítico, no con F15, que está tipeado con 4,7·10⁻¹² de error
    relativo)."""
    c = celdas(TP6, 'Ej 4 f')
    f = analizar('2/(x^2 - 4)')
    planilla = correr(di.integrar_expresion(di.REGLA_SIMPSON_38, f, 1.0, 1.6, nodos=di.NODOS_PLANILLA))
    diapositiva = correr(di.integrar_expresion(di.REGLA_SIMPSON_38, f, 1.0, 1.6,
                                               exacto=analizar('-ln(3)/2', ())))
    assert dentro_de_ulps(planilla.verificaciones['resultado'], c['F27'], 2)
    assert dentro_de_ulps(diapositiva.verificaciones['resultado'], -0.5505361519607844, 2)
    assert planilla.verificaciones['resultado'] != diapositiva.verificaciones['resultado']
    exacto = -0.5 * math.log(3.0)
    assert dentro_de_ulps(diapositiva.verificaciones['exacto'], exacto, 1)
    assert abs(diapositiva.verificaciones['error_absoluto'] - abs(exacto - diapositiva.verificaciones['resultado'])) \
        <= 2.0 ** -52


def test_tp6_ej5_relacion_entre_reglas():
    """TP6 Ej. 5 a), sin integrando: en [0, 2], T = f(0) + f(2) = 4 y
    S = (f(0) + 4f(1) + f(2))/3 = 2 dan f(1) = 1/2. Con f(0) = 1, f(1) = 1/2
    y f(2) = 3, el motor da T = 4 y S = 2."""
    x = [0.0, 2.0]
    trapecio = correr(di.integrar_tabla(di.REGLA_TRAPECIO, x, [1.0, 3.0]))
    simpson = correr(di.integrar_tabla(di.REGLA_SIMPSON, [0.0, 1.0, 2.0], [1.0, 0.5, 3.0]))
    assert trapecio.verificaciones['resultado'] == 4.0
    assert simpson.verificaciones['resultado'] == 2.0


# ---------------------------------------------------------------------------
# Integración: compuestas
# ---------------------------------------------------------------------------

def _compuesta_exacta(regla, h, fx):
    """La regla compuesta en fracciones exactas, a partir de los mismos
    doubles (implementación independiente: sin redondeo ni orden de suma)."""
    n = len(fx) - 1
    if regla == di.REGLA_TRAPECIO_COMPUESTO:
        pesos = [1] + [2] * (n - 1) + [1]
        return Fraction(h) / 2 * sum(p * Fraction(v) for p, v in zip(pesos, fx))
    pesos = [1] + [4 if i % 2 == 1 else 2 for i in range(1, n)] + [1]
    return Fraction(h) / 3 * sum(p * Fraction(v) for p, v in zip(pesos, fx))


@pytest.mark.parametrize('regla', di.REGLAS_COMPUESTAS)
@pytest.mark.parametrize('n', [2, 4, 10, 64])
def test_compuestas_contra_fracciones(regla, n):
    """El trapecio y Simpson compuestos, con los mismos f(xᵢ), difieren de
    la misma cuenta en fracciones exactas en menos de 4·n·u relativo (el
    redondeo de la suma)."""
    resultado = correr(di.integrar_expresion(regla, analizar('exp(-x)*cos(3*x) + 2'), 0.0, 2.0, n))
    completo(resultado)
    exacta = _compuesta_exacta(regla, resultado.verificaciones['h'], columna(resultado, di.COL_FXI))
    diferencia = abs(Fraction(resultado.verificaciones['resultado']) - exacta)
    assert diferencia <= Fraction(4 * n) * Fraction(2.0 ** -53) * abs(exacta)


def test_compuestas_con_n_minimo_son_las_simples():
    """El trapecio compuesto con n = 1 y Simpson compuesto con n = 2 dan los
    mismos bits que las reglas simples (la agrupación de la p. 29 se
    reduce a la de las pp. 22 y 23)."""
    f = analizar('exp(3*x)*sin(2*x)')
    a, b = 0.0, math.pi / 4
    for simple, compuesta, n in [(di.REGLA_TRAPECIO, di.REGLA_TRAPECIO_COMPUESTO, 1),
                                 (di.REGLA_SIMPSON, di.REGLA_SIMPSON_COMPUESTO, 2)]:
        uno = correr(di.integrar_expresion(simple, f, a, b))
        otro = correr(di.integrar_expresion(compuesta, f, a, b, n))
        assert uno.verificaciones['resultado'] == otro.verificaciones['resultado']


def test_compuestas_tabla_y_coeficientes():
    """Simpson compuesto con n = 4: coeficientes 1, 4, 2, 4, 1, las sumas
    de pares e impares y dos parábolas en los tramos; el trapecio compuesto,
    1, 2, 2, 2, 1 y cuatro trapecios. La suma de los tramos se acerca al
    resultado (puede diferir en el último bit)."""
    x = [0.0, 0.5, 1.0, 1.5, 2.0]
    fx = [1.0, 3.0, 2.0, 5.0, 4.0]
    simpson = correr(di.integrar_tabla(di.REGLA_SIMPSON_COMPUESTO, x, fx))
    completo(simpson)
    assert columna(simpson, di.COL_COEFICIENTE) == [1.0, 4.0, 2.0, 4.0, 1.0]
    assert simpson.verificaciones['suma_pares'] == 2.0
    assert simpson.verificaciones['suma_impares'] == 8.0
    assert simpson.verificaciones['corchete'] == 1.0 + 4.0 + 32.0 + 4.0
    assert [t[:2] for t in simpson.verificaciones['tramos']] == [[0, 2], [2, 4]]
    assert simpson.verificaciones['tramos'][-1][3] == simpson.verificaciones['resultado']
    trapecio = correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, x, fx))
    assert columna(trapecio, di.COL_COEFICIENTE) == [1.0, 2.0, 2.0, 2.0, 1.0]
    assert trapecio.verificaciones['suma_interiores'] == 10.0
    assert trapecio.verificaciones['resultado'] == 0.25 * (1.0 + 20.0 + 4.0)
    assert len(trapecio.verificaciones['tramos']) == 4


@pytest.mark.parametrize('regla, grado', [(di.REGLA_TRAPECIO, 1), (di.REGLA_SIMPSON, 3),
                                          (di.REGLA_SIMPSON_38, 3)])
def test_grado_de_precision(regla, grado):
    """El trapecio es exacto hasta grado 1 y Simpson 1/3 y 3/8 hasta grado 3
    (diapositiva, p. 21); con el grado siguiente hay error. En [0, 3], con
    potencias escritas como productos (exactas)."""
    monomios = ['1', 'x', 'x*x', 'x*x*x', 'x*x*x*x']
    for k in range(grado + 2):
        exacto = Fraction(3) ** (k + 1) / (k + 1)
        resultado = correr(di.integrar_expresion(regla, analizar(monomios[k]), 0.0, 3.0))
        diferencia = abs(Fraction(resultado.verificaciones['resultado']) - exacto)
        if k <= grado:
            assert diferencia <= Fraction(2.0 ** -48) * abs(exacto), (regla, k)
        else:
            assert diferencia > Fraction(1, 100), (regla, k)


def _errores_compuesta(regla, texto, a, b, exacto, ns):
    """Errores absolutos de la regla compuesta para cada n."""
    errores = []
    for n in ns:
        resultado = correr(di.integrar_expresion(regla, analizar(texto), a, b, n))
        completo(resultado)
        errores.append(abs(resultado.verificaciones['resultado'] - exacto))
    return errores


def test_orden_observado_compuestas():
    """Al dividir h por 2, el error se divide por ~4 en el
    trapecio compuesto y por ~16 en Simpson compuesto, con eˣ en [0, 1]
    (f'(0) ≠ f'(1) y f'''(0) ≠ f'''(1)). Y las excepciones verificadas:
    x²(1 − x)² tiene f'(0) = f'(1) y el cociente del trapecio da 16;
    eˣ + c·x⁴ con c = (1 − e)/24 tiene f'''(0) = f'''(1) y el de Simpson da
    64."""
    e = math.e
    trapecio = _errores_compuesta(di.REGLA_TRAPECIO_COMPUESTO, 'exp(x)', 0.0, 1.0, e - 1.0, [8, 16])
    simpson = _errores_compuesta(di.REGLA_SIMPSON_COMPUESTO, 'exp(x)', 0.0, 1.0, e - 1.0, [8, 16])
    assert abs(trapecio[0] / trapecio[1] - 4.0) < 0.05
    assert abs(simpson[0] / simpson[1] - 16.0) < 0.2
    especial = _errores_compuesta(di.REGLA_TRAPECIO_COMPUESTO, 'x*x*(1 - x)*(1 - x)', 0.0, 1.0, 1.0 / 30.0, [8, 16])
    assert abs(especial[0] / especial[1] - 16.0) < 0.5
    c = (1.0 - e) / 24.0
    texto = 'exp(x) + ' + repr(c) + '*x*x*x*x'
    exacto = (e - 1.0) + c / 5.0
    especial = _errores_compuesta(di.REGLA_SIMPSON_COMPUESTO, texto, 0.0, 1.0, exacto, [4, 8])
    assert abs(especial[0] / especial[1] - 64.0) < 2.0


def test_curiosidad_periodica():
    """Con 1/(2 + cos x) en [0, 2π] el trapecio da errores de 0,56;
    0,038; 1,9·10⁻⁴ y 5,1·10⁻⁹ con n = 2, 4, 8 y 16, y del orden del
    redondeo con n = 32 (la integral es 2π/√3)."""
    exacto = 2.0 * math.pi / math.sqrt(3.0)
    errores = _errores_compuesta(di.REGLA_TRAPECIO_COMPUESTO, '1/(2 + cos(x))', 0.0, 2.0 * math.pi, exacto,
                                 [2, 4, 8, 16, 32])
    for obtenido, esperado in zip(errores[:4], [0.56, 0.038, 1.9e-4, 5.1e-9]):
        assert abs(obtenido / esperado - 1.0) < 0.06
    assert errores[4] < 1e-14


def test_trapecio_por_tramos():
    """Paso desigual: el trapecio en cada tramo es exacto para datos que
    son lineales por tramos, y con paso constante coincide con el trapecio
    compuesto (salvo el redondeo de la suma)."""
    x = [0.0, 1.0, 1.5, 4.0]
    y = [0.0, 2.0, 2.0, 7.0]
    resultado = correr(di.trapecio_por_tramos(x, y, exacto=analizar('1 + 1 + 11.25', ())))
    completo(resultado)
    assert resultado.verificaciones['resultado'] == 13.25
    assert resultado.verificaciones['error_absoluto'] == 0.0
    assert columna(resultado, di.COL_ANCHO) == [1.0, 0.5, 2.5, None]
    assert columna(resultado, di.COL_ACUMULADA) == [1.0, 2.0, 13.25, None]
    uniforme = [0.0, 0.25, 0.5, 0.75, 1.0]
    valores = [math.exp(v) for v in uniforme]
    tramos = correr(di.trapecio_por_tramos(uniforme, valores))
    compuesto = correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, uniforme, valores))
    assert dentro_de_ulps(tramos.verificaciones['resultado'], compuesto.verificaciones['resultado'], 4)


# ---------------------------------------------------------------------------
# Integración: casos que tienen que fallar
# ---------------------------------------------------------------------------

def test_integrar_expresion_casos_que_fallan():
    """a ≥ b; n distinto del de la regla simple; n < 1 o n impar en Simpson
    compuesto ("tenés 7 subintervalos"); n mayor que el tope; h sin
    resolución para las x."""
    f = analizar('x')
    for a, b in [(1.0, 1.0), (2.0, 1.0)]:
        datos_error = error_de(correr(di.integrar_expresion(di.REGLA_TRAPECIO, f, a, b)), r.FUERA_DE_RANGO)
        assert datos_error['causa'] == di.CAUSA_A_NO_MENOR_QUE_B
    datos_error = error_de(correr(di.integrar_expresion(di.REGLA_SIMPSON, f, 0.0, 1.0, 4)), r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_N_REGLA and datos_error['exacto'] == 2
    datos_error = error_de(correr(di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 0.0, 1.0, 0)),
                           r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_N_REGLA and datos_error['minimo'] == 1
    datos_error = error_de(correr(di.integrar_expresion(di.REGLA_SIMPSON_COMPUESTO, f, 0.0, 1.0, 7)), r.N_IMPAR)
    assert datos_error['n'] == 7
    datos_error = error_de(correr(di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 0.0, 1.0, di.MAX_N + 1)),
                           r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_N_TOPE
    datos_error = error_de(correr(di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 1.7e9, 1.7e9 + 1e-5, 100)),
                           r.FUERA_DE_RANGO)
    assert datos_error['causa'] == di.CAUSA_H_SIN_RESOLUCION


def test_integrar_dominio_corta_con_las_filas_hechas():
    """ln x en [0, 1]: f(0) no está definida; corta con "fuera del
    dominio" en el primer nodo, sin resultado. Con [1, 2] y un exacto que
    no se puede evaluar (ln de −1), corta antes de calcular."""
    resultado = correr(di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, analizar('ln(x)'), 0.0, 1.0, 4))
    assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO
    assert resultado.filas == [] and 'resultado' not in resultado.verificaciones
    resultado = correr(di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, analizar('1/(x - 0.75)'), 0.0, 1.0, 4))
    assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO
    assert columna(resultado, di.COL_XI) == [0.0, 0.25, 0.5]
    resultado = correr(di.integrar_expresion(di.REGLA_TRAPECIO, analizar('x'), 1.0, 2.0,
                                             exacto=analizar('ln(-1)', ())))
    assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO


def test_integrar_tabla_casos_que_fallan():
    """Celdas vacías, una sola fila, n impar en Simpson compuesto, abscisas
    desordenadas y paso no constante; con paso desigual sí se puede usar el
    trapecio por tramos (3.5: se ofrece lo que sí aplica)."""
    error_de(correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, [0.0, 1.0], [1.0, None])), r.CELDAS_VACIAS)
    error_de(correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, [0.0], [1.0])), r.FUERA_DE_RANGO)
    datos_error = error_de(correr(di.integrar_tabla(di.REGLA_SIMPSON_COMPUESTO, [0.0, 1.0, 2.0, 3.0],
                                                    [1.0, 2.0, 3.0, 4.0])), r.N_IMPAR)
    assert datos_error['n'] == 3
    error_de(correr(di.integrar_tabla(di.REGLA_SIMPSON, [0.0, 1.0, 2.0, 3.0], [1.0, 2.0, 3.0, 4.0])),
             r.FUERA_DE_RANGO)
    error_de(correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, [0.0, 2.0, 1.0], [1.0, 2.0, 3.0])),
             r.ABSCISAS_DESORDENADAS)
    desigual = [0.0, 1.0, 1.5, 4.0]
    valores = [0.0, 2.0, 2.0, 7.0]
    datos_error = error_de(correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, desigual, valores)),
                           r.PASO_NO_CONSTANTE)
    assert datos_error['causa'] == di.CAUSA_PASO_DISTINTO and datos_error['fila'] == 2
    completo(correr(di.trapecio_por_tramos(desigual, valores)))
    error_de(correr(di.trapecio_por_tramos([0.0], [1.0])), r.FUERA_DE_RANGO)
    error_de(correr(di.trapecio_por_tramos([0.0, 0.0], [1.0, 2.0])), r.ABSCISAS_DESORDENADAS)


def test_integrar_desborde_corta():
    """Valores que hacen desbordar la suma cortan con "desbordamiento"."""
    resultado = correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, [0.0, 1.0, 2.0], [1.7e308, 1.7e308, 1.7e308]))
    assert resultado.motivo_corte.codigo == r.DESBORDAMIENTO
    assert resultado.motivo_corte.variante == di.VARIANTE_DESBORDAMIENTO


# ---------------------------------------------------------------------------
# El problema de Sistemas
# ---------------------------------------------------------------------------

# Datos del problema (valores ilustrativos): t en segundos desde las 02:00,
# el contador de bytes enviados en MB (10⁶ bytes) y la velocidad que
# registra el programa de copias, en MB/s.
T = [300.0 * k for k in range(13)]
CONTADOR = [5130482.117, 5131185.219, 5132910.121, 5135254.776, 5137975.330, 5140923.878, 5144010.712,
            5147181.420, 5150403.000, 5153655.436, 5156926.587, 5160209.090, 5163498.477]
VELOCIDAD = [0.000, 4.328, 6.953, 8.546, 9.511, 10.097, 10.452, 10.668, 10.799, 10.878, 10.926, 10.955, 10.973]
# El modelo con el que se armaron los datos: r(t) = 11·(1 − e^(−t/600)) MB/s.
TASA_EXACTA = '11*(1 - exp(-t/600))'
VOLUMEN_EXACTO = '11*(3600 - 600*(1 - exp(-6)))'


def _modelo_decimal(t):
    """r(t) del modelo con 40 cifras (decimal), como referencia de las
    tasas exactas."""
    with localcontext() as contexto:
        contexto.prec = 40
        return Decimal(11) * (1 - (-(Decimal(t) / Decimal(600))).exp())


def test_problema_datos_salen_del_modelo():
    """Los datos del problema son el modelo redondeado a 3 decimales (1 kB y
    1 kB/s): C(t) = C₀ + 11·(t − 600·(1 − e^(−t/600))) con C₀ = 5130482,117 y
    r(t) = 11·(1 − e^(−t/600))."""
    with localcontext() as contexto:
        contexto.prec = 40
        for t, c, v in zip(T, CONTADOR, VELOCIDAD):
            dt = Decimal(t)
            modelo_c = Decimal('5130482.117') + 11 * (dt - 600 * (1 - (-(dt / 600)).exp()))
            assert Decimal(repr(c)) == modelo_c.quantize(Decimal('0.001'))
            assert Decimal(repr(v)) == _modelo_decimal(t).quantize(Decimal('0.001'))


def test_problema_tasa_desde_el_contador():
    """Derivación por posición del contador (h = 300 s): los errores máximos
    contra la tasa exacta del modelo son los esperados, todos en t = 0:
    2,3437 MB/s con 2 puntos, 0,6407 MB/s con 3 puntos y 0,0621 MB/s con 5
    puntos; y en t = 1800 s la centrada de 5 puntos da 10,4535 MB/s (exacta
    10,4523). Esa aproximación se compara además con la misma fórmula en
    fracciones exactas, y las exactas del motor, con el modelo en decimal."""
    tasa = analizar(TASA_EXACTA, ('t',))
    maximos = {}
    for puntos in [2, 3, 5]:
        resultado = correr(di.derivar_por_posicion(T, CONTADOR, puntos, h=300.0, exacta=tasa, contador=True))
        completo(resultado)
        assert resultado.advertencias == []
        errores = columna(resultado, di.COL_ERROR_ABSOLUTO)
        maximos[puntos] = max(errores)
        assert errores.index(maximos[puntos]) == 0
        # En t = 0 la tasa exacta es 0: no hay error relativo.
        assert columna(resultado, di.COL_ERROR_RELATIVO)[0] is None
        # La exacta del motor contra el modelo con 40 cifras.
        for t, exacta in zip(T, columna(resultado, di.COL_EXACTA)):
            assert abs(Decimal(exacta) - _modelo_decimal(t)) < Decimal('1e-14')
        if puntos == 5:
            fila_1800 = resultado.filas[6]
            assert abs(fila_1800[5] - 10.453518) < 1e-6
            # Independiente: la centrada de 5 puntos en fracciones exactas.
            exacta = (Fraction(CONTADOR[4]) - 8 * Fraction(CONTADOR[5]) + 8 * Fraction(CONTADOR[7])
                      - Fraction(CONTADOR[8])) / (12 * Fraction(300))
            assert abs(Fraction(fila_1800[5]) - exacta) < Fraction(1, 10 ** 9)
    assert abs(maximos[2] - 2.343673) < 1e-6
    assert abs(maximos[3] - 0.640673) < 1e-6
    assert abs(maximos[5] - 0.062127) < 1e-6


def test_problema_alarma_del_80_por_ciento():
    """En t = 1500 s (02:25) la tasa exacta ya pasó los 10 MB/s (80 % del
    enlace): 10,0971. La diferencia regresiva de 2 puntos, la que calculan
    las herramientas de monitoreo con las dos últimas lecturas, da 9,8285 y
    no la detecta; la progresiva da 10,2894, y las centradas de 3 y 5 puntos
    10,0590 y 10,0990. Con h = 600 s la centrada de 3 puntos empeora: 9,9389."""
    tasa = analizar(TASA_EXACTA, ('t',))
    esperados = [(di.FORMULA_2, -300.0, 9.828493), (di.FORMULA_2, 300.0, 10.289447),
                 (di.FORMULA_3_CENTRADA, 300.0, 10.058970), (di.FORMULA_5_CENTRADA, 300.0, 10.099003),
                 (di.FORMULA_3_CENTRADA, 600.0, 9.938870)]
    for codigo, h, esperado in esperados:
        resultado = correr(di.derivar_en_un_punto(codigo, 1500.0, h, x=T, y=CONTADOR, exacta=tasa))
        completo(resultado)
        assert abs(resultado.verificaciones['aproximacion'] - esperado) < 1e-6, (codigo, h)
        assert abs(resultado.verificaciones['exacta'] - 10.097065) < 1e-6


def test_problema_volumen_desde_la_velocidad():
    """Volumen de la copia en [0, 3600] s: el exacto del modelo es
    33016,36 MB; el trapecio compuesto (n = 12) da 32879,85 MB (se queda
    corto en 136,51 MB: la curva es cóncava) y Simpson compuesto 33014,30 MB
    (2,06 MB, casi todo de truncamiento: ver la prueba que sigue). Las reglas
    simples sobre toda la ventana quedan muy lejos: 19751,4 MB el trapecio
    y 31668,6 MB Simpson con t = 0, 1800 y 3600. Cada resultado contra la
    misma cuenta en fracciones, y el volumen exacto contra decimal."""
    exacto = analizar(VOLUMEN_EXACTO, ())
    trapecio = correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, T, VELOCIDAD, exacto=exacto))
    simpson = correr(di.integrar_tabla(di.REGLA_SIMPSON_COMPUESTO, T, VELOCIDAD, exacto=exacto))
    completo(trapecio)
    completo(simpson)
    with localcontext() as contexto:
        contexto.prec = 40
        volumen = 11 * (Decimal(3600) - 600 * (1 - Decimal(-6).exp()))
    assert abs(Decimal(trapecio.verificaciones['exacto']) - volumen) < Decimal('1e-10')
    for resultado, regla in [(trapecio, di.REGLA_TRAPECIO_COMPUESTO), (simpson, di.REGLA_SIMPSON_COMPUESTO)]:
        independiente = _compuesta_exacta(regla, 300.0, VELOCIDAD)
        assert abs(Fraction(resultado.verificaciones['resultado']) - independiente) < Fraction(1, 10 ** 9)
    assert abs(trapecio.verificaciones['resultado'] - 32879.85) < 1e-6
    assert abs(simpson.verificaciones['resultado'] - 33014.30) < 1e-6
    assert abs(trapecio.verificaciones['error_absoluto'] - 136.509764) < 1e-6
    assert abs(simpson.verificaciones['error_absoluto'] - 2.059764) < 1e-6
    simple = correr(di.integrar_tabla(di.REGLA_TRAPECIO, [0.0, 3600.0], [VELOCIDAD[0], VELOCIDAD[12]]))
    assert abs(simple.verificaciones['resultado'] - 19751.4) < 1e-6
    simple = correr(di.integrar_tabla(di.REGLA_SIMPSON, [0.0, 1800.0, 3600.0],
                                      [VELOCIDAD[0], VELOCIDAD[6], VELOCIDAD[12]]))
    assert abs(simple.verificaciones['resultado'] - 31668.6) < 1e-6
    # El contador mide lo mismo: C(3600) − C(0) = 33016,36 MB.
    assert abs(Decimal(CONTADOR[12] - CONTADOR[0]) - volumen) < Decimal('1e-3')


def test_el_error_de_simpson_es_casi_todo_truncamiento():
    """De los 2,06 MB de error de Simpson compuesto con la tabla, casi
    todo es truncamiento. Sobre el modelo sin redondear, Simpson queda
    2,219692 MB por debajo del exacto, cerca de la estimación
    −h⁴/180·(f‴(b) − f‴(a)) = 2,285986 MB (en decimal). El redondeo de las
    velocidades a 1 kB/s sube el resultado 0,159928 MB, en contra del
    truncamiento (por eso el error con la tabla es menor), y queda muy por
    debajo de su cota: 0,0005 MB/s · 3600 s = 1,8 MB."""
    exacto = analizar(VOLUMEN_EXACTO, ())
    velocidad = analizar('11*(1 - exp(-x/600))')
    modelo = correr(di.integrar_expresion(di.REGLA_SIMPSON_COMPUESTO, velocidad, 0.0, 3600.0, 12, exacto=exacto))
    tabla = correr(di.integrar_tabla(di.REGLA_SIMPSON_COMPUESTO, T, VELOCIDAD, exacto=exacto))
    completo(modelo)
    completo(tabla)
    # Truncamiento: Simpson sobre el modelo, por debajo del exacto.
    truncamiento = modelo.verificaciones['exacto'] - modelo.verificaciones['resultado']
    assert abs(modelo.verificaciones['resultado'] - 33014.140072) < 1e-6
    assert abs(truncamiento - 2.219692) < 1e-6
    # La estimación con f‴(t) = 11/600³·e^(−t/600), en decimal.
    with localcontext() as contexto:
        contexto.prec = 40
        h = Decimal(300)
        tercera = [Decimal(11) / Decimal(600) ** 3 * (-(Decimal(t) / 600)).exp() for t in [0, 3600]]
        estimacion = -h ** 4 / 180 * (tercera[1] - tercera[0])
    assert abs(estimacion - Decimal('2.285986')) < Decimal('1e-6')
    assert abs(Decimal(truncamiento) - estimacion) < estimacion / 10
    # Redondeo: lo que cambia el resultado al usar la tabla en vez del modelo.
    redondeo = tabla.verificaciones['resultado'] - modelo.verificaciones['resultado']
    assert abs(redondeo - 0.159928) < 1e-6
    assert abs(tabla.verificaciones['error_absoluto'] - (truncamiento - redondeo)) < 1e-9
    assert redondeo < truncamiento / 10 and redondeo < 0.0005 * 3600


# ---------------------------------------------------------------------------
# El campo de cada problema
# ---------------------------------------------------------------------------

def test_cada_problema_trae_su_campo():
    """Cada error de validación trae en datos['campo'] el parámetro que hay
    que corregir, para que la página marque ese campo."""
    x = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    y = [v * v for v in x]
    f = analizar('x^2')
    casos = [
        (di.derivar_por_posicion(x, y[:5] + [None], 3), r.CELDAS_VACIAS, 'y'),
        (di.derivar_por_posicion([None] + x[1:], y, 3), r.CELDAS_VACIAS, 'x'),
        (di.derivar_por_posicion(x[:2], y[:2], 3), r.DATOS_INSUFICIENTES, 'x'),
        (di.derivar_por_posicion([0.0, 2.0, 1.0], y[:3], 3), r.ABSCISAS_DESORDENADAS, 'x'),
        (di.derivar_por_posicion(x, y, 3, h=-1.0), r.FUERA_DE_RANGO, 'h'),
        (di.derivar_por_posicion(x, y, 3, cota_m=-1.0), r.FUERA_DE_RANGO, 'cota_m'),
        (di.derivar_por_posicion([0.0, 1.0, 3.0], y[:3], 3), r.PASO_NO_CONSTANTE, 'x'),
        (di.derivar_por_posicion([1.0 * i for i in range(10001)], [0.0] * 10001, 3), r.FUERA_DE_RANGO, 'x'),
        (di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 2.0, 0.0, expresion=f), r.FUERA_DE_RANGO, 'h'),
        (di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 2.0, 1e-20, expresion=f), r.FUERA_DE_RANGO, 'h'),
        (di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 9.0, 1.0, x=x, y=y), r.DATOS_INSUFICIENTES, 'x0'),
        (di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 2.0, 1.0, x=[0.0, 1.0, 1.0, 3.0], y=[0.0, 1.0, 1.0, 9.0]),
         r.PUNTO_AMBIGUO, 'x'),
        (di.integrar_expresion(di.REGLA_SIMPSON_COMPUESTO, f, 0.0, 1.0, 3), r.N_IMPAR, 'n'),
        (di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 1.0, 0.0, 2), r.FUERA_DE_RANGO, 'b'),
        (di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 0.0, 1.0, 0), r.FUERA_DE_RANGO, 'n'),
        (di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 1.0, 1.0 + 1e-12, 2), r.FUERA_DE_RANGO, 'n'),
        (di.integrar_tabla(di.REGLA_SIMPSON_COMPUESTO, x, y), r.N_IMPAR, 'x'),
        (di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, [0.0, 1.0, 3.0], y[:3]), r.PASO_NO_CONSTANTE, 'x'),
        (di.trapecio_por_tramos([0.0], [1.0]), r.FUERA_DE_RANGO, 'x'),
    ]
    for generador, codigo, campo in casos:
        resultado = correr(generador)
        assert resultado.error_validacion is not None and resultado.error_validacion.codigo == codigo
        assert resultado.error_validacion.datos['campo'] == campo, (codigo, campo)
    # a ≥ b usa la causa común de las unidades (el catálogo la explica).
    resultado = correr(di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, 1.0, 1.0, 2))
    assert resultado.error_validacion.datos['causa'] == di.CAUSA_A_NO_MENOR_QUE_B
    assert resultado.error_validacion.datos['campo_otro'] == 'a'


@pytest.mark.parametrize('valor', [math.nan, math.inf, -math.inf])
def test_los_parametros_no_finitos_estan_fuera_de_rango(valor):
    """h, x0, a, b o M infinitos o NaN dan "parámetro fuera de rango" en su
    campo, no "desbordamiento" (ni una excepción, por ejemplo con h = inf
    en la derivación por posición). La página ya los rechaza al leerlos: esto es
    para quien llama al motor directo."""
    x = [0.0, 1.0, 2.0, 3.0, 4.0]
    y = [v * v for v in x]
    f = analizar('x^2')
    casos = [
        (lambda: di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 1.0, valor, expresion=f), 'h'),
        (lambda: di.derivar_en_un_punto(di.FORMULA_2, 1.0, valor, x=x, y=y), 'h'),
        (lambda: di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, valor, 0.1, expresion=f), 'x0'),
        (lambda: di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, valor, 1.0, x=x, y=y), 'x0'),
        (lambda: di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 1.0, 0.1, expresion=f, cota_m=valor), 'cota_m'),
        (lambda: di.derivar_por_posicion(x, y, 3, h=valor), 'h'),
        (lambda: di.derivar_por_posicion(x, y, 3, cota_m=valor), 'cota_m'),
        (lambda: di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, f, valor, 1.0, 4), 'a'),
        (lambda: di.integrar_expresion(di.REGLA_SIMPSON_COMPUESTO, f, 0.0, valor, 4), 'b'),
    ]
    for fabrica, campo in casos:
        resultado = correr(fabrica())
        problema = resultado.error_validacion
        assert problema is not None and problema.codigo == r.FUERA_DE_RANGO, campo
        assert problema.datos == {'causa': di.CAUSA_NO_FINITO, 'campo': campo}
        assert resultado.motivo_corte is None and resultado.filas == []
    # El texto: la causa (el campo lo pone la página delante, con su etiqueta).
    problema = correr(di.derivar_en_un_punto(di.FORMULA_2, valor, 1.0, expresion=f)).error_validacion
    assert catalogo.mensaje(problema, ',').mensaje == (
        'Parámetro fuera de rango: el valor tiene que ser un número finito.')


def test_los_cortes_del_interprete_traen_el_campo_de_la_expresion():
    """Un corte del intérprete (fuera del dominio) trae el campo de la
    expresión que falló: la función, la derivada exacta o la integral
    exacta."""
    x = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    y = [v * v for v in x]
    raiz = analizar('raiz(x)')
    cortes = [
        (di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 0.0, 1.0, expresion=raiz), 'expresion'),
        (di.derivar_por_posicion(x, y, 3, exacta=analizar('ln(x - 1)')), 'exacta'),
        (di.derivar_en_un_punto(di.FORMULA_3_CENTRADA, 2.0, 1.0, x=x, y=y, exacta=analizar('ln(x - 3)')), 'exacta'),
        (di.integrar_expresion(di.REGLA_TRAPECIO_COMPUESTO, raiz, -1.0, 1.0, 2), 'expresion'),
        (di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, x, y, exacto=analizar('ln(-1)', ())), 'exacto'),
    ]
    for generador, campo in cortes:
        resultado = correr(generador)
        assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO
        assert resultado.motivo_corte.datos['campo'] == campo


def test_los_avisos_del_interprete_llegan_al_resultado():
    """0^0 (el intérprete lo toma como 1 y avisa): el aviso llega una sola
    vez a las advertencias del Resultado, que igual se calcula."""
    resultado = correr(di.derivar_en_un_punto(di.FORMULA_5_CENTRADA, 0.0, 1.0, expresion=analizar('x^0 + 0^0')))
    completo(resultado)
    assert len(resultado.advertencias) == 1
    assert resultado.advertencias[0].lista == r.ADVERTENCIA


def test_el_tope_de_filas_es_el_de_las_tablas():
    """El tope de n y de filas de la integración y la derivación es el de
    las tablas del sitio (datos.MAX_FILAS = 10.000 filas, n = 9999), el que
    dicen los textos de las causas."""
    assert di.MAX_N == 9999
    assert '9999' in di.CAUSA_N_TOPE and '10.000' in di.CAUSA_N_TOPE and '10.000' in di.CAUSA_FILAS_TOPE


# ---------------------------------------------------------------------------
# Contra una implementación independiente, en tablas al azar
# ---------------------------------------------------------------------------

# Las fórmulas de la diapositiva escritas de nuevo: desplazamientos j,
# coeficientes y d (la primera derivada es Σ cⱼ·f(x + j·h) / (d·h)).
FORMULAS_INDEPENDIENTES = {
    '2': ([0, 1], [-1, 1], 1),
    '3 no centrada': ([0, 1, 2], [-3, 4, -1], 2),
    '3 centrada': ([-1, 1], [-1, 1], 2),
    '5 no centrada': ([0, 1, 2, 3, 4], [-25, 48, -36, 16, -3], 12),
    '5 centrada': ([-2, -1, 1, 2], [1, -8, 8, -1], 12),
}


def _formula_de_la_fila(puntos, i, n):
    """La fórmula de la fila i (desde 0) de n filas, como el TP6 Ej. 2: al
    principio con h, al final con −h y en el medio la centrada."""
    if puntos == 2:
        return ('2', 1) if i < n - 1 else ('2', -1)
    if puntos == 3:
        if i == 0:
            return '3 no centrada', 1
        if i == n - 1:
            return '3 no centrada', -1
        return '3 centrada', 1
    if i <= 1:
        return '5 no centrada', 1
    if i >= n - 2:
        return '5 no centrada', -1
    return '5 centrada', 1


def _derivada_independiente(y, h, i, clave, signo):
    """Σ cⱼ·f(xᵢ + j·(signo·h)) sumado en orden creciente de x, dividido por
    d·(signo·h)."""
    desplazamientos, coeficientes, d = FORMULAS_INDEPENDIENTES[clave]
    pares = sorted((i + signo * j, c) for j, c in zip(desplazamientos, coeficientes))
    suma = 0.0
    for k, c in pares:
        suma += float(c) * y[k]
    return suma / (d * (signo * h))


def test_derivada_por_posicion_igual_a_una_independiente():
    """300 tablas al azar (6 a 30 filas, paso y valores al azar): cada fila
    da los mismos bits que la fórmula escrita acá aparte."""
    azar = random.Random(20261213)
    for _ in range(300):
        n = azar.randint(6, 30)
        a = azar.uniform(-50.0, 50.0)
        paso = azar.uniform(0.01, 3.0)
        x = [a + i * paso for i in range(n)]
        y = [azar.uniform(-1000.0, 1000.0) for _ in range(n)]
        puntos = azar.choice([2, 3, 5])
        resultado = correr(di.derivar_por_posicion(x, y, puntos))
        completo(resultado)
        h = (x[n - 1] - x[0]) / (n - 1)
        for i in range(n):
            clave, signo = _formula_de_la_fila(puntos, i, n)
            assert resultado.filas[i][5] == _derivada_independiente(y, h, i, clave, signo)


def test_compuestas_igual_a_una_implementacion_independiente():
    """300 tablas al azar: el trapecio y Simpson compuestos dan los mismos
    bits que la fórmula de la p. 29 escrita acá aparte, en el mismo orden
    (h/2·[f(a) + 2Σ + f(b)] y h/3·[f(a) + 2Σ pares + 4Σ impares + f(b)])."""
    azar = random.Random(13122026)
    for _ in range(300):
        n = 2 * azar.randint(1, 40)
        a = azar.uniform(-50.0, 50.0)
        paso = azar.uniform(0.01, 3.0)
        x = [a + i * paso for i in range(n + 1)]
        y = [azar.uniform(-1000.0, 1000.0) for _ in range(n + 1)]
        h = (x[n] - x[0]) / n
        interiores = 0.0
        for j in range(1, n):
            interiores += y[j]
        trapecio = (h / 2.0) * ((y[0] + 2.0 * interiores) + y[n])
        pares = 0.0
        for j in range(1, n // 2):
            pares += y[2 * j]
        impares = 0.0
        for j in range(1, n // 2 + 1):
            impares += y[2 * j - 1]
        simpson = (h / 3.0) * (((y[0] + 2.0 * pares) + 4.0 * impares) + y[n])
        resultado = correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, x, y))
        assert resultado.verificaciones['resultado'] == trapecio
        resultado = correr(di.integrar_tabla(di.REGLA_SIMPSON_COMPUESTO, x, y))
        assert resultado.verificaciones['resultado'] == simpson
        # Por tramos, con la tabla de paso constante: la suma de los trapecios.
        acumulada = 0.0
        for i in range(n):
            acumulada += ((x[i + 1] - x[i]) / 2.0) * (y[i] + y[i + 1])
        assert correr(di.trapecio_por_tramos(x, y)).verificaciones['resultado'] == acumulada


# ---------------------------------------------------------------------------
# La operación 'dif_int' por el despachador (dif_int.html)
# ---------------------------------------------------------------------------

PAGINA = os.path.join(RAIZ, 'dif_int.html')


def _ejemplo_de_la_pagina():
    """Los valores del formulario de dif_int.html (lo que manda la página al
    abrirse) y las claves de los métodos del <select>."""
    with open(PAGINA, encoding='utf-8') as archivo:
        pagina = archivo.read()
    datos = {}
    for m in re.finditer(r'<input id="campo-\w+" name="(\w+)" type="text" value="([^"]*)"', pagina):
        datos[m.group(1)] = html.unescape(m.group(2))
    for m in re.finditer(r'<textarea id="campo-\w+" name="(\w+)"[^>]*>([^<]*)</textarea>', pagina):
        datos[m.group(1)] = html.unescape(m.group(2))
    for m in re.finditer(r'<select id="campo-\w+" name="(\w+)">(.*?)</select>', pagina, re.S):
        opciones = re.findall(r'<option value="([^"]*)"( selected)?', m.group(2))
        elegidas = [valor for valor, marcada in opciones if marcada]
        datos[m.group(1)] = html.unescape(elegidas[0] if elegidas else opciones[0][0])
    seleccion = re.search(r'name="metodo">(.*?)</select>', pagina, re.S).group(1)
    return datos, re.findall(r'<option value="(\w+)"', seleccion)


EJEMPLO, METODOS_DE_LA_PAGINA = _ejemplo_de_la_pagina()


def _respuesta(datos):
    operacion = despachador.OPERACIONES['dif_int']
    objeto = asyncio.run(operacion.calcular(datos, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, datos)


def test_la_pagina_y_el_conector_tienen_los_mismos_metodos():
    """Cada <option> de dif_int.html es un método del conector, y al revés;
    el primero (el que se calcula al abrir) es la derivada por posición."""
    from ui import unidad_dif_int
    assert sorted(METODOS_DE_LA_PAGINA) == sorted(unidad_dif_int.METODOS)
    assert METODOS_DE_LA_PAGINA[0] == 'posicion'


@pytest.mark.parametrize('metodo', sorted(METODOS_DE_LA_PAGINA))
def test_el_ejemplo_de_cada_metodo_cumple_el_contrato(metodo):
    """El ejemplo de la página con cada método: la respuesta cumple el
    contrato, sin problemas, con destacado, decisión, tabla y un paso por
    forma, cada uno con una fila de la tabla."""
    respuesta = _respuesta(dict(EJEMPLO, metodo=metodo))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == []
    assert respuesta['destacado']['estado'] == vista.OK
    assert respuesta['decision'] != ''
    filas = respuesta['tabla']['filas']
    assert len(filas) > 0
    assert len(respuesta['pasos']) == len(respuesta['geometria']['grafico']['pasos']) > 0
    for paso in respuesta['pasos']:
        assert 0 <= int(paso['fila']) < len(filas)


def test_el_ejemplo_da_los_resultados_del_documento():
    """Los valores del problema de la página:
    la tasa por posición (13 filas; en la última, la no centrada de 5
    puntos regresiva), el cruce del umbral de 10 MB/s en la fila 6 (02:25),
    la centrada de 5 puntos en 1500 s y los volúmenes del trapecio y de
    Simpson con la tabla de velocidades."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion'))
    assert len(respuesta['tabla']['filas']) == 13
    tasa = correr(di.derivar_por_posicion(T, CONTADOR, 5))
    assert respuesta['destacado']['valor'] == vista.texto_de_numero(tasa.filas[12][5], ',')
    assert 'x = 1500 (fila 6) y no vuelve a bajar' in respuesta['decision']
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla'))
    assert abs(float(respuesta['destacado']['valor'].replace(',', '.')) - 10.099003) < 1e-6
    respuesta = _respuesta(dict(EJEMPLO, metodo='trapecio_tabla'))
    assert respuesta['destacado']['valor'] == '32879,85'
    # La tabla: una fila por nodo, y al final Σ y h/2·Σ.
    assert respuesta['tabla']['filas'][-2][0] == 'Σ' and respuesta['tabla']['filas'][-1][0] == 'h/2·Σ'
    respuesta = _respuesta(dict(EJEMPLO, metodo='simpson_tabla'))
    assert abs(float(respuesta['destacado']['valor'].replace(',', '.')) - 33014.30) < 1e-6
    assert len(respuesta['pasos']) == 6


def _problemas(respuesta):
    return [(p['campo'], p['codigo']) for p in respuesta['problemas']]


def test_los_datos_no_validos_marcan_su_campo():
    """Cada dato no válido da su problema en el campo de la página (las
    tablas de la integración se llaman xi e yi; la función, f o fi)."""
    ejemplo = dict(EJEMPLO)
    casos = [
        (dict(ejemplo, metodo='posicion', umbral='xyz'), [('umbral', r.NUMERO_NO_VALIDO)]),
        (dict(ejemplo, metodo='posicion', y=ejemplo['y'].rsplit(' ', 1)[0]), [('y', r.CELDAS_VACIAS)]),
        (dict(ejemplo, metodo='posicion', x='0 600 300 900 1200 1500'), [('x', r.CELDAS_VACIAS)]),
        (dict(ejemplo, metodo='posicion', x=ejemplo['x'].replace(' 600 ', ' 650 ')), [('x', r.PASO_NO_CONSTANTE)]),
        (dict(ejemplo, metodo='punto_tabla', h='0'), [('h', r.FUERA_DE_RANGO)]),
        (dict(ejemplo, metodo='punto_tabla', x0='4000'), [('x0', r.DATOS_INSUFICIENTES)]),
        (dict(ejemplo, metodo='punto_tabla', x0='600', x=ejemplo['x'].replace(' 600 ', ' 300 ')),
         [('x', r.PUNTO_AMBIGUO)]),
        (dict(ejemplo, metodo='punto_funcion', f='raiz(x - 2000)'), [('f', r.FUERA_DEL_DOMINIO)]),
        (dict(ejemplo, metodo='simpson_funcion', n='7'), [('n', r.N_IMPAR)]),
        (dict(ejemplo, metodo='simpson_tabla', xi=ejemplo['xi'].rsplit(' ', 1)[0],
              yi=ejemplo['yi'].rsplit(' ', 1)[0]), [('xi', r.N_IMPAR)]),
        (dict(ejemplo, metodo='trapecio_tabla', xi=ejemplo['xi'].replace(' 600 ', ' 650 ')),
         [('xi', r.PASO_NO_CONSTANTE)]),
        (dict(ejemplo, metodo='tramos', xi=ejemplo['xi'].replace(' 600 ', ' 200 ')), [('xi', r.ABSCISAS_DESORDENADAS)]),
        (dict(ejemplo, metodo='trapecio_funcion', a='3600', b='0'), [('b', r.FUERA_DE_RANGO)]),
        (dict(ejemplo, metodo='trapecio_funcion', fi='raiz(x - 10)'), [('fi', r.FUERA_DEL_DOMINIO)]),
        (dict(ejemplo, metodo='trapecio_tabla', exacto='x'), [('exacto', r.EXPRESION_NO_VALIDA)]),
    ]
    for datos, esperado in casos:
        respuesta = _respuesta(datos)
        assert contrato.revisar_valores(respuesta, True) is None
        assert _problemas(respuesta) == esperado, (datos['metodo'], esperado)


def test_los_textos_de_los_problemas():
    """Los problemas de la unidad se ven con su texto (registrado en el
    conector), y los de "parámetro fuera de rango" con la causa del motor."""
    for clave in [(r.ERROR_VALIDACION, r.PASO_NO_CONSTANTE, ''), (r.ERROR_VALIDACION, r.N_IMPAR, ''),
                  (r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, di.VARIANTE_DATOS),
                  (r.ERROR_VALIDACION, r.ABSCISAS_DESORDENADAS, di.VARIANTE_ORDEN),
                  (r.ERROR_VALIDACION, r.PUNTO_AMBIGUO, '')]:
        assert catalogo.tiene_mensaje(clave)

    def mensaje(datos):
        return _respuesta(datos)['problemas'][0]['mensaje']

    assert mensaje(dict(EJEMPLO, metodo='simpson_funcion', n='7')) == (
        'Simpson 1/3 compuesto con n impar: hay 7 subintervalos, y la regla los toma de a dos.')
    assert mensaje(dict(EJEMPLO, metodo='punto_tabla', h='0')) == (
        'Parámetro fuera de rango: h tiene que ser distinto de 0.')
    assert mensaje(dict(EJEMPLO, metodo='trapecio_funcion', a='3600', b='0')) == (
        'Parámetro fuera de rango: a tiene que ser menor que b.')
    assert mensaje(dict(EJEMPLO, metodo='punto_tabla', x0='4000')) == (
        'Datos insuficientes: la tabla no tiene los puntos x = 3400,0; 3700,0; 4300,0 ….')
    assert mensaje(dict(EJEMPLO, metodo='trapecio_tabla', xi=EJEMPLO['xi'].replace(' 600 ', ' 650 '))) == (
        'Paso no constante: de la fila 2 a la 3 las x avanzan 350,0 y el paso de la tabla es 300,0.')
    respuesta = _respuesta(dict(EJEMPLO, metodo='trapecio_tabla', xi=EJEMPLO['xi'].replace(' 600 ', ' 650 ')))
    assert 'trapecio por tramos' in respuesta['problemas'][0]['sugerencia']


def test_un_contador_que_baja_avisa_y_calcula():
    """Si el contador baja (posible reinicio), se avisa y la tabla se
    calcula igual: el sitio no corrige los datos solo."""
    valores = EJEMPLO['y'].split(' ')
    valores[7] = '100,000'
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', y=' '.join(valores)))
    assert [p['codigo'] for p in respuesta['problemas']] == [r.REINICIO_CONTADOR]
    assert respuesta['destacado'] is not None and len(respuesta['tabla']['filas']) == 13
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', y=' '.join(valores), contador='no'))
    assert respuesta['problemas'] == []


# ---------------------------------------------------------------------------
# Las decisiones salen del resultado
# ---------------------------------------------------------------------------

def _decision(**cambios):
    return _respuesta(dict(EJEMPLO, **cambios))['decision']


def test_la_decision_por_posicion_sale_del_umbral():
    """El 80 % del enlace se nombra solo con el umbral del ejemplo (10 MB/s);
    con otro umbral, solo la fila del cruce; si no se llega, la mayor tasa."""
    texto = _decision(metodo='posicion')
    assert texto.startswith('La tasa llega al umbral de 10 MB/s en x = 1500 (fila 6) y no vuelve a bajar.')
    assert '80 %' in texto
    texto = _decision(metodo='posicion', umbral='8')
    assert texto == 'La tasa llega al umbral de 8 MB/s en x = 900 (fila 4) y no vuelve a bajar.'
    tasa = correr(di.derivar_por_posicion(T, CONTADOR, 5))
    mayor = max(fila[5] for fila in tasa.filas)
    assert mayor == tasa.filas[12][5]
    assert _decision(metodo='posicion', umbral='20') == (
        'La tasa no llega al umbral de 20 MB/s: la mayor es ≈ 10,9735 MB/s, en x = 3600 (fila 13).')


def test_la_decision_en_un_punto_nombra_la_formula_usada():
    """La decisión dice la fórmula que se usó y qué lecturas toma según su
    sentido; la regresiva de 2 puntos es la de los monitores; la segunda
    dice su signo; con la exacta, si la aproximación queda por debajo o por
    encima (en 1500 s, la exacta es 10,0971)."""
    texto = _decision(metodo='punto_tabla')
    assert texto.startswith('En x₀ = 1500 la tasa es ≈ 10,099, con la fórmula centrada de 5 puntos: usa lecturas '
                            'de los dos lados de x₀.')
    assert texto.endswith('La derivada exacta es 10,0971: la aproximación queda por encima, a 0,00193832.')
    texto = _decision(metodo='punto_tabla', formula='2', h='-300')
    assert 'fórmula de 2 puntos y h < 0, que da la regresiva' in texto and 'monitores' in texto
    assert 'queda por debajo' in texto
    texto = _decision(metodo='punto_tabla', formula='2', h='300')
    assert 'h > 0, que da la progresiva' in texto and 'monitores' not in texto
    texto = _decision(metodo='punto_funcion', formula='5-no-centrada', h='-300')
    assert 'fórmula no centrada de 5 puntos y h < 0, que da la regresiva' in texto and 'monitores' not in texto
    texto = _decision(metodo='punto_funcion', formula='segunda', exacta='')
    assert texto.startswith('En x₀ = 1500 la derivada segunda es ≈ 0,00153651, positiva: la tasa sube')
    # Un contador posible (positivo y creciente en los nodos) cuya tasa baja: f'' < 0.
    assert 'negativa: la tasa baja' in _decision(metodo='punto_funcion', formula='segunda', f='x - x^2/10000',
                                                 exacta_segunda='')


def test_la_decision_con_el_volumen_hace_la_cuenta_del_cupo():
    """La integral por 30 noches, en GB y en % del cupo de 1 TB: el ejemplo
    con Simpson da 990,429 GB, el 99 % (se acerca); 3 MB/s durante la hora,
    324 GB (queda margen); 20 MB/s, 2160 GB (pasa el cupo)."""
    texto = _decision(metodo='simpson_tabla')
    assert 'por 30 noches son ≈ 990,429 GB: el 99 % del cupo mensual de 1 TB (1000 GB).' in texto
    assert texto.endswith('Se acerca al cupo: conviene la copia incremental o el plan siguiente.')
    texto = _decision(metodo='simpson_funcion', fi='3')
    assert '324 GB: el 32,4 %' in texto and texto.endswith('Queda margen en el cupo.')
    texto = _decision(metodo='trapecio_funcion', fi='20')
    assert '2160 GB: el 216 %' in texto and texto.endswith('Pasa el cupo: hace falta la copia incremental o el plan '
                                                          'siguiente.')
    assert _decision(metodo='trapecio_funcion', fi='-1') == (
        'No se decide con estos datos. f(x) vale -1 en x = 0, y hay 13 valores negativos: una velocidad de '
        'transferencia no puede ser negativa. El volumen da ≈ -3600: el de una copia tiene que ser positivo.')


# ---------------------------------------------------------------------------
# La teoría de la página es la del material (diapositivas de la Unidad 6)
# ---------------------------------------------------------------------------

def _texto_de_la_pagina():
    with open(PAGINA, encoding='utf-8') as archivo:
        return archivo.read()


# Nombre de cada fórmula en la página y el signo de su término de error en
# la diapositiva (Diferenciación pp. 6, 18, 19, 20 y 24). La magnitud del
# término sale del motor (cota_potencia, cota_denominador y orden_m).
NOMBRES_EN_LA_PAGINA = {
    di.FORMULA_2: ('De 2 puntos', '-'),
    di.FORMULA_3_NO_CENTRADA: ('No centrada de 3 puntos', '+'),
    di.FORMULA_3_CENTRADA: ('Centrada de 3 puntos', '-'),
    di.FORMULA_5_CENTRADA: ('Centrada de 5 puntos', '+'),
    di.FORMULA_5_NO_CENTRADA: ('No centrada de 5 puntos', '+'),
    di.FORMULA_SEGUNDA: ('Derivada segunda', '-'),
}


def test_las_formulas_de_derivacion_de_la_pagina_son_las_del_motor():
    """Cada una de las 6 fórmulas del menú está en la página con su nombre,
    su página de la diapositiva y su término de error, y sus coeficientes
    son los que usa el motor: f(x₀ + j·h) con el coeficiente de j, sobre el
    divisor d·h (o h²), y el término ±hᵖ/c·f⁽ᵐ⁾ con p, c y m de la cota."""
    pagina = _texto_de_la_pagina()
    for formula in di.FORMULAS:
        nombre, signo = NOMBRES_EN_LA_PAGINA[formula.codigo]
        item = re.search(r'<li[^>]*><strong>' + nombre + r'</strong>(.*?)</li>', pagina, re.S)
        assert item is not None, nombre
        texto = item.group(1)
        assert ('p. ' + str(formula.pagina)) in texto or ('pp. 6 y ' + str(formula.pagina)) in texto, nombre
        tex = texto[texto.index('<br>\\(') + 5:]
        # El término de error: signo, hᵖ/c y la derivada de orden m.
        potencia = 'h' if formula.cota_potencia == 1 else 'h^' + str(formula.cota_potencia)
        derivada = "f''" if formula.orden_m == 2 else 'f^{(' + str(formula.orden_m) + ')}'
        termino = (signo + ' \\dfrac{' + potencia + '}{' + str(int(formula.cota_denominador)) + '} '
                   + derivada + '(\\xi')
        assert termino in tex, (nombre, termino)
        # Los coeficientes, antes del término de error.
        principal = tex[:tex.index(termino)]
        coeficientes = {}
        for m in re.finditer(r'([+-])?\s*\{?(\d*)f\(x_0(?: ([+-]) (\d*)h)?\)', principal):
            valor = float(m.group(2) or '1') * (-1.0 if m.group(1) == '-' else 1.0)
            j = 0 if m.group(3) is None else int(m.group(4) or '1') * (-1 if m.group(3) == '-' else 1)
            coeficientes[j] = valor
        assert coeficientes == dict(zip(formula.desplazamientos, formula.coeficientes)), nombre
        if formula.segunda:
            assert '\\dfrac{1}{h^2}' in principal
        elif formula.divisor == 1.0:
            assert '}{h}' in principal
        else:
            assert '\\dfrac{1}{' + str(int(formula.divisor)) + 'h}' in principal


def test_la_teoria_de_integracion_y_las_fuentes_son_las_del_material():
    """Las compuestas con su término de error y los límites de las sumas de
    Integración p. 29; el trapecio por tramos rotulado como aplicación, con
    la regla del trapecio de p. 22; el redondeo frente al truncamiento de
    Diferenciación pp. 25 a 31; el pie y el título de la tabla."""
    pagina = _texto_de_la_pagina()
    for texto in [
        '<strong>Trapecio compuesto</strong> (diapositivas de Integración, p. 29)',
        "f(a) + 2\\sum_{j=1}^{n-1} f(x_j) + f(b)\\Big] - \\frac{b-a}{12}h^2 f''(\\mu)",
        '<strong>Simpson 1/3 compuesto</strong> (diapositivas de Integración, p. 29)',
        ('f(a) + 2\\sum_{j=1}^{(n/2)-1} f(x_{2j}) + 4\\sum_{j=1}^{n/2} f(x_{2j-1}) + f(b)\\Big] '
         '- \\frac{b-a}{180}h^4 f^{(4)}(\\mu)'),
        '<strong>Trapecio por tramos</strong>, para lecturas con pasos distintos. No está en las diapositivas',
        'la regla del trapecio (Integración, p. 22)',
        "- \\frac{h_i^3}{12} f''(\\xi_i)",
        'el error total queda acotado por \\(\\dfrac{\\varepsilon}{h} + \\dfrac{h^2}{6}M\\)',
        'reducir \\(h\\) no siempre mejora la aproximación (p. 31)',
        'No hay centrada de 2 puntos: la que usa \\(f(x_0 - h)\\) y \\(f(x_0 + h)\\) es la centrada de 3 puntos (p. 18)',
        'todas las filas menos la última usan la progresiva',
        '<h2 id="titulo-tabla">Tabla</h2>',
        ('Hecho con Pyodide. Todo se calcula en tu navegador, en doble precisión, sin redondear los valores '
         'intermedios: el redondeo es solo para mostrar.'),
    ]:
        assert texto in pagina, texto
    # Ninguna fórmula queda con "≈" en lugar de su término de error.
    inicio = pagina.index('<h2>El método</h2>')
    assert '\\approx' not in pagina[inicio:pagina.index('<h2>Qué se decide</h2>')]


def test_las_reglas_cerradas_simples_tienen_el_nombre_del_material():
    """Las fórmulas cerradas de Integración p. 22 se nombran como en el
    material: en el menú, el trapecio (n = 1) y Simpson 1/3 (n = 2), simples
    o compuestos; en la teoría, cada regla simple con su término de error; y
    en el resultado y el gráfico, con n = 1 la regla del trapecio y con n = 2
    la regla de Simpson 1/3, desde una función y desde una tabla. Con otro n
    sigue siendo la compuesta. La derivada segunda es la de orden superior
    (Diferenciación pp. 21 y 24)."""
    pagina = _texto_de_la_pagina()
    for texto in [
        '<optgroup label="Integración (fórmulas cerradas)">',
        '<option value="trapecio_tabla">Trapecio: n = 1 o compuesto, tabla</option>',
        '<option value="simpson_tabla">Simpson 1/3: n = 2 o compuesto, tabla</option>',
        '<option value="trapecio_funcion">Trapecio: n = 1 o compuesto, función</option>',
        '<option value="simpson_funcion">Simpson 1/3: n = 2 o compuesto, función</option>',
        '<option value="segunda">Derivada segunda (orden superior)</option>',
        ('<strong>Derivada segunda</strong> (p. 24), la fórmula de una derivada de orden superior (p. 21), con '
         '\\(\\xi\\) entre \\({x_0 - h}\\) y \\({x_0 + h}\\)'),
        ('Con \\({n = 1}\\) es la <strong>regla del trapecio</strong>: en las diapositivas, la fórmula cerrada '
         'con n = 1 (Integración, pp. 9 y 22), con \\({x_0 = a}\\), \\({x_1 = b}\\) y \\({h = b - a}\\)'),
        "\\frac{h}{2}[{f(x_0)} + {f(x_1)}] - \\frac{h^3}{12} f''(\\xi)",
        ('Con \\({n = 2}\\) es la <strong>regla de Simpson</strong> (o Simpson 1/3): en las diapositivas, la '
         'fórmula cerrada con n = 2 (Integración, pp. 13 y 22), con \\({x_0 = a}\\), \\({x_1 = a + h}\\), '
         '\\({x_2 = b}\\) y \\({h = (b - a)/2}\\)'),
        '\\frac{h}{3}[{f(x_0)} + {4f(x_1)} + {f(x_2)}] - \\frac{h^5}{90} f^{(4)}(\\xi)',
    ]:
        assert texto in pagina, texto
    # ∫₀² x² dx = 8/3: la regla del trapecio da 2/2·(0 + 4) = 4 y la de
    # Simpson, 1/3·(0 + 4·1 + 4) = 8/3, igual que desde la tabla.
    casos = [
        (dict(metodo='trapecio_funcion', fi='x^2', a='0', b='2', n='1', exacto=''),
         'Con la regla del trapecio (n = 1) y h = 2,0', 'la regla del trapecio', '4,0'),
        (dict(metodo='simpson_funcion', fi='x^2', a='0', b='2', n='2', exacto=''),
         'Con la regla de Simpson 1/3 (n = 2) y h = 1,0', 'la regla de Simpson 1/3', '2,6666666666666665'),
        (dict(metodo='trapecio_tabla', xi='0 2', yi='0 4', exacto=''),
         'Con la regla del trapecio (n = 1) y h = 2,0', 'la regla del trapecio', '4,0'),
        (dict(metodo='simpson_tabla', xi='0 1 2', yi='0 1 4', exacto=''),
         'Con la regla de Simpson 1/3 (n = 2) y h = 1,0', 'la regla de Simpson 1/3', '2,6666666666666665'),
        (dict(metodo='trapecio_funcion', fi='x^2', a='0', b='2', n='2', exacto=''),
         'Con el trapecio compuesto, n = 2 y h = 1,0', 'el trapecio compuesto', '3,0'),
        (dict(metodo='simpson_tabla'),
         'Con el Simpson 1/3 compuesto, n = 12 y h = 300,0', 'el Simpson 1/3 compuesto', None),
    ]
    for cambios, detalle, regla, valor in casos:
        respuesta = _respuesta(dict(EJEMPLO, **cambios))
        assert respuesta['problemas'] == [], cambios
        assert respuesta['destacado']['detalle'].startswith(detalle), (cambios, respuesta['destacado']['detalle'])
        assert respuesta['grafico']['titulo'] == 'El área de cada tramo con ' + regla, cambios
        if valor is not None:
            assert respuesta['destacado']['valor'] == valor, cambios


@pytest.mark.parametrize('metodo', ['trapecio_tabla', 'simpson_tabla', 'trapecio_funcion', 'simpson_funcion',
                                    'tramos'])
def test_la_recta_y_0_de_las_integrales_esta_en_la_leyenda(metodo):
    """Prueba funcional: la recta y = 0, hasta donde llega el área de cada
    tramo, se dibuja con la clase 'guia' y tiene su entrada en la leyenda,
    como el umbral en EDO."""
    respuesta = _respuesta(dict(EJEMPLO, metodo=metodo))
    assert respuesta['problemas'] == []
    leyenda = [(entrada['texto'], entrada['clase']) for entrada in respuesta['grafico']['leyenda']]
    assert ('y = 0', 'guia') in leyenda, leyenda


def test_la_regresiva_por_posicion_muestra_h_negativo():
    """La regresiva es la fórmula con h < 0 (Diferenciación pp. 7 y 20): en
    el destacado y en los pasos, la última fila dice h = −300."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion'))
    assert respuesta['destacado']['detalle'].startswith(
        'Con la fórmula no centrada de 5 puntos (regresiva) y h = -300,0;')
    assert '(progresiva con h = 300,0, filas 1 a 5)' in respuesta['pasos'][0]['texto']
    assert '(centrada con h = 300,0, filas 5 a 9)' in respuesta['pasos'][6]['texto']
    assert '(regresiva con h = -300,0, filas 9 a 13)' in respuesta['pasos'][-1]['texto']
    # Con 2 puntos no hay centrada: progresiva en todas menos la última.
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', puntos='2'))
    textos = [paso['texto'] for paso in respuesta['pasos']]
    assert all('(progresiva con h = 300,0' in t for t in textos[:-1])
    assert '(regresiva con h = -300,0' in textos[-1]


def test_paso_no_constante_sugiere_el_metodo_que_corresponde():
    """Con pasos distintos, la derivación sugiere la derivada en un punto
    desde la tabla, y la integración el trapecio por tramos. El motor dice
    en los datos qué método encontró el problema."""
    corrida = dict(EJEMPLO, metodo='posicion', x=EJEMPLO['x'].replace(' 600 ', ' 650 '))
    assert 'la derivada en un punto desde la tabla' in _respuesta(corrida)['problemas'][0]['sugerencia']
    corrida = dict(EJEMPLO, metodo='simpson_tabla', xi=EJEMPLO['xi'].replace(' 600 ', ' 650 '))
    assert 'el trapecio por tramos' in _respuesta(corrida)['problemas'][0]['sugerencia']
    x = [0.0, 1.0, 3.0]
    y = [0.0, 1.0, 9.0]
    problema = correr(di.derivar_por_posicion(x, y, 2)).error_validacion
    assert problema.datos['metodo'] == di.METODO_POSICION
    problema = correr(di.integrar_tabla(di.REGLA_TRAPECIO_COMPUESTO, x, y)).error_validacion
    assert problema.datos['metodo'] == di.METODO_INTEGRAL


def test_la_cota_con_m_por_la_pagina():
    """M (opcional) da la cota del error de la diapositiva: hᵖ/c·M. Con la
    no centrada de 5 puntos y h = 300, 300⁴/5·10⁻¹⁰ = 0,162; con la centrada
    de 5, 300⁴/30·10⁻¹⁰ = 0,027; con la de 2 puntos, M|h|/2 (p. 7). M
    negativo o no numérico marca su campo."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', cota_m='1e-10'))
    assert respuesta['tabla']['columnas'][-1] == di.COL_COTA
    assert respuesta['destacado']['detalle'].endswith('; cota del error 0,162.')
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla', cota_m='1e-10'))
    assert respuesta['destacado']['detalle'].endswith('; cota del error 0,027.')
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_funcion', formula='2', h='-300', cota_m='0,02'))
    assert respuesta['destacado']['detalle'].endswith('; cota del error 3,0.')
    assert 'cota del error' not in _respuesta(dict(EJEMPLO, metodo='posicion'))['destacado']['detalle']
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', cota_m='-1'))
    assert _problemas(respuesta) == [('cota_m', r.FUERA_DE_RANGO)]
    assert respuesta['problemas'][0]['mensaje'] == 'Parámetro fuera de rango: M tiene que ser mayor o igual que 0.'
    assert _problemas(_respuesta(dict(EJEMPLO, metodo='punto_funcion', cota_m='xyz'))) == [
        ('cota_m', r.NUMERO_NO_VALIDO)]


# ---------------------------------------------------------------------------
# Las exactas: f'' con la derivada segunda, y la del ejemplo solo con sus datos
# ---------------------------------------------------------------------------

def _f_del_ejemplo(x):
    """El contador del ejemplo: f(x) = 5130482,117 + 11(x − 600(1 − e^(−x/600)))."""
    return 5130482.117 + 11.0 * (x - 600.0 * (1.0 - math.exp(-x / 600.0)))


def test_la_derivada_segunda_se_compara_con_su_exacta():
    """Con la fórmula de la derivada segunda, la exacta es la del campo
    exacta_segunda (f''(x) = 11/600·e^(−x/600); en 1500, ≈ 0,0015049), no la
    f' del campo exacta (10,0971). El destacado y la decisión hablan de f''."""
    aproximada = (_f_del_ejemplo(1200.0) - 2.0 * _f_del_ejemplo(1500.0) + _f_del_ejemplo(1800.0)) / 90000.0
    exacta = 11.0 / 600.0 * math.exp(-2.5)
    assert abs(exacta - 0.0015049) < 1e-7
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_funcion', formula='segunda'))
    assert respuesta['problemas'] == []
    destacado = respuesta['destacado']
    assert destacado['titulo'].startswith("f''(x₀) aproximada") and destacado['estado'] == vista.OK
    detalle = destacado['detalle']
    assert "; f''(x₀) exacta " + vista.texto_de_numero(exacta, ',') + ', error absoluto ' in detalle
    assert '10,09' not in detalle
    valor = float(destacado['valor'].replace(',', '.'))
    assert abs(valor - aproximada) <= 1e-9 * abs(aproximada)
    decision = respuesta['decision']
    assert ('La derivada segunda exacta es ' + unidad_dif_int._decision_numero(exacta, ',')
            + ': la aproximación queda por encima, a ') in decision
    assert '10,0971' not in decision
    # Desde la tabla, lo mismo (los valores redondeados a milésimas cambian poco f'').
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla', formula='segunda'))
    assert 'La derivada segunda exacta es ' + unidad_dif_int._decision_numero(exacta, ',') in respuesta['decision']
    # Con la segunda no se lee el campo de f', y con las demás no se lee el de f''.
    assert _problemas(_respuesta(dict(EJEMPLO, metodo='punto_funcion', formula='segunda', exacta='xyz'))) == []
    assert _problemas(_respuesta(dict(EJEMPLO, metodo='punto_funcion', exacta_segunda='xyz'))) == []
    assert _problemas(_respuesta(dict(EJEMPLO, metodo='punto_funcion', formula='segunda', exacta_segunda='xyz'))) == [
        ('exacta_segunda', r.EXPRESION_NO_VALIDA)]
    # Un problema del motor al evaluar la exacta marca el campo que se leyó.
    assert _problemas(_respuesta(dict(EJEMPLO, metodo='punto_funcion', formula='segunda',
                                      exacta_segunda='raiz(x - 2000)'))) == [('exacta_segunda', r.FUERA_DEL_DOMINIO)]
    assert _problemas(_respuesta(dict(EJEMPLO, metodo='punto_funcion', exacta='raiz(x - 2000)'))) == [
        ('exacta', r.FUERA_DEL_DOMINIO)]


AVISO_DERIVADA = 'La derivada exacta es la del ejemplo y no corresponde a estos datos: escribí la tuya o borrala.'
AVISO_SEGUNDA = ('La derivada segunda exacta es la del ejemplo y no corresponde a estos datos: escribí la tuya o '
                 'borrala.')
AVISO_INTEGRAL = 'La integral exacta es la del ejemplo y no corresponde a estos datos: escribí la tuya o borrala.'


def test_la_exacta_del_ejemplo_no_se_compara_con_otros_datos():
    """Si la tabla, la función o [a, b] no son los del ejemplo y la exacta es
    la del ejemplo, no se compara: el destacado lo avisa (estado aviso).
    Con una exacta propia se compara; x₀, h y n no cuentan."""
    # El caso de la prueba funcional: el trapecio por tramos con otra tabla.
    respuesta = _respuesta(dict(EJEMPLO, metodo='tramos', xi='0 300 700 900', yi='0 4 7 8'))
    destacado = respuesta['destacado']
    assert destacado['valor'] == '4300,0' and destacado['estado'] == vista.AVISO
    assert destacado['detalle'] == 'Trapecio en cada uno de los 3 tramos. ' + AVISO_INTEGRAL
    assert respuesta['problemas'] == []
    assert contrato.revisar_valores(respuesta, True) is None
    # Con una exacta propia, se compara.
    respuesta = _respuesta(dict(EJEMPLO, metodo='tramos', xi='0 300 700 900', yi='0 4 7 8', exacto='4300'))
    assert respuesta['destacado']['detalle'].endswith('; exacta 4300,0, error absoluto 0,0.')
    assert respuesta['destacado']['estado'] == vista.OK
    # Las demás integrales: otra tabla, otra función, otro [a, b]; n no cuenta.
    otra_yi = EJEMPLO['yi'].replace('10,097', '10,1')
    for cambios in [dict(metodo='trapecio_tabla', yi=otra_yi), dict(metodo='simpson_tabla', yi=otra_yi),
                    dict(metodo='trapecio_funcion', fi='10'), dict(metodo='simpson_funcion', b='1800'),
                    dict(metodo='trapecio_funcion', a='600')]:
        destacado = _respuesta(dict(EJEMPLO, **cambios))['destacado']
        assert destacado['detalle'].endswith('. ' + AVISO_INTEGRAL) and 'error absoluto' not in destacado['detalle']
    for cambios in [dict(metodo='trapecio_funcion', n='24'), dict(metodo='simpson_tabla'),
                    dict(metodo='simpson_funcion', fi='11 * (1-exp( -x/600 ))')]:
        destacado = _respuesta(dict(EJEMPLO, **cambios))['destacado']
        assert 'error absoluto' in destacado['detalle'] and destacado['estado'] == vista.OK, cambios
    # La derivación por posición con otra tabla: sin columna de la exacta.
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', y=EJEMPLO['y'].replace('5140923,878', '5140900')))
    assert respuesta['destacado']['detalle'].endswith('. ' + AVISO_DERIVADA)
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert all('exacta' not in columna for columna in respuesta['tabla']['columnas'])
    assert all('exacta' not in paso['texto'] for paso in respuesta['pasos'])
    # En un punto: otra función o tabla avisa; otro x₀ u otro h, no.
    for cambios, aviso in [(dict(metodo='punto_funcion', f='x^2'), AVISO_DERIVADA),
                           (dict(metodo='punto_funcion', f='x^3', formula='segunda'), AVISO_SEGUNDA),
                           (dict(metodo='punto_tabla', y=EJEMPLO['y'].replace('5140923,878', '5140900')),
                            AVISO_DERIVADA)]:
        respuesta = _respuesta(dict(EJEMPLO, **cambios))
        assert respuesta['destacado']['detalle'].endswith('. ' + aviso), cambios
        assert 'exacta es' not in respuesta['decision'] and 'error absoluto' not in respuesta['destacado']['detalle']
    for cambios in [dict(metodo='punto_funcion', x0='2100', h='-150'), dict(metodo='punto_tabla', x0='900'),
                    dict(metodo='punto_funcion', formula='segunda', x0='600', h='60')]:
        respuesta = _respuesta(dict(EJEMPLO, **cambios))
        assert 'error absoluto' in respuesta['destacado']['detalle'], cambios
        assert respuesta['destacado']['estado'] == vista.OK
    # La exacta del ejemplo escrita de otra manera (sin espacios) también es la del ejemplo.
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_funcion', f='x^2', exacta='11*(1-exp(-x/600))'))
    assert respuesta['destacado']['detalle'].endswith('. ' + AVISO_DERIVADA)
    # Una exacta propia con otra función: se compara (f = x², f' = 2x, en 1500 da 3000).
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_funcion', f='x^2', exacta='2*x'))
    assert '; f\'(x₀) exacta 3000,0, error absoluto ' in respuesta['destacado']['detalle']


def test_el_ejemplo_del_conector_es_el_de_la_pagina():
    """Los valores del ejemplo que el conector usa para reconocer la exacta
    del ejemplo son los de dif_int.html, leídos como los lee la página (sin
    redondear), y las expresiones tienen la misma forma."""
    formulario = vista.Formulario(EJEMPLO)
    assert formulario.lista('x') == unidad_dif_int.EJEMPLO_X
    assert formulario.lista('y') == unidad_dif_int.EJEMPLO_Y
    assert formulario.lista('xi') == unidad_dif_int.EJEMPLO_XI
    assert formulario.lista('yi') == unidad_dif_int.EJEMPLO_YI
    assert formulario.numero('a') == unidad_dif_int.EJEMPLO_A
    assert formulario.numero('b') == unidad_dif_int.EJEMPLO_B
    for campo, variables, forma in [('f', ('x',), unidad_dif_int.FORMA_F),
                                    ('exacta', ('x',), unidad_dif_int.FORMA_EXACTA),
                                    ('exacta_segunda', ('x',), unidad_dif_int.FORMA_EXACTA_SEGUNDA),
                                    ('fi', ('x',), unidad_dif_int.FORMA_FI),
                                    ('exacto', (), unidad_dif_int.FORMA_EXACTO)]:
        assert unidad_dif_int._forma(formulario.expresion(campo, variables)) == forma, campo
    assert formulario.problemas == []
    # El ejemplo, tal cual, compara con todas sus exactas (ningún aviso).
    for metodo in METODOS_DE_LA_PAGINA:
        for formula in (['5-centrada', 'segunda'] if metodo.startswith('punto_') else ['5-centrada']):
            destacado = _respuesta(dict(EJEMPLO, metodo=metodo, formula=formula))['destacado']
            assert destacado['estado'] == vista.OK and 'del ejemplo' not in destacado['detalle'], (metodo, formula)


def test_la_pagina_muestra_cada_exacta_con_su_formula():
    """El campo de f'' solo con la derivada en un punto y la fórmula de la
    derivada segunda; el de f', con las demás (las reglas de estilo de la
    página, porque js/unidad.js muestra los campos solo según el método)."""
    pagina = _texto_de_la_pagina()
    assert re.search(r'<div class="campo-unidad solo-primera" data-metodos="posicion punto_tabla punto_funcion">\s*'
                     r'<label for="campo-exacta">', pagina)
    assert re.search(r'<div class="campo-unidad solo-segunda" data-metodos="punto_tabla punto_funcion">\s*'
                     r'<label for="campo-exacta_segunda">Derivada segunda exacta', pagina)
    assert ('.unidad-dif_int:has(#campo-metodo option[value^="punto_"]:checked):has(#campo-formula '
            'option[value="segunda"]:checked) .solo-primera') in pagina
    assert '.unidad-dif_int:not(:has(#campo-formula option[value="segunda"]:checked)) .solo-segunda' in pagina
    assert '<body class="unidad-dif_int"' in pagina


# ---------------------------------------------------------------------------
# Un contador que se reinicia: las tasas que no valen no entran en la decisión
# ---------------------------------------------------------------------------

# El contador del ejemplo con un reinicio en la fila 6 (x = 1500): desde ahí
# vuelve a contar desde 0.
Y_REINICIO = ('5130482,117 5131185,219 5132910,121 5135254,776 5137975,330 2948,548 6035,382 9206,09 12427,67 '
              '15680,106 18951,257 22233,76 25523,147')
# Un contador que no baja pero queda quieto y salta: la centrada de 5 puntos
# da tasas negativas en las filas 5 y 8.
Y_ESCALON = '0 0 0 0 0 0 100 100 100 100 100 100 100'


def test_el_reinicio_no_entra_en_la_decision_por_posicion():
    """Las filas cuya fórmula usa lecturas de los dos lados del reinicio no
    valen. El cruce real es en 600·ln 11 ≈ 1438,7 s (la primera lectura
    que pasa 10 es la de 1500): como depende de esas filas, la decisión es
    neutra, con el motivo, y nunca dice "x = 300" ni "x = 1800"."""
    assert abs(600.0 * math.log(11.0) - 1438.7) < 0.05
    casos = [('2', 'No vale la fila 5: el contador baja en la fila 6 (posible reinicio) y su fórmula usa lecturas '
                   'de los dos lados.', 'x = 1500 (fila 6)', [5]),
             ('3', 'No valen las filas 5 y 6: el contador baja en la fila 6 (posible reinicio) y sus fórmulas usan '
                   'lecturas de los dos lados.', 'x = 1800 (fila 7)', [5, 6]),
             ('5', 'No valen las filas 2 y 4 a 7: el contador baja en la fila 6 (posible reinicio) y sus fórmulas '
                   'usan lecturas de los dos lados.', 'x = 2100 (fila 8)', [2, 4, 5, 6, 7])]
    for puntos, motivo, primera, no_valen in casos:
        respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', puntos=puntos, y=Y_REINICIO))
        assert [p['codigo'] for p in respuesta['problemas']] == [r.REINICIO_CONTADOR]
        assert respuesta['decision'] == ('No se decide desde qué lectura la tasa llega al umbral de 10 MB/s. ' + motivo
                                         + ' La primera fila que vale y llega es la de ' + primera
                                         + ', pero el cruce puede estar en las que no valen. Si fue un reinicio, '
                                         'calculá cada tramo por separado.')
        assert respuesta['destacado']['estado'] == vista.AVISO
        # Las filas que no valen son las que abarcan las filas 5 y 6 (las
        # centradas no usan la fila del centro, pero la abarcan).
        nodos = correr(di.derivar_por_posicion([300.0 * i for i in range(13)],
                                               [float(v.replace(',', '.')) for v in Y_REINICIO.split(' ')],
                                               int(puntos))).verificaciones['nodos_por_fila']
        assert [i + 1 for i in range(13) if min(nodos[i]) <= 5 and max(nodos[i]) >= 6] == no_valen
        for paso in respuesta['pasos']:
            fila = int(paso['fila']) + 1
            assert ('No vale como tasa' in paso['texto']) == (fila in no_valen), (puntos, fila)
    # Sin umbral, o si ninguna fila que vale llega: también neutra.
    texto = _decision(metodo='posicion', puntos='5', y=Y_REINICIO, umbral='')
    assert texto.endswith('(en el ejemplo, 100 Mbit/s = 12,5 MB/s). No valen las filas 2 y 4 a 7: el contador baja '
                          'en la fila 6 (posible reinicio) y sus fórmulas usan lecturas de los dos lados. Si fue un '
                          'reinicio, calculá cada tramo por separado.')
    texto = _decision(metodo='posicion', puntos='5', y=Y_REINICIO, umbral='20')
    assert texto.startswith('No se decide si la tasa llega al umbral de 20 MB/s. No valen las filas 2 y 4 a 7')
    assert 'En las demás no llega (la mayor es ≈ 10,9735 MB/s, en x = 3600 (fila 13)), pero puede llegar' in texto
    # Un reinicio después del cruce no lo cambia: la decisión no cuenta esa fila.
    valores = EJEMPLO['y'].split(' ')
    valores[11:13] = ['100,000', '3389,387']
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', puntos='2', y=' '.join(valores)))
    assert respuesta['decision'] == ('La tasa llega al umbral de 10 MB/s en x = 1500 (fila 6) y no vuelve a bajar. Con el '
                                     'enlace del ejemplo, de 12,5 MB/s, ese umbral es el 80 %: desde ahí la copia '
                                     'compite con el resto del tráfico, y se limita en el programa de copias (por '
                                     'ejemplo, a 8 MB/s). No vale la fila 11: el contador baja en la fila 12 '
                                     '(posible reinicio) y su fórmula usa lecturas de los dos lados. La decisión no '
                                     'la cuenta.')
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['destacado']['detalle'].startswith(
        'Con la fórmula de 2 puntos (regresiva) y h = -300,0. Hay filas que no valen como tasa (la fila 11)')
    # Una tasa negativa de un contador que no baja tampoco es posible.
    texto = _decision(metodo='posicion', puntos='5', y=Y_ESCALON, umbral='0,1', exacta='')
    assert texto.startswith('No se decide desde qué lectura la tasa llega al umbral de 0,1 MB/s. No valen las filas 5 y '
                            '8: dan una tasa negativa, que un contador no puede tener. La primera fila que vale y '
                            'llega es la de x = 1500 (fila 6)')
    assert 'Si fue un reinicio' not in texto
    # El ejemplo tal cual: todas valen y la decisión es la de siempre, en OK.
    respuesta = _respuesta(dict(EJEMPLO, metodo='posicion'))
    assert respuesta['destacado']['estado'] == vista.OK and 'No vale' not in respuesta['decision']


def test_la_derivada_en_un_punto_avisa_el_reinicio():
    """Desde la tabla, con un contador: el aviso de reinicio, y si las
    lecturas que usa la fórmula lo abarcan (o la tasa da negativa), no es
    una tasa: destacado en aviso y decisión neutra, nunca "la tasa es"."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla', y=Y_REINICIO))
    assert [p['codigo'] for p in respuesta['problemas']] == [r.REINICIO_CONTADOR]
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert ('No es la tasa: las lecturas que usa (las filas 4 a 8) abarcan una bajada del contador en la fila 6 '
            '(posible reinicio).') in respuesta['destacado']['detalle']
    assert respuesta['decision'] == ('No se decide con esta derivada: las lecturas que usa (las filas 4 a 8) abarcan '
                                     'una bajada del contador en la fila 6 (posible reinicio), así que ≈ -9980,41 no '
                                     'es la tasa. Elegí un x₀ y un h cuyas lecturas queden de un solo lado del '
                                     'reinicio.')
    texto = _decision(metodo='punto_tabla', y=Y_REINICIO, formula='2', h='-300')
    assert texto.startswith('No se decide con esta derivada: las lecturas que usa (las filas 5 y 6)')
    assert '≈ -17116,8 no es la tasa' in texto and 'monitores' not in texto and 'la tasa es' not in texto
    assert 'no es la derivada de la tasa' in _decision(metodo='punto_tabla', y=Y_REINICIO, formula='segunda')
    # Lecturas de un solo lado del reinicio: vale (con el aviso arriba).
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla', y=Y_REINICIO, x0='2700', exacta=''))
    assert [p['codigo'] for p in respuesta['problemas']] == [r.REINICIO_CONTADOR]
    assert respuesta['decision'].startswith('En x₀ = 2700 la tasa es ≈ 10,8781')
    assert respuesta['destacado']['estado'] == vista.OK
    # Sin reinicio, una tasa negativa de un contador tampoco vale.
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla', y=Y_ESCALON, x0='1200', exacta=''))
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['decision'].startswith('No se decide con esta derivada: da una tasa negativa, que un contador '
                                            'no puede tener, así que ≈ -0,0277778 no es la tasa.')
    # Si no es un contador, no se controla.
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_tabla', y=Y_REINICIO, contador='no', exacta=''))
    assert respuesta['problemas'] == [] and respuesta['decision'].startswith('En x₀ = 1500 la tasa es ≈ -9980,41')
    # El motor avisa con la tabla y contador=True; con una expresión no hay contador que mirar.
    x = [300.0 * i for i in range(13)]
    y = [float(v.replace(',', '.')) for v in Y_REINICIO.split(' ')]
    avisos = correr(di.derivar_en_un_punto(di.FORMULA_5_CENTRADA, 1500.0, 300.0, x=x, y=y, contador=True,
                                           nombre='y')).advertencias
    assert [(a.codigo, a.datos['filas']) for a in avisos] == [(r.REINICIO_CONTADOR, [6])]
    assert correr(di.derivar_en_un_punto(di.FORMULA_5_CENTRADA, 1500.0, 300.0, x=x, y=y)).advertencias == []


def test_la_copia_limitada_entra_en_la_ventana():
    """Limitada a 8 MB/s, la copia del ejemplo (33 016,36 MB con la rampa
    r(t) = 11·(1 − e^(−t/600))) llega a 8 MB/s en 600·ln(11/3) s y termina
    cerca de las 03:14: la página dice que la ventana de copias es de
    02:00 a 04:00, y la decisión lo nombra solo con los datos del ejemplo."""
    volumen = 11.0 * (3600.0 - 600.0 * (1.0 - math.exp(-6.0)))
    t_limite = 600.0 * math.log(11.0 / 3.0)
    enviado = 11.0 * (t_limite - 600.0 * (1.0 - math.exp(-t_limite / 600.0)))
    fin = t_limite + (volumen - enviado) / 8.0
    assert abs(t_limite - 779.6) < 0.05 and abs(enviado - 3775.3) < 0.05 and abs(fin - 4434.7) < 0.05
    assert 13 * 60 < fin - 3600.0 < 14.5 * 60 and fin < 7200.0
    pagina = _texto_de_la_pagina()
    assert 'en la ventana de copias de 02:00 a 04:00' in pagina and 'sin límite, la copia termina a las 03:00' in pagina
    assert '(por ejemplo, a 8 MB/s: así termina cerca de las 03:14, dentro de la ventana)' in pagina
    assert _decision(metodo='posicion').endswith('(por ejemplo, a 8 MB/s: con el volumen del ejemplo, la copia '
                                                 'termina cerca de las 03:14, dentro de la ventana de copias de '
                                                 '02:00 a 04:00).')
    otra = EJEMPLO['y'].replace('5163498,477', '5163498,5')
    assert _decision(metodo='posicion', y=otra).endswith('(por ejemplo, a 8 MB/s).')
    # El control del contador se ve también en la derivada en un punto desde la tabla.
    assert '<div class="fila-de-campos" data-metodos="posicion punto_tabla">' in pagina
    assert '<div class="campo-unidad" data-metodos="posicion">\n            <label for="campo-umbral">' in pagina


# ---------------------------------------------------------------------------
# Antes de decidir: los datos tienen que ser posibles en el escenario.
# Si no, la decisión no se toma y dice qué
# dato y por qué; el cálculo, la tabla y el gráfico se muestran igual.
# ---------------------------------------------------------------------------

# El contador del ejemplo menos 5 140 000 MB (la resta, hecha a mano): las
# mismas diferencias, pero negativo en las filas 1 a 5.
Y_NEGATIVO = ('-9517,883 -8814,781 -7089,879 -4745,224 -2024,670 923,878 4010,712 7181,420 10403,000 13655,436 '
              '16926,587 20209,090 23498,477')


def _neutra(respuesta, decision):
    """La respuesta con la decisión neutra: el texto, el destacado en aviso
    y el cálculo completo (tabla, gráfico y pasos), sin problemas."""
    assert respuesta['decision'] == decision
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['destacado']['detalle'].endswith('No se decide con estos datos: ver la decisión.') or (
        'No se decide con estos datos: ver la decisión.' in respuesta['destacado']['detalle'])
    assert len(respuesta['tabla']['filas']) > 0 and respuesta['grafico'] is not None and len(respuesta['pasos']) > 0
    assert contrato.revisar_valores(respuesta, True) is None


def test_un_umbral_que_no_es_positivo_no_decide():
    """El umbral es el de una tasa de transferencia: con −10 (o 0) no se
    decide (no puede decir "La tasa llega al umbral de -10 en x = 0
    (fila 1)")."""
    for umbral, texto in [('-10', '-10'), ('0', '0')]:
        respuesta = _respuesta(dict(EJEMPLO, metodo='posicion', umbral=umbral))
        _neutra(respuesta, 'No se decide con estos datos. El umbral es ' + texto
                + ': el de una tasa de transferencia tiene que ser positivo.')
        assert respuesta['problemas'] == []
    # Con contador o sin él: el umbral es de la tasa.
    assert _decision(metodo='posicion', umbral='-10', contador='no').startswith('No se decide con estos datos.')
    # Un umbral positivo sigue decidiendo.
    assert _decision(metodo='posicion', umbral='0,5').startswith('La tasa llega al umbral de 0,5 MB/s en x = 300 (fila 2)')


def test_un_contador_negativo_no_decide():
    """Un contador de bytes no puede ser negativo: por posición y en un punto
    desde la tabla, no se decide (las tasas son las del ejemplo). Si no es
    un contador, se decide como siempre."""
    ejemplo = [Decimal(v.replace(',', '.')) for v in EJEMPLO['y'].split(' ')]
    assert [Decimal(v.replace(',', '.')) for v in Y_NEGATIVO.split(' ')] == [v - 5140000 for v in ejemplo]
    motivo = ('El contador vale -9517,88 en x = 0 (fila 1), y hay 5 valores negativos: un contador de bytes no '
              'puede ser negativo.')
    _neutra(_respuesta(dict(EJEMPLO, metodo='posicion', y=Y_NEGATIVO)), 'No se decide con estos datos. ' + motivo)
    # Con el umbral negativo también, los dos motivos.
    assert _decision(metodo='posicion', y=Y_NEGATIVO, umbral='-10') == (
        'No se decide con estos datos. El umbral es -10: el de una tasa de transferencia tiene que ser positivo. '
        + motivo)
    _neutra(_respuesta(dict(EJEMPLO, metodo='punto_tabla', y=Y_NEGATIVO)), 'No se decide con estos datos. ' + motivo)
    assert _decision(metodo='posicion', y=Y_NEGATIVO, contador='no').startswith(
        'La tasa llega al umbral de 10 MB/s en x = 1500 (fila 6)')
    assert _decision(metodo='punto_tabla', y=Y_NEGATIVO, contador='no').startswith('En x₀ = 1500 la tasa es ≈ 10,099')


def test_la_funcion_de_la_derivada_es_un_contador_posible():
    """Desde la función (el contador del escenario), en los nodos que usa
    la fórmula: no puede ser negativa ni bajar, y la tasa no puede ser
    negativa. La centrada de 5 puntos en 1500 con h = 300 usa x = 900,
    1200, 1800 y 2100."""
    _neutra(_respuesta(dict(EJEMPLO, metodo='punto_funcion', f='x - 2000', exacta='')),
            'No se decide con estos datos. f(x) vale -1100 en x = 900, y hay 3 valores negativos: un contador de '
            'bytes no puede ser negativo.')
    _neutra(_respuesta(dict(EJEMPLO, metodo='punto_funcion', f='5000000 - x', exacta='')),
            'No se decide con estos datos. f(x) baja de 4,9991e+06 a 4,9988e+06 entre x = 900 y x = 1200: un '
            'contador de bytes no baja.')
    _neutra(_respuesta(dict(EJEMPLO, metodo='punto_funcion', formula='segunda', f='5 - x^2', exacta_segunda='')),
            'No se decide con estos datos. f(x) vale -1,44e+06 en x = 1200, y hay 3 valores negativos: un contador '
            'de bytes no puede ser negativo. f(x) baja de -1,44e+06 a -2,25e+06 entre x = 1200 y x = 1500: un '
            'contador de bytes no baja.')
    # Positiva y creciente, pero la centrada de 5 puntos da una tasa
    # negativa: e²¹ (en x₀ + 2h) le gana a 8·e¹⁸ (en x₀ + h).
    respuesta = _respuesta(dict(EJEMPLO, metodo='punto_funcion', f='exp(x/100)', exacta=''))
    assert respuesta['decision'].startswith('No se decide con esta derivada: da una tasa negativa, que un contador '
                                            'no puede tener, así que ≈ -')
    assert respuesta['decision'].endswith(' no es la tasa. Revisá f(x): en este problema es un contador, que no baja.')
    assert respuesta['destacado']['estado'] == vista.AVISO and respuesta['problemas'] == []
    # Un contador posible sigue decidiendo.
    assert _decision(metodo='punto_funcion', f='x^2', exacta='').startswith('En x₀ = 1500 la tasa es ≈ 3000')


def test_una_velocidad_o_un_volumen_negativos_no_deciden():
    """La integral es el volumen desde la velocidad: una velocidad negativa
    (en la tabla, con su fila; con la función, en un nodo) o un volumen que
    no es positivo no son posibles."""
    otra_yi = EJEMPLO['yi'].replace('6,953', '-6,953')
    _neutra(_respuesta(dict(EJEMPLO, metodo='trapecio_tabla', yi=otra_yi, exacto='')),
            'No se decide con estos datos. La velocidad vale -6,953 en x = 600 (fila 3): una velocidad de '
            'transferencia no puede ser negativa.')
    _neutra(_respuesta(dict(EJEMPLO, metodo='tramos', xi='0 300 700 900', yi='0 4 -7 8', exacto='')),
            'No se decide con estos datos. La velocidad vale -7 en x = 700 (fila 3): una velocidad de '
            'transferencia no puede ser negativa.')
    _neutra(_respuesta(dict(EJEMPLO, metodo='simpson_funcion', fi='sen(x/300)', exacto='')),
            _decision(metodo='simpson_funcion', fi='sen(x/300)', exacto=''))
    assert _decision(metodo='simpson_funcion', fi='sen(x/300)', exacto='').startswith(
        'No se decide con estos datos. f(x) vale ')
    _neutra(_respuesta(dict(EJEMPLO, metodo='trapecio_funcion', fi='-1', exacto='')),
            'No se decide con estos datos. f(x) vale -1 en x = 0, y hay 13 valores negativos: una velocidad de '
            'transferencia no puede ser negativa. El volumen da ≈ -3600: el de una copia tiene que ser positivo.')
    _neutra(_respuesta(dict(EJEMPLO, metodo='trapecio_funcion', fi='0', exacto='')),
            'No se decide con estos datos. El volumen da ≈ 0: el de una copia tiene que ser positivo.')
    # Valores posibles: se decide, y el ejemplo de cada método no cambia.
    assert _decision(metodo='simpson_funcion', fi='3').endswith('Queda margen en el cupo.')
    for metodo in METODOS_DE_LA_PAGINA:
        respuesta = _respuesta(dict(EJEMPLO, metodo=metodo))
        assert not respuesta['decision'].startswith('No se decide') and respuesta['destacado']['estado'] == vista.OK
