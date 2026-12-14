# test_contrato.py — Prueba de esquema del contrato entre la página y el
# worker.
#
# Qué verifica:
#   - que py/ui/contrato.py y js/contrato.js digan lo mismo: versión, tipos
#     de respuesta, claves, causas y largo máximo del id (leídos del texto
#     de js/contrato.js, sin Node);
#   - las muestras compartidas de tests/contrato/muestras.json con la mitad
#     de Python (y con la de JavaScript, corriendo probar_contrato.mjs, si
#     hay Node: en el contenedor de referencia de la CI no hay, y ahí lo
#     corre el job del navegador);
#   - que armar() rechace lo que está fuera del contrato (números fuera de
#     la geometría, enteros, NaN e infinito, tipos desconocidos) y que
#     fraccion_geometrica dé floats en [0, 1].

import json
import math
import os
import re
import shutil
import subprocess

import pytest

from ui import contrato

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(RAIZ, 'js', 'contrato.js')
MUESTRAS = os.path.join(RAIZ, 'tests', 'contrato', 'muestras.json')
PROBAR_JS = os.path.join(RAIZ, 'tests', 'contrato', 'probar_contrato.mjs')


def _texto_js():
    with open(JS, encoding='utf-8') as archivo:
        return archivo.read()


def _constante_js(nombre):
    """Valor de "const NOMBRE = …;" en js/contrato.js: un texto entre
    comillas simples, una lista de textos o un entero."""
    coincidencia = re.search(r'^(?:export )?const ' + nombre + r' = (.+);$', _texto_js(), flags=re.M)
    assert coincidencia, nombre
    escrito = coincidencia.group(1)
    if escrito.startswith('['):
        return re.findall(r"'([^']*)'", escrito)
    if escrito.startswith("'"):
        return escrito[1:-1]
    return int(escrito)


def _muestras():
    with open(MUESTRAS, encoding='utf-8') as archivo:
        return json.load(archivo)


# ---------------------------------------------------------------------------
# Las dos mitades dicen lo mismo
# ---------------------------------------------------------------------------

def test_constantes_iguales_en_python_y_javascript():
    assert _constante_js('CONTRATO') == contrato.CONTRATO
    assert _constante_js('CANCELAR') == contrato.CANCELAR
    assert _constante_js('TIPOS_RESPUESTA') == list(contrato.TIPOS_RESPUESTA)
    assert _constante_js('FINALES') == list(contrato.FINALES)
    assert _constante_js('CLAVES') == list(contrato.CLAVES)
    assert _constante_js('MAX_ID') == contrato.MAX_ID
    assert _constante_js('GEOMETRIA') == contrato.GEOMETRIA


def test_causas_iguales_en_python_y_javascript():
    """Cada CAUSA_ de Python está en JavaScript con el mismo texto; la
    página tiene además la del sello."""
    de_python = {nombre: getattr(contrato, nombre) for nombre in dir(contrato) if nombre.startswith('CAUSA_')}
    for nombre, valor in de_python.items():
        assert _constante_js(nombre) == valor, nombre
    de_js = set(re.findall(r'^export const (CAUSA_\w+) =', _texto_js(), flags=re.M))
    assert de_js == set(de_python) | {'CAUSA_SELLO'}


# ---------------------------------------------------------------------------
# Muestras compartidas
# ---------------------------------------------------------------------------

def _leer_respuesta_python(texto):
    """Lo que la mitad de Python sabe controlar de una respuesta (la misma
    secuencia que leerRespuesta, sin el sello ni el tipo, que controla solo
    la página): JSON, forma, versión y valores."""
    try:
        mensaje = json.loads(texto)
    except ValueError:
        return contrato.CAUSA_JSON
    if not contrato._forma_valida(mensaje):
        return contrato.CAUSA_FORMA
    if mensaje['contrato'] != contrato.CONTRATO:
        return contrato.CAUSA_VERSION
    return contrato.revisar_valores(mensaje['datos'], True)


@pytest.mark.parametrize('muestra', [m for m in _muestras()['respuestas'] if not m.get('solo_pagina')],
                         ids=lambda m: m['nombre'])
def test_respuestas_de_muestra_en_python(muestra):
    assert _leer_respuesta_python(muestra['texto']) == muestra['causa']


@pytest.mark.parametrize('muestra', _muestras()['pedidos'], ids=lambda m: m['nombre'])
def test_pedidos_de_muestra_en_python(muestra):
    """leer_pedido da la causa esperada con el texto que armaría la página."""
    texto = json.dumps({'contrato': contrato.CONTRATO, 'sello': 'prueba', 'id': 'id-de-prueba',
                        'tipo': 'leer_numero', 'datos': muestra['datos']})
    pedido, problema = contrato.leer_pedido(texto)
    if muestra['causa'] is None:
        assert problema is None and pedido['datos'] == muestra['datos']
    else:
        assert pedido is None and problema == ('id-de-prueba', muestra['causa'])


@pytest.mark.skipif(shutil.which('node') is None, reason='sin Node (contenedor de referencia): lo corre el job del navegador')
def test_muestras_en_javascript():
    """js/contrato.js da las mismas causas (corre probar_contrato.mjs), y
    reconoce los avisos de falla de arranque (y ninguna respuesta)."""
    salida = subprocess.run(['node', PROBAR_JS, '--json'], capture_output=True, text=True, encoding='utf-8',
                            cwd=RAIZ, timeout=60)
    resultados = json.loads(salida.stdout)
    distintas = [r for r in resultados if r['esperada'] != r['obtenida']]
    assert distintas == []
    total = len(_muestras()['respuestas']) + len(_muestras()['pedidos'])
    muestras = [r for r in resultados if r['grupo'] != 'avisos de falla de arranque']
    assert len(muestras) == total
    # Los avisos: 7 casos fijos y cada respuesta de las muestras.
    avisos = [r for r in resultados if r['grupo'] == 'avisos de falla de arranque']
    assert len(avisos) == 7 + len(_muestras()['respuestas'])
    assert salida.returncode == 0, salida.stderr


# ---------------------------------------------------------------------------
# leer_pedido y armar
# ---------------------------------------------------------------------------

def _pedido(**cambios):
    mensaje = {'contrato': contrato.CONTRATO, 'sello': 's', 'id': 'p1', 'tipo': 'leer_numero',
               'datos': {'texto': '1'}}
    mensaje.update(cambios)
    return json.dumps(mensaje)


def test_leer_pedido_valido():
    pedido, problema = contrato.leer_pedido(_pedido())
    assert problema is None
    assert pedido['id'] == 'p1' and pedido['datos'] == {'texto': '1'}


@pytest.mark.parametrize('texto, esperado', [
    (None, ('', contrato.CAUSA_FORMA)),
    ('no es json', ('', contrato.CAUSA_JSON)),
    ('[' * 100000, ('', contrato.CAUSA_JSON)),            # anidamiento enorme: RecursionError
    ('{"contrato":"1"}', ('', contrato.CAUSA_FORMA)),
    (_pedido(contrato='0'), ('p1', contrato.CAUSA_VERSION)),
    (_pedido(datos={'x': 1}), ('p1', contrato.CAUSA_NUMERO)),
    (_pedido(datos={'x': True}), None),                    # un booleano no es un número
    (_pedido(datos={'x': float('nan')}), ('p1', contrato.CAUSA_NUMERO)),
    (_pedido(id='a' * 65), ('', contrato.CAUSA_FORMA)),
])
def test_leer_pedido_rechaza(texto, esperado):
    pedido, problema = contrato.leer_pedido(texto)
    assert problema == esperado
    assert (pedido is None) == (esperado is not None)


def test_armar_respuesta_valida_y_su_texto():
    texto = contrato.armar('s', 'p1', contrato.RESULTADO,
                           {'valor': '0,1', 'geometria': {'x': [0.0, 0.1, 1.0]}})
    assert texto == ('{"contrato":"1","sello":"s","id":"p1","tipo":"resultado",'
                     '"datos":{"valor":"0,1","geometria":{"x":[0.0,0.1,1.0]}}}')
    # Los floats de la geometría vuelven con los mismos bits.
    assert json.loads(texto)['datos']['geometria']['x'][1] == 0.1


@pytest.mark.parametrize('tipo, datos', [
    ('otro', {}),
    (contrato.RESULTADO, []),
    (contrato.RESULTADO, {'valor': 1.5}),
    (contrato.RESULTADO, {'geometria': {'x': 1}}),          # entero: la forma es una sola (float)
    (contrato.RESULTADO, {'geometria': {'x': 1.5}}),
    (contrato.RESULTADO, {'geometria': {'x': math.nan}}),
    (contrato.RESULTADO, {'geometria': {'x': math.inf}}),
    (contrato.RESULTADO, {'tabla': {'geometria': 0.5}}),
    (contrato.RESULTADO, {1: 'clave que no es texto'}),
    (contrato.RESULTADO, {'x': ('tupla',)}),
])
def test_armar_rechaza(tipo, datos):
    with pytest.raises(ValueError):
        contrato.armar('s', 'p1', tipo, datos)


def test_armar_admite_booleano_en_la_geometria():
    """Un booleano no es un número (aunque en Python True == 1): se admite
    como en cualquier otra parte de los datos."""
    texto = contrato.armar('s', 'p1', contrato.RESULTADO, {'geometria': {'visible': True}})
    assert json.loads(texto)['datos']['geometria']['visible'] is True


@pytest.mark.parametrize('hechos, total, esperado', [
    (0, 10, 0.0), (10, 10, 1.0), (11, 10, 1.0), (5, 0, 0.0), (-1, 10, 0.0), (1, 4, 0.25),
])
def test_fraccion_geometrica(hechos, total, esperado):
    assert contrato.fraccion_geometrica(hechos, total) == esperado


def test_fraccion_geometrica_redondeo_correcto():
    """1/3 es el double más cercano (a_double), no una división de floats
    que pudiera diferir entre entornos."""
    valor = contrato.fraccion_geometrica(1, 3)
    assert valor == 1 / 3 and isinstance(valor, float)
    # Con enteros grandes, tampoco pasa por float(hechos) / float(total).
    grande = 2 ** 60
    assert contrato.fraccion_geometrica(grande + 1, 3 * grande) == (grande + 1) / (3 * grande)
