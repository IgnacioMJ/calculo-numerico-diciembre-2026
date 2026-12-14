# test_proyecto.py — El proyecto .json (motor/proyecto.py y las
# operaciones exportar_proyecto y abrir_proyecto de ui/operaciones.py).
#
# Qué verifica:
#   - guardar y abrir da los mismos bits, también
#     con −0, el menor subnormal, el mayor double y 0,1, y los textos de las
#     celdas escritas tal como estaban;
#   - abrir con el otro separador decimal cambia la coma por el punto en los
#     textos y da los mismos valores;
#   - volver a guardar lo que se abrió da el mismo archivo, carácter por
#     carácter;
#   - el archivo no tiene ningún número de JSON (ningún float pasa por
#     json.dumps);
#   - cada causa de "proyecto mal formado" y los topes;
#   - la cota del largo del proyecto: nunca pasa del largo
#     del texto que arma exportar_proyecto, corta apenas pasa del tope, y
#     leer_tabla dice si el proyecto puede entrar en localStorage, justo en
#     el límite y un carácter después.
# Los valores esperados salen de los datos de entrada (los mismos doubles) y
# de struct (los bits), no del motor.

import asyncio
import copy
import json
import struct

import pytest

from motor import datos, numeros, proyecto
from motor import resultado as r
from ui import contrato, despachador, operaciones  # noqa: F401 (operaciones registra las operaciones)


def bits(x):
    return struct.pack('>d', x).hex()


def operar(nombre, pedido):
    """Corre una operación del worker con la misma función de calcular y de
    presentar, sin ceder, y controla que la respuesta cumpla el contrato."""
    operacion = despachador.OPERACIONES[nombre]
    objeto = asyncio.run(operacion.calcular(pedido, despachador.cesion_sin_ceder('prueba')))
    salida = operacion.presentar(objeto, pedido)
    assert contrato.revisar_valores(salida, True) is None
    return salida


def columna(nombre, celdas, origenes, unidad='', contador=False, procedencias=None):
    return {'nombre': nombre, 'unidad': unidad, 'contador': contador, 'celdas': celdas,
            'origenes': origenes, 'procedencias': {} if procedencias is None else procedencias}


def guardar(columnas, separador=',', tipo='tabla x-y', descripcion=''):
    salida = operar('exportar_proyecto', {'separador': separador, 'tipo': tipo, 'columnas': columnas,
                                          'descripcion': descripcion})
    assert salida['problemas'] == []
    return salida['texto']


def abrir(texto, separador=','):
    return operar('abrir_proyecto', {'separador': separador, 'texto': texto})


def columnas_de_la_pagina(abierto):
    """Las columnas que mandaría la página para volver a guardar."""
    return [columna(c['nombre'], c['valores'], c['origenes'], c['unidad'], c['contador'], c['procedencias'])
            for c in abierto['columnas']]


def leer_valores(celdas, separador):
    """Los bits de cada celda leída con el separador (None si no es número)."""
    salida = []
    for texto in celdas:
        lectura = numeros.leer_numero(texto, separador)
        salida.append(None if lectura.problema is not None else bits(lectura.valor))
    return salida


# Una tabla con todo: textos escritos con espacios, ceros y un texto que no
# es número; valores simulados difíciles (y un hueco); un estimado.
DIFICILES = [0.1, -0.0, 5e-324, 1.7976931348623157e308, 1e23]
PROCEDENCIA = {'puntos': '5', 'picos': [{'inicio': '1', 'duracion': '2', 'altura': '-3'}], 'ruido': True,
               'huecos': [], 'separador': ','}


def tabla_de_prueba():
    textos_simulados = [numeros.con_separador(numeros.texto_mas_corto(x), ',') for x in DIFICILES]
    textos_simulados[4] = ''   # un hueco
    return [
        columna('x', ['1,50', ' 2 ', '3e0', '0004', '-0'], ['medido'] * 5, unidad='s'),
        columna('y', textos_simulados, ['simulado'] * 5, unidad='req/s', procedencias={'simulado': PROCEDENCIA}),
        columna('z', ['abc', '', '1,25', '2,5', '1,5'], ['medido', 'medido', 'importado', 'estimado', 'estimado'],
                procedencias={'estimado': {'metodo': 'trapecio', 'n': '4'}, 'importado': {'encabezado': True}}),
    ]


# ---------------------------------------------------------------------------
# Ida y vuelta
# ---------------------------------------------------------------------------

def test_guardar_y_abrir_da_los_mismos_bits_y_los_mismos_textos():
    columnas = tabla_de_prueba()
    texto = guardar(columnas, descripcion='prueba')
    abierto = abrir(texto)
    assert abierto['version'] == operaciones.sello.SELLO and abierto['descripcion'] == 'prueba'
    assert abierto['tipo'] == 'tabla x-y'
    for original, vuelta in zip(columnas, abierto['columnas']):
        for clave in ('nombre', 'unidad', 'contador', 'origenes', 'procedencias'):
            assert vuelta[clave] == original[clave], clave
        # Los mismos bits en cada celda (y las mismas celdas no numéricas).
        assert leer_valores(vuelta['valores'], ',') == leer_valores(original['celdas'], ',')
    # Las celdas escritas o importadas vuelven con su texto tal cual.
    assert abierto['columnas'][0]['valores'] == ['1,50', ' 2 ', '3e0', '0004', '-0']
    assert abierto['columnas'][2]['valores'][:3] == ['abc', '', '1,25']
    # Las simuladas, con la cadena más corta y el separador de la página.
    assert abierto['columnas'][1]['valores'] == ['0,1', '-0,0', '5e-324', '1,7976931348623157e+308', '']
    # La celda que no es número se informa, con su fila y columna.
    assert abierto['columnas'][2]['no_numericas'] == ['1']


def test_las_celdas_sin_texto_original_van_con_17_cifras_y_punto():
    objeto = json.loads(guardar(tabla_de_prueba()))
    y = objeto['tabla']['columnas'][1]
    assert y['celdas'] == ['0.10000000000000001', '-0', '4.9406564584124654e-324', '1.7976931348623157e+308', '']
    assert y['sin_texto_original'] == [['1', '4']]
    z = objeto['tabla']['columnas'][2]
    # Los estimados que son números van sin texto original; el importado no.
    assert z['celdas'] == ['abc', '', '1,25', '2.5', '1.5'] and z['sin_texto_original'] == [['4', '5']]
    assert z['origenes'] == [['medido', '1', '2'], ['importado', '3', '3'], ['estimado', '4', '5']]
    assert objeto['separador'] == ',' and objeto['version'] == '1'
    # 17 cifras: leídas con punto, los mismos bits que los valores simulados.
    assert [bits(float(t)) for t in y['celdas'][:4]] == [bits(x) for x in DIFICILES[:4]]


def test_el_archivo_no_tiene_numeros_de_json():
    """Solo textos, booleanos, listas y objetos."""
    texto = guardar(tabla_de_prueba())

    def falla(_):
        raise AssertionError('número en el archivo')
    objeto = json.loads(texto, parse_float=falla, parse_int=falla, parse_constant=falla)
    pila = [objeto]
    while pila:
        valor = pila.pop()
        assert valor is not None
        if isinstance(valor, list):
            pila.extend(valor)
        elif isinstance(valor, dict):
            pila.extend(valor.values())
        else:
            assert isinstance(valor, (str, bool))


def test_volver_a_guardar_lo_abierto_da_el_mismo_archivo():
    texto = guardar(tabla_de_prueba(), descripcion='idempotente')
    abierto = abrir(texto)
    otra_vez = guardar(columnas_de_la_pagina(abierto), descripcion=abierto['descripcion'])
    assert otra_vez == texto


def test_abrir_con_el_otro_separador():
    """Los textos escritos con coma se muestran con punto (y al revés), y
    leídos con el separador de la página dan los mismos bits."""
    columnas = tabla_de_prueba()
    texto = guardar(columnas, separador=',')
    abierto = abrir(texto, separador='.')
    assert abierto['columnas'][0]['valores'] == ['1.50', ' 2 ', '3e0', '0004', '-0']
    assert abierto['columnas'][1]['valores'] == ['0.1', '-0.0', '5e-324', '1.7976931348623157e+308', '']
    for original, vuelta in zip(columnas, abierto['columnas']):
        assert leer_valores(vuelta['valores'], '.') == leer_valores(original['celdas'], ',')
    # Guardado con punto y abierto con coma, vuelven los textos originales.
    de_nuevo = abrir(guardar(columnas_de_la_pagina(abierto), separador='.'), separador=',')
    assert [c['valores'] for c in de_nuevo['columnas']] == [c['valores'] for c in abrir(texto)['columnas']]


def test_cambiar_separador_es_su_propia_inversa_y_no_cambia_el_valor():
    for texto in ['1,5', '1.5', 'a,b.c', '', ',.,.', '1,234.5']:
        assert numeros.cambiar_separador(numeros.cambiar_separador(texto)) == texto
    assert numeros.cambiar_separador('1,234.5') == '1.234,5'


def test_serie_simulada_completa_de_punta_a_punta():
    """Una serie de 1000 puntos con todos los componentes: guardada y
    abierta, los mismos valores, orígenes y procedencias."""
    parametros = {'puntos': '1000', 't0': '0', 'paso': '1', 'unidad_t': 'min', 'unidad': 'req/s', 'base': '50',
                  'tendencia': 'exponencial', 'tasa': '0,0001', 'estacionalidad': True, 'amplitud': '10',
                  'fase': '0', 'ruido': True, 'desvio': '2', 'semilla': '42', 'contador': True,
                  'picos': [{'inicio': '100', 'duracion': '30', 'altura': '40'}],
                  'huecos': [{'desde': '500', 'hasta': '509'}], 'reinicios': ['700']}
    simulada = operar('simular_carga', {'separador': ',', 'parametros': parametros})
    columnas = [columna(c['nombre'], c['valores'], c['origenes'], c['unidad'], c['nombre'] == 'contador',
                        c['procedencias']) for c in simulada['columnas']]
    texto = guardar(columnas, tipo='serie temporal')
    abierto = abrir(texto)
    assert [c['valores'] for c in abierto['columnas']] == [c['celdas'] for c in columnas]
    assert [c['procedencias'] for c in abierto['columnas']] == [c['procedencias'] for c in columnas]
    assert [c['contador'] for c in abierto['columnas']] == [False, False, True]
    # Los controles de la tabla vuelven igual: el hueco y el reinicio.
    assert [p['codigo'] for p in abierto['problemas']] == [r.CELDAS_VACIAS, r.REINICIO_CONTADOR]


def test_una_tabla_vacia_se_guarda_y_se_abre():
    columnas = [columna('x', [], []), columna('y', [], [])]
    abierto = abrir(guardar(columnas))
    assert [c['valores'] for c in abierto['columnas']] == [[], []] and abierto['problemas'] == []


# ---------------------------------------------------------------------------
# Lo que no se guarda (errores de la página) y los topes
# ---------------------------------------------------------------------------

def test_tope_de_columnas_al_guardar():
    columnas = [columna('c' + str(j), ['1'], ['medido']) for j in range(51)]
    salida = operar('exportar_proyecto', {'separador': ',', 'tipo': 'tabla x-y', 'columnas': columnas,
                                          'descripcion': ''})
    assert salida['texto'] == '' and [p['codigo'] for p in salida['problemas']] == [r.FUERA_DE_RANGO]


@pytest.mark.parametrize('cambio', ['procedencia con número', 'procedencia profunda', 'clave con punto',
                                    'detalle que no es objeto', 'descripción larga'])
def test_errores_de_la_pagina_al_guardar(cambio):
    columnas = tabla_de_prueba()
    descripcion = ''
    if cambio == 'procedencia con número':
        columnas[0]['procedencias'] = {'medido': {'n': 3}}
    elif cambio == 'procedencia profunda':
        columnas[0]['procedencias'] = {'medido': {'a': _anidada(9)}}
    elif cambio == 'clave con punto':
        columnas[0]['procedencias'] = {'medido': {'a.b': ''}}
    elif cambio == 'detalle que no es objeto':
        columnas[0]['procedencias'] = {'medido': 'texto'}
    else:
        descripcion = 'x' * (numeros.MAX_CARACTERES + 1)
    tabla = asyncio.run(despachador.recorrer(datos.leer_tabla(columnas, ',', 'tabla x-y'),
                                             despachador.cesion_sin_ceder('prueba'))).tabla
    with pytest.raises(ValueError):
        for _ in proyecto.escribir(columnas, tabla, ',', 'sello', descripcion):
            pass


def test_archivo_grande():
    salida = operar('abrir_proyecto', {'separador': ',', 'grande': True})
    assert [p['codigo'] for p in salida['problemas']] == [r.FUERA_DE_RANGO]
    salida = abrir(' ' * (proyecto.MAX_CARACTERES_ARCHIVO + 1))
    assert [p['codigo'] for p in salida['problemas']] == [r.FUERA_DE_RANGO]
    assert '13000000' in salida['problemas'][0]['mensaje']


def test_topes_de_filas_y_columnas_al_abrir():
    objeto = json.loads(guardar(tabla_de_prueba()))
    objeto['tabla']['columnas'] = [copy.deepcopy(objeto['tabla']['columnas'][0]) for _ in range(51)]
    salida = abrir(json.dumps(objeto, ensure_ascii=False))
    assert [(p['codigo'], 'columnas' in p['mensaje']) for p in salida['problemas']] == [(r.FUERA_DE_RANGO, True)]
    objeto = json.loads(guardar([columna('x', ['1'], ['medido']), columna('y', ['2'], ['medido'])]))
    for c in objeto['tabla']['columnas']:
        c['celdas'] = ['1'] * 10001
        c['origenes'] = [['medido', '1', '10001']]
    salida = abrir(json.dumps(objeto, ensure_ascii=False))
    assert [(p['codigo'], 'filas' in p['mensaje']) for p in salida['problemas']] == [(r.FUERA_DE_RANGO, True)]


# ---------------------------------------------------------------------------
# Proyecto mal formado: cada causa, con su dato
# ---------------------------------------------------------------------------

def _base():
    return json.loads(guardar(tabla_de_prueba()))


def _cambiado(funcion):
    objeto = _base()
    funcion(objeto)
    return json.dumps(objeto, ensure_ascii=False)


def _columna(objeto, j):
    return objeto['tabla']['columnas'][j - 1]


def _anidada(niveles):
    """Un valor de procedencia de 'niveles' niveles: listas de un elemento
    con un texto en el fondo (el texto es el nivel 'niveles')."""
    valor = 'fondo'
    for _ in range(niveles - 1):
        valor = [valor]
    return valor


CASOS_MAL_FORMADOS = [
    # (nombre, texto del archivo, causa, datos esperados)
    ('no es JSON', '{"formato": \n  x}', proyecto.CAUSA_JSON, {'linea': 2, 'columna': 3}),
    ('JSON vacío', '', proyecto.CAUSA_JSON, {'linea': 1, 'columna': 1}),
    # Corchetes que cierran: el JSON es válido, así que "JSON no válido" sin
    # línea ni columna solo puede venir del RecursionError de json.loads.
    ('anidamiento enorme', '[' * 100000 + ']' * 100000, proyecto.CAUSA_JSON, {}),
    ('clave repetida', '{"formato": "a", "formato": "b"}', proyecto.CAUSA_CLAVE_REPETIDA, {'clave': 'formato'}),
    ('una lista', '[]', proyecto.CAUSA_NO_ES_PROYECTO, {}),
    ('otra marca', _cambiado(lambda o: o.update(formato='otro')), proyecto.CAUSA_NO_ES_PROYECTO, {}),
    ('versión 2', _cambiado(lambda o: o.update(version='2')), proyecto.CAUSA_FORMATO, {'formato': '2'}),
    ('versión como número', _cambiado(lambda o: o.update(version=1)), proyecto.CAUSA_CAMPO, {'ruta': 'version'}),
    ('falta una clave', _cambiado(lambda o: o.pop('descripcion')), proyecto.CAUSA_CAMPO, {'ruta': 'descripcion'}),
    ('clave de más', _cambiado(lambda o: o.update(extra='')), proyecto.CAUSA_CAMPO, {'ruta': 'extra'}),
    # Una clave larga va recortada en el mensaje.
    ('clave de más larga', _cambiado(lambda o: o.update({'x' * 300: ''})), proyecto.CAUSA_CAMPO,
     {'ruta': 'x' * 100 + '…'}),
    ('separador', _cambiado(lambda o: o.update(separador=';')), proyecto.CAUSA_CAMPO, {'ruta': 'separador'}),
    ('descripción null', _cambiado(lambda o: o.update(descripcion=None)), proyecto.CAUSA_CAMPO,
     {'ruta': 'descripcion'}),
    ('tipo', _cambiado(lambda o: o['tabla'].update(tipo='matriz')), proyecto.CAUSA_CAMPO, {'ruta': 'tabla.tipo'}),
    ('una columna', _cambiado(lambda o: o['tabla'].update(columnas=o['tabla']['columnas'][:1])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas'}),
    ('celdas de otro largo', _cambiado(lambda o: _columna(o, 2)['celdas'].pop()), proyecto.CAUSA_CAMPO,
     {'ruta': 'tabla.columnas.2.celdas', 'referencia': 'tabla.columnas.1.celdas'}),
    ('contador como texto', _cambiado(lambda o: _columna(o, 1).update(contador='no')), proyecto.CAUSA_CAMPO,
     {'ruta': 'tabla.columnas.1.contador'}),
    ('NaN en una celda', guardar(tabla_de_prueba()).replace('"1,50"', 'NaN', 1), proyecto.CAUSA_CAMPO,
     {'ruta': 'tabla.columnas.1.celdas.1'}),
    ('número en una celda', guardar(tabla_de_prueba()).replace('"1,50"', '1.5', 1), proyecto.CAUSA_CAMPO,
     {'ruta': 'tabla.columnas.1.celdas.1'}),
    ('orígenes con hueco', _cambiado(lambda o: _columna(o, 1).update(origenes=[['medido', '1', '4']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.1.origenes'}),
    ('origen desconocido', _cambiado(lambda o: _columna(o, 1).update(origenes=[['otro', '1', '5']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.1.origenes'}),
    ('tramo con cero', _cambiado(lambda o: _columna(o, 1).update(origenes=[['medido', '01', '5']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.1.origenes'}),
    # Como los escribe el sitio: dos tramos seguidos, de orígenes distintos.
    ('tramos seguidos del mismo origen',
     _cambiado(lambda o: _columna(o, 1).update(origenes=[['medido', '1', '2'], ['medido', '3', '5']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.1.origenes'}),
    ('más tramos que filas', _cambiado(lambda o: _columna(o, 1).update(origenes=[['medido', '1', '5']] * 6)),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.1.origenes'}),
    ('sin texto superpuesto', _cambiado(lambda o: _columna(o, 2).update(sin_texto_original=[['1', '2'], ['2', '4']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.sin_texto_original'}),
    ('sin texto en una medida', _cambiado(lambda o: _columna(o, 1).update(sin_texto_original=[['1', '1']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.1.sin_texto_original'}),
    ('sin texto en dos tramos que se tocan',
     _cambiado(lambda o: _columna(o, 2).update(sin_texto_original=[['1', '2'], ['3', '4']])),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.sin_texto_original'}),
    # Una simulada que es número con el separador del archivo tiene que ir
    # sin texto original (así la escribe el sitio).
    ('simulada con texto', _cambiado(lambda o: (_columna(o, 2)['celdas'].__setitem__(0, '0,5'),
                                                _columna(o, 2).update(sin_texto_original=[['2', '4']]))),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.sin_texto_original'}),
    ('valor que no es número', _cambiado(lambda o: _columna(o, 2)['celdas'].__setitem__(2, '1,5')),
     proyecto.CAUSA_VALOR, {'ruta': 'tabla.columnas.2.celdas.3'}),
    ('procedencia con null', _cambiado(lambda o: _columna(o, 2)['procedencias']['simulado'].update(ruido=None)),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.procedencias.simulado.ruido'}),
    ('procedencia de otro origen', _cambiado(lambda o: _columna(o, 2).update(procedencias={'otro': ''})),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.procedencias.otro'}),
    # Las mismas reglas que el CSV: el detalle es un objeto, y sus valores no
    # pasan de archivo_csv.MAX_PROFUNDIDAD niveles.
    ('detalle que no es objeto', _cambiado(lambda o: _columna(o, 2).update(procedencias={'simulado': 'x'})),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.procedencias.simulado'}),
    ('procedencia demasiado profunda',
     _cambiado(lambda o: _columna(o, 2).update(procedencias={'simulado': {'a': _anidada(9)}})),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.procedencias.simulado.a' + '.1' * 8}),
    ('procedencia con clave larga',
     _cambiado(lambda o: _columna(o, 2).update(procedencias={'simulado': {'y' * 300: 3}})),
     proyecto.CAUSA_CAMPO, {'ruta': 'tabla.columnas.2.procedencias.simulado.' + 'y' * 100 + '…'}),
]


@pytest.mark.parametrize('nombre,texto,causa,extra', CASOS_MAL_FORMADOS, ids=[c[0] for c in CASOS_MAL_FORMADOS])
def test_proyecto_mal_formado(nombre, texto, causa, extra):
    pedido = {'separador': ',', 'texto': texto}
    objeto = asyncio.run(operaciones.calcular_abrir_proyecto(pedido, despachador.cesion_sin_ceder('prueba')))
    problema = objeto.apertura.problema
    assert problema.codigo == r.PROYECTO_MAL_FORMADO
    assert problema.datos == dict({'causa': causa}, **extra)
    # Y el mensaje del catálogo se arma (con su sugerencia).
    salida = operaciones.presentar_abrir_proyecto(objeto, pedido)
    assert salida['columnas'] == [] and len(salida['problemas']) == 1
    assert salida['problemas'][0]['mensaje'].startswith('Proyecto mal formado: ')
    assert salida['problemas'][0]['sugerencia'] != ''


def test_cada_causa_tiene_un_caso():
    causas = {getattr(proyecto, n) for n in dir(proyecto) if n.startswith('CAUSA_')}
    assert causas == {c[2] for c in CASOS_MAL_FORMADOS}


def test_simulada_que_no_es_numero_queda_como_texto():
    """Una celda simulada sin marca cuyo texto no es número con el separador
    del archivo es una celda no numérica, como dice el archivo; volver a
    guardar da el mismo archivo."""
    objeto = _base()
    _columna(objeto, 2)['sin_texto_original'] = [['2', '4']]
    texto = json.dumps(objeto, ensure_ascii=False, separators=(',', ':'))
    abierto = abrir(texto)
    assert abierto['columnas'][1]['valores'][0] == '0.10000000000000001'
    assert abierto['columnas'][1]['no_numericas'] == ['1']
    assert guardar(columnas_de_la_pagina(abierto)) == texto


# ---------------------------------------------------------------------------
# Casos de borde entre el CSV, la página y el proyecto
# ---------------------------------------------------------------------------

def _con_procedencia(detalle):
    columnas = [columna('x', ['1', '2'], ['medido'] * 2), columna('y', ['3', '4'], ['medido'] * 2)]
    columnas[1]['procedencias'] = {'medido': detalle}
    return columnas


def test_procedencias_con_las_mismas_reglas_que_el_csv():
    """Una procedencia que el CSV del sitio acepta, el proyecto también (y
    al revés): la del límite pasa por CSV → página → proyecto → página
    igual; una más profunda, o un detalle que no es un objeto, no se
    exportan en ninguno de los dos (error de la página)."""
    limite = {'a': _anidada(8), 'b': [], 'c': {'d': True}}
    exportado = operar('exportar_csv', {'separador': ',', 'tipo': 'tabla x-y', 'exportacion': 'común',
                                        'columnas': _con_procedencia(limite)})
    leido = operar('leer_csv', {'separador': ',', 'texto': exportado['texto'], 'delimitador': ';',
                                'separador_csv': '.', 'encabezado': True, 'tipo': 'tabla x-y',
                                'codificacion': 'UTF-8'})
    assert leido['columnas'][1]['procedencias'] == {'medido': limite}
    pagina = [columna(c['nombre'], c['valores'], c['origenes'], c['unidad'], False, c['procedencias'])
              for c in leido['columnas']]
    abierto = abrir(guardar(pagina))
    assert abierto['columnas'][1]['procedencias'] == {'medido': limite}
    for detalle in ({'a': _anidada(9)}, 'texto'):
        with pytest.raises(ValueError):
            operar('exportar_csv', {'separador': ',', 'tipo': 'tabla x-y', 'exportacion': 'común',
                                    'columnas': _con_procedencia(detalle)})
        with pytest.raises(ValueError):
            operar('exportar_proyecto', {'separador': ',', 'tipo': 'tabla x-y', 'descripcion': '',
                                         'columnas': _con_procedencia(detalle)})


def test_los_avisos_citan_el_texto_de_la_pagina():
    """Abrir da los mismos problemas, con los mismos mensajes, que la página
    antes de guardar: el subnormal simulado cita "5e-324", no el texto de 17
    cifras del archivo."""
    columnas = [columna('x', ['1', '2', '3'], ['medido'] * 3),
                columna('y', ['5e-324', '1', ' 2,5 '], ['simulado', 'simulado', 'medido'])]
    antes = operar('leer_tabla', {'separador': ',', 'tipo': 'tabla x-y', 'columnas': columnas})['problemas']
    assert [p['codigo'] for p in antes] == [r.LEIDO_COMO_SUBNORMAL, r.BORDES_QUITADOS]
    for separador in (',', '.'):
        texto = guardar(columnas, separador=separador)
        abierto = abrir(texto, separador=separador)
        assert abierto['problemas'] == operar('leer_tabla', {
            'separador': separador, 'tipo': 'tabla x-y',
            'columnas': columnas_de_la_pagina(abierto)})['problemas']
    assert abrir(guardar(columnas))['problemas'] == antes


def test_csv_con_el_otro_separador_no_convierte_un_texto_en_numero():
    """Un CSV con punto decimal y la celda "1,5" (que con punto no es un
    número) en una página con coma: la celda queda como "1.5", que tampoco
    es un número en la página, y su problema es el que daría la página.
    Guardar el proyecto y abrirlo no la convierte en 1,5."""
    leido = operar('leer_csv', {'separador': ',', 'texto': 'x;y\r\n1;1,5\r\n2;2.5\r\n', 'delimitador': ';',
                                'separador_csv': '.', 'encabezado': True, 'tipo': 'tabla x-y',
                                'codificacion': 'UTF-8'})
    y = leido['columnas'][1]
    assert y['valores'] == ['1.5', '2,5'] and y['no_numericas'] == ['1']
    pagina = [columna(c['nombre'], c['valores'], c['origenes'], c['unidad'], False, c['procedencias'])
              for c in leido['columnas']]
    en_la_pagina = operar('leer_tabla', {'separador': ',', 'tipo': 'tabla x-y', 'columnas': pagina})['problemas']
    de_las_celdas = [p for p in leido['problemas'] if 'fila' in p]
    assert de_las_celdas == [p for p in en_la_pagina if 'fila' in p]
    assert de_las_celdas[0]['codigo'] == r.NUMERO_NO_VALIDO and '"." en la posición 2' in de_las_celdas[0]['mensaje']
    abierto = abrir(guardar(pagina))
    assert abierto['columnas'][1]['valores'] == ['1.5', '2,5'] and abierto['columnas'][1]['no_numericas'] == ['1']


def test_el_problema_con_el_otro_separador_es_el_del_texto_cambiado():
    """operaciones._con_el_otro_separador da, para cada texto, exactamente
    el problema (con todos sus datos) que da leer el texto con la coma y el
    punto intercambiados con el otro separador."""
    import random
    generador = random.Random(3)
    alfabeto = '0123456789,.eE+- \t_xa'
    textos = ['1,5', '1.234,5', ' 1,5 ', '1,,5', ',', '.', '1e', '-,5', '5e-324', '1,5e-400']
    textos += [''.join(generador.choice(alfabeto) for _ in range(generador.randint(1, 8))) for _ in range(20000)]
    for texto in textos:
        for separador, otro in ((',', '.'), ('.', ',')):
            original = numeros.leer_numero(texto, separador)
            cambiado = numeros.leer_numero(numeros.cambiar_separador(texto), otro)
            if original.problema is not None:
                assert operaciones._con_el_otro_separador(original.problema).datos == cambiado.problema.datos
            assert [operaciones._con_el_otro_separador(a).datos for a in original.avisos] == \
                [a.datos for a in cambiado.avisos]


def test_procedencias_enormes_ceden():
    """Una procedencia con 50.000 valores: leer entrega pasos mientras la
    revisa (cada proyecto.PASO_PROCEDENCIAS valores), así el despachador
    puede ceder."""
    objeto = json.loads(guardar([columna('x', ['1'], ['medido']), columna('y', ['2'], ['medido'])]))
    _columna(objeto, 2)['procedencias'] = {'medido': {'lista': ['v'] * 50000}}
    lector = proyecto.leer(objeto, ',')
    pasos = 0
    while True:
        try:
            next(lector)
        except StopIteration as fin:
            apertura = fin.value
            break
        pasos += 1
    assert apertura.problema is None and pasos >= 50000 // proyecto.PASO_PROCEDENCIAS



# ---------------------------------------------------------------------------
# Anidamiento antes de json.loads (en Pyodide, uno enorme lo hace caer)
# ---------------------------------------------------------------------------

def _anidado(texto):
    generador = proyecto.demasiado_anidado(texto)
    while True:
        try:
            next(generador)
        except StopIteration as fin:
            return fin.value


def _anidamiento_de_referencia(texto):
    """El mayor anidamiento que abre un lector de JSON que avanza carácter
    por carácter hasta el primero que no puede ir fuera de un texto (la
    referencia lenta, en Python, de demasiado_anidado)."""
    mayor = 0
    abiertos = 0
    en_texto = False
    escape = False
    for caracter in texto:
        if en_texto:
            if escape:
                escape = False
            elif caracter == chr(92):
                escape = True
            elif caracter == '"':
                en_texto = False
        elif caracter == '"':
            en_texto = True
        elif caracter in '[{':
            abiertos += 1
            mayor = max(mayor, abiertos)
        elif caracter in ']}':
            abiertos -= 1
        elif caracter not in proyecto.FUERA_DE_TEXTOS:
            break
    return mayor


def test_anidamiento_exacto_con_json_validos():
    """Con un JSON válido, demasiado_anidado dice True justo cuando hay más
    de MAX_ANIDAMIENTO niveles: listas, objetos, mezclados, y textos con
    corchetes, comillas y barras escapadas (que no cuentan)."""
    tope = proyecto.MAX_ANIDAMIENTO
    for d in range(1, tope + 9):
        for texto in ['[' * d + ']' * d,
                      '{"a":' * d + '1' + '}' * d,
                      '[{"x":' * (d // 2) + '[' * (d % 2) + '"[[\\"[\\\\"' + ']' * (d % 2) + '}]' * (d // 2),
                      '[' * d + '"]]]]", "{{{{"' + ']' * d]:
            json.loads(texto)
            assert _anidamiento_de_referencia(texto) == d
            assert _anidado(texto) == (d > tope), (d, texto[:60])
    # Abiertos sin cerrar (un archivo cortado) y un proyecto real.
    assert _anidado('[' * (tope + 1)) and not _anidado('[' * tope)
    assert not _anidado(guardar(tabla_de_prueba()))


def test_anidamiento_nunca_cuenta_de_menos():
    """Con textos al azar (JSON válidos o no), si el lector de referencia
    llega a abrir más de MAX_ANIDAMIENTO niveles, demasiado_anidado dice
    True: nunca deja pasar a json.loads un texto demasiado anidado."""
    import random
    generador = random.Random(11)
    alfabeto = '[[[[]]]]{{}}""\\,:1 ax'
    tope = proyecto.MAX_ANIDAMIENTO
    profundos = 0
    for _ in range(3000):
        largo = generador.randint(1, 200)
        texto = ''.join(generador.choice(alfabeto) for _ in range(largo))
        if generador.random() < 0.5:
            texto = '[' * generador.randint(0, 2 * tope) + texto
        referencia = _anidamiento_de_referencia(texto)
        if referencia > tope:
            profundos += 1
            assert _anidado(texto), texto
    assert profundos > 100


# ---------------------------------------------------------------------------
# La marca de contador en el CSV y en el proyecto
# ---------------------------------------------------------------------------

def test_la_marca_de_contador_pasa_por_el_csv_y_el_proyecto():
    """El simulador marca su columna de contador; la marca pasa por
    proyecto → página → CSV → página → proyecto sin perderse, el control
    de "posible reinicio" corre al leer el CSV sin volver a marcarla, y el
    proyecto del final es el mismo texto que el del principio."""
    parametros = {'puntos': '40', 't0': '0', 'paso': '10', 'unidad_t': 's', 'unidad': 'req/s', 'base': '50',
                  'tendencia': 'ninguna', 'estacionalidad': False, 'ruido': False, 'contador': True,
                  'reinicios': ['200'], 'picos': [], 'huecos': []}
    simulada = operar('simular_carga', {'separador': ',', 'parametros': parametros})
    assert [c['contador'] for c in simulada['columnas']] == [False, False, True]
    pagina = [columna(c['nombre'], c['valores'], c['origenes'], c['unidad'], c['contador'], c['procedencias'])
              for c in simulada['columnas']]
    primero = guardar(pagina, tipo='serie temporal')
    abierto = abrir(primero)
    assert [c['contador'] for c in abierto['columnas']] == [False, False, True]
    exportado = operar('exportar_csv', {'separador': ',', 'tipo': 'serie temporal', 'exportacion': 'común',
                                        'columnas': columnas_de_la_pagina(abierto)})
    assert exportado['texto'].count('contador;3') == 1
    leido = operar('leer_csv', {'separador': ',', 'texto': exportado['texto'], 'delimitador': ';',
                                'separador_csv': '.', 'encabezado': True, 'tipo': 'tabla x-y',
                                'codificacion': 'UTF-8'})
    assert [c['contador'] for c in leido['columnas']] == [False, False, True]
    assert r.REINICIO_CONTADOR in [p['codigo'] for p in leido['problemas']]
    otra_vez = [columna(c['nombre'], c['valores'], c['origenes'], c['unidad'], c['contador'], c['procedencias'])
                for c in leido['columnas']]
    assert guardar(otra_vez, tipo='serie temporal') == primero


# ---------------------------------------------------------------------------
# La cota del largo del proyecto
# ---------------------------------------------------------------------------

def correr(generador):
    """Corre un generador del motor hasta el final: (pasos, lo que devuelve)."""
    pasos = 0
    while True:
        try:
            next(generador)
        except StopIteration as fin:
            return pasos, fin.value
        pasos += 1


# Textos de celdas que json.dumps escapa o que ocupan más en UTF-16.
TEXTOS_RAROS = ['', ' ', 'abc', '"', '\\', 'a"b\\c', '\n', '\t', '\u0001', 'ñandú', '€', '😀', '1,5', '-0',
                '1e-300', '0,1', 'x' * 200]
ORIGENES = ['medido', 'importado', 'simulado', 'estimado']


def test_la_cota_nunca_pasa_del_largo_del_proyecto():
    """En 300 tablas al azar (con orígenes sin texto original, textos que se
    escapan, caracteres fuera del plano básico y huecos), la cota no pasa
    del largo del texto del proyecto, ni contado en caracteres de Python ni
    en unidades de UTF-16 (como cuenta localStorage)."""
    import random
    azar = random.Random(20261210)
    for _ in range(300):
        filas = azar.randint(0, 30)
        columnas = []
        for j in range(azar.randint(2, 6)):
            celdas = []
            origenes = []
            for _ in range(filas):
                origen = azar.choice(ORIGENES)
                origenes.append(origen)
                if origen in ('simulado', 'estimado') and azar.random() < 0.7:
                    # Un valor simulado o estimado: su texto más corto en la página.
                    x = azar.choice([0.1, -0.0, 5e-324, 1.7976931348623157e308, 1e23, azar.uniform(-1e6, 1e6)])
                    celdas.append(numeros.con_separador(numeros.texto_mas_corto(x), ','))
                else:
                    celdas.append(azar.choice(TEXTOS_RAROS))
            columnas.append(columna('c' + str(j), celdas, origenes))
        texto = guardar(columnas)
        pasos, cota = correr(proyecto.cota_del_largo(columnas, filas, 10 ** 12))
        assert pasos == filas
        assert cota <= len(texto)
        assert cota <= len(texto.encode('utf-16-le')) // 2
        # Con solo celdas con texto, la cota cuenta cada celda exacta.
        if all(o in ('medido', 'importado') for c in columnas for o in c['origenes']):
            assert cota == sum(len(t) + 3 for c in columnas for t in c['celdas'])


def test_la_cota_corta_apenas_pasa_del_tope():
    """Con un tope chico, deja de contar en la primera fila que lo pasa."""
    # 20 caracteres por fila: dos celdas de 7, con sus comillas y su coma.
    columnas = [columna('x', ['abcdefg'] * 100, ['medido'] * 100),
                columna('y', ['abcdefg'] * 100, ['importado'] * 100)]
    pasos, cota = correr(proyecto.cota_del_largo(columnas, 100, 95))
    assert (pasos, cota) == (4, 100)
    pasos, cota = correr(proyecto.cota_del_largo(columnas, 100, 2000))
    assert (pasos, cota) == (100, 2000)


def test_leer_tabla_dice_si_el_proyecto_puede_entrar_en_el_navegador():
    """Con 8192 filas de dos celdas de 317 caracteres, la cota es justo el
    tope (5.242.880 = 8192 × 2 × 320): puede entrar. Con un carácter más en
    una celda, no. Una tabla chica entra, y una que no se puede leer (topes)
    no dice que no."""
    assert proyecto.MAX_CARACTERES_NAVEGADOR == 8192 * 2 * 320
    pedido = {'separador': ',', 'tipo': 'tabla x-y'}
    justas = ['a' * 317] * 8192
    justa = operar('leer_tabla', dict(pedido, columnas=[columna('x', justas, ['medido'] * 8192),
                                                         columna('y', justas, ['importado'] * 8192)]))
    assert justa['entra_en_el_navegador'] is True
    pasadas = justas[:8191] + ['a' * 318]
    pasada = operar('leer_tabla', dict(pedido, columnas=[columna('x', justas, ['medido'] * 8192),
                                                          columna('y', pasadas, ['importado'] * 8192)]))
    assert pasada['entra_en_el_navegador'] is False
    # Si la celda larga es simulada, su texto no cuenta: entra.
    simulada = operar('leer_tabla', dict(pedido, columnas=[
        columna('x', justas, ['medido'] * 8192), columna('y', pasadas, ['medido'] * 8191 + ['simulado'])]))
    assert simulada['entra_en_el_navegador'] is True
    chica = operar('leer_tabla', dict(pedido, columnas=tabla_de_prueba()))
    assert chica['entra_en_el_navegador'] is True
    demasiadas = [columna('c' + str(j), ['1'], ['medido']) for j in range(datos.MAX_COLUMNAS + 1)]
    con_topes = operar('leer_tabla', dict(pedido, columnas=demasiadas))
    assert con_topes['entra_en_el_navegador'] is True
    assert [p["codigo"] for p in con_topes["problemas"]] == [r.FUERA_DE_RANGO]
