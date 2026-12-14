# armar_prueba_navegador.py — Arma la carpeta que se sirve para las pruebas
# en el navegador.
#
# Qué hace: arma, en una carpeta fuera del repositorio,
#   repositorio/                 <- el sitio, armado por armar_sitio.py (con
#                                   Pyodide en js/vendor/ y el paquete del
#                                   motor py/motor-<sello>.zip)
#   repositorio/py/prueba-<sello>.zip
#                                <- los módulos de prueba de tests/navegador/
#                                   (la prueba de entornos, el
#                                   ejecutor de casos y prueba_worker.py, que
#                                   registra las operaciones de medición)
#   repositorio/pruebas/         <- la página de prueba (worker.html y
#                                   worker.js), su worker (worker-prueba.js)
#                                   y los casos de tests/casos/ con su índice
# El servidor de la prueba (correr_entornos.mjs) sirve la carpeta con el
# sitio bajo el prefijo /repositorio/, como GitHub Pages, sin las cabeceras
# COOP/COEP: así una ruta absoluta se nota. El worker de la prueba
# arranca exactamente como el del sitio (js/worker-arranque.js) y además
# baja el paquete de prueba. Nada de esto se publica.
#
# Uso: python -I -X utf8 herramientas/armar_prueba_navegador.py <carpeta_destino> [sello]
# La carpeta de destino se borra y se vuelve a crear; tiene que estar fuera
# del repositorio y no tener nada más que lo que deja este programa
# (revisar_destino). El sello, por defecto, sale de git (armar_sitio).

import json
import os
import shutil
import sys

# Raíz del repositorio: la carpeta padre de herramientas/.
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'herramientas'))

import armar_sitio  # noqa: E402

# Prefijo bajo el que se sirve el sitio (como en GitHub Pages).
PREFIJO = 'repositorio'

# Módulos de tests/navegador/ que van en el paquete de prueba (los que
# importa el worker; los demás corren solo en CPython).
MODULOS_DE_PRUEBA = ['ejecutor.py', 'generador_casos.py', 'parametros.py', 'pedidos.py',
                     'prueba_entornos.py', 'prueba_worker.py']

# Archivos de la página de prueba.
PAGINA = ['worker.html', 'worker.js', 'worker-prueba.js', 'worker-mudo.js']

# Lo que deja este programa en la carpeta de destino (una carpeta que solo
# tiene esto se puede borrar y volver a armar).
CONTENIDO = {PREFIJO}


def _normalizada(ruta):
    """La ruta absoluta, sin enlaces y con las mayúsculas de Windows
    unificadas, para comparar rutas sin que importe cómo se escribieron."""
    return os.path.normcase(os.path.realpath(os.path.abspath(ruta)))


def _contiene(padre, hija):
    """True si 'hija' es 'padre' o está dentro de ella (rutas normalizadas).
    En unidades distintas, commonpath falla: entonces no la contiene."""
    try:
        return os.path.commonpath([padre, hija]) == padre
    except ValueError:
        return False


def revisar_destino(destino):
    """Controla que se pueda borrar 'destino' y devuelve su ruta absoluta:
    tiene que estar fuera del repositorio, no contenerlo, no ser la raíz de
    una unidad y no existir, estar vacía o tener solo lo que deja este
    programa. Si no, SystemExit sin borrar nada (un borrado equivocado no
    tiene vuelta)."""
    absoluta = os.path.abspath(destino)
    normal = _normalizada(destino)
    raiz = _normalizada(RAIZ)
    if _contiene(raiz, normal):
        raise SystemExit('la carpeta de destino tiene que estar fuera del repositorio: ' + absoluta)
    if _contiene(normal, raiz):
        raise SystemExit('la carpeta de destino no puede contener el repositorio: ' + absoluta)
    if os.path.dirname(normal) == normal:
        raise SystemExit('la carpeta de destino no puede ser la raíz de una unidad: ' + absoluta)
    if os.path.isdir(absoluta):
        ajenos = sorted(set(os.listdir(absoluta)) - CONTENIDO)
        if ajenos:
            raise SystemExit('la carpeta de destino tiene archivos que no son de la prueba ('
                             + ', '.join(ajenos[:5]) + '): ' + absoluta)
    elif os.path.exists(absoluta):
        raise SystemExit('la carpeta de destino es un archivo: ' + absoluta)
    return absoluta


def armar(destino, sello=None):
    """Arma la carpeta servida en 'destino' (si revisar_destino lo permite).
    Devuelve la ruta de destino."""
    destino = revisar_destino(destino)
    if os.path.exists(destino):
        shutil.rmtree(destino)
    os.makedirs(destino)
    if sello is None:
        sello = armar_sitio.calcular_sello()
    # El sitio, como se publica, bajo el prefijo.
    sitio = armar_sitio.armar(os.path.join(destino, PREFIJO), con_vendor=True, sello=sello)
    # El paquete de prueba, con el mismo sello que el del motor.
    navegador = os.path.join(RAIZ, 'tests', 'navegador')
    pares = [(nombre, os.path.join(navegador, nombre)) for nombre in MODULOS_DE_PRUEBA]
    armar_sitio.armar_paquete(os.path.join(sitio, armar_sitio.CARPETA_PAQUETES, 'prueba-' + sello + '.zip'),
                              pares, {})
    # La página de prueba y los casos del motor con su índice.
    pruebas = os.path.join(sitio, 'pruebas')
    os.makedirs(pruebas)
    for nombre in PAGINA:
        shutil.copy2(os.path.join(navegador, nombre), os.path.join(pruebas, nombre))
    casos = os.path.join(pruebas, 'casos')
    shutil.copytree(os.path.join(RAIZ, 'tests', 'casos'), casos)
    nombres = sorted(n for n in os.listdir(casos) if n.endswith('.json'))
    with open(os.path.join(casos, 'indice.json'), 'w', encoding='utf-8', newline='\n') as archivo:
        json.dump(nombres, archivo, ensure_ascii=False)
    return destino


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3):
        raise SystemExit('uso: python herramientas/armar_prueba_navegador.py <carpeta_destino> [sello]')
    print(armar(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None))
