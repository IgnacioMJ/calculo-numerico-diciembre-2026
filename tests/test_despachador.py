# test_despachador.py — Prueba del despachador del worker en la PC.
#
# Qué verifica, con el mismo código que corre en el worker (py/ui/), sin
# navegador: un reloj falso reemplaza a performance.now y una lista junta
# lo que el worker mandaría con postMessage.
#   - anunciar: "listo" con las operaciones registradas;
#   - recibir: pedidos mal formados, de otra versión, de una operación
#     desconocida o mientras hay otro en curso dan "error interno" con su
#     causa, sin arrancar nada;
#   - un pedido válido da su resultado, que cumple el contrato;
#   - Cesion.ceder: manda avance o latido cada intervalo, cede el control y
#     corta con "cancelado" si llegó "cancelar" con ese id (y no con otro);
#   - Cesion.toca: la lectura adaptativa del reloj (cada SALTO_MAXIMO pasos
#     con pasos baratos, en cada paso con pasos lentos, y el cambio entre
#     los dos), con un reloj falso que avanza con los pasos;
#   - MemoryError da "memoria insuficiente" con descartar=True, y
#     cualquier otra excepción da "error interno" con el detalle de
#     diagnostico.py, también si falla presentar;
#   - el pedido en curso siempre se libera.
# La medición en el navegador (latencia de la cancelación, costo de ceder)
# la hace la prueba del worker (tests/navegador/).

import asyncio
import json

import pytest

from motor import resultado as r
from ui import catalogo, contrato, despachador, operaciones, sello  # noqa: F401


class Reloj:
    """Reloj falso: cada llamada avanza 'paso' milisegundos."""

    def __init__(self, paso):
        self.ahora = 0.0
        self.paso = paso

    def __call__(self):
        self.ahora += self.paso
        return self.ahora


def _pedido(tipo, datos, identificador='p1', version=None):
    return json.dumps({'contrato': contrato.CONTRATO if version is None else version, 'sello': sello.SELLO,
                       'id': identificador, 'tipo': tipo, 'datos': datos})


def _leer(texto):
    """Respuesta leída, controlando que cumpla el contrato."""
    mensaje = json.loads(texto)
    assert set(mensaje) == set(contrato.CLAVES)
    assert mensaje['contrato'] == contrato.CONTRATO and mensaje['sello'] == sello.SELLO
    assert contrato.revisar_valores(mensaje['datos'], True) is None
    return mensaje


async def _hasta_el_final(enviados, identificador, maximo=10000):
    """Cede el control hasta que llegue la respuesta final del pedido con
    ese id (o falla)."""
    for _ in range(maximo):
        if any(_leer(texto)['tipo'] in contrato.FINALES and _leer(texto)['id'] == identificador
               for texto in enviados):
            return [_leer(texto) for texto in enviados]
        await asyncio.sleep(0)
    raise AssertionError('no llegó la respuesta final')


def _correr(textos, reloj=None, al_ceder=None):
    """Manda los textos a recibir() dentro de un bucle de asyncio y devuelve
    las respuestas leídas hasta la final del primer pedido. al_ceder(enviados): se llama
    después de mandar el primero, para simular lo que hace la página
    mientras el pedido corre (por ejemplo, mandar "cancelar")."""
    enviados = []
    reloj = reloj if reloj is not None else Reloj(1.0)

    async def principal():
        for texto in textos:
            despachador.recibir(texto, enviados.append, reloj)
        if al_ceder is not None:
            await al_ceder(enviados, reloj)
        return await _hasta_el_final(enviados, json.loads(textos[0])['id'])

    respuestas = asyncio.run(principal())
    assert despachador._en_curso[0] is None
    return respuestas


@pytest.fixture
def operacion_de_prueba():
    """Registra una operación de prueba (y la saca al terminar).
    Devuelve un dict donde cada prueba pone 'calcular' y 'presentar'."""
    partes = {}

    async def calcular(datos, cesion):
        return await partes['calcular'](datos, cesion)

    def presentar(objeto, datos):
        return partes['presentar'](objeto, datos) if 'presentar' in partes else {'valor': objeto}

    despachador.registrar('prueba', calcular, presentar)
    yield partes
    del despachador.OPERACIONES['prueba']


def _pasos(cantidad):
    """Un método del motor de juguete: un generador que da 'cantidad' pasos
    (hechos, total) y devuelve un texto."""
    for k in range(cantidad):
        yield k, cantidad
    return 'terminado'


# ---------------------------------------------------------------------------
# Registro y "listo"
# ---------------------------------------------------------------------------

def test_registrar_rechaza_repetidas_y_reservadas():
    with pytest.raises(ValueError):
        despachador.registrar('leer_numero', None, None)
    with pytest.raises(ValueError):
        despachador.registrar(contrato.CANCELAR, None, None)


def test_anunciar():
    enviados = []
    despachador.anunciar(enviados.append)
    listo = _leer(enviados[0])
    assert listo['tipo'] == contrato.LISTO and listo['id'] == ''
    assert listo['datos']['operaciones'] == sorted(despachador.OPERACIONES)
    assert 'leer_numero' in listo['datos']['operaciones']


# ---------------------------------------------------------------------------
# Pedidos rechazados
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('texto, identificador, causa', [
    ('no es JSON', '', contrato.CAUSA_JSON),
    (_pedido('leer_numero', {'texto': '1', 'separador': ','}, version='0'), 'p1', contrato.CAUSA_VERSION),
    (_pedido('leer_numero', {'texto': 1}), 'p1', contrato.CAUSA_NUMERO),
    (_pedido('no_existe', {}), 'p1', catalogo.CAUSA_OPERACION),
])
def test_pedido_rechazado(texto, identificador, causa):
    enviados = []
    despachador.recibir(texto, enviados.append, Reloj(1.0))
    assert len(enviados) == 1 and despachador._en_curso[0] is None
    respuesta = _leer(enviados[0])
    assert respuesta['tipo'] == contrato.ERROR and respuesta['id'] == identificador
    problema = respuesta['datos']['problemas'][0]
    assert problema['codigo'] == r.ERROR_INTERNO and respuesta['datos']['descartar'] is False


def test_pedido_mientras_hay_otro(operacion_de_prueba):
    """El segundo pedido se rechaza con "ocupado" y el primero termina bien."""
    async def calcular(datos, cesion):
        await despachador.recorrer(_pasos(5), cesion)
        return 'listo'
    operacion_de_prueba['calcular'] = calcular
    respuestas = _correr([_pedido('prueba', {}, 'p1'), _pedido('prueba', {}, 'p2')], Reloj(1000.0))
    ocupado = [m for m in respuestas if m['id'] == 'p2']
    assert len(ocupado) == 1 and ocupado[0]['tipo'] == contrato.ERROR
    assert 'mientras se calculaba otro' in ocupado[0]['datos']['problemas'][0]['mensaje']
    final = [m for m in respuestas if m['id'] == 'p1' and m['tipo'] in contrato.FINALES]
    assert final[0]['tipo'] == contrato.RESULTADO


# ---------------------------------------------------------------------------
# Pedidos que se atienden
# ---------------------------------------------------------------------------

def test_leer_numero_de_punta_a_punta():
    respuestas = _correr([_pedido('leer_numero', {'texto': ' 0,1', 'separador': ','})])
    final = respuestas[-1]
    assert final['tipo'] == contrato.RESULTADO and final['id'] == 'p1'
    assert final['datos']['valor'] == '0,1'
    assert [p['codigo'] for p in final['datos']['problemas']] == [r.BORDES_QUITADOS]


def test_evaluar_expresion_con_motivo():
    respuestas = _correr([_pedido('evaluar_expresion', {'texto': 'ln(x)', 'separador': ',', 'x': '0'})])
    datos = respuestas[-1]['datos']
    assert datos['valor'] == '' and datos['interpretada'] == 'ln(x)'
    assert datos['problemas'][0]['codigo'] == r.FUERA_DEL_DOMINIO
    assert datos['problemas'][0]['mensaje'] == 'Fuera del dominio: logaritmo de un valor no positivo: ln(0,0).'


def test_datos_que_faltan_dan_error_interno():
    """Un pedido sin 'separador' es un error de la página: error interno con
    el detalle de la excepción."""
    respuestas = _correr([_pedido('leer_numero', {'texto': '1'})])
    final = respuestas[-1]
    assert final['tipo'] == contrato.ERROR
    problema = final['datos']['problemas'][0]
    assert problema['codigo'] == r.ERROR_INTERNO and 'ValueError' in problema['detalle']


# ---------------------------------------------------------------------------
# Cesión: avance, latido y cancelación
# ---------------------------------------------------------------------------

def test_avance_cada_intervalo(operacion_de_prueba):
    """Con un reloj que avanza más que el intervalo en cada llamada, cada
    paso cede y manda su avance, con la fracción en la geometría."""
    async def calcular(datos, cesion):
        return await despachador.recorrer(_pasos(4), cesion)
    operacion_de_prueba['calcular'] = calcular
    respuestas = _correr([_pedido('prueba', {})], Reloj(despachador.INTERVALO_MS + 1.0))
    avances = [m['datos'] for m in respuestas if m['tipo'] == contrato.AVANCE]
    assert [(a['hechos'], a['total']) for a in avances] == [('0', '4'), ('1', '4'), ('2', '4'), ('3', '4')]
    assert [a['geometria']['avance'] for a in avances] == [0.0, 0.25, 0.5, 0.75]
    assert respuestas[-1]['datos']['valor'] == 'terminado'


def test_sin_ceder_antes_del_intervalo(operacion_de_prueba):
    """Con un reloj lento no se manda nada hasta el resultado."""
    async def calcular(datos, cesion):
        return await despachador.recorrer(_pasos(50), cesion)
    operacion_de_prueba['calcular'] = calcular
    respuestas = _correr([_pedido('prueba', {})], Reloj(1.0))
    assert [m['tipo'] for m in respuestas] == [contrato.RESULTADO]


def test_latido_sin_total(operacion_de_prueba):
    async def calcular(datos, cesion):
        for _ in range(3):
            await cesion.ceder(0, 0)
        return 'fin'
    operacion_de_prueba['calcular'] = calcular
    respuestas = _correr([_pedido('prueba', {})], Reloj(despachador.INTERVALO_MS))
    assert [m['tipo'] for m in respuestas] == [contrato.LATIDO] * 3 + [contrato.RESULTADO]
    assert respuestas[0]['datos'] == {}


class RelojDePasos:
    """Reloj falso que avanza con los pasos del método (no con las
    lecturas): cada paso suma 'paso_ms'. Cuenta las lecturas."""

    def __init__(self):
        self.ahora = 0.0
        self.lecturas = 0

    def __call__(self):
        self.lecturas += 1
        return self.ahora


def _pasos_con_tiempo(reloj, duraciones):
    """Método de juguete: un paso por duración (en ms), que adelanta el
    reloj. Devuelve los momentos de reloj en que cedió."""
    total = len(duraciones)
    for k in range(total):
        reloj.ahora += duraciones[k]
        yield k, total
    return 'terminado'


def _cesiones(duraciones):
    """Recorre el método de juguete con una cesión real y devuelve
    (momentos de las cesiones, lecturas del reloj)."""
    reloj = RelojDePasos()
    momentos = []
    cesion = despachador.Cesion('p1', lambda texto: momentos.append(reloj.ahora), reloj,
                                despachador.INTERVALO_MS)
    resultado = asyncio.run(despachador.recorrer(_pasos_con_tiempo(reloj, duraciones), cesion))
    assert resultado == 'terminado'
    return momentos, reloj.lecturas


def test_lectura_adaptativa_con_pasos_baratos():
    """Con 200.000 pasos de 2 µs (400 ms), el reloj se lee unas
    pasos/SALTO_MAXIMO veces y la cesión se atrasa menos de 2 ms."""
    momentos, lecturas = _cesiones([0.002] * 200000)
    assert lecturas < 200000 // despachador.SALTO_MAXIMO + 100
    assert len(momentos) == 3
    anterior = 0.0
    for momento in momentos:
        assert despachador.INTERVALO_MS <= momento - anterior < despachador.INTERVALO_MS + 2.0
        anterior = momento


def test_lectura_adaptativa_con_pasos_lentos():
    """Con pasos de 30 ms, el reloj se lee en cada paso y se cede cada 4
    pasos (120 ms)."""
    momentos, lecturas = _cesiones([30.0] * 40)
    assert lecturas >= 40
    assert all(b - a == 120.0 for a, b in zip([0.0] + momentos, momentos))


def test_lectura_adaptativa_cuando_los_pasos_se_vuelven_lentos():
    """Pasos baratos y después lentos (5 ms): la primera lectura después
    del cambio llega a lo sumo SALTO_MAXIMO pasos después, y desde ahí el
    salto vuelve a 1."""
    momentos, _ = _cesiones([0.002] * 100000 + [5.0] * 200)
    huecos = [b - a for a, b in zip([0.0] + momentos, momentos)]
    assert max(huecos) <= despachador.INTERVALO_MS + despachador.SALTO_MAXIMO * 5.0
    # Pasado el cambio, las cesiones vuelven a ir cada 100 ms justos.
    assert huecos[-5:] == [despachador.INTERVALO_MS] * 5


def _cancelar_despues_del_primer_latido(identificador):
    """al_ceder que espera la primera señal de vida y manda "cancelar"."""
    async def al_ceder(enviados, reloj):
        while len(enviados) == 0:
            await asyncio.sleep(0)
        despachador.recibir(_pedido(contrato.CANCELAR, {}, identificador), enviados.append, reloj)
    return al_ceder


def test_cancelar(operacion_de_prueba):
    pasos_dados = []

    async def calcular(datos, cesion):
        for k in range(1000):
            pasos_dados.append(k)
            await cesion.ceder(k, 1000)
        return 'no tendría que llegar'
    operacion_de_prueba['calcular'] = calcular
    respuestas = _correr([_pedido('prueba', {})], Reloj(despachador.INTERVALO_MS),
                         _cancelar_despues_del_primer_latido('p1'))
    assert respuestas[-1]['tipo'] == contrato.CANCELADO and respuestas[-1]['id'] == 'p1'
    # Corta en la cesión siguiente al "cancelar": no recorre los 1000 pasos.
    assert len(pasos_dados) < 5


def test_cancelar_otro_id_no_corta(operacion_de_prueba):
    async def calcular(datos, cesion):
        return await despachador.recorrer(_pasos(20), cesion)
    operacion_de_prueba['calcular'] = calcular
    respuestas = _correr([_pedido('prueba', {})], Reloj(despachador.INTERVALO_MS),
                         _cancelar_despues_del_primer_latido('otro'))
    assert respuestas[-1]['tipo'] == contrato.RESULTADO


def test_cancelar_sin_pedido_en_curso_no_responde():
    enviados = []
    despachador.recibir(_pedido(contrato.CANCELAR, {}), enviados.append, Reloj(1.0))
    assert enviados == []


# ---------------------------------------------------------------------------
# Errores: memoria insuficiente y error interno
# ---------------------------------------------------------------------------

def test_memoria_insuficiente(operacion_de_prueba):
    async def calcular(datos, cesion):
        raise MemoryError()
    operacion_de_prueba['calcular'] = calcular
    final = _correr([_pedido('prueba', {})])[-1]
    assert final['tipo'] == contrato.ERROR and final['datos']['descartar'] is True
    problema = final['datos']['problemas'][0]
    assert problema['codigo'] == r.MEMORIA_INSUFICIENTE and problema['lista'] == r.MOTIVO_CORTE
    assert problema['sugerencia'].startswith('Achicá el problema')


def test_excepcion_da_error_interno_con_detalle(operacion_de_prueba):
    async def calcular(datos, cesion):
        raise ZeroDivisionError('división provocada a propósito')
    operacion_de_prueba['calcular'] = calcular
    final = _correr([_pedido('prueba', {})])[-1]
    assert final['tipo'] == contrato.ERROR and final['datos']['descartar'] is False
    problema = final['datos']['problemas'][0]
    assert problema['codigo'] == r.ERROR_INTERNO
    assert problema['mensaje'] == 'Error interno: el sitio falló al hacer el cálculo.'
    assert 'ZeroDivisionError' in problema['detalle'] and 'provocada a propósito' in problema['detalle']


def test_falla_al_presentar_da_error_interno(operacion_de_prueba):
    """Una respuesta fuera del contrato (un número suelto) no sale: da
    error interno."""
    async def calcular(datos, cesion):
        return 1.5
    operacion_de_prueba['calcular'] = calcular
    final = _correr([_pedido('prueba', {})])[-1]
    assert final['tipo'] == contrato.ERROR
    assert 'fuera del contrato' in final['datos']['problemas'][0]['detalle']


def test_despues_de_un_error_atiende_el_siguiente(operacion_de_prueba):
    async def calcular(datos, cesion):
        raise RuntimeError('falla')
    operacion_de_prueba['calcular'] = calcular
    assert _correr([_pedido('prueba', {})])[-1]['tipo'] == contrato.ERROR
    respuestas = _correr([_pedido('leer_numero', {'texto': '2', 'separador': '.'}, 'p2')])
    assert respuestas[-1]['tipo'] == contrato.RESULTADO and respuestas[-1]['datos']['valor'] == '2.0'


# ---------------------------------------------------------------------------
# Operaciones de la carga de datos (simular_carga y leer_tabla), de punta a punta
# ---------------------------------------------------------------------------

def _parametros_de_carga(**cambios):
    parametros = {'puntos': '3', 't0': '0', 'paso': '1', 'unidad_t': 'min', 'unidad': 'req/s', 'base': '10',
                  'tendencia': 'lineal', 'pendiente': '0,5', 'estacionalidad': False, 'ruido': False,
                  'contador': True, 'picos': [], 'huecos': [{'desde': '1', 'hasta': '1'}], 'reinicios': []}
    parametros.update(cambios)
    return parametros


def test_simular_carga_de_punta_a_punta():
    """La respuesta cumple el contrato (todo texto), con los valores con el
    separador de la página, la celda del hueco vacía, el origen de cada
    valor y el control de celdas vacías con su mensaje."""
    respuestas = _correr([_pedido('simular_carga', {'separador': ',', 'parametros': _parametros_de_carga()})])
    final = respuestas[-1]
    assert final['tipo'] == contrato.RESULTADO
    columnas = final['datos']['columnas']
    assert [c['nombre'] for c in columnas] == ['t', 'valor', 'contador']
    assert columnas[0]['valores'] == ['0,0', '1,0', '2,0'] and columnas[0]['unidad'] == 'min'
    assert columnas[1]['valores'] == ['10,0', '', '11,0'] and columnas[1]['unidad'] == 'req/s'
    assert columnas[2]['valores'] == ['0,0', '', '20,5']
    assert columnas[1]['origenes'] == ['simulado'] * 3
    problemas = final['datos']['problemas']
    assert [p['codigo'] for p in problemas] == [r.CELDAS_VACIAS]
    assert problemas[0]['mensaje'] == 'Celdas vacías o no numéricas: 2 celdas, en fila 2 (valor) y fila 2 (contador).'


def test_simular_carga_con_parametros_no_validos():
    """Cada problema de la lectura vuelve con su campo y su mensaje, y no se
    simula nada."""
    datos = {'separador': '.', 'parametros': _parametros_de_carga(paso='0', base=' 1,5')}
    final = _correr([_pedido('simular_carga', datos)])[-1]
    assert final['tipo'] == contrato.RESULTADO and final['datos']['columnas'] == []
    problemas = [(p['campo'], p['codigo']) for p in final['datos']['problemas']]
    # Con punto decimal, la pendiente "0,5" tampoco es un número.
    assert problemas == [('paso', r.FUERA_DE_RANGO), ('base', r.BORDES_QUITADOS), ('base', r.NUMERO_NO_VALIDO),
                         ('pendiente', r.NUMERO_NO_VALIDO)]


def test_simular_carga_con_opcion_no_valida_es_error_interno():
    """Una opción fuera de la lista cerrada es un error de la página."""
    datos = {'separador': ',', 'parametros': _parametros_de_carga(tendencia='cúbica')}
    final = _correr([_pedido('simular_carga', datos)])[-1]
    assert final['tipo'] == contrato.ERROR
    assert final['datos']['problemas'][0]['codigo'] == r.ERROR_INTERNO


def test_simular_carga_cede_y_manda_avance():
    """Con 10.000 puntos y un reloj que avanza 1 ms por lectura, el
    simulador cede y manda avances con la fracción hecha."""
    datos = {'separador': ',', 'parametros': _parametros_de_carga(puntos='10000', huecos=[])}
    respuestas = _correr([_pedido('simular_carga', datos)], reloj=Reloj(1.0))
    assert respuestas[-1]['tipo'] == contrato.RESULTADO
    assert any(m['tipo'] == contrato.AVANCE for m in respuestas)
    assert len(respuestas[-1]['datos']['columnas'][1]['valores']) == 10000


def test_leer_tabla_de_punta_a_punta():
    """Los problemas de las celdas vuelven con fila y columna como texto, y
    los controles con su mensaje."""
    columnas = [{'nombre': 'x', 'unidad': '', 'contador': False, 'celdas': ['0', '1', '2'],
                 'origenes': ['medido'] * 3},
                {'nombre': 'y', 'unidad': '', 'contador': False, 'celdas': ['1', '2,5', 'a'],
                 'origenes': ['importado'] * 3}]
    datos = {'separador': ',', 'tipo': 'tabla x-y', 'columnas': columnas}
    final = _correr([_pedido('leer_tabla', datos)])[-1]
    assert final['tipo'] == contrato.RESULTADO
    problemas = final['datos']['problemas']
    assert [(p.get('fila'), p.get('columna'), p['codigo']) for p in problemas] == \
        [('3', '2', r.NUMERO_NO_VALIDO), (None, None, r.CELDAS_VACIAS)]
    assert final['datos']['omitidos'] == '0'
    # El proyecto de una tabla chica puede entrar en localStorage.
    assert final['datos']['entra_en_el_navegador'] is True


# ---------------------------------------------------------------------------
# CSV (analizar_csv, leer_csv y exportar_csv), de punta a punta
# ---------------------------------------------------------------------------

def _columnas_de_la_pagina(columnas):
    """Las columnas que mandaría la página al exportar: las de una
    respuesta de simular_carga o leer_csv (textos con su separador), con
    contador en False."""
    return [{'nombre': c['nombre'], 'unidad': c['unidad'], 'contador': False, 'celdas': c['valores'],
             'origenes': c['origenes'], 'procedencias': c['procedencias']} for c in columnas]


def test_simular_exportar_y_volver_a_importar_de_punta_a_punta():
    """El camino completo: simular, exportar (común) con los textos de
    la página y volver a importar da los mismos valores, orígenes y
    procedencias (las respuestas cumplen el contrato: el despachador las
    valida)."""
    parametros = _parametros_de_carga(huecos=[], puntos='4')
    simulada = _correr([_pedido('simular_carga', {'separador': ',', 'parametros': parametros})])[-1]['datos']
    assert simulada['columnas'][1]['procedencias']['simulado']['pendiente'] == '0,5'
    pedido = {'separador': ',', 'tipo': 'serie temporal', 'exportacion': 'común',
              'columnas': _columnas_de_la_pagina(simulada['columnas'])}
    exportada = _correr([_pedido('exportar_csv', pedido, 'p2')])[-1]
    assert exportada['tipo'] == contrato.RESULTADO and exportada['datos']['problemas'] == []
    texto = exportada['datos']['texto']
    assert texto.startswith('simulador de métodos numéricos;1\r\n')
    analizada = _correr([_pedido('analizar_csv', {'separador': ',', 'texto': texto}, 'p3')])[-1]['datos']
    assert (analizada['sitio'], analizada['exportacion'], analizada['delimitador'], analizada['separador_csv']) == \
        (True, 'común', ';', '.')
    assert analizada['muestras'][0] == {'texto': '0', 'con_coma': '0,0', 'con_punto': '0,0'}
    pedido = {'separador': ',', 'texto': texto, 'delimitador': ';', 'separador_csv': '.', 'encabezado': True,
              'tipo': 'tabla x-y', 'codificacion': 'UTF-8'}
    leida = _correr([_pedido('leer_csv', pedido, 'p4')])[-1]['datos']
    assert leida['sitio'] is True and leida['tipo'] == 'serie temporal' and leida['problemas'] == []
    for antes, despues in zip(simulada['columnas'], leida['columnas']):
        for clave in ('nombre', 'unidad', 'valores', 'origenes', 'procedencias'):
            assert antes[clave] == despues[clave], clave


def test_leer_csv_con_celdas_no_numericas_y_exportar_bloqueado():
    pedido = {'separador': ',', 'texto': 'x;y\r\n1;abc\r\n2;3,5\r\n', 'delimitador': ';', 'separador_csv': ',',
              'encabezado': True, 'tipo': 'tabla x-y', 'codificacion': 'Windows-1252'}
    leida = _correr([_pedido('leer_csv', pedido)])[-1]['datos']
    assert leida['sitio'] is False and leida['columnas'][1]['valores'] == ['abc', '3,5']
    assert leida['columnas'][1]['no_numericas'] == ['1']
    # El problema de la celda y el control de la tabla que la marca.
    assert [(p['codigo'], p.get('fila'), p.get('columna')) for p in leida['problemas']] == \
        [(r.NUMERO_NO_VALIDO, '1', '2'), (r.CELDAS_VACIAS, None, None)]
    pedido = {'separador': ',', 'tipo': 'tabla x-y', 'exportacion': 'para Excel', 'delimitador': ';',
              'separador_csv': ',', 'columnas': _columnas_de_la_pagina(leida['columnas'])}
    exportada = _correr([_pedido('exportar_csv', pedido, 'p2')])[-1]['datos']
    assert exportada['texto'] == ''
    assert exportada['problemas'][0]['mensaje'] == \
        'Celdas vacías o no numéricas: 1 celda, en fila 1 (y) no son números.'


def test_archivo_grande_y_csv_mal_formado():
    final = _correr([_pedido('analizar_csv', {'separador': '.', 'grande': True})])[-1]['datos']
    assert final['problemas'][0]['mensaje'] == \
        'Parámetro fuera de rango: el archivo pasa del máximo de 13000000 bytes.'
    pedido = {'separador': '.', 'texto': 'a;b\r\n1;"2\r\n', 'delimitador': ';', 'separador_csv': '.',
              'encabezado': True, 'tipo': 'tabla x-y', 'codificacion': 'UTF-8'}
    final = _correr([_pedido('leer_csv', pedido)])[-1]['datos']
    assert final['columnas'] == []
    assert final['problemas'][0]['mensaje'] == \
        'CSV mal formado: hay comillas que se abren y no se cierran en la fila 2 del archivo, campo 2.'


def test_simular_guardar_y_abrir_el_proyecto_de_punta_a_punta():
    """El proyecto .json por el contrato del worker (las respuestas las
    valida el despachador): simular, guardar con los textos de la página y
    abrir da los mismos textos, orígenes y procedencias."""
    simulada = _correr([_pedido('simular_carga', {'separador': ',', 'parametros': _parametros_de_carga()})])[-1]
    columnas = _columnas_de_la_pagina(simulada['datos']['columnas'])
    pedido = {'separador': ',', 'tipo': 'serie temporal', 'columnas': columnas, 'descripcion': 'de punta a punta'}
    guardado = _correr([_pedido('exportar_proyecto', pedido, 'p2')])[-1]
    assert guardado['tipo'] == contrato.RESULTADO and guardado['datos']['problemas'] == []
    abierto = _correr([_pedido('abrir_proyecto', {'separador': ',', 'texto': guardado['datos']['texto']}, 'p3')])[-1]
    assert abierto['tipo'] == contrato.RESULTADO
    datos = abierto['datos']
    assert datos['descripcion'] == 'de punta a punta' and datos['tipo'] == 'serie temporal'
    assert [c['valores'] for c in datos['columnas']] == [c['celdas'] for c in columnas]
    assert [c['origenes'] for c in datos['columnas']] == [c['origenes'] for c in columnas]
    assert [c['procedencias'] for c in datos['columnas']] == [c['procedencias'] for c in columnas]
    # El hueco: el control de celdas vacías, con su mensaje.
    assert [p['codigo'] for p in datos['problemas']] == [r.CELDAS_VACIAS]
