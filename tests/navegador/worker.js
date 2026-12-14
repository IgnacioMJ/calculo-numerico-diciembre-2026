// worker.js — Prueba del worker propio en el navegador.
//
// Arranca el motor con js/motor.js, igual que el sitio (Pyodide directo en
// un worker de módulo, el paquete del motor del sello y el contrato),
// con el worker de prueba (worker-prueba.js), que además registra las
// operaciones de prueba y de medición (prueba_worker.py).
//
// Según ?prueba=…:
//   - casos, paridad, completa, limite: las pruebas de entornos, por el
//     despachador (operación prueba_entornos). Cada informe (texto JSON
//     armado por Python) va a window.informes y las mediciones de la página
//     a window.resumenJs, con la forma que espera comparar_entornos.py;
//   - tablas: tablas reales (<table> con encabezados) de 100 a
//     10.000 filas armadas con js/escribir.js: cuánto tarda armarlas,
//     pintarlas, ir al final y actualizar la página con la tabla puesta, y
//     cuánto se congela la página; el cambio de página de 1.000 filas; y el
//     camino del CSV (archivo → texto → worker → lectura con numeros.py).
//     También el simulador de carga y la lectura de una
//     tabla escrita o pegada (simular_carga y leer_tabla), de punta a punta,
//     y el CSV real (exportar_csv, común y para Excel, y leer_csv del
//     archivo común, con la comparación del ida y vuelta), el proyecto
//     .json (exportar_proyecto y abrir_proyecto, con el ida y vuelta y el
//     volver a guardar) y localStorage (js/almacen.js: guardar el proyecto,
//     cuánto entra y qué pasa con la cuota llena).
//     Van a window.mediciones;
//   - mediciones: las del worker (arranque, ida y vuelta, costo de ceder,
//     latidos, silencio, cancelación cooperativa y forzada, memoria
//     insuficiente, error interno, caída de Pyodide, sello de otra versión y
//     reinicio). Van a
//     window.mediciones; los números que manda Python llegan como texto y se
//     dejan así (los resume tests/navegador/resumir_mediciones.py).
// JavaScript no calcula ningún resultado del motor ni pasa números a texto
// para mostrarlos: solo mide tiempos (performance.now) y guarda lo que llega.

import { Motor } from '../js/motor.js';
import { SELLO } from '../js/sello.js';
import { escribirTexto, escribirAtributo } from '../js/escribir.js';
import * as almacen from '../js/almacen.js';

// Parámetros de la dirección.
const parametros = new URLSearchParams(location.search);
const PRUEBAS = ['limite', 'paridad', 'casos', 'mediciones', 'tablas'];
const prueba = PRUEBAS.includes(parametros.get('prueba')) ? parametros.get('prueba') : 'completa';

// Parámetros de cada pedido de la prueba de entornos, como texto (Python los valida).
const base = {
  cantidad: parametros.get('cantidad') ?? '100000',
  escala: parametros.get('escala') ?? '1',
  rendimiento: parametros.get('rendimiento') ?? '1',
  por_paso: parametros.get('por_paso') ?? '1000000',
  tope_pasos: parametros.get('tope_pasos') ?? '400',
};

// Lista de pedidos de la prueba de entornos según el tipo de prueba.
let pedidos = [];
let errorDeParametros = null;
if (prueba === 'limite') {
  pedidos = [{ ...base, tipo: 'limite' }, { ...base, tipo: 'chica' }];
} else if (prueba === 'paridad') {
  // El lote k usa la semilla 5000 + k (prueba_entornos.SEMILLA_LOTES).
  const lotes = parametros.get('lotes') ?? '18';
  if (/^[1-9][0-9]{0,2}$/.test(lotes)) {
    for (let k = 0; String(k) !== lotes; k += 1) {
      pedidos.push({ ...base, tipo: 'paridad', semilla: String(5000 + k) });
    }
  } else {
    errorDeParametros = `cantidad de lotes no válida: ${lotes}`;
  }
} else if (prueba === 'completa') {
  pedidos = parametros.get('pedidos') === '1'
    ? [{ ...base, tipo: 'completa' }]
    : [{ ...base, tipo: 'completa' }, { ...base, tipo: 'completa' }];
}

const estado = document.getElementById('estado');

// Lo que lee Playwright al terminar.
window.informes = [];
const resumen = {
  entorno: 'py', modo: 'worker', prueba,
  msArranque: null,
  msPedidos: [],
  bloqueoArranqueMs: null,
  bloqueoPedidosMs: null,
  latidos: 0,
  errores: [],
  pedidosEsperados: null,
  estadosDelMotor: [],     // cambios de estado de js/motor.js, con su momento
};
window.resumenJs = resumen;
if (errorDeParametros !== null) resumen.errores.push(errorDeParametros);

// Latido del hilo principal cada 50 ms: el mayor hueco entre latidos mide
// cuánto estuvo congelada la página (incluye los 50 ms del intervalo).
let ultimoLatido = performance.now();
let mayorHueco = 0;
const latido = setInterval(() => {
  const ahora = performance.now();
  mayorHueco = Math.max(mayorHueco, ahora - ultimoLatido);
  ultimoLatido = ahora;
  resumen.latidos += 1;
}, 50);

window.addEventListener('error', (evento) => resumen.errores.push(String(evento.message)));
window.addEventListener('unhandledrejection', (evento) => resumen.errores.push(String(evento.reason)));

// Marca para Playwright: terminó (con éxito o con fallo).
function terminar(texto) {
  clearInterval(latido);
  estado.textContent = texto;
  estado.setAttribute('data-listo', '1');
}

// Registro de los mensajes del worker (js/motor.js anota { t, tipo }).
const registro = [];

// Crea un Motor con el worker de prueba. opciones: las de js/motor.js.
function crearMotor(opciones = {}) {
  return new Motor({
    urlWorker: './worker-prueba.js',
    sello: SELLO,
    registro,
    alEstado: (nombre, detalle) => resumen.estadosDelMotor.push({ t: performance.now(), estado: nombre, detalle }),
    ...opciones,
  });
}

// Espera ms milisegundos.
function esperar(ms) {
  return new Promise((resolver) => setTimeout(resolver, ms));
}

// ---------------------------------------------------------------------------
// Pruebas de entornos por el worker propio
// ---------------------------------------------------------------------------

// Pedido de los casos del motor: el índice y el texto de cada archivo.
async function pedidoDeCasos() {
  const indice = await (await fetch('./casos/indice.json')).json();
  const archivos = {};
  for (const nombre of indice) {
    archivos[nombre] = await (await fetch(`./casos/${nombre}`)).text();
  }
  return { ...base, tipo: 'casos', archivos };
}

async function correrPruebasBase() {
  const motor = crearMotor();
  estado.textContent = 'Arrancando el worker…';
  const arranco = await motor.arrancar();
  resumen.msArranque = performance.now();
  resumen.bloqueoArranqueMs = mayorHueco;
  mayorHueco = 0;
  if (!arranco) {
    resumen.errores.push(`no arrancó el worker: ${JSON.stringify(resumen.estadosDelMotor.at(-1))}`);
    terminar('El worker no arrancó.');
    return;
  }
  try {
    if (prueba === 'casos') {
      pedidos = [await pedidoDeCasos()];
    }
    resumen.pedidosEsperados = pedidos.length;
    for (let i = 0; i < pedidos.length; i += 1) {
      estado.textContent = `Corriendo el pedido ${i + 1} de ${pedidos.length}…`;
      const inicio = performance.now();
      const respuesta = await motor.pedir('prueba_entornos', pedidos[i]);
      resumen.msPedidos.push(performance.now() - inicio);
      if (respuesta.tipo === 'resultado') {
        window.informes.push(respuesta.datos.informe);
      } else {
        // Un error del despachador (por ejemplo, memoria insuficiente) se
        // guarda como informe con fallo, con la respuesta tal cual.
        window.informes.push(JSON.stringify({ fallo: respuesta.tipo, detalle: JSON.stringify(respuesta.datos), modo: 'worker' }));
      }
    }
    resumen.bloqueoPedidosMs = mayorHueco;
    terminar('Prueba terminada.');
  } catch (error) {
    resumen.errores.push(String(error));
    resumen.bloqueoPedidosMs = mayorHueco;
    terminar('La prueba falló.');
  }
  motor.destruir();
}

// ---------------------------------------------------------------------------
// Mediciones del worker
// ---------------------------------------------------------------------------

// Señales (latido o avance) del registro entre dos momentos, y el mayor
// hueco entre ellas, contando desde 'desde' hasta 'hasta'.
function senalesEntre(desde, hasta) {
  // Estrictamente después de 'desde': Firefox redondea performance.now() al
  // milisegundo, y las últimas señales del pedido anterior (que llegan
  // antes de su respuesta final) pueden caer en el mismo milisegundo en que
  // empieza el pedido siguiente. Las señales propias del pedido llegan
  // recién después de la primera cesión (unos 100 ms).
  const momentos = registro
    .filter((r) => r.t > desde && r.t <= hasta && (r.tipo === 'latido' || r.tipo === 'avance'))
    .map((r) => r.t);
  let mayor = 0;
  let anterior = desde;
  for (const t of [...momentos, hasta]) {
    mayor = Math.max(mayor, t - anterior);
    anterior = t;
  }
  return { senales: momentos.length, mayorHuecoMs: mayor, primeraMs: momentos.length > 0 ? momentos[0] - desde : null };
}

// Un pedido con su duración vista desde la página.
async function medirPedido(motor, tipo, datos) {
  const inicio = performance.now();
  const respuesta = await motor.pedir(tipo, datos);
  const fin = performance.now();
  return { respuesta, inicio, fin, ms: fin - inicio };
}

// Ida y vuelta mínima: leer un número, comprobando el valor.
async function eco(motor) {
  const { respuesta, ms } = await medirPedido(motor, 'leer_numero', { texto: '0,1', separador: ',' });
  return { ms, bien: respuesta.tipo === 'resultado' && respuesta.datos.valor === '0,1' };
}

// Momento del primer estado 'nombre' del motor después de 'desde'.
function estadoDespues(nombre, desde) {
  const encontrado = resumen.estadosDelMotor.find((e) => e.estado === nombre && e.t >= desde);
  return encontrado === undefined ? null : encontrado.t;
}

async function correrMediciones() {
  const m = { agente: navigator.userAgent, sello: SELLO };
  window.mediciones = m;

  // 1. Arranque en frío (el servidor de la prueba manda no-store: cada vez
  //    se bajan y se compilan Pyodide y el motor de nuevo).
  estado.textContent = 'Midiendo el arranque…';
  m.arranques = [];
  for (let i = 0; i < 3; i += 1) {
    const motor = crearMotor();
    const inicio = performance.now();
    const arranco = await motor.arrancar();
    m.arranques.push({ arranco, ms: performance.now() - inicio, bloqueoPaginaMs: mayorHueco });
    mayorHueco = 0;
    motor.destruir();
  }

  // El resto, con un solo motor (silencio corto para medirlo).
  const motor = crearMotor({ silencioMs: 1000, esperaCancelarMs: 2000 });
  await motor.arrancar();

  // 2. Ida y vuelta mínima (20 pedidos).
  estado.textContent = 'Midiendo la ida y vuelta…';
  m.ecos = [];
  for (let i = 0; i < 20; i += 1) {
    m.ecos.push(await eco(motor));
  }

  // 3. Costo de ceder: 200.000 pasos de 10 unidades en cada modo, 3 veces
  //    (con 'cada_paso', 2000 pasos que ceden de verdad cada uno).
  estado.textContent = 'Midiendo el costo de ceder…';
  m.ceder = [];
  for (let vez = 0; vez < 3; vez += 1) {
    for (const modo of ['sin', 'reloj_js', 'reloj_python', 'toca', 'await_ceder', 'cada_paso']) {
      const pasos = modo === 'cada_paso' ? '2000' : '200000';
      const { respuesta, ms } = await medirPedido(motor, 'medir_ceder', { pasos, trabajo: '10', modo });
      m.ceder.push({ modo, pasos, msPagina: ms, ...respuesta.datos, tipo: respuesta.tipo });
    }
  }

  // 4. Latidos mientras el worker calcula 3 s cediendo, y 5. mensajes de un
  //    bucle síncrono que manda latidos sin ceder (¿llegan mientras sigue?).
  estado.textContent = 'Midiendo los latidos…';
  m.latidos = {};
  for (const modo of ['ceder', 'enviar']) {
    const { respuesta, inicio, fin, ms } = await medirPedido(motor, 'medir_bloqueo', { ms: '3000', modo });
    m.latidos[modo] = { ms, tipo: respuesta.tipo, ...senalesEntre(inicio, fin) };
  }

  // 6. Silencio: 3 s sin ceder; con silencioMs = 1000, el motor avisa.
  estado.textContent = 'Midiendo el silencio…';
  {
    const { respuesta, inicio, fin, ms } = await medirPedido(motor, 'medir_bloqueo', { ms: '3000', modo: 'sin' });
    const silencio = estadoDespues('silencio', inicio);
    m.silencio = { ms, tipo: respuesta.tipo, avisoMs: silencio === null ? null : silencio - inicio, ...senalesEntre(inicio, fin) };
  }

  // 7. Cancelación cooperativa (10 veces): calcula cediendo y se cancela a
  //    los 500 + 13·i ms, para caer en distintos momentos entre dos
  //    cesiones; se mide desde cancelar() hasta la respuesta. 'fase' es el
  //    tiempo desde la última señal del worker: si la cancelación se ve en
  //    la primera cesión que sigue, ms + fase ronda los 100 ms; si se ve en
  //    la segunda, los 200 ms.
  estado.textContent = 'Midiendo la cancelación cooperativa…';
  m.cancelacion = [];
  for (let i = 0; i < 10; i += 1) {
    const promesa = motor.pedir('medir_bloqueo', { ms: '60000', modo: 'ceder' });
    await esperar(500 + 13 * i);
    const inicio = performance.now();
    const fase = inicio - motor.ultimaSenal;
    motor.cancelar();
    const respuesta = await promesa;
    m.cancelacion.push({ ms: performance.now() - inicio, fase, tipo: respuesta.tipo,
      deLaPagina: respuesta.deLaPagina === true });
  }
  m.ecoDespuesDeCancelar = await eco(motor);

  // 8. Reinicio a pedido (3 veces), antes de la prueba de memoria:
  //    terminar el worker y esperar "listo".
  estado.textContent = 'Midiendo el reinicio…';
  m.reinicios = [];
  for (let i = 0; i < 3; i += 1) {
    const inicio = performance.now();
    const arranco = await motor.reiniciar();
    m.reinicios.push({ arranco, ms: performance.now() - inicio });
  }

  // 9. Cancelación forzada: calcula sin ceder; a los 500 ms se cancela, la
  //    página espera 2 s, termina el worker y crea uno nuevo.
  estado.textContent = 'Midiendo la cancelación forzada…';
  {
    const promesa = motor.pedir('medir_bloqueo', { ms: '20000', modo: 'sin' });
    await esperar(500);
    const inicio = performance.now();
    motor.cancelar();
    const respuesta = await promesa;
    const cancelado = performance.now();
    await motor.listo;
    const listo = performance.now();
    m.forzada = {
      msHastaCancelado: cancelado - inicio,
      tipo: respuesta.tipo,
      forzado: respuesta.datos.forzado === true,
      msReinicio: listo - cancelado,
      eco: await eco(motor),
    };
  }

  // 10. Memoria insuficiente provocada a propósito: respuesta mínima,
  //    descartar = true y worker nuevo.
  estado.textContent = 'Midiendo la memoria insuficiente…';
  {
    const { respuesta, fin, ms } = await medirPedido(motor, 'provocar_memoria', {});
    await motor.listo;
    const problema = respuesta.tipo === 'error' ? respuesta.datos.problemas[0] : null;
    m.memoria = {
      ms,
      tipo: respuesta.tipo,
      codigo: problema === null ? null : problema.codigo,
      mensaje: problema === null ? null : problema.mensaje,
      descartar: respuesta.datos.descartar === true,
      msReinicio: performance.now() - fin,
      eco: await eco(motor),
    };
  }

  // 11. Error interno provocado a propósito: el worker sigue.
  estado.textContent = 'Midiendo el error interno…';
  {
    const { respuesta } = await medirPedido(motor, 'provocar_excepcion', {});
    const problema = respuesta.tipo === 'error' ? respuesta.datos.problemas[0] : null;
    m.errorInterno = {
      tipo: respuesta.tipo,
      codigo: problema === null ? null : problema.codigo,
      detalleConExcepcion: problema !== null && problema.detalle.includes('ZeroDivisionError'),
      descartar: respuesta.datos.descartar === true,
      eco: await eco(motor),
    };
  }

  // 11 bis. Pyodide caído a propósito: json.loads con 100.000 listas
  //    anidadas desborda la pila de WebAssembly. El worker lo nota y avisa
  //    enseguida; la página responde "error interno" sin esperar el aviso
  //    de silencio, y crea un worker nuevo.
  estado.textContent = 'Midiendo la caída de Pyodide…';
  {
    const desde = performance.now();
    const { respuesta, fin, ms } = await medirPedido(motor, 'provocar_caida', {});
    const arranco = await motor.listo;
    const problema = respuesta.tipo === 'error' ? respuesta.datos.problemas[0] : null;
    m.caida = {
      ms,
      deLaPagina: respuesta.deLaPagina === true,
      codigo: problema === null ? null : problema.codigo,
      mensaje: problema === null ? null : problema.mensaje,
      descartar: respuesta.datos.descartar === true,
      silencio: estadoDespues('silencio', desde) !== null,
      arranco,
      msReinicio: performance.now() - fin,
      eco: await eco(motor),
    };
  }

  // 12. Reinicio después de la prueba de memoria (3 veces).
  m.reiniciosDespuesDeMemoria = [];
  for (let i = 0; i < 3; i += 1) {
    const inicio = performance.now();
    const arranco = await motor.reiniciar();
    m.reiniciosDespuesDeMemoria.push({ arranco, ms: performance.now() - inicio });
  }
  m.ecoFinal = await eco(motor);
  motor.destruir();

  // 13. Arranque trabado: un worker que nunca contesta. Con
  //     arranqueLentoMs = 1000, el motor avisa 'arranque lento' (y no
  //     termina el worker por su cuenta).
  {
    const estados = [];
    const mudo = new Motor({
      urlWorker: './worker-mudo.js', sello: SELLO, arranqueLentoMs: 1000,
      alEstado: (nombre) => estados.push({ t: performance.now(), estado: nombre }),
    });
    const inicio = performance.now();
    mudo.arrancar();
    await esperar(2000);
    const aviso = estados.find((e) => e.estado === 'arranque lento');
    m.arranqueLento = {
      avisoMs: aviso === undefined ? null : aviso.t - inicio,
      estados: estados.map((e) => e.estado),
    };
    mudo.destruir();
  }

  // 14. Una página de otra versión: pide un sello que no está publicado.
  //     El worker no encuentra el paquete y la página avisa, sin reintentar.
  estado.textContent = 'Probando un sello de otra versión…';
  {
    const desde = performance.now();
    const otro = crearMotor({ sello: 'otra-version' });
    const arranco = await otro.arrancar();
    const falla = resumen.estadosDelMotor.find((e) => e.estado === 'falla' && e.t >= desde);
    m.selloDistinto = { arranco, falla: falla === undefined ? null : falla.detalle };
    otro.destruir();
  }

  // Mensajes del registro que no cumplían el contrato (tiene que ser 0).
  m.fueraDelContrato = registro.filter((r) => r.tipo === 'fuera del contrato').length;
  terminar('Prueba terminada.');
}

// ---------------------------------------------------------------------------
// Tablas y CSV
// ---------------------------------------------------------------------------

// Encabezados de la tabla de juguete (como los de una tabla de iteraciones).
const ENCABEZADOS = ['Iteración', 'x_k', 'x_(k+1)', '|x_(k+1) − x_k|', 'Error relativo', 'Sigue'];

// Espera dos cuadros: el segundo empieza cuando el primero ya se pintó.
function dosCuadros() {
  return new Promise((resolver) => requestAnimationFrame(() => requestAnimationFrame(resolver)));
}

// Arma una <table> real con las filas (textos) dentro de 'contenedor'.
function armarTabla(contenedor, filas, titulo) {
  const tabla = document.createElement('table');
  const leyenda = document.createElement('caption');
  escribirTexto(leyenda, titulo);
  tabla.appendChild(leyenda);
  const cabeza = document.createElement('thead');
  const filaCabeza = document.createElement('tr');
  for (const texto of ENCABEZADOS) {
    const celda = document.createElement('th');
    escribirAtributo(celda, 'scope', 'col');
    escribirTexto(celda, texto);
    filaCabeza.appendChild(celda);
  }
  cabeza.appendChild(filaCabeza);
  tabla.appendChild(cabeza);
  const cuerpo = document.createElement('tbody');
  for (const fila of filas) {
    const tr = document.createElement('tr');
    for (let j = 0; j < fila.length; j += 1) {
      const celda = document.createElement(j === 0 ? 'th' : 'td');
      if (j === 0) escribirAtributo(celda, 'scope', 'row');
      escribirTexto(celda, fila[j]);
      tr.appendChild(celda);
    }
    cuerpo.appendChild(tr);
  }
  tabla.appendChild(cuerpo);
  contenedor.replaceChildren(tabla);
  return tabla;
}

async function correrTablas() {
  const m = { agente: navigator.userAgent, sello: SELLO, tablas: [], paginas: [], csv: [] };
  window.mediciones = m;
  const motor = crearMotor();
  await motor.arrancar();
  const contenedor = document.getElementById('tabla');

  // 1. Una sola tabla con todas las filas, de 100 a 10.000.
  for (const cantidad of ['100', '500', '1000', '2000', '5000', '10000']) {
    estado.textContent = 'Midiendo una tabla de ' + cantidad + ' filas…';
    const pedido = await medirPedido(motor, 'filas_de_prueba', { filas: cantidad, separador: ',' });
    const filas = pedido.respuesta.datos.filas;
    await dosCuadros();
    mayorHueco = 0;
    const t0 = performance.now();
    const tabla = armarTabla(contenedor, filas, 'Tabla de prueba de ' + cantidad + ' filas');
    const alto = tabla.offsetHeight;
    const t1 = performance.now();
    await dosCuadros();
    const t2 = performance.now();
    window.scrollTo(0, document.body.scrollHeight);
    await dosCuadros();
    const t3 = performance.now();
    // Un cambio chico con la tabla puesta (como escribir un mensaje de estado).
    escribirTexto(estado, 'Tabla de ' + cantidad + ' filas puesta.');
    await dosCuadros();
    const t4 = performance.now();
    window.scrollTo(0, 0);
    m.tablas.push({
      filas: cantidad, pedidoMs: pedido.ms, pythonMs: pedido.respuesta.datos.ms,
      armarMs: t1 - t0, pintarMs: t2 - t1, irAlFinalMs: t3 - t2, cambioChicoMs: t4 - t3,
      mayorHuecoMs: mayorHueco, altoPx: alto, celdas: contenedor.querySelectorAll('td, th').length,
    });
    contenedor.replaceChildren();
    await dosCuadros();
  }

  // 2. Páginas de 1.000 filas: cambiar de página 5 veces (de una tabla de 5.000).
  {
    const pedido = await medirPedido(motor, 'filas_de_prueba', { filas: '5000', separador: ',' });
    const todas = pedido.respuesta.datos.filas;
    for (let p = 0; p < 5; p += 1) {
      await dosCuadros();
      mayorHueco = 0;
      const t0 = performance.now();
      armarTabla(contenedor, todas.slice(p * 1000, (p + 1) * 1000), 'Página de prueba');
      await dosCuadros();
      m.paginas.push({ ms: performance.now() - t0, mayorHuecoMs: mayorHueco });
    }
    contenedor.replaceChildren();
  }

  // 3. El camino del CSV: Python arma el texto (para no pasar números a texto
  //    en JavaScript), la página lo pone en un archivo, lo lee como lo haría
  //    con el que elige el usuario (File → bytes → UTF-8) y lo manda al worker.
  //    El último es el más grande que admiten los topes del sitio (10.000 filas
  //    de 50 columnas); el de 100.000 filas los pasa, solo para medir.
  for (const [cantidad, columnas] of [['1000', '2'], ['10000', '2'], ['100000', '2'], ['10000', '10'], ['10000', '50']]) {
    estado.textContent = 'Midiendo un CSV de ' + cantidad + ' filas…';
    const armado = await medirPedido(motor, 'csv_de_prueba', {
      filas: cantidad, columnas, separador: ',', delimitador: ';',
    });
    const archivo = new File([armado.respuesta.datos.texto], 'datos.csv', { type: 'text/csv' });
    await dosCuadros();
    mayorHueco = 0;
    const t0 = performance.now();
    const bytes = await archivo.arrayBuffer();
    const texto = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    const t1 = performance.now();
    const lectura = await medirPedido(motor, 'medir_csv', { texto, separador: ',', delimitador: ';' });
    m.csv.push({
      filas: cantidad, columnas, bytes: archivo.size, leerArchivoMs: t1 - t0,
      pedidoMs: lectura.ms, tipo: lectura.respuesta.tipo, ...lectura.respuesta.datos,
      mayorHuecoMs: mayorHueco,
    });
  }

  // 4. El simulador de carga y la lectura de una tabla escrita
  //    o pegada, de punta a punta (pedido → worker → respuesta), con el
  //    tamaño de la respuesta y el mayor congelamiento de la página. La serie
  //    usa todos los componentes; la tabla que se lee son sus textos, tal
  //    como llegaron (las celdas del hueco quedan vacías). La última repite
  //    49 veces la columna de valores: 10.000 × 50, el tope del sitio.
  m.carga = [];
  for (const puntos of ['1000', '10000']) {
    estado.textContent = 'Midiendo el simulador con ' + puntos + ' puntos…';
    const parametrosCarga = {
      puntos, t0: '0', paso: '1', unidad_t: 'min', unidad: 'req/s', base: '50',
      tendencia: 'exponencial', tasa: '0,0001', estacionalidad: true, amplitud: '10', fase: '0',
      ruido: true, desvio: '2', semilla: '42', contador: true,
      picos: [{ inicio: '100', duracion: '30', altura: '40' }],
      huecos: [{ desde: '500', hasta: '509' }], reinicios: ['700'],
    };
    await dosCuadros();
    mayorHueco = 0;
    const simulacion = await medirPedido(motor, 'simular_carga', { separador: ',', parametros: parametrosCarga });
    m.carga.push({
      operacion: 'simular_carga', filas: puntos, columnas: '3', pedidoMs: simulacion.ms,
      tipo: simulacion.respuesta.tipo,
      bytesRespuesta: new TextEncoder().encode(JSON.stringify(simulacion.respuesta)).length,
      problemas: simulacion.respuesta.datos.problemas.map((p) => p.codigo), mayorHuecoMs: mayorHueco,
    });
    const leidas = simulacion.respuesta.datos.columnas;
    const tablas = [leidas];
    if (puntos === '10000') {
      // 10.000 × 50: t y 49 copias de la columna de valores.
      tablas.push([leidas[0]].concat(Array(49).fill(leidas[1])));
    }
    for (const columnas of tablas) {
      const pedidoTabla = {
        separador: ',', tipo: 'serie temporal',
        columnas: columnas.map((c) => ({
          nombre: c.nombre, unidad: c.unidad, contador: c.contador,
          celdas: c.valores, origenes: c.origenes,
        })),
      };
      await dosCuadros();
      mayorHueco = 0;
      const lectura = await medirPedido(motor, 'leer_tabla', pedidoTabla);
      m.carga.push({
        operacion: 'leer_tabla', filas: puntos, columnas: String(columnas.length), pedidoMs: lectura.ms,
        tipo: lectura.respuesta.tipo, bytesPedido: new TextEncoder().encode(JSON.stringify(pedidoTabla)).length,
        problemas: lectura.respuesta.datos.problemas.map((p) => p.codigo), mayorHuecoMs: mayorHueco,
      });
      // 5. El CSV, por el camino real: la página manda sus textos y
      //    exporta (común y para Excel); el archivo común se vuelve a leer
      //    como uno elegido por el usuario (File, arrayBuffer y TextDecoder
      //    con fatal) y se compara con la tabla de la página: las mismas
      //    marcas de contador y los mismos textos de valores (la
      //    cadena más corta de ida y vuelta son los mismos bits).
      const pedidoExportar = {
        separador: ',', tipo: 'serie temporal', exportacion: 'común',
        columnas: columnas.map((c) => ({
          nombre: c.nombre, unidad: c.unidad, contador: c.contador, celdas: c.valores, origenes: c.origenes,
          procedencias: c.procedencias,
        })),
      };
      await dosCuadros();
      mayorHueco = 0;
      const exportada = await medirPedido(motor, 'exportar_csv', pedidoExportar);
      const huecoExportar = mayorHueco;
      const textoComun = exportada.respuesta.datos.texto;
      const inicioArchivo = performance.now();
      const archivoCsv = new File([textoComun], 'datos.csv', { type: 'text/csv' });
      const decodificado = new TextDecoder('utf-8', { fatal: true }).decode(await archivoCsv.arrayBuffer());
      const archivoMs = performance.now() - inicioArchivo;
      await dosCuadros();
      mayorHueco = 0;
      const pedidoLeer = {
        separador: ',', texto: decodificado, delimitador: ';', separador_csv: '.', encabezado: true,
        tipo: 'tabla x-y', codificacion: 'UTF-8',
      };
      const leidaCsv = await medirPedido(motor, 'leer_csv', pedidoLeer);
      const columnasLeidas = leidaCsv.respuesta.datos.columnas;
      const igual = columnasLeidas.length === columnas.length && columnas.every((c, j) =>
        JSON.stringify([c.nombre, c.unidad, c.contador, c.valores, c.origenes, c.procedencias]) ===
        JSON.stringify([columnasLeidas[j].nombre, columnasLeidas[j].unidad, columnasLeidas[j].contador,
          columnasLeidas[j].valores, columnasLeidas[j].origenes, columnasLeidas[j].procedencias]));
      const huecoLeer = mayorHueco;
      const pedidoExcel = Object.assign({}, pedidoExportar, {
        exportacion: 'para Excel', delimitador: ';', separador_csv: ',',
      });
      await dosCuadros();
      mayorHueco = 0;
      const excel = await medirPedido(motor, 'exportar_csv', pedidoExcel);
      m.carga.push({
        operacion: 'csv', filas: puntos, columnas: String(columnas.length),
        exportarMs: exportada.ms, mayorHuecoExportarMs: huecoExportar, tipoExportar: exportada.respuesta.tipo,
        bytesArchivo: archivoCsv.size, archivoMs,
        leerMs: leidaCsv.ms, mayorHuecoLeerMs: huecoLeer, tipoLeer: leidaCsv.respuesta.tipo,
        problemasLeer: leidaCsv.respuesta.datos.problemas.map((p) => p.codigo),
        bytesRespuestaLeer: new TextEncoder().encode(JSON.stringify(leidaCsv.respuesta)).length,
        idaYVueltaIgual: igual,
        excelMs: excel.ms, mayorHuecoExcelMs: mayorHueco, tipoExcel: excel.respuesta.tipo,
        avisosExcel: excel.respuesta.datos.problemas.map((p) => p.codigo),
      });
      // 6. El proyecto .json, por el camino real: la página manda sus
      //    textos y guarda; el texto se abre como un archivo elegido por el
      //    usuario y se compara con la tabla de la página (las mismas
      //    marcas de contador, textos, orígenes y procedencias); volver a
      //    guardar lo abierto da
      //    el mismo texto, carácter por carácter. Después se guarda en
      //    localStorage y se lee de vuelta.
      const pedidoProyecto = {
        separador: ',', tipo: 'serie temporal', descripcion: 'prueba del navegador',
        columnas: pedidoExportar.columnas,
      };
      await dosCuadros();
      mayorHueco = 0;
      const guardado = await medirPedido(motor, 'exportar_proyecto', pedidoProyecto);
      const huecoGuardar = mayorHueco;
      const textoProyecto = guardado.respuesta.datos.texto;
      const archivoProyecto = new File([textoProyecto], 'proyecto.json', { type: 'application/json' });
      const decodificadoProyecto = new TextDecoder('utf-8', { fatal: true })
        .decode(await archivoProyecto.arrayBuffer());
      await dosCuadros();
      mayorHueco = 0;
      const abierto = await medirPedido(motor, 'abrir_proyecto', { separador: ',', texto: decodificadoProyecto });
      const huecoAbrir = mayorHueco;
      const columnasAbiertas = abierto.respuesta.datos.columnas;
      const igualProyecto = columnasAbiertas.length === columnas.length && columnas.every((c, j) =>
        JSON.stringify([c.nombre, c.unidad, c.contador, c.valores, c.origenes, c.procedencias]) ===
        JSON.stringify([columnasAbiertas[j].nombre, columnasAbiertas[j].unidad, columnasAbiertas[j].contador,
          columnasAbiertas[j].valores, columnasAbiertas[j].origenes, columnasAbiertas[j].procedencias]));
      await dosCuadros();
      mayorHueco = 0;
      const deNuevo = await medirPedido(motor, 'exportar_proyecto', {
        separador: ',', tipo: abierto.respuesta.datos.tipo, descripcion: abierto.respuesta.datos.descripcion,
        columnas: columnasAbiertas.map((c) => ({
          nombre: c.nombre, unidad: c.unidad, contador: c.contador, celdas: c.valores, origenes: c.origenes,
          procedencias: c.procedencias,
        })),
      });
      // localStorage: guardar el texto, leerlo y compararlo.
      const inicioGuardar = performance.now();
      const enAlmacen = almacen.guardar(almacen.CLAVE_PROYECTO, textoProyecto);
      const guardarAlmacenMs = performance.now() - inicioGuardar;
      const inicioLeer = performance.now();
      const leidoAlmacen = almacen.leer(almacen.CLAVE_PROYECTO);
      const leerAlmacenMs = performance.now() - inicioLeer;
      m.carga.push({
        operacion: 'proyecto', filas: puntos, columnas: String(columnas.length),
        guardarMs: guardado.ms, mayorHuecoGuardarMs: huecoGuardar, tipoGuardar: guardado.respuesta.tipo,
        problemasGuardar: guardado.respuesta.datos.problemas.map((p) => p.codigo),
        caracteres: String(textoProyecto.length), bytesArchivo: archivoProyecto.size,
        abrirMs: abierto.ms, mayorHuecoAbrirMs: huecoAbrir, tipoAbrir: abierto.respuesta.tipo,
        problemasAbrir: abierto.respuesta.datos.problemas.map((p) => p.codigo),
        idaYVueltaIgual: igualProyecto,
        volverAGuardarIgual: deNuevo.respuesta.tipo === 'resultado' && deNuevo.respuesta.datos.texto === textoProyecto,
        volverAGuardarMs: deNuevo.ms,
        almacenGuardar: enAlmacen.ok ? 'ok' : enAlmacen.motivo, guardarAlmacenMs,
        almacenLeerIgual: leidoAlmacen.ok && leidoAlmacen.texto === (enAlmacen.ok ? textoProyecto : null),
        leerAlmacenMs,
      });
      almacen.borrar(almacen.CLAVE_PROYECTO);
    }
  }
  // 7. La cuota de localStorage: cuántos caracteres entran en un solo
  //    texto (búsqueda binaria con textos ASCII), y qué pasa al llenarla: lo
  //    guardado antes con la misma clave tiene que quedar como estaba.
  estado.textContent = 'Midiendo la cuota de localStorage…';
  let entra = 0;
  let noEntra = 64 * 1024 * 1024;
  let motivoNoEntra = '';
  while (noEntra - entra > 1024) {
    const medio = Math.floor((entra + noEntra) / 2);
    const intento = almacen.guardar('cuota', 'x'.repeat(medio));
    almacen.borrar('cuota');
    if (intento.ok) {
      entra = medio;
    } else {
      noEntra = medio;
      motivoNoEntra = intento.motivo;
    }
  }
  const previo = 'guardado antes de llenar la cuota';
  const guardadoPrevio = almacen.guardar(almacen.CLAVE_PROYECTO, previo);
  const llenar = almacen.guardar(almacen.CLAVE_PROYECTO, 'x'.repeat(noEntra));
  const despues = almacen.leer(almacen.CLAVE_PROYECTO);
  almacen.borrar(almacen.CLAVE_PROYECTO);
  const quedan = [];
  for (let k = 0; k < localStorage.length; k += 1) {
    quedan.push(localStorage.key(k));
  }
  m.almacen = {
    caracteresQueEntran: String(entra), caracteresQueNoEntran: String(noEntra), motivoNoEntra,
    guardadoPrevio: guardadoPrevio.ok, motivoAlLlenar: llenar.ok ? 'ok' : llenar.motivo,
    previoIntacto: despues.ok && despues.texto === previo, clavesQueQuedan: quedan,
  };
  motor.destruir();
  terminar('Prueba terminada.');
}

try {
  if (prueba === 'mediciones') {
    await correrMediciones();
  } else if (prueba === 'tablas') {
    await correrTablas();
  } else {
    await correrPruebasBase();
  }
} catch (error) {
  resumen.errores.push(String(error));
  terminar('La prueba falló.');
}
