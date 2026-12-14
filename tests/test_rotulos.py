# test_rotulos.py — La operación rotulos_de_filas.
#
# Qué verifica: devuelve los números de fila de la tabla editable, de '1' al
# tope de filas, como texto y en orden, y la respuesta cumple el
# contrato (solo textos). Lo esperado se arma acá con str(), no con el motor.

import asyncio

from motor import datos
from ui import contrato, despachador, operaciones  # noqa: F401 (operaciones registra las operaciones)


def test_rotulos_de_filas_de_1_al_tope():
    operacion = despachador.OPERACIONES['rotulos_de_filas']
    objeto = asyncio.run(operacion.calcular({}, despachador.cesion_sin_ceder('prueba')))
    salida = operacion.presentar(objeto, {})
    assert contrato.revisar_valores(salida, True) is None
    assert salida['problemas'] == []
    assert salida['rotulos'] == [str(i) for i in range(1, datos.MAX_FILAS + 1)]
