// probar_contrato.mjs — Prueba de la mitad de la página del contrato
// (js/contrato.js) con las muestras compartidas.
//
// Qué hace: lee tests/contrato/muestras.json y controla que js/contrato.js
// dé, para cada muestra, la misma causa que espera el archivo (la otra
// mitad, py/ui/contrato.py, la controla tests/test_contrato.py con el mismo
// archivo):
//   - respuestas: leerRespuesta(texto, sello_de_la_pagina);
//   - pedidos: revisarValores(datos, false) y armarPedido, que tiene que
//     fallar si y solo si la muestra espera una causa;
//   - avisos de falla de arranque: causaDeFallaDeArranque reconoce los de
//     fallaDeArranque y ninguna respuesta (mira el comienzo del texto
//     antes de leerlo).
// Con --json imprime los resultados como JSON (lo usa pytest para mostrar
// las diferencias); sin él, imprime un resumen. Sale con código 1 si alguna
// muestra no coincide.
// Uso: node tests/contrato/probar_contrato.mjs [--json]

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { armarPedido, causaDeFallaDeArranque, fallaDeArranque, leerRespuesta, revisarValores } from '../../js/contrato.js';

// Ruta de las muestras, al lado de este archivo.
const RUTA = fileURLToPath(new URL('./muestras.json', import.meta.url));
const muestras = JSON.parse(readFileSync(RUTA, 'utf8'));
const conJson = process.argv.includes('--json');

const resultados = [];

// Respuestas del worker: la causa que da leerRespuesta (null si cumple).
for (const muestra of muestras.respuestas) {
  const leida = leerRespuesta(muestra.texto, muestras.sello_de_la_pagina);
  const causa = 'causa' in leida ? leida.causa : null;
  resultados.push({ grupo: 'respuestas', nombre: muestra.nombre, esperada: muestra.causa, obtenida: causa });
}

// Pedidos de la página: la causa de revisarValores, y que armarPedido falle
// justo cuando hay causa.
for (const muestra of muestras.pedidos) {
  const causa = revisarValores(muestra.datos, false);
  let fallo = false;
  try {
    armarPedido(muestras.sello_de_la_pagina, 'id-de-prueba', 'leer_numero', muestra.datos);
  } catch {
    fallo = true;
  }
  // Si armarPedido no coincide con la causa, se informa como causa aparte.
  const obtenida = fallo === (causa !== null) ? causa : 'armarPedido no coincide';
  resultados.push({ grupo: 'pedidos', nombre: muestra.nombre, esperada: muestra.causa, obtenida });
}

// Avisos de falla de arranque: los de fallaDeArranque dan su causa; las
// respuestas de las muestras y lo que no tiene la forma del aviso, null.
const avisos = [
  ['pyodide', fallaDeArranque('pyodide'), 'pyodide'],
  ['caida', fallaDeArranque('caida'), 'caida'],
  ['otra falla', '{"falla":"otra","causa":"x"}', null],
  ['sin causa', '{"falla":"arranque"}', null],
  ['no es JSON', '{"falla":', null],
  ['no es texto', 42, null],
  ['texto largo', 'x'.repeat(1000000), null],
];
for (const muestra of muestras.respuestas) {
  avisos.push(['respuesta ' + muestra.nombre, muestra.texto, null]);
}
for (const [nombre, texto, esperada] of avisos) {
  resultados.push({ grupo: 'avisos de falla de arranque', nombre, esperada, obtenida: causaDeFallaDeArranque(texto) });
}

const distintas = resultados.filter((r) => r.esperada !== r.obtenida);
if (conJson) {
  console.log(JSON.stringify(resultados));
} else {
  for (const r of distintas) {
    console.log(`DISTINTA: ${r.grupo} / ${r.nombre}: esperada ${r.esperada}, obtenida ${r.obtenida}`);
  }
  console.log(`Muestras: ${resultados.length}; distintas: ${distintas.length}`);
}
process.exitCode = distintas.length === 0 ? 0 : 1;
