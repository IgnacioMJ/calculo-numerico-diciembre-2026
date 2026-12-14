// motor.js — Cliente del worker del motor, del lado de la página.
//
// Qué hace:
//   - crea el worker (js/motor-worker.js, de módulo) con el sello de la
//     página y espera "listo";
//   - manda un pedido por vez (nunca hay dos cálculos en curso) y
//     devuelve una promesa con la respuesta final (resultado, error o
//     cancelado). Las de avance van a alAvance;
//   - valida cada respuesta con contrato.js. Si una no cumple el contrato, o
//     el worker falla, lo descarta y crea uno nuevo: la página es la fuente
//     de verdad, así que no se pierde nada. Lo mismo después de
//     "memoria insuficiente" (descartar: true);
//   - vigila las señales de vida: mientras hay un pedido, el worker
//     manda un latido o un avance cada unos 100 ms. Si pasan silencioMs sin
//     ninguno, avisa con alEstado('silencio') para que la interfaz pregunte
//     "seguir esperando o cancelar"; nunca termina el worker sola;
//   - cancelar() pide al worker que corte en su próxima cesión (cancelación
//     cooperativa, sin rearrancar); si en esperaCancelarMs no contesta,
//     termina el worker y crea uno nuevo (cancelación forzada);
//   - vigila también el arranque: si en arranqueLentoMs el worker no mandó
//     "listo" ni un aviso de falla, avisa con alEstado('arranque lento')
//     para que la interfaz pregunte "seguir esperando o recargar". Puede ser
//     una conexión lenta (la primera carga baja Pyodide entero) o un arranque
//     trabado: medido, si el navegador no deja compilar
//     WebAssembly, Pyodide solo deja un aviso en la consola y no termina
//     nunca de cargar.
// No convierte números a texto: los textos de las respuestas ya
// vienen armados por Python, y los de acá son fijos.

import {
  CANCELAR, FINALES, CAUSA_VERSION, CAUSA_SELLO,
  armarPedido, leerRespuesta, causaDeFallaDeArranque,
} from './contrato.js';

// Valores por defecto de la vigilancia, en milisegundos.
// silencio: sin señales de vida durante este tiempo se pregunta al usuario.
// El worker cede cada 100 ms, así que 5 s de silencio son unas 50 señales
// perdidas: no pasa con un cálculo que solo va lento (cede por reloj, no por
// cantidad de pasos).
export const SILENCIO_MS = 5000;
// esperaCancelar: lo que se espera la cancelación cooperativa antes de
// terminar el worker.
export const ESPERA_CANCELAR_MS = 2000;
// arranqueLento: sin "listo" durante este tiempo se pregunta al usuario. El
// arranque tarda de 1 a 2 s (medido),
// más la descarga la primera vez: Pyodide son 13,5 MB, 6,4 MB con gzip
// (26 s a 2 Mbit/s, si el servidor comprime).
export const ARRANQUE_LENTO_MS = 20000;
// Cada cuánto se revisa el silencio.
const REVISION_MS = 250;
// Arranques fallidos seguidos antes de dejar de intentar.
const MAX_ARRANQUES_FALLIDOS = 2;

// Respuesta armada de este lado cuando el worker no puede dar la suya (se
// cayó, mandó algo fuera del contrato o no contestó la cancelación). Solo
// textos fijos.
function errorDeLaPagina(mensaje, sugerencia) {
  return {
    tipo: 'error',
    datos: {
      problemas: [{
        lista: 'motivo_corte', codigo: 'error interno', variante: '',
        mensaje, sugerencia, detalle: '',
      }],
      descartar: true,
    },
    deLaPagina: true,
  };
}

// Textos fijos de las fallas que detecta la página.
const TEXTOS = {
  version: ['La página y el motor de cálculo son de versiones distintas.',
    'Recargá la página para usar la versión nueva del sitio.'],
  contrato: ['Error interno: el motor de cálculo mandó una respuesta fuera del contrato.',
    'No es un error de tu cálculo. Se reinició el motor; si se repite, reportalo.'],
  caido: ['Error interno: el motor de cálculo dejó de funcionar.',
    'No es un error de tu cálculo. Se reinició el motor; volvé a intentar.'],
  pyodide: ['No se pudo cargar el intérprete de Python del sitio.',
    'Recargá la página. Si se repite, probá con otro navegador actualizado.'],
  motor: ['No se encontró el motor de cálculo de esta versión de la página.',
    'Recargá la página para usar la versión nueva del sitio.'],
};

export class Motor {
  // opciones:
  //   urlWorker: dirección de js/motor-worker.js (relativa a la página);
  //   sello: el de la página (js/sello.js);
  //   alEstado(estado, detalle): avisa los cambios de estado ('arrancando',
  //     'arranque lento', 'listo', 'ocupado', 'silencio', 'cancelando',
  //     'reiniciando', 'falla'); detalle trae textos fijos en las fallas;
  //   silencioMs, esperaCancelarMs, arranqueLentoMs: los de arriba (las
  //     pruebas los achican);
  //   registro: lista opcional donde se anota cada mensaje con su momento
  //     (solo para las mediciones de las pruebas).
  constructor({ urlWorker, sello, alEstado = () => {}, silencioMs = SILENCIO_MS,
    esperaCancelarMs = ESPERA_CANCELAR_MS, arranqueLentoMs = ARRANQUE_LENTO_MS, registro = null }) {
    this.urlWorker = urlWorker;
    this.sello = sello;
    this.alEstado = alEstado;
    this.silencioMs = silencioMs;
    this.esperaCancelarMs = esperaCancelarMs;
    this.arranqueLentoMs = arranqueLentoMs;
    this.registro = registro;
    this.worker = null;
    this.operaciones = [];
    this.pendiente = null;        // { id, resolver, alAvance } del pedido en curso
    this.ultimaSenal = 0;         // performance.now() del último mensaje
    this.preguntado = false;      // si ya se avisó el silencio de este pedido
    this.temporizadorCancelar = null;
    this.arranquesFallidos = 0;
    this.listo = null;            // promesa del arranque en curso
    this.resolverListo = null;    // la cumple "listo" o una falla
    this.inicioArranque = 0;      // performance.now() del arranque en curso
    this.avisadoArranque = false; // si ya se avisó que el arranque tarda
    this.vigilancia = setInterval(() => this.revisarSilencio(), REVISION_MS);
  }

  // Crea el worker y espera "listo". Devuelve una promesa que se cumple con
  // true si arrancó, o con false si falló (el motivo va por alEstado).
  arrancar() {
    this.alEstado('arrancando', null);
    this.inicioArranque = performance.now();
    this.avisadoArranque = false;
    const url = new URL(this.urlWorker, document.baseURI);
    url.searchParams.set('sello', this.sello);
    this.worker = new Worker(url, { type: 'module' });
    this.listo = new Promise((resolver) => {
      this.resolverListo = resolver;
    });
    this.worker.onmessage = (evento) => this.alRecibir(evento.data);
    this.worker.onerror = (evento) => {
      evento.preventDefault();
      this.fallaDelWorker('caido');
    };
    return this.listo;
  }

  // Termina el worker actual (si hay) sin avisar a nadie.
  terminar() {
    if (this.worker !== null) {
      this.worker.onmessage = null;
      this.worker.onerror = null;
      this.worker.terminate();
      this.worker = null;
    }
  }

  // Termina el worker y deja de vigilar: el objeto no se usa más (al salir
  // de la página no hace falta; lo usan las pruebas, que crean varios).
  destruir() {
    this.terminar();
    clearInterval(this.vigilancia);
  }

  // Termina el worker y crea uno nuevo (después de una falla, de memoria
  // insuficiente o de una cancelación forzada).
  reiniciar() {
    this.terminar();
    this.alEstado('reiniciando', null);
    return this.arrancar();
  }

  // Cierra el pedido en curso con la respuesta dada.
  cerrar(respuesta) {
    const pendiente = this.pendiente;
    this.pendiente = null;
    this.preguntado = false;
    if (this.temporizadorCancelar !== null) {
      clearTimeout(this.temporizadorCancelar);
      this.temporizadorCancelar = null;
    }
    if (pendiente !== null) {
      pendiente.resolver(respuesta);
    }
  }

  // El worker falló o mandó algo fuera del contrato: se cierra el pedido
  // con un error de la página y se crea un worker nuevo. Con una versión
  // distinta no se reintenta (daría lo mismo): se pide recargar.
  fallaDelWorker(clave) {
    const [mensaje, sugerencia] = TEXTOS[clave];
    this.terminar();
    this.cerrar(errorDeLaPagina(mensaje, sugerencia));
    if (this.resolverListo) {
      this.resolverListo(false);
      this.resolverListo = null;
    }
    const definitiva = clave === 'version' || clave === 'motor' || clave === 'pyodide';
    if (definitiva || this.arranquesFallidos >= MAX_ARRANQUES_FALLIDOS) {
      this.alEstado('falla', { mensaje, sugerencia });
      return;
    }
    this.arranquesFallidos += 1;
    this.reiniciar();
  }

  // Un mensaje del worker.
  alRecibir(texto) {
    const ahora = performance.now();
    this.ultimaSenal = ahora;
    // Si se había avisado el silencio y volvieron las señales, la interfaz
    // saca la pregunta.
    if (this.preguntado) {
      this.preguntado = false;
      this.alEstado('ocupado', null);
    }
    const causaArranque = causaDeFallaDeArranque(texto);
    if (causaArranque !== null) {
      this.fallaDelWorker(causaArranque === 'pyodide' || causaArranque === 'motor' ? causaArranque : 'caido');
      return;
    }
    const { respuesta, causa } = leerRespuesta(texto, this.sello);
    if (this.registro !== null) {
      this.registro.push({ t: ahora, tipo: respuesta ? respuesta.tipo : 'fuera del contrato' });
    }
    if (causa !== undefined) {
      this.fallaDelWorker(causa === CAUSA_VERSION || causa === CAUSA_SELLO ? 'version' : 'contrato');
      return;
    }
    if (respuesta.tipo === 'listo') {
      this.operaciones = respuesta.datos.operaciones;
      this.arranquesFallidos = 0;
      this.alEstado('listo', null);
      if (this.resolverListo) {
        this.resolverListo(true);
        this.resolverListo = null;
      }
      return;
    }
    // Una respuesta de otro pedido (por ejemplo, de uno ya cancelado) se
    // ignora; una sin pedido en curso, también.
    if (this.pendiente === null || respuesta.id !== this.pendiente.id) {
      return;
    }
    if (respuesta.tipo === 'avance' && this.pendiente.alAvance) {
      this.pendiente.alAvance(respuesta.datos);
    }
    if (FINALES.includes(respuesta.tipo)) {
      this.cerrar(respuesta);
      this.alEstado('listo', null);
      // Después de "memoria insuficiente", el worker no es confiable.
      if (respuesta.tipo === 'error' && respuesta.datos.descartar === true) {
        this.reiniciar();
      }
    }
  }

  // Manda un pedido. tipo: nombre de la operación; datos: solo textos (la
  // página nunca manda números); alAvance(datos): opcional. Devuelve una
  // promesa con la respuesta final. Un pedido mientras hay otro es un error
  // de programación de la interfaz.
  async pedir(tipo, datos, alAvance = null) {
    if (this.pendiente !== null) {
      throw new Error('ya hay un pedido en curso');
    }
    if (!(await this.listo)) {
      return errorDeLaPagina(...TEXTOS.caido);
    }
    const id = crypto.randomUUID();
    const texto = armarPedido(this.sello, id, tipo, datos);
    const promesa = new Promise((resolver) => {
      this.pendiente = { id, resolver, alAvance };
    });
    this.ultimaSenal = performance.now();
    this.preguntado = false;
    this.alEstado('ocupado', null);
    this.worker.postMessage(texto);
    return promesa;
  }

  // Pide cancelar el pedido en curso: primero al worker (corta en su
  // próxima cesión) y, si no contesta a tiempo, terminándolo.
  cancelar() {
    if (this.pendiente === null || this.temporizadorCancelar !== null) {
      return;
    }
    const id = this.pendiente.id;
    this.alEstado('cancelando', null);
    this.worker.postMessage(armarPedido(this.sello, id, CANCELAR, {}));
    this.temporizadorCancelar = setTimeout(() => {
      this.temporizadorCancelar = null;
      if (this.pendiente !== null && this.pendiente.id === id) {
        this.cerrar({ tipo: 'cancelado', datos: { forzado: true }, deLaPagina: true });
        this.reiniciar();
      }
    }, this.esperaCancelarMs);
  }

  // El usuario eligió seguir esperando después del aviso de silencio o de
  // arranque lento: se vuelve a contar desde ahora.
  seguirEsperando() {
    this.ultimaSenal = performance.now();
    this.preguntado = false;
    this.inicioArranque = performance.now();
    this.avisadoArranque = false;
  }

  // Revisión periódica del arranque y del silencio.
  revisarSilencio() {
    if (this.resolverListo && !this.avisadoArranque
      && performance.now() - this.inicioArranque > this.arranqueLentoMs) {
      this.avisadoArranque = true;
      this.alEstado('arranque lento', null);
    }
    if (this.pendiente === null || this.preguntado) {
      return;
    }
    if (performance.now() - this.ultimaSenal > this.silencioMs) {
      this.preguntado = true;
      this.alEstado('silencio', null);
    }
  }
}
