# operaciones.py — Operaciones del sitio, registradas en el despachador.
#
# Qué hace: al importarse, registra en ui/despachador.py cada operación con
# su función de calcular (textos del pedido → objetos del motor) y la de
# presentar (objetos → textos con numeros.py y el catálogo). El ejecutor de
# casos usa las mismas funciones de calcular (tests/navegador/ejecutor.py).
#
# Operaciones básicas (para los casos y las pruebas del worker):
#   leer_numero:       datos texto, separador;
#   evaluar_expresion: datos texto, separador, x (texto, leído con el mismo
#                      separador).
# Operaciones de la carga de datos:
#   simular_carga:     datos separador, parametros (los textos y opciones
#                      del simulador de carga, ver motor/datos.py) y, si se
#                      quiere solo la vista previa, vista_previa (True): las
#                      columnas de la serie y sus gráficos (ui/grafico.py);
#   leer_tabla:        datos separador, tipo ('serie temporal' o 'tabla
#                      x-y') y columnas (nombre, unidad, contador, celdas y
#                      orígenes, ver motor/datos.py): los problemas y si el
#                      proyecto de la tabla puede entrar en localStorage;
#   analizar_csv:      datos separador (el de la página, para los mensajes)
#                      y texto (el archivo decodificado) o grande (True si
#                      la página vio que pasa de 13.000.000 bytes);
#   leer_csv:          datos separador, texto (o grande), delimitador,
#                      separador_csv (el decimal del archivo), encabezado,
#                      tipo y codificacion, ya confirmados (motor/archivo_csv.py);
#   exportar_csv:      datos separador, tipo, columnas (como leer_tabla,
#                      con 'procedencias'), exportacion ('común' o 'para
#                      Excel') y, para Excel, delimitador y separador_csv;
#   exportar_proyecto: datos separador, tipo, columnas (como exportar_csv) y
#                      descripcion: el texto del proyecto .json
#                      (motor/proyecto.py), que la página baja como archivo o
#                      guarda en localStorage;
#   abrir_proyecto:    datos separador y texto (el .json decodificado) o
#                      grande: la tabla del proyecto para la página;
#   analizar_pegado:   datos separador (el de la página) y texto (lo pegado
#                      en la tabla, separado por tabuladores): el tamaño, si
#                      la primera fila parece de nombres y campos de muestra
#                      leídos con cada separador (motor/pegado.py);
#   leer_pegado:       datos separador, texto, separador_pegado (el decimal
#                      que confirmó el usuario) y encabezado: los textos de
#                      las celdas con el separador de la página;
#   cambiar_separador: datos textos (una lista de listas de textos): los
#                      mismos textos con el otro separador decimal, sin
#                      cambiar ningún valor;
#   rotulos_de_filas:  sin datos: los números de fila de la tabla editable,
#                      de '1' al tope de filas, como texto (la página no
#                      pasa números a texto).
# Las unidades registran las suyas (al final de este archivo).

import json

from motor import archivo_csv
from motor import datos as carga
from motor import expresiones, numeros, pegado, proyecto
from motor.problemas import Problema

from . import catalogo, despachador, grafico, sello


def _texto(datos, clave):
    """El texto datos[clave]; si falta o no es texto, ValueError (es un
    error de programación de la página: sube como "error interno")."""
    valor = datos.get(clave)
    if not isinstance(valor, str):
        raise ValueError('falta el texto ' + clave)
    return valor


def _separador(datos, clave):
    """El separador decimal datos[clave] (',' o '.'), o ValueError."""
    valor = _texto(datos, clave)
    if valor not in numeros.SEPARADORES:
        raise ValueError('separador decimal no válido en ' + clave)
    return valor


# ---------------------------------------------------------------------------
# leer_numero
# ---------------------------------------------------------------------------

async def calcular_leer_numero(datos, cesion):
    """Lee datos['texto'] con el separador datos['separador'].
    Devuelve la Lectura de numeros.py."""
    return numeros.leer_numero(_texto(datos, 'texto'), _separador(datos, 'separador'))


def presentar_leer_numero(lectura, datos):
    """El valor con la cadena más corta de ida y vuelta y el separador
    del texto, y los problemas con su mensaje."""
    separador = lectura.separador
    problemas = []
    if lectura.problema is not None:
        problemas.append(catalogo.a_datos(lectura.problema, separador))
    for aviso in lectura.avisos:
        problemas.append(catalogo.a_datos(aviso, separador))
    valor = ''
    if lectura.valor is not None:
        valor = numeros.con_separador(numeros.texto_mas_corto(lectura.valor), separador)
    return {'valor': valor, 'problemas': problemas}


# ---------------------------------------------------------------------------
# evaluar_expresion
# ---------------------------------------------------------------------------

class EvaluacionPedida:
    """Lo que devuelve calcular_evaluar_expresion: la expresión analizada (o
    None), el problema del análisis o de la lectura de x (o None) y la
    evaluación (o None)."""

    def __init__(self, expresion, problema, evaluacion):
        self.expresion = expresion
        self.problema = problema
        self.evaluacion = evaluacion


async def calcular_evaluar_expresion(datos, cesion):
    """Analiza datos['texto'] con la variable x y la evalúa en datos['x'],
    los dos con el separador datos['separador']."""
    separador = _separador(datos, 'separador')
    expresion, problema = expresiones.analizar(_texto(datos, 'texto'), separador, ('x',))
    if problema is not None:
        return EvaluacionPedida(None, problema, None)
    lectura = numeros.leer_numero(_texto(datos, 'x'), separador)
    if lectura.problema is not None:
        return EvaluacionPedida(expresion, lectura.problema, None)
    return EvaluacionPedida(expresion, None, expresiones.evaluar(expresion, {'x': lectura.valor}))


def presentar_evaluar_expresion(pedida, datos):
    """La expresión interpretada (con paréntesis explícitos), el valor
    (cadena más corta) y los problemas con su mensaje."""
    separador = datos['separador']
    problemas = []
    interpretada = ''
    valor = ''
    if pedida.expresion is not None:
        interpretada = pedida.expresion.interpretada
        for aviso in pedida.expresion.advertencias:
            problemas.append(catalogo.a_datos(aviso, separador))
    if pedida.problema is not None:
        problemas.append(catalogo.a_datos(pedida.problema, separador))
    if pedida.evaluacion is not None:
        if pedida.evaluacion.problema is not None:
            problemas.append(catalogo.a_datos(pedida.evaluacion.problema, separador))
        else:
            valor = numeros.con_separador(numeros.texto_mas_corto(pedida.evaluacion.valor), separador)
        for aviso in pedida.evaluacion.advertencias:
            problemas.append(catalogo.a_datos(aviso, separador))
    return {'interpretada': interpretada, 'valor': valor, 'problemas': problemas}


# ---------------------------------------------------------------------------
# simular_carga
# ---------------------------------------------------------------------------

class SimulacionPedida:
    """Lo que devuelve calcular_simular_carga: los problemas de la lectura
    de los parámetros, como pares (campo, Problema); la Simulacion de
    motor/datos.py (o None si un parámetro no es válido), y los controles de
    la serie generada (celdas vacías por los huecos y posibles
    reinicios del contador)."""

    def __init__(self, problemas, simulacion, controles):
        self.problemas = problemas
        self.simulacion = simulacion
        self.controles = controles


async def calcular_simular_carga(datos, cesion):
    """Lee los parámetros del simulador con el separador de la página, genera
    la serie fila por fila (cediendo cuando toca) y le pasa los
    controles, que avisan pero no corrigen nada."""
    separador = _separador(datos, 'separador')
    pedido = datos.get('parametros')
    if not isinstance(pedido, dict):
        raise ValueError('faltan los parámetros del simulador')
    parametros, problemas = carga.leer_parametros_carga(pedido, separador)
    if parametros is None:
        return SimulacionPedida(problemas, None, [])
    simulacion = await despachador.recorrer(carga.simular_carga(parametros), cesion)
    controles = []
    if simulacion.tabla is not None:
        vacias = carga.celdas_vacias(simulacion.tabla)
        if vacias is not None:
            controles.append(vacias)
        if parametros.contador:
            # La columna del contador es la última (motor/datos.py).
            columnas = simulacion.tabla.columnas
            reinicio = carga.reinicios_de_contador(columnas[len(columnas) - 1])
            if reinicio is not None:
                controles.append(reinicio)
    return SimulacionPedida(problemas, simulacion, controles)


def _texto_de_celda(valor, separador):
    """El valor de una celda con la cadena más corta de ida y vuelta
    y el separador de la página, o '' si la celda está vacía. Leída con ese
    separador, la cadena vuelve al mismo double."""
    if valor is None:
        return ''
    return numeros.con_separador(numeros.texto_mas_corto(valor), separador)


def presentar_simular_carga(pedida, datos):
    """Las columnas de la serie (nombre, unidad, si es un contador, valores
    como texto y el origen de cada valor), los problemas con su mensaje (los
    de la lectura llevan además el campo del formulario) y los gráficos de
    la vista previa ("ves en vivo"): uno por columna, según t, con sus
    textos en 'graficos' y sus coordenadas en geometria['graficos'], en el
    mismo orden (ui/grafico.py). Con datos['vista_previa'] en True, sin las
    columnas: la vista previa se pide a cada rato y solo dibuja, así que no
    hace falta pasar a texto cada valor (con 10.000 filas, casi todo el
    tiempo de la respuesta)."""
    separador = datos['separador']
    vista_previa = datos.get('vista_previa') is True
    problemas = []
    for campo, problema in pedida.problemas:
        texto = catalogo.a_datos(problema, separador)
        texto['campo'] = campo
        problemas.append(texto)
    columnas = []
    if pedida.simulacion is not None:
        if pedida.simulacion.problema is not None:
            texto = catalogo.a_datos(pedida.simulacion.problema, separador)
            # Un parámetro sin efecto (un pico que no cae en ninguna fila)
            # lleva su campo, como los problemas de la lectura.
            if pedida.simulacion.campo != '':
                texto['campo'] = pedida.simulacion.campo
            problemas.append(texto)
        if pedida.simulacion.tabla is not None and not vista_previa:
            for columna in pedida.simulacion.tabla.columnas:
                columnas.append({
                    'nombre': columna.nombre,
                    'unidad': columna.unidad,
                    # La página la marca como contador sin adivinar.
                    'contador': columna.contador,
                    'valores': [_texto_de_celda(v, separador) for v in columna.valores],
                    'origenes': columna.origenes,
                    # Los parámetros que se usaron, para mostrarlos y
                    # para la exportación (la página los devuelve al exportar).
                    'procedencias': columna.procedencias,
                })
    for problema in pedida.controles:
        problemas.append(catalogo.a_datos(problema, separador))
    graficos = []
    geometrias = []
    if pedida.simulacion is not None and pedida.simulacion.tabla is not None:
        columnas_tabla = pedida.simulacion.tabla.columnas
        columna_t = columnas_tabla[0]
        for columna in columnas_tabla[1:]:
            geometria, textos = grafico.grafico_de_serie(
                columna_t.valores, (columna_t.nombre, columna_t.unidad),
                columna.valores, (columna.nombre, columna.unidad), separador)
            graficos.append(textos)
            geometrias.append(geometria)
    return {'columnas': columnas, 'problemas': problemas, 'graficos': graficos,
            'geometria': {'graficos': geometrias}}


# ---------------------------------------------------------------------------
# leer_tabla
# ---------------------------------------------------------------------------

class RevisionDeTabla:
    """Lo que devuelve calcular_leer_tabla: la lectura de la tabla y si su
    proyecto puede entrar en localStorage."""

    def __init__(self, lectura, entra):
        self.lectura = lectura
        self.entra = entra


async def calcular_leer_tabla(datos, cesion):
    """Lee la tabla escrita o pegada, fila por fila (cediendo cuando toca),
    con sus controles. Si se pudo leer, cuenta además una cota
    inferior del largo de su proyecto: si pasa de lo que entra en
    localStorage, la página no arma el proyecto para guardarlo en el
    navegador. Devuelve la RevisionDeTabla."""
    separador = _separador(datos, 'separador')
    tipo = _texto(datos, 'tipo')
    columnas = datos.get('columnas')
    lectura = await despachador.recorrer(carga.leer_tabla(columnas, separador, tipo), cesion)
    entra = True
    if lectura.tabla is not None:
        cota = await despachador.recorrer(proyecto.cota_del_largo(
            columnas, lectura.tabla.cantidad_filas(), proyecto.MAX_CARACTERES_NAVEGADOR), cesion)
        entra = cota <= proyecto.MAX_CARACTERES_NAVEGADOR
    return RevisionDeTabla(lectura, entra)


def presentar_leer_tabla(revision, datos):
    """Los problemas de las celdas (con fila y columna como texto, '0' si
    son de toda la tabla), cuántos no se listaron, y los controles, con su
    mensaje; y entra_en_el_navegador (False si el proyecto de la tabla
    seguro no entra en localStorage). Los valores no vuelven: la página ya
    tiene los textos, y el motor los vuelve a leer en cada pedido."""
    lectura = revision.lectura
    separador = datos['separador']
    problemas = []
    for fila, columna, problema in lectura.problemas:
        texto = catalogo.a_datos(problema, separador)
        texto['fila'] = numeros.entero_a_texto(fila)
        texto['columna'] = numeros.entero_a_texto(columna)
        problemas.append(texto)
    for problema in lectura.controles:
        problemas.append(catalogo.a_datos(problema, separador))
    return {'problemas': problemas, 'omitidos': numeros.entero_a_texto(lectura.omitidos),
            'entra_en_el_navegador': revision.entra}


# ---------------------------------------------------------------------------
# CSV: analizar_csv, leer_csv y exportar_csv
# ---------------------------------------------------------------------------

def _booleano(datos, clave):
    """El booleano datos[clave], o ValueError."""
    valor = datos.get(clave)
    if not isinstance(valor, bool):
        raise ValueError('falta el booleano ' + clave)
    return valor


def _es_grande(datos):
    """True si la página avisa que el archivo pasa del tope de bytes:
    entonces no manda el texto."""
    return datos.get('grande') is True


async def calcular_analizar_csv(datos, cesion):
    """Las sugerencias de separadores y de encabezado (se sugieren,
    no se asumen). Devuelve un archivo_csv.Analisis."""
    _separador(datos, 'separador')
    if _es_grande(datos):
        analisis = archivo_csv.Analisis()
        analisis.problema = archivo_csv.archivo_grande(None)
        return analisis
    return await despachador.recorrer(archivo_csv.analizar(_texto(datos, 'texto')), cesion)


def _leido_para_mostrar(texto, separador_del_texto, separador):
    """Cómo queda leído un campo de muestra con un separador decimal: el
    valor con el separador de la página, o '' si no es un número."""
    lectura = numeros.leer_numero(texto, separador_del_texto)
    if lectura.problema is not None:
        return ''
    return _texto_de_celda(lectura.valor, separador)


def presentar_analizar_csv(analisis, datos):
    """Las sugerencias ('' si no hay), si es una exportación del sitio y de
    qué tipo, y los campos de muestra leídos con cada separador decimal,
    para que la confirmación los muestre."""
    separador = datos['separador']
    problemas = []
    if analisis.problema is not None:
        problemas.append(catalogo.a_datos(analisis.problema, separador))
    muestras = []
    for texto in analisis.muestras:
        muestras.append({'texto': texto,
                         'con_coma': _leido_para_mostrar(texto, ',', separador),
                         'con_punto': _leido_para_mostrar(texto, '.', separador)})
    return {'sitio': analisis.sitio, 'exportacion': analisis.excel, 'delimitador': analisis.delimitador,
            'separador_csv': analisis.separador, 'encabezado': analisis.encabezado, 'muestras': muestras,
            'problemas': problemas}


async def calcular_leer_csv(datos, cesion):
    """Lee el CSV con lo que confirmó el usuario. Devuelve una
    archivo_csv.LecturaCsv."""
    _separador(datos, 'separador')
    if _es_grande(datos):
        return archivo_csv.LecturaCsv(None, [archivo_csv.archivo_grande(None)], False, '', '')
    delimitador = _texto(datos, 'delimitador')
    if delimitador not in archivo_csv.DELIMITADORES:
        raise ValueError('separador de campos no válido')
    generador = archivo_csv.leer_csv(_texto(datos, 'texto'), delimitador, _separador(datos, 'separador_csv'),
                                     _booleano(datos, 'encabezado'), _texto(datos, 'tipo'),
                                     _texto(datos, 'codificacion'))
    return await despachador.recorrer(generador, cesion)


def _problemas_de_celdas(lectura, separador):
    """Los problemas de las celdas de una LecturaDeTabla (con fila y columna
    como texto) y sus controles, con su mensaje."""
    problemas = []
    for fila, columna, problema in lectura.problemas:
        texto = catalogo.a_datos(problema, separador)
        texto['fila'] = numeros.entero_a_texto(fila)
        texto['columna'] = numeros.entero_a_texto(columna)
        problemas.append(texto)
    for problema in lectura.controles:
        problemas.append(catalogo.a_datos(problema, separador))
    return problemas


def _con_datos(problema, cambios):
    """El mismo problema con algunos datos cambiados (dict nombre → valor)."""
    datos = {}
    for clave, valor in problema.datos.items():
        datos[clave] = valor
    for clave, valor in cambios.items():
        datos[clave] = valor
    return Problema(problema.lista, problema.codigo, problema.variante, datos)


def _con_el_otro_separador(problema):
    """El problema de un texto leído con un separador decimal, tal como lo
    daría el mismo texto con la coma y el punto intercambiados, leído con el
    otro (numeros.cambiar_separador): el mismo problema, con el 'texto' y el
    'caracter' intercambiados. tests/test_numeros.py lo compara con leer el
    texto intercambiado."""
    cambios = {}
    for clave in ('texto', 'caracter'):
        if clave in problema.datos:
            cambios[clave] = numeros.cambiar_separador(problema.datos[clave])
    return _con_datos(problema, cambios)


def presentar_leer_csv(lectura_csv, datos):
    """La tabla leída para la página: por columna, el nombre, la unidad, si
    es un contador, el texto de cada celda (el número con la cadena más
    corta y el separador de la página; el texto original si no es un número; '' si está vacía),
    las filas de las celdas que no son números, el origen de cada valor y
    las procedencias. Y los problemas del archivo y de las celdas.

    El texto de una celda que no es un número queda en la página, que lo
    vuelve a leer con su separador: si el CSV usa el otro, va con la coma y
    el punto intercambiados (numeros.cambiar_separador), así sigue sin ser
    un número ("1,5" de un CSV con punto no pasa a ser 1,5 en una página con
    coma), y sus problemas citan ese texto."""
    separador = datos['separador']
    otro_separador = datos['separador_csv'] != separador
    problemas = [catalogo.a_datos(p, separador) for p in lectura_csv.problemas]
    columnas = []
    omitidos = 0
    lectura = lectura_csv.lectura
    if lectura is not None:
        if otro_separador and lectura.tabla is not None:
            cambiados = []
            for fila, columna, problema in lectura.problemas:
                if fila > 0 and lectura.tabla.columnas[columna - 1].valores[fila - 1] is None:
                    problema = _con_el_otro_separador(problema)
                cambiados.append((fila, columna, problema))
            lectura.problemas = cambiados
        problemas.extend(_problemas_de_celdas(lectura, separador))
        omitidos = lectura.omitidos
        if lectura.tabla is not None:
            for columna in lectura.tabla.columnas:
                valores = []
                no_numericas = []
                for i in range(columna.cantidad()):
                    valor = columna.valores[i]
                    if valor is not None:
                        valores.append(_texto_de_celda(valor, separador))
                    elif columna.entradas[i] is not None:
                        texto = columna.entradas[i][0]
                        valores.append(numeros.cambiar_separador(texto) if otro_separador else texto)
                        no_numericas.append(numeros.entero_a_texto(i + 1))
                    else:
                        valores.append('')
                columnas.append({'nombre': columna.nombre, 'unidad': columna.unidad,
                                 'contador': columna.contador, 'valores': valores,
                                 'no_numericas': no_numericas, 'origenes': columna.origenes,
                                 'procedencias': columna.procedencias})
    return {'sitio': lectura_csv.sitio, 'version': lectura_csv.version, 'tipo': lectura_csv.tipo,
            'columnas': columnas, 'problemas': problemas, 'omitidos': numeros.entero_a_texto(omitidos)}


class ExportacionPedida:
    """Lo que devuelve calcular_exportar_csv: la lectura de la tabla de la
    página y la escritura del archivo (None si la tabla no se pudo leer)."""

    def __init__(self, lectura, escritura):
        self.lectura = lectura
        self.escritura = escritura


async def calcular_exportar_csv(datos, cesion):
    """Vuelve a leer la tabla de la página (la fuente de verdad) y la
    escribe como CSV."""
    separador = _separador(datos, 'separador')
    columnas = datos.get('columnas')
    exportacion = _texto(datos, 'exportacion')
    if exportacion not in archivo_csv.EXPORTACIONES:
        raise ValueError('exportación desconocida')
    lectura = await despachador.recorrer(carga.leer_tabla(columnas, separador, _texto(datos, 'tipo')), cesion)
    if lectura.tabla is None:
        return ExportacionPedida(lectura, None)
    for j in range(len(columnas)):
        procedencias = columnas[j].get('procedencias', {})
        if not isinstance(procedencias, dict):
            raise ValueError('procedencias no válidas')
        lectura.tabla.columnas[j].procedencias = procedencias
    excel = exportacion == archivo_csv.EXPORTACION_EXCEL
    delimitador, separador_csv = ';', '.'
    if excel:
        delimitador = _texto(datos, 'delimitador')
        separador_csv = _separador(datos, 'separador_csv')
    escritura = await despachador.recorrer(
        archivo_csv.escribir_csv(lectura.tabla, sello.SELLO, excel, delimitador, separador_csv), cesion)
    return ExportacionPedida(lectura, escritura)


def presentar_exportar_csv(pedida, datos):
    """El texto del archivo ('' si no se escribió: la página lo baja como
    archivo) y los problemas: los topes de la tabla, las celdas que no son
    números o los avisos de "exportar para Excel"."""
    separador = datos['separador']
    if pedida.escritura is None:
        return {'texto': '', 'problemas': _problemas_de_celdas(pedida.lectura, separador)}
    return {'texto': pedida.escritura.texto,
            'problemas': [catalogo.a_datos(p, separador) for p in pedida.escritura.problemas]}


# ---------------------------------------------------------------------------
# exportar_proyecto y abrir_proyecto
# ---------------------------------------------------------------------------

class ProyectoPedido:
    """Lo que devuelve calcular_exportar_proyecto: la lectura de la tabla de
    la página y el texto del proyecto ('' si la tabla no se pudo leer)."""

    def __init__(self, lectura, texto):
        self.lectura = lectura
        self.texto = texto


async def calcular_exportar_proyecto(datos, cesion):
    """Vuelve a leer la tabla de la página (los valores de las celdas sin
    texto original salen de ahí) y arma el texto del proyecto. Las celdas
    que no son números no impiden guardar: el proyecto guarda el trabajo tal
    como está (a diferencia del CSV)."""
    separador = _separador(datos, 'separador')
    columnas = datos.get('columnas')
    descripcion = _texto(datos, 'descripcion')
    lectura = await despachador.recorrer(carga.leer_tabla(columnas, separador, _texto(datos, 'tipo')), cesion)
    if lectura.tabla is None:
        return ProyectoPedido(lectura, '')
    objeto = await despachador.recorrer(
        proyecto.escribir(columnas, lectura.tabla, separador, sello.SELLO, descripcion), cesion)
    # Solo textos, booleanos, listas y dicts: ningún float pasa por
    # json.dumps. allow_nan=False y ensure_ascii=False, como todo JSON
    # del sitio; sin espacios, para que entre en localStorage.
    texto = json.dumps(objeto, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    return ProyectoPedido(lectura, texto)


def presentar_exportar_proyecto(pedido, datos):
    """El texto del proyecto ('' si no se armó) y los problemas: solo los
    topes de la tabla, que impiden armarlo."""
    if pedido.texto == '':
        return {'texto': '', 'problemas': _problemas_de_celdas(pedido.lectura, datos['separador'])}
    return {'texto': pedido.texto, 'problemas': []}


class _NumeroDelArchivo:
    """Lo que pone el lector en lugar de un número del archivo: el formato
    no usa números (los enteros van como texto), así que es un campo no
    válido, con su ruta."""


def _numero_del_archivo(texto):
    """Para parse_int, parse_float y parse_constant de json.loads: no
    convierte nada (ni NaN ni Infinity)."""
    return _NumeroDelArchivo()


class _ClaveRepetida(Exception):
    """Un objeto del archivo con la misma clave dos veces: json.loads se
    quedaría con la última en silencio."""

    def __init__(self, clave):
        Exception.__init__(self, 'clave repetida')
        self.clave = clave


def _objeto_del_archivo(pares):
    """Para object_pairs_hook de json.loads: el dict, o _ClaveRepetida."""
    objeto = {}
    for clave, valor in pares:
        if clave in objeto:
            raise _ClaveRepetida(clave)
        objeto[clave] = valor
    return objeto


class AperturaPedida:
    """Lo que devuelve calcular_abrir_proyecto: la apertura del motor, las
    columnas de la página armadas con ella y la lectura de esas columnas
    (None si el archivo no se pudo abrir)."""

    def __init__(self, apertura, columnas, lectura):
        self.apertura = apertura
        self.columnas = columnas
        self.lectura = lectura


async def calcular_abrir_proyecto(datos, cesion):
    """Abre un proyecto .json: lo lee con json.loads (sin convertir números,
    sin claves repetidas), lo controla y lo convierte con motor/proyecto.py,
    y vuelve a leer la tabla resultante como cualquier tabla de la página
    (datos.leer_tabla), para dar sus problemas."""
    separador = _separador(datos, 'separador')
    if _es_grande(datos):
        return AperturaPedida(proyecto.AperturaProyecto(archivo_csv.archivo_grande(None), '', '', '', []), [], None)
    texto = _texto(datos, 'texto')
    if len(texto) > proyecto.MAX_CARACTERES_ARCHIVO:
        problema = archivo_csv.archivo_grande(len(texto))
        return AperturaPedida(proyecto.AperturaProyecto(problema, '', '', '', []), [], None)
    # Antes de json.loads: con un anidamiento enorme, Pyodide se cae en vez
    # de lanzar RecursionError (proyecto.MAX_ANIDAMIENTO).
    if await despachador.recorrer(proyecto.demasiado_anidado(texto), cesion):
        problema = proyecto.mal_formado(proyecto.CAUSA_JSON, {})
        return AperturaPedida(proyecto.AperturaProyecto(problema, '', '', '', []), [], None)
    try:
        objeto = json.loads(texto, object_pairs_hook=_objeto_del_archivo, parse_float=_numero_del_archivo,
                            parse_int=_numero_del_archivo, parse_constant=_numero_del_archivo)
    except json.JSONDecodeError as error:
        problema = proyecto.mal_formado(proyecto.CAUSA_JSON, {'linea': error.lineno, 'columna': error.colno})
        return AperturaPedida(proyecto.AperturaProyecto(problema, '', '', '', []), [], None)
    except RuntimeError:
        # RecursionError (un RuntimeError): un anidamiento enorme que no
        # detectó demasiado_anidado (no tendría que pasar; queda por las dudas).
        problema = proyecto.mal_formado(proyecto.CAUSA_JSON, {})
        return AperturaPedida(proyecto.AperturaProyecto(problema, '', '', '', []), [], None)
    except _ClaveRepetida as repetida:
        problema = proyecto.mal_formado(proyecto.CAUSA_CLAVE_REPETIDA,
                                        {'clave': proyecto.recortar_clave(repetida.clave)})
        return AperturaPedida(proyecto.AperturaProyecto(problema, '', '', '', []), [], None)
    apertura = await despachador.recorrer(proyecto.leer(objeto, separador), cesion)
    if apertura.problema is not None:
        return AperturaPedida(apertura, [], None)
    # La tabla se lee como cualquier tabla de la página (cada celda una sola
    # vez, con el separador de la página).
    columnas = [{'nombre': c['nombre'], 'unidad': c['unidad'], 'contador': c['contador'], 'celdas': c['celdas'],
                 'origenes': c['origenes']} for c in apertura.columnas]
    lectura = await despachador.recorrer(carga.leer_tabla(columnas, separador, apertura.tipo), cesion)
    if lectura.tabla is not None:
        # Una celda sin texto original que no es un número: el archivo se cambió.
        problema = proyecto.valor_no_valido(apertura, lectura.tabla)
        if problema is not None:
            apertura.problema = problema
            return AperturaPedida(apertura, [], None)
        # En la página, las celdas sin texto original van con la cadena más
        # corta de ida y vuelta, como las de simular_carga y leer_csv.
        for j in range(len(columnas)):
            for i in range(len(columnas[j]['celdas'])):
                if apertura.columnas[j]['sin_texto'][i]:
                    columnas[j]['celdas'][i] = _texto_de_celda(lectura.tabla.columnas[j].valores[i], separador)
        # Y sus avisos (un subnormal) citan ese texto, no el de 17 cifras del
        # archivo: los mismos que daba la página antes de guardar.
        cambiados = []
        for fila, columna, problema in lectura.problemas:
            if fila > 0 and 'texto' in problema.datos and apertura.columnas[columna - 1]['sin_texto'][fila - 1]:
                problema = _con_datos(problema, {'texto': columnas[columna - 1]['celdas'][fila - 1]})
            cambiados.append((fila, columna, problema))
        lectura.problemas = cambiados
    for j in range(len(columnas)):
        columnas[j]['procedencias'] = apertura.columnas[j]['procedencias']
    return AperturaPedida(apertura, columnas, lectura)


def presentar_abrir_proyecto(pedida, datos):
    """La tabla para la página (por columna: nombre, unidad, contador, los
    textos de las celdas, las filas de las que no son números, orígenes y
    procedencias), la versión del motor que escribió el archivo, su
    descripción y tipo, y los problemas del archivo y de las celdas."""
    separador = datos['separador']
    apertura = pedida.apertura
    salida = {'version': apertura.version, 'descripcion': apertura.descripcion, 'tipo': apertura.tipo,
              'columnas': [], 'problemas': [], 'omitidos': '0'}
    if apertura.problema is not None:
        salida['problemas'].append(catalogo.a_datos(apertura.problema, separador))
        return salida
    lectura = pedida.lectura
    salida['problemas'] = _problemas_de_celdas(lectura, separador)
    salida['omitidos'] = numeros.entero_a_texto(lectura.omitidos)
    if lectura.tabla is None:
        return salida
    for j in range(len(pedida.columnas)):
        columna = pedida.columnas[j]
        leida = lectura.tabla.columnas[j]
        no_numericas = []
        for i in range(leida.cantidad()):
            if leida.valores[i] is None and leida.entradas[i] is not None:
                no_numericas.append(numeros.entero_a_texto(i + 1))
        salida['columnas'].append({'nombre': columna['nombre'], 'unidad': columna['unidad'],
                                   'contador': columna['contador'], 'valores': columna['celdas'],
                                   'no_numericas': no_numericas, 'origenes': columna['origenes'],
                                   'procedencias': columna['procedencias']})
    return salida


# ---------------------------------------------------------------------------
# Lo pegado en la tabla: analizar_pegado y leer_pegado
# ---------------------------------------------------------------------------

async def calcular_analizar_pegado(datos, cesion):
    """Corta lo pegado en filas y campos y sugiere si hay encabezado
    (cediendo cuando toca). Devuelve el AnalisisPegado."""
    _separador(datos, 'separador')
    return await despachador.recorrer(pegado.analizar_pegado(_texto(datos, 'texto')), cesion)


def presentar_analizar_pegado(analisis, datos):
    """El tamaño de lo pegado (filas sin el encabezado sugerido y columnas,
    como texto), el encabezado sugerido, los campos de muestra leídos con
    cada separador decimal (como en analizar_csv) y los problemas. La
    página sugiere su propio separador."""
    separador = datos['separador']
    problemas = []
    if analisis.problema is not None:
        problemas.append(catalogo.a_datos(analisis.problema, separador))
    muestras = []
    for texto in analisis.muestras:
        muestras.append({'texto': texto,
                         'con_coma': _leido_para_mostrar(texto, ',', separador),
                         'con_punto': _leido_para_mostrar(texto, '.', separador)})
    return {'filas': numeros.entero_a_texto(analisis.filas),
            'columnas': numeros.entero_a_texto(analisis.columnas),
            'encabezado': analisis.encabezado, 'muestras': muestras, 'problemas': problemas}


async def calcular_leer_pegado(datos, cesion):
    """Lee lo pegado con el separador decimal confirmado y devuelve la
    LecturaPegado, con los textos en el separador de la página."""
    separador = _separador(datos, 'separador')
    separador_pegado = _separador(datos, 'separador_pegado')
    encabezado = _booleano(datos, 'encabezado')
    generador = pegado.leer_pegado(_texto(datos, 'texto'), separador_pegado, separador, encabezado)
    return await despachador.recorrer(generador, cesion)


def presentar_leer_pegado(lectura, datos):
    """Los nombres (si hubo encabezado), las filas de textos y los
    problemas. La página los escribe desde la celda donde se pegó, y la
    tabla los vuelve a leer con sus controles."""
    problemas = []
    if lectura.problema is not None:
        problemas.append(catalogo.a_datos(lectura.problema, datos['separador']))
    return {'nombres': lectura.nombres, 'filas': lectura.filas, 'problemas': problemas}


# ---------------------------------------------------------------------------
# cambiar_separador
# ---------------------------------------------------------------------------

async def calcular_cambiar_separador(datos, cesion):
    """Pasa al otro separador decimal cada texto de 'textos' (una lista de
    listas de textos: las celdas de cada columna y los campos del
    simulador). Una forma distinta es un error de la página."""
    listas = datos.get('textos')
    if not isinstance(listas, list):
        raise ValueError('faltan los textos')
    for lista in listas:
        if not isinstance(lista, list):
            raise ValueError('los textos van en listas')
        for texto in lista:
            if not isinstance(texto, str):
                raise ValueError('cada texto tiene que ser una cadena')
    return await despachador.recorrer(pegado.cambiar_separador_de_textos(listas), cesion)


def presentar_cambiar_separador(listas, datos):
    """Las listas con los textos cambiados, en el mismo orden, y la lista de
    problemas (siempre vacía: como toda respuesta, la lleva igual)."""
    return {'textos': listas, 'problemas': []}


# ---------------------------------------------------------------------------
# rotulos_de_filas
# ---------------------------------------------------------------------------

async def calcular_rotulos_de_filas(datos, cesion):
    """Los números de fila de la tabla editable, de 1 al tope de filas
    (datos.MAX_FILAS), como texto. La página los pide una vez al
    arrancar y los pone en los encabezados de fila: así cada celda se
    anuncia con su columna y su fila (comprobado: el número
    dibujado con un contador de CSS no llega al árbol de accesibilidad)."""
    return [numeros.entero_a_texto(i) for i in range(1, carga.MAX_FILAS + 1)]


def presentar_rotulos_de_filas(rotulos, datos):
    """Los rótulos, tal como salen de calcular (ya son textos)."""
    return {'rotulos': rotulos, 'problemas': []}


# Registro de las operaciones de este módulo.
despachador.registrar('leer_numero', calcular_leer_numero, presentar_leer_numero)
despachador.registrar('evaluar_expresion', calcular_evaluar_expresion, presentar_evaluar_expresion)
despachador.registrar('simular_carga', calcular_simular_carga, presentar_simular_carga)
despachador.registrar('leer_tabla', calcular_leer_tabla, presentar_leer_tabla)
despachador.registrar('analizar_csv', calcular_analizar_csv, presentar_analizar_csv)
despachador.registrar('leer_csv', calcular_leer_csv, presentar_leer_csv)
despachador.registrar('exportar_csv', calcular_exportar_csv, presentar_exportar_csv)
despachador.registrar('exportar_proyecto', calcular_exportar_proyecto, presentar_exportar_proyecto)
despachador.registrar('abrir_proyecto', calcular_abrir_proyecto, presentar_abrir_proyecto)
despachador.registrar('analizar_pegado', calcular_analizar_pegado, presentar_analizar_pegado)
despachador.registrar('leer_pegado', calcular_leer_pegado, presentar_leer_pegado)
despachador.registrar('cambiar_separador', calcular_cambiar_separador, presentar_cambiar_separador)
despachador.registrar('rotulos_de_filas', calcular_rotulos_de_filas, presentar_rotulos_de_filas)

# Las unidades: cada conector registra su
# operación al importarse ('enl', 'sel', 'interpolacion', 'dif_int' y 'edo').
# Van al final, después de las operaciones de la carga de datos.
from . import unidad_dif_int, unidad_edo, unidad_enl, unidad_interpolacion, unidad_sel  # noqa: E402,F401
