# ieee754.py — Bits de un double IEEE 754 (binary64) con enteros y struct.
#
# Qué hace: pasa un double a su patrón de 64 bits y al revés, lo descompone
# en signo, significando y exponente, y mide la distancia en ulp entre dos
# doubles. Lo usan racionales.py (fracciones exactas), numeros.py (lectura y
# formato) y la prueba de entornos (comparaciones bit a bit y "dentro de
# 1 ulp").
# Fuente de las fórmulas: el formato binary64 del estándar IEEE 754
# (1 bit de signo, 11 de exponente con sesgo 1023 y 52 de mantisa), que es
# el de la Unidad 1 del material (Clase 1). No usa nada propio del navegador.

import struct

# Constantes del formato binary64, escritas como enteros exactos.
BITS_MANTISA = 52                      # bits de la fracción guardada
SESGO = 1023                           # sesgo del exponente
EXPONENTE_MAXIMO = 0x7FF               # exponente guardado de inf y NaN
MASCARA_MANTISA = (1 << 52) - 1        # 52 unos: separa la fracción
BIT_IMPLICITO = 1 << 52                # el 1 que no se guarda en los normales
EXPONENTE_MINIMO = -1074               # exponente del bit menos significativo de un subnormal


class ErrorDeUso(Exception):
    """Error de programación al llamar a una función de este módulo
    (por ejemplo, pedir los bits de algo que no es un float). No es un
    error del cálculo: el motor lo informa como "error interno",
    y por eso no hereda de ArithmeticError ni de ValueError."""
    pass


def bits_de(x):
    """Devuelve el patrón de 64 bits del double x como entero de 0 a 2**64 - 1.

    Parámetros: x, un float de Python (double).
    Devuelve: un int con el patrón (bit 63 = signo).
    """
    # Se empaqueta el double en 8 bytes little-endian y se leen como entero
    # sin signo de 64 bits: es la misma memoria vista de otra forma.
    return struct.unpack('<Q', struct.pack('<d', x))[0]


def double_de_bits(patron):
    """Devuelve el double cuyo patrón de 64 bits es el entero dado.

    Parámetros: patron, un int de 0 a 2**64 - 1.
    Devuelve: un float.
    """
    # Al revés que bits_de: el entero se empaqueta como 8 bytes sin signo y
    # esos bytes se leen como double.
    return struct.unpack('<d', struct.pack('<Q', patron))[0]


def hex_de(x):
    """Devuelve el patrón de 64 bits de x como 16 cifras hexadecimales en
    minúscula (por ejemplo, "3fb999999999999a" para 0,1), el formato de los
    doubles en los casos de prueba JSON."""
    # Se toma el patrón entero y se pasa a hexadecimal con un bucle propio,
    # cifra por cifra desde la menos significativa, para no depender del
    # formato de enteros del entorno.
    patron = bits_de(x)
    cifras = '0123456789abcdef'
    salida = []
    # Se sacan exactamente 16 cifras, así quedan los ceros a la izquierda.
    for _ in range(16):
        salida.append(cifras[patron & 0xF])
        patron >>= 4
    # Las cifras salieron al revés (de la menos significativa a la más).
    salida.reverse()
    return ''.join(salida)


def double_de_hex(texto):
    """Devuelve el double cuyo patrón son las 16 cifras hexadecimales dadas
    (la inversa de hex_de). Se usa al leer los casos de prueba JSON."""
    # Se valida el largo antes de convertir: un patrón tiene 16 cifras.
    if len(texto) != 16:
        raise ErrorDeUso('un patrón de double tiene 16 cifras hexadecimales')
    patron = 0
    # Se arma el entero cifra por cifra, de la más significativa a la menos.
    for c in texto:
        if '0' <= c <= '9':
            valor = ord(c) - 48          # '0' es el código 48
        elif 'a' <= c <= 'f':
            valor = ord(c) - 87          # 'a' es el código 97 y vale 10
        else:
            raise ErrorDeUso('cifra hexadecimal no válida')
        patron = patron * 16 + valor
    return double_de_bits(patron)


def descomponer(x):
    """Descompone un double finito en sus partes enteras exactas.

    Devuelve una tupla (negativo, significando, exponente, sesgado):
      - negativo: True si el bit de signo vale 1 (también para -0,0);
      - significando: entero M >= 0 tal que |x| = M * 2**exponente
        (en un normal tiene 53 bits, con el 1 implícito; en un subnormal
        o en el cero, menos);
      - exponente: entero, de -1074 a 971;
      - sesgado: el exponente guardado (0 en subnormales y en el cero).
    Lanza ErrorDeUso si x es inf o NaN.
    """
    patron = bits_de(x)
    # El bit 63 es el signo.
    negativo = (patron >> 63) == 1
    # Los bits 52 a 62 son el exponente guardado (con sesgo).
    sesgado = (patron >> BITS_MANTISA) & EXPONENTE_MAXIMO
    # Los bits 0 a 51 son la fracción.
    fraccion = patron & MASCARA_MANTISA
    # Exponente 0x7FF: inf (fracción 0) o NaN (fracción no nula); no son finitos.
    if sesgado == EXPONENTE_MAXIMO:
        raise ErrorDeUso('inf o NaN no se pueden descomponer')
    if sesgado == 0:
        # Subnormal o cero: no hay 1 implícito y el exponente es el mínimo.
        return (negativo, fraccion, EXPONENTE_MINIMO, 0)
    # Normal: se agrega el 1 implícito; el valor es (2**52 + f) * 2**(e - 1075),
    # porque 1,f * 2**(e - 1023) = (2**52 + f) * 2**(e - 1023 - 52).
    return (negativo, fraccion | BIT_IMPLICITO, sesgado - SESGO - BITS_MANTISA, sesgado)


def es_finito(x):
    """True si x no es inf ni NaN (se mira el exponente guardado)."""
    # Un double es inf o NaN exactamente cuando su exponente guardado es 0x7FF.
    return ((bits_de(x) >> BITS_MANTISA) & EXPONENTE_MAXIMO) != EXPONENTE_MAXIMO


def es_subnormal(x):
    """True si x es subnormal: exponente guardado 0 y fracción no nula."""
    patron = bits_de(x)
    # Exponente 0 con fracción distinta de 0 es subnormal (con fracción 0 es el cero).
    return ((patron >> BITS_MANTISA) & EXPONENTE_MAXIMO) == 0 and (patron & MASCARA_MANTISA) != 0


def _orden_entero(x):
    """Pasa un double finito a un entero que respeta el orden de los doubles:
    si a < b, entonces _orden_entero(a) < _orden_entero(b), y dos doubles
    vecinos dan enteros consecutivos. El 0,0 y el -0,0 dan los dos 0."""
    patron = bits_de(x)
    # Los positivos ya están ordenados por su patrón (exponente y fracción
    # crecen juntos).
    if (patron >> 63) == 0:
        return patron
    # Los negativos se ordenan al revés: se quita el bit de signo y se cambia
    # el signo del entero, así -0,0 queda en 0 y los más negativos más abajo.
    return -(patron & ((1 << 63) - 1))


def distancia_ulp(a, b):
    """Cantidad de doubles que separan a de b (0 si son el mismo valor;
    1 si son vecinos). Se usa para la tolerancia de 1 ulp de las funciones
    inexactas frente a CPython en Linux.

    Parámetros: a y b, doubles finitos.
    Devuelve: un entero >= 0. Lanza ErrorDeUso si alguno no es finito.
    """
    # Las distancias con inf o NaN no tienen sentido para esta comparación.
    if not es_finito(a) or not es_finito(b):
        raise ErrorDeUso('distancia en ulp con un valor no finito')
    # La diferencia entre las posiciones ordenadas es la cantidad de pasos.
    diferencia = _orden_entero(a) - _orden_entero(b)
    # Valor absoluto con una comparación, sin abs() sobre enteros grandes
    # (abs también sirve, pero así queda explícito).
    if diferencia < 0:
        diferencia = -diferencia
    return diferencia
