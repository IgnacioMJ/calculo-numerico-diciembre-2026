// worker-mudo.js — Worker de prueba que nunca contesta.
//
// Simula un arranque trabado (por ejemplo, Pyodide sin permiso para
// compilar WebAssembly, que no termina nunca de cargar): la prueba
// "mediciones" controla que js/motor.js avise 'arranque lento' sin terminar
// el worker por su cuenta. Nunca va al sitio.

self.onmessage = () => {};
