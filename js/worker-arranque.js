// worker-arranque.js — Arranque del motor dentro del worker, con Pyodide
// directo, sin PyScript.
//
// Qué hace, dentro del worker:
//   1. carga Pyodide desde el propio sitio (js/vendor/pyodide/, versión
//      fijada en package-lock.json), sin paquetes extra y sin CDN;
//   2. baja el paquete del motor del sello pedido (py/motor-<sello>.zip,
//      armado por herramientas/armar_sitio.py con py/motor/ y py/ui/) y lo
//      descomprime en el sistema de archivos del intérprete;
//   3. importa ui.despachador y ui.operaciones (que registra las
//      operaciones), manda "listo" y, desde ahí, pasa cada mensaje de la
//      página a despachador.recibir. Toda la lógica del contrato está en
//      Python (py/ui/): acá solo se conecta postMessage.
// Si algo del arranque falla, manda un aviso de falla (contrato.js,
// fallaDeArranque) y no sigue.
// Las rutas son relativas a este archivo (import.meta.url), así el sitio
// funciona servido bajo un prefijo, como en GitHub Pages (/repositorio/).
// No convierte números a texto: solo pasa textos.

import { loadPyodide } from './vendor/pyodide/pyodide.mjs';
import { fallaDeArranque } from './contrato.js';

// El sello solo puede tener letras minúsculas, cifras y guiones (un commit
// abreviado o 'desarrollo'): así no se puede armar otra ruta con él.
const SELLO_VALIDO = /^[0-9a-z-]{1,64}$/;

// Carpeta del sistema de archivos del intérprete donde va el motor.
const CARPETA_MOTOR = '/sitio';

// ¿Pyodide se cayó (un error fatal, como un desborde de la pila de
// WebAssembly)? Después de un error fatal, leer cualquier propiedad pública
// del objeto, salvo version, lanza "Pyodide already fatally failed and can
// no longer be used" (medido con Pyodide 314.0.5, en Chromium y
// Firefox). Se usa esa señal pública y no el aviso interno de Pyodide
// (_api.on_fatal), que puede cambiar sin aviso entre versiones.
function seCayo(pyodide) {
  try {
    void pyodide.globals;
    return false;
  } catch {
    return true;
  }
}

// Arranca el motor. opciones:
//   sello: el sello que pidió la página (parámetro ?sello= del worker);
//   extras: lista de { paquete, modulo, alImportar }: paquetes adicionales
//           (py/<paquete>-<sello>.zip), el módulo que se importa de cada uno
//           después de ui.operaciones y, opcional, una función que recibe
//           ese módulo. Solo lo usan las pruebas (tests/navegador/), para
//           registrar operaciones de medición; el sitio lo llama sin extras.
// Devuelve una promesa que termina cuando el worker quedó escuchando.
export async function arrancar({ sello, extras = [] }) {
  if (typeof sello !== 'string' || !SELLO_VALIDO.test(sello)) {
    self.postMessage(fallaDeArranque('sello'));
    return;
  }
  let pyodide;
  try {
    pyodide = await loadPyodide({
      indexURL: new URL('./vendor/pyodide/', import.meta.url).href,
      // Ningún paquete además de la biblioteca estándar.
      packages: [],
      // El módulo "js" de Python ve un objeto vacío: el motor no necesita
      // nada del navegador, y así no puede usar fetch ni postMessage.
      jsglobals: {},
      // La salida de Python va a la consola del worker (solo para depurar).
      stdout: (texto) => console.log(texto),
      stderr: (texto) => console.error(texto),
    });
  } catch (error) {
    console.error(error);
    self.postMessage(fallaDeArranque('pyodide'));
    return;
  }
  try {
    // Paquetes: el del motor y, en las pruebas, los extras.
    for (const nombre of ['motor', ...extras.map((extra) => extra.paquete)]) {
      const respuesta = await fetch(new URL('../py/' + nombre + '-' + sello + '.zip', import.meta.url));
      if (!respuesta.ok) {
        throw new Error('no está el paquete ' + nombre);
      }
      pyodide.unpackArchive(await respuesta.arrayBuffer(), 'zip', { extractDir: CARPETA_MOTOR });
    }
    const sys = pyodide.pyimport('sys');
    sys.path.insert(0, CARPETA_MOTOR);
    sys.destroy();
  } catch (error) {
    console.error(error);
    self.postMessage(fallaDeArranque('motor'));
    return;
  }
  // Función que Python recibe para mandar mensajes. El reloj lo lee Python
  // (time.perf_counter): pasar performance.now costaba más en cada paso.
  const enviar = (texto) => self.postMessage(texto);
  let despachador;
  try {
    despachador = pyodide.pyimport('ui.despachador');
    // Al importarse, ui.operaciones registra las operaciones del sitio.
    pyodide.pyimport('ui.operaciones').destroy();
    for (const extra of extras) {
      const modulo = pyodide.pyimport(extra.modulo);
      if (extra.alImportar) {
        extra.alImportar(modulo);
      }
      modulo.destroy();
    }
  } catch (error) {
    console.error(error);
    self.postMessage(fallaDeArranque('motor'));
    return;
  }
  // Si Pyodide se cae mientras corre un pedido (el pedido es una tarea de
  // asyncio), la excepción no llega a la página: llega acá, como una promesa
  // rechazada que nadie atiende (medido en Chromium y
  // Firefox). Sin esto, la página solo notaba el silencio a los 5 s y
  // preguntaba si seguir esperando. Ahora se avisa enseguida, una sola vez,
  // y la página responde "error interno" y crea un worker nuevo.
  let caidaAvisada = false;
  const revisarCaida = (evento) => {
    if (seCayo(pyodide)) {
      // Atendida: el navegador no la informa como un error sin atender.
      evento.preventDefault();
      if (!caidaAvisada) {
        caidaAvisada = true;
        self.postMessage(fallaDeArranque('caida'));
      }
    }
  };
  self.addEventListener('unhandledrejection', revisarCaida);
  self.addEventListener('error', revisarCaida);
  const recibir = despachador.recibir;
  // Cada mensaje de la página va a Python. Si recibir fallara (un error de
  // programación), el aviso de falla hace que la página descarte el worker.
  self.onmessage = (evento) => {
    try {
      recibir(evento.data, enviar);
    } catch (error) {
      console.error(error);
      self.postMessage(fallaDeArranque('recibir'));
    }
  };
  despachador.anunciar(enviar);
}
