# contrato.py — Contrato versionado entre la página y el worker.
#
# Qué hace: lee y valida los pedidos que manda la página y arma las
# respuestas del worker, las dos como texto JSON. js/contrato.js tiene la
# mitad de la página, y tests/test_contrato.py controla que las dos digan lo
# mismo.
#
# Reglas del contrato:
#   - cada mensaje lleva la versión del contrato ("contrato") y el sello del
#     motor ("sello"): si la página y el worker no coinciden (por ejemplo, el
#     navegador guardó la página vieja después de una actualización), se
#     detecta y se avisa en vez de interpretar mal los datos;
#   - los pedidos llevan "id", "tipo" y los textos del usuario en "datos":
#     ningún número de JSON, porque los números se leen solo con la
#     gramática de numeros.py, nunca con lo que convierta JavaScript;
#   - las respuestas son de avance, resultado o error (más "listo" al
#     arrancar, "latido" mientras calcula y "cancelado"): todo número va como
#     texto armado por numeros.py, y los floats viajan solo dentro de
#     datos.geometria, normalizados a [0, 1], para dibujar;
#   - la página es la fuente de verdad: el worker se puede descartar en
#     cualquier momento sin perder datos.
# El recorrido de los datos es iterativo, con una pila explícita (sin
# recursión, como el resto del motor).

import json

from motor import racionales

# Versión del contrato. Va como texto (los pedidos no llevan números). Se
# sube cuando cambia la forma de los mensajes, y js/contrato.js tiene que
# decir lo mismo (lo controla tests/test_contrato.py).
CONTRATO = '1'

# Tipo de pedido que no es una operación: pide cancelar el pedido en curso.
CANCELAR = 'cancelar'

# Tipos de respuesta. "listo" va una sola vez, al terminar de arrancar;
# "latido" y "avance" mientras dura un pedido; los tres últimos lo cierran.
LISTO = 'listo'
LATIDO = 'latido'
AVANCE = 'avance'
RESULTADO = 'resultado'
ERROR = 'error'
CANCELADO = 'cancelado'
TIPOS_RESPUESTA = (LISTO, LATIDO, AVANCE, RESULTADO, ERROR, CANCELADO)
FINALES = (RESULTADO, ERROR, CANCELADO)

# Claves de todo mensaje, en los dos sentidos.
CLAVES = ('contrato', 'sello', 'id', 'tipo', 'datos')

# Única sección de una respuesta donde puede haber números (floats en [0, 1]).
GEOMETRIA = 'geometria'

# Largo máximo del id y del tipo de un pedido (los arma la página: un uuid
# tiene 36 caracteres y los tipos son nombres cortos).
MAX_ID = 64

# Causas de un mensaje mal formado (variante "contrato" de "error interno";
# el catálogo, py/ui/catalogo.py, las explica).
CAUSA_JSON = 'no es JSON'
CAUSA_FORMA = 'no tiene la forma del contrato'
CAUSA_VERSION = 'versión del contrato distinta'
CAUSA_NUMERO = 'número fuera de la geometría'
CAUSA_GEOMETRIA = 'valor de geometría fuera de [0, 1]'


def _es_texto(valor):
    """True si el valor es un texto de Python."""
    return isinstance(valor, str)


def revisar_valores(raiz, con_geometria):
    """Recorre un valor de JSON ya leído (dict, list, str, bool o None, y
    números donde se permiten) y devuelve None si cumple el contrato o la
    causa del problema.

    con_geometria: False en los pedidos (ningún número); True en las
    respuestas, donde los números se admiten solo dentro de la clave
    'geometria' del primer nivel de datos, como floats finitos en [0, 1].
    Las claves de los objetos tienen que ser texto. Iterativo: una pila de
    pares (valor, dentro_de_geometria)."""
    if con_geometria and isinstance(raiz, dict):
        # Primer nivel de datos: lo que cuelga de 'geometria' admite números;
        # el resto, no. Las claves del primer nivel se controlan acá.
        pila = []
        for clave, elemento in raiz.items():
            if not _es_texto(clave):
                return CAUSA_FORMA
            pila.append((elemento, clave == GEOMETRIA))
    else:
        pila = [(raiz, False)]
    while len(pila) > 0:
        valor, en_geometria = pila.pop()
        # bool va antes que los números: en Python, True es también un int.
        if valor is None or isinstance(valor, bool) or _es_texto(valor):
            continue
        if isinstance(valor, float) or isinstance(valor, int):
            if not (con_geometria and en_geometria):
                return CAUSA_NUMERO
            # Solo floats finitos en [0, 1]: un int (0 o 1 escrito sin
            # punto) también se rechaza, para que la forma sea una sola.
            if not isinstance(valor, float) or not (0.0 <= valor <= 1.0):
                return CAUSA_GEOMETRIA
            continue
        if isinstance(valor, list):
            for elemento in valor:
                pila.append((elemento, en_geometria))
            continue
        if isinstance(valor, dict):
            for clave, elemento in valor.items():
                if not _es_texto(clave):
                    return CAUSA_FORMA
                pila.append((elemento, en_geometria))
            continue
        # Cualquier otro tipo no es JSON.
        return CAUSA_FORMA
    return None


def _forma_valida(mensaje):
    """True si el mensaje es un objeto con exactamente las claves del
    contrato, contrato/sello/id/tipo de texto y datos como objeto."""
    if not isinstance(mensaje, dict) or len(mensaje) != len(CLAVES):
        return False
    for clave in CLAVES:
        if clave not in mensaje:
            return False
    for clave in ('contrato', 'sello', 'id', 'tipo'):
        if not _es_texto(mensaje[clave]) or len(mensaje[clave]) > MAX_ID:
            return False
    return isinstance(mensaje['datos'], dict)


def leer_pedido(texto):
    """Lee el texto JSON de un pedido de la página.

    Devuelve (pedido, None) si cumple el contrato, con pedido el dict leído
    (claves contrato, sello, id, tipo y datos), o (id, causa) si no: id es
    el del pedido si se pudo leer ('' si no), y causa, una de las CAUSA_*.
    No controla que el tipo sea una operación conocida (lo hace el
    despachador) ni el sello (el worker responde con el suyo y la página
    compara)."""
    if not _es_texto(texto):
        return None, ('', CAUSA_FORMA)
    try:
        mensaje = json.loads(texto)
    except (ValueError, RuntimeError):
        # json.loads da ValueError (JSONDecodeError) con un texto que no es
        # JSON, y RecursionError (un RuntimeError) con un anidamiento enorme.
        return None, ('', CAUSA_JSON)
    if not _forma_valida(mensaje):
        return None, ('', CAUSA_FORMA)
    identificador = mensaje['id']
    if mensaje['contrato'] != CONTRATO:
        return None, (identificador, CAUSA_VERSION)
    causa = revisar_valores(mensaje['datos'], False)
    if causa is not None:
        return None, (identificador, causa)
    return mensaje, None


def armar(sello, identificador, tipo, datos):
    """Arma el texto JSON de una respuesta del worker.

    sello: el sello del motor (ui/sello.py); identificador: el id del pedido
    ('' en "listo"); tipo: uno de TIPOS_RESPUESTA; datos: dict con textos,
    y números solo en datos['geometria'].
    Controla el contrato antes de mandar: una respuesta mal armada es un
    error de programación del sitio y sube como ValueError (el despachador la
    informa como "error interno"). json.dumps va con allow_nan=False (NaN e
    infinito no son JSON) y ensure_ascii=False."""
    if tipo not in TIPOS_RESPUESTA:
        raise ValueError('tipo de respuesta desconocido')
    if not isinstance(datos, dict):
        raise ValueError('respuesta fuera del contrato: ' + CAUSA_FORMA)
    causa = revisar_valores(datos, True)
    if causa is not None:
        raise ValueError('respuesta fuera del contrato: ' + causa)
    mensaje = {'contrato': CONTRATO, 'sello': sello, 'id': identificador, 'tipo': tipo, 'datos': datos}
    return json.dumps(mensaje, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def fraccion_geometrica(hechos, total):
    """hechos/total como float en [0, 1], para la barra de avance (geometría,
    no un número que se lee). Con enteros y racionales.a_double, sin dividir
    con / dos enteros. total <= 0 da 0.0."""
    if total <= 0:
        return 0.0
    if hechos <= 0:
        return 0.0
    if hechos >= total:
        return 1.0
    return racionales.a_double((hechos, total))
