# parametros.py — Lectura de los parámetros de un pedido de la prueba de entornos.
#
# Qué hace: pasa el dict de un pedido (valores de texto, tal como llegan de
# la dirección de la página a través de JavaScript) a un dict con enteros.
# Es código de prueba (tests/navegador/), compatible con MicroPython.

from motor import numeros

# Valores por defecto: 100.000 cadenas y doubles, escala 1 de los
# núcleos, con medición de rendimiento, y para la prueba del límite de
# memoria 1.000.000 de floats por paso y como máximo 400 pasos.
POR_DEFECTO = {'cantidad': 100000, 'escala': 1, 'rendimiento': 1,
               'por_paso': 1000000, 'tope_pasos': 400, 'semilla': 5000}

# Tipos de pedido: la prueba completa, la del límite de memoria, una prueba
# chica para ver si el intérprete sigue andando después del límite, o un
# lote de la paridad de lectura y formato (con su semilla).
TIPOS = ['completa', 'limite', 'chica', 'paridad', 'casos']


def leer(datos):
    """Devuelve los parámetros del pedido (enteros) y su tipo, con los
    valores por defecto para los que falten o no sean enteros válidos."""
    salida = {}
    for clave in ['cantidad', 'escala', 'rendimiento', 'por_paso', 'tope_pasos', 'semilla']:
        salida[clave] = POR_DEFECTO[clave]
        if clave in datos:
            lectura = numeros.leer_entero(datos[clave])
            if lectura.error is None:
                salida[clave] = lectura.valor
    salida['tipo'] = 'completa'
    if 'tipo' in datos and datos['tipo'] in TIPOS:
        salida['tipo'] = datos['tipo']
    # Los casos del motor llegan como nombre de archivo → texto JSON.
    salida['archivos'] = {}
    if salida['tipo'] == 'casos' and isinstance(datos.get('archivos'), dict):
        for nombre in sorted(list(datos['archivos'].keys())):
            if isinstance(datos['archivos'][nombre], str):
                salida['archivos'][nombre] = datos['archivos'][nombre]
    return salida
