# expresiones.py — Intérprete seguro de funciones.
#
# Qué hace: analiza una expresión escrita por el usuario (por ejemplo
# "x^3 - 2*x - 5" o "raiz3(x-0,3)") y la evalúa en uno o más valores de las
# variables, sin eval y sin recursión:
#   1. separa el texto en piezas (números, nombres, operadores, paréntesis);
#   2. arma la notación polaca inversa con el algoritmo de playa de maniobras
#      (shunting-yard), con una pila explícita, midiendo el anidamiento como
#      la altura máxima de la pila de operadores (máximo 50);
#   3. evalúa recorriendo esa notación con otra pila, controlando el dominio
#      ANTES de cada operación y que el resultado sea finito DESPUÉS.
# Todo literal es float, leído con la gramática estricta de numeros.py.
# Las operaciones inexactas (** entre floats, sin, cos, tan, exp, ln, log10,
# y raiz3, que usa **) pasan por inexactas.py, que las cuenta.
# Las reglas de precedencia son las de los libros y Python (−2^2 = −4; ^ asocia
# a la derecha), no las de Excel; por eso cada expresión se muestra con
# paréntesis explícitos.

import math

from . import inexactas
from . import numeros
from . import resultado as r
from .ieee754 import ErrorDeUso, es_finito
from .problemas import Problema

# Topes. El largo es el mismo de los números (numeros.py).
MAX_CARACTERES = numeros.MAX_CARACTERES   # largo máximo de la expresión
MAX_ANIDAMIENTO = 50                      # altura máxima de la pila de operadores

# Funciones de un argumento que conoce el intérprete: nombre escrito →
# nombre canónico (sen es sin; raiz es sqrt).
FUNCIONES = {
    'sin': 'sin', 'sen': 'sin', 'cos': 'cos', 'tan': 'tan', 'exp': 'exp',
    'ln': 'ln', 'log10': 'log10', 'sqrt': 'sqrt', 'raiz': 'sqrt', 'abs': 'abs',
    'signo': 'signo', 'raiz3': 'raiz3',
}

# Constantes: nombre → valor (los doubles de math, que son exactos como datos).
CONSTANTES = {'pi': math.pi, 'e': math.e}

# Precedencia de los operadores en la pila: suma y resta 1, producto y
# cociente 2, signo (unario) 3, potencia 4. El signo va entre el producto y
# la potencia, como en Python: −2^2 = −(2^2) y −2*3 = (−2)*3.
PRECEDENCIA = {'+': 1, '-': 1, '*': 2, '/': 2, 'signo-': 3, 'signo+': 3, '^': 4}

# Causas de los errores de análisis. Van en los datos del Problema
# (motor/problemas.py) con la posición (contando desde 1, o
# None) y lo escrito que haga falta; el texto del mensaje y la sugerencia
# los arma el catálogo de py/ui/catalogo.py.
CAUSA_DOS_SEPARADORES = 'dos separadores'          # "1,2,3"
CAUSA_LITERAL = 'literal no válido'                # datos: literal, causa_numero
CAUSA_NOMBRE = 'nombre desconocido'                # datos: nombre, sugerido, producto
CAUSA_PUNTO_Y_COMA = 'punto y coma'                # ";" (las funciones tienen un argumento)
CAUSA_OTRO_SEPARADOR = 'otro separador'            # datos: separador, otro
CAUSA_SEPARADOR_SOLO = 'separador sin cifras'
CAUSA_CARACTER = 'carácter no válido'              # datos: caracter
CAUSA_LARGO = numeros.CAUSA_LARGO                  # datos: tope, largo
CAUSA_VACIA = 'vacía'
CAUSA_SIN_ARGUMENTO = 'función sin paréntesis'     # datos: funcion
CAUSA_CIERRE_SIN_OPERANDO = 'falta un operando antes de ")"'
CAUSA_CIERRE_SIN_ABRIR = 'paréntesis que cierra sin abrir'
CAUSA_OPERADOR_SIN_OPERANDO = 'falta un operando antes del operador'  # datos: operador
CAUSA_ANIDAMIENTO = 'anidamiento'                  # datos: tope
CAUSA_TERMINA_SIN_OPERANDO = 'termina sin operando'
CAUSA_SIN_CERRAR = 'paréntesis sin cerrar'
CAUSA_FALTA_OPERADOR = 'falta un operador'         # datos: antes, despues

# Operaciones que causan un motivo al evaluar (dato 'operacion' del Problema
# de "fuera del dominio" o "desbordamiento o resultado no numérico"; en las
# funciones, el dato 'escrito' dice cómo se escribió, por ejemplo sen o sin).
OPERACION_DIVISION_POR_CERO = 'división por 0'
OPERACION_BASE_NEGATIVA = 'potencia de base negativa con exponente no entero'
OPERACION_CERO_A_NEGATIVO = '0 elevado a un exponente negativo'
OPERACION_LOGARITMO = 'logaritmo de un valor no positivo'
OPERACION_RAIZ = 'raíz de un negativo'
# El desbordamiento de una operación binaria lleva su nombre (suma, resta,
# producto, cociente o potencia); el de una función, este, con 'escrito'.
OPERACION_FUNCION = 'función'


class Expresion:
    """Expresión analizada: el texto original, el separador decimal, las
    variables que admite, la notación polaca inversa (lista de piezas), la
    expresión interpretada con paréntesis explícitos y las advertencias de la
    lectura de sus literales (Problemas de número leído como 0 o como
    subnormal, uno por código)."""

    def __init__(self, texto, separador, variables, polaca, interpretada, advertencias):
        self.texto = texto
        self.separador = separador
        self.variables = variables
        self.polaca = polaca
        self.interpretada = interpretada
        self.advertencias = advertencias


class Evaluacion:
    """Resultado de evaluar una expresión en un punto.

    valor: el float calculado, o None si hubo un motivo;
    problema: None, o el Problema del motivo (r.FUERA_DEL_DOMINIO o
              r.DESBORDAMIENTO, variante "intérprete") con sus datos:
              'operacion' (una de las OPERACION_* o el nombre de la
              operación binaria), 'escrito' (cómo se escribió la función, o
              '') y 'valores' (los operandos, floats que la interfaz pasa a
              texto con numeros.py);
    motivo: el código del problema, o None (atajo de problema.codigo);
    advertencias: Problemas de aviso (por ejemplo, r.CERO_A_LA_CERO);
    maximo_intermedios: el mayor |valor| de los intermedios (M de la
    tolerancia de f(x*))."""

    def __init__(self):
        self.valor = None
        self.problema = None
        self.motivo = None
        self.advertencias = []
        self.maximo_intermedios = 0.0


# ---------------------------------------------------------------------------
# 1. Separación en piezas
# ---------------------------------------------------------------------------
# Cada pieza es una lista [tipo, valor, posición, texto]:
#   tipo 'num' (valor float), 'var' (nombre), 'const' (valor float),
#   'func' (nombre canónico), 'op' (+ - * / ^), '(' y ')'.

def _es_cifra(c):
    """True si c es una cifra ASCII (sin str.isdigit, que acepta otras)."""
    return '0' <= c <= '9'


def _es_letra(c):
    """True si c es una letra ASCII (sin str.isalpha, que acepta otras)."""
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


def _error(codigo, posicion, causa, datos=None):
    """Devuelve el par (None, Problema) que usan las funciones de análisis.

    codigo: r.EXPRESION_NO_VALIDA, r.NUMERO_NO_VALIDO o r.FUERA_DE_RANGO;
    posicion: posición del problema contando desde 1, o None;
    causa: una de las CAUSA_*; datos: lo demás que necesita el mensaje."""
    completos = {} if datos is None else datos
    completos['posicion'] = posicion
    completos['causa'] = causa
    variante = r.VARIANTE_LARGO if codigo == r.FUERA_DE_RANGO else ''
    return None, Problema(r.ERROR_VALIDACION, codigo, variante, completos)


def _piezas(texto, separador, variables):
    """Separa el texto en piezas. Devuelve (piezas, advertencias) o
    (None, Problema)."""
    piezas = []
    advertencias = []
    # El otro separador decimal, que no se acepta.
    otro = '.' if separador == ',' else ','
    largo = len(texto)
    i = 0
    while i < largo:
        c = texto[i]
        # Espacios y tabulaciones separan piezas y no hacen nada más.
        if c == ' ' or c == '\t':
            i += 1
            continue
        # Un número: cifras, a lo sumo un separador, y un exponente opcional.
        if _es_cifra(c) or (c == separador and i + 1 < largo and _es_cifra(texto[i + 1])):
            inicio = i
            # Cifras antes del separador.
            while i < largo and _es_cifra(texto[i]):
                i += 1
            # Separador y cifras después (",5" y "5," valen, como en numeros.py).
            if i < largo and texto[i] == separador:
                i += 1
                while i < largo and _es_cifra(texto[i]):
                    i += 1
            # Exponente: e o E seguido de cifras, con signo opcional. Si después
            # de la e no hay cifras, la e no es parte del número (es la
            # constante e, y el análisis va a pedir el operador: "2*e").
            if i < largo and (texto[i] == 'e' or texto[i] == 'E'):
                j = i + 1
                if j < largo and (texto[j] == '+' or texto[j] == '-'):
                    j += 1
                if j < largo and _es_cifra(texto[j]):
                    i = j
                    while i < largo and _es_cifra(texto[i]):
                        i += 1
            # Un segundo separador pegado al número no se acepta ("1,2,3").
            if i < largo and texto[i] == separador:
                return _error(r.EXPRESION_NO_VALIDA, i + 1, CAUSA_DOS_SEPARADORES)
            literal = texto[inicio:i]
            # Se lee con la gramática estricta, sin signo (el signo es un operador).
            lectura = numeros.leer_numero(literal, separador, False)
            if lectura.problema is not None:
                return _error(r.NUMERO_NO_VALIDO, inicio + 1, CAUSA_LITERAL,
                              {'literal': literal, 'causa_numero': lectura.problema.datos['causa']})
            # Los avisos de la lectura (leído como 0 o como subnormal) quedan
            # como advertencias de la expresión, uno por código (el del
            # primer literal que lo dio).
            for aviso in lectura.avisos:
                if not _tiene_codigo(advertencias, aviso.codigo):
                    advertencias.append(aviso)
            piezas.append(['num', lectura.valor, inicio, literal])
            continue
        # Un nombre: una letra seguida de letras o cifras (log10, raiz3).
        if _es_letra(c):
            inicio = i
            while i < largo and (_es_letra(texto[i]) or _es_cifra(texto[i])):
                i += 1
            nombre = texto[inicio:i]
            if nombre in FUNCIONES:
                piezas.append(['func', FUNCIONES[nombre], inicio, nombre])
            elif nombre in variables:
                piezas.append(['var', nombre, inicio, nombre])
            elif nombre in CONSTANTES:
                piezas.append(['const', CONSTANTES[nombre], inicio, nombre])
            else:
                datos = _sugerir_nombre(nombre, variables)
                datos['nombre'] = nombre
                return _error(r.EXPRESION_NO_VALIDA, inicio + 1, CAUSA_NOMBRE, datos)
            continue
        # "**" es la potencia, igual que "^".
        if c == '*' and i + 1 < largo and texto[i + 1] == '*':
            piezas.append(['op', '^', i, '**'])
            i += 2
            continue
        # Operadores de un carácter y paréntesis.
        if c == '+' or c == '-' or c == '*' or c == '/' or c == '^':
            piezas.append(['op', c, i, c])
            i += 1
            continue
        if c == '(' or c == ')':
            piezas.append([c, None, i, c])
            i += 1
            continue
        # Cualquier otro carácter: se distingue el caso más común.
        if c == ';':
            return _error(r.EXPRESION_NO_VALIDA, i + 1, CAUSA_PUNTO_Y_COMA)
        if c == otro:
            return _error(r.EXPRESION_NO_VALIDA, i + 1, CAUSA_OTRO_SEPARADOR,
                          {'separador': separador, 'otro': otro})
        if c == separador:
            return _error(r.EXPRESION_NO_VALIDA, i + 1, CAUSA_SEPARADOR_SOLO)
        return _error(r.EXPRESION_NO_VALIDA, i + 1, CAUSA_CARACTER, {'caracter': c})
    return piezas, advertencias


def _tiene_codigo(problemas, codigo):
    """True si alguno de los Problemas de la lista tiene ese código."""
    for problema in problemas:
        if problema.codigo == codigo:
            return True
    return False


def _sugerir_nombre(nombre, variables):
    """Datos de la sugerencia para un nombre desconocido: 'sugerido', el
    mismo nombre en minúsculas si existe ("X" → "x", "Sin" → "sin"), o
    'producto', [variable, resto] si empieza con una variable ("xy" →
    ["x", "y"], para sugerir x*y). Los que no aplican quedan en '' o None."""
    minusculas = ''
    for c in nombre:
        # Pasaje a minúsculas con un bucle propio (lower no está en la lista permitida).
        if 'A' <= c <= 'Z':
            minusculas += chr(ord(c) + 32)
        else:
            minusculas += c
    if minusculas in FUNCIONES or minusculas in variables or minusculas in CONSTANTES:
        return {'sugerido': minusculas, 'producto': None}
    for v in variables:
        if len(nombre) > len(v) and nombre[:len(v)] == v:
            return {'sugerido': '', 'producto': [v, nombre[len(v):]]}
    return {'sugerido': '', 'producto': None}


# ---------------------------------------------------------------------------
# 2. Análisis: playa de maniobras (shunting-yard), sin recursión
# ---------------------------------------------------------------------------
# La pila de operadores guarda listas [clase, valor, posición]: clase 'op'
# (binario: + - * / ^), 'signo' (unario: signo- o signo+), 'func' (una
# función con su paréntesis abierto, que cuenta 1) o '(' (paréntesis solo).
# La salida (notación polaca inversa) guarda listas:
#   ['num', valor, texto], ['var', nombre, texto], ['const', valor, texto],
#   ['bin', operador], ['signo', operador], ['func', nombre, texto escrito].

def _precedencia(elemento):
    """Precedencia de un elemento de la pila (0 para paréntesis y funciones,
    que no se sacan al llegar un operador)."""
    if elemento[0] == 'op' or elemento[0] == 'signo':
        return PRECEDENCIA[elemento[1]]
    return 0


def _a_salida(elemento, salida):
    """Pasa un operador de la pila a la salida."""
    if elemento[0] == 'op':
        salida.append(['bin', elemento[1]])
    else:
        salida.append(['signo', elemento[1]])


def analizar(texto, separador, variables=('x',)):
    """Analiza la expresión.

    Parámetros:
      texto: la expresión escrita;
      separador: el separador decimal de la página (',' o '.');
      variables: nombres de las variables admitidas (por defecto, solo x).
    Devuelve (Expresion, None) o (None, Problema) con el código
    "expresión no válida", "número no válido" o, si pasa de
    MAX_CARACTERES, "parámetro fuera de rango"; la causa y la
    posición van en los datos del Problema."""
    if separador not in numeros.SEPARADORES:
        raise ErrorDeUso('separador decimal no válido')
    # Tope: el largo se controla antes de mirar el texto.
    if len(texto) > MAX_CARACTERES:
        return _error(r.FUERA_DE_RANGO, None, CAUSA_LARGO, {'tope': MAX_CARACTERES, 'largo': len(texto)})
    piezas, advertencias = _piezas(texto, separador, variables)
    if piezas is None:
        # _piezas devolvió (None, error): el error viene en el segundo lugar.
        return None, advertencias
    if len(piezas) == 0:
        return _error(r.EXPRESION_NO_VALIDA, None, CAUSA_VACIA)

    salida = []                # notación polaca inversa
    pila = []                  # pila de operadores
    espera_operando = True     # True al empezar, después de "(" y de un operador
    k = 0
    while k < len(piezas):
        tipo, valor, inicio, escrito = piezas[k]
        if tipo == 'num' or tipo == 'var' or tipo == 'const':
            # Un operando pegado a otro: falta el operador ("2x", "2 x", "x(…)").
            if not espera_operando:
                return _falta_operador(texto, piezas, k)
            salida.append([tipo, valor, escrito])
            espera_operando = False
        elif tipo == 'func':
            if not espera_operando:
                return _falta_operador(texto, piezas, k)
            # La función tiene que ir seguida de su paréntesis ("sin(x)").
            if k + 1 >= len(piezas) or piezas[k + 1][0] != '(':
                return _error(r.EXPRESION_NO_VALIDA, inicio + 1, CAUSA_SIN_ARGUMENTO, {'funcion': escrito})
            # La función con su paréntesis es un solo elemento de la pila (cuenta 1).
            pila.append(['func', valor, inicio, escrito])
            k += 1                                   # se saltea el "(" de la función
            espera_operando = True
        elif tipo == '(':
            if not espera_operando:
                return _falta_operador(texto, piezas, k)
            pila.append(['(', None, inicio])
            espera_operando = True
        elif tipo == ')':
            # ")" justo después de "(" o de un operador: falta un operando.
            if espera_operando:
                return _error(r.EXPRESION_NO_VALIDA, inicio + 1, CAUSA_CIERRE_SIN_OPERANDO)
            # Se sacan los operadores hasta el paréntesis que abre.
            while len(pila) > 0 and pila[-1][0] != '(' and pila[-1][0] != 'func':
                _a_salida(pila.pop(), salida)
            if len(pila) == 0:
                return _error(r.EXPRESION_NO_VALIDA, inicio + 1, CAUSA_CIERRE_SIN_ABRIR)
            abierto = pila.pop()
            # Si el paréntesis era de una función, la función va a la salida.
            if abierto[0] == 'func':
                salida.append(['func', abierto[1], abierto[3]])
            espera_operando = False
        else:
            # Operador: tipo 'op'.
            if espera_operando:
                if valor == '+' or valor == '-':
                    # + o − donde se espera un operando: es un signo (unario).
                    # Asocia a la derecha: no saca nada de la pila.
                    pila.append(['signo', 'signo' + valor, inicio])
                else:
                    return _error(r.EXPRESION_NO_VALIDA, inicio + 1, CAUSA_OPERADOR_SIN_OPERANDO,
                                  {'operador': escrito})
            else:
                actual = PRECEDENCIA[valor]
                # Se sacan los operadores de mayor precedencia, y los de igual
                # precedencia si el nuevo asocia a la izquierda (todos salvo ^).
                while len(pila) > 0:
                    tope = _precedencia(pila[-1])
                    if tope > actual or (tope == actual and valor != '^' and tope != 0):
                        _a_salida(pila.pop(), salida)
                    else:
                        break
                pila.append(['op', valor, inicio])
                espera_operando = True
        # Anidamiento: altura de la pila después de cada pieza.
        if len(pila) > MAX_ANIDAMIENTO:
            return _error(r.EXPRESION_NO_VALIDA, inicio + 1, CAUSA_ANIDAMIENTO, {'tope': MAX_ANIDAMIENTO})
        k += 1

    # La expresión no puede terminar esperando un operando ("x+").
    if espera_operando:
        return _error(r.EXPRESION_NO_VALIDA, len(texto), CAUSA_TERMINA_SIN_OPERANDO)
    # Se vacía la pila: un paréntesis que queda es uno sin cerrar.
    while len(pila) > 0:
        elemento = pila.pop()
        if elemento[0] == '(' or elemento[0] == 'func':
            return _error(r.EXPRESION_NO_VALIDA, elemento[2] + 1, CAUSA_SIN_CERRAR)
        _a_salida(elemento, salida)
    return Expresion(texto, separador, tuple(variables), salida,
                     _interpretada(salida), advertencias), None


def _falta_operador(texto, piezas, k):
    """Error de multiplicación implícita ("2x", "2(x+1)", "(x)(x)"), con lo
    escrito antes y después, para sugerir el *."""
    anterior = piezas[k - 1]
    actual = piezas[k]
    return _error(r.EXPRESION_NO_VALIDA, actual[2] + 1, CAUSA_FALTA_OPERADOR,
                  {'antes': anterior[3], 'despues': actual[3]})


def _interpretada(salida):
    """La expresión con paréntesis explícitos, armada desde la notación
    polaca inversa con una pila (sin recursión): por ejemplo, "-2^2" da
    "-(2^2)" y "2+3*x" da "2 + (3*x)". Cada elemento de la pila es
    [texto, es_atomo] (un átomo no necesita paréntesis)."""
    pila = []
    for elemento in salida:
        clase = elemento[0]
        if clase == 'num' or clase == 'var' or clase == 'const':
            pila.append([elemento[2], True])
        elif clase == 'signo':
            a = pila.pop()
            operando = a[0] if a[1] else '(' + a[0] + ')'
            pila.append([elemento[1][5:] + operando, False])
        elif clase == 'func':
            a = pila.pop()
            pila.append([elemento[2] + '(' + a[0] + ')', True])
        else:
            b = pila.pop()
            a = pila.pop()
            izquierda = a[0] if a[1] else '(' + a[0] + ')'
            derecha = b[0] if b[1] else '(' + b[0] + ')'
            operador = elemento[1]
            # Suma y resta con espacios; producto, cociente y potencia sin ellos.
            if operador == '+' or operador == '-':
                pila.append([izquierda + ' ' + operador + ' ' + derecha, False])
            else:
                pila.append([izquierda + operador + derecha, False])
    return pila[0][0]


# ---------------------------------------------------------------------------
# 3. Evaluación con control de dominio
# ---------------------------------------------------------------------------

def _corte(evaluacion, motivo, operacion, escrito, valores):
    """Marca la evaluación con un motivo (Problema de la variante
    "intérprete"), la operación que lo causó, cómo se escribió la función
    ('' si no es una función) y los operandos."""
    evaluacion.problema = Problema(r.MOTIVO_CORTE, motivo, r.VARIANTE_INTERPRETE,
                                   {'operacion': operacion, 'escrito': escrito, 'valores': valores})
    evaluacion.motivo = motivo
    evaluacion.valor = None
    return evaluacion


# 2**52: desde ahí, todo double es un entero (la separación entre doubles es >= 1).
# Tiene 16 cifras, así que se escribe como texto y se lee con el lector propio.
_DOS_A_LA_52 = numeros.leer_numero('4503599627370496', '.').valor


def _es_entero(y):
    """True si el double finito y es un entero. Se hace solo con floats,
    sin math.floor, que en MicroPython devuelve un int y obligaría a comparar
    un entero que puede pasar de 2**53 con un float."""
    m = math.fabs(y)
    if m >= _DOS_A_LA_52:
        return True
    # Con m < 2**52, (m + 2**52) − 2**52 redondea m al entero más cercano
    # (las dos operaciones son exactas salvo ese redondeo): m es entero si
    # queda igual.
    return (m + _DOS_A_LA_52) - _DOS_A_LA_52 == m


def evaluar(expresion, valores):
    """Evalúa la expresión con los valores de las variables (un dict
    nombre → float, todos finitos: el método lo controla antes).

    Devuelve una Evaluacion: con valor, o con el motivo "fuera del dominio"
    (falló el control previo) o "desbordamiento o resultado no numérico" (el
    control previo pasó, pero hubo ArithmeticError o ValueError o un
    resultado no finito). Cualquier otra excepción sube (es "error interno"
    o "memoria insuficiente" para quien llama)."""
    evaluacion = Evaluacion()
    pila = []
    for elemento in expresion.polaca:
        clase = elemento[0]
        # Operandos: el literal, la variable o la constante.
        if clase == 'num' or clase == 'const':
            resultado = elemento[1]
        elif clase == 'var':
            resultado = valores[elemento[1]]
            # Un valor no finito acá es un error de programación del método.
            if not es_finito(resultado):
                raise ErrorDeUso('se evaluó una expresión en un valor no finito')
        elif clase == 'signo':
            a = pila.pop()
            # El signo es exacto: −a cambia solo el bit de signo.
            resultado = -a if elemento[1] == 'signo-' else a
        elif clase == 'func':
            a = pila.pop()
            resultado = _funcion(elemento[1], elemento[2], a, evaluacion)
            if resultado is None:
                return evaluacion
        else:
            b = pila.pop()
            a = pila.pop()
            resultado = _binaria(elemento[1], a, b, evaluacion)
            if resultado is None:
                return evaluacion
        # El mayor |intermedio| (incluye literales, variables y resultados).
        magnitud = resultado if resultado >= 0.0 else -resultado
        if magnitud > evaluacion.maximo_intermedios:
            evaluacion.maximo_intermedios = magnitud
        pila.append(resultado)
    evaluacion.valor = pila[0]
    return evaluacion


def _binaria(operador, a, b, evaluacion):
    """Una operación binaria con su control de dominio. Devuelve el
    resultado o None (y deja el motivo en la evaluación)."""
    if operador == '+':
        resultado = a + b
        nombre = 'suma'
    elif operador == '-':
        resultado = a - b
        nombre = 'resta'
    elif operador == '*':
        resultado = a * b
        nombre = 'producto'
    elif operador == '/':
        # Control previo: el divisor no puede ser 0 (comparación exacta).
        if b == 0.0:
            _corte(evaluacion, r.FUERA_DEL_DOMINIO, OPERACION_DIVISION_POR_CERO, '', [a, b])
            return None
        resultado = a / b
        nombre = 'cociente'
    else:
        nombre = 'potencia'
        # Control previo de la potencia:
        if a < 0.0 and not _es_entero(b):
            # base negativa con exponente no entero: en CPython daría un complejo;
            _corte(evaluacion, r.FUERA_DEL_DOMINIO, OPERACION_BASE_NEGATIVA, '', [a, b])
            return None
        if a == 0.0 and b < 0.0:
            # 0 elevado a un negativo: es una división por 0;
            _corte(evaluacion, r.FUERA_DEL_DOMINIO, OPERACION_CERO_A_NEGATIVO, '', [a, b])
            return None
        if a == 0.0 and b == 0.0:
            # 0^0 = 1 por convención, como en Python (Excel da #NUM!), y se avisa.
            if not _tiene_codigo(evaluacion.advertencias, r.CERO_A_LA_CERO):
                evaluacion.advertencias.append(Problema(r.ADVERTENCIA, r.CERO_A_LA_CERO, '', {}))
            return 1.0
        try:
            # El pow de C no redondea correctamente: pasa por inexactas.
            resultado = inexactas.potencia(a, b)
        except (ArithmeticError, ValueError):
            # CPython da OverflowError al desbordar (MicroPython devuelve inf).
            _corte(evaluacion, r.DESBORDAMIENTO, nombre, '', [a, b])
            return None
    # Control posterior: el resultado tiene que ser un float finito.
    if not es_finito(resultado):
        _corte(evaluacion, r.DESBORDAMIENTO, nombre, '', [a, b])
        return None
    return resultado


def _funcion(nombre, escrito, a, evaluacion):
    """Una función de un argumento con su control de dominio. Devuelve el
    resultado o None (y deja el motivo en la evaluación)."""
    # Controles previos de dominio (ln y log10 de x > 0, raíz de x >= 0).
    if (nombre == 'ln' or nombre == 'log10') and a <= 0.0:
        _corte(evaluacion, r.FUERA_DEL_DOMINIO, OPERACION_LOGARITMO, escrito, [a])
        return None
    if nombre == 'sqrt' and a < 0.0:
        _corte(evaluacion, r.FUERA_DEL_DOMINIO, OPERACION_RAIZ, escrito, [a])
        return None
    try:
        if nombre == 'sqrt':
            # IEEE 754 obliga a redondear sqrt correctamente: no es inexacta.
            resultado = math.sqrt(a)
        elif nombre == 'abs':
            resultado = math.fabs(a)
        elif nombre == 'signo':
            # Como sign de Scilab: −1, 0 o 1, con signo(0) = 0 (también para −0,0).
            if a > 0.0:
                resultado = 1.0
            elif a < 0.0:
                resultado = -1.0
            else:
                resultado = 0.0
        elif nombre == 'raiz3':
            # Raíz cúbica real: signo(x)·|x|^(1/3), definida para negativos.
            # No está correctamente redondeada: raiz3(64) da 3,9999999999999996.
            raiz = inexactas.potencia(math.fabs(a), 1.0 / 3.0)
            resultado = -raiz if a < 0.0 else raiz
        elif nombre == 'sin':
            resultado = inexactas.seno(a)
        elif nombre == 'cos':
            resultado = inexactas.coseno(a)
        elif nombre == 'tan':
            resultado = inexactas.tangente(a)
        elif nombre == 'exp':
            resultado = inexactas.exponencial(a)
        elif nombre == 'ln':
            resultado = inexactas.logaritmo(a)
        else:
            resultado = inexactas.logaritmo10(a)
    except (ArithmeticError, ValueError):
        # exp(710): OverflowError en CPython, ValueError en MicroPython.
        _corte(evaluacion, r.DESBORDAMIENTO, OPERACION_FUNCION, escrito, [a])
        return None
    # Control posterior: el resultado tiene que ser finito.
    if not es_finito(resultado):
        _corte(evaluacion, r.DESBORDAMIENTO, OPERACION_FUNCION, escrito, [a])
        return None
    return resultado
