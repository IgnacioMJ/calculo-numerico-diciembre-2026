// medir_armado.mjs — Mide el armado del proyecto en segundo plano de la
// página de carga con tablas grandes. No corre
// en la CI: es una medición, como tests/navegador/correr_entornos.mjs.
//
// Qué hace, en cada navegador y para cada tamaño (filas × columnas):
//   1. abre carga.html y espera el motor;
//   2. importa un CSV de números al azar de ese tamaño (analizar_csv y
//      leer_csv), lo que dispara la revisión (leer_tabla) y, después, el
//      armado del proyecto en segundo plano (exportar_proyecto);
//   3. escribe en una celda, espera a que empiece el armado siguiente y, a
//      los 2 s, escribe en otra: mide cuánto tarda en llegar el "cancelado"
//      y si la página tuvo que reiniciar el worker (no cedió a tiempo). Si
//      la página no pide el armado (el proyecto no entra en el navegador),
//      espera a que quede quieta y escribe en la otra;
//   4. espera a que la página quede quieta.
// Registra cada mensaje entre la página y el worker (sin leer los textos
// grandes: el tipo y el id salen de los primeros caracteres), un latido
// del hilo principal cada 50 ms, para saber si la página se trabó, y lo que
// tarda cada JSON.parse y JSON.stringify de más de un millón de caracteres.
//
// Uso (desde la raíz del repositorio, con npm ci hecho y _site/ armado;
// para medir, con node fijado en los núcleos de rendimiento):
//   node tests/e2e/medir_armado.mjs --carpeta _site --navegadores chromium,firefox
//        --tamanos 10000x50,10000x20 --salida <archivo.json>

import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

if (!process.env.PLAYWRIGHT_BROWSERS_PATH) {
  process.env.PLAYWRIGHT_BROWSERS_PATH = path.resolve('.navegadores-playwright');
}
const { chromium, firefox } = await import('playwright');

// Opciones de la línea de comandos (--nombre valor).
const opciones = { carpeta: '_site', navegadores: 'chromium,firefox', tamanos: '10000x50', salida: '' };
for (let i = 2; i < process.argv.length; i += 2) {
  opciones[process.argv[i].replace(/^--/, '')] = process.argv[i + 1];
}
const raiz = path.resolve(opciones.carpeta);

// Servidor estático local, como el de tests/e2e/carga.mjs.
const TIPOS = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript',
  '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.zip': 'application/zip' };
const servidor = http.createServer((pedido, respuesta) => {
  const ruta = decodeURIComponent(new URL(pedido.url, 'http://127.0.0.1').pathname);
  const archivo = path.resolve(raiz, '.' + ruta);
  if (!archivo.startsWith(raiz + path.sep) || !fs.existsSync(archivo) || !fs.statSync(archivo).isFile()) {
    respuesta.writeHead(404);
    respuesta.end();
    return;
  }
  respuesta.writeHead(200, { 'Content-Type': TIPOS[path.extname(archivo)] ?? 'application/octet-stream' });
  fs.createReadStream(archivo).pipe(respuesta);
});
await new Promise((resolver) => servidor.listen(0, '127.0.0.1', resolver));
const origen = 'http://127.0.0.1:' + servidor.address().port;

// Lo que se inyecta en la página antes de sus scripts: el registro de los
// mensajes con el worker y el latido del hilo principal.
function instrumentar() {
  const Original = window.Worker;
  window.medicion = { mensajes: [], workers: 0, latidos: [], json: [] };
  // JSON.parse y JSON.stringify con textos de más de un millón de
  // caracteres: cuánto tardan (para saber qué parte de cada hueco son).
  const parseOriginal = JSON.parse;
  const stringifyOriginal = JSON.stringify;
  JSON.parse = function (texto, ...resto) {
    const inicio = performance.now();
    const valor = parseOriginal.call(JSON, texto, ...resto);
    if (typeof texto === 'string' && texto.length > 1000000) {
      window.medicion.json.push({ t: inicio, que: 'parse', ms: performance.now() - inicio, largo: texto.length });
    }
    return valor;
  };
  JSON.stringify = function (...argumentos) {
    const inicio = performance.now();
    const texto = stringifyOriginal.apply(JSON, argumentos);
    if (typeof texto === 'string' && texto.length > 1000000) {
      window.medicion.json.push({ t: inicio, que: 'stringify', ms: performance.now() - inicio, largo: texto.length });
    }
    return texto;
  };
  // El tipo y el id de un mensaje del contrato, de sus primeros caracteres
  // (van antes de los datos: ui/contrato.py y js/contrato.js).
  const leer = (texto) => {
    if (typeof texto !== 'string') {
      return null;
    }
    const cabeza = texto.slice(0, 400);
    const tipo = /"tipo":\s*"([^"]+)"/.exec(cabeza);
    const id = /"id":\s*"([^"]+)"/.exec(cabeza);
    return tipo === null ? null : { tipo: tipo[1], id: id === null ? '' : id[1], largo: texto.length };
  };
  window.Worker = class extends Original {
    constructor(...argumentos) {
      super(...argumentos);
      window.medicion.workers += 1;
      this.addEventListener('message', (evento) => {
        const m = leer(evento.data);
        if (m !== null && m.tipo !== 'avance' && m.tipo !== 'latido') {
          window.medicion.mensajes.push({ t: performance.now(), sentido: 'recibido', ...m });
        }
      });
    }

    postMessage(texto, ...resto) {
      const m = leer(texto);
      if (m !== null) {
        window.medicion.mensajes.push({ t: performance.now(), sentido: 'enviado', ...m });
      }
      return super.postMessage(texto, ...resto);
    }
  };
  // Latido cada 50 ms: se guarda cada hueco de más de 100 ms con su momento.
  let ultimo = performance.now();
  setInterval(() => {
    const ahora = performance.now();
    if (ahora - ultimo > 100) {
      window.medicion.latidos.push({ t: ahora, hueco: ahora - ultimo });
    }
    ultimo = ahora;
  }, 50);
}

// Un CSV de números al azar (17 cifras, como los de una medición real o
// del simulador), con encabezado, separado por comas y con punto decimal.
function escribirCsv(filas, columnas) {
  const archivo = path.join(os.tmpdir(), 'medir-armado-' + filas + 'x' + columnas + '.csv');
  const lineas = [Array.from({ length: columnas }, (_, j) => 'c' + (j + 1)).join(',')];
  for (let i = 0; i < filas; i += 1) {
    const fila = [];
    for (let j = 0; j < columnas; j += 1) {
      fila.push((Math.random() * 1000).toPrecision(17));
    }
    lineas.push(fila.join(','));
  }
  fs.writeFileSync(archivo, lineas.join('\r\n') + '\r\n');
  return archivo;
}

const esperarQuieta = (hoja, ms = 600000) =>
  hoja.waitForFunction(() => document.body.dataset.cola === 'quieta', null, { timeout: ms, polling: 100 });

// Duración de cada pedido (del envío a su respuesta final) y el mayor
// hueco del latido mientras corría.
function resumir(medicion) {
  const pedidos = [];
  for (const m of medicion.mensajes) {
    if (m.sentido !== 'enviado' || m.tipo === 'cancelar') {
      continue;
    }
    const final = medicion.mensajes.find((r) => r.sentido === 'recibido' && r.id === m.id
      && ['resultado', 'error', 'cancelado'].includes(r.tipo));
    const fin = final === undefined ? null : final.t;
    const huecos = medicion.latidos.filter((l) => l.t >= m.t && (fin === null || l.t <= fin + 200));
    pedidos.push({
      operacion: m.tipo,
      inicio_s: m.t / 1000,
      segundos: fin === null ? null : (fin - m.t) / 1000,
      fin_s: fin === null ? null : fin / 1000,
      final: final === undefined ? 'sin respuesta' : final.tipo,
      caracteres_respuesta: final === undefined ? null : final.largo,
      mayor_hueco_ms: huecos.length === 0 ? '≤ 100' : Math.max(...huecos.map((l) => l.hueco)),
    });
  }
  return pedidos;
}

const resultados = [];
for (const nombre of opciones.navegadores.split(',')) {
  const navegador = await (nombre === 'firefox' ? firefox : chromium).launch();
  for (const tamano of opciones.tamanos.split(',')) {
    const [filas, columnas] = tamano.split('x').map((n) => Number.parseInt(n, 10));
    const archivo = escribirCsv(filas, columnas);
    const contexto = await navegador.newContext({ reducedMotion: 'reduce' });
    await contexto.addInitScript(instrumentar);
    const hoja = await contexto.newPage();
    hoja.on('dialog', (dialogo) => dialogo.accept());
    await hoja.goto(origen + '/carga.html');
    await esperarQuieta(hoja, 120000);
    // Importa el CSV: análisis, confirmación y lectura; después la página
    // revisa la tabla y arma el proyecto en segundo plano.
    await hoja.evaluate(() => { document.getElementById('seccion-csv').open = true; });
    await hoja.setInputFiles('#archivo-csv', archivo);
    await hoja.waitForSelector('#form-csv:not([hidden]) button[type="submit"]', { timeout: 600000 });
    await esperarQuieta(hoja);
    await hoja.click('#form-csv button[type="submit"]');
    await hoja.waitForTimeout(500);
    await esperarQuieta(hoja);
    // Una edición que dispara otra revisión y otro armado; a los 2 s de
    // empezar ese armado, otra edición que lo cancela.
    const celda = (i, j) => hoja.locator('#tabla tbody tr').nth(i).locator('input.celda').nth(j);
    await celda(0, 0).fill('1');
    await hoja.waitForTimeout(500);
    const siguiente = await (await hoja.waitForFunction(() => {
      const m = window.medicion.mensajes;
      const ultimo = m[m.length - 1];
      if (ultimo !== undefined && ultimo.sentido === 'enviado' && ultimo.tipo === 'exportar_proyecto') {
        return 'armado';
      }
      return document.body.dataset.cola === 'quieta' ? 'quieta' : false;
    }, null, { timeout: 600000, polling: 50 })).jsonValue();
    if (siguiente === 'armado') {
      await hoja.waitForTimeout(2000);
    }
    const antes = await hoja.evaluate(() => ({ t: performance.now(), workers: window.medicion.workers }));
    await celda(1, 0).fill('2');
    await hoja.waitForTimeout(500);
    await esperarQuieta(hoja);
    const medicion = await hoja.evaluate(() => window.medicion);
    // El "cancelado" del armado que se cortó: el primero después de editar.
    const cancelado = medicion.mensajes.find((m) => m.sentido === 'recibido' && m.tipo === 'cancelado' && m.t > antes.t);
    const resultado = {
      navegador: nombre,
      tamano,
      pedidos: resumir(medicion),
      cancelacion_ms: cancelado === undefined ? null : cancelado.t - antes.t,
      workers_creados_al_cancelar: medicion.workers - antes.workers,
      mayor_hueco_ms: medicion.latidos.length === 0 ? '≤ 100' : Math.max(...medicion.latidos.map((l) => l.hueco)),
      // Cada hueco de más de 100 ms: cuándo terminó (s) y cuánto duró (ms).
      huecos: medicion.latidos.map((l) => ({ fin_s: l.t / 1000, ms: l.hueco })),
      json: medicion.json.map((j) => ({ inicio_s: j.t / 1000, que: j.que, ms: j.ms, largo: j.largo })),
    };
    console.log(JSON.stringify(resultado, null, 1));
    resultados.push(resultado);
    await contexto.close();
    fs.rmSync(archivo);
  }
  await navegador.close();
}
servidor.close();
if (opciones.salida !== '') {
  fs.writeFileSync(opciones.salida, JSON.stringify(resultados, null, 1));
}
