# diagnostico.py — Detalle de un "error interno" para reportarlo.
#
# Qué hace: recibe una excepción que no es del cálculo (TypeError, NameError,
# AttributeError…: un error de programación del sitio) y arma el texto que
# se muestra para reportarla: la clase, los argumentos y la traza.
# Es el único archivo de py/ui exceptuado de la prueba con ast de la lista
# permitida: usa traceback, str y repr, que solo sirven acá. Nunca
# recibe números del cálculo, solo excepciones, así que lo que pasa a texto
# con repr no es un resultado.
# Hay una sola rama: la de CPython (Pyodide), con el módulo traceback.
# Tiene su propia prueba (tests/test_despachador.py).

import traceback

# Largo máximo del detalle: la traza de un error de programación entra de
# sobra; el tope evita mandar a la página un texto enorme si los argumentos
# de la excepción traen, por ejemplo, un pedido entero.
MAX_DETALLE = 4000


def detalle(excepcion):
    """Texto con la clase, los argumentos y la traza de 'excepcion'."""
    try:
        partes = [type(excepcion).__name__ + ': ' + str(excepcion)]
        partes.append(''.join(traceback.format_exception(type(excepcion), excepcion,
                                                         excepcion.__traceback__)))
        texto = '\n'.join(partes)
    except Exception:
        # Si armar el detalle falla, queda al menos la clase.
        texto = 'excepción sin detalle'
    if len(texto) > MAX_DETALLE:
        texto = texto[:MAX_DETALLE] + '…'
    return texto
