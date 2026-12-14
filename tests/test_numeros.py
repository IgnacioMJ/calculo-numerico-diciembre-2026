# test_numeros.py — Pruebas de motor/numeros.py.
#
# Qué verifica:
#   - la lectura con la gramática estricta (casos escritos a mano) y que lo
#     que acepta dé los mismos bits que
#     float() de CPython;
#   - las cadenas de los doubles (la más corta de ida y vuelta, 17 y 15
#     cifras) contra repr, '%.17g' y '%.15g' de CPython;
#   - el valor exacto y el redondeo para mostrar contra decimal de CPython
#     (librería independiente, solo en pruebas);
#   - las sumas en bucle y las fórmulas de tolerancia contra
#     fractions.Fraction.
# Valores esperados: los de CPython (float, repr, %g, decimal, Fraction) y los
# ejemplos escritos a mano (2894,995 → "2894,99", 0,125 → "0,13", etc.).

import math
import random
import struct
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction

import pytest

from motor import numeros
from motor.ieee754 import bits_de, double_de_bits, ErrorDeUso


def leer(texto, separador='.'):
    """Atajo: lee con el separador dado y devuelve la Lectura."""
    return numeros.leer_numero(texto, separador)


def codigos(avisos):
    """Los códigos de una lista de Problemas de aviso (motor/problemas.py)."""
    return [aviso.codigo for aviso in avisos]


def bits_iguales(a, b):
    """True si dos doubles tienen el mismo patrón de bits (distingue -0,0)."""
    return bits_de(a) == bits_de(b)


def doubles_al_azar(generador, cantidad):
    """Doubles finitos al azar, desde patrones de 64 bits."""
    salida = []
    while len(salida) < cantidad:
        x = struct.unpack('<d', struct.pack('<Q', generador.getrandbits(64)))[0]
        if math.isfinite(x):
            salida.append(x)
    return salida


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('texto, separador, esperado', [
    ('0e400', '.', 0.0),          # todas las cifras 0: 0 sin mirar el exponente
    ('-0', '.', -0.0),            # -0 da -0,0, como en CPython
    ('-0,0', ',', -0.0),
    (',5', ',', 0.5),             # se acepta ",5" (como float(".5"))
    ('5,', ',', 5.0),             # y "5," (como float("5."))
    ('1e23', '.', 1e23),          # empate exacto entre dos doubles: va al par
    ('2.2250738585072011e-308', '.', 2.225073858507201e-308),
    ('+7', '.', 7.0),
])
def test_lectura_casos_fijos(texto, separador, esperado):
    """Casos de la gramática con su valor exacto."""
    lectura = leer(texto, separador)
    assert lectura.error is None
    assert bits_iguales(lectura.valor, esperado)


@pytest.mark.parametrize('texto', [
    ',', '-', ',e5', '1e', '1e+',                      # gramática incompleta
    '1_234', 'nan', 'inf', 'Infinity', '1 000',        # lo que float() acepta o no corresponde
    ' 12', '12 ', '\v12', '\f12',            # espacios no ASCII y \v, \f
    '１２', '\U0001d7cf\U0001d7d0',            # dígitos de ancho completo y matemáticos
    '1e400', '1,8e308', '1.8e308',                     # valores no finitos
    '1..2', '1.2.3', '--1', '1e5.5',
])
def test_lectura_rechaza(texto):
    """Cadenas que dan "número no válido" (con separador punto o coma según
    corresponda: "1,8e308" se prueba con coma)."""
    separador = ',' if texto == '1,8e308' else '.'
    lectura = leer(texto, separador)
    assert lectura.error == numeros.ERROR_NUMERO_NO_VALIDO
    assert lectura.valor is None


def test_lectura_avisos():
    """Avisos de la lectura: bordes quitados, leído como 0 y como subnormal."""
    lectura = leer('12\n')
    assert lectura.valor == 12.0 and codigos(lectura.avisos) == [numeros.AVISO_BORDES]
    lectura = leer('-1e-400')
    assert bits_iguales(lectura.valor, -0.0) and numeros.AVISO_LEIDO_COMO_CERO in codigos(lectura.avisos)
    lectura = leer('1e-310')
    assert lectura.valor == 1e-310 and numeros.AVISO_LEIDO_COMO_SUBNORMAL in codigos(lectura.avisos)
    lectura = leer('3e-324')       # redondea al menor subnormal: subnormal, no cero
    assert lectura.valor == 5e-324 and numeros.AVISO_LEIDO_COMO_SUBNORMAL in codigos(lectura.avisos)
    lectura = leer('2e-324')       # redondea a 0: se avisa
    assert lectura.valor == 0.0 and numeros.AVISO_LEIDO_COMO_CERO in codigos(lectura.avisos)


def test_lectura_tope_de_caracteres():
    """Más de 1000 caracteres: se rechaza sin revisar (el tope)."""
    assert leer('1' * 1000).error == numeros.ERROR_NUMERO_NO_VALIDO   # 1000 cifras: no finito
    assert leer('1' * 1001).error == numeros.ERROR_FUERA_DE_RANGO
    # Dentro del tope (993 caracteres) se lee: 10**-991 da 0 con el aviso.
    lectura = leer('0.' + '0' * 990 + '1')
    assert lectura.valor == 0.0 and numeros.AVISO_LEIDO_COMO_CERO in codigos(lectura.avisos)


def test_lectura_exponente_enorme_no_cuelga():
    """"1e999999999" se decide sin construir el entero."""
    assert leer('1e999999999').error == numeros.ERROR_NUMERO_NO_VALIDO
    assert bits_iguales(leer('-1e-999999999').valor, -0.0)


def test_lectura_igual_a_float_de_cpython():
    """En cadenas al azar dentro de la gramática (con hasta 40 cifras y
    exponentes de -400 a 400), el lector propio da los mismos bits que
    float() de CPython, salvo los no finitos, que el lector rechaza."""
    g = random.Random(7)
    for _ in range(20000):
        cifras = ''.join(g.choice('0123456789') for _ in range(g.randint(1, 40)))
        corte = g.randint(0, len(cifras))
        texto = g.choice(['', '-', '+']) + cifras[:corte] + g.choice(['.', '']) + cifras[corte:]
        if g.random() < 0.7:
            texto += g.choice('eE') + g.choice(['', '-', '+']) + str(g.randint(0, 400))
        esperado = float(texto)
        lectura = leer(texto)
        if math.isinf(esperado):
            assert lectura.error == numeros.ERROR_NUMERO_NO_VALIDO
        else:
            assert lectura.error is None, texto
            assert bits_iguales(lectura.valor, esperado), texto


def test_lectura_con_coma_igual_que_con_punto():
    """Con separador coma, la misma cadena da los mismos bits; el punto no
    es separador ahí (se rechaza)."""
    g = random.Random(8)
    for _ in range(2000):
        texto = repr(g.uniform(-1e6, 1e6))
        assert leer(texto.replace('.', ','), ',').valor == leer(texto).valor
    assert leer('1.5', ',').error == numeros.ERROR_NUMERO_NO_VALIDO


@pytest.mark.parametrize('texto, esperado', [
    ('42', 42), ('-7', -7), ('+0', 0), (' 12\n', 12),
])
def test_leer_entero_acepta(texto, esperado):
    """Enteros válidos con la gramática [+-]?d+."""
    lectura = numeros.leer_entero(texto)
    assert lectura.error is None and lectura.valor == esperado


@pytest.mark.parametrize('texto', ['4e1', '40,0', '40.0', '_12', '12_', '1_2',
                                   '١٢', '１２', '', '-', ' 12'])
def test_leer_entero_rechaza(texto):
    """"4e1" y "40,0" dan "número no válido: se espera un entero", y
    tampoco valen guiones bajos, dígitos no ASCII ni espacios Unicode."""
    lectura = numeros.leer_entero(texto)
    assert lectura.error == numeros.ERROR_NUMERO_NO_VALIDO
    assert lectura.problema.datos['causa'] == numeros.CAUSA_NO_ENTERO


# ---------------------------------------------------------------------------
# Cadenas de los doubles
# ---------------------------------------------------------------------------

def test_cadenas_iguales_a_cpython():
    """texto_mas_corto = repr, texto_17 = '%.17g' y texto_15 = '%.15g' de
    CPython, en doubles al azar (todos los exponentes) y en casos fijos."""
    g = random.Random(9)
    fijos = [0.0, -0.0, 0.1, 0.07, 1e23, 5e-324, 1e16, 1e15, 9999999999999998.0,
             0.0001, 0.00001, 2894.995, 1e22, 1e-7, 100.0, double_de_bits(0x7FEFFFFFFFFFFFFF)]
    # Números "redondos" (entero de 1 a 17 cifras por una potencia de 10),
    # que dan cadenas cortas; los que desbordan a inf se descartan.
    redondos = [float(f'{g.randint(1, 10 ** g.randint(1, 17))}e{g.randint(-300, 300)}') for _ in range(10000)]
    redondos = [x for x in redondos if math.isfinite(x)]
    for x in fijos + doubles_al_azar(g, 20000) + redondos:
        assert numeros.texto_mas_corto(x) == repr(x)
        assert numeros.texto_17(x) == '%.17g' % x
        assert numeros.texto_15(x) == '%.15g' % x


def test_con_separador():
    """El punto se cambia por la coma elegida; nada más cambia."""
    assert numeros.con_separador('-1.5e-07', ',') == '-1,5e-07'
    assert numeros.con_separador('12', ',') == '12'
    with pytest.raises(ErrorDeUso):
        numeros.con_separador('1.5', ';')


# ---------------------------------------------------------------------------
# Valor exacto y redondeo para mostrar
# ---------------------------------------------------------------------------

def test_valor_exacto_igual_a_decimal():
    """La expansión decimal completa es la de Decimal(x) de CPython."""
    assert numeros.valor_exacto(0.1, ',') == '0,1000000000000000055511151231257827021181583404541015625'
    g = random.Random(10)
    for x in doubles_al_azar(g, 2000):
        esperado = format(Decimal(x), 'f')
        # Decimal escribe "-0" y enteros sin punto, igual que valor_exacto.
        assert numeros.valor_exacto(x, '.') == esperado


def redondeo_decimal(x, decimales):
    """Redondeo de referencia: Decimal(x) exacto, ROUND_HALF_UP (empates
    alejándose del cero), y sin signo si da todo ceros."""
    with localcontext() as contexto:
        contexto.prec = 2000
        cuanto = Decimal(1).scaleb(-decimales)
        r = Decimal(x).quantize(cuanto, rounding=ROUND_HALF_UP)
        texto = format(r, 'f')
    if r == 0:
        texto = texto.lstrip('-')
    return texto


def test_redondear_decimales():
    """Ejemplos escritos a mano y comparación con decimal en valores al azar."""
    assert numeros.redondear_decimales(2894.995, 2, ',') == '2894,99'   # el double es 2894,99499…
    assert numeros.redondear_decimales(0.125, 2, ',') == '0,13'         # empate exacto: se aleja del 0
    assert numeros.redondear_decimales(-0.0, 3, '.') == '0.000'
    assert numeros.redondear_decimales(-0.0004, 3, '.') == '0.000'      # todo ceros: sin signo
    g = random.Random(11)
    for _ in range(5000):
        x = g.uniform(-1e6, 1e6) if g.random() < 0.5 else g.choice([0.5, 1.5, 2.5, -2.5, 0.125, 1.005])
        decimales = g.randint(0, 12)
        assert numeros.redondear_decimales(x, decimales, '.') == redondeo_decimal(x, decimales)


def significativas_decimal(x, cifras):
    """Referencia de redondear_significativas: '%#.<cifras>g' pero con el
    redondeo ROUND_HALF_UP sobre el valor exacto (con decimal)."""
    with localcontext() as contexto:
        contexto.prec = cifras
        contexto.rounding = ROUND_HALF_UP
        r = +Decimal(x)                              # redondea a 'cifras' cifras
    signo, digitos, exponente = r.as_tuple()
    texto_cifras = ''.join(str(d) for d in digitos).ljust(cifras, '0')[:cifras]
    exp10 = len(digitos) + exponente - 1             # exponente decimal del primer dígito
    if -4 <= exp10 < cifras:
        decpt = exp10 + 1
        if decpt <= 0:
            cuerpo = '0.' + '0' * (-decpt) + texto_cifras
        elif decpt >= len(texto_cifras):
            cuerpo = texto_cifras + '0' * (decpt - len(texto_cifras))
        else:
            cuerpo = texto_cifras[:decpt] + '.' + texto_cifras[decpt:]
    else:
        cuerpo = texto_cifras[0] + ('.' + texto_cifras[1:] if cifras > 1 else '')
        cuerpo += ('e-' if exp10 < 0 else 'e+') + ('%02d' % abs(exp10))
    return ('-' if signo else '') + cuerpo


def test_redondear_significativas():
    """Conserva los ceros significativos y redondea alejándose del cero."""
    assert numeros.redondear_significativas(1.5, 3, ',') == '1,50'
    assert numeros.redondear_significativas(0.0, 3, ',') == '0,00'
    g = random.Random(12)
    for _ in range(5000):
        x = g.uniform(-1, 1) * 10.0 ** g.randint(-12, 12)
        if x == 0.0:
            continue
        cifras = g.randint(1, 17)
        assert numeros.redondear_significativas(x, cifras, '.') == significativas_decimal(x, cifras), (x, cifras)


# ---------------------------------------------------------------------------
# Sumas en bucle
# ---------------------------------------------------------------------------

def test_sumar_en_bucle():
    """El bucle simple de izquierda a derecha desde 0,0: [0,1]*10 da
    0,9999999999999999 (sum() de CPython 3.12+ da 1,0)."""
    assert numeros.sumar([0.1] * 10) == 0.9999999999999999
    assert numeros.sumar([]) == 0.0
    total = 0.0
    valores = [1e16, 1.0, -1e16, 3.5]
    for v in valores:
        total = total + v
    assert numeros.sumar(valores) == total
    assert numeros.sumar_productos([1.0, 2.0], [3.0, 4.0]) == 11.0
    with pytest.raises(ErrorDeUso):
        numeros.sumar_productos([1.0], [1.0, 2.0])


# ---------------------------------------------------------------------------
# Tolerancias, con fracciones exactas
# ---------------------------------------------------------------------------

def F(x):
    """Fraction exacta de un double."""
    return Fraction(x)


def test_tolerancias_contra_fraction():
    """Cada fórmula de tolerancia, calculada con Fraction de CPython."""
    rtol, atol = 1e-12, 1e-15
    # Valores inventados: p y q, la resta p − q con 11 cifras (d, como la
    # muestra una planilla) y con 15 (d2).
    p, q, d, d2 = 0.734512906627418, 0.712038449135267, 0.022474457492, 0.0224744574921509
    assert numeros.tolerancia_valor(p, rtol, atol) == ((F(rtol) * abs(F(p)) + F(atol)).numerator,
                                                       (F(rtol) * abs(F(p)) + F(atol)).denominator)
    esperado = 2 * F(rtol) * max(abs(F(p)), abs(F(q))) + 2 * F(atol) + F(rtol) * max(abs(F(d)), abs(F(d2)))
    assert numeros.tolerancia_resta(p, q, d, d2, rtol, atol) == (esperado.numerator, esperado.denominator)
    delta_d = esperado
    r, r2 = 0.0192, 0.019200000001
    dp = F(rtol) * abs(F(p)) + F(atol)
    esperado = (delta_d + abs(F(r)) * dp) / (abs(F(p)) - dp) + F(rtol) * max(abs(F(r)), abs(F(r2)))
    obtenido = numeros.tolerancia_cociente((delta_d.numerator, delta_d.denominator), p, r, r2, rtol, atol)
    assert obtenido == (esperado.numerator, esperado.denominator)
    # Si δp >= |p|, el cociente no se compara (None).
    assert numeros.tolerancia_cociente((0, 1), 1e-16, r, r2, rtol, atol) is None
    x, derivada, m = 0.92, -3.5, 12.0
    esperado = F(rtol) * (abs(F(x) * F(derivada)) + abs(F(m))) + F(atol) * abs(F(derivada))
    assert numeros.tolerancia_fx(x, derivada, m, rtol, atol) == (esperado.numerator, esperado.denominator)
    fila, x_hat, b = [4.0, -1.0, 0.5], [0.25, 1.5, -2.0], 3.0
    esperado = (F(rtol) * (abs(F(b)) + sum(abs(F(a) * F(v)) for a, v in zip(fila, x_hat)))
                + F(atol) * sum(abs(F(a)) for a in fila))
    assert numeros.tolerancia_residuo(b, fila, x_hat, rtol, atol) == (esperado.numerator, esperado.denominator)
    esperado = F(rtol) * 250
    assert numeros.rtol_acumulada(rtol, 250) == (esperado.numerator, esperado.denominator)


def test_dentro_de_tolerancia_y_caso_limite():
    """La comparación con la tolerancia y la regla de los casos límite
    (|sitio − EMA| <= |sitio − otro|) con fracciones exactas."""
    tolerancia = numeros.tolerancia_valor(1.0, 1e-12, 1e-15)
    assert numeros.dentro_de_tolerancia(1.0 + 1e-13, 1.0, tolerancia)
    assert not numeros.dentro_de_tolerancia(1.0 + 1e-11, 1.0, tolerancia)
    # Diferencia 7,589e-7 contra EMA 1e-5: lejos del EMA, no es caso límite.
    assert not numeros.es_caso_limite(7.589e-7, 7.5890001e-7, 1e-5)
    # El EMA cae entre los dos valores: caso límite.
    assert numeros.es_caso_limite(1.0000001e-5, 0.9999999e-5, 1e-5)
    # Valores idénticos: solo cuenta si son iguales al EMA.
    assert numeros.es_caso_limite(1e-5, 1e-5, 1e-5)
    assert not numeros.es_caso_limite(2e-5, 2e-5, 1e-5)


# ---------------------------------------------------------------------------
# "Exportar para Excel": texto_15_para_excel
# ---------------------------------------------------------------------------

def _referencia_excel(x):
    """Lo mismo con CPython (solo en la prueba): '%.15g', float() y
    comparaciones de doubles. Con 15 cifras, el redondeo a double conserva
    el orden respecto de 10**308 y de 2,2251·10⁻³⁰⁸ (los decimales de 15
    cifras vecinos de esos bordes caen en doubles distintos)."""
    texto = '%.15g' % x
    leido = float(texto)
    absoluto = abs(leido)
    return texto, leido == x, absoluto >= 1e308 or (0.0 < absoluto < 2.2251e-308)


def test_texto_15_para_excel_contra_cpython():
    generador = random.Random(2026)
    valores = [0.0, 5e-324, 2.2250738585072014e-308, 2.225073858507201e-308, 2.2251e-308, 2.2250999999999997e-308,
               1e308, 9.99999999999999e307, 1.7976931348623157e308, 0.1 + 0.2, 0.3, 1e23, 2.0 ** 53,
               2.0 ** -1022, 2.0 ** 1023, 1.0, 0.5, 1e-5, 123456789012345.67]
    # Las potencias de 2 normales y sus vecinos (el paso de abajo es la mitad).
    for k in range(-1022, 1024, 37):
        p = 2.0 ** k
        valores.extend([p, double_de_bits(bits_de(p) - 1)])
    # Patrones de 64 bits al azar (todos los exponentes, también subnormales).
    while len(valores) < 50000:
        patron = generador.getrandbits(64)
        x = double_de_bits(patron)
        if math.isfinite(x):
            valores.append(x)
    for x in valores:
        for v in (x, -x):
            assert numeros.texto_15_para_excel(v) == _referencia_excel(v), v


# ---------------------------------------------------------------------------
# cambiar_separador (proyecto .json)
# ---------------------------------------------------------------------------

def test_cambiar_separador_lee_igual_con_el_otro_separador():
    """Leer cambiar_separador(t) con punto da lo mismo que leer t con coma
    (y al revés): el mismo valor (bits), el mismo problema (código y causa)
    y los mismos avisos. Con textos al azar de cifras, separadores, signos,
    exponentes, espacios y letras, y con números reales escritos con coma."""
    generador = random.Random(2027)
    alfabeto = '0123456789,.eE+- \t_xinfa'
    textos = ['1,5', '1.5', '1,234', '1.234,5', '-0', '1e5', '1,5e-3', ',5', '5,', '1,,5', '1.5.3', '  2,5 ',
              '1e400', '4,9e-324', '2,4703282292062327e-324', '']
    for _ in range(60000):
        textos.append(''.join(generador.choice(alfabeto) for _ in range(generador.randint(1, 8))))
    for _ in range(20000):
        textos.append(repr(generador.uniform(-1e6, 1e6)).replace('.', ','))

    def clave(lectura):
        problema = lectura.problema
        return (None if lectura.valor is None else bits_de(lectura.valor),
                None if problema is None else (problema.codigo, problema.datos.get('causa')),
                [aviso.codigo for aviso in lectura.avisos])
    for texto in textos:
        otro = numeros.cambiar_separador(texto)
        assert clave(numeros.leer_numero(texto, ',')) == clave(numeros.leer_numero(otro, '.')), texto
        assert clave(numeros.leer_numero(texto, '.')) == clave(numeros.leer_numero(otro, ',')), texto
