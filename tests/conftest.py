# conftest.py — Configuración común de pytest.
#
# Qué hace: agrega py/ (el motor) y tests/navegador/ (la prueba de entornos
# y su generador de casos) a sys.path, para que las pruebas importen
# "motor.numeros" y "ui.contrato" igual que el navegador, donde el worker
# descomprime py/motor-<sello>.zip (con las carpetas motor/ y ui/) en
# /sitio y lo agrega a sys.path (js/worker-arranque.js).

import os
import sys

# Raíz del repositorio: la carpeta padre de tests/.
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Primero el motor y después la prueba de entornos.
for carpeta in [os.path.join(RAIZ, 'tests', 'navegador'), os.path.join(RAIZ, 'py')]:
    if carpeta not in sys.path:
        sys.path.insert(0, carpeta)
