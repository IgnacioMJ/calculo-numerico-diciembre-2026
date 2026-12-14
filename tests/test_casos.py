# test_casos.py — Corre los casos de tests/casos/*.json en CPython con el
# ejecutor del navegador (tests/navegador/ejecutor.py) y los compara con el
# "esperado" de cada caso.
#
# Qué verifica:
#   - que los nombres de los casos sean únicos y cada "cubre" nombre un ítem
#     que existe en el registro de motor/resultado.py;
#   - que cada campo del "esperado" coincida exactamente con la salida: los
#     valores en hexadecimal (bit a bit), los errores, los motivos y las
#     listas de avisos y advertencias. Si la cuenta usó operaciones
#     inexactas, un valor esperado se acepta a 1 ulp (los de fase0.json son
#     exactos; los motivos se exigen siempre iguales), y las columnas de
#     una serie, con la tolerancia que declara el caso;
#   - que cada caso con columnas declare si es inexacto (el campo
#     "inexacta" del esperado, que se compara con el contador de
#     inexactas.py: falla en los dos sentidos) y que declare tolerancia si
#     y solo si es inexacto.
# Es el mismo ejecutor que corre en el navegador, así que esta prueba también
# confirma que funciona en CPython.

import asyncio
import json
import os

import pytest

import ejecutor
from motor import resultado as r
from motor.ieee754 import distancia_ulp, double_de_hex

CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'casos')


def archivos_de_casos():
    """Diccionario nombre → texto de cada archivo de casos."""
    salida = {}
    for nombre in sorted(os.listdir(CARPETA)):
        if nombre.endswith('.json'):
            with open(os.path.join(CARPETA, nombre), encoding='utf-8') as archivo:
                salida[nombre] = archivo.read()
    return salida


async def _ceder():
    """En CPython no hace falta devolver el control."""
    return None


def test_nombres_unicos_y_cubre_valido():
    """Nombres únicos en todos los archivos; cada "cubre" es un ítem del registro."""
    claves = {item.clave() for item in r.REGISTRO}
    vistos = set()
    for nombre, texto in archivos_de_casos().items():
        datos = json.loads(texto)
        assert datos['descripcion']
        for caso in datos['casos']:
            assert caso['nombre'] not in vistos, caso['nombre']
            vistos.add(caso['nombre'])
            assert caso['descripcion']
            # Las operaciones que provocan errores a propósito solo van en
            # los casos por el despachador.
            if caso.get('por_el_despachador', False):
                assert caso['operacion'] in ejecutor.OPERACIONES or caso['operacion'] in ejecutor.PROVOCADAS
            else:
                assert caso['operacion'] in ejecutor.OPERACIONES
            for lista, codigo, variante in caso['cubre']:
                assert (lista, codigo, variante) in claves, (caso['nombre'], codigo)


def casos_con_salida():
    """(archivo, caso, salida) de todos los casos, corridos una vez."""
    archivos = archivos_de_casos()
    informe = asyncio.run(ejecutor.correr(archivos, _ceder))
    salida = []
    for nombre, texto in archivos.items():
        casos = json.loads(texto)['casos']
        for caso, resultado in zip(casos, informe['archivos'][nombre]['casos']):
            salida.append(pytest.param(caso, resultado['salida'], id=caso['nombre']))
    return salida


@pytest.mark.parametrize('caso, salida', casos_con_salida())
def test_caso(caso, salida):
    """Cada campo esperado coincide con la salida del motor."""
    assert 'fallo' not in salida, salida
    for campo, esperado in caso['esperado'].items():
        obtenido = salida[campo]
        if campo == 'valor' and esperado is not None and obtenido is not None and salida['inexacta']:
            # Con operaciones inexactas, el valor puede diferir en 1 ulp.
            assert distancia_ulp(double_de_hex(obtenido), double_de_hex(esperado)) <= 1, campo
        elif campo == 'columnas' and salida['inexacta'] and len(esperado) > 0:
            # Una serie con funciones inexactas: con la tolerancia del caso.
            assert ejecutor.columnas_cercanas(obtenido, esperado, caso['tolerancia_columnas_u']), \
                (campo, obtenido, esperado)
        else:
            assert obtenido == esperado, (campo, obtenido, esperado)


def test_casos_con_columnas_declaran_si_son_inexactos():
    """Un caso con columnas dice en su esperado si usa funciones inexactas, y
    declara una tolerancia si y solo si las usa y tiene valores que comparar.
    Que lo declarado sea cierto lo controla test_caso, que
    compara "inexacta" con el contador de inexactas.py."""
    for texto in archivos_de_casos().values():
        for caso in json.loads(texto)['casos']:
            if 'columnas' not in caso['esperado']:
                continue
            assert 'inexacta' in caso['esperado'], caso['nombre']
            con_valores = len(caso['esperado']['columnas']) > 0
            declarada = 'tolerancia_columnas_u' in caso
            assert declarada == (caso['esperado']['inexacta'] and con_valores), caso['nombre']
