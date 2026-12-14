// motor-worker.js — Punto de entrada del worker del motor.
//
// La página lo crea como worker de módulo con el sello de su versión:
//   new Worker('js/motor-worker.js?sello=<sello>', { type: 'module' })
// y este archivo arranca Pyodide y el motor de ese sello
// (worker-arranque.js). No hace nada más: toda la lógica está en Python.

import { arrancar } from './worker-arranque.js';

// El sello viene en la dirección del propio worker.
arrancar({ sello: new URL(self.location.href).searchParams.get('sello') });
