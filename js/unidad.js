// unidad.js — La página de una unidad: la misma para las cinco.
//
// Qué hace:
//   - lee la operación del motor de <body data-operacion="…"> (enl, sel,
//     interpolacion, dif_int o edo). Si el <body> dice
//     data-estado="en-construccion", no carga el motor;
//   - muestra solo los campos y las explicaciones del método elegido: todo
//     elemento con data-metodos="a b …" se ve si el <select name="metodo">
//     vale uno de esos;
//   - al pulsar "Calcular" (y una vez al arrancar, con el ejemplo) manda al
//     motor todos los campos del formulario #datos como textos, y dibuja la
//     respuesta de py/ui/vista.py: los problemas (marcando su campo), el
//     resultado destacado, la decisión, la tabla, el gráfico y los pasos;
//   - la animación recorre los pasos que mandó Python (cada uno con su texto,
//     sus formas en el gráfico y la fila de la tabla que resalta): no
//     calcula nada;
//   - marca en el <body> si tiene trabajo pendiente (data-cola: "trabajando"
//     o "quieta"), como la página de carga, para las pruebas de punta a punta.
// No pasa números a texto: los textos llegan armados desde Python, y
// los de acá son fijos. Escribe en el documento solo con js/escribir.js.

import { Motor } from './motor.js';
import { SELLO } from './sello.js';
import { agregar, crear, escribirAtributo, escribirAvance, escribirTexto, vaciar } from './escribir.js';
import { figuraConPasos } from './graficos-svg.js';

// Textos fijos de la página.
const TEXTOS = {
  arrancando: 'Cargando el motor de cálculo (Python en tu navegador)…',
  listo: 'El motor de cálculo está listo.',
  reiniciando: 'Reiniciando el motor de cálculo…',
  arranqueLento: 'El motor de cálculo tarda en cargar. La primera vez baja unos 13 MB.',
  silencio: 'El cálculo no da señales de vida desde hace unos segundos. Podés cancelarlo.',
  calculando: 'Calculando',
  de: ' de ',
  cancelando: 'Cancelando…',
  cancelado: 'Se canceló el cálculo.',
  sinOperacion: 'Esta unidad todavía no está conectada al motor de cálculo.',
  errorInterno: 'Error interno de la página. Recargala; si se repite, reportalo.',
  reproducir: 'Reproducir',
  pausa: 'Pausa',
  sinGrafico: 'Sin gráfico para estos datos.',
};

// Lo que se espera antes de mostrar el aviso de "calculando" (así un cálculo
// corto no lo hace parpadear).
const ESPERA_OCUPADO_MS = 300;

const $ = (id) => document.getElementById(id);
const cuerpo = document.body;
const operacion = cuerpo.dataset.operacion;
const formulario = $('datos');
const estado = $('estado');
const ocupado = $('ocupado');
const ocupadoTexto = $('ocupado-texto');
const avance = $('avance');
const listaProblemas = $('problemas');
const resultados = $('resultados');
const destacado = $('destacado');
const decision = $('decision');
const contenedorGrafico = $('grafico');
const controles = $('controles');
const pasoTexto = $('paso-texto');
const botonReproducir = $('paso-reproducir');
const tabla = $('tabla');
// La sección de la tabla (con su título): se oculta mientras no hay filas.
const seccionTabla = tabla.closest('section');
const botonCalcular = $('boton-calcular');

// Estado de la animación: los pasos de la última respuesta, el que se ve, la
// función que dibuja un paso y el temporizador de la reproducción.
let pasos = [];
let actual = -1;
let mostrarPaso = null;
let reproduccion = null;
let filaResaltada = null;
let pendientes = 0;
// Un pedido de cálculo que llegó mientras había otro en curso (por ejemplo,
// "Volver al ejemplo" mientras calcula): se hace al terminar el actual.
let otraVez = false;
let temporizadorOcupado = null;

// --- Marca de trabajo pendiente --------------------------------------------

// Marca en el <body> si queda un cálculo pendiente: data-cola="trabajando"
// o "quieta". La usan las pruebas de punta a punta para esperar a que la
// página termine, sin esperas a ciegas.
function marcarCola() {
  escribirAtributo(cuerpo, 'data-cola', pendientes === 0 ? 'quieta' : 'trabajando');
}

// Mientras hay un cálculo, el botón "Calcular" queda marcado como no
// disponible con aria-disabled, y no con disabled: un botón disabled pierde
// el foco del teclado, que se va al <body>.
// Que apretarlo no haga nada mientras tanto lo controla el submit.
function marcarCalcular(calculando) {
  if (calculando) {
    escribirAtributo(botonCalcular, 'aria-disabled', 'true');
  } else {
    botonCalcular.removeAttribute('aria-disabled');
  }
}

// --- Campos del método elegido ---------------------------------------------

// Muestra solo los elementos de la página (campos, fórmulas, textos) cuyo
// data-metodos incluye el método elegido.
function mostrarDelMetodo() {
  const selector = formulario.elements.namedItem('metodo');
  const metodo = selector === null ? '' : selector.value;
  for (const elemento of document.querySelectorAll('[data-metodos]')) {
    elemento.hidden = !elemento.dataset.metodos.split(' ').includes(metodo);
  }
}

// Los campos del formulario como textos: { nombre: valor }.
function leerFormulario() {
  const datos = {};
  for (const campo of formulario.elements) {
    if (campo.name && (campo.tagName === 'INPUT' || campo.tagName === 'SELECT' || campo.tagName === 'TEXTAREA')) {
      datos[campo.name] = campo.value;
    }
  }
  return datos;
}

// --- Dibujo de la respuesta ------------------------------------------------

// Los problemas, cada uno con su campo marcado (y el nombre del campo, de su
// etiqueta, delante del mensaje).
function dibujarProblemas(problemas) {
  vaciar(listaProblemas);
  for (const marcado of formulario.querySelectorAll('[aria-invalid]')) {
    marcado.removeAttribute('aria-invalid');
  }
  for (const problema of problemas) {
    const item = crear('li', problema.lista === 'advertencias' ? 'aviso' : 'error');
    const campo = problema.campo ? formulario.elements.namedItem(problema.campo) : null;
    if (campo !== null && campo.id) {
      escribirAtributo(campo, 'aria-invalid', 'true');
      const etiqueta = formulario.querySelector('label[for="' + campo.id + '"]');
      if (etiqueta !== null) {
        agregar(item, crear('strong', '', etiqueta.textContent.trim() + ': '));
      }
    }
    agregar(item, crear('span', '', problema.mensaje));
    if (problema.sugerencia) {
      agregar(item, crear('span', 'sugerencia', ' ' + problema.sugerencia));
    }
    agregar(listaProblemas, item);
  }
  listaProblemas.hidden = problemas.length === 0;
}

// El resultado destacado (o nada, si no hay).
function dibujarDestacado(datos) {
  vaciar(destacado);
  destacado.hidden = datos === null;
  if (datos === null) {
    return;
  }
  escribirAtributo(destacado, 'data-estado', datos.estado);
  const valor = crear('p', 'destacado-valor', datos.valor);
  if (datos.unidad) {
    agregar(valor, crear('span', 'destacado-unidad', ' ' + datos.unidad));
  }
  agregar(destacado, crear('p', 'destacado-titulo', datos.titulo), valor,
    crear('p', 'destacado-detalle', datos.detalle));
}

// La tabla de iteraciones.
function dibujarTabla(datos) {
  vaciar(tabla);
  filaResaltada = null;
  const cabeza = crear('thead');
  const filaCabeza = crear('tr');
  for (const nombre of datos.columnas) {
    const celda = crear('th', '', nombre);
    escribirAtributo(celda, 'scope', 'col');
    agregar(filaCabeza, celda);
  }
  agregar(cabeza, filaCabeza);
  const cuerpoTabla = crear('tbody');
  for (const fila of datos.filas) {
    const tr = crear('tr');
    for (const texto of fila) {
      agregar(tr, crear('td', texto === 'FIN' ? 'fin' : '', texto));
    }
    agregar(cuerpoTabla, tr);
  }
  agregar(tabla, cabeza, cuerpoTabla);
  // Sin filas (por ejemplo, un dato no válido), ni la cabecera ni el título.
  mostrarSeccionTabla(datos.filas.length > 0);
}

// Muestra u oculta la sección de la tabla, si la página la tiene.
function mostrarSeccionTabla(visible) {
  if (seccionTabla !== null) {
    seccionTabla.hidden = !visible;
  }
}

// Resalta la fila de la tabla del paso (su número llega como texto) y la
// trae a la vista dentro del contenedor de la tabla, sin mover la página.
function resaltarFila(texto) {
  if (filaResaltada !== null) {
    filaResaltada.classList.remove('resaltada');
    filaResaltada = null;
  }
  if (texto === '' || tabla.tBodies.length === 0) {
    return;
  }
  const fila = tabla.tBodies[0].rows[Number.parseInt(texto, 10)];
  if (fila === undefined) {
    return;
  }
  fila.classList.add('resaltada');
  filaResaltada = fila;
  const contenedor = tabla.parentElement;
  contenedor.scrollTop = fila.offsetTop - contenedor.clientHeight / 2;
}

// --- Animación -------------------------------------------------------------

// Va al paso k de la animación (acotado entre el primero y el último):
// dibuja sus formas en el gráfico, escribe su explicación y resalta su fila
// de la tabla.
function irAlPaso(k) {
  if (pasos.length === 0) {
    return;
  }
  actual = Math.max(0, Math.min(pasos.length - 1, k));
  mostrarPaso(actual);
  escribirTexto(pasoTexto, pasos[actual].texto);
  resaltarFila(pasos[actual].fila);
}

// Detiene la reproducción automática, si estaba andando, y el botón vuelve
// a decir "Reproducir".
function pausar() {
  if (reproduccion !== null) {
    clearInterval(reproduccion);
    reproduccion = null;
  }
  escribirTexto(botonReproducir, TEXTOS.reproducir);
}

// El botón "Reproducir": si ya está reproduciendo, pausa. Si no, avanza un
// paso por vez hasta el último y ahí se detiene; si estaba en el último,
// empieza de nuevo desde el primero.
function reproducir() {
  // Un clic mientras reproduce es "Pausa".
  if (reproduccion !== null) {
    pausar();
    return;
  }
  // Desde el último paso no hay hacia dónde avanzar: vuelve al primero.
  if (actual >= pasos.length - 1) {
    irAlPaso(0);
  }
  // Unos 8 s en total, entre 60 ms y 700 ms por paso.
  const intervalo = Math.max(60, Math.min(700, 8000 / pasos.length));
  // En cada intervalo, el paso siguiente; en el último, se detiene.
  reproduccion = setInterval(() => {
    if (actual >= pasos.length - 1) {
      pausar();
    } else {
      irAlPaso(actual + 1);
    }
  }, intervalo);
  // Mientras reproduce, el mismo botón dice "Pausa".
  escribirTexto(botonReproducir, TEXTOS.pausa);
}

// El gráfico con sus pasos; si hay pasos, la animación arranca sola.
function dibujarGrafico(textos, geometria, listaDePasos) {
  pausar();
  vaciar(contenedorGrafico);
  // El texto del paso de la corrida anterior no corresponde a esta (puede
  // no tener gráfico, o no tener pasos).
  escribirTexto(pasoTexto, '');
  pasos = listaDePasos;
  actual = -1;
  mostrarPaso = null;
  if (textos === null || geometria === null) {
    agregar(contenedorGrafico, crear('p', 'ayuda', TEXTOS.sinGrafico));
    controles.hidden = true;
    return;
  }
  const figura = figuraConPasos(textos, geometria);
  agregar(contenedorGrafico, figura.elemento);
  mostrarPaso = figura.mostrarPaso;
  controles.hidden = pasos.length === 0;
  if (pasos.length > 0) {
    irAlPaso(0);
    if (pasos.length > 1 && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      reproducir();
    } else {
      irAlPaso(pasos.length - 1);
    }
  }
}

// La respuesta final de un pedido.
function dibujarRespuesta(respuesta) {
  if (respuesta.tipo === 'cancelado') {
    escribirTexto(estado, TEXTOS.cancelado);
    return;
  }
  dibujarProblemas(respuesta.datos.problemas);
  if (respuesta.tipo !== 'resultado') {
    // Un error: lo de la corrida anterior (resultado, gráfico, texto del
    // paso y tabla) ya no corresponde al formulario.
    pausar();
    pasos = [];
    actual = -1;
    escribirTexto(pasoTexto, '');
    resultados.hidden = true;
    mostrarSeccionTabla(false);
    return;
  }
  const datos = respuesta.datos;
  resultados.hidden = false;
  dibujarDestacado(datos.destacado);
  escribirTexto(decision, datos.decision);
  decision.hidden = datos.decision === '';
  dibujarTabla(datos.tabla);
  dibujarGrafico(datos.grafico, datos.geometria.grafico, datos.pasos);
}

// --- Motor -----------------------------------------------------------------

// Oculta el aviso de "ocupado" y cancela su aparición, si todavía estaba
// esperando para mostrarse.
function ocultarOcupado() {
  if (temporizadorOcupado !== null) {
    clearTimeout(temporizadorOcupado);
    temporizadorOcupado = null;
  }
  ocupado.hidden = true;
}

// Muestra lo que avisa el motor de cálculo (Python en un worker): en la
// línea de estado, que arranca o se reinicia, que tarda en cargar, que está
// listo, que el cálculo no da señales de vida o que falló (con su
// sugerencia); en el aviso de "ocupado", que está cancelando.
function alEstadoDelMotor(nombre, detalle) {
  if (nombre === 'arrancando' || nombre === 'reiniciando') {
    escribirTexto(estado, nombre === 'arrancando' ? TEXTOS.arrancando : TEXTOS.reiniciando);
  } else if (nombre === 'arranque lento') {
    escribirTexto(estado, TEXTOS.arranqueLento);
  } else if (nombre === 'listo') {
    escribirTexto(estado, TEXTOS.listo);
  } else if (nombre === 'silencio') {
    escribirTexto(estado, TEXTOS.silencio);
  } else if (nombre === 'cancelando') {
    escribirTexto(ocupadoTexto, TEXTOS.cancelando);
  } else if (nombre === 'falla') {
    ocultarOcupado();
    escribirTexto(estado, detalle.mensaje + ' ' + detalle.sugerencia);
  }
}

const motor = cuerpo.dataset.estado === 'en-construccion' ? null
  : new Motor({ urlWorker: 'js/motor-worker.js', sello: SELLO, alEstado: alEstadoDelMotor });

// Un cálculo por vez: mientras hay uno, el botón "Calcular" queda marcado
// como no disponible (el motor atiende un pedido por vez). Lo que pide
// otro cálculo mientras tanto ("Volver al ejemplo" o un cambio de método)
// queda para después, con el formulario de ese momento (otraVez).
async function calcular() {
  if (pendientes > 0) {
    otraVez = true;
    return;
  }
  pendientes += 1;
  marcarCalcular(true);
  marcarCola();
  try {
    // La promesa del arranque en curso (el motor la renueva si reinicia).
    const arranco = await motor.listo;
    if (!arranco) {
      return;
    }
    if (!motor.operaciones.includes(operacion)) {
      escribirTexto(estado, TEXTOS.sinOperacion);
      return;
    }
    const datos = leerFormulario();
    temporizadorOcupado = setTimeout(() => {
      temporizadorOcupado = null;
      escribirTexto(ocupadoTexto, TEXTOS.calculando + '…');
      avance.removeAttribute('value');
      ocupado.hidden = false;
    }, ESPERA_OCUPADO_MS);
    const respuesta = await motor.pedir(operacion, datos, (datosAvance) => {
      // "hechos de total", armados por Python, y la fracción para la barra.
      escribirTexto(ocupadoTexto, TEXTOS.calculando + ': ' + datosAvance.hechos + TEXTOS.de + datosAvance.total);
      escribirAvance(avance, datosAvance.geometria.avance);
    });
    ocultarOcupado();
    dibujarRespuesta(respuesta);
  } catch (error) {
    // Un error de programación de la página: texto fijo y la consola.
    console.error(error);
    ocultarOcupado();
    escribirTexto(estado, TEXTOS.errorInterno);
  } finally {
    pendientes -= 1;
    marcarCalcular(false);
    if (otraVez) {
      // El pedido que esperaba, con el formulario de ahora (calcular marca
      // la cola como "trabajando" antes de su primer await).
      otraVez = false;
      calcular();
    } else {
      marcarCola();
    }
  }
}

// --- Arranque ----------------------------------------------------------------

mostrarDelMetodo();
mostrarSeccionTabla(false);
marcarCola();
// Al cambiar de método se muestran sus campos y se vuelve a calcular, como
// con "Volver al ejemplo": si no, se verían los campos y la explicación del
// método nuevo con el resultado, la tabla y el gráfico del anterior.
formulario.addEventListener('change', (evento) => {
  if (evento.target.name === 'metodo') {
    mostrarDelMetodo();
    if (motor !== null) {
      calcular();
    }
  }
});
// "Volver al ejemplo" (un botón reset): los campos vuelven a sus valores de
// la página. Después del reset (que se aplica después del evento) se
// muestran los campos del método y se vuelve a calcular, así el resultado,
// la tabla y el gráfico corresponden otra vez al formulario.
formulario.addEventListener('reset', () => setTimeout(() => {
  mostrarDelMetodo();
  if (motor !== null) {
    calcular();
  }
}, 0));
formulario.addEventListener('submit', (evento) => {
  evento.preventDefault();
  // Con un cálculo en curso, apretar "Calcular" (o Enter en un campo) no
  // hace nada, como cuando el botón estaba deshabilitado.
  if (motor !== null && botonCalcular.getAttribute('aria-disabled') !== 'true') {
    calcular();
  }
});
$('boton-cancelar').addEventListener('click', () => motor.cancelar());
$('paso-inicio').addEventListener('click', () => { pausar(); irAlPaso(0); });
$('paso-anterior').addEventListener('click', () => { pausar(); irAlPaso(actual - 1); });
$('paso-siguiente').addEventListener('click', () => { pausar(); irAlPaso(actual + 1); });
$('paso-final').addEventListener('click', () => { pausar(); irAlPaso(pasos.length - 1); });
botonReproducir.addEventListener('click', reproducir);
if (motor !== null) {
  // El motor arranca una sola vez, y el ejemplo de la página se calcula solo.
  motor.arrancar();
  calcular();
} else {
  botonCalcular.disabled = true;
}
