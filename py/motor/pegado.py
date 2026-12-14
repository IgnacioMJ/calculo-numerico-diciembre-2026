# pegado.py — Lo que se pega en la tabla desde Excel u otra planilla.
#
# Qué hace:
#   - analizar_pegado: corta el texto pegado en filas y campos (separados
#     por tabuladores, como los deja Excel en el portapapeles) y sugiere si
#     la primera fila son nombres. El separador decimal no se adivina: la
#     página sugiere el suyo y lo confirma el usuario, como al importar un
#     CSV. Devuelve unos campos de muestra para que la
#     confirmación los muestre leídos con cada separador;
#   - leer_pegado: devuelve los textos de las celdas con el separador de la
#     página. Un texto escrito con el otro separador se pasa con
#     numeros.cambiar_separador, que conserva el valor, el problema y los
#     avisos (el mismo camino que el proyecto .json). Los números no se
#     vuelven a escribir: el texto pegado es lo que escribió el usuario
#     (`entradas`), y la tabla lo lee con sus controles.
#
# Formato del portapapeles de Excel: una fila por renglón terminado en CRLF,
# los campos separados por tabuladores, y cada número con el formato de su
# celda. Un campo con un salto de línea, un tabulador o comillas va entre
# comillas, con las internas duplicadas (como en un CSV, RFC 4180). Si las comillas no cierran
# (un texto de otro programa), las comillas se toman como un carácter más.
#
# Nada se rellena en silencio: si las filas pegadas no tienen todas la
# misma cantidad de campos, las celdas que faltan quedan vacías, y la tabla
# las marca como vacías (no se completan con ningún valor).

from . import archivo_csv, datos, numeros

# El separador de campos del portapapeles de Excel.
TABULADOR = '\t'


class AnalisisPegado:
    """Lo que devuelve analizar_pegado.

    encabezado: True si la primera fila parece de nombres (tiene un campo
                que no es un número con ningún separador);
    filas, columnas: el tamaño de lo pegado (sin contar el encabezado
                     sugerido en las filas);
    muestras: hasta archivo_csv.MAX_MUESTRAS campos de la primera fila de
              datos, para la confirmación;
    problema: el tope del texto, de filas o de columnas, o None."""

    def __init__(self):
        self.encabezado = False
        self.filas = 0
        self.columnas = 0
        self.muestras = []
        self.problema = None


class LecturaPegado:
    """Lo que devuelve leer_pegado.

    nombres: los nombres de la primera fila si el usuario confirmó que es un
             encabezado; si no, [];
    filas: las filas de datos, cada una con un texto por columna (todas del
           mismo largo), con el separador de la página;
    problema: el tope del texto, de filas o de columnas, o None (entonces
              no hay filas)."""

    def __init__(self, nombres, filas, problema):
        self.nombres = nombres
        self.filas = filas
        self.problema = problema


def _registros(texto):
    """Corta el texto en registros con el tabulador. Es un generador:
    entrega (caracteres leídos, total) por registro y devuelve la lista de
    registros, sin los vacíos del final. Si las comillas no cierran, vuelve
    a cortar tomándolas como un carácter más (nunca da un error)."""
    registros, problema = yield from archivo_csv.cortar(texto, TABULADOR)
    if problema is not None:
        registros = []
        fin = archivo_csv.fin_de_registro(texto)
        lineas = texto.split(fin)
        # Un texto que termina con un fin de línea no tiene un registro vacío
        # al final (como en archivo_csv.cortar).
        if len(lineas) > 0 and lineas[len(lineas) - 1] == '':
            lineas.pop()
        hechos = 0
        for linea in lineas:
            if fin == '\n' and linea.endswith('\r'):
                linea = linea[:len(linea) - 1]
            registros.append(linea.split(TABULADOR))
            hechos += len(linea) + 1
            yield min(hechos, len(texto)), len(texto)
    return archivo_csv.sin_vacios_del_final(registros)


def _tope(registros, encabezado):
    """El problema de un pegado que pasa de los topes (filas de datos
    o columnas), o None."""
    filas = len(registros) - (1 if encabezado else 0)
    if filas > datos.MAX_FILAS:
        return datos.fuera_de_rango(datos.PARAM_FILAS, datos.CAUSA_TOPE,
                                    {'cantidad': filas, 'tope': datos.MAX_FILAS})
    columnas = 0
    for registro in registros:
        columnas = max(columnas, len(registro))
    if columnas > datos.MAX_COLUMNAS:
        return datos.fuera_de_rango(datos.PARAM_COLUMNAS, datos.CAUSA_TOPE,
                                    {'cantidad': columnas, 'tope': datos.MAX_COLUMNAS})
    return None


def analizar_pegado(texto):
    """Analiza el texto pegado (generador; devuelve un AnalisisPegado)."""
    analisis = AnalisisPegado()
    if len(texto) > archivo_csv.MAX_CARACTERES_ARCHIVO:
        analisis.problema = archivo_csv.archivo_grande(len(texto))
        return analisis
    registros = yield from _registros(texto)
    if len(registros) == 0:
        return analisis
    # Encabezado sugerido: la primera fila tiene un nombre y hay más filas.
    analisis.encabezado = len(registros) > 1 and archivo_csv.tiene_texto(registros[0])
    analisis.problema = _tope(registros, analisis.encabezado)
    for registro in registros:
        analisis.columnas = max(analisis.columnas, len(registro))
    analisis.filas = len(registros) - (1 if analisis.encabezado else 0)
    datos_pegados = registros[1:] if analisis.encabezado else registros
    analisis.muestras = archivo_csv.muestras_de(datos_pegados, False)
    return analisis


def leer_pegado(texto, separador_pegado, separador, encabezado):
    """Lee el texto pegado con el separador decimal confirmado
    (separador_pegado) y devuelve una LecturaPegado con los textos en el
    separador de la página (separador). encabezado: si el usuario confirmó
    que la primera fila son nombres. Es un generador: entrega (filas hechas,
    total) por fila."""
    if separador_pegado not in numeros.SEPARADORES or separador not in numeros.SEPARADORES:
        raise ValueError('separador decimal no válido')
    if len(texto) > archivo_csv.MAX_CARACTERES_ARCHIVO:
        return LecturaPegado([], [], archivo_csv.archivo_grande(len(texto)))
    registros = yield from _registros(texto)
    problema = _tope(registros, encabezado)
    if problema is not None:
        return LecturaPegado([], [], problema)
    columnas = 0
    for registro in registros:
        columnas = max(columnas, len(registro))
    nombres = []
    inicio = 0
    if encabezado and len(registros) > 0:
        nombres = registros[0] + [''] * (columnas - len(registros[0]))
        inicio = 1
    cambiar = separador_pegado != separador
    filas = []
    total = len(registros) - inicio
    for k in range(inicio, len(registros)):
        registro = registros[k]
        fila = []
        for campo in registro:
            fila.append(numeros.cambiar_separador(campo) if cambiar else campo)
        # Las celdas que faltan quedan vacías (la tabla las marca).
        fila.extend([''] * (columnas - len(registro)))
        filas.append(fila)
        yield k - inicio + 1, total
    return LecturaPegado(nombres, filas, None)


def cambiar_separador_de_textos(listas):
    """Pasa al otro separador decimal cada texto de una lista de listas de
    textos (las celdas de cada columna de la página y los campos del
    simulador), con numeros.cambiar_separador: leer cada resultado con el
    separador nuevo da lo mismo que leer el original con el viejo
    (cambiar el separador no reinterpreta lo ya escrito). Es un generador:
    entrega (textos hechos, total) cada 1000 textos y al terminar cada
    lista, y devuelve las listas nuevas."""
    total = 0
    for lista in listas:
        total += len(lista)
    hechos = 0
    salida = []
    for lista in listas:
        nueva = []
        for texto in lista:
            nueva.append(numeros.cambiar_separador(texto))
            hechos += 1
            if hechos % 1000 == 0:
                yield hechos, total
        salida.append(nueva)
        yield hechos, total
    return salida
