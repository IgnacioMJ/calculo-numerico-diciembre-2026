# test_racionales.py — Pruebas de motor/racionales.py y motor/ieee754.py.
#
# Qué verifica: las fracciones con enteros (que reemplazan a fractions, que
# MicroPython no trae) contra fractions.Fraction de CPython (librería
# independiente, solo en pruebas), y el paso de fracción a double
# correctamente redondeado (al par en un empate) contra la división de
# enteros de CPython, que redondea correctamente (Fraction.__float__).
# Valores esperados: los de Fraction y float de CPython, y los bordes de
# IEEE 754 (el mayor double, el menor subnormal, el umbral 2**1024 - 2**970).

import math
import random
import struct
from fractions import Fraction

import pytest

from motor import racionales
from motor.ieee754 import (ErrorDeUso, bits_de, double_de_bits, hex_de, double_de_hex,
                           descomponer, es_subnormal, distancia_ulp)

# Mayor double finito y menor subnormal positivo.
MAYOR = double_de_bits(0x7FEFFFFFFFFFFFFF)
MENOR_SUBNORMAL = double_de_bits(1)


def fraccion_de(f):
    """Pasa una Fraction de CPython a la tupla (numerador, denominador)."""
    return (f.numerator, f.denominator)


def doubles_al_azar(generador, cantidad):
    """Doubles finitos al azar, desde patrones de 64 bits (todos los
    exponentes, subnormales incluidos)."""
    salida = []
    while len(salida) < cantidad:
        x = struct.unpack('<d', struct.pack('<Q', generador.getrandbits(64)))[0]
        if math.isfinite(x):
            salida.append(x)
    return salida


def test_mcd_igual_a_math_gcd():
    """El algoritmo de Euclides da lo mismo que math.gcd de CPython."""
    g = random.Random(1)
    for _ in range(2000):
        a = g.getrandbits(g.randint(1, 300)) * g.choice([1, -1])
        b = g.getrandbits(g.randint(1, 300)) * g.choice([1, -1])
        assert racionales.mcd(a, b) == math.gcd(a, b)


def test_fraccion_reducida_y_con_denominador_positivo():
    """fraccion(n, d) reduce y deja el signo en el numerador, como Fraction."""
    assert racionales.fraccion(6, -4) == (-3, 2)
    assert racionales.fraccion(0, -7) == (0, 1)
    with pytest.raises(ErrorDeUso):
        racionales.fraccion(1, 0)


def test_de_double_igual_a_fraction():
    """De double a fracción exacta: igual a Fraction(x), en doubles al azar."""
    g = random.Random(2)
    for x in doubles_al_azar(g, 5000) + [0.0, -0.0, MAYOR, MENOR_SUBNORMAL, 0.1, -2.5]:
        assert racionales.de_double(x) == fraccion_de(Fraction(x))


def test_operaciones_iguales_a_fraction():
    """Suma, resta, producto, cociente y comparación contra Fraction."""
    g = random.Random(3)
    for _ in range(3000):
        a = Fraction(g.randint(-10 ** 30, 10 ** 30), g.randint(1, 10 ** 20))
        b = Fraction(g.randint(-10 ** 30, 10 ** 30), g.randint(1, 10 ** 20))
        fa, fb = fraccion_de(a), fraccion_de(b)
        assert racionales.suma(fa, fb) == fraccion_de(a + b)
        assert racionales.resta(fa, fb) == fraccion_de(a - b)
        assert racionales.producto(fa, fb) == fraccion_de(a * b)
        if b != 0:
            assert racionales.cociente(fa, fb) == fraccion_de(a / b)
        assert racionales.comparar(fa, fb) == (a > b) - (a < b)
        assert racionales.maximo(fa, fb) == fraccion_de(max(a, b))


def test_cant_bits_igual_a_bit_length():
    """cant_bits reemplaza a int.bit_length (que MicroPython no trae)."""
    g = random.Random(4)
    for n in [0, 1, 2, 3, 2 ** 64 - 1, 2 ** 64, 2 ** 64 + 1] + [g.getrandbits(g.randint(1, 3000)) for _ in range(500)]:
        assert racionales.cant_bits(n) == n.bit_length()


def test_a_double_correctamente_redondeado():
    """Fracción a double: el más cercano, al par en un empate. Se compara con
    float(Fraction), que en CPython redondea correctamente."""
    g = random.Random(5)
    for _ in range(5000):
        # Numeradores y denominadores de tamaños muy distintos, para cubrir
        # normales, subnormales, el cero por underflow y el desborde.
        f = Fraction(g.getrandbits(g.randint(1, 1200)) * g.choice([1, -1]),
                     g.getrandbits(g.randint(1, 1200)) + 1)
        try:
            esperado = float(f)
        except OverflowError:
            esperado = None
        obtenido = racionales.a_double(fraccion_de(f))
        if esperado is None:
            assert obtenido is None
        else:
            assert obtenido is not None and bits_de(obtenido) == bits_de(esperado)


def test_a_double_empates_al_par():
    """Puntos medios exactos entre dos doubles: van al de mantisa par."""
    g = random.Random(6)
    for x in doubles_al_azar(g, 3000):
        if x == 0.0 or abs(x) == MAYOR:
            continue
        siguiente = double_de_bits(bits_de(x) + 1)
        medio = (Fraction(x) + Fraction(siguiente)) / 2
        obtenido = racionales.a_double(fraccion_de(medio))
        # El de patrón par (último bit 0) es el que tiene mantisa par.
        par = x if bits_de(x) % 2 == 0 else siguiente
        assert bits_de(obtenido) == bits_de(par)


def test_a_double_umbral_no_finito():
    """El umbral de desborde: desde 2**1024 - 2**970 no es finito; justo debajo
    redondea al mayor double. Un negativo que da 0 queda -0,0."""
    umbral = (2 ** 1024 - 2 ** 970, 1)
    assert racionales.a_double(umbral) is None
    assert racionales.a_double((-(2 ** 1024 - 2 ** 970), 1)) is None
    justo_debajo = racionales.fraccion(2 * (2 ** 1024 - 2 ** 970) - 1, 2)
    assert racionales.a_double(justo_debajo) == MAYOR
    negativo_chico = racionales.a_double((-1, 2 ** 1100))
    assert negativo_chico == 0.0 and math.copysign(1.0, negativo_chico) == -1.0
    with pytest.raises(OverflowError):
        racionales.a_double_finito(umbral)


def test_comparar_con_double():
    """Comparación exacta de una fracción con un double (sin pasar la
    fracción a float): 2**53 + 1 es mayor que 2.0**53."""
    assert racionales.comparar_con_double((2 ** 53 + 1, 1), 2.0 ** 53) == 1
    assert racionales.comparar_con_double((1, 10), 0.1) == -1     # 0,1 guardado es un poco más
    assert racionales.comparar_con_double((0, 1), -0.0) == 0


def test_ieee754_bits_y_hex():
    """Ida y vuelta de bits y del texto hexadecimal, y la distancia en ulp."""
    assert hex_de(0.1) == '3fb999999999999a'
    assert double_de_hex('3fb999999999999a') == 0.1
    assert hex_de(-0.0) == '8000000000000000'
    assert distancia_ulp(1.0, double_de_bits(bits_de(1.0) + 1)) == 1
    assert distancia_ulp(-0.0, 0.0) == 0
    assert distancia_ulp(-MENOR_SUBNORMAL, MENOR_SUBNORMAL) == 2
    assert es_subnormal(MENOR_SUBNORMAL) and not es_subnormal(1.0)
    assert descomponer(-1.5)[0] is True
    with pytest.raises(ErrorDeUso):
        descomponer(float('inf'))
