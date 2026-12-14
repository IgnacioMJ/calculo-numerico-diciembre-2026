# test_resultado.py — Pruebas del registro de las listas cerradas
# (motor/resultado.py) y la regla de un caso por ítem.
#
# Qué verifica:
#   - que cada ítem del registro sea único (lista, código, variante) y tenga
#     una fase de 0 a 7;
#   - que los avisos de numeros.py sean exactamente los códigos del registro;
#   - que, para cada fase de FASES_CERRADAS (tests/fases.py), cada ítem de
#     esa fase tenga al menos un caso en tests/casos/*.json (campo "cubre").
#     Los ítems de fases abiertas se informan como pendientes sin fallar.

import json
import os

from motor import numeros
from motor import resultado as r

import fases

# Carpeta de los casos del motor (también los corre el navegador).
CARPETA_CASOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'casos')


def test_registro_sin_repetidos_y_con_fase():
    """Cada ítem es único y su fase está entre 0 y 7."""
    claves = [item.clave() for item in r.REGISTRO]
    assert len(claves) == len(set(claves))
    for item in r.REGISTRO:
        assert item.lista in (r.MOTIVO_CORTE, r.ERROR_VALIDACION, r.NO_CALCULABLE, r.ADVERTENCIA)
        assert 0 <= item.fase <= 7


def test_avisos_de_numeros_con_el_texto_de_2_4():
    """Los avisos y errores de la lectura son los códigos del registro."""
    assert numeros.AVISO_LEIDO_COMO_CERO == r.LEIDO_COMO_CERO
    assert numeros.AVISO_LEIDO_COMO_SUBNORMAL == r.LEIDO_COMO_SUBNORMAL
    assert numeros.AVISO_BORDES == r.BORDES_QUITADOS
    assert numeros.ERROR_NUMERO_NO_VALIDO == r.NUMERO_NO_VALIDO
    assert numeros.ERROR_FUERA_DE_RANGO == r.FUERA_DE_RANGO


def casos_que_cubren():
    """Claves (lista, código, variante) que cubre algún caso de tests/casos/."""
    cubiertas = set()
    if not os.path.isdir(CARPETA_CASOS):
        return cubiertas
    for nombre in sorted(os.listdir(CARPETA_CASOS)):
        if nombre.endswith('.json'):
            with open(os.path.join(CARPETA_CASOS, nombre), encoding='utf-8') as archivo:
                datos = json.load(archivo)
            for caso in datos.get('casos', []):
                for lista, codigo, variante in caso.get('cubre', []):
                    cubiertas.add((lista, codigo, variante))
    return cubiertas


def test_un_caso_por_item_de_las_fases_cerradas():
    """Cada ítem de una fase cerrada tiene al menos un caso."""
    cubiertas = casos_que_cubren()
    faltan = [item.clave() for item in r.REGISTRO
              if item.fase in fases.FASES_CERRADAS and item.clave() not in cubiertas]
    pendientes = [item.clave() for item in r.REGISTRO
                  if item.fase not in fases.FASES_CERRADAS and item.clave() not in cubiertas]
    # Los pendientes se informan (pytest -rP los muestra) sin hacer fallar.
    print('ítems pendientes de fases abiertas:', len(pendientes))
    assert faltan == []
