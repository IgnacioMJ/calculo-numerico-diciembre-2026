# ejecutor.py — Ejecutor mínimo de los casos del motor.
#
# Qué hace: corre los casos de tests/casos/*.json y devuelve, para cada uno,
# lo que dio el motor (valores en hexadecimal, errores, motivos y avisos) y
# si la cuenta usó alguna operación inexacta (contador de inexactas.py).
# No compara nada: la comparación la hacen tests/test_casos.py (contra el
# "esperado" de cada caso, en CPython) y comparar_entornos.py (contra la
# corrida de CPython, en el navegador).
#
# Cada caso corre por el único despachador del sitio (py/ui/despachador.py):
# con la misma función de calcular que usa el worker, desde
# los textos del usuario ("entradas" del caso, que son los "datos" del
# pedido). Lo único propio de acá es cómo se escribe la salida: en
# hexadecimal y con los códigos de motor/resultado.py, en vez de los textos
# de la página.
# Es Python sin pytest ni recursión, y devuelve el control a JavaScript entre
# casos con 'ceder'.
#
# Operaciones de números y expresiones:
#   leer_numero:       entradas texto (o partes), separador;
#   evaluar_expresion: entradas texto (o partes), separador, x (texto).
# "partes" es una lista de [texto, veces]: el texto del caso es cada texto
# repetido esas veces, en orden (para las cadenas de más de 1000 caracteres).
# Operaciones de la carga de datos (las entradas son los datos del pedido, tal cual):
#   simular_carga:     separador y parametros;
#   leer_tabla:        separador, tipo y columnas;
#   analizar_csv, leer_csv, exportar_csv, exportar_proyecto y
#   abrir_proyecto: los datos de py/ui/operaciones.py.
# Casos "por el despachador": con "por_el_despachador": true, el caso
# corre por despachador.responder, el mismo camino que un pedido de la
# página, y su salida es la respuesta final (tipo, problemas y descartar).
# Así se cubren "error interno" y "memoria insuficiente", que arma el
# despachador con las excepciones. Además de las operaciones del sitio,
# estos casos pueden usar las que los provocan a propósito (PROVOCADAS),
# que solo existen acá: el sitio no las tiene.
# Sus salidas traen las columnas como listas de patrones hexadecimales (o
# null en una celda vacía). Si la cuenta usó funciones inexactas, las
# columnas se comparan con la tolerancia que declara el caso
# ("tolerancia_columnas_u", en u·M), que la salida
# repite para que la comparación del navegador la use.

import json

from motor import inexactas
from motor.ieee754 import double_de_hex, hex_de
from ui import despachador, operaciones, sello  # noqa: F401 (operaciones registra las operaciones)


def texto_de_entradas(entradas):
    """El texto del caso: 'texto' tal cual, o 'partes' concatenadas."""
    if 'texto' in entradas:
        return entradas['texto']
    trozos = []
    for texto, veces in entradas['partes']:
        # Cada trozo se repite con un bucle (sin multiplicar cadenas por
        # enteros, que el motor no necesita y así queda explícito).
        for _ in range(veces):
            trozos.append(texto)
    return ''.join(trozos)


def datos_del_pedido(entradas):
    """Los datos del pedido que mandaría la página: las entradas del caso,
    con 'partes' ya unidas en 'texto' (si el caso tiene texto)."""
    datos = {}
    for clave, valor in entradas.items():
        if clave != 'partes':
            datos[clave] = valor
    if 'texto' in entradas or 'partes' in entradas:
        datos['texto'] = texto_de_entradas(entradas)
    return datos


def hex_o_nada(x):
    """Patrón hexadecimal de x, o None si x es None."""
    return None if x is None else hex_de(x)


def codigos(problemas):
    """Los códigos de una lista de Problemas."""
    return [problema.codigo for problema in problemas]


def salida_leer_numero(lectura):
    """Salida de leer_numero: valor, error y avisos de la lectura."""
    return {'valor': hex_o_nada(lectura.valor), 'error': lectura.error, 'avisos': codigos(lectura.avisos)}


def salida_evaluar_expresion(pedida):
    """Salida de evaluar_expresion: el error del análisis o de x, o el valor,
    el motivo y las advertencias de la evaluación."""
    if pedida.problema is not None:
        return {'error': pedida.problema.codigo, 'valor': None, 'motivo': None, 'advertencias': []}
    evaluacion = pedida.evaluacion
    advertencias = codigos(pedida.expresion.advertencias)
    for codigo in codigos(evaluacion.advertencias):
        advertencias.append(codigo)
    return {'error': None, 'valor': hex_o_nada(evaluacion.valor), 'motivo': evaluacion.motivo,
            'advertencias': advertencias}


def causa_o_nada(problema):
    """La causa, el parámetro o el componente de un problema, si lo tiene
    (los de la carga de datos), o ''."""
    for clave in ('causa', 'componente'):
        if clave in problema.datos:
            return problema.datos[clave]
    return ''


def columnas_en_hex(tabla):
    """[[nombre, [patrón o None, ...]], ...] de las columnas de una Tabla."""
    if tabla is None:
        return []
    return [[c.nombre, [hex_o_nada(v) for v in c.valores]] for c in tabla.columnas]


def salida_simular_carga(pedida):
    """Salida de simular_carga: los problemas de la lectura de parámetros
    ([campo, código, causa]), el motivo del corte del simulador ([código,
    variante, causa o componente, campo], o None), los controles y las
    columnas."""
    problemas = [[campo, p.codigo, causa_o_nada(p)] for campo, p in pedida.problemas]
    motivo = None
    columnas = []
    if pedida.simulacion is not None:
        if pedida.simulacion.problema is not None:
            p = pedida.simulacion.problema
            motivo = [p.codigo, p.variante, causa_o_nada(p), pedida.simulacion.campo]
        columnas = columnas_en_hex(pedida.simulacion.tabla)
    return {'problemas': problemas, 'motivo': motivo, 'controles': codigos(pedida.controles),
            'columnas': columnas}


def salida_leer_tabla(revision):
    """Salida de leer_tabla (una RevisionDeTabla de ui/operaciones.py): los
    problemas de las celdas ([fila, columna, código, causa]), cuántos se
    omitieron, los controles y las columnas. Si el proyecto puede entrar en
    localStorage no va: en los casos siempre entra."""
    lectura = revision.lectura
    problemas = [[fila, columna, p.codigo, causa_o_nada(p)] for fila, columna, p in lectura.problemas]
    return {'problemas': problemas, 'omitidos': lectura.omitidos, 'controles': codigos(lectura.controles),
            'columnas': columnas_en_hex(lectura.tabla)}


def salida_analizar_csv(analisis):
    """Salida de analizar_csv: las sugerencias, las muestras y el problema."""
    return {'sitio': analisis.sitio, 'exportacion': analisis.excel, 'delimitador': analisis.delimitador,
            'separador': analisis.separador, 'encabezado': analisis.encabezado, 'muestras': analisis.muestras,
            'problemas': codigos([analisis.problema] if analisis.problema is not None else [])}


def salida_leer_csv(lectura_csv):
    """Salida de leer_csv: los problemas del archivo ([código, causa]), los
    de las celdas ([fila, columna, código, causa]), los omitidos, los
    controles, si es del sitio, el tipo, las columnas y los orígenes."""
    salida = {'problemas': [[p.codigo, causa_o_nada(p)] for p in lectura_csv.problemas], 'sitio': lectura_csv.sitio,
              'tipo': lectura_csv.tipo, 'celdas': [], 'omitidos': 0, 'controles': [], 'columnas': [],
              'origenes': []}
    lectura = lectura_csv.lectura
    if lectura is not None:
        salida['celdas'] = [[fila, columna, p.codigo, causa_o_nada(p)] for fila, columna, p in lectura.problemas]
        salida['omitidos'] = lectura.omitidos
        salida['controles'] = codigos(lectura.controles)
        salida['columnas'] = columnas_en_hex(lectura.tabla)
        if lectura.tabla is not None:
            salida['origenes'] = [c.origenes for c in lectura.tabla.columnas]
    return salida


def salida_exportar_csv(pedida):
    """Salida de exportar_csv: el texto del archivo (con el sello del motor
    cambiado por <sello>, que depende de cómo se armó el motor) y los
    problemas ([código, causa, celdas])."""
    if pedida.escritura is None:
        return {'texto': '', 'problemas': [[p.codigo, causa_o_nada(p), []] for _, _, p in pedida.lectura.problemas]}
    return {'texto': pedida.escritura.texto.replace(sello.SELLO, '<sello>'),
            'problemas': [[p.codigo, causa_o_nada(p), p.datos.get('celdas', [])] for p in pedida.escritura.problemas]}


def salida_exportar_proyecto(pedido):
    """Salida de exportar_proyecto: el texto del proyecto (con el sello del
    motor cambiado por <sello>) y los problemas de la tabla ([fila, columna,
    código, causa]), que solo aparecen si no se pudo armar."""
    problemas = []
    if pedido.texto == '':
        problemas = [[fila, columna, p.codigo, causa_o_nada(p)] for fila, columna, p in pedido.lectura.problemas]
    return {'texto': pedido.texto.replace(sello.SELLO, '<sello>'), 'problemas': problemas}


def salida_abrir_proyecto(pedida):
    """Salida de abrir_proyecto: el problema del archivo ([código, causa]),
    los de las celdas, los omitidos, los controles, el tipo, la
    descripción, los textos de la página, las columnas (en hexadecimal) y
    los orígenes."""
    apertura = pedida.apertura
    salida = {'problemas': [], 'celdas': [], 'omitidos': 0, 'controles': [], 'tipo': apertura.tipo,
              'descripcion': apertura.descripcion, 'textos': [], 'columnas': [], 'origenes': []}
    if apertura.problema is not None:
        salida['problemas'] = [[apertura.problema.codigo, causa_o_nada(apertura.problema)]]
        return salida
    lectura = pedida.lectura
    salida['celdas'] = [[fila, columna, p.codigo, causa_o_nada(p)] for fila, columna, p in lectura.problemas]
    salida['omitidos'] = lectura.omitidos
    salida['controles'] = codigos(lectura.controles)
    salida['textos'] = [c['celdas'] for c in pedida.columnas]
    salida['columnas'] = columnas_en_hex(lectura.tabla)
    salida['origenes'] = [c['origenes'] for c in pedida.columnas]
    return salida


# Tolerancia de las columnas calculadas con funciones inexactas: la declara
# cada caso como un múltiplo de u·M, con u = 2**-53 y M el mayor |valor| de
# esa columna en la referencia. Los casos de la carga de datos usan 16. La
# prueba del navegador informa la mayor diferencia medida, en u·M.
_U = 2.0 ** -53


def diferencia_de_columnas(a, b):
    """La mayor diferencia entre las columnas a y b (listas [nombre,
    [patrón o None]]) en unidades de u·M (M: el mayor |valor| de la columna
    de b), o None si no tienen la misma forma (nombres, largos y celdas
    vacías en los mismos lugares)."""
    if len(a) != len(b):
        return None
    mayor = 0.0
    for (nombre_a, valores_a), (nombre_b, valores_b) in zip(a, b):
        if nombre_a != nombre_b or len(valores_a) != len(valores_b):
            return None
        m = 0.0
        for v in valores_b:
            if v is not None:
                m = max(m, abs(double_de_hex(v)))
        for va, vb in zip(valores_a, valores_b):
            if (va is None) != (vb is None):
                return None
            if va is None or va == vb:
                continue
            diferencia = abs(double_de_hex(va) - double_de_hex(vb))
            # Con M = 0 (toda la columna en 0), cualquier diferencia es infinita.
            mayor = max(mayor, diferencia / (_U * m) if m > 0.0 else float('inf'))
    return mayor


def columnas_cercanas(a, b, tolerancia_u):
    """True si las columnas tienen la misma forma y difieren a lo sumo en
    tolerancia_u·u·M (ver arriba)."""
    diferencia = diferencia_de_columnas(a, b)
    return diferencia is not None and diferencia <= tolerancia_u


def salida_analizar_pegado(analisis):
    """Salida de analizar_pegado: el encabezado sugerido, el tamaño (con
    nombres distintos de "columnas", que en los casos son las de una tabla), las
    muestras y el problema ([código, causa o parámetro])."""
    problemas = []
    if analisis.problema is not None:
        problemas.append([analisis.problema.codigo, parametro_o_causa(analisis.problema)])
    return {'encabezado': analisis.encabezado, 'cantidad_filas': analisis.filas,
            'cantidad_columnas': analisis.columnas,
            'muestras': analisis.muestras, 'problemas': problemas}


def salida_leer_pegado(lectura):
    """Salida de leer_pegado: los nombres, las filas de textos y el problema
    ([código, causa o parámetro])."""
    problemas = []
    if lectura.problema is not None:
        problemas.append([lectura.problema.codigo, parametro_o_causa(lectura.problema)])
    return {'nombres': lectura.nombres, 'filas': lectura.filas, 'problemas': problemas}


def salida_cambiar_separador(listas):
    """Salida de cambiar_separador: las listas de textos cambiadas."""
    return {'textos': listas}


def parametro_o_causa(problema):
    """El parámetro de un "parámetro fuera de rango" (filas, columnas,
    archivo) o, si no tiene, la causa."""
    if 'parametro' in problema.datos:
        return problema.datos['parametro']
    return causa_o_nada(problema)


def salida_respuesta(texto):
    """Salida de un caso por el despachador: el tipo de la respuesta final
    y, si es un error, sus problemas ([código, variante]), si la página
    tiene que descartar el worker y la clase de la excepción con la que
    empieza el detalle ('' si no tiene: depende del entorno solo la traza,
    que no se compara)."""
    mensaje = json.loads(texto)
    salida = {'tipo': mensaje['tipo']}
    if mensaje['tipo'] == 'error':
        datos = mensaje['datos']
        salida['problemas'] = [[p['codigo'], p['variante']] for p in datos['problemas']]
        salida['descartar'] = datos['descartar']
        salida['excepciones'] = [p['detalle'].split(':')[0] for p in datos['problemas']]
    return salida


async def _calcular_error_a_proposito(datos, cesion):
    """Una división por cero de enteros, a propósito: el despachador la
    informa como "error interno"."""
    return 1 // (len(datos) - len(datos))


async def _calcular_memoria_a_proposito(datos, cesion):
    """Lanza MemoryError, a propósito, sin reservar memoria: el despachador
    lo informa como "memoria insuficiente". Agotar la memoria de
    verdad dejaría al worker de los casos inservible; eso lo mide la prueba
    del worker (provocar_memoria, en tests/navegador/prueba_worker.py)."""
    raise MemoryError()


def _presentar_nada(objeto, datos):
    return {}


# Operaciones que solo existen para los casos por el despachador.
PROVOCADAS = {
    'provocar_error_interno': despachador.Operacion(_calcular_error_a_proposito, _presentar_nada),
    'provocar_memoria_insuficiente': despachador.Operacion(_calcular_memoria_a_proposito, _presentar_nada),
}


def operaciones_del_caso():
    """Las operaciones del sitio más las provocadas (un dict nuevo: el del
    despachador no cambia)."""
    operaciones = {}
    for nombre in sorted(list(despachador.OPERACIONES.keys())):
        operaciones[nombre] = despachador.OPERACIONES[nombre]
    for nombre in sorted(list(PROVOCADAS.keys())):
        operaciones[nombre] = PROVOCADAS[nombre]
    return operaciones


# Cómo se escribe la salida de cada operación: nombre → función.
SALIDAS = {
    'leer_numero': salida_leer_numero,
    'evaluar_expresion': salida_evaluar_expresion,
    'simular_carga': salida_simular_carga,
    'leer_tabla': salida_leer_tabla,
    'analizar_csv': salida_analizar_csv,
    'leer_csv': salida_leer_csv,
    'exportar_csv': salida_exportar_csv,
    'exportar_proyecto': salida_exportar_proyecto,
    'abrir_proyecto': salida_abrir_proyecto,
    'analizar_pegado': salida_analizar_pegado,
    'leer_pegado': salida_leer_pegado,
    'cambiar_separador': salida_cambiar_separador,
}

# Operaciones que conoce el ejecutor: las del despachador que tienen salida.
OPERACIONES = [nombre for nombre in sorted(list(SALIDAS.keys())) if nombre in despachador.OPERACIONES]


async def ejecutar_caso(caso):
    """Corre un caso y devuelve su salida, con 'inexacta' (True si el
    contador de inexactas.py avanzó durante la cuenta: los campos exactos
    se comparan bit a bit). Una excepción se informa como fallo."""
    antes = inexactas.contador()
    if caso.get('por_el_despachador', False):
        pedido = {'id': caso['nombre'], 'tipo': caso['operacion'], 'datos': datos_del_pedido(caso['entradas'])}
        texto = await despachador.responder(operaciones_del_caso(), pedido,
                                            despachador.cesion_sin_ceder(caso['nombre']))
        salida = salida_respuesta(texto)
        salida['inexacta'] = inexactas.contador() != antes
        return salida
    try:
        operacion = despachador.OPERACIONES[caso['operacion']]
        objeto = await operacion.calcular(datos_del_pedido(caso['entradas']),
                                          despachador.cesion_sin_ceder(caso['nombre']))
        salida = SALIDAS[caso['operacion']](objeto)
    except Exception as excepcion:
        # Un error del entorno o del motor no debe cortar la corrida: queda
        # anotado en el caso, y la comparación lo marca como distinto.
        salida = {'fallo': type(excepcion).__name__, 'detalle': repr_seguro(excepcion)}
    salida['inexacta'] = inexactas.contador() != antes
    # La tolerancia que declara el caso, para la comparación del navegador.
    if 'tolerancia_columnas_u' in caso:
        salida['tolerancia_columnas_u'] = caso['tolerancia_columnas_u']
    return salida


def repr_seguro(excepcion):
    """Mensaje de una excepción (los argumentos de texto, unidos)."""
    partes = []
    for argumento in excepcion.args:
        if isinstance(argumento, str):
            partes.append(argumento)
    return '; '.join(partes)


async def correr(archivos, ceder):
    """Corre los casos de varios archivos.

    archivos: diccionario nombre → texto JSON del archivo de casos;
    ceder: corrutina que devuelve el control a JavaScript (entre casos).
    Devuelve: {'archivos': {nombre: {'casos': [{'nombre', 'salida'}…]}}}."""
    informe = {'archivos': {}}
    # Los nombres se recorren ordenados (una lista, no el orden del dict).
    nombres = sorted(list(archivos.keys()))
    for nombre in nombres:
        datos = json.loads(archivos[nombre])
        salidas = []
        for caso in datos['casos']:
            salidas.append({'nombre': caso['nombre'], 'salida': await ejecutar_caso(caso)})
            await ceder()
        informe['archivos'][nombre] = {'casos': salidas}
    return informe
