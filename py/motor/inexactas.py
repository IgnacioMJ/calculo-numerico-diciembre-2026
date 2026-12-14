# inexactas.py — Única puerta a las operaciones que no están obligadas a
# redondear correctamente, con su contador.
#
# Qué hace: envuelve `**` entre floats y las funciones de math que IEEE 754 no
# obliga a redondear correctamente (sin, cos, tan, exp, log, log10), y cuenta
# cada llamada. Con el contador, el ejecutor de casos sabe qué campos de un
# resultado son exactos (el contador no avanzó desde que empezó el cálculo)
# y cuáles se comparan con tolerancia entre entornos. Las
# exactas (sqrt, fabs, floor, ceil, trunc, copysign, isfinite, isinf, isnan)
# no pasan por acá.
#
# Hay dos contadores: el del cálculo, que ven los campos que alimentan el
# método, y uno aparte para lo que solo se muestra (la cota logarítmica de
# bisección, las cifras confiables), que es un campo propio.
#
# No controla el dominio ni atrapa excepciones: eso lo hace quien llama (el
# intérprete de expresiones), antes y después de cada operación.
# La prueba ast rechaza `**`, pow y estas funciones de math fuera de
# este módulo. Ningún valor de acá se guarda en caché entre casos.

import math

# Contadores: [0] el del cálculo, [1] el de lo que solo se muestra.
# Una lista y no dos variables, para poder cambiarlos sin "global".
_cuentas = [0, 0]


def contador(aparte=False):
    """Cantidad de llamadas inexactas hechas hasta ahora (la del cálculo o,
    con aparte=True, la de lo que solo se muestra)."""
    return _cuentas[1 if aparte else 0]


def _contar(aparte):
    """Suma una llamada al contador que corresponda."""
    _cuentas[1 if aparte else 0] += 1


def potencia(base, exponente, aparte=False):
    """base ** exponente entre floats (usa el pow de la biblioteca C, que no
    redondea correctamente)."""
    _contar(aparte)
    return base ** exponente


def seno(x, aparte=False):
    """math.sin(x), en radianes."""
    _contar(aparte)
    return math.sin(x)


def coseno(x, aparte=False):
    """math.cos(x), en radianes."""
    _contar(aparte)
    return math.cos(x)


def tangente(x, aparte=False):
    """math.tan(x), en radianes."""
    _contar(aparte)
    return math.tan(x)


def exponencial(x, aparte=False):
    """math.exp(x)."""
    _contar(aparte)
    return math.exp(x)


def logaritmo(x, aparte=False):
    """math.log(x), el logaritmo natural (ln del sitio)."""
    _contar(aparte)
    return math.log(x)


def logaritmo10(x, aparte=False):
    """math.log10(x)."""
    _contar(aparte)
    return math.log10(x)
