# test_ejemplos.py — Los escenarios de ejemplo de ejemplos/,
# que arma herramientas/armar_ejemplos.py.
#
# Qué verifica, con lo que dice cada escenario y no con la herramienta:
#   - en ejemplos/ están exactamente los ejemplos de la herramienta, cada
#     uno en UTF-8 sin BOM y sin salto de línea al final;
#   - cada uno se abre sin errores con los dos separadores de la página, con
#     los controles que corresponden a su escenario, y volver a guardarlo da
#     el mismo archivo, byte por byte (es un proyecto del sitio);
#   - las series simuladas son las de su procedencia: simular de nuevo con
#     esos parámetros da los mismos valores (con la tolerancia de las
#     funciones inexactas);
#   - lo que cuenta cada descripción: el hueco de 14:05 a 14:15, el
#     contador (Cₖ = Cₖ₋₁ + tasaₖ₋₁·Δt) que vuelve a 0 en t = 2000 s y la
#     serie fija redondeada a 6 decimales, lejos de los empates.

import asyncio
import math
import os
import struct
import sys
from fractions import Fraction

import pytest

from motor import numeros
from motor import resultado as r
from ui import despachador, operaciones  # noqa: F401 (operaciones registra las operaciones)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA = os.path.join(RAIZ, 'ejemplos')
sys.path.insert(0, os.path.join(RAIZ, 'herramientas'))

import armar_ejemplos  # noqa: E402

# Los controles de cada escenario, según lo que cuenta.
CONTROLES = {
    'trafico-web.json': [],
    'cpu-con-hueco.json': [r.CELDAS_VACIAS],
    'contador-con-reinicio.json': [r.REINICIO_CONTADOR],
    'serie-fija.json': [],
}

# Tolerancia de una serie simulada de nuevo, en múltiplos de u·M (la de los
# casos de la carga de datos).
TOLERANCIA_U = 16
U = Fraction(1, 2 ** 53)


def operar(nombre, pedido):
    operacion = despachador.OPERACIONES[nombre]
    objeto = asyncio.run(operacion.calcular(pedido, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, pedido)


def leer_archivo(nombre):
    with open(os.path.join(CARPETA, nombre), 'rb') as archivo:
        return archivo.read()


def abrir(nombre, separador=','):
    abierto = operar('abrir_proyecto', {'separador': separador, 'texto': leer_archivo(nombre).decode('utf-8')})
    assert abierto['columnas'] != [], abierto['problemas']
    return abierto


def valores(textos, separador=','):
    """El double de cada texto (None en las celdas vacías)."""
    salida = []
    for texto in textos:
        lectura = numeros.leer_numero(texto, separador) if texto != '' else None
        assert lectura is None or lectura.problema is None, texto
        salida.append(None if lectura is None else lectura.valor)
    return salida


def test_estan_los_ejemplos_de_la_herramienta():
    nombres = sorted(n for n in os.listdir(CARPETA) if os.path.isfile(os.path.join(CARPETA, n)))
    assert nombres == sorted(e['archivo'] for e in armar_ejemplos.EJEMPLOS) == sorted(CONTROLES)


@pytest.mark.parametrize('nombre', sorted(CONTROLES))
def test_cada_ejemplo_se_abre_y_vuelve_igual(nombre):
    crudo = leer_archivo(nombre)
    assert not crudo.startswith(b'\xef\xbb\xbf') and not crudo.endswith(b'\n')
    for separador in (',', '.'):
        abierto = abrir(nombre, separador)
        assert [p['codigo'] for p in abierto['problemas']] == CONTROLES[nombre]
        assert 0 < len(abierto['descripcion']) <= 1000 and abierto['tipo'] == 'serie temporal'
    abierto = abrir(nombre)
    de_nuevo = operar('exportar_proyecto', {
        'separador': ',', 'tipo': abierto['tipo'], 'descripcion': abierto['descripcion'],
        'columnas': [{'nombre': c['nombre'], 'unidad': c['unidad'], 'contador': c['contador'],
                      'celdas': c['valores'], 'origenes': c['origenes'], 'procedencias': c['procedencias']}
                     for c in abierto['columnas']]})
    assert de_nuevo['texto'].encode('utf-8') == crudo


@pytest.mark.parametrize('nombre', ['trafico-web.json', 'cpu-con-hueco.json', 'contador-con-reinicio.json'])
def test_las_simuladas_son_las_de_su_procedencia(nombre):
    abierto = abrir(nombre)
    procedencia = abierto['columnas'][1]['procedencias']['simulado']
    for c in abierto['columnas']:
        assert set(c['origenes']) == {'simulado'} and c['procedencias'] == {'simulado': procedencia}
    simulada = operar('simular_carga', {'separador': ',', 'parametros': procedencia})
    assert len(simulada['columnas']) == len(abierto['columnas'])
    for nueva, guardada in zip(simulada['columnas'], abierto['columnas']):
        a, b = valores(nueva['valores']), valores(guardada['valores'])
        assert [x is None for x in a] == [x is None for x in b]
        mayor = max(abs(Fraction(x)) for x in b if x is not None)
        for x, y in zip(a, b):
            if x is not None:
                assert abs(Fraction(x) - Fraction(y)) <= TOLERANCIA_U * U * mayor


def test_cpu_con_el_hueco_de_las_14():
    """De 13:00 a 15:00 cada 5 minutos; vacías justo 14:05, 14:10 y 14:15."""
    t, cpu = [c['valores'] for c in abrir('cpu-con-hueco.json')['columnas']]
    assert valores(t) == [float(780 + 5 * k) for k in range(25)]
    vacias = [t[i] for i in range(len(cpu)) if cpu[i] == '']
    assert valores(vacias) == [845.0, 850.0, 855.0]
    assert all(0 < x < 100 for x in valores(cpu) if x is not None)


def test_contador_que_vuelve_a_cero_en_2000():
    """Cₖ = Cₖ₋₁ + tasaₖ₋₁·10 (en doble, como el simulador) salvo en t = 2000,
    donde vuelve a 0; una hora cada 10 segundos."""
    abierto = abrir('contador-con-reinicio.json')
    t, tasa, contador = [valores(c['valores']) for c in abierto['columnas']]
    assert [c['contador'] for c in abierto['columnas']] == [False, False, True]
    assert t == [float(10 * k) for k in range(361)]
    assert contador[0] == 0.0 and all(x > 0 for x in tasa)
    for k in range(1, 361):
        esperado = 0.0 if t[k] == 2000.0 else contador[k - 1] + tasa[k - 1] * 10.0
        assert struct.pack('>d', contador[k]) == struct.pack('>d', esperado), k


def test_serie_fija_de_4_4():
    """t = 15k e yₖ = 100 + 20·sen(2πk/96) + 0,3k con 6 decimales: cada
    texto es el redondeo del valor de la fórmula (a menos de media
    millonésima) y queda lejos de un empate, así que sale igual en
    cualquier entorno."""
    t, y = [c['valores'] for c in abrir('serie-fija.json')['columnas']]
    assert t == [str(15 * k) for k in range(97)]
    for k in range(97):
        entera, decimales = y[k].split(',')
        assert len(decimales) == 6
        texto = Fraction(int(entera + decimales), 10 ** 6)
        formula = Fraction(100 + 20 * math.sin(2 * math.pi * k / 96) + 0.3 * k)
        diferencia = abs(texto - formula)
        assert diferencia < Fraction(1, 2 * 10 ** 6)
        # Lejos del empate: el valor de la fórmula no está a menos de 10⁻¹²
        # de la mitad entre dos textos de 6 decimales.
        assert Fraction(1, 2 * 10 ** 6) - diferencia > Fraction(1, 10 ** 12)
