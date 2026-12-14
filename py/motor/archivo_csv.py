# archivo_csv.py — Lector y escritor de CSV.
#
# Qué hace:
#   - partir: corta el texto de un CSV en registros y campos con las comillas
#     de RFC 4180 (un campo entre comillas puede tener el delimitador,
#     comillas duplicadas y saltos de línea). Es un lector propio: el
#     resultado no depende del módulo csv de cada entorno;
#   - analizar: sugiere el separador de campos, el decimal y si la primera
#     fila es de nombres, sin asumir nada (los confirma el usuario), y
#     reconoce la exportación del propio sitio;
#   - leer_csv: lee el CSV con los separadores confirmados como una Tabla de
#     datos.py, con los controles de datos.leer_tabla. Si es una
#     exportación del sitio, recupera el tipo de tabla, el origen de cada
#     valor y su procedencia del bloque de metadatos;
#   - escribir_csv: la exportación común (17 cifras, ";" y punto decimal,
#     del sitio al sitio) y la de "exportar para Excel" (15 cifras, los
#     separadores de la PC donde se abre y los textos como ="…").
# La página lee el archivo y lo decodifica (UTF-8 y, si falla,
# Windows-1252); a este módulo llega el texto.
#
# Formato de la exportación del sitio (formato 1). El bloque de
# metadatos va primero, para que el lector sepa qué archivo es antes de leer
# los datos; un registro vacío lo separa de la tabla:
#
#   simulador de métodos numéricos;1        la marca y la versión del formato
#   versión del motor;<sello>
#   exportación;común                       o "para Excel"
#   separador de campos;";"
#   separador decimal;.
#   tipo;serie temporal
#   filas;3
#   columnas;2
#   contador;2                              una columna marcada como contador
#   origen;1;simulado;1;3                   columna, origen, desde y hasta
#   procedencia;1;simulado;puntos;texto;3   columna, origen, ruta, tipo y valor
#   misma procedencia;2;simulado;1          la de otra columna anterior
#   (registro vacío)
#   t;valor                                 nombres
#   min;MB/s                                unidades
#   0;10                                    los datos

from . import datos, numeros
from . import resultado as r
from .ieee754 import ErrorDeUso
from .problemas import Problema

# Separadores de campos admitidos.
DELIMITADORES = (';', ',')
# Tope del archivo: 13.000.000 bytes. La página controla los bytes
# antes de leerlo; acá se controlan los caracteres, que en UTF-8 y en
# Windows-1252 nunca son más que los bytes.
MAX_CARACTERES_ARCHIVO = 13000000
# Marca de la exportación del sitio y versión del formato.
MARCA = 'simulador de métodos numéricos'
FORMATO = '1'
# Las dos exportaciones.
EXPORTACION_COMUN = 'común'
EXPORTACION_EXCEL = 'para Excel'
EXPORTACIONES = (EXPORTACION_COMUN, EXPORTACION_EXCEL)
# Codificaciones con las que la página pudo decodificar el archivo.
CODIFICACIONES = ('UTF-8', 'Windows-1252')
# La marca de orden de bytes: "exportar para Excel" la escribe (sin ella,
# Excel abre el archivo como Windows-1252).
BOM = '﻿'
# Fin de registro que se escribe (el de RFC 4180 y de Excel en Windows).
FIN_DE_LINEA = '\r\n'
# Excel acepta a lo sumo 255 unidades UTF-16 en un texto dentro de una
# fórmula: los textos más largos se parten en trozos unidos con &.
MAX_UNIDADES_EXCEL = 255
# Profundidad máxima de una procedencia (la del simulador es 3: picos.1.inicio).
MAX_PROFUNDIDAD = 8
# Registros que mira analizar (sugerencias, no una lectura completa).
REGISTROS_PARA_SUGERIR = 100
# Campos de muestra que devuelve analizar.
MAX_MUESTRAS = 5

# Claves del bloque de metadatos.
CLAVE_VERSION = 'versión del motor'
CLAVE_EXPORTACION = 'exportación'
CLAVE_DELIMITADOR = 'separador de campos'
CLAVE_SEPARADOR = 'separador decimal'
CLAVE_TIPO = 'tipo'
CLAVE_FILAS = 'filas'
CLAVE_COLUMNAS = 'columnas'
CLAVE_CONTADOR = 'contador'
CLAVE_ORIGEN = 'origen'
CLAVE_PROCEDENCIA = 'procedencia'
CLAVE_MISMA = 'misma procedencia'
# Cantidad de campos de cada registro del bloque (los de más tienen que
# estar vacíos: Excel completa cada fila hasta la columna más ancha).
_CAMPOS_DE_CLAVE = {
    CLAVE_VERSION: 2, CLAVE_EXPORTACION: 2, CLAVE_DELIMITADOR: 2, CLAVE_SEPARADOR: 2,
    CLAVE_TIPO: 2, CLAVE_FILAS: 2, CLAVE_COLUMNAS: 2, CLAVE_CONTADOR: 2, CLAVE_ORIGEN: 5,
    CLAVE_PROCEDENCIA: 6, CLAVE_MISMA: 4,
}
# Claves que tienen que estar una vez.
_CLAVES_UNICAS = (CLAVE_VERSION, CLAVE_EXPORTACION, CLAVE_DELIMITADOR, CLAVE_SEPARADOR, CLAVE_TIPO,
                  CLAVE_FILAS, CLAVE_COLUMNAS)

# Tipos de valor de una procedencia (textos, booleanos, listas y objetos:
# lo que admite el contrato).
VALOR_TEXTO = 'texto'
VALOR_BOOLEANO = 'booleano'
VALOR_LISTA = 'lista'
VALOR_OBJETO = 'objeto'
SI = 'sí'
NO = 'no'

# Causas de "CSV mal formado" (van en los datos del Problema).
CAUSA_COMILLAS_SIN_CERRAR = 'comillas sin cerrar'               # datos: fila y campo
CAUSA_TEXTO_TRAS_COMILLAS = 'texto después de las comillas'     # datos: fila y campo
CAUSA_CAMPOS_DISTINTOS = 'cantidad de campos distinta'          # datos: fila, cantidad y esperada
CAUSA_SEPARADORES = 'separadores incompatibles'                 # coma entre campos y coma decimal
CAUSA_POCAS_COLUMNAS = 'menos de dos columnas'                  # datos: cantidad
CAUSA_SIN_DATOS = 'sin filas de datos'
CAUSA_FORMATO = 'formato desconocido'                           # datos: formato
CAUSA_METADATO = 'metadato no válido'                           # datos: fila y clave
CAUSA_FILAS_DECLARADAS = 'filas distintas de las declaradas'    # datos: declaradas y encontradas

# Motivo de "celdas vacías o no numéricas" cuando impide exportar (el
# mensaje pide corregirlas en vez de borrar o completar filas).
MOTIVO_EXPORTAR = 'exportar'


def mal_formado(causa, extra):
    """Problema "CSV mal formado", con la causa (CAUSA_*) y sus datos
    (dict)."""
    contenido = {'causa': causa}
    for clave, valor in extra.items():
        contenido[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.CSV_MAL_FORMADO, '', contenido)


def archivo_grande(cantidad):
    """Problema "parámetro fuera de rango" de un archivo que pasa del tope
    del archivo. cantidad: los caracteres, o None si la página ya vio que los
    bytes pasan del tope (no manda el archivo ni su tamaño: JavaScript no
    pasa números a texto)."""
    extra = {'tope': MAX_CARACTERES_ARCHIVO}
    if cantidad is not None:
        extra['cantidad'] = cantidad
    return datos.fuera_de_rango(datos.PARAM_ARCHIVO, datos.CAUSA_TOPE_ARCHIVO, extra)


# ---------------------------------------------------------------------------
# Registros y campos (RFC 4180)
# ---------------------------------------------------------------------------

def fin_de_registro(texto):
    """(La usa también motor/pegado.py.) El carácter que termina un registro: LF (con o sin el CR de CRLF) si
    el texto tiene algún LF; si no, CR (los CSV de las Mac viejas)."""
    if texto.find('\n') >= 0 or texto.find('\r') < 0:
        return '\n'
    return '\r'


def _largo_del_fin(texto, i, fin):
    """Cuántos caracteres ocupa el fin de registro que empieza en i (1 o 2,
    con CRLF), o 0 si en i no hay un fin de registro."""
    c = texto[i]
    if fin == '\r':
        return 1 if c == '\r' else 0
    if c == '\n':
        return 1
    if c == '\r' and i + 1 < len(texto) and texto[i + 1] == '\n':
        return 2
    return 0


def _sin_cr_final(campo, fin):
    """Quita el CR de un CRLF que quedó al final del último campo."""
    if fin == '\n' and campo.endswith('\r'):
        return campo[:len(campo) - 1]
    return campo


def _registro_con_comillas(texto, i, delimitador, fin, fila):
    """Lee un registro que tiene alguna comilla, campo por campo, desde i.

    Un campo que empieza con comilla va hasta la comilla que no está
    duplicada; después tiene que venir el delimitador, el fin del registro o
    el fin del texto. Un campo que no empieza con comilla va hasta el
    delimitador o el fin del registro (una comilla en el medio es un
    carácter más, como la lee Excel).
    Devuelve (campos, posición siguiente, problema o None)."""
    n = len(texto)
    campos = []
    # Fin del registro desde la posición actual (se recalcula si un campo
    # entre comillas lo pasó: el salto de línea era parte del campo).
    e = -1
    while True:
        if i < n and texto[i] == '"':
            partes = []
            j = i + 1
            while True:
                k = texto.find('"', j)
                if k < 0:
                    return None, n, mal_formado(CAUSA_COMILLAS_SIN_CERRAR, {'fila': fila, 'campo': len(campos) + 1})
                partes.append(texto[j:k])
                # "" dentro del campo es una comilla; si no, cierra el campo.
                if k + 1 < n and texto[k + 1] == '"':
                    partes.append('"')
                    j = k + 2
                else:
                    i = k + 1
                    break
            campos.append(''.join(partes))
            if i >= n:
                return campos, n, None
            if texto[i] == delimitador:
                i += 1
                continue
            largo = _largo_del_fin(texto, i, fin)
            if largo > 0:
                return campos, i + largo, None
            return None, n, mal_formado(CAUSA_TEXTO_TRAS_COMILLAS, {'fila': fila, 'campo': len(campos)})
        # Campo sin comillas al empezar.
        if e < i:
            e = texto.find(fin, i)
            if e < 0:
                e = n
        d = texto.find(delimitador, i, e)
        if d < 0:
            campos.append(_sin_cr_final(texto[i:e], fin))
            return campos, e + 1, None
        campos.append(texto[i:d])
        i = d + 1


def partir(texto, delimitador, maximo=None):
    """Corta el texto en registros (listas de campos). Es un generador:
    entrega (caracteres leídos, total) por registro y devuelve
    (registros, problema): registros es None si hay un problema ("CSV mal
    formado": comillas sin cerrar o texto después de las comillas).

    Un registro sin comillas es la línea cortada en el delimitador (el
    camino rápido). Un texto que termina con un fin de línea no tiene un
    registro vacío al final. maximo: si se da, se cortan a lo sumo esa
    cantidad de registros (para las sugerencias)."""
    if delimitador not in DELIMITADORES:
        raise ErrorDeUso('separador de campos no válido')
    return (yield from cortar(texto, delimitador, maximo))


def cortar(texto, delimitador, maximo=None):
    """Lo mismo que partir, con cualquier delimitador de un carácter: lo
    usa también lo pegado desde una planilla, separado por tabuladores
    (motor/pegado.py). partir controla que el de un CSV sea uno de
    DELIMITADORES."""
    n = len(texto)
    fin = fin_de_registro(texto)
    registros = []
    i = 0
    while i < n and (maximo is None or len(registros) < maximo):
        e = texto.find(fin, i)
        if e < 0:
            e = n
        linea = texto[i:e]
        if linea.find('"') < 0:
            registros.append(_sin_cr_final(linea, fin).split(delimitador))
            i = e + 1
        else:
            campos, i, problema = _registro_con_comillas(texto, i, delimitador, fin, len(registros) + 1)
            if problema is not None:
                return None, problema
            registros.append(campos)
        yield min(i, n), n
    return registros, None


def _vacio(registro):
    """True si todos los campos del registro están vacíos."""
    for campo in registro:
        if campo != '':
            return False
    return True


# ---------------------------------------------------------------------------
# Los textos de "exportar para Excel": ="…" y ="…"&"…"
# ---------------------------------------------------------------------------

def _unidades_utf16(c):
    """Unidades UTF-16 de un carácter: 2 fuera del plano básico (un par
    sustituto), 1 si no."""
    return 2 if ord(c) > 0xFFFF else 1


def _trozos(texto):
    """Parte el texto original en trozos de a lo sumo MAX_UNIDADES_EXCEL
    unidades UTF-16, sin separar un par sustituto (un carácter de Python
    fuera del plano básico es un par entero). Un texto vacío es un trozo."""
    trozos = []
    actual = []
    unidades = 0
    for c in texto:
        u = _unidades_utf16(c)
        if unidades + u > MAX_UNIDADES_EXCEL:
            trozos.append(''.join(actual))
            actual = []
            unidades = 0
        actual.append(c)
        unidades += u
    trozos.append(''.join(actual))
    return trozos


def envolver(texto):
    """="…" para que Excel muestre el texto tal cual: se parte el
    texto original y recién después se duplican las comillas de cada trozo
    (partir el texto ya escapado podría cortar entre dos comillas
    duplicadas)."""
    literales = []
    for trozo in _trozos(texto):
        literales.append('"' + trozo.replace('"', '""') + '"')
    return '=' + '&'.join(literales)


def desenvolver(campo):
    """Si el campo tiene exactamente la forma ="…" o ="…"&"…" (literales
    con las comillas duplicadas), devuelve el texto; si no, None.

    Cada literal se lee con la regla de las comillas duplicadas: un ""&""
    dentro de un literal es parte del texto, no una unión de trozos."""
    n = len(campo)
    if n < 3 or campo[0] != '=':
        return None
    partes = []
    i = 1
    while True:
        if i >= n or campo[i] != '"':
            return None
        j = i + 1
        while True:
            k = campo.find('"', j)
            if k < 0:
                return None
            partes.append(campo[j:k])
            if k + 1 < n and campo[k + 1] == '"':
                partes.append('"')
                j = k + 2
            else:
                i = k + 1
                break
        if i == n:
            return ''.join(partes)
        if campo[i] != '&':
            return None
        i += 1


# ---------------------------------------------------------------------------
# Sugerencias (se sugieren, no se asumen)
# ---------------------------------------------------------------------------

class Analisis:
    """Lo que devuelve analizar.

    sitio: True si el archivo es una exportación del sitio;
    excel: '' (no es del sitio), EXPORTACION_COMUN, EXPORTACION_EXCEL o
           'guardado desde Excel' (la marca sin envolver);
    delimitador, separador: los sugeridos, o '' si no se pueden sugerir;
    encabezado: True si se sugiere que la primera fila es de nombres;
    muestras: hasta MAX_MUESTRAS campos de la primera fila de datos;
    problema: el que impide sugerir (un archivo vacío o muy grande), o None."""

    def __init__(self):
        self.sitio = False
        self.excel = ''
        self.delimitador = ''
        self.separador = ''
        self.encabezado = False
        self.muestras = []
        self.problema = None


GUARDADO_DESDE_EXCEL = 'guardado desde Excel'


def _es_marca(campo):
    """True si el campo es la marca del sitio, envuelta o no."""
    return campo == MARCA or desenvolver(campo) == MARCA


def _texto_de_metadato(campo, envuelto):
    """El texto de un campo del bloque de metadatos (desenvuelto si el
    archivo es de "exportar para Excel" y el campo tiene esa forma)."""
    if envuelto:
        texto = desenvolver(campo)
        if texto is not None:
            return texto
    return campo


def _modo_de_excel(registros):
    """Busca el registro de la exportación en el bloque de metadatos y
    devuelve EXPORTACION_COMUN, EXPORTACION_EXCEL (la marca envuelta),
    GUARDADO_DESDE_EXCEL (la marca de Excel sin envolver: el archivo se
    volvió a guardar desde Excel) o '' si no está."""
    for registro in registros:
        if _vacio(registro):
            return ''
        if len(registro) < 2:
            continue
        if registro[0] == CLAVE_EXPORTACION:
            if registro[1] == EXPORTACION_EXCEL:
                return GUARDADO_DESDE_EXCEL
            if registro[1] == EXPORTACION_COMUN:
                return EXPORTACION_COMUN
        if desenvolver(registro[0]) == CLAVE_EXPORTACION and desenvolver(registro[1]) == EXPORTACION_EXCEL:
            return EXPORTACION_EXCEL
    return ''


def _es_numero(texto, separador):
    """True si el texto (sin los bordes) se lee como número con ese separador."""
    lectura = numeros.leer_numero(texto, separador)
    return lectura.problema is None


def _parece_miles(texto, separador):
    """True si el texto tiene la forma d{1,3}[separador]ddd (con signo
    opcional): "1,234" puede ser 1,234 o mil doscientos treinta y cuatro,
    así que no cuenta como indicio del separador decimal."""
    limpio = texto.strip(numeros.BORDES)
    if limpio.startswith('+') or limpio.startswith('-'):
        limpio = limpio[1:]
    partes = limpio.split(separador)
    if len(partes) != 2:
        return False
    for parte in partes:
        for c in parte:
            if not ('0' <= c <= '9'):
                return False
    return 1 <= len(partes[0]) <= 3 and len(partes[1]) == 3


def _votos_decimales(registros):
    """Cuenta los campos que solo se leen como número con cada separador
    decimal y lo tienen (sin contar los de la forma de miles)."""
    votos = {',': 0, '.': 0}
    for registro in registros:
        for campo in registro:
            for separador in numeros.SEPARADORES:
                if campo.find(separador) >= 0 and not _parece_miles(campo, separador) \
                        and _es_numero(campo, separador):
                    votos[separador] += 1
    return votos


def _forma_pareja(registros):
    """Cantidad de campos si todos los registros (salvo vacíos del final)
    tienen la misma y es al menos 2; si no, 0."""
    cantidad = 0
    for registro in registros:
        if _vacio(registro):
            continue
        if cantidad == 0:
            cantidad = len(registro)
        elif len(registro) != cantidad:
            return 0
    return cantidad if cantidad >= 2 else 0


def analizar(texto):
    """Sugiere los separadores y el encabezado. Es un generador
    (mira a lo sumo REGISTROS_PARA_SUGERIR registros con cada delimitador) y
    devuelve un Analisis. No lee la tabla: eso lo hace leer_csv con lo que
    confirme el usuario."""
    analisis = Analisis()
    if len(texto) > MAX_CARACTERES_ARCHIVO:
        analisis.problema = archivo_grande(len(texto))
        return analisis
    if texto.startswith(BOM):
        texto = texto[1:]
    candidatos = {}
    for delimitador in DELIMITADORES:
        registros, problema = yield from partir(texto, delimitador, REGISTROS_PARA_SUGERIR)
        if problema is None:
            candidatos[delimitador] = registros
    # Exportación del sitio: la marca en el primer campo.
    for delimitador in DELIMITADORES:
        registros = candidatos.get(delimitador)
        if registros is not None and len(registros) > 0 and len(registros[0]) >= 2 and _es_marca(registros[0][0]):
            analisis.sitio = True
            analisis.delimitador = delimitador
            analisis.excel = _modo_de_excel(registros)
            envuelto = analisis.excel == EXPORTACION_EXCEL
            for registro in registros:
                if _vacio(registro):
                    break
                if len(registro) >= 2 and _texto_de_metadato(registro[0], envuelto) == CLAVE_SEPARADOR:
                    separador = _texto_de_metadato(registro[1], envuelto)
                    if separador in numeros.SEPARADORES:
                        analisis.separador = separador
            analisis.encabezado = True
            analisis.muestras = muestras_de(_datos_del_sitio(registros), envuelto)
            return analisis
    # Otro CSV: el delimitador que da una forma pareja de al menos dos
    # columnas (con los dos, ";", el de la configuración argentina).
    for delimitador in DELIMITADORES:
        registros = candidatos.get(delimitador)
        if registros is not None and _forma_pareja(registros) > 0:
            analisis.delimitador = delimitador
            break
    if analisis.delimitador == '':
        return analisis
    registros = candidatos[analisis.delimitador]
    # Separador decimal: con "," entre campos solo puede ser el punto; con
    # ";", el que tenga indicios y el otro no.
    if analisis.delimitador == ',':
        analisis.separador = '.'
    else:
        votos = _votos_decimales(registros)
        if votos[','] > 0 and votos['.'] == 0:
            analisis.separador = ','
        elif votos['.'] > 0 and votos[','] == 0:
            analisis.separador = '.'
    # Encabezado: si la primera fila tiene un campo que no es número con
    # ningún separador (un nombre), y la segunda no.
    if len(registros) > 0:
        analisis.encabezado = tiene_texto(registros[0])
    datos_csv = registros[1:] if analisis.encabezado else registros
    analisis.muestras = muestras_de(datos_csv, False)
    return analisis


def tiene_texto(registro):
    """True si algún campo no vacío no se lee como número con ningún separador."""
    for campo in registro:
        if campo.strip(numeros.BORDES) == '':
            continue
        if not _es_numero(campo, ',') and not _es_numero(campo, '.'):
            return True
    return False


def _datos_del_sitio(registros):
    """Los registros de datos de una exportación del sitio (después del
    registro vacío, los nombres y las unidades)."""
    for k in range(len(registros)):
        if _vacio(registros[k]):
            return registros[k + 3:]
    return []


def muestras_de(registros, envuelto):
    """Hasta MAX_MUESTRAS campos no vacíos de la primera fila de datos, para
    que la confirmación los muestre leídos."""
    muestras = []
    for registro in registros:
        for campo in registro:
            if len(muestras) < MAX_MUESTRAS and campo.strip(numeros.BORDES) != '':
                muestras.append(_texto_de_metadato(campo, envuelto))
        if len(muestras) > 0:
            break
    return muestras


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

class LecturaCsv:
    """Lo que devuelve leer_csv.

    lectura: la LecturaDeTabla de datos.leer_tabla (con la tabla, los
             problemas de las celdas y los controles), o None si el
             archivo no se pudo leer como tabla;
    problemas: los problemas del archivo: "CSV mal formado", el tope del
               archivo, de filas o de columnas, y el aviso de un archivo
               del sitio guardado desde Excel;
    sitio: True si es una exportación del sitio;
    version: el sello del motor que lo exportó ('' si no es del sitio);
    tipo: el tipo de la tabla leída."""

    def __init__(self, lectura, problemas, sitio, version, tipo):
        self.lectura = lectura
        self.problemas = problemas
        self.sitio = sitio
        self.version = version
        self.tipo = tipo


def _fallo(problema):
    """Una LecturaCsv sin tabla, con un solo problema."""
    return LecturaCsv(None, [problema], False, '', '')


def sin_vacios_del_final(registros):
    """Quita los registros vacíos del final (un renglón en blanco al final
    de un archivo editado a mano no es una fila de datos)."""
    fin = len(registros)
    while fin > 0 and _vacio(registros[fin - 1]):
        fin -= 1
    return registros[:fin]


def _metadato_no_valido(fila, clave):
    """CSV mal formado por un registro del bloque de metadatos."""
    return mal_formado(CAUSA_METADATO, {'fila': fila, 'clave': clave})


def entero_exacto(texto, minimo, maximo):
    """El entero escrito en el texto si está entre minimo y maximo; si no,
    None. Tiene que estar escrito como lo escribe el sitio
    (numeros.entero_a_texto): sin signo, sin bordes y sin ceros a la
    izquierda ("01" no), así un archivo cambiado a mano no pasa por uno del
    sitio con otra forma."""
    if texto == '' or texto[0] == '+' or texto[0] == '-':
        return None
    if len(texto) > 1 and texto[0] == '0':
        return None
    lectura = numeros.leer_entero(texto)
    if lectura.problema is not None or len(lectura.avisos) > 0:
        return None
    if lectura.valor < minimo or lectura.valor > maximo:
        return None
    return lectura.valor


class _Metadatos:
    """El bloque de metadatos ya leído."""

    def __init__(self):
        self.unicos = {}
        self.contadores = []     # (fila, columna)
        self.origenes = []       # (fila, columna, origen, desde, hasta)
        self.procedencias = []   # (fila, columna, origen, ruta, tipo, valor)
        self.mismas = []         # (fila, columna, origen, columna previa)


def _leer_metadatos(registros, envuelto):
    """Lee el bloque de metadatos (desde el registro 2 hasta el registro
    vacío). Devuelve (_Metadatos, índice del registro vacío, problema)."""
    meta = _Metadatos()
    k = 1
    while k < len(registros) and not _vacio(registros[k]):
        fila = k + 1
        campos = [_texto_de_metadato(c, envuelto) for c in registros[k]]
        clave = campos[0]
        if clave not in _CAMPOS_DE_CLAVE:
            return None, k, _metadato_no_valido(fila, clave)
        cantidad = _CAMPOS_DE_CLAVE[clave]
        # Faltan campos, o los de más (el relleno de Excel) no están vacíos.
        if len(campos) < cantidad or not _vacio(campos[cantidad:]):
            return None, k, _metadato_no_valido(fila, clave)
        for campo in campos[:cantidad]:
            if len(campo) > numeros.MAX_CARACTERES:
                return None, k, _metadato_no_valido(fila, clave)
        if clave in _CLAVES_UNICAS:
            if clave in meta.unicos:
                return None, k, _metadato_no_valido(fila, clave)
            meta.unicos[clave] = (fila, campos[1])
        elif clave == CLAVE_CONTADOR:
            meta.contadores.append((fila, campos[1]))
        elif clave == CLAVE_ORIGEN:
            meta.origenes.append((fila, campos[1], campos[2], campos[3], campos[4]))
        elif clave == CLAVE_PROCEDENCIA:
            meta.procedencias.append((fila, campos[1], campos[2], campos[3], campos[4], campos[5]))
        else:
            meta.mismas.append((fila, campos[1], campos[2], campos[3]))
        k += 1
    if k >= len(registros):
        return None, k, mal_formado(CAUSA_SIN_DATOS, {})
    for clave in _CLAVES_UNICAS:
        if clave not in meta.unicos:
            return None, k, _metadato_no_valido(0, clave)
    return meta, k, None


def _contadores_por_columna(meta, columnas):
    """Las columnas marcadas como contador (una lista de booleanos). Cada
    registro nombra una columna que existe, y van en orden creciente, sin
    repetir: así volver a exportar da el mismo archivo. Devuelve (lista,
    problema)."""
    contadores = [False] * columnas
    anterior = 0
    for fila, texto_columna in meta.contadores:
        columna = entero_exacto(texto_columna, 1, columnas)
        if columna is None or columna <= anterior:
            return None, _metadato_no_valido(fila, CLAVE_CONTADOR)
        contadores[columna - 1] = True
        anterior = columna
    return contadores, None


def _origenes_por_columna(meta, columnas, filas):
    """Arma los orígenes de cada celda con los tramos del bloque. Cada
    columna tiene que quedar cubierta de la fila 1 a la última, en orden y
    sin huecos. Devuelve (orígenes por columna, problema)."""
    origenes = [[] for _ in range(columnas)]
    for fila, texto_columna, origen, texto_desde, texto_hasta in meta.origenes:
        columna = entero_exacto(texto_columna, 1, columnas)
        desde = entero_exacto(texto_desde, 1, filas)
        hasta = entero_exacto(texto_hasta, 1, filas)
        if columna is None or desde is None or hasta is None or origen not in datos.ORIGENES \
                or desde > hasta or desde != len(origenes[columna - 1]) + 1:
            return None, _metadato_no_valido(fila, CLAVE_ORIGEN)
        origenes[columna - 1].extend([origen] * (hasta - desde + 1))
    for lista in origenes:
        if len(lista) != filas:
            return None, _metadato_no_valido(0, CLAVE_ORIGEN)
    return origenes, None


def _leer_valor(filas, i, ruta):
    """Lee el valor de la procedencia que empieza en filas[i] (que tiene que
    tener esa ruta) con todos sus hijos. filas: (ruta, tipo, valor) en el
    orden en que se escribieron (_aplanar). Devuelve (valor, siguiente
    índice), o (None, -1) si no es válido.

    Sin recursión: una pila explícita guarda las listas y los objetos
    abiertos, cada uno como [valor, ruta, hijos que faltan, profundidad]. El
    valor de primer nivel tiene profundidad 1, y ninguno pasa de
    MAX_PROFUNDIDAD."""
    resultado = None
    pila = []
    primera = True
    while True:
        # Ruta que tiene que tener la próxima fila, y su profundidad.
        clave = None
        if primera:
            ruta_fila = ruta
            profundidad = 1
        else:
            # Sin contenedores abiertos, el valor está completo.
            if len(pila) == 0:
                return resultado, i
            arriba = pila[len(pila) - 1]
            # Un contenedor con todos sus hijos se cierra.
            if arriba[2] == 0:
                pila.pop()
                continue
            if i >= len(filas):
                return None, -1
            if isinstance(arriba[0], list):
                # Los hijos de una lista van numerados desde 1, en orden.
                ruta_fila = arriba[1] + '.' + numeros.entero_a_texto(len(arriba[0]) + 1)
            else:
                # Los de un objeto, con una clave hija nueva.
                clave = _clave_hija(filas[i][0], arriba[1])
                if clave is None or clave in arriba[0]:
                    return None, -1
                ruta_fila = filas[i][0]
            profundidad = arriba[3] + 1
        if i >= len(filas) or filas[i][0] != ruta_fila or profundidad > MAX_PROFUNDIDAD:
            return None, -1
        _, tipo, texto = filas[i]
        i += 1
        # El valor de la fila; una lista o un objeto quedan abiertos con la
        # cantidad de hijos que anuncian.
        cantidad = 0
        if tipo == VALOR_TEXTO:
            valor = texto
        elif tipo == VALOR_BOOLEANO:
            if texto == SI:
                valor = True
            elif texto == NO:
                valor = False
            else:
                return None, -1
        elif tipo == VALOR_LISTA or tipo == VALOR_OBJETO:
            cantidad = entero_exacto(texto, 0, len(filas))
            if cantidad is None:
                return None, -1
            valor = [] if tipo == VALOR_LISTA else {}
        else:
            return None, -1
        # Se guarda en su lugar: es el resultado, o un hijo del contenedor
        # de arriba (que espera uno menos).
        if primera:
            resultado = valor
            primera = False
        else:
            arriba = pila[len(pila) - 1]
            if isinstance(arriba[0], list):
                arriba[0].append(valor)
            else:
                arriba[0][clave] = valor
            arriba[2] -= 1
        if tipo == VALOR_LISTA or tipo == VALOR_OBJETO:
            pila.append([valor, ruta_fila, cantidad, profundidad])


def _clave_hija(ruta_hija, ruta):
    """La clave de un hijo directo (ruta + '.' + clave, con una clave no
    vacía y sin puntos), o None."""
    if ruta == '':
        clave = ruta_hija
    elif ruta_hija.startswith(ruta + '.'):
        clave = ruta_hija[len(ruta) + 1:]
    else:
        return None
    if clave == '' or clave.find('.') >= 0:
        return None
    return clave


def _armar_procedencia(filas):
    """Arma el objeto de una procedencia con sus filas (ruta, tipo, valor):
    las de primer nivel son sus claves. Devuelve el dict o None."""
    procedencia = {}
    i = 0
    while i < len(filas):
        clave = _clave_hija(filas[i][0], '')
        if clave is None or clave in procedencia:
            return None
        valor, i = _leer_valor(filas, i, clave)
        if i < 0:
            return None
        procedencia[clave] = valor
    return procedencia


def _procedencias_por_columna(meta, columnas):
    """Arma las procedencias de cada columna (dict origen → detalle).
    Devuelve (lista de dicts, problema)."""
    agrupadas = {}
    orden = []
    actual = None
    for fila, texto_columna, origen, ruta, tipo, valor in meta.procedencias:
        columna = entero_exacto(texto_columna, 1, columnas)
        if columna is None or origen not in datos.ORIGENES:
            return None, _metadato_no_valido(fila, CLAVE_PROCEDENCIA)
        clave = (columna, origen)
        # Las filas de una procedencia van juntas: una que ya terminó no
        # puede volver a empezar.
        if clave != actual:
            if clave in agrupadas:
                return None, _metadato_no_valido(fila, CLAVE_PROCEDENCIA)
            agrupadas[clave] = []
            orden.append(clave)
            actual = clave
        agrupadas[clave].append((ruta, tipo, valor))
    procedencias = [{} for _ in range(columnas)]
    for columna, origen in orden:
        detalle = _armar_procedencia(agrupadas[(columna, origen)])
        if detalle is None:
            return None, _metadato_no_valido(0, CLAVE_PROCEDENCIA)
        procedencias[columna - 1][origen] = detalle
    for fila, texto_columna, origen, texto_previa in meta.mismas:
        columna = entero_exacto(texto_columna, 1, columnas)
        previa = entero_exacto(texto_previa, 1, columnas)
        if columna is None or previa is None or previa >= columna or origen not in datos.ORIGENES \
                or origen in procedencias[columna - 1] or origen not in procedencias[previa - 1]:
            return None, _metadato_no_valido(fila, CLAVE_MISMA)
        procedencias[columna - 1][origen] = procedencias[previa - 1][origen]
    return procedencias, None


def _celdas(registros, columnas, envuelto):
    """Corta los registros de datos en columnas de textos. Cada registro
    tiene que tener 'columnas' campos; con relleno de Excel, los de más
    tienen que estar vacíos. Devuelve (celdas por columna, problema).
    registros: lista de (número de fila del archivo, campos)."""
    celdas = [[] for _ in range(columnas)]
    for fila, campos in registros:
        if len(campos) < columnas or not _vacio(campos[columnas:]):
            return None, mal_formado(CAUSA_CAMPOS_DISTINTOS,
                                     {'fila': fila, 'cantidad': len(campos), 'esperada': columnas})
        for j in range(columnas):
            celdas[j].append(_texto_de_metadato(campos[j], envuelto))
    return celdas, None


def leer_csv(texto, delimitador, separador, encabezado, tipo, codificacion):
    """Lee un CSV con los separadores que confirmó el usuario. Es un
    generador (entrega el avance al cortar los registros y al leer las
    filas) y devuelve una LecturaCsv.

    texto: el archivo ya decodificado (con o sin BOM);
    delimitador: ';' o ','; separador: el decimal del archivo (',' o '.');
    encabezado: True si la primera fila de otro CSV tiene los nombres (en
      la exportación del sitio, los nombres y las unidades están siempre);
    tipo: el tipo de tabla de otro CSV (el del sitio lo dice su bloque);
    codificacion: una de CODIFICACIONES (va a la procedencia).
    Nada se rellena: cada celda se lee con la gramática estricta de
    numeros.py, como una tabla escrita (datos.leer_tabla)."""
    if delimitador not in DELIMITADORES or separador not in numeros.SEPARADORES:
        raise ErrorDeUso('separador no válido')
    if tipo not in datos.TIPOS_DE_TABLA or codificacion not in CODIFICACIONES:
        raise ValueError('tipo o codificación desconocidos')
    if delimitador == ',' and separador == ',':
        return _fallo(mal_formado(CAUSA_SEPARADORES, {}))
    if len(texto) > MAX_CARACTERES_ARCHIVO:
        return _fallo(archivo_grande(len(texto)))
    if texto.startswith(BOM):
        texto = texto[1:]
    registros, problema = yield from partir(texto, delimitador)
    if problema is not None:
        return _fallo(problema)
    registros = sin_vacios_del_final(registros)
    if len(registros) > 0 and len(registros[0]) >= 2 and _es_marca(registros[0][0]):
        lectura = yield from _leer_del_sitio(registros, delimitador, separador)
        return lectura
    lectura = yield from _leer_otro(registros, delimitador, separador, encabezado, tipo, codificacion)
    return lectura


def _leer_del_sitio(registros, delimitador, separador):
    """Lee una exportación del sitio: el bloque de metadatos, los nombres,
    las unidades y los datos (generador; devuelve una LecturaCsv)."""
    modo = _modo_de_excel(registros)
    envuelto = modo == EXPORTACION_EXCEL
    formato = _texto_de_metadato(registros[0][1], envuelto)
    if formato != FORMATO or not _vacio(registros[0][2:]):
        return _fallo(mal_formado(CAUSA_FORMATO, {'formato': formato}))
    meta, vacio, problema = _leer_metadatos(registros, envuelto)
    if problema is not None:
        return _fallo(problema)
    tipo = meta.unicos[CLAVE_TIPO][1]
    if tipo not in datos.TIPOS_DE_TABLA:
        return _fallo(_metadato_no_valido(meta.unicos[CLAVE_TIPO][0], CLAVE_TIPO))
    if modo == '':
        return _fallo(_metadato_no_valido(meta.unicos[CLAVE_EXPORTACION][0], CLAVE_EXPORTACION))
    # Los separadores del bloque: válidos y, salvo si Excel lo volvió a
    # guardar con los de la PC, el de campos tiene que ser el que se usó.
    # El decimal es solo la sugerencia: si el usuario confirmó otro, los
    # números no se leen (la gramática no acepta el otro separador), nunca
    # se leen mal.
    fila_delimitador, delimitador_del_bloque = meta.unicos[CLAVE_DELIMITADOR]
    if delimitador_del_bloque not in DELIMITADORES or \
            (modo != GUARDADO_DESDE_EXCEL and delimitador_del_bloque != delimitador):
        return _fallo(_metadato_no_valido(fila_delimitador, CLAVE_DELIMITADOR))
    if meta.unicos[CLAVE_SEPARADOR][1] not in numeros.SEPARADORES:
        return _fallo(_metadato_no_valido(meta.unicos[CLAVE_SEPARADOR][0], CLAVE_SEPARADOR))
    columnas = entero_exacto(meta.unicos[CLAVE_COLUMNAS][1], 2, datos.MAX_COLUMNAS)
    if columnas is None:
        return _fallo(_metadato_no_valido(meta.unicos[CLAVE_COLUMNAS][0], CLAVE_COLUMNAS))
    filas = entero_exacto(meta.unicos[CLAVE_FILAS][1], 1, datos.MAX_FILAS)
    if filas is None:
        return _fallo(_metadato_no_valido(meta.unicos[CLAVE_FILAS][0], CLAVE_FILAS))
    # Nombres, unidades y datos, con su número de fila en el archivo.
    tabla = [(k + 1, registros[k]) for k in range(vacio + 1, len(registros))]
    if len(tabla) < 2:
        return _fallo(mal_formado(CAUSA_SIN_DATOS, {}))
    if len(tabla) - 2 != filas:
        return _fallo(mal_formado(CAUSA_FILAS_DECLARADAS, {'declaradas': filas, 'encontradas': len(tabla) - 2}))
    celdas, problema = _celdas(tabla, columnas, envuelto)
    if problema is not None:
        return _fallo(problema)
    contadores, problema = _contadores_por_columna(meta, columnas)
    if problema is not None:
        return _fallo(problema)
    origenes, problema = _origenes_por_columna(meta, columnas, filas)
    if problema is not None:
        return _fallo(problema)
    procedencias, problema = _procedencias_por_columna(meta, columnas)
    if problema is not None:
        return _fallo(problema)
    pedido = []
    for j in range(columnas):
        pedido.append({'nombre': celdas[j][0], 'unidad': celdas[j][1], 'contador': contadores[j],
                       'celdas': celdas[j][2:], 'origenes': origenes[j]})
    lectura = yield from datos.leer_tabla(pedido, separador, tipo)
    if lectura.tabla is not None:
        for j in range(columnas):
            lectura.tabla.columnas[j].procedencias = procedencias[j]
    problemas = []
    if modo == GUARDADO_DESDE_EXCEL:
        problemas.append(Problema(r.ADVERTENCIA, r.CSV_GUARDADO_DESDE_EXCEL, '', {}))
    version = meta.unicos[CLAVE_VERSION][1]
    return LecturaCsv(lectura, problemas, True, version, tipo)


def _leer_otro(registros, delimitador, separador, encabezado, tipo, codificacion):
    """Lee un CSV que no es del sitio (por ejemplo, guardado desde Excel):
    todos los registros con la misma cantidad de campos, los nombres de la
    primera fila si el usuario lo confirmó (si no, "columna 1", "columna 2",
    …) y cada valor con origen importado (generador; devuelve una
    LecturaCsv)."""
    if len(registros) == 0 or (encabezado and len(registros) == 1):
        return _fallo(mal_formado(CAUSA_SIN_DATOS, {}))
    columnas = len(registros[0])
    if columnas < 2:
        return _fallo(mal_formado(CAUSA_POCAS_COLUMNAS, {'cantidad': columnas}))
    if columnas > datos.MAX_COLUMNAS:
        return _fallo(datos.fuera_de_rango(datos.PARAM_COLUMNAS, datos.CAUSA_TOPE,
                                           {'cantidad': columnas, 'tope': datos.MAX_COLUMNAS}))
    for k in range(len(registros)):
        if len(registros[k]) != columnas:
            return _fallo(mal_formado(CAUSA_CAMPOS_DISTINTOS,
                                      {'fila': k + 1, 'cantidad': len(registros[k]), 'esperada': columnas}))
    inicio = 1 if encabezado else 0
    filas = len(registros) - inicio
    procedencia = {'separador de campos': delimitador, 'separador decimal': separador,
                   'codificación': codificacion, 'encabezado': encabezado}
    pedido = []
    for j in range(columnas):
        nombre = registros[0][j] if encabezado else 'columna ' + numeros.entero_a_texto(j + 1)
        pedido.append({'nombre': nombre, 'unidad': '', 'contador': False,
                       'celdas': [registros[k][j] for k in range(inicio, len(registros))],
                       'origenes': [datos.ORIGEN_IMPORTADO] * filas})
    lectura = yield from datos.leer_tabla(pedido, separador, tipo)
    if lectura.tabla is not None:
        for columna in lectura.tabla.columnas:
            columna.procedencias = {datos.ORIGEN_IMPORTADO: procedencia}
    return LecturaCsv(lectura, [], False, '', tipo)


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

class EscrituraCsv:
    """Lo que devuelve escribir_csv: el texto del archivo (o '' si no se
    escribió) y los problemas: las celdas no numéricas que impiden exportar,
    o los avisos de "exportar para Excel"."""

    def __init__(self, texto, problemas):
        self.texto = texto
        self.problemas = problemas


def _campo_csv(campo, delimitador):
    """El campo con las comillas de RFC 4180 si tiene el delimitador,
    comillas o un salto de línea (las comillas internas, duplicadas)."""
    if campo.find(delimitador) >= 0 or campo.find('"') >= 0 or campo.find('\r') >= 0 or campo.find('\n') >= 0:
        return '"' + campo.replace('"', '""') + '"'
    return campo


def _aplanar(valor, ruta, filas):
    """Agrega las filas (ruta, tipo, valor) de un valor de una procedencia,
    en orden: primero el valor (una lista y un objeto, con su cantidad) y
    después sus hijos (los de una lista, numerados desde 1).

    Sin recursión: una pila explícita con (valor, ruta, profundidad);
    los hijos entran al revés para salir en orden. El valor de primer nivel
    tiene profundidad 1, y uno más profundo que MAX_PROFUNDIDAD es un error
    de la página (ValueError: "error interno"), porque _leer_valor no lo
    volvería a leer."""
    pila = [(valor, ruta, 1)]
    while len(pila) > 0:
        actual, ruta_actual, profundidad = pila.pop()
        if profundidad > MAX_PROFUNDIDAD:
            raise ValueError('procedencia demasiado profunda')
        if isinstance(actual, bool):
            filas.append((ruta_actual, VALOR_BOOLEANO, SI if actual else NO))
        elif isinstance(actual, str):
            filas.append((ruta_actual, VALOR_TEXTO, actual))
        elif isinstance(actual, list):
            filas.append((ruta_actual, VALOR_LISTA, numeros.entero_a_texto(len(actual))))
            for k in range(len(actual) - 1, -1, -1):
                pila.append((actual[k], ruta_actual + '.' + numeros.entero_a_texto(k + 1), profundidad + 1))
        elif isinstance(actual, dict):
            filas.append((ruta_actual, VALOR_OBJETO, numeros.entero_a_texto(len(actual))))
            hijos = list(actual.items())
            for k in range(len(hijos) - 1, -1, -1):
                clave, hijo = hijos[k]
                pila.append((hijo, _ruta_de_clave(ruta_actual, clave), profundidad + 1))
        else:
            raise ValueError('valor de procedencia no admitido')


def _ruta_de_clave(ruta, clave):
    """ruta.clave (o clave en el primer nivel). Una clave tiene que ser un
    texto no vacío y sin puntos."""
    if not isinstance(clave, str) or clave == '' or clave.find('.') >= 0:
        raise ValueError('clave de procedencia no válida')
    return clave if ruta == '' else ruta + '.' + clave


def tramos(origenes):
    """Tramos (origen, desde, hasta) de orígenes iguales seguidos, desde 1."""
    tramos = []
    for i in range(len(origenes)):
        if len(tramos) > 0 and tramos[len(tramos) - 1][0] == origenes[i]:
            origen, desde, _ = tramos[len(tramos) - 1]
            tramos[len(tramos) - 1] = (origen, desde, i + 1)
        else:
            tramos.append((origenes[i], i + 1, i + 1))
    return tramos


def _bloque_de_metadatos(tabla, version, exportacion, delimitador, separador):
    """Los registros del bloque de metadatos (listas de textos)."""
    texto = numeros.entero_a_texto
    registros = [
        [MARCA, FORMATO],
        [CLAVE_VERSION, version],
        [CLAVE_EXPORTACION, exportacion],
        [CLAVE_DELIMITADOR, delimitador],
        [CLAVE_SEPARADOR, separador],
        [CLAVE_TIPO, tabla.tipo],
        [CLAVE_FILAS, texto(tabla.columnas[0].cantidad())],
        [CLAVE_COLUMNAS, texto(len(tabla.columnas))],
    ]
    # Las columnas marcadas como contador, en orden.
    for j in range(len(tabla.columnas)):
        if tabla.columnas[j].contador:
            registros.append([CLAVE_CONTADOR, texto(j + 1)])
    for j in range(len(tabla.columnas)):
        for origen, desde, hasta in tramos(tabla.columnas[j].origenes):
            registros.append([CLAVE_ORIGEN, texto(j + 1), origen, texto(desde), texto(hasta)])
    for j in range(len(tabla.columnas)):
        for origen, detalle in tabla.columnas[j].procedencias.items():
            if origen not in datos.ORIGENES or not isinstance(detalle, dict):
                raise ValueError('procedencia no válida')
            # Si una columna anterior tiene la misma, se la nombra.
            previa = 0
            for k in range(j):
                if previa == 0 and tabla.columnas[k].procedencias.get(origen) == detalle:
                    previa = k + 1
            if previa > 0:
                registros.append([CLAVE_MISMA, texto(j + 1), origen, texto(previa)])
                continue
            filas = []
            for clave, valor in detalle.items():
                _aplanar(valor, _ruta_de_clave('', clave), filas)
            for ruta, tipo, valor in filas:
                registros.append([CLAVE_PROCEDENCIA, texto(j + 1), origen, ruta, tipo, valor])
    registros.append([''])
    return registros


def escribir_csv(tabla, version, excel, delimitador, separador):
    """Escribe la tabla como CSV. Es un generador (entrega el avance
    por fila) y devuelve una EscrituraCsv.

    excel: False para la exportación común (";" entre campos, punto
      decimal, 17 cifras significativas y UTF-8 sin BOM; delimitador y
      separador tienen que ser ';' y '.'); True para "exportar para Excel"
      (los separadores de la PC donde se va a abrir, 15 cifras, los textos
      como ="…" y la marca de orden de bytes).
    Una celda vacía queda vacía. Una celda que no es un número (con su
    texto y su problema) impide exportar: se devuelven las celdas, porque
    al volver a leerlas con otro separador decimal podrían pasar a ser
    números."""
    if delimitador not in DELIMITADORES or separador not in numeros.SEPARADORES:
        raise ErrorDeUso('separador no válido')
    if not excel and (delimitador != ';' or separador != '.'):
        raise ErrorDeUso('la exportación común usa ";" y punto decimal')
    if delimitador == ',' and separador == ',':
        return EscrituraCsv('', [mal_formado(CAUSA_SEPARADORES, {})])
    filas = tabla.columnas[0].cantidad()
    # Celdas no numéricas: con su texto y sin valor.
    no_numericas = []
    for i in range(filas):
        for j in range(len(tabla.columnas)):
            columna = tabla.columnas[j]
            if columna.valores[i] is None and columna.entradas[i] is not None:
                no_numericas.append((i + 1, j + 1))
    if len(no_numericas) > 0:
        return EscrituraCsv('', [_celdas_no_numericas(tabla, no_numericas)])
    exportacion = EXPORTACION_EXCEL if excel else EXPORTACION_COMUN
    registros = _bloque_de_metadatos(tabla, version, exportacion, delimitador, separador)
    registros.append([c.nombre for c in tabla.columnas])
    registros.append([c.unidad for c in tabla.columnas])
    lineas = []
    for registro in registros:
        campos = []
        for campo in registro:
            # En "exportar para Excel", todo texto va como ="…", salvo el
            # registro vacío que separa el bloque de la tabla (el único con
            # un solo campo: una tabla tiene al menos dos columnas).
            if excel and len(registro) > 1:
                campo = envolver(campo)
            campos.append(_campo_csv(campo, delimitador))
        lineas.append(delimitador.join(campos))
    # Celdas de los dos avisos de Excel: [cantidad, primeras MAX_LISTADAS].
    redondeadas = [0, []]
    fuera_de_excel = [0, []]
    for i in range(filas):
        campos = []
        for j in range(len(tabla.columnas)):
            valor = tabla.columnas[j].valores[i]
            if valor is None:
                campos.append('')
            elif excel:
                # 15 cifras, y si vuelven al mismo double y Excel las lee
                # como número (numeros.texto_15_para_excel).
                texto, vuelve, fuera = numeros.texto_15_para_excel(valor)
                if not vuelve:
                    _anotar(redondeadas, i + 1, j + 1)
                if fuera:
                    _anotar(fuera_de_excel, i + 1, j + 1)
                campos.append(numeros.con_separador(texto, separador))
            else:
                campos.append(numeros.texto_17(valor))
        lineas.append(delimitador.join(campos))
        yield i + 1, filas
    texto = FIN_DE_LINEA.join(lineas) + FIN_DE_LINEA
    if not excel:
        return EscrituraCsv(texto, [])
    problemas = []
    nombres = [c.nombre for c in tabla.columnas]
    for codigo, anotadas in ((r.REDONDEADOS_PARA_EXCEL, redondeadas), (r.FUERA_DE_EXCEL, fuera_de_excel)):
        if anotadas[0] > 0:
            problemas.append(Problema(r.ADVERTENCIA, codigo, '',
                                      {'cantidad': anotadas[0], 'celdas': anotadas[1], 'nombres': nombres}))
    return EscrituraCsv(BOM + texto, problemas)


def _anotar(anotadas, fila, columna):
    """Cuenta una celda de un aviso y la guarda si todavía hay lugar en la
    lista (MAX_LISTADAS)."""
    anotadas[0] += 1
    if len(anotadas[1]) < datos.MAX_LISTADAS:
        anotadas[1].append([fila, columna])


def _celdas_no_numericas(tabla, celdas):
    """Problema "celdas vacías o no numéricas" con las celdas no numéricas
    que impiden exportar (hasta MAX_LISTADAS, y cuántas son)."""
    return Problema(r.ERROR_VALIDACION, r.CELDAS_VACIAS, '',
                    {'cantidad': len(celdas), 'celdas': [[f, c] for f, c in celdas[:datos.MAX_LISTADAS]],
                     'nombres': [c.nombre for c in tabla.columnas], 'motivo': MOTIVO_EXPORTAR})
