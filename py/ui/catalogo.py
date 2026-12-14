# catalogo.py — Catálogo de mensajes de los errores y avisos.
#
# Qué hace: convierte un Problema del motor (motor/problemas.py: lista,
# código, variante y datos tipados) en el texto que ve el usuario: el
# mensaje (qué pasó y dónde) y la sugerencia (cómo corregirlo). Los números
# de los datos (posiciones, topes, valores) se pasan a texto solo con
# numeros.py, con el separador decimal de la página. El motor nunca arma
# estos textos: así un tope vive en una sola constante (por ejemplo,
# numeros.MAX_CARACTERES) y no repetido en los mensajes.
#
# Cada ítem de las listas cerradas (lista, código y variante) tiene
# su función. Un ítem, una causa o una operación sin texto es un error de
# programación (KeyError o ValueError, que el despachador informa como
# "error interno"): tests/test_catalogo.py
# controla que estén todos, y que cada causa y
# cada operación que da el motor tenga su texto.
# El mensaje empieza con el nombre completo del código (en pantalla va
# siempre el nombre completo).

from motor import archivo_csv, datos, edo, expresiones, iterativo, numeros, proyecto
from motor import resultado as r

from . import contrato

# ---------------------------------------------------------------------------
# Textos de las causas (cada una con su constante en el motor o en py/ui)
# ---------------------------------------------------------------------------

# Causas de un mensaje mal formado entre la página y el worker (contrato.py).
_CAUSAS_CONTRATO = {
    contrato.CAUSA_JSON: 'el mensaje no es JSON',
    contrato.CAUSA_FORMA: 'el mensaje no tiene la forma del contrato',
    contrato.CAUSA_VERSION: 'la página y el motor son de versiones distintas',
    contrato.CAUSA_NUMERO: 'el mensaje trae un número que no es texto',
    contrato.CAUSA_GEOMETRIA: 'el mensaje trae un valor de dibujo fuera de [0, 1]',
}

# Causas de "error interno" que no son del contrato.
CAUSA_EXCEPCION = 'excepción'
CAUSA_OCUPADO = 'ocupado'
CAUSA_OPERACION = 'operación desconocida'
_CAUSAS_INTERNAS = {
    CAUSA_EXCEPCION: 'el sitio falló al hacer el cálculo',
    CAUSA_OCUPADO: 'llegó un pedido mientras se calculaba otro',
    CAUSA_OPERACION: 'se pidió una operación que el motor no conoce',
}

# Causa de "número no válido" que no es de numeros.py sino de la interfaz:
# la da vista.Formulario.lista cuando una lista de varios renglones tiene
# un renglón vacío entre renglones con números (al pegar una columna con
# celdas vacías, saltearlo correría los pares x-y sin aviso). Datos:
# 'renglones' (los primeros, desde 1) y 'cantidad' (todos).
CAUSA_RENGLON_VACIO = 'renglón vacío'

# Cuántos renglones vacíos se listan como máximo (los demás se cuentan).
MAX_RENGLONES_LISTADOS = 10

# Causa de "número no válido" de vista.Formulario.lista y .matriz: una
# celda vacía, marcada por un tabulador o un punto y coma, en un renglón con
# valores (al pegar filas o columnas de Excel con celdas vacías, saltearla
# correría los pares x-y o los coeficientes de una fila sin aviso). Datos:
# 'celdas' (las primeras, como [renglón, posición], desde 1) y 'cantidad'
# (todas).
CAUSA_CELDA_VACIA = 'celda vacía'

# Cuántas celdas vacías se listan como máximo (las demás se cuentan).
MAX_CELDAS_LISTADAS = 10

# Las causas de "número no válido" (numeros.py), con su explicación. La de
# un carácter no válido se arma aparte, con la posición y el carácter.
_CAUSAS_NUMERO = {
    numeros.CAUSA_SIN_CIFRAS: 'falta al menos una cifra',
    numeros.CAUSA_EXPONENTE_SIN_CIFRAS: 'el exponente no tiene cifras',
    numeros.CAUSA_CARACTER: 'tiene un carácter que no se esperaba',
    numeros.CAUSA_NO_FINITO: 'el valor no es finito en doble precisión',
    numeros.CAUSA_NO_ENTERO: 'se espera un entero',
}

# Los operadores de una operación binaria que desborda: nombre → (artículo,
# símbolo). El nombre es el que pone expresiones._binaria en los datos.
_BINARIAS = {
    'suma': ('la', '+'),
    'resta': ('la', '-'),
    'producto': ('el', '*'),
    'cociente': ('el', '/'),
    'potencia': ('la', '^'),
}


def _cuenta(a, simbolo, b):
    """Una operación escrita como en la expresión interpretada: suma
    y resta con espacios; producto, cociente y potencia sin ellos."""
    if simbolo == '+' or simbolo == '-':
        return a + ' ' + simbolo + ' ' + b
    return a + simbolo + b

# Espacios y caracteres invisibles que se describen en vez de mostrarse
# entre comillas (en la pantalla no se verían).
_INVISIBLES = {
    ' ': 'un espacio',
    '\t': 'una tabulación',
    '\r': 'un salto de línea',
    '\n': 'un salto de línea',
    ' ': 'un espacio no separable',
    ' ': 'un espacio de cifra',
    ' ': 'un espacio fino',
    ' ': 'un espacio fino no separable',
    '​': 'un espacio de ancho cero',
    '﻿': 'una marca de orden de bytes',
}

# El mayor double finito, leído con el lector propio (tiene 17 cifras: se
# escribe como texto). Se muestra en el mensaje de desbordamiento.
_MAXIMO_DOUBLE = numeros.leer_numero('1.7976931348623157e308', '.').valor


class Mensaje:
    """Texto de un problema: mensaje (qué pasó), sugerencia (cómo
    corregirlo, '' si no hay) y detalle (para reportar un error interno, ''
    en los demás)."""

    def __init__(self, mensaje, sugerencia, detalle):
        self.mensaje = mensaje
        self.sugerencia = sugerencia
        self.detalle = detalle


# ---------------------------------------------------------------------------
# Ayudantes para armar los textos
# ---------------------------------------------------------------------------

def _mayuscula(texto):
    """El texto con la primera letra en mayúscula, si es una letra ASCII
    (los códigos empiezan así; upper no está en la lista permitida)."""
    if len(texto) > 0 and 'a' <= texto[0] <= 'z':
        return chr(ord(texto[0]) - 32) + texto[1:]
    return texto


def _frase(codigo, explicacion):
    """"Código: explicación." con el nombre completo del código."""
    return _mayuscula(codigo) + ': ' + explicacion + '.'


def _entero(n):
    """Texto de un entero (posición, tope o largo), con numeros.py."""
    return numeros.entero_a_texto(n)


def _valor(x, separador):
    """Texto de un double con la cadena más corta de ida y vuelta y el
    separador de la página."""
    return numeros.con_separador(numeros.texto_mas_corto(x), separador)


def _entre_parentesis_si_negativo(x, separador):
    """El valor, entre paréntesis si empieza con signo ("(-8)^0,5")."""
    texto = _valor(x, separador)
    if texto.startswith('-'):
        return '(' + texto + ')'
    return texto


def _caracter(c):
    """Cómo se nombra un carácter en un mensaje: entre comillas, o descrito
    si no se vería (un espacio, una tabulación, un carácter de control)."""
    if c in _INVISIBLES:
        return _INVISIBLES[c]
    if ord(c) < 32 or ord(c) == 127:
        return 'un carácter de control'
    return '"' + c + '"'


def _en_posicion(datos):
    """' en la posición N' si los datos traen una posición, o ''."""
    posicion = datos.get('posicion')
    if posicion is None:
        return ''
    return ' en la posición ' + _entero(posicion)


def _ejemplo_decimal(separador):
    """Un número de ejemplo con el separador de la página: "2,5" o "2.5"
    (un texto fijo, no un double pasado a texto)."""
    return numeros.con_separador('2.5', separador)


# ---------------------------------------------------------------------------
# motivo_corte
# ---------------------------------------------------------------------------

def _error_interno(problema, separador):
    """'error interno': un error de programación del sitio, nunca del
    cálculo. datos: 'causa' (una de las de arriba o de contrato.py) y, si
    hubo una excepción, 'detalle' (texto de diagnostico.py)."""
    causa = problema.datos.get('causa', '')
    if causa in _CAUSAS_CONTRATO:
        explicacion = _CAUSAS_CONTRATO[causa]
    else:
        explicacion = _CAUSAS_INTERNAS.get(causa, 'causa no registrada')
    if causa == contrato.CAUSA_VERSION:
        sugerencia = 'Recargá la página para usar la versión nueva del sitio.'
    else:
        sugerencia = 'No es un error de tu cálculo. Recargá la página; si se repite, reportalo con el detalle.'
    return Mensaje(_frase(r.ERROR_INTERNO, explicacion), sugerencia, problema.datos.get('detalle', ''))


def _memoria_insuficiente(problema, separador):
    """'memoria insuficiente': mensaje fijo y corto, sin datos, porque
    se arma con poca memoria (respuesta mínima, sin tabla parcial)."""
    return Mensaje(_frase(r.MEMORIA_INSUFICIENTE, 'el navegador no pudo reservar memoria para este cálculo'),
                   'Achicá el problema (menos filas, pasos o iteraciones) y volvé a intentar.', '')


def _fuera_del_dominio_interprete(problema, separador):
    """'fuera del dominio', variante intérprete: la operación y sus
    operandos. datos: operacion (una de expresiones.OPERACION_*), escrito
    (la función como se escribió, para ln/log10 y raíz) y valores."""
    datos = problema.datos
    operacion = datos['operacion']
    valores = datos['valores']
    sugerencia = 'Revisá la expresión o el valor de la variable: la operación no está definida ahí.'
    if operacion == expresiones.OPERACION_DIVISION_POR_CERO:
        cuenta = _cuenta(_entre_parentesis_si_negativo(valores[0], separador), '/',
                         _entre_parentesis_si_negativo(valores[1], separador))
    elif operacion == expresiones.OPERACION_BASE_NEGATIVA:
        cuenta = _cuenta(_entre_parentesis_si_negativo(valores[0], separador), '^',
                         _entre_parentesis_si_negativo(valores[1], separador))
        sugerencia = ('Con base negativa, el exponente tiene que ser entero. Para la raíz cúbica real '
                      'de un negativo, usá raiz3.')
    elif operacion == expresiones.OPERACION_CERO_A_NEGATIVO:
        cuenta = _cuenta(_valor(valores[0], separador), '^', _entre_parentesis_si_negativo(valores[1], separador))
    elif operacion == expresiones.OPERACION_LOGARITMO or operacion == expresiones.OPERACION_RAIZ:
        cuenta = datos['escrito'] + '(' + _valor(valores[0], separador) + ')'
    else:
        # Una operación sin texto es un error de programación (sube como
        # "error interno" desde el despachador).
        raise ValueError('operación sin texto en el catálogo: ' + operacion)
    return Mensaje(_frase(r.FUERA_DEL_DOMINIO, operacion + ': ' + cuenta), sugerencia, '')


def _desbordamiento_interprete(problema, separador):
    """'desbordamiento o resultado no numérico', variante intérprete:
    el argumento estaba en el dominio, pero el resultado no es finito.
    datos: operacion ('función' o el nombre de la operación binaria),
    escrito (la función) y valores."""
    datos = problema.datos
    operacion = datos['operacion']
    valores = datos['valores']
    if operacion == expresiones.OPERACION_FUNCION:
        explicacion = datos['escrito'] + '(' + _valor(valores[0], separador) + ') no da un número finito'
    else:
        articulo, simbolo = _BINARIAS[operacion]
        explicacion = (articulo + ' ' + operacion + ' '
                       + _cuenta(_entre_parentesis_si_negativo(valores[0], separador), simbolo,
                                 _entre_parentesis_si_negativo(valores[1], separador))
                       + ' no da un número finito')
    sugerencia = ('El resultado pasa del mayor número de doble precisión (' + _valor(_MAXIMO_DOUBLE, separador)
                  + '). Revisá la expresión o achicá los valores.')
    return Mensaje(_frase(r.DESBORDAMIENTO, explicacion), sugerencia, '')


# ---------------------------------------------------------------------------
# error_validacion
# ---------------------------------------------------------------------------

def _explicacion_numero(causa, datos, separador):
    """Explicación y sugerencia de una causa de "número no válido"."""
    if causa == CAUSA_RENGLON_VACIO:
        cantidad = datos['cantidad']
        renglones = [_entero(n) for n in datos['renglones']]
        if cantidad == 1:
            explicacion = 'el renglón ' + renglones[0] + ' está vacío'
        else:
            explicacion = 'los renglones ' + _con_resto(renglones, cantidad) + ' están vacíos'
        sugerencia = ('Cada renglón es un valor, y las listas que van de a pares (como x e y) se emparejan '
                      'renglón por renglón: escribí el valor que falta o borrá ese renglón (en las dos listas, '
                      'si van de a pares). Los renglones vacíos del principio y del final no cuentan.')
        return explicacion, sugerencia
    if causa == CAUSA_CELDA_VACIA:
        cantidad = datos['cantidad']
        # Cada celda: "la celda 2 del renglón 1".
        celdas = ['la celda ' + _entero(posicion) + ' del renglón ' + _entero(renglon)
                  for renglon, posicion in datos['celdas']]
        if cantidad == 1:
            explicacion = celdas[0] + ' está vacía'
        else:
            explicacion = 'están vacías ' + _con_resto(celdas, cantidad)
        sugerencia = ('Cada tabulador o punto y coma separa una celda, como al pegar de Excel: una celda vacía '
                      'correría los valores que siguen (los pares x-y o los coeficientes de la fila). Escribí '
                      'el valor que falta o borrá ese separador. Los espacios no separan celdas: varios '
                      'seguidos cuentan como uno solo.')
        return explicacion, sugerencia
    if causa == numeros.CAUSA_CARACTER:
        caracter = datos['caracter']
        explicacion = 'no se esperaba ' + _caracter(caracter) + _en_posicion(datos)
        otro = '.' if separador == ',' else ','
        if caracter == otro:
            sugerencia = ('El separador decimal elegido es "' + separador + '" y no se usan separadores de '
                          'miles: escribí, por ejemplo, ' + _ejemplo_decimal(separador) + '.')
        else:
            sugerencia = ('Un número lleva cifras, a lo sumo un separador decimal ("' + separador
                          + '"), un signo al principio y un exponente con e (por ejemplo, 1e-3).')
        return explicacion, sugerencia
    explicacion = _CAUSAS_NUMERO[causa]
    if causa == numeros.CAUSA_SIN_CIFRAS:
        sugerencia = 'Escribí el número con cifras, por ejemplo ' + _ejemplo_decimal(separador) + '.'
    elif causa == numeros.CAUSA_EXPONENTE_SIN_CIFRAS:
        sugerencia = 'Después de la e va un entero, por ejemplo 1e-3.'
    elif causa == numeros.CAUSA_NO_FINITO:
        sugerencia = ('El mayor número de doble precisión es ' + _valor(_MAXIMO_DOUBLE, separador)
                      + '. Cambiá la escala de los datos.')
    else:
        sugerencia = 'Escribilo sin separador decimal ni exponente, por ejemplo 40.'
    return explicacion, sugerencia


def _numero_no_valido(problema, separador):
    """'número no válido'. Lo da el lector (datos: causa, texto
    y, si es un carácter, posicion y caracter) o el intérprete con un
    literal (datos: causa expresiones.CAUSA_LITERAL, posicion, literal y
    causa_numero)."""
    datos = problema.datos
    if datos['causa'] == expresiones.CAUSA_LITERAL:
        explicacion, sugerencia = _explicacion_numero(datos['causa_numero'], {}, separador)
        texto = 'el número ' + datos['literal'] + _en_posicion(datos) + ' ' + explicacion
        return Mensaje(_frase(r.NUMERO_NO_VALIDO, texto), sugerencia, '')
    explicacion, sugerencia = _explicacion_numero(datos['causa'], datos, separador)
    return Mensaje(_frase(r.NUMERO_NO_VALIDO, explicacion), sugerencia, '')


def _fuera_de_rango_largo(problema, separador):
    """'parámetro fuera de rango', variante largo: el texto pasa del
    tope de caracteres y no se miró. datos: tope y largo."""
    datos = problema.datos
    explicacion = ('el texto tiene ' + _entero(datos['largo']) + ' caracteres y el máximo es '
                   + _entero(datos['tope']))
    return Mensaje(_frase(r.FUERA_DE_RANGO, explicacion),
                   'Acortalo: un número o una expresión tienen a lo sumo ' + _entero(datos['tope'])
                   + ' caracteres.', '')


def _lista_de_nombres():
    """Funciones y constantes del intérprete, en orden alfabético, para la
    sugerencia de un nombre desconocido."""
    nombres = []
    for nombre in expresiones.FUNCIONES:
        nombres.append(nombre)
    for nombre in expresiones.CONSTANTES:
        nombres.append(nombre)
    return ', '.join(sorted(nombres))


def _explicacion_expresion(datos, separador):
    """Explicación y sugerencia de cada causa de "expresión no válida".
    Una causa sin texto da KeyError (error de programación)."""
    causa = datos['causa']
    if causa == expresiones.CAUSA_DOS_SEPARADORES:
        return ('un número con dos separadores decimales',
                'Cada número lleva a lo sumo un separador decimal ("' + separador + '").')
    if causa == expresiones.CAUSA_NOMBRE:
        if datos['sugerido'] != '':
            sugerencia = '¿Quisiste escribir ' + datos['sugerido'] + '? Las mayúsculas cuentan.'
        elif datos['producto'] is not None:
            variable, resto = datos['producto']
            sugerencia = 'Si es un producto, escribí el * explícito: ' + variable + '*' + resto + '.'
        else:
            sugerencia = 'Los nombres que se conocen son ' + _lista_de_nombres() + ', y las variables de la fórmula.'
        return 'nombre desconocido: ' + datos['nombre'], sugerencia
    if causa == expresiones.CAUSA_PUNTO_Y_COMA:
        return ('";" no se usa: las funciones tienen un solo argumento',
                'Escribí cada función con un solo argumento, por ejemplo sin(x).')
    if causa == expresiones.CAUSA_OTRO_SEPARADOR:
        return ('el separador decimal elegido es "' + datos['separador'] + '": "' + datos['otro']
                + '" no se usa (las funciones tienen un solo argumento)',
                'Escribí los decimales con "' + datos['separador'] + '", por ejemplo '
                + _ejemplo_decimal(datos['separador']) + '.')
    if causa == expresiones.CAUSA_SEPARADOR_SOLO:
        return ('separador decimal sin cifras',
                'Escribí al menos una cifra junto al separador, por ejemplo ' + _ejemplo_decimal(separador) + '.')
    if causa == expresiones.CAUSA_CARACTER:
        return ('carácter no válido: ' + _caracter(datos['caracter']),
                'Se usan cifras, letras, + - * / ^ ** y paréntesis.')
    if causa == expresiones.CAUSA_VACIA:
        return 'la expresión está vacía', 'Escribí una fórmula, por ejemplo x^2 - 2.'
    if causa == expresiones.CAUSA_SIN_ARGUMENTO:
        return ('después de ' + datos['funcion'] + ' va el argumento entre paréntesis',
                'Escribí ' + datos['funcion'] + '(x).')
    if causa == expresiones.CAUSA_CIERRE_SIN_OPERANDO:
        return ('falta un operando antes de ")"',
                'Escribí algo entre los paréntesis o quitá el operador que queda suelto.')
    if causa == expresiones.CAUSA_CIERRE_SIN_ABRIR:
        return 'paréntesis que cierra sin abrir', 'Quitá ese ")" o agregá el "(" que le corresponde.'
    if causa == expresiones.CAUSA_OPERADOR_SIN_OPERANDO:
        return ('falta un operando antes de "' + datos['operador'] + '"',
                'Escribí un número, una variable o un paréntesis antes del operador.')
    if causa == expresiones.CAUSA_ANIDAMIENTO:
        return ('anidamiento mayor que el máximo (' + _entero(datos['tope']) + '): se cuentan a la vez los '
                'paréntesis abiertos (una función con su paréntesis cuenta 1), los signos y los '
                'operadores que esperan su segundo operando',
                'Simplificá la expresión o partila en pasos más cortos.')
    if causa == expresiones.CAUSA_TERMINA_SIN_OPERANDO:
        return 'la expresión termina sin operando', 'Completá la última operación.'
    if causa == expresiones.CAUSA_SIN_CERRAR:
        return 'paréntesis sin cerrar', 'Agregá el ")" que falta.'
    if causa == expresiones.CAUSA_FALTA_OPERADOR:
        return ('falta un operador antes de "' + datos['despues'] + '"',
                'Escribí la multiplicación explícita: ' + datos['antes'] + '*' + datos['despues'] + '.')
    raise ValueError('causa sin texto en el catálogo: ' + causa)


def _expresion_no_valida(problema, separador):
    """'expresión no válida': con la posición y una sugerencia."""
    datos = problema.datos
    explicacion, sugerencia = _explicacion_expresion(datos, separador)
    codigo = r.EXPRESION_NO_VALIDA
    if datos.get('posicion') is not None:
        # "Expresión no válida en la posición 3: …"
        return Mensaje(_mayuscula(codigo) + _en_posicion(datos) + ': ' + explicacion + '.', sugerencia, '')
    return Mensaje(_frase(codigo, explicacion), sugerencia, '')


# ---------------------------------------------------------------------------
# advertencias
# ---------------------------------------------------------------------------

def _leido_como_cero(problema, separador):
    """'número distinto de 0 leído como 0'. datos: texto."""
    return Mensaje(_frase(r.LEIDO_COMO_CERO, '"' + problema.datos['texto'] + '" es más chico que el menor '
                          'número de doble precisión'),
                   'Si no es lo que querías, cambiá la escala de los datos.', '')


def _leido_como_subnormal(problema, separador):
    """'número leído como subnormal (con menos precisión)'. datos: texto."""
    return Mensaje(_frase(r.LEIDO_COMO_SUBNORMAL, '"' + problema.datos['texto'] + '" se guarda con menos '
                          'de 53 bits de precisión'),
                   'Si la precisión importa, cambiá la escala de los datos.', '')


def _bordes_quitados(problema, separador):
    """'espacios de los bordes quitados': muestra lo que se leyó, sin
    los bordes (que entre comillas no se verían bien). datos: texto."""
    limpio = problema.datos['texto'].strip(numeros.BORDES)
    return Mensaje(_frase(r.BORDES_QUITADOS, 'se leyó "' + limpio + '"'), '', '')


def _cero_a_la_cero(problema, separador):
    """'0^0 tomado como 1 por convención'."""
    return Mensaje(_frase(r.CERO_A_LA_CERO, 'como en Python y en los polinomios (Excel da #NUM!)'), '', '')


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------

def _plural(cantidad, singular, plural):
    """"1 celda" o "3 celdas": la cantidad con la palabra que corresponde."""
    return _entero(cantidad) + ' ' + (singular if cantidad == 1 else plural)


def _enumerar(partes):
    """Une textos como en castellano: "a", "a y b", "a, b y c"."""
    if len(partes) == 1:
        return partes[0]
    return ', '.join(partes[:len(partes) - 1]) + ' y ' + partes[len(partes) - 1]


def _con_resto(partes, cantidad):
    """Las partes listadas, y las que faltan contadas: "a, b y c" si están
    todas, o "a, b, c y 7 más" si hay cantidad − 3 sin listar."""
    if cantidad > len(partes):
        return ', '.join(partes) + ' y ' + _entero(cantidad - len(partes)) + ' más'
    return _enumerar(partes)


def _filas(filas, cantidad):
    """"la fila 5" o "las filas 5, 9 y 12" (o "5, 9, 12 y 3 más")."""
    textos = [_entero(f) for f in filas]
    if cantidad == 1:
        return 'la fila ' + textos[0]
    return 'las filas ' + _con_resto(textos, cantidad)


def _numero_del_elemento(datos):
    """' N' con el índice del elemento de una lista (pico o hueco), o ''."""
    if 'indice' in datos:
        return ' ' + _entero(datos['indice'])
    return ''


# Nombre de cada parámetro de datos.fuera_de_rango, para el mensaje.
_PARAMETROS = {
    datos.PARAM_FILAS: 'la cantidad de filas',
    datos.PARAM_COLUMNAS: 'la cantidad de columnas',
    datos.PARAM_SISTEMA: 'el tamaño n del sistema',
    datos.PARAM_VECTOR: 'el vector b',
    datos.PARAM_PUNTOS: 'la cantidad de puntos',
    datos.PARAM_PASO: 'el paso Δt',
    datos.PARAM_AMPLITUD: 'la amplitud',
    datos.PARAM_DESVIO: 'el desvío σ del ruido',
    datos.PARAM_SEMILLA: 'la semilla',
    datos.PARAM_PICOS: 'la cantidad de picos',
    datos.PARAM_PICO_DURACION: 'la duración del pico',
    datos.PARAM_HUECOS: 'la cantidad de huecos',
    datos.PARAM_HUECO_HASTA: 'el hueco',
    datos.PARAM_REINICIOS: 'la cantidad de reinicios',
    datos.PARAM_PICO: 'el pico',
    datos.PARAM_HUECO: 'el hueco',
    datos.PARAM_REINICIO: 'el reinicio',
    datos.PARAM_SERIE: 'la serie simulada',
    datos.PARAM_ARCHIVO: 'el archivo',
}


def _fuera_de_rango_carga(problema, separador):
    """'parámetro fuera de rango', variante semilla y topes de datos:
    cuál y su rango válido. datos: parametro, causa (datos.CAUSA_*) y lo
    que pide cada causa (ver datos.py)."""
    d = problema.datos
    nombre = _PARAMETROS[d['parametro']] + _numero_del_elemento(d)
    causa = d['causa']
    if causa == datos.CAUSA_ENTERO_ENTRE:
        rango = 'un entero de ' + _entero(d['minimo']) + ' a ' + _entero(d['maximo'])
        if 'cantidad' in d:
            explicacion = nombre + ' es ' + _entero(d['cantidad']) + ' y tiene que ser ' + rango
        else:
            explicacion = nombre + ' tiene que ser ' + rango
        sugerencia = 'Elegí ' + rango + '.'
    elif causa == datos.CAUSA_POSITIVO:
        explicacion = nombre + ' tiene que ser mayor que 0'
        sugerencia = 'Escribí un valor positivo, por ejemplo ' + _ejemplo_decimal(separador) + '.'
    elif causa == datos.CAUSA_NO_NEGATIVO:
        explicacion = nombre + ' tiene que ser mayor o igual que 0'
        sugerencia = 'Escribí 0 o un valor positivo.'
    elif causa == datos.CAUSA_TOPE:
        explicacion = nombre + ' es ' + _entero(d['cantidad']) + ' y el máximo es ' + _entero(d['tope'])
        sugerencia = ('Achicá los datos hasta ' + _entero(d['tope'])
                      + ' como máximo, para que la página no se cuelgue.')
    elif causa == datos.CAUSA_TOPE_ARCHIVO:
        explicacion = nombre + ' pasa del máximo de ' + _entero(d['tope']) + ' bytes'
        if 'cantidad' in d:
            explicacion = nombre + ' tiene ' + _entero(d['cantidad']) + ' caracteres y el máximo es ' \
                + _entero(d['tope'])
        sugerencia = ('Partí el archivo o sacá columnas que no uses: con más, la página se puede colgar '
                      'al leerlo.')
    elif causa == datos.CAUSA_HUECO_INVERTIDO:
        explicacion = nombre + ' termina antes de empezar ("desde" es mayor que "hasta")'
        sugerencia = 'Escribí "desde" menor o igual que "hasta".'
    elif causa == datos.CAUSA_FIN_NO_FINITO:
        explicacion = 'el final del pico' + _numero_del_elemento(d) + ' (inicio + duración) no es un número finito'
        sugerencia = 'Achicá el inicio o la duración del pico.'
    elif causa == datos.CAUSA_NO_CUADRADA:
        explicacion = ('la matriz tiene ' + _entero(d['filas']) + ' filas, pero la fila ' + _entero(d['fila'])
                       + ' tiene ' + _plural(d['largo'], 'elemento', 'elementos'))
        sugerencia = 'Completá la matriz para que sea cuadrada (n filas de n elementos).'
    elif causa == datos.CAUSA_VECTOR_DISTINTO:
        explicacion = ('el vector b tiene ' + _plural(d['cantidad'], 'elemento', 'elementos')
                       + ' y la matriz tiene ' + _plural(d['tope'], 'fila', 'filas'))
        sugerencia = 'El vector b lleva un elemento por cada fila de la matriz.'
    elif causa == datos.CAUSA_SIN_FILAS:
        rango = ('t va de ' + _valor(d['primero'], separador) + ' a ' + _valor(d['ultimo'], separador))
        if d['parametro'] == datos.PARAM_REINICIO:
            explicacion = (nombre + ' no cae en ninguna fila después de la primera, así que no tendría efecto ('
                           + rango + ')')
            sugerencia = 'Elegí un momento mayor que el primer t y menor o igual que el último.'
        elif d['parametro'] == datos.PARAM_PICO:
            explicacion = nombre + ' no cae en ninguna fila, así que no tendría efecto (' + rango + ')'
            sugerencia = 'Elegí un inicio dentro de la serie, con una duración de al menos un paso.'
        else:
            explicacion = nombre + ' no cae en ninguna fila, así que no tendría efecto (' + rango + ')'
            sugerencia = 'Elegí un hueco que incluya al menos un t de la serie.'
    elif causa == datos.CAUSA_SIN_RESOLUCION:
        explicacion = ('el paso es demasiado chico para t de hasta ' + _valor(d['maximo'], separador)
                       + ': los t se repetirían o el paso dejaría de ser constante')
        sugerencia = ('Con t de hasta ' + _valor(d['maximo'], separador) + ', el paso tiene que ser mayor que '
                      + _valor(d['minimo'], separador) + '. O empezá t más cerca de 0.')
    elif causa == datos.CAUSA_SUBMUESTREO:
        explicacion = ('con estacionalidad diaria, el paso tiene que ser menor que medio día ('
                       + _entero(d['limite']) + ' ' + d['unidad'] + ')')
        sugerencia = ('Achicá el paso: con medio día o más, la onda diaria no se ve '
                      '(hay a lo sumo dos muestras por día).')
    elif causa == datos.CAUSA_TASA_NEGATIVA:
        explicacion = ('con el contador, el valor es una tasa y no puede ser negativo, pero en la fila '
                       + _entero(d['fila']) + ' (t = ' + _valor(d['t'], separador) + ') da '
                       + _valor(d['valor'], separador))
        sugerencia = ('Subí la base, o achicá el ruido, la amplitud o los picos negativos; o simulá sin contador. '
                      'El sitio no recorta valores solo.')
    else:
        raise ValueError('causa sin texto en el catálogo: ' + causa)
    return Mensaje(_frase(r.FUERA_DE_RANGO, explicacion), sugerencia, '')


def _celdas_vacias(problema, separador):
    """'celdas vacías o no numéricas': cuántas y dónde. datos:
    cantidad, celdas ([fila, columna], desde 1) y nombres (de las
    columnas)."""
    d = problema.datos
    partes = []
    for fila, columna in d['celdas']:
        partes.append('fila ' + _entero(fila) + ' (' + d['nombres'][columna - 1] + ')')
    explicacion = _plural(d['cantidad'], 'celda', 'celdas') + ', en ' + _con_resto(partes, d['cantidad'])
    if d.get('motivo') == archivo_csv.MOTIVO_EXPORTAR:
        # Al exportar: las celdas tienen un texto que no es un número.
        return Mensaje(_frase(r.CELDAS_VACIAS, explicacion + ' no son números'),
                       'Corregí esas celdas antes de exportar: al volver a leerlas con otro separador '
                       'decimal podrían cambiar.', '')
    return Mensaje(_frase(r.CELDAS_VACIAS, explicacion),
                   'Borrá esas filas o completalas: el sitio no rellena ni interpola valores solo.', '')


def _desbordamiento_simulador(problema, separador):
    """'desbordamiento o resultado no numérico', variante del simulador de
    carga. datos: fila, componente (datos.COMPONENTE_*) y,
    salvo si el que desborda es t, t."""
    d = problema.datos
    fila = _entero(d['fila'])
    componente = d['componente']
    if componente == datos.COMPONENTE_T:
        explicacion = 'en la fila ' + fila + ', t = t₀ + (fila − 1)·Δt no da un número finito'
        sugerencia = 'Achicá t₀, el paso o la cantidad de puntos.'
    else:
        nombres = {
            datos.COMPONENTE_TENDENCIA: 'la tendencia',
            datos.COMPONENTE_VALOR: 'la suma de los componentes',
            datos.COMPONENTE_CONTADOR: 'el contador',
        }
        if componente not in nombres:
            raise ValueError('componente sin texto en el catálogo: ' + componente)
        explicacion = ('en la fila ' + fila + ' (t = ' + _valor(d['t'], separador) + '), '
                       + nombres[componente] + ' no da un número finito')
        sugerencia = ('El valor pasa del mayor número de doble precisión (' + _valor(_MAXIMO_DOUBLE, separador)
                      + '). Achicá la base, la tasa de la tendencia, la amplitud, el desvío o los picos.')
    return Mensaje(_frase(r.DESBORDAMIENTO, explicacion), sugerencia, '')


def _reinicio_contador(problema, separador):
    """'posible reinicio de un contador': dónde baja. datos: columna,
    cantidad y filas."""
    d = problema.datos
    explicacion = ('en la columna ' + d['columna'] + ', el valor baja en ' + _filas(d['filas'], d['cantidad']))
    return Mensaje(_frase(r.REINICIO_CONTADOR, explicacion),
                   'Un contador acumulado no baja solo: si se reinició, tenelo en cuenta al calcular tasas. '
                   'El sitio no lo corrige.', '')


def _x_muy_cercanas(problema, separador):
    """'x muy cercanas': qué filas. datos: columna, umbral, cantidad y
    pares ([fila, fila])."""
    d = problema.datos
    partes = ['filas ' + _entero(a) + ' y ' + _entero(b) for a, b in d['pares']]
    explicacion = ('en la columna ' + d['columna'] + ', ' + _con_resto(partes, d['cantidad'])
                   + ' están a menos de ' + _valor(d['umbral'], separador)
                   + ' (una milmillonésima del rango de las x)')
    return Mensaje(_frase(r.X_MUY_CERCANAS, explicacion),
                   'El polinomio de interpolación puede volverse inestable. El umbral es una heurística: '
                   'revisá si esos puntos son en realidad el mismo.', '')


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------

def _fila_del_archivo(d):
    """' en la fila N del archivo' (y ', campo M' si lo hay), o ''."""
    if d.get('fila', 0) == 0:
        return ''
    texto = ' en la fila ' + _entero(d['fila']) + ' del archivo'
    if 'campo' in d:
        texto = texto + ', campo ' + _entero(d['campo'])
    return texto


def _csv_mal_formado(problema, separador):
    """'CSV mal formado': por qué no se puede leer como
    tabla. datos: causa (archivo_csv.CAUSA_*) y lo que pide cada causa."""
    d = problema.datos
    causa = d['causa']
    if causa == archivo_csv.CAUSA_COMILLAS_SIN_CERRAR:
        explicacion = 'hay comillas que se abren y no se cierran' + _fila_del_archivo(d)
        sugerencia = ('Revisá esa fila: un campo entre comillas termina con otra comilla, y una comilla '
                      'dentro del campo se escribe doble ("").')
    elif causa == archivo_csv.CAUSA_TEXTO_TRAS_COMILLAS:
        explicacion = 'después de cerrar las comillas sigue otro texto' + _fila_del_archivo(d)
        sugerencia = ('Revisá esa fila: después de la comilla que cierra un campo va el separador de campos '
                      'o el fin de la fila.')
    elif causa == archivo_csv.CAUSA_CAMPOS_DISTINTOS:
        explicacion = ('la fila ' + _entero(d['fila']) + ' del archivo tiene '
                       + _plural(d['cantidad'], 'campo', 'campos') + ' y la tabla tiene ' + _entero(d['esperada']))
        sugerencia = ('Revisá el separador de campos elegido y esa fila: todas las filas tienen que tener la '
                      'misma cantidad de campos.')
    elif causa == archivo_csv.CAUSA_SEPARADORES:
        explicacion = 'la coma no puede ser a la vez el separador de campos y el decimal'
        sugerencia = 'Con coma entre campos, elegí el punto decimal; con coma decimal, el punto y coma entre campos.'
    elif causa == archivo_csv.CAUSA_POCAS_COLUMNAS:
        explicacion = ('el archivo tiene ' + _plural(d['cantidad'], 'columna', 'columnas')
                       + ' y una tabla necesita al menos 2')
        sugerencia = 'Revisá el separador de campos elegido: con el equivocado, cada fila queda en un solo campo.'
    elif causa == archivo_csv.CAUSA_SIN_DATOS:
        explicacion = 'el archivo no tiene filas de datos'
        sugerencia = 'Elegí un archivo con al menos una fila de datos.'
    elif causa == archivo_csv.CAUSA_FORMATO:
        explicacion = ('es una exportación del sitio con un formato que esta versión no conoce ("'
                       + d['formato'] + '")')
        sugerencia = 'Abrilo con la versión del sitio que lo exportó, o exportalo de nuevo.'
    elif causa == archivo_csv.CAUSA_METADATO:
        explicacion = 'el bloque de datos del archivo (' + d['clave'] + ') no es válido' + _fila_del_archivo(d)
        sugerencia = 'El archivo se cambió después de exportarlo: exportalo de nuevo desde el sitio.'
    else:
        explicacion = ('el archivo dice tener ' + _plural(d['declaradas'], 'fila', 'filas') + ' de datos y tiene '
                       + _entero(d['encontradas']))
        sugerencia = 'Puede estar cortado: exportalo de nuevo desde el sitio.'
    return Mensaje(_frase(r.CSV_MAL_FORMADO, explicacion), sugerencia, '')


def _csv_guardado_desde_excel(problema, separador):
    """Aviso de un CSV del sitio que se volvió a guardar desde Excel:
    Excel escribe lo que muestra, con a lo sumo 15 cifras."""
    return Mensaje(_frase(r.CSV_GUARDADO_DESDE_EXCEL,
                          'Excel escribe cada número como lo muestra (a lo sumo 15 cifras, o las del formato '
                          'de la celda), así que los valores pueden no ser los que exportó el sitio'),
                   'Para un ida y vuelta exacto, usá la exportación común o el proyecto .json, sin pasar por Excel.',
                   '')


def _celdas_para_excel(d):
    """"fila 1 (y) y fila 2 (x)" con las celdas de un aviso de exportación."""
    partes = []
    for fila, columna in d['celdas']:
        partes.append('fila ' + _entero(fila) + ' (' + d['nombres'][columna - 1] + ')')
    return _con_resto(partes, d['cantidad'])


def _redondeados_para_excel(problema, separador):
    """Aviso de "exportar para Excel": valores que necesitan 16 o 17
    cifras y llegan a Excel redondeados a 15. datos: cantidad, celdas y
    nombres."""
    d = problema.datos
    explicacion = (_plural(d['cantidad'], 'valor necesita', 'valores necesitan') + ' 16 o 17 cifras y Excel '
                   'lee a lo sumo 15, así que llegan redondeados: ' + _celdas_para_excel(d))
    return Mensaje(_frase(r.REDONDEADOS_PARA_EXCEL, explicacion),
                   'Para conservar todas las cifras, usá la exportación común (del sitio al sitio).', '')


def _fuera_de_excel(problema, separador):
    """Aviso de "exportar para Excel": valores que, con 15 cifras,
    quedan con |x| ≥ 10³⁰⁸ o con 0 < |x| < 2,2251·10⁻³⁰⁸, que Excel no lee
    como número. datos: cantidad, celdas y nombres."""
    d = problema.datos
    explicacion = (_plural(d['cantidad'], 'valor queda', 'valores quedan') + ' fuera de lo que Excel lee como '
                   'número (de 2,2251·10⁻³⁰⁸ a 10³⁰⁸ en valor absoluto): ' + _celdas_para_excel(d))
    return Mensaje(_frase(r.FUERA_DE_EXCEL, explicacion),
                   'Excel los va a mostrar como texto o como 0: cambiá de escala esa columna antes de exportar.', '')


# ---------------------------------------------------------------------------
# Proyecto .json
# ---------------------------------------------------------------------------

# Sugerencia para un archivo que se cambió después de guardarlo.
_GUARDAR_DE_NUEVO = 'El archivo se cambió después de guardarlo: guardalo de nuevo desde el sitio.'


def _proyecto_mal_formado(problema, separador):
    """'proyecto mal formado': por qué no se puede abrir.
    datos: causa (proyecto.CAUSA_*) y lo que pide cada causa."""
    d = problema.datos
    causa = d['causa']
    if causa == proyecto.CAUSA_JSON:
        if 'linea' in d:
            explicacion = ('el archivo no es un JSON válido (el error está en la línea ' + _entero(d['linea'])
                           + ', columna ' + _entero(d['columna']) + ')')
        else:
            explicacion = 'el archivo no es un JSON que se pueda leer (tiene demasiados niveles anidados)'
        sugerencia = 'Si lo cambiaste a mano, revisá ese lugar; si no, guardalo de nuevo desde el sitio.'
    elif causa == proyecto.CAUSA_NO_ES_PROYECTO:
        explicacion = 'el archivo no es un proyecto guardado desde el sitio'
        sugerencia = 'Elegí un .json guardado desde el sitio. Para datos de otro programa, importá un CSV.'
    elif causa == proyecto.CAUSA_FORMATO:
        explicacion = 'es un proyecto con un formato que esta versión no conoce ("' + d['formato'] + '")'
        sugerencia = 'Abrilo con la versión del sitio que lo guardó.'
    elif causa == proyecto.CAUSA_CLAVE_REPETIDA:
        explicacion = 'la clave "' + d['clave'] + '" aparece dos veces en el mismo objeto'
        sugerencia = _GUARDAR_DE_NUEVO
    elif causa == proyecto.CAUSA_VALOR:
        explicacion = 'la celda "' + d['ruta'] + '" tendría que ser un número escrito con punto, y no lo es'
        sugerencia = _GUARDAR_DE_NUEVO
    elif 'referencia' in d:
        # Dos campos que tendrían que coincidir (la cantidad de celdas de dos
        # columnas): no se sabe cuál está mal.
        explicacion = ('el campo "' + d['ruta'] + '" no tiene la misma cantidad de elementos que "'
                       + d['referencia'] + '"')
        sugerencia = _GUARDAR_DE_NUEVO
    else:
        explicacion = 'el campo "' + d['ruta'] + '" falta, sobra o no tiene la forma del formato 1'
        sugerencia = _GUARDAR_DE_NUEVO
    return Mensaje(_frase(r.PROYECTO_MAL_FORMADO, explicacion), sugerencia, '')


# ---------------------------------------------------------------------------
# Unidades
# ---------------------------------------------------------------------------

# Nombres que se muestran de los campos comunes de los formularios de las
# unidades (los demás se muestran con su nombre).
_NOMBRES_DE_CAMPOS = {
    'ema': 'el EMA',
    'maximo': 'el máximo de iteraciones',
    'a': 'a',
    'b': 'b',
    'x0': 'x₀',
    'cota_m': 'M',
}

# Nombres propios de una unidad, para un campo que en otra se llama distinto
# (en SEL e interpolación): variante → campo → nombre. Mandan sobre los
# comunes.
_NOMBRES_POR_VARIANTE = {
    'SEL': {
        'A': 'la matriz A',
        'b': 'el vector b',
        'x0': 'x⁽⁰⁾',
        'omega': 'ω',
        'capacidades': 'las capacidades',
    },
    'interpolación y ajustes': {
        'plazo': 'el plazo de entrega',
    },
}

# Nombres de los parámetros de interpolación (el dato 'parametro' de los
# problemas de motor/interpolacion.py).
_NOMBRES_DE_PARAMETROS = {
    'nodos': 'la cantidad de puntos',
    'grado': 'el grado',
    'datos': 'la cantidad de datos',
}

# Sugerencias para causas propias de una unidad: (variante, causa) →
# sugerencia (las de EDO). Sin entrada, la común.
_SUGERENCIAS_POR_CAUSA = {
    (edo.VARIANTE_EDO, edo.CAUSA_H_NO_POSITIVO): 'Escribí un paso positivo.',
    (edo.VARIANTE_EDO, edo.CAUSA_PASO_NO_DIVIDE):
        'Elegí un h que entre un número entero de veces en el intervalo.',
    (edo.VARIANTE_EDO, edo.CAUSA_DEMASIADOS_PASOS): 'Usá un h más grande o un intervalo más corto.',
}


def _nombre_de_campo(campo, variante=''):
    """El nombre con que se menciona un campo del formulario: el propio de
    la unidad (variante), si tiene, o el común; si no, el campo mismo."""
    propios = _NOMBRES_POR_VARIANTE.get(variante, {})
    if campo in propios:
        return propios[campo]
    return _NOMBRES_DE_CAMPOS.get(campo, campo)


def _fuera_de_rango_unidad(problema, separador):
    """'parámetro fuera de rango' de las unidades. Explica las
    causas comunes de motor/iterativo.py; una causa propia de una unidad sin
    texto acá se muestra con su nombre, sin el campo, que la página pone
    delante (así un motor nuevo nunca deja un error sin mensaje)."""
    d = problema.datos
    causa = d['causa']
    campo = d.get('campo', '')
    variante = problema.variante
    if causa == iterativo.CAUSA_EMA:
        explicacion = 'el EMA tiene que ser mayor que 0'
        sugerencia = 'Escribí un EMA positivo, por ejemplo 0,0001.' if separador == ',' else \
            'Escribí un EMA positivo, por ejemplo 0.0001.'
    elif causa == iterativo.CAUSA_MAXIMO:
        explicacion = ('el máximo de iteraciones tiene que ser un entero de 1 a ' + _entero(d['tope']))
        sugerencia = 'Por defecto es ' + _entero(iterativo.MAXIMO_POR_DEFECTO) + '.'
    elif causa == iterativo.CAUSA_INTERVALO:
        explicacion = (_nombre_de_campo(d['campo_otro'], variante) + ' tiene que ser menor que '
                       + _nombre_de_campo(campo, variante))
        sugerencia = 'Revisá los extremos del intervalo.'
    # Las tres causas de motor/datos.py que usa interpolación (con sus datos;
    # si faltan, va a la explicación común de abajo).
    elif causa == datos.CAUSA_ENTERO_ENTRE and 'minimo' in d and 'maximo' in d:
        nombre = _NOMBRES_DE_PARAMETROS.get(d.get('parametro', ''), _nombre_de_campo(campo, variante))
        explicacion = nombre + ' tiene que ser de ' + _entero(d['minimo']) + ' a ' + _entero(d['maximo'])
        if 'cantidad' in d:
            explicacion += ' y es ' + _entero(d['cantidad'])
        sugerencia = 'Revisá el dato marcado.'
    elif causa == datos.CAUSA_TOPE and 'cantidad' in d and 'tope' in d:
        explicacion = 'hay ' + _entero(d['cantidad']) + ' datos y el tope es ' + _entero(d['tope'])
        sugerencia = 'Usá menos datos.'
    elif causa == datos.CAUSA_NO_NEGATIVO and campo != '':
        explicacion = _nombre_de_campo(campo, variante) + ' tiene que ser mayor o igual que 0'
        sugerencia = 'Revisá el dato marcado.'
    else:
        # Una causa propia de la unidad ya es una frase. El campo no se
        # repite: la página pone su etiqueta delante del mensaje y lo marca
        # (js/unidad.js, con el dato 'campo' del problema).
        explicacion = causa
        sugerencia = _SUGERENCIAS_POR_CAUSA.get((variante, causa), 'Revisá el dato marcado.')
    return Mensaje(_frase(r.FUERA_DE_RANGO, explicacion), sugerencia, '')


def _sin_cambio_de_signo(problema, separador):
    """'sin cambio de signo en [a, b]' (bisección y regula falsi): f(a) y
    f(b) tienen el mismo signo. datos: a, b, fa, fb."""
    d = problema.datos
    explicacion = ('f(' + _valor(d['a'], separador) + ') = ' + _valor(d['fa'], separador) + ' y f('
                   + _valor(d['b'], separador) + ') = ' + _valor(d['fb'], separador)
                   + ' tienen el mismo signo, así que no se sabe si hay una raíz en el intervalo')
    return Mensaje(_frase(r.SIN_CAMBIO_DE_SIGNO, explicacion),
                   'Elegí un intervalo donde f cambie de signo (mirá el gráfico o tanteá algunos valores).', '')


def _cota_biseccion(problema, separador):
    """'cota de bisección mayor que el máximo de iteraciones'. datos:
    necesarias y maximo."""
    d = problema.datos
    explicacion = ('en aritmética exacta harían falta ' + _entero(d['necesarias'])
                   + ' iteraciones y el máximo es ' + _entero(d['maximo']))
    return Mensaje(_frase(r.COTA_BISECCION, explicacion),
                   'Subí el máximo de iteraciones o el EMA si querés que llegue a converger.', '')


def _dos_extremos_raiz(problema, separador):
    """'los dos extremos son raíz': se informa a y se avisa por b. datos: a, b."""
    d = problema.datos
    explicacion = ('f(' + _valor(d['a'], separador) + ') y f(' + _valor(d['b'], separador)
                   + ') valen 0; se informa ' + _valor(d['a'], separador))
    return Mensaje(_frase(r.DOS_EXTREMOS_RAIZ, explicacion), '', '')


def _desbordamiento_enl(problema, separador):
    """'desbordamiento o resultado no numérico' en un intermedio de ENL (por
    ejemplo, a + b en la bisección). datos: iteracion y, si están, a y b."""
    d = problema.datos
    explicacion = 'en la iteración ' + _entero(d['iteracion']) + ' un cálculo intermedio dio un valor no finito'
    if 'a' in d and 'b' in d:
        explicacion += (' (a + b con a = ' + _valor(d['a'], separador) + ' y b = '
                        + _valor(d['b'], separador) + ')')
    return Mensaje(_frase(r.DESBORDAMIENTO, explicacion), 'Probá con valores más chicos.', '')


def _desbordamiento_dif_int(problema, separador):
    """'desbordamiento o resultado no numérico' en un intermedio de una
    fórmula de derivación o integración (motor/dif_int.py: un divisor d·h,
    una suma o una cota que no es finita). datos: según la cuenta; fila, si
    la cuenta es de una fila de la tabla."""
    d = problema.datos
    explicacion = 'un cálculo intermedio de la fórmula dio un valor no finito'
    if 'fila' in d:
        explicacion += ' (fila ' + _entero(d['fila']) + ')'
    return Mensaje(_frase(r.DESBORDAMIENTO, explicacion), 'Probá con valores más chicos o con otro h.', '')


def _desbordamiento_edo(problema, separador):
    """'desbordamiento o resultado no numérico' en un intermedio de EDO
    (motor/edo.py). datos: paso (entero) y cuenta (texto, por ejemplo
    'y + f(t,y)·h')."""
    d = problema.datos
    explicacion = 'en el paso ' + _entero(d['paso']) + ' la cuenta ' + d['cuenta'] + ' dio un valor no finito'
    return Mensaje(_frase(r.DESBORDAMIENTO, explicacion),
                   'Probá con un paso h más chico o con valores más chicos.', '')


# Variantes de "parámetro fuera de rango" de las cinco unidades.
VARIANTES_DE_UNIDADES = ('ENL', 'SEL', 'interpolación y ajustes', 'derivación, integración y cotas', 'EDO')


# ---------------------------------------------------------------------------
# Registro: (lista, código, variante) → función que arma el texto
# ---------------------------------------------------------------------------

_FUNCIONES = {
    (r.MOTIVO_CORTE, r.ERROR_INTERNO, ''): _error_interno,
    (r.MOTIVO_CORTE, r.MEMORIA_INSUFICIENTE, ''): _memoria_insuficiente,
    (r.MOTIVO_CORTE, r.FUERA_DEL_DOMINIO, r.VARIANTE_INTERPRETE): _fuera_del_dominio_interprete,
    (r.MOTIVO_CORTE, r.DESBORDAMIENTO, r.VARIANTE_INTERPRETE): _desbordamiento_interprete,
    (r.ERROR_VALIDACION, r.NUMERO_NO_VALIDO, ''): _numero_no_valido,
    (r.ERROR_VALIDACION, r.EXPRESION_NO_VALIDA, ''): _expresion_no_valida,
    (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_LARGO): _fuera_de_rango_largo,
    (r.ADVERTENCIA, r.LEIDO_COMO_CERO, ''): _leido_como_cero,
    (r.ADVERTENCIA, r.LEIDO_COMO_SUBNORMAL, ''): _leido_como_subnormal,
    (r.ADVERTENCIA, r.BORDES_QUITADOS, ''): _bordes_quitados,
    (r.ADVERTENCIA, r.CERO_A_LA_CERO, ''): _cero_a_la_cero,
    # Carga de datos.
    (r.MOTIVO_CORTE, r.DESBORDAMIENTO, r.VARIANTE_SIMULADOR): _desbordamiento_simulador,
    (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_CARGA): _fuera_de_rango_carga,
    (r.ERROR_VALIDACION, r.CELDAS_VACIAS, ''): _celdas_vacias,
    (r.ADVERTENCIA, r.X_MUY_CERCANAS, ''): _x_muy_cercanas,
    (r.ADVERTENCIA, r.REINICIO_CONTADOR, ''): _reinicio_contador,
    (r.ERROR_VALIDACION, r.CSV_MAL_FORMADO, ''): _csv_mal_formado,
    (r.ADVERTENCIA, r.CSV_GUARDADO_DESDE_EXCEL, ''): _csv_guardado_desde_excel,
    (r.ADVERTENCIA, r.REDONDEADOS_PARA_EXCEL, ''): _redondeados_para_excel,
    (r.ADVERTENCIA, r.FUERA_DE_EXCEL, ''): _fuera_de_excel,
    (r.ERROR_VALIDACION, r.PROYECTO_MAL_FORMADO, ''): _proyecto_mal_formado,
    # Unidades: la bisección y lo común.
    (r.ERROR_VALIDACION, r.SIN_CAMBIO_DE_SIGNO, ''): _sin_cambio_de_signo,
    (r.ADVERTENCIA, r.COTA_BISECCION, ''): _cota_biseccion,
    (r.ADVERTENCIA, r.DOS_EXTREMOS_RAIZ, ''): _dos_extremos_raiz,
    (r.MOTIVO_CORTE, r.DESBORDAMIENTO, 'intermedios de ENL'): _desbordamiento_enl,
    # Los de derivación e integración y de EDO (sus conectores no los
    # registran; el de interpolación sí, en unidad_interpolacion.py).
    (r.MOTIVO_CORTE, r.DESBORDAMIENTO, 'intermedios de derivación e integración'): _desbordamiento_dif_int,
    (r.MOTIVO_CORTE, r.DESBORDAMIENTO, 'intermedios de EDO'): _desbordamiento_edo,
}
for _variante in VARIANTES_DE_UNIDADES:
    _FUNCIONES[(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, _variante)] = _fuera_de_rango_unidad


def registrar(funciones):
    """Suma al catálogo los textos de una unidad: funciones es un
    dict (lista, código, variante) → función (problema, separador) →
    Mensaje. Lo llama el conector de cada unidad (py/ui/unidad_*.py) al
    importarse, así cada unidad tiene sus mensajes en su propio archivo.
    Un ítem que ya tiene texto es un error de programación (ValueError)."""
    for clave, funcion in funciones.items():
        if clave in _FUNCIONES:
            raise ValueError('el ítem ya tiene texto en el catálogo')
        _FUNCIONES[clave] = funcion


def tiene_mensaje(clave):
    """True si el catálogo sabe explicar el ítem (lista, código, variante)."""
    return clave in _FUNCIONES


def claves_con_mensaje():
    """Ítems (lista, código, variante) que el catálogo sabe explicar (para
    la prueba)."""
    return list(_FUNCIONES.keys())


def mensaje(problema, separador):
    """Texto de un Problema con el separador decimal de la página (',' o
    '.'). Un ítem sin función es un error de programación (KeyError, que
    el despachador informa como error interno)."""
    if separador not in numeros.SEPARADORES:
        raise ValueError('separador decimal no válido')
    return _FUNCIONES[problema.clave()](problema, separador)


def a_datos(problema, separador):
    """El problema como dict de textos para la respuesta del contrato:
    lista, código, variante, mensaje, sugerencia y detalle."""
    texto = mensaje(problema, separador)
    return {'lista': problema.lista, 'codigo': problema.codigo, 'variante': problema.variante,
            'mensaje': texto.mensaje, 'sugerencia': texto.sugerencia, 'detalle': texto.detalle}
