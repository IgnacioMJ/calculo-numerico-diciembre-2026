// correr_entornos.mjs — Corre la prueba del worker en los navegadores con
// Playwright.
//
// Qué hace:
//   1. sirve la carpeta armada por herramientas/armar_prueba_navegador.py con
//      un servidor HTTP local (solo en 127.0.0.1), sin las cabeceras
//      COOP/COEP, como GitHub Pages. El sitio queda bajo /repositorio/,
//      como en Pages, así que una ruta absoluta falla a la vista. Con
//      --csp, todas las respuestas llevan una cabecera Content-Security-Policy
//      (para medir la mínima que necesita el worker: en Pages solo se puede
//      poner una etiqueta meta en la página, que no alcanza al worker);
//   2. abre la página de prueba (pruebas/worker.html) en cada navegador
//      (Chromium, Firefox): arranca el motor como el sitio (Pyodide directo
//      en un worker propio, sin PyScript) y corre la prueba pedida. Espera
//      a que la página marque data-listo y guarda en la carpeta de salida un
//      JSON por navegador con los informes de Python, las mediciones de la
//      página, la consola y los errores. El campo "final" vale "listo" solo
//      si la página terminó con "Prueba terminada."; si no, lleva el texto
//      con el que terminó (data-listo se marca también al fallar).
// No compara nada: los informes de las pruebas de entornos los compara
// comparar_entornos.py contra la referencia de CPython, y las mediciones las
// resume resumir_mediciones.py. Los navegadores salen de
// PLAYWRIGHT_BROWSERS_PATH (por defecto, la carpeta .navegadores-playwright
// del repositorio).
// Hay un solo entorno (Pyodide, "py") y un solo modo (worker): MicroPython
// y el hilo principal no se prueban acá.
//
// Uso (desde la raíz del repositorio):
//   node tests/navegador/correr_entornos.mjs --carpeta <servida> --salida <carpeta>
//        [--navegadores chromium,firefox] [--prueba completa|limite] [--cantidad 100000]
//        [--escala 1] [--rendimiento 1] [--pedidos 2] [--por-paso 1000000]
//        [--tope-pasos 400] [--minutos 30] [--csp ninguna|estricta|wasm|eval]
//        [--cache no|pages] (pages: Cache-Control max-age=600, como GitHub Pages)
//        [--prueba paridad --lotes 18] (paridad de lectura y formato en lotes)
//        [--prueba casos] (los casos del motor de tests/casos/)
//        [--prueba mediciones] (arranque, cesión, cancelación, memoria…)
//        [--prueba tablas] (tablas de 100 a 10.000 filas y el camino del CSV)
//        [--accesibilidad si] (Chromium con el árbol de accesibilidad siempre
//        armado, como con un lector de pantalla: --force-renderer-accessibility)

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Raíz del repositorio (este archivo está en tests/navegador/).
const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

// Los navegadores descargados están en la carpeta del repositorio, salvo
// que se indique otra. Se fija antes de cargar Playwright, que la lee al cargarse.
if (!process.env.PLAYWRIGHT_BROWSERS_PATH) {
  process.env.PLAYWRIGHT_BROWSERS_PATH = path.join(RAIZ, '.navegadores-playwright');
}
const { chromium, firefox } = await import('playwright');

// ---------------------------------------------------------------------------
// Argumentos
// ---------------------------------------------------------------------------

// Valores por defecto de cada opción "--nombre valor".
const opciones = {
  carpeta: null,
  salida: null,
  navegadores: 'chromium,firefox',
  entornos: 'py',
  modos: 'worker',
  csp: 'ninguna',
  cache: 'no',
  accesibilidad: 'no',
  prueba: 'completa',
  cantidad: '100000',
  escala: '1',
  rendimiento: '1',
  pedidos: '2',
  'por-paso': '1000000',
  'tope-pasos': '400',
  minutos: '30',
  lotes: '18',
};
const argumentos = process.argv.slice(2);
for (let i = 0; i < argumentos.length; i += 2) {
  const nombre = argumentos[i].replace(/^--/, '');
  if (!(nombre in opciones) || i + 1 >= argumentos.length) {
    throw new Error(`opción desconocida o sin valor: ${argumentos[i]}`);
  }
  opciones[nombre] = argumentos[i + 1];
}
if (opciones.carpeta === null || opciones.salida === null) {
  throw new Error('faltan --carpeta y --salida');
}
if (opciones.entornos !== 'py' || opciones.modos !== 'worker') {
  throw new Error('hay un solo entorno (py) y un solo modo (worker)');
}

// Políticas de seguridad de contenido que se pueden probar. La base
// limita todo al propio origen; las variantes agregan lo mínimo que podría
// pedir Pyodide para compilar WebAssembly ('wasm-unsafe-eval') o, en el peor
// caso, para evaluar código ('unsafe-eval').
const CSP_BASE = ["default-src 'self'", "worker-src 'self'", "connect-src 'self'", "style-src 'self'",
  "img-src 'self'", "font-src 'self'", "object-src 'none'", "base-uri 'none'", "form-action 'none'",
  "frame-ancestors 'none'"];
const POLITICAS = {
  ninguna: null,
  estricta: [...CSP_BASE, "script-src 'self'"].join('; '),
  wasm: [...CSP_BASE, "script-src 'self' 'wasm-unsafe-eval'"].join('; '),
  eval: [...CSP_BASE, "script-src 'self' 'unsafe-eval'"].join('; '),
};
if (!(opciones.csp in POLITICAS)) {
  throw new Error(`--csp desconocida: ${opciones.csp}`);
}
const politica = POLITICAS[opciones.csp];

// Caché HTTP: 'no' (no-store, todo se baja de nuevo cada vez) o 'pages' (los
// 10 minutos que manda GitHub Pages, para medir arranques y reinicios como
// los verá el usuario).
const CACHES = { no: 'no-store', pages: 'max-age=600' };
if (!(opciones.cache in CACHES)) {
  throw new Error(`--cache desconocida: ${opciones.cache}`);
}
const carpetaServida = path.resolve(opciones.carpeta);
const carpetaSalida = path.resolve(opciones.salida);
fs.mkdirSync(carpetaSalida, { recursive: true });

// ---------------------------------------------------------------------------
// Servidor local de archivos estáticos (sin COOP/COEP)
// ---------------------------------------------------------------------------

// Tipos MIME fijos (no dependen del registro de Windows): los módulos .mjs
// y .js tienen que ir como JavaScript y el .wasm como application/wasm.
const TIPOS = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
  '.toml': 'text/plain; charset=utf-8',
  '.py': 'text/plain; charset=utf-8',
  '.wasm': 'application/wasm',
  '.zip': 'application/zip',
  '.map': 'application/json',
};

const servidor = http.createServer((pedido, respuesta) => {
  // Solo la ruta, sin parámetros, decodificada.
  const ruta = decodeURIComponent(new URL(pedido.url, 'http://127.0.0.1').pathname);
  const archivo = path.resolve(carpetaServida, `.${ruta}`);
  // Nunca se sirve nada fuera de la carpeta.
  if (archivo !== carpetaServida && !archivo.startsWith(carpetaServida + path.sep)) {
    respuesta.writeHead(403).end();
    return;
  }
  fs.readFile(archivo, (error, datos) => {
    if (error) {
      respuesta.writeHead(404).end();
      return;
    }
    const cabeceras = {
      'Content-Type': TIPOS[path.extname(archivo)] ?? 'application/octet-stream',
      'Cache-Control': CACHES[opciones.cache],
    };
    if (politica !== null) {
      cabeceras['Content-Security-Policy'] = politica;
    }
    respuesta.writeHead(200, cabeceras);
    respuesta.end(datos);
  });
});
await new Promise((resolver) => servidor.listen(0, '127.0.0.1', resolver));
const puerto = servidor.address().port;
console.log(`servidor local en http://127.0.0.1:${puerto}/ (carpeta ${carpetaServida})`);

// ---------------------------------------------------------------------------
// Corrida de una combinación
// ---------------------------------------------------------------------------

// Corre la página con un navegador ya abierto y devuelve lo que juntó.
async function correrCombinacion(navegador, nombreNavegador, entorno, modo) {
  const contexto = await navegador.newContext();
  // Todo pedido que no vaya al servidor local se bloquea y se anota: la
  // prueba tiene que correr sin CDN (versión fijada, servida localmente).
  const externos = [];
  await contexto.route('**/*', (ruta) => {
    const direccionPedida = new URL(ruta.request().url());
    if (direccionPedida.hostname === '127.0.0.1') {
      ruta.continue();
    } else {
      externos.push(direccionPedida.href);
      ruta.abort();
    }
  });
  const pagina = await contexto.newPage();
  const consola = [];
  const avanceLimite = [];
  const errores = [];
  const inicio = Date.now();
  // Mensajes de la consola (incluido el avance de la prueba del límite,
  // que llega aunque la pestaña se cuelgue después).
  pagina.on('console', (mensaje) => {
    const texto = mensaje.text();
    if (texto.startsWith('limite:')) {
      avanceLimite.push({ ms: Date.now() - inicio, texto });
    } else if (consola.length < 300) {
      consola.push({ tipo: mensaje.type(), texto: texto.slice(0, 2000) });
    }
  });
  pagina.on('pageerror', (error) => errores.push(`pageerror: ${String(error).slice(0, 2000)}`));
  // Si la pestaña se cae (por ejemplo, sin memoria), se anota y se sigue.
  let caida = false;
  const promesaCaida = new Promise((resolver) => {
    pagina.on('crash', () => { caida = true; resolver('caida'); });
  });

  const consulta = new URLSearchParams({
    prueba: opciones.prueba, cantidad: opciones.cantidad,
    escala: opciones.escala, rendimiento: opciones.rendimiento, pedidos: opciones.pedidos,
    por_paso: opciones['por-paso'], tope_pasos: opciones['tope-pasos'], lotes: opciones.lotes,
  });
  const direccion = `http://127.0.0.1:${puerto}/repositorio/pruebas/worker.html?${consulta}`;
  const limiteMs = Number(opciones.minutos) * 60 * 1000;

  let final = 'listo';
  try {
    await pagina.goto(direccion);
    // Se espera la marca data-listo, que la pestaña se caiga o el tiempo máximo.
    final = await Promise.race([
      pagina.waitForSelector('#estado[data-listo="1"]', { state: 'attached', timeout: limiteMs })
        .then(() => 'marcada'),
      promesaCaida,
    ]);
    // La página marca data-listo también cuando falla: "listo" solo si
    // terminó bien; si no, el texto con el que terminó.
    if (final === 'marcada') {
      const texto = await pagina.textContent('#estado');
      final = texto === 'Prueba terminada.' ? 'listo' : `fallo de la página: ${texto}`;
    }
  } catch (error) {
    final = `sin terminar: ${String(error).slice(0, 500)}`;
  }

  // Si la página sigue viva, se leen las mediciones y los informes.
  let resumenJs = null;
  let informes = [];
  let mediciones = null;
  if (!caida) {
    try {
      resumenJs = await pagina.evaluate(() => window.resumenJs);
      mediciones = await pagina.evaluate(() => window.mediciones ?? null);
      const textos = await pagina.evaluate(() => window.informes);
      informes = textos.map((texto) => {
        try {
          return JSON.parse(texto);
        } catch {
          return { fallo: 'informe que no es JSON', detalle: String(texto).slice(0, 2000) };
        }
      });
    } catch (error) {
      errores.push(`no se pudieron leer los informes: ${String(error).slice(0, 500)}`);
    }
  }
  const msTotal = Date.now() - inicio;
  await contexto.close().catch(() => {});
  return {
    navegador: nombreNavegador,
    version_navegador: navegador.version(),
    entorno,
    modo,
    prueba: opciones.prueba,
    csp: opciones.csp,
    politica,
    cache: opciones.cache,
    final,
    caida,
    ms_total: msTotal,
    resumen_js: resumenJs,
    informes,
    mediciones,
    avance_limite: avanceLimite,
    pedidos_externos_bloqueados: externos,
    consola,
    errores,
  };
}

// ---------------------------------------------------------------------------
// Todas las combinaciones, de a una (nunca en paralelo, para medir tiempos)
// ---------------------------------------------------------------------------

const lanzadores = { chromium, firefox };
for (const nombreNavegador of opciones.navegadores.split(',')) {
  // Con --accesibilidad si, Chromium arma el árbol de accesibilidad como si
  // hubiera un lector de pantalla (Firefox no tiene un equivalente simple).
  const argumentos = opciones.accesibilidad === 'si' && nombreNavegador === 'chromium'
    ? ['--force-renderer-accessibility'] : [];
  const navegador = await lanzadores[nombreNavegador].launch({ args: argumentos });
  for (const entorno of opciones.entornos.split(',')) {
    for (const modo of opciones.modos.split(',')) {
      const resultado = await correrCombinacion(navegador, nombreNavegador, entorno, modo);
      // Las mediciones van aparte (no son informes que se comparan con CPython).
      const conCsp = (opciones.csp === 'ninguna' ? '' : `-csp-${opciones.csp}`)
        + (opciones.cache === 'no' ? '' : `-cache-${opciones.cache}`)
        + (argumentos.length === 0 ? '' : '-accesibilidad');
      const nombre = opciones.prueba === 'mediciones' || opciones.prueba === 'tablas'
        ? `${opciones.prueba}-${nombreNavegador}${conCsp}.json`
        : `informe-${nombreNavegador}-${entorno}-${modo}-${opciones.prueba}${conCsp}.json`;
      fs.writeFileSync(path.join(carpetaSalida, nombre), JSON.stringify(resultado));
      // Una línea de resumen por combinación.
      const fallos = resultado.informes.filter((informe) => 'fallo' in informe).length;
      console.log(`${nombre}: ${resultado.final}; ${resultado.informes.length} informes`
        + ` (${fallos} con fallo); ${resultado.errores.length} errores;`
        + ` ${resultado.pedidos_externos_bloqueados.length} pedidos externos bloqueados; ${resultado.ms_total} ms`);
    }
  }
  await navegador.close();
}
servidor.close();
