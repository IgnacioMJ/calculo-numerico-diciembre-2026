# numeros.py — Lectura de números con gramática estricta, conversión a texto
# con enteros, redondeo para mostrar, sumas en bucle y tolerancias.
#
# Qué hace:
#   - lee números escritos por el usuario (o de un CSV) con el separador
#     decimal elegido, revisando la gramática carácter por carácter y
#     convirtiendo con enteros al double más cercano (al par en un empate),
#     sin float();
#   - lee enteros con la gramática [+-]?d+, sin int() sobre el texto;
#   - pasa un double a texto con enteros: la cadena más corta de ida y vuelta
#     (la de repr de CPython) y las de 17 y 15 cifras (las de '%.17g' y
#     '%.15g'), sin repr ni el formato del entorno;
#   - muestra el valor exacto de un double y lo redondea para mostrar, al más
#     cercano y con empates alejándose del cero, como en papel;
#   - suma floats con un bucle explícito de izquierda a derecha;
#   - da las fórmulas de tolerancia para comparar con las planillas,
#     calculadas con fracciones exactas.
# Es el único módulo del motor que pasa números a texto: la prueba `ast`
# rechaza repr, format, str, % con cadenas y f-strings fuera de acá.
# Fuente: la definición de la cadena más corta es la que usa repr en CPython
# (verificada contra repr en las pruebas).

from . import racionales
from . import resultado as r
from .ieee754 import ErrorDeUso, descomponer, es_finito, es_subnormal
from .problemas import Problema

# ---------------------------------------------------------------------------
# Constantes y códigos
# ---------------------------------------------------------------------------

# Separadores decimales que admite la página.
SEPARADORES = (',', '.')

# Tope de largo de un número, una expresión o un texto.
MAX_CARACTERES = 1000

# Caracteres que se quitan de los bordes: solo espacio, tabulación, CR y LF
# ASCII. strip() sin argumentos quitaría otros, distintos en cada entorno.
BORDES = ' \t\r\n'

# Códigos de error y de aviso de la lectura: los de las listas cerradas,
# registrados en motor/resultado.py.
ERROR_NUMERO_NO_VALIDO = r.NUMERO_NO_VALIDO
ERROR_FUERA_DE_RANGO = r.FUERA_DE_RANGO
AVISO_BORDES = r.BORDES_QUITADOS
AVISO_LEIDO_COMO_CERO = r.LEIDO_COMO_CERO
AVISO_LEIDO_COMO_SUBNORMAL = r.LEIDO_COMO_SUBNORMAL

# Causas de "número no válido" (van en los datos del Problema; el texto lo
# arma el catálogo de py/ui/catalogo.py).
CAUSA_SIN_CIFRAS = 'sin cifras'                    # la mantisa no tiene cifras
CAUSA_EXPONENTE_SIN_CIFRAS = 'exponente sin cifras'  # "1e", "1e+"
CAUSA_CARACTER = 'carácter no válido'              # con la posición y el carácter
CAUSA_NO_FINITO = 'no finito'                      # "1e400", "1,8e308"
CAUSA_NO_ENTERO = 'no entero'                      # leer_entero con "4e1" o "40,0"
CAUSA_LARGO = 'largo'                              # más de MAX_CARACTERES

# Límites para decidir sin construir el entero: si la cadena vale
# D·10**E con D de n cifras, |valor| está entre 10**(n+E-1) y 10**(n+E).
# Con n + E > 310 no es finito; con n + E < -330 es menor que 2**-1075 y da 0.
_LIMITE_NO_FINITO = 310
_LIMITE_CERO = -330

# Potencias de 10 ya calculadas (son enteros exactos; se guardan para no
# recalcularlas). No es un dict de resultados del cálculo: son constantes.
_POTENCIAS_10 = [1]


def _potencia_10(k):
    """10**k como entero exacto, para k >= 0."""
    # Se extiende la lista hasta k multiplicando por 10 (enteros exactos).
    while len(_POTENCIAS_10) <= k:
        _POTENCIAS_10.append(_POTENCIAS_10[-1] * 10)
    return _POTENCIAS_10[k]


# ---------------------------------------------------------------------------
# Lectura de números
# ---------------------------------------------------------------------------

class Lectura:
    """Resultado de leer un texto como número.

    Atributos:
      texto: el texto original, tal como se escribió;
      separador: el separador decimal con el que se leyó (',' o '.');
      valor: el float (o int, en leer_entero) leído, o None si hubo error;
      problema: None, o el Problema del error (motor/problemas.py) con el
                código ERROR_NUMERO_NO_VALIDO o ERROR_FUERA_DE_RANGO y sus
                datos: 'causa' (una de las CAUSA_*), 'texto' y, según la
                causa, 'posicion' y 'caracter' o 'tope' y 'largo';
      error: el código del problema, o None (atajo de problema.codigo);
      avisos: lista de Problemas de aviso (bordes, leído como 0 o como
              subnormal), cada uno con el 'texto' en sus datos.
    """

    def __init__(self, texto, separador, valor, problema, avisos):
        self.texto = texto
        self.separador = separador
        self.valor = valor
        self.problema = problema
        self.error = None if problema is None else problema.codigo
        self.avisos = avisos


def _aviso(codigo, texto):
    """Problema de aviso de la lectura (lista de advertencias)."""
    return Problema(r.ADVERTENCIA, codigo, '', {'texto': texto})


def _demasiado_largo(texto, separador):
    """Lectura con el error de tope de largo: la cadena no se mira."""
    datos = {'causa': CAUSA_LARGO, 'tope': MAX_CARACTERES, 'largo': len(texto)}
    return Lectura(texto, separador, None,
                   Problema(r.ERROR_VALIDACION, ERROR_FUERA_DE_RANGO, r.VARIANTE_LARGO, datos), [])


def _es_cifra(c):
    """True si c es una cifra ASCII de 0 a 9 (no str.isdigit, que en CPython
    acepta cifras de otros alfabetos, como '١' o '１')."""
    return '0' <= c <= '9'


def leer_numero(texto, separador, con_signo=True):
    """Lee un número real con la gramática estricta.

    Gramática (s = separador elegido, d = cifra ASCII):
        [+-]?(d+(s d*)?|s d+)([eE][+-]?d+)?
    El signo inicial solo se admite si con_signo es True (en las celdas y en
    el CSV; en el intérprete los literales van sin signo).

    Parámetros:
      texto: el texto escrito (str);
      separador: ',' o '.';
      con_signo: si se admite un signo al principio.
    Devuelve: una Lectura. Errores posibles: "número no válido" (gramática o
    valor no finito) y "parámetro fuera de rango" (más de 1000 caracteres).
    Avisos posibles: espacios de los bordes quitados, leído como 0, leído
    como subnormal.
    """
    if separador not in SEPARADORES:
        raise ErrorDeUso('separador decimal no válido')
    avisos = []
    # Tope: una cadena larga se rechaza sin revisarla.
    if len(texto) > MAX_CARACTERES:
        return _demasiado_largo(texto, separador)
    # Se quitan solo los bordes ASCII y, si cambió algo, se avisa.
    limpio = texto.strip(BORDES)
    if len(limpio) != len(texto):
        avisos.append(_aviso(AVISO_BORDES, texto))
    # Cuántos caracteres se quitaron a la izquierda: las posiciones de los
    # errores se cuentan en el texto tal como se escribió.
    corrimiento = len(texto) - len(texto.lstrip(BORDES))

    largo = len(limpio)
    i = 0
    negativo = False
    # Signo opcional (solo si se admite).
    if con_signo and i < largo and (limpio[i] == '+' or limpio[i] == '-'):
        negativo = limpio[i] == '-'
        i += 1

    # Mantisa: cifras con a lo sumo un separador.
    cifras = []              # cifras de la mantisa, en orden, sin el separador
    decimales = 0            # cuántas cifras van después del separador
    vio_separador = False
    while i < largo:
        c = limpio[i]
        if _es_cifra(c):
            cifras.append(c)
            # Las cifras después del separador corren el exponente.
            if vio_separador:
                decimales += 1
        elif c == separador and not vio_separador:
            vio_separador = True
        else:
            # Cualquier otro carácter termina la mantisa.
            break
        i += 1
    # La mantisa necesita al menos una cifra ("," o "-" solos no valen). Si
    # la cortó un carácter que no corresponde ("１２", "x", " 12" con un
    # espacio no separable), se informa ese carácter con su posición, que
    # explica mejor el error que "faltan cifras".
    if len(cifras) == 0:
        if i < largo:
            return _no_valido(texto, separador, avisos,
                              {'causa': CAUSA_CARACTER, 'posicion': corrimiento + i + 1, 'caracter': limpio[i]})
        return _no_valido(texto, separador, avisos, {'causa': CAUSA_SIN_CIFRAS})

    # Exponente opcional: e o E, signo opcional y al menos una cifra.
    exponente = 0
    if i < largo and (limpio[i] == 'e' or limpio[i] == 'E'):
        i += 1
        exponente_negativo = False
        if i < largo and (limpio[i] == '+' or limpio[i] == '-'):
            exponente_negativo = limpio[i] == '-'
            i += 1
        inicio = i
        # Se arma el exponente con un bucle propio (sin int() sobre el texto).
        while i < largo and _es_cifra(limpio[i]):
            exponente = exponente * 10 + (ord(limpio[i]) - 48)
            i += 1
        # "1e" y "1e+" no tienen cifras en el exponente.
        if i == inicio:
            return _no_valido(texto, separador, avisos, {'causa': CAUSA_EXPONENTE_SIN_CIFRAS})
        if exponente_negativo:
            exponente = -exponente

    # Tiene que haberse consumido todo: si sobra algo, la cadena no cumple.
    if i != largo:
        return _no_valido(texto, separador, avisos,
                          {'causa': CAUSA_CARACTER, 'posicion': corrimiento + i + 1, 'caracter': limpio[i]})

    # Se saltean los ceros a la izquierda de la mantisa.
    primero = 0
    while primero < len(cifras) and cifras[primero] == '0':
        primero += 1
    # Si todas las cifras son 0, el valor es 0 con el signo de la cadena, sin
    # aviso y sin mirar el exponente ("0e400" da 0; "-0" da -0,0).
    if primero == len(cifras):
        if negativo:
            return Lectura(texto, separador, -0.0, None, avisos)
        return Lectura(texto, separador, 0.0, None, avisos)

    # También se quitan los ceros a la derecha: cada uno sube el exponente en 1
    # y así el entero D es más chico (no cambia el valor).
    ultimo = len(cifras)
    while cifras[ultimo - 1] == '0':
        ultimo -= 1
    n = ultimo - primero                            # cifras de D, sin ceros a los lados
    exponente_final = exponente - decimales + (len(cifras) - ultimo)

    # Decisión sin construir el entero: |valor| está entre 10**(n+E-1) y 10**(n+E).
    if n + exponente_final > _LIMITE_NO_FINITO:
        return _no_valido(texto, separador, avisos, {'causa': CAUSA_NO_FINITO})
    if n + exponente_final < _LIMITE_CERO:
        avisos.append(_aviso(AVISO_LEIDO_COMO_CERO, texto))
        if negativo:
            return Lectura(texto, separador, -0.0, None, avisos)
        return Lectura(texto, separador, 0.0, None, avisos)

    # Se arma D con un bucle de enteros, cifra por cifra.
    mantisa = 0
    for k in range(primero, ultimo):
        mantisa = mantisa * 10 + (ord(cifras[k]) - 48)
    if negativo:
        mantisa = -mantisa
    # Valor exacto como fracción, y su double más cercano (al par en un empate).
    valor = racionales.a_double(racionales.de_decimal(mantisa, exponente_final))
    # None: el redondeo da 2**1024 o más ("1,8e308").
    if valor is None:
        return _no_valido(texto, separador, avisos, {'causa': CAUSA_NO_FINITO})
    # Un número distinto de 0 que da 0 o un subnormal se avisa.
    if valor == 0.0:
        avisos.append(_aviso(AVISO_LEIDO_COMO_CERO, texto))
    elif es_subnormal(valor):
        avisos.append(_aviso(AVISO_LEIDO_COMO_SUBNORMAL, texto))
    return Lectura(texto, separador, valor, None, avisos)


def _no_valido(texto, separador, avisos, datos):
    """Arma la Lectura de un "número no válido" con sus datos (la causa y,
    según la causa, la posición y el carácter); agrega el texto."""
    datos['texto'] = texto
    return Lectura(texto, separador, None, Problema(r.ERROR_VALIDACION, ERROR_NUMERO_NO_VALIDO, '', datos),
                   avisos)


def leer_entero(texto):
    """Lee un entero con la gramática [+-]?d+.

    Se usa para el máximo de iteraciones, n, N, k, el grado y la semilla.
    "4e1" y "40,0" dan "número no válido: se espera un entero". No usa int()
    sobre el texto: en CPython acepta cifras no ASCII y espacios Unicode, y
    MicroPython saltea '_' (py/parsenum.c).

    Devuelve: una Lectura con valor int (o el error), sin separador (None).
    """
    avisos = []
    if len(texto) > MAX_CARACTERES:
        return _demasiado_largo(texto, None)
    limpio = texto.strip(BORDES)
    if len(limpio) != len(texto):
        avisos.append(_aviso(AVISO_BORDES, texto))
    largo = len(limpio)
    i = 0
    negativo = False
    # Signo opcional.
    if i < largo and (limpio[i] == '+' or limpio[i] == '-'):
        negativo = limpio[i] == '-'
        i += 1
    inicio = i
    valor = 0
    # Cifras ASCII, acumuladas con un bucle de enteros.
    while i < largo and _es_cifra(limpio[i]):
        valor = valor * 10 + (ord(limpio[i]) - 48)
        i += 1
    # Sin cifras, o con algo después de las cifras: no es un entero.
    if i == inicio or i != largo:
        return _no_valido(texto, None, avisos, {'causa': CAUSA_NO_ENTERO})
    if negativo:
        valor = -valor
    return Lectura(texto, None, valor, None, avisos)


# ---------------------------------------------------------------------------
# Conversión de un double a texto
# ---------------------------------------------------------------------------

def _entero_a_texto(n):
    """Texto decimal de un entero (exacto en los dos entornos)."""
    return str(n)


def _exponente_decimal(numerador, denominador):
    """Para una fracción positiva v, el entero q con 10**q <= v < 10**(q+1).

    Se estima con la cantidad de bits (log10(2) ≈ 0,30103) y se corrige con
    comparaciones exactas, así el resultado no depende de ningún logaritmo.
    """
    # Estimación: log10(v) ≈ (bits(num) - bits(den)) · 0,30103, con enteros.
    estimado = ((racionales.cant_bits(numerador) - racionales.cant_bits(denominador))
                * 30103) // 100000
    q = estimado
    # Se baja q mientras 10**q > v.
    while _comparar_con_potencia(numerador, denominador, q) < 0:
        q -= 1
    # Se sube q mientras 10**(q+1) <= v.
    while _comparar_con_potencia(numerador, denominador, q + 1) >= 0:
        q += 1
    return q


def _comparar_con_potencia(numerador, denominador, q):
    """Compara la fracción positiva num/den con 10**q: -1, 0 o 1."""
    if q >= 0:
        izquierda = numerador
        derecha = denominador * _potencia_10(q)
    else:
        izquierda = numerador * _potencia_10(-q)
        derecha = denominador
    if izquierda < derecha:
        return -1
    if izquierda > derecha:
        return 1
    return 0


def _escalar(numerador, denominador, p):
    """Devuelve (num', den') con num'/den' = (num/den) / 10**p, sin perder
    nada (multiplicando el denominador o el numerador por la potencia)."""
    if p >= 0:
        return (numerador, denominador * _potencia_10(p))
    return (numerador * _potencia_10(-p), denominador)


def _piso(numerador, denominador):
    """Parte entera (piso) de una fracción con numerador >= 0."""
    return numerador // denominador


def _techo(numerador, denominador):
    """Techo de una fracción con numerador >= 0 y denominador > 0."""
    return (numerador + denominador - 1) // denominador


def _cifras_mas_cortas(x):
    """Para un double x > 0 finito, la cadena más corta de ida y vuelta.

    Devuelve (c, p): el decimal elegido vale c · 10**p, con c entero > 0.

    Definición: la menor cantidad k de cifras significativas con
    la que algún decimal cae dentro del intervalo de redondeo de x (los números
    que se leen como x); entre los de k cifras, el más cercano al valor exacto;
    si dos quedan a la misma distancia, el de última cifra par.
    El intervalo va del punto medio con el double anterior al punto medio con
    el siguiente; sus extremos entran si la mantisa de x es par (un empate se
    redondea al par).
    """
    _, significando, exponente, sesgado = descomponer(x)
    # Todo se expresa en unidades de 2**(exponente-2), para que los puntos
    # medios (a media ulp, o a un cuarto en el borde de una potencia de 2)
    # sean enteros: x = 4M, alto = 4M + 2, bajo = 4M - 2.
    valor4 = 4 * significando
    alto4 = valor4 + 2
    # En una potencia de 2 normal (fracción 0 y exponente guardado > 1), el
    # double anterior está a la mitad de distancia: el punto medio de abajo
    # queda a un cuarto de ulp.
    if significando == (1 << 52) and sesgado > 1:
        bajo4 = valor4 - 1
    else:
        bajo4 = valor4 - 2
    # Los extremos entran si la mantisa es par (empates al par al leer).
    extremos_incluidos = (significando % 2) == 0

    # Denominador común: 2**(2 - exponente) si es positivo; si no, se
    # multiplica el numerador.
    desplazamiento = exponente - 2
    if desplazamiento >= 0:
        # v·2**desplazamiento es entero: v corrido a la izquierda, sobre 1.
        def fraccion_de(v):
            return (v << desplazamiento, 1)
    else:
        # v·2**desplazamiento = v/2**(−desplazamiento): v sobre esa potencia.
        def fraccion_de(v):
            return (v, 1 << (-desplazamiento))
    num_x, den_x = fraccion_de(valor4)
    num_alto, den_alto = fraccion_de(alto4)
    num_bajo, den_bajo = fraccion_de(bajo4)

    # Exponente decimal de la primera cifra de x: 10**q <= x < 10**(q+1).
    q = _exponente_decimal(num_x, den_x)

    def rango_de_candidatos(k):
        """Para k cifras (último dígito en 10**p, p = q - k + 1), el rango de
        enteros c con c·10**p dentro del intervalo de redondeo."""
        p = q - k + 1
        nb, db = _escalar(num_bajo, den_bajo, p)
        na, da = _escalar(num_alto, den_alto, p)
        if extremos_incluidos:
            # Extremos incluidos: c >= bajo/10**p y c <= alto/10**p.
            c_min = _techo(nb, db)
            c_max = _piso(na, da)
        else:
            # Extremos excluidos: c > bajo/10**p y c < alto/10**p.
            c_min = _piso(nb, db) + 1
            c_max = _techo(na, da) - 1
        return (p, c_min, c_max)

    # Búsqueda binaria de la menor k con algún candidato: la condición es
    # monótona (si hay un decimal de k cifras, también lo hay de k + 1, con
    # un 0 más), y con 17 cifras siempre hay uno.
    menor, mayor = 1, 17
    while menor < mayor:
        medio = (menor + mayor) // 2
        _, c_min, c_max = rango_de_candidatos(medio)
        if c_min <= c_max:
            mayor = medio
        else:
            menor = medio + 1
    p, c_min, c_max = rango_de_candidatos(menor)

    # Entre los candidatos, el más cercano a x/10**p (empates: c par).
    nx, dx = _escalar(num_x, den_x, p)
    c0 = nx // dx
    resto = nx - c0 * dx
    if 2 * resto < dx:
        cercanos = [c0]
    elif 2 * resto > dx:
        cercanos = [c0 + 1]
    else:
        # Empate exacto: los dos están a la misma distancia.
        cercanos = [c0, c0 + 1]
    # Se descartan los que quedan fuera del intervalo.
    validos = []
    for c in cercanos:
        if c_min <= c <= c_max:
            validos.append(c)
    if len(validos) == 0:
        # El más cercano quedó afuera: el mejor dentro del rango es el borde
        # más próximo (x/10**p está dentro del rango, así que es c_min o c_max).
        if cercanos[0] < c_min:
            return (c_min, p)
        return (c_max, p)
    if len(validos) == 2:
        # Empate dentro del rango: el de última cifra par.
        if validos[0] % 2 == 0:
            return (validos[0], p)
        return (validos[1], p)
    return (validos[0], p)


def _normalizar(c, p):
    """De c·10**p (c > 0) a (cifras, exponente): las cifras sin ceros a la
    derecha y el exponente decimal de la primera cifra."""
    texto = _entero_a_texto(c)
    # Exponente de la primera cifra: c tiene len(texto) cifras.
    exponente = p + len(texto) - 1
    # Se quitan los ceros a la derecha (no cambian el valor).
    fin = len(texto)
    while fin > 1 and texto[fin - 1] == '0':
        fin -= 1
    return (texto[:fin], exponente)


def _texto_exponente(exponente):
    """Exponente en el formato de CPython: 'e', signo y al menos 2 cifras."""
    if exponente < 0:
        signo = '-'
        exponente = -exponente
    else:
        signo = '+'
    cifras = _entero_a_texto(exponente)
    if len(cifras) < 2:
        cifras = '0' + cifras
    return 'e' + signo + cifras


def texto_mas_corto(x):
    """La representación más corta de ida y vuelta de x, igual a repr(x) de
    CPython (con punto decimal): "0.1", "1e+23", "5e-324", "1000000000000000.0".

    Formato de repr: notación científica si la primera cifra está en
    10**q con q + 1 <= -4 o q + 1 > 16; si no, notación fija con ".0" si es
    entero. Lanza ErrorDeUso si x no es finito (el motor nunca muestra inf ni
    NaN como resultado).
    """
    if not es_finito(x):
        raise ErrorDeUso('no se pasa a texto un valor no finito')
    negativo = descomponer(x)[0]
    signo = '-' if negativo else ''
    # El cero (con su signo) es un caso aparte.
    if x == 0.0:
        return signo + '0.0'
    c, p = _cifras_mas_cortas(-x if negativo else x)
    cifras, exponente = _normalizar(c, p)
    # decpt es la posición del punto: valor = 0.cifras · 10**decpt.
    decpt = exponente + 1
    if decpt <= -4 or decpt > 16:
        # Científica: una cifra, punto y las demás (si hay), y el exponente.
        mantisa = cifras[0]
        if len(cifras) > 1:
            mantisa = mantisa + '.' + cifras[1:]
        return signo + mantisa + _texto_exponente(exponente)
    return signo + _fija_con_punto_cero(cifras, decpt)


def _fija_con_punto_cero(cifras, decpt):
    """Notación fija de 0.cifras·10**decpt, con ".0" si queda entero."""
    if decpt <= 0:
        # Menor que 1: "0." y los ceros que faltan antes de las cifras.
        return '0.' + '0' * (-decpt) + cifras
    if decpt >= len(cifras):
        # Entero: las cifras, los ceros que faltan y ".0".
        return cifras + '0' * (decpt - len(cifras)) + '.0'
    # Con parte entera y decimal.
    return cifras[:decpt] + '.' + cifras[decpt:]


def _redondear_a_cifras(numerador, denominador, cifras, al_par):
    """Redondea la fracción positiva num/den a 'cifras' cifras significativas.

    al_par=True: al más cercano, empates al par (como '%.17g' de CPython).
    al_par=False: al más cercano, empates alejándose del cero (para mostrar).
    Devuelve (c, p) con el valor redondeado = c·10**p y c de 'cifras' cifras.
    """
    q = _exponente_decimal(numerador, denominador)
    p = q - cifras + 1
    n, d = _escalar(numerador, denominador, p)
    c = n // d
    doble_resto = 2 * (n - c * d)
    if doble_resto > d:
        c += 1
    elif doble_resto == d:
        # Empate exacto: al par, o alejándose del cero (hacia arriba en |x|).
        if not al_par or (c % 2) == 1:
            c += 1
    # Si al redondear se pasó a una cifra más (99,96 → 100,0), se corrige.
    if c == _potencia_10(cifras):
        c = c // 10
        p += 1
    return (c, p)


def texto_g(x, cifras):
    """Texto de x con 'cifras' cifras significativas, igual a
    '%.<cifras>g' % x de CPython: redondeo al par en un empate, sin ceros a la
    derecha, y notación científica si el exponente es < -4 o >= cifras.
    texto_g(x, 17) es la cadena de la exportación común y
    texto_g(x, 15) la de "exportar para Excel".
    """
    return _texto_g_y_cifras(x, cifras)[0]


def _texto_g_y_cifras(x, cifras):
    """texto_g(x, cifras) y el valor redondeado como (c, p), con
    |redondeado| = c·10**p y c de 'cifras' cifras ((0, 0) si x es cero)."""
    if not es_finito(x):
        raise ErrorDeUso('no se pasa a texto un valor no finito')
    if cifras < 1:
        raise ErrorDeUso('hace falta al menos una cifra significativa')
    negativo = descomponer(x)[0]
    signo = '-' if negativo else ''
    # '%g' del cero da "0" (y "-0" para -0,0).
    if x == 0.0:
        return (signo + '0', 0, 0)
    numerador, denominador = racionales.absoluto(racionales.de_double(x))
    c, p = _redondear_a_cifras(numerador, denominador, cifras, True)
    digitos, exponente = _normalizar(c, p)
    if -4 <= exponente < cifras:
        # Notación fija, sin ceros a la derecha ni punto si queda entero.
        return (signo + _fija_sin_ceros(digitos, exponente + 1), c, p)
    mantisa = digitos[0]
    if len(digitos) > 1:
        mantisa = mantisa + '.' + digitos[1:]
    return (signo + mantisa + _texto_exponente(exponente), c, p)


def _redondea_a(x, c, p):
    """True si el decimal c·10**p (c > 0) se redondea al double |x| (x
    finito y distinto de 0), con la regla de IEEE 754 (al más cercano, al
    par en un empate), comparando con enteros exactos.

    |x| = m·2**e. Los valores que se redondean a |x| están a menos de medio
    paso: hacia arriba, 2**(e-1); hacia abajo, lo mismo, salvo en una
    potencia de 2 normal que no es la menor (m = 2**52), donde el paso de
    abajo es la mitad. En el borde exacto, se redondea a |x| solo si m es
    par. Con el mayor double, el borde de arriba es 2**1024 − 2**970, el
    umbral de desborde, con m impar: el empate da infinito, como debe.
    """
    _, m, e, sesgado = descomponer(x)
    # Todo se multiplica por 10**a · 2**b para que sea entero.
    a = -p if p < 0 else 0
    b = 2 - e if e < 2 else 0
    escala_10 = _potencia_10(a)
    decimal = (c * _potencia_10(p + a)) << b
    doble = (m * escala_10) << (e + b)
    medio_arriba = escala_10 << (e - 1 + b)
    medio_abajo = medio_arriba
    if m == (1 << 52) and sesgado > 1:
        medio_abajo = escala_10 << (e - 2 + b)
    diferencia = decimal - doble
    if diferencia == 0:
        return True
    if diferencia > 0:
        return diferencia < medio_arriba or (diferencia == medio_arriba and m % 2 == 0)
    return -diferencia < medio_abajo or (-diferencia == medio_abajo and m % 2 == 0)


# Lo que Excel lee como número, en valor absoluto (verificado en Excel):
# de 2,2251·10⁻³⁰⁸ (22251·10⁻³¹²) a menos de 10³⁰⁸.
_EXCEL_MINIMO = (22251, -312)


def texto_15_para_excel(x):
    """Para "exportar para Excel": (texto, vuelve, fuera).

    texto: texto_15(x); vuelve: True si ese texto, leído, da otra vez x (si
    no, el valor necesita 16 o 17 cifras y Excel lo recibe redondeado);
    fuera: True si el valor de 15 cifras queda con |v| ≥ 10³⁰⁸ o con
    0 < |v| < 2,2251·10⁻³⁰⁸, que Excel no lee como número.
    Es lo mismo que leer el texto con leer_numero y mirar el valor, pero
    con el redondeo que ya hizo texto_15 y unas comparaciones de enteros
    (medido en CPython: cerca de 3 veces menos que leer el texto)."""
    texto, c, p = _texto_g_y_cifras(x, 15)
    if c == 0:
        return (texto, True, False)
    # c tiene 15 cifras (10**14 ≤ c < 10**15): c·10**p ≥ 10**308 si y solo
    # si p ≥ 294.
    if p >= 294:
        return (texto, _redondea_a(x, c, p), True)
    # c·10**p < 22251·10**-312, con enteros.
    base, potencia = _EXCEL_MINIMO
    if p - potencia >= 0:
        chico = c * _potencia_10(p - potencia) < base
    else:
        chico = c < base * _potencia_10(potencia - p)
    return (texto, _redondea_a(x, c, p), chico)


def _fija_sin_ceros(cifras, decpt):
    """Notación fija de 0.cifras·10**decpt (cifras sin ceros a la derecha),
    sin agregar ".0"."""
    if decpt <= 0:
        return '0.' + '0' * (-decpt) + cifras
    if decpt >= len(cifras):
        return cifras + '0' * (decpt - len(cifras))
    return cifras[:decpt] + '.' + cifras[decpt:]


def texto_17(x):
    """Cadena de 17 cifras de la exportación común (igual a '%.17g' % x)."""
    return texto_g(x, 17)


def texto_15(x):
    """Cadena de 15 cifras de "exportar para Excel" (igual a '%.15g' % x)."""
    return texto_g(x, 15)


def con_separador(texto, separador):
    """Cambia el punto decimal de un texto de este módulo por el separador
    elegido (',' o '.'). Los textos de este módulo tienen a lo sumo un punto."""
    if separador not in SEPARADORES:
        raise ErrorDeUso('separador decimal no válido')
    if separador == '.':
        return texto
    return texto.replace('.', ',')


def cambiar_separador(texto):
    """El mismo texto con cada coma cambiada por un punto y cada punto por
    una coma. Leer el resultado con el otro separador da lo mismo que leer
    el original con el suyo: el mismo valor, el mismo problema y los mismos
    avisos (la gramática trata igual a los dos separadores;
    tests/test_numeros.py lo prueba con 80.000 textos). Sirve para mostrar
    con el separador de la página un texto que se escribió con el otro
    (proyecto .json), sin cambiar su valor ni su forma."""
    # Se parte en las comas, se cambian los puntos de cada parte por comas
    # y se une con puntos.
    partes = texto.split(',')
    return '.'.join([parte.replace('.', ',') for parte in partes])


# ---------------------------------------------------------------------------
# Valor exacto y redondeo para mostrar
# ---------------------------------------------------------------------------

def valor_exacto(x, separador):
    """Expansión decimal completa del double x (siempre es finita, porque
    el denominador es una potencia de 2). Por ejemplo, 0,1 da
    "0,1000000000000000055511151231257827021181583404541015625"."""
    if not es_finito(x):
        raise ErrorDeUso('no se pasa a texto un valor no finito')
    negativo = descomponer(x)[0]
    signo = '-' if negativo else ''
    numerador, denominador = racionales.absoluto(racionales.de_double(x))
    # Denominador 2**k: n/2**k = n·5**k / 10**k, con k cifras decimales.
    k = racionales.cant_bits(denominador) - 1
    cifras = _entero_a_texto(numerador * 5 ** k)
    if k == 0:
        texto = cifras
    else:
        # Se completan ceros a la izquierda para que haya al menos k + 1 cifras.
        if len(cifras) <= k:
            cifras = '0' * (k + 1 - len(cifras)) + cifras
        texto = cifras[:-k] + '.' + cifras[-k:]
    return con_separador(signo + texto, separador)


def redondear_decimales(x, decimales, separador):
    """x redondeado a 'decimales' cifras decimales para mostrar: al más
    cercano y, en un empate exacto, alejándose del cero, sobre el valor exacto
    del double (2894,995 a 2 decimales da "2894,99", porque el double es
    2894,99499999999989...; 0,125 a 2 da "0,13").

    El -0,0 se muestra como 0 sin signo; un negativo que redondeado da todo
    ceros también se muestra sin signo (el valor guardado no cambia).
    """
    if not es_finito(x):
        raise ErrorDeUso('no se pasa a texto un valor no finito')
    if decimales < 0:
        raise ErrorDeUso('la cantidad de decimales no puede ser negativa')
    negativo = descomponer(x)[0]
    numerador, denominador = racionales.absoluto(racionales.de_double(x))
    # c = piso(|x|·10**decimales + 1/2) = piso((2·n·10**dec + d) / (2·d)).
    c = (2 * numerador * _potencia_10(decimales) + denominador) // (2 * denominador)
    cifras = _entero_a_texto(c)
    if decimales > 0:
        if len(cifras) <= decimales:
            cifras = '0' * (decimales + 1 - len(cifras)) + cifras
        cifras = cifras[:-decimales] + '.' + cifras[-decimales:]
    signo = '-' if (negativo and c != 0) else ''
    return con_separador(signo + cifras, separador)


def redondear_significativas(x, cifras, separador):
    """x con 'cifras' cifras significativas para mostrar, redondeando al más
    cercano y con empates alejándose del cero, sobre el valor exacto.
    Conserva los ceros significativos ("1,50" con 3 cifras) y usa notación
    científica si el exponente es < -4 o >= cifras (como '%#.<cifras>g').
    El -0,0 se muestra "0" con las cifras pedidas, sin signo.
    """
    if not es_finito(x):
        raise ErrorDeUso('no se pasa a texto un valor no finito')
    if cifras < 1:
        raise ErrorDeUso('hace falta al menos una cifra significativa')
    negativo = descomponer(x)[0]
    if x == 0.0:
        # Cero con 'cifras' cifras: "0", o "0.00" con 3.
        if cifras == 1:
            return '0'
        return con_separador('0.' + '0' * (cifras - 1), separador)
    numerador, denominador = racionales.absoluto(racionales.de_double(x))
    c, p = _redondear_a_cifras(numerador, denominador, cifras, False)
    texto = _entero_a_texto(c)                 # exactamente 'cifras' cifras
    exponente = p + cifras - 1
    signo = '-' if negativo else ''
    if -4 <= exponente < cifras:
        decpt = exponente + 1
        if decpt <= 0:
            cuerpo = '0.' + '0' * (-decpt) + texto
        elif decpt >= len(texto):
            cuerpo = texto + '0' * (decpt - len(texto))
        else:
            cuerpo = texto[:decpt] + '.' + texto[decpt:]
    else:
        cuerpo = texto[0]
        if len(texto) > 1:
            cuerpo = cuerpo + '.' + texto[1:]
        cuerpo = cuerpo + _texto_exponente(exponente)
    return con_separador(signo + cuerpo, separador)


def entero_a_texto(n):
    """Texto de un entero para mostrar (iteraciones, n, semilla)."""
    if not isinstance(n, int):
        raise ErrorDeUso('entero_a_texto espera un int')
    return _entero_a_texto(n)


def exponente_decimal(fraccion):
    """Para una fracción positiva (numerador, denominador) de racionales.py,
    el entero q con 10**q <= valor < 10**(q+1). Es exacto: se estima con la
    cantidad de bits y se corrige comparando enteros, sin logaritmos (los
    usan las marcas de los ejes de los gráficos, py/ui/grafico.py)."""
    numerador, denominador = fraccion
    if numerador <= 0 or denominador <= 0:
        raise ErrorDeUso('exponente_decimal espera una fracción positiva')
    return _exponente_decimal(numerador, denominador)


def texto_decimal(mantisa, exponente):
    """Texto exacto de mantisa·10**exponente (dos enteros), con punto: el
    rótulo de una marca de un eje (los valores de las marcas los elige
    py/ui/ y sus rótulos salen de este módulo).

    Usa la regla de texto_mas_corto (científica si la primera cifra está en
    10**q con q + 1 <= -4 o q + 1 > 16; si no, fija), pero un entero va sin
    ".0": "500", "0.25", "-1.5", "1e+20", "0". La marca es un valor decimal
    elegido (como 500 o 0,25), no un double que se muestra.
    """
    if not (isinstance(mantisa, int) and isinstance(exponente, int)):
        raise ErrorDeUso('texto_decimal espera dos int')
    if mantisa == 0:
        return '0'
    signo = '-' if mantisa < 0 else ''
    cifras = _entero_a_texto(abs(mantisa))
    # Los ceros de la derecha pasan al exponente: 1500·10⁻¹ es 15·10¹.
    while len(cifras) > 1 and cifras.endswith('0'):
        cifras = cifras[:len(cifras) - 1]
        exponente += 1
    # q: el exponente de la primera cifra (valor = c,ccc·10**q).
    q = len(cifras) - 1 + exponente
    decpt = q + 1
    if decpt <= -4 or decpt > 16:
        # Científica, como repr: una cifra, punto y las demás, y el exponente.
        mantisa_texto = cifras[0]
        if len(cifras) > 1:
            mantisa_texto = mantisa_texto + '.' + cifras[1:]
        return signo + mantisa_texto + _texto_exponente(q)
    if exponente >= 0:
        # Entero: las cifras y los ceros que faltan, sin ".0".
        return signo + cifras + '0' * exponente
    if decpt <= 0:
        # Menor que 1: "0." y los ceros que faltan antes de las cifras.
        return signo + '0.' + '0' * (-decpt) + cifras
    return signo + cifras[:decpt] + '.' + cifras[decpt:]


# ---------------------------------------------------------------------------
# Sumas en un orden fijo
# ---------------------------------------------------------------------------

def sumar(valores):
    """Suma de floats con un bucle explícito de izquierda a derecha, desde
    0,0, como la variable `suma` de los scripts de Scilab del curso. Nunca se
    usa sum() ni fsum: en CPython 3.12 o posterior sum() compensa el redondeo
    y en MicroPython no, así que darían distinto."""
    total = 0.0
    for v in valores:
        total = total + v
    return total


def sumar_productos(a, b):
    """Suma de a[i]·b[i] de izquierda a derecha, desde 0,0 (cada producto se
    redondea y después se acumula), con a y b del mismo largo."""
    if len(a) != len(b):
        raise ErrorDeUso('sumar_productos con listas de distinto largo')
    total = 0.0
    for i in range(len(a)):
        total = total + a[i] * b[i]
    return total


# ---------------------------------------------------------------------------
# Tolerancias para comparar con las planillas
# ---------------------------------------------------------------------------
# Las fórmulas se calculan con fracciones exactas, a partir de los doubles
# guardados, para que la comparación no agregue su propio redondeo. rtol y
# atol_v son doubles (por ejemplo, 1e-12 y 1e-15); sus valores los fija
# cada método.

def _f(x):
    """Fracción exacta de un double (abreviatura interna)."""
    return racionales.de_double(x)


def _abs_f(x):
    """Valor absoluto exacto de un double, como fracción."""
    return racionales.absoluto(racionales.de_double(x))


def tolerancia_valor(b, rtol, atol_v):
    """Columnas de valores: rtol·|b| + atol_v, con b el valor de la planilla."""
    return racionales.suma(racionales.producto(_f(rtol), _abs_f(b)), _f(atol_v))


def tolerancia_resta(p, q, d_planilla, d_sitio, rtol, atol_v):
    """Columnas que salen de una resta p - q (por ejemplo |xn - xn-1|):
    2·rtol·máx(|p|, |q|) + 2·atol_v + rtol·máx(|d|, |d'|), con d la resta de
    la planilla y d' la del sitio. El último término cubre el redondeo de las
    dos restas (rtol >= 2u)."""
    dos = racionales.de_entero(2)
    maximo_operandos = racionales.maximo(_abs_f(p), _abs_f(q))
    maximo_restas = racionales.maximo(_abs_f(d_planilla), _abs_f(d_sitio))
    t = racionales.producto(racionales.producto(dos, _f(rtol)), maximo_operandos)
    t = racionales.suma(t, racionales.producto(dos, _f(atol_v)))
    return racionales.suma(t, racionales.producto(_f(rtol), maximo_restas))


def tolerancia_cociente(delta_resta, p, r_planilla, r_sitio, rtol, atol_v):
    """Columnas que son el cociente de una resta (|p - q|/|p| y las "error %"
    llevadas a fracción): (δd + r·δp)/(|p| - δp) + rtol·máx(r, r'), con
    δd = delta_resta (la tolerancia de la resta, una fracción),
    δp = rtol·|p| + atol_v, r el cociente de la planilla y r' el del sitio.

    Devuelve la tolerancia (fracción), o None si δp >= |p|: ahí esa fila se
    compara solo por la resta (y si la planilla no tiene la resta, la celda
    no se compara y el informe lo dice).
    """
    abs_p = _abs_f(p)
    delta_p = tolerancia_valor(p, rtol, atol_v)
    if racionales.comparar(delta_p, abs_p) >= 0:
        return None
    r = _abs_f(r_planilla)
    r2 = _abs_f(r_sitio)
    numerador = racionales.suma(delta_resta, racionales.producto(r, delta_p))
    t = racionales.cociente(numerador, racionales.resta(abs_p, delta_p))
    return racionales.suma(t, racionales.producto(_f(rtol), racionales.maximo(r, r2)))


def tolerancia_fx(x, derivada, maximo_intermedios, rtol, atol_v):
    """Columnas f(x*) de una expresión: rtol·(|x·f'(x)| + M) + atol_v·|f'(x)|,
    con f' la derivada numérica de control y M el mayor valor absoluto
    de los intermedios de la evaluación, que informa el intérprete."""
    abs_derivada = _abs_f(derivada)
    t = racionales.suma(racionales.producto(_abs_f(x), abs_derivada), _abs_f(maximo_intermedios))
    t = racionales.producto(_f(rtol), t)
    return racionales.suma(t, racionales.producto(_f(atol_v), abs_derivada))


def tolerancia_residuo(b_i, fila_a, x_hat, rtol, atol_v):
    """Columnas de residuos ri = bi - Σj aij·x̂j:
    rtol·(|bi| + Σj |aij·x̂j|) + atol_v·Σj |aij|, con los productos exactos."""
    if len(fila_a) != len(x_hat):
        raise ErrorDeUso('fila y vector de distinto largo')
    suma_productos = racionales.CERO
    suma_a = racionales.CERO
    for j in range(len(fila_a)):
        suma_productos = racionales.suma(
            suma_productos, racionales.producto(_abs_f(fila_a[j]), _abs_f(x_hat[j])))
        suma_a = racionales.suma(suma_a, _abs_f(fila_a[j]))
    t = racionales.producto(_f(rtol), racionales.suma(_abs_f(b_i), suma_productos))
    return racionales.suma(t, racionales.producto(_f(atol_v), suma_a))


def rtol_acumulada(rtol, pasos):
    """Columnas que acumulan muchos pasos (EDO): rtol·máx(1, pasos).

    rtol crece con la cantidad de pasos, en forma lineal (cada paso agrega a
    lo sumo su propio redondeo). Devuelve una fracción.
    """
    if pasos < 1:
        pasos = 1
    return racionales.producto(_f(rtol), racionales.de_entero(pasos))


def dentro_de_tolerancia(a, b, tolerancia):
    """True si |a - b| <= tolerancia, con a y b doubles y la tolerancia una
    fracción (de las funciones de arriba). La resta se hace en forma exacta."""
    diferencia = racionales.absoluto(racionales.resta(_f(a), _f(b)))
    return racionales.comparar(diferencia, tolerancia) <= 0


def es_caso_limite(valor_sitio, valor_otro, ema):
    """Caso límite frente a una planilla (o entre entornos, en los valores con
    tolerancia): |valor del sitio - EMA| <= |valor del sitio - valor del otro|.
    Si los dos valores son idénticos, solo cuenta un valor igual al EMA.
    Con fracciones exactas."""
    a_ema = racionales.absoluto(racionales.resta(_f(valor_sitio), _f(ema)))
    franja = racionales.absoluto(racionales.resta(_f(valor_sitio), _f(valor_otro)))
    return racionales.comparar(a_ema, franja) <= 0
