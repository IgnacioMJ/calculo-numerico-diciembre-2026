# pedidos.py — Atiende un pedido de la prueba de entornos.
#
# Qué hace: recibe el texto JSON de un pedido, corre la prueba que pide y
# devuelve el informe como texto JSON. Lo llama la operación de prueba
# "prueba_entornos" de prueba_worker.py, dentro del worker propio con
# Pyodide, a través del mismo despachador que usa el sitio. Es async:
# 'ceder' (que cede con la cesión del pedido) devuelve el control a
# JavaScript entre tramos.

import json

import ejecutor
import parametros
import prueba_entornos


async def atender(texto, ceder, avisar, modo):
    """Corre el pedido 'texto' (JSON) y devuelve el informe en texto JSON.

    ceder: corrutina que devuelve el control a JavaScript;
    avisar: función que manda el avance de la prueba del límite a la consola;
    modo: 'principal' o 'worker' (se anota en el informe).
    Cualquier excepción se informa como fallo, con su clase y su mensaje."""
    try:
        datos = parametros.leer(json.loads(texto))
        if datos['tipo'] == 'limite':
            informe = prueba_entornos.probar_limite(
                avisar, datos['por_paso'], datos['tope_pasos'])
            informe['entorno'] = prueba_entornos.seccion_entorno()
        elif datos['tipo'] == 'casos':
            # Los casos del motor con el ejecutor mínimo.
            informe = await ejecutor.correr(datos['archivos'], ceder)
            informe['entorno'] = prueba_entornos.seccion_entorno()
        elif datos['tipo'] == 'paridad':
            # Un lote de la paridad de lectura y formato, con su semilla.
            informe = await prueba_entornos.correr_paridad(datos['cantidad'], datos['semilla'], ceder)
        elif datos['tipo'] == 'chica':
            # Prueba chica sin rendimiento: confirma que el intérprete sigue
            # calculando bien (se compara con la referencia como la completa).
            informe = await prueba_entornos.correr(200, ceder, False, 1)
        else:
            informe = await prueba_entornos.correr(
                datos['cantidad'], ceder, datos['rendimiento'] == 1, datos['escala'])
        informe['tipo'] = datos['tipo']
        informe['modo'] = modo
        return json.dumps(informe)
    except Exception as e:
        return json.dumps({'fallo': type(e).__name__, 'detalle': str(e), 'modo': modo})
