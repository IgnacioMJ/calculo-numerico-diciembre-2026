// carga.js — Lógica de la página de carga de datos (carga.html).
//
// Qué hace:
//   - arranca el motor (js/motor.js) y manda sus pedidos de a uno, en una
//     cola: la tabla, el simulador, los archivos y el guardado comparten el
//     mismo worker, que atiende un pedido por vez;
//   - muestra el avance, el botón de cancelar y las preguntas de silencio y
//     de arranque lento;
//   - revisa la tabla un rato después de cada cambio (leer_tabla) y lista
//     sus problemas con un botón para ir a la celda;
//   - después de cada revisión arma el texto del proyecto (exportar_proyecto)
//     y, al salir de la página, lo guarda en este navegador si sigue al día
//     y hay trabajo sin guardar. Si la revisión
//     dice que el proyecto no puede entrar en el navegador, no lo arma y lo
//     avisa;
//   - el simulador de carga, con su vista previa en vivo (un gráfico
//     por columna, que se actualiza un rato después de cada cambio de los
//     parámetros), la importación de un CSV con su confirmación,
//     el pegado de varias celdas con su confirmación, abrir un proyecto (de
//     un archivo, de este navegador o de los ejemplos), exportar el CSV
//     común y el de Excel, bajar el proyecto y cambiar el separador decimal
//     de la página sin cambiar ningún valor;
//   - el estado de la página (#estado) dice siempre lo que hizo la última
//     acción, y al reemplazar la tabla se borran los resultados de antes,
//     los avisos de la serie simulada antes y la descripción del proyecto
//     (si la tabla o la descripción tienen algo, antes se pregunta).
// No convierte números a texto: todos los textos con números llegan
// armados desde Python; acá solo se juntan textos y se comparan. Escribe en
// el documento solo con js/escribir.js.

import { Motor } from './motor.js';
import { SELLO } from './sello.js';
import { agregar, crear, escribirAtributo, escribirAvance, escribirTexto, escribirValor, vaciar } from './escribir.js';
import { descargar, leerArchivo } from './archivos.js';
import { dibujarGraficos } from './graficos-svg.js';
import * as almacen from './almacen.js';
import { TablaEditable, tituloDeColumna } from './tabla-editable.js';

// Espera desde el último cambio de la tabla hasta revisarla (ms).
const ESPERA_REVISION_MS = 400;
// Espera desde el último cambio de un parámetro del simulador hasta
// actualizar la vista previa (ms): lo bastante corta para verla "en vivo" y
// lo bastante larga para no simular a cada tecla.
const ESPERA_VISTA_MS = 300;
// Espera antes de mostrar el aviso de "ocupado" (ms): los pedidos cortos
// (la revisión, la vista previa) terminan antes y el aviso no parpadea.
const ESPERA_OCUPADO_MS = 300;
// Nombres de los archivos que se bajan.
const ARCHIVO_CSV = 'datos.csv';
const ARCHIVO_CSV_EXCEL = 'datos-para-excel.csv';
const ARCHIVO_PROYECTO = 'proyecto.json';
// Columnas de una tabla nueva, según el tipo de datos.
const COLUMNAS_NUEVAS = { 'serie temporal': ['t', 'valor'], 'tabla x-y': ['x', 'y'] };
const FILAS_NUEVAS = 5;

// Textos fijos de la página.
const TEXTOS = {
  arrancando: 'Cargando el motor de cálculo (Python en tu navegador)…',
  listo: 'El motor de cálculo está listo.',
  silencio: 'El cálculo no da señales de vida desde hace unos segundos.',
  arranqueLento: 'El motor de cálculo tarda en cargar. La primera vez baja unos 13 MB.',
  seguirCancelar: 'Cancelar el cálculo',
  seguirRecargar: 'Recargar la página',
  cancelando: 'Cancelando…',
  reiniciando: 'Reiniciando el motor de cálculo…',
  cancelado: 'Se canceló. La tabla quedó como estaba.',
  reemplazar: 'Se van a reemplazar los datos de la tabla y la descripción del proyecto. ¿Seguir?',
  tablaNueva: 'Se empezó una tabla nueva, vacía.',
  revisando: 'Revisando la tabla',
  preparandoTabla: 'Preparando la tabla',
  preparando: 'Preparando el guardado',
  simulando: 'Generando la serie',
  vistaPrevia: 'Actualizando la vista previa',
  sinVista: 'Sin vista previa: hay parámetros con problemas (abajo).',
  analizando: 'Revisando el archivo',
  leyendo: 'Leyendo el archivo',
  abriendo: 'Abriendo el proyecto',
  exportando: 'Armando el archivo',
  pegando: 'Leyendo lo pegado',
  cambiando: 'Cambiando el separador decimal',
  de: ' de ',
  sinProblemas: 'La tabla no tiene problemas.',
  conErrores: 'La tabla tiene errores que corregir.',
  conAvisos: 'La tabla no tiene errores, pero tiene avisos para revisar.',
  sinDatos: 'La tabla está vacía.',
  omitidosAntes: 'Y ',
  omitidosDespues: ' problemas más que no se listan: corregí estos primero.',
  irACelda: 'Ir a la celda',
  fila: 'Fila ',
  enColumna: ', columna ',
  simulada: 'Se generó la serie. Ya está en la tabla.',
  noSimulada: 'No se generó la serie: revisá los parámetros marcados en el simulador.',
  csvRevisado: 'Se revisó el archivo. Confirmá cómo leerlo, en «Importar un CSV».',
  csvNoLeido: 'No se leyó el archivo. La tabla quedó como estaba.',
  csvLeido: 'Se leyó el archivo. Ya está en la tabla.',
  csvDelSitio: 'Es un CSV exportado por este sitio: los separadores sugeridos son los suyos.',
  csvDeExcel: 'Es un CSV "para Excel" de este sitio: sus valores tienen 15 cifras, no todas las del original.',
  csvConfirmar: 'Revisá los separadores y el encabezado sugeridos: se sugieren, no se asumen.',
  proyectoAbierto: 'Se abrió el proyecto. Ya está en la tabla.',
  ejemploNoEncontrado: 'No se pudo abrir el ejemplo. Recargá la página y volvé a intentar.',
  archivoNoLeido: 'El navegador no pudo leer el archivo. Elegilo de nuevo.',
  nadaGuardado: 'No hay ningún proyecto guardado en este navegador.',
  guardado: 'Se guardó el proyecto en este navegador.',
  noEntra: 'No se pudo guardar: el proyecto no entra en el espacio de este navegador (unos 5 MB por sitio). Bajalo como archivo .json.',
  noDisponible: 'Este navegador no deja guardar datos de este sitio (por ejemplo, en una ventana privada). Bajá el proyecto como archivo .json.',
  bajado: 'Se bajó el archivo.',
  bajadoConAvisos: 'Se bajó el archivo, con estos avisos:',
  noBajado: 'No se armó el archivo:',
  noCargado: 'No se cargaron los datos:',
  noPegado: 'No se pegaron los datos:',
  // Lo que dice el estado de la página cuando la acción dejó una lista de
  // problemas o de avisos en su sección.
  estadoBajadoConAvisos: 'Se bajó el archivo, con avisos (en «Exportar y guardar»).',
  estadoNoBajado: 'No se armó el archivo. Los problemas se listan en «Exportar y guardar».',
  estadoNoCargado: 'No se cargaron los datos. Los problemas se listan al final de «Cargar datos».',
  estadoNoPegado: 'No se pegaron los datos. Los problemas se listan al final de «Cargar datos».',
  pegarFilas: 'Filas: ',
  pegarColumnas: '. Columnas: ',
  pegarFin: '. Se escriben desde la celda donde pegaste.',
  pegado: 'Se pegaron los datos en la tabla.',
  errorInterno: 'Error interno de la página. Recargala; si se repite, reportalo.',
  separadorCambiado: 'Se cambió el separador decimal. Ningún valor cambió.',
};

// --- Elementos de la página ---------------------------------------------

const $ = (id) => document.getElementById(id);
const ocupado = $('ocupado');
const ocupadoTexto = $('ocupado-texto');
const avance = $('avance');
const pregunta = $('pregunta');
const preguntaTexto = $('pregunta-texto');
const botonCortar = $('boton-cortar');
const estado = $('estado');
const resultadoCarga = $('resultado-carga');
const resultadoGuardar = $('resultado-guardar');
const avisoNoEntra = $('aviso-no-entra');
const resumenRevision = $('resumen-revision');
const listaProblemas = $('lista-problemas');
const descripcion = $('descripcion');
const formSimulador = $('form-simulador');
const erroresSimulador = $('errores-simulador');
const seccionSimulador = $('seccion-simulador');
const vistaSimulador = $('vista-simulador');
const vistaProblemas = $('vista-problemas');
const formCsv = $('form-csv');
const dialogoPegar = $('dialogo-pegar');
const formPegar = $('form-pegar');

// --- Estado ---------------------------------------------------------------

// Separador decimal y tipo de datos con los que se escribió la tabla. El
// separador cambia solo dentro de la cola, después de pasar los textos al
// nuevo: así cada pedido viaja con los textos y el separador que van juntos.
let separador = '.';
// Cada cambio de los datos (celdas, columnas, tipo o descripción) suma uno:
// así se sabe si una revisión o un texto del proyecto siguen al día.
let version = 0;
// El último texto del proyecto armado y la versión de los datos que guarda.
let ultimoProyecto = null;
// La versión de los datos cuya revisión dijo que el proyecto no puede entrar
// en el navegador, o null.
let noEntraEnVersion = null;
// Si hay trabajo sin guardar en este navegador: cambios hechos después de
// abrir un proyecto (de un archivo, de este navegador o de los ejemplos) o
// de guardarlo con el botón. Solo entonces se guarda al salir: así mirar un
// ejemplo y irse no pisa el proyecto que el usuario había guardado.
let sinGuardar = false;
// Si errores-simulador muestra los avisos de la serie que se pasó a la
// tabla (por ejemplo, las celdas vacías de un hueco): se borran en cuanto
// la tabla cambia, porque ya no hablan de lo que hay en ella.
let avisosDeLaSerie = false;
// Si el usuario eligió "cortar" en la pregunta del arranque (recargar) o
// del silencio (cancelar).
let accionCortar = null;
// El pedido en curso: su texto de ocupado, para el avance.
let textoOcupado = '';
// Si el estado muestra que el motor está arrancando (para cambiarlo por
// "listo" cuando termine, y no pisar otro mensaje).
let avisandoArranque = false;
// Lo pegado que espera la confirmación del diálogo.
let pegadoPendiente = null;
// El CSV que espera la confirmación.
let csvPendiente = null;
// Si la cola está armando el texto del proyecto en segundo plano (después
// de una revisión): un cambio o un pedido nuevo lo cancelan, para no esperar
// lo que tarda con una tabla grande (de 16 a 24 s con 10.000 × 50).
let armandoEnFondo = false;
// La revisión programada (un temporizador) y si ya hay una en la cola.
let temporizadorRevision = null;
let revisionEnCola = false;
// La vista previa del simulador: su temporizador y si ya hay una esperando
// en la cola (como la revisión).
let temporizadorVista = null;
let vistaEnCola = false;
// Si se canceló (o se salteó) el armado del proyecto en segundo plano: se
// rehace cuando la cola queda vacía, para que el guardado al salir no
// quede viejo.
let rehacerArmado = false;
// Si la tabla está dibujando una página grande en tandas.
let dibujandoTabla = false;
// El temporizador del aviso de "ocupado".
let temporizadorOcupado = null;

// --- Motor y cola de pedidos --------------------------------------------

const motor = new Motor({ urlWorker: 'js/motor-worker.js', sello: SELLO, alEstado: alEstadoDelMotor });

// La cola: cada tarea empieza cuando termina la anterior (el motor atiende
// un pedido por vez). Un error de una tarea no frena las siguientes.
let cadena = Promise.resolve();
// Tareas en la cola (la que corre y las que esperan).
let tareasPendientes = 0;
function encolar(tarea) {
  cortarElFondo();
  tareasPendientes += 1;
  marcarCola();
  const resultado = cadena.then(tarea).catch((error) => {
    // Un error de programación de la página: se avisa con un texto fijo y
    // queda en la consola para quien lo depure.
    console.error(error);
    escribirTexto(estado, TEXTOS.errorInterno);
    return null;
  }).finally(() => {
    tareasPendientes -= 1;
    if (tareasPendientes === 0 && rehacerArmado) {
      rehacerArmado = false;
      programarRevision();
    }
    marcarCola();
  });
  cadena = resultado;
  return resultado;
}

// Marca en el <body> si la página tiene trabajo pendiente (una tarea en la
// cola, una revisión o una vista previa programada, o una página de la
// tabla a medio dibujar): data-cola="trabajando" o "quieta". La
// usan las pruebas de punta a punta (tests/e2e/carga.mjs) para esperar a
// que la página termine, sin esperas a ciegas.
function marcarCola() {
  const quieta = tareasPendientes === 0 && temporizadorRevision === null && temporizadorVista === null
    && !dibujandoTabla;
  escribirAtributo(document.body, 'data-cola', quieta ? 'quieta' : 'trabajando');
}

// Cancela el armado del proyecto en segundo plano, si hay uno en curso.
function cortarElFondo() {
  if (armandoEnFondo) {
    armandoEnFondo = false;
    rehacerArmado = true;
    motor.cancelar();
  }
}

// Manda un pedido al motor con el texto de ocupado 'texto'. Devuelve la
// respuesta final (resultado, error o cancelado). silencioso: no avisar si
// se cancela (el armado en segundo plano lo cancela la propia página).
async function pedir(tipo, datos, texto, silencioso = false) {
  textoOcupado = texto;
  escribirTexto(ocupadoTexto, texto + '…');
  avance.removeAttribute('value');
  const respuesta = await motor.pedir(tipo, datos, (datosAvance) => {
    // El avance: los textos "hechos de total" de Python y la fracción, en la
    // geometría del contrato (un número de 0 a 1 solo para la barra).
    escribirTexto(ocupadoTexto, textoOcupado + ': ' + datosAvance.hechos + TEXTOS.de + datosAvance.total);
    escribirAvance(avance, datosAvance.geometria.avance);
  });
  if (respuesta.tipo === 'cancelado' && !silencioso) {
    escribirTexto(estado, TEXTOS.cancelado);
  }
  return respuesta;
}

// Los problemas de una respuesta (los de un error, o los de un resultado).
function problemasDe(respuesta) {
  if (respuesta.tipo === 'cancelado') {
    return [];
  }
  return respuesta.datos.problemas;
}

// Lo que avisa el motor de cálculo (Python en un worker), estado por estado.
function alEstadoDelMotor(nombre, detalle) {
  if (nombre === 'arrancando' || nombre === 'reiniciando') {
    // Se avisa en el estado, y se recuerda avisar también cuando esté listo.
    escribirTexto(estado, nombre === 'arrancando' ? TEXTOS.arrancando : TEXTOS.reiniciando);
    avisandoArranque = true;
  } else if (nombre === 'arranque lento') {
    // La carga tarda: se pregunta si seguir esperando o recargar la página.
    preguntar(TEXTOS.arranqueLento, TEXTOS.seguirRecargar, () => window.location.reload());
  } else if (nombre === 'listo') {
    // Se sacan la pregunta y el aviso de "ocupado"; "listo" se escribe solo
    // si se había avisado que arrancaba.
    pregunta.hidden = true;
    ocultarOcupado();
    if (avisandoArranque) {
      avisandoArranque = false;
      escribirTexto(estado, TEXTOS.listo);
    }
  } else if (nombre === 'ocupado') {
    pregunta.hidden = true;
    // El aviso aparece si el pedido tarda (ESPERA_OCUPADO_MS).
    if (ocupado.hidden && temporizadorOcupado === null) {
      temporizadorOcupado = setTimeout(() => {
        temporizadorOcupado = null;
        ocupado.hidden = false;
      }, ESPERA_OCUPADO_MS);
    }
  } else if (nombre === 'silencio') {
    // El cálculo no da señales de vida: seguir esperando o cancelarlo.
    preguntar(TEXTOS.silencio, TEXTOS.seguirCancelar, () => motor.cancelar());
  } else if (nombre === 'cancelando') {
    escribirTexto(ocupadoTexto, TEXTOS.cancelando);
  } else if (nombre === 'falla') {
    // Una falla: fuera la pregunta y el aviso de "ocupado", y en el estado el
    // mensaje con su sugerencia.
    pregunta.hidden = true;
    ocultarOcupado();
    avisandoArranque = false;
    escribirTexto(estado, detalle.mensaje + ' ' + detalle.sugerencia);
  }
}

// Oculta el aviso de "ocupado" (y lo que esperaba para aparecer).
function ocultarOcupado() {
  if (temporizadorOcupado !== null) {
    clearTimeout(temporizadorOcupado);
    temporizadorOcupado = null;
  }
  ocupado.hidden = true;
}

// Muestra la pregunta "seguir esperando o …".
function preguntar(texto, rotuloCortar, cortar) {
  escribirTexto(preguntaTexto, texto);
  escribirTexto(botonCortar, rotuloCortar);
  accionCortar = cortar;
  pregunta.hidden = false;
}

$('boton-seguir').addEventListener('click', () => {
  pregunta.hidden = true;
  motor.seguirEsperando();
});
botonCortar.addEventListener('click', () => {
  pregunta.hidden = true;
  if (accionCortar !== null) {
    accionCortar();
  }
});
$('boton-cancelar').addEventListener('click', () => motor.cancelar());

// --- Problemas --------------------------------------------------------------

// Un elemento de lista con el mensaje, la sugerencia y el detalle de un
// problema. 'lugar' (opcional) va antes del mensaje. Devuelve el elemento y
// el id del texto que lo describe (para aria-describedby).
function elementoDeProblema(problema, lugar = '') {
  const elemento = crear('li', problema.lista === 'error_validacion' || problema.lista === 'motivo_corte'
    ? 'problema error' : 'problema aviso');
  const texto = crear('span', 'problema-texto');
  const id = crypto.randomUUID();
  escribirAtributo(texto, 'id', id);
  const partes = [lugar + problema.mensaje];
  if (problema.sugerencia !== '') {
    partes.push(problema.sugerencia);
  }
  if (problema.detalle !== '') {
    partes.push(problema.detalle);
  }
  escribirTexto(texto, partes.join(' '));
  agregar(elemento, texto);
  return { elemento, id };
}

// Muestra el resultado de una acción en 'contenedor': 'texto' y, si hay,
// la lista de 'problemas'. El estado de la página (arriba) dice 'resumen'
// (por defecto, el mismo texto; si la acción dejó problemas, dónde se
// listan): así el estado siempre cuenta la última acción.
function mostrarResultado(contenedor, texto, problemas, resumen = texto) {
  vaciar(contenedor);
  agregar(contenedor, crear('p', '', texto));
  if (problemas.length > 0) {
    const lista = crear('ul', 'problemas');
    for (const problema of problemas) {
      agregar(lista, elementoDeProblema(problema).elemento);
    }
    agregar(contenedor, lista);
  }
  escribirTexto(estado, resumen);
}

// --- Revisión de la tabla ------------------------------------------------


// Un cambio de los datos: la revisión y el texto del proyecto quedan
// viejos, y se programa una revisión nueva.
function cambiaron() {
  version += 1;
  sinGuardar = true;
  // Los avisos de la serie simulada antes ya no son de esta tabla.
  if (avisosDeLaSerie) {
    vaciarProblemasDelSimulador();
  }
  cortarElFondo();
  programarRevision();
}

// Programa la revisión de la tabla para dentro de ESPERA_REVISION_MS. Cada
// cambio nuevo vuelve a empezar la espera: así se revisa una sola vez,
// cuando se deja de escribir.
function programarRevision() {
  if (temporizadorRevision !== null) {
    clearTimeout(temporizadorRevision);
  }
  temporizadorRevision = setTimeout(() => {
    temporizadorRevision = null;
    // Si ya hay una revisión esperando en la cola, esa va a leer los datos
    // de ahora: no hace falta otra.
    if (!revisionEnCola) {
      revisionEnCola = true;
      encolar(revisar);
    }
    marcarCola();
  }, ESPERA_REVISION_MS);
  // Con una revisión programada, la página cuenta como "trabajando".
  marcarCola();
}

// El tipo de datos elegido en la página: 'serie temporal' o 'tabla x-y'.
function tipoElegido() {
  return document.querySelector('input[name="tipo"]:checked').value;
}

// Revisa la tabla y, si nada cambió mientras tanto, arma el texto del
// proyecto para el guardado al salir.
async function revisar() {
  revisionEnCola = false;
  const revisada = version;
  const columnas = tabla.datos();
  const respuesta = await pedir('leer_tabla', { separador, tipo: tipoElegido(), columnas }, TEXTOS.revisando);
  if (revisada !== version || respuesta.tipo === 'cancelado') {
    return;
  }
  mostrarRevision(respuesta);
  // Si el proyecto no puede entrar en el navegador (la cota de Python pasa
  // de lo que entra en localStorage), no se arma: no se podría guardar, y
  // armarlo tarda de 7 a 11 s con una tabla grande. Con un
  // error o sin datos, como antes.
  const entra = !tabla.tieneDatos() || respuesta.tipo !== 'resultado'
    || respuesta.datos.entra_en_el_navegador !== false;
  avisoNoEntra.hidden = entra;
  noEntraEnVersion = entra ? null : revisada;
  if (!entra) {
    ultimoProyecto = null;
    return;
  }
  // Sin datos no hay nada que guardar; con otra tarea esperando, el armado
  // se cancelaría enseguida: se rehace cuando la cola quede vacía.
  if (!tabla.tieneDatos()) {
    return;
  }
  if (tareasPendientes > 1) {
    rehacerArmado = true;
    return;
  }
  armandoEnFondo = true;
  const proyecto = await pedir('exportar_proyecto', {
    separador, tipo: tipoElegido(), columnas, descripcion: descripcion.value,
  }, TEXTOS.preparando, true);
  armandoEnFondo = false;
  if (revisada === version && proyecto.tipo === 'resultado' && proyecto.datos.texto !== '') {
    ultimoProyecto = { texto: proyecto.datos.texto, version: revisada };
  }
}

// La lista de problemas de la tabla, con "ir a la celda", y las marcas de
// las celdas.
function mostrarRevision(respuesta) {
  const problemas = problemasDe(respuesta);
  vaciar(listaProblemas);
  const marcados = [];
  let conErrores = false;
  for (const problema of problemas) {
    let lugar = '';
    const deCelda = problema.fila !== undefined && problema.fila !== '0';
    if (deCelda) {
      const columna = tabla.columnas[Number.parseInt(problema.columna, 10) - 1];
      lugar = TEXTOS.fila + problema.fila + TEXTOS.enColumna + '«' + tituloDeColumna(columna) + '»: ';
    }
    const { elemento, id } = elementoDeProblema(problema, lugar);
    if (deCelda) {
      const boton = crear('button', 'ir-a-celda', TEXTOS.irACelda);
      escribirAtributo(boton, 'type', 'button');
      boton.addEventListener('click', () => tabla.irA(problema.fila, problema.columna));
      agregar(elemento, boton);
      marcados.push({ fila: problema.fila, columna: problema.columna, lista: problema.lista, id });
    }
    if (problema.lista === 'error_validacion' || problema.lista === 'motivo_corte') {
      conErrores = true;
    }
    agregar(listaProblemas, elemento);
  }
  if (respuesta.tipo === 'resultado' && respuesta.datos.omitidos !== '0') {
    agregar(listaProblemas, crear('li', 'problema',
      TEXTOS.omitidosAntes + respuesta.datos.omitidos + TEXTOS.omitidosDespues));
  }
  tabla.marcar(marcados);
  let resumen = TEXTOS.sinProblemas;
  if (!tabla.tieneDatos()) {
    resumen = TEXTOS.sinDatos;
  } else if (conErrores) {
    resumen = TEXTOS.conErrores;
  } else if (problemas.length > 0) {
    resumen = TEXTOS.conAvisos;
  }
  escribirTexto(resumenRevision, resumen);
}

// --- Tabla ------------------------------------------------------------------

const tabla = new TablaEditable({
  tabla: $('tabla'),
  panelColumnas: $('panel-columnas'),
  paginacion: $('paginacion'),
  salida: $('agregar-fila'),
  alCambiar: cambiaron,
  alPegar: (texto, fila, columna) => encolar(() => analizarPegado(texto, fila, columna)),
  alAviso: (texto) => escribirTexto(estado, texto),
  alDibujar: (dibujando) => {
    dibujandoTabla = dibujando;
    marcarCola();
  },
});

$('agregar-fila').addEventListener('click', () => tabla.agregarFila());
$('borrar-fila').addEventListener('click', () => tabla.borrarFila());
$('subir-fila').addEventListener('click', () => tabla.moverFila(-1));
$('bajar-fila').addEventListener('click', () => tabla.moverFila(1));
$('agregar-columna').addEventListener('click', () => tabla.agregarColumna());
$('tabla-nueva').addEventListener('click', () => {
  if (!puedeReemplazar()) {
    return;
  }
  tabla.nueva(COLUMNAS_NUEVAS[tipoElegido()], FILAS_NUEVAS);
  escribirValor(descripcion, '');
  // Los resultados de antes eran de la tabla que se fue.
  vaciar(resultadoCarga);
  vaciar(resultadoGuardar);
  cambiaron();
  escribirTexto(estado, TEXTOS.tablaNueva);
});

// Si se puede reemplazar la tabla (y con ella la descripción del proyecto):
// las dos vacías, o el usuario lo confirma. Si no lo confirma, el estado lo
// dice.
function puedeReemplazar() {
  if (!tabla.tieneDatos() && descripcion.value.trim() === '') {
    return true;
  }
  if (window.confirm(TEXTOS.reemplazar)) {
    return true;
  }
  escribirTexto(estado, TEXTOS.cancelado);
  return false;
}

// Pone en la página una tabla que llegó del motor (simulada, de un CSV o de
// un proyecto) con su tipo de datos, y 'textoDescripcion' como descripción
// del proyecto: la del proyecto abierto, o vacía (la que había era de los
// datos de antes). abierto: si viene de abrir un proyecto (entonces no es
// trabajo sin guardar: ya está guardado en su origen). Los resultados de la
// carga y del guardado de antes se borran, y también los avisos de una
// serie simulada antes (cambiaron): eran de la tabla que se fue.
function ponerTabla(columnas, tipo, textoDescripcion, abierto = false) {
  if (tipo === 'serie temporal' || tipo === 'tabla x-y') {
    document.querySelector('input[name="tipo"][value="' + tipo + '"]').checked = true;
  }
  escribirValor(descripcion, textoDescripcion);
  vaciar(resultadoCarga);
  vaciar(resultadoGuardar);
  tabla.cargar(columnas);
  cambiaron();
  if (abierto) {
    sinGuardar = false;
  }
}

// --- Separador decimal y tipo ----------------------------------------------

for (const opcion of document.querySelectorAll('input[name="separador"]')) {
  opcion.addEventListener('change', () => {
    const nuevo = opcion.value;
    encolar(() => cambiarSeparador(nuevo));
  });
}

// Los campos del simulador que llevan números (todos los de texto menos la
// unidad del valor).
function camposNumericos() {
  return Array.from(formSimulador.querySelectorAll('input[type="text"]')).filter((c) => c.name !== 'unidad');
}

// Pasa los textos de la tabla y del simulador al separador 'nuevo' (el
// motor intercambia la coma y el punto: ningún valor cambia).
async function cambiarSeparador(nuevo) {
  if (nuevo === separador) {
    return;
  }
  const campos = camposNumericos();
  const listas = tabla.textos();
  listas.push(campos.map((c) => c.value));
  const respuesta = await pedir('cambiar_separador', { textos: listas }, TEXTOS.cambiando);
  if (respuesta.tipo !== 'resultado') {
    // Cancelado o error: el separador de la página queda como estaba.
    document.querySelector('input[name="separador"][value="' + separador + '"]').checked = true;
    return;
  }
  const textos = respuesta.datos.textos;
  const deCampos = textos.pop();
  for (let k = 0; k < campos.length; k += 1) {
    escribirValor(campos[k], deCampos[k]);
  }
  tabla.reemplazarTextos(textos);
  separador = nuevo;
  escribirTexto(estado, TEXTOS.separadorCambiado);
  cambiaron();
  // Los rótulos de la vista previa usan el separador de la página.
  programarVista();
}

for (const opcion of document.querySelectorAll('input[name="tipo"]')) {
  opcion.addEventListener('change', cambiaron);
}
descripcion.addEventListener('input', () => {
  version += 1;
  sinGuardar = true;
  cortarElFondo();
  // La descripción no cambia la revisión, pero sí el texto del proyecto.
  programarRevision();
});

// --- Simulador de carga -------------------------------------------------

// Muestra solo los campos de la tendencia elegida.
const tendencia = formSimulador.elements.namedItem('tendencia');
function mostrarTendencia() {
  for (const rotulo of formSimulador.querySelectorAll('[data-con]')) {
    rotulo.hidden = rotulo.dataset.con !== tendencia.value;
  }
}
tendencia.addEventListener('change', mostrarTendencia);
mostrarTendencia();

// Agrega a 'lista' una fila de campos (uno por cada [clave, rótulo]) con un
// botón para quitarla.
function agregarComponente(lista, campos, rotuloQuitar) {
  const fila = crear('div', 'componente');
  for (const [clave, rotulo] of campos) {
    const etiqueta = crear('label', 'campo');
    const campo = crear('input');
    escribirAtributo(campo, 'type', 'text');
    escribirAtributo(campo, 'autocomplete', 'off');
    campo.dataset.clave = clave;
    agregar(etiqueta, crear('span', '', rotulo), campo);
    agregar(fila, etiqueta);
  }
  const quitar = crear('button', '', rotuloQuitar);
  escribirAtributo(quitar, 'type', 'button');
  quitar.addEventListener('click', () => {
    fila.remove();
    programarVista();
    $(lista.id === 'lista-picos' ? 'agregar-pico' : lista.id === 'lista-huecos' ? 'agregar-hueco'
      : 'agregar-reinicio').focus();
  });
  agregar(fila, quitar);
  agregar(lista, fila);
  fila.querySelector('input').focus();
}

$('agregar-pico').addEventListener('click', () => agregarComponente($('lista-picos'),
  [['inicio', 'Inicio (t)'], ['duracion', 'Duración (mayor que 0)'], ['altura', 'Altura']], 'Quitar el pico'));
$('agregar-hueco').addEventListener('click', () => agregarComponente($('lista-huecos'),
  [['desde', 'Desde (t)'], ['hasta', 'Hasta (t)']], 'Quitar el hueco'));
$('agregar-reinicio').addEventListener('click', () => agregarComponente($('lista-reinicios'),
  [['t', 't del reinicio']], 'Quitar el reinicio'));

// Los componentes de una lista como objetos {clave: texto}.
function componentes(lista) {
  return Array.from($(lista).children).map((fila) => {
    const objeto = {};
    for (const campo of fila.querySelectorAll('input')) {
      objeto[campo.dataset.clave] = campo.value;
    }
    return objeto;
  });
}

// Los parámetros del simulador para el motor: textos, opciones y booleanos.
function parametrosDelSimulador() {
  const e = formSimulador.elements;
  const parametros = {};
  for (const nombre of ['puntos', 't0', 'paso', 'unidad_t', 'unidad', 'base', 'tendencia', 'pendiente', 'tasa',
    'amplitud', 'fase', 'desvio', 'semilla']) {
    parametros[nombre] = e.namedItem(nombre).value;
  }
  for (const nombre of ['estacionalidad', 'ruido', 'contador']) {
    parametros[nombre] = e.namedItem(nombre).checked;
  }
  parametros.picos = componentes('lista-picos');
  parametros.huecos = componentes('lista-huecos');
  parametros.reinicios = componentes('lista-reinicios').map((r) => r.t);
  return parametros;
}

// El campo del formulario de un problema del simulador ('base',
// 'picos.2.altura', 'reinicios.1'), o null.
function campoDelSimulador(nombre) {
  const partes = nombre.split('.');
  if (partes.length === 1) {
    const campo = formSimulador.elements.namedItem(nombre);
    return campo instanceof HTMLElement ? campo : null;
  }
  const lista = $('lista-' + partes[0]);
  if (lista === null) {
    return null;
  }
  const fila = lista.children[Number.parseInt(partes[1], 10) - 1];
  if (fila === undefined) {
    return null;
  }
  return partes.length === 2 ? fila.querySelector('input') : fila.querySelector('input[data-clave="' + partes[2] + '"]');
}

formSimulador.addEventListener('submit', (evento) => {
  evento.preventDefault();
  encolar(simular);
});

// --- Vista previa del simulador --------------------------------------------

// Programa la vista previa un rato después del último cambio (si la
// sección del simulador está abierta: cerrada, no se ve).
function programarVista() {
  if (!seccionSimulador.open) {
    return;
  }
  if (temporizadorVista !== null) {
    clearTimeout(temporizadorVista);
  }
  temporizadorVista = setTimeout(() => {
    temporizadorVista = null;
    // Si ya hay una esperando en la cola, esa va a leer los parámetros de
    // ahora: no hace falta otra.
    if (!vistaEnCola) {
      vistaEnCola = true;
      encolar(actualizarVista);
    }
    marcarCola();
  }, ESPERA_VISTA_MS);
  marcarCola();
}

formSimulador.addEventListener('input', programarVista);
formSimulador.addEventListener('change', programarVista);
seccionSimulador.addEventListener('toggle', programarVista);

// Simula con los parámetros de ahora y dibuja la vista previa: un gráfico
// por columna y, abajo, los problemas (sin aviso en vivo: se escribe a
// cada rato; al pasar la serie a la tabla se avisan en errores-simulador).
async function actualizarVista() {
  vistaEnCola = false;
  // vista_previa: sin los textos de las celdas, que acá no se usan.
  const respuesta = await pedir('simular_carga',
    { separador, parametros: parametrosDelSimulador(), vista_previa: true }, TEXTOS.vistaPrevia, true);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const graficos = respuesta.tipo === 'resultado' ? respuesta.datos.graficos : [];
  if (graficos.length > 0) {
    dibujarGraficos(vistaSimulador, graficos, respuesta.datos.geometria.graficos);
  } else {
    vaciar(vistaSimulador);
    agregar(vistaSimulador, crear('p', 'ayuda', TEXTOS.sinVista));
  }
  vaciar(vistaProblemas);
  const problemas = problemasDe(respuesta);
  if (problemas.length > 0) {
    const lista = crear('ul', 'problemas');
    for (const problema of problemas) {
      agregar(lista, elementoDeProblema(problema).elemento);
    }
    agregar(vistaProblemas, lista);
  }
}

// Saca los problemas que muestra errores-simulador y las marcas que dejaron
// en los campos del simulador.
function vaciarProblemasDelSimulador() {
  for (const campo of formSimulador.querySelectorAll('[aria-invalid], [aria-describedby]')) {
    campo.removeAttribute('aria-invalid');
    campo.removeAttribute('aria-describedby');
  }
  vaciar(erroresSimulador);
  avisosDeLaSerie = false;
}

// Muestra los problemas de la simulación en errores-simulador y marca los
// campos de los que hablan. Devuelve el primer campo marcado, o null.
function mostrarProblemasDelSimulador(problemas) {
  const lista = crear('ul', 'problemas');
  let primero = null;
  for (const problema of problemas) {
    const { elemento, id } = elementoDeProblema(problema);
    agregar(lista, elemento);
    const campo = problema.campo !== undefined ? campoDelSimulador(problema.campo) : null;
    if (campo !== null) {
      if (problema.lista === 'error_validacion') {
        escribirAtributo(campo, 'aria-invalid', 'true');
      }
      escribirAtributo(campo, 'aria-describedby', id);
      primero = primero ?? campo;
    }
  }
  if (problemas.length > 0) {
    agregar(erroresSimulador, lista);
  }
  return primero;
}

// El simulador de carga: le pide al motor la serie con los parámetros del
// formulario. Si no sale una serie, muestra los problemas junto a cada
// parámetro y lleva el foco al primero; si sale, la pone como tabla (si ya
// había datos, pregunta antes) con sus avisos.
async function simular() {
  // Saca los problemas y las marcas de la simulación anterior.
  vaciarProblemasDelSimulador();
  const respuesta = await pedir('simular_carga', { separador, parametros: parametrosDelSimulador() },
    TEXTOS.simulando);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const problemas = problemasDe(respuesta);
  if (respuesta.tipo !== 'resultado' || respuesta.datos.columnas.length === 0) {
    // No hay serie: los problemas son de los parámetros.
    const primero = mostrarProblemasDelSimulador(problemas);
    escribirTexto(estado, TEXTOS.noSimulada);
    if (primero !== null) {
      primero.focus();
    }
    return;
  }
  // Si ya había datos, el usuario tiene que confirmar que se reemplacen.
  if (!puedeReemplazar()) {
    return;
  }
  // Primero la tabla (borra lo de antes) y después los avisos de esta serie,
  // que quedan hasta que la tabla cambie.
  ponerTabla(respuesta.datos.columnas, 'serie temporal', '');
  mostrarProblemasDelSimulador(problemas);
  avisosDeLaSerie = problemas.length > 0;
  escribirTexto(estado, TEXTOS.simulada);
}

// --- CSV --------------------------------------------------------------------

$('archivo-csv').addEventListener('change', (evento) => {
  const archivo = evento.target.files[0];
  if (archivo !== undefined) {
    encolar(() => analizarCsv(archivo));
  }
});

// Lee el archivo como texto, o { grande: true }; null si el navegador no
// pudo leerlo.
async function leerElegido(archivo) {
  try {
    return await leerArchivo(archivo);
  } catch {
    escribirTexto(estado, TEXTOS.archivoNoLeido);
    return null;
  }
}

// Los datos del pedido para un archivo leído: el texto o la marca de grande.
function datosDeArchivo(leido) {
  return leido.grande ? { separador, grande: true } : { separador, texto: leido.texto };
}

// Marca la opción de 'nombre' con el valor 'valor' en 'formulario' (si hay).
function elegir(formulario, nombre, valor) {
  for (const opcion of formulario.querySelectorAll('input[name="' + nombre + '"]')) {
    opcion.checked = opcion.value === valor;
  }
}

// Los campos de muestra leídos con cada separador, en la tabla 'tabla'.
function mostrarMuestras(tablaMuestras, muestras) {
  const cuerpo = tablaMuestras.tBodies[0];
  vaciar(cuerpo);
  for (const muestra of muestras) {
    const fila = crear('tr');
    const original = crear('th', '', muestra.texto);
    escribirAtributo(original, 'scope', 'row');
    agregar(fila, original, crear('td', '', muestra.con_coma === '' ? 'no es un número' : muestra.con_coma),
      crear('td', '', muestra.con_punto === '' ? 'no es un número' : muestra.con_punto));
    agregar(cuerpo, fila);
  }
}

// Primer paso para leer un CSV: lee el archivo elegido y le pide al motor
// que lo analice. Con lo que sugiere (delimitador, separador decimal y
// encabezado) completa el formulario de confirmación, y muestra cómo se
// leerían algunos valores con coma y con punto. El usuario confirma, y
// leerCsv lo lee.
async function analizarCsv(archivo) {
  // Un CSV que esperaba confirmación queda descartado.
  formCsv.hidden = true;
  csvPendiente = null;
  // El texto del archivo (o la marca de grande); null si no se pudo leer.
  const leido = await leerElegido(archivo);
  if (leido === null) {
    return;
  }
  const respuesta = await pedir('analizar_csv', datosDeArchivo(leido), TEXTOS.analizando);
  const problemas = problemasDe(respuesta);
  // Con problemas no se sigue (si se canceló, no hay nada que mostrar).
  if (respuesta.tipo !== 'resultado' || problemas.length > 0) {
    if (respuesta.tipo !== 'cancelado') {
      mostrarResultado(resultadoCarga, TEXTOS.noCargado, problemas, TEXTOS.estadoNoCargado);
    }
    return;
  }
  // El archivo queda pendiente hasta que se confirme o se cancele.
  const analisis = respuesta.datos;
  csvPendiente = { leido };
  // Las opciones que sugiere el motor; sin separador decimal sugerido, el de
  // la página.
  elegir(formCsv, 'delimitador', analisis.delimitador);
  elegir(formCsv, 'separador_csv', analisis.separador_csv === '' ? separador : analisis.separador_csv);
  formCsv.elements.namedItem('encabezado').checked = analisis.encabezado;
  // El texto de arriba del formulario, según de dónde viene el archivo:
  // exportado "para Excel" por este sitio, exportado por este sitio u otro.
  let resumen = TEXTOS.csvConfirmar;
  if (analisis.exportacion === 'para Excel') {
    resumen = TEXTOS.csvDeExcel;
  } else if (analisis.sitio) {
    resumen = TEXTOS.csvDelSitio;
  }
  escribirTexto($('csv-resumen'), resumen);
  // Algunos valores del archivo, leídos con coma y con punto.
  mostrarMuestras($('csv-muestras'), analisis.muestras);
  // Se muestra el formulario, con el foco en su primera opción.
  vaciar(resultadoCarga);
  escribirTexto(estado, TEXTOS.csvRevisado);
  formCsv.hidden = false;
  formCsv.querySelector('input').focus();
}

formCsv.addEventListener('submit', (evento) => {
  evento.preventDefault();
  if (csvPendiente !== null) {
    encolar(leerCsv);
  }
});
$('csv-cancelar').addEventListener('click', () => {
  formCsv.hidden = true;
  csvPendiente = null;
  escribirValor($('archivo-csv'), '');
  escribirTexto(estado, TEXTOS.csvNoLeido);
  $('archivo-csv').focus();
});

// Segundo paso: con las opciones confirmadas en el formulario, le pide al
// motor que lea el CSV pendiente y pone la tabla (si ya había datos,
// pregunta antes). Si no sale ninguna columna, muestra los problemas.
async function leerCsv() {
  // Las opciones marcadas: sin delimitador o sin separador decimal no se
  // puede leer, y el foco vuelve al formulario.
  const delimitador = formCsv.querySelector('input[name="delimitador"]:checked');
  const separadorCsv = formCsv.querySelector('input[name="separador_csv"]:checked');
  if (delimitador === null || separadorCsv === null) {
    formCsv.querySelector('input').focus();
    return;
  }
  if (!puedeReemplazar()) {
    return;
  }
  // El pedido: el archivo, las opciones elegidas, el tipo de datos y la
  // codificación con que se leyó el texto (vacía si el archivo pasó del
  // tope y no se leyó).
  const datos = datosDeArchivo(csvPendiente.leido);
  datos.delimitador = delimitador.value;
  datos.separador_csv = separadorCsv.value;
  datos.encabezado = formCsv.elements.namedItem('encabezado').checked;
  datos.tipo = tipoElegido();
  datos.codificacion = csvPendiente.leido.grande ? '' : csvPendiente.leido.codificacion;
  const respuesta = await pedir('leer_csv', datos, TEXTOS.leyendo);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const problemas = problemasDe(respuesta);
  // Leído: se cierra el formulario y la tabla nueva reemplaza a la de antes
  // (con los avisos de la lectura, si hubo).
  if (respuesta.tipo === 'resultado' && respuesta.datos.columnas.length > 0) {
    formCsv.hidden = true;
    csvPendiente = null;
    ponerTabla(respuesta.datos.columnas, respuesta.datos.tipo, '');
    mostrarResultado(resultadoCarga, TEXTOS.csvLeido, problemas);
    return;
  }
  mostrarResultado(resultadoCarga, TEXTOS.noCargado, problemas, TEXTOS.estadoNoCargado);
}

// --- Proyecto ---------------------------------------------------------------

$('archivo-proyecto').addEventListener('change', (evento) => {
  const archivo = evento.target.files[0];
  if (archivo !== undefined) {
    encolar(async () => {
      const leido = await leerElegido(archivo);
      if (leido !== null) {
        await abrirProyecto(datosDeArchivo(leido));
      }
    });
  }
});

$('abrir-guardado').addEventListener('click', () => encolar(async () => {
  const leido = almacen.leer(almacen.CLAVE_PROYECTO);
  if (!leido.ok) {
    escribirTexto(estado, TEXTOS.noDisponible);
    return;
  }
  if (leido.texto === null) {
    escribirTexto(estado, TEXTOS.nadaGuardado);
    return;
  }
  await abrirProyecto({ separador, texto: leido.texto });
}));

for (const boton of document.querySelectorAll('[data-ejemplo]')) {
  boton.addEventListener('click', () => encolar(async () => {
    let texto;
    try {
      // Con el sello en la dirección, como los CSS y los JS
      // (herramientas/armar_sitio.py): así una versión nueva no abre el
      // ejemplo viejo que quedó en la caché del navegador.
      const direccion = new URL('ejemplos/' + boton.dataset.ejemplo, document.baseURI);
      direccion.searchParams.set('v', SELLO);
      const respuesta = await fetch(direccion);
      if (!respuesta.ok) {
        throw new Error('sin el ejemplo');
      }
      texto = await respuesta.text();
    } catch {
      escribirTexto(estado, TEXTOS.ejemploNoEncontrado);
      return;
    }
    await abrirProyecto({ separador, texto });
  }));
}

// Abre un proyecto (datos con el texto o la marca de grande).
async function abrirProyecto(datos) {
  if (!puedeReemplazar()) {
    return;
  }
  const respuesta = await pedir('abrir_proyecto', datos, TEXTOS.abriendo);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const problemas = problemasDe(respuesta);
  if (respuesta.tipo === 'resultado' && respuesta.datos.columnas.length > 0) {
    ponerTabla(respuesta.datos.columnas, respuesta.datos.tipo, respuesta.datos.descripcion, true);
    // Los problemas de las celdas los lista la revisión de la tabla.
    mostrarResultado(resultadoCarga, TEXTOS.proyectoAbierto, []);
    return;
  }
  mostrarResultado(resultadoCarga, TEXTOS.noCargado, problemas, TEXTOS.estadoNoCargado);
}

// Arma el texto del proyecto con los datos de ahora. Devuelve el texto, o
// null (y muestra los problemas en 'contenedor').
async function armarProyecto(contenedor) {
  const armado = version;
  const respuesta = await pedir('exportar_proyecto', {
    separador, tipo: tipoElegido(), columnas: tabla.datos(), descripcion: descripcion.value,
  }, TEXTOS.exportando);
  if (respuesta.tipo === 'cancelado') {
    return null;
  }
  if (respuesta.tipo !== 'resultado' || respuesta.datos.texto === '') {
    mostrarResultado(contenedor, TEXTOS.noBajado, problemasDe(respuesta), TEXTOS.estadoNoBajado);
    return null;
  }
  if (armado === version) {
    ultimoProyecto = { texto: respuesta.datos.texto, version: armado };
  }
  return respuesta.datos.texto;
}

$('guardar-proyecto').addEventListener('click', () => encolar(async () => {
  const texto = await armarProyecto(resultadoGuardar);
  if (texto !== null) {
    descargar(texto, ARCHIVO_PROYECTO, 'application/json');
    mostrarResultado(resultadoGuardar, TEXTOS.bajado, []);
  }
}));

$('guardar-navegador').addEventListener('click', () => encolar(async () => {
  // Si la revisión de estos mismos datos dijo que no entra, se avisa sin
  // armar el proyecto.
  if (noEntraEnVersion === version) {
    mostrarResultado(resultadoGuardar, TEXTOS.noEntra, []);
    return;
  }
  const armado = version;
  const texto = await armarProyecto(resultadoGuardar);
  if (texto === null) {
    return;
  }
  const guardado = almacen.guardar(almacen.CLAVE_PROYECTO, texto);
  let mensaje = TEXTOS.guardado;
  if (!guardado.ok) {
    mensaje = guardado.motivo === almacen.MOTIVO_CUOTA ? TEXTOS.noEntra : TEXTOS.noDisponible;
  } else if (armado === version) {
    sinGuardar = false;
  }
  mostrarResultado(resultadoGuardar, mensaje, []);
}));

// Al salir de la página, el último proyecto armado se guarda si hay trabajo
// sin guardar y el texto sigue al día. pagehide, no
// beforeunload: también pasa al cerrar la pestaña en un teléfono y no
// impide que el navegador guarde la página en la caché de ida y vuelta.
// Si no entra, no se puede avisar (la página ya se va): lo guardado antes
// queda como estaba (almacen.js).
window.addEventListener('pagehide', () => {
  if (sinGuardar && ultimoProyecto !== null && ultimoProyecto.version === version) {
    almacen.guardar(almacen.CLAVE_PROYECTO, ultimoProyecto.texto);
  }
});

// --- Exportar CSV -----------------------------------------------------------

$('exportar-csv').addEventListener('click', () => encolar(() => exportarCsv({ exportacion: 'común' }, ARCHIVO_CSV)));
$('exportar-excel').addEventListener('click', () => encolar(() => exportarCsv({
  exportacion: 'para Excel',
  delimitador: document.querySelector('input[name="delimitador_excel"]:checked').value,
  separador_csv: document.querySelector('input[name="separador_excel"]:checked').value,
}, ARCHIVO_CSV_EXCEL)));

// Le pide al motor el CSV de la tabla (común o "para Excel", según
// 'opciones') y lo baja con el nombre 'nombre'. Si no se pudo armar,
// muestra los problemas; si salió con avisos, los muestra junto con el
// aviso de que se bajó.
async function exportarCsv(opciones, nombre) {
  const datos = { separador, tipo: tipoElegido(), columnas: tabla.datos(), ...opciones };
  const respuesta = await pedir('exportar_csv', datos, TEXTOS.exportando);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const problemas = problemasDe(respuesta);
  if (respuesta.tipo !== 'resultado' || respuesta.datos.texto === '') {
    mostrarResultado(resultadoGuardar, TEXTOS.noBajado, problemas, TEXTOS.estadoNoBajado);
    return;
  }
  descargar(respuesta.datos.texto, nombre, 'text/csv;charset=utf-8');
  if (problemas.length > 0) {
    mostrarResultado(resultadoGuardar, TEXTOS.bajadoConAvisos, problemas, TEXTOS.estadoBajadoConAvisos);
  } else {
    mostrarResultado(resultadoGuardar, TEXTOS.bajado, []);
  }
}

// --- Pegar varias celdas ----------------------------------------------------

// Primer paso para pegar varias celdas: el motor analiza el texto pegado
// (cuántas filas y columnas trae y si tiene encabezado) y se abre el
// diálogo para confirmar el separador decimal y el encabezado. Con
// problemas, los muestra y el foco vuelve a la celda.
async function analizarPegado(texto, fila, columna) {
  const respuesta = await pedir('analizar_pegado', { separador, texto }, TEXTOS.pegando);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const problemas = problemasDe(respuesta);
  if (respuesta.tipo !== 'resultado' || problemas.length > 0) {
    mostrarResultado(resultadoCarga, TEXTOS.noPegado, problemas, TEXTOS.estadoNoPegado);
    tabla.enfocar(fila, columna);
    return;
  }
  const analisis = respuesta.datos;
  pegadoPendiente = { texto, fila, columna };
  escribirTexto($('pegar-resumen'), TEXTOS.pegarFilas + analisis.filas + TEXTOS.pegarColumnas + analisis.columnas
    + TEXTOS.pegarFin);
  // Se sugiere el separador de la página; el usuario lo confirma.
  elegir(formPegar, 'separador_pegado', separador);
  formPegar.elements.namedItem('encabezado').checked = analisis.encabezado;
  mostrarMuestras($('pegar-muestras'), analisis.muestras);
  vaciar($('pegar-errores'));
  dialogoPegar.showModal();
}

formPegar.addEventListener('submit', (evento) => {
  evento.preventDefault();
  const pendiente = pegadoPendiente;
  pegadoPendiente = null;
  dialogoPegar.close();
  if (pendiente === null) {
    return;
  }
  if (evento.submitter === null || evento.submitter.value !== 'pegar') {
    tabla.enfocar(pendiente.fila, pendiente.columna);
    return;
  }
  const separadorPegado = formPegar.querySelector('input[name="separador_pegado"]:checked').value;
  const encabezado = formPegar.elements.namedItem('encabezado').checked;
  encolar(() => leerPegado(pendiente, separadorPegado, encabezado));
});

// Escape cierra el diálogo sin pegar: el foco vuelve a la celda.
dialogoPegar.addEventListener('cancel', () => {
  const pendiente = pegadoPendiente;
  pegadoPendiente = null;
  if (pendiente !== null) {
    setTimeout(() => tabla.enfocar(pendiente.fila, pendiente.columna), 0);
  }
});

// Segundo paso: el motor lee el bloque pegado con el separador decimal y
// el encabezado confirmados, y se escribe en la tabla desde la celda donde
// se pegó. Si no se pudo leer, muestra los problemas y el foco vuelve a esa
// celda.
async function leerPegado(pendiente, separadorPegado, encabezado) {
  const respuesta = await pedir('leer_pegado', {
    separador, texto: pendiente.texto, separador_pegado: separadorPegado, encabezado,
  }, TEXTOS.pegando);
  if (respuesta.tipo === 'cancelado') {
    return;
  }
  const problemas = problemasDe(respuesta);
  if (respuesta.tipo !== 'resultado' || problemas.length > 0) {
    mostrarResultado(resultadoCarga, TEXTOS.noPegado, problemas, TEXTOS.estadoNoPegado);
    tabla.enfocar(pendiente.fila, pendiente.columna);
    return;
  }
  if (tabla.escribirBloque(pendiente.fila, pendiente.columna, respuesta.datos.filas, respuesta.datos.nombres)) {
    escribirTexto(estado, TEXTOS.pegado);
  }
}

// --- Arranque ---------------------------------------------------------------

tabla.nueva(COLUMNAS_NUEVAS[tipoElegido()], FILAS_NUEVAS);
separador = document.querySelector('input[name="separador"]:checked').value;
motor.arrancar();
// Lo primero que se pide: los números de fila, que arma el motor.
encolar(async () => {
  const respuesta = await pedir('rotulos_de_filas', {}, TEXTOS.preparandoTabla);
  if (respuesta.tipo === 'resultado') {
    tabla.ponerRotulos(respuesta.datos.rotulos);
  }
});
programarRevision();
