// carga.mjs — Pruebas de punta a punta de la página de carga.
//
// Qué hace: sirve la carpeta del sitio armado (_site/) en 127.0.0.1, como
// axe.mjs, y en Chromium y Firefox controla:
//   - que la página arranca el motor sin errores y revisa la tabla vacía;
//   - los cuatro ejemplos: se abren con sus filas y columnas;
//   - los mismos bits: para cada ejemplo, exportar
//     el CSV común e importarlo da la misma tabla, y volver a exportarla da
//     el mismo archivo, byte por byte; lo mismo con el proyecto .json, y con
//     el proyecto guardado en este navegador después de recargar la página;
//   - el guardado al salir: un cambio queda guardado al irse a
//     otra página y se recupera al volver, y mirar un ejemplo sin cambiarlo
//     no pisa lo guardado;
//   - un proyecto que no puede entrar en el navegador: la página lo
//     avisa, no pide el armado en segundo plano, "Guardar en este
//     navegador" avisa sin armarlo, y salir no pisa lo guardado;
//   - una página grande se dibuja en tandas: primero una tanda,
//     Ctrl+Fin dibuja enseguida hasta la última fila y la enfoca, y al
//     final la página está entera, con los textos del CSV;
//   - pegar desde una planilla: la confirmación del separador y del
//     encabezado, y los textos que quedan en la tabla;
//   - el teclado de la tabla (flechas, Enter, Tab, Ctrl+Fin, Escape) y que
//     la tabla es una sola parada de Tab;
//   - agregar y borrar filas y columnas;
//   - la vista previa del simulador: se actualiza en
//     vivo al cambiar un parámetro, con su resumen, los tramos cortados por
//     un hueco y un gráfico más con el contador, y sin tocar la tabla;
//   - el simulador de carga: la serie y sus orígenes, y un parámetro mal
//     escrito marcado en su campo sin tocar la tabla;
//   - cambiar el separador decimal y volver: la tabla queda igual;
//   - "ir a la celda" desde la lista de problemas, y el nombre de cada celda
//     (su columna y su fila);
//   - que el estado diga lo que hizo cada acción (abrir un ejemplo, simular,
//     revisar y leer un CSV, cambiar el separador, guardar en el navegador,
//     abrir lo guardado, tabla nueva), y que reemplazar la tabla pregunte y
//     borre la descripción, los resultados de antes y los avisos de la serie
//     simulada antes;
//   - el reflujo a 320 px con una tabla cargada y la vista previa abierta
//     (1.4.10);
//   - axe (WCAG 2.0, 2.1 y 2.2, A y AA) en varios estados de la página
//     (vacía, con problemas, con la confirmación del CSV, con el diálogo de
//     pegar, con la vista previa y con un error del simulador), en tema
//     claro y oscuro.
// Falla también si hay un pedido a otro servidor, un archivo local que
// falta (404), un error de la página o de la consola, o una violación de la
// política de seguridad de contenido.
// Termina con código 1 si algo falla.
//
// Uso (desde la raíz del repositorio, con npm ci hecho y _site/ armado):
//   node tests/e2e/carga.mjs --carpeta _site [--navegadores chromium,firefox]

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';

// Navegadores de Playwright en la carpeta del repositorio, salvo que ya
// venga fijada (en la CI).
if (!process.env.PLAYWRIGHT_BROWSERS_PATH) {
  process.env.PLAYWRIGHT_BROWSERS_PATH = path.resolve('.navegadores-playwright');
}
const { chromium, firefox } = await import('playwright');
const { default: AxeBuilder } = await import('@axe-core/playwright');

// Opciones de la línea de comandos (--nombre valor).
const opciones = { carpeta: '_site', navegadores: 'chromium,firefox' };
for (let i = 2; i < process.argv.length; i += 2) {
  opciones[process.argv[i].replace(/^--/, '')] = process.argv[i + 1];
}
const raiz = path.resolve(opciones.carpeta);

// Tipos MIME de los archivos del sitio.
const TIPOS = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.wasm': 'application/wasm', '.zip': 'application/zip',
};

// Servidor estático: solo archivos dentro de la carpeta (sin salir con ..).
const servidor = http.createServer((pedido, respuesta) => {
  const ruta = decodeURIComponent(new URL(pedido.url, 'http://127.0.0.1').pathname);
  const archivo = path.resolve(raiz, '.' + (ruta.endsWith('/') ? ruta + 'index.html' : ruta));
  if (!archivo.startsWith(raiz + path.sep) || !fs.existsSync(archivo) || !fs.statSync(archivo).isFile()) {
    respuesta.writeHead(404);
    respuesta.end();
    return;
  }
  respuesta.writeHead(200, {
    'Content-Type': TIPOS[path.extname(archivo)] ?? 'application/octet-stream',
    'Cache-Control': 'no-store',
  });
  fs.createReadStream(archivo).pipe(respuesta);
});
await new Promise((listo) => servidor.listen(0, '127.0.0.1', listo));
const origen = `http://127.0.0.1:${servidor.address().port}`;

// Los ejemplos del sitio, con sus filas y columnas (del archivo).
const EJEMPLOS = fs.readdirSync(path.join(raiz, 'ejemplos')).filter((n) => n.endsWith('.json')).sort();
function tamanoDelEjemplo(nombre) {
  const proyecto = JSON.parse(fs.readFileSync(path.join(raiz, 'ejemplos', nombre), 'utf8'));
  return { columnas: proyecto.tabla.columnas.length, filas: proyecto.tabla.columnas[0].celdas.length };
}

let fallas = 0;
// Corre un control con nombre: anota OK o FALLA con el detalle.
async function control(navegador, nombre, funcion) {
  try {
    await funcion();
    console.log(`OK ${navegador}: ${nombre}`);
  } catch (error) {
    fallas += 1;
    console.log(`FALLA ${navegador}: ${nombre}: ${String(error.message ?? error).slice(0, 1500)}`);
  }
}

// --- Ayudas sobre la página ----------------------------------------------

// Espera a que la página no tenga trabajo pendiente (data-cola, carga.js).
async function esperarQuieta(hoja) {
  await hoja.waitForFunction(() => document.body.dataset.cola === 'quieta', null, { timeout: 60000 });
}

// La tabla dibujada: nombres de las columnas y, por fila, [texto, clase] de
// cada celda (la clase lleva el origen y las marcas de problemas).
async function leerTabla(hoja) {
  return hoja.evaluate(() => ({
    nombres: Array.from(document.querySelectorAll('#tabla thead th')).slice(1).map((th) => th.textContent),
    filas: Array.from(document.querySelectorAll('#tabla tbody tr')).map((tr) => Array.from(tr.querySelectorAll('td'))
      .map((td) => [td.firstElementChild.value, td.className])),
  }));
}

// Solo los textos de las celdas.
function textos(tabla) {
  return tabla.filas.map((fila) => fila.map((celda) => celda[0]));
}

// Los valores de las celdas (con el punto decimal de la página): el número
// que representa cada texto, o el texto si no es un número. Un valor que
// vuelve solo como número (de un CSV, sin su texto original) se escribe con
// la cadena más corta de ida y vuelta, como repr de Python ("315.0"
// para el 315 escrito a mano): el mismo double con otro texto. Acá, en la
// prueba, JavaScript sí lee números: su lectura de decimales es la correcta
// (IEEE 754, redondeo al más cercano), así que dos textos dan el mismo
// número si y solo si representan el mismo double.
const NUMERO = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
function valores(tabla) {
  return textos(tabla).map((fila) => fila.map((t) => (NUMERO.test(t) ? Number(t) : t)));
}

// El campo de la celda (fila, columna), contando desde 0.
function celda(hoja, fila, columna) {
  return hoja.locator(`#tabla tbody tr:nth-child(${fila + 1}) td:nth-child(${columna + 2}) input`);
}

// Fila y columna (desde 0) de la celda con el foco, o null.
async function celdaConFoco(hoja) {
  return hoja.evaluate(() => {
    const activo = document.activeElement;
    if (!activo || !activo.classList.contains('celda')) {
      return null;
    }
    const td = activo.parentElement;
    return [td.parentElement.sectionRowIndex, td.cellIndex - 1];
  });
}

// Hace clic y espera la descarga; devuelve el nombre y el texto del archivo.
async function bajar(hoja, selector) {
  const [descarga] = await Promise.all([hoja.waitForEvent('download', { timeout: 60000 }), hoja.click(selector)]);
  const texto = fs.readFileSync(await descarga.path(), 'utf8');
  await esperarQuieta(hoja);
  return { nombre: descarga.suggestedFilename(), texto };
}

// Abre un desplegable (details) si está cerrado.
async function abrir(hoja, id) {
  await hoja.evaluate((i) => { document.getElementById(i).open = true; }, id);
}

async function abrirEjemplo(hoja, nombre) {
  await abrir(hoja, 'seccion-ejemplos');
  await hoja.click(`[data-ejemplo="${nombre}"]`);
  await esperarQuieta(hoja);
  assert.match(await hoja.textContent('#resultado-carga'), /Se abrió el proyecto/);
}

// Importa el texto 'texto' como CSV con los separadores sugeridos.
async function importarCsv(hoja, texto) {
  await abrir(hoja, 'seccion-csv');
  await hoja.setInputFiles('#archivo-csv', { name: 'datos.csv', mimeType: 'text/csv', buffer: Buffer.from(texto, 'utf8') });
  await esperarQuieta(hoja);
  assert.ok(await hoja.isVisible('#form-csv'), 'no apareció la confirmación del CSV: '
    + await hoja.textContent('#resultado-carga'));
  await hoja.click('#form-csv button[type="submit"]');
  await esperarQuieta(hoja);
  assert.match(await hoja.textContent('#resultado-carga'), /Se leyó el archivo/);
}

// Abre el texto 'texto' como proyecto .json.
async function abrirProyecto(hoja, texto) {
  await abrir(hoja, 'seccion-proyecto');
  await hoja.setInputFiles('#archivo-proyecto', { name: 'proyecto.json', mimeType: 'application/json',
    buffer: Buffer.from(texto, 'utf8') });
  await esperarQuieta(hoja);
  assert.match(await hoja.textContent('#resultado-carga'), /Se abrió el proyecto/);
}

// Pega 'texto' en la celda (fila, columna) con un pegado real: lo copia con
// Ctrl+C desde un cuadro de texto que la prueba agrega un momento a la
// página, y lo pega con Ctrl+V. Un evento de pegar armado por script no
// sirve: Firefox no le da los datos del portapapeles (getData devuelve '').
// Los navegadores sin ventana de Playwright usan un portapapeles propio en
// memoria, no el del sistema.
async function pegar(hoja, fila, columna, texto) {
  await hoja.evaluate((t) => {
    const area = document.createElement('textarea');
    area.id = 'portapapeles-de-prueba';
    area.value = t;
    document.body.appendChild(area);
    area.focus();
    area.select();
  }, texto);
  await hoja.keyboard.press('ControlOrMeta+C');
  await hoja.evaluate(() => document.getElementById('portapapeles-de-prueba').remove());
  await celda(hoja, fila, columna).focus();
  await hoja.keyboard.press('ControlOrMeta+V');
  await esperarQuieta(hoja);
}

// Abre la página y espera el motor y la primera revisión.
async function cargarPagina(hoja) {
  await hoja.goto(`${origen}/carga.html`);
  await hoja.waitForFunction(() => document.getElementById('estado').textContent.includes('listo'), null,
    { timeout: 90000 });
  await esperarQuieta(hoja);
}

// Una tabla nueva y vacía (confirma si tenía datos).
async function tablaNueva(hoja) {
  await hoja.click('#tabla-nueva');
  await esperarQuieta(hoja);
}

// axe en el estado actual, en tema claro y oscuro.
async function revisarConAxe(hoja, nombreNavegador, estado) {
  for (const tema of ['light', 'dark']) {
    // El contexto va con "reducir movimiento" (ver más abajo): el tema
    // cambia de una vez, sin fundir los colores.
    await hoja.emulateMedia({ colorScheme: tema });
    const resultado = await new AxeBuilder({ page: hoja })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
      .analyze();
    for (const dudoso of resultado.incomplete) {
      console.log(`  PARA REVISAR ${nombreNavegador} ${tema} ${estado}: ${dudoso.id} (${dudoso.nodes.length} nodos)`);
    }
    const detalle = resultado.violations.map((v) => `${v.id} (${v.impact}) en ${v.nodes.slice(0, 3)
      .map((n) => n.target.join(' ')).join('; ')}`);
    assert.deepEqual(detalle, [], `axe en tema ${tema}`);
  }
  await hoja.emulateMedia({ colorScheme: 'light' });
}

// --- Pruebas ----------------------------------------------------------------

for (const nombreNavegador of opciones.navegadores.split(',')) {
  const tipo = nombreNavegador === 'firefox' ? firefox : chromium;
  const navegador = await tipo.launch();
  // Con "reducir movimiento": css/base.css da a todo una transición de
  // 200 ms (sin elegir propiedades: también los colores), así que cambiar
  // de tema funde los colores, y axe medía a mitad de camino (falta de
  // contraste; también en lo que aparece durante el
  // fundido, que hereda el color a medio camino). Con "reducir movimiento"
  // la duración es 0 (tokens.css) y los colores son los mismos. Esperar el
  // fin de las animaciones (document.getAnimations) colgaba Firefox.
  const contexto = await navegador.newContext({ acceptDownloads: true, reducedMotion: 'reduce' });
  await contexto.addInitScript(() => {
    window.violacionesCsp = [];
    document.addEventListener('securitypolicyviolation', (evento) => {
      window.violacionesCsp.push(evento.effectiveDirective + ' ' + evento.blockedURI);
    });
    // El tipo de cada pedido al worker, en orden (del comienzo del mensaje
    // del contrato, sin leer los datos), para saber qué pidió la página.
    window.pedidosAlMotor = [];
    const enviar = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function (mensaje, ...resto) {
      const tipo = typeof mensaje === 'string' ? /"tipo":"([^"]+)"/.exec(mensaje.slice(0, 400)) : null;
      if (tipo !== null) {
        window.pedidosAlMotor.push(tipo[1]);
      }
      return enviar.call(this, mensaje, ...resto);
    };
  });
  const externos = [];
  await contexto.route('**/*', (ruta) => {
    if (ruta.request().url().startsWith(origen + '/')) {
      ruta.continue();
    } else {
      externos.push(ruta.request().url());
      ruta.abort();
    }
  });
  const hoja = await contexto.newPage();
  const errores = [];
  hoja.on('response', (respuesta) => {
    if (respuesta.status() >= 400) errores.push(`${respuesta.status()} ${respuesta.url()}`);
  });
  hoja.on('pageerror', (error) => errores.push(`error de la página: ${String(error).slice(0, 300)}`));
  hoja.on('console', (mensaje) => {
    // Los errores de Juggler (el protocolo con el que Playwright maneja
    // Firefox) no son del sitio: "NS_BINDING_ABORTED" en
    // chrome://juggler/…/WorkerMain.js aparece a veces cuando la prueba sale
    // de la página con el worker del motor andando (por ejemplo, en el
    // control del guardado al salir).
    if (mensaje.type() === 'error' && !mensaje.text().includes('chrome://juggler/')) {
      errores.push(`error en la consola: ${mensaje.text().slice(0, 300)}`);
    }
  });
  // Las confirmaciones de "reemplazar la tabla" se aceptan (y se anotan).
  const confirmaciones = [];
  hoja.on('dialog', (dialogo) => {
    confirmaciones.push(dialogo.message());
    return dialogo.accept();
  });
  const n = nombreNavegador;

  await control(n, 'arranca el motor y revisa la tabla vacía', async () => {
    await cargarPagina(hoja);
    assert.equal(await hoja.textContent('#resumen-revision'), 'La tabla está vacía.');
    assert.equal((await leerTabla(hoja)).filas.length, 5);
  });

  await control(n, 'axe: página vacía', () => revisarConAxe(hoja, n, 'vacía'));

  for (const ejemplo of EJEMPLOS) {
    await control(n, `ejemplo ${ejemplo}: se abre y da los mismos bits (CSV, proyecto y navegador)`, async () => {
      await cargarPagina(hoja);
      await abrirEjemplo(hoja, ejemplo);
      const tamano = tamanoDelEjemplo(ejemplo);
      const original = await leerTabla(hoja);
      assert.equal(original.nombres.length, tamano.columnas, 'columnas');
      assert.equal(original.filas.length, tamano.filas, 'filas');
      // CSV común: exportar, importar y volver a exportar.
      const csv1 = await bajar(hoja, '#exportar-csv');
      assert.equal(csv1.nombre, 'datos.csv');
      await importarCsv(hoja, csv1.texto);
      assert.deepEqual(valores(await leerTabla(hoja)), valores(original), 'la tabla del CSV importado');
      assert.deepEqual((await leerTabla(hoja)).nombres, original.nombres, 'los nombres del CSV importado');
      const csv2 = await bajar(hoja, '#exportar-csv');
      assert.ok(csv2.texto === csv1.texto, 'el CSV exportado otra vez no es el mismo');
      // Proyecto .json: bajar, abrir y volver a bajar.
      await abrirEjemplo(hoja, ejemplo);
      const proyecto1 = await bajar(hoja, '#guardar-proyecto');
      assert.equal(proyecto1.nombre, 'proyecto.json');
      await abrirProyecto(hoja, proyecto1.texto);
      assert.deepEqual(await leerTabla(hoja), original, 'la tabla del proyecto abierto');
      const proyecto2 = await bajar(hoja, '#guardar-proyecto');
      assert.ok(proyecto2.texto === proyecto1.texto, 'el proyecto bajado otra vez no es el mismo');
      // Guardado en el navegador, recarga y apertura.
      await hoja.click('#guardar-navegador');
      await esperarQuieta(hoja);
      assert.match(await hoja.textContent('#resultado-guardar'), /Se guardó el proyecto en este navegador/);
      await cargarPagina(hoja);
      await abrir(hoja, 'seccion-proyecto');
      await hoja.click('#abrir-guardado');
      await esperarQuieta(hoja);
      assert.deepEqual(await leerTabla(hoja), original, 'la tabla guardada en el navegador');
      const proyecto3 = await bajar(hoja, '#guardar-proyecto');
      assert.ok(proyecto3.texto === proyecto1.texto, 'el proyecto guardado en el navegador no es el mismo');
    });
  }

  await control(n, 'guardado al salir de la página, solo con trabajo sin guardar', async () => {
    // Un proyecto guardado con el botón no se pisa al mirar un ejemplo y
    // salir sin cambiarlo.
    await cargarPagina(hoja);
    await abrirEjemplo(hoja, 'contador-con-reinicio.json');
    const guardada = await leerTabla(hoja);
    await hoja.click('#guardar-navegador');
    await esperarQuieta(hoja);
    await abrirEjemplo(hoja, 'serie-fija.json');
    await hoja.goto(`${origen}/index.html`);
    await cargarPagina(hoja);
    await abrir(hoja, 'seccion-proyecto');
    await hoja.click('#abrir-guardado');
    await esperarQuieta(hoja);
    assert.deepEqual(textos(await leerTabla(hoja)), textos(guardada), 'mirar un ejemplo pisó lo guardado');
    // Un cambio sí se guarda al salir.
    await abrirEjemplo(hoja, 'serie-fija.json');
    await celda(hoja, 0, 1).fill('123.25');
    await esperarQuieta(hoja);
    const cambiada = await leerTabla(hoja);
    await hoja.goto(`${origen}/index.html`);
    await cargarPagina(hoja);
    await abrir(hoja, 'seccion-proyecto');
    await hoja.click('#abrir-guardado');
    await esperarQuieta(hoja);
    assert.deepEqual(textos(await leerTabla(hoja)), textos(cambiada));
    await hoja.evaluate(() => window.localStorage.clear());
  });

  await control(n, 'un proyecto que no entra en el navegador: no se arma y se avisa', async () => {
    // Lo guardado antes, que no se tiene que pisar.
    await cargarPagina(hoja);
    await abrirEjemplo(hoja, 'serie-fija.json');
    const guardada = await leerTabla(hoja);
    await hoja.click('#guardar-navegador');
    await esperarQuieta(hoja);
    assert.ok(!(await hoja.isVisible('#aviso-no-entra')), 'el aviso se ve con una tabla chica');
    // Un proyecto de 8192 filas con dos celdas de 318 caracteres: la cota
    // de su largo (8192 × 2 × 321) pasa de lo que entra en localStorage.
    const base = JSON.parse(fs.readFileSync(path.join(raiz, 'ejemplos', 'serie-fija.json'), 'utf8'));
    const columna = (nombre) => ({ nombre, unidad: '', contador: false, celdas: Array(8192).fill('a'.repeat(318)),
      sin_texto_original: [], origenes: [['medido', '1', '8192']], procedencias: {} });
    base.descripcion = '';
    base.tabla = { tipo: 'tabla x-y', columnas: [columna('x'), columna('y')] };
    await hoja.evaluate(() => { window.pedidosAlMotor = []; });
    await abrirProyecto(hoja, JSON.stringify(base));
    assert.ok(await hoja.isVisible('#aviso-no-entra'), 'no apareció el aviso de que no entra');
    let pedidos = await hoja.evaluate(() => window.pedidosAlMotor);
    assert.ok(pedidos.includes('leer_tabla'), 'no se revisó la tabla: ' + pedidos.join(', '));
    assert.ok(!pedidos.includes('exportar_proyecto'), 'se armó el proyecto: ' + pedidos.join(', '));
    // "Guardar en este navegador" avisa sin armarlo.
    await hoja.click('#guardar-navegador');
    await esperarQuieta(hoja);
    assert.match(await hoja.textContent('#resultado-guardar'), /no entra en el espacio de este navegador/);
    // Un cambio (trabajo sin guardar) tampoco lo arma, y salir no pisa lo
    // guardado antes.
    await celda(hoja, 0, 0).fill('b');
    await esperarQuieta(hoja);
    pedidos = await hoja.evaluate(() => window.pedidosAlMotor);
    assert.ok(!pedidos.includes('exportar_proyecto'), 'se armó el proyecto: ' + pedidos.join(', '));
    await hoja.goto(`${origen}/index.html`);
    await cargarPagina(hoja);
    assert.ok(!(await hoja.isVisible('#aviso-no-entra')), 'el aviso quedó con la tabla vacía');
    await abrir(hoja, 'seccion-proyecto');
    await hoja.click('#abrir-guardado');
    await esperarQuieta(hoja);
    assert.deepEqual(textos(await leerTabla(hoja)), textos(guardada), 'salir pisó lo guardado');
    await hoja.evaluate(() => window.localStorage.clear());
  });

  await control(n, 'una página grande se dibuja en tandas, y el teclado no espera', async () => {
    // 2000 filas × 20 columnas: dos páginas de 20.000 celdas, que se dibujan
    // en tandas de 250 filas (CELDAS_POR_TANDA = 5000).
    await cargarPagina(hoja);
    const lineas = [Array.from({ length: 20 }, (_, j) => 'c' + (j + 1)).join(',')];
    for (let i = 0; i < 2000; i += 1) {
      lineas.push(Array.from({ length: 20 }, (_, j) => String(i * 100 + j)).join(','));
    }
    await importarCsv(hoja, lineas.join('\r\n') + '\r\n');
    let tabla = await leerTabla(hoja);
    assert.equal(tabla.filas.length, 1000, 'la primera página no quedó entera');
    // Lo importado sin texto original vuelve como repr ("99900.0"): se
    // comparan los valores.
    assert.deepEqual(valores(tabla)[999].slice(0, 3), [99900, 99901, 99902]);
    // En una sola ejecución en la página (sin dejar que siga dibujando):
    // pasar a la página 2 dibuja una tanda; Ctrl+Fin en su primera celda
    // dibuja enseguida hasta la última fila y la enfoca.
    const enLaPagina = await hoja.evaluate(() => {
      const siguiente = Array.from(document.querySelectorAll('#paginacion button'))
        .find((b) => b.textContent === 'Página siguiente');
      siguiente.click();
      const filas = () => document.querySelectorAll('#tabla tbody tr').length;
      const despuesDeCambiar = filas();
      const primera = document.querySelector('#tabla tbody tr input.celda');
      primera.focus();
      primera.dispatchEvent(new KeyboardEvent('keydown', { key: 'End', ctrlKey: true, bubbles: true }));
      const activa = document.activeElement;
      const filaActiva = activa.closest('tr');
      return {
        despuesDeCambiar,
        despuesDeCtrlFin: filas(),
        valor: activa.value,
        esLaUltima: filaActiva === document.querySelector('#tabla tbody tr:last-child'),
      };
    });
    assert.equal(enLaPagina.despuesDeCambiar, 250, 'no se dibujó en tandas');
    assert.equal(enLaPagina.despuesDeCtrlFin, 1000);
    assert.equal(Number(enLaPagina.valor), 199919);
    assert.ok(enLaPagina.esLaUltima);
    await esperarQuieta(hoja);
    tabla = await leerTabla(hoja);
    assert.equal(tabla.filas.length, 1000);
    assert.deepEqual(valores(tabla)[0].slice(0, 2), [100000, 100001]);
    await tablaNueva(hoja);
  });

  await control(n, 'pegar desde una planilla, con el otro separador y encabezado (3.3)', async () => {
    await cargarPagina(hoja);
    await pegar(hoja, 0, 0, 'tiempo\tcarga\r\n0\t1,5\r\n5\t2,25\r\n10\t3\r\n');
    assert.ok(await hoja.isVisible('#dialogo-pegar'), 'no se abrió el diálogo: '
      + await hoja.textContent('#resultado-carga'));
    assert.match(await hoja.textContent('#pegar-resumen'), /Filas: 3\. Columnas: 2\./);
    // Sugiere el separador de la página (punto) y el encabezado.
    assert.ok(await hoja.isChecked('#form-pegar input[name="separador_pegado"][value="."]'));
    assert.ok(await hoja.isChecked('#form-pegar input[name="encabezado"]'));
    await revisarConAxe(hoja, n, 'diálogo de pegar');
    await hoja.check('#form-pegar input[name="separador_pegado"][value=","]');
    await hoja.click('#form-pegar button[value="pegar"]');
    await esperarQuieta(hoja);
    const tabla = await leerTabla(hoja);
    assert.deepEqual(tabla.nombres, ['tiempo', 'carga']);
    assert.deepEqual(textos(tabla).slice(0, 3), [['0', '1.5'], ['5', '2.25'], ['10', '3']]);
    assert.deepEqual(await celdaConFoco(hoja), [0, 0]);
    // No pegar deja la tabla como estaba.
    await pegar(hoja, 3, 0, '7\t8\n9\t10');
    await hoja.click('#form-pegar button[value="cancelar"]');
    await esperarQuieta(hoja);
    assert.deepEqual(await leerTabla(hoja), tabla);
  });

  await control(n, 'teclado de la tabla y una sola parada de Tab (3.3)', async () => {
    await cargarPagina(hoja);
    await celda(hoja, 0, 0).click();
    const pasos = [['Tab', [0, 1]], ['Tab', [1, 0]], ['ArrowUp', [0, 0]], ['Enter', [1, 0]], ['Shift+Enter', [0, 0]],
      ['ArrowDown', [1, 0]], ['ArrowRight', [1, 1]], ['ArrowLeft', [1, 0]], ['Control+End', [4, 1]],
      ['Shift+Tab', [4, 0]], ['Control+Home', [0, 0]]];
    for (const [tecla, destino] of pasos) {
      await hoja.keyboard.press(tecla);
      assert.deepEqual(await celdaConFoco(hoja), destino, `después de ${tecla}`);
    }
    assert.equal(await hoja.locator('#tabla input.celda[tabindex="0"]').count(), 1, 'una sola celda enfocable');
    // Con texto, las flechas laterales mueven el cursor dentro de la celda.
    await hoja.keyboard.type('12');
    await hoja.keyboard.press('ArrowLeft');
    assert.deepEqual(await celdaConFoco(hoja), [0, 0], 'ArrowLeft con el cursor dentro del texto');
    await hoja.keyboard.press('Escape');
    assert.equal(await hoja.evaluate(() => document.activeElement.id), 'agregar-fila');
    await esperarQuieta(hoja);
  });

  await control(n, 'agregar y borrar filas y columnas', async () => {
    await cargarPagina(hoja);
    await celda(hoja, 2, 0).click();
    await hoja.click('#agregar-fila');
    assert.equal((await leerTabla(hoja)).filas.length, 6);
    assert.deepEqual(await celdaConFoco(hoja), [3, 0], 'la fila nueva va después de la activa');
    await hoja.click('#borrar-fila');
    assert.equal((await leerTabla(hoja)).filas.length, 5);
    await hoja.click('#agregar-columna');
    assert.equal((await leerTabla(hoja)).nombres.length, 3);
    await hoja.evaluate(() => { document.querySelector('#panel-columnas').closest('details').open = true; });
    await hoja.locator('#panel-columnas fieldset').nth(2).getByRole('button', { name: 'Borrar la columna' }).click();
    assert.equal((await leerTabla(hoja)).nombres.length, 2);
    await esperarQuieta(hoja);
  });

  await control(n, 'vista previa del simulador: se actualiza en vivo, con su resumen (3.2)', async () => {
    await cargarPagina(hoja);
    const tabla = await leerTabla(hoja);
    await abrir(hoja, 'seccion-simulador');
    // Abrir la sección dibuja la vista (el evento toggle llega después).
    await hoja.waitForSelector('#vista-simulador figure');
    await esperarQuieta(hoja);
    const resumen = () => hoja.textContent('#vista-simulador .grafico-resumen');
    // El dibujo se nombra con el título del gráfico.
    assert.equal(await hoja.getByRole('img', { name: 'valor (req/s) según t (min)', exact: true }).count(), 1);
    assert.match(await resumen(), /^288 puntos, con «t» de 0 a 1435 min\. «valor» va de /);
    assert.equal(await hoja.locator('#vista-simulador polyline.grafico-serie').count(), 1);
    // En vivo: un parámetro cambia la vista.
    await hoja.fill('#form-simulador input[name="puntos"]', '100');
    await esperarQuieta(hoja);
    assert.match(await resumen(), /^100 puntos, con «t» de 0 a 495 min\./);
    // Un hueco corta la línea en dos tramos; el contador agrega un gráfico.
    await hoja.click('#agregar-hueco');
    await hoja.fill('#lista-huecos input[data-clave="desde"]', '100');
    await hoja.fill('#lista-huecos input[data-clave="hasta"]', '120');
    await hoja.check('#form-simulador input[name="contador"]');
    await esperarQuieta(hoja);
    const figuras = hoja.locator('#vista-simulador figure');
    assert.equal(await figuras.count(), 2);
    assert.equal(await figuras.first().locator('polyline.grafico-serie').count(), 2);
    assert.match(await figuras.first().locator('.grafico-resumen').textContent(), /5 celdas vacías \(la línea se corta\)/);
    // Un parámetro mal escrito: sin gráfico y con el problema abajo. El
    // campo se marca recién al pasar la serie a la tabla.
    await hoja.fill('#form-simulador input[name="paso"]', '0');
    await esperarQuieta(hoja);
    assert.equal(await figuras.count(), 0);
    assert.notEqual((await hoja.textContent('#vista-problemas')).trim(), '');
    assert.equal(await hoja.getAttribute('#form-simulador input[name="paso"]', 'aria-invalid'), null);
    await hoja.fill('#form-simulador input[name="paso"]', '5');
    await esperarQuieta(hoja);
    assert.equal(await figuras.count(), 2);
    assert.deepEqual(await leerTabla(hoja), tabla, 'la vista previa no toca la tabla');
    await revisarConAxe(hoja, n, 'vista previa del simulador');
  });

  await control(n, 'simulador de carga: la serie, sus orígenes y un parámetro mal escrito (3.2)', async () => {
    await cargarPagina(hoja);
    await abrir(hoja, 'seccion-simulador');
    await hoja.click('#form-simulador button[type="submit"]');
    await esperarQuieta(hoja);
    const serie = await leerTabla(hoja);
    assert.equal(serie.filas.length, 288);
    assert.ok(serie.filas.every((fila) => fila.every((c) => c[1].includes('origen-simulado'))), 'origen simulado');
    await hoja.fill('#form-simulador input[name="paso"]', '0');
    await hoja.click('#form-simulador button[type="submit"]');
    await esperarQuieta(hoja);
    assert.equal(await hoja.getAttribute('#form-simulador input[name="paso"]', 'aria-invalid'), 'true');
    assert.notEqual((await hoja.textContent('#errores-simulador')).trim(), '');
    assert.deepEqual(await leerTabla(hoja), serie, 'la tabla no cambia');
    await revisarConAxe(hoja, n, 'error del simulador');
  });

  await control(n, 'cambiar el separador decimal y volver deja la tabla igual (3.3)', async () => {
    const antes = await leerTabla(hoja);
    assert.ok(textos(antes).flat().some((t) => t.includes('.')), 'la serie tiene decimales');
    await hoja.check('input[name="separador"][value=","]');
    await esperarQuieta(hoja);
    const conComa = textos(await leerTabla(hoja)).flat();
    assert.ok(conComa.some((t) => t.includes(',')) && !conComa.some((t) => t.includes('.')), 'todo con coma');
    assert.equal(await hoja.inputValue('#form-simulador input[name="paso"]'), '0');
    await hoja.check('input[name="separador"][value="."]');
    await esperarQuieta(hoja);
    assert.deepEqual(textos(await leerTabla(hoja)), textos(antes));
  });

  await control(n, 'problemas de la tabla con "ir a la celda" (3.5)', async () => {
    await cargarPagina(hoja);
    await abrirEjemplo(hoja, 'cpu-con-hueco.json');
    // Cada celda se nombra con su columna y su fila: aria-labelledby apunta
    // a su encabezado de columna y a su encabezado de fila, que tiene el
    // número (lo arma el motor: un contador de CSS no llegaba a la
    // accesibilidad). El nombre que calcula el navegador se controla al
    // final, en su propio control.
    const titulo = (await leerTabla(hoja)).nombres[1];
    const referencias = await celda(hoja, 2, 1).evaluate((campo) => campo.getAttribute('aria-labelledby').split(' ')
      .map((id) => document.getElementById(id).textContent).join(' '));
    assert.equal(referencias, titulo + ' 3');
    await celda(hoja, 2, 1).fill('1,5');
    await esperarQuieta(hoja);
    assert.equal(await celda(hoja, 2, 1).getAttribute('aria-invalid'), 'true');
    await revisarConAxe(hoja, n, 'tabla con problemas');
    await hoja.locator('#lista-problemas li', { hasText: 'Fila 3' }).getByRole('button', { name: 'Ir a la celda' })
      .click();
    assert.deepEqual(await celdaConFoco(hoja), [2, 1]);
  });

  await control(n, 'confirmación del CSV con sus muestras (3.4)', async () => {
    await abrir(hoja, 'seccion-csv');
    await hoja.setInputFiles('#archivo-csv', { name: 'planilla.csv', mimeType: 'text/csv',
      buffer: Buffer.from('t;valor\r\n0;1,5\r\n5;2,25\r\n', 'utf8') });
    await esperarQuieta(hoja);
    assert.ok(await hoja.isVisible('#form-csv'));
    assert.ok(await hoja.isChecked('#form-csv input[name="delimitador"][value=";"]'));
    assert.ok(await hoja.isChecked('#form-csv input[name="separador_csv"][value=","]'));
    assert.ok(await hoja.isChecked('#form-csv input[name="encabezado"]'));
    await revisarConAxe(hoja, n, 'confirmación del CSV');
    await hoja.click('#form-csv button[type="submit"]');
    await esperarQuieta(hoja);
    const tabla = await leerTabla(hoja);
    assert.deepEqual(tabla.nombres, ['t', 'valor']);
    assert.deepEqual(textos(tabla), [['0.0', '1.5'], ['5.0', '2.25']]);
  });

  await control(n, 'reflujo a 320 px: la página no se desborda, la tabla se desplaza (1.4.10)', async () => {
    await abrirEjemplo(hoja, 'trafico-web.json');
    // Con la vista previa del simulador abierta: los gráficos tampoco la
    // desbordan.
    await abrir(hoja, 'seccion-simulador');
    await hoja.waitForSelector('#vista-simulador figure');
    await esperarQuieta(hoja);
    await hoja.setViewportSize({ width: 320, height: 800 });
    const anchos = await hoja.evaluate(() => [document.documentElement.scrollWidth,
      document.documentElement.clientWidth]);
    assert.ok(anchos[0] <= anchos[1], `la página mide ${anchos[0]} px de ancho en una ventana de ${anchos[1]} px`);
    await hoja.setViewportSize({ width: 1280, height: 720 });
  });

  // Va después del último axe, en una página nueva: en Firefox (Playwright
  // 1.65.1), si axe corre después de getByRole y de un cambio en el
  // documento, la página se cae (sin getByRole, la misma
  // secuencia pasa). Es una falla del navegador de prueba, no del sitio.
  await control(n, 'nombre accesible de las celdas: su columna y su fila', async () => {
    await cargarPagina(hoja);
    await abrirEjemplo(hoja, 'cpu-con-hueco.json');
    const titulo = (await leerTabla(hoja)).nombres[1];
    assert.equal(await hoja.getByRole('textbox', { name: titulo + ' 3', exact: true }).count(), 1,
      'el nombre accesible de la celda de la fila 3: ' + await celda(hoja, 2, 1).ariaSnapshot());
  });

  await control(n, 'cada acción dice lo que hizo, y reemplazar la tabla borra lo de antes', async () => {
    const leer = () => hoja.evaluate(() => ({
      estado: document.getElementById('estado').textContent,
      avisos: document.getElementById('errores-simulador').textContent,
      descripcion: document.getElementById('descripcion').value,
      carga: document.getElementById('resultado-carga').textContent,
      guardar: document.getElementById('resultado-guardar').textContent,
    }));
    await cargarPagina(hoja);
    await abrirEjemplo(hoja, 'serie-fija.json');
    let v = await leer();
    assert.equal(v.estado, 'Se abrió el proyecto. Ya está en la tabla.');
    assert.match(v.descripcion, /^La serie fija del tema Interpolación/);
    // Una serie con un hueco: pregunta, vacía la descripción y deja su aviso.
    confirmaciones.length = 0;
    await abrir(hoja, 'seccion-simulador');
    await hoja.click('#agregar-hueco');
    await hoja.locator('#lista-huecos input').nth(0).fill('60');
    await hoja.locator('#lista-huecos input').nth(1).fill('80');
    await hoja.click('#form-simulador button[type="submit"]');
    await esperarQuieta(hoja);
    v = await leer();
    assert.deepEqual(confirmaciones,
      ['Se van a reemplazar los datos de la tabla y la descripción del proyecto. ¿Seguir?']);
    assert.equal(v.estado, 'Se generó la serie. Ya está en la tabla.');
    assert.match(v.avisos, /Celdas vacías/);
    assert.equal(v.descripcion, '');
    assert.equal(v.carga, '', 'el resultado de abrir el ejemplo se borra');
    // Un CSV sin problemas: el aviso de la serie y la descripción se van.
    await hoja.fill('#descripcion', 'Mi descripción');
    await importarCsv(hoja, 't;valor\n0;1.5\n1;2.5\n2;3.5\n');
    v = await leer();
    assert.equal(v.estado, 'Se leyó el archivo. Ya está en la tabla.');
    assert.equal(v.avisos, '');
    assert.equal(await hoja.locator('#form-simulador [aria-describedby]').count(), 0);
    assert.equal(v.descripcion, '');
    // El separador, guardar en el navegador y abrir lo guardado.
    await hoja.check('input[name="separador"][value=","]');
    await esperarQuieta(hoja);
    assert.equal((await leer()).estado, 'Se cambió el separador decimal. Ningún valor cambió.');
    await hoja.click('#guardar-navegador');
    await esperarQuieta(hoja);
    assert.equal((await leer()).estado, 'Se guardó el proyecto en este navegador.');
    await abrir(hoja, 'seccion-proyecto');
    await hoja.click('#abrir-guardado');
    await esperarQuieta(hoja);
    v = await leer();
    assert.equal(v.estado, 'Se abrió el proyecto. Ya está en la tabla.');
    assert.equal(v.guardar, '', 'el resultado del guardado se borra al reemplazar la tabla');
    await tablaNueva(hoja);
    v = await leer();
    assert.equal(v.estado, 'Se empezó una tabla nueva, vacía.');
    assert.equal(v.carga, '');
    // Lo guardado acá no queda para las pruebas que siguen.
    await hoja.evaluate(() => localStorage.clear());
  });

  await control(n, 'sin errores, 404, pedidos externos ni violaciones de la CSP', async () => {
    const csp = await hoja.evaluate(() => window.violacionesCsp);
    assert.deepEqual([...errores, ...externos, ...csp], []);
  });

  await navegador.close();
}
servidor.close();
console.log(fallas === 0 ? 'Todas las pruebas de la página de carga pasaron.' : `Fallaron ${fallas} pruebas.`);
process.exit(fallas > 0 ? 1 : 0);
