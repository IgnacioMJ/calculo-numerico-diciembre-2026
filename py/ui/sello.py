# sello.py — Sello de versión del motor.
#
# Qué hace: guarda el sello con el que se armó el motor. En el repositorio
# vale 'desarrollo'; herramientas/armar_sitio.py reescribe este archivo
# dentro del paquete del motor (py/motor-<sello>.zip) con el commit, así que
# en el sitio armado dice de qué commit sale el motor. El worker lo manda en
# cada respuesta (contrato.py) y la página lo compara con el suyo
# (js/sello.js): si no coinciden, avisa que hay que recargar en vez de
# interpretar mal los datos.

# Sello del motor: 'desarrollo' en el repositorio; el commit en el sitio armado.
SELLO = 'desarrollo'
