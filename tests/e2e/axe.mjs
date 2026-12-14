// axe.mjs — Revisión automática de accesibilidad con axe.
//
// Qué hace: sirve la carpeta del sitio armado (_site/) con un servidor HTTP
// local mínimo en 127.0.0.1 (como Pages, sin cabeceras COOP/COEP), abre
// cada página en Chromium y Firefox, en tema claro y oscuro, y corre axe con
// las reglas de WCAG 2.0, 2.1 y 2.2 niveles A y AA. Bloquea y anota todo
// pedido a otro servidor. Termina con código 1 si hay alguna violación,
// algún pedido externo, algún archivo local que no se encontró (404), algún
// error de la página o de la consola, alguna violación de la política de
// seguridad de contenido (cada página la trae en una etiqueta
// meta), o si una página con fórmulas (\( o \[ en su HTML) no tiene ninguna
// fórmula compuesta por MathJax: así un MathJax que no carga no pasa sin que
// nadie lo vea.
// axe detecta aproximadamente la mitad de los problemas; el resto se revisa
// a mano.
// Antes de analizar, espera a que la página esté quieta: MathJax compuesto,
// la cola de trabajo de la página (data-cola) en "quieta", con el resultado
// a la vista en las unidades, y ninguna transición corriendo.
//
// Uso (desde la raíz del repositorio, con npm ci hecho):
//   node tests/e2e/axe.mjs --carpeta _site [--paginas index.html]

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

// Navegadores de Playwright en la carpeta del repositorio (como en
// correr_entornos.mjs), salvo que ya venga fijada (en la CI).
if (!process.env.PLAYWRIGHT_BROWSERS_PATH) {
  process.env.PLAYWRIGHT_BROWSERS_PATH = path.resolve('.navegadores-playwright');
}
const { chromium, firefox } = await import('playwright');
const { default: AxeBuilder } = await import('@axe-core/playwright');

// Opciones de la línea de comandos (--nombre valor).
const opciones = { carpeta: '_site', paginas: 'index.html' };
for (let i = 2; i < process.argv.length; i += 2) {
  opciones[process.argv[i].replace(/^--/, '')] = process.argv[i + 1];
}
const raiz = path.resolve(opciones.carpeta);

// Tipos MIME de los archivos del sitio.
const TIPOS = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.py': 'text/plain; charset=utf-8',
  '.toml': 'text/plain; charset=utf-8', '.svg': 'image/svg+xml', '.wasm': 'application/wasm',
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

let problemas = 0;
for (const [nombre, tipo] of [['chromium', chromium], ['firefox', firefox]]) {
  const navegador = await tipo.launch();
  for (const tema of ['light', 'dark']) {
    const contexto = await navegador.newContext({ colorScheme: tema });
    // Violaciones de la política de seguridad de contenido, desde antes de
    // que corra cualquier script de la página.
    await contexto.addInitScript(() => {
      window.violacionesCsp = [];
      document.addEventListener('securitypolicyviolation', (evento) => {
        window.violacionesCsp.push(evento.effectiveDirective + ' ' + evento.blockedURI);
      });
    });
    // Todo pedido fuera del servidor local se bloquea y se anota.
    const externos = [];
    await contexto.route('**/*', (ruta) => {
      if (ruta.request().url().startsWith(origen + '/')) {
        ruta.continue();
      } else {
        externos.push(ruta.request().url());
        ruta.abort();
      }
    });
    for (const pagina of opciones.paginas.split(',')) {
      const hoja = await contexto.newPage();
      // Archivos locales que faltan y errores de la página o de la consola.
      const fallas = [];
      hoja.on('response', (respuesta) => {
        if (respuesta.status() >= 400) fallas.push(`${respuesta.status()} ${respuesta.url()}`);
      });
      hoja.on('pageerror', (error) => fallas.push(`error de la página: ${String(error).slice(0, 300)}`));
      hoja.on('console', (mensaje) => {
        if (mensaje.type() === 'error') fallas.push(`error en la consola: ${mensaje.text().slice(0, 300)}`);
      });
      await hoja.goto(`${origen}/${pagina}`);
      // Si la página usa MathJax, se espera a que termine de componer las
      // fórmulas (y a que tengan la voz), para revisar lo que ve el lector.
      await hoja.evaluate(() => window.MathJax?.startup?.promise ?? null);
      // Una página con fórmulas en su HTML tiene que terminar con al menos
      // una fórmula compuesta (mjx-container).
      const html = fs.readFileSync(path.join(raiz, pagina), 'utf8');
      if (html.includes('\\(') || html.includes('\\[')) {
        const formulas = await hoja.locator('mjx-container').count();
        if (formulas === 0) fallas.push('la página tiene fórmulas y MathJax no compuso ninguna');
      }
      // Se espera un momento más: el worker de voz de MathJax arranca después.
      await hoja.waitForTimeout(1500);
      // axe revisa la página quieta, como la ve quien la usa. Las páginas con
      // cola de trabajo (data-cola en el <body>: las unidades, que calculan su
      // ejemplo al abrirse, y la de carga) se esperan hasta que la cola esté
      // "quieta"; en las unidades, además, con el resultado o sus problemas a
      // la vista (o "en construcción", que no calcula). Sin esto, axe podía
      // medir el botón "Calcular" justo al terminar el cálculo, en la
      // transición de "no disponible" (opacidad 0,6) a disponible, y marcar
      // un contraste que la página quieta no tiene (por ejemplo, en dif_int.html).
      await hoja.waitForFunction(() => {
        const cuerpo = document.body;
        if (cuerpo.dataset.cola === undefined) {
          return true;
        }
        if (cuerpo.dataset.cola !== 'quieta') {
          return false;
        }
        const resultados = document.getElementById('resultados');
        return resultados === null || !resultados.hidden || cuerpo.dataset.estado === 'en-construccion'
          || document.querySelectorAll('#problemas li').length > 0;
      }, null, { timeout: 90000 });
      // Y que no quede ninguna transición ni animación de CSS corriendo (las
      // que se repiten sin fin no se esperan: no terminarían nunca).
      await hoja.waitForFunction(() => document.getAnimations().every((animacion) => animacion.playState !== 'running'
        || animacion.effect?.getTiming().iterations === Infinity), null, { timeout: 30000 });
      for (const violacion of await hoja.evaluate(() => window.violacionesCsp)) {
        fallas.push('violación de la CSP: ' + violacion);
      }
      for (const falla of fallas) {
        problemas += 1;
        console.log(`  FALLA ${nombre} ${tema} ${pagina}: ${falla}`);
      }
      const resultado = await new AxeBuilder({ page: hoja })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze();
      console.log(`${nombre} ${tema} ${pagina}: ${resultado.violations.length} violaciones, `
        + `${resultado.passes.length} reglas aprobadas, ${resultado.incomplete.length} para revisar a mano`);
      // Lo que axe no pudo decidir solo: se anota para la revisión manual.
      for (const dudoso of resultado.incomplete) {
        console.log(`  PARA REVISAR ${dudoso.id}: ${dudoso.help} (en ${dudoso.nodes.slice(0, 3).map((n) => n.target.join(' ')).join('; ')})`);
      }
      for (const violacion of resultado.violations) {
        problemas += 1;
        console.log(`  VIOLACIÓN ${violacion.id} (${violacion.impact}): ${violacion.help}`);
        for (const nodo of violacion.nodes.slice(0, 5)) {
          console.log(`    en ${nodo.target.join(' ')}`);
        }
      }
      await hoja.close();
    }
    if (externos.length > 0) {
      problemas += 1;
      console.log(`  PEDIDOS EXTERNOS BLOQUEADOS: ${externos.join(', ')}`);
    }
    await contexto.close();
  }
  await navegador.close();
}
servidor.close();
process.exit(problemas > 0 ? 1 : 0);
