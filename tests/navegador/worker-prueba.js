// worker-prueba.js — Punto de entrada del worker de la prueba.
//
// Igual que js/motor-worker.js (el del sitio), pero además baja el paquete
// de prueba (py/prueba-<sello>.zip, armado por
// herramientas/armar_prueba_navegador.py) e importa prueba_worker, que
// registra las operaciones de prueba y de medición en el mismo despachador.
// Así la prueba recorre exactamente el arranque del sitio: Pyodide directo,
// el paquete del motor del sello y el contrato. Nunca va al sitio.

import { arrancar } from '../js/worker-arranque.js';

arrancar({
  sello: new URL(self.location.href).searchParams.get('sello'),
  extras: [{
    paquete: 'prueba',
    modulo: 'prueba_worker',
    // performance.now, para medir su costo contra el reloj de Python (el
    // módulo js de Python está vacío: jsglobals {}).
    alImportar: (modulo) => modulo.pasar_reloj_js(() => performance.now()),
  }],
});
