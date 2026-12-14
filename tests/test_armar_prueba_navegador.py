# test_armar_prueba_navegador.py — La carpeta de la prueba del navegador
# (herramientas/armar_prueba_navegador.py) tiene todo lo que usa el worker
# de prueba.
#
# Qué verifica:
#   - que cada módulo de tests/navegador/ que se importa en el worker esté
#     en el paquete de prueba (MODULOS_DE_PRUEBA): todos salvo los que
#     corren solo en CPython;
#   - que la carpeta armada tenga el sitio bajo el prefijo, el paquete de
#     prueba con el mismo sello que el del motor, la página de prueba y los
#     casos con su índice (si node_modules/ está instalado).

import json
import os
import sys
import zipfile

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'herramientas'))

import armar_prueba_navegador  # noqa: E402
import armar_sitio  # noqa: E402

NAVEGADOR = os.path.join(RAIZ, 'tests', 'navegador')

# Programas de tests/navegador/ que corren solo en CPython (en la PC o en la CI).
SOLO_CPYTHON = {'comparar_entornos.py', 'referencia_cpython.py', 'resumir_mediciones.py'}


def test_paquete_de_prueba_completo():
    """Todo .py de tests/navegador/ va en el paquete, salvo los de CPython."""
    esperados = {n for n in os.listdir(NAVEGADOR) if n.endswith('.py')} - SOLO_CPYTHON
    assert set(armar_prueba_navegador.MODULOS_DE_PRUEBA) == esperados
    for nombre in armar_prueba_navegador.PAGINA:
        assert os.path.isfile(os.path.join(NAVEGADOR, nombre)), nombre


@pytest.mark.skipif(not os.path.isdir(armar_sitio.PYODIDE), reason='sin node_modules/ (contenedor de referencia)')
def test_carpeta_armada(tmp_path):
    destino = armar_prueba_navegador.armar(str(tmp_path / 'servida'), sello='prueba')
    sitio = os.path.join(destino, armar_prueba_navegador.PREFIJO)
    assert sorted(os.listdir(os.path.join(sitio, 'py'))) == ['motor-prueba.zip', 'prueba-prueba.zip']
    with zipfile.ZipFile(os.path.join(sitio, 'py', 'prueba-prueba.zip')) as paquete:
        assert paquete.namelist() == sorted(armar_prueba_navegador.MODULOS_DE_PRUEBA)
    pruebas = os.path.join(sitio, 'pruebas')
    for nombre in armar_prueba_navegador.PAGINA:
        assert os.path.isfile(os.path.join(pruebas, nombre)), nombre
    with open(os.path.join(pruebas, 'casos', 'indice.json'), encoding='utf-8') as archivo:
        indice = json.load(archivo)
    assert indice == sorted(n for n in os.listdir(os.path.join(RAIZ, 'tests', 'casos')) if n.endswith('.json'))
    assert os.path.isfile(os.path.join(sitio, 'js', 'vendor', 'pyodide', 'pyodide.mjs'))
