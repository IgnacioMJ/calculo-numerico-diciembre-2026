# racionales.py — Fracciones exactas con enteros y conversiones a double
# correctamente redondeadas.
#
# Qué hace: representa números racionales como pares de enteros y opera con
# ellos sin redondeo; pasa un double a su fracción exacta (leyendo sus bits) y
# una fracción a double, redondeando al más cercano y, en un empate, al de
# mantisa par.
# Por qué existe: MicroPython no trae `fractions`, ni `float.as_integer_ratio`,
# ni `int.bit_length`, ni `math.gcd`; además, según su código fuente, convierte
# los enteros grandes a float sin redondeo correcto (`mpz_as_float`, py/mpz.c)
# y compara enteros grandes con floats pasándolos antes a float. Este módulo
# hace esas cuentas con enteros, igual en CPython y en MicroPython.
# Fuente de las fórmulas: aritmética de fracciones y el formato binary64 de
# IEEE 754 (redondeo al más cercano, empates al par). No sale del material.
#
# Representación: una fracción es una tupla (numerador, denominador) de
# enteros, con denominador > 0 y ya reducida (máximo común divisor 1). El
# cero es (0, 1). Las funciones no usan métodos especiales (__add__, etc.),
# porque la prueba `ast` rechaza los nombres con doble guion bajo.

from .ieee754 import ErrorDeUso, descomponer, double_de_bits, EXPONENTE_MINIMO

# Cero y uno como fracciones.
CERO = (0, 1)
UNO = (1, 1)

# 2**53 y 2**52, los límites del significando de un double normal.
_DOS_53 = 1 << 53
_DOS_52 = 1 << 52


def mcd(a, b):
    """Máximo común divisor de dos enteros, por el algoritmo de Euclides.

    Parámetros: a y b, enteros (cualquier signo).
    Devuelve: un entero >= 0 (mcd(0, 0) = 0).
    """
    # Se trabaja con valores absolutos: el mcd no depende del signo.
    if a < 0:
        a = -a
    if b < 0:
        b = -b
    # Euclides: mcd(a, b) = mcd(b, a mod b), hasta que el resto es 0.
    while b != 0:
        a, b = b, a % b
    return a


def fraccion(numerador, denominador):
    """Arma la fracción numerador/denominador, reducida y con denominador > 0.

    Lanza ErrorDeUso si el denominador es 0 (es un error de programación:
    las divisiones por cero del cálculo se controlan antes).
    """
    if denominador == 0:
        raise ErrorDeUso('fracción con denominador 0')
    # El signo va siempre en el numerador.
    if denominador < 0:
        numerador = -numerador
        denominador = -denominador
    # Se divide por el máximo común divisor para dejarla reducida.
    divisor = mcd(numerador, denominador)
    if divisor > 1:
        numerador = numerador // divisor
        denominador = denominador // divisor
    return (numerador, denominador)


def de_entero(n):
    """Fracción exacta de un entero."""
    return (n, 1)


def de_decimal(mantisa, exponente):
    """Fracción exacta de mantisa * 10**exponente (mantisa y exponente enteros).

    La usa el lector de números: la cadena "-12,5e3" es -125 * 10**2.
    """
    if exponente >= 0:
        # Exponente no negativo: es un entero.
        return (mantisa * 10 ** exponente, 1)
    # Exponente negativo: denominador potencia de 10, y se reduce.
    return fraccion(mantisa, 10 ** (-exponente))


def de_double(x):
    """Fracción exacta del double finito x (el -0,0 da el cero (0, 1)).

    Lee los bits con struct (ieee754.descomponer), sin as_integer_ratio, que
    MicroPython no trae. Lanza ErrorDeUso si x es inf o NaN.
    """
    # |x| = significando * 2**exponente, con enteros exactos.
    es_negativo, significando, exponente, _ = descomponer(x)
    if es_negativo:
        significando = -significando
    if exponente >= 0:
        # Exponente no negativo: x es entero.
        return (significando << exponente, 1)
    # Exponente negativo: denominador 2**(-exponente). Para reducir alcanza
    # con quitar los factores 2 del significando (el denominador no tiene otros).
    denominador_exp = -exponente
    while denominador_exp > 0 and significando % 2 == 0 and significando != 0:
        significando = significando // 2
        denominador_exp -= 1
    if significando == 0:
        return CERO
    return (significando, 1 << denominador_exp)


def negativo(a):
    """Cambia el signo de una fracción."""
    return (-a[0], a[1])


def absoluto(a):
    """Valor absoluto de una fracción."""
    if a[0] < 0:
        return (-a[0], a[1])
    return a


def suma(a, b):
    """a + b exacta."""
    # a/b + c/d = (a·d + c·b)/(b·d), reducida al armarla.
    return fraccion(a[0] * b[1] + b[0] * a[1], a[1] * b[1])


def resta(a, b):
    """a - b exacta."""
    return fraccion(a[0] * b[1] - b[0] * a[1], a[1] * b[1])


def producto(a, b):
    """a · b exacta."""
    return fraccion(a[0] * b[0], a[1] * b[1])


def cociente(a, b):
    """a / b exacta. Lanza ErrorDeUso si b es 0 (se controla antes)."""
    if b[0] == 0:
        raise ErrorDeUso('división de fracciones por 0')
    # (a/b) / (c/d) = (a·d)/(b·c); fraccion() acomoda el signo.
    return fraccion(a[0] * b[1], a[1] * b[0])


def comparar(a, b):
    """Compara dos fracciones en forma exacta.

    Devuelve -1 si a < b, 0 si a == b y 1 si a > b.
    """
    # Con denominadores positivos, a/b < c/d equivale a a·d < c·b.
    izquierda = a[0] * b[1]
    derecha = b[0] * a[1]
    if izquierda < derecha:
        return -1
    if izquierda > derecha:
        return 1
    return 0


def maximo(a, b):
    """La mayor de dos fracciones."""
    if comparar(a, b) >= 0:
        return a
    return b


def es_cero(a):
    """True si la fracción vale 0."""
    return a[0] == 0


def cant_bits(n):
    """Cantidad de bits de un entero n >= 0 (0 tiene 0 bits), sin
    int.bit_length, que MicroPython no trae."""
    if n < 0:
        raise ErrorDeUso('cant_bits espera un entero no negativo')
    cantidad = 0
    # Primero se descuentan bloques de 64 bits, para que con enteros grandes
    # (miles de bits) el bucle no haga un desplazamiento por cada bit.
    while n >= 0x10000000000000000:
        n >>= 64
        cantidad += 64
    # Después, bit por bit (a lo sumo 64 vueltas).
    while n > 0:
        n >>= 1
        cantidad += 1
    return cantidad


def a_double(a):
    """Pasa una fracción al double más cercano (al par en un empate).

    Parámetros: a, una fracción (numerador, denominador).
    Devuelve: un float, o None si el valor redondeado no es finito
    (|a| >= 2**1024 - 2**970, el punto medio entre el mayor double y 2**1024).
    Un valor negativo que se redondea a 0 da -0,0, como en CPython.

    Se usa en el lector de números y en toda conversión de un valor
    exacto a double: nunca se pasa un entero grande a float con float().
    """
    numerador, denominador = a
    # El cero exacto es el 0,0 positivo.
    if numerador == 0:
        return 0.0
    # Se trabaja con el valor absoluto; el signo se aplica al final.
    es_negativo = numerador < 0
    if es_negativo:
        numerador = -numerador

    # 1) Se elige el exponente binario e para que q = piso(n / (d · 2**e))
    #    tenga 53 bits, o sea 2**52 <= q < 2**53.
    #    Si n tiene bn bits y d tiene bd bits, entonces
    #    2**(bn-bd-1) < n/d < 2**(bn-bd+1), y con e = bn - bd - 53,
    #    q queda entre 2**52 y 2**54 (después se corrige si pasó de 2**53).
    bn = cant_bits(numerador)
    bd = cant_bits(denominador)
    e = bn - bd - 53
    # Los subnormales tienen el exponente fijo en -1074: no puede ser menor.
    if e < EXPONENTE_MINIMO:
        e = EXPONENTE_MINIMO
    q, resto, divisor = _dividir_escalado(numerador, denominador, e)
    # Si q quedó con 54 bits, se sube el exponente una vez y se recalcula.
    # (Con el exponente fijado en -1074 no pasa: ahí n/d < 2**-1021 y q < 2**53.)
    if q >= _DOS_53:
        e += 1
        q, resto, divisor = _dividir_escalado(numerador, denominador, e)

    # 2) Redondeo al más cercano, con empates al par: se compara el doble del
    #    resto con el divisor (resto/divisor es la parte que se descarta).
    doble_resto = 2 * resto
    if doble_resto > divisor or (doble_resto == divisor and (q & 1) == 1):
        q += 1
    # Si al redondear q llegó a 2**53, se renormaliza: 2**53 · 2**e = 2**52 · 2**(e+1).
    if q == _DOS_53:
        q = _DOS_52
        e += 1

    # 3) Se arma el patrón de bits.
    if q < _DOS_52:
        # Subnormal (o cero, si q = 0): exponente guardado 0, fracción q.
        # Acá e vale -1074 seguro, porque solo así q puede tener menos de 53 bits.
        patron = q
    else:
        # Normal: el valor es q · 2**e = (1 + f/2**52) · 2**(e + 52), así que el
        # exponente guardado es e + 52 + 1023 = e + 1075 y la fracción q - 2**52.
        sesgado = e + 1075
        # Exponente guardado 2047 o más: el valor redondeado no es finito.
        if sesgado >= 0x7FF:
            return None
        patron = (sesgado << 52) | (q - _DOS_52)
    # El bit 63 es el signo (así un negativo que da 0 queda -0,0).
    if es_negativo:
        patron = patron | (1 << 63)
    return double_de_bits(patron)


def _dividir_escalado(numerador, denominador, e):
    """Calcula q = piso(n / (d · 2**e)) y su resto, con enteros.

    Devuelve (q, resto, divisor), con n' = q · divisor + resto, donde n' y el
    divisor son n y d escalados para que la división sea entre enteros.
    """
    if e >= 0:
        # Dividir por 2**e es multiplicar el denominador por 2**e.
        escalado = numerador
        divisor = denominador << e
    else:
        # Con e negativo, se multiplica el numerador por 2**(-e).
        escalado = numerador << (-e)
        divisor = denominador
    q = escalado // divisor
    return (q, escalado - q * divisor, divisor)


def a_double_finito(a):
    """Como a_double, pero lanza OverflowError si el resultado no es finito.

    Lo usan los cálculos exactos que alimentan al motor: un desborde ahí es
    "desbordamiento o resultado no numérico", que el motor atrapa como
    ArithmeticError.
    """
    resultado = a_double(a)
    if resultado is None:
        raise OverflowError('el valor exacto no es representable como double finito')
    return resultado


def comparar_con_double(a, x):
    """Compara la fracción a con el double finito x, en forma exacta.

    Devuelve -1, 0 o 1, como comparar(). Sirve para los umbrales y cotas que
    se comparan con fracciones.
    """
    return comparar(a, de_double(x))
