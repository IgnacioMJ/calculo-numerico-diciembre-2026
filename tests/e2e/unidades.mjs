// unidades.mjs — Prueba de punta a punta del inicio y de las páginas de las
// unidades, en Chromium y Firefox, sobre el sitio armado.
//
// Qué controla, sin nada propio de cada unidad (así una unidad nueva no
// obliga a editar este archivo):
//   - el inicio: carga sin errores, cada entrada del índice lleva a una página que existe
//     y ningún enlace lleva a la carga de datos (carga.html, que no se ofrece en el sitio);
//   - cada página de unidad (las de la raíz del sitio salvo index.html y
//     carga.html): carga sin errores en la consola y con la navegación común,
//     que tampoco enlaza la carga de datos;
//   - si la página no está "en construcción" (data-estado en el <body>):
//       · el ejemplo se calcula solo al arrancar: hay un resultado destacado
//         con valor, una tabla con filas, un gráfico con trazos y, si hay
//         pasos, los controles;
//       · "Final" deja resaltada la última fila de la tabla que anima, e
//         "Inicio", la primera, cada una con el texto de su paso;
//       · un texto que no es número en el primer campo de texto visible da un
//         problema, y el campo queda marcado (aria-invalid); sin pasos no
//         queda el texto del paso anterior, y sin filas se oculta la tabla
//         con su título;
//       · "Volver al ejemplo", solo, vuelve a calcular el ejemplo (sin
//         apretar "Calcular");
//       · después de calcular con el teclado (Enter en "Calcular"), el foco
//         sigue en el botón, también durante el cálculo;
//       · al cambiar de método (si hay más de uno), la página vuelve a
//         calcular sola, y lo que se ve es lo mismo que da "Calcular" con
//         ese formulario; "Volver al ejemplo" deja el método y el resultado
//         del ejemplo;
//   - ningún pedido a otro servidor.
// Uso: node tests/e2e/unidades.mjs [--carpeta _site] [--navegadores chromium,firefox]

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';

if (!process.env.PLAYWRIGHT_BROWSERS_PATH) {
  process.env.PLAYWRIGHT_BROWSERS_PATH = path.resolve('.navegadores-playwright');
}
const { chromium, firefox } = await import('playwright');

const opciones = { carpeta: '_site', navegadores: 'chromium,firefox' };
for (let i = 2; i < process.argv.length; i += 2) {
  opciones[process.argv[i].replace(/^--/, '')] = process.argv[i + 1];
}
const raiz = path.resolve(opciones.carpeta);

const TIPOS = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.wasm': 'application/wasm', '.zip': 'application/zip',
  '.woff2': 'font/woff2',
};

// Servidor estático: solo archivos dentro de la carpeta.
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

// Las páginas de las unidades: los .html de la raíz del sitio, salvo el
// inicio y la carga de datos.
const PAGINAS = fs.readdirSync(raiz).filter((n) => n.endsWith('.html') && n !== 'index.html' && n !== 'carga.html')
  .sort();

let fallas = 0;
async function control(navegador, nombre, funcion) {
  try {
    await funcion();
    console.log(`OK ${navegador}: ${nombre}`);
  } catch (error) {
    fallas += 1;
    console.log(`FALLA ${navegador}: ${nombre}: ${String(error.message ?? error).slice(0, 1500)}`);
  }
}

async function esperarQuieta(hoja) {
  await hoja.waitForFunction(() => document.body.dataset.cola === 'quieta', null, { timeout: 90000 });
}

// Lo que se ve del resultado, como texto, para comparar dos momentos: el
// destacado, los problemas, la cabecera de la tabla, cuántas filas tiene y
// la primera.
const FOTO = () => JSON.stringify({
  destacado: document.getElementById('destacado').hidden ? null : document.getElementById('destacado').textContent,
  problemas: Array.from(document.querySelectorAll('#problemas li')).map((li) => li.textContent),
  cabecera: Array.from(document.querySelectorAll('#tabla thead th')).map((th) => th.textContent),
  filas: document.querySelectorAll('#tabla tbody tr').length,
  primera: document.querySelector('#tabla tbody tr')?.textContent ?? null,
});

// Espera (hasta 30 s) a que la cola esté quieta y se vea la foto esperada.
async function esperarFoto(hoja, esperada) {
  const limite = Date.now() + 30000;
  while (Date.now() < limite) {
    const cola = await hoja.evaluate(() => document.body.dataset.cola);
    if (cola === 'quieta' && await hoja.evaluate(FOTO) === esperada) {
      return;
    }
    await hoja.waitForTimeout(100);
  }
  throw new Error('no se volvió a ver el resultado esperado');
}

// Lo que se ve de la respuesta: destacado, filas, trazos, pasos y problemas.
async function leerVista(hoja) {
  return hoja.evaluate(() => ({
    destacado: document.getElementById('destacado').hidden ? null
      : document.querySelector('#destacado .destacado-valor')?.textContent ?? '',
    filas: document.querySelectorAll('#tabla tbody tr').length,
    trazos: document.querySelectorAll('#grafico svg polyline, #grafico svg polygon').length,
    controles: !document.getElementById('controles').hidden,
    problemas: Array.from(document.querySelectorAll('#problemas li')).map((li) => li.textContent),
    estado: document.getElementById('estado').textContent,
    pasoTexto: document.getElementById('paso-texto').textContent,
    seccionTabla: !document.getElementById('tabla').closest('section').hidden,
  }));
}

for (const nombre of opciones.navegadores.split(',')) {
  const tipo = { chromium, firefox }[nombre];
  const navegador = await tipo.launch();
  const contexto = await navegador.newContext();
  const externos = [];
  await contexto.route('**/*', (ruta) => {
    if (!ruta.request().url().startsWith(origen)) {
      externos.push(ruta.request().url());
      return ruta.abort();
    }
    return ruta.continue();
  });
  const hoja = await contexto.newPage();
  const errores = [];
  hoja.on('console', (mensaje) => {
    if (mensaje.type() === 'error') {
      errores.push(mensaje.text());
    }
  });
  hoja.on('pageerror', (error) => errores.push(String(error)));

  await control(nombre, 'el inicio lleva a cada unidad', async () => {
    await hoja.goto(origen + '/index.html');
    const enlaces = await hoja.$$eval('.indice-lista h3 a', (as) => as.map((a) => a.getAttribute('href')));
    assert.deepEqual(enlaces.slice().sort(), PAGINAS);
    // Ningún enlace de la página (menú, índice o nota) lleva a la carga.
    const todos = await hoja.$$eval('a[href]', (as) => as.map((a) => a.getAttribute('href')));
    assert.deepEqual(todos.filter((href) => /carga\.html/i.test(href)), []);
    assert.deepEqual(errores, []);
  });

  for (const pagina of PAGINAS) {
    errores.length = 0;
    await control(nombre, pagina + ': carga y calcula el ejemplo', async () => {
      await hoja.goto(origen + '/' + pagina);
      const enConstruccion = await hoja.evaluate(() => document.body.dataset.estado === 'en-construccion');
      const navegacion = await hoja.$$eval('nav a', (as) => as.map((a) => a.getAttribute('href')));
      assert.ok(navegacion.includes(pagina) && navegacion.includes('index.html'));
      assert.ok(!navegacion.some((href) => /carga\.html/i.test(href)), 'el menú enlaza la carga de datos');
      if (enConstruccion) {
        assert.ok(await hoja.isDisabled('#boton-calcular'));
        assert.deepEqual(errores, []);
        return;
      }
      await hoja.waitForFunction(() => document.getElementById('resultados').hidden === false
        || document.querySelectorAll('#problemas li').length > 0, null, { timeout: 90000 });
      await esperarQuieta(hoja);
      const vista = await leerVista(hoja);
      assert.deepEqual(vista.problemas, [], 'el ejemplo no tiene que dar problemas');
      assert.ok(vista.destacado, 'falta el resultado destacado');
      assert.ok(vista.filas > 0, 'la tabla está vacía');
      assert.ok(vista.trazos > 0, 'el gráfico no tiene trazos');
      if (vista.controles) {
        // "Final": la última fila animada, resaltada, con el texto del paso.
        await hoja.click('#paso-final');
        const final = await hoja.evaluate(() => ({
          texto: document.getElementById('paso-texto').textContent,
          fila: Array.from(document.querySelectorAll('#tabla tbody tr')).findIndex((tr) => tr.classList.contains('resaltada')),
          total: document.querySelectorAll('#tabla tbody tr').length,
        }));
        assert.ok(final.texto !== '' && final.fila >= 0);
        await hoja.click('#paso-inicio');
        const inicio = await hoja.evaluate(() => Array.from(document.querySelectorAll('#tabla tbody tr'))
          .findIndex((tr) => tr.classList.contains('resaltada')));
        assert.ok(inicio >= 0 && inicio <= final.fila);
      }
      assert.deepEqual(errores, []);
    });

    await control(nombre, pagina + ': un dato no válido marca su campo', async () => {
      const enConstruccion = await hoja.evaluate(() => document.body.dataset.estado === 'en-construccion');
      if (enConstruccion) {
        return;
      }
      // El primer campo de texto visible (no una expresión: un número).
      const id = await hoja.evaluate(() => {
        const campos = Array.from(document.querySelectorAll('#datos input[type="text"]'))
          .filter((c) => c.offsetParent !== null && c.getAttribute('inputmode') !== null);
        return campos.length === 0 ? null : campos[0].id;
      });
      assert.ok(id, 'no hay un campo numérico visible');
      await hoja.fill('#' + id, 'xyz');
      await hoja.click('#boton-calcular');
      await hoja.waitForFunction((i) => document.getElementById(i).getAttribute('aria-invalid') === 'true', id,
        { timeout: 30000 });
      await esperarQuieta(hoja);
      const conProblema = await leerVista(hoja);
      assert.ok(conProblema.problemas.length > 0);
      // Sin pasos, no queda el texto del paso de la corrida anterior; sin
      // filas, ni la tabla ni su título.
      if (!conProblema.controles) {
        assert.equal(conProblema.pasoTexto, '', 'quedó el texto del paso anterior');
      }
      assert.equal(conProblema.seccionTabla, conProblema.filas > 0, 'la tabla sin filas se ve (o al revés)');
      // "Volver al ejemplo", sin apretar "Calcular": vuelve a calcular solo.
      await hoja.click('button[type="reset"]');
      await hoja.waitForFunction((i) => document.getElementById(i).getAttribute('aria-invalid') === null, id,
        { timeout: 30000 });
      await esperarQuieta(hoja);
      const vista = await leerVista(hoja);
      assert.deepEqual(vista.problemas, []);
      assert.ok(vista.destacado && vista.filas > 0 && vista.seccionTabla);
      assert.ok(!vista.controles || vista.pasoTexto !== '', 'falta el texto del paso');
      assert.deepEqual(errores, []);
    });

    await control(nombre, pagina + ': el foco sigue en "Calcular" después de calcular', async () => {
      const enConstruccion = await hoja.evaluate(() => document.body.dataset.estado === 'en-construccion');
      if (enConstruccion) {
        return;
      }
      await esperarQuieta(hoja);
      // Con el teclado: el foco en el botón y Enter (el foco no se tiene
      // que ir al <body>).
      await hoja.focus('#boton-calcular');
      await hoja.keyboard.press('Enter');
      const durante = await hoja.evaluate(() => ({
        cola: document.body.dataset.cola,
        foco: document.activeElement?.id ?? null,
        marcado: document.getElementById('boton-calcular').getAttribute('aria-disabled'),
      }));
      // Si el cálculo sigue en curso, el botón está marcado y conserva el foco.
      if (durante.cola === 'trabajando') {
        assert.equal(durante.foco, 'boton-calcular', 'el foco se fue durante el cálculo');
        assert.equal(durante.marcado, 'true', 'el botón no está marcado como no disponible');
      }
      await esperarQuieta(hoja);
      assert.equal(await hoja.evaluate(() => document.activeElement?.id ?? null), 'boton-calcular',
        'el foco no quedó en "Calcular"');
      assert.equal(await hoja.getAttribute('#boton-calcular', 'aria-disabled'), null);
      assert.deepEqual(errores, []);
    });

    await control(nombre, pagina + ': al cambiar de método, el resultado es el del método elegido', async () => {
      const enConstruccion = await hoja.evaluate(() => document.body.dataset.estado === 'en-construccion');
      const opcionesMetodo = await hoja.$$eval('select[name="metodo"] option', (os) => os.map((o) => o.value));
      if (enConstruccion || opcionesMetodo.length < 2) {
        return;
      }
      await esperarQuieta(hoja);
      const elegido = await hoja.inputValue('select[name="metodo"]');
      const delEjemplo = await hoja.evaluate(FOTO);
      // Otro método: la página vuelve a calcular sola (no queda el
      // resultado del método anterior).
      await hoja.selectOption('select[name="metodo"]', opcionesMetodo.find((v) => v !== elegido));
      await esperarQuieta(hoja);
      const alCambiar = await hoja.evaluate(FOTO);
      // "Calcular" con el mismo formulario tiene que dar lo mismo que se ve.
      await hoja.click('#boton-calcular');
      await esperarQuieta(hoja);
      assert.equal(alCambiar, await hoja.evaluate(FOTO), 'después de cambiar de método se ve el resultado de otro');
      // "Volver al ejemplo" deja otra vez el método y el resultado del ejemplo.
      await hoja.click('button[type="reset"]');
      await esperarFoto(hoja, delEjemplo);
      assert.equal(await hoja.inputValue('select[name="metodo"]'), elegido);
      assert.deepEqual(errores, []);
    });
  }

  await control(nombre, 'ningún pedido a otro servidor', async () => {
    assert.deepEqual(externos, []);
  });
  await navegador.close();
}

servidor.close();
if (fallas > 0) {
  console.log(`${fallas} controles fallaron.`);
  process.exit(1);
}
console.log('Todas las pruebas de las unidades pasaron.');
