# test_prueba_entornos.py — La prueba de entornos corre en CPython y su
# referencia es coherente.
#
# Qué verifica: que prueba_entornos.correr funcione en CPython (es la misma
# que corre el navegador) y que, en CPython, el lector propio dé los bits de
# float() en toda cadena que acepta y las cadenas propias sean las de repr y
# %g, con los casos difíciles incluidos. Así la referencia
# (resultados_cpython.json) no puede traer un error del propio motor.
# El navegador lo corre correr_entornos.mjs (Playwright) y lo compara
# comparar_entornos.py.

import asyncio

import generador_casos
import prueba_entornos


async def _ceder():
    """En CPython no hace falta devolver el control a nadie."""
    return None


def test_correr_en_cpython_es_coherente():
    """Con 3000 cadenas y doubles: el lector propio y las cadenas propias
    coinciden con float(), repr y %g de CPython."""
    informe = asyncio.run(prueba_entornos.correr(3000, _ceder, False, 1))
    lector = informe['lector']
    for propio, nativo in zip(lector['propio'], lector['nativo']):
        if not propio.startswith('E:'):
            assert propio == nativo
    formato = informe['formato']
    assert formato['corta'] == formato['nativo_repr']
    assert formato['g17'] == formato['nativo_g17']
    assert formato['g15'] == formato['nativo_g15']
    assert informe['entorno']['epsilon_potencia'] == 52
    # El intérprete: las expresiones límite de anidamiento, en su lugar
    # (después de las fijas): 50 paréntesis, 50 "sin(" y 50 potencias valen
    # y con 51 no; 25 niveles de −(…) valen y 26 no. Se miran las
    # posiciones, porque otras expresiones fijas también dan "expresión no
    # válida" por otros motivos.
    resultados = informe['interprete']['resultados']
    inicio = len(generador_casos.EXPRESIONES_FIJAS)
    anidamiento = resultados[inicio:inicio + len(generador_casos.expresiones_de_anidamiento())]
    no_valida = 'E:expresión no válida'
    tipos = ['ok' if r.startswith('ok:') else r for r in anidamiento]
    assert tipos == ['ok', 'ok', 'ok', no_valida, no_valida, no_valida, 'ok', no_valida]
