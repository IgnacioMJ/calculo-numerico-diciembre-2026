// sello.js — Sello de versión de la página.
// En el repositorio vale 'desarrollo'; herramientas/armar_sitio.py reescribe
// este archivo en _site/ con el commit, el mismo que pone en py/ui/sello.py
// dentro del paquete del motor (py/motor-<sello>.zip). La página crea el
// worker con este sello y rechaza respuestas con otro (js/contrato.js).
export const SELLO = 'desarrollo';
