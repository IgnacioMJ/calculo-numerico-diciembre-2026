# generador_casos.py — Casos al azar de la prueba de entornos.
#
# Qué hace: arma, con el generador PCG32 del motor (solo enteros), las cadenas
# que se leen como números y los doubles que se pasan a texto, más los casos
# difíciles fijos. Como el generador es de enteros, los casos son
# idénticos en CPython, MicroPython y Pyodide, y la corrida de CPython sirve
# de referencia para las otras dos sin guardar los casos en un archivo.
# Cubre la lectura de números en al menos 100.000 cadenas al azar más
# casos difíciles, y las cadenas de 17 y 15 cifras y la más corta.
# Es código de prueba (tests/navegador/): corre en los tres entornos, así que
# usa solo lo que trae MicroPython, pero no forma parte del motor.

from motor import racionales
from motor.datos import Pcg32
from motor.ieee754 import double_de_bits, es_finito, descomponer

# Cifras para armar cadenas.
_CIFRAS = '0123456789'


def _texto_entero(n):
    """Texto decimal de un entero (exacto en los tres entornos)."""
    return str(n)


def cadena_al_azar(g):
    """Una cadena decimal al azar: de 1 a 25 cifras, con punto en el 70 %
    de los casos, exponente de -340 a 320 en el 80 % y signo menos en el 50 %."""
    largo = 1 + g.entero_hasta(25)
    cifras = ''.join([_CIFRAS[g.entero_hasta(10)] for _ in range(largo)])
    if g.entero_hasta(10) < 7:
        # Punto en una posición al azar (puede quedar al principio o al final).
        pos = g.entero_hasta(largo + 1)
        cifras = cifras[:pos] + '.' + cifras[pos:]
    if g.entero_hasta(10) < 8:
        exponente = g.entero_hasta(661) - 340
        cifras = cifras + 'e' + _texto_entero(exponente)
    if g.entero_hasta(2) == 1:
        cifras = '-' + cifras
    return cifras


def double_al_azar(g):
    """Un double finito al azar, desde un patrón de 64 bits al azar
    (cubre todos los exponentes, subnormales incluidos)."""
    while True:
        patron = (g.siguiente_32() << 32) | g.siguiente_32()
        x = double_de_bits(patron)
        if es_finito(x):
            return x


def _decimal_exacto_cientifico(numerador, denominador, cifras_max):
    """Texto en notación científica del valor exacto num/den (> 0), con a lo
    sumo cifras_max cifras significativas (cortando, no redondeando).
    Devuelve (texto, exacto): exacto es True si no hubo que cortar."""
    # Exponente decimal q con 10**q <= v < 10**(q+1).
    q = 0
    # Estimación gruesa con la cantidad de bits y corrección exacta.
    q = ((racionales.cant_bits(numerador) - racionales.cant_bits(denominador)) * 30103) // 100000
    while _menor_que_potencia(numerador, denominador, q):
        q -= 1
    while not _menor_que_potencia(numerador, denominador, q + 1):
        q += 1
    # Cifras: piso(v · 10**(cifras_max - 1 - q)).
    k = cifras_max - 1 - q
    if k >= 0:
        escalado = numerador * 10 ** k
        d = denominador
    else:
        escalado = numerador
        d = denominador * 10 ** (-k)
    c = escalado // d
    exacto = (escalado - c * d) == 0
    texto = _texto_entero(c)
    # Se quitan los ceros a la derecha.
    fin = len(texto)
    while fin > 1 and texto[fin - 1] == '0':
        fin -= 1
    texto = texto[:fin]
    mantisa = texto[0]
    if len(texto) > 1:
        mantisa = mantisa + '.' + texto[1:]
    return (mantisa + 'e' + _texto_entero(q), exacto)


def _menor_que_potencia(numerador, denominador, q):
    """True si num/den < 10**q."""
    if q >= 0:
        return numerador < denominador * 10 ** q
    return numerador * 10 ** (-q) < denominador


def cadenas_de_empate(g):
    """Cadenas difíciles alrededor del punto medio entre un double al azar y
    el siguiente: el punto medio exacto (un empate, que se redondea al par) y
    el mismo cortado (no redondeado) a 20, 25 y 40 cifras, que queda por
    debajo del empate, solo y con un 1 agregado al final. El 1 lo deja
    apenas por encima del valor cortado: casi siempre sigue por debajo del
    empate, y queda por encima solo cuando la cifra siguiente del empate es
    0 (más o menos 1 de cada 10). Son las de más de 19 cifras
    significativas."""
    x = double_al_azar(g)
    if x < 0.0:
        x = -x
    if x == 0.0:
        return []
    _, significando, exponente, _ = descomponer(x)
    # Punto medio con el siguiente: (2M + 1) · 2**(e - 1), como fracción.
    numerador = 2 * significando + 1
    e = exponente - 1
    if e >= 0:
        num, den = numerador << e, 1
    else:
        num, den = numerador, 1 << (-e)
    salida = []
    texto, exacto = _decimal_exacto_cientifico(num, den, 800)
    if exacto and len(texto) <= 1000:
        salida.append(texto)
    for cifras in (20, 25, 40):
        corto, _ = _decimal_exacto_cientifico(num, den, cifras)
        # Se agrega un 1 al final de la mantisa: queda apenas por encima
        # del valor cortado, cerca del empate.
        mantisa, exp = corto.split('e')
        if '.' not in mantisa:
            mantisa = mantisa + '.'
        salida.append(mantisa + '1e' + exp)
        salida.append(corto)
    return salida


# Cadenas difíciles fijas: empates, bordes de los subnormales y
# del mayor double, más de 19 cifras, y casos que tienen que rechazarse.
CADENAS_FIJAS = [
    '1e23', '0.1', '0.3', '0.07', '2894.995',
    '8.98846567431158e307', '1.7976931348623157e308', '1.7976931348623158e308',
    '1.7976931348623159e308', '179769313486231580793728971405301e276',
    '2.2250738585072011e-308', '2.2250738585072012e-308', '2.2250738585072014e-308',
    '4.9406564584124654e-324', '2.4703282292062327e-324', '2.4703282292062328e-324',
    '9007199254740993', '9007199254740992.5', '9007199254740993.0000000000000000001',
    '123456789012345678901234567890', '0.000000000000000000000000000000001',
    '1' + '0' * 300, '1' + '0' * 308, '1' + '0' * 309,
    '0.' + '0' * 320 + '1', '0.' + '0' * 330 + '1',
    '3.141592653589793238462643383279502884197169399375105820974944',
    '0e400', '-0', '-0.0', '-1e-400', '1.8e308', '1e-310', '1e400', '1e-400',
    '5.', '.5', '-.5e-3', '+12.5E+3',
]

# Cadenas que la gramática estricta tiene que rechazar, con el
# separador punto. "12\n" se lee 12 con el aviso de bordes.
CADENAS_RECHAZO = [
    ' 12', '12 ', '\v12', '\f12', '１２', '\U0001d7cf\U0001d7d0',
    '1_234.5', 'nan', 'inf', 'Infinity', '-inf', '1 2', '1,5', '.', '-', '.e5',
    '1e', '1e+', '', ' ', '1e5.0', '--1', '+-1', '0x10', '1d5',
]


def cadenas_lector(cantidad, semilla):
    """Lista de 'cantidad' cadenas para la prueba del lector: primero las
    fijas y las de rechazo (67), y después sorteos hasta completar la
    cantidad. Cada sorteo da una cadena al azar (9 de cada 10) o el grupo de
    hasta 7 cadenas de empate de cadenas_de_empate (1 de cada 10), así que
    en cadenas quedan cerca de 56 % al azar y 44 % de empate: con las
    semillas 5000 a 5017 y 10.000 por lote, 100.132 al azar (se piden al
    menos 100.000), 78.662 de empate y 1206 fijas (las mismas 67 en cada
    lote). Si se piden menos que las fijas, van solo las fijas."""
    g = Pcg32(semilla)
    salida = list(CADENAS_FIJAS) + list(CADENAS_RECHAZO) + ['12\n', ' 7 ', '\t-3.5\r\n']
    while len(salida) < cantidad:
        if g.entero_hasta(10) == 0:
            for c in cadenas_de_empate(g):
                salida.append(c)
        else:
            salida.append(cadena_al_azar(g))
    # Se recorta al pedido (las de empate vienen de a varias), pero las
    # fijas y las de rechazo van siempre, aunque se pidan menos.
    base = len(CADENAS_FIJAS) + len(CADENAS_RECHAZO) + 3
    if len(salida) > cantidad:
        salida = salida[:max(cantidad, base)]
    return salida


# Doubles fijos para el formato: algunos ejemplos y bordes del formato.
def doubles_fijos():
    """Doubles difíciles para las cadenas: se leen con el lector propio
    desde texto, así no dependen del float() del entorno."""
    from motor import numeros
    textos = ['0.1', '1e23', '5e-324', '0.07', '562949953421312.25', '562949953421312.75',
              '123456789012345.625', '1234567890123445', '2.2250738585072014e-308',
              '1.7976931348623157e308', '1e16', '1e15', '9999999999999998', '0.0001', '0.00001',
              '2894.995', '0.3', '9007199254740993', '1e22', '1e-7', '100', '0.5', '-0.0',
              '0', '4.35', '0.29999999999999999', '1.23456789012345e-300', '1e-323']
    salida = []
    for t in textos:
        salida.append(numeros.leer_numero(t, '.').valor)
    return salida


def doubles_formato(cantidad, semilla):
    """Lista de doubles para la prueba de formato: los fijos y, hasta
    'cantidad', mitad desde patrones de bits al azar y mitad "redondos"
    (un entero de 1 a 17 cifras por una potencia de 10), que dan cadenas cortas."""
    from motor import numeros
    g = Pcg32(semilla)
    salida = doubles_fijos()
    while len(salida) < cantidad:
        if g.entero_hasta(2) == 0:
            salida.append(double_al_azar(g))
        else:
            cifras = 1 + g.entero_hasta(17)
            mantisa = g.entero_hasta(10 ** cifras)
            exponente = g.entero_hasta(600) - 300
            texto = _texto_entero(mantisa) + 'e' + _texto_entero(exponente)
            lectura = numeros.leer_numero(texto, '.')
            if lectura.valor is not None:
                salida.append(lectura.valor)
    return salida[:cantidad]


def doubles_en_intervalo(g, cantidad, a, b):
    """'cantidad' doubles a + (b - a)·u, con u uniforme en [0, 1) de PCG32.
    Las operaciones son +, - y ×, que dan los mismos bits en todo entorno."""
    salida = []
    ancho = b - a
    for _ in range(cantidad):
        salida.append(a + ancho * g.uniforme())
    return salida


def doubles_positivos_al_azar(g, cantidad):
    """'cantidad' doubles positivos finitos desde patrones de bits al azar."""
    salida = []
    while len(salida) < cantidad:
        x = double_al_azar(g)
        if x > 0.0:
            salida.append(x)
    return salida


# ---------------------------------------------------------------------------
# Expresiones para la paridad del intérprete
# ---------------------------------------------------------------------------

# Casos fijos: (expresión con coma decimal, x). Cubren la precedencia, el
# dominio y el desborde, y funciones inexactas en puntos difíciles.
EXPRESIONES_FIJAS = [
    ('-2^2', 0.0), ('2^3^2', 0.0), ('2^-2*3', 0.0), ('(-8)^(1/3)', 0.0), ('x^0,5', -8.0),
    ('exp(710)', 0.0), ('exp(709,8)', 0.0), ('exp(-1000)', 0.0), ('9^9^9', 0.0),
    ('(1+5,6e33)^18', 0.0), ('0,5^(-2000)', 0.0), ('(-2)^1e20', 0.0), ('(-2)^3', 0.0),
    ('x^0', 0.0), ('0^(-1)', 0.0), ('ln(x)', 0.0), ('ln(x)', -1.0), ('log10(x)', 0.0),
    ('sqrt(x)', -1.0), ('sqrt(x)', 2.0), ('1/x', 0.0), ('raiz3(64)', 0.0), ('raiz3(x-0,3)', 0.0),
    ('signo(x)*abs(x)^(1/9)', -0.5), ('1e308*10', 0.0), ('1e308+1e308', 0.0),
    ('tan(x)', 1.5707963267948966), ('sin(1e22)', 0.0), ('cos(x)^2+sin(x)^2', 0.7),
    ('x^3-2*x-5', 2.0945514815423265), ('exp(x)-2', 0.6931471805599453),
    ('100*(1+x)^18+5*((1+x)^18-1)/x-1000', 0.05), ('x*1e10-1e10', 1.0),
    ('1e-400+x', 1.0), ('2x', 0.0), ('max(1;2)', 0.0), ('1.5', 0.0), ('x+', 0.0), ('1e400', 0.0),
]


def expresiones_de_anidamiento():
    """Las expresiones límite: 50 paréntesis, 50 "sin(", 25 niveles de
    −(…) y 50 potencias encadenadas valen; con uno más, no."""
    salida = []
    for n in [50, 51]:
        salida.append(('(' * n + 'x' + ')' * n, 2.0))
        salida.append(('sin(' * n + 'x' + ')' * n, 0.5))
        salida.append(('x' + '^x' * n, 1.0))
    for n in [25, 26]:
        salida.append(('-(' * n + 'x' + ')' * n, 3.0))
    return salida


def _expresion_al_azar(g, profundidad):
    """Una expresión al azar (con coma decimal) armada con PCG32: literales
    k,5, x, signo, funciones de un argumento y las cinco operaciones. Todas
    las elecciones salen de enteros de PCG32, así que es la misma en todo
    entorno. Sin recursión: se arma con una pila de tareas."""
    funciones = ['sin', 'cos', 'tan', 'exp', 'ln', 'sqrt', 'abs', 'raiz3', 'log10', 'signo']
    operadores = ['+', '-', '*', '/', '^']
    # Cada tarea es [profundidad restante]; los textos armados van a 'hechos'.
    pila = [('armar', profundidad)]
    hechos = []
    while len(pila) > 0:
        tarea = pila.pop()
        if tarea[0] == 'armar':
            nivel = tarea[1]
            eleccion = g.entero_hasta(10)
            if nivel == 0 or eleccion < 3:
                if g.entero_hasta(2) == 0:
                    hechos.append('x')
                else:
                    hechos.append(_texto_entero(1 + g.entero_hasta(9)) + ',5')
            elif eleccion < 4:
                pila.append(('signo', 0))
                pila.append(('armar', nivel - 1))
            elif eleccion < 6:
                pila.append(('funcion', funciones[g.entero_hasta(len(funciones))]))
                pila.append(('armar', nivel - 1))
            else:
                pila.append(('binaria', operadores[g.entero_hasta(len(operadores))]))
                pila.append(('armar', nivel - 1))
                pila.append(('armar', nivel - 1))
        elif tarea[0] == 'signo':
            hechos.append('-(' + hechos.pop() + ')')
        elif tarea[0] == 'funcion':
            hechos.append(tarea[1] + '(' + hechos.pop() + ')')
        else:
            b = hechos.pop()
            a = hechos.pop()
            hechos.append('(' + a + ')' + tarea[1] + '(' + b + ')')
    return hechos[0]


def expresiones_al_azar(cantidad, semilla):
    """'cantidad' pares (expresión, x) al azar, con x en [−3, 3)."""
    g = Pcg32(semilla)
    salida = []
    for _ in range(cantidad):
        texto = _expresion_al_azar(g, 4)
        x = -3.0 + 6.0 * g.uniforme()
        salida.append((texto, x))
    return salida
