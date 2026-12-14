# proyecto.py — El proyecto del sitio como .json.
#
# Qué hace:
#   - escribir: arma el objeto del proyecto con la tabla de la página. Tiene
#     solo textos, booleanos, listas y dicts (py/ui lo pasa a texto con
#     json.dumps), así que nunca pasa un float por json.dumps. Guarda el
#     texto de cada celda escrita o importada tal como está en la página, con
#     el separador decimal con el que se escribió; las celdas que no tienen
#     texto original (simuladas o estimadas) van con su texto de 17
#     cifras y punto decimal ("-0" para −0,0);
#   - leer: controla un objeto que ya leyó json.loads (py/ui marca los números
#     del archivo, que el formato no usa) y arma las columnas para
#     datos.leer_tabla con el separador de la página: un texto escrito con
#     el otro separador va con la coma y el punto intercambiados
#     (numeros.cambiar_separador), que se lee igual, y lo mismo un texto de
#     17 cifras (escrito con punto). Así cada celda se lee una sola vez, con
#     el lector de numeros.py, y da los mismos bits en cualquier entorno;
#   - valor_no_valido: después de leer la tabla, controla que cada celda sin
#     texto original haya sido un número;
#   - cota_del_largo: una cota inferior del largo del texto del proyecto,
#     sin armarlo, para saber si puede entrar en localStorage.
# El archivo (texto) lo leen y lo escriben py/ui/operaciones.py y la página.
#
# Formato 1:
#   {
#     "formato": "simulador de métodos numéricos: proyecto",
#     "version": "1",
#     "version_motor": "<sello>",
#     "descripcion": "qué es y de dónde sale ('' en un proyecto del usuario)",
#     "separador": ",",                      el decimal de los textos escritos
#     "tabla": {
#       "tipo": "serie temporal",            o "tabla x-y"
#       "columnas": [
#         {
#           "nombre": "t", "unidad": "min", "contador": false,
#           "celdas": ["0", "1,5", "", "abc"],   un texto por fila
#           "sin_texto_original": [["1", "1"]],  tramos (desde, hasta) de las
#                                                  celdas escritas con 17 cifras
#                                                  y punto (sin texto original)
#           "origenes": [["medido", "1", "4"]],  tramos (origen, desde, hasta)
#           "procedencias": {"medido": {...}}    origen → detalle (textos,
#                                                  booleanos, listas y dicts)
#         }
#       ]
#     }
#   }
# Los enteros van como texto. Todas las claves son
# obligatorias, y una clave de más es un error: así no se pierde nada en
# silencio.

from . import archivo_csv, datos, numeros
from . import resultado as r
from .problemas import Problema

# Marca y versión del formato.
MARCA = 'simulador de métodos numéricos: proyecto'
FORMATO = '1'
# Tope del archivo: el mismo del CSV (13.000.000 bytes).
MAX_CARACTERES_ARCHIVO = archivo_csv.MAX_CARACTERES_ARCHIVO
# Las claves de cada objeto del formato, en el orden en que se escriben.
CLAVES = ('formato', 'version', 'version_motor', 'descripcion', 'separador', 'tabla')
CLAVES_TABLA = ('tipo', 'columnas')
CLAVES_COLUMNA = ('nombre', 'unidad', 'contador', 'celdas', 'sin_texto_original', 'origenes', 'procedencias')
# Orígenes cuyos valores no tienen texto original.
ORIGENES_SIN_TEXTO = (datos.ORIGEN_SIMULADO, datos.ORIGEN_ESTIMADO)
# Largo máximo de la versión del formato que se repite en un mensaje.
MAX_VERSION = 20
# Largo máximo de una clave del archivo dentro de una ruta de un mensaje (una
# clave de más puede tener cientos de miles de caracteres).
MAX_CLAVE_EN_RUTA = 100
# Anidamiento máximo (listas y objetos abiertos a la vez) del texto de un
# proyecto antes de pasarlo a json.loads. El formato 1 llega a 14 niveles:
# el proyecto, la tabla, las columnas, una columna, las procedencias, un
# detalle y hasta 8 niveles de valores (archivo_csv.MAX_PROFUNDIDAD). Con
# un anidamiento enorme, el lector en C de json no lanza RecursionError en
# Pyodide: desborda la pila de WebAssembly y Pyodide se cae (medido con
# 50.000 listas, en Chromium y Firefox: "Pyodide has suffered a
# fatal error"). Por eso el texto se controla antes (demasiado_anidado).
MAX_ANIDAMIENTO = 32
# Los caracteres que pueden ir fuera de los textos de un JSON, salvo
# corchetes y llaves: separadores, espacios y los de números, true, false y
# null.
FUERA_DE_TEXTOS = ',: \t\n\r0123456789+-.eEtrufalsn'
# Cada cuántos valores de las procedencias se entrega un paso, para que el
# despachador pueda ceder: un archivo de 13.000.000 de caracteres puede
# tener cientos de miles de valores.
PASO_PROCEDENCIAS = 1000
# Lo más largo que entra en localStorage, en caracteres: medido en Chromium
# y Firefox, con una clave de 18 caracteres y el origen vacío, entre
# 5.241.856 y 5.242.880. Un proyecto más largo no se puede guardar en el
# navegador.
MAX_CARACTERES_NAVEGADOR = 5242880

# Causas de "proyecto mal formado" (van en los datos del Problema).
CAUSA_JSON = 'JSON no válido'                       # datos: linea y columna, si se saben
CAUSA_NO_ES_PROYECTO = 'no es un proyecto del sitio'
CAUSA_FORMATO = 'formato desconocido'               # datos: formato
CAUSA_CAMPO = 'campo no válido'                     # datos: ruta (y referencia, si dos campos no coinciden)
CAUSA_CLAVE_REPETIDA = 'clave repetida'             # datos: clave
CAUSA_VALOR = 'valor no válido'                     # datos: ruta (una celda de 17 cifras)


def mal_formado(causa, extra):
    """Problema "proyecto mal formado", con la causa
    (CAUSA_*) y sus datos (dict)."""
    contenido = {'causa': causa}
    for clave, valor in extra.items():
        contenido[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.PROYECTO_MAL_FORMADO, '', contenido)


# ---------------------------------------------------------------------------
# Procedencias: textos, booleanos, listas y dicts, sin recursión
# ---------------------------------------------------------------------------

def recortar_clave(clave):
    """Una clave del archivo para un mensaje (sola o en una ruta): si pasa
    de MAX_CLAVE_EN_RUTA caracteres, recortada y con "…"."""
    if len(clave) > MAX_CLAVE_EN_RUTA:
        return clave[:MAX_CLAVE_EN_RUTA] + '…'
    return clave


def _clave_valida(clave):
    """Una clave de un objeto de una procedencia: un texto no vacío y sin
    puntos (como en el CSV, archivo_csv._ruta_de_clave)."""
    return isinstance(clave, str) and clave != '' and clave.find('.') < 0


def _revisar_procedencias(procedencias):
    """Controla las procedencias de una columna con las mismas reglas que
    el CSV del sitio (archivo_csv._aplanar y _leer_valor), así una tabla que
    se guarda en un formato se puede guardar en el otro: un dict origen →
    detalle, con el origen de datos.ORIGENES y el detalle un dict de claves
    válidas (_clave_valida) cuyos valores son textos, booleanos, listas y
    dicts. Los valores del detalle tienen profundidad 1, y ninguno pasa de
    archivo_csv.MAX_PROFUNDIDAD.

    Es un generador: entrega (0, 1) cada PASO_PROCEDENCIAS pasos (valores
    revisados o apilados), para que
    el despachador pueda ceder, y devuelve la ruta del primer valor que no
    cumple ('' si el problema es el dict de las procedencias) o None. Recorre
    con una pila explícita."""
    if not isinstance(procedencias, dict):
        return ''
    pila = []
    for origen, detalle in procedencias.items():
        if origen not in datos.ORIGENES:
            return recortar_clave(origen)
        if not isinstance(detalle, dict):
            return origen
        for clave, valor in detalle.items():
            if not _clave_valida(clave):
                return origen
            pila.append((valor, origen + '.' + recortar_clave(clave), 1))
    # Pasos dados (cada valor sacado de la pila y cada hijo apilado): una
    # sola lista puede tener cientos de miles de hijos.
    pasos = 0
    while len(pila) > 0:
        valor, ruta, profundidad = pila.pop()
        pasos += 1
        if pasos % PASO_PROCEDENCIAS == 0:
            yield 0, 1
        if profundidad > archivo_csv.MAX_PROFUNDIDAD:
            return ruta
        if isinstance(valor, bool) or isinstance(valor, str):
            continue
        if isinstance(valor, list):
            for k in range(len(valor)):
                pila.append((valor[k], ruta + '.' + numeros.entero_a_texto(k + 1), profundidad + 1))
                pasos += 1
                if pasos % PASO_PROCEDENCIAS == 0:
                    yield 0, 1
        elif isinstance(valor, dict):
            for clave, hijo in valor.items():
                if not _clave_valida(clave):
                    return ruta
                pila.append((hijo, ruta + '.' + recortar_clave(clave), profundidad + 1))
                pasos += 1
                if pasos % PASO_PROCEDENCIAS == 0:
                    yield 0, 1
        else:
            # Un número, null o cualquier otra cosa.
            return ruta
    return None


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

def cota_del_largo(columnas, filas, hasta):
    """Cota inferior del largo del texto del proyecto de estas columnas, sin
    armarlo. Es un generador: entrega (filas contadas,
    total) por fila y devuelve la cota.

    columnas: las de la página, ya leídas sin topes por datos.leer_tabla;
    filas: las de la Tabla que leyó (como en escribir);
    hasta: deja de contar apenas la cota pasa este largo, así una tabla que
      no entra no se recorre entera.
    Cuenta solo las celdas. En el texto, cada una ocupa al menos su texto,
    sus dos comillas y una coma (la última de cada lista lleva un corchete
    en lugar de la coma), y json.dumps solo la alarga al escaparla. Las de
    un origen sin texto original pueden ir con el texto de 17 cifras que
    escribir arma de su valor, que puede tener una sola cifra ('%.17g'): de
    esas cuenta solo las comillas y la coma. El nombre, la unidad, los
    orígenes y lo demás del proyecto solo suman, así que el texto nunca es
    más corto que la cota. La cota cuenta caracteres de Python; localStorage
    cuenta unidades de UTF-16, que son las mismas o más."""
    largo = 0
    for i in range(filas):
        for columna in columnas:
            # Las comillas y la coma (o el corchete).
            largo += 3
            if columna['origenes'][i] not in ORIGENES_SIN_TEXTO:
                # Escrita o importada: el texto tal como está en la página.
                largo += len(columna['celdas'][i])
        if largo > hasta:
            return largo
        yield i + 1, filas
    return largo


def escribir(columnas, tabla, separador, version, descripcion):
    """Arma el objeto del proyecto (formato 1). Es un generador: entrega
    (filas escritas, total) por fila y devuelve el objeto.

    columnas: las de la página, como las recibe datos.leer_tabla, con
      'procedencias' (dict origen → detalle);
    tabla: la Tabla que leyó datos.leer_tabla de esas columnas (sus valores);
    separador: el separador decimal de la página, con el que se escribieron
      los textos;
    version: el sello del motor; descripcion: un texto ('' si no hay).
    Una procedencia que no cumple el formato, o una descripción de más de
    numeros.MAX_CARACTERES caracteres, son errores de la página
    (ValueError: "error interno"): el lector no las volvería a leer."""
    if not isinstance(descripcion, str) or len(descripcion) > numeros.MAX_CARACTERES:
        raise ValueError('descripción no válida')
    filas = tabla.cantidad_filas()
    salida = []
    for j in range(len(columnas)):
        procedencias = columnas[j].get('procedencias', {})
        invalida = yield from _revisar_procedencias(procedencias)
        if invalida is not None:
            raise ValueError('procedencia no válida')
        salida.append({'nombre': columnas[j]['nombre'], 'unidad': columnas[j]['unidad'],
                       'contador': columnas[j]['contador'], 'celdas': [], 'sin_texto_original': [],
                       'origenes': [[o, numeros.entero_a_texto(d), numeros.entero_a_texto(h)]
                                    for o, d, h in archivo_csv.tramos(columnas[j]['origenes'])],
                       'procedencias': procedencias})
    # Para cada columna, las celdas sin texto original, como (desde, hasta).
    sin_texto = [[] for _ in range(len(columnas))]
    for i in range(filas):
        for j in range(len(columnas)):
            origen = columnas[j]['origenes'][i]
            valor = tabla.columnas[j].valores[i]
            if origen in ORIGENES_SIN_TEXTO and valor is not None:
                # Sin texto original: 17 cifras y punto (vuelve al mismo double).
                salida[j]['celdas'].append(numeros.texto_17(valor))
                tramos = sin_texto[j]
                if len(tramos) > 0 and tramos[len(tramos) - 1][1] == i:
                    tramos[len(tramos) - 1][1] = i + 1
                else:
                    tramos.append([i + 1, i + 1])
            else:
                # Escrita o importada (o una simulada que no es un número):
                # el texto tal como está en la página.
                salida[j]['celdas'].append(columnas[j]['celdas'][i])
        yield i + 1, filas
    for j in range(len(columnas)):
        salida[j]['sin_texto_original'] = [[numeros.entero_a_texto(d), numeros.entero_a_texto(h)]
                                           for d, h in sin_texto[j]]
    return {'formato': MARCA, 'version': FORMATO, 'version_motor': version, 'descripcion': descripcion,
            'separador': separador, 'tabla': {'tipo': tabla.tipo, 'columnas': salida}}


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def demasiado_anidado(texto):
    """¿json.loads tendría que abrir más de MAX_ANIDAMIENTO listas u objetos
    a la vez para leer el texto? Se controla antes de llamarlo (ver
    MAX_ANIDAMIENTO). Es un generador: entrega (0, 1) en cada pasada y
    devuelve True o False.

    Solo usa métodos de cadena (corren en C): no recorre el texto carácter
    por carácter en Python, que en 13.000.000 de caracteres tardaría.
    1. Quita los escapes "\\\\" y "\\\"" de los textos, así cada comilla que
       queda abre o cierra un texto, y se queda con lo que está fuera de
       los textos.
    2. Quita los caracteres que pueden ir ahí (FUERA_DE_TEXTOS). Si queda
       otro carácter, el JSON no es válido y json.loads se detiene en el
       primero: se corta ahí. Las llaves pasan a ser corchetes.
    3. Borra los pares "[]" de a una pasada: cada pasada baja un nivel de
       lo que se cierra. Al final quedan los que no se cierran ("]]][[").
       El anidamiento es a lo sumo las pasadas más los "[" que quedan
       abiertos (dentro de lo que no se cierra, cada tramo que sí se
       cierra suma a lo sumo las pasadas), y es demasiado si eso pasa de
       MAX_ANIDAMIENTO.
    Con un JSON válido no queda nada abierto y la cuenta es exacta. Con uno
    que no es válido puede dar más de lo que json.loads llega a abrir
    (antes del primer error), nunca menos (tests/test_proyecto.py)."""
    sin_escapes = texto.replace('\\\\', '').replace('\\"', '')
    partes = sin_escapes.split('"')
    # Las partes pares están fuera de los textos.
    afuera = ''.join([partes[k] for k in range(0, len(partes), 2)])
    partes = None
    for caracter in FUERA_DE_TEXTOS:
        afuera = afuera.replace(caracter, '')
    otros = afuera.replace('[', '').replace(']', '').replace('{', '').replace('}', '')
    if otros != '':
        # Antes del primer carácter que no va, solo hay corchetes y llaves.
        afuera = afuera[:afuera.find(otros[0])]
    corchetes = afuera.replace('{', '[').replace('}', ']')
    pasadas = 0
    while corchetes.find('[]') >= 0:
        if pasadas == MAX_ANIDAMIENTO:
            return True
        corchetes = corchetes.replace('[]', '')
        pasadas += 1
        yield 0, 1
    return pasadas + corchetes.count('[') > MAX_ANIDAMIENTO


class AperturaProyecto:
    """Lo que devuelve leer.

    problema: un Problema ("proyecto mal formado" o un tope) o None;
    version: el sello del motor que escribió el archivo; descripcion; tipo;
    columnas: una por columna, un dict con 'nombre', 'unidad', 'contador',
      'celdas' (el texto de cada celda con el separador de la página, para
      datos.leer_tabla), 'sin_texto' (True en las celdas sin texto original),
      'origenes' y 'procedencias'."""

    def __init__(self, problema, version, descripcion, tipo, columnas):
        self.problema = problema
        self.version = version
        self.descripcion = descripcion
        self.tipo = tipo
        self.columnas = columnas


def _fallo(problema):
    """Una apertura fallida: el problema, con la versión, la descripción, el
    tipo y las columnas vacíos."""
    return AperturaProyecto(problema, '', '', '', [])


def _campo(ruta):
    """Una apertura fallida por un campo no válido del archivo: "proyecto
    mal formado", con la ruta del campo (por ejemplo, 'tabla.tipo')."""
    return _fallo(mal_formado(CAUSA_CAMPO, {'ruta': ruta}))


def _claves_distintas(objeto, claves, ruta):
    """La ruta de la primera clave que falta o sobra en el objeto, o None."""
    for clave in claves:
        if clave not in objeto:
            return ruta + clave
    for clave in sorted(objeto.keys()):
        if clave not in claves:
            return ruta + recortar_clave(clave)
    return None


def _es_texto(valor, tope):
    """True si valor es un texto de a lo sumo 'tope' caracteres."""
    return isinstance(valor, str) and len(valor) <= tope


def _tramos_de(lista, campos, filas):
    """Los tramos de 'lista' como tuplas: cada uno es una lista de 'campos'
    textos, y los dos últimos son enteros desde y hasta, con
    1 ≤ desde ≤ hasta ≤ filas. Devuelve la lista de tuplas (con los enteros)
    o None si alguno no tiene esa forma."""
    # Cada tramo tiene al menos una fila: más tramos que filas no puede ser
    # (y así no se recorre una lista enorme).
    if not isinstance(lista, list) or len(lista) > filas:
        return None
    leidos = []
    for tramo in lista:
        if not isinstance(tramo, list) or len(tramo) != campos:
            return None
        for parte in tramo:
            if not isinstance(parte, str):
                return None
        desde = archivo_csv.entero_exacto(tramo[campos - 2], 1, filas)
        hasta = archivo_csv.entero_exacto(tramo[campos - 1], 1, filas)
        if desde is None or hasta is None or desde > hasta:
            return None
        leidos.append(tuple(tramo[:campos - 2]) + (desde, hasta))
    return leidos


def _origenes(lista, filas):
    """Los orígenes por celda de los tramos (origen, desde, hasta), que
    tienen que cubrir las filas en orden, sin huecos ni repeticiones, y con
    dos tramos seguidos siempre de orígenes distintos, como los escribe el
    sitio (archivo_csv.tramos); o None."""
    tramos = _tramos_de(lista, 3, filas)
    if tramos is None:
        return None
    origenes = []
    for origen, desde, hasta in tramos:
        if origen not in datos.ORIGENES or desde != len(origenes) + 1:
            return None
        if len(origenes) > 0 and origenes[len(origenes) - 1] == origen:
            return None
        origenes.extend([origen] * (hasta - desde + 1))
    if len(origenes) != filas:
        return None
    return origenes


def _sin_texto(lista, filas):
    """Las filas (desde 1) de los tramos (desde, hasta) de celdas sin texto
    original, en orden, sin superponerse y separados por al menos una fila,
    como los escribe el sitio (dos tramos que se tocan serían uno); o None."""
    tramos = _tramos_de(lista, 2, filas)
    if tramos is None:
        return None
    marcadas = [False] * (filas + 1)
    anterior = 0
    for desde, hasta in tramos:
        if desde <= anterior or (anterior > 0 and desde == anterior + 1):
            return None
        for i in range(desde, hasta + 1):
            marcadas[i] = True
        anterior = hasta
    return marcadas


def leer(objeto, separador):
    """Controla el objeto de un proyecto (formato 1) y lo convierte en las
    celdas de la página. Es un generador: entrega (filas leídas, total) por
    fila y devuelve una AperturaProyecto.

    objeto: lo que dio json.loads (py/ui cambia cada número del archivo por
      un objeto que no es texto, así que acá es un campo no válido);
    separador: el separador decimal de la página.
    Los topes (50 columnas y 10.000 filas) se controlan antes de
    convertir las celdas, como en datos.leer_tabla."""
    if separador not in numeros.SEPARADORES:
        raise ValueError('separador decimal no válido')
    # Primero, que sea un proyecto del sitio y de este formato: un archivo de
    # otra versión del formato dice eso, no qué campo no entiende.
    if not isinstance(objeto, dict) or objeto.get('formato') != MARCA:
        return _fallo(mal_formado(CAUSA_NO_ES_PROYECTO, {}))
    version = objeto.get('version')
    if not _es_texto(version, MAX_VERSION):
        return _campo('version')
    if version != FORMATO:
        return _fallo(mal_formado(CAUSA_FORMATO, {'formato': version}))
    ruta = _claves_distintas(objeto, CLAVES, '')
    if ruta is not None:
        return _campo(ruta)
    for clave in ('version_motor', 'descripcion'):
        if not _es_texto(objeto[clave], numeros.MAX_CARACTERES):
            return _campo(clave)
    separador_archivo = objeto['separador']
    if separador_archivo not in numeros.SEPARADORES:
        return _campo('separador')
    tabla = objeto['tabla']
    if not isinstance(tabla, dict):
        return _campo('tabla')
    ruta = _claves_distintas(tabla, CLAVES_TABLA, 'tabla.')
    if ruta is not None:
        return _campo(ruta)
    if tabla['tipo'] not in datos.TIPOS_DE_TABLA:
        return _campo('tabla.tipo')
    columnas = tabla['columnas']
    if not isinstance(columnas, list) or len(columnas) < 2:
        return _campo('tabla.columnas')
    # Tope de columnas, antes de mirar cada una.
    if len(columnas) > datos.MAX_COLUMNAS:
        return _fallo(datos.fuera_de_rango(datos.PARAM_COLUMNAS, datos.CAUSA_TOPE,
                                           {'cantidad': len(columnas), 'tope': datos.MAX_COLUMNAS}))
    # La forma de cada columna; todas con la misma cantidad de celdas.
    filas = None
    for j in range(len(columnas)):
        columna = columnas[j]
        prefijo = 'tabla.columnas.' + numeros.entero_a_texto(j + 1) + '.'
        if not isinstance(columna, dict):
            return _campo(prefijo[:len(prefijo) - 1])
        ruta = _claves_distintas(columna, CLAVES_COLUMNA, prefijo)
        if ruta is not None:
            return _campo(ruta)
        for clave in ('nombre', 'unidad'):
            if not isinstance(columna[clave], str):
                return _campo(prefijo + clave)
        if not isinstance(columna['contador'], bool):
            return _campo(prefijo + 'contador')
        celdas = columna['celdas']
        if not isinstance(celdas, list):
            return _campo(prefijo + 'celdas')
        if filas is None:
            filas = len(celdas)
        elif len(celdas) != filas:
            # No se sabe cuál de las dos está mal: se nombran las dos.
            return _fallo(mal_formado(CAUSA_CAMPO, {'ruta': prefijo + 'celdas',
                                                    'referencia': 'tabla.columnas.1.celdas'}))
    # Tope de filas.
    if filas > datos.MAX_FILAS:
        return _fallo(datos.fuera_de_rango(datos.PARAM_FILAS, datos.CAUSA_TOPE,
                                           {'cantidad': filas, 'tope': datos.MAX_FILAS}))
    # Orígenes, celdas sin texto original y procedencias de cada columna.
    leidas = []
    marcas = []
    for j in range(len(columnas)):
        columna = columnas[j]
        prefijo = 'tabla.columnas.' + numeros.entero_a_texto(j + 1) + '.'
        origenes = _origenes(columna['origenes'], filas)
        if origenes is None:
            return _campo(prefijo + 'origenes')
        marcadas = _sin_texto(columna['sin_texto_original'], filas)
        if marcadas is None:
            return _campo(prefijo + 'sin_texto_original')
        invalida = yield from _revisar_procedencias(columna['procedencias'])
        if invalida is not None:
            return _campo(prefijo + 'procedencias' + ('' if invalida == '' else '.' + invalida))
        # Un paso por columna: los tramos de 50 columnas son hasta 500.000.
        yield 0, 1
        leidas.append({'nombre': columna['nombre'], 'unidad': columna['unidad'], 'contador': columna['contador'],
                       'celdas': [], 'sin_texto': marcadas[1:], 'origenes': origenes,
                       'procedencias': columna['procedencias']})
        marcas.append(marcadas)
    # Las celdas, fila por fila: cada una tiene que ser un texto. Como
    # escribe escribir(): una celda sin texto original es simulada o
    # estimada, y una simulada o estimada que es un número va siempre sin
    # texto original (así, volver a guardar lo que se abrió da el mismo
    # archivo). Que las sin texto original sean números lo controla
    # valor_no_valido, con la lectura de la tabla.
    for i in range(filas):
        for j in range(len(columnas)):
            texto = columnas[j]['celdas'][i]
            ruta_celda = ('tabla.columnas.' + numeros.entero_a_texto(j + 1) + '.celdas.'
                          + numeros.entero_a_texto(i + 1))
            if not isinstance(texto, str):
                return _campo(ruta_celda)
            sin_texto_original = leidas[j]['origenes'][i] in ORIGENES_SIN_TEXTO
            if marcas[j][i + 1]:
                if not sin_texto_original:
                    return _campo('tabla.columnas.' + numeros.entero_a_texto(j + 1) + '.sin_texto_original')
                # 17 cifras escritas con punto.
                escrito_con = '.'
            else:
                if sin_texto_original and numeros.leer_numero(texto, separador_archivo).problema is None:
                    return _campo('tabla.columnas.' + numeros.entero_a_texto(j + 1) + '.sin_texto_original')
                escrito_con = separador_archivo
            # Un texto escrito con el otro separador va con la coma y el punto
            # intercambiados: se lee igual (numeros.cambiar_separador).
            if escrito_con != separador:
                texto = numeros.cambiar_separador(texto)
            leidas[j]['celdas'].append(texto)
        yield i + 1, filas
    return AperturaProyecto(None, objeto['version_motor'], objeto['descripcion'], tabla['tipo'], leidas)


def valor_no_valido(apertura, tabla):
    """Después de leer las columnas de la apertura con datos.leer_tabla
    (tabla: la Tabla leída), el problema "proyecto mal formado" de la
    primera celda sin texto original que no es un número (fila por fila), o
    None. Una celda sin texto original es un valor que escribió el sitio: si
    no es un número, el archivo se cambió."""
    for i in range(tabla.cantidad_filas()):
        for j in range(len(apertura.columnas)):
            if apertura.columnas[j]['sin_texto'][i] and tabla.columnas[j].valores[i] is None:
                return mal_formado(CAUSA_VALOR, {'ruta': 'tabla.columnas.' + numeros.entero_a_texto(j + 1)
                                                 + '.celdas.' + numeros.entero_a_texto(i + 1)})
    return None
